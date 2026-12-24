# Security

[Português](../pt/security.md) · [Documentation index](README.md)

The main idea is that safety should not depend on the model obeying. The rules that matter are enforced by code outside the model. Some of those rules are heuristics, and this page says which ones.

## What the code enforces

| Protection | How it works | Limit |
|---|---|---|
| No checkout | The MCP server refuses checkout and payment pages and buttons such as "Finalizar compra" | Recognises generic words |
| Cart guard | A control whose name says it changes the cart works only after an approval | Does not check *which product* the click acts on |
| Approvals | Immutable proposal, bound to the session, valid once, 300 s | The benchmark script approved everything automatically |
| Verified changes | A change is reported only if a later page read shows it | Checks the product name, not the quantity |
| No arbitrary code | The tools that run code in the browser are not exposed, and the Codex shell, apps and web search are disabled | |
| Local logs | Known secrets, cookies, e-mails and card numbers are filtered | Not infallible, and names or addresses on a page may remain |

Rules that exist only in the prompt, such as treating page text as data, are a second line and may be ignored by a model.

## Credentials in the agent login

- The model never receives a credential. It names the field and the kind of value (`identifier`, `password` or `code`), and the MCP server types it.
- Tool results replace the values with `[IDENTIFIER]`, `[PASSWORD]` or `[CODE]`, also when they appear encoded in a URL.
- Values are typed only on the shop's domain and its subdomains, and the password at most once per login.
- The agent cannot click or type on a CAPTCHA. The person solves it.
- "Logged in" is accepted only after a confirmed fill followed by a submission.
- On the phone the credentials are kept in the iPhone's secure storage. On the PC they stay in memory for one login.

A reused session is itself a credential: hiding the password does not limit what the session can do.

## Known limits

These were observed in the tests and were **not** corrected, because the version is frozen:

1. The cart guard counts the clicks of an approval but does not confirm the product. Local models used this gap to make three unapproved changes on Continente.
2. The verification of changes does not confirm quantities.
3. The cart guard also blocks harmless controls whose name contains a cart word or symbol, such as "Remover Filtros" (remove filters) or the "×" that closes a panel.
4. `login_fill` counts the password as used before typing it, so a failed attempt cannot be repeated.
5. A click on a container may reach a button inside it without the guard recognising it.

## Safe use

- Use a trusted local network. The shopping API uses plain HTTP, so the token and the audio are not encrypted.
- Do not expose the backend, the MCP server or the browser profile to the Internet.
- Test local models only with test carts.
- Treat logs as private data: they contain full pages. Review them before sharing.
- Never put a token in an `EXPO_PUBLIC_*` variable, because it becomes public text in the app bundle.
