#!/usr/bin/env python3
"""Every absolute path plasma writes into a Claude Code deny rule is in the one form Claude Code honours on this system, and the
Windows credential stores are in SECRET_DENY's Windows rendering only.

1. plasma/sync.py plasma_deny (the Edit and Write rules on the checkout's entries) and plasma/hooks.py secret_deny share
   sysutil.rule_path's form: `//srv/...` on POSIX, `//c/...` on Windows. Never `/c/...` (the MSYS form) nor `/C:\\...`
   (`"/%s" % path` on a Windows path): measured on this Windows machine with Claude Code 2.1.335, both refuse nothing
   (docs/harness-facts.md).
2. secret_deny(root, windows=True) ends with hooks.WINDOWS_STORES (the GitHub CLI's and Vercel's stores under %APPDATA%), and
   secret_deny(root, windows=False) has none of them, so the Linux list and the dry-run comparison stay as they were.

Red before (native Windows, plasma/sync.py writing "%s(/%s/%s%s)" % (tool, root, entry, tail)):
  FAIL plasma_deny on this system: a rule in a form that refuses nothing = ['Edit(/C:\\Users\\...\\plasma/.github/**)', ...]
Red on the mutation that adds WINDOWS_STORES on every platform:
  FAIL the Linux rendering names no Windows store = ['Read(~/AppData/Roaming/GitHub CLI/hosts.yml)',
       'Read(~/AppData/Roaming/com.vercel.cli/**)'], want []
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("deny-paths-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, sysutil  # noqa: E402

lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import hooks, sync  # noqa: E402

failures, looked = [], [0]
# A rule body that refuses nothing: `/c/...` or `/C:...` (either slash after the colon), any drive letter.
VOID = re.compile(r"^\w+\(/(?:[A-Za-z]/|[A-Za-z]:)")


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def body(rule):
    return rule[rule.index("(") + 1:-1]


def plasma_deny_case():
    project = os.path.join(TOY, "a project")
    os.makedirs(project)
    rules, err, _ = sync.plasma_deny("some-project", {"project_path": project})
    want("plasma_deny error", err, None)
    looked[0] += 1
    if not rules:
        failures.append("plasma_deny returned no rule for a project beside a checkout that tracks files")
        return
    want("plasma_deny on this system: a rule in a form that refuses nothing", [r for r in rules if VOID.match(r)][:3], [])
    homes = [sysutil.rule_path(os.path.realpath(p)) for p in (lib.ROOT, lib.STACK, lib.MACHINE)]
    want("plasma_deny on this system: a rule not under the engine's, the stack's or the machine folder's rule path %s" % homes,
         [r for r in rules if not any(body(r) == h + "/**" for h in homes)][:3], [])
    want("plasma_deny on this system: one rule for each of the three homes", len(rules), 3)
    if sysutil.WINDOWS:
        want("plasma_deny on Windows: a rule with a backslash or a drive colon",
             [r for r in rules if "\\" in r or ":" in body(r)][:3], [])


def secret_deny_case():
    for label, root, windows in (("Linux", "/srv/a/plasma", False), ("Windows", "C:\\work\\a\\plasma", True)):
        got = hooks.secret_deny(root, windows=windows)
        want("%s rendering: a rule in a form that refuses nothing" % label, [r for r in got if VOID.match(r)], [])
        stores = [r for r in got if r in hooks.WINDOWS_STORES]
        if windows:
            want("the Windows rendering ends with the Windows stores", got[-len(hooks.WINDOWS_STORES):], hooks.WINDOWS_STORES)
            want("the Windows rendering is the Linux one's rules, then the stores",
                 got[2:-len(hooks.WINDOWS_STORES)], hooks.secret_deny("/srv/a/plasma", windows=False)[2:])
        else:
            want("the Linux rendering names no Windows store", stores, [])
    want("the Windows stores are the GitHub CLI's and Vercel's under %APPDATA%", hooks.WINDOWS_STORES,
         ["Read(~/AppData/Roaming/GitHub CLI/hosts.yml)", "Read(~/AppData/Roaming/com.vercel.cli/**)"])
    want("SECRET_DENY is this system's rendering", hooks.SECRET_DENY,
         hooks.secret_deny(hooks.ROOT, windows=sysutil.WINDOWS, stack=lib.home_paths(lib.STACK), machine=lib.home_paths(lib.MACHINE)))
    # control: the formula plasma/sync.py used is void on Windows and the pattern catches it
    want("control: the old formula on a Windows root is caught", bool(VOID.match("Edit(/%s/%s)" % ("C:\\work\\plasma", "x"))), True)
    want("control: the MSYS form is caught", bool(VOID.match("Read(/c/work/plasma/x)")), True)
    want("control: the honoured forms are not caught", [bool(VOID.match(r)) for r in ("Read(//c/work/x)", "Read(//srv/x)")],
         [False, False])


def main():
    plasma_deny_case()
    secret_deny_case()


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_deny_paths: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
