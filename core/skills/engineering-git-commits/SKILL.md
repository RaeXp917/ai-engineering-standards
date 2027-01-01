---
name: engineering-git-commits
description: Plan coherent atomic commits, review staging scope, and draft or validate descriptive English commit messages. Use for commit preparation, commit-boundary planning, and whenever the user directly asks to commit or push (`commit`, `push`, `git push`, `commit and push`); never infer Git-write or push authorization from anything else.
---

# Engineering Git commits

Load the active global `guidelines/git-and-versioning.md` linked from the session's
global instructions. In a source checkout its path is
`core/guidelines/git-and-versioning.md`. That file is the authoritative message
specification and authorization/atomicity workflow. Do not maintain another copy.
If the policy cannot be located, report the missing path instead of guessing it.

Inspect branch/worktree, staged and unstaged diffs, untracked files and local
project rules. Distinguish task changes from existing work. Propose a
dependency-ordered list of coherent groups: purpose, paths or hunks, necessary
tests, intermediate-state limits and complete intended message. Explain large
indivisible groups; do not target a commit count. Keep essential tests with fixes.

For our private configuration repository, apply the standing authorization in the
global configuration-management guideline: an authorized configuration change
includes coherent commits, an origin push, remote SHA verification and deployment.
A direct commit or push request is Git-write authorization in any repository:
follow the guideline's "Direct commit and push requests" workflow end to end.
Outside those cases, without Git-write authorization, return the plan/messages
only; commit permission does not authorize push. Never silently absorb or unstage unrelated staged work.
For authorized staging, use explicit paths or reviewed patches and inspect the
complete staged diff before committing. Run the Git guideline's read-only
`redact.py check --staged` gate before each commit. Stop on any nonzero exit.
Follow the guideline's remaining checks.

Validate each message with the bundled read-only helper:

```text
python <skill-dir>/scripts/validate_message.py <message-file> --policy <active-git-guideline> --nontrivial
```

Omit `--nontrivial` only for a genuinely trivial change. If a tracker-established
reference is included, pass its exact `--task-id` and `--task-status`. The helper
reads allowed categories from the authoritative guideline and never stages,
commits, installs hooks or pushes. Review English quality, meaningful functional
modules, cohesion, actual task provenance, unwanted attribution and validation
truthfulness against the diff yourself; syntax alone cannot establish them.
