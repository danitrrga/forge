#!/usr/bin/env python3
"""The engine holds no apex code path (14.3, criterion C4): the plan's own measure, run over the tracked files, prints nothing:

    git grep -n -e plugins/apex -e 'import apex' -e 'from apex' -e apex.core -- plasma bin scripts

Plain script: prints its FAILs and exits 1 on any. Needs git; outside a git checkout it prints NOT RUN, NOT ARMED and exits 0.
Seen red on 1659d363 (4 hits, the first a comment and three `from plasma import apexignore`, which `import apex` matches as a substring):
  FAIL the C4 grep printed 4 line(s): plasma/apexignore.py:16: (plugins/apex/skills/execute/SKILL.md); ... | plasma/plugins.py:509: from plasma import apexignore, owned ...
Negative control: the same measure over a toy repository that holds one line of each pattern names all four, so an empty answer is not a
grep that cannot match (and the control counts the files it looked at: looking at none is a failure).
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import sandbox  # noqa: E402

MEASURE = ["grep", "-n", "-e", "plugins/apex", "-e", "import apex", "-e", "from apex", "-e", "apex.core", "--", "plasma", "bin", "scripts"]
failures = []


def hits(root):
    """(the lines the measure prints, how many tracked files it looked at) in the git repository `root`."""
    res = subprocess.run(["git", "-C", root] + MEASURE, env=dict(os.environ, **sandbox.GIT_ENV), capture_output=True, text=True)  # exit 1 is "no match"
    if res.returncode not in (0, 1):
        failures.append("FAIL git grep exited %d: %s" % (res.returncode, res.stderr.strip()))
    out = res.stdout
    looked = sandbox.git(root, "ls-files", "--", "plasma", "bin", "scripts").split()
    return [x for x in out.splitlines() if x.strip()], len(looked)


top = sandbox.mkdtemp("c4-")
toy = os.path.join(top, "toy")
os.makedirs(os.path.join(toy, "plasma"))
sandbox.git(toy, "init", "-q")
for name, line in (("a.py", "# see plugins/apex/skills\n"), ("b.py", "import apex\n"), ("c.py", "from apex import x\n"), ("d.py", "x = apex.core\n")):
    with open(os.path.join(toy, "plasma", name), "w", encoding="utf-8") as f:
        f.write(line)
sandbox.git(toy, "add", "-A")
found, looked = hits(toy)
if looked != 4 or len(found) != 4:
    failures.append("FAIL control: the measure over a toy repository with one line of each pattern printed %d line(s) over %d file(s), want 4 over 4: %s" % (len(found), looked, found))

if not os.path.isdir(os.path.join(sandbox.PLASMA, ".git")) and not os.path.isfile(os.path.join(sandbox.PLASMA, ".git")):
    print("NOT RUN, NOT ARMED: %s is not a git checkout, so the C4 grep has nothing to read" % sandbox.PLASMA)
else:
    found, looked = hits(sandbox.PLASMA)
    if looked == 0:
        failures.append("FAIL the C4 grep looked at 0 tracked files under plasma, bin and scripts")
    if found:
        failures.append("FAIL the C4 grep printed %d line(s): %s" % (len(found), " | ".join(found)))

for f in failures:
    print(f)
print("%d failed" % len(failures))
sys.exit(1 if failures else 0)
