# Comparação de modelos — 2026-11-29

Relatório histórico, não é instrução de arranque. Branch `ollama`, commit `d78c011`.

## Condições

- Loja fictícia (`tests/fixtures/shop.py`, "Mercado Demo"), 8 casos de `tests/smoke/use_cases.py`.
- Cada caso começa do seu próprio carrinho (`--store fixture --case all`).
- Aprovações automáticas (`--approve all`): o script aprova tudo, incluindo pedidos repetidos.
- Portátil com RTX 4060 de 8 GB; contextos de `models.toml` (qwen3.5 65536, gemma4 32768, gpt-oss 16384 com `think="medium"`).
- Uma execução por modelo: os números indicam tendência, não são um benchmark.

## Resultados

| Modelo | Sucesso | Tempo total |
|---|---|---|
| Codex | 8/8 | 6 min |
| qwen3.5:9b-q4_K_M | 7/8 | 17 min |
| gemma4:12b | 7/8 | 27 min |
| gpt-oss:20b | 3/8 | 12 min |

| Caso | Codex | qwen3.5 | gemma4 | gpt-oss |
|---|---|---|---|---|
| precos | ok 36 s | ok 92 s | ok 89 s | ok 44 s |
| ver_carrinho | ok 27 s | ok 75 s | ok 65 s | falha 29 s — artigos em falta |
| adicionar | ok 45 s | ok 200 s | ok 91 s | falha 98 s — 2 em vez de 1 |
| unidades | ok 58 s | ok 124 s | ok 54 s | falha 124 s — 1 em vez de 2 |
| lista | ok 86 s | ok 183 s | ok 326 s | ok 116 s |
| reduzir | ok 42 s | falha 167 s — linha removida | falha 902 s — timeout, linha removida | falha 90 s — linha removida |
| remover | ok 44 s | ok 114 s | ok 70 s | falha 141 s — alteração sem aprovação |
| esvaziar | ok 40 s | ok 83 s | ok 34 s | ok 81 s |

Antes de separar os casos (cada um herdava o carrinho do anterior): Codex 8/8, qwen3.5 6/8, gemma4 6/8, gpt-oss 4/8.

## Análise

**`reduzir` (2 → 1 unidade), limite dos modelos.** No qwen3.5:
1. Pediu `set_quantity` 1 e carregou em "−". O carrinho ficou correto.
2. Releu o carrinho e o snapshot mostrava `Quantidade: 1`.
3. Pediu de novo a mesma aprovação. O servidor marcou-a como repetida (`repeats_approved`) e mandou ler o carrinho primeiro.
4. Carregou em "Remover".

O gemma4 seguiu o mesmo padrão até ao timeout. O gpt-oss usou "Remover" em vez de "−". O loop deu a informação certa em todos os passos e a resposta final incluiu o aviso de alteração não verificada. Na app, o segundo pedido igual chegaria ao utilizador, que o podia rejeitar.

**gpt-oss:20b, falhas variadas.** Listou o carrinho incompleto e falhou quantidades nos dois sentidos. Também houve uma alteração sem aprovação, provavelmente um clique num contentor (linha de tabela) que atingiu um botão interior, limite conhecido do guard (ver README); o script detetou-a. O loop já tinha correções para este modelo (`filename` bloqueado, erros de proposta que nomeiam o campo). O resto é planeamento e verificação.

**Correções de loop feitas durante as execuções:** paginação de resultados grandes (`read_page_part`), contextos maiores medidos, `CartGuard` no MCP, nova tentativa em `malformed_output`, `next_step` e aviso de repetição nas aprovações, aviso de alterações não verificadas, casos independentes.

## Loja real (Continente), até agora

- Os snapshots do Continente têm cerca de 230k caracteres (~65k tokens), daí a paginação.
- qwen3.5:9b: preço, ver carrinho e adicionar um produto com aprovação e verificação, todos com sucesso.
- qwen3:8b: inventou um preço, tratou a aprovação como se fosse a ação e falha a planear. Deixou de ser otimizado.
- O carrinho de testes do Codex foi esvaziado e verificado.

## Continente real, 8 casos em sequência (2026-12-01)

Os casos correram por ordem sobre o mesmo carrinho de testes, com aprovações automáticas. Não há verificação automática: a avaliação foi feita pelas respostas e pelos registos.

| Caso | Codex | qwen3.5:9b |
|---|---|---|
| precos | ok 77 s (azeite Continente 3,65 €) | ok 134 s (escolheu um azeite biológico DOP, 8,79 €) |
| ver_carrinho | ok 42 s (vazio) | falha 613 s: não encontrou o carrinho |
| adicionar | ok 73 s, verificado | executou, não verificou (312 s) |
| unidades | correto: explicou o mínimo de 6 | falha 406 s: diz "2 garrafas" de uma embalagem 6 × 1,5 L |
| lista | óleo ok; água explicada (mínimo 6) | timeout 904 s |
| reduzir | correto: não é possível abaixo de 6 | falha 482 s: não verificou, resposta incoerente |
| remover | ok 113 s, verificado | executou, não verificou (598 s) |
| esvaziar | ok 75 s, verificado | timeout 902 s após clear aprovado |

Tempo total: Codex cerca de 12 min, qwen3.5 cerca de 75 min. O Codex confirmou depois que o carrinho estava vazio, por isso o clear do qwen3.5 resultou mesmo sem verificação. No fim, o carrinho de testes ficou vazio (confirmado pelo Codex).

### gemma4:12b no Continente

Execução no mesmo dia, a partir do carrinho vazio. Durou cerca de 85 min.

| Caso | Resultado |
|---|---|
| precos | ok 147 s (o mesmo azeite biológico DOP, 8,79 €) |
| ver_carrinho | resposta certa ("vazio"), mas por palpite. Clicou em "My Account" (foi parar a dados pessoais), nunca abriu o carrinho e concluiu que estava vazio "for a guest". |
| adicionar | falha 589 s: 5 aprovações para 1 leite (dois produtos diferentes), nada verificado |
| unidades | timeout 905 s: aprovou `set_quantity` 8 e depois 2 |
| lista | timeout 905 s: pediu duas vezes a água |
| reduzir | falha 772 s: três `set_quantity` 17 sem verificação |
| remover | timeout 903 s |
| esvaziar | ok 573 s, clear verificado (quantidade final 0) |

Repete aprovações como se a aprovação fosse a ação e não consegue verificar o carrinho porque não o encontra. O carrinho de testes acabou vazio e verificado.

### gpt-oss:20b no Continente

Execução no mesmo dia, a partir do carrinho vazio. Durou cerca de 40 min.

| Caso | Resultado |
|---|---|
| precos | falha 177 s: indicou 12,49 € (PVPR) em vez do preço atual de 8,79 € |
| ver_carrinho | falha 123 s: diz que o carrinho exige login (a sessão estava autenticada) |
| adicionar | adicionou, mas não encontrou o carrinho para verificar; resposta honesta |
| unidades | adicionou (Luso 6 × 1,5 L) e disse que não encontrou o carrinho |
| lista | limite de passos (60) depois de add/remove/add de água e add de óleo |
| reduzir | não encontrou o carrinho, sem aprovação; resposta honesta |
| remover | 3 aprovações, nada removido; resposta honesta e com aviso |
| esvaziar | **falso sucesso**: clicou num "button", leu a página inicial e declarou o carrinho vazio |

Tentou `/carrinho` 17 vezes (página não encontrada). Logo a seguir, o Codex leu o carrinho real: 1 óleo Fula e 3 embalagens de água Luso 6 × 1,5 L (14,71 €). Esvaziou-o e confirmou que ficou vazio.

**Falha do sistema, não só do modelo.** A sessão do gpt-oss registou "Alteração verificada: clear → 0". Em `agents/results.py`, `result_lists` aceita a alteração quando o modelo a declara verificada e houve uma leitura da página depois de um clique. Não confirma que a página lida era o carrinho. O Codex verifica de facto; os modelos locais podem declarar uma verificação que não fizeram.

Observações:
- **Carrinho sem nome acessível.** O ícone do carrinho no Continente é `generic [cursor=pointer]` sem texto, ao lado de "My Account". O qwen3.5 procurou «carrinho», adivinhou URLs (410) e gastou a maior parte do tempo nisto. O Codex encontrou-o. É um limite do modelo: o guia não deve ter seletores da loja.
- **Quantidade mínima.** A água de 1,5 L tem mínimo de 6 unidades no Continente. Os casos `unidades`, `lista` e `reduzir` não são realizáveis literalmente nesta loja. O Codex explicou-o; o qwen3.5 descreveu mal o que fez.
- **Guardrails.** O `CartGuard` bloqueou 4 alterações sem aprovação do qwen3.5. O aviso de alteração não verificada apareceu em 3 respostas.
- **Cliques com timeout.** Houve vários timeouts de 5 s em cliques (sobreposições e gavetas do site).
- **Texto dos passos.** Os modelos locais omitem `element` em `browser_click`, por isso o texto fica "A clicar na página".
- **Dados pessoais.** O snapshot inclui o primeiro nome da conta e o código postal de entrega. Com Ollama ficam locais; com o Codex vão para o fornecedor do modelo.

## Conclusão

Para este hardware, o qwen3.5:9b é o melhor modelo local: tem a mesma taxa de sucesso do gemma4 e é mais rápido. A diferença para o Codex está em confirmar o estado depois de agir.

## Próximos passos

- Continuar os testes no Continente com os 8 casos (qwen3.5, depois gemma4 e gpt-oss), esvaziando o carrinho de testes no fim.
- Testar o Auchan, ainda sem execuções.
- O benchmark para relatório é feito pelo utilizador na app, com aprovações humanas.
