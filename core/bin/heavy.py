#!/usr/bin/env python3
"""Machine-wide queue for heavy commands (test runners, builds, type-checks).

Limits how many heavy commands run at once across all AI-agent sessions so the
PC does not freeze. Cheap commands are never queued. Python stdlib only.

Usage:
    python heavy.py run --shell bash|powershell|sh -- "<command string>"
    python heavy.py run --raw --shell bash -- "<command>"   # raw output, no summary
    python heavy.py run --shell powershell --from-env   # command in $env:AW_HEAVY_CMD
                                        # (runs in PowerShell 7 `pwsh`, required; UTF-8 I/O)
    python heavy.py status
    python heavy.py hook            # Claude Code PreToolUse hook (JSON on stdin)
    python heavy.py wrap bash|powershell   # command on stdin -> wrapped (or nothing)

Environment:
    AW_HEAVY_SLOTS     concurrent heavy commands (default 2)
    AW_HEAVY_MAX_WAIT  seconds to wait for a slot before exit 75 (default 480,
                       must stay under the Claude Code 10-minute tool timeout)
    AW_HEAVY_<OP>_SECONDS  execution deadline for GRADLE, BUILD, TEST, CHECK or SHELL (0 disables)
    AW_HEAVY_DIR       lock directory (default ~/.agent-workflows/heavy)
    AW_HEAVY_HELD      set to 1 in the child; nested `run` skips the queue
    AW_HEAVY_GRADLE_DAEMON  set to 0 for a one-shot Gradle in every queued build
    AW_HEAVY_CMD       command for `--from-env` (avoids PowerShell 5.1 mangling
                       embedded double quotes when passing args to native exes)
    HEAVY_RAW          set to 1 to print raw output instead of a summary
    AW_HEAVY_LOG_DIR   full-output logs (default ~/.agent-workflows/logs/<project>/)
    AW_SETTINGS        user settings (default ~/.agent-memory/settings.toml);
                       `heavy_log_keep` = logs kept per project (default 20)

Output: the command's full output goes to a log file and a structured summary
(heavy_parsers.py) is printed instead: one line on success, the failures with
file:line otherwise. The exit code is always the command's own. Nested calls
(AW_HEAVY_HELD=1) skip summarization so the outer call summarizes once.
Both streams are masked before display or storage, even with raw formatting.

A slot is `<dir>/slot-<i>.lock`. A POSIX workload supervisor or a Windows Job
owns the foreground execution. Queue waits and execution deadlines are separate.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import random
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import threading
import hashlib
import io
import math
import select
import tomllib
import uuid
from pathlib import Path
from typing import BinaryIO

import redact

IS_WINDOWS = os.name == "nt"
if IS_WINDOWS:
    import msvcrt
    from ctypes import wintypes
else:
    import fcntl

# --- configuration -----------------------------------------------------------
ENV_SLOTS = "AW_HEAVY_SLOTS"
ENV_MAX_WAIT = "AW_HEAVY_MAX_WAIT"
ENV_DIR = "AW_HEAVY_DIR"
ENV_HELD = "AW_HEAVY_HELD"
ENV_GRADLE_DAEMON = "AW_HEAVY_GRADLE_DAEMON"
ENV_CMD = "AW_HEAVY_CMD"
ENV_BASH_CMD = "AW_HEAVY_BASH_CMD"
ENV_RAW = "HEAVY_RAW"
ENV_NONINTERACTIVE = "AW_HEAVY_NONINTERACTIVE"
ENV_LOG_DIR = "AW_HEAVY_LOG_DIR"
ENV_SETTINGS = "AW_SETTINGS"
DEFAULT_SLOTS = 2
DEFAULT_MAX_WAIT_SECONDS = 480
DEFAULT_DIR = Path.home() / ".agent-workflows" / "heavy"
DEFAULT_LOG_DIR = Path.home() / ".agent-workflows" / "logs"
# Outside DEFAULT_DIR, which is a writable root of the Codex sandbox.
GRADLE_DAEMON_DIR = Path.home() / ".agent-workflows" / "gradle"
GRADLE_DAEMON_IDLE_MS = 10 * 60 * 1000
DEFAULT_SETTINGS = Path.home() / ".agent-memory" / "settings.toml"
DEFAULT_LOG_KEEP = 20
PROJECT_HASH_CHARS = 8
POLL_INTERVAL_SECONDS = 1.0
POLL_JITTER_SECONDS = 0.25
NICE_INCREMENT = 10
CHILD_POLL_SECONDS = 0.05
TERMINATE_GRACE_SECONDS = 1.0
KILL_SETTLE_SECONDS = 3.0
PIPE_DRAIN_SECONDS = 0.75
PROGRESS_REPORT_SECONDS = 15
EXIT_CANCELLED = 130
PR_SET_CHILD_SUBREAPER = 36
EXIT_QUEUE_BUSY = 75
EXIT_USAGE = 2
EXIT_SHELL_MISSING = 127
EXIT_EXECUTION_TIMEOUT = 124
EXIT_OWNERSHIP_UNAVAILABLE = 76
EXIT_INPUT_REQUIRED = 77
HOOK_TIMEOUT_MS = 600_000
WRAPPER_MARKER = "heavy.py"
# Exit codes produced by the queue itself: its own messages are shown raw.
QUEUE_EXIT_CODES = (EXIT_QUEUE_BUSY, EXIT_SHELL_MISSING, EXIT_CANCELLED)
HOOK_TOOLS = ("Bash", "PowerShell")
# Characters PowerShell treats as a single quote: ' and the typographic ‘ ’ ‚ ‛.
POWERSHELL_SINGLE_QUOTES = re.compile("['\u2018\u2019\u201a\u201b]")
PWSH = "pwsh"
PWSH_MISSING = (
    "PowerShell 7 (pwsh) is required for --shell powershell and was not found on PATH. "
    "Windows PowerShell 5.1 is not used as a fallback: it reads and writes BOM-less UTF-8 "
    "files as ANSI and replaces non-ASCII text (e.g. Greek) with '?'. Install PowerShell 7 "
    "(Windows: `winget install --id Microsoft.PowerShell`), or run the command with --shell bash."
)
# Runs before every queued PowerShell command, on its own line so the command's exit code
# and `$?` are untouched. pwsh otherwise writes its output, and decodes native output, in the
# console's OEM code page (e.g. ibm437), so Greek reached the log as `?`.
POWERSHELL_UTF8_PRELUDE = (
    "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    "$OutputEncoding = [Console]::OutputEncoding\n"
)

# --- heavy command classification --------------------------------------------
PACKAGE_MANAGERS = frozenset({"npm", "pnpm", "yarn", "bun"})
HEAVY_SCRIPTS = ("test", "t", "build", "lint", "e2e", "typecheck", "check")
DEV_SCRIPTS = ("dev", "start", "serve", "storybook", "watch")
HEAVY_TOOLS = frozenset(
    {"jest", "vitest", "tsc", "eslint", "pytest", "mvn", "gradle", "gradlew", "make"}
)
HEAVY_SUBCOMMANDS = {
    "ng": frozenset({"build", "test", "e2e", "lint"}),
    "nx": frozenset({"build", "test", "lint", "run-many", "affected"}),
    "playwright": frozenset({"test"}),
    "maestro": frozenset({"test"}),
    "docker": frozenset({"build"}),  # `docker compose build` handled in _is_heavy_tokens
    "cargo": frozenset({"build", "test", "clippy"}),
    "go": frozenset({"build", "test"}),
    "dotnet": frozenset({"build", "test"}),
}
DEV_SERVER_COMMANDS = {
    "ng": frozenset({"serve"}),
    "next": frozenset({"dev"}),
    "nodemon": None,  # any use
    "vite": frozenset({"dev"}),
}
EXECUTION_SECONDS = {"gradle": 45 * 60, "build": 30 * 60, "test": 20 * 60,
                     "check": 15 * 60, "shell": 15 * 60}
PYTHON_NAMES = frozenset({"python", "python3", "py"})
WATCH_FLAGS = frozenset({"--watch", "-w", "--watchAll"})
EXEC_PREFIXES = frozenset({"npx", "bunx"})
EXEC_SUBCOMMAND_PREFIXES = {"pnpm": ("exec", "dlx"), "yarn": ("exec", "dlx")}
SEGMENT_SEPARATORS = ("&&", "||", ";", "|", "\n")
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
EXECUTABLE_SUFFIXES = (".exe", ".cmd", ".bat", ".ps1")


def _split_segments(command: str) -> list[str]:
    """Split on &&, ||, ;, | and newlines, ignoring separators inside quotes."""
    segments: list[str] = []
    current: list[str] = []
    quote = ""
    i = 0
    while i < len(command):
        char = command[i]
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        else:
            sep = next((s for s in SEGMENT_SEPARATORS if command.startswith(s, i)), None)
            if sep:
                segments.append("".join(current))
                current = []
                i += len(sep)
                continue
        current.append(char)
        i += 1
    segments.append("".join(current))
    return [s.strip() for s in segments if s.strip()]


def _tokenize(segment: str) -> list[str]:
    try:
        return shlex.split(segment)
    except ValueError:  # unbalanced quote: best effort
        return segment.split()


def _command_name(token: str) -> str:
    name = token.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for suffix in EXECUTABLE_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def _strip_prefixes(tokens: list[str]) -> list[str]:
    """Drop leading env assignments and npx/pnpm exec style launchers."""
    while tokens and ENV_ASSIGNMENT.match(tokens[0]):
        tokens = tokens[1:]
    if not tokens:
        return tokens
    name = _command_name(tokens[0])
    if name in EXEC_PREFIXES:
        tokens = tokens[1:]
        while tokens and tokens[0].startswith("-"):
            tokens = tokens[1:]
    elif len(tokens) > 1 and tokens[1] in EXEC_SUBCOMMAND_PREFIXES.get(name, ()):
        tokens = tokens[2:]
    return tokens


def _script_matches(script: str, names: tuple[str, ...]) -> bool:
    return any(script == n or script.startswith(n + ":") for n in names)


def _is_dev_server(name: str, args: list[str]) -> bool:
    if name in PACKAGE_MANAGERS:
        rest = args[1:] if args[:1] == ["run"] else args
        return bool(rest) and _script_matches(rest[0], DEV_SCRIPTS)
    if name == "docker":
        return args[:2] == ["compose", "up"]
    if name == "vite":
        return not args or args[0] == "dev"
    if name in DEV_SERVER_COMMANDS:
        subs = DEV_SERVER_COMMANDS[name]
        return subs is None or args[:1] != [] and args[0] in subs
    return False


def _is_heavy_tokens(tokens: list[str]) -> bool:
    if not tokens:
        return False
    name, args = _command_name(tokens[0]), tokens[1:]
    if any(a in WATCH_FLAGS for a in args) or _is_dev_server(name, args):
        return False
    if name in PACKAGE_MANAGERS:
        rest = args[1:] if args[:1] == ["run"] else args
        return bool(rest) and _script_matches(rest[0], HEAVY_SCRIPTS)
    if name in HEAVY_TOOLS:
        return True
    if name in PYTHON_NAMES:
        return args[:2] in (["-m", "pytest"], ["-m", "unittest"])
    if name == "docker" and args[:1] == ["compose"]:
        args = args[1:]
    if name in HEAVY_SUBCOMMANDS:
        return bool(args) and args[0] in HEAVY_SUBCOMMANDS[name]
    return False


def is_heavy(command: str) -> bool:
    """Return True if any segment of `command` starts a heavy process.

    Matches only on command position, so `git commit -m "npm test"` is cheap.
    Watch-mode flags and dev servers are never heavy (they never finish).

    Example:
        >>> is_heavy("cd app && npm run lint")
        True
        >>> is_heavy("grep -r jest src")
        False
    """
    for segment in _split_segments(command):
        tokens = _strip_prefixes(_tokenize(segment.replace(".\\gradlew", "./gradlew").removeprefix("& ")))
        if _is_heavy_tokens(tokens):
            return True
        # `yarn jest` style: bare yarn forwards to a local binary
        if tokens and _command_name(tokens[0]) == "yarn" and _is_heavy_tokens(tokens[1:]):
            return True
    return False


def operation_for(command: str) -> str:
    operation = "shell"
    for segment in _split_segments(command):
        tokens = _strip_prefixes(_tokenize(segment.removeprefix("& ")))
        if not _is_heavy_tokens(tokens):
            continue
        name, args = _command_name(tokens[0]), tokens[1:]
        if name in {"gradle", "gradlew"}:
            return "gradle"
        if name in {"make", "mvn", "docker"} or "build" in args:
            operation = "build"
        elif operation != "build" and (name in {"pytest", "jest", "vitest", "playwright", "maestro"}
                or set(args) & {"test", "unittest", "pytest", "e2e", "t"}):
            operation = "test"
        elif operation == "shell":
            operation = "check"
    return operation


def execution_timeout(operation: str) -> float:
    key = f"AW_HEAVY_{operation.upper()}_SECONDS"
    value = float(os.environ.get(key, EXECUTION_SECONDS[operation]))
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{key} must be a nonnegative finite duration")
    return value


def queue_timeout() -> float:
    value = float(os.environ.get(ENV_MAX_WAIT, DEFAULT_MAX_WAIT_SECONDS))
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{ENV_MAX_WAIT} must be a nonnegative finite duration")
    return value


def retained_pipe_risk(command: str) -> bool:
    """Recognize detached PowerShell launches with the caller's pipe/console handles."""
    for segment in _split_segments(command):
        # Preserve quoted child arguments such as '-Wait' as data. PowerShell
        # interprets only the unquoted parameter token as its own switch.
        try:
            tokens = shlex.split(segment.removeprefix("& "), posix=False)
        except ValueError:
            continue
        if not tokens or _command_name(tokens[0]) not in {"start-process", "saps", "start"}:
            continue
        flags = {arg.lower().split(":", 1)[0] for arg in tokens[1:] if arg.startswith("-")}
        inherits = any(flag.startswith("-redirectstandard") for flag in flags) or "-nonewwindow" in flags
        wait = any(arg.lower() in {"-wait", "-wait:$true"} for arg in tokens[1:])
        if inherits and not wait:
            return True
    return False


def service_command(command: str) -> bool:
    for segment in _split_segments(command):
        tokens = _strip_prefixes(_tokenize(segment.removeprefix("& ")))
        if not tokens:
            continue
        name, args = _command_name(tokens[0]), tokens[1:]
        if name in {"adb", "emulator"} or name in {"gradle", "gradlew"} and "--daemon" in args:
            return True
    return False


def gradle_registry(index: int) -> Path | None:
    """The daemon registry private to a held slot, or None when the build must run one-shot.

    A daemon makes a routine Android build about three times faster. The slot lock leaves it one
    user at a time, so the queue owns it: a deadline or cancellation ends it with the build.
    A sandboxed Codex command must neither reach a daemon outside its sandbox nor leave one behind
    for others, and an unidentified caller could be one. On POSIX the queue ends every descendant.
    """
    if not IS_WINDOWS or os.environ.get(ENV_GRADLE_DAEMON) == "0":
        return None
    try:
        from watchdog import client_process
    except ImportError:
        return None  # compatible with previous installs during deployment
    caller = client_process("heavy")
    if caller is None or caller not in (client_process("claude-code"), client_process("opencode")):
        return None
    registry = GRADLE_DAEMON_DIR / f"slot-{index}"
    return None if " " in str(registry) else registry  # GRADLE_OPTS is split on spaces


class Execution:
    """Progress observed from the owned foreground command's actual output."""

    def __init__(self, directory: Path, command: str):
        self.command = command
        self.operation = operation_for(command)
        self.seconds = execution_timeout(self.operation)
        self.id = uuid.uuid4().hex
        self.observed = directory == DEFAULT_DIR
        self.started = None
        self.progress = time.monotonic()
        self.last_chunk = None
        self.info = None
        self.ended = None
        self.abort_state = None
        self.gradle_registry = None

    def report(self, state: str, queue_limit: float | None = None, *, operation: str | None = None) -> None:
        if self.observed:
            try:
                import watchdog
            except ImportError:
                return  # compatible with previous installs during deployment
            failures = watchdog.emit("heavy", os.getcwd(), self.id, "queue", operation or self.operation,
                                     state, command=self.command, queue_limit=queue_limit)
            if failures >= watchdog.REPEAT_LIMIT:
                print(f"[heavy] this command failed {failures} times in a row. Stop retrying: diagnose the "
                      "cause or report the blocker.", file=sys.stderr)

    def output(self, data: bytes) -> None:
        if data.strip() and data != self.last_chunk:
            self.last_chunk = data
            self.progress = time.monotonic()

    def status(self) -> None:
        if self.info is not None:
            now = time.monotonic()
            data = {"pid": os.getpid(), "started": time.time() - (now - self.started),
                    "elapsed": round(now - self.started, 1), "progress_age": round(now - self.progress, 1),
                    "operation": self.operation, "timeout": self.seconds}
            temp = self.info.with_suffix(".tmp")
            try:
                temp.write_text(json.dumps(data), encoding="utf-8")
                temp.replace(self.info)
            except OSError:
                pass  # slot ownership depends on the lock, not the status display


class CapturedPipe(io.RawIOBase):
    """Read available bytes, even when a detached descendant keeps a pipe open."""

    def __init__(self, source: BinaryIO, execution: Execution):
        self.source = source
        self.execution = execution

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        fd = self.source.fileno()
        while self.execution.ended is None or time.monotonic() < self.execution.ended + PIPE_DRAIN_SECONDS:
            if IS_WINDOWS:
                available = wintypes.DWORD()
                if not ctypes.windll.kernel32.PeekNamedPipe(wintypes.HANDLE(msvcrt.get_osfhandle(fd)),
                        None, 0, None, ctypes.byref(available), None):
                    return 0
                if not available.value:
                    time.sleep(CHILD_POLL_SECONDS)
                    continue
                size = min(len(buffer), available.value)
            else:
                if not select.select([fd], [], [], CHILD_POLL_SECONDS)[0]:
                    continue
                size = len(buffer)
            data = os.read(fd, size)
            buffer[:len(data)] = data
            if data:
                self.execution.output(data)
            return len(data)
        return 0


# --- slots --------------------------------------------------------------------
def _slot_count() -> int:
    return max(1, int(os.environ.get(ENV_SLOTS, DEFAULT_SLOTS)))


def _heavy_dir() -> Path:
    path = Path(os.environ.get(ENV_DIR) or DEFAULT_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _try_lock(handle: BinaryIO) -> bool:
    """Take an exclusive non-blocking OS lock on the file's first byte."""
    try:
        if IS_WINDOWS:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(handle: BinaryIO) -> None:
    if IS_WINDOWS:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _try_acquire(directory: Path, index: int) -> BinaryIO | None:
    handle = open(directory / f"slot-{index}.lock", "a+b")
    if _try_lock(handle):
        return handle
    handle.close()
    return None


def acquire_slot(directory: Path, slots: int, max_wait: float,
                 cancelled: threading.Event | None = None) -> tuple[BinaryIO, int] | None:
    """Poll for a free slot; return (lock handle, slot index) or None on timeout."""
    deadline = time.monotonic() + max_wait
    announced = False
    while True:
        if cancelled is not None and cancelled.is_set():
            return None
        for index in range(slots):
            handle = _try_acquire(directory, index)
            if handle:
                return handle, index
        if time.monotonic() >= deadline:
            return None
        if not announced:
            print(f"[heavy] waiting for a slot (all {slots} busy)...", file=sys.stderr, flush=True)
            announced = True
        delay = POLL_INTERVAL_SECONDS + random.uniform(0, POLL_JITTER_SECONDS)
        if cancelled is None:
            time.sleep(delay)
        else:
            cancelled.wait(delay)


# --- run ----------------------------------------------------------------------
def _windows_bash() -> str:
    """Prefer Git Bash: a bare `bash` on Windows is often WSL's System32 launcher."""
    found = shutil.which("bash")
    if found and "system32" not in found.lower():
        return found
    git_bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
    return str(git_bash) if git_bash.exists() else found or "bash"


def _shell_argv(shell: str, command: str) -> tuple[list[str], dict[str, str]]:
    """Shell argv plus any extra env vars the shell needs to receive `command` intact."""
    if shell == "bash" and IS_WINDOWS:
        # list2cmdline and MSYS argv parsing disagree on backslashes (C:\\x -> C:\x),
        # so hand the command over in the environment instead of on the command line.
        script = f'set -- "${ENV_BASH_CMD}"; unset {ENV_BASH_CMD}; eval "$1"'
        return [_windows_bash(), "-c", script], {ENV_BASH_CMD: command}
    if shell == "powershell":
        # Only PowerShell 7, the edition the agents' PowerShell tools run (run_heavy refuses
        # to start without it): Windows PowerShell 5.1 reads BOM-less UTF-8 as ANSI and writes
        # Set-Content/Add-Content as ANSI, so a queued Greek edit became `?`.
        exe = shutil.which(PWSH) or PWSH
        # -EncodedCommand sidesteps Windows command-line quoting entirely. -OutputFormat Text
        # keeps stderr plain text instead of CLIXML (which escapes line breaks as _x000D__x000A_).
        encoded = base64.b64encode((POWERSHELL_UTF8_PRELUDE + command).encode("utf-16-le"))
        return [exe, "-NoProfile", "-OutputFormat", "Text",
                "-EncodedCommand", encoded.decode("ascii")], {}
    return [shell, "-c", command], {}


def _spawn_controlled(action: str, shell: str, command: str,
                      out: BinaryIO | None = None) -> tuple[subprocess.Popen, int]:
    """Start a helper with a private pipe, leaving command stdin untouched. POSIX only."""
    read_fd, write_fd = os.pipe()
    env = dict(os.environ, **{ENV_CMD: command})
    try:
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), action, shell, str(read_fd)],
            env=env, pass_fds=(read_fd,), start_new_session=True,
            **_output_kwargs(out))
        return child, write_fd
    except BaseException:
        os.close(write_fd)
        raise
    finally:
        os.close(read_fd)


def _finish_posix_group(child: subprocess.Popen) -> None:
    """Stop remaining descendants, then keep the slot until their group exits."""
    deadline = time.monotonic() + TERMINATE_GRACE_SECONDS
    group_alive = True
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        group_alive = False
    while True:
        # On Linux the supervisor adopts orphaned descendants. Reap only after
        # Popen collected its own child, preserving the command's exit code.
        if child.poll() is not None:
            try:
                while os.waitpid(-1, os.WNOHANG)[0]:
                    pass
            except ChildProcessError:
                pass
        adopted = []
        if sys.platform.startswith("linux") and child.poll() is not None:
            # Orphans that called setsid() escape the original process group,
            # but still become our children after their ancestor is stopped.
            children_file = Path(f"/proc/{os.getpid()}/task/{os.getpid()}/children")
            adopted = [int(pid) for pid in children_file.read_text().split()]
            for pid in adopted:
                try:
                    os.kill(pid, signal.SIGKILL if time.monotonic() >= deadline else signal.SIGTERM)
                except ProcessLookupError:
                    pass
        if group_alive:
            try:
                os.killpg(child.pid, signal.SIGKILL if time.monotonic() >= deadline else 0)
            except ProcessLookupError:
                group_alive = False
        if not group_alive and not adopted:
            child.wait()
            return
        if time.monotonic() >= deadline + KILL_SETTLE_SECONDS:
            print("[heavy] some owned processes did not settle after cancellation; inspect the workload.",
                  file=sys.stderr)
            return
        time.sleep(CHILD_POLL_SECONDS)


def _output_kwargs(out: BinaryIO | None) -> dict:
    """Popen kwargs sending stdout+stderr to `out`, or inheriting them when None."""
    return {"stdout": out, "stderr": subprocess.STDOUT} if out is not None else {}


def _run_child(shell: str, command: str, cancelled: threading.Event | None = None,
               lock: BinaryIO | None = None, out: BinaryIO | None = None,
               execution: Execution | None = None) -> int:
    env = {k: v for k, v in os.environ.items() if k != ENV_CMD}
    env[ENV_HELD] = "1"
    noninteractive = env.get(ENV_NONINTERACTIVE) == "1"
    nested = execution is None
    execution = execution or Execution(Path(), command)
    if cancelled is not None and cancelled.is_set():
        execution.abort_state = "CANCELLED"
        return EXIT_CANCELLED
    if not nested and service_command(command):
        print("[heavy] device or persistent daemon command needs its own execution outside the build queue.",
              file=sys.stderr)
        return EXIT_OWNERSHIP_UNAVAILABLE
    if noninteractive and any(_command_name(tokens[0]) in {"read-host", "pause"}
                              for segment in _split_segments(command) if (tokens := _tokenize(segment))):
        print("[heavy] interactive input required before execution. Run in an attended terminal.", file=sys.stderr)
        execution.report("WAITING_INPUT")
        return EXIT_INPUT_REQUIRED
    if execution.operation == "gradle":
        # The queue owns this build: one-shot workers, or the daemon private to the held slot.
        # Never a shared daemon, which a deadline could neither stop safely nor leave running.
        registry = execution.gradle_registry
        options = "-Dorg.gradle.daemon=false" if registry is None else (
            f"-Dorg.gradle.daemon=true -Dorg.gradle.daemon.registry.base={registry.as_posix()} "
            f"-Dorg.gradle.daemon.idletimeout={GRADLE_DAEMON_IDLE_MS}")
        env["GRADLE_OPTS"] = f"{env.get('GRADLE_OPTS', '')} {options}".strip()
    # Only the parent writes the log. Raw mode keeps separate, masked streams.
    kwargs: dict = {"env": env, "stdout": subprocess.PIPE,
                    "stderr": subprocess.STDOUT if out is not None else subprocess.PIPE}
    if noninteractive:
        kwargs["stdin"] = subprocess.DEVNULL
    if not IS_WINDOWS and not nested:
        kwargs["start_new_session"] = True
        # The foreground shell also holds the lock if the supervisor is killed outright.
        kwargs["pass_fds"] = (lock.fileno(),) if lock is not None else ()
    job = None
    try:
        argv, shell_env = _shell_argv(shell, command)
        env.update(shell_env)
        if IS_WINDOWS and not nested:
            from heavy_windows import Job

            job = Job()
            env[ENV_CMD] = command
            child = job.start([sys.executable, str(Path(__file__).resolve()), "_windows_child", shell], kwargs)
        else:
            child = subprocess.Popen(argv, **kwargs)
    except FileNotFoundError:
        if job is not None:
            job.close()
        print("[heavy] shell not found", file=sys.stderr)
        return EXIT_SHELL_MISSING
    except OSError:
        if job is not None:
            job.close()
        print("[heavy] could not establish owned execution; workload was not started.", file=sys.stderr)
        return EXIT_OWNERSHIP_UNAVAILABLE
    execution.started = execution.progress = time.monotonic()
    execution.report("RUNNING")
    execution.status()
    pipes = [(child.stdout, out if out is not None else sys.stdout.buffer)]
    if child.stderr is not None:
        pipes.append((child.stderr, sys.stderr.buffer))
    readers = [threading.Thread(target=_drain, args=(source, destination, execution), daemon=True)
               for source, destination in pipes]
    for reader in readers:
        reader.start()
    try:
        code = _wait_child(child, cancelled, execution, job, nested)
    finally:
        execution.ended = time.monotonic()
        if job is not None:
            job.close()
        if execution.abort_state and execution.gradle_registry is not None:
            from heavy_windows import stop_gradle_daemons

            # Job members have ended. A daemon from an earlier build is outside this Job.
            stopped = stop_gradle_daemons(execution.gradle_registry)
            if stopped:
                print(f"[heavy] stopped {stopped} Gradle daemon(s) of this queue slot.", file=sys.stderr)
        for reader in readers:
            reader.join()
    return code


def _drain(source: BinaryIO, destination: BinaryIO, execution: Execution) -> None:
    with source, io.BufferedReader(CapturedPipe(source, execution)) as reader:
        try:
            redact.stream(reader, destination)
        except Exception:
            # Even a failed filter or full disk must not leak content, deadlock the
            # child on a full pipe or turn a successful exit into a broken pipe.
            print("[heavy] output filtering or writing failed; output withheld.", file=sys.stderr)
            while reader.read(65536):
                pass


def _wait_child(child: subprocess.Popen, cancelled: threading.Event | None, execution: Execution,
                job, nested: bool) -> int:
    deadline = execution.started + execution.seconds if execution.seconds and not nested else math.inf
    reported = execution.progress
    next_report = reported + PROGRESS_REPORT_SECONDS
    try:
        while child.poll() is None:
            now = time.monotonic()
            if cancelled is not None and cancelled.is_set():
                execution.abort_state = "CANCELLED"
                return _cancel_child(child, job, nested, EXIT_CANCELLED)
            if now >= deadline:
                print(f"[heavy] {execution.operation} execution expired after {execution.seconds:g}s; "
                      f"last output progress {now - execution.progress:.1f}s ago.", file=sys.stderr)
                execution.abort_state = "TIMEOUT"
                return _cancel_child(child, job, nested, EXIT_EXECUTION_TIMEOUT)
            if now >= next_report:
                if execution.progress > reported:
                    execution.report("PROGRESS")
                    reported = execution.progress
                execution.status()
                next_report = now + PROGRESS_REPORT_SECONDS
            time.sleep(CHILD_POLL_SECONDS)
        if job is not None:
            job.kill_on_close(False)
        return child.returncode
    except KeyboardInterrupt:
        execution.abort_state = "CANCELLED"
        return _cancel_child(child, job, nested, EXIT_CANCELLED)
    finally:
        if not IS_WINDOWS and not nested:
            _finish_posix_group(child)


def _cancel_child(child: subprocess.Popen, job, nested: bool, code: int) -> int:
    if job is not None:
        job.terminate(code)
    elif nested:
        child.terminate()
    if job is not None or nested:
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            print("[heavy] the owned process is slow to exit after termination.", file=sys.stderr)
    return code


def _windows_child(shell: str, gate: int) -> int:
    from heavy_windows import start_allowed

    if not start_allowed(gate):
        return EXIT_CANCELLED
    argv, extra = _shell_argv(shell, os.environ.pop(ENV_CMD))
    try:
        return subprocess.call(argv, env={**os.environ, **extra})
    except FileNotFoundError:
        print("[heavy] shell not found", file=sys.stderr)
        return EXIT_SHELL_MISSING


def _run_owned(shell: str, command: str, cancelled: threading.Event | None = None,
               out: BinaryIO | None = None) -> int:
    """Acquire and retain the slot: inside the supervisor on POSIX, in-process on Windows."""
    slots = _slot_count()
    try:
        max_wait = queue_timeout()
        execution = Execution(Path(os.environ.get(ENV_DIR) or DEFAULT_DIR), command)
    except ValueError:
        print("[heavy] invalid queue or execution duration; workload was not started.", file=sys.stderr)
        return EXIT_USAGE
    execution.report("QUEUED", max_wait)
    try:
        directory = _heavy_dir()
        acquired = acquire_slot(directory, slots, max_wait, cancelled)
    except OSError as exc:
        # E.g. a sandbox (Codex workspace-write) that can't write the lock dir:
        # running unqueued beats failing every heavy command.
        print(f"[heavy] queue unavailable ({type(exc).__name__}); running without a slot.", file=sys.stderr)
        return _execute(shell, command, cancelled, None, out, execution)
    if acquired is None:
        if cancelled is not None and cancelled.is_set():
            execution.report("CANCELLED")
            return EXIT_CANCELLED
        print(
            f"[heavy] queue busy: no slot free after {max_wait:g}s ({slots} slots). "
            "Retry later or use run_in_background.",
            file=sys.stderr,
        )
        execution.report("TIMEOUT", operation="queue")
        return EXIT_QUEUE_BUSY
    handle, index = acquired
    info_path = directory / f"slot-{index}.json"
    try:
        execution.info = info_path
        execution.gradle_registry = gradle_registry(index)
        return _execute(shell, command, cancelled, handle, out, execution)
    finally:
        try:
                info_path.unlink(missing_ok=True)
        finally:
            try:
                _unlock(handle)
            finally:
                handle.close()


def _execute(shell, command, cancelled, handle, out, execution: Execution) -> int:
    code = _run_child(shell, command, cancelled, handle, out, execution)
    if code != EXIT_INPUT_REQUIRED or execution.started is not None:
        state = execution.abort_state or ("COMPLETED" if code == 0 else "FAILED")
        execution.report(state)
    return code


def _supervise(shell: str, control: int) -> int:
    cancelled = threading.Event()

    def watch_parent() -> None:
        try:
            while os.read(control, 1):
                pass
        finally:
            os.close(control)
            cancelled.set()

    threading.Thread(target=watch_parent, daemon=True).start()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda _signum, _frame: cancelled.set())
    if sys.platform.startswith("linux"):
        # PR_SET_CHILD_SUBREAPER makes abandoned grandchildren reapable here,
        # including on machines whose PID 1 does not reap orphaned processes.
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "cannot supervise orphaned children")
    os.nice(NICE_INCREMENT)
    return _run_owned(shell, os.environ[ENV_CMD], cancelled)


def run_heavy(shell: str, command: str, raw: bool = False) -> int:
    """Run `command` in `shell` once a slot is free; return its exit code.

    Returns 75 if no slot frees up within AW_HEAVY_MAX_WAIT seconds, 127 if the
    shell (for `powershell`: PowerShell 7 `pwsh`) is missing. If
    AW_HEAVY_HELD=1 (nested call) the command runs immediately, with raw output.
    If the lock dir can't be created or written, it warns and runs the command
    unqueued. Output is summarized unless `raw` or HEAVY_RAW=1.

    Example:
        >>> run_heavy("sh", "exit 3")  # doctest: +SKIP
        3
    """
    if shell == "powershell" and shutil.which(PWSH) is None:
        # Checked before queueing, so a missing pwsh fails at once instead of after a slot wait.
        print(f"[heavy] {PWSH_MISSING}", file=sys.stderr)
        return EXIT_SHELL_MISSING
    if os.environ.get(ENV_HELD) == "1":
        return _run_child(shell, command)
    if raw or os.environ.get(ENV_RAW) == "1":
        return _run_queued(shell, command)
    return _run_summarized(shell, command)


def _safe_text(text: str) -> str:
    try:
        safe = redact.redact_text(text)
        # A shell-quoted argument may continue past a recognized token boundary.
        return safe if safe == text else "[sensitive command withheld]"
    except Exception:
        return "[redaction failed: withheld]"


def _run_summarized(shell: str, command: str) -> int:
    """Run with masked output captured to a log, then print the structured summary."""
    try:
        log_path = _new_log_path()
        handle = open(log_path, "xb")
    except OSError as exc:
        print(f"[heavy] log dir unavailable ({type(exc).__name__}); streaming masked output.", file=sys.stderr)
        return _run_queued(shell, command)
    started = time.monotonic()
    try:
        code = _run_queued(shell, command, handle)
    finally:
        try:
            handle.close()
        except OSError:
            print("[heavy] log flush failed, output incomplete.", file=sys.stderr)
    seconds = time.monotonic() - started
    # Tool output need not be UTF-8: show undecodable bytes as visible escapes, never as U+FFFD.
    try:
        text = log_path.read_text(encoding="utf-8", errors="backslashreplace")
    except OSError:
        print(f"[heavy] log unavailable, exit {code}.", file=sys.stderr)
        return code
    if code in QUEUE_EXIT_CODES:
        _write_utf8(sys.stderr, text)  # the queue's own messages, short and already actionable
    else:
        _write_utf8(sys.stdout, _summary(_safe_text(command), text, code, seconds, log_path) + "\n")
    _prune_logs(log_path.parent, _log_keep())
    return code


def _write_utf8(stream, text: str) -> None:
    """Write UTF-8 bytes, as the tools themselves do; a cp1252 console would mangle `●`, `›`."""
    stream.flush()
    buffer = getattr(stream, "buffer", None)
    if buffer is None:  # e.g. an in-memory stream in tests
        stream.write(text)
        return
    buffer.write(text.encode("utf-8"))
    buffer.flush()


def _summary(command: str, text: str, code: int, seconds: float, log_path: Path) -> str:
    try:
        import heavy_parsers
    except ImportError:  # an older deploy without the parser module: degrade to the tail
        tail = "\n".join(text.splitlines()[-40:])
        return f"heavy: exit {code} | log {log_path.as_posix()}\n{tail}"
    return heavy_parsers.summarize(command, text, code, seconds, log_path)


def _project_root(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return start


def _new_log_path() -> Path:
    """Never include command arguments in filesystem names."""
    root = _project_root(Path.cwd().resolve())
    digest = hashlib.sha1(root.as_posix().encode("utf-8")).hexdigest()[:PROJECT_HASH_CHARS]
    folder = Path(os.environ.get(ENV_LOG_DIR) or DEFAULT_LOG_DIR) / f"{root.name or 'root'}-{digest}"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return folder / f"{stamp}-{os.getpid()}.log"


def _log_keep() -> int:
    path = Path(os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    try:
        value = tomllib.loads(path.read_text(encoding="utf-8")).get("heavy_log_keep")
    except (OSError, tomllib.TOMLDecodeError):
        value = None
    return max(1, int(value)) if isinstance(value, int) else DEFAULT_LOG_KEEP


def _prune_logs(folder: Path, keep: int) -> None:
    """Delete all but the newest `keep` logs in this project's log folder."""
    try:
        logs = sorted(folder.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in logs[keep:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass  # pruning is best effort; a busy file is retried next run


def _run_queued(shell: str, command: str, out: BinaryIO | None = None) -> int:
    if IS_WINDOWS:
        return _run_owned(shell, command, out=out)
    child, control = _spawn_controlled("_supervise", shell, command, out)
    try:
        try:
            return child.wait()
        except KeyboardInterrupt:
            os.close(control)
            control = None
            return child.wait()
    finally:
        if control is not None:
            os.close(control)


# --- status -------------------------------------------------------------------
def format_status(directory: Path, slots: int) -> list[str]:
    """One line per slot: free, or busy with holder info."""
    lines = []
    for index in range(slots):
        handle = _try_acquire(directory, index)
        if handle:
            _unlock(handle)
            handle.close()
            lines.append(f"slot-{index}: free")
            continue
        try:
            info = json.loads((directory / f"slot-{index}.json").read_text(encoding="utf-8"))
            since = time.strftime("%H:%M:%S", time.localtime(info["started"]))
            owner = f"slot-{index}: busy pid={info['pid']} since={since}"
            if "operation" in info:
                description = (f"RUNNING {info['operation']} elapsed={info['elapsed']:g}s "
                               f"last-output={info['progress_age']:g}s limit={info['timeout']:g}s")
            else:  # an earlier installed queue can still hold a machine-wide slot
                description = f"cwd={info['cwd']} cmd={_safe_text(info['command'])}"
            lines.append(f"{owner} {description}")
        except (OSError, ValueError, KeyError):
            lines.append(f"slot-{index}: busy (holder info unavailable)")
    return lines


# --- hook ---------------------------------------------------------------------
def wrap_command(tool_name: str, command: str) -> str:
    """Build the human-readable wrapped command for Bash or PowerShell."""
    python = sys.executable.replace("\\", "/")
    script = Path(__file__).resolve().as_posix()
    if tool_name.lower() == "powershell":
        # Single-quoted PowerShell literal is exact; passing it via env (not argv)
        # avoids PowerShell 5.1 stripping embedded double quotes for native exes.
        # PowerShell also ends a single-quoted string at ‘ ’ ‚ ‛, so each is doubled like '.
        quoted = "'" + POWERSHELL_SINGLE_QUOTES.sub(lambda m: m.group() * 2, command) + "'"
        return f'$env:{ENV_CMD} = {quoted}; & "{python}" "{script}" run --noninteractive --shell powershell --from-env'
    return f'"{python}" "{script}" run --noninteractive --shell bash -- {shlex.quote(command)}'


def hook_output(payload: object) -> dict | None:
    """Return the PreToolUse output for a hook payload, or None to stay silent."""
    if not isinstance(payload, dict) or payload.get("tool_name") not in HOOK_TOOLS:
        return None
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    wrapped = wrapped_or_none(payload["tool_name"], command) if isinstance(command, str) else None
    if wrapped is None:
        return None
    # The client replaces the whole input, so keep `run_in_background` and every other field.
    updated: dict = {**tool_input, "command": wrapped}
    # A background run has no client limit. The queue's own deadline bounds it.
    updated.pop("timeout", None)
    if not tool_input.get("run_in_background"):
        updated["timeout"] = HOOK_TIMEOUT_MS
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": updated}}


def wrapped_or_none(tool_name: str, command: str) -> str | None:
    """Wrapped command if `command` is heavy and not already wrapped, else None.

    Example:
        >>> wrapped_or_none("bash", "ls") is None
        True
    """
    if WRAPPER_MARKER in command or not is_heavy(command):
        return None
    return wrap_command(tool_name, command)


def _read_stdin_utf8() -> str:
    """Read stdin as strict UTF-8, whatever the console or locale encoding.

    `sys.stdin.read()` decodes a Windows pipe with the locale code page (cp1252) and
    surrogateescape, which turned every Greek letter of a wrapped command into mojibake
    and lost bytes such as 0x81 (later written as U+FFFD). Raises UnicodeDecodeError
    instead of guessing.
    """
    return sys.stdin.buffer.read().decode("utf-8")


def _undecodable_stdin(where: str) -> None:
    print(f"[heavy] {where}: stdin is not valid UTF-8; command left unwrapped and unchanged.",
          file=sys.stderr)


def _wrap(tool_name: str, describe: bool = False) -> int:
    """`wrap` CLI for non-Claude harness plugins (e.g. opencode): stdin -> stdout (UTF-8)."""
    try:
        command = _read_stdin_utf8()
    except UnicodeDecodeError:
        _undecodable_stdin("wrap")
        return 0
    if IS_WINDOWS and tool_name.lower() == "powershell" and retained_pipe_risk(command):
        return EXIT_OWNERSHIP_UNAVAILABLE
    wrapped = wrapped_or_none(tool_name, command)
    if wrapped:
        if describe:
            try:
                seconds = execution_timeout(operation_for(command))
                timeout_ms = math.ceil((queue_timeout() + seconds + 5) * 1000) if seconds else 0
            except ValueError:
                return EXIT_USAGE
            wrapped = json.dumps({"command": wrapped, "timeout": timeout_ms})
        _write_utf8(sys.stdout, wrapped)
    return 0


def _hook() -> int:
    try:
        output = hook_output(json.loads(_read_stdin_utf8()))
        if output:
            _write_utf8(sys.stdout, json.dumps(output))
    except UnicodeDecodeError:
        _undecodable_stdin("hook")
    except Exception:  # a hook must never break the tool call
        pass
    return 0


# --- CLI ----------------------------------------------------------------------
def main(argv: list[str]) -> int:
    """CLI entry point; see module docstring."""
    usage = ("usage: heavy.py run [--raw] --shell bash|powershell|sh (-- <command> | --from-env)"
             " | status | hook | wrap bash|powershell")
    if not argv:
        print(usage, file=sys.stderr)
        return EXIT_USAGE
    action, rest = argv[0], argv[1:]
    if action == "_supervise" and len(rest) == 2:
        return _supervise(rest[0], int(rest[1]))
    if action == "_windows_child" and IS_WINDOWS and len(rest) == 2:
        return _windows_child(rest[0], int(rest[1]))
    if action == "hook":
        return _hook()
    if action == "wrap" and (len(rest) == 1 or len(rest) == 2 and rest[1] == "--describe"):
        return _wrap(rest[0], describe=len(rest) == 2)
    if action == "status":
        # A busy slot shows its command, which may hold non-cp1252 text (e.g. Greek).
        _write_utf8(sys.stdout, "\n".join(format_status(_heavy_dir(), _slot_count())) + "\n")
        return 0
    raw = action == "run" and rest[:1] == ["--raw"]
    if raw:
        rest = rest[1:]
    if action == "run" and rest[:1] == ["--noninteractive"]:
        os.environ[ENV_NONINTERACTIVE] = "1"
        rest = rest[1:]
    if action == "run" and len(rest) >= 3 and rest[0] == "--shell":
        shell, command_parts = rest[1], rest[2:]
        if command_parts == ["--from-env"] and os.environ.get(ENV_CMD):
            return run_heavy(shell, os.environ[ENV_CMD], raw)
        if command_parts[:1] == ["--"]:
            command_parts = command_parts[1:]
        if command_parts:
            return run_heavy(shell, " ".join(command_parts), raw)
    print(usage, file=sys.stderr)
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
