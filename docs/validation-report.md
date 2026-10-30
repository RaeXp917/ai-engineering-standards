# Configuration management

The sole configuration source and recovery history is
https://github.com/RaeXp917/ai-engineering-standards.

Authorized changes to our agents, skills, guidelines or configuration include
updating this checkout, coherent English commits, an origin push to the tracked
branch, remote SHA verification and synchronization of both installed clients.
For a branch tracking origin/main, use git push origin HEAD:main.

Local archive creation and configuration snapshots are disabled. The obsolete
archive tool and its tests have been removed. Required legal notices remain.

Validation is limited to modified file parsing, expected installed instruction
content and successful Git publication. Existing agents, architecture, model
routing, authentication and unrelated settings are preserved. Extensive suites
or unrelated audits are not part of ordinary configuration maintenance.

See [configuration management](../core/guidelines/configuration-management.md)
for the standing workflow and [engineering standards](engineering-standards.md)
for the shared commit and coding rules.
