#!/usr/bin/env python3
"""Local, passive execution state and notifications shared by agent adapters."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path


STATE_DIR = Path(__file__).absolute().parents[1] / "watchdog"
CLIENTS = {"claude-code", "codex", "opencode", "android", "heavy"}
CLIENT_PROGRAMS = {"claude-code": "claude", "codex": "codex", "opencode": "opencode"}
ACTIVE = "('RUNNING','QUEUED','WAITING_PERMISSION','WAITING_INPUT','SUSPECTED_STALL')"
WAITING = {"WAITING_PERMISSION", "WAITING_INPUT"}
FINISHED = {"FAILED", "COMPLETED", "CANCELLED", "TIMEOUT"}
POLL_SECONDS = 0.75
RETENTION_SECONDS = 7 * 86400
REMINDER_SECONDS = 120
RETRY_WINDOW = 600
REPEAT_LIMIT = 3
DELIVERY_ATTEMPTS = 3
DELIVERY_RETRY_SECONDS = 10
NOTIFY_SECONDS = 4
# A model can reason silently for minutes. An agent call reports through its own session's tools.
OPERATION_IDLE = {"model": 600, "agent": 600, "shell": 600, "gradle": 600, "tool": 600, "test": 300,
                  "build": 480, "input": 180, "file": 180, "network": 180, "queue": 180}
ANDROID_REASONS = {"device-authorization", "device-dialog", "device-boot", "device-missing",
                   "device-offline", "backend-prerequisite", "test-data-prerequisite",
                   "runtime-authorization", "permission-state", "adb-server-unavailable", "adb-server-version"}
TOOL_OPERATIONS = {"bash": "shell", "powershell": "shell", "shell": "shell",
                   "read": "file", "write": "file", "edit": "file", "apply_patch": "file",
                   "external_directory": "file", "webfetch": "network", "network": "network",
                   "question": "input", "request_user_input": "input",
                   "agent": "agent", "task": "agent"}
INPUT_TOOLS = {"askuserquestion", "request_user_input", "question"}
MESSAGES = {
    "WAITING_PERMISSION": "Review the {operation} permission request in the client.",
    "WAITING_INPUT": "Respond to the {operation} request in the client or device.",
    "SUSPECTED_STALL": "The {operation} operation has no recent observable progress. Check the client.",
    "FAILED": "The client reported a {operation} failure. Check the original result.",
    "TIMEOUT": "The {operation} execution deadline was exceeded. Check the queue result.",
    "REPEATED_FAILURE": "Equivalent {operation} attempts failed repeatedly. Check the cause before retrying.",
}
MAX_PAYLOAD = 4 * 1024 * 1024
unavailable = False


def identifier(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:20]


def project_id(cwd: str) -> str:
    return identifier(os.path.normcase(os.path.abspath(cwd)))


def operation_for(tool: str, command: str = "") -> str:
    operation = TOOL_OPERATIONS.get(tool.lower(), "tool")
    if command:
        import heavy

        return heavy.operation_for(command)
    return operation


def deadline_for(operation: str) -> float:
    try:
        value = float(os.environ.get(f"AW_STALL_{operation.upper()}_SECONDS", ""))
    except ValueError:
        value = 0
    return value if 0 < value < float("inf") else OPERATION_IDLE.get(operation, 180)


def process_born(pid: int) -> int | None:
    """Start time of a running process, 0 when it has ended, None when that cannot be read."""
    if os.name == "nt":
        from heavy_windows import process_born as windows_born

        return windows_born(pid)
    if not Path("/proc/self/stat").exists():
        return None
    try:
        fields = Path(f"/proc/{pid}/stat").read_text(errors="replace").rpartition(")")[2].split()
    except (FileNotFoundError, ProcessLookupError):
        return 0
    except OSError:
        return None
    return 0 if fields[0] in {"Z", "X"} else int(fields[19])


def process_parent(pid: int, windows: dict) -> tuple[int, str]:
    if os.name == "nt":
        return windows.get(pid, (0, ""))
    try:
        head, _, tail = Path(f"/proc/{pid}/stat").read_text(errors="replace").rpartition(")")
        return int(tail.split()[1]), head.partition("(")[2]
    except OSError:
        return 0, ""


def has_ended(pid: int, born: int) -> bool:
    """True only on proof: the process is gone, or its PID now belongs to a later process."""
    current = process_born(pid)
    return current is not None and current != born


@lru_cache(maxsize=None)
def client_process(client: str) -> tuple[int, int] | None:
    """The nearest enclosing client as (pid, start time). Any client counts for a queued command."""
    programs = {CLIENT_PROGRAMS[client]} if client in CLIENT_PROGRAMS else set(CLIENT_PROGRAMS.values())
    windows = {}
    if os.name == "nt":
        from heavy_windows import process_parents

        windows = process_parents()
    pid, born = os.getpid(), process_born(os.getpid())
    for _ in range(32):
        pid, _ = process_parent(pid, windows)
        started = process_born(pid) if pid else None
        # Windows keeps the PID of a parent that ended. A later start time means it was reused.
        if not started or not born or started > born:
            return None
        born = started
        if process_parent(pid, windows)[1].lower().removesuffix(".exe") in programs:
            return pid, born
    return None


class Store:
    """One transactional record per session activity. Only codes and digests cross this boundary."""

    def __init__(self, path: Path = STATE_DIR):
        self.path = path

    @contextmanager
    def connect(self):
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.path.is_symlink() or any((self.path / name).is_symlink() for name in
                                       ("state.sqlite3", "state.sqlite3-journal", "supervisor.lock")):
            raise OSError("redirected watchdog state")
        connection = sqlite3.connect(self.path / "state.sqlite3", timeout=1.2)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                connection.execute("""CREATE TABLE IF NOT EXISTS activity (
                    client TEXT, project TEXT, session TEXT, activity TEXT, operation TEXT,
                    state TEXT, fingerprint TEXT, started REAL, progress REAL, idle_after REAL,
                    updated REAL, notices INTEGER, notice TEXT, last_notice REAL, delivered INTEGER,
                    PRIMARY KEY (client, session, activity)) WITHOUT ROWID""")
                connection.execute("""CREATE INDEX IF NOT EXISTS activity_status
                                   ON activity(state, updated)""")
                connection.execute("CREATE INDEX IF NOT EXISTS activity_updated ON activity(updated)")
                connection.execute("""CREATE INDEX IF NOT EXISTS activity_notices ON activity(last_notice)
                                   WHERE notice IS NOT NULL""")
                connection.execute("""CREATE TABLE IF NOT EXISTS retries (
                    client TEXT, session TEXT, fingerprint TEXT, last_failure REAL, count INTEGER,
                    PRIMARY KEY (client, session, fingerprint)) WITHOUT ROWID""")
                connection.execute("CREATE INDEX IF NOT EXISTS retries_updated ON retries(last_failure)")
                # Who owns a session. `host` is the client process. A queued command also records
                # its own process and the one tool call it was proven to belong to.
                connection.execute("""CREATE TABLE IF NOT EXISTS owners (
                    client TEXT, session TEXT, pid INTEGER, born INTEGER, host_pid INTEGER, host_born INTEGER,
                    call_client TEXT, call_session TEXT, call_activity TEXT, updated REAL,
                    PRIMARY KEY (client, session)) WITHOUT ROWID""")
                connection.execute("CREATE INDEX IF NOT EXISTS owners_host ON owners(host_pid, host_born)")
                connection.execute("""CREATE INDEX IF NOT EXISTS owners_call
                                   ON owners(call_client, call_session, call_activity)""")
                connection.execute("""CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT)""")
                yield connection
        finally:
            connection.close()

    def record(self, client: str, cwd: str, session: str, activity: str, operation: str,
               state: str, *, command: str = "", now: float | None = None,
               fallback: bool = False, match_wait: bool = False, request: bool = False,
               queue_limit: float | None = None, host: tuple[int, int] | None = None,
               process: tuple[int, int] | None = None) -> int:
        """Store one observation. Returns the run of equivalent failures it extends, else 0."""
        if (client not in CLIENTS or not session or not activity or
                state not in WAITING | FINISHED | {"QUEUED", "RUNNING", "IDLE", "PROGRESS"}):
            return 0
        if operation not in OPERATION_IDLE.keys() | ANDROID_REASONS:
            operation = "tool"
        now = time.time() if now is None else now
        project, session = project_id(cwd), identifier(session)
        # OpenCode also ends the turn when a model step fails. That one event alerts the owner.
        reported_by_turn = activity == "model-step"
        activity = identifier(activity) if activity != "turn" else activity
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            key = self.fingerprint(db, command) if command else ""
            self.own(db, client, session, process or host, host, now)
            if request and key:
                # Claude and Codex PermissionRequest lack a call ID. Adopt the pending
                # PreToolUse record only when the independently supplied fingerprint is unique.
                active = db.execute("""SELECT activity FROM activity WHERE client=? AND session=?
                    AND fingerprint=? AND state IN ('RUNNING','WAITING_PERMISSION','WAITING_INPUT')""",
                    (client, session, key)).fetchall()
                if len(active) == 1:
                    activity = active[0]["activity"]
            old = db.execute("SELECT * FROM activity WHERE client=? AND session=? AND activity=?",
                             (client, session, activity)).fetchone()
            if fallback or match_wait and (old is None or old["state"] not in WAITING):
                candidates = db.execute("""SELECT * FROM activity WHERE client=? AND session=?
                    AND state IN ('WAITING_PERMISSION','WAITING_INPUT')""", (client, session)).fetchall()
                if fallback and any(row["state"] == state for row in candidates):
                    return 0
                matching = [row for row in candidates if row["operation"] in {"tool", operation} and
                            (not key or not row["fingerprint"] or row["fingerprint"] == key)]
                if match_wait and len(matching) == 1:
                    db.execute("UPDATE activity SET state='COMPLETED', notice=NULL, updated=? "
                               "WHERE client=? AND session=? AND activity=?",
                               (now, client, session, matching[0]["activity"]))
            if old and old["state"] == state and old["operation"] == operation and state in WAITING | FINISHED:
                return 0
            if activity != "turn":
                # Any observed event proves the session is alive between and inside its tool calls.
                db.execute("""UPDATE activity SET state='RUNNING', progress=?, updated=?, notice=NULL
                    WHERE client=? AND session=? AND activity!=? AND (activity='turn' OR operation='agent')
                    AND state IN ('RUNNING','SUSPECTED_STALL')""", (now, now, client, session, activity))
            if client == "heavy" and key and state in {"QUEUED", "RUNNING"}:
                self.bind_call(db, session, key, host, now)
            if state == "PROGRESS" and (not old or old["state"] not in {"RUNNING", "SUSPECTED_STALL"}):
                return 0
            if activity == "turn" and state in FINISHED | {"IDLE"}:
                # Ending the turn resolves wait UI. A client that finished normally has no tool left
                # running: a call without a result was refused before it started. After a failed
                # turn the missing result stays visible as suspected.
                tool_state = "SUSPECTED_STALL" if state == "FAILED" else "CANCELLED"
                db.execute("""UPDATE activity SET state=CASE WHEN state LIKE 'WAITING_%' THEN
                    'CANCELLED' ELSE ? END, notice=CASE WHEN state='RUNNING' AND ?='SUSPECTED_STALL'
                    THEN 'SUSPECTED_STALL' ELSE NULL END, updated=? WHERE client=? AND session=?
                    AND activity!='turn' AND state IN ('RUNNING','WAITING_PERMISSION','WAITING_INPUT')""",
                    (tool_state, tool_state, now, client, session))
                if old and old["state"] in FINISHED and state == "CANCELLED":
                    return 0
            key = key or (old["fingerprint"] if old else "")
            if state == "PROGRESS":
                db.execute("""UPDATE activity SET state='RUNNING', progress=?, updated=?, notice=NULL
                              WHERE client=? AND session=? AND activity=?""", (now, now, client, session, activity))
                return 0
            # The agent already sees an ordinary tool failure. Only a lost model turn, an expired
            # deadline or a repeated failure needs the owner.
            alert = state in WAITING | {"TIMEOUT"} or (
                state == "FAILED" and operation == "model" and not reported_by_turn)
            notice = state if alert and operation != "queue" else None
            # Each queued run has its own session, so its failures repeat per calling session.
            owner, count = session, 0
            if client == "heavy":
                call = db.execute("SELECT call_session FROM owners WHERE client='heavy' AND session=?",
                                  (session,)).fetchone()
                owner = (call and call[0]) or (identifier("host:%d:%d" % host) if host else project)
            if key and state in {"FAILED", "TIMEOUT"} and operation != "queue":
                count = db.execute("""INSERT INTO retries VALUES (?,?,?,?,1)
                    ON CONFLICT(client,session,fingerprint) DO UPDATE SET last_failure=excluded.last_failure,
                    count=CASE WHEN excluded.last_failure-last_failure<? THEN count+1 ELSE 1 END
                    RETURNING count""", (client, owner, key, now, RETRY_WINDOW)).fetchone()[0]
                if count >= REPEAT_LIMIT:
                    reported = client == "heavy" and db.execute("""SELECT 1 FROM owners h JOIN activity a
                        ON a.client=h.call_client AND a.session=h.call_session AND a.activity=h.call_activity
                        WHERE h.client='heavy' AND h.session=? AND a.client IN ('claude-code','opencode')
                        AND a.state='RUNNING'""", (session,)).fetchone()
                    notice = "REPEATED_FAILURE" if count == REPEAT_LIMIT and not reported else None
            elif key and state == "COMPLETED":
                db.execute("DELETE FROM retries WHERE client=? AND session=? AND fingerprint=?", (client, owner, key))
            started = old["started"] if old and old["state"] in {"RUNNING", "SUSPECTED_STALL"} else now
            db.execute("INSERT OR REPLACE INTO activity VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?,NULL,NULL)",
                       (client, project, session, activity, operation, state, key, started, now,
                        queue_limit + 5 if state == "QUEUED" and queue_limit is not None else deadline_for(operation),
                        now, notice))
            return count

    @staticmethod
    def cancel_session(db, client: str, session: str, now: float) -> None:
        db.execute(f"""UPDATE activity SET state='CANCELLED', notice=NULL, updated=?
            WHERE client=? AND session=? AND state IN {ACTIVE}""", (now, client, session))

    def own(self, db, client: str, session: str, process: tuple[int, int] | None,
            host: tuple[int, int] | None, now: float) -> None:
        """Remember which process owns the session. Without an identity nothing is ever assumed."""
        if process is None:
            return
        old = db.execute("SELECT pid, born FROM owners WHERE client=? AND session=?", (client, session)).fetchone()
        if old and tuple(old) != process and has_ended(*old):
            # The session was resumed by a new process. Calls of the ended one cannot finish.
            self.cancel_session(db, client, session, now)
        db.execute("""INSERT INTO owners VALUES (?,?,?,?,?,?,NULL,NULL,NULL,?) ON CONFLICT(client,session)
            DO UPDATE SET pid=excluded.pid, born=excluded.born, host_pid=excluded.host_pid,
            host_born=excluded.host_born, updated=excluded.updated""",
            (client, session, *process, *(host or (None, None)), now))

    @staticmethod
    def bind_call(db, session: str, key: str, host: tuple[int, int] | None, now: float) -> None:
        """Tie a queued command to the tool call that started it, and only on proof.

        The call must belong to the client process that encloses this command and be its only
        active call with this command. Another agent's identical command never qualifies.
        A queued start also proves approval, which Claude Code and Codex report through no hook.
        """
        bound = db.execute("SELECT call_client FROM owners WHERE client='heavy' AND session=?", (session,)).fetchone()
        if host is None or bound is None or bound["call_client"]:
            return
        calls = db.execute("""SELECT a.client, a.session, a.activity FROM owners o JOIN activity a
            ON a.client=o.client AND a.session=o.session WHERE o.host_pid=? AND o.host_born=?
            AND o.client!='heavy' AND a.fingerprint=? AND a.state IN ('RUNNING','WAITING_PERMISSION','SUSPECTED_STALL')
            AND NOT EXISTS (SELECT 1 FROM owners h JOIN activity q ON q.client='heavy' AND q.session=h.session
            WHERE h.call_client=a.client AND h.call_session=a.session AND h.call_activity=a.activity
            AND q.state IN ('QUEUED','RUNNING'))""", (*host, key)).fetchall()
        if len(calls) != 1:
            return
        call = tuple(calls[0])
        db.execute("""UPDATE owners SET call_client=?, call_session=?, call_activity=?
            WHERE client='heavy' AND session=?""", (*call, session))
        db.execute("""UPDATE activity SET state='RUNNING', progress=?, updated=?, notice=NULL
            WHERE client=? AND session=? AND activity=?""", (now, now, *call))

    @staticmethod
    def fingerprint(db, command: str) -> str:
        key = db.execute("SELECT value FROM metadata WHERE key='fingerprint-key'").fetchone()
        if key is None:
            secret = uuid.uuid4().hex
            db.execute("INSERT INTO metadata VALUES ('fingerprint-key', ?)", (secret,))
        else:
            secret = key[0]
        return hashlib.blake2b(command.encode("utf-8", errors="replace"), key=bytes.fromhex(secret),
                               digest_size=16).hexdigest()

    def tick(self, now: float, *, prune: bool = False) -> list[dict]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for row in db.execute(f"""SELECT client, session, pid, born FROM owners o WHERE EXISTS (SELECT 1
                    FROM activity a WHERE a.client=o.client AND a.session=o.session AND a.state IN {ACTIVE})
                    """).fetchall():
                if has_ended(row["pid"], row["born"]):
                    self.cancel_session(db, row["client"], row["session"], now)
            db.execute("""UPDATE activity AS a SET state='SUSPECTED_STALL', notice='SUSPECTED_STALL',
                updated=?, notices=0, last_notice=NULL, delivered=NULL WHERE a.state IN ('RUNNING','QUEUED')
                AND a.progress+a.idle_after<=? AND NOT EXISTS (SELECT 1 FROM activity b
                WHERE a.activity='turn' AND b.client=a.client AND b.session=a.session AND b.activity!='turn'
                AND (b.state LIKE 'WAITING_%' OR b.state IN ('RUNNING','SUSPECTED_STALL')))
                AND NOT EXISTS (SELECT 1 FROM owners h JOIN activity q ON q.client='heavy' AND q.session=h.session
                WHERE h.call_client=a.client AND h.call_session=a.session AND h.call_activity=a.activity
                AND q.state IN ('QUEUED','RUNNING') AND q.progress+q.idle_after>?)""", (now, now, now))
            if prune:
                # Age never proves that an approval or an input request was answered.
                db.execute("""DELETE FROM activity WHERE updated<? AND state NOT LIKE 'WAITING_%'""",
                           (now - RETENTION_SECONDS,))
                db.execute("""DELETE FROM owners WHERE updated<? AND NOT EXISTS (SELECT 1 FROM activity a
                           WHERE a.client=owners.client AND a.session=owners.session)""",
                           (now - RETENTION_SECONDS,))
                db.execute("DELETE FROM retries WHERE last_failure<?", (now - RETRY_WINDOW,))
            return [dict(row) for row in db.execute("""SELECT * FROM activity WHERE notice IS NOT NULL AND
                ((notices=0 AND (last_notice IS NULL OR last_notice<=?)) OR (notices=1 AND state LIKE 'WAITING_%' AND last_notice<=?))
                ORDER BY CASE WHEN state LIKE 'WAITING_%' THEN 0 ELSE 1 END, started LIMIT 16""",
                (now - DELIVERY_RETRY_SECONDS, now - REMINDER_SECONDS))]

    def delivered(self, notices: list[dict], succeeded: bool, now: float) -> None:
        with self.connect() as db:
            # `delivered` is 1 on success, otherwise minus the failed attempts so far.
            db.executemany("""UPDATE activity SET last_notice=?,
                notices=notices+(? OR COALESCE(delivered,0)<=?),
                delivered=CASE WHEN ? THEN 1 ELSE MIN(COALESCE(delivered,0),0)-1 END
                WHERE client=? AND session=? AND activity=? AND notice=? AND started=? AND notices=?""",
                [(now, succeeded, 1 - DELIVERY_ATTEMPTS, succeeded, row["client"], row["session"], row["activity"], row["notice"],
                  row["started"], row["notices"]) for row in notices])

    def status(self) -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute("""SELECT client, project, session, operation, state,
                started, progress, notices, last_notice, delivered FROM activity ORDER BY updated DESC LIMIT 100""")]


def native_notifications(notices: list[dict]) -> str:
    """Show the notices. Returns how ("toast" or "window"), or "" when nothing was shown."""
    if os.name != "nt":
        return ""
    payload = []
    for row in notices:
        state = row["notice"]
        title = f"{row['client']} {state.replace('_', ' ').lower()}"
        if row["notices"]:
            title += " reminder"
        body = MESSAGES[state].format(operation=row["operation"])
        if row["notices"] and state == "WAITING_PERMISSION":
            body += " If you already approved it, it is still running."
        tag = identifier(f"{row['client']}:{row['session']}:{row.get('activity', 'test')}")[:16]
        payload.append({"title": title, "body": f"Project {row['project'][:10]} | "
                        f"Session {row['session'][:10]} | {body}", "tag": tag})
    system_directory = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(system_directory, len(system_directory))
    if not 0 < length < len(system_directory):
        return ""
    program = Path(system_directory.value) / "WindowsPowerShell/v1.0/powershell.exe"
    try:
        child = subprocess.Popen([str(program), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
                                  "-File", str(Path(__file__).with_name("watchdog_toast.ps1"))],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError:
        return ""
    shown: list[str] = []

    def exchange() -> None:
        try:
            with child.stdin:
                child.stdin.write(json.dumps(payload).encode("ascii"))
            shown.append(child.stdout.readline().decode("ascii", "replace").strip())
        except OSError:
            pass  # the process ended first; an empty result reports the failure

    reader = threading.Thread(target=exchange, daemon=True)
    reader.start()
    reader.join(NOTIFY_SECONDS)
    method = shown[0] if shown and shown[0] in {"toast", "window"} else ""
    if not method:
        child.kill()
        reader.join(1)
    if not reader.is_alive():
        child.stdout.close()
    # A fallback window outlives this call and closes itself. Popen reaps it later.
    return method


def supervisor_lock(store: Store):
    from heavy import _try_lock

    store.path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = store.path / "supervisor.lock"
    if store.path.is_symlink() or path.is_symlink():
        raise OSError("redirected supervisor lock")
    handle = path.open("a+b")
    if _try_lock(handle):
        return handle
    handle.close()
    return None


def ensure_running(store: Store) -> None:
    if (store.path / "disabled").exists():
        return
    lock = supervisor_lock(store)
    if lock is None:
        return
    with lock:
        options = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} \
            if os.name == "nt" else {"start_new_session": True}
        subprocess.Popen([sys.executable, str(Path(__file__).absolute()), "_supervise"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True, **options)


def script_version() -> int:
    try:
        return Path(__file__).stat().st_mtime_ns
    except OSError:
        return 0


def supervise(store: Store) -> bool:
    lock = supervisor_lock(store)
    # The starter may still be releasing the lock. Another supervisor wins if it persists.
    # A status query also holds it for a moment.
    end = time.monotonic() + 2
    while lock is None and time.monotonic() < end:
        time.sleep(0.1)
        lock = supervisor_lock(store)
    if lock is None:
        return False
    with lock:
        next_prune = 0.0
        installed = script_version()
        # After a deployment the next hook starts the new version.
        while not (store.path / "disabled").exists() and script_version() == installed:
            try:
                now = time.time()
                prune = time.monotonic() >= next_prune
                notices = store.tick(now, prune=prune)
                if prune:
                    next_prune = time.monotonic() + 60
                if notices:
                    store.delivered(notices, bool(native_notifications(notices)), time.time())
            except sqlite3.OperationalError as exc:
                # Another hook can win this poll. Schema/I/O errors must stop the worker.
                if exc.sqlite_errorcode not in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                    raise
            time.sleep(POLL_SECONDS)
    return True


def emit(*args, **kwargs) -> int:
    """Record one observation. Returns the run of equivalent failures it extends, else 0."""
    global unavailable
    store = Store()
    if (store.path / "disabled").exists():
        return 0
    try:
        client = args[0]
        if client in CLIENT_PROGRAMS or client == "heavy":
            kwargs["host"] = client_process(client)
        if client == "heavy":
            born = process_born(os.getpid())
            kwargs["process"] = (os.getpid(), born) if born else None
        failures = store.record(*args, **kwargs)
        ensure_running(store)
        return failures
    except (OSError, sqlite3.Error) as exc:
        if not unavailable:  # a long queued build reports progress every few seconds
            print(f"[watchdog] local state unavailable ({type(exc).__name__})", file=sys.stderr)
        unavailable = True
        return 0


def android_blocker(project: str, reason: str | None) -> None:
    if reason is None or reason in ANDROID_REASONS:
        emit("android", project, project, "device", reason or "tool",
             "WAITING_INPUT" if reason else "COMPLETED")


def read_payload() -> dict:
    raw = sys.stdin.buffer.read(MAX_PAYLOAD + 1)
    if len(raw) > MAX_PAYLOAD:
        return {}
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def string(data: dict, key: str, default: str = "") -> str:
    value = data.get(key)
    return value if isinstance(value, str) else default


def observe_hook(client: str, payload: dict, state: str, *, key: str | None = None,
                 operation: str | None = None, fallback: bool = False, match_wait: bool = False) -> None:
    tool = string(payload, "tool_name")
    inputs = payload.get("tool_input")
    command = string(inputs, "command") if isinstance(inputs, dict) else ""
    if payload.get("hook_event_name") == "PreToolUse" and isinstance(inputs, dict):
        from guard import check_tool

        if check_tool(tool, inputs, string(payload, "cwd", os.getcwd())):
            return  # our guard refuses this call, so no result event will ever close it
    if command:
        from guard import unwrap_queued

        command = unwrap_queued(command)
    request = payload.get("hook_event_name") == "PermissionRequest"
    fingerprint = command or (json.dumps({k: v for k, v in inputs.items() if k != "description"},
                                         sort_keys=True) if isinstance(inputs, dict) else "")
    if not fingerprint and operation == "model" and key == "model-request":
        fingerprint = "model-request"
    activity = key or string(payload, "tool_use_id") or f"{tool}:{fingerprint}"
    emit(client, string(payload, "cwd", os.getcwd()), string(payload, "session_id"), activity,
         operation or operation_for(tool, command), state, command=fingerprint, fallback=fallback,
         match_wait=match_wait, request=request)


def opencode_event(payload: dict) -> None:
    activity = string(payload, "activity", "turn")
    tool, command = string(payload, "tool"), string(payload, "command")
    fingerprint = command or ("model-step" if activity == "model-step" else "")
    emit("opencode", string(payload, "cwd", os.getcwd()), string(payload, "session"), activity,
         operation_for(tool, command) if tool else "model", string(payload, "state"), command=fingerprint)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "status", "stop", "uninstall", "test-notification",
                                           "project", "opencode-event", "_supervise"))
    action = parser.parse_args(argv).action
    store = Store()
    disabled = store.path / "disabled"
    if action == "_supervise":
        supervise(store)
    elif action == "start":
        disabled.unlink(missing_ok=True)
        ensure_running(store)
    elif action in {"stop", "uninstall"}:
        store.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        with disabled.open("a", encoding="ascii"):
            pass
        end = time.monotonic() + 6
        while (lock := supervisor_lock(store)) is None and time.monotonic() < end:
            time.sleep(0.1)
        if lock is None:
            print("Supervisor has not stopped yet.", file=sys.stderr)
            return 1
        with lock:
            if action == "uninstall":
                (store.path / "state.sqlite3").unlink(missing_ok=True)
    elif action == "status":
        running = False
        if store.path.exists():
            lock = supervisor_lock(store)
            running = lock is None
            if lock is not None:
                lock.close()
        rows = store.status() if (store.path / "state.sqlite3").exists() else []
        print(json.dumps({"supervisor": "running" if running else "stopped",
                          "disabled": disabled.exists(), "activity": rows}, indent=2))
    elif action == "project":
        print(project_id(os.getcwd())[:10])
    elif action == "opencode-event":
        opencode_event(read_payload())
    elif action == "test-notification":
        start = time.monotonic()
        method = native_notifications([{"notice": "WAITING_INPUT", "operation": "input", "notices": 0,
                                       "client": "watchdog-test", "project": "test", "session": "test"}])
        print(f"Notification {'shown as ' + method if method else 'unavailable'} in {time.monotonic()-start:.2f}s")
        return 0 if method else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
