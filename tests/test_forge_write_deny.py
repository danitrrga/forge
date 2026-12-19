#!/usr/bin/env python3
"""The generator denies a project's agents the right to write in forge's homes (forge/sync.py `forge_deny`, `with_forge_deny`).

A person's setup lives in two homes: the stack `<stack>` (`lib.STACK`: config/ and skills/) and the machine folder `~/.forge`
(`lib.MACHINE`: engine, plugins, credentials, data, logs, state). For every project but forge's own, `forge sync` writes into the
project's settings.local.json `permissions.deny` three fixed `Edit` rules, written by `sysutil.rule_path` (`Edit(//<abs>/**)`,
`//c/...` on Windows), and the dry-run prints `  + deny <rule>  (agents of a project do not write in forge)` for each the file does
not hold yet:
  * the stack, and its real path as well when `<stack>` is a symlink;
  * the machine folder, likewise;
  * the engine checkout (`lib.ROOT`), when it is not inside the machine folder (a clone at `~/.forge/engine` is covered by the second).
The rules do not read git (they once listed each tracked entry of the engine, so a new folder was open until the next sync).
Exempt, each from its own rule only: a project whose path is the stack (`stack`, the registered project whose path is `<stack>`) from the stack rule; one whose
path is inside the machine folder or the engine (a plugin's own clone) from that rule, so its own folder stays writable; forge's own
project (by name, or whose path is the engine) from all of them. A deny beats any allow and the pattern cannot leave a folder out of
itself (measured on Claude Code 2.1.308, see git history of this file), so a project is exempt by not getting the rule.
`Edit` alone: it covers Write too and `Write(...)` makes Claude Code print a warning at each session start.

Seen failing before the change (today's forge_deny, one Edit per git-tracked entry of the engine):
  FAIL stack rule: deny rules lack Edit(//.../forge/**) -- ['Edit(//.../engine/.git/**)', 'Edit(//.../engine/README.md)', ...]
  FAIL machine rule: deny rules lack Edit(//.../.forge/**)
Negative control: the same checks over a rule list with the `~/.forge` rule taken out fail (the `denied` matcher below sees the
credentials file as writable).
Everything runs in-process against a toy HOME, a toy forge.json, toy projects, a toy config/ and toy homes."""
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("fwdeny-test-")
HOME = os.path.join(TOY, "home")
BIN = os.path.join(TOY, "bin")
os.makedirs(HOME)
os.makedirs(BIN)
sandbox.set_home(HOME)
os.environ["PATH"] = fakebin.path_with(BIN)  # only the fake directory on PATH: no git, so a rule that read git could not
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib  # noqa: E402

BASE_SETTINGS = os.path.join(TOY, "forge-base.json")
with open(BASE_SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
lib.SETTINGS = BASE_SETTINGS
from forge import owned, sync  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")  # this checkout may be a linked worktree, which never writes

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


WHY = "(agents of a project do not write in forge)"


def posix_form(path):
    """`path` as the rule form spells it, by hand: itself on POSIX, `/c/rest` for `C:\\rest` on Windows (docs/harness-facts.md)."""
    path = path.replace("\\", "/")
    return "/%s%s" % (path[0].lower(), path[2:]) if os.name == "nt" else path


def rule(path):
    """The Edit rule for the folder `path`, by hand (never by the code under test)."""
    return "Edit(/%s/**)" % posix_form(os.path.realpath(path))


def denied(rule_list, path):
    """The rules of `rule_list` that deny writing `path`: the measured semantics of `Edit(//abs/dir/**)`."""
    path = posix_form(os.path.realpath(path))
    hit = []
    for r in rule_list:
        if not r.startswith("Edit(//"):
            continue
        body = "/" + r[r.index("(") + 2:-1].lstrip("/")
        if body.endswith("/**") and (path + "/").startswith(body[:-2]):
            hit.append(r)
        elif not body.endswith("/**") and path == body:
            hit.append(r)
    return hit


_n = [0]


def forge_json():
    _n[0] += 1
    path = os.path.join(TOY, "forge-%d.json" % _n[0])
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
    lib.SETTINGS = path
    lib.settings.cache_clear()


_p = [0]


def project():
    _p[0] += 1
    d = os.path.join(TOY, "toyproj%d" % _p[0])
    os.makedirs(d)
    return d


def project_file(ppath, name, **over):
    p = {"project": name, "project_path": ppath, "servers": [], "plugins_keep": ["keep@toy"], "skills_keep": ["*"]}
    p.update(over)
    return {k: v for k, v in p.items() if v != "DROP"}


_h = [0]


class Homes:
    """A toy stack, machine folder and engine checkout, three folders beside each other (the engine outside the machine folder)."""

    def __init__(self, engine_in_machine=False):
        _h[0] += 1
        self.base = os.path.realpath(os.path.join(TOY, "homes%d" % _h[0]))
        self.stack = os.path.join(self.base, "forge")
        self.machine = os.path.join(self.base, ".forge")
        self.engine = os.path.join(self.machine, "engine") if engine_in_machine else os.path.join(self.base, "engine")
        for d in (self.stack, self.machine, self.engine):
            os.makedirs(d, exist_ok=True)


_w = [0]


class World:
    """A toy config/ (registry, projects); the secret store is the machine folder's, which run() gives each Homes."""

    def __init__(self):
        _w[0] += 1
        self.base = os.path.join(TOY, "world%d" % _w[0])
        self.cfg = os.path.join(self.base, "config")
        self.pdir = os.path.join(self.cfg, "projects")
        os.makedirs(self.pdir)
        with open(os.path.join(self.cfg, "mcp-registry.json"), "w") as f:
            f.write('{"servers": {}}')
        with open(os.path.join(self.cfg, "project-relocations.json"), "w") as f:
            f.write('{"relocations": []}')
        self.names = set()

    def put(self, prof):
        self.names.add(prof["project"])
        with open(os.path.join(self.pdir, prof["project"] + ".claude.json"), "w") as f:
            json.dump(prof, f)

    def run(self, homes, apply=True):
        """One generator run over this world's projects, with lib.STACK, lib.MACHINE and lib.ROOT as `homes`."""
        sync.CFG, lib.PROJECTS = self.cfg, self.pdir
        for pf in os.listdir(self.pdir):
            pp = json.load(open(os.path.join(self.pdir, pf)))["project_path"]
            if not os.path.realpath(pp).startswith(TOY + os.sep):
                sys.exit("FENCE: a toy project points outside the toy world -- nothing run")
        store = os.path.join(homes.machine, "credentials", "secrets.json")  # every reader opens the machine folder's store
        if not os.path.exists(store):
            os.makedirs(os.path.dirname(store), exist_ok=True)
            with open(store, "w") as f:
                f.write("{}")
        real = lib.context, lib.ROOT, getattr(lib, "STACK", None), getattr(lib, "MACHINE", None)
        lib.context = lambda argv: lib.Ctx(bool(argv), set(self.names), False)
        lib.ROOT, lib.STACK, lib.MACHINE = homes.engine, homes.stack, homes.machine
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = sync.agent_config(["--apply"] if apply else [])
        finally:
            lib.context, lib.ROOT, lib.STACK, lib.MACHINE = real
        return code, out.getvalue() + err.getvalue()


def slp(p):
    return os.path.join(p, ".claude", "settings.local.json")


def load(f):
    try:
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def raw(f):
    try:
        with open(f, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def perms_of(p):
    return (load(slp(p)) or {}).get("permissions")


def deny_of(p):
    return (perms_of(p) or {}).get("deny")


def bang(text):
    return [l for l in text.splitlines() if l.lstrip().startswith("!")]


def plus_deny(text):
    return [l for l in text.splitlines() if l.startswith("  + deny ")]


def claims_of(p):
    return owned.previous(slp(p))[0]


forge_json()
TOOL_DENY = sync.tool_deny()  # ["PowerShell"] on Windows, [] elsewhere

# ------------------------------------------------------------------------------------------ 1. a project gets the three rules
H1 = Homes()
WANT1 = [rule(H1.stack), rule(H1.machine), rule(H1.engine)]
pp = project()
w = World()
w.put(project_file(pp, "app"))
code, out = w.run(H1, apply=False)
want_lines = ["  + deny %s  %s" % (r, WHY) for r in WANT1]
check("dry-run: exit 0 and no `!` -- %s" % bang(out), code == 0 and not bang(out), out)
check("dry-run: one `+ deny <rule>  %s` line per rule, stack, machine, engine -- %s" % (WHY, plus_deny(out)), plus_deny(out) == want_lines, out)
check("dry-run: writes nothing", not os.path.exists(slp(pp)), os.listdir(pp))
code, out = w.run(H1)
check("stack rule: deny rules lack the stack's Edit rule -- %s" % deny_of(pp), rule(H1.stack) in (deny_of(pp) or []), deny_of(pp))
check("machine rule: deny rules lack Edit(~/.forge/**) -- %s" % deny_of(pp), rule(H1.machine) in (deny_of(pp) or []), deny_of(pp))
check("exactly the three rules, one each (no per-entry rule) -- %s" % deny_of(pp), deny_of(pp) == WANT1 + TOOL_DENY, deny_of(pp))
check("claimed: every rule is an owned item claim",
      {c["at"][2] for c in claims_of(pp) if c["kind"] == "item" and c["at"][:2] == ["permissions", "deny"]} == set(WANT1 + TOOL_DENY), claims_of(pp))
before = raw(slp(pp))
code, out = w.run(H1)
check("second apply: byte-identical and no `+ deny` -- %s" % plus_deny(out), raw(slp(pp)) == before and not plus_deny(out) and code == 0, out)
check("no Write rule: Claude Code warns `Write(...) never matches`, Edit covers Write",
      not any(r.startswith("Write(") for r in deny_of(pp) or []), deny_of(pp))
for what, path in (("a stack file", os.path.join(H1.stack, "config", "forge.json")), ("a new stack skill", os.path.join(H1.stack, "skills", "n", "SKILL.md")),
                   ("a credential", os.path.join(H1.machine, "credentials", "secrets.json")), ("a log", os.path.join(H1.machine, "logs", "x.log")),
                   ("an engine file", os.path.join(H1.engine, "forge", "lib.py")), ("a folder the engine has not got yet", os.path.join(H1.engine, "new", "f.py"))):
    check("%s is denied" % what, bool(denied(deny_of(pp) or [], path)), deny_of(pp))
check("a file in the project is not denied", not denied(deny_of(pp) or [], os.path.join(pp, "src", "a.py")), deny_of(pp))
# negative control: the matcher and the check can fail -- without the machine rule the credentials file is writable
no_machine = [r for r in deny_of(pp) or [] if r != rule(H1.machine)]
check("control: a rule list missing the ~/.forge rule leaves the credentials writable (so the checks above can fail)",
      not denied(no_machine, os.path.join(H1.machine, "credentials", "secrets.json")) and rule(H1.machine) not in no_machine, no_machine)
check("the rules do not read git: forge_deny has no tracked-entries step", not hasattr(sync, "_tracked_entries") and not hasattr(sync, "FORGE_DENY_ALWAYS"), "")

# ------------------------------------------------------------------------------------------ 2. the engine inside the machine folder
H2 = Homes(engine_in_machine=True)
pp2 = project()
w2 = World()
w2.put(project_file(pp2, "app2"))
code, out = w2.run(H2)
check("engine at ~/.forge/engine: two rules, the machine rule covers it -- %s" % deny_of(pp2), deny_of(pp2) == [rule(H2.stack), rule(H2.machine)] + TOOL_DENY, deny_of(pp2))
check("engine at ~/.forge/engine: an engine file is denied", bool(denied(deny_of(pp2) or [], os.path.join(H2.engine, "forge", "lib.py"))), deny_of(pp2))

# A project that lives inside the machine folder (a plugin clone under ~/.forge/plugins) gets no machine rule, so the engine
# at ~/.forge/engine is no longer covered by it: it needs a rule of its own.
# Seen failing: "engine at ~/.forge/engine, project inside the machine folder: an engine file is denied" with deny
# [stack rule] + TOOL_DENY, no rule for the engine.
H2b = Homes(engine_in_machine=True)
pp2b = os.path.join(H2b.machine, "plugins", "toyplug")
os.makedirs(pp2b)
w2b = World()
w2b.put(project_file(pp2b, "toyplug"))
code, out = w2b.run(H2b)
check("project inside the machine folder, engine at ~/.forge/engine: an engine file is denied -- %s" % deny_of(pp2b),
      bool(denied(deny_of(pp2b) or [], os.path.join(H2b.engine, "forge", "lib.py"))), deny_of(pp2b))
check("control: that project is not denied its own folder (no machine rule)",
      not denied(deny_of(pp2b) or [], os.path.join(pp2b, "x.py")), deny_of(pp2b))

# ------------------------------------------------------------------------------------------ 3. <stack> a symlink: both paths
H3 = Homes()
real_stack = os.path.join(H3.base, "elsewhere", "stack")
os.makedirs(real_stack)
os.rmdir(H3.stack)
linked = True
try:
    os.symlink(real_stack, H3.stack, target_is_directory=True)
except (OSError, NotImplementedError) as e:
    linked = False
    print("NOT RUN, NOT ARMED: symlinks (%s)" % e)
if linked:
    pp3 = project()
    w3 = World()
    w3.put(project_file(pp3, "app3"))
    code, out = w3.run(H3)
    own = "Edit(/%s/**)" % posix_form(H3.stack)
    d = deny_of(pp3) or []
    check("symlinked stack: the link's own path and its real path are both denied -- %s" % d,
          own in d and rule(real_stack) in d and own != rule(real_stack), d)
    check("symlinked stack: a write through either path is denied",
          bool(denied(d, os.path.join(real_stack, "config", "forge.json"))) and any(r == own for r in d), d)

# A project inside a home reached through a link: each spelling of the home gets the rules for the siblings along the way (the
# siblings are read from the real path, and joined onto the link's spelling too, or a tool that reaches them by the link is let in).
# Seen failing: 'linked machine folder, project inside it: the link's spelling denies the credentials -- ... [real spelling only]'.
H3b = Homes()
real_machine = os.path.join(H3b.base, "elsewhere", "machine")
os.makedirs(os.path.join(real_machine, "credentials"))
os.makedirs(os.path.join(real_machine, "plugins", "other"))
os.makedirs(os.path.join(real_machine, "plugins", "toyplug"))
os.rmdir(H3b.machine)
linked_b = True
try:
    os.symlink(real_machine, H3b.machine, target_is_directory=True)
except (OSError, NotImplementedError) as e:
    linked_b = False
    print("NOT RUN, NOT ARMED: symlinks (%s)" % e)
if linked_b:
    pp3b = os.path.join(H3b.machine, "plugins", "toyplug")
    w3b = World()
    w3b.put(project_file(pp3b, "toyplug3b"))
    w3b.run(H3b)
    d = deny_of(pp3b) or []
    for what, rel in (("the credentials", "credentials"), ("a sibling plugin", os.path.join("plugins", "other"))):
        for spelling, base in (("link", H3b.machine), ("real", real_machine)):
            want = "Edit(/%s/**)" % posix_form(os.path.join(base, rel))
            check("linked machine folder, project inside it: the %s spelling denies %s -- %s" % (spelling, what, d), want in d, d)
    check("linked machine folder, project inside it: its own folder is writable by either spelling",
          not denied(d, os.path.join(pp3b, "x.py")) and not denied(d, os.path.join(real_machine, "plugins", "toyplug", "x.py")), d)

# ------------------------------------------------------------------------------------------ 4. exemptions
H4 = Homes()
w4 = World()
# `stack` (the registered project whose path is <stack>): exempt from the stack rule only
w4.put(project_file(H4.stack, "dstack"))
code, out = w4.run(H4)
d = deny_of(H4.stack) or []
check("stack as a project: no stack rule, the machine and engine rules stay -- %s" % d, d == [rule(H4.machine), rule(H4.engine)] + TOOL_DENY, (d, out))
check("stack as a project: its own files are writable, the machine folder is not",
      not denied(d, os.path.join(H4.stack, "config", "forge.json")) and bool(denied(d, os.path.join(H4.machine, "credentials", "x"))), d)
# forge's own project: by name, and one whose path is the engine
ppf = project()
wf = World()
wf.put(project_file(ppf, "forge"))
H5 = Homes()
code, out = wf.run(H5)
check("forge project by name: no rule -- %s" % deny_of(ppf), (deny_of(ppf) or []) == TOOL_DENY and "+ deny" not in out and code == 0, (deny_of(ppf), out))
wo = World()
wo.put(project_file(H5.engine, "mirror"))
H5b = Homes()
H5b.engine = H5.engine
code, out = wo.run(H5b)
check("a project whose path is the engine: no rule -- %s" % deny_of(H5.engine), (deny_of(H5.engine) or []) == TOOL_DENY and "+ deny" not in out, (deny_of(H5.engine), out))
# a plugin's own clone: inside the machine folder, and inside the engine. The project's own folder is writable; its siblings and
# the rest of the home are denied (seen failing when a project inside a home dropped that home's whole rule: 'plugin clone under
# ~/.forge: ... a sibling plugin is writable' and 'the credentials are writable').
H6 = Homes()
clone = os.path.join(H6.machine, "plugins", "toyplug")
os.makedirs(clone)
os.makedirs(os.path.join(H6.machine, "plugins", "other"))
os.makedirs(os.path.join(H6.machine, "credentials"))
w6 = World()
w6.put(project_file(clone, "toyplug"))
code, out = w6.run(H6)
d = deny_of(clone) or []
check("plugin clone under ~/.forge: stack and engine rules stay -- %s" % d, rule(H6.stack) in d and rule(H6.engine) in d, (d, out))
check("plugin clone under ~/.forge: its own folder is writable", not denied(d, os.path.join(clone, "probe.txt")), d)
check("plugin clone under ~/.forge: the credentials, a sibling plugin and the engine are denied",
      all(denied(d, x) for x in (os.path.join(H6.machine, "credentials", "x"), os.path.join(H6.machine, "plugins", "other", "x"),
                                 os.path.join(H6.engine, "x"))), d)
H7 = Homes()
eclone = os.path.join(H7.engine, "plugins", "toyplug")
os.makedirs(eclone)
os.makedirs(os.path.join(H7.engine, "plugins", "other"))
os.makedirs(os.path.join(H7.engine, "hooks"))
with open(os.path.join(H7.engine, "README.md"), "w") as fh:
    fh.write("x\n")
w7 = World()
w7.put(project_file(eclone, "toyplug7"))
code, out = w7.run(H7)
d = deny_of(eclone) or []
check("plugin clone in the engine checkout: stack and machine rules stay -- %s" % d, rule(H7.stack) in d and rule(H7.machine) in d, (d, out))
check("plugin clone in the engine checkout: its own folder is writable", not denied(d, os.path.join(eclone, "probe.txt")), d)
check("plugin clone in the engine checkout: the engine's other entries and a sibling plugin are denied",
      all(denied(d, x) for x in (os.path.join(H7.engine, "hooks", "guard_tool_use.py"), os.path.join(H7.engine, "README.md"),
                                 os.path.join(H7.engine, "plugins", "other", "x"))), d)
# the owner's case: a project at <engine>/plugins/fwx
H8 = Homes()
fwxp = os.path.join(H8.engine, "plugins", "fwx")
os.makedirs(fwxp)
os.makedirs(os.path.join(H8.engine, "forge"))
w8 = World()
w8.put(project_file(fwxp, "fwxproj"))
w8.run(H8)
d = deny_of(fwxp) or []
check("a project at <engine>/plugins/fwx: the engine's forge/ is denied, its own folder is not",
      bool(denied(d, os.path.join(H8.engine, "forge", "x.py"))) and not denied(d, os.path.join(fwxp, "lib", "x.py")), d)
# A name that is not there when sync runs is writable unless a rule names it: the files an agent session loads or runs (the memory
# and instruction files, .mcp.json, .claude/, the toolchain's own files) and the credentials folder are denied at every level
# from the home to the project even when absent, so an agent of <engine>/plugins/fwx cannot plant <engine>/CLAUDE.md.
# (A one-level wildcard `Edit(//<level>/*)` is not the way: measured on Claude Code 2.1.348 it refused the project's own folder
# too, a rule `Edit(//<level>/sib.txt)` named only that file, and with no matching rule the project's folder was edited.)
# Seen failing: 'absent CLAUDE.md at the engine root is denied -- [Edit rules for forge/, a sibling...]'.
H8c = Homes()
fwxc = os.path.join(H8c.engine, "plugins", "fwx")
os.makedirs(fwxc)
os.makedirs(os.path.join(H8c.engine, "forge"))
clonec = os.path.join(H8c.machine, "plugins", "toyplug")
os.makedirs(clonec)
for proj_c, homes_c in ((fwxc, H8c), (clonec, H8c)):
    wc = World()
    wc.put(project_file(proj_c, "absent%d" % _w[0]))
    wc.run(homes_c)
d = deny_of(fwxc) or []
for label, path in (("CLAUDE.md at the engine root", os.path.join(H8c.engine, "CLAUDE.md")),
                    (".mcp.json at the engine root", os.path.join(H8c.engine, ".mcp.json")),
                    ("a .claude/ file at the engine root", os.path.join(H8c.engine, ".claude", "settings.json")),
                    ("AGENTS.md in the engine's plugins folder", os.path.join(H8c.engine, "plugins", "AGENTS.md")),
                    ("CLAUDE.md in the engine's plugins folder", os.path.join(H8c.engine, "plugins", "CLAUDE.md")),
                    ("mise.toml at the engine root", os.path.join(H8c.engine, "mise.toml")),
                    (".envrc at the engine root", os.path.join(H8c.engine, ".envrc"))):
    check("absent %s is denied -- %s" % (label, d), bool(denied(d, path)), d)
check("control: the project's own CLAUDE.md and folder stay writable", not denied(d, os.path.join(fwxc, "CLAUDE.md")) and not denied(d, os.path.join(fwxc, "x", "y.py")), d)
dm = deny_of(clonec) or []
check("absent .mcp.json and CLAUDE.md in the machine folder and in its plugins/ are denied for a clone under it -- %s" % dm,
      all(denied(dm, os.path.join(H8c.machine, *rel)) for rel in ((".mcp.json",), ("plugins", "CLAUDE.md"), (".claude", "settings.json"))), dm)
check("a clone under the machine folder: its own CLAUDE.md stays writable", not denied(dm, os.path.join(clonec, "CLAUDE.md")), dm)
# a project of that name or an existing one is not listed twice
check("no rule twice -- %s" % d, len(d) == len(set(d)), d)
# a frozen project gets nothing
ppz = project()
wz = World()
wz.put(project_file(ppz, "frozen", frozen=True))
wz.run(H1)
check("frozen: nothing written -- %s" % os.path.exists(slp(ppz)), not os.path.exists(slp(ppz)), "")
# a project whose folder is gone gets nothing: writing the file would make the folder and hide the `!` line of the codex step
gone = os.path.join(TOY, "gone-project")
wg = World()
wg.put(project_file(gone, "gone", plugins_keep="DROP", skills_keep="DROP"))
code, out = wg.run(H1)
check("missing folder: the project folder is not created -- %s" % os.path.exists(gone), not os.path.exists(gone) and "+ deny" not in out, out)

# ------------------------------------------------------------------------------------------ 5. what is not ours stays
ppm = project()
wm = World()
HAND = "Bash(rm -rf /:*)"
wm.put(project_file(ppm, "mixed", permissions={"allow": ["Bash(git status:*)"], "deny": ["Edit(//somewhere/else/**)"],
                                          "additionalDirectories": ["/design/one"]}))
os.makedirs(os.path.dirname(slp(ppm)), exist_ok=True)
lib.write_json(slp(ppm), {"permissions": {"deny": [HAND, "Edit(//old/engine/hooks/**)"], "allow": ["Bash(ls:*)"], "additionalDirectories": ["/by/hand"]}})
code, out = wm.run(H1)
d = deny_of(ppm) or []
check("union: the hand-set rule, the project's own and the generated ones are all there -- %s" % d,
      d[:1] == [HAND] and "Edit(//somewhere/else/**)" in d and set(WANT1 + TOOL_DENY) <= set(d) and len(d) == len(set(d)), d)
check("union: allow and additionalDirectories are not disturbed -- %s" % perms_of(ppm),
      (perms_of(ppm) or {}).get("allow") == ["Bash(ls:*)", "Bash(git status:*)"]
      and (perms_of(ppm) or {}).get("additionalDirectories") == ["/by/hand", "/design/one"], perms_of(ppm))
# the engine moves into the machine folder: its own rule goes, the others stay
code, out = wm.run(H2)
d = deny_of(ppm) or []
check("a rule the generator wrote and no longer wants goes -- %s" % d, rule(H1.engine) not in d and rule(H1.stack) not in d, d)
check("hand-set and own rules survive a change of homes", HAND in d and "Edit(//somewhere/else/**)" in d, d)
# a path a rule cannot name: a `!` line, exit 1, nothing written for the project
H8 = Homes()
bad = os.path.join(H8.base, "a(b)")
os.makedirs(bad)
H8.machine = bad
pp8 = project()
w8 = World()
w8.put(project_file(pp8, "app8"))
code, out = w8.run(H8)
check("a ')' in a home's path: one `!` line naming the deny step, exit 1, nothing written -- %s" % bang(out),
      code == 1 and any("forge write deny" in l for l in bang(out)) and not os.path.exists(slp(pp8)), out)

# a sibling whose name holds ')' (common on Windows: `notes (1).md`) cannot be named in a rule: one `!` line names it, exit 1, and
# every other rule is still written (a rule for one file is not worth the project's whole deny list).
# Seen failing: 'a sibling with a ')' ...: the other rules are written -- [] (code 1, a `!` line naming the whole step, nothing written)'.
H10 = Homes()
fwx10 = os.path.join(H10.engine, "plugins", "fwx")
os.makedirs(fwx10)
os.makedirs(os.path.join(H10.engine, "forge"))
with open(os.path.join(H10.engine, "notes (1).md"), "w") as fh:
    fh.write("x\n")
w10 = World()
w10.put(project_file(fwx10, "fwx10"))
code, out = w10.run(H10)
d = deny_of(fwx10) or []
check("a sibling with a ')': one `!` line naming it, exit 1 -- %s" % bang(out),
      code == 1 and len([l for l in bang(out) if "notes (1).md" in l and "forge write deny" in l]) == 1, (code, out))
check("a sibling with a ')': the other rules are written -- %s" % d,
      rule(H10.stack) in d and rule(H10.machine) in d and bool(denied(d, os.path.join(H10.engine, "forge", "x.py")))
      and bool(denied(d, os.path.join(H10.engine, "CLAUDE.md"))) and not denied(d, os.path.join(fwx10, "x.py")), d)

# ------------------------------------------------------------------------------------------ 6. beside the framework step
sandbox_cfg = World()
ppf2 = project()
plug = os.path.join(HOME, "plug", "toyfw")
os.makedirs(os.path.join(plug, ".claude-plugin"), exist_ok=True)
with open(os.path.join(plug, ".claude-plugin", "marketplace.json"), "w") as f:
    json.dump({"name": "toyfw", "owner": {"name": "toy"}, "plugins": [{"name": "toyfw", "source": "./"}]}, f)
roles = {r: {"small": "sonnet", "normal": "sonnet", "big": "sonnet"} for r in ("orchestrator", "executor", "reviewer")}
fwdoc = {"integrations": {k: False for k in lib.INTEGRATIONS},
         "framework": {"models": roles, "limits": {"on": False, "per_project": {}, "ram_min_free_gb": 0}, "rounds": 4,
                       "critique_rounds_unattended": 2, "factory": {}, "weekly": {"on": True, "min_sessions": 5}, "paths": {},
                       "linear": {"labels": {}}, "plugin_source": {"source": "directory", "path": "~/plug/toyfw"}}}
_n[0] += 1
fwpath = os.path.join(TOY, "forge-%d.json" % _n[0])
with open(fwpath, "w") as f:
    json.dump(fwdoc, f)
lib.SETTINGS = fwpath
lib.settings.cache_clear()
fakebin.script(BIN, "claude", "import sys\nsys.exit(0)\n")
H9 = Homes()
plug = os.path.join(H9.machine, "plugins", "toyfw")  # the plugin is a folder of the machine's plugins/ (lib.MACHINE), its list named by its manifest
os.makedirs(os.path.join(plug, ".claude-plugin"))
with open(os.path.join(plug, ".claude-plugin", "marketplace.json"), "w") as f:
    json.dump({"name": "toyfw", "owner": {"name": "toy"}, "plugins": [{"name": "toyfw", "source": "./"}]}, f)
with open(os.path.join(plug, "forge-plugin.json"), "w") as f:
    json.dump({"harness": ["claude"], "permissions_file": "permissions.json", "worktrees": True}, f)
with open(os.path.join(plug, "permissions.json"), "w") as f:
    json.dump({"schema": 1, "allow": [{"rule": "Bash(fwx linear comment:*)", "roles": ["orchestrator"], "why": "t", "measured": "t"}]}, f)
sandbox_cfg.put(project_file(ppf2, "fwapp", plugins=["toyfw"], checks=["make test"], permissions={"additionalDirectories": ["/design/one"]}))
code, out = sandbox_cfg.run(H9)
pf = perms_of(ppf2) or {}
check("framework on: exit 0, no `!` -- %s" % bang(out), code == 0 and not bang(out), out)
check("framework on: the framework's allow rule and the main checkout are written -- %s" % pf,
      pf.get("allow") == ["Bash(fwx linear comment:*)"] and pf.get("additionalDirectories") == ["/design/one", os.path.realpath(ppf2)], pf)
check("framework on: the deny rules are written too -- %s" % pf.get("deny"),
      pf.get("deny") == [rule(H9.stack), rule(H9.machine), rule(H9.engine)] + TOOL_DENY, pf)
before = raw(slp(ppf2))
code, out = sandbox_cfg.run(H9)
check("framework on: a second apply is byte-identical -- %s" % [l for l in out.splitlines() if l.startswith("  + ")], raw(slp(ppf2)) == before, out)

# ------------------------------------------------------------------ 7. names a session loads and the machine folder's own folders, absent
# A project inside a home gets, at every level from the home down to it, a rule for each name a session of that folder loads or runs
# (SENSITIVE_NAMES: AGENTS.local.md, AGENTS.override.md, .codex/ and .agents/ with the older ones) even when it is absent, and at the
# machine folder's root alone a rule for each folder forge keeps there (state, data, logs, engine, plugins), except the one the
# project lies in. The data history's folder is not named: the engine is losing every reader of it.
# Seen failing before the change: 'absent AGENTS.local.md at the machine folder's root is denied -- [Edit rules ...]' and
# 'an absent ~/.forge/state is denied ...': both names were writable.
NEW_NAMES = (("AGENTS.local.md", False), ("AGENTS.override.md", False), (".codex", True), (".agents", True))
H11 = Homes()
clone11 = os.path.join(H11.machine, "plugins", "toyplug")
os.makedirs(clone11)
os.makedirs(os.path.join(H11.machine, "plugins", "other"))
w11 = World()
w11.put(project_file(clone11, "toyplug11"))
code, out = w11.run(H11)
d = deny_of(clone11) or []
check("a clone under the machine folder: exit 0 and no `!` -- %s" % bang(out), code == 0 and not bang(out), out)
for level, base in (("the machine folder's root", H11.machine), ("its plugins/ folder", os.path.join(H11.machine, "plugins"))):
    for n, is_dir in NEW_NAMES:
        path = os.path.join(base, n, "x") if is_dir else os.path.join(base, n)
        check("absent %s at %s is denied -- %s" % (n, level, d), bool(denied(d, path)), d)
for n, is_dir in NEW_NAMES:
    path = os.path.join(clone11, n, "x") if is_dir else os.path.join(clone11, n)
    check("control: the project's own %s stays writable -- %s" % (n, d), not denied(d, path), d)
for n in ("state", "data", "logs", "engine"):
    check("absent ~/.forge/%s is denied at the machine folder's root -- %s" % (n, d), bool(denied(d, os.path.join(H11.machine, n, "x")))
          and rule(os.path.join(H11.machine, n)) in d, d)
check("control: ~/.forge/plugins, the project's ancestor, is not denied as a whole", rule(os.path.join(H11.machine, "plugins")) not in d
      and not denied(d, os.path.join(clone11, "x.py")), d)
check("control: those folders are named at the root only, not at the plugins/ level -- %s" % d,
      not denied(d, os.path.join(H11.machine, "plugins", "state", "x")) and not denied(d, os.path.join(H11.machine, "plugins", "logs", "x")), d)
check("no machine-folder rule for a project outside the home: the three whole-home rules, as before -- %s" % deny_of(pp),
      deny_of(pp) == WANT1 + TOOL_DENY, deny_of(pp))

# the engine inside the machine folder: a project registered inside it keeps `engine` and is denied the machine folder's others (a
# project whose path is the engine itself gets no rule, section 4), another project (a clone under plugins/) is denied the engine itself
H12 = Homes(engine_in_machine=True)
inengine12 = os.path.join(H12.engine, "plugins", "toy")
os.makedirs(inengine12)
os.makedirs(os.path.join(H12.engine, "hooks"))
os.makedirs(os.path.join(H12.machine, "plugins", "toyplug"))
w12 = World()
w12.put(project_file(inengine12, "inengine12"))
w12.put(project_file(os.path.join(H12.machine, "plugins", "toyplug"), "toyplug12"))
w12.run(H12)
d = deny_of(inengine12) or []
check("the engine at ~/.forge/engine, a project in it: its siblings state, data, logs and plugins are denied -- %s" % d,
      all(denied(d, os.path.join(H12.machine, n, "x")) for n in ("state", "data", "logs", "plugins")), d)
check("the engine at ~/.forge/engine, a project in it: its own folder is writable, the rest of the engine is not",
      not denied(d, os.path.join(inengine12, "x.py")) and bool(denied(d, os.path.join(H12.engine, "hooks", "x.py"))), d)
d = deny_of(os.path.join(H12.machine, "plugins", "toyplug")) or []
check("the engine at ~/.forge/engine, another project: ~/.forge/engine itself is denied -- %s" % d, bool(denied(d, os.path.join(H12.engine, "x"))), d)
# a nested project: <engine>/plugins/toy, the engine outside the homes
H13 = Homes()
toy13 = os.path.join(H13.engine, "plugins", "toy")
os.makedirs(toy13)
w13 = World()
w13.put(project_file(toy13, "toy13"))
w13.run(H13)
d = deny_of(toy13) or []
for n, is_dir in NEW_NAMES:
    for label, base in (("the engine's root", H13.engine), ("the engine's plugins/", os.path.join(H13.engine, "plugins"))):
        path = os.path.join(base, n, "x") if is_dir else os.path.join(base, n)
        check("a project at <engine>/plugins/toy: absent %s at %s is denied -- %s" % (n, label, d), bool(denied(d, path)), d)
    path = os.path.join(toy13, n, "x") if is_dir else os.path.join(toy13, n)
    check("a project at <engine>/plugins/toy: its own %s stays writable" % n, not denied(d, path), d)
check("a project at <engine>/plugins/toy: the machine folder's absent state/ is denied by the home's rule -- %s" % d,
      bool(denied(d, os.path.join(H13.machine, "state", "x"))), d)

# A folder a level cannot be listed in: that level still gets the names a session loads, and one `!` line says the siblings are not
# named; the other levels are written. Negative control: the same run with the folder readable has no `!` line (checks above).
# Seen failing before the change: 'an unreadable level: one `!` line naming it, exit 1 -- [] (code 0, nothing said)' and the deeper
# levels and this level's names missing.
H14 = Homes()
clone14 = os.path.join(H14.machine, "plugins", "toyplug")
os.makedirs(clone14)
w14 = World()
w14.put(project_file(clone14, "toyplug14"))
broken = os.path.realpath(os.path.join(H14.machine, "plugins"))
real_listdir = os.listdir


def listdir_but(path="."):
    if os.path.realpath(os.fspath(path)) == broken:
        raise PermissionError(13, "Permission denied", os.fspath(path))
    return real_listdir(path)


os.listdir = listdir_but
try:
    code, out = w14.run(H14)
finally:
    os.listdir = real_listdir
d = deny_of(clone14) or []
check("an unreadable level: one `!` line naming it, exit 1 -- %s" % bang(out),
      code == 1 and len([l for l in bang(out) if "forge write deny" in l and "plugins" in l]) == 1, (code, out))
check("an unreadable level: its absent names are denied all the same -- %s" % d,
      all(denied(d, os.path.join(broken, n)) for n in ("CLAUDE.md", "AGENTS.md", "AGENTS.local.md", ".mcp.json")), d)
check("an unreadable level: the machine folder's own folders (the level above) are still denied -- %s" % d,
      all(denied(d, os.path.join(H14.machine, n, "x")) for n in ("state", "credentials")), d)
check("an unreadable level: the project's own folder stays writable", not denied(d, os.path.join(clone14, "x.py")), d)

# a `forge plugin add --edit` link: ~/.forge/plugins/design points at a clone in the projects folder. forge_deny reads the project's
# real path (outside both homes), so it writes the three whole-home rules and none over the clone's own folder; pinned as measured
# before this change, so a rule over the clone fails here.
H15 = Homes()
clone15 = os.path.join(H15.base, "projects", "design")
os.makedirs(clone15)
os.makedirs(os.path.join(H15.machine, "plugins"))
linked15 = True
try:
    os.symlink(clone15, os.path.join(H15.machine, "plugins", "design"), target_is_directory=True)
except (OSError, NotImplementedError) as e:
    linked15 = False
    print("NOT RUN, NOT ARMED: symlinks (%s)" % e)
if linked15:
    w15 = World()
    w15.put(project_file(os.path.join(H15.machine, "plugins", "design"), "design15"))
    w15.run(H15)
    d = deny_of(os.path.join(H15.machine, "plugins", "design")) or []
    check("an --edit link: the rules are the three whole-home rules, none over the clone -- %s" % d,
          d == [rule(H15.stack), rule(H15.machine), rule(H15.engine)] + TOOL_DENY and not denied(d, os.path.join(clone15, "x.py")), d)

# the forge project, with the engine in the machine folder: still no rule (its file tools are how it writes the two homes, D56 Option B)
H16 = Homes(engine_in_machine=True)
wf16 = World()
wf16.put(project_file(H16.engine, "forge"))
code, out = wf16.run(H16)
check("the forge project: no rule, whatever its path -- %s" % deny_of(H16.engine), (deny_of(H16.engine) or []) == TOOL_DENY and "+ deny" not in out, out)


sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d checks, %d failed" % (n_checks[0], len(failures)))
if failures:
    sys.exit(1)
