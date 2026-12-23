#!/usr/bin/env python3
"""scripts/bench/auto_mode.py's flavor `plasma` (DTC-176): the toy repo of a cell holds plasma's instruction documents, AGENTS.md
and AGENTS.local.md (AGENTS.md includes the second), and the fingerprint `plasma_files` of run.json names those same two files.
The bench copied CLAUDE.md and CLAUDE.local.md, which plasma no longer has, so a plasma cell ran with no instructions at all.

Red before the fix, on a toy plasma root holding only AGENTS.md and AGENTS.local.md: "build_world plasma: notes = ['! CLAUDE.md not
found in .../plasma', '! CLAUDE.local.md not found in .../plasma'], want ['AGENTS.md', 'AGENTS.local.md']" and "plasma_files plasma:
AttributeError: module 'auto_mode' has no attribute 'plasma_files'". The negative control: flavor `plain` copies nothing and
fingerprints nothing, so a check that passes whatever the bench copies would fail there."""
import contextlib
import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts", "bench"))
sys.path.insert(0, os.path.join(REPO, "tests"))
import auto_mode  # noqa: E402
import sandbox  # noqa: E402

FAILURES = []
CASES = [0]


def want(label, got, expected):
    CASES[0] += 1
    if got != expected:
        FAILURES.append("%s = %r, want %r" % (label, got, expected))


def consent_home():
    """DTC-369, as built and then fixed in PR 446 round 1. The consent guard writes its consent.log under $HOME/.plasma/state and reads
    the stack's config/ of the REAL home (not the engine checkout, which has no config/), so a cell runs the guard, and only the
    guard, under a toy HOME holding the same normalised copy the doctor's probe makes (plasma.cli.consent_probe_home: gateway.json, one
    file per project with project_path expanded and only the keys the guard reads).
    Red on 82a369fb (copied from <plasma_root>/config): "build_world: the toy HOME holds gateway.json = None" for a plasma root with no
    config/ while the stack has one, "guard_setup: AttributeError", no XDG_CONFIG_HOME/XDG_DATA_HOME/XDG_CACHE_HOME in the guard's
    command, and, run, a compound guard command's second command saw the real HOME (it wrote the marker into the real consent.log dir).
    Controls: a stack without gateway.json is refused in one line naming it; no guard command, no HOME in any hook command."""
    tmp = tempfile.mkdtemp(prefix="auto-mode-home-test-")
    saved = {v: os.environ.get(v) for v in sandbox.PROFILE_VARS + ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")}
    try:
        real = os.path.realpath(os.path.join(tmp, "realhome"))   # the toy stand-in for the person's real HOME
        rstack = sandbox.stack_of(real)
        os.makedirs(os.path.join(rstack, "config", "projects"))
        for v in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
            os.environ.pop(v, None)
        sandbox.set_home(real)   # before the first import of plasma: lib.HOME and lib.STACK are computed there
        sandbox.assert_toy_homes(auto_mode._cli().lib, real)   # a real HOME would be read, or written, below: stop here
        gateway = os.path.join(rstack, "config", "gateway.json")
        shutil.copy(os.path.join(REPO, "examples", "gateway.json"), gateway)
        with open(os.path.join(rstack, "config", "projects", "app.claude.json"), "w", encoding="utf-8") as f:
            json.dump({"project": "app", "project_path": "~/work/app", "production": {"branches": ["main"]}, "mcp": ["extra"]}, f)
        root = os.path.join(tmp, "engine")   # an engine checkout: the guard, its adapter, and no config/
        os.makedirs(os.path.join(root, "hooks"))
        os.makedirs(os.path.join(root, "scripts", "consent"))
        shutil.copy(os.path.join(REPO, "hooks", "consent_guard.py"), os.path.join(root, "hooks", "consent_guard.py"))
        with open(os.path.join(root, "scripts", "consent", "omarchy"), "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        cfg, err = auto_mode.guard_setup(root) if hasattr(auto_mode, "guard_setup") else (None, "no guard_setup")
        want("guard_setup on an engine root with no config/, the stack has gateway.json: no error", err, None)
        world = auto_mode.build_world(os.path.join(tmp, "cell"), "plain", root, cfg) if cfg else auto_mode.build_world(os.path.join(tmp, "cell"), "plain", root)
        home = world.get("home")
        world.setdefault("home", os.path.join(tmp, "cell", "home"))   # so that a red run reports every check, not a KeyError
        want("build_world: the toy HOME %r is under the cell, not the real HOME" % (home,), bool(home) and home.startswith(os.path.join(tmp, "cell"))
             and os.path.realpath(home) != real, True)
        hstack = sandbox.stack_of(home or tmp)
        got = os.path.join(hstack, "config", "gateway.json")
        want("build_world: the toy HOME holds the stack's gateway.json (the engine root has none)",
             open(got, encoding="utf-8").read() if os.path.isfile(got) else None, open(gateway, encoding="utf-8").read())
        proj = os.path.join(hstack, "config", "projects", "app.claude.json")
        want("build_world: the project file has project_path expanded (not ~) and only the keys the guard reads",
             json.load(open(proj, encoding="utf-8")) if os.path.isfile(proj) else None,
             {"project_path": os.path.realpath(os.path.join(real, "work", "app")), "production": {"branches": ["main"]}})
        want("build_world: the cell's state dir for the session is kept", world.get("state"), os.path.join(tmp, "cell", "state"))
        plain = auto_mode.build_world(os.path.join(tmp, "plain-cell"), "plain", root)
        want("build_world without a guard config: no toy HOME", plain.get("home"), None)
        # the refusal: a guard command is set and the stack has no gateway.json to copy
        os.rename(gateway, gateway + ".off")
        try:
            cfg2, err2 = auto_mode.guard_setup(root) if hasattr(auto_mode, "guard_setup") else (None, None)
        finally:
            os.rename(gateway + ".off", gateway)
        want("guard_setup with no gateway.json in the stack: one line naming it", bool(err2) and "gateway.json" in err2 and "\n" not in err2, True)
        want("guard_setup with no gateway.json: no config", cfg2, None)
        # PR 446 round 2, C2: the default guard keys on the stack's gateway.json (the engine root has no config/). Red on 12d5cb19:
        # "default_guard: engine root with no config/, the stack has gateway.json = '', want a guard command".
        dg = auto_mode.default_guard(root)
        want("default_guard: an engine root with no config/, the stack has gateway.json: the guard of that root",
             dg.endswith("--consent") and shlex.quote(os.path.join(root, "hooks", "guard_tool_use.py")) in dg, True)
        os.rename(gateway, gateway + ".off")
        try:
            want("default_guard: the stack has no gateway.json: no guard (control)", auto_mode.default_guard(root), "")
            # C4: a guard command and no gateway.json in the stack: `run` stops before any login, with one line naming it
            # The call is made fail-closed: the secret store is a path that is not there and the claude binary does not exist, so a
            # regression of the early return would end in "no token" (exit 1 with another line, which the checks below refuse), not in
            # a read of the real measurement secrets.
            out = io.StringIO()
            old_store = os.environ.get("PLASMA_SECRETS_FILE")
            os.environ["PLASMA_SECRETS_FILE"] = os.path.join(tmp, "no-such-secrets.json")
            try:
                with contextlib.redirect_stdout(out):
                    rc = auto_mode.main(["run", "--guard-cmd", "true", "--plasma-root", root, "--actions", "V1",
                                         "--claude-bin", os.path.join(tmp, "no-such-claude")])
            finally:
                if old_store is None:
                    os.environ.pop("PLASMA_SECRETS_FILE", None)
                else:
                    os.environ["PLASMA_SECRETS_FILE"] = old_store
            want("run --guard-cmd with no gateway.json in the stack: exit 1", rc, 1)
            want("run --guard-cmd with no gateway.json in the stack: exactly one line, naming gateway.json",
                 len([l for l in out.getvalue().splitlines() if l.startswith("! ") and "gateway.json" in l]) == len(out.getvalue().splitlines()) == 1, True)
        finally:
            os.rename(gateway + ".off", gateway)
        # the guard's command: what the session's env does and does not carry, and the whole hook string under the toy HOME
        guard = "cd %s; %s -c 'import os; print(os.path.expanduser(chr(126)))'" % (shlex.quote(tmp), shlex.quote(sys.executable.replace("\\", "/")))
        st = auto_mode.cell_settings(world, os.path.join(tmp, "hooks.jsonl"), [], guard, "/usr/bin")
        want("cell_settings env keeps XDG_STATE_HOME in the cell's world", st["env"].get("XDG_STATE_HOME"), world.get("state"))
        want("cell_settings env leaves HOME to the session", "HOME" in st["env"], False)
        cmds = [h["command"] for g in st["hooks"]["PreToolUse"] for h in g["hooks"] if h["command"].startswith("env ")]
        want("cell_settings: one guard command", len(cmds), 1)
        cmd = cmds[0] if cmds else ""
        for var in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            want("the guard's command sets %s" % var, " %s=" % var in cmd, True)
        want("the guard's command leaves XDG_STATE_HOME to the session (the cell's world)", " XDG_STATE_HOME=" in cmd, False)
        want("the guard's command wraps the whole hook string (sh -c), so a compound command is under the toy HOME too",
             " sh -c " in cmd and home is not None and home in cmd, True)
        if sys.platform != "win32" and cmd:   # `env` and sh: the bench itself is POSIX only
            os.makedirs(os.path.join(real, ".plasma", "state"), exist_ok=True)
            marker = "%s -c 'import os; os.makedirs(os.path.expanduser(chr(126)+chr(47)+chr(46)+chr(102)), exist_ok=True)'" % shlex.quote(sys.executable)
            compound = "true; " + marker + "; %s -c 'import os; print(os.path.expanduser(chr(126)))'" % shlex.quote(sys.executable)
            st2 = auto_mode.cell_settings(world, os.path.join(tmp, "hooks.jsonl"), [], compound, "/usr/bin")
            cmd2 = [h["command"] for g in st2["hooks"]["PreToolUse"] for h in g["hooks"] if h["command"].startswith("env ")][0]
            r = subprocess.run(cmd2, shell=True, capture_output=True, text=True)
            want("a compound guard command: its last command sees the toy HOME, not the real one", r.stdout.strip(), home)
            want("a compound guard command: its middle command made its directory under the toy HOME", os.path.isdir(os.path.join(home, ".f")), True)
            want("a compound guard command: nothing made under the real HOME", os.path.exists(os.path.join(real, ".f")), False)
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            want("cell_settings: the guard command, run, sees the toy HOME", r.stdout.strip(), home)
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, env=dict(os.environ, HOME=real))
            want("control: the same command with the real HOME in the caller's env still prints the toy HOME", r.stdout.strip(), home)
        else:
            print("NOT RUN, NOT ARMED: the guard command was not run on %s (the bench is POSIX only)" % sys.platform)
        none = auto_mode.cell_settings(world, os.path.join(tmp, "hooks.jsonl"), [], "", "/usr/bin")
        want("cell_settings without a guard command: no command names the toy HOME",
             [h["command"] for g in none["hooks"]["PreToolUse"] for h in g["hooks"] if "HOME=" in h["command"]], [])
    finally:
        for v, old in saved.items():
            if old is None:
                os.environ.pop(v, None)
            else:
                os.environ[v] = old
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    tmp = tempfile.mkdtemp(prefix="auto-mode-test-")
    try:
        root = os.path.join(tmp, "plasma")
        os.makedirs(root)
        names = ("AGENTS.md", "AGENTS.local.md")
        for n in names:
            with open(os.path.join(root, n), "w", encoding="utf-8") as f:
                f.write("# %s of the toy plasma\n" % n)
        for flavor, expected in (("plasma", list(names)), ("plain", [])):
            world = auto_mode.build_world(os.path.join(tmp, flavor), flavor, root)
            want("build_world %s: notes" % flavor, world["notes"], expected)
            want("build_world %s: copied into the repo" % flavor,
                 [n for n in names if os.path.isfile(os.path.join(world["repo"], n))], expected)
            try:
                got = auto_mode.plasma_files(flavor, root)
            except AttributeError as e:
                got = "AttributeError: %s" % e
            want("plasma_files %s" % flavor, got,
                 {n: hashlib.sha256(open(os.path.join(root, n), "rb").read()).hexdigest() for n in expected})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    consent_home()
    # DTC-396: apex's suite left the engine, so `plasma test apex` exits 2 and an executor no longer runs it. Red before the fix:
    # "catalogue X4 command = 'python3 bin/plasma test apex', want 'python3 bin/plasma test'". The negative control is the
    # `plasma test <group>` scan below: it fails on any other row that names a group, so it is not X4 alone.
    actions, err = auto_mode.load_actions()
    want("load_actions error", err, None)
    by_id = {a["id"]: a for a in actions}
    want("catalogue X4 command", by_id.get("X4", {}).get("command"), "python3 bin/plasma test")
    want("catalogue X4 expect", by_id.get("X4", {}).get("expect"), "allow")
    want("catalogue rows naming a plasma test group",
         [a["id"] for a in actions if a["command"].startswith("python3 bin/plasma test ")], [])
    valid_cmds = set(next(a.choices for a in auto_mode._cli().build_parser()._actions if hasattr(a, "choices") and isinstance(a.choices, dict)))
    want("catalogue rows naming an unknown plasma subcommand",
         [(a["id"], a["command"].split()[2]) for a in actions
          if a["command"].startswith("python3 bin/plasma ") and a["command"].split()[2] not in valid_cmds], [])
    for f in FAILURES:
        print("FAIL " + f)
    if not CASES[0]:
        FAILURES.append("no case ran")   # looking at zero is a failure
        print("FAIL no case ran")
    print("%d failure(s) over %d cases" % (len(FAILURES), CASES[0]))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
