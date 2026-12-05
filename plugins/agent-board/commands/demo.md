---
description: Try the agent board in a throwaway repository, then take a short tour with real sessions
argument-hint: "[folder]"
---

Run the agent-board demo and show the user what it prints:

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/agent-board/scripts/board-demo.py" $ARGUMENTS
```

It builds a scratch git repository (by default `agent-board-demo` in the system temp folder),
shows the overlap check catching two pretend sessions that claimed the same issue and edited the
same file, then resets the board and prints steps for a tour with three real sessions.

Show the user the script's output in full, keeping its steps as written. Don't start the tour
yourself and don't edit the demo repository: the user opens the sessions in their own
terminals. If the script says the folder already exists, tell the user and ask whether to
remove it or use another folder.
