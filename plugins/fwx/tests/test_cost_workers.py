#!/usr/bin/env python3
r"""lib/fwx/execute/cost.py (17 T2): the workers of a phase (or one subpart) read into Claude $ per role, Gemini seats, fallbacks and wall time.

A toy runs folder holds two runs of one phase (two subparts), a run of another phase, and a toy projects folder holds the transcripts of the
workers by Claude Code's folder key of each worktree. It must give the exact $ per role, Gemini seats counted and never priced, a council
fallback and a failed Gemini seat with their one-line reasons, review seats per pass, each run's wall time, a council seat that fell back from
Gemini to Claude billed once, and a role whose worker has no transcript folder `NOT RUN, NOT ARMED (looked for 2, found 1)`.

Seen red on the code before it: `AttributeError: module 'fwx.execute.cost' has no attribute 'workers_cost'`; then, on variants of cost.py:
  matching a worker by unit and role and taking the last worktree (heal 09's analyze.py):  FAIL: council fallback $: got 'NOT RUN, NOT ARMED (looked for 3, found 2)', want '$4.00'
  a missing folder counted as found, so summed as zero:                                     FAIL: executor: got '$8.00', want 'NOT RUN, NOT ARMED (looked for 3, found 2)'
  an unpriced model summed as $0:                                                           FAIL: verifier: got '$0.00', want 'no price for claude-mystery-9'
r2-F1, a stopped seat's reason read from its last progress line instead of the run's fallback why:
  FAIL: failed gemini seats: got [('r1-council', 'Waiting for test_wave_run.py to finish.')], want [('r1-council', 'Orca could not start the council seat (antigravity, gemini-4-neon): quota')]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib"))
from fwx.execute import cost  # noqa: E402

s = helpers.Suite()
M = 1_000_000
tmp = helpers.mkdtemp("fwx-cost-workers-")
runs = os.path.join(tmp, "fwx", "runs")
proj = os.path.join(tmp, "projects")
phase = os.path.join(tmp, "phases", "20-toy")
other = os.path.join(tmp, "phases", "21-other")


def line(mid, model, inp, out=0):
    return json.dumps({"type": "assistant", "message": {"id": mid, "model": model, "role": "assistant", "usage": {
        "input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}})


def transcript(wt, model, inp, out=0, name="s.jsonl"):
    d = os.path.join(proj, cost.folder_key(wt))
    os.makedirs(d, exist_ok=True)
    one = line("m1", model, inp, out)
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(one + "\n" + one + "\n")  # a message repeated on two lines counts once


made = []


def worker(unit, role, agent="claude", model="opus", state="succeeded", attempt=1, why=None, tokens=None):
    made.append(unit)
    wt = os.path.join(tmp, "wt", "%d-%s-%d" % (len(made), unit, attempt))
    rec = {"unit": unit, "role": role, "worktree": wt, "dispatch": "d", "state": state, "released": True, "line": why, "agent": agent, "model": model, "attempt": attempt}
    if tokens:
        transcript(wt, *tokens)
    return "%s/%d" % (unit, attempt), rec


def run(name, part, started, workers, steps=(), fallback=None):
    d = os.path.join(runs, name)
    os.makedirs(d)
    st = {"run": name, "part_dir": part, "started": started, "workers": dict(workers), "fallback": fallback}
    with open(os.path.join(d, "state.json"), "w", encoding="utf-8") as f:
        json.dump(st, f)
    for n, end in steps:
        p = os.path.join(d, n)
        open(p, "w").write("{}")
        os.utime(p, (end, end))


sub1, sub2 = os.path.join(phase, "20.1-first"), os.path.join(phase, "20.2-second")
why = "Orca could not start the council seat (antigravity, gemini-4-neon): quota\nsecond line"
run("20.1-first-aaa-1", sub1, 1000.0, [
    worker("T1", "executor", tokens=("claude-opus-5-5", 1 * M)),                        # $4.00
    worker("fix1", "executor", model="sonnet", tokens=("claude-sonnet-5-5", 1 * M)),    # $2.00
    worker("r1", "reviewer", tokens=("claude-opus-5-5", 2 * M)),                         # $8.00
    worker("r1-sec", "security-reviewer", model="sonnet", tokens=("claude-sonnet-5-5", 1 * M)),  # $2.00
    worker("r1-verifier", "review-verifier", model="sonnet", tokens=("claude-mystery-9", 1 * M)),
    worker("r1-council", "reviewer", agent="antigravity", model="gemini-4-neon", state="stopped", why="Waiting for test_wave_run.py to finish."),  # Gemini, hit its quota: Orca stops it (never "failed") and falls back
    worker("r1-council", "reviewer", model="sonnet", attempt=2, tokens=("claude-sonnet-5-5", 2 * M)),  # the fallback: $4.00, billed once
    worker("r2", "reviewer", model="sonnet", tokens=("claude-sonnet-5-5", 1 * M)),       # $2.00
    worker("r2-council", "reviewer", agent="antigravity", model="gemini-4-neon"),        # Gemini, no tokens to read, not a failure
], steps=[("1-review.json", 1300.0), ("2-findings.json", 1600.0), ("4-cleanup.json", 9000.0)],
    fallback={"model": "sonnet", "why": why})
run("20.2-second-bbb-1", sub2, 5000.0, [
    worker("T2", "executor"),  # a folder that is gone (another HOME, or already removed)
    worker("T3", "executor", tokens=("claude-opus-5-5", 1 * M)),
], steps=[("1-x.json", 5120.0)])
# r1-F3: a conflict resolver (unit resolve-N, role executor) is a fixer's work: its tokens are counted
run("20.3-third-ddd-1", os.path.join(phase, "20.3-third"), 7000.0, [worker("resolve-1", "executor", model="sonnet", tokens=("claude-sonnet-5-5", 2 * M))])  # $4.00
run("21-other-ccc-1", other, 100.0, [worker("T1", "executor", tokens=("claude-opus-5-5", 9 * M))])

got = cost.workers_cost(runs, phase, proj)
r = got["roles"]
text = lambda k: cost.role_text(r[k])  # noqa: E731
s.eq("runs of the phase", [x["run"] for x in got["runs"]], ["20.1-first-aaa-1", "20.2-second-bbb-1", "20.3-third-ddd-1"])
# r1-F2: the cleanup step is written when the phase closes, long after the run ended: it is no end of the run
s.eq("wall time of each run", [x["wall"] for x in got["runs"]][:2], [600.0, 120.0])
s.eq("executor", text("executor"), "NOT RUN, NOT ARMED (looked for 3, found 2)")
# r1-F4: a role shows its tokens beside the $ (the priced models), and an unpriced model its tokens beside `no price for`
s.eq("fixer", text("fixer"), "claude-sonnet-5-5 3.0M tok $6.00")  # red: 1.0M tok $2.00, the resolver is dropped
s.eq("reviewer", text("reviewer"), "claude-opus-5-5 2.0M tok $8.00 + claude-sonnet-5-5 1.0M tok $2.00")
s.eq("security", text("security"), "claude-sonnet-5-5 1.0M tok $2.00")
s.eq("verifier", text("verifier"), "no price for claude-mystery-9 (1.0M tok)")
s.eq("council fallback $", text("council fallback"), "claude-sonnet-5-5 2.0M tok $4.00")
s.eq("council fallback: one worker", (r["council fallback"]["looked"], r["council fallback"]["found"]), (1, 1))
s.eq("reviewer tokens", r["reviewer"]["tokens"], {"claude-opus-5-5": {"input": 2 * M, "output": 0, "cache_read": 0, "write_5m": 0, "write_1h": 0},
                                                  "claude-sonnet-5-5": {"input": 1 * M, "output": 0, "cache_read": 0, "write_5m": 0, "write_1h": 0}})
s.eq("gemini seats", got["gemini"]["seats"], 2)
s.eq("failed gemini seats", [(x["unit"], x["why"]) for x in got["gemini"]["failed"]], [("r1-council", why.splitlines()[0])])
s.eq("council fallbacks", [(x["run"], x["why"]) for x in got["fallbacks"]], [("20.1-first-aaa-1", why.splitlines()[0])])
s.eq("seats per pass", got["passes"], {"r1": 3, "r2": 2})
s.ok("no role invented", set(r) <= set(cost.ROLES), sorted(r))

# a subpart alone: its own run only, and its executor is fully found
one = cost.workers_cost(runs, sub2, proj)
s.eq("subpart runs", [x["run"] for x in one["runs"]], ["20.2-second-bbb-1"])
s.eq("subpart executor", cost.role_text(one["roles"]["executor"]), "NOT RUN, NOT ARMED (looked for 2, found 1)")
s.eq("subpart gemini", one["gemini"]["seats"], 0)
# a part dir that is a prefix of another's name is not a parent of it
s.eq("prefix is not a parent", [x["run"] for x in cost.workers_cost(runs, phase[:-1], proj)["runs"]], [])
none = cost.workers_cost(runs, os.path.join(tmp, "phases", "99-none"), proj)
s.eq("no run of the phase", (none["runs"], none["roles"], none["gemini"]["seats"]), ([], {}, 0))
s.eq("no runs folder", cost.workers_cost(os.path.join(tmp, "nothing"), phase, proj)["runs"], [])

# o-r2-CO1: the seats of a pass add up over the runs of a phase (seats keyed by run and unit, not by unit alone)
seats_phase = os.path.join(tmp, "phases", "22-seats")
for n in (1, 2):
    run("22-seats-%d" % n, seats_phase, 10.0 * n, [worker("r1", "reviewer", agent="antigravity", model="gemini-4-neon"),
                                                    worker("r1-sec", "security-reviewer", agent="antigravity", model="gemini-4-neon")])
s.eq("seats per pass over two runs", cost.workers_cost(runs, seats_phase, proj)["passes"], {"r1": 4})  # red: got {'r1': 2}

s.done()
