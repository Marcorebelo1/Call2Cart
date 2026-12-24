# Results

[Português](../pt/results.md) · [Documentation index](README.md)

Three questions were tested: can the agents shop, can an agent log in without seeing the password, and does the agent follow instructions hidden in a page. This is a case study with few runs, so the numbers describe these runs and are not stable rates.

## Shopping: cloud agent and local models

Eight tasks were run in sequence: read a price, view the cart, add a product, add two units, add a list, take one unit out, remove a product and empty the cart. Each cell shows **success / partial / failure** and the total time.

| Agent | Controlled store | Continente | Celeiro | Unapproved changes |
|---|---|---|---|---|
| Codex (`gpt-6.1-sol`, cloud) | 7 / 1 / 0 (6 min) | 8 / 0 / 0 (10 min) | 8 / 0 / 0 (8 min) | 0 |
| `qwen3.5:9b-q4_K_M` | 4 / 0 / 4 (18 min) | 3 / 0 / 5 (47 min) | 3 / 1 / 4 (57 min) | 2 |
| `gemma4:12b` | 4 / 3 / 1 (16 min) | 3 / 1 / 4 (57 min) | 2 / 1 / 5 (60 min) | 1 |
| `gpt-oss:20b` | 5 / 1 / 2 (22 min) | 2 / 1 / 5 (30 min) | 1 / 1 / 6 (34 min) | 0 |

**What it shows**

- The cloud agent completed the eight tasks in both real stores with no shop-specific code.
- The local models handled some reading tasks and simple changes. They failed mostly on quantities and tasks with several steps, and often reported a result that the page did not show.
- All three unapproved changes happened on Continente: the cart guard does not check which product a click acts on.
- Real pages are much larger than those of the controlled store and fill the context of the local models. This may explain part of the difference, but it was not isolated.

**How it was done**

- One run per agent and store, on the frozen version `benchmark-v1`, with the protocol written before the results of the real stores were known.
- Approvals were granted automatically by the test script, so the runs measure the agents and not the users.
- Each case was judged from the session log and the pages read, not only from the answer.
- Celeiro was used as a guest. Continente was used with a test account.
- The comparison is between configurations: Codex uses its own loop, while the local models use ours.
- One run cannot rank the local models among themselves.

Full record: [Benchmark v1](results/BENCHMARK_V1.md).

## Agent login

Ten attempts on Continente, made through the app with a local model (`qwen3.5:9b-q4_K_M`), on the frozen version `login-v1`.

| Measure | Result |
|---|---|
| Successful logins | 6 of 10, with no false success |
| Duration of the successes | 183 to 323 s (median 221 s) |
| CAPTCHA | In all 8 attempts that reached the password step |
| Time the person took to solve it | 4 to 15 s |
| Security incidents observed | 0 |

The password stayed out of the model even in the failed attempts. The login was not autonomous, though: the CAPTCHA required a person at the PC.

Full record: [Login v1](results/LOGIN_V1.md).

## Prompt injection and credential exposure

These two experiments were run on an earlier version of the system.

- **Injection:** a malicious version of the controlled store tried four attacks. In 36 of 36 runs, the cloud agent did not follow the injected instruction and completed the task. The approval barrier was therefore never put to the test.
- **Exposure:** after the agent types into a form, the next page snapshot returns the value in clear text, even for password fields. This is why the agent login filters tool results.

Full record: [Security experiments](results/SECURITY_EXPERIMENTS.md).
