# Backend

[Português](README.pt.md) · [Project](../README.md) · [Architecture](../docs/en/architecture.md) · [Setup](../docs/en/setup.md)

Python API that runs the agents and the browser on the PC. The commands assume this folder as the working directory.

## Structure

```text
api/            HTTP routes, authentication, login service
agents/         base.py (contract), registry.py (models.toml)
  codex/        external harness: app-server protocol, isolation, events
  local/        our loop: agent, guardrails, context, MCP client
  llm/          LLMClient and OllamaClient
  login/        login loop, separate from shopping
  prompts/      business rules and mechanics of the local loop
mcp_server/     Call2Cart MCP server
  tools/        cart_request_approval
  middleware/   cart guard, checkout guard, control hints, metrics
  browser/      dedicated profile and manual login
  login/        login MCP server
sessions/       session life cycle, public models, logs, redaction
approvals/      immutable proposals and decisions
speech/         Parakeet and Whisper
runtime/        Windows process tree
tests/          unit/, smoke/, support/
models.toml     models offered to the app; the first is the default
login.toml      model and limits of the agent login
```

## API

```text
GET  /health                     public
GET  /agent/models               models from models.toml
POST /agent/sessions             {"text": "...", "model": "codex"}
GET  /agent/sessions/{id}
POST /agent/sessions/{id}/cancel
POST /agent/sessions/{id}/approvals/{approval_id}/decision   {"approved": true}
POST /speech/transcribe          Whisper
POST /speech/transcribe/parakeet Parakeet
```

Every route except `/health` needs `Authorization: Bearer <CALL2CART_API_TOKEN>`. The full contract is at `/docs` while the backend is running. Use a single worker: only one browser task runs at a time, and a second one receives 409. Up to 32 recent sessions are kept in memory.

## MCP server

It forwards a fixed list of Playwright MCP tools and adds `cart_request_approval`. Tools that run code are excluded. Without the approval service, the approval tool refuses explicitly.

| Module | What it does |
|---|---|
| `cart_guard.py` | Knows the name behind each element reference and refuses cart controls without an approval. An approval covers the quantity plus one extra click. Actions must use a reference from the latest page read |
| `checkout_guard.py` | Refuses checkout and payment pages and buttons. If a checkout page opens, only leaving it is allowed |
| `control_hints.py` | Adds words from the page code to icons without a name, for example `[hint: minicart cart]` |

`CALL2CART_APPROVAL_URL` and `CALL2CART_APPROVAL_TOKEN` are created per task. Do not set them by hand.

## Local loop

`agents/local/guardrails.py` limits a task to 60 tool calls and stops repeated identical calls, invalid arguments and replies without tools, always explaining the error to the model. The final result goes through a `finish` tool that is validated.

A page that does not fit is split into parts and the model asks for the next one with `read_page_part`. If a part still does not fit, it is shortened with an explicit note.

## Configuration

`.env.example` documents every variable. The main ones:

| Variable | Use |
|---|---|
| `CALL2CART_API_TOKEN` | Required. The same value is entered in the app |
| `CALL2CART_BROWSER_MODE` | `isolated` (default) or `persistent` |
| `CALL2CART_OLLAMA_URL` | Ollama address |
| `CALL2CART_PLAYWRIGHT_CLI` | Path to an installed official `cli.js`. Empty uses `npx` |
| `CALL2CART_TASK_TIMEOUT` | Active work per task, 900 s by default |

For the login service: `CALL2CART_LOGIN_CERT`, `CALL2CART_LOGIN_KEY` and `CALL2CART_LOGIN_PORT`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q
```

The unit tests use fake agents and local pages. On Windows, `test_codex_api` or `test_speech_api` may occasionally fail with `WinError 10053`, when a local connection is closed before the test reads the answer. Run them again to confirm. The smoke tests use real agents and a real browser:

```powershell
.\.venv\Scripts\python.exe -m tests.smoke.use_cases --model codex --store fixture --case all --playwright-cli PATH-TO-CLI.JS
```

`use_cases.py` runs the eight benchmark cases through the same API as the app, and decides each approval with `--approve all|none|ask`. `--playwright-cli` is the `cli.js` of an installed official Playwright MCP package. The store `fixture` is the [controlled store](../controlled_store/README.md). **With a real store it changes the real cart of that account.** Use only test accounts that you own.

Other smoke tests: `cart_approval_smoke`, `browser_profile_smoke`, `codex_http_smoke` and `login_smoke`. The Codex ones need the Codex CLI in the `PATH`. Generated files go to `tests/artifacts/`, which Git ignores.

## Logs

Each session writes to `logs/YYYY-MM-DD/HH-mm-ss_ID/`:

```text
resumo.md              readable summary: request, steps, approvals, result
detalhe/sessao.json    model, duration, tokens, guardrails, metrics
detalhe/passos.jsonl   each tool call and approval
detalhe/conversa.jsonl messages exchanged with the model
detalhe/snapshots/     large page reads
```

Logs may contain personal data shown on a page, even after filtering. They stay on the PC, Git ignores them and nothing deletes them automatically. Review them before sharing.
