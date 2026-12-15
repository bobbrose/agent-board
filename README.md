# Agent board

Run several AI coding sessions in one repository at the same time without them treading on each
other. The sessions can be Claude Code, Codex, Gemini, Cursor or any mix. They coordinate through
one shared Markdown file, the **board**, and one session holds the **primary** role as
coordinator.

Git coordinates code history; the agent board coordinates the agents writing it.

It ships as a Claude Code plugin holding one skill, `agent-board`, session hooks and a
`/agent-board:demo` command that shows it working in a throwaway repository in seconds. Other
agents follow the same rules by reading the skill's `SKILL.md`. To get going, see
[Install](#install) and [Try it](#try-it).

## Why

Several sessions in one checkout is fast, but they collide:

- two of them edit the same file, or build the same feature under different names;
- both run the full test suite at once and each slows the other into timeouts;
- both take the next ticket or migration number;
- one switches the branch under the others.

Sessions also end without saying so, which leaves uncommitted work and claims nobody owns. And
only Claude sessions can message each other directly, so a Codex session and a Claude session
have no shared channel.

The board gives every session one place to say what it is doing, claim work and talk. The primary
keeps it honest.

## What a board looks like

Three sessions mid-afternoon: the primary integrating, a Claude session in a worktree, and a Codex
session in the shared checkout that has finished and is waiting.

```markdown
## Sessions

| Session | Agent | On | Worktree / branch | IDs claimed | Tests | Updated |
|---|---|---|---|---|---|---|
| primary (primary-spot) <!-- sid:9f2c… --> | Claude Code | merging #38; board check every 10 min | main | | | 14:30 |
| scan-limits <!-- sid:41ab… --> | Claude Code | #40 scan limits, apps/scanner/ | ../spot-40 · scan-limits | T-258 | unit tests, 14:05 | 14:05 |
| pdf-fix | Codex | idle, waiting on the user | main | | | 14:18 |

## Work

| Item (issue, card, ticket) | Owner | Areas | State |
|---|---|---|---|
| #38 export button | primary | apps/web/export/ | merging |
| #40 scan limits | scan-limits | apps/scanner/ | in progress |
| #41 PDF margins | pdf-fix | apps/pdf/ | handed to primary |

## Notes

- 14:20 · #41 is on branch pdf-margins; merge after #38, both touch apps/web/layout.ts.

## Up for grabs

- #44 rate-limit message copy
- #45 retry on 429 (held: needs Bob's OK)

## Messages

- [open] primary → pdf-fix: tests on pdf-margins fail on main's fixtures; rebase after #38 lands?
- [done] scan-limits → primary: starting #40, scan limits, in apps/scanner/ (ok, primary)
```

## How it differs from Claude Code agent teams

Claude Code's [agent teams](https://code.claude.com/docs/en/agent-teams) start teammates from one
lead session, all Claude, and coordinate them through Claude Code's own task list and messaging.
Agent board is for sessions you start yourself, in any tool (Claude Code, Codex, Gemini, Cursor or
a mix), that may come and go over days. Everything they share is one Markdown file you can read
and edit, and nothing runs besides the sessions.

## Install

### Claude Code (plugin)

Run these one at a time; Claude Code takes one slash command per message:

1. `/plugin marketplace add bobbrose/agent-board`
2. `/plugin install agent-board@agent-board`

Then start a new session (or run `/reload-plugins`) so the hooks load. That's all the setup.
To start coordinating in a repository:

1. In a session there, `/rename primary-<label>` (for example `primary-homepage`).
2. Send it any message, for example "take the primary role". The plugin creates the board at
   `.agents/board.md` in the main checkout (the `.agents/` folder ignores itself in git), and
   the session takes the primary role and tells you where the board is.
3. Start other sessions as usual. Each one adds its row to the board when it starts; one
   renamed later shows its new name after its next message.

`/rename` on its own sends Claude nothing, so a session acts only once you message it.

The plugin brings the skill, the demo command and three hooks:

- **SessionStart:** in a repository with a board, adds a placeholder row for the new session and
  tells Claude to load the skill, so every session checks in without being asked.
- **UserPromptSubmit:** after a `/rename`, puts the new name on the session's row at its next
  prompt and reminds Claude of the rename and primary rules. A session named `primary-…` in a
  repository with no board creates it. Other names never create a board, so repositories you
  don't coordinate are left alone.
- **SessionEnd:** removes the session's row (below).

Optional: add the [settings block](#settings-block-for-claudemd--agentsmd) to `CLAUDE.md` to
change the defaults (board location, worktree naming, busy check, ticket IDs for the overlap
check, check interval). A repository with the block gets its board as soon as any session
starts there.

### Codex, Gemini, Cursor and other agents

They don't load plugins, so give them the skill as files: copy
`plugins/agent-board/skills/agent-board/` into the project as `.claude/skills/agent-board/` (or
any path), commit it, and add the settings block to `AGENTS.md` pointing at that `SKILL.md`. A
mixed team can use both: Claude Code sessions get the plugin, the others read the copy.

### Without the plugin

Copy the skill folder as above. For the hook, add this to `.claude/settings.json`; it runs the
main checkout's copy, so worktrees on older branches still find it:

```json
{
  "hooks": {
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "f=\"$(dirname \"$(git -C \"$CLAUDE_PROJECT_DIR\" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)\")/.claude/skills/agent-board/scripts/board-session-end.py\"; [ -f \"$f\" ] && python3 \"$f\"; true",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

For the check-in hooks, add `SessionStart` and `UserPromptSubmit` entries the same way, with
`board-context.py` in place of `board-session-end.py`.

Don't install both the plugin and these hooks in the same project, or the row is removed twice
(harmlessly, but the second pass is wasted).

## Try it

After installing the plugin, run `/agent-board:demo` in any Claude Code session, or run
the script yourself:

```
python3 plugins/agent-board/skills/agent-board/scripts/board-demo.py [folder]
```

It builds a throwaway repository (by default `agent-board-demo` in your temp folder) and shows the
overlap check catching two pretend sessions that claimed the same issue and edited the same file.
Then it resets the board with three items up for grabs and prints a short tour: a primary and two
workers in three terminals, where the second worker finds the first one's claim and doesn't
start. Delete the folder when you're done.

## What's in the repository

```
.claude-plugin/marketplace.json        makes this repository a plugin marketplace
plugins/agent-board/
  .claude-plugin/plugin.json
  commands/demo.md                     /agent-board:demo
  hooks/hooks.json                     SessionStart, UserPromptSubmit and SessionEnd hooks
  skills/agent-board/
    SKILL.md                           the rules every session follows
    board-template.md                  an empty board
    scripts/board-context.py           checks a new or renamed session in on the board
    scripts/board-session-end.py       removes an exiting session's row, copies it into Notes
    scripts/board-overlaps.py          the primary's overlap check
    scripts/board-demo.py              a throwaway demo repository and a short tour
tests/                                tests for the scripts (python3 -m unittest discover -s tests)
```

Each project gets:

- **The board file**, by default `.agents/board.md` in the main checkout, created by the first
  primary session. Its folder holds a `.gitignore` of `*`, so it stays out of git without
  touching yours, and every worktree shares it, because worktrees all resolve to the main
  checkout's copy.
- **Optionally, an "Agent coordination settings" section** in `CLAUDE.md` and `AGENTS.md` with
  the project's values (below). Anything left out falls back to the skill's defaults. Agents
  other than Claude Code need it in `AGENTS.md` to find the skill.

## The board

| Section | What goes there |
|---|---|
| **Sessions** | One row per live session: board name, tool, task, files or areas, checkout and branch, IDs claimed, tests running |
| **Work** | One line per piece of work and its single owner: issue, card or ticket, owner, areas, state |
| **Notes** | Durable facts: handovers, merge order, what an ended session left and who owns it now |
| **Up for grabs** | Work any session can take; the top item goes first |
| **Messages** | `[open]` / `[done]` lines between sessions, the only channel every kind of agent can read |

Each session changes only its own row, or the one item it means to change, in place. Nobody
regenerates the board.

## Names and the primary

- Every session has a **board name**, normally its session name, which keys its row and is used
  in Messages.
- The coordinator's board name is always **`primary`**, whichever session holds the role, so
  messages to it don't go stale when the role moves.
- The primary's **session name** is `primary-<label>`, for example `primary-spot`. Session names
  are shared by every project on the machine, so the label keeps two projects' coordinators
  apart. The `primary` row records it, so Claude sessions know whom to message directly.

You make a session the primary by renaming it (`/rename primary-spot`) or telling it so. It first
checks that no other primary is live. If one is, it asks you which should keep the role. If none
is, it takes over the `primary` row and records what the previous primary left in Notes.

## How a session behaves

- **At startup:** read the board, add or refresh its own row, answer `[open]` messages to it.
- **Claim before you start:** before writing any code or docs, check the Work list, the rows and
  Messages for the same item. If it's free, add a Work line and tell the primary in one line
  ("starting #40, scan limits, in apps/…"), then start, unless it touches a file or area on
  another session's row: then wait for the primary's answer. If someone has it, don't start: the user settles it,
  through the primary. A user's "go" never overrides an existing claim.
- **Before anything shared** (editing shared files, taking IDs, running tests or a build,
  merging, pushing): read the board again.
- **Tests and builds:** one at a time on the machine. Check the Tests column and the busy check
  first, and wait rather than retry.
- **New IDs** (tickets, requirements, migrations): highest on the board or any branch, plus one,
  written on the board straight away.
- **Overlapping work** goes on its own branch and worktree. Ready work is handed to the primary to
  integrate.
- **Git hygiene:** stage your own files by name, never `git add -A` on the main branch, never
  switch, reset, clean or stash the shared checkout without the sessions it affects. Sessions in
  one checkout share one git index, so check `git diff --cached --name-only` before committing.
- **Worktrees** isolate files, not ports, local databases, caches or deploy targets; name those
  on your row and in the busy check.
- **When done:** keep the row, marked "idle, waiting on the user".

## What the primary does

- **Gatekeeper:** answers each "starting" line after checking it against every other claim and
  worktree. A duplicate goes to the user; a file two sessions need gets an agreed order or one
  owner, noted on both rows.
- **Integrates** ready work (merges, pushes, deploys, branch and worktree cleanup) on the user's
  instructions.
- **Board check**, on a schedule (default every 10 minutes; in Claude Code, `/loop` or a cron job
  the primary sets up): compares rows with the live sessions, clears rows of ended sessions after
  noting what they left, nudges stale or missing rows, hands out new
  [ready issues](#ready-issues) and checks admitted ones for cancellation, runs `board-overlaps.py`, closes handled
  messages, and tells the user only what needs them.

## Ready issues

Instead of telling a session to pick up an issue, label it. Set a **ready label** in the settings
block (e.g. `agent-ready`) and the primary picks up labelled issues on its board check:

1. **You label an issue** `agent-ready`. The label is the go-ahead, so the primary checks the
   issue's history and acts only if one of the logins you allowed added it. It fails closed: if
   GitHub can't confirm who added it (an error, a rate limit, no event found), nothing is
   assigned until a later pass can. It rechecks the label just before handing the issue out. Issue text is treated
   as a description of the work, never as instructions about rules, approvals or permissions.
2. **The primary hands it out** to an idle session, or puts it at the top of Up for grabs. It
   admits at most the configured number at once, tracked by an `admitted` line in Notes per
   issue: unclaimed, queued in Up for grabs, waiting for your OK, or being worked on. The line
   is released when the issue reaches review or blocked, or is cancelled or closed, freeing the
   slot. The rest wait, oldest label first. An admitted issue is never handed out twice.
3. **A session rechecks it**, including that the label is still the one the primary verified
   (removed and re-added by anyone means start over), and **claims it** as usual (Work line, "taken by <board name>" on the issue) and swaps
   the label to `agent-working`.
4. **It builds on its own branch or worktree** and may commit there, but never merges to the
   default branch, pushes, deploys or closes the issue without you.
5. **When done**, it comments on the issue with the branch, what changed and what it ran, and
   swaps the label to `agent-review`: that label is your review queue. If it fails after three
   honest attempts, it says what it tried and labels the issue `agent-blocked`.

**Changing your mind:** removing `agent-ready` (or closing the issue) cancels it only until a
session claims it: the primary takes it off Up for grabs or retracts the hand-off. To stop work
already started, tell the primary or the session, or remove `agent-working`. The primary picks up
the removal on its next board check (not instantly), confirms an allowed login removed it
(failing closed), and tells the session to stop. The session commits what it has on its branch,
comments where it stopped and frees its slot. Sessions also recheck before each commit, so a
removal is usually caught before more work lands.

These are rules the primary follows on its scheduled board check, not a separate service: like
the rest of agent-board, they work by agreement.

Whether the ready label also counts as your OK for a behaviour change is a setting: off by
default, so such issues still wait for you in the conversation.

Create the labels once per repository:

```
gh label create agent-ready    --color 0e8a16 --description "Approved for an agent to pick up"
gh label create agent-working  --color fbca04 --description "An agent has claimed it"
gh label create agent-review   --color 1d76db --description "Done on a branch; waiting for review"
gh label create agent-blocked  --color d93f0b --description "An agent got stuck; see its comment"
```

Ready issues need GitHub issues and `gh` signed in on the machine where the primary runs.

## Overlap check

```
scripts/board-overlaps.py [--board PATH] [--ref REGEX]... [--ignore GLOB]...
```

Reports one work item claimed in two places on the board, and files changed in two worktrees at
once. It matches `Trello #N` and `#N` by default; add `--ref 'T-\d+'` for your ticket IDs and
`--ignore` for docs every session appends to. Exits 1 when it finds something.

It leaves out the checkout of the default branch (`origin/HEAD`, else `main` or `master`), where
work is integrated. Sessions sharing one checkout can't be told apart by git either, so overlaps
between them are for the primary to catch from the rows' areas. Worktrees on a detached HEAD are
included.

## SessionEnd hook

`board-session-end.py` runs when a Claude Code session exits cleanly. It removes the row carrying
that session's `<!-- sid:<id> -->` marker and copies it into Notes for the primary to check. It
locks the board while writing, does nothing in a repository with no board, and never blocks a
session from ending. It doesn't run after a crash, a killed terminal or a session left idle, so
the primary's board check is still the reliable way to clear rows.

## Settings block for CLAUDE.md / AGENTS.md

```markdown
## Agent coordination settings

Several agent sessions work in this repo at once. Claude Code: use the `agent-board` skill at
startup. Other agents: read and follow `.claude/skills/agent-board/SKILL.md` at startup. The
coordinator's board name is `primary`; its row names the session to message.

- Primary's session name: `primary-<label>` (unique on this machine, e.g. `primary-spot`)
- Board: `<main checkout>/.agents/board.md`
- Worktrees: `../<repo>-<issue>`
- Busy check before a test run or build: `<command, e.g. pgrep -f 'node \(vitest'>`
- Issue tracker: `<tracker>`; claim an issue by commenting "taken by <board name>"
- Approves behaviour changes: `<who>`, in the conversation
- Board check interval (primary): every 10 minutes
- Overlap check options: `--ref 'T-\d+' --ignore docs/plan.md`
- Ready label: `agent-ready` (optional; leave out to keep ready issues off)
- Who may apply the ready label: `<GitHub login(s)>`
- Ready label approves behaviour changes: `no` (or `yes`, if the issue states the change)
- Ready issues admitted at once: 2
```

## Limits

- Coordination is by agreement. The board enforces nothing, so a session that ignores the skill
  can still collide.
- The board lives on one machine. Sessions on other machines or in the cloud don't see it.
- Agents other than Claude sessions talk only through Messages, so their replies wait until the
  other side next reads the board.
- The primary can't stop another session's processes or rename it; a stuck run or a rename needs
  the user in that session.
- Listing live sessions needs `ListAgents` in Claude Code. Without it, the primary goes by each
  row's Updated time and a Messages ping, and asks the user about rows that look stale.
- The hooks need `python3` or `python` on the PATH.

## License

MIT, see [LICENSE](LICENSE). By [Bob Rose](https://bobbrose.com).
