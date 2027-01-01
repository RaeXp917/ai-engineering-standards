"""Tests for core/bin/text_integrity.py. Run: python -m unittest tests.test_text_integrity -v"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "core" / "bin" / "text_integrity.py"
sys.path.insert(0, str(SCRIPT.parent))
import text_integrity  # noqa: E402

GREEK = "Επαναφορά υπόλοιπων οπτικών αλλαγών «ύ» ρώ — naïve café São … “x” № ✓\n"
# GREEK as a cp1252 stdin decoded it (surrogateescape bytes written as U+FFFD downstream).
CORRUPTED = GREEK.encode("utf-8").decode("cp1252", "replace")
TIMEOUT = 30


@unittest.skipUnless(shutil.which("git"), "git not installed")
class TextIntegrityRepoTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="text-integrity-test-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        self._git("init", "-q")
        self._git("config", "user.email", "test@example.invalid")
        self._git("config", "user.name", "Test")
        self._git("config", "core.autocrlf", "false")
        self._write("docs/plan.md", GREEK.encode("utf-8"))
        self._write("src/Main.kt", b"// \xce\x95 ok\nfun main() {}\n")
        self._write("res/strings.xml", "<s>Αποστολή</s>\n".encode("utf-8"))
        self._write("legacy/latin1.properties", "caf\u00e9\n".encode("latin-1"))
        self._write("old/broken.md", ("old " + CORRUPTED).encode("utf-8"))
        self._write("bin/logo.png", b"\x89PNG\r\n\x1a\n\x00\x00\xff\xfe")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "base")

    def _git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, timeout=TIMEOUT)

    def _write(self, rel, data):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def _cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo,
                              capture_output=True, timeout=TIMEOUT)

    def _findings(self):
        return [str(f) for f in text_integrity.run(self.repo, "HEAD", None)]

    def test_valid_unicode_edits_in_every_file_type_are_clean(self):
        self._write("docs/plan.md", (GREEK + "Νέα γραμμή — ‘ok’\n").encode("utf-8"))
        self._write("src/Main.kt", "// Σχόλιο «ύ»\nfun main() {}\n".encode("utf-8"))
        self._write("res/new.json", '{"title": "Ρυθμίσεις"}\n'.encode("utf-8"))
        self.assertEqual(self._findings(), [])
        proc = self._cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_mojibake_and_lost_characters_are_reported_with_lines(self):
        self._write("docs/plan.md", (GREEK + CORRUPTED).encode("utf-8"))
        findings = self._findings()
        self.assertIn("docs/plan.md: new U+FFFD replacement characters, line 2", findings)
        self.assertIn("docs/plan.md: new mojibake (UTF-8 read as cp1252/Latin-1), line 2", findings)

    def test_every_text_type_is_checked_not_only_markdown(self):
        self._write("src/Main.kt", ("// " + CORRUPTED).encode("utf-8"))
        self._write("res/strings.xml", "<s>Αποστολή</s>\n".encode("utf-8").decode("cp1252").encode("utf-8"))
        self._write("untracked.gradle.kts", ("// " + CORRUPTED).encode("utf-8"))
        paths = {f.split(":")[0] for f in self._findings()}
        self.assertEqual(paths, {"src/Main.kt", "res/strings.xml", "untracked.gradle.kts"})

    def test_invalid_utf8_is_reported_but_legacy_encodings_are_not_blamed(self):
        self._write("src/Main.kt", b"// \xce\n")
        self._write("legacy/latin1.properties", "caf\u00e9 bar\n".encode("latin-1"))
        self.assertEqual(self._findings(), ["src/Main.kt: invalid UTF-8 at line 1 (byte 0xce)"])

    def test_pre_existing_damage_and_binaries_are_not_reported(self):
        self._write("old/broken.md", ("old " + CORRUPTED + "new line\n").encode("utf-8"))
        self._write("bin/logo.png", b"\x89PNG\r\n\x1a\n\x00\x00\xff\xfe\xfd")
        self.assertEqual(self._findings(), [])

    def test_bom_and_newly_mixed_line_endings_are_reported(self):
        self._write("docs/plan.md", b"\xef\xbb\xbf" + GREEK.encode("utf-8"))
        self._write("src/Main.kt", b"// a\r\nfun main() {}\n")
        self.assertEqual(sorted(self._findings()),
                         ["docs/plan.md: byte-order mark added", "src/Main.kt: mixed CRLF and LF line endings"])

    def test_cli_reports_without_rewriting_files(self):
        damaged = ("x " + CORRUPTED).encode("utf-8")
        self._write("docs/plan.md", damaged)
        proc = self._cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("docs/plan.md: new mojibake", proc.stdout.decode("utf-8"))
        self.assertEqual((self.repo / "docs/plan.md").read_bytes(), damaged)

    def test_explicit_paths_limit_the_check(self):
        self._write("docs/plan.md", CORRUPTED.encode("utf-8"))
        self._write("src/Main.kt", ("// " + CORRUPTED).encode("utf-8"))
        proc = self._cli("src/Main.kt")
        out = proc.stdout.decode("utf-8")
        self.assertIn("src/Main.kt", out)
        self.assertNotIn("docs/plan.md", out)


class MojibakeDetectionTests(unittest.TestCase):
    def test_accented_and_greek_text_is_not_mojibake(self):
        for text in ("naïve café São Ñandú", "Ελληνικά «ύ» ρώ ΐ ΰ", "— … “x” ‘y’ € ™ № ✓",
                     "×÷ ±", "Ãrvore"):
            with self.subTest(text=text):
                self.assertEqual(text_integrity.mojibake_lines(text), [])

    def test_utf8_read_as_cp1252_or_latin1_is_mojibake(self):
        for original in ("Ε", "ά", "—", "é", "€", "Ж", "✓"):
            for codec in ("cp1252", "latin-1"):
                shown = original.encode("utf-8").decode(codec, "ignore")
                if not shown or len(shown) < 2:
                    continue
                with self.subTest(original=original, codec=codec):
                    self.assertEqual(text_integrity.mojibake_lines(f"x {shown} y"), [1])


if __name__ == "__main__":
    unittest.main()
