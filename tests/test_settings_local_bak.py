#!/usr/bin/env python3
"""The once-ever .claude/settings.local.json.bak that forge writes beside a project's settings file is never an untracked, un-ignored
file in the project (fwx verify refuses a dirty tree). Where the project's own git rules do not ignore it, forge adds the line to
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
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forge import lib  # noqa: E402

lib.SETTINGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures", "config", "forge.json")
from forge import skills  # noqa: E402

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
    check("%s: forge wrote no tracked file" % label, not os.path.exists(os.path.join(prof["project_path"], ".gitignore")))

print("looked at %d checks, %d failed" % (looked[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
