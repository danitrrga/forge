#!/usr/bin/env python3
"""`lib.write_text` (and `write_json` through it) refuses a write into the account's real stores unless this checkout is the installed one.

The stores are `.forge`, `forge`, `.claude`, `.claude.json`, `.gemini`, `.codex` and `.agents` under `sysutil.real_home()` (never the whole
home: the system temp folder lies inside it on Windows). The refusal is a PermissionError naming the path, raised when this checkout is a
linked worktree, or when the settings.json of the real home names another checkout, or cannot be read. A machine with no install yet
(no settings.json, no forge entry) lets a plain checkout write: its first apply is what installs. The guard does not go through
`lib.may_write`, which 32 suites stub (a stubbed `may_write` is how a worktree's test run once wrote into the real stores).

Everything runs in-process in a toy world: the "real home" (`sysutil.real_home`, patched) is a toy folder, `lib.ROOT` is a toy checkout
(plain, or a linked worktree whose `.git` is a file), and `lib.HOME` is a second toy folder.

Seen failing before the change (39 of 185 checks failed: every refusal case; the write goes through, nothing raises):
  FAIL worktree, nothing installed, .claude\\x.json: a PermissionError naming the path -- no PermissionError -- wrote the file
  FAIL another checkout installed, .claude.json: a PermissionError naming the path -- no PermissionError -- wrote the file
  FAIL settings.json unreadable, .forge\\state\\x.json: a PermissionError naming the path -- no PermissionError -- wrote the file
  FAIL worktree, may_write stubbed to (True, ''), .claude.json: a PermissionError naming the path -- no PermissionError -- wrote the file
  FAIL worktree, a link whose target is in .claude: refused -- None
  (the cases that must write -- installed checkout, toy HOME, the temp folder in the real home -- pass before and after)
Negative control: the same refusal cases run with the guard replaced by a no-op report themselves as failures (`negative_control`)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("storeguard-test-")
HOME = os.path.join(TOY, "home")  # lib.HOME: a toy HOME
REAL = os.path.join(TOY, "real")  # what sysutil.real_home() says
os.makedirs(HOME)
os.makedirs(REAL)
sandbox.set_home(HOME)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
sysutil.real_home = lambda: REAL


def checkout(name, worktree=False):
    root = os.path.join(TOY, name)
    os.makedirs(os.path.join(root, "bin"))
    with open(os.path.join(root, "bin", "forge"), "w") as fh:
        fh.write("#!/bin/sh\n")
    if worktree:
        with open(os.path.join(root, ".git"), "w") as fh:  # a linked worktree's .git is a file
            fh.write("gitdir: %s\n" % os.path.join(TOY, "elsewhere", ".git", "worktrees", name))
    else:
        os.makedirs(os.path.join(root, ".git"))
    return os.path.realpath(root)


MAIN, OTHER, WT = checkout("main"), checkout("other"), checkout("wt", worktree=True)
SETTINGS = os.path.join(REAL, ".claude", "settings.json")
STORES = (".forge", "forge", ".claude", ".claude.json", ".gemini", ".codex", ".agents")
TARGETS = [os.path.join(REAL, ".forge", "state", "x.json"), os.path.join(REAL, "forge", "config", "x.json"),
           os.path.join(REAL, ".claude", "x.json"), os.path.join(REAL, ".claude.json"),
           os.path.join(REAL, ".gemini", "x.json"), os.path.join(REAL, ".codex", "x.json"),
           os.path.join(REAL, ".agents", "skills", "x.json")]
OUTSIDE = [os.path.join(REAL, "AppData", "Local", "Temp", "x.json"),  # the system temp folder of a Windows profile
           os.path.join(REAL, "work", ".claude", "x.json"),  # a `.claude` that is not the home's own
           os.path.join(REAL, ".claude.json.bak", "x.json"), os.path.join(REAL, "forge-notes", "x.json"),
           os.path.join(HOME, ".claude", "x.json"), os.path.join(HOME, ".claude.json"), os.path.join(HOME, "forge", "x.json")]  # the toy HOME

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def install(*roots):
    if os.path.lexists(SETTINGS):
        os.remove(SETTINGS)
    if roots:
        sandbox.installed_settings(REAL, *roots)


def settings_raw(text):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS, "w") as fh:
        fh.write(text)


def attempt(path, how="text"):
    """None when the write went through (the file is removed again), else the exception it raised."""
    try:
        if how == "text":
            lib.write_text(path, "{}\n")
        else:
            lib.write_json(path, {"a": 1})
    except Exception as e:  # noqa: BLE001 -- the kind is what is checked
        return e
    os.remove(os.path.realpath(path))
    return None


def refuses(label, root, targets=TARGETS, how="text"):
    lib.ROOT = root
    for t in targets:
        e = attempt(t, how)
        rel = os.path.relpath(t, REAL)
        check("%s, %s: a PermissionError naming the path" % (label, rel),
              isinstance(e, PermissionError) and os.path.realpath(t) in str(e), repr(e) if e else "no PermissionError -- wrote the file")
        check("%s, %s: nothing written" % (label, rel), not os.path.exists(t) and not os.path.exists(t + ".bak"), "file exists")


def writes(label, root, targets):
    lib.ROOT = root
    for t in targets:
        e = attempt(t)
        check("%s, %s: written" % (label, os.path.relpath(t, TOY)), e is None, repr(e))


def refusal_cases():
    install()
    refuses("worktree, nothing installed", WT)
    install(WT)
    refuses("worktree that is the installed one", WT)
    install(MAIN)
    refuses("worktree beside an installed checkout", WT)
    refuses("worktree, write_json", WT, TARGETS[:3], how="json")
    install(OTHER)
    refuses("another checkout installed", MAIN)
    install(MAIN, OTHER)
    refuses("two checkouts installed (which one is unknown)", MAIN, TARGETS[:2])
    settings_raw("{not json")
    refuses("settings.json unreadable", MAIN, TARGETS[:2])
    install(MAIN)
    # may_write stubbed, as 32 suites do: the guard must not consult it
    real = lib.may_write
    lib.may_write = lambda: (True, "")
    try:
        refuses("worktree, may_write stubbed to (True, '')", WT, TARGETS[2:4])
    finally:
        lib.may_write = real
    if sysutil.can_symlink():  # a link outside the stores that lands in one: write_text replaces the link's target
        link = os.path.join(TOY, "link.json")
        os.makedirs(os.path.join(REAL, ".claude"), exist_ok=True)
        with open(TARGETS[2], "w") as fh:
            fh.write("{}\n")
        sysutil.symlink(TARGETS[2], link)
        lib.ROOT = WT
        e = attempt(link)
        check("worktree, a link whose target is in .claude: refused", isinstance(e, PermissionError), repr(e))
        os.remove(link)
        if os.path.lexists(TARGETS[2]):
            os.remove(TARGETS[2])
    install()


def run_world():
    refusal_cases()
    # What must keep writing.
    install(MAIN)
    writes("installed checkout", MAIN, TARGETS)
    install()
    writes("no install yet, plain checkout", MAIN, TARGETS[:3])
    for label, root in (("worktree", WT), ("plain checkout, another installed", MAIN)):
        install(OTHER)
        writes(label + ", outside the stores and the toy HOME", root, OUTSIDE)
    install(WT)
    writes("worktree is the installed one: the temp folder and the toy HOME", WT, OUTSIDE)
    install(OTHER)
    writes("toy HOME's own stores when the checkout is a worktree", WT, [os.path.join(HOME, ".claude", "settings.json"),
                                                                       os.path.join(HOME, ".forge", "x.json")])
    # the files the stores hold are still found by name: a refusal says which store
    install()
    lib.ROOT = WT
    e = attempt(TARGETS[0])
    check("the message says why", isinstance(e, PermissionError) and "worktree" in str(e), repr(e))


def negative_control():
    """The refusal cases against a guard that does nothing must fail: the suite can tell."""
    global failures
    kept, failures = failures, []
    original = getattr(lib, "check_store_write", None)
    if original is None:  # before the change there is no guard to replace: every refusal case already fails
        refusal_cases()
        got = len(failures)
    else:
        lib.check_store_write = lambda path: None
        try:
            refusal_cases()
        finally:
            lib.check_store_write = original
        got = len(failures)
    failures = kept
    check("negative control: a no-op guard fails the refusal cases (%d did)" % got, got > 0)


run_world()
negative_control()

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d checks, %d failed" % (n_checks[0], len(failures)))
if failures:
    sys.exit(1)
