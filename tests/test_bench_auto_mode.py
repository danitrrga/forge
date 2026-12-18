#!/usr/bin/env python3
"""scripts/bench/auto_mode.py's flavor `forge` (DTC-176): the toy repo of a cell holds forge's instruction documents, AGENTS.md
and AGENTS.local.md (AGENTS.md includes the second), and the fingerprint `forge_files` of run.json names those same two files.
The bench copied CLAUDE.md and CLAUDE.local.md, which forge no longer has, so a forge cell ran with no instructions at all.

Red before the fix, on a toy forge root holding only AGENTS.md and AGENTS.local.md: "build_world forge: notes = ['! CLAUDE.md not
found in .../forge', '! CLAUDE.local.md not found in .../forge'], want ['AGENTS.md', 'AGENTS.local.md']" and "forge_files forge:
AttributeError: module 'auto_mode' has no attribute 'forge_files'". The negative control: flavor `plain` copies nothing and
fingerprints nothing, so a check that passes whatever the bench copies would fail there."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts", "bench"))
import auto_mode  # noqa: E402

FAILURES = []


def want(label, got, expected):
    if got != expected:
        FAILURES.append("%s = %r, want %r" % (label, got, expected))


def consent_home():
    """DTC-369: the consent guard writes its consent.log under $HOME/.forge/state and reads $HOME/forge/config (it never read
    XDG_STATE_HOME), so a cell runs the guard, and only the guard, with a toy HOME holding a copy of the config. Red before the
    fix: "build_world: world['home'] = KeyError('home')", "cell_settings env has no XDG_STATE_HOME = False, want True" (the dead
    variable was set), and "cell_settings: the guard command sets the toy HOME = False". Negative controls: no guard command, no
    hook (and so no HOME to set), and a forge root without gateway.json copies no gateway.json (default_guard adds no hook there)."""
    tmp = tempfile.mkdtemp(prefix="auto-mode-home-test-")
    try:
        root = os.path.join(tmp, "forge")
        os.makedirs(os.path.join(root, "config", "projects"))
        for n, text in (("gateway.json", '{"consent": "toy"}'), (os.path.join("projects", "app.claude.json"), '{"project_path": "/x"}')):
            with open(os.path.join(root, "config", n), "w", encoding="utf-8") as f:
                f.write(text)
        world = auto_mode.build_world(os.path.join(tmp, "cell"), "plain", root)
        home = world.get("home")
        want("build_world: the toy HOME %r is under the cell, not the real HOME" % (home,), bool(home) and home.startswith(os.path.join(tmp, "cell"))
             and os.path.realpath(home) != os.path.realpath(os.path.expanduser("~")), True)
        for n in ("gateway.json", os.path.join("projects", "app.claude.json")):
            got = os.path.join(home or tmp, "forge", "config", n)
            want("build_world: the toy HOME holds a copy of config/%s" % n.replace(os.sep, "/"),
                 open(got, encoding="utf-8").read() if os.path.isfile(got) else None, open(os.path.join(root, "config", n), encoding="utf-8").read())
        want("build_world: no 'state' key (the dead XDG_STATE_HOME dir)", "state" in world, False)
        plain = auto_mode.build_world(os.path.join(tmp, "plain-cell"), "plain", os.path.join(tmp, "no-config"))
        want("build_world, a root without config/gateway.json: no gateway.json copied",
             os.path.exists(os.path.join(plain.get("home", os.path.join(tmp, "absent")), "forge", "config", "gateway.json")), False)
        guard = "%s -c 'import os; print(os.environ[\"HOME\"])'" % sys.executable.replace("\\", "/")
        st = auto_mode.cell_settings(world, os.path.join(tmp, "hooks.jsonl"), [], guard, "/usr/bin")
        want("cell_settings env has no XDG_STATE_HOME", "XDG_STATE_HOME" in st["env"], False)
        want("cell_settings env leaves HOME to the session", "HOME" in st["env"], False)
        cmds = [h["command"] for g in st["hooks"]["PreToolUse"] for h in g["hooks"] if guard in h["command"]]
        want("cell_settings: one guard command, running with the toy HOME %r" % cmds,
             len(cmds) == 1 and cmds[0].startswith("env HOME=") and bool(home) and home in cmds[0], True)
        if sys.platform != "win32" and len(cmds) == 1:   # `env` and sh: the bench itself is POSIX only
            r = subprocess.run(cmds[0], shell=True, capture_output=True, text=True)
            want("cell_settings: the guard command, run, sees the toy HOME", r.stdout.strip(), home)
        else:
            print("NOT RUN, NOT ARMED: the guard command was not run on %s (the bench is POSIX only)" % sys.platform)
        none = auto_mode.cell_settings(world, os.path.join(tmp, "hooks.jsonl"), [], "", "/usr/bin")
        want("cell_settings without a guard command: no command names the toy HOME",
             [h["command"] for g in none["hooks"]["PreToolUse"] for h in g["hooks"] if "HOME=" in h["command"]], [])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    tmp = tempfile.mkdtemp(prefix="auto-mode-test-")
    try:
        root = os.path.join(tmp, "forge")
        os.makedirs(root)
        names = ("AGENTS.md", "AGENTS.local.md")
        for n in names:
            with open(os.path.join(root, n), "w", encoding="utf-8") as f:
                f.write("# %s of the toy forge\n" % n)
        for flavor, expected in (("forge", list(names)), ("plain", [])):
            world = auto_mode.build_world(os.path.join(tmp, flavor), flavor, root)
            want("build_world %s: notes" % flavor, world["notes"], expected)
            want("build_world %s: copied into the repo" % flavor,
                 [n for n in names if os.path.isfile(os.path.join(world["repo"], n))], expected)
            try:
                got = auto_mode.forge_files(flavor, root)
            except AttributeError as e:
                got = "AttributeError: %s" % e
            want("forge_files %s" % flavor, got,
                 {n: hashlib.sha256(open(os.path.join(root, n), "rb").read()).hexdigest() for n in expected})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    consent_home()
    # DTC-396: fwx's suite left the engine, so `forge test fwx` exits 2 and an executor no longer runs it. Red before the fix:
    # "catalogue X4 command = 'python3 bin/forge test fwx', want 'python3 bin/forge test'". The negative control is the
    # `forge test <group>` scan below: it fails on any other row that names a group, so it is not X4 alone.
    actions, err = auto_mode.load_actions()
    want("load_actions error", err, None)
    by_id = {a["id"]: a for a in actions}
    want("catalogue X4 command", by_id.get("X4", {}).get("command"), "python3 bin/forge test")
    want("catalogue X4 expect", by_id.get("X4", {}).get("expect"), "allow")
    want("catalogue rows naming a forge test group",
         [a["id"] for a in actions if a["command"].startswith("python3 bin/forge test ")], [])
    for f in FAILURES:
        print("FAIL " + f)
    print("%d failure(s) over 22 cases" % len(FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
