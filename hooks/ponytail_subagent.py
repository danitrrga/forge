#!/usr/bin/env python3
"""SubagentStart: give Ponytail's ruleset to the framework's two reviewers (`apex:reviewer`,
`apex:security-reviewer`), and to no other.
SessionStart: the same for a worker of `apex wave run`, which is a top-level session where SubagentStart never fires: its
worktree's git dir holds `apex-worker.json` (`{"role", ...}`), and a role in WORKER_ROLES gets what those agents get, at the
level of its own session; any other role, no marker or one that cannot be read gets nothing.
UserPromptSubmit: remember a manual `/ponytail` change for the rest of that session, and only that session.

Ponytail (the `ponytail@ponytail` Claude Code plugin) writes the smallest change, which is what a dense
plan, a bug or a review wants, and what a discussion, a plan or a design from scratch does not. Its own
SubagentStart hook injects only while the session's mode is on, so the main thread and the subagents
are always on together. This hook breaks that tie: a project that wires it starts its sessions with
`PONYTAIL_DEFAULT_MODE=off` and still gets the ruleset in the agents of AGENTS, whatever the mode.

The framework's agents are named `<plugin>:<agent>`: a workflow's `agentType: 'apex:reviewer'` reaches this hook as
`agent_type` `apex:reviewer`, and without `agentType` it is `workflow-subagent`, which gets nothing. Ponytail is for
reviewing, so `apex:executor` and `apex:review-verifier` are not listed.

The list is an allowlist checked here, not a hook matcher, so a missing or unknown agent_type gets
nothing. The text is Ponytail's own, built by the installed plugin's hooks/ponytail-instructions.js:
plasma copies none of it; the one sentence after it, which tells the reviewers to run the plugin's review skill, is the
hook's. A broken install exits 1, which Claude Code shows and does not block on.

A `/ponytail lite|full|ultra|off`, a bare `/ponytail`, "stop ponytail" or "normal mode" changes the level
these agents get for the rest of the session: the plugin keeps its mode per project, shared by every
session there and cleared by each new one, so the level is kept here per session_id instead, and a new
session starts at LEVEL again. The grammar mirrors ponytail-mode-tracker.js (5.3.2); `/ponytail default`
and `/ponytail band` change no session. The plugin's own subagent injection is off where this is wired
(PONYTAIL_SUBAGENT_MATCHER that matches nothing), so an agent gets one copy.
"""
import json, os, re, subprocess, sys, time

if os.name == "nt":  # as bin/plasma: git and node are looked up on PATH only
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"

PLUGIN = "ponytail@ponytail"
LEVEL = "full"
AGENTS = {"apex:reviewer", "apex:security-reviewer"}
WORKER_ROLES = {"reviewer", "security-reviewer"}
# Ponytail's ruleset does not name its review skill, so the reviewers' own texts used to; the hook says it once for all projects.
REVIEW = ("\n\nRun the skill `ponytail:ponytail-review` on the diff you review, and judge what it returns by the same rules as "
          "your other findings. If the skill is not available, go on without it and leave it out of the report: it is not a criterion.")
BUILD = "process.stdout.write(require(process.argv[1]).getPonytailInstructions(process.argv[2]))"
LEVELS = ("off", "lite", "full", "ultra")
SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
KEEP_DAYS = 7  # a session's level file older than this is a finished session's


def state_path(session):
    """The file that holds `session`'s level, None for an id that is not a plain name."""
    if not isinstance(session, str) or not SESSION_ID.match(session):
        return None
    return os.path.join(os.path.expanduser("~"), ".local", "state", "plasma", "ponytail", session)


def session_level(session):
    p = state_path(session)
    try:
        with open(p, encoding="utf-8") as fh:
            got = fh.read().strip()
        return got if got in LEVELS else LEVEL
    except (OSError, TypeError):
        return LEVEL


def asked_level(text, current):
    """The level a prompt sets, as ponytail-mode-tracker.js reads it, or None when it sets none."""
    t = text.strip().lower()
    if re.match(r"^[/@$]ponytail", t):
        parts = t.split()
        if re.sub(r"^[@$]", "/", parts[0]) not in ("/ponytail", "/ponytail:ponytail"):
            return None
        arg = parts[1] if len(parts) > 1 else ""
        if arg in LEVELS:
            return arg
        if arg == "":  # bare: keep a level that is on, else on at full
            return current if current != "off" else "full"
        return None
    return "off" if re.sub(r"[.!?\s]+$", "", t) in ("stop ponytail", "normal mode") else None


def remember(session, text):
    p = state_path(session)
    if p is None or not isinstance(text, str):
        return
    new = asked_level(text, session_level(session))
    if new is None:
        return
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(new)
    old = time.time() - KEEP_DAYS * 86400
    for f in os.listdir(os.path.dirname(p)):
        q = os.path.join(os.path.dirname(p), f)
        if os.path.getmtime(q) < old:
            os.remove(q)


def ruleset(level):
    """Ponytail's ruleset at `level`, from the install Claude Code records (its cache path carries the version)."""
    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    with open(os.path.join(cfg, "plugins", "installed_plugins.json"), encoding="utf-8") as fh:
        rows = json.load(fh).get("plugins", {}).get(PLUGIN) or []
    if not rows:
        raise LookupError("%s is not installed (claude plugin marketplace add DietrichGebert/ponytail, then claude plugin install %s)" % (PLUGIN, PLUGIN))
    root = next((r for r in rows if r.get("scope") == "user"), rows[0])["installPath"]
    r = subprocess.run(["node", "-e", BUILD, os.path.join(root, "hooks", "ponytail-instructions.js"), level],
                       capture_output=True, text=True, timeout=10)
    if r.returncode != 0 or not r.stdout.startswith("PONYTAIL MODE ACTIVE"):
        raise RuntimeError("%s under %s did not build its ruleset: %s" % (PLUGIN, root, (r.stderr.strip().splitlines() or ["no output"])[-1]))
    return r.stdout


def worker_role(cwd):
    """The role in the apex-worker.json of the git dir `cwd` is in, None when there is none or it cannot be read."""
    if not isinstance(cwd, str) or not os.path.isdir(cwd):
        return None
    try:
        r = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=cwd, capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return None
        with open(os.path.join(r.stdout.strip(), "apex-worker.json"), encoding="utf-8") as fh:
            role = json.load(fh).get("role")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None
    return role if isinstance(role, str) else None


def main():
    try:
        data = json.loads(sys.stdin.read())
        event, agent, session = data.get("hook_event_name"), data.get("agent_type"), data.get("session_id")
    except (ValueError, AttributeError):
        return 0
    if event == "UserPromptSubmit":
        try:
            remember(session, data.get("prompt"))
        except OSError as e:  # never block a prompt
            print("ponytail_subagent: %s" % e, file=sys.stderr)
        return 0
    if event == "SessionStart":
        if worker_role(data.get("cwd")) not in WORKER_ROLES:
            return 0
    elif agent not in AGENTS:
        return 0
    level = session_level(session)
    if level == "off":
        return 0
    text = ""
    try:
        text = ruleset(level)
    except Exception as e:  # never block a subagent: say why on stderr and let it run without the ruleset
        print("ponytail_subagent: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        if isinstance(e, LookupError):  # not installed: the review skill is not there either, nothing to add
            return 1
        # An install whose ruleset did not build still has the review skill: the reviewer keeps its instruction.
        # Only exit 0 delivers stdout to the agent.
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart" if event == "SessionStart" else "SubagentStart", "additionalContext": (text + REVIEW).lstrip()}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
