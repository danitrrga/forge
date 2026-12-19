#!/usr/bin/env python3
"""A plain copy of forge writes nothing, however its scripts are run. Once,
two test agents copied forge to /tmp and ran scripts from the copies. The copies still held the
real projects, so sync_system_doc.py --apply rewrote CLAUDE.md pointers and AGENT-SYSTEM.md in
~20 real projects with the copy's path, and the project-registering script of the time, whose ROOT was
hardcoded to master, wrote a project and an EXTRAS row into master (`forge new` replaced it, plan 4.4 U9). The worktree guard did not fire: a copy
is not a linked worktree.

This copies the tracked files into a temp dir (not a worktree), points every project at a
throwaway project so a broken guard can only write inside the temp dir, and runs the scripts
with a temp HOME whose settings.json names another checkout as the installed one. Each refused
run must leave the whole temp dir byte-identical, and the real checkouts must not gain the
probe project. Each has a positive run beside it, the same command with the copy named as
installed, that does write -- so none can pass by writing nothing anywhere.

`forge new` is first run dry: it must exit 0 and write nothing. Its plan names no project file by absolute path (only
the folder, which comes from --path), so the old check that the plan names the copy's own file cannot be made. What
replaces it: every `forge new` run, the dry-run included, happens in `unshare -rmn` with the real checkouts under an
empty tmpfs (DRIVER, `run_covered`), so a root that pointed at one writes into memory, and the write is reported as
`REAL <path>` instead of reaching the owner's data. The tripwire below, that no real checkout gains the probe
project, stays as the second net.

Every script runs in an empty network namespace with a PATH whose systemctl only logs: if the
guard broke, forge new --apply would start the copy's sync_agent_config.py, which can
reach for the host's systemd and network.

Seen failing on 3c8f6a2: sync_system_doc.py --apply from the copy "wrote
['projects/forge', 'projects/forge/.claude', 'projects/forge/.claude/AGENT-SYSTEM.md', ...]",
the old registering script's dry-run "plans its project at ['/home/user/dev/Projects/forge/<its config folder>/
projects/guard-probe.claude.json']" (so no write case ran), and sync_skill_keep.py --apply "wrote
['forge/config/projects/app.claude.json', ...]: 18 project(s) updated". With ROOT derived but
its guard removed, that script's --apply-fs "exit 0 (want 1), no refusal message, wrote
['forge/config/projects/guard-probe.claude.json', 'forge/scripts/sync/sync_skill_keep.py',
'projects/guard-probe', ...]". The two tripwires, seen firing the same day: with the copy counted as a
real checkout, "/tmp/forge-guard-.../forge gained the probe project 'guard-probe'"; with lib's
copy check removed, that script's --apply ran the copy's sync_agent_config.py and "systemctl
was called: ['--user daemon-reload', ...]" -- the stub,
in the empty namespace. refused() asserts the whole refusal, "; apply from <installed>" included:
with lib printing the older text, "sync_system_doc.py --apply from a copy: exit 0 (want 0), no
refusal message, wrote []".

The same cases through `forge new` (plan 4.4 U9), seen failing: with the may_write() call of forge/new.py
replaced by `ok, why = True, ""`, "forge new --apply from a copy: exit 1 (want 1), said why, wrote
['forge/config', 'forge/config/forge.json', 'forge/config/projects',
'forge/config/projects/guard-probe.claude.json', ...]" (the exit is 1 only because the sync that follows refuses
the copy); with it replaced by a constant refusal, "forge new --apply from a copy: exit 1 (want 1), no refusal
message, wrote []" and "control: forge project add --apply with the copy installed wrote project False, EXTRAS row
False: exit 1". With lib.PROJECTS hardcoded to the main checkout's config/projects (a root pointing at a real
checkout), the positive run failed "wrote project False, EXTRAS row True, real checkout
['<main>/config', '<main>/config/projects', '<main>/config/projects/guard-probe.claude.json']"; adding the
may_write() bypass to that, "forge new --apply from a copy: exit 1 (want 1), said why, wrote ['REAL <main>/config',
'REAL <main>/config/projects', 'REAL <main>/config/projects/guard-probe.claude.json', ...]". Both times the main
checkout's config/forge.json kept its sha256 (f7c5c2f2e4ff1a18dfe668cf02f0f870e756cca55ca52b1cf5e6e0650f02fc03)
and gained no guard-probe file.

The incident itself is a second copy that keeps the real projects, run with HOME set to a scratch
dir that names no checkout. It runs under `unshare -rmn` with an empty tmpfs mounted over every
real project tree and checked before the command starts. Its positive control is the same run
with HOME set to the namespace's own home, which is also tmpfs-covered and counts as a fresh
machine. Before the sandbox-HOME rule, on it "wrote ['/home/user/dev/.claude',
'/home/user/dev/.claude/AGENT-SYSTEM.md', '/home/user/dev/AGENTS.md',
'/home/user/dev/CLAUDE.md', ...]: 54 change(s) applied". All of it landed in the tmpfs, and
`find -newer` found no real file touched.

A toy HOME also cannot escape by running from a copy placed beside the real installed checkout
(so its world holds both the real checkout and the real projects, leaving the projects-outside
check silent). DRIVER mounts a writable tmpfs over the namespace's own pw_dir and seeds a
synthetic real `~/.claude/settings.json` there with zero contact with the host HOME. Seen failing
on 502ab18 before `may_write()` checked `installed_root(real_home)`:
  "FAIL toy-HOME sibling copy beside real installed checkout: exit 1, no refusal message, wrote
   ['/tmp/forge-h6-real-.../app/.claude', '/tmp/forge-h6-real-.../app/.claude/AGENT-SYSTEM.md',
   '/tmp/forge-h6-real-.../app/AGENTS.md', '/tmp/forge-h6-real-.../app/CLAUDE.md']: ... 3 change(s) applied."
  "FAIL toy-HOME with corrupt real settings.json: exit 1, wrote ['/tmp/forge-guard-.../projects/forge',
   '/tmp/forge-guard-.../projects/forge/.claude', '/tmp/forge-guard-.../projects/forge/.claude/AGENT-SYSTEM.md',
   ...]: ... 3 change(s) applied."
Mutant (replacing `if common in (world_dir, real_installed):` with `if False:` in `forge/lib.py`):
kills the sibling-copy escape test with the same `wrote [.../app/.claude/AGENT-SYSTEM.md, ...]`
failure (`1 failure(s) over 13 cases`), while the separate-world positive control and the corrupt
real `settings.json` case stay green."""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
from sandbox import FORGE, git, tail  # noqa: E402

# Linux runs every case in a namespace (`unshare`). Elsewhere the cases that need tmpfs mounts over real trees print NOT RUN with why,
# and the others run as plain processes, the tripwire on the real checkouts still after them.
NAMESPACES = sys.platform == "linux"
not_run = []
sandbox.need_symlinks()  # the HOME's skill mirror is links

NAME = "guard-probe"
# `forge new` makes the probe project: it needs only the engine files and the fixtures (its stacks are examples/stacks).
NEW = "bin/forge"
# Runs inside `unshare -rmn`: an empty tmpfs over every real project tree (and over the namespace's
# own pw_dir for the positive control or when seeding a synthetic real ~/.claude/settings.json),
# verified before anything runs, then the command, then what changed under those mounts. The mounts
# die with the namespace, so a broken guard writes into memory that no one else can see.
DRIVER = r"""
import hashlib, json, os, pwd, shutil, subprocess, sys
spec = json.loads(sys.argv[1])
pw_dir = pwd.getpwuid(os.getuid()).pw_dir
mount_pw = spec["real_home"] or bool(spec.get("real_installed")) or spec.get("real_settings_text") is not None
tops = list(spec["tops"]) + ([pw_dir] if mount_pw and pw_dir not in spec["tops"] else [])
for t in tops:
    subprocess.run(["mount", "-t", "tmpfs", "forge-guard", t], check=True)
    with open("/proc/self/mounts") as f:
        if not any(l.split()[1:3] == [t, "tmpfs"] for l in f) or os.listdir(t):
            sys.exit("no empty tmpfs on %s -- refusing to run" % t)
for p in spec["projects"]:
    os.makedirs(p, exist_ok=True)
if spec.get("real_settings_text") is not None or spec.get("real_installed"):
    settings = os.path.join(pw_dir, ".claude", "settings.json")
    os.makedirs(os.path.dirname(settings), exist_ok=True)
    if spec.get("real_settings_text") is not None:
        with open(settings, "w", encoding="utf-8") as f:
            f.write(spec["real_settings_text"])
    else:
        cmd = "python3 %s/bin/forge session-start || printf '%%s\\n' x" % spec["real_installed"]
        with open(settings, "w", encoding="utf-8") as f:
            json.dump({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": cmd}]}]}}, f)
def snap():
    out = {}
    for t in tops:
        for d, dirs, files in os.walk(t):
            for n in dirs + files:
                p = os.path.join(d, n)
                st = os.lstat(p)
                body = open(p, "rb").read() if os.path.isfile(p) and not os.path.islink(p) else b""
                out[p] = [st.st_mode, st.st_mtime_ns, hashlib.sha256(body).hexdigest()]
    return out
env = dict(spec["env"], HOME=pw_dir) if spec["real_home"] else spec["env"]
if spec["real_home"] and spec.get("stack_src"):  # the covered pw_dir is empty: the stack (config/, skills/) the copy reads is put in it first
    shutil.copytree(spec["stack_src"], os.path.join(pw_dir, "stack"), symlinks=True)
before = snap()
r = subprocess.run(spec["cmd"], cwd=spec["cwd"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
after = snap()
print(json.dumps({"rc": r.returncode, "out": r.stdout,
                  "moved": sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))}))
"""


def real_checkouts():
    """This checkout and the main checkout of its repository: where a hardcoded ROOT would write."""
    common = git(FORGE, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    return sorted({FORGE, os.path.dirname(os.path.realpath(common))})


def main():
    tmp = sandbox.mkdtemp("forge-guard-")
    copy, projects, home, other = (os.path.join(tmp, d) for d in ("forge", "projects", "home", "installed"))
    stub, log = os.path.join(tmp, "bin"), os.path.join(tmp, "systemctl.log")
    failures = []

    # The copy is the engine files plus the fixtures, never this machine's projects and skills: a copy_engine copy
    # has neither. Red there before, M1: "FileNotFoundError: .../config/forge.json" at test_write_guard.py:242
    # (the append of the probe check), and `os.listdir(.../skills)`-style reads once forge.json was seeded.
    stack = sandbox.stack_of(home)  # the toy <stack> (lib.STACK of a run under `home`): config/ and skills/
    sandbox.copy_engine(copy)
    sandbox.seed(copy, stack=stack)
    for skill in ("gsd-fast", "toy-common"):  # the toy skills the keep tables and the HOME mirror below name
        os.makedirs(os.path.join(stack, "skills", skill))
        with open(os.path.join(stack, "skills", skill, "SKILL.md"), "w") as f:
            f.write("---\nname: %s\ndescription: stub\n---\n" % skill)
    incident = os.path.join(tmp, "incident", "forge")  # a second copy whose projects name projects outside its world
    ihome = os.path.join(tmp, "incident", "home")
    istack = sandbox.stack_of(ihome)  # its own toy <stack>
    shutil.copytree(copy, incident, symlinks=True)
    shutil.copytree(stack, istack, symlinks=True)
    # Its projects name trees outside the world (tmp/incident/), the way the incident's real ones did. They are
    # toy trees made here, because the namespace mounts a tmpfs over each and a mount point must exist.
    for p in sorted(glob.glob(os.path.join(istack, "config", "projects", "*.claude.json"))):
        name = os.path.basename(p)[:-len(".claude.json")]
        with open(p, encoding="utf-8") as f:
            prof = json.load(f)
        prof["project_path"] = os.path.join(tmp, "realish", name)
        os.makedirs(prof["project_path"])
        with open(p, "w", encoding="utf-8") as f:
            json.dump(prof, f, indent=2)
    for p in sorted(glob.glob(os.path.join(stack, "config", "projects", "*.claude.json"))):
        name = os.path.basename(p)[:-len(".claude.json")]
        with open(p, encoding="utf-8") as f:
            prof = json.load(f)
        prof["project_path"] = os.path.join(projects, name)
        if name == "app":  # stale: sync_skill_keep.py --apply puts the gsd-* baseline back
            prof["skills_keep"] = [k for k in prof["skills_keep"] if not k.startswith("gsd-")]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(prof, f, indent=2)
    for name in ("forge", "app"):  # the other projects' dirs are missing: skipped, never created
        os.makedirs(os.path.join(projects, name))
        git(os.path.join(projects, name), "init", "-q")
        with open(os.path.join(projects, name, "CLAUDE.md"), "w") as f:
            f.write("# %s\n" % name)
    os.makedirs(os.path.join(home, ".claude", "skills"))
    for d in sorted(glob.glob(os.path.join(stack, "skills", "*", ""))):  # the mirror relink_skills.py keeps
        sandbox.link(d.rstrip(os.sep), os.path.join(home, ".claude", "skills", os.path.basename(d.rstrip(os.sep))))
    sandbox.make_skill(os.path.join(home, ".claude", "skills"), "omarchy")  # standalone there, not in forge
    os.makedirs(os.path.join(other, "bin"))
    open(os.path.join(other, "bin", "forge"), "w").close()
    sandbox.stub_systemctl(stub, log)
    install = lambda root: sandbox.installed_settings(home, root)
    env = sandbox.bare_env(home, tmp, stub)  # no bytecode written into the copy either

    def run(script, *args):
        r = subprocess.run((["unshare", "-rn"] if NAMESPACES else []) + [sys.executable, os.path.join(copy, script)] + list(args),
                           cwd=copy, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
        return r.returncode, r.stdout

    def namespace(spec):
        """DRIVER under `unshare -rmn`: {rc, out, moved} of spec's command, `moved` being what changed under spec's tops."""
        r = subprocess.run(["unshare", "-rmn", sys.executable, "-c", DRIVER, json.dumps(spec)],
                           capture_output=True, text=True, timeout=300)
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"rc": r.returncode, "out": (r.stdout + r.stderr).strip()[-300:], "moved": None}

    # Every forge new case runs with the real checkouts (this one and the main one) under an empty tmpfs, so a forge new that
    # resolved its root to a real checkout writes into memory and is reported in `moved`, not into the owner's data.
    all_real = real_checkouts()
    rtops = sorted(t for t in set(all_real) if not any(t.startswith(o + os.sep) for o in all_real))
    keep = [tmp, os.path.realpath(sys.executable), os.path.realpath(sys.prefix), tempfile.gettempdir()]
    unsafe_real = [t for t in rtops if t == "/" or not os.path.isabs(t)
                   or any(k == t or k.startswith(t + os.sep) for k in keep)]

    def run_covered(script, *args):
        """(exit code, output, what changed under the real checkouts) of a script of the copy, run with them covered."""
        got = namespace({"tops": rtops, "projects": [], "real_home": False, "cwd": copy, "env": env,
                         "cmd": [sys.executable, os.path.join(copy, script)] + list(args)})
        return got["rc"], got["out"], got["moved"]

    def refused(label, script, *args, code=0, cover=False):
        """The run exits `code`, says why, and writes not a byte in the temp dir (nor, with `cover`, in a real checkout)."""
        before = sandbox.manifest(tmp, skip={log})
        if cover:
            rc, out, real_moved = run_covered(script, *args)
            real_moved = ["REAL " + k for k in (real_moved if real_moved is not None else ["(the namespace did not report)"])]
        else:
            (rc, out), real_moved = run(script, *args), []
        after = sandbox.manifest(tmp, skip={log})
        moved = real_moved + sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        msg = "forge: %s is not the checkout this machine runs (%s) -- nothing written; apply from %s" % (
            copy, other, other)
        if rc != code or msg not in out or moved:
            failures.append("%s: exit %d (want %d), %s, wrote %s: %s" % (
                label, rc, code, "said why" if msg in out else "no refusal message", moved[:8],
                tail(out)))

    ok, detail = sandbox.unshare_ok() if NAMESPACES else (True, "")
    if not ok:
        print("FAIL no empty network namespace (unshare -rn): %s" % detail)
        sandbox.cleanup(True)
        sys.exit(1)

    if not NAMESPACES:
        not_run.append("the incident copy, the toy-HOME sibling copy, its separate-world control and a corrupt real settings.json: each needs tmpfs mounts over real trees in a namespace (unshare -rmn)")
    else:
        # The incident itself: a copy whose projects name the real projects, run with HOME set to a
        # scratch dir that names no installed checkout. The real project trees are covered by tmpfs
        # mounts inside the namespace, so even with the guard gone nothing reaches the disk.
        real = []
        for p in sorted(glob.glob(os.path.join(istack, "config", "projects", "*.claude.json"))):
            with open(p, encoding="utf-8") as f:
                pp = json.load(f).get("project_path")
            if pp:
                real.append(os.path.realpath(pp))
        tops = sorted(t for t in set(real) if not any(t.startswith(o + os.sep) for o in real))
        unsafe = [t for t in tops if t == "/" or not os.path.isabs(t)
                  or any(k == t or k.startswith(t + os.sep) for k in keep)]

        def covered(real_home):
            # The namespace's own home names the copy as installed: with no install recorded a copy in the temp directory writes
            # nothing under the account's own HOME (PR 364 S6), so the control is the installed copy, which does.
            return namespace({"tops": tops, "projects": real, "real_home": real_home, "cwd": incident,
                              "real_installed": incident if real_home else None, "stack_src": istack,
                              "env": dict(env, HOME=ihome), "cmd": [sys.executable, os.path.join(incident, "scripts", "sync",
                                                                                                 "sync_system_doc.py"), "--apply"]})

        if unsafe or not tops:
            failures.append("the incident case cannot cover the real project trees safely: tops %s, unsafe %s" % (tops, unsafe))
        else:
            got = covered(False)
            msg = "forge: HOME is a sandbox (%s) but projects point outside it (" % ihome
            if got["moved"] != [] or msg not in got["out"] or "-- nothing written" not in got["out"]:
                failures.append("the incident (a copy with the real projects, HOME a scratch dir): exit %s, wrote %s: %s"
                                % (got["rc"], (got["moved"] or [])[:6], tail(got["out"])))
            got = covered(True)  # the namespace's own home, naming the copy as installed: it may write
            if not got["moved"]:
                failures.append("control: the incident copy, installed under a real HOME, wrote nothing: %s"
                                % tail(got["out"]))

        # Toy-HOME sandbox escape: a copy sitting beside the real installed checkout (so its world
        # contains both the real installed checkout and the real projects) with HOME set to an empty
        # scratch dir. Every project in the copy lies inside its world, so the projects-outside check
        # does not fire; may_write() must also read the uid's real home and refuse a world that holds
        # the installed checkout. A separate temp dir holds the fake real world so `copy` under `tmp`
        # does not contain `h6_installed` and stays a clean positive control.
        h6_real = sandbox.mkdtemp("forge-h6-real-")
        h6_installed = os.path.join(h6_real, "forge")
        h6_copy = os.path.join(h6_real, "forge-copy")
        h6_app = os.path.join(h6_real, "app")
        h6_home, h6_ctl_home = os.path.join(tmp, "h6-home"), os.path.join(tmp, "h6-ctl-home")
        os.makedirs(os.path.join(h6_installed, "bin"))
        open(os.path.join(h6_installed, "bin", "forge"), "w").close()
        os.makedirs(h6_app)
        shutil.copytree(copy, h6_copy, symlinks=True)
        h6_stack = sandbox.stack_of(h6_home)  # h6_copy's toy stack
        shutil.copytree(stack, h6_stack, symlinks=True)
        for p in sorted(glob.glob(os.path.join(h6_stack, "config", "projects", "*.claude.json"))):
            name = os.path.basename(p)[:-len(".claude.json")]
            with open(p, encoding="utf-8") as f:
                prof = json.load(f)
            prof["project_path"] = h6_app if name == "app" else os.path.join(h6_real, "missing-" + name)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(prof, f, indent=2)
        h6_env = sandbox.bare_env(h6_home, tmp, stub)
        got = namespace({"tops": [h6_app], "projects": [h6_app], "real_home": False,
                         "real_installed": h6_installed, "cwd": h6_copy, "env": h6_env,
                         "cmd": [sys.executable, os.path.join(h6_copy, "scripts", "sync", "sync_system_doc.py"), "--apply"]})
        h6_msg = ("forge: HOME is a sandbox (%s) but its world (%s) holds the checkout this machine runs (%s) "
                  "-- nothing written" % (h6_home, h6_real, h6_installed))
        if got["moved"] != [] or h6_msg not in got["out"]:
            failures.append("toy-HOME sibling copy beside real installed checkout: exit %s, %s, wrote %s: %s"
                            % (got["rc"], "said why" if h6_msg in got["out"] else "no refusal message",
                               (got["moved"] or [])[:6], tail(got["out"])))
        # Positive control: a separate toy world whose world_dir does not contain h6_installed still writes. Its own home
        # holds the main copy's stack: h6_home's is h6_copy's.
        shutil.copytree(stack, sandbox.stack_of(h6_ctl_home), symlinks=True)
        h6_ctl_env = sandbox.bare_env(h6_ctl_home, tmp, stub)
        got = namespace({"tops": [projects], "projects": [os.path.join(projects, "forge")], "real_home": False,
                         "real_installed": h6_installed, "cwd": copy, "env": h6_ctl_env,
                         "cmd": [sys.executable, os.path.join(copy, "scripts", "sync", "sync_system_doc.py"), "--apply"]})
        want_doc = os.path.join(projects, "forge", ".claude", "AGENT-SYSTEM.md")
        if not got["moved"] or want_doc not in got["moved"]:
            failures.append("control: separate toy world with real installed checkout elsewhere did not write %s: exit %s, wrote %s: %s"
                            % (want_doc, got["rc"], (got["moved"] or [])[:6], tail(got["out"])))
        # Corrupt real_home/.claude/settings.json fails closed even for a separate toy world.
        got = namespace({"tops": [projects], "projects": [os.path.join(projects, "forge")], "real_home": False,
                         "real_settings_text": "{not json", "cwd": copy, "env": h6_ctl_env,
                         "cmd": [sys.executable, os.path.join(copy, "scripts", "sync", "sync_system_doc.py"), "--apply"]})
        if (got["moved"] != [] or "cannot tell which checkout" not in got["out"]
                or "-- nothing written" not in got["out"]):
            failures.append("toy-HOME with corrupt real settings.json: exit %s, wrote %s: %s"
                            % (got["rc"], (got["moved"] or [])[:6], tail(got["out"])))

    doc = os.path.join(projects, "forge", ".claude", "AGENT-SYSTEM.md")
    install(other)
    refused("sync_system_doc.py --apply from a copy", "scripts/sync/sync_system_doc.py", "--apply")
    install(copy)
    rc, out = run("scripts/sync/sync_system_doc.py", "--apply")
    # Exit 0: every project but forge's and app's names a directory left missing on purpose, and each is a plain
    # "<dir>: not on this machine -- nothing written" line (heal 04, E6; it was a "! <dir> missing on disk -- skipping"
    # line and exit 1).
    if rc != 0 or not os.path.exists(doc):
        failures.append("control: sync_system_doc.py --apply with the copy installed did not write %s: %s"
                        % (doc, tail(out)))

    if not NAMESPACES:
        not_run.append("forge new from a copy, dry-run and --apply: each runs with the real checkouts under a tmpfs (unshare -rmn), the net if the guard broke")
    else:
        # forge new puts the project in <--path>/NAME, and lib.may_write() guards its --apply (exit 1 with the refusal). All of its
        # runs have the real checkouts under tmpfs (run_covered): a root that pointed at one would write there, unseen, and `moved`
        # says so. The dry-run must exit 0 and move nothing, or no write case runs.
        new_args = ("project", "add", NAME, "--template", "generic", "--path", projects, "--no-git", "--no-guard", "--no-guard-reason", "a toy world")
        want = os.path.join(stack, "config", "projects", NAME + ".claude.json")
        if unsafe_real or not rtops:
            failures.append("the forge new cases cannot cover the real checkouts safely: tops %s, unsafe %s" % (rtops, unsafe_real))
        else:
            install(other)
            before = sandbox.manifest(tmp, skip={log})
            rc, out, real_moved = run_covered(NEW, *new_args)
            after = sandbox.manifest(tmp, skip={log})
            moved = ["REAL " + k for k in (real_moved or [])] + sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
            if rc or moved or real_moved is None:
                failures.append("forge project add dry-run from a copy: exit %d (want 0), wrote %s: %s -- no write case run, it would write there"
                                % (rc, moved[:8], tail(out)))
            else:
                refused("forge project add --apply from a copy", NEW, *new_args, "--apply", code=1, cover=True)
                install(copy)
                rc, out, real_moved = run_covered(NEW, *new_args, "--apply")
                if real_moved or not (os.path.exists(want) and os.path.isdir(os.path.join(projects, NAME))):
                    failures.append("control: forge project add --apply with the copy installed wrote project %s, real checkout %s: "
                                    "exit %d, %s" % (os.path.exists(want), (real_moved or [])[:4], rc, tail(out)))

    # sync_skill_keep.py had no guard at all; app's project was seeded without its gsd-* skills.
    install(other)
    refused("sync_skill_keep.py --apply from a copy", "scripts/sync/sync_skill_keep.py", "--apply")
    install(copy)
    rc, out = run("scripts/sync/sync_skill_keep.py", "--apply")
    if rc or "0 project(s) updated" in out:
        failures.append("control: sync_skill_keep.py --apply with the copy installed updated nothing: %s"
                        % tail(out))

    real_stack = sandbox.stack_of(os.path.expanduser("~"))  # the account's own stack: where a hardcoded home would write
    for root in real_checkouts() + [real_stack]:
        gained = os.path.exists(os.path.join(root, "config", "projects", NAME + ".claude.json"))
        for rel in (("scripts", "sync", "sync_skill_keep.py"), ("config", "forge.json")):
            if os.path.exists(os.path.join(root, *rel)):  # a stranger's checkout has no config/forge.json
                with open(os.path.join(root, *rel), encoding="utf-8") as f:
                    gained = gained or NAME in f.read()
        if gained:
            failures.append("%s gained the probe project %r" % (root, NAME))
    if os.path.exists(log):
        with open(log) as f:
            failures.append("systemctl was called: %s" % f.read().split("\n")[:3])

    for msg in failures:
        print("FAIL", msg)
    for why in not_run:
        print("NOT RUN, NOT ARMED on this system:", why)
    print("%d failure(s) over %s cases" % (len(failures), "the 6 plain-process" if not_run else "13"))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
