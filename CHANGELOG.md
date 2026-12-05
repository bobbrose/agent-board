# Changelog

## Unreleased

- `/agent-board:demo` and `scripts/board-demo.py`: a throwaway repository where the overlap
  check catches two clashing sessions, then a short tour with real sessions.

## 0.1.0 (2026-12)

First public release: the `agent-board` skill, board template, SessionEnd hook and overlap check,
extracted from the board used to run parallel Claude Code and Codex sessions on Spot.

- Overlap check: runs on Python 3.9 (the `python3` that ships with macOS).
- Overlap check: no longer drops the first letter of a worktree's first changed file, which hid
  real overlaps; handles renames and file names with spaces.
- Overlap check: owner names written with backticks or bold, or in another case, count as one
  owner, and a `` `primary` `` row is skipped as intended.
- Tests for both scripts, run in CI on Python 3.9 and 3.13 on Linux and macOS.
- README: an example board, and how agent board differs from Claude Code agent teams.
