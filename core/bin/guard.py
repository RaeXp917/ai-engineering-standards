"""PreToolUse guard. Local adaptation of GeorgeGento's MIT guard (UPSTREAM-LICENSE).

No allow decision: ordinary calls still pass through the client's permission checks.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

from redact import field_kind

MAX_NESTING = 3
# --- secret files ----------------------------------------------------------------
ENV_FILE = re.compile(r"^(?:.*\.env|\.env\..+|\.envrc)$")
ENV_TEMPLATE = re.compile(r"\.(?:example|sample|template|dist|defaults?|schema)$")
SECRET_FILE = re.compile(
    r"(?:\.(?:pem|key|p12|pfx|jks|keystore)|^id_(?:rsa|dsa|ecdsa|ed25519)|^\.npmrc|^\.netrc|^\.pypirc"
    r"|^\.git-credentials|^credentials(?:\.(?:json|ya?ml|toml|ini|csv))?|^secrets?\.(?:json|ya?ml|toml|env))$")
SECRET_DIRS = frozenset({".ssh", ".aws", ".gnupg", ".kube", ".azure"})
SECRET_NAMES = frozenset({"keystore.properties", "signing.properties", "secrets.properties",
                          "auth.json", ".envrc", ".git-credentials", "credentials.db"})
PROPERTIES = frozenset({"gradle.properties", "local.properties"})
PROPERTY_KEY = re.compile(r"(?m)^\s*([\w.-]+)(?:\s*[:=]|\s+)")
SDK_FILTER = re.compile(r"^\^sdk\\?\.dir(?:=|\$)?$", re.I)
PATH_SEPARATOR = re.compile(r"[\\/]+")


def secret_rule(path: str) -> str | None:
    """'env-file' or 'secret-file' when `path` names a secret file, else None.

    Only the name and the folder names are looked at, so relative paths, `..` and
    either slash direction give the same answer.

    Example:
        >>> secret_rule("./api/../.env.local"), secret_rule(".env.example"), secret_rule("src/app.ts")
        ('env-file', None, None)
    """
    parts = [part.lower() for part in PATH_SEPARATOR.split(path.strip().strip("\"'")) if part]
    if not parts:
        return None
    name = parts[-1]
    if ENV_FILE.match(name) and not ENV_TEMPLATE.search(name):
        return "env-file"
    if (name in SECRET_NAMES or name.endswith((".pkcs12", ".pk8"))
            or SECRET_FILE.search(name) or SECRET_DIRS.intersection(parts)):
        return "secret-file"
    return None


def properties_sensitive(text: str) -> bool:
    return any(field_kind(key) == "credential" for key in PROPERTY_KEY.findall(text))


def protected_path(path: str, cwd: str) -> str | None:
    rule = secret_rule(path)
    if rule or PATH_SEPARATOR.split(path)[-1].lower() not in PROPERTIES:
        return rule
    source = Path(cwd) / Path(path.replace("\\", "/")).expanduser()
    if not source.exists():
        return None
    if not source.is_file() or source.stat().st_size > 1024 * 1024:
        return "secret-file"
    return "secret-file" if properties_sensitive(source.read_text("utf-8-sig")) else None


# --- shell parsing ---------------------------------------------------------------
@dataclass(frozen=True)
class Finding:
    rule: str
    detail: str


@dataclass(frozen=True)
class Segment:
    """One command of a pipeline or list; `piped` = it reads the previous command's output."""
    tokens: tuple[str, ...]
    piped: bool


LEXER = re.compile(r"(?P<sep>\|\||&&|[;|\n&])|(?P<word>(?:[^\s\"';|&]+|\"(?:[^\"\\]|\\.)*\"|'[^']*')+)")
QUOTED = re.compile(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'")
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
COMMAND_PREFIXES = frozenset({"sudo", "command", "exec", "time", "nohup", "env"})
EXECUTABLE_SUFFIX = re.compile(r"\.(?:exe|cmd|bat|ps1|sh)$")


def _unquote(word: str) -> str:
    return QUOTED.sub(lambda m: m.group(1) if m.group(1) is not None else m.group(2), word)


def split_segments(command: str) -> list[Segment]:
    """Split a shell command line on `;`, `&&`, `||`, `|`, `&` and newlines, outside quotes."""
    segments: list[Segment] = []
    tokens: list[str] = []
    piped = False
    for match in LEXER.finditer(command):
        if match.group("word") is not None:
            tokens.append(_unquote(match.group("word")))
            continue
        if tokens:
            segments.append(Segment(tuple(tokens), piped))
        tokens, piped = [], match.group("sep") == "|"
    if tokens:
        segments.append(Segment(tuple(tokens), piped))
    return segments


def _strip_prefixes(tokens: tuple[str, ...]) -> tuple[str, ...]:
    """Drop leading `VAR=x`, `sudo`, `env VAR=x` and the like; a bare `env` stays."""
    index = 0
    while index < len(tokens) - 1:
        token, following = tokens[index].lower(), tokens[index + 1]
        # `env` is a prefix only when it sets a variable or takes a flag: `env > all.txt` is a dump.
        runs_command = ENV_ASSIGNMENT.match(following) or following.startswith("-")
        if not (ENV_ASSIGNMENT.match(tokens[index]) or (token in COMMAND_PREFIXES and (token != "env" or runs_command))):
            break
        index += 1
    return tokens[index:]


def _command_name(token: str) -> str:
    """'get-content' for `(Get-Content`, 'python' for `C:/py/python.exe`."""
    return EXECUTABLE_SUFFIX.sub("", PATH_SEPARATOR.split(token.lower().lstrip("({"))[-1])


# --- rule: secret files reached through the shell ---------------------------------
READERS = frozenset({
    "cat", "type", "less", "more", "head", "tail", "bat", "nl", "strings", "xxd", "od", "hexdump",
    "grep", "egrep", "fgrep", "rg", "ag", "findstr", "awk", "sed", "cut", "sort", "uniq", "tee",
    "base64", "jq", "yq", "diff", "wc", "vi", "vim", "nano", "code", "notepad",
    "get-content", "gc", "select-string", "sls", "import-csv", "out-file", "set-content", "add-content",
})
# The last path is the destination; a secret file may be written there (e.g. from .env.example).
COPIERS = frozenset({"cp", "copy", "mv", "move", "scp", "rsync", "copy-item", "cpi", "move-item", "mi",
                     "xcopy", "robocopy", "ln"})
GIT_CONTENT_COMMANDS = frozenset({"show", "diff", "add", "blame", "cat-file", "grep", "log"})
INTERPRETERS = frozenset({"python", "python3", "py", "node", "ruby", "perl", "php", "deno", "bun"})
INLINE_CODE_FLAGS = frozenset({"-c", "-e", "-r", "-p", "--eval", "--print"})
STRING_LITERAL = re.compile(r"[\"']([^\"'\n]{1,200})[\"']")
TOKEN_EDGES = "()`<>@,;"
# Their first plain argument is a pattern or program, not a file: `grep process.env src`, `jq .env x.json`.
PROGRAM_FIRST = frozenset({"grep", "egrep", "fgrep", "rg", "ag", "findstr", "select-string", "sls",
                           "sed", "awk", "jq", "yq"})
# With one of these the pattern is given by flag, so every plain argument is a file.
PATTERN_FLAGS = frozenset({"-e", "--regexp", "-f", "--file", "-pattern"})
# The value of these is a pattern or a filter, never a file that gets read.
NON_PATH_VALUE_FLAGS = frozenset({"-e", "--regexp", "-g", "--glob", "--iglob", "--exclude", "--exclude-dir",
                                  "--include", "-t", "--type", "-S", "-G", "--grep", "-pattern"})
# Readers that often sit in the middle of a PowerShell line: `$c = Get-Content .env`.
INLINE_READERS = frozenset({"get-content", "gc", "select-string", "sls", "import-csv", "cat"})
REDIRECT = re.compile(r"^\d?(?:<|>{1,2})(?!<)(?P<target>[^<>&].*)$")
REDIRECT_OPERATORS = frozenset({"<", ">", ">>"})
# A file opened by name in code: `[IO.File]::ReadAllText(".env")`, `readFileSync('.env')`.
FILE_READ_CALL = re.compile(
    r"(?:ReadAll(?:Text|Lines|Bytes)|readFileSync|readFile|\bopen)\s*\(\s*[\"']([^\"'\n]{1,200})[\"']",
    re.IGNORECASE)


def _path_candidates(token: str) -> list[str]:
    """Spellings of a token that may be a path: `--file=.env`, `@.env`, `HEAD:.env`, `.env*`."""
    stripped = token.strip(TOKEN_EDGES)
    candidates = [stripped]
    for separator in ("=", ":"):
        if separator in stripped:
            candidates.append(stripped.rsplit(separator, 1)[1].strip(TOKEN_EDGES))
    # `cat .env*` reads .env: test the name without its wildcards too.
    return candidates + [re.sub(r"[*?]", "", candidate) for candidate in candidates
                         if "*" in candidate or "?" in candidate]


def _flag_name(arg: str) -> str:
    """The flag without its `=value`; long flags lower-cased (PowerShell), short ones as typed (`-S` is not `-s`)."""
    flag = arg.split("=", 1)[0]
    return flag.lower() if len(flag) > 2 else flag


def _file_operands(args: tuple[str, ...], program_first: bool) -> list[str]:
    """The arguments that may name a file that is read: no patterns, no filter values, no `!exclusions`."""
    pattern_pending = program_first and not any(_flag_name(arg) in PATTERN_FLAGS for arg in args)
    operands, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif _flag_name(arg) in NON_PATH_VALUE_FLAGS:
            skip = "=" not in arg
        elif arg.startswith("!"):
            continue
        elif pattern_pending and not arg.startswith("-"):
            pattern_pending = False
        else:
            operands.append(arg)
    return operands


def _secret_in(tokens, cwd: str) -> Finding | None:
    for token in tokens:
        for candidate in _path_candidates(token):
            rule = protected_path(candidate, cwd)
            if rule:
                return Finding(rule, candidate)
    return None


def _secret_file_findings(name: str, args: tuple[str, ...], cwd: str) -> list[Finding]:
    found: Finding | None = None
    if name in READERS:
        operands = _file_operands(args, name in PROGRAM_FIRST)
        if name in {"rg", "grep", "select-string"} and len(args) == 2 and SDK_FILTER.fullmatch(args[0]):
            operands = [arg for arg in operands if PATH_SEPARATOR.split(arg)[-1].lower() not in PROPERTIES]
        found = _secret_in(operands, cwd)
    elif name in COPIERS:
        paths = [arg for arg in args if not arg.startswith("-")]
        found = _secret_in(paths, cwd)
    elif name == "git":
        subcommand, rest = _git_subcommand(args)
        if subcommand in GIT_CONTENT_COMMANDS:
            found = _secret_in(_file_operands(rest, subcommand == "grep"), cwd)
    elif name in INTERPRETERS:
        for flag, code in zip(args, args[1:]):
            if flag in INLINE_CODE_FLAGS:
                found = found or _secret_in(STRING_LITERAL.findall(code), cwd)
    if not found:  # a reader later in the line: `$c = Get-Content .env`, `foreach ($l in (gc .env))`
        for index, arg in enumerate(args):
            if _command_name(arg) in INLINE_READERS:
                found = _secret_in(_file_operands(args[index + 1:], False), cwd)
                break
    if not found:  # redirection works with any command: `mail x < .env`, `echo KEY=1 >> .env`
        redirected = [match.group("target") for match in map(REDIRECT.match, args) if match]
        redirected += [after for before, after in zip(args, args[1:]) if before in REDIRECT_OPERATORS]
        found = _secret_in(redirected, cwd)
    return [found] if found else []


# --- rule: dumping the environment ------------------------------------------------
ENV_DRIVE = re.compile(r"^env:[\\/*]?$", re.IGNORECASE)
BARE_ENV_COMMANDS = frozenset({"env", "printenv", "set"})
# `docker compose config` forms that print names only, no values.
COMPOSE_NAMES_ONLY = frozenset({"--services", "--quiet", "-q", "--profiles", "--images", "--volumes", "--hash"})


def _env_dump_findings(name: str, args: tuple[str, ...]) -> list[Finding]:
    lowered = [arg.lower() for arg in args]
    if name in INTERPRETERS and re.search(
            r"print\((?:dict\()?os\.environ\)|console\.log\(process\.env\)", " ".join(args)):
        return [Finding("env-dump", name)]
    # Whole environment dumps stay protected even if piped to a filter.
    # `env > all.txt` is still the whole environment: redirections are not arguments.
    plain = [arg for index, arg in enumerate(args)
             if not REDIRECT.match(arg) and arg not in REDIRECT_OPERATORS
             and not (index and args[index - 1] in REDIRECT_OPERATORS)]
    if name in BARE_ENV_COMMANDS and (not plain or all(arg.startswith("-") for arg in plain)):
        return [Finding("env-dump", name)]
    if any(ENV_DRIVE.match(arg) for arg in args) or "getenvironmentvariables()" in name:
        return [Finding("env-dump", f"{name} Env:")]
    compose = (name == "docker" and lowered[:2] == ["compose", "config"]) or (
        name == "docker-compose" and lowered[:1] == ["config"])
    if compose and not COMPOSE_NAMES_ONLY.intersection(lowered):
        return [Finding("env-dump", "docker compose config")]
    return []


# --- rule: recursive delete -------------------------------------------------------
DELETERS = frozenset({"rm", "remove-item", "ri", "del", "erase", "rd", "rmdir"})
# cmd-style switches (`/s`, `/q`) exist only for these; elsewhere `/c` may be a real path.
SLASH_SWITCH_DELETERS = frozenset({"del", "erase", "rd", "rmdir"})
SLASH_SWITCH = re.compile(r"^/[a-zA-Z]$")
# PowerShell parameters whose next token is a value, not a path to delete.
VALUE_FLAGS = frozenset({"-erroraction", "-ea", "-include", "-exclude", "-filter", "-warningaction"})
PATH_FLAG_WITH_VALUE = re.compile(r"^-(?:path|literalpath|lp):(?P<value>.+)$", re.IGNORECASE)
def _delete_targets(name: str, args: tuple[str, ...]) -> list[str] | None:
    """Resolve literal delete operands. An unknown target cannot be treated as scratch."""
    if name not in DELETERS:
        return None
    slash_switches = name in SLASH_SWITCH_DELETERS
    targets, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg.lower() in VALUE_FLAGS:
            skip = True
        elif PATH_FLAG_WITH_VALUE.match(arg):  # `-Path:dist`
            targets.extend(part for part in PATH_FLAG_WITH_VALUE.match(arg).group("value").split(",") if part)
        elif not arg.startswith("-") and not (slash_switches and SLASH_SWITCH.match(arg)):
            targets.extend(part for part in arg.split(",") if part)
    return targets


def _delete_findings(name: str, args: tuple[str, ...], cwd: str) -> list[Finding]:
    targets = _delete_targets(name, args)
    if targets is None:
        return []
    # Only literal descendants of the project's disposable output folder.
    root = Path(cwd).resolve()
    scratch = root / ".output"
    if targets and scratch.resolve() == scratch and all(
            not re.search(r"[$%*?\[\]{}~]", target)
            and scratch in (root / target.replace("\\", "/")).resolve().parents
            for target in targets):
        return []
    return [Finding("delete", name)]


# --- rule: destructive database statements ----------------------------------------
DB_DESTRUCTIVE = re.compile(
    r"\bdrop\s+(?:table|database|schema|collection|index|view|user|role)\b|\btruncate\s+(?:table\s+)?[\w.\"`\[]"
    r"|\bdelete\s+from\s+[\w.\"`\[\]]+(?![^;]*\bwhere\b)|\bflush(?:all|db)\b"
    r"|\bdropDatabase\s*\(|\.drop\s*\(\s*\)|\.(?:deleteMany|remove)\s*\(\s*\{\s*\}\s*\)",
    re.IGNORECASE)
# The statement only counts when a database client is there to run it: a commit message,
# a search or a migration file being written merely mentions it.
DB_CLIENTS = frozenset({"psql", "mysql", "mariadb", "sqlite3", "sqlcmd", "mongosh", "mongo", "redis-cli",
                        "cockroach", "clickhouse-client"})
# Tool commands that wipe a database without any SQL on the command line.
DB_TOOL_RESET = re.compile(
    r"\bprisma\s+migrate\s+reset\b|--force-reset\b|\bmanage\.py\s+flush\b|\bschema:drop\b|\bdb:drop\b"
    r"|\bmigrate:fresh\b", re.IGNORECASE)
TEXT_ONLY_COMMANDS = frozenset({"grep", "egrep", "fgrep", "rg", "ag", "findstr", "select-string", "sls",
                                "echo", "write-output", "write-host", "printf", "git", "gh", "cat", "tee"})


def _db_finding(text: str) -> list[Finding]:
    match = DB_DESTRUCTIVE.search(text)
    return [Finding("db-destructive", " ".join(match.group(0).split()))] if match else []


def _db_findings(command: str, segments: list["Segment"]) -> list[Finding]:
    """Destructive statements a database client or inline script would run, and tool resets.

    With a client anywhere on the line the whole line is read, so a statement piped in
    (`echo "DROP TABLE x" | psql`) or given as a here-document counts too.
    """
    findings: list[Finding] = []
    names = []
    for segment in segments:
        tokens = _strip_prefixes(segment.tokens)
        name = _command_name(tokens[0])
        names.append(name)
        text = " ".join(tokens)
        if name in INTERPRETERS and INLINE_CODE_FLAGS.intersection(tokens[1:]):
            findings += _db_finding(text)
        if name not in TEXT_ONLY_COMMANDS and DB_TOOL_RESET.search(text):
            findings.append(Finding("db-destructive", " ".join(DB_TOOL_RESET.search(text).group(0).split())))
    if DB_CLIENTS.intersection(names):
        findings += _db_finding(command)
    return findings[:1]


# --- rule: git ----------------------------------------------------------------------
GIT_VALUE_OPTIONS = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})


def _git_subcommand(args: tuple[str, ...]) -> tuple[str, tuple[str, ...]]:
    """('push', ('--force', 'origin')) for `git -C repo push --force origin`."""
    index = 0
    while index < len(args):
        if args[index] in GIT_VALUE_OPTIONS:
            index += 2
        elif args[index].startswith("-"):
            index += 1
        else:
            return args[index].lower(), args[index + 1:]
    return "", ()


def _short_flag(args: tuple[str, ...], letter: str) -> bool:
    return any(arg.startswith("-") and not arg.startswith("--") and letter in arg for arg in args)


def _git_findings(args: tuple[str, ...]) -> list[Finding]:
    subcommand, rest = _git_subcommand(args)
    risky = (
        (subcommand == "push" and (_short_flag(rest, "f") or any(
            arg.startswith("--force") or (arg.startswith("+") and len(arg) > 1) for arg in rest)))
        or subcommand in {"rebase", "filter-branch", "filter-repo", "reset", "restore"}
        or (subcommand == "push" and any(v in {"--mirror", "--delete", "-d"} or v.startswith(":") for v in rest))
        or (subcommand == "checkout" and any(v in {"--", "-f", "--force", "."} for v in rest))
        or (subcommand == "branch" and any(v in {"-D", "-d", "--delete", "--force"} for v in rest))
        or (subcommand == "commit" and "--amend" in rest)
        or (subcommand == "stash" and rest[:1] not in (("list",), ("show",)))
        or (subcommand == "clean" and (_short_flag(rest, "f") or "--force" in rest))
        or (subcommand == "add" and any(arg in ("-A", "--all", ".") for arg in rest))
    )
    return [Finding("git-destructive", " ".join(("git", subcommand, *rest)))] if risky else []


# --- rule: uploads ------------------------------------------------------------------
# The host of a URL argument, not the word anywhere (`https://evil.example/localhost` is remote).
LOCAL_HOST = re.compile(r"^(?:[a-z][a-z0-9+.-]*://)?(?:localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)(?:[:/?]|$)",
                        re.IGNORECASE)
REMOTE_PATH = re.compile(r"^[^\\/:]{2,}:")  # `user@host:/path`; a drive letter (`C:`) is one character
NETWORK_SINKS = frozenset({"curl", "wget", "nc", "ncat", "netcat", "invoke-webrequest", "iwr",
                           "invoke-restmethod", "irm"})
REMOTE_COPIERS = frozenset({"scp", "sftp", "ftp"})
CURL_DATA_FLAGS = frozenset({"-d", "--data", "--data-binary", "--data-urlencode"})
CURL_FORM_FLAGS = frozenset({"-F", "--form"})
CURL_FILE_FLAGS = frozenset({"-T", "--upload-file"})
FORM_FILE = re.compile(r"=[@<]")
WEB_REQUEST_FILE_FLAG = "-infile"


def _upload_findings(name: str, args: tuple[str, ...], piped: bool) -> list[Finding]:
    urls = [arg for arg in args if "://" in arg]
    if urls and all(LOCAL_HOST.match(url) for url in urls):
        return []  # talking to a local dev server is ordinary testing
    if name in REMOTE_COPIERS:  # only sending counts: `scp host:/a .` is a download
        paths = [arg for arg in args if not arg.startswith("-")]
        sends = name != "scp" or (bool(paths) and bool(REMOTE_PATH.match(paths[-1])))
        return [Finding("upload", " ".join((name, *args))[:120])] if sends else []
    sends_file = False
    if name == "curl":
        for index, arg in enumerate(args):
            flag, _, inline = arg.partition("=")
            value = inline or (args[index + 1] if index + 1 < len(args) else "")
            # `-d @file` reads a file; `-d '{"mail":"a@b.io"}'` is an ordinary request body.
            if (arg.startswith("-T") or flag in CURL_FILE_FLAGS or (flag in CURL_DATA_FLAGS and value.startswith("@"))
                    or (flag in CURL_FORM_FLAGS and FORM_FILE.search(value))
                    or arg.startswith("-d@") or (arg.startswith("-F") and FORM_FILE.search(arg))):
                sends_file = True
    elif name == "wget":
        sends_file = any(arg.startswith("--post-file") or arg.startswith("--body-file") for arg in args)
    elif name in ("invoke-webrequest", "iwr", "invoke-restmethod", "irm"):
        sends_file = any(arg.lower() == WEB_REQUEST_FILE_FLAG for arg in args)
    if sends_file or (piped and name in NETWORK_SINKS):
        return [Finding("upload", " ".join((name, *args))[:120])]
    return []


# --- commands inside commands ---------------------------------------------------------
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "powershell", "pwsh", "cmd"})
SHELL_COMMAND_FLAGS = frozenset({"-c", "-lc", "-command", "/c", "/k"})
# Anchored at the start: text that merely mentions the wrapper must not hide what precedes it.
HEAVY_BASH = re.compile(r"^\"[^\"]*\" \"[^\"]*heavy\.py\" run (?:--raw )?(?:--noninteractive )?--shell \w+ -- (?P<quoted>.+)$",
                        re.DOTALL)
HEAVY_POWERSHELL = re.compile(r"^\$env:AW_HEAVY_CMD = '(?P<literal>(?:[^']|'')*)';")
# `$(...)` and backtick bodies run as commands of their own.
SUBSTITUTION = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")


def unwrap_queued(command: str) -> str:
    """The original command when the heavy queue already wrapped it, else `command`.

    Only the start is matched, so text after the wrapper is not returned. A caller that
    decides whether a command is allowed must inspect the full text as well.
    """
    powershell = HEAVY_POWERSHELL.match(command)
    if powershell:
        return powershell.group("literal").replace("''", "'")
    bash = HEAVY_BASH.match(command)
    if bash:
        try:
            return shlex.split(bash.group("quoted"))[0]
        except (ValueError, IndexError):
            return command
    return command


def check_command(command: str, cwd: str, depth: int = 0) -> list[Finding]:
    """Every rule a shell command line breaks (bash or PowerShell syntax)."""
    queued = unwrap_queued(command)
    segments = split_segments(command)
    findings: list[Finding] = _db_findings(command, segments)
    if queued != command:  # always shorter, so this ends without spending nesting depth
        findings += check_command(queued, cwd, depth)
    if os.name == "nt" and re.search(r"\b(?:start-process|saps|start)\b", command, re.I):
        from heavy import retained_pipe_risk

        if retained_pipe_risk(command):
            findings.append(Finding("detached-output-pipe", "Start-Process"))
    for path in FILE_READ_CALL.findall(command):
        rule = protected_path(path, cwd)
        if rule:
            findings.append(Finding(rule, path))
    for segment in segments:
        tokens = _strip_prefixes(segment.tokens)
        name, args = _command_name(tokens[0]), tokens[1:]
        findings += _secret_file_findings(name, args, cwd)
        findings += _env_dump_findings(name, args)
        if name in INTERPRETERS and depth < MAX_NESTING and "--" in args and any(
                item.endswith("heavy.py") for item in args):
            findings += check_command(" ".join(args[args.index("--") + 1:]), cwd, depth + 1)
        findings += _delete_findings(name, args, cwd)
        findings += _upload_findings(name, args, segment.piped)
        if name == "git":
            findings += _git_findings(args)
        if name in {"get-content", "cat", "gc", "set-content", "add-content", "out-file", "echo", "printf"}:
            if any(PATH_SEPARATOR.split(arg)[-1].lower() in PROPERTIES for arg in args):
                if any(properties_sensitive(arg) for arg in args):
                    findings.append(Finding("secret-file", name))
        if name in SHELLS and depth < MAX_NESTING:
            for flag, inner in zip(args, args[1:]):
                if flag.lower() in SHELL_COMMAND_FLAGS:
                    findings += check_command(inner, cwd, depth + 1)
    if depth < MAX_NESTING:
        for match in SUBSTITUTION.finditer(command):
            findings += check_command(match.group(1) or match.group(2) or "", cwd, depth + 1)
    return findings


# --- file tools -------------------------------------------------------------------------
PATH_TOOLS = {"read": ("file_path",), "edit": ("file_path",), "write": ("file_path",),
              "multiedit": ("file_path",), "glob": ("pattern",), "grep": ("path", "glob")}
SHELL_TOOLS = frozenset({"bash", "powershell"})


def check_tool(tool: str, tool_input: dict, cwd: str) -> list[Finding]:
    """Findings for one tool call. `tool` is case-insensitive; unknown tools give none."""
    tool = tool.lower()
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            raise ValueError("missing shell command")
        return check_command(command, cwd)
    findings = []
    if tool == "apply_patch":
        patch = tool_input.get("command", "")
        for action, path in re.findall(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+)$", patch, re.M):
            if action == "Delete File" and _delete_findings("rm", (path,), cwd):
                findings.append(Finding("delete", action))
            findings += check_tool("edit", {"file_path": path, "new_string": patch.replace("\n+", "\n")}, cwd)
    for field in PATH_TOOLS.get(tool, ()):
        value = tool_input.get(field)
        if not isinstance(value, str):
            continue
        # A search glob such as `.env*` or `**/*.pem` targets the same files as the name itself.
        rule = protected_path(value.replace("*", "") if field in {"glob", "pattern"} else value, cwd)
        if PATH_SEPARATOR.split(value)[-1].lower() in PROPERTIES and any(
                properties_sensitive(tool_input.get(key, "")) for key in ("content", "new_string")):
            rule = "secret-file"
        if rule:
            findings.append(Finding(rule, f"{tool} {value}"))
    return findings


def opencode_call(tool: str, tool_input: dict, cwd: str) -> tuple[str, dict, str]:
    """An OpenCode V2 tool call in the names `check_tool` knows. Other tools pass through unchanged."""
    if tool == "shell":
        return "bash", tool_input, str(Path(cwd) / (tool_input.get("workdir") or "."))
    if tool in {"patch", "apply_patch"}:
        return "apply_patch", {"command": tool_input.get("patchText", "")}, cwd
    if tool == "grep":
        return tool, {**tool_input, "glob": tool_input.get("include")}, cwd
    return tool, {**tool_input, "file_path": tool_input.get("path"), "new_string": tool_input.get("newString", "")}, cwd


def refusal(rule: str) -> str:
    return f"Protected operation ({rule}). Use a bounded, non-sensitive alternative or obtain user review."


def decision(rule: str) -> dict:
    # Never echo the original path, command, credential or exception.
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": refusal(rule)}}


def main(args: list[str]) -> int:
    try:
        if args == ["hook"]:
            payload = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
            findings = check_tool(payload["tool_name"], payload["tool_input"], payload.get("cwd") or os.getcwd())
            if findings:
                print(json.dumps(decision(findings[0].rule)))
            return 0
        if args == ["opencode"]:
            payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
            findings = check_tool(*opencode_call(payload["tool"], payload["input"], payload["cwd"]))
            if findings:
                print(refusal(findings[0].rule))
            return 0
        if len(args) == 2 and args[0] == "check":
            field = "command" if args[1].lower() in SHELL_TOOLS else "file_path"
            findings = check_tool(args[1], {field: sys.stdin.buffer.read().decode("utf-8-sig")}, os.getcwd())
            if findings:
                print("deny", findings[0].rule)
            return int(bool(findings))
    except Exception:
        if args == ["hook"]:
            print(json.dumps(decision("guard unavailable")))
            return 0
        print("Guard inspection failed.", file=sys.stderr)
        return 2
    print("usage: guard.py hook | opencode | check bash|powershell|read|edit|write", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
