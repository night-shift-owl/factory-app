#!/usr/bin/env bash
# Finish a change: merge the task branch into main in BOTH repos and push both.
#   bash /opt/nightshift/tools/task-merge.sh <project> <COD-n>
# Only after the reviewer approved and `ns.py check` passed. Order: (1) last hub commit on the task branch, (2) project fork
# merge (the hub's task-merge.sh: refuses uncommitted work, aborts on conflict), (3) the hub records the merged pointer on the task
# branch, then merges the task branch into the hub's main. A conflict leaves main untouched in that repo. Prints one RESULT line.
project="${1:?usage: task-merge.sh <project> <COD-n>}"; issue="${2:?issue id}"
LINK="${FACTORY_PUBLIC_URL:-http://localhost:3100}/apps/$project/"   # the ONLY app link to give the user (copy it from the RESULT line)
source "$(dirname "$0")/git2.sh"
nb=$(branch_of "$project" "$issue")
# GATE: no merge without a PASSING `ns.py check` run after the last commit of the change (it needs tests and passing journeys).
gate=$(python3 - "$HUB/runs/$project/checks.json" "$(gp log -1 --format=%ct 2>/dev/null || echo 0)" <<'PY'
import json, sys, datetime as dt
try: d = json.load(open(sys.argv[1]))
except Exception: print("no ns.py check has run for this project"); sys.exit()
t = dt.datetime.fromisoformat(d.get("time", "1970-01-01T00:00:00+00:00").replace("Z", "+00:00")).timestamp()
if not d.get("ok"): print("the last ns.py check FAILED: " + "; ".join(i["name"] for i in d.get("items", []) if not i.get("ok")))
elif t < int(sys.argv[2]): print("the last passing ns.py check is older than the last commit: run it again")
PY
)
if [ -n "$gate" ]; then echo "MERGE REFUSED: $gate. Hand it back (tester writes the tests, builder fixes), then run ns.py check until it prints CHECKS PASSED."; echo "RESULT merged=no reason=check"; exit 4; fi
hb=$(gh_ rev-parse --abbrev-ref HEAD)
onb=yes
if [ "$hb" != "$nb" ]; then   # try to get back on the task branch; if git refuses, merge the fork anyway and record on the current hub branch
  if gh_ show-ref -q --verify "refs/heads/$nb" && gh_ checkout -q "$nb" 2>/dev/null; then hb=$nb
  else onb=no; echo "warning: hub stays on $hb (cannot switch to $nb); the hub record goes on $hb"; fi
fi

hub_stage; gh_ diff --cached --quiet || gh_ commit -q -m "chore($project): $issue trail before merge"

out=$(bash "$HUB/scripts/task-merge.sh" "$project" "$issue" 2>&1) || { echo "$out"; echo "RESULT merged=no repo=project (hub not merged either)"; exit 2; }
echo "$out" | grep -v '^RESULT' || true
psha=$(gp rev-parse --short HEAD); pmain=$(gp rev-parse --abbrev-ref HEAD); ppushed=$(echo "$out" | sed -n 's/.*pushed=\([a-z]*\).*/\1/p')

python3 "$HUB/scripts/ns.py" report "$project" >/dev/null 2>&1 || true   # the final run report goes into the same hub commit
hub_stage; gh_ diff --cached --quiet || gh_ commit -q -m "chore($project): $issue merged, project main at $psha"
if [ "$onb" = no ]; then hp=$(push_branch gh_); python3 "$(dirname "$0")/umbrella-sync.py" 2>/dev/null || true; python3 /opt/nightshift/tools/pc.py status in_review </dev/null >/dev/null 2>&1 || true; echo "RESULT merged=yes branch=$nb project=$pmain@$psha pushed=$ppushed hub=$hb@$(gh_ rev-parse --short HEAD) pushed=$hp (hub branch not merged: recorded on $hb) link=$LINK"; exit 0; fi
hm=$(main_of gh_)
gh_ ${AUTH[@]+"${AUTH[@]}"} fetch -q origin "$hm" 2>/dev/null || true
gh_ checkout -q "$hm"
gh_ merge -q --ff-only "origin/$hm" 2>/dev/null || true
if ! gh_ merge -q --no-ff -m "merge($issue): $nb into $hm" "$nb" 2>/tmp/hub-merge.txt; then
  gh_ merge --abort 2>/dev/null || true; gh_ checkout -q "$nb"
  echo "HUB MERGE CONFLICT: the hub's $hm is untouched, still on $nb."; head -5 /tmp/hub-merge.txt
  echo "RESULT merged=project-only project=$psha hub=conflict"; exit 3
fi
hsha=$(gh_ rev-parse --short HEAD); hpushed=$(push_branch gh_)
gh_ ${AUTH[@]+"${AUTH[@]}"} push -q origin "$nb" >/dev/null 2>&1 || true
python3 "$(dirname "$0")/umbrella-sync.py" 2>/dev/null || true   # keep night-shift-owl/night-shift on the latest main
python3 /opt/nightshift/tools/pc.py status in_review </dev/null >/dev/null 2>&1 || true   # done: wait for the user (stops re-waking)
echo "RESULT merged=yes branch=$nb project=$pmain@$psha pushed=$ppushed hub=$hm@$hsha pushed=$hpushed link=$LINK"
