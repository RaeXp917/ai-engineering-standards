"""Deterministic lifecycle, privacy and cross-session regression coverage."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "bin"))
import watchdog


def adapter(name):
    filename = {"claude-code": "watchdog_claude.py", "codex": "watchdog_codex.py"}[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "adapters" / name / "bin" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LIVE = (os.getpid(), watchdog.process_born(os.getpid()) or 1)


def watchdog_processes():
    if os.name != "nt":
        return {}
    from heavy_windows import process_parents

    return process_parents()


def spawn_idle(test, stop=False):
    """(pid, start time) of a throwaway process owned by the test."""
    child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    test.addCleanup(child.stdin.close)
    test.addCleanup(child.wait, 5)
    test.addCleanup(child.kill)
    born = watchdog.process_born(child.pid) or 1
    if stop:
        child.kill()
        child.wait(5)
    return child.pid, born


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="watchdog-test-")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.store = watchdog.Store(self.folder)
        self.now = 100.0

    def event(self, state, *, client="claude-code", session="session-1", activity="call-1",
              operation="shell", command="", **kwargs):
        self.store.record(client, "private-project", session, activity, operation, state,
                          command=command, now=self.now, **kwargs)

    def observe(self, client, event, **fields):
        payload = {"session_id": "session-1", "cwd": "private-project", "hook_event_name": event, **fields}
        with patch.object(watchdog, "emit", side_effect=lambda *args, **kw:
                          self.store.record(*args, **kw, now=self.now)):
            adapter(client).observe(payload)

    def test_native_permission_hooks_correlate_missing_call_id(self):
        for client in ("claude-code", "codex"):
            with self.subTest(client=client):
                tool = {"tool_name": "Bash", "tool_input": {"command": "python -m unittest"}}
                self.observe(client, "PreToolUse", tool_use_id="call-1", **tool)
                self.observe(client, "PermissionRequest", **tool)
                self.observe(client, "PermissionRequest", **tool)
                if client == "claude-code":
                    self.observe(client, "Notification", notification_type="permission_prompt")
                pending = self.store.tick(self.now)
                self.assertEqual([(n["client"], n["state"]) for n in pending], [(client, "WAITING_PERMISSION")])
                self.store.delivered(pending, True, self.now)
                self.observe(client, "PostToolUse", tool_use_id="call-1", **tool)
                self.assertEqual(self.store.tick(self.now + watchdog.REMINDER_SECONDS), [])
                self.assertIn("COMPLETED", [r["state"] for r in self.store.status() if r["client"] == client])

    def test_permission_denial_and_turn_end_resolve_waiting(self):
        self.observe("claude-code", "PermissionRequest", tool_name="Bash", tool_input={"command": "echo hi"})
        self.observe("claude-code", "PostToolUseFailure", tool_name="Bash", tool_use_id="denied-call",
                     tool_input={"command": "echo hi"}, is_interrupt=True)
        self.observe("codex", "PermissionRequest", tool_name="apply_patch")
        self.observe("codex", "Stop")
        self.assertFalse(any(row["state"] in watchdog.WAITING for row in self.store.status()))
        self.assertEqual(self.store.tick(self.now), [])

    def test_open_wait_notifications_are_immediate_and_reminded_once(self):
        self.event("WAITING_PERMISSION")
        self.event("WAITING_INPUT", activity="form")
        notices = self.store.tick(self.now)
        self.assertEqual(len(notices), 2)
        self.store.delivered(notices, True, self.now)
        self.event("WAITING_PERMISSION")
        self.assertEqual(self.store.tick(self.now + watchdog.REMINDER_SECONDS - 1), [])
        reminder_time = self.now + watchdog.REMINDER_SECONDS
        reminders = self.store.tick(reminder_time)
        self.assertEqual(len(reminders), 2)
        self.store.delivered(reminders, True, reminder_time)
        self.assertEqual(self.store.tick(reminder_time + 800), [])
        self.assertEqual({r["state"] for r in self.store.status()}, watchdog.WAITING)

    def test_idle_finished_and_healthy_progress_are_not_stalls(self):
        self.event("IDLE", activity="turn")
        self.event("RUNNING", client="heavy", session="build", operation="gradle", command="gradlew assemble")
        for _ in range(10):
            self.now += 300
            self.event("PROGRESS", client="heavy", session="build", operation="gradle")
            self.assertEqual(self.store.tick(self.now), [])
        self.assertEqual({row["state"] for row in self.store.status()}, {"RUNNING", "IDLE"})

    def queued(self, state, host, *, run="run", command="gradlew test", now=None, **kwargs):
        """One observation from a queued command enclosed by the client process `host`."""
        return self.store.record("heavy", "private-project", run, "queue", "gradle", state, command=command,
                                 now=self.now if now is None else now, host=host, process=LIVE, **kwargs)

    def states(self, client="claude-code"):
        return sorted(row["state"] for row in self.store.status() if row["client"] == client)

    def test_queue_wait_and_provisionally_running_tool_are_distinguished(self):
        cmd = "gradlew assemble"
        self.event("RUNNING", operation="gradle", command=cmd, host=LIVE)
        self.queued("QUEUED", LIVE, command=cmd, queue_limit=900)
        self.assertEqual(self.store.tick(self.now + 800), [])
        self.assertEqual({row["state"] for row in self.store.status()}, {"QUEUED", "RUNNING"})

    def test_missing_result_and_explicit_api_failure_stay_distinct(self):
        self.observe("codex", "PreModelRequest")
        self.observe("claude-code", "PreToolUse", tool_name="Read", tool_use_id="missing",
                     tool_input={"file_path": "Main.kt"})
        alerts = self.store.tick(self.now + watchdog.OPERATION_IDLE["model"])
        self.assertEqual({alert["state"] for alert in alerts}, {"SUSPECTED_STALL"})
        self.observe("codex", "PostModelRequest", status="failed", error="private API payload")
        self.assertIn("FAILED", {row["state"] for row in self.store.status() if row["client"] == "codex"})

    def test_equivalent_failures_alert_once_until_success_or_window_expiry(self):
        for attempt in range(4):
            activity = f"attempt-{attempt}"
            self.event("RUNNING", activity=activity, command="gradlew test")
            self.event("FAILED", activity=activity, command="gradlew test")
            notices = self.store.tick(self.now)
            expected = [[], [], ["REPEATED_FAILURE"], []]
            self.assertEqual([row["notice"] for row in notices], expected[attempt])
            self.store.delivered(notices, True, self.now)
            self.now += 1

    def test_opencode_model_failure_repetition_uses_fixed_fingerprint(self):
        fields = {"cwd": "private-project", "session": "session-1", "activity": "model-step"}
        with patch.object(watchdog, "emit", side_effect=lambda *args, **kw:
                          self.store.record(*args, **kw, now=self.now)):
            for attempt in range(watchdog.REPEAT_LIMIT):
                watchdog.opencode_event({**fields, "state": "RUNNING"})
                watchdog.opencode_event({**fields, "state": "FAILED", "error": "private-provider-data"})
                self.now += 1
                if attempt == 0:
                    self.assertEqual(self.store.tick(self.now), [])  # the failed turn raises the alert
        self.assertEqual(self.store.tick(self.now)[0]["notice"], "REPEATED_FAILURE")
        self.assertNotIn(b"private-provider-data", (self.folder / "state.sqlite3").read_bytes())

    def test_tool_activity_keeps_a_long_turn_and_a_foreground_agent_healthy(self):
        self.event("RUNNING", activity="turn", operation="model")
        self.event("RUNNING", activity="agent", operation=watchdog.operation_for("Agent"))
        for step in range(10):
            self.now += 300
            self.event("RUNNING", activity=f"step-{step}", operation="file")
            self.event("COMPLETED", activity=f"step-{step}", operation="file")
            self.assertEqual(self.store.tick(self.now), [])
        silent = self.store.tick(self.now + watchdog.OPERATION_IDLE["agent"])
        self.assertEqual({row["notice"] for row in silent}, {"SUSPECTED_STALL"})

    def test_guard_refusal_and_normal_turn_end_leave_no_stall(self):
        for client in ("claude-code", "codex"):
            with self.subTest(client=client):
                self.observe(client, "UserPromptSubmit")
                self.observe(client, "PreToolUse", tool_name="Bash", tool_use_id="refused",
                             tool_input={"command": "git reset --hard"})
                self.observe(client, "PreToolUse", tool_name="Bash", tool_use_id="refused-by-another-hook",
                             tool_input={"command": "git status"})
                self.assertEqual(sum(row["client"] == client for row in self.store.status()), 2)
                self.observe(client, "Stop")
                self.assertEqual(self.store.tick(self.now + 5000), [])

    def test_supervisor_ends_after_an_update_and_runs_only_once(self):
        with patch.object(watchdog, "script_version", side_effect=[1, 1, 2]), \
                patch.object(watchdog, "POLL_SECONDS", 0):
            self.assertTrue(watchdog.supervise(self.store))
        with watchdog.supervisor_lock(self.store):
            self.assertIsNone(watchdog.supervisor_lock(self.store))

    def test_queued_start_resolves_its_own_approval(self):
        self.event("WAITING_PERMISSION", command="gradlew test", host=LIVE)
        self.store.delivered(self.store.tick(self.now), True, self.now)
        self.queued("QUEUED", LIVE, queue_limit=480)
        self.assertEqual(self.states(), ["RUNNING"])
        self.assertEqual(self.store.tick(self.now + watchdog.REMINDER_SECONDS), [])

    def test_identical_command_of_another_agent_leaves_a_pending_approval_alone(self):
        """Agent A waits for approval. Agent B, in the same project, runs the very same command."""
        second = spawn_idle(self)
        cases = {"another client process": {"host": second}, "no proven client": {"host": None},
                 "another agent in the same process": {"host": LIVE, "sibling": True}}
        for index, (name, case) in enumerate(cases.items()):
            with self.subTest(name):
                command = f"gradlew test{index}"
                waiting = {"session": f"a-{index}", "activity": "call-a", "command": command, "host": LIVE}
                self.event("WAITING_PERMISSION", **waiting)
                self.store.delivered(self.store.tick(self.now), True, self.now)
                if case.get("sibling"):  # a subagent shares the session of its parent
                    self.event("RUNNING", **{**waiting, "activity": "call-b"})
                elif case["host"]:
                    self.event("RUNNING", **{**waiting, "session": f"b-{index}", "host": case["host"]})
                for state in ("QUEUED", "RUNNING", "PROGRESS", "COMPLETED"):
                    self.queued(state, case["host"], run=f"run-{index}", command=command)
                reminders = self.store.tick(self.now + watchdog.REMINDER_SECONDS)
                self.assertEqual([row["state"] for row in reminders], ["WAITING_PERMISSION"])
                self.store.delivered(reminders, True, self.now + watchdog.REMINDER_SECONDS)

    def test_identical_command_of_another_agent_does_not_hide_a_stall(self):
        second = spawn_idle(self)
        self.event("RUNNING", session="a", operation="gradle", command="gradlew test", host=LIVE)
        later = self.now + watchdog.OPERATION_IDLE["gradle"]
        self.store.record("claude-code", "private-project", "b", "call", "gradle", "RUNNING",
                          command="gradlew test", now=later - 1, host=second)
        self.queued("RUNNING", second, now=later - 1)
        stalled = self.store.tick(later)
        self.assertEqual([(row["session"], row["state"]) for row in stalled],
                         [(watchdog.identifier("a"), "SUSPECTED_STALL")])
        later += watchdog.OPERATION_IDLE["gradle"] - 2
        self.queued("PROGRESS", second, now=later)
        self.assertEqual(len(self.store.tick(later + 2)), 1)  # B's own healthy build stays covered

    def test_failures_of_separate_agents_are_not_one_retry_loop(self):
        second = spawn_idle(self)
        counts = [self.queued("FAILED", host, run=f"run-{index}")
                  for index, host in enumerate((LIVE, second, LIVE, second, LIVE))]
        self.assertEqual(counts, [1, 1, 2, 2, 3])
        counts = []
        for index, session in enumerate(("a", "b", "a")):  # two sessions served by one client process
            call = {"session": session, "activity": f"call-{index}", "command": "gradlew lint", "host": LIVE}
            self.event("RUNNING", **call)
            self.queued("RUNNING", LIVE, run=f"shared-{index}", command="gradlew lint")
            counts.append(self.queued("FAILED", LIVE, run=f"shared-{index}", command="gradlew lint"))
            self.event("COMPLETED", **{**call, "command": ""})
        self.assertEqual(counts, [1, 1, 2])

    def test_session_of_an_ended_process_is_cleared_and_others_are_kept(self):
        ended = spawn_idle(self, stop=True)
        reused = (LIVE[0], LIVE[1] - 1)  # the PID now belongs to a process that started later
        self.event("WAITING_PERMISSION", session="ended", host=ended)
        self.event("WAITING_INPUT", session="reused", host=reused)
        self.event("WAITING_PERMISSION", session="live", host=LIVE)
        self.event("WAITING_PERMISSION", session="unknown")
        self.queued("RUNNING", None)
        pending = {row["session"] for row in self.store.tick(self.now)}
        self.assertEqual(pending, {watchdog.identifier("live"), watchdog.identifier("unknown")})
        self.assertEqual(self.states(), ["CANCELLED"] * 2 + ["WAITING_PERMISSION"] * 2)
        self.assertEqual(self.states("heavy"), ["RUNNING"])

    def test_unreadable_process_is_never_treated_as_ended(self):
        self.event("WAITING_PERMISSION", host=(LIVE[0], 1))
        with patch.object(watchdog, "process_born", return_value=None):
            self.assertEqual(len(self.store.tick(self.now)), 1)

    def test_age_alone_never_resolves_a_wait(self):
        self.event("WAITING_PERMISSION", session="live", host=LIVE)
        self.event("WAITING_INPUT", session="unknown")
        self.event("COMPLETED", session="old", host=LIVE)
        self.store.tick(self.now + 10 * watchdog.RETENTION_SECONDS, prune=True)
        self.assertEqual(self.states(), ["WAITING_INPUT", "WAITING_PERMISSION"])
        self.event("WAITING_PERMISSION", session="live", activity="call-2", host=LIVE)
        self.assertEqual(self.states().count("WAITING_PERMISSION"), 2)

    def test_resuming_after_a_crash_drops_the_calls_of_the_ended_process(self):
        self.event("WAITING_PERMISSION", host=spawn_idle(self, stop=True))
        self.event("IDLE", activity="turn", operation="model", host=LIVE)
        self.assertEqual(self.store.tick(self.now), [])
        self.assertEqual(self.states(), ["CANCELLED", "IDLE"])

    @unittest.skipUnless(os.name == "nt" or sys.platform.startswith("linux"), "process identity source")
    def test_client_process_is_the_nearest_enclosing_client(self):
        me = (os.getppid(), watchdog.process_born(os.getppid()))
        name = watchdog.process_parent(*((me[0], watchdog_processes())))[1].lower().removesuffix(".exe")
        watchdog.client_process.cache_clear()
        self.addCleanup(watchdog.client_process.cache_clear)
        with patch.dict(watchdog.CLIENT_PROGRAMS, {"codex": name, "opencode": "no-such-client"}):
            self.assertEqual(watchdog.client_process("codex"), me)
            self.assertIsNone(watchdog.client_process("opencode"))

    def test_queued_failures_repeat_across_runs_without_a_second_toast(self):
        counts = []
        for run in range(watchdog.REPEAT_LIMIT):
            self.event("RUNNING", activity=f"tool-{run}", command="gradlew test", host=LIVE)
            self.queued("RUNNING", LIVE, run=f"run-{run}")
            counts.append(self.queued("FAILED", LIVE, run=f"run-{run}"))
            self.event("FAILED", activity=f"tool-{run}", command="gradlew test", host=LIVE)
        self.assertEqual(counts, [1, 2, 3])
        self.assertEqual([(row["client"], row["notice"]) for row in self.store.tick(self.now)],
                         [("claude-code", "REPEATED_FAILURE")])

    def test_failed_delivery_is_retried_a_bounded_number_of_times(self):
        self.event("WAITING_PERMISSION")
        attempts = 0
        for _ in range(8):
            notices = self.store.tick(self.now)
            attempts += len(notices)
            self.store.delivered(notices, False, self.now)
            self.assertEqual(self.store.tick(self.now), [])
            self.now += watchdog.DELIVERY_RETRY_SECONDS
        self.assertEqual(attempts, watchdog.DELIVERY_ATTEMPTS)
        self.assertEqual(self.store.status()[0]["state"], "WAITING_PERMISSION")

    @unittest.skipUnless(os.name == "nt", "Windows notification helper")
    def test_notification_reports_only_an_acknowledged_display(self):
        row = {"notice": "WAITING_INPUT", "operation": "input", "notices": 0, "client": "codex",
               "project": "p", "session": "s"}
        popen, children = subprocess.Popen, []
        for body, expected in (("print('toast')", "toast"), ("print('window',flush=True);time.sleep(1)", "window"),
                               ("sys.exit(1)", ""), ("time.sleep(30)", "")):
            def helper(_argv, **kwargs):
                code = f"import sys,time;sys.stdin.read();{body}"
                children.append(popen([sys.executable, "-c", code], **kwargs))
                return children[-1]
            with self.subTest(body=body), patch.object(watchdog.subprocess, "Popen", helper), \
                    patch.object(watchdog, "NOTIFY_SECONDS", 1.5):
                self.assertEqual(watchdog.native_notifications([row]), expected)
                children[-1].wait(timeout=5)  # a silent helper was killed, a window outlives the call

    def test_parallel_clients_and_sessions_do_not_collide(self):
        clients = [("claude-code", "same-id"), ("codex", "same-id"), ("opencode", "another-id")]
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(self.event, "WAITING_PERMISSION", client=c, session=s) for c, s in clients]
            for future in futures:
                future.result()
        self.event("CANCELLED", client="codex", session="same-id")
        self.assertEqual({r["client"] for r in self.store.tick(self.now)}, {"claude-code", "opencode"})

    def test_no_payload_paths_or_identifiers_in_storage_or_notification(self):
        sentinel = "PRIVATE-DEVICE-TOKEN-329310"
        tool = {"tool_name": "Bash", "tool_use_id": sentinel, "tool_input": {"command": f"echo {sentinel}"}}
        self.observe("claude-code", "PermissionRequest", transcript_path=sentinel, **tool)
        pending = self.store.tick(self.now)
        self.assertEqual(len(pending), 1)
        self.assertNotIn(sentinel, json.dumps(pending))
        self.assertNotIn("private-project", json.dumps(pending))
        self.assertNotIn(sentinel.encode(), (self.folder / "state.sqlite3").read_bytes())
        self.assertNotIn(b"private-project", (self.folder / "state.sqlite3").read_bytes())

    @unittest.skipUnless(shutil.which("node"), "Node is required for the OpenCode adapter fixture")
    def test_opencode_v2_distinguishes_permission_replies_and_input_forms(self):
        src = ROOT / "adapters" / "opencode" / "plugins" / "heavy-queue.js"
        module = self.folder / "fixture.mjs"
        content = src.read_text("utf-8")
        for marker in ("__PYTHON__", "__HEAVY__", "__WATCHDOG__"):
            content = content.replace(marker, '"unused-in-mapping-test"')
        module.write_text(content, encoding="utf-8")
        driver = self.folder / "driver.mjs"
        driver.write_text('import { lifecycleEvent } from "./fixture.mjs";\n'
                          'let raw = ""; for await (const chunk of process.stdin) raw += chunk;\n'
                          'console.log(JSON.stringify(JSON.parse(raw).map(lifecycleEvent)));\n', encoding="utf-8")
        events = [{"type": "permission.asked", "data": {"id": "p", "sessionID": "s", "action": "question"}},
                  {"type": "permission.replied", "data": {"requestID": "p", "sessionID": "s", "reply": "once"}},
                  {"type": "form.created", "data": {"form": {"id": "f", "sessionID": "s"}}},
                  {"type": "form.replied", "data": {"id": "f", "sessionID": "s"}},
                  {"type": "session.execution.failed", "data": {"sessionID": "s"}}]
        result = subprocess.run(["node", str(driver)], input=json.dumps(events), text=True, capture_output=True,
                                check=True, timeout=5)
        observations = json.loads(result.stdout)
        self.assertEqual([entry["state"] for entry in observations],
                         ["WAITING_PERMISSION", "COMPLETED", "WAITING_INPUT", "COMPLETED", "FAILED"])
        self.assertEqual([entry.get("activity") for entry in observations], ["p", "p", "f", "f", None])


if __name__ == "__main__":
    unittest.main()
