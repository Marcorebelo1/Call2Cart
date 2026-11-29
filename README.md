# Call2Cart

Assistente de compras por texto ou voz, com interface de chamada no iPhone. O Codex pesquisa e compara produtos no browser do PC, solicita aprovação para alterar o carrinho e devolve uma resposta, produtos com links e alterações verificadas. O Resumo mostra a última sessão; o Histórico conserva sessões anteriores, incluindo erros e cancelamentos.

## Arquitetura

```text
iPhone — React Native / Expo / TypeScript
  │ HTTP: texto, áudio, progresso por polling, decisões e cancelamento
FastAPI — sessões em memória, autenticação e aprovações
  │ JSON-RPC / stdio
Codex app-server — um agente, conta ChatGPT do PC
  │ MCP / stdio
Call2Cart MCP Server — proxy independente + cart_request_approval
  │ MCP / stdio
Microsoft Playwright MCP → browser local → website
```

O mobile grava/transcreve para um rascunho editável; **só Enviar inicia a execução**. STT local: Parakeet v3, com endpoint Whisper também disponível. TTS: `expo-speech`. O Codex escolhe as ferramentas autonomamente; não existem scripts de compras por loja ou um ciclo de raciocínio implementado em Python. Checkout, pagamentos e encomendas estão fora do âmbito.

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

Nas Definições da app, coloca `http://IP-DO-PC:8000` e o token configurado no PC. O endereço pode ser pré-preenchido por `EXPO_PUBLIC_CALL2CART_BACKEND_URL` em `mobile/.env.development.local`. **O token é introduzido na app e fica apenas em memória**: reintroduz após recarregar. Variáveis `EXPO_PUBLIC_*` são texto público no bundle e não servem para credenciais. Áudio temporário é apagado após transcrição; o histórico guarda apenas os campos públicos da sessão.

O nome apresentado e o pacote npm são Call2Cart. O slug `MechaniCall` e o scheme `mechanicall` são identificadores de compatibilidade preservados para evitar alterar a identidade Expo/deep links. As chaves `call2cart-history-v1` e `call2cart-active-codex-v1` mantêm-se. Não é necessária reinstalação por esta limpeza.

## Perfil persistente e login manual

Em `backend/.env`, define `CALL2CART_CODEX_BROWSER_MODE=persistent`. Sem isso, o modo `isolated` descarta a autenticação ao terminar. O perfil dedicado fica, por defeito, em `%LOCALAPPDATA%\Call2Cart\browser-profile`, fora do repositório. Não utiliza o perfil habitual do Chrome.

Sem tarefas de browser em execução, em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m mcp_server.browser.prepare
```

O helper abre o Continente numa janela visível, sem LLM. Faz login **apenas nessa janela** e prime Enter no terminal para fechar e guardar corretamente. Se usares caminhos personalizados no `.env`, passa os mesmos com `--profile-dir` e `--playwright-cli` ao helper; este não carrega `.env` automaticamente. Nunca removas locks do Chromium nem abras o mesmo perfil em simultâneo.

Inicia depois uma tarefa nova e confirma visualmente a reutilização da sessão. Login real e reutilização de autenticação no Continente continuam pendentes de validação do utilizador. Uma alteração ao carrinho real requer autorização explícita para essa execução e aprovação na app. Nenhuma password segue para o agente.

## Aprovações e resultados

Cada proposta imutável tem IDs de sessão e aprovação, operação, artigo e quantidade. Aprovar autoriza essa operação lógica uma vez; rejeitar permite continuar os restantes artigos. Sem decisão, expira ao fim de 300 s. O orçamento de trabalho ativo é 900 s por defeito, suspenso durante a espera humana; comunicação/navegação usam 90 s e cancelamento/limpeza 15 s. As opções estão em `backend/.env.example`.

Autorizar não significa sucesso: o agente executa e observa o carrinho antes de registar a alteração. Os resultados estruturados validam links observados, aprovação e sequência de interação/observação. O Resumo/Histórico mostram até cinco produtos principais e as alterações dessa sessão, incluindo remoções e quantidades; não são uma cópia do carrinho completo.

Limitação: a autorização semântica depende do agente. Ferramentas genéricas como `browser_click` não fornecem uma barreira transacional que classifique todas as mutações de qualquer loja. O sistema não garante proteção contra um agente que desrespeite as instruções. Conteúdo da página é tratado como dados não confiáveis. Validar numa loja fictícia antes de utilizar contas reais.

## API e MCP

```text
GET  /health                              # público
POST /speech/transcribe                   # Whisper, áudio binário
POST /speech/transcribe/parakeet           # Parakeet, áudio binário
POST /agent/codex/sessions                 # {"text":"..."}, até 2000 caracteres
GET  /agent/codex/sessions/{id}
POST /agent/codex/sessions/{id}/cancel
POST /agent/codex/sessions/{id}/approvals/{approval_id}/decision
                                          # {"approved":true|false}
```

Todas as rotas de voz/sessão exigem `Authorization: Bearer ...`. `/docs` descreve o contrato público. Uma tarefa de browser por processo; usar **um worker**. A rota interna de aprovação é restrita a loopback e a um segredo temporário por execução, diferente do token do iPhone; não é uma API pública.

Um cliente MCP externo pode iniciar `python -m mcp_server.server` com cwd `backend/` e o Python da `.venv`. Não depende do Codex: encaminha ferramentas oficiais e acrescenta apenas `cart_request_approval`. Em modo persistente expõe 12 ferramentas de navegação e aprovação; execução arbitrária de código fica excluída. Sem serviço de aprovação configurado, a ferramenta recusa explicitamente. Não configurar manualmente `CALL2CART_APPROVAL_URL/TOKEN` para contornar a aprovação. Transportes internos são stdio, sem servidor HTTP MCP.

## Testar

Em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q
.\.venv\Scripts\python.exe -m tests.smoke.cart_approval_smoke --playwright-cli CAMINHO-CLI-OFICIAL --quick --structured-results
.\.venv\Scripts\python.exe -m tests.smoke.browser_profile_smoke --playwright-cli CAMINHO-CLI-OFICIAL
```

Os dois smokes usam Codex/Playwright reais, páginas locais e perfis temporários, sem contas nem compras. `--quick` omite as esperas longas de expiração; não altera a aprovação em produção. O primeiro verifica o carrinho pelo servidor da loja fictícia e testa também um cliente MCP independente. Os artefactos ficam em `backend/tests/artifacts/`, ignorados pelo Git.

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

As sessões da API/mobile escrevem em `backend/logs/AAAA-MM-DD/HH-mm-ss_ID/`, com hora local e offset explícito. O ID completo consta dos metadados. `session.log` é a cronologia incremental em português: pedido filtrado, etapas observadas, ferramentas/argumentos permitidos, decisões, verificações e resultado. `diagnostic.json` contém as métricas finais; `playwright/metrics.jsonl` é um auxiliar técnico do MCP. Os testes usam temporários ou `backend/tests/artifacts/`, sem misturar dados de utilização real.

Em `backend/`, escolhe a pasta da execução e acompanha o ficheiro:

```powershell
Get-ChildItem .\logs -Directory -Recurse
Get-Content -LiteralPath '.\logs\AAAA-MM-DD\HH-mm-ss_ID\session.log' -Tail 30 -Wait
```

Substitui os marcadores pelo caminho observado. Ctrl+C termina a leitura. Há um único nível de detalhe seguro, sem dumps DEBUG. Um log sem evento final pode indicar encerramento inesperado; não prova conclusão.

Não são guardados reasoning/chain-of-thought, snapshots/HTML completos, resultados brutos do browser, áudio, cookies, cabeçalhos, credenciais ou stderr nativo. A filtragem centralizada mascara padrões conhecidos de segredos, URLs de autenticação e valores conhecidos do ambiente; formulários desconhecidos omitem o texto. **A filtragem não é infalível:** os pedidos e descrições sanitizados continuam a ser dados privados. A pasta está ignorada pelo Git; revê qualquer log antes de o partilhar.

A retenção é manual, sem remoção por idade. Depois de confirmar que a execução terminou, podes eliminar apenas a pasta escolhida com `Remove-Item -LiteralPath '.\logs\AAAA-MM-DD\HH-mm-ss_ID' -Recurse`. Nenhum log de utilização é eliminado automaticamente. Os smokes podem voltar a gerar artefactos de teste após a limpeza inicial.

## Limitações

- HTTP na LAN não cifra token nem áudio. Usar apenas rede de confiança; não expor backend, MCP ou perfil à Internet.
- Sessões do backend estão em memória e conservam até 32 registos. Reiniciar perde a consulta de sessões ativas; a app informa resultado desconhecido e não reenvia automaticamente.
- Em segundo plano, o iOS pode suspender a app. O polling retoma ao regressar; não existe execução de áudio em background. TTS depende da saída/estado do dispositivo.
- Cancelar impede continuação, mas não desfaz alterações já executadas. Sem resultado final estruturado, alterações parciais podem ficar sem detalhe no resumo; verificar o website.
- O Continente pode alterar a interface ou exigir consentimento/região/CAPTCHA. Não existem bypasses nem garantia de sucesso. Login autenticado/carrinho real e regressão final no iPhone exigem validação manual.
- O Codex depende de acesso, disponibilidade e limites da conta ChatGPT. O MVP não é uma solução para compras sem supervisão.
