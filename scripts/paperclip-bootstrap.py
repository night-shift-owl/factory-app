#!/usr/bin/env python3
"""Builds (or repairs) the whole Night Shift Paperclip instance from files in this repo (factory-app). Idempotent: run it as often as you like.

  1. LiteLLM : saves the NVIDIA credential and adds the models listed in paperclip/team.json (only when NVIDIA_API_KEY is set)
  2. Paperclip login : signs up / signs in the admin user; on a brand-new instance also makes that user the instance admin
  3. company  : creates it when missing
  4. agents   : creates every agent in paperclip/team.json (model, tools config, adapter cwd and timeoutSec, reporting line,
                instructions) or updates the ones that exist, so a change to a prompt, role file, model or tool config in git reaches
                Paperclip by re-running this
  5. skills   : imports the company skills listed in team.json (skillSource) when they are missing, then sets each agent's
                desiredSkills (replace mode) when they differ

Runs inside the `paperclip-setup` compose service (docker compose --profile setup run --rm paperclip-setup) or anywhere with Python 3
and network access to Paperclip, LiteLLM and (first run only) Postgres via `psql`.

Environment (all have defaults for the compose service):
  PAPERCLIP_URL, PAPERCLIP_PUBLIC_URL (the Origin Paperclip trusts), FACTORY_ADMIN_EMAIL, FACTORY_ADMIN_PASSWORD, FACTORY_ADMIN_NAME,
  LITELLM_URL, LITELLM_MASTER_KEY, NVIDIA_API_KEY, PGHOST, PGUSER, PGPASSWORD (POSTGRES_PASSWORD), APP_DIR
"""
import urllib.parse, hashlib, http.cookiejar, json, os, secrets, subprocess, sys, time, urllib.error, urllib.request

APP = os.environ.get("APP_DIR", "/app")
PC = os.environ.get("PAPERCLIP_URL", "http://paperclip:3100").rstrip("/")
ORIGIN = os.environ.get("PAPERCLIP_PUBLIC_URL", PC).rstrip("/")
LL = os.environ.get("LITELLM_URL", "http://litellm:4000").rstrip("/")
LLKEY = os.environ.get("LITELLM_MASTER_KEY", "")
EMAIL = os.environ.get("FACTORY_ADMIN_EMAIL", "admin@nightshift.local")
PASSWORD = os.environ.get("FACTORY_ADMIN_PASSWORD", "")
NAME = os.environ.get("FACTORY_ADMIN_NAME", "Night Shift admin")
PG = dict(host=os.environ.get("PGHOST", "postgres"), user=os.environ.get("PGUSER", "nightshift"), db=os.environ.get("PGDATABASE", "paperclip"))

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def say(msg): print(msg, flush=True)


def call(base, method, path, body=None, headers=None, ok=(200, 201, 202, 204)):
    h = {"Content-Type": "application/json", "Origin": ORIGIN, **(headers or {})}
    if base == PC: h["Host"] = urllib.parse.urlparse(ORIGIN).netloc   # Paperclip only answers to the host of its public URL
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
    try:
        with opener.open(req, timeout=60) as r:
            raw = r.read().decode(); code = r.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode(); code = e.code
    try: data = json.loads(raw) if raw else {}
    except ValueError: data = {"raw": raw[:300]}
    if ok and code not in ok: raise RuntimeError(f"{method} {path} -> HTTP {code}: {raw[:300]}")
    return code, data


def wait_for(url, what, secs=300):
    end = time.time() + secs
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=5); return
        except urllib.error.HTTPError: return          # it answered (401 etc.)
        except Exception: time.sleep(3)
    raise SystemExit(f"{what} did not come up at {url}")


# ---------------------------------------------------------------- 1. LiteLLM
def litellm(team):
    key = os.environ.get("NVIDIA_API_KEY", "")
    if not key or not LLKEY:
        say("litellm: NVIDIA_API_KEY or LITELLM_MASTER_KEY not set: skipping (add the credential and models in the LiteLLM UI instead)"); return
    wait_for(LL + "/health/liveliness", "LiteLLM")
    H = {"Authorization": "Bearer " + LLKEY}
    cfg = team["litellm"]; cred = cfg["credential"]
    _, creds = call(LL, "GET", "/credentials", headers=H)
    if not any(c.get("credential_name") == cred for c in creds.get("credentials", [])):
        call(LL, "POST", "/credentials", {"credential_name": cred, "credential_values": {"api_key": key},
                                           "credential_info": {"custom_llm_provider": cfg["provider"]}}, H)
        say(f"litellm: credential {cred} saved")
    _, info = call(LL, "GET", "/model/info", headers=H)
    have = {m["model_name"] for m in info.get("data", [])}
    for m in cfg["models"]:
        name = f'{cfg["provider"]}/{m}'
        if name in have: continue
        call(LL, "POST", "/model/new", {"model_name": name, "litellm_params": {"model": name, "litellm_credential_name": cred}}, H)
        say(f"litellm: model {name} added")
    say("litellm: ok")


# ---------------------------------------------------------------- 2. Paperclip login
def psql(sql):
    r = subprocess.run(["psql", "-h", PG["host"], "-U", PG["user"], "-d", PG["db"], "-At", "-c", sql], capture_output=True, text=True)
    if r.returncode: raise RuntimeError("psql failed: " + r.stderr.strip()[:200])
    return r.stdout.strip()


def login():
    global PASSWORD
    wait_for(PC + "/api/health", "Paperclip")
    if not PASSWORD: raise SystemExit("set FACTORY_ADMIN_PASSWORD (scripts/setup.sh generates one into .env)")
    code, _ = call(PC, "POST", "/api/auth/sign-up/email", {"name": NAME, "email": EMAIL, "password": PASSWORD}, ok=None)
    if code >= 300:
        call(PC, "POST", "/api/auth/sign-in/email", {"email": EMAIL, "password": PASSWORD})
        say(f"paperclip: signed in as {EMAIL}")
    else:
        say(f"paperclip: created user {EMAIL}")
    # a brand-new instance has no admin yet: mint the one-time bootstrap invite exactly like `paperclipai auth bootstrap-ceo` does
    if psql("select count(*) from instance_user_roles where role='instance_admin'") == "0":
        token = "pcp_bootstrap_" + secrets.token_hex(24)
        psql("insert into invites (invite_type, token_hash, allowed_join_types, expires_at, invited_by_user_id) values "
             f"('bootstrap_ceo', '{hashlib.sha256(token.encode()).hexdigest()}', 'human', now() + interval '1 hour', 'system')")
        call(PC, "POST", f"/api/invites/{token}/accept", {"requestType": "human"})
        say("paperclip: first run: user is now the instance admin")


# ---------------------------------------------------------------- 3 + 4. company and agents
def company(team):
    _, cs = call(PC, "GET", "/api/companies")
    cs = cs if isinstance(cs, list) else cs.get("companies", [])
    for c in cs:
        if c["name"] == team["company"]["name"]: say(f'company: {c["name"]} exists ({c.get("issuePrefix")})'); return c
    _, c = call(PC, "POST", "/api/companies", {"name": team["company"]["name"]})
    say(f'company: {c["name"]} created ({c.get("issuePrefix")}; wanted {team["company"]["issuePrefix"]})')
    return c


# ---------------------------------------------------------------- 3b. instance experimental flags (cwd)
def instance_settings(team):
    # Keeps issue runs in /hub: with these flags off, a run uses the project primary workspace or adapter.cwd.
    # Only the keys listed in team.json are compared and patched; everything else is left alone.
    want = team.get("instanceSettings", {}).get("experimental", {})
    if not want: return
    _, have = call(PC, "GET", "/api/instance/settings/experimental")
    diff = {k: v for k, v in want.items() if have.get(k) != v}
    if not diff: say("instance: experimental flags already as in team.json"); return
    call(PC, "PATCH", "/api/instance/settings/experimental", diff)
    say("instance: experimental flags set " + ", ".join(f"{k}={v}" for k, v in diff.items()))


def push_instructions(aid, text):
    """Creates or updates AGENTS.md of an agent. True when something was written."""
    code, g = call(PC, "GET", f"/api/agents/{aid}/instructions-bundle/file?path=AGENTS.md", ok=None)
    if code == 200 and (g.get("content") or "") == text: return False
    base = (g.get("revision") or {}).get("id") if code == 200 else None   # null = a new entry
    call(PC, "PUT", f"/api/agents/{aid}/instructions-bundle/file", {"path": "AGENTS.md", "content": text, "baseRevisionId": base})
    return True


def agents(team, co):
    cid = co["id"]
    _, have = call(PC, "GET", f"/api/companies/{cid}/agents")
    have = {a["name"]: a for a in (have if isinstance(have, list) else have.get("agents", []))}
    ids = {n: a["id"] for n, a in have.items()}
    for a in team["agents"]:
        text = open(os.path.join(APP, a["instructions"])).read()
        env = {"OPENCODE_CONFIG": {"type": "plain", "value": a["opencodeConfig"]}}
        extra = {k: v for k, v in (a.get("adapter") or {}).items() if v is not None}
        if a["name"] not in have:
            body = {"name": a["name"], "role": a["role"], "title": a["title"], "capabilities": a.get("capabilities"),
                    "reportsTo": ids.get(a["reportsTo"]) if a.get("reportsTo") else None,
                    "adapterType": "opencode_local",
                    "adapterConfig": {"model": a["model"], "env": env, "instructionsEntryFile": "AGENTS.md",
                                      "instructionsBundleMode": "managed", **extra},
                    "instructionsBundle": {"entryFile": "AGENTS.md", "files": {"AGENTS.md": text}},
                    "runtimeConfig": a.get("runtimeConfig") or {}, "permissions": a.get("permissions") or {}}
            _, r = call(PC, "POST", f"/api/companies/{cid}/agent-hires", body)
            ag = r.get("agent") or r
            ids[a["name"]] = ag["id"]
            push_instructions(ag["id"], text)      # the hire call does not keep the bundle, so write it explicitly
            say(f'agent: {a["name"]} created')
            continue
        cur = have[a["name"]]; aid = cur["id"]
        cfg = {**cur["adapterConfig"], "model": a["model"], "env": {**(cur["adapterConfig"].get("env") or {}), **env}, **extra}
        patch = {"title": a["title"], "capabilities": a.get("capabilities"), "adapterConfig": cfg}
        if a.get("reportsTo") and ids.get(a["reportsTo"]): patch["reportsTo"] = ids[a["reportsTo"]]
        call(PC, "PATCH", f"/api/agents/{aid}", patch)
        changed = push_instructions(aid, text)
        say(f'agent: {a["name"]} updated (config' + (" + instructions)" if changed else "; instructions already current)"))
    return ids


# ---------------------------------------------------------------- 5. company skills and per-agent desiredSkills
def library_keys(cid):
    _, lib = call(PC, "GET", f"/api/companies/{cid}/skills")
    return {s["key"] for s in (lib if isinstance(lib, list) else lib.get("skills", []))}


def skills(team, cid, ids):
    want_all = {k for a in team["agents"] for k in a.get("desiredSkills", [])}
    missing = want_all - library_keys(cid)
    if missing:
        src = (team.get("skillSource") or {}).get("import")
        if not src: raise RuntimeError("skills missing from the company library and no skillSource.import in team.json: " + ", ".join(sorted(missing)))
        call(PC, "POST", f"/api/companies/{cid}/skills/import", {"source": src})
        still = want_all - library_keys(cid)
        if still: raise RuntimeError("skills still missing after import (refused by the skill scanner?): " + ", ".join(sorted(still)))
        say(f"skills: imported {len(missing)} missing skill(s) from {src}")
    else:
        say("skills: every desired skill is in the company library")
    for a in team["agents"]:
        want = a.get("desiredSkills")
        aid = ids.get(a["name"])
        if want is None or not aid: continue
        _, cur = call(PC, "GET", f"/api/agents/{aid}/skills")
        if set(cur.get("desiredSkills") or []) == set(want):
            say(f'skills: {a["name"]} already has {len(want)} desired skill(s)'); continue
        call(PC, "POST", f"/api/agents/{aid}/skills/sync", {"mode": "replace", "desiredSkills": want})
        say(f'skills: {a["name"]} set to {len(want)} desired skill(s)')


def main():
    team = json.load(open(os.path.join(APP, "paperclip", "team.json")))
    litellm(team)
    login()
    co = company(team)
    instance_settings(team)
    ids = agents(team, co)
    skills(team, co["id"], ids)
    say(f"done. Open {ORIGIN} and sign in as {EMAIL}.")


if __name__ == "__main__":
    try: main()
    except RuntimeError as e: sys.exit("bootstrap failed: " + str(e))
