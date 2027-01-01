Records traces, heap dumps, and other profiling data from a connected device or
emulator with `android profiler`. Use when the user wants a new recording of an
app or the whole device. Don't use for analyzing a file the user already has.

## 1. Set up

Use an already installed, approved Android CLI and the explicitly selected
device serial. Run the shared Android preflight first. If the CLI is absent,
report the prerequisite and follow the dependency authorization and pinning
policy before acquiring it. Confirm the installed flags through bounded help
commands. Keep SDK and CLI versions under the project's supply-chain policy.
Always pass `--device=<serial>` to commands that accept it.

## 2. Pick the command

Run `android profiler --help` and pick the command group that matches what the
user wants to record. Run `android reference <dir>` once into a temporary
directory, then read `<dir>/profiler_<group>.md` and
`<dir>/profiler_<group>_<command>.md` before running a command. If
`android reference` isn't available or a page is missing, use
`android profiler <group> <command> --help`. Use only the flags listed.

If no group and option records what the user asked for, follow
`$SKILL_ROOT/workflows/recording/references/perfetto.md`.

## 3. Record

- Follow the step order on the group reference page.
- For a fixed duration, pass `--duration` (or the command's duration option), plus its wait option to block until the recording is saved. Without blocking, `start` returns right away, and the recording is done when `android profiler session status --session=<id>` no longer shows `RECORDING`.
- For an action of unknown length, agree a maximum recording duration and cleanup deadline before starting. Use the finite duration option and a bounded status check. Ask the owner to perform the action, then use the exact owned session stop command and verify the saved output.
- Use the command's default options unless the user or app needs others (for example, `--type=perfetto` to record a heap dump from a profileable, non-debuggable app). If the reference page says the options used leave out data (such as field values), tell the user what is missing.
- Bound both recording duration and every waiting/status command. A waiting `start` (such as `systemtrace start --wait`) needs an execution deadline longer than the chosen finite recording duration.
- Ask the user before running a command that builds, installs, or changes their project.

## 4. Check the result

- Read both stdout and stderr. A warning (such as `Dropped ...` or `Can't disable ...`) means part of the request wasn't recorded even though the command succeeded. Tell the user, along with the fix the warning names.
- Use the path the command prints, and pass the output to analysis as saved. Don't unpack or rename it, even if it's a ZIP archive.
- If a command fails, check the reference pages for an option that meets the requirement in the error (for example, another `--type`). If the device is older than the command's minimum API level (API 31 for `systemtrace`), follow `$SKILL_ROOT/workflows/recording/references/perfetto.md` when it covers the data. Otherwise, tell the user what the app or device needs instead of working around it with `adb`.

## 5. Session cleanup

For an owned session started by this task, find its exact ID with `android profiler session list`. Run
the group's `stop` command (`android profiler <group> stop --session=<id>`, if
it has one) to save the recording, or
`android profiler session terminate --session=<id>` to discard it. Both restore
the device.