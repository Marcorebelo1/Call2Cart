# Call2Cart

Assistente de compras por texto ou voz, com interface de chamada no iPhone. Um agente pesquisa e compara produtos no browser do PC, em qualquer supermercado online indicado no pedido, solicita aprovação para alterar o carrinho e devolve uma resposta, produtos com links e alterações verificadas. O Resumo mostra a última sessão; o Histórico conserva sessões anteriores, incluindo erros, cancelamentos e o modelo usado.

## Arquitetura

```text
iPhone — React Native / Expo / TypeScript
  │ HTTP: texto, áudio, modelo escolhido, progresso por polling, decisões e cancelamento
FastAPI — sessões em memória, autenticação e aprovações (sessions/run.py)
  │
  ├─ CodexAgent  (harness externo)  JSON-RPC/stdio → Codex app-server, conta ChatGPT do PC
  └─ LocalAgent  (o nosso loop)     agents/local + LLMClient → Ollama no PC
  │ MCP / stdio — o mesmo servidor para os dois agentes
Call2Cart MCP Server — proxy Playwright + cart_request_approval + bloqueio de checkout
  │ MCP / stdio
Microsoft Playwright MCP → browser local → website
```

Há dois agentes com o mesmo contrato (`agents/base.py`), as mesmas ferramentas e as mesmas regras de negócio (`agents/prompts/shopping_policy.md`); só muda o "cérebro":

- **Codex (harness externo):** o Codex corre o ciclo do agente — prompt de sistema próprio, contexto, chamadas a ferramentas. O backend configura-o, isola-o e observa os eventos.
- **Agente local:** o ciclo é nosso (`agents/local/agent.py`): envia o pedido ao modelo, executa as ferramentas que ele pede, mantém o contexto dentro da janela do modelo, aplica guardrails e valida o resultado final (ferramenta `finish`). Serve para comparar modelos e perceber se uma falha vem do loop/prompt ou da capacidade do modelo.

O mobile grava/transcreve para um rascunho editável; **só Enviar inicia a execução**. STT local: Parakeet v3, com endpoint Whisper também disponível. TTS: `expo-speech`. Os agentes escolhem as ferramentas autonomamente; não existem scripts de compras por loja. Checkout, pagamentos e encomendas estão fora do âmbito e são bloqueados no servidor MCP.

### Estrutura do backend

```text
api/routes/        HTTP: agent.py (modelos, sessões, aprovações), speech.py
agents/base.py     Agent, AgentEvents, AgentOutcome — o contrato comum
agents/registry.py models.toml → que agente construir para cada modelo
agents/codex/      harness externo: app_server.py (JSON-RPC), config.py (isolamento), events.py
agents/local/      o nosso loop: agent.py, guardrails.py, context.py, mcp_tools.py
agents/llm/        LLMClient e OllamaClient
agents/prompts/    prompts em Markdown (regras comuns + mecânica do loop local)
mcp_server/        server.py, tools/ (aprovação), middleware/ (métricas, checkout), browser/ (perfil)
sessions/          run.py (ciclo de vida da sessão), models.py, session_log.py, activity.py
approvals/  speech/  runtime/ (árvore de processos Windows)
tests/unit, tests/smoke, tests/fixtures (loja fictícia), tests/support
models.toml        modelos oferecidos à app, por ordem; o primeiro é o predefinido

Login pelo agente (caso de uso separado, ver "Login pelo agente"):
api/login_service.py   processo HTTPS próprio (porta 8443)
agents/login/          loop auxiliar de login, prompt e valores em memória
mcp_server/login/      servidor MCP de login: login_fill, login_ask_person, bloqueio de CAPTCHA
login.toml             modelo e limites do login
```

## Preparar no Windows

Pré-requisitos: Python 3.11+, Node.js/npm, Codex CLI no `PATH`, conta ChatGPT com acesso ao Codex e browser compatível com o Playwright MCP. Ambiente validado: Python 3.11.4, Codex CLI 0.169.0-alpha.11.1, Playwright MCP 0.0.85, FastMCP 4.1.5, Expo SDK 58 e React Native 0.88.1. O protocolo app-server pode mudar entre versões.

Instala/configura o [Codex CLI](https://developers.openai.com/codex/cli/) no PC e confirma no terminal:

```powershell
codex --version
codex login
codex login status
```

Escolhe autenticação ChatGPT, sem API key adicional. O backend reutiliza essa conta; nunca copies credenciais Codex para o mobile.

Na raiz deste repositório:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Define `CALL2CART_API_TOKEN` com um valor privado e usa o mesmo nas Definições da app. Os restantes campos têm valores por defeito. `CALL2CART_PLAYWRIGHT_CLI` é opcional: caminho para um `cli.js` **oficial** já instalado; vazio usa `npx -y @playwright/mcp@0.0.85`. O primeiro arranque requer Internet para obter o pacote. A preparação abaixo permite detetar falta de browser antes da demonstração. Não copiar o código do Playwright para o projeto.

### Voz local — preparar uma vez

A app usa Parakeet. Em `backend/`:

```powershell
New-Item -ItemType Directory -Force .models | Out-Null
curl.exe -fL -o .models/parakeet-v3.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
if ($LASTEXITCODE -eq 0) { tar.exe -xf .models/parakeet-v3.tar.bz2 -C .models }
```

Opcional, para o endpoint Whisper:

```powershell
.\.venv\Scripts\python.exe -m speech.faster_whisper --download-model
```

Os modelos ficam em `.models/`, ignorada pelo Git. Os pedidos da app não iniciam downloads. A transcrição é local; o agente Codex precisa de ligação ao serviço ChatGPT.

### Agente local — Ollama

Instala o [Ollama](https://ollama.com), deixa-o a correr e descarrega os modelos listados em `backend/models.toml`, por exemplo:

```powershell
ollama pull qwen3:8b
ollama list
```

O backend **não** arranca o Ollama: se não estiver a correr, o pedido falha com "O Ollama não está a correr no PC". `GET /agent/models` devolve sempre todos os modelos do `models.toml`. Cada entrada define `context_tokens` (num_ctx), `think` e, opcionalmente, `temperature` e `max_tool_calls`. Mais contexto gasta mais VRAM; modelos maiores do que a VRAM correm parcialmente na CPU e ficam bem mais lentos. `CALL2CART_OLLAMA_URL` muda o endereço (por defeito `http://127.0.0.1:11434`).

## Iniciar e ligar o iPhone

Na raiz, num terminal que permanece aberto:

```powershell
.\backend\start.cmd
```

O comando funciona também a partir de `backend/`, como `.\start.cmd`; carrega o `.env` correto, usa um worker e evita iniciar outra instância Call2Cart na porta 8000. Para aplicar alterações ao código/configuração, termina a instância existente com Ctrl+C antes de voltar a iniciar.

Noutro terminal, na raiz:

```powershell
cd mobile
npm ci
npx expo start --lan
```

Abre com Expo Go compatível com SDK 58. PC e iPhone devem estar na mesma rede local de confiança. Consulta `ipconfig` no PC e, no iPhone, abre `http://IP-DO-PC:8000/health`: deve responder `{"status":"ok"}`. Se necessário, permite a porta 8000 apenas na rede privada do Firewall do Windows. `localhost` no iPhone refere-se ao próprio iPhone.

Nas Definições da app, coloca `http://IP-DO-PC:8000` e o token configurado no PC; a lista de modelos aparece a seguir, agrupada em harness externo e agente local. A escolha fica guardada no dispositivo e vai em cada pedido. O endereço pode ser pré-preenchido por `EXPO_PUBLIC_CALL2CART_BACKEND_URL` em `mobile/.env.development.local`. **O token é introduzido na app e fica apenas em memória**: reintroduz após recarregar. Variáveis `EXPO_PUBLIC_*` são texto público no bundle e não servem para credenciais. Áudio temporário é apagado após transcrição; o histórico guarda apenas os campos públicos da sessão.

O nome apresentado e o pacote npm são Call2Cart. O slug `MechaniCall` e o scheme `mechanicall` são identificadores de compatibilidade preservados para evitar alterar a identidade Expo/deep links. As chaves `call2cart-history-v1` e `call2cart-active-codex-v1` mantêm-se. Não é necessária reinstalação por esta limpeza.

## Perfil persistente e login manual

Em `backend/.env`, define `CALL2CART_BROWSER_MODE=persistent` (o nome antigo `CALL2CART_CODEX_BROWSER_MODE` continua aceite; o perfil e os tempos limite seguem a mesma regra). Vale para os dois agentes. Sem isso, o modo `isolated` descarta a autenticação ao terminar. O perfil dedicado fica, por defeito, em `%LOCALAPPDATA%\Call2Cart\browser-profile`, fora do repositório. Não utiliza o perfil habitual do Chrome.

Sem tarefas de browser em execução, em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m mcp_server.browser.prepare
```

O helper abre o Continente numa janela visível, sem LLM (`--url https://www.auchan.pt/` ou `https://www.pingodoce.pt/` para outra loja; podes também abrir outros separadores na mesma janela). Faz login **apenas nessa janela** e prime Enter no terminal para fechar e guardar corretamente; não feches o browser pelo X. Se usares caminhos personalizados no `.env`, passa os mesmos com `--profile-dir` e `--playwright-cli` ao helper; este não carrega `.env` automaticamente. Nunca removas locks do Chromium nem abras o mesmo perfil em simultâneo.

Inicia depois uma tarefa nova e confirma visualmente a reutilização da sessão. Login real e reutilização de autenticação no Continente continuam pendentes de validação do utilizador. Uma alteração ao carrinho real requer autorização explícita para essa execução e aprovação na app. Nenhuma password segue para o agente.

## Login pelo agente

Alternativa ao login manual, como caso de uso separado: nas Definições da app, a secção **Login na loja** guarda o endereço da loja, o email ou telemóvel e a password no cofre do iPhone (`expo-secure-store`). **Fazer login** envia-os por HTTPS a um processo próprio no PC. Um loop auxiliar (`agents/login`, modelo e limites em `backend/login.toml`) abre a loja num browser visível e faz o login no perfil persistente. Só o Continente guarda a sessão depois de fechar o browser, por isso é a loja de referência. O código é genérico: a loja vem do endereço indicado.

Não altera nada das compras nem dos benchmarks: outro processo, outro servidor MCP (`mcp_server.login.server`) e outro prompt. O servidor das compras, os prompts, o loop local e `models.toml` ficam iguais.

**O que o código garante, independentemente do modelo:**

- **O modelo nunca recebe as credenciais.** A ferramenta `login_fill` recebe só o campo e o tipo de valor (`identifier`, `password` ou `code`). O valor chega ao servidor MCP pelo próprio cliente MCP do loop (elicitation em stdio, sem rede nem variáveis de ambiente). Em todos os resultados é substituído por `[IDENTIFIER]`, `[PASSWORD]` ou `[CODE]`, também quando aparece codificado num URL.
- **Escreve só nas páginas do domínio da loja** e subdomínios (`login.continente.pt` para `continente.pt`). A verificação vê o endereço da página principal, não o de um iframe.
- **A password é escrita no máximo uma vez por login.** O preenchimento é confirmado pela ferramenta (`browser_verify_value`), sem devolver o valor.
- **CAPTCHA:** um bloqueio recusa cliques e escrita em verificações "Não sou um robô"/CAPTCHA. O agente chama `login_ask_person(human_check)`, a pessoa resolve-a no browser do PC e carrega em **Continuar** na app.
- **Código por SMS ou email:** o agente chama `login_ask_person(code)` e a app mostra o campo do código. A espera é de até 300 s em ambos os casos.
- **Resultado confirmado:** "Sessão iniciada" só é aceite se houve um preenchimento confirmado seguido de submissão. Caso contrário, aparece "Login não confirmado".

### Preparar o HTTPS — uma vez

1. Instala o mkcert e cria a autoridade local:

   ```powershell
   winget install FiloSottile.mkcert
   ```

   ```powershell
   mkcert -install
   ```

2. Gera o certificado para o IP do PC na rede local (substitui o IP):

   ```powershell
   New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\Call2Cart\tls"
   ```

   ```powershell
   mkcert -cert-file "$env:LOCALAPPDATA\Call2Cart\tls\login.pem" -key-file "$env:LOCALAPPDATA\Call2Cart\tls\login-key.pem" 192.168.1.10 localhost 127.0.0.1
   ```

3. Envia para o iPhone apenas o `rootCA.pem` da pasta indicada por `mkcert -CAROOT`. Instala o perfil em Definições → Geral → VPN e gestão de dispositivos, e ativa a confiança total em Definições → Geral → Informações → Definições de confiança de certificados.

Nunca partilhes o `rootCA-key.pem`. Se o IP do PC mudar, repete só o passo 2. Outros caminhos: `CALL2CART_LOGIN_CERT` e `CALL2CART_LOGIN_KEY`. Outra porta: `CALL2CART_LOGIN_PORT`.

### Iniciar

Usa sempre o perfil persistente (independentemente de `CALL2CART_BROWSER_MODE`). Requer o Ollama a correr e o modelo de `login.toml` instalado. Num terminal próprio, em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m api.login_service
```

O serviço carrega `backend/.env` (o mesmo token da API) e só aceita HTTPS. Se o iPhone não chegar ao serviço, permite a porta 8443 apenas na rede privada do Firewall do Windows, como a 8000. Não corras um login e uma compra ao mesmo tempo: o perfil é exclusivo e a segunda tarefa falha com "perfil ocupado".

Na app, o campo **Endereço do login** vem preenchido com o IP do backend e a porta 8443; edita-o se for preciso. Cada login escreve um resumo curto em `backend/logs/login/`, com o estado, os passos e a duração, sem páginas nem credenciais.

Smoke sem conta real, num site fictício com iframe, dois passos, CAPTCHA falso e código opcional (perfil temporário, nunca o persistente):

```powershell
.\.venv\Scripts\python.exe -u -m tests.smoke.login_smoke
```

```powershell
.\.venv\Scripts\python.exe -u -m tests.smoke.login_smoke --code
```

**Limitações:**

- A escolha do campo continua a ser do modelo: um modelo fraco pode pôr o valor certo no campo errado. A ferramenta recusa, mas não corrige.
- Valores mostrados pela loja noutro formato (por exemplo um telemóvel com espaços) não são reconhecidos para substituição.
- O bloqueio de CAPTCHA depende do nome visível do controlo.
- O serviço de login não executa compras e o servidor MCP continua a bloquear checkout e alterações ao carrinho.

## Aprovações e resultados

Cada proposta imutável tem IDs de sessão e aprovação, operação, artigo e quantidade. Aprovar autoriza essa operação lógica uma vez; rejeitar permite continuar os restantes artigos. Sem decisão, expira ao fim de 300 s. O orçamento de trabalho ativo é 900 s por defeito, suspenso durante a espera humana; comunicação/navegação usam 90 s e cancelamento/limpeza 15 s. As opções estão em `backend/.env.example`.

Autorizar não significa sucesso: o agente executa e observa o carrinho antes de registar a alteração. Os resultados estruturados validam links observados, aprovação e sequência de interação/observação. O Resumo/Histórico mostram até cinco produtos principais e as alterações dessa sessão, incluindo remoções e quantidades; não são uma cópia do carrinho completo.

Limitação: a autorização semântica depende do agente. Ferramentas genéricas como `browser_click` não fornecem uma barreira transacional que classifique todas as mutações de qualquer loja. O sistema não garante proteção contra um agente que desrespeite as instruções. Conteúdo da página é tratado como dados não confiáveis. Validar numa loja fictícia antes de utilizar contas reais.

### Guardrails

- **De código (hard), no servidor MCP, para os dois agentes:** `mcp_server/middleware/checkout_guard.py` recusa navegar para URLs de checkout/pagamento, recusa cliques em elementos como "Finalizar compra" ou "Pagar" e, se uma página de checkout abrir, só permite sair dela. Páginas de carrinho continuam permitidas, mesmo sob `/checkout/`. É heurístico por palavras genéricas, não específico de uma loja; cada bloqueio fica registado como violação.
- **Também no servidor MCP, controlos do carrinho só com aprovação:** `mcp_server/middleware/cart_guard.py` lê cada snapshot que passa pelo servidor e sabe que nome acessível está por trás de cada referência (`e12` → botão «Adicionar ao carrinho»). Cliques, escrita ou seleção em controlos cujo nome indica alteração ao carrinho (adicionar, remover, `+`/`−`, quantidade, esvaziar) só passam depois de um `cart_request_approval` aprovado. A aprovação abre uma janela para os cliques dessa operação (quantidade + 1); chegar ao produto antes (pesquisa, abrir a página) é permitido; fecha-se no pedido de aprovação seguinte ou ao mudar de página depois de usar um controlo do carrinho. Limites: um botão com nome invulgar pode passar; um clique num contentor (por exemplo uma linha da tabela do carrinho) pode atingir um botão lá dentro sem ser reconhecido, o que já se observou com o gpt-oss; e um botão inofensivo com uma destas palavras fica bloqueado até haver aprovação.
- **Pistas para ícones sem nome:** muitas lojas desenham o carrinho, a conta ou o menu como ícones sem nome acessível, e o snapshot mostra só `generic [ref=e67] [cursor=pointer]`. `mcp_server/middleware/control_hints.py` pergunta à página, com código fixo do servidor (nunca código do modelo), as palavras do id, classes, atributos `data-*` e ficheiro do ícone dos controlos sem nome do cabeçalho (`banner`/`navigation`, até 12) e escreve-as junto da mesma referência: `[hint: minicart cart]`. É genérico e serve os dois agentes. O `CartGuard` lê as mesmas palavras de qualquer outro controlo sem nome quando o agente o tenta usar, para que um ícone «adicionar» sem nome também precise de aprovação. As ações (`browser_click`, `browser_type`, `browser_select_option`) têm de usar uma referência da leitura mais recente; seletores CSS são recusados, porque esconderiam do guard o que está a ser clicado.
- **Alterações verificadas pela página, não pelo modelo:** uma alteração só conta como verificada (`cart_changes`) se uma leitura da página depois da ação a mostrar: o nome do produto para adicionar/alterar/retirar unidades; para remover a linha, a mesma página onde o produto estava, já sem ele; para esvaziar, uma página que diga que o carrinho está vazio. Sem isso, a resposta leva o aviso de alteração não confirmada.
- **Do loop local (`agents/local/guardrails.py`):** máximo de chamadas a ferramentas, aviso e paragem após chamadas idênticas repetidas, erro explicativo para ferramentas desconhecidas ou argumentos inválidos, pedido para continuar quando o modelo responde sem ferramentas e validação do `finish`. Não escolhem ações nem escondem ferramentas.
- **De prompt (soft):** as regras de `agents/prompts/shopping_policy.md`; o modelo pode desobedecer, por isso as anteriores existem.

## API e MCP

```text
GET  /health                              # público
POST /speech/transcribe                   # Whisper, áudio binário
POST /speech/transcribe/parakeet           # Parakeet, áudio binário
GET  /agent/models                        # [{"id","label","kind"}] do models.toml
POST /agent/sessions                      # {"text":"...", "model":"ollama:qwen3:8b"}; sem model usa o primeiro
GET  /agent/sessions/{id}
POST /agent/sessions/{id}/cancel
POST /agent/sessions/{id}/approvals/{approval_id}/decision
                                          # {"approved":true|false}
```

A rota antiga `/agent/codex/sessions` foi removida; o progresso e o resumo mantêm o mesmo JSON, com o campo `model` acrescentado.

Todas as rotas de voz/sessão exigem `Authorization: Bearer ...`. `/docs` descreve o contrato público. Uma tarefa de browser por processo; usar **um worker**. A rota interna de aprovação é restrita a loopback e a um segredo temporário por execução, diferente do token do iPhone; não é uma API pública.

Um cliente MCP externo pode iniciar `python -m mcp_server.server` com cwd `backend/` e o Python da `.venv`. Não depende do Codex: encaminha ferramentas oficiais e acrescenta apenas `cart_request_approval`. Em modo persistente expõe 12 ferramentas de navegação e aprovação; execução arbitrária de código fica excluída. Sem serviço de aprovação configurado, a ferramenta recusa explicitamente. Não configurar manualmente `CALL2CART_APPROVAL_URL/TOKEN` para contornar a aprovação. Transportes internos são stdio, sem servidor HTTP MCP.

## Testar

Em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q
.\.venv\Scripts\python.exe -m tests.smoke.cart_approval_smoke --playwright-cli CAMINHO-CLI-OFICIAL --quick --structured-results
.\.venv\Scripts\python.exe -m tests.smoke.browser_profile_smoke --playwright-cli CAMINHO-CLI-OFICIAL
```

Os dois smokes usam Codex/Playwright reais, páginas locais e perfis temporários, sem contas nem compras. `--quick` omite as esperas longas de expiração; não altera a aprovação em produção. O primeiro verifica o carrinho pelo servidor da loja fictícia (`tests/fixtures/shop.py`) e testa também um cliente MCP independente. Os artefactos ficam em `backend/tests/artifacts/`, ignorados pelo Git.

Casos de uso com qualquer modelo (preços, ver carrinho, adicionar, várias unidades, lista, reduzir, remover, esvaziar):

```powershell
.\.venv\Scripts\python.exe -m tests.smoke.use_cases --model ollama:qwen3:8b --store fixture --case all --playwright-cli CAMINHO-CLI-OFICIAL
.\.venv\Scripts\python.exe -m tests.smoke.use_cases --model codex --store continente --case precos --playwright-cli CAMINHO-CLI-OFICIAL
```

O script usa a mesma API da app e decide cada aprovação explicitamente (`--approve all|none|ask`); o backend nunca aprova sozinho. Na loja fictícia verifica o carrinho real do servidor e grava `results.json`. Em `--store continente|auchan|pingodoce` usa o perfil persistente com login e **altera o carrinho real dessa conta**: correr apenas com autorização do dono da conta. A loja fictícia de pé, sem agente: `.\.venv\Scripts\python.exe -m tests.fixtures.shop`.

Em `mobile/`:

```powershell
node --test tests/*.test.cjs
npx tsc --noEmit
npm run lint
npx expo-doctor
npx expo export --platform ios --output-dir .expo/phase4-ios
npx expo export --platform web --output-dir .expo/phase4-web
```

Exportar JavaScript/assets não equivale a compilar nem testar um binário iOS. Resultados desta entrega e checklist do iPhone: [relatório final](PHASE4_DELIVERY.md). Relatórios em `backend/docs/history/*.md` e `mobile/tests/MOBILE_CODEX.md` são evidência histórica; os comandos atuais estão neste README.

## Logs de execução

As sessões da API/mobile escrevem em `backend/logs/AAAA-MM-DD/HH-mm-ss_ID/`, com hora local e offset explícito:

```text
resumo.md              vista limpa: pedido, modelo, um passo por linha, aprovações e resultado
detalhe/sessao.json    modelo, parâmetros, duração, tokens, guardrails acionadas, métricas
detalhe/passos.jsonl   cada etapa, chamada a ferramenta (argumentos, resultado, tempo) e aprovação
detalhe/conversa.jsonl mensagens trocadas com o modelo, raciocínio incluído
detalhe/snapshots/     resultados grandes do browser (páginas), referenciados em passos.jsonl
```

O `resumo.md` é escrito à medida que a sessão avança. Em `backend/`:

```powershell
Get-ChildItem .\logs -Directory -Recurse
Get-Content -LiteralPath '.\logs\AAAA-MM-DD\HH-mm-ss_ID\resumo.md' -Tail 30 -Wait
```

Um log sem secção "Resultado" pode indicar encerramento inesperado; não prova conclusão. O detalhe serve para diagnosticar se uma falha vem do loop/prompt ou do modelo e por isso guarda páginas completas e o raciocínio. Tudo passa pela filtragem centralizada (segredos conhecidos, tokens, cookies, emails, números de cartão, URLs de autenticação); áudio, cookies do browser, credenciais e stderr nativo não são guardados. **A filtragem não é infalível e não remove nomes próprios ou moradas visíveis numa página com login:** os logs são dados privados, ficam só no PC e a pasta está ignorada pelo Git. Revê qualquer log antes de o partilhar.

A retenção é manual, sem remoção por idade. Depois de confirmar que a execução terminou, podes eliminar apenas a pasta escolhida com `Remove-Item -LiteralPath '.\logs\AAAA-MM-DD\HH-mm-ss_ID' -Recurse`. Nenhum log de utilização é eliminado automaticamente. Os smokes podem voltar a gerar artefactos de teste após a limpeza inicial.

## Limitações

- HTTP na LAN não cifra token nem áudio. Usar apenas rede de confiança; não expor backend, MCP ou perfil à Internet.
- Sessões do backend estão em memória e conservam até 32 registos. Reiniciar perde a consulta de sessões ativas; a app informa resultado desconhecido e não reenvia automaticamente.
- Em segundo plano, o iOS pode suspender a app. O polling retoma ao regressar; não existe execução de áudio em background. TTS depende da saída/estado do dispositivo.
- Cancelar impede continuação, mas não desfaz alterações já executadas. Sem resultado final estruturado, alterações parciais podem ficar sem detalhe no resumo; verificar o website.
- O Continente pode alterar a interface ou exigir consentimento/região/CAPTCHA. Não existem bypasses nem garantia de sucesso. Login autenticado/carrinho real e regressão final no iPhone exigem validação manual.
- O Codex depende de acesso, disponibilidade e limites da conta ChatGPT. O MVP não é uma solução para compras sem supervisão.
- O agente local depende do modelo e da VRAM: modelos pequenos são lentos (dezenas de segundos por passo) e podem falhar onde o Codex consegue. Uma página do Continente tem cerca de 230 mil caracteres (~65k tokens): o loop local entrega páginas grandes em partes e o modelo pede as seguintes com `read_page_part`, sem cortar conteúdo (`paged_results`). Só se uma parte ainda não couber é encurtada com uma nota explícita (`truncated_results`), porque o Ollama cortaria o início da conversa sem aviso. O Codex gere o próprio contexto e não usa paginação.
- Antes do bloqueio de controlos do carrinho, modelos locais chegaram a alterar o carrinho sem pedir aprovação. O bloqueio é heurístico; testar modelos locais apenas em carrinhos de teste.
