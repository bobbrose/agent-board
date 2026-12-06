"""Tests for board-context.py, the SessionStart / UserPromptSubmit hook."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_scripts import GIT_ENV, SESSION_END, SCRIPTS, Repo

CONTEXT = SCRIPTS / "board-context.py"


class ContextHookTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self._tmp.name)
        self.env = {**GIT_ENV, "CLAUDE_PLUGIN_DATA": str(Path(self._tmp.name) / "data")}

    def tearDown(self):
        self._tmp.cleanup()

    def hook(self, script, event, cwd=None, **fields):
        payload = {"hook_event_name": event, "session_id": "s1", "cwd": str(cwd or self.repo.root),
                   **fields}
        out = subprocess.run([sys.executable, "-I", str(script)], input=json.dumps(payload),
                             env=self.env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        if not out.stdout.strip():
            return None
        return json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]

    def board_rows(self):
        text = (self.repo.root / ".agents" / "board.md").read_text()
        return [l for l in text.splitlines() if "sid:s1" in l]

    def test_silent_outside_board_repos(self):
        self.assertIsNone(self.hook(CONTEXT, "SessionStart", source="startup"))
        self.assertIsNone(self.hook(CONTEXT, "UserPromptSubmit", session_title="x"))
        with tempfile.TemporaryDirectory() as not_git:
            self.assertIsNone(self.hook(CONTEXT, "SessionStart", cwd=not_git, source="startup"))

    def test_settings_section_creates_board(self):
        (self.repo.root / "CLAUDE.md").write_text("## Agent coordination settings\n")
        text = self.hook(CONTEXT, "SessionStart", source="startup")
        self.assertIn("just created", text)
        self.assertTrue((self.repo.root / ".agents" / "board.md").exists())

    def test_zero_setup_primary_then_second_session(self):
        # Bob's run: no setup, /rename primary-homepage, then a message.
        self.assertIsNone(self.hook(CONTEXT, "SessionStart", source="startup"))
        text = self.hook(CONTEXT, "UserPromptSubmit", session_title="primary-homepage")
        board = self.repo.root / ".agents" / "board.md"
        self.assertIn(f"just created at {board.resolve()}", text)  # macOS: /var is /private/var
        self.assertIn("Becoming primary", text)
        self.assertIn("## Up for grabs", board.read_text())
        self.assertEqual(self.board_rows()[0].split("<!--")[0], "| primary-homepage ")
        # The board's folder keeps itself out of git.
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"],
                                cwd=self.repo.root, capture_output=True, text=True).stdout
        self.assertEqual(status.strip(), "")
        # A second session started before the board existed checks in at its first prompt.
        payload = {"hook_event_name": "UserPromptSubmit", "session_id": "s2",
                   "session_title": "new-homepage", "cwd": str(self.repo.root)}
        out = subprocess.run([sys.executable, "-I", str(CONTEXT)], input=json.dumps(payload),
                             env=self.env, capture_output=True, text=True)
        self.assertIn("placeholder row", out.stdout)
        self.assertIn("| new-homepage <!-- sid:s2 -->", board.read_text())
        self.assertNotIn("just created", out.stdout)

    def test_other_names_never_create_a_board(self):
        self.hook(CONTEXT, "SessionStart", source="startup", session_title="bug-fix")
        self.hook(CONTEXT, "UserPromptSubmit", session_title="webpage-changes")
        self.assertFalse((self.repo.root / ".agents").exists())

    def test_start_adds_one_placeholder_row(self):
        self.repo.board()
        text = self.hook(CONTEXT, "SessionStart", source="startup")
        self.assertIn(str((self.repo.root / ".agents" / "board.md").resolve()), text)
        self.assertIn("placeholder row", text)
        self.hook(CONTEXT, "SessionStart", source="resume")
        rows = self.board_rows()
        self.assertEqual(len(rows), 1, rows)
        self.assertTrue(rows[0].startswith("| unnamed <!-- sid:s1 --> | Claude Code | just started"))
        self.assertIn("main checkout · main", rows[0])

    def test_rename_updates_row_on_next_prompt(self):
        self.repo.board()
        self.hook(CONTEXT, "SessionStart", source="startup")
        self.assertIsNone(self.hook(CONTEXT, "UserPromptSubmit"))  # no name yet, nothing new
        text = self.hook(CONTEXT, "UserPromptSubmit", session_title="webpage-changes")
        self.assertIn("renamed this session", text)
        self.assertTrue(self.board_rows()[0].startswith("| webpage-changes <!-- sid:s1 -->"))
        self.assertIsNone(self.hook(CONTEXT, "UserPromptSubmit", session_title="webpage-changes"))
        text = self.hook(CONTEXT, "UserPromptSubmit", session_title="primary-homepage")
        self.assertIn("Becoming primary", text)

    def test_plugin_loaded_mid_session(self):
        self.repo.board()
        text = self.hook(CONTEXT, "UserPromptSubmit", session_title="primary-homepage")
        self.assertIn("Becoming primary", text)
        self.assertTrue(self.board_rows()[0].startswith("| primary-homepage <!-- sid:s1 -->"))

    def test_untouched_placeholder_leaves_no_note(self):
        board = self.repo.board()
        self.hook(CONTEXT, "SessionStart", source="startup")
        self.hook(SESSION_END, "SessionEnd", reason="exit")
        text = board.read_text()
        self.assertNotIn("sid:s1", text)
        self.assertNotIn("SessionEnd hook", text)
        self.assertEqual(list((Path(self._tmp.name) / "data" / "session-titles").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
