# Night Shift: the basic flow

The factory works like **Claude Code in auto mode**: given a goal, it plans, does the work, checks its own work and reports what it did. It stops to ask the user only for things that matter. Everything the user needs to see happens in one chat (the main Paperclip issue); nobody is left in the dark.

## Principles
1. **Autonomous by default.** Decide small things yourself (pick a sensible default, write it down in `work/<project>/decisions.md`). Never ask what `factory-decisions` already decides.
2. **Ask when it matters** (human-in-the-loop, HITL). Ask when a wrong guess would cost real rework or harm: the request is ambiguous in a way that changes the result; two materially different designs fit; a data model, API contract, login or dependency changes; something is destructive or irreversible; a secret, account or access is missing; a security or cost risk. **Ask as many questions as the change really needs**: related questions are batched into one card, and answers that unlock further questions get another card. Each question has a recommended option and a one-line reason. Do not ask for approval of obvious things, and do not ask what can be verified by looking at the code or running it.
3. **Do the job properly.** Tests are written for what changed, sized to the change (a colour tweak needs a check of that property; a new feature needs tests for each behaviour and each acceptance criterion; a fix needs a test that fails before and passes after). The old tests still pass. Never edit, skip or delete a test to make it pass.
4. **Tell the user before and after each step**, in one comment per event, with the task number as a link. No repeated "waiting" messages.
5. **Fast.** Each step has a time budget; a model call that takes over 75 s falls through to the next model; nobody downloads or installs software to get around a problem. Three failed attempts at the same thing: stop, say what failed, set the task `blocked`.
6. **Everything is logged.** Every run becomes a transcript in the hub (`runs/<project>/transcripts/`), the stage and timeline are in `runs/<project>/`, project notes in `work/<project>/`.
7. **Auto-approve.** The factory decides open questions itself with the recommended option, records them in `decisions.md` and tells the user in one line; it stops to ask only for a missing secret or access, something destructive, or a real cost or security risk.

## The flow
| # | What the user sees | Who does it |
|---|---|---|
| 1 | The user: "fork this repo `<url>`". First comment appears: forked, where it lives, quick read of the code comes next. | Orchestrator runs `fork-project.sh` (forks into the bot account, adds the submodule, posts the comment itself). |
| 2 | "Assigned to architect: ..." | Orchestrator hands THIS issue to the architect (reassign + brief as the comment). Every specialist works in this same issue, so the whole job is one chat; each hands the issue back with a short summary, the orchestrator hands it to the next. |
| 3 | A normal quick read of the code (about 3 minutes, like `/init`), not a deep analysis. | Architect writes one short `work/<project>/PROJECT.md`: what it is, stack, how to run, layout, routes, tests, watch-outs. |
| 4 | The project runs locally; the user is told how. If the repo has no docker-compose, one is written. The local link is given only if the app has a frontend. | Devops (`docker-compose.nightshift.yml` when needed, `stack.sh up`). |
| 5 | Results of 3 and 4 in a few lines, then: "What would you like to change?" The task waits (`in_review`). | Orchestrator commits the hub notes (`hub-commit.sh`). |
| 6 | The user describes a change. | Orchestrator sizes it (below). |
| 7 | Progress lines per step; questions to the user only where the principles say so. | See "Sizing a change". |
| 8 | Done: what changed, tests and checks, the merge into `main` of the fork, and the local link if there is a frontend. The chat stays open for the next change. | Orchestrator: `ns.py check`, `task-merge.sh`, `hub-commit.sh`. |

## Same project or a new project?
- **A new task in the same project** (same Paperclip project, or the same repo) is **the same project**: the same fork, the same submodule `projects/<name>`, the same `work/<name>/` notes. Its changes go into that repo only (a new branch off `main` per task). The project's context was already set up and kept current by the earlier steps (`PROJECT.md`, `decisions.md`, `progress.md`), so nothing is forked or surveyed again: the orchestrator does a **small verification only**: does `PROJECT.md` still match the repo (`git log` since its last update shows no big surprises), is the project still running or can it be started (`stack.sh status`), then it goes straight to "What would you like to change?" (step 6). If something drifted, only that part of `PROJECT.md` is corrected (by the architect, a few minutes at most).
- **A new project** (a different repo URL, or a new Paperclip project) with its first task is **a new project**: the full flow from step 1 (fork, understand, run locally).
- The orchestrator decides with `python3 /hub/scripts/ns.py find --paperclip-project <id> --url <repo url>`: a name means "same project", `none` means "new project".

## Sizing a change (step 6 and 7)
- **Small and clear** (a colour, a label, moving a component, a config value): no questions, no requirements document. New branch off `main` (`task-branch.sh`), then tester (tests for that change) → builder → tester verifies locally → reviewer → step 8.
- **Medium or unclear**: the orchestrator asks what it needs (as many questions as the change really requires, batched), records the answers in `work/<project>/decisions.md`, then the same build loop.
- **Large** (new data, API, login, several screens, a new dependency): product-manager writes the requirements with checkable acceptance criteria and, where there is UI, the ux-designer the screens; architect adds a short design if the structure changes. Questions as needed, then the user confirms the requirements (one confirmation), then the build loop.
- Unsure which size it is: treat it as the larger one.

## The build loop (every size)
1. **Tester writes the tests** for the requested change from the request or requirements only (never from the code): as many as the change needs.
2. **Builder** implements on the task branch, runs the tests after each step, records the result line (`ns.py result`), commits small.
3. **Tester verifies** locally against the acceptance criteria (runs the app and the tests), records its result line. A defect list goes back to the builder (at most 3 rounds, then `blocked` with the reason).
4. **Reviewer** reviews the diff (correctness, security, standards); never edits.
5. `ns.py check` (tests, regression against the baseline, secrets scan, tests not deleted or skipped, phone and desktop screenshots, accessibility, speed) must print CHECKS PASSED.
6. **Merge**: `tools/task-merge.sh <project> <COD-n>` merges the task branch into `main` in BOTH repos (the fork and the hub) and pushes both. The user gets the result and, for apps with a frontend, the local link.

## A change request while work is running
A new comment on the task is a change request: the orchestrator checks what is finished and what is not (`pc.py children`), adds the new requirement as a comment on unfinished steps, creates new steps for finished work, records `CR-n` in `runs/<project>/changes.md`, and says in one comment what changed. It asks the user only if the change contradicts something already approved.

## Branches: one name, two repos
Every change gets ONE branch, `night-shift/<project>-<COD-n>`, created off `main` in the project's fork AND in the hub (`tools/task-branch.sh`). Every commit is a pair: `tools/commit.sh` commits the code or tests in the fork and the matching hub record (project pointer, notes, run trail) with the same message, both pushed. `tools/task-merge.sh` merges both into `main`. So the hub's `main` always points at the fork's `main`, and each task branch in the hub carries that task's full context.

## Roles and models (fast models, measured)
| Role | Model | Does |
|---|---|---|
| orchestrator | nemotron-3-ultra | talks to the user, sizes changes, hands work to the team, merges |
| architect | nemotron-3-ultra | reads the code, writes `PROJECT.md`, designs when needed |
| devops | minimax-m3.1-flash | runs it locally, compose files, publishing |
| product-manager | nemotron-3.5-super-vl | requirements for larger changes |
| ux-designer | nemotron-3.5-super-vl | screens (Sunset UI) for real UI work |
| tester | minimax-m3.1-flash | writes and runs the tests, verifies |
| builder | nemotron-3-ultra | the code |
| reviewer | nemotron-3.5-super-vl | last gate, never edits |
Small helpers for lookups and long outputs run on `inkling-2-mini` (`ns-researcher`, `ns-runner`). Any model that fails or is slow falls back to the next fast model (`litellm/config.yaml`).

## Where things live
- `factory-app` (this repo): infrastructure, the agents' prompts (`paperclip/`), tool rights, models, this document.
- `factory-hub`: what the agents read and write: `projects/<name>` (submodules), `work/<name>/` (notes), `runs/<name>/` (trail), `standards/`, `scripts/`. Commits there are made by the agents as `night-shift-owl`.
