"""One opencode config per agent role: what each role may edit, run and load. Imported by model-sync.py, which writes
<out>/opencode/<role>.json next to the model list (provider block comes from the shared base file).

Rules of thumb
- Every role: web search + page fetch (`search.sh`, `fetch.sh`, `webfetch`), the hub-docs tools, read-only git and shell, and the
  Paperclip API through curl.
- Edit rights are the real separation of duties: only the builder edits application code, only the tester edits tests,
  only devops edits compose/Docker files, the reviewer edits nothing.
- opencode evaluates permission rules in order and the LAST matching rule wins, so "*" comes first.
"""
import copy

HUB = "/hub"
P = HUB + "/projects/*/"

TEST_FILES = ["**/tests/**", "**/test/**", "**/__tests__/**", "**/e2e/**", "**/*.test.*", "**/*.spec.*", "**/test_*.py", "**/*_test.py", "**/conftest.py"]
DOCKER_FILES = ["**/docker-compose*", "**/Dockerfile*", "**/.dockerignore"]
DOCS = [HUB + "/work/**", HUB + "/runs/**", P + "docs/**"]

WEB = ["bash /hub/scripts/search.sh*", "bash /hub/scripts/fetch.sh*", "python3 /hub/scripts/docs.py*",
       "gh search *", "gh issue view*", "gh pr view*", "gh repo view*"]
READ = ["ls*", "cat *", "head *", "tail *", "wc *", "grep *", "rg *", "find *", "tree *", "pwd", "cd *", "sed -n *",
        "git status*", "git log*", "git diff*", "git show*", "git branch*", "curl *"]
NS_NOTES = ["python3 /opt/nightshift/tools/pc.py*", "python3 /hub/scripts/pc.py*", "mkdir -p /hub/work/*", "mkdir -p work/*", "echo *", "python3 /hub/scripts/ns.py progress*", "python3 /hub/scripts/ns.py log*", "python3 /hub/scripts/ns.py stage*", "python3 /hub/scripts/ns.py plan*", "python3 /hub/scripts/ns.py context*", "python3 /hub/scripts/ns.py status*"]
NO_SHELL_WRITES = ["*> /hub/*", "*>/hub/*", "*>>*", "*tee *", "*sed -i*"]   # read-only roles may not write files through the shell
NO_PUSH = ["git push*", "git remote *", "git config *"]
NO_FACTORY_OPS = ["bash /hub/scripts/fork-project.sh*", "bash /hub/scripts/task-branch.sh*", "bash /hub/scripts/hub-commit.sh*", "bash /hub/scripts/task-merge.sh*",
                  "bash /opt/nightshift/tools/task-branch.sh*", "bash /opt/nightshift/tools/task-merge.sh*"]
NO_STACK = ["bash /hub/scripts/stack.sh*", "bash /hub/scripts/publish-app.sh*", "bash /hub/scripts/potato-register-app.sh*", "docker *"]


def rules(base, allow=(), deny=()):
    out = {"*": base}
    for p in deny: out[p] = "deny"
    for p in allow: out[p] = "allow"
    return out


def both(p):
    """opencode matches edit/read paths relative to its working folder (/hub), so every path rule is written twice; a `**/` that
    stands for 'any folder, also none' is written with and without it (a file directly in the project folder)."""
    out = [p, p[len(HUB) + 1:]] if p.startswith(HUB + "/") else [p]
    out += [q.replace("/**/", "/") for q in out if "/**/" in q]
    return out


def edit_only(allow, deny=()):
    out = {"*": "deny"}
    for p in allow:
        for q in both(p): out[q] = "allow"
    for p in deny:   # exceptions inside an allowed area (for example tests inside projects/**)
        for q in both(p): out[q] = "deny"
    return out


HIDDEN = [HUB + "/" + d + "/**" for d in ("docs", "paperclip", "stack-runner", "checks", "status", "postgres", "litellm", "searxng")] + [HUB + "/scripts/**", HUB + "/docker-compose.yml", HUB + "/.env*"]

COMMON_SKILLS = ["paperclip*", "complain", "suggestion-box"]

# Paperclip company skills per role (addyosmani/agent-skills, imported by scripts/paperclip-bootstrap.py and listed as
# desiredSkills in paperclip/team.json). Names are the SKILL.md `name` values that opencode matches in permission.skill.
ROLE_SKILLS = {
    "orchestrator": ["planning-and-task-breakdown", "context-engineering", "git-workflow-and-versioning"],
    "product-manager": ["interview-me", "idea-refine", "spec-driven-development"],
    "ux-designer": ["frontend-ui-engineering", "browser-testing-with-devtools"],
    "architect": ["api-and-interface-design", "documentation-and-adrs", "source-driven-development"],
    "builder": ["incremental-implementation", "test-driven-development", "debugging-and-error-recovery", "code-simplification"],
    "tester": ["test-driven-development", "browser-testing-with-devtools"],
    "reviewer": ["code-review-and-quality", "performance-optimization"],
    "devops": ["ci-cd-and-automation", "shipping-and-launch", "observability-and-instrumentation"],
}

ROLES = {
    "orchestrator": {
        "edit": edit_only(DOCS),
        "bash": rules("allow", allow=[], deny=["npm *", "npx *", "node *", "pip *", "pnpm *", "yarn *"] + ["git push*"]),
        "skills": ROLE_SKILLS["orchestrator"],
    },
    "product-manager": {
        "edit": edit_only(DOCS),
        "bash": rules("deny", allow=NS_NOTES + READ + WEB),
        "skills": ROLE_SKILLS["product-manager"],
    },
    "ux-designer": {
        "edit": edit_only(DOCS + [P + "design/**"]),
        "bash": rules("deny", allow=NS_NOTES + READ + WEB + ["python3 /hub/scripts/ns.py ui*"]),
        "skills": ROLE_SKILLS["ux-designer"],
    },
    "architect": {
        "edit": edit_only(DOCS),
        "bash": rules("deny", allow=NS_NOTES + READ + WEB + ["python3 /hub/scripts/ns.py context*", "python3 /hub/scripts/ns.py status*"]),
        "skills": ROLE_SKILLS["architect"],
    },
    "builder": {
        "edit": edit_only([P + "**"], deny=[P + p for p in TEST_FILES] + [P + p for p in DOCKER_FILES]),
        "bash": rules("allow", deny=NO_PUSH + NO_FACTORY_OPS + NO_STACK + ["rm -rf *"]),
        "skills": ROLE_SKILLS["builder"],
    },
    "tester": {
        "edit": edit_only([P + p for p in TEST_FILES] + [HUB + "/runs/**"]),
        "bash": rules("allow", deny=NO_PUSH + NO_FACTORY_OPS + NO_STACK + ["rm -rf *"]),
        "skills": ROLE_SKILLS["tester"],
    },
    "reviewer": {
        "edit": {"*": "deny"},
        "bash": rules("deny", allow=NS_NOTES + READ + WEB + ["python3 /hub/scripts/ns.py *"]),
        "skills": ROLE_SKILLS["reviewer"],
    },
    "devops": {
        "edit": edit_only([P + p for p in DOCKER_FILES] + [P + ".env.example", P + "README*", P + "docs/**", HUB + "/hosted/**", HUB + "/runs/**"]),
        "bash": rules("allow", deny=NO_PUSH + NO_FACTORY_OPS + ["rm -rf *"]),
        "skills": ROLE_SKILLS["devops"],
    },
}


# Hardening rules go LAST in every role's list. opencode is last-match-wins, and a key that already exists keeps its
# original position when it is set again, so the helpers pop and re-insert the deny rules at the end.
BASH_DENY_ALL = []   # nothing global to deny in bash any more
EDIT_DENY_ALL = [
    P + ".claude/**",         # the project's own repo never gets AI tooling files
    P + ".opencode/**",
    P + "AGENTS.md",
    P + "CLAUDE.md",
]


def harden(rules_dict, denies, allows=()):
    for pat in allows: rules_dict.pop(pat, None); rules_dict[pat] = "allow"
    for pat in denies:
        for q in both(pat): rules_dict.pop(q, None); rules_dict[q] = "deny"
    return rules_dict


BROWSER_ROLES = ("tester", "reviewer")

RULES_DIR = HUB + "/standards/packs/house/rules/"
RULES = {   # which rule files each role loads into its context (tokens matter: only what the role needs)
    "orchestrator": ["factory-playbook", "factory-decisions", "no-secrets"],
    "product-manager": ["factory-playbook", "factory-decisions"],
    "ux-designer": ["factory-playbook", "factory-decisions", "ui-sunset"],
    "architect": ["factory-playbook", "factory-decisions", "ui-sunset", "auth-potato", "genai-via-litellm", "no-secrets"],
    "builder": ["factory-playbook", "factory-decisions", "ui-sunset", "auth-potato", "genai-via-litellm", "no-secrets", "tests-required", "commit-format"],
    "tester": ["factory-playbook", "factory-decisions", "tests-required", "no-secrets"],
    "reviewer": ["factory-playbook", "factory-decisions", "ui-sunset", "auth-potato", "no-secrets", "tests-required", "commit-format"],
    "devops": ["factory-playbook", "factory-decisions", "auth-potato", "genai-via-litellm", "no-secrets"],
}


def build(base, worker_instructions=None):
    """base: the shared opencode config (provider list, mcp, skills path). Returns {role: config}."""
    out = {}
    for role, r in ROLES.items():
        r["bash"] = harden(dict(r["bash"]), BASH_DENY_ALL + (NO_SHELL_WRITES if r["bash"].get("*") == "deny" else []))
        r["edit"] = harden(dict(r["edit"]), EDIT_DENY_ALL)
        cfg = copy.deepcopy(base)
        cfg["instructions"] = [RULES_DIR + n + ".md" for n in RULES[role]]
        cfg.pop("skills", None)   # no skills folder from an engine: skills come from Paperclip (company skills)
        cfg["permission"] = {
            "read": {"*": "allow", **{q: "deny" for h in HIDDEN for q in both(h)}},
            "edit": r["edit"],
            "bash": r["bash"],
            "webfetch": "allow",
            "skill": {"*": "deny", **{s: "allow" for s in COMMON_SKILLS + r["skills"]}},
        }
        if role in BROWSER_ROLES:   # headless Chromium through the Playwright MCP (service browser-mcp)
            cfg.setdefault("mcp", {})["browser"] = {"type": "remote", "url": "http://browser-mcp:8931/mcp", "enabled": True}
        out[role] = cfg
    return out
