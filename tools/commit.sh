#!/usr/bin/env bash
# Commit a step of a change in BOTH repos, same branch, same message: the project's fork (the code or tests) and the hub
# (the project's new pointer, notes and run trail). One commit each, pushed.
#   bash /opt/nightshift/tools/commit.sh <project> "<type(scope): summary>"
# Run it from the task branch (task-branch.sh made it in both repos). Commits every changed file of the project except git-ignored ones.
project="${1:?usage: commit.sh <project> \"<message>\"}"; msg="${2:?commit message, e.g. feat(cart): green Add to cart}"
source "$(dirname "$0")/git2.sh"
[ -e "$HUB/projects/$project/.git" ] || { echo "no such project: projects/$project"; exit 1; }
pb=$(gp rev-parse --abbrev-ref HEAD); hb=$(gh_ rev-parse --abbrev-ref HEAD)
case "$pb" in night-shift/*) ;; *) echo "the project is on '$pb', not a task branch: run task-branch.sh first"; exit 1;; esac
if [ "$pb" != "$hb" ]; then   # the hub was moved off this task's branch: go back to it (uncommitted hub files come along)
  if gh_ show-ref -q --verify "refs/heads/$pb" && gh_ checkout -q "$pb"; then echo "hub: was on $hb, back on $pb"; hb=$pb
  else echo "warning: hub stays on $hb (could not switch to $pb); the hub commit goes there"; fi
fi

gp add -A
if gp diff --cached --quiet; then echo "project: nothing new to commit"; psha=$(gp rev-parse --short HEAD)
else gp commit -q -m "$msg"; psha=$(gp rev-parse --short HEAD); echo "project: committed $psha $msg"; fi

hub_stage
if gh_ diff --cached --quiet; then echo "hub: nothing new to commit"
else gh_ commit -q -m "$msg" -m "project $project at $psha"; echo "hub: committed $(gh_ rev-parse --short HEAD) $msg"; fi

pp=$(push_branch gp); hp=$(push_branch gh_)
python3 "$(dirname "$0")/umbrella-sync.py" 2>/dev/null || true   # keep night-shift-owl/night-shift on the latest main
echo "RESULT branch=$pb project=$psha pushed:$pp hub=$(gh_ rev-parse --short HEAD) pushed:$hp"
