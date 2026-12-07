#!/usr/bin/env python3
"""`forge test fwx`: the plugin's suite run as a group of forge's runner, and `forge test` with no group unchanged.

Every case runs a toy copy of bin/forge and forge/ (so lib.ROOT is the toy) in a toy git repository that holds a
plugins/fwx/tests folder with test_ok.py (exit 0), test_bad.py (exit 1), test_skip.py (exit 77 with its NOT RUN line) and
test_new.py (exit 0, never added to git). The plugin's own runner, `fwx test`, was this code before it moved here; its tests
(test_runner.py of the plugin) are this file's cases, run through `forge test fwx` instead.

Written first, run on master (`forge test` took no group, no --expect-not-run and no --jobs; 95 of 167 checks failed, the first lines):
  FAIL: all four: exit code: got 2, want 1
  FAIL: all four: summary: got '', want '4 test file(s): 2 passed, 1 failed, 1 not run'
  FAIL: unknown group nosuch: one line on stderr that names it and lists the groups: 'usage: forge [-h]\\n ... forge: error: unrecognized arguments: nosuch\\n'
  FAIL: --jobs 2: two files running at once see each other: exit code: got 2, want 0
On master the no-group cases passed but for the SKIP line, which named `python3 plugins/fwx/bin/fwx test`:
  FAIL: no group: one SKIP line says the plugin's 3 files were left to `forge test fwx`
Controls, each on a copy of forge/testgroup.py (or forge/cli.py) changed in one place, the suite run on the copy, first FAIL of each
(the mutations are not kept; the count is how many checks failed):
  - any 77 counts as expected (`elif code == 77 and rel in expect:` -> `elif code == 77:`), 12:
      FAIL: all four: summary: got '4 test file(s): 2 passed, 1 failed, 0 not run, 1 expected not run', want '4 test file(s): 2 passed, 1 failed, 1 not run'
  - zero passed allowed when something was declared (` or (expect and passed == 0)` dropped), 1:
      FAIL: only declared skips ran: zero tests ran is 1: exit code: got 0, want 1
  - the runner ignores the exit code (`if code == 0:` -> `if True:`), 46:
      FAIL: all four: exit code: got 0, want 1
  - 77 counted green (`return 77 if not_run else 0` -> `return 0`), 3:
      FAIL: ok + skip: exit code: got 0, want 77
  - one worker (`max_workers=jobs` -> 1), 6:
      FAIL: --jobs 2: two files running at once see each other: exit code: got 1, want 0
  - printed in start order (`for rel in files:` -> `for rel in start:`), 3:
      FAIL: --jobs 4, set 1: everything: the lines are in the order of the file names: got ['tests/test_big.py', 'tests/test_zeta.py', ...]
  - the group runs in the repository's top folder (cli.py: the group's folder -> lib.ROOT), 73:
      FAIL: all four: summary: got '0 test file(s): 0 passed, 0 failed, 0 not run', want '4 test file(s): 2 passed, 1 failed, 1 not run'
  - an absent folder with a declared path is a SKIP (`if expect: return 1` dropped), 1:
      FAIL: plugin folder absent, a path declared: exit code: got 0, want 1
  - an unknown group is not refused (cli.py: `if group not in GROUPS:` -> `if False:`), 6:
      FAIL: unknown group nosuch: exit code: got 1, want 2
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

# The cases that signal a process (SIGINT, SIGTERM, SIGKILL, a process group) run on POSIX; on Windows each prints NOT RUN with why,
# leaving the exit code alone, and every other case runs.
POSIX = os.name != "nt"
NOT_RUN = []
# The system temp dir forge/tmpscope.py moves a test's TMPDIR to when it sits in a checkout: /tmp, or Windows' own TEMP.
SYSTMP = "/tmp" if POSIX else os.path.abspath(os.environ["TEMP"])

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

FORGE = sandbox.FORGE
PLUGIN = os.path.join("plugins", "fwx")
fails = []
checks = 0


def ok(label, cond, detail=""):
    global checks
    checks += 1
    if not cond:
        fails.append("FAIL: %s%s" % (label, (": " + detail) if detail else ""))
    return bool(cond)


def eq(label, got, want):
    return ok(label, got == want, "got %r, want %r" % (got, want))


def write(repo, rel, text):
    p = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def env(**extra):
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1", HOME=HOME)
    e.update(extra)
    return e


HOME = sandbox.mkdtemp("forge-group-home-")


def toy(files, plugin=True, top=None):
    """A git repository holding a toy copy of forge and, under plugins/fwx, `files` ({path under the plugin: text}); `top` is
    files of the repository's own top folder. Everything is committed."""
    repo = sandbox.mkdtemp("forge-group-")
    sandbox.git(repo, "init", "-q", "-b", "master")
    shutil.copytree(os.path.join(FORGE, "forge"), os.path.join(repo, "forge"), ignore=shutil.ignore_patterns("__pycache__"))
    os.makedirs(os.path.join(repo, "bin"))
    shutil.copy(os.path.join(FORGE, "bin", "forge"), os.path.join(repo, "bin", "forge"))
    if plugin:
        for rel, text in files.items():
            write(repo, os.path.join(PLUGIN, rel), text)
    for rel, text in (top or {}).items():
        write(repo, rel, text)
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, "commit", "-q", "-m", "toy")
    return repo


def forge(repo, *args, cwd=None, **extra):
    return subprocess.run([sys.executable, os.path.join(repo, "bin", "forge"), "test"] + list(args), cwd=cwd or repo,
                          env=env(**extra), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)


def last(r):
    out = r.stdout.splitlines()
    return out[-1] if out else ""


OK = ('import os, sys\n'
      'bad = [k for k in os.environ if k.startswith("GIT_")]\n'
      'if bad or not os.path.isfile("tests/test_ok.py"):\n'
      '    print("test_ok: not run from the plugin folder, or GIT_* leaked: %s" % bad)\n'
      '    sys.exit(1)\n')
BAD = 'print("FAIL: the broken case")\nraise SystemExit(1)\n'
SKIP = 'print("NOT RUN, NOT ARMED: no such tool")\nraise SystemExit(77)\n'
FILES = {"tests/test_ok.py": OK, "tests/test_bad.py": BAD, "tests/test_skip.py": SKIP}


def case(label, files, want_rc, want_summary, extra_env=None, new=True, lines=(), args=(), top=None):
    repo = toy(files, top=top)
    if new:
        write(repo, os.path.join(PLUGIN, "tests", "test_new.py"), OK.replace("test_ok", "test_new"))
    r = forge(repo, "fwx", *args, **(extra_env or {}))
    eq("%s: exit code" % label, r.returncode, want_rc)
    eq("%s: summary" % label, last(r), want_summary)
    out = r.stdout.splitlines()
    for prefix, name in lines:
        ok("%s: %s %s" % (label, name, prefix), any(l.startswith(prefix) and name in l for l in out), r.stdout + r.stderr)
    return r


# ---- forge test fwx: one line per file, a summary, an exit code that says what happened ------------------------------------
r = case("all four", FILES, 1, "4 test file(s): 2 passed, 1 failed, 1 not run",
         lines=[("PASS", "test_ok"), ("PASS", "test_new"), ("FAIL", "test_bad"), ("NOT RUN, NOT ARMED", "test_skip")])
ok("all four: the failing test's own output is shown", "FAIL: the broken case" in r.stdout, r.stdout)
ok("all four: the NOT RUN line carries the test's reason", "no such tool" in r.stdout, r.stdout)
case("ok + skip", {k: v for k, v in FILES.items() if k != "tests/test_bad.py"}, 77,
     "3 test file(s): 2 passed, 0 failed, 1 not run", lines=[("NOT RUN, NOT ARMED", "test_skip")])
case("ok only", {"tests/test_ok.py": OK}, 0, "2 test file(s): 2 passed, 0 failed, 0 not run", lines=[("PASS", "test_ok")])
case("no test file", {"README": "toy\n"}, 1, "0 test file(s): 0 passed, 0 failed, 0 not run", new=False)
case("a failure and a skip, no pass", {"tests/test_bad.py": BAD, "tests/test_skip.py": SKIP}, 1,
     "2 test file(s): 0 passed, 1 failed, 1 not run", new=False)
other = toy({"tests/test_decoy.py": "raise SystemExit(1)\n"})
case("GIT_DIR in the caller's environment", {"tests/test_ok.py": OK}, 0, "2 test file(s): 2 passed, 0 failed, 0 not run",
     extra_env={"GIT_DIR": os.path.join(other, ".git"), "GIT_INDEX_FILE": os.path.join(other, ".git", "index")})

# The group is the plugin's folder, not the repository's top: a failing test of the top folder and a fixture of the plugin
# (a folder under tests/ with a test of its own) are not part of it, and where it is run from does not matter.
repo = toy({"tests/test_ok.py": OK, "tests/fixtures/app/test_fix.py": BAD},
           top={"tests/test_decoy.py": BAD, "test_top.py": BAD})
r = forge(repo, "fwx", cwd=HOME)
eq("a repository with tests of its own at the top, run from elsewhere: exit code", r.returncode, 0)
eq("a repository with tests of its own at the top: summary", last(r), "1 test file(s): 1 passed, 0 failed, 0 not run")
ok("a repository with tests of its own at the top: the plugin's own test ran, the top level's did not",
   "PASS  tests/test_ok.py" in r.stdout and "decoy" not in r.stdout and "test_top" not in r.stdout and "fix" not in r.stdout,
   r.stdout + r.stderr)

# ---- --expect-not-run: a test the caller declares cannot run here (CI has no key, no private tree). Paths are the plugin folder's --
NO_BAD = {k: v for k, v in FILES.items() if k != "tests/test_bad.py"}
r = case("declared skip", NO_BAD, 0, "3 test file(s): 2 passed, 0 failed, 0 not run, 1 expected not run",
         args=("--expect-not-run", "tests/test_skip.py"), lines=[("EXPECTED NOT RUN", "test_skip")])
ok("declared skip: the expected line carries the test's reason", "no such tool" in r.stdout, r.stdout)
ok("declared skip: no line starts with the unexpected `NOT RUN, NOT ARMED`",
   not any(l.startswith("NOT RUN, NOT ARMED") for l in r.stdout.splitlines()), r.stdout)
case("declared skip, comma list", {**NO_BAD, "tests/test_skip2.py": SKIP}, 0,
     "4 test file(s): 2 passed, 0 failed, 0 not run, 2 expected not run",
     args=("--expect-not-run", "tests/test_skip.py,tests/test_skip2.py"))
case("declared skip, flag given twice", {**NO_BAD, "tests/test_skip2.py": SKIP}, 0,
     "4 test file(s): 2 passed, 0 failed, 0 not run, 2 expected not run",
     args=("--expect-not-run", "tests/test_skip.py", "--expect-not-run", "tests/test_skip2.py"))
case("declared skip, = form", NO_BAD, 0, "3 test file(s): 2 passed, 0 failed, 0 not run, 1 expected not run",
     args=("--expect-not-run=tests/test_skip.py",))
# negative controls: the declaration must not widen what counts as green
case("an undeclared skip still exits 77", {**NO_BAD, "tests/test_skip2.py": SKIP}, 77,
     "4 test file(s): 2 passed, 0 failed, 1 not run, 1 expected not run",
     args=("--expect-not-run", "tests/test_skip.py"), lines=[("NOT RUN, NOT ARMED", "test_skip2"), ("EXPECTED NOT RUN", "test_skip.py")])
case("a declared test that runs and passes is fine", NO_BAD, 77, "3 test file(s): 2 passed, 0 failed, 1 not run",
     args=("--expect-not-run", "tests/test_ok.py"))
case("a declared test that fails is 1", FILES, 1, "4 test file(s): 2 passed, 1 failed, 0 not run, 1 expected not run",
     args=("--expect-not-run", "tests/test_bad.py,tests/test_skip.py"), lines=[("FAIL", "test_bad"), ("EXPECTED NOT RUN", "test_skip")])
case("only declared skips ran: zero tests ran is 1", {"tests/test_skip.py": SKIP}, 1,
     "1 test file(s): 0 passed, 0 failed, 0 not run, 1 expected not run", args=("--expect-not-run", "tests/test_skip.py"), new=False)
r = case("a declared path that is no test file is 1", NO_BAD, 1,
         "3 test file(s): 2 passed, 0 failed, 0 not run, 1 expected not run",
         args=("--expect-not-run", "tests/test_skip.py,tests/test_typo.py"))
ok("a declared path that is no test file: named on stderr", "tests/test_typo.py" in r.stderr, r.stderr)

# ---- usage: an unknown group is 2 and lists the groups; the flags belong to a group; nothing runs ----------------------------
repo = toy(FILES, top={"test_top.py": "pass\n"})
for name in ("nosuch", "engine", "hooks"):
    r = forge(repo, name)
    eq("unknown group %s: exit code" % name, r.returncode, 2)
    eq("unknown group %s: nothing on stdout" % name, r.stdout, "")
    ok("unknown group %s: one line on stderr that names it and lists the groups" % name,
       r.stderr.strip().splitlines() == ["forge test: unknown group %s (groups: fwx)" % name], repr(r.stderr))
r = forge(repo, "fwx", "--mutants")
eq("a group with --mutants: exit code", r.returncode, 2)
ok("a group with --mutants: one line, nothing ran", r.stdout == "" and "--mutants" in r.stderr, r.stdout + r.stderr)
r = case("a flag with no value is a usage error", NO_BAD, 2, "", args=("--expect-not-run",))
ok("a flag with no value: stderr names the flag", "--expect-not-run" in r.stderr, r.stderr)
r = case("an unknown flag is a usage error", NO_BAD, 2, "", args=("--nope",))
ok("an unknown flag: stderr names it", "--nope" in r.stderr, r.stderr)

# ---- no group: what it did before, the plugin's suite left to the group and said so --------------------------------------------
r = forge(repo)
eq("no group: exit code", r.returncode, 0)
ok("no group: the repository's own tests ran, the plugin's did not (the failing ones would be FAIL lines)",
   "PASS  test_top.py" in r.stdout and "FAIL" not in r.stdout and "test_ok" not in r.stdout, r.stdout + r.stderr)
ok("no group: one SKIP line says the plugin's 3 files were left to `forge test fwx`",
   "SKIP  plugins/fwx" in r.stdout and "3 tracked test_*.py file(s)" in r.stdout and "forge test fwx" in r.stdout
   and "bin/fwx test" not in r.stdout, r.stdout)
eq("no group: the summary is the one it always printed", last(r), "SUMMARY: 1 passed, 0 warnings, 0 failures")
eq("no group: the same lines as before", [l.split()[0] for l in r.stdout.splitlines()], ["SKIP", "PASS", "SUMMARY:"])

# ---- no group, --expect-not-run: the group's convention, so a CI job on another system can name what cannot run there ----------
# A listed exit-77 file is EXPECTED NOT RUN; with a list, an unlisted 77 makes the run exit 77 and a failure exits 1; with no list,
# an unlisted 77 keeps today's WARN and exit 0 (the ubuntu suite job passes no list). Paths are the repository's, as listed.
# Red before (forge/cli.py refused the flag without a group):
#   FAIL: no group, a listed skip: exit code: got 2, want 0
#   FAIL: no group, an unlisted skip with a list: exit code: got 2, want 77
SKIP_TOP = {"test_top.py": "pass\n", "test_skip.py": SKIP, "test_skip2.py": SKIP}
repo = toy({}, top=SKIP_TOP)
r = forge(repo)
eq("no group, no list, two skips: exit code (today's WARN)", r.returncode, 0)
ok("no group, no list, two skips: WARN lines", sum(l.startswith("WARN") for l in r.stdout.splitlines()) == 2, r.stdout)
r = forge(repo, "--expect-not-run", "test_skip.py,test_skip2.py")
eq("no group, a listed skip: exit code", r.returncode, 0)
ok("no group, a listed skip: EXPECTED NOT RUN lines with the reason",
   sum(l.startswith("SKIP") and "EXPECTED NOT RUN" in l and "no such tool" in l for l in r.stdout.splitlines()) == 2, r.stdout)
r = forge(repo, "--expect-not-run", "test_skip.py")
eq("no group, an unlisted skip with a list: exit code", r.returncode, 77)
ok("no group, an unlisted skip with a list: its WARN line", any(l.startswith("WARN") and "test_skip2" in l for l in r.stdout.splitlines()),
   r.stdout)
r = forge(toy({}, top={**SKIP_TOP, "test_bad.py": BAD}), "--expect-not-run", "test_skip.py,test_skip2.py")
eq("no group, a failure with a list: exit code", r.returncode, 1)
r = forge(repo, "--expect-not-run", "test_skip.py,test_skip2.py,test_typo.py")
eq("no group, a listed path that is no test file: exit code", r.returncode, 1)
ok("no group, a listed path that is no test file: named on stderr", "test_typo.py" in r.stderr, r.stderr)
r = forge(repo, "--expect-not-run", "test_skip.py,")
eq("no group, an empty name in the list: exit code", r.returncode, 2)

# ---- the plugin folder is absent (a checkout without it): a SKIP that says so, exit 0; a declaration makes it 1 -----------------
repo = toy({}, plugin=False, top={"test_top.py": "pass\n"})
r = forge(repo, "fwx")
eq("plugin folder absent: exit code", r.returncode, 0)
ok("plugin folder absent: one SKIP line, NOT RUN, NOT ARMED, naming the folder",
   any(l.startswith("SKIP  plugins/fwx") and "NOT RUN, NOT ARMED" in l and "no plugins/fwx folder" in l for l in r.stdout.splitlines()),
   r.stdout + r.stderr)
ok("plugin folder absent: the top folder's test did not run", "test_top" not in r.stdout, r.stdout)
r = forge(repo, "fwx", "--expect-not-run", "tests/test_linear_live.py")
eq("plugin folder absent, a path declared: exit code", r.returncode, 1)
ok("plugin folder absent, a path declared: the declared path is named", "tests/test_linear_live.py" in r.stderr, r.stderr)

# ---- --jobs: the files run in parallel, each its own process, and nothing a reader sees depends on how many at once -------------
RENDEZVOUS = ('import os, sys, time\n'
              'd, me, other = %(d)r, %(me)r, %(other)r\n'
              'open(os.path.join(d, me), "w").close()\n'
              'open(os.path.join(d, "launch-" + me), "w").close()\n'
              'end = time.time() + %(wait)s\n'
              'while time.time() < end:\n'
              '    if os.path.exists(os.path.join(d, other)):\n'
              '        sys.exit(0)\n'
              '    time.sleep(0.02)\n'
              'print("FAIL: %%s never saw %%s start" %% (me, other))\n'
              'sys.exit(1)\n')


def pair(wait):
    """Two files that each announce themselves and wait for the other's announcement: both pass only if both are alive at the
    same time, which is the definition of parallel, with no clock to compare. `wait` only bounds how long a failing one waits.
    Returns the repository and the folder the announcements are in (each file also leaves a launch-<name> mark: a launch count)."""
    d = sandbox.mkdtemp("forge-group-par-")
    return toy({"tests/test_a.py": RENDEZVOUS % {"d": d, "me": "a", "other": "b", "wait": wait},
                "tests/test_b.py": RENDEZVOUS % {"d": d, "me": "b", "other": "a", "wait": wait}}), d


def launches(d):
    return sorted(f for f in os.listdir(d) if f.startswith("launch-"))


repo, d = pair(60)
r = forge(repo, "fwx", "--jobs", "2")
eq("--jobs 2: two files running at once see each other: exit code", r.returncode, 0)
eq("--jobs 2: summary", last(r), "2 test file(s): 2 passed, 0 failed, 0 not run")
eq("--jobs 2: each file was launched once", launches(d), ["launch-a", "launch-b"])
repo, d = pair(60)
eq("--jobs=2 form: exit code", forge(repo, "fwx", "--jobs=2").returncode, 0)
repo, d = pair(1)
r = forge(repo, "fwx", "--jobs", "1")
eq("--jobs 1: the files run one after the other (the first cannot see the second): exit code", r.returncode, 1)
eq("--jobs 1: summary", last(r), "2 test file(s): 1 passed, 1 failed, 0 not run")
eq("--jobs 1: each file was launched once", launches(d), ["launch-a", "launch-b"])
# The runner's default is the CPUs this process may use (sched_getaffinity), not the host's: gate on the same count. Red under
# `taskset -c 0` with the host count: FAIL: no --jobs on a machine with several cores: parallel: exit code: got 1, want 0
try:
    usable_cpus = len(os.sched_getaffinity(0))
except AttributeError:
    usable_cpus = os.cpu_count() or 1
if usable_cpus > 1:
    repo, d = pair(60)
    eq("no --jobs on a machine with several cores: parallel: exit code", forge(repo, "fwx").returncode, 0)

# The same results at any width: same lines, same order, same exit code, for a set with a pass, a fail, a 77, an expected 77
# and files of different sizes (the start order follows the size, the print order never does).
big = OK + "# padding\n" * 400
SET = {"tests/test_ok.py": OK, "tests/test_big.py": big.replace("test_ok", "test_big"), "tests/test_bad.py": BAD,
       "tests/test_skip.py": SKIP, "tests/test_skip2.py": SKIP.replace("no such tool", "other tool"),
       "tests/test_zeta.py": OK.replace("test_ok", "test_zeta")}
for label, drop, args in (("set 1: everything", (), ()),
                          ("set 2: no failing file, a declared skip", ("tests/test_bad.py",), ("--expect-not-run", "tests/test_skip.py")),
                          ("set 3: both skips declared, no failing file", ("tests/test_bad.py",),
                           ("--expect-not-run", "tests/test_skip.py,tests/test_skip2.py"))):
    repo = toy({k: v for k, v in SET.items() if k not in drop})
    one = forge(repo, "fwx", "--jobs", "1", *args)
    four = forge(repo, "fwx", "--jobs", "4", *args)
    ok("--jobs 1 and --jobs 4 print the same, %s: --jobs 1 printed something" % label, len(one.stdout.splitlines()) >= 6, one.stdout + one.stderr)
    # Strip trailing elapsed-seconds suffix on PASS lines so --jobs 1 vs --jobs 4 compare deterministically under load.
    strip_secs = lambda s: re.sub(r"^(PASS\b.*)  \d+\.\ds$", r"\1", s, flags=re.M)
    eq("--jobs 1 and --jobs 4 print the same, %s: stdout" % label, strip_secs(four.stdout), strip_secs(one.stdout))
    eq("--jobs 1 and --jobs 4 print the same, %s: stderr" % label, four.stderr, one.stderr)
    eq("--jobs 1 and --jobs 4 print the same, %s: exit code" % label, four.returncode, one.returncode)
    names = [l.split()[1] if l.startswith(("PASS", "FAIL")) else l.split(": ")[1] for l in one.stdout.splitlines()[:-1]
             if l.startswith(("PASS", "FAIL", "NOT RUN", "EXPECTED"))]
    eq("--jobs 4, %s: the lines are in the order of the file names" % label, names, sorted(names))
    ok("--jobs 4, %s: a line for every file" % label, len(names) == len(SET) - len(drop), str(names))

# A failing file's output is shown whole, never split by another file's lines.
CHATTY = 'import sys, time\nfor i in range(%d):\n    print("%s line %%d" %% i)\n    sys.stdout.flush()\n    time.sleep(0.002)\nsys.exit(1)\n'
repo = toy({"tests/test_x.py": CHATTY % (150, "x"), "tests/test_y.py": CHATTY % (150, "y"),
            "tests/test_z.py": CHATTY % (150, "z"), "tests/test_ok.py": OK})
r = forge(repo, "fwx", "--jobs", "4")
lines = r.stdout.splitlines()
for tag in "xyz":
    idx = [i for i, l in enumerate(lines) if l.startswith("    %s line " % tag)]
    eq("a failing file's output is contiguous: %s has all its lines" % tag, len(idx), 150)
    ok("a failing file's output is contiguous: %s is one block, right after its FAIL line" % tag,
       bool(idx) and idx == list(range(idx[0], idx[0] + 150)) and lines[idx[0] - 1].startswith("FAIL  tests/test_%s.py" % tag),
       "first lines at %s" % idx[:3])
eq("a failing file's output is contiguous: the summary", last(r), "4 test file(s): 1 passed, 3 failed, 0 not run")

# Killing the runner kills every child and its group: nothing is left running.
HOLD = ('import os, subprocess, sys, time\n'
        'child = subprocess.Popen(["sleep", "300"])\n'
        'tmp = %(f)r + ".tmp"\n'
        'open(tmp, "w").write("%%d %%d" %% (os.getpid(), child.pid))\n'
        'os.rename(tmp, %(f)r)\n'
        'time.sleep(300)\n')


def state(pid):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        pass
    if os.path.isdir("/proc/self"):  # Linux: no such process
        return None
    # No /proc (macOS): ps's STAT column, whose first letter is the state ('Z' a zombie)
    r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return r.stdout.strip()[:1] or None


def alive(pid):
    return state(pid) not in (None, "Z", "X")


def gone(pids, within=10):
    end = time.time() + within
    while time.time() < end and any(alive(p) for p in pids):
        time.sleep(0.05)
    return [p for p in pids if alive(p)]


def killed_runner(sig, jobs="2", group=True):
    """Start the runner (`forge test fwx`, or with group=False `forge test`, on the toy's own top-level files) on two files that each
    park a child and sleep; send `sig` once all four processes exist."""
    d = sandbox.mkdtemp("forge-group-kill-")
    marks = [os.path.join(d, "m%d" % i) for i in range(2)]
    holds = {"test_h%d.py" % i: HOLD % {"f": marks[i]} for i in range(2)}
    repo = toy({"tests/" + k: v for k, v in holds.items()}) if group else toy({}, top=holds)
    runner = subprocess.Popen([sys.executable, os.path.join(repo, "bin", "forge"), "test"] + (["fwx"] if group else []) + ["--jobs", jobs],
                              cwd=repo, env=env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              start_new_session=True)
    pids = []
    try:
        end = time.time() + 60
        while time.time() < end and not all(os.path.exists(m) for m in marks) and runner.poll() is None:
            time.sleep(0.05)
        for m in marks:
            if os.path.exists(m):
                with open(m) as f:
                    pids += [int(x) for x in f.read().split()]
        before = [p for p in pids if alive(p)]
        if runner.poll() is None:
            runner.send_signal(sig)
        try:
            out, err = runner.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            sandbox.deliberate_kill("test_test_group")
            runner.kill()
            out, err = runner.communicate()
            err += " [the runner did not exit within 30 s of the signal]"
        return pids, before, runner.returncode, out, err, gone(pids)
    finally:
        for p in pids:
            if alive(p):
                os.kill(p, signal.SIGKILL)
        if runner.poll() is None:
            sandbox.deliberate_kill("test_test_group")
            runner.kill()
            runner.wait()
        for pipe in (runner.stdout, runner.stderr):
            if pipe:
                pipe.close()


# Both runs, `forge test fwx` and `forge test` with no group, are the one runner: the same signal handling. Written first and run on master,
# where the run with no group had no handler of its own (a SIGTERM killed the runner at once and left every test file and its sleep
# running; a SIGINT sent to the runner alone left the runner waiting for the 300 s sleeps to end, and the test killed it after 30 s).
# The FAILs it printed:
#   FAIL: no group, SIGTERM: the runner exits with 128 + the signal: got -15, want 143
#   FAIL: no group, SIGTERM: no test file, no sleep it started is left running: got [2128279, 2128330, 2128281, 2128307], want []
#   FAIL: no group, SIGTERM: one line on stderr says it was interrupted
#   FAIL: no group, SIGINT: the runner exits with 128 + the signal: got -9, want 130
#   FAIL: no group, SIGINT: no test file, no sleep it started is left running: got [2132782, 2132809, 2132786, 2132806], want []
#   FAIL: no group, SIGINT: one line on stderr says it was interrupted:  [the runner did not exit within 30 s of the signal]
if POSIX:
    for group in (True, False):
        for sig, name in ((signal.SIGTERM, "SIGTERM"), (signal.SIGINT, "SIGINT")):
            name = name if group else "no group, " + name
            pids, before, rc, out, err, left = killed_runner(sig, group=group)
            eq("%s: the runner's children are alive while it runs (the search finds them)" % name, len(before), 4)
            eq("%s: the runner exits with 128 + the signal" % name, rc, 128 + int(sig))
            eq("%s: no test file, no sleep it started is left running" % name, left, [])
            ok("%s: one line on stderr says it was interrupted" % name, "interrupted" in err and len(err.strip().splitlines()) == 1, err)
else:
    NOT_RUN.append("the runner killed by SIGTERM or SIGINT ends its children: a Windows child gets neither (tests/test_testgroup_portable.py ends a test's tree there)")

# Usage errors: exit 2, no traceback, nothing run, the flag named.
for label, args in (("--jobs 0", ("--jobs", "0")), ("--jobs -1", ("--jobs", "-1")), ("--jobs abc", ("--jobs", "abc")),
                    ("--jobs 1.5", ("--jobs", "1.5")), ("--jobs with no value", ("--jobs",)), ("--jobs=", ("--jobs=",)),
                    ("--jobs=0", ("--jobs=0",)), ("--jobs given twice", ("--jobs", "2", "--jobs", "3")),
                    ("--expect-not-run with an empty name", ("--expect-not-run", "tests/test_skip.py,"))):
    r = case("%s is a usage error" % label, NO_BAD, 2, "", args=args, new=False)
    flag = "--expect-not-run" if "expect" in label else "--jobs"
    ok("%s: stderr names the flag, no traceback" % label, flag in r.stderr and "Traceback" not in r.stderr, repr(r.stderr))
    eq("%s: nothing on stdout" % label, r.stdout, "")
# A file git lists but the disk no longer has (deleted, not yet committed): a FAIL line like any file that cannot run, never a traceback
# from the size the start order is taken from.
repo = toy({"tests/test_ok.py": OK, "tests/test_gone.py": OK})
os.remove(os.path.join(repo, PLUGIN, "tests", "test_gone.py"))
for jobs in ("1", "3"):
    r = forge(repo, "fwx", "--jobs", jobs)
    ok("a tracked file missing on disk, --jobs %s: no traceback" % jobs, "Traceback" not in r.stderr, r.stderr[-300:])
    eq("a tracked file missing on disk, --jobs %s: exit code" % jobs, r.returncode, 1)
    ok("a tracked file missing on disk, --jobs %s: it is a FAIL line, the other file passes" % jobs,
       "FAIL  tests/test_gone.py (exit 2)" in r.stdout and "PASS  tests/test_ok.py" in r.stdout
       and last(r) == "2 test file(s): 1 passed, 1 failed, 0 not run", r.stdout + r.stderr)
case("--jobs together with --expect-not-run", NO_BAD, 0, "3 test file(s): 2 passed, 0 failed, 0 not run, 1 expected not run",
     args=("--jobs", "3", "--expect-not-run", "tests/test_skip.py"))
case("--jobs 1 and a failing file: same as before", FILES, 1, "4 test file(s): 2 passed, 1 failed, 1 not run", args=("--jobs", "1"))

# ---- no group, --jobs N: the repository's own files run N at once; default and output as with one at a time --------------------
# Written first and run on the code before --jobs was allowed with no group (each line is the first FAIL it printed):
#   FAIL: no group, --jobs 2: two files running at once see each other: exit code: got 2, want 0
#   FAIL: no group, --jobs 1 and --jobs 4 print the same: --jobs 1 printed every kind: forge test: --jobs needs a group (groups: fwx)
#   FAIL: no group, --jobs 0 is a usage error naming --jobs: stderr, nothing ran: forge test: --jobs needs a group (groups: fwx)
#   (9 of 183 checks failed.)
# Controls (the engine copy mutated in one place; the first FAIL each printed):
#   one worker (`workers = 1` forced after the check): FAIL: no group, --jobs 2: two files running at once see each other: exit code: got 1, want 0
#   results printed in finish order (`futures[f].result() for f in todo` -> `as_completed`): FAIL: no group, --jobs 4 prints the lines in file order: got ['test_guard_mutants.py', 'test_ok.py', 'test_bad.py', ...]
#   the failing file's result dropped (`for f in todo if f != 'test_bad.py'`): FAIL: no group, --jobs 1 and --jobs 4 print the same: exit code: got 0, want 1
d = sandbox.mkdtemp("forge-group-top-")
rv = lambda me, other: RENDEZVOUS % {"d": d, "me": me, "other": other, "wait": 60}
repo = toy({}, top={"test_a.py": rv("a", "b"), "test_b.py": rv("b", "a")})
r = forge(repo, "--jobs", "2")
eq("no group, --jobs 2: two files running at once see each other: exit code", r.returncode, 0)
eq("no group, --jobs 2: summary", last(r), "SUMMARY: 2 passed, 0 warnings, 0 failures")
d = sandbox.mkdtemp("forge-group-top-")
repo = toy({}, top={"test_a.py": RENDEZVOUS % {"d": d, "me": "a", "other": "b", "wait": 1},
                    "test_b.py": RENDEZVOUS % {"d": d, "me": "b", "other": "a", "wait": 1}})
r = forge(repo, "--jobs", "1")
eq("no group, --jobs 1: one file after the other (the first cannot see the second): exit code", r.returncode, 1)
ok("no group, --jobs 1: one FAIL, one PASS", last(r) == "SUMMARY: 1 passed, 0 warnings, 1 failures", r.stdout + r.stderr)
# ---- no group, no --jobs: parallel by default, min(4, CPUs) files at once -------------------------------------------------------
# Written first and run on the serial default (`workers = 1`), the first FAILs it printed:
#   FAIL: no group, no --jobs on a machine with several cores: parallel: exit code: got 1, want 0
#   FAIL: default workers: 16 CPUs: 4: got 'no cli.default_workers', want 4   (the unit check after the start-order cases)
# Controls (the engine copy mutated in one place): the default back to 1: the two checks above; the cap 8 (`min(4,` -> `min(8,`):
#   FAIL: default workers: 16 CPUs: 4: got 8, want 4
if (os.cpu_count() or 1) > 1:
    d = sandbox.mkdtemp("forge-group-top-")
    rv = lambda me, other: RENDEZVOUS % {"d": d, "me": me, "other": other, "wait": 60}
    repo = toy({}, top={"test_a.py": rv("a", "b"), "test_b.py": rv("b", "a")})
    r = forge(repo)
    eq("no group, no --jobs on a machine with several cores: parallel: exit code", r.returncode, 0)
    eq("no group, no --jobs on a machine with several cores: parallel: summary", last(r), "SUMMARY: 2 passed, 0 warnings, 0 failures")
# ---- no group: a failing file's output is shown (the tail of it), a passing file's never ----------------------------------------
# Written first and run on master, where run_one captured the output and threw it away: CI showed only
# `FAIL test_worktree_guard.py python3 hooks/test_worktree_guard.py` and the summary (DTC-67). The first FAILs it printed:
#   FAIL: no group, a failing file: its last stdout line is shown: stdout: ...
#   FAIL: no group, a failing file: its traceback on stderr is shown: ...
# Controls (copies of forge/cli.py changed in one place): the tail dropped, all FAILs above; the cut taken out
# (`lines[-TAIL_LINES:]` -> `lines`): FAIL: no group, a failing file: only the last 100 lines are shown ...
# Without `-u` on the child (LOUD_BAD flushes nothing: stderr is unbuffered, stdout is block-buffered into the pipe, so the traceback
# lands before the last stdout lines and the tail cuts the wrong end; the fixture used to flush by hand, which hid it):
#   FAIL: no group, a failing file: its traceback on stderr is shown: 238
#   FAIL: no group, a failing file: only the last 100 lines are shown, and the cut is said: FAIL  test_loud_bad.py ...
# A passing file's output printed (PASS branch: `print(r.stdout) if r.stdout else None; return ...`; an unconditional print dies earlier,
# in a check that reads the first line of a quiet run):
#   FAIL: no group, a failing file: a passing file stays silent: passing chatter that nobody needs
LOUD_BAD = ('import sys\nfor i in range(250):\n    print("noisy line %d" % i)\n'
            'sys.stderr.write("Traceback (most recent call last):\\nAssertionError: the broken case\\n")\nsys.exit(1)\n')
LOUD_OK = 'print("passing chatter that nobody needs")\n'
for jobs in ((), ("--jobs", "4")):
    tag = "no group, a failing file%s" % (", --jobs 4" if jobs else "")
    repo = toy({}, top={"test_loud_bad.py": LOUD_BAD, "test_loud_ok.py": LOUD_OK})
    r = forge(repo, *jobs)
    lines = r.stdout.splitlines()
    eq("%s: exit code" % tag, r.returncode, 1)
    ok("%s: its last stdout line is shown: stdout" % tag, "    noisy line 249" in lines, r.stdout[-300:])
    ok("%s: its traceback on stderr is shown" % tag, "    AssertionError: the broken case" in lines, r.stdout[-300:])
    ok("%s: only the last 100 lines are shown, and the cut is said" % tag,
       "    noisy line 151" not in lines and "    noisy line 152" in lines and any("152 earlier line(s) not shown" in l for l in lines),
       r.stdout[:300])
    ok("%s: the output sits right under its FAIL line" % tag,
       any(l.startswith("FAIL  test_loud_bad.py") for l in lines) and lines[[i for i, l in enumerate(lines) if l.startswith("FAIL  ")][0] + 1].startswith("    "),
       r.stdout[:300])
    ok("%s: a passing file stays silent" % tag, "passing chatter" not in r.stdout + r.stderr, r.stdout)
    eq("%s: the summary line is last" % tag, last(r), "SUMMARY: 1 passed, 0 warnings, 1 failures")

# A file that ends non-zero with no output at all (a signal, a silent exit) says how it ended: "(the file printed nothing)" alone hid the
# cause of a test_run.py failure under load. Written first, run on the code that printed only that:
#   FAIL: no group, a silent file killed by SIGKILL: the FAIL line says the signal: ... (the file printed nothing)
for label, body, said in (("killed by SIGKILL", "import os, signal\nos.kill(os.getpid(), signal.SIGKILL)\n", "killed by SIGKILL"),
                          ("exit 3", "raise SystemExit(3)\n", "exit code 3")):
    if not POSIX and "SIGKILL" in body:
        NOT_RUN.append("no group, a silent file, %s: Windows has no SIGKILL" % label)
        continue
    repo = toy({}, top={"test_silent.py": body})
    r = forge(repo, "--jobs", "1")
    ok("no group, a silent file, %s: the FAIL line says how it ended" % label, "(the file printed nothing; %s)" % said in r.stdout, r.stdout)

MIXED = {"test_ok.py": "pass\n", "test_big.py": "x = 1\n" * 400 + "pass\n", "test_bad.py": BAD, "test_skip.py": SKIP,
         "hooks/test_guard_mutants.py": "raise SystemExit(1)\n", "tests/test_zeta.py": "pass\n"}
repo = toy({}, top=MIXED)
one = forge(repo, "--jobs", "1")
four = forge(repo, "--jobs", "4")
head = lambda r: [l for l in r.stdout.splitlines()[:-1] if not l.startswith((" ", "Failed files"))]  # a failing file's output is indented under its FAIL line; then the block that names the failed files
ok("no group, --jobs 1 and --jobs 4 print the same: --jobs 1 printed every kind", len(head(one)) == 6 and
   [l.split()[0] for l in sorted(head(one))] == ["FAIL", "PASS", "PASS", "PASS", "SKIP", "WARN"] , one.stdout + one.stderr)
eq("no group, --jobs 1 and --jobs 4 print the same: stdout", strip_secs(four.stdout), strip_secs(one.stdout))
eq("no group, --jobs 1 and --jobs 4 print the same: stderr", four.stderr, one.stderr)
eq("no group, --jobs 1 and --jobs 4 print the same: exit code", four.returncode, one.returncode)
eq("no group, --jobs 4 prints the lines in file order", [l.split()[1] for l in head(four)],
   ["test_guard_mutants.py", "test_bad.py", "test_big.py", "test_ok.py", "test_skip.py", "test_zeta.py"])
ok("no group, --jobs 4: a failure is a FAIL line and exit 1; a skip is a WARN; the on-demand file is a SKIP, not run",
   four.returncode == 1 and "FAIL  test_bad.py" in four.stdout and "WARN  test_skip.py" in four.stdout and "no such tool" in four.stdout
   and "SKIP  test_guard_mutants.py" in four.stdout and last(four) == "SUMMARY: 3 passed, 1 warnings, 1 failures", four.stdout)
for label, args in (("--jobs 0", ("--jobs", "0")), ("--jobs abc", ("--jobs", "abc")), ("--jobs given twice", ("--jobs", "2", "--jobs", "3")),
                    ("--jobs=", ("--jobs=",))):
    r = forge(repo, *args)
    eq("no group, %s is a usage error: exit code" % label, r.returncode, 2)
    ok("no group, %s is a usage error naming --jobs: stderr, nothing ran" % label,
       r.stderr.startswith("forge test:") and "--jobs" in r.stderr and "needs a group" not in r.stderr and "Traceback" not in r.stderr
       and r.stdout == "", r.stdout + r.stderr)

# ---- --jobs N start order: the slow files first, then the largest ---------------------------------------------------------------
# Written first and run on the code before start_order existed (the one FAIL it printed):
#   FAIL: start order: ...: AttributeError: module 'forge.cli' has no attribute 'start_order'
# Seen red on the five-file SLOW_FIRST order (test_switch before test_run): FAIL: start order: ...: got ['tests/test_switch.py', 'tests/test_run.py', ...], want ['tests/test_run.py', 'tests/test_switch.py', ...]
# Control (SLOW_FIRST emptied in a copy of forge/cli.py): FAIL: start order: the slow files first, in SLOW_FIRST's order, then the largest, then by name
from forge import cli  # noqa: E402

eq("start order: the slow files first, in SLOW_FIRST's order, then the largest, then by name",
   cli.start_order(["hooks/test_guard_tool_use.py", "tests/test_new.py", "tests/test_nosuch.py", "tests/test_switch.py", "tests/test_run.py",
                    "tests/test_lib.py"]),
   ["tests/test_run.py", "tests/test_switch.py", "tests/test_new.py", "hooks/test_guard_tool_use.py", "tests/test_lib.py", "tests/test_nosuch.py"])
# The default width of the run with no group: min(4, CPUs), 1 where the count is unknown; the real count is swapped out for the check.
# The CPUs are the ones this process may use (sched_getaffinity: a taskset, a container's cpuset), the host's count where that call does not exist.
real_count, real_affinity = os.cpu_count, getattr(os, "sched_getaffinity", None)
try:
    for cpus, want in ((None, 1), (1, 1), (2, 2), (4, 4), (16, 4)):
        os.cpu_count = lambda cpus=cpus: cpus
        if real_affinity:
            del os.sched_getaffinity  # no affinity call: the host's count
        eq("default workers, host count only: %s CPUs: %s" % (cpus, want), cli.default_workers(), want)
        if real_affinity:
            os.sched_getaffinity = real_affinity
    if real_affinity:
        os.cpu_count = lambda: 64  # a host with many cores, a process that may use only some
        for usable, want in ((1, 1), (2, 2), (16, 4)):
            os.sched_getaffinity = lambda pid, usable=usable: set(range(usable))
            eq("default workers, affinity: %s usable of 64 CPUs: %s" % (usable, want), cli.default_workers(), want)
finally:
    os.cpu_count = real_count
    if real_affinity:
        os.sched_getaffinity = real_affinity
ok("start order: SLOW_FIRST names at least one file", len(cli.SLOW_FIRST) > 0, repr(cli.SLOW_FIRST))
tracked = subprocess.run(["git", "-C", sandbox.FORGE, "ls-files"], capture_output=True, text=True, check=True).stdout.split()
ok("start order: every SLOW_FIRST name is a tracked file (a renamed test would leave the list stale)",
   all(f in tracked for f in cli.SLOW_FIRST), repr([f for f in cli.SLOW_FIRST if f not in tracked]))

# ---- --jobs N and Ctrl+C: the files still queued do not start --------------------------------------------------------------------
# Written first and run on the code before the pool was shut down with cancel_futures (the one FAIL it printed, 6 files started, not 2):
#   FAIL: --jobs 2, SIGINT: only the 2 files that were running ever started: got 6, want 2
# Control (`cancel_futures=True` taken out): the same FAIL.
SLEEPY = ('import os, time\n'
          'open(os.path.join(%(d)r, "started-%(n)s"), "w").close()\n'
          'time.sleep(2)\n')


def interrupted(jobs):
    """`forge test --jobs JOBS` on 6 files that each mark their start and sleep 2 s; SIGINT to the runner alone once two have started.
    (returncode, names that started, stderr)"""
    d = sandbox.mkdtemp("forge-group-int-")
    repo = toy({}, top={"test_s%d.py" % i: SLEEPY % {"d": d, "n": i} for i in range(6)})
    runner = subprocess.Popen([sys.executable, os.path.join(repo, "bin", "forge"), "test", "--jobs", jobs], cwd=repo, env=env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        end = time.time() + 60
        while time.time() < end and len(os.listdir(d)) < min(2, int(jobs)) and runner.poll() is None:
            time.sleep(0.05)
        if runner.poll() is None:
            runner.send_signal(signal.SIGINT)
        try:
            out, err = runner.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            sandbox.deliberate_kill("test_test_group")
            runner.kill()
            out, err = runner.communicate()
            err += " [the runner did not exit within 60 s of the signal]"
        return runner.returncode, sorted(os.listdir(d)), err
    finally:
        if runner.poll() is None:
            sandbox.deliberate_kill("test_test_group")
            runner.kill()
            runner.wait()
        for pipe in (runner.stdout, runner.stderr):
            if pipe:
                pipe.close()


if POSIX:
    rc1, started1, err1 = interrupted("1")
    rc2, started2, err2 = interrupted("2")
    eq("--jobs 1, SIGINT: the file that was running is the only one that started", len(started1), 1)
    eq("--jobs 2, SIGINT: only the 2 files that were running ever started", len(started2), 2)
    eq("--jobs 2, SIGINT: the exit code is the one of an interrupted --jobs 1 run", rc2, rc1)
    ok("--jobs 1, SIGINT: it was an interruption (non-zero exit)", rc1 != 0, repr((rc1, err1[-200:])))
    ok("--jobs 2, SIGINT: the interruption is named on stderr as with --jobs 1", ("KeyboardInterrupt" in err2) == ("KeyboardInterrupt" in err1),
       err2[-300:])
else:
    NOT_RUN.append('--jobs N and SIGINT to the runner: a Windows child gets no SIGINT (send_signal there is TerminateProcess)')

# ---- a failed run ends with the names of the failed files; a test's temp dir is never inside a checkout -------------------------
# Written first and run on master (a worktree of origin/master with this file copied in; the first FAILs it printed). An fwx fixer spent
# 42 minutes rerunning `forge test --jobs 4` six times because the gate keeps the last 40 lines and the FAIL lines scrolled out; 13 to 17
# tests failed falsely when TMPDIR sat inside a checkout (DTC-119):
#   FAIL: no group, a failed file: the last 12 lines name it and its FAIL line
#   FAIL: forge test fwx, a failed file: the last 12 lines name it and its FAIL line
#   FAIL: no group, TMPDIR inside a checkout: the test saw a temp dir outside it: exit code: got 1, want 0
#   FAIL: forge test fwx, TMPDIR inside a checkout: the test saw a temp dir outside it: exit code: got 1, want 0
# (the probe printed on master: FAIL: temp dir <checkout>/.scratch/tmp is inside a git checkout)
NOISY_BAD = ('import sys\nprint("FAIL: the broken case: got 1, want 2")\n'
             'for i in range(200):\n    print("noise line %d" % i)\nsys.exit(1)\n')
RUNS = (("no group", ("--jobs", "2"), {}, "test_%s.py"), ("forge test fwx", ("fwx", "--jobs", "2"), None, "tests/test_%s.py"))
for label, args, _, name in RUNS:
    top = label == "no group"
    files = {name % "noisy": NOISY_BAD, name % "fine": "pass\n"}
    repo = toy({} if top else files, top=files if top else None)
    out = forge(repo, *args).stdout.splitlines()
    ok("%s, a failed file: the last 12 lines name it and its FAIL line" % label,
       any("test_noisy.py" in l and "FAIL: the broken case" in l for l in out[-12:]) and "noise line 0" not in "\n".join(out[-12:]),
       "\n".join(out[-12:]))
    repo = toy({} if top else {name % "fine": "pass\n"}, top={name % "fine": "pass\n"} if top else None)
    ok("%s, a run with no failed file prints no failed-files block" % label, "Failed files" not in forge(repo, *args).stdout, label)
eq("no group, a failed file: the SUMMARY line is still the last", last(forge(toy({}, top={"test_noisy.py": NOISY_BAD}))),
   "SUMMARY: 0 passed, 0 warnings, 1 failures")

TMP_PROBE = ('import os, subprocess, sys, tempfile\n'
             'd = tempfile.gettempdir()\n'
             'if subprocess.run(["git", "-C", d, "rev-parse", "--is-inside-work-tree"], capture_output=True).returncode == 0:\n'
             '    print("FAIL: temp dir %s is inside a git checkout" % d)\n    sys.exit(1)\n'
             'with open(os.environ["PROBE_OUT"], "w") as f:\n    f.write(os.environ.get("TMPDIR", ""))\n')
for label, args, _, name in RUNS:
    top = label == "no group"
    repo = toy({} if top else {name % "probe": TMP_PROBE}, top={name % "probe": TMP_PROBE} if top else None)
    inside = os.path.join(repo, ".scratch", "tmp")  # a folder of the checkout, as an fwx agent's scratch TMPDIR is
    os.makedirs(inside)
    out_file = os.path.join(HOME, "probe-%s.txt" % label.replace(" ", "-"))
    r = forge(repo, *args, TMPDIR=inside, PROBE_OUT=out_file)
    eq("%s, TMPDIR inside a checkout: the test saw a temp dir outside it: exit code" % label, r.returncode, 0)
    seen = open(out_file).read() if os.path.isfile(out_file) else ""
    ok("%s, TMPDIR inside a checkout: the test's TMPDIR was a fresh folder under %s" % (label, SYSTMP), seen.startswith(SYSTMP + os.sep) and seen != inside, seen)
    ok("%s, TMPDIR inside a checkout: the private temp dir is removed after the run" % label, bool(seen) and not os.path.exists(seen), seen)
    with tempfile.TemporaryDirectory(dir=SYSTMP, prefix="forge-group-out-") as outside:  # a TMPDIR already outside any checkout is not touched
        r = forge(repo, *args, TMPDIR=outside, PROBE_OUT=out_file)
        eq("%s, TMPDIR outside a checkout: exit code" % label, r.returncode, 0)
        eq("%s, TMPDIR outside a checkout: left as it was" % label, open(out_file).read(), outside)

# ---- a file killed by a signal is run once more; a logic failure never is ----------------------------------------------------------
# A file that dies of SIGKILL (the OOM killer, a load spike) or prints that a grandchild did (`rc=-9`, `-SIGKILL`) says nothing about the
# code, and a false red cost a fix round of 20 to 60 minutes. It is run once more: green the second time is a PASS with a WARN line that
# names the file and says "passed on the second run"; red twice stays a FAIL (two runs, never a loop); an exit 1 with no such mark is
# never run again, so a real failure is not masked. Written first and run on the code that never retried (first FAILs it printed, both
# runners, the rest alike):
#   FAIL: no group, killed by SIGKILL on run 1, green on run 2: exit code: got 1, want 0
#   FAIL: no group, killed by SIGKILL on run 1, green on run 2: ran twice: got 1, want 2
#   FAIL: forge test fwx, prints rc=-9 and exits 1 on run 1, green on run 2: exit code: got 1, want 0
# Controls, each the code changed in one place, the suite run, the number of FAILs and the first one:
#   - every non-zero exit is retried (killed() returns a reason for any code not 0 or 77), 12:
#       FAIL: a failing file's output is contiguous: x is one block, right after its FAIL line: first lines at [3, 4, 5]
#   - the group ignores the second run's code (`code, out, again = self._once` -> `_c, _o, again = ...`), 9:
#       FAIL: forge test fwx, killed by SIGKILL on run 1, green on run 2: exit code: got 1, want 0
#   - the run with no group ignores the second run's code (`r = go()` -> `go()` in cli.py), 18:
#       FAIL: no group, killed by SIGKILL on run 1, green on run 2: exit code: got 1, want 0
#   - the group runs a third time (a second `_once` after the retry), 5:
#       FAIL: forge test fwx, killed by SIGKILL on run 1, green on run 2: ran twice: got 3, want 2
RETRY = ('import os, signal, sys\n'
         'log = %(log)r\n'
         'n = len(open(log).read().splitlines()) if os.path.exists(log) else 0\n'
         'open(log, "a").write("run\\n")\n'
         '%(body)s\n')
KILL = 'os.kill(os.getpid(), signal.SIGKILL)'
FAIL_RC9 = 'print("FAIL: the grandchild died: rc=-9"); sys.exit(1)'
FAIL_SIG = 'print("child returned -SIGKILL"); sys.exit(1)'
# The other ways the suites print a child's SIGKILL (seen in one run of test_walk under load, and in the 08/09 gate logs):
FAIL_RC9_SPACE = 'print("FAIL: ab guard: up armed: rc -9: "); sys.exit(1)'
FAIL_GOT9 = 'print("FAIL: arm-control functional plant: exit: got -9, want 0"); sys.exit(1)'
FAIL_EXIT9 = 'print("FAIL: test_new: git add -A (exit -9)"); sys.exit(1)'
FAIL_SIGNALS = 'print("subprocess.CalledProcessError: Command [git add -A] died with <Signals.SIGKILL: 9>."); sys.exit(1)'  # test_switch, one full run under load
FAIL_GOT = 'print("FAIL: D4 apply exits 0 with an ignore file that names PROJECT.md: got -9, want 0"); sys.exit(1)'  # test_migrate_gsd, a full fwx run
# A kill the test issued on purpose (test_wave_run's finish_run kills a hung run) prints DELIBERATE-KILL, and then a -9 in its FAIL line is the
# product's failure, not the system's: the file runs once and its FAIL line stays. The mark is ignored only in the text; a file that dies of a signal
# itself is still rerun.
DELIBERATE = 'print("DELIBERATE-KILL: finish_run killed the hung run"); print("FAIL: hang: the run was stopped by its limit -> exit -9, \'\'"); sys.exit(1)'
FAIL_TUPLE ='print("FAIL 4: an empty prompt: (-9, None, True, False), want (2, None, True, True)"); sys.exit(1)'  # test_run, same run
ASSERT = 'print("FAIL: the broken case"); sys.exit(1)'
for label, args, name in (("no group", ("--jobs", "1"), "test_%s.py"), ("no group, --jobs 2", ("--jobs", "2"), "test_%s.py"),
                          ("forge test fwx", ("fwx", "--jobs", "2"), "tests/test_%s.py")):
    top = label.startswith("no group")
    for tag, body, want_rc, want_runs, said in (
            ("killed by SIGKILL on run 1, green on run 2", "if n == 0:\n    %s" % KILL, 0, 2, "killed by SIGKILL"),
            ("prints rc=-9 and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_RC9, 0, 2, "rc=-9"),
            ("prints -SIGKILL and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_SIG, 0, 2, "-SIGKILL"),
            ("prints `rc` space `-9` and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_RC9_SPACE, 0, 2, "rc -9"),
            ("prints `exit: got -9` and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_GOT9, 0, 2, "got -9"),
            ("prints `(exit -9)` and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_EXIT9, 0, 2, "exit -9"),
            ("prints `died with <Signals.SIGKILL: 9>` and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_SIGNALS, 0, 2, "SIGKILL"),
            ("prints `got -9, want 0` and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_GOT, 0, 2, "got -9"),
            ("prints a `(-9, None` tuple and exits 1 on run 1, green on run 2", "if n == 0:\n    %s" % FAIL_TUPLE, 0, 2, "(-9, "),
            ("prints `rc` space `-90`, not a signal, and exits 1", 'print("FAIL: x: rc -90"); sys.exit(1)', 1, 1, None),
            ("prints `exit 9`, not a signal, and exits 1", 'print("FAIL: x: exit 9"); sys.exit(1)', 1, 1, None),
            ("killed by SIGKILL on both runs", KILL, 1, 2, None),
            ("prints rc=-9 and exits 1 on both runs", FAIL_RC9, 1, 2, None),
            ("a plain assertion failure", ASSERT, 1, 1, None),
            ("a deliberate kill quoted in its FAIL line (exit -9)", DELIBERATE, 1, 1, None),
            ("a deliberate kill quoted, and the file itself killed on run 1, green on run 2",
             'print("DELIBERATE-KILL: x")\nif n == 0:\n    %s' % KILL, 0, 2, "killed by SIGKILL"),
            ("exit 77 (NOT RUN) mentioning rc=-9", 'print("NOT RUN: saw rc=-9"); sys.exit(77)', 0 if top else 77, 1, None),
            ("a passing file", "pass", 0, 1, None)):
        if not POSIX and KILL in body:
            NOT_RUN.append("%s, %s: Windows has no SIGKILL" % (label, tag))
            continue
        log = os.path.join(HOME, "retry-%s.log" % re.sub(r"\W+", "-", label + tag))
        text = RETRY % {"log": log, "body": body}
        repo = toy({} if top else {name % "flaky": text}, top={name % "flaky": text} if top else None)
        r = forge(repo, *args)
        t = "%s, %s" % (label, tag)
        runs = len(open(log).read().splitlines()) if os.path.exists(log) else 0
        eq("%s: exit code" % t, r.returncode, want_rc)
        eq("%s: ran %s" % (t, "exactly once" if want_runs == 1 else "twice, never a third time" if want_rc else "twice"), runs, want_runs)
        warn = [l for l in r.stdout.splitlines() if l.startswith("WARN") and "test_flaky.py" in l]
        if said:
            ok("%s: a WARN line names the file, says it passed on the second run and what killed the first" % t,
               len(warn) == 1 and "passed on the second run" in warn[0] and said in warn[0], r.stdout)
            ok("%s: it is not counted as a failure" % t, ("0 failures" if top else "0 failed") in last(r), last(r))
        else:
            if "exit 77" not in tag:
                ok("%s: no WARN line for the file" % t, not warn, r.stdout)
            ok("%s: no passed-on-the-second-run note" % t, "passed on the second run" not in r.stdout, r.stdout)
        if want_rc == 1:
            ok("%s: a FAIL line names the file" % t, any(l.startswith("FAIL") and "test_flaky.py" in l for l in r.stdout.splitlines()), r.stdout)

# ---- one runner: what `forge test fwx` and `forge test` do to a child is the same --------------------------------------------------
# Written first and run on master, where forge/cli.py (the run with no group) and forge/testgroup.py (the group) each started the children
# themselves, and each had what the other lacked. The FAILs it printed (15 of 486 checks, the signal ones above included):
#   FAIL: no group: git ls-files is not aimed at the repository GIT_DIR names: exit code: got 1, want 0
#     (FAIL  test_decoy.py ... can't open file '<toy>/test_decoy.py': the list was the decoy repository's)
#   FAIL: no group: no GIT_* variable reaches a test file: exit code: got 1, want 0
#   FAIL: forge test fwx: every test file runs under ionice and nice 19: files under both: got [], want ['tests/test_p.py', 'tests/test_q.py']
#   FAIL: forge test fwx: a failing file's stdout and stderr are in the order they were printed: got ['B: stderr', 'A: stdout', 'C: stdout'], want ['A: stdout', 'B: stderr', 'C: stdout']
#   FAIL: forge/cli.py starts no test process of its own: the one runner is forge/testgroup.py: ['ThreadPoolExecutor']
# The no-group run already ran under nice and in the order printed, so those two checks pass on master for it: they are the control that
# the shims and the order probe see what they are meant to see.
GIT_PROBE = ('import os, sys\nbad = sorted(k for k in os.environ if k.startswith("GIT_"))\n'
             'if bad:\n    print("FAIL: GIT_* reached the test: %s" % bad)\n    sys.exit(1)\n')
decoy = toy({}, top={"test_decoy.py": BAD})
repo = toy({}, top={"test_ok.py": "pass\n"})
r = forge(repo, GIT_DIR=os.path.join(decoy, ".git"), GIT_INDEX_FILE=os.path.join(decoy, ".git", "index"))
eq("no group: git ls-files is not aimed at the repository GIT_DIR names: exit code", r.returncode, 0)
eq("no group: git ls-files is not aimed at the repository GIT_DIR names: summary", last(r), "SUMMARY: 1 passed, 0 warnings, 0 failures")
ok("no group: git ls-files is not aimed at the repository GIT_DIR names: the toy's own file ran, the decoy's did not",
   "PASS  test_ok.py" in r.stdout and "decoy" not in r.stdout, r.stdout + r.stderr)
repo = toy({}, top={"test_probe.py": GIT_PROBE})
r = forge(repo, GIT_DIR=os.path.join(decoy, ".git"), GIT_AUTHOR_NAME="someone")
eq("no group: no GIT_* variable reaches a test file: exit code", r.returncode, 0)
eq("no group: no GIT_* variable reaches a test file: summary", last(r), "SUMMARY: 1 passed, 0 warnings, 0 failures")
repo = toy({"tests/test_probe.py": GIT_PROBE})
r = forge(repo, "fwx", GIT_AUTHOR_NAME="someone")  # the group stripped them before; the control that the probe passes where it should
eq("forge test fwx: no GIT_* variable reaches a test file: exit code", r.returncode, 0)

# nice and ionice come from `nice` and `ionice` on PATH (never a preexec_fn: the children start from threads), so shims of both in front
# of PATH that note their call and run the rest prove it whatever priority this suite itself runs at (under nice 19 os.nice(0) proves nothing).
shims = sandbox.mkdtemp("forge-group-shim-")
calls = os.path.join(shims, "calls.log")
for prog, shift in (("nice", 2), ("ionice", 1)):  # `nice -n 19 CMD`, `ionice -c3 CMD`
    write(shims, prog, '#!/bin/sh\necho "%s $*" >> %s\nshift %d\nexec "$@"\n' % (prog, calls, shift))
    os.chmod(os.path.join(shims, prog), 0o755)
for label, args, name in (("forge test fwx", ("fwx", "--jobs", "2"), "tests/test_%s.py"), ("no group", ("--jobs", "2"), "test_%s.py")):
    top = label == "no group"
    files = {name % "p": "pass\n", name % "q": "pass\n"}
    repo = toy({} if top else files, top=files if top else None)
    if os.path.exists(calls):
        os.remove(calls)
    r = forge(repo, *args, PATH=shims + ":" + os.environ["PATH"])
    log = open(calls).read().splitlines() if os.path.exists(calls) else []
    under = [f for f in files if any(l.startswith("nice -n 19 ") and l.endswith(" " + f) for l in log)
             and any(l.startswith("ionice -c3 ") and l.endswith(" " + f) for l in log)]
    if POSIX:
        eq("%s: every test file runs under ionice and nice 19: files under both" % label, sorted(under), sorted(files))
    else:
        NOT_RUN.append("%s: every test file runs under ionice and nice 19: Windows lowers no priority (testgroup.low_argv)" % label)
    eq("%s: the shims did not change the result: exit code" % label, r.returncode, 0)

# A failing file's output keeps the order it was printed in: stdout is block-buffered into a pipe, so without `python -u` the traceback
# (stderr) lands before the lines that preceded it.
ORDER = 'import sys\nprint("A: stdout")\nsys.stderr.write("B: stderr\\n")\nprint("C: stdout")\nsys.exit(1)\n'
for label, args, name in (("forge test fwx", ("fwx",), "tests/test_%s.py"), ("no group", (), "test_%s.py")):
    top = label == "no group"
    repo = toy({} if top else {name % "order": ORDER}, top={name % "order": ORDER} if top else None)
    shown = [l.strip() for l in forge(repo, *args).stdout.splitlines() if l.strip()[:2] in ("A:", "B:", "C:")]
    eq("%s: a failing file's stdout and stderr are in the order they were printed" % label, shown, ["A: stdout", "B: stderr", "C: stdout"])

# The runner is one: forge/cli.py puts the lines of a run on the screen, it does not start a test process or keep a pool of its own.
with open(os.path.join(FORGE, "forge", "cli.py"), encoding="utf-8") as fh:
    cli_source = fh.read()
ok("forge/cli.py starts no test process of its own: the one runner is forge/testgroup.py",
   not [w for w in ("ThreadPoolExecutor", "subprocess.Popen", "start_new_session") if w in cli_source],
   repr([w for w in ("ThreadPoolExecutor", "subprocess.Popen", "start_new_session") if w in cli_source]))

# Ctrl-C (SIGINT to the process group) during parallel `forge test --jobs 2` must NOT retry interrupted files.
# Seen red before excluding STOP signals from killed() and passing a stopping event to run_one:
#   FAIL: no group, --jobs 2, SIGINT: interrupted file is NOT retried (runs once): got 2, want 1
#   FAIL: no group, --jobs 2, SIGINT: runner exits promptly (4.01s): took 4.01s
if POSIX:
    sigint_log = os.path.join(HOME, "retry-sigint.log")
    sigint_ready = os.path.join(HOME, "retry-sigint.ready")
    sigint_body = ('import os, time\n'
                   'open(%r, "a").write("run\\n")\n'
                   'open(%r, "w").write("1")\n'
                   'time.sleep(4)\n' % (sigint_log, sigint_ready))
    repo = toy({}, top={"test_slow.py": sigint_body})
    env = dict(os.environ, HOME=HOME)
    p = subprocess.Popen([sys.executable, os.path.join(repo, "bin", "forge"), "test", "--jobs", "2"],
                         cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and not os.path.exists(sigint_ready):
        time.sleep(0.05)
    t0 = time.monotonic()
    os.killpg(p.pid, signal.SIGINT)
    try:
        p.wait(timeout=4)
    except subprocess.TimeoutExpired:
        sandbox.deliberate_kill("test_test_group")
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
    dt = time.monotonic() - t0
    sigint_runs = len(open(sigint_log).read().splitlines()) if os.path.exists(sigint_log) else 0
    eq("no group, --jobs 2, SIGINT: interrupted file is NOT retried (runs once)", sigint_runs, 1)
    ok("no group, --jobs 2, SIGINT: runner exits promptly (%.2fs)" % dt, dt < 2.0, "took %.2fs" % dt)
else:
    NOT_RUN.append('no group, --jobs 2, SIGINT to the process group: Windows has no process-group signal (os.killpg)')

sandbox.cleanup(bool(fails))
if checks == 0:
    fails.append("FAIL: no check ran")
for line in fails:
    print(line)
for why in NOT_RUN:
    print("NOT RUN, NOT ARMED on this system:", why)
print("%d checks" % checks)
sys.exit(1 if fails else 0)
