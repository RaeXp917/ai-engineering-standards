---
name: anr-audit-and-fix
description: Audits Android codebases for ANR risks and diagnoses ANR stack dumps.
  Use this skill when scanning Android code for ANR risks or triaging ANR stack dumps.
  Don't use for non-ANR crashes, dropped frames, general CPU profiling, or Perfetto
  system traces.
license: Complete terms in LICENSE.txt
metadata:
  author: Google LLC
  last-updated: '2026-11-10'
  keywords:
  - Android
  - ANR
  - Application Not Responding
  - responsiveness
  - main thread
  - ANR stack dump
  - Sync Barrier Leak
---

## Local execution rules

Local adaptation by ai-engineering-standards of Google LLC's Android skills
v1.0.28 at `8e780adf75c24cefcd8d0f239c4b9cd0a4227724`, licensed under
Apache-2.0. See `LICENSE.txt` and the configuration repository's
`docs/THIRD-PARTY-SKILLS.md` for provenance and the source review.

Read the active Kotlin/Android, testing, performance and security guidelines.
Those guidelines own architecture, dependency policy, coroutine cancellation,
Room migrations, UI resources and Debug HTTP BODY logging with credential
redaction and Release logging disabled. Apply this skill only to the task's
specialized workflow.

Builds, JVM tests and lint are the normal validation level. Device/emulator
acceptance, APK installation, recordings, device interaction and live backend
operations need authorization for this task. Run the shared
`android_preflight.py` before an authorized runtime test. Select an explicit
serial for every device command and bound every command and polling loop.
Report device authorization and blocking permission dialogs immediately through
the shared local supervisor. The owner resolves permissions and device settings.
Use observable post-action evidence and preserve existing app and user data.

Review every required tool before use. Reuse installed versions and follow the
14-day cooldown and exact pinning policy for an authorized install. SDK/CLI
updates, marketplace installation, external uploads and downloads require their
own applicable authorization. Store generated artifacts in the project's ignored
`.output/` directory. Queue heavy commands through the existing queue once.

Select the execution path matching the user's request:

## 1. Path A: Static codebase ANR risk audit

When auditing source files or scanning for thread-blocking operations:

- Follow [references/risk_analysis_guide.md](references/risk_analysis_guide.md) step by step: list candidates, **prove the executing thread** (trace callers when the thread depends on them), **prove the call blocks**, then attribute and grade. Report only candidates that pass these checks; list the dismissed ones separately with a one-line reason.
- Evaluate off-main-thread mutations of attached Views not merely as crash risks (`CalledFromWrongThreadException`), but as **Sync Barrier Leak ANR** risks with their own proof (off-main execution plus an attached View).

## 2. Path B: Trace-driven diagnosis and remediation

When analyzing ANR traces or stack dumps:

- Diagnose systematically using [references/trace_analysis_guide.md](references/trace_analysis_guide.md) and format the report with [references/anr_trace_report_template.md](references/anr_trace_report_template.md).
- Base findings strictly on log evidence. Propose application fixes **only** for `APP_DEFECT` or `APP_RESOURCE_OVERLOAD` (never for `EXTERNAL_BOTTLENECK`).
