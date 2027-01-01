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

## Android skills from Google

Source [android/skills v1.0.28](https://github.com/android/skills/tree/8e780adf75c24cefcd8d0f239c4b9cd0a4227724),
Google LLC, Apache-2.0. The release was published December 17, 2026 and cleared
the 14-day cooldown on January 1, 2027. Each selected skill carries the upstream
`LICENSE.txt` and its required references. They are discovered on demand by the
three clients through the normal skills directories.

| Source directory | Local selection and adaptation |
| --- | --- |
| `devtools/android-cli` | `android-cli` uses existing approved tooling and explicit device selection. Removed bootstrap and automatic updates. |
| `security/android-permissions-security` | Added local approval and evidence rules alongside Android's permission guidance. |
| `performance/anr-audit-and-fix` | Kept specialized ANR diagnosis, with local JVM/build and authorized runtime evidence requirements. |
| `profilers/android-profiler` | Retained profiling and Perfetto references. Uses installed tools, explicit serials and bounded recordings. Excluded the audited downloading wrapper, whose cached binary path skipped hash revalidation. |
| `jetpack-compose/jetpack-compose-performance` | Retained Compose performance workflow and references with the local Android and testing standards. |
| `performance/r8-analyzer` | Uses current project tooling. Audited the three Python scripts, moved generated defaults below `.output`, and kept the generated protobuf bindings. Conversion requires an already approved protobuf runtime of at least 6.33.4. |
| `testing/testing-setup` | Installed as `android-testing-setup`. Routes through the project's architecture, existing JVM and instrumentation dependencies, bounded preflight and acceptance-testing policy. |

The references below were reviewed for individual ideas. No scripts or frameworks
were installed from them. Check for changes against these pins and reapply local
adaptations when evaluating a future update.

| Reference and exact commit | License | Relevant mechanism |
| --- | --- | --- |
| [robbin/android-adb-control](https://github.com/robbin/android-adb-control/tree/82b41743fa62dcc664aa643ffcaa10b69aacc303) | MIT | Explicit serial and unauthorized/offline state handling. |
| [rcosteira79/android-skills](https://github.com/rcosteira79/android-skills/tree/fa39ae26f224fac45b32280f66ac839ae57b4c64) | MIT | Android test scheduler/version pitfalls and Gradle performance diagnosis. |
| [freespirits/android-control-skill](https://github.com/freespirits/android-control-skill/tree/aa4ae32a5ff56b2d9ca5ccb2e44308725f6b0707) | MIT | Bounded ADB calls and structured device diagnostics. |
| [AOSP adb](https://android.googlesource.com/platform/packages/modules/adb/+/1cf2f017d312f73b3dc53bda85ef2610e35a80e9/) | Apache-2.0 | Reviewed server auto-recovery in the native client and shell-v2 framing. Implemented only fixed read-only diagnostic queries to the existing loopback ADB server. |

## Execution safety references

These designs informed the local Python implementation and existing OpenCode V2
adapter. No third-party execution code, installers, services, permission changes,
remote integrations or orchestration packages were copied or installed.

| Source and exact reviewed commit | License | Local adaptation |
| --- | --- | --- |
| [hellolib/agent-notify](https://github.com/hellolib/agent-notify/tree/573a7afceff22c75c4a78d807ed7073cbe8e5ee9) | MIT | Distinguish genuine permission and input prompts from idle notices. Use a fixed, local Windows WinRT payload. |
| [CHOCH2R/claude-agent-notify](https://github.com/CHOCH2R/claude-agent-notify/tree/a6b5bcc94a91eff57664a30ef99f25f8535ea586) | MIT | Independently supervise observed active sessions and remind on unresolved requests. Use one host-wide lock and bounded state. |
| [MoHelmyNY/opencode-agent-harness](https://github.com/MoHelmyNY/opencode-agent-harness/tree/7b35fc6204b9fe5047e0c5f08bed2c5a411f9062) | MIT | Reproduced inherited PowerShell output-pipe behavior. Added guarded launch handling, bounded drain, and evidence-based stall alerts without session aborts or provider-specific metrics. |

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

## code-review-graph (`graph-*` skills + MCP server)

Seven skills from the `skills/` folder of code-review-graph, plus its MCP server. The
package's own `install` command, its hooks (`hooks/`), its VS Code extension and its
per-repository `.mcp.json` / `opencode.json` / `CLAUDE.md` / `AGENTS.md` injection
are deliberately not used.

- **Author:** Tirth Kanani
- **Repository:** https://github.com/tirth8205/code-review-graph
- **Imported revision:** tag `v2.3.9`, commit `343ab7cea29d47a3e805381e09f8243a43d43d88`
  (released to PyPI 2026-09-18, past our 14-day cooldown). `skills/` last changed
  upstream in `1e64982845949ba55f09204485b1cdcfc6e4e2db` (2026-09-14).
- **License:** MIT, Copyright (c) 2026 Tirth Kanani. A copy is kept as
  `UPSTREAM-LICENSE` in each skill folder.
- **Imported:** 2026-11-02
- **Last reviewed upstream:** `d72e8fbf7ef571b668c26a4222a284bf7792e7a1` (main,
  2026-10-15). No changes to `skills/` since the pin.
- **Why adopted:** a local tree-sitter knowledge graph of the repository (callers,
  callees, flows, communities, risk-scored diffs, blast radius) that narrows which
  files an agent reads before a review, debug or refactor. Saves tokens on large
  codebases.
- **Supply-chain review (2026-11-02):** 32.5k stars, maintained, MIT. Source scan of
  v2.3.9: no telemetry; outbound HTTP only in the opt-in embedding providers
  (OpenAI-compatible, MiniMax, Voyage, Google), which need an API key and an explicit
  `embed_graph` call. `subprocess` use is git/svn for change detection.
- **Runtime install (not vendored):** `uv tool install code-review-graph==2.3.9
  --exclude-newer <cutoff>` (dependencies limited to releases at least 14 days old).
  MCP server `code-review-graph serve`, registered per user:
  - Claude Code: `claude mcp add --scope user code-review-graph -- code-review-graph serve`
  - Codex: `[mcp_servers.code-review-graph]` in `~/.codex/config.toml`
    (`command = "code-review-graph"`, `args = ["serve"]`)
  - opencode: `profiles/opencode.toml` `[mcp.code-review-graph]`, merged into
    `opencode.json` by `deploy.py`
- **Local paths and upstream names:**

  | Local skill | Upstream skill |
  | --- | --- |
  | [`graph-build`](../core/skills/graph-build/) | `build-graph` |
  | [`graph-explore`](../core/skills/graph-explore/) | `explore-codebase` |
  | [`graph-debug`](../core/skills/graph-debug/) | `debug-issue` |
  | [`graph-refactor`](../core/skills/graph-refactor/) | `refactor-safely` |
  | [`graph-review-changes`](../core/skills/graph-review-changes/) | `review-changes` |
  | [`graph-review-delta`](../core/skills/graph-review-delta/) | `review-delta` |
  | [`graph-review-pr`](../core/skills/graph-review-pr/) | `review-pr` |

- **Adapted:** yes.
  - Renamed with a `graph-` prefix, so generic names (`review-pr`, `debug-issue`) do
    not collide with other bundles. The prefix also marks them as graph helpers.
  - `description` rewritten in each skill: it now states that the skill provides
    graph context and names the guideline, role or skill that owns the process
    (debugging guideline and `diagnosing-bugs`; `reviewer` and `two-axis-code-review`;
    coding standards and `codebase-design`).
  - Added `## Local adaptation (not upstream text)` to each skill. It covers: graph
    output is a lead, confirmed in source; fall back to grep when the MCP server is
    missing; no hooks, so rebuild when stale; do not edit `.gitignore`. Review skills
    use our report format and never post comments or run Git writes. `graph-refactor`
    runs `apply_refactor_tool` only after the user's go, and needs explicit
    confirmation for public renames.
  - Step text is unchanged from upstream.
- **Status:** Installed / Partially verified (2026-11-02). Skills deployed to all
  three clients; Claude Code lists them. MCP server: `claude mcp get` and
  `opencode mcp list` report it connected; `codex mcp list` shows it enabled (no
  live health check there).

## session_cost (Claude Code adapter)

A read-only token-use reporter for local Claude Code session logs.

- **Author:** GeorgeGento (agentic-coding-kit, the upstream this repository forks from)
- **Repository:** https://github.com/GeorgeGento/agentic-coding-kit
- **Upstream source:** `adapters/claude-code/bin/session_cost.py` at commit
  `187d7f78403d02c949ffe302b939f5be39a88c95` (2026-11-05)
- **License:** same upstream project this repository forks from; the upstream
  repository carries no separate LICENSE file.
- **Imported:** 2026-11-07
- **Local path:** `adapters/claude-code/bin/session_cost.py`; deployed to
  `~/.agent-workflows/bin/session_cost.py` for Claude Code only.
- **Why adopted:** per-session and per-subagent token visibility (turns, fixed
  context, fresh/cache input, output, a relative input-equivalent number, and the
  tools that filled the context) from local logs, with no telemetry. Used to measure
  whether a rule change helped.
- **Adapted:** docstring provenance and an explicit note that `input_equivalent` is
  a relative estimate, not subscription usage. Everything else matches upstream.
  Tests are local: `tests/test_session_cost.py`.
- **Status:** Installed / Verified by focused unit tests and a read-only run against
  the local Claude logs (2026-11-07).
- **Update check:** compare the adapter file against upstream `main`; re-apply the
  header note and the tests.

## Selective agentic-coding-kit integration (2026-12-21)

- **Source and author** [GeorgeGento / agentic-coding-kit](https://github.com/GeorgeGento/agentic-coding-kit),
  previous review `5cb1abfd3e4349c98161e016ea0dd665e1ebe47a`.
- **Deploy** `d3dd7b3eaaaf9f5855c202fb1d68203983c61d6f` inspired local changes to
  `deploy.py`, rules and hierarchy. Validate both target clients before replacement,
  retain Git recovery, user settings, existing profiles and the local rendering model.
- **Safety** `2e4dd5fb9e60cf1cea51e27a41608ffde41dcb86`. Selected command parsing and
  checks from `core/bin/guard.py` adapted for Android signing, mixed properties,
  bounded scratch cleanup and non-granting decisions. Local `redact.py` replaces
  upstream's after-the-fact masking with a shared streaming implementation, short
  value and cookie handling, staged inspection and distinct hook outputs. Extend
  existing security, Git, testing and dependency guidance instead of adding a DB skill.
- **Installation and license** Both clients use `~/.agent-workflows/bin/`. MIT,
  Copyright (c) 2026 GeorgeGento, retained in [UPSTREAM-LICENSE](../core/bin/UPSTREAM-LICENSE)
  alongside the adapted code and deployed scripts. No upstream installer or settings.
- **Updates** Compare upstream `main` to the safety commit above for deploy, core
  scripts, protocols and tests. Recheck both hook contracts, local safety tests
  and dry runs before selecting changes.

## Paraphrased guidance (not vendored)

Not every borrowed idea ships as a skill. The UI anti-slop checklist in
[`core/guidelines/ux-ui-seo.md`](../core/guidelines/ux-ui-seo.md) paraphrases a small
number of review prompts from **unslop**. The skill itself is not installed, and no
upstream text is copied verbatim.

- **Author:** Damir (`heydamir`)
- **Repository:** https://github.com/heydamir/unslop
- **Reviewed revision:** `620163eedb3529d9cd23a3994ed8d287d06f760d` (2026-11-15, `main`)
- **License:** CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Verified
  through the repository's license metadata on 2026-11-21.
- **Used for:** context-sensitive review prompts about unverified claims and
  placeholders, looped decorative motion, spacing and grouping, nested corners,
  unrequested identity changes, and decorative effects that conflict with the design
  system.
- **Changes:** rewritten as short review considerations. The upstream skill's
  scripts, templates and taste-level numeric rules (font-weight caps, fixed spacing
  steps, blanket bans on gradients/glass, fixed easings) were deliberately not
  imported.
- **Kept out of always-loaded guidance:** no promotional reference or third-party
  skill dependency was added to agent instructions.
- **Update check:** if the upstream skill changes, re-read its guidance and
  re-evaluate only the adapted items above. Never vendor the whole skill.

## Checking for upstream updates

Use a scratch clone, never this repository:

```sh
git clone https://github.com/mattpocock/skills mp-skills
git -C mp-skills log --oneline 49dd158d1076134a641b33efb035946536778336..origin/main -- \
  skills/engineering/diagnosing-bugs skills/engineering/codebase-design skills/engineering/code-review
git -C mp-skills diff 49dd158d1076134a641b33efb035946536778336 origin/main -- skills/engineering/code-review
```

For code-review-graph, check `skills/` since the pinned tag and the newest PyPI release
(it must be at least 14 days old before `uv tool install code-review-graph==<ver>`):

```sh
git clone https://github.com/tirth8205/code-review-graph crg
git -C crg log --oneline v2.3.9..origin/main -- skills
```

Apply an update by hand, re-apply each `Adapted` change above, then update this file:
the new imported revision, the previous one, and a short summary of what changed.
Never overwrite a local adaptation with upstream text, and never pull updates
automatically.
