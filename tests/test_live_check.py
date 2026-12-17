#!/usr/bin/env python3
"""scripts/dev/live_check.py decides two things without a live run: whether the failing-check control counts as
failed (`failed`, or `needs-owner` the gate refusing, with a result line) and how a dead pre-existing process is named.

Seen failing first:
  - control_failure(1, "needs-owner", ...): AttributeError: module 'live_check' has no attribute 'control_failure'
    (today the control only accepts `failed`, so the gate's `needs-owner` printed "expected status 'failed'").

Teardown (16.2 T4): the throwaway repo's Orca row is deleted, not hidden, so a live run leaves no `hiddenAt` row behind.
Seen failing first (the teardown was inline in run_fwx's `finally`, calling only `repo hide`, so there was nothing to call):
  - forget_toy: AttributeError: module 'live_check' has no attribute 'forget_toy'
    (the stand-in for the old `finally`: orca calls [['repo', 'hide', '--repo', 'id:s1']], want [['project', 'setup-delete', '--setup', 's1', '--force', '--json']])
  - _orca doubling --json and children_of are new with it
  - children_of: AttributeError: module 'live_check' has no attribute 'children_of'
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts", "dev"))
import live_check  # noqa: E402

failures = []


def check(name, got, want):
    if got != want:
        failures.append("%s: got %r, want %r" % (name, got, want))


check("failed ends the control well", live_check.control_failure(1, "failed", "x"), None)
check("needs-owner ends the control well", live_check.control_failure(1, "needs-owner", "x"), None)
# a wave that crashes at launch (exit 127, a traceback) prints no result line: that is no proof the check gating is armed
# Seen failing first: no result line, exit 1: got None, want True (the control passed)
check("no result line is void", bool(live_check.control_failure(1, None, "x")), True)
check("any other status is void", bool(live_check.control_failure(1, "blocked", "x")), True)
# negative controls: the check can fail
check("done is void", bool(live_check.control_failure(0, "done", "x")), True)
check("done with a non-zero exit is void", bool(live_check.control_failure(1, "done", "x")), True)
check("exit 0 is void", bool(live_check.control_failure(0, "failed", "x")), True)

dead = live_check.describe_dead([11, 12], {11: "claude --resume a", 12: None})
check("dead pid carries its command line", dead, ["11: claude --resume a", "12: (command line unknown)"])



def stub_orca(calls, answers, seen_folder=None):
    """A stand-in for live_check._orca: records each call, answers by its first two words (rc, body, stdout, stderr)."""
    def fake(*args, timeout=120):
        calls.append(list(args))
        if seen_folder is not None:
            calls_dir_present.append(os.path.exists(seen_folder))
        rc, ok = answers.get(tuple(args[:2]), (0, True))
        return rc, {"ok": ok, "result": {}}, "", "" if ok else "refused"
    return fake


calls_dir_present = []
real_orca = live_check._orca


def forget(answers, project_id="repo:s1", keep=False):
    top = tempfile.mkdtemp(prefix="lc-test-")
    calls_dir_present.clear()
    calls = []
    live_check._orca = stub_orca(calls, answers, top)
    try:
        bad = live_check.forget_toy(top, "s1", project_id, keep=keep)
    finally:
        live_check._orca = real_orca
    gone = not os.path.exists(top)
    if not gone:
        live_check._rmtree(top)
    return calls, bad, gone


DELETE = ["project", "setup-delete", "--setup", "s1", "--force", "--json"]
HIDE = ["repo", "hide", "--repo", "id:s1"]

calls, bad, gone = forget({})
check("teardown deletes the setup, no hide", calls, [DELETE])
check("teardown is clean", bad, [])
check("the folder is gone", gone, True)
check("the folder was gone before the delete asked", calls_dir_present, [False])

calls, bad, gone = forget({("project", "setup-delete"): (1, False)})
check("a refused delete falls back to hide", calls, [DELETE, HIDE])
check("a refused delete is reported", len(bad), 1)

# negative control: a setup whose project is shared with a real repo is never force-deleted, only hidden
calls, bad, gone = forget({}, project_id="github:owner/repo")
check("a shared project is not deleted", calls, [HIDE])
check("a shared project is reported", len(bad), 1)

calls, bad, gone = forget({}, keep=True)
check("--keep keeps the folder", gone, False)
check("--keep still deletes the setup", calls, [DELETE])

# `_orca` adds --json once: a caller that passes it (the delete does) must not double it
seen = []
real_run = live_check.subprocess.run
class R:
    returncode = 0
    stdout = "{}"
    stderr = ""
live_check.subprocess.run = lambda cmd, **kw: seen.append(cmd) or R()
# CI has no `orca` on PATH, so the resolver is stubbed: the test counts the argv, it never runs Orca
# Seen failing first (a PATH without orca): FileNotFoundError: [Errno 2] program not found on PATH: 'orca'
real_program = live_check.sysutil.program
live_check.sysutil.program = lambda name: name
try:
    live_check._orca("repo", "list")
    live_check._orca("project", "setup-delete", "--json")
finally:
    live_check.subprocess.run = real_run
    live_check.sysutil.program = real_program
check("_orca adds --json", [c[-2:] for c in seen][0], ["list", "--json"])
check("_orca does not double --json", [c.count("--json") for c in seen], [1, 1])

rows = [
    {"id": "p", "parentWorktreeId": None},
    {"id": "w1", "parentWorktreeId": "p"},
    {"id": "w2", "parentWorktreeId": "p"},
    {"id": "x", "parentWorktreeId": "other"},
    "junk",
]
check("children of the phase worktree", live_check.children_of(rows, "p"), ["w1", "w2"])
check("no children", live_check.children_of(rows, "w1"), [])

# Teardown must see a worker that real Orca still reports live: `worker-show --json` answers state "ready", liveness "live" for an
# active worker (never "running"/"alive"). Seen failing first (the check looked for state "running" or liveness "alive"):
#   FAIL: a live worker in state ready is reported still active after teardown: got [], want one failure
import json
import subprocess


def teardown_failures(result, rc=0, keyword="still active", dispatches=("ctx_1",)):
    top = tempfile.mkdtemp(prefix="lc-td-")
    try:
        subprocess.run(["git", "init", "-q", top], check=True)
        run_dir = os.path.join(top, ".git", "fwx", "runs", "r1")
        os.makedirs(run_dir)
        with open(os.path.join(run_dir, "state.json"), "w", encoding="utf-8") as f:
            json.dump({"workers": {"w%d" % i: {"dispatch": d, "released": True} for i, d in enumerate(dispatches)}, "worktrees": []}, f)
        real = live_check._orca
        live_check._orca = lambda *a, timeout=120: (rc, {"ok": True, "result": result} if rc == 0 else None, "", "")
        out = []
        try:
            live_check._check_teardown(top, os.path.join(top, "wt"), "b", "r1", "t", out)
        finally:
            live_check._orca = real
        return [m for m in out if keyword in m]
    finally:
        live_check._rmtree(top)


check("a live worker in state ready is reported still active after teardown",
      len(teardown_failures({"state": "ready", "liveness": "live", "activity": "working"})), 1)
check("an exited worker is not reported after teardown",
      teardown_failures({"state": "succeeded", "liveness": "exited"}), [])

# A teardown that could read no worker proved nothing (AGENTS.md rule 4). Seen failing first (a worker whose `worker-show` failed was skipped
# in silence, so the check passed having looked at nothing):
#   FAIL: every worker-show fails: the teardown fails naming the unreadable workers: got [], want one failure
check("every worker-show fails: the teardown fails naming the unreadable workers",
      len(teardown_failures({}, rc=1, keyword="unreadable")), 1)
check("no worker to read at all: nothing is unreadable", teardown_failures({}, rc=1, keyword="unreadable", dispatches=()), [])
check("a readable worker: no unreadable report", teardown_failures({"state": "succeeded", "liveness": "exited"}, keyword="unreadable"), [])

# The agy harness points forge.lib at its toy world; the stack and the machine folder are two homes of their own (14.2), so a toy that
# leaves lib.STACK or lib.MACHINE alone reads the real ~/forge and ~/.forge. Seen failing first:
#   AttributeError: module 'live_check' has no attribute 'point_lib_at_toy'
# (run_harness_agy set HOME, ROOT, STATE, LOCK, PROJECTS and SETTINGS inline and never STACK or MACHINE).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from forge import lib  # noqa: E402

toy = os.path.realpath(tempfile.mkdtemp(prefix="lc-lib-"))
names = ("HOME", "ROOT", "STACK", "MACHINE", "STATE", "LOCK", "PROJECTS", "SETTINGS", "may_write")
before = {n: getattr(lib, n) for n in names}
try:
    restore = live_check.point_lib_at_toy(os.path.join(toy, "home"), os.path.join(toy, "forge"), os.path.join(toy, "machine"))
    inside = {n: os.path.realpath(getattr(lib, n)).startswith(toy + os.sep) for n in names if n != "may_write"}
    check("every path of forge.lib lies in the toy world while it is pointed there", inside, {n: True for n in inside})
    check("the machine folder is not the toy home itself (a folder of its own)", lib.MACHINE != lib.HOME, True)
    check("lib.may_write allows the toy checkout", lib.may_write(), (True, ""))
    restore()
    check("restore puts every value back", {n: getattr(lib, n) for n in names}, before)
finally:
    for n, v in before.items():
        setattr(lib, n, v)
    live_check._rmtree(toy)

for f in failures:
    print("FAIL:", f)
sys.exit(1 if failures else 0)
