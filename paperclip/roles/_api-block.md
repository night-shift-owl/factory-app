## Talking to Paperclip: ONLY `python3 /opt/nightshift/tools/pc.py` (never hand-written API calls)
- You work in the MAIN issue (`$PAPERCLIP_TASK_ID`); the orchestrator handed it to you and its brief is the newest comment: `pc.py comments` (USER comments are marked). `pc.py doc get|put <key>` for documents, `pc.py comment` for a note.
- FINISH = hand the issue back, as your LAST command: `pc.py handoff orchestrator <<'MD'` then 3 to 5 lines: what you did, files and commit, how you verified it, what is next or open `MD`. Blocked: the same command, blocker first (what you ran, the error, what you need). You hand to another specialist only if your brief says so.
- If a USER comment is newer than your brief, finish your step and mention it in your handoff.
- A run that ends without the handoff counts as failed.
