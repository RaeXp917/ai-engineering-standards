# AI engineering standards

The sole configuration source is
https://github.com/RaeXp917/ai-engineering-standards. Reusable rules stay in this
repository and retain the existing Lead/Executor/Specialist design.

A portable setup for AI coding agents (**Claude Code, Codex, opencode**, and local models through any of them). It provides:

- a lean set of global rules;
- topic guidelines that load **on demand**;
- a flat **agent setup**: the Lead plans and builds, executors take parallel work, specialists check it, and the Lead audits once;
- a machine-wide **queue for heavy commands**, so parallel agents don't freeze the PC, which also turns raw test/build output into short summaries;
- **agent worktree cleanup**, so isolated agent work never piles up on disk.

One source in `core/` is rendered for each tool by `deploy.py`. Works on Windows, macOS and Linux.

## Upstream

Forked from https://github.com/GeorgeGento/agentic-coding-kit. Selective review through
2027-01-01, with GitHub `main` verified directly. The reviewed checkpoint includes commits
that were evaluated and skipped.

- **Reviewed HEAD:** `ccfdfd692d4f8ab6f1c00cff0747abed4234469c`
- **Message:** `feat(core): guard refuses to automate Microsoft Edge on Windows`
- **Last adapted commit:** `2e4dd5fb9e60cf1cea51e27a41608ffde41dcb86` (2026-12-19)
- **Previous checkpoint:** `5cb1abfd3e4349c98161e016ea0dd665e1ebe47a`
  (`feat(core): rust layout by kind, workspace deps, typed errors, efficient defaults`).

| Commit | Decision | Scope |
| --- | --- | --- |
| `e2e1f588838944291884f61059130d6db0059053` | SKIP | No first-party publishing workflow requiring a cooldown exception. Keep the 14-day rule. |
| `d3dd7b3eaaaf9f5855c202fb1d68203983c61d6f` | ADAPT | Validate before writes, surface incomplete deployments, render CLI operations separately. Keep Git recovery, the existing deployed-link tests and local profiles. No backup machinery, unsupported compaction settings, Cargo or documentation gates. |
| `2e4dd5fb9e60cf1cea51e27a41608ffde41dcb86` | ADAPT | Adapt shell guards for Android and both clients. Mask streams before persistence, including raw mode. Add staged inspection to the current Git workflow. Extend existing test, dependency and database rules. No database skill, blanket exceptions or sandbox changes. |
| `ccfdfd692d4f8ab6f1c00cff0747abed4234469c` | SKIP | Windows Edge automation is outside the execution safety and Android scope. |

The existing architecture, reference checks, risk-based reviews, persistent memory,
graph tools and Android HTTP policy remain authoritative. No wholesale imports,
new orchestration, unrelated platform work or new publishing requirements.
See [provenance](docs/THIRD-PARTY-SKILLS.md) for the adapted components.

Selectively adapted from `2ada55b`, `1fe02d2` and `6bfcddb` (2026-12-09): corrections become
existing checks, live/leftover/ghost classification, safe file moves (with Kotlin/Android
references), an optional `EXCLUDE` brief field and a risk-based independent reviewer.

Reviewed there and deliberately not imported (2026-12-09):

- Rust guidance and `cargo_prune.py` (`5cb1abf`, `03f882b`, `101e40a`), the `modern-web-guidance`
  skill and dialog rules (`01e49d6`): outside our Kotlin/Android and agent scope.
- `docs_check.py`, README opening blocks, feature maps, plan check verdicts, change fragments,
  manual-checklist files and same-commit handover files: documentation workflows we do not mandate.
  Deployed guidance links are already checked by `tests/test_deploy.py` (`DeployedLinkTests`).
- A mandatory fresh reviewer for every self-built change: ours is risk-based (`core/roles/lead.md`).
- Commit messages withheld until manual tests pass: our Git workflow and truthful validation levels
  ([testing](core/guidelines/testing.md)) already cover honest evidence.

Reviewed earlier and deliberately not imported (2026-11-24):

- `core/bin/refs.py`, `core/bin/codegraph.py` and `navigating-code.md`: whole-word usage search
  and graph orientation are already covered by plain `git grep` and the `graph-*` skills. The
  rule lives in [coding standards](core/guidelines/coding-standards.md#usage-and-blast-radius).
- `core/skills/code-guardrails/` and `core/bin/guardrails.py`: automated measurement covers
  ESLint, Ruff and Clippy only; Kotlin is a manual detekt workflow. The policy lives in
  [coding standards](core/guidelines/coding-standards.md#size-and-complexity).
- Upstream's MIT `LICENSE` file: this repository's own licensing stands.

To see what changed upstream since then:
`git fetch https://github.com/GeorgeGento/agentic-coding-kit main && git log --oneline ccfdfd6..FETCH_HEAD`

## Layout

| Path | What |
| --- | --- |
| `core/rules.md` | Global always-on rules + the "when to read what" router. Rendered as `CLAUDE.md` / `AGENTS.md` |
| `core/guidelines/` | Topic rules: coding-standards (loads every session), plus workflow, testing, performance, debugging, error-handling-and-resilience, motion-3d, ui-testing-platforms, git-and-versioning, security-privacy-logging, dependencies-supply-chain, angular-frontend, backend-nodejs, library-design, ux-ui-seo (on demand; their must-dos are a checklist in `rules.md`) |
| `core/guidelines/languages/` | Language-specific rules (on demand): `README.md` index → one file per language (`javascript-typescript.md`, …) |
| `core/roles/` | `lead` (your main session, loads every session); `executor`, `escalation` and the specialists `reviewer` / `security` / `tester` / `e2e` / `ui-ux` (rendered as subagents) |
| `core/protocols/` | `hierarchy.md` (roles, briefs, the two-stage audit, worktree lifecycle; read by the Lead) · `agent-protocol.md` (the short part inlined into every agent) · `task-types.md` (feature, analyze, review, security, implement, test, refactor) · `teams.md` (multi-agent mechanics: `.team/` state, adversarial verify, dedup, stop conditions) |
| `core/skills/` | Harness-neutral skills (`engineering-git-commits`; vendored: `ionic-capacitor`, `diagnosing-bugs`, `codebase-design`, `two-axis-code-review`, `graph-*` from code-review-graph) |
| `docs/THIRD-PARTY-SKILLS.md` | Provenance registry for every vendored external skill |
| `core/bin/` | Heavy queue and Windows Job ownership, passive lifecycle watchdog and native Windows toasts, Android preflight, worktrees, text integrity, guard and streaming redaction. Python stdlib only |
| `adapters/claude-code/` | Claude-only extras: the `/setup` skill and `bin/session_cost.py` (local token use per session and agent; no telemetry) |
| `adapters/opencode/` | opencode plugin that routes heavy commands to the queue · `models/<model-id>.md` notes appended to `AGENTS.md` for that Lead model (e.g. DeepSeek V4.1 Flash) |
| `profiles/*.toml` | Role → model defaults and `max_parallel`: `claude`, `openai` (Codex), `opencode`, `local` |
| `deploy.py` | Renders and installs everything for one tool |
| `core/memory-seed/` | Seeded into `~/.agent-memory/` if missing: `MEMORY.md`, `README.md`, `settings.toml` |
| `tests/` | `python -m unittest discover tests` |

## Deploy

Requires Python ≥ 3.11. Deployment replaces managed entries without creating local
archives or backup directories. Recovery uses this repository's GitHub history.

Claude Code deployment requires **v2.1.281 or later** for `attribution: false`.
Deployment merges that setting into existing `settings.json`, preserving unrelated
hooks, permissions and models. `--no-hook` still disables attribution, but adds no
queue hooks or model setting. If an older client must share the configuration,
use the officially supported structured equivalent (`commit: ""`, `pr: ""`,
`sessionUrl: false`) before running that client; older versions reject the Boolean.
See [Claude Code's attribution reference](https://code.claude.com/docs/en/settings-reference#attribution).

```sh
python deploy.py                       # Claude Code -> ~/.claude (profile: claude)
python deploy.py --tool codex          # Codex       -> ~/.codex, skills in ~/.agents/skills (profile: openai)
python deploy.py --tool opencode       # opencode    -> ~/.config/opencode (profile: opencode)
python deploy.py --profile local       # any tool, different role->model mapping
python deploy.py --max-parallel 3      # default parallel code-changing agents
python deploy.py --dry-run             # preview, change nothing
python deploy.py --link                # symlink guidelines/roles/protocols/skills (live edits)
python deploy.py --no-hook             # skip the queue hook (Claude Code) / plugin (opencode) / sandbox root (Codex)
python deploy.py --target /custom/path
```

What each tool gets:

| | Claude Code | Codex | opencode |
| --- | --- | --- | --- |
| Instructions | `CLAUDE.md` with `@imports` | `AGENTS.md`, always-loaded files inlined | `AGENTS.md`, inlined, plus `adapters/opencode/models/<model-id>.md` notes for the chosen Lead model |
| Permissions / model | Existing permission policy and chosen `model` | `config.toml` (user-owned) | Existing permission policy, missing profile MCP servers, chosen Lead `model` |
| Role agents | `agents/<role>.md` (`model:`) | `agents/<role>.toml` (`model`, `developer_instructions`) | `agents/<role>.md` (`mode: subagent`, `model: provider/id`) |
| Skills | `~/.claude/skills/` (+ `/setup`) | `~/.agents/skills/` | `~/.config/opencode/skills/` (opencode also reads `~/.claude/skills/` and `~/.agents/skills/`, so Claude and Codex skills load too) |
| Heavy queue | PreToolUse hook merged into `settings.json` (+ a SessionStart hook reporting leftover agent worktrees) | instruction (agents call `heavy.py`); lock dir added to `[sandbox_workspace_write] writable_roots` in `config.toml` | `plugins/heavy-queue.js` (opencode 2.x plugin: `shell` `create.before` hook; bash and PowerShell shells) |
| Personal memory | `@~/.agent-memory/MEMORY.md` import (live) | "read `~/.agent-memory/MEMORY.md` at session start" line; memory dir added to `writable_roots` | same instruction line as Codex |

The instructions file is always **rendered** (never symlinked). After editing `core/rules.md`, re-run the deploy.

**Settings:** which model each role uses and `max_parallel` come from, highest first: the `--max-parallel` flag → your `~/.agent-memory/settings.toml` (per tool: `[models.claude-code]`, `[models.codex]`, …) → `profiles/<name>.toml`. A specialist without its own model uses `specialist`. An empty string means the agent inherits the session model. In Claude Code, a `lead` model set in `settings.toml` is written into `settings.json`; otherwise deploy prints where to set it. `/setup` asks for these defaults and writes `settings.toml`.

### Deployment checks and output protection

For all three clients, run `--dry-run` to validate the same inputs without
writes. Invalid configuration, missing required sources, unsafe targets or
uneditable required roots stop deployment before replacement. Incomplete steps
return 2. CLI argument errors also return nonzero. A later filesystem error
can leave a partial install. Resolve the cause and redeploy from this checkout.
There is no automatic rollback. Historical agent or skill names alone never
authorize retirement. Reconcile collisions and custom managed role fields first.

User settings are optional. `max_parallel` and `heavy_log_keep` are positive
integers. `min_free_disk_gb` is finite and nonnegative. Role values are model
IDs or empty to inherit. The local renderer has no `auto_compact_window` setting.
`--no-hook` skips installing hooks and Codex roots, preserves existing hooks
and still disables Claude attribution. With automatic wrapping absent use the
manual queue invocation. Existing wrappers recognize already queued commands.

| Boundary | Claude Code | Codex | OpenCode 2.x |
| --- | --- | --- | --- |
| Before tool use | `settings.json` guard for shell and file tools, separate existing queue wrapper | `hooks.json` guard for Bash (including unified exec) and apply_patch. Queue invocation remains explicit to preserve approval semantics. | The plugin's `execute.before` hook applies the same guard to shell, read, edit, write, patch, grep and glob calls before OpenCode evaluates its own permission rules, which still apply. It can only refuse. |
| Tool results | PostToolUse requests a shape-preserving `updatedToolOutput` | PostToolUse requests a block with fixed feedback for sensitive Bash/MCP results. It cannot supply an equivalent typed replacement. | `execute.after` masks results and errors before the model receives them. |
| Activation | Reload settings in a new session. Check client policy and hook support. | Review and trust each new or changed definition in `/hooks`. Untrusted hooks are skipped. No trust bypass or Windows sandbox activation. | Loaded with the plugin. Restart the client and its background service after an update. A guard or filter that cannot run refuses the call or withholds the result. |

OpenCode limits: its plugin API cannot rewrite live shell progress, and OpenCode keeps its own unmasked
copies of tool input and shell output under its data folder. Subagent results pass unmasked because they
carry the session ID needed to resume the subagent; the subagent's own tool results are masked. Commands
the owner types directly are not tool calls.

These are best-effort checks on supported tool paths. They cannot control arbitrary
programs, shell expansion, client transcripts, prior writes or telemetry. Hooks can
fail or time out. Never put secrets in command lines. Use a project helper and
bounded, masked results. Explicit secret files, whole environment dumps, destructive
Git/database actions and common upload forms are guarded. Literal cleanup below
`.output/` is for task-owned generated files only. Prefer automatically cleaned
temporary directories. Use `worktrees.py clean` for verified agent worktrees.
Safe templates and ordinary Gradle builds remain available. On a mixed properties
file, use an anchored SDK-only lookup such as `grep '^sdk\.dir=' local.properties`.
Keep the existing authorization rules even when a guard is silent.

Use `python ~/.agent-workflows/bin/redact.py text` on stdin for manual masking
and `python ~/.agent-workflows/bin/redact.py check --staged` before an authorized
commit (use `python3` on POSIX). Exit 0 means no matches, 1 means findings and
2 means incomplete inspection. Inspect the staged diff manually as well, including
binary files. No Git hook or index change. See the [Claude hook contract](https://code.claude.com/docs/en/hooks)
and [Codex hook contract](https://developers.openai.com/codex/hooks/).

### Permission, input and stall monitoring

The first observed event starts a single per-user supervisor. It ends after an update and
the next event starts the new version. It persists only
local state codes, opaque project/session references and timestamps. From a
project root, `watchdog.py project` prints the project reference shown in Windows
toasts. Open the client to see and answer the actual request. The supervisor
never reads or stores transcripts and sends no network traffic.

| Client | Observed events and limits |
| --- | --- |
| Claude Code | Immediate `PermissionRequest`, tool start/result/failure, `AskUserQuestion`, MCP elicitation, streamed display progress, Stop, StopFailure and Interrupt. The terminal `Notification` fallback for a sandbox network prompt can arrive after Claude's own roughly six-second delay. Ordinary idle prompts are ignored. |
| Codex | `PermissionRequest`, supported tool calls and results, prompt/turn boundaries and model request outcomes. In `/hooks`, review and trust the new `watchdog_codex.py` commands before relying on them. Approval replies and some user-input paths have no dedicated hook. A later matching result or turn boundary resolves the recorded wait. A plain-text shell result establishes settlement. Exit status requires structured metadata or the heavy queue. |
| OpenCode | The existing V2 plugin observes permission requests/replies, form creation/reply/cancellation, tool start/outcome, and execution/model/streaming states. Reload the client to pick up a changed local plugin. The existing permission policy determines whether approval is requested. |

Permission and input notices are deduplicated and receive one reminder after 120
seconds. A toast Windows did not accept is retried up to three times. Claude Code and
Codex report no event when the owner approves. A queued command clears its wait as soon
as it reaches the queue. Any other approved command clears it with its result, denial or
the end of the turn, so one that runs past 120 seconds can still get the reminder.
An ordinary tool failure raises no toast, because the agent already sees it. A failed model
turn, an expired deadline and the third equivalent failure within ten minutes of each other
do. The queue also tells the agent to stop retrying at that point.
Each session is tied to its client process by PID and start time. When that process has ended, or
its PID belongs to a later process, the session's open waits and running calls are closed within about
a second. A wait is never closed because of its age, and a process that cannot be identified or
inspected counts as alive. A queued command is tied to the one tool call that started it, and only when
that call is the sole active one with this command in the same client process. An identical command from
another agent therefore cannot clear a pending approval, hide a stall or add to a retry count. When two
agents inside one client run the same command, neither is matched, so one may get an unneeded reminder.
An unresolved operation without progress becomes `SUSPECTED_STALL` and requests
inspection. A healthy idle session has no stall timer. A quiet active operation may
be reported as suspected when the client has no observable progress event. A queue run inside
a Codex sandbox cannot record its progress, because the monitor folder is deliberately not a
writable root, so a long build there can be reported as suspected. Suspected
stalls do not terminate anything. The queue alone enforces owned execution deadlines.

```powershell
$agentBin = Join-Path $env:USERPROFILE '.agent-workflows/bin'
python "$agentBin/watchdog.py" status
python "$agentBin/watchdog.py" test-notification
python "$agentBin/watchdog.py" start
python "$agentBin/watchdog.py" stop
python "$agentBin/watchdog.py" uninstall
```

`stop` disables automatic restart until `start`. `uninstall` also erases the
monitor database and leaves deployed observers inert. Both operations preserve
the heavy queue and original client security settings. When
Windows notifications are turned off for the account, that setting is left alone and a
small topmost window appears instead. It does not take focus and closes after 110 seconds.
The monitor records whether the toast was submitted or the window was drawn. Windows can
still hide a toast banner through Focus or notification settings.

### Android test preflight

Use the read-only, serial-specific `android_preflight.py` checks after task-specific
authorization and before the first runtime action. Run `python android_preflight.py
--help` from the installed shared bin directory for inputs. The command checks
local SDK/wrapper/build artifacts and the selected device and instrumentation. It
requires prior evidence for backend, data, and acceptance criteria. See [Android runtime testing](core/guidelines/ui-testing-platforms.md#android-kotlin-compose-or-xml).

### Personal memory

`~/.agent-memory/` is one tool-neutral memory folder shared by every harness and project. `MEMORY.md` is the index (`- [Title](file.md) — hook`, one line per entry); each entry is its own file. Every deploy renders the path into the tool's instructions, and **seeds `MEMORY.md`, an explainer `README.md` and a commented-out `settings.toml` (from `core/memory-seed/`), each only if missing**. After that the folder is yours: deploy never overwrites, backs up, links or edits it, even with `--link`. `--dry-run` creates nothing. To sync across machines, make it a private git repo yourself (deploy prints a hint and never runs git).

## Agents

Flat on purpose, to keep token use low without dropping checks:

- **Lead**: the session you talk to. It plans (and waits for your approval), writes small and medium changes itself, and audits everything once.
- **Executor**: one task with a tight file list, including its tests. Spawned only for parallel work or work that would flood the main session.
- **Specialists**: `reviewer`, `security`, `tester`, `e2e` (Playwright), `ui-ux`. Spawned per task type, read-only unless you opt into fixes.
- **Escalation**: strong model, only when an executor fails twice or hits a real design problem.

How they work together:

- The Lead hands down a full **brief** (goal, exact files, acceptance criteria) and gets back a **report** with evidence (the heavy-queue summaries).
- **One audit, three stages:** spec compliance first (bounced at once on a miss), pattern conformance, then quality, performance included. Rework goes back to the same agent, at most twice.
- **`max_parallel`** caps code-changing agents (default from settings; Pro 1, Max 3). The Lead asks once per session, at the first task that would spawn agents: the default, its recommendation for the task, or your own number.
- **Worktrees** only when file lists overlap or a task is experimental. They share one `.git`. Their changes are applied to your checkout **uncommitted**, tested there, then the worktree and its `agent/*` branch are removed. A task isn't done while one of its worktrees exists.

Roles are not models, so the same protocol runs on any LLM set; without subagents the Lead runs the roles in sequence. Full rules: [`core/protocols/hierarchy.md`](core/protocols/hierarchy.md). Multi-agent task types (feature, review, security, test, …) are in [`core/protocols/task-types.md`](core/protocols/task-types.md).

## Heavy-command queue

Test runners, builds, type-checks and linters (`npm test`, `ng build`, `tsc`, `jest`, `vitest`, `pytest`, `docker build`, `cargo test`, …) wait for one of **2 slots**, shared across every session, project and tool on the machine. They run at **below-normal CPU priority**.

- Cheap commands (`grep`, `git`, `ls`, reading files) are never queued. Neither are dev servers or watch mode (`ng serve`, `npm run dev`, `--watch`), because they never finish.
- On POSIX, the per-command supervisor owns the workload and keeps the slot through cleanup. On Windows, the foreground shell starts only after its launcher joins a private Job. Cancellation, wrapper death, or an execution timeout cleans up owned Job members. On normal Windows shell exit the queue drains output for a bounded interval and allows an intentionally detached child to continue.
- POSIX workers use a process group. Linux also cleans up adopted descendants that create a separate session. On macOS, descendants that deliberately detach from the process group are outside this cleanup guarantee.
- A heavy command that calls another heavy command doesn't wait in the queue twice.
- Automatic wrappers close unavailable stdin. Run interactive tools in an attended terminal. PowerShell background launches with tool pipe redirection or `-NoNewWindow` need `-Wait` for finite work, or an independent hidden process without inherited tool handles for a service.
- Queue status shows `QUEUED` separately from `RUNNING`, elapsed time and time since observed output. An execution deadline returns 124, distinct from queue wait expiry (75). Keep services, device tooling and watch processes outside a queued build command.
- **Gradle daemons.** On Windows a queued Gradle build started by Claude Code or OpenCode uses a daemon that belongs to its queue slot (private registry in `~/.agent-workflows/gradle/slot-<n>`, ends after 10 idle minutes). Only the slot holder can use it, and a deadline or cancellation ends it with the build. Codex, unidentified callers and POSIX keep a one-shot Gradle. Daemons of Android Studio or your own terminal are never used or stopped. Measured on an 880-file Kotlin app (Gradle 9.3.1, AGP 9.1.1): incremental build 40 s one-shot and 12 to 14 s with the daemon, no changes 17 s and 4 s, clean build 107 s and 71 s.
- If the lock dir can't be written (e.g. a sandbox without it in its writable roots), the command still runs, unqueued, with a warning.
- **Unicode is kept end to end.** The hook reads its JSON as strict UTF-8 (input that is not UTF-8 is left unwrapped and unchanged); bash gets the command through the environment and PowerShell through `-EncodedCommand`; the log preserves non-sensitive output bytes and masks detected secrets before writing, and the summary is written as UTF-8, with bytes that are not UTF-8 shown as `\xNN` escapes, never as `U+FFFD`.
- **`--shell powershell` requires PowerShell 7 (`pwsh`).** Without it the queue exits 127 with instructions instead of falling back to Windows PowerShell 5.1, which reads and writes BOM-less UTF-8 files as ANSI (Greek became `?`). Every queued PowerShell command starts with UTF-8 console output and `$OutputEncoding`, so its stdout, stderr and native output do not depend on the caller's console code page, and runs with `-OutputFormat Text` so stderr stays plain text rather than CLIXML.

**Output summaries.** The full output goes to `~/.agent-workflows/logs/<project>-<hash>/` (newest `heavy_log_keep` kept, default 20) and the agent sees a summary instead. Parsers cover jest, vitest, Playwright, pytest, cargo, tsc / `ng build` and eslint. Ordinary completion preserves the command's exit code. Use `run --raw` or `HEAVY_RAW=1` for unsummarized, masked output. An unsafe or oversized line (over 1 MiB) withholds the remaining stream with a warning.

```sh
python3 ~/.agent-workflows/bin/heavy.py status                                # what's running
python3 ~/.agent-workflows/bin/heavy.py run --shell bash -- "npm test"        # manual use
```

| Env var | Default | Meaning |
| --- | --- | --- |
| `AW_HEAVY_SLOTS` | `2` | concurrent heavy commands |
| `AW_HEAVY_MAX_WAIT` | `480` | seconds to wait for a slot before giving up (exit 75). Keep it under Claude Code's 10-minute tool timeout |
| `AW_HEAVY_GRADLE_SECONDS` | `2700` | Gradle execution budget in seconds after acquiring the slot |
| `AW_HEAVY_GRADLE_DAEMON` | unset | `0` = one-shot Gradle in every queued build |
| `AW_HEAVY_BUILD_SECONDS` | `1800` | other builds |
| `AW_HEAVY_TEST_SECONDS` | `1200` | test runners |
| `AW_HEAVY_CHECK_SECONDS`, `AW_HEAVY_SHELL_SECONDS` | `900` | lint, type checks and explicitly queued shell commands |
| `AW_STALL_<OPERATION>_SECONDS` | varies by operation | passive lack-of-progress threshold, independent of the execution deadline |
| `AW_HEAVY_DIR` | `~/.agent-workflows/heavy` | lock directory |
| `AW_HEAVY_LOG_DIR` | `~/.agent-workflows/logs` | full-output logs |
| `HEAVY_RAW` | unset | `1` = masked output, no summary |

Start a Claude Code build that can exceed 10 minutes, queue wait included, with `run_in_background`. The
queue hook keeps that flag. The queue's execution deadline still bounds the build, and stopping the
background task ends the processes the queue owns. A foreground command that reaches the 10-minute limit
moves to the background and keeps running: wait for its result, do not start it again. Unattended
`claude -p` runs also have Claude Code's own background limit, which can be shorter than the queue's.
Normal permission prompts apply to the rewritten command.
OpenCode includes the queue and execution budgets in its shell wrapper timeout. A queue execution
budget of `0` disables that operation's execution deadline. A suspected stall remains observable.

## Where the tokens go (Claude Code)

```sh
python ~/.agent-workflows/bin/session_cost.py                     # last 10 sessions, all projects
python ~/.agent-workflows/bin/session_cost.py --project myapp --last 3
python ~/.agent-workflows/bin/session_cost.py --session <id> --json
```

Per session and per agent: turns, the first call's context size (the fixed cost every session pays), fresh input, cache writes and reads, output, and which tools' results filled the context. `in-equiv` applies API price ratios to make sessions comparable; it is a relative estimate, **not** subscription usage. It reads local logs only (`~/.claude/projects`) and sends nothing. A Codex equivalent is not included yet.

## Agent worktrees

```sh
python3 ~/.agent-workflows/bin/worktrees.py list          # agent/* worktrees: size, age, dirty, applied
python3 ~/.agent-workflows/bin/worktrees.py apply <path>  # its changes -> your checkout, uncommitted
python3 ~/.agent-workflows/bin/worktrees.py clean         # remove the applied ones + their branches
python3 ~/.agent-workflows/bin/worktrees.py discard <path>
python3 ~/.agent-workflows/bin/worktrees.py check-disk    # exit 1 below min_free_disk_gb (default 10)
```

`clean` only removes worktrees whose changes it verified are already in your checkout; everything else is listed for you to decide. In Claude Code, a session-start hook prints one line when leftovers exist (e.g. after a crash).

## Skills

A skill is a folder with a `SKILL.md` (frontmatter: `name`, `description`). Claude Code, Codex and opencode all read this format. **Treat every third-party skill, hook, MCP server and plugin as executable code, and review the source before enabling it** (see [dependencies-supply-chain](core/guidelines/dependencies-supply-chain.md)).

### Third-party skills

Every vendored external skill is recorded in
[`docs/THIRD-PARTY-SKILLS.md`](docs/THIRD-PARTY-SKILLS.md): author, source, exact
upstream commit, license, why we adopted it and what we changed. Record an import
there before committing it.

- **`ionic-capacitor`** (bundled, vendored, MIT): Ionic + Capacitor patterns, dormant until an Ionic project triggers it.
- **`diagnosing-bugs`** (vendored from Matt Pocock's skills, MIT, adapted): gated
  diagnosis loop for hard bugs and regressions; extends the debugging guideline.
- **`codebase-design`** (vendored from Matt Pocock's skills, MIT, adapted): deep-module
  design vocabulary; guidance only, never a mandate to refactor.
- **`two-axis-code-review`** (vendored from Matt Pocock's `code-review`, MIT, adapted
  and renamed): separate Standards and Spec reports for a diff, run by the existing
  `reviewer` role.
- **`graph-*`** (vendored from tirth8205/code-review-graph v2.3.9, MIT, adapted and
  renamed): `graph-build`, `graph-explore`, `graph-debug`, `graph-refactor`,
  `graph-review-changes`, `graph-review-delta`, `graph-review-pr`. They give graph
  context (callers, flows, blast radius, test gaps) from the `code-review-graph` MCP
  server. Our guidelines, roles and skills still own review, debugging and refactors.
- **`engineering-git-commits`**: plan atomic change groups, inspect staging scope,
  draft English messages, and run a read-only grammar validator. Loads the
  authoritative [Git guideline](core/guidelines/git-and-versioning.md); no automatic
  Git hooks, commits or pushes. Semantic quality and authorization remain agent
  responsibilities. See [engineering standards](docs/engineering-standards.md).
- **`/setup`** (Claude Code only): installs the curated stack skills and subagents, fetched fresh from source.
  - Defaults: `angular-developer`, `frontend-design`, `webapp-testing`, `typescript-pro`, `nestjs-expert`, `caveman`, `graphify`. `caveman` is the terse-tone skill, on by default via `core/rules.md` when installed; turn it off with "stop caveman". `graphify` builds a queryable knowledge graph of a folder.
  - Opt-in catalog (`/setup --list`): React, Vue, JS, Electron, Flutter, quality reviewers, and more.

```sh
/setup                                   # defaults
/setup --only react-expert,vue-expert    # pick your stack
/setup --all                             # everything
```

### MCP servers & plugins (install manually)

- **code-review-graph** (needed by the `graph-*` skills): `uv tool install code-review-graph==2.3.9`, then register `code-review-graph serve` per user. Claude Code: `claude mcp add --scope user code-review-graph -- code-review-graph serve`. Codex: `[mcp_servers.code-review-graph]` in `~/.codex/config.toml`. opencode: `deploy.py` writes it from `profiles/opencode.toml`. Details: [`docs/THIRD-PARTY-SKILLS.md`](docs/THIRD-PARTY-SKILLS.md).
- **MCP:** **Context7** (version-specific library docs) · **Playwright** (`claude mcp add playwright npx @playwright/mcp@latest`) · **Figma**.
- **Claude Code plugins:** TypeScript LSP · Code Review (a built-in `/code-review` also ships).
- **Browse:** `github.com/anthropics/skills` · `github.com/hesreallyhim/awesome-claude-code` · `github.com/VoltAgent/awesome-agent-skills`.

## New-machine checklist

- [ ] `python deploy.py` (plus `--tool codex` / `--tool opencode` for the tools you use)
- [ ] Claude Code: `/setup` asks for your defaults (models, `max_parallel`, disk threshold) and writes `~/.agent-memory/settings.toml`; otherwise set the Lead model yourself (Codex: `~/.codex/config.toml`; opencode: `opencode.json`)
- [ ] Claude Code: `/setup` for stack skills; add MCP + plugins; add a permissions allowlist (`/fewer-permission-prompts`)
- [ ] code-review-graph CLI + per-user MCP registration for Claude Code and Codex (see MCP servers below)
- [ ] Confirm git identity (`git config --global user.name/.email`) and SSH keys

## Editing

### GitHub-only configuration management

For authorized changes to our agents, skills, guidelines or configuration, update
this checkout, validate parsing and installed instructions, make coherent English
commits and push to `origin` on the tracked branch. Verify the remote commit SHA
equals local `HEAD` and keep both installed clients synchronized. For the current
branch tracking `origin/main`, use `git push origin HEAD:main`.

This standing authorization is limited to this configuration repository. Preserve
unrelated settings, authentication, agents and routing. Ordinary maintenance uses
minimal parsing/instruction/push checks; extensive suites need a separate request.
Do not create RAR/ZIP archives, local snapshots or backup directories. Required
license and copyright notices remain intact.

### Changes to existing behaviour

- Default commits now use the shared English category/module/body format and an
  atomic preparation workflow. Project-specific conventions retain precedence.
- Staging needs Git-write authorization; commit authorization never implies push.
- A direct `commit` / `push` / `git push` request is that authorization: the agent inspects, makes atomic commits, pushes (only when asked) and verifies the remote SHA.
- Ordinary fixes/features no longer trigger automatic version bumps or tags.
- Claude deployment disables attribution, including with `--no-hook`. Check that
  every client reading these settings supports Boolean attribution (v2.1.281+).
- Configuration recovery uses GitHub history. Deployment and skill updates create
  no local snapshots. Windows queue behavior remains unchanged.
- Architecture/root-cause/review guidance and commit skill apply to both clients;
  no model, effort, role hierarchy or mandatory Git hook is introduced.

### Editing source

Edit files in `core/` (or `adapters/`, `profiles/`), validate modified configuration
parsing, re-deploy both clients and verify expected instructions. Commit, push to
`origin` and verify the remote SHA under the standing authorization. Keep
`core/rules.md` lean and preserve the existing architecture. See [`CLAUDE.md`](CLAUDE.md)
and [`configuration management`](core/guidelines/configuration-management.md).
