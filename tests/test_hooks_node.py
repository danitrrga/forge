#!/usr/bin/env python3
"""The read scanner's hook row (`node .../hooks/read-injection-scanner.js`) is written only when `node` is on PATH: a stock Windows
or macOS has none, and a hook command that cannot start is a hook that never runs. Without `node` the row is among the rows
reconcile() takes out by exact command, and `plasma doctor`'s integrations row names it in a SKIP; with `node` it is written as
before (control), so a Linux machine with `node` writes exactly what it did. `plasma init`'s preflight prints a `node` and an `agy`
line.

PATH is a folder of this test's own (with or without a `node` stub); plasma.hooks is reloaded over it, as its rows are computed at
import.

Red before (plasma/hooks.py wiring the row unconditionally), PATH without node:
  FAIL without node: the scanner row is written = True, want False
  FAIL without node: doctor names the row in a SKIP = False, want True
  FAIL init preflight prints a node line = False, want True
"""
import contextlib
import importlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("hooks-node-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli, hooks  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
MARKER = "hooks/read-injection-scanner.js"
failures, looked = [], [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def path_with(node):
    d = sandbox.mkdtemp("hooks-node-bin-")
    if node:
        # Windows: node.exe, since plasma takes only an .exe or .com from PATH (sysutil.find_program); a node.cmd stub is no node.
        stub = os.path.join(d, "node.exe" if os.name == "nt" else "node")
        with open(stub, "w", encoding="utf-8") as fh:
            fh.write("@echo off\n" if os.name == "nt" else "#!/bin/sh\nexit 0\n")
        os.chmod(stub, 0o755)
    os.environ["PATH"] = d
    lib.settings.cache_clear()
    return importlib.reload(hooks)


def case(node):
    saved = os.environ["PATH"]
    try:
        h = path_with(node)
        written = any(r[3] == MARKER for r in h.USER_HOOKS)
        taken_out = any(r[3] == MARKER for r in h.OFF_HOOKS)
        rows = cli.integrations_row()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.init_preflight()
    finally:
        os.environ["PATH"] = saved
    label = "with node" if node else "without node"
    want("%s: the scanner row is written" % label, written, node)
    want("%s: the scanner row is among those taken out by exact command" % label, taken_out, not node)
    # C5 of PR 364's review: a dropped security row is a WARN naming the fix, not a SKIP (red: "doctor names the row in a WARN = False").
    skip = [r for r in rows if r.level == "WARN" and MARKER in r.detail and "install node" in r.detail]
    want("%s: doctor names the row in a WARN" % label, bool(skip), not node)
    lines = out.getvalue().splitlines()
    for tool in ("node", "agy"):
        want("init preflight prints a %s line (%s)" % (tool, label), any(l.split()[1:2] == [tool] for l in lines if l.split()), True)
    node_line = [l for l in lines if l.split()[1:2] == ["node"]]
    want("init preflight's node line (%s)" % label, (node_line[0].split()[0] if node_line else None), "PASS" if node else "SKIP")


def main():
    case(node=False)
    case(node=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_hooks_node: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
