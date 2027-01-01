---
name: android-cli
description: Use an already installed Android CLI to inspect Android SDK and build artifacts, find official documentation, or perform explicitly authorized device workflows.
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

## Inspect the installed tools

Check `android --version`, `android --help`, `android info`, and the selected
subcommand's `--help` with a command deadline. If the CLI is unavailable, report
that prerequisite. Use existing SDK tools such as ADB, AAPT2 and APK Analyzer
when they already meet the task's contract. The source skill's latest-version
bootstrap commands are omitted from this adaptation.

Use the installed command's help as the flag contract. Useful read-only entry
points in the reviewed release include `android analyze`, `android describe`,
`android docs`, `android sdk list` and `android studio`. Documentation searches
use generic API terms without private code, identifiers or project data.
Artifact analysis uses the selected local APK/AAB/JAR/AAR.

## Authorized device inspection and interaction

Confirm the intended serial using bounded `adb devices -l` and read-only boot
checks. Pass `--device=<serial>` to Android CLI commands and `-s <serial>` to ADB
commands, including when exactly one device is connected. Stop on unauthorized,
offline or missing state and report the exact blocker. The preflight checks the
built variant/application ID and installed instrumentation target.

Use `android layout` for the semantic UI tree and `android screen capture` for
visual evidence when the installed version supports them. Inspect fresh output
before acting. Filter password fields and unrelated content. Choose a control
from its visible semantics, enabled state and current bounds. Verify focused
state before entering text. A screenshot or XML file can contain private data,
so keep it in the authorized local output folder and review its contents before
submitting it to any external service.

Perform one authorized interaction, then inspect the resulting state. Refresh
coordinates after scrolling, rotation, keyboard or dialog changes. When the
expected result does not appear within the operation's deadline, report failure
or an unknown outcome with evidence. Stop equivalent retries when no new
evidence explains a recovery.

## Journey tests

Treat each journey as an ordered set of actions and observable assertions.
Establish success criteria and isolated test data before execution. Verify each
action and assertion separately. A failed assertion, crash, freeze or blocked
permission stops the journey. Record observed results, bounded commands, and
sanitized diagnostic artifact paths under `.output/android/`.

## Optional capabilities

Project creation, SDK management, `android install`, `android run`, emulator
lifecycle, profiler recording and skill management change state. Their presence
in CLI help is information about the tool. Obtain the task authorization that
covers the chosen operation and exact target before invoking it. Skill discovery
and installation remain on demand through the existing standards deployer.
