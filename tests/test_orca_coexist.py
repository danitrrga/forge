#!/usr/bin/env python3
"""plasma leaves Orca's own rows and servers alone.

Orca (the agent IDE) writes its own hook rows into the harnesses' user-scope files, a command under ~/.orca/agent-hooks/ on every
event with no matcher (~/.codex/hooks.json on the Windows machine this phase runs on, the same shape for ~/.claude/settings.json),
and its MCP servers launch through `orca mcp connect` with ORCA_USER_DATA_PATH in their env. plasma takes out only what it wrote,
matched by exact command (plasma/hooks.py reconcile, plasma/owned.py), so:

1. an Orca-shaped hook row in ~/.claude/settings.json and in ~/.codex/hooks.json survives two applied syncs (the second with
   plasma's ownership record in place);
2. `plasma doctor`'s rows that read those files and the record (owned, codex hooks, secret deny) name nothing of Orca's, with an
   Orca hook row and an Orca-owned MCP server entry in the project's servers of ~/.claude.json.

Everything runs in-process against a toy HOME and a toy config/plasma.json; lib.may_write is stubbed to allow (this checkout may
be a linked worktree, which never writes).

Red on the mutation that makes reconcile() take out every entry it does not match by exact command (a sync that "owns" the
whole hooks object):
  FAIL the Orca row in ~/.claude/settings.json after an applied sync -- [...] (the Orca command missing)
"""
import importlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("orca-coexist-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma-0.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli, hooks  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")
SETTINGS = os.path.join(HOME, ".claude", "settings.json")
CODEX = os.path.join(HOME, ".codex", "hooks.json")
CLAUDE_JSON = os.path.join(HOME, ".claude.json")
ORCA_CLAUDE = os.path.join(HOME, ".orca", "agent-hooks", "claude-hook.sh").replace(os.sep, "/")
ORCA_CODEX = os.path.join(HOME, ".orca", "agent-hooks", "codex-hook.cmd").replace(os.sep, "/")
ORCA_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop")
ORCA_SERVER = {"command": "orca", "args": ["mcp", "connect", "todo"], "env": {"ORCA_USER_DATA_PATH": "/opt/orca-data"}}

failures, n_cases = [], [0]


def check(label, ok, detail=""):
    n_cases[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def orca_hooks(command):
    return {ev: [{"hooks": [{"type": "command", "command": command}]}] for ev in ORCA_EVENTS}


def write(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def commands(p):
    return [(ev, h.get("command")) for ev, groups in load(p).get("hooks", {}).items() for g in groups for h in g.get("hooks", [])]


def world():
    """Codex on with its harness, so both files are plasma's to write; hooks reloaded over that plasma.json."""
    lib.SETTINGS = os.path.join(TOY, "plasma-1.json")
    with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
        json.dump({"integrations": {"codex": True, "gsd": False}, "user_settings": {}, "codex_harness": True},
                  fh)
    lib.settings.cache_clear()
    importlib.reload(hooks)
    hooks.USER_SETTINGS, hooks.CODEX_HOOKS = SETTINGS, CODEX
    write(SETTINGS, {"hooks": orca_hooks(ORCA_CLAUDE)})
    write(CODEX, {"hooks": orca_hooks(ORCA_CODEX)})
    write(CLAUDE_JSON, {"mcpServers": {}, "projects": {"/srv/toy/app": {"mcpServers": {"orca-todo": ORCA_SERVER}}}})


def run(which):
    try:
        return (hooks.write_user_settings if which == "claude" else hooks.write_codex_hooks)(lib.Ctx(True, None, True))
    except Exception as e:  # a crash is a red check, not a traceback
        return "raised %s: %s" % (type(e).__name__, e)


def hook_rows():
    world()
    for n in (1, 2):
        for which, path, cmd in (("claude", SETTINGS, ORCA_CLAUDE), ("codex", CODEX, ORCA_CODEX)):
            out = run(which)
            check("the %s sync runs (pass %d)" % (which, n), not (isinstance(out, str) and out.startswith("raised")), out)
            got = commands(path)
            check("the Orca row in %s after applied sync %d" % (os.path.basename(path), n),
                  all((ev, cmd) in got for ev in ORCA_EVENTS), got)
            check("plasma wrote its own rows beside Orca's in %s (control: the sync did write, pass %d)" % (os.path.basename(path), n),
                  any(c != cmd for _, c in got), got)


def doctor_rows():
    rows = {"owned": cli.owned_row, "codex hooks": cli.codex_hooks_row, "secret deny": cli.secret_deny_row}
    for name, fn in rows.items():
        try:
            got = fn()
        except Exception as e:
            got = "raised %s: %s" % (type(e).__name__, e)
        text = json.dumps(got, default=str).lower()
        check("doctor row %s names nothing of Orca's" % name, "orca" not in text, got)
        level = getattr(got, "level", None) if not isinstance(got, list) else [getattr(r, "level", None) for r in got]
        check("doctor row %s is no FAIL or WARN with Orca's entries in place" % name,
              "FAIL" not in str(level) and "WARN" not in str(level), got)


def main():
    hook_rows()
    doctor_rows()


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_orca_coexist: %d checks, %d failures" % (n_cases[0], len(failures)))
    sys.exit(1 if failures else 0)
