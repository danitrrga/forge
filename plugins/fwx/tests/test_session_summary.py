#!/usr/bin/env python3
"""`fwx session --json` carries what a status chip needs: `project`, `stage`, `part`, `parts` and `branch`, added to the
keys `state.resolve` already gave (those are unchanged), read from the phase's audit.tsv.

Rules the test holds: `project` is the `project.name` of `.claude/fwx.json` and null where that file is missing; `stage` is the
phase's last stage row, read as `fwx phase list` reads it; `part` is N of the last stage row whose detail says `part <N>`
and `parts` is the number of subphases, or 1 (both null when no stage row names a part); `branch` is B of the last stage row whose detail says `branch <B>` (the row of
`reviewing part 1` does not repeat it); with no phase every new key is null.

`progress` (0 to 1, null with no phase or off the line) is `stages.progress` of the stage the summary reports (the latest row across the phase and its subphases): the owner's rule, nine
stages, each finished one counting 1 and `executing` counting by its parts done (see its docstring).

Seen red on master before the keys existed (a toy repo whose phase has `executing part 1 branch fwx/x`):
  FAIL: executing part 1 of 2: project, stage, part, parts, branch: got ('MISSING', 'MISSING', 'MISSING', 'MISSING', 'MISSING'), want ('toy', 'executing', 1, 2, 'fwx/x')
  (8 of 14 checks failed)
Progress seen red on the first formula (`4 + P` units, part 1 of 2 executing = 4 of 6 = 0.667), before the owner's rule replaced it:
  FAIL: progress: executing, part 1 of 2 in hand and none finished: 4 of 9: got 0.667, want 0.444
  FAIL: progress: executing, part 2 of 2 (part 1 finished): 4.5 of 9: got 0.833, want 0.5
Control on the new formula, `executing` counting the part in hand as finished (`(n - 1)` written `n`), seen red:
  FAIL: progress: executing, part 1 of 2 in hand and none finished: 4 of 9: got 0.5, want 0.444
Control, the ConfigError of a broken fwx.json not caught in `state.summary`, seen red:
  FAIL: a broken fwx.json: session --json still answers, project null: got (2, 'MISSING', False), want (0, None, True)
  (the helper's own FAIL before it: fwx session: .../.claude/fwx.json: is not valid JSON ...)
Control, `part` read from the first stage row instead of the last (`if part and out["part"] is None`), seen red:
  FAIL: a later row `executing part 2 corrections`: part and branch: got (1, 'fwx/x'), want (2, 'fwx/x')
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import state  # noqa: E402
from fwx.core import stages  # noqa: E402

for _k in helpers.SESSION_VARS:
    os.environ.pop(_k, None)
s = helpers.Suite()
ENV = dict({k: "" for k in helpers.SESSION_VARS}, CLAUDE_CODE_SESSION_ID="sess-sum")
NEW = ("project", "stage", "part", "parts", "branch")
OWN = NEW + ("progress", "part_stages", "part_repos")  # what state.summary and the command add to what state.resolve gives
# Seen red on bb9754c with `part_repos` missing from OWN (the command added it, the test took it for an old key):
#   FAIL: no phase: the old keys are what state.resolve returns: got {... 'part_repos': None}, want {... 'paths': {}}
# Progress followed the phase folder's own last row, not the summary's stage (a phase row `executing`, then a subphase row `reviewing part 1` of 2), seen red before the fix (DTC-125):
#  FAIL: progress follows the stage the summary reports (reviewing, part 1 of 2: 0.5), not the phase folder's own last row (executing: 0.444): got ('reviewing', 0.444), want ('reviewing', 0.5)
# Passing: python3 plugins/fwx/tests/test_session_summary.py
SHA = "a" * 40


def session(repo):
    r = helpers.fwx(repo, "session", "--json", env=ENV)
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        s.ok("session --json prints JSON in %s" % os.path.basename(repo), False, r.stdout + r.stderr)
        return r.returncode, {}


def new_keys(got):
    return tuple(got.get(k, "MISSING") for k in NEW)


def stage(phase, detail):
    state.append_audit(phase, "stage", detail, sha=SHA)


FILES = {"README": "toy\n", ".gitignore": ".fwx/\n", ".claude/fwx.json": json.dumps({"project": {"name": "toy"}})}

# ---- no phase: the new keys are null, the old ones are state.resolve's, byte for byte -------------------------------
repo = helpers.toy_repo(FILES)
rc, got = session(repo)
s.eq("no phase: exit code 1 as before", rc, 1)
s.eq("no phase: project is the configured name, the rest null", new_keys(got), ("toy", None, None, None, None))
old = {k: v for k, v in got.items() if k not in OWN}
s.eq("no phase: progress is null", got.get("progress", "MISSING"), None)
s.eq("no phase: the old keys are what state.resolve returns", old, state.resolve(repo, session="sess-sum"))

# ---- a phase at executing, part 1 of 2 --------------------------------------------------------------------------------
r = helpers.fwx(repo, "phase", "new", "alpha", env=ENV)
phase = r.stdout.strip()
state.new_subphase(phase, "first")
state.new_subphase(phase, "second")
rc, got = session(repo)
s.eq("a phase with no stage row: nothing names a part, so stage, part, parts and branch are null", new_keys(got), ("toy", None, None, None, None))
rc, got = session(repo)
s.eq("a phase with no stage row: progress 0 (it is in discuss)", got.get("progress", "MISSING"), 0.0)
stage(phase, "executing part 1 branch fwx/x")
rc, got = session(repo)
s.eq("executing part 1 of 2: progress", got.get("progress", "MISSING"), 0.5)
s.eq("executing part 1 of 2: project, stage, part, parts, branch", new_keys(got), ("toy", "executing", 1, 2, "fwx/x"))
s.eq("executing part 1 of 2: exit code", rc, 0)
s.eq("executing part 1 of 2: the old keys are state.resolve's", {k: v for k, v in got.items() if k not in OWN},
     state.resolve(repo, session="sess-sum"))
stage(phase, "reviewing part 1")
rc, got = session(repo)
s.eq("a row that names no branch: the branch of the earlier row stays", new_keys(got), ("toy", "reviewing", 1, 2, "fwx/x"))
stage(phase, "executing part 2 corrections")
rc, got = session(repo)
s.eq("a later row `executing part 2 corrections`: part and branch", (got.get("part"), got.get("branch")), (2, "fwx/x"))
stage(phase, "closing")
rc, got = session(repo)
s.eq("a last row with no part: stage moves on, the last part named stays", (got.get("stage"), got.get("part")), ("closing", 2))

# ---- progress: the owner's rule, eight stages (nine until the UI walk's stage was deleted), a finished stage counts 1, `executing` counts by its parts done
# 4 stages done and part 1 of 2 finished (part 2 executing) is 4.5 of 8; part 1 executing and none finished is 4 of 8.
# Seen red on master (nine stages, `ui-walk` among them): FAIL: progress: executing, part 1 of 2 in hand and none finished: 4 of 8: got 0.444, want 0.5
s.eq("progress: executing, part 1 of 2 in hand and none finished: 4 of 8", stages.progress("executing", 1, 2), 0.5)
s.eq("progress: executing, part 2 of 2 (part 1 finished): 4.5 of 8", stages.progress("executing", 2, 2), 0.562)
s.eq("progress: the stages before execution count 1 each", [stages.progress(k, None, 2) for k in stages.SESSION_ORDER[:4]],
     [0.0, 0.125, 0.25, 0.375])
s.eq("progress: the checks of a part that is not the last add nothing past its executing share",
     (stages.progress("reviewing", 1, 2), stages.progress("phase-review", 1, 2)), (0.562, 0.562))
s.eq("progress: on the last part reviewing and phase-review are 5 and 6 of 8",
     [stages.progress(k, 2, 2) for k in ("reviewing", "phase-review")], [0.625, 0.75])
s.eq("progress: closed is 8 of 8", stages.progress("closed", 2, 2), 1.0)
s.eq("progress: no part named is part 1 of 1", (stages.progress("executing"), stages.progress("reviewing")), (0.5, 0.625))
s.eq("progress: a part past the last is held at the last", stages.progress("executing", 9, 2), 0.562)
s.eq("progress: never goes down as the stage advances on a one-part phase",
     [stages.progress(k, 1, 1) for k in stages.SESSION_ORDER] == sorted(stages.progress(k, 1, 1) for k in stages.SESSION_ORDER), True)
s.eq("progress: cancelled, a factory stage and an unknown stage have no place", [stages.progress(k, 1, 1) for k in ("cancelled", "claimed", "nope")],
     [None, None, None])
# the table's own session stages: a stage added to data/stages.json without a place on the line fails here
table = stages.load()["session"]
all_stages = set(table["transitions"]) | {t for to in table["transitions"].values() for t in to}
s.ok("progress: looked at %d session stages of data/stages.json" % len(all_stages), len(all_stages) >= 8, str(sorted(all_stages)))
s.eq("progress: SESSION_ORDER holds every session stage of data/stages.json but the terminal `cancelled`",
     sorted(all_stages - {"cancelled"}), sorted(stages.SESSION_ORDER))
rc, got = session(repo)
s.eq("session --json: progress at `closing` is none (not a stage of the table)", got.get("progress", "MISSING"), None)

# ---- parts running in parallel: each subphase's own rows are read, so each part shows its stage and branch ----------------
# Rows carry a date (a sortable token here: a date literal trips the private-data lint); the summary reads the phase's and every subphase's together, oldest first, and the latest row wins.
par = helpers.toy_repo(FILES)
pp = helpers.fwx(par, "phase", "new", "para", env=ENV).stdout.strip()
sub1, sub2 = state.new_subphase(pp, "first"), state.new_subphase(pp, "second")


def row(folder, date, detail):
    state.append_row(os.path.join(str(folder), "audit.tsv"), state.AUDIT_COLUMNS, [date, "stage", SHA, detail, ""])


row(pp, "d0", "executing")
row(sub1, "d1", "executing part 1 branch fwx/p1")
row(sub2, "d2", "executing part 2 branch fwx/p2")
rc, got = session(par)
s.eq("the summary names part 2's stage: the latest row is in its subphase", new_keys(got), ("toy", "executing", 2, 2, "fwx/p2"))
row(sub1, "d3", "reviewing part 1")
rc, got = session(par)
s.eq("part 1 reviewing is the latest row: stage and part are its, the branch stays the last one named",
     new_keys(got), ("toy", "reviewing", 1, 2, "fwx/p2"))
s.eq("progress follows the stage the summary reports (reviewing, part 1 of 2: 0.562), not the phase folder's own last row (executing: 0.5)",
     (got.get("stage"), got.get("progress", "MISSING")), ("reviewing", 0.562))
s.eq("part_stages names each part's own stage and branch",
     got.get("part_stages", "MISSING"),
     [{"part": 1, "stage": "reviewing", "branch": "fwx/p1"}, {"part": 2, "stage": "executing", "branch": "fwx/p2"}])
row(pp, "d4", "closing")
rc, got = session(par)
s.eq("a later phase row moves the stage on, the parts keep theirs",
     (got.get("stage"), [(p["part"], p["stage"]) for p in got.get("part_stages") or []]), ("closing", [(1, "reviewing"), (2, "executing")]))
rc, got = session(helpers.toy_repo(FILES))
s.eq("no phase: part_stages is null", got.get("part_stages", "MISSING"), None)

# ---- no subphases: parts is 1 -------------------------------------------------------------------------------------------
one = helpers.toy_repo(FILES)
p1 = helpers.fwx(one, "phase", "new", "solo", env=ENV).stdout.strip()
stage(p1, "executing part 1 branch fwx/solo")
rc, got = session(one)
s.eq("no subphases: parts is 1", new_keys(got), ("toy", "executing", 1, 1, "fwx/solo"))

# ---- no .claude/fwx.json: project is null (the chip hides) --------------------------------------------------------------
bare = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n"})
helpers.fwx(bare, "phase", "new", "x", env=ENV)
rc, got = session(bare)
s.eq("no .claude/fwx.json: project is null", got.get("project", "MISSING"), None)

# ---- a broken .claude/fwx.json: `fwx session --json` works as it did, project null ----------------------------------------------
broken = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n", ".claude/fwx.json": "{not json"})
helpers.fwx(broken, "phase", "new", "x", env=ENV)
rc, got = session(broken)
s.eq("a broken fwx.json: session --json still answers, project null", (rc, got.get("project", "MISSING"), bool(got.get("phase_dir"))), (0, None, True))

# ---- outside a repository: still exit 2, no traceback --------------------------------------------------------------------
nogit = helpers.mkdtemp_nogit()
r = helpers.fwx(nogit, "session", "--json", env=ENV)
s.eq("outside a repository: exit code 2", r.returncode, 2)
s.ok("outside a repository: no traceback", "Traceback" not in r.stderr, r.stderr[-300:])

s.done()
