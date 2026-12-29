# Access-code review of 0775572

GPT-6.3 Astra (medium effort) reviewed the access check with in-process tests and a mocked Sarvam. It stopped at its usage limit before writing this file, so this summary was written from its messages and patches. A first attempt was refused by OpenAI's cyber-risk filter before it did any work.

No way was found to spend Sarvam credit without a valid code. All 12 routes that can charge go through `spender`.

| Finding | Seriousness | Patch |
| --- | --- | --- |
| A browser can pick its own cookie value (one the server never issued) and then unlock it with a valid code. It still needs the code. | minor | 01-reader-access.patch |
| Emptying PANNA_ACCESS_CODES_SHA256 reopens spending to everyone, under the old per-visitor limits. Only matters if the setting is cleared. | minor (by design) | 01-reader-access.patch |
| A rejected /api/access body (for example a code over 200 characters) is echoed back in the 422 reply, to the same sender. | minor | 02-private-validation.patch |
| Requests that start together can each pass the daily check before any is charged, so the day's total can be overrun by about one call per concurrent request. | minor | 03-daily-budget.patch |
| Public home page and video, client address from the proxy, hourly reset of the wrong-code counter | fine | - |

The patches were not finished: they are a starting point, not tested fixes.
