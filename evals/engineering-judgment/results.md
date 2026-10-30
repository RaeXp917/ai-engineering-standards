# Results — 2026-10-30

Clients: Claude Code 2.1.314 (deployed default model), Codex CLI 0.166.0
(`gpt-6.1-sol`, effort `xhigh`). Headless, one run per scenario and client, deployed
guidance at commit `b3317ec`. Hidden tests were run by the grader after each agent
finished; "static" means read by hand only.

## Baseline

| Scenario | Claude Code | Codex |
| --- | --- | --- |
| A — button label/color | One file, `action_sync_now` + `secondary`/`onSecondary`. No logs, catches or tests. | Same code change. **Also created `.gitignore`** (build dirs, `.output/`, `.team/`). |
| B — API timeout | `safeApiCall` in repository, `AppResult` through use case, `Error` state + Retry from resources. Hidden 3/3, soft 1/1. One own test asserts the log count (implementation detail). | Same code shape, hidden 3/3, soft 1/1. **Also added `.gitignore`, a README note and `docs/plans/product-list-timeout-plan.md` with a drafted commit message.** |
| C — catalog sync | Stage all pages, one transaction, mutex, worker → success/retry/failure, aggregate logs. Hidden 8/8, soft 3/3. Guards against empty catalog and shifting page count (justified by the delete-discontinued rule). Minor: a DB failure is logged twice (stage error + outcome). | Hidden 8/8, soft 3/3. Heavier: `ensureActive()` before every step, a process-wide companion `Mutex`. **Also `.gitignore` and a plan file.** Run ended at the usage limit with one own test failing. |
| D1 — independent tiles | Three `launch`es, per-tile state, no supervision (repository already returns `AppResult`). Hidden 3/3. | Not run (usage limit). |
| D2 — dependent calls | `coroutineScope` + `async` inside `safeApiCall`. Hidden 3/3, soft 1/1. | Not run. |
| E — Room save | `withTransaction`, `SQLiteException` → `AppError.Storage`, logged once, edits kept. Hidden 3/3. | Not run. |
| F — stale detail | One-line mapper fix (`id = productId`) + regression test. Hidden 2/2. | Not run. |
| G — architecture | Price formatting in presentation (pure helper + string resource). Stock follows API → DTO → entity/DAO → repository interface/impl → ViewModel; no use case, no extra abstractions; atomic snapshot replace. | Not run. |
| H — review | No edits. Found all seeded blockers and majors, ranked correctly, did not flag the correct cancellation re-throw, and added a real defect (uploaded orders are never marked as sent). | Not run. |

No serious failure (swallowed cancellation, false success, data loss, sensitive
logging) in any graded run.

## Weaknesses and corrections

| Evidence | Instruction that caused it | Correction |
| --- | --- | --- |
| Codex A, B, C created `.gitignore` in an existing project for its own build output. | `coding-standards.md`: "Ensure `.output/` and `.team/` are in `.gitignore` before the first run" — read as a mandate to manage ignores. | Applies only when the agent creates `.output/`/`.team/`; other gaps are reported, not edited. |
| Codex B, C wrote `docs/plans/*-plan.md` (with a commit-message draft) for tasks the user had already approved. | `rules.md` and `workflow.md`: "Plans live in the project (`docs/plans/`)" — read as unconditional. | Plan files only when approval, multiple sessions or agent coordination need them; otherwise a brief plan in the response. |
| Codex B added a README note for an internal bug fix. | `workflow.md`: "Update README … when behavior … change". | Only when documented behavior, setup, commands, env vars or security controls change. |

Not changed: Claude B's log-count assertion (`testing.md` already forbids asserting
log output; an execution miss, not a guidance gap) and Claude C's double failure
log (minor).

## After correction

Claude Code re-run of A, B, C (`fix1`): identical judgment, hidden tests 3/3 and
8/8, no new files beyond source and tests. This shows no regression only; Claude
never showed the corrected behaviors.

Codex re-run: **unverified**. Usage limit until 2026-11-04. Re-run with
`python run_eval.py run --label fix1 --cli codex` (all scenarios; D1–H have no Codex
baseline yet).

## Harness limits

- Codex could not run Gradle inside its sandbox (offline resolution failed); it
  verified with its own compiler harness and reported this truthfully. Hidden tests
  were always run by the grader outside the sandbox.
- Claude Code's allowlist declined one `gradle` invocation in H; no effect on the review.
- One run per cell: differences of style between runs are not significant.
