> **Documento histórico.** Regista a implementação e os testes dessa fase. Módulos, opções e comandos podem ter sido substituídos; consultar o [README atual](../../README.md) e o [relatório de entrega](../../PHASE4_DELIVERY.md).

# Fase 3.1 — Perfil persistente e preparação de login manual

Validado em **16 de novembro de 2026**, Windows/PowerShell. Implementação e testes técnicos concluídos; **login manual no Continente e reutilização de autenticação real pendentes**, conforme a opção escolhida pelo utilizador. Não foi iniciada a Fase 3.2.

## Análise inicial e opções verificadas

A Fase 2 iniciava um app-server por tarefa. `agents/codex.py` configurava `mcp_server.poc`, que reutiliza `build_playwright_client()` de `mcp_server/proxy.py`. Os argumentos do Playwright eram `--isolated --headless --no-webmcp --codegen none`: estado em memória, perdido ao fechar o browser. O proxy normal utilizado pelo agente antigo tem outro arranque e foi preservado.

O executável local do pacote oficial respondeu **Playwright MCP 0.0.85**. O seu `--help` confirma `--isolated`, `--user-data-dir`, `--headless`, `--snapshot-mode`, `--image-responses` e `--redact-url-params`. As opções foram confrontadas com a documentação oficial e o código da dependência instalada; **não foi feita qualquer atualização ou instalação de dependências**.

Na versão instalada, a ausência de `--headless` abre uma janela visível. O browser predefinido é Chrome, da família Chromium, como nas fases anteriores; não se instalou um browser diferente. `--user-data-dir` permite escolher explicitamente o perfil e não deve ser combinado com `--isolated`.

A verificação do catálogo feita pelo app-server continua a provocar duas inicializações upstream MCP nos registos, como na Fase 2. A descoberta não inicia um browser: o lançamento é tardio, quando é chamada uma ferramenta de navegação. Os testes persistentes não mostraram acesso simultâneo ao perfil durante essa descoberta. Não se introduziu um serviço HTTP MCP nem um processo permanente para tentar otimizar isto.

O Job Object do Windows já garantia a limpeza da árvore, mas a terminação forçada não era o caminho adequado para fechar normalmente um perfil. O modo persistente passa primeiro pelo fecho explícito do browser; o Job Object continua como garantia de limpeza após falha/cancelamento.

## Solução e ficheiros

| Ficheiro | Alteração nesta fase |
| --- | --- |
| `mcp_server/browser_profile.py` | Configuração dos modos, diretório dedicado, marcador de propriedade e exclusividade entre tarefas/preparação. Sem dependência do Codex. |
| `mcp_server/poc.py` | Parametriza o cliente existente, aplica as opções de privacidade persistentes e continua a encaminhar ferramentas oficiais. |
| `mcp_server/prepare_browser.py` | Comando local de preparação com janela visível, sem LLM; aguarda Enter e fecha o browser/MCP. |
| `agents/codex.py` | Configuração por ambiente, posse do perfil durante a tarefa, fecho normal via app-server, descarga da thread e limpeza dos temporários. |
| `.env.example` | Documenta o modo e o diretório opcionais. |
| `tests/test_browser_profile.py` | Nove testes novos, sem contas ou serviço Codex real. |
| `tests/fake_codex.py` | Acrescenta os métodos de protocolo usados no novo encerramento; não altera os critérios dos testes antigos. |
| `tests/browser_profile_smoke.py` | Página local controlada e testes reais de persistência, isolamento, cancelamento, conflito e preparação visível. |
| `README.md`, `README2.md` | Ligações para este procedimento. |

Não foram alterados o frontend, os contratos HTTP, o agente Ollama, as suas guardrails, a gestão de carrinho ou as dependências. `agents/process.py` continua a fornecer a gestão de processos validada na Fase 2.

### Modos

| Configuração | Isolado | Persistente |
| --- | --- | --- |
| `CALL2CART_CODEX_BROWSER_MODE` | `isolated` — predefinição | `persistent` |
| Perfil | Memória, `--isolated` | Disco, `--user-data-dir` |
| Estado entre tarefas | Não reutilizado | Reutilizado enquanto válido |
| Browser das tarefas HTTP | Headless | Headless |
| Preparação manual | Não aplicável | Visível, através do comando dedicado |

No Windows, o diretório predefinido é **`%LOCALAPPDATA%\Call2Cart\browser-profile`**, fora do repositório e independente dos perfis pessoais, dos diretórios por execução e dos perfis de outros clientes MCP.

`CALL2CART_CODEX_BROWSER_PROFILE_DIR` permite escolher outro caminho local. Usar uma pasta nova, vazia e privada, fora do repositório. A implementação recusa caminhos dentro do repositório e não adota diretórios não vazios sem o marcador `.call2cart-profile`, para evitar reutilizar acidentalmente um perfil pessoal. Não copia cookies ou storage state de perfis anteriores.

O diretório é criado quando necessário. O marcador contém apenas metadados de propriedade, sem informação de sessão. No diretório pai existe um ficheiro adjacente `<nome-do-perfil>.call2cart-lock`, com um byte não sensível. O bloqueio é do sistema operativo, liberto ao fechar o handle ou terminar o processo. A presença desse ficheiro, por si só, não significa que o perfil esteja ocupado. Não se apagam nem se alteram locks internos do Chromium.

O bloqueio cobre as tarefas Codex e o comando de preparação, incluindo processos independentes. Um conflito nestes clientes produz `profile_busy`, com mensagem curta em português, antes de iniciar o Codex. Se um cliente externo abrir diretamente o mesmo perfil, o próprio Chromium rejeita a segunda instância; o proxy traduz essa falha para uma mensagem de perfil ocupado, sem expor o caminho no resultado. Não há fallback silencioso para outro perfil.

### Encerramento

No modo persistente, o adaptador pede **apenas para limpeza** `browser_close` através do método oficial `mcpServer/tool/call` do app-server, associado à thread e ao MCP Call2Cart. Não utiliza esse método para navegar ou escolher ações de compras. Os campos foram confirmados nos esquemas da versão instalada.

Depois envia `thread/unsubscribe`, com `thread_unload_delay_secs=0` configurado apenas nessa execução, e espera `thread/closed`. Fecha stdio e aguarda o processo. O Job Object continua a terminar quaisquer descendentes restantes, incluindo durante erros e cancelamentos. O diretório persistente nunca é eliminado por esta limpeza.

Os testes reais observaram `browser_close_ack=true`, `thread_unloaded=true` e `resources_closed=true` nas tarefas persistentes concluídas e canceladas. Uma nova tarefa inicia outro app-server/MCP/browser, reutilizando o mesmo diretório.

## Configurar e fazer login manual

Os comandos seguintes são para PowerShell, em `backend/`. Não se deve fazer login com uma tarefa Codex ativa no mesmo perfil.

```powershell
cd backend
$env:CALL2CART_CODEX_BROWSER_MODE = 'persistent'
# Opcional; deixar por definir usa o mesmo caminho automaticamente:
$env:CALL2CART_CODEX_BROWSER_PROFILE_DIR = Join-Path $env:LOCALAPPDATA 'Call2Cart\browser-profile'

.\.venv\Scripts\python.exe -m mcp_server.prepare_browser
```

Sem `CALL2CART_PLAYWRIGHT_CLI`, o comando usa o pacote oficial por `npx`. Os testes reutilizaram o `cli.js` 0.0.85 já instalado na cache npm. Para usar esse percurso sem caminhos pessoais escritos no código:

```powershell
$npmCache = (npm.cmd config get cache).Trim()
$pocCli = Get-ChildItem -LiteralPath (Join-Path $npmCache '_npx') -Directory |
    ForEach-Object { Join-Path $_.FullName 'node_modules/@playwright/mcp/cli.js' } |
    Where-Object {
        (Test-Path -LiteralPath $_) -and
        ((Get-Content -LiteralPath (Join-Path (Split-Path $_) 'package.json') -Raw |
            ConvertFrom-Json).version -eq '0.0.85')
    } | Select-Object -First 1
if (-not $pocCli) { throw 'Playwright MCP 0.0.85 não encontrado nesta cache.' }
$env:CALL2CART_PLAYWRIGHT_CLI = $pocCli
.\.venv\Scripts\python.exe -m mcp_server.prepare_browser
```

O comando abre a homepage do Continente numa janela Chrome/Chromium visível. **Introduzir as credenciais apenas nessa janela**, concluir as verificações do site e aguardar o fim do login. Não introduzir credenciais no terminal, na conversa, no pedido HTTP ou em ficheiros da aplicação. Quando terminar, premir **Enter no terminal** para fechar o browser e o MCP. O comando não consulta nem confirma a identidade autenticada; a mensagem final confirma apenas o encerramento e a conservação do perfil.

O comando lê variáveis do ambiente do terminal, **não carrega automaticamente `backend/.env`**. Os argumentos locais `--profile-dir`, `--playwright-cli` e `--url` permitem preparar/testar outro diretório ou página; não são novos parâmetros HTTP.

Na mesma janela PowerShell, depois de fechar a preparação:

```powershell
codex login status
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1 --env-file .env
```

O `.env` continua a fornecer `CALL2CART_API_TOKEN`. Variáveis já definidas no terminal têm prioridade sobre os valores do `.env`. Em alternativa, colocar `CALL2CART_CODEX_BROWSER_MODE=persistent` no `.env` local e deixar o diretório vazio para usar o predefinido. Reiniciar o backend após alterar a sua configuração. Não é necessário manter a janela de login ou qualquer processo de browser sempre aberto.

### Verificação futura da autenticação — pendente

Depois do login e encerramento manual, iniciar uma nova tarefa pelas mesmas rotas. Num terminal cliente com o token local definido no ambiente:

```powershell
$headers = @{ Authorization = "Bearer $env:CALL2CART_API_TOKEN" }
$text = 'Abre a homepage do Continente e verifica se existem controlos que indiquem sessão autenticada. Não faças login nem alteres o carrinho. Responde apenas AUTENTICADO ou NAO_CONFIRMADO; não incluas nomes, emails ou identificadores da conta.'
$body = @{ text = $text } | ConvertTo-Json
$job = Invoke-RestMethod http://127.0.0.1:8000/agent/codex/sessions -Method Post -Headers $headers -ContentType 'application/json' -Body ([Text.Encoding]::UTF8.GetBytes($body))
Invoke-RestMethod "http://127.0.0.1:8000/agent/codex/sessions/$($job.id)" -Headers $headers
```

Repetir o GET até terminar. O resultado está em `session.description`; `NAO_CONFIRMADO` não deve ser transformado em sucesso. Validar com controlos de conta não sensíveis, sem guardar snapshots ou dados pessoais. Este procedimento **não foi executado com uma conta real nesta entrega**. Se a sessão expirar ou o website pedir nova autenticação, repetir a preparação manual, sem automatizar passwords ou verificações.

Para voltar ao comportamento anterior, configurar `CALL2CART_CODEX_BROWSER_MODE=isolated` e reiniciar o backend. O perfil em disco permanece intacto, mas não é usado nesse modo.

## Testes executados

### Automáticos

Em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_browser_profile tests.test_codex tests.test_codex_api tests.test_search_policy tests.test_agent_api tests.test_agent_session tests.test_cart_agent tests.test_speech_api -v
```

**68 testes passaram em 14,436 s**, incluindo os 59 anteriores. Os nove novos verificam modos mutuamente exclusivos, preparação visível, rejeição de perfis no repositório/pessoais, conflito entre processos independentes e reutilização após desbloqueio, variáveis/configuração MCP, limpeza persistente, erro de perfil ocupado antes do arranque e proibição de snapshots para ficheiro. Os testes antigos não foram reescritos para esconder incompatibilidades.

O diagnóstico original da Fase 1, `tests.poc_session_probe`, também passou: quatro chamadas de navegação/snapshot em modo isolado, com retenção do estado da mesma sessão nas duas variantes do cliente. Não testa armazenamento em disco; esse é o cenário separado abaixo.

### Reais, sem contas

```powershell
.\.venv\Scripts\python.exe -u -m tests.browser_profile_smoke --playwright-cli $pocCli
.\.venv\Scripts\python.exe -u -m tests.browser_profile_smoke --prepare-only --playwright-cli $pocCli
.\.venv\Scripts\python.exe -u -m tests.browser_profile_smoke --conflict-only --playwright-cli $pocCli
```

A página de teste é servida temporariamente em loopback, sem dependências adicionais. O seu próprio botão grava um marcador não sensível em localStorage. Ao carregar ou guardar, a página comunica ao servidor de teste apenas um booleano que diz se o marcador esperado está presente. Isto fornece evidência independente da afirmação do modelo. Não se executa JavaScript arbitrário por ferramenta MCP: o JavaScript pertence à própria página controlada.

Execução principal: `tests/artifacts/browser-profile-20261116T111018Z/results.json`.

| Cenário | Evidência | Resultado | Duração total |
| --- | --- | --- | ---: |
| Isolado antes | Página comunicou marcador ausente | Passou | 20,407 s |
| Persistente: gravação pela UI | Codex escreveu no campo e clicou; página comunicou ausente → presente | Passou | 33,343 s |
| Persistente: nova tarefa independente | Só navegação/leitura; página comunicou presente | Passou | 21,485 s |
| Isolado depois | Mesmo URL, mas página comunicou ausente | Passou | 20,580 s |
| Cancelamento persistente | Cancelado durante uma navegação controlada; perfil conservado e processos fechados | Passou | 19,245 s |
| Persistente após cancelamento | Nova tarefa leu o marcador anterior | Passou | 26,087 s |
| Perfil ocupado | Dois processos MCP independentes; a segunda navegação foi rejeitada pelo Chromium | Passou | Não cronometrado separadamente |

O GET de cancelamento só foi observado como final após a limpeza. O intervalo medido entre pedir cancelamento e observar o estado limpo foi **484 ms**, incluindo polling. O diretório persistente continuava no disco; a tarefa seguinte reutilizou-o sem apagar locks ou ficheiros do browser. O servidor lento existe apenas no teste e é libertado quando é pedido cancelamento; não há esperas artificiais no fluxo normal.

No conflito, verificou-se também que o primeiro browser continuava a apresentar o mesmo estado antes/depois da tentativa rejeitada. Há ainda um teste automatizado de exclusividade do próprio Call2Cart entre dois processos, complementar ao bloqueio nativo do Chromium.

O comando de preparação abriu uma janela visível na página local e fechou browser/MCP com código zero, em **5,650 s**. Não introduziu credenciais nem validou login. Os perfis usados por estes testes eram temporários dedicados, fora do repositório; foram eliminados pelo próprio contexto de teste no fim. O perfil de utilização real não foi eliminado nem preenchido com dados de teste.

Um primeiro ensaio falhou porque o agente terminou sem ferramentas e a página não observou a gravação. Não foi contado como sucesso. A política anterior era de consulta pública; foi acrescentada uma exceção curta para o marcador sem dados sensíveis numa página local controlada, explicitamente pedido neste teste. A execução seguinte fez as interações reais e passou. Não se acrescentou lógica de navegação de lojas em Python.

### Testes que continuam pendentes

- **Login manual no Continente:** pendente por opção do utilizador nesta execução.
- **Reutilização da autenticação Continente em nova tarefa HTTP:** depende do login e de confirmação não sensível; não foi declarada como validada.

Persistência de localStorage não prova que uma sessão específica do Continente continuará válida. Cookies persistentes, expiração, verificações adicionais e revogação de sessão continuam a depender do website.

## Diagnóstico e comparação de tempos

| Medição | Isolado: leituras | Persistente: leituras |
| --- | ---: | ---: |
| Criação do app-server | 54–60 ms | 50–65 ms |
| Catálogo pronto, desde início | 5,581–6,696 s | 6,316–7,706 s |
| Primeira ferramenta, desde início | 10,763–12,309 s | 13,454–16,046 s |
| Limpeza | 44–45 ms | 198–377 ms |

A gravação persistente usou cinco ferramentas; as leituras usaram duas. Não houve falhas de ferramenta nos seis cenários HTTP da execução válida. A limpeza da gravação demorou 492 ms e a do cancelamento 251 ms. Os tempos incluem startup, decisões do Codex, aprovação, navegação e fecho; não isolam o lançamento do browser da rede ou inferência. Não são um benchmark controlado nem demonstram superioridade de um modo.

`diagnostic.json` acrescenta `browser_mode`, `browser_close_ack` e `thread_unloaded` aos tempos/contadores existentes, sem o caminho do perfil. Não regista cookies, passwords, tokens, armazenamento de websites, snapshots ou nomes de conta. Os resultados do teste conservam apenas booleanos do marcador e métricas. Os dados não sensíveis da página de teste não representam uma conta real.

## Privacidade e limitações

- O perfil contém dados sensíveis e fica no diretório local do utilizador. A localização predefinida herda as permissões do seu `LocalAppData`; uma localização personalizada deve ter permissões privadas adequadas. Não se implementou encriptação própria nem se alteraram perfis pessoais.
- O browser é responsável por cookies, armazenamento e eventual gestor de passwords. A aplicação não exporta storage state nem grava credenciais em JSON ou `.env`.
- Em persistente, `--snapshot-mode none` evita snapshots automáticos em disco. A observação continua disponível por `browser_snapshot` em memória, mas pedidos com `filename` são recusados. Ferramentas de screenshots, gravação e exportação não são expostas nesse modo. Há redação nativa de parâmetros comuns de autenticação nas respostas de URL.
- Os diagnósticos nativos de consola que o Playwright pode gerar usam uma pasta temporária privada, separada do relatório e do perfil. Nas tarefas HTTP essa pasta pertence ao backend e é removida após terminar toda a árvore, incluindo cancelamento; na preparação pertence ao comando. Não é feita retenção desses outputs. Os diagnósticos da aplicação guardam só metadados permitidos. Um encerramento abrupto do comando de preparação fora do fluxo normal pode requerer fechar manualmente a janela antes de repetir.
- Fazer login no comando de preparação não envolve Codex/LLM. Depois, uma tarefa do agente pode observar elementos da página autenticada; as instruções proíbem incluir nomes, emails ou identificadores de conta na resposta. Isto não deve ser confundido com uma garantia formal de filtragem de todo o conteúdo da página.
- O browser não fica permanentemente aberto. Expiração de sessão, logout no site e políticas do servidor podem obrigar a repetir o login. Não se promete autenticação indefinida.
- Um perfil ocupado não é automaticamente reparado. Fechar a outra tarefa/janela e tentar novamente; nunca apagar locks internos para forçar acesso.
- A sandbox Codex e os cliques genéricos mantêm as limitações documentadas na Fase 2. Carrinho, checkout e pagamentos continuam proibidos; esta fase não os habilita.
- Windows foi testado; o ramo de caminhos/locks POSIX não foi validado em WSL/Linux. A verificação final de processos não encontrou MCP/app-servers de teste ainda ativos.

## Próxima fase, não implementada

Antes da Fase 3.2, concluir o login manual e confirmar a reutilização real de sessão em tarefas distintas. Só depois definir autorizações associadas a uma sessão e ação pendente exatas, antes de permitir alterações ao carrinho, com verificação posterior. Não há nesta entrega operações de carrinho, aprovações móveis, notificações ou alterações ao iPhone.

## Referências oficiais

- [Playwright MCP: Profile & State](https://playwright.dev/mcp/configuration/user-profile).
- [Opções de configuração](https://playwright.dev/mcp/configuration/options) e [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp), confrontados com `cli.js --help` da versão 0.0.85 instalada.
- [Codex app-server](https://developers.openai.com/codex/app-server/): descarga de thread; `mcpServer/tool/call`, `thread/unsubscribe` e respetivos campos confirmados também nos esquemas locais da versão `0.169.0-alpha.11.1`.
