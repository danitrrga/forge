#!/usr/bin/env python3
"""A project's .claude/settings.local.json, which plasma generates (resolved secrets and all), is never an untracked, un-ignored file
in the project: where git does not already ignore it, plasma adds the line to the clone's .git/info/exclude before writing, for every
project (a tracked .gitignore is never edited for it), as it does for .agents/ and .codex/ (#485: `?? .claude/` in the installed checkout).
In-process, in a toy HOME and toy git repositories; nothing real is read or written.

Seen failing on the base (6e3f5053), "git status --porcelain" after the first write of the settings file:
  FAIL default project: settings.local.json is not untracked -- ['?? .claude/settings.local.json']
  FAIL repo-owned (writes_tracked_files: false): settings.local.json is not untracked -- ['?? .claude/settings.local.json']
"""
import contextlib
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("settings-local-ignored-test-")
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
failures, looked, n = [], [0], [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:300])


def repo(**prof):
    n[0] += 1
    p = os.path.join(TOY, "p%d" % n[0])
    os.makedirs(p)
    sandbox.git(p, "init", "-q")
    with open(os.path.join(p, "README.md"), "w") as fh:
        fh.write("x\n")
    sandbox.git(p, "add", "README.md")
    sandbox.git(p, "commit", "-q", "-m", "init")
    return dict(project="toy%d" % n[0], project_path=p, permissions={"allow": ["Bash(true)"]}, **prof)


def status(prof):
    r = subprocess.run(["git", "-C", prof["project_path"], "status", "--porcelain", "--untracked-files=all"],
                       capture_output=True, text=True, env=dict(os.environ))
    return r.stdout.splitlines()


for label, extra in (("default project", {}), ("repo-owned (writes_tracked_files: false)", {"writes_tracked_files": False})):
    prof = repo(**extra)
    with contextlib.redirect_stdout(io.StringIO()):
        skills.write_settings_local(APPLY, prof, {}, [])
    check("%s: the file was written (control: it exists)" % label, os.path.exists(os.path.join(prof["project_path"], ".claude", "settings.local.json")))
    check("%s: settings.local.json is not untracked" % label, not [l for l in status(prof) if "settings.local.json" in l], status(prof))
    check("%s: plasma wrote no tracked file" % label, not os.path.exists(os.path.join(prof["project_path"], ".gitignore")))

print("looked at %d checks, %d failed" % (looked[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
