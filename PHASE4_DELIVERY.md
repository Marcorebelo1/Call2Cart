# Fase 4 — Entrega Call2Cart

16 de novembro de 2026 · Windows / PowerShell · base auditada: `25e9c40`.

## A. Resumo executivo

A produção utiliza exclusivamente Codex app-server, com autenticação ChatGPT no PC. Foram removidos o agente Ollama, os endpoints/clientes antigos e os scripts que os exercitavam. Preservaram-se voz, progresso, aprovações, cancelamento, perfil persistente, produtos com links, resumo e histórico. Não foi implementada funcionalidade nova nem realizado checkout, login automático ou alteração a um carrinho real.

A suite backend passa em descoberta monolítica; mobile, typecheck, lint, Expo Doctor e exports passam. A integração real foi executada numa loja fictícia e a persistência foi verificada por uma página local independente. A regressão final num iPhone físico e o login/carrinho autenticado do Continente ficam pendentes do utilizador.

## B. Arquitetura final

```text
iPhone / Expo — texto, gravação, TTS, UI, histórico JSON
  ↕ HTTP: sessões, polling, áudio e decisões
FastAPI — autenticação, exclusão de concorrência e sessões em memória
  ↕ JSON-RPC / stdio
Codex app-server — raciocínio, contexto e escolha autónoma de ferramentas
  ↕ MCP / stdio
Call2Cart MCP Server — proxy FastMCP + cart_request_approval
  ↕ MCP / stdio
Microsoft Playwright MCP → browser local → website
```

`agents/` adapta o protocolo e gere processos; `sessions/` define dados públicos; `approvals/` coordena propostas/decisões; `speech/` mantém Parakeet e Whisper. O MCP não importa o adaptador Codex e pode ser utilizado por outro cliente stdio. Não existe scraping próprio nem navegação programada por loja.

## C. Limpeza realizada

A auditoria precedeu as remoções. Os modelos e a autenticação foram migrados e validados por 22 testes de Codex/resultados/voz antes de eliminar os seus módulos antigos.

| Grupo | Alteração e razão |
| --- | --- |
| Modelos | `agent/session.py` → `sessions/models.py`: `Product`, `CartProduct`, `Activity`, `CartChange`, `SessionSummary` e o relatório mínimo utilizado pelo Codex. Eliminados o parser de resposta/links específico do Continente e o acumulador de carrinho legado. |
| Autenticação | `api/agent.py:authorize` → `api/auth.py`; Codex e ambas as rotas STT usam a mesma função e respostas HTTP. |
| Agente antigo | Eliminados `agent/{__init__,artifacts,cart,guardrails,orchestrator,session,trace}.py`, `llm/{__init__,ollama_client}.py`, `mcp_client/{__init__,client}.py` e `api/agent.py`. Sem consumidores de produção restantes. |
| FastAPI | `api/main.py` deixa de criar locks/tarefas/rotas legadas; mantém sessões Codex, voz, saúde e shutdown Codex. |
| MCP | `mcp_server/poc.py` → `server.py`; nome e pontos de entrada atualizados no adaptador, preparação e testes. `proxy.py` conserva `build_playwright_client`; removido o arranque `build_proxy` sem proteção de aprovação/perfil. Pacote oficial fixado em 0.0.85. |
| Scripts antigos | Eliminados `agent_smoke.py`, `ollama_smoke.py`, `mcp_smoke.py`, `codex_poc.py` e `poc_session_probe.py`: dependiam do fluxo retirado ou duplicavam verificações agora cobertas pelos smokes atuais. Os seus relatórios históricos permanecem. |
| Testes antigos | Eliminados `test_agent_api.py`, `test_agent_session.py`, `test_cart_agent.py` e `test_search_policy.py`, exclusivamente sobre endpoints, loop, parser e regras do agente retirado. Contratos de autenticação, resumo, concorrência e cancelamento continuam cobertos pelos testes Codex/voz/resultados. |
| Mobile | `agent-session.tsx` passa a um único fluxo; eliminado `followAgent` e o seu contrato HTTP; Definições deixam de oferecer Ollama. Retirados cancelamento e mensagens/limites exclusivos do fluxo antigo. O teste HTTP legado foi retirado; quatro verificações comuns foram adaptadas ao Codex. |
| Componentes preservados | `CodexSession`, STT/TTS, painel de aprovação, componentes de resultados, navegação e armazenamento do histórico mantêm o comportamento. `mobile/AGENTS.md` foi preservado. |
| Configuração | Nome visível e pacote npm Call2Cart; dependências Expo alinhadas dentro do SDK 58; lockfile atualizado e correções compatíveis de dependências transitivas de lint. |
| Documentação | README e AGENTS da raiz reescritos; README mobile reduzido a comandos/contexto útil; README2 eliminado após integrar arranque/IP/login no README. Cinco relatórios backend e o relatório mobile receberam aviso de histórico. |

Revisão dirigida: protocolo/cancelamento/limpeza Windows, locks de tarefa/perfil, aprovação por IDs, orçamento suspenso durante espera, resultados observados, polling sem sobreposição, recuperação, decisões únicas/409, voz só após Enviar, TTS e preservação do histórico. Os comportamentos existentes foram conservados.

**Correção concreta da revisão:** propostas aceitavam URLs com `code`, `session_id` ou `cookie`, que poderiam aparecer nos diagnósticos, enquanto os resultados finais já os recusavam. O teste de regressão falhou em cinco subcasos antes da correção. O validador existente foi movido para `sessions/urls.py` e reutilizado por propostas/resultados, sem dependência do MCP em Codex. Recusa também portas inválidas e espaços. Os testes finais passaram. O mecanismo de decisão/expiração e os seus tempos não foram alterados.

## D. Compatibilidade

- Mantidas as rotas `/agent/codex/sessions`, consulta, cancelamento, decisão e `/speech/transcribe[/parakeet]`, com o mesmo Bearer e contratos JSON. `/health` continua público; a rota interna loopback mantém segredo temporário por tarefa e permanece fora do OpenAPI.
- Removidas apenas `/agent/query` e `/agent/sessions` do agente retirado; testes confirmam 404. OpenAPI final tem sete caminhos públicos.
- Mantidos `cart`, `products`, `operations`, `cart_changes` e os resumos textuais antigos. Nenhuma migração/eliminação do histórico. Chaves de armazenamento inalteradas.
- `mcp_server.poc` e o arranque direto de `mcp_server.proxy` foram substituídos por `mcp_server.server`. Configurações MCP manuais externas antigas devem atualizar o comando; os pontos de entrada internos já estão atualizados. A entrada existente `call2cart_poc` em `.codex/config.toml`, local e ignorada, também foi adaptada ao novo módulo, preservando nome e restantes opções do cliente. Relatórios antigos conservam os comandos históricos devidamente assinalados.
- O nome apresentado é `Call2Cart` e o pacote npm `call2cart`. Slug `MechaniCall` e scheme `mechanicall` mantidos para compatibilidade de identidade/deep links. Sem troca de bundle identifier, limpeza de dados ou necessidade de reinstalação por esta fase.
- Removida a leitura de token via `EXPO_PUBLIC_*`; exemplos não contêm credenciais. O token é introduzido nas Definições e fica apenas em memória. Endereço continua a aceitar pré-preenchimento público, sem gravar credenciais no histórico.
- O Wi-Fi observado nesta execução é `192.168.68.102`; `/health` respondeu nesse IP no PC. O antigo `172.20.10.2` expirou e já não era o IP do Wi-Fi. Atualizado apenas o endereço no ficheiro local ignorado `mobile/.env.development.local`. Se a rede mudar, adaptar nas Definições.

## E. Testes e evidência

### Automatizados

| Verificação | Comando / resultado |
| --- | --- |
| Baseline Python | `python -m unittest discover -s tests -p "test_*.py" -q`: **94/94**, antes da limpeza. |
| Migração partilhada | `python -m unittest tests.test_codex_api tests.test_shopping_results tests.test_speech_api -q`: **22/22** antes da remoção. |
| Python final | `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q`: **61/61**, 10,621 s, incluindo o reforço de validação dos URLs. |
| Mobile final | `node --test tests/*.test.cjs`: **43/43**, incluindo voz/revisão/Enviar/TTS, aprovação, falhas, 409, recuperação, histórico e componentes estruturados. |
| TypeScript | `npx tsc --noEmit`: passou. |
| Lint | `npm run lint`: passou após atualização das dependências de lint. |
| Expo | `npx expo-doctor`: **20/20**, anteriormente 19/20 por versões desalinhadas. |
| Lockfile | `npm ci --dry-run --ignore-scripts`: passou; instalação reproduzível validada sem apagar dependências locais. |
| Export iOS | `npx expo export --platform ios --output-dir .expo/phase4-ios`: passou, bundle Hermes/assets. Não é um binário nativo nem teste físico. |
| Export web | `npx expo export --platform web --output-dir .expo/phase4-web`: passou, 15 rotas estáticas. |
| Instalação Python | `.\.venv\Scripts\python.exe -m pip install --no-deps -e .`: passou, instalação editável atualizada com os pacotes finais. |
| Arranque | `.\backend\start.cmd` na raiz reconheceu a instância ativa sem duplicação; backend reiniciado sem tarefas de browser, saúde e autenticação verificadas. |
| Repositório | `git diff --check`: passou; auditoria de imports, exemplos, segredos e artefactos descrita em H. |

**Instabilidade Windows:** as falhas monolíticas anteriores (`test_cancel_waits_for_cleanup_and_keeps_activity`, WinError 10053/32, em `test_agent_api.py`) não se reproduziram nesta baseline, que passou os 94 testes. Surgiram avisos de socket/transport e um callback WinError 10054, sem falha de teste. Depois da limpeza, a descoberta normal passou com os 61 testes preservados, antes e depois da revisão. Não se demonstrou uma causa definitiva das falhas anteriores, nem se afirma tê-las corrigido. O teste antigo foi retirado porque o endpoint/implementação que exercitava foram eliminados; não se retiraram testes Codex/voz relevantes para obter verde. Persistem avisos transitivos de depreciação WebSockets/Uvicorn e, ocasionalmente, de tarefas lentas em debug.

Uma tentativa opcional de instalação sem isolamento de build falhou por falta de `bdist_wheel` no ambiente local. O comando normal com isolamento declarado no `pyproject.toml` passou, sem instalar novas dependências de execução. A falha não afetou os imports/testes nem foi escondida.

**Dependências npm:** `npx expo install --fix` alinhou as dependências do SDK 58, mantendo React 19.3 e RN 0.88.1. O plano de `npm audit fix --dry-run` foi revisto e aplicaram-se apenas correções compatíveis de ferramentas de lint, sem `--force`. Avisos passaram de 9 (incluindo um alto) para **3 moderados** na cadeia `expo → @expo/fingerprint → minimatch`. O npm sugere Expo 52 para os eliminar automaticamente, uma mudança incompatível com o âmbito; não foi aplicada. O npm também assinala o postinstall transitivo `unrs-resolver` ainda sem aprovação explícita; lint/typecheck/exports funcionaram com o estado instalado.

Logs locais ignorados: `backend/tests/artifacts/phase4-{baseline,migration,final-backend,package,url-red,preparation}.log` e `mobile/.expo/phase4-*.log`. Nenhum destes artefactos é parte da entrega versionada.

### Integração real controlada

```powershell
# Em backend/, substituir CLI pelo caminho do cli.js oficial instalado:
.\.venv\Scripts\python.exe -m tests.cart_approval_smoke --playwright-cli CLI --quick --structured-results
.\.venv\Scripts\python.exe -m tests.browser_profile_smoke --playwright-cli CLI
.\.venv\Scripts\python.exe -m tests.browser_profile_smoke --playwright-cli CLI --prepare-only
```

Primeiro smoke completo: `cart-approval-20261116T215538Z/results.json`, em artefactos ignorados.

| Caso | Resultado observado independentemente |
| --- | --- |
| MCP externo | Cliente MCP Python, sem Codex: 13 ferramentas, navegação e snapshot reais; aprovação sem serviço configurado devolveu erro explícito. |
| Escolha e adições | A aprovado, B rejeitado, C aprovado; loja terminou com A=1 e C=1. Nenhuma mutação enquanto se aguardava decisão. |
| Resultado estruturado | Três links de produtos observados; apenas A e C na lista de alterações executadas, com os IDs aprovados. |
| Quantidade | A passou para 3, com uma aprovação lógica e quantidade final no resumo. |
| Remoção | C removido, com a operação estruturada correspondente. |
| Esvaziar | Carrinho terminou vazio, com `clear` confirmado. |
| Cancelar na aprovação | Proposta cancelada, sem mutação; recursos fechados, perfil preservado. |
| Recuperação | Nova sessão consultou o carrinho vazio após cancelamento. |

A repetição completa na versão final, após o reforço dos URLs, também passou: `cart-approval-20261116T221205Z/results.json`. Confirmou novamente as três decisões, quantidades, remoção, esvaziar, resumo estruturado, cancelamento, limpeza e recuperação, além do MCP independente.

Perfil: `browser-profile-20261116T220037Z/results.json`. Marcador local ausente antes, gravado em modo persistente, observado numa tarefa nova, ausente em modo isolado, preservado depois de cancelamento. O teste de conflito recusou o segundo browser sem alterar o primeiro. Não eram cookies de autenticação real. Todos os casos verificaram limpeza de recursos. `--prepare-only` abriu/fechou uma página local visível em 7,272 s, sem login nem inspeção de dados de conta.

Não foi repetida a espera real de cinco minutos: não houve alteração ao mecanismo/tempos de aprovação. Expiração ao limite de 300 s, cancelamento e decisões tardias continuam cobertos pelos testes automatizados. A evidência longa anterior está no relatório histórico de aprovações.

### Checklist final no iPhone — pendente

- [ ] PC e iPhone na mesma LAN; abrir `/health` no Safari e configurar endereço/token na app.
- [ ] Reiniciar Expo após as dependências atualizadas e recarregar a app. Confirmar o nome Call2Cart e ausência da seleção Ollama.
- [ ] Enviar texto e acompanhar progresso real; impedir duplo Enviar enquanto a tarefa está ativa.
- [ ] Gravar, parar, transcrever, rever/editar; confirmar que nada executa antes de Enviar.
- [ ] Aprovar uma proposta, rejeitar outra e confirmar continuação; toque repetido não deve duplicar decisão.
- [ ] Cancelar durante pesquisa e durante aprovação; esperar estado confirmado, sem falso sucesso.
- [ ] Resumo mostra produtos com links e alterações da sessão, incluindo quantidade e remoção.
- [ ] Abrir links; fechar/reabrir a app e consultar Resumo/Histórico, incluindo uma sessão antiga textual.
- [ ] Verificar TTS, mute/parar/repetir e saída de áudio no iPhone.
- [ ] Ir a segundo plano e regressar; retomar consulta sem criar outra sessão.
- [ ] Interromper Wi-Fi e recuperar; POST não deve ser repetido automaticamente. Após recarregar, reintroduzir token para recuperar o ID ativo.

## F. Executar o projeto

1. Seguir o [README](README.md) para instalar Python/npm, preparar os modelos de voz e autenticar `codex login` pela conta ChatGPT no PC.
2. Criar `backend/.env` a partir do exemplo, apenas se ainda não existir; definir token privado. Para guardar autenticação do website, selecionar `CALL2CART_CODEX_BROWSER_MODE=persistent`.
3. Sem tarefas de browser, executar em `backend/` `.\.venv\Scripts\python.exe -m mcp_server.prepare_browser`. Login só na janela; Enter no terminal fecha e guarda. Usar o mesmo perfil/caminhos personalizados do backend.
4. Na raiz, `.\backend\start.cmd`; noutra janela, `cd mobile` e `npx expo start --lan` (após `npm ci` na primeira instalação). Codex app-server/MCP/browser arrancam automaticamente quando se envia uma tarefa.
5. Configurar IP atual e token nas Definições; testar primeiro uma pesquisa, depois uma alteração com aprovação. Rede local de confiança, um worker, sem exposição à Internet.

O backend ficou ativo na porta 8000 nesta execução. `/health`, autenticação e os sete caminhos OpenAPI finais foram confirmados em loopback, e `/health` no IP Wi-Fi atual **a partir do PC**. Isto não substitui o teste físico no iPhone. O `.env`, modelos, perfis e histórico do utilizador não foram eliminados.

## G. Limitações e pendências

- Regressão física final no iPhone e login/reutilização de autenticação real do Continente: pendentes. Preparar o perfil não prova login. Nenhum carrinho real foi alterado.
- Antes de testar uma mutação real: obter autorização explícita para essa execução, pedir a aprovação na app, verificar o website e não avançar para checkout.
- Aprovação semântica depende de Codex perante ferramentas genéricas; não existe classificador transacional de todos os cliques de uma loja. Resultado estruturado e aprovação não tornam o sistema adequado a compras sem supervisão.
- Cancelar não desfaz alterações já executadas; uma interrupção antes do resultado final pode deixar alterações parciais sem detalhe no resumo. Verificar o website.
- HTTP LAN transmite token/áudio sem cifra. Tokens não persistem no mobile; reintroduzir ao recarregar. Backend guarda sessões em memória, até 32, perdidas ao reiniciar. Histórico local permanece.
- Disponibilidade/limites da conta ChatGPT, protocolo Codex experimental e mudanças/restrições dos websites podem impedir uma tarefa. Sem bypass de CAPTCHA.
- Sem execução de áudio em background iOS, novos agentes, WebSockets/SSE, cloud, base de dados nova ou redesign. Três avisos npm moderados transitivos permanecem, conforme E.

## H. Estado final do repositório

Base inicial limpa, sem alterações locais a preservar. As alterações de C ficam no working tree, sem commit ou push. Foram adicionados `api/auth.py`, `mcp_server/server.py`, `sessions/{__init__,models,urls}.py` e este relatório; as remoções/migrações estão discriminadas em C. `mobile/AGENTS.md` manteve-se inalterado.

A pesquisa dos imports/pontos de entrada ativos não encontrou consumidores de `agent/`, `llm/`, `mcp_client/`, `api.agent` ou `mcp_server.poc`. Referências a endpoints antigos nos testes confirmam a sua remoção; referências nos relatórios assinalados são históricas. Slug/scheme antigos são exceções de compatibilidade documentadas.

A auditoria dos ficheiros versionados e novos não encontrou atribuições reais de tokens/chaves nem ficheiros `.env`, modelos, perfis, cookies, `node_modules`, `.venv`, `.expo`, exports ou logs indevidamente versionados. O exemplo de token do backend ficou vazio; fixtures têm apenas valores fictícios identificados. Cache `.pyc` dos três pacotes retirados foi removida após verificar os destinos dentro do workspace e a ausência de outros ficheiros. Dados locais do utilizador foram preservados. Esta verificação incide no estado atual, não constitui uma auditoria de todo o histórico Git.
