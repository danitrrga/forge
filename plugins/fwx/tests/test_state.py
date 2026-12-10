#!/usr/bin/env python3
r"""lib/fwx/state.py, the core: where `.fwx/` is, its subproject, milestone, phase and subphase folders, the session
file, and the TSV writer (the single writer of audit.tsv).

Seen red before state.py existed (the file was not there):
  ImportError: cannot import name 'state' from 'fwx' (lib/fwx/__init__.py)

Controls, each seen red on a copy of the repo with state.py changed in one place (128 checks each, first FAIL line shown):
  - plan_root resolved against the cwd's top level, not the main checkout (the plan's control; the run is cut after the
    plan_root section because later sections build on it):
      FAIL: plan_root from a subfolder of a linked worktree is <main>/.fwx: got '<wt>/feature/.fwx', want '<main>/.fwx'
  - plan_root always the main checkout (the variant's control):
      FAIL: protected + tracked: plan_root from the session worktree is <wt>/.fwx: got '<main>/.fwx', want '<wt>/phase-branch/.fwx'
  - the variant taken without the protection signal / without `.fwx/` being tracked:
      FAIL: not protected + tracked: stays <main>/.fwx: got '<wt>/phase-branch/.fwx', want '<main>/.fwx'
      FAIL: protected + not tracked: stays <main>/.fwx: got '<wt>/other/.fwx', want '<main>/.fwx'
  - no support validation:
      FAIL: support 'maybe' raises StateError (row with support 'maybe' was written): returned 'D3'
      FAIL: support 'maybe': the file is byte for byte the same: got b'date\tid\t...
  - no cell cleaning / cleaning without the quote:
      FAIL: tab, newline and CR become spaces: got {'a': 't', 'b': 'ab'}, want {'a': 't ab', 'b': 'line break  and cr'}
      FAIL: a leading = gets a quote: got '=1+1', want "'=1+1"
  - stage without sha not filled in:
      FAIL: stage without sha writes the HEAD of the repo (sha empty, expected <HEAD>): got '', want '<HEAD>'
  - subphases in alphabetical order:
      FAIL: subphases: 03.2-b before 03.10-c, folders NN.M-slug only: got ['03.1-a', '03.10-c', '03.2-b'], want [...]
  - phases pattern `^\d+(\.\d+)?-` (NN and NN.M only), and phases in alphabetical order:
      FAIL: phases: numeric tuple order, NN, NN.M and NN.M.K: got ['03-x', '12.2-a', '12.3-c', '12.10-d'], want ['03-x', '12.2-a', '12.2.1-b', ...]
      FAIL: phases: numeric tuple order, NN, NN.M and NN.M.K: got ['03-x', '12.10-d', '12.2-a', '12.2.1-b', '12.3-c'], want [...]
  - has_subprojects always false, and always true (both directions):
      FAIL: has_subprojects: true with a subfolder
      FAIL: has_subprojects: false when subprojects/ is empty
  - open_phases keeps a closed phase, and keeps a cancelled one:
      FAIL: open_phases: not closed, not cancelled, a new phase is open, a reopened one too: got ['01-done', '02-new', ...]
  - the session file in the worktree's own git dir instead of the common dir:
      FAIL: a session written from a worktree lands in the main checkout's git dir: <main>/.git/fwx/sessions/s1.json
  - no kind check, no stage-word check, evidence accepted without a sha, no supersedes check, no header check, a session
    phase outside `.fwx/` accepted, a path-like session id accepted, next_report always 1, milestones in lexical order,
    resolve never picking the only open phase: each fails the check named by its label ("a kind outside AUDIT_KINDS: returned
    None", "evidence without a sha: returned None", "supersedes an id that does not exist: returned 'D3'", "append_row against
    a file with another header: returned None", "write_session with a phase outside .fwx: returned None", "a session id that is
    a path: returned '../evil'", "next_report is the first free number: got 'report-1.md', want 'report-2.md'", "milestones in
    numeric order...: got ['v1', 'v10', 'v2']", "resolve without a binding returns the only open phase: got (None, [...])").
  - header and row in two os.write calls:
      FAIL: first write (header and row): os.write calls: got 2, want 1

U3 (new_milestone, new_phase, new_subphase, cancel_phase, check_state, check_report; 236 checks). Seen red before the code
existed, on state.py as of U1:
  AttributeError: module 'fwx.state' has no attribute '_read_template'   (the test hooks that reader to learn which templates are copied)
Controls, each seen red on a copy with state.py (or a template) changed in one place; first FAIL lines shown:
  - mkdir with exist_ok=True: the second "a" would share 01-a; here the exclusive create of context.md stops it:
      FileExistsError: [Errno 17] File exists: '<toy>/.fwx/milestones/v1/phases/01-a/context.md'
  - no look at the numbers in use (the stale-listing case, another slug):
      FAIL: new_phase: a stale listing (number 1 taken, slug differs) tries the next, never two phases with one number: got '02-a', want '03-a'
  - cancel_phase deleting the parent:
      FAIL: cancel_phase: neighbour phase 02-b missing
  - cancel_phase without the premortem.md / plan.md refusal:
      FAIL: cancel_phase refuses once premortem.md exists: returned None
  - cancel_phase not unbinding sessions:
      FAIL: cancel_phase unbinds the session that pointed to it, keeping its subproject: got ({'subproject': None, 'phase_dir': '.fwx/milestones/v1/phases/01-a'}, ...)
  - cancel_phase accepting any folder: the run crashes (FileNotFoundError: '<tmp>' -> '<toy>/.fwx/milestones/v1/phases/20-link') after deleting src/01-x
  - check_report without the sha search, and with the first evidence row instead of the last:
      FAIL: check_report: a report without the evidence sha is an error (report without evidence sha passed): []
      FAIL: check_report: the full sha of the last evidence row passes: got (['<tmp>/report-1.md does not cite the sha of the last evidence row (ffffffffffff)'], []), want ([], [])
  - the length never warning / the length an error:
      FAIL: check_state: 112 lines warns, no error: got ([], []), want ([], ['112 lines, target 100'])
      FAIL: check_report: 41 lines is a warning, not an error: got (['41 lines, target 40'], []), want ([], ['41 lines, target 40'])
  - the leading referent comment kept in a copy:
      FAIL: a copied template loses its leading referent comment line (context.md): <!-- referent: none, own text: ...
  - TSV headers not written at creation:
      FAIL: new_phase: audit.tsv holds exactly its header: got '', want 'date\tkind\tsha\t...'
  - no PROJECT.md (FileNotFoundError, the test reads it), no fallback to the session's subproject
    (FAIL: new_phase without --subproject keeps the session's subproject ...), session not bound
    (FAIL: new_phase binds the session (from the environment): got None, ...), next number not highest + 1
    ("got '06-n', want '08-n'"), subphase number taken like a phase's ("got ('03.1-a', '03.4-b'), want ('03.1-a', '03.2-b')"),
    new_milestone overwriting (raised FileExistsError, not StateError), slug not validated (9 FAILs, "bad slug '': returned ...").
  - templates: a trailing comma in plan.md's JSON ("FAIL: templates/phase/plan.md: frontmatter is JSON: templates/phase/plan.md:
    frontmatter is not JSON"), a heading dropped from postmortem.md ("the section headings of 3.3, in order: got [...]"), a
    copied template renamed (StateError: the template <tmp>/templates/phase/context.md cannot be read ...).
"""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import config, state  # noqa: E402

for k in [k for k in os.environ if k.startswith("GIT_")]:  # a hook run exports GIT_DIR: not for these toy repos
    del os.environ[k]
for k in helpers.SESSION_VARS:
    os.environ.pop(k, None)
os.environ.update(helpers.GIT_ENV)  # fwx reads the git identity in this process: not the machine's

s = helpers.Suite()

# fwx.state imports without fcntl, as on Windows, where the module does not exist (every fwx command imports state). Seen red on master
# with `import fcntl` and `_folder_lock` in state.py:
#   FAIL: fwx.state imports with fcntl blocked (as on Windows): exit code (stderr '...lib/fwx/state.py", line 20, in <module>\n    import fcntl\nModuleNotFoundError: Standard library module 'fcntl' was not found\n'): got 1, want 0
r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.modules['fcntl'] = None; sys.path.insert(0, %r); import fwx.state" % os.path.join(helpers.ROOT, "lib")],
                   capture_output=True, text=True)
s.eq("fwx.state imports with fcntl blocked (as on Windows): exit code (stderr %r)" % r.stderr[-200:], r.returncode, 0)

# Every module of fwx imports with fcntl blocked: locks and pid checks go through fwx.sysutil. Seen red with run.py's, verify.py's and
# cleanup.py's own `import fcntl` (and on Windows itself, where this file's own `from fwx.core import verify` failed the same way):
#   FAIL: every fwx module imports with fcntl blocked (43 modules): got ['fwx.commands.verify', 'fwx.commands.wave', 'fwx.core.verify',
#   'fwx.execute.cleanup', 'fwx.execute.facts', 'fwx.execute.integrate', 'fwx.execute.prepare', 'fwx.execute.review', 'fwx.execute.run'], want []
LIB = os.path.join(helpers.ROOT, "lib")
MODULES = sorted(os.path.relpath(os.path.join(d, n), LIB)[:-3].replace(os.sep, ".").replace(".__init__", "")
                 for d, _, ns in os.walk(os.path.join(LIB, "fwx")) for n in ns if n.endswith(".py"))
IMPORT_ALL = """import importlib, sys
sys.modules['fcntl'] = None
sys.path.insert(0, sys.argv[1])
for m in sys.argv[2:]:
    try:
        importlib.import_module(m)
    except ImportError:
        print(m)
"""
r = subprocess.run([sys.executable, "-I", "-c", IMPORT_ALL, LIB] + MODULES, capture_output=True, text=True)
s.ok("every fwx module is looked at (%d found)" % len(MODULES), len(MODULES) >= 40 and "fwx.execute.run" in MODULES)
s.eq("every fwx module imports with fcntl blocked (%d modules)" % len(MODULES), r.stdout.split(), [])


def refuses(label, fn, needle=None):
    """fn raises StateError (whose message holds `needle`); anything else, or nothing, is a FAIL."""
    try:
        r = fn()
    except state.StateError as e:
        return s.ok(label, needle is None or needle in str(e), "message %r lacks %r" % (str(e), needle))
    except Exception as e:  # noqa: BLE001
        return s.ok(label, False, "raised %s, not StateError: %s" % (type(e).__name__, e))
    return s.ok(label, False, "returned %r" % (r,))


def read(p):
    with open(p, "rb") as f:
        return f.read()


def jread(p):
    try:
        return json.loads(read(p))
    except (OSError, ValueError):
        return None


def mk(*parts):
    p = os.path.join(*parts)
    os.makedirs(p, exist_ok=True)
    return p


def rel(p, base):
    return os.path.relpath(str(p), base).replace(os.sep, "/")  # the session file stores it with / on every OS


def shown(path):
    """`path` relative to the plugin for a message, or as it is on another drive (a Windows runner keeps its temp dir on D:)."""
    try:
        return rel(path, helpers.ROOT)
    except ValueError:
        return str(path)


# ---- plan_root: against the main checkout -------------------------------------------------------------------------
main = helpers.toy_repo()
wt = helpers.add_worktree(main, "feature")
sub = mk(wt, "deep", "er")
s.eq("plan_root from the main checkout", str(state.plan_root(cwd=main)), os.path.join(main, ".fwx"))
s.eq("plan_root from a subfolder of a linked worktree is <main>/.fwx",
     str(state.plan_root(cwd=sub)), os.path.join(main, ".fwx"))
s.eq("plan_root from the worktree root", str(state.plan_root(cwd=wt)), os.path.join(main, ".fwx"))
s.ok("plan_root creates nothing", not os.path.exists(os.path.join(main, ".fwx")) and not os.path.exists(os.path.join(wt, ".fwx")))
try:
    state.plan_root(cwd=helpers.mkdtemp_nogit())
    s.ok("plan_root outside a git repository raises", False, "returned")
except state.config.ConfigError as e:
    s.ok("plan_root outside a git repository raises ConfigError naming the folder", "not in a git repository" in str(e))

# ---- plan_root, the protected-default-branch variant ---------------------------------------------------------------
# `.fwx/` is tracked and the project says the default branch is protected: the session's worktree holds the live copy.
pmain = helpers.toy_repo({"README": "toy\n", ".fwx/PROJECT.md": "# toy\n"})
pwt = helpers.add_worktree(pmain, "phase-branch")
psub = mk(pwt, "src")
helpers.write(pmain, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"default_branch_protected": True}}))
s.eq("protected + tracked: plan_root from the session worktree is <wt>/.fwx",
     str(state.plan_root(cwd=pwt)), os.path.join(pwt, ".fwx"))
s.eq("protected + tracked: from a subfolder of the session worktree", str(state.plan_root(cwd=psub)), os.path.join(pwt, ".fwx"))
s.eq("protected + tracked: from the main checkout itself", str(state.plan_root(cwd=pmain)), os.path.join(pmain, ".fwx"))
helpers.write(pmain, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"default_branch_protected": False}}))
s.eq("not protected + tracked: stays <main>/.fwx", str(state.plan_root(cwd=pwt)), os.path.join(pmain, ".fwx"))
os.remove(os.path.join(pmain, ".claude", "fwx.json"))
s.eq("no signal at all (no fwx.json): stays <main>/.fwx", str(state.plan_root(cwd=pwt)), os.path.join(pmain, ".fwx"))
helpers.write(pmain, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"default_branch_protected": True}}))
umain = helpers.toy_repo()  # protected, but `.fwx/` is not tracked: the main checkout keeps it
uwt = helpers.add_worktree(umain, "other")
helpers.write(umain, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"default_branch_protected": True}}))
s.eq("protected + not tracked: stays <main>/.fwx", str(state.plan_root(cwd=uwt)), os.path.join(umain, ".fwx"))

# ---- subprojects, scope_root ----------------------------------------------------------------------------------------
sp = helpers.toy_repo()
root = os.path.join(sp, ".fwx")
s.ok("has_subprojects: false when .fwx/ is missing", state.has_subprojects(root) is False)
mk(root)
s.ok("has_subprojects: false when subprojects/ is missing", state.has_subprojects(root) is False)
mk(root, "subprojects")
s.ok("has_subprojects: false when subprojects/ is empty", state.has_subprojects(root) is False)
helpers.write(root, "subprojects/README", "a file is not a subproject\n")
s.ok("has_subprojects: a file in subprojects/ is not an entry", state.has_subprojects(root) is False)
mk(root, "subprojects", "web")
mk(root, "subprojects", "api")
s.ok("has_subprojects: true with a subfolder", state.has_subprojects(root) is True)
s.eq("subprojects lists the subfolders, sorted", state.subprojects(root), ["api", "web"])
s.eq("subprojects of a root with none", state.subprojects(os.path.join(sp, "nothing")), [])
s.eq("scope_root without subproject is the root", str(state.scope_root(root)), root)
s.eq("scope_root of a subproject", str(state.scope_root(root, "web")), os.path.join(root, "subprojects", "web"))
refuses("scope_root refuses a path in the subproject name", lambda: state.scope_root(root, "../x"))
refuses("scope_root refuses a slash in the subproject name", lambda: state.scope_root(root, "a/b"))

# ---- milestones -------------------------------------------------------------------------------------------------------
scope = mk(sp, "ms")
s.eq("milestones of a scope with none", state.milestones(scope), [])
s.eq("current_milestone of a scope with none", state.current_milestone(scope), None)
for m in ("v2", "v10", "v1"):
    mk(scope, "milestones", m)
mk(scope, "milestones", "notes")
helpers.write(scope, "milestones/v3", "a file\n")
s.eq("milestones in numeric order, only vN folders", state.milestones(scope), ["v1", "v2", "v10"])
s.eq("current_milestone is the highest number (v10, not v2)", state.current_milestone(scope), "v10")

# ---- phases, subphases ----------------------------------------------------------------------------------------------
ph = mk(sp, "ph")
pdir = os.path.join(ph, "milestones", "v1", "phases")
for n in ("12.10-d", "12.3-c", "12.2.1-b", "12.2-a", "03-x"):
    mk(pdir, n)
mk(pdir, "notes")
mk(pdir, "7-")
helpers.write(pdir, "05-file", "a file\n")
got = [os.path.basename(str(p)) for p in state.phases(ph, "v1")]
s.eq("phases: numeric tuple order, NN, NN.M and NN.M.K", got, ["03-x", "12.2-a", "12.2.1-b", "12.3-c", "12.10-d"])
s.eq("phases of a milestone that does not exist", state.phases(ph, "v9"), [])
s.ok("phases returns Paths under the milestone", all(os.path.dirname(str(p)) == pdir for p in state.phases(ph, "v1")))
refuses("phases refuses a milestone name that climbs out", lambda: state.phases(ph, "../v1"))
x = mk(pdir, "03-x")
for n in ("03.10-c", "03.2-b", "03.1-a"):
    mk(x, n)
mk(x, "research")
mk(x, "3-nodot")
got = [os.path.basename(str(p)) for p in state.subphases(x)]
s.eq("subphases: 03.2-b before 03.10-c, folders NN.M-slug only", got, ["03.1-a", "03.2-b", "03.10-c"])
s.eq("subphases of a phase with none", state.subphases(mk(pdir, "12.3-c")), [])

# ---- phase_paths ------------------------------------------------------------------------------------------------------
pp = state.phase_paths(x)
s.eq("phase_paths keys", sorted(pp), sorted(["context", "research", "demo", "premortem", "plan", "postmortem",
                                              "audit"]))
s.eq("phase_paths names", {k: os.path.basename(str(v)) for k, v in pp.items()},
     {"context": "context.md", "research": "research", "demo": "demo",
      "premortem": "premortem.md", "plan": "plan.md", "postmortem": "postmortem.md",
      "audit": "audit.tsv"})
s.ok("phase_paths values are Paths inside the folder", all(os.path.dirname(str(v)) == x for v in pp.values()))
s.ok("phase_paths creates nothing", not os.path.exists(os.path.join(x, "context.md")))

# ---- append_row / read_rows, the cell cleaning ----------------------------------------------------------------------
tw = helpers.mkdtemp("fwx-tsv-")
f = os.path.join(tw, "t.tsv")
state.append_row(f, ("a", "b"), ["plain", "x"])
s.eq("header on the first write, then the row", read(f), b"a\tb\nplain\tx\n")
state.append_row(f, ("a", "b"), {"b": "dict", "a": "keyed"})
s.eq("a dict of values is placed by column", state.read_rows(f)[1], {"a": "keyed", "b": "dict"})
state.append_row(f, ("a", "b"), ["t\tab", "line\nbreak\r\nand cr"])
state.append_row(f, ("a", "b"), ["=1+1", "ok"])
state.append_row(f, ("a", "b"), ["+x", "-y"])
state.append_row(f, ("a", "b"), ["@z", '"q'])
state.append_row(f, ("a", "b"), [-9, 0])
rows = state.read_rows(f)
s.eq("tab, newline and CR become spaces", rows[2], {"a": "t ab", "b": "line break  and cr"})
s.eq("a leading = gets a quote", rows[3]["a"], "'=1+1")
s.eq("a leading + - @ \" each get a quote", [rows[4]["a"], rows[4]["b"], rows[5]["a"], rows[5]["b"]],
     ["'+x", "'-y", "'@z", "'\"q"])
s.eq("a number is not a formula: int -9 stays -9", rows[6], {"a": "-9", "b": "0"})
lines = read(f).decode().split("\n")
s.eq("every row is one line with one fewer tab than the columns", [l.count("\t") for l in lines[:-1]], [1] * 8)
s.eq("read_rows of a missing file", state.read_rows(os.path.join(tw, "nope.tsv")), [])
before = read(f)
refuses("append_row with the wrong cell count", lambda: state.append_row(f, ("a", "b"), ["only one"]))
refuses("append_row against a file with another header", lambda: state.append_row(f, ("a", "c"), ["1", "2"]), "header")
s.eq("a refused append leaves the file byte for byte", read(f), before)
refuses("append_row into a folder that does not exist", lambda: state.append_row(os.path.join(tw, "no", "t.tsv"), ("a",), ["1"]))
# one os.write per row, header included (the row is one record: a concurrent writer cannot split it)
real_write, calls = os.write, []
os.write = lambda fd, data: (calls.append(data), real_write(fd, data))[1]
try:
    f2 = os.path.join(tw, "one.tsv")
    state.append_row(f2, ("a", "b"), ["1", "2"])
    first = len(calls)
    state.append_row(f2, ("a", "b"), ["3", "4"])
    second = len(calls) - first
finally:
    os.write = real_write
s.eq("first write (header and row): os.write calls", first, 1)
s.eq("later write: os.write calls", second, 1)
# A TSV stays LF on every system: one made with its header (as a phase folder's are) and one append_row creates. Seen red on Windows 11,
# where the text-mode write of the header and the default (text) mode of os.open wrote CRLF:
#   fwx.state.StateError: ...\fwx-tsv-0u28cwzo\t.tsv has the header 'a\tb\r', not 'a\tb'   (at the earlier dict-row append of this section)
for name, make in (("made.tsv", lambda p: state._new_tsv(p, ("a", "b"))), ("appended.tsv", lambda p: None)):
    p = os.path.join(tw, name)
    make(p)
    try:
        state.append_row(p, ("a", "b"), ["1", "2"])
        state.append_row(p, ("a", "b"), ["3", "4"])
    except state.StateError as e:
        s.ok("%s: two appends: raised StateError: %s" % (name, e), False)
        continue
    s.eq("%s: LF only, the header once" % name, read(p), b"a\tb\n1\t2\n3\t4\n")
# many threads appending: no row is torn
f3 = os.path.join(tw, "many.tsv")
state.append_row(f3, ("w", "i", "pad"), ["-", "-", "p" * 300])  # the header exists: see append_row's docstring


def burst(n):
    for i in range(40):
        state.append_row(f3, ("w", "i", "pad"), [str(n), str(i), "p" * 300])


ts = [threading.Thread(target=burst, args=(n,)) for n in range(6)]
[t.start() for t in ts]
[t.join() for t in ts]
rows = state.read_rows(f3)
s.eq("6 threads x 40 rows: every row arrived whole", len(rows) - 1, 240)
s.ok("6 threads x 40 rows: no torn row", all(len(r["pad"]) == 300 for r in rows[1:]))
s.eq("6 threads x 40 rows: one header", sum(1 for l in read(f3).decode().split("\n") if l.startswith("w\ti\t")), 1)

# ---- append_audit, last_stage ----------------------------------------------------------------------------------------
ar = helpers.toy_repo()
head = helpers.git(ar, "rev-parse", "HEAD").strip()
ad = mk(ar, ".fwx", "milestones", "v1", "phases", "01-a")
aud = os.path.join(ad, "audit.tsv")
s.eq("last_stage without an audit.tsv", state.last_stage(ad), None)
state.append_audit(ad, "stage", "executing go", cwd=ar)
rows = state.read_rows(aud)
s.eq("stage without sha writes the HEAD of the repo (sha empty, expected <HEAD>)", rows[0]["sha"], head)
s.eq("the kind and the detail are kept", (rows[0]["kind"], rows[0]["detail"]), ("stage", "executing go"))
s.eq("header is the audit columns", read(aud).decode().split("\n")[0], "\t".join(state.AUDIT_COLUMNS))
s.eq("last_stage is the first word of the last stage row", state.last_stage(ad), "executing")
state.append_audit(ad, "round", "fix round 1", rc=0)
state.append_audit(ad, "evidence", "checks", rc=1, sha="abc1234")
s.eq("round and evidence rows do not change last_stage", state.last_stage(ad), "executing")
rows = state.read_rows(aud)
s.eq("evidence keeps its sha and rc", (rows[2]["sha"], rows[2]["rc"]), ("abc1234", "1"))
s.eq("round needs no sha: empty", rows[1]["sha"], "")
state.append_audit(ad, "stage", "reviewing", sha="deadbee")
s.eq("an explicit sha is kept on a stage row", state.read_rows(aud)[3]["sha"], "deadbee")
state.append_audit(ad, "stage", "closed", cwd=ar)
s.eq("last_stage follows the last stage row", state.last_stage(ad), "closed")
s.eq("cwd=None takes the current directory's HEAD: a stage from inside the repo",
     (lambda: (os.chdir(ar), state.append_audit(ad, "stage", "executing again"), state.read_rows(aud)[-1]["sha"])[2])(), head)
os.chdir(helpers.ROOT)
state.append_audit(ad, "round", "a\tb\nc =x", rc="-1")
s.eq("audit cells are cleaned", state.read_rows(aud)[-1]["detail"], "a b c =x")
before = read(aud)
refuses("stage with an empty detail", lambda: state.append_audit(ad, "stage", "", cwd=ar))
refuses("stage with a detail that does not start with a stage word", lambda: state.append_audit(ad, "stage", "Executing go", cwd=ar), "stage")
refuses("stage with a detail starting with a digit", lambda: state.append_audit(ad, "stage", "2 go", cwd=ar))
refuses("stage with a detail starting with a space", lambda: state.append_audit(ad, "stage", " executing", cwd=ar))
refuses("evidence without a sha", lambda: state.append_audit(ad, "evidence", "checks", rc=0), "sha")
refuses("evidence with an empty sha", lambda: state.append_audit(ad, "evidence", "checks", sha=""), "sha")
refuses("stage without a sha outside a repository",
        lambda: state.append_audit(ad, "stage", "executing", cwd=helpers.mkdtemp_nogit()), "HEAD")
refuses("a kind outside AUDIT_KINDS", lambda: state.append_audit(ad, "note", "hello"), "note")
s.eq("every refusal left audit.tsv byte for byte", read(aud), before)
nf = mk(ar, "other-dir")
refuses("an unknown kind writes no file", lambda: state.append_audit(nf, "bogus", "x"))
s.ok("an unknown kind: audit.tsv was not created", not os.path.exists(os.path.join(nf, "audit.tsv")))
s.eq("AUDIT_KINDS", state.AUDIT_KINDS, ("evidence", "stage", "round", "author"))
s.eq("AUDIT_COLUMNS", state.AUDIT_COLUMNS, ("date", "kind", "sha", "detail", "rc"))

# ---- open_phases ------------------------------------------------------------------------------------------------------
op = helpers.mkdtemp("fwx-open-")
phd = os.path.join(op, "milestones", "v1", "phases")
for n, stages in (("01-done", ["executing", "closed"]), ("02-new", []), ("03-live", ["executing"]),
                  ("04-dropped", ["discuss", "cancelled"]), ("05-reopened", ["closed", "executing"])):
    d = mk(phd, n)
    for st in stages:
        state.append_audit(d, "stage", st, sha="abc1234")
mk(op, "milestones", "v0", "phases", "01-old")  # an older milestone is not looked at
state.append_audit(os.path.join(op, "milestones", "v0", "phases", "01-old"), "stage", "executing", sha="abc1234")
got = [os.path.basename(str(p)) for p in state.open_phases(op)]
s.eq("open_phases: not closed, not cancelled, a new phase is open, a reopened one too", got, ["02-new", "03-live", "05-reopened"])
s.eq("open_phases of an empty scope", state.open_phases(mk(op, "empty")), [])

# ---- session ids and the session file -------------------------------------------------------------------------------
s.eq("session_id explicit wins", state.session_id("abc"), "abc")
os.environ["CLAUDE_CODE_SESSION_ID"] = "from-env"
s.eq("session_id from CLAUDE_CODE_SESSION_ID", state.session_id(), "from-env")
s.eq("explicit beats the environment", state.session_id("x1"), "x1")
del os.environ["CLAUDE_CODE_SESSION_ID"]
s.eq("session_id with neither", state.session_id(), None)
refuses("a session id that is a path", lambda: state.session_id("../evil"))

sm = helpers.toy_repo()
sw = helpers.add_worktree(sm, "sess")
swsub = mk(sw, "a", "b")
s.eq("read_session before any write", state.read_session(cwd=sm, session="s1"), None)
s.eq("read_session without a session id", state.read_session(cwd=sm), None)
phase = mk(sm, ".fwx", "milestones", "v1", "phases", "01-a")
state.write_session(cwd=swsub, session="s1", subproject="web", phase_dir=phase)
fpath = os.path.join(sm, ".git", "fwx", "sessions", "s1.json")
s.ok("a session written from a worktree lands in the main checkout's git dir", os.path.isfile(fpath), fpath)
s.eq("the file holds exactly {subproject, phase_dir}", jread(fpath),
     {"subproject": "web", "phase_dir": ".fwx/milestones/v1/phases/01-a"})
s.eq("the session read from the main checkout", state.read_session(cwd=sm, session="s1"),
     {"subproject": "web", "phase_dir": ".fwx/milestones/v1/phases/01-a"})
s.eq("the session read from another worktree folder", state.read_session(cwd=swsub, session="s1")["subproject"], "web")
s.ok("nothing .fwx or fwx-state is written in the worktree", not os.path.exists(os.path.join(sw, ".fwx")))
s.eq("no temp file is left next to the session", sorted(os.listdir(os.path.dirname(fpath))) if os.path.isdir(os.path.dirname(fpath)) else None, ["s1.json"])
state.write_session(cwd=sm, session="s1", subproject=None, phase_dir=None)
s.eq("a root session with no phase is two nulls", jread(fpath), {"subproject": None, "phase_dir": None})
os.environ["CLAUDE_CODE_SESSION_ID"] = "s2"
state.write_session(cwd=sm, subproject=None, phase_dir=phase)
s.ok("write_session takes the id from the environment", os.path.isfile(os.path.join(sm, ".git", "fwx", "sessions", "s2.json")))
del os.environ["CLAUDE_CODE_SESSION_ID"]
refuses("write_session without a session id", lambda: state.write_session(cwd=sm, subproject=None, phase_dir=phase), "session")
refuses("write_session with a phase outside .fwx", lambda: state.write_session(cwd=sm, session="s3", subproject=None, phase_dir=helpers.mkdtemp("fwx-out-")))
helpers.write(os.path.dirname(fpath), "s1.json", "{not json")
refuses("a corrupt session file", lambda: state.read_session(cwd=sm, session="s1"), "s1.json")

# ---- resolve ----------------------------------------------------------------------------------------------------------
rm = helpers.toy_repo()
rw = helpers.add_worktree(rm, "res")
r0 = state.resolve(cwd=rw, session="r1")
s.eq("resolve with nothing in .fwx", (r0["main_checkout"], r0["plan_root"], r0["has_subprojects"], r0["subproject"],
                                       r0["milestone"], r0["phase_dir"], r0["subphases"], r0["candidates"]),
     (rm, os.path.join(rm, ".fwx"), False, None, None, None, [], []))
a = mk(rm, ".fwx", "milestones", "v1", "phases", "01-a")
b = mk(rm, ".fwx", "milestones", "v2", "phases", "01-b")
c = mk(rm, ".fwx", "milestones", "v2", "phases", "02-c")
state.append_audit(c, "stage", "executing", sha="abc1234")
r1 = state.resolve(cwd=rw, session="r1")
s.eq("resolve: the current milestone is the highest", r1["milestone"], "v2")
s.eq("resolve with two open phases and no binding: candidates named, no phase", (r1["phase_dir"], r1["candidates"]), (None, [b, c]))
state.append_audit(b, "stage", "closed", sha="abc1234")
r2 = state.resolve(cwd=rw, session="r1")
s.eq("resolve without a binding returns the only open phase", (r2["phase_dir"], r2["candidates"]), (c, [c]))
s.eq("resolve writes nothing: the session is still unbound", state.read_session(cwd=rm, session="r1"), None)
s.eq("resolve paths are those of the phase", r2["paths"].get("audit"), os.path.join(c, "audit.tsv"))
s.ok("resolve paths have no state.md and no next report", not {"state", "next_report"} & set(r2["paths"]), str(sorted(r2["paths"])))
s.eq("resolve: no subphases yet", r2["subphases"], [])
mk(c, "02.1-sub")
s.eq("resolve lists the subphases of the open phase", state.resolve(cwd=rw, session="r1")["subphases"], [os.path.join(c, "02.1-sub")])
state.write_session(cwd=rw, session="r1", subproject=None, phase_dir=a)
r3 = state.resolve(cwd=rw, session="r1")
s.eq("resolve: a bound phase wins over the open one", (r3["phase_dir"], r3["milestone"]), (a, "v1"))
mk(a, "01.1-first")
s.eq("resolve lists the subphases of the bound phase", state.resolve(cwd=rm, session="r1")["subphases"], [os.path.join(a, "01.1-first")])
mk(rm, ".fwx", "subprojects", "web", "milestones", "v1", "phases", "01-w")
state.write_session(cwd=rw, session="r1", subproject="web", phase_dir=None)
r4 = state.resolve(cwd=rw, session="r1")
s.eq("resolve: a bound subproject sets the scope", (r4["has_subprojects"], r4["subproject"], r4["milestone"], r4["phase_dir"]),
     (True, "web", "v1", os.path.join(rm, ".fwx", "subprojects", "web", "milestones", "v1", "phases", "01-w")))
state.write_session(cwd=rw, session="r1", subproject=None, phase_dir=a)
os.rename(a, a + "-gone")
r5 = state.resolve(cwd=rw, session="r1")
s.eq("resolve: a session whose phase folder is gone falls back to the open phase", r5["phase_dir"], c)


# ======================================================================================================================
# U3: new_milestone, new_phase, new_subphase, cancel_phase, check_state, check_report
# ======================================================================================================================
TEMPLATES = os.path.join(helpers.ROOT, "templates")
HEADERS = {"audit.tsv": "\t".join(state.AUDIT_COLUMNS) + "\n"}

# ---- new_phase in an empty repo -------------------------------------------------------------------------------------
read_templates = []
_real_read_template = state._read_template
state._read_template = lambda name: (read_templates.append(name), _real_read_template(name))[1]  # which templates are copied

nm = helpers.toy_repo()
nw = helpers.add_worktree(nm, "np")
os.environ["CLAUDE_CODE_SESSION_ID"] = "np1"
p1 = state.new_phase("a", cwd=nw)
os.environ.pop("CLAUDE_CODE_SESSION_ID")
fr = os.path.join(nm, ".fwx")
s.eq("new_phase in an empty repo: the folder is <main>/.fwx/milestones/v1/phases/01-a", str(p1),
     os.path.join(fr, "milestones", "v1", "phases", "01-a"))
s.ok("new_phase: .fwx/project.md is created from the template", os.path.isfile(os.path.join(fr, "project.md")))
s.ok("new_phase: milestones/v1/milestone.md is created", os.path.isfile(os.path.join(fr, "milestones", "v1", "milestone.md")))
s.ok("new_phase: context.md is copied", os.path.isfile(os.path.join(str(p1), "context.md")))
for f, head in HEADERS.items():
    s.eq("new_phase: %s holds exactly its header" % f, read(os.path.join(str(p1), f)).decode(), head)
# the decisions are a section of context.md (02.1): a new phase makes no decisions.tsv. Seen red on master: FAIL: new_phase: no decisions.tsv: got True, want False
s.eq("new_phase: no decisions.tsv", os.path.exists(os.path.join(str(p1), "decisions.tsv")), False)
s.ok("new_phase writes nothing in the worktree it was run from", not os.path.exists(os.path.join(nw, ".fwx")))
s.eq("new_phase binds the session (from the environment)", state.read_session(cwd=nm, session="np1"),
     {"subproject": None, "phase_dir": ".fwx/milestones/v1/phases/01-a"})
s.eq("new_phase: the second one is 02-b", os.path.basename(str(state.new_phase("b", cwd=nm))), "02-b")
s.eq("new_phase without a session id binds nothing and is no error", state.read_session(cwd=nm, session="nobody"), None)
s.eq("new_phase: the folder name of context.md is filled in", [l for l in read(os.path.join(str(p1), "context.md")).decode().splitlines() if l.startswith("# ")],
     ["# Context: 01-a"])
for f in ("context.md",):
    first = read(os.path.join(str(p1), f)).decode().splitlines()[0]
    s.ok("a copied template loses its leading referent comment line (%s)" % f, "referent" not in first and "copied-from" not in first, first)
s.ok("project.md loses its leading referent comment line", "<!-- referent" not in read(os.path.join(fr, "project.md")).decode())

# a number that is already taken is skipped, never shared. Two seams stand in for the two ways it happens: a listing gone
# stale (`_next_number`), and a rival that creates the folder between the free-number look and the mkdir (`_number_taken`).
real_next, real_taken = state._next_number, state._number_taken
state._next_number = lambda parent, subphases=False: 1
q = state.new_phase("a", cwd=nm)  # 01-a, 02-b exist: a different slug must not reuse number 02 either
state._next_number = real_next
s.eq("new_phase: a stale listing (number 1 taken, slug differs) tries the next, never two phases with one number",
     os.path.basename(str(q)), "03-a")
rm2 = helpers.toy_repo()
r2a = state.new_phase("a", cwd=rm2)
state._next_number, state._number_taken = (lambda parent, subphases=False: 1), (lambda parent, n, subphases=False: False)
q2 = state.new_phase("a", cwd=rm2)  # same slug, same number, the free-number look fooled: only the mkdir can refuse
state._next_number, state._number_taken = real_next, real_taken
s.eq("new_phase: the same folder made twice is not shared, the second takes the next number (exist_ok would share 01-a)",
     (os.path.basename(str(r2a)), os.path.basename(str(q2))), ("01-a", "02-a"))
s.ok("new_phase: 01-a is untouched by the retries", os.path.isfile(os.path.join(str(p1), "context.md")))
s.eq("new_phase: the folders in order", [os.path.basename(str(x)) for x in state.phases(fr, "v1")], ["01-a", "02-b", "03-a"])

# a number gap: the next number follows the highest
mk(fr, "milestones", "v1", "phases", "07-far")
s.eq("new_phase: next is highest + 1", os.path.basename(str(state.new_phase("n", cwd=nm))), "08-n")
mk(fr, "milestones", "v1", "phases", "12.2-conv")
s.eq("new_phase: a converted NN.M phase counts by its NN", os.path.basename(str(state.new_phase("m", cwd=nm))), "13-m")

# milestone and subproject choices
s.eq("new_phase: an explicit milestone that exists", os.path.basename(os.path.dirname(os.path.dirname(str(
    state.new_phase("x", milestone="v1", cwd=nm))))), "v1")
refuses("new_phase: a milestone that does not exist", lambda: state.new_phase("x", milestone="v9", cwd=nm), "v9")
refuses("new_phase: a bad milestone name", lambda: state.new_phase("x", milestone="../v1", cwd=nm))
for bad in ("", "Has Space", "a/b", "..", "-x", "A", "a--b", "a_b"):
    refuses("new_phase: bad slug %r" % bad, lambda bad=bad: state.new_phase(bad, cwd=nm))
state.new_milestone(state.scope_root(fr), "v2")
s.eq("new_phase goes to the current milestone: v2 now, numbering restarts", str(state.new_phase("f", cwd=nm)),
     os.path.join(fr, "milestones", "v2", "phases", "01-f"))
sp1 = state.new_phase("w", subproject="web", cwd=nm)
s.eq("new_phase in a subproject", str(sp1), os.path.join(fr, "subprojects", "web", "milestones", "v1", "phases", "01-w"))
s.ok("a subproject phase does not touch the root's numbering", os.path.basename(str(state.new_phase("g", cwd=nm))) == "02-g")
refuses("new_phase: a subproject name that is a path", lambda: state.new_phase("x", subproject="../x", cwd=nm))
state.write_session(cwd=nm, session="np2", subproject="web", phase_dir=None)
s.eq("new_phase without --subproject keeps the session's subproject (never falls back to the flat root)",
     str(state.new_phase("h", session="np2", cwd=nm)), os.path.join(fr, "subprojects", "web", "milestones", "v1", "phases", "02-h"))
s.eq("... and binds the session to it", state.read_session(cwd=nm, session="np2")["subproject"], "web")

# nothing half-made when a template is missing
bm = helpers.toy_repo()
real_tpl = state._TEMPLATES
state._TEMPLATES = state.Path(helpers.mkdtemp("fwx-notpl-"))
refuses("new_phase with the templates folder missing", lambda: state.new_phase("a", cwd=bm), "templates")
state._TEMPLATES = real_tpl
s.ok("... leaves nothing behind", not os.path.exists(os.path.join(bm, ".fwx")))

# ---- new_milestone ----------------------------------------------------------------------------------------------------
mm = helpers.toy_repo()
mroot = state.scope_root(os.path.join(mm, ".fwx"))
m1 = state.new_milestone(mroot)
s.eq("new_milestone in an empty scope is v1", str(m1), os.path.join(mm, ".fwx", "milestones", "v1"))
s.ok("new_milestone writes milestone.md from the template", os.path.isfile(os.path.join(str(m1), "milestone.md")))
s.ok("milestone.md carries its own name and loses the referent line", "# Milestone v1:" in read(os.path.join(str(m1), "milestone.md")).decode()
     and "<!-- referent" not in read(os.path.join(str(m1), "milestone.md")).decode())
# project_file / milestone_file: the lowercase file, else the upper-case one, else the lowercase path for a writer
# Seen red with the lookup returning the lowercase path always: FAIL: project_file finds the upper-case PROJECT.md of a project not yet renamed
lk = helpers.toy_repo({".fwx/PROJECT.md": "# up\n", ".fwx/milestones/v1/MILESTONE.md": "# up\n", ".fwx/subprojects/a/project.md": "# low\n",
                       ".fwx/subprojects/a/PROJECT.md": "# both\n"})
s.eq("project_file finds the upper-case PROJECT.md of a project not yet renamed", state.project_file(os.path.join(lk, ".fwx")), Path(lk) / ".fwx" / "PROJECT.md")
s.eq("milestone_file finds the upper-case MILESTONE.md", state.milestone_file(os.path.join(lk, ".fwx", "milestones", "v1")),
     Path(lk) / ".fwx" / "milestones" / "v1" / "MILESTONE.md")
s.eq("project_file prefers project.md when both are there", state.project_file(os.path.join(lk, ".fwx", "subprojects", "a")),
     Path(lk) / ".fwx" / "subprojects" / "a" / "project.md")
s.eq("project_file of a folder with neither is the lowercase path", state.project_file(os.path.join(lk, ".fwx", "subprojects", "b")),
     Path(lk) / ".fwx" / "subprojects" / "b" / "project.md")
mk(mm, ".fwx", "milestones", "v9")
s.eq("new_milestone: the next one follows the highest (v9 -> v10)", os.path.basename(str(state.new_milestone(mroot))), "v10")
s.eq("new_milestone with a name", os.path.basename(str(state.new_milestone(mroot, "v12"))), "v12")
refuses("new_milestone that already exists", lambda: state.new_milestone(mroot, "v12"), "v12")
refuses("new_milestone with a bad name", lambda: state.new_milestone(mroot, "release-1"))
refuses("new_milestone outside .fwx", lambda: state.new_milestone(helpers.mkdtemp("fwx-outside-")))
s.eq("new_milestone in a subproject scope", str(state.new_milestone(state.scope_root(os.path.join(mm, ".fwx"), "api"))),
     os.path.join(mm, ".fwx", "subprojects", "api", "milestones", "v1"))

# ---- new_subphase -----------------------------------------------------------------------------------------------------
um = helpers.toy_repo()
ux = mk(um, ".fwx", "milestones", "v1", "phases", "03-x")
sa = state.new_subphase(ux, "a")
sb = state.new_subphase(ux, "b")
s.eq("new_subphase twice: 03.1-a and 03.2-b", (os.path.basename(str(sa)), os.path.basename(str(sb))), ("03.1-a", "03.2-b"))
s.eq("subphases returns them in that order", [os.path.basename(str(x)) for x in state.subphases(ux)], ["03.1-a", "03.2-b"])
s.ok("new_subphase copies plan.md", os.path.isfile(os.path.join(str(sa), "plan.md")))
s.eq("new_subphase writes the audit.tsv header", read(os.path.join(str(sa), "audit.tsv")).decode(), HEADERS["audit.tsv"])
s.ok("the subphase plan.md loses its referent comment line", "<!-- referent" not in read(os.path.join(str(sa), "plan.md")).decode())
s.ok("new_subphase makes no decisions.tsv (it stays in the phase)", not os.path.exists(os.path.join(str(sa), "decisions.tsv")))
for k in range(8):
    state.new_subphase(ux, "s%d" % k)
s.eq("new_subphase: the tenth is 03.10 and sorts after 03.2", [os.path.basename(str(x)) for x in state.subphases(ux)][-1], "03.10-s7")
state._next_number = lambda parent, subphases=False: 1
stale = state.new_subphase(ux, "a")  # 03.1-a exists, and 03.2-b: another slug must not reuse number 2 either
state._next_number = real_next
s.eq("new_subphase: a stale listing tries the next number", os.path.basename(str(stale)), "03.11-a")
uy = mk(um, ".fwx", "milestones", "v1", "phases", "04-y")
uy1 = state.new_subphase(uy, "a")
state._next_number, state._number_taken = (lambda parent, subphases=False: 1), (lambda parent, n, subphases=False: False)
uy2 = state.new_subphase(uy, "a")
state._next_number, state._number_taken = real_next, real_taken
s.eq("new_subphase: the same folder made twice is not shared (exist_ok would share 04.1-a)",
     (os.path.basename(str(uy1)), os.path.basename(str(uy2))), ("04.1-a", "04.2-a"))
refuses("new_subphase: a phase folder that does not exist", lambda: state.new_subphase(os.path.join(um, ".fwx", "milestones", "v1", "phases", "09-no"), "a"))
refuses("new_subphase: a folder that is not a phase", lambda: state.new_subphase(mk(um, "elsewhere", "03-x"), "a"))
refuses("new_subphase: inside a subphase", lambda: state.new_subphase(str(sa), "a"))
refuses("new_subphase: a converted NN.M phase takes no subphases", lambda: state.new_subphase(mk(um, ".fwx", "milestones", "v1", "phases", "12.2-c"), "a"))
refuses("new_subphase: a bad slug", lambda: state.new_subphase(ux, "Bad Slug"))

# ---- cancel_phase -----------------------------------------------------------------------------------------------------
cm = helpers.toy_repo()
c1 = state.new_phase("a", cwd=cm)
c2 = state.new_phase("b", cwd=cm)
state.write_session(cwd=cm, session="c1", subproject=None, phase_dir=c1)
state.write_session(cwd=cm, session="c2", subproject="web", phase_dir=c1)
state.write_session(cwd=cm, session="c3", subproject=None, phase_dir=c2)
mk(str(c1), "research")
helpers.write(str(c1), "research/x.md", "notes\n")
state.cancel_phase(c1)
s.ok("cancel_phase deletes its folder", not os.path.exists(str(c1)))
s.ok("cancel_phase: neighbour phase 02-b missing", os.path.isfile(os.path.join(str(c2), "context.md")))
s.ok("cancel_phase: milestones/v1/phases still there", os.path.isdir(os.path.dirname(str(c2))))
s.eq("cancel_phase unbinds the session that pointed to it, keeping its subproject",
     (state.read_session(cwd=cm, session="c1"), state.read_session(cwd=cm, session="c2")),
     ({"subproject": None, "phase_dir": None}, {"subproject": "web", "phase_dir": None}))
s.eq("cancel_phase leaves a session on another phase alone", state.read_session(cwd=cm, session="c3")["phase_dir"],
     ".fwx/milestones/v1/phases/02-b")
for doc in ("premortem.md", "plan.md"):
    d3 = state.new_phase("p" + doc[:2], cwd=cm)
    helpers.write(str(d3), doc, "x\n")
    refuses("cancel_phase refuses once %s exists" % doc, lambda d3=d3: state.cancel_phase(d3), doc)
    s.ok("... and deletes nothing (%s)" % doc, os.path.isfile(os.path.join(str(d3), "context.md")) and os.path.isfile(os.path.join(str(d3), doc)))
refuses("cancel_phase: a folder outside .fwx", lambda: state.cancel_phase(mk(cm, "src", "01-x")))
refuses("cancel_phase: .fwx itself", lambda: state.cancel_phase(os.path.join(cm, ".fwx")))
refuses("cancel_phase: a milestone folder", lambda: state.cancel_phase(os.path.join(cm, ".fwx", "milestones", "v1")))
refuses("cancel_phase: a subphase folder", lambda: state.cancel_phase(str(state.new_subphase(c2, "z"))))
refuses("cancel_phase: a folder that does not exist", lambda: state.cancel_phase(os.path.join(cm, ".fwx", "milestones", "v1", "phases", "09-no")))
link = os.path.join(cm, ".fwx", "milestones", "v1", "phases", "20-link")
if helpers.can_symlink():
    os.symlink(helpers.mkdtemp("fwx-target-"), link)
    refuses("cancel_phase: a symlink is not followed", lambda: state.cancel_phase(link))
else:
    helpers.not_run_case("cancel_phase: a symlink is not followed", helpers.NO_LINK)
cs = state.new_phase("w", subproject="web", cwd=cm)
state.cancel_phase(cs)
s.ok("cancel_phase works inside a subproject", not os.path.exists(str(cs)) and os.path.isdir(os.path.join(cm, ".fwx", "subprojects", "web")))

# ---- the lint of state.md and of a report is gone ---------------------------------------------------------------------------
# The orchestrator writes the report itself, so no file is linted. Red before: `state.check_state` and `state.check_report` existed.
s.ok("state.py has no check_state, check_report, STATE_LINES or REPORT_LINES",
     not any(hasattr(state, n) for n in ("check_state", "check_report", "STATE_LINES", "REPORT_LINES", "_length_warning")),
     "present: %s" % [n for n in ("check_state", "check_report", "STATE_LINES", "REPORT_LINES", "_length_warning") if hasattr(state, n)])

# ---- the templates ------------------------------------------------------------------------------------------------------
state._read_template = _real_read_template
for name in sorted(set(read_templates)):
    s.ok("the template %s that state.py copies exists in templates/" % name, os.path.isfile(os.path.join(TEMPLATES, name)), name)
s.eq("the templates copied by new_phase, new_subphase and new_milestone", sorted(set(read_templates)),
     ["milestone.md", "phase/context.md", "phase/plan.md", "project.md"])
SECTIONS = {"premortem.md": ["## Verdict", "## Failure reasons", "## Size"],
            "plan.md": ["## Goal", "## Approach", "## Size"],
            "postmortem.md": ["## Verdict", "## Findings", "## Criteria", "## Checked", "## Needs from the owner before executing",
                              "## Not found wrong"]}


def frontmatter(path):
    """(the JSON between the two `---` lines of a template, the body) or (None, error)."""
    text = read(path).decode()
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        return None, "%s: no frontmatter between two --- lines" % shown(path)
    end = lines.index("---", 1)
    try:
        return json.loads("\n".join(lines[1:end])), "\n".join(lines[end + 1:])
    except ValueError:
        return None, "%s: frontmatter is not JSON" % shown(path)


for name, heads in SECTIONS.items():
    path = os.path.join(TEMPLATES, "phase", name)
    data, body = frontmatter(path)
    s.ok("templates/phase/%s: frontmatter is JSON" % name, data is not None, body)
    if data is not None:
        s.ok("templates/phase/%s: the frontmatter is an object" % name, isinstance(data, dict))
        found = [l for l in body.splitlines() if l.startswith("## ")]
        s.eq("templates/phase/%s: the section headings of 3.3, in order" % name, found, heads)
plan_fm = frontmatter(os.path.join(TEMPLATES, "phase", "plan.md"))[0] or {}
s.ok("templates/phase/plan.md: every task carries `part`", plan_fm.get("tasks") and all("part" in t for t in plan_fm["tasks"]))
bad = helpers.mkdtemp("fwx-badtpl-")
helpers.write(bad, "plan.md", '---\n{"a": 1,}\n---\n## Goal\n')
s.eq("control: a trailing comma in the frontmatter is caught", frontmatter(os.path.join(bad, "plan.md"))[1].endswith("frontmatter is not JSON"), True)

# ---- a workspace whose code lives in nested repos (DTC-64): one state folder, `<workspace>/.git/fwx`, from every worktree ----------
# Seen red with T1 alone (config.fwx_dir exists, state.py and the run modules still ask their own repository):
#   FAIL: session file in the workspace: <ws>/.git/fwx/sessions/ns1.json missing (written to <ws>/a/.git/fwx/sessions)
#   (and the same for the gate lock and runs_folder, brief.folder_of's and cleanup.recorded_of's folders)
ws = os.path.realpath(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\na/\n"}))
na = os.path.join(ws, "a")
os.makedirs(na)
helpers.git(na, "init", "-q", "-b", "master")
helpers.write(na, "README", "a\n")
helpers.git(na, "add", "-A")
helpers.git(na, "commit", "-q", "-m", "a")
helpers.write(ws, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"repos": {"a": {"path": "a"}}}}))
na_wt = helpers.add_worktree(na, "side")
nphase = mk(ws, ".fwx", "milestones", "v1", "phases", "01-n")
mk(ws, ".fwx", "milestones", "v1", "phases", "02-m")  # two open phases: resolve binds nothing by itself, only the file can answer
ws_fwx = os.path.join(ws, ".git", "fwx")
nenv = {"CLAUDE_CODE_SESSION_ID": "ns1"}

r = helpers.fwx(na_wt, "session", "attach", nphase, env=nenv)
s.eq("session attach from a worktree of repo a: exit code", r.returncode, 0)
nfile = os.path.join(ws_fwx, "sessions", "ns1.json")
s.ok("session file in the workspace: %s missing (written to %s)" % (nfile, os.path.join(na, ".git", "fwx", "sessions")),
     os.path.isfile(nfile))
r = helpers.fwx(ws, "session", "--json", env=nenv)
s.eq("session --json at the workspace root: exit code", r.returncode, 0)
try:
    s.eq("session --json at the workspace root reads the binding back", json.loads(r.stdout).get("phase_dir"), nphase)
except ValueError:
    s.ok("session --json at the workspace root prints JSON", False, r.stdout[-200:] + r.stderr[-200:])

from fwx.core import verify  # noqa: E402
from fwx.execute import brief, cleanup, run as run_mod  # noqa: E402
with verify.gate_lock(na_wt) as lock:
    s.eq("gate_lock from a worktree of repo a locks the workspace's file", lock, os.path.join(ws_fwx, "gate.lock"))
s.eq("runs_folder from a worktree of repo a", run_mod.runs_folder(na_wt), os.path.join(ws_fwx, "runs"))
s.eq("brief.folder_of takes the fwx folder", brief.folder_of(config.fwx_dir(na_wt), "r1"), os.path.join(ws_fwx, "runs", "r1"))
rec = mk(ws_fwx, "runs", "r1")
helpers.write(rec, "1-integrate.json", json.dumps({"step": "integrate", "exit": 0, "args": {"branches": ["task-branch"]}, "result": {}}))
s.ok("cleanup.recorded_of takes the fwx folder and reads that run's files",
     "task-branch" in cleanup.recorded_of(config.fwx_dir(na_wt), "r1")[0], repr(cleanup.recorded_of(config.fwx_dir(na_wt), "r1")))
s.ok("nothing of fwx is left in the nested repo: %s" % os.path.join(na, ".git", "fwx"), not os.path.exists(os.path.join(na, ".git", "fwx")))

# ---- SF2: _check_phase_dir / cancel_phase refuse NTFS directory junctions on Windows (and symlinks on POSIX) ----------
jrepo = helpers.toy_repo()
jphases = mk(jrepo, ".fwx", "milestones", "v1", "phases")
jtarget = helpers.mkdtemp("fwx-phase-junc-target-")
helpers.write(jtarget, "precious.txt", "keep\n")
jpath = os.path.join(jphases, "09-linked")
made_link = False
if helpers.WINDOWS:
    subprocess.run(["cmd", "/c", "mklink", "/J", jpath, jtarget], check=True, capture_output=True)
    made_link = True
elif helpers.can_symlink():
    os.symlink(jtarget, jpath)
    made_link = True
if made_link:
    try:
        try:
            state._check_phase_dir(jpath, "cancel")
            s.ok("_check_phase_dir refuses a junction/symlink phase folder", False, "_check_phase_dir did not raise")
        except state.StateError:
            s.ok("_check_phase_dir refuses a junction/symlink phase folder", True)
        try:
            state.cancel_phase(jpath)
            s.ok("cancel_phase refuses a junction/symlink phase folder", False, "cancel_phase did not raise")
        except state.StateError:
            s.ok("cancel_phase refuses a junction/symlink phase folder", True)
        s.ok("cancel_phase leaves junction/symlink target untouched", os.path.isfile(os.path.join(jtarget, "precious.txt")))
    finally:
        if helpers.WINDOWS and os.path.lexists(jpath):
            subprocess.run(["cmd", "/c", "rmdir", jpath], capture_output=True)

# ---- authors (09.2 T1): a phase records who made it; a session sees its own and the authorless ones ---------------------
# Seen red on the code before the author row (first FAILs shown, the rest of the section fails after them):
#   FAIL: a phase by b@example.test is not a candidate for a@example.test: candidates ['<toy>/.fwx/milestones/v1/phases/01-b-work']
#   FAIL: new_phase writes an author row: kinds []
#   FAIL: no identity sees only authorless phases: candidates ['.../01-b-work', '.../02-old'], want ['.../02-old']
A, B = "a@example.test", "b@example.test"


def who(repo, email, name=None):
    """The git identity of the main checkout, which is where fwx reads it; email None removes it."""
    if email is None:
        subprocess.run(["git", "-C", repo, "config", "--unset", "user.email"], capture_output=True, env=helpers.clean_env())
        subprocess.run(["git", "-C", repo, "config", "--unset", "user.name"], capture_output=True, env=helpers.clean_env())
        return
    helpers.git(repo, "config", "user.email", email)
    helpers.git(repo, "config", "user.name", name or email.split("@")[0].upper())


def base(paths):
    return [os.path.basename(str(p)) for p in paths]


am = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": {"team": True}}) + "\n"})  # authors are a team's
afr = os.path.join(am, ".fwx")
who(am, B, "Bea Bee")
pb = state.new_phase("b-work", cwd=am, session="sb", issue="VIT-1")
s.eq("new_phase writes an author row: kinds", [r["kind"] for r in state.audit_rows(pb)], ["author"])
s.eq("new_phase writes an author row: `<email> <name>` of the main checkout's git config", [r["detail"] for r in state.audit_rows(pb, "author")], [B + " Bea Bee VIT-1"])
s.eq("the author row has no sha and no rc", [(r["sha"], r["rc"]) for r in state.audit_rows(pb)], [("", "")])
po = mk(afr, "milestones", "v1", "phases", "02-old")  # a phase made before authors existed: no row at all
state.append_audit(po, "stage", "discuss", sha="abc1234")
who(am, A, "Ann Ay")
s.eq("a phase by b@example.test is not a candidate for a@example.test: candidates", base(state.resolve(cwd=am, session="sa")["candidates"]), ["02-old"])
s.eq("open_phases for an identity keeps its own and the authorless", base(state.open_phases(os.path.join(afr), B)), ["01-b-work", "02-old"])
s.eq("open_phases for another identity leaves b's out", base(state.open_phases(afr, A)), ["02-old"])
s.eq("open_phases with no identity argument is unfiltered, as before", base(state.open_phases(afr)), ["01-b-work", "02-old"])
r = state.resolve(cwd=am, session="sa")
s.eq("resolve never auto-binds another person's phase: the one authorless phase is the phase", base([r["phase_dir"]]), ["02-old"])
state.append_audit(po, "stage", "closed", sha="abc1234")
r = state.resolve(cwd=am, session="sa")
s.eq("resolve with only b's phase open: no phase and no candidate for a", (r["phase_dir"], r["candidates"]), (None, []))
who(am, B, "Bea Bee")
s.eq("resolve for b: its own phase", base([state.resolve(cwd=am, session="sb2")["phase_dir"]]), ["01-b-work"])
who(am, None)
state.append_audit(po, "stage", "executing", sha="abc1234")  # reopened
r = state.resolve(cwd=am, session="sn")
s.eq("no identity sees only authorless phases: candidates", base(r["candidates"]), ["02-old"])
s.eq("no identity: the one authorless phase is bound", base([r["phase_dir"]]), ["02-old"])
try:  # was an authorless phase; seen red: the call returned a folder
    state.new_phase("anon", cwd=am, issue="VIT-3")
    msg = None
except state.StateError as e:
    msg = str(e)
s.ok("no identity and new_phase in a team project: refused with the git config line", msg is not None and "git config user.email" in msg, msg)
s.ok("no identity and new_phase: no folder made", not any("anon" in n for n in os.listdir(str(state.scope_root(state.plan_root(am), None) / "milestones" / "v1" / "phases"))))

# ---- authors only in a team project (C5): a solo project's phase stays its person's on any identity -------------------------
# Seen red: the section raised StateError: ... was made by a@example.test Ann Ay: `fwx session attach --take` takes it over (and new_phase wrote an author row)
solo = helpers.toy_repo()
who(solo, A, "Ann Ay")
ps = state.new_phase("work", cwd=solo, session="so1")
s.eq("solo: new_phase writes no author row: kinds", [r["kind"] for r in state.audit_rows(ps)], [])
who(solo, B, "Bea Bee")
s.eq("solo: another identity still resolves the open phase", base([state.resolve(cwd=solo, session="so2")["phase_dir"]]), ["01-work"])
state.write_session(cwd=solo, session="so3", phase_dir=ps)
s.eq("solo: another identity attaches it", state.read_session(cwd=solo, session="so3")["phase_dir"], ".fwx/milestones/v1/phases/01-work")

# write_session: another person's phase is refused unless taken; the taker's row is the last, so the phase changes hands
who(am, A, "Ann Ay")
refuses("write_session of b's phase as a: refused naming the author", lambda: state.write_session(cwd=am, session="sa", phase_dir=pb), B)
s.eq("the refusal bound nothing and wrote no row", (state.read_session(cwd=am, session="sa"), [r["kind"] for r in state.audit_rows(pb)]), (None, ["author"]))
state.write_session(cwd=am, session="sa", phase_dir=pb, take=True)
s.eq("take binds the phase", state.read_session(cwd=am, session="sa")["phase_dir"], ".fwx/milestones/v1/phases/01-b-work")
s.eq("take appends the taker's author row", [r["detail"] for r in state.audit_rows(pb, "author")], [B + " Bea Bee VIT-1", A + " Ann Ay"])
s.eq("after the hand-off a's candidates hold the phase", "01-b-work" in base(state.open_phases(afr, A)), True)
s.eq("after the hand-off b's candidates no longer hold it", "01-b-work" in base(state.open_phases(afr, B)), False)
state.write_session(cwd=am, session="sa2", phase_dir=pb)
s.eq("a session binds its own phase with no take, and writes no row", (state.read_session(cwd=am, session="sa2") is not None, len(state.audit_rows(pb, "author"))), (True, 2))
who(am, None)
for take in (False, True):
    refuses("write_session of an authored phase with no identity (take=%s): refused with the git config line" % take,
            lambda: state.write_session(cwd=am, session="sn2", phase_dir=pb, take=take), "git config user.email")
s.eq("no identity: nothing bound, no row", (state.read_session(cwd=am, session="sn2"), len(state.audit_rows(pb, "author"))), (None, 2))
state.write_session(cwd=am, session="sn2", phase_dir=po)
s.eq("no identity binds an authorless phase", state.read_session(cwd=am, session="sn2")["phase_dir"], ".fwx/milestones/v1/phases/02-old")
s.eq("AUDIT_KINDS has author", "author" in state.AUDIT_KINDS, True)
refuses("an author row with no detail", lambda: state.append_audit(po, "author", ""), "author")

# ---- the one predicate (09.2 T7): every list and every find goes through state.mine ---------------------------------------
# Seen red on 0e924dc: AttributeError: module 'fwx.state' has no attribute 'mine'
# Negative control, a gate wired only into open_phases (find_phase's and resolve's lists keep their own copies):
#   FAIL: every list goes through mine: find_phase's open list still offers 43-db
tg = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": {"team": True}}) + "\n"})
tfr = os.path.join(tg, ".fwx")
who(tg, B, "Bea Bee")
pb43 = state.new_phase("db", cwd=tg, session="tg-b", issue="VIT-43")
who(tg, A, "Ann Ay")
pa42 = state.new_phase("auth", cwd=tg, session="tg-a", issue="VIT-42")
s.eq("mine: the same email", (state.mine(pa42, A + " Ann Ay"), state.mine(pb43, A + " Ann Ay")), (True, False))
s.eq("mine: no identity holds only authorless phases", (state.mine(pa42, None), state.mine(po, None)), (False, True))
s.eq("mine: False (a solo project) holds every phase", (state.mine(pa42, False), state.mine(pb43, False)), (True, True))
real_mine = state.mine
state.mine = lambda phase_dir, me: False
try:
    s.eq("every list goes through mine: open_phases offers nothing", state.open_phases(tfr, A), [])
    try:
        state.find_phase(["v1", "--phase", "99"], cwd=tg, session="tg-a")
        msg = ""
    except state.StateError as e:
        msg = str(e)
    s.ok("every list goes through mine: find_phase's open list offers nothing", "43-db" not in msg and "no open phase" in msg,
         "find_phase's open list still offers 43-db: " + msg)
    r = state.resolve(cwd=tg, session="tg-a")
    s.eq("every list goes through mine: resolve's candidates and phase", (r["candidates"], r["phase_dir"]), ([], None))
    refuses("every find goes through mine: the number form of an own phase is refused", lambda: state.find_phase(["v1", "--phase", "42"], cwd=tg, session="tg-a"), "--take")
finally:
    state.mine = real_mine
refuses("find_phase of another person's phase by path", lambda: state.find_phase([str(pb43)], cwd=tg, session="tg-a"), "--take")
s.eq("find_phase of one's own phase by path", [p.name for p in state.find_phase([str(pa42)], cwd=tg, session="tg-a")], ["42-auth"])
state.write_session(cwd=tg, session="tg-a", phase_dir=pa42)
state.append_audit(pa42, "author", B + " Bea Bee")  # b took it
refuses("a bound phase another person took: find with nothing named names the taker", lambda: state.find_phase([], cwd=tg, session="tg-a"), B)
s.eq("a bound phase another person took: resolve answers unbound", state.resolve(cwd=tg, session="tg-a")["phase_dir"], None)

# a project without `team`: the gate returns before reading git config, an authored phase is found, attached and listed as today
# Seen red on 0e924dc: the same AttributeError (state.mine), and a solo project's authored phase dropped from resolve's candidates
sg = helpers.toy_repo()
sp = state.new_phase("work", cwd=sg, session="sg-1")
state.append_audit(sp, "author", B + " Bea Bee")
real_git = state._git
reads = []
state._git = lambda cwd, *args: (reads.append(args), real_git(cwd, *args))[1]
try:
    s.eq("solo: an authored phase found by number", [p.name for p in state.find_phase(["v1", "--phase", "1"], cwd=sg, session="sg-2")], ["01-work"])
    s.eq("solo: an authored phase found by path", [p.name for p in state.find_phase([str(sp)], cwd=sg, session="sg-2")], ["01-work"])
    state.write_session(cwd=sg, session="sg-2", phase_dir=sp)
    s.eq("solo: an authored phase attached", state.read_session(cwd=sg, session="sg-2")["phase_dir"], ".fwx/milestones/v1/phases/01-work")
    s.eq("solo: an authored phase is a candidate", base(state.resolve(cwd=sg, session="sg-3")["candidates"]), ["01-work"])
    s.eq("solo: open_phases through the gate", base(state.open_phases(os.path.join(sg, ".fwx"), state.team_gate(sg, "find"))), ["01-work"])
finally:
    state._git = real_git
s.eq("solo: git config was never read", [a for a in reads if a[:1] == ("config",)], [])

s.done()
