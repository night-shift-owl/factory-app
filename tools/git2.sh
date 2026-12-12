# Shared helpers for the two-repo git tools (task-branch.sh, commit.sh, task-merge.sh). Sourced, not run.
# Every task has ONE branch name, night-shift/<project>-<cod-n>, in BOTH repos: the project's fork and the hub.
# The token is used per command (http.extraheader) and never stored.
set -euo pipefail
HUB=/hub
BOT_NAME="${GIT_BOT_NAME:-night-shift-owl}"; BOT_EMAIL="${GIT_BOT_EMAIL:-367841454+night-shift-owl@users.noreply.github.com}"
tok="${GITHUB_PAT:-${GH_TOKEN:-}}"
AUTH=(); [ -n "$tok" ] && AUTH=(-c "http.extraheader=Authorization: Basic $(printf 'x-access-token:%s' "$tok" | base64 | tr -d '\n')")
gp() { git -c safe.directory='*' -c user.name="$BOT_NAME" -c user.email="$BOT_EMAIL" -C "$HUB/projects/$project" "$@"; }   # the project's fork
gh_() { git -c safe.directory='*' -c user.name="$BOT_NAME" -c user.email="$BOT_EMAIL" -C "$HUB" "$@"; }                     # the hub
branch_of() { echo "night-shift/$1-$(echo "$2" | tr 'A-Z' 'a-z')"; }
main_of() {   # main or master of a repo, given its git function
  local m; m=$("$1" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##' || true)
  if [ -z "$m" ]; then for b in main master; do "$1" show-ref -q --verify "refs/heads/$b" && m="$b" && break; done; fi
  echo "$m"
}
push_branch() {   # push the current branch of a repo; prints yes/no
  local b; b=$("$1" rev-parse --abbrev-ref HEAD)
  if [ -n "$tok" ] && "$1" ${AUTH[@]+"${AUTH[@]}"} push -q origin "$b" >/tmp/push.out 2>&1; then echo yes; else echo "no ($(tail -1 /tmp/push.out 2>/dev/null))"; fi
}
hub_stage() {   # what the hub records for a project: its pointer, notes and run trail (never .env, never other projects' files)
  gh_ add -A -- "projects/$project" "work/$project" "runs/$project" .gitmodules runs/_floor/events.jsonl runs/_unassigned runs/_browser 2>/dev/null || true
}
