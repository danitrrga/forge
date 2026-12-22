#!/usr/bin/env python3
"""Part 1.1 (consent window), unit U4: the `consent` row of `plasma doctor` (plasma/cli.py consent_row).

Off: a SKIP that says NOT RUN, NOT ARMED. On: the first problem found is a FAIL that names its fix, in this order:
gateway.json, adapter, built-in adapter's tools, no project with `production`, the `--consent` entry of
~/.claude/settings.json (missing, onFailure not "block"), timeout_s not below the entry's timeout, then the smoke
test: the entry's exact command, run with shell=True under the hook's own cap, on `git status` (must exit 0) and on an
unattended push to a production branch (must exit 2 with CONSENT_UNATTENDED:). The PASS says what it looked at.

A toy world per case: a toy plasma root (a copy of the guard, gateway.json, projects, scripts/consent/), a toy HOME with
a settings.json, a PATH holding only a fake directory (python3 linked in, `gum` and the Omarchy launcher stubs), and
fake guards written here for the smoke test. The real guard of this branch still answers a match with `CONSENT_ERROR:
not wired yet` (U1c builds the window flow), so the smoke test is driven against fakes that honour the contract
(`CONSENT_UNATTENDED:`, exit 2). The one assertion that only holds end to end once U1c has landed: the real
hooks/guard_tool_use.py --consent, run through this row on the unattended push, exits 2 with CONSENT_UNATTENDED:
(not asserted here; checked by hand in the report).

Seen failing, against plasma/cli.py of the base (no consent_row; INTEGRATION_NEEDS without "consent"): every case
raised AttributeError: module 'plasma.cli' has no attribute 'consent_row', and the `integrations` row with consent on
raised KeyError: 'consent'. Then, against the finished row with one check removed at a time (a copy of the checkout
with the mutation applied, this file run against it), each case below went red alone:
  gateway check removed (consent_config not called)            -> gateway missing / invalid: "FAIL, got PASS"
  adapter check removed                                        -> adapter not there / not executable: got PASS
  gum / launcher check removed                                 -> built-in without gum / launcher: got PASS
  production check removed (`declared` never empty)            -> no project declares production: got PASS
  entry check removed / onFailure check removed                -> no entry, onFailure absent / "allow": got PASS
  timeout comparison `limit >= cap` weakened to `limit > cap`  -> timeout_s == cap (the boundary): got PASS
  smoke test removed (consent_probe returns None, the same as the `entry exists` control below)
                                                               -> missing .py, always-0 guard, CONSENT_ERROR guard, hang: got PASS
The control inside this file: with consent_probe replaced by `lambda *a, **k: None` (a row that only checks that the
entry exists) the entry pointing at a missing .py is a PASS, so the smoke test is the check that makes it a FAIL."""
import json
import os
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
if sys.platform == "win32":
    sandbox.not_run("the consent adapters and the stand-in tools are POSIX shell scripts (omarchy), which Windows does not run")

REPO = sandbox.PLASMA
TOY = sandbox.mkdtemp("consent-doctor-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME", "PLASMA_CONSENT"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, REPO)
from plasma import lib  # noqa: E402

lib.SETTINGS = os.path.join(TOY, "plasma-0.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli, hooks, sysutil  # noqa: E402
# Consent is Linux-only for now (lib.on is off on another OS, lib.LINUX_ONLY_INTEGRATIONS): the row's own checks, which this file
# drives, run wherever its POSIX stand-ins do, so the OS gate is held open here and tried on its own below.
sysutil.LINUX = True

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
SETTINGS = os.path.join(HOME, ".claude", "settings.json")
hooks.USER_SETTINGS = SETTINGS
REAL_PATH = os.environ.get("PATH", "")
REAL_ROOT = lib.ROOT

failures, n_cases = [], [0]
_n = [0]


def check(label, ok, detail=""):
    n_cases[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:500]))


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    if mode is not None:
        os.chmod(path, mode)


EXE = stat.S_IRWXU

# Fake guards. `record` appends what the hook was given: the payload, PLASMA_CONSENT, HOME, and what HOME held at that moment
# (the probe's HOME is deleted after the run): the gateway.json and the project files under plasma/config, the XDG dirs.
RECORD = '''import json, os, sys
raw = sys.stdin.read()
rec = os.path.join(os.path.dirname(os.path.abspath(__file__)), "record.jsonl")
payload = json.loads(raw)
open(rec, "a").write(json.dumps({"payload": payload, "consent": os.environ.get("PLASMA_CONSENT"),
    "home": os.environ.get("HOME"), "xdg": [os.environ.get(v) for v in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME")],
    "state": os.environ.get("XDG_STATE_HOME"), "git": os.environ.get("GIT_CONFIG_GLOBAL"),
    "cfg": {n: open(os.path.join(os.environ["HOME"], "stack", "config", n), encoding="utf-8").read() for n in ("gateway.json", "projects/app.claude.json")
            if os.path.exists(os.path.join(os.environ["HOME"], "stack", "config", n))},
    "cwd": os.getcwd(), "project": os.environ.get("CLAUDE_PROJECT_DIR")}) + "\\n")
cmd = payload["tool_input"]["command"]
'''
GUARDS = {
    # the contract: nothing for a harmless call; an unattended match is refused with CONSENT_UNATTENDED:
    "good": RECORD + '''match = cmd.startswith(("git push", "vercel"))
if match and os.environ.get("PLASMA_CONSENT") == "unattended":
    sys.stderr.write("CONSENT_UNATTENDED: nobody to ask; do not retry\\n")
    sys.exit(2)
if match:
    sys.exit(5)  # would have opened a window
sys.exit(0)
''',
    "exit2-other": RECORD + '''if cmd.startswith("git push"):
    sys.stderr.write("CONSENT_ERROR: not wired yet: the call matches the rule push-production\\n")
    sys.exit(2)
sys.exit(0)
''',
    "always0": "import sys\nsys.stdin.read()\nsys.exit(0)\n",
    "always2": "import sys\nsys.stdin.read()\nsys.stderr.write('CONSENT_UNATTENDED: nope\\n')\nsys.exit(2)\n",
    "hang": "import sys, time\nsys.stdin.read()\ntime.sleep(60)\n",
}

DEFAULT_PROD = {"branches": ["main"], "commands": ["vercel deploy --prod"]}


def world(consent=True, gateway="ok", adapter="omarchy", timeout_s=120, projects="prod", guard="good", entry="ok",
          cap=300, on_failure="block", tools=("gum", "omarchy-launch-floating-terminal-with-presentation"),
          adapter_mode=EXE, prod=DEFAULT_PROD, consent_guard="ok", shim=False):
    """A toy plasma root, HOME and PATH for one case; returns the fake guard's directory. `gateway`: "ok", "missing",
    "broken" or a path for the adapter; `projects`: "prod", "none" or "invalid"; `entry`: "ok", "missing",
    "nofile" (the command names a .py that is not there), "no-settings" (no settings.json at all)."""
    _n[0] += 1
    top = os.path.join(TOY, "case-%d" % _n[0])
    root = os.path.join(top, "plasma")
    for sub in ("hooks", "scripts/consent"):
        os.makedirs(os.path.join(root, sub))
    # The gateway and the projects are the stack's (<stack> of the toy HOME), one per case; the engine holds the adapter.
    stack = sandbox.stack_of(HOME)
    shutil.rmtree(stack, ignore_errors=True)
    os.makedirs(os.path.join(stack, "config", "projects"))
    for name in ("guard_tool_use.py", "consent_guard.py"):  # the doctor row loads consent_guard.py for consent_config
        shutil.copy(os.path.join(REPO, "hooks", name), os.path.join(root, "hooks", name))
    if consent_guard == "missing":
        os.remove(os.path.join(root, "hooks", "consent_guard.py"))
    write(os.path.join(root, "scripts", "consent", "omarchy"), "#!/bin/sh\nexit 0\n", adapter_mode)
    write(os.path.join(root, "scripts", "consent", "custom"), "#!/bin/sh\nexit 0\n", adapter_mode)
    if adapter == "not-there":
        adapter = "scripts/consent/absent"
    doc = json.load(open(os.path.join(REPO, "examples", "gateway.json"), encoding="utf-8"))
    doc["consent"]["adapter"] = adapter
    doc["consent"]["timeout_s"] = timeout_s
    gpath = os.path.join(stack, "config", "gateway.json")
    if gateway == "ok":
        write(gpath, json.dumps(doc))
    elif gateway == "broken":
        write(gpath, "{ not json")
    elif gateway == "forbidden":  # /usr/bin/true: outside scripts/consent
        doc["consent"]["adapter"] = "/usr/bin/true"
        write(gpath, json.dumps(doc))
    project = os.path.join(top, "app")
    os.makedirs(project)
    if projects == "prod":
        write(os.path.join(stack, "config", "projects", "app.claude.json"),
              json.dumps({"project": "app", "project_path": project, "production": prod}))
    elif projects == "none":
        write(os.path.join(stack, "config", "projects", "app.claude.json"), json.dumps({"project": "app", "project_path": project}))
    elif projects == "invalid":
        write(os.path.join(stack, "config", "projects", "app.claude.json"),
              json.dumps({"project": "app", "project_path": project, "production": {"branches": "main"}}))
    gdir = os.path.join(top, "guards")
    os.makedirs(gdir)
    write(os.path.join(gdir, "guard_tool_use.py"), GUARDS.get(guard, ""))
    gpy = os.path.join(root, "hooks", "guard_tool_use.py") if guard == "real" else os.path.join(gdir, "guard_tool_use.py")  # "real": the guard itself
    command = "python3 %s --consent" % (gpy if entry != "nofile" else os.path.join(gdir, "gone", "guard_tool_use.py"))
    hook = {"type": "command", "command": command, "timeout": cap}
    if on_failure is not None:
        hook["onFailure"] = on_failure
    groups = {"PreToolUse": [{"matcher": "Bash|mcp__.*", "hooks": [hook]}]}
    if entry == "missing":
        groups = {"PreToolUse": [{"hooks": [{"type": "command", "command": "python3 /elsewhere/other.py", "timeout": 10}]}]}
    if os.path.exists(SETTINGS):
        os.remove(SETTINGS)
    if entry != "no-settings":
        write(SETTINGS, json.dumps({"hooks": groups}))
    bindir = os.path.join(top, "bin")
    os.makedirs(bindir)
    if shim:   # a version manager's shim: python3 that needs a trust record under the XDG state dir (mise keeps them in $XDG_STATE_HOME/mise)
        write(os.path.join(bindir, "python3"), '#!/bin/sh\n[ -f "$XDG_STATE_HOME/mise/trusted" ] || { echo "shim: config not trusted" >&2; exit 1; }\n'
              'exec "%s" "$@"\n' % sys.executable, EXE)
    else:
        os.symlink(sys.executable, os.path.join(bindir, "python3"))
    for tool in tools:
        write(os.path.join(bindir, tool), "#!/bin/sh\nexit 0\n", EXE)
    os.environ["PATH"] = bindir  # only the fake directory (standing order 10): no real gum or launcher behind it
    lib.ROOT = root
    lib.SETTINGS = os.path.join(top, "plasma.json")
    integrations = {k: False for k in lib.INTEGRATIONS}
    if consent is not None:
        integrations["consent"] = consent
    write(lib.SETTINGS, json.dumps({"integrations": integrations, "user_settings": {}, "user_hooks": []}))
    lib.settings.cache_clear()
    return gdir


def row():
    try:
        return cli.consent_row()
    except BaseException as e:  # a crash is a red check, not a traceback
        return lib.Result("CRASH", "consent", "%s: %s" % (type(e).__name__, e))
    finally:
        os.environ["PATH"] = REAL_PATH
        lib.ROOT = REAL_ROOT


def fails(label, kwargs, *words):
    """A FAIL whose detail holds every word (the problem and its fix)."""
    r = None
    world(**kwargs)
    r = row()
    check("%s: FAIL" % label, r.level == "FAIL", "%s %s" % (r.level, r.detail))
    check("%s: names %s" % (label, words), r.level == "FAIL" and all(w in r.detail for w in words), r.detail)
    return r


# ---------------------------------------------------------------- SKIP
for consent in (False, None):
    world(consent=consent)
    r = row()
    check("off (%r): SKIP saying NOT RUN, NOT ARMED" % consent, r.level == "SKIP" and r.detail.startswith(cli.NOT_ARMED), r)
check("the doctor lists the row", any(c[0] == "consent" and c[1] is cli.consent_row for c in cli.CHECKS), "no consent row in CHECKS")
# Switched on, on a system that is not Linux: the SKIP says the OS is why, never "off in config/plasma.json" (heal 04). Red on
# 4a1928f: "on, not Linux: SKIP naming the OS: SKIP NOT RUN, NOT ARMED: consent is off in config/plasma.json, so the window was
# not looked at".
world(consent=True)
sysutil.LINUX = False
try:
    r = row()
finally:
    sysutil.LINUX = True
check("on, not Linux: SKIP naming the OS", r.level == "SKIP" and r.detail.startswith(cli.NOT_ARMED) and "Linux-only" in r.detail
      and "config/plasma.json" not in r.detail, "%s %s" % (r.level, r.detail))

# ---------------------------------------------------------------- PASS, and what it looked at
gdir = world()
r = row()
check("good world: PASS", r.level == "PASS", r)
for piece in ("scripts/consent/omarchy", "timeout_s 120 below the hook's 300 s", "1 project(s) with production", "`git status` exits 0",
              "`git push origin main` exits 2 with CONSENT_UNATTENDED:", "guard_tool_use.py --consent"):
    check("PASS says %r" % piece, piece in r.detail, r.detail)
recs = [json.loads(l) for l in open(os.path.join(gdir, "record.jsonl"))] if os.path.exists(os.path.join(gdir, "record.jsonl")) else []
check("the hook was run twice, on git status then the push", [x["payload"]["tool_input"]["command"] for x in recs] == ["git status", "git push origin main"], recs)
check("both payloads were Bash payloads with the project's cwd, PLASMA_CONSENT=unattended",
      all(x["payload"]["tool_name"] == "Bash" and x["payload"]["cwd"].endswith("/app") and x["consent"] == "unattended" for x in recs), recs)
check("the probe ran from the project's directory", all(x["cwd"].endswith("/app") for x in recs), recs)
# DTC-369: the guard writes its consent.log under $HOME/.plasma/state (it never read XDG_STATE_HOME), so the probe runs it with a
# toy HOME holding a copy of the config the guard reads. Red before the fix (the probe handed the hook the caller's HOME and a dead
# XDG_STATE_HOME), three checks of five: "the probe's HOME is a private directory (not the caller's) and gone after the run -- [{...
# 'home': '<the test's HOME>' ...", "the probe keeps the XDG data, config and cache dirs ... -- [{... 'xdg': [None, None, None]",
# and "the real guard, run through the row, leaves no line in the real consent log -- <the TSV line of the push>". The copy check
# held before too (the caller's HOME has the config): it is the guard against the toy HOME being empty, which the real-guard
# PASS below also covers (an empty toy HOME makes the guard refuse with CONSENT_ERROR, and the row a FAIL).
check("the probe's HOME is a private directory (not the caller's) and gone after the run",
      all(x["home"] and x["home"] != HOME and "plasma-consent-probe-" in x["home"] and not os.path.exists(x["home"]) for x in recs), recs)
check("the probe's HOME holds a copy of gateway.json and the project file, project_path as the guard read it",
      all(x["cfg"].get("gateway.json") == open(os.path.join(sandbox.stack_of(HOME), "config", "gateway.json"), encoding="utf-8").read()
          and os.path.realpath(json.loads(x["cfg"].get("projects/app.claude.json", "{}")).get("project_path", "")) == os.path.realpath(x["cwd"])
          for x in recs) and recs, recs)
check("the probe keeps the XDG data, config and cache dirs of the caller's HOME (tool managers still find their installs)",
      all(x["xdg"] == [os.path.join(HOME, ".config"), os.path.join(HOME, ".local", "share"), os.path.join(HOME, ".cache")] for x in recs) and recs, recs)
# Fix rounds 1 and 2 of PR 446. N3, red on 82a369fb: "the probe's git reads the real HOME's ~/.gitconfig ... 'git': '/dev/null'" (control:
# without a ~/.gitconfig the probe leaves GIT_CONFIG_GLOBAL as the caller has it). C1, red on 12d5cb19 (XDG_STATE_HOME inside the toy HOME):
# "the probe keeps XDG_STATE_HOME at the real HOME's -- [{... 'state': '<toy HOME>/.local/state' ...", and "a shim that needs a file under
# the real XDG_STATE_HOME: PASS -- FAIL ... shim: config not trusted"; the control without that file is a FAIL, so the shim does bite.
check("the probe keeps XDG_STATE_HOME at the real HOME's (a mise shim keeps its trust records there; the guard never reads it)",
      all(x["state"] == os.path.join(HOME, ".local", "state") for x in recs) and recs, recs)
world()
os.environ["XDG_STATE_HOME"] = os.path.join(TOY, "callers-state")
r = row()
os.environ.pop("XDG_STATE_HOME")
recs2 = [json.loads(l) for l in open(os.path.join(TOY, "case-%d" % _n[0], "guards", "record.jsonl"))]
check("the caller's XDG_STATE_HOME is the one handed on",
      r.level == "PASS" and recs2 and all(x["state"] == os.path.join(TOY, "callers-state") for x in recs2), (r, recs2))
TRUST = os.path.join(HOME, ".local", "state", "mise", "trusted")
write(TRUST, "")
world(shim=True)
r = row()
check("a python3 shim that needs a file under the real XDG_STATE_HOME: PASS", r.level == "PASS", r)
os.remove(TRUST)
world(shim=True)
r = row()
check("control: the same shim without that file: FAIL naming the shim's complaint", r.level == "FAIL" and "shim: config not trusted" in r.detail, r)
check("control: without a ~/.gitconfig the probe leaves GIT_CONFIG_GLOBAL as the caller has it",
      all(x["git"] == os.devnull for x in recs), recs)
GITCONFIG = os.path.join(HOME, ".gitconfig")
write(GITCONFIG, "[user]\n\tname = toy\n")
world()
r = row()
recs3 = [json.loads(l) for l in open(os.path.join(TOY, "case-%d" % _n[0], "guards", "record.jsonl"))]
check("the probe's git reads the real HOME's ~/.gitconfig, not the toy HOME's", r.level == "PASS" and recs3
      and all(x["git"] == GITCONFIG for x in recs3), (r, recs3))
os.remove(GITCONFIG)
check("the probe handed no CLAUDE_PROJECT_DIR to the hook", all(x["project"] is None for x in recs), recs)

# The real guard through the row: a PASS, and not a line in the real consent log (HOME/.plasma/state of this toy HOME).
real_log = os.path.join(HOME, ".plasma", "state", "consent.log")
shutil.rmtree(os.path.dirname(real_log), ignore_errors=True)
world(guard="real")
r = row()
check("the real guard through the row: PASS", r.level == "PASS", r)
check("the real guard, run through the row, leaves no line in the real consent log", not os.path.exists(real_log),
      open(real_log).read() if os.path.exists(real_log) else "")
# Negative control: the same guard run as the hook runs it, with the caller's HOME, does write there, so the check above can fail.
world(guard="real")
subprocess.run(["python3", os.path.join(lib.ROOT, "hooks", "guard_tool_use.py"), "--consent"], env=dict(
    os.environ, PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"], PLASMA_CONSENT="unattended"),
    input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": os.path.join(os.path.dirname(lib.ROOT), "app"),
                      "session_id": "t", "hook_event_name": "PreToolUse"}), text=True, capture_output=True)
os.environ["PATH"] = REAL_PATH
lib.ROOT = REAL_ROOT
check("control: the real guard run with the caller's HOME writes the line, so the check can see one", os.path.exists(real_log), "no line written")
shutil.rmtree(os.path.dirname(real_log), ignore_errors=True)

# N1 (PR 446 round 1): a toy HOME that cannot be prepared is a FAIL naming the OSError, and no half-made toy HOME is left in the temp dir.
# Red on 82a369fb: the row crashed ("CRASH PermissionError: toy") and left plasma-consent-probe-* behind.
import glob  # noqa: E402
import tempfile  # noqa: E402
# The probe makes its toy HOME under tempfile.tempdir: a private one here, so that a parallel run or a real `plasma doctor` cannot add to it.
PRIVATE_TMP = os.path.join(TOY, "private-tmp")
os.makedirs(PRIVATE_TMP)
tempfile.tempdir = PRIVATE_TMP
leaks = lambda: set(glob.glob(os.path.join(PRIVATE_TMP, "plasma-consent-probe-*")))
before = leaks()
world()
real_copy = shutil.copy
cli.shutil.copy = lambda *a, **k: (_ for _ in ()).throw(PermissionError("toy"))
try:
    r = row()
finally:
    cli.shutil.copy = real_copy
check("a toy HOME that cannot be prepared: FAIL naming the error", r.level == "FAIL" and "toy" in r.detail and "toy HOME" in r.detail, r)
check("and no half-made toy HOME is left behind", leaks() == before, leaks() - before)
world()
r = row()
check("control: with the copy restored the row passes and leaves nothing behind", r.level == "PASS" and leaks() == before, (r, leaks() - before))
_probe_tmp = tempfile.mkdtemp(prefix="plasma-consent-probe-")
check("control: a toy HOME made as the probe makes it lands in the private temp dir (so the leak check looks where it would leak)",
      os.path.dirname(_probe_tmp) == PRIVATE_TMP and _probe_tmp in leaks(), _probe_tmp)
shutil.rmtree(_probe_tmp)
tempfile.tempdir = None

# an adapter of the user's own does not need gum or the launcher
world(adapter="scripts/consent/custom", tools=())
r = row()
check("custom adapter without gum or launcher: PASS", r.level == "PASS", r)
# production with commands only: a command stands in for the push
world(prod={"commands": ["vercel deploy --prod"]})
r = row()
check("commands-only production: PASS, sending the command", r.level == "PASS" and "`vercel deploy --prod` exits 2" in r.detail, r)
world(prod={"commands": ["mcp__db__write"]})
r = row()
check("only an MCP tool name in production: FAIL (no Bash payload to send)", r.level == "FAIL" and "branch" in r.detail, r)

# ---------------------------------------------------------------- one case per FAIL
fails("gateway.json missing", dict(gateway="missing"), "gateway.json", "cp examples/gateway.json config/gateway.json")
fails("gateway.json not JSON", dict(gateway="broken"), "gateway.json", "cannot be read")
fails("gateway.json with an adapter outside scripts/consent", dict(gateway="forbidden"), "outside scripts/consent", "gateway.json")
# hooks/consent_guard.py missing: the fix is to restore it, not to edit gateway.json (the file the row named before).
# Red before, against 16b7781: "consent_guard.py missing: names ('restore hooks/consent_guard.py', 'git checkout
# hooks/consent_guard.py') -- [Errno 2] No such file or directory: '.../hooks/consent_guard.py' -- fix
# config/gateway.json (examples/gateway.json is the template: ...)" and "does not send the user to gateway.json".
r = fails("consent_guard.py missing", dict(consent_guard="missing"), "restore hooks/consent_guard.py", "git checkout hooks/consent_guard.py")
check("consent_guard.py missing: does not send the user to gateway.json", "gateway.json" not in r.detail, r.detail)
fails("adapter not there", dict(adapter="not-there"), "not there", "scripts/consent/absent")
fails("adapter not executable", dict(adapter_mode=0o644), "not executable", "chmod +x")
fails("built-in adapter without gum", dict(tools=("omarchy-launch-floating-terminal-with-presentation",)), "`gum`", "install gum")
fails("built-in adapter without the Omarchy launcher", dict(tools=("gum",)), "omarchy-launch-floating-terminal-with-presentation", "another adapter")
fails("no project declares production", dict(projects="none"), "no project", "production", "never open")
fails("no project at all", dict(projects="absent"), "no project", "production")
fails("a project's production is invalid", dict(projects="invalid"), "app.claude.json", "fix the project")
fails("no settings.json", dict(entry="no-settings"), "settings.json", "plasma sync --apply")
fails("settings.json without the --consent entry", dict(entry="missing"), "--consent", "plasma sync --apply")
fails("entry without onFailure", dict(on_failure=None), "onFailure", '"block"', "plasma sync --apply")
fails("entry with onFailure allow", dict(on_failure="allow"), "onFailure", '"allow"', "plasma sync --apply")
fails("timeout_s equal to the hook's timeout (the boundary)", dict(timeout_s=300), "timeout_s is 300", "300", "lower timeout_s")
fails("timeout_s above the hook's timeout", dict(timeout_s=500), "timeout_s is 500", "lower timeout_s")
world(timeout_s=299)
r = row()
check("timeout_s one below the hook's timeout: PASS", r.level == "PASS", r)

# ---------------------------------------------------------------- the smoke test
fails("entry pointing at a .py that is not there", dict(entry="nofile"), "smoke test", "`git status` exited 2, want 0", "gone/guard_tool_use.py", "plasma sync --apply")
fails("a guard that always exits 0", dict(guard="always0"), "smoke test", "git push origin main", "exited 0, want 2")
fails("a guard that refuses git status too", dict(guard="always2"), "`git status` exited 2, want 0")
fails("a guard that hangs, under the entry's own cap", dict(guard="hang", cap=2, timeout_s=1), "did not answer in 2 s")
world(guard="hang", cap=2, timeout_s=1)
t0 = __import__("time").monotonic()
row()
check("the hang is bounded by the entry's timeout (2 s, took %.1f)" % (__import__("time").monotonic() - t0),
      __import__("time").monotonic() - t0 < 10, "")

# exit 2 on the push with another text: the contract word is required, not just the exit code
r = fails("a guard that answers the push with CONSENT_ERROR (the guard of this branch, before U1c)", dict(guard="exit2-other"),
          "as wanted but its stderr has no CONSENT_UNATTENDED:")

# ---------------------------------------------------------------- the first problem wins
world(gateway="broken", entry="no-settings", projects="none")
r = row()
check("gateway.json broken, no project and no settings.json: the gateway is named, once", r.level == "FAIL" and "gateway.json" in r.detail
      and "settings.json" not in r.detail.split("--")[0], r.detail)
world(projects="none", entry="no-settings")
r = row()
check("no production and no settings.json: production first", r.level == "FAIL" and "production" in r.detail, r.detail)
world(entry="nofile", timeout_s=300)
r = row()
check("timeout_s at the cap and a dead entry: the timing is named before the smoke test", "timeout_s" in r.detail, r.detail)

# ---------------------------------------------------------------- control: a row that only checks that the entry exists
world(entry="nofile")
real_probe = getattr(cli, "consent_probe", None)
cli.consent_probe = lambda *a, **k: None
try:
    r = row()
finally:
    if real_probe is not None:
        cli.consent_probe = real_probe
    else:
        del cli.consent_probe
check("control: with the smoke test removed the entry pointing at a missing .py is a PASS (the smoke test is what fails it)",
      r.level == "PASS", r)
world(entry="nofile")
r = row()
check("and with the smoke test back it is a FAIL", r.level == "FAIL", r)

# ---------------------------------------------------------------- the integrations row with consent on (the KeyError U3 left)
world(consent=True)
# This case asks the OS gate itself, so the gate is this system's here, not the one held open above. Red on 889ad34, macOS CI
# (run 47877594613): "integrations row with consent on: Linux-only SKIP on darwin, no KeyError -- [...]" (the gate held open).
sysutil.LINUX = sys.platform.startswith("linux")
try:
    out = cli.integrations_row()
    if sys.platform == "linux":
        got = [x for x in out if "consent is on" in x.detail]
        check("integrations row with consent on: a PASS line for consent, no KeyError", len(got) == 1 and got[0].level == "PASS", out)
    else:
        got = [x for x in out if "consent is Linux-only" in x.detail]
        check("integrations row with consent on: Linux-only SKIP on %s, no KeyError" % sys.platform,
              len(got) == 1 and got[0].level == "SKIP" and got[0].detail.startswith(cli.NOT_ARMED), out)
except KeyError as e:
    check("integrations row with consent on: a PASS line for consent, no KeyError", False, "KeyError %s" % e)
finally:
    sysutil.LINUX = True
    os.environ["PATH"] = REAL_PATH
    lib.ROOT = REAL_ROOT
world(consent=False)
out = cli.integrations_row()
check("integrations row with consent off: a SKIP line for consent",
      any(x.level == "SKIP" and "consent is off" in x.detail for x in out), out)
os.environ["PATH"] = REAL_PATH
lib.ROOT = REAL_ROOT

# ---------------------------------------------------------------- result
sandbox.cleanup(bool(failures))
if failures:
    print("FAIL: %d of %d checks" % (len(failures), n_cases[0]))
    for f in failures:
        print("  " + f)
    sys.exit(1)
print("OK: %d checks" % n_cases[0])
