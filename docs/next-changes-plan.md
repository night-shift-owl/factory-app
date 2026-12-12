> HISTORICAL: written while the factory still used the AI-DLC engine. The engine was removed on 11 Dec; the flow is now described in the hub rule factory-playbook (work/, runs/, ns.py stage/log).

# Night Shift: proposed next changes (plan only, nothing here is built yet)

Written 11 Dec 2026 after the first end-to-end Paperclip + AI-DLC test (COD-4/COD-5), then re-read against the slides and the talk (`docs/software-factory-session.md`, `docs/factory-meeting-transcript.txt`) so the plan targets what Saturday actually judges. Hidden tests are out of scope here.
The BUILD STATUS table below says what now exists. Section 0 is the Saturday-critical work; sections 1 to 6 are the earlier items, now re-ranked in "Suggested order".
"Decision" lines are things only you (or Varun) can answer.

## BUILD STATUS (11 Dec, evening): what is built and how far it was tested

"Tested" below means exercised for real, without a model run unless stated. Nothing here has had a full agent run yet (that is the next step).

| Item | What exists | Tested |
|---|---|---|
| **2b** one public address | `FACTORY_PUBLIC_URL` in `.env`; passed to Paperclip (as its public URL too), the agent, the checks service; `publish-app.sh`, `stack.sh`, the rules and the agent instructions use it, nobody types `localhost:3100` any more | env reaches the container; link printing checked. Not tried with a second address |
| **Per-project Docker stacks** | `stack-runner/` service (the only holder of the Docker socket), `scripts/stack.sh up/down/ps/logs/validate/restart`. Each project is its own Compose project, web service published at `/apps/<name>/` through Caddy | up, ps, publish, down verified; 8 unsafe compose files refused (privileged, ports, docker socket, host path, `../`, unlisted image, host network, foreign container name), missing token refused, reserved names refused |
| **S1** brownfield / "fork this repo <url>" | `scripts/fork-project.sh <url> [name] [--no-fork]`: forks under the bot account, adds the fork to the hub as submodule `projects/<name>`, branch `night-shift/<name>-<date>`, night-shift-owl identity, run start, test baseline, prints one `RESULT` line. The agent then posts one comment ("forked, added as projects/<name>, N tests pass, starting AI-DLC with reverse engineering") and runs `aidlc engine orchestrate next --scope express --project-type brownfield "<request>"` (reverse engineering is its first working stage; first AI-DLC run on that code only). If the fork is refused it says why and continues on a clone | submodule add + branch + baseline verified on a local repo and on a real public repo (111 tests counted); fork-refused fallback verified with a bad token. **Real fork tested 11 Dec on the bot account `night-shift-owl`** (forked a small public repo, added as submodule, pushed the branch to the fork; test fork `night-shift-owl/is-number` can be deleted). Reverse engineering as the first stage is documented in AI-DLC's stage file, not yet seen running |
| **S2** status reporter | `status-reporter` service (every `STATUS_INTERVAL` s, default 180), template `status/template.txt` (edit it when Saturday's format arrives), POSTs to `STATUS_URL` as text or JSON, always writes `runs/status/` | numbers verified against git, tests, Paperclip DB, LiteLLM; a POST to a local receiver verified. No real central URL yet |
| **S3** change request | rule in the playbook and the agent instructions: a new user comment is a change request, log to `changes.md`, update requirements, re-check | **instructions only, never exercised** |
| **S4** fewer human stops | one question card per task, defaults as written assumptions, human inputs counted from Paperclip's database and shown in the status and run report | counting verified; the agent's behaviour untested |
| **S5** checks | `scripts/ns.py check` (judges what this run changed, so a forked repo's old failing tests, fixture keys and old UI problems do not block it): tests vs baseline (regression), secrets scan (files + git history + known factory secrets), tests deleted/skipped/weakened, phone + desktop screenshots, console errors, accessibility (axe), speed budget, Playwright user journeys from `projects/<name>/e2e` (browser kit = `checks` service). Roles: `ns-tester` (from the ticket, not the code), `ns-reviewer` (different model, never edits), `ns-researcher`, `ns-runner` | full chain run on a demo project in its own stack: all six checks passed; deliberate leaks and skipped/removed tests were caught. Sub-agent call verified through Paperclip's opencode with a different model. **Tester and Reviewer have not been run by a model yet** |
| **S6** open models only | `scripts/ns.py models [--enforce]` fails on any non-open model; agents use a restricted key (`scripts/agent-key.sh`: three aliases, rate cap, no admin) instead of the master key; aliases `factory-default` (Nemotron Ultra), `factory-fast` (Inkling mini), `factory-embed` (2048-d) | key can call allowed models, is refused on a closed model and on admin calls; guard reports "5 configured, all open". A dollar budget is meaningless on free models, so tokens are counted and requests rate-capped |
| **S7** trail + control screen | `runs/<project>/` (start, tests, checks, ui, report, decisions, changes), `runs/status/` (latest + history), **control screen at `/status/`** (live line, tiles, checks, screenshots, run report, history, links to Paperclip and LiteLLM) | rendered and screenshotted with real data |
| **Sub-agents** | `agents/ns-*.md`, linked into opencode's global config by `scripts/opencode-global-setup.sh` | researcher called from the main agent on `factory-default` -> `factory-fast` via LiteLLM, answered with a source |
| Agent instructions | `paperclip/agent-instructions.md` (copy in the hub), saved to Paperclip through its API as a new revision | read back |
| Standards memory | stale lines fixed ("cannot register", MUI), `factory-playbook` rule added, mirror refreshed by `standards-sync.sh` | grep clean |

Still not done: a full agent run end to end (questions card -> requirements -> tester -> build -> stack -> checks -> reviewer -> done, with a mid-run change comment); Sunset install (needs the registry token in `.env`); `--fork` with a write token; Qdrant/searxng project templates (the playbook names them, no template files yet); Saturday's real status URL and format.

## 0. What Saturday asks for (from the slides and the talk)

- **Morning:** build the factory: agents, checks, status reports. **Afternoon (about 2 to 3 pm):** a problem statement and **a codebase to fork** are handed over. The factory works alone. **Hands off the code.** You may watch, restart and answer its questions, but human input is **counted**. **A change request arrives mid-run** and must be absorbed. The feature needs no AWS or GCP; it runs locally.
- **At run time:** free or open models only (no Claude, no Opus). **Leave a trail:** commits, logs and cost for every run.
- **Status report to a central URL every few minutes** (curl; final format and URL come Saturday morning). Draft: `task 3 of 7`, `station`, `tests 14 of 16 passing`, `commits`, `cost so far`, `stuck on`. Written by the factory from the run's own numbers; if it stops reporting, that shows.
- **Judged, in weight order:** 1 feature works (hidden tests; ignored here) and nothing built earlier breaks, 2 company standards and the full build process, 3 runs alone, 4 agent team with clear handoffs, 5 checks itself, 6 knows the code, 7 cost and time, 8 control screen (how you run and watch it, including what the gates decided).
- **Checks the slides name:** built the right thing, works end to end (unit tests and real user journeys), looks right on desktop and phone, broke nothing, safe (no leaked keys), fast enough, follows our rules (Potato, Sunset UI), ships safely. Roles: Manager, Builder, Tester (writes tests from the ticket, **not from the code**), Reviewer. "Nobody marks their own homework." Every rule needs three answers: what it is, where it is written, who checks it.

### Coverage today versus what is missing

| Criterion | In the hub today | Missing (plan item) |
|---|---|---|
| 1 Works, nothing broken | AI-DLC express build and test stage | Run the existing test suite before and after a change; a browser test kit for phone, desktop, real clicks, accessibility and speed (**S5**) |
| 2 company standards | Potato reference and rule; standards as one file per rule | Sunset UI content (blocked on you); a named checker for every rule (reviewer agent, login test, screenshot check, no-tests-no-merge, secrets scan) (**S5**, item 1) |
| 3 Runs alone | Human gates at every stage, 7 requirement questions, approvals by hand | **Buildathon mode** that answers its own questions and asks a person only when truly blocked (**S4**) |
| 4 Agent team | One agent, AI-DLC's built-in personas inside it | Manager, Builder, Tester, Reviewer with written handoffs; tester not the builder (item 5, **S5**) |
| 5 Checks itself | Build and test stage inside AI-DLC | Independent reviewer, loop back on failure, reward-hacking check (**S5**) |
| 6 Knows the code | Not exercised: the first runs were greenfield, so AI-DLC skipped reverse engineering | **Brownfield path**: fork, read the repo, record what it found before changing anything (**S1**) |
| 7 Cost and time | LiteLLM spend log, per-project keys, `scripts/cost-report.sh` | Per-run token and time budget; the cost and minutes in the status report and the run report (**S2**, **S7**) |
| 8 Control screen | Paperclip UI and LiteLLM UI | One page showing the live status report, gates and decisions, cost, and links (**S7**) |

### New items for Saturday

- **S1. Brownfield path.** Given a repo URL: fork it under the bot account, add it as `projects/<name>`, run AI-DLC on an existing codebase scope (including **reverse engineering**, which writes down what the code does), record a test baseline, work on a branch, commit as `night-shift-owl`, open a pull request on the fork (where the result goes is open question OQ-9). Replaces "make a todo app from nothing" as the main flow; the greenfield flow stays for demos.
- **S2. Status reporter.** A small service (compose, a loop every few minutes) that builds the report from a template file (`status/template.txt`, so a new format is a file edit) and posts it with curl to `STATUS_URL` from `.env`. Numbers come from the run, never from an agent's words: tasks done of total and current stage (Paperclip + AI-DLC state), tests passing (last test run), commits (`git rev-list --count`), cost (LiteLLM), stuck on (task `in_review` or `blocked` and why). Keeps posting when idle.
- **S3. Change request mid-run.** Decide how it arrives (a comment on the running task is the natural fit: it wakes the agent) and how AI-DLC absorbs it (a scope change at a gate). Test it with a dummy change on a sample repo before Saturday.
- **S4. Buildathon mode (fewer human stops).** **Decided: a person answers** (not a product-owner agent). Human input is measured, so the factory must ask as few questions as possible: use the factory-decisions rule so nothing already decided is asked, offer the recommended option first, pick sensible defaults and record them as assumptions, and ask only what changes the result. Count the questions asked and report the number in the run report (S7). (A product-owner agent stays an option if the count turns out to hurt.) Also decide how far to automate AI-DLC's stage gates (it supports an autonomous construction choice; the human-presence guard exists on purpose, so do not switch it off without a decision).
- **S5. Checks harness.** Chromium and Playwright inside the Paperclip container for: phone and desktop screenshots, real clicks through the main journeys, keyboard and contrast checks, a response-time budget. The **Tester** writes tests from the ticket text only; the **Reviewer** is a different agent with different instructions (ideally a different model) and checks the diff against the standards and the screenshots. A secrets scanner (simple script over the diff). A regression run of the old tests. Failures send the work back, never forward. Checks for reward hacking (tests edited or deleted to pass).
- **S6. Free-models guard.** In LiteLLM keep an allow-list of open or free models only; no Anthropic or OpenAI route and no Claude key anywhere in the stack; per-run token budget enforced by a project key. Claude Code as an adapter is fine only if it talks to an open model through LiteLLM.
- **S7. Trail and control screen.** Every task ends with commits, an AI-DLC record, a LiteLLM cost slice and a **run report** (tokens, minutes, commits, human questions asked, gates passed or failed, decisions) written as markdown into the hub. A tiny status page served by Caddy at `/status` shows the latest status report, the run report and links to Paperclip and LiteLLM.

Out of scope for Saturday per the talk: AWS or GCP, production deployment steps, hidden tests. That moves items 2, 2b and 3 below to "after Saturday unless the problem needs them" (the codebase and stack are given on the day).

## What the hub already knows (honest status, updated after the first batch of changes)

Done on 11 Dec (all tested where marked):
- **Potato:** the official reference is saved, a rule summarises it, and tested login snippets exist for Node/Express and FastAPI (`standards/packs/house/snippets/potato/`; the PKCE code is checked against the RFC 7636 test vector, the HTTP calls follow the reference but were not run against a registered app).
- **Sunset UI:** the official `llms.txt` (index and rules) and `llms-full.txt` (every component, 800 KB) are saved under `references/sunset-ui/`, plus a 7 KB `QUICKSTART.md` written from them (install, wiring, hard rules, a page, a todo list, a sign-in page, testing, lint).
- **Docs on demand, not in context:** `scripts/docs.py` searches and reads Sunset and Potato docs section by section, and `scripts/docs_mcp.py` exposes the same as an MCP server (`hub-docs`, tools `docs_search`, `docs_read`, `docs_list`). Tested end to end: opencode shows it connected, and a real model call searched, read two sections and answered correctly in about 15,000 tokens. Chosen after checking current practice: a short index in context, retrieval of snippets for detail, and the essentials kept in the quickstart because small fixed docs work better in the prompt than behind a tool.
- **Search for agents:** `scripts/search.sh` (SearXNG, top 5) and `scripts/fetch.sh` (page as text), tested inside the agent's container.
- **Factory decisions rule:** one file that lists what is already decided (login, UI, database, LLM, search, default stack, publishing) and how to ask the rest (recommended option first, a reason, no asking what is decided). Synced into AI-DLC memory.
- **Sunset UI install needs a token:** the package is on a private registry (`npm.therixai.com`). `.env` now passes `NPM_THERIXAI_TOKEN` (or the CI account password) into the agent container and `scripts/npm-login.sh` writes `~/.npmrc`. **Untested against the real registry; needs a token from you.**

Still open:

| Topic | Gap |
|---|---|
| Sunset token | You need to put a registry token in `.env` (see below), then `docker compose up -d`. Until then the agent cannot install the package. |
| Sunset official MCP | Sunset ships its own MCP server (component docs, tokens, rules, pattern search and a **lint tool** that checks a `.tsx` file). It is private and runs from a checkout of the Sunset repository, which we do not have. Ask for the repo or `packages/sunset-mcp`; meanwhile the package's own ESLint rules cover the lint part. |
| Potato registration | An agent cannot register an app; options in item 1. |
| Databases | One shared Mongo; per-project stacks need Docker access (item 2). |

## 1. Bake Sunset UI and Potato into the hub (so agents never browse)

Goal: an agent building a login screen or a page should find everything in `/hub/standards`, with copy-paste snippets, and never open a link.

- **Sunset UI** (docs now in the hub; see status above). Original note: I needed the docs as text. Any one of: (a) save each docs page as Markdown or PDF and drop the files in a folder I can read; (b) the npm package name plus the Storybook or README; (c) a repo link I can clone. Whichever you pick, I will turn it into `standards/packs/house/references/sunset-ui/` (components, props, install, theme) plus a short rule with 3 or 4 working snippets (app shell, form, table, dialog). Also confirm how the package is installed (public npm, or a private registry that needs a token).
- **Potato**: add a ready-made, tested snippet set next to the reference: PKCE helper, `/auth` redirect, callback + token exchange on the server, refresh rotation, logout, token verification via JWKS. Put it in `standards/packs/house/snippets/potato/` so the agent copies instead of inventing.
- Add a hard rule to the agent: "Do not open Sunset or Potato links; if something is missing from `/hub/standards`, ask the user."
- Re-run `scripts/standards-sync.sh` so the summary reaches AI-DLC memory.

**Potato app registration: verified on 11 Dec** (a signed-in browser session, one test app, non-production):
- `POST /auth/applications` with `name` and `environment: non_production` and a Bearer access token returns `201`, `approvalStatus: approved`, a `clientId` and a 64-character `clientSecret` (shown once). Production needs a business reason, authorised URLs and admin approval; I did not create one.
- **Callback URLs are enforced, and the public docs do not say so.** The registration form has "Callback URLs (optional): only registered callback URLs will be accepted during the authorization code flow". Tested: an unregistered `redirect_uri` gets `400 redirect_uri does not match registered callback URLs`; a registered one proceeds. They can be added after registration: `PATCH /auth/applications/<appCode>` with `{"callbackUrls": [...]}` returns 200. `GET /auth/applications` lists your apps (fields include `callbackUrls`, `allowedScopes`, `grantTypes`, token lifetimes, `rateLimitPerMinute`).
- **The token that worked** was the portal's own access token: issued to the portal's client, role `user`, scope `openid profile email`, lifetime **7 days** (the docs say 1 hour for normal apps). It is kept in the browser's local storage as `potato_access_token`.
- Built: `scripts/potato-register-app.sh <project> <callback-url>` (registers, sets the callback, writes the credentials to the project's git-ignored `.env`, never prints the secret) and the env pass-through `POTATO_ACCESS_TOKEN`. The API calls it makes were verified by hand through the browser; **the script itself has not been run end to end** (the token would have had to be printed), only its syntax and its missing-token branch.
- Remaining question for Varun: a way to get a token without a person logging in (a service account), or whether a person pasting the portal token weekly is acceptable. Hackathon workaround: open the portal signed in, copy `localStorage.potato_access_token` into `.env` as `POTATO_ACCESS_TOKEN` (valid 7 days, treat as a secret: it acts as you).
- A test app named `night-shift-registration-test` now exists in your Potato account (callback `http://localhost:3100/apps/test-app/auth/callback`); archive it in the portal when you like.

## 2. A separate Docker stack for every project (decided 11 Dec)

Decision: each project is an individual project with its own Docker Compose stack on the host Docker (like `aimlservice` or `contextengine` today). No Docker-in-Docker. The agent must therefore be able to start containers on the host, but only its own.

**Restricted stack runner** (chosen over mounting the Docker socket into the agent container, which would let an agent stop or delete every other stack on the Mac):
- A tiny service holds the Docker socket; the agent never gets it. The agent calls it over the internal network with a fixed set of actions: `up`, `down`, `ps`, `logs`, `restart` for **a stack named after its own project**, from `projects/<name>/docker-compose.yml`.
- Before `up` it validates the compose file and **refuses**: `privileged`, `network_mode: host`, `pid`/`ipc: host`, mounts of the Docker socket or of any path outside `projects/<name>/`, `cap_add`, published ports outside the project's allotted range, container names that don't start with the project name, and images from unexpected sources unless allow-listed.
- It runs `docker compose -p <name> ...` so every project is its own Compose project (the screenshot's layout), with its own network and named volumes. Nothing is shared between projects.
- It returns the web port, so the existing Caddy route (`/apps/<name>/`) points at the project's container instead of a process inside the agent container.
- Per-project secrets (database passwords) are generated into a git-ignored `.env` in the project folder, never committed, never printed.

Convention every project follows (goes into the agent's instructions and the standards):
- `projects/<name>/docker-compose.yml` with only the services the requirement needs: the web app plus, as needed, `mongo`, `qdrant` (vector search), `searxng` (if the app itself searches the web), `redis`/`postgres` only if the request names them. Each with its own named volume.
- Defaults decided: **React + Node (Express), MongoDB for data, Qdrant for vectors** (see below).
- A short "how to run" in the project README so a person can restart it with `docker compose up -d`.

Not built yet. Until it is, the agent can still write the compose file but cannot start it, and falls back to the shared Mongo for the database.

### Default stack and the lightweight vector database / embedding model (researched)
- **Decided defaults:** Node.js + React (Vite), MongoDB, Qdrant when vectors are needed.
- **Vector DB, lightweight options found:** sqlite-vec is the smallest (about 168 KB, in-process, brute-force only), Chroma and LanceDB are in-process but each pull a few hundred MB of Python packages, and Qdrant is a small server that handles filters and larger sets well. Qdrant fits the "own container per project" model and is your choice; keep it, with sqlite-vec as the option for a tiny app that only needs a few thousand vectors. (Sources are secondary benchmarks that disagree on numbers.)
- **Embeddings:** all calls go through LiteLLM as the public name `factory-embed`. Tested on your free NVIDIA tier: `nvidia/nemotron-3.5-embed-1b` works (1B model, 2,048-number vectors); the other NVIDIA embedding models I tried (`llama-3.2-nv-embedqa-1b`, `embed-qa-4`, `arctic-embed-l`, `nv-embedqa-mistral-7b`) are **not enabled** for your account. If hosted embeddings are ever unavailable, the offline fallback is a small container in the project stack running `bge-small-en-v1.5` (33M parameters, 384 numbers per vector, MIT licence) through Hugging Face's text-embeddings server; `all-MiniLM-L6-v2` (22M) is the smallest but retrieves worse.
- To do: add `factory-embed` to LiteLLM pointing at the NVIDIA model; app stacks read `EMBED_MODEL=factory-embed`.

## 2b. One public base URL, set per environment in `.env`

Seen in testing: the agent writes `http://localhost:3100/apps/<name>/` into the requirements and its replies. That works on your laptop only. On EC2 or any cloud host the same app will sit behind a different address (a domain, or a forwarded port), and the agent must not have that baked in.

Proposal:
- One variable in the hub's `.env`: `FACTORY_PUBLIC_URL` (laptop: `http://localhost:3100`; cloud: for example `https://factory.example.com`). It is the only place the address is written.
- Docker Compose passes it into the Paperclip container (so the agent can read it as an env var) and into Paperclip itself (`PAPERCLIP_PUBLIC_URL` takes the same value, so there is one setting, not two).
- The agent's instructions stop naming `localhost:3100`. They say: "The link to an app is `$FACTORY_PUBLIC_URL/apps/<name>/`. Never type a hostname or port yourself, and never put one in code."
- `scripts/publish-app.sh` prints the link from the same variable and checks it works from inside the stack.
- Apps stay base-path independent: relative URLs in the browser code (already a rule), and anything that needs an absolute address (for example the Potato `POTATO_REDIRECT_URI`) is built at start-up from `FACTORY_PUBLIC_URL` plus `/apps/<name>/...`, never written into source.
- Moving to the cloud then needs only: set `FACTORY_PUBLIC_URL`, open the port or point a domain at the machine, and (for a domain) add TLS in Caddy. The local setup is unchanged: same address and port.
- Things to settle for the cloud case: HTTPS (Caddy can get certificates automatically for a real domain), which ports the security group exposes (only 443/80, never 3100 raw and never the Paperclip admin to the internet without login), and a Potato redirect address registered for the cloud domain.

## 3. Search for agents, and search inside the apps they build

- **For agents:** add `scripts/search.sh "<query>"` that calls SearXNG and prints only the top 5 as `title | url | snippet`. About 10 lines, saves tokens on every lookup. Optionally expose it as an opencode MCP tool later.
- **Docs fetcher:** a matching `scripts/fetch.sh <url>` that returns a page as plain text (public pages only) for when search finds the answer.
- **For apps that need search** (a search engine, a Perplexity-style app, RAG): the agent adds a **project-specific SearXNG container** to that project's compose file, from a template in `standards/templates/searxng/` (settings with JSON output on, limiter off, secret key from `.env`). The app reads `SEARXNG_URL`. Same idea for **Qdrant** (RAG) and an embedding model through LiteLLM (`factory-embed`). Rule of thumb in the instructions: "requirement mentions search, RAG or knowledge base, so add these containers".
- Agents never use the factory's SearXNG for the app at run time (the factory one is a dev tool and may be shut down).

## 4. Agent behaviour fixes found in testing

- The agent must ask requirement questions as Paperclip cards, show documents in the side panel, and never approve its own gates. Instructions updated; **still untested end to end** (needs a full pass: questions, requirements doc, build, publish link, done).
- Observed: the agent offered stack options that disagree with the hub defaults (Python/FastAPI versus Node/Express). Decide the factory default stack and put it in `AGENTS.md` as "default unless the requirement says otherwise".
- Observed: the model sometimes calls the Paperclip API with the wrong payload and retries several times. Add a worked example of each interaction payload (`ask_user_questions`, `request_confirmation`, document PUT) to the agent's instructions or to a hub file it can `cat`.
- Check that a **requirements document** attached to a task is picked up (read via the API, copied to `aidlc/.../knowledge/documents/`). Not tested.
- Token cost: first runs used millions of tokens, mostly from loops and a fixed 11k-token context per step. After the fixes, measure tokens per task with `scripts/cost-report.sh` and set a LiteLLM budget per project key (`scripts/project-key.sh`).

## 4b. Don't ask what the hub already decided; mark the recommended option

Seen in testing: the agent asked the user about login, UI library, database and publishing, all of which the hub already fixes. Those answers should come from the hub, not from the user.

**A. A "factory decisions" file the agent reads before asking anything** (`standards/decisions.md`, also synced into AI-DLC memory). One line per decision; the agent records them in the requirements as "Given by the hub" and never turns them into questions:

| Topic | Decision (given by the hub) |
|---|---|
| Login | Potato (OAuth 2.0 + PKCE), only if the app needs a login |
| UI library | Sunset UI |
| Database | MongoDB, one container per project in its own compose file; Postgres/Redis only if the requirement asks for them |
| Vector database | Qdrant, per project, only if the app needs search or RAG |
| Web search inside an app | SearXNG container in that project's compose file |
| LLM calls inside an app | the factory's LiteLLM gateway (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`); embeddings via `factory-embed` |
| Default stack | decide (see "Decisions I need" below), used when the requirement says nothing |
| Run and publish | built and started locally, published at `/apps/<name>/` |
| Standards | tests required, no secrets in code, commits as night-shift-owl |

The user can still override one by saying so in the requirement ("use Postgres"); an explicit requirement beats a default.

**B. When a question must be asked, put the recommended answer first and label it.**
- The first option is the hub's or AI-DLC's recommendation, labelled `(Recommended)` when the agent chose it, or `(Given by the hub)` when it comes from the decisions file.
- Every question gets a short "why" line under the prompt, so the user sees the reasoning without opening a file.
- Questions the hub already answers are shown as a single read-only summary ("Already decided: Potato login, Sunset UI, MongoDB ...") with one "Change any of these?" question at the end, instead of one question each.
- Implementation: add both rules to the agent's instructions plus a worked `ask_user_questions` example payload with the recommended option first; mirror them as an AI-DLC memory rule so the engine's own question wording is reordered the same way.

## 5. A big agent that can call small agents (like Claude Code's sub-agents)

**Requirement (from the user):** the project goes to one **bigger agent on a stronger model**. That agent can **invoke smaller agents on cheaper, faster models** for specific jobs, such as research, editing setup code, running the app and its tests, or reviewing. Think of how Claude Code hands work to its sub-agents, then gets a short answer back. Goals: better quality where it matters, lower cost and time where it doesn't, and shorter context for the big agent.

Two ways to get there. They can be combined.

**A. Inside one run (the Claude Code style, preferred first).** The big agent starts a sub-agent as a tool call, the sub-agent works with its own small context and its own model, and only a short result comes back.
- opencode supports this: agents defined in `.opencode/agents/*.md` with `mode: subagent` can be called by the main agent. AI-DLC already ships 14 of them (developer, quality, architect, ...), and its docs say each agent's model can be set separately (`aidlc config models --agent <name> --model <id>`).
- To do: add our own small sub-agents (`researcher`, `coder`, `runner-tester`, `reviewer`), each with a cheap model alias from LiteLLM, a narrow tool list and a one-paragraph brief. Put them in the global opencode config, because Paperclip ignores the project's `.opencode/` folder (see the README note).
- Open question to test first: does opencode's sub-agent call work through Paperclip's `opencode run`, and do per-agent models route through LiteLLM? Not tested.
- The Claude Code adapter has the same idea built in (its Task tool). Same design, different file format, only if we use that adapter.

**B. As separate Paperclip agents (heavier, visible in the UI).** Each agent has its own model, instructions and cost. The lead creates child tasks for workers that report to it, then waits on them. Better for long jobs you want to see and budget separately; slower and more expensive per hand-off than A.
- Set-up: one lead (big model) plus workers (small models), "Reports to: lead" on each worker.
- Needs the lead's instructions to say how to split work, and workers' instructions for their role.

**Design rules for both**
- The big agent decides, the small ones do narrow jobs. Hand a sub-agent only the files and facts it needs, not the whole conversation.
- A sub-agent returns a short summary (under about 200 words) plus file paths, never full file dumps.
- Cheap model for research, test runs and formatting; strong model for design, requirements, tricky code and review.
- Every sub-agent call goes through LiteLLM, so its tokens show up per model in the cost report and can be capped per project key.
- Parallel agents share `/hub`: give each worker its own folder or use Paperclip's worktree option.
- NVIDIA's free tier is about 40 requests per minute in total, so parallel sub-agents hit that fast; use a paid provider for them or add a rate limit per model in LiteLLM.
- The big agent must not skip AI-DLC gates; sub-agents never approve gates.

**First experiment (small, safe):** add one sub-agent, `researcher`, on a cheap model that only uses `scripts/search.sh`, and see whether the big agent calls it and uses the answer. If that works, add `coder` and `runner-tester`.

## 6. Housekeeping

- Re-pin AI-DLC after the container and your Mac disagree about the pin (`aidlc config --pin 2.11.4`); one shared `pin-target` file is rewritten by whichever side ran last.
- Cancel the old test tasks COD-1 to COD-3 in Paperclip.
- Move the old `projects/_attempt1-todo-app` out of the hub or delete it once you no longer need it as an example of what the unguided agent wrote.
- Rotate the NVIDIA key and the GitHub token that were pasted in chat.
- Commit the hub (`git add`, commit as night-shift-owl) so the state is recoverable.

## Suggested order (Saturday first)

1. **Decide buildathon behaviour (S4)** and answer the open decisions below. Everything else depends on how much the factory may ask.
2. **Standards content (item 1):** Sunset UI docs from you, Potato snippets, then the checker for each rule (S5). This is criterion 2, the second heaviest.
3. **Brownfield flow (S1)** on a real sample repo, with reverse engineering and a test baseline (criteria 1 and 6).
4. **Agent roles and checks (item 5 + S5):** Manager, Builder, Tester, Reviewer, with the browser test kit (criteria 4 and 5).
5. **Reporting and visibility (S2, S6, S7):** status reporter, free-models guard, cost and time budget, status page (criteria 7 and 8, and the report Varun asked for).
6. **Change-request and full dry runs (S3, item 4):** two or three complete runs on sample repos on Friday; tune instructions and token use.
7. **After Saturday, or only if the problem needs them:** per-project Docker stacks (item 2), one public base URL (2b), per-app search containers (item 3), the decisions file and `search.sh` (4b, 3), housekeeping (6). `search.sh` and the decisions file are cheap, so do them early if there is time.

## Decisions made (11 Dec)

1. Questions are answered by a person (counted and minimised), not by a product-owner agent.
2. Potato: the agent registers apps through the Potato API (verified); it needs a person's access token in `.env` (see item 1).
3. Project stacks: no Docker-in-Docker; a **restricted stack runner** starts a separate Compose stack per project (item 2).
4. Default stack: Node + React; MongoDB; Qdrant if vectors; embeddings via LiteLLM `factory-embed`.

## Decisions still needed

1. Which Sunset registry credential will you use (personal token, valid 30 days, or the CI account's password)? It is only used to run `npm install $SUNSET_SCOPE/sunset-ui`, which needs a login to the private registry `npm.therixai.com`. It goes in `.env`, is passed to the agent container, written to `~/.npmrc` there, and never put in a project or a commit.
2. Where does finished work go on Saturday (pull request on the fork, branch, other), and what is the status URL and format? (Saturday morning; the slide 20 draft until then.)
3. Do we get a sample repo to rehearse on Friday, or should I pick an open-source one?
4. Anything to add to or change in the 4b decisions table?
