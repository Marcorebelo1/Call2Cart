# Backend

[English](README.md) · [Projeto](../README.pt.md) · [Arquitetura](../docs/pt/architecture.md) · [Instalação](../docs/pt/setup.md)

API em Python que corre os agentes e o browser no PC. Os comandos assumem esta pasta como diretório de trabalho.

## Estrutura

```text
api/            rotas HTTP, autenticação, serviço de login
agents/         base.py (contrato), registry.py (models.toml)
  codex/        harness externo: protocolo do app-server, isolamento, eventos
  local/        o nosso loop: agente, guardrails, contexto, cliente MCP
  llm/          LLMClient e OllamaClient
  login/        loop de login, separado das compras
  prompts/      regras de negócio e mecânica do loop local
mcp_server/     servidor MCP do Call2Cart
  tools/        cart_request_approval
  middleware/   guarda do carrinho, bloqueio de checkout, pistas, métricas
  browser/      perfil dedicado e login manual
  login/        servidor MCP de login
sessions/       ciclo de vida da sessão, modelos públicos, logs, filtragem
approvals/      propostas imutáveis e decisões
speech/         Parakeet e Whisper
runtime/        árvore de processos do Windows
tests/          unit/, smoke/, support/
models.toml     modelos oferecidos à app; o primeiro é o predefinido
login.toml      modelo e limites do login pelo agente
```

## API

```text
GET  /health                     pública
GET  /agent/models               modelos do models.toml
POST /agent/sessions             {"text": "...", "model": "codex"}
GET  /agent/sessions/{id}
POST /agent/sessions/{id}/cancel
POST /agent/sessions/{id}/approvals/{approval_id}/decision   {"approved": true}
POST /speech/transcribe          Whisper
POST /speech/transcribe/parakeet Parakeet
```

Todas as rotas, exceto `/health`, precisam de `Authorization: Bearer <CALL2CART_API_TOKEN>`. O contrato completo está em `/docs` com o backend a correr. Usar um só worker: só corre uma tarefa de browser de cada vez, e uma segunda recebe 409. Ficam em memória até 32 sessões recentes.

## Servidor MCP

Encaminha uma lista fixa de ferramentas do Playwright MCP e acrescenta `cart_request_approval`. As ferramentas que executam código estão excluídas. Sem o serviço de aprovação, a ferramenta de aprovação recusa explicitamente.

| Módulo | O que faz |
|---|---|
| `cart_guard.py` | Conhece o nome por trás de cada referência e recusa controlos do carrinho sem aprovação. Uma aprovação cobre a quantidade mais um clique. As ações têm de usar uma referência da leitura mais recente da página |
| `checkout_guard.py` | Recusa páginas e botões de checkout e pagamento. Se uma página de checkout abrir, só permite sair dela |
| `control_hints.py` | Junta palavras do código da página aos ícones sem nome, por exemplo `[hint: minicart cart]` |

`CALL2CART_APPROVAL_URL` e `CALL2CART_APPROVAL_TOKEN` são criados por tarefa. Não os definas à mão.

## Loop local

O `agents/local/guardrails.py` limita uma tarefa a 60 chamadas a ferramentas e trava chamadas idênticas repetidas, argumentos inválidos e respostas sem ferramentas, explicando sempre o erro ao modelo. O resultado final passa por uma ferramenta `finish`, que é validada.

Uma página que não cabe é dividida em partes, e o modelo pede a seguinte com `read_page_part`. Se uma parte ainda não couber, é encurtada com uma nota explícita.

## Configuração

O `.env.example` documenta todas as variáveis. As principais:

| Variável | Utilização |
|---|---|
| `CALL2CART_API_TOKEN` | Obrigatória. O mesmo valor é introduzido na app |
| `CALL2CART_BROWSER_MODE` | `isolated` (por defeito) ou `persistent` |
| `CALL2CART_OLLAMA_URL` | Endereço do Ollama |
| `CALL2CART_PLAYWRIGHT_CLI` | Caminho para um `cli.js` oficial já instalado. Vazio usa o `npx` |
| `CALL2CART_TASK_TIMEOUT` | Trabalho ativo por tarefa, 900 s por defeito |

Para o serviço de login: `CALL2CART_LOGIN_CERT`, `CALL2CART_LOGIN_KEY` e `CALL2CART_LOGIN_PORT`.

## Testes

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q
```

Os testes unitários usam agentes falsos e páginas locais. No Windows, o `test_codex_api` ou o `test_speech_api` podem falhar de vez em quando com `WinError 10053`, quando uma ligação local é fechada antes de o teste ler a resposta. Volta a corrê-los para confirmar. Os smokes usam agentes e browser reais:

```powershell
.\.venv\Scripts\python.exe -m tests.smoke.use_cases --model codex --store fixture --case all --playwright-cli CAMINHO-DO-CLI.JS
```

O `use_cases.py` corre os oito casos do benchmark pela mesma API da app e decide cada aprovação com `--approve all|none|ask`. O `--playwright-cli` é o `cli.js` de um pacote oficial do Playwright MCP já instalado. A loja `fixture` é a [loja controlada](../controlled_store/README.pt.md). **Com uma loja real, altera o carrinho real dessa conta.** Usar apenas contas de teste próprias.

Outros smokes: `cart_approval_smoke`, `browser_profile_smoke`, `codex_http_smoke` e `login_smoke`. Os do Codex precisam do Codex CLI no `PATH`. Os ficheiros gerados ficam em `tests/artifacts/`, que o Git ignora.

## Logs

Cada sessão escreve em `logs/AAAA-MM-DD/HH-mm-ss_ID/`:

```text
resumo.md              resumo legível: pedido, passos, aprovações, resultado
detalhe/sessao.json    modelo, duração, tokens, guardrails, métricas
detalhe/passos.jsonl   cada chamada a ferramenta e aprovação
detalhe/conversa.jsonl mensagens trocadas com o modelo
detalhe/snapshots/     leituras grandes de páginas
```

Os logs podem conter dados pessoais visíveis numa página, mesmo depois da filtragem. Ficam no PC, o Git ignora-os e nada os apaga automaticamente. Revê-os antes de os partilhar.
