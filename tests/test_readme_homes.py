#!/usr/bin/env python3
"""README.md names the two homes the way lib names them: the engine is cloned and pulled at `~/.plasma/engine` (lib.world_dir's shape),
never in the stack's folder (lib.STACK: config/ and skills/), and a skill goes in the stack's skills/, not in the checkout.

Seen failing on the README before the change (the quickstart cloned into the stack):
  FAIL README clones the engine into the stack: 'git clone https://github.com/<owner>/plasma <the stack>' (and 'cd <the stack>' ...)
and, once the stack's folder is <HOME>/stack:
  FAIL lib names other homes than the README's: <HOME>/plasma, <HOME>/.plasma
Negative control: the same judge over the old quickstart text fails it, and so does a `cd` into the stack under its new name; over the new one passes.
After 14.5/T3 the README has no clone line (the installer clones): a README that names neither a clone nor ~/.plasma/engine is refused as looking at nothing.
Reads README.md only."""
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from plasma import lib  # noqa: E402

ENGINE = re.compile(r"(?:~/\.plasma/engine|%USERPROFILE%\\\.plasma\\engine)$")


def judge(text):
    """The failures of a README text: a clone, a cd (or a cd and pull) into the engine outside ~/.plasma/engine, a skill path in the checkout."""
    bad = []
    clones = re.findall(r"^git clone \S+ (\S+)\s*$", text, re.M)
    if not clones and "~/.plasma/engine" not in text:  # the installer clones now (14.5): the README names where, no clone line of its own
        bad.append("no `git clone` line and no ~/.plasma/engine: looked at nothing")
    bad += ["README clones the engine into %s, not ~/.plasma/engine" % c for c in clones if not ENGINE.search(c) and "<" not in c]
    bad += ["README says `%s` for the engine" % m for m in re.findall(r"^cd (~/(?:plasma|stack)|%USERPROFILE%\\(?:plasma|stack))\s*(?:&&.*)?$", text, re.M)]
    if re.search(r"Put yours in `skills/", text):
        bad.append("README puts the skills inside the checkout")
    if "~/plasma" in text:
        bad.append("README names ~/plasma instead of ~/stack")
    return bad


OLD_STACK = "~/plasma"  # where the old quickstart put the stack
OLD = ("git clone https://github.com/example/plasma %s\ncd %s\npython3 bin/plasma init\n"
       "cd %s && git pull\nPut yours in `skills/<name>/SKILL.md` inside the checkout\n") % ((OLD_STACK,) * 3)
failures = []
if len(judge("git clone https://github.com/example/plasma ~/.plasma/engine\ncd ~/stack\n")) != 1:
    failures.append("control: the judge did not refuse a cd into the stack")
if judge("The installer runs once.\n") != ["no `git clone` line and no ~/.plasma/engine: looked at nothing"]:
    failures.append("control: the judge did not refuse a README that names no engine home")
if judge("It clones the engine into `~/.plasma/engine`.\n") != []:
    failures.append("control: the judge refused a README that names the engine's home and has no clone line")
if len(judge(OLD)) != 5:
    failures.append("control: the judge did not fail the old text five ways -- %s" % judge(OLD))
with open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "README.md"), encoding="utf-8") as fh:  # an argument: another README
    bad = judge(fh.read())
if bad:
    failures.append("README: %s" % bad)
if len(sys.argv) <= 1:
    with open(os.path.join(os.path.dirname(HERE), "docs", "assets", "src", "transcript.json"), encoding="utf-8") as fh:
        tr = fh.read()
    if "~/plasma" in tr:
        failures.append("transcript.json still names ~/plasma")
    if "core.hooksPath githooks" in tr:
        failures.append("transcript.json still has relative core.hooksPath githooks")
if lib.STACK != os.path.join(lib.HOME, "stack") or lib.MACHINE != os.path.join(lib.HOME, ".plasma"):
    failures.append("lib names other homes than the README's ~/stack and ~/.plasma: %s, %s" % (lib.STACK, lib.MACHINE))

for f in failures:
    print("FAIL", f)
print("test_readme_homes: %d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
