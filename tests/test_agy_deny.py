#!/usr/bin/env python3
"""agy's MCP configs hold the servers' resolved secrets, so Claude Code's native deny covers them while the agy integration is on
(PR 364 re-check R2). Red before: `hooks.AGY_STORES` and secret_deny(agy=...) did not exist (AttributeError / TypeError: secret_deny()
got an unexpected keyword argument 'agy'); the default list must stay what it was, so the Linux dry-run is byte-identical.
The guard side (a Grep over `.agents`) is in hooks/test_guard_tool_use.py's neighbour, hooks/test_guard_windows_spellings.py.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("agy-deny-test-")
sys.path.insert(0, sandbox.PLASMA)
failures, looked = [], [0]
RULES = ["Read(//**/.agents/mcp_config.json)", "Read(~/.gemini/config/mcp_config.json)"]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:300]))


def import_with(agy):
    """hooks.SECRET_DENY of a fresh process whose config/plasma.json has the agy integration on or off."""
    cfg = os.path.join(TOY, "plasma-%s.json" % agy)
    with open(cfg, "w", encoding="utf-8") as fh:
        json.dump({"integrations": {"agy": agy}}, fh)
    code = ("import sys, json; sys.path.insert(0, %r); from plasma import lib; lib.SETTINGS = %r; from plasma import hooks; "
            "print(json.dumps(hooks.SECRET_DENY))" % (sandbox.PLASMA, cfg))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=TOY)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return "no output: rc %s %s" % (r.returncode, (r.stderr or r.stdout)[-300:])


from plasma import lib  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import hooks  # noqa: E402

for windows in (False, True):
    base = hooks.secret_deny("C:/src/plasma" if windows else "/srv/plasma", windows)
    with_agy = hooks.secret_deny("C:/src/plasma" if windows else "/srv/plasma", windows, agy=True)
    check("agy off: the default list is unchanged (windows=%s)" % windows, not any(r in base for r in RULES), base)
    check("agy on: the two rules are added after the default ones (windows=%s)" % windows,
          [r for r in with_agy if r not in base] == RULES, with_agy)
    check("agy on: the project rule is in the form of the .mcp.json one", "Read(//**/.mcp.json)" in with_agy and RULES[0] in with_agy)
check("agy on, in a fresh process: SECRET_DENY holds both", all(r in (import_with(True) or []) for r in RULES), import_with(True))
off = import_with(False)
check("agy off, in a fresh process: SECRET_DENY holds neither", isinstance(off, list) and not any(r in off for r in RULES), off)
check("a mutant: the list without the rules is not the list with them", import_with(True) != off)

for f in failures:
    print("FAIL " + f)
print("looked at %d checks, %d failed" % (looked[0], len(failures)))
sandbox.cleanup()
sys.exit(1 if failures or not looked[0] else 0)
