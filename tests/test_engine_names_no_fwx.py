#!/usr/bin/env python3
"""The engine holds no fwx code path (14.3, criterion C4): the plan's own measure, run over the tracked files, prints nothing:

    git grep -n -e plugins/fwx -e 'import fwx' -e 'from fwx' -e fwx.core -- forge bin scripts

Plain script: prints its FAILs and exits 1 on any. Needs git; outside a git checkout it prints NOT RUN, NOT ARMED and exits 0.
Seen red on 1659d363 (4 hits, the first a comment and three `from forge import fwxignore`, which `import fwx` matches as a substring):
  FAIL the C4 grep printed 4 line(s): forge/fwxignore.py:16: (plugins/fwx/skills/execute/SKILL.md); ... | forge/plugins.py:509: from forge import fwxignore, owned ...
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

MEASURE = ["grep", "-n", "-e", "plugins/fwx", "-e", "import fwx", "-e", "from fwx", "-e", "fwx.core", "--", "forge", "bin", "scripts"]
failures = []


def hits(root):
    """(the lines the measure prints, how many tracked files it looked at) in the git repository `root`."""
    res = subprocess.run(["git", "-C", root] + MEASURE, env=dict(os.environ, **sandbox.GIT_ENV), capture_output=True, text=True)  # exit 1 is "no match"
    if res.returncode not in (0, 1):
        failures.append("FAIL git grep exited %d: %s" % (res.returncode, res.stderr.strip()))
    out = res.stdout
    looked = sandbox.git(root, "ls-files", "--", "forge", "bin", "scripts").split()
    return [x for x in out.splitlines() if x.strip()], len(looked)


top = sandbox.mkdtemp("c4-")
toy = os.path.join(top, "toy")
os.makedirs(os.path.join(toy, "forge"))
sandbox.git(toy, "init", "-q")
for name, line in (("a.py", "# see plugins/fwx/skills\n"), ("b.py", "import fwx\n"), ("c.py", "from fwx import x\n"), ("d.py", "x = fwx.core\n")):
    with open(os.path.join(toy, "forge", name), "w", encoding="utf-8") as f:
        f.write(line)
sandbox.git(toy, "add", "-A")
found, looked = hits(toy)
if looked != 4 or len(found) != 4:
    failures.append("FAIL control: the measure over a toy repository with one line of each pattern printed %d line(s) over %d file(s), want 4 over 4: %s" % (len(found), looked, found))

if not os.path.isdir(os.path.join(sandbox.FORGE, ".git")) and not os.path.isfile(os.path.join(sandbox.FORGE, ".git")):
    print("NOT RUN, NOT ARMED: %s is not a git checkout, so the C4 grep has nothing to read" % sandbox.FORGE)
else:
    found, looked = hits(sandbox.FORGE)
    if looked == 0:
        failures.append("FAIL the C4 grep looked at 0 tracked files under forge, bin and scripts")
    if found:
        failures.append("FAIL the C4 grep printed %d line(s): %s" % (len(found), " | ".join(found)))

for f in failures:
    print(f)
print("%d failed" % len(failures))
sys.exit(1 if failures else 0)
