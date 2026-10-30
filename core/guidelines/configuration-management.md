# Configuration management

The sole source of truth for our agents, shared skills, guidelines and client
configuration is https://github.com/RaeXp917/ai-engineering-standards. Use its local
checkout and keep its only remote, `origin`, pointed at this private repository.
Preserve required license and copyright notices.

## Upstream fork base

This repository is a fork of https://github.com/GeorgeGento/agentic-coding-kit.
The README's **Upstream** section records the upstream commit we last forked or
synced from (full SHA and commit message). Always keep it current: when upstream
changes are merged in, update that section to the new upstream commit in the same
change. To see what upstream changed since then, compare upstream `main` against
the recorded SHA. Do not add upstream as a deploy source; `origin` stays the only
source of truth.

When the user authorizes a configuration change, the Lead has standing permission
to complete its Git and deployment workflow without another commit/push prompt:

1. Update the canonical source here, preserving unrelated local work and settings.
   Keep existing agents, roles, architecture, model/effort routing and credentials.
2. Validate modified configuration parsing and the expected instruction/skill
   content. Use the existing deployer for both installed clients; compare relevant
   installed guidance with source. Do not run extensive suites or unrelated audits
   for ordinary configuration maintenance.
3. Review and stage only task paths/hunks. Make small, coherent English commits
   using the shared Git message convention, with truthful validation evidence.
4. Push to `origin` on the branch tracked for this work. For a local branch tracking
   `origin/main`, use `git push origin HEAD:main`; use the corresponding tracked
   destination for another branch. Never force-push or rewrite history by default.
5. Verify that the remote branch commit SHA equals local `HEAD`. Report an actual
   push/authentication/conflict failure; do not claim completion or create an
   archive as a fallback.

Use GitHub history for configuration recovery. Do not create RAR/ZIP archives,
local configuration snapshots or backup directories. Deployment replaces only
managed files and skill entries; it preserves unrelated settings and skills.
Do not capture credentials, authentication state, sessions or private app source.

This standing authorization does not cover application repositories, unrelated
changes, release tags, or publishing credentials. Normal Git authorization and
project validation policies continue to apply outside this configuration scope.

Final reports contain only changed files, deleted archives, commit SHA, push
status and actual blockers.
