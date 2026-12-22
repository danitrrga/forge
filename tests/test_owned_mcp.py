#!/usr/bin/env python3
"""plasma/mcp.py records what it wrote in ~/.claude.json and in a project's .codex/ (step 10, increment I3,
tasks T3+T4+T5; plasma/owned.py), so a coming `plasma uninstall` can take it out without reading a secret.

  C7  ~/.claude.json: one `key` claim per server plasma writes for a project, at
      ["projects", <project key>, "mcpServers", <server>], the hash of the resolved definition (it holds the
      secret, only its SHA-256 is kept), owner the project, part "mcp:<project key>": the file is shared by
      every project, so one project's run never erases another's claims.
  C10 <project>/.codex/config.toml (codex_harness on): kind `file`, at [], the hash of the text written,
      owner "codex", part "codex". With codex_harness off, plasma takes its own tables out of the file and
      the claim goes with them.
  C12 the `.codex/` ignore line plasma adds, as an item at ["line", <line>] of the file that holds it
      (.gitignore, or .git/info/exclude for a repo-owned project), part "codex": claimed only when plasma
      added it and kept on later runs while it is there; a line that was already there is never claimed; a
      claim of the same part for another line (an `.agents/` line) is left as it is.

A toy HOME, toy projects (git repositories, so the ignore lines are real) and a toy registry whose server
resolves FAKE_TOKEN, run in-process; the record must never hold the token. lib.may_write() is stubbed to
allow, because this checkout may be a linked worktree, which never writes. A dry-run records nothing, and
a second --apply that changes nothing does not rewrite the record.

Seen failing on 78d36ba (mcp.py claims nothing): 24 of 47 checks red, the 23 others (controls, dry-runs, a pre-existing line) pass there. First lines:
  FAIL C7: the server is claimed for project A -- []
  FAIL C7: two projects' claims coexist in the record -- ...
  FAIL C10: config.toml is claimed as a file, owner codex, part codex -- []
  FAIL C12: the added .codex/ line is claimed on .gitignore -- []
  FAIL C12: the line stays claimed on a second apply -- []
Negative controls on the finished code, each mutation of plasma/mcp.py put back from a copy, checks red: the
already-current path not recording (2); a dry-run recording (1); one shared part for every project (7); the
claim kind item (2); record_claims always rewriting (1); a line claimed whether or not plasma added it (5); a
claim not kept on later runs (4); the claims of other lines of the part erased (2); the ignore line never
claimed (9); a repo-owned project's line looked for in .gitignore (3); config.toml never claimed (4), claimed
without its part (2), its claim left when codex_harness goes off (1)."""
import contextlib
import io
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("owned-mcp-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: lib.STATE is computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, mcp, owned  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {"codex": True, "gsd": False},
               "codex_harness": True}, fh)
lib.settings.cache_clear()

APPLY, DRY = lib.Ctx(True, None, False), lib.Ctx(False, None, False)
FAKE_TOKEN = "fake-mcp-token-9c1d-NOT-REAL"
REGISTRY = {"srv": {"type": "stdio", "command": "srv", "args": [], "env": {"API_KEY": "${FAKE_TOKEN}"}},
            "srv2": {"type": "stdio", "command": "srv2", "args": [], "env": {}}}
SECRETS = {"FAKE_TOKEN": FAKE_TOKEN}
CJ = os.path.join(HOME, ".claude.json")
failures, n_checks, n_proj = [], [0], [0]
said = [""]  # what the last run_cj printed


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:600])


def project(gitignore=None, repo=True):
    """A toy project directory, a git repository unless `repo` is false, with that .gitignore if any."""
    n_proj[0] += 1
    p = os.path.join(TOY, "proj%d" % n_proj[0])
    os.makedirs(p)
    if repo:
        sandbox.git(p, "init", "-q")
    if gitignore is not None:
        with open(os.path.join(p, ".gitignore"), "w", encoding="utf-8") as fh:
            fh.write(gitignore)
    return p


def prof(p, name, **keys):
    return dict({"project": name, "project_path": p}, **keys)


def run_cj(ctx, *pairs):
    """One ~/.claude.json run over (project, servers) pairs, as sync.py drives it: open, project
    each, commit."""
    errors = []
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cj = mcp.ClaudeJson.open(ctx)
        for pr, sel in pairs:
            cj.project(pr, sel, REGISTRY, SECRETS, errors)
        line = cj.commit(ctx)
    said[0] = out.getvalue()
    return line, errors


def run_codex(ctx, pr, sel):
    errors = []
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        line = mcp.write_codex_project_mcp(ctx, pr, sel, REGISTRY, SECRETS, errors)
    return line, errors


def drop_registry():
    if os.path.exists(owned.path()):
        os.remove(owned.path())


def raw():
    return open(owned.path(), encoding="utf-8").read() if os.path.exists(owned.path()) else ""


def mtime():
    return os.stat(owned.path()).st_mtime_ns if os.path.exists(owned.path()) else None


def claims(file, part=None):
    return owned.previous(file, part)[0]


def cj_doc():
    with open(CJ, encoding="utf-8") as fh:
        return json.load(fh)


def at(c):
    return (c["kind"], tuple(c["at"]), c["owner"])


# ------------------------------------------------------------------------------------------- C7
drop_registry()
pa, pb = project(), project()
ka, kb = mcp.project_key(pa), mcp.project_key(pb)
line, errs = run_cj(APPLY, (prof(pa, "toy-a"), ["srv"]), (prof(pb, "toy-b"), ["srv", "srv2"]))
check("control: the run wrote ~/.claude.json with the resolved token", FAKE_TOKEN in open(CJ, encoding="utf-8").read()
      and not errs, (line, errs))
got_a, got_b = claims(CJ, "mcp:" + ka), claims(CJ, "mcp:" + kb)
check("C7: the server is claimed for project A",
      [at(c) for c in got_a] == [("key", ("projects", ka, "mcpServers", "srv"), "toy-a")], got_a)
check("C7: two projects' claims coexist in the record",
      [at(c) for c in got_b] == [("key", ("projects", kb, "mcpServers", "srv"), "toy-b"),
                                 ("key", ("projects", kb, "mcpServers", "srv2"), "toy-b")]
      and len(claims(CJ)) == 3, claims(CJ))
check("C7: the claim's sum is the hash of the definition as written (token resolved)",
      got_a and got_a[0]["sum"] == owned.digest(cj_doc()["projects"][ka]["mcpServers"]["srv"]), got_a)
check("C7: the record never holds the token", FAKE_TOKEN not in raw() and "9c1d" not in raw(), "token in owned.json")

before, stamp = raw(), mtime()
time.sleep(0.05)  # the file system's clock is coarse: a rewrite within a tick would keep the mtime
line, _ = run_cj(APPLY, (prof(pa, "toy-a"), ["srv"]), (prof(pb, "toy-b"), ["srv", "srv2"]))
check("control: a second run is already current", "already current" in line, line)
check("C7: a second apply that changes nothing leaves the record's bytes and mtime",
      raw() != "" and raw() == before and mtime() == stamp, "rewritten")

drop_registry()  # the record was lost; ~/.claude.json already holds everything (the "already current" path)
line, _ = run_cj(DRY, (prof(pa, "toy-a"), ["srv"]))
check("C7: a dry-run over a file that is already current records nothing", "already current" in line and not os.path.exists(owned.path()),
      (line, raw()))
line, _ = run_cj(APPLY, (prof(pa, "toy-a"), ["srv"]), (prof(pb, "toy-b"), ["srv", "srv2"]))
check("C7: an apply over a file that is already current records the claims again", "already current" in line and len(claims(CJ)) == 3,
      (line, claims(CJ)))

line, _ = run_cj(APPLY, (prof(pa, "toy-a"), ["srv"]))  # a scoped run: only A
check("C7: a run over project A alone leaves B's claims", len(claims(CJ, "mcp:" + kb)) == 2 and len(claims(CJ, "mcp:" + ka)) == 1,
      claims(CJ))

line, _ = run_cj(APPLY, (prof(pa, "toy-a"), ["srv"]), (prof(pb, "toy-b"), ["srv2"]))
check("C7: a server taken out of B's project loses its claim, A's and B's other claim stay",
      sorted(tuple(c["at"])[3] for c in claims(CJ, "mcp:" + kb)) == ["srv2"] and len(claims(CJ, "mcp:" + ka)) == 1,
      claims(CJ))

drop_registry()
pc = project()
kc = mcp.project_key(pc)
line, _ = run_cj(DRY, (prof(pc, "toy-c"), ["srv"]))
check("C7: a dry-run says it would write", "would write" in line, line)
check("C7: a dry-run records nothing", not os.path.exists(owned.path()), raw())

# A secret that does not resolve leaves the project's servers as they were: its claims are not touched.
drop_registry()
pd = project()
kd = mcp.project_key(pd)
run_cj(APPLY, (prof(pd, "toy-d"), ["srv"]))
saved = dict(SECRETS)
SECRETS.clear()
line, errs = run_cj(APPLY, (prof(pd, "toy-d"), ["srv"]))
SECRETS.update(saved)
check("C7: a project whose secret does not resolve keeps its claims", errs and len(claims(CJ, "mcp:" + kd)) == 1, (errs, claims(CJ)))

# ---------------------------------------------------------------------------------- a project reached through a link
# Claude Code files a project's servers under its real path, also when the session starts in the link (measured with 2.1.354), so
# the key plasma writes is the real one. What an earlier sync wrote under the link's key holds resolved secrets and goes: only what
# the ownership record proves is plasma's and unchanged. Red before: "linked: the servers are under the real path -- ['<link>']".
def link_to(target, link=None):
    link = link or project() + "-link"
    if os.name == "nt":  # a junction needs no Developer Mode
        import _winapi
        _winapi.CreateJunction(target, link)
    else:
        os.symlink(target, link)
    return link


def seed_link_key(link, servers, claimed, owner="toy-l", **entry):
    """~/.claude.json with `servers` under the link's key, `claimed` of them recorded as written for `owner`, as a sync before the real key left them."""
    k = link.replace("\\", "/")
    lib.write_json(CJ, {"projects": {k: dict(entry, mcpServers=servers)}})
    owned.record(CJ, [owned.claim("key", ["projects", k, "mcpServers", s], servers[s], owner) for s in claimed], True, part="mcp:" + k)
    return k


TOKEN_SRV = {"command": "x", "env": {"T": FAKE_TOKEN}}
drop_registry()
real = project()
link = link_to(real)
kr, kl = real.replace("\\", "/"), link.replace("\\", "/")
if os.path.exists(CJ):
    os.remove(CJ)
run_cj(APPLY, (prof(link, "toy-l"), ["srv"]))
doc = cj_doc()["projects"]
check("linked: the servers are under the real path", "srv" in doc.get(kr, {}).get("mcpServers", {}) and kl not in doc, sorted(doc))
check("linked: and claimed there", len(claims(CJ, "mcp:" + kr)) == 1 and not claims(CJ, "mcp:" + kl), claims(CJ))

drop_registry()
seed_link_key(link, {"srv": TOKEN_SRV}, ["srv"])
run_cj(DRY, (prof(link, "toy-l"), ["srv2"]))
check("linked: a dry-run leaves the link's key", FAKE_TOKEN in json.dumps(cj_doc()["projects"].get(kl)) and claims(CJ, "mcp:" + kl), cj_doc())
run_cj(APPLY, (prof(link, "toy-l"), ["srv2"]))
check("linked: what plasma wrote under the link's key is gone, the entry and its claims with it",
      kl not in cj_doc()["projects"] and claims(CJ, "mcp:" + kl) == [], (sorted(cj_doc()["projects"]), claims(CJ)))

drop_registry()
mine, edited = {"command": "mine"}, {"command": "edited"}
seed_link_key(link, {"srv": TOKEN_SRV, "srv2": {"command": "y"}, "mine": mine}, ["srv", "srv2"], hasTrustDialogAccepted=True)
doc = cj_doc()
doc["projects"][kl]["mcpServers"]["srv2"] = edited
lib.write_json(CJ, doc)
run_cj(APPLY, (prof(link, "toy-l"), ["srv"]))
check("linked: a server of the user's, an edited one and Claude Code's own keys stay under the link's key",
      cj_doc()["projects"].get(kl) == {"mcpServers": {"srv2": edited, "mine": mine}, "hasTrustDialogAccepted": True}, cj_doc()["projects"].get(kl))
drop_registry()
seed_link_key(link, {"srv": TOKEN_SRV}, [])
run_cj(APPLY, (prof(link, "toy-l"), ["srv"]))
check("linked: with no record that plasma wrote it, nothing is taken out", "srv" in cj_doc()["projects"][kl]["mcpServers"], cj_doc()["projects"].get(kl))
# Red with every claim under the key taken, whoever owns it: "linked: what plasma wrote there for another project stays, on record -- (None, [])".
drop_registry()
seed_link_key(link, {"srv": TOKEN_SRV}, ["srv"], owner="toy-o")
run_cj(APPLY, (prof(link, "toy-l"), ["srv"]))
check("linked: what plasma wrote there for another project stays, on record",
      cj_doc()["projects"].get(kl) == {"mcpServers": {"srv": TOKEN_SRV}} and [c["owner"] for c in claims(CJ, "mcp:" + kl)] == ["toy-o"],
      (cj_doc()["projects"].get(kl), claims(CJ, "mcp:" + kl)))
# An earlier plasma recorded the owner "" for a project file without a `project` field: under the link's own path (and on Windows its
# drive-letter twin) those servers are this project's, under any other key nobody's to take. Red with the owner's name alone asked:
# "linked, older record: its servers go, those under another key stay -- ['<real>', '<real>-elsewhere', '<link>', '<twin>']".
drop_registry()
older = [k for k in (kl, mcp.drive_twin(kl), kr + "-elsewhere") if k]
lib.write_json(CJ, {"projects": {k: {"mcpServers": {"srv": TOKEN_SRV}} for k in older}})
for k in older:
    owned.record(CJ, [owned.claim("key", ["projects", k, "mcpServers", "srv"], TOKEN_SRV, "")], True, part="mcp:" + k)
run_cj(APPLY, (prof(link, "toy-l"), ["srv"]))
check("linked, older record: its servers go, those under another key stay",
      sorted(cj_doc()["projects"]) == [kr, kr + "-elsewhere"] and sorted(c["owner"] for c in claims(CJ)) == ["", "toy-l"], sorted(cj_doc()["projects"]))
# Red with an empty entry taken whoever emptied it: "linked: an empty entry plasma took nothing from stays -- ['<real>']".
drop_registry()
seed_link_key(link, {}, [])
run_cj(APPLY, (prof(link, "toy-l"), ["srv"]))
check("linked: an empty entry plasma took nothing from stays", cj_doc()["projects"].get(kl) == {"mcpServers": {}}, sorted(cj_doc()["projects"]))

# A project whose folder is another one now (its link retargeted, its project_path changed): the record says under which key plasma
# wrote before, and what it wrote there goes by the same rule. Red with only the path as written looked at:
# "moved, link retargeted: what plasma wrote under the old key is gone -- {'mcpServers': {'srv': ...".
def register(name, path):
    """A project file of the toy stack, so that lib.projects() has a project at `path`."""
    lib.write_json(os.path.join(lib.PROJECTS, name + ".claude.json"), {"project": name, "project_path": path})


def moved_world(link):
    """A project synced in one folder that is in another one now: (its path now, the key of the first)."""
    drop_registry()
    if os.path.exists(CJ):
        os.remove(CJ)
    first, second = project(), project()
    path = link_to(first) if link else first
    run_cj(APPLY, (prof(path, "toy-m"), ["srv", "srv2"]))
    if link:
        os.rmdir(path) if os.name == "nt" else os.unlink(path)
        link_to(second, path)
    else:
        path = second
    return path, first.replace("\\", "/")


for what, linked in (("link retargeted", True), ("project_path changed", False)):
    path, was = moved_world(linked)
    run_cj(DRY, (prof(path, "toy-m"), ["srv"]))
    check("moved, %s: a dry-run leaves the old key" % what, FAKE_TOKEN in json.dumps(cj_doc()["projects"].get(was)), cj_doc())
    run_cj(APPLY, (prof(path, "toy-m"), ["srv"]))
    check("moved, %s: what plasma wrote under the old key is gone, its claims with it" % what,
          was not in cj_doc()["projects"] and claims(CJ, "mcp:" + was) == [], cj_doc()["projects"].get(was))
    check("moved, %s: the servers are under the new key" % what, len(claims(CJ)) == 1 and len(cj_doc()["projects"]) == 1, claims(CJ))

# The old key goes once the new one has its servers: with a secret that does not resolve, both stay as they were. Red with the old key
# cleared first: "moved, a secret does not resolve: the old key and its claims stay -- (None, [])".
path, was = moved_world(False)
kept = cj_doc()["projects"][was], claims(CJ, "mcp:" + was)
saved = dict(SECRETS)
SECRETS.clear()
_, errs = run_cj(APPLY, (prof(path, "toy-m"), ["srv"]))
SECRETS.update(saved)
now = cj_doc()["projects"].get(was), claims(CJ, "mcp:" + was)
check("moved, a secret does not resolve: the old key and its claims stay", errs and now == kept, now)
run_cj(APPLY, (prof(path, "toy-m"), ["srv"]))
check("moved: and they go once it does", was not in cj_doc()["projects"] and claims(CJ, "mcp:" + was) == [], cj_doc()["projects"].get(was))

# An old key that is no longer in the file leaves no claim behind (the `owned` row of plasma doctor would warn for ever). Red with only
# the keys of the file looked at: "moved: the claims of an old key that is gone from the file go too -- [{'kind': 'key', ...".
path, was = moved_world(False)
doc = cj_doc()
del doc["projects"][was]
lib.write_json(CJ, doc)
run_cj(APPLY, (prof(path, "toy-m"), ["srv"]))
check("moved: the claims of an old key that is gone from the file go too", claims(CJ, "mcp:" + was) == [], claims(CJ, "mcp:" + was))

path, was = moved_world(False)
doc = cj_doc()
doc["projects"][was]["mcpServers"].update(srv2=edited, mine=mine)
lib.write_json(CJ, doc)
run_cj(APPLY, (prof(path, "toy-m"), ["srv"]))
check("moved: a server of the user's and an edited one stay under the old key", cj_doc()["projects"].get(was) == {"mcpServers": {"srv2": edited, "mine": mine}},
      cj_doc()["projects"].get(was))
check("moved: and a line names them", any(was in l and "mine, srv2" in l for l in said[0].splitlines()), said[0])

# Another project is in the old folder now: its key is that project's, whoever wrote there last. Red with the record's owner alone asked:
# "moved: a key another project resolves to is left -- None".
path, was = moved_world(False)
register("toy-n", was)
run_cj(APPLY, (prof(path, "toy-m"), ["srv"]))
check("moved: a key another project resolves to is left", sorted(cj_doc()["projects"].get(was, {}).get("mcpServers", {})) == ["srv", "srv2"],
      cj_doc()["projects"].get(was))
# Red with the key skipped without a word: "moved: and a line says whose key it is now -- ... claude key: ...".
check("moved: and a line says whose key it is now", any(was in l and "srv, srv2" in l and "another project is there now" in l for l in said[0].splitlines()),
      said[0])
os.remove(os.path.join(lib.PROJECTS, "toy-n.claude.json"))

# On Windows os.readlink raises ValueError, not OSError, for a reparse point that is no link (a cloud-files folder): the walk goes on to
# the parent, here a link. Red with OSError alone caught: "linked: a folder that is another kind of reparse point -- ValueError(...)".
cloud = os.path.join(link, "cloud")
os.makedirs(cloud)
readlink = os.readlink


def cloud_readlink(p, *a, **k):
    if os.path.basename(p) == "cloud":
        raise ValueError("not a symbolic link")
    return readlink(p, *a, **k)


os.readlink = cloud_readlink
try:
    got = mcp.project_key(cloud)
except ValueError as e:
    got = repr(e)
finally:
    os.readlink = readlink
check("linked: a folder that is another kind of reparse point", got == kr + "/cloud", got)

# A project that is not linked keeps its key as written, a Windows folder typed in another case included.
other = real[:-1] + real[-1].swapcase() if os.name == "nt" else real
check("not linked: the key is the path as written", mcp.project_key(other) == other.replace("\\", "/"), mcp.project_key(other))
# So does an 8.3 short name (a mapped or subst drive too): only realpath reads it as another path, and no link is in it.
# Red with every path realpath changes taken for a link's: "not linked: a short name is the key as written -- .../a folder with a long name".
if os.name == "nt":
    import ctypes
    named = os.path.join(TOY, "a folder with a long name")
    os.makedirs(named)
    buf = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(named, buf, 1024)
    if "~" in os.path.basename(buf.value):
        check("not linked: a short name is the key as written", mcp.project_key(buf.value) == buf.value.replace("\\", "/"), mcp.project_key(buf.value))
    else:
        print("NOT RUN, NOT ARMED: the key of an 8.3 short name (this volume makes none)")
from plasma import cli  # noqa: E402
check("linked: plasma metrics reads the transcripts of the real path", cli.transcript_key(link) == cli.transcript_key(real), cli.transcript_key(link))

# ------------------------------------------------------------------------------------------ C10
drop_registry()
pe = project()
run_codex(APPLY, prof(pe, "toy-e"), ["srv"])
cfg = os.path.join(pe, ".codex", "config.toml")
text = open(cfg, encoding="utf-8").read() if os.path.exists(cfg) else ""
got = [c for c in claims(cfg)]
check("control: config.toml holds the resolved token", FAKE_TOKEN in text, text[:100])
check("C10: config.toml is claimed as a file, owner codex, part codex",
      len(got) == 1 and (got[0]["kind"], got[0]["at"], got[0]["owner"], got[0].get("part")) == ("file", [], "codex", "codex"), got)
check("C10: the sum is the hash of the text written", got and got[0]["sum"] == owned.digest(text), got)
check("C10: the record never holds the token", FAKE_TOKEN not in raw(), "token in owned.json")
before, stamp = raw(), mtime()
time.sleep(0.05)  # the file system's clock is coarse: a rewrite within a tick would keep the mtime
run_codex(APPLY, prof(pe, "toy-e"), ["srv"])
check("C10: a second apply (content current) keeps the claim and leaves the record's bytes",
      raw() != "" and raw() == before and mtime() == stamp, "rewritten")
run_codex(APPLY, prof(pe, "toy-e"), ["srv", "srv2"])
text2 = open(cfg, encoding="utf-8").read()
check("C10: a rewrite with another server set re-claims the new text",
      text2 != text and (claims(cfg) or [{}])[0].get("sum") == owned.digest(text2), claims(cfg))

drop_registry()
pf = project()
run_codex(DRY, prof(pf, "toy-f"), ["srv"])
check("C10: a dry-run records nothing", not os.path.exists(owned.path()) and not os.path.exists(os.path.join(pf, ".codex")), raw())

# codex_harness off: plasma takes its tables out, and the claim goes with them
drop_registry()
pg = project()
run_codex(APPLY, prof(pg, "toy-g"), ["srv"])
cfg_g = os.path.join(pg, ".codex", "config.toml")
check("the file is claimed before the switch goes off", len(claims(cfg_g)) == 1, claims(cfg_g))
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {"codex": True, "gsd": False},
               "codex_harness": False}, fh)
lib.settings.cache_clear()
out = io.StringIO()
with contextlib.redirect_stdout(out):
    line = mcp.drop_codex_project_mcp(APPLY, prof(pg, "toy-g"), REGISTRY, [])
check("control: codex_harness off took plasma's tables out", FAKE_TOKEN not in open(cfg_g, encoding="utf-8").read(), line)
check("C10: with codex_harness off the file's claim is gone", claims(cfg_g) == [], claims(cfg_g))
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {"codex": True, "gsd": False},
               "codex_harness": True}, fh)
lib.settings.cache_clear()

# ------------------------------------------------------------------------------------------ C12
# A project with its own .gitignore: the line is added, claimed, and stays claimed.
drop_registry()
ph = project(gitignore="node_modules/\n")
gi = os.path.join(ph, ".gitignore")
run_codex(APPLY, prof(ph, "toy-h"), ["srv"])
check("control: the .codex/ line was added to .gitignore", ".codex/" in open(gi, encoding="utf-8").read().split(), open(gi).read())
got = claims(gi, "codex")
check("C12: the added .codex/ line is claimed on .gitignore",
      [(c["kind"], c["at"], c["owner"]) for c in got] == [("item", ["line", ".codex/"], "codex")], got)
check("C12: the claim is the hash of the line", got and got[0]["sum"] == owned.digest(".codex/"), got)
run_codex(APPLY, prof(ph, "toy-h"), ["srv"])
check("C12: the line stays claimed on a second apply (nothing was added the second time)",
      [c["at"] for c in claims(gi, "codex")] == [["line", ".codex/"]], claims(gi, "codex"))

# The user takes the line out and writes it back by hand: plasma re-adds nothing, claims nothing it did not add.
# (A removed line is re-added by the next run and claimed again; what is checked here is the other order.)
drop_registry()
pi = project(gitignore="node_modules/\n.codex/\n")
gi_i = os.path.join(pi, ".gitignore")
run_codex(APPLY, prof(pi, "toy-i"), ["srv"])
check("C12: a .codex/ line that was already there is not claimed", claims(gi_i) == [], claims(gi_i))
run_codex(APPLY, prof(pi, "toy-i"), ["srv"])
check("C12: nor on a second apply", claims(gi_i) == [], claims(gi_i))

# simplify-5 T2: a claimed line the user rewrites to its slash-less form is no longer the line plasma wrote: the
# claim goes, as the doctor row and uninstall (owned.current's exact line test) already read it. Seen failing on
# ebc4601, whose mcp._holds_line took the slash-less form for the line:
#   FAIL C12: a claimed .codex/ line rewritten as `.codex` loses its claim -- [{'kind': 'item', 'at': ['line', '.codex/'], ...
drop_registry()
pq = project(gitignore="node_modules/\n")
gi_q = os.path.join(pq, ".gitignore")
run_codex(APPLY, prof(pq, "toy-q"), ["srv"])
check("control: the line was claimed before it was rewritten", len(claims(gi_q, "codex")) == 1, raw())
with open(gi_q, "w", encoding="utf-8") as fh:
    fh.write("node_modules/\n.codex\n")
run_codex(APPLY, prof(pq, "toy-q"), ["srv"])
check("C12: a claimed .codex/ line rewritten as `.codex` loses its claim", claims(gi_q, "codex") == [], claims(gi_q, "codex"))

# A line the user already had without the slash is the same line to git, and not claimed either.
drop_registry()
pj = project(gitignore=".codex\n")
run_codex(APPLY, prof(pj, "toy-j"), ["srv"])
check("C12: `.codex` without the slash counts as already there, not claimed", claims(os.path.join(pj, ".gitignore")) == [], raw())

# No .gitignore at all: plasma creates it, and claims the line it put there.
drop_registry()
pk = project()
run_codex(APPLY, prof(pk, "toy-k"), ["srv"])
check("C12: a .gitignore plasma created holds the claimed line", len(claims(os.path.join(pk, ".gitignore"), "codex")) == 1,
      raw())

# A claim of the same part for another line (the .agents/ line, written by another writer) is left as it is,
# and keeps its place in the list.
drop_registry()
pl = project(gitignore=".agents/\n")
gi_l = os.path.join(pl, ".gitignore")
owned.record(gi_l, [owned.claim("item", ["line", ".agents/"], ".agents/", "codex")], True, part="codex")
run_codex(APPLY, prof(pl, "toy-l"), ["srv"])
check("C12: another line's claim of the same part stays, in front of this one",
      [c["at"] for c in claims(gi_l, "codex")] == [["line", ".agents/"], ["line", ".codex/"]], claims(gi_l, "codex"))
run_codex(APPLY, prof(pl, "toy-l"), ["srv"])
check("C12: and after a second apply", [c["at"] for c in claims(gi_l, "codex")] == [["line", ".agents/"], ["line", ".codex/"]],
      claims(gi_l, "codex"))

# A claimed line that is gone and that plasma did not add this time loses its claim: a repo-owned project, its
# line in info/exclude claimed, then the user empties the exclude file and the repo's own .gitignore covers it.
drop_registry()
pm = project(gitignore="x/\n")
ex_m = os.path.join(pm, ".git", "info", "exclude")
run_codex(APPLY, prof(pm, "toy-m", writes_tracked_files=False), ["srv"])
check("the line was claimed on info/exclude first", len(claims(ex_m, "codex")) == 1, raw())
with open(ex_m, "w", encoding="utf-8") as fh:
    fh.write("")
with open(os.path.join(pm, ".gitignore"), "w", encoding="utf-8") as fh:
    fh.write(".codex/\n")
run_codex(APPLY, prof(pm, "toy-m", writes_tracked_files=False), ["srv"])
check("C12: a claimed line that is gone and not re-added (the repo's rule covers it) loses its claim",
      claims(ex_m, "codex") == [], (claims(ex_m, "codex"), open(ex_m).read()))

# Dry-run: the would-add line is not claimed.
drop_registry()
pn = project(gitignore="x/\n")
run_codex(DRY, prof(pn, "toy-n"), ["srv"])
check("C12: a dry-run claims nothing", not os.path.exists(owned.path()), raw())

# A repo-owned project (writes_tracked_files false): the line goes to .git/info/exclude, with the path prefix.
drop_registry()
po = project(gitignore="keep/\n")
run_codex(APPLY, prof(po, "toy-o", writes_tracked_files=False), ["srv"])
exclude = os.path.join(po, ".git", "info", "exclude")
got = claims(exclude, "codex")
check("control: the line is in info/exclude, .gitignore untouched",
      "/.codex/" in open(exclude, encoding="utf-8").read().split() and open(os.path.join(po, ".gitignore")).read() == "keep/\n", "")
check("C12: a repo-owned project's added line is claimed on info/exclude as the line written there",
      [(c["kind"], c["at"], c["owner"]) for c in got] == [("item", ["line", "/.codex/"], "codex")], got)
run_codex(APPLY, prof(po, "toy-o", writes_tracked_files=False), ["srv"])
check("C12: and stays claimed on a second apply", [c["at"] for c in claims(exclude, "codex")] == [["line", "/.codex/"]],
      claims(exclude, "codex"))
check("C12: the repo's .gitignore is never claimed", claims(os.path.join(po, ".gitignore")) == [], raw())

# A repo-owned project whose own .gitignore already ignores .codex/: nothing is added, nothing claimed.
drop_registry()
pp = project(gitignore=".codex/\n")
run_codex(APPLY, prof(pp, "toy-p", writes_tracked_files=False), ["srv"])
check("C12: a repo-owned project that already ignores .codex/ claims no line",
      claims(os.path.join(pp, ".git", "info", "exclude")) == [] and claims(os.path.join(pp, ".gitignore")) == [], raw())

check("the record never held the token anywhere in this run", FAKE_TOKEN not in raw(), "token in owned.json")
print("%d checks, %d failed" % (n_checks[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
