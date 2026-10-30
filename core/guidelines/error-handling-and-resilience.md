# Error Handling & Resilience

Read when writing or reviewing code that calls the network, touches persistence, runs background or sync work, launches coroutines or other async work, or exposes loading/error state. **Expected operational failures produce controlled outcomes, not unnecessary crashes. Programming defects are never hidden.**

This is the single detailed standard. The always-on rule in the global instructions summarizes it; language guides add platform specifics ([Kotlin/Android](languages/kotlin-android.md)). Logging follows [diagnostic logging](security-privacy-logging.md#diagnostic-logging); tests follow [testing](testing.md). The project's own result/error types, architecture and policies always win.

No code can promise that every crash is eliminated. The goal is that a failure does not crash the whole app, corrupt data, leave the UI stuck or cancel unrelated work when it does not have to.

## Think about failure while designing

For every meaningful implementation, answer before writing the code:

- What can reasonably fail, and at which stage?
- Which layer owns the failure? Can it recover, or must it propagate?
- Can the user or the system retry safely?
- What state and data must be preserved?
- Could this failure affect unrelated operations?
- What does a developer need to see in the logs?

Handle failures at deliberate architectural boundaries (repository, use case, ViewModel, job, request handler), not randomly throughout the code.

## Two kinds of failure

| Recoverable operational failures | Unexpected defects |
| --- | --- |
| Network timeouts, temporary connectivity loss, HTTP failures, unavailable services, expected validation failures, recoverable storage failures, temporary sync failures | Broken invariants or internal assumptions, incorrect state transitions, programming errors, unexpected nullability, violated mapping contracts |
| Handle them: map to a controlled outcome (error state, retry, keep previous data) | Never turn them into a success or empty data. Let them reach an appropriate failure boundary with the diagnostic evidence intact |

## Catching exceptions

- **Catch specific exceptions** for the failures you can handle. A broad catch is justified only at a well-defined boundary (job runner, request handler, top of a use case), and there it must preserve cancellation, classify the failure and report it.
- **Never:**
  - empty catch blocks or silently swallowed exceptions;
  - an empty list, `null` or default value in place of an unexpected failure;
  - logging a failure and then reporting success;
  - raw technical exception text shown to end users;
  - catching `Throwable` (or the platform's equivalent) as a global crash-prevention strategy, or swallowing fatal errors such as `OutOfMemoryError`;
  - wrapping without the original cause; always chain it.
- **Don't wrap every function or component in `try/catch`.** One handling point per failure, at the layer that owns it.

## Async work, cancellation and failure isolation

- **Cancellation is not a failure.** Never convert it into an error result or a retry. Generic catches (`catch (e: Exception)`, `runCatching`, promise `catch`) must re-throw or explicitly exclude cancellation (`CancellationException` in Kotlin, `AbortError` for an aborted `fetch`).
- **Structured concurrency:** use lifecycle-aware, project-approved scopes (`viewModelScope`, `lifecycleScope`, a DI-provided application scope, request scope). No uncontrolled `GlobalScope` or fire-and-forget promises.
- **Handle expected failures inside the launched operation** or propagate them to an established error boundary. A last-resort handler (`CoroutineExceptionHandler`, `unhandledrejection`, a global error handler) reports; it is not a recovery mechanism and does not replace normal handling.
- **Isolate genuinely independent work** so one failure does not cancel unrelated work: `supervisorScope` / `SupervisorJob`, `Promise.allSettled`, or independently handled children. Every supervised child still needs an explicit handling or reporting strategy.
- **Don't supervise operations that must succeed or fail together.** Don't add supervision by default.

## Network and API calls

Consider, as relevant: connectivity failures, timeouts, 401/403, other 4xx validation failures, 429 rate limiting, 5xx, malformed or incomplete responses, unexpected DTO values, serialization failures, backend failures returned with HTTP 200, and repeated or concurrent requests.

- Reuse the project's API result/error abstraction. Map framework errors (e.g. `IOException`, `HttpException`) to domain or presentation outcomes in the data layer; never leak framework types across a Clean Architecture boundary.
- **Retry only retry-safe operations,** with a bounded attempt count and delay/backoff, for genuinely transient errors (timeouts, connectivity, 429 respecting `Retry-After`, some 5xx).
- **Never retry** validation errors or authentication failures indefinitely. **Never blindly retry non-idempotent writes** (documents, orders, payments, uploads) without an idempotency key or a server-confirmed state check.
- Treat a malformed or contract-violating response as a failure, not as empty data. Never invent a backend error contract; read the actual API schema or ask.

## Persistence

Consider failed inserts/updates, constraint violations, transaction and migration failures, unexpected missing records, corrupt or incompatible data, concurrency conflicts, partial sync and insufficient storage.

- Use a transaction where a group of writes must be atomic.
- Never convert a database exception into a success state.
- **Never delete or overwrite valid local data because a remote refresh failed.**
- Schema incompatibility or corruption is a serious failure that needs an explicit, agreed recovery policy. It is never a reason to silently clear the database (destructive fallback migrations included) without the user's approval.

## Sync and background jobs

For multi-stage work (e.g. product catalog sync):

1. Name the stages and define what "complete" means.
2. Handle recoverable failures at the stage that owns them.
3. Preserve already valid local data; publish new data atomically (staging plus swap, or one transaction) when a partial result would be harmful.
4. Never claim success or partial success when a required stage failed. Catching an exception does not mean the sync completed.
5. Prevent duplicate concurrent runs where they would conflict (unique work, mutex, lock).
6. Make retries idempotent and bounded.
7. Log stage, counts, failure and outcome per [diagnostic logging](security-privacy-logging.md#diagnostic-logging).
8. Expose an accurate result to the caller and the UI.

If batch 3 of 5 fails, decide explicitly: resume, retry safely, keep the previous valid catalog, or fail without publishing incomplete data. Use the project's existing job mechanism (WorkManager, service, queue); don't add a new framework.

## Streams and UI state

- **Flows/streams:** know where an exception originates. Flow `catch` handles upstream failures only, not exceptions thrown in the collector. Preserve cancellation. Don't let a stream the UI depends on terminate silently; map the failure to state, or restart it deliberately. Use `retry`/`retryWhen` only where retrying is valid and bounded.
- **ViewModels and screens:** expose controlled loading, success, empty and error states where appropriate, and keep them consistent.
  - A failure always ends loading; no permanent spinner.
  - Offer a retry action where useful.
  - Preserve user input and unsaved work across a failure.
  - Avoid duplicate submissions and repeated error dialogs for one failure.
  - User-facing messages are safe and actionable, with no technical details. They come from string resources ([no hardcoded UI text](languages/kotlin-android.md#no-hardcoded-ui-text-or-colors) on Android). Map errors to a message resource in the presentation layer; never pull Android `Context` into domain code to resolve text.

## Logging failures

Follow [diagnostic logging](security-privacy-logging.md#diagnostic-logging). For an important failure, log once, in the layer that owns it: operation or subsystem, failure stage, exception category, safe context, whether retry is possible, the recovery action taken, and the final outcome. Keep the stack trace at that diagnostic boundary. No credentials, tokens, personal data or full confidential payloads. Don't log the same exception again in every layer. A log is never a substitute for handling the failure.

## No defensive-code pollution

Reliability must not degrade code quality. Avoid:

- `try/catch` around every line, or catch-all returning `null`/empty;
- endless retry loops, or arbitrary delays that hide race conditions;
- errors suppressed without reporting;
- unnecessary custom exception hierarchies or fallback values;
- duplicate handling at every layer;
- global crash handlers that keep a broken app looking healthy;
- broad refactors of unrelated code under the banner of resilience.

Use the simplest correct mechanism for the actual failure, inside the project's established architecture and business rules. No error handling for scenarios that cannot occur ([workflow](workflow.md)).

## Testing failure paths

Proportional, per [testing](testing.md). Pick only the scenarios relevant to the changed behavior, for example: network unavailable, timeout, HTTP 500, invalid response, database write failure, coroutine cancellation, an independent job failing, partially completed sync, retry after a transient failure, the user leaving the screen mid-operation. Use the project's existing test tools (fake dispatchers, MockWebServer, in-memory DB); don't add frameworks or expensive suites to satisfy this guideline. Never claim a crash is fixed without evidence that reproduces it before and not after.

## Role responsibilities

- **Lead and Executor:** identify the important failure paths while planning and implementing, decide the owning layer and outcome for each, and include the relevant failure-path tests.
- **Reviewer:** check for unhandled recoverable exceptions, swallowed exceptions, broken cancellation, incorrect supervision, missing error states or stuck loading, unsafe retries, data-integrity risks, inadequate failure logging, and misleading success states.
- **Tester:** consider the relevant failure scenarios above and report important failure paths that are untested.
