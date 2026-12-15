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


def run(name, part, started, workers, steps=(), fallback=None, args=None):
    d = os.path.join(runs, name)
    os.makedirs(d)
    st = {"run": name, "part_dir": part, "started": started, "workers": dict(workers), "fallback": fallback}
    if args is not None:
        st["args"] = args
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

# T4 (18): DTC-329 gap 4, a run is found by the part's path after the last `.fwx`, so a removed worktree's runs and the main checkout's phase meet
# red: FAIL: runs by the .fwx-relative path: got [], want ['41-rel-aaa-1']
gone = os.path.join(tmp, "wt-gone", ".fwx", "milestones", "v1", "phases", "41-rel")
main_phase = os.path.join(tmp, "main", ".fwx", "milestones", "v1", "phases", "41-rel")
run("41-rel-aaa-1", os.path.join(gone, "41.1-x"), 10.0, [worker("T1", "executor", tokens=("claude-opus-5-5", 1 * M))])
s.eq("runs by the .fwx-relative path", [x["run"] for x in cost.workers_cost(runs, main_phase, proj)["runs"]], ["41-rel-aaa-1"])
s.eq("another phase's relative path is no match (control)",
     cost.workers_cost(runs, os.path.join(tmp, "main", ".fwx", "milestones", "v1", "phases", "42-rel"), proj)["runs"], [])
s.eq("a prefix of the relative path is no match (control)",
     cost.workers_cost(runs, os.path.join(tmp, "main", ".fwx", "milestones", "v1", "phases", "41-re"), proj)["runs"], [])

# DTC-329 gap 3: a Gemini seat whose state is failed, with an empty line and no fallback, is counted in `failed`, its why empty
# red: FAIL: failed gemini seat with an empty line: got [], want [('r1-review', '')]
run("43-empty-aaa-1", os.path.join(tmp, "phases", "43-empty"), 20.0, [worker("r1-review", "reviewer", agent="antigravity", model="gemini-4-neon", state="failed", why="")])
s.eq("failed gemini seat with an empty line", [(x["unit"], x["why"]) for x in cost.workers_cost(runs, os.path.join(tmp, "phases", "43-empty"), proj)["gemini"]["failed"]],
     [("r1-review", "")])

# units: rN-review (a Claude one is the council fallback, as rN-council was), rN-recheck its own role, neither a pass seat of the panel for the recheck
# red: FAIL: roles of rN-review, rN-council and rN-recheck: got ['council fallback'], want ['council fallback', 'recheck']
kinds = os.path.join(tmp, "phases", "44-kinds")
run("44-kinds-aaa-1", kinds, 30.0, [worker("r1-review", "reviewer", model="sonnet", tokens=("claude-sonnet-5-5", 1 * M)),
                                   worker("r2-council", "reviewer", model="sonnet", tokens=("claude-sonnet-5-5", 1 * M)),
                                   worker("r2-recheck", "reviewer", tokens=("claude-opus-5-5", 1 * M))])
k = cost.workers_cost(runs, kinds, proj)
s.eq("roles of rN-review, rN-council and rN-recheck", sorted(k["roles"]), ["council fallback", "recheck"])
s.eq("rN-review and rN-council are both council fallback", (k["roles"]["council fallback"]["looked"], cost.role_text(k["roles"]["council fallback"])), (2, "claude-sonnet-5-5 2.0M tok $4.00"))
s.eq("the recheck is billed apart", cost.role_text(k["roles"]["recheck"]), "claude-opus-5-5 1.0M tok $4.00")
s.eq("a recheck is no review seat of the pass", k["passes"], {"r1": 1, "r2": 1})


def step(rn, name, body):
    with open(os.path.join(runs, rn, name), "w", encoding="utf-8") as f:
        json.dump(body, f)


def item(i, sev, file):
    return {"id": i, "file": file, "line": 1, "claim": "c", "evidence": "e", "severity": sev}


def verdict(rn, name, items, routes):
    step(rn, name, {"step": "findings", "exit": 0, "result": {"next": "fix", "items": items, "routes": routes}})


def merged(rn, name, ids, ok=True):
    step(rn, name, {"step": "integrate", "exit": 0 if ok else 1, "args": {"findings": ids, "final": True}, "result": {"ok": ok}})


# findings: a part run (A1 consider, A2 and A3 to fix, A4 dismissed; A2 re-listed by a later step, counted once; only A2's fix landed) and a close run
# (C1 and C3 to fix and fixed, C2 consider)
fp = os.path.join(tmp, "phases", "45-find")
run("45-find-aaa-1", os.path.join(fp, "45.1-x"), 40.0, [])
run("45-find-close-bbb-1", fp, 50.0, [])
a = [item("r1-F1", "low", "a.py"), item("r1-F2", "medium", "b.py"), item("r1-F3", "high", "c.py"), item("r1-F4", "low", "d.py")]
verdict("45-find-aaa-1", "2-findings.json", a, {"r1-F1": "consider", "r1-F2": "fix", "r1-F3": "fix", "r1-F4": "dismissed"})
verdict("45-find-aaa-1", "3-findings.json", a[1:2], {"r1-F2": "fix"})
merged("45-find-aaa-1", "4-integrate.json", ["r1-F2"])
merged("45-find-aaa-1", "5-integrate.json", ["r1-F3"], ok=False)
c = [item("r1-F1", "high", "src/x.py"), item("r1-F2", "low", "e.py"), item("r1-F3", "medium", "src/y.py")]
verdict("45-find-close-bbb-1", "2-findings.json", c, {"r1-F1": "fix", "r1-F2": "consider", "r1-F3": "fix"})
merged("45-find-close-bbb-1", "3-integrate.json", ["r1-F1", "r1-F3"])
fd = cost.findings_cost(runs, fp)
cnt = lambda found, fix, fixed, consider, dismissed: dict(found=found, fix=fix, fixed=fixed, consider=consider, dismissed=dismissed)  # noqa: E731
# red: AttributeError: module 'fwx.execute.cost' has no attribute 'findings_cost'
s.eq("findings, all runs", fd["total"], cnt(7, 4, 3, 2, 1))
s.eq("findings, part runs", fd["part"], cnt(4, 2, 1, 1, 1))
s.eq("findings, close runs", fd["close"], cnt(3, 2, 2, 1, 0))
s.eq("findings by severity", fd["by_severity"], {"high": cnt(2, 2, 1, 0, 0), "low": cnt(3, 0, 0, 2, 1), "medium": cnt(2, 2, 2, 0, 0)})
s.eq("files a close fix touched", fd["close_fix_files"], ["src/x.py", "src/y.py"])
s.eq("runs looked at", fd["runs"], 2)
s.eq("no findings step at all: zeros, and how many runs were looked at", cost.findings_cost(runs, kinds)["total"], cnt(0, 0, 0, 0, 0))
s.eq("no run: looked at none", cost.findings_cost(runs, os.path.join(tmp, "phases", "99-none"))["runs"], 0)

# F6: a finding merged in an integrate step whose CI failed then repaired by a follow-up findings=[] integrate counts as fixed;
# control: a finding refused by findings_check (ok=False) does not count when a later findings=[] integrate passes
fp_ci = os.path.join(tmp, "phases", "46-cirepair")
run("46-cirepair-close-aaa-1", fp_ci, 60.0, [])
verdict("46-cirepair-close-aaa-1", "2-findings.json", [item("r1-F1", "high", "src/a.py"), item("r1-F2", "medium", "src/b.py")],
        {"r1-F1": "fix", "r1-F2": "fix"})
step("46-cirepair-close-aaa-1", "3-integrate.json", {"step": "integrate", "exit": 1, "args": {"findings": ["r1-F1"], "final": True},
                                                    "result": {"ok": False, "findings_check": {"ok": True}, "locked": []}})
step("46-cirepair-close-aaa-1", "4-integrate.json", {"step": "integrate", "exit": 0, "args": {"findings": [], "final": True},
                                                    "result": {"ok": True, "findings_check": {"ok": None}, "locked": []}})
step("46-cirepair-close-aaa-1", "5-integrate.json", {"step": "integrate", "exit": 1, "args": {"findings": ["r1-F2"], "final": True},
                                                    "result": {"ok": False, "findings_check": {"ok": False}, "locked": []}})
step("46-cirepair-close-aaa-1", "6-integrate.json", {"step": "integrate", "exit": 0, "args": {"findings": [], "final": True},
                                                    "result": {"ok": True, "findings_check": {"ok": None}, "locked": []}})
fd_ci = cost.findings_cost(runs, fp_ci)
s.eq("ci repair: r1-F1 landed via repair integrate, r1-F2 refused by findings_check did not", fd_ci["close"], cnt(2, 2, 1, 0, 0))
s.eq("ci repair: close_fix_files contains only r1-F1's file", fd_ci["close_fix_files"], ["src/a.py"])

# F8: a phase slug ending in `-close` (like `47-review-at-close`) splits part vs close runs by state.args.from, not name regex
fp_slug = os.path.join(tmp, "phases", "47-review-at-close")
run("47-review-at-close-aaa-1", fp_slug, 70.0, [], args={"from": None})
run("47-review-at-close-close-bbb-1", fp_slug, 80.0, [], args={"from": "close"})
verdict("47-review-at-close-aaa-1", "2-findings.json", [item("r1-F1", "medium", "p.py")], {"r1-F1": "consider"})
verdict("47-review-at-close-close-bbb-1", "2-findings.json", [item("r1-F1", "high", "c.py")], {"r1-F1": "fix"})
merged("47-review-at-close-close-bbb-1", "3-integrate.json", ["r1-F1"])
fd_slug = cost.findings_cost(runs, fp_slug)
s.eq("F8: -close slug part run is counted under part, not close", (fd_slug["part"], fd_slug["close"]),
     (cnt(1, 0, 0, 1, 0), cnt(1, 1, 1, 0, 0)))

# F9: verifier severity override in fix/consider updates by_severity
fp_sev = os.path.join(tmp, "phases", "48-sev")
run("48-sev-close-aaa-1", fp_sev, 90.0, [], args={"from": "close"})
step("48-sev-close-aaa-1", "2-findings.json", {"step": "findings", "exit": 0, "result": {
    "next": "fix",
    "items": [item("r1-F1", "low", "a.py"), item("r1-F2", "high", "b.py")],
    "routes": {"r1-F1": "fix", "r1-F2": "consider"},
    "fix": [item("r1-F1", "high", "a.py")],
    "consider": [item("r1-F2", "low", "b.py")],
}})
fd_sev = cost.findings_cost(runs, fp_sev)
s.eq("F9: verifier severity overrides flow into by_severity", fd_sev["by_severity"],
     {"high": cnt(1, 1, 0, 0, 0), "low": cnt(1, 0, 0, 1, 0)})

s.done()
