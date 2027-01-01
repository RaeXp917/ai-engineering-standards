Use an already installed and approved Perfetto helper for the selected task
(`heap_profile` or `record_android_trace`). The upstream workflow references
Perfetto v59.1. Acquiring a helper requires exact commit/checksum verification,
release-age review and the applicable dependency authorization before execution.
Inspect supported flags and external requirements first. On native Windows use
`python <approved-script> ...` when a script is not directly executable. All
commands use the selected serial, finite durations and execution deadlines.

Always pass `-n` to `record_android_trace`; without it, the script serves the
trace to a browser and blocks until the browser fetches it. Set `ANDROID_SERIAL=<serial>` for every helper invocation and preserve the selected target.

## Native C/C++ heap profile (heapprofd)

Docs: [Native heap profiler](https://perfetto.dev/docs/data-sources/native-heap-profiler).

```bash
./heap_profile -n YOUR_APP_PACKAGE_NAME -d 30000
```

`-i` sets the sampling interval in bytes (default 4096); lower it for finer
sampling. Without `-d`, `heap_profile` records until Ctrl-C. Ask the user to use
the app during the recording: if no allocation is sampled, the script exits with
a traceback ("no profile found"). Otherwise, the trace is `raw-trace` in the
directory the script prints.

## CPU callstack sampling (traced_perf)

Docs: [CPU profiling](https://perfetto.dev/docs/getting-started/cpu-profiling).

Copy `cpu_profile.pftxt` from
`$SKILL_ROOT/workflows/recording/references/example-configs/` to
`.output/android-profiler/cpu_profile.pftxt`, set the package name (and `frequency` or `duration_ms` if
needed), then record it:

```bash
./record_android_trace -c cpu_profile.pftxt -n -o .output/android-profiler/cpu.perfetto-trace
```

Don't use Perfetto's `cpu_profile` helper: it exits with "No profiles
generated." and leaves the trace in a temporary directory.

If native frames lack function names, set up the approved installed `trace_processor` per
`$SKILL_ROOT/references/perfetto/setup.md`, then symbolize the trace with
`trace_processor bundle --symbol-paths <dir> <trace> <out>.tar`, where `<dir>`
holds the unstripped `.so` files and `llvm-symbolizer` is on `PATH`. The output
is a TAR file that holds the trace and its symbols.

## Memory counters, older devices, and other configs

Docs: [Perfetto data sources](https://perfetto.dev/docs/data-sources/).

Write a Perfetto text config and record it:

```bash
./record_android_trace -c config.pftxt -n -o .output/android-profiler/trace.perfetto-trace
```

For memory counters (RSS, swap, low-memory kills), start from
`memory_counters.pftxt` in
`$SKILL_ROOT/workflows/recording/references/example-configs/`. Set
`duration_ms`; without it, the recording runs until Ctrl-C, even with `-n`. For
a quick system trace on older devices, pass `-t <duration>` and atrace
categories (for example, `-t 5s sched freq idle gfx view wm am`) instead of
`-c`.