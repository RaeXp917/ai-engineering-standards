# Full-build report generation with the installed compiler

Local adaptation by ai-engineering-standards. Inspect installed AGP/R8 support
before generating a report. A compiler version change is a separate authorized
dependency change. The upstream temporary settings replacement, noninteractive
approval exception, settings backups and deletion commands are omitted.

1. Identify the selected module, minified variant and exact existing R8 version.
   Verify the report property or task in that version's documentation/source.
2. If supported, choose a fresh ignored `.output/r8/<run>/` directory and queue
   the selected minification task with an operation-specific deadline. The
   property used by versions that support keep-rule radius dumps is
   `-Dcom.android.tools.r8.dumpkeepradiustodirectory=<absolute-output-dir>`.
   Check incremental/caching behavior before opting into rerunning a build.
3. Inspect this invocation's outputs and compiler diagnostics. A missing report
   is an incomplete measurement. Preserve older outputs and project settings.
4. Convert the exact report using `scripts/convert_pb_to_json.py`, passing the
   explicit input file and output JSON under the fresh output directory.
5. Run `scripts/analyze.py` on that exact JSON file. Use the measured output for
   optimization scores and source-attributed rule impact.

When the installed toolchain lacks the needed capability or approved protobuf
runtime, report source-level findings with the missing prerequisite. Do not
invent scores or replace the compiler to manufacture a report.
