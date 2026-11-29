> **Documento histórico.** Regista a implementação e os testes dessa fase. Módulos, opções e comandos podem ter sido substituídos; consultar o [README atual](../../README.md) e o [relatório de entrega](../../PHASE4_DELIVERY.md).

# Fase 1 — Codex + Call2Cart MCP + Playwright

Validação realizada em **16 de novembro de 2026**, Windows/PowerShell. Esta é uma prova de conceito separada da aplicação. Não implementa a Fase 2.

## Resultado

**Os cinco cenários passaram numa execução real do Codex CLI autenticado com ChatGPT**, sem API key, FastAPI, Ollama ou agente Python no percurso. O Codex decidiu as interações com base nas ferramentas e páginas observadas. A pesquisa funcionou no Continente e no Pingo Doce sem scripts específicos dessas lojas.

Foi uma execução sequencial, com a página e o contexto conservados entre cenários. Não são cinco experiências independentes nem uma avaliação estatística de fiabilidade. O teste 4 reutilizou os produtos observados no teste 3 e fez uma consulta adicional ao produto escolhido.

## Implementação existente: análise antes das alterações

- `mcp_client/client.py`: `connect()` inicia `sys.executable -m mcp_server.proxy`, com `cwd=backend`, através do SDK MCP/stdio. Inicializa a ligação e disponibiliza a sessão durante o bloco `async with`; não importa Ollama nem FastAPI. O timeout configurado por pedido é 60 segundos.
- `mcp_server/proxy.py`: encontra `npx` e inicia o pacote oficial `@playwright/mcp@latest`, também por stdio, indicando uma pasta de artefactos. Um `Client` FastMCP é passado a `create_proxy()`. O processo próprio recebe MCP por stdio e encaminha descoberta, ferramentas e resultados. Não implementa ferramentas de navegação.
- `agent/orchestrator.py`: contém o ciclo de decisões/chamadas e importa diretamente `MODEL` e `chat` de `llm/ollama_client.py`. Filtra e modifica esquemas de ferramentas e usa prompts, verificações e ações de recuperação específicos do Continente.
- `agent/guardrails.py`: restringe a primeira navegação à homepage do Continente, a escrita ao campo de pesquisa e os cliques aos controlos de consentimento. Exige referências e snapshots recentes.
- `agent/cart.py`: acrescenta interpretação de artigos, quantidades e controlos do mini-carrinho, com URLs e texto específicos da loja.
- `llm/ollama_client.py`: usa `qwen3:8b` e a API local do Ollama; esta dependência pertence ao agente, não ao proxy.
- `tests/mcp_smoke.py`: usa o cliente existente para descobrir ferramentas, navegar e ler um snapshot; importa também o gravador de artefactos do agente. Não é um teste de decisões autónomas de um LLM.

O código já contém API, sessões e voz, apesar do estado inicial descrito no `AGENTS.md`. Nada disso precisava de ser refeito para esta experiência. A substituição do agente Python na aplicação continua fora desta entrega.

### Sessão: hipótese inicial corrigida por teste

A documentação e a fábrica do FastMCP indicam novos objetos cliente por pedido quando recebem um cliente desligado. Isso sugeriu um risco de perda do browser. **O teste real não confirmou essa perda na instalação atual**: `StdioTransport` tem `keep_alive=True` por defeito e os clientes clonados partilham esse transporte.

`tests/poc_session_probe.py` compara os dois ciclos de vida, usando Playwright oficial e uma página pública:

| Variante | Estado preservado entre navegação e snapshot | Duração medida |
| --- | --- | ---: |
| Cliente inicialmente desligado, como no proxy original | Sim | 1,227 s |
| Cliente explicitamente ligado, como na PoC | Sim | 1,128 s |

Cada variante fez duas chamadas de ferramenta, após descoberta. Os tempos abrangem a preparação e as chamadas até à observação; não incluem todo o fecho posterior. A diferença não demonstra vantagem de desempenho. O modo explícito foi mantido para delimitar o arranque, a propriedade e o encerramento do processo. Não se apresenta como correção de uma falha comprovada do proxy original.

## Alterações mínimas

| Ficheiro | Alteração e motivo |
| --- | --- |
| `backend/mcp_server/proxy.py` | Extrai `build_playwright_client()`, permitindo argumentos opcionais e um `cli.js` oficial já instalado. `build_proxy()` conserva o comando, os argumentos e a estratégia originais por defeito. |
| `backend/mcp_server/poc.py` | Entrada opcional que reutiliza esse cliente e `create_proxy()`, mantém uma ligação upstream explícita, serializa chamadas e grava tempos sem argumentos ou conteúdo das páginas. Fecha explicitamente o cliente/transporte. |
| `backend/tests/codex_poc.py` | Configura o projeto, executa o CLI nativo uma vez com os cinco pedidos e analisa os eventos JSONL. Não contém ciclo de Tool Calling nem decisões de navegação. |
| `backend/tests/poc_session_probe.py` | Diagnóstico pequeno e reproduzível da manutenção do estado do browser. |
| `.gitignore` | Ignora `.codex/config.toml`, que contém os caminhos absolutos gerados apenas para esta máquina. Os artefactos já eram ignorados. |
| `README.md` | Liga este relatório e os comandos da PoC. |

Não foram alterados frontend, contratos HTTP, agente, políticas de carrinho, dependências ou configuração global do Codex. Não foram instalados frameworks, pacotes Python ou browsers adicionais. Reutilizou-se o pacote Playwright MCP 0.0.85 já instalado na cache npm.

### Ferramentas e isolamento

A PoC usa `--isolated --headless --no-webmcp --codegen none`. O perfil fica em memória, separado do perfil autenticado utilizado pela aplicação. Não se guardam cookies ou credenciais no relatório. A aplicação normal mantém os seus argumentos anteriores.

Foram descobertas **23 ferramentas**:

```text
browser_close, browser_resize, browser_console_messages,
browser_handle_dialog, browser_emulate_media, browser_file_upload,
browser_drop, browser_find, browser_fill_form, browser_press_key,
browser_type, browser_navigate, browser_navigate_back,
browser_network_requests, browser_network_request,
browser_take_screenshot, browser_snapshot, browser_click,
browser_drag, browser_hover, browser_select_option,
browser_tabs, browser_wait_for
```

`browser_evaluate`, `browser_run_code` e `browser_run_code_unsafe` são desativadas no servidor através de `Visibility` e também na configuração Codex. Um teste final por stdio verificou que não aparecem na descoberta e que chamadas diretas a esses nomes devolvem erro. Nenhum código de browser foi executado por essas ferramentas.

Navegação, cliques e escrita continuam genéricos. A restrição a consulta pública, sem login/carrinho/pagamentos, é uma instrução da experiência ao Codex; **este modo não é um servidor tecnicamente limitado a leitura**. Não deve ser exposto a clientes não confiáveis. Não foi criada uma nova política específica do Continente.

## Configurar e reproduzir

Versões verificadas: Windows, Python 3.11.4, Node 22.20.0, Codex CLI `0.169.0-alpha.11.1`, FastMCP 4.1.5, SDK MCP 2.3.0, Playwright MCP 0.0.85. O identificador do modelo usado pelo CLI não veio nos eventos guardados; não foi imposto um modelo diferente.

No PowerShell, a partir da raiz do repositório:

```powershell
codex --version
codex login status
.\backend\.venv\Scripts\python.exe backend/tests/codex_poc.py configure
codex mcp get call2cart_poc
.\backend\.venv\Scripts\python.exe -u backend/tests/codex_poc.py run
```

`login status` respondeu `Logged in using ChatGPT`. Não é necessário abrir, copiar ou enviar ficheiros de autenticação. O comando `configure` é para a primeira configuração; recusa duplicar uma secção existente para preservar alterações locais.

O comando de arranque gerado é o Python de `backend/.venv`, com `args = ["-m", "mcp_server.poc"]`, `cwd` absoluto de `backend` e timeouts de 90 segundos. Os caminhos são resolvidos a partir do próprio script e escritos apenas em `.codex/config.toml`, ignorado pelo Git. Nenhum caminho desta máquina é necessário nos ficheiros versionados.

Sem `--playwright-cli`, o servidor usa `npx -y @playwright/mcp@0.0.85`, que pode precisar de rede/cache e instalação npm. Esse caminho de aquisição não foi validado nesta execução; usou-se o `cli.js` distribuído pelo pacote oficial já existente. Para reproduzir o caminho efetivamente testado sem escrever um caminho pessoal no código:

```powershell
$npmCache = (npm.cmd config get cache).Trim()
$pocCli = Get-ChildItem -LiteralPath (Join-Path $npmCache '_npx') -Directory |
    ForEach-Object { Join-Path $_.FullName 'node_modules/@playwright/mcp/cli.js' } |
    Where-Object {
        (Test-Path -LiteralPath $_) -and
        ((Get-Content -LiteralPath (Join-Path (Split-Path $_) 'package.json') -Raw |
            ConvertFrom-Json).version -eq '0.0.85')
    } | Select-Object -First 1
if (-not $pocCli) { throw 'Playwright MCP 0.0.85 não encontrado nesta cache npm.' }

# configure só se a secção ainda não existir:
# .\backend\.venv\Scripts\python.exe backend/tests/codex_poc.py configure --playwright-cli $pocCli
.\backend\.venv\Scripts\python.exe -u backend/tests/codex_poc.py run --playwright-cli $pocCli
```

O teste usa `codex exec --json --ephemeral --approve-for-me`, com as opções MCP fornecidas por `-c`, o diretório do projeto e o pedido por stdin. `--ignore-user-config` conserva a autenticação mas evita carregar os servidores MCP globais. As opções de invocação permitem executar mesmo quando o CLI considera a configuração local do projeto não confiável; não foi alterada a confiança global ou persistente.

Para usar a configuração local numa sessão interativa `codex`, o projeto tem de ser considerado confiável pelo Codex. Depois de rever a configuração, iniciar o CLI no projeto e seguir o seu fluxo normal de confiança; `/mcp` mostra os servidores ativos. A descoberta nesta conversa desktop não foi recarregada: a validação foi feita através do CLI nativo, não pela interface de ferramentas desta conversa.

`codex mcp add` também existe, mas o `--help` instalado não apresenta uma opção de âmbito de projeto. Preferiu-se gerar `.codex/config.toml` e evitar uma inscrição global. Não usar `codex mcp remove` para gerir esta secção local; editá-la/removê-la no ficheiro local.

O Codex inicia o proxy e este inicia o Playwright por stdio; não é preciso arrancar FastAPI ou Ollama. Não executar o proxy manualmente no mesmo terminal de teste. O runner espera pelo CLI e fecha a sua árvore de processos no timeout de 900 segundos. O pedido limita a navegação a 40 chamadas e 12 minutos por instrução; o limite de chamadas não é imposto por um novo orquestrador. Para parar manualmente, usar `Ctrl+C`; o `finally` do runner termina a árvore desta execução. Não há endpoint HTTP MCP nem portas públicas.

Os resultados ficam numa pasta `backend/tests/artifacts/codex-poc-<data UTC>/`:

- `events.jsonl`: eventos nativos do Codex com tempo decorrido, chamadas e resultados públicos;
- `stderr.log`: diagnósticos do CLI;
- `answer.md`: resposta final;
- `run.json`: duração total e código de saída;
- `summary.json`: tempos por cenário, chamadas, tokens e métricas do proxy;
- `playwright/metrics.jsonl`: preparação, descoberta e tempos das ferramentas sem argumentos/conteúdo.

Estes artefactos são locais e ignorados. O código de saída do CLI indica a execução do processo, não o sucesso dos cenários; conferir os marcadores e a evidência das ferramentas. Para voltar a analisar uma pasta existente:

```powershell
.\backend\.venv\Scripts\python.exe backend/tests/codex_poc.py summarize --run-dir <pasta-da-execucao>
```

Para repetir apenas a comparação do ciclo de vida, com `$pocCli` definido como acima:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m tests.poc_session_probe --playwright-cli $pocCli
Pop-Location
```

## Resultados e evidência pública

Execução principal: `codex-poc-20261116T100138Z`, iniciada às 10:01:38 UTC/Lisboa. Duração total do processo: **149,282 s**, incluindo arranque e resposta final. Os intervalos abaixo são medidos entre os marcadores de início/fim recebidos nos eventos do Codex; incluem interpretação e feedback. Não são apenas latência do website.

| Teste | Resultado | Duração | Chamadas MCP | Tempo das chamadas visto pelo Codex | Tempo dentro do proxy |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 — Ligação, example.com e snapshot posterior | Passou | 19,012 s | 2 | 5,305 s | 1,304 s |
| 2 — Homepage e campo de pesquisa Continente | Passou | 33,638 s | 5 | 17,607 s | 7,857 s |
| 3 — Pesquisa de leite meio-gordo | Passou | 19,936 s | 3 | 6,778 s | 2,467 s |
| 4 — Comparação por litro, incluindo conjuntos | Passou | 6,920 s | 1 | 0,315 s | 0,309 s |
| 5 — Pesquisa pública no Pingo Doce | Passou | 40,904 s | 6 | 17,929 s | 8,801 s |
| **Total de chamadas** | **17/17 sem erro de ferramenta** | — | **17** | **47,933 s** | **20,738 s** |

1. **Ligação:** `browser_navigate` abriu example.com e `browser_snapshot` manteve URL, título e conteúdo. A descoberta automática do CLI apresentou 23 ferramentas; não foi necessário passar esquemas manualmente.
2. **Homepage:** o Codex identificou campanhas/categorias/produtos e o campo «Introduza o termo que deseja pesquisar». Escolheu `browser_click` e snapshots direcionados para personalizar e recusar cookies opcionais, sem referências predefinidas no pedido.
3. **Pesquisa:** usou a referência observada em `browser_type` com submissão. A página anunciou 44 produtos. Usou `browser_find` e `browser_snapshot` direcionado para recolher os dados abaixo. Os preços fragmentados no snapshot foram conferidos com as linhas reais das ferramentas, distinguindo PVPR do valor atual.
4. **Comparação:** confirmou por snapshot o cartão Gresso e limitou a conclusão aos artigos observados, distinguindo UHT comum de fresco, sem lactose, biológico e de cabra. Não examinou todos os resultados.
5. **Generalização:** navegou para Pingo Doce, encontrou o campo de pesquisa, recusou cookies opcionais e pesquisou o mesmo texto. A página anunciou 25 resultados. Não pediu autenticação, morada ou escolha de região no percurso observado. [Página de resultados observada](https://www.pingodoce.pt/on/demandware.store/Sites-pingo-doce-Site/default/Search-Show?q=leite+meio-gordo).

| Produto observado | Embalagem | Total observado | Preço por litro |
| --- | --- | ---: | ---: |
| [Mimosa UHT meio-gordo](https://www.continente.pt/produto/leite-uht-meio-gordo-mimosa-4421406.html) | 6 × 1 L | 5,40 € | 0,90 €/L observado |
| [Continente UHT meio-gordo](https://www.continente.pt/produto/leite-uht-meio-gordo-continente-8504295.html) | 6 × 1 L | 5,10 € | 0,85 €/L observado |
| [Mimosa UHT meio-gordo](https://www.continente.pt/produto/leite-uht-meio-gordo-mimosa-2210946.html) | 1 L | 0,90 € | 0,90 €/L calculado: 0,90 ÷ 1 |
| [Gresso UHT meio-gordo](https://www.continente.pt/produto/leite-uht-meio-gordo-gresso-7599915.html) | 8 × 1 L | 6,64 € | **0,83 €/L observado** |
| Pingo Doce UHT meio-gordo, nos resultados públicos acima | 1 L | 0,85 € | 0,85 €/L observado |

O Gresso foi o menor preço por litro entre os produtos consultados no Continente. Os preços refletem a sessão/região predefinida que o website apresentou e podem mudar. Não foi introduzida localização pessoal nem verificada disponibilidade para entrega a uma morada. Os dados do Pingo Doce comprovam generalização da pesquisa, não uma comparação global entre lojas.

### Onde foi gasto o tempo

- Importação/preparação Python: **1,900 s** desde a entrada no módulo até ao marcador posterior às importações. Não mede o arranque do executável Python pelo sistema operativo.
- Arranque do processo Playwright MCP e ligação interna: **0,351 s**, com o `cli.js` local já instalado. Não inclui o lançamento do browser.
- Início do servidor proxy: marcador aos **2,297 s**; primeira descoberta concluída aos **2,315 s**, contados desde a entrada no módulo. A descoberta demorou **11,329 ms**.
- Primeira navegação: **1,285 s dentro do proxy**, incluindo o arranque tardio do browser e a navegação. Não foi possível separar lançamento do Chromium e rede com estes registos.
- Total dentro das 17 chamadas do proxy: **20,738 s**. Inclui encaminhamento, Playwright, browser e espera pelo website.
- Total das chamadas observado pelo CLI: **47,933 s**. A diferença de **27,195 s** inclui aprovação automática/transporte e processamento no cliente; não há instrumentação para distribuir essa diferença entre componentes.
- Os restantes **101,349 s** do processo incluem preparação, inferência, comunicação com o serviço do Codex, processamento de eventos e geração da resposta. Não é uma medição isolada do LLM.

O Codex devolveu `input_tokens=881237`, `cached_input_tokens=828544`, `cache_write_input_tokens=0`, `output_tokens=2183` e `reasoning_output_tokens=141`. São os contadores agregados exatos do CLI; não há separação por cenário ou chamada ao modelo. A diferença aritmética entre input e cached input é 52 693. Não se converteram estes contadores em custo nem em consumo da subscrição. Snapshots grandes e contexto repetido contribuem para volume elevado; esta execução não isola o peso de cada origem.

### Falhas, repetições e configuração

- O primeiro ensaio do proxy normal ficou à espera de `npx @latest` no ambiente restrito e foi interrompido. `npx --offline @playwright/mcp@0.0.85 --version` respondeu `ENOTCACHED` nessa sandbox. A cache do utilizador fora da sandbox já continha o pacote; usar o `cli.js` existente evitou instalação/consulta npm. Não se atribui esse bloqueio ao website ou ao agente.
- Uma invocação colocou `--ignore-user-config` antes de `exec`; o CLI rejeitou-a. Foi corrigida com base no `--help` instalado.
- O CLI dentro da sandbox não conseguiu abrir o seu estado local/iniciar o app-server (`Access denied`). A execução no ambiente normal ultrapassou esse bloqueio.
- A primeira execução externa descobriu ferramentas, mas a navegação foi recusada com `MCP tool call requires approval, but approval policy is never`. **Isto era uma incompatibilidade da política não interativa, não uma rejeição por conteúdo de uma revisão automática.** Durou 29,943 s, teve uma tentativa e nenhuma navegação executada.
- `--approve-for-me` é a opção nativa usada na execução válida. O CLI rejeita combiná-la com `--sandbox`; o runner usa a opção isoladamente, mantendo a sandbox e a revisão automática que ela configura. Não usa bypass de permissões.
- Na execução válida não houve chamadas falhadas ou novas tentativas de ações falhadas. O snapshot completo da homepage excedeu o limite de apresentação; o Codex recuperou o conteúdo necessário com `browser_find` e snapshots de regiões. Não houve recuperação programada por código da loja.
- Foram reportados avisos/erros de consola das lojas; não impediram as pesquisas e não foram diagnosticados individualmente. Não foram observados CAPTCHA ou bloqueio de autenticação. Isto não garante que nunca ocorram.
- A comparação de sessões começou com uma expectativa errada de perda de estado e uma asserção falhou. Corrigiu-se o diagnóstico após observar que ambos os modos mantêm estado; não se alterou o proxy normal para corrigir uma falha inexistente. A saída do diagnóstico também foi ajustada para não falhar com caracteres fora de cp1252 no Windows.

## Verificações adicionais

- **42 testes existentes passaram**, em 6,076 s: `tests.test_search_policy`, `tests.test_agent_api`, `tests.test_agent_session`, `tests.test_cart_agent` e `tests.test_speech_api`. Usam mocks/servidores locais; não executam compras reais nem dependem de Ollama real. O primeiro ensaio de discovery dentro da sandbox foi interrompido após erro no servidor HTTP local; o comando abaixo passou no ambiente normal.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m unittest tests.test_search_policy tests.test_agent_api tests.test_agent_session tests.test_cart_agent tests.test_speech_api -v
Pop-Location
```

- O diagnóstico de sessões passou nos dois modos, com quatro chamadas públicas no total.
- Um teste final da entrada `mcp_server.poc` pelo SDK/stdio, após o ajuste de encerramento, confirmou: 23 ferramentas, recusa das três ferramentas de código por chamada direta, navegação/snapshot na mesma página e marcador `proxy_stopped` depois de fechar a ligação. Duração total: **3,963 s**. Resultado local: `tests/artifacts/poc-final-transport/result.json`.
- A compilação Python dos módulos alterados passou. Os processos MCP/Playwright desta experiência já tinham terminado na verificação final de processos.
- A inspeção das chamadas executadas mostrou apenas navegação, leitura, pesquisa e cliques de consentimento. Não houve login, alterações ao carrinho/favoritos, checkout ou pagamentos. A configuração local e os artefactos estão ignorados pelo Git.

## Avaliação técnica e recomendações para a Fase 2

**A direção é viável para continuar a experiência.** O MCP existente já é independente do fornecedor: o Codex falou diretamente com o proxy sem usar o cliente da aplicação, o agente Python, Ollama ou FastAPI. Reutilizar um agente existente eliminou do percurso de teste as políticas por referência, esquemas reescritos e recuperações específicas da loja. A generalização ao Pingo Doce é evidência útil de navegação genérica.

Esta prova **não demonstra superioridade de velocidade ou fiabilidade** face a Ollama: não houve comparação controlada dos mesmos pedidos, repetições, modelos e contexto. Há uma execução bem-sucedida, 17 chamadas sem falha e tempos que permitem iniciar essa comparação. Também não valida integração no iPhone, confirmações de carrinho, cancelamento móvel ou persistência entre processos Codex.

Para uma Fase 2 futura, sem a implementar agora:

1. Manter o proxy separado do adaptador do agente. Decidir se a sessão dura por tarefa ou por conversa; não partilhar um único browser entre utilizadores. A persistência atual só cobre o processo de teste.
2. Comparar `codex exec`/retoma com o protocolo oficial do Codex app-server para sessões, eventos, cancelamento e aprovações. Confirmar suporte da autenticação ChatGPT nesse contexto antes de escolher o adaptador FastAPI. Não reconstruir o ciclo de raciocínio.
3. Definir propriedade e encerramento dos processos, timeout global, cancelamento e limites de chamadas/contexto. Tratar desconexões e alterações no catálogo explicitamente.
4. Manter ferramentas genéricas, excluindo execução de código quando desnecessária. Separar autorização de ações do transporte MCP e associar futuras confirmações à sessão/ação pendente. A proibição por prompt usada nesta PoC não substitui uma fronteira de autorização para carrinho/pagamentos.
5. Fixar versões reproduzíveis e preparação npm/browser; comparar snapshots direcionados/`browser_find` para reduzir contexto sem perder evidência dos preços. Medir novamente com e sem cache e repetir cenários antes de concluir ganhos.
6. Preservar o agente atual até existir integração alternativa testada. Não acrescentar HTTP persistente ao MCP só por antecipação; stdio por tarefa já funcionou. Se houver necessidade real de partilha, escolher transporte local com isolamento e autorização.

## Fontes oficiais consultadas

- [Codex MCP](https://developers.openai.com/codex/mcp/): stdio, configuração local de projeto e descoberta pelo cliente.
- [Configuração Codex](https://developers.openai.com/codex/config-reference/): `cwd`, timeouts, ferramentas desativadas e políticas de aprovação. Comandos confrontados com `codex --help`, `codex exec --help`, `codex mcp --help` e `codex mcp add --help` da versão instalada.
- [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp): argumentos e ferramentas, confrontados com `cli.js --help` do pacote 0.0.85 instalado.
- [FastMCP Proxy Provider](https://gofastmcp.com/docs/servers/providers/proxy): `create_proxy()` e clientes já ligados. A semântica concreta de transporte foi confirmada no código instalado e por teste, não inferida só da documentação.
- [MCP transports](https://modelcontextprotocol.io/specification/latest/basic/transports) e [compatibilidade de versões](https://modelcontextprotocol.io/specification/latest/basic/lifecycle): stdio e compatibilidade com inicialização de versões anteriores. Não foi necessário implementar negociação própria.
