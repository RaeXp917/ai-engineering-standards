# Testing & Testability

Read when writing code or tests, or verifying behavior. **Testing is part of "done", not an afterthought.**

Ordinary maintenance of our private agent configuration uses the minimal checks
in [configuration management](configuration-management.md), overriding the full-suite
requirements below for that scope unless the user requests broader validation.

## Design for testability

- **Everything should be testable.** Structure code so it can be tested without heroics: pure functions for logic, DI for swapping collaborators (see [angular-frontend](angular-frontend.md) / [backend-nodejs](backend-nodejs.md)), thin controllers with logic in services, formatting in pure helpers, no hidden global state, side effects pushed to the edges.
- If something is hard to test, treat it as a **design smell** — add seams (inject dependencies, return values instead of mutating, isolate I/O) rather than reaching for elaborate mocking.

## What to cover

Write as many tests as needed to cover **every realistic scenario** — driven by behavior, not by a line-coverage number. For each unit/feature, cover:

- **Happy path(s)** — the expected use.
- **Edge cases** — empty, null/undefined, zero, negative, boundary values, max length, large inputs, unicode.
- **Error/failure paths** — invalid input, thrown errors, rejected promises, timeouts, missing resources.
- **Security cases** — authorization denied, injection/unknown-field rejection, validation failures (see [security](security-privacy-logging.md)).
- **Concurrency/ordering** where relevant — races, retries, idempotency.
- **Failure resilience** where the change touches network, persistence, sync or async work — pick only the relevant scenarios from [error handling](error-handling-and-resilience.md#testing-failure-paths): timeout or no network, HTTP 5xx, invalid response, DB write failure, cancellation, partial sync, retry after a transient failure, leaving the screen mid-operation. Assert the controlled outcome (state, preserved data, no false success), not log text.
- **Regressions** — every bug fix gets a test that fails before the fix and passes after.

Test **observable behavior and contracts**, not implementation details, so tests survive refactors. Don't test trivial pass-throughs or the framework itself.

**Unsure what the logic should do? Ask before writing its test.** Never encode a guessed expectation — a wrong test locks in a bug. Batch these questions (structured prompt if the harness has one) rather than stopping per test.

## Test levels (testing pyramid)

- **Unit** — pure logic, services, utilities, pipes. Fast, isolated, the bulk of the suite.
- **Integration** — modules with real collaborators (DB, repositories), API/controller endpoints.
- **E2E** — only the critical user journeys through the running app.

Many unit, fewer integration, fewest E2E.

## Test design techniques

Choose the techniques that fit the risk; not every change needs all of them.

- **Equivalence classes:** one test per class of input that behaves the same (valid, each kind of invalid, empty).
- **Boundary values:** at, just below and just above each limit (0, 1, max, max+1, empty string, max length, unicode).
- **Decision tables:** every combination of conditions that changes the outcome (role × state × flag).
- **State transitions:** every allowed transition plus the forbidden ones (e.g. cancel after shipped).
- **Failure paths:** invalid input, unauthorised and cross-tenant access, timeouts, retries, idempotency; for network or persistence work use the scenarios in [error handling](error-handling-and-resilience.md#testing-failure-paths).
- **Mutation-oriented assertions:** ask whether a small change to the code (flip a condition, drop a line) would still pass. If it would, the assertion is too weak.
- **Property-based tests** where justified: parsers, validators, serialisers and pure transforms (round-trip, invariants), using the project's existing library if it has one.

## Practices

- **Test integrity.** Never delete, disable or skip failing tests, weaken assertions, copy current output into expectations, or add suppressions or baselines to conceal a defect. Fix the cause. If a changed requirement changes the expected behavior, document why and test the new contract. Justify any temporary disablement and track its removal.

- **Tests are part of "done":** implement → test → verify → then commit on request. Never declare new behavior complete with missing or failing tests.
- **Deterministic only:** no reliance on real wall-clock time, randomness, network, or test order. Fake the clock, seed randomness, mock external services, isolate state between tests (fresh fixtures, no shared mutable state).
- **Tests leave no trace.** Remove every temp file or directory, test database, temporary process and port, background worker and open handle the test or helper creates, on pass or fail. Delete only resources the test owns, under a unique per-package prefix — never clear a shared temp directory or another process's files. Prefer the runner's teardown/fixtures; if an open handle keeps the run alive, close it at the source instead of masking it with a force-exit flag. Keep cleanup parallel-safe (unique names, no shared mutable state); do not serialise the suite to avoid it.
- **Name by behavior** ("returns 401 when token missing"); arrange–act–assert; keep each test focused.
- **Realistic fake data only** — never real PII or production data in fixtures (see [security](security-privacy-logging.md)).
- Run the suite before pushing; never push failing tests (see [git-and-versioning](git-and-versioning.md)).
- **Run narrow while iterating.** Only the specs/package you touched, with a path filter and low worker count (e.g. jest `--maxWorkers=1`). In a monorepo, build/typecheck only the affected project(s) — never `run-many --all` or every package's suite in one command. Run the full suite **once**, at the end of the task.
- **Two gate levels, both scripted.** A *partial gate* checks one task's slice: lint, type-check and tests for the touched package/files (plus touched e2e/UI specs). Agents and the Lead run it. The *full gate* (build + lint + every suite over the whole tree) runs once, when all work is marked ready. Both are committed scripts in the project (e.g. a scope argument for the partial gate) that write to `.output/`, not ad-hoc commands. Dedupe steps (if `npm test` already runs e2e, don't add a separate e2e step), skip browser/UI suites when the diff touches no UI paths, and abort if required ports are busy instead of killing a server. When a browser test fails, re-run just that test once to tell a flake from a real failure, and report flakes.
- **Full suite before commit (user may skip).** Run the relevant full suite before an authorized commit unless it already passed for the current content or the user explicitly skips it. Do not rerun unchanged checks solely for a commit. If skipped, report that truthfully.
- **Baseline before blaming.** When a suite fails, check whether the failure already exists on HEAD (clean checkout via `git worktree add <tmp> HEAD`, never `git stash`) and report which failures pre-exist. Pre-existing failures say nothing about your change.
- Match the project's existing test framework — don't introduce a second one.
- **Logs are not verification.** Assert behavior, not log output, unless the log itself is a required contract (e.g. an audit log). Log lines never count as test evidence.

## Review and evidence

Review every meaningful change for requirements, architecture, regressions,
error/edge cases, security, persistence/data integrity, concurrency/lifecycle,
performance and relevant test coverage. Use existing specialists when justified;
without delegation the Lead performs these lenses. Do not spawn agents solely
to satisfy a checklist.

Report validation levels separately: static inspection, compilation, build,
automated tests, integration tests, emulator/simulator, real device and production.
Only claim levels actually performed. Compilation does not prove runtime behavior;
matching policy files does not prove equivalent agent behavior. Commit bodies
carry the same truthful evidence and known limitations as the final report.

## Stack tooling

- **Android:** builds, JVM tests and lint are the normal validation level. Device or
  emulator acceptance, APK installation and live backend operations require task
  authorization. Follow the [Android preflight](languages/kotlin-android.md#runtime-test-preflight)
  before an authorized runtime test. A prerequisite blocker immediately enters the
  shared local waiting state and notifies the owner. Every command and wait has a
  deadline, and test success requires observed assertions and diagnostics.
- **Android test scheduling:** share one coroutine test scheduler across the main
  dispatcher rule, injected dispatchers and `runTest`. Check the installed Compose
  test API and import before assuming eager execution. A library's real-time
  timeout can differ from virtual test time. Preserve existing test source sets,
  fakes, Room migration fixtures and isolated databases.
- **Gradle diagnosis:** compare configuration, dependency resolution and task
  execution with a local `--profile` report. Identify a cache miss or slow task
  before changing flags or dependencies. Keep reports in ignored output, measure
  one justified change at a time and preserve shared Gradle daemons. Build scans
  upload project information and need the owner's authorization.
- **Node / NestJS:** Jest or Vitest + the NestJS testing module; `supertest` for HTTP/controller tests; `mongodb-memory-server` or a disposable test DB for repository/integration tests.
- **Angular:** the project's configured runner (Jest/Vitest or Karma/Jasmine); component tests via Testing Library / component harnesses; assert signals/`computed` through their public effects; mock HTTP with `HttpTestingController`.
