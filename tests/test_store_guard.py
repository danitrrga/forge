#!/usr/bin/env python3
"""`lib.check_store_write` and the writers that call it: a write into the account's real stores is refused unless this checkout is the installed one.

The stores are `.forge`, `forge`, `.claude`, `.claude.json`, `.gemini`, `.codex`, `.agents`, `.default-python-packages` and `.config/mise`
under `sysutil.real_home()`, plus the places WRITE_ENV names (MISE_CONFIG_DIR, XDG_CONFIG_HOME, the packages file, CODEX_HOME) when they lie
under the home and HOME is the account's own (a toy HOME's run names toy places); never the whole home (the temp folder lies inside it
on Windows). The refusal is a
PermissionError naming the path, raised when this checkout is a linked worktree, or when the real home's settings.json names another
checkout, two, or cannot be read. A machine with no install yet lets a plain checkout write: its first apply is what installs. The guard
does not go through `lib.may_write`, which 32 suites stub (a stubbed `may_write` is how a worktree's test run once wrote into the real
stores). It guards write_text (write_json through it), chmod, symlink, unlink, replace_symlink, skillpins.write and stack_io's two file
writers; a link is checked by its own place, never its target.

Everything runs in-process in a toy world: the "real home" (`sysutil.real_home`, patched) is a toy folder, `lib.ROOT` is a toy checkout
(plain, or a linked worktree whose `.git` is a file), and `lib.HOME` is a second toy folder.

Seen failing before the change (round 0: write_text only; 39 of 185 checks failed, the write went through and nothing raised):
  FAIL worktree, nothing installed, .claude\\x.json: a PermissionError naming the path -- no PermissionError -- wrote the file
  FAIL worktree, may_write stubbed to (True, ''), .claude.json: a PermissionError naming the path -- no PermissionError -- wrote the file
Round 1 (review of PR 447): each writer below was unguarded, each case fails with the guard off, and `negative_control` proves it by
running every refusal case with a no-op guard and requiring a failure from each family (listed in NEEDED), the "nothing written" checks
and the `.bak` check included: the written file stays on disk until after its assertion, so a missing guard cannot pass them."""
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
for _var in ("MISE_CONFIG_DIR", "XDG_CONFIG_HOME", "MISE_PYTHON_DEFAULT_PACKAGES_FILE", "CODEX_HOME"):
    os.environ.pop(_var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, skillpins, stack_io, sysutil  # noqa: E402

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
           os.path.join(REAL, ".agents", "skills", "x.json"),
           os.path.join(REAL, ".config", "mise", "config.toml"), os.path.join(REAL, ".default-python-packages")]
OUTSIDE = [os.path.join(REAL, "AppData", "Local", "Temp", "x.json"),  # the system temp folder of a Windows profile
           os.path.join(REAL, "work", ".claude", "x.json"),  # a `.claude` that is not the home's own
           os.path.join(REAL, ".claude.json-old", "x.json"), os.path.join(REAL, "forge-notes", "x.json"),
           os.path.join(REAL, ".config", "other", "x.json"),
           os.path.join(HOME, ".claude", "x.json"), os.path.join(HOME, ".claude.json"), os.path.join(HOME, "forge", "x.json")]  # the toy HOME
# One failure label of each of these must come out of a run with a no-op guard (negative_control).
NEEDED = ("a PermissionError naming the path", "nothing written", ".bak", "..", "relative path", "link inside .claude",
          "symlink()", "unlink()", "replace_symlink()", "chmod()", "skillpins.write", "stack_io.put_file", "stack_io.take_group",
          "mise", "default-python-packages", "CODEX_HOME")

failures, n_checks, not_run = [], [0], []


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def install(*roots):
    _drop(SETTINGS)
    lib._installed_cache.clear()  # two rewrites inside one timestamp tick and of one size would not be seen: a test's own business
    if roots:
        sandbox.installed_settings(REAL, *roots)


def settings_raw(text):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS, "w") as fh:
        fh.write(text)


def _drop(path):
    if os.path.lexists(path):
        os.remove(path)


def put(path, text="old\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def read(path):
    with open(path) as fh:
        return fh.read()


def attempt(path, how="text", **kw):
    """None when the write went through, else the exception it raised. The file stays: the caller asserts on it, then cleans up."""
    try:
        if how == "text":
            lib.write_text(path, "new\n", **kw)
        else:
            lib.write_json(path, {"a": 1}, **kw)
    except Exception as e:  # noqa: BLE001 -- the kind is what is checked
        return e
    return None


def clean(path):
    for p in (path, path + ".bak"):
        if os.path.isfile(os.path.realpath(p)):
            os.remove(os.path.realpath(p))
        _drop(p)


def refused(label, e, path):
    check("%s: a PermissionError naming the path" % label,
          isinstance(e, PermissionError) and os.path.abspath(path) in str(e), repr(e) if e else "no PermissionError -- wrote the file")


def refuses(label, root, targets=TARGETS, how="text", existing=False, **kw):
    """Each target refused; with `existing` the file is there first and must keep its old text, with no .bak beside it."""
    lib.ROOT = root
    for t in targets:
        rel = os.path.relpath(t, REAL)
        if existing:
            put(t)
        try:
            e = attempt(t, how, **kw)
            refused("%s, %s" % (label, rel), e, t)
            if existing:
                check("%s, %s: nothing written (the old text is kept)" % (label, rel), os.path.exists(t) and read(t) == "old\n",
                      read(t) if os.path.exists(t) else "file gone")
                check("%s, %s: no .bak made" % (label, rel), not os.path.exists(t + ".bak"), "a .bak exists")
            else:
                check("%s, %s: nothing written" % (label, rel), not os.path.exists(t), "the file exists")
        finally:
            clean(t)


def writes(label, root, targets):
    lib.ROOT = root
    for t in targets:
        try:
            e = attempt(t)
            check("%s, %s: written" % (label, os.path.relpath(t, TOY)), e is None and os.path.exists(t) and read(t) == "new\n", repr(e))
        finally:
            clean(t)


def can_link(why):
    if sysutil.can_symlink():
        return True
    if why not in not_run:
        not_run.append(why)
        print("NOT RUN, NOT ARMED: %s (this system refuses symbolic links; Windows: turn on Developer Mode)" % why)
    return False


def writer_cases():
    """Every function that changes a file or a link, from a worktree, into a store: refused, and nothing changed."""
    lib.ROOT = WT
    install(MAIN)
    store = os.path.join(REAL, ".claude", "skills")
    outside = os.path.join(TOY, "outside")
    os.makedirs(outside, exist_ok=True)
    # chmod
    f = os.path.join(store, "mode.json")
    put(f)
    e = None
    try:
        lib.chmod(f, 0o600)
    except Exception as ex:  # noqa: BLE001
        e = ex
    refused("chmod() on a file in .claude", e, f)
    clean(f)
    # skillpins.write: a file written, a file taken away
    dest = os.path.join(store, "pinned")
    try:
        e = None
        try:
            skillpins.write(dest, {"a.md": b"x"}, {}, {})
        except Exception as ex:  # noqa: BLE001
            e = ex
        refused("skillpins.write, a new file in .claude/skills", e, os.path.join(dest, "a.md"))
        check("skillpins.write, a new file: nothing written", not os.path.exists(os.path.join(dest, "a.md")), "the file exists")
        put(os.path.join(dest, "old.md"), "keep\n")
        e = None
        try:
            skillpins.write(dest, {}, {"old.md": b"keep\n"}, {})
        except Exception as ex:  # noqa: BLE001
            e = ex
        refused("skillpins.write, a file taken away from .claude/skills", e, os.path.join(dest, "old.md"))
        check("skillpins.write, a file taken away: it is still there", os.path.exists(os.path.join(dest, "old.md")), "file gone")
    finally:
        clean(os.path.join(dest, "a.md"))
        clean(os.path.join(dest, "old.md"))
    # stack_io: put_file and the removal in take_group (the stack is ~/forge)
    src = os.path.join(outside, "src.md")
    put(src, "up\n")
    dst = os.path.join(REAL, "forge", "skills", "g", "a.md")
    try:
        e = None
        try:
            stack_io.put_file(src, dst)
        except Exception as ex:  # noqa: BLE001
            e = ex
        refused("stack_io.put_file into ~/forge", e, dst)
        check("stack_io.put_file into ~/forge: nothing written", not os.path.exists(dst), "the file exists")
        put(dst, "up\n")
        e = None
        try:
            stack_io.take_group("g", {}, {"a.md": stack_io.sha_file(dst)}, os.path.join(REAL, "forge"), lambda line: None, True)
        except Exception as ex:  # noqa: BLE001
            e = ex
        refused("stack_io.take_group removing a file of ~/forge", e, dst)
        check("stack_io.take_group removing a file of ~/forge: the file is still there", os.path.exists(dst), "file gone")
    finally:
        clean(dst)
    # links: symlink() and unlink() and replace_symlink() act on the link's own place
    if can_link("symlink(), unlink() and replace_symlink() cases"):
        aim = os.path.join(outside, "aim")
        put(aim, "aim\n")
        new = os.path.join(store, "new-link")
        e = None
        try:
            lib.symlink(aim, new)
        except Exception as ex:  # noqa: BLE001
            e = ex
        refused("symlink() a new link in .claude/skills", e, new)
        check("symlink() a new link in .claude/skills: nothing written", not os.path.lexists(new), "the link exists")
        _drop(new)
        old = os.path.join(store, "old-link")
        os.makedirs(store, exist_ok=True)
        sysutil.symlink(aim, old)
        try:
            e = None
            try:
                lib.unlink(old)
            except Exception as ex:  # noqa: BLE001
                e = ex
            refused("unlink() a link in .claude/skills", e, old)
            check("unlink() a link in .claude/skills: it is still there", os.path.lexists(old), "link gone")
            other = os.path.join(outside, "other")
            put(other, "other\n")
            e = None
            try:
                lib.replace_symlink(other, old)
            except Exception as ex:  # noqa: BLE001
                e = ex
            refused("replace_symlink() a link in .claude/skills", e, old)
            check("replace_symlink() a link in .claude/skills: still the old target",
                  os.path.lexists(old) and os.path.realpath(old) == os.path.realpath(aim), os.path.realpath(old))
            check("replace_symlink() a link in .claude/skills: no temp link left",
                  not [n for n in os.listdir(store) if ".tmp." in n], os.listdir(store))
        finally:
            _drop(old)
        # the other way round: a link outside that points INTO a store is the link's own business, never its target's
        inside = os.path.join(REAL, ".claude", "target.json")
        put(inside, "t\n")
        mine = os.path.join(outside, "points-in")
        try:
            lib.symlink(inside, mine)
            check("symlink() outside, aimed into .claude: allowed (the link's place is checked, not its target)", os.path.lexists(mine))
            lib.unlink(mine)
            check("unlink() outside, aimed into .claude: allowed, and the target is kept",
                  not os.path.lexists(mine) and os.path.exists(inside), "")
        except PermissionError as ex:
            check("symlink()/unlink() of a link outside, aimed into .claude: allowed", False, ex)
        finally:
            _drop(mine)
            _drop(inside)


def link_cases():
    """A link inside a store that points out, and a link outside that lands in a store, for write_text."""
    if not can_link("write_text through a link inside .claude (G1)"):
        return
    outside = os.path.join(TOY, "outside-dir")
    os.makedirs(outside, exist_ok=True)
    folder = os.path.join(REAL, ".claude", "linked-dir")
    one = os.path.join(REAL, ".claude", "linked-file.json")
    try:
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        sysutil.symlink(outside, folder)
        sysutil.symlink(os.path.join(outside, "f.json"), one)
        install(MAIN)
        refuses("a link inside .claude pointing out (a folder), write in a worktree", WT, [os.path.join(folder, "x.json")])
        check("link inside .claude pointing out (a folder): the outside folder is untouched", not os.listdir(outside), os.listdir(outside))
        refuses("a link inside .claude pointing out (a file), write in a worktree", WT, [one])
        check("link inside .claude pointing out (a file): the outside target is untouched", not os.path.exists(os.path.join(outside, "f.json")))
        writes("link inside .claude pointing out, the installed checkout", MAIN, [os.path.join(folder, "x.json")])
    finally:
        _drop(folder)
        _drop(one)
    landing = os.path.join(TOY, "lands-in-claude")
    try:
        sysutil.symlink(os.path.join(REAL, ".claude"), landing)
        refuses("a link outside landing in .claude, write in a worktree", WT, [os.path.join(landing, "x.json")])
    finally:
        _drop(landing)


def spelling_cases():
    install(MAIN)
    refuses("a `..` spelling", WT, [os.path.join(REAL, "work", "..", ".claude", "x.json"),
                                    os.path.join(REAL, ".forge", "state", "..", "..", ".claude.json")])
    here = os.getcwd()
    os.makedirs(os.path.join(REAL, "work"), exist_ok=True)
    os.chdir(os.path.join(REAL, "work"))
    try:
        lib.ROOT = WT
        for rel in (os.path.join("..", ".claude", "x.json"), os.path.join("..", ".claude.json")):
            e = attempt(rel)
            check("relative path %s: a PermissionError naming the path" % rel,
                  isinstance(e, PermissionError) and os.path.abspath(rel) in str(e), repr(e) if e else "no PermissionError -- wrote the file")
            check("relative path %s: nothing written" % rel, not os.path.exists(rel), "the file exists")
            clean(os.path.abspath(rel))
    finally:
        os.chdir(here)
    if sys.platform in ("win32", "darwin"):  # these file systems read `.CLAUDE` as `.claude`
        os.makedirs(os.path.join(REAL, ".claude"), exist_ok=True)
        refuses("an upper-case `.CLAUDE` spelling", WT, [os.path.join(REAL, ".CLAUDE", "x.json"), os.path.join(REAL, ".Claude.JSON")])
        lib.ROOT = MAIN.swapcase()  # the installed checkout, spelled in another case: the same place
        e = attempt(TARGETS[2])
        check("the installed checkout spelled in another case: written", e is None, repr(e))
        clean(TARGETS[2])
    else:
        print("NOT RUN, NOT ARMED: the upper-case `.CLAUDE` cases (this file system tells `.CLAUDE` from `.claude`)")


def environment_cases():
    """The places the environment names count when HOME is the account's own; a toy HOME's run names toy places, which are no stores."""
    saved = {v: os.environ.get(v) for v in lib.WRITE_ENV}
    toy_home = lib.HOME
    try:
        install(MAIN)
        lib.HOME = REAL  # the account's own HOME: its environment names real places
        for var, value, rel in (("CODEX_HOME", os.path.join(REAL, "elsewhere", "codex"), os.path.join("elsewhere", "codex", "hooks.json")),
                                ("MISE_CONFIG_DIR", os.path.join(REAL, "mise-here"), os.path.join("mise-here", "config.toml")),
                                ("XDG_CONFIG_HOME", os.path.join(REAL, "xdg"), os.path.join("xdg", "mise", "config.toml")),
                                ("MISE_PYTHON_DEFAULT_PACKAGES_FILE", os.path.join(REAL, "pkgs.txt"), "pkgs.txt")):
            os.environ[var] = value
            target = os.path.join(REAL, rel)
            refuses("%s=%s under the home" % (var, os.path.relpath(value, REAL)), WT, [target])
            writes("%s under the home, the installed checkout" % var, MAIN, [target])
            os.environ.pop(var)
        os.environ["CODEX_HOME"] = os.path.join(TOY, "systemp", "codex")  # outside the home: not a store of this account
        writes("CODEX_HOME outside the home, a worktree", WT, [os.path.join(TOY, "systemp", "codex", "hooks.json")])
        lib.HOME = toy_home  # a toy HOME: the same variable names a toy world's place
        os.environ["CODEX_HOME"] = os.path.join(REAL, "elsewhere", "codex")
        writes("CODEX_HOME under the real home but HOME a toy one, a worktree", WT, [os.path.join(REAL, "elsewhere", "codex", "hooks.json")])
    finally:
        lib.HOME = toy_home
        for v, val in saved.items():
            if val is None:
                os.environ.pop(v, None)
            else:
                os.environ[v] = val


def cost_cases():
    """The roots are worked out once per process and home, and settings.json is read again only when it changed."""
    install(MAIN)
    a = lib._store_roots(REAL)
    check("the store roots are computed once", lib._store_roots(REAL) is a, "recomputed")
    other = os.path.join(TOY, "real2")
    os.makedirs(other, exist_ok=True)
    b = lib._store_roots(other)
    check("another real home has its own roots", b is not a and b != a, "same roots")
    check("and switching back gives the first home's roots", lib._store_roots(REAL) == a, "wrong roots")
    calls, real = [0], lib.installed_root
    lib.installed_root = lambda *args, **kw: (calls.__setitem__(0, calls[0] + 1), real(*args, **kw))[1]
    try:
        lib.ROOT = MAIN
        for t in TARGETS[:3]:
            e = attempt(t)
            check("installed checkout writes through the cache, %s" % os.path.relpath(t, REAL), e is None, repr(e))
            clean(t)
        check("settings.json is read once for three writes (%d)" % calls[0], calls[0] == 1, calls[0])
        sandbox.installed_settings(REAL, OTHER)  # another checkout, a longer path: a new size, so a new stamp
        e = attempt(TARGETS[2])
        clean(TARGETS[2])
        check("a changed settings.json is read again (naming another checkout: refused)", isinstance(e, PermissionError) and calls[0] == 2,
              (repr(e), calls[0]))
    finally:
        lib.installed_root = real


def refusal_cases():
    install()
    refuses("worktree, nothing installed", WT)
    install(WT)
    refuses("worktree that is the installed one", WT)
    install(MAIN)
    refuses("worktree beside an installed checkout", WT)
    refuses("worktree, write_json", WT, TARGETS[:3], how="json")
    refuses("worktree, backup=True on an existing file", WT, TARGETS[2:4], existing=True, backup=True)
    refuses("worktree, an existing file", WT, TARGETS[:3], existing=True)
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
    spelling_cases()
    link_cases()
    writer_cases()
    environment_cases()
    install()


def run_world():
    check("the stores the plan names are guarded", set(STORES) <= set(lib.REAL_STORES), lib.REAL_STORES)
    refusal_cases()
    cost_cases()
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
    # a refusal says which kind of checkout it is
    install()
    lib.ROOT = WT
    t = TARGETS[0]
    e = attempt(t)
    check("the message says why", isinstance(e, PermissionError) and "worktree" in str(e), repr(e))
    clean(t)


def negative_control():
    """The refusal cases against a guard that does nothing must fail, and each family of them: the suite can tell."""
    global failures
    kept, failures = failures, []
    original = lib.check_store_write
    lib.check_store_write = lambda path, link=False: None
    try:
        refusal_cases()
    finally:
        lib.check_store_write = original
    got, failures = failures, kept
    check("negative control: a no-op guard fails the refusal cases (%d did)" % len(got), len(got) > 0)
    for needed in NEEDED:
        if needed in ("symlink()", "unlink()", "replace_symlink()") and not sysutil.can_symlink():
            continue
        if needed == "link inside .claude" and not sysutil.can_symlink():
            continue
        check("negative control: a no-op guard fails a `%s` check" % needed, any(needed in line for line in got),
              "no failure carries it; failures: %s" % [line[:60] for line in got[:5]])


run_world()
negative_control()

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d checks, %d failed%s" % (n_checks[0], len(failures), "; NOT RUN: %s" % "; ".join(not_run) if not_run else ""))
if failures:
    sys.exit(1)
