#!/usr/bin/env python3
"""`fwx state`: the subcommands of lib/fwx/commands/state.py, end to end through `bin/fwx` in toy repos, each with
CLAUDE_CODE_SESSION_ID in the environment (an empty one where a test needs no session: the real one of the machine
running the test must not leak in).

Exit codes the plan fixes: 0 done, 1 refused or unresolved, 2 cannot run (outside a git repository, wrong usage).

Seen red before the command existed (bin/fwx has no `state`; 291 checks, 189 failed; the usage-error checks passed
anyway, because an unknown command also exits 2; first FAIL lines):
  FAIL: bin/fwx help lists `state`: usage: fwx <command> [args] ... commands: budget, model, stage, statusline, test
  FAIL: new-phase from a linked worktree: exit code: got 2, want 0
  FAIL: new-phase from a worktree: the folder is in the main checkout

Controls, each seen red on lib/fwx/commands/state.py changed in one place (the file put back after each; first FAIL lines):
  - a StateError exits 0 (the plan's wiring control; 22 failed):
      FAIL: new-phase: a bad slug: exit code: got 0, want 1
      FAIL: cancel after the pre-mortem: exit code: got 0, want 1
  - resolve does not bind the session (3 failed):
      FAIL: resolve binds the session to the only open phase: got None, want {'subproject': None, 'phase_dir': '.fwx/milestones/v1/phases/01-a'}
  - resolve names no candidates (2 failed):
      FAIL: resolve, two open phases: the message names both: fwx state: no phase is bound to this session and 2 are open: ? (...)
  - resolve exits 0 when it cannot resolve (3 failed):
      FAIL: resolve, no phase bound, two open phases: exit code: got 0, want 1
  - cancel handed the parent folder (the CLI's wiring; the deletion itself is state.py's, seen red in test_state.py; 4 failed):
      FAIL: cancel: exit code: got 1, want 0
      FAIL: cancel: its folder is gone
  - `use PHASE_DIR` does not take the subproject from the path (2 failed):
      FAIL: use PHASE_DIR of a subproject: the session file: got {'subproject': None, ...}, want {'subproject': 'web', ...}
  - ConfigError not caught (18 failed):
      FAIL: outside a repository: resolve: exit code: got 1, want 2
      FAIL: outside a repository: resolve: no traceback: ... config.py", line 82, in main_checkout
  - a usage error exits 1 (9 failed):
      FAIL: usage: no subcommand: exit code: got 1, want 2
  - new-milestone without the missing-`.fwx` guard (3 failed):
      FAIL: new-milestone with no .fwx: refused, nothing made: exit code: got 0, want 1
  - list marks every phase open (1 failed):
      FAIL: list --json: a closed phase and its stage: got ('01-login', 'closed', True), want ('01-login', 'closed', False)
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import layout, state  # noqa: E402

for k in helpers.SESSION_VARS:
    os.environ.pop(k, None)
s = helpers.Suite()
NOSESSION = {k: "" for k in helpers.SESSION_VARS}


_INPROC = helpers.inproc_runner(helpers.ROOT)


def st(cwd, *args, session="sess-1", env=None, via_cli=False):
    e = dict(NOSESSION, CLAUDE_CODE_SESSION_ID=session) if session else dict(NOSESSION)
    e.update(env or {})
    return helpers.fwx(cwd, *args, env=e) if via_cli else _INPROC(cwd, *args, env=e)


def clean(label, r, code, out=None):
    """The exit code; a refusal or a failure to run is one line on stderr and no traceback."""
    s.eq("%s: exit code" % label, r.returncode, code)
    s.ok("%s: no traceback" % label, "Traceback" not in r.stderr, r.stderr[-300:])
    if code:
        s.ok("%s: one line on stderr" % label, len(r.stderr.strip().splitlines()) == 1, repr(r.stderr[-300:]))
    if out is not None:
        s.eq("%s: stdout" % label, r.stdout.strip(), out)
    return r.returncode == code


def read(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def session_file(repo, sid):
    p = os.path.join(repo, ".git", "fwx", "sessions", sid + ".json")
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


def js(text):
    try:
        got = json.loads(text)
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def audit(folder, kind, detail, sha, rc=""):
    """A row through the one writer; a folder the command under test failed to make is a failed check, not a crash."""
    try:
        state.append_audit(folder, kind, detail, rc=rc, sha=sha)
    except state.StateError as e:
        s.ok("setup: audit row in %s" % os.path.basename(folder), False, str(e))


def ls(d):
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def tree(root):
    """Every path under root (files and folders), relative; to tell what a command wrote and what it left."""
    found = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        found += [os.path.relpath(os.path.join(d, n), root) for n in dirs + files]
    return sorted(found)


# ---- bin/fwx lists it, and misuse exits 2 --------------------------------------------------------------------------
r = helpers.fwx(helpers.ROOT, "help")
s.ok("bin/fwx help lists `fwx phase new`", re.search(r"^\s+fwx phase new\s+\S", r.stdout, re.M) is not None, r.stdout)

repo = helpers.toy_repo()
for label, args in (("no verb", ["phase"]), ("an unknown verb", ["phase", "frobnicate"]), ("phase new without a slug", ["phase", "new"]),
                    ("an unknown flag", ["session", "--nope"]),
                    ("session attach with nothing", ["session", "attach"]),
                    ("session attach with a phase and --root", ["session", "attach", "x", "--root"])):
    clean("usage: %s" % label, st(repo, *args), 2)
s.eq("usage errors write nothing", tree(repo), ["README"])

# ---- new-phase: from a worktree, in the main checkout, binds the session ---------------------------------------------
main = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
wt = helpers.add_worktree(main, "feat")
before_wt = tree(wt)
r = st(wt, "phase", "new", "alpha", session="sess-a", via_cli=True)
phase1 = os.path.join(main, ".fwx", "milestones", "v1", "phases", "01-alpha")
clean("new-phase from a linked worktree", r, 0, phase1)
s.ok("new-phase from a worktree: the folder is in the main checkout", os.path.isdir(phase1))
s.eq("new-phase from a worktree: nothing in the worktree", tree(wt), before_wt)
# The project and milestone files are lowercase. Seen red while the code wrote `PROJECT.md` and `MILESTONE.md`:
#   FAIL: new-phase: project.md and the milestone are made   (likewise new-milestone, cancel and the 6 parallel ones)
s.ok("new-phase: project.md and the milestone are made", os.path.exists(os.path.join(main, ".fwx", "project.md"))
     and os.path.exists(os.path.join(main, ".fwx", "milestones", "v1", "milestone.md")))
# the decisions are a section of context.md, so a new phase has no decisions.tsv. Seen red on master:
#   FAIL: new-phase: the phase folder holds context.md and audit.tsv: got ['audit.tsv', 'context.md', 'decisions.tsv'], want ['audit.tsv', 'context.md']
s.eq("new-phase: the phase folder holds context.md and audit.tsv",
     ls(phase1), ["audit.tsv", "context.md"])
# no base-context file is built with the phase any more. Seen red while it was built (the folder held the phase's file):
#   FAIL: new-phase builds no context-base file: got ['fwx__milestones__v1__phases__01-alpha.md'], want []
base_dir = os.path.join(main, ".git", "fwx", "context-base")
s.eq("new-phase builds no context-base file", sorted(os.listdir(base_dir)) if os.path.isdir(base_dir) else [], [])

s.eq("new-phase: binds the session", session_file(main, "sess-a"), {"subproject": None, "phase_dir": ".fwx/milestones/v1/phases/01-alpha"})
s.eq("new-phase: the session file is in the main checkout's git dir, not the worktree's",
     os.path.exists(os.path.join(main, ".git", "fwx", "sessions", "sess-a.json")), True)

clean("new-phase: a second phase takes the next number", st(main, "phase", "new", "beta", session="sess-a"), 0,
      os.path.join(main, ".fwx", "milestones", "v1", "phases", "02-beta"))
s.eq("new-phase: --session binds that id, not the environment's",
     (st(main, "phase", "new", "gamma", "--session", "sess-g", session="sess-a").returncode, (session_file(main, "sess-g") or {}).get("phase_dir")),
     (0, ".fwx/milestones/v1/phases/03-gamma"))
before = tree(main)
clean("new-phase: a bad slug", st(main, "phase", "new", "Bad Slug"), 1)
s.eq("new-phase: a bad slug writes nothing", tree(main), before)
clean("new-phase: a milestone that does not exist", st(main, "phase", "new", "delta", "--milestone", "v9"), 1)
s.eq("new-phase: a missing milestone writes nothing", tree(main), before)
r = st(main, "phase", "new", "delta", session="")
clean("new-phase: with no session id it still makes the phase", r, 0)
s.ok("new-phase: with no session id, no session file is written", not os.path.exists(os.path.join(main, ".git", "fwx", "sessions", ".json")))

# ---- decision: gone ------------------------------------------------------------------------------------------------
# `fwx decision new` is no command (the decisions are lines of `## Decisions` in context.md): exit 2, one line saying where they go, nothing written.
clean("use PHASE_DIR (the refusals below must write nothing in 01-alpha)", st(main, "session", "attach", phase1, session="sess-a"), 0)
before_tree = tree(main)
for args in (["decision", "new", "--decision", "use TSV", "--why", "greppable", "--support", "chosen"], ["decision", "new", "--adr", "--decision", "x"]):
    r = st(main, *args, session="sess-a")
    clean("decision (gone): %s" % " ".join(args[:2] + args[2:3]), r, 2)
    s.ok("decision (gone): one line naming context.md and .fwx/adr/", len(r.stderr.strip().splitlines()) == 1 and "## Decisions" in r.stderr
         and "context.md" in r.stderr and ".fwx/adr/" in r.stderr, r.stderr)
s.eq("decision (gone): nothing was written", tree(main), before_tree)

# ---- resolve --------------------------------------------------------------------------------------------------------
rv = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
st(rv, "phase", "new", "a", session="s-a")
st(rv, "phase", "new", "b", session="s-a")
pa = os.path.join(rv, ".fwx", "milestones", "v1", "phases", "01-a")
pb = os.path.join(rv, ".fwx", "milestones", "v1", "phases", "02-b")
r = st(rv, "session", session="sess-new")
clean("resolve, no phase bound, two open phases", r, 1)
s.ok("resolve, two open phases: the message names both", "01-a" in r.stderr and "02-b" in r.stderr, r.stderr)
s.ok("resolve, two open phases: the session is not bound", session_file(rv, "sess-new") is None)
r = st(rv, "session", "--json", session="sess-new")
s.eq("resolve --json, two open phases: exit code", r.returncode, 1)
got = js(r.stdout)
s.eq("resolve --json, two open phases: the candidates are listed and the phase is null",
     (got.get("phase_dir"), [os.path.basename(c) for c in got.get("candidates", [])]), (None, ["01-a", "02-b"]))

audit(pb, "stage", "closed", sha="a" * 40)
r = st(rv, "session", "--json", session="sess-new")
clean("resolve with one open phase left (the other closed)", r, 0)
got = js(r.stdout)
s.eq("resolve --json: phase_dir, subproject, milestone", (got.get("phase_dir"), got.get("subproject"), got.get("milestone")),
     (pa, None, "v1"))
s.ok("resolve --json: the keys of state.resolve",
     {"main_checkout", "plan_root", "has_subprojects", "subproject", "milestone", "phase_dir", "subphases", "candidates", "paths"} <= set(got),
     str(sorted(got)))
s.eq("resolve --json: paths are absolute strings", got.get("paths", {}).get("audit"), os.path.join(pa, "audit.tsv"))
s.eq("resolve binds the session to the only open phase", session_file(rv, "sess-new"),
     {"subproject": None, "phase_dir": ".fwx/milestones/v1/phases/01-a"})
r = st(rv, "session", session="sess-new")
clean("resolve (plain)", r, 0)
s.ok("resolve (plain): prints the phase folder", pa in r.stdout, r.stdout)
r = st(rv, "session", "--session", "sess-flag", session="")
clean("resolve --session ID with no environment session", r, 0)
s.eq("resolve --session ID binds that id", (session_file(rv, "sess-flag") or {}).get("phase_dir"), ".fwx/milestones/v1/phases/01-a")
r = st(rv, "session", session="")
clean("resolve with no session id at all and one open phase", r, 0)
s.ok("resolve with no session id: prints the phase", pa in r.stdout, r.stdout)

# a bound session is not rebound to whatever else is open
audit(pb, "stage", "discuss", sha="a" * 40)
bound_before = session_file(rv, "sess-new")
r = st(rv, "session", "--json", session="sess-new")
s.eq("resolve with a bound session returns the bound phase", js(r.stdout).get("phase_dir"), pa)
s.eq("resolve with a bound session leaves the file alone", session_file(rv, "sess-new"), bound_before)

empty = helpers.toy_repo()
r = st(empty, "session")
clean("resolve with no .fwx", r, 1)
s.eq("resolve with no .fwx creates nothing", tree(empty), ["README"])

# ---- use ------------------------------------------------------------------------------------------------------------
clean("use PHASE_DIR", st(main, "session", "attach", phase1, session="sess-u"), 0)
s.eq("use PHASE_DIR binds", session_file(main, "sess-u"), {"subproject": None, "phase_dir": ".fwx/milestones/v1/phases/01-alpha"})
clean("use --subproject", st(main, "session", "attach", "--subproject", "web", session="sess-u"), 0)
s.eq("use --subproject binds the subproject and no phase", session_file(main, "sess-u"), {"subproject": "web", "phase_dir": None})
clean("use --root", st(main, "session", "attach", "--root", session="sess-u"), 0)
s.eq("use --root binds the root and no phase", session_file(main, "sess-u"), {"subproject": None, "phase_dir": None})
clean("use --root with --session", st(main, "session", "attach", "--subproject", "api", "--session", "sess-v", session=""), 0)
s.eq("use --session ID", session_file(main, "sess-v"), {"subproject": "api", "phase_dir": None})
clean("use with no session id", st(main, "session", "attach", "--root", session=""), 1)
fixed = session_file(main, "sess-u")
clean("use a phase that does not exist", st(main, "session", "attach", os.path.join(main, ".fwx", "milestones", "v1", "phases", "09-no"), session="sess-u"), 1)
clean("use a folder outside .fwx", st(main, "session", "attach", main, session="sess-u"), 1)
clean("use a bad subproject name", st(main, "session", "attach", "--subproject", "../x", session="sess-u"), 1)
s.eq("use: the refusals leave the session as it was", session_file(main, "sess-u"), fixed)

# ---- subprojects: new-phase keeps the bound one, `use --root` leaves it -----------------------------------------------
sub = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
clean("new-phase --subproject creates the subproject's own tree",
      st(sub, "phase", "new", "login", "--subproject", "web", session="s-web"), 0,
      os.path.join(sub, ".fwx", "subprojects", "web", "milestones", "v1", "phases", "01-login"))
s.eq("new-phase --subproject binds subproject and phase", session_file(sub, "s-web"),
     {"subproject": "web", "phase_dir": ".fwx/subprojects/web/milestones/v1/phases/01-login"})
clean("new-phase with no flag keeps the bound subproject", st(sub, "phase", "new", "logout", session="s-web"), 0,
      os.path.join(sub, ".fwx", "subprojects", "web", "milestones", "v1", "phases", "02-logout"))
clean("use --root, then new-phase, lands in the root", st(sub, "session", "attach", "--root", session="s-web"), 0)
clean("new-phase after use --root", st(sub, "phase", "new", "top", session="s-web"), 0,
      os.path.join(sub, ".fwx", "milestones", "v1", "phases", "01-top"))
sphase = os.path.join(sub, ".fwx", "subprojects", "web", "milestones", "v1", "phases", "01-login")
clean("use PHASE_DIR of a subproject binds the subproject too", st(sub, "session", "attach", sphase, session="s-u2"), 0)
s.eq("use PHASE_DIR of a subproject: the session file", session_file(sub, "s-u2"),
     {"subproject": "web", "phase_dir": ".fwx/subprojects/web/milestones/v1/phases/01-login"})

# ---- list -----------------------------------------------------------------------------------------------------------
r = st(sub, "phase", "list", "--json")
clean("list --json", r, 0)
got = js(r.stdout)
s.eq("list --json: the root's phases", [(m["name"], [(p["name"], p["stage"], p["open"]) for p in m["phases"]]) for m in got.get("milestones", [])],
     [("v1", [("01-top", None, True)])])
s.eq("list --json: the subprojects and the scope", (got.get("subprojects"), got.get("subproject")), (["web"], None))
r = st(sub, "phase", "list", "--json", "--subproject", "web")
got = js(r.stdout)
s.eq("list --json --subproject: its phases", [(p["name"], p["open"]) for m in got.get("milestones", []) for p in m["phases"]],
     [("01-login", True), ("02-logout", True)])
audit(sphase, "stage", "closed", sha="b" * 40)
real = st(sub, "subphase", "new", sphase, "part", session="s-u2")
got = js(st(sub, "phase", "list", "--json", "--subproject", "web").stdout)
first = (got.get("milestones") or [{"phases": [{}]}])[0]["phases"][0]
s.eq("list --json: a closed phase and its stage", (first.get("name"), first.get("stage"), first.get("open")), ("01-login", "closed", False))
s.eq("list --json: subphases by name", first.get("subphases"), ["01.1-part"])
r = st(sub, "phase", "list", "--subproject", "web")
clean("list (plain)", r, 0)
s.ok("list (plain): one line per phase with its stage",
     any("01-login" in l and "closed" in l for l in r.stdout.splitlines()) and any("02-logout" in l for l in r.stdout.splitlines()), r.stdout)
clean("list with no .fwx", st(empty, "phase", "list"), 0)
s.eq("list --json with no .fwx: no milestones", js(st(empty, "phase", "list", "--json").stdout).get("milestones"), [])
s.eq("list --json with no .fwx creates nothing", tree(empty), ["README"])
clean("list --subproject with a bad name", st(sub, "phase", "list", "--subproject", "a/b"), 1)

# ---- new-subphase, new-milestone ------------------------------------------------------------------------------------
clean("new-subphase", real, 0, os.path.join(sphase, "01.1-part"))
s.eq("new-subphase: folder content", ls(os.path.join(sphase, "01.1-part")), ["audit.tsv", "plan.md"])
clean("new-subphase: the next M", st(sub, "subphase", "new", sphase, "next"), 0, os.path.join(sphase, "01.2-next"))
clean("new-subphase on a folder that is not a phase", st(sub, "subphase", "new", sub, "x"), 1)
clean("new-subphase with a bad slug", st(sub, "subphase", "new", sphase, "No Good"), 1)
clean("new-milestone (the next number)", st(sub, "milestone", "new"), 0, os.path.join(sub, ".fwx", "milestones", "v2"))
s.ok("new-milestone: milestone.md", os.path.exists(os.path.join(sub, ".fwx", "milestones", "v2", "milestone.md")))
clean("new-milestone vN", st(sub, "milestone", "new", "v5", "--subproject", "web"), 0, os.path.join(sub, ".fwx", "subprojects", "web", "milestones", "v5"))
clean("new-milestone that exists", st(sub, "milestone", "new", "v5", "--subproject", "web"), 1)
clean("new-milestone with a bad name", st(sub, "milestone", "new", "x1"), 1)
clean("new-phase now lands in the highest milestone", st(sub, "phase", "new", "m2", session="s-w2"), 0,
      os.path.join(sub, ".fwx", "milestones", "v2", "phases", "01-m2"))
bare = helpers.toy_repo()
clean("new-milestone with no .fwx: refused, nothing made", st(bare, "milestone", "new"), 1)
s.eq("new-milestone with no .fwx writes nothing", tree(bare), ["README"])

# ---- cancel ---------------------------------------------------------------------------------------------------------
c = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
st(c, "phase", "new", "one", session="s-c")
st(c, "phase", "new", "two", session="s-c")
one = os.path.join(c, ".fwx", "milestones", "v1", "phases", "01-one")
two = os.path.join(c, ".fwx", "milestones", "v1", "phases", "02-two")
two_before = tree(two)
st(c, "session", "attach", one, session="s-other")
clean("cancel", st(c, "phase", "remove", one), 0)
s.ok("cancel: its folder is gone", not os.path.exists(one))
s.eq("cancel: the neighbour is intact", tree(two), two_before)
s.ok("cancel: project.md and the milestone stay", os.path.exists(os.path.join(c, ".fwx", "project.md"))
     and os.path.exists(os.path.join(c, ".fwx", "milestones", "v1", "milestone.md")))
s.eq("cancel: the session that pointed at it is unbound", session_file(c, "s-other"), {"subproject": None, "phase_dir": None})
s.eq("cancel: the other session keeps its phase", session_file(c, "s-c"), {"subproject": None, "phase_dir": ".fwx/milestones/v1/phases/02-two"})
helpers.write(two, "premortem.md", "x\n")
two_before = tree(two)
r = st(c, "phase", "remove", two)
clean("cancel after the pre-mortem", r, 1)
s.ok("cancel after the pre-mortem: names the file", "premortem.md" in r.stderr, r.stderr)
s.eq("cancel after the pre-mortem: nothing deleted", tree(two), two_before)
for label, target in (("the milestones folder", os.path.join(c, ".fwx", "milestones")), (".fwx itself", os.path.join(c, ".fwx")),
                      ("the repository", c), ("a phase that is not there", one)):
    clean("cancel %s" % label, st(c, "phase", "remove", target), 1)
s.ok("cancel of a wrong target deleted nothing", os.path.isdir(os.path.join(c, ".fwx", "milestones")) and os.path.exists(os.path.join(c, "README")))
clean("cancel without an argument", st(c, "phase", "remove"), 2)

# ---- a heal folder is no phase ----------------------------------------------------------------------------------------
# `.fwx/milestones/vN/heal/NN-slug/` (plan.md, status.md, research/: lib/fwx/layout.py) sits beside `phases/`, and every walker of the
# state layer reads `phases/` only. With such folders in a milestone the phase list, the session, the numbering of new phases and the layout
# check give what they give without them, and `phase remove`, `session attach` and `subphase new` refuse a heal folder. This HELD on
# master, so there was no red first. The control, seen red (3 FAIL lines): `state.phases` also taking the `NN-slug` folders of `heal/`:
#   FAIL: a milestone with heal folders: phase list, plain list and session are what they were without them: got [('--json', 0, '{ ...
#   FAIL: a milestone holding only heal work lists no phase: got [('v1', [{'name': '01-batch-review', 'dir': '<repo>/.fwx/milestones/v1/heal/01-batch-review', ...
#   FAIL: session in it: no phase and no candidate, exit 1: got (0, '<repo>/.fwx/milestones/v1/heal/01-batch-review', ['<repo>/...'], 'v1'), want (1, None, [], 'v1')
mt = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
st(mt, "phase", "new", "alpha", session="s-m")
st(mt, "phase", "new", "beta", session="s-m")
mphases = os.path.join(mt, ".fwx", "milestones", "v1", "phases")
audit(os.path.join(mphases, "02-beta"), "stage", "closed", sha="c" * 40)
st(mt, "session", "attach", os.path.join(mphases, "01-alpha"), session="s-m")


def walked(repo, session):
    return [(a[-1], r.returncode, r.stdout, r.stderr) for a in (["phase", "list", "--json"], ["phase", "list"], ["session", "--json"])
            for r in [st(repo, *a, session=session)]]


plain = walked(mt, "s-m")
s.ok("the walk read the two phases and the bound session", '"01-alpha"' in plain[0][2] and '"02-beta"' in plain[0][2]
     and "01-alpha" in plain[1][2] and '"phase_dir"' in plain[2][2] and plain[2][1] == 0, repr(plain))
mroot = os.path.join(mt, ".fwx", "milestones", "v1", "heal")
for slug in ("01-batch-review", "07-dep-sweep"):
    for f in ("plan.md", "status.md", "research/audit.md"):
        helpers.write(mroot, "%s/%s" % (slug, f), "x\n")
s.eq("a milestone with heal folders: phase list, plain list and session are what they were without them", walked(mt, "s-m"), plain)
lines, looked = layout.check(os.path.join(mt, ".fwx"), [os.path.relpath(os.path.join(d, n), os.path.join(mt, ".fwx"))
                                                        for d, _, ns in os.walk(os.path.join(mt, ".fwx")) for n in ns])
s.eq("the layout check passes that whole tree, the heal folders in it", lines, [])
s.ok("the layout check looked at the phases' files and the six heal files", looked >= 12, "looked at %d" % looked)

mtree, msess = tree(mt), session_file(mt, "s-m")
for label, args in (("phase remove", ["phase", "remove"]), ("session attach", ["session", "attach"]), ("subphase new", ["subphase", "new"])):
    extra = ["x"] if label == "subphase new" else []
    r = st(mt, *(args + [os.path.join(mroot, "01-batch-review")] + extra), session="s-m")
    clean("%s of a heal folder" % label, r, 1)
    s.ok("%s of a heal folder: says it is no phase folder" % label, "is not a phase folder" in r.stderr, r.stderr)
s.eq("the refusals leave every file as it was", tree(mt), mtree)
s.eq("the refusals leave the session as it was", session_file(mt, "s-m"), msess)
clean("new-phase numbers past the phases, not the heal folders (07-dep-sweep is there)", st(mt, "phase", "new", "gamma", session="s-m2"), 0,
      os.path.join(mphases, "03-gamma"))

# a milestone that holds only heal work has no phase, and the first phase made in it is 01
mo = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
helpers.write(mo, ".fwx/milestones/v1/heal/01-batch-review/plan.md", "x\n")
got = js(st(mo, "phase", "list", "--json").stdout)
s.eq("a milestone holding only heal work lists no phase", [(m["name"], m["phases"]) for m in got.get("milestones", [])], [("v1", [])])
r = st(mo, "session", "--json", session="s-o")
got = js(r.stdout)
s.eq("session in it: no phase and no candidate, exit 1", (r.returncode, got.get("phase_dir"), got.get("candidates"), got.get("milestone")), (1, None, [], "v1"))
clean("new-phase in it", st(mo, "phase", "new", "first", session="s-o"), 0, os.path.join(mo, ".fwx", "milestones", "v1", "phases", "01-first"))

# ---- the lint commands are gone ------------------------------------------------------------------------------------------
# `state lint` and `report lint` left with the `state` agent: the orchestrator writes the report itself. Red before (they ran the check):
#   FAIL: `fwx report lint` is gone: exit code: got 1, want 2
k = helpers.mkdtemp("fwx-check-")
helpers.write(k, "report-1.md", "# Report 1\n\nDone.\n")
for obj in ("report", "state"):
    r = st(k, obj, "lint", os.path.join(k, "report-1.md"))
    s.eq("`fwx %s lint` is gone: exit code" % obj, r.returncode, 2)
    s.eq("`fwx %s lint` is gone: it says so" % obj, (r.stderr.splitlines() or [""])[0], "fwx: unknown command: %s" % obj)

# ---- a workspace whose code lives in nested repositories (`project.repos`): `fwx session --json` says where each part works --------
# Seen red on the code before `part_repos` and `fwx_dir` existed:
#   FAIL: session --json names the part's repo: no key part_repos
#   FAIL: session --json, from repo a: fwx_dir is the workspace's: got None, want '<ws>/.git/fwx'
# and a root-scope phase whose two parts both took the hand-named `<milestone>-<phase>` worktree collided
# (`fatal: '<ws>/.claude/worktrees/v1-01-cross' already exists`, the post-mortem's reproduction).
# Controls, each seen red on lib/fwx/commands/state.py (or lib/fwx/state.py) changed in one place:
#   - the worktree name leaves the repo out:  FAIL: root-scope phase, parts of a and b: two different worktrees: got 1, want 2
#   - part_repos ignores the plan's `repo`:   FAIL: root-scope phase, parts of a, b and the workspace: the repos: got [None, None, None], want ['a', 'b', None]
#   - part_repos skips the `repos` check:    FAIL: no project.repos: part_repos is null: part_repos is [{'name': None, 'path': '<ws>', ...}]
#   - fwx_dir is `<main>/.fwx`:               FAIL: session --json, from repo a: fwx_dir is the workspace's: got '<ws>/.fwx', want '<ws>/.git/fwx'
def nested_repo(ws, name):
    d = os.path.join(ws, name)
    os.makedirs(d)
    helpers.git(d, "init", "-q", "-b", "main")
    helpers.write(d, "README", "nested %s\n" % name)
    helpers.git(d, "add", "-A")
    helpers.git(d, "commit", "-q", "-m", name)
    return os.path.realpath(d)


def plan_with(folder, **front):
    helpers.write(folder, "plan.md", "---\n%s\n---\n" % json.dumps(dict(front)))


ws = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\na/\nb/\n"}))
a, b = nested_repo(ws, "a"), nested_repo(ws, "b")
a_wt = helpers.add_worktree(a, "side")
ws_json = {"schema": 1, "project": {"name": "ws", "default_branch": "master",
                                    "repos": {"a": {"path": "a", "default_branch": "main"}, "b": {"path": "b", "default_branch": "trunk"}}}}
helpers.write(ws, ".claude/fwx.json", json.dumps(ws_json))
sid = {"session": "sess-n"}
r = st(ws, "phase", "new", "cross", **sid)
cross = r.stdout.strip()
sub_x, sub_y, sub_w = (state.new_subphase(cross, n) for n in ("x", "y", "w"))
plan_with(sub_x, repo="a")
plan_with(sub_y, repo="b")
plan_with(sub_w)  # names no repo: the workspace itself
cross_parts = js(st(ws, "session", "--json", **sid).stdout).get("part_repos")
s.eq("root-scope phase, parts of a, b and the workspace: the repos",
     [e.get("name") for e in cross_parts] if cross_parts else cross_parts, ["a", "b", None])
if cross_parts:
    wts = os.path.join(ws, ".claude", "worktrees")
    s.eq("session --json names the part's repo: the entry of a",
         cross_parts[0], {"name": "a", "path": a, "default_branch": "main", "worktree": os.path.join(wts, "a-v1-01-cross")})
    s.eq("root-scope phase: the entry of b", cross_parts[1],
         {"name": "b", "path": b, "default_branch": "trunk", "worktree": os.path.join(wts, "b-v1-01-cross")})
    s.eq("root-scope phase: a part of the workspace itself keeps <milestone>-<phase>", cross_parts[2],
         {"name": None, "path": ws, "default_branch": "master", "worktree": os.path.join(wts, "v1-01-cross")})
    s.eq("root-scope phase, parts of a and b: two different worktrees", len({e["worktree"] for e in cross_parts[:2]}), 2)
else:
    s.ok("session --json names the part's repo: no key part_repos", False, "part_repos is %r" % (cross_parts,))
# the entry of the workspace's own part is the workspace's, whichever folder the command runs from (the configuration read from repo a overlays a's keys)
# Seen red before the fix: FAIL: part_repos from repo a: the workspace's own part keeps the workspace's default branch: got 'main', want 'master'
for label, cwd in (("repo a", a), ("a worktree of repo a", a_wt)):
    from_a = js(st(cwd, "session", "--json", **sid).stdout).get("part_repos") or [None, None, {}]
    s.eq("part_repos from %s: the workspace's own part keeps the workspace's default branch" % label, from_a[2] and from_a[2].get("default_branch"), "master")
# a phase of subproject `a`: its one part, with no plan.md of its own, works in the subproject's repo
r = st(ws, "phase", "new", "feature", "--subproject", "a", **sid)
sub_phase = r.stdout.strip()
got = js(st(ws, "session", "--json", **sid).stdout)
s.eq("a phase of subproject a: its one part works in a",
     got.get("part_repos"), [{"name": "a", "path": a, "default_branch": "main", "worktree": os.path.join(ws, ".claude", "worktrees", "a-a-v1-01-feature")}])
# two subprojects with a phase of the same slug, both working in repo a, must not share one worktree
# Seen red before the fix: FAIL: two subprojects, same phase slug, same repo: two worktrees: got 1, want 2
sub_a_wt = got["part_repos"][0]["worktree"] if got.get("part_repos") else None
r = st(ws, "phase", "new", "feature", "--subproject", "web", session="sess-w")
plan_with(r.stdout.strip(), repo="a")
web = js(st(ws, "session", "--json", session="sess-w").stdout).get("part_repos") or [{}]
s.eq("two subprojects, same phase slug, same repo: two worktrees", len({sub_a_wt, web[0].get("worktree")}), 2)
s.eq("subproject phase: the worktree name carries the subproject", web[0].get("worktree"),
     os.path.join(ws, ".claude", "worktrees", "a-web-v1-01-feature"))
# the worktree that holds the phase branch is the part's worktree, wherever it is (Orca puts it in its own workspaces folder)
# Seen red before `part_repos` looked: FAIL: part_repos worktree = <ws>/.claude/worktrees/a-a-v1-01-feature, want <elsewhere>/a-a-v1-01-feature
elsewhere = os.path.realpath(os.path.join(helpers.mkdtemp("fwx-state-held-"), "a-a-v1-01-feature"))
helpers.git(a, "worktree", "add", "-q", "-b", "fwx/a/v1-01-feature", elsewhere, "main")
held = js(st(ws, "session", "--json", **sid).stdout).get("part_repos") or [{}]
s.eq("part_repos worktree: the one that holds the phase branch", held[0].get("worktree"), elsewhere)
for label, cwd in (("the workspace", ws), ("repo a", a), ("a worktree of repo a", a_wt)):
    got = js(st(cwd, "session", "--json", **sid).stdout)
    s.eq("session --json, from %s: fwx_dir is the workspace's" % label, got.get("fwx_dir"), os.path.join(ws, ".git", "fwx"))
    s.eq("session --json, from %s: the same phase is bound" % label, got.get("phase_dir"), sub_phase)
s.eq("session --json, from repo a: plan_root is the workspace's", js(st(a, "session", "--json", **sid).stdout).get("plan_root"),
     os.path.join(ws, ".fwx"))
s.eq("session --json, from repo a: main_checkout is the workspace", js(st(a, "session", "--json", **sid).stdout).get("main_checkout"), ws)
# a workspace that declares no repos
plain = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"}))
helpers.write(plain, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"name": "plain"}}))
st(plain, "phase", "new", "alpha", session="sess-p")
got = js(st(plain, "session", "--json", session="sess-p").stdout)
s.ok("no project.repos: part_repos is null", "part_repos" in got and got["part_repos"] is None, "part_repos is %r" % (got.get("part_repos", "<absent>"),))
got = js(st(plain, "session", "--json", session="sess-none").stdout)
s.ok("no phase bound and none open to resolve: part_repos is null", got.get("part_repos", "<absent>") is None, repr(got.get("part_repos", "<absent>")))

# a broken `project.repos` entry stops `fwx session --json` at the workspace root, as it does inside the nested repo (it printed part_repos null, exit 0)
# Seen red on f97847b: FAIL: broken project.repos entry, session --json at the root: exit 2: got 0, want 2
#   FAIL: broken project.repos entry, session --json at the root: names the entry: ''  (empty stderr)
broken = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\na/\n"}))
nested_repo(broken, "a")
helpers.write(broken, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"name": "broken", "default_branch": "master",
              "repos": {"a": {"path": "a", "default_branch": "main"}, "b": {"path": "missing"}}}}))
st(broken, "phase", "new", "alpha", session="sess-b")
for label, cwd in (("at the root", broken), ("inside repo a", os.path.join(broken, "a"))):
    r = st(cwd, "session", "--json", session="sess-b")
    s.eq("broken project.repos entry, session --json %s: exit 2" % label, r.returncode, 2)
    s.ok("broken project.repos entry, session --json %s: names the entry" % label, "project.repos.b.path" in r.stderr, repr(r.stderr))

# ---- the first `phase new` in a clone, from several sessions at once (real processes) ---------------------------------------
# Seen red before `new_phase` tolerated a `.fwx/` made a moment earlier (6 `phase new` at once in a clone with no `.fwx/`):
#   FAIL: 6 parallel first phase new: exit codes: got [0, 0, 0, 0, 1, 1], want [0, 0, 0, 0, 0, 0]
#   FAIL: 6 parallel first phase new: no traceback: FileExistsError: [Errno 17] File exists: '.../.fwx'
# and before the first milestone was named v1 (a v2 made beside a rival's v1; the folders were then in two milestones):
#   FAIL: 6 parallel first phase new: six folders, numbered 01..06: got ['01']   (as recorded then; the check is now a count in v1)
# Two phases made at the same moment may share a number (no lock), so the folders are counted, not numbered.

def parallel(cwd, argvs, env_for=lambda i: dict(NOSESSION)):
    """Start every `fwx ARGV` before waiting for any; the CompletedProcess-like (returncode, stdout, stderr) of each, in order."""
    procs = [subprocess.Popen([sys.executable, os.path.join(helpers.ROOT, "bin", "fwx")] + list(a), cwd=cwd, env=helpers.clean_env(**env_for(i)),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i, a in enumerate(argvs)]
    out = []
    for p in procs:
        o, e = p.communicate()
        out.append((p.returncode, o, e))
    return out


fresh = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"}))
got = parallel(fresh, [["phase", "new", "first%d" % i] for i in range(6)], env_for=lambda i: {"CLAUDE_CODE_SESSION_ID": "p-%d" % i})
s.eq("6 parallel first phase new: exit codes", [g[0] for g in got], [0] * 6)
s.ok("6 parallel first phase new: no traceback", not any("Traceback" in g[2] for g in got), "".join(g[2] for g in got)[-300:])
made = sorted(os.listdir(os.path.join(fresh, ".fwx", "milestones", "v1", "phases"))) if os.path.isdir(os.path.join(fresh, ".fwx", "milestones")) else []
s.eq("6 parallel first phase new: six folders in v1", len(made), 6)
s.ok("6 parallel first phase new: project.md and milestone.md are there", os.path.exists(os.path.join(fresh, ".fwx", "project.md"))
     and os.path.exists(os.path.join(fresh, ".fwx", "milestones", "v1", "milestone.md")))

# ---- phase find: a phase by its number, as GSD names it -------------------------------------------------------------------
# Seen red before the command existed (`fwx phase find` is no verb of `phase`; the first FAIL lines):
#   FAIL: phase find 03: exit code: got 2, want 0
#   FAIL: phase find 3: exit code: got 2, want 0
# A resolver written against the plan's red lines is red where each premise is wrong: comparing the number as text,
#   FAIL: phase find 3: stdout: got '', want '<.fwx>/milestones/v2/phases/03-alpha'
# dropping the milestone word, FAIL: phase find v1 8: stdout: got '<.fwx>/milestones/v2/phases/08-beta', want '<.fwx>/milestones/v1/phases/08-gamma'
# and still matching part of a slug, FAIL: phase find alpha: exit code: got 0, want 1.
ff = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"}))
fx = os.path.join(ff, ".fwx")


def mk(rel, stage=None):
    folder = os.path.normpath(os.path.join(fx, rel))
    os.makedirs(folder)
    if stage:
        audit(folder, "stage", stage, sha="d" * 40)
    return folder


mk("milestones/v1/phases/01-old", "closed")
v1_gamma = mk("milestones/v1/phases/08-gamma", "execute")
v2_alpha = mk("milestones/v2/phases/03-alpha", "discuss")
v2_beta = mk("milestones/v2/phases/08-beta", "premortem")
mk("milestones/v2/phases/05-done", "closed")
v2_wide = mk("milestones/v2/phases/13-wide", "execute")
v2_part = mk("milestones/v2/phases/13-wide/13.2-ui")
mk("milestones/v2/heal/04-sweep")
web_phase = mk("subprojects/web/milestones/v1/phases/03-webphase", "discuss")


def find(*args, session="sess-1", cwd=ff):
    return st(cwd, "phase", "find", *args, session=session)


for q, want in (("v2 03", v2_alpha), ("v2 3", v2_alpha), ("v2 8", v2_beta), ("v1 8", v1_gamma), ("v1 08", v1_gamma),
                ("v2 13", v2_wide), ("v2 13.2", v2_part), (v2_beta, v2_beta), (v2_part, v2_part)):
    r = find(*q.split(" ")) if q not in (v2_beta, v2_part) else find(q)
    clean("phase find %s" % os.path.basename(q), r, 0, want)
# the milestone word is always typed and names the milestone, the current one (v2) or another
s.eq("phase find v2 3 is phase 3 of v2", find("v2", "3").stdout.strip(), v2_alpha)
# a heal folder is never a phase: 04 is the heal folder's number, 05 is a closed phase (a closed phase is still a phase)
r = find("v2", "4")
clean("phase find 4 (a heal folder's number)", r, 1)
s.ok("phase find 4: says `no phase 4 in v2` and lists the open phases", "no phase 4 in v2" in r.stderr and "v2/03-alpha" in r.stderr
     and "v2/08-beta" in r.stderr and "v2/13-wide" in r.stderr and "v2/05-done" not in r.stderr, r.stderr)
s.ok("phase find 4: the open phase lists its stage", "[discuss]" in r.stderr and "[premortem]" in r.stderr, r.stderr)
clean("phase find 5 (a closed phase)", find("v2", "5"), 0, os.path.join(fx, "milestones", "v2", "phases", "05-done"))
r = find("v1", "9")
clean("phase find v1 9", r, 1)
s.ok("phase find v1 9: `no phase 9 in v1`", "no phase 9 in v1" in r.stderr and "v1/08-gamma" in r.stderr, r.stderr)
for q in (["alpha"], ["ui"], ["wide"], ["03-alpha"], ["v2", "alpha"], ["3", "4"], ["v1"]):
    r = find(*q)
    clean("phase find %s (not a number, a milestone or a path)" % " ".join(q), r, 1)
    s.ok("phase find %s: names the forms that work" % " ".join(q), "a phase number" in r.stderr and "v1 --phase 8.1" in r.stderr, r.stderr)
clean("phase find v9 1", find("v9", "1"), 1)
s.ok("phase find v9 1: no milestone v9", "no milestone v9" in find("v9", "1").stderr, find("v9", "1").stderr)
clean("phase find 13.9 (a part that is not there)", find("v2", "13.9"), 1)

# ---- one form, decimal milestones ---------------------------------------------------------------------------------------------
# The form shown is one, `v1 --phase 8.1` (the milestone always, `.1` only for a part); `v1 8.1` is still read, never shown. A
# milestone may be a version with a dot, `v1.102`, ordered as a version (v1.9 < v1.10 < v1.102 < v2), not as a decimal; typed, it
# keeps its `v`, since a bare `1.102` is part 102 of phase 1. `V1` is read as `v1`.
# Seen red before the change: FAIL: phase find 3 4: the refusal names the one form, `v1 --phase 8.1`
#   FAIL: decimal milestones: phase find v1.102 2: exit code: got 1, want 0
#   FAIL: decimal milestones: the current milestone is v1.102 (version order): stdout: got '', want '<.fwx>/milestones/v1.102/phases/02-dec'
#   FAIL: decimal milestones: the layout check takes a v1.102 milestone's files: got (['milestones/v1.102/milestone.md: ... is not a file or
#   folder of the root; belongs in research/milestones/v1.102/milestone.md, or milestones/vN/', ...], 2), want ([], 2)
clean("phase find v1 --phase 8", find("v1", "--phase", "8"), 0, v1_gamma)
clean("phase find v2 --phase 13.2", find("v2", "--phase", "13.2"), 0, v2_part)
clean("phase find --phase 8 (no milestone) is refused", find("--phase", "8"), 1)
r = find("3", "4")
s.ok("phase find 3 4: the refusal names the one form, `v1 --phase 8.1`", "`v1 --phase 8.1`" in r.stderr, r.stderr)
# The milestone is always typed, even with one milestone: a bare number is refused and the refusal shows it with the current one.
# Seen red: FAIL: phase find 3 (no milestone) is refused: exit code: got 0, want 1
for q, shown in ((["3"], "v2 --phase 3"), (["13.2"], "v2 --phase 13.2")):
    r = find(*q)
    clean("phase find %s (no milestone) is refused" % q[0], r, 1)
    s.ok("phase find %s: the refusal shows `%s`" % (q[0], shown), "`%s`" % shown in r.stderr, r.stderr)
    # the skills ask the numbered question from the open phases the refusal lists (review o-3).
    # Seen red: FAIL: phase find 3: the refusal lists the open phases
    s.ok("phase find %s: the refusal lists the open phases" % q[0], "v2/03-alpha [discuss]" in r.stderr and "v2/05-done" not in r.stderr, r.stderr)
clean("phase find V1 8 (an upper-case V)", find("V1", "8"), 0, v1_gamma)
dm = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"}))
for name in ("v1.9", "v1.10", "v1.102", "v1"):
    os.makedirs(os.path.join(dm, ".fwx", "milestones", name, "phases"))
dec = os.path.join(dm, ".fwx", "milestones", "v1.102", "phases", "02-dec")
os.makedirs(os.path.join(dec, "02.1-part"))
nine = os.path.join(dm, ".fwx", "milestones", "v1.9", "phases", "02-nine")
os.makedirs(nine)
s.eq("decimal milestones: listed in version order", state.milestones(os.path.join(dm, ".fwx")), ["v1", "v1.9", "v1.10", "v1.102"])
s.eq("decimal milestones: the current milestone is v1.102 (version order)", state.current_milestone(os.path.join(dm, ".fwx")), "v1.102")
r = find("2", cwd=dm)
s.ok("decimal milestones: a bare 2 is refused with `v1.102 --phase 2`", r.returncode == 1 and "`v1.102 --phase 2`" in r.stderr, r.stderr)
clean("decimal milestones: phase find v1.102 2", find("v1.102", "2", cwd=dm), 0, dec)
clean("decimal milestones: phase find v1.9 2", find("v1.9", "2", cwd=dm), 0, nine)
clean("decimal milestones: phase find v1.102 2.1 (a part)", find("v1.102", "2.1", cwd=dm), 0, os.path.join(dec, "02.1-part"))
clean("decimal milestones: phase find of the folder path", find(dec, cwd=dm), 0, dec)
clean("decimal milestones: no milestone v1.5", find("v1.5", "2", cwd=dm), 1)
for bad in ("v1.", "v.1", "v1.2.3", "v1..2"):
    clean("decimal milestones: %s is no milestone" % bad, find(bad, "2", cwd=dm), 1)
clean("decimal milestones: milestone new v1.103", st(dm, "milestone", "new", "v1.103"), 0, os.path.join(dm, ".fwx", "milestones", "v1.103"))
clean("decimal milestones: milestone new (the next whole number after v1.103)", st(dm, "milestone", "new"), 0,
      os.path.join(dm, ".fwx", "milestones", "v2"))
clean("decimal milestones: phase new in v1.102", st(dm, "phase", "new", "next", "--milestone", "v1.102", session="s-dec"), 0,
      os.path.join(dm, ".fwx", "milestones", "v1.102", "phases", "03-next"))
clean("decimal milestones: phase remove in v1.102", st(dm, "phase", "remove", os.path.join(dm, ".fwx", "milestones", "v1.102", "phases", "03-next"),
                                                       session="s-dec"), 0)
lines, looked = layout.check(os.path.join(dm, ".fwx"), ["milestones/v1.102/milestone.md", "milestones/v1.102/phases/02-dec/context.md"])
s.eq("decimal milestones: the layout check takes a v1.102 milestone's files", (lines, looked), ([], 2))
lines, looked = layout.check(os.path.join(dm, ".fwx"), ["milestones/v1.2.3/milestone.md"])
s.eq("decimal milestones: the layout check refuses v1.2.3 (negative control)", (len(lines), looked), (1, 1))
# /fwx:execute N finds the folder, then must bind it before `session --json` describes its parts (r1-F1). With several open phases and
# none bound, session --json says nothing of the found phase (negative control); after `session attach <found>` it lists the found phase's parts.
# Seen red when the skill skipped the attach: FAIL: session --json without attach: exit code: got 1, no subphases of 13-wide
for sid in ("s-exec", "s-exec2"):
    r = st(ff, "session", "--json", session=sid)
    s.eq("session --json without attach (%s): exit 1, no phase_dir" % sid, (r.returncode, json.loads(r.stdout or "{}").get("phase_dir")), (1, None))
    clean("attach the found phase (%s)" % sid, st(ff, "session", "attach", find("v2", "13", session=sid).stdout.strip(), session=sid), 0)
    d = json.loads(st(ff, "session", "--json", session=sid).stdout)
    s.eq("session --json after find + attach (%s): the found phase's parts" % sid, (d["phase_dir"], [os.path.basename(x) for x in d["subphases"]]),
         (v2_wide, ["13.2-ui"]))
# The part form (`/fwx:execute 13.2`): find prints the part folder, which attach refuses; the skill binds the parent phase (r2-F1).
# Seen red: FAIL: execute skill says to attach the parent phase of a part folder: no `parent phase` in the Where you are step
part_found = find("v2", "13.2", session="s-part").stdout.strip()
r = st(ff, "session", "attach", part_found, session="s-part")
s.ok("attach of a part folder is refused (why the skill binds its parent)", r.returncode == 1 and "not a phase folder" in r.stderr, r.stderr)
clean("attach the parent phase of the part", st(ff, "session", "attach", os.path.dirname(part_found), session="s-part"), 0)
s.eq("session --json after attaching the part's parent", json.loads(st(ff, "session", "--json", session="s-part").stdout)["phase_dir"], v2_wide)
skill_text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "execute", "SKILL.md"), encoding="utf-8").read()
s.ok("execute skill says to attach the parent phase of a part folder", "parent phase" in skill_text.split("## Start")[0], "no `parent phase` in the Where you are step")
clean("phase find of a folder that is no phase", find(os.path.join(fx, "milestones", "v2", "heal", "04-sweep")), 1)
clean("phase find of a path outside .fwx", find(ff), 1)
# nothing: the bound phase, else the one open phase, else the open phases
r = find()
clean("phase find with nothing, three open and none bound", r, 1)
s.ok("phase find with nothing: lists the open phases with milestone, slug and stage", "v2/03-alpha [discuss]" in r.stderr and "v2/13-wide [execute]" in r.stderr, r.stderr)
st(ff, "session", "attach", v2_beta, session="sess-bound")
clean("phase find with nothing: the bound phase", find(session="sess-bound"), 0, v2_beta)
solo = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"}))
solo_phase = os.path.join(solo, ".fwx", "milestones", "v1", "phases", "01-only")
os.makedirs(solo_phase)
clean("phase find with nothing: the only open phase", find(cwd=solo), 0, solo_phase)
# the scope is the session's: bound to a subproject, 3 is that subproject's phase 3
st(ff, "session", "attach", "--subproject", "web", session="sess-web")
clean("phase find 3 in a subproject's session", find("v1", "3", session="sess-web"), 0, web_phase)
clean("phase find 8 in a subproject's session", find("v1", "8", session="sess-web"), 1)
# --json: {query, phase_dir, matches}
j = js(find("--json", "v1", "8").stdout)
s.eq("phase find --json", j, {"query": "v1 8", "phase_dir": v1_gamma, "matches": [v1_gamma]})
s.eq("phase find --json of nothing, a bound phase", js(find("--json", session="sess-bound").stdout),
     {"query": "", "phase_dir": v2_beta, "matches": [v2_beta]})

# ---- heal new: the next heal folder of the current milestone ---------------------------------------------------------
# Seen red before `heal new` existed (a command that is not there exits 2):
#   FAIL: heal new: exit code: got 2, want 0
#   FAIL: heal new: stdout: got '', want '<toy>/.fwx/milestones/v1/heal/08-tidy-up'
#   FAIL: heal new numbers apart from phases: ['.fwx', '.fwx\milestones', ...
# and with the number taken from `phases/` (here 03) instead of from `heal/` (here 07 is the highest):
#   FAIL: heal new numbers apart from phases: got the phases' next number
hh = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
st(hh, "phase", "new", "alpha", session="s-h")
st(hh, "phase", "new", "beta", session="s-h")
hroot = os.path.join(hh, ".fwx", "milestones", "v1")
helpers.write(hroot, "heal/07-dep-sweep/plan.md", "x\n")
before = tree(hh)
for label, args in (("a bad slug", ["tidy up"]), ("an upper-case slug", ["Tidy"]), ("a missing milestone", ["tidy-up", "--milestone", "v9"])):
    clean("heal new: %s" % label, st(hh, "heal", "new", *args, session="s-h"), 1)
s.eq("heal new: a refusal makes nothing", tree(hh), before)
r = st(hh, "heal", "new", "tidy-up", session="s-h")
clean("heal new", r, 0, os.path.join(hroot, "heal", "08-tidy-up"))
s.ok("heal new numbers apart from phases", os.path.isdir(os.path.join(hroot, "heal", "08-tidy-up")), repr(tree(hh)))
hd = os.path.join(hroot, "heal", "08-tidy-up")
s.eq("heal new: the folder holds plan.md and status.md", sorted(os.listdir(hd)) if os.path.isdir(hd) else None, ["plan.md", "status.md"])
for f, heads in (("plan.md", ("## Purpose", "## Extent", "## Growth")), ("status.md", ())):
    text = (read(os.path.join(hd, f)) or b"").decode("utf-8")
    s.ok("heal new: %s has no referent line" % f, "<!-- referent" not in text and "<!-- copied-from" not in text, text[:120])
    for h in heads:
        s.ok("heal new: plan.md has %s" % h, h in text, text[:200])
# heal 13 D8: a heal fixes problems, small fixing features included. Red before the template changed:
#   FAIL: heal new: plan.md says a heal fixes problems, small features that fix it included: 'A heal fixes problems' not in ...
plan_text = (read(os.path.join(hd, "plan.md")) or b"").decode("utf-8")
s.ok("heal new: plan.md says a heal fixes problems, small features that fix it included", "A heal fixes problems" in plan_text and "small features" in plan_text, plan_text[:300])
s.ok("heal new: plan.md no longer bans every new feature", "Never a new feature" not in plan_text)
clean("heal new: a second call", st(hh, "heal", "new", "again", session="s-h"), 0, os.path.join(hroot, "heal", "09-again"))
s.eq("heal new: the phases are as they were", sorted(os.listdir(os.path.join(hroot, "phases"))), ["01-alpha", "02-beta"])
s.eq("heal new: the session still names its phase", (session_file(hh, "s-h") or {}).get("phase_dir"), ".fwx/milestones/v1/phases/02-beta")
lines, looked = layout.check(os.path.join(hh, ".fwx"), [os.path.relpath(os.path.join(d, n), os.path.join(hh, ".fwx"))
                                                        for d, _, ns in os.walk(os.path.join(hh, ".fwx")) for n in ns])
s.eq("heal new: the layout check accepts the made tree", lines, [])
s.ok("heal new: the layout check looked at the heal files", looked >= 5, "looked at %d" % looked)
# a second milestone: --milestone picks it, the default is the highest
st(hh, "milestone", "new", session="s-h")
clean("heal new: the default milestone is the highest", st(hh, "heal", "new", "second", session="s-h"), 0,
      os.path.join(hh, ".fwx", "milestones", "v2", "heal", "01-second"))
clean("heal new: --milestone", st(hh, "heal", "new", "old", "--milestone", "v1", session="s-h"), 0, os.path.join(hroot, "heal", "10-old"))
# no .fwx at all: refused, nothing made
hn = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
clean("heal new: no .fwx", st(hn, "heal", "new", "tidy-up"), 1)
s.ok("heal new: no .fwx: nothing made", not os.path.exists(os.path.join(hn, ".fwx")))
# the session's subproject picks the scope
st(hh, "phase", "new", "login", "--subproject", "web", session="s-w")
clean("heal new: the session's subproject picks the scope", st(hh, "heal", "new", "tidy-up", session="s-w"), 0,
      os.path.join(hh, ".fwx", "subprojects", "web", "milestones", "v1", "heal", "01-tidy-up"))
clean("heal new --subproject", st(hh, "heal", "new", "other", "--subproject", "web", session="s-x"), 0,
      os.path.join(hh, ".fwx", "subprojects", "web", "milestones", "v1", "heal", "02-other"))

# ---- a phase the pre-mortem sent back leaves as `cancelled` (the route of the wayfinder skill) -----------------------------
# `phase remove` refuses a phase holding premortem.md or plan.md, so Wayfinder's plain-Claude and heal outcomes run
# `fwx stage <dir> cancelled --why <reason>`, then `fwx session attach --root`, then `fwx heal new`. The folder stays as history.
# Seen red against the wrong routes, walked on this toy tree:
#   `phase remove` in the stage row's place: FAIL: wayfinder route: stage cancelled: exit code: got 1, want 0
#     (stderr: holds premortem.md: the discuss already closed, so the phase is kept, not cancelled)
#   `session attach --root` left out: FAIL: wayfinder route: the session is unbound: got <the cancelled phase>, want None
wf = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
st(wf, "phase", "new", "sized", session="s-wf")
wfp = os.path.join(wf, ".fwx", "milestones", "v1", "phases", "01-sized")
helpers.write(wfp, "premortem.md", "x\n")
helpers.write(wfp, "plan.md", "x\n")
audit(wfp, "stage", "premortem", sha="e" * 40)
audit(wfp, "stage", "discuss", sha="e" * 40)
wf_files = sorted(os.listdir(wfp))
r = st(wf, "stage", wfp, "cancelled", "--why", "wayfinder: plain Claude: a one-line fix", session="s-wf")
clean("wayfinder route: stage cancelled", r, 0)
s.ok("wayfinder route: prints discuss -> cancelled", "discuss -> cancelled" in r.stdout, r.stdout)
s.ok("wayfinder route: the folder and its files stay", set(wf_files) <= set(ls(wfp)) and {"premortem.md", "plan.md"} <= set(ls(wfp)), repr(ls(wfp)))
s.ok("wayfinder route: the reason is in audit.tsv", "wayfinder: plain Claude: a one-line fix" in (read(os.path.join(wfp, "audit.tsv")) or b"").decode("utf-8"))
clean("wayfinder route: session attach --root", st(wf, "session", "attach", "--root", session="s-wf"), 0)
s.eq("wayfinder route: the session is unbound", (js(st(wf, "session", "--json", session="s-wf").stdout)).get("phase_dir"), None)
r = st(wf, "session", session="s-wf")
s.ok("wayfinder route: session gives no open phase", "01-sized" not in r.stdout + r.stderr, r.stdout + r.stderr)
got = js(st(wf, "phase", "list", "--json", session="s-wf").stdout)
s.eq("wayfinder route: phase list no longer gives it as open",
     [(p["name"], p["stage"], p["open"]) for m in got.get("milestones", []) for p in m["phases"]], [("01-sized", "cancelled", False)])
lines, looked = layout.check(os.path.join(wf, ".fwx"), [os.path.relpath(os.path.join(d, n), os.path.join(wf, ".fwx"))
                                                        for d, _, ns in os.walk(os.path.join(wf, ".fwx")) for n in ns])
s.eq("wayfinder route: the layout check accepts the tree", lines, [])
s.ok("wayfinder route: the layout check looked at files", looked >= 4, "looked at %d" % looked)
clean("wayfinder route: heal new beside it", st(wf, "heal", "new", "tidy", session="s-wf"), 0,
      os.path.join(wf, ".fwx", "milestones", "v1", "heal", "01-tidy"))

# ---- outside a git repository: exit 2 -------------------------------------------------------------------------------
nogit = helpers.mkdtemp_nogit()
for args in (["session"], ["phase", "list"], ["session", "attach", "--root"], ["phase", "new", "x"], ["milestone", "new"], ["heal", "new", "x"]):
    r = st(nogit, *args)
    clean("outside a repository: %s" % " ".join(args), r, 2)
    s.ok("outside a repository: %s names git" % args[0], "git" in r.stderr.lower(), r.stderr)
s.eq("outside a repository: nothing written", tree(nogit), [])

# ---- authors (09.2 T1): `session attach` of another person's phase, --take, no git identity ---------------------------------------
# Seen red on the code before the author row:
#   FAIL: attach another's phase: exit code: got 0, want 1
#   `session attach --take` exits 2: fwx session attach: unrecognized arguments: --take
#   FAIL: attach with no identity: exit code: got 0, want 1
A, B = "a@example.test", "b@example.test"


def who(repo, email, name=None):
    if email is None:
        for k in ("user.email", "user.name"):
            subprocess.run(["git", "-C", repo, "config", "--unset", k], capture_output=True, env=helpers.clean_env())
        return
    helpers.git(repo, "config", "user.email", email)
    helpers.git(repo, "config", "user.name", name or "Person " + email[0].upper())


tm = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": {"team": True}}) + "\n"})  # authors are a team's
who(tm, B, "Bea Bee")
bphase = st(tm, "phase", "new", "b-work", "--issue", "VIT-1", session="s-b").stdout.strip()
s.eq("phase new by b: the author row", [l.split("\t")[3] for l in st(tm, "audit", bphase, "--kind", "author").stdout.splitlines()[1:]], [B + " Bea Bee VIT-1"])
who(tm, A, "Ann Ay")
r = st(tm, "session", "attach", bphase, session="s-a")
clean("attach another's phase", r, 1)
s.ok("attach another's phase: the message names the author and the way to take it", B in r.stderr and "--take" in r.stderr, r.stderr)
s.eq("attach another's phase: nothing bound", session_file(tm, "s-a"), None)
r = st(tm, "session", "--json", session="s-a")
s.eq("session of a: b's phase is not the one open phase, no candidate", (r.returncode, js(r.stdout).get("phase_dir"), js(r.stdout).get("candidates")), (1, None, []))
clean("attach --take", st(tm, "session", "attach", "--take", bphase, session="s-a"), 0)
s.eq("attach --take: bound", (session_file(tm, "s-a") or {}).get("phase_dir"), ".fwx/milestones/v1/phases/01-b-work")
s.eq("audit --kind author lists both people, the taker last", [l.split("\t")[3] for l in st(tm, "audit", bphase, "--kind", "author").stdout.splitlines()[1:]],
     [B + " Bea Bee VIT-1", A + " Ann Ay"])
r = st(tm, "phase", "list")
s.ok("phase list prints the author of each phase", any("01-b-work" in l and A in l for l in r.stdout.splitlines()), r.stdout)
s.eq("phase list --json: the author", [p.get("author") for m in js(st(tm, "phase", "list", "--json").stdout).get("milestones", []) for p in m["phases"]], [A + " Ann Ay"])
clean("attach one's own phase needs no --take", st(tm, "session", "attach", bphase, session="s-a2"), 0)

who(tm, None)
for flags in ((), ("--take",)):
    r = st(tm, "session", "attach", *(flags + (bphase,)), session="s-n")
    clean("attach with no identity %s" % (" ".join(flags) or "(no --take)"), r, 1)
    s.ok("attach with no identity %s: prints the git config line" % (" ".join(flags) or "(no --take)"), "git config user.email" in r.stderr, r.stderr)
    s.eq("attach with no identity %s: nothing bound" % (" ".join(flags) or "(no --take)"), session_file(tm, "s-n"), None)
s.eq("attach with no identity: no row was added", len(st(tm, "audit", bphase, "--kind", "author").stdout.splitlines()) - 1, 2)
s.eq("phase list --json with no identity still shows the phase, with its author", [p.get("author") for m in js(st(tm, "phase", "list", "--json").stdout).get("milestones", []) for p in m["phases"]], [A + " Ann Ay"])

# ---- phase new --issue KEY: the folder takes the issue's number; project.team makes the flag required ----------------
# Seen red before the code:
#   FAIL: --issue VIT-42: exit code: got 2, want 0   (unrecognized arguments: --issue)
#   FAIL: --issue VIT-3 with 03-x present: made 04-auth, want a refusal   (against a claim that moves to the next free number)
ti = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": {"team": True}}) + "\n"})  # the key is recorded with the author, a team's
who(ti, A, "Ann Ay")
r = st(ti, "phase", "new", "auth", "--issue", "VIT-42", session="s-i")
clean("phase new --issue VIT-42", r, 0)
iphase = r.stdout.strip()
s.eq("--issue VIT-42: the folder is 42-auth", os.path.basename(iphase), "42-auth")
s.ok("--issue VIT-42: the author row carries the key", any("VIT-42" in l for l in st(ti, "audit", iphase, "--kind", "author").stdout.splitlines()[1:]),
     st(ti, "audit", iphase, "--kind", "author").stdout)
s.ok("--issue VIT-42: the author is still that person", (state.author(iphase) or "").startswith(A + " "), str(state.author(iphase)))
tj = helpers.toy_repo()
st(tj, "phase", "new", "x", session="s-j")
phases_j = os.path.join(tj, ".fwx", "milestones", "v1", "phases")
os.rename(os.path.join(phases_j, "01-x"), os.path.join(phases_j, "03-x"))
before = tree(tj)
r = st(tj, "phase", "new", "auth", "--issue", "VIT-3", session="s-j")
clean("--issue VIT-3 with 03-x present", r, 1)
s.eq("--issue VIT-3 with 03-x present: nothing made", tree(tj), before)
for bad in ("42", "vit 42", "VIT-", "-42", "VIT-4x"):
    clean("--issue %r is malformed" % bad, st(tj, "phase", "new", "auth", "--issue", bad, session="s-j"), 2)
s.eq("malformed --issue: nothing made", tree(tj), before)
tt = helpers.toy_repo()
helpers.write(tt, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"team": True}}))
who(tt, A, "Ann Ay")  # a team phase needs an identity
before = tree(tt)
r = st(tt, "phase", "new", "auth", session="s-t")
clean("team project: phase new without --issue", r, 1)
s.ok("team project: the message names --issue", "--issue" in r.stderr, r.stderr)
s.eq("team project: nothing made", tree(tt), before)
clean("team project: with --issue", st(tt, "phase", "new", "auth", "--issue", "VIT-7", session="s-t"), 0)
s.ok("team project: 07-auth exists", os.path.isdir(os.path.join(tt, ".fwx", "milestones", "v1", "phases", "07-auth")))
helpers.write(tt, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"team": False}}))
clean("project.team false: numbers as ever", st(tt, "phase", "new", "next", session="s-t"), 0,
      os.path.join(tt, ".fwx", "milestones", "v1", "phases", "08-next"))

# ---- docs commit in a team project: refuse another branch, rebase onto origin's, push without force -----------------------
# Seen red before the code (today's docs commit commits wherever it stands and never pushes):
#   FAIL: B sees A's phase after its own docs commit: got [], want ['42-auth'] (no push)
#   FAIL: docs commit on feat/x: committed on feat/x, want a refusal
#   FAIL: src/x reached origin's default branch
# First hook version wrote the racer into git's receive quarantine, so no race happened:
#   FAIL: the race: the commit that landed between fetch and push is kept: got ['docs'], want ['racer']
def rev(repo, ref="HEAD"):
    return helpers.git(repo, "rev-parse", ref).strip()


def team_world(team=True):
    """A bare remote with one commit (and the team switch in .claude/fwx.json), and two clones A and B of it with their identities."""
    seed = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": {"team": team}}) + "\n"})
    bare = helpers.mkdtemp("fwx-bare-")
    helpers.git(bare, "init", "-q", "--bare", "-b", "master")
    helpers.git(seed, "push", "-q", bare, "master")
    out = []
    for email, name in ((A, "Ann Ay"), (B, "Bea Bee")):
        d = os.path.join(helpers.mkdtemp("fwx-clone-"), "c")
        helpers.git(os.path.dirname(d), "clone", "-q", bare, d)
        who(d, email, name)
        out.append(d)
    return bare, out[0], out[1]


def origin_phases(bare):
    try:
        return sorted(helpers.git(bare, "ls-tree", "-d", "--name-only", "master:.fwx/milestones/v1/phases").split())
    except RuntimeError:  # no .fwx/ on origin: nothing was pushed
        return []


def commit_docs(repo, session, msg="docs"):
    return st(repo, "docs", "commit", "-m", msg, session=session)


bare, ca, cb = team_world()
clean("A: phase new --issue", st(ca, "phase", "new", "auth", "--issue", "VIT-42", session="s-a"), 0)
clean("A: docs commit", commit_docs(ca, "s-a"), 0)
s.eq("A's docs commit pushed: origin has A's commit", rev(bare, "master"), rev(ca))
clean("B: phase new --issue", st(cb, "phase", "new", "db", "--issue", "VIT-43", session="s-b"), 0)
clean("B: docs commit", commit_docs(cb, "s-b"), 0)
rows = [(p["name"], p["author"]) for m in js(st(cb, "phase", "list", "--json").stdout).get("milestones", []) for p in m["phases"]]
s.eq("B sees A's phase after its own docs commit", [n for n, _ in rows], ["42-auth", "43-db"])
s.eq("B's list names each author", [(a or "").split(" ")[0] for _, a in rows], [A, B])
s.eq("B's docs commit landed on origin, after A's", (rev(bare, "master"), rev(cb)), (rev(cb), rev(bare, "master")))
s.eq("origin holds both phases", origin_phases(bare), ["42-auth", "43-db"])
# `phase remove` goes through the same gate: B cannot delete A's phase, which `docs commit` would then publish
# (red on b7f3eaa: FAIL: B: remove A's phase: exit code: got 0, want 1)
theirs = os.path.join(cb, ".fwx", "milestones", "v1", "phases", "42-auth")
r = st(cb, "phase", "remove", theirs, session="s-b")
clean("B: remove A's phase", r, 1)
s.ok("B: remove A's phase: the line names --take", "--take" in r.stderr, r.stderr)
s.ok("B: remove A's phase: the folder is kept", os.path.isdir(theirs))
r = st(cb, "session", "--json", session="s-b2")
s.eq("B's candidates are only B's", [os.path.basename(c) for c in js(r.stdout).get("candidates", [])], ["43-db"])

# a main checkout on another branch: refused before anything is committed
helpers.git(cb, "switch", "-q", "-c", "feat/x")
helpers.write(cb, ".fwx/milestones/v1/phases/43-db/notes.md", "n\n")
before = rev(cb)
r = commit_docs(cb, "s-b")
clean("docs commit on feat/x", r, 1)
s.ok("docs commit on feat/x: the line names the branch and `git switch master`", "feat/x" in r.stderr and "git switch master" in r.stderr, r.stderr)
s.eq("docs commit on feat/x: nothing committed", rev(cb), before)
helpers.git(cb, "switch", "-q", "master")

# the push is rejected once (a commit lands on origin between the fetch and the push) and lands on the retry
hook = helpers.write(bare, "hooks/pre-receive", "#!/bin/sh\n[ -e raced ] && exit 0\n: > raced\nunset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES\n"
                     "p=$(git rev-parse refs/heads/master)\nt=$(git rev-parse refs/heads/master^{tree})\n"
                     "export GIT_AUTHOR_NAME=r GIT_AUTHOR_EMAIL=r@example.test GIT_COMMITTER_NAME=r GIT_COMMITTER_EMAIL=r@example.test\n"
                     "n=$(git commit-tree \"$t\" -p \"$p\" -m racer)\ngit update-ref refs/heads/master \"$n\"\n", mode=0o755)
racer_parent = rev(bare, "master")
r = commit_docs(cb, "s-b", "notes")
clean("race: docs commit", r, 0)
s.ok("race: the hook fired once", os.path.exists(os.path.join(bare, "raced")))
s.eq("the race: the commit that landed between fetch and push is kept", helpers.git(bare, "log", "--format=%s", "-3", "master").split("\n")[1:2], ["racer"])
s.eq("the race: B's commit is on top of it", (rev(bare, "master"), rev(cb)), (rev(cb), rev(bare, "master")))
s.ok("the race: B's phase is still on origin", "43-db" in origin_phases(bare))
os.remove(hook)

# a commit touching src/x on the local default branch stops the push
helpers.write(ca, "src/x", "x\n")
helpers.git(ca, "add", "src/x")
helpers.git(ca, "commit", "-q", "-m", "src")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "a\n")
origin_before = rev(bare, "master")
r = commit_docs(ca, "s-a")
clean("src/x on the default branch", r, 1)
s.ok("src/x on the default branch: the line names the path", "src/x" in r.stderr, r.stderr)
s.eq("src/x reached origin's default branch", rev(bare, "master"), origin_before)
helpers.git(ca, "reset", "-q", "--hard", "origin/master")

# a code file moved into .fwx/ is listed by git's rename detection under its new name only: the guard must still see the old one
# Seen red before the fix: FAIL: a code file moved into .fwx/: exit code: got 0, want 1
helpers.write(ca, "src/y", "y\n")
helpers.git(ca, "add", "src/y")
helpers.git(ca, "commit", "-q", "-m", "src y")
helpers.git(ca, "push", "-q", "origin", "master")
helpers.git(ca, "mv", "src/y", ".fwx/y")
helpers.git(ca, "commit", "-q", "-m", "move")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "a\n")
origin_before = rev(bare, "master")
r = commit_docs(ca, "s-a")
clean("a code file moved into .fwx/", r, 1)
s.ok("a code file moved into .fwx/: the line names src/y", "src/y" in r.stderr, r.stderr)
s.eq("a code file moved into .fwx/: origin unchanged", rev(bare, "master"), origin_before)
helpers.git(ca, "reset", "-q", "--hard", "origin/master")

# a file added by one local commit and removed by the next leaves no net change, but the push would publish both commits
# Seen red before the fix: FAIL: add then remove outside .fwx/: exit code: got 0, want 1
helpers.write(ca, "secret.txt", "s\n")
helpers.git(ca, "add", "secret.txt")
helpers.git(ca, "commit", "-q", "-m", "add secret")
helpers.git(ca, "rm", "-q", "secret.txt")
helpers.git(ca, "commit", "-q", "-m", "remove secret")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "a\n")
origin_before = rev(bare, "master")
r = commit_docs(ca, "s-a")
clean("add then remove outside .fwx/", r, 1)
s.ok("add then remove outside .fwx/: the line names the path", "secret.txt" in r.stderr, r.stderr)
s.ok("add then remove outside .fwx/: the line names the commit", rev(ca, "HEAD~1")[:7] in r.stderr, r.stderr)
s.eq("add then remove outside .fwx/: origin unchanged", rev(bare, "master"), origin_before)
helpers.git(ca, "reset", "-q", "--hard", "origin/master")

# a tracked file changed outside .fwx/: stops before the rebase, the documents committed locally
helpers.write(ca, "README", "changed\n")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "a\n")
origin_before, head_before = rev(bare, "master"), rev(ca)
r = commit_docs(ca, "s-a")
clean("a tracked change outside .fwx/", r, 1)
s.ok("a tracked change outside .fwx/: the line names README", "README" in r.stderr, r.stderr)
s.ok("a tracked change outside .fwx/: the documents are committed locally", rev(ca) != head_before and rev(ca, "HEAD~1") == head_before)
s.eq("a tracked change outside .fwx/: origin unchanged", rev(bare, "master"), origin_before)
s.ok("a tracked change outside .fwx/: no rebase in progress", not os.path.exists(os.path.join(ca, ".git", "rebase-merge")))
helpers.git(ca, "checkout", "-q", "--", "README")

def push_file(clone, path, text, msg="up"):
    helpers.git(clone, "pull", "-q", "--rebase", "origin", "master")
    helpers.write(clone, path, text)
    helpers.git(clone, "add", path)
    helpers.git(clone, "commit", "-q", "-m", msg)
    helpers.git(clone, "push", "-q", "origin", "master")


# the guard asks git per commit, with names it can read back exactly
# Seen red before the fix (on 0e924dc):
#   FAIL: a path named @@x outside .fwx/: exit code: got 0, want 1 (origin moved)
#   FAIL: a non-ASCII document: exit code: got 1, want 0 (the line names the "\303\261"-quoted .fwx/ path)
#   FAIL: a pull merge of a teammate's code: exit code: got 1, want 0 (src/app.py is changed by commit <merge> ... outside .fwx/)
#   FAIL: a pushed phase removed: exit code: got 1, want 0 (the rebase onto origin/master stopped ... Please commit or stash them.)
#   FAIL: an ours merge under rebase.rebaseMerges=true: exit code: got 1, want 0
# and, with the guard on `--cc` and the rebase left without --no-rebase-merges:
#   FAIL: an ours merge under rebase.rebaseMerges=true: origin src/app.py: got '1', want '2'
helpers.write(ca, "@@x", "x\n")
helpers.git(ca, "add", "@@x")
helpers.git(ca, "commit", "-q", "-m", "at at")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "a\n")
origin_before = rev(bare, "master")
r = commit_docs(ca, "s-a")
clean("a path named @@x outside .fwx/", r, 1)
s.ok("a path named @@x outside .fwx/: the line names @@x", "@@x" in r.stderr, r.stderr)
s.eq("a path named @@x outside .fwx/: origin unchanged", rev(bare, "master"), origin_before)
helpers.git(ca, "reset", "-q", "--hard", "origin/master")

helpers.write(ca, "src/ñ.txt", "n\n")
helpers.git(ca, "add", "src/ñ.txt")
helpers.git(ca, "commit", "-q", "-m", "enye")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "a\n")
r = commit_docs(ca, "s-a")
clean("a non-ASCII code path outside .fwx/", r, 1)
s.ok("a non-ASCII code path outside .fwx/: the line names it as written", "src/ñ.txt" in r.stderr, r.stderr)
# stderr is utf-8 whatever the console's code page (red on b7f3eaa with PYTHONIOENCODING=cp1252: the line carries byte 0xF1, read back as U+FFFD)
r = helpers.fwx(ca, "docs", "commit", "-m", "docs", env=dict(NOSESSION, CLAUDE_CODE_SESSION_ID="s-a", PYTHONIOENCODING="cp1252"))
s.ok("a non-ASCII code path outside .fwx/: utf-8 on stderr under a cp1252 console", "src/ñ.txt" in r.stderr, r.stderr)
helpers.git(ca, "reset", "-q", "--hard", "origin/master")

helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notas-ñ.md", "ñ\n")
r = commit_docs(ca, "s-a")
clean("a non-ASCII document", r, 0)
s.ok("a non-ASCII document: on origin", "notas-ñ.md" in helpers.git(bare, "-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", "master"))

# a pull merge of a teammate's code: the merge is not pushed (the rebase flattens it), so it is not judged
push_file(cb, "src/app.py", "1\n")
helpers.git(ca, "pull", "-q", "--no-rebase", "origin", "master")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "merge\n")
helpers.git(ca, "add", ".fwx")
helpers.git(ca, "commit", "-q", "-m", "local docs")
push_file(cb, "src/app.py", "2\n")
helpers.git(ca, "fetch", "-q", "origin")
helpers.git(ca, "-c", "pull.rebase=false", "merge", "-q", "-m", "merge", "origin/master")
before = helpers.git(bare, "rev-parse", "master")
helpers.write(ca, ".fwx/milestones/v1/phases/42-auth/notes.md", "merge2\n")
r = commit_docs(ca, "s-a")
clean("a pull merge of a teammate's code", r, 0)
changed = helpers.git(bare, "diff", "--name-only", before.strip() + "..master").split()
s.ok("a pull merge of a teammate's code: only .fwx/ paths pushed", changed and all(p.startswith(".fwx/") for p in changed), changed)

# a phase removed after it was pushed: the deletion is committed too, then pushed
clean("A: phase new 2", st(ca, "phase", "new", "gone", "--issue", "VIT-77", session="s-a"), 0)
clean("A: docs commit before remove", commit_docs(ca, "s-a"), 0)
gone = [n for n in origin_phases(bare) if n.endswith("-gone")]
s.eq("a pushed phase removed: it is on origin first", len(gone), 1)
clean("A: phase remove", st(ca, "phase", "remove", ".fwx/milestones/v1/phases/" + (gone or ["x"])[0], session="s-a"), 0)
r = commit_docs(ca, "s-a")
clean("a pushed phase removed", r, 0)
s.ok("a pushed phase removed: gone from origin", not [n for n in origin_phases(bare) if n.endswith("-gone")], origin_phases(bare))

# rebase.rebaseMerges=true must not bring a merge back: A's `-s ours` merge keeps A's file, the rebase takes origin's
helpers.git(ca, "config", "rebase.rebaseMerges", "true")
push_file(cb, "src/app.py", "3\n")
helpers.git(ca, "fetch", "-q", "origin")
helpers.write(ca, ".fwx/p.md", "p\n")
helpers.git(ca, "add", ".fwx/p.md")
helpers.git(ca, "commit", "-q", "-m", "p")
helpers.git(ca, "-c", "pull.rebase=false", "pull", "-q", "-s", "ours", "origin", "master")
helpers.write(ca, ".fwx/p.md", "p2\n")
r = commit_docs(ca, "s-a")
clean("an ours merge under rebase.rebaseMerges=true", r, 0)
s.eq("an ours merge under rebase.rebaseMerges=true: origin src/app.py", helpers.git(bare, "show", "master:src/app.py").strip(), "3")
helpers.git(ca, "config", "--unset", "rebase.rebaseMerges")

# a project without `team` commits and does not push
bare0, c0, _ = team_world(team=False)
helpers.write(c0, ".fwx/milestones/v1/phases/01-x/notes.md", "n\n")
clean("no team: docs commit", commit_docs(c0, "s-0"), 0)
s.ok("no team: committed", rev(c0) != rev(bare0, "master"))
s.eq("no team: nothing pushed", helpers.git(bare0, "log", "--format=%s", "master").split("\n")[:1], ["toy"])

# ---- phase list / phase new --issue in a team project: fetch and fast-forward the default branch first -------------------
# Seen red before the code (neither command fetched):
#   FAIL: C sees A's and B's phases: got [], want ['42-auth', '43-pay']
# Negative controls, each seen failing against a variant of the code:
#   a pull that merges instead of fast-forwarding: FAIL: C's local commit kept unmerged: HEAD is a merge commit
#   a list that fetches in every project:          FAIL: solo project fetched: FETCH_HEAD exists
def fetched(repo):
    return os.path.exists(os.path.join(repo, ".git", "FETCH_HEAD"))


bare, ca, cb = team_world()
cc = os.path.join(helpers.mkdtemp("fwx-clone-"), "c")
helpers.git(os.path.dirname(cc), "clone", "-q", bare, cc)
who(cc, "cee@example.test", "Cy Cee")
clean("A: phase new", st(ca, "phase", "new", "auth", "--issue", "VIT-42", session="s-a"), 0)
clean("A: docs commit", commit_docs(ca, "s-a"), 0)
clean("B: phase new", st(cb, "phase", "new", "pay", "--issue", "VIT-43", session="s-b"), 0)
clean("B: docs commit", commit_docs(cb, "s-b"), 0)
r = st(cc, "phase", "list", "--json", session="s-c")
clean("C: phase list", r, 0)
rows = [(p["name"], p["author"]) for m in js(r.stdout).get("milestones", []) for p in m["phases"]]
s.eq("C sees A's and B's phases", [n for n, _ in rows], ["42-auth", "43-pay"])
s.eq("C's list names each author", [(a or "").split(" ")[0] for _, a in rows], [A, B])
s.ok("C: the line says what was pulled", "pulled 2 commit(s) from origin/master" in r.stderr, r.stderr)
s.eq("C is at origin's head", rev(cc), rev(bare, "master"))
r = st(cc, "phase", "list", session="s-c")
s.ok("C: a second list pulls nothing", "pulled" not in r.stderr + r.stdout, r.stderr)

push_file(ca, "README", "changed\n")
clean("A: another phase", st(ca, "phase", "new", "x", "--issue", "VIT-44", session="s-a"), 0)
clean("A: docs commit 2", commit_docs(ca, "s-a"), 0)
r = st(cc, "phase", "new", "y", "--issue", "VIT-44", session="s-c")
s.eq("C: phase new --issue of a number A took: exit code", r.returncode, 1)
s.ok("C: pulled before the number was checked", "pulled 2 commit(s)" in r.stderr and "44-x" in os.listdir(os.path.join(cc, ".fwx", "milestones", "v1", "phases")), r.stderr)


def clone_of(bare):
    d = os.path.join(helpers.mkdtemp("fwx-clone-"), "c")
    helpers.git(os.path.dirname(d), "clone", "-q", bare, d)
    who(d, "cee@example.test", "Cy Cee")
    return d


def refused(label, repo, want, hint):
    head = rev(repo)
    r = st(repo, "phase", "list", "--json", session="s-c")
    clean(label, r, 0)
    s.ok(label + ": one line with the command to run", len([l for l in r.stderr.splitlines() if hint in l]) == 1 and want in r.stderr, r.stderr)
    s.ok(label + ": it still lists what is on disk", isinstance(js(r.stdout), dict), r.stdout)
    return head


# another branch in the main checkout
c1 = clone_of(bare)
helpers.git(c1, "switch", "-q", "-c", "feat/x")
push_file(ca, "a1", "1\n")
head = refused("C on feat/x", c1, "feat/x", "git switch master")
s.eq("C on feat/x: nothing moved", rev(c1), head)
s.ok("C on feat/x: no file arrived", not os.path.exists(os.path.join(c1, "a1")))

# a local commit that is not on origin
c2 = clone_of(bare)
helpers.write(c2, "mine", "m\n")
helpers.git(c2, "add", "mine")
helpers.git(c2, "commit", "-q", "-m", "mine")
push_file(ca, "a2", "2\n")
head = refused("C with a local commit", c2, "origin", "git pull")
s.eq("C's local commit kept unmerged", (rev(c2), helpers.git(c2, "rev-list", "--min-parents=2", "HEAD").strip()), (head, ""))

# a local change git will not fast-forward over
c3 = clone_of(bare)
helpers.write(c3, "README", "mine\n")
push_file(ca, "README", "theirs\n")
head = refused("C with a conflicting change", c3, "git pull", "git pull")
s.eq("C's conflicting change untouched", (rev(c3), read(os.path.join(c3, "README"))), (head, b"mine\n"))

# origin unreachable
c4 = clone_of(bare)
helpers.git(c4, "remote", "set-url", "origin", os.path.join(helpers.mkdtemp("fwx-none-"), "no-such-repo"))
head = refused("C with origin unreachable", c4, "origin", "git pull")
s.eq("C unreachable: nothing moved", rev(c4), head)

# a bad value of another key stops the pull and nothing else (seen red: FAIL: C with a bad unrelated config value: exit code: got 2, want 0)
c5 = clone_of(bare)
helpers.write(c5, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"team": True, "check_timeout_s": 0}}) + "\n")
head = refused("C with a bad unrelated config value", c5, "check_timeout_s", "not pulled")
r = st(c5, "phase", "new", "cfg", "--issue", "VIT-77", session="s-c")
clean("C with a bad unrelated config value: phase new", r, 0)
s.ok("C with a bad unrelated config value: phase new made the folder", "77-cfg" in os.listdir(os.path.join(c5, ".fwx", "milestones", "v1", "phases")), r.stderr)

# outside a team project nothing is fetched
bare0, c0, _ = team_world(team=False)
s.ok("solo: no FETCH_HEAD before", not fetched(c0))
st(c0, "phase", "list", session="s-0")
s.ok("solo project fetched: FETCH_HEAD exists", not fetched(c0))
st(c0, "phase", "new", "q", session="s-0")
s.ok("solo project fetched by phase new: FETCH_HEAD exists", not fetched(c0))

# `phase find` in a team project: a teammate's phase is neither offered nor resolved
# Seen red before the fix:
#   FAIL: B: find A's phase: exit code: got 0, want 1
#   FAIL: B: find of no phase lists only B's: ... 42-auth
bare, ca, cb = team_world()
clean("A: phase new", st(ca, "phase", "new", "auth", "--issue", "VIT-42", session="s-a"), 0)
clean("A: docs commit", commit_docs(ca, "s-a"), 0)
clean("B: phase new", st(cb, "phase", "new", "db", "--issue", "VIT-43", session="s-b"), 0)
clean("B: docs commit", commit_docs(cb, "s-b"), 0)
r = st(cb, "phase", "find", "v1", "--phase", "42", session="s-b2")
clean("B: find A's phase", r, 1)
s.ok("B: find A's phase: the line names --take", "--take" in r.stderr, r.stderr)
r = st(cb, "phase", "find", "v1", "--phase", "99", session="s-b2")
clean("B: find no such phase", r, 1)
s.ok("B: find of no phase lists only B's", "43-db" in r.stderr and "42-auth" not in r.stderr, r.stderr)
r = st(cb, "phase", "find", "v1", "--phase", "43", session="s-b2")
clean("B: find B's own phase", r, 0)
r = st(cb, "phase", "find", "--phase", "43", session="s-b2")
s.ok("B: find without a milestone lists only B's", "42-auth" not in r.stderr, r.stderr)
r = st(ca, "phase", "find", "v1", "--phase", "42", session="s-a2")
clean("A: find A's own phase", r, 0)

# the team gate at every entry point (09.2 T7): the path form, a bound phase a teammate took, the lists
# Seen red on 0e924dc:
#   FAIL: B: find A's phase by path: exit code: got 0, want 1
#   FAIL: A: bound phase taken by B: exit code: got 0, want 1
#   FAIL: team session line names --issue: got '... (`fwx phase new SLUG` makes one)'
#   FAIL: B's list marks 43-db as yours: got False, want True
phases_b = os.path.join(cb, ".fwx", "milestones", "v1", "phases")
r = st(cb, "phase", "find", os.path.join(phases_b, "42-auth"), session="s-b2")
clean("B: find A's phase by path", r, 1)
s.ok("B: find A's phase by path: the line names A and --take", A in r.stderr and "--take" in r.stderr, r.stderr)
r = st(cb, "phase", "find", os.path.join(phases_b, "43-db"), session="s-b2")
clean("B: find B's own phase by path", r, 0)
r = st(cb, "phase", "list", session="s-b2")
lines = {l.split()[0].split("/")[1]: l for l in r.stdout.splitlines() if l.startswith("v1/")}
s.ok("B's list marks 43-db as yours", "(yours)" in lines.get("43-db", ""), r.stdout)
s.ok("B's list does not mark 42-auth as yours, and still names its author", "(yours)" not in lines.get("42-auth", "") and A in lines.get("42-auth", ""), r.stdout)
rows = {p["name"]: p.get("yours") for m in js(st(cb, "phase", "list", "--json", session="s-b2").stdout)["milestones"] for p in m["phases"]}
s.eq("B's json list: yours per phase", rows, {"42-auth": False, "43-db": True})
bare0, c0, _ = team_world(team=False)
clean("solo: phase new", st(c0, "phase", "new", "q", session="s-0"), 0)
r = st(c0, "phase", "list", session="s-0")
s.ok("solo: the list marks nothing as yours", "(yours)" not in r.stdout, r.stdout)
s.ok("solo: the json list has no yours key", all("yours" not in p for m in js(st(c0, "phase", "list", "--json", session="s-0").stdout)["milestones"] for p in m["phases"]))

# A's session is bound to 42-auth (phase new bound it); B takes it, A pulls: A is no longer on it
clean("A: bound before the take", st(ca, "phase", "find", session="s-a"), 0)
clean("B: attach --take", st(cb, "session", "attach", os.path.join(phases_b, "42-auth"), "--take", session="s-b2"), 0)
clean("B: docs commit of the take", commit_docs(cb, "s-b2"), 0)
helpers.git(ca, "pull", "-q", "--rebase", "origin", "master")
r = st(ca, "phase", "find", session="s-a")
clean("A: bound phase taken by B", r, 1)
s.ok("A: bound phase taken by B: the line names B", B in r.stderr, r.stderr)
r = st(ca, "session", "--json", session="s-a")
s.eq("A: session --json after the take: no phase_dir", js(r.stdout).get("phase_dir", "missing"), None)
r = st(ca, "session", session="s-a")
clean("A: session with no open phase", r, 1)
s.ok("team session line names --issue", "fwx phase new SLUG --issue KEY" in r.stderr, "got %r" % r.stderr)

# `phase new` in a team project needs a git identity
# Seen red before the fix: FAIL: team clone with no identity: phase new: exit code: got 0, want 1
bare, ca, cb = team_world()
who(ca, None)
before = sorted(os.listdir(os.path.join(ca, ".fwx", "milestones", "v1", "phases"))) if os.path.isdir(os.path.join(ca, ".fwx")) else []
r = st(ca, "phase", "new", "auth", "--issue", "VIT-42", session="s-a")
clean("team clone with no identity: phase new", r, 1)
s.ok("team clone with no identity: the line is the git config one", "git config user.email" in r.stderr, r.stderr)
s.ok("team clone with no identity: no folder", not os.path.isdir(os.path.join(ca, ".fwx", "milestones", "v1", "phases", "42-auth")), r.stderr)
who(ca, A, "Ann Ay")
r = st(ca, "phase", "new", "auth", "--issue", "VIT-42", session="s-a")
clean("team clone with an identity: phase new", r, 0)
s.eq("team clone with an identity: the author row", [l.split("\t")[3] for l in st(ca, "audit", r.stdout.strip(), "--kind", "author").stdout.splitlines()[1:]], [A + " Ann Ay VIT-42"])
bare0, c0, _ = team_world(team=False)
who(c0, None)
clean("solo clone with no identity: phase new", st(c0, "phase", "new", "q", session="s-0"), 0)

# ---- docs commit, phase list and phase new in a team project that keeps its documents on origin's fwx-docs (09.6 T2) -----------
# A clone is "set up" when its `.fwx/` is a worktree of fwx-docs locked with the reason `fwx documents`; every world below is made
# with plain git, never by fwx (the setup command is T3's). Seen red before the code (docs commit always ran the default-branch way):
#   FAIL: A: docs commit on the docs branch: exit code: got 1, want 0 (`.fwx/ is ignored in <root> (its history lives on the data side)`)
#   FAIL: B sees A's phase: got [], want ['42-auth']
# Against a version that commits in `.fwx/` but keeps the default-branch guard:
#   FAIL: A: code on the default branch, then docs commit: exit code: got 1, want 0 (`src/x is changed by commit ... outside .fwx/`)
# Against a docs commit that reads origin's place only in `_publish`:
#   FAIL: G refused under fwx-docs leaves no commit: G's HEAD moved
# Against a `_publish` that reads the place once before its retry loop:
#   FAIL: on race: origin's default branch holds .fwx/ (the rebased retry pushes the document beside the move)
# Against a plain push to fwx-docs:
#   FAIL: off race: origin has fwx-docs again (the plain push answers `* [new branch] HEAD -> fwx-docs`, the push with
#   --force-with-lease=refs/heads/fwx-docs:<tip> answers `! [rejected] HEAD -> fwx-docs (stale info)`)


def fwd(path):
    return path.replace("\\", "/")


def dw_world(on=True, docs_branch_on_origin=True):
    """A bare origin whose default branch holds no `.fwx/` (the team switch, and docs_branch when `on`, in .claude/fwx.json) and, when
    asked, a `fwx-docs` branch: an orphan branch with one empty commit, made with plain git."""
    project = {"team": True}
    if on:
        project["docs_branch"] = True
    seed = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": project}) + "\n"})
    bare = helpers.mkdtemp("fwx-bare-")
    helpers.git(bare, "init", "-q", "--bare", "-b", "master")
    helpers.git(seed, "push", "-q", bare, "master")
    if docs_branch_on_origin:
        helpers.git(seed, "checkout", "-q", "--orphan", "fwx-docs")
        helpers.git(seed, "rm", "-rqf", ".")
        helpers.git(seed, "commit", "-q", "--allow-empty", "-m", "fwx documents")
        helpers.git(seed, "push", "-q", bare, "fwx-docs")
    return bare


def dw_clone(bare, email, name, set_up=True, lock=True):
    d = os.path.join(helpers.mkdtemp("fwx-clone-"), "c")
    helpers.git(os.path.dirname(d), "clone", "-q", bare, d)
    who(d, email, name)
    if set_up:
        helpers.git(d, "worktree", "add", "-q", "--no-checkout", "-B", "fwx-docs", ".fwx", "origin/fwx-docs")
        helpers.git(os.path.join(d, ".fwx"), "reset", "-q", "--hard")
        if lock:
            helpers.git(d, "worktree", "lock", "--reason", "fwx documents", ".fwx")
        with open(os.path.join(d, ".git", "info", "exclude"), "a") as f:
            f.write("/.fwx/\n")
    return d


def docs_tree(bare, ref="fwx-docs", path="milestones/v1/phases"):
    try:
        return sorted(helpers.git(bare, "ls-tree", "-d", "--name-only", "%s:%s" % (ref, path)).split())
    except RuntimeError:
        return []


def hook(clone, body, name="pre-push"):
    """A hook of the clone that runs `body` the first time only (a file `fired` beside it says it ran)."""
    gitdir = os.path.join(clone, ".git")
    fired = fwd(os.path.join(gitdir, "fired"))
    helpers.write(gitdir, "hooks/" + name, "#!/bin/sh\nunset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX\n[ -e '%s' ] && exit 0\n: > '%s'\n%s\n" % (fired, fired, body), mode=0o755)
    return fired


bare = dw_world()
ca = dw_clone(bare, A, "Ann Ay")
cb = dw_clone(bare, B, "Bea Bee")
# F and F2 are cloned first: a head that publishes documents to the default branch would put .fwx/ in a later clone
cf = dw_clone(bare, "eff@example.test", "Ef Eff", set_up=False)
cf2 = dw_clone(bare, "eff@example.test", "Ef Eff", lock=False)
master0 = rev(bare, "master")
clean("A: phase new --issue on the docs branch", st(ca, "phase", "new", "auth", "--issue", "VIT-42", session="s-a"), 0)
r = commit_docs(ca, "s-a")
clean("A: docs commit on the docs branch", r, 0)
s.eq("A: origin's fwx-docs lists 42-auth", docs_tree(bare), ["42-auth"])
s.eq("A: origin's default branch did not move", rev(bare, "master"), master0)
rows = [(p["name"], p["author"]) for m in js(st(cb, "phase", "list", "--json", session="s-b").stdout).get("milestones", []) for p in m["phases"]]
s.eq("B sees A's phase", [n for n, _ in rows], ["42-auth"])
s.ok("B sees A as its author", rows and (rows[0][1] or "").startswith(A), rows)
s.eq("B: default branch not touched by the pull", rev(cb), master0)

helpers.write(ca, "src/x", "code\n")
helpers.git(ca, "add", "src/x")
helpers.git(ca, "commit", "-q", "-m", "code")
helpers.write(ca, ".fwx/notes.md", "n1\n")
clean("A: code on the default branch, then docs commit", commit_docs(ca, "s-a"), 0)
s.eq("A: origin's default branch unchanged after a local code commit", rev(bare, "master"), master0)
s.ok("A: src/x only local", "src/x" not in helpers.git(bare, "ls-tree", "-r", "--name-only", "master").split() and os.path.exists(os.path.join(ca, "src", "x")))
s.ok("A: the note is on fwx-docs", "notes.md" in helpers.git(bare, "ls-tree", "-r", "--name-only", "fwx-docs").split())
helpers.git(ca, "switch", "-q", "-c", "feat/x")
helpers.write(ca, ".fwx/notes2.md", "n2\n")
clean("A: docs commit with the main checkout on a code branch", commit_docs(ca, "s-a"), 0)
s.ok("A: the second note is on fwx-docs", "notes2.md" in helpers.git(bare, "ls-tree", "-r", "--name-only", "fwx-docs").split())
s.eq("A: still on feat/x", helpers.git(ca, "branch", "--show-current").strip(), "feat/x")
helpers.git(ca, "switch", "-q", "master")
r = st(cb, "phase", "find", "v1", "--phase", "42", session="s-b2")
clean("B: find A's phase", r, 1)
s.ok("B: find A's phase names A", A in r.stderr or "Ann Ay" in r.stderr, r.stderr)

# F: the setting on, `.fwx/` a plain folder (not set up): refused before a commit, the pull prints the line and lists from disk
helpers.write(cf, ".fwx/notes.md", "f\n")
head, ofd, om = rev(cf), rev(bare, "fwx-docs"), rev(bare, "master")
r = commit_docs(cf, "s-f")
clean("F: docs commit, not set up", r, 1)
s.ok("F: the line names fwx docs branch", "fwx docs branch" in r.stderr, r.stderr)
s.eq("F: HEAD and origin unchanged", (rev(cf), rev(bare, "fwx-docs"), rev(bare, "master")), (head, ofd, om))
r = st(cf, "phase", "list", "--json", session="s-f")
clean("F: phase list", r, 0)
s.ok("F: phase list prints the line", "fwx docs branch" in r.stderr, r.stderr)
s.ok("F: phase list lists from disk", isinstance(js(r.stdout), dict), r.stdout)
s.eq("F: the pull moved nothing", rev(cf), head)
# the same with `.fwx/` a worktree of fwx-docs that is not locked
helpers.write(cf2, ".fwx/notes.md", "f\n")
head = rev(cf2)
r = commit_docs(cf2, "s-f2")
clean("F2: docs commit, worktree not locked", r, 1)
s.ok("F2: the line names fwx docs branch", "fwx docs branch" in r.stderr, r.stderr)
s.eq("F2: HEAD and origin unchanged", (rev(cf2), rev(bare, "fwx-docs")), (head, ofd))

# G: the setting off (team on), origin holding fwx-docs
bare = dw_world(on=False)
cg = dw_clone(bare, "gee@example.test", "Gee Gee", set_up=False)
push_file(dw_clone(bare, "hal@example.test", "Hal Hal", set_up=False), "README", "moved\n")
helpers.write(cg, ".fwx/notes.md", "g\n")
head, ofd, om = rev(cg), rev(bare, "fwx-docs"), rev(bare, "master")
r = commit_docs(cg, "s-g")
clean("G: docs commit, the setting off while origin keeps its documents on fwx-docs", r, 1)
s.ok("G: the line names the README's procedure", "Moving the documents" in r.stderr, r.stderr)
s.eq("G refused under fwx-docs leaves no commit: HEAD and origin unchanged", (rev(cg), rev(bare, "fwx-docs"), rev(bare, "master")), (head, ofd, om))
r = st(cg, "phase", "list", "--json", session="s-g")
clean("G: phase list", r, 0)
s.ok("G: phase list prints the line", "Moving the documents" in r.stderr, r.stderr)
s.eq("G: its default branch did not move", rev(cg), head)

# the on race: G (setting off, origin without fwx-docs) publishes while the README's move lands on origin
bare = dw_world(on=False, docs_branch_on_origin=False)
cg = dw_clone(bare, "gee@example.test", "Gee Gee", set_up=False)
cm = dw_clone(bare, "mover@example.test", "Mo Ver", set_up=False)
clean("G: phase new", st(cg, "phase", "new", "pay", "--issue", "VIT-7", session="s-g"), 0)
fired = hook(cg, "cd '%s' && git commit -q --allow-empty -m move && git push -q --atomic origin \"$(git commit-tree \"$(git mktree </dev/null)\" -m 'fwx documents')\":refs/heads/fwx-docs HEAD:refs/heads/master" % fwd(cm))
r = commit_docs(cg, "s-g")
s.ok("on race: the hook fired", os.path.exists(fired))
clean("on race: G's docs commit", r, 1)
s.ok("on race: G says nothing was pushed", "nothing was pushed" in r.stderr, r.stderr)
s.eq("on race: origin's default branch holds no .fwx/", helpers.git(bare, "ls-tree", "--name-only", "master").split(), [".claude", "README"])
s.eq("on race: origin's fwx-docs lacks G's document", docs_tree(bare), [])

# the off race: A (set up) publishes while origin's fwx-docs is deleted
bare = dw_world()
ca = dw_clone(bare, A, "Ann Ay")
clean("A: phase new", st(ca, "phase", "new", "auth", "--issue", "VIT-42", session="s-a"), 0)
fired = hook(ca, "git --git-dir='%s' update-ref -d refs/heads/fwx-docs" % fwd(bare))
r = commit_docs(ca, "s-a")
s.ok("off race: the hook fired", os.path.exists(fired))
clean("off race: A's docs commit", r, 1)
s.eq("off race: origin has no fwx-docs", subprocess.run(["git", "--git-dir", bare, "rev-parse", "-q", "--verify", "refs/heads/fwx-docs"], capture_output=True).returncode, 1)

s.done()
