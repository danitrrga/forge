#!/usr/bin/env python3
"""scripts/dev/posix_calls.py: a raw POSIX call outside forge/sysutil.py and plugins/fwx/lib/fwx/sysutil.py is refused unless the
baseline (scripts/dev/posix_baseline.txt, today's sites, which may only shrink) lists it.

Toy repos check each kind is found and its portable twin is not, that the two modules and the test files are exempt, that a site
beyond the baseline fails naming its file and line, that a baseline larger than the tree fails (it only shrinks), and that a tree
with nothing to look at fails. The real tree must pass with its baseline (and fail without it, naming forge/lib.py and fwx's sites).

Seen red before the script existed: every case `FileNotFoundError` / exit 2 (`can't open file ... posix_calls.py`). With the
script and an empty baseline, the real tree:
  FAIL the real tree passes with its baseline: exit 1
  forge/lib.py:6: fcntl: import fcntl
  plugins/fwx/lib/fwx/core/verify.py:34: fcntl: import fcntl
  ...
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sandbox  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "dev", "posix_calls.py")
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

FAILS = []
LOOKED = [0]


def check(cond, msg, out=""):
    LOOKED[0] += 1
    if not cond:
        FAILS.append(msg)
        print("FAIL " + msg)
        if out:
            print("  " + out.strip().replace("\n", "\n  "))


def env():
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(GIT_ENV)
    return e


def toy(files, baseline=None):
    d = sandbox.mkdtemp("posix-calls-")
    for rel, text in files.items():
        p = os.path.join(d, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", newline="") as f:
            f.write(text)
    subprocess.run(["git", "init", "-q"], cwd=d, env=env(), check=True)
    subprocess.run(["git", "add", "-A"], cwd=d, env=env(), check=True)
    bl = os.path.join(d, "baseline.txt")
    with open(bl, "w", newline="") as f:
        f.write(baseline or "")
    return d, bl


def run(root, baseline):
    r = subprocess.run([sys.executable, SCRIPT, "--all", "--root", root, "--baseline", baseline],
                       capture_output=True, text=True, env=env())
    return r.returncode, r.stdout + r.stderr


# (kind, a line the lint must find, its portable twin it must not)
KINDS = [
    ("fcntl", "import fcntl\n", "import msvcrt\n"),
    ("fcntl", "from fcntl import flock\n", "from os import path\n"),
    ("pwd", "import pwd\n", "import getpass\n"),
    ("killpg", "os.killpg(pid, sig)\n", "proc.kill()\n"),
    ("kill0", "os.kill(int(pid), 0)\n", "os.kill(pid, signal.SIGTERM)\n"),
    ("proc", "open('/proc/%d/stat' % pid)\n", "open(path, 'rb')\n"),
    ("sighup", "signal.signal(signal.SIGHUP, stop)\n", "signal.signal(signal.SIGTERM, stop)\n"),
    ("sigkill", "os.kill(p, signal.SIGKILL)\n", "p.kill()\n"),
    ("symlink", "os.symlink(a, b)\n", "sysutil.symlink(a, b)\n"),
    ("textwrite", "with open(path, \"w\") as f:\n", "with open(path, \"w\", newline=\"\") as f:\n"),
    ("textwrite", "open(log, 'a', encoding='utf-8')\n", "open(log, 'ab')\n"),
    ("textwrite", "pathlib.Path(p).write_text(s)\n", "pathlib.Path(p).write_bytes(b)\n"),
    # the gaps the review of 10.2 found
    ("textwrite", "f = os.fdopen(fd, \"w\")\n", "f = os.fdopen(fd, \"wb\")\n"),
    ("textwrite", "with open(\n        path,\n        \"w\") as f:\n", "with open(\n        path,\n        \"w\",\n        newline=\"\") as f:\n"),
    ("textwrite", "open(p, \"w\")  # newline= is not given\n", "open(p, \"w\", newline=\"\")  # LF on every system\n"),
    ("textwrite", "open(p, \"w\", newline=None)\n", "open(p, \"w\", newline='\\n')\n"),
    ("fchmod", "os.fchmod(f.fileno(), 0o600)\n", "sysutil.make_private(p)\n"),
    ("chmod600", "os.chmod(p, 0o600)\n", "os.chmod(p, 0o755)\n"),
    ("chmod600", "lib.chmod(path, 0o600)\n", "lib.chmod(path, 0o644)\n"),
    ("termios", "import termios\n", "import shutil\n"),
    ("termios", "import tty, termios\n", "import string\n"),
    # path checks in forge/ go through sysutil (the council's review of 10.4: commonpath and startswith compared case-blind paths
    # as strings)
    ("pathcmp", "common = os.path.commonpath((a, b))\n", "inside = sysutil.is_inside(a, b)\n"),
    ("pathcmp", "ok = p.startswith(root + os.sep)\n", "ok = sysutil.is_inside(p, root)\n"),
]


def t_pathcmp_scope():
    """pathcmp looks at forge/ only, the engine whose path checks go through sysutil: a hook keeps its own (part 3's guard)."""
    d, bl = toy({"forge/x.py": "x = 1\n", "hooks/h.py": "ok = p.startswith(root + os.sep)\n"})
    try:
        code, out = run(d, bl)
        check(code == 0, "pathcmp leaves hooks/ alone", out)
    finally:
        sandbox.rmtree(d)


def t_kinds():
    for kind, bad, good in KINDS:
        d, bl = toy({"forge/x.py": "x = 1\n" + bad})
        try:
            code, out = run(d, bl)
            check(code == 1 and ("forge/x.py:2: %s:" % kind) in out, "the lint finds %s in %r" % (kind, bad), out)
        finally:
            sandbox.rmtree(d)
        d, bl = toy({"forge/x.py": "x = 1\n" + good})
        try:
            code, out = run(d, bl)
            check(code == 0, "the lint passes the portable %r" % good, out)
        finally:
            sandbox.rmtree(d)


def t_exempt():
    bad = "import fcntl\nimport pwd\nos.symlink(a, b)\nopen(p, 'w')\n"
    d, bl = toy({"forge/sysutil.py": bad, "plugins/fwx/lib/fwx/sysutil.py": bad, "tests/test_x.py": bad,
                 "plugins/fwx/tests/test_y.py": bad, "hooks/test_z.py": bad, "forge/ok.py": "x = 1\n"})
    try:
        code, out = run(d, bl)
        check(code == 0, "the two sysutil modules and the test files are exempt", out)
    finally:
        sandbox.rmtree(d)


def t_shebang():
    d, bl = toy({"bin/tool": "#!/usr/bin/env python3\nimport fcntl\n", "bin/run.sh": "#!/bin/sh\necho /proc/1\n"})
    try:
        code, out = run(d, bl)
        check(code == 1 and "bin/tool:2: fcntl:" in out and "bin/run.sh" not in out,
              "a Python file without .py is read by its shebang, a shell script is not", out)
    finally:
        sandbox.rmtree(d)


def t_baseline():
    files = {"forge/new.py": "import fcntl\nx = 1\n", "forge/other.py": "y = 2\n"}
    d, bl = toy(files, "forge/new.py fcntl 1\n")
    try:
        code, out = run(d, bl)
        check(code == 0, "a site the baseline lists passes", out)
        with open(os.path.join(d, "forge", "new.py"), "a", newline="") as f:
            f.write("import fcntl as again\n")
        code, out = run(d, bl)
        check(code == 1 and "forge/new.py:3: fcntl:" in out, "a planted `import fcntl` beyond the baseline fails naming file and line",
              out)
        with open(os.path.join(d, "forge", "other.py"), "a", newline="") as f:
            f.write("import pwd\n")
        code, out = run(d, bl)
        check(code == 1 and "forge/other.py:2: pwd:" in out, "a new kind in a file the baseline does not list fails", out)
    finally:
        sandbox.rmtree(d)
    d, bl = toy({"forge/new.py": "x = 1\n"}, "forge/new.py fcntl 1\n")
    try:
        code, out = run(d, bl)
        check(code == 1 and "forge/new.py fcntl" in out and "lower" in out,
              "a baseline line with more sites than the tree fails: the baseline only shrinks", out)
    finally:
        sandbox.rmtree(d)


def t_nothing():
    d, bl = toy({"README.md": "x\n"})
    try:
        code, out = run(d, bl)
        check(code == 1 and "0 files" in out, "a tree with no Python file to look at fails", out)
    finally:
        sandbox.rmtree(d)


def t_real_tree():
    if not os.path.isdir(os.path.join(ROOT, ".git")) and not os.path.isfile(os.path.join(ROOT, ".git")):
        check(False, "the real tree is a git checkout (the lint lists tracked files)")
        return
    code, out = run(ROOT, os.path.join(ROOT, "scripts", "dev", "posix_baseline.txt"))
    check(code == 0, "the real tree passes with its baseline: exit %d" % code, out)
    empty = sandbox.mkdtemp("posix-calls-bl-")
    try:
        bl = os.path.join(empty, "none.txt")
        open(bl, "w").close()
        code, out = run(ROOT, bl)
        check(code == 1 and "forge/lib.py:" in out and "plugins/fwx/lib/fwx/" in out,
              "the real tree without a baseline fails naming forge/lib.py and fwx's sites", out[:2000])
    finally:
        sandbox.rmtree(empty)


def main():
    for t in (t_kinds, t_pathcmp_scope, t_exempt, t_shebang, t_baseline, t_nothing, t_real_tree):
        try:
            t()
        except Exception as e:
            check(False, "%s raised %s: %s" % (t.__name__, type(e).__name__, e))
    sandbox.cleanup()
    print("%d checks, %d FAIL" % (LOOKED[0], len(FAILS)))
    return 1 if FAILS or LOOKED[0] < 20 else 0


if __name__ == "__main__":
    sys.exit(main())
