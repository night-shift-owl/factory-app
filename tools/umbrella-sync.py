#!/usr/bin/env python3
"""Moves the umbrella repo night-shift-owl/night-shift to the latest main of factory-app and factory-hub (its two submodules),
through the GitHub API (no clone, no workflow permission needed). Run after every push; does nothing when already up to date.
Never fails the caller: prints one line. Token: GITHUB_PAT or GH_TOKEN or GITHUB_TOKEN (used per request, never printed)."""
import json, os, urllib.request
OWNER, UMB = "night-shift-owl", "night-shift"
SUBS = {"factory-app": "factory-app", "factory-hub": "factory-hub"}
TOK = os.environ.get("GITHUB_PAT") or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""


def api(method, path, body=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + TOK, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)


def main():
    if not TOK: print("umbrella: no token, skipped"); return
    ref = api("GET", f"/repos/{OWNER}/{UMB}/git/ref/heads/main"); head = ref["object"]["sha"]
    commit = api("GET", f"/repos/{OWNER}/{UMB}/git/commits/{head}")
    tree = {t["path"]: t for t in api("GET", f"/repos/{OWNER}/{UMB}/git/trees/{commit['tree']['sha']}")["tree"]}
    changes, short = [], []
    for path, repo in SUBS.items():
        latest = api("GET", f"/repos/{OWNER}/{repo}/git/ref/heads/main")["object"]["sha"]
        short.append(f"{path}@{latest[:7]}")
        if tree.get(path, {}).get("sha") != latest: changes.append({"path": path, "mode": "160000", "type": "commit", "sha": latest})
    if not changes: print("umbrella: up to date"); return
    t = api("POST", f"/repos/{OWNER}/{UMB}/git/trees", {"base_tree": commit["tree"]["sha"], "tree": changes})
    c = api("POST", f"/repos/{OWNER}/{UMB}/git/commits", {"message": "chore: sync " + " ".join(short), "tree": t["sha"], "parents": [head],
            "author": {"name": "night-shift-owl", "email": "367841454+night-shift-owl@users.noreply.github.com"}})
    api("PATCH", f"/repos/{OWNER}/{UMB}/git/refs/heads/main", {"sha": c["sha"]})
    print("umbrella: synced " + " ".join(short))


if __name__ == "__main__":
    try: main()
    except Exception as e: print(f"umbrella: not synced ({e})")
