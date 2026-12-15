# Changelog

## 0.2.0 (2026-12-14)

- Ready issues: set a ready label (e.g. `agent-ready`) and the primary picks up labelled GitHub
  issues on its board check and hands them to idle sessions, instead of waiting to be told. It
  acts only on a label applied by a login the project allows, treats issue text as untrusted,
  and admits at most a set number at once (handed out and not yet at review or blocked). Work is committed on its own branch or worktree
  and never merged, pushed, deployed or closed without the user; `agent-working`,
  `agent-review` and `agent-blocked` labels show where each issue stands. Who applied the label is checked failing closed, and
  rechecked before hand-out; removing the label cancels unclaimed work, and removing
  `agent-working` stops started work at the primary's next check (verified, failing closed),
  with sessions rechecking before each commit. Off unless the project sets a ready label.
- Renames: a session's row carries only its new name; the old one goes in the Messages notice,
  not in a "(was …)" label on the row.
- Board tables: add a row directly under the last one. A blank line ends a Markdown table, so a
  row after one shows as a table of its own.

## 0.1.1 (2026-12-06)

- New boards are titled "🚦 Agent board" and link to the agent-board repository, so a board
  (or a screenshot of one) says what it is and where it comes from.
- No per-project setup: a session named `primary-<label>` creates the board on its first
  message, in an `.agents/` folder that gitignores itself. The settings block is optional.
- Sessions check in by themselves: a SessionStart hook adds a placeholder row for each new
  session in a repository with a board and tells Claude to load the skill; after a `/rename`,
  the next message puts the new name on the row and points Claude at the rename and primary
  rules.
- The primary tells you the board's full path when it creates the board or takes the role.
- README: the install commands as two steps.

## 0.1.0 (2026-12-05)

First public release: the `agent-board` skill, board template, SessionEnd hook, overlap check
and demo, extracted from the board used to run parallel Claude Code and Codex sessions on Spot.

### Added

- `/agent-board:demo` and `scripts/board-demo.py`: a throwaway repository where the overlap
  check catches two clashing sessions, then a short tour with real sessions.
- An Updated column on session rows, so the primary can spot stale ones.
- Tests for the scripts, run in CI on Python 3.9 and 3.13 on Linux and macOS.
- README: an example board, how agent board differs from Claude Code agent teams, and a
  "Try it" section.

### Rules (SKILL.md)

- After posting "starting", a session goes ahead unless its work touches a file or area on
  another session's row; then it waits for the primary's answer.
- Sessions in one checkout share one git index: check `git diff --cached --name-only` before
  committing.
- Worktrees don't isolate ports, local databases, caches or deploy targets.
- A primary that can't list live sessions goes by each row's Updated time and a Messages ping.

### Fixed

- Overlap check: runs on Python 3.9 (the `python3` that ships with macOS).
- Overlap check: no longer drops the first letter of a worktree's first changed file, which hid
  real overlaps; handles renames and file names with spaces.
- Overlap check: owner names written with backticks or bold, or in another case, count as one
  owner, and a `` `primary` `` row is skipped as intended.
- Overlap check: works in `master` repositories without a remote, and checks detached worktrees.
- SessionEnd hook: runs on Windows (no `fcntl` needed; falls back from `python3` to `python`),
  keeps the board's file mode, and keeps Notes as one list.
