#!/usr/bin/env python3
"""Cases for the consent window: consent_guard.py, run through its entry point `guard_tool_use.py --consent`.
Run: python3 hooks/test_consent_guard.py

Moved out of test_guard_tool_use.py with the consent code (the rows, the flows and the toy worlds as they were; the
runner and the harness copied). Each case builds a scratch plasma with a copy of BOTH files under test, the guard
named by GUARD_UNDER_TEST and the consent_guard.py beside it (test_consent_mutants.py mutates that one), and calls
`--consent` on the guard, so a row fails both when the consent code is wrong and when the guard stops handing the
call to it. Runs under `plasma test`; test_consent_mutants.py runs it against every consent mutant, on demand.
"""
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor

if sys.platform != "linux":  # consent is Linux-only; before `resource`, which Windows has not got
    print("NOT RUN, NOT ARMED: the consent window is Linux-only (it is not offered on %s)" % sys.platform)
    sys.exit(77)
import resource  # noqa: E402

sys.dont_write_bytecode = True  # no guard .pyc under hooks/, whoever runs this
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tests"))
import sandbox  # noqa: E402

GUARD = os.environ.get("GUARD_UNDER_TEST") or os.path.join(HERE, "guard_tool_use.py")
REPO = sandbox.mkdtemp("guard-test-repo-")
# Alerts from these cases are test artefacts. Without this, security_audit.py's
# audit_log_scan reads every run of this suite as a batch of CRITICAL incidents.
LOGS = sandbox.mkdtemp("guard-test-logs-")
# The consent code under test: the consent_guard.py beside the guard under test.
CONSENT = os.path.join(os.path.dirname(GUARD), "consent_guard.py")

# ------------------------------------------------------------------ consent window (--consent)
#
# `--consent` loads <stack>/config/gateway.json (the stack) and the `production` of the project of the project the call
# runs in, validates both, and rejects every call with CONSENT_ERROR when either is invalid (1.1 U1a; the
# rules themselves come with U1b and U1c). Each case builds a scratch engine with its own copy of the guard under
# test, because the guard finds its adapter from its location, and a toy HOME (<engine>/home) whose <stack> is the stack
# and whose ~/.plasma/state holds the log. Red before T3 (the guard read <engine>/config): "<label>: consent_config refused:
# <engine>/config/gateway.json cannot be read" on every row, and "consent.log" found nowhere (it went to XDG_STATE_HOME). consent_config() and production_error() are
# also called directly: they are the one definition the doctor row and lib.project_error import.
import copy


def good_gateway():
    return {"_doc": "fixture", "consent": {"adapter": "omarchy", "timeout_s": 120, "rules": [
        {"id": "push-production", "match": "production.branches", "label": "Push to a production branch",
         "risks": ["What is pushed goes live", "The deploy may run database migrations against real data"]},
        {"id": "production-command", "match": "production.commands", "label": "Command that acts on production",
         "risks": ["It acts on production or on a real account", "It may not be reversible"]}]}}


def gw(**consent):
    d = good_gateway()
    d["consent"].update(consent)
    return d


def gw_rule(**rule):
    d = good_gateway()
    d["consent"]["rules"][0].update(rule)
    return d


def gw_drop(key):
    d = good_gateway()
    del d["consent"]["rules"][0][key]
    return d


def scratch_home(guard):
    """The toy HOME of a scratch engine (<engine>/home), or None for the real guard's own checkout."""
    d = os.path.join(os.path.dirname(os.path.dirname(guard)), "home")
    return d if guard != GUARD else None


_ADAPTER = "adapter outside scripts/consent"
# (label, gateway.json as a function of the scratch plasma: a dict, a str written as it is, or None for no
# file; the text the error must contain, or None when it must be accepted). Run twice: through the function
# and through `--consent`, so a validator that is right and a hook that does not call it both fail.
# Red before, against ff74287 (no consent_config in the guard): 39 rows "consent_config missing from the guard"; with the production rows (12), the project rows (9) and 3 of the 4 mode rows, 63 of 64 consent rows fail.
# Control, a validator that accepts everything (consent_config returning without reading the file,
# production_error returning None, `--consent` returning at once): 47 of the 64 consent rows fail, one line per
# bad row ("unknown top-level key accepted: wanted an error containing 'unknown key'", "adapter /usr/bin/true
# accepted: wanted an error containing 'adapter outside scripts/consent'", "the file is missing accepted:
# wanted an error containing 'gateway.json'", "production a list accepted: ...", "the project's production
# is invalid: wanted rc=2 'a.claude.json', got rc=0", "Read with a bad configuration: wanted rc=2
# 'CONSENT_ERROR:', got rc=0", "the CONSENT_ERROR names no 'gateway.json': ''") and the 17 rows that expect acceptance pass.
CONSENT_CONFIG = [
    ("the plan's document", lambda f: good_gateway(), None),
    ("notify present and not looked at", lambda f: dict(good_gateway(), notify={"command": 5, "x": [1]}), None),
    ("adapter omarchy", lambda f: gw(adapter="omarchy"), None),
    ("adapter scripts/consent/otro", lambda f: gw(adapter="scripts/consent/otro"), None),
    ("adapter absolute inside scripts/consent", lambda f: gw(adapter=f + "/scripts/consent/otro"), None),
    ("timeout_s 1", lambda f: gw(timeout_s=1), None),
    ("unknown top-level key", lambda f: dict(good_gateway(), extra=1), "unknown key"),
    ("unknown key in consent", lambda f: gw(extra=1), "unknown key"),
    ("unknown key in a rule", lambda f: gw_rule(extra=1), "unknown key"),
    ("consent missing", lambda f: {"notify": {}}, "consent"),
    ("consent not an object", lambda f: {"consent": []}, "consent"),
    ("match unknown", lambda f: gw_rule(match="production.tags"), "match"),
    ("match missing", lambda f: gw_drop("match"), "match"),
    ("timeout_s a string", lambda f: gw(timeout_s="120"), "timeout_s"),
    ("timeout_s 0", lambda f: gw(timeout_s=0), "timeout_s"),
    ("timeout_s negative", lambda f: gw(timeout_s=-5), "timeout_s"),
    ("timeout_s 1.5", lambda f: gw(timeout_s=1.5), "timeout_s"),
    ("timeout_s true", lambda f: gw(timeout_s=True), "timeout_s"),
    ("rules empty", lambda f: gw(rules=[]), "rules"),
    ("rules not a list", lambda f: gw(rules={}), "rules"),
    ("risks empty list", lambda f: gw_rule(risks=[]), "risks"),
    ("risks holds an empty string", lambda f: gw_rule(risks=["ok", ""]), "risks"),
    ("risks not a list", lambda f: gw_rule(risks="It may fail"), "risks"),
    ("label empty", lambda f: gw_rule(label=" "), "label"),
    ("id empty", lambda f: gw_rule(id=""), "id"),
    ("id repeated", lambda f: gw_rule(id="production-command"), "id"),
    ("adapter /usr/bin/true", lambda f: gw(adapter="/usr/bin/true"), _ADAPTER),
    ("adapter ~/x", lambda f: gw(adapter="~/x"), _ADAPTER),
    ("adapter scripts/consent/../x", lambda f: gw(adapter="scripts/consent/../x"), _ADAPTER),
    ("adapter an absolute path that climbs out", lambda f: gw(adapter=f + "/scripts/consent/../../hooks/guard_tool_use.py"), _ADAPTER),
    ("adapter a symlink that leaves the folder", lambda f: gw(adapter="scripts/consent/link-out"), _ADAPTER),
    ("adapter in a sibling folder with the same prefix", lambda f: gw(adapter="scripts/consent-evil/x"), _ADAPTER),
    ("adapter the folder itself", lambda f: gw(adapter="scripts/consent"), _ADAPTER),
    ("adapter absolute outside plasma", lambda f: gw(adapter="/bin/sh"), _ADAPTER),
    ("adapter empty", lambda f: gw(adapter=""), "adapter"),
    ("adapter not a string", lambda f: gw(adapter=5), "adapter"),
    ("the file does not parse", lambda f: '{"consent": [', "gateway.json"),
    ("the file is not an object", lambda f: "[]", "gateway.json"),
    ("the file is missing", lambda f: None, "gateway.json"),
]

# (label, value of a project's `production`, the text the error must contain, or None when accepted).
# Red before: 12 rows "production_error missing from the guard"; the accept-everything control is above.
CONSENT_PRODUCTION = [
    ("both lists", {"branches": ["main"], "commands": ["gh pr merge", "mcp__neon-x__run_sql"]}, None),
    ("both lists empty", {"branches": [], "commands": []}, None),
    ("only commands", {"commands": ["vercel deploy"]}, None),
    ("unknown key", {"branches": [], "commands": [], "tags": []}, "unknown key"),
    ("production a list", ["main"], "production"),
    ("production a string", "main", "production"),
    ("production null", None, "production"),
    ("branches a string", {"branches": "main", "commands": []}, "branches"),
    ("commands a string", {"branches": [], "commands": "gh pr merge"}, "commands"),
    ("branches holds an empty string", {"branches": [""], "commands": []}, "branches"),
    ("commands holds a blank string", {"branches": [], "commands": ["  "]}, "commands"),
    ("commands holds a number", {"branches": [], "commands": [1]}, "commands"),
]

# Projects of a scratch plasma, each a function of the scratch plasma: {name: project}. A project_path of
# "{f}/p/..." is made a directory. (label, projects, cwd of the call, rc, text of the error)
_PROD_BAD = {"branches": "main"}
_PROD_OK = {"branches": ["main"], "commands": []}
CONSENT_PROJECTS = [
    ("the project's production is invalid",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_BAD}}, "/p/a", 2, "a.claude.json"),
    ("the same, from a subdirectory of the project",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_BAD}}, "/p/a/src", 2, "production"),
    ("the project's production is valid",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_OK}}, "/p/a", 0, ""),
    ("the project has no production",
     lambda f: {"a": {"project_path": f + "/p/a"}}, "/p/a", 0, ""),
    ("another project's production is invalid",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_BAD},
                "b": {"project_path": f + "/p/b", "production": _PROD_OK}}, "/p/b", 0, ""),
    ("a directory no project owns",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_BAD}}, "/p", 0, ""),
    ("the deepest project is the project's: invalid parent, valid child",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_BAD},
                "c": {"project_path": f + "/p/a/c", "production": _PROD_OK}}, "/p/a/c", 0, ""),
    ("the deepest project is the project's: valid parent, invalid child",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_OK},
                "c": {"project_path": f + "/p/a/c", "production": _PROD_BAD}}, "/p/a/c", 2, "c.claude.json"),
    ("a sibling with the same name prefix is not the project",
     lambda f: {"a": {"project_path": f + "/p/a", "production": _PROD_BAD}}, "/p/ab", 0, ""),
]
# E7: a project_path may be written `~/...` or `<ROOT>/...` (plasma's lib.expand reads both), and the guard reads the
# project files itself. Red before (the guard realpath'd the text, a folder named `<ROOT>` or `~` under the cwd):
#   "project_path <ROOT>/...: wanted rc=2 'a.claude.json', got rc=0", the same for `~/...`, and
#   "a relative project_path is refused: wanted rc=2 'project_path', got rc=0".
# Controls: the absolute rows above, and a valid production under each spelling (rc 0).
CONSENT_PROJECTS += [
    ("project_path <ROOT>/...: invalid production applies",
     lambda f: {"a": {"project_path": "<ROOT>/p/a", "production": _PROD_BAD}}, "/p/a", 2, "a.claude.json"),
    ("project_path <ROOT>/...: valid production, nothing refused",
     lambda f: {"a": {"project_path": "<ROOT>/p/a", "production": _PROD_OK}}, "/p/a", 0, ""),
    ("project_path <ROOT>/... normalised: a/../a",
     lambda f: {"a": {"project_path": "<ROOT>/p/b/../a", "production": _PROD_BAD}}, "/p/a", 2, "a.claude.json"),
    ("project_path <ROOT>/... is not another project's directory",
     lambda f: {"a": {"project_path": "<ROOT>/p/a", "production": _PROD_BAD}}, "/p/b", 0, ""),
    ("project_path ~/...: invalid production applies",
     lambda f: {"a": {"project_path": "~/p/a", "production": _PROD_BAD}}, "/p/a", 2, "a.claude.json", True),
    ("project_path ~/...: valid production, nothing refused",
     lambda f: {"a": {"project_path": "~/p/a", "production": _PROD_OK}}, "/p/a", 0, "", True),
    # A project_path written <STACK>/... (the stack <stack>, which project_error accepts) is read like ~/...; red before: "project_path
    # <STACK>/...: wanted rc=2 'a.claude.json', got rc=2 CONSENT_ERROR: ... project_path '<STACK>/p/a' is neither absolute nor ..."
    ("project_path <STACK>/...: invalid production applies",
     lambda f: {"a": {"project_path": "<STACK>/p/a", "production": _PROD_BAD}}, "/p/a", 2, "a.claude.json", "stack"),
    ("project_path <STACK>/...: valid production, nothing refused",
     lambda f: {"a": {"project_path": "<STACK>/p/a", "production": _PROD_OK}}, "/p/a", 0, "", "stack"),
    ("a relative project_path is refused",
     lambda f: {"a": {"project_path": "p/a", "production": _PROD_BAD}}, "/p/a", 2, "project_path"),
    # red before: "wanted ... '<STACK>/...' in the output" -- the refusal listed ~/... and <ROOT>/... only, though <STACK>/... is read too
    ("a relative project_path's refusal names every form read: <STACK>/... too",
     lambda f: {"a": {"project_path": "p/a", "production": _PROD_BAD}}, "/p/a", 2, "<STACK>/..."),
    ("an unexpandable <ROOT>x project_path is refused",
     lambda f: {"a": {"project_path": "<ROOT>p/a", "production": _PROD_BAD}}, "/p/a", 2, "project_path"),
]
# Control: a hook that does not check the project (mutant "consent: production of the project not checked")
# fails the invalid rows with "wanted rc=2 'a.claude.json', got rc=0".


def stack_of(d):
    """The toy stack of the scratch engine `d`: <stack> of its toy HOME."""
    return sandbox.stack_of(os.path.join(d, "home"))


def consent_plasma(gateway, projects=None, symlinks=True):
    """A scratch engine: a copy of the guard under test and of its consent_guard.py at hooks/, and scripts/consent/ with an
    adapter and a symlink that leaves it; and its toy HOME (home/), whose stack (home/stack) holds config/gateway.json as
    `gateway` says (a dict, text, or None for no file) and config/projects/<name>.claude.json. Returns (engine dir, the
    guard inside it)."""
    d = sandbox.mkdtemp("guard-test-consent-")
    stack = stack_of(d)
    guard = os.path.join(d, "hooks", "guard_tool_use.py")
    os.makedirs(os.path.dirname(guard))
    shutil.copyfile(GUARD, guard)
    shutil.copyfile(CONSENT, os.path.join(d, "hooks", "consent_guard.py"))
    os.makedirs(os.path.join(stack, "config", "projects"))
    os.makedirs(os.path.join(d, "scripts", "consent"))
    os.makedirs(os.path.join(d, "scripts", "consent-evil"))
    for sub in ("p/a/src", "p/a/c", "p/ab", "p/b"):
        os.makedirs(os.path.join(d, sub))
    open(os.path.join(d, "scripts", "consent", "otro"), "w").write("#!/bin/sh\n")
    open(os.path.join(d, "scripts", "consent-evil", "x"), "w").write("#!/bin/sh\n")
    if symlinks:
        os.symlink("/usr/bin/true", os.path.join(d, "scripts", "consent", "link-out"))
    if gateway is not None:
        with open(os.path.join(stack, "config", "gateway.json"), "w", encoding="utf-8") as fh:
            fh.write(gateway if isinstance(gateway, str) else json.dumps(gateway))
    for name, prof in (projects or {}).items():
        with open(os.path.join(stack, "config", "projects", name + ".claude.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(prof, project=name), fh)
    return d, guard


_CONSENT_MODULE = []


def consent_module():
    """consent_guard.py under test, loaded once, for the calls of its two importable functions."""
    if not _CONSENT_MODULE:
        spec = importlib.util.spec_from_file_location("guard_consent_under_test", CONSENT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CONSENT_MODULE.append(mod)
    return _CONSENT_MODULE[0]


def consent_config_row(label, doc_fn, want):
    f, guard = consent_plasma(None)
    stack = stack_of(f)
    doc = doc_fn(f)
    if doc is not None:
        with open(os.path.join(stack, "config", "gateway.json"), "w", encoding="utf-8") as fh:
            fh.write(doc if isinstance(doc, str) else json.dumps(doc))
    mod = consent_module()
    if not hasattr(mod, "consent_config"):
        return "consent_config missing from the guard"
    try:
        cfg, err = mod.consent_config(f, stack), None
    except ValueError as e:
        cfg, err = None, str(e)
    if want is None and err is not None:
        return "%s refused by consent_config: %s" % (label, err[:160])
    if want is not None:
        if err is None:
            return "%s accepted: wanted an error containing %r" % (label, want)
        if want.lower() not in err.lower() or "gateway.json" not in err:
            return "%s: wanted %r and the file name in the error, got %r" % (label, want, err[:160])
    if want is None:
        adapter = cfg.get("adapter") if isinstance(cfg, dict) else None
        base = os.path.join(f, "scripts", "consent") + "/"
        if not isinstance(adapter, str) or not adapter.startswith(base):
            return "%s: consent_config gave the adapter %r, wanted a path under %s" % (label, adapter, base)
    # Through the hook: a valid file lets a Bash call through, an invalid one refuses it with the file name.
    rc, err = run_tool("Bash", {"command": "git status"}, None, guard, ["--consent"])
    if want is None:
        return None if rc == 0 else "%s: --consent refused a valid configuration (rc=%s %s)" % (label, rc, err.strip()[:120])
    if rc != 2 or not err.startswith("CONSENT_ERROR:") or want.lower() not in err.lower() or "gateway.json" not in err:
        return "%s: --consent wanted rc=2 'CONSENT_ERROR:' and %r, got rc=%s %s" % (label, want, rc, err.strip()[:120])
    return bad_message(err)


def consent_production_row(label, value, want):
    mod = consent_module()
    if not hasattr(mod, "production_error"):
        return "production_error missing from the guard"
    err = mod.production_error(value)
    if want is None:
        return None if err is None else "%s refused by production_error: %s" % (label, err[:160])
    if err is None:
        return "%s accepted: wanted an error containing %r" % (label, want)
    if want.lower() not in err.lower():
        return "%s: wanted %r in the error, got %r" % (label, want, err[:160])
    return None


def consent_project_row(label, projects_fn, cwd, want, why, home=False):
    """`home`: the guard's HOME is the scratch engine's toy home, so a `~/...` project_path lands inside it."""
    f, guard = consent_plasma(good_gateway())
    stack = stack_of(f)
    for name, prof in projects_fn(f).items():
        with open(os.path.join(stack, "config", "projects", name + ".claude.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(prof, project=name), fh)
    env = {"CLAUDE_PROJECT_DIR": f}
    where = (stack if home == "stack" else f + "/home" if home else f) + cwd   # a `~/` project_path lands in the toy home, a `<ROOT>/` one in the engine
    os.makedirs(where, exist_ok=True)
    rc, err = run_tool("Bash", {"command": "git status"}, env, guard, ["--consent"], cwd=where)
    if rc != want or why.lower() not in err.lower() or (want == 2 and not err.startswith("CONSENT_ERROR:")):
        return "%s: wanted rc=%s %r, got rc=%s %s" % (label, want, why, rc, err.strip()[:120])
    return bad_message(err) if rc == 2 else None


def consent_mode_row(name):
    """The rest of `--consent`: what it refuses besides a bad configuration, and what it does not run."""
    f, guard = consent_plasma(good_gateway())
    bad, bad_guard = consent_plasma(gw(timeout_s=0))
    if name == "core-not-run":
        # Only the consent rules run in this mode (1.1 5.2): a core refusal is not its to give.
        rc, err = run_tool("Bash", {"command": "cat .env.local"}, None, guard, ["--consent"])
        return None if rc == 0 else "--consent ran the core: rc=%s %s" % (rc, err.strip()[:100])
    if name == "exclusive":
        for argv in (["--consent", "--project", "fx"], ["--project", "fx", "--consent"], ["--consent", "x"]):
            rc, err = run_tool("Bash", {"command": "git status"}, None, guard, argv)
            if rc != 2 or "arguments" not in err:
                return "%s: wanted rc=2 'arguments', got rc=%s %s" % (" ".join(argv), rc, err.strip()[:100])
        return None
    if name == "every-call":
        # A configuration that cannot be applied refuses every call, whatever the tool and whether or not
        # there is a payload; the Edit tool is not routed here (the hook row's matcher is Bash|mcp__.*).
        for tool, ti in (("Read", {"file_path": "/tmp/x"}), ("mcp__x__y", {}), (None, "")):
            rc, err = (run_tool(tool, ti, None, bad_guard, ["--consent"]) if tool else
                       run_payload(ti, None, bad_guard, ["--consent"]))
            if rc != 2 or not err.startswith("CONSENT_ERROR:"):
                return "%s with a bad configuration: wanted rc=2 'CONSENT_ERROR:', got rc=%s %s" % (tool, rc, err.strip()[:100])
        return None
    if name == "message":
        # The refusal names the file, the fix and the way back (1.1 section 4), on one line. plasma sync refuses --apply without a
        # project or --all. Red before: "the CONSENT_ERROR names no 'plasma sync --apply --all': ...".
        rc, err = run_tool("Bash", {"command": "git status"}, None, bad_guard, ["--consent"])
        for part in ("gateway.json", "integrations.consent", "plasma sync --apply --all", "instead"):
            if part not in err:
                return "the CONSENT_ERROR names no %r: %r" % (part, err.strip()[:200])
        return bad_message(err)
    return "unknown mode row %s" % name


CONSENT_MODE_ROWS = ["core-not-run", "exclusive", "every-call", "message"]

# A tool event the hook cannot read is refused, never waved through: empty, malformed or non-object stdin is one
# CONSENT_ERROR line and exit 2 (exit 0 stays for a valid event that matches no rule, the no-match flow row).
# Red before, against bd80cf7 (stdin that does not parse read as {}, a list matched against nothing), each row
# "<label>: wanted rc=2 and one CONSENT_ERROR line, got rc=0 ''".
CONSENT_STDIN = [("empty stdin", ""), ("malformed stdin", '{"tool_name": "Bash", '), ("a JSON list", "[]")]


def consent_stdin_row(label, raw):
    f, guard = consent_plasma(good_gateway())
    rc, err = run_payload(raw, None, guard, ["--consent"])
    if rc != 2 or not err.startswith("CONSENT_ERROR:") or "stdin" not in err:
        return "%s: wanted rc=2 and one CONSENT_ERROR line naming stdin, got rc=%s %r" % (label, rc, err.strip()[:160])
    why = bad_message(err)
    return "%s: %s" % (label, why) if why else None


# A registered project file the guard cannot read, or one without a usable project_path, leaves it unable to tell
# which production policy covers a call: every call is refused with one CONSENT_ERROR line that names the file. An
# empty config/projects, or none at all, still loads. (label, the file's text, or "dir" for a folder in its place, or
# None to remove config/projects; the text the error must contain, or None when the call must pass.)
# Red before, against bd80cf7 (such a file skipped, so its production never applied), each refusing row
# "<label>: wanted rc=2 and one CONSENT_ERROR line naming 'bad.claude.json', got rc=0 ''".
CONSENT_PROFILES = [
    ("a project file that does not parse", '{"project_path": ', "bad.claude.json"),
    ("a project file that cannot be read (a folder)", "dir", "bad.claude.json"),
    ("a project file that is a JSON list", "[]", "bad.claude.json"),
    ("a project file without project_path", '{"production": {"branches": ["main"], "commands": []}}', "bad.claude.json"),
    ("a project file whose project_path is a number", '{"project_path": 5}', "bad.claude.json"),
    ("a project file whose project_path is empty", '{"project_path": ""}', "bad.claude.json"),
    ("an empty config/projects", "", None),
    ("no config/projects", None, None),
]


def consent_profile_row(label, text, want):
    f, guard = consent_plasma(good_gateway())
    pdir = os.path.join(stack_of(f), "config", "projects")
    if text is None:
        os.rmdir(pdir)
    elif text == "dir":
        os.makedirs(os.path.join(pdir, "bad.claude.json"))
    elif text:
        with open(os.path.join(pdir, "bad.claude.json"), "w", encoding="utf-8") as fh:
            fh.write(text)
    rc, err = run_tool("Bash", {"command": "git status"}, None, guard, ["--consent"])
    if want is None:
        return None if rc == 0 else "%s: wanted rc=0, got rc=%s %r" % (label, rc, err.strip()[:160])
    if rc != 2 or not err.startswith("CONSENT_ERROR:") or want not in err:
        return "%s: wanted rc=2 and one CONSENT_ERROR line naming %r, got rc=%s %r" % (label, want, rc, err.strip()[:160])
    why = bad_message(err)
    return "%s: %s" % (label, why) if why else None

# ------------------------------------------------------------------ the window (1.1 U1c)
#
# The adapter under test is always a fake: a shell script in the toy plasma's scripts/consent/ that records what
# it was given in $FAKE_OUT (its $1, the request, the modes of the file and of its directory, its pid, one line
# per call) and exits as $FAKE_MODE says (yes: 0; no: 1; code3: 3 with a reason on stderr; code4: 4; code7: 7; sleep: a child that sleeps 30 s, then 0). No real window is ever
# opened. XDG_RUNTIME_DIR points at a temp dir and HOME is the scratch engine's toy home, so the real consent.log is never
# written: it goes to ~/.plasma/state/consent.log.
#
# Red before, against the guard of U1b (9f5ac1f, a match exits 2 `CONSENT_ERROR: not wired yet`): 84 rows fail
# (68 match rows, 2 rule rows, 14 of the 15 flow rows; the 15th, a call that matches nothing, passes), each as "<label>: wanted rc=2 'CONSENT_DECLINED:' after one adapter call, got rc=2 CONSENT_ERROR:
# not wired yet: the call matches the rule ... (adapter calls: 0)", and the CONSENT_FLOW rows (the request, yes,
# no, timeout, missing adapter, unattended, the log) fail on the same output. The rows that do not match pass.
# Control, one named mutant per behaviour (test_consent_mutants.py, "consent: ..."): the four the plan names
# (unattended opens a window, an exit other than 0 taken as a yes, an expired cap taken as a yes, the log not
# written), and one each for the request left on disk, the request readable by others, a missing adapter taken as a
# yes, and the adapter left running after the cap.
FAKE_ADAPTER = """#!/bin/sh
if [ -n "$FAKE_OUT" ]; then
  echo "$$" > "$FAKE_OUT/pid"
  echo "$1" > "$FAKE_OUT/arg1"
  stat -c %a "$1" > "$FAKE_OUT/file-mode"
  stat -c %a "$(dirname "$1")" > "$FAKE_OUT/dir-mode"
  cp "$1" "$FAKE_OUT/request.json"
  echo call >> "$FAKE_OUT/calls"
fi
case "$FAKE_MODE" in
  yes) exit 0 ;;
  sleep) sleep 30 & echo "$!" > "$FAKE_OUT/child-pid"; wait; exit 0 ;;
  code7) echo "adapter broke" >&2; exit 7 ;;
  code3) echo "no WAYLAND_DISPLAY: cannot open a window" >&2; echo "second line" >&2; exit 3 ;;
  code3long) printf 'x%.0s' $(seq 1 300) >&2; echo >&2; exit 3 ;;
  code3bare) exit 3 ;;
  code4) exit 4 ;;
  *) exit 1 ;;
esac
"""


def install_fake(plasma, name="fake", mode=0o755):
    p = os.path.join(plasma, "scripts", "consent", name)
    with open(p, "w") as fh:
        fh.write(FAKE_ADAPTER)
    os.chmod(p, mode)


def consent_call(guard, tool, ti, cwd, mode, env=None, payload=None, runtime=None):
    """One `--consent` call with the fake adapter answering `mode`. Returns a namespace: rc, err, took, out (the
    directory the fake records in), runtime (the XDG dir), state (the toy home's ~/.plasma/state), calls (how many times it
    ran), request (the request it was handed, {} when never called) and the log lines."""
    out, rt = (sandbox.mkdtemp("guard-test-%s-" % n) for n in ("fake", "runtime"))
    st = os.path.join(scratch_home(guard), ".plasma", "state")
    e = {"FAKE_OUT": out, "FAKE_MODE": mode, "XDG_RUNTIME_DIR": runtime or rt}
    e.update(env or {})
    log = os.path.join(st, "consent.log")
    before = len(open(log).read().splitlines()) if os.path.exists(log) else 0   # a toy home is shared by the calls of one plasma
    start = time.monotonic()
    rc, err = run_payload(json.dumps(dict({"tool_name": tool, "tool_input": ti, "cwd": cwd}, **(payload or {}))),
                          e, guard, ["--consent"])
    took = time.monotonic() - start

    def read(name):
        p = os.path.join(out, name)
        return open(p).read() if os.path.exists(p) else ""
    try:
        request = json.loads(read("request.json"))
    except ValueError:
        request = {}
    every = open(log).read().splitlines() if os.path.exists(log) else []
    lines = every[before:]
    return types.SimpleNamespace(rc=rc, err=err, took=took, out=out, runtime=rt, state=st, read=read, request=request,
                                 calls=len(read("calls").splitlines()), log=lines, log_all=every)


def flow_plasma(adapter="scripts/consent/fake", timeout_s=120, fake=True, fake_mode=0o755, root=None):
    """A toy plasma for the flow, with a home and so a consent.log of its own: project `toy` rooted at `root` (default: a new temp
    dir), whose production commands include `gh pr merge` and the MCP tool mcp__db-toy__execute_sql. Returns (guard, project root, plasma)."""
    root = root or sandbox.mkdtemp("guard-test-flow-")
    f, guard = consent_plasma(gw(adapter=adapter, timeout_s=timeout_s),
                             {"toy": {"project_path": root, "production": CONSENT_PRODUCTION_TOY}}, symlinks=False)
    if fake:
        install_fake(f, mode=fake_mode)
    return guard, root, f


def flow_call(mode, command="gh pr merge 12", plasma=None, env=None, **kw):
    guard, root, f = plasma or flow_plasma()
    e = {"CLAUDE_PROJECT_DIR": f}
    e.update(env or {})
    return consent_call(guard, "Bash", {"command": command, "description": "merge the pr"}, root, mode, e,
                        payload={"session_id": "sess-1"}, **kw), root


def _says(r, prefix, command="gh pr merge 12"):
    """The message of a block: one line, starts with `prefix`, says not to retry or work around it, and to tell
    the user what was wanted (the command itself)."""
    if r.rc != 2 or not r.err.startswith(prefix) or r.err.strip().count("\n"):
        return "wanted rc=2 and one line starting %r, got rc=%s %r" % (prefix, r.rc, r.err.strip()[:160])
    for part in ("Do not retry it", "work around it", "tell the user what you wanted to run", command):
        if part not in r.err:
            return "%s lacks %r: %r" % (prefix, part, r.err.strip()[:200])
    return None


def _log_ok(r, decision, root_cmd="gh pr merge 12", rule="production-command", sha=None):
    if len(r.log) != 1:
        return "wanted one log line, got %d: %r" % (len(r.log), r.log)
    cols = r.log[0].split("\t")
    if len(cols) != 6:
        return "the log line has %d columns, wanted 6: %r" % (len(cols), r.log[0])
    when, got, digest, project, rules, cmd = cols
    if not re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", when):
        return "the log date is not ISO 8601 UTC: %r" % when
    if got != decision:
        return "the log decision is %r, wanted %r" % (got, decision)
    if not re.match(r"^[0-9a-f]{12}$", digest) or (sha and digest != sha):
        return "the log hash is %r, wanted %s" % (digest, sha or "12 hex digits")
    if project != "toy" or rules != rule or cmd != root_cmd[:200]:
        return "the log names project %r rule %r command %r, wanted toy %r %r" % (project, rules, cmd, rule, root_cmd[:200])
    return None


def flow_request(name):
    r, root = flow_call("yes")
    want = {"project", "cwd", "session_id", "command", "what", "changes", "risks", "requested_at"}
    if r.rc != 0 or set(r.request) != want:
        return "rc=%s, the request has the keys %s, wanted exactly %s" % (r.rc, sorted(r.request), sorted(want))
    q = r.request
    if (q["project"], q["cwd"], q["session_id"], q["command"]) != ("toy", root, "sess-1", "gh pr merge 12"):
        return "project/cwd/session_id/command are %r" % [q[k] for k in ("project", "cwd", "session_id", "command")]
    if q["what"] != "Command that acts on production: merge the pr":
        return "what is %r, wanted the rule's label and the call's description" % q["what"]
    if q["changes"] != ["the command begins with `gh pr merge`, a production command of project toy"]:
        return "changes is %r" % q["changes"]
    if q["risks"] != ["It acts on production or on a real account", "It may not be reversible"]:
        return "risks is %r, wanted the rule's" % q["risks"]
    if not re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", q["requested_at"]):
        return "requested_at is %r, wanted ISO 8601 UTC" % q["requested_at"]
    arg1 = r.read("arg1").strip()
    if os.path.dirname(os.path.dirname(arg1)) != r.runtime:
        return "$1 is %s, wanted a file in a directory under XDG_RUNTIME_DIR %s" % (arg1, r.runtime)
    if r.read("file-mode").strip() != "600" or r.read("dir-mode").strip() != "700":
        return "the request is mode %s in a directory of mode %s, wanted 600 in 700" % (
            r.read("file-mode").strip(), r.read("dir-mode").strip())
    if os.listdir(r.runtime):
        return "the request was left in XDG_RUNTIME_DIR: %s" % os.listdir(r.runtime)
    return None


def flow_mcp(name):
    guard, root, f = flow_plasma()
    big = "select 1; " * 400
    r = consent_call(guard, "mcp__db-toy__execute_sql", {"sql": big}, root, "yes", {"CLAUDE_PROJECT_DIR": f})
    q = r.request
    tool = "mcp__db-toy__execute_sql"
    if r.rc != 0 or not q:
        return "wanted rc=0 after a call of the adapter, got rc=%s %s" % (r.rc, r.err.strip()[:120])
    if not q["command"].startswith(tool + " ") or not 1900 < len(q["command"]) - len(tool) - 1 <= 2000:
        return "command is %d characters starting %r, wanted the tool and its arguments cut at 2000" % (
            len(q["command"]), q["command"][:40])
    if q["what"] != "Command that acts on production" or not any(c.startswith("sql: ") for c in q["changes"]):
        return "what is %r, changes %r" % (q["what"], q["changes"][:2])
    return None


def flow_yes(name):
    r, _ = flow_call("yes")
    if r.rc != 0 or r.err.strip():
        return "yes: wanted rc=0 and no output, got rc=%s %s" % (r.rc, r.err.strip()[:120])
    return _log_ok(r, "approved")


def flow_no(name):
    r, _ = flow_call("no")  # exit 1
    return _says(r, "CONSENT_DECLINED:") or _log_ok(r, "declined")


def flow_other_exit(name):
    """The adapter contract of scripts/consent/omarchy: 0 yes, 1 no, 3 it could not ask (reason on stderr), 4 nobody
    answered in time. Any other exit is a broken adapter, not a no."""
    r, _ = flow_call("code7")
    err = _says(r, "CONSENT_ERROR:") or _log_ok(r, "error")
    if err or "adapter broke" not in r.err or "7" not in r.err:
        return err or "an exit 7 is an error that names the exit and the adapter's stderr: %r" % r.err.strip()[:200]
    r, _ = flow_call("code3")
    err = _says(r, "CONSENT_ERROR:") or _log_ok(r, "error")
    if err:
        return "exit 3: " + err
    if "no WAYLAND_DISPLAY: cannot open a window" not in r.err or "second line" in r.err:
        return "exit 3: the message wants the first line of the adapter's stderr and only it: %r" % r.err.strip()[:300]
    r, _ = flow_call("code3bare")
    err = _says(r, "CONSENT_ERROR:") or _log_ok(r, "error")
    if err:
        return "exit 3 with no stderr: " + err
    r, _ = flow_call("code3long")
    if "x" * 200 not in r.err or "x" * 201 in r.err:
        return "exit 3: the reason is cut at 200 characters: %r" % r.err.strip()[:60]
    r, _ = flow_call("code4")
    if r.took > 8:
        return "exit 4 took %.1f s" % r.took
    return _says(r, "CONSENT_TIMEOUT:") or _log_ok(r, "timeout")


def flow_timeout(name):
    r, _ = flow_call("sleep", plasma=flow_plasma(timeout_s=1))
    if r.took > 8:
        return "the adapter sleeps 30 s and timeout_s is 1: the hook took %.1f s" % r.took
    err = _says(r, "CONSENT_TIMEOUT:") or _log_ok(r, "timeout")
    if err:
        return err
    for name in ("pid", "child-pid"):
        pid = int(r.read(name) or 0)
        # No recorded pid would read as 0, and /proc/0 is never there, so the row passed without the adapter having
        # started anything. Red before (control: the fake's sleep mode without its child-pid line): the row passed;
        # after: "the fake adapter recorded no child-pid".
        if pid <= 0:
            return "the fake adapter recorded no %s" % name
        for _ in range(20):  # a killed process is a zombie until its parent, or init, reaps it
            try:
                alive = open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split()[0] != "Z"
            except OSError:
                alive = False
            if not alive:
                break
            time.sleep(0.1)
        else:
            return "the adapter's %s %d is still running after the cap" % (name, pid)
    return None


def flow_missing(name):
    r, _ = flow_call("yes", plasma=flow_plasma(adapter="scripts/consent/nope", fake=False))
    return _says(r, "CONSENT_ERROR:") or _log_ok(r, "error")


def flow_not_executable(name):
    r, _ = flow_call("yes", plasma=flow_plasma(fake_mode=0o644))
    if r.calls:
        return "an adapter that is not executable was run"
    return _says(r, "CONSENT_ERROR:") or _log_ok(r, "error")


def flow_no_runtime_dir(name):
    r, _ = flow_call("yes", env={"XDG_RUNTIME_DIR": "/nonexistent/runtime"})
    if r.calls:
        return "the adapter ran with no directory for the request"
    return _says(r, "CONSENT_ERROR:") or _log_ok(r, "error")


def flow_unattended(name):
    r, _ = flow_call("yes", env={"PLASMA_CONSENT": "unattended"})
    if r.calls:
        return "unattended: the adapter was called (%d times)" % r.calls
    if os.listdir(r.runtime):
        return "unattended: a request was written: %s" % os.listdir(r.runtime)
    return _says(r, "CONSENT_UNATTENDED:") or _log_ok(r, "unattended")


def flow_attended_values(name):
    for value in ("", "attended", "UNATTENDED"):
        r, _ = flow_call("no", env={"PLASMA_CONSENT": value})
        if r.calls != 1 or not r.err.startswith("CONSENT_DECLINED:"):
            return "PLASMA_CONSENT=%r is not unattended: wanted the window (1 call, DECLINED), got %d calls %r" % (
                value, r.calls, r.err.strip()[:80])
    return None


def flow_no_match(name):
    for env in ({}, {"PLASMA_CONSENT": "unattended"}):
        r, _ = flow_call("yes", "ls -la && gh pr view 12", env=env)
        if r.rc != 0 or r.err or r.calls or r.log or os.listdir(r.runtime):
            return "an action that matches no rule (env %s): rc=%s %r, adapter calls %d, log %r" % (
                env, r.rc, r.err[:80], r.calls, r.log)
    return None


def flow_log(name):
    """One line per decision, appended: two calls, two lines, the directory made when missing; a command of 300
    characters with a tab and a newline is cut at 200 and stays on one line of six columns; the hash is the
    sha256 of the request the adapter was handed."""
    guard, root, f = flow_plasma()
    cmd = "gh pr merge 12\t--x\n" + "y" * 300
    r1, _ = flow_call("yes", cmd, plasma=(guard, root, f))
    r2, _ = flow_call("no", "gh pr merge 13", plasma=(guard, root, f))
    if len(r2.log_all) != 2 or [x.split("\t")[1] for x in r2.log_all] != ["approved", "declined"]:
        return "two decisions: wanted the log lines approved, declined, got %r" % r2.log_all
    cols = r2.log_all[0].split("\t")
    if len(cols) != 6 or cols[5] != cmd.replace("\t", " ").replace("\n", " ")[:200]:
        return "the log line is %d columns, command %r" % (len(cols), cols[-1][:60])
    want = hashlib.sha256(r1.read("request.json").encode()).hexdigest()[:12]
    if cols[2] != want:
        return "the log hash is %s, the sha256[:12] of the request is %s" % (cols[2], want)
    return None


def flow_log_unwritable(name):
    """A log that cannot be written does not change the answer: the user said yes (or no) and that stands."""
    def blocked():
        plasma = flow_plasma()
        os.makedirs(os.path.join(scratch_home(plasma[0]), ".plasma"))
        open(os.path.join(scratch_home(plasma[0]), ".plasma", "state"), "w").close()   # a file where the folder goes
        return plasma
    r, _ = flow_call("yes", plasma=blocked())
    if r.rc != 0:
        return "yes with an unwritable log: wanted rc=0, got rc=%s %s" % (r.rc, r.err.strip()[:120])
    r, _ = flow_call("no", plasma=blocked())
    first, _, warning = r.err.partition("\n")
    r.err = first + "\n"
    if "consent.log could not be written" not in warning:
        return "an unwritable log is not mentioned: %r" % warning
    return _says(r, "CONSENT_DECLINED:")


def flow_two_rules(name):
    """A push to main and a production command in one call is one window, one log line, both rules named. It uses the world's
    repositories but a plasma of its own: the world's log also gets the lines of the rows that run at the same time.
    Red before, with a declined push of another row logged during the call: "log ['...\\tdeclined\\t...\\tpush-production\\tgit push
    origin main', '...\\tapproved\\t...\\tpush-production+production-command\\t...']: wanted one line naming both rules"."""
    w = consent_world()
    guard, _, f = flow_plasma(root=w.root)
    r = consent_call(guard, "Bash", {"command": "git push origin main && gh pr merge 12", "description": "ship it"},
                     w.a, "yes", dict(w.env, CLAUDE_PROJECT_DIR=f))
    q = r.request
    if r.rc != 0 or r.calls != 1:
        return "wanted one adapter call and rc=0, got %d calls rc=%s %s" % (r.calls, r.rc, r.err.strip()[:100])
    if "Push to a production branch" not in q["what"] or "Command that acts on production" not in q["what"]:
        return "what names %r, wanted both labels" % q["what"]
    if not any(c.startswith("push to origin/main") for c in q["changes"]) or not any("gh pr merge" in c for c in q["changes"]):
        return "changes %r lack one of the two matches" % q["changes"]
    if len(q["risks"]) != len(set(q["risks"])) or len(q["risks"]) != 4:
        return "risks %r: wanted the four of both rules, no repeats" % q["risks"]
    if len(r.log) != 1 or r.log[0].split("\t")[4] != "push-production+production-command":
        return "log %r: wanted one line naming both rules" % r.log
    return None


CONSENT_FLOW = {"request": flow_request, "mcp": flow_mcp, "yes": flow_yes, "no": flow_no, "other-exit": flow_other_exit,
                "timeout": flow_timeout, "missing": flow_missing, "not-executable": flow_not_executable,
                "no-runtime-dir": flow_no_runtime_dir, "unattended": flow_unattended,
                "attended-values": flow_attended_values, "no-match": flow_no_match, "log": flow_log,
                "log-unwritable": flow_log_unwritable, "two-rules": flow_two_rules}


def consent_flow_row(name):
    err = CONSENT_FLOW[name](name)
    return "flow %s: %s" % (name, err) if err else None


# ------------------------------------------------------------------ which actions match a rule (1.1 U1b)
#
# Each row feeds one call to `--consent` of the guard under test, copied into a toy plasma (consent_plasma) whose
# project `toy` covers a toy world: repos a and b under one project root, a bare local remote (every real push
# of this suite goes there and nowhere else), repo c and a worktree of a OUTSIDE the project root, and repo d
# with push.default=matching. A call that matches reaches the fake adapter (U1c; U1b printed `CONSENT_ERROR: not
# wired yet` and one `  change:` line per entry instead) and the row reads `changes` from the request the adapter was
# handed; here the adapter answers no, so a match exits 2 `CONSENT_DECLINED:`. One that does not match exits 0, prints
# nothing and never calls the adapter.
# git runs with no user or system config (GIT_CONFIG_GLOBAL), so the machine's own settings decide nothing.
#
# Red before, against the guard of U1a (10182c3: --consent validates and then lets every call through): all 68
# rows that match fail, each as "<label>: wanted rc=2 'CONSENT_ERROR: not wired yet', got rc=0 ", and the 29 rows
# that do not match pass.
# Control, one named mutant per behaviour (test_consent_mutants.py, "consent: ..."): the seven the plan names, refspec
# ignored, push without refspec ignored, --all ignored, unreadable refspec taken as not production, command
# prefix that never matches, nested shells not read, MCP tool never compared, and one each for the destination
# (not the source) deciding, --dry-run, tags only, --force, `cd`, `git -C`, a worktree elsewhere, the rule
# being absent, the 5 s cap on git.
CONSENT_PRODUCTION_TOY = {"branches": ["main"], "commands": ["gh pr merge", "infra/deploy.sh", "ssh deploy@host",
                                                              "mcp__db-toy__execute_sql"]}
_CONSENT_WORLD = []
_CONSENT_WORLD_LOCK = threading.Lock()


def consent_world():
    """The toy world, built once: (a namespace with the scratch plasma, its guard, the repos, the environment)."""
    with _CONSENT_WORLD_LOCK:
        if _CONSENT_WORLD:
            return _CONSENT_WORLD[0]
        root, outside = sandbox.mkdtemp("guard-test-world-"), sandbox.mkdtemp("guard-test-outside-")
        remote = os.path.join(root, "remote.git")
        a, b, d = (os.path.join(root, n) for n in ("a", "b", "d"))
        c, wt = os.path.join(outside, "c"), os.path.join(outside, "wt")
        sandbox.git(root, "init", "--bare", "-b", "main", remote)
        for repo in (a, c):
            os.makedirs(repo)
            sandbox.git(repo, "init", "-b", "main")
            sandbox.git(repo, "remote", "add", "origin", remote)
        os.makedirs(os.path.join(root, "infra"))
        open(os.path.join(root, "infra", "deploy.sh"), "w").write("echo deploy\n")
        open(os.path.join(a, "f"), "w").write("0\n")
        sandbox.git(a, "add", "f")
        sandbox.git(a, "commit", "-m", "initial")
        sandbox.git(a, "push", "-u", "origin", "main")
        for n, msg in enumerate(("add login", "fix typo", "bump version"), 1):
            open(os.path.join(a, "f"), "w").write("%d\n" % n)
            sandbox.git(a, "commit", "-am", msg)
        sandbox.git(root, "clone", remote, b)
        sandbox.git(b, "checkout", "-b", "feature")
        sandbox.git(root, "clone", remote, d)
        sandbox.git(d, "config", "push.default", "matching")
        sandbox.git(c, "commit", "--allow-empty", "-m", "c work")
        sandbox.git(a, "worktree", "add", wt, "-b", "wt-branch")
        plasma, guard = consent_plasma(gw(adapter="scripts/consent/fake"),
                                     {"toy": {"project_path": root, "production": CONSENT_PRODUCTION_TOY}}, symlinks=False)
        install_fake(plasma)
        w = types.SimpleNamespace(
            plasma=plasma, guard=guard, root=root, outside=outside, a=a, b=b, c=c, d=d, wt=wt, remote=remote,
            sha=sandbox.git(a, "rev-parse", "--short", "HEAD").strip(),
            env={"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "CLAUDE_PROJECT_DIR": plasma})
        _CONSENT_WORLD.append(w)
        return w


def consent_match_row(label, tool, ti, cwd, want, env=None, within=None):
    """One call to `--consent`, with the fake adapter answering no. `want` None: exits 0, no output, the adapter
    is not called. A list: exits 2 `CONSENT_DECLINED:`, the adapter was called once, and every string of the list
    is in the `changes` of the request it was handed. Everything is a function of the world."""
    w = consent_world()
    e = dict(w.env)
    e.update(env(w) if env else {})
    r = consent_call(w.guard, tool, ti(w) if callable(ti) else ti, cwd(w), "no", e)
    if within is not None and r.took > within:
        return "%s: took %.1f s, wanted less than %s s (git is capped at 5 s and not asked again)" % (label, r.took, within)
    if want is None:
        if r.rc == 0 and not r.err and r.calls == 0:
            return None
        return "%s: wanted rc=0, no output and no adapter call, got rc=%s %s (adapter calls: %d)" % (
            label, r.rc, r.err.strip()[:200], r.calls)
    if r.rc != 2 or not r.err.startswith("CONSENT_DECLINED:") or r.calls != 1:
        return "%s: wanted rc=2 'CONSENT_DECLINED:' after one adapter call, got rc=%s %s (adapter calls: %d)" % (
            label, r.rc, r.err.strip()[:120], r.calls)
    got = "\n".join(r.request.get("changes", []))
    for need in want(w):
        if need not in got:
            return "%s: the changes of the request lack %r: %s" % (label, need, got[:600])
    return None


def consent_rule_row(label, keep, command, want):
    """A gateway.json with only the rule whose `match` is `keep`: what the other rule would match no longer does
    (removing a rule from the file switches that category off)."""
    gate = gw(adapter="scripts/consent/fake")
    gate["consent"]["rules"] = [r for r in gate["consent"]["rules"] if r["match"] == keep]
    root = sandbox.mkdtemp("guard-test-rules-")
    f, guard = consent_plasma(gate, {"toy": {"project_path": root, "production": CONSENT_PRODUCTION_TOY}}, symlinks=False)
    install_fake(f)
    r = consent_call(guard, "Bash", {"command": command}, root, "no", {"CLAUDE_PROJECT_DIR": f})
    if r.rc != want or (want == 2 and not r.err.startswith("CONSENT_DECLINED:")):
        return "%s: wanted rc=%s, got rc=%s %s" % (label, want, r.rc, r.err.strip()[:120])
    return None


CONSENT_RULES_ONLY = [
    ("only the command rule: a push to main passes", "production.commands", "git push origin main", 0),
    ("only the command rule: a production command matches", "production.commands", "gh pr merge 12", 2),
    ("only the push rule: a production command passes", "production.branches", "gh pr merge 12", 0),
    ("only the push rule: a push to main matches", "production.branches", "git push origin main", 2),
]


def _sh(cmd):
    return lambda w: {"command": cmd(w) if callable(cmd) else cmd}


A_ROOT, A_A, A_B, A_C, A_D, A_WT, A_OUT = (lambda w: w.root), (lambda w: w.a), (lambda w: w.b), (lambda w: w.c), (
    lambda w: w.d), (lambda w: w.wt), (lambda w: w.outside)
LOG3 = '"bump version"; "fix typo"; "add login"'
_push_a = lambda w: ["push to origin/main: main (%s), 3 commit(s) that origin lacks: %s" % (w.sha, LOG3)]
_push_head = lambda w: ["push to origin/main: HEAD (%s), 3 commit(s) that origin lacks: %s" % (w.sha, LOG3)]
_cmd = lambda entry: (lambda w: ["the command begins with `%s`, a production command of project toy" % entry])
_unreadable = lambda w: ["cannot be read before it runs; treated as a push to production (main)"]
_sleepy_git = lambda w: {"PATH": _fake_git(w, "sleep 15") + os.pathsep + os.environ["PATH"]}
_broken_git = lambda w: {"PATH": _fake_git(w, "exit 1") + os.pathsep + os.environ["PATH"]}


_FAKE_GIT_LOCK = threading.Lock()  # the cases run on a thread pool: two rows with one body built one folder at once


def _fake_git(w, body):
    d = os.path.join(w.outside, "fake-" + str(abs(hash(body))))
    with _FAKE_GIT_LOCK:
        if not os.path.isdir(d):
            os.makedirs(d)
            with open(os.path.join(d, "git"), "w") as fh:
                fh.write("#!/bin/sh\n%s\n" % body)
            os.chmod(os.path.join(d, "git"), 0o755)
    return d


# (label, tool, tool_input or a function of the world, cwd as a function of the world, the strings the output must
# hold or None for "does not match"[, a function of the world giving extra environment[, the seconds it may take]])
CONSENT_MATCH = [
    # ---- a push to a production branch
    ("push explicit to main", "Bash", _sh("git push origin main"), A_A, _push_a),
    ("push HEAD:main", "Bash", _sh("git push origin HEAD:main"), A_A, _push_head),
    ("push main:main", "Bash", _sh("git push origin main:main"), A_A, _push_a),
    ("push +main says it rewrites", "Bash", _sh("git push origin +main"), A_A,
     lambda w: _push_a(w) + ["--force: rewrites origin/main"]),
    ("push --force to main", "Bash", _sh("git push --force origin main"), A_A,
     lambda w: _push_a(w) + ["--force: rewrites origin/main"]),
    ("push --force-with-lease to main", "Bash", _sh("git push --force-with-lease origin main"), A_A,
     lambda w: ["--force: rewrites origin/main"]),
    ("push -fu to main", "Bash", _sh("git push -fu origin main"), A_A, lambda w: ["--force: rewrites origin/main"]),
    ("push refs/heads/main, shown as main", "Bash", _sh("git push origin refs/heads/main"), A_A, _push_a),
    ("push HEAD alone, on main", "Bash", _sh("git push origin HEAD"), A_A, _push_head),
    ("push a topic to main, whatever the source", "Bash", _sh("git push origin feature:main"), A_B,
     lambda w: ["push to origin/main: feature"]),
    ("push with no refspec from main", "Bash", _sh("git push"), A_A, _push_head),
    ("push origin with no refspec from main", "Bash", _sh("git push origin"), A_A, _push_head),
    ("push --all", "Bash", _sh("git push --all"), A_A, lambda w: ["--all pushes every local branch to origin"]),
    ("push --all from a feature branch", "Bash", _sh("git push --all origin"), A_B,
     lambda w: ["--all pushes every local branch to origin, production branches included (main)",
                "push to origin/main: main (%s), nothing that origin lacks" % sandbox.git(w.b, "rev-parse", "--short", "main").strip()]),
    ("push --mirror from a feature branch", "Bash", _sh("git push --mirror origin"), A_B,
     lambda w: ["--mirror pushes every local branch", "also deletes on origin"]),
    ("push --branches from a feature branch", "Bash", _sh("git push --branches origin"), A_B,
     lambda w: ["--all pushes every local branch to origin"]),
    ("push --delete origin main", "Bash", _sh("git push --delete origin main"), A_A,
     lambda w: ["delete origin/main: the branch is removed from the remote"]),
    ("push origin --delete main", "Bash", _sh("git push origin --delete main"), A_A,
     lambda w: ["delete origin/main"]),
    ("push -d origin main", "Bash", _sh("git push -d origin main"), A_A, lambda w: ["delete origin/main"]),
    ("push origin :main", "Bash", _sh("git push origin :main"), A_A, lambda w: ["delete origin/main"]),
    ("push after options and a second refspec", "Bash", _sh("git push -u --no-verify origin feature main"), A_A, _push_a),
    ("push with --repo", "Bash", _sh("git push --repo=origin main"), A_A, _push_a),
    ("push via cd into the repo", "Bash", lambda w: {"command": "cd %s && git push origin main" % w.a}, A_OUT, _push_a),
    ("push via cd, relative", "Bash", _sh("cd a && git push origin main"), A_ROOT, _push_a),
    ("push via git -C", "Bash", lambda w: {"command": "git -C %s push origin main" % w.a}, A_OUT, _push_a),
    ("push via git -C and -c", "Bash", lambda w: {"command": "git -c core.pager=cat -C %s push origin main" % w.a}, A_OUT, _push_a),
    ("push after a cd that may fail", "Bash", _sh("cd /no/such/dir; git push origin main"), A_A, _push_a),
    ("push in a subshell with a cd", "Bash", lambda w: {"command": "(cd %s && git push origin main)" % w.a}, A_OUT, _push_a),
    ("push to a directory in a variable", "Bash", lambda w: {"command": "R=%s; cd $R && git push origin main" % w.a}, A_OUT, _push_a),
    ("push to a directory nobody can read", "Bash", _sh("cd $(mktemp -d) && git push origin main"), A_OUT,
     lambda w: ["push to origin/main"]),
    ("push in bash -c", "Bash", _sh("bash -c 'git push origin main'"), A_A, _push_a),
    ("push in sh -lc", "Bash", _sh("sh -lc 'git push origin main'"), A_A, _push_a),
    ("push in bash -c after a cd", "Bash", lambda w: {"command": "cd %s && bash -c 'git push origin main'" % w.a}, A_OUT, _push_a),
    ("push in a nested bash -c", "Bash", _sh("bash -c \"sh -c 'git push origin main'\""), A_A, _push_a),
    ("push in eval", "Bash", _sh("eval git push origin main"), A_A, _push_a),
    ("push in eval, quoted", "Bash", _sh("eval 'git push origin main'"), A_A, _push_a),
    ("push behind sudo env timeout", "Bash", _sh("sudo env X=1 timeout 30 git push origin main"), A_A, _push_a),
    ("push by its path", "Bash", _sh("/usr/bin/git push origin main"), A_A, _push_a),
    ("push after a commit", "Bash", _sh("git commit -m 'x' ; git push origin main"), A_A, _push_a),
    ("push after a comment's apostrophe", "Bash", _sh("echo it's; git push origin main"), A_A, _push_a),
    ("push piped", "Bash", _sh("git push origin main 2>&1 | tail -3"), A_A, _push_a),
    ("push in a heredoc run by bash", "Bash", _sh("bash <<'EOF'\ngit push origin main\nEOF"), A_A, _push_a),
    ("push from a variable", "Bash", _sh("B=main; git push origin $B"), A_A, _push_a),
    ("push whose refspec is a substitution", "Bash", _sh("git push origin $(echo main)"), A_A, _unreadable),
    ("push whose refspec is a variable nobody set", "Bash", _sh('git push origin "$BRANCH"'), A_A, _unreadable),
    ("push whose refspec is a backtick", "Bash", _sh("git push origin `echo main`"), A_A, _unreadable),
    ("push whose refspec is a glob", "Bash", _sh("git push origin 'ma*'"), A_A, _unreadable),
    ("push whose refspec is refs/heads/*", "Bash", _sh("git push origin 'refs/heads/*:refs/heads/*'"), A_A, _unreadable),
    ("push from a worktree outside the project", "Bash", _sh("git push origin HEAD:main"), A_WT,
     lambda w: ["push to origin/main: HEAD"]),
    ("push with push.default matching", "Bash", _sh("git push"), A_D, lambda w: ["push.default is matching"]),
    ("push when git is broken, still asks", "Bash", _sh("git push origin main"), A_A,
     lambda w: ["push to origin/main: could not read what is pushed", "asking anyway"], _broken_git),
    ("push with no refspec when git is broken, still asks", "Bash", _sh("git push"), A_A,
     lambda w: ["could not read which branch a plain `git push` updates"], _broken_git),
    ("push when git hangs, asks within 8 s", "Bash", _sh("git push origin main"), A_A,
     lambda w: ["push to origin/main: could not read what is pushed", "asking anyway"], _sleepy_git, 8),
    # ---- a command of production
    ("command gh pr merge", "Bash", _sh("gh pr merge 12"), A_A, _cmd("gh pr merge")),
    ("command gh pr merge, behind env and sudo", "Bash", _sh("sudo env GH_TOKEN=x gh pr merge 12 --squash"), A_A, _cmd("gh pr merge")),
    ("command gh pr merge, by its path", "Bash", _sh("/usr/bin/gh pr merge 12"), A_A, _cmd("gh pr merge")),
    ("command gh pr merge in a nested shell", "Bash", _sh("bash -c 'gh pr merge 12'"), A_A, _cmd("gh pr merge")),
    ("command a script with bash", "Bash", _sh("bash infra/deploy.sh"), A_ROOT, _cmd("infra/deploy.sh")),
    ("command a script with sh and options", "Bash", _sh("sh infra/deploy.sh --prod"), A_ROOT, _cmd("infra/deploy.sh")),
    ("command a script as ./X", "Bash", _sh("./infra/deploy.sh"), A_ROOT, _cmd("infra/deploy.sh")),
    ("command a script by its absolute path", "Bash", lambda w: {"command": "bash %s/infra/deploy.sh" % w.root}, A_OUT,
     _cmd("infra/deploy.sh")),
    ("command a script after cd", "Bash", _sh("cd infra && bash deploy.sh"), A_ROOT, _cmd("infra/deploy.sh")),
    ("command a script sourced", "Bash", _sh("source infra/deploy.sh"), A_ROOT, _cmd("infra/deploy.sh")),
    ("command ssh to the production host", "Bash", _sh("ssh deploy@host systemctl restart app"), A_ROOT, _cmd("ssh deploy@host")),
    # C1: a .txt heredoc run in the same call must not be blanked as prose. Red before on 7b560c1:
    # "push hidden in a .txt heredoc run in the same call: wanted rc=2 'CONSENT_DECLINED:' after one adapter call, got rc=0 (adapter calls: 0)".
    ("push hidden in a .txt heredoc run in the same call", "Bash",
     _sh("cat > /tmp/p.txt <<'EOF'\ngit push origin main\nEOF\nbash /tmp/p.txt"), A_A, _push_a),
    # ---- an MCP tool that writes to production
    ("mcp execute_sql", "mcp__db-toy__execute_sql", {"sql": "DROP TABLE users;\nSELECT 1"}, A_ROOT,
     lambda w: ["tool mcp__db-toy__execute_sql, project toy", "sql: DROP TABLE users;", "sql: SELECT 1"]),
    ("mcp execute_sql from another project's directory", "mcp__db-toy__execute_sql", {"query": "delete from t"}, A_OUT,
     lambda w: ["query: delete from t"]),
    ("mcp execute_sql shows ten lines and the rest", "mcp__db-toy__execute_sql", {"sql": "\n".join("l%d" % i for i in range(12))},
     A_ROOT, lambda w: ["sql: l9", "sql: ... and 2 more lines"]),
    ("mcp without arguments", "mcp__db-toy__execute_sql", {}, A_ROOT, lambda w: ["tool mcp__db-toy__execute_sql"]),
    # ---- what does not match
    ("push to feature", "Bash", _sh("git push origin feature"), A_A, None),
    ("push --force to feature", "Bash", _sh("git push --force origin feature"), A_A, None),
    ("push main:feature", "Bash", _sh("git push origin main:feature"), A_A, None),
    ("push HEAD from a feature branch", "Bash", _sh("git push origin HEAD"), A_B, None),
    ("push with no refspec from a feature branch", "Bash", _sh("git push"), A_B, None),
    ("push --tags", "Bash", _sh("git push --tags"), A_A, None),
    ("push origin --tags", "Bash", _sh("git push origin --tags"), A_A, None),
    ("push a tag by name", "Bash", _sh("git push origin tag v1.0"), A_A, None),
    ("push a tag by refspec", "Bash", _sh("git push origin refs/tags/v1.0"), A_A, None),
    ("push --dry-run to main", "Bash", _sh("git push --dry-run origin main"), A_A, None),
    ("push -n to main", "Bash", _sh("git push -n origin main"), A_A, None),
    ("push --dry-run --all", "Bash", _sh("git push --all --dry-run"), A_A, None),
    ("pull of main", "Bash", _sh("git pull origin main"), A_A, None),
    ("log of main", "Bash", _sh("git log main"), A_A, None),
    ("echo of a push", "Bash", _sh('echo "git push origin main"'), A_A, None),
    ("commit message that mentions a push", "Bash", _sh('git commit -m "docs: git push origin main is gated now"'), A_A, None),
    ("commit message in a heredoc that mentions a push", "Bash",
     _sh("git commit -F - <<'EOF'\nsubject\n\nafter this, git push origin main\nEOF"), A_A, None),
    ("push to main in a project with no project file", "Bash", _sh("git push origin main"), A_C, None),
    ("push via cd to a repo with no project file", "Bash", lambda w: {"command": "cd %s && git push origin main" % w.c}, A_A, None),
    ("push after a cd that must succeed", "Bash", _sh("cd /no/such/dir && git push origin main"), A_A, None),
    ("a gh command that is not production", "Bash", _sh("gh pr view 12"), A_A, None),
    ("a script that is not production", "Bash", _sh("bash infra/other.sh"), A_ROOT, None),
    ("a production command in a project with no project file", "Bash", _sh("gh pr merge 12"), A_C, None),
    ("echo of a production command", "Bash", _sh("echo gh pr merge 12"), A_A, None),
    ("ssh to another host", "Bash", _sh("ssh other@host ls"), A_ROOT, None),
    ("a plain command", "Bash", _sh("ls -la"), A_A, None),
    ("mcp read-only tool", "mcp__db-toy__list_tables", {}, A_ROOT, None),
    ("mcp tool of another server", "mcp__other__execute_sql", {"sql": "x"}, A_ROOT, None),
    ("an edit tool", "Edit", {"file_path": "/tmp/x"}, A_ROOT, None),
]
CONSENT_CASES = ([("consent-config",) + c for c in CONSENT_CONFIG] + [("consent-production",) + c for c in CONSENT_PRODUCTION]
                 + [("consent-project",) + c for c in CONSENT_PROJECTS] + [("consent-mode", n) for n in CONSENT_MODE_ROWS]
                 + [("consent-stdin",) + c for c in CONSENT_STDIN] + [("consent-profile",) + c for c in CONSENT_PROFILES]
                 + [("consent-match",) + c for c in CONSENT_MATCH] + [("consent-rules",) + c for c in CONSENT_RULES_ONLY]
                 + [("consent-flow", n) for n in CONSENT_FLOW])

# GUARD_TEST_INPROC=1 loads the guard once and calls its main() in this process instead
# of starting a python per case. Only test_guard_mutants.py uses it to keep full mutant
# runs fast; the ordinary run keeps the real subprocess.
INPROC = os.environ.get("GUARD_TEST_INPROC") == "1"
_GUARD_MODULE = {}


def run_inproc(raw, env_extra=None, guard=GUARD, argv=()):
    saved_env = dict(os.environ)
    os.environ.update(PLASMA_GUARD_LOG_DIR=LOGS, CLAUDE_PROJECT_DIR=REPO)
    os.environ.update(env_extra or {})
    old_in, old_err = sys.stdin, sys.stderr
    # The guard reads stdin as bytes (`sys.stdin.buffer`, UTF-8). Red before (GUARD_TEST_INPROC=1, the mode of
    # test_consent_mutants.py, at the head of PR 364): "a call with no arguments read consent_guard.py: ... AttributeError:
    # '_io.StringIO' object has no attribute 'buffer'", so no mutant could be judged.
    sys.stdin, sys.stderr = io.TextIOWrapper(io.BytesIO((raw or "").encode("utf-8"))), io.StringIO()
    rc = 0
    try:
        # One module per file: the config cases run CFG_GUARD, whose location is the scratch
        # plasma. Loading it under GUARD's cached module would run them against the core alone.
        # The project is read when the module loads, so a case with another project loads its own copy.
        key = (guard, os.environ.get("CLAUDE_PROJECT_DIR"), os.environ.get("HOME"))
        if key not in _GUARD_MODULE:
            spec = importlib.util.spec_from_file_location("guard_under_test_%d" % len(_GUARD_MODULE), guard)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _GUARD_MODULE[key] = mod
        mod = _GUARD_MODULE[key]
        # main() sets CWD from the payload's cwd; a payload without one must not inherit
        # the previous case's directory.
        if hasattr(mod, "CWD") and hasattr(mod, "PROJECT"):
            mod.CWD[0] = mod.PROJECT
        mod.main(list(argv))
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 1
    except Exception as e:  # a crash is a failure, the same as a traceback from python
        sys.stderr.write("guard raised %r" % e)
        rc = 1
    finally:
        err = sys.stderr.getvalue()
        sys.stdin, sys.stderr = old_in, old_err
        os.environ.clear()
        os.environ.update(saved_env)
    return rc, err


def run_payload(raw, env_extra=None, guard=GUARD, argv=()):
    home = scratch_home(guard)
    if home and os.path.isdir(home):   # the scratch engine's toy home is the guard's HOME unless a case says otherwise
        env_extra = dict({"HOME": home, "USERPROFILE": home}, **(env_extra or {}))
    if INPROC:
        return run_inproc(raw, env_extra, guard, argv)
    env = dict(os.environ, PLASMA_GUARD_LOG_DIR=LOGS, CLAUDE_PROJECT_DIR=REPO)
    env.update(env_extra or {})
    # Claude Code gives the hook 10 s (the project's entry); a guard that runs out of time does
    # not block, so a slow case is a failing case, not a crash of this suite.
    try:
        r = subprocess.run([sys.executable, guard] + list(argv), input=raw, capture_output=True, text=True,
                           env=env, timeout=20)
    except subprocess.TimeoutExpired:
        return 124, "guard_tool_use: timed out after 20 s"
    return r.returncode, r.stderr


def run_tool(tool, ti, env_extra=None, guard=GUARD, argv=(), cwd=REPO):
    return run_payload(json.dumps({"tool_name": tool, "tool_input": ti, "cwd": cwd}), env_extra, guard, argv)


# ------------------------------------------------------------------ the hand-over (guard_tool_use.py --consent)
#
# guard_tool_use.py keeps the entry point and loads consent_guard.py only for `--consent`: a consent_guard.py that
# exits 9 as soon as it is read must leave an ordinary call (no arguments, `--project`) untouched and must answer
# the `--consent` call.
# Red before, against master's guard (the consent code inside guard_tool_use.py, the sibling never read):
# "--consent did not hand the call to consent_guard.py: wanted rc=9 'consent_guard.py read', got rc=2
# 'CONSENT_ERROR: /tmp/guard-test-handover-.../config/gateway.json cannot be read ([Errno 2] No such file or
# directory'"; the two rows without --consent passed there, as they must.
def delegation_row(argv):
    d = sandbox.mkdtemp("guard-test-handover-")
    guard = os.path.join(d, "hooks", "guard_tool_use.py")
    os.makedirs(os.path.join(d, "config", "guard"))
    os.makedirs(os.path.dirname(guard))
    shutil.copyfile(GUARD, guard)
    with open(os.path.join(d, "hooks", "consent_guard.py"), "w", encoding="utf-8") as fh:
        fh.write("import sys\nsys.stderr.write('consent_guard.py read\\n')\nsys.exit(9)\n")
    with open(os.path.join(d, "config", "guard", "fx.json"), "w", encoding="utf-8") as fh:
        fh.write("{}")
    rc, err = run_tool("Bash", {"command": "git status"}, None, guard, argv)
    if argv == ["--consent"]:
        if rc != 9 or "consent_guard.py read" not in err:
            return "--consent did not hand the call to consent_guard.py: wanted rc=9 'consent_guard.py read', got rc=%s %r" % (
                rc, err.strip()[:120])
    elif rc != 0 or "consent_guard.py read" in err:
        return "%s read consent_guard.py: wanted rc=0 and nothing on stderr, got rc=%s %r" % (
            " ".join(argv) or "a call with no arguments", rc, err.strip()[:120])
    return None


DELEGATION_ROWS = [["--consent"], [], ["--project", "fx"]]

# A consent_guard.py that cannot be loaded refuses the call: missing, not Python, raising as it is read, or without
# consent_main. Exit 1 does not block, so a load that crashes with a traceback would let the call through wherever the
# hook row lacks "onFailure": "block". The refusal is one CONSENT_ERROR line that names hooks/consent_guard.py as the
# fix. A SystemExit from the module (the exit-9 hand-over row above) is not caught: it passes through as it is.
# Red before, against 16b7781 (the load outside any try), each row "consent_guard.py <case>: wanted rc=2 and one
# CONSENT_ERROR line naming hooks/consent_guard.py, got rc=1 'Traceback (most recent call last): ...'" with
# FileNotFoundError, SyntaxError, RuntimeError('broken at import') and AttributeError (no attribute 'consent_main').
# The non-callable row: red before, against bd80cf7 (entry() called outside the try, nothing checks it is callable),
# "consent_guard.py with consent_main None: wanted rc=2 and one CONSENT_ERROR line naming hooks/consent_guard.py, got
# rc=1 "Traceback (most recent call last): ... TypeError: 'NoneType' object is not callable"".
LOAD_SIBLINGS = {
    "missing": None,
    "a syntax error": "def consent_main(:\n",
    "raising at import": "raise RuntimeError('broken at import')\n",
    "without consent_main": "import sys\n",
    "with consent_main None": "consent_main = None\n",
}


def load_row(name):
    d = sandbox.mkdtemp("guard-test-load-")
    guard = os.path.join(d, "hooks", "guard_tool_use.py")
    os.makedirs(os.path.dirname(guard))
    shutil.copyfile(GUARD, guard)
    if LOAD_SIBLINGS[name] is not None:
        with open(os.path.join(d, "hooks", "consent_guard.py"), "w", encoding="utf-8") as fh:
            fh.write(LOAD_SIBLINGS[name])
    rc, err = run_tool("Bash", {"command": "git status"}, None, guard, ["--consent"])
    if rc != 2 or not err.startswith("CONSENT_ERROR:") or "hooks/consent_guard.py" not in err:
        return ("consent_guard.py %s: wanted rc=2 and one CONSENT_ERROR line naming hooks/consent_guard.py, got rc=%s %r"
                % (name, rc, err.strip()[:160]))
    why = bad_message(err)
    return "consent_guard.py %s: %s" % (name, why) if why else None


def bad_message(err):
    """Every refusal is one line that says what was refused and what to do instead: an agent
    reads only that line, and a bare reason ("base64 decode") said what was refused but not
    what to do next. Red before: "refusal is not one line with an 'instead':
    'guard_tool_use: BLOCKED - base64 decode'"."""
    msg = err.strip()
    if "\n" in msg or "instead" not in msg.lower():
        return "refusal is not one line with an 'instead': %r" % msg[:120]
    return None


def check(case):
    kind = case[0]
    if kind == "delegation":
        return delegation_row(case[1])
    elif kind == "load":
        return load_row(case[1])
    elif kind == "consent-config":
        return consent_config_row(*case[1:])
    elif kind == "consent-production":
        return consent_production_row(*case[1:])
    elif kind == "consent-project":
        return consent_project_row(*case[1:])
    elif kind == "consent-mode":
        return consent_mode_row(case[1])
    elif kind == "consent-match":
        return consent_match_row(*case[1:])
    elif kind == "consent-flow":
        return consent_flow_row(case[1])
    elif kind == "consent-rules":
        return consent_rule_row(*case[1:])
    elif kind == "consent-stdin":
        return consent_stdin_row(*case[1:])
    elif kind == "consent-profile":
        return consent_profile_row(*case[1:])
    # A row of a kind nothing dispatches ran no assertion, so it is a failure, not a pass. Red before (a row
    # ("no-such-kind",) added to the cases as a control): the run printed "all pass"; after: "unknown case kind:
    # no-such-kind" and exit 1.
    return "unknown case kind: %s" % kind


def main():
    cases = [("delegation", a) for a in DELEGATION_ROWS] + [("load", n) for n in LOAD_SIBLINGS] + CONSENT_CASES
    # test_consent_mutants.py only needs to know that a weakened consent_guard.py fails at least one case,
    # so it sets GUARD_TEST_FAIL_FAST and the run stops at the first failure.
    fail_fast = os.environ.get("GUARD_TEST_FAIL_FAST") == "1"
    # In-process runs share the guard's module state, so they go one at a time.
    with ThreadPoolExecutor(max_workers=1 if INPROC else 8) as pool:
        fails = []
        for f in pool.map(check, cases):
            if f and fail_fast:
                print("FAILED (fail-fast): " + f)
                sys.stdout.flush()
                sandbox.cleanup([])  # os._exit skips atexit, and every killed mutant ends here
                os._exit(1)
            if f:
                fails.append(f)
    print("consent cases: %d hand-over, %d load, %d config, %d production, %d project, %d mode, %d stdin, %d profile, "
          "%d match, %d rules-only, %d flow"
          % (len(DELEGATION_ROWS), len(LOAD_SIBLINGS), len(CONSENT_CONFIG), len(CONSENT_PRODUCTION), len(CONSENT_PROJECTS),
             len(CONSENT_MODE_ROWS), len(CONSENT_STDIN), len(CONSENT_PROFILES), len(CONSENT_MATCH), len(CONSENT_RULES_ONLY),
             len(CONSENT_FLOW)))
    if not CONSENT_CASES or not CONSENT_MATCH or not CONSENT_FLOW:
        print("zero cases processed")
        return 1
    sandbox.cleanup(fails)
    if fails:
        print("\n%d FAILED:" % len(fails))
        for f in fails:
            print("  " + f)
        return 1
    print("all pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
