#!/usr/bin/env python3
"""Verbose run transcripts for the hub: every agent run -> /hub/runs/<project>/transcripts/<date>-<agent>-<run>.md

Kept as complete as possible: every tool call with its full input, full output (up to MAX_OUT chars), status and duration,
the agent's messages and reasoning, every model step with tokens, cost and finish reason, errors, stderr and Paperclip lines.
Running runs are written too and rewritten until they finish (marked "(running)"). Secrets are redacted before writing.
Run by the status-reporter service on a timer:  python3 /opt/nightshift/tools/harvest.py
Needs: the Paperclip data volume at /paperclip (read-only), the hub at /hub, and psql access (PGHOST/PGUSER/PGPASSWORD).
"""
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path

HUB = Path(os.environ.get("HUB", "/hub"))
RUNS = Path(os.environ.get("RUNS_DIR", str(HUB / "runs")))
BASE = Path(os.environ.get("PAPERCLIP_DATA", "/paperclip/instances/default/data/run-logs"))
MAX_OUT = int(os.environ.get("HARVEST_MAX_OUTPUT", "20000"))   # chars kept per tool output (huge file dumps are cut)

SECRET_ENV = [v for k, v in os.environ.items() if v and len(v) >= 12 and re.search(r"KEY|TOKEN|SECRET|PASSWORD", k)]
PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{12,}"), re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), re.compile(r"(?i)((?:api[_-]?key|token|secret|password)\"?\s*[:=]\s*\"?)[^\s\"',]{8,}"),
    re.compile(r"(mongodb(?:\+srv)?://[^:/\s]+:)[^@\s]+(@)"), re.compile(r"(postgres(?:ql)?://[^:/\s]+:)[^@\s]+(@)"),
]


# Client and company names never go into the (public) hub. The names come from the private .env (SCRUB_NAMES, comma separated),
# so this public code does not contain them. For each name: its npm scope, sites, e-mails, then the bare word.
SCRUB = []
for _w in [w.strip() for w in os.environ.get("SCRUB_NAMES", "").split(",") if w.strip()]:
    _e = re.escape(_w)
    SCRUB += [(re.compile(a, re.I), b) for a, b in [
        (rf"standards/packs/{_e}", "standards/packs/house"), (rf"https?://potato\.{_e}\.org", "$POTATO_BASE_URL"),
        (rf"@{_e}-ai/", "$SUNSET_SCOPE/"), (rf"@{_e}-ai", "$SUNSET_SCOPE"), (rf"{_e}-ai", "ui-org"),
        (rf"[A-Za-z0-9._%+-]+@{_e}\.(com|org|in)", "person@example.com"), (rf"https?://[a-z0-9.-]*\.?{_e}\.(org|com|in)", "https://app.example.org"),
        (rf"Login with {_e}", "Login with Potato"), (rf"\b{_e}\b", "the company")]]
for _v in (os.environ.get("SUNSET_SCOPE"), os.environ.get("POTATO_BASE_URL")):
    if _v: SCRUB.insert(0, (re.compile(re.escape(_v)), "$SUNSET_SCOPE" if _v.startswith("@") else "$POTATO_BASE_URL"))


def redact(s):
    s = str(s)
    for p, r in SCRUB: s = p.sub(r, s)
    for v in SECRET_ENV: s = s.replace(v, "***")
    for p in PATTERNS:
        s = p.sub(lambda m: (m.group(1) if m.lastindex and m.lastindex >= 1 else "") + "***" + (m.group(2) if m.lastindex and m.lastindex >= 2 else ""), s)
    return s


def psql(sql):
    env = {**os.environ, "PGPASSWORD": os.environ.get("POSTGRES_PASSWORD", "")}
    r = subprocess.run(["psql", "-h", os.environ.get("PGHOST", "postgres"), "-U", "nightshift", "-d", "paperclip", "-At", "-F", "\x1f", "-c", sql],
                       capture_output=True, text=True, env=env, timeout=30)
    if r.returncode: print("harvest: psql failed: " + r.stderr[:300])
    return [l.split("\x1f") for l in r.stdout.splitlines() if l.strip()]


def ms(t):
    return f"{(t.get('end', 0) - t.get('start', 0)) / 1000:.1f}s" if t.get("end") and t.get("start") else ""


def block(text, lang=""):
    text = redact(text)
    if len(text) > MAX_OUT: text = text[:MAX_OUT] + f"\n... [{len(text) - MAX_OUT} more chars cut]"
    return f"```{lang}\n{text.replace('```', '`` `')}\n```"


def render(row, logfile):
    rid, agent, status, started, finished, ident, title, model, err = row
    out = [f"# {agent} run {rid[:8]} on {ident or '-'} ({status})", "",
           f"- run id: `{rid}`", f"- issue: {ident} {title}", f"- model (agent setting now): {model}", f"- started: {started}", f"- finished: {finished or '(running)'}"]
    if err: out.append(f"- error: {redact(err)}")
    out.append("")
    tok_in = tok_out = steps = 0; cost = 0.0
    for raw in logfile.read_text(errors="replace").splitlines():
        try: o = json.loads(raw)
        except Exception: continue
        ts = (o.get("ts") or "")[11:19]; stream = o.get("stream", "")
        for l in (o.get("chunk") or "").splitlines():
            try: e = json.loads(l)
            except Exception:
                if l.strip(): out.append(f"- {ts} [{stream}] {redact(l.strip())[:2000]}")
                continue
            typ, part = e.get("type"), e.get("part") or {}
            if typ == "tool_use":
                st = part.get("state") or {}; inp = st.get("input") or {}
                out.append(f"\n### {ts} tool `{part.get('tool')}` {st.get('status', '')} {ms(st.get('time') or {})}")
                if st.get("title"): out.append(f"_{redact(st['title'])}_")
                out.append("input:\n" + block(json.dumps(inp, indent=1, ensure_ascii=False), "json"))
                if st.get("error"): out.append("ERROR:\n" + block(st["error"]))
                if st.get("output"): out.append("output:\n" + block(st["output"]))
            elif typ == "text":
                out.append(f"\n### {ts} SAYS\n{redact(part.get('text', ''))}")
            elif typ == "reasoning":
                out.append(f"\n### {ts} THINKS\n{redact(part.get('text', ''))}")
            elif typ == "step_start":
                steps += 1; out.append(f"\n---\n**{ts} model step {steps}**")
            elif typ == "step_finish":
                t = part.get("tokens") or {}; c = part.get("cost") or 0
                tok_in += t.get("input", 0) or 0; tok_out += t.get("output", 0) or 0; cost += c or 0
                out.append(f"- {ts} step done: reason={part.get('reason', '')} tokens in={t.get('input')} out={t.get('output')} "
                           f"reasoning={t.get('reasoning')} cache_read={(t.get('cache') or {}).get('read')} cost={c}")
            elif typ == "error":
                out.append(f"\n### {ts} ERROR\n" + block(json.dumps(e.get("error"), indent=1)))
            else:
                out.append(f"- {ts} {typ}: {redact(json.dumps(part or e)[:1500])}")
    out[7:7] = [f"- model steps: {steps}, tokens in {tok_in}, out {tok_out}, cost {cost:.4f}", ""]
    return "\n".join(out) + "\n"


def main():
    if not BASE.exists(): print("harvest: no run logs at " + str(BASE)); return
    projects, by_issue = {}, {}
    for pj in RUNS.glob("*/project.json"):
        try: d = json.loads(pj.read_text())
        except Exception: continue
        if d.get("paperclip_project_id") not in (None, "", "null"): projects[d["paperclip_project_id"]] = pj.parent.name
        for i in d.get("issues") or []: by_issue[i] = pj.parent.name   # COD-n listed by fork-project / task-branch
    rows = psql("select r.id, coalesce(a.name,''), r.status, to_char(r.started_at,'YYYY-MM-DD\"T\"HH24:MI:SS'), "
                "coalesce(to_char(r.finished_at,'YYYY-MM-DD\"T\"HH24:MI:SS'),''), r.log_ref, coalesce(i.project_id::text,''), "
                "coalesce(i.identifier,''), replace(coalesce(i.title,''),E'\\t',' '), coalesce(a.adapter_config->>'model',''), "
                "replace(replace(coalesce(r.error,''),E'\\n',' '),E'\\t',' ') "
                "from heartbeat_runs r left join agents a on a.id=r.agent_id left join issues i on i.id=r.issue_id "
                "where r.log_ref is not null and r.started_at > now() - interval '3 days'")
    n = 0
    for row in rows:
        rid, agent, status, started, finished, ref, pid, ident, title, model, err = (row + [""] * 11)[:11]
        f = BASE / ref
        if not f.exists(): continue
        proj = projects.get(pid) or by_issue.get(ident)
        if not proj: continue   # a run of no known project (cancelled tests, deleted projects): never written into the hub
        out = RUNS / proj / "transcripts" / f"{started[:10]}-{agent or 'agent'}-{rid[:8]}.md"
        done = status in ("succeeded", "failed", "cancelled", "timed_out")
        if done and out.exists() and out.stat().st_mtime >= f.stat().st_mtime and "- run id:" in out.read_text(errors="replace")[:600]: continue
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render([rid, agent, status, started, finished, ident, title, model, err], f)); n += 1
    print(f"harvest: {n} transcript(s) written {dt.datetime.now(dt.timezone.utc):%H:%M:%S}")


if __name__ == "__main__":
    main()
