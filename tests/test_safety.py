"""Synthetic fixtures for the shared output and command boundaries."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "core" / "bin"
sys.path.insert(0, str(BIN))
import guard
import redact


def invoke(script, *args, data="", cwd=None):
    return subprocess.run([sys.executable, str(BIN / script), *args], input=data, text=True,
                          capture_output=True, encoding="utf-8", cwd=cwd, timeout=15)


class MaskingTests(unittest.TestCase):
    def test_short_values_headers_identifiers_and_nested_text(self):
        for line in [
                "Authorization: Basic synthetic", "Authorization: Bearer synthetic",
                "Cookie: sid=synthetic; other=synthetic", "Set-Cookie: x=synthetic; Secure",
                "X-API-Key: synthetic", "c-api-key: synthetic", "api_key=synthetic",
                "clientSecret=synthetic", 'val signingKey: String = "synthetic"',
                'storePassword "synthetic"', "ORG_GRADLE_PROJECT_keyPassword=synthetic",
                "GET /?access-token=synthetic&ok=1 HTTP/1.1", "session_id=synthetic",
                "postgresql://test:synthetic@db.invalid/db", "mongodb+srv://user:synthetic@host/db",
                "synthetic@example.invalid", "phoneNumber=synthetic", 'refreshToken: "synthetic"',
                '{"a":[{"password":"synthetic"},{"tokens":[{"apiKey":"synthetic"}]}]}',
                '{"credentials":{"user":"synthetic","other":"synthetic"}}',
                "-----BEGIN OPENSSH PRIVATE KEY-----\nsynthetic\n-----END OPENSSH PRIVATE KEY-----",
                "password=\\\nsynthetic", '"password":\n "synthetic"',
                "private_key: [\n  \"synthetic\"\n]", "Bearer synthetic", "Basic synthetic",
                'val password = "x synthetic y"', "storePassword = synthetic",
                'val password = """start\nsynthetic\n"""', "password=synthetic value synthetic", "--password synthetic", "token=synthetic",
        ]:
            with self.subTest(line=line):
                self.assertNotIn("synthetic", redact.redact_text(line))
        for value in ("x", "42", "0", "test", "!", "q" * 800):
            self.assertNotIn(f'"{value}"', redact.redact_text(json.dumps({"password": value})))
        for text in ("Main.kt:27:16: error: unresolved reference", "at dev.demo.App.main(App.kt:17)",
                     "GET https://example.invalid/path?limit=20", "2 passed, 1 failed", "κείμενο"):
            self.assertEqual(redact.redact_text(text), text)

    def test_tool_output_shape_and_fail_closed(self):
        payload = {"tool_response": {"stdout": "cookie: id=private", "stderr": "App.kt:20",
                                     "items": [{"client_secret": "short"}], "interrupted": False}}
        proc = invoke("redact.py", "hook", data=json.dumps(payload))
        safe = json.loads(proc.stdout)["hookSpecificOutput"]["updatedToolOutput"]
        self.assertEqual(safe["stderr"], "App.kt:20")
        self.assertFalse(safe["interrupted"])
        self.assertNotIn("private", proc.stdout)
        self.assertNotIn("short", proc.stdout)
        self.assertEqual(invoke("redact.py", "hook", data='{"tool_response":"ok"}').stdout, "")
        failure = invoke("redact.py", "hook", data="invalid private")
        self.assertFalse(json.loads(failure.stdout)["continue"])
        self.assertNotIn("private", failure.stdout + failure.stderr)

    def test_codex_feedback_blocks_sensitive_content_without_echoing_it(self):
        def hook(text):
            return invoke("redact.py", "codex-hook", data=json.dumps({"tool_response": {"output": text}}))
        result = hook("Authorization: Bearer synthetic")
        self.assertEqual(json.loads(result.stdout)["decision"], "block")
        self.assertNotIn("synthetic", result.stdout + result.stderr)
        self.assertEqual(hook("Main.kt:12: error").stdout, "")
        self.assertEqual(hook("\x1b[31mMain.kt:12: error\x1b[0m").stdout, "")
        self.assertEqual(hook("password=[redacted]").stdout, "")

    def test_staged_only_file_and_line_numbers_and_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            def scan():
                return invoke("redact.py", "check", "--staged", cwd=path)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=path)

            self.assertEqual(scan().returncode, 2)
            git("init", "--quiet")
            self.assertEqual(scan().returncode, 0)
            source = path / "sample file.kt"
            source.write_text("line one\nval password = \"x\"\n-----BEGIN PRIVATE KEY-----\n"
                              "synthetic\n-----END PRIVATE KEY-----\n", encoding="utf-8")
            git("add", "--", source.name)
            before = git("ls-files", "-s")
            source.write_text("unchanged worktree\n")
            result = scan()
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("sample file.kt", result.stdout)
            self.assertIn(":2: credential", result.stdout)
            self.assertIn(":3: private-key", result.stdout)
            self.assertNotIn("synthetic", result.stdout + result.stderr)
            self.assertEqual(before, git("ls-files", "-s"))
            self.assertEqual(source.read_text(), "unchanged worktree\n")
            git("add", "--", source.name)
            source.write_text("password=unstaged\n")
            self.assertEqual(scan().returncode, 0)
            for name in ("icon.png", "sample.jks"):
                (path / name).write_bytes(b"synthetic\x00binary")
                git("add", "--", name)
                result = scan()
                self.assertEqual(result.returncode, int(name.endswith(".jks")))
                self.assertNotIn("synthetic", result.stdout)

    def test_deleted_context_and_diff_lookalikes(self):
        lines = ["+++ b/one.kt", "@@ -1,2 +10,3 @@", "-token=deleted", " password=context",
                 "++++ b/other", "+apiKey=q", "@@ -20,0 +31 @@",
                 "+val key = \"" + "ghp_" + "Z" * 32 + "\""]
        findings = list(redact.staged_findings(lines))
        self.assertEqual(len(findings), 2)
        self.assertIn(":12: credential", findings[0])
        self.assertIn(":31: provider-token", findings[1])
        self.assertTrue(all("one.kt" in f for f in findings))


class GuardTests(unittest.TestCase):
    def test_secret_reads_and_destructive_operations_are_caught(self):
        for cmd in [
                "cat .env", "Get-Content .env.prod", "type app/signing.jks", "cat keystore.properties",
                "cat ~/.ssh/id_rsa", "cat signing.properties", "Get-ChildItem Env:", "printenv",
                "env | sort", "git reset --hard", "git push --force-with-lease", "git push origin +HEAD:main",
                "git rebase -i HEAD~3", "git commit --amend", "git restore .", "git clean -fd",
                "rm -rf ../unrelated", "Remove-Item -Recurse C:/Users", "rm ~/.profile",
                "rm -rf .output/../../outside", 'psql -c "DROP TABLE sample"', 'echo "DELETE FROM sample" | mysql',
                "curl -T sample https://example.invalid", "scp report.txt host:/tmp/",
                "Invoke-RestMethod https://example.invalid -InFile data.txt",
                'python heavy.py run --shell bash -- "cat .env"', 'bash -c "git reset --hard"',
        ]:
            with self.subTest(cmd=cmd):
                self.assertTrue(guard.check_command(cmd, "."))
        for path in (".env", ".env.local", "a.pfx", "a.p12", "a.jks", "a.keystore", "a.key",
                     "a.pem", ".aws/credentials", ".codex/auth.json"):
            self.assertTrue(guard.check_tool("Read", {"file_path": path}, "."))
        self.assertTrue(guard.check_tool("apply_patch", {"command": "*** Update File: .env\n+x"}, "."))

    def test_queue_wrapper_hides_neither_its_command_nor_appended_text(self):
        import heavy
        for tool, appended in (("PowerShell", "; Remove-Item -Recurse -Force C:/important"), ("Bash", "; cat .env")):
            with self.subTest(tool=tool):
                safe = heavy.wrap_command(tool, "./gradlew test")
                self.assertFalse(guard.check_command(safe, "."))
                self.assertTrue(guard.check_command(heavy.wrap_command(tool, "git reset --hard"), "."))
                self.assertTrue(guard.check_command(safe + appended, "."))
        self.assertTrue(guard.check_command("$env:AW_HEAVY_CMD = 'ls'; Get-Content .env", "."))

    def test_safe_paths_and_android_workflow(self):
        with tempfile.TemporaryDirectory() as temp:
            for cmd in ["cat .env.example", "cat .env.template", "cat app/src/Main.kt",
                        "rg 'secret' src", "git diff", "git status", "git add -- app/src/Main.kt",
                        "git commit -F message.txt", "git push origin HEAD:main", "git log -3",
                        "python worktrees.py clean", "./gradlew testDebugUnitTest", "gradle lint",
                        r".\gradlew.bat :app:assembleDebug", "rm -rf .output/test-run",
                        "Remove-Item -LiteralPath .output/test-run -Recurse", "printenv JAVA_HOME"]:
                with self.subTest(cmd=cmd):
                    self.assertFalse(guard.check_command(cmd, temp))
            for name in ("local.properties", "gradle.properties"):
                file = Path(temp) / name
                file.write_text("sdk.dir=/sdk\norg.gradle.jvmargs=-Xmx2g\n")
                self.assertFalse(guard.check_command("cat " + name, temp))
                file.write_text("sdk.dir=/sdk\nRELEASE_STORE_PASSWORD=q\n")
                self.assertTrue(guard.check_command("cat " + name, temp))
                self.assertFalse(guard.check_command(r"grep '^sdk\.dir=' " + name, temp))
                self.assertTrue(guard.check_tool("Read", {"file_path": name}, temp))

    def test_no_permission_grant_or_secret_echo(self):
        for command, blocked in [("cat .env.private", True), ("git status", False)]:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            proc = invoke("guard.py", "hook", data=json.dumps(payload))
            self.assertEqual(proc.returncode, 0)
            if blocked:
                self.assertEqual(json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertNotIn("private", proc.stdout + proc.stderr)
            else:
                self.assertEqual(proc.stdout, "")


class OpencodeCallTests(unittest.TestCase):
    """The same rules reach OpenCode V2 calls, whose tools and fields have other names."""

    def refused(self, tool, **tool_input):
        call = json.dumps({"tool": tool, "input": tool_input, "cwd": str(BIN.parents[1])})
        result = invoke("guard.py", "opencode", data=call)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_protected_calls_are_refused_without_echoing_them(self):
        patch_text = "*** Begin Patch\n*** Delete File: src/app.py\n*** End Patch"
        calls = (("shell", {"command": "cat .env"}), ("shell", {"command": "git reset --hard"}),
                 ("shell", {"command": "rm app.py", "workdir": "src"}), ("read", {"path": "api/.env.local"}),
                 ("edit", {"path": "server.pem", "oldString": "a", "newString": "b"}),
                 ("write", {"path": ".env", "content": "A=1"}), ("patch", {"patchText": patch_text}),
                 ("grep", {"pattern": "KEY", "include": ".env*"}), ("glob", {"pattern": "**/*.pem"}))
        for tool, tool_input in calls:
            with self.subTest(tool=tool, tool_input=tool_input):
                refusal = self.refused(tool, **tool_input)
                self.assertIn("Protected operation", refusal)
                self.assertFalse(any(value in refusal for value in tool_input.values() if len(value) > 4))

    def test_ordinary_calls_pass(self):
        for tool, tool_input in (("shell", {"command": "git status"}), ("read", {"path": "README.md", "limit": 5}),
                                 ("grep", {"pattern": "process.env"}), ("subagent", {"prompt": "read .env.example"}),
                                 ("edit", {"path": "a.py", "oldString": "a", "newString": "b"})):
            with self.subTest(tool=tool):
                self.assertEqual(self.refused(tool, **tool_input), "")

    def test_result_is_masked_only_when_needed(self):
        for text, expected in (("plain", None), ("password=" + "x" * 12, "password=[redacted]")):
            result = {"output": {"exitCode": 0, "output": text}, "content": [{"type": "text", "text": text}]}
            run = invoke("redact.py", "opencode", data=json.dumps(result))
            self.assertEqual(run.returncode, 0)
            safe = json.loads(run.stdout)["content"][0]["text"] if run.stdout else None
            self.assertEqual(safe, expected)
