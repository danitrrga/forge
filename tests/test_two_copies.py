#!/usr/bin/env python3
"""A person who builds Plasma moves the machine from their own folder to a clean clone in ~/.plasma/engine, and back. All groups, or the
one named:

  trial    the move by hand, in a toy home with two real copies of the engine and the projects of tests/fixtures/config
  entries  which guard entries of a project's settings `plasma sync` takes for another Plasma folder's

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
"""
import json
import os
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


class Machine:
    """A toy home that runs Plasma from the person's own folder, ~/plasma, which is a clone of a remote that is a folder."""

    def __init__(self):
        seed, self.bare, self.bins = (os.path.join(TMP, n) for n in ("seed", "remote.git", "bin"))
        self.own, self.clean = os.path.join(HOME, "plasma"), os.path.join(HOME, ".plasma", "engine")
        self.settings = os.path.join(HOME, ".claude", "settings.json")
        sandbox.copy_engine(seed)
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
            self.projects[project] = self.own if project == "plasma" else os.path.join(HOME, "projects", project)
            os.makedirs(self.projects[project], exist_ok=True)
            doc["project_path"] = "~/" + os.path.relpath(self.projects[project], HOME).replace(os.sep, "/")
            doc["command_guard"] = project in GUARDED or project == "frozen-app"
            doc["worktree_guard"] = project == "app"
            put(os.path.join(folder, name), json.dumps(doc, indent=2) + "\n")
        self.frozen = os.path.join(folder, "frozen-app.claude.json")
        os.makedirs(os.path.join(TMP, "tmp"))
        path = [os.path.join(HOME, ".local", "bin"), fakebin.path_with(self.bins, ("python3", "git", "sh"))]
        if WINDOWS:
            path.append(os.path.dirname(sys.executable))  # bin/plasma.cmd looks for `python` on PATH
        self.env = sandbox.bare_env(HOME, os.path.join(TMP, "tmp"), PATH=os.pathsep.join(path))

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
        path = os.path.join(HOME, ".local", "bin", "plasma.cmd" if WINDOWS else "plasma")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if WINDOWS:
            put(path, '@"%s" %%*\r\n' % os.path.join(root, "bin", "plasma.cmd"))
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

    def look(self, when, root):
        """Each guarded project has its guards from `root` and no other, and `doctor` of `root` agrees; the frozen one keeps the person's folder's."""
        for project, count in GUARDED.items():
            found = guards(self.projects[project])
            want("guard entries of %s after %s wrote" % (project, when), len(found), count)
            want("%s after %s wrote: entries of another folder" % (project, when),
                 [lib.hook_text(h) for h in found if root.replace("\\", "/") + "/hooks/" not in lib.hook_text(h)], [])
            rows = [l.split(None, 2) for l in self.plasma(root, "doctor", project, code=None).splitlines() if " guard " in l]
            rows = [r for r in rows if r[0] in ("PASS", "FAIL") and r[2].startswith(project + " ")]
            want("doctor's guard row of %s after %s wrote%s" % (project, when, "".join("\n" + " ".join(r) for r in rows if r[0] == "FAIL")),
                 [r[0] for r in rows], ["PASS"])
        want("guard entries of the frozen project after %s wrote" % when,
             [self.own.replace("\\", "/") + "/hooks/" in lib.hook_text(h) for h in guards(self.projects["frozen-app"])], [True])


def trial_group():
    if not sysutil.can_symlink():
        notrun.append("trial: this account may not make a link, and `plasma skills` stops without")
        return
    m = Machine()

    def writes(root):
        m.plasma(root, "skills", "--apply")
        m.plasma(root, "sync", "--apply", "--all")

    writes(m.own)
    m.launcher(m.own)
    put(m.frozen, json.dumps(dict(load(m.frozen), frozen=True), indent=2) + "\n")
    m.plasma(m.own, "sync", "--apply", "--all")
    m.look("the person's folder", m.own)
    want("before the move, what `plasma` says of the engine", ["left alone" in l for l in m.typed()], [True])
    before = m.written()

    start = time.monotonic()
    sandbox.git(TMP, "clone", "-q", m.bare, m.clean)
    sandbox.git(m.clean, "config", "core.hooksPath", os.path.join(m.clean, "githooks").replace("\\", "/"))
    want("the clean clone is refused before the row names it", "is not the checkout this machine runs" in m.plasma(m.clean, "sync", "--apply", "--all", code=None), True)
    m.installed(m.own, m.clean)
    writes(m.clean)
    m.launcher(m.clean)
    print("trial: the move took %d s" % (time.monotonic() - start))
    m.look("the clean clone", m.clean)
    want("after the move, what `plasma` says of the engine", m.typed(), ["engine: up to date"])

    start = time.monotonic()
    m.installed(m.clean, m.own)
    writes(m.own)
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


GROUPS = {"trial": trial_group, "entries": entries_group}


def main(argv):
    unknown = [a for a in argv if a not in GROUPS]
    if unknown:
        print("unknown group %s (the groups: %s)" % (", ".join(unknown), ", ".join(GROUPS)))
        return 2
    for name in argv or GROUPS:
        at, start = looked[0], time.monotonic()
        GROUPS[name]()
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
