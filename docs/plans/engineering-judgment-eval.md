# Plan: engineering-judgment evaluation and guidance fixes

Goal: measure whether Claude Code and Codex make proportionate Kotlin/Android
engineering decisions under our deployed guidance, then fix only the guidance that
demonstrably causes weak decisions. Git commit rules, model routing and roles stay
out of scope.

## Steps

1. Fixture and scenarios in `evals/engineering-judgment/` (not deployed): JVM-only WMS
   app, nine tasks (A, B, C, D1, D2, E, F, G, H), hidden acceptance tests, reference
   solutions, runner/grader.
2. Validate: hidden `hard_` tests fail on the baseline fixture and pass on the
   references.
3. Baseline: each task once per CLI, headless, default models, current deployed
   guidance, in disposable copies outside the repository.
4. Judge each run: hidden tests, diff signals, manual reading against the rubric in
   the eval README. Serious failures (cancellation swallowed, false success, data
   loss, sensitive logging) are flagged regardless of other results.
5. Trace each confirmed weakness to an instruction; make the smallest correction.
   At most two fix iterations.
6. Deploy to both clients, re-run the affected scenarios plus A, record before/after
   in `evals/engineering-judgment/results.md`.
7. Unit tests (`python -m unittest discover tests`), atomic commits, push, verify SHA.

## Done when

- `run_eval.py validate` passes.
- Every scenario has baseline evidence per CLI, or is marked unverified with the reason.
- Every guidance change cites a failing run and its re-run result.

## Status

2026-10-30: evaluation built and run; three guidance corrections applied and deployed.
Codex re-run pending its usage reset (2026-11-04). Results: `evals/engineering-judgment/results.md`.
