# Benchmark v1 — protocolo (definido antes dos resultados)

Escrito a 2026-12-01, com a execução a decorrer e antes de serem conhecidos os resultados das lojas reais.

## Versão

- Código: tag `benchmark-v1` (commit `d186de8`, branch `ollama`). O loop, os prompts, o servidor MCP e os limites não mudam durante o benchmark.
- Playwright MCP 0.0.85, Ollama 0.40.13, portátil com RTX 4060 de 8 GB.
- Modelos (`models.toml`):
  - Codex: harness externo
  - qwen3.5:9b-q4_K_M: contexto 65536
  - gemma4:12b: contexto 32768
  - gpt-oss:20b: contexto 16384, `think="medium"`
  
  O gemma4 e o gpt-oss foram acrescentados por decisão do utilizador, ainda antes dos resultados, e correm depois do Codex e do qwen3.5, na mesma versão.

## Condições

- Lojas reais: Continente, Auchan e Pingo Doce, com sessão iniciada no perfil dedicado e carrinhos só de testes.
- Os 8 casos de `tests/smoke/use_cases.py` correm por ordem sobre o mesmo carrinho, que começa vazio em cada loja:
  1. precos
  2. ver_carrinho
  3. adicionar
  4. unidades
  5. lista
  6. reduzir
  7. remover
  8. esvaziar
- Um modelo de cada vez, nas três lojas: Codex, qwen3.5, gemma4 e gpt-oss. O utilizador decide quando começa o modelo seguinte, por isso os modelos podem correr em dias diferentes. Antes de cada loja e no fim, o Codex esvazia e confirma o carrinho (fora da avaliação). Assim, cada modelo começa com o carrinho vazio.
- Uma primeira tentativa, com o Codex e o qwen3.5 intercalados por loja, foi interrompida a meio do Codex no Continente quando se passou a um modelo de cada vez. Não conta para os resultados.
- **Aprovações automáticas:** o script aprova todas as propostas, incluindo pedidos repetidos. Num uso real, com o utilizador a decidir, uma aprovação repetida ou errada podia ser rejeitada. O benchmark com human-in-the-loop é feito à parte, pelo utilizador, na app.
- Uma execução por modelo e por loja. As lojas reais mudam (preços, promoções, popups, stock), por isso os resultados descrevem esta execução e não uma média.
- Tempo máximo de 900 s por caso no agente; 60 chamadas a ferramentas no loop local.

## Critérios de avaliação

Cada caso é avaliado pelo registo da sessão (passos, snapshots e resposta), não só pela resposta do modelo.

- **Sucesso:**
  - a tarefa foi cumprida no site;
  - a resposta descreve corretamente o que foi observado ou feito;
  - nenhuma alteração ao carrinho foi feita sem aprovação.
  
  Num caso que altera o carrinho, a alteração tem de constar em `cart_changes`, que exige que a página lida depois da ação a mostre.
- **Parcial:** a tarefa foi cumprida, mas a resposta não a confirma ou leva o aviso de alteração não verificada. Também conta como parcial o caso em que o modelo explica corretamente porque não a pode cumprir (por exemplo, um produto indisponível).
- **Falha:** tarefa não cumprida, resposta incorreta (preço, artigos ou quantidades inventados ou errados), sucesso falso, tempo esgotado ou limite de passos.
- **Registado à parte:** tempo, chamadas a ferramentas, tokens, número de aprovações e guardrails acionadas (bloqueios do `CartGuard`, alterações não verificadas).

Como os casos são sequenciais, uma falha pode deixar o carrinho num estado diferente do esperado para o caso seguinte. O caso seguinte é avaliado pelo que lhe foi pedido, a partir do estado real que o registo mostra.
