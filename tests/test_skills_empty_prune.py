#!/usr/bin/env python3
"""`plasma skills --apply` prunes the links it made when skills/ becomes empty (issue 478).

Seen failing on the code that returned at "skills/ holds no skill" before the prune:
  "the link of the removed skill is gone after the empty run -- link left: .../.claude/skills/hello"
Control: with the skill present the link is made (the check is armed by that precondition)."""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import sandbox  # noqa: E402

top = sandbox.mkdtemp("skills-empty-prune-")
home, root = os.path.join(top, "home"), os.path.join(top, "plasma")
stack = sandbox.stack_of(home)
os.makedirs(os.path.join(stack, "config", "projects"))
sandbox.set_home(home)
sandbox.mini_root(root, os.path.join("scripts", "sync", "relink_skills.py"), stack=stack)
from plasma import lib, sysutil  # noqa: E402

failures = []


def check(label, ok, detail=""):
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:700])


if not sysutil.can_symlink():
    print("NOT RUN, NOT ARMED: this system makes no symlink")
    sys.exit(77)

with open(lib.SETTINGS, "w") as fh:
    json.dump({"integrations": {"codex": False}}, fh)
src = os.path.join(stack, "skills")
os.makedirs(os.path.join(src, "hello"))
with open(os.path.join(src, "hello", "SKILL.md"), "w") as fh:
    fh.write("---\nname: hello\ndescription: a toy\n---\nhi\n")
link = os.path.join(home, ".claude", "skills", "hello")
env = sandbox.bare_env(home, top)


def run():
    r = subprocess.run([sys.executable, os.path.join(root, "scripts", "sync", "relink_skills.py"), "--apply"], cwd=top, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    return r.returncode, r.stdout


code, out = run()
check("precondition: the skill is linked", os.path.islink(link), (code, out))
shutil.rmtree(os.path.join(src, "hello"))
code, out = run()
check("the link of the removed skill is gone after the empty run", not os.path.lexists(link), "link left: %s | %s" % (link, out))
check("the empty run exits 0 and says it pruned", code == 0 and "1 pruned" in out, (code, out))
sandbox.cleanup(bool(failures))
print("%d failure(s)" % len(failures) if failures else "ok")
sys.exit(1 if failures else 0)
