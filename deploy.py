#!/usr/bin/env python3
"""Deploy agent-workflows into an AI coding agent's config directory.

Renders core/ (rules, guidelines, roles, protocols, skills) for one harness:

  claude-code -> ~/.claude : CLAUDE.md (@imports), agents/<role>.md, skills/,
                             a PreToolUse hook routing heavy commands to the queue,
                             a SessionStart hook reporting leftover agent worktrees,
                             the Lead model in settings.json when the user chose one
  codex       -> ~/.codex  : AGENTS.md (always-loaded files inlined),
                             agents/<role>.toml, skills in ~/.agents/skills,
                             the queue's lock dir and the memory dir made writable in its
                             sandbox (config.toml)
  opencode    -> ~/.config/opencode : AGENTS.md (inlined, plus notes for the Lead model
                             from adapters/opencode/models/), agents/<role>.md, skills/,
                             a plugin routing heavy shell commands to the queue and the
                             chosen Lead model in opencode.json

Role models and max_parallel come from profiles/<name>.toml, overridden by the
user's ~/.agent-memory/settings.toml, overridden by --max-parallel. The scripts in
core/bin/ (heavy queue, worktree cleanup) are shared by all harnesses at
~/.agent-workflows/bin/.
Managed configuration is replaced without local snapshots; recovery uses GitHub history.

The user's personal memory (~/.agent-memory/, tool-neutral) is referenced from every
harness's instructions. It is seeded once if missing and NEVER modified afterwards.

Usage:
    python deploy.py                          # claude-code, profile "claude"
    python deploy.py --tool codex             # codex, profile "openai"
    python deploy.py --tool opencode          # opencode, profile "opencode"
    python deploy.py --profile local          # pick another role->model profile
    python deploy.py --max-parallel 3         # default parallel code-changing agents
    python deploy.py --dry-run                # show what would happen, change nothing
    python deploy.py --link                   # symlink copied dirs (edits stay live)
    python deploy.py --target PATH            # deploy somewhere other than the default
    python deploy.py --no-hook                # don't install the queue hook/plugin/sandbox root
"""
from __future__ import annotations

import argparse
import json
import math
import tempfile
import os
import posixpath
import re
import shutil
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
CORE = REPO_ROOT / "core"
ADAPTERS = REPO_ROOT / "adapters"
PROFILES_DIR = REPO_ROOT / "profiles"
RULES_FILE = CORE / "rules.md"
AGENT_PROTOCOL = CORE / "protocols" / "agent-protocol.md"
# Deployed together to ~/.agent-workflows/bin/ (heavy.py imports heavy_parsers).
BIN_SCRIPTS = ("heavy.py", "heavy_parsers.py", "worktrees.py", "text_integrity.py",
               "redact.py", "guard.py", "UPSTREAM-LICENSE", "watchdog.py", "watchdog_toast.ps1",
               "android_preflight.py", "heavy_windows.py")

# core/ dirs the repo fully owns -> replaced wholesale at <target>/<name>.
OWNED_DIRS = ("guidelines", "roles", "protocols")
# Files the instructions file loads every session (paths relative to <target>).
ALWAYS_LOADED = (
    "guidelines/coding-standards.md",
    "roles/lead.md",
)
ALWAYS_LOADED_MARKER = "{{ALWAYS_LOADED}}"
MAX_PARALLEL_MARKER = "{{MAX_PARALLEL}}"
DEFAULT_MAX_PARALLEL = 1
# Roles that fall back to the profile's `specialist` model when they have no own entry.
SPECIALIST_ROLES = ("reviewer", "security", "tester", "e2e", "ui-ux")
# Unmanaged agents and skills have no reliable retirement record. Leave them alone.
# The Lead is the main session, not a subagent; it is loaded via the instructions file.
MAIN_SESSION_ROLE = "lead"
# Shared, harness-neutral home for the heavy queue (script + lock files).
SHARED_DIRNAME = ".agent-workflows"
# User-owned, tool-neutral memory. Deploy seeds missing files only and never touches existing ones.
MEMORY_DIRNAME = ".agent-memory"
MEMORY_INDEX_FILE = "MEMORY.md"
MEMORY_DIR_MARKER = "{{MEMORY_DIR}}"
MEMORY_INDEX_MARKER = "{{MEMORY_INDEX}}"
MEMORY_SEED_DIR = CORE / "memory-seed"
SETTINGS_FILE = "settings.toml"
HOOK_MATCHER = "Bash|PowerShell"
OPENCODE_PLUGIN = ADAPTERS / "opencode" / "plugins" / "heavy-queue.js"
# Per-model notes appended to opencode's AGENTS.md: <model id without provider>.md.
OPENCODE_MODEL_NOTES = ADAPTERS / "opencode" / "models"
OPENCODE_CONFIG_FILE = "opencode.json"
OPENCODE_SCHEMA = "https://opencode.ai/config.json"
HOOK_ID = "heavy.py\" hook"  # identifies our hook entry inside settings.json
SESSION_HOOK_ID = "worktrees.py\" list --quiet"  # identifies our SessionStart hook entry
WATCHDOG_ADAPTER = {"claude-code": "watchdog_claude.py", "codex": "watchdog_codex.py"}
WATCHDOG_EVENTS = {
    "claude-code": {"SessionStart": None, "SessionEnd": None, "UserPromptSubmit": None,
                    "PreToolUse": None, "PermissionRequest": None, "PermissionDenied": None,
                    "PostToolUse": None, "PostToolUseFailure": None, "Stop": None,
                    "StopFailure": None, "Interrupt": None, "MessageDisplay": None,
                    "Elicitation": None, "ElicitationResult": None,
                    "Notification": "permission_prompt|elicitation_dialog|elicitation_url_dialog|"
                                    "elicitation_complete|elicitation_response|agent_needs_input"},
    "codex": dict.fromkeys(("SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse",
                            "PermissionRequest", "PostToolUse", "PreModelRequest", "PostModelRequest",
                            "Stop", "Interrupt")),
}
CODEX_SANDBOX_TABLE = "sandbox_workspace_write"
CODEX_SANDBOX_HEADER = re.compile(rf"^\[{CODEX_SANDBOX_TABLE}\][ \t]*(#.*)?$", re.MULTILINE)
INLINE_WRITABLE_ROOTS = re.compile(
    r"^[ \t]*writable_roots[ \t]*=[ \t]*\[(?P<inner>[^\n\]]*)\][ \t]*(#.*)?$", re.MULTILINE)
RELATIVE_LINK = re.compile(r"\]\((guidelines|protocols|roles)/")
# A relative .md link: not a URL, anchor, absolute or drive path; optional #fragment kept apart.
INLINED_RELATIVE_LINK = re.compile(r"\]\((?![a-zA-Z][\w+.-]*:|[#/])([^)\s#]+\.md)(#[^)\s]*)?\)")


@dataclass(frozen=True)
class Tool:
    """How one harness consumes the rendered config."""
    name: str
    default_target: Path
    default_profile: str
    instructions_file: str
    agent_format: str  # "claude" | "codex" | "opencode"
    inline_always_loaded: bool  # False -> @import lines (Claude Code)
    hook: str | None  # how the heavy queue is wired in: "settings" | "plugin" | "sandbox" | None
    home_depth: int = 1  # how many levels above the target the user's home is

    @property
    def agent_ext(self) -> str:
        return ".toml" if self.agent_format == "codex" else ".md"

    def home(self, target: Path) -> Path:
        """The home dir implied by target, so --target sandboxes everything (tests, dry runs)."""
        if len(target.parents) <= self.home_depth:
            raise ValueError(f"--target {target}: target and derived home must be below the filesystem root")
        return target.parents[self.home_depth - 1]

    def skills_dir(self, target: Path) -> Path:
        # Codex reads user skills from ~/.agents/skills, not from inside ~/.codex.
        return self.home(target) / ".agents" / "skills" if self.name == "codex" else target / "skills"


TOOLS = {
    "claude-code": Tool("claude-code", Path.home() / ".claude", "claude", "CLAUDE.md",
                        "claude", inline_always_loaded=False, hook="settings"),
    "codex": Tool("codex", Path.home() / ".codex", "openai", "AGENTS.md",
                  "codex", inline_always_loaded=True, hook="sandbox"),
    "opencode": Tool("opencode", Path.home() / ".config" / "opencode", "opencode", "AGENTS.md",
                     "opencode", inline_always_loaded=True, hook="plugin", home_depth=2),
}


def load_profile(name: str) -> dict[str, str]:
    """Return the role -> model mapping from profiles/<name>.toml ("" = inherit)."""
    return _load_profile_file(name)["models"]


def _load_profile_file(name: str) -> dict:
    path = PROFILES_DIR / f"{name}.toml"
    profile = read_toml(path)
    validate_settings(profile, path, profile=True)
    return profile


def read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path} is not valid TOML ({exc})") from None
    except UnicodeError:
        raise ValueError(f"{path}: invalid UTF-8") from None


def require_table(value: object, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a table/object")
    return value


def validate_settings(data: dict, path: Path, *, profile: bool = False) -> None:
    for key in ("max_parallel", "heavy_log_keep"):
        value = data.get(key, 1)
        if type(value) is not int or value < 1:
            raise ValueError(f"{path}: {key} must be an integer >= 1")
    disk = data.get("min_free_disk_gb", 0)
    if type(disk) not in (int, float) or disk < 0 or disk > sys.float_info.max or not math.isfinite(disk):
        raise ValueError(f"{path}: min_free_disk_gb must be finite and >= 0")
    models = require_table(data.get("models", {}), f"{path}: models")
    if profile:
        for role in ("lead", "executor", "specialist", "escalation"):
            if role not in models:
                raise ValueError(f"{path}: missing models.{role}")
    for tool, mapping in ({"profile": models} if profile else models).items():
        field = f"{path}: models.{tool}"
        for role, model in require_table(mapping, field).items():
            if not re.fullmatch(r"[\w-]+", role) or not isinstance(model, str) or (
                    model and not re.fullmatch(r"[\w./:@+-]+", model)):
                raise ValueError(f"{field}.{role} must be a model ID or empty to inherit")


@dataclass(frozen=True)
class Settings:
    """Effective deploy settings after applying flag > user settings > profile."""
    models: dict[str, str]
    max_parallel: int
    lead_chosen: bool  # True when the user's settings.toml names the Lead model


def resolve_settings(tool_name: str, profile: dict, user: dict,
                     max_parallel_flag: int | None) -> Settings:
    """Merge the profile with the user's settings.toml and the CLI flag.

    `user["models"][tool_name]` overrides profile models per role; a specialist role
    without its own entry uses the `specialist` model. Inputs are not mutated.

    Example:
        resolve_settings("claude-code", {"models": {"lead": "a"}, "max_parallel": 1},
                         {"models": {"claude-code": {"lead": "b"}}}, None)
        # -> Settings(models={"lead": "b", ...}, max_parallel=1, lead_chosen=True)
    """
    validate_settings(user, Path(SETTINGS_FILE))
    user_models = user.get("models", {}).get(tool_name, {})
    models = {**profile.get("models", {}), **user_models}
    specialist = models.get("specialist", "")
    for role in SPECIALIST_ROLES:
        models.setdefault(role, specialist)
    max_parallel = (max_parallel_flag or user.get("max_parallel")
                    or profile.get("max_parallel") or DEFAULT_MAX_PARALLEL)
    return Settings(models, int(max_parallel), bool(user_models.get(MAIN_SESSION_ROLE)))


def split_frontmatter(text: str, source: object = "<role>") -> tuple[dict[str, str], str]:
    """Parse this repository's flat, single-line role metadata."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError(f"{source}: missing or unclosed frontmatter")
    end = lines.index("---", 1)
    meta = {}
    for number, line in enumerate(lines[1:end], 2):
        key, sep, value = line.partition(":")
        if not sep or not re.fullmatch(r"[\w-]+", key) or key in meta or not value.strip():
            raise ValueError(f"{source}: invalid frontmatter at line {number}")
        meta[key] = value.strip()
    body = "\n".join(lines[end + 1:]).strip()
    for key in ("name", "description"):
        if key not in meta:
            raise ValueError(f"{source}: missing frontmatter {key}")
    if not body:
        raise ValueError(f"{source}: empty instructions")
    return meta, body


def absolutize_links(text: str, root: Path) -> str:
    """Point relative guideline/protocol/role links at the deployed copies.

    The model reads these paths from the project's working directory, where a
    relative `guidelines/x.md` would not resolve.
    """
    text = RELATIVE_LINK.sub(lambda m: f"]({root.as_posix()}/{m.group(1)}/", text)
    return text.replace("](README.md)", f"]({root.as_posix()}/README.md)")


def anchor_inlined_links(text: str, base: Path) -> str:
    """Resolve an inlined file's own relative links against its deployed folder.

    Inlined into the instructions file, `languages/README.md` from
    guidelines/coding-standards.md would otherwise point at the config root.
    """
    def anchor(match: re.Match) -> str:
        path, anchor_part = match.group(1), match.group(2) or ""
        return f"]({posixpath.normpath(f'{base.as_posix()}/{path}')}{anchor_part})"
    return INLINED_RELATIVE_LINK.sub(anchor, text)


def queue_note(tool: Tool, hook: bool) -> str:
    if hook and tool.name == "claude-code":
        return "Run normally once. The PreToolUse hook wraps Bash and PowerShell. Never wrap again."
    if hook and tool.name == "opencode":
        return "Run normally once when the queue plugin is active."
    return ('Queue once with `python3 "$HOME/.agent-workflows/bin/heavy.py" run --shell bash -- "<command>"` '
            '(`python` on Windows, `--shell powershell` for PowerShell 7 pwsh, exit 127 if unavailable).')


def client_notes(tool: Tool, hook: bool) -> str:
    if tool.name == "claude-code":
        session = " SessionStart lists leftover worktrees." if hook else ""
        return ("Delegate by role with `subagent_type`, send rework via `SendMessage` to the same id."
                + session + " For usage reports use `~/.agent-workflows/bin/session_cost.py`.")
    if tool.name == "codex":
        return ("When authorized, use `spawn_agent` with `agent_type` and `followup_task` for rework. "
                "Respect sandbox roots. Check hook trust with `/hooks`. Pipe sensitive output through "
                "`~/.agent-workflows/bin/redact.py text` before display.")
    return ""


def render_instructions(tool: Tool, rules: str, target: Path,
                        max_parallel: int = DEFAULT_MAX_PARALLEL, *, hook: bool = True) -> str:
    """Render core/rules.md as the harness's global instructions file.

    Example:
        render_instructions(TOOLS["codex"], RULES_FILE.read_text(), Path("~/.codex"), 1)
    """
    if tool.inline_always_loaded:
        parts = []
        for rel in ALWAYS_LOADED:
            text = (CORE / rel).read_text(encoding="utf-8")
            if text.startswith("---"):
                text = split_frontmatter(text)[1]
            text = anchor_inlined_links(text, target / Path(rel).parent)
            parts.append(f"<!-- {rel} -->\n\n{text.strip()}")
        loaded = "\n\n".join(parts)
    else:
        loaded = "\n".join(f"@{rel}" for rel in ALWAYS_LOADED)
    memory_dir = (tool.home(target) / MEMORY_DIRNAME).as_posix()
    if tool.inline_always_loaded:
        memory_index = (f"**At session start, read `{memory_dir}/{MEMORY_INDEX_FILE}`**"
                        " — the index; open individual entries on demand.")
    else:
        memory_index = f"@{memory_dir}/{MEMORY_INDEX_FILE}"
    rendered = (rules.replace(ALWAYS_LOADED_MARKER, loaded)
                     .replace("{{QUEUE}}", queue_note(tool, hook))
                     .replace("{{CLIENT}}", client_notes(tool, hook))
                     .replace(MEMORY_INDEX_MARKER, memory_index)
                     .replace(MEMORY_DIR_MARKER, memory_dir)
                     .replace(MAX_PARALLEL_MARKER, str(max_parallel)))
    return absolutize_links(rendered, target)


def render_agent(tool: Tool, role_text: str, model: str, protocol_text: str,
                 target: Path, *, hook: bool = True) -> str:
    """Render a role file as a subagent definition for the given harness.

    The protocol is inlined so each agent is self-contained: a subagent starts
    with no context beyond its definition and the brief it is handed.

    Example:
        render_agent(TOOLS["claude-code"], Path("core/roles/executor.md").read_text(),
                     "claude-sonnet-5-5", AGENT_PROTOCOL.read_text(), Path("~/.claude"))
    """
    meta, body = split_frontmatter(role_text)
    instructions = absolutize_links(
        f"{body}\n\n"
        f"Coding, testing, performance and other guidelines live in `{target.as_posix()}/guidelines/` "
        "— read the ones the brief or the task touches (performance.md always).\n\n"
        f"{queue_note(tool, hook)}\n\n{protocol_text.strip()}\n",
        target,
    )
    if tool.agent_format == "codex":
        # Literal multi-line string: no escaping needed as long as ''' never appears.
        if "'''" in instructions:
            raise ValueError(f"role {meta['name']} contains ''' and can't be rendered to TOML")
        model_line = f"model = {json.dumps(model)}\n" if model else ""
        return (f"name = {json.dumps(meta['name'])}\n"
                f"description = {json.dumps(meta['description'])}\n"
                f"{model_line}developer_instructions = '''\n{instructions}'''\n")
    if tool.agent_format == "opencode":
        # opencode names the agent after the file; `mode: subagent` keeps it out of the main picker.
        model_line = f"model: {model}\n" if model else ""
        return (f"---\ndescription: {meta['description']}\nmode: subagent\n{model_line}---\n\n"
                f"{instructions}")
    front = "\n".join(f"{k}: {v}" for k, v in meta.items())
    return f"---\n{front}\nmodel: {model or 'inherit'}\n---\n\n{instructions}"


def hook_command(script_path: Path, action: str = "hook") -> str:
    return f'"{Path(sys.executable).as_posix()}" "{script_path.as_posix()}"' + (f" {action}" if action else "")


def codex_hook_command(script_path: Path, action: str = "hook") -> str:
    """Codex on Windows runs hooks through PowerShell, where a leading quoted path is only a string."""
    command = hook_command(script_path, action)
    if os.name != "nt":
        return command
    if " " in sys.executable:
        return "& " + command
    return command.replace(f'"{Path(sys.executable).as_posix()}"', sys.executable, 1)  # also valid in cmd


def session_hook_command(worktrees_path: Path) -> str:
    return f'"{Path(sys.executable).as_posix()}" "{worktrees_path.as_posix()}" list --quiet'


def render_opencode_plugin(template: str, heavy_path: Path) -> str:
    """Fill the opencode queue plugin with this machine's python and heavy.py paths."""
    return (template.replace("__PYTHON__", json.dumps(Path(sys.executable).as_posix()))
                    .replace("__HEAVY__", json.dumps(heavy_path.as_posix()))
                    .replace("__WATCHDOG__", json.dumps(heavy_path.with_name("watchdog.py").as_posix())))


def model_notes(lead_model: str) -> str | None:
    """Return the opencode notes for this Lead model (`provider/id` -> models/<id>.md), if any.

    Example:
        model_notes("opencode-go/deepseek-v4.1-flash")  # -> text of deepseek-v4.1-flash.md
    """
    if not lead_model:
        return None
    path = OPENCODE_MODEL_NOTES / f"{lead_model.rsplit('/', 1)[-1]}.md"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else None


def merge_opencode_config(config: dict, lead_model: str | None,
                          mcp: dict | None = None) -> dict:
    """Merge missing MCP servers and the chosen Lead model into user configuration."""
    merged = json.loads(json.dumps(config))
    merged.setdefault("$schema", OPENCODE_SCHEMA)
    if mcp:
        merged["mcp"] = {**json.loads(json.dumps(mcp)), **merged.get("mcp", {})}
    if lead_model:
        merged["model"] = lead_model
    return merged


def merge_hook(settings: dict, command: str) -> dict:
    """Return settings with our PreToolUse queue hook added or refreshed (idempotent).

    Other hooks and keys are preserved; the input is not mutated.

    Example:
        merge_hook({}, '"python" "/h/.agent-workflows/bin/heavy.py" hook')
    """
    merged = json.loads(json.dumps(settings))
    _upsert_command_hook(merged, "PreToolUse", HOOK_ID, command, HOOK_MATCHER)
    return merged


def merge_settings(settings: dict, hook_cmd: str, session_cmd: str,
                   lead_model: str | None, *, install_hooks: bool = True) -> dict:
    """Merge attribution, optional hooks and chosen Lead model without mutating input."""
    merged = merge_hook(settings, hook_cmd) if install_hooks else json.loads(json.dumps(settings))
    if install_hooks:
        _upsert_command_hook(merged, "SessionStart", SESSION_HOOK_ID, session_cmd, None)
    # Claude Code >= 2.1.281: disable commit, PR and session-link attribution together.
    merged["attribution"] = False
    if lead_model:
        merged["model"] = lead_model
    return merged


def _upsert_command_hook(settings: dict, event: str, hook_id: str, command: str,
                         matcher: str | None, *, timeout: int | None = None) -> None:
    """Refresh our hook entry for `event` in place, or append it."""
    entries = settings.setdefault("hooks", {}).setdefault(event, [])
    # A user script can have the same basename. Only refresh this installed path.
    managed = command.rsplit(' "', 1)[-1]
    if not managed.endswith(hook_id):
        raise ValueError(f"{event}: unexpected managed hook command")
    found = False
    for entry in entries[:]:
        for hook in entry["hooks"][:]:
            if hook["type"] != "command" or hook["command"].rsplit(' "', 1)[-1] != managed:
                continue
            if not found and entry.get("matcher") == matcher:
                hook["command"] = command
                if timeout is not None:
                    hook["timeout"] = timeout
                found = True
            else:
                entry["hooks"].remove(hook)
                if not entry["hooks"]:
                    entries.remove(entry)
    if found:
        return
    entry = {"hooks": [{"type": "command", "command": command}]}
    if timeout is not None:
        entry["hooks"][0]["timeout"] = timeout
    if matcher:
        entry = {"matcher": matcher, **entry}
    entries.append(entry)


def add_codex_writable_root(text: str, root: str) -> str | None:
    """Return config.toml text with `root` in [sandbox_workspace_write].writable_roots.

    Returns the text unchanged if `root` is already listed, or None if the
    existing writable_roots can't be edited safely as text (left to the user).
    A simple single-line list (`writable_roots = ["a"]`) gets `root` appended.
    Raises tomllib.TOMLDecodeError on invalid TOML.

    Example:
        add_codex_writable_root("", "/h/.agent-workflows/heavy")
        # -> '[sandbox_workspace_write]\nwritable_roots = ["/h/.agent-workflows/heavy"]\n'
    """
    table = tomllib.loads(text).get(CODEX_SANDBOX_TABLE, {})
    roots = table.get("writable_roots")
    if isinstance(roots, list) and root in roots:
        return text
    if roots is not None:
        return _append_to_inline_roots(text, root, roots)
    entry = f"writable_roots = [{json.dumps(root)}]"
    header = CODEX_SANDBOX_HEADER.search(text)
    if header:
        updated = f"{text[:header.end()]}\n{entry}{text[header.end():]}"
    else:
        section = (f"# agent-workflows heavy-command queue: lock files must be writable from the sandbox\n"
                   f"[{CODEX_SANDBOX_TABLE}]\n{entry}\n")
        updated = f"{text.rstrip()}\n\n{section}" if text.strip() else section
    # Text edits can't handle every layout (e.g. the table set via dotted keys).
    try:
        ok = root in tomllib.loads(updated)[CODEX_SANDBOX_TABLE]["writable_roots"]
    except (tomllib.TOMLDecodeError, KeyError, TypeError):
        ok = False
    return updated if ok else None


def _append_to_inline_roots(text: str, root: str, roots: object) -> str | None:
    """Append `root` to a single-line `writable_roots = [...]`; None if not safely editable."""
    matches = list(INLINE_WRITABLE_ROOTS.finditer(text))
    if len(matches) != 1 or not isinstance(roots, list):
        return None
    m = matches[0]
    inner = m.group("inner").rstrip().rstrip(",").rstrip()
    items = f"{inner}, {json.dumps(root)}" if inner.strip() else json.dumps(root)
    updated = f"{text[:m.start('inner')]}{items}{text[m.end('inner'):]}"
    # Verified by re-parsing: comments, odd quoting or other tables can fool the regex.
    try:
        ok = tomllib.loads(updated)[CODEX_SANDBOX_TABLE]["writable_roots"] == [*roots, root]
    except (tomllib.TOMLDecodeError, KeyError, TypeError):
        ok = False
    return updated if ok else None


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{path}: duplicate JSON field {key}")
            result[key] = value
        return result

    def invalid_number(_):
        raise ValueError(f"{path}: non-finite JSON number")

    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                           parse_constant=invalid_number)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path} is not valid JSON ({exc})") from None
    return require_table(value, str(path))


def validate_hooks(settings: dict, path: Path) -> None:
    for event, groups in require_table(settings.get("hooks", {}), f"{path}: hooks").items():
        field = f"{path}: hooks.{event}"
        if not isinstance(groups, list):
            raise ValueError(f"{field} must be a list")
        for index, group in enumerate(groups):
            label = f"{field}[{index}]"
            handlers = require_table(group, label).get("hooks")
            if not isinstance(group.get("matcher", ""), str) or not isinstance(handlers, list):
                raise ValueError(f"{label}: expected string matcher and hooks list")
            for handler in handlers:
                kind = require_table(handler, label).get("type")
                if not isinstance(kind, str) or not kind or (kind == "command" and (
                        not isinstance(handler.get("command"), str) or not handler["command"].strip())):
                    raise ValueError(f"{label}: invalid hook type or command")


def require_boolean(config: dict, key: str, path: Path) -> None:
    if key in config and type(config[key]) is not bool:
        raise ValueError(f"{path}: {key} must be boolean")


def atomic_config(path: Path, content: str | bytes) -> None:
    """Finish writing before replacing a live config. Never retain a second copy."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        temp.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        if path.exists() and not path.is_symlink():
            shutil.copymode(path, temp)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class Deployer:
    def __init__(self, tool: Tool, target: Path, *, profile: str, link: bool,
                 dry_run: bool, hook: bool,
                 max_parallel: int | None = None) -> None:
        self.tool = tool
        self.target = target
        self.profile = profile
        self.max_parallel_flag = max_parallel
        self.link = link
        self.dry = dry_run
        self.hook = hook
        self.shared = tool.home(target) / SHARED_DIRNAME
        self.memory = tool.home(target) / MEMORY_DIRNAME
        self.steps = 0
        self.has_lead_model = False
        self.config_updates: dict[Path, str] = {}
        self.agents: dict[Path, str] = {}
        self.overrides: dict[str, str] = {}

    def log(self, msg: str) -> None:
        print(("[dry-run] " if self.dry else "") + msg)
        self.steps += 1

    def _clear_destination(self, dest: Path) -> None:
        """Replace only managed destinations; configuration recovery uses GitHub."""
        if dest.is_symlink() or dest.exists():
            # Resolve parents, but never follow a destination link into source or user data.
            checked = dest.parent.resolve() / dest.name
            roots = (self.target.resolve(), self.tool.skills_dir(self.target).resolve(),
                     (self.shared / "bin").resolve())
            if not any(root in checked.parents for root in roots):
                raise ValueError(f"Refusing to replace a path outside managed directories: {dest}")
            self.log(f"replace {dest}")
            if not self.dry:
                if dest.is_symlink() or not dest.is_dir():
                    dest.unlink()
                else:
                    shutil.rmtree(dest)

    def _place(self, src: Path, dest: Path) -> None:
        """Symlink or copy src -> dest. Caller has already cleared dest."""
        if not self.dry:
            dest.parent.mkdir(parents=True, exist_ok=True)
        if self.link:
            try:
                if not self.dry:
                    os.symlink(os.fspath(src), os.fspath(dest),
                               target_is_directory=src.is_dir())
                self.log(f"link    {dest}  ->  {src}")
                return
            except OSError as exc:  # Windows without privilege, etc.
                self.log(f"! symlink failed ({exc}); copying instead")
        if src.is_dir():
            if not self.dry:
                shutil.copytree(src, dest)
        elif not self.dry:
            shutil.copy2(src, dest)
        self.log(f"copy    {src}  ->  {dest}")

    def _write(self, dest: Path, content: str) -> None:
        """Replace managed generated content without a local snapshot (never symlinked)."""
        self._clear_destination(dest)
        if not self.dry:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        self.log(f"render  {dest}")

    def deploy_owned(self) -> None:
        for name in OWNED_DIRS:
            dest = self.target / name
            self._clear_destination(dest)
            self._place(CORE / name, dest)
        self._clear_destination(self.target / "README.md")
        self._place(REPO_ROOT / "README.md", self.target / "README.md")

    def prepare_instructions(self, settings: Settings) -> str:
        rules = RULES_FILE.read_text(encoding="utf-8")
        text = render_instructions(self.tool, rules, self.target, settings.max_parallel, hook=self.hook)
        if re.search(r"\{\{[A-Z_]+\}\}", text) or queue_note(self.tool, self.hook) not in text:
            raise ValueError(f"{RULES_FILE}: incomplete rendered instructions")
        notes = model_notes(settings.models.get(MAIN_SESSION_ROLE, "")) if self.tool.name == "opencode" else None
        return f"{text.rstrip()}\n\n{notes}\n" if notes else text

    def prepare_opencode_config(self, lead_model: str | None, mcp: dict | None = None) -> None:
        """Validate settings before deployment and preserve local permission policy."""
        path = self.target / OPENCODE_CONFIG_FILE
        config = read_json(path)
        require_table(config.get("mcp", {}), f"{path}: mcp")
        merged = merge_opencode_config(config, lead_model, mcp)
        if merged != config:
            self.config_updates[path] = json.dumps(merged, indent=2, allow_nan=False) + "\n"

    def prepare_agents(self, models: dict[str, str]) -> None:
        protocol = AGENT_PROTOCOL.read_text(encoding="utf-8")
        roles = CORE / "roles"
        for required in ("lead", "executor", "escalation", *SPECIALIST_ROLES):
            if not (roles / f"{required}.md").is_file():
                raise ValueError(f"{roles / required}.md: required role missing")
        for path in sorted(roles.glob("*.md")):
            role = path.stem
            source = path.read_text(encoding="utf-8")
            meta, _ = split_frontmatter(source, path)
            if meta["name"] != role or not re.fullmatch(r"[a-z][a-z0-9-]*", role):
                raise ValueError(f"{path}: frontmatter name must match role")
            if set(meta) != {"name", "description"} or ": " in meta["description"]:
                raise ValueError(f"{path}: expected plain name and description frontmatter")
            if role == MAIN_SESSION_ROLE:
                continue
            dest = self.target / "agents" / f"{role}{self.tool.agent_ext}"
            try:
                content = render_agent(self.tool, source, models.get(role, ""), protocol,
                                       self.target, hook=self.hook)
                if self.tool.name == "codex":
                    tomllib.loads(content)
                elif self.tool.name == "claude-code":
                    split_frontmatter(content, dest)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from None
            if queue_note(self.tool, self.hook) not in content:
                raise ValueError(f"{AGENT_PROTOCOL}: missing queue instruction for {role}")
            if dest.is_symlink():
                raise ValueError(f"{dest}: redirected agent definition")
            if dest.exists() and self.tool.name != "opencode":
                existing = dest.read_text(encoding="utf-8")
                if "# Agent Protocol" not in existing or "guidelines/" not in existing:
                    raise ValueError(f"{dest}: unmanaged role collision, reconcile before deployment")
                if self.tool.name == "codex":
                    old = read_toml(dest)
                    extra = old.keys() - {"name", "description", "model", "developer_instructions"}
                else:
                    old, _ = split_frontmatter(existing, dest)
                    extra = old.keys() - {"name", "description", "model"}
                previous = old.get("model", "")
                expected = models.get(role, "")
                if self.tool.name == "claude-code" and previous == "inherit":
                    previous = ""
                if (previous != expected and self.profile == self.tool.default_profile
                        and role not in self.overrides and not (
                            role in SPECIALIST_ROLES and "specialist" in self.overrides)):
                    raise ValueError(f"{dest}: custom model, reconcile models.{self.tool.name}.{role} first")
                if extra or old.get("name") != role:
                    raise ValueError(f"{dest}: custom role fields, reconcile before deployment")
            self.agents[dest] = content

    def load_user_settings(self) -> dict:
        path = self.memory / SETTINGS_FILE
        data = read_toml(path) if path.exists() else {}
        validate_settings(data, path)
        return data

    def deploy_skills(self) -> None:
        """Merge skills child-by-child so sibling (user-installed) skills survive."""
        skills_dir = self.tool.skills_dir(self.target)
        sources = [CORE / "skills", ADAPTERS / self.tool.name / "skills"]
        for src_dir in (s for s in sources if s.is_dir()):
            for child in sorted(src_dir.iterdir()):
                dest = skills_dir / child.name
                self._clear_destination(dest)
                self._place(child, dest)

    def deploy_bin(self) -> None:
        # Operational scripts may be invoked during redeployment. Replace each file
        # atomically and keep a real installed path so the watcher and hooks share state.
        adapter_bin = ADAPTERS / self.tool.name / "bin"
        scripts = [*(CORE / "bin" / name for name in BIN_SCRIPTS), *sorted(adapter_bin.glob("*.py"))]
        for src in scripts:
            dest = self.shared / "bin" / src.name
            content = src.read_bytes()
            if not dest.is_symlink() and dest.is_file() and dest.read_bytes() == content:
                continue
            if not self.dry:
                atomic_config(dest, content)
            self.log(f"install {dest}")

    def deploy_plugin(self) -> None:
        content = render_opencode_plugin(OPENCODE_PLUGIN.read_text(encoding="utf-8"),
                                         self.shared / "bin" / "heavy.py")
        path = self.target / "plugins" / OPENCODE_PLUGIN.name
        if not path.is_symlink() and path.is_file() and path.read_bytes() == content.encode("utf-8"):
            return
        if not self.dry:
            atomic_config(path, content)
        self.log(f"install {path}")

    def prepare_hooks(self, lead_model: str | None) -> None:
        claude = self.tool.name == "claude-code"
        path = self.target / ("settings.json" if claude else "hooks.json")
        settings = read_json(path)
        validate_hooks(settings, path)
        merged = json.loads(json.dumps(settings))
        scripts = self.shared / "bin"
        if claude:
            require_boolean(settings, "disableAllHooks", path)
            if self.hook and settings.get("disableAllHooks"):
                raise ValueError(f"{path}: disableAllHooks prevents required hooks, use --no-hook to opt out")
            permissions = require_table(settings.get("permissions", {}), f"{path}: permissions")
            for key in ("allow", "deny", "ask"):
                rules = permissions.get(key, [])
                if not isinstance(rules, list) or not all(isinstance(item, str) for item in rules):
                    raise ValueError(f"{path}: permissions.{key} must be a list of strings")
            for key in ("model", "effortLevel"):
                if not isinstance(settings.get(key, ""), str):
                    raise ValueError(f"{path}: {key} must be a string")
            sandbox = require_table(settings.get("sandbox", {}), f"{path}: sandbox")
            require_boolean(sandbox, "enabled", path)
            merged = merge_settings(settings, hook_command(scripts / "heavy.py"),
                                    session_hook_command(scripts / "worktrees.py"),
                                    lead_model if self.hook else None, install_hooks=self.hook)
        if self.hook:
            launch = hook_command if claude else codex_hook_command
            matcher = "Bash|PowerShell|Read|Edit|Write|MultiEdit|Grep|Glob" if claude else "^(Bash|apply_patch)$"
            _upsert_command_hook(merged, "PreToolUse", 'guard.py" hook',
                                 launch(scripts / "guard.py"), matcher)
            action = "hook" if claude else "codex-hook"
            output_filter = launch(scripts / "redact.py", action)
            _upsert_command_hook(merged, "PostToolUse", f'redact.py" {action}', output_filter,
                                 None if claude else "^(Bash|mcp__.*)$")
            observer = WATCHDOG_ADAPTER[self.tool.name]
            for event, matcher in WATCHDOG_EVENTS[self.tool.name].items():
                _upsert_command_hook(merged, event, f'{observer}"', launch(scripts / observer, ""),
                                     matcher, timeout=1 if event in {"SessionEnd", "Interrupt"} else 2)
            validate_hooks(merged, path)
            for event, groups in merged["hooks"].items():
                for group in groups:
                    for handler in group["hooks"]:
                        if handler.get("command", "").rsplit(' "', 1)[-1].startswith(f"{scripts.as_posix()}/"):
                            if handler.get("async") or handler.get("if") or handler.get("once"):
                                raise ValueError(f"{path}: {event} requires unconditional synchronous hooks")
        if merged != settings:
            self.config_updates[path] = json.dumps(merged, indent=2, allow_nan=False) + "\n"

    def deploy_memory(self) -> None:
        """Seed each missing file from core/memory-seed/; existing files are never touched.

        Always a real copy (never a symlink, even with --link): the folder is user-owned.
        """
        seeded = False
        for src in sorted(p for p in MEMORY_SEED_DIR.iterdir() if p.is_file()):
            dest = self.memory / src.name
            if dest.exists() or dest.is_symlink():
                continue
            seeded = True
            if not self.dry:
                self.memory.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
            self.log(f"seed    {dest}")
        if not seeded:
            self.log(f"ok      {self.memory} (user-owned, untouched)")
        if not (self.memory / ".git").exists():
            self.log(f"hint    make {self.memory} a private git repo to sync memory across "
                     "machines (git init, add a private remote); deploy never runs git")

    def prepare_codex(self) -> None:
        path = self.target / "config.toml"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        config = read_toml(path) if path.exists() else {}
        self.has_lead_model = bool(config.get("model"))
        for key in ("model", "model_reasoning_effort", "profile"):
            if key in config and not isinstance(config[key], str):
                raise ValueError(f"{path}: {key} must be a string")
        for key in ("profiles", "agents", "features", "mcp_servers"):
            require_table(config.get(key, {}), f"{path}: {key}")
        for name, profile in config.get("profiles", {}).items():
            require_table(profile, f"{path}: profiles.{name}")
            for key in ("model", "model_reasoning_effort"):
                if not isinstance(profile.get(key, ""), str):
                    raise ValueError(f"{path}: profiles.{name}.{key} must be a string")
        for name, agent in config.get("agents", {}).items():
            if name in {"max_threads", "max_depth", "job_max_runtime_seconds"}:
                if type(agent) is not int or agent < 1:
                    raise ValueError(f"{path}: agents.{name} must be a positive integer")
            elif isinstance(agent, dict):
                if not isinstance(agent.get("config_file", ""), str):
                    raise ValueError(f"{path}: agents.{name}.config_file must be a path")
        features = config.get("features", {})
        require_boolean(features, "hooks", path)
        table = require_table(config.get(CODEX_SANDBOX_TABLE, {}), f"{path}: {CODEX_SANDBOX_TABLE}")
        require_boolean(table, "network_access", path)
        roots = table.get("writable_roots", [])
        if not isinstance(roots, list) or not all(isinstance(r, str) and r.strip() for r in roots):
            raise ValueError(f"{path}: writable_roots must be a list of paths")
        if not self.hook:
            return
        if not features.get("hooks", True):
            raise ValueError(f"{path}: features.hooks disabled, use --no-hook to opt out")
        # [hooks.state] holds the owner's /hooks trust decisions, not hook definitions. Keep it.
        if require_table(config.get("hooks", {}), f"{path}: hooks").keys() - {"state"}:
            raise ValueError(f"{path}: inline hooks conflict with hooks.json, reconcile before deployment")
        updated = text
        for root in (self.shared / "heavy", self.memory):
            step = add_codex_writable_root(updated, root.as_posix())
            if step is None:
                raise ValueError(f"{path}: add {root.as_posix()!r} to "
                                 f"[{CODEX_SANDBOX_TABLE}] writable_roots yourself")
            updated = step
        if updated == text:
            self.log(f"ok      {path} (queue lock dir and memory dir already writable)")
        else:
            self.config_updates[path] = updated

    def preflight(self, settings: Settings) -> str:
        target = self.target
        directories = [target, target / "agents", self.tool.skills_dir(target), self.memory,
                       self.shared / "bin", self.shared / "heavy"]
        if self.tool.name == "opencode" and self.hook:
            directories.append(target / "plugins")
        for directory in directories:
            if directory.resolve() != directory or directory.is_symlink():
                raise ValueError(f"{directory}: redirected managed directory")
            for parent in (directory, *directory.parents):
                if parent.exists():
                    if not parent.is_dir() or not os.access(parent, os.W_OK):
                        raise ValueError(f"{parent}: required writable directory unavailable")
                    break
        for path in (target / "settings.json", target / "hooks.json", target / "config.toml",
                     target / OPENCODE_CONFIG_FILE,
                     self.memory / SETTINGS_FILE, self.memory / MEMORY_INDEX_FILE,
                     self.memory / "README.md", target / self.tool.instructions_file):
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f"{path}: expected a regular file")
        required = [RULES_FILE, AGENT_PROTOCOL, REPO_ROOT / "README.md",
                    *(CORE / name for name in ALWAYS_LOADED),
                    *(CORE / "bin" / name for name in BIN_SCRIPTS),
                    *(MEMORY_SEED_DIR / name for name in (SETTINGS_FILE, MEMORY_INDEX_FILE, "README.md"))]
        if self.tool.name == "claude-code":
            required.append(ADAPTERS / self.tool.name / "skills" / "setup" / "SKILL.md")
            required.append(ADAPTERS / self.tool.name / "bin" / "session_cost.py")
        if self.tool.name in WATCHDOG_ADAPTER:
            required.append(ADAPTERS / self.tool.name / "bin" / WATCHDOG_ADAPTER[self.tool.name])
        if self.tool.name == "opencode" and self.hook:
            required.append(OPENCODE_PLUGIN)
        required.append(CORE / "skills" / "engineering-git-commits" / "scripts" / "validate_message.py")
        for path in required:
            if not path.is_file() or not path.stat().st_size:
                raise ValueError(f"{path}: missing or empty required source")
            if path.suffix == ".py":
                compile(path.read_bytes(), str(path), "exec")
        for directory in [CORE / name for name in (*OWNED_DIRS, "skills")]:
            if not directory.is_dir():
                raise ValueError(f"{directory}: missing required source directory")
        for document in (RULES_FILE, *(CORE / name for name in ALWAYS_LOADED)):
            for link in INLINED_RELATIVE_LINK.finditer(document.read_text(encoding="utf-8")):
                resolved = (document.parent / link[1]).resolve()
                if not resolved.is_file() and resolved != CORE / "README.md":
                    raise ValueError(f"{document}: missing source {link[1]}")
        for path in (CORE / "skills").iterdir():
            if not (path / "SKILL.md").is_file():
                raise ValueError(f"{path}: missing required SKILL.md")
        self.prepare_agents(settings.models)
        instructions = self.prepare_instructions(settings)
        if self.tool.name == "codex":
            self.prepare_codex()
        if self.tool.name in ("claude-code", "codex"):
            self.prepare_hooks(settings.models.get("lead") if settings.lead_chosen else None)
        return instructions

    def run(self) -> None:
        user = self.load_user_settings()
        self.overrides = user.get("models", {}).get(self.tool.name, {})
        profile = _load_profile_file(self.profile)
        settings = resolve_settings(self.tool.name, profile, user, self.max_parallel_flag)
        instructions = self.preflight(settings)
        models = settings.models
        if self.tool.name == "opencode":
            self.prepare_opencode_config(models.get(MAIN_SESSION_ROLE) if settings.lead_chosen else None,
                                         profile.get("mcp"))
        self.log(f"tool:    {self.tool.name}")
        self.log(f"target:  {self.target}")
        self.log(f"profile: {self.profile}")
        self.log(f"mode:    {'symlink' if self.link else 'copy'}")
        self.log(f"max_parallel: {settings.max_parallel}")
        if not self.overrides:
            hint = " (run /setup to choose)" if self.tool.name == "claude-code" else ""
            self.log(f"hint    no models for {self.tool.name} in {self.memory / SETTINGS_FILE}; "
                     f"using profile defaults{hint}")
        self.deploy_owned()
        self._write(self.target / self.tool.instructions_file, instructions)
        for path, content in self.agents.items():
            self._write(path, content)
        self.deploy_skills()
        self.deploy_bin()
        self.deploy_memory()
        if not self.hook:
            self.log("skip    --no-hook requested, existing hooks preserved")
        elif self.tool.hook == "plugin":
            self.deploy_plugin()
        elif self.tool.hook == "sandbox" and not self.dry:
            (self.shared / "heavy").mkdir(parents=True, exist_ok=True)
        for path, content in self.config_updates.items():
            if not self.dry:
                atomic_config(path, content)
            self.log(f"config  {path}")
        print()
        print(f"Done ({self.steps} step(s)).")
        if self.tool.name == "codex":
            if self.hook:
                print("Review new or changed hooks with /hooks. Untrusted hooks do not run.")
            if self.has_lead_model:
                return
        if settings.lead_chosen and ((self.tool.hook == "settings" and self.hook)
                                     or self.tool.name == "opencode"):
            return  # the Lead model was written into settings.json / opencode.json
        lead = models.get(MAIN_SESSION_ROLE) or "(your choice)"
        where = {"claude-code": "/config or settings.json \"model\"",
                 "codex": "\"model\" in ~/.codex/config.toml",
                 "opencode": "\"model\" in ~/.config/opencode/opencode.json"}[self.tool.name]
        print(f"Reminder: set the Lead (main session) model to {lead} via {where}.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy agent-workflows into a harness config dir.")
    parser.add_argument("--tool", choices=sorted(TOOLS), default="claude-code",
                        help="target harness (default: claude-code)")
    parser.add_argument("--profile", help="role->model profile in profiles/<name>.toml "
                                          "(default: claude / openai / opencode per tool)")
    parser.add_argument("--target", type=Path,
                        help="destination dir (default: ~/.claude, ~/.codex or ~/.config/opencode)")
    parser.add_argument("--max-parallel", type=int, metavar="N",
                        help="default number of parallel code-changing agents "
                             "(overrides settings.toml and the profile)")
    parser.add_argument("--link", action="store_true", help="symlink copied dirs (live edits)")
    parser.add_argument("--dry-run", action="store_true", help="show actions without changing anything")
    parser.add_argument("--no-hook", action="store_true",
                        help="don't install the heavy-queue hook (claude-code) / plugin (opencode)"
                             " / sandbox writable root (codex)")
    args = parser.parse_args()

    tool = TOOLS[args.tool]
    profile = args.profile or tool.default_profile
    requested = (args.target or tool.default_target).expanduser().absolute()
    try:
        target = requested.resolve()
    except (OSError, RuntimeError) as exc:
        print(f"Invalid target {requested}: {exc}")
        return 2
    if (requested.is_symlink() or (hasattr(requested, "is_junction") and requested.is_junction())
            or target == Path.home() or target in REPO_ROOT.parents
            or target.name.lower() in {SHARED_DIRNAME, MEMORY_DIRNAME, ".agents", ".git"}):
        print(f"Refusing unsafe target {requested}.")
        return 2
    if target == REPO_ROOT or REPO_ROOT in target.parents:
        print("Refusing to deploy into the repo itself.")
        return 1
    if not re.fullmatch(r"[\w.-]+", profile) or not (PROFILES_DIR / f"{profile}.toml").is_file():
        print(f"Unknown profile '{profile}' (no profiles/{profile}.toml).")
        return 1
    if args.max_parallel is not None and args.max_parallel < 1:
        print("--max-parallel must be at least 1.")
        return 1

    try:
        Deployer(tool, target, profile=profile, link=args.link, dry_run=args.dry_run,
                 hook=not args.no_hook, max_parallel=args.max_parallel).run()
    except (OSError, ValueError, SyntaxError) as exc:
        detail = f"{exc.filename}:{exc.lineno}: {exc.msg}" if isinstance(exc, SyntaxError) else str(exc)
        print(f"Incomplete, required deployment steps skipped: {detail}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
