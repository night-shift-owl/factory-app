"""Keeps opencode's model list in step with LiteLLM, so a model added in the LiteLLM UI
shows up when you create an agent in Paperclip (opencode adapter) with no manual edit.
Every INTERVAL seconds: ask LiteLLM for its chat models, rewrite provider.litellm.models in the
shared opencode.json (in place, only when something changed). Paperclip re-reads it within ~1 minute."""
import json, sys, os, time, urllib.request

URL = os.environ.get("LITELLM_URL", "http://litellm:4000")
KEY = os.environ["LITELLM_MASTER_KEY"]
OUT = os.environ.get("OPENCODE_JSON", "/out/opencode.json")
INTERVAL = int(os.environ.get("INTERVAL", "15"))
NON_CHAT = {"embedding", "rerank", "image_generation", "image_edit", "audio_transcription", "audio_speech", "moderation", "video_generation", "ocr", "search"}


def chat_models():
    req = urllib.request.Request(f"{URL}/model/info", headers={"Authorization": f"Bearer {KEY}"})
    data = json.load(urllib.request.urlopen(req, timeout=10))["data"]
    names = set()
    for m in data:
        mode = (m.get("model_info") or {}).get("mode")
        if mode in NON_CHAT or "embed" in m["model_name"].lower():
            continue
        names.add(m["model_name"])
    return sorted(names)


def sync():
    names = chat_models()
    cfg = json.load(open(OUT))
    cfg.pop("model", None)        # no pinned default: agents choose their model in Paperclip
    cfg.pop("small_model", None)
    models = {n: {"name": n, "limit": {"context": 128000, "output": 16000}} for n in names}
    if cfg["provider"]["litellm"].get("models") == models and "model" not in cfg:
        return False
    cfg["provider"]["litellm"]["models"] = models
    with open(OUT, "r+") as f:    # in place: the file is bind-mounted into other containers
        f.seek(0); f.truncate(); f.write(json.dumps(cfg, indent=2) + "\n")
    print("opencode models:", names or "(none)", flush=True)
    return True


WORKER = os.environ.get("WORKER_JSON", "/out/opencode-worker.json")
WORKER_INSTRUCTIONS = ["/hub/standards/packs/house/rules/factory-playbook.md", "/hub/standards/packs/house/rules/factory-decisions.md"]


def sync_worker():
    """Worker agents (builder, tester, ...) get the same models but a LIGHT prompt: only the rule files they need;
    they read what they need on demand. Keeps parallel agents under the free tier's token-rate limit."""
    cfg = json.load(open(OUT)); cfg["instructions"] = WORKER_INSTRUCTIONS
    new = json.dumps(cfg, indent=2) + "\n"
    try: old = open(WORKER).read()
    except FileNotFoundError: old = ""
    if new != old:
        with open(WORKER, "w") as f: f.write(new)
        print("worker config written", flush=True)


ROLES_DIR = os.environ.get("ROLES_DIR", "/out/opencode")


def sync_roles():
    """One config per role (what it may edit, run and load); see roles_config.py. Each role loads only the rule files it needs."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import roles_config
    base = json.load(open(OUT))
    os.makedirs(ROLES_DIR, exist_ok=True)
    for role, cfg in roles_config.build(base, WORKER_INSTRUCTIONS).items():
        path = os.path.join(ROLES_DIR, role + ".json"); new = json.dumps(cfg, indent=2) + "\n"
        try: old = open(path).read()
        except FileNotFoundError: old = ""
        if new != old:
            with open(path, "w") as f: f.write(new)
            print("role config written:", role, flush=True)


while True:
    try:
        sync(); sync_worker(); sync_roles()
    except Exception as e:  # LiteLLM restarting etc.: try again next round
        print("model-sync:", e, flush=True)
    time.sleep(INTERVAL)
