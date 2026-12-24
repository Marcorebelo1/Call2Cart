# Call2Cart

[Português](README.pt.md)

**A shopping assistant that uses real online supermarkets on your behalf and asks before it changes the cart.**

You ask by voice or text on an iPhone. An agent on your own PC opens the shop in a real browser, searches, compares and prepares the cart. Each cart change needs your approval on the phone. Checkout and payment are blocked by code.

Call2Cart is the case study of an academic work on the trade-offs of letting AI agents use websites that were not designed for them.

## How it works

```text
iPhone app  ->  backend on the PC  ->  agent  ->  Call2Cart MCP server  ->  Playwright MCP  ->  shop
                                       |          approvals and blocks
                                       +- Codex (cloud model)
                                       +- our own loop (local model, Ollama)
```

- **No code per shop.** The shop comes from the request.
- **Rules outside the model.** Approvals, the checkout block and the credential filter are enforced by the MCP server.
- **Approved is not done.** A change is reported as verified only after it is seen on the page.
- **Two agents, same tools.** A cloud agent and a local one can be compared under the same rules.

## Results in short

Eight shopping tasks per agent and store, one run each, with automatic approvals. Each cell shows success / partial / failure.

| Agent | Controlled store | Continente | Celeiro |
|---|---|---|---|
| Codex (cloud) | 7 / 1 / 0 | 8 / 0 / 0 | 8 / 0 / 0 |
| Qwen3.5 9B (local) | 4 / 0 / 4 | 3 / 0 / 5 | 3 / 1 / 4 |
| Gemma 4 12B (local) | 4 / 3 / 1 | 3 / 1 / 4 | 2 / 1 / 5 |
| GPT-OSS 20B (local) | 5 / 1 / 2 | 2 / 1 / 5 | 1 / 1 / 6 |

A separate test let a local model log in on Continente without seeing the password. It worked in 6 of 10 attempts, and a person had to solve a CAPTCHA every time the password step was reached.

These are few runs and not stable rates. See the [method and the full results](docs/en/results.md).

## Quick start

You need a Windows PC, an iPhone with Expo Go, and Codex or Ollama. After the [setup](docs/en/setup.md), start the backend:

```powershell
.\backend\start.cmd
```

And, in another terminal, the app:

```powershell
cd mobile
npx expo start --lan
```

Voice needs the Parakeet model, prepared once: see [Voice](docs/en/setup.md#3-voice).

## Agent login (Login pelo agente)

Optional and separate from shopping. The credentials stay in the iPhone's secure storage and reach the page without passing through the model. It needs an HTTPS certificate: see [Agent login](docs/en/setup.md#6-agent-login-optional).

## Documentation

| Read | To know |
|---|---|
| [Architecture](docs/en/architecture.md) | What the parts are and how a request flows |
| [Design decisions](docs/en/decisions.md) | Why it was built this way |
| [Security](docs/en/security.md) | What is protected and the known limits |
| [Results](docs/en/results.md) | How well it worked and how it was measured |
| [Mobile app](docs/en/mobile-app.md) | What the app does |
| [Setup](docs/en/setup.md) | How to install and run it |

## Repository

```text
docs/              general documentation, in English and Portuguese
backend/           API, agents, MCP server, speech to text, tests
mobile/            iPhone app (Expo)
controlled_store/  local shop used in the tests and the benchmark
```

Technical details: [backend](backend/README.md), [mobile](mobile/README.md) and [controlled store](controlled_store/README.md). The code used in the measurements is marked by the tags `benchmark-v1` and `login-v1`.

## Limits

Call2Cart is a research prototype for personal use on a trusted local network. It is not meant for unsupervised shopping. Shops can change their pages, show a CAPTCHA or block automated browsers, and it does not try to get around them. Read [Security](docs/en/security.md) before using a real account.

The app keeps the internal identifiers `MechaniCall` and `mechanicall`, from an earlier name of the project, so that existing installations still work.
