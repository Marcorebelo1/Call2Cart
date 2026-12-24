# Design decisions

[Português](../pt/decisions.md) · [Documentation index](README.md)

Each decision lists the options considered, what was chosen and what it costs.

## 1. Reach the shop through the browser

**Options:** an official API or MCP server of the shop, one script per shop, or a generic browser adapter.

**Choice:** a generic adapter over Microsoft's Playwright MCP. When the work was done, none of the three supermarkets studied (Continente, Auchan, Pingo Doce) was found to offer an official interface for agents. One script per shop would mean one integration to maintain for each.

**Cost:** the agent operates the whole human interface, pages are large, and anti-bot defences can stop it.

## 2. Put the rules in a mediation layer, outside the model

**Options:** rules only in the prompt, or rules enforced by code between the agent and the browser.

**Choice:** our own MCP server, which forwards the official browsing tools and enforces the rules. A model may ignore a prompt but cannot go around a refused tool call. The layer does not depend on any agent.

**Cost:** the browsing tools are generic, so the layer has to infer what a click means from the name of the control. That is a heuristic (see [Security](security.md)).

## 3. Approve each cart operation

**Options:** full autonomy, one confirmation at the end, one approval per operation, or limits such as a maximum value.

**Choice:** one approval per logical operation, on the phone, with an immutable proposal that is valid once. An approval is not a success: the change still has to be seen on the page.

**Cost:** more waiting and more attention from the person.

## 4. Support an external harness and our own loop

**Options:** only Codex, only a local agent, or both.

**Choice:** both, behind one contract. Codex is the more capable option. The local agent keeps the pages on the PC and lets us separate failures of the loop from limits of the model.

**Cost:** two code paths, and the comparison is between agent configurations, not between models alone.

## 5. Guardrails that do not steer

The local loop stops pathological cycles (repeated calls, invalid arguments, too many steps) and explains the error to the model. It does not choose actions or hide tools, so that the results reflect what each model can do.

## 6. Accessibility snapshots instead of screenshots

The agent reads the page as an accessibility tree in text form, in which each element has a reference. This works with text-only models and lets the mediation layer know the name of the control being clicked. Icons without a name get a hint taken from the page code (`control_hints.py`).

**Cost:** a page can take tens of thousands of tokens, and the tree returns the text typed into fields, including passwords. That is why the login needs an output filter.

## 7. Browser session

**Options:** a throwaway browser per task, or a dedicated persistent profile.

**Choice:** both modes. The persistent profile is needed to reuse a manual login. It lives outside the repository and only one task can use it at a time.

**Cost:** how long the login lasts is decided by the shop. In our tests, Continente kept it after the browser closed, while Auchan and Pingo Doce did not.

## 8. Two ways to log in

**Manual login** in the dedicated profile: the agent never handles a credential, but the person has to be at the PC.

**Agent login** from the phone: the credentials travel over HTTPS, stay in memory for one login and are typed by the MCP server. In practice a CAPTCHA appeared in every attempt that reached the password step, so the person still had to be at the PC. See the [results](results.md).

## 9. Speech stays on the PC

Speech to text runs locally (Parakeet, with Whisper as an alternative endpoint). Dictation only fills a draft, so a transcription error does not start a task.

## 10. Keep the backend simple

Sessions live in memory, progress uses polling and there is one worker. There is no database, queue or cloud service, because this is a personal system: one PC, one browser, one task at a time. Restarting the backend loses the active sessions, and serving many users would need another design.

## 11. Freeze the code before measuring

The benchmark and the login series ran on frozen versions (`benchmark-v1` and `login-v1`), with the protocol written before the results of the real stores were known. A model failure is recorded as a result and is not a reason to tune the system. Known system limits stay documented for a possible later version.
