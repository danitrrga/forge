#!/usr/bin/env python3
"""How `plasma update` moves a repository to a newer version and back. All groups, or the one named:

  swap    plasma/swap.py `newest` and `move`, on toy repositories whose remote is a folder
  trial   plasma/swap.py `guard_trial`: which command guards a new version may arrive with
  stack   plasma/update.py: the stack with local work of each kind, and `plasma update plasma --apply` with a guard that fails its trial
  update  the whole `plasma update`, called in this process in a toy home whose engine is a small stand-in program
  real    a copy of the real engine in a toy home of its own, updated by its own command to a good version and to a broken one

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
  a whole recipe for the rebase   FAIL pins committed and not pushed: the commands = [... 'pull --rebase', 'checkout --ours -- ...', 'add ...',
                                  'rebase --continue', 'push'], want [... 'pull --rebase', ... 'push']
  three commands to finish by hand  FAIL a held engine: the commands = ([... 'reset -q ...', 'restore ...', 'reset -q ...'], False, False),
                                  want ([... 'reset --hard ...'], True, True)
  moved: lines at the end too       FAIL everything moves: times each move is said = [2, 2, 2], want [1, 1, 1]
Red of the group `update` before the command, and on the finished one with one thing changed:
  before                          FAIL everything moves: engine HEAD = <old>, want <new>
  the way back                    FAIL skills fails in the new version: engine HEAD = <new>, want <old>
  settings.json by lib.write_text FAIL a settings.json left unreadable: versions = {..., 'plugin': <new>}, want {..., 'plugin': <old>}
                                  (StoreRefused: "refusing to write <home>/.plasma/plugins/toy, a real store of this account: cannot tell which ...")
  git's variables for a child     FAIL a program the update started saw GIT_DIR = True, want False
  the rows judged apart           FAIL problems that undo nothing: (exit code, versions) = (1, <old>), want (0, <new>)
  the second question about runs  FAIL a run that opens meanwhile: (exit code, versions, named) = (0, <new>, False), want (1, <old>, True)
  the question about HEAD         FAIL a row with more FAILs: not said ... "not everything is as it was: ... in the way: note.txt"
Red of the group `real`:
  before                          FAIL good version: the tool's pin = '1.0.0', want '2.0.0'
  the lock for names of tools too FAIL good version: the tool's pin = '1.0.0', want '2.0.0'
  the check in the old program    FAIL broken version: exit code = 0, want 1
"""
import concurrent.futures
import contextlib
import errno
import io
import itertools
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
import types

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

TMP = sandbox.mkdtemp("update-move-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
os.environ.update(sandbox.GIT_ENV)
os.environ.pop("CLAUDE_PROJECT_DIR", None)
sys.path.insert(0, sandbox.PLASMA)
from plasma import cli, lib, plugins, skillpins, swap, sysutil, update  # noqa: E402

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
    # A file whose executable bit alone changes is the new version's too, where the disk keeps that bit. Seen failing on Linux and macOS while
    # only the bytes were expected: "left as the new version has it = [..., 'becomes.sh', ...], want [...]" without it.
    bits = set() if WINDOWS else RUNS1 ^ RUNS2
    want("forward: left as the new version has it", swap.left(repo, old, new), sorted(bits.union(changed(on_disk(V1), on_disk(V2)))))
    want("back: why not", swap.move(repo, new, old), None)
    want("back: left as the new version has it", swap.left(repo, old, new), [])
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
        want(label + ": left as the new version has it", swap.left(repo, old, new), [])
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
    want("one does not go back: left as the new version has it", swap.left(repo, old, new), ["change.txt"])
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
    # A trial is no session's refusal. Red before: "the person's alert log after a trial = True, want False".
    log = os.path.join(HOME, ".plasma", "logs", "alerts.jsonl")
    want("the real hooks: why not", swap.guard_trial(folder), None)
    want("the person's alert log after a trial", os.path.exists(log), False)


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
    wanted = {name: (BASE, THEIRS) for name in [*GIVES_WAY, *STAYS, "pushed late", "a dry-run", "beside the engine"]}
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


def stack_step(apply):
    return update.stack_step(apply, update.stack_found(apply))


def put_back_cases():
    """update.put_back leaves a file as lib.write_text with mode "keep" leaves it: the bytes, the mode, nothing beside it.
    Seen failing: "put_back, 0600: (bytes, mode kept, beside it) = (b'old', False, ['f.json']), want (b'old', True, ['f.json'])"."""
    for mode in (0o600, 0o644):
        label, folder = "put_back, %04o" % mode, os.path.join(TMP, "put back %o" % mode)
        path = os.path.join(folder, "f.json")
        put(folder, "f.json", "new")
        lib.chmod(path, mode)
        update.put_back(path, b"old")
        want(label + ": (bytes, mode kept, beside it)", (update.content(path), lib.mode_is(path, mode), os.listdir(folder)), (b"old", True, ["f.json"]))
        with patched(os, "replace", lambda *a: 1 / 0), contextlib.suppress(ZeroDivisionError):
            update.put_back(path, b"other")
        want(label + ", stopped: (bytes, beside it)", (update.content(path), os.listdir(folder)), (b"old", ["f.json"]))
        update.put_back(path, None)
        want(label + ": gone", os.listdir(folder), [])


def stack_group():
    put_back_cases()
    worlds = stack_worlds()
    for label, mine in GIVES_WAY.items():
        stack, old, new = worlds[label]
        for rel, text in mine.items():
            put(stack, rel, text)
        os.environ["GIT_DIR"] = os.path.join(TMP, label + "-seed", ".git")  # as a git hook leaves it: the move must not go there
        try:
            code, out = said_by(stack_step, True, STACK=stack)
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
    code, out = said_by(stack_step, True, STACK=stack)
    now = files(stack)
    want("a lock never committed: (exit code, stack HEAD, the lock is theirs, the manifest is mine)",
         (code, head(stack), now[LOCK] == locked("3").encode(), now[PINS] == ENTRY[PINS].encode()), (0, new, True, True))

    # What the update did not write stays with all that was beside it, byte for byte, and is named.
    for label, (mine, name) in STAYS.items():
        stack, old, new = worlds[label]
        for rel, text in mine.items():
            put(stack, rel, text.replace("\n", "\r\n"))
        before, status = files(stack), sandbox.git(stack, "status", "--porcelain")
        code, out = said_by(stack_step, True, STACK=stack)
        refused(label, stack, old, before, out, "! stack: ", name, 'git -C "%s" commit -a' % stack)
        want(label + ": exit code", code, 0)
        want(label + ": git status", sandbox.git(stack, "status", "--porcelain"), status)

    rebased(worlds)
    stack, old, new = worlds["a dry-run"]
    gitdir = os.path.join(stack, ".git")
    before = sandbox.manifest(gitdir)
    code, out = said_by(stack_step, False, STACK=stack)
    want("a dry-run: (exit code, commits not said, files of .git that changed)",
         (code, [c for c in (old, new) if c[:7] not in out], changed(before, sandbox.manifest(gitdir))), (0, [], []))
    sandbox.git(stack, "checkout", "-q", "-b", "lonely")
    code, out = said_by(stack_step, True, STACK=stack)
    want("no upstream: (exit code, stack HEAD, the command)", (code, head(stack), 'git -C "%s" push -u origin HEAD' % stack in out), (0, old, True))
    code, out = said_by(stack_step, True, STACK=os.path.join(TMP, "no repository"))
    want("a stack that is no repository: (exit code, lines, said)", (code, len(out.splitlines()), "not a git repository" in out), (0, 1, True))
    engine_cases(worlds)


def rebased(worlds):
    """Pins committed and not pushed: nothing moves, and the two commands it prints, with the incoming version taken at each stop as its
    sentence says, end level with the remote."""
    label = "pins committed and not pushed"
    stack, old, new = worlds["pushed late"]
    add(stack, MINE, "pins of this machine")
    mine = add(stack, {PINS: pinned("2.1.0", "d"), LOCK: locked("2.1"), "other.txt": "mine\n"}, "more pins of this machine")
    code, out = said_by(stack_step, True, STACK=stack)
    want(label + ": (exit code, stack HEAD)", (code, head(stack)), (0, mine))
    printed = [l.strip() for l in out.splitlines() if l.startswith("    git ")]
    want(label + ": the commands", printed, ['git -C "%s" %s' % (stack, c) for c in ("pull --rebase", "push")])
    want(label + ": says what to take at a stop", [s for s in (PINS, LOCK, "only pins", "take the incoming version") if s not in out], [])

    def typed(command):
        return subprocess.run(command, shell=True, env={**os.environ, **LEVEL}, capture_output=True, text=True).returncode

    pull, push = printed if len(printed) == 2 else ["exit 1"] * 2
    typed(pull)
    rounds = 0
    while os.path.isdir(os.path.join(stack, ".git", "rebase-merge")) and rounds < 5:
        rounds += 1
        for command in ("checkout --ours -- %s %s" % (PINS, LOCK), "add %s %s" % (PINS, LOCK), "rebase --continue"):
            typed('git -C "%s" %s' % (stack, command))
    want(label + ": times the rebase stopped", rounds, 2)
    want(label + ": push", typed(push), 0)
    want(label + ": HEAD is the remote's", head(stack), head(os.path.join(TMP, "pushed late-remote.git")))
    want(label + ": files that differ", changed({p: t.encode() for p, t in {**BASE, **THEIRS, "other.txt": "mine\n"}.items()}, files(stack)), [])
    want(label + ": git status", sandbox.git(stack, "status", "--porcelain", "-b"), "## master...origin/master\n")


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


# ---------------------------------------------------------------- update
STAND_IN = '''import json, os, sys
root, home = os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.expanduser("~")
with open(os.path.join(root, "behaviour.json")) as fh:
    does = json.load(fh)
step, setup, settings = sys.argv[1], os.path.join(home, ".claude", "setup.txt"), os.path.join(home, ".claude", "settings.json")
with open(os.path.join(os.path.dirname(home), "calls.log"), "a") as fh:
    fh.write(json.dumps([does["version"], " ".join(sys.argv[1:]), "GIT_DIR" in os.environ]) + "\\n")
if does.get("import"):
    __import__(does["import"])
if step == "sync":
    with open(os.path.join(home, "stack", "note.txt")) as note, open(setup, "w", newline="") as fh:
        fh.write(does["version"] + " " + note.read())
    if does.get("breaks settings"):
        open(settings, "w").close()
if step == "doctor":
    rows = [["PASS", "guard app", "fine"]] + does.get("rows", [])
    broken = os.path.exists(os.path.join(home, ".plasma", "plugins", "toy", "broken"))
    unread = not os.path.getsize(settings)
    for row in rows + [["FAIL" if broken else "PASS", "plugins", "toy"], ["FAIL" if unread else "PASS", "settings", "read"]]:
        print("%-4s  %-22s %s" % tuple(row))
    if not does.get("no summary"):
        print("SUMMARY: some")
if step in does.get("fails", {}):
    sys.exit("! " + does["fails"][step])
'''
MISE = """import json, os, sys
a, state = sys.argv[1:], os.path.join(os.path.dirname(os.path.abspath(__file__)), "installed.json")
with open(state) as fh:
    have = json.load(fh)
if a == ["latest", "node"]:
    print("2.0.0")
elif a == ["ls", "--json"]:
    print(json.dumps({"node": [{"version": v, "installed": True, "active": v == have[-1]} for v in have]}))
elif a == ["where", "http:skills@" + "a" * 40]:
    print(os.path.join(os.path.dirname(state), "archive"))
elif a[:1] == ["install"] and a[1:] == ["node@2.0.0"]:
    with open(state, "w") as fh:
        json.dump(have + ["2.0.0"], fh)
else:
    sys.exit("fake mise: unexpected argv %r" % (a,))
"""
PROGRAMS = ("python3", "git", "sh")  # all that is on PATH beside the fake mise; git starts `sh` to clone and to fetch
PLUGIN_OLD, PLUGIN_NEW = "c" * 40, "d" * 40
ASK = """import os, sys
runs = os.path.join(os.path.dirname(os.path.expanduser("~")), "runs.txt")
if os.path.exists(runs):
    with open(runs) as fh:
        said = fh.read()
    sys.exit(said[len("error "):]) if said.startswith("error ") else print(said)
"""
TOY = {"plasma-plugin.json": json.dumps({"busy": ["ask.py"]}), "ask.py": ASK}
OLD_ROWS = [["FAIL", "old problem", "since long"], ["FAIL", "twice", "one"], ["PASS", "twice", "two"], ["FAIL", "toolchain", "one tool"]]


def engine_files(version, **does):
    return {"bin/plasma": STAND_IN, "hooks/guard_tool_use.py": GUARD % REFUSES, "same.txt": "same\n",
            "a.txt": version + "\n", "behaviour.json": json.dumps(dict({"version": version, "rows": OLD_ROWS}, **does)) + "\n"}


class Machine:
    """The toy HOME with a stand-in engine in ~/.plasma/engine, a stack and a plugin at their old versions, and what each remote has. `case`
    gives a fresh one whose newer versions are the ones it is told."""

    def __init__(self):
        for var in lib.WRITE_ENV:
            os.environ.pop(var, None)
        self.engine, self.link = os.path.join(HOME, ".plasma", "engine"), os.path.join(HOME, ".plasma", "plugins", "toy")
        self.app, self.kept, self.archives = os.path.join(TMP, "app"), os.path.join(TMP, "update-home"), {}
        os.makedirs(self.app)
        sandbox.rmtree(HOME)
        os.makedirs(HOME)
        tools = json.loads(pinned().replace("http:toy", "http:skills"))
        tools["tools"].append(plugins.pin_entry("toy", "o/toy", PLUGIN_OLD))
        self.pins = json.dumps(tools, indent=2) + "\n"
        self.at, self.versions = {}, {}
        for name, repo, files in (("engine", self.engine, engine_files("old")), ("stack", lib.STACK, {
                PINS: self.pins, LOCK: locked("1"), "note.txt": "old\n", "config/plasma.json": '{"integrations": {}}\n',
                "config/projects/app.claude.json": json.dumps({"project_path": self.app, "plugins": ["toy"]})})):
            seed = self.seed(name)
            os.makedirs(seed)
            sandbox.git(seed, "init", "-q")
            self.at[name] = add(seed, files, "the first")
            sandbox.git(TMP, "clone", "-q", seed, repo)
        for sha in (PLUGIN_OLD, PLUGIN_NEW):
            self.archives[sha] = dict(TOY, **{"which.txt": sha})
        for rel, text in self.archives[PLUGIN_OLD].items():
            put(os.path.join(HOME, ".plasma", "data", "plugins", "toy", PLUGIN_OLD), rel, text)
        os.makedirs(os.path.dirname(self.link))
        sandbox.installed_settings(HOME, self.engine)
        put(HOME, ".claude/setup.txt", "old old\n")
        shutil.copytree(HOME, self.kept, symlinks=True)

    @staticmethod
    def seed(name):
        return os.path.join(TMP, "update %s-seed" % name)

    def case(self, engine=None, stack=None, plugin=None):
        """The home as it was, and remotes whose newest commit has these files (None: nothing newer)."""
        sandbox.rmtree(HOME)
        shutil.copytree(self.kept, HOME, symlinks=True)
        sandbox.link(os.path.join(HOME, ".plasma", "data", "plugins", "toy", PLUGIN_OLD), self.link)
        self.forget("calls.log", "runs.txt")
        self.new = {}
        for name, files in (("engine", engine), ("stack", stack)):
            key = (name, json.dumps(files))
            if key not in self.versions:
                sandbox.git(self.seed(name), "reset", "-q", "--hard", self.at[name])
                self.versions[key] = add(self.seed(name), files, "from another machine") if files else self.at[name]
            self.new[name] = self.versions[key]
            put(self.seed(name), ".git/refs/heads/master", self.new[name] + "\n")
        self.newest, self.answers = PLUGIN_OLD, 99
        if plugin is not None:
            self.newest, self.archives[PLUGIN_NEW] = PLUGIN_NEW, dict(TOY, **{"which.txt": PLUGIN_NEW}, **plugin)

    @staticmethod
    def forget(*names):
        for name in names:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(os.path.join(TMP, name))

    def archive(self, url, token):
        out, sha = io.BytesIO(), url.rsplit("/", 1)[1].split(".")[0]
        with tarfile.open(fileobj=out, mode="w:gz") as tar:
            for rel, text in self.archives[sha].items():
                member = tarfile.TarInfo("toy-%s/%s" % (sha, rel))
                member.size = len(text)
                tar.addfile(member, io.BytesIO(text.encode()))
        return out.getvalue()

    def remote(self, argv, timeout, env=None):
        """What git prints for the plugin's newest commit, as often as `answers` says; then the remote cannot be reached."""
        self.answers -= 1
        return (0, self.newest + "\tHEAD\n", "") if self.answers >= 0 else (128, "", "the remote does not answer")

    def run(self, *argv, **at):
        """(exit code, what the command itself printed) of `plasma ARGV`, called in this process as the old engine would."""
        with patched(plugins, "_get", self.archive), patched(plugins, "_run", self.remote):
            return said_by(self.main, list(argv), **dict({"ROOT": self.engine}, **at))

    @staticmethod
    def main(argv):
        try:
            return cli.main(argv)
        except SystemExit as e:  # an option the parser does not know
            return e.code

    def heads(self):
        with open(os.path.join(os.path.realpath(self.link), "which.txt")) as fh:
            return {"engine": head(self.engine), "stack": head(lib.STACK), "plugin": fh.read()}

    def calls(self):
        """[(version, what it was asked)] of the programs that ran, and that none saw git's own variables."""
        if not os.path.exists(os.path.join(TMP, "calls.log")):
            return []
        with open(os.path.join(TMP, "calls.log")) as fh:
            lines = [json.loads(l) for l in fh]
        want("a program the update started saw GIT_DIR", any(l[2] for l in lines), False)
        return [(version, asked) for version, asked, _ in lines]


def whole(folder, git_too=False):
    """{path: bytes, or where a link leads} below `folder`; without git's folders, plasma's state, downloads and mise's file unless
    `git_too`; never the update's lock."""
    out = {}
    for d, dirs, names in os.walk(folder):
        rel = os.path.relpath(d, folder).replace(os.sep, "/")
        for n in list(dirs):
            if os.path.islink(os.path.join(d, n)):
                out[rel + "/" + n] = os.path.realpath(os.path.join(d, n))
        if not git_too:
            dirs[:] = [n for n in dirs if n not in (".git", ".config") and rel + "/" + n not in (".plasma/state", ".plasma/data")]
        for n in names:
            if n != "update.lock":  # Windows lets nobody read it while it is held
                with open(os.path.join(d, n), "rb") as fh:
                    out[rel + "/" + n] = fh.read()
    return out


SETUP = ["skills --apply", "sync --apply --all", "doctor"]
TOOLS = "update node http:skills --apply"


def apart(names):
    """These groups or parts of `update`, each in a process and a toy home of its own, four at a time."""
    def run(name):
        return subprocess.run([sys.executable, os.path.abspath(__file__), name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for name, r in zip(names, pool.map(run, names)):
            lines = r.stdout.splitlines()
            failures.extend(l[len("FAIL "):] for l in lines if l.startswith("FAIL "))
            notrun.extend(l[len("NOT RUN "):] for l in lines if l.startswith("NOT RUN "))
            counted = [l for l in lines if l.startswith(name + ": ")]
            looked[0] += sum(int(l.split()[1]) for l in counted)
            want("%s: it ended%s" % (name, "" if counted else "\n" + r.stdout), (len(counted), r.returncode in (0, 1)), (1, True))
            print("\n".join(counted))


def update_group():
    if not sysutil.can_symlink():
        notrun.append("update: this account may not make a link, and a plugin is reached by one")
        return
    apart(PARTS)


def part_of_update(cases):
    bins = os.path.join(TMP, "update-bin")
    fakebin.script(bins, "mise", MISE)
    put(bins, "installed.json", '["1.0.0"]')
    os.environ["PATH"] = fakebin.path_with(bins, PROGRAMS)
    m = Machine()
    cases(m, {"engine": m.at["engine"], "stack": m.at["stack"], "plugin": PLUGIN_OLD}, {"stack": {"note.txt": "new\n"}, "plugin": {}})


def everything_moves(m, old, news):
    m.case(engine_files("new"), **news)
    os.environ["GIT_DIR"] = os.path.join(TMP, "update stack-seed", ".git")  # as a git hook leaves it
    try:
        code, out = m.run("update")
    finally:
        del os.environ["GIT_DIR"]
    want("everything moves: engine HEAD", head(m.engine), m.new["engine"])
    want("everything moves", m.heads(), dict(m.new, plugin=PLUGIN_NEW))
    want("everything moves: exit code", code, 0)
    want("everything moves: the setup", whole(HOME).get(".claude/setup.txt"), b"new new\n")
    want("everything moves: programs", m.calls(), [("old", s) for s in SETUP] + [("new", s) for s in ["toolchain --fix"] + SETUP + [TOOLS]])
    moves = ["%s -> %s" % (old["engine"][:7], m.new["engine"][:7]), "ccccccc -> ddddddd", "%s -> %s" % (old["stack"][:7], m.new["stack"][:7])]
    want("everything moves: times each move is said", [out.count(s) for s in moves], [1, 1, 1])
    want("everything moves: not said", [s for s in ("restart", 'git -C "%s" push' % lib.STACK) if s not in out], [])
    want("everything moves: named to commit", [l.strip() for l in out.splitlines() if l.startswith("    git ") and " commit " in l],
         ['git -C "%s" commit -m "plasma update" -- %s' % (lib.STACK, PINS)])

    # Again: nothing to move, and the setup is written and checked all the same.
    m.forget("calls.log", os.path.join(HOME, ".claude", "setup.txt"))
    code, out = m.run("update", "--all", "--apply")
    want("nothing new: (exit code, versions, the setup)", (code, m.heads(), whole(HOME).get(".claude/setup.txt")), (0, dict(m.new, plugin=PLUGIN_NEW), b"new new\n"))
    want("nothing new: programs", m.calls(), [("new", s) for s in ["toolchain --fix"] + SETUP + [TOOLS]])
    want("nothing new: said", "nothing to move" in out, True)

    # The pin is the newest and the link is on an older install, as a pin that came with the stack leaves it.
    m.case()
    m.archives[PLUGIN_NEW], m.newest = dict(TOY, **{"which.txt": PLUGIN_NEW}), PLUGIN_NEW
    put(lib.STACK, PINS, m.pins.replace(PLUGIN_OLD, PLUGIN_NEW))
    code, out = m.run("update", "--apply")
    want("a link on an older install: (exit code, plugin)", (code, m.heads()["plugin"]), (0, PLUGIN_NEW))


def online_skills(m, old, news):
    """The folders that the pins brought are named to commit, whole, and nothing of the person's beside them.

    Seen failing while the list was the two files: "online skills: named to commit, by each of the two commands = [['config/toolchain.json'],
    ['config/toolchain.json']], want [['config/toolchain.json', 'skills/moved', 'skills/suite/NOTICE.md', ...], ...]".
    And while a suite's folder names were taken as they are: "a suite with a folder that is not named like a skill: (exit code, named, something
    of it written, to commit) = (0, False, True, ['skills/odd/NOTICE.md', 'skills/odd/a;b']), want (1, True, False, [])".
    And while `.` passed for one: "a suite with a folder that is the group's own: (exit code, named, something of it written, to commit) =
    (0, False, True, ['skills/odd/.', 'skills/odd/NOTICE.md', 'skills/odd/alpha', 'skills/odd/same']), want (1, True, False, [])"."""
    for rel in ("skills/alpha/SKILL.md", "skills/same/SKILL.md", "tools/run.py", "LICENSE"):
        put(os.path.join(TMP, "update-bin", "archive"), rel, "new\n")
    skill = {"source": "http:skills", "repo": "https://example.test/skills", "license_file": "LICENSE", "why": "toy"}
    pins = json.dumps(dict(json.loads(m.pins), skills=[dict(skill, name=n, path="skills/" + n) for n in ("moved", "still", "ignored")]
                           + [dict(skill, name="a-suite", group="suite", path="skills", **{"with": ["tools"]})]), indent=2) + "\n"
    m.case(stack={PINS: pins, ".gitignore": "/skills/ignored/\n", **{"skills/%s/SKILL.md" % n: "old\n" for n in (
        "moved", "still", "mine", "suite/alpha", "suite/same", "suite/tools", "suite/mine")}, "skills/moved/gone.md": "old\n", "skills/suite/NOTICE.md": "old\n"})
    sandbox.git(lib.STACK, "pull", "-q")
    # What the step of the tools leaves when it moved the archive, and edits of the person's own.
    put(lib.STACK, PINS, pins.replace('"1.0.0"', '"2.0.0"', 1))
    os.unlink(os.path.join(lib.STACK, "skills", "moved", "gone.md"))
    for rel in ("moved/SKILL.md", "moved/new/deep.md", "ignored/SKILL.md", "suite/alpha/SKILL.md", "suite/tools/run.py", "suite/NOTICE.md",
                "mine/SKILL.md", "mine/new.md", "suite/mine/SKILL.md", "suite/new-of-mine/SKILL.md"):
        put(lib.STACK, "skills/" + rel, "new\n")
    code, out = m.run("update")
    named = [l.split(" -- ")[1].split() for l in out.splitlines() if l.startswith("    git ") and " -- " in l]
    mine = [PINS, "skills/moved", "skills/suite/NOTICE.md", "skills/suite/alpha", "skills/suite/tools"]
    want("online skills: exit code", code, 0)
    want("online skills: named to commit, by each of the two commands", named, [mine, mine])
    for command in [l.strip() for l in out.splitlines() if l.startswith("    git ")][:2]:
        sandbox.git(lib.STACK, *shlex.split(command)[3:])
    left = [l[3:] for l in sandbox.git(lib.STACK, "status", "--porcelain", "-uall").splitlines()]
    want("online skills: what the two commands leave", left, ["skills/mine/SKILL.md", "skills/suite/mine/SKILL.md", "skills/mine/new.md",
                                                             "skills/suite/new-of-mine/SKILL.md"])

    put(os.path.join(TMP, "update-bin", "archive"), "odd/a;b/SKILL.md", "new\n")
    for label, name, held in (("not named like a skill", "a;b", {"path": "odd"}), ("the group's own", ".", {"path": "skills", "with": ["."]})):
        put(lib.STACK, PINS, json.dumps(dict(json.loads(pins), skills=[dict(skill, name="odd-suite", group="odd", **held)])))
        code, out = said_by(skillpins.main, ["--apply"], ROOT=m.engine)
        want("a suite with a folder that is %s: (exit code, named, something of it written, to commit)" % label,
             (code, repr(name) in out, os.path.exists(os.path.join(lib.STACK, "skills", "odd")), skillpins.paths()), (1, True, False, []))


def went_back(m, label, old, before, code, out, *names):
    """The command ended with 1, every file of the home is as it was, the old version looked at it last, and the reason is said."""
    want(label + ": engine HEAD", head(m.engine), old["engine"])
    want(label + ": versions", m.heads(), old)
    want(label + ": exit code", code, 1)
    want(label + ": files that changed", changed(before, whole(HOME)), [])
    want(label + ": the last programs", m.calls()[-4:], [("old", s) for s in SETUP + ["toolchain --fix"]])
    not_said = [n for n in names + ("the old version is back, and works as before",) if n not in out]
    want(label + ": not said" + ("" if not not_said else " in\n" + out[-600:] + "\n"), not_said, [])


def broken_versions(m, old, news, half=0):
    guard = {"hooks/guard_tool_use.py": "import no_such_module_here\n" + GUARD % REFUSES}
    kinds = {
        "skills fails in the new version": (engine_files("new", fails={"skills": "no skills"}), {}, "no skills"),
        "sync fails in the new version": (engine_files("new", fails={"sync": "no sync"}), {}, "no sync"),  # all three move
        "a new version that cannot start": (engine_files("new", **{"import": "no_such_module_here"}), {}, "no_such_module_here"),
        "doctor ends without its summary": (engine_files("new", **{"no summary": True}), {}, "SUMMARY"),
        "a row with more FAILs": (engine_files("new", rows=OLD_ROWS + [["FAIL", "twice", "three"]]), {}, "FAIL  twice                  three"),
        "a broken plugin": (None, {"broken": "\n"}, "FAIL  plugins                toy"),
        "an engine whose guard does not work": (dict(engine_files("new"), **guard), {}, "no_such_module_here"),
    }
    for label, (engine, plugin, reason) in list(kinds.items())[half::2]:
        stays = label.startswith("a row")  # the stack cannot move, and the plugin's pin is written into it all the same
        m.case(engine, **(dict(news, plugin=plugin) if plugin or stays or label.startswith("sync") else {}))
        put(m.engine, "same.txt", "an edit of the person's\n")
        put(lib.STACK, LOCK, locked("not committed"))
        if stays:
            put(lib.STACK, "note.txt", "old\nand mine\n")
            put(HOME, ".claude/setup.txt", "old old\nand mine\n")
        before = whole(HOME)
        code, out = m.run("update")
        went_back(m, label, old, before, code, out, reason)
        want(label + ": an old problem is given as the reason", "since long" in out.partition("because of:")[2], False)

    if half:
        return
    # The new version leaves settings.json unreadable, on a home that counts as the account's own: no writer of plasma's works until it is back.
    m.case(engine_files("new", **{"breaks settings": True}), plugin={})
    before = whole(HOME)
    with patched(sysutil, "real_home", lambda: HOME):
        code, out = m.run("update")
    went_back(m, "a settings.json left unreadable", old, before, code, out, "FAIL  settings")


def stays_away(m, old, news):
    """Work is running, or it is not known: nothing is touched, git's folders included."""
    def untouched(label, argv, names, not_there=(), exit_code=1, **at):
        before = whole(HOME, git_too=True)
        code, out = m.run(*argv, **at)
        want(label + ": exit code", code, exit_code)
        want(label + ": files that changed", changed(before, whole(HOME, git_too=True)), [])
        want(label + ": programs", m.calls(), [])
        want(label + ": not said", [n for n in names if n not in out], [])
        want(label + ": said", [n for n in not_there if n in out], [])

    m.case(engine_files("new"), **news)
    untouched("a dry-run", ("update", "--dry-run"), ["engine: %s -> %s" % (old["engine"][:7], m.new["engine"][:7]), "stack: %s -> " % old["stack"][:7],
                                                     "plugin toy: ccccccc -> ddddddd", "1.0.0 -> 2.0.0"], exit_code=0)
    want("a dry-run: the lock was made", os.path.exists(os.path.join(HOME, ".plasma", "state")), False)
    put(TMP, "runs.txt", "RUN-7 since noon, `toy resume RUN-7`\n")
    for argv in (("update",), ("update", "toy", "--apply"), ("plugin", "update", "toy", "--apply"), ("update", "plasma", "--apply")):
        untouched("an open run, %s" % " ".join(argv), argv, ["app", "toy", "RUN-7 since noon, `toy resume RUN-7`"], ["did not answer"])
    put(TMP, "runs.txt", "error cannot read the runs")
    untouched("no answer", ("update",), ["app", "toy did not answer", "cannot read the runs", "`plasma plugin add o/toy`"], ["a run of plugin"])
    m.forget("runs.txt")
    # Seen failing: "a project file that cannot be read: exit code = 0, want 1".
    project = os.path.join(lib.PROJECTS, "app.claude.json")
    with open(project) as fh:
        text = fh.read()
    put(HOME, os.path.relpath(project, HOME), "{")
    untouched("a project file that cannot be read", ("update",), ["! app: ", "repair", "/app.claude.json: "], ["a run of plugin"])
    put(HOME, os.path.relpath(project, HOME), text)

    untouched("a dry-run that applies", ("update", "--dry-run", "--apply"), ["--dry-run"])
    with sysutil.lock(os.path.join(lib.STATE, "update.lock"), 0):
        untouched("a second update at the same time", ("update",), ["another"])
        untouched("a second update at the same time, by name", ("update", "toy", "--apply"), ["another"])
    untouched("a checkout that may not write", ("update",), ["toy refusal"], may_write=lambda: (False, "toy refusal"))

    # The engine has a commit of its own: it cannot follow, and nothing else moves.
    sandbox.git(m.engine, "commit", "-q", "--allow-empty", "-m", "mine")
    mine = m.heads()
    code, out = m.run("update")
    want("an engine that cannot follow: (exit code, versions, programs, said)", (code, m.heads(), m.calls(), "local commits" in out), (1, mine, [], True))

    # A run that opens while the old version is being checked.
    m.case(engine_files("new"), **news)
    answers = iter([([], [], []), ([("app", "toy", "RUN-8")], [], [])])
    with patched(plugins, "busy", lambda: next(answers)):
        code, out = m.run("update")
    want("a run that opens meanwhile: (exit code, versions, named)", (code, m.heads(), "RUN-8" in out), (1, old, True))


def only_reported(m, old, news):
    """What does not undo an update: old problems, a row the old version did not have, the two rows judged apart, a tool that does not install."""
    m.case(engine_files("new", rows=OLD_ROWS + [["FAIL", "new row", "never seen"], ["FAIL", "toolchain", "another tool"], ["FAIL", "pr guard", "no answer"]]), **news)
    code, out = m.run("update")
    want("problems that undo nothing: (exit code, versions)", (code, m.heads()), (0, dict(m.new, plugin=PLUGIN_NEW)))
    want("problems that undo nothing: not said", [s for s in ("never seen", "another tool", "no answer") if s not in out], [])
    want("problems that undo nothing: old ones said as new", [s for s in ("since long", "one tool") if s in out], [])
    for step in ("toolchain", "update"):
        m.case(engine_files("new", fails={step: "node does not install"}), **news)
        code, out = m.run("update")
        want("%s fails: (exit code, versions, what to run)" % step, (code, m.heads(), "a tool needs you" in out), (1, dict(m.new, plugin=PLUGIN_NEW), True))

    # A command that writes the setup failed before and fails the same way: the update stays, and the end says why it exits 1.
    # Seen failing: "skills failed before too: (exit code, versions, lines that say so) = (1, <new>, 0), want (1, <new>, 1)".
    for step, command in (("skills", "`plasma skills --apply`"), ("sync", "`plasma sync --apply --all`")):
        m.case(None, **news)
        put(m.engine, "behaviour.json", engine_files("old", fails={step: "since long"})["behaviour.json"])
        code, out = m.run("update")
        said = [l for l in out.splitlines() if l.startswith("! %s failed before this update too" % command)]
        want("%s failed before too: (exit code, versions, lines that say so)" % step, (code, m.heads(), len(said)), (1, dict(m.new, plugin=PLUGIN_NEW), 1))

    # Folders of the person's own are said first and stay; a stack with their edit in the way stays, and the rest moves.
    # A file that already is as the incoming one was not left there by this move. Seen failing with every such file counted: "an edit in the
    # stack's way: (exit code, versions) = (1, <old>), want (0, <the stack old, the rest new>)".
    m.case(engine_files("new"), {"note.txt": "new\n", "zz.txt": "new\n"}, {})
    put(lib.STACK, "note.txt", "mine\n")
    put(lib.STACK, "zz.txt", "new\n")
    code, out = m.run("update")
    want("an edit in the stack's way: (exit code, versions)", (code, m.heads()), (0, {"engine": m.new["engine"], "stack": old["stack"], "plugin": PLUGIN_NEW}))
    want("an edit in the stack's way: named", "note.txt" in out, True)
    m.case(None, **news)
    own = os.path.join(TMP, "own toy")
    if not os.path.isdir(own):
        shutil.copytree(os.path.realpath(m.link), own)
    os.unlink(m.link)
    sandbox.link(own, m.link)
    code, out = m.run("update")
    want("a plugin of the person's own: (exit code, where it leads)", (code, os.path.realpath(m.link)), (0, os.path.realpath(own)))
    first = next((l for l in out.splitlines() if "toy" in l), "")
    want("a plugin of the person's own: not said first", [s for s in ("left alone", "`plasma plugin add o/toy`") if s not in first], [])

    m.case(None, **news)
    mine = os.path.join(TMP, "own engine")
    shutil.copytree(m.engine, mine)
    sandbox.installed_settings(HOME, mine)
    code, out = m.run("update", ROOT=mine)
    want("an engine that is the person's own folder: (exit code, engine HEAD)", (code, head(mine)), (0, old["engine"]))
    want("an engine that is the person's own folder: the first lines name the script", "scripts/maintenance/two_copies.py" in "".join(out.splitlines()[:2]), True)

    # A pin the person froze stays at its commit while the rest moves, the manifest holds only their edit, and its line says why it stays.
    # Seen failing where `track` was not read: "a frozen plugin: (exit code, versions, the manifest is theirs) = (0, <all new>, False), want
    # (0, <the plugin old, the rest new>, True)"; and "a frozen plugin: its line = ['plugin toy: up to date at ccccccc'], want [...]".
    m.case(engine_files("new"), **news)
    tools = json.loads(m.pins)
    tools["tools"][-1].update(track="frozen", why="held for a reason")
    put(lib.STACK, PINS, json.dumps(tools, indent=2) + "\n")
    code, out = m.run("update")
    with open(os.path.join(lib.STACK, PINS)) as fh:
        kept = json.load(fh) == tools
    want("a frozen plugin: (exit code, versions, the manifest is theirs)", (code, m.heads(), kept), (0, dict(m.new, plugin=PLUGIN_OLD), True))
    want("a frozen plugin: its line", [l for l in out.splitlines() if l.startswith("plugin toy")], ["plugin toy: stays at ccccccc, frozen: held for a reason"])

    # The incoming stack releases the pin this machine has frozen: it goes to the newest commit, never back to the one it had here.
    # Seen failing with the frozen commit taken as the newest: "a pin released at a newer commit: (exit code, versions, pins to commit) =
    # (0, {..., 'plugin': 'cccc...'}, True), want (0, {..., 'plugin': 'dddd...'}, False)"; and with a remote that cannot be read taken as a failed move: "a pin released while its remote is
    # silent: (...) = (1, <old>, False), want (0, <new>, False)".
    released = dict(tools, tools=tools["tools"][:-1])
    for label, at, answers in (("at a newer commit", PLUGIN_NEW, 99), ("where it was", PLUGIN_OLD, 99), ("while its remote is silent", PLUGIN_NEW, 0)):
        m.case(engine_files("new"), {PINS: json.dumps(tools, indent=2) + "\n"}, {})
        sandbox.git(lib.STACK, "pull", "-q", "--ff-only")
        pin = plugins.pin_entry("toy", "o/toy", at)
        m.new["stack"] = add(m.seed("stack"), {PINS: json.dumps(dict(released, tools=released["tools"] + [pin]), indent=2) + "\n"}, "released " + label)
        m.answers = answers
        code, out = m.run("update")
        want("a pin released %s: (exit code, versions, pins to commit)" % label, (code, m.heads(), "the pins of your stack changed" in out),
             (0, dict(m.new, plugin=PLUGIN_NEW), at != PLUGIN_NEW))


def asked_once(m, old, news):
    """The plugin's remote answers once and then no more: nothing is asked twice, whether the plugin moves or not.
    Seen failing: "a remote that answers once, a newer plugin: (exit code, versions) = (1, <old>), want (0, <new>)"."""
    for label, plugin, at in (("a newer plugin", {}, PLUGIN_NEW), ("nothing new for the plugin", None, PLUGIN_OLD)):
        m.case(engine_files("new"), news["stack"], plugin)
        m.answers = 1
        code, out = m.run("update")
        want("a remote that answers once, %s: (exit code, versions)" % label, (code, m.heads()), (0, dict(m.new, plugin=at)))


def renamed(m, old, news):
    """The incoming stack names another repository for the plugin, which does not have the newest commit of the one before.
    Seen failing with the commit of the repository before: "a pin whose repository changed: (exit code, versions) = (1, <old>), want (0, <new>)"."""
    m.case(engine_files("new"), {PINS: m.pins.replace("o/toy", "o/renamed")}, {})
    newest = "e" * 40
    m.archives[newest] = dict(TOY, **{"which.txt": newest})

    def remote(argv, timeout, env=None):
        return 0, (newest if "o/renamed" in argv[2] else PLUGIN_NEW) + "\tHEAD\n", ""

    def archive(url, token):
        if "o/renamed" in url and PLUGIN_NEW in url:
            raise plugins.FetchError("o/renamed has no commit " + PLUGIN_NEW)
        return Machine.archive(m, url, token)

    with patched(m, "remote", remote), patched(m, "archive", archive):
        code, out = m.run("update")
    want("a pin whose repository changed: (exit code, versions)", (code, m.heads()), (0, dict(m.new, plugin=newest)))


def interrupted(m, old, news):
    """Ctrl+C while the new version is being checked, and one while the plugins move; then a file that is held on the way back."""
    real = lib.run

    def stop_at_new_sync(args, **k):
        if "sync" in args and head(m.engine) == m.new["engine"]:
            raise KeyboardInterrupt
        return real(args, **k)

    def stop(*a):
        raise KeyboardInterrupt

    for label, where in (("Ctrl+C in the check", (lib, "run", stop_at_new_sync)), ("Ctrl+C between two moves", (plugins, "move_pin", stop))):
        m.case(engine_files("new"), **news)
        before = whole(HOME)
        with patched(*where):
            code, out = m.run("update")
        went_back(m, label, old, before, code, out, "KeyboardInterrupt")
    held_engine(m, old, news)


def stops_half_way(m, old, news):
    """The swap of the engine, or of the stack, fails after its first file, and that file does not go back: HEAD is at the old version and the
    file at the new one. Going back tries again, and says that it is back only when it is.
    Seen failing while going back looked at HEAD alone: "the engine stops half way, free by then: files that changed = ['.plasma/engine/a.txt'],
    want []", "the engine stops half way: (exit code, HEAD, file, said to be back) = (1, <old>, b'new\\n', True), want (1, <old>, b'new\\n', False)"
    and the same of the stack.
    Seen failing while a stack that stopped half way on the way forward did not stop the update: "the stack stops half way, free by then: exit
    code = 0, want 1", "files that changed = ['.claude/setup.txt', '.plasma/engine/a.txt', ..., 'stack/note.txt'], want []"."""
    real = os.replace

    def stopping(first, second, refusals):
        """os.replace, which refuses `second`, and `first` from its second time on, `refusals` times each."""
        left = {os.path.normpath(first): [0] + [1] * refusals, os.path.normpath(second): [1] * refusals}

        def replace(src, dst):
            if any(left.get(os.path.normpath(dst), [])[:1]):
                left[os.path.normpath(dst)].pop(0)
                raise OSError(errno.EIO, "refused by the test", dst)
            del left.get(os.path.normpath(dst), [])[:1]
            return real(src, dst)
        return patched(os, "replace", replace)

    engine = [os.path.join(m.engine, n) for n in ("a.txt", "behaviour.json")]  # the first two files that the swap replaces
    m.case(engine_files("new"), **news)
    before = whole(HOME)
    with stopping(*engine, refusals=1):
        code, out = m.run("update")
    went_back(m, "the engine stops half way, free by then", old, before, code, out, "stopped half way")

    m.case(engine_files("new"), **news)
    before = whole(HOME)
    with stopping(*engine, refusals=99):
        code, out = m.run("update")
    want("the engine stops half way: (exit code, HEAD, file, said to be back)",
         (code, head(m.engine), update.content(engine[0]), "old version is back" in out), (1, old["engine"], b"new\n", False))
    typed = [l.strip() for l in out.splitlines() if l.startswith("    git ")]
    want("the engine stops half way: the commands", (typed, "    plasma update" in out.splitlines()),
         (['git -C "%s" reset --hard %s' % (m.engine, old["engine"])], True))
    for c in typed:
        subprocess.run(c, shell=True, env={**os.environ, **LEVEL}, capture_output=True)
    want("the engine stops half way, the command typed: files that changed", changed(before, whole(HOME)), [])

    stack = [os.path.join(lib.STACK, n) for n in ("note.txt", "zz.txt")]
    for label, refusals in (("the stack stops half way, free by then", 1), ("the stack stops half way", 99)):
        m.case(engine_files("new"), {"note.txt": "new\n", "zz.txt": "new\n"}, {})  # nothing but the stack is wrong
        before = whole(HOME)
        with stopping(*stack, refusals=refusals):
            code, out = m.run("update")
        if refusals == 1:
            went_back(m, label, old, before, code, out, "stopped half way")
        else:
            want(label + ": (exit code, HEAD, file, said to be back)",
                 (code, m.heads(), update.content(stack[0]), "old version is back" in out), (1, old, b"new\n", False))
            want(label + ": said", "the stack is not back: " in out, True)


def already_there(m, old, news):
    """A file of the person's that already was as the incoming one is there after going back, whether its repository had moved or not.
    Seen failing while going back took such a file for its own: "a stack that never moved: not said in ... ['the old version is back, ...']",
    "a stack that moved: files that changed = ['stack/skills/a/zz.txt'], want []" and "an engine that never moved: the last programs = [...]"."""
    theirs = {"note.txt": "new\n", "skills/a/zz.txt": "new\n"}
    engine = dict(engine_files("new", fails={"sync": "no sync"}), **{"skills/a/zz.txt": "new\n"})
    for label, repo, in_the_way in (("a stack that never moved", lib.STACK, "note.txt"), ("a stack that moved", lib.STACK, None),
                                    ("an engine that never moved", m.engine, "a.txt"), ("an engine that moved", m.engine, None)):
        m.case(engine, theirs, {})
        put(repo, "skills/a/zz.txt", "new\n")
        if in_the_way:
            put(repo, in_the_way, "mine\n")
        if in_the_way == "note.txt":
            put(HOME, ".claude/setup.txt", "old mine\n")
        before = whole(HOME)
        code, out = m.run("update")
        went_back(m, label, old, before, code, out)


def held_engine(m, old, news):
    """A file of the engine is held when it must go back: the commands that are printed finish it."""
    if not WINDOWS:
        notrun.append("an engine that is held when it goes back: an open file stops no rename on this system")
        return
    m.case(engine_files("new", fails={"sync": "no sync"}, rows=[]), **news)
    put(m.engine, "same.txt", "an edit of the person's\n")
    before, real, held = whole(HOME), lib.run, []

    def run(args, **k):
        if not held and "sync" in args and head(m.engine) == m.new["engine"]:
            held.append(open(os.path.join(m.engine, "a.txt"), "rb"))
        return real(args, **k)

    with patched(lib, "run", run):
        code, out = m.run("update")
    for fh in held:
        fh.close()
    want("a held engine: (exit code, held, engine HEAD)", (code, len(held), head(m.engine)), (1, 1, m.new["engine"]))
    typed = [l.strip() for l in out.splitlines() if l.startswith("    git ")]
    want("a held engine: the commands", (typed, "    plasma update" in out.splitlines(), "drops" in out),
         (['git -C "%s" reset --hard %s' % (m.engine, old["engine"])], True, True))
    want("a held engine: the commands end", [subprocess.run(c, shell=True, env={**os.environ, **LEVEL}, capture_output=True).returncode for c in typed], [0])
    # Only the person's edit is gone, as the words said, and the update it names goes on from there.
    after = whole(HOME)
    want("a held engine: files that changed", [p for p in changed(before, after) if p != ".claude/setup.txt"], [".plasma/engine/same.txt"])
    want("a held engine: versions", m.heads(), old)
    code, out = m.run("update")
    went_back(m, "a held engine, the update after it", old, dict(before, **{".plasma/engine/same.txt": after[".plasma/engine/same.txt"]}), code, out, "no sync")


# ---------------------------------------------------------------- real
def real_group():
    """The real engine, copied to ~/.plasma/engine of a toy home of its own, updates itself: to a good version, then to one that no import
    survives."""
    if not sysutil.can_symlink():
        notrun.append("real: this account may not make a link, and `plasma init` stops without")
        return
    world = os.path.join(TMP, "real")
    home, seed, bare, bins = (os.path.join(world, n) for n in ("home", "seed", "remote.git", "bin"))
    engine, pins = os.path.join(home, ".plasma", "engine"), os.path.join(home, "stack", "config", "toolchain.json")
    sandbox.copy_engine(seed)
    sandbox.git(seed, "init", "-q")
    first = add(seed, {}, "the first")
    sandbox.git(world, "clone", "-q", "--bare", seed, bare)
    os.makedirs(os.path.dirname(engine))
    sandbox.git(world, "clone", "-q", bare, engine)
    fakebin.script(bins, "mise", MISE)
    put(bins, "installed.json", '["1.0.0"]')
    os.makedirs(os.path.join(world, "tmp"))
    env = sandbox.bare_env(home, os.path.join(world, "tmp"), PATH=fakebin.path_with(bins, PROGRAMS))

    def plasma(*args):
        r = subprocess.run([sys.executable, os.path.join(engine, "bin", "plasma"), *args], env=env, cwd=world, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout

    def end(out):
        return "" if not out else "\n" + out[-3000:]

    code, out = plasma("init", "--yes", "--without", "codex,agy")
    want("the toy home of the real engine" + end(out if code else ""), code, 0)
    put(home, "stack/config/toolchain.json", json.dumps({"tools": [{"name": "node", "version": "1.0.0", "why": "toy"}], "pip": []}, indent=2) + "\n")

    good = add(seed, {"plasma/new_in_this_version.py": "WORD = 'new'\n"}, "a good version")
    sandbox.git(seed, "push", "-q", bare, "HEAD")
    code, out = plasma("update")
    want("good version: exit code" + end(out if code else ""), code, 0)
    want("good version: engine HEAD", head(engine), good)
    with open(pins) as fh:
        want("good version: the tool's pin", json.load(fh)["tools"][0]["version"], "2.0.0")

    with open(os.path.join(seed, "plasma", "cli.py"), encoding="utf-8") as fh:
        cli_text = fh.read()
    add(seed, {"plasma/cli.py": "import no_such_module_here\n" + cli_text}, "a version that cannot be imported")
    sandbox.git(seed, "push", "-q", bare, "HEAD")
    before = whole(home)
    code, out = plasma("update")
    want("broken version: exit code" + end(out if code != 1 else ""), code, 1)
    want("broken version: engine HEAD", (head(engine), first != good), (good, True))
    want("broken version: not said", [s for s in ("no_such_module_here", "the old version is back, and works as before") if s not in out], [])
    want("broken version: files that changed", [p for p in changed(before, whole(home)) if "__pycache__" not in p and not p.startswith((".cache", ".plasma/logs"))], [])
    want("broken version: the old one runs", plasma("--version")[0], 0)


GROUPS = {"swap": swap_group, "trial": trial_group, "stack": stack_group, "update": update_group, "real": real_group}
PARTS = {"update:moves": everything_moves, "update:skills": online_skills, "update:broken": broken_versions, "update:broken-too": lambda *a: broken_versions(*a, half=1),
         "update:stays-away": stays_away, "update:reported": only_reported, "update:asked-once": asked_once, "update:renamed": renamed,
         "update:interrupted": interrupted, "update:half-way": stops_half_way, "update:already-there": already_there}


def main(argv):
    unknown = [a for a in argv if a not in GROUPS and a not in PARTS]
    if unknown:
        print("unknown group %s (the groups: %s)" % (", ".join(unknown), ", ".join(GROUPS)))
        return 2
    if not argv:
        apart([g for g in GROUPS if g != "update"] + list(PARTS))
    for name in argv:
        at, start = looked[0], time.monotonic()
        GROUPS[name]() if name in GROUPS else part_of_update(PARTS[name])
        print("%s: %d check(s) in %d s" % (name, looked[0] - at, time.monotonic() - start))
        want("checks of the group " + name, looked[0] > at or not sysutil.can_symlink(), True)
    for n in notrun:
        print("NOT RUN " + n)
    for f in failures:
        print("FAIL " + f)
    print("%d check(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
