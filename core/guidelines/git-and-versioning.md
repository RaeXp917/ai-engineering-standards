# Git & Versioning

Read for git, commits, versioning, `.env`, deployment, and remote servers.

## Commit & push policy

**Configuration-only standing authorization:** for authorized changes in
https://github.com/RaeXp917/ai-engineering-standards, follow
[configuration management](configuration-management.md). The Lead commits,
pushes to `origin`, verifies the remote SHA and synchronizes installed clients
without separate Git approval. Minimal parsing/instruction checks replace the
full-suite gate for this scope. The general restrictions below apply elsewhere.

- **Git authorization is scoped.** Implementing a task or preferring atomic commits never grants permission to stage, commit, push, merge, rebase, tag, or rewrite history. Without Git-write authorization, prepare the commit plan and messages only. Explicit commit authorization does not grant push authorization. Follow the user's imperative and the project's policy; never change Git identity or authentication.
- **A direct commit or push request runs the full workflow.** See [Direct commit and push requests](#direct-commit-and-push-requests).
- **Agent worktrees are the one standing exception.** `agent/<task-slug>` branches and their worktrees, created by the Lead for a spawned agent, may be removed without asking once their changes are applied to the main checkout (uncommitted) and pass tests. Use `worktrees.py clean`: it removes only worktrees whose changes it verified are in the main checkout. Never remove other worktrees or touch other branches unasked. `worktrees.py list` shows leftovers.
- When the user asks to commit, run the relevant full suite unless it already passed for the current content or the user explicitly skips it (see [testing](testing.md)). Inspect the staged diff for unrelated work, secrets, PII, generated artifacts and uploads.
- **Never `git add -A` or `git add .`** — stage specific files by name.
- Keep commits small, reviewable, and scoped to one feature/fix. Don't mix refactors, formatting, dependency bumps, and feature work.
- Do not add model signatures, generated-by footers, AI co-author trailers or session links to commits or pull requests. Preserve genuine human co-authors. If a repository or organization mandates AI disclosure, report the conflict before proceeding rather than silently overriding it.

## Commit message specification

This guideline is the authoritative default for every role and client. A project's
explicit convention takes precedence; identify conflicts before preparing commits.
Use the `engineering-git-commits` skill when planning or preparing commits.

```text
category - Clear descriptive English subject
-Affected Module 1
-Affected Module 2

Detailed explanation of what changed and why.

Additional implementation details where useful.

Verification performed and any known limitations.

#TASK_ID[STATUS]
```

One or more affected-module lines are mandatory, immediately after the subject,
with no space after the leading hyphen. Name functional areas, not every file.
The body is required for nontrivial changes; a trivial change may end after its
module lines. Verification claims must describe checks actually performed and
their limits. A filename alone does not explain a change.

The final task line is optional. Include it only when both the actual task ID and
status were supplied or established by the project's tracker. Copy them exactly;
never infer completion or invent an ID. A missing task reference is valid.

Allowed categories:

| Category | Meaning |
| --- | --- |
| `build` | Build configuration, dependencies or build-system changes |
| `style` | Formatting and purely stylistic code changes |
| `doc` | Documentation or comments |
| `feat` | New functionality |
| `impl` | Small straightforward implementation changes |
| `fix` | Bug fixes |
| `perf` | Performance improvements |
| `refactor` | Internal restructuring without intended behavior change |
| `revert` | Reverting an earlier change |
| `cicd` | CI/CD pipeline changes |
| `test` | Test additions or modifications |

Use comma-separated categories only for a logically indivisible unit, for example
`fix,test - Preserve cart contents when payment times out`. Never combine unrelated
changes to justify multiple categories or invent categories without a project rule.

Write subjects and bodies in natural English for a future developer. Explain the
actual problem or requirement, corrected behavior, important modules, non-obvious
approach, trade-offs and truthful validation. Avoid vague subjects such as
"Fix bug", "Update files", "Final fix", "Hopefully fixed", or a lone filename.
No arbitrary subject-length limit should remove useful meaning. Grammar checks
cannot prove English quality, meaningful modules, cohesion or truthful evidence;
review those against the actual diff.

## Atomic commit workflow

Plan likely commit boundaries during implementation planning. Group by coherent
behavior and verification boundaries, not line counts, layers or a target count.
A 3,000-line task may need several commits; a large indivisible contract change
may need one. Explain any indivisible dependency group. Never invent extra commits
to increase the count or split essential regression tests from their fix.

Each group should solve one identifiable problem, include its supporting tests
and documentation, preserve a valid intermediate state where practical, and be
reviewable and reasonably revertible without unrelated functionality. Keep
formatting, cleanup and refactors separate unless required by that unit.

Before any authorized staging or commit:

1. Inspect `git status --short --branch`, the current branch and worktree, staged
   and unstaged diffs, untracked files and applicable project policies.
2. Distinguish the user's and other developers' work from this task. Propose a
   dependency-ordered group list with purpose, exact paths or hunks, tests and
   intended messages. Prefer completing and verifying each group incrementally.
3. Stage only explicitly reviewed paths or selected patches. Never absorb someone
   else's unfinished work. If unrelated work is already staged, stop and agree
   safe index handling; do not silently unstage, stash, restore or discard it.
4. Inspect `git diff --cached --check` and the complete staged diff, including
   staged paths and generated or sensitive artifacts. Confirm it matches the
   intended unit. Run `python ~/.agent-workflows/bin/redact.py check --staged`
   (use `python3` on POSIX). Stop on findings (1) or incomplete inspection (2).
   Review flagged paths and lines privately without echoing values. A clean
   scan does not replace manual review. Then validate the message and its evidence.
5. Commit only with explicit authorization. After each commit inspect status
   again; push only to the authorized destination with separate push permission.

Do not amend or rewrite shared history to improve message formatting.

## Direct commit and push requests

A direct imperative such as `commit`, `commit everything`, `push`, `git push`,
`push the changes` or `commit and push` (alone or ending a task message, e.g.
"git push when you finish") is explicit Git-write authorization for the whole
workflow below, in any repository. Never run only the literal command over
uncommitted work. A question ("should we push?") is still not authorization.

1. **Inspect.** `git status --short --branch`, `git diff`, `git diff --cached`,
   untracked files, current and tracking branch, recent `git log`, and
   `git reflog` where useful. Understand what changed and why; separate this
   task's changes from unrelated or pre-existing work. Never invent timestamps
   or provenance that Git does not record.
2. **Plan atomic commits** per the [atomic commit workflow](#atomic-commit-workflow),
   in dependency order, each with its tests and supporting changes.
3. **Commit** each group: stage only its paths or hunks, review the staged diff,
   write the message per the [specification](#commit-message-specification) and
   validate it. Do not ask for per-commit approval. Ask only on a genuine blocker:
   ambiguous unrelated changes, a conflicting project rule, already-staged foreign
   work, or a destructive or history-rewriting step.
4. **Push** only when the request includes push: to the configured upstream of the
   current branch, never forced. Confirm success and verify the remote branch SHA
   equals local `HEAD`. A commit-only request stops before pushing.
5. **Report** the created commits, push result with remote SHA, and any changes
   left uncommitted with the reason.

With nothing to commit, say so and push existing unpushed commits when push was
requested. The test-suite and secret/PII checks above still apply before pushing.

## New projects

- Before non-trivial work in a folder without git, initialize git, create/verify `.gitignore`, and get a buildable baseline ready for an initial commit. Don't leave significant code with no version history. (The commit itself still waits for the user unless they've said to commit.)

## `.env` & secrets

- Every project that uses `.env` ships a `.env.example` with placeholder values and a comment per variable. Mirror every `.env` change into it (structure, order, comments). Never put real secrets in the example.
- **Never commit a real `.env`.** If one is tracked, report the exposure and propose removing it from tracking and rotating affected credentials. Obtain the required Git authorization before changing the index or rewriting history; never silently rewrite shared history.
- Add upload/storage/runtime-data directories and log files to `.gitignore` **before** the first commit. Never commit user-generated content.
- For any gitignored sensitive file, also commit a safe `.example`/template plus short setup notes (which file to copy, what to fill, where to get values).

## Versioning

- Follow the project's release process and canonical version source (for example, the root `package.json` for a Node project). Other files derive their version from it; use an existing synchronization script when appropriate.
- Do not increment application versions, create release changelogs or tags during ordinary development. Do so only for an explicitly requested release or when the project's explicit workflow requires it.
- Preserve existing version display conventions; do not add UI solely for this policy.

## Deployment

- **Never deploy automatically.** Deploy only on an explicit instruction ("deploy", "deploy now", "proceed with deploy") in the same conversation. Don't infer deployment from commit / push / build / "next steps". Otherwise stop at "ready to deploy".
- Before pushing to a shared branch, run the test suite if tests exist; never push failing tests.

## Remote server safety

- Never delete or modify files, configs, services, or data on a remote server without an explicit command from the user.
- Always back up before modifying remote state — nginx configs, PM2 configs, SSL certs, app directories, database dumps, system configs — into a timestamped directory (e.g. `/opt/backups/YYYY-MM-DD_HH-MM-SS/`).

## Confidential files

- Never commit confidential documents (audit/pentest reports, internal or client-facing docs, anything marked Internal/Confidential/Private). Gitignore or exclude them and share via secure channels.
