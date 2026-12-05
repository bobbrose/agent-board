#!/usr/bin/env python3
"""Find two sessions doing the same work (agent-board skill, primary's check).

Reports:
  1. The same work item (a tracker issue, card or ticket reference) claimed in two places on the
     board: two lines of the Work list, or two session rows other than primary's.
  2. Files changed in two worktrees at once (committed on the branch or not yet committed).
     The checkout of the default branch is left out: it is where work is integrated, and
     sessions sharing one checkout can't be told apart by git.

Usage, from any checkout of the repository:
  board-overlaps.py [--board PATH] [--ref REGEX]... [--ignore GLOB]...

  --ref     a reference pattern to match, besides the defaults: `Trello #12`, `#12`
  --ignore  a file glob that many sessions append to on purpose (shared docs)

Exit status 1 when something overlaps, so a scheduled check can tell at a glance.
"""
from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


def git(*args: str, cwd: Path | None = None, strip: bool = True) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True).stdout
    return out.strip() if strip else out


def main_root() -> Path:
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    return common.parent


def default_branch(root: Path) -> tuple[str, str]:
    """The ref to diff against and the branch name the main checkout uses for it.

    origin/HEAD when it is set; otherwise a local main or master; otherwise the main
    checkout's current branch.
    """
    head = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=root)
    if head:
        return head, head.split("/", 1)[1] if "/" in head else head
    for name in ("main", "master"):
        if git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}", cwd=root):
            return name, name
    current = git("symbolic-ref", "--short", "HEAD", cwd=root) or "main"
    return current, current


def worktrees(root: Path) -> list[tuple[Path, str]]:
    """Every worktree with its branch; a detached one is labelled "detached"."""
    out, path, branch = [], None, None
    for line in git("worktree", "list", "--porcelain", cwd=root).splitlines() + [""]:
        if line.startswith("worktree "):
            path, branch = Path(line[len("worktree "):]), None
        elif line.startswith("branch "):
            branch = line[len("branch refs/heads/"):]
        elif line == "detached":
            branch = "detached"
        elif not line and path is not None:
            if branch is not None:  # a bare repository has neither
                out.append((path, branch))
            path = None
    return out


def changed_files(path: Path, base_ref: str) -> set[str]:
    base = git("merge-base", "HEAD", base_ref, cwd=path)
    files = set(git("diff", "--name-only", f"{base}..HEAD", cwd=path).splitlines()) if base else set()
    # -z: NUL-separated, no quoting, and no stripping, which would eat the first entry's
    # leading status space (" M file" -> "M file" -> "ile"). A rename is followed by an
    # extra entry holding its old path, which is skipped.
    entries = git("status", "--porcelain", "-z", "--untracked-files=all", cwd=path, strip=False).split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        files.add(entry[3:])
        if entry[0] in "RC":
            i += 1
    return files


def name_key(name: str) -> str:
    """A board name as written, without Markdown emphasis or code marks, lowercased."""
    name = re.sub(r"<!--.*?-->", "", name)
    words = re.sub(r"[`*_]", " ", name).split()
    return words[0].lower() if words else "?"


def board_claims(board: Path, patterns: list[re.Pattern[str]]) -> dict[str, list[str]]:
    """Each reference → the owners the board names for it (Work list owners and row keys)."""
    claims: dict[str, list[str]] = defaultdict(list)
    section = ""
    for line in board.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells or cells[0].lower() in ("session", "item"):
            continue
        if section == "work":
            # the Work list: one line per item, its owner in the second column
            refs = {m.group(0) for p in patterns for m in p.finditer(cells[0])}
            owner = name_key(cells[1]) if len(cells) > 1 else "?"
            for ref in refs:
                claims[normal(ref)].append(owner)
        elif section == "sessions":
            key = name_key(cells[0])
            if key == "primary":
                continue  # primary names others' work while integrating it
            text = " ".join(cells[1:])
            for ref in {normal(m.group(0)) for p in patterns for m in p.finditer(text)}:
                claims[ref].append(key)
    return claims


def normal(ref: str) -> str:
    return re.sub(r"\s+", " ", ref.strip())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--board")
    ap.add_argument("--ref", action="append", default=[])
    ap.add_argument("--ignore", action="append", default=[])
    args = ap.parse_args()

    root = main_root()
    board = Path(args.board) if args.board else root / ".agents" / "board.md"
    patterns = [re.compile(r"Trello #\d+"), re.compile(r"(?<![\w#])(?<!Trello )#\d+\b")]
    patterns += [re.compile(r) for r in args.ref]
    found = False

    if board.exists():
        for ref, places in sorted(board_claims(board, patterns).items()):
            owners = sorted(set(places))
            if len(owners) > 1:
                found = True
                print(f"SAME ITEM  {ref}: claimed by " + ", ".join(owners))
    else:
        print(f"(no board at {board})")

    # The default branch's checkout is where work is integrated, so it is left out; sessions
    # sharing one checkout can't be told apart by git, so that overlap is the primary's call.
    base, base_name = default_branch(root)
    touched: dict[str, list[str]] = defaultdict(list)
    for path, branch in worktrees(root):
        if branch == base_name:
            continue
        for f in changed_files(path, base):
            if not any(fnmatch.fnmatch(f, g) for g in args.ignore):
                touched[f].append(f"{branch} ({path.name})")
    for f, where in sorted(touched.items()):
        if len(where) > 1:
            found = True
            print(f"SAME FILE  {f}: " + "; ".join(where))

    if not found:
        print("No overlaps: every item has one owner and no file is changed in two worktrees.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
