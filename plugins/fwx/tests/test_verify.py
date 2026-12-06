#!/usr/bin/env python3
"""`fwx verify` and the `gh` adapter: core.verify, core.gh, commands/verify.py, on real repos and worktrees, with a fake `gh`.

Ports the CLI cases of marshal's evidence-regressions.ts:175-293 (passing, failing and dirty runs at the exact HEAD, every
check run, a secret in the output redacted) onto `fwx verify`, and adds the worktree, `--dir`, `.fwx/`-only, HEAD-moved and
`--pr` cases. Every program a test fakes lives alone on PATH (order 10): a directory holding symlinks to python3, git and
bash, and a fake `npm`; with `gh`, a second one that also holds the fake `gh`, which keeps its state and its calls in a JSON
file. No network, no real `gh`.

Seen red before the code existed (core/gh.py and core/verify.py absent; the test stops at the import):
  FAIL: cannot import fwx.core.verify and fwx.core.gh: cannot import name 'gh' from 'fwx.core' (<worktree>/lib/fwx/core/__init__.py)

Controls, each seen red on a copy of the repo with one thing changed (first FAIL line shown):
  - the dirty-tree check is off:
      FAIL: a modified tracked file: exit 2: got 0, want 2
      FAIL: a dirty tree writes no row: got [{'date': ..., 'kind': 'evidence', ...}], want []
  - a red check exits 0:
      FAIL: a red check exits 1: got 0, want 1
  - the run stops at the first red check:
      FAIL: every check ran even after the red one: got [{'cmd': 'exit 1', 'rc': 1}], want [{'cmd': 'exit 1', 'rc': 1}, {'cmd': 'echo second; exit 0', 'rc': 0}]
  - the phase is looked for under `git rev-parse --show-toplevel` (the worktree) and not in the main checkout (the plan's control):
      FAIL: from a worktree the row lands in the main checkout's phase, with the worktree's HEAD: got [], want ['41857de1...']
      FAIL: a dirty worktree: exit 2, no new row: got (2, 0), want (2, 1)
  - `.fwx/` counts when asking whether the tree is clean:
      FAIL: a green run exits 0: got 2, want 0   (45 FAIL: the phase folder itself makes every run dirty)
  - an empty recipe is green:
      FAIL: no recipe and no package.json: exit 2: got 0, want 2
  - HEAD is not compared after the checks:
      FAIL: HEAD moving while the checks run: exit 2: got 0, want 2
      FAIL: it writes a row for the sha it started from, clean false, rc 1: got ('b968d1d6...', True, '0'), want ('b968d1d6...', False, '1')
  - the tail is not redacted, or not by variable name, or not by token shape (three copies):
      FAIL: the value of a variable named like a credential is not shown: fwx verify: running 1 check from the project at 684e4fb ...
      FAIL: redact: a variable named like a credential: got 'k=abcd1234efgh!', want 'k=[redacted]!'
      FAIL: a token-shaped value is not shown: fwx verify: running 1 check from the project at a4e5a49 ...
  - the tail keeps 400 lines:
      FAIL: and keeps 40 lines, not more: ...
      FAIL: tail: 40 lines: got 'l0', want 'l60'
  - a check killed by its limit keeps the signal as its exit status:
      FAIL: a check past its limit has no exit status: got -9, want None
  - the comment is always created, never edited (the plan's control):
      FAIL: the second verify --pr 7 edits the comment and creates no other: got (['POST', 'POST', 'POST'], 3), want (['POST', 'PATCH'], 1)
  - lists read one page (comments and files):
      FAIL: the marked comment on the second page is edited: got 'created', want 'updated'
  - a list still full at the last page is returned instead of an error:
      FAIL: a list still full at the last page is an error: no error
  - neutral and skipped count green (marshal's PASSING):
      FAIL: check_state: neutral: got ('success', None), want ('pending', 'neutral')
      FAIL: check_state: skipped: got ('success', None), want ('pending', 'skipped')
  - cancelled is not a failure:
      FAIL: check_state: cancelled: got ('pending', "unknown conclusion 'cancelled'"), want ('failure', None)
  - the skip text of a success is ignored:
      FAIL: check_state: a success whose text says the review was skipped: got ('success', None), want ('pending', 'success, but its text says it was skipped')
  - the oldest run of a check wins:
      FAIL: the newest run of a check is the one that counts (old red, new green): got [{'name': 'ci', 'state': 'failure'}], want [{'name': 'ci', 'state': 'success'}]
  - a head with no check reported is not pending:
      FAIL: no check reported at all is pending, never success: got [], want ['pending']
  - Bugbot's run is not left out:
      FAIL: Bugbot's run is left out: got [{'name': 'Cursor Bugbot', 'state': 'failure'}, {'name': 'ci', 'state': 'success'}], want [{'name': 'ci', 'state': 'success'}]
  - a rename loses `previous_path`, the patch is dropped, `mergeable: null` is not `running`:
      FAIL: a rename carries previous_path: got None, want 'hooks/old.py'
      FAIL: a file carries its patch, which U3a reads for package.json: got '', want '@@ -1 +1 @@ ...'
      FAIL: mergeable null while GitHub computes: running, and mergeable true for the schema: got (True, False), want (True, True)
  - `default_names` ignores `project.default_branch`:
      FAIL: `project.default_branch` is a name of the default branch: got ['trunk'], want ['dev', 'trunk']
  - `default_names` ignores a live origin/HEAD:
      FAIL: a live origin/HEAD names its branch: got ['main', 'master'], want ['trunk']
      FAIL: `project.default_branch` is a name of the default branch: got ['dev'], want ['dev', 'trunk']
  - `--dir` ignored, `--json` printing the line, `--pr` not validated:
      FAIL: --dir writes the row in that folder, not in the phase: got (0, 1), want (1, 0)
      FAIL: --json prints JSON on stdout: evidence 118f4c27... true=0
      FAIL: a bad option --pr abc: exit 2, no row: got (1, 0), want (2, 0)
  - gh failing keeps the checks' exit code instead of 2:
      FAIL: gh failing: exit 2: got 0, want 2
      FAIL: no gh on PATH: exit 2: got 0, want 2
"""
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
for _k in helpers.SESSION_VARS:
    os.environ.pop(_k, None)
s = helpers.Suite()
try:
    from fwx import state  # noqa: E402
    from fwx.core import gh  # noqa: E402
    from fwx.core import verify as core_verify  # noqa: E402
except ImportError as e:
    print("FAIL: cannot import fwx.core.verify and fwx.core.gh: %s" % e)
    sys.exit(1)

# ---- a PATH that holds only what a test puts there (order 10): python3, git, bash, and fakes of gh and npm ------------

NO_GH = helpers.mkdtemp("fwx-bin-")
WITH_GH = helpers.mkdtemp("fwx-bin-gh-")
PATHS = {}
for d in (NO_GH, WITH_GH):
    helpers.link_tool(d, "python3", sys.executable)
    PATHS[d] = helpers.git_tools(d)
    helpers.stub(d, "npm", "import sys\nsys.exit(0)\n")
GH_STATE = os.path.join(helpers.mkdtemp("fwx-ghstate-"), "state.json")
FAKE_GH = r'''#!%s
import json, os, re, sys
path_state = os.environ["FAKE_GH_STATE"]
with open(path_state) as f:
    st = json.load(f)
args = sys.argv[1:]
method, body, target = "GET", None, None
i = 1
while i < len(args):
    if args[i] == "--method":
        method = args[i + 1]; i += 2
    elif args[i] == "--input":
        body = json.loads(sys.stdin.read()); i += 2
    else:
        target = args[i]; i += 1
st["log"].append({"cwd": os.getcwd(), "method": method, "path": target})
def finish(code, text="", err=""):
    with open(path_state, "w") as f:
        json.dump(st, f)
    sys.stdout.write(text); sys.stderr.write(err); sys.exit(code)
if st.get("fail"):
    finish(1, err=st["fail"])
m = re.fullmatch(r"repos/\{owner\}/\{repo\}/issues/(\d+)/comments(\?per_page=(\d+)&page=(\d+))?", target)
if m and method == "GET":
    mine = [c for c in st["comments"] if c["pr"] == int(m.group(1))]
    per, page = int(m.group(3)), int(m.group(4))
    finish(0, json.dumps(mine[(page - 1) * per:page * per]))
if m and method == "POST":
    c = {"id": len(st["comments"]) + 1, "pr": int(m.group(1)), "body": body["body"]}
    st["comments"].append(c)
    finish(0, json.dumps(c))
m = re.fullmatch(r"repos/\{owner\}/\{repo\}/issues/comments/(\d+)", target)
if m and method == "PATCH":
    for c in st["comments"]:
        if c["id"] == int(m.group(1)):
            c["body"] = body["body"]
            finish(0, json.dumps(c))
    finish(1, err="no such comment")
if target in st["routes"]:
    finish(0, json.dumps(st["routes"][target]))
finish(1, err="fake gh: no route for " + target)
''' % sys.executable
helpers.stub(WITH_GH, "gh", FAKE_GH.split("\n", 1)[1])


def gh_reset(**fields):
    st = {"log": [], "comments": [], "routes": {}, "fail": None}
    st.update(fields)
    helpers.write(os.path.dirname(GH_STATE), "state.json", json.dumps(st))


def gh_state():
    with open(GH_STATE, encoding="utf-8") as f:
        return json.load(f)


def writes(st):
    return [c for c in st["log"] if c["method"] != "GET"]


gh_reset()
ENV = dict({k: "" for k in helpers.SESSION_VARS}, PATH=PATHS[NO_GH], FAKE_GH_STATE=GH_STATE)
GH_ENV = dict(ENV, PATH=PATHS[WITH_GH])


def make(recipe, files=None, project=None):
    """A toy repo whose committed `.claude/fwx.json` has `recipe` as its checks (and the other `project` keys given), and the phase folder `.fwx` holds."""
    f = {"README": "toy\n", "sub/x.txt": "x\n",
         ".claude/fwx.json": json.dumps({"schema": 1, "project": dict(project or {}, checks=recipe)})}
    f.update(files or {})
    repo = helpers.toy_repo(f)
    return repo, str(state.new_phase("work", cwd=repo))


def rows(phase):
    return state.read_rows(state.phase_paths(phase)["audit"])


def run(cwd, *args, env=None):
    return helpers.fwx(cwd, "verify", *args, env=dict(ENV, **(env or {})))


def head(cwd):
    return helpers.git(cwd, "rev-parse", "HEAD").strip()


# ---- the three exit codes, each with the row it leaves ----------------------------------------------------------------

repo, phase = make(["true", "echo hello"])
sha = head(repo)
r = run(repo)
s.eq("a green run exits 0", r.returncode, 0)
got = rows(phase)
s.eq("a green run writes one evidence row", [x["kind"] for x in got], ["evidence"])
detail = json.loads(got[0]["detail"]) if got else {}
s.eq("the row carries the sha of HEAD and rc 0", (got[0]["sha"], got[0]["rc"]) if got else None, (sha, "0"))
s.eq("the detail is the evidence: sha, clean, source, commands, rc", detail,
     {"sha": sha, "clean": True, "source": "profile",
      "commands": [{"cmd": "true", "rc": 0}, {"cmd": "echo hello", "rc": 0}], "rc": 0})
s.eq("stdout is the line for the phase report", r.stdout.strip(), "evidence %s true=0 echo hello=0" % sha)
s.ok("progress goes to stderr, with the short sha", "at %s" % sha[:7] in r.stderr, r.stderr)
s.eq("a second run on the same phase is not dirty because of `.fwx/` (the row it wrote)", run(repo).returncode, 0)
s.eq("and writes a second row", len(rows(phase)), 2)

repo, phase = make(["exit 1", "echo second; exit 0"])
r = run(repo)
s.eq("a red check exits 1", r.returncode, 1)
got = rows(phase)
s.eq("a red check writes a row with the sha and rc 1", [(x["sha"], x["rc"]) for x in got], [(head(repo), "1")])
s.eq("every check ran even after the red one",
     json.loads(got[0]["detail"])["commands"] if got else None,
     [{"cmd": "exit 1", "rc": 1}, {"cmd": "echo second; exit 0", "rc": 0}])
s.ok("the red check's command and its exit are named on stderr", "failed exit 1" in r.stderr and "exit 1" in r.stderr, r.stderr)

repo, phase = make([": > ran.marker"])
helpers.write(repo, "README", "changed\n")
r = run(repo)
s.eq("a modified tracked file: exit 2", r.returncode, 2)
s.eq("a dirty tree writes no row", rows(phase), [])
s.ok("a dirty tree runs no check", not os.path.exists(os.path.join(repo, "ran.marker")))
s.ok("a dirty tree says why", "uncommitted" in r.stderr, r.stderr)
helpers.git(repo, "checkout", "--", "README")
helpers.write(repo, "new-file.txt", "untracked\n")
s.eq("an untracked file: exit 2", run(repo).returncode, 2)
os.remove(os.path.join(repo, "new-file.txt"))

repo, phase = make(["true"])
helpers.write(repo, ".fwx/notes.md", "only documents changed\n")
s.eq("a change only under `.fwx/` is not dirty", run(repo).returncode, 0)
helpers.write(repo, ".fwx/notes.md", "again\n")
helpers.write(repo, "sub/y.txt", "y\n")
s.eq("a change under `.fwx/` and another elsewhere is dirty", run(repo).returncode, 2)

repo, phase = make([])
r = run(repo)
s.eq("no recipe and no package.json: exit 2", r.returncode, 2)
s.eq("no recipe writes no row", rows(phase), [])
s.ok("no recipe says so", "no checks defined" in r.stderr, r.stderr)

repo, phase = make([], {"package.json": json.dumps({"scripts": {"test": "x", "lint": "y", "dev": "z"}})})
r = run(repo)
s.eq("no recipe, a package.json with test and lint: exit 0 through npm (a fake one)", r.returncode, 0)
got = rows(phase)
d = json.loads(got[0]["detail"]) if got else {}
s.eq("the package.json scripts are the commands, and the source says so",
     (d.get("source"), [c["cmd"] for c in d.get("commands", [])]), ("package", ["npm run test", "npm run lint"]))

repo, phase = make(["git -c user.email=t@t -c user.name=t -c core.hooksPath=/dev/null commit --allow-empty -q -m moved"])
before = head(repo)
r = run(repo)
s.eq("HEAD moving while the checks run: exit 2", r.returncode, 2)
got = rows(phase)
d = json.loads(got[0]["detail"]) if got else {}
s.eq("it writes a row for the sha it started from, clean false, rc 1",
     (got[0]["sha"], d.get("clean"), got[0]["rc"]) if got else None, (before, False, "1"))
s.ok("the move is said on stderr", "HEAD moved" in r.stderr, r.stderr)

# HEAD moving while GitHub CI runs (the CI path of the gate, not the local one): CodeRabbit 4696262703. A fake `ci_gate.run` commits while
# it "waits" and returns green for the sha it started from. Seen red on the code before the fix:
#   FAIL: HEAD moving while CI ran: exit 2: got 0, want 2
from fwx.core import ci_gate  # noqa: E402
repo, phase = make(["true"])
before = head(repo)
real_ci = ci_gate.run


def moving_ci(root, sha, cfg, say, timeout, protected, commit=True):
    if commit:
        helpers.git(root, "-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.hooksPath=/dev/null", "commit", "--allow-empty", "-q", "-m", "moved")
    return {"sha": sha, "clean": True, "source": "ci", "commands": [{"cmd": "ci:x", "rc": 0}], "rc": 0}


ci_gate.run = moving_ci
try:
    code, ev = core_verify.verify(repo, dir=phase, say=lambda line: None, ci=True)
    got = rows(phase)
    s.eq("HEAD moving while CI ran: exit 2", code, 2)
    s.eq("HEAD moving while CI ran: the row is for the sha CI saw, clean false, rc 1",
         (got[0]["sha"], json.loads(got[0]["detail"]).get("clean"), got[0]["rc"]) if got else None, (before, False, "1"))
    repo, phase = make(["true"])
    ci_gate.run = lambda *a, **k: moving_ci(*a, commit=False, **k)
    code, ev = core_verify.verify(repo, dir=phase, say=lambda line: None, ci=True)
    s.eq("HEAD still while CI ran: exit 0, clean", (code, ev["clean"]), (0, True))
finally:
    ci_gate.run = real_ci

# ---- worktrees, folders and the destination of the row ----------------------------------------------------------------

repo, phase = make(["true"])
wt = helpers.add_worktree(repo, "feature")
helpers.git(wt, "commit", "--allow-empty", "-q", "-m", "work in the worktree")
r = run(wt)
s.eq("from a worktree: exit 0", r.returncode, 0)
got = rows(phase)
s.eq("from a worktree the row lands in the main checkout's phase, with the worktree's HEAD",
     [x["sha"] for x in got], [head(wt)])
s.ok("the worktree's HEAD is not the main checkout's", head(wt) != head(repo))
s.ok("the worktree gets no `.fwx` of its own", not os.path.exists(os.path.join(wt, ".fwx")))
helpers.write(wt, "README", "dirty in the worktree\n")
s.eq("a dirty worktree: exit 2, no new row", (run(wt).returncode, len(rows(phase))), (2, 1))
helpers.git(wt, "checkout", "--", "README")
s.eq("from a subfolder of the worktree: the same checkout", run(os.path.join(wt, "sub")).returncode, 0)
wt_red, phase_red = make(["exit 1"])
wt_red = helpers.add_worktree(wt_red, "red")
s.eq("a red check from a worktree: exit 1", run(wt_red).returncode, 1)
s.eq("and its row is in the main checkout's phase", [x["rc"] for x in rows(phase_red)], ["1"])

repo, phase = make(["true"])
job = os.path.join(repo, ".fwx", "factory", "KEY-1")
os.makedirs(job)
r = run(repo, "--dir", job)
s.eq("--dir: exit 0", r.returncode, 0)
s.eq("--dir writes the row in that folder, not in the phase", (len(rows(job)), len(rows(phase))), (1, 0))
r = run(repo, "--dir", os.path.join(repo, "nowhere"))
s.eq("--dir with no such folder: exit 2", r.returncode, 2)
s.ok("--dir with no such folder creates nothing", not os.path.exists(os.path.join(repo, "nowhere")))
s.eq("and runs no check, writes no row", (len(rows(job)), len(rows(phase))), (1, 0))

repo = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": {"checks": ["true"]}})})
r = run(repo)
s.eq("no phase for the session and no --dir: the exit is the checks' (0)", r.returncode, 0)
s.ok("it says no row was written", "no evidence row was written" in r.stderr, r.stderr)
s.ok("and it makes no `.fwx`", not os.path.exists(os.path.join(repo, ".fwx")))

r = run(helpers.mkdtemp_nogit())
s.eq("outside a git repository: exit 2", r.returncode, 2)
s.ok("outside a git repository says so", "not inside a git repository" in r.stderr, r.stderr)

repo, phase = make(["true"])
for bad in (["--bogus"], ["--pr"], ["--pr", "abc"], ["--pr", "0"], ["--dir"], ["--pr", "--json"]):
    s.eq("a bad option %s: exit 2, no row" % " ".join(bad), (run(repo, *bad).returncode, len(rows(phase))), (2, 0))

r = run(repo, "--json")
s.eq("--json: exit 0", r.returncode, 0)
try:
    parsed = json.loads(r.stdout)
except ValueError:
    parsed = None
s.ok("--json prints JSON on stdout", isinstance(parsed, dict), r.stdout)
if isinstance(parsed, dict):
    s.eq("--json has the facts.evidence shape, plus source and rc", sorted(parsed), ["clean", "commands", "rc", "sha", "source"])
    s.eq("--json is what the row's detail holds", parsed, json.loads(rows(phase)[-1]["detail"]))
    s.eq("--json is the evidence of HEAD, clean, the recipe green", (parsed.get("sha"), parsed.get("clean"), parsed.get("commands")),
         (head(repo), True, [{"cmd": "true", "rc": 0}]))

# ---- the time limit of a check is the project's: project.check_timeout_s (DTC-113) ---------------------------------------
# Seen red on master (the limit was the constant CHECK_TIMEOUT_S, 20 minutes, whatever the file said):
#   FAIL: a check of 2 s with check_timeout_s 1: exit 1 and rc none: got (0, [0]), want (1, [None])
#   FAIL: a check of 2 s with check_timeout_s 1: the limit actually used is named: fwx verify: running 1 check from the project at 8b3f2e7 ...
#   FAIL: check_timeout_s 0 is a configuration error: exit 2, no row: got (0, [{'date': ..., 'kind': 'evidence', ...}]), want (2, [])

NAP = "%s -c 'import time; time.sleep(2)'" % shlex.quote(sys.executable)
repo, phase = make([NAP], project={"check_timeout_s": 1})
r = run(repo)
got = rows(phase)
s.eq("a check of 2 s with check_timeout_s 1: exit 1 and rc none",
     (r.returncode, [c["rc"] for c in json.loads(got[-1]["detail"])["commands"]] if got else []), (1, [None]))
s.ok("a check of 2 s with check_timeout_s 1: the limit actually used is named", "timed out after 1 s" in r.stderr, r.stderr)
# PR 223 review. Seen red: FAIL: a timed-out check says to raise project.check_timeout_s: fwx verify: running 1 check from the project at ...
s.ok("a timed-out check says to raise project.check_timeout_s", "raise `project.check_timeout_s`" in r.stderr, r.stderr)
repo, phase = make([NAP])
s.eq("the same check with no configured limit passes (the default is 1200 s)", run(repo).returncode, 0)
repo, phase = make([NAP], project={"check_timeout_s": 0})
r = run(repo)
s.eq("check_timeout_s 0 is a configuration error: exit 2, no row", (r.returncode, rows(phase)), (2, []))
s.ok("and the error names the key", "project.check_timeout_s" in r.stderr, r.stderr)

# ---- no built-in file-name check: the gate holds the project's checks only -----------------------------------------------
# D2 of 09.4: a one-use or old-version file name never caught an agent's own mistake, so `fwx verify` no longer reads the names of the
# files a branch adds. Seen red on the code that still had the check (d348f8d):
#   FAIL: a branch adding handoff.md, plan-v2.md (beside plan.md), notes.md.bak, brief and checkpoint passes when the project's check passes: got (1, 1, [{'cmd': 'true', 'rc': 0}, {'cmd': 'fwx added-files', 'rc': 1}]), want (0, 0, [{'cmd': 'true', 'rc': 0}])
#   FAIL: a red project check still fails it, and it is the only command of the evidence: got (1, [{'cmd': 'false', 'rc': 1}, {'cmd': 'fwx added-files', 'rc': 1}]), want (1, [{'cmd': 'false', 'rc': 1}])
# Control: `verify` appending a red `fwx added-files` result again for such names brings both back.


def on_branch(files, recipe=("true",), base_files=None):
    """A toy repo on a new branch `work`, one commit past master, adding `files` ({path: text})."""
    repo, phase = make(list(recipe), base_files)
    helpers.git(repo, "checkout", "-q", "-b", "work")
    for rel, text in files.items():
        helpers.write(repo, rel, text)
    helpers.git(repo, "add", "-A", "-f")
    helpers.git(repo, "commit", "-q", "-m", "work")
    return repo, phase


LEFTOVERS = {"handoff.md": "h\n", "plan-v2.md": "p\n", "notes.md.bak": "n\n", "docs/brief-x.md": "b\n", "checkpoint.txt": "c\n"}
repo, phase = on_branch(LEFTOVERS, base_files={"plan.md": "p\n"})
r = run(repo)
d = json.loads(rows(phase)[0]["detail"]) if rows(phase) else {}
s.eq("a branch adding handoff.md, plan-v2.md (beside plan.md), notes.md.bak, brief and checkpoint passes when the project's check passes",
     (r.returncode, d.get("rc"), d.get("commands")), (0, 0, [{"cmd": "true", "rc": 0}]))
s.ok("and says nothing about files", "never committed" not in r.stderr and "NOT RUN" not in r.stderr and "added-files" not in r.stdout, r.stderr)
s.eq("the evidence is of the commit, on a clean tree", (d.get("sha"), d.get("clean")), (head(repo), True))

repo, phase = on_branch(LEFTOVERS, recipe=("false",), base_files={"plan.md": "p\n"})
r = run(repo)
d = json.loads(rows(phase)[0]["detail"]) if rows(phase) else {}
s.eq("a red project check still fails it, and it is the only command of the evidence",
     (r.returncode, d.get("commands")), (1, [{"cmd": "false", "rc": 1}]))

repo, phase = on_branch(LEFTOVERS)
helpers.git(repo, "branch", "-q", "-m", "master", "trunk")
r = run(repo)
s.eq("with no default branch to measure from there is nothing to say: exit 0, no NOT RUN", (r.returncode, "NOT RUN" in r.stderr), (0, False))

# `default_names` stays: execute/prepare.py reads it. An origin/HEAD that points at a branch the remote no longer has does not replace
# main and master.
cfg0 = {"project": {"default_branch": None}}
repo, phase = on_branch({"brief.md": "b\n"})
helpers.git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone")
s.eq("a dangling origin/HEAD: the names are the fallback ones", sorted(core_verify.default_names(repo, cfg0)), ["main", "master"])
helpers.git(repo, "update-ref", "refs/remotes/origin/trunk", "master")
helpers.git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
s.eq("a live origin/HEAD names its branch", sorted(core_verify.default_names(repo, cfg0)), ["trunk"])
s.eq("`project.default_branch` is a name of the default branch", sorted(core_verify.default_names(repo, {"project": {"default_branch": "dev"}})),
     ["dev", "trunk"])

# ---- output: the tail, and no secrets in it ---------------------------------------------------------------------------

loop = "i=0; while [ $i -lt 200 ]; do echo line$i; i=$((i+1)); done; exit 1"
repo, phase = make([loop])
r = run(repo)
s.ok("the tail of a red check holds its last line", "line199" in r.stderr, r.stderr[-300:])
s.ok("and keeps 40 lines, not more", "line160" in r.stderr and "line159" not in r.stderr, r.stderr[-900:])
s.eq("tail: 40 lines", core_verify.tail("\n".join("l%d" % n for n in range(100))).split("\n")[0], "l60")
t = core_verify.tail("ab " * 5000)
s.ok("tail: 4000 characters at most", 0 < len(t) <= 4000, str(len(t)))

repo, phase = make(['echo "name rule: $FWX_TEST_SECRET_TOKEN"; echo "shape rule: $FWX_TEST_PLAIN"; exit 1'])
r = run(repo, env={"FWX_TEST_SECRET_TOKEN": "hunter2hunter2", "FWX_TEST_PLAIN": "ghp_abcdefghijklmnopqrst"})
s.eq("the secret test run is red", r.returncode, 1)
s.ok("the output of the red check is shown", "name rule:" in r.stderr and "shape rule:" in r.stderr, r.stderr)
s.ok("the value of a variable named like a credential is not shown", "hunter2hunter2" not in r.stderr, r.stderr)
s.ok("a token-shaped value is not shown", "ghp_abcdefghij" not in r.stderr, r.stderr)
s.ok("the row holds neither", "hunter2" not in "".join(x["detail"] for x in rows(phase)))

env = {"MY_API_KEY": "abcd1234efgh"}
s.eq("redact: a variable named like a credential", core_verify.redact("k=abcd1234efgh!", env), "k=[redacted]!")
s.eq("redact: a variable not named like one is left", core_verify.redact("k=abcd1234efgh!", {"MY_NAME": "abcd1234efgh"}),
     "k=abcd1234efgh!")
s.eq("redact: a short value is left", core_verify.redact("k=abc", {"MY_API_KEY": "abc"}), "k=abc")
s.eq("redact: a bearer token", core_verify.redact("Authorization: Bearer abcdefghijkl", {}), "Authorization: Bearer [redacted]")
s.eq("redact: the userinfo of a URL", core_verify.redact("clone https://user:pw@example.com/x", {}),
     "clone https://[redacted]@example.com/x")
s.eq("redact: a long run of token characters", core_verify.redact("key " + "A1" * 25, {}), "key [redacted]")
s.eq("redact: ordinary text is left", core_verify.redact("3 passed in 0.1s", {}), "3 passed in 0.1s")

# ---- the limit of a check ---------------------------------------------------------------------------------------------

res = core_verify.run_check("'%s' -c 'import time; time.sleep(30)'" % sys.executable.replace("\\", "/"), ROOT, timeout=1)
s.eq("a check past its limit has no exit status", res["rc"], None)
s.ok("it is killed at the limit, not waited for", res["seconds"] < 10, str(res["seconds"]))
s.ok("and says it timed out", "timed out" in res["output"], res["output"])
s.eq("a timed-out check says so, with its limit: it proved nothing, which is not a red check", (res["timed_out"], res["limit"]), (True, 1))
res = core_verify.run_check("echo out; echo err >&2; exit 3", ROOT)
s.eq("a check's exit status and both streams", (res["rc"], "out" in res["output"], "err" in res["output"]), (3, True, True))
s.eq("a check that ends on its own did not time out", res["timed_out"], False)
s.eq("a command that cannot start did not time out either", core_verify.run_check("true", os.path.join(ROOT, "no-such-folder"))["timed_out"], False)
# A check run with TMPDIR inside a checkout (an agent's scratch folder is one) gets a private TMPDIR under /tmp, removed after; a TMPDIR
# outside any checkout is left alone. Seen red on the code before the swap (run_check passed the environment on as it was):
#   FAIL: TMPDIR inside a checkout: the check's temp dir is outside any work tree: got (1, False), want (0, True)
#   FAIL: TMPDIR inside a checkout: the private folder is under /tmp and gone after the check: <the checkout's own scratch-tmp folder>
# Control: `_child_env` yielding the environment unchanged gives the two FAILs above and keeps "outside" passing.
tmp_toy = helpers.toy_repo()
tmp_inside = os.path.join(tmp_toy, "scratch-tmp")
os.makedirs(tmp_inside)
tmp_probe = ("'%s' -c 'import os, subprocess, tempfile; d = tempfile.gettempdir(); print(os.environ[\"TMPDIR\"]); "
             "raise SystemExit(subprocess.run([\"git\", \"-C\", d, \"rev-parse\", \"--is-inside-work-tree\"], "
             "capture_output=True).returncode == 0)'" % sys.executable.replace("\\", "/"))
saved_tmp = os.environ.get("TMPDIR")
saved_tempdir = tempfile.tempdir
try:
    os.environ["TMPDIR"] = tmp_inside
    tempfile.tempdir = None  # mimic a fresh child process whose tempfile.gettempdir() reads TMPDIR
    res = core_verify.run_check(tmp_probe, tmp_toy)
    private = res["output"].strip().splitlines()[0] if res["output"].strip() else ""
    s.eq("TMPDIR inside a checkout: the check's temp dir is outside any work tree", (res["rc"], private != tmp_inside), (0, True))
    s.ok("TMPDIR inside a checkout: the private folder is outside the repo and gone after the check",
         bool(private) and os.path.basename(private).startswith("fwx-check-")
         and (not os.path.isdir("/tmp") or private.startswith("/tmp/")) and not os.path.exists(private), private)
finally:
    tempfile.tempdir = saved_tempdir
    if saved_tmp is None:
        os.environ.pop("TMPDIR", None)
    else:
        os.environ["TMPDIR"] = saved_tmp
with tempfile.TemporaryDirectory(dir="/tmp" if os.path.isdir("/tmp") else None, prefix="fwx-verify-out-") as tmp_outside:
    try:
        os.environ["TMPDIR"] = tmp_outside
        res = core_verify.run_check(tmp_probe, tmp_toy)
        s.eq("TMPDIR outside a checkout: left as it was", (res["rc"], res["output"].strip()), (0, tmp_outside))
    finally:
        if saved_tmp is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = saved_tmp
s.eq("the line for a report names a missing exit", core_verify.evidence_line("a" * 40, [{"cmd": "x", "rc": None}]),
     "evidence %s x=none" % ("a" * 40))

# Interrupting a running `run_check` kills its whole process group (not just Python), leaving no orphan grandchild.
# Seen red on unfixed core/verify.py (7b560c1):
#   FAIL: interrupted run_check: grandchild dies with the process group within 2 s: grandchild pid 160758 still alive after SIGINT
# Control: removing `except BaseException:` in core/verify.py `run_check()` reproduces the FAIL above.
sig_dir = helpers.mkdtemp("fwx-verify-sig-")
pid_file = os.path.join(sig_dir, "grandchild.pid")
sig_cmd = "sleep 60 & p=$!; printf '%%d\\n' \"$p\" > %s.tmp && mv %s.tmp %s; wait" % (
    shlex.quote(pid_file), shlex.quote(pid_file), shlex.quote(pid_file))
sig_runner = ("import signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler); "
              "sys.path.insert(0, %r); from fwx.core import verify; "
              "verify.run_check(%r, %r, timeout=60)") % (os.path.join(ROOT, "lib"), sig_cmd, sig_dir)


def _pid_dead(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    try:
        with open("/proc/%d/stat" % pid, encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True


if not os.path.isdir("/proc"):  # SIGINT to a child (Windows has none) and the grandchild read in /proc (macOS has none)
    helpers.not_run_case("interrupted run_check", "no /proc to read the grandchild in, and Windows sends no SIGINT to a child (test_spawn_cleanup covers the tree kill)")
else:
    gpid = None
    sig_child = subprocess.Popen([sys.executable, "-c", sig_runner], env=helpers.clean_env(),
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 10.0 * helpers.time_scale()
        while time.monotonic() < deadline and not os.path.exists(pid_file) and sig_child.poll() is None:
            time.sleep(0.05)
        if os.path.exists(pid_file):
            text = open(pid_file, encoding="utf-8").read().strip()
            if text.isdigit():
                gpid = int(text)
        s.ok("interrupted run_check: grandchild pid recorded", gpid is not None and not _pid_dead(gpid),
             "gpid=%r poll=%r" % (gpid, sig_child.poll()))
        sig_child.send_signal(signal.SIGINT)
        try:
            sig_child.wait(timeout=5.0 * helpers.time_scale())
        except subprocess.TimeoutExpired:
            helpers.deliberate_kill("test_verify sigint child timeout")
            sig_child.kill()
            sig_child.wait()
        dead = False
        if gpid is not None:
            end = time.monotonic() + 2.0 * helpers.time_scale()
            while time.monotonic() < end:
                if _pid_dead(gpid):
                    dead = True
                    break
                time.sleep(0.05)
        s.ok("interrupted run_check: grandchild dies with the process group within 2 s", dead,
             "grandchild pid %r still alive after SIGINT" % (gpid,))
    finally:
        if gpid is not None and not _pid_dead(gpid):
            try:
                helpers.deliberate_kill("test_verify sigint grandchild cleanup")
                os.kill(gpid, signal.SIGKILL)
            except OSError:
                pass
        if sig_child.poll() is None:
            helpers.deliberate_kill("test_verify sigint child cleanup")
            sig_child.kill()
            sig_child.wait()

# ---- the comment on the PR, through a fake gh ------------------------------------------------------------------------

repo, phase = make(["true"])
gh_reset()
r = run(repo, "--pr", "7", env=GH_ENV)
st = gh_state()
s.eq("--pr 7 on a green run: exit 0", r.returncode, 0)
s.eq("--pr 7 created one comment, on PR 7", [(c["pr"], c["body"].split("\n")[0]) for c in st["comments"]],
     [(7, "<!-- fwx:evidence -->")])
s.ok("the comment carries the evidence line", "evidence %s true=0" % head(repo) in st["comments"][0]["body"] if st["comments"] else False)
s.eq("gh ran in the repository's checkout", {c["cwd"] for c in st["log"]}, {repo})
s.eq("gh was asked for the comments first, then to create", [(c["method"], c["path"]) for c in st["log"]],
     [("GET", "repos/{owner}/{repo}/issues/7/comments?per_page=100&page=1"),
      ("POST", "repos/{owner}/{repo}/issues/7/comments")])
r = run(repo, "--pr", "7", env=GH_ENV)
s.eq("the same commit again: exit 0", r.returncode, 0)
s.eq("the same commit again writes nothing to GitHub", len(writes(gh_state())), 1)
helpers.git(repo, "commit", "--allow-empty", "-q", "-m", "two")
r = run(repo, "--pr", "7", env=GH_ENV)
st = gh_state()
s.eq("the second verify --pr 7 edits the comment and creates no other",
     ([c["method"] for c in writes(st)], len(st["comments"])), (["POST", "PATCH"], 1))
body = (st["comments"] or [{"body": ""}])[0]["body"]
s.ok("the comment now names the new commit", head(repo) in body, body)
s.eq("it edited the comment it had created", [c["path"] for c in writes(st)[1:2]], ["repos/{owner}/{repo}/issues/comments/1"])

repo, phase = make(["exit 1"])
gh_reset()
r = run(repo, "--pr", "7", env=GH_ENV)
s.eq("a red run with --pr: exit 1, the comment is still posted", (r.returncode, len(gh_state()["comments"])), (1, 1))
s.ok("the comment says cmd=rc", "exit 1=1" in gh_state()["comments"][0]["body"] if gh_state()["comments"] else False)

repo, phase = make(["true"])
helpers.write(repo, "README", "dirty\n")
gh_reset()
r = run(repo, "--pr", "7", env=GH_ENV)
s.eq("a dirty tree with --pr: exit 2 and gh is never called", (r.returncode, gh_state()["log"]), (2, []))

repo, phase = make(["true"])
gh_reset(fail="HTTP 401: Bad credentials")
r = run(repo, "--pr", "7", env=GH_ENV)
s.eq("gh failing: exit 2", r.returncode, 2)
s.eq("gh failing: the evidence row is written", [x["rc"] for x in rows(phase)], ["0"])
s.ok("gh failing: gh's own error is on stderr", "HTTP 401: Bad credentials" in r.stderr, r.stderr)
r = run(repo, "--pr", "7")
s.eq("no gh on PATH: exit 2", r.returncode, 2)
s.eq("no gh on PATH: the row is written too", len(rows(phase)), 2)
s.ok("no gh on PATH: the error names gh", "gh is not installed" in r.stderr, r.stderr)
gh_reset()

# ---- the adapter itself: pages, marker, errors ------------------------------------------------------------------------

saved = {k: os.environ.get(k) for k in ("PATH", "FAKE_GH_STATE")}
os.environ["PATH"], os.environ["FAKE_GH_STATE"] = PATHS[WITH_GH], GH_STATE
try:
    marker = "<!-- fwx:evidence -->"
    fillers = [{"id": n, "pr": 9, "body": "chatter %d" % n} for n in range(1, 101)]
    gh_reset(comments=fillers + [{"id": 101, "pr": 9, "body": marker + "\nold"}])
    s.eq("the marked comment on the second page is edited", gh.upsert_comment(9, marker, marker + "\nnew", cwd=ROOT), "updated")
    st = gh_state()
    s.eq("and no second one is created", ([c["method"] for c in writes(st)], len(st["comments"])), (["PATCH"], 101))
    s.eq("the edit went to comment 101", [c["path"] for c in writes(st)[:1]], ["repos/{owner}/{repo}/issues/comments/101"])
    s.eq("a comment without the marker is created", gh.upsert_comment(10, marker, marker + "\nx", cwd=ROOT), "created")
    s.eq("a body that already is the one asked for is unchanged", gh.upsert_comment(9, marker, marker + "\nnew", cwd=ROOT),
         "unchanged")
    for bad in ((0, marker, marker), (True, marker, marker), (7, marker, "no marker here"), (7, "", "x")):
        try:
            gh.upsert_comment(*bad, cwd=ROOT)
            s.ok("upsert_comment refuses %r" % (bad,), False, "no error")
        except ValueError:
            s.ok("upsert_comment refuses %r" % (bad,), True)

    saved_max = gh.MAX_PAGES
    gh.MAX_PAGES = 2
    gh_reset(comments=[{"id": n, "pr": 9, "body": "chatter %d" % n} for n in range(1, 201)])
    try:
        gh.pages("repos/{owner}/{repo}/issues/9/comments", cwd=ROOT)
        s.ok("a list still full at the last page is an error", False, "no error")
    except gh.GhError as e:
        s.ok("a list still full at the last page is an error that says truncated", "truncated" in str(e), str(e))
    finally:
        gh.MAX_PAGES = saved_max
    gh_reset(fail="boom")
    try:
        gh.api("repos/{owner}/{repo}/issues/9/comments", cwd=ROOT)
        s.ok("a gh failure is a GhError", False, "no error")
    except gh.GhError as e:
        s.ok("a gh failure is a GhError with gh's message", "boom" in str(e), str(e))
finally:
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

# ---- two checkouts of one repo never run the recipe at the same time (the gate lock) ----------------------------------
# Control, on the code before the lock: the second gate started while the first was still inside its check, so the case below
# FAILed with "two gates of one repo ran one after the other: second started <t>, first ended <t>" (the exact output is in the PR).

# The order is forced, not timed: the first check holds the lock until the test writes `release`, and the test writes it only
# once the second gate has printed its waiting line. A loaded machine cannot let the second arrive after the first has finished.
stamp_dir = helpers.mkdtemp("fwx-gate-")  # outside every checkout, so the trees stay clean
stamps = os.path.join(stamp_dir, "out")
release = os.path.join(stamp_dir, "release")
os.makedirs(stamps)
stamp = helpers.write(stamp_dir, "stamp.py", "import json, os, sys, time\n"
                      "t0 = time.time()\nopen(os.path.join(sys.argv[1], '%d.start' % os.getpid()), 'w').close()\n"
                      "for _ in range(300):\n    if os.path.exists(sys.argv[2]):\n        break\n    time.sleep(0.1)\n"
                      "json.dump([t0, time.time()], open(os.path.join(sys.argv[1], '%d.json' % os.getpid()), 'w'))\n")
repo, phase = make(["python3 %s %s %s" % (shlex.quote(stamp), shlex.quote(stamps), shlex.quote(release))])
other = helpers.add_worktree(repo, "gate-b")
FWX = [sys.executable, os.path.join(ROOT, "bin", "fwx"), "verify", "--dir", phase]
first = subprocess.Popen(FWX, cwd=repo, env=helpers.clean_env(**ENV), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
for _ in range(300):  # start the second only once the first is inside its check, so the second has to wait if there is a lock
    if first.poll() is not None or any(f.endswith(".start") for f in os.listdir(stamps)):
        break
    time.sleep(0.1)
second = subprocess.Popen(FWX, cwd=other, env=helpers.clean_env(**ENV), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
# its stderr is read by a thread: select() takes no pipe on Windows
chunks = []
reader = threading.Thread(target=lambda: chunks.extend(iter(lambda: os.read(second.stderr.fileno(), 4096), b"")), daemon=True)
reader.start()
for _ in range(150):  # up to 30 s for the second to say it waits; without a lock it never does and its check waits for `release` too
    if b"waiting for another gate" in b"".join(chunks) or second.poll() is not None:
        break
    time.sleep(0.2)
open(release, "w").close()
out1, err1 = first.communicate(timeout=120)
second.wait(timeout=120)
reader.join(10)
err2 = b"".join(chunks).decode("utf-8", "replace")
s.eq("both gates of the one repo are green", (first.returncode, second.returncode), (0, 0))
times = sorted(json.load(open(os.path.join(stamps, f))) for f in os.listdir(stamps) if f.endswith(".json"))
s.eq("both gates ran their check", len(times), 2)
if len(times) == 2:
    s.ok("two gates of one repo ran one after the other: second started %.1f, first ended %.1f" % (times[1][0], times[0][1]),
         times[1][0] >= times[0][1])
common = helpers.git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
lock = os.path.join(os.path.normpath(common), "fwx", "gate.lock")  # git answers C:/x on Windows
waited = [e for e in (err1, err2) if "fwx: waiting for another gate of this repo to finish (lock %s)" % lock in e]
s.eq("exactly one of them said it was waiting, naming the lock", len(waited), 1)

r = helpers.fwx(repo, "verify", "--dir", phase, env=ENV)
s.ok("a gate on its own does not wait", "waiting for another gate" not in r.stderr and r.returncode == 0, r.stderr)

# A check of the recipe that itself runs `fwx verify` on the repo does not wait for the lock its own gate holds (the lock path is
# exported as FWX_GATE_LOCK while it is held). Control, on the head before that: the inner gate blocked in flock until the outer
# one killed the check at its 6 s limit, so the outer gate ended red: "FAIL: a check that runs fwx verify on the same repo does
# not deadlock on the gate lock: exit 1 in 6.x s".
inner = "%s %s verify" % (shlex.quote(sys.executable), shlex.quote(os.path.join(ROOT, "bin", "fwx")))
repo, phase = make(['[ -n "$FWX_TEST_INNER" ] || FWX_TEST_INNER=1 %s' % inner], project={"check_timeout_s": 6})
t0 = time.monotonic()
r = helpers.fwx(repo, "verify", "--dir", phase, env=ENV)
took = time.monotonic() - t0
s.ok("a check that runs fwx verify on the same repo does not deadlock on the gate lock: exit %s in %.1f s" % (r.returncode, took),
     r.returncode == 0, r.stderr)

r = helpers.fwx(ROOT, "help")
s.ok("`fwx help` lists verify", any(line.split()[:2] == ["fwx", "verify"] for line in r.stdout.splitlines()), r.stdout)

s.done()
