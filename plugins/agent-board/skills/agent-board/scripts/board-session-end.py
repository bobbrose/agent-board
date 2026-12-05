#!/usr/bin/env python3
"""SessionEnd hook: remove this Claude session's row from the shared agent board.

Reads the hook's JSON on stdin (session_id, reason). Finds the board in the main
checkout (shared by every worktree), removes the table row carrying the marker
`<!-- sid:<session_id> -->`, and records the removed row in the board's Notes so the
primary can still see what the session left. Does nothing when there is no board or no
row with that marker. Never fails the session: errors go to stderr, exit code is 0.

Part of the agent-board skill; set BOARD_REL if the board lives elsewhere.
"""
import datetime
import json
import os
import re
import stat
import subprocess
import sys
import tempfile

BOARD_REL = os.path.join(".agents", "board.md")
PLACEHOLDER_TASK = "just started, no task yet"  # board-context.py's row for a new session


def main_checkout(cwd):
    out = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=cwd, capture_output=True, text=True,
    )
    if out.returncode != 0:  # not a git repository: nothing to do
        return None
    return os.path.dirname(out.stdout.strip())


def lock(f):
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


def add_notes(lines, notes):
    """Insert notes at the top of the Notes section, as one list with the older notes."""
    try:
        at = next(i for i, l in enumerate(lines) if l.strip() == "## Notes") + 1
    except StopIteration:
        return lines + ["", "## Notes", ""] + notes
    j = at
    while j < len(lines) and not lines[j].strip():
        j += 1
    block = list(notes)
    if j == at:
        block = [""] + block
    if j >= len(lines) or not lines[j].startswith("- "):
        block += [""]
    return lines[:j] + block + lines[j:]


def forget_name(sid, root):
    """Remove the name board-context.py remembered for this session."""
    safe = re.sub(r"[^\w-]", "-", sid)
    folders = [os.path.join(root, ".agents", ".session-titles")]
    if os.environ.get("CLAUDE_PLUGIN_DATA"):
        folders.append(os.path.join(os.environ["CLAUDE_PLUGIN_DATA"], "session-titles"))
    for folder in folders:
        try:
            os.remove(os.path.join(folder, safe))
        except OSError:
            pass


def main():
    data = json.load(sys.stdin)
    sid = (data.get("session_id") or "").strip()
    if not sid:
        return
    reason = data.get("reason") or "unknown"
    cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    root = main_checkout(cwd)
    if root is None:
        return
    board = os.path.join(root, BOARD_REL)
    if not os.path.exists(board):
        return
    forget_name(sid, root)
    marker = f"<!-- sid:{sid} -->"
    with open(board + ".lock", "w") as lock_file:
        lock(lock_file)
        with open(board, encoding="utf-8") as f:
            lines = f.read().split("\n")
        removed = [l for l in lines if l.startswith("|") and marker in l]
        if not removed:
            return
        kept = [l for l in lines if l not in removed]
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        notes = [
            f"- {stamp} · SessionEnd hook ({reason}): removed the row of an ended session. "
            f"Primary: check it left nothing behind. Row was: {row.replace(marker, '').strip()}"
            for row in removed
            if PLACEHOLDER_TASK not in row  # a session that never took on any work
        ]
        if notes:
            kept = add_notes(kept, notes)
        mode = stat.S_IMODE(os.stat(board).st_mode)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(board), prefix=".board.")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(kept))
        os.chmod(tmp, mode)  # mkstemp makes it 0600; keep the board's own mode
        os.replace(tmp, board)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never block a session from ending
        print(f"board-session-end: {e}", file=sys.stderr)
    sys.exit(0)
