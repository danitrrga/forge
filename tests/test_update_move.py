#!/usr/bin/env python3
"""How `plasma update` moves a repository to a newer version and back. All groups, or the one named:

  swap    plasma/swap.py `newest` and `move`, on toy repositories whose remote is a folder
  trial   plasma/swap.py `guard_trial`: which command guards a new version may arrive with
  stack   plasma/update.py: the stack with local work of each kind, and `plasma update plasma --apply` with a guard that fails its trial

Runs on Windows, macOS and Linux. The held file is a Windows case (elsewhere an open file stops nobody): it says NOT RUN there.

Red before plasma/swap.py, with a stand-in that moves by `git merge --ff-only`, goes back by `git reset --keep` and takes exit 2 alone
for a refusal:
  FAIL held file: files that changed = ['.gitattributes', 'Case.txt', ..., 'run.cmd'], want []   (Windows)
  FAIL a cut-off move, back: added file still there = True, want False
  FAIL a folder that is a link: the file behind it is there = False, want True
  FAIL newest, only asked = ('<old>', None, None), want ('<old>', '<new>', None)
  FAIL a guard that crashes on each call: accepted = True, want False
  FAIL a guard that is not there: accepted = True, want False
Red on the finished swap with one thing taken out:
  the question about the disk     FAIL a git folder on another disk: refused = False, want True
  GIT_ATTR_SOURCE                 FAIL forward: files that differ = ['go.bat'], want []   (its CRLF rule is new in that version)
  the question about links        FAIL a folder that is a link: the file behind it is there = False, want True
  the two names of one file       FAIL an edit of a name that changes its case: refused = False, want True   (Windows and macOS)
Red before those two names were one file for the swap, on macOS, where a rename onto `case.txt` keeps that name:
  FAIL refused in the middle: files that changed = ['Case.txt', 'case.txt'], want []
Red of the group `stack`, with the engine and the stack moved by `git pull --ff-only`:
  FAIL pins not committed: stack HEAD = <old>, want <new>
  FAIL the engine with a bad guard: engine HEAD = <new>, want <old>
  FAIL the engine: stack HEAD moved = True, want False
and on the finished plasma/update.py with one thing taken out:
  the engine's trial              FAIL the engine with a bad guard: engine HEAD = <new>, want <old>
  `frozen` in by_hand             FAIL a frozen entry edited by hand: HEAD = <new>, want <old>
  the question in only_ours       FAIL an entry the person added: HEAD = <new>, want <old>
  the content put back            FAIL another local edit: files that changed = ['config/plasma.lock.json', 'config/toolchain.json'], want []
"""
import concurrent.futures
import contextlib
import errno
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import types

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

TMP = sandbox.mkdtemp("update-move-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
os.environ.update(sandbox.GIT_ENV)
os.environ.pop("CLAUDE_PROJECT_DIR", None)
sys.path.insert(0, sandbox.PLASMA)
from plasma import cli, lib, swap, sysutil, update  # noqa: E402

sandbox.assert_toy_homes(lib, HOME)
swap.PATIENCE = 0.3

WINDOWS = os.name == "nt"
failures, notrun, looked = [], [], [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


# ---------------------------------------------------------------- swap
ATTRIBUTES = "* text=auto eol=lf\n*.cmd text eol=crlf\n"
V1 = {".gitattributes": ATTRIBUTES, ".gitignore": "*.local\n", "same.txt": "same\n", "change.txt": "one\n", "run.cmd": "echo one\necho end\n",
      "tool.sh": "#!/bin/sh\necho one\n", "becomes.sh": "#!/bin/sh\n", "gone/deep/old.txt": "old\n", "a \u00f1.txt": "one\n",
      "file-then-folder": "one\n", "folder-then-file/leaf.txt": "one\n", "Case.txt": "one\n"}
V2 = {".gitattributes": ATTRIBUTES + "*.bat text eol=crlf\n", ".gitignore": "*.local\n", "same.txt": "same\n", "change.txt": "two\n",
      "run.cmd": "echo longer than one\necho two\necho end\n", "tool.sh": "#!/bin/sh\necho two\n", "becomes.sh": "#!/bin/sh\n",
      "new/deep/added.txt": "added\n", "a \u00f1.txt": "two\n", "file-then-folder/leaf.txt": "two\n", "folder-then-file": "two\n",
      "case.txt": "two\n", "go.bat": "echo two\n", "kept.local": "tracked now\n"}
RUNS1, RUNS2 = {"tool.sh"}, {"tool.sh", "becomes.sh"}


def put(repo, rel, text):
    p = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def on_disk(version):
    """The bytes each file of `version` has in a checkout: a rule of its own .gitattributes gives .cmd (and later .bat) CRLF."""
    crlf = tuple(l.split()[0][1:] for l in version[".gitattributes"].splitlines() if "crlf" in l)
    return {p: (t.replace("\n", "\r\n") if p.endswith(crlf) else t).encode() for p, t in version.items()}


def files(repo):
    out = {}
    for d, dirs, names in os.walk(repo):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in names:
            if os.path.join(d, n) != os.path.join(repo, ".git"):  # a linked worktree's
                with open(os.path.join(d, n), "rb") as fh:
                    out[os.path.relpath(os.path.join(d, n), repo).replace(os.sep, "/")] = fh.read()
    return out


def folders(repo):
    return sorted(os.path.relpath(os.path.join(d, x), repo).replace(os.sep, "/") for d, dirs, _ in os.walk(repo) for x in dirs
                  if ".git" not in os.path.relpath(os.path.join(d, x), repo).split(os.sep))


def changed(before, after):
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def head(repo):
    return sandbox.git(repo, "rev-parse", "HEAD").strip()


def commit(repo, version, runs):
    """`version` and nothing else as a new commit of `repo`; the index starts empty, so a name that changes only its case is seen."""
    for p in os.listdir(repo):
        if p != ".git":
            full = os.path.join(repo, p)
            shutil.rmtree(full) if os.path.isdir(full) else os.unlink(full)
    for rel, text in version.items():
        put(repo, rel, text)
    sandbox.git(repo, "read-tree", "--empty")
    sandbox.git(repo, "add", "-A", "-f")
    for rel in runs:
        sandbox.git(repo, "update-index", "--chmod=+x", rel)
    sandbox.git(repo, "commit", "-q", "-m", "a version")
    return head(repo)


class Toys:
    """The remote with two versions, a clone that stopped at the first and has not heard of the second (`behind`), and one that has
    fetched it (`fetched`). `repo` hands out a copy, so no case sees another's."""

    def __init__(self):
        self.remote, self.behind, self.fetched = (os.path.join(TMP, n) for n in ("remote", "behind", "fetched"))
        os.makedirs(self.remote)
        sandbox.git(self.remote, "init", "-q")
        self.old = commit(self.remote, V1, RUNS1)
        subprocess.run(["git", "clone", "-q", self.remote, self.behind], check=True, capture_output=True)
        self.new = commit(self.remote, V2, RUNS2)
        shutil.copytree(self.behind, self.fetched, symlinks=True)
        sandbox.git(self.fetched, "fetch", "-q")
        self.numbers = itertools.count(1)

    def repo(self, template=None):
        dst = os.path.join(TMP, "repo %d" % next(self.numbers))
        shutil.copytree(template or self.fetched, dst, symlinks=True)
        return dst


def is_at(label, repo, sha, version, runs, extra=()):
    """The repository is whole at `sha`: HEAD, every file byte for byte, no empty folder, the index, the executable bits, and nothing
    left in the git folder. `extra`: files of the person's own, with their bytes."""
    want(label + ": HEAD", head(repo), sha)
    mine = dict(extra)
    want(label + ": files that differ", changed({**on_disk(version), **mine}, files(repo)), [])
    want(label + ": folders", folders(repo), sorted({"/".join(p.split("/")[:n]) for p in {**version, **mine} for n in range(1, p.count("/") + 1)}))
    status = [l for l in sandbox.git(repo, "-c", "core.quotePath=false", "status", "--porcelain", "-uall").splitlines() if l[3:] not in mine]
    want(label + ": git status", status, [])
    if not WINDOWS:
        want(label + ": executable", {p for p in version if os.access(os.path.join(repo, p), os.X_OK)}, runs)
    gitdir = sandbox.git(repo, "rev-parse", "--absolute-git-dir").strip()
    want(label + ": left in the git folder", [n for n in os.listdir(gitdir) if n.startswith("plasma")], [])


def refused(label, repo, sha, before, why, *names):
    """The move said why, named what is in the way, and changed nothing."""
    want(label + ": files that changed", changed(before, files(repo)), [])
    want(label + ": HEAD", head(repo), sha)
    want(label + ": the reason names", [n for n in names if n not in (why or "")], [])
    want(label + ": refused", bool(why), True)


def half(repo, old, new):
    """What a move that was cut off leaves: some files deleted, replaced and added, others not yet, HEAD still at the old version."""
    os.unlink(os.path.join(repo, "gone/deep/old.txt"))
    for rel in ("change.txt", "run.cmd", "new/deep/added.txt"):
        put(repo, rel, on_disk(V2)[rel].decode())


KILLED = """
import os, sys
sys.path.insert(0, sys.argv[1])
from plasma import swap
real, n = os.replace, [0]
def replace(a, b):
    n[0] += 1
    if n[0] == 4:
        os._exit(9)
    return real(a, b)
os.replace = replace
swap.move(*sys.argv[2:5])
"""


def killed(repo, old, new):
    """A move whose process dies at its fourth file."""
    r = subprocess.run([sys.executable, "-B", "-c", KILLED, sandbox.PLASMA, repo, old, new], capture_output=True, text=True)
    want("a killed move: exit code", (r.returncode, r.stderr), (9, ""))
    want("a killed move: half of the files changed", 0 < len(changed(on_disk(V1), files(repo))) < len(changed(on_disk(V1), on_disk(V2))), True)


def at_once(calls):
    """The calls four at a time: each has a repository or a folder of its own and patches nothing."""
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for done in [pool.submit(*c) for c in calls]:
            done.result()


def swap_group():
    toys = Toys()
    ways = [(half, "a cut-off move"), (killed, "a killed move")]
    at_once([(there_and_back, toys), (own_work_beside, toys), (in_the_way, toys), (behind_a_link, toys), (held_file, toys), (trial_cases, toys),
             (last_step, toys), (links_and_submodules,), (newest_cases, toys), (cannot_follow, toys)]
            + [(cut_off, toys, cut, label, back) for cut, label in ways for back in (True, False)])
    refused_in_the_middle(toys)
    two_disks(toys)
    linked_worktree(toys)


def there_and_back(toys):
    repo, old, new = toys.repo(), toys.old, toys.new
    want("forward: why not", swap.move(repo, old, new), None)
    is_at("forward", repo, new, V2, RUNS2)
    want("back: why not", swap.move(repo, new, old), None)
    is_at("back", repo, old, V1, RUNS1)


def own_work_beside(toys):
    """The person's own work that is not in the way stays, an edit of a tracked file included."""
    repo, old, new = toys.repo(), toys.old, toys.new
    mine = {"same.txt": b"mine\n", "notes/mine.txt": b"mine\n", "x.local": b"mine\n"}
    for rel, text in mine.items():
        put(repo, rel, text.decode())
    want("own work beside it: why not", swap.move(repo, old, new), None)
    is_at("own work beside it", repo, new, V2, RUNS2, mine)
    want("own work beside it, back: why not", swap.move(repo, new, old), None)
    is_at("own work beside it, back", repo, old, V1, RUNS1, mine)


def in_the_way(toys):
    """An edit of a file that changes, of one that goes, a deletion, and files of the person's where new ones go."""
    old, new = toys.old, toys.new
    for label, rel in (("a local edit", "change.txt"), ("an edit of a file that goes", "gone/deep/old.txt"),
                       ("an edit of a name that changes its case", "Case.txt"),
                       ("an untracked file", "new/deep/added.txt"), ("an ignored file", "kept.local")):
        repo = toys.repo()
        put(repo, rel, "mine\n")
        before = files(repo)
        refused(label, repo, old, before, swap.move(repo, old, new), rel)
    repo = toys.repo()
    os.unlink(os.path.join(repo, "change.txt"))
    before = files(repo)
    refused("a file the person deleted", repo, old, before, swap.move(repo, old, new), "change.txt")


def behind_a_link(toys):
    """A folder of the repository that the person replaced by a link: nothing is written or deleted through it."""
    repo, old, new, outside = toys.repo(), toys.old, toys.new, os.path.join(TMP, "outside")
    shutil.move(os.path.join(repo, "gone"), outside)
    try:
        sandbox.link_dir(outside, os.path.join(repo, "gone"))
    except OSError as e:
        notrun.append("a folder that is a link: this account may not make one (%s)" % e)
    else:
        before = files(repo)
        refused("a folder that is a link", repo, old, before, swap.move(repo, old, new), "gone/deep/old.txt")
        want("a folder that is a link: the file behind it is there", os.path.exists(os.path.join(outside, "deep", "old.txt")), True)


def cut_off(toys, cut, label, back):
    """A move that was cut off half way: back to the old version, or on to the new one."""
    repo, old, new = toys.repo(), toys.old, toys.new
    cut(repo, old, new)
    if back:
        want(label + ", back: why not", swap.move(repo, new, old), None)
        want(label + ", back: added file still there", os.path.exists(os.path.join(repo, "new/deep/added.txt")), False)
        is_at(label + ", back", repo, old, V1, RUNS1)
    else:
        want(label + ", finished: why not", swap.move(repo, old, new), None)
        is_at(label + ", finished", repo, new, V2, RUNS2)


def held_file(toys):
    """One file held open by another program: nothing moves, and the same call works when the file is free."""
    repo, old, new = toys.repo(), toys.old, toys.new
    if WINDOWS:
        before = files(repo)
        with open(os.path.join(repo, "tool.sh"), "rb"):
            why = swap.move(repo, old, new)
        refused("held file", repo, old, before, why, "tool.sh")
        want("held file, free again: why not", swap.move(repo, old, new), None)
        is_at("held file, free again", repo, new, V2, RUNS2)
    else:
        notrun.append("held file: an open file stops no rename on this system")


def refused_in_the_middle(toys):
    """A file that refuses after others were replaced: those go back."""
    repo, old, new = toys.repo(), toys.old, toys.new
    before, real, done = files(repo), os.replace, []

    def replace(src, dst):
        if dst.endswith("tool.sh"):
            done.append(changed(before, files(repo)))
            raise OSError(errno.EIO, "refused by the test", dst)
        return real(src, dst)

    with patched(os, "replace", replace):
        why = swap.move(repo, old, new)
    want("refused in the middle: something had changed by then", bool(done and done[0]), True)
    refused("refused in the middle", repo, old, before, why, "tool.sh")
    is_at("refused in the middle", repo, old, V1, RUNS1)

    # And one of those refuses to go back: it is named, the file that never moved is not, and the same call finishes later.
    times = []

    def replace_once(src, dst):
        if dst.endswith("change.txt"):
            times.append(dst)
            if len(times) == 2:
                raise OSError(errno.EIO, "refused by the test", dst)
        return replace(src, dst)

    with patched(os, "replace", replace_once):
        why = swap.move(repo, old, new)
    want("one does not go back: files that changed", changed(before, files(repo)), ["change.txt"])
    want("one does not go back: the reason names", "did not go back: change.txt." in (why or ""), True)
    want("one does not go back, later: why not", swap.move(repo, old, new), None)
    is_at("one does not go back, later", repo, new, V2, RUNS2)


def two_disks(toys):
    """A git folder on another disk: the files could be deleted and not replaced, so nothing starts."""
    repo, old, new, real_stat = toys.repo(), toys.old, toys.new, os.stat
    before = files(repo)
    with patched(os, "stat", lambda p, *a, **k: types.SimpleNamespace(st_dev=-1) if p == repo else real_stat(p, *a, **k)):
        why = swap.move(repo, old, new)
    refused("a git folder on another disk", repo, old, before, why, "two disks")


def trial_cases(toys):
    """The trial sees the whole new version before anything moves, and its no is the answer."""
    repo, old, new, seen = toys.repo(), toys.old, toys.new, []
    before = files(repo)

    def trial(folder):
        seen.append((changed(on_disk(V2), files(folder)), changed(before, files(repo))))
        return "the trial says no"

    why = swap.move(repo, old, new, trial)
    want("a trial that refuses: what it saw", seen, [([], [])])
    refused("a trial that refuses", repo, old, before, why, "the trial says no")
    is_at("a trial that refuses", repo, old, V1, RUNS1)
    want("a trial that accepts: why not", swap.move(repo, old, new, lambda folder: None), None)
    is_at("a trial that accepts", repo, new, V2, RUNS2)


def linked_worktree(toys):
    """A linked worktree, whose git folder is elsewhere, with a git hook's GIT_DIR aimed at another repository."""
    repo, other, old, new = toys.repo(), toys.repo(), toys.old, toys.new
    linked = os.path.join(TMP, "linked worktree")
    sandbox.git(repo, "worktree", "add", "-q", "-b", "linked", linked, old)
    os.environ["GIT_DIR"] = os.path.join(other, ".git")
    try:
        why = swap.move(linked, old, new)
    finally:
        del os.environ["GIT_DIR"]
    want("a linked worktree: why not", why, None)
    is_at("a linked worktree", linked, new, V2, RUNS2)
    is_at("the repository GIT_DIR named", other, old, V1, RUNS1)


def last_step(toys):
    """The last step refuses, after every file was replaced; and a version that is not there."""
    repo, old, new = toys.repo(), toys.old, toys.new
    before, lock = files(repo), os.path.join(repo, ".git", "index.lock")
    open(lock, "w").close()
    why = swap.move(repo, old, new)
    os.unlink(lock)
    refused("a locked index", repo, old, before, why, "index.lock")
    is_at("a locked index", repo, old, V1, RUNS1)

    repo = toys.repo()
    want("an unknown version: refused", "0" * 39 + "1" in (swap.move(repo, old, "0" * 39 + "1") or ""), True)
    is_at("an unknown version", repo, old, V1, RUNS1)


def links_and_submodules():
    """A link moves as a link, one that the person aimed elsewhere is an edit, and a submodule's folder is left to git."""
    if not sysutil.can_symlink():
        notrun.append("links: this account may not make one")
        return
    repo, link, shas = os.path.join(TMP, "links"), os.path.join(TMP, "links", "link"), []
    os.makedirs(os.path.join(repo, "sub"))
    sandbox.git(repo, "init", "-q")
    sandbox.git(repo, "config", "core.symlinks", "true")
    put(repo, "f.txt", "f\n")
    for target, sub in (("f.txt", "1" * 40), ("sub/none", "2" * 40)):
        if os.path.lexists(link):
            os.unlink(link)
        sandbox.link(target, link)
        sandbox.git(repo, "add", "link", "f.txt")
        sandbox.git(repo, "update-index", "--add", "--cacheinfo", "160000,%s,sub" % sub)
        sandbox.git(repo, "commit", "-q", "-m", target)
        shas.append(head(repo))
    for label, a, b, target in (("back", 1, 0, "f.txt"), ("forward", 0, 1, "sub/none")):
        want("a link, %s: why not" % label, swap.move(repo, shas[a], shas[b]), None)
        want("a link, %s" % label, (os.path.islink(link) and os.readlink(link).replace(os.sep, "/"), head(repo),
                                    sandbox.git(repo, "status", "--porcelain")), (target, shas[b], ""))
    os.unlink(link)
    sandbox.link("mine", link)
    want("a link of the person's: refused", "in the way: link." in (swap.move(repo, shas[1], shas[0]) or ""), True)
    want("a link of the person's", (os.readlink(link), head(repo)), ("mine", shas[1]))


@contextlib.contextmanager
def patched(obj, name, value):
    real = getattr(obj, name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, real)


def newest_cases(toys):
    old, new = toys.old, toys.new
    repo = toys.repo(toys.behind)
    gitdir = os.path.join(repo, ".git")
    before = sandbox.manifest(gitdir)
    want("newest, only asked", swap.newest(repo, False), (old, new, None))
    want("newest, only asked: files of .git that changed", changed(before, sandbox.manifest(gitdir)), [])
    want("newest, fetched", swap.newest(repo, True), (old, new, None))
    want("newest, fetched: why the move did not", swap.move(repo, old, new), None)
    for fetch in (False, True):
        want("newest, nothing new, fetch %s" % fetch, swap.newest(repo, fetch), (new, None, None))


def cannot_follow(toys):
    def nothing(label, repo, *names):
        for fetch in (False, True):
            at, to, why = swap.newest(repo, fetch)
            want("%s, fetch %s" % (label, fetch), (at, to, [n for n in names if n not in (why or "")]), (head(repo), None, []))

    repo = toys.repo(toys.behind)
    put(repo, "mine.txt", "mine\n")
    sandbox.git(repo, "add", "mine.txt")
    sandbox.git(repo, "commit", "-q", "-m", "mine")
    nothing("local commits, the remote moved", repo, "local commits")
    sandbox.git(repo, "checkout", "-q", "-b", "lonely")
    nothing("no upstream", repo, "no upstream", "lonely")
    sandbox.git(repo, "checkout", "-q", "--detach")
    nothing("no branch", repo, "branch")
    repo = toys.repo(toys.behind)
    sandbox.git(repo, "remote", "set-url", "origin", os.path.join(TMP, "no-such-remote"))
    nothing("no remote there", repo, "no-such-remote")


# ---------------------------------------------------------------- trial
GUARD = """import json, sys
command = json.load(sys.stdin)["tool_input"]["command"]
def refuse(why):
    sys.stderr.write("guard_tool_use: BLOCKED - " + why + "\\n")
    sys.exit(2)
%s
"""
REFUSES = 'if "npmrc" in command: refuse("a credential store")'
CRASHED = 'refuse("the guard crashed on this call (NameError: x), so it is refused")'


def trial_group():
    calls = []

    def accepted(label, expected, guard, *names, **beside):
        calls.append((judge, label, expected, guard, names, beside))

    def judge(label, expected, guard, names, beside):
        folder = os.path.join(TMP, "trial of " + label)
        os.makedirs(os.path.join(folder, "hooks"))
        for name, text in dict(beside, **({"guard_tool_use": guard} if guard is not None else {})).items():
            put(folder, "hooks/%s.py" % name, text)
        why = swap.guard_trial(folder)
        want("%s: accepted" % label, why is None, expected)
        want("%s: the reason names" % label, [x for x in names if x not in (why or "")], [])

    accepted("a guard that works", True, GUARD % REFUSES)
    accepted("a guard with a missing import", False, "import no_such_module_here\n" + GUARD % REFUSES, "no_such_module_here")
    accepted("a guard that crashes on each call", False, GUARD % CRASHED, "crashed")
    accepted("a guard that crashes only on the command it must refuse", False, GUARD % ('if "npmrc" in command: ' + CRASHED), "crashed")
    accepted("a guard that is not there", False, None, "guard_tool_use.py")
    accepted("a guard that lets everything pass", False, GUARD % "", "npmrc")
    accepted("a guard that refuses everything", False, GUARD % 'refuse("no")', "git status")
    accepted("another hook that does not load", False, GUARD % REFUSES, "worktree_guard.py", "no_such_module_here",
             worktree_guard="import no_such_module_here\n")
    accepted("a test beside the hooks is not loaded", True, GUARD % REFUSES, test_hook="raise SystemExit(1)\n")
    accepted("a hook is loaded and not run", True, GUARD % REFUSES, other='if __name__ == "__main__":\n    raise SystemExit(1)\n')

    at_once(calls)

    # The real hooks, on a machine where one project's own guard file is broken: the trial reads no project's.
    folder = os.path.join(TMP, "the real hooks")
    shutil.copytree(os.path.join(sandbox.PLASMA, "hooks"), os.path.join(folder, "hooks"))
    put(lib.STACK, "config/guard/toy.json", "{")
    want("the real hooks: why not", swap.guard_trial(folder), None)


# ---------------------------------------------------------------- stack
PINS, LOCK = "config/toolchain.json", "config/plasma.lock.json"
LEVEL = {"GIT_EDITOR": "true", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def pinned(node="1.0.0", archive="a", frozen="1.0.0", more=()):
    """config/toolchain.json as the update writes it; `more`: entries the person added."""
    tools = [{"name": "node", "version": node, "why": "toy"}, {"name": "npm:frozen", "version": frozen, "why": "toy", "track": "frozen"},
             {"name": "http:toy", "version": archive * 40, "why": "toy", "options": {"url": "https://example.test/x", "checksum": "sha256:" + archive * 64}}]
    return json.dumps({"tools": tools + list(more), "pip": []}, indent=2) + "\n"


def locked(version):
    return json.dumps({"mcp": {"toy": version}}, indent=2) + "\n"


BASE = {PINS: pinned(), LOCK: locked("1"), "note.txt": "one\n", "other.txt": "one\n"}
THEIRS = {PINS: pinned("3.0.0", "c"), LOCK: locked("3"), "note.txt": "theirs\n"}
MINE = {PINS: pinned("2.0.0", "b"), LOCK: locked("2")}
PERSONS = [{"name": "mine", "version": "1.0.0", "why": "the person added it"}]
ENTRY = {**MINE, PINS: pinned("2.0.0", "b", more=PERSONS)}
GIVES_WAY = {"pins not committed": MINE, "an archive with a new checksum": {PINS: pinned(archive="b")}, "nothing local": {}}
STAYS = {"a frozen entry edited by hand": ({**MINE, PINS: pinned("2.0.0", "b", frozen="9.9.9")}, PINS), "an entry the person added": (ENTRY, PINS),
         "a manifest that is no JSON": ({**MINE, PINS: "{"}, PINS), "another local edit": ({**MINE, "note.txt": "mine\n"}, "note.txt")}


def add(repo, version, subject):
    for rel, text in version.items():
        put(repo, rel, text)
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, "commit", "-q", "-m", subject)
    return head(repo)


def behind(name, base, theirs, clone=None):
    """(a clone that stopped at `base`, its commit, the commit of `theirs` that its bare remote has)."""
    seed, bare, clone = os.path.join(TMP, name + "-seed"), os.path.join(TMP, name + "-remote.git"), clone or os.path.join(TMP, name + " clone")
    os.makedirs(seed)
    sandbox.git(seed, "init", "-q")
    old = add(seed, base, "the first")
    sandbox.git(TMP, "clone", "-q", "--bare", seed, bare)
    sandbox.git(TMP, "clone", "-q", bare, clone)
    new = add(seed, theirs, "from another machine")
    sandbox.git(seed, "push", "-q", bare, "HEAD")
    return clone, old, new


def stack_worlds():
    """{case: what `behind` made for it}, four at a time; the cases themselves patch plasma.lib and go one after the other."""
    guard, works = "hooks/guard_tool_use.py", GUARD % REFUSES
    wanted = {name: (BASE, THEIRS) for name in [*GIVES_WAY, *STAYS, "pushed late", "own entry committed", "a dry-run", "beside the engine"]}
    wanted["a lock never committed"] = ({PINS: BASE[PINS], "other.txt": "one\n"}, {LOCK: locked("3")})
    for name, theirs in (("the engine", works + "# newer\n"), ("the engine with a bad guard", "import no_such_module_here\n" + works)):
        wanted[name] = ({guard: works, "a.txt": "one\n"}, {guard: theirs, "a.txt": "two\n"}, os.path.join(HOME, ".plasma", name))
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return dict(zip(wanted, pool.map(lambda name: behind(name, *wanted[name]), wanted)))


def said_by(call, *args, **at):
    """(what `call` returned, what it printed), with the names of `at` patched in plasma.lib."""
    out = io.StringIO()
    with contextlib.ExitStack() as stack:
        for name, value in at.items():
            stack.enter_context(patched(lib, name, value))
        stack.enter_context(contextlib.redirect_stdout(out))
        code = call(*args)
    return code, out.getvalue()


def stack_group():
    worlds = stack_worlds()
    for label, mine in GIVES_WAY.items():
        stack, old, new = worlds[label]
        for rel, text in mine.items():
            put(stack, rel, text)
        os.environ["GIT_DIR"] = os.path.join(TMP, label + "-seed", ".git")  # as a git hook leaves it: the move must not go there
        try:
            code, out = said_by(update.stack_step, True, STACK=stack)
        finally:
            del os.environ["GIT_DIR"]
        want(label + ": stack HEAD", head(stack), new)
        want(label + ": exit code", code, 0)
        want(label + ": files that differ", changed({p: t.encode() for p, t in {**BASE, **THEIRS}.items()}, files(stack)), [])
        want(label + ": git status", sandbox.git(stack, "status", "--porcelain"), "")
        want(label + ": what came is said", "from another machine" in out, True)

    # A lock that this machine made and never committed, where the remote now has one; the edit beside it is not in the way and stays.
    stack, old, new = worlds["a lock never committed"]
    put(stack, LOCK, locked("2"))
    put(stack, PINS, ENTRY[PINS])
    code, out = said_by(update.stack_step, True, STACK=stack)
    now = files(stack)
    want("a lock never committed: (exit code, stack HEAD, the lock is theirs, the manifest is mine)",
         (code, head(stack), now[LOCK] == locked("3").encode(), now[PINS] == ENTRY[PINS].encode()), (0, new, True, True))

    # What the update did not write stays with all that was beside it, byte for byte, and is named.
    for label, (mine, name) in STAYS.items():
        stack, old, new = worlds[label]
        for rel, text in mine.items():
            put(stack, rel, text.replace("\n", "\r\n"))
        before, status = files(stack), sandbox.git(stack, "status", "--porcelain")
        code, out = said_by(update.stack_step, True, STACK=stack)
        refused(label, stack, old, before, out, "! stack: ", name, 'git -C "%s" commit -a' % stack)
        want(label + ": exit code", code, 0)
        want(label + ": git status", sandbox.git(stack, "status", "--porcelain"), status)

    rebased(worlds)
    stack, old, new = worlds["a dry-run"]
    gitdir = os.path.join(stack, ".git")
    before = sandbox.manifest(gitdir)
    code, out = said_by(update.stack_step, False, STACK=stack)
    want("a dry-run: (exit code, commits not said, files of .git that changed)",
         (code, [c for c in (old, new) if c[:7] not in out], changed(before, sandbox.manifest(gitdir))), (0, [], []))
    sandbox.git(stack, "checkout", "-q", "-b", "lonely")
    code, out = said_by(update.stack_step, True, STACK=stack)
    want("no upstream: (exit code, stack HEAD, the command)", (code, head(stack), 'git -C "%s" push -u origin HEAD' % stack in out), (0, old, True))
    code, out = said_by(update.stack_step, True, STACK=os.path.join(TMP, "no repository"))
    want("a stack that is no repository: (exit code, lines, said)", (code, len(out.splitlines()), "not a git repository" in out), (0, 1, True))
    engine_cases(worlds)


def rebased(worlds):
    """Pins committed and not pushed: nothing moves, and the commands it prints end level with the remote."""
    label = "pins committed and not pushed"
    stack, old, new = worlds["pushed late"]
    add(stack, MINE, "pins of this machine")
    mine = add(stack, {PINS: pinned("2.1.0", "d"), LOCK: locked("2.1"), "other.txt": "mine\n"}, "more pins of this machine")
    put(stack, LOCK, locked("2.2"))
    code, out = said_by(update.stack_step, True, STACK=stack)
    want(label + ": (exit code, stack HEAD)", (code, head(stack)), (0, mine))

    def typed(command):
        return subprocess.run(command, shell=True, env={**os.environ, **LEVEL}, capture_output=True, text=True).returncode

    commit_open, pull, *stopped, push = [l.strip() for l in out.splitlines() if l.startswith("    git ")] or ["exit 1"] * 3
    typed(commit_open)
    typed(pull)
    rounds = 0
    while os.path.isdir(os.path.join(stack, ".git", "rebase-merge")) and rounds < 5:
        rounds += 1
        for command in stopped:
            typed(command)
    want(label + ": times the rebase stopped", rounds, 3)
    want(label + ": push", typed(push), 0)
    want(label + ": HEAD is the remote's", head(stack), head(os.path.join(TMP, "pushed late-remote.git")))
    want(label + ": files that differ", changed({p: t.encode() for p, t in {**BASE, **THEIRS, "other.txt": "mine\n"}.items()}, files(stack)), [])
    want(label + ": git status", sandbox.git(stack, "status", "--porcelain", "-b"), "## master...origin/master\n")

    # With a change of the person's in the manifest, no command it prints takes the incoming manifest over it.
    stack, old, new = worlds["own entry committed"]
    add(stack, ENTRY, "an entry of the person's")
    code, out = said_by(update.stack_step, True, STACK=stack)
    ours = [l for l in out.splitlines() if "--ours" in l]
    want("own entry committed: files that would take the incoming version", [(LOCK in l, PINS in l) for l in ours], [(True, False)])


def engine_cases(worlds):
    """`plasma update plasma --apply`: the engine moves with the guard's trial, and the stack beside it does not."""
    stack, stack_old, _ = worlds["beside the engine"]
    for label, moves in (("the engine", True), ("the engine with a bad guard", False)):
        engine, old, new = worlds[label]
        at = {"ROOT": engine, "STACK": stack, "may_write": lambda: (True, "")}
        code, out = said_by(cli.main, ["update", "plasma", "--apply"], **at)
        want(label + ": engine HEAD", head(engine), new if moves else old)
        want(label + ": exit code", code, 0 if moves else 1)
        want(label + ": git status", sandbox.git(engine, "status", "--porcelain"), "")
        want(label + ": stack HEAD moved", head(stack) != stack_old, False)
        want(label + ": says", [x for x in (["from another machine", "`plasma update` writes the setup"] if moves else ["! engine: ", "no_such_module_here"])
                                if x not in out], [])
        if moves:
            code, out = said_by(cli.main, ["update", "plasma", "--apply"], **at)
            want("the engine again: (exit code, up to date)", (code, "engine: up to date" in out), (0, True))
    put(engine, "a.txt", "mine\n")
    code, out = said_by(cli.main, ["update", "plasma", "--apply"], **at)
    want("the engine with a local edit: (exit code, engine HEAD, a.txt, named)", (code, head(engine), files(engine)["a.txt"], "a.txt" in out),
         (1, old, b"mine\n", True))
    code, out = said_by(cli.main, ["update", "plasma", "--apply"], **dict(at, ROOT=stack))
    want("an engine that is the person's own folder: (exit code, HEAD, left alone)", (code, head(stack), "left alone" in out), (0, stack_old, True))


GROUPS = {"swap": swap_group, "trial": trial_group, "stack": stack_group}


def main(argv):
    unknown = [a for a in argv if a not in GROUPS]
    if unknown:
        print("unknown group %s (the groups: %s)" % (", ".join(unknown), ", ".join(GROUPS)))
        return 2
    for name in argv or GROUPS:
        at = looked[0]
        GROUPS[name]()
        print("%s: %d check(s)" % (name, looked[0] - at))
        want("checks of the group " + name, looked[0] > at, True)
    for n in notrun:
        print("NOT RUN " + n)
    for f in failures:
        print("FAIL " + f)
    print("%d check(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
