#!/usr/bin/env python3
"""The stack's folder is `<HOME>/stack`, and every spelling of it outside plasma/ equals lib.STACK: the guards in hooks/ import nothing
from plasma, so each holds its own constant, and a guard that reads the wrong folder is silent (K4's `project_config` returns no rows).
Each spelling is read in a child process under a toy HOME: guard_tool_use STACKS[0] and CONFIG_DIR, consent_guard's default stack
(expand_project_path and consent_config), worktree_guard PROJECTS and its `<STACK>` expansion, scripts/consent/omarchy STACK,
scripts/dev/newcomer.py STACK and cli.consent_probe_home's config folder.

Seen failing before the change:
  FAIL: lib.STACK is <HOME>/plasma, want <HOME>/stack
and with lib changed and hooks/guard_tool_use.py left at `home_names("plasma")`:
  FAIL: guard_tool_use STACKS[0] is <HOME>/plasma, lib.STACK is <HOME>/stack
Negative control: an engine copy whose worktree_guard.py joins HOME with "plasma" is read the same way, and the test must name it."""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import sandbox  # noqa: E402

ROOT = os.path.dirname(HERE)
WANT = "stack"

PROBE = r'''
import importlib.machinery, importlib.util, json, os, sys
root = sys.argv[1]
sys.path.insert(0, root)
def load(name, rel):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(root, rel))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod
from plasma import cli, lib
guard = load("probe_guard", "hooks/guard_tool_use.py")
consent = load("probe_consent", "hooks/consent_guard.py")
worktree = load("probe_worktree", "hooks/worktree_guard.py")
omarchy = load("probe_omarchy", "scripts/consent/omarchy")
newcomer = load("probe_newcomer", "scripts/dev/newcomer.py")
try:
    consent.consent_config(root)
except ValueError as e:
    consent_read = str(e).split(" cannot be read")[0]
gateway = os.path.join(os.environ["HOME"], "gateway.json")
with open(gateway, "w", encoding="utf-8") as fh:
    fh.write("{}")
probe = cli.consent_probe_home(gateway, [], parent=os.path.dirname(os.environ["HOME"]))
out = {"lib.STACK": lib.STACK, "guard_tool_use STACKS[0]": guard.STACKS[0], "guard_tool_use CONFIG_DIR": os.path.dirname(os.path.dirname(guard.CONFIG_DIR)),
       "consent_guard expand_project_path": consent.expand_project_path("<STACK>", root),
       "consent_guard consent_config": os.path.dirname(os.path.dirname(consent_read)),
       "worktree_guard PROJECTS": os.path.dirname(os.path.dirname(worktree.PROJECTS)),
       "worktree_guard project_value": worktree.project_value("<STACK>"), "omarchy STACK": omarchy.STACK,
       "newcomer STACK": newcomer.STACK, "cli.consent_probe_home": os.path.join(lib.HOME, os.listdir(probe)[0])}
print(json.dumps(out))
'''


def spellings(root, tmp):
    """{where: folder} of every spelling of the stack's folder in the engine at `root`, read under the toy HOME `tmp`/home."""
    home = os.path.join(tmp, "home")
    os.makedirs(home, exist_ok=True)
    r = subprocess.run([sys.executable, "-P", "-c", PROBE, root], env=sandbox.bare_env(home, tmp), capture_output=True, text=True)
    if r.returncode:
        return None, "probe exit %d: %s" % (r.returncode, (r.stderr or r.stdout).strip()[-600:])
    return json.loads(r.stdout.strip().splitlines()[-1]), home


def differing(found, home):
    """The failures: lib.STACK and each spelling that is not <HOME>/stack."""
    want = os.path.join(os.path.realpath(home), WANT)
    off = lambda path: os.path.normcase(os.path.realpath(path)) != os.path.normcase(want)  # noqa: E731
    bad = ["lib.STACK is %s, want %s" % (found["lib.STACK"], want)] if off(found["lib.STACK"]) else []
    return bad + ["%s is %s, lib.STACK is %s" % (k, v, found["lib.STACK"]) for k, v in found.items() if k != "lib.STACK" and off(v)]


def engine_copy(tmp, plant):
    """A copy of the files the probe reads, with worktree_guard.py's folder joined as `plant` says."""
    dest = os.path.join(tmp, "engine")
    shutil.copytree(os.path.join(ROOT, "plasma"), os.path.join(dest, "plasma"), ignore=shutil.ignore_patterns("__pycache__"))
    for rel in ("hooks/guard_tool_use.py", "hooks/consent_guard.py", "hooks/worktree_guard.py", "scripts/consent/omarchy",
                "scripts/dev/newcomer.py"):
        os.makedirs(os.path.dirname(os.path.join(dest, rel)), exist_ok=True)
        shutil.copy(os.path.join(ROOT, rel), os.path.join(dest, rel))
    path = os.path.join(dest, "hooks", "worktree_guard.py")
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(re.sub(r'join\(HOME, "(?:plasma|stack)"', 'join(HOME, "%s"' % plant, text))
    return dest


failures = []
tmp = sandbox.mkdtemp("stack-name-")
had_gateway = os.path.exists(os.path.join(ROOT, "gateway.json"))
found, home = spellings(ROOT, tmp)
if not had_gateway and os.path.exists(os.path.join(ROOT, "gateway.json")):
    failures.append("PROBE wrote gateway.json into the real checkout ROOT")
if found is None:
    failures.append(home)
else:
    failures += differing(found, home)
    if len(found) < 10:
        failures.append("looked at %d spellings, want 10" % len(found))
tmp2 = sandbox.mkdtemp("stack-name-planted-")
planted, home2 = spellings(engine_copy(tmp2, "plasma"), tmp2)
if planted is None:
    failures.append("control: " + home2)
elif not any(f.startswith("worktree_guard") for f in differing(planted, home2)):
    failures.append("control: a worktree_guard joined with the old name was not named: %s" % differing(planted, home2))

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL:", f)
print("test_stack_name: %d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
