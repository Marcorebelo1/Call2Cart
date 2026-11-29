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

## Conclusão

Para este hardware, o qwen3.5:9b é o melhor modelo local: tem a mesma taxa de sucesso do gemma4 e é mais rápido. A diferença para o Codex está em confirmar o estado depois de agir.

## Próximos passos

- Continuar os testes no Continente com os 8 casos (qwen3.5, depois gemma4 e gpt-oss), esvaziando o carrinho de testes no fim.
- Testar o Auchan, ainda sem execuções.
- O benchmark para relatório é feito pelo utilizador na app, com aprovações humanas.
