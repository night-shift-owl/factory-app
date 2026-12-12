#!/usr/bin/env bash
# Put the hub back on main before a NEW task starts (a cancelled task can leave it on its task branch, and the next task's
# commits would land there). If the hub is on a task branch: its pending trail is committed on THAT branch and pushed, then main.
#   bash /opt/nightshift/tools/hub-main.sh
source "$(dirname "$0")/git2.sh"
hm=$(main_of gh_); cur=$(gh_ rev-parse --abbrev-ref HEAD)
if [ "$cur" = "$hm" ]; then echo "RESULT hub=$hm (already)"; exit 0; fi
gh_ add -A -- runs work .gitmodules 2>/dev/null || true
gh_ diff --cached --quiet || gh_ commit -q -m "chore: park the trail of $cur"
push_branch gh_ >/dev/null
gh_ checkout -q "$hm" && gh_ ${AUTH[@]+"${AUTH[@]}"} pull -q --ff-only origin "$hm" 2>/dev/null || true
echo "RESULT hub=$(gh_ rev-parse --abbrev-ref HEAD) (left $cur)"
