#!/usr/bin/env python3
"""Paperclip helper for agents: the ONLY way an agent talks to Paperclip (it uses the PAPERCLIP_* env of the run; never hand-write
API calls, never print tokens). Every write is checked and fails loudly, so a step is never reported done when it was not.
Pattern adapted from the boss's `pc` helper.

  pc.py show [issue]                         status, title, project, parent, blockers (JSON)
  pc.py status <todo|in_progress|in_review|blocked|done> [issue]      comment (optional) on stdin; checks the new status
  pc.py comment [issue]                      post a comment (text on stdin) without changing status
  pc.py comments [issue]                     comments, oldest first
  pc.py create                               child issue from JSON on stdin; prints id + identifier. Fields: title, description,
                                             assignee (agent NAME, e.g. "architect") or assigneeAgentId, optional blockedByIssueIds,
                                             executionPolicy, status (default todo). parentId and projectId default to your own issue's.
                                             Refuses a missing assignee.
  pc.py handoff <agent-name> [issue]         hand THIS issue to another agent (reassign + your brief/summary on stdin as a comment). Their runs and
                                             comments then appear in the same chat. Use as your LAST command: the new assignee wakes up and
                                             your run ends. Hand back to the orchestrator with: pc.py handoff orchestrator
  pc.py block <child-id>[,<child-id>...]     set YOUR issue blocked on those children (no comment), Paperclip wakes you when done
  pc.py children [issue]                     child issues: id, identifier, status, assignee, title
  pc.py agents                               agent name -> id
  pc.py doc put <key> [issue]                write an issue document (markdown on stdin); key examples: handoff, result, plan
  pc.py doc get <key> [issue]                read an issue document
Default issue is $PAPERCLIP_TASK_ID (your own)."""
import json, os, sys, urllib.error, urllib.request

env = os.environ.get
base = env("PAPERCLIP_API_URL", "").rstrip("/")
base = base[:-4] if base.endswith("/api") else base
cid = env("PAPERCLIP_COMPANY_ID", "")
hdr = {"Authorization": "Bearer " + env("PAPERCLIP_API_KEY", ""), "Content-Type": "application/json",
       "X-Paperclip-Run-Id": env("PAPERCLIP_RUN_ID", "")}


def call(method, path, body=None, ok_none=False):
    req = urllib.request.Request(base + "/api" + path, method=method, headers=hdr, data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode()
            return json.loads(t) if t else {}
    except urllib.error.HTTPError as e:
        if ok_none and e.code == 404: return None
        sys.exit(f"FAILED {method} {path}: HTTP {e.code} {e.read().decode()[:300]}")
    except Exception as e:
        sys.exit(f"FAILED {method} {path}: {e}")


def me(a, i=0): return a[i] if len(a) > i else env("PAPERCLIP_TASK_ID")


def agents():
    d = call("GET", f"/companies/{cid}/agents")
    return {x["name"]: x["id"] for x in (d if isinstance(d, list) else d.get("agents", []))}


a = sys.argv[1:]
if not a or a[0] in ("-h", "--help"): sys.exit(__doc__)
cmd, rest = a[0], a[1:]

if cmd == "show":
    r = call("GET", f"/issues/{me(rest)}")
    print(json.dumps({"id": r["id"], "identifier": r["identifier"], "status": r["status"], "title": r["title"], "projectId": r.get("projectId"),
                      "parentId": r.get("parentId"), "assigneeAgentId": r.get("assigneeAgentId"),
                      "blockedBy": [{"id": b["id"], "identifier": b["identifier"], "status": b["status"]} for b in r.get("blockedBy") or []]}))
elif cmd == "status":
    st = rest[0]; iid = me(rest, 1); text = "" if sys.stdin.isatty() else sys.stdin.read().strip()
    r = call("PATCH", f"/issues/{iid}", {"status": st, **({"comment": text} if text else {})})
    if not r or r.get("status") != st: sys.exit(f"FAILED: asked for {st}, issue is now {(r or {}).get('status')}")
    print(f"OK {r.get('identifier')} is now {r['status']}")
elif cmd == "comment":
    iid = me(rest); t = sys.stdin.read().strip()
    if not t: sys.exit("FAILED: empty comment")
    print("OK comment posted" if call("POST", f"/issues/{iid}/comments", {"body": t}) else "FAILED: no echo")
elif cmd == "comments":
    d = call("GET", f"/issues/{me(rest)}/comments?order=asc") or []
    for c in (d if isinstance(d, list) else d.get("comments", [])):
        who = "agent" if c.get("authorAgentId") else "USER"
        print(f"--- {c.get('createdAt','')[:19]} {who} id={c.get('id')}"); print(c.get("body", ""))
elif cmd == "create":
    b = json.load(sys.stdin)
    if b.get("assignee") and not b.get("assigneeAgentId"):
        ids = agents(); n = b.pop("assignee")
        if n not in ids: sys.exit(f"FAILED: no agent named {n}; known: {', '.join(sorted(ids))}")
        b["assigneeAgentId"] = ids[n]
    b.pop("assignee", None)
    if not b.get("assigneeAgentId"): sys.exit("FAILED: assignee is required")
    own = env("PAPERCLIP_TASK_ID")
    if own and not b.get("parentId") and not b.pop("standalone", False):
        b["parentId"] = own
    if "projectId" not in b and own: b["projectId"] = (call("GET", f"/issues/{own}") or {}).get("projectId")
    b.setdefault("status", "todo")
    r = call("POST", f"/companies/{cid}/issues", b)
    print(json.dumps({k: r.get(k) for k in ("id", "identifier", "status", "assigneeAgentId")}))
    if not r.get("assigneeAgentId"): sys.exit("FAILED: created without an assignee")
elif cmd == "handoff":
    if not rest: sys.exit("FAILED: give the agent name, e.g. architect")
    name = rest[0]; iid = me(rest, 1); text = "" if sys.stdin.isatty() else sys.stdin.read().strip()
    if not text: sys.exit("FAILED: the handoff comment (brief or summary) is empty: write it on stdin")
    ids = agents()
    if name not in ids: sys.exit(f"FAILED: no agent named {name}; known: {', '.join(sorted(ids))}")
    r = call("PATCH", f"/issues/{iid}", {"assigneeAgentId": ids[name], "status": "todo", "comment": text})
    if not r or r.get("assigneeAgentId") != ids[name]: sys.exit(f"FAILED: the issue is now assigned to {(r or {}).get('assigneeAgentId')}")
    print(f"OK {r.get('identifier')} handed to {name}; end your run now")
elif cmd == "block":
    ids = [x for x in (rest[0].split(",") if rest else []) if x]
    if not ids: sys.exit("FAILED: give the child issue id(s)")
    r = call("PATCH", f"/issues/{env('PAPERCLIP_TASK_ID')}", {"status": "blocked", "blockedByIssueIds": ids})
    if not r or r.get("status") != "blocked": sys.exit(f"FAILED: issue is now {(r or {}).get('status')}")
    print(f"OK {r.get('identifier')} is blocked on {len(ids)} issue(s); end your run, Paperclip wakes you when they are done")
elif cmd == "children":
    d = call("GET", f"/companies/{cid}/issues?parentId={me(rest)}") or []
    for i in (d if isinstance(d, list) else d.get("issues", [])): print(json.dumps({k: i.get(k) for k in ("id", "identifier", "status", "assigneeAgentId", "title")}))
elif cmd == "agents":
    for n, i in sorted(agents().items()): print(n, i)
elif cmd == "doc" and len(rest) >= 2 and rest[0] in ("put", "get"):
    key = rest[1]; iid = me(rest, 2)
    if rest[0] == "put":
        t = sys.stdin.read()
        if not t.strip(): sys.exit("FAILED: empty document")
        r = call("PUT", f"/issues/{iid}/documents/{key}", {"title": key.capitalize(), "format": "markdown", "body": t})
        print(f"OK document {key} written" if r is not None else "FAILED")
    else:
        r = call("GET", f"/issues/{iid}/documents/{key}", ok_none=True)
        print((r or {}).get("body") or (r or {}).get("latestBody") or "(no such document)")
else:
    sys.exit(__doc__)
