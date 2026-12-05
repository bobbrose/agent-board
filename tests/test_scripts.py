"""Tests for the agent-board scripts. Run: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins/agent-board/skills/agent-board/scripts"
OVERLAPS = SCRIPTS / "board-overlaps.py"
SESSION_END = SCRIPTS / "board-session-end.py"
DEMO = SCRIPTS / "board-demo.py"

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}

BOARD = textwrap.dedent("""\
    # Board

    ## Sessions

    | Session | Agent | On | Worktree / branch | IDs claimed | Tests |
    |---|---|---|---|---|---|
    {sessions}

    ## Work

    | Item (issue, card, ticket) | Owner | Areas | State |
    |---|---|---|---|
    {work}

    ## Notes

    ## Up for grabs

    ## Messages
    """)


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True)


class Repo:
    """A scratch repository with a main checkout and optional worktrees."""

    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.root = self.tmp / "repo"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "alpha.txt").write_text("a\n")
        (self.root / "beta.txt").write_text("b\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "init")

    def worktree(self, branch):
        path = self.tmp / f"repo-{branch}"
        git(self.root, "worktree", "add", "-q", str(path), "-b", branch)
        return path

    def board(self, sessions="", work=""):
        (self.root / ".agents").mkdir(exist_ok=True)
        path = self.root / ".agents" / "board.md"
        path.write_text(BOARD.format(sessions=sessions, work=work))
        return path

    def overlaps(self, *args):
        return subprocess.run([sys.executable, "-I", str(OVERLAPS), *args], cwd=self.root,
                              env=GIT_ENV, capture_output=True, text=True)


class OverlapsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_overlaps(self):
        self.repo.board()
        a = self.repo.worktree("a")
        (a / "alpha.txt").write_text("changed\n")
        out = self.repo.overlaps()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("No overlaps", out.stdout)

    def test_unstaged_edit_vs_committed_edit(self):
        # The first porcelain line starts with a space (" M alpha.txt"); it must keep its name.
        a, b = self.repo.worktree("a"), self.repo.worktree("b")
        (a / "alpha.txt").write_text("unstaged\n")
        (b / "alpha.txt").write_text("committed\n")
        git(b, "commit", "-qam", "b")
        out = self.repo.overlaps()
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("SAME FILE  alpha.txt", out.stdout)

    def test_untracked_and_renamed_files(self):
        a, b = self.repo.worktree("a"), self.repo.worktree("b")
        (a / "new file.txt").write_text("x\n")
        (b / "new file.txt").write_text("y\n")
        git(a, "mv", "beta.txt", "gamma.txt")
        (b / "gamma.txt").write_text("z\n")
        out = self.repo.overlaps()
        self.assertIn("SAME FILE  new file.txt", out.stdout)
        self.assertIn("SAME FILE  gamma.txt", out.stdout)

    def test_ignore_glob(self):
        a, b = self.repo.worktree("a"), self.repo.worktree("b")
        (a / "alpha.txt").write_text("1\n")
        (b / "alpha.txt").write_text("2\n")
        out = self.repo.overlaps("--ignore", "alpha.*")
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_formatted_names_are_one_owner(self):
        self.repo.board(
            sessions="\n".join([
                "| `primary` (primary-x) <!-- sid:p1 --> | Claude | integrating #40 | main | | |",
                "| scan-limits <!-- sid:abc --> | Claude | #40 scan limits | a | | |",
                "| **Bug-Check** | Codex | #41 | b | | |",
            ]),
            work="\n".join([
                "| #40 scan limits | `scan-limits` | apps/ | in progress |",
                "| #41 bug | bug-check | apps/ | in progress |",
            ]),
        )
        out = self.repo.overlaps()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_two_owners_of_one_item(self):
        self.repo.board(
            sessions="| other <!-- sid:o --> | Codex | Trello #40 too | b | | |",
            work="| Trello #40 scan limits | `scan-limits` | apps/ | in progress |",
        )
        out = self.repo.overlaps()
        self.assertEqual(out.returncode, 1)
        self.assertIn("SAME ITEM  Trello #40: claimed by other, scan-limits", out.stdout)

    def test_custom_ref(self):
        self.repo.board(
            sessions="| one | Claude | T-12 | a | | |\n| two | Codex | T-12 | b | | |",
        )
        self.assertEqual(self.repo.overlaps().returncode, 0)
        out = self.repo.overlaps("--ref", r"T-\d+")
        self.assertIn("SAME ITEM  T-12: claimed by one, two", out.stdout)


class SessionEndTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_hook(self, payload, cwd=None):
        return subprocess.run([sys.executable, "-I", str(SESSION_END)], input=payload,
                              cwd=cwd or self.repo.root, env=GIT_ENV, capture_output=True, text=True)

    def test_removes_row_and_notes_it(self):
        board = self.repo.board(sessions="\n".join([
            "| scan-limits <!-- sid:abc --> | Claude | #40 | a | | |",
            "| other <!-- sid:xyz --> | Claude | #41 | b | | |",
        ]))
        wt = self.repo.worktree("a")
        out = self.run_hook(json.dumps({"session_id": "abc", "reason": "exit", "cwd": str(wt)}))
        self.assertEqual(out.returncode, 0, out.stderr)
        text = board.read_text()
        self.assertNotIn("sid:abc", text)
        self.assertIn("sid:xyz", text)
        notes = text.split("## Notes", 1)[1].split("## Up for grabs", 1)[0]
        self.assertIn("SessionEnd hook (exit)", notes)
        self.assertIn("scan-limits", notes)

    def test_unknown_session_leaves_board_alone(self):
        board = self.repo.board(sessions="| other <!-- sid:xyz --> | Claude | #41 | b | | |")
        before = board.read_text()
        out = self.run_hook(json.dumps({"session_id": "abc", "cwd": str(self.repo.root)}))
        self.assertEqual(out.returncode, 0)
        self.assertEqual(board.read_text(), before)

    def test_never_fails(self):
        for payload in ("", "not json", json.dumps({"session_id": "abc", "cwd": "/nonexistent"})):
            self.assertEqual(self.run_hook(payload).returncode, 0, payload)


class DemoTest(unittest.TestCase):
    def test_demo_catches_both_clashes_and_leaves_a_clean_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sandbox"
            out = subprocess.run([sys.executable, "-I", str(DEMO), str(root)], env=GIT_ENV,
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("SAME ITEM  #1: claimed by feature-a, feature-b", out.stdout)
            self.assertIn("SAME FILE  app/greet.py", out.stdout)
            board = (root / ".agents" / "board.md").read_text()
            self.assertIn("- #1 Add a `farewell(name)` function", board)
            self.assertNotIn("feature-a", board)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["sandbox"])
            for name in ("CLAUDE.md", "AGENTS.md"):
                self.assertIn("primary-demo", (root / name).read_text())
            # A second run refuses to overwrite the sandbox.
            again = subprocess.run([sys.executable, "-I", str(DEMO), str(root)], env=GIT_ENV,
                                   capture_output=True, text=True)
            self.assertEqual(again.returncode, 1)


if __name__ == "__main__":
    unittest.main()
