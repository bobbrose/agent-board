"""Tests for the pre-announcement fixes (#7, #8, #9). Run: python3 -m unittest discover -s tests"""
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_scripts import GIT_ENV, OVERLAPS, SESSION_END, Repo, git


def load_hook_module():
    spec = importlib.util.spec_from_file_location("board_session_end", SESSION_END)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HookTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def end(self, sid):
        payload = json.dumps({"session_id": sid, "reason": "exit", "cwd": str(self.repo.root)})
        out = subprocess.run([sys.executable, "-I", str(SESSION_END)], input=payload,
                             env=GIT_ENV, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX file modes")
    def test_keeps_board_mode(self):
        board = self.repo.board(sessions="| a <!-- sid:a --> | Claude | #1 | main | | | |")
        board.chmod(0o664)
        self.end("a")
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), 0o664)

    def test_notes_form_one_list_newest_first(self):
        board = self.repo.board(sessions="\n".join([
            "| a <!-- sid:a --> | Claude | #1 | main | | | |",
            "| b <!-- sid:b --> | Claude | #2 | main | | | |",
        ]))
        self.end("a")
        self.end("b")
        notes = board.read_text().split("## Notes\n", 1)[1].split("## Up for grabs", 1)[0]
        lines = notes.strip("\n").split("\n")
        self.assertEqual(len(lines), 2, notes)
        self.assertIn("Row was: | b", lines[0])
        self.assertIn("Row was: | a", lines[1])
        self.assertTrue(notes.startswith("\n") and notes.endswith("\n\n"), repr(notes))

    def test_runs_without_fcntl(self):
        saved = sys.modules.get("fcntl")
        sys.modules["fcntl"] = None  # import fcntl now raises ImportError, as on Windows
        try:
            module = load_hook_module()
            with tempfile.TemporaryFile("w") as f:
                module.lock(f)  # falls back to msvcrt or no lock; must not raise
        finally:
            if saved is None:
                del sys.modules["fcntl"]
            else:
                sys.modules["fcntl"] = saved


class OverlapBlindSpotsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_overlaps(self, cwd):
        return subprocess.run([sys.executable, "-I", str(OVERLAPS)], cwd=cwd, env=GIT_ENV,
                              capture_output=True, text=True)

    def test_master_repo_without_origin(self):
        root = self.tmp / "repo"
        root.mkdir()
        git(root, "init", "-q", "-b", "master")
        (root / "alpha.txt").write_text("a\n")
        git(root, "add", ".")
        git(root, "commit", "-qm", "init")
        # An uncommitted edit in the master checkout is not a worktree's change.
        (root / "alpha.txt").write_text("integrating\n")
        wt = self.tmp / "repo-a"
        git(root, "worktree", "add", "-q", str(wt), "-b", "a")
        (wt / "alpha.txt").write_text("worktree\n")
        out = self.run_overlaps(root)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_detached_worktree_is_checked(self):
        repo = Repo(self._tmp.name)
        a = repo.worktree("a")
        detached = self.tmp / "repo-detached"
        git(repo.root, "worktree", "add", "-q", "--detach", str(detached))
        (a / "alpha.txt").write_text("1\n")
        (detached / "alpha.txt").write_text("2\n")
        out = repo.overlaps()
        self.assertIn("SAME FILE  alpha.txt", out.stdout)
        self.assertIn("detached (repo-detached)", out.stdout)


if __name__ == "__main__":
    unittest.main()
