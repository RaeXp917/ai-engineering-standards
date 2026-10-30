#!/usr/bin/env python3
"""Read-only commit grammar checks; semantic review remains the agent's job."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

CATEGORY_ROW = re.compile(r"^\| `([a-z]+)` \|", re.MULTILINE)
SUBJECT = re.compile(r"([a-z]+(?:,[a-z]+)*) - (\S.*)")
TASK_REFERENCE = re.compile(r"#[^\s#\[\]]+\[[^\[\]\r\n]+\]")
AI_ATTRIBUTION = re.compile(
    r"(?:co-authored-by:.*(?:claude|anthropic|openai|codex|\bgpt\b|\bAI\b)"
    r"|generated[ -](?:with|by).*?(?:claude|codex|openai|\bAI\b)"
    r"|claude-session:|https?://claude\.ai/\S+)", re.IGNORECASE,
)
VAGUE_SUBJECTS = frozenset({
    "fix bug", "update files", "add changes", "refactor code", "final fix",
    "hopefully fixed", "update code", "make changes",
})
PLACEHOLDER_MODULES = frozenset({"affected module 1", "affected module 2", "module", "files"})


def validate_message(message: str, policy: str, *, nontrivial: bool = False,
                     task_id: str | None = None, task_status: str | None = None) -> list[str]:
    """Return grammar errors without modifying a repository or the input."""
    errors = []
    categories = set(CATEGORY_ROW.findall(policy))
    if not categories:
        return ["No category table found in the supplied authoritative policy."]
    lines = message.splitlines()
    if not lines:
        return ["Commit message is empty."]
    subject = SUBJECT.fullmatch(lines[0])
    if not subject:
        errors.append("Subject must use category[,category] - Descriptive English subject.")
    else:
        selected = subject[1].split(",")
        if set(selected) - categories or len(selected) != len(set(selected)):
            errors.append("Categories must be allowed by the policy and must not repeat.")
        if subject[2].rstrip(".! ").casefold() in VAGUE_SUBJECTS:
            errors.append("Subject is vague; describe the actual behavior or requirement.")

    cursor = 1
    modules = []
    while cursor < len(lines) and lines[cursor].startswith("-"):
        module = lines[cursor][1:]
        if not module or module != module.strip() or module.casefold() in PLACEHOLDER_MODULES:
            errors.append("Module lines need a functional area immediately after the hyphen.")
        modules.append(module.casefold())
        cursor += 1
    if not modules:
        errors.append("At least one affected-module line must immediately follow the subject.")
    if len(modules) != len(set(modules)):
        errors.append("Affected modules must not repeat.")
    if cursor < len(lines) and lines[cursor].strip():
        errors.append("Separate affected modules and the body with a blank line.")

    body = lines[cursor:]
    reference_positions = [i for i, line in enumerate(lines) if TASK_REFERENCE.fullmatch(line)]
    if reference_positions:
        expected = f"#{task_id}[{task_status}]" if task_id and task_status else None
        last_content = max(i for i, line in enumerate(lines) if line.strip())
        if len(reference_positions) != 1 or reference_positions[0] != last_content:
            errors.append("An optional task reference must appear once, on the final content line.")
        elif lines[reference_positions[0]] != expected:
            errors.append("Task references require the exact established task ID and status.")
        if reference_positions[0] > 0 and lines[reference_positions[0] - 1].strip():
            errors.append("Separate the task reference with a blank line.")
    if any(line.startswith("#") and "[" in line and not TASK_REFERENCE.fullmatch(line)
           for line in body):
        errors.append("Malformed task reference.")
    prose = [line for line in body if line.strip() and not TASK_REFERENCE.fullmatch(line)]
    if nontrivial and not prose:
        errors.append("A nontrivial commit requires a detailed explanatory body.")
    if bool(task_id) != bool(task_status):
        errors.append("Supply both established task ID and status, or neither.")
    if AI_ATTRIBUTION.search(message):
        errors.append("Unrequested AI attribution or session link found.")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("message", type=Path)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--nontrivial", action="store_true")
    parser.add_argument("--task-id")
    parser.add_argument("--task-status")
    args = parser.parse_args()
    try:
        errors = validate_message(
            args.message.read_text(encoding="utf-8-sig"),
            args.policy.read_text(encoding="utf-8-sig"), nontrivial=args.nontrivial,
            task_id=args.task_id, task_status=args.task_status,
        )
    except (OSError, UnicodeError) as exc:
        parser.error(f"Cannot read validation input: {exc}")
    for error in errors:
        print(f"ERROR: {error}")
    if not errors:
        print("PASS: commit grammar; review semantics and evidence against the diff.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
