#!/usr/bin/env python3
"""`fwx wave run`, part steer of test_wave_run.py: orchestrator steering (`--orchestrator`: questions, replies, stall notices) (lib/fwx/commands/wave.py, execute/run.py, execute/orca.py, execute/cleanup.py).

The toy world, its fake `orca` and the helpers are wave_run_world.py's; the rest of what the former single file said:

The command runs against a fake `orca` (tests/fake_orca.py) on a PATH of its own, which records every call with the Orca variables it
carried, refuses `worker-release` of a dispatch that is not settled (`dispatch_inactive`, as Orca does) and the creation flags beside
`--worktree path:`, and plays each worker at `worker-start`: it commits in the worktree and writes its report as an executor does. The
toy repos are test_wave_prepare.py's. Nothing here reads the real HOME, the real Orca or a real project.

Seen red before the code existed (python3 tests/test_wave_run.py, first lines; `fwx wave run` was not a verb):
  FAIL: loop: exit: got 2, want 0 (stderr 'fwx wave: unknown verb: run' ...)
  FAIL: loop: stdout is the result line: got '', want 'run <id> done: ...'

Orchestrator steering (`--orchestrator`; case_steer*; Orca 1.4.273 live probe), seen red on the code before it, each case's docstring has its lines:
  FAIL: a question reaches the orchestrator once -> 0 sends over many ticks: got 0, want 1
  FAIL: lines: the run is done -> usage: fwx wave run --part-dir D ...
  FAIL: unreachable: needs-owner naming the address, exit 3 -> exit 2, got ''
  FAIL: refusals: --plane factory: stderr names the orchestrator: stderr 'usage: fwx wave run ...'

Visible runs (case_own_terminal, case_fenced), seen red on the code before them (the first lines):
  FAIL: own terminal (success): no terminal was created -> got ['term_8']: got ['term_8'], want []
  FAIL: own terminal (success): run-create names the terminal of the environment: got ['term_8'], want ['term_ext']
  FAIL: fenced: the run stops needs-owner naming its closed terminal: got '... run <id> failed: orca: orca orchestration worker-start failed (exit 1): consumer_fenced: ...'
  FAIL: fenced: exit 3 -> exit 1: got 1, want 3
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
from test_wave_prepare import task  # noqa: E402
from wave_run_world import (NEW_ORCH, ORCH, ROOT, STEER_LIMIT, T, WORLDS, WORLDS_LOCK, finish_run, kill_group, line_of, orchestra, sent, start_run, units, wait_for, world)  # noqa: E402
from fwx import sysutil  # noqa: E402
from fwx.execute import orca as orca_mod  # noqa: E402

s = helpers.Suite()


def case_steer(root, S):
    """A worker's question reaches the orchestrator once, the orchestrator's answer to the worker's dispatch wakes it, and while the question is open the worker is
    neither stopped as idle nor past its limit (the case's limit is STEER_LIMIT, 5 s, so the question is stopped only after 15 s; its idle window is 0.4 s and the question stays open 5.7 s). Orca 1.4.273, live probe.
    Seen red on the code before `--orchestrator` existed (`wave run` took no such flag):
      FAIL: steer: the run started and sent the question -> no send to orca_session_id:..., exit 2
      FAIL: a question reaches the orchestrator once -> 0 sends over many ticks"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": {"mode": "ask", "question": "which colour?\nblue or red"}}})
    limit = STEER_LIMIT
    p = start_run(w, root, "--orchestrator", ORCH, FWX_RUN_LIMIT_S=str(limit))
    wait_for(lambda: sent(w, ORCH) or p.poll() is not None)
    S.ok("steer: the run started and sent the question -> %s" % (sent(w, ORCH) or "no send to %s, exit %r" % (ORCH, p.poll())), bool(sent(w, ORCH)))
    time.sleep(limit + 0.7)
    S.ok("an open question pauses the idle stop and the limit: the run still waits after %.1f s -> exit %r" % (limit + 0.7, p.poll()), p.poll() is None)
    answered = time.time()
    r = orchestra(w, "orchestration", "send", "--to", "dispatch:ctx_1", "--subject", "Answer", "--body", "blue")
    S.eq("steer: the orchestrator's send to the dispatch is accepted", r.returncode, 0)
    r = finish_run(p)
    m = line_of(r)
    S.ok("steer: the run is done after the answer", bool(m) and m.group(2) == "done" and r.returncode == 0, "exit %d, got %r %r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))
    forwards = [x for x in sent(w, ORCH) if "which colour?" in x["subject"]]
    S.eq("a question reaches the orchestrator once -> %d sends over many ticks" % len(forwards), len(forwards), 1)
    if forwards:
        f = forwards[0]
        S.eq("steer: the subject names the part, the unit and the dispatch, then the question on one line", f["subject"], "[%s T1 dispatch:ctx_1] which colour? blue or red" % os.path.basename(w.part))
        S.eq("steer: sent as a status message from the run's terminal", (f["type"], f["sender"]), ("status", "term_1"))
        S.ok("steer: the body has the whole question and the exact command to answer", "which colour?\nblue or red" in f["body"]
             and 'orca orchestration send --to dispatch:ctx_1 --subject "Answer" --body "' in f["body"], "body %r" % f["body"])
    stops = [c for c in w.calls() if c.get("dispatch") == "ctx_1" and c["argv"][1] == "worker-stop" and c["t"] < answered]
    S.eq("an open question pauses the idle stop -> worker-stop calls before the answer", len(stops), 0)
    S.eq("steer: the worker was woken with the answer and not started again", ((w.dispatches().get("ctx_1") or {}).get("answered"), units(w)), ("blue", ["T1", "r1"]))
    S.eq("steer: its work was merged", helpers.git(w.cwd, "log", "--format=%s", "--grep", "work T1").strip(), "work T1")
    if m:
        S.eq("steer: the state holds the one forwarded message", len(w.state(m.group(1)).get("forwarded") or []), 1)
    S.ok("steer: every dispatch is released", all(d["released"] for d in w.dispatches().values()))


def case_steer_resume(root, S):
    """A question forwarded before the run was cut is not forwarded again when the run is resumed, and `--resume R --orchestrator NEW` refreshes the address the
    rest goes to. Seen red on the code before `--orchestrator` existed: FAIL: steer resume: the first run forwarded the question"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": {"mode": "ask", "question": "which colour?"}}})
    p = start_run(w, root, "--orchestrator", ORCH, FWX_RUN_LIMIT_S="60")
    # the id is recorded just after the send exits 0 (at-least-once: a kill in between would send again), so the cut waits for the record
    S.ok("steer resume: the first run forwarded the question and recorded it", bool(wait_for(lambda: (w.runs() and w.state(w.runs()[0]).get("forwarded")) or p.poll() is not None)
                                                                                   and sent(w, ORCH)))
    kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    r = sysutil.spawn_group(w.argv(root, "--resume", run, "--orchestrator", NEW_ORCH), cwd=w.cwd, env=w.env(FWX_RUN_LIMIT_S="60"), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True)
    w.procs.append(r)
    time.sleep(1.0 * T)  # ticks of the resumed run: its peek sees the same unread question again
    orchestra(w, "orchestration", "send", "--to", "dispatch:ctx_1", "--subject", "Answer", "--body", "blue")
    res = finish_run(r)
    m = line_of(res)
    S.ok("steer resume: the resumed run is done", bool(m) and m.group(2) == "done", "exit %d, got %r %r" % (res.returncode, res.stdout[-300:], res.stderr[-300:]))
    S.eq("a question reaches the orchestrator once across a resume -> sends of the question", len([x for x in sent(w, ORCH) + sent(w, NEW_ORCH) if "which colour?" in x["subject"]]), 1)
    S.eq("steer resume: the final line went to the refreshed address", [x["subject"] for x in sent(w, NEW_ORCH) if x["subject"].endswith(" done")],
         ["[%s] run %s done" % (os.path.basename(w.part), run)])
    S.eq("steer resume: the refreshed address is in the saved flags", w.state(run)["flags"].get("orchestrator") if run else None, NEW_ORCH)


def case_steer_lines(root, S):
    """Routine `worker_done` mail never reaches the orchestrator (the peek asks for `question,escalation` only and Orca keeps the rest unread); it gets no line for a
    wave's merge (routine: heal 09, item 5; the panel still notes it) and one final line sent before the run's terminal is closed; executors are told to `ask`,
    reviewers are not. A stall still mails: case_stall_notice.
    Seen red before the code: FAIL: lines: the run is done -> got 'usage: fwx wave run ...'
    Seen red while each wave's merge mailed: FAIL: lines: the orchestrator got the final line, nothing else: got [('[01-alpha] wave 1/2 merged', ...), ...]
    Control, seen red when written (its MUTANTS row is cut: only security and data-loss mutants are kept): the peek types read
    `question,escalation,worker_done`: FAIL: routine worker_done never reaches the orchestrator -> ['done T1', ...]"""
    w = world()
    r = w.run("--orchestrator", ORCH, root=root)
    m = line_of(r)
    S.ok("lines: the run is done -> %s %s" % (r.stdout[-200:], r.stderr[-200:]), bool(m) and m.group(2) == "done")
    if not m:
        return
    run, part = m.group(1), os.path.basename(w.part)
    heads = [x["result"]["head"][:8] for x in w.steps(run, "integrate")]
    got = sent(w, ORCH)
    S.eq("lines: the orchestrator got the final line, nothing else", [(x["subject"], (x["body"] or "").rstrip("\n")) for x in got],
         [("[%s] run %s done" % (part, run), "the gate and the review passed on %s\n\nDetails: fwx wave --run %s --json" % (heads[-1], run))])
    dup = [x["subject"] for x in got if (x["body"] or "").strip() == x["subject"].strip() or x["subject"] in (x["body"] or "")]
    S.ok("lines: no status mail repeats its subject in its body (Orca shows both as one duplicated card) -> %s" % dup, not dup)
    S.ok("lines: no subject is a long dump (at most 80 characters) -> %s" % [len(x["subject"]) for x in got], all(len(x["subject"]) <= 80 for x in got))
    S.ok("lines: all of them are status messages", all(x["type"] == "status" for x in got), "types %r" % [x["type"] for x in got])
    leaked = [x["subject"] for x in got if "worker_done" in (x["body"] or "") + x["subject"] or x["subject"].startswith("done ")]
    S.ok("routine worker_done never reaches the orchestrator -> %s" % leaked, not leaked)
    held = [x for x in w.state_json().get("inbox", []) if x["type"] == "worker_done" and not x["handled"]]
    S.ok("lines: the routine mail was in the run's inbox, unread (the peek did not consume it) -> %d held" % len(held), len(held) >= 4)
    peeks = [c["check"] for c in w.calls() if "check" in c]
    S.ok("lines: every tick is a peek for question and escalation only -> %r" % peeks[:2], bool(peeks) and all(x["peek"] and x["types"] == "question,escalation" for x in peeks))
    calls = w.calls()
    last = max([i for i, c in enumerate(calls) if c.get("send") and c["send"]["to"] == ORCH] or [-1])
    closed = next((i for i, c in enumerate(calls) if c["argv"][:2] == ["terminal", "close"]), -1)
    S.ok("lines: the final line is sent before the run's terminal is closed -> last send at call %d, close at %d" % (last, closed), 0 <= last < closed)
    starts = w.starts()
    S.eq("lines: every executor is told to ask, no reviewer is", [(x["unit"], "This run has an orchestrator" in x["spec"]) for x in starts], [("T1", True), ("T2", True), ("T3", True), ("r1", False)])
    S.ok("lines: the executor's spec names the `ask` command", bool(starts) and "`ask` command from your Orca preamble" in starts[0]["spec"])
    w = world()
    w.put_done(tasks=("T1",), findings=("X1",))
    r = w.run("--revert", "X1", "--orchestrator", ORCH, root=root)
    m = line_of(r)
    S.ok("lines: --revert with --orchestrator is done", bool(m) and m.group(2) == "done" and r.returncode == 0, "got %r %r" % (r.stdout[-200:], r.stderr[-200:]))
    if m:
        got_rev = sent(w, ORCH)
        S.eq("lines: --revert with --orchestrator sends its final status line and closes its terminal",
             ([x["subject"] for x in got_rev], any(t["open"] for t in w.terminals().values())),
             (["[%s] run %s done" % (os.path.basename(w.part), m.group(1))], False))


def case_steer_off(root, S):
    """Without `--orchestrator` nothing is peeked or sent and executors are not told to ask; with `--plane factory`, `--unattended` or a malformed address the flag is refused (exit 2,
    no Orca call), on a resumed factory run too. The `off:` checks describe today's behaviour and passed on the old code; the refusals passed on exit code alone there (a usage
    error is exit 2 too), and went red on what they say, seen on the code before `--orchestrator` existed:
      FAIL: refusals: --plane factory: stderr names the orchestrator: stderr 'usage: fwx wave run --part-dir D --plane session|factory ...'
    Control, seen red when written (its MUTANTS row is cut: only security and data-loss mutants are kept): the ask line is added whether
    or not there is an orchestrator: FAIL: off: no executor is told to ask -> 4 starts"""
    w = world()
    r = w.run(root=root)
    S.eq("off: the run is done", (r.returncode, bool(line_of(r))), (0, True))
    kinds = [c["argv"][:2] for c in w.calls() if c["argv"][:2] in (["orchestration", "check"], ["orchestration", "send"])]
    S.eq("off: no peek and no send", kinds, [])
    S.ok("off: no executor is told to ask -> %d starts" % len(w.starts()),
         all("This run has an orchestrator" not in x["spec"] and "`ask` command from your Orca preamble" not in x["spec"] for x in w.starts()) and len(w.starts()) == 4)
    for label, flags, expect in (("--plane factory", [], "factory or unattended"), ("--unattended", ["--unattended"], "factory or unattended"),
                                 ("a malformed address", [], "orca_session_id:")):
        w = world()
        argv = w.argv(root, "--orchestrator", "chat-1" if label == "a malformed address" else ORCH, *flags)
        if label == "--plane factory":
            argv[argv.index("session")] = "factory"
        r = subprocess.run(argv, cwd=w.cwd, env=w.env(), capture_output=True, text=True, timeout=60)
        S.eq("refusals: %s --orchestrator: exit 2, no Orca call" % label, (r.returncode, w.calls()), (2, []))
        S.ok("refusals: %s: stderr explains the refusal (not usage)" % label,
             "usage:" not in r.stderr and "orchestrator" in r.stderr and expect in r.stderr, "stderr %r" % r.stderr[-300:])
    w = world()
    name = "01-alpha-0000000-8"
    helpers.write(os.path.join(w.common, "fwx", "runs", name), "state.json", json.dumps({
        "run": name, "branch": "phase", "part_dir": w.part, "pid": 2 ** 22 + 1, "state": "active", "step": "wave 1", "workers": {}, "worktrees": [], "steps": [],
        "flags": {"control": None}, "args": {"plane": "factory", "unattended": True}}))
    r = subprocess.run(w.argv(root, "--resume", name, "--orchestrator", ORCH), cwd=w.cwd, env=w.env(), capture_output=True, text=True, timeout=60)
    S.eq("refusals: resuming a factory run with --orchestrator: exit 2, the orchestrator named, no Orca call", (r.returncode, "orchestrator" in r.stderr, w.calls()), (2, True, []))


def case_steer_unreachable(root, S):
    """When the orchestrator cannot be reached the run stops needs-owner naming its address, and the unsent question is not recorded as forwarded.
    Seen red before the code: FAIL: unreachable: needs-owner naming the address, exit 3 -> exit 2, got ''"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": {"mode": "ask", "question": "which colour?"}}, "status_fail": True})
    r = w.run("--orchestrator", ORCH, root=root)
    m = line_of(r)
    S.ok("unreachable: needs-owner naming the address, exit 3 -> exit %d, got %r %r" % (r.returncode, r.stdout[-200:], r.stderr[-200:]),
         bool(m) and m.group(2) == "needs-owner" and ORCH in m.group(3) and r.returncode == 3)
    if m:
        S.eq("unreachable: nothing recorded as forwarded", w.state(m.group(1)).get("forwarded") or {}, {})
    S.ok("unreachable: the worker is released and the terminal closed", bool(w.dispatches()) and all(d["released"] for d in w.dispatches().values()) and not any(t["open"] for t in w.terminals().values()))


def case_reply_line(root, S):
    """A worker that echoes its report path relative to its own worktree (no folder before `.fwx-agent/`) or with Windows backslashes still ends with a reply line."""
    for line in ("done .fwx-agent/r/T1/report.json commits=2", "reviewed .fwx-agent/r/r1/report.json looked_at=1 findings=0 criteria_no=0 criteria_unproven=0",
                 "verdicts .fwx-agent/r/r1-verifier/report.json",
                 r"done C:\wt\.fwx-agent\r\T1\report.json commits=1",
                 r"reviewed C:\wt\.fwx-agent\r\r1\report.json looked_at=1 findings=0 criteria_no=0 criteria_unproven=0",
                 r"verdicts C:\wt\.fwx-agent\r\r1-verifier\report.json"):
        S.ok("a reply line matches REPLY_LINE: %s" % line.split()[0], bool(orca_mod.REPLY_LINE.match(line)), "no match for %r" % line)


def case_stall_notice(root, S):
    """A worker that Orca shows as working but whose `lastActivity` is 15 minutes old or more (Orca's text: "20m ago", "2h ago") is reported to the orchestrator once,
    with one status message; it is not stopped, and its limit and idle clock are untouched. A fresher or unreadable `lastActivity`, and a run with no orchestrator, send nothing.
    Seen red on the code before the check existed (the run read no `lastActivity`):
      FAIL: stall: one notice for a worker idle 20m -> 0 notices over many ticks: got 0, want 1
    Council round (two reviewers of e25be2e: a refused notice ended the run needs-owner; the `activity` test had no control). Each seen red on a copy of the fixed code with one line changed:
      send not best-effort:     FAIL: stall refused: the run still goes on and ends done: alive False, exit 3, '...cannot be reached), so the run stopped after: [01-alpha T1 dispatch:ctx_1] no activity for 20 min'
      no `activity` test:       FAIL: stall control: a worker that is not working (waiting on its background task) sends no stall notice: got 1, want 0"""
    def drive(age, *flags, unit=None, **behave):
        w = world(tasks=[task("T1", 1, ["src/a.py"])], behave=dict({"units": {"T1": dict({"mode": "later", "last_activity": age}, **(unit or {}))}}, **behave))
        p = start_run(w, root, *flags, FWX_RUN_LIMIT_S=str(60 * T))  # the suite's own limit (2 s) would end the worker before a dozen ticks
        wait_for(lambda: (w.dispatches().get("ctx_1") or {}).get("shows", 0) >= 12 or p.poll() is not None)  # a dozen ticks of 0.05 s
        alive = p.poll() is None
        got = [x for x in sent(w, ORCH) if "no activity" in x["subject"]]
        stops = [c for c in w.calls() if c.get("dispatch") == "ctx_1" and c["argv"][1] == "worker-stop"]
        helpers.write(w.dir, "go-T1", "")
        r = finish_run(p)
        return w, alive, got, stops, r

    w, alive, got, stops, r = drive("20m ago", "--orchestrator", ORCH)
    S.eq("stall: one notice for a worker idle 20m -> %d notices over many ticks" % len(got), len(got), 1)
    if got:
        who = "%s T1 dispatch:ctx_1" % os.path.basename(w.part)
        S.eq("stall: the subject names the part, the unit and the dispatch, and the minutes", got[0]["subject"], "[%s] no activity for 20 min" % who)
        S.eq("stall: sent as a status message from the run's terminal", (got[0]["type"], got[0]["sender"]), ("status", "term_1"))
        S.ok("stall: the body says it was not stopped and how to stop it", "not stopped" in got[0]["body"] and "worker-stop --dispatch ctx_1" in got[0]["body"], "body %r" % got[0]["body"])
    S.ok("stall: the worker was still running and was not stopped by the notice", alive and not stops, "alive %r, stops %r" % (alive, stops))
    m = line_of(r)
    S.ok("stall: the run is done once the worker ends", bool(m) and m.group(2) == "done" and r.returncode == 0, "exit %d, %r" % (r.returncode, r.stdout[-200:]))

    # the notice only informs: a send Orca refuses is dropped, once, and the worker's run goes on (a refused wave or end status still ends it, case_steer_unreachable)
    w, alive, got, stops, r = drive("20m ago", "--orchestrator", ORCH, status_fail="no activity")
    tries = [c for c in w.calls() if c.get("refused") == "status_fail" and "no activity" in c["send"]["subject"]]
    S.eq("stall refused: the send was tried once and not again over many ticks -> %d tries" % len(tries), len(tries), 1)
    S.ok("stall refused: the run still goes on and ends done", alive and bool(line_of(r)) and line_of(r).group(2) == "done" and r.returncode == 0, "alive %r, exit %d, %r" % (alive, r.returncode, r.stdout[-200:]))

    # negative controls: each of these must send nothing
    for label, age, flags in (("a fresh worker (3m ago)", "3m ago", ("--orchestrator", ORCH)), ("a worker just seen", "just now", ("--orchestrator", ORCH)),
                              ("an unreadable lastActivity", "recently", ("--orchestrator", ORCH)), ("no orchestrator", "20m ago", ()),
                              ("a worker that is not working (waiting on its background task)", "20m ago", ("--orchestrator", ORCH))):
        w, alive, got, stops, r = drive(age, *flags, unit={"activity": "waiting on its background task `make`"} if "background" in label else None)
        S.eq("stall control: %s sends no stall notice" % label, len(got), 0)
        if not flags:
            S.eq("stall control: %s sends nothing at all" % label, [c for c in w.calls() if c.get("send")], [])
        m = line_of(r)
        S.ok("stall control: %s ends done" % label, bool(m) and m.group(2) == "done" and r.returncode == 0, "exit %d, %r" % (r.returncode, r.stdout[-200:]))


CASES = [case_steer, case_steer_resume, case_steer_lines, case_steer_off, case_steer_unreachable, case_reply_line, case_stall_notice]

if __name__ == "__main__":
    try:
        picked = [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]  # `test_wave_run_steer.py case_x ...` runs only those cases
        s.ok("the cases named exist -> %d of %r" % (len(picked), sys.argv[1:]), len(picked) == (len(sys.argv[1:]) or len(CASES)))
        for case in picked:
            case(ROOT, s)
    finally:
        with WORLDS_LOCK:
            worlds = list(WORLDS)
        for w in worlds:
            w.stop()
    s.done()
