"""Tests for deploy.py. Run: python -m unittest tests.test_deploy -v

Every deploy goes into a throwaway fake home, never the real ~/.claude etc.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import deploy  # noqa: E402

RUN_TIMEOUT = 60
HOOK_MARKER = 'heavy.py" hook'


class DeployCase(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="aw-deploy-test-"))
        self.addCleanup(shutil.rmtree, self.home, True)

    def deploy(self, tool, target, *extra):
        return subprocess.run(
            [sys.executable, str(REPO / "deploy.py"), "--tool", tool, "--target", str(target), *extra],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )

    def assertOk(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class ClaudeCodeDeployTests(DeployCase):
    def setUp(self):
        super().setUp()
        self.target = self.home / ".claude"

    def test_managed_file_replacement_creates_no_local_snapshots(self):
        self.target.mkdir()
        worker = deploy.Deployer(deploy.TOOLS["claude-code"], self.target, profile="claude",
                                 link=False, dry_run=False, hook=True)
        source = self.target / "policy.md"
        source.write_text("first version", encoding="utf-8")
        worker._write(source, "second version")
        self.assertEqual(source.read_text(encoding="utf-8"), "second version")
        self.assertFalse((self.target / ".deploy-backups").exists())

    def test_renders_instructions_with_imports_and_absolute_links(self):
        self.assertOk(self.deploy("claude-code", self.target))
        text = (self.target / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("@guidelines/coding-standards.md", text)
        self.assertIn("@roles/lead.md", text)
        self.assertNotIn("@guidelines/performance.md", text)  # on demand now
        self.assertNotIn("{{ALWAYS_LOADED}}", text)
        self.assertNotIn("{{MAX_PARALLEL}}", text)
        self.assertIn("Default `max_parallel` for this install: 1**", text)
        self.assertIn(f"]({self.target.as_posix()}/guidelines/debugging.md)", text)
        self.assertIn(f"]({self.target.as_posix()}/guidelines/motion-3d.md)", text)
        self.assertIn(f"]({self.target.as_posix()}/guidelines/ui-testing-platforms.md)", text)
        self.assertIn(f"]({self.target.as_posix()}/guidelines/git-and-versioning.md)", text)
        self.assertNotIn("](guidelines/", text)

    def test_renders_role_agents_with_short_protocol_but_not_lead(self):
        self.assertOk(self.deploy("claude-code", self.target))
        executor = (self.target / "agents" / "executor.md").read_text(encoding="utf-8")
        self.assertTrue(executor.startswith("---\nname: executor\n"))
        self.assertIn("model: claude-sonnet-5-5", executor)
        self.assertIn("# Agent Protocol", executor)
        self.assertNotIn("# Hierarchy Protocol", executor)
        escalation = (self.target / "agents" / "escalation.md").read_text(encoding="utf-8")
        self.assertIn("model: claude-opus-5-5", escalation)
        for role in deploy.SPECIALIST_ROLES:  # specialists fall back to the `specialist` model
            text = (self.target / "agents" / f"{role}.md").read_text(encoding="utf-8")
            self.assertIn("model: claude-sonnet-5-5", text, role)
        self.assertFalse((self.target / "agents" / "lead.md").exists())

    def test_historical_names_do_not_establish_agent_ownership(self):
        agents = self.target / "agents"
        agents.mkdir(parents=True)
        for name in ("senior", "mid", "junior"):
            (agents / f"{name}.md").write_text("old", encoding="utf-8")
        (agents / "electron-pro.md").write_text("user agent", encoding="utf-8")
        self.assertOk(self.deploy("claude-code", self.target))
        for name in ("senior", "mid", "junior"):
            self.assertEqual((agents / f"{name}.md").read_text(), "old", name)
        self.assertFalse((self.target / ".deploy-backups").exists())
        self.assertTrue((agents / "electron-pro.md").exists())

    def test_copies_core_dirs_skills_and_shared_scripts(self):
        self.assertOk(self.deploy("claude-code", self.target))
        for rel in ("guidelines/performance.md", "guidelines/debugging.md",
                    "protocols/task-types.md", "protocols/agent-protocol.md", "roles/lead.md",
                    "skills/ionic-capacitor/SKILL.md", "skills/setup/SKILL.md", "README.md"):
            self.assertTrue((self.target / rel).exists(), rel)
        for name in deploy.BIN_SCRIPTS:
            self.assertTrue((self.home / ".agent-workflows" / "bin" / name).exists(), name)
        # Claude-only adapter helper, deployed through the adapter's bin/ directory.
        self.assertTrue((self.home / ".agent-workflows" / "bin" / "session_cost.py").exists())

    def test_session_start_hook_reports_leftover_worktrees(self):
        self.assertOk(self.deploy("claude-code", self.target))
        self.assertOk(self.deploy("claude-code", self.target))
        settings = json.loads((self.target / "settings.json").read_text(encoding="utf-8"))
        entries = settings["hooks"]["SessionStart"]
        commands = [handler["command"] for group in entries for handler in group["hooks"]]
        self.assertEqual(sum('worktrees.py" list --quiet' in command for command in commands), 1)
        self.assertEqual(sum('watchdog_claude.py"' in command for command in commands), 1)
        self.assertNotIn("model", settings)  # no Lead model chosen in settings.toml

    def write_settings(self, text):
        memory = self.home / ".agent-memory"
        memory.mkdir(exist_ok=True)
        (memory / "settings.toml").write_text(text, encoding="utf-8")

    def test_user_settings_override_profile_and_flag_overrides_settings(self):
        self.write_settings('max_parallel = 3\n[models.claude-code]\n'
                            'executor = "my-exec"\nsecurity = "my-sec"\n')
        self.assertOk(self.deploy("claude-code", self.target))
        agents = self.target / "agents"
        self.assertIn("model: my-exec", (agents / "executor.md").read_text(encoding="utf-8"))
        self.assertIn("model: my-sec", (agents / "security.md").read_text(encoding="utf-8"))
        self.assertIn("model: claude-sonnet-5-5", (agents / "reviewer.md").read_text(encoding="utf-8"))
        claude_md = (self.target / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("for this install: 3**", claude_md)
        self.assertOk(self.deploy("claude-code", self.target, "--max-parallel", "2"))
        self.assertIn("for this install: 2**",
                      (self.target / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_chosen_lead_model_is_written_next_to_other_settings(self):
        self.target.mkdir(parents=True)
        (self.target / "settings.json").write_text(
            json.dumps({"model": "old", "theme": "dark"}), encoding="utf-8")
        self.write_settings('[models.claude-code]\nlead = "claude-opus-5-5"\n')
        result = self.deploy("claude-code", self.target)
        self.assertOk(result)
        settings = json.loads((self.target / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["model"], "claude-opus-5-5")
        self.assertEqual(settings["theme"], "dark")
        self.assertIn("PreToolUse", settings["hooks"])
        self.assertNotIn("Reminder: set the Lead", result.stdout)

    def test_only_missing_settings_fall_back_to_profile(self):
        result = self.deploy("claude-code", self.target)
        self.assertOk(result)
        self.assertIn("run /setup to choose", result.stdout)
        self.write_settings("not = [valid")
        result = self.deploy("claude-code", self.target)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Done", result.stdout)
        self.assertIn("is not valid TOML", result.stdout)
        self.assertIn("model: claude-sonnet-5-5",
                      (self.target / "agents" / "executor.md").read_text(encoding="utf-8"))

    def test_existing_settings_toml_is_never_overwritten(self):
        self.write_settings("max_parallel = 2\n")
        self.assertOk(self.deploy("claude-code", self.target))
        self.assertEqual((self.home / ".agent-memory" / "settings.toml").read_text(encoding="utf-8"),
                         "max_parallel = 2\n")

    def test_hook_merges_into_existing_settings_idempotently(self):
        self.target.mkdir(parents=True)
        other = {"matcher": "Edit", "hooks": [{"type": "command", "command": "lint.sh"}]}
        (self.target / "settings.json").write_text(
            json.dumps({"model": "keep-me", "hooks": {"PreToolUse": [other]}}), encoding="utf-8")
        self.assertOk(self.deploy("claude-code", self.target))
        self.assertOk(self.deploy("claude-code", self.target))
        settings = json.loads((self.target / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["model"], "keep-me")
        pre = settings["hooks"]["PreToolUse"]
        self.assertIn(other, pre)
        ours = [e for e in pre if any(HOOK_MARKER in h["command"] for h in e["hooks"])]
        self.assertEqual(len(ours), 1)
        self.assertEqual(ours[0]["matcher"], "Bash|PowerShell")
        self.assertFalse((self.target / ".deploy-backups").exists())

    def test_invalid_settings_json_is_left_untouched(self):
        self.target.mkdir(parents=True)
        (self.target / "settings.json").write_text("{ not json", encoding="utf-8")
        result = self.deploy("claude-code", self.target)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Done", result.stdout)
        self.assertIn("not valid JSON", result.stdout)
        self.assertEqual((self.target / "settings.json").read_text(encoding="utf-8"), "{ not json")

    def test_no_hook_flag_still_disables_attribution_without_adding_hooks(self):
        self.assertOk(self.deploy("claude-code", self.target, "--no-hook"))
        settings = json.loads((self.target / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings, {"attribution": False})

    def test_attribution_merge_preserves_unrelated_settings_and_is_immutable(self):
        original = {"attribution": {"commit": "old", "pr": "old", "sessionUrl": True},
                    "model": "keep", "permissions": {"deny": ["Read(.env)"]},
                    "env": {"EXAMPLE_FLAG": "keep"}, "hooks": {"Stop": []}}
        snapshot = json.loads(json.dumps(original))
        hook = deploy.hook_command(self.home / "heavy.py")
        session = deploy.session_hook_command(self.home / "worktrees.py")
        merged = deploy.merge_settings(original, hook, session, None)
        self.assertIs(merged["attribution"], False)
        self.assertEqual(original, snapshot)
        for key in ("model", "permissions", "env"):
            self.assertEqual(merged[key], original[key])
        self.assertEqual(merged["hooks"]["Stop"], [])
        self.assertEqual(merged, deploy.merge_settings(merged, hook, session, None))

    def test_disabled_hooks_preserve_existing_hooks_and_model(self):
        original = {"model": "keep", "hooks": {"Stop": [{"hooks": []}]}}
        merged = deploy.merge_settings(original, "queue", "worktrees", None, install_hooks=False)
        self.assertEqual(merged, {**original, "attribution": False})

    def test_user_skill_with_old_team_name_survives(self):
        old = self.target / "skills" / "review-team"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("old", encoding="utf-8")
        self.assertOk(self.deploy("claude-code", self.target))
        self.assertEqual((old / "SKILL.md").read_text(), "old")
        self.assertFalse((self.target / ".deploy-backups").exists())

    def test_user_skill_with_old_orchestrator_name_survives(self):
        old = self.target / "skills" / "agent-orchestrator"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("old", encoding="utf-8")
        self.assertOk(self.deploy("claude-code", self.target))
        self.assertEqual((old / "SKILL.md").read_text(), "old")
        self.assertFalse((self.target / ".deploy-backups").exists())

    def test_user_installed_skills_survive(self):
        mine = self.target / "skills" / "my-skill"
        mine.mkdir(parents=True)
        self.assertOk(self.deploy("claude-code", self.target))
        self.assertTrue(mine.exists())

    def test_dry_run_changes_nothing(self):
        self.assertOk(self.deploy("claude-code", self.target, "--dry-run"))
        self.assertFalse(self.target.exists())
        self.assertFalse((self.home / ".agent-workflows").exists())


class CodexDeployTests(DeployCase):
    def setUp(self):
        super().setUp()
        self.target = self.home / ".codex"

    def test_agents_md_inlines_always_loaded_files(self):
        self.assertOk(self.deploy("codex", self.target))
        text = (self.target / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("# Coding Standards", text)
        self.assertIn("# Role: Lead", text)
        self.assertNotIn("# Performance", text)  # on demand now
        self.assertNotIn("@guidelines/", text)
        self.assertNotIn("name: lead", text)  # frontmatter stripped when inlining

    def test_owner_hook_trust_survives_redeploy_but_inline_hooks_conflict(self):
        self.target.mkdir(parents=True)
        config = self.target / "config.toml"
        trust = "[hooks.state.'hooks.json:pre_tool_use:0:0']\ntrusted_hash = \"sha256:abc\"\n"
        config.write_text(trust, encoding="utf-8")
        self.assertOk(self.deploy("codex", self.target))
        self.assertTrue(config.read_text(encoding="utf-8").startswith(trust))
        config.write_text(trust + "\n[[hooks.PreToolUse]]\nmatcher = \"Bash\"\n", encoding="utf-8")
        result = self.deploy("codex", self.target)
        self.assertEqual(result.returncode, 2)
        self.assertIn("inline hooks conflict", result.stdout)

    def test_agents_are_valid_toml_and_inherit_model_when_profile_empty(self):
        self.assertOk(self.deploy("codex", self.target, "--profile", "local"))
        agent = tomllib.loads((self.target / "agents" / "executor.toml").read_text(encoding="utf-8"))
        self.assertEqual(agent["name"], "executor")
        self.assertTrue(agent["description"])
        self.assertIn("# Agent Protocol", agent["developer_instructions"])
        self.assertNotIn("model", agent)

    def test_default_profile_renders_models_and_reminds_about_lead(self):
        result = self.deploy("codex", self.target)
        self.assertOk(result)
        models = deploy.load_profile("openai")
        expected = {"executor": models["executor"], "escalation": models["escalation"],
                    **{role: models["specialist"] for role in deploy.SPECIALIST_ROLES}}
        for role, model in expected.items():
            agent = tomllib.loads(
                (self.target / "agents" / f"{role}.toml").read_text(encoding="utf-8"))
            self.assertEqual(agent["model"], model, role)
        self.assertFalse((self.target / "agents" / "lead.toml").exists())
        self.assertIn(f"set the Lead (main session) model to {models['lead']}", result.stdout)

    def test_skills_go_to_shared_agents_dir_and_no_hook(self):
        self.assertOk(self.deploy("codex", self.target))
        self.assertTrue((self.home / ".agents" / "skills" / "ionic-capacitor" / "SKILL.md").exists())
        self.assertFalse((self.target / "skills" / "setup").exists())  # Claude-only skill
        self.assertFalse((self.target / "settings.json").exists())
        self.assertTrue((self.home / ".agent-workflows" / "bin" / "heavy.py").exists())
        # The session-log reader is Claude Code only; Codex must not receive it.
        self.assertFalse((self.home / ".agent-workflows" / "bin" / "session_cost.py").exists())


    def _lock_dir(self):
        return (self.home / ".agent-workflows" / "heavy").as_posix()

    def _memory_dir(self):
        return (self.home / ".agent-memory").as_posix()

    def _sandbox_roots(self):
        config = tomllib.loads((self.target / "config.toml").read_text(encoding="utf-8"))
        return config["sandbox_workspace_write"]["writable_roots"]

    def test_lock_dir_made_writable_in_new_config(self):
        self.assertOk(self.deploy("codex", self.target))
        self.assertEqual(self._sandbox_roots(), [self._lock_dir(), self._memory_dir()])
        self.assertTrue(Path(self._lock_dir()).is_dir())  # sandbox can't create it itself
        self.assertTrue(Path(self._memory_dir()).is_dir())

    def test_existing_config_is_preserved_without_snapshots_and_idempotent(self):
        self.target.mkdir()
        original = 'model = "m"\n\n[sandbox_workspace_write]\nnetwork_access = true\n'
        (self.target / "config.toml").write_text(original, encoding="utf-8")
        self.assertOk(self.deploy("codex", self.target))
        config = tomllib.loads((self.target / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["model"], "m")
        self.assertTrue(config["sandbox_workspace_write"]["network_access"])
        self.assertEqual(self._sandbox_roots(), [self._lock_dir(), self._memory_dir()])
        self.assertFalse((self.target / ".deploy-backups").exists())
        once = (self.target / "config.toml").read_text(encoding="utf-8")
        result = self.deploy("codex", self.target)
        self.assertOk(result)
        self.assertIn("already writable", result.stdout)
        self.assertEqual((self.target / "config.toml").read_text(encoding="utf-8"), once)

    def test_existing_simple_writable_roots_get_new_roots_appended(self):
        self.target.mkdir()
        original = f'[sandbox_workspace_write]\nwritable_roots = ["{self._lock_dir()}"]\n'
        (self.target / "config.toml").write_text(original, encoding="utf-8")
        self.assertOk(self.deploy("codex", self.target))
        self.assertEqual(self._sandbox_roots(), [self._lock_dir(), self._memory_dir()])
        once = (self.target / "config.toml").read_text(encoding="utf-8")
        result = self.deploy("codex", self.target)
        self.assertIn("already writable", result.stdout)
        self.assertEqual((self.target / "config.toml").read_text(encoding="utf-8"), once)

    def test_unsafe_writable_roots_layout_is_left_to_the_user(self):
        self.target.mkdir()
        original = '[sandbox_workspace_write]\nwritable_roots = [\n  "/elsewhere",\n]\n'
        (self.target / "config.toml").write_text(original, encoding="utf-8")
        result = self.deploy("codex", self.target)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Done", result.stdout)
        self.assertIn("yourself", result.stdout)
        self.assertEqual((self.target / "config.toml").read_text(encoding="utf-8"), original)

    def test_invalid_config_toml_is_left_untouched(self):
        self.target.mkdir()
        (self.target / "config.toml").write_text("not = [valid", encoding="utf-8")
        result = self.deploy("codex", self.target)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Done", result.stdout)
        self.assertIn("not valid TOML", result.stdout)
        self.assertEqual((self.target / "config.toml").read_text(encoding="utf-8"), "not = [valid")

    def test_no_hook_and_dry_run_skip_config(self):
        self.assertOk(self.deploy("codex", self.target, "--no-hook"))
        self.assertFalse((self.target / "config.toml").exists())
        dry = self.home / "dry" / ".codex"
        self.assertOk(self.deploy("codex", dry, "--dry-run"))
        self.assertFalse((dry / "config.toml").exists())


class CodexWritableRootTests(unittest.TestCase):
    def roots(self, text):
        return tomllib.loads(text)["sandbox_workspace_write"]["writable_roots"]

    def test_empty_config_gets_root(self):
        self.assertEqual(self.roots(deploy.add_codex_writable_root("", "/h/a")), ["/h/a"])

    def test_simple_list_gets_root_appended_keeping_others(self):
        text = '[sandbox_workspace_write]\nwritable_roots = ["/x"]  # mine\n'
        updated = deploy.add_codex_writable_root(text, "/h/a")
        self.assertEqual(self.roots(updated), ["/x", "/h/a"])
        self.assertIn("# mine", updated)
        self.assertEqual(text, '[sandbox_workspace_write]\nwritable_roots = ["/x"]  # mine\n')

    def test_empty_list_and_trailing_comma(self):
        for inner in ("", '"/x",'):
            text = f"[sandbox_workspace_write]\nwritable_roots = [{inner}]\n"
            updated = deploy.add_codex_writable_root(text, "/h/a")
            self.assertEqual(self.roots(updated)[-1], "/h/a")

    def test_already_listed_is_unchanged_and_idempotent(self):
        text = '[sandbox_workspace_write]\nwritable_roots = ["/x", "/h/a"]\n'
        self.assertEqual(deploy.add_codex_writable_root(text, "/h/a"), text)

    def test_multiline_list_is_not_edited(self):
        text = '[sandbox_workspace_write]\nwritable_roots = [\n "/x",\n]\n'
        self.assertIsNone(deploy.add_codex_writable_root(text, "/h/a"))

    def test_dotted_key_table_is_not_edited(self):
        text = "sandbox_workspace_write.network_access = true\n"
        self.assertIsNone(deploy.add_codex_writable_root(text, "/h/heavy"))

    def test_header_with_comment_gets_key_inserted(self):
        text = "[sandbox_workspace_write] # mine\nnetwork_access = true\n"
        updated = deploy.add_codex_writable_root(text, "/h/heavy")
        self.assertEqual(tomllib.loads(updated)["sandbox_workspace_write"],
                         {"network_access": True, "writable_roots": ["/h/heavy"]})


class CodexHookLaunchTests(DeployCase):
    """A hook that its client cannot start protects nothing, however well the script is tested."""

    def hooks(self):
        return json.loads((self.home / ".codex" / "hooks.json").read_text(encoding="utf-8"))["hooks"]

    @unittest.skipUnless(os.name == "nt", "Codex uses PowerShell for hooks on Windows")
    def test_every_hook_starts_in_the_shells_codex_can_use(self):
        target = self.home / ".codex"
        target.mkdir(parents=True)
        python = Path(sys.executable).as_posix()
        guard = (self.home / ".agent-workflows" / "bin" / "guard.py").as_posix()
        old = {"type": "command", "command": f'"{python}" "{guard}" hook'}  # the form PowerShell rejected
        (target / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "^(Bash|apply_patch)$", "hooks": [old]}]}}), encoding="utf-8")
        self.assertOk(self.deploy("codex", target))
        commands = {hook["command"] for groups in self.hooks().values() for group in groups for hook in group["hooks"]}
        self.assertEqual(len(commands), 3)  # guard, redaction and watchdog: the old form was replaced
        call = json.dumps({"hook_event_name": "Other", "tool_name": "Bash", "tool_response": "password=" + "x" * 12,
                           "tool_input": {"command": "git reset --hard"}})
        for shell in (["pwsh", "-NoProfile", "-Command"], ["powershell", "-NoProfile", "-Command"]):
            if not shutil.which(shell[0]):
                continue
            for command in commands:
                with self.subTest(shell=shell[0], command=command):
                    result = subprocess.run([*shell, command], input=call, capture_output=True, text=True,
                                            timeout=RUN_TIMEOUT)
                    self.assertOk(result)
                    self.assertEqual(result.stderr, "")
                    if "guard.py" in command:
                        self.assertIn('"deny"', result.stdout)
                    if "redact.py" in command:
                        self.assertIn('"block"', result.stdout)

    @unittest.skipUnless(os.name == "nt", "Codex uses PowerShell for hooks on Windows")
    def test_interpreter_path_with_spaces_uses_the_call_operator(self):
        with mock.patch.object(deploy.sys, "executable", "C:\\Program Files\\py\\python.exe"):
            self.assertTrue(deploy.codex_hook_command(Path("guard.py")).startswith('& "'))


class OpencodeDeployTests(DeployCase):
    def setUp(self):
        super().setUp()
        self.target = self.home / ".config" / "opencode"

    def test_subagents_use_opencode_frontmatter(self):
        self.assertOk(self.deploy("opencode", self.target))
        executor = (self.target / "agents" / "executor.md").read_text(encoding="utf-8")
        front = executor.split("---")[1]
        self.assertIn("mode: subagent", front)
        self.assertIn("model: anthropic/claude-sonnet-5-5", front)
        self.assertNotIn("name:", front)
        self.assertTrue((self.target / "AGENTS.md").exists())
        self.assertTrue((self.target / "skills" / "ionic-capacitor" / "SKILL.md").exists())

    def test_plugin_points_at_shared_queue_in_real_home(self):
        self.assertOk(self.deploy("opencode", self.target))
        plugin = (self.target / "plugins" / "heavy-queue.js").read_text(encoding="utf-8")
        self.assertNotIn("__PYTHON__", plugin)
        self.assertNotIn("__HEAVY__", plugin)
        heavy = self.home / ".agent-workflows" / "bin" / "heavy.py"
        self.assertIn(json.dumps(heavy.as_posix()), plugin)
        self.assertTrue(heavy.exists())

    def write_user_models(self, lead):
        memory = self.home / ".agent-memory"
        memory.mkdir()
        (memory / "settings.toml").write_text(
            f'[models.opencode]\nlead = "{lead}"\n', encoding="utf-8")

    def test_config_preserves_permission_and_other_keys(self):
        self.target.mkdir(parents=True)
        (self.target / "opencode.json").write_text('{"theme": "dark", "permission": {"bash": "ask"}}',
                                                    encoding="utf-8")
        for _ in range(2):
            self.assertOk(self.deploy("opencode", self.target))
        config = json.loads((self.target / "opencode.json").read_text(encoding="utf-8"))
        self.assertEqual(config["permission"], {"bash": "ask"})
        self.assertEqual(config["theme"], "dark")
        self.assertNotIn("model", config)  # no Lead chosen in settings.toml
        self.assertEqual(config["mcp"]["code-review-graph"],
                         {"type": "local", "command": ["code-review-graph", "serve"]})

    def test_profile_mcp_keeps_user_servers(self):
        merged = deploy.merge_opencode_config(
            {"mcp": {"mine": {"type": "remote", "url": "https://x"}}}, None,
            {"code-review-graph": {"type": "local", "command": ["code-review-graph", "serve"]}})
        self.assertEqual(sorted(merged["mcp"]), ["code-review-graph", "mine"])

    def test_chosen_lead_model_written_with_its_notes(self):
        self.write_user_models("opencode-go/deepseek-v4.1-flash")
        self.assertOk(self.deploy("opencode", self.target))
        config = json.loads((self.target / "opencode.json").read_text(encoding="utf-8"))
        self.assertEqual(config["model"], "opencode-go/deepseek-v4.1-flash")
        agents = (self.target / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Model notes: DeepSeek V4.1 Flash", agents)

    def test_model_without_notes_adds_nothing(self):
        self.write_user_models("anthropic/claude-sonnet-5-5")
        self.assertOk(self.deploy("opencode", self.target))
        agents = (self.target / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn("Model notes:", agents)

    def test_invalid_config_is_left_untouched(self):
        self.target.mkdir(parents=True)
        (self.target / "opencode.json").write_text("{broken", encoding="utf-8")
        result = self.deploy("opencode", self.target)
        self.assertEqual(result.returncode, 2)
        self.assertIn("not valid JSON", result.stdout)
        self.assertEqual((self.target / "opencode.json").read_text(encoding="utf-8"), "{broken")
        self.assertFalse((self.target / "AGENTS.md").exists())

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_plugin_v2_shell_hook_wraps_heavy_commands_only(self):
        self.assertOk(self.deploy("opencode", self.target))
        mjs = self.home / "plugin.mjs"
        shutil.copy(self.target / "plugins" / "heavy-queue.js", mjs)
        driver = self.home / "drive.mjs"
        driver.write_text(
            "import plugin from './plugin.mjs'\n"
            "let hook\n"
            "await plugin.setup({ shell: { hook: async (name, cb) => { hook = { name, cb } } } })\n"
            "const run = (command, shell, timeout) => { const i = { command, shell, timeout }; hook.cb(i); return i }\n"
            "console.log(JSON.stringify({ id: plugin.id, name: hook.name,\n"
            "  heavy: run('npm test', 'C:\\\\Program Files\\\\Git\\\\bin\\\\bash.exe', 120000),\n"
            "  noLimit: run('npm test', '/bin/bash', 0),\n"
            "  cheap: run('ls', '/bin/bash', 120000),\n"
            "  cmd: run('npm test', 'C:\\\\Windows\\\\System32\\\\cmd.exe', 120000) }))\n",
            encoding="utf-8")
        result = subprocess.run(["node", str(driver)], capture_output=True, text=True,
                                timeout=RUN_TIMEOUT)
        self.assertOk(result)
        out = json.loads(result.stdout)
        self.assertEqual(out["id"], "agent-workflows-heavy-queue")
        self.assertEqual(out["name"], "create.before")
        self.assertIn("heavy.py", out["heavy"]["command"])
        self.assertGreaterEqual(out["heavy"]["timeout"], (480 + 20 * 60) * 1000)
        self.assertEqual(out["noLimit"]["timeout"], 0)  # 0 = no limit, kept
        self.assertEqual(out["cheap"], {"command": "ls", "shell": "/bin/bash", "timeout": 120000})
        self.assertEqual(out["cmd"]["command"], "npm test")  # cmd is not wrapped

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_plugin_refuses_and_masks_through_the_tool_hooks(self):
        self.assertOk(self.deploy("opencode", self.target))
        plugin = (self.target / "plugins" / "heavy-queue.js").read_text(encoding="utf-8")
        broken = plugin.replace('"guard.py"', '"missing.py"').replace('"redact.py"', '"missing.py"')
        (self.home / "plugin.mjs").write_text(plugin, encoding="utf-8")
        (self.home / "broken.mjs").write_text(broken, encoding="utf-8")
        secret = "password=" + "x" * 12
        (self.home / "drive.mjs").write_text("""
            const out = {}
            class ToolError extends Error { constructor(f) { super(f.message); this.metadata = f.metadata } }
            for (const name of ['plugin', 'broken']) {
              const hooks = {}
              const ctx = { location: { directory: process.cwd() }, shell: { hook: async () => {} },
                tool: { hook: async (key, run) => { (hooks[key] ??= []).push(run) } } }
              await (await import(`./${name}.mjs`)).default.setup(ctx)
              const before = async (tool, input) => { try { await hooks['execute.before'][0]({ tool, input }); return 'ran' }
                catch (error) { return error.message } }
              const after = async (event) => { await hooks['execute.after'][0](event); return event }
              const text = (value) => ({ status: 'completed', tool: 'shell', result: { output: value, content: [{ type: 'text', text: value }] } })
              const secret = process.argv[2]
              out[name] = { refused: await before('read', { path: '.env' }), allowed: await before('shell', { command: 'git status' }),
                masked: (await after(text(secret))).result, plain: (await after(text('hi'))).result,
                subagent: (await after({ ...text(secret), tool: 'subagent' })).result.output,
                error: (await after({ status: 'error', tool: 'read', error: new ToolError({ message: secret }) })).error.message }
            }
            console.log(JSON.stringify(out))
        """, encoding="utf-8")
        result = subprocess.run(["node", "drive.mjs", secret], cwd=self.home, capture_output=True, text=True,
                                timeout=RUN_TIMEOUT)
        self.assertOk(result)
        out = json.loads(result.stdout)
        working, broken = out["plugin"], out["broken"]
        self.assertIn("env-file", working["refused"])
        self.assertEqual(working["allowed"], "ran")
        self.assertEqual(working["masked"]["content"][0]["text"], "password=[redacted]")
        self.assertEqual(working["masked"]["output"], "password=[redacted]")
        self.assertEqual(working["plain"]["output"], "hi")
        self.assertEqual(working["error"], "password=[redacted]")
        self.assertEqual(working["subagent"], secret)
        # A guard or filter that cannot run refuses and withholds. It never passes content through.
        self.assertIn("guard unavailable", broken["allowed"])
        for value in (broken["masked"]["output"], broken["plain"]["output"], broken["error"]):
            self.assertIn("withheld", value)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_plugin_is_valid_javascript(self):
        self.assertOk(self.deploy("opencode", self.target))
        mjs = self.home / "plugin.mjs"
        shutil.copy(self.target / "plugins" / "heavy-queue.js", mjs)
        result = subprocess.run(["node", "--check", str(mjs)], capture_output=True, text=True,
                                timeout=RUN_TIMEOUT)
        self.assertOk(result)


class MemoryTests(DeployCase):
    TOOL_TARGETS = {"claude-code": ".claude", "codex": ".codex",
                    "opencode": ".config/opencode"}

    def target(self, tool):
        return self.home / self.TOOL_TARGETS[tool]

    def memory(self):
        return self.home / ".agent-memory"

    def test_rendered_instructions_reference_memory_dir(self):
        mem = self.memory().as_posix()
        for tool, rel in self.TOOL_TARGETS.items():
            self.assertOk(self.deploy(tool, self.target(tool)))
            name = "CLAUDE.md" if tool == "claude-code" else "AGENTS.md"
            text = (self.target(tool) / name).read_text(encoding="utf-8")
            self.assertNotIn("{{MEMORY_", text, tool)
            self.assertIn(mem, text)
            if tool == "claude-code":
                self.assertIn(f"\n@{mem}/MEMORY.md\n", text)
            else:
                self.assertIn(f"**At session start, read `{mem}/MEMORY.md`**", text)

    def test_fresh_home_gets_seed_files(self):
        result = self.deploy("claude-code", self.target("claude-code"))
        self.assertOk(result)
        for name in ("MEMORY.md", "README.md", "settings.toml"):
            self.assertEqual((self.memory() / name).read_bytes(),
                             (deploy.MEMORY_SEED_DIR / name).read_bytes())
        self.assertEqual(result.stdout.count("seed    "), 3)

    def test_only_missing_seed_file_is_created(self):
        self.memory().mkdir()
        index = self.memory() / "MEMORY.md"
        index.write_bytes(b"mine\n")
        result = self.deploy("claude-code", self.target("claude-code"))
        self.assertOk(result)
        self.assertEqual(index.read_bytes(), b"mine\n")
        self.assertEqual((self.memory() / "README.md").read_bytes(),
                         (deploy.MEMORY_SEED_DIR / "README.md").read_bytes())
        self.assertEqual(result.stdout.count("seed    "), 2)

    def test_link_mode_seeds_real_files(self):
        self.assertOk(self.deploy("claude-code", self.target("claude-code"), "--link"))
        for name in ("MEMORY.md", "README.md"):
            path = self.memory() / name
            self.assertTrue(path.is_file() and not path.is_symlink(), name)

    def test_existing_memory_is_untouched_even_with_link(self):
        self.memory().mkdir()
        index = self.memory() / "MEMORY.md"
        entry = self.memory() / "likes-tabs.md"
        index.write_bytes(b"custom index\r\n- [T](likes-tabs.md) \xe2\x80\x94 h\n")
        entry.write_bytes(b"---\nname: x\n---\nbody\n")
        readme = self.memory() / "README.md"
        readme.write_bytes(b"my readme\n")
        (self.memory() / "settings.toml").write_bytes(b"max_parallel = 2\n")
        before = (index.read_bytes(), entry.read_bytes(), readme.read_bytes())
        for extra in ((), ("--link",)):
            for tool in self.TOOL_TARGETS:
                result = self.deploy(tool, self.target(tool), *extra)
                self.assertOk(result)
                self.assertIn("user-owned, untouched", result.stdout)
                self.assertFalse(index.is_symlink())
        self.assertEqual((index.read_bytes(), entry.read_bytes(), readme.read_bytes()), before)
        self.assertEqual(sorted(p.name for p in self.memory().iterdir()),
                         ["MEMORY.md", "README.md", "likes-tabs.md", "settings.toml"])
        for tool in self.TOOL_TARGETS:
            baks = self.target(tool) / ".deploy-backups"
            if baks.exists():
                self.assertFalse([p for p in baks.iterdir() if "MEMORY" in p.name or "likes" in p.name])

    def test_dry_run_creates_nothing(self):
        for tool in self.TOOL_TARGETS:
            self.assertOk(self.deploy(tool, self.target(tool), "--dry-run"))
        self.assertFalse(self.memory().exists())

    def test_git_hint_only_without_git_repo(self):
        result = self.deploy("claude-code", self.target("claude-code"))
        self.assertIn("private git repo", result.stdout)
        (self.memory() / ".git").mkdir()
        result = self.deploy("claude-code", self.target("claude-code"))
        self.assertNotIn("private git repo", result.stdout)
        self.assertEqual(sorted(p.name for p in self.memory().iterdir()),
                         [".git", "MEMORY.md", "README.md", "settings.toml"])

    def test_no_hook_still_seeds_memory(self):
        self.assertOk(self.deploy("codex", self.target("codex"), "--no-hook"))
        self.assertTrue((self.memory() / "MEMORY.md").exists())


class DeployedLinkTests(DeployCase):
    """Every file link in the deployed guidance must resolve where the model reads it."""

    MD_LINK = re.compile(r"\]\(([^)\s]+)\)")
    CODE_SPAN = re.compile(r"`[^`\n]*`")
    NOT_A_FILE = re.compile(r"^(#|[a-z][a-z0-9+.-]*://|mailto:)", re.IGNORECASE)

    def broken_links(self, files):
        broken = []
        for path in files:
            text = self.CODE_SPAN.sub("", path.read_text(encoding="utf-8"))
            for match in self.MD_LINK.finditer(text):
                link = match.group(1).split("#", 1)[0]
                if not link or self.NOT_A_FILE.match(match.group(1)):
                    continue
                if not (path.parent / link).exists():  # an absolute link ignores the parent
                    broken.append(f"{path}: {match.group(1)}")
        return broken

    def deployed_guidance(self, tool):
        target = self.home / deploy.TOOLS[tool].default_target.name
        self.assertOk(self.deploy(tool, target))
        files = [target / deploy.TOOLS[tool].instructions_file]
        for sub in ("guidelines", "protocols", "roles"):
            files += sorted((target / sub).rglob("*.md"))
        files += sorted(deploy.TOOLS[tool].skills_dir(target).rglob("*.md"))
        return files

    def test_claude_code_guidance_links_resolve(self):
        self.assertEqual(self.broken_links(self.deployed_guidance("claude-code")), [])

    def test_codex_guidance_links_resolve_after_inlining(self):
        self.assertEqual(self.broken_links(self.deployed_guidance("codex")), [])


class PreflightTests(DeployCase):
    def assertRejected(self, tool, filename, content, field, *args):
        target = self.home / ("." + tool)
        path = target / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        before = {p: p.read_bytes() if p.is_file() else None for p in self.home.rglob("*")}
        result = self.deploy(tool, target, *args)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Done", result.stdout)
        self.assertIn(path.name, result.stdout)
        self.assertIn(field, result.stdout)
        self.assertEqual(before, {p: p.read_bytes() if p.is_file() else None for p in self.home.rglob("*")})

    def test_bad_user_settings_never_touch_destinations(self):
        for key, value in (("max_parallel", "true"), ("max_parallel", "0"),
                           ("heavy_log_keep", "-1"), ("heavy_log_keep", "1.5"),
                           ("min_free_disk_gb", "nan"), ("min_free_disk_gb", "inf"),
                           ("min_free_disk_gb", "-1"), ("min_free_disk_gb", "false"),
                           ("models.codex", "5"), ("models.claude-code.reviewer", "true"),
                           ("models.codex.executor", '"x\\nmodel = bad"')):
            with self.subTest(key=key, value=value):
                self.assertRejected("codex", "../.agent-memory/settings.toml", f"{key} = {value}", key)

    def test_malformed_client_config_has_no_side_effects(self):
        for tool, filename, data, field in (
                ("claude-code", "settings.json", "[]", "object"),
                ("claude-code", "settings.json", '{"hooks":{"PreToolUse":[{}]}}', "PreToolUse"),
                ("claude-code", "settings.json", '{"disableAllHooks":"no"}', "disableAllHooks"),
                ("claude-code", "settings.json", '{"disableAllHooks":true}', "disableAllHooks"),
                ("claude-code", "settings.json", '{"permissions":{"deny":false}}', "permissions"),
                ("codex", "config.toml", "sandbox_workspace_write = 1", "sandbox_workspace_write"),
                ("codex", "config.toml", "sandbox_workspace_write.writable_roots=[true]", "writable_roots"),
                ("codex", "config.toml", "features.hooks=false", "hooks"),
                ("codex", "config.toml", "model = 1", "model"),
                ("codex", "config.toml", "model = ", "TOML")):
            with self.subTest(data=data):
                self.assertRejected(tool, filename, data, field)

    def test_bad_hook_file_and_required_sources(self):
        self.assertRejected("codex", "hooks.json", '{"hooks":false}', "hooks")
        with mock.patch.object(deploy, "AGENT_PROTOCOL", self.home / "missing.md"):
            worker = deploy.Deployer(deploy.TOOLS["codex"], self.home / "fresh", profile="openai",
                                     link=False, dry_run=False, hook=True)
            with self.assertRaisesRegex(ValueError, "missing.md"):
                worker.run()
            self.assertFalse(worker.target.exists())

    def test_invalid_role_fails_before_first_write(self):
        for source in ("missing", "---\nname: lead\n---\ntext", "---\nname: lead\nbroken\n---\ntext",
                       "---\nname: x\nname: lead\ndescription: bad\n---\ntext"):
            with self.assertRaisesRegex(ValueError, "lead.md"):
                deploy.split_frontmatter(source, "lead.md")
        worker = deploy.Deployer(deploy.TOOLS["claude-code"], self.home / ".claude", profile="claude",
                                 link=False, dry_run=False, hook=True)
        original = Path.read_text

        def bad_role(path, *args, **kwargs):
            if path.name == "reviewer.md":
                return "---\nname: reviewer\nbroken\n---\nbody"
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", bad_role), self.assertRaisesRegex(ValueError, "line 3"):
            worker.run()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_drive_root_and_derived_root_are_refused_in_dry_run(self):
        for path in (Path(self.home.anchor), Path(self.home.anchor) / "unsafe-target"):
            result = self.deploy("codex", path, "--dry-run")
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Done", result.stdout)

    def test_modified_managed_agent_is_not_overwritten(self):
        target = self.home / ".codex"
        self.assertOk(self.deploy("codex", target))
        path = target / "agents" / "reviewer.toml"
        original = path.read_text("utf-8")
        for changed in (original.replace("gpt-6-luna", "custom"), 'model_reasoning_effort = "high"\n' + original):
            path.write_text(changed, encoding="utf-8")
            result = self.deploy("codex", target)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertEqual(path.read_text("utf-8"), changed)

    def test_duplicate_managed_hooks_are_repaired_and_other_hooks_preserved(self):
        target = self.home / ".claude"
        self.assertOk(self.deploy("claude-code", target))
        path = target / "settings.json"
        settings = json.loads(path.read_text())
        for groups in settings["hooks"].values():
            groups.extend(groups[:])
        other = {"hooks": [{"type": "command", "command": '"python" "other/guard.py" hook'}]}
        settings["hooks"]["PreToolUse"].append(other)
        settings["permissions"] = {"allow": ["Read(src/**)"]}
        settings["effortLevel"] = "high"
        path.write_text(json.dumps(settings))
        self.assertOk(self.deploy("claude-code", target))
        result = json.loads(path.read_text())
        self.assertEqual(result["permissions"], settings["permissions"])
        self.assertEqual(result["effortLevel"], "high")
        self.assertIn(other, result["hooks"]["PreToolUse"])
        expected = dict.fromkeys(deploy.WATCHDOG_EVENTS["claude-code"], 1)
        expected.update(PreToolUse=4, PostToolUse=2, SessionStart=2)
        self.assertEqual({name: len(groups) for name, groups in result["hooks"].items()}, expected)

    def test_custom_agents_models_effort_and_hooks_survive_twice(self):
        target = self.home / ".codex"
        agents = target / "agents"
        agents.mkdir(parents=True)
        custom = 'model = "local"\nmodel_reasoning_effort = "high"\n'
        for name in ("senior", "mid", "junior", "senior-high"):
            (agents / f"{name}.toml").write_text(custom)
        (target / "config.toml").write_text(custom + '[mcp_servers.code-review-graph]\ncommand="keep"\n')
        original = {"hooks": [{"type": "command", "command": "custom"}]}
        (target / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [original]}}))
        for _ in range(2):
            self.assertOk(self.deploy("codex", target))
            self.assertTrue((target / "config.toml").read_text().startswith(custom))
            self.assertIn("code-review-graph", (target / "config.toml").read_text())
            hooks = json.loads((target / "hooks.json").read_text())["hooks"]["PreToolUse"]
            self.assertIn(original, hooks)
            self.assertEqual(len(hooks), 3)
            for name in ("senior", "mid", "junior", "senior-high"):
                self.assertEqual((agents / f"{name}.toml").read_text(), custom)

    def test_rendered_operations_are_client_specific(self):
        for name in ("claude-code", "codex"):
            tool = deploy.TOOLS[name]
            target = self.home / name
            self.assertOk(self.deploy(name, target))
            lead = (target / tool.instructions_file).read_text("utf-8")
            role = (target / "agents" / ("executor" + tool.agent_ext)).read_text("utf-8")
            self.assertIn("External content", lead)
            for text in (lead, role):
                self.assertNotIn("{{QUEUE}}", text)
                self.assertNotIn("{{CLIENT}}", text)
                self.assertEqual("PreToolUse hook wraps" in text, name == "claude-code")
                self.assertEqual("heavy.py" in text, name == "codex")
            self.assertEqual("SendMessage" in lead, name == "claude-code")
            self.assertEqual("spawn_agent" in lead, name == "codex")
            self.assertEqual("session_cost.py" in lead, name == "claude-code")


class ArgumentTests(DeployCase):
    def test_unknown_profile_is_rejected(self):
        result = self.deploy("claude-code", self.home / ".claude", "--profile", "nope")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unknown profile", result.stdout)

    def test_refuses_to_deploy_into_repo(self):
        result = self.deploy("claude-code", REPO / "sub")
        self.assertEqual(result.returncode, 1)

    def test_max_parallel_below_one_is_rejected(self):
        result = self.deploy("claude-code", self.home / ".claude", "--max-parallel", "0")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--max-parallel must be at least 1", result.stdout)


class ResolveSettingsTests(unittest.TestCase):
    PROFILE = {"max_parallel": 1, "models": {"lead": "p-lead", "executor": "p-exec",
                                             "specialist": "p-spec"}}

    def test_profile_only(self):
        settings = deploy.resolve_settings("claude-code", self.PROFILE, {}, None)
        self.assertEqual(settings.max_parallel, 1)
        self.assertEqual(settings.models["reviewer"], "p-spec")
        self.assertFalse(settings.lead_chosen)

    def test_user_settings_per_tool_and_flag_precedence(self):
        user = {"max_parallel": 3, "models": {"claude-code": {"lead": "u-lead", "e2e": "u-e2e"},
                                              "codex": {"executor": "codex-only"}}}
        settings = deploy.resolve_settings("claude-code", self.PROFILE, user, 2)
        self.assertEqual(settings.max_parallel, 2)
        self.assertEqual(settings.models["lead"], "u-lead")
        self.assertEqual(settings.models["executor"], "p-exec")  # codex entry ignored
        self.assertEqual(settings.models["e2e"], "u-e2e")
        self.assertEqual(settings.models["tester"], "p-spec")
        self.assertTrue(settings.lead_chosen)

    def test_inputs_are_not_mutated(self):
        profile = json.loads(json.dumps(self.PROFILE))
        deploy.resolve_settings("claude-code", profile, {}, None)
        self.assertEqual(profile, self.PROFILE)

    def test_default_when_nothing_sets_max_parallel(self):
        settings = deploy.resolve_settings("claude-code", {"models": {}}, {}, None)
        self.assertEqual(settings.max_parallel, deploy.DEFAULT_MAX_PARALLEL)


class MergeHookTests(unittest.TestCase):
    def test_does_not_mutate_input_and_refreshes_existing_command(self):
        original = {"hooks": {"PreToolUse": [
            {"matcher": "Bash|PowerShell", "hooks": [{"type": "command", "command": '"old" "x/heavy.py" hook'}]}]}}
        snapshot = json.dumps(original)
        merged = deploy.merge_hook(original, '"new" "x/heavy.py" hook')
        self.assertEqual(json.dumps(original), snapshot)
        self.assertEqual(merged["hooks"]["PreToolUse"][0]["hooks"][0]["command"], '"new" "x/heavy.py" hook')
        self.assertEqual(len(merged["hooks"]["PreToolUse"]), 1)


if __name__ == "__main__":
    unittest.main()
