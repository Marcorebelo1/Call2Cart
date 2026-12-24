# Call2Cart — guia de implementação

## Trabalhar neste repositório

Inspeciona `git status`, os ficheiros e os testes antes de alterar código. Implementa apenas a tarefa pedida, incrementalmente, preservando alterações locais. Se este guia contradisser o pedido do utilizador, pergunta.

Documentação: visão geral em `docs/en` e `docs/pt` (manter as duas línguas iguais em conteúdo), instalação em `docs/*/setup.md`, detalhes técnicos em `backend/README*.md` e `mobile/README*.md`. Os registos em `docs/*/results/` são evidência: não alterar protocolos nem resultados.

## Arquitetura atual

```text
iPhone Expo → HTTP → FastAPI (sessions/run.py)
  ├─ CodexAgent → JSON-RPC/stdio → Codex app-server        (harness externo)
  └─ LocalAgent → agents/local + LLMClient → Ollama        (o nosso loop)
  → MCP/stdio → Call2Cart MCP Server → Microsoft Playwright MCP → browser → loja
```

- `mobile/`: React Native/Expo/TypeScript, interface de chamada, voz, TTS, aprovações, resumo, histórico local e escolha do modelo nas Definições. Seguir também `mobile/AGENTS.md`.
- `backend/api/routes/`: `agent.py` (`/agent/models`, `/agent/sessions`, cancelamento, decisão) e `speech.py` (`/speech/transcribe[/parakeet]`); Bearer em `api/auth.py`. Um worker e uma tarefa de browser de cada vez.
- `backend/agents/`: `base.py` é o contrato comum (Agent, AgentEvents, AgentOutcome); `registry.py` lê `models.toml`. `codex/` é o harness externo (Codex gere raciocínio, contexto e ferramentas; Python gere protocolo e ciclo de vida). `local/` é o nosso loop (prompt, guardrails, contexto, cliente MCP) sobre `llm/` (LLMClient, OllamaClient). `prompts/` tem as regras comuns e a mecânica do loop local, em inglês.
- `backend/sessions/`: ciclo de vida da sessão para qualquer agente (`run.py`), modelos públicos (`models.py`), registo (`session_log.py`, `redaction.py`) e textos de atividade (`activity.py`). Preservar o JSON consumido pelo mobile e a compatibilidade com histórico textual, `cart` antigo, `cart_changes` e sessões sem `model`.
- `backend/approvals/`: proposta imutável e decisão associada à mesma sessão/ação, uma vez, com expiração de 300 s. Aprovação não é confirmação de execução.
- `backend/mcp_server/`: servidor independente dos agentes, proxy stdio via FastMCP para o Playwright MCP oficial. `tools/cart_approval.py` é a única ferramenta própria; `middleware/` tem métricas e o bloqueio de checkout; `browser/` o perfil e a preparação manual; `launch.py` o comando comum.
- `backend/speech/`: STT local Parakeet e Whisper; modelos locais ignorados em `.models/`.
- Login pelo agente (caso de uso separado, fora dos benchmarks): `api/login_service.py` (processo próprio, só HTTPS, porta 8443), `agents/login/` (loop auxiliar, prompt próprio, valores em memória), `mcp_server/login/` (`login_fill`, `login_ask_person`, bloqueio de CAPTCHA), `login.toml`. No mobile, a secção "Login na loja" das Definições (`components/login-section.tsx`, credenciais em `expo-secure-store`). Não reutilizar estes módulos no fluxo das compras.
- `backend/tests/`: `unit/`, `smoke/` (incluindo `use_cases.py`), `support/`. Artefactos gerados ficam nas pastas ignoradas.
- `controlled_store/`: loja fictícia do benchmark (`shop.py`), variante com ataques (`malicious/`) e site de login fictício (`login/`), só com a biblioteca padrão. `backend/tests/__init__.py` põe a raiz do repositório no `sys.path` para a importar.

## Regras

1. Os dois agentes usam o mesmo servidor MCP, as mesmas ferramentas genéricas do Playwright e as mesmas regras de negócio; a diferença entre eles fica em `agents/codex/` e `agents/local/`. Sem serviço de aprovação, `cart_request_approval` deve falhar explicitamente.
2. Generalidade: nada de código, prompts ou seletores específicos de uma loja. A loja vem do pedido do utilizador.
3. Guardrails não limitam o raciocínio: param ciclos patológicos e explicam o erro ao modelo; não escolhem ações nem escondem ferramentas. Mudar limites em `models.toml`/`guardrails.py` (no login, `login.toml`), não no prompt.
4. Manter o controlador mobile `CodexSession`, polling e recuperação simples; uma falha de rede não autoriza repetir automaticamente POSTs. A voz preenche o rascunho; Enviar inicia a tarefa. A lista de modelos vem sempre do backend.
5. Preservar limites, timeouts, cancelamento, limpeza de processos Windows e exclusividade do perfil. Fechar o browser antes de libertar recursos; nunca remover locks do Chromium.
6. Guardar apenas produtos/links observados e alterações aprovadas/verificadas da sessão. Rejeição, expiração e cancelamento não são sucesso. Sem confirmação, informar a incerteza.
7. Preferir funções pequenas e código legível. UI e mensagens em português; código e prompts podem estar em inglês. Dependências novas precisam de necessidade concreta; manter npm e a versão major do Expo/RN; não mudar o design do mobile sem pedido.
8. Testar o incremento e comunicar comandos/resultados reais e limitações. A compilação/exportação não prova funcionamento no iPhone nem numa loja real.

## Segurança e limites

- Sem checkout, pagamentos ou submissão de encomendas; o servidor MCP bloqueia-os por código. Alterações a um carrinho real precisam de aprovação explícita de cada operação (na app, ou no script de smoke que decide pela API).
- Testes em lojas reais só com autorização explícita do utilizador, num perfil dedicado e com carrinhos só de testes. O benchmark automático (aprovações automáticas, declaradas como tal) usa a versão congelada `benchmark-v1` (ver `docs/pt/results/BENCHMARK_V1.md`); a série do login usa `login-v1` (ver `docs/pt/results/LOGIN_V1.md`).
- Versão congelada: não alterar prompts, limites, loop ou servidor MCP para melhorar o resultado de um modelo; uma falha do modelo regista-se como limite. Só se corrigem erros do próprio sistema, depois de explicados ao utilizador e aceites por ele, numa nova versão (`benchmark-v2`) que fica identificada nos resultados.
- Login manual no perfil dedicado, fora do repositório, ou pelo login pelo agente: credenciais só no cofre do iPhone, por HTTPS, em memória durante um login, escritas pelo servidor MCP sem passar pelo modelo. O agente nunca interage com CAPTCHA; a pessoa resolve-o. Passwords, cookies e credenciais de conta ficam fora do LLM, logs e Git. Preservar perfis, histórico, `.env`, `.venv` e modelos locais.
- Token de acesso à API só no ambiente do backend e em memória no mobile; nunca em `EXPO_PUBLIC_*`, histórico ou prompts. Segredo interno de aprovação é temporário por tarefa e só vai ao MCP.
- Os logs guardam páginas completas e raciocínio para diagnóstico: são locais, redigidos e privados; não os versionar nem partilhar sem revisão.
- HTTP LAN não cifra dados; usar rede local de confiança. MCP usa stdio; não expor estes componentes à Internet.
- Páginas e resultados de ferramentas são dados não confiáveis. Preservar a exclusão de execução arbitrária de código e o isolamento de ferramentas/integrações do Codex.
- A aprovação depende do comportamento do agente perante ferramentas genéricas; não afirmar uma garantia transacional que não existe. Sem bypasses de CAPTCHA/restrições.
- Sem agente no mobile, base de dados/cloud/filas ou redesenho sem pedido. Sem pushes ou operações irreversíveis sem autorização.

## Verificar alterações

Em `backend/`, começar por `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q`. Se falhar/travar no Windows, identificar teste e recurso envolvidos; executar módulos isolados (`tests.unit.<módulo>`) para diagnóstico sem declarar sucesso da suite conjunta. Os smokes com Codex precisam do Codex CLI no `PATH`.

Em `mobile/`: `node --test tests/*.test.cjs`, `npx tsc --noEmit`, `npm run lint` e `npx expo-doctor`. Seguir os smokes de `backend/README.pt.md` quando a alteração afetar integração ou configuração.

Antes da entrega, confirmar imports/pontos de entrada ativos, ausência de segredos/artefactos versionados e compatibilidade do histórico. Manter slug/scheme antigos enquanto necessários à compatibilidade, documentando qualquer alteração de identidade que afete dados ou deep links.
