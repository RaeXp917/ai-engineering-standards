#!/usr/bin/env python3
"""Report encoding damage in the text files a change touched. Read-only; Python stdlib only.

Run from inside a git repo:
    python text_integrity.py                 # changed (staged + unstaged) and untracked files vs HEAD
    python text_integrity.py --base main     # changed vs another revision, plus untracked files
    python text_integrity.py path [path ...] # only these files (still compared with the base when tracked)

Every text file is checked, whatever its type (source, resources, config, docs). Binary files
(a NUL byte near the start) are skipped. Findings, each only when the change introduced it, so
pre-existing content is never blamed:

- invalid UTF-8 (skipped for a file whose base version was not valid UTF-8 either);
- new U+FFFD replacement characters (text lost in a lossy decode);
- new mojibake: UTF-8 bytes read as cp1252/Latin-1 (a Greek letter or a dash shown as two or three
  Latin characters). A run counts
  only when re-encoding it gives back valid UTF-8 for a non-ASCII character, so ordinary
  accented text (`naïve`, `café`, `São`) is not reported;
- a byte-order mark added or removed;
- line endings newly mixed (CRLF and LF in one file).

Exit 0 when clean, 1 with findings, 2 on usage errors. Files are never modified: fix findings
from Git history or the intended text, never by re-encoding a whole file.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

BINARY_SNIFF_BYTES = 8000
GIT_TIMEOUT_SECONDS = 60
MAX_LINES_SHOWN = 5
BOM = b"\xef\xbb\xbf"
REPLACEMENT = "\ufffd"
# A lead byte of a 2-4 byte UTF-8 sequence (C2-F4) followed by continuation bytes (80-BF) as
# cp1252 or Latin-1 shows them; cp1252 maps 80-9F to these punctuation/letter code points.
CP1252_HIGH = "\u20ac\u201a\u0192\u201e\u2026\u2020\u2021\u02c6\u2030\u0160\u2039\u0152\u017d" \
              "\u2018\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a\u0153\u017e\u0178"
MOJIBAKE_RUN = re.compile(f"[\u00c2-\u00f4][\u0080-\u00bf{CP1252_HIGH}]{{1,3}}")


@dataclass(frozen=True)
class Finding:
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, timeout=GIT_TIMEOUT_SECONDS)


def _repo_root(cwd: Path) -> Path | None:
    result = _git(cwd, "rev-parse", "--show-toplevel")
    return Path(result.stdout.decode("utf-8").strip()) if result.returncode == 0 else None


def _null_list(output: bytes) -> list[str]:
    return [p for p in output.decode("utf-8").split("\0") if p]


def changed_paths(repo: Path, base: str) -> list[str]:
    """Paths changed against `base` (not deleted), plus untracked files, repo-relative."""
    diff = _git(repo, "diff", "--name-only", "--diff-filter=d", "-z", base)
    if diff.returncode != 0:
        raise ValueError(diff.stderr.decode("utf-8", "backslashreplace").strip())
    untracked = _git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    return sorted(set(_null_list(diff.stdout)) | set(_null_list(untracked.stdout)))


def _base_bytes(repo: Path, base: str, path: str) -> bytes | None:
    result = _git(repo, "show", f"{base}:{path}")
    return result.stdout if result.returncode == 0 else None


def _decode_byte(char: str) -> bytes | None:
    for codec in ("cp1252", "latin-1"):
        try:
            return char.encode(codec)
        except UnicodeEncodeError:
            continue
    return None


def _is_mojibake(run: str) -> bool:
    """True when `run` is one UTF-8 character shown byte by byte as cp1252/Latin-1."""
    for end in range(len(run), 1, -1):
        raw = [_decode_byte(c) for c in run[:end]]
        if None in raw:
            continue
        try:
            decoded = b"".join(raw).decode("utf-8")
        except UnicodeDecodeError:
            continue
        if len(decoded) == 1 and ord(decoded) > 0x7F:
            return True
    return False


def mojibake_lines(text: str) -> list[int]:
    """1-based line numbers holding mojibake, once per line."""
    lines = []
    for number, line in enumerate(text.splitlines(), 1):
        if any(_is_mojibake(m.group()) for m in MOJIBAKE_RUN.finditer(line)):
            lines.append(number)
    return lines


def _count_mojibake(text: str) -> int:
    return sum(_is_mojibake(m.group()) for m in MOJIBAKE_RUN.finditer(text))


def _replacement_lines(text: str) -> list[int]:
    return [n for n, line in enumerate(text.splitlines(), 1) if REPLACEMENT in line]


def _is_mixed(data: bytes) -> bool:
    crlf = data.count(b"\r\n")
    return crlf > 0 and data.count(b"\n") > crlf


def _lines(numbers: list[int]) -> str:
    shown = ", ".join(map(str, numbers[:MAX_LINES_SHOWN]))
    return f"line {shown}" + (" …" if len(numbers) > MAX_LINES_SHOWN else "")


def check_file(path: str, data: bytes, base: bytes | None) -> list[Finding]:
    """Findings that `data` introduces compared with `base` (None: a new file)."""
    if b"\0" in data[:BINARY_SNIFF_BYTES]:
        return []
    findings = []
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        base_valid = base is None or _valid_utf8(base)
        if base_valid:
            line = data[:exc.start].count(b"\n") + 1
            findings.append(Finding(path, f"invalid UTF-8 at line {line} (byte 0x{data[exc.start]:02x})"))
        return findings
    base_text = base.decode("utf-8", "backslashreplace") if base is not None else ""
    if text.count(REPLACEMENT) > base_text.count(REPLACEMENT):
        findings.append(Finding(path, f"new U+FFFD replacement characters, {_lines(_replacement_lines(text))}"))
    if _count_mojibake(text) > _count_mojibake(base_text):
        findings.append(Finding(path, f"new mojibake (UTF-8 read as cp1252/Latin-1), {_lines(mojibake_lines(text))}"))
    if base is not None and data.startswith(BOM) != base.startswith(BOM):
        findings.append(Finding(path, "byte-order mark " + ("added" if data.startswith(BOM) else "removed")))
    if _is_mixed(data) and not (base is not None and _is_mixed(base)):
        findings.append(Finding(path, "mixed CRLF and LF line endings"))
    return findings


def _valid_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def run(repo: Path, base: str, paths: list[str] | None) -> list[Finding]:
    findings = []
    for rel in paths if paths is not None else changed_paths(repo, base):
        file = repo / rel
        if not file.is_file():
            continue
        findings += check_file(rel, file.read_bytes(), _base_bytes(repo, base, rel))
    return findings


def main(argv: list[str]) -> int:
    base, paths = "HEAD", []
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--base" and args:
            base = args.pop(0)
        elif arg in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            paths.append(arg)
    repo = _repo_root(Path.cwd())
    if repo is None:
        print("text_integrity: run inside a git repository", file=sys.stderr)
        return 2
    rel_paths = None
    if paths:
        rel_paths = [Path(p).resolve().relative_to(repo.resolve()).as_posix() for p in paths]
    try:
        findings = run(repo, base, rel_paths)
    except ValueError as exc:
        print(f"text_integrity: {exc}", file=sys.stderr)
        return 2
    out = "\n".join(map(str, findings)) or "text_integrity: no encoding problems in the changed text files"
    sys.stdout.buffer.write((out + "\n").encode("utf-8"))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
