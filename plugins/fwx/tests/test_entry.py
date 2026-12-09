#!/usr/bin/env python3
"""fwx on Windows from any shell: the `fwx.cmd` entry, the fwx commands that replace POSIX pipelines, and the shell a
check runs in (Git's bash, never the WSL launcher, with MSYS_NO_PATHCONV=1 so an argument such as `/c/x` reaches the program as
written).

Seen red on Windows 11 before the change:
  FAIL: bin/fwx.cmd exists
  FAIL: a check's argument /c/x reaches the program as written: got 'C:/x', want '/c/x'
  FAIL: with only Git's cmd folder on PATH the check shell is Git's bash: got '/bin/sh'
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import state, sysutil  # noqa: E402
from fwx.core import verify  # noqa: E402

WINDOWS = os.name == "nt"
s = helpers.Suite()

# ---- the entry -------------------------------------------------------------------------------------------------------
cmd = os.path.join(helpers.ROOT, "bin", "fwx.cmd")
s.ok("bin/fwx.cmd exists", os.path.isfile(cmd))
if os.path.isfile(cmd):
    text = open(cmd, "rb").read()
    s.ok("fwx.cmd is CRLF throughout (cmd.exe misreads a label in an LF batch file)",
         b"\r\n" in text and b"\n" not in text.replace(b"\r\n", b""))
    t = text.decode("ascii")
    s.ok("fwx.cmd runs the fwx script beside it (%~dp0fwx) with python, else py -3", "%~dp0fwx" in t and "python" in t and "py -3" in t)
    if WINDOWS:
        r = subprocess.run(["cmd", "/d", "/c", cmd, "--help"], capture_output=True, text=True)
        s.eq("fwx.cmd --help through cmd.exe: exit code (stderr %r)" % r.stderr[-200:], r.returncode, 0)
        s.ok("fwx.cmd --help prints the usage", r.stdout.startswith("usage: fwx"), r.stdout[:120])
        r = subprocess.run(["cmd", "/d", "/c", cmd, "nosuch-object"], capture_output=True, text=True)
        s.ok("fwx.cmd passes fwx's exit code through (an unknown object: not 0)", r.returncode != 0, "rc %d" % r.returncode)
    else:
        print("NOT RUN, NOT ARMED: fwx.cmd through cmd.exe: not Windows")

# ---- bin/fwx finds a Python by itself ---------------------------------------------------------------------------------
# Seen red on the head `#!/usr/bin/env python3` (sh bin/fwx --help with only `python` on PATH):
#   FAIL: bin/fwx with python only: exit 127, `/usr/bin/env: 'python3': No such file or directory`
sh = shutil.which("sh")
entry = os.path.join(helpers.ROOT, "bin", "fwx")


def run_entry(path_dir, *args):
    return subprocess.run([sh, entry] + list(args), capture_output=True, text=True, env=helpers.clean_env(PATH=path_dir))


if not sh:
    helpers.not_run_case("sh bin/fwx", "no sh on PATH")
else:
    def bin_with(name, code):
        d = helpers.mkdtemp("fwx-entry-")
        path = helpers.git_tools(d)
        helpers.stub(d, name, code)
        return d, path
    real = "import subprocess, sys\nsys.exit(subprocess.call([%r] + [a for a in sys.argv[1:] if a != '-3']))\n" % sys.executable
    for name in ("python", "py"):
        r = run_entry(bin_with(name, real)[1], "--help")
        s.ok("bin/fwx with only `%s` on PATH: exit 0 and the usage (rc %d, stderr %r)" % (name, r.returncode, r.stderr[-200:]),
             r.returncode == 0 and r.stdout.startswith("usage: fwx"), r.stdout[:80])
    # control: the Store's `python` is a stub that runs nothing (exit 9009); it is skipped, the next candidate runs
    d, path = bin_with("python3", "import sys\nsys.exit(9009)\n")
    helpers.stub(d, "python", real)
    r = run_entry(path, "--help")
    s.ok("bin/fwx skips a python3 that runs nothing (exit 9009) and runs the next candidate (rc %d, stderr %r)" % (r.returncode, r.stderr[-200:]),
         r.returncode == 0 and r.stdout.startswith("usage: fwx"), r.stdout[:80])
    r = run_entry(helpers.git_tools(helpers.mkdtemp("fwx-entry-")), "--help")
    s.ok("bin/fwx with no Python on PATH: non-zero, one line naming python.org/downloads (rc %d, stderr %r)" % (r.returncode, r.stderr),
         r.returncode != 0 and len((r.stdout + r.stderr).strip().splitlines()) == 1
         and "https://www.python.org/downloads/" in r.stdout + r.stderr)
r = subprocess.run([sys.executable, entry, "--help"], capture_output=True, text=True)
s.ok("python bin/fwx --help still works: the file stays a Python script", r.returncode == 0 and r.stdout.startswith("usage: fwx"), r.stderr[-200:])

# ---- the two fwx commands that replace them --------------------------------------------------------------------------
repo = os.path.realpath(helpers.toy_repo({"README": "toy\n", "notes.txt": "keep out\n"}))
phase = os.path.join(repo, ".fwx", "milestones", "v1", "phases", "01-a")
os.makedirs(os.path.join(phase, "demo"))
for kind, detail in (("stage", "discussing"), ("round", "r1"), ("stage", "planning"), ("stage", "executing go"), ("stage", "reviewing")):
    state.append_audit(phase, kind, detail, sha="abc1234")
helpers.write(phase, "context.md", "# c\n")
helpers.write(phase, "demo/page.html", "<p>x</p>\n")
helpers.write(phase, "run.log", "noise\n")
helpers.write(phase, ".hidden.md", "x\n")
r = helpers.fwx(repo, "audit", phase, "--kind", "stage", "--last", "3")
s.eq("fwx audit --kind stage --last 3: exit code (stderr %r)" % r.stderr[-200:], r.returncode, 0)
s.eq("fwx audit prints the last 3 stage rows, oldest first, as TSV under the header",
     [l.split("\t")[3] for l in r.stdout.splitlines()[1:]], ["planning", "executing go", "reviewing"])
r = helpers.fwx(repo, "audit", os.path.join(repo, "nope"))
s.ok("fwx audit of a folder with no audit.tsv: exit 1 naming it", r.returncode == 1 and "audit.tsv" in r.stderr, r.stderr[-200:])

helpers.write(repo, "notes.txt", "changed\n")
# A file staged for another commit stays staged and out of this one. Red before `commit --only` (run on 41a752c): the commit also
# held notes.txt, "FAIL: fwx docs commit adds the .md and .tsv files and the demo/ pages of .fwx/, nothing else".
helpers.git(repo, "add", "notes.txt")
# A walk's run folder (ui-walk/) holds app text written by agents: no Markdown of it is committed. Red before docs_files skipped it:
#   FAIL: fwx docs commit adds the .md and .tsv files and the demo/ pages of .fwx/, nothing else (the list held .../ui-walk/1-1/findings-T1-breaker.md and 2 more)
for rel in ("findings-T1-breaker.md", "earlier/findings-T1-breaker.md", "T1-breaker-scratch/notes.md", "downloads/export.md"):
    helpers.write(repo, ".fwx/milestones/v1/phases/01-a/ui-walk/1-1/" + rel, "app text\n")
WHO = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
       "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "commit.gpgsign", "GIT_CONFIG_VALUE_0": "false"}
r = helpers.fwx(repo, "docs", "commit", "-m", "docs: a phase", env=WHO)
s.eq("fwx docs commit: exit code (stderr %r)" % r.stderr[-300:], r.returncode, 0)
files = helpers.git(repo, "show", "--name-only", "--format=", "HEAD").split()
s.eq("fwx docs commit adds the .md and .tsv files and the demo/ pages of .fwx/, nothing else",
     sorted(files), [".fwx/milestones/v1/phases/01-a/audit.tsv", ".fwx/milestones/v1/phases/01-a/context.md",
                     ".fwx/milestones/v1/phases/01-a/demo/page.html"])
s.eq("fwx docs commit: the message", helpers.git(repo, "log", "-1", "--format=%s").strip(), "docs: a phase")
s.ok("fwx docs commit leaves another changed file uncommitted, and still staged", "M  notes.txt" in helpers.git(repo, "status", "--porcelain"),
     helpers.git(repo, "status", "--porcelain"))
r = helpers.fwx(repo, "docs", "commit", "-m", "again", env=WHO)
s.ok("fwx docs commit with nothing new: exit 0, says so, no commit", r.returncode == 0 and "nothing" in r.stdout
     and helpers.git(repo, "log", "-1", "--format=%s").strip() == "docs: a phase", r.stdout + r.stderr)

# ---- the shell of a check --------------------------------------------------------------------------------------------
py = sys.executable.replace("\\", "/")
res = verify.run_check('"%s" -c "import sys; print(sys.argv[1])" /c/x' % py, repo)
s.eq("a check's argument /c/x reaches the program as written", res["output"].strip(), "/c/x")
if WINDOWS:
    git_exe = shutil.which("git")
    git_cmd = os.path.dirname(git_exe) if git_exe else None
    for d in [os.path.dirname(git_exe)] if git_exe else []:
        for up in (d, os.path.dirname(d), os.path.dirname(os.path.dirname(d))):
            if os.path.isfile(os.path.join(up, "cmd", "git.exe")):
                git_cmd = os.path.join(up, "cmd")
    old = os.environ["PATH"]
    os.environ["PATH"] = os.pathsep.join([git_cmd, os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")])
    try:
        got = sysutil.posix_shell() if hasattr(sysutil, "posix_shell") else verify._shell()
    finally:
        os.environ["PATH"] = old
    s.ok("with only Git's cmd folder on PATH the check shell is Git's bash", got.lower().endswith("bash.exe")
         and "system32" not in got.lower() and "windowsapps" not in got.lower(), "got %r" % got)
else:
    print("NOT RUN, NOT ARMED: the WSL launcher on PATH: not Windows")

helpers.cleanup()
s.done()
