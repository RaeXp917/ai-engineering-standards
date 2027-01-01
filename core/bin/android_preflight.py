#!/usr/bin/env python3
"""Read-only, bounded checks before an explicitly authorized Android runtime test.

Build the selected APK and install it only under the task's authorization first.
Pass its AGP output-metadata.json and the intended installed test component.
This command checks prerequisites and never launches a test or changes a device.
"""

from __future__ import annotations

import argparse
import errno
import io
import json
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import threading
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

DEFAULT_COMMAND_TIMEOUT = 5.0
DEFAULT_DEADLINE = 60.0
MAX_METADATA_BYTES = 1_048_576
MAX_DIAGNOSTIC_BYTES = 1_048_576
ADB_SERVER_PORT = 5037
ADB_FRAME_HEADER_BYTES = 5
EXIT_BLOCKED = 3
EXIT_TIMEOUT = 124
ANDROID_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)+")
COMPONENT = re.compile(r"[A-Za-z_][A-Za-z_0-9.]*/[A-Za-z_\.][A-Za-z_0-9.]*")
PERMISSION = re.compile(r"([A-Za-z_][A-Za-z_0-9.]*)=(granted|denied)")
DEVICE_SERIAL = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
READ_ONLY_SHELL_COMMANDS = frozenset({
    ("getprop", "sys.boot_completed"), ("dumpsys", "window", "windows"),
    ("pm", "list", "instrumentation"), ("am", "get-current-user"),
})


@dataclass(frozen=True)
class Options:
    project: Path
    sdk: Path
    serial: str
    metadata: Path
    variant: str
    application_id: str
    runner: str
    runtime_authorized: bool = False
    backend_ready: bool = False
    test_data_ready: bool = False
    dialogs_reviewed: bool = False
    success_criteria: str = ""
    permissions: tuple[str, ...] = ()
    command_timeout: float = DEFAULT_COMMAND_TIMEOUT
    deadline: float = DEFAULT_DEADLINE


class PreflightError(Exception):
    def __init__(self, stage: str, reason: str, action: str, *, owner: bool = False,
                 code: int = 1) -> None:
        super().__init__(reason)
        self.stage = stage
        self.reason = reason
        self.action = action
        self.owner = owner
        self.code = EXIT_BLOCKED if owner else code


def _notify(project: Path, reason: str | None) -> None:
    # The shared supervisor owns state, deduplication and native delivery.
    import watchdog
    watchdog.android_blocker(str(project), reason)


def _run(argv: list[str], timeout: float) -> subprocess.CompletedProcess:
    if Path(argv[0]).stem.lower() == "adb" and argv[1:] != ["version"]:
        return _adb_query(argv, timeout)
    # Reuse the queue's pipe reader so inherited pipes cannot retain this call.
    from heavy import CapturedPipe, PIPE_DRAIN_SECONDS

    output = bytearray()
    exceeded = threading.Event()
    failed = threading.Event()
    execution = SimpleNamespace(ended=None, output=lambda _data: None)
    child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, bufsize=0,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)

    def drain() -> None:
        try:
            with child.stdout, io.BufferedReader(CapturedPipe(child.stdout, execution)) as reader:
                while chunk := reader.read(65_536):
                    available = MAX_DIAGNOSTIC_BYTES - len(output)
                    output.extend(chunk[:available])
                    if len(chunk) > available:
                        exceeded.set()
        except OSError:
            failed.set()

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        code = child.wait(timeout=timeout)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        child.kill()  # This Popen handle identifies only the owned local version probe.
        child.wait(timeout=2)
        raise
    finally:
        execution.ended = time.monotonic()
        reader.join(PIPE_DRAIN_SECONDS + 1)
    if reader.is_alive() or failed.is_set():
        raise OSError(errno.EIO, "Diagnostic output could not be collected within its bound.")
    if exceeded.is_set():
        raise OSError(errno.EFBIG, "Diagnostic output exceeded its size limit.")
    return subprocess.CompletedProcess(argv, code, stdout=output.decode("utf-8", "replace"), stderr="")


def _socket_budget(connection, deadline: float) -> None:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("ADB diagnostic deadline expired.")
    connection.settimeout(remaining)


def _receive(connection, size: int, deadline: float) -> bytes:
    if size > MAX_DIAGNOSTIC_BYTES:
        raise OSError(errno.EFBIG, "ADB diagnostic output exceeded its size limit.")
    result = bytearray()
    while len(result) < size:
        _socket_budget(connection, deadline)
        chunk = connection.recv(size - len(result))
        if not chunk:
            raise OSError(errno.EPROTO, "ADB diagnostic response was interrupted.")
        result.extend(chunk)
    return bytes(result)


def _service(connection, name: str, deadline: float) -> None:
    payload = name.encode("ascii")
    _socket_budget(connection, deadline)
    connection.sendall(f"{len(payload):04x}".encode("ascii") + payload)
    if _receive(connection, 4, deadline) != b"OKAY":
        raise OSError(errno.EPROTO, "ADB rejected the read-only diagnostic query.")


def _host_value(connection, name: str, deadline: float) -> bytes:
    _service(connection, name, deadline)
    header = _receive(connection, 4, deadline)
    if not re.fullmatch(rb"[0-9a-fA-F]{4}", header):
        raise OSError(errno.EPROTO, "ADB diagnostic length was invalid.")
    return _receive(connection, int(header, 16), deadline)


def _server_version(timeout: float) -> int:
    deadline = time.monotonic() + timeout
    with socket.create_connection(("127.0.0.1", ADB_SERVER_PORT), timeout=timeout) as connection:
        value = _host_value(connection, "host:version", deadline)
    if not re.fullmatch(rb"[0-9a-fA-F]{1,8}", value):
        raise OSError(errno.EPROTO, "ADB server protocol version was invalid.")
    return int(value, 16)


def _adb_query(argv: list[str], timeout: float) -> subprocess.CompletedProcess:
    """Issue fixed read-only queries without native ADB's implicit server recovery."""
    args = argv[1:]
    listing = args == ["devices", "-l"]
    serial = args[1] if args[:1] == ["-s"] and len(args) > 2 else ""
    state_query = args[2:] == ["get-state"]
    shell_args = tuple(args[3:]) if args[2:3] == ["shell"] else ()
    package_query = (len(shell_args) == 3 and shell_args[:2] == ("dumpsys", "package")
                     and ANDROID_NAME.fullmatch(shell_args[2]))
    if not listing and (not DEVICE_SERIAL.fullmatch(serial)
                        or not (state_query or shell_args in READ_ONLY_SHELL_COMMANDS or package_query)):
        raise OSError(errno.EINVAL, "ADB diagnostic command was outside the read-only contract.")
    deadline = time.monotonic() + timeout
    with socket.create_connection(("127.0.0.1", ADB_SERVER_PORT), timeout=timeout) as connection:
        if listing or state_query:
            devices = _host_value(connection, "host:devices", deadline).decode("utf-8", "replace")
            if listing:
                return subprocess.CompletedProcess(argv, 0, stdout=devices, stderr="")
            states = dict(line.split("\t", 1) for line in devices.splitlines() if "\t" in line)
            return subprocess.CompletedProcess(argv, 0, stdout=states.get(serial, ""), stderr="")
        _service(connection, "host:transport:" + serial, deadline)
        _service(connection, "shell,v2,raw:" + " ".join(shell_args), deadline)
        output = bytearray()
        captured = 0
        while True:
            header = _receive(connection, ADB_FRAME_HEADER_BYTES, deadline)
            channel, size = struct.unpack("<BI", header)
            if channel in (1, 2) and size > MAX_DIAGNOSTIC_BYTES - captured:
                raise OSError(errno.EFBIG, "ADB diagnostic output exceeded its size limit.")
            data = _receive(connection, size, deadline)
            if channel == 3 and size == 1:
                return subprocess.CompletedProcess(argv, data[0], stdout=output.decode("utf-8", "replace"), stderr="")
            if channel not in (1, 2):
                raise OSError(errno.EPROTO, "ADB diagnostic channel was invalid.")
            captured += size
            if channel == 1:
                output.extend(data)


def _validate_contract(options: Options) -> None:
    if not all(math.isfinite(value) and value > 0
               for value in (options.command_timeout, options.deadline)):
        raise PreflightError("configuration", "invalid-deadline", "Use positive finite deadlines.")
    if not DEVICE_SERIAL.fullmatch(options.serial):
        raise PreflightError("configuration", "device-missing", "Select the intended ADB serial.", owner=True)
    if not ANDROID_NAME.fullmatch(options.application_id) or not COMPONENT.fullmatch(options.runner):
        raise PreflightError("configuration", "invalid-target", "Provide the exact application ID and test package/runner.")
    if not options.variant or not options.success_criteria.strip():
        raise PreflightError("configuration", "missing-test-contract", "Record the build variant and observable success criteria.")
    if any(not PERMISSION.fullmatch(item) for item in options.permissions):
        raise PreflightError("configuration", "invalid-permission", "Use --permission android.permission.NAME=granted or =denied.")
    project = options.project.resolve()
    if not any((project / name).is_file() for name in ("settings.gradle", "settings.gradle.kts")):
        raise PreflightError("project", "project-missing", "Select the Android Gradle project root.")
    wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
    required = (wrapper, "gradle/wrapper/gradle-wrapper.jar", "gradle/wrapper/gradle-wrapper.properties")
    if any(not (project / item).is_file() for item in required):
        raise PreflightError("gradle", "gradle-wrapper-missing", "Restore the project's verified Gradle wrapper.")
    metadata_path = options.metadata.resolve()
    if not metadata_path.is_relative_to(project):
        raise PreflightError("artifact", "artifact-outside-project", "Select this project's built output-metadata.json.")
    try:
        if metadata_path.stat().st_size > MAX_METADATA_BYTES:
            raise PreflightError("artifact", "artifact-metadata-too-large", "Inspect the selected AGP metadata file.")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise PreflightError("artifact", "artifact-metadata-unavailable", "Build the authorized variant and select its AGP metadata.") from None
    if (not isinstance(metadata, dict) or metadata.get("applicationId") != options.application_id
            or metadata.get("variantName") != options.variant):
        raise PreflightError("artifact", "artifact-target-mismatch", "Match the project, variant and application ID to the built artifact.")
    elements = metadata.get("elements")
    if not isinstance(elements, list) or not elements:
        raise PreflightError("artifact", "artifact-missing", "Build the selected APK before runtime preflight.")
    for element in elements:
        output = element.get("outputFile") if isinstance(element, dict) else None
        if not isinstance(output, str):
            raise PreflightError("artifact", "artifact-missing", "Inspect the APK entries in the selected AGP metadata.")
        apk = (metadata_path.parent / output).resolve()
        if not apk.is_relative_to(metadata_path.parent) or not apk.is_file():
            raise PreflightError("artifact", "artifact-missing", "Use existing APKs belonging to the selected build output.")


def run_preflight(options: Options, *, run: Callable = _run,
                  now: Callable = time.monotonic, notify: Callable = _notify) -> tuple[int, dict]:
    started = now()
    checks: list[str] = []

    def command(stage: str, argv: list[str]) -> str:
        remaining = options.deadline - (now() - started)
        if remaining <= 0:
            raise PreflightError(stage, "preflight-deadline", "The overall preflight deadline expired.", code=EXIT_TIMEOUT)
        try:
            result = run(argv, min(options.command_timeout, remaining))
        except (subprocess.TimeoutExpired, TimeoutError):
            raise PreflightError(stage, "command-deadline", "The bounded prerequisite command timed out.", code=EXIT_TIMEOUT) from None
        except OSError as error:
            if error.errno == errno.EFBIG:
                raise PreflightError(stage, "diagnostic-output-limit", "Diagnostic output exceeded the bounded capture size.") from None
            if Path(argv[0]).stem.lower() == "adb" and argv[1:] != ["version"]:
                raise PreflightError(stage, "adb-server-unavailable", "Inspect the existing local ADB server and selected device without restarting shared services.", owner=True) from None
            raise PreflightError(stage, "tool-unavailable", "Check the selected tool's installation and access.") from None
        if result.returncode:
            raise PreflightError(stage, "command-failed", "Inspect the selected tool locally without exposing its raw output.")
        checks.append(stage)
        return result.stdout.strip()

    try:
        _validate_contract(options)
        checks.extend(("project", "gradle-wrapper", "artifact-target"))
        if not options.runtime_authorized:
            raise PreflightError("authorization", "runtime-authorization", "Obtain task authorization for this device or emulator runtime test.", owner=True)
        executable_suffix = ".exe" if os.name == "nt" else ""
        adb = options.sdk / "platform-tools" / ("adb" + executable_suffix)
        platforms = options.sdk / "platforms"
        build_tools = options.sdk / "build-tools"
        if (not adb.is_file() or not any(platforms.glob("*/android.jar"))
                or not any(build_tools.glob("*/aapt2" + executable_suffix))):
            raise PreflightError("sdk", "sdk-tools-missing", "Select an SDK with platform-tools, platforms and build-tools already installed.")
        java_home = os.environ.get("JAVA_HOME")
        java = str(Path(java_home) / "bin" / ("java" + executable_suffix)) if java_home else shutil.which("java")
        if not java or not Path(java).is_file():
            raise PreflightError("java", "java-missing", "Select the Java installation required by the project's Gradle and AGP versions.")
        command("java", [java, "-version"])
        version = command("adb-version", [str(adb), "version"])
        client_version = re.search(r"Android Debug Bridge version \d+\.\d+\.(\d+)", version)
        if client_version is None:
            raise PreflightError("adb-server", "adb-server-version", "Inspect the selected native ADB client's protocol version.", owner=True)
        remaining = options.deadline - (now() - started)
        if remaining <= 0:
            raise PreflightError("adb-server", "preflight-deadline", "The overall preflight deadline expired.", code=EXIT_TIMEOUT)
        try:
            server_version = _server_version(min(options.command_timeout, remaining))
        except TimeoutError:
            raise PreflightError("adb-server", "command-deadline", "The existing ADB server did not respond within its deadline.", code=EXIT_TIMEOUT) from None
        except OSError:
            raise PreflightError("adb-server", "adb-server-unavailable", "Start or inspect the intended local ADB server through the owner's normal tools.", owner=True) from None
        if server_version != int(client_version[1]):
            raise PreflightError("adb-server", "adb-server-version", "Resolve the existing ADB server/client version mismatch with the owner.", owner=True)
        checks.append("adb-server")
        listing = command("device-list", [str(adb), "devices", "-l"])
        devices = {}
        for line in listing.splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[0] != "List":
                devices[fields[0]] = fields[1]
        device_state = devices.get(options.serial)
        if device_state != "device":
            reason = {"unauthorized": "device-authorization", "offline": "device-offline"}.get(device_state, "device-missing")
            action = {"device-authorization": "Unlock the intended device and approve its USB debugging authorization.",
                      "device-offline": "Restore the intended device connection and verify its state.",
                      "device-missing": "Connect the intended ADB serial and rerun preflight."}[reason]
            raise PreflightError("device", reason, action, owner=True)
        selected = [str(adb), "-s", options.serial]
        if command("device-state", selected + ["get-state"]) != "device":
            raise PreflightError("device", "device-offline", "Restore the selected device connection.", owner=True)
        if command("device-boot", selected + ["shell", "getprop", "sys.boot_completed"]) != "1":
            raise PreflightError("boot", "device-boot", "Finish booting the intended device or emulator, then rerun preflight.", owner=True)
        windows = command("device-dialogs", selected + ["shell", "dumpsys", "window", "windows"])
        focused = (line for line in windows.splitlines()
                   if line.strip().startswith(("mCurrentFocus=", "mFocusedApp=")))
        if any(re.search(r"GrantPermissionsActivity|UsbDebuggingActivity|AdbDebuggingActivity", line)
               for line in focused):
            raise PreflightError("dialogs", "device-dialog", "Resolve the visible Android permission or debugging authorization dialog.", owner=True)
        instrumentation = command("instrumentation", selected + ["shell", "pm", "list", "instrumentation"])
        expected = f"instrumentation:{options.runner} (target={options.application_id})"
        if expected not in instrumentation.splitlines():
            raise PreflightError("instrumentation", "runner-target-mismatch", "Verify the authorized installed test APK and its target application ID.")
        if options.permissions:
            user = command("android-user", selected + ["shell", "am", "get-current-user"])
            if not user.isdecimal():
                raise PreflightError("permissions", "permission-state", "Verify the intended foreground Android user or work profile.", owner=True)
            package = command("permissions", selected + ["shell", "dumpsys", "package", options.application_id])
            user_block = re.search(r"(?ms)^ *User " + re.escape(user)
                                   + r":.*?(?=^ *User \d+:|\Z)", package)
            if user_block is None:
                raise PreflightError("permissions", "permission-state", "Inspect permission state for the intended Android user.", owner=True)
            for item in options.permissions:
                permission, expected_state = item.split("=", 1)
                match = re.search(r"(?m)^\s*" + re.escape(permission) + r": granted=(true|false)\b", user_block[0])
                if match is None or (match[1] == "true") != (expected_state == "granted"):
                    raise PreflightError("permissions", "permission-state", "Review the required app permission state on the selected device.", owner=True)
        for ready, stage, reason, action in (
            (options.dialogs_reviewed, "dialogs", "device-dialog", "Review the device for blocking permission, lock-screen or system dialogs."),
            (options.backend_ready, "backend", "backend-prerequisite", "Verify the authorized backend or mock prerequisites."),
            (options.test_data_ready, "test-data", "test-data-prerequisite", "Verify isolated test data and account prerequisites."),
        ):
            if not ready:
                raise PreflightError(stage, reason, action, owner=True)
            checks.append(stage)
        if now() - started > options.deadline:
            raise PreflightError("complete", "preflight-deadline", "The overall preflight deadline expired.", code=EXIT_TIMEOUT)
    except PreflightError as error:
        if error.owner:
            notify(options.project, error.reason)
        state = "WAITING_INPUT" if error.owner else "FAILED"
        if error.code == EXIT_TIMEOUT:
            state = "TIMEOUT"
        return error.code, {"state": state,
                            "stage": error.stage, "reason": error.reason, "action": error.action,
                            "checks": checks}
    notify(options.project, None)
    return 0, {"state": "PREFLIGHT_PASSED", "checks": checks,
               "attested": ["runtime-authorization", "dialogs", "backend", "test-data", "success-criteria"],
               "action": "Run only the authorized test with its own deadline and verify observable results."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--application-id", required=True)
    parser.add_argument("--runner", required=True, help="Installed test package/runner component")
    parser.add_argument("--success-criteria", required=True, help="Observable test completion criterion")
    for flag in ("runtime-authorized", "backend-ready", "test-data-ready", "dialogs-reviewed"):
        parser.add_argument("--" + flag, action="store_true", help="Attest prerequisites already verified for this task")
    parser.add_argument("--permission", action="append", default=[], dest="permissions")
    parser.add_argument("--command-timeout", type=float, default=DEFAULT_COMMAND_TIMEOUT)
    parser.add_argument("--deadline", type=float, default=DEFAULT_DEADLINE)
    arguments = vars(parser.parse_args(argv))
    arguments["permissions"] = tuple(arguments["permissions"])
    code, report = run_preflight(Options(**arguments))
    print(json.dumps(report, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
