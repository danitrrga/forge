#!/usr/bin/env python3
"""Step 2 of .apex/durable/toolchain-design.md: `plasma sync` syncs projects only, `plasma skills` owns the skill links,
and session start checks and tells without fixing.

1. `plasma sync --all` runs agent config and system doc and nothing else; `plasma skills` runs online skills and
   skill links, and no GSD runtime step whether the `gsd` integration is off or on.
2. A session start runs no command that names the GSD runtime script and prints no GSD note, with `gsd` on or
   off. A failing `toolchain` row adds one note naming `plasma toolchain --fix`; a passing, warning or skipped one
   adds none.

Seen failing on the code that still built and watched the GSD runtime (c0309a2), each by the message the check printed:
  (1) "plasma skills prints the gsd runtime step: ... steps ['== plasma: online skills ==', '== plasma: gsd runtime ==',
      '== plasma: skill links ==']" (gsd on) and, with gsd off, "plasma skills (a dry-run) runs its two steps and exits 0"
      with the `NOT RUN, NOT ARMED (gsd off)` line among them
  (2) "gsd on: a session start runs no command naming sync_gsd_runtime.py: ran
      [['scripts/sync/sync_gsd_runtime.py', '--check', '--all']]"; "... prints no GSD note: message
      \"GSD runtime differs from plasma's patched copy -- run `plasma skills --apply`\""
Controls: the toolchain cases pass on the old code and are the controls on the notes (each note must appear
only for its own cause); (1)'s `plasma skills` cases are armed by their own precondition, that the output holds
both remaining headers, so an empty run never passes."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import sandbox  # noqa: E402
from plasma import cli, lib, toolchain  # noqa: E402

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, detail))
        print("FAIL", label, "--", detail)


def tail(text, n=4):
    return " | ".join(text.strip().splitlines()[-n:])


# --- 1. the commands, in a toy world with every integration off
top = sandbox.mkdtemp("skills-split-test-")
root, home, tmp = (os.path.join(top, d) for d in ("plasma", "home", "tmp"))
for d in (home, tmp):
    os.makedirs(d)
sandbox.copy_engine(root)
stack = sandbox.stack_of(home)  # the toy <stack>: config/ and skills/
sandbox.seed(root, stack=stack)
fj = os.path.join(stack, "config", "plasma.json")
doc = json.load(open(fj))
doc["integrations"] = {n: False for n in doc["integrations"]}
json.dump(doc, open(fj, "w"))
ENV = sandbox.bare_env(home, tmp)


def plasma(*args):
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "plasma")] + list(args), cwd=root, env=ENV,
                       capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout + r.stderr


code, out = plasma("sync", "--all")
steps = [l for l in out.splitlines() if l.startswith("== plasma:")]
check("plasma sync --all runs agent config and system doc, in that order",
      steps == ["== plasma: agent config ==", "== plasma: system doc =="], "steps %s" % steps)

code, out = plasma("skills")
steps = [l for l in out.splitlines() if l.startswith("== plasma:")]
check("plasma skills (a dry-run) runs its two steps and exits 0",
      code == 0 and steps == ["== plasma: online skills ==", "== plasma: skill links =="],
      "exit %d: %s" % (code, tail(out)))

# The same world with the gsd integration ON: the step used to run (and, in a toy home, report on the runtime).
doc["integrations"]["gsd"] = True
json.dump(doc, open(fj, "w"))
code, out = plasma("skills")
steps = [l for l in out.splitlines() if l.startswith("== plasma:")]
check("plasma skills with gsd on has no gsd runtime step", not any("gsd runtime" in l for l in steps),
      "plasma skills prints the gsd runtime step: steps %s" % steps)
check("plasma skills with gsd on still runs online skills and skill links, in that order",
      steps == ["== plasma: online skills ==", "== plasma: skill links =="], "exit %d, steps %s" % (code, steps))

check("cli.SKILLS names online skills and skill links, in that order", [s[0] for s in getattr(cli, "SKILLS", [])] == ["online skills", "skill links"],
      "%s" % [s[0] for s in getattr(cli, "SKILLS", [])])
check("cli.SYNC names agent config and system doc", [s[0] for s in cli.SYNC] == ["agent config", "system doc"],
      "%s" % [s[0] for s in cli.SYNC])

# Every step is a dry-run until its apply flag: a row is (name, script, apply flag, extra args), no column for a dry-run flag,
# and no step is run with --dry-run (relink_skills.py was the one that needed it, and no longer does). Seen failing on
# master (2bbcdb2): "every step row is (name, script, apply flag, extra) -- row widths [5, 5, 5, 5], '--dry-run' in a row True"
rows = list(cli.SYNC) + list(cli.SKILLS)
check("every step row is (name, script, apply flag, extra), and none passes --dry-run",
      rows and all(len(r) == 4 for r in rows) and not any("--dry-run" in r for r in rows),
      "row widths %s, '--dry-run' in a row %s" % ([len(r) for r in rows], any("--dry-run" in r for r in rows)))

# A step whose apply flag is missing or empty runs as a dry-run for ever: a reviewer mutated the "skill links" row to pass no apply flag
# and the suite stayed green. So (a) every row carries a truthy apply flag, and (b) in a toy world (the toy checkout named by the toy
# HOME's settings.json, so lib.may_write allows it) `plasma skills --apply` makes ~/.claude/skills/<skill> a link into the checkout, which a
# silent dry-run never does. Seen failing on the mutant (cli.SKILLS "skill links" row with None as its apply flag):
# "every step row carries an apply flag -- rows without one ['skill links']" and "plasma skills --apply links the toy skill --
# ~/.claude/skills/toy-skill islink False, exit 0".
check("every step row carries a truthy apply flag", all(r[2] for r in rows),
      "rows without one %s" % [r[0] for r in rows if not r[2]])

atop = sandbox.mkdtemp("skills-apply-test-")
aroot, ahome, atmp = (os.path.join(atop, d) for d in ("plasma", "home", "tmp"))
for d in (ahome, atmp):
    os.makedirs(d)
sandbox.copy_engine(aroot)
astack = sandbox.stack_of(ahome)
sandbox.seed(aroot, stack=astack)
sandbox.make_skill(os.path.join(astack, "skills"), "toy-skill")
sandbox.installed_settings(ahome, aroot)
shutil.rmtree(os.path.join(astack, "config", "projects"))  # the fixture projects' paths lie outside the toy HOME, which lib.may_write refuses
afj = os.path.join(astack, "config", "plasma.json")
adoc = json.load(open(afj))
adoc["integrations"] = {n: False for n in adoc["integrations"]}
json.dump(adoc, open(afj, "w"))
AENV = sandbox.bare_env(ahome, atmp)
link = os.path.join(ahome, ".claude", "skills", "toy-skill")
r = subprocess.run([sys.executable, os.path.join(aroot, "bin", "plasma"), "skills"], cwd=aroot, env=AENV, capture_output=True, text=True, timeout=600)
check("plasma skills (a dry-run) links nothing", r.returncode == 0 and not os.path.lexists(link),
      "exit %d, lexists %s: %s" % (r.returncode, os.path.lexists(link), tail(r.stdout + r.stderr)))
r = subprocess.run([sys.executable, os.path.join(aroot, "bin", "plasma"), "skills", "--apply"], cwd=aroot, env=AENV, capture_output=True, text=True, timeout=600)
check("plasma skills --apply links the toy skill",
      r.returncode == 0 and os.path.islink(link) and os.path.realpath(link) == os.path.realpath(os.path.join(astack, "skills", "toy-skill")),
      "~/.claude/skills/toy-skill islink %s, exit %d: %s" % (os.path.islink(link), r.returncode, tail(r.stdout + r.stderr)))

# examples/: what plasma init copies for a stranger. No personal launcher, no key nothing reads, and the one command for
# a new skill is `plasma skills --apply` (`plasma sync` does not link skills). Seen failing on master (2bbcdb2): "examples/plasma.json
# launchers = {'orq': ...}, relink_skip in it True" and "AGENT-SYSTEM.md's 'Add or edit a skill' row names ..., want plasma skills --apply".
ex = json.load(open(os.path.join(sandbox.PLASMA, "examples", "plasma.json"), encoding="utf-8"))
check("examples/plasma.json has no launcher of anyone's and no relink_skip", ex.get("launchers") == {} and "relink_skip" not in ex
      and "relink_skip" not in ex.get("_doc", ""), "launchers = %r, relink_skip in it %s" % (ex.get("launchers"), "relink_skip" in ex))
row = [l for l in open(os.path.join(sandbox.PLASMA, "examples", "AGENT-SYSTEM.md"), encoding="utf-8").read().splitlines()
       if l.startswith("| Add or edit a skill")]
check("AGENT-SYSTEM.md's 'Add or edit a skill' row names plasma skills --apply", len(row) == 1 and row[0].rstrip().endswith("`python3 bin/plasma skills --apply` |"),
      "row %r" % row)

# --- 2. what a session start says, with the steps, the lock and the project resolver stubbed out
REAL = (lib.run, lib.on, lib.lock, lib.resolve_project, lib.projects, toolchain.row, cli.SYNC)


def session(gsd_exit=0, gsd_out="", row=lib.Result("PASS", "toolchain", "all present"), gsd_on=True):
    """(systemMessage or "", every argv lib.run was given, whether the lock was held while it ran)."""
    ran, held, locked = [], [], [False]

    class Lock:
        def __enter__(self):
            locked[0] = True

        def __exit__(self, *a):
            locked[0] = False

    def run(args, capture=False, env=None, low=False):
        ran.append(list(args))
        held.append(locked[0])
        return subprocess.CompletedProcess(args, gsd_exit, gsd_out, "")
    lib.run, lib.on, lib.lock = run, (lambda name: gsd_on and name == "gsd"), (lambda timeout=20: Lock())
    lib.resolve_project, lib.projects = (lambda path: "p"), (lambda skipped=None: {"p": {}})
    toolchain.row, cli.SYNC = (lambda: row), []
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            cli.cmd_session_start(None)
    finally:
        lib.run, lib.on, lib.lock, lib.resolve_project, lib.projects, toolchain.row, cli.SYNC = REAL
    msg = json.loads(out.getvalue())["systemMessage"] if out.getvalue().strip() else ""
    return msg, ran, held


# Whatever the stubbed lib.run would answer for a GSD check (exit 2: "differs", exit 1: failed), a session start
# no longer asks it: no command names the script, and no GSD note is printed. Gsd on and off alike.
for gsd_on in (True, False):
    for gsd_exit in (2, 1, 0):
        msg, ran, _ = session(gsd_exit=gsd_exit, gsd_out="! some check failed\n", gsd_on=gsd_on)
        check("gsd %s, a check that would exit %d: a session start runs no command naming sync_gsd_runtime.py" % ("on" if gsd_on else "off", gsd_exit),
              not any("sync_gsd_runtime.py" in a for argv in ran for a in argv), "ran %s" % ran)
        check("gsd %s, a check that would exit %d: a session start prints no GSD note and runs nothing" % ("on" if gsd_on else "off", gsd_exit),
              msg == "" and ran == [], "message %r, ran %s" % (msg, ran))

msg, _, _ = session(row=lib.Result("FAIL", "toolchain", "1 failing: pip:PyYAML (checked 1 tool(s))"))
check("toolchain FAIL: one note with the row's detail and plasma toolchain --fix",
      "1 failing: pip:PyYAML" in msg and "plasma toolchain --fix" in msg and "GSD" not in msg, "message %r" % msg)
for level in ("WARN", "SKIP", "PASS"):
    msg, _, _ = session(row=lib.Result(level, "toolchain", "whatever"))
    check("toolchain %s: silent" % level, msg == "", "message %r" % msg)

print("%d check(s), %d failure(s)" % (n_checks[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
