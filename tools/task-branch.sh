#!/usr/bin/env bash
# Start a change: the SAME branch, night-shift/<project>-<cod-n>, off main in BOTH repos (the project's fork and the hub).
#   bash /opt/nightshift/tools/task-branch.sh <project> <COD-n>
# Then the run record and test baseline (the hub's task-branch.sh does the fork side). Prints one RESULT line.
project="${1:?usage: task-branch.sh <project> <COD-n>}"; issue="${2:?issue id, e.g. COD-25}"
source "$(dirname "$0")/git2.sh"
[ -e "$HUB/projects/$project/.git" ] || { echo "no such project: projects/$project"; exit 1; }
nb=$(branch_of "$project" "$issue")

# hub: branch off the hub's main (uncommitted hub files come along and are committed on the task branch)
hm=$(main_of gh_); [ -n "$hm" ] || { echo "cannot tell the hub's main branch"; exit 1; }
gh_ ${AUTH[@]+"${AUTH[@]}"} fetch -q origin "$hm" 2>/dev/null || true
cur=$(gh_ rev-parse --abbrev-ref HEAD)
case "$cur" in night-shift/*) [ "$cur" != "$nb" ] && bash "$(dirname "$0")/hub-main.sh" >/dev/null && cur=$(gh_ rev-parse --abbrev-ref HEAD);; esac   # another task's branch: park it
if [ "$cur" != "$nb" ]; then
  if gh_ show-ref -q --verify "refs/heads/$nb"; then gh_ checkout -q "$nb"
  else
    [ "$cur" = "$hm" ] && gh_ merge -q --ff-only "origin/$hm" 2>/dev/null || true
    gh_ checkout -q -b "$nb" "$hm"
  fi
fi

# project fork: the hub's script makes the branch off the fork's main, records the run start and the test baseline
bash "$HUB/scripts/task-branch.sh" "$project" "$issue" | grep -v '^RESULT' || exit 1

hub_stage
gh_ diff --cached --quiet || gh_ commit -q -m "chore($project): start $issue on $nb"
hp=$(push_branch gh_); pp=$(push_branch gp)
echo "RESULT branch=$nb project_repo=pushed:$pp hub=pushed:$hp project=$project issue=$issue"
