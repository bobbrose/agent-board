#!/usr/bin/env python3
"""SessionStart and UserPromptSubmit hook: point Claude at the agent board.

Skills load when Claude decides they fit, so a session can start, or be renamed
`primary-<label>`, without reading the board. This hook makes it reliable in repositories
that use the board (a board file exists, or CLAUDE.md / AGENTS.md has an "Agent coordination
settings" section), and needs no setup: when a session in a git repository is named `primary`
or `primary-<label>`, it creates the board (from board-template.md, in a self-ignoring
`.agents/` folder) if there is none.

- SessionStart: adds a placeholder row for this session to an existing board (so a session
  shows up even before its first prompt), and a short note telling Claude to load the
  agent-board skill now, with the board's full path and this session's name.
- UserPromptSubmit: when the session's name has changed since the last prompt (a /rename),
  renames the session's row and adds a note to follow the skill's rename rules, and
  "Becoming primary" for a primary name. /rename alone runs no hook, so the row follows on
  the session's next prompt.

Anywhere else it prints nothing. Never fails a session: errors go to stderr, exit code is 0.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

BOARD_REL = Path(".agents") / "board.md"
SETTINGS_HEADING = "Agent coordination settings"
PLACEHOLDER_TASK = "just started, no task yet"


def main_checkout(cwd: str) -> Path | None:
    out = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         cwd=cwd, capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return Path(out.stdout.strip()).parent


def uses_board(root: Path, cwd: Path) -> bool:
    if (root / BOARD_REL).exists():
        return True
    for folder in {root, cwd}:
        for name in ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md"):
            try:
                if SETTINGS_HEADING in (folder / name).read_text(encoding="utf-8"):
                    return True
            except OSError:
                pass
    return False


def lock(f) -> None:
    """Take an exclusive lock on an open file; no-op where neither lock is available."""
    try:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX)
        return
    except ImportError:
        pass
    try:
        import msvcrt  # Windows
        msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
    except (ImportError, OSError):
        pass


def edit_board(board: Path, change) -> bool:
    """Apply change(lines) -> lines or None under the board lock; write atomically."""
    with open(str(board) + ".lock", "w") as lock_file:
        lock(lock_file)
        lines = board.read_text(encoding="utf-8").split("\n")
        new = change(lines)
        if new is None or new == lines:
            return False
        mode = stat.S_IMODE(board.stat().st_mode)
        fd, tmp = tempfile.mkstemp(dir=str(board.parent), prefix=".board.")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(new))
        os.chmod(tmp, mode)
        os.replace(tmp, board)
        return True


def checkout_label(root: Path, cwd: str) -> str:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd,
                         capture_output=True, text=True).stdout.strip()
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd,
                            capture_output=True, text=True).stdout.strip() or "?"
    where = "main checkout" if not top or Path(top) == root else f"../{Path(top).name}"
    return f"{where} · {branch}"


def add_row(board: Path, sid: str, title: str, checkout: str) -> bool:
    """Add a placeholder row for this session to the Sessions table, unless it has one."""
    marker = f"<!-- sid:{sid} -->"
    name = title or "unnamed"
    stamp = datetime.datetime.now().strftime("%H:%M")
    row = f"| {name} {marker} | Claude Code | {PLACEHOLDER_TASK} | {checkout} | | | {stamp} |"

    def change(lines):
        if any(marker in l for l in lines):
            return None
        try:
            start = next(i for i, l in enumerate(lines) if l.strip() == "## Sessions")
        except StopIteration:
            return None
        end = None
        for i in range(start + 1, len(lines)):
            if lines[i].startswith("## "):
                break
            if lines[i].startswith("|"):
                end = i
        if end is None:  # no table header to add to
            return None
        return lines[:end + 1] + [row] + lines[end + 1:]

    return edit_board(board, change)


def rename_row(board: Path, sid: str, before: str, title: str) -> bool:
    """Put the new name in the first cell of this session's row (its board name)."""
    marker = f"<!-- sid:{sid} -->"

    def change(lines):
        out = []
        for l in lines:
            if l.startswith("|") and marker in l:
                cells = l.split("|")
                first = cells[1]
                key = re.sub(r"<!--.*?-->", "", first).strip()
                # Only the session's own name: a `primary` row is renamed by the skill's rules.
                if key in (before, "unnamed", f"{before} (temporary)") or not key:
                    cells[1] = f" {title} {marker} "
                    l = "|".join(cells)
            out.append(l)
        return out

    return edit_board(board, change)


TEMPLATE = Path(__file__).resolve().parent.parent / "board-template.md"


def create_board(board: Path) -> bool:
    """Create the board from the template, in a folder that gitignores itself."""
    if board.exists():
        return False
    board.parent.mkdir(parents=True, exist_ok=True)
    ignore = board.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("# The agent board is local to this machine; see the agent-board skill.\n*\n",
                          encoding="utf-8")
    try:
        fd = os.open(str(board), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:  # another session got there first
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.read_text(encoding="utf-8"))
    return True


def state_file(sid: str, root: Path) -> Path:
    """Where this session's last seen name is kept: the plugin's data folder, or .agents/."""
    base = os.environ.get("CLAUDE_PLUGIN_DATA")
    folder = Path(base) / "session-titles" if base else root / ".agents" / ".session-titles"
    return folder / re.sub(r"[^\w-]", "-", sid)


def remember(sid: str, title: str, root: Path) -> str | None:
    """Store this session's name; return the one stored before, or None if none was."""
    path = state_file(sid, root)
    try:
        before = path.read_text(encoding="utf-8")
    except OSError:
        before = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(title, encoding="utf-8")
    except OSError:
        pass
    return before


def is_primary(title: str) -> bool:
    return title == "primary" or title.startswith("primary-")


def emit(event: str, text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def main() -> None:
    data = json.load(sys.stdin)
    event = data.get("hook_event_name") or ""
    cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    root = main_checkout(cwd)
    if root is None:
        return
    board = root / BOARD_REL
    sid = (data.get("session_id") or "").strip()
    title = (data.get("session_title") or "").strip()
    created = False
    if is_primary(title) or uses_board(root, Path(cwd)):
        created = create_board(board)
    if not board.exists():
        return
    where = f"{board}"
    news = (f" The board didn't exist, so it was just created at {where} (its folder ignores "
            f"itself in git): tell the user where it is." if created else "")

    if event == "SessionStart":
        added = False
        if sid:
            remember(sid, title, root)
            if data.get("source") in ("startup", "resume", "fork", None):
                added = add_row(board, sid, title, checkout_label(root, cwd))
        name = (f"This session's name is `{title}`." if title else
                "This session has no name yet: ask the user for one, or use a temporary "
                "label marked as temporary.")
        row = (f" A placeholder row for this session (marked `<!-- sid:{sid} -->`) is already on "
               f"the board: fill in its task and areas." if added else "")
        text = (f"This repository coordinates agent sessions through the agent board at {where}, "
                f"unless its Agent coordination settings name another board. Load the "
                f"`agent-board` skill now and follow it before other work: read the board, add or "
                f"refresh only your own row, and answer [open] Messages addressed to you. {name}{row}{news}")
        if title and is_primary(title):
            text += (" The name makes this session the primary: follow the skill's Becoming "
                     "primary rule, and tell the user the board's full path.")
        emit(event, text)
    elif event == "UserPromptSubmit" and sid:
        before = remember(sid, title, root)
        if before is None:
            # No SessionStart seen for this session: the plugin was installed or reloaded
            # mid-session. Check the session in now, as SessionStart would have.
            added = add_row(board, sid, title, checkout_label(root, cwd))
            text = (f"This repository coordinates agent sessions through the agent board at "
                    f"{where}. Load the `agent-board` skill and follow it before answering: read "
                    f"the board, add or refresh only your own row, and answer [open] Messages "
                    f"addressed to you.{news}")
            if added:
                text += (f" A placeholder row for this session (marked `<!-- sid:{sid} -->`) is "
                         f"now on the board: fill in its name, task and areas.")
            if title and is_primary(title):
                text += (" This session's name makes it the primary: follow the Becoming primary "
                         "rule, and tell the user the board's full path.")
            emit(event, text)
            return
        if before == title or not title:
            return
        rename_row(board, sid, before, title)
        text = (f"The user renamed this session from `{before or '(no name)'}` to `{title}`. "
                f"Load the `agent-board` skill if it isn't loaded, and before answering follow its "
                f"Renames rule for the board at {where}: your row's board name has been changed "
                f"to `{title}` where it was the old name; check it, and post a notice in Messages.{news}")
        if is_primary(title):
            text += (" The new name makes this session the primary: follow the Becoming primary "
                     "rule, and tell the user the board's full path.")
        emit(event, text)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never block a session
        print(f"board-context: {e}", file=sys.stderr)
    sys.exit(0)
