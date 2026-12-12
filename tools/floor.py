#!/usr/bin/env python3
"""Factory Floor reporter: tells the buildathon's big screen what the factory is doing (see README.md, "Factory Floor reporting").

A plain timer process (the floor-reporter service), never an agent, so it keeps going while agents are busy.
  - a NEW task (a new top-level Paperclip issue)  -> "pipeline" with our stage names, once
  - every 60 s                                    -> "heartbeat": stage, status, now, progress, tests, agents, human touches, links, usage
  - stage or status changed (checked every 15 s)  -> "stage_change" straight away
  - the task's change is merged and pushed        -> "done" (once per merge; a new change request makes it "working" again)
Never crashes: every error is printed and the loop goes on. Short timeouts (5 s).

Env: FACTORY_FLOOR_URL (http://SERVER:8787 or the full .../v1/events), FACTORY_FLOOR_TOKEN (team token),
     FACTORY_PUBLIC_URL, PGHOST, POSTGRES_PASSWORD, HUB (/hub), RUNS_DIR (/runs).
Run once with --once (prints the message, posts it if the URL and token are set); --dry prints without posting.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HUB = Path(os.environ.get("HUB", "/hub"))
RUNS = Path(os.environ.get("RUNS_DIR", str(HUB / "runs")))
STATE = RUNS / "_floor" / "state.json"
EVENTS = RUNS / "_floor" / "events.jsonl"
ARM_FILE = RUNS / "_floor" / "ARMED"   # reporting is ON only while this file exists; it holds the epoch from which tasks count   # every message sent and the answer received (never the token): the hub's record
PUBLIC = os.environ.get("FACTORY_PUBLIC_URL", "http://localhost:3100").rstrip("/")
# Our factory's steps, in order (the hub's ns.py stages, plus fork and review). Shown on the big screen as "build 6/10".
STAGES = ["fork", "understand", "run", "requirements", "design", "tests", "build", "verify", "review", "ship"]
HEARTBEAT_S, POLL_S = 60, 15
# The agent working right now says where the task is (the stage file is updated less often)
AGENT_STAGE = {"architect": "understand", "devops": "run", "product-manager": "requirements", "ux-designer": "design",
               "tester": "tests", "builder": "build", "reviewer": "review"}
LAST_SENT = {"at": 0.0, "status": None}   # when the last message actually reached the server (any type)
LOCK = threading.Lock()


def log(msg):
    print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} {msg}", flush=True)


def armed_at():
    """The switch: None = reporting off (nothing is sent). Turned on by the setup skill at the hand-off to the factory:
    `date +%s > factory-hub/runs/_floor/ARMED`; off: delete the file."""
    try: return int(ARM_FILE.read_text().strip() or 0) or int(ARM_FILE.stat().st_mtime)
    except Exception: return None


def endpoint():
    u = os.environ.get("FACTORY_FLOOR_URL", "").strip().rstrip("/")
    if u and not u.endswith("/v1/events"): u += "/v1/events"
    if u and not re.match(r"^https?://", u): u = "http://" + u
    return u


def record(event, status, answer, ms):
    try:
        EVENTS.parent.mkdir(parents=True, exist_ok=True)
        with open(EVENTS, "a") as fh:
            fh.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "url": endpoint(), "sent": event,
                                 "http_status": status, "answer": answer, "ms": ms}, ensure_ascii=False) + "\n")
    except Exception as e:
        log(f"could not record the event: {e}")


def post(event, dry=False):
    """Send one event. Never raises. Returns the HTTP status (or an error string). Every attempt is recorded in the hub."""
    t0 = time.time(); res = _post(event, dry)
    status, answer = res if isinstance(res, tuple) else (res, "")
    if status != "skipped": record(event, status, answer, int((time.time() - t0) * 1000))   # only real attempts (not "not configured")
    return status


def _post(event, dry=False):
    body = json.dumps(event, ensure_ascii=False)
    url, token = endpoint(), os.environ.get("FACTORY_FLOOR_TOKEN", "").strip()
    if dry or not url or not token:
        log(f"(not posted: {'dry run' if dry else 'FACTORY_FLOOR_URL or FACTORY_FLOOR_TOKEN not set'}) {body[:600]}"); return ("skipped", "not configured" if not dry else "dry run")
    try:
        req = urllib.request.Request(url, data=body.encode(), method="POST",
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                                              "User-Agent": "night-shift-factory/1.0 (+https://github.com/night-shift-owl/night-shift)"})   # Cloudflare blocks Python-urllib (403, error 1010)
        with LOCK, urllib.request.urlopen(req, timeout=5) as r:
            ans = r.read(2000).decode(errors="replace")
            log(f"{event['type']} -> {r.status} {ans[:300]}")
            LAST_SENT["at"] = time.time()
            if event.get("status") or event["type"] == "done": LAST_SENT["status"] = "done" if event["type"] == "done" else event["status"]
            return r.status, ans
    except urllib.error.HTTPError as e:
        ans = e.read(2000).decode(errors="replace")
        log(f"{event['type']} -> {e.code} {ans[:500]}  body={body[:400]}"); return e.code, ans
    except Exception as e:
        log(f"{event['type']} -> failed: {e}"); return f"error: {e}", ""


def psql(db, sql):
    env = {**os.environ, "PGPASSWORD": os.environ.get("POSTGRES_PASSWORD", "")}
    try:
        r = subprocess.run(["psql", "-h", os.environ.get("PGHOST", "postgres"), "-U", "nightshift", "-d", db, "-At", "-F", "\x1f", "-c", sql],
                           capture_output=True, text=True, env=env, timeout=8)
        if r.returncode: log(f"psql {db}: {r.stderr.strip()[:200]}"); return []
        return [l.split("\x1f") for l in r.stdout.splitlines() if l.strip()]
    except Exception as e:
        log(f"psql {db}: {e}"); return []


def jload(p, default=None):
    try: return json.loads(Path(p).read_text())
    except Exception: return default


def q(s): return "'" + str(s).replace("'", "''") + "'"


def current_task():
    """The task = the most recently active top-level issue that is not done/cancelled (or the newest one)."""
    rows = psql("paperclip", "select i.id, i.identifier, i.title, i.status, to_char(i.created_at at time zone 'utc','YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"'), "
                "extract(epoch from i.created_at)::bigint, extract(epoch from greatest(i.updated_at, coalesce((select max(c.created_at) from issue_comments c where c.issue_id=i.id), i.updated_at)))::bigint "
                "from issues i where i.parent_id is null and i.hidden_at is null order by 7 desc limit 10")
    if not rows: rows = psql("paperclip", "select i.id, i.identifier, i.title, i.status, '', extract(epoch from i.created_at)::bigint, extract(epoch from i.updated_at)::bigint "
                             "from issues i where i.parent_id is null order by 7 desc limit 10")
    open_ = [r for r in rows if r[3] not in ("cancelled",)]   # cancelled tasks are never reported; nothing open = idle
    r = (open_ or [None])[0]
    if not r: return None
    return {"id": r[0], "ident": r[1], "title": r[2], "status": r[3], "created": r[4], "created_epoch": int(r[5] or 0)}


def project_of(ident):
    for pj in RUNS.glob("*/project.json"):
        d = jload(pj, {}) or {}
        if ident in (d.get("issues") or []): return pj.parent.name, d
    return None, {}


def git(project, *args):
    try: return subprocess.run(["git", "-C", str(HUB / "projects" / project), *args], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception: return ""


def last_merge_epoch(project, ident):
    """When the factory last merged a task branch into the fork's main (task-merge.sh writes 'merge(COD-n): ...')."""
    if not project: return 0
    out = git(project, "log", "--all", "--grep", f"^merge({ident}", "-1", "--format=%ct")
    return int(out) if out.isdigit() else 0


def build(task):
    tid, ident = task["id"], task["ident"]
    project, pj = project_of(ident)
    st = jload(RUNS / project / "stage.json", {}) if project else {}
    stage = (st or {}).get("stage") or ("understand" if project else "fork")
    if stage not in STAGES: stage = "build"

    live = psql("paperclip", "select coalesce(a.name,''), r.issue_id from heartbeat_runs r left join agents a on a.id=r.agent_id where r.status in ('running','queued') ")
    on_task = [n for n, iid in live if iid == tid]
    user_c = psql("paperclip", f"select extract(epoch from max(created_at))::bigint, count(*) from issue_comments where issue_id={q(tid)} and author_user_id is not null and deleted_at is null")
    last_user_epoch, n_user = (int(user_c[0][0] or 0), int(user_c[0][1] or 0)) if user_c else (0, 0)
    answered = psql("paperclip", f"select count(*) from issue_thread_interactions where issue_id={q(tid)} and resolved_by_user_id is not null")
    n_answers = int(answered[0][0]) if answered and answered[0][0].isdigit() else 0

    working = [n for n in on_task if n in AGENT_STAGE]
    if working:
        stage = AGENT_STAGE[working[0]]
        if stage == "tests" and project and git(project, "log", "-1", "--format=%s").lower().startswith(("feat", "fix")): stage = "verify"
    merged = last_merge_epoch(project, ident)
    # done = the factory merged this task's change into the fork's main after the user's last request, and nothing runs on it now
    done = bool(merged) and merged >= last_user_epoch and not on_task and task["status"] not in ("todo", "in_progress")

    if done: status, stage = "done", "ship"
    elif task["status"] == "blocked": status = "blocked"
    elif on_task or task["status"] in ("todo", "in_progress"): status = "working"
    elif task["status"] == "in_review": status = "waiting_on_human"
    else: status = "working"
    if status == "waiting_on_human" and stage == "fork": stage = "run"

    last = psql("paperclip", f"select coalesce(a.name, case when c.author_user_id is not null then 'you' else '' end), c.body from issue_comments c left join agents a on a.id=c.author_agent_id "
                f"where c.issue_id={q(tid)} and c.deleted_at is null order by c.created_at desc limit 1")
    if last:
        who, body = last[0][0], last[0][1] if len(last[0]) > 1 else ""
        line = next((l for l in body.splitlines() if l.strip()), "")
        line = re.sub(r"[`*_#>\[\]]", "", re.sub(r"\]\([^)]*\)", "]", line)).strip()
        now = (f"{', '.join(sorted(set(on_task)))} working. " if on_task else "") + (f"{who}: " if who else "") + line
    else:
        now = f"{task['title']}"
    if done:   # the merge summary, not a later "nothing to do" line
        m = psql("paperclip", f"select c.body from issue_comments c where c.issue_id={q(tid)} and c.deleted_at is null and c.body ~* 'merged' order by c.created_at desc limit 1")
        if m: now = "Merged: " + re.sub(r"[`*_#>\[\]]", "", " ".join(l.strip() for l in m[0][0].splitlines() if l.strip()))
    if status == "waiting_on_human" and not on_task: now = "Waiting for the user: " + now
    now = now[:200]

    plan = jload(RUNS / project / "plan.json", {}) if project else {}
    steps = (plan or {}).get("steps") or []
    if done: progress = {"done": len(steps) or len(STAGES), "total": len(steps) or len(STAGES)}
    elif steps: progress = {"done": sum(1 for s in steps if s.get("state") in ("done", "skipped")), "total": len(steps)}
    else: progress = {"done": STAGES.index(stage), "total": len(STAGES)}

    ev = {"type": "heartbeat", "stages": STAGES, "stage": stage, "status": status, "now": now, "progress": progress,
          "agents_active": len(set(on_task)) if on_task else len({n for n, _ in live}),
          "human_interventions": n_user + n_answers}

    tr = None
    try: tr = json.loads([l for l in (RUNS / project / "test-results.jsonl").read_text().splitlines() if l.strip()][-1]) if project else None
    except Exception: pass
    jr = jload(RUNS / project / "journeys.json", {}) if project else {}
    if tr: ev["tests"] = {"passed": int(tr.get("passed", 0)), "failed": int(tr.get("failed", 0))}
    elif jr and jr.get("passed") is not None: ev["tests"] = {"passed": int(jr.get("passed", 0)), "failed": int(jr.get("failed", 0))}

    links = {}
    remote = git(project, "remote", "get-url", "origin") if project else ""
    if remote: links["repo"] = re.sub(r"https://[^@/]+@", "https://", remote).removesuffix(".git")
    if project and (RUNS / project / "start.json").exists() or (project and any((HUB / "projects" / project).glob("docker-compose*.y*ml"))):
        links["deploy"] = f"{PUBLIC}/apps/{project}/"
    links["task"] = f"{PUBLIC}/COD/issues/{ident}"
    ev["links"] = links

    since = task.get("created") or "1970-01-01T00:00:00Z"
    rows = psql("litellm", "select coalesce(nullif(model_group,''), model), count(*), coalesce(sum(prompt_tokens),0), coalesce(sum(completion_tokens),0), "
                "coalesce(sum((metadata->'usage_object'->'prompt_tokens_details'->>'cached_tokens')::bigint),0), coalesce(sum(spend),0) "
                f"from \"LiteLLM_SpendLogs\" where \"startTime\" >= {q(since)}::timestamptz group by 1 order by 3 desc limit 20")
    if rows:
        ev["usage"] = {"llm_calls": sum(int(r[1]) for r in rows), "by_model": [
            {"model": r[0], "input_tokens": int(r[2]), "output_tokens": int(r[3]), "cache_read_tokens": int(r[4]),
             **({"cost_usd": round(float(r[5]), 4)} if float(r[5] or 0) > 0 else {})} for r in rows]}
    return ev, project, merged


def tick(state, force_heartbeat, dry=False):
    # Armed = the moment the URL and token were first present. Tasks created before that (old test tasks) are never reported,
    # so the real screen never gets a "done" for a task that is not the competition's (the first done is the finish time).
    a = armed_at()
    if a is None: return state                      # switched off: send nothing at all
    if state.get("armed_at") != a: state["armed_at"] = a; log(f"armed: tasks created since {a} are reported")
    task = current_task()
    if task and task["created_epoch"] < int(state.get("armed_at") or time.time()): task = None
    if not task:
        if force_heartbeat: post({"type": "heartbeat", "stages": STAGES, "stage": "fork", "status": "waiting_on_human", "now": "Idle: waiting for a task", "agents_active": 0}, dry)
        return state
    keep = {"armed_at": state.get("armed_at")}
    ev, project, merged = build(task)
    if state.get("task") != task["id"]:   # a new task: announce the pipeline first
        log(f"new task {task['ident']} ({project or 'no project yet'})")
        post({"type": "pipeline", "stages": STAGES, "stage": ev["stage"]}, dry)
        state = {**keep, "task": task["id"], "ident": task["ident"], "done_for": 0}
    if ev["status"] == "done":
        if state.get("done_for") != merged:
            post({"type": "done", "message": (ev["now"] or "Change merged")[:200], "links": ev.get("links", {}),
                  "usage": ev.get("usage"), "tests": ev.get("tests"), "human_interventions": ev["human_interventions"]} if ev.get("usage") else
                 {"type": "done", "message": (ev["now"] or "Change merged")[:200], "links": ev.get("links", {})}, dry)
            state["done_for"] = merged
            state["last"] = ["ship", "done"]
            return state
        if not force_heartbeat: return state   # after done: no "working" heartbeat (it would clear the finish time); quiet done heartbeats only
        ev = {**ev, "type": "heartbeat"}
    changed = state.get("last") != [ev["stage"], ev["status"]]
    if changed and not force_heartbeat:
        post({**ev, "type": "stage_change"}, dry)
    elif force_heartbeat:
        post(ev, dry)
    state["last"] = [ev["stage"], ev["status"]]
    return state


def scheduler():
    """The guarantee: whatever happens in the main loop (database down, a slow query, a bug), a heartbeat reaches the server at
    least every 60 s. If the full report was not sent in time, send the minimal one: the server keeps the last stage, status and
    numbers. (After done, the minimal heartbeat carries status done, so it never clears the finish time.)"""
    while True:
        time.sleep(1)
        try:
            if not (endpoint() and os.environ.get("FACTORY_FLOOR_TOKEN")) or armed_at() is None: continue   # off or not configured
            if time.time() - LAST_SENT["at"] >= HEARTBEAT_S + 1:
                ev = {"type": "heartbeat"}
                if LAST_SENT["status"] == "done": ev["status"] = "done"
                log("scheduler: no report reached the server for 60 s, sending the minimal heartbeat")
                if post(ev) != 202: LAST_SENT["at"] = time.time() - HEARTBEAT_S + 10   # server down: try again in 10 s, not every 5 s
        except Exception as e:
            log(f"scheduler failed: {e!r}")


def main():
    dry = "--dry" in sys.argv
    if "--once" in sys.argv or dry:
        tick(jload(STATE, {}) or {} if not dry else {}, True, dry); return
    log(f"floor reporter: {endpoint() or '(FACTORY_FLOOR_URL not set)'} token {'set' if os.environ.get('FACTORY_FLOOR_TOKEN') else 'NOT set'}; heartbeat every {HEARTBEAT_S}s")
    state, last_hb = jload(STATE, {}) or {}, 0.0
    threading.Thread(target=scheduler, daemon=True).start()
    while True:
        start = time.time()
        try:
            hb = start - last_hb >= HEARTBEAT_S - 1
            state = tick(state, hb)
            if hb: last_hb = start
            STATE.parent.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(state))
        except Exception as e:   # never let reporting die
            log(f"tick failed: {e!r}")
        time.sleep(max(1.0, POLL_S - (time.time() - start)))


if __name__ == "__main__":
    main()
