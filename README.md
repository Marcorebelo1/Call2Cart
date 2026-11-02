# Call2Cart

Aplicação mobile em desenvolvimento para simplificar compras através de pedidos por voz. A interface permite enviar um pedido textual ao agente, esperar pela resposta real e consultar o último resultado; o histórico continua demonstrativo.

## Estado atual

- App mobile feita com Expo SDK 58, React Native e TypeScript.
- Navegação com Expo Router: Home, Chamada, Resumo e Histórico, incluindo detalhe de cada sessão.
- Chamada envia pedidos textuais reais ao backend; Resumo mostra a última resposta ou erro enquanto a app estiver aberta. Histórico continua com dados de demonstração locais.
- Backend local FastAPI com `GET /health` e `POST /agent/query`, ligado ao agente Qwen3/Ollama e ao cliente/proxy MCP. Leitura e pesquisa no Continente validadas por HTTP local. A integração textual foi confirmada no iPhone: resposta real e run_id no Resumo.
- A app não executa checkout, encomendas ou pagamentos.

## Requisitos

- Node.js e npm.
- Expo Go compatível com o SDK 58 para testar num dispositivo físico.
- Python 3.11 ou superior para o backend (ambiente usado: Windows + PowerShell, Python 3.11.4).

## Executar no telemóvel

No PowerShell, a partir da pasta do repositório:

```powershell
cd mobile
npm ci
npm start
```

Abre o Expo Go no telemóvel e lê o QR apresentado no terminal ou na página do Expo. Para o dispositivo encontrar o computador, ambos devem estar na mesma rede local. Se a ligação direta não funcionar, inicia o servidor com `npx expo start --tunnel`.

## Executar o backend

No PowerShell, a partir da raiz do repositório, prepara o ambiente uma vez:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Inicia o servidor a partir de `backend/`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1 --env-file .env
```

Não é necessário ativar o ambiente virtual nem alterar a política de execução do PowerShell. Para parar, usa `Ctrl+C`. Mantém o servidor num terminal separado do Expo. Estes comandos foram confirmados no Windows; WSL não foi validado.

Noutro terminal PowerShell, verifica a resposta:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/health
```

O endpoint deve responder com HTTP `200` e JSON `{"status":"ok"}`. Indica apenas que o backend está a responder; não verifica LLM, MCP ou Continente. A documentação interativa está em [Swagger UI local](http://127.0.0.1:8000/docs).

`GET /health` não precisa de configuração. `POST /agent/query` exige o token descrito abaixo. O ficheiro `backend/.env.example` documenta a variável; o backend não carrega `.env` automaticamente. Para usar `backend/.env`, inicia a partir de `backend/` com `--env-file .env`. Uma variável já definida no terminal tem prioridade sobre o ficheiro; remove-a com `Remove-Item Env:CALL2CART_API_TOKEN -ErrorAction SilentlyContinue` se pretendes usar o valor do ficheiro. Os ficheiros `.env` e o ambiente `.venv` são ignorados pelo Git.

### Enviar texto ao agente pela API

Ollama deve estar a correr no PC com `qwen3:8b` instalado. No CMD, dentro de `backend/`, gera um token local:

```cmd
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copia esse valor e define-o no mesmo terminal que vai iniciar o servidor, substituindo o marcador:

```cmd
set "CALL2CART_API_TOKEN=COLA_AQUI_O_TOKEN_GERADO"
.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

No PowerShell, a variável equivalente é `$env:CALL2CART_API_TOKEN = 'COLA_AQUI_O_TOKEN_GERADO'`. Para acesso na rede local confiável, troca `127.0.0.1` por `0.0.0.0`, mantendo o token. Usa uma única instância do backend com um worker e não executes smoke tests de browser em paralelo: o bloqueio de concorrência protege apenas os pedidos desse processo.

Abre o [Swagger local](http://127.0.0.1:8000/docs), clica em **Authorize**, introduz apenas o token e confirma. Em `POST /agent/query`, usa **Try it out** com:

```json
{
  "text": "Procura leite meio-gordo no Continente e mostra duas opções com preço e link.",
  "mode": "search"
}
```

`text` aceita entre 1 e 500 caracteres após remover espaços nas extremidades. `mode` pode ser `search` (por defeito) ou `read` (leitura da página inicial). As guardrails continuam a impedir alterações ao carrinho. Num cliente HTTP, envia o token no cabeçalho `Authorization: Bearer <token>`; ele não é enviado ao LLM nem incluído nos registos do agente.

O pedido espera pela tarefa terminar. A resposta de sucesso tem HTTP `200` e este formato:

```json
{
  "run_id": "02_11_2026_12-05-01_agent_query_7f645b48",
  "status": "completed",
  "answer": "Resposta textual baseada no conteúdo observado."
}
```

O relato fica em `backend/tests/artifacts/<run_id>/agent.md`, com `debug/` ao lado. O cliente recebe só o identificador, sem caminhos locais ou tracebacks. Os erros usam `detail.code`, `detail.message` e, quando a execução já começou, `detail.run_id`:

| HTTP | Situação |
| --- | --- |
| 401 | Token ausente ou inválido |
| 409 | Já existe um pedido do agente em execução; o segundo não entra em fila |
| 422 | Texto ou modo inválido |
| 502 | Falha no agente, LLM ou MCP; consultar o debug dessa execução |
| 503 | `CALL2CART_API_TOKEN` não configurado |
| 504 | Timeout da tarefa |

Ainda não há eventos de progresso, sessões persistentes ou endpoint de cancelamento. Desligar o cliente HTTP não garante a interrupção da tarefa. Os limites do agente continuam ativos; uma chamada HTTP ao Ollama já iniciada numa thread pode terminar apenas no seu timeout. Este endpoint ainda não foi testado no iPhone.

Validado em 2 de novembro de 2026: nove testes HTTP locais com agente simulado (contrato, token, validação, concorrência, falhas e recuperação), além dos dez testes das guardrails. Um pedido HTTP real percorreu FastAPI → Qwen → cliente/proxy MCP → Continente e devolveu `200`, com duas opções de leite e os respetivos preços e links. O servidor temporário de verificação foi encerrado no fim.

```powershell
# A partir de backend/, sem iniciar Ollama ou browser para estes testes:
.\.venv\Scripts\python.exe -m unittest tests.test_agent_api tests.test_search_policy -v
```

### Smoke test do proxy Playwright MCP

O cliente reutilizável está em `backend/mcp_client/client.py`. `connect()` abre uma sessão MCP com o proxy e mantém-na durante o bloco `async with`; a sessão do SDK disponibiliza `list_tools()` e `call_tool()`. Ao sair do bloco, a sessão e o transporte são fechados. Cada pedido MCP tem um timeout de 60 segundos; esse limite não representa um timeout global da tarefa ou do arranque dos processos.

O script em `tests/` contém apenas o cenário de verificação e usa o mesmo cliente do agente. Executa-o como módulo a partir de `backend/`, conforme o comando abaixo, para resolver os pacotes locais.

O proxy inicia o Playwright MCP oficial como processo filho e encaminha as ferramentas descobertas, sem implementar automação de browser própria. A partir da pasta `backend/`, instala as dependências (incluem o SDK MCP e FastMCP):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Executa o cliente de teste:

```powershell
.\.venv\Scripts\python.exe -m tests.mcp_smoke
```

Para verificar apenas navegação e leitura da página inicial do Continente, usa o mesmo teste:

```powershell
.\.venv\Scripts\python.exe -u -m tests.mcp_smoke --url https://www.continente.pt/
```

Este cenário não faz login nem altera o carrinho. Guarda as etapas, ferramentas e resultados em `debug/mcp_smoke.log` dentro de uma pasta exclusiva por execução em `backend/tests/artifacts/`, com data e hora. O log recebe mensagens em append apenas dessa execução; os `print` originais estão comentados. Exceções ficam registadas com traceback e continuam a ser propagadas; os diagnósticos do proxy ficam em `debug/playwright/mcp-stderr.log` dentro da pasta da execução. O ficheiro é local e está ignorado pelo Git, tal como os restantes artefactos.

Consulta o log para identificar conteúdo, avisos de cookies ou eventuais bloqueios. Um resultado sem erro da ferramenta deve ser acompanhado da inspeção do conteúdo: uma página de bloqueio também pode carregar sem erro MCP.

Validado pelo utilizador no CMD em 2 de novembro de 2026: o novo cliente inicializou a sessão, descobriu ferramentas através do proxy e executou `browser_navigate` e `browser_snapshot` no Continente, ambos com `is_error=False`. O resultado mostrou o URL e título esperados, o aviso de cookies, o campo de pesquisa e produtos com preços. Foram reportados quatro erros de consola, cujo conteúdo não foi analisado. Não apareceu CAPTCHA no excerto enviado. Pesquisa de produtos, interação com o consentimento, login e alterações ao carrinho ainda não foram testados; este resultado confirma apenas navegação e leitura da página inicial.

O teste lista as ferramentas MCP, abre `https://example.com` e obtém o snapshot de acessibilidade. O Playwright grava os ficheiros gerados na subpasta `debug/playwright/` da respetiva execução, ignorada pelo Git. Confirmado pelo utilizador em 2 de novembro de 2026: descoberta de ferramentas, navegação e snapshot passaram através do proxy.

### Verificar no iPhone pela rede local

1. Liga o PC e o iPhone à mesma rede Wi-Fi confiável.
2. Executa `ipconfig` no PC e procura o IPv4 do adaptador Wi-Fi ativo (ignora os adaptadores WSL e VMware).
3. Com o backend a correr, abre no Safari `http://<IPv4-do-PC>:8000/health`, substituindo `<IPv4-do-PC>` pelo endereço encontrado. No iPhone, `localhost` aponta para o próprio iPhone.
4. Confirma que aparece `{"status":"ok"}` e verifica também que a app Expo abre no dispositivo.

O argumento `--host 0.0.0.0` permite acesso pela rede local, conforme a [documentação do Uvicorn](https://uvicorn.dev/settings/). Usa apenas uma rede privada confiável e, se o Windows pedir autorização de firewall, limita-a a redes privadas. Não configures encaminhamento de portas no router. Se não houver resposta, verifica a firewall e se a rede impede comunicação entre dispositivos. O túnel do Expo não disponibiliza este backend.

### Validação do backend

```powershell
# A partir de backend/
.\.venv\Scripts\python.exe -m pip check
```

Verificado em 2 de novembro de 2026: instalação em ambiente virtual, `pip check`, arranque do Uvicorn, `GET /health` com HTTP `200`, JSON e tipo `application/json`, presença de `/health` no OpenAPI e resposta de `/docs`. O endpoint também respondeu pelo IP Wi-Fi do PC, num pedido feito pelo próprio PC. O servidor de teste foi parado no fim.

**Fase 0 validada em 2 de novembro de 2026:** a app abre e funciona no iPhone através do Expo Go, e o endpoint `/health` respondeu no Safari do iPhone pela rede Wi-Fi local (`192.168.68.104:8000`). O utilizador confirmou ambos os testes. Esta validação antecede a integração textual descrita abaixo.

### Testar um pedido real no iPhone

1. Confirma que o Ollama está ativo com `qwen3:8b` instalado.
2. Num terminal PowerShell, a partir de `backend/`, define um token local e inicia o servidor:

```powershell
$env:CALL2CART_API_TOKEN = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
$env:CALL2CART_API_TOKEN
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1
```

O segundo comando mostra o token apenas no teu terminal para o introduzires no iPhone. Não o partilhes nem o guardes no código. Se já tens um servidor ativo, usa o token desse servidor ou para-o antes de iniciar outro na mesma porta.

3. Noutro terminal, a partir de `mobile/`, executa `npm start` e abre a app no Expo Go.
4. No ecrã Chamada, introduz `http://<IPv4-Wi-Fi-do-PC>:8000` e o token do terminal. O IP observado em 2 de novembro foi `192.168.68.104`; confirma com `ipconfig`, pois pode mudar. PC e iPhone devem estar na mesma rede confiável.
5. Escreve «Procura leite meio-gordo no Continente e mostra duas opções com preço e link.» e toca em **Enviar pedido**.
6. Confirma **A processar**, depois **Concluído** com a resposta e `run_id`, ou **Erro** com uma mensagem concreta. Não são simuladas etapas intermédias. Confere a resposta com `backend/tests/artifacts/<run_id>/agent.md` no PC.
7. Toca em **Terminar**: o Resumo deve mostrar o mesmo pedido, resposta e identificador. Voltar à Chamada conserva a configuração e o resultado na memória. Fechar/recarregar a app perde estes dados; ainda não existe histórico real persistente.
8. Testa um token errado (erro de autorização) e um endereço indisponível (erro de rede). Corrige os campos e envia novamente. Se houver perda de ligação após o envio, verifica primeiro no PC se a tarefa terminou, pois não há repetição automática nem cancelamento remoto.

Durante o processamento, os campos, o envio e o botão Terminar estão bloqueados. A espera HTTP tem um limite de sete minutos; o timeout não garante que o agente parou no PC. Microfone e altifalante simulados foram retirados deste fluxo textual. O utilizador confirmou o percurso completo no iPhone, com resposta real e `run_id` no Resumo. Confirmou também a mensagem de token inválido e a recuperação após reiniciar o backend.

O serviço `mobile/src/services/agent-api.ts` envia o contrato e interpreta respostas/erros. `mobile/src/hooks/agent-session.tsx` mantém o estado partilhado por Chamada e Resumo, apenas em memória. O token não usa variáveis `EXPO_PUBLIC_*`, armazenamento persistente ou logs. Esta integração destina-se ao Expo Go nativo; o navegador web não foi validado e o backend não configura CORS para esse destino.

Validado em 2 de novembro de 2026: lint e TypeScript sem erros, seis testes do cliente HTTP e 19 testes do backend aprovados. O bundle iOS foi gerado com `npx expo export --platform ios --output-dir .expo/integration-export`; testes HTTP e compilação Hermes exigiram execução fora da sandbox devido às restrições de portas e escrita temporária. O mesmo serviço TypeScript usado pela app foi executado no Node contra um FastAPI temporário e percorreu Qwen → MCP → Continente: resposta `completed`, duas opções e `run_id` `02_11_2026_12-20-19_agent_query_0f9fd3ba`, em cerca de 30 segundos. O servidor temporário foi encerrado. Este teste confirma o serviço e a cadeia no PC, não a interface nem o transporte no iPhone.

Verificação do cliente HTTP, sem browser nem Ollama, a partir de `mobile/`:

```powershell
node --test tests/agent-api.test.cjs
```

## Outros destinos

Executa estes comandos a partir de `mobile/`:

```powershell
npm run android
npm run web
```

`npm run ios` também está definido no projeto, mas o simulador iOS requer macOS e Xcode. Para testar num iPhone a partir do Windows, usa o Expo Go e o QR do servidor de desenvolvimento.

## Verificações do mobile

Executa a partir de `mobile/`:

```powershell
npm run lint
npx tsc --noEmit
npx expo install --check
npx expo-doctor
```

## Estrutura

```text
MechaniCall/
├── AGENTS.md                 # Arquitetura aprovada e plano de implementação
├── mobile/                   # App Expo
│   ├── src/app/               # Rotas, ecrãs e layouts do Expo Router
│   ├── src/components/        # Componentes de interface e navegação
│   ├── src/constants/         # Cores e constantes visuais
│   └── assets/                # Imagens, ícones e fundos
└── backend/
    ├── api/main.py            # FastAPI e GET /health
    ├── agent/                # Ciclo do agente e permissões das chamadas
    ├── llm/                  # Comunicação com o Ollama local
    ├── mcp_client/            # Ligação reutilizável ao servidor Call2Cart
    ├── mcp_server/proxy.py    # Servidor proxy para o Playwright MCP
    ├── tests/mcp_smoke.py     # Cenário de verificação usando o cliente real
    ├── pyproject.toml         # Pacote Python e dependências
    └── .env.example           # Sem segredos; sem configuração obrigatória nesta fase
```

O nome apresentado pela interface é Call2Cart. A configuração Expo ainda usa `MechaniCall` como nome e identificador da aplicação.

## Teste de Tool Calling com Ollama

Ollama deve estar a correr localmente, com `qwen3:8b` instalado. A partir de `backend/`:

```powershell
.\.venv\Scripts\python.exe -m tests.ollama_smoke
```

`llm/ollama_client.py` envia os pedidos HTTP à API local com a biblioteca padrão do Python. `tests/ollama_smoke.py` descreve uma ferramenta de soma, valida a chamada proposta pelo modelo, executa a função Python e envia o resultado numa segunda chamada. Este teste não usa MCP nem abre o navegador. Segue o formato de mensagens da [documentação de Tool Calling do Ollama](https://docs.ollama.com/capabilities/tool-calling).

O log completo fica em `debug/ollama_smoke.log` dentro da pasta exclusiva da execução em `backend/tests/artifacts/`, com tempos e erros. O teste usa `think=False`, limita a geração a 1024 tokens por resposta e aplica um timeout de 180 segundos por pedido. A função HTTP é síncrona; a sua utilização futura numa rota assíncrona exige adaptação para não bloquear a API.

Validado em 2 de novembro de 2026 com o modelo real: chamada `add_numbers(a=137, b=286)`, execução Python com resultado `423` e resposta final «A soma de 137 e 286 é 423.». Primeira chamada: 7,59 s; segunda: 0,59 s. Este caso simples não comprova fiabilidade em tarefas de navegação ou em sequências longas de ferramentas.

## Teste do agente de leitura com Qwen + MCP

A partir de `backend/`, com Ollama e `qwen3:8b` disponíveis:

```powershell
.\.venv\Scripts\python.exe -m tests.agent_smoke
```

`agent/orchestrator.py` descobre ferramentas no proxy, envia os esquemas ao Qwen, valida as chamadas e executa-as através da mesma sessão MCP. No modo de leitura só disponibiliza `browser_navigate` e `browser_snapshot`, permite navegar inicialmente apenas para a página inicial HTTPS de `www.continente.pt` e exige argumentos vazios no snapshot.

`tests/agent_smoke.py` guarda o texto completo dos resultados, decisões e erros em `debug/agent_smoke.log` dentro da pasta exclusiva da execução em `backend/tests/artifacts/`. O contexto enviado ao modelo conserva o resultado mais recente até 14 000 caracteres, mantendo o histórico de chamadas e substituindo resultados antigos. O histórico tem um limite de 26 000 caracteres (não é uma contagem exata de tokens). O ciclo permite seis decisões em leitura ou dezasseis em pesquisa, até duas correções e recusa a quarta repetição da mesma ação. Há cancelamento após 360 segundos; um pedido HTTP já iniciado numa thread pode continuar até ao seu timeout de 180 segundos, pelo que este não é um limite rígido para o encerramento do processo.

Validado em 2 de novembro de 2026 com Qwen e MCP reais: navegação e snapshot no Continente, seguidos de resposta com o título «Continente Online | O seu supermercado online», presença do campo de pesquisa e aviso de cookies com «Personalizar» e «Permitir Todos». A execução final durou aproximadamente 17 segundos e usou quatro decisões, incluindo um aviso de correção após uma resposta prematura. As primeiras tentativas falharam por leitura incompleta e por opções de snapshot bloqueadas; o esquema enviado ao modelo foi restringido para refletir as opções permitidas. O log conserva essas falhas. A resposta final foi comparada com o snapshot; este teste não comprova fiabilidade em pesquisa de produtos ou alterações ao carrinho.

## Pesquisa de produtos sem alterar o carrinho

A partir de `backend/`, no CMD ou PowerShell:

```powershell
.\.venv\Scripts\python.exe -m tests.agent_smoke --search "leite meio-gordo"
```

O Qwen observa o campo de pesquisa no snapshot e escolhe uma chamada `browser_type` com `submit=true`. Não existem seletores fixos ou uma sequência de compras programada para o Continente. O domínio autorizado e as permissões são limites explícitos deste caso de estudo. A execução usa apenas ferramentas MCP existentes.

`agent/guardrails.py` valida as referências observadas antes de executar cada chamada: escrita apenas num campo identificado como pesquisa, uma submissão por sessão e cliques apenas em botões de personalização/recusa de cookies dentro de uma região de consentimento. Referências antigas após uma interação, seletores CSS livres, cliques em produtos/carrinho/favoritos/login/checkout e ferramentas de execução de código são recusados. Depois de cada interação exige um novo snapshot. Uma página com título «Resultados» ainda a carregar não basta: exige evidência de produtos com preço ou indicação de ausência de resultados. Esta verificação é uma heurística do snapshot; a correspondência semântica da resposta do LLM continua a exigir avaliação.

O contexto do modelo omite contentores vazios e une fragmentos monetários adjacentes, como `5` e `,34€`, em `5,34€`; o log mantém o texto original. Isto corrigiu uma tentativa em que o Qwen confundiu preço por litro com preço da embalagem. Não se calculam nem se inventam preços.

Validado em 2 de novembro de 2026 com Ollama, proxy e browser reais: cinco decisões, navegação → snapshot → escrita/submissão → snapshot → resposta. A resposta final apresentou Mimosa (6 × 1 lt, 5,34 €) e Continente (6 × 1 lt, 5,10 €), com links observados, comparados com o snapshot. São valores dessa execução, não preços atuais garantidos. Não houve chamadas de clique ou de carrinho. A pesquisa passou sem interagir com cookies; a política dos cookies foi verificada com snapshots de teste, não com um fluxo real de consentimento. Ausência de resultados e falhas de rede não foram testadas ponta a ponta neste incremento.

Verificações locais das permissões, sem navegador:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_search_policy -v
```

Dez testes passaram. O log real da pesquisa foi também reproduzido contra a política final para confirmar que os resultados observados são aceites.

## Organização dos registos de execução

Cada execução mantém a sua pasta com data/hora local do PC, nome do teste e sufixo único, por exemplo `02_11_2026_12-12-00_agent_smoke_a1b2c3d`. O PC de desenvolvimento está configurado para o fuso de Lisboa. Usa-se `-` na hora porque o Windows não permite `:` em nomes de pastas. Os metadados técnicos continuam em UTC. Para acompanhar o agente, abre apenas `agent.md`:

```text
backend/tests/artifacts/<data>_agent_smoke_<id>/
├── agent.md                  # Percurso legível do agente
└── debug/
    ├── agent_smoke.log        # Decisões e resultados completos, incluindo snapshots
    ├── run.json               # Metadados e estado técnico
    └── playwright/
        ├── page-....yml       # Snapshots guardados pelo Playwright
        ├── console-....log    # Consola da página
        └── mcp-stderr.log     # Diagnósticos do proxy
```

`agent.md` apresenta o pedido, modelo e passos por ordem. Cada passo identifica a ação escolhida pelo agente, os dados úteis da escolha, a autorização ou recusa do backend, o resultado resumido e os tempos. Inclui respostas prematuras, pedidos de correção, a resposta final e o estado de conclusão. Não tenta inventar motivos para as escolhas do modelo: regista as decisões e ações observáveis.

Os resultados completos do Playwright ficam exclusivamente em `debug/`. As novas execuções deixam de criar a pasta `steps/` ou ficheiros individuais por decisão. Os smoke tests sem agente também guardam os seus logs e metadados em `debug/`, mas não criam um relato `agent.md`.

`agent/trace.py` escreve o relato à medida que o agente executa. `agent/artifacts.py` gere a pasta, o log técnico e o estado final. O diretório `debug/playwright/` é encaminhado explicitamente pelo cliente ao proxy e ao Playwright MCP. Os comandos dos testes mantêm-se iguais.

Se o processo for terminado à força, o relato conserva os eventos já gravados, mas pode não ter estado final; nesse caso `debug/run.json` pode continuar com `running`. A partir da integração HTTP, API e smoke tests usam `backend/tests/artifacts/`. Os artefactos antigos de testes, incluindo `legacy/`, foram apagados a pedido do utilizador.

## Próximo passo previsto

Fase 0 validada no iPhone. A cadeia MCP passou o smoke test com `example.com` e a navegação/leitura inicial no Continente usando o cliente separado em `mcp_client/`.

LLM inicial escolhido pelo utilizador: `qwen3:8b`, executado localmente através do Ollama. Foram validados Tool Calling simples, leitura e uma pesquisa real no Continente. Antes de alargar permissões, avaliar outras pesquisas e os casos de bloqueio/ausência de resultados. O agente já recebe texto por FastAPI; o mobile envia pedidos e mostra respostas reais. O percurso textual foi confirmado no iPhone; voz e operações de carrinho continuam pendentes. Consulta o [AGENTS.md](AGENTS.md) para o guia, limites e decisões do projeto.


### Se a app devolver 404

Confirma em `/docs` que existe `POST /agent/query`. Se apenas existir `/health`, para o servidor antigo com `Ctrl+C` e reinicia-o a partir de `backend/`:

```powershell
Remove-Item Env:CALL2CART_API_TOKEN -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1 --env-file .env
```

Introduz na app o mesmo token de `CALL2CART_API_TOKEN` no ficheiro. Um token incorreto devolve 401; 503 significa que o token não está configurado. Alterações ao `.env` exigem reiniciar o servidor.

### Backend desligado: verificação rápida

Antes de cada pedido ao agente, a app verifica `GET /health`, sem token, com timeout de 5 segundos. Se falhar, mostra um erro e não envia `POST /agent/query`. Após a verificação, a resposta do agente mantém o timeout de 7 minutos. Se o backend cair depois da verificação inicial, ainda pode haver uma espera maior. Não existe repetição automática.

Validado com sete testes do cliente HTTP, incluindo timeout simulado da verificação inicial. A nova espera de 5 segundos ainda precisa de confirmação no iPhone.
