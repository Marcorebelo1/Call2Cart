> **Documento histórico.** Regista a implementação e os testes dessa fase. Módulos, opções e comandos podem ter sido substituídos; consultar o [README atual](../../README.md) e o [relatório de entrega](../../PHASE4_DELIVERY.md).

# Fase 2 — FastAPI + Codex app-server + Call2Cart MCP

Validado em **16 de novembro de 2026**, Windows/PowerShell, com Codex CLI `0.169.0-alpha.11.1`, Python 3.11.4 e o ambiente existente. Esta integração é experimental e não substitui o agente Ollama da aplicação.

## Resultado e arquitetura

O percurso HTTP real foi executado com pesquisa no Continente e no Pingo Doce, progresso por polling, cancelamento, falha controlada e recuperação:

```text
Cliente HTTP / futuro iPhone
  → FastAPI: /agent/codex/sessions
  → adaptador Python de JSON-RPC/stdio
  → codex app-server: thread efémera + turno
  → Call2Cart MCP: mcp_server.poc (stdio)
  → Microsoft Playwright MCP (stdio)
  → browser local com perfil isolado em memória
  ← eventos de ferramentas + resposta final
```

Não há ciclo de raciocínio, seleção de ferramentas, interpretação de snapshots ou scripts de compras em Python nesta integração. O Codex continua responsável por essas decisões. O adaptador só gere protocolo, eventos, duração e processos.

### Decisão face à Fase 1

`codex exec` já demonstrou navegação autónoma, mas era um processo com um pedido inicial e eventos de saída. Escolheu-se **app-server por tarefa**, com stdio: permite correlacionar pedidos/respostas, receber eventos e enviar `turn/interrupt` sem reconstruir o agente. Não abre portas MCP nem um serviço adicional persistente.

A API antiga já tinha `AgentJob`, `SessionReport`, autenticação Bearer, polling e um bloqueio por processo. Reutilizou-se a autenticação e o formato conceptual do resumo, mantendo o estado Codex separado. As rotas antigas, o agente, Ollama e o frontend foram preservados.

## Ficheiros

| Ficheiro | Responsabilidade |
| --- | --- |
| `agents/codex.py` | Cliente assíncrono app-server, configuração efémera, correlação JSON-RPC, validação do catálogo, interrupção e encerramento. |
| `agents/process.py` | Propriedade da árvore de processos: Job Object Windows, arranque suspenso e terminação de descendentes. |
| `api/codex.py` | Rotas experimentais, um trabalho ativo, estados públicos, progresso determinístico e diagnóstico sem conteúdo do browser. |
| `api/main.py` | Registo das rotas e cancelamento/limpeza durante o shutdown do FastAPI. |
| `mcp_server/poc.py` | Reutilizado da Fase 1; acrescenta só o marcador temporal `tool_started` para verificar cancelamento durante uma chamada real. O proxy normal da app não mudou nesta fase. |
| `tests/fake_codex.py` | Processo simulado do protocolo, sem chamadas ao serviço Codex ou a websites. |
| `tests/test_codex.py` | Testes do protocolo, eventos, timeouts, erros, cancelamento e processos filhos. |
| `tests/test_codex_api.py` | Testes HTTP com agente simulado: autenticação, validação, polling, concorrência e recuperação. |
| `tests/codex_http_smoke.py` | Testes reais opcionais por HTTP e registo de métricas públicas. |
| `.env.example`, `pyproject.toml`, `README.md` | Variáveis, identificação do pacote e instruções. Não foram acrescentadas dependências. |

As alterações e ficheiros da Fase 1 já estavam presentes e por commitar; foram preservados. Não foram feitos commits nem modificações a configurações globais do Codex.

## Protocolo confirmado

Foram consultados os `--help` instalados e gerados os esquemas com:

```powershell
codex --version
codex app-server --help
codex app-server generate-json-schema --experimental --out backend/tests/artifacts/app-server-schema
codex login status
```

Os esquemas gerados ficam ignorados pelo Git. O adaptador usa os nomes/campos efetivamente suportados:

1. `codex app-server --listen stdio://`, com opções `-c` apenas para esse processo.
2. `initialize`, com `clientInfo` e `capabilities.experimentalApi`, seguido de `initialized`.
3. `account/read`, sem atualização explícita de tokens, para exigir autenticação `chatgpt`.
4. `config/read`, sem layers, para desativar nesta thread os MCP/plugins herdados. Os valores não são registados.
5. `thread/start`, com `ephemeral`, `cwd`, `config`, `sandbox`, `approvalPolicy` e `approvalsReviewer`.
6. `mcpServerStatus/list`, associado à thread, antes de permitir o turno. Um catálogo inesperado provoca erro, não navegação por outro mecanismo.
7. `turn/start`, com input textual e `sandboxPolicy` de leitura sem rede para comandos.
8. `item/started`, `item/completed`, `thread/tokenUsage/updated` e `turn/completed`.
9. `turn/interrupt`, com os IDs da mesma thread e turno, durante o cancelamento.

Respostas são associadas por `id`; eventos por `threadId` e `turnId`. Eventos de outra thread/turno são ignorados. O estado final depende de `turn/completed` e da existência de resposta final, nunca apenas do exit code. O teste simulado de processo que sai com código zero sem terminar o turno resulta em `error`.

Pedidos do servidor para ferramentas dinâmicas, dados do utilizador, credenciais ou permissões não são autorizados pelo adaptador; recebem erro de operação não suportada. Não se implementou interface de aprovação.

## Isolamento: o que é imposto e o que não é

### Imposto pela configuração e verificado

- Sandbox nativa `readOnly`, com `networkAccess=false` para comandos. A resposta `thread/start` é verificada antes do turno.
- Ferramentas de terminal, apps, subagentes, hooks, code mode, JS REPL, computer-use, browser-use alternativo, pesquisa web e imagens locais desativados pelas opções nativas. Os plugins herdados são desativados apenas na execução/thread.
- Apenas o MCP `call2cart` pode ter ferramentas no catálogo ativo. Entradas herdadas desativadas podem aparecer com zero ferramentas; não são usadas.
- Lista permitida de **12 ferramentas genéricas**: `browser_navigate`, `browser_navigate_back`, `browser_snapshot`, `browser_find`, `browser_click`, `browser_type`, `browser_press_key`, `browser_select_option`, `browser_hover`, `browser_tabs`, `browser_wait_for`, `browser_close`.
- As três ferramentas de código excluídas na Fase 1 continuam bloqueadas no próprio proxy e no cliente. Upload, chamadas de rede arbitrárias e outras ferramentas desnecessárias não estão na lista do Codex.
- Perfil Playwright isolado, em memória, sem usar a sessão autenticada da aplicação normal.
- O token Bearer do FastAPI e as variáveis `OPENAI_API_KEY`/`CODEX_API_KEY` não são enviados ao processo filho. A autenticação é lida pelo próprio Codex no PC; o código não abre nem copia ficheiros de autenticação.

Um ensaio inicial encontrou `cua_repl` proveniente de um plugin herdado, mesmo após desligar algumas features. A validação do catálogo bloqueou o turno. Desativar também os plugins efetivamente configurados resolveu o problema. Não bastou dizer ao modelo para não usar essas ferramentas.

### Limite importante

**A sandbox do Codex não transforma cliques MCP em ações tecnicamente só de leitura.** Navegar e pesquisar exige ferramentas genéricas que também poderiam interagir com carrinhos. Nesta fase existe uma política curta de consulta pública nas instruções do agente, revisão nativa `auto_review` e recusa pelo adaptador de pedidos de autorização que lhe cheguem. Não há aprovação automática implementada em Python.

Isto não constitui uma prova formal de impossibilidade de mutações no website. Nos testes não houve login, carrinho, favoritos, checkout ou pagamentos; foram feitas apenas consultas públicas e recusa de cookies. A integração destina-se a um PC local e clientes confiáveis com o token. Uma futura integração de carrinho necessita de autorização explícita antes da execução e não pode depender apenas desta política textual ou de anotações de ferramenta.

## Estados, progresso e recursos

As novas rotas são:

```text
POST /agent/codex/sessions
GET  /agent/codex/sessions/{id}
POST /agent/codex/sessions/{id}/cancel
```

Todas reutilizam `CALL2CART_API_TOKEN` e a autenticação Bearer existente. O POST aceita `{"text":"..."}` com 1–2000 caracteres e devolve `202` sem esperar pelo agente. Um segundo trabalho Codex ativo recebe `409`, com `detail.code=codex_busy`. IDs desconhecidos recebem `404`.

O GET contém `id`, `status`, `operations`, `session`, `run_id` e `error_code`. O resultado final está em `session.description`, mantendo a forma do resumo anterior. `products` e `cart` permanecem vazios: nesta fase não se interpretam os snapshots nem se converte a resposta textual em produtos estruturados.

Cada operação tem ID estável, descrição curta, `elapsed_ms`, `status`, ferramenta e duração quando disponível. `item/started` apresenta execução em curso; `item/completed` atualiza a mesma operação para sucesso ou erro. Não se duplicam eventos repetidos. Commentary, deltas de raciocínio, argumentos das ferramentas e snapshots não são enviados ao frontend. O texto final do agente é a resposta pública ao pedido.

O cancelamento muda primeiro para `cancelling`. Se já existir um turno ativo, é enviado `turn/interrupt` e aguardado o evento terminal dentro do prazo. Sem turno, confirmação ou resposta, a árvore é terminada de forma controlada. Só depois da limpeza aparece `cancelled` e é libertado o bloqueio. Se a limpeza falhar, o estado é `error`, não um cancelamento falsamente confirmado. Uma conclusão que já chegou pode vencer uma corrida com o cancelamento.

No Windows, o processo começa com `CREATE_SUSPENDED`, é associado a um Job Object com `KILL_ON_JOB_CLOSE` e só depois é retomado. Isto evita que executáveis intermediários criem filhos antes da associação ao job. A limpeza termina o job e espera pela saída; o teste verifica também que o descendente morreu após falha do processo principal. O Job Object é encerrado pelo sistema se o backend morrer. O ramo POSIX usa um grupo de processos, mas **WSL/Linux não foram validados**.

O backend mantém até 32 sessões recentes em memória e exige **um worker**. Reiniciar o backend perde os IDs; não existe retoma nem recuperação automática. No encerramento normal, as tarefas ativas são interrompidas e limpas. Não há base de dados, filas, WebSockets ou SSE.

### Timeouts

| Variável | Por defeito | Alcance |
| --- | ---: | --- |
| `CALL2CART_CODEX_STARTUP_TIMEOUT` | 90 s | Criação/handshake e início da thread; aplicado às operações de arranque. |
| `CALL2CART_CODEX_RPC_TIMEOUT` | 90 s | Resposta a um pedido JSON-RPC e timeout das ferramentas MCP. |
| `CALL2CART_CODEX_TASK_TIMEOUT` | 900 s | Tarefa completa até conclusão/interrupção. |
| `CALL2CART_CODEX_CANCEL_TIMEOUT` | 15 s | Pedido de interrupção e espera da confirmação terminal. |
| `CALL2CART_CODEX_CLEANUP_TIMEOUT` | 15 s | Espera da terminação do job e, depois, do processo. |

São limites configuráveis, não estimativas de duração. Cancelamento pode somar a espera de interrupção e as etapas de limpeza. Uma criação de processo já iniciada é recolhida antes de a abandonar, para não perder a referência a um filho criado pelo SO. Timeout de execução é `error` com `execution_timeout`; timeout de comunicação é `communication_timeout`; cancelamento solicitado termina como `cancelled` após limpeza.

## Executar e reproduzir no Windows

No PC que já tem o Codex e o ambiente Python preparados, confirmar primeiro `codex login status`: deve indicar ChatGPT. Não é necessária API key nem outro login na loja.

No PowerShell, a partir da raiz:

```powershell
cd backend
# Configura CALL2CART_API_TOKEN no .env local existente, sem o versionar.
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1 --env-file .env
```

Opcionalmente definir `CALL2CART_PLAYWRIGHT_CLI` no `.env` para apontar ao `cli.js` oficial já instalado. Sem essa opção, o proxy utiliza `npx -y @playwright/mcp@0.0.85`; pode necessitar de acesso npm. Os testes reais reutilizaram o pacote 0.0.85 existente na cache, sem instalar dependências.

Noutro PowerShell, com o mesmo token local colocado em `$env:CALL2CART_API_TOKEN`:

```powershell
$headers = @{ Authorization = "Bearer $env:CALL2CART_API_TOKEN" }
$body = @{ text = 'Pesquisa leite meio-gordo no Continente e apresenta três opções com preço e quantidade.' } | ConvertTo-Json
$job = Invoke-RestMethod http://127.0.0.1:8000/agent/codex/sessions -Method Post -Headers $headers -ContentType 'application/json' -Body ([Text.Encoding]::UTF8.GetBytes($body))
Invoke-RestMethod "http://127.0.0.1:8000/agent/codex/sessions/$($job.id)" -Headers $headers
Invoke-RestMethod "http://127.0.0.1:8000/agent/codex/sessions/$($job.id)/cancel" -Method Post -Headers $headers
```

Os pedidos de consulta podem ser repetidos periodicamente; não criam novas chamadas ao modelo. Não é preciso iniciar Ollama para estas rotas.

### Testes automáticos: sem serviço Codex

Em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_codex tests.test_codex_api tests.test_search_policy tests.test_agent_api tests.test_agent_session tests.test_cart_agent tests.test_speech_api -v
```

**59 testes passaram em 9,616 s**, incluindo os 42 anteriores. Os 17 novos cobrem handshake, respostas fora de ordem, eventos duplicados/estranhos, privacidade do progresso, finalização, falhas com exit code zero, erro de protocolo, autenticação, catálogo inseguro, timeouts, cancelamento com/sem confirmação, cancelamento durante inicialização, descendentes após crash, autenticação HTTP, validação, polling e exclusão concorrente.

O teste de morte do processo principal revelou uma corrida real de criação no Windows. Arranque suspenso e associação ao job antes de retomar corrigiram a causa; os testes repetidos e a suite final passaram. Não foi mantido o workaround experimental de acesso ao transporte privado do asyncio. Os diagnósticos temporários não ficaram no código. Permanecem apenas os avisos de depreciação das dependências WebSocket já existentes.

### Testes reais: com ChatGPT e websites

Em `backend/`, o script cria um servidor HTTP temporário em loopback e um token efémero que não imprime. Não precisa do Uvicorn manual em paralelo. Se necessário, passar o caminho local do pacote existente:

```powershell
.\.venv\Scripts\python.exe -u -m tests.codex_http_smoke --playwright-cli '<caminho-local-do-pacote>/cli.js'
.\.venv\Scripts\python.exe -u -m tests.codex_http_smoke --cancel-only --playwright-cli '<caminho-local-do-pacote>/cli.js'
```

O roteiro da [Fase 1](CODEX_MCP_POC.md#configurar-e-reproduzir) inclui a descoberta do `cli.js` na cache npm sem caminhos pessoais versionados. O script também pode omitir `--playwright-cli` quando o percurso `npx` estiver preparado. `--cancel-only` espera por um marcador real de início de chamada dentro do proxy, não apenas pelo evento de aprovação do Codex.

## Resultados reais e desempenho

Foram executadas duas sequências HTTP completas. A tabela usa a segunda, `codex-http-20261116T104008Z`; os tempos incluem preparação e limpeza e são medidos, não estimados:

| Cenário | Resultado | POST inicial | Duração | Chamadas iniciadas / falhadas | Tempo MCP nativo |
| --- | --- | ---: | ---: | ---: | ---: |
| Inicialização, handshake e resposta simples | `completed` | 25,224 ms | 10,129 s | 0 / 0 | 0 |
| Pesquisa Continente + polling | `completed` | 2,799 ms | 71,906 s | 14 / 2 | 12,118 s |
| Cancelamento durante tarefa | `cancelled` | 3,258 ms | 14,090 s | 1 / 0 | Sem conclusão da chamada |
| Morte controlada do app-server próprio | `error` / `process_exit` | 2,807 ms | 0,071 s | 0 / 0 | — |
| Nova tarefa após falha/cancelamento | `completed` | 28,253 ms | 11,714 s | 0 / 0 | 0 |
| Pesquisa Pingo Doce | `completed` | 4,581 ms | 60,034 s | 6 / 0 | 8,212 s |

Uma segunda submissão durante a pesquisa devolveu **409**. O teste fez **443 consultas GET** durante o Continente e **373 no Pingo Doce**, com operações a aparecer e mudar de estado sem IDs duplicados. O maior tempo de GET nesses cenários foi, respetivamente, **79,442 ms** e **58,103 ms**. O resultado final só apareceu depois de encerrados os recursos.

O teste adicional `codex-http-20261116T104329Z` confirmou cancelamento **com a chamada já iniciada no proxy**: `turn/interrupt` confirmado, estado final `cancelled`, recursos fechados e nova tarefa concluída. A observação por polling mediu **343 ms entre pedir cancelamento e observar o estado final limpo**; inclui o intervalo de polling. A tarefa cancelada durou 18,498 s no total e a limpeza medida durou 59 ms. A tarefa de recuperação durou 10,312 s.

As chamadas de snapshot falhadas no Continente ficaram visíveis como `error`, e o Codex continuou por ferramentas de consulta até obter uma resposta. Não foram convertidas em sucesso artificialmente. A causa específica dessas duas falhas não foi guardada: o diagnóstico exclui argumentos, snapshots e mensagens brutas de erro. Uma tarefa `completed` pode conter ferramentas que falharam e foram recuperadas; a UI recebe esses estados separados.

### Respostas observadas

Na segunda execução, o Continente devolveu três opções na resposta final, todas com embalagem de 1 L:

- [Continente Açores com tampa de rosca](https://www.continente.pt/produto/leite-meio-gordo-acores-com-tampa-rosca-continente-8912985.html): 0,87 €;
- [Prado Verde](https://www.continente.pt/produto/leite-meio-gordo-prado-verde-2344144.html): 0,89 €;
- [Vigor fresco](https://www.continente.pt/produto/leite-meio-gordo-fresco-vigor-2211038.html): 1,00 €.

No Pingo Doce, a resposta apresentou UHT meio-gordo Pingo Doce 1 L por 0,85 €, Mimosa 1 L por 0,89 € e sem lactose Pingo Doce 1 L por 1,07 €, com links. Não se validou disponibilidade para uma morada. Estes são resultados daquela sessão, não uma garantia de preço ou disponibilidade atual. A evidência de execução são as chamadas reais de navegação/pesquisa e o resultado do Codex; esta camada não faz validação independente dos produtos.

### Preparação, ferramentas e tokens

No Continente: criação do processo **63 ms**, handshake concluído aos **492 ms**, thread aos **4,159 s**, catálogo verificado aos **7,697 s**, turno iniciado aos **7,724 s**, primeiro evento nativo aos **7,730 s** e primeira ferramenta aos **14,297 s**, desde o início da tarefa. A limpeza final demorou **35 ms**.

No Pingo Doce: criação **46 ms**, handshake aos **326 ms**, catálogo aos **6,353 s**, primeiro evento aos **6,381 s**, primeira ferramenta aos **19,170 s**, limpeza **44 ms**. Estes marcadores são cumulativos, exceto a criação e a duração explícita da limpeza.

O tempo MCP reportado pelo Codex foi 12,118 s e 8,212 s; dentro do proxy foram medidos **12,068 s** e **8,186 s**. Não foi isolado o lançamento do Chromium da navegação, nem a inferência da latência do serviço ou das aprovações. Os artefactos mostram duas inicializações upstream por tarefa com verificação de catálogo; essa preparação adicional não foi otimizada nesta fase. Os marcadores do proxy são relativos a cada processo, não um relógio global único.

| Pesquisa | Input tokens | Input em cache | Output tokens | Reasoning output |
| --- | ---: | ---: | ---: | ---: |
| Continente | 185 903 | 169 344 | 802 | 49 |
| Pingo Doce | 136 096 | 111 488 | 611 | 0 |

São contadores nativos agregados por tarefa; não foram convertidos em custo nem consumo da subscrição. O modelo devolvido pelo app-server foi `gpt-6.1-sol`; não foi imposto outro modelo pelo adaptador.

A Fase 1 demorou 149,282 s para cinco cenários encadeados no mesmo contexto. Aqui há processos/contextos isolados por pedido, validação de catálogo, pedidos diferentes e recuperação de duas ferramentas. **Os números não demonstram uma melhoria de velocidade**. Demonstram que o controlo programático, o progresso e o cancelamento funcionam e permitem comparar execuções futuras em condições equivalentes.

## Diagnósticos e limites

`tests/artifacts/codex-<id>/diagnostic.json` contém apenas tempos, estados, códigos genéricos, nomes/IDs de ferramentas, catálogo permitido e contadores de tokens. Não contém pedido completo, resposta completa, argumentos, cookies, snapshots ou stderr nativo. Os outputs necessários são consumidos pelo Codex durante a tarefa; não são enviados como progresso à API.

O proxy conserva os seus artefactos de diagnóstico locais existentes, ignorados pelo Git; não partilhar essas pastas como relatório. Os scripts de teste guardam respostas públicas e métricas em `codex-http-<data UTC>/results.json`. Nenhum token do HTTP é escrito. A verificação final de processos não encontrou app-servers, proxies ou fixtures ativos desta experiência.

Limites que permanecem:

- CLI/app-server experimental: alterações de protocolo exigem voltar a gerar/conferir os esquemas.
- Apenas Windows e a instalação/autenticação deste PC foram testados; sem instalação limpa, WSL ou iPhone.
- Um worker e uma tarefa Codex ativa; sem coordenação entre processos FastAPI.
- Sem retoma após reinício, seleção de outros agentes, UI móvel, voz nova ou aprovações móveis.
- Resposta final textual; sem extração de produtos estruturados nem verificação independente de todos os dados do agente.
- Sem garantia absoluta de leitura no website; cliques MCP continuam uma capacidade genérica. Não usar esta PoC para autorizar transações.
- O primeiro ensaio de subprocessos dentro da sandbox do ambiente de desenvolvimento foi interrompido; os testes de processos, HTTP e navegação foram executados no ambiente normal com acesso autorizado, sem desativar a sandbox interna do Codex.

## Próxima fase recomendada, não implementada

Antes de permitir carrinho no iPhone, definir uma ação pendente com ID, sessão, produto, quantidade e efeito; exigir confirmação para essa ação exata e expirá-la/cancelá-la quando o contexto muda. A aprovação deve ocorrer antes da execução, com a UI a distinguir proposta, execução e verificação posterior. Checkout e pagamentos continuam excluídos.

Só depois validar o contrato móvel de progresso/cancelamento e decidir, por evidência, se compensa reutilizar um app-server/thread. Manter o agente antigo até esses percursos terem testes reais. A Fase 3 não foi iniciada.

## Referências oficiais

- [Codex app-server](https://developers.openai.com/codex/app-server/), confrontado com os esquemas gerados pela versão instalada.
- [MCP no Codex](https://developers.openai.com/codex/mcp/) e [referência de configuração](https://developers.openai.com/codex/config-reference/).
- [Schema de configuração oficial](https://github.com/openai/codex/blob/main/codex-rs/core/config.schema.json), usado como apoio; o comportamento local e o catálogo efetivo prevaleceram sobre suposições de configuração.
- [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects), [flags de criação](https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags) e [ResumeThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-resumethread).
