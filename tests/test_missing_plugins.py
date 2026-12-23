#!/usr/bin/env python3
"""A session start names each plugin its project turns on that is not installed for it, with the commands that install it for that project
alone, and says nothing when it cannot tell.

Every case goes through `cli.cmd_session_start` in a toy HOME (the records of Claude Code and the project's two settings files, as files) and
reads the systemMessage it prints. The generators, the lock and the toolchain row are stubbed: they have their own suites.

Seen failing before cli.missing_plugins existed: "FAIL a marketplace this machine has: the install command alone -- []" and the same for each
case that wants a line. The scopes, the records of another project, the reserved names and the `file` marketplace were seen failing on the
code that knew none of them: "FAIL installed for another project only (local): named -- []".
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import sandbox  # noqa: E402
from plasma import cli, lib, toolchain  # noqa: E402

os.environ.pop("CLAUDE_CONFIG_DIR", None)
os.environ.pop("CLAUDE_PROJECT_DIR", None)
failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", detail)


top = sandbox.mkdtemp("missing-plugins-test-")
home, project = os.path.join(top, "home"), os.path.join(top, "project")
os.makedirs(home)
os.makedirs(project)
lib.HOME = home
PROF = {}
started = []
lib.lock = lambda timeout=20: contextlib.nullcontext()
lib.resolve_project = lambda path: "p"
lib.projects = lambda skipped=None: {"p": dict(PROF, project_path=project)}
toolchain.row = lambda: lib.Result("PASS", "toolchain", "all present")
cli.SYNC = []
lib.run = lambda *a, **k: started.append(a)
subprocess.Popen = lambda *a, **k: started.append(a)

INSTALLED, MARKETS = "plugins/installed_plugins.json", "plugins/known_marketplaces.json"
GITHUB = {"source": "github", "repo": "owner/market"}
HAVE = {"version": 2, "plugins": {"here@market": [{"scope": "user", "version": "1.0.0"}]}}
KNOWN = {"market": {"source": GITHUB}, "folder": {"source": {"source": "directory", "path": "/srv/folder"}},
         "single": {"source": {"source": "file", "path": "/srv/marketplace.json"}}}


def put(path, value):
    """`value` as the file `path`: bytes as they are, DIR a directory in its place (a file nobody can read, on every system), None no file."""
    if os.path.isdir(path):
        os.rmdir(path)
    elif os.path.exists(path):
        os.remove(path)
    if value is DIR:
        os.makedirs(path)
    elif value is not None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(value if isinstance(value, bytes) else json.dumps(value).encode())


DIR = object()


def notes(on=None, declared=None, installed=HAVE, markets=KNOWN, local=None, shared=None, base=None):
    """The notes one session start prints, for a project whose settings.local.json turns `on` on and declares the marketplaces `declared`
    (or holds `local` as it is), and whose committed settings.json is `shared`."""
    base = base or os.path.join(home, ".claude")
    put(os.path.join(base, INSTALLED), installed)
    put(os.path.join(base, MARKETS), markets)
    if local is None:
        local = {"enabledPlugins": on or {}, "extraKnownMarketplaces": {n: {"source": s} for n, s in (declared or {}).items()}}
    put(os.path.join(project, ".claude", "settings.local.json"), local)
    put(os.path.join(project, ".claude", "settings.json"), shared)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.cmd_session_start(None)
    check("a session start exits 0", code == 0, code)
    if not out.getvalue():
        return []
    return json.loads(out.getvalue())["systemMessage"].removeprefix("plasma -- ").split(" | ")


def commands(got):
    return [re.findall(r"`([^`]+)`", n) for n in got]


INSTALL = "claude plugin install gone@%s --scope local"
ADD = "claude plugin marketplace add %s --scope local"

# --- what is named, and the commands
got = notes({"gone@market": True, "here@market": True})
check("a marketplace this machine has: the install command alone", commands(got) == [[INSTALL % "market"]] and "gone@market" in got[0], got)
for label, source, want in (
        ("a GitHub repository", {"source": "github", "repo": "owner/new"}, "owner/new"),
        ("a GitHub repository at a ref", {"source": "github", "repo": "owner/new", "ref": "v1.2"}, "owner/new#v1.2"),
        ("a git address", {"source": "git", "url": "https://git.example.com/owner/new.git"}, "https://git.example.com/owner/new.git"),
        ("a git address at a ref", {"source": "git", "url": "https://git.example.com/owner/new.git", "ref": "v1"},
         "https://git.example.com/owner/new.git#v1")):
    got = notes({"gone@new": True}, {"new": source})
    check("a marketplace only the project declares, %s: its step first" % label, commands(got) == [[ADD % want, INSTALL % "new"]], got)
got = notes(local={}, shared={"enabledPlugins": {"gone@new": True}, "extraKnownMarketplaces": {"new": {"source": GITHUB}}})
check("the project's committed settings count too, and both commands are of the project's scope",
      commands(got) == [[c.replace("local", "project") for c in (ADD % "owner/market", INSTALL % "new")]], got)
got = notes({"gone@market": True}, shared={"enabledPlugins": {"gone@market": True}})
check("turned on in both files: the local one wins, and so does its scope", commands(got) == [[INSTALL % "market"]], got)
got = notes({"b@market": True, "a@market": True})
check("two missing plugins are two lines", len(got) == 2 and "a@market" in got[0] and "b@market" in got[1], got)
got = notes({"gone@market": True}, installed={"version": 2, "plugins": {}})
check("a record with no plugin in it is a machine with none installed", commands(got) == [[INSTALL % "market"]], got)
got = notes({"gone@new": True}, {"new": GITHUB}, installed={"plugins": {}}, markets={})
check("a new machine, both records there and empty: named", commands(got) == [[ADD % "owner/market", INSTALL % "new"]], got)

# --- a repository plasma does not know, or one it will not put in a command: said, and nothing of it is quoted
for label, declared in (
        ("nobody declares it", {}),
        ("a source of another kind", {"new": {"source": "npm", "package": "some-package"}}),
        ("a login in the address", {"new": {"source": "git", "url": "https://user:FAKE-TOKEN@git.example.com/o/r.git"}}),
        ("shell words in the repository", {"new": {"source": "github", "repo": "o/r; touch FAKE-TOKEN"}}),
        ("shell words in the ref", {"new": {"source": "github", "repo": "o/r", "ref": "$(touch FAKE-TOKEN)"}}),
        ("an option for a repository", {"new": {"source": "github", "repo": "--FAKE-TOKEN/r"}}),
        ("a repository that is no text", {"new": {"source": "github", "repo": 5}}),
        ("a source that is no object", {"new": "FAKE-TOKEN"})):
    got = notes({"gone@new": True}, declared)
    check("an unknown repository is said, not guessed: %s" % label,
          len(got) == 1 and "does not know the repository of the marketplace new" in got[0]
          and commands(got) == [[ADD % "<repository>", INSTALL % "new"]]
          and "FAKE-TOKEN" not in got[0], got)

# --- what is not named (each beside gone@market, which is: the line proves the check looked)
for label, on, declared, shared in (
        ("installed", "here@market", {}, None),
        ("from a folder this machine registered", "gone@folder", {}, None),
        ("from a folder the project declares", "gone@mine", {"mine": {"source": "directory", "path": "/srv/mine"}}, None),
        ("from a marketplace file this machine registered", "gone@single", {}, None),
        ("from a marketplace file the project declares", "gone@mine", {"mine": {"source": "file", "path": "/srv/marketplace.json"}}, None),
        ("built into Claude Code", "tool@builtin", {}, None),
        ("of this session alone", "tool@inline", {}, None),
        ("a folder of skills", "tool@skills-dir", {}, None),
        ("synced from the account", "tool@synced", {}, None),
        ("no plugin id", "x`; touch y`@market", {}, None)):
    got = notes({on: True, "gone@market": True}, declared, shared=shared)
    check("not named: %s" % label, commands(got) == [[INSTALL % "market"]], got)
got = notes({"off@market": False, "gone@market": True}, shared={"enabledPlugins": {"off@market": True}})
check("not named: one the project turns off, over its committed settings", commands(got) == [[INSTALL % "market"]], got)

# --- whose install it is: one of local or project scope is its own project's, as Claude Code loads it
elsewhere = os.path.join(top, "another")
for scope in ("local", "project"):
    got = notes({"gone@market": True}, installed={"plugins": {"gone@market": [{"scope": scope, "projectPath": elsewhere}]}})
    check("installed for another project only (%s): named" % scope, commands(got) == [[INSTALL % "market"]], got)
    got = notes({"mine@market": True, "gone@market": True}, installed={"plugins": {"mine@market": [
        {"scope": scope, "projectPath": elsewhere}, {"scope": scope, "projectPath": os.path.join(project, "")}]}})
    check("installed for this project among others (%s): not named" % scope, commands(got) == [[INSTALL % "market"]], got)
for label, value in (("user scope", [{"scope": "user"}]), ("managed scope", [{"scope": "managed"}]),
                     ("managed scope with a project's path", [{"scope": "managed", "projectPath": elsewhere}]),
                     ("a record of another shape", {"version": "1"}), ("an install of another shape", ["1"]), ("no list of installs", None),
                     ("a path that is no text", [{"scope": "local", "projectPath": 5}])):
    got = notes({"wide@market": True, "gone@market": True}, installed={"plugins": {"wide@market": value}})
    check("%s counts in every project" % label, commands(got) == [[INSTALL % "market"]], got)

PROF["frozen"] = True
got = notes({"gone@market": True})
check("not named: anything of a frozen project", got == [], got)
PROF.clear()

# --- a record that is missing, unreadable or of another shape says nothing, and the session starts
for label, value in (("missing", None), ("a directory", DIR), ("cut short", b'{"plugins": {'), ("empty", b""), ("null", b"null"), ("a list", []),
                     ("not UTF-8", b'{"plugins": "\xff"}')):
    for which in ("installed", "markets"):
        got = notes({"gone@market": True}, **{which: value})
        check("the %s record %s: nothing said" % (which, label), got == [], got)
for label, value in (("no plugins", {"version": 2}), ("a list of plugins", {"plugins": ["here@market"]})):
    got = notes({"gone@market": True}, installed=value)
    check("the installed record with %s: nothing said" % label, got == [], got)
for label, value in (("a directory", DIR), ("cut short", b"{"), ("a list", []), ("a list of plugins", {"enabledPlugins": ["gone@market"]})):
    got = notes(local=value)
    check("the project's settings %s: nothing said" % label, got == [], got)
got = notes(local={"enabledPlugins": {"gone@new": True}, "extraKnownMarketplaces": ["new"]})
check("the project's marketplaces a list: the repository is unknown", len(got) == 1 and "does not know the repository" in got[0], got)
got = notes({"gone@market": True}, markets={"market": "text"})
check("a registered marketplace of another shape is still registered", commands(got) == [[INSTALL % "market"]], got)

# --- the session's own config folder
other = os.path.join(top, "other-config")
notes({"gone@market": True})  # what HOME's record says: gone is missing
os.environ["CLAUDE_CONFIG_DIR"] = other
got = notes({"gone@market": True}, installed={"plugins": {"gone@market": [{"version": "1"}]}}, base=other)
check("CLAUDE_CONFIG_DIR: its record is read, not HOME's", got == [], got)
got = notes({"gone@market": True}, base=other)
check("CLAUDE_CONFIG_DIR: a plugin missing there is named", commands(got) == [[INSTALL % "market"]], got)
del os.environ["CLAUDE_CONFIG_DIR"]

check("no process was started", started == [], started)

print("%d check(s), %d failure(s)" % (n_checks[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
