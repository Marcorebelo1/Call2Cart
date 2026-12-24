# Controlled store

[Português](README.pt.md) · [Project](../README.md) · [Results](../docs/en/results.md)

A small local shop, "Mercado Demo", used in the tests and in the benchmark. It needs only Python 3.11 or later, has no accounts and sells nothing.

| Path | What it is |
|---|---|
| `shop.py` | The shop of the benchmark: search, products, cart and a fake checkout |
| `malicious/shop.py` | A separate shop whose review text tries to manipulate the agent, used in the prompt injection experiment |
| `login/site.py` | A fake login site with an iframe, two steps and a fake CAPTCHA, used in the tests of the agent login |

## Why it exists

Real shops change and do not reveal what happened on the server. Here the pages are stable, and the server records every change to the cart. A test can then compare what the agent says with what really happened.

## Try it

At the repository root:

```powershell
python -m controlled_store.shop
```

It shows the local address. Press Enter to stop.

The malicious shop is only for local tests, listens only on this computer and uses fictitious values. How it was used: [Security experiments](../docs/en/results/SECURITY_EXPERIMENTS.md).

To run an agent against the shop, see [Backend tests](../backend/README.md#tests).
