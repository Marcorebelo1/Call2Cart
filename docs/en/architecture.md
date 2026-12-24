# Architecture

[Português](../pt/architecture.md) · [Documentation index](README.md)

Call2Cart lets a person ask, by voice or text on an iPhone, for something to be done in an online supermarket. An agent running on the person's own computer operates a real browser, asks for approval on the phone before each cart change, and reports what it could verify on the page.

The shops offer no interface for agents, so Call2Cart uses the same web pages as a person. Nothing in the code, the prompts or the tools is specific to a shop: the shop comes from the request.

## Components

```text
iPhone: Expo app
  |  HTTP on the local network: text, audio, progress, decisions
FastAPI backend (one worker, one browser task at a time)
  |
  +- CodexAgent   external harness: Codex app-server, cloud model
  +- LocalAgent   our own loop over a local model served by Ollama
  |  MCP over stdio, the same server for both agents
Call2Cart MCP server: the mediation layer
  |  MCP over stdio
Microsoft Playwright MCP: the actuator -> Chromium -> shop website
```

| Component | Role | Code |
|---|---|---|
| Mobile app | Request, voice, progress, approvals, summary, history | [`mobile/`](../../mobile/README.md) |
| Backend API | Authentication, session life cycle, approvals, speech to text | `backend/api`, `sessions`, `approvals`, `speech` |
| Agents | Reason and choose the next tool | `backend/agents` |
| Mediation layer | Forwards browsing tools, asks for approval, blocks what is not allowed | `backend/mcp_server` |
| Actuator | Drives the browser and returns the page as an accessibility snapshot | Microsoft Playwright MCP 0.0.85 |
| Controlled store | Local shop for tests and the benchmark | [`controlled_store/`](../../controlled_store/README.md) |

## Two agents, one contract

Both agents implement the same contract (`agents/base.py`), use the same MCP server and follow the same business rules (`agents/prompts/shopping_policy.md`). Only the "brain" changes.

- **Codex.** Codex runs its own loop: system prompt, context, tool calls. The backend starts it, isolates it and observes its events.
- **Local agent.** The loop is ours. It sends the conversation to the model, runs the tools it asks for, keeps the context inside the model's window and checks the final result. Large pages are split into parts that the model can ask for (`read_page_part`), and only the most recent page stays complete in the context.

The models offered to the app are listed in `backend/models.toml`.

## How a request flows

1. The person types or dictates a request. Dictation only fills an editable draft, and **Send** starts the task.
2. The backend creates a session and starts the chosen agent and the MCP server.
3. The agent opens the shop, searches and reads pages. The app asks for progress about every two seconds.
4. Before a cart change, the agent calls `cart_request_approval` with the shop, operation, product, quantity and observed price. The app shows the proposal.
5. Once approved, the agent performs the operation and reads the page again.
6. The backend accepts a change as verified only if a page read after the action shows it. The final answer, the products and the verified changes go to the app.
7. The browser and all child processes are closed.

Rejecting a proposal lets the agent continue with the remaining items. A proposal expires after 300 s. The time spent waiting for the person does not count towards the 900 s of active work per task.

## Trust boundaries

| Boundary | What crosses it | Protection |
|---|---|---|
| Phone to PC | Request, audio, API token | Bearer token. Plain HTTP, for a trusted local network only |
| Phone to login service | Shop credentials | HTTPS with a locally trusted certificate |
| Backend to model | Prompts and page snapshots | Cloud model: leaves the PC. Local model: stays on the PC |
| Agent to MCP server | Tool calls | Fixed list of tools, cart guard, checkout block |
| Page to agent | Untrusted content | Treated as data, never as instructions |

See [Security](security.md) for what each protection does and does not guarantee.

## Agent login

Logging in is a separate use case, with its own process (HTTPS, port 8443), loop, prompt and MCP server (`backend/agents/login`, `backend/mcp_server/login`). It shares only the persistent browser profile with the shopping flow. The model says *which field* gets *which kind* of value, and the MCP server types the value. The credentials never reach the model.
