# Global engineering standards

Status: complete. Implementation, deployment, runtime recommendation evaluation,
archive verification and private source publication passed. Authorized scope: update the installed kit,
validate and deploy both coding CLIs, create a sanitized RAR backup, and publish
the reproducible source in the user's own private GitHub repository.

## Source and constraints

- Source checkout: `F:/Personal/agentic-coding-kit`.
- Upstream: `https://github.com/GeorgeGento/agentic-coding-kit`.
- Baseline: `e3bd7d86454b678ca36328232b40627097c8db48`; clean `main` at discovery.
- Preserve Lead/Executor/Specialist roles, model choices, effort, user skills,
  authentication, Git identity, and existing history. Never push upstream.
- Use neutral engineering names in all new artifacts.
- Existing guidelines remain authoritative; skills load them rather than
  maintaining another policy. No new dependencies or mandatory Git hooks.

## Implementation and logical commit boundaries

1. Shared engineering policy and commit skill: update `core/rules.md`, existing
   coding/Git/debugging/testing guidelines, Lead/Reviewer roles and shared agent
   protocol; add `core/skills/engineering-git-commits/` with a read-only message
   validator and its tests. Include architecture ownership, safe staging,
   authorization, truthful evidence, and recurring defect records.
2. Safe attribution deployment: update `deploy.py` and deployment tests; merge
   modern attribution settings while preserving unrelated configuration. Preserve
   previous backups when repeated deployment timestamps collide.
3. Portable queue verification: correct Windows marker quoting and fixture
   workload cleanup in `tests/test_heavy.py`; leave production queue behavior intact.
4. Reproducible backup and validation documentation: add `tools/` backup tooling,
   tests and a report. Publish these verified groups to a private repository
   owned by the authenticated user, using a separate remote.

## Done checks

- Unit tests cover grammar, real/absent task references, multi-category messages,
  nontrivial bodies, attribution rejection, preserved settings, and both skill
  locations. Disposable Git fixtures cover unrelated dirty/staged files.
- A scenario matrix covers all twelve requested cases, including a synthetic
  3,000-line task and an indivisible change. Distinguish fixture verification
  from model behavioral evaluation; never infer runtime parity from policy text.
- Run existing stdlib unittest suite through the machine queue; no configured
  formatter/linter/build is present. Validate Python syntax, skill frontmatter,
  generated TOML/JSON, source/install equality and both deployment dry runs.
- Compare before/after config and model/effort snapshots. Verify new CLI sessions
  discover the installed instructions and skill where authentication permits.
- RAR has an allowlisted, sanitized inventory, SHA-256 manifest, restoration
  instructions, source provenance, successful integrity test and extracted-file
  comparison. Exclude credentials, sessions, caches and unrelated projects.
- Review full diff and publishing inventory, then publish only to the user's
  private repository. Record URL and backup path, size, count and integrity.

## Evidence and discoveries

- Full stdlib suite: 146 tests, 5 platform-specific skips, exit 0. The machine
  queue log ends with `Ran 146 tests in 31.598s` and `OK (skipped=5)`.
- Untouched baseline: 125 tests exposed four Windows queue fixture failures.
  Diagnostics proved Python backslash escapes corrupted marker paths. Correcting
  those fixtures also exposed their Windows workload pipe cleanup requirement.
- A rapid repeated deploy exposed backup-name collisions. A deterministic
  regression now proves both earlier and later backup contents survive.
- Both deployment dry runs and live deployments passed. Installed policies and
  skill bytes match source; all existing skill names and role models survive.
- Codex config and user memory settings retained their exact SHA-256 hashes.
  Claude settings excluding attribution retained the same canonical JSON hash.
- Claude Code 2.1.314 attribution: unset before deployment, Boolean false after.
  Codex CLI 0.166.0 uses shared instructions with no new attribution setting.
- The skill passed the installed Skill Creator validator. Python AST syntax and
  Git whitespace checks passed. No formatter/linter/build command exists here.
- Fresh sessions of both CLIs loaded the installed skill/policy paths and returned
  expected recommendations for all twelve cases: six independent groups versus
  one indivisible migration, supporting tests kept with behavior, existing staged
  work protected, no Git writes without permission and no push with commit-only
  authorization. All 23 complete example messages passed external grammar checks.
- Codex's read-only sandbox could not execute Python/rg in its child environment;
  its generated messages were validated externally. This was a recommendation
  exercise, not proof that every future Git operation will comply. No real
  application history or production behavior was exercised.
- Verified archive: `F:/Personal/AI-Engineering-Standards-2026-10-30-114811.rar`,
  380,669 bytes, 152 files; RAR integrity passed and all extracted hashes matched.
- The four implementation commits are published to the user's private
  `RaeXp917/ai-engineering-standards` repository. No push went upstream. The final
  reporting-only commit contains `docs/validation-report.md`, including exact
  paths, inventory, checks, limitations and realistic example messages.
