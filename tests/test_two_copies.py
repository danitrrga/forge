#!/usr/bin/env python3
"""A person who builds Plasma moves the machine from their own folder to a clean clone in ~/.plasma/engine, and back. All groups, or the
one named:

  trial    the move by hand, in a toy home with two real copies of the engine and the projects of tests/fixtures/config
  entries  which guard entries of a project's settings `plasma sync` takes for another Plasma folder's
  script   scripts/maintenance/two_copies.py in a toy home that counts as the account's real one, so that Plasma's writers refuse every
           folder but the installed one; its parts, each in a process of its own:
             script:look    looking only, and what stops it before it changes anything
             script:stops   a stop after each step, finished once by the undo and once by a second run
             script:move    the whole move, a second run, the undo

Runs on Windows, macOS and Linux.

Red while `sync` knew only the entries of its own checkout:
  FAIL guard entries of hooked-app after the clean clone wrote = 2, want 1
  FAIL doctor's guard row of hooked-app after the clean clone wrote ... holds 2 guard entries ... = ['FAIL'], want ['PASS']
  FAIL a checkout that exists: entries = 2, want 1
Red of the group `entries` on the finished skills._wrote_guard with one thing changed:
  a match by the script's name    FAIL a project's own copy: still there = False, want True
  the program compared too        FAIL written by another Python: entries = 2, want 1
  no question about bin/plasma    FAIL a folder that is not Plasma's: still there = False, want True
  no question about a full path   FAIL a relative path: still there = False, want True
  the quotes not compared         FAIL a variable that the shell fills in: still there = False, want True   (not on Windows)
  the early return blind to them  FAIL a checkout that exists, the guard turned off since: entries = [<the other checkout's>], want []
Red of the group `script` on the finished script with one thing changed:
  without the launcher step       FAIL `plasma` through the launcher runs = "the person's folder", want 'the clean clone'
  the row after the writing       FAIL after step 3, the clean clone may write = False, want True
  the undo's row written by the   FAIL two_copies.py --undo --apply: exit code ... "refusing to write <home>/.claude/settings.json, a real store of
  person's folder                 this account: <home>/plasma is not the checkout this machine runs (<home>/.plasma/engine)" = 1, want 0
  a launcher written anew         FAIL the launchers after the move, and as the installers write them for the clean clone: that differ = ['plasma'], want []
  the person's launcher replaced  FAIL a launcher of the person's own, after the step = {'plasma.cmd.before-two-copies': b'echo mine\\n', ...},
                                  want {'plasma.cmd': b'echo mine\\n'}
  the guard not tried first       FAIL a clean clone whose guard does not import: files that changed = ['.claude/settings.json', ...], want []
                                  FAIL the undo to a folder whose guard does not import: files that changed = ['.claude/settings.json', ...], want []
  no look at where it came from   FAIL a third copy, --undo --apply: files that changed = ['.claude/settings.json', ...], want []
                                  FAIL --point with another folder: files that changed = ['.claude/settings.json', ...], want []
  a clean clone taken as it is    FAIL the commit of the clean clone = '<the older one>', want '<the newest>'
  one text for every failed step  FAIL an undo whose first step fails: (the way out is said, the command that failed is named as the way back) =
                                  (False, True), want (True, False)
  the steps asked under the lock  FAIL something else in the clean clone's place: files that changed = ['.plasma/state/update.lock'], want []
"""
import concurrent.futures
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

TMP = sandbox.mkdtemp("two-copies-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
os.environ.update(sandbox.GIT_ENV)
os.environ.pop("CLAUDE_PROJECT_DIR", None)
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, skills, sysutil  # noqa: E402

sandbox.assert_toy_homes(lib, HOME)

WINDOWS = os.name == "nt"
SCRIPTS = [row[0] for row in skills.GUARDS]
failures, notrun, looked = [], [], [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def settings_of(project):
    return os.path.join(project, ".claude", "settings.local.json")


def guards(project):
    """The hook entries of the project's settings that run a guard script, whoever wrote them."""
    return [h for groups in load(settings_of(project)).get("hooks", {}).values() for g in groups for h in g["hooks"]
            if any(s in lib.hook_text(h) for s in SCRIPTS)]


# ---------------------------------------------------------------- trial
GUARDED = {"app": 2, "hooked-app": 1, "plasma": 1}  # how many guards each project turns on; frozen-app turns one on, and is then frozen


ROOTED = {"plasma": "<ROOT>", "tool": "<ROOT>/plugins/tool"}  # as `plasma init` writes the first
ASK = """import os
runs = os.path.join(os.path.dirname(os.path.expanduser("~")), "runs.txt")
print(open(runs).read() if os.path.exists(runs) else "", end="")
"""


class Machine:
    """A toy home that runs Plasma from the person's own folder, ~/plasma, which is a clone of a remote that is a folder."""

    def __init__(self, real=False):
        """`real`: the toy home counts as the account's own, and it has what the script looks for: Plasma's own project and one below it written
        as `<ROOT>`, a plugin linked from the person's folder and one from elsewhere, and a stack in git."""
        self.seed, self.bare, self.bins = (os.path.join(TMP, n) for n in ("seed", "remote.git", "bin"))
        self.own, self.clean = os.path.join(HOME, "plasma"), os.path.join(HOME, ".plasma", "engine")
        self.settings = os.path.join(HOME, ".claude", "settings.json")
        seed = self.seed
        sandbox.copy_engine(seed)
        if real:
            with open(os.path.join(seed, "plasma", "sysutil.py"), "a", encoding="utf-8", newline="") as fh:
                fh.write('\n\ndef real_home():\n    return os.path.expanduser("~")\n')
        sandbox.git(seed, "init", "-q")
        sandbox.git(seed, "add", "-A")
        sandbox.git(seed, "commit", "-q", "-m", "the engine")
        sandbox.git(TMP, "clone", "-q", "--bare", seed, self.bare)
        sandbox.git(TMP, "clone", "-q", self.bare, self.own)
        stack = sandbox.stack_of(HOME)
        sandbox.seed(self.own, stack=stack)
        # A frozen tool: `plasma update` asks nobody for a newer one, so the toy needs no mise.
        put(os.path.join(stack, "config", "toolchain.json"),
            json.dumps({"tools": [{"name": "node", "version": "1.0.0", "track": "frozen", "why": "toy"}], "pip": []}, indent=2) + "\n")
        sandbox.make_skill(os.path.join(stack, "skills"), "toy-common")
        put(os.path.join(HOME, ".plasma", "credentials", "secrets.json"), "{}\n")
        os.chmod(os.path.join(HOME, ".plasma", "credentials", "secrets.json"), 0o600)
        self.projects = {}
        folder = os.path.join(stack, "config", "projects")
        for name in sorted(os.listdir(folder)):
            doc = load(os.path.join(folder, name))
            project = doc["project"]
            self.projects[project] = (self.own if project == "plasma" else os.path.join(self.own, "plugins", "tool") if real and project == "tool"
                                      else os.path.join(HOME, "projects", project))
            os.makedirs(self.projects[project], exist_ok=True)
            doc["project_path"] = "~/" + os.path.relpath(self.projects[project], HOME).replace(os.sep, "/")
            doc["command_guard"] = project in GUARDED or project == "frozen-app"
            doc["worktree_guard"] = project == "app"
            if real:
                doc["project_path"] = ROOTED.get(project, doc["project_path"])
                doc["plugins"] = ["toy", "quiet"] if project == "app" else []
                doc["writes_tracked_files"] = project != "plasma"
            put(os.path.join(folder, name), json.dumps(doc, indent=2) + "\n")
        self.frozen = os.path.join(folder, "frozen-app.claude.json")
        if real:
            self.plugin("toy", os.path.join(self.own, "plugins", "toy"), {"plasma-plugin.json": '{"busy": ["ask.py"]}', "ask.py": ASK})
            self.plugin("quiet", os.path.join(HOME, "elsewhere", "quiet"), {"plasma-plugin.json": "{}"})
            sandbox.git(stack, "init", "-q")
            sandbox.git(stack, "add", "-A")
            sandbox.git(stack, "commit", "-q", "-m", "the stack")
        os.makedirs(os.path.join(TMP, "tmp"))
        path = [os.path.join(HOME, ".local", "bin"), fakebin.path_with(self.bins, ("python3", "git", "sh"))]
        if WINDOWS:
            path.append(os.path.dirname(sys.executable))  # bin/plasma.cmd looks for `python` on PATH
        self.env = sandbox.bare_env(HOME, os.path.join(TMP, "tmp"), PATH=os.pathsep.join(path))

    @staticmethod
    def plugin(name, folder, files):
        for rel, text in files.items():
            put(os.path.join(folder, rel), text)
        sandbox.git(folder, "init", "-q")
        sandbox.git(folder, "remote", "add", "origin", "https://github.com/o/%s.git" % name)
        os.makedirs(os.path.join(HOME, ".plasma", "plugins"), exist_ok=True)
        sandbox.link(folder, os.path.join(HOME, ".plasma", "plugins", name))

    def writes(self, root):
        self.plasma(root, "skills", "--apply")
        self.plasma(root, "sync", "--apply", "--all")

    def ready(self):
        """The person's folder wrote the machine and `plasma` starts it; one project is frozen since."""
        self.writes(self.own)
        self.launcher(self.own)
        put(self.frozen, json.dumps(dict(load(self.frozen), frozen=True), indent=2) + "\n")
        self.plasma(self.own, "sync", "--apply", "--all")

    def run(self, label, argv, code=0):
        r = subprocess.run(argv, env=self.env, cwd=TMP, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, encoding="utf-8", errors="replace")
        if code is not None:
            want("%s: exit code%s" % (label, "" if r.returncode == code else "\n" + r.stdout[-3000:]), r.returncode, code)
        return r.stdout

    def plasma(self, root, *args, code=0):
        return self.run("%s of %s" % (" ".join(args), os.path.relpath(root, HOME)), [sys.executable, os.path.join(root, "bin", "plasma"), *args], code)

    def launcher(self, root):
        """`plasma` of ~/.local/bin starts the engine at `root`, as the installers write it."""
        path, rel = os.path.join(HOME, ".local", "bin", "plasma"), os.path.relpath(root, HOME)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if WINDOWS:
            put(path + ".cmd", '@"%%~dp0..\\..\\%s\\bin\\plasma.cmd" %%*\r\n' % rel)
            put(path, '#!/bin/sh\nhere=$(cd "$(dirname "$0")" && pwd)\nexec python -P "$here/../../%s/bin/plasma" "$@"\n' % rel.replace("\\", "/"))
        else:
            if os.path.lexists(path):
                os.unlink(path)
            sysutil.symlink(os.path.join(root, "bin", "plasma"), path)

    def typed(self):
        """What `plasma update --dry-run`, typed in a shell, says about the engine."""
        out = self.run("plasma update --dry-run", [shutil.which("plasma", path=self.env["PATH"]), "update", "--dry-run"])
        return [l for l in out.splitlines() if l.startswith("engine: ")]

    def installed(self, old, new):
        """The session-start row of ~/.claude/settings.json names `new` where it named `old`."""
        doc, turned = load(self.settings), 0
        for g in doc["hooks"]["SessionStart"]:
            for h in g["hooks"]:
                if "session-start" in lib.hook_text(h):
                    for a, b in ((old, new), (old.replace("\\", "/"), new.replace("\\", "/"))):
                        h.update(json.loads(json.dumps(h).replace(json.dumps(a)[1:-1] + "/bin", json.dumps(b)[1:-1] + "/bin")))
                    turned += new.replace("\\", "/") in lib.hook_text(h).replace("\\", "/")
        want("session-start rows turned to %s" % os.path.relpath(new, HOME), turned, 1)
        put(self.settings, json.dumps(doc, indent=2) + "\n")
        want("the folder this machine runs", lib.installed_root(), os.path.realpath(new))

    def written(self):
        """The user's settings and each project's. The order of the rules and of the hook groups is left out: a rule taken out and put back
        comes last, and Claude Code reads neither list in order."""
        docs = {p: load(p) for p in [self.settings] + [settings_of(d) for d in self.projects.values()]}
        for doc in docs.values():
            for lists in (doc.get("permissions", {}), doc.get("hooks", {})):
                lists.update({k: sorted(v, key=json.dumps) for k, v in lists.items() if isinstance(v, list)})
        return docs

    def guarded(self, when, root):
        """Each guarded project has its guards from `root` and no other; the frozen one keeps the person's folder's."""
        for project, count in GUARDED.items():
            found = guards(self.projects[project])
            want("guard entries of %s after %s wrote" % (project, when), len(found), count)
            want("%s after %s wrote: entries of another folder" % (project, when),
                 [lib.hook_text(h) for h in found if root.replace("\\", "/") + "/hooks/" not in lib.hook_text(h)], [])
        want("guard entries of the frozen project after %s wrote" % when,
             [self.own.replace("\\", "/") + "/hooks/" in lib.hook_text(h) for h in guards(self.projects["frozen-app"])], [True])

    def look(self, when, root):
        """`guarded`, and `doctor` of `root` agrees."""
        self.guarded(when, root)
        for project in GUARDED:
            rows = [l.split(None, 2) for l in self.plasma(root, "doctor", project, code=None).splitlines() if " guard " in l]
            rows = [r for r in rows if r[0] in ("PASS", "FAIL") and r[2].startswith(project + " ")]
            want("doctor's guard row of %s after %s wrote%s" % (project, when, "".join("\n" + " ".join(r) for r in rows if r[0] == "FAIL")),
                 [r[0] for r in rows], ["PASS"])


def trial_group():
    if not sysutil.can_symlink():
        notrun.append("trial: this account may not make a link, and `plasma skills` stops without")
        return
    m = Machine()
    m.ready()
    m.look("the person's folder", m.own)
    want("before the move, what `plasma` says of the engine", ["left alone" in l for l in m.typed()], [True])
    before = m.written()

    start = time.monotonic()
    sandbox.git(TMP, "clone", "-q", m.bare, m.clean)
    sandbox.git(m.clean, "config", "core.hooksPath", os.path.join(m.clean, "githooks").replace("\\", "/"))
    want("the clean clone is refused before the row names it", "is not the checkout this machine runs" in m.plasma(m.clean, "sync", "--apply", "--all", code=None), True)
    m.installed(m.own, m.clean)
    m.writes(m.clean)
    m.launcher(m.clean)
    print("trial: the move took %d s" % (time.monotonic() - start))
    m.look("the clean clone", m.clean)
    want("after the move, what `plasma` says of the engine", m.typed(), ["engine: up to date"])

    start = time.monotonic()
    m.installed(m.clean, m.own)
    m.writes(m.own)
    m.launcher(m.own)
    print("trial: the way back took %d s" % (time.monotonic() - start))
    m.look("the person's folder again", m.own)
    want("after the way back, what `plasma` says of the engine", ["left alone" in l for l in m.typed()], [True])
    after = m.written()
    want("settings that differ after the way back", [os.path.relpath(p, HOME) for p in before if before[p] != after[p]], [])


# ---------------------------------------------------------------- entries
def entry(words, windows=WINDOWS):
    """A guard entry as Plasma writes it on a system: a program and its arguments on Windows, a shell line elsewhere."""
    fields = {"command": words[0], "args": words[1:]} if windows else {"command": " ".join(words)}
    return dict({"type": "command"}, **fields, timeout=10)


def entries_group():
    put(lib.SETTINGS, json.dumps({"integrations": {}}))
    here = lib.ROOT.replace("\\", "/")
    base = os.path.join(TMP, "entries").replace("\\", "/")
    other, gone, theirs = base + "/other", base + "/gone", base + "/not-plasma"
    put(other + "/bin/plasma", "")
    os.makedirs(theirs + "/hooks")
    python = sysutil.interpreter().replace("\\", "/") if WINDOWS else "python3"

    def words(root, script=SCRIPTS[0], name="toy", program=python):
        return [program, "-P", "%s/hooks/%s" % (root, script), "--project", name]

    def write(label, there, **fields):
        """The entries of a project whose settings held `there`, after Plasma wrote them."""
        project = os.path.join(TMP, "entries", "projects", label.replace(" ", "-").replace("'", ""))
        there = there(project.replace("\\", "/")) if callable(there) else there
        put(settings_of(project), json.dumps({"permissions": {"allow": ["Edit"]}, "hooks": {"PreToolUse": [{"hooks": [there]}]}}))
        skills.write_settings_local(lib.Ctx(True, None, False), dict({"project": "toy", "project_path": project}, **fields))
        return there, guards(project)

    ours = {s: entry(words(here, s)) for s in SCRIPTS}
    for label, there in (("a checkout that exists", entry(words(other))),
                         ("a checkout that is gone", entry(words(gone))),
                         ("written by another Python", entry(words(other, program="C:/Python399/python.exe" if WINDOWS else "/opt/python3.99")))):
        _, found = write(label, there, command_guard=True)
        want("%s: entries" % label, len(found), 1)
        want("%s: the entry left" % label, found[-1:], [ours[SCRIPTS[0]]])
        want("%s, the guard turned off since: entries" % label, write(label + " off", there)[1], [])
    _, found = write("the worktree guard", entry(words(other, SCRIPTS[1])), worktree_guard=True)
    want("the worktree guard of another checkout: entries", found, [ours[SCRIPTS[1]]])

    for label, there in (("a project's own copy", lambda project: (put(project + "/.claude/hooks/" + SCRIPTS[0], ""), entry(words(project + "/.claude")))[1]),
                         ("another project's name", entry(words(other, name="someone"))),
                         ("extra arguments", entry(words(other) + ["--more"])),
                         ("no arguments", entry(words(other)[:3])),
                         ("a relative path", entry(words("other"))),
                         ("a folder that is not Plasma's", entry(words(theirs))),
                         ("another script", entry(words(other, "my_" + SCRIPTS[0]))),
                         ("the form of the other system", entry(words(other), windows=not WINDOWS)),
                         *([] if WINDOWS else [("a variable that the shell fills in", entry(words("/opt/$ENGINE")))])):
        for state, fields in (("", {"command_guard": True}), (", the guard off", {})):
            there_now, found = write(label + state, there, **fields)
            want("%s%s: still there" % (label, state), there_now in found, True)
            want("%s%s: entries" % (label, state), len(found), 2 if fields else 1)


# ---------------------------------------------------------------- script
SCRIPT = os.path.join("scripts", "maintenance", "two_copies.py")
STEP = "import runpy, sys; line, do = runpy.run_path(sys.argv[1])['STEPS'][int(sys.argv[2])](); print(line); do and do()"
MAY_WRITE = "import sys; sys.path.insert(0, sys.argv[1]); from plasma import lib; print(lib.may_write()[0])"
ROW = 3  # the step that points the session-start row at the clean clone
OWN, CLEAN = "the person's folder", "the clean clone"
LAUNCHERS = ("plasma.cmd", "plasma") if WINDOWS else ("plasma",)


def two_copies(m, *args, root=None, code=0):
    return m.run(" ".join(("two_copies.py",) + args), [sys.executable, os.path.join(root or m.own, SCRIPT), *args], code)


def whole(folder, skip=()):
    """{path: bytes, or where a link leads} below `folder`, without the folders `skip`."""
    out = {}
    for d, dirs, names in os.walk(folder):
        rel = os.path.relpath(d, folder).replace(os.sep, "/") + "/"
        rel = "" if rel == "./" else rel
        links = [n for n in dirs + names if os.path.islink(os.path.join(d, n))]
        out.update({rel + n: os.readlink(os.path.join(d, n)) for n in links})
        dirs[:] = [n for n in dirs if rel + n not in skip]
        for n in set(names) - set(links):
            with open(os.path.join(d, n), "rb") as fh:
                out[rel + n] = fh.read()
    return out


def changed(before, after):
    return sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))


def runs(m):
    """Which folder `plasma`, typed in a shell, runs."""
    said = m.typed()
    return OWN if ["left alone" in l for l in said] == [True] else CLEAN if said == ["engine: up to date"] else said


def launchers():
    return whole(os.path.join(HOME, ".local", "bin"))


def ready():
    m = Machine(real=True)
    m.ready()
    return m


def untouched(m, label, args, names, code, not_there=(), **at):
    """The script says `names`, and changes no file of the home, but for the log of a guard that was tried: it notes what it refused, as after
    `plasma doctor`."""
    log = (".plasma/logs",)
    before = whole(HOME, log)
    out = two_copies(m, *args, code=code, **at)
    print(out)
    want(label + ": files that changed", changed(before, whole(HOME, log)), [])
    missing = [n for n in names if n not in out]
    want(label + ": not said" + ("\n" + out[-3000:] if missing else ""), missing, [])
    want(label + ": said", [n for n in not_there if n in out], [])


@contextlib.contextmanager
def broken_guard(root):
    """The command guard of `root` half edited, as an import that fails."""
    path = os.path.join(root, "hooks", SCRIPTS[0])
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    put(path, "import half_edited\n" + text)
    yield
    put(path, text)


def script_look():
    m = ready()

    untouched(m, "looking only", (), ["frozen-app", "`plasma plugin add o/toy`", 'git -C "%s" status' % lib.STACK, "push", "restart", "--apply",
                                   "plugin quiet: not asked"], 0, ["plugin add o/quiet", "left alone"])
    untouched(m, "looking at the undo", ("--undo",), ["--apply"], 0)
    put(os.path.join(TMP, "runs.txt"), "RUN-7 since noon\n")
    for args in (("--apply",), ("--undo", "--apply")):
        untouched(m, "an open run, " + " ".join(args), args, ["app", "toy", "RUN-7 since noon"], 1)
    os.unlink(os.path.join(TMP, "runs.txt"))

    # A launcher that starts neither folder is the person's, and so is one that is not there.
    ours = launchers()
    for name in ours:
        os.unlink(os.path.join(HOME, ".local", "bin", name))
    path = os.path.join(HOME, ".local", "bin", LAUNCHERS[0])
    put(path, "echo mine\n")
    for args, old, new in (((), m.own, m.clean), (("--undo",), m.clean, m.own)):
        by_hand = "if it starts %s, point it at %s by hand" % (lib.short(old), lib.short(new))
        untouched(m, "a launcher of the person's own" + " ".join(("",) + args), args,
                  ["%s, left alone" % lib.short(os.path.join(HOME, ".local", "bin", n)) for n in LAUNCHERS] + [by_hand], 0)
    m.run("the launcher step", [sys.executable, "-c", STEP, os.path.join(m.own, SCRIPT), "5"])
    want("a launcher of the person's own, after the step", launchers(), {LAUNCHERS[0]: b"echo mine\n"})
    os.unlink(path)
    m.launcher(m.own)
    want("the launchers of the toy home", launchers(), ours)

    # What stops a later step is said before the first one, which alone could be done.
    put(os.path.join(m.clean, "note.txt"), "mine\n")
    untouched(m, "something else in the clean clone's place", ("--apply",), ["move it away"], 1)
    sandbox.rmtree(m.clean)
    sandbox.git(TMP, "clone", "-q", m.bare, m.clean)
    untouched(m, "the clean clone itself", ("--apply",), ["is the clean clone"], 1, root=m.clean)
    untouched(m, "looking, a clean clone there already", (), ["2. would: bring", "`git pull --ff-only`"], 0)
    with broken_guard(m.clean):
        untouched(m, "a clean clone whose guard does not import", ("--apply",), [SCRIPTS[0], "half_edited"], 1)
    os.unlink(os.path.join(m.clean, SCRIPT))
    untouched(m, "a clean clone without the script", ("--apply",), ["pull"], 1)
    sandbox.rmtree(m.clean)
    worktree, third = os.path.join(TMP, "worktree"), os.path.join(TMP, "third")
    sandbox.git(m.own, "worktree", "add", "-q", "--detach", worktree)
    untouched(m, "a linked worktree", ("--apply",), ["linked worktree"], 1, root=worktree)
    sandbox.git(TMP, "clone", "-q", m.bare, third)
    m.installed(m.own, third)
    untouched(m, "a machine that runs a third folder", ("--apply",), [third], 1)
    untouched(m, "a folder outside the home folder", ("--apply",), ["outside your home folder"], 1, root=third)
    put(m.settings, "{}\n")
    untouched(m, "a machine that runs no folder yet", ("--apply",), ["sync --apply --all"], 1)


def script_stops():
    m = ready()
    before, bins = m.written(), launchers()

    def stop_after(n):
        """The one step, in a program of its own, as a machine that goes off right after it leaves things."""
        when = "after step %d, " % n
        m.run("step %d" % n, [sys.executable, "-c", STEP, os.path.join(m.own, SCRIPT), str(n)])
        for name, root, may in ((OWN, m.own, n < ROW), (CLEAN, m.clean, n >= ROW)):
            got = os.path.isdir(root) and m.run(when + name, [sys.executable, "-c", MAY_WRITE, root]).strip() == "True"
            want(when + name + " may write", got, may)
        files = [w.strip("'\"") for d in m.projects.values() for h in guards(d) for w in lib.hook_text(h).split() if w.strip("'\"").endswith(".py")]
        want(when + "guard entries", len(files), sum(GUARDED.values()) + 1)
        want(when + "guard entries whose file is gone", [f for f in files if not os.path.isfile(f)], [])

    for n in range(ROW + 1):
        stop_after(n)
    two_copies(m, "--undo", "--apply")
    m.guarded("the undo of a move cut off", m.own)
    want("after the undo of a move cut off, `plasma` through the launcher runs", runs(m), OWN)
    want("the undo of a move cut off: settings that differ", [os.path.relpath(p, HOME) for p in changed(before, m.written())], [])
    want("the undo of a move cut off: launchers that differ", changed(bins, launchers()), [])

    for n in range(ROW, ROW + 2):
        stop_after(n)
    two_copies(m, "--apply")
    m.guarded("the run that finishes a move cut off", m.clean)
    want("after the run that finishes a move cut off, `plasma` through the launcher runs", runs(m), CLEAN)

    # The clean clone's copy of the script does not run, and the undo needs it: the way out that the script and the guide name.
    put(os.path.join(m.clean, SCRIPT), "raise SystemExit(3)\n")
    out = two_copies(m, "--undo", "--apply", code=1)
    print(out)
    want("an undo whose first step fails: (the way out is said, the command that failed is named as the way back)",
         ("move %s away" % lib.short(m.clean) in out and "`python bin/plasma sync --apply --all`" in out, "--undo" in out), (True, False))
    os.rename(m.clean, m.clean + "-away")
    m.plasma(m.own, "sync", "--apply", "--all")
    two_copies(m, "--undo", "--apply")
    m.guarded("the way out", m.own)
    want("after the way out, `plasma` through the launcher runs", runs(m), OWN)
    want("the way out: settings that differ", [os.path.relpath(p, HOME) for p in changed(before, m.written())], [])
    want("the way out: launchers that differ", changed(bins, launchers()), [])


def script_move():
    m = ready()
    generated = (".git", ".claude", ".codex", "plugins/tool")  # git's own, and what Plasma writes in each project: the folder is one, and holds one
    before, bins, mine = m.written(), launchers(), whole(m.own, generated)

    # A clean clone that an undo left there is one commit behind, and first has a file of the person's in the way.
    sandbox.git(TMP, "clone", "-q", m.bare, m.clean)
    put(os.path.join(m.seed, "new.txt"), "new\n")
    sandbox.git(m.seed, "add", "new.txt")
    sandbox.git(m.seed, "commit", "-q", "-m", "newer")
    sandbox.git(m.seed, "push", "-q", m.bare, "HEAD")
    put(os.path.join(m.clean, "new.txt"), "mine\n")
    out = two_copies(m, "--apply", code=1)
    want("a clean clone that git does not bring up to date: git's own words are there", "untracked working tree files would be overwritten" in out, True)
    want("a clean clone that git does not bring up to date: the folder this machine runs", lib.installed_root(), os.path.realpath(m.own))
    os.unlink(os.path.join(m.clean, "new.txt"))

    print(two_copies(m, "--apply"))
    want("the commit of the clean clone", *(sandbox.git(r, "rev-parse", "HEAD").strip() for r in (m.clean, m.seed)))
    m.guarded("the move", m.clean)
    want("`plasma` through the launcher runs", runs(m), CLEAN)
    want("the folder this machine runs", lib.installed_root(), os.path.realpath(m.clean))
    want("files of the person's folder that changed", changed(mine, whole(m.own, generated)), [])
    want("the paths in the stack", [load(os.path.join(os.path.dirname(m.frozen), n + ".claude.json"))["project_path"] for n in ROOTED],
         ["~/plasma", "~/plasma/plugins/tool"])
    want("the clean clone's git hooks", sandbox.git(m.clean, "config", "--local", "core.hooksPath").strip(), m.clean.replace("\\", "/") + "/githooks")
    want("the folder the clean clone says the machine came from", sandbox.git(m.clean, "config", "--local", "plasma.from").strip(), m.own)
    moved = launchers()
    m.launcher(m.clean)
    want("the launchers after the move, and as the installers write them for the clean clone: that differ", changed(moved, launchers()), [])
    if WINDOWS:
        m.run("the launcher of Git Bash", [shutil.which("sh", path=m.env["PATH"]), os.path.join(HOME, ".local", "bin", "plasma"), "--version"])

    records = (".plasma/state", ".plasma/logs", ".cache")
    moved = whole(HOME, records)
    two_copies(m, "--apply")
    want("a second run on a finished move: files that changed", changed(moved, whole(HOME, records)), [])

    third, gone = os.path.join(HOME, "third"), os.path.join(HOME, "gone")
    sandbox.git(TMP, "clone", "-q", m.bare, third)
    for args in (("--undo", "--apply"), ("--apply",)):
        untouched(m, "a third copy, " + " ".join(args), args, ["%s is not the folder" % third], 1, root=third)
    for label, folder in (("another folder", third), ("a relative one", os.path.relpath(m.own, TMP))):
        untouched(m, "--point with " + label, ("--point", folder), [folder + " is not the folder"], 1, root=m.clean)
    sandbox.git(m.clean, "config", "plasma.from", gone)
    untouched(m, "--point with the folder it came from, gone since", ("--point", gone), [gone + " is not the folder"], 1, root=m.clean)
    sandbox.git(m.clean, "config", "--unset", "plasma.from")
    typed = ["git", "-C", m.clean, "config", "plasma.from", m.own]
    untouched(m, "the undo of a clone that does not say where it came from", ("--undo", "--apply"), ['`git -C "%s" config plasma.from "%s"`' % (m.clean, m.own)], 1)
    m.run("what it says to type", typed)

    with broken_guard(m.own):
        untouched(m, "the undo to a folder whose guard does not import", ("--undo", "--apply"), [SCRIPTS[0], "half_edited"], 1)
    two_copies(m, "--undo", "--apply")
    m.guarded("the undo", m.own)
    want("after the undo, `plasma` through the launcher runs", runs(m), OWN)
    want("the undo: settings that differ", [os.path.relpath(p, HOME) for p in changed(before, m.written())], [])
    want("the undo: launchers that differ", changed(bins, launchers()), [])


PARTS = {"script:look": script_look, "script:stops": script_stops, "script:move": script_move}


def script_group():
    if not sysutil.can_symlink():
        notrun.append("script: this account may not make a link, and `plasma skills` stops without")
        return
    apart(PARTS)


def apart(names):
    """These groups or parts, each in a process and a toy home of its own, at the same time."""
    def run(name):
        return subprocess.run([sys.executable, os.path.abspath(__file__), name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))

    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for name, r in zip(names, pool.map(run, names)):
            print(r.stdout)
            counted = re.findall(r"^%s: (\d+) check\(s\)" % name, r.stdout, re.M)
            looked[0] += sum(map(int, counted))
            want("%s: (times it said its count, exit code)" % name, (len(counted), r.returncode), (1, 0))


GROUPS = {"trial": trial_group, "entries": entries_group, "script": script_group}


def main(argv):
    unknown = [a for a in argv if a not in GROUPS and a not in PARTS]
    if unknown:
        print("unknown group %s (the groups: %s)" % (", ".join(unknown), ", ".join(GROUPS)))
        return 2
    if not argv:
        apart(GROUPS)
    for name in argv:
        at, start = looked[0], time.monotonic()
        dict(GROUPS, **PARTS)[name]()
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
