# Third-party skills registry

Every externally sourced skill vendored into `core/skills/` is recorded here: who made
it, where it came from, the exact upstream commit, why we keep it and what we changed.
The policy behind this file is in
[configuration management](../core/guidelines/configuration-management.md#imported-components).

`deploy.py` installs every `core/skills/<name>/` folder for each client:

| Client | Installed path |
| --- | --- |
| Claude Code | `~/.claude/skills/<name>/` |
| Codex | `~/.agents/skills/<name>/` |
| opencode | `~/.config/opencode/skills/<name>/` |

Skills that `/setup` fetches fresh from their sources (Claude Code only) are not
vendored. Their source repository and path are recorded in
[`install_skills.py`](../adapters/claude-code/skills/setup/install_skills.py).

## Matt Pocock skills

Three engineering skills selected from https://github.com/mattpocock/skills. The rest
of the collection, its plugin manifests (`.claude-plugin/`) and its
`setup-matt-pocock-skills` bootstrap skill are deliberately not installed.

Shared facts for all three:

- **Author:** Matt Pocock
- **Repository:** https://github.com/mattpocock/skills
- **Imported revision:** `49dd158d1076134a641b33efb035946536778336` (2026-10-09). The
  newest upstream commit that met our 14-day release cooldown on the import date.
- **License:** MIT, Copyright (c) 2026 Matt Pocock. A copy is kept as
  `UPSTREAM-LICENSE` in each skill folder.
- **Imported:** 2026-10-30
- **Last reviewed upstream:** `a496f5513d4a4cf889bc48e189e579f4b0bdf6aa` (2026-10-29).
  Its only change to these paths since the pin is one wording line in
  `code-review/SKILL.md` and one in `codebase-design/DESIGN-IT-TWICE.md` ("start
  every sub-agent with a fresh context window").
- **Installed in:** Claude Code and Codex (opencode gets the same folders on deploy).
- **Adaptation pattern:** upstream text is kept unless it conflicted with our rules.
  Every skill ends with a `## Local adaptation` section marked as not upstream text.
  Codex display metadata (`agents/openai.yaml`) is kept from upstream.

### diagnosing-bugs

- **Upstream source:** [`skills/engineering/diagnosing-bugs`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/diagnosing-bugs)
  (last changed upstream in `f3fc5632f401156837ee3872f14fe33ccf1024ea`)
- **Files:** `SKILL.md`, `scripts/hitl-loop.template.sh`, `agents/openai.yaml`
- **Local path:** [`core/skills/diagnosing-bugs/`](../core/skills/diagnosing-bugs/)
- **Why adopted:** a gated diagnosis loop for hard bugs: build a red-capable
  feedback loop, reproduce and minimise, rank falsifiable hypotheses, instrument one
  variable at a time, then fix with a regression test at a correct seam.
- **Problem solved:** stops guess-and-retry fixes on bugs that resist a first attempt.
  It deepens the shorter loop in [debugging](../core/guidelines/debugging.md).
- **Kotlin/Android benefit:** forces a deterministic loop at the cheapest correct seam
  (a JVM test with `runTest` and a test dispatcher for ViewModel/UseCase state bugs,
  MockWebServer for Retrofit/API failures, in-memory Room for DAO bugs, a Compose UI
  test only when the bug needs the UI). The perf branch fits startup, recomposition and
  query-plan regressions: measure first, fix second.
- **Adapted:** yes.
  - `description` narrowed to hard bugs and regressions, so routine single-cause fixes
    stay with the debugging guideline instead of triggering the full loop.
  - Added `## Local adaptation`: the guideline and project rules take precedence;
    report when no deterministic reproduction exists; baseline in a clean worktree,
    never `git stash`; never touch real user/app data; committing still needs Git
    authorization.
  - Local adaptation: a `[DEBUG-...]` log with lasting value may stay only after it
    is rewritten to the project's logger, tag and level (shared diagnostic logging
    standard), never in place of the regression test.
  - Local adaptation: crash and failure fixes follow the shared error-handling and
    resilience guideline (owning layer, no hiding broad catch, cancellation
    preserved, no false success, regression test reproduces the failure).
- **Compatibility:** the HITL template is a bash script. On Windows it needs Git Bash.
- **Status:** Installed / Partially verified. Claude Code lists the skill (headless
  discovery check, 2026-10-30). Codex has the identical folder in `~/.agents/skills`;
  its runtime listing was not confirmed because the Codex account hit its usage limit.

### codebase-design

- **Upstream source:** [`skills/engineering/codebase-design`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/codebase-design)
  (last changed upstream in `d80fa0f4ebe0c5714af0adf8670336065233ecc6`)
- **Files:** `SKILL.md`, `DEEPENING.md`, `DESIGN-IT-TWICE.md`, `agents/openai.yaml`
- **Local path:** [`core/skills/codebase-design/`](../core/skills/codebase-design/)
- **Why adopted:** a precise vocabulary (module, interface, depth, seam, adapter,
  leverage, locality) and tests such as the deletion test and "one adapter is a
  hypothetical seam" for judging interfaces and testability.
- **Problem solved:** argues against shallow pass-through layers and speculative
  abstractions with criteria a reviewer can check. It complements the ownership
  rules in [coding standards](../core/guidelines/coding-standards.md).
- **Kotlin/Android benefit:** helps judge whether a UseCase or Repository earns its
  keep or is a Middle Man, where Retrofit/Room adapters belong behind a seam, and how
  to test ViewModels through their interface with fakes. It works inside MVVM/Clean
  (`Presentation → Domain ← Data`) instead of replacing it.
- **Adapted:** yes. `SKILL.md` gained only a `## Local adaptation` section: design
  guidance, never permission to refactor; preserve the project architecture
  (MVVM/Clean, Repository, UseCase, Retrofit, Room, Jetpack Compose);
  `DESIGN-IT-TWICE.md` sub-agents only on the user's request; deleting old tests
  (`DEEPENING.md`) needs explicit confirmation; the owning module logs an operation
  once, and domain code logs through an injected port (shared diagnostic logging
  standard); error modes are part of the interface, framework exceptions are mapped at
  the adapter seam and cancellation keeps propagating (shared error-handling and
  resilience guideline). Upstream files are otherwise unchanged.
- **Compatibility:** examples are TypeScript. The principles are language-neutral.
- **Status:** Installed / Partially verified. Claude Code lists the skill (headless
  discovery check, 2026-10-30). Codex has the identical folder in `~/.agents/skills`;
  its runtime listing was not confirmed because the Codex account hit its usage limit.

### two-axis-code-review (upstream `code-review`)

- **Upstream source:** [`skills/engineering/code-review`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/code-review)
  (last changed upstream in `3da8c01116264675eeefbd6e9d59c734de9095cc`)
- **Files:** `SKILL.md`, `agents/openai.yaml`
- **Local path:** [`core/skills/two-axis-code-review/`](../core/skills/two-axis-code-review/)
- **Why adopted:** reports a diff on two separate axes, Standards (documented repo
  rules plus a Fowler smell baseline) and Spec (missing requirements, scope creep,
  wrong implementations), so one axis cannot mask the other.
- **Problem solved:** adds an explicit spec-compliance and code-smell lens to the
  existing `review` task type and `reviewer` role, without new agents.
- **Kotlin/Android benefit:** catches Repository/UseCase Middle Men, Feature Envy in
  ViewModels, Primitive Obsession around IDs and states, and Shotgun Surgery across
  layers, while checking the change against the ticket. Project rules override the
  baseline, so established Android conventions are not flagged.
- **Adapted:** yes.
  - Renamed from `code-review` to `two-axis-code-review` (folder, `name`, Codex
    `display_name`). Claude Code ships a built-in `/code-review` skill that our
    `review` task type already uses; the upstream name would collide with it.
  - Removed the issue-tracker requirement and the pointer to
    `/setup-matt-pocock-skills`, which we do not install. A tracker is used when one
    exists.
  - Upstream always runs both axes as parallel sub-agents. Locally they are separate
    passes by default (the Lead or one `reviewer`), with two parallel `reviewer`
    specialists only on request or for a diff too large for one context. Wording in
    steps 1, 2 and 4 and the `description` changed to match.
  - Added `## Local adaptation`: read-only, findings with proposed fixes, project
    rules win.
  - The Standards pass always checks new or modified UI code for hardcoded
    user-facing text and UI color literals (shared Kotlin/Android guideline).
  - The Standards pass also checks diagnostic logging: observable workflows and
    safe, useful, non-noisy logs (shared diagnostic logging standard).
  - The Standards pass also checks failure handling: swallowed or unhandled
    exceptions, broken cancellation, incorrect supervision, missing error states,
    unsafe retries, data-integrity risks and misleading success states (shared
    error-handling and resilience guideline).
- **Compatibility:** none beyond the adaptations.
- **Status:** Installed / Partially verified. Claude Code lists the skill (headless
  discovery check, 2026-10-30). Codex has the identical folder in `~/.agents/skills`;
  its runtime listing was not confirmed because the Codex account hit its usage limit.

## ionic-capacitor

- **Author:** gabriel-tutor
- **Repository:** https://github.com/gabriel-tutor/ionic-capacitor-skills
- **Upstream source:** [`ionic-capacitor/`](https://github.com/gabriel-tutor/ionic-capacitor-skills/tree/7098588f1ffe9ec3d7611e2b197877756dc59b24/ionic-capacitor)
- **Imported revision:** `7098588f1ffe9ec3d7611e2b197877756dc59b24` (2026-03-12).
  Recorded on 2026-10-30 by matching every vendored file's Git blob hash to this
  commit. The original import did not record it.
- **License:** MIT, Copyright (c) 2026 gabriel-tutor (`UPSTREAM-LICENSE`)
- **Imported:** first present in this repository at `d47e643` (2026-10-08)
- **Why adopted:** Ionic + Capacitor patterns (lifecycle hooks, dark mode classes,
  native plugins) that models often get wrong. Dormant outside Ionic projects.
- **Installed in:** Claude Code and Codex (and opencode)
- **Local path:** [`core/skills/ionic-capacitor/`](../core/skills/ionic-capacitor/)
- **Adapted:** no. Content is identical to upstream; `UPSTREAM-LICENSE` was added.
- **Last reviewed upstream:** `7098588` (still upstream HEAD on 2026-10-30)
- **Status:** Installed / Verified (provenance matched by blob hash)

## Checking for upstream updates

Use a scratch clone, never this repository:

```sh
git clone https://github.com/mattpocock/skills mp-skills
git -C mp-skills log --oneline 49dd158d1076134a641b33efb035946536778336..origin/main -- \
  skills/engineering/diagnosing-bugs skills/engineering/codebase-design skills/engineering/code-review
git -C mp-skills diff 49dd158d1076134a641b33efb035946536778336 origin/main -- skills/engineering/code-review
```

Apply an update by hand, re-apply each `Adapted` change above, then update this file:
the new imported revision, the previous one, and a short summary of what changed.
Never overwrite a local adaptation with upstream text, and never pull updates
automatically.
