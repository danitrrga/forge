#!/usr/bin/env python3
"""A bots file (`"type": "bots"` in a project file) gives every folder directly below its `project_path` one setup.

  test_bots.py [write] [session] [uninstall] [doctor]    the named groups, or all of them

  write    the engine's examples/bots.claude.json as the bots file of a toy home whose bots folder holds two agents' folders (one a
           repository), a link, a linked worktree and a folder with a project file of its own: which settings files are written, what
           they hold, which fields and plugins are refused, a folder that is gone, an empty bots folder, and that everything else in
           the folders is byte for byte the same.
  session  the SessionStart row that `plasma sync` wrote into the toy home's settings.json, run with its own program and arguments
           for a folder made after that sync; it prints the time from the start of the row to the settings file.
  uninstall  `plasma uninstall` with the bots file frozen, with it deleted, and of everything: each time over a folder that had a
           settings file of its own before the sync, a repository, and a folder deleted since the sync. What is left has to be what was
           there before the sync: the settings file by its content, every other file byte for byte.
  doctor   the rows of `plasma doctor` for a bots file: every folder in order, one guard entry edited, one settings file gone, no folder
           below, the file frozen; and that no other row of `plasma doctor` or `plasma doctor bots` warns about the bots file.

The home is a toy (tests/sandbox.py) and `claude` a stand-in that knows one command.

Seen failing without the bots type:
  FAIL settings files written = ['bots'], want ['bots/bot-a', 'bots/bot-b']
  FAIL settings file of the new folder = missing, want the guard entry, the plugin and the deny rules
  FAIL frozen: guard entries left below = 2, want 0
Seen failing while the doctor looked at the bots folder itself:
  FAIL all right: guard bots = FAIL (the settings file of the bots folder itself), want PASS, looked at 2 folder(s)
Seen failing on Linux, where the toy home reads as a home path, while the toy's project files held absolute paths:
  FAIL lines of plasma doctor  that warn about the bots file = ['FAIL  portable config        3 value(s) with an absolute home path ...
Seen failing while a sync took out the `env` and the `skillOverrides` that a folder's settings file had of its own:
  FAIL own keys of bot-a = {}, want {'env': {'MINE': '1'}, 'skillOverrides': {'mine': 'off'}}
  FAIL frozen: files that differ from before the sync = ['bot-a/.claude/settings.local.json'], want []
Seen failing while a project file that could not be read was taken for one that is not there:
  FAIL other.claude.json with no JSON: files the sync of the bots changed = ['bot-a/.claude/settings.local.json', 'other/.claude/settings.local.json', ...
Seen failing while a project file that could not be read kept the setup from every folder:
  FAIL other.claude.json with no JSON: files the sync of the bots changed = [], want ['bot-a/.claude/settings.local.json']
Seen failing while a folder kept the `env` and the `skillOverrides` plasma wrote there for a project file that is gone:
  FAIL project file removed, unchanged: (guard entries, env and skillOverrides) of other = (1, {'env': {'TOY_ENV': '1',
  'TOY_KEY': 'toy-value'}, 'skillOverrides': {'toy-skill': 'off'}}), want (1, {})
Seen failing while a sync dropped every claim below the bots folder in a folder that is gone, another project's too:
  FAIL files on record below the folders that are gone = [], want ['.../bots/theirs/.claude/settings.local.json', ...
Seen failing while the guard row did not name the folders it left alone:
  FAIL folders left alone: guard bots = PASS (looked at 1 folder(s), each with one canonical entry, ...), want PASS, looked at 1 folder(s), linked left alone (a link), ...
Seen failing while something wrong in one folder ended the whole run:
  FAIL entries that are not strings: the sync ended with TypeError: unhashable type: 'dict'
  FAIL an allow that is a number: the sync ended with TypeError: object of type 'int' has no len()
  FAIL plugin keys that are null: the sync ended with TypeError: 'NoneType' object does not support item assignment
  FAIL a file called .claude: the sync ended with FileExistsError: [WinError 183] Cannot create a file when that file already exists: ...
  FAIL an error nobody foresaw: the sync ended with KeyError: 'toy'
Seen failing while a folder left without its guard was said on the summary line alone, with exit code 0:
  FAIL hooks of the wrong shape, {"PreToolUse": null}: ! lines and settings of bot-a = ([], {'hooks': {'PreToolUse': None}, ...
Planted in every run of `write`, each has to fail with its line:
  Plasma's own exemption given to the bots file: deny rules on Plasma's folders in bot-a = 0, want 2 or more
  the skip of links and other projects' folders taken out: the other project's folder was written = True, want False
Planted in every run of `uninstall`:
  the folders below left out of the scope: frozen: guard entries left below = 2, want 0
"""
import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("bots-test-")
HOME, BIN, ENGINE = os.path.join(TOY, "home"), os.path.join(TOY, "bin"), os.path.join(TOY, "plasma")
STACK, MACHINE = sandbox.stack_of(HOME), os.path.join(HOME, ".plasma")
PROJECTS = os.path.join(STACK, "config", "projects")
BOTS, OTHER, APP = os.path.join(HOME, "bots"), os.path.join(HOME, "bots", "other"), os.path.join(HOME, "code", "app")
OUTSIDE = os.path.join(TOY, "outside")  # where the link below the bots folder leads
SETTINGS = os.path.join(".claude", "settings.local.json")
os.makedirs(HOME)
sandbox.set_home(HOME)
sandbox.stub_claude(BIN, os.path.join(TOY, "claude.log"))
os.environ["PATH"] = fakebin.path_with(BIN)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, owned, skills, sync, sysutil  # noqa: E402

sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")  # this checkout may be a linked worktree, which never writes
system_doc = lib.load_module("bots_test_system_doc", os.path.join(sandbox.PLASMA, "scripts", "sync", "sync_system_doc.py"))

# What a bots file may hold, from the requirement: every other field of a project file is refused.
ALLOWED = {"type", "project", "project_path", "command_guard", "plugins", "permissions", "frozen"}
OWN_RULES = {"allow": ["Bash(ls:*)"], "deny": ["Edit(//srv/toy/building/**)"]}
# What a person or an agent wrote into a folder's settings file under keys that no field of a bots file sets: it stays.
OWN_KEYS = {"env": {"MINE": "1"}, "skillOverrides": {"mine": "off"}}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text if isinstance(text, str) else json.dumps(text, indent=2) + "\n")


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


def plugin(name, **manifest):
    d = os.path.join(MACHINE, "plugins", name)
    write(os.path.join(d, "plasma-plugin.json"), dict({"harness": ["claude"]}, **manifest))
    write(os.path.join(d, ".claude-plugin", "marketplace.json"), {"name": name, "plugins": [{"name": name}]})


def bots_file(**over):
    prof = load(os.path.join(sandbox.PLASMA, "examples", "bots.claude.json"))
    return dict(prof, **dict({"project_path": "~/bots", "plugins": ["toyplug"], "permissions": OWN_RULES}, **over))


def home():
    """The toy home, once: the common tables hold something of every kind, and the optional harnesses are on."""
    sandbox.seed(ENGINE, STACK)
    for n in os.listdir(PROJECTS):
        os.remove(os.path.join(PROJECTS, n))
    write(os.path.join(STACK, "config", "plasma.json"), {
        "integrations": {"codex": True, "agy": True, "consent": False}, "codex_harness": True,
        "skill_keep": {"extras": {"bots.claude.json": ["toy-extra"]}, "common_skills": ["toy-common"], "common_plugins": ["common@toy"],
                       "common_permissions": {"allow": ["Bash(common:*)"]}, "common_env": {"TOY_ENV": "1"}}})
    write(os.path.join(MACHINE, "credentials", "secrets.json"), {})
    plugin("toyplug")
    for key in ("settings", "ignore", "worktrees"):
        plugin("with-" + key, **{key: True})
    plugin("with-env", env={"TOY_KEY": "linear_key"})
    os.makedirs(APP)
    write(os.path.join(PROJECTS, "app.claude.json"), {"project": "app", "project_path": "~/code/app", "command_guard": True, "plugins": ["toyplug"],
                                                     "writes_tracked_files": False})
    write(os.path.join(PROJECTS, "other.claude.json"), {"project": "other", "project_path": "~/bots/other"})
    write(os.path.join(PROJECTS, "bots.claude.json"), bots_file())


def is_link(path):
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path)


def bots_folder(*names):
    """The bots folder made anew, with an agent's folder for each of `names`, each with the files its own program keeps there."""
    linked = os.path.join(BOTS, "linked")
    if is_link(linked):  # first, or the removal would go through it
        (os.rmdir if os.name == "nt" else os.remove)(linked)
    sandbox.rmtree(BOTS)
    os.makedirs(BOTS)
    for n in names:
        write(os.path.join(BOTS, n, "AGENTS.md"), "# %s\n" % n)
        write(os.path.join(BOTS, n, "CLAUDE.md"), "@AGENTS.md\n")
        write(os.path.join(BOTS, n, ".claude", "settings.json"), {"theme": "dark"})
        write(os.path.join(BOTS, n, ".agents", "notes.txt"), "kept\n")


def files(top):
    """{path below `top` with forward slashes: its bytes} of every file, a link not entered."""
    out = {}
    for d, dirs, names in os.walk(top):
        dirs[:] = [x for x in dirs if not is_link(os.path.join(d, x))]
        for n in names:
            with open(os.path.join(d, n), "rb") as fh:
                out[os.path.relpath(os.path.join(d, n), top).replace("\\", "/")] = fh.read()
    return out


def run_sync(*flags, name="bots"):
    """(exit code, output) of the two steps of `plasma sync NAME`, in this process."""
    out, code = io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        for step in (sync.agent_config, system_doc.main):
            code = step(["--project", name, *flags]) or code
    return code, out.getvalue()


def rule(path):
    """The Edit rule for a folder as Claude Code spells it, by hand."""
    path = os.path.realpath(path).replace("\\", "/")
    return "Edit(/%s/**)" % ("/%s%s" % (path[0].lower(), path[2:]) if os.name == "nt" else path)


def guards(doc):
    """The PreToolUse entries that run the command guard."""
    return [h for g in doc.get("hooks", {}).get("PreToolUse", []) for h in g["hooks"]
            if "guard_tool_use.py" in " ".join([h["command"]] + h.get("args", []))]


@contextlib.contextmanager
def patched(obj, name, value):
    saved = getattr(obj, name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, saved)


def scenario():
    """The failures of one sync over a bots folder with every kind of child."""
    bad = []

    def want(what, got, wanted):
        if got != wanted:
            bad.append("%s = %r, want %r" % (what, got, wanted))
    if os.path.exists(owned.path()):
        os.remove(owned.path())
    write(os.path.join(OUTSIDE, "AGENTS.md"), "# outside\n")
    bots_folder("bot-a", "bot-b", "other")
    write(os.path.join(BOTS, "tree", ".git"), "gitdir: %s\n" % os.path.join(TOY, "nowhere", ".git", "worktrees", "tree"))
    write(os.path.join(BOTS, "a-file.json"), "{}\n")
    write(os.path.join(BOTS, "bot-a", SETTINGS), OWN_KEYS)
    sandbox.link_dir(OUTSIDE, os.path.join(BOTS, "linked"))
    sandbox.git(os.path.join(BOTS, "bot-b"), "init", "-q")
    before, outside = files(HOME), files(OUTSIDE)

    _, dry = run_sync()
    want("files a dry-run changed", sorted(p for p, b in files(HOME).items() if before.get(p) != b), [])
    want("folders a dry-run would write", [n for n in ("bot-a", "bot-b") if "would write overrides -> %s" % lib.short(os.path.join(BOTS, n, SETTINGS)) in dry],
         ["bot-a", "bot-b"])

    code, out = run_sync("--apply")
    want("exit code and ! lines", (code, [l for l in out.splitlines() if l.lstrip().startswith("!")]), (0, []))
    after, tail = files(HOME), "/" + SETTINGS.replace("\\", "/")
    want("settings files written", sorted(p[:-len(tail)] for p in after if after[p] != before.get(p) and p.startswith("bots/") and p.endswith(tail)),
         ["bots/bot-a", "bots/bot-b"])
    want("the other project's folder was written", "bots/other" + tail in after, False)
    want("files the link leads to", files(OUTSIDE), outside)
    exclude = "bots/bot-b/.git/info/exclude"
    changed = sorted(p for p in set(before) | set(after) if p.startswith(("bots/", "code/")) and before.get(p) != after.get(p))
    want("files changed beside the settings", [p for p in changed if not p.endswith(tail)], ["bots/bot-a" + tail + ".bak", exclude])
    want("lines added to the exclude file of the agent's repository", after[exclude].replace(before[exclude], b"").split(),
         [b"/.claude/settings.local.json*"])
    for n in ("bot-a", "bot-b"):
        doc = load(os.path.join(BOTS, n, SETTINGS)) or {}
        perms = doc.get("permissions", {})
        deny = perms.get("deny", [])
        got = sum(rule(d) in deny for d in (STACK, MACHINE, lib.ROOT))
        if got < 2:
            bad.append("deny rules on Plasma's folders in %s = %d, want 2 or more" % (n, got))
        want("own keys of %s" % n, {k: doc.pop(k) for k in OWN_KEYS if k in doc}, OWN_KEYS if n == "bot-a" else {})
        want("keys of %s" % n, sorted(doc), ["enabledPlugins", "extraKnownMarketplaces", "hooks", "permissions"])
        want("hook events of %s" % n, list(doc.get("hooks", {})), ["PreToolUse"])
        want("guard entries of %s" % n, len(guards(doc)), 1)
        want("plugins of %s" % n, doc.get("enabledPlugins"), {"toyplug@toyplug": True})
        want("permissions of %s" % n, (sorted(perms), perms.get("allow"), OWN_RULES["deny"][0] in deny), (["allow", "deny"], OWN_RULES["allow"], True))
        want("the PowerShell tool is denied in %s" % n, "PowerShell" in deny, os.name == "nt")
    want("keys of the bots in ~/.claude.json", [k for k in (load(os.path.join(HOME, ".claude.json")) or {}).get("projects", {}) if "bots" in k], [])
    want("folders named as left alone", [n for n in ("linked", "other", "tree") if any(n in l for l in out.splitlines() if "left alone" in l)],
         ["linked", "other", "tree"])
    want("a line counts the folders", "2 folder(s)" in out, True)
    code, _ = run_sync("--apply")
    want("a second run's exit code and changes", (code, sorted(p for p, b in files(HOME).items() if after.get(p) != b)), (0, []))

    # Of two deleted folders, one had a project file of its own: its claims, the one on its backup included, are that project's.
    theirs = os.path.join(BOTS, "theirs", SETTINGS)
    owned.record(theirs, [owned.claim("key", ["env"], {}, "theirs")], True)
    for slp in (theirs, os.path.join(BOTS, "bot-b", SETTINGS)):
        owned.record(slp + ".bak", [owned.claim("file", [], "", "core")], True, part="bak")
    sandbox.rmtree(os.path.join(BOTS, "bot-b"))
    code, _ = run_sync("--apply")
    want("exit code after a folder is deleted", code, 0)
    want("files on record below the folders that are gone",
         sorted(f for f in owned.load()[0] if any(os.path.join("bots", n) + os.sep in f for n in ("bot-b", "theirs"))), [theirs, theirs + ".bak"])
    want("bot-a is on record", os.path.join(BOTS, "bot-a", SETTINGS) in owned.load()[0], True)
    return bad


def unreadable():
    """The failures of a sync while the project file of a folder below the bots folder cannot be read: whose folder that is is not known,
    so one with a settings file stays as it is, and one without, where nothing can be overwritten, gets the setup."""
    bad, path = [], os.path.join(PROJECTS, "other.claude.json")
    good = dict(load(path), command_guard=True, permissions={"allow": ["Bash(other:*)"]})
    write(path, good)
    bots_folder("bot-a", "other")
    code, out = run_sync("--apply", name="other")
    if code or "other/" + SETTINGS.replace("\\", "/") not in files(BOTS):
        return ["the sync of the other project = exit %s, want 0 and its settings file -- %s" % (code, out)]
    tail = "/" + SETTINGS.replace("\\", "/")
    for case, new, text in (("no JSON", "bot-a", json.dumps(good)[:-1]), ("a field of the wrong type", "bot-b", dict(good, servers="x"))):
        write(path, text)
        write(os.path.join(BOTS, new, "AGENTS.md"), "# %s\n" % new)
        before = files(BOTS)
        code, out = run_sync("--apply")
        changed = sorted(p for p, b in files(BOTS).items() if before.get(p) != b)
        if changed != [new + tail]:
            bad.append("other.claude.json with %s: files the sync of the bots changed = %r, want %r" % (case, changed, [new + tail]))
        elif len(guards(load(os.path.join(BOTS, new, SETTINGS)))) != 1:
            bad.append("other.claude.json with %s: the new folder has no guard entry" % case)
        named = [l for l in out.splitlines() if l.startswith("   ! ") and "other.claude.json" in l and "stays as it is" in l and "gets the setup" in l]
        if (code, len(named), "cannot be listed" in out) != (1, 1, False):
            bad.append("other.claude.json with %s: exit code, ! lines that name it and say both, 'cannot be listed' = %r, want (1, 1, False) -- %s"
                       % (case, (code, len(named), "cannot be listed" in out), out))
    write(path, good)
    write(os.path.join(BOTS, "bot-a", SETTINGS), OWN_KEYS)  # a settings file that waited for the repair
    before = files(BOTS)
    code, _ = run_sync("--apply")
    changed = sorted(p.split("/")[0] for p, b in files(BOTS).items() if before.get(p) != b and p.endswith(tail))
    if (code, changed) != (0, ["bot-a"]):
        bad.append("other.claude.json repaired: exit code and folders written = %r, want (0, ['bot-a'])" % ((code, changed),))
    write(path, {"project": "other", "project_path": "~/bots/other"})
    return bad


def taken_over():
    """The failures of a sync of the bots over a folder that had a project file of its own: the `env` and `skillOverrides` that plasma
    wrote for that project go, unless they were edited since, and what another folder's file had of its own stays."""
    bad, path, secrets = [], os.path.join(PROJECTS, "other.claude.json"), os.path.join(MACHINE, "credentials", "secrets.json")
    slp, skills = os.path.join(OTHER, SETTINGS), [os.path.join(HOME, ".claude", "skills", n) for n in ("toy-common", "toy-skill")]
    write(secrets, {"toy_key": "toy-value"})
    for d in skills:
        write(os.path.join(d, "SKILL.md"), "---\nname: %s\ndescription: x\n---\n" % os.path.basename(d))
    for case in ("unchanged", "edited"):
        bots_folder("bot-a", "other")
        write(os.path.join(BOTS, "bot-a", SETTINGS), OWN_KEYS)
        write(path, {"project": "other", "project_path": "~/bots/other", "env": {"TOY_KEY": "${toy_key}"}, "skills_keep": []})
        code, out = run_sync("--apply", name="other")
        doc = load(slp) or {}
        if code or doc.get("env", {}).get("TOY_KEY") != "toy-value" or doc.get("skillOverrides", {}).get("toy-skill") != "off":
            return bad + ["the sync of the other project = exit %s, want 0, its env and its skillOverrides -- %s" % (code, out)]
        kept = {}
        if case == "edited":
            kept = {"env": dict(doc["env"], MINE="1"), "skillOverrides": dict(doc["skillOverrides"], mine="off")}
            write(slp, dict(doc, **kept))
        os.remove(path)
        runs = [run_sync("--apply") for _ in range(2)]
        # An edited key is named once, as every edited leftover is: it may still hold a secret.
        got = [(code, [k for k in OWN_KEYS if "%s was edited by hand, left in place" % k in out]) for code, out in runs]
        if got != [(1, list(OWN_KEYS)) if kept else (0, []), (0, [])]:
            bad.append("project file removed, %s: exit code and keys named as edited, of two syncs = %r" % (case, got))
        for n, wanted in (("other", kept), ("bot-a", OWN_KEYS)):
            doc = load(os.path.join(BOTS, n, SETTINGS)) or {}
            got = (len(guards(doc)), {k: doc[k] for k in OWN_KEYS if k in doc})
            if got != (1, wanted):
                bad.append("project file removed, %s: (guard entries, env and skillOverrides) of %s = %r, want %r" % (case, n, got, (1, wanted)))
    write(secrets, {})
    for d in skills:
        sandbox.rmtree(d)
    write(path, {"project": "other", "project_path": "~/bots/other"})
    return bad


def refusals():
    """The failures of what a bots file may hold (lib.project_error)."""
    bad, looked = [], 0
    sample = {str: "x", list: [], dict: {}, bool: True, int: 5}
    for field, kind in lib.PROJECT_FIELDS.items():
        if field in ALLOWED:
            continue
        looked += 1
        kind = kind[0] if isinstance(kind, tuple) else bool if kind == frozenset({bool, dict}) else str if isinstance(kind, frozenset) else kind
        why = lib.project_error(bots_file(**{field: "off" if field == "factory" else sample[kind]}))
        if not (why and field in why and "a bots file may not set it" in why):
            bad.append("a bots file with %s = %r, want it refused with 'a bots file may not set it'" % (field, why))
    if looked < 20:
        bad.append("fields tried = %d, want 20 or more" % looked)
    for prof in (bots_file(), bots_file(frozen=True, _note="n")):
        if lib.project_error(prof) is not None:
            bad.append("project_error of a bots file with %s = %r, want None" % (sorted(prof), lib.project_error(prof)))
    if not lib.project_error(bots_file(type="other")):
        bad.append("a project file of type 'other' = accepted, want it refused")
    for key in ("settings", "ignore", "worktrees", "env"):
        why = lib.project_error(bots_file(plugins=["with-" + key]))
        if not why or "with-" + key not in why:
            bad.append("a bots file that lists a plugin with %s = %r, want it refused by name" % (key, why))
    return bad


def one_bad_folder():
    """The failures of a sync over bot-a, whose settings file or folder has something wrong in it, and bot-b after it."""
    bad, path = [], os.path.join(PROJECTS, "bots.claude.json")
    rules = dict(OWN_RULES, ask=["Bash(toy-ask:*)"], additionalDirectories=["/srv/toy/shared"])
    write(path, bots_file(permissions=rules))
    odd = {"allow": [{"tool": "Bash"}, "Bash(mine:*)"], "deny": [["Bash(rm:*)"], None], "ask": [{}], "additionalDirectories": [{"path": "/srv"}]}
    slp = {n: os.path.join(BOTS, n, SETTINGS) for n in ("bot-a", "bot-b")}

    def set_up(n):
        """(guard entries, whether Plasma's folders are denied, the rules of the bots file that are missing) of folder `n`."""
        doc = load(slp[n]) or {}
        perms = doc.get("permissions", {})
        return len(guards(doc)), rule(STACK) in perms.get("deny", []), [r for k in rules for r in rules[k] if r not in perms.get(k, [])]

    def synced(case):
        """The '!' lines of a sync, which has to end by itself and to set bot-b up."""
        try:
            code, out = run_sync("--apply")
        except Exception as e:
            bad.append("%s: the sync ended with %s: %s" % (case, type(e).__name__, e))
            return []
        bangs = [l for l in out.splitlines() if lib.BANG.match(l)]
        if (code, set_up("bot-b")) != (1 if bangs else 0, (1, True, [])):
            bad.append("%s: exit code and the setup of bot-b = %r, want %r" % (case, (code, set_up("bot-b")), (1 if bangs else 0, (1, True, []))))
        return bangs

    bots_folder("bot-a", "bot-b")
    write(slp["bot-a"], {"permissions": odd})
    for case in ("entries that are not strings", "entries that are not strings, a second sync"):
        bangs = synced(case)
        perms = load(slp["bot-a"])["permissions"]
        if (bangs, set_up("bot-a"), {k: perms[k][:len(odd[k])] for k in odd}) != ([], (1, True, []), odd):
            bad.append("%s: ! lines, setup and permissions of bot-a = %r, want none, (1, True, []) and its own entries first" % (
                case, (bangs, set_up("bot-a"), perms)))

    bots_folder("bot-a", "bot-b")
    write(slp["bot-a"], {"permissions": {"allow": 5}})
    bangs = synced("an allow that is a number")
    if (len(bangs), "bot-a" in "".join(bangs), len(guards(load(slp["bot-a"]))), load(slp["bot-a"])["permissions"].get("allow")) != (1, True, 1, 5):
        bad.append("an allow that is a number: ! lines and settings of bot-a = %r, want one that names it, the guard and the 5" % ((bangs, load(slp["bot-a"])),))

    bots_folder("bot-a", "bot-b")
    write(slp["bot-a"], {"enabledPlugins": None, "extraKnownMarketplaces": None})
    bangs, doc = synced("plugin keys that are null"), load(slp["bot-a"])
    if (bangs, set_up("bot-a"), doc["enabledPlugins"], list(doc["extraKnownMarketplaces"] or ())) != ([], (1, True, []), {"toyplug@toyplug": True}, ["toyplug"]):
        bad.append("plugin keys that are null: ! lines and settings of bot-a = %r, want none, the setup and the plugin" % ((bangs, doc),))

    for hooks in ([], {"PreToolUse": None}, {"PreToolUse": [{"hooks": "x"}]}):
        case = "hooks of the wrong shape, %s" % json.dumps(hooks)
        bots_folder("bot-a", "bot-b")
        write(slp["bot-a"], {"hooks": hooks})
        bangs, doc = synced(case), load(slp["bot-a"])
        if (len(bangs), "bot-a" in "".join(bangs), "guard" in "".join(bangs), doc["hooks"], rule(STACK) in doc.get("permissions", {}).get("deny", [])) != (
                1, True, True, hooks, True):
            bad.append("%s: ! lines and settings of bot-a = %r, want one that names it and the guard, the hooks as they were and the deny rules" % (
                case, (bangs, doc)))

    real = skills.write_settings_local

    def broken(ctx, prof, *rest):
        if os.path.basename(prof["project_path"]) == "bot-a":
            raise KeyError("toy")
        return real(ctx, prof, *rest)
    for case, fault in (("a file called .claude", contextlib.nullcontext()), ("an error nobody foresaw", patched(skills, "write_settings_local", broken))):
        bots_folder("bot-a", "bot-b")
        if case == "a file called .claude":
            sandbox.rmtree(os.path.join(BOTS, "bot-a", ".claude"))
            write(os.path.join(BOTS, "bot-a", ".claude"), "a file\n")
        with fault:
            bangs = synced(case)
        if (len(bangs), "bot-a" in "".join(bangs)) != (1, True):
            bad.append("%s: ! lines = %r, want one that names bot-a" % (case, bangs))
    write(path, bots_file())
    return bad


def group_write():
    bad = scenario()
    if bad:
        return bad
    with patched(sync, "own_project", lambda name, prof: True):
        got = scenario()
    line = "deny rules on Plasma's folders in bot-a = 0, want 2 or more"
    if line not in got:
        bad.append("planted: Plasma's own exemption given to the bots file does not fail with %r -- %s" % (line, got))
    with patched(sysutil, "is_link", lambda p: False), patched(lib, "resolve_project", lambda path, profs=None: "bots"):
        got = scenario()
    line = "the other project's folder was written = True, want False"
    if line not in got:
        bad.append("planted: the skip taken out does not fail with %r -- %s" % (line, got))

    named = sync.plasma_deny("plasma", bots_file(project="plasma", project_path=os.path.join(BOTS, "bot-a")))[0]
    if len(named) < 2:
        bad.append("deny rules of a bots file called plasma = %r, want 2 or more" % named)
    bots_folder()
    code, out = run_sync("--apply")
    if code or "no folder" not in out or files(BOTS):
        bad.append("an empty bots folder = exit %s, files %s, want exit 0, no file and a line that says so -- %s" % (code, sorted(files(BOTS)), out))
    return bad + unreadable() + taken_over() + one_bad_folder() + refusals()


def start_row(env, folder):
    """(seconds until `folder`'s settings file is there or None, the output) of the toy home's session-start row, run as Claude Code runs it."""
    rows = [h for g in load(os.path.join(HOME, ".claude", "settings.json"))["hooks"]["SessionStart"] for h in g["hooks"]
            if "session-start" in " ".join([h["command"]] + h.get("args", []))]
    if len(rows) != 1:
        return None, "%d session-start rows in the toy home's settings.json" % len(rows)
    argv = [rows[0]["command"]] + rows[0]["args"] if "args" in rows[0] else rows[0]["command"]
    target, seen, log = os.path.join(folder, SETTINGS), None, os.path.join(TOY, "row.log")
    with open(log, "w", encoding="utf-8") as fh:
        start = time.monotonic()
        proc = subprocess.Popen(argv, shell=isinstance(argv, str), cwd=folder, env=dict(env, CLAUDE_PROJECT_DIR=folder),
                                stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT)
        running = True
        while running:
            running = proc.poll() is None  # before the look, so that a file written last is seen
            if seen is None and os.path.exists(target):
                seen = time.monotonic() - start
            time.sleep(0.01)
    with open(log, encoding="utf-8", errors="replace") as fh:
        return seen, fh.read()


def group_session():
    bad = []
    sandbox.copy_engine(ENGINE)
    env = sandbox.bare_env(HOME, TOY, PATH=os.environ["PATH"])
    bots_folder(*("bot-%d" % i for i in range(9)))
    r = subprocess.run([sys.executable, os.path.join(ENGINE, "bin", "plasma"), "sync", "--all", "--apply"], env=env, cwd=TOY,
                       capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if not os.path.exists(os.path.join(HOME, ".claude", "settings.json")):
        return ["plasma sync --all --apply wrote no user settings -- exit %d %s" % (r.returncode, (r.stdout + r.stderr)[-1500:])]

    baseline, new = [], []
    for _ in range(3):
        if os.path.exists(os.path.join(APP, SETTINGS)):
            os.remove(os.path.join(APP, SETTINGS))
        seen, out = start_row(env, APP)
        if seen is None:
            return ["settings file of the ordinary project = missing, want it written -- %s" % out]
        baseline.append(seen)
    for i in range(3):
        folder = os.path.join(BOTS, "new-%d" % i)
        os.makedirs(folder)
        seen, out = start_row(env, folder)
        if seen is None:
            return ["settings file of the new folder = missing, want the guard entry, the plugin and the deny rules -- %s" % out]
        new.append(seen)
        doc = load(os.path.join(folder, SETTINGS))
        perms = doc.get("permissions", {})
        got = (len(guards(doc)), doc.get("enabledPlugins"), [rule(d) in perms.get("deny", []) for d in (STACK, MACHINE, ENGINE)],
               [set(OWN_RULES[k]) <= set(perms.get(k, [])) for k in ("allow", "deny")])
        if got != (1, {"toyplug@toyplug": True}, [True] * 3, [True] * 2):
            bad.append("the new folder's (guard entries, plugins, deny rules on Plasma's folders, the file's own permissions) = %r" % (got,))
        sandbox.rmtree(folder)
    print("session: seconds from the start of the row to the settings file: ordinary project %s, new folder beside nine others %s; middle %.2f and %.2f"
          % (" ".join("%.2f" % t for t in baseline), " ".join("%.2f" % t for t in new), sorted(baseline)[1], sorted(new)[1]))
    return bad


def uninstalled(case, during=contextlib.nullcontext()):
    """The failures of one uninstall after a sync. `case`: "frozen" and "deleted" say what happened to the bots file, "everything" is an
    uninstall without a name. `during`: what is planted while the uninstall runs."""
    from plasma import uninstall  # here, not at the top: it reads config/plasma.json when it is imported, and home() writes that
    bad, path = [], os.path.join(PROJECTS, "bots.claude.json")

    def want(what, got, wanted):
        if got != wanted:
            bad.append("%s: %s = %r, want %r" % (case, what, got, wanted))
    write(path, bots_file())
    bots_folder("bot-a", "bot-b", "gone")
    write(os.path.join(BOTS, "bot-a", SETTINGS), {
        **OWN_KEYS, "permissions": {"allow": ["Bash(mine:*)"]}, "enabledPlugins": {"mine@toy": True},
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "node /opt/toy/mine.js"}]}]}})
    sandbox.git(os.path.join(BOTS, "bot-b"), "init", "-q")
    own = "bot-a/" + SETTINGS.replace("\\", "/")

    def state():
        return {p: json.loads(b) if p == own else b for p, b in files(BOTS).items() if not p.startswith("gone/")}
    before = state()
    code, out = run_sync("--apply")
    entries = [len(guards(load(os.path.join(BOTS, n, SETTINGS)) or {})) for n in ("bot-a", "bot-b", "gone")]
    if code or entries != [1, 1, 1]:
        return ["%s: guard entries after the sync = %r (exit %s), want [1, 1, 1] -- %s" % (case, entries, code, out)]
    sandbox.rmtree(os.path.join(BOTS, "gone"))
    if case == "frozen":
        write(path, bots_file(frozen=True))
    elif case == "deleted":
        os.remove(path)

    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), during:
        code = uninstall.main(argparse.Namespace(project=None if case == "everything" else "bots", integration=None, apply=True))
    write(path, bots_file())
    after = state()
    want("guard entries left below", sum(len(guards(load(os.path.join(BOTS, n, SETTINGS)) or {})) for n in ("bot-a", "bot-b")), 0)
    want("files that differ from before the sync", sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p)), [])
    # Without the bots file nothing says that the folder was one of an agent and not a link that is gone: it is named, as a project's is.
    named = [l for l in out.getvalue().splitlines() if l.startswith("  ! ")]
    want("exit code and folders named on a ! line", (code, [lib.short(os.path.join(BOTS, "gone")) in l for l in named]),
         (1, [True]) if case == "deleted" else (0, []))
    return bad


def group_uninstall():
    bad = [line for case in ("frozen", "deleted", "everything") for line in uninstalled(case)]
    if bad:
        return bad
    got = uninstalled("frozen", patched(lib, "setup_folders", lambda prof, profs=None: ([], [])))
    line = "frozen: guard entries left below = 2, want 0"
    if line not in got:
        bad.append("planted: the folders below left out of the scope does not fail with %r -- %s" % (line, got))

    # Seen failing on Windows: "whether another checkout's session-start row is this one's = ValueError, want False": one spelling
    # of the row's words is `-P C:\...`, which is no path.
    from plasma import uninstall
    for whose, root, wanted in (("another checkout's", os.path.join(TOY, "elsewhere"), False), ("this checkout's", lib.ROOT, True)):
        try:
            got = uninstall._session_start({"command": sys.executable, "args": ["-P", os.path.join(root, "bin", "plasma"), "session-start"]})
        except ValueError as e:
            got = type(e).__name__
        if got != wanted:
            bad.append("whether %s session-start row is this one's = %s, want %s" % (whose, got, wanted))
    return bad


def rows_of(res):
    """What a row function of the doctor gave, as a list."""
    return res if isinstance(res, list) else [res]


def group_doctor():
    from plasma import cli, swap  # here, not at the top: they read config/plasma.json when they are imported, and home() writes that
    from plasma.adapters import claude, codex
    bad, bots = [], os.path.join(PROJECTS, "bots.claude.json")

    def where(detail):
        own = os.path.join(BOTS, SETTINGS)
        return "the settings file of the bots folder itself" if own in detail or lib.short(own) in detail else detail

    def want(case, res, *wanted):
        """`res`: a row's results. `wanted`: for each, its level and the words its detail has to hold."""
        got = rows_of(res)
        if len(got) != len(wanted):
            bad.append("%s: %d result(s), want %d -- %s" % (case, len(got), len(wanted), got))
        for row, (level, *words) in zip(got, wanted):
            if row.level != level or [w for w in words if w not in row.detail]:
                bad.append("%s: %s = %s (%s), want %s, %s" % (case, row.name, row.level, where(row.detail), level, ", ".join(words)))

    def deny(case, *wanted):
        want(case, claude.deny_row("bots"), *(wanted if os.name == "nt" else [("SKIP", "NOT RUN, NOT ARMED")]))
    write(bots, bots_file())
    bots_folder("bot-a", "bot-b")
    a, b = (os.path.join(BOTS, n, SETTINGS) for n in ("bot-a", "bot-b"))
    code, out = run_sync("--apply")
    if code:
        return ["the sync before the doctor = exit %s, want 0 -- %s" % (code, out)]

    tries, answers = [], swap.guard_answers
    with patched(swap, "guard_answers", lambda *args, **kw: tries.append(args) or answers(*args, **kw)):
        want("all right", cli.command_guard_smoke("bots"), ("PASS", "looked at 2 folder(s)"))
    if bad:
        return bad
    if len(tries) != 1:
        bad.append("times the live guard was tried for two folders = %d, want 1" % len(tries))
    deny("all right", ("PASS", "looked at 2 folder(s)"))

    # What each run of the whole doctor says about the bots file outside its own rows. The memory row names the files without a memory
    # only once a project has one.
    app = os.path.join(PROJECTS, "app.claude.json")
    write(app, dict(load(app), memory={"backend": "hindsight", "url": "http://localhost:9", "bank": "toy"}))
    for name in (None, "bots"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            cli.cmd_doctor(argparse.Namespace(project=name))
        lines = out.getvalue().splitlines()
        named = [l for l in lines if l.startswith(("WARN", "FAIL")) and re.search(r"\bbots\b", l.replace(os.path.basename(TOY), "").replace(lib.short(OTHER), ""))]
        if len(lines) < 15 or not [l for l in lines if l.startswith("PASS  guard bots")]:
            bad.append("plasma doctor %s = %d line(s), want 15 or more and a PASS of guard bots -- %s" % (name or "", len(lines), lines))
        if named:
            bad.append("lines of plasma doctor %s that warn about the bots file = %s, want none" % (name or "", named))
    want("Codex's trust row, asked for the bots file", codex.trust_row("bots"), ("SKIP", "NOT RUN, NOT ARMED"))

    doc = load(a)
    guards(doc)[0]["timeout"] = 1
    del doc["enabledPlugins"]
    doc["permissions"]["deny"] = [x for x in doc["permissions"]["deny"] if x != "PowerShell"]
    write(a, doc)
    want("one entry edited", cli.command_guard_smoke("bots"), ("FAIL", a, "plasma sync --apply bots"))
    deny("one rule taken out", ("FAIL", a, "plasma sync --apply bots"))
    os.remove(b)
    want("one edited, one file gone", cli.command_guard_smoke("bots"), ("FAIL", a), ("FAIL", b))

    write(bots, bots_file(frozen=True))
    want("frozen", cli.frozen_drift("bots"), ("WARN", "bot-a: enabledPlugins", "bot-b: ", "2 folder(s)"))
    want("frozen", cli.command_guard_smoke("bots"), ("PASS", "frozen"))
    write(bots, bots_file())
    run_sync("--apply")
    write(bots, bots_file(frozen=True))
    want("frozen, nothing edited", cli.frozen_drift("bots"), ("PASS", "2 folder(s)"))

    bots_folder()
    want("frozen, no folder below", cli.frozen_drift("bots"), ("SKIP", "NOT RUN, NOT ARMED", "no folder"))
    write(bots, bots_file())
    want("no folder below", cli.command_guard_smoke("bots"), ("SKIP", "NOT RUN, NOT ARMED", "no folder"))
    deny("no folder below", ("SKIP", "NOT RUN, NOT ARMED", "no folder"))

    # The folders that get nothing from the bots file are named, each with its reason.
    bots_folder("bot-a", "other")
    write(os.path.join(BOTS, "tree", ".git"), "gitdir: %s\n" % os.path.join(TOY, "nowhere", ".git", "worktrees", "tree"))
    write(os.path.join(OUTSIDE, "AGENTS.md"), "# outside\n")
    sandbox.link_dir(OUTSIDE, os.path.join(BOTS, "linked"))
    left = ("linked left alone (a link)", "other left alone (the folder of other)", "tree left alone (a linked worktree)")
    run_sync("--apply")
    want("folders left alone", cli.command_guard_smoke("bots"), ("PASS", "looked at 1 folder(s)", *left))
    sandbox.rmtree(os.path.join(BOTS, "bot-a"))
    want("only folders left alone", cli.command_guard_smoke("bots"), ("SKIP", "NOT RUN, NOT ARMED", "no folder", *left))
    return bad


GROUPS = {"write": group_write, "session": group_session, "uninstall": group_uninstall, "doctor": group_doctor}


def main(argv):
    if [a for a in argv if a not in GROUPS]:
        sys.exit("usage: test_bots.py [%s]" % "] [".join(GROUPS))
    home()
    failed = 0
    for name in argv or GROUPS:
        bad = GROUPS[name]()
        failed += len(bad)
        for line in bad:
            print("FAIL %s" % line)
        print("%s: %s" % (name, "%d failure(s)" % len(bad) if bad else "OK"))
    sandbox.cleanup(failed=bool(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
