# Local trace processor setup

Local adaptation by ai-engineering-standards. The upstream bootstrap wrapper
has been reviewed and omitted. Its first execution downloads a binary and its
cached-file path bypasses revalidation on later invocations.

Use an already installed and approved `trace_processor` or `trace_processor_shell`.
Check its path, version and bounded `--help` output before selecting flags. The
reference SQL examples describe the upstream release's interface. Adapt to the
installed version's supported CLI and tables. Report a missing tool and apply
the standard dependency authorization, exact commit/checksum and release-age
review before acquiring one. No download occurs on skill load or deployment.

Use local trace files for the default workflow. Private traces, URLs and query
results stay local unless their transmission is explicitly authorized. Keep
query execution bounded and select only the rows required by the task.

For repeated queries, use a unique owned session only when the installed CLI
supports it. On Windows, start an owned helper with hidden-window and explicit
output redirection, then verify its readiness and process identity. Record its
stop procedure. Terminate only that owned helper when its applicable deadline
expires or the authorized analysis finishes. Never terminate another session or
user service. One-shot local analysis is sufficient when persistent sessions
are unnecessary.
