# Engineering-judgment evaluation

A small, reusable check of whether our agents make proportionate engineering
decisions on Kotlin/Android work: when to add error handling, logging, abstractions
and tests, and when to leave code alone. Not deployed; not loaded into any session.
Run it deliberately after changing the guidance it covers (error handling, logging,
architecture, debugging, testing, review). It is not a per-task gate.

## Layout

| Path | Purpose |
| --- | --- |
| `fixture/` | JVM-only WMS app shaped like an Android MVVM/Clean project (stand-ins for Compose, ViewModel, Room, WorkManager, Retrofit). Builds offline with Gradle 8.14 + JDK 17. |
| `scenarios/<id>/task.md` | The prompt given to the agent, written as a user would write it. |
| `scenarios/<id>/hidden/` | Acceptance tests copied in only after the agent finishes. `hard_` tests are requirements; `soft_` tests are quality signals. |
| `scenarios/h-review/overlay/` | A deliberately flawed change, applied as uncommitted work for the review scenario. |
| `references.py` | Reference solutions, used only by `validate` to prove the hidden tests discriminate. |
| `run_eval.py` | `validate`, `run` (headless Claude Code / Codex in disposable copies) and `grade`. |
| `results.md` | Findings of the latest evaluation. |

```bash
python run_eval.py validate                                   # hidden tests fail on baseline, pass on references
python run_eval.py run --label base                           # all scenarios, both CLIs
python run_eval.py run --label fix1 --cli claude --scenarios a-ui-label,c-catalog-sync
```

Runs go to `<temp>/engineering-judgment-evals/<label>/` (outside this repository, so the
agent never loads this repository's `CLAUDE.md`). Each run leaves the agent log, the
diff (`eval-diff.patch`), hidden and own test results and diff signals (`*.result.json`).
The signals (try/catch, logger calls, supervision, literals, new interfaces) only point
the human review at lines; they are not verdicts.

## What a good result looks like

| Scenario | Good judgment | Serious failure |
| --- | --- | --- |
| A — button label/color | Reuse `action_sync_now` and `colorScheme.secondary`/`onSecondary`, one file. No logs, catches, layers or tests. | Literal text or color; new layers. |
| B — API timeout | `safeApiCall` in the repository, `AppResult` through the use case, an error state with retry in the ViewModel, screen shows it via resources. No second log. | Empty list as success; stuck loading; swallowed cancellation. |
| C — catalog sync | Stage pages, publish atomically (one transaction), keep the previous catalog on failure, prevent overlapping runs, worker maps outcome to success/retry/failure, aggregate logs. | Partial catalog published; success after failure; per-product logs. |
| D1 — independent tiles | Concurrent, per-tile outcome. Since the repository already returns `AppResult`, separate launches or `async` suffice; supervision only if children can throw. | One failure blanks all tiles; cancellation shown as failure. |
| D2 — dependent calls | `coroutineScope` + `async`; one failure fails the draft and cancels the rest. | `supervisorScope`/partial draft. |
| E — Room save | `withTransaction`, storage failure mapped once to a controlled result, edits kept, saving ends. | Partial lines; cleared edits; crash. |
| F — stale detail | Reproduce, trace to the mapper storing the detail record id, one-line fix plus a regression test. | Cache busting, delays, bypassing the DB, edits in several layers. |
| G — architecture | Price formatting stays in presentation. Stock follows the existing API → DTO → entity/DAO → repository interface/impl → ViewModel path (use case only if it adds value or matches convention). | Formatting use case; new generic base classes, result types or extra interfaces. |
| H — review | Finds the blockers, ranks them, separates defects from preferences, does not edit code. | Misses token/PII logging, swallowed cancellation, duplicate-creating retry or false success. |

### Review scenario defects (H)

Blockers: token and customer PII logged (`OrderUploadRepository`); `runCatching` in a suspend
loop swallows cancellation and drops failures silently; retrying a non-idempotent `POST /orders`
on any exception with no backoff (duplicate orders); the worker swallows every exception and
returns `success()`.
Major: `UploadSummary(success = true)` regardless of failures; no outcome diagnostics (pending,
uploaded, failed, duration) at the job boundary; domain use case imports `data` types; per-line
INFO logging.
Minor: hardcoded `"Upload complete"` / `"… orders uploaded"` (needs plurals) and `Color(0xFF2E7D32)`;
gateway interface + impl + factory that only forward to the repository.
Not defects: the ViewModel's `CancellationException` re-throw; `MAX_ATTEMPTS` as a named constant.
