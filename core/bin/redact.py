"""Mask output before display or storage. Inspect added lines without modifying Git."""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys

MASK = "[redacted]"
# Match complete field names, including qualified Gradle properties and Kotlin declarations.
FIELD = re.compile(
    r"""(?<![\w.-])(?P<key>[\w.-]{1,128})["']?(?:\s*:\s*String\??)?"""
    r"""(?:\s*[:=]\s*|(?<=\w)\s+(?=["']))""")
OPTION = re.compile(r"(?<!\w)--?(?:password|passwd|token|api[-_]?key|client[-_]?secret)\s+", re.I)
SENSITIVE = re.compile(
    r"(?:password|passwd|passphrase|pwd|secret|token|apikey|accesskey(?:id)?|privatekey|"
    r"signingkey|signingcredential|keyalias|storepass|keypass|keystore|session(?:id|key|identifier)?|"
    r"authorization|cookie|credentials?|authkey|signature|jwt|jsessionid|sid|keystorefile|storefile)$")
PERSONAL = re.compile(r"(?:email|phone(?:number)?|mobile|ssn|iban|nationalid|cardnumber|fullname|streetaddress)$")
HEADERS = ("authorization", "cookie")
PEM_START = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
PEM_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY-----")
SHAPES = (
    ("database-credentials", re.compile(r"(?i)(?<=://)[^/:\s@]+:[^/\s@]*@")),
    ("authorization", re.compile(r"""(?i)\b(?:bearer|basic)\s+[^\s"',;<>]+""")),
    ("provider-token", re.compile(
        r"\b(?:gh[pousr]_[\w-]{16,}|github_pat_[\w-]{16,}|AKIA[A-Z0-9]{16}|"
        r"AIza[\w-]{30,}|sk-(?:proj-)?[\w-]{16,}|xox[baprs]-[\w-]{10,}|"
        r"eyJ[\w-]{6,}\.[\w-]{6,}\.[\w-]{6,})")),
    ("personal", re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,190}\.[a-zA-Z]{2,24}\b")),
    ("personal", re.compile(r"(?<!\w)(?:\+\d(?:[ ().-]?\d){8,14}|\d{3}-\d{2}-\d{4}|"
                            r"(?:\d[ -]?){15,18}\d|[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30})\b")),
)
PLACEHOLDER = re.compile(
    r"(?i)^(?:\$\{?[\w.]+\}?|<[^>]+>|\[redacted\]|null|none|true|false|"
    r"System\.getenv.*|providers\..*|.*\.getProperty\(.*|[*]+)$")
QUOTED = re.compile(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''', re.VERBOSE)
UNQUOTED = re.compile(r"""[^\s&,;'"}\]]+""")
MAX_LINE = 1024 * 1024


def field_kind(key: str) -> str | None:
    name = re.sub(r"[._-]", "", key.lower())
    if SENSITIVE.search(name):
        return "credential"
    if PERSONAL.search(name):
        return "personal"
    return None


class Masker:
    """One instance per stream so multiline secrets cannot leak through the next line."""

    def __init__(self):
        self.pem = False
        self.triple = False
        self.pending = None
        self.depth = 0

    def line(self, text: str, *, staged: bool = False) -> tuple[str, set[str]]:
        kinds = set()
        if self.triple:
            self.triple = '"""' not in text
            return MASK, {"credential"}
        if self.pem or PEM_START.search(text):
            self.pem = not PEM_END.search(text)
            return MASK, {"private-key"}
        if self.depth:
            self.depth += self._nesting(text)
            self.depth = max(0, self.depth)
            return MASK, {"credential"}
        if self.pending:
            if not text.strip():
                return text, kinds
            kind, self.pending = self.pending, None
            self.depth = max(0, self._nesting(text))
            if text.rstrip().endswith("\\"):
                self.pending = kind
            return MASK, {kind}
        if len(text) > MAX_LINE:
            raise ValueError("line too large for safe inspection")

        original = text
        if "\x1b[" in text:
            text = re.sub(r"\x1b\[[0-9;]*m", "", text)
        text = OPTION.sub(lambda match: match.group().rstrip() + "=", text)
        parts, pos = [], 0
        first = len(text) - len(text.lstrip())
        for match in FIELD.finditer(text):
            if match.start() < pos:
                continue
            key = match["key"]
            kind = field_kind(key)
            if not kind:
                continue
            start = match.end()
            if start == len(text) or (start == len(text) - 1 and text[start] == "\\"):
                self.pending = kind
                continue
            if text.startswith(MASK, start) and (len(text) == start + len(MASK)
                                                 or text[start + len(MASK)] in " ,;&}]"):
                continue
            quote = QUOTED.match(text, start)
            if text.startswith('"""', start):
                close = text.find('"""', start + 3)
                self.triple = close < 0
                end = len(text) if self.triple else close + 3
            elif quote:
                end = quote.end()
            elif text[start] in "[{":
                try:
                    _, length = json.JSONDecoder().raw_decode(text[start:])
                    end = start + length
                except ValueError:
                    self.depth = max(0, self._nesting(text[start:]))
                    end = len(text)
            elif (key.lower().endswith(HEADERS) or text[start] in "'\""
                  or match.start() == first):
                end = len(text)
            else:
                value = UNQUOTED.match(text, start)
                if not value:
                    continue
                end = value.end()
            raw = text[start:end].strip("\"'")
            if raw.endswith("\\"):
                self.pending = kind
            if staged and not self.triple and (not raw or PLACEHOLDER.fullmatch(raw)
                                                or (not quote and re.fullmatch(r"[a-zA-Z_]\w*\(\)", raw))):
                continue
            marker = MASK
            if quote:
                marker = text[start] + MASK + text[start]
            elif match.group().rstrip().endswith('":'):
                marker = '"' + MASK + '"'
            parts.extend((text[pos:start], marker))
            kinds.add(kind)
            pos = end
        parts.append(text[pos:])
        result = "".join(parts)
        for kind, pattern in SHAPES:
            result, count = pattern.subn(MASK, result)
            if count:
                kinds.add(kind)
        return (result if kinds else original), kinds

    @staticmethod
    def _nesting(text: str) -> int:
        plain = QUOTED.sub("", text)
        return plain.count("[") + plain.count("{") - plain.count("]") - plain.count("}")


def redact_text(text: str) -> str:
    masker = Masker()
    return "\n".join(masker.line(line)[0] for line in text.split("\n"))


def redact_value(value):
    if isinstance(value, dict):
        return {key: MASK if item is not None and field_kind(key) else redact_value(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def stream(source, destination) -> None:
    """Drain even on masking failure so the child can exit with its original status."""
    masker = Masker()
    failed = False
    while raw := source.readline(MAX_LINE + 1):
        if failed:
            continue
        try:
            if len(raw) > MAX_LINE:
                raise ValueError("oversized output")
            data = raw.rstrip(b"\r\n")
            safe, _ = masker.line(data.decode("utf-8", "surrogateescape"))
            output = safe.encode("utf-8", "surrogateescape") + raw[len(data):]
        except Exception:
            # Even the exception text can contain input. Never fall back to passthrough.
            failed = True
            output = b"[redaction failed: remaining output withheld]\n"
        destination.write(output)
        if raw.endswith(b"\n") and destination in (getattr(sys.stdout, "buffer", None),
                                                   getattr(sys.stderr, "buffer", None)):
            destination.flush()


HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def staged_findings(lines):
    """Use new-side line counts, never interpret added +++ text as a path."""
    path = None
    remaining = 0
    for line in lines:
        if line.startswith("diff --git "):
            if remaining:
                raise ValueError("incomplete diff")
            path = None
        elif line.startswith("Binary files "):
            # Git omits binary bodies. Flag recognizable credential containers
            # by path, leave ordinary binary assets to the manual diff review.
            binary = re.match(r"^Binary files .* and b/(.*) differ$", line)
            if binary and re.search(r"(?i)\.(?:jks|keystore|pfx|p12|pk8|key)$", binary[1]):
                yield f"{redact_text(binary[1])}: binary credential store"
        elif not remaining and line.startswith("+++ "):
            name = line[4:].rstrip("\t")
            if name.startswith('"'):
                name = ast.literal_eval(name).encode("latin1").decode("utf-8")
            path = name.removeprefix("b/")
        elif match := HUNK.match(line):
            number, remaining = int(match[1]), int(match[2] or 1)
            masker = Masker()
        elif remaining and line.startswith(("+", " ")):
            if not path:
                raise ValueError("missing staged path")
            _, kinds = masker.line(line[1:], staged=True)
            if line.startswith("+"):
                for kind in sorted(kinds - {"personal"}):
                    safe_path = json.dumps(redact_text(path), ensure_ascii=False)[1:-1]
                    yield f"{safe_path}:{number}: {kind}"
            number += 1
            remaining -= 1
    if remaining:
        raise ValueError("incomplete diff")


def check_staged() -> int:
    result = subprocess.run(
        ["git", "-c", "core.quotePath=true", "diff", "--cached", "--no-ext-diff",
         "--no-textconv", "--no-color", "--no-renames", "--dst-prefix=b/", "--unified=3",
         "--diff-filter=AM", "--"], capture_output=True)
    if result.returncode:
        raise ValueError("Git diff unavailable")
    findings = list(staged_findings(result.stdout.decode("utf-8").split("\n")))
    for finding in findings:
        print(finding)
    return int(bool(findings))


def main(args: list[str]) -> int:
    try:
        if args == ["check", "--staged"]:
            return check_staged()
        if args == ["text"]:
            sys.stdout.buffer.write(redact_text(sys.stdin.buffer.read().decode("utf-8")).encode("utf-8"))
            return 0
        if args == ["opencode"]:
            result = json.loads(sys.stdin.buffer.read().decode("utf-8"))
            safe = redact_value(result)
            if safe != result:
                print(json.dumps(safe))
            return 0
        if args in (["hook"], ["codex-hook"]):
            response = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))["tool_response"]
            safe = redact_value(response)
            if safe != response:
                if args == ["codex-hook"]:
                    # Codex supports a block reason, not a typed replacement. Never promote
                    # untrusted tool content to developer instructions in the reason.
                    print(json.dumps({"decision": "block", "reason": "Sensitive result withheld. "
                                      "Use a bounded query or pipe output through redact.py text."}))
                else:
                    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                            "updatedToolOutput": safe}}))
            return 0
    except Exception:
        if args in (["hook"], ["codex-hook"]):
            print(json.dumps({"continue": False, "stopReason": "Redaction failed. Output withheld."}))
            return 0
        print("Inspection failed. Check Git availability, binary content and encoding.", file=sys.stderr)
        return 2
    print("usage: redact.py text | hook | codex-hook | opencode | check --staged", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
