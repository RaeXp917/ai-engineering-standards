"""Tests for core/bin/heavy.py. Run: python -m unittest tests.test_heavy -v"""

import base64
import contextlib
import io
import json
import ctypes
import os
import shutil
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

HEAVY = Path(__file__).resolve().parent.parent / "core" / "bin" / "heavy.py"
sys.path.insert(0, str(HEAVY.parent))
import heavy  # noqa: E402

GIT_BASH_CANDIDATES = (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\bin\sh.exe")
START_TIMEOUT = 10
RUN_TIMEOUT = 30
SLEEP_SECONDS = 0.5
LOCKED_SLOT_COMMAND_SECONDS = 60
PR_SET_CHILD_SUBREAPER = 36

HEAVY_COMMANDS = [
    "npm test", "pnpm run build", "npx jest --ci", "FOO=1 vitest run",
    "cd app && npm run lint", "ng build --configuration production", "tsc --noEmit",
    "docker build .", "pytest -q", "npm run test:unit", "python -m pytest",
    "yarn jest", "cargo test", "docker compose build", "maestro test .maestro/",
]
CHEAP_COMMANDS = [
    "grep -r jest src", 'git commit -m "npm test"', "ls", "cat package.json", "ng serve",
    "npm run dev", "npm start", "vitest --watch", "jest --watch", "docker compose up",
    "echo build", "rg tsc", "cat tsconfig.json", "echo 'a && npm test'", "maestro hierarchy",
]


def _find_shell():
    for candidate in GIT_BASH_CANDIDATES:
        if os.path.exists(candidate):
            return "bash" if "bash" in candidate else "sh", str(Path(candidate).parent)
    for name in ("bash", "sh"):
        found = shutil.which(name)
        if found:
            return name, str(Path(found).parent)
    return None, None


SHELL, SHELL_DIR = _find_shell()

# Greek (with tonos and the letters whose UTF-8 bytes include 0x81/0x8D/0x8F, undefined in
# cp1252: ρ ύ ώ), Latin accents and Unicode punctuation: the text that a cp1252 stdin turned
# into mojibake and U+FFFD.
UNICODE_TEXT = "Επαναφορά υπόλοιπων «ύ» ρώ — naïve café … “x” ‘y’ № ✓"
# Multilingual line: Cyrillic, CJK, an emoji outside the BMP and a combining accent.
MULTILINGUAL_TEXT = "Привет · 漢字 · 🚚 · e\u0301 · it’s"
# The queue runs PowerShell commands only in PowerShell 7.
PWSH = shutil.which("pwsh")
# Windows: run the queue under a fresh hidden console, whose code page is the OEM default
# (e.g. ibm437), so the UTF-8 checks do not depend on the console the tests run in.
FRESH_CONSOLE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _default_locale_env(env):
    """`env` without UTF-8 overrides, so Python uses the platform's own stdio encoding.

    The original failure only shows with Windows' default (cp1252) stdin; a developer's
    PYTHONUTF8/PYTHONIOENCODING would hide it.
    """
    return {k: v for k, v in env.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}


def _hook_wrapped(tool, command):
    """The command the PreToolUse hook substitutes, fed UTF-8 JSON as Claude Code sends it."""
    payload = json.dumps({"tool_name": tool, "tool_input": {"command": command}},
                         ensure_ascii=False).encode("utf-8")
    result = subprocess.run([sys.executable, str(HEAVY), "hook"], input=payload,
                            capture_output=True, timeout=RUN_TIMEOUT,
                            env=_default_locale_env(os.environ))
    return json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]["command"]


def _ps_literal(text):
    """`text` as a PowerShell single-quoted literal (every single-quote character doubled)."""
    return "'" + heavy.POWERSHELL_SINGLE_QUOTES.sub(lambda m: m.group() * 2, text) + "'"


def _encoded_powershell(script):
    return [PWSH, "-NoProfile", "-EncodedCommand",
            base64.b64encode(script.encode("utf-16-le")).decode("ascii")]


class IsHeavyTests(unittest.TestCase):
    def test_heavy_commands(self):
        for command in HEAVY_COMMANDS:
            with self.subTest(command=command):
                self.assertTrue(heavy.is_heavy(command))

    def test_cheap_commands(self):
        for command in CHEAP_COMMANDS:
            with self.subTest(command=command):
                self.assertFalse(heavy.is_heavy(command))


@unittest.skipUnless(SHELL, "no POSIX shell available")
class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sys.platform.startswith("linux"):
            # Baseline crash regressions must also reap leaked grandchildren
            # when run against the old implementation.
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
                raise OSError(ctypes.get_errno(), "cannot reap test descendants")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="heavy-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.procs = []
        self.worker_pids = []
        self.addCleanup(self._kill_all)
        self.logger = Path(self.dir, "interval.py")
        self.logger.write_text(
            # One log file per process: concurrent appends to a shared file can
            # lose lines on Windows, which would make the overlap check flaky.
            "import os, sys, time\n"
            "log, secs = f'{sys.argv[1]}.{os.getpid()}', float(sys.argv[2])\n"
            "open(log, 'a').write(f'start {time.time()}\\n')\n"
            "time.sleep(secs)\n"
            "open(log, 'a').write(f'end {time.time()}\\n')\n"
        )

    def _kill_all(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        for pid in self.worker_pids:
            if self._pid_alive(pid):
                os.kill(pid, signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
                self._wait_dead(pid)
        for proc in self.procs:
            try:
                proc.communicate(timeout=RUN_TIMEOUT)
            finally:
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()

    def _pid_alive(self, pid):
        if os.name == "nt":
            from ctypes import wintypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = kernel.OpenProcess(0x1000, False, pid)
            if not handle:
                return False
            try:
                code = wintypes.DWORD()
                self.assertTrue(kernel.GetExitCodeProcess(handle, ctypes.byref(code)))
                return code.value == 259
            finally:
                kernel.CloseHandle(handle)
        try:
            try:
                if os.waitpid(pid, os.WNOHANG)[0]:
                    return False
            except ChildProcessError:
                pass
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False

    def _wait_dead(self, pid):
        deadline = time.monotonic() + START_TIMEOUT
        while self._pid_alive(pid):
            self.assertLess(time.monotonic(), deadline, f"worker {pid} survived cleanup")
            time.sleep(0.01)

    def _wait_marker(self, marker, proc=None):
        deadline = time.monotonic() + START_TIMEOUT
        while True:
            try:
                return json.loads(marker.read_text())
            except (FileNotFoundError, ValueError):
                if proc is not None and proc.poll() is not None:
                    _, error = proc.communicate(timeout=3)
                    self.fail(f"worker exited before its marker (exit {proc.returncode}): {error}")
                self.assertLess(time.monotonic(), deadline, "worker never started")
                time.sleep(0.01)

    def _python_command(self, code):
        return shlex.quote(sys.executable.replace("\\", "/")) + " -c " + shlex.quote(code)

    def _env(self, slots=1, **extra):
        env = {k: v for k, v in os.environ.items() if k != heavy.ENV_HELD}
        env.update({
            "AW_HEAVY_DIR": self.dir, "AW_HEAVY_SLOTS": str(slots),
            "PATH": SHELL_DIR + os.pathsep + env.get("PATH", ""),
            # Queue behaviour is tested on raw output; summaries have their own tests.
            heavy.ENV_RAW: "1", heavy.ENV_LOG_DIR: str(Path(self.dir, "logs")),
            heavy.ENV_SETTINGS: str(Path(self.dir, "settings.toml")),
        })
        env.update(extra)
        return env

    def _spawn(self, command, slots=1, **extra):
        proc = subprocess.Popen(
            [sys.executable, str(HEAVY), "run", "--shell", SHELL, "--", command],
            env=self._env(slots, **extra), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.procs.append(proc)
        return proc

    def _hold_slot(self, ignore_term=False):
        marker = Path(self.dir, f"worker-{len(self.worker_pids)}.json")
        code = "import os,signal,time,json;from pathlib import Path;"
        if ignore_term and os.name != "nt":
            code += "signal.signal(signal.SIGTERM, signal.SIG_IGN);"
        code += (f"Path({marker.as_posix()!r}).write_text(json.dumps({{'pid':os.getpid()}}));"
                 f"time.sleep({LOCKED_SLOT_COMMAND_SECONDS})")
        # Keep a shell ancestor: cancellation must clean the grandchild too.
        holder = self._spawn(self._python_command(code) + "; wait")
        self.worker_pids.append(self._wait_marker(marker, holder)["pid"])
        return holder

    def _intervals(self, log):
        starts, ends = [], []
        per_process = Path(log).parent.glob(Path(log).name + ".*")
        for line in (line for p in per_process for line in p.read_text().splitlines()):
            kind, stamp = line.split()
            (starts if kind == "start" else ends).append(float(stamp))
        return sorted(zip(sorted(starts), sorted(ends)))

    def _max_overlap(self, intervals):
        events = sorted([(s, 1) for s, _ in intervals] + [(e, -1) for _, e in intervals],
                        key=lambda ev: (ev[0], ev[1]))
        current = peak = 0
        for _, delta in events:
            current += delta
            peak = max(peak, current)
        return peak

    def _concurrency_peak(self, slots):
        log = Path(self.dir, "log.txt")
        py = sys.executable.replace("\\", "/")
        command = f'"{py}" "{self.logger.as_posix()}" "{log.as_posix()}" {SLEEP_SECONDS}'
        procs = [self._spawn(command, slots=slots) for _ in range(3)]
        for proc in procs:
            proc.communicate(timeout=RUN_TIMEOUT)
            self.assertEqual(proc.returncode, 0)
        intervals = self._intervals(log)
        self.assertEqual(len(intervals), 3)
        return self._max_overlap(intervals)

    def test_single_slot_serializes(self):
        self.assertEqual(self._concurrency_peak(1), 1)

    def test_two_slots_allow_at_most_two(self):
        self.assertLessEqual(self._concurrency_peak(2), 2)

    def test_killed_holder_frees_slot(self):
        holder = self._hold_slot()
        worker = self.worker_pids[-1]
        holder.kill()
        holder.wait()
        start = time.time()
        proc = self._spawn("exit 0")
        proc.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0)
        self.assertLess(time.time() - start, 5)
        self._wait_dead(worker)

    def test_execution_deadline_kills_owned_worker_and_releases_slot(self):
        marker = Path(self.dir, "timed.json")
        code = ("import os,time,json;from pathlib import Path;"
                f"Path({marker.as_posix()!r}).write_text(json.dumps({{'pid':os.getpid()}}));time.sleep(30)")
        holder = self._spawn(self._python_command(code), AW_HEAVY_SHELL_SECONDS="3")
        worker = self._wait_marker(marker, holder)["pid"]
        self.worker_pids.append(worker)
        _, error = holder.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(holder.returncode, heavy.EXIT_EXECUTION_TIMEOUT, error)
        self.assertIn("execution expired", error)
        self._wait_dead(worker)
        following = self._spawn("exit 0", AW_HEAVY_MAX_WAIT="0")
        following.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(following.returncode, 0)

    @unittest.skipUnless(os.name == "nt", "Windows foreground pipe cleanup")
    def test_windows_detached_descendant_cannot_hold_foreground_result_pipe(self):
        marker = Path(self.dir, "detached.json")
        worker = ("import os,time,json;from pathlib import Path;"
                  f"Path({marker.as_posix()!r}).write_text(json.dumps({{'pid':os.getpid()}}));time.sleep(5)")
        command = f"import subprocess,sys;subprocess.Popen([sys.executable,'-c',{worker!r}],close_fds=False)"
        holder = self._spawn(self._python_command(command), AW_HEAVY_SHELL_SECONDS="10")
        child = self._wait_marker(marker, holder)["pid"]
        self.worker_pids.append(child)
        holder.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(holder.returncode, 0)
        self.assertTrue(self._pid_alive(child), "owned foreground returned after the detached child's natural exit")
        self._wait_dead(child)

    @unittest.skipIf(os.name == "nt", "POSIX signal delivery")
    def test_killed_wrapper_keeps_slot_until_resistant_worker_stops(self):
        holder = self._hold_slot(ignore_term=True)
        worker = self.worker_pids[-1]
        holder.kill()
        holder.wait(timeout=RUN_TIMEOUT)
        entrant = (f"import os,sys\ntry: os.kill({worker},0)\n"
                   "except ProcessLookupError: sys.exit(0)\nelse: sys.exit(1)")
        contender = self._spawn(self._python_command(entrant), AW_HEAVY_MAX_WAIT="3")
        contender.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(contender.returncode, 0, "new workload entered while old worker was alive")
        self._wait_dead(worker)

    @unittest.skipIf(os.name == "nt", "POSIX signal delivery")
    def test_interrupt_and_termination_stop_grandchildren(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signal=sig):
                holder = self._hold_slot()
                worker = self.worker_pids[-1]
                holder.send_signal(sig)
                holder.communicate(timeout=RUN_TIMEOUT)
                self._wait_dead(worker)

    def test_killed_waiter_does_not_launch_command_later(self):
        holder = self._hold_slot()
        marker = Path(self.dir, "unexpected.json")
        waiter = self._spawn(self._python_command(f"from pathlib import Path;Path({marker.as_posix()!r}).touch()"))
        self.assertIn("waiting for a slot", waiter.stderr.readline())
        waiter.kill()
        waiter.communicate(timeout=RUN_TIMEOUT)
        holder.kill()
        holder.communicate(timeout=RUN_TIMEOUT)
        self._wait_dead(self.worker_pids[-1])
        following = self._spawn("exit 0")
        following.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(following.returncode, 0)
        self.assertFalse(marker.exists())

    @unittest.skipIf(os.name == "nt", "POSIX supervisor stops the workload")
    def test_normal_shell_exit_stops_background_worker(self):
        marker = Path(self.dir, "background.json")
        code = ("import os,time,json;from pathlib import Path;"
                f"Path({str(marker)!r}).write_text(json.dumps({{'pid':os.getpid()}}));time.sleep(60)")
        command = self._python_command(code) + " & " + self._python_command(
            f"import time;from pathlib import Path\nwhile not Path({str(marker)!r}).exists(): time.sleep(.01)")
        holder = self._spawn(command)
        worker = self._wait_marker(marker)["pid"]
        self.worker_pids.append(worker)
        holder.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(holder.returncode, 0)
        self._wait_dead(worker)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux subreaper")
    def test_killed_wrapper_stops_descendant_in_separate_session(self):
        marker = Path(self.dir, "detached.json")
        worker_code = ("import os,signal,time,json;from pathlib import Path;"
                       "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                       f"Path({str(marker)!r}).write_text(json.dumps({{'pid':os.getpid(),'parent':os.getppid()}}));time.sleep(60)")
        code = (f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{worker_code!r}],"
                "start_new_session=True);time.sleep(60)")
        holder = self._spawn(self._python_command(code))
        info = self._wait_marker(marker)
        worker = info["pid"]
        self.worker_pids.extend([worker, info["parent"]])
        holder.kill()
        holder.communicate(timeout=RUN_TIMEOUT)
        self._wait_dead(worker)
        following = self._spawn("exit 0", AW_HEAVY_MAX_WAIT="0")
        following.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(following.returncode, 0)

    def test_original_stdin_reaches_command(self):
        proc = subprocess.run(
            [sys.executable, str(HEAVY), "run", "--shell", SHELL, "--", "cat"],
            env=self._env(), input="original stdin\n", capture_output=True,
            text=True, timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "original stdin\n")

    def test_max_wait_exits_75(self):
        self._hold_slot()
        proc = self._spawn("exit 0", AW_HEAVY_MAX_WAIT="1")
        _, err = proc.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 75)
        self.assertIn("waiting for a slot", err)
        self.assertIn("run_in_background", err)

    def test_nested_call_skips_queue(self):
        self._hold_slot()
        proc = self._spawn("exit 0", **{heavy.ENV_HELD: "1"})
        proc.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0)

    def test_unusable_lock_dir_runs_unqueued_with_warning(self):
        blocker = Path(self.dir, "not-a-dir")
        blocker.write_text("")
        proc = self._spawn('echo "ran held=$AW_HEAVY_HELD"; exit 4', AW_HEAVY_DIR=str(blocker / "locks"))
        out, err = proc.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 4)
        self.assertIn("ran held=1", out)
        self.assertIn("queue unavailable", err)
        self.assertNotIn("Traceback", err)

    def test_exit_code_propagates(self):
        proc = self._spawn("exit 3")
        proc.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 3)

    def test_child_sees_held_flag(self):
        proc = self._spawn('echo "held=$AW_HEAVY_HELD"')
        out, _ = proc.communicate(timeout=RUN_TIMEOUT)
        self.assertIn("held=1", out)

    def test_backslashes_reach_shell_unchanged(self):
        # Regression: on Windows, `bash -c <command>` went through list2cmdline and
        # MSYS argv parsing, which halved backslashes (C:\\Users -> C:\Users).
        proc = self._spawn(r"""printf '%s|' 'C:\\Users\\x' "a\\b" 'q"d'""")
        out, err = proc.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(out, r'C:\\Users\\x|a\b|q"d|')

    def test_backslashes_survive_python_one_liners_and_metacharacters(self):
        code = "print('C:\\\\Users\\\\file.txt')"
        command = (self._python_command(code) + "; "
                   "printf '%s|' 'a && b' '$HOME' 'x;y' 'p|q'")
        proc = self._spawn(command)
        out, err = proc.communicate(timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(out, "C:\\Users\\file.txt\na && b|$HOME|x;y|p|q|")

    def test_bash_wrapped_command_keeps_double_quotes(self):
        """End to end: the hook's wrapped command, executed by bash, sees the exact args."""
        wrapped = heavy.wrap_command("Bash", "echo \"a  b\" 'c\"d'")
        bash = shutil.which("bash", path=SHELL_DIR) or SHELL
        proc = subprocess.run([bash, "-c", wrapped], env=self._env(),
                              capture_output=True, text=True, timeout=RUN_TIMEOUT)
        self.assertEqual(proc.stdout.strip(), 'a  b c"d')

    @unittest.skipUnless(shutil.which("powershell") or shutil.which("pwsh"), "no PowerShell")
    def test_powershell_wrapped_command_keeps_double_quotes(self):
        """End to end through PowerShell 5.1/pwsh: embedded double quotes survive."""
        wrapped = heavy.wrap_command("PowerShell", "Write-Output \"a  b\" 'c\"d'")
        exe = shutil.which("powershell") or shutil.which("pwsh")
        proc = subprocess.run([exe, "-NoProfile", "-Command", wrapped], env=self._env(),
                              capture_output=True, text=True, timeout=RUN_TIMEOUT)
        self.assertEqual(proc.stdout.splitlines(), ["a  b", 'c"d'])
        self.assertEqual(proc.returncode, 0)

    def test_unicode_file_edit_and_gradle_survive_the_hook_end_to_end(self):
        """A command that edits a file and runs Gradle keeps its text byte for byte."""
        out = Path(self.dir, "edited.md")
        command = (f"cat > '{out.as_posix()}' <<'EOF'\n{UNICODE_TEXT}\nEOF\n"
                   "true || ./gradlew test")
        wrapped = _hook_wrapped("Bash", command)
        bash = shutil.which("bash", path=SHELL_DIR) or SHELL
        proc = subprocess.run([bash, "-c", wrapped], env=self._env(),
                              capture_output=True, timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(out.read_bytes().replace(b"\r\n", b"\n"),
                         (UNICODE_TEXT + "\n").encode("utf-8"))

    @unittest.skipUnless(PWSH, "no PowerShell")
    def test_powershell_file_edit_and_gradle_survive_the_hook_end_to_end(self):
        """The incident shape in PowerShell: edit Greek docs, then build, through the queue.

        Covers the hook's stdin, the typographic quotes in the wrapper literal and the
        PowerShell edition the queue runs (5.1 wrote Set-Content as ANSI: Greek became `?`).
        """
        created, edited = Path(self.dir, "created.md"), Path(self.dir, "edited.md")
        edited.write_bytes(f"{UNICODE_TEXT}\nold\n".encode("utf-8"))
        literal = _ps_literal
        command = (f"Set-Content -LiteralPath '{created}' -Value {literal(UNICODE_TEXT)}\n"
                   f"(Get-Content -LiteralPath '{edited}') -replace 'old',{literal(MULTILINGUAL_TEXT)} |"
                   f" Set-Content -LiteralPath '{edited}'\n"
                   "if ($false) {\n./gradlew test\n}")
        wrapped = _hook_wrapped("PowerShell", command)
        proc = subprocess.run(_encoded_powershell(wrapped), env=self._env(),
                              capture_output=True, timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "backslashreplace"))
        self.assertEqual(created.read_bytes().replace(b"\r\n", b"\n"),
                         f"{UNICODE_TEXT}\n".encode("utf-8"))
        self.assertEqual(edited.read_bytes().replace(b"\r\n", b"\n"),
                         f"{UNICODE_TEXT}\n{MULTILINGUAL_TEXT}\n".encode("utf-8"))

    def test_multiline_temp_script_stdout_and_stderr_keep_utf8_bytes(self):
        """A multiline command writes a temporary script, runs it and builds: every byte survives."""
        script, out = Path(self.dir, "edit_docs.py"), Path(self.dir, "docs.md")
        body = (f"import sys\ntext = {UNICODE_TEXT!r} + '\\n' + {MULTILINGUAL_TEXT!r}\n"
                f"open({out.as_posix()!r}, 'w', encoding='utf-8', newline='\\n').write(text + '\\n')\n"
                "sys.stdout.buffer.write(('OUT ' + text + '\\n').encode('utf-8'))\n"
                "sys.stderr.buffer.write(('ERR ' + text + '\\n').encode('utf-8'))\n")
        command = (f"cat > '{script.as_posix()}' <<'EOF'\n{body}EOF\n"
                   f"{shlex.quote(sys.executable.replace(chr(92), '/'))} '{script.as_posix()}'\n"
                   "true || ./gradlew test")
        bash = shutil.which("bash", path=SHELL_DIR) or SHELL
        proc = subprocess.run([bash, "-c", _hook_wrapped("Bash", command)],
                              env=_default_locale_env(self._env()),
                              capture_output=True, timeout=RUN_TIMEOUT)
        text = f"{UNICODE_TEXT}\n{MULTILINGUAL_TEXT}\n"
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(script.read_bytes().replace(b"\r\n", b"\n"), body.encode("utf-8"))
        self.assertEqual(out.read_bytes(), text.encode("utf-8"))
        self.assertEqual(proc.stdout.replace(b"\r\n", b"\n"), f"OUT {text}".encode("utf-8"))
        self.assertEqual(proc.stderr.replace(b"\r\n", b"\n"), f"ERR {text}".encode("utf-8"))

    def test_shell_handover_round_trips_unicode(self):
        """Serialization into the shell: bash env var and PowerShell -EncodedCommand are exact."""
        command = f"echo '{UNICODE_TEXT}'\necho '{MULTILINGUAL_TEXT}'"
        with mock.patch.object(heavy, "IS_WINDOWS", True):
            _argv, env = heavy._shell_argv("bash", command)
        self.assertEqual(env[heavy.ENV_BASH_CMD], command)
        argv, _env = heavy._shell_argv("powershell", command)
        self.assertEqual(base64.b64decode(argv[-1]).decode("utf-16-le"),
                         heavy.POWERSHELL_UTF8_PRELUDE + command)

    @unittest.skipUnless(PWSH, "no PowerShell 7")
    def test_powershell_stdout_stderr_and_exit_code_keep_utf8_in_any_console(self):
        """The queue's own PowerShell child writes UTF-8, not the console's OEM code page."""
        python = sys.executable
        command = "\n".join([
            f"Write-Output {_ps_literal(UNICODE_TEXT)}",
            f"[Console]::Error.WriteLine({_ps_literal(MULTILINGUAL_TEXT)})",
            # Native output passed through, and native output captured and re-emitted.
            f"& '{python}' -c \"import sys; sys.stdout.buffer.write(chr(0x3b1).encode() + b'\\n')\"",
            f"$captured = & '{python}' -c \"import sys; sys.stdout.buffer.write(chr(0x3b2).encode())\"",
            "Write-Output \"captured=$captured\"",
            "exit 3",
        ])
        proc = subprocess.run([sys.executable, str(HEAVY), "run", "--shell", "powershell", "--",
                               command], env=_default_locale_env(self._env()),
                              capture_output=True, timeout=RUN_TIMEOUT, **FRESH_CONSOLE)
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertEqual(proc.stdout.replace(b"\r\n", b"\n"),
                         f"{UNICODE_TEXT}\nα\ncaptured=β\n".encode("utf-8"))
        self.assertEqual(proc.stderr.replace(b"\r\n", b"\n"),
                         f"{MULTILINGUAL_TEXT}\n".encode("utf-8"))

    def test_missing_pwsh_fails_fast_and_never_falls_back_to_powershell_5(self):
        def which(name, *args, **kwargs):
            return None if name == heavy.PWSH else f"C:/fake/{name}.exe"
        for env in ({heavy.ENV_HELD: "", heavy.ENV_RAW: "1"}, {heavy.ENV_HELD: "1"}, {heavy.ENV_HELD: ""}):
            with self.subTest(env=env), mock.patch.object(heavy.shutil, "which", which), \
                    mock.patch.object(heavy.subprocess, "Popen") as popen, \
                    mock.patch.object(heavy, "acquire_slot") as acquire, \
                    mock.patch.dict(os.environ, env), \
                    mock.patch.object(sys, "stderr", io.StringIO()) as err:
                self.assertEqual(heavy.run_heavy("powershell", "Write-Output x"),
                                 heavy.EXIT_SHELL_MISSING)
                popen.assert_not_called()
                acquire.assert_not_called()
                self.assertIn("PowerShell 7 (pwsh) is required", err.getvalue())
                self.assertIn("--shell bash", err.getvalue())

    @unittest.skipIf(shutil.which("pwsh", path=SHELL_DIR), "pwsh shares the shell directory")
    def test_missing_pwsh_cli_reports_and_runs_nothing(self):
        marker = Path(self.dir, "ran.txt")
        env = dict(self._env(), PATH=SHELL_DIR)
        proc = subprocess.run([sys.executable, str(HEAVY), "run", "--shell", "powershell", "--",
                               f"Set-Content -LiteralPath '{marker}' -Value x"],
                              env=env, capture_output=True, timeout=RUN_TIMEOUT, cwd=self.dir)
        self.assertEqual(proc.returncode, heavy.EXIT_SHELL_MISSING)
        self.assertIn(b"PowerShell 7 (pwsh) is required", proc.stderr)
        self.assertFalse(marker.exists())

    def test_status_reports_a_unicode_command(self):
        """Slot info is JSON round-tripped and printed as UTF-8, whatever the console code page."""
        command = f"echo '{UNICODE_TEXT}' && npm test"
        Path(self.dir, "slot-0.json").write_text(json.dumps(
            {"pid": 1, "command": command, "cwd": self.dir, "started": time.time()}),
            encoding="utf-8")
        held = open(Path(self.dir, "slot-0.lock"), "a+b")
        self.addCleanup(held.close)
        self.assertTrue(heavy._try_lock(held))
        self.addCleanup(heavy._unlock, held)
        proc = subprocess.run([sys.executable, str(HEAVY), "status"],
                              env=_default_locale_env(self._env()),
                              capture_output=True, timeout=RUN_TIMEOUT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"cmd={command}", proc.stdout.decode("utf-8"))

    def test_status_shows_busy_and_free(self):
        proc = subprocess.run([sys.executable, str(HEAVY), "status"], env=self._env(),
                              capture_output=True, text=True, timeout=RUN_TIMEOUT)
        self.assertIn("slot-0: free", proc.stdout)
        self._hold_slot()
        proc = subprocess.run([sys.executable, str(HEAVY), "status"], env=self._env(),
                              capture_output=True, text=True, timeout=RUN_TIMEOUT)
        self.assertIn("slot-0: busy", proc.stdout)
        self.assertIn("pid=", proc.stdout)


class WindowsPathTests(unittest.TestCase):
    def test_detached_powershell_launch_does_not_confuse_child_argument_with_wait(self):
        self.assertTrue(heavy.retained_pipe_risk('Start-Process pwsh -NoNewWindow -ArgumentList "-Wait"'))
        self.assertTrue(heavy.retained_pipe_risk('Start-Process pwsh -RedirectStandardOutput log -Wait:$false'))
        self.assertFalse(heavy.retained_pipe_risk('Start-Process pwsh -NoNewWindow -Wait'))
        self.assertFalse(heavy.retained_pipe_risk('Start-Process pwsh -WindowStyle Hidden'))

    def test_windows_runs_in_process_without_supervisor(self):
        with mock.patch.object(heavy, "IS_WINDOWS", True), \
                mock.patch.dict(os.environ, {heavy.ENV_HELD: "", heavy.ENV_RAW: "1"}), \
                mock.patch.object(heavy, "_run_owned", return_value=7) as owned, \
                mock.patch.object(heavy, "_spawn_controlled") as spawn:
            self.assertEqual(heavy.run_heavy("bash", "npm test"), 7)
        owned.assert_called_once_with("bash", "npm test", out=None)
        spawn.assert_not_called()


class SummaryRunTests(unittest.TestCase):
    """End to end: output goes to a log, a summary is printed, the exit code is kept."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="heavy-summary-test-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.logs = self.dir / "logs"
        self.settings = self.dir / "settings.toml"

    def _env(self, **extra):
        env = {k: v for k, v in os.environ.items() if k not in (heavy.ENV_HELD, heavy.ENV_RAW)}
        env.update({"AW_HEAVY_DIR": str(self.dir / "locks"), "AW_HEAVY_SLOTS": "1",
                    "PATH": SHELL_DIR + os.pathsep + env.get("PATH", ""),
                    heavy.ENV_LOG_DIR: str(self.logs), heavy.ENV_SETTINGS: str(self.settings)})
        env.update(extra)
        return env

    def _run(self, command, *flags, **extra):
        return subprocess.run(
            [sys.executable, str(HEAVY), "run", *flags, "--shell", SHELL, "--", command],
            env=self._env(**extra), capture_output=True, text=True, encoding="utf-8",
            timeout=RUN_TIMEOUT, cwd=self.dir)

    def _log_files(self):
        return sorted(self.logs.rglob("*.log"))

    def test_unicode_output_is_kept_and_undecodable_bytes_are_never_replaced(self):
        proc = self._run(f"printf '%s\\n' '{UNICODE_TEXT}'; printf 'bad \\377 byte\\n'; exit 1")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn(UNICODE_TEXT, proc.stdout)
        self.assertIn("\\xff", proc.stdout)
        self.assertNotIn("\ufffd", proc.stdout)

    def test_log_keeps_stdout_and_stderr_bytes(self):
        """The full log, the queue's own record, holds both streams' UTF-8 bytes unchanged."""
        proc = self._run(f"printf '%s\\n' '{UNICODE_TEXT}'; printf '%s\\n' '{MULTILINGUAL_TEXT}' >&2; exit 2")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        log = self._log_files()[0].read_bytes()
        self.assertIn(f"{UNICODE_TEXT}\n".encode("utf-8"), log)
        self.assertIn(f"{MULTILINGUAL_TEXT}\n".encode("utf-8"), log)

    @unittest.skipUnless(PWSH, "no PowerShell 7")
    def test_powershell_log_and_summary_keep_utf8_in_any_console(self):
        command = (f"Write-Output {_ps_literal(UNICODE_TEXT)}\n"
                   f"[Console]::Error.WriteLine({_ps_literal(MULTILINGUAL_TEXT)})\n"
                   # PowerShell's error stream: plain text, not CLIXML (_x000D__x000A_ escapes).
                   f"Write-Error {_ps_literal('E ' + UNICODE_TEXT)}\nexit 1")
        proc = subprocess.run(
            [sys.executable, str(HEAVY), "run", "--shell", "powershell", "--", command],
            env=_default_locale_env(self._env()), capture_output=True, timeout=RUN_TIMEOUT,
            cwd=self.dir, **FRESH_CONSOLE)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        log = self._log_files()[0].read_bytes().replace(b"\r\n", b"\n")
        self.assertIn(f"{UNICODE_TEXT}\n".encode("utf-8"), log)
        self.assertIn(f"{MULTILINGUAL_TEXT}\n".encode("utf-8"), log)
        self.assertIn(f"E {UNICODE_TEXT}".encode("utf-8"), log)
        self.assertNotIn(b"CLIXML", log)
        summary = proc.stdout.decode("utf-8")
        self.assertIn(UNICODE_TEXT, summary)
        self.assertNotIn("\ufffd", summary)

    def test_success_prints_one_line_and_keeps_full_log(self):
        proc = self._run("printf 'noise\\nTests:       2 passed, 2 total\\n'")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, proc.stdout)
        self.assertIn("exit 0", lines[0])
        self.assertIn("2 passed", lines[0])
        logs = self._log_files()
        self.assertEqual(len(logs), 1)
        self.assertIn("noise", logs[0].read_text(encoding="utf-8"))
        self.assertIn(logs[0].as_posix(), lines[0])

    def test_failure_lists_items_and_keeps_exit_code(self):
        script = ("printf 'noise\\nFAILED tests/test_calc.py::test_add - assert 4 == 3\\n"
                  "==== 1 failed, 1 passed in 0.02s ====\\n'; exit 1")
        proc = self._run(script)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("exit 1", proc.stdout)
        self.assertIn("1 failed, 1 passed", proc.stdout)
        self.assertIn("1. tests/test_calc.py::test_add - assert 4 == 3", proc.stdout)
        self.assertNotIn("noise", proc.stdout.splitlines()[1:])  # header echoes the command

    def test_unknown_failure_falls_back_to_tail(self):
        proc = self._run("echo 'something broke: Error code 9'; exit 4")
        self.assertEqual(proc.returncode, 4)
        self.assertIn("exit 4", proc.stdout)
        self.assertIn("something broke", proc.stdout)

    def test_no_secrets_in_either_stream_summary_log_or_name(self):
        for flags, env in [((), {}), (("--raw",), {}), ((), {heavy.ENV_RAW: "1"}),
                           ((), {heavy.ENV_HELD: "1"})]:
            with self.subTest(flags=flags, env=env):
                command = ("echo 'password=syntheticXYZ'; echo 'Cookie: sid=syntheticXYZ; x=syntheticXYZ' >&2; "
                           "echo 'Set-Cookie: id=syntheticXYZ'; echo 'Authorization: Basic syntheticXYZ'; "
                           "echo 'Main.kt:17: error: failed'; exit 9")
                proc = self._run(command, *flags, **env)
                self.assertEqual(proc.returncode, 9)
                self.assertIn("Main.kt:17", proc.stdout)
                self.assertNotIn("syntheticXYZ", proc.stdout + proc.stderr)
                for log in self._log_files():
                    self.assertNotIn("syntheticXYZ", log.name + log.read_text(encoding="utf-8"))
                    self.assertIn("Main.kt:17", log.read_text(encoding="utf-8"))
        self.assertEqual(len(self._log_files()), 1)

    def test_stream_masks_before_writing_and_withholds_on_failure(self):
        import redact
        output = io.BytesIO()
        source = io.BytesIO(b"password=short\nCookie: user=private\n")
        redact.stream(source, output)
        self.assertNotIn(b"short", output.getvalue())
        self.assertNotIn(b"private", output.getvalue())
        source.seek(0)
        output = io.BytesIO()
        with mock.patch.object(redact.Masker, "line", side_effect=ValueError("private")):
            redact.stream(source, output)
            self.assertNotIn("private", heavy._safe_text("private"))
        self.assertIn(b"withheld", output.getvalue())
        self.assertNotIn(b"private", output.getvalue())
        self.assertNotIn(b"short", output.getvalue())
        self.assertEqual(source.read(), b"")

    def test_raw_flag_and_env_print_raw_output(self):
        for flags, extra in ((("--raw",), {}), ((), {heavy.ENV_RAW: "1"})):
            with self.subTest(flags=flags, extra=extra):
                proc = self._run("echo plain-output", *flags, **extra)
                self.assertEqual(proc.stdout.strip(), "plain-output")
                self.assertNotIn("heavy:", proc.stdout)

    def test_nested_call_stays_raw(self):
        proc = self._run("echo nested-output", **{heavy.ENV_HELD: "1"})
        self.assertEqual(proc.stdout.strip(), "nested-output")
        self.assertEqual(self._log_files(), [])

    def test_retention_keeps_newest_logs(self):
        self.settings.write_text("heavy_log_keep = 2\n", encoding="utf-8")
        for _ in range(3):
            self.assertEqual(self._run("echo hi").returncode, 0)
        self.assertEqual(len(self._log_files()), 2)

    def test_queue_exit_codes_show_raw_messages_not_a_summary(self):
        def fake_queue(_shell, _command, out=None):
            out.write(b"[heavy] queue busy: no slot free\n")
            return heavy.EXIT_QUEUE_BUSY
        with mock.patch.dict(os.environ, {heavy.ENV_LOG_DIR: str(self.logs),
                                          heavy.ENV_SETTINGS: str(self.settings)}), \
                mock.patch.object(heavy, "_run_queued", side_effect=fake_queue), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out, \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            code = heavy._run_summarized("bash", "npm test")
        self.assertEqual(code, heavy.EXIT_QUEUE_BUSY)
        self.assertIn("queue busy", err.getvalue())
        self.assertEqual(out.getvalue(), "")

    def test_unwritable_log_dir_runs_raw_with_warning(self):
        blocker = self.dir / "file"
        blocker.write_text("", encoding="utf-8")
        proc = self._run("echo still-ran; exit 2", **{heavy.ENV_LOG_DIR: str(blocker / "x")})
        self.assertEqual(proc.returncode, 2)
        self.assertIn("still-ran", proc.stdout)
        self.assertIn("log dir unavailable", proc.stderr)


@unittest.skipUnless(os.name == "nt", "slot-owned Gradle daemons exist on Windows only")
class GradleDaemonTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="heavy-gradle-")
        self.addCleanup(temporary.cleanup)
        self.dir = Path(temporary.name)

    def spawn(self, code="input()"):
        child = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        for cleanup in (child.stdout.close, child.stdin.close, lambda: child.wait(5), child.kill):
            self.addCleanup(cleanup)
        return child

    def test_only_an_identified_unsandboxed_client_gets_the_private_daemon(self):
        import watchdog

        claude, codex = (11, 1), (22, 2)
        cases = (("claude", claude, {"claude-code": claude}, {}, True),
                 ("codex inside claude", codex, {"claude-code": claude, "codex": codex}, {}, False),
                 ("unidentified", None, {}, {}, False),
                 ("switched off", claude, {"claude-code": claude}, {heavy.ENV_GRADLE_DAEMON: "0"}, False))
        for name, nearest, clients, env, expected in cases:
            with self.subTest(name), mock.patch.dict(os.environ, env), mock.patch.object(
                    watchdog, "client_process", lambda client: nearest if client == "heavy" else clients.get(client)):
                self.assertEqual(heavy.gradle_registry(1) is not None, expected)

    def test_deadline_ends_the_private_daemon_and_normal_completion_keeps_it(self):
        import heavy_windows

        for command, seconds, calls in (("echo ok", 30, 0), ("sleep 20", 0.3, 1)):
            with self.subTest(command=command), mock.patch.object(
                    heavy_windows, "stop_gradle_daemons", return_value=1) as stop, \
                    contextlib.redirect_stderr(io.StringIO()):
                execution = heavy.Execution(self.dir, command)
                execution.operation, execution.seconds = "gradle", seconds
                execution.gradle_registry = self.dir / "slot-0"
                with open(self.dir / "out.log", "wb") as out:
                    heavy._run_child("bash", command, out=out, execution=execution)
                self.assertEqual(stop.call_count, calls)

    def test_stops_registered_daemons_with_workers_but_no_reused_pid_or_stranger(self):
        import heavy_windows

        folder = self.dir / "9.9"
        folder.mkdir()
        stale = folder / "stale"
        stale.write_text("")
        time.sleep(1.5)
        worker = "import subprocess,sys;c=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);print(c.pid,flush=True);input()"
        daemon, reused, stranger = self.spawn(worker), self.spawn(), self.spawn()
        worker_pid = int(daemon.stdout.readline())
        worker_born = heavy_windows.process_born(worker_pid)
        (folder / f"daemon-{daemon.pid}.out.log").write_text("")
        stale.rename(folder / f"daemon-{reused.pid}.out.log")  # an older daemon had this PID
        real = heavy_windows.process_parents()
        named = {pid: (parent, "java.exe" if pid in (daemon.pid, reused.pid, stranger.pid) else name)
                 for pid, (parent, name) in real.items()}
        with mock.patch.object(heavy_windows, "process_parents", return_value=named):
            self.assertEqual(heavy_windows.stop_gradle_daemons(self.dir), 1)
        self.assertEqual(heavy_windows.process_born(daemon.pid), 0)  # ended before the slot is released
        self.assertNotEqual(heavy_windows.process_born(worker_pid), worker_born)
        self.assertIsNone(reused.poll())
        self.assertIsNone(stranger.poll())


class HookTests(unittest.TestCase):
    def test_gradle_and_python_tests_are_wrapped_once(self):
        for tool, command in (("PowerShell", r".\gradlew.bat testDebugUnitTest"),
                              ("Bash", "./gradlew lint"), ("Bash", "python -m unittest discover tests")):
            wrapped = heavy.wrapped_or_none(tool, command)
            self.assertIsNotNone(wrapped)
            self.assertIsNone(heavy.wrapped_or_none(tool, wrapped))

    def _hook(self, stdin):
        return subprocess.run([sys.executable, str(HEAVY), "hook"], input=stdin,
                              capture_output=True, text=True, timeout=RUN_TIMEOUT)

    def _payload(self, command, tool="Bash", **tool_input):
        return json.dumps({"tool_name": tool, "tool_input": {"command": command, **tool_input}})

    def test_heavy_bash_is_wrapped(self):
        result = self._hook(self._payload("npm test", timeout=5000))
        self.assertEqual(result.returncode, 0)
        out = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", out)
        self.assertEqual(out["updatedInput"]["timeout"], 600000)
        wrapped = out["updatedInput"]["command"]
        self.assertIn("heavy.py", wrapped)
        self.assertIn("--shell bash -- 'npm test'", wrapped)
        self.assertNotIn("\\", wrapped)

    def test_bash_quotes_are_escaped(self):
        wrapped = json.loads(self._hook(self._payload("npm test -- -t 'a b'")).stdout)[
            "hookSpecificOutput"]["updatedInput"]["command"]
        self.assertIn("--shell bash -- 'npm test -- -t '\"'\"'a b'\"'\"''", wrapped)

    def test_powershell_form(self):
        result = self._hook(self._payload("npm run build -- --name 'x'", tool="PowerShell"))
        wrapped = json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertTrue(wrapped.startswith("$env:AW_HEAVY_CMD = 'npm run build -- --name ''x'''; & \""))
        self.assertTrue(wrapped.endswith("--shell powershell --from-env"))

    def test_wrap_cli_for_plugins(self):
        def wrap(command):
            return subprocess.run([sys.executable, str(HEAVY), "wrap", "bash"], input=command,
                                  capture_output=True, text=True, timeout=RUN_TIMEOUT).stdout
        self.assertIn("--shell bash -- 'npm test'", wrap("npm test"))
        self.assertEqual(wrap("git status"), "")
        self.assertEqual(wrap(wrap("npm test")), "")

    def test_unicode_command_survives_the_hook(self):
        command = f"printf '%s' '{UNICODE_TEXT}' > out.md && npm test"
        wrapped = _hook_wrapped("Bash", command)
        self.assertIn(UNICODE_TEXT, wrapped)
        self.assertNotIn("\ufffd", wrapped)
        self.assertEqual(wrapped.encode("utf-8", "strict").decode("utf-8"), wrapped)  # no lone surrogates

    def test_unicode_powershell_command_survives_the_hook(self):
        command = f"Set-Content out.md \"{UNICODE_TEXT}\"; npm test"
        wrapped = _hook_wrapped("PowerShell", command)
        # Every single-quote character PowerShell recognizes (' ‘ ’ ‚ ‛) is doubled in the literal.
        literal = command.replace("‘", "‘‘").replace("’", "’’")
        self.assertTrue(wrapped.startswith(f"$env:{heavy.ENV_CMD} = '{literal}'; "), wrapped)

    def test_invalid_utf8_stdin_leaves_the_command_unwrapped(self):
        payload = b'{"tool_name": "Bash", "tool_input": {"command": "npm test \xff"}}'
        result = subprocess.run([sys.executable, str(HEAVY), "hook"], input=payload,
                                capture_output=True, timeout=RUN_TIMEOUT)
        self.assertEqual((result.returncode, result.stdout), (0, b""))
        self.assertIn(b"not valid UTF-8", result.stderr)

    def test_wrap_cli_keeps_unicode(self):
        command = f"printf '%s' '{UNICODE_TEXT}' && npm test"
        result = subprocess.run([sys.executable, str(HEAVY), "wrap", "bash"],
                                input=command.encode("utf-8"), capture_output=True,
                                timeout=RUN_TIMEOUT)
        self.assertIn(UNICODE_TEXT, result.stdout.decode("utf-8"))
        bad = subprocess.run([sys.executable, str(HEAVY), "wrap", "bash"],
                             input=b"npm test \xff", capture_output=True, timeout=RUN_TIMEOUT)
        self.assertEqual((bad.returncode, bad.stdout), (0, b""))

    def test_non_heavy_is_silent(self):
        result = self._hook(self._payload("ls -la"))
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_already_wrapped_is_silent(self):
        result = self._hook(self._payload('python "/x/heavy.py" run --shell bash -- \'npm test\''))
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_background_request_survives_wrapping_without_a_client_timeout(self):
        """updatedInput replaces the whole input: a lost flag ran the build in the foreground."""
        for tool in ("Bash", "PowerShell"):
            with self.subTest(tool=tool):
                result = self._hook(self._payload("./gradlew assembleDebug", tool, run_in_background=True,
                                                  timeout=5000, description="Build"))
                updated = json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]
                self.assertIn("heavy.py", updated.pop("command"))
                self.assertEqual(updated, {"run_in_background": True, "description": "Build"})

    def test_garbage_stdin_is_silent(self):
        for stdin in ("not json", "", "[]", '{"tool_name": "Bash"}', '{"tool_name":"Bash","tool_input":{"command":5}}'):
            with self.subTest(stdin=stdin):
                result = self._hook(stdin)
                self.assertEqual((result.returncode, result.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
