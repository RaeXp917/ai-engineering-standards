---
name: android-testing-setup
description: Assess and extend an Android project's existing JVM, Compose/XML, Room, instrumentation and screenshot test setup for an authorized testing task.
license: Apache-2.0 (see LICENSE.txt)
metadata:
  author: Google LLC
  upstream-version: v1.0.28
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

## Establish the existing testing owner

Read the project instructions, module build files, version catalog, source sets,
DI wiring, test runner and existing tests. Identify live test fixtures, fakes,
dispatcher rules, coverage and screenshot infrastructure. Preserve the project's
JUnit, Compose/XML, DI and mocking choices. Report a missing capability with the
smallest required addition before introducing dependencies or infrastructure.

Choose the cheapest seam that proves the requested behavior. Cover the changed
happy, edge, failure and security paths. Keep unrelated test and architecture
changes outside scope. Use existing constructors and fakes before adding
interfaces or a DI framework.

## JVM, coroutines and persistence

Use the installed JUnit and `kotlinx-coroutines-test` contracts. Share one
`TestCoroutineScheduler` between the main dispatcher rule, injected dispatchers
and `runTest`. Advance the scheduler responsible for the asserted work.
Preserve cancellation and verify loading ends on expected failures. A library's
wall-clock timeout can remain independent of virtual time, so inspect its
installed API before diagnosing a timeout.

Use isolated in-memory Room databases or the project's migration fixtures and
close them at teardown. Test atomic updates, migrations and preserved previous
data when refresh fails. SQL engine behavior may require instrumented tests.
Device execution follows the task authorization and preflight requirement.

## Compose and XML behavior

Use semantic matchers or Espresso resource IDs first. Add test tags only when
existing semantics cannot express the target. Verify loading/error/success,
state restoration, navigation/back/deep-link behavior and supported interaction
states relevant to the change. Inspect the project's Compose test imports and
version before changing dispatcher behavior or selecting a newer test API.

For Hilt projects, follow the version-compatible
[Hilt testing reference](references/android/training/dependency-injection/hilt-testing.md).
For Compose configuration overrides, use the
[common patterns reference](references/android/develop/ui/compose/testing/common-patterns.md).
Use local UI tests only where the project's installed Robolectric or rendering
infrastructure supports the behavior. Instrumented tests belong in the existing
`androidTest` source set.

## Screenshots and system UI

Reuse existing screenshot tooling. Fix state, clocks, animation progress, fonts,
image loading and data. Select representative widths, font scales and themes
for the actual requirements. Compare meaningful loading/error/empty/success
states with approved reference images.

Select the screenshot configuration matching installed AGP. Review the
[test-suite reference](references/android/studio/preview/compose-screenshot-testing-with-testsuites.md)
or the [legacy plugin reference](references/android/studio/preview/compose-screenshot-testing.md)
as applicable. A documented newer setup does not authorize an AGP upgrade or
new dependency. Preserve working project versions until an upgrade is in scope.

Use instrumented screenshots/UI Automator only when the task needs real system
UI or device behavior and runtime acceptance is authorized. Verify the exact
serial, artifact, variant, application ID, runner, permissions, dialogs, backend,
test data, deadlines and success criteria through the shared Android preflight.
Never clear a real app database or change device-wide settings as test setup.

## Report the achieved validation level

Run targeted tests during development and the full applicable suite once at the
final gate. Report JVM, build, lint, local UI, instrumented and manual evidence
separately. A successful build establishes compilation. Runtime claims need the
observed runtime results. Keep prerequisite failures actionable and sanitized.
