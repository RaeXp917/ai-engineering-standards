#!/usr/bin/env python3
"""Create and verify an allowlisted configuration RAR without credentials or history."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tomllib
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UPSTREAM = "https://github.com/GeorgeGento/agentic-coding-kit"
UPSTREAM_BASELINE = "e3bd7d86454b678ca36328232b40627097c8db48"
SOURCE_ROOTS = frozenset({"core", "adapters", "profiles", "tests", "tools", "docs"})
SOURCE_FILES = frozenset({"README.md", "CLAUDE.md", "AGENTS.md", "deploy.py", ".gitignore", ".gitattributes"})
EXCLUDED_PARTS = frozenset({".git", ".output", ".team", "__pycache__", "node_modules", ".deploy-backups"})
POLICY_DIRS = ("guidelines", "roles", "protocols")
SKILL_NAME = "engineering-git-commits"
RESTORATION = """# Restore engineering standards

This archive contains a sanitized configuration snapshot and the reproducible kit
source. Credentials, authentication files, session histories, caches, private
project code and personal memory contents are excluded. MANIFEST.json records
provenance and a SHA-256 inventory; compare every listed file after extraction.

1. Extract into a new directory. Do not overwrite existing configurations blindly.
2. Install Python 3.11+ and the coding CLIs separately. Claude Code must be at
   least v2.1.281 for Boolean attribution settings. Sign in using each CLI's own
   authentication workflow; no credentials are included here.
3. Inspect source/README.md and source/core/. Source files are authoritative.
   Installed snapshots contain absolute paths from the original machine: do not
   copy those instructions verbatim onto another machine.
4. Preserve current user configuration. Optionally restore the non-secret model
   defaults from installed/shared/settings.sanitized.toml to ~/.agent-memory/
   settings.toml after reviewing differences. Never overwrite unrelated values.
5. From source/, preview `python deploy.py --tool codex --dry-run` and
   `python deploy.py --tool claude-code --dry-run`. Then run both without
   --dry-run. Deployment backs up replaced kit-owned files and merges attribution
   and queue hooks into Claude settings without copying account/authentication.
6. Review installed/claude/settings.sanitized.json (attribution false) and the
   allowlisted Codex snapshot. They are references, not complete settings files.
   Existing Codex model/effort and other settings must be preserved.
7. Run `python -B -m unittest discover tests` through the machine-wide heavy queue
   if installed. In fresh CLI sessions verify the global instruction router,
   engineering-git-commits discovery, Git grammar and attribution behavior.
8. Third-party skills outside this kit are not bundled. Reinstall those separately
   from their trusted sources if needed. Do not reinstall any prior custom agent
   system; the included source retains Lead/Executor/Specialist architecture.

Project policies and organization disclosure requirements still take precedence.
Written policy is guidance; the optional message validator is not a mandatory hook.
"""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_inventory(repo: Path) -> list[Path]:
    """Select only reviewable kit source, including this task's new source files."""
    listing = subprocess.check_output(
        ["git", "-C", str(repo), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
    ).decode("utf-8")
    selected = []
    for item in sorted(set(listing.split("\0")) - {""}):
        relative = Path(item)
        if relative.is_absolute() or ".." in relative.parts or EXCLUDED_PARTS.intersection(relative.parts):
            continue
        if relative.parts[0] not in SOURCE_ROOTS and relative.as_posix() not in SOURCE_FILES:
            continue
        if relative.suffix in (".pyc", ".pyo") or relative.name.startswith(".env"):
            continue
        path = repo / relative
        if path.is_symlink() or not path.resolve().is_relative_to(repo.resolve()):
            raise ValueError(f"Source entry escapes the kit checkout: {relative}")
        if path.is_file():
            selected.append(relative)
    return selected


def sanitized_settings(settings: dict) -> dict:
    """Export only the explicitly required attribution setting, never whole settings."""
    if settings.get("attribution") is not False:
        raise ValueError("Installed Claude attribution is not disabled; refusing a success backup.")
    return {"attribution": False}


def copy_file(source: Path, destination: Path) -> None:
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"Required regular file missing or linked: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def copy_tree(source: Path, destination: Path) -> None:
    if not source.is_dir() or source.is_symlink():
        raise ValueError(f"Required regular directory missing or linked: {source}")
    for path in sorted(source.rglob("*")):
        if EXCLUDED_PARTS.intersection(path.relative_to(source).parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Refusing linked configuration entry: {path}")
        if path.is_file() and path.suffix not in (".pyc", ".pyo"):
            copy_file(path, destination / path.relative_to(source))


def build_snapshot(stage: Path, home: Path, repo: Path = REPO) -> dict:
    files = source_inventory(repo)
    for relative in files:
        copy_file(repo / relative, stage / "source" / relative)
    roles = [p.stem for p in (repo / "core/roles").glob("*.md") if p.stem != "lead"]
    for client, folder, instructions, extension in (
        ("codex", ".codex", "AGENTS.md", ".toml"),
        ("claude", ".claude", "CLAUDE.md", ".md"),
    ):
        target = home / folder
        destination = stage / "installed" / client
        copy_file(target / instructions, destination / instructions)
        for name in POLICY_DIRS:
            copy_tree(target / name, destination / name)
        for role in roles:
            copy_file(target / "agents" / f"{role}{extension}", destination / "agents" / f"{role}{extension}")
        skills = home / ".agents/skills" if client == "codex" else target / "skills"
        copy_tree(skills / SKILL_NAME, destination / "skills" / SKILL_NAME)
    settings = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8-sig"))
    (stage / "installed/claude/settings.sanitized.json").write_text(
        json.dumps(sanitized_settings(settings), indent=2) + "\n", encoding="utf-8")
    codex = tomllib.loads((home / ".codex/config.toml").read_text(encoding="utf-8"))
    safe_config = {key: codex[key] for key in ("model", "model_reasoning_effort") if key in codex}
    (stage / "installed/codex/config.sanitized.toml").write_text(
        "".join(f"{key} = {json.dumps(value)}\n" for key, value in safe_config.items()), encoding="utf-8")
    memory = tomllib.loads((home / ".agent-memory/settings.toml").read_text(encoding="utf-8"))
    safe_memory = []
    for key in ("max_parallel", "min_free_disk_gb", "heavy_log_keep"):
        if key in memory and isinstance(memory[key], (int, float)):
            safe_memory.append(f"{key} = {memory[key]}\n")
    for client, models in memory.get("models", {}).items():
        if client in ("codex", "claude-code", "opencode") and isinstance(models, dict):
            safe_memory.append(f"\n[models.{client}]\n")
            safe_memory.extend(f"{key} = {json.dumps(value)}\n" for key, value in models.items()
                               if key in {*roles, "lead", "specialist"} and isinstance(value, str))
    shared = stage / "installed/shared"
    shared.mkdir(parents=True)
    (shared / "settings.sanitized.toml").write_text("".join(safe_memory), encoding="utf-8")
    (stage / "RESTORE.md").write_text(RESTORATION, encoding="utf-8")
    revision = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain=v1"], text=True)
    manifest = {
        "schemaVersion": 1, "sourceRepository": UPSTREAM, "upstreamBaseline": UPSTREAM_BASELINE,
        "sourceCommit": revision, "sourceHasUncommittedChanges": bool(status.strip()),
        "createdAt": datetime.now().astimezone().isoformat(),
        "scope": "Allowlisted kit source and relevant sanitized installed configuration only",
        "claudeAttribution": False,
        "files": [{"path": p.relative_to(stage).as_posix(), "size": p.stat().st_size, "sha256": digest(p)}
                  for p in sorted(stage.rglob("*")) if p.is_file()],
    }
    (stage / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def run_rar(rar: Path, arguments: list[str], cwd: Path) -> str:
    result = subprocess.run([str(rar), *arguments], cwd=cwd, capture_output=True,
                            text=True, errors="replace", timeout=180)
    if result.returncode:
        raise RuntimeError(f"RAR operation {arguments[0]} failed ({result.returncode}): {result.stdout}{result.stderr}")
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=Path("F:/Personal"))
    parser.add_argument("--rar", type=Path, default=Path("C:/Program Files/WinRAR/Rar.exe"))
    parser.add_argument("--home", type=Path, default=Path.home())
    args = parser.parse_args()
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    archive = args.destination.resolve() / f"AI-Engineering-Standards-{stamp}.rar"
    if archive.exists():
        parser.error("Destination archive already exists; previous backups are never overwritten.")
    stage = REPO / ".output/backup" / stamp / "payload"
    extracted = stage.parent / "extracted"
    stage.mkdir(parents=True, exist_ok=False)
    extracted.mkdir()
    manifest = build_snapshot(stage, args.home)
    args.destination.mkdir(parents=True, exist_ok=True)
    run_rar(args.rar, ["a", "-r", "-idq", "-ep1", str(archive), "."], stage)
    run_rar(args.rar, ["t", "-idq", str(archive)], stage)
    run_rar(args.rar, ["x", "-idq", str(archive), str(extracted) + "/"], stage)
    expected = {p.relative_to(stage).as_posix(): digest(p) for p in stage.rglob("*") if p.is_file()}
    actual = {p.relative_to(extracted).as_posix(): digest(p) for p in extracted.rglob("*") if p.is_file()}
    if expected != actual:
        raise RuntimeError("Extracted archive inventory or SHA-256 content differs from staged payload.")
    report = {
        "archive": str(archive), "sizeBytes": archive.stat().st_size, "sha256": digest(archive),
        "fileCount": len(expected), "payloadFileCount": len(manifest["files"]),
        "inventory": sorted(expected), "integrity": "passed", "extractedHashes": "all matched",
        "longestRelativePath": max(map(len, expected)),
        "longestExtractedPath": max(len(str(extracted / p)) for p in expected),
        "manifest": str(extracted / "MANIFEST.json"),
    }
    report_path = stage.parent / "archive-report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "inventory"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
