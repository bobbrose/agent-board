#!/usr/bin/env python3
"""Try the agent board in a throwaway repository.

Part 1 (about ten seconds, no agents): builds a scratch repository with a board, lets two
pretend sessions claim the same issue and edit the same file in two worktrees, and runs the
overlap check so you can see both clashes caught.

Part 2 (a few minutes, real sessions): resets the board to a clean one with three items up
for grabs and prints the steps for a short tour with a primary and two sessions.

Usage:
  board-demo.py [DIR]     DIR defaults to agent-board-demo in the system temp folder.

Nothing outside DIR (and its two sibling worktrees, removed again) is touched. Delete DIR
when you're done.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
OVERLAPS = HERE / "board-overlaps.py"

GIT_ID = ["-c", "user.name=agent-board demo", "-c", "user.email=demo@example.invalid"]


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *GIT_ID, *args], cwd=cwd, check=True, capture_output=True, text=True)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")


def say(text: str = "") -> None:
    print(textwrap.dedent(text).strip("\n"))


def heading(text: str) -> None:
    print(f"\n=== {text} ===\n")


SETTINGS = """
    ## Agent coordination settings

    Several agent sessions work in this repo at once. Claude Code: use the `agent-board` skill at
    startup. Other agents: read and follow `{skill}` at startup. The coordinator's board name is
    `primary`; its row names the session to message.

    - Primary's session name: `primary-demo`
    - Board: `.agents/board.md` in this checkout
    - Worktrees: `../agent-board-demo-<issue>`
    - Issue tracker: none; the items are on the board's Up for grabs list
    - Approves behaviour changes: the user, in the conversation
    - Board check interval (primary): when the user says "check the board"
    """

CLASH_BOARD = """
    # Board

    ## Sessions

    | Session | Agent | On | Worktree / branch | IDs claimed | Tests |
    |---|---|---|---|---|---|
    | feature-a | Claude Code | #1 farewell function, app/greet.py | {wt1} · issue-1 | | |
    | feature-b | Codex | #1 goodbye message, app/greet.py | {wt2} · goodbye | | |

    ## Work

    | Item (issue, card, ticket) | Owner | Areas | State |
    |---|---|---|---|
    | #1 farewell function | feature-a | app/greet.py | in progress |

    ## Notes

    ## Up for grabs

    ## Messages
    """

CLEAN_BOARD = """
    # Board

    Shared by every session and worktree; see the `agent-board` skill.
    Change only your own line, or the one item you mean, in place.

    ## Sessions

    | Session | Agent | On | Worktree / branch | IDs claimed | Tests |
    |---|---|---|---|---|---|

    **Checking in:** every active session adds its own row here with: board name (`primary` for the
    coordinator, with its session name), tool, task, files or areas, checkout/branch, IDs claimed and
    tests. Read Notes and Messages first.

    ## Work

    One line per piece of work, one owner each. Add yours before you start; see "Claim before you
    start" in the skill. The primary removes a line once its work is merged.

    | Item (issue, card, ticket) | Owner | Areas | State |
    |---|---|---|---|

    ## Notes

    ## Up for grabs

    - #1 Add a `farewell(name)` function to app/greet.py
    - #2 Add a 10% tax line to `total()` in app/billing.py
    - #3 Rename `greet()` to `hello()` (held: a behaviour change, needs the user's OK)

    ## Messages
    """


def build_repo(root: Path) -> None:
    git(root, "init", "-q", "-b", "main")
    write(root / ".gitignore", ".agents/\n")
    write(root / "app" / "greet.py", '''
        def greet(name):
            return f"Hello, {name}!"
        ''')
    write(root / "app" / "billing.py", '''
        def total(prices):
            return sum(prices)
        ''')
    write(root / "README.md", "# Agent board demo\n\nA throwaway repository for trying the agent board.\n")
    settings = textwrap.dedent(SETTINGS).format(skill=SKILL_DIR / "SKILL.md")
    for name in ("CLAUDE.md", "AGENTS.md"):
        write(root / name, "# Demo project\n" + settings)
    git(root, "add", ".")
    git(root, "commit", "-qm", "Demo project")


def part_one(root: Path) -> None:
    heading("Part 1: two sessions collide, and the overlap check catches it")
    wt1 = root.parent / f"{root.name}-1"
    wt2 = root.parent / f"{root.name}-goodbye"
    git(root, "worktree", "add", "-q", str(wt1), "-b", "issue-1")
    git(root, "worktree", "add", "-q", str(wt2), "-b", "goodbye")
    write(root / ".agents" / "board.md", CLASH_BOARD.format(wt1=wt1.name, wt2=wt2.name))

    # feature-a commits its change; feature-b's edit to the same file is not committed yet.
    with open(wt1 / "app" / "greet.py", "a", encoding="utf-8") as f:
        f.write('\n\ndef farewell(name):\n    return f"Goodbye, {name}!"\n')
    git(wt1, "commit", "-qam", "#1 farewell()")
    with open(wt2 / "app" / "greet.py", "a", encoding="utf-8") as f:
        f.write('\n\ndef goodbye(name):\n    return f"Bye, {name}."\n')

    say(f"""
        Scratch repository: {root}

        Two pretend sessions are working there:
          feature-a (Claude Code) claimed #1 on the board's Work list, then built farewell()
                    in worktree {wt1.name} and committed it.
          feature-b (Codex) missed the claim and is writing goodbye() for the same issue in
                    worktree {wt2.name}, not committed yet.

        The primary runs the overlap check on every board check:

        $ board-overlaps.py
        """)
    out = subprocess.run([sys.executable, str(OVERLAPS)], cwd=root, capture_output=True, text=True)
    print(textwrap.indent(out.stdout.strip() or out.stderr.strip(), "  "))
    print()
    say(f"""
        It found both problems (exit status {out.returncode}): issue #1 has two owners, and
        app/greet.py is changing in two worktrees. With a real primary, the second "starting #1"
        line would have been stopped before any code was written, and this check catches the
        rest.
        """)

    for wt, branch in ((wt1, "issue-1"), (wt2, "goodbye")):
        git(root, "worktree", "remove", "--force", str(wt))
        git(root, "branch", "-q", "-D", branch)


def part_two(root: Path) -> None:
    write(root / ".agents" / "board.md", CLEAN_BOARD)
    heading("Part 2: try it with real sessions")
    say(f"""
        The board is reset: no sessions, and three items up for grabs. Open three terminals in

          cd {root}

        1. Terminal 1, the primary:
             claude
             /rename primary-demo
             > You're the primary for this project. Read the board and take the role.
           It checks nobody else holds the role and adds the `primary` row.

        2. Terminal 2, a worker:
             claude
             /rename feature-a
             > Take the top item from Up for grabs.
           It moves #1 to the Work list under its name, adds its row, and tells the primary
           "starting #1".

        3. Terminal 3, a second worker (Claude Code, or Codex: it reads AGENTS.md):
             claude
             /rename feature-b
             > Add a farewell function to app/greet.py.
           It finds #1 already claimed by feature-a, doesn't start, and asks the primary.
           Then try "> Take the top item from Up for grabs." It takes #2, now at the top.

        4. Back in terminal 1:
             > check the board
           The primary answers the "starting" lines, reports the near-duplicate to you, and
           runs the overlap check.

        5. In terminal 2, type /exit. The SessionEnd hook moves feature-a's row into Notes
           for the primary to check.

        Watch the board change as you go:  cat {root / '.agents' / 'board.md'}
        When you're done:                  rm -rf {root}
        """)


def main(argv: list[str]) -> int:
    if len(argv) > 1 or (argv and argv[0] in ("-h", "--help")):
        print(__doc__)
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    root = Path(argv[0]) if argv else Path(tempfile.gettempdir()) / "agent-board-demo"
    root = root.expanduser().resolve()
    if root.exists() and any(root.iterdir()):
        print(f"{root} already exists and isn't empty. Remove it or pass another folder.",
              file=sys.stderr)
        return 1
    if shutil.which("git") is None:
        print("The demo needs git on your PATH.", file=sys.stderr)
        return 1
    root.mkdir(parents=True, exist_ok=True)
    build_repo(root)
    part_one(root)
    part_two(root)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
