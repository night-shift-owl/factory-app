# Night Shift 🦉 — factory-app

The infrastructure that runs the Night Shift software factory: Paperclip (control plane), LiteLLM (the only way to a model), Postgres, SearXNG, Caddy, the stack runner, the browser-checks container, the headless browser (Playwright MCP), the status reporter and the Factory Floor reporter. The agents never see this repo: they work in the sibling repo **factory-hub** (mounted at `/hub`).

```
software-factory/
  factory-app/   this repo (commits by Vighnesh Chavan)
  factory-hub/   what the agents read (commits by night-shift-owl)
```

## You need BOTH repos, side by side
The factory only works with both repos cloned into the same parent folder: factory-app runs the services, and they mount `../factory-hub` (agents' scripts, rules, projects, run logs) at `/hub`. Without the hub the agents have no tools and nothing to work in.
```bash
mkdir software-factory && cd software-factory
git clone https://github.com/night-shift-owl/factory-app.git
git clone --recurse-submodules https://github.com/night-shift-owl/factory-hub.git   # private: needs the bot's GitHub token
```
The hub folder can live elsewhere: set `HUB_DIR=/path/to/factory-hub` in `.env`. `scripts/cloud-setup.sh` clones the hub for you when it is missing (with `GITHUB_PAT`).

## Factory Floor reporting (buildathon big screen)
Set two values in `.env`, then `docker compose up -d floor-reporter`:
```
FACTORY_FLOOR_URL=http://SERVER:8787      # with the port; /v1/events is added
FACTORY_FLOOR_TOKEN=<team token>
```
The `floor-reporter` service (`tools/floor.py`, a timer, not an agent) sends the stages when a new task starts, a heartbeat every 60 s (a scheduler thread guarantees one even if the report cannot be built), and `done` once the task's change is merged. Only tasks created after the URL and token are set are reported, so old test tasks never send `done`. Every message and the server's answer is recorded in the hub: `runs/_floor/events.jsonl`. Follow it live: `docker compose logs -f floor-reporter`.

## Set it up anywhere (cloud VM, laptop)
Needs Docker and git. Get an NVIDIA NIM API key at https://build.nvidia.com first: it is the only model access the factory uses.
```bash
git clone <this repo> factory-app && cd factory-app
bash scripts/setup.sh       # creates .env from .env.example and generates the passwords/secrets
# edit .env and fill:
#   NVIDIA_API_KEY         required: saved as the LiteLLM credential `nvidia-nim`
#   GITHUB_PAT             the bot's token (clones the private hub, pushes agent work)
#   NPM_THERIXAI_TOKEN     Sunset UI registry (or NPM_THERIXAI_PASSWORD)
#   POTATO_ACCESS_TOKEN    Potato app registration
#   FACTORY_PUBLIC_URL     only on a server (e.g. https://factory.example.com)
bash scripts/cloud-setup.sh
```
`cloud-setup.sh` clones the hub next to this folder, starts everything, then builds the Paperclip instance from files in git: the LiteLLM credential `nvidia-nim` (from `NVIDIA_API_KEY`) and the models in `paperclip/team.json`, the company, the 8 agents (`paperclip/team.json`), their prompts (`paperclip/roles/*.md`, `paperclip/agent-instructions.md`) and their tool rights (`paperclip/roles_config.py`). Re-run it after changing any of those or after adding the key: it creates what is missing and updates the rest. With `NVIDIA_API_KEY` empty it still starts, but skips the credential and models (add them in the LiteLLM UI, credential name `nvidia-nim`).

## Where things are
| Path | What |
|---|---|
| `paperclip/team.json` | the agents: role, model, reporting line, prompt file |
| `paperclip/roles/`, `agent-instructions.md` | the agents' prompts |
| `paperclip/roles_config.py` → `paperclip/opencode/*.json` | per-role tool rights (what each may edit, run, load), written by `model-sync` |
| `scripts/paperclip-bootstrap.py` | builds/updates the Paperclip instance from the above |
| `scripts/agent-key.sh` | the restricted LiteLLM key agents use (free open models only, rate-capped) |
| `stack-runner/`, `checks/`, `status/` | per-project Docker stacks, browser checks, status reporter |
| `docs/` | plans and notes for the people who maintain the factory |

Open models only (NVIDIA NIM through LiteLLM). Secrets live only in `.env` (git-ignored).
