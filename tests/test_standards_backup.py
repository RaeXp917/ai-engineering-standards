"""Allowlist and sanitization boundary tests without accessing real user settings."""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("standards_backup", REPO / "tools/backup_standards.py")
backup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(backup)


class BackupSafetyTests(unittest.TestCase):
    def test_settings_export_drops_authentication_env_hooks_and_permissions(self):
        original = {"attribution": False, "apiKeyHelper": "example-helper", "env": {"TOKEN": "synthetic"},
                    "hooks": {}, "permissions": {}, "model": "keep-local"}
        self.assertEqual(backup.sanitized_settings(original), {"attribution": False})
        self.assertIn("env", original)

    def test_backup_refuses_to_claim_disabled_attribution_when_unset(self):
        for settings in ({}, {"attribution": True}, {"attribution": {"pr": ""}}):
            with self.subTest(settings=settings):
                with self.assertRaises(ValueError):
                    backup.sanitized_settings(settings)

    def test_source_inventory_excludes_private_untracked_state_and_generated_output(self):
        with tempfile.TemporaryDirectory(prefix="standards-backup-fixture-") as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "--quiet", str(root)], check=True, capture_output=True)
            fixtures = ("README.md", "core/rules.md", "tools/backup.py", "docs/restore.md",
                        "auth.json", ".env", "private-project/main.py", ".output/report.json",
                        "core/__pycache__/rules.pyc", "core/.env.local")
            for name in fixtures:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("synthetic fixture", encoding="utf-8")
            selected = {p.as_posix() for p in backup.source_inventory(root)}
            self.assertEqual(selected, {"README.md", "core/rules.md", "tools/backup.py", "docs/restore.md"})


if __name__ == "__main__":
    unittest.main()
