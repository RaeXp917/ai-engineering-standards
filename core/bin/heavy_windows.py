"""Windows ownership for the heavy queue. A gated child joins a private Job before executing."""
import ctypes
import msvcrt
import os
import subprocess
from ctypes import wintypes
from pathlib import Path


KILL_ON_JOB_CLOSE = 0x2000
EXTENDED_LIMIT_INFORMATION = 9
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SYNCHRONIZE = 0x00100000
ERROR_INVALID_PARAMETER = 87
SNAPSHOT_PROCESSES = 2
INVALID_HANDLE = ctypes.c_void_p(-1).value
UNIX_EPOCH_FILETIME = 116444736000000000
# A daemon creates its log within moments of starting. This tells it from a reused PID.
DAEMON_LOG_DELAY_SECONDS = 120
TERMINATION_WAIT_MS = 3000


class BasicLimits(ctypes.Structure):
    _fields_ = [("per_process_time", ctypes.c_longlong), ("per_job_time", ctypes.c_longlong),
                ("flags", wintypes.DWORD), ("minimum_working_set", ctypes.c_size_t),
                ("maximum_working_set", ctypes.c_size_t), ("active_process_limit", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority_class", wintypes.DWORD),
                ("scheduling_class", wintypes.DWORD)]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [("basic", BasicLimits), ("io_counters", ctypes.c_ulonglong * 6),
                ("memory_limits_and_peaks", ctypes.c_size_t * 4)]


class ProcessEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("name", wintypes.WCHAR * 260)]


kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
kernel.CreateJobObjectW.restype = wintypes.HANDLE
kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel.OpenProcess.restype = wintypes.HANDLE
kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]


def checked(result):
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())
    return result


def process_born(pid: int) -> int | None:
    """Creation time of a running process, 0 when it has ended, None when that cannot be read."""
    handle = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
    if not handle:
        return 0 if ctypes.get_last_error() == ERROR_INVALID_PARAMETER else None
    try:
        if kernel.WaitForSingleObject(handle, 0) == 0:
            return 0  # ended, but another program still holds a handle to it
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return None
        return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
    finally:
        kernel.CloseHandle(handle)


def process_parents() -> dict[int, tuple[int, str]]:
    """Every process: pid -> (parent pid, executable name)."""
    snapshot = kernel.CreateToolhelp32Snapshot(SNAPSHOT_PROCESSES, 0)
    if snapshot in (None, INVALID_HANDLE):
        return {}
    try:
        entry, found = ProcessEntry(size=ctypes.sizeof(ProcessEntry)), {}
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.pid] = (entry.parent, entry.name)
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
        return found
    finally:
        kernel.CloseHandle(snapshot)


def stop_process(pid: int, born: int) -> None:
    """End exactly the process that started at `born`, never a later one with the same PID."""
    handle = kernel.OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
    if not handle:
        return
    try:  # the open handle keeps the PID from being reused between the check and the call
        if process_born(pid) == born and kernel.TerminateProcess(handle, 1):
            # A large JVM needs a moment to exit. The next build must not find it.
            kernel.WaitForSingleObject(handle, TERMINATION_WAIT_MS)
    finally:
        kernel.CloseHandle(handle)


def stop_gradle_daemons(registry: Path) -> int:
    """End the Gradle daemons started in this private registry, and their workers."""
    processes = process_parents()
    owned = {}
    for log in registry.glob("*/daemon-*.out.log"):
        pid = log.name.removeprefix("daemon-").removesuffix(".out.log")
        if not pid.isdigit() or processes.get(int(pid), (0, ""))[1].lower() != "java.exe":
            continue
        born = process_born(int(pid))
        created = log.stat().st_ctime  # the creation time on Windows
        delay = created - ((born or 0) - UNIX_EPOCH_FILETIME) / 1e7
        if born and -1 <= delay <= DAEMON_LOG_DELAY_SECONDS:
            owned[int(pid)] = born
    daemons, pending = len(owned), list(owned)
    while pending:
        parent = pending.pop()
        for pid, (parent_pid, _) in processes.items():
            if parent_pid == parent and pid not in owned and (born := process_born(pid)) and born >= owned[parent]:
                owned[pid] = born
                pending.append(pid)
    for pid, born in owned.items():
        stop_process(pid, born)
    return daemons


class Job:
    def __init__(self):
        self.handle = checked(kernel.CreateJobObjectW(None, None))
        try:
            self.kill_on_close(True)
        except OSError:
            self.close()
            raise

    def kill_on_close(self, enabled: bool) -> None:
        limits = ExtendedLimits()
        limits.basic.flags = KILL_ON_JOB_CLOSE if enabled else 0
        checked(kernel.SetInformationJobObject(self.handle, EXTENDED_LIMIT_INFORMATION,
                                               ctypes.byref(limits), ctypes.sizeof(limits)))

    def close(self) -> None:
        kernel.CloseHandle(self.handle)

    def terminate(self, code: int) -> None:
        checked(kernel.TerminateJobObject(self.handle, code))

    def start(self, argv: list[str], kwargs: dict) -> subprocess.Popen:
        read_fd, write_fd = os.pipe()
        child = None
        try:
            gate = msvcrt.get_osfhandle(read_fd)
            os.set_handle_inheritable(gate, True)
            startup = subprocess.STARTUPINFO(lpAttributeList={"handle_list": [gate]})
            child = subprocess.Popen([*argv, str(gate)], startupinfo=startup, close_fds=True,
                                     creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS |
                                     subprocess.CREATE_NEW_PROCESS_GROUP, **kwargs)
            process = checked(kernel.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, child.pid))
            try:
                checked(kernel.AssignProcessToJobObject(self.handle, process))
            finally:
                kernel.CloseHandle(process)
            os.write(write_fd, b"1")
            return child
        except BaseException:
            if child is not None:
                child.kill()  # It has never received the start signal.
                child.wait(timeout=2)
                for pipe in (child.stdout, child.stderr):
                    if pipe is not None:
                        pipe.close()
            raise
        finally:
            os.close(read_fd)
            os.close(write_fd)


def start_allowed(gate: int) -> bool:
    read_fd = msvcrt.open_osfhandle(gate, os.O_RDONLY | os.O_BINARY)
    try:
        return os.read(read_fd, 1) == b"1"
    finally:
        os.close(read_fd)
