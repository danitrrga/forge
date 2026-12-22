#!/usr/bin/env python3
"""The once-ever .claude/settings.local.json.bak that plasma writes beside a project's settings file is never an untracked, un-ignored
file in the project (apex verify refuses a dirty tree). Where the project's own git rules do not ignore it, plasma adds the line to
.git/info/exclude, for every project (a tracked .gitignore is never edited for a backup); where it cannot, no .bak is written
(the refusal path is shared with .codex/ and is covered there).
In-process, in a toy HOME and toy git repositories; nothing real is read or written.

Seen failing on the base (71f82ab3), "git status --porcelain" after the second write of the settings file:
  FAIL repo-owned: nothing untracked after the second write -- ['?? .claude/settings.local.json.bak']
  FAIL default project: ... -- ['?? .claude/settings.local.json.bak']
"""
import contextlib
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("settings-local-bak-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from plasma import lib  # noqa: E402

lib.SETTINGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures", "config", "plasma.json")
from plasma import skills  # noqa: E402

assert lib.HOME == HOME
APPLY = lib.Ctx(True, None, False)
failures, looked = [], [0]
n = [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:300])


def repo(**prof):
    n[0] += 1
    p = os.path.join(TOY, "p%d" % n[0])
    os.makedirs(os.path.join(p, ".claude"))
    sandbox.git(p, "init", "-q")
    with open(os.path.join(p, "README.md"), "w") as fh:
        fh.write("x\n")
    sandbox.git(p, "add", "README.md")
    sandbox.git(p, "commit", "-q", "-m", "init")
    return dict(project="toy%d" % n[0], project_path=p, permissions={"allow": ["Bash(true)"]}, **prof)


def write(prof, tool):
    with contextlib.redirect_stdout(io.StringIO()):
        prof["permissions"] = {"allow": ["Bash(%s)" % tool]}
        skills.write_settings_local(APPLY, prof, {}, [])


def untracked(prof):
    r = subprocess.run(["git", "-C", prof["project_path"], "status", "--porcelain", "--untracked-files=all"],
                       capture_output=True, text=True, env=dict(os.environ))
    return [l for l in r.stdout.splitlines() if "settings.local.json.bak" in l]


for label, extra in (("repo-owned (writes_tracked_files: false)", {"writes_tracked_files": False}), ("default project", {})):
    prof = repo(**extra)
    bak = os.path.join(prof["project_path"], ".claude", "settings.local.json.bak")
    write(prof, "one")
    write(prof, "two")  # the second write is the one that makes the .bak
    check("%s: the .bak was made (control: it exists)" % label, os.path.exists(bak))
    check("%s: nothing untracked after the second write" % label, not untracked(prof), untracked(prof))
    # the line goes to the clone's .git/info/exclude for every project: a tracked .gitignore is never edited for a backup
    check("%s: plasma wrote no tracked file" % label, not os.path.exists(os.path.join(prof["project_path"], ".gitignore")))

# (a) git cannot be made to ignore the .bak: the settings file is still written, no .bak is, nothing shows in git status
# (backup=keep_bak mutated back to backup=True: "no .bak" goes red). A non-UTF-8 .gitignore makes lib.ensure_ignored raise
# lib.Unreadable, an exclude path that is a directory makes it unwritable.
def bad_gitignore(p):
    with open(os.path.join(p, ".gitignore"), "wb") as fh:
        fh.write(b"\xff\xfe*.log\n")


def exclude_is_dir(p):
    ex = os.path.join(p, ".git", "info", "exclude")
    if os.path.exists(ex):
        os.remove(ex)
    os.makedirs(ex)


for label, spoil in (("non-UTF-8 .gitignore", bad_gitignore), ("exclude is a directory", exclude_is_dir)):
    prof = repo(writes_tracked_files=False)
    spoil(prof["project_path"])
    bak = os.path.join(prof["project_path"], ".claude", "settings.local.json.bak")
    write(prof, "one")
    try:
        write(prof, "two")
        raised = ""
    except Exception as e:  # noqa: BLE001
        raised = repr(e)
    check("%s: the second write does not raise" % label, not raised, raised)
    with open(os.path.join(prof["project_path"], ".claude", "settings.local.json"), encoding="utf-8") as fh:
        check("%s: the settings file is the second write" % label, "Bash(two)" in fh.read())
    check("%s: no .bak was made" % label, not os.path.exists(bak))
    check("%s: nothing untracked besides the spoiled file" % label, not untracked(prof), untracked(prof))

# (b) the line is claimed in owned.json under part "settings-local" (lib.may_write stubbed: this checkout may be a worktree)
lib.may_write = lambda: (True, "")
from plasma import owned  # noqa: E402
prof = repo(writes_tracked_files=False)
write(prof, "one")
write(prof, "two")
claims = [(f, c) for f, cs in owned.load()[0].items() for c in cs if c.get("part") == "settings-local" and c["kind"] == "item" and c["owner"] == prof["project"]]  # earlier toy projects' claims may be recorded too (Linux)
check("the line is claimed under part settings-local, owner the project", len(claims) == 1 and claims[0][1]["owner"] == prof["project"], claims)
excl = os.path.join(prof["project_path"], ".git", "info", "exclude")
check("the claimed line is in the exclude file", claims and claims[0][0].replace("\\", "/") == excl.replace("\\", "/") and
      claims[0][1]["at"][1] in open(excl, encoding="utf-8").read().splitlines(), claims)

print("looked at %d checks, %d failed" % (looked[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
