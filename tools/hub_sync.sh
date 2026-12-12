#!/bin/sh
# hub-sync: keeps the hub's main branch complete. Every HUB_SYNC_INTERVAL seconds (default 120), when NO agent run is active,
# commit everything the factory wrote into the hub and push it, as night-shift-owl:
#   runs/ (transcripts, logs, checks, Factory Floor events, browser snapshots), work/ (project notes), .gitmodules and the
#   project pointers (each points at the commit the project is on: the fork's main after a merge).
# Only on the hub's main: on a task branch every commit is a pair made by tools/commit.sh and tools/task-merge.sh.
# Agents still commit their own milestones with hub-commit.sh; this catches what is written after them (the transcript harvester,
# the floor reporter, checks) and a pointer left behind by a merge. Skipped while an agent runs, so a half-written trail is never committed.
# Env: GITHUB_PAT (the bot's token, used per command, never stored), PGHOST, POSTGRES_PASSWORD, GIT_BOT_NAME, GIT_BOT_EMAIL.
cd /hub || exit 1
NAME="${GIT_BOT_NAME:-night-shift-owl}"; EMAIL="${GIT_BOT_EMAIL:-367841454+night-shift-owl@users.noreply.github.com}"
G="git -c safe.directory=* -c user.name=$NAME -c user.email=$EMAIL"
while true; do
  live=$(PGPASSWORD="$POSTGRES_PASSWORD" psql -h "${PGHOST:-postgres}" -U nightshift -d paperclip -At -c \
    "select count(*) from heartbeat_runs where status in ('running','queued')" 2>/dev/null || echo "?")
  hb=$($G rev-parse --abbrev-ref HEAD 2>/dev/null)
  case "$hb" in night-shift/*) live="task-branch $hb (commit.sh and task-merge.sh commit there)";; esac
  if [ "$live" = "0" ]; then
    $G add -A -- runs work .gitmodules $($G config -f .gitmodules --get-regexp 'path$' 2>/dev/null | awk '{print $2}') 2>/dev/null
    if ! $G diff --cached --quiet; then
      n=$($G diff --cached --name-only | wc -l | tr -d ' ')
      $G commit -q -m "chore(hub): sync run trail, notes and project pointers ($n files)" && echo "$(date -u +%H:%M:%S) committed $n files: $($G log --oneline -1)"
    fi
    if [ -n "$GITHUB_PAT" ] && [ -n "$($G log --oneline "origin/$($G rev-parse --abbrev-ref HEAD)..HEAD" 2>/dev/null)" ]; then
      auth=$(printf 'x-access-token:%s' "$GITHUB_PAT" | base64 | tr -d '\n')
      if $G -c "http.extraheader=Authorization: Basic $auth" push -q origin HEAD 2>/tmp/push.err; then echo "$(date -u +%H:%M:%S) pushed"
      else echo "$(date -u +%H:%M:%S) push failed: $(tail -2 /tmp/push.err)"; fi
    fi
  else
    echo "$(date -u +%H:%M:%S) not committing now: $live"
  fi
  sleep "${HUB_SYNC_INTERVAL:-120}"
done
