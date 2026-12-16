#!/usr/bin/env python3
"""`fwx wave run` on a base that is red because of this part's own merged waves (heal 13, lane L1b; DTC-357; lib/fwx/execute/prepare.py `base_fix`,
execute/run.py `fix_base`). Today a red base stops needs-owner before any worker (`RedBase`), so a part whose waves 1-4 merged and left CI red could not be
fixed by fwx: `--fix` and a new run both check the base first. Now a red base on a phase branch that carries a commit with this part's `Fwx-Task: <part>/` trailer
goes to a fixer (a mechanical round, as a red gate does), then the run carries on; a red base with no such commit, and a CI answer that is not red, still stop.
The world is wave_run_world.py's: the recipe `BAD` is red while the file BAD exists; a commit on the phase branch adds it.
Seen red on the code before it:
  FAIL: own red base: the run is done: got "run <id> needs-owner/failed: base <sha> is red: ..." (exit 1, no Orca call), want done
  FAIL: own red base: one fixer, then the task: got [], want ['fix-1', 'T1']
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
from test_wave_prepare import task  # noqa: E402
from wave_run_world import BAD, ROOT, WORLDS, WORLDS_LOCK, line_of, units, world  # noqa: E402

s = helpers.Suite()


def red_world(trailer):
    """A phase branch whose head holds a file that makes the recipe red, committed with (or without) this part's task trailer."""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], recipe=(BAD,), behave={"units": {"fix-1": {"mode": "ok", "files": {"BAD": None}}}})
    helpers.write(w.cwd, "BAD", "1\n")
    helpers.git(w.cwd, "add", "-A")
    helpers.git(w.cwd, "commit", "-q", "-m", "an earlier wave", *(["-m", "Fwx-Task: %s/T0" % os.path.basename(w.part)] if trailer else []))
    return w


def case_own(root, S):
    w = red_world(True)
    r = w.run(root=root)
    m = line_of(r)
    S.ok("own red base: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("own red base: one fixer, then the task", units(w), ["fix-1", "T1"])
    if m:
        S.eq("own red base: one mechanical round spent", len(w.steps(m.group(1), "fix-round")), 1)
        try:
            with open(os.path.join(w.common, "fwx", "runs", m.group(1), "briefs", "_fix-1.md"), encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            text = "unreadable: %s" % e
        S.ok("own red base: the fixer's brief names the red check", "is red" in text and "BAD" in text, "brief %r" % text[:200])


def case_not_own(root, S):
    w = red_world(False)
    r = w.run(root=root)
    S.eq("red base of nobody's: exit 1, no Orca call (as before)", (r.returncode, w.calls()), (1, []))


CASES = [case_own, case_not_own]

if __name__ == "__main__":
    try:
        picked = [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]
        for case in picked:
            case(ROOT, s)
    finally:
        with WORLDS_LOCK:
            worlds = list(WORLDS)
        for w in worlds:
            w.stop()
    s.done()
