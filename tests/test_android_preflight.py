"""Android prerequisite checks use isolated artifacts, fake tools and a fake clock."""

import errno
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

BIN = Path(__file__).resolve().parents[1] / "core" / "bin"
sys.path.insert(0, str(BIN))
import android_preflight as preflight


class AndroidPreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="android-preflight-test-")
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        suffix = ".exe" if os.name == "nt" else ""
        wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
        for name in ("settings.gradle.kts", wrapper, "gradle/wrapper/gradle-wrapper.jar",
                     "gradle/wrapper/gradle-wrapper.properties", "sdk/platform-tools/adb" + suffix,
                     "sdk/platforms/android-36/android.jar", "sdk/build-tools/36.0.0/aapt2" + suffix,
                     "jdk/bin/java" + suffix, "app/build/outputs/apk/debug/app-debug.apk"):
            path = self.project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        self.metadata = self.project / "app/build/outputs/apk/debug/output-metadata.json"
        self.artifact = {"applicationId": "example.app", "variantName": "debug",
                         "elements": [{"outputFile": "app-debug.apk"}]}
        self.metadata.write_text(json.dumps(self.artifact), encoding="utf-8")
        self.options = preflight.Options(
            project=self.project, sdk=self.project / "sdk", serial="selected-device",
            metadata=self.metadata, variant="debug", application_id="example.app",
            runner="example.app.test/androidx.test.runner.AndroidJUnitRunner",
            runtime_authorized=True, backend_ready=True, test_data_ready=True,
            dialogs_reviewed=True, success_criteria="assertion completed",
        )
        self.calls = []
        self.notifications = []
        self.outputs = {
            ("version",): "Android Debug Bridge version 1.0.41",
            ("devices", "-l"): "List of devices attached\nselected-device\tdevice product:test\nother-device\tdevice\n",
            ("get-state",): "device",
            ("shell", "getprop", "sys.boot_completed"): "1",
            ("shell", "dumpsys", "window", "windows"): "mCurrentFocus=Window{123 u0 example.app/.MainActivity}",
            ("shell", "pm", "list", "instrumentation"): "instrumentation:example.app.test/androidx.test.runner.AndroidJUnitRunner (target=example.app)",
            ("shell", "am", "get-current-user"): "0",
            ("shell", "dumpsys", "package", "example.app"): "  User 0: installed=true\n    runtime permissions:\n      android.permission.CAMERA: granted=true, flags=[]\n      android.permission.RECORD_AUDIO: granted=false, flags=[]",
        }
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"JAVA_HOME": str(self.project / "jdk")}).start()
        patch.object(preflight, "_server_version", return_value=41).start()

    def fake_run(self, argv, timeout):
        self.calls.append((argv, timeout))
        args = argv[1:]
        if args == ["-version"]:
            output = ""
        else:
            if args[:2] == ["-s", self.options.serial]:
                args = args[2:]
            output = self.outputs[tuple(args)]
        return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

    def check(self, **changes):
        return preflight.run_preflight(
            replace(self.options, **changes), run=self.fake_run, now=lambda: 0,
            notify=lambda project, reason: self.notifications.append((project, reason)),
        )

    def test_ready_checks_exact_artifact_runner_and_serial(self):
        code, result = self.check()
        self.assertEqual(code, 0)
        self.assertEqual(result["state"], "PREFLIGHT_PASSED")
        self.assertIn("instrumentation", result["checks"])
        self.assertEqual(self.notifications, [(self.project, None)])
        for argv, timeout in self.calls:
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, self.options.command_timeout)
            if argv[1:] not in (["-version"], ["version"], ["devices", "-l"]):
                self.assertEqual(argv[1:3], ["-s", "selected-device"])
        operations = " ".join(" ".join(argv) for argv, _ in self.calls)
        for mutation in ("wait-for-device", "kill-server", "install", "pm grant", "pm clear", "settings put"):
            self.assertNotIn(mutation, operations)

    def test_missing_offline_and_unauthorized_devices_notify_and_exit(self):
        for state, reason in (("missing", "device-missing"), ("offline", "device-offline"),
                              ("unauthorized", "device-authorization")):
            with self.subTest(state=state):
                self.calls.clear()
                self.notifications.clear()
                self.outputs[("devices", "-l")] = "other-device\tdevice\n"
                if state != "missing":
                    self.outputs[("devices", "-l")] += "selected-device\t" + state
                code, result = self.check()
                self.assertEqual(code, preflight.EXIT_BLOCKED)
                self.assertEqual(result["state"], "WAITING_INPUT")
                self.assertEqual(result["reason"], reason)
                self.assertEqual(self.notifications, [(self.project, reason)])
                self.assertEqual(len(self.calls), 3)

    def test_boot_blocked_is_reported_without_polling(self):
        self.outputs[("shell", "getprop", "sys.boot_completed")] = "0"
        code, result = self.check()
        self.assertEqual((code, result["reason"]), (preflight.EXIT_BLOCKED, "device-boot"))
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(self.notifications[-1][1], "device-boot")

    def test_connection_lost_during_preflight_does_not_select_another_device(self):
        self.outputs[("get-state",)] = "offline"
        code, result = self.check()
        self.assertEqual(result["reason"], "device-offline")
        self.assertEqual(code, preflight.EXIT_BLOCKED)
        self.assertEqual(self.calls[-1][0][1:], ["-s", "selected-device", "get-state"])

    def test_focused_permission_dialog_requires_owner_even_with_attestation(self):
        self.outputs[("shell", "dumpsys", "window", "windows")] = "mCurrentFocus=Window{123 u0 com.android.permissioncontroller/.permission.ui.GrantPermissionsActivity}"
        code, result = self.check()
        self.assertEqual((code, result["reason"]), (preflight.EXIT_BLOCKED, "device-dialog"))
        self.assertEqual(self.notifications[-1][1], "device-dialog")

    def test_unfocused_permission_window_does_not_block_preflight(self):
        self.outputs[("shell", "dumpsys", "window", "windows")] += "\nWindow #12 com.android.permissioncontroller/.permission.ui.GrantPermissionsActivity"
        code, result = self.check()
        self.assertEqual((code, result["state"]), (0, "PREFLIGHT_PASSED"))

    def test_missing_authorization_prevents_any_tool_execution(self):
        code, result = self.check(runtime_authorized=False)
        self.assertEqual((code, result["reason"]), (preflight.EXIT_BLOCKED, "runtime-authorization"))
        self.assertEqual(self.calls, [])

    def test_existing_adb_server_must_be_available_and_version_compatible(self):
        for observed, reason in ((OSError("server unavailable"), "adb-server-unavailable"),
                                 (40, "adb-server-version")):
            with self.subTest(observed=observed):
                self.calls.clear()
                with patch.object(preflight, "_server_version") as check:
                    if isinstance(observed, Exception):
                        check.side_effect = observed
                    else:
                        check.return_value = observed
                    code, result = self.check()
                self.assertEqual((code, result["reason"]), (preflight.EXIT_BLOCKED, reason))
                self.assertEqual(len(self.calls), 2)
                self.assertEqual(self.notifications[-1][1], reason)

    def test_missing_dialog_backend_and_data_evidence_requires_owner(self):
        for field, reason in (("dialogs_reviewed", "device-dialog"),
                              ("backend_ready", "backend-prerequisite"),
                              ("test_data_ready", "test-data-prerequisite")):
            with self.subTest(field=field):
                code, result = self.check(**{field: False})
                self.assertEqual(code, preflight.EXIT_BLOCKED)
                self.assertEqual(result["reason"], reason)
                self.assertEqual(self.notifications[-1][1], reason)

    def test_required_granted_and_denied_permission_states_are_checked(self):
        code, _ = self.check(permissions=("android.permission.CAMERA=granted", "android.permission.RECORD_AUDIO=denied"))
        self.assertEqual(code, 0)
        code, result = self.check(permissions=("android.permission.CAMERA=denied",))
        self.assertEqual((code, result["reason"]), (preflight.EXIT_BLOCKED, "permission-state"))

    def test_unknown_permission_state_does_not_count_as_denied(self):
        code, result = self.check(permissions=("android.permission.LOCATION=denied",))
        self.assertEqual((code, result["reason"]), (preflight.EXIT_BLOCKED, "permission-state"))

    def test_permission_from_another_android_user_cannot_satisfy_requirement(self):
        self.outputs[("shell", "dumpsys", "package", "example.app")] += "\n  User 10: installed=true\n      android.permission.CAMERA: granted=false, flags=[]"
        self.outputs[("shell", "am", "get-current-user")] = "10"
        code, result = self.check(permissions=("android.permission.CAMERA=granted",))
        self.assertEqual((code, result["reason"]), (preflight.EXIT_BLOCKED, "permission-state"))

    def test_instrumentation_must_target_selected_application(self):
        self.outputs[("shell", "pm", "list", "instrumentation")] = self.outputs[("shell", "pm", "list", "instrumentation")].replace("target=example.app", "target=other.app")
        code, result = self.check()
        self.assertEqual((code, result["reason"]), (1, "runner-target-mismatch"))

    def test_metadata_must_match_variant_and_application(self):
        for key in ("variantName", "applicationId"):
            with self.subTest(key=key):
                self.metadata.write_text(json.dumps({**self.artifact, key: "other"}), encoding="utf-8")
                code, result = self.check()
                self.assertEqual((code, result["reason"]), (1, "artifact-target-mismatch"))
                self.assertEqual(self.calls, [])

    def test_artifacts_cannot_escape_metadata_directory(self):
        self.metadata.write_text(json.dumps({**self.artifact, "elements": [{"outputFile": "../../../../settings.gradle.kts"}]}), encoding="utf-8")
        code, result = self.check()
        self.assertEqual((code, result["reason"]), (1, "artifact-missing"))

    def test_invalid_metadata_reports_controlled_error(self):
        self.metadata.write_text("invalid JSON containing private data", encoding="utf-8")
        code, result = self.check()
        self.assertEqual((code, result["reason"]), (1, "artifact-metadata-unavailable"))
        self.assertNotIn("private data", json.dumps(result))

    def test_missing_sdk_or_java_is_actionable(self):
        code, result = self.check(sdk=self.project / "absent-sdk")
        self.assertEqual((code, result["reason"]), (1, "sdk-tools-missing"))
        with patch.dict(os.environ, {"JAVA_HOME": str(self.project / "absent-jdk")}):
            code, result = self.check()
        self.assertEqual((code, result["reason"]), (1, "java-missing"))

    def test_subprocess_timeout_is_bounded_and_does_not_retry(self):
        def timeout(argv, limit):
            self.calls.append((argv, limit))
            raise subprocess.TimeoutExpired(argv, limit, output="credential=private")
        code, result = preflight.run_preflight(self.options, run=timeout, now=lambda: 0, notify=lambda *_: None)
        self.assertEqual(code, preflight.EXIT_TIMEOUT)
        self.assertEqual(result["state"], "TIMEOUT")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result["reason"], "command-deadline")
        self.assertNotIn("private", json.dumps(result))

    def test_overall_deadline_limits_individual_command_budget(self):
        ticks = iter((0, 9.5, 10.1))
        code, result = preflight.run_preflight(replace(self.options, deadline=10), run=self.fake_run,
                                             now=lambda: next(ticks), notify=lambda *_: None)
        self.assertEqual(code, preflight.EXIT_TIMEOUT)
        self.assertEqual(self.calls[0][1], 0.5)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result["reason"], "preflight-deadline")

    def test_nonfinite_or_nonpositive_deadlines_prevent_execution(self):
        for value in (0, -1, float("nan"), float("inf")):
            with self.subTest(value=value):
                code, result = self.check(deadline=value)
                self.assertEqual((code, result["reason"]), (1, "invalid-deadline"))
                self.assertEqual(self.calls, [])

    def test_invalid_target_or_permission_contract_prevents_tool_execution(self):
        for changes, reason in (({"application_id": "invalid;command"}, "invalid-target"),
                                ({"runner": "invalid runner"}, "invalid-target"),
                                ({"permissions": ("android.permission.CAMERA=maybe",)}, "invalid-permission"),
                                ({"success_criteria": " "}, "missing-test-contract")):
            with self.subTest(changes=changes):
                code, result = self.check(**changes)
                self.assertEqual((code, result["reason"]), (1, reason))
                self.assertEqual(self.calls, [])

    def test_tool_error_output_is_withheld_from_diagnostics(self):
        def fail(argv, timeout):
            return subprocess.CompletedProcess(argv, 1, stdout="token=private", stderr="device owner name")
        code, result = preflight.run_preflight(self.options, run=fail, now=lambda: 0, notify=lambda *_: None)
        self.assertEqual(code, 1)
        self.assertEqual(result["reason"], "command-failed")
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("owner name", json.dumps(result))

    def test_notifications_use_only_project_and_fixed_reason(self):
        self.outputs[("devices", "-l")] = "private-device-id unauthorized"
        code, result = self.check(serial="private-device-id", success_criteria="private test description")
        self.assertEqual(code, preflight.EXIT_BLOCKED)
        self.assertEqual(self.notifications, [(self.project, "device-authorization")])
        self.assertNotIn("private-device-id", json.dumps(result))
        self.assertNotIn("private test description", json.dumps(result))


class DiagnosticSocket:
    def __init__(self, response, fragment=None):
        self.response = bytearray(response)
        self.fragment = fragment
        self.sent = []
        self.requested = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def settimeout(self, timeout):
        if timeout <= 0:
            raise AssertionError("Every socket operation needs a positive timeout.")

    def sendall(self, value):
        self.sent.append(value)

    def recv(self, size):
        self.requested.append(size)
        if self.fragment is not None:
            size = min(size, self.fragment)
        data = bytes(self.response[:size])
        del self.response[:size]
        return data


class BoundedAndroidDiagnosticTests(unittest.TestCase):
    def frame(self, channel, data):
        return struct.pack("<BI", channel, len(data)) + data

    def shell(self, response):
        return DiagnosticSocket(b"OKAYOKAY" + response)

    def test_device_queries_use_existing_server_without_launching_native_client(self):
        devices = b"selected-device\tdevice\n"
        connection = DiagnosticSocket(b"OKAY" + f"{len(devices):04x}".encode() + devices)
        with patch.object(preflight.socket, "create_connection", return_value=connection) as connect, \
                patch.object(preflight.subprocess, "Popen") as launch:
            result = preflight._run(["adb", "devices", "-l"], 2)
        self.assertEqual(result.stdout, devices.decode())
        self.assertEqual(connection.sent, [b"000chost:devices"])
        self.assertTrue(connection.closed)
        connect.assert_called_once_with(("127.0.0.1", preflight.ADB_SERVER_PORT), timeout=2)
        launch.assert_not_called()

    def test_host_version_check_is_read_only_and_bounded(self):
        connection = DiagnosticSocket(b"OKAY00040029")
        with patch.object(preflight.socket, "create_connection", return_value=connection):
            self.assertEqual(preflight._server_version(2), 41)
        self.assertEqual(connection.sent, [b"000chost:version"])
        self.assertTrue(connection.closed)

    def test_selected_transport_and_shell_exit_code_are_preserved(self):
        connection = self.shell(self.frame(1, b"1") + self.frame(2, b"warning") + self.frame(3, b"\x07"))
        with patch.object(preflight.socket, "create_connection", return_value=connection):
            result = preflight._run(["adb", "-s", "selected-device", "shell", "getprop", "sys.boot_completed"], 2)
        self.assertEqual((result.returncode, result.stdout), (7, "1"))
        self.assertTrue(connection.sent[0].endswith(b"host:transport:selected-device"))
        self.assertTrue(connection.sent[1].endswith(b"shell,v2,raw:getprop sys.boot_completed"))
        self.assertTrue(connection.closed)

    def test_fragmented_socket_frames_are_reassembled(self):
        connection = DiagnosticSocket(b"OKAYOKAY" + self.frame(1, b"complete") + self.frame(3, b"\x00"), fragment=2)
        with patch.object(preflight.socket, "create_connection", return_value=connection):
            result = preflight._run(["adb", "-s", "selected-device", "shell", "getprop", "sys.boot_completed"], 2)
        self.assertEqual((result.returncode, result.stdout), (0, "complete"))

    def test_oversized_device_frame_is_rejected_before_body_allocation(self):
        connection = self.shell(struct.pack("<BI", 1, preflight.MAX_DIAGNOSTIC_BYTES + 1))
        with patch.object(preflight.socket, "create_connection", return_value=connection), \
                self.assertRaises(OSError) as raised:
            preflight._run(["adb", "-s", "selected-device", "shell", "dumpsys", "window", "windows"], 2)
        self.assertEqual(raised.exception.errno, errno.EFBIG)
        self.assertLessEqual(max(connection.requested), preflight.ADB_FRAME_HEADER_BYTES)
        self.assertTrue(connection.closed)

    def test_stderr_and_stdout_share_the_capture_limit(self):
        connection = self.shell(self.frame(1, b"x" * 20) + self.frame(2, b"y" * 20))
        with patch.object(preflight, "MAX_DIAGNOSTIC_BYTES", 32), \
                patch.object(preflight.socket, "create_connection", return_value=connection), \
                self.assertRaises(OSError) as raised:
            preflight._run(["adb", "-s", "selected-device", "shell", "dumpsys", "window", "windows"], 2)
        self.assertEqual(raised.exception.errno, errno.EFBIG)
        self.assertTrue(connection.closed)

    def test_exact_capture_limit_accepts_the_exit_frame(self):
        connection = self.shell(self.frame(1, b"x" * 32) + self.frame(3, b"\x00"))
        with patch.object(preflight, "MAX_DIAGNOSTIC_BYTES", 32), \
                patch.object(preflight.socket, "create_connection", return_value=connection):
            result = preflight._run(["adb", "-s", "selected-device", "shell", "dumpsys", "window", "windows"], 2)
        self.assertEqual((result.returncode, result.stdout), (0, "x" * 32))

    def test_interrupted_response_cannot_count_as_success(self):
        connection = self.shell(self.frame(1, b"1"))
        with patch.object(preflight.socket, "create_connection", return_value=connection), \
                self.assertRaises(OSError) as raised:
            preflight._run(["adb", "-s", "selected-device", "shell", "getprop", "sys.boot_completed"], 2)
        self.assertEqual(raised.exception.errno, errno.EPROTO)
        self.assertTrue(connection.closed)

    def test_commands_outside_the_fixed_contract_never_connect(self):
        with patch.object(preflight.socket, "create_connection") as connect:
            for args in (["kill-server"], ["-s", "selected-device", "shell", "pm", "clear", "example.app"],
                         ["-s", "serial;command", "shell", "getprop", "sys.boot_completed"]):
                with self.subTest(args=args), self.assertRaises(OSError):
                    preflight._run(["adb", *args], 2)
        connect.assert_not_called()

    def test_socket_operations_share_one_absolute_deadline(self):
        connection = DiagnosticSocket(b"OKAY0000")
        with patch.object(preflight.socket, "create_connection", return_value=connection), \
                patch.object(preflight.time, "monotonic", side_effect=(0, 3)), \
                self.assertRaises(TimeoutError):
            preflight._run(["adb", "devices", "-l"], 2)
        self.assertEqual(connection.sent, [])
        self.assertTrue(connection.closed)

    def test_native_version_output_is_drained_with_bounded_memory(self):
        child = SimpleNamespace(stdout=io.BytesIO(b"private" * 30), wait=Mock(return_value=0), kill=Mock())
        with patch.object(preflight, "MAX_DIAGNOSTIC_BYTES", 64), \
                patch.object(preflight.subprocess, "Popen", return_value=child), \
                patch("heavy.CapturedPipe", side_effect=lambda source, _execution: source), \
                self.assertRaises(OSError) as raised:
            preflight._run(["adb", "version"], 2)
        self.assertEqual(raised.exception.errno, errno.EFBIG)
        self.assertNotIn("private", str(raised.exception))
        self.assertTrue(child.stdout.closed)
        child.kill.assert_not_called()

    def test_native_probe_timeout_stops_only_its_owned_process(self):
        child = SimpleNamespace(stdout=io.BytesIO(),
                                wait=Mock(side_effect=(subprocess.TimeoutExpired("version", 2), 0)),
                                kill=Mock())
        with patch.object(preflight.subprocess, "Popen", return_value=child), \
                patch("heavy.CapturedPipe", side_effect=lambda source, _execution: source), \
                self.assertRaises(subprocess.TimeoutExpired):
            preflight._run(["adb", "version"], 2)
        child.kill.assert_called_once_with()
        self.assertTrue(child.stdout.closed)


if __name__ == "__main__":
    unittest.main()
