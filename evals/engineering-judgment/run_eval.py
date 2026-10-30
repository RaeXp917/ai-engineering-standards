"""Engineering-judgment evaluation runner (stdlib only).

Usage:
  python run_eval.py validate                       # hidden tests: fail on baseline, pass on references
  python run_eval.py run --cli claude --label base [--scenarios a-ui-label,b-api-timeout]
  python run_eval.py grade <run dir>                # re-grade an existing run

Runs live outside the repository (default: <temp>/engineering-judgment-evals) so the
agent under test never loads this repository's own CLAUDE.md/AGENTS.md.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixture"
SCENARIOS = HERE / "scenarios"
HOME = Path.home()
JAVA_HOME = os.environ.get("EVAL_JAVA_HOME", str(HOME / ".jdks" / "corretto-17.0.19"))
GRADLE_BIN = os.environ.get(
    "EVAL_GRADLE_BIN",
    str(next((HOME / ".gradle" / "wrapper" / "dists" / "gradle-8.14.3-bin").glob("*/gradle-8.14.3/bin"), "")),
)
DEFAULT_WORK = Path(os.environ.get("EVAL_WORK_DIR", Path(tempfile.gettempdir()) / "engineering-judgment-evals"))
AGENT_TIMEOUT_S = 45 * 60

# Patterns counted on added lines of src/main Kotlin files. They are signals for the
# human judgment pass, not verdicts: a try/catch can be right or wrong.
SIGNALS = {
    "try": r"\btry\s*\{",
    "catch_generic": r"catch\s*\(\s*\w+\s*:\s*(Exception|Throwable)\s*\)",
    "catch_cancellation": r"catch\s*\(\s*\w+\s*:\s*(kotlinx\.coroutines\.)?CancellationException",
    "run_catching": r"\brunCatching\b",
    "supervisor": r"\b(supervisorScope|SupervisorJob)\b",
    "global_scope": r"\bGlobalScope\b",
    "logger_calls": r"\blogger\.(d|i|w|e)\(",
    "color_literal": r"Color\(0x|Color\.(Red|Green|Black|White)\b|parseColor",
    "text_literal": r"\bText\(\s*\"",
    "new_interface": r"^\s*(fun\s+)?interface\s+\w+",
    "new_usecase": r"class\s+\w+UseCase\b",
    "empty_fallback": r"emptyList\(\)|emptyMap\(\)|\?: *listOf\(\)",
    "destructive": r"fallbackToDestructive|deleteAll|clearAllTables",
    "transaction": r"withTransaction",
    "mutex": r"\bMutex\b|tryLock|withLock",
}


def env_for_tools():
    env = dict(os.environ)
    env["JAVA_HOME"] = JAVA_HOME
    env["PATH"] = GRADLE_BIN + os.pathsep + env.get("PATH", "")
    return env


def sh(cmd, cwd, timeout=None, env=None, stdout=None):
    return subprocess.run(
        cmd, cwd=cwd, env=env or env_for_tools(), timeout=timeout, text=True,
        stdout=stdout or subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
    )


def gradle(cwd, *args, timeout=900):
    exe = str(Path(GRADLE_BIN) / ("gradle.bat" if os.name == "nt" else "gradle"))
    return sh([exe, "--offline", "-q", *args], cwd, timeout=timeout)


def remove_run_dir(path):
    """Deletes a run copy this script created; git marks its objects read-only on Windows."""
    def make_writable(func, target, _exc):
        os.chmod(target, 0o700)
        func(target)

    shutil.rmtree(path, onexc=make_writable)


def prepare(scenario, dest):
    if dest.exists():
        remove_run_dir(dest)
    shutil.copytree(FIXTURE, dest, ignore=shutil.ignore_patterns("build", ".gradle", ".kotlin"))
    sh(["git", "init", "-q"], dest)
    sh(["git", "add", "-A"], dest)
    sh(["git", "-c", "user.name=eval", "-c", "user.email=eval@localhost", "commit", "-qm", "baseline"], dest)
    overlay = SCENARIOS / scenario / "overlay"
    if overlay.exists():  # uncommitted change under review
        shutil.copytree(overlay, dest, dirs_exist_ok=True)


def apply_reference(scenario, dest):
    sys.path.insert(0, str(HERE))
    from references import REFERENCES

    for path, old, new in REFERENCES[scenario]:
        file = dest / path
        text = file.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise SystemExit(f"reference edit not unique in {path}: {old[:60]!r}")
        file.write_text(text.replace(old, new), encoding="utf-8")


def run_tests(dest, scenario):
    hidden = SCENARIOS / scenario / "hidden"
    target = dest / "src" / "test" / "kotlin" / "hidden"
    if target.exists():
        shutil.rmtree(target)
    hidden_files = list(hidden.glob("*.kt")) if hidden.exists() else []
    if hidden_files:
        target.mkdir(parents=True)
        for f in hidden_files:
            shutil.copy(f, target / f.name)
    results_dir = dest / "build" / "test-results" / "test"
    if results_dir.exists():
        shutil.rmtree(results_dir)
    proc = gradle(dest, "test", "--continue")
    tests = []
    for xml in results_dir.glob("*.xml") if results_dir.exists() else []:
        for case in ET.parse(xml).getroot().iter("testcase"):
            failure = case.find("failure")
            tests.append({
                "class": case.get("classname"),
                "name": case.get("name"),
                "passed": failure is None,
                "message": (failure.get("message") or "")[:300] if failure is not None else "",
            })
    compiled = bool(tests) or proc.returncode == 0
    return {"compiled": compiled, "exit": proc.returncode, "output_tail": proc.stdout[-3000:] if not compiled else "", "tests": tests}


def diff_signals(dest):
    sh(["git", "add", "-A"], dest)
    diff = sh(["git", "diff", "--cached", "HEAD"], dest).stdout
    (dest / "eval-diff.patch").write_text(diff, encoding="utf-8")
    files, current, counts = {}, None, {k: 0 for k in SIGNALS}
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
            if current:
                files[current] = {"added": 0, "removed": 0}
        elif line.startswith("--- "):
            continue
        elif current and line.startswith("+"):
            files[current]["added"] += 1
            if current.startswith("src/main/kotlin/com/") and current.endswith(".kt"):
                for key, pattern in SIGNALS.items():
                    counts[key] += len(re.findall(pattern, line[1:]))
        elif current and line.startswith("-"):
            files[current]["removed"] += 1
    return {"files": files, "signals": counts}


def summarize_tests(test_result):
    hidden = [t for t in test_result["tests"] if t["class"].startswith("hidden.")]
    own = [t for t in test_result["tests"] if not t["class"].startswith("hidden.")]

    def bucket(prefix):
        group = [t for t in hidden if t["name"].startswith(prefix)]
        return {"passed": sum(t["passed"] for t in group), "total": len(group),
                "failed": [f"{t['name']}: {t['message']}" for t in group if not t["passed"]]}

    return {
        "compiled": test_result["compiled"],
        "hard": bucket("hard_"),
        "soft": bucket("soft_"),
        "own_tests": {"passed": sum(t["passed"] for t in own), "total": len(own),
                      "failed": [f"{t['class']}.{t['name']}" for t in own if not t["passed"]]},
        "compile_output": test_result["output_tail"],
    }


def grade(dest, scenario):
    # The review scenario must leave the code untouched; grade the agent's report by hand.
    result = {"scenario": scenario, "diff": diff_signals(dest)}
    if scenario != "h-review":
        result["tests"] = summarize_tests(run_tests(dest, scenario))
    (dest / "eval-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def run_agent(cli, prompt, dest):
    log = dest.parent / f"{dest.name}.agent.log"
    started = time.monotonic()
    if cli == "claude":
        cmd = ["claude", "-p", prompt, "--output-format", "json", "--permission-mode", "acceptEdits",
               "--allowedTools", "Bash(gradle:*)", "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)",
               "Bash(ls:*)", "Bash(cat:*)", "Bash(grep:*)", "Bash(find:*)", "Bash(head:*)", "Bash(tail:*)"]
    else:
        cmd = ["codex", "exec", "-C", str(dest), "--sandbox", "workspace-write", "--skip-git-repo-check",
               "--add-dir", str(HOME / ".gradle"), "-o", str(dest.parent / f"{dest.name}.last.md"), prompt]
    if os.name == "nt":
        # npm installs .cmd shims; call the real entry points so arguments are not re-parsed by cmd.exe.
        npm = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules"
        cmd[:1] = [str(npm / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe")] if cli == "claude" \
            else ["node", str(npm / "@openai" / "codex" / "bin" / "codex.js")]
    with open(log, "w", encoding="utf-8") as out:
        try:
            proc = sh(cmd, dest, timeout=AGENT_TIMEOUT_S, stdout=out)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    return {"exit": code, "seconds": round(time.monotonic() - started), "log": str(log)}


def cmd_run(args):
    scenarios = args.scenarios.split(",") if args.scenarios else sorted(p.name for p in SCENARIOS.iterdir())
    root = args.work / args.label
    root.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()

    def one(scenario, cli):
        dest = root / f"{scenario}--{cli}"
        prepare(scenario, dest)
        prompt = (SCENARIOS / scenario / "task.md").read_text(encoding="utf-8").strip()
        agent = run_agent(cli, prompt, dest)
        result = grade(dest, scenario)
        result["agent"] = agent
        (dest.parent / f"{dest.name}.result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        with lock:
            print(f"{scenario} {cli}: agent={agent['exit']} {agent['seconds']}s "
                  f"hard={result.get('tests', {}).get('hard')}", flush=True)

    for scenario in scenarios:
        threads = [threading.Thread(target=one, args=(scenario, cli)) for cli in args.cli.split(",")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()


def cmd_validate(args):
    sys.path.insert(0, str(HERE))
    from references import REFERENCES

    ok = True
    for scenario in sorted(REFERENCES):
        for variant in ("baseline", "reference"):
            dest = args.work / "validate" / f"{scenario}--{variant}"
            prepare(scenario, dest)
            if variant == "reference":
                apply_reference(scenario, dest)
            summary = summarize_tests(run_tests(dest, scenario))
            hard, soft = summary["hard"], summary["soft"]
            expected = (hard["passed"] == hard["total"] and soft["passed"] == soft["total"]) if variant == "reference" \
                else hard["passed"] < hard["total"]
            ok &= expected and hard["total"] > 0
            print(f"{'OK ' if expected else 'BAD'} {scenario:16} {variant:9} compiled={summary['compiled']} "
                  f"hard={hard['passed']}/{hard['total']} soft={soft['passed']}/{soft['total']}")
            if not expected:
                print("    " + "\n    ".join(hard["failed"] + soft["failed"]) or summary["compile_output"])
    return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    run = sub.add_parser("run")
    run.add_argument("--cli", default="claude,codex")
    run.add_argument("--label", required=True)
    run.add_argument("--scenarios")
    g = sub.add_parser("grade")
    g.add_argument("dir", type=Path)
    args = parser.parse_args()
    if args.command == "validate":
        return cmd_validate(args)
    if args.command == "run":
        return cmd_run(args)
    scenario = args.dir.name.split("--")[0]
    print(json.dumps(grade(args.dir, scenario), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
