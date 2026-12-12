"""Night Shift stack runner: the only thing that holds the Docker socket.

Agents never touch Docker. They ask this service (internal network, bearer token) to run a fixed set of actions for the
Compose stack of THEIR project: validate, up, down, restart, ps, logs. Every `up` first validates the project's
docker-compose.yml and refuses anything that could reach outside the project (see check()). Each project is its own
Compose project (`docker compose -p <name>`): its own network, containers and volumes; nothing is shared.

The hub's projects/ and hosted/ folders are mounted at the SAME absolute path as on the host (HUB_HOST_PATH), so
relative bind mounts in a project's compose file resolve to real host paths for the Docker daemon.
"""
import json, os, re, subprocess, sys, tempfile, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HUB = os.environ["HUB_HOST_PATH"].rstrip("/")
TOKEN = os.environ.get("STACK_RUNNER_TOKEN", "")
PROJECTS = os.path.join(HUB, "projects")
PATHS = os.path.join(HUB, "hosted", "paths")
CADDYFILE = os.path.join(HUB, "hosted", "Caddyfile")
CADDY_ADMIN = os.environ.get("CADDY_ADMIN", "http://caddy:2019")
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
RESERVED = {"nightshift", "caddy", "paperclip", "litellm", "postgres", "mongo", "searxng", "status", "checks"}
BAD_FLAGS = ("privileged", "network_mode", "pid", "ipc", "uts", "userns_mode", "cgroup", "cgroup_parent", "cap_add", "devices",
             "security_opt", "sysctls", "volumes_from", "ports", "runtime", "device_cgroup_rules", "extra_hosts_host_gateway")
MAX_OUT = 20000


def sh(args, cwd=None, timeout=900):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr)[-MAX_OUT:]


def inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root + os.sep)


def check(name, pdir, cfg):
    """Return a list of reasons to refuse; empty list = fine."""
    why = []
    for svc, s in (cfg.get("services") or {}).items():
        def bad(msg): why.append(f"service {svc}: {msg}")
        for f in BAD_FLAGS:
            if s.get(f): bad(f"`{f}` is not allowed")
        if s.get("container_name") and not s["container_name"].startswith(name):
            bad(f"container_name must start with the project name `{name}`")
        for v in s.get("volumes") or []:
            if v.get("type") == "bind":
                src = v.get("source", "")
                if "docker.sock" in src: bad("the Docker socket cannot be mounted")
                elif not inside(src, pdir): bad(f"bind mount {src} is outside projects/{name}")
        b = s.get("build")
        if b:
            ctx = b.get("context", ".") if isinstance(b, dict) else b
            if not inside(ctx, pdir): bad(f"build context {ctx} is outside projects/{name}")
            df = b.get("dockerfile") if isinstance(b, dict) else None
            if df and os.path.isabs(df) and not inside(df, pdir): bad("dockerfile is outside the project")
        elif not s.get("image"):
            bad("needs `image` or `build`")
    for nname, n in (cfg.get("networks") or {}).items():
        if n and n.get("external"): why.append(f"network {nname}: external networks are not allowed")
    for vname, v in (cfg.get("volumes") or {}).items():
        if v and v.get("external"): why.append(f"volume {vname}: external volumes are not allowed")
    return why


def load(name):
    if not NAME_RE.match(name) or name in RESERVED: raise ValueError("bad project name")
    pdir = os.path.join(PROJECTS, name)
    # the factory's own file wins, so a repo's existing docker-compose.yml is never touched
    cf = os.path.join(pdir, "docker-compose.nightshift.yml")
    if not os.path.isfile(cf): cf = os.path.join(pdir, "docker-compose.yml")
    if not os.path.isfile(cf): raise ValueError(f"projects/{name}/docker-compose.nightshift.yml or docker-compose.yml does not exist")
    raw = open(cf).read()
    if re.search(r"^\s*(include|extends)\s*:", raw, re.M): raise ValueError("`include:` and `extends:` are not allowed")
    if re.search(r"(^|[\s\"'=])\.\./", raw): raise ValueError("paths with `../` are not allowed")
    # stdout only: compose prints warnings (for example "`version` is obsolete") on stderr and they must not end up in the JSON
    r = subprocess.run(["docker", "compose", "-p", name, "--project-directory", pdir, "-f", cf, "config", "--format", "json"], cwd=pdir, capture_output=True, text=True, timeout=60)
    code, out = r.returncode, (r.stdout if r.returncode == 0 else r.stdout + r.stderr)
    if code: raise ValueError("compose file is invalid:\n" + out)
    try: cfg = json.loads(out)
    except ValueError as e: raise ValueError(f"compose output is not valid JSON ({e}); first lines: {out[:200]!r}")
    why = check(name, pdir, cfg)
    if why: raise ValueError("refused:\n- " + "\n- ".join(why))
    return pdir, cf, cfg


def override(name, cfg, web):
    lines = ["services:"]
    for svc, s in cfg["services"].items():
        lines.append(f"  {svc}:")
        if not s.get("mem_limit"): lines.append("    mem_limit: 1g")
        if not s.get("pids_limit"): lines.append("    pids_limit: 512")
        lines.append(f"    labels: {{nightshift.project: {name}}}")
        # One package cache for every project (npm, pnpm, yarn, pip): libraries downloaded once are reused by every new container.
        lines += ["    volumes:", "      - nightshift-pkg-cache:/cache",
                  "    environment:", "      npm_config_cache: /cache/npm", "      npm_config_store_dir: /cache/pnpm-store",
                  "      npm_config_prefer_offline: 'true'", "      YARN_CACHE_FOLDER: /cache/yarn", "      PIP_CACHE_DIR: /cache/pip"]
        if svc == web:
            lines += ["    networks:", "      default: {}", "      nightshift-apps:", f"        aliases: [{name}-web]"]
    lines += ["networks:", "  nightshift-apps:", "    external: true", "    name: nightshift-apps",
              "volumes:", "  nightshift-pkg-cache:", "    external: true", "    name: nightshift-pkg-cache"]
    f = tempfile.NamedTemporaryFile("w", suffix=".yml", delete=False); f.write("\n".join(lines) + "\n"); f.close()
    return f.name


def caddy_reload():
    req = urllib.request.Request(CADDY_ADMIN + "/load", data=open(CADDYFILE, "rb").read(), method="POST",
                                 headers={"Content-Type": "text/caddyfile", "Origin": CADDY_ADMIN})
    urllib.request.urlopen(req, timeout=20).read()


def route(name, port, on):
    p = os.path.join(PATHS, name + ".caddy")
    if on:
        open(p, "w").write(
            f"\tredir /apps/{name} /apps/{name}/ 308\n\thandle_path /apps/{name}/* {{\n\t\treverse_proxy {name}-web:{port}\n\t}}\n"
            # Apps that use root-absolute URLs (/style.css, /api/x) would hit Paperclip instead: anything requested FROM the app's page
            # (its Referer) goes back to the app. Placed after the /apps/<name>/ rule, which therefore still wins for prefixed paths.
            f"\t@from_{name.replace('-', '_')} header_regexp ref Referer ^https?://[^/]+/apps/{name}([/?#]|$)\n\thandle @from_{name.replace('-', '_')} {{\n\t\treverse_proxy {name}-web:{port}\n\t}}\n")
    elif os.path.exists(p):
        os.remove(p)
    caddy_reload()


def act(name, action, body):
    pdir, cf, cfg = load(name)
    base = ["docker", "compose", "-p", name, "--project-directory", pdir, "-f", cf]
    web = body.get("service") or ("web" if "web" in cfg["services"] else None)
    port = int(body.get("port") or 3000)
    if action == "validate":
        return 200, "ok: the compose file passes the checks"
    if action in ("up", "restart"):
        sh(["docker", "volume", "create", "nightshift-pkg-cache"], timeout=30)   # the shared package cache (no-op when it exists)
        ov = override(name, cfg, web)
        base += ["-f", ov]
        if action == "restart": sh(base + ["down"], cwd=pdir, timeout=300)
        code, out = sh(base + ["up", "-d", "--build", "--remove-orphans"], cwd=pdir)
        os.unlink(ov)
        if code: return 500, out
        link = ""
        if web:
            route(name, port, True); link = f"\npublished at /apps/{name}/ (service {web}, port {port})"
        return 200, out + link
    if action == "down":
        code, out = sh(base + (["down", "-v"] if body.get("volumes") else ["down"]), cwd=pdir, timeout=300)
        route(name, 0, False)
        return (200 if not code else 500), out
    if action == "ps":
        code, out = sh(base + ["ps", "-a"], cwd=pdir, timeout=60); return 200, out
    if action == "logs":
        svc = body.get("service"); args = ["logs", "--no-color", "--tail", str(int(body.get("tail", 100)))] + ([svc] if svc else [])
        code, out = sh(base + args, cwd=pdir, timeout=60); return 200, out
    return 404, "unknown action"


class H(BaseHTTPRequestHandler):
    def reply(self, code, text):
        b = text.encode(); self.send_response(code); self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        self.reply(200, "ok") if self.path == "/health" else self.reply(404, "not found")

    def do_POST(self):
        if not TOKEN or self.headers.get("Authorization") != f"Bearer {TOKEN}": return self.reply(401, "unauthorized")
        m = re.match(r"^/stacks/([^/]+)/([a-z]+)$", self.path)
        if not m: return self.reply(404, "use POST /stacks/<project>/<validate|up|down|restart|ps|logs>")
        n = int(self.headers.get("Content-Length") or 0)
        try: body = json.loads(self.rfile.read(n) or b"{}")
        except Exception: return self.reply(400, "body must be JSON")
        try: code, out = act(m.group(1), m.group(2), body)
        except ValueError as e: code, out = 422, str(e)
        except subprocess.TimeoutExpired: code, out = 504, "timed out"
        except Exception as e: code, out = 500, f"{type(e).__name__}: {e}"
        print(f"{m.group(1)} {m.group(2)} -> {code}", flush=True)
        self.reply(code, out)

    def log_message(self, *a): pass


if __name__ == "__main__":
    if not TOKEN: sys.exit("STACK_RUNNER_TOKEN is empty")
    print("stack runner on :8090, hub at", HUB, flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8090), H).serve_forever()
