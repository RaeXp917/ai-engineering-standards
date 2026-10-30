# Debugging

Read when a test fails, a bug is reported, or behavior surprises you. **Find the root cause before changing code.** Guess-and-retry burns tokens and hides the real problem.

For a hard bug (a regression, an intermittent or state-dependent failure, a slowdown) or one that resisted a first fix, use the `diagnosing-bugs` skill when installed. It extends this loop; this guideline still applies.

## The loop

1. **Reproduce.** Get a failing test or a deterministic repro first. If you can't reproduce it, say so and gather evidence (logs, inputs, environment) instead of guessing.
2. **Baseline.** Check whether the failure already exists on HEAD (a clean `git worktree`, never `git stash`). A failure that predates the change says nothing about it.
3. **Hypothesis.** State one specific cause: "X is null because Y runs before Z".
4. **Evidence.** Confirm or kill the hypothesis by reading code, adding a targeted assertion or log, or narrowing the input. One variable at a time.
5. **Root cause.** Trace back to where the wrong value or state *originates*, not where it surfaces.
6. **Fix surgically** at the origin, with a regression test that fails before the fix and passes after.

## Rules

- Never change code "to see if it helps". Each edit tests a stated hypothesis.
- Two failed hypotheses in a row: stop, list what you know and what you ruled out, and widen the search (or escalate) instead of a third guess.
- Never weaken an assertion, add a retry, or catch-and-ignore to make a test pass.
- A crash fix handles the failure at its owning layer per [error handling](error-handling-and-resilience.md): never a broad catch that hides the defect, never a swallowed `CancellationException`. Don't call a crash fixed without a reproduction that fails before and passes after.
- Flaky? Re-run the single test once to confirm the flake, then find the nondeterminism (time, order, shared state, network, waiting on timers instead of conditions).
- Remove temporary logs and assertions before reporting.
- For a hard bug, focused logs at the boundaries that distinguish hypotheses are fair evidence. Keep one afterwards only when it has lasting value (e.g. detects recurrence), rewritten to the project's logger, tag and level per [diagnostic logging](security-privacy-logging.md#diagnostic-logging). A log never replaces the regression test.

## Recurring defect knowledge

During a fix, trace the relevant data and state flow, consult confirmed patterns
for that project's stack/subsystem, consider neighboring edge cases, and verify
affected behavior and regressions. Never hide a symptom while leaving its cause.
A UI fix still follows the language guide (Android/Kotlin: no hardcoded text or
colors in the lines you touch); report legacy violations instead of rewriting them.

When recurrence or a meaningful prevention lesson is established, record a short
project-owned entry in the existing bug notes (or `docs/bug-patterns.md`):

```text
Symptom: observable failure and triggering conditions
Root Cause: evidenced origin in data, state or responsibility flow
Prevention: concrete rule or guard against recurrence
Where to Verify: affected code, regression tests and relevant runtime checks
Evidence: reproduction or test reference; remaining limitations
Classification: confirmed-recurring | preventative | suspected
```

A confirmed recurring pattern needs evidence of recurrence. Label a single-case
lesson as preventative and an unverified cause as suspected. Promote neither to
confirmed knowledge by assumption. Keep entries concise, deduplicate existing
lessons and load only relevant ones. Domain-specific examples are not universal
rules and must not be copied into unrelated projects.
