# Engineering standards deployment report

Date: 2026-10-30. The shared standards are installed for Codex CLI and Claude
Code, with neutral engineering names throughout the new source and artifacts.

## 1. Source kit and publication

- Active source: `F:/Personal/agentic-coding-kit`.
- Original kit: <https://github.com/GeorgeGento/agentic-coding-kit>.
- Original revision: `e3bd7d86454b678ca36328232b40627097c8db48`.
- Private configuration repository:
  <https://github.com/RaeXp917/ai-engineering-standards>.
- Local branch: `engineering-standards`; published to the new repository's `main`.
  The original `main` and `origin` remote were preserved. No push went upstream.
- The first published source snapshot is
  `a235fb1a53c3e8090f0841eb4556d96d465512d8`. This is also the archive's clean
  source snapshot. This final reporting-only commit follows that snapshot.

The existing core/guideline/skill/protocol/role/deployment architecture remains
authoritative. Lead, Executor and Specialist roles, model mappings and effort
choices remain intact. No previous custom agent system was reinstalled.

Four implementation commits separate shared standards and their supporting tests,
safe attribution deployment, portable Windows test fixtures, and backup tooling.
This report and completion record form a separate documentation commit. Existing
history was retained, including its original message formats and attribution.

## 2. Git standards and focused skill

The authoritative specification is
[`core/guidelines/git-and-versioning.md`](../core/guidelines/git-and-versioning.md).
It defines the eleven requested categories, comma-separated categories only for
indivisible units, English subjects and bodies, functional affected-module lines,
nontrivial explanations, actual verification evidence and optional established
task references. No task ID or status was invented for this implementation.

[`engineering-git-commits`](../core/skills/engineering-git-commits/SKILL.md) loads
that guideline rather than duplicating it. Its read-only Python helper validates
grammar, categories read from the policy table, modules, nontrivial bodies, exact
supplied tracker references and common unwanted attribution. It never stages,
commits, pushes or installs hooks. Project-specific conventions retain precedence.

## 3. Atomic preparation and Git safety

The Lead identifies likely logical groups during planning, includes necessary
tests with their behavior, and checks dependency order and valid intermediate
states. Commit count follows real responsibilities, never a quota or line count.
Large indivisible changes remain together with an explanation.

Before authorized staging, agents inspect status, branch, worktree, staged and
unstaged changes, untracked files, sensitive/generated content and ownership.
They stage explicit paths or reviewed patches, inspect the complete staged diff
and validate messages. Unrelated existing staged work requires agreed safe index
handling. Implementation permission alone grants no Git writes; commit permission
alone grants no push. No shared history is rewritten merely to improve formatting.

## 4. Architecture and development standards

Existing coding guidance now requires identifying responsibility owners, data and
state flow, dependency direction, persistence/error contracts and interfaces before
editing. Suitable existing abstractions take precedence over duplication; new
files require distinct responsibilities. It preserves business behavior and the
project's architecture rather than imposing Android patterns on other stacks.

The guidance covers nullability at boundaries, immutability, cancellation and
lifecycle ownership, resource cleanup, migration/data safety, existing naming and
dependency conventions, documentation, security, performance and testability.
Ordinary development no longer triggers automatic versions or release tags.

## 5. Defect knowledge and review

Debugging guidance records `Symptom → Root Cause → Prevention → Where to Verify`,
with evidence and explicit `confirmed-recurring`, `preventative` or `suspected`
classification. Recurrence needs evidence; domain-specific patterns remain
project-owned and selectively loaded. Guesses are not promoted to confirmed facts.

The existing review checklist covers requirements, architecture, regressions,
errors/edges, security, persistence/data integrity, concurrency/lifecycle,
performance, tests and actual evidence. Shared protocol integration applies it to
helpers without copying whole policies into each profile or requiring more agents.

## 6. Claude attribution: before and after

- Installed version: **2.1.314**.
- Active file: `C:/Users/MainPc/.claude/settings.json`.
- Before: attribution unset; the file contained existing queue/session hooks.
- After: **`"attribution": false`**. Existing settings excluding that key retained
  the exact same canonical JSON SHA-256 fingerprint.
- The modern setting disables commit attribution, PR attribution and session
  links. This Boolean form is supported from v2.1.281; older clients require the
  documented structured equivalent. No deprecated setting was introduced.
- The inspected managed-settings path was absent and remote settings were empty;
  fresh user-scoped execution returned successfully without a settings error.

Supported behavior and compatibility are documented in the
[official attribution reference](https://code.claude.com/docs/en/settings-reference#attribution).
Deployment merges the key rather than replacing the settings document. It also
applies with `--no-hook`, while preserving hooks already present. A repository or
organization disclosure requirement must be surfaced rather than silently removed.

## 7. Codex attribution and instruction loading

- Installed version: **0.166.0**.
- Global instructions: `C:/Users/MainPc/.codex/AGENTS.md`.
- Shared skill: `C:/Users/MainPc/.agents/skills/engineering-git-commits/`.
- No unsupported attribution setting was invented. The complete Codex config
  retained its original SHA-256 hash, including model and effort choices.
- Global Git guidance requests no artificial signatures, generated-by footers,
  model co-authors or session links. New messages and implementation commits
  contain none. Git author identity, account and SSH configuration were not edited.

The fresh session reported the installed global instruction, skill and guideline
paths. These match the official
[global instruction loading](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
and [user skill discovery](https://learn.chatgpt.com/docs/build-skills) locations.

## 8. Active files deployed

Client roots are `C:/Users/MainPc/.codex` and `C:/Users/MainPc/.claude`.

- Codex `AGENTS.md`; Claude `CLAUDE.md`; both roots' `README.md`.
- Both roots' `guidelines/coding-standards.md`, `git-and-versioning.md`,
  `debugging.md` and `testing.md`.
- Both roots' `protocols/agent-protocol.md`, `roles/lead.md` and `roles/reviewer.md`.
- Both roots' rendered `agents/`: `executor`, `escalation`, `reviewer`, `security`,
  `tester`, `e2e` and `ui-ux` (`.toml` for Codex; `.md` for Claude).
- New skill `SKILL.md` and `scripts/validate_message.py` under
  `C:/Users/MainPc/.agents/skills/engineering-git-commits` and
  `C:/Users/MainPc/.claude/skills/engineering-git-commits`.
- Claude `settings.json`, with only the attribution value added.

Kit-owned directories, bundled skills and queue helpers were refreshed through
the existing deployer, with replaced files backed up in each client's
`.deploy-backups`. Unchanged queue code and unrelated installed skills survived.
Source/install policy and skill comparisons passed, all role models matched their
prior values, and user memory settings retained their original hash. No active
global override or retired tier/team policy was discovered during inspection.

## 9. Tests and checks performed

- Full kit suite through the machine queue: **146 tests, five platform-specific
  skips, exit 0**. Final output: `Ran 146 tests in 31.598s`, `OK (skipped=5)`.
- Log:
  `C:/Users/MainPc/.agent-workflows/logs/agentic-coding-kit-002a969c/20261030-113901-21568-python-B-m-unittest-discover-tests.log`.
- New checks cover grammar, category provenance, multiple categories, body
  requirements, real/absent references, attribution rejection and human credit,
  preserved dirty/staged work, both skill installations, configuration merging,
  immutable/idempotent settings and sanitized backup selection.
- An untouched archive of the original revision reproduced four Windows queue
  fixture failures. Portable marker paths and fixture-owned workload cleanup
  fixed the causes without changing production queue behavior.
- A deterministic test verifies that colliding deployment timestamps preserve
  both backup versions. A faulty hook-name fixture in the new tests was corrected.
- Skill Creator frontmatter validation, Python AST syntax, documented example
  grammar, staged whitespace/diff review, deployment previews and live deploys
  passed. No formatter, linter or build command is configured in this stdlib kit.
- Working source and 153 historical blobs were checked for high-confidence
  credential patterns. No findings required action. New source/artifacts contain
  none of the excluded branding.

Fresh sessions of **both** CLIs produced the expected recommendations for all
twelve requested cases. Both inspected two disposable staged repositories of
3,000 added lines each: six independent groups versus one indivisible migration.
Both retained essential tests, protected unrelated work, respected no-Git-write
and commit-only permissions, preserved established issue/status values, omitted
unknown references, used detailed bodies and allowed meaningful multi-category
messages. Their **23 complete example messages** passed external grammar checks.

## 10. Implemented behavior versus guidance

| Capability | Implementation |
| --- | --- |
| Shared policy/role/skill discovery | Deployed and checked in both clients |
| Message grammar validation | Executable read-only helper with regression tests |
| Claude built-in attribution | Supported installed setting, disabled |
| Atomicity, English quality, functional ownership, authorization and evidence | Written standards plus sampled agent recommendation checks |
| Backup selection, sanitization, RAR integrity and extraction hashes | Executed tooling with safety tests and verified archive |
| Mandatory commit-time enforcement | No mandatory hook installed |

## 11. Limits and observations

The runtime exercise tested recommendations and generated messages, not execution
of hypothetical commits/pushes or universal future compliance. Codex's read-only
child environment could not execute Python/rg; its generated messages were
validated externally. That temporary execution mode did not change installed
sandbox, model or effort settings. Grammar cannot prove English quality, cohesion,
semantic module ownership, tracker provenance or the truth of test claims.

No application runtime, emulator, real device or production validation is claimed.
Older Claude versions need the documented structured attribution form before
loading this Boolean configuration. No dependencies were installed, application
versions bumped, release tags created, historical attribution removed or private
application repositories modified. Existing project-specific rules still apply.

## 12. Verified RAR backup

- Exact archive: **`F:/Personal/AI-Engineering-Standards-2026-10-30-114811.rar`**.
- Size: **380,669 bytes**.
- SHA-256: `cf7949ce2ed425739cfb5493dc4132d71de6a2c5c414d1686889dd4ee54e7e94`.
- Inventory: **152 files**: 69 reproducible kit source files, 40 relevant installed
  Claude files, 40 relevant installed Codex files, one sanitized shared defaults
  file, `RESTORE.md` and `MANIFEST.json`.
- Manifest records original kit URL/revision, local source snapshot commit,
  clean-source status and hashes/sizes for all 151 payload files. The original kit
  revision is the upstream baseline; `sourceCommit` identifies the derived clean
  local snapshot published in the private configuration repository.
- `rar t`: **exit 0**. Fresh extraction: **all 152 files and hashes matched**,
  including the manifest. Git policy categories/format, skill content and sanitized
  attribution configuration were checked in representative extracted files.
- Longest relative path: **75 characters**; longest extracted path: **149**.
  No missing or truncated entries were found.
- Full inventory and receipt:
  `F:/Personal/agentic-coding-kit/.output/backup/2026-10-30-114811/archive-report.json`.
- Extracted manifest:
  `F:/Personal/agentic-coding-kit/.output/backup/2026-10-30-114811/extracted/MANIFEST.json`.

Authentication files, credentials, session histories, caches, personal memory
contents, private project source and unrelated personal files were excluded.
Settings were exported through explicit allowlists, not copied wholesale. The
backup contains all deployable source before this final documentation-only commit.
Restoration reruns the existing deployer to render paths for the destination
machine. Previous archives and unrelated backups were not removed.

## Example commit messages

These illustrate style only; no application changes or test results are claimed.
Replace verification notes with actual evidence when using a message.

```text
fix - Preserve selected locations when reopening filtered documents
-Product Filters
-Document List

Resolve the document's warehouse before constructing the available locations.
Retain saved selections when the filter is reopened.

Verification: not run; illustrative message only.
```

```text
feat - Restore saved carts after interrupted checkout
-Checkout
-Cart Persistence

Save the draft before starting payment and restore it when checkout is reopened.
Keep the recovery regression tests with the behavior they verify.

Verification: not run; illustrative message only.
```

```text
fix,test - Reject expired account recovery tokens
-Account Recovery

Check expiry before consuming a recovery token and include the regression that
demonstrates expired tokens cannot reset an account password.

Verification: not run; illustrative message only.
```
