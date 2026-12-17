#!/usr/bin/env python3
r"""`fwx wave cost --phase D [--json]` and the block `fwx wave close` ends with (17 T4): lib/fwx/commands/wave.py, lib/fwx/routes.py, lib/fwx/execute/cost.py.

The toy world of test_close_record holds a two-part phase; its orchestrator is a planted transcript (found by CLAUDE_CODE_SESSION_ID, calls after the first
row of the phase's audit.tsv). A close must end with at most 8 `cost:` lines after its own, on exit 0, 1 and 3, write research/cost.json (numbers, roles,
models, session ids and paths: none of the planted transcript's text), and keep its exit code when the cost reader fails (a directory where cost.json goes).
`wave cost` prints the same block (exit 0), `--json` the saved figures, exit 2 with no run of the phase and 77 when no Claude token could be read.

Seen red on the code before it (`wave cost` was no verb, and the close printed no cost):
  FAIL: wave cost: exit and the block: got (2, []), want (0, [...])   (stderr: usage: fwx wave --run R [--part-dir D] [--json] | ...)
  FAIL: close 0: cost lines: a 'cost: total' line, at most 8, all after the close's own lines: got []
  FAIL: wave cost, nothing readable: exit: got 2, want 77
DTC-362 (a minute boundary between the close's block and `wave cost`'s, forced by a sitecustomize that starts each python process 61 s after the last), red before plant() closed the phase:
  FAIL: wave cost: exit and the block: got (0, ['cost: total $0.40 (...), wall -26688h12m; not read: reviewer', ...]), want (0, ['cost: total $0.40 (...), wall -26689h39m; not read: reviewer', ...])
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
import test_close_record as cr  # noqa: E402
import test_wave_prepare as wp  # noqa: E402

s = cr.s
DAY = datetime.date(2030, 1, 2).isoformat()  # built, not written: a literal date is a lint hit
SID = "sid-orch"
SECRET = "SECRET TRANSCRIPT TEXT"


def line(mid, at, **tok):
    usage = {"input_tokens": 1, "output_tokens": 10, "cache_read_input_tokens": tok.get("read", 0), "cache_creation_input_tokens": 0,
             "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 0}}
    return json.dumps({"isSidechain": False, "timestamp": DAY + at, "type": "assistant", "message": {
        "id": mid, "model": "claude-opus-5-5", "usage": usage, "content": [{"type": "text", "text": SECRET}]}})


def plant(w, closed=False):
    """The phase's audit.tsv, and the orchestrator's transcript in the world's Claude config. With `closed` the audit ends with a `closed` stage row, so the
    wall of the phase is the 30 minutes between its two rows, not the time until now (DTC-362: with the phase open, the close's block and the later
    `wave cost` one read two clocks and showed a different `wall NhMMm` whenever a minute boundary fell between them)."""
    with open(os.path.join(w.part, "audit.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("date\tkind\tsha\tdetail\trc\n" + DAY + "T10:00:00Z\tstage\tabc\texecuting\t\n"
                + (DAY + "T10:30:00Z\tstage\tabc\tclosed\t\n" if closed else ""))
    folder = os.path.join(w.scene.conf, "projects", "toy-orchestrator")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, SID + ".jsonl"), "w", encoding="utf-8") as f:
        f.write("\n".join([line("a", "T09:00:00Z", read=5_000_000), line("b", "T10:01:00Z", read=1_000_000), line("c", "T10:02:00Z", read=1_000_000)]) + "\n")


def tail(r):
    out = r.stdout.splitlines()
    n = next((i for i, x in enumerate(out) if x.startswith("cost: ")), len(out))
    return out[:n], out[n:]


def check_block(label, r, w, code):
    own, lines = tail(r)
    s.eq("%s: exit" % label, r.returncode, code)
    s.ok("%s: cost lines: a 'cost: total' line, at most 8, all after the close's own lines" % label,
         bool(lines) and lines[0].startswith("cost: total ") and len(lines) <= 8 and all(x.startswith("cost: ") for x in lines), "got %r" % lines)
    s.ok("%s: the close's own lines come first" % label, bool(own) and own[0].startswith("Parcel: "), r.stdout[:200])
    s.ok("%s: the orchestrator is priced from the planted calls (2 after the first row: 2M cache reads of opus at $0.20)" % label,
         any(x.startswith("cost: orchestrator claude-opus-5-5 2.0M tok $0.40, 2 calls") for x in lines), "got %r" % lines)
    path = os.path.join(w.part, "research", "cost.json")
    text = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    s.ok("%s: research/cost.json holds the figures and no transcript text" % label,
         bool(text) and json.loads(text)["orchestrator"]["session"] == SID and SECRET not in text, text[:200])
    return lines


def case_close(wr):
    w = cr.two_part(wr)
    try:
        plant(w, closed=True)
        lines = check_block("close 0", cr.close(w, CLAUDE_CODE_SESSION_ID=SID), w, 0)
        s.ok("close 0: the wall is the 30 minutes between the planted rows, whatever the clock says", "wall 0h30m" in lines[0], "got %r" % lines[:1])
        s.ok("close 0: the workers line names the roles it looked for", any(x.startswith("cost: workers ") for x in lines), "got %r" % lines)
        # `wave cost` of the same phase prints the same block, and --json the saved figures
        r = helpers.fwx(w.cwd, "wave", "cost", "--phase", w.part, env=w.env(CLAUDE_CODE_SESSION_ID=SID))
        got = [x for x in r.stdout.splitlines() if x.startswith("cost: ")]
        s.eq("wave cost: exit and the block", (r.returncode, got[:2]), (0, lines[:2]))
        s.eq("wave cost: at most 8 lines", len(got) <= 8, True)
        r = helpers.fwx(w.cwd, "wave", "cost", "--phase", w.part, "--json", env=w.env(CLAUDE_CODE_SESSION_ID=SID))
        s.eq("wave cost --json: the saved figures", (r.returncode, json.loads(r.stdout)["orchestrator"]["calls"] if r.returncode == 0 else r.stderr[-200:]), (0, 2))
        # no chat found and no worker transcript: nothing could be read (control: the same call with the session above exits 0)
        r = helpers.fwx(w.cwd, "wave", "cost", "--phase", w.part, env=w.env())
        s.eq("wave cost, nothing readable: exit", r.returncode, 77)
        s.ok("wave cost, nothing readable: the one NOT RUN, NOT ARMED line says what was looked for, never $0",
             len(r.stdout.splitlines()) == 1 and re.fullmatch(r"cost: NOT RUN, NOT ARMED \(orchestrator: looked for 0, found 0; .+\)", r.stdout.strip()) is not None
             and "$0.00" not in r.stdout, r.stdout)
        r = helpers.fwx(w.cwd, "wave", "cost", "--phase", w.part, "--bogus", env=w.env())
        s.eq("wave cost: a usage error exits 2", r.returncode, 2)
        # the reader fails (a folder where cost.json goes): the close keeps exit 0 and says so in one line
        if os.path.isfile(os.path.join(w.part, "research", "cost.json")):
            os.remove(os.path.join(w.part, "research", "cost.json"))
        os.makedirs(os.path.join(w.part, "research", "cost.json"), exist_ok=True)
        r = cr.close(w, CLAUDE_CODE_SESSION_ID=SID)
        s.eq("close, the reader fails: exit stays 0", r.returncode, 0)
        s.ok("close, the reader fails: one NOT RUN, NOT ARMED line that says why (r1-F3.x)",
             [x for x in r.stdout.splitlines() if x.startswith("cost: ")] == [x for x in r.stdout.splitlines() if re.fullmatch(r"cost: NOT RUN, NOT ARMED \(\S.*\)", x)] != [],
             r.stdout[-300:])
        # a reviewer that read one file only: the close exits 1 and still ends with the block
        w2 = cr.two_part(wr)
        try:
            plant(w2)
            check_block("close 1", cr.close(w2, looked=("src/a.py",), CLAUDE_CODE_SESSION_ID=SID), w2, 1)
        finally:
            wr._cleanup_world(w2)
    finally:
        wr._cleanup_world(w)


def case_needs_owner(wr):
    w = wr.world(tasks=[wp.task("T1", 1, ["src/a.py"])], behave={"units": {"r1": {"mode": "ok", "findings": [cr.FINDING]}, "fix-1": ["failed-report"]}})
    cr.lookers(w)
    try:
        w.run(root=cr.ROOT, FAKE_LOOKED=json.dumps(["src/a.py"]))
        plant(w)
        check_block("close 3", cr.close(w, looked=("src/a.py",), CLAUDE_CODE_SESSION_ID=SID), w, 3)
        # T4 (18): cost.json holds the findings block read from the run's findings steps (red: KeyError: 'findings')
        got = json.load(open(os.path.join(w.part, "research", "cost.json"), encoding="utf-8")).get("findings")
        s.ok("close 3: cost.json findings: the close's one finding, to fix, in the close run", isinstance(got, dict) and got["total"]["found"] >= 1 and got["total"]["fix"] >= 1
             and got["close"]["found"] >= 1, "got %r" % (got,))
    finally:
        wr._cleanup_world(w)


def case_no_run(wr):
    w = wr.world(tasks=[wp.task("T1", 1, ["README.md"])])
    try:
        r = helpers.fwx(w.cwd, "wave", "cost", "--phase", w.part, env=w.env())
        s.eq("wave cost, no run of the phase: exit 2", r.returncode, 2)
    finally:
        wr._cleanup_world(w)


def case_removed_worktree(wr):
    """DTC-329 gap 4: the runs of a phase whose worktree was removed after the merge (their part_dir is under a folder that is gone) are the phase's runs,
    matched by the path after `.fwx`. red: exit 2 `fwx wave cost: no run of <phase>`"""
    w = wr.world(tasks=[wp.task("T1", 1, ["README.md"])])
    try:
        rel = w.part.split(os.sep + ".fwx" + os.sep, 1)[1]
        common = helpers.git(w.cwd, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
        helpers.write(os.path.join(common, "fwx", "runs", "gone-1"), "state.json", json.dumps({
            "run": "gone-1", "part_dir": os.path.join(w.cwd, "removed-worktree", ".fwx", rel, "01.1-x"), "started": 1.0, "workers": {}}))
        r = helpers.fwx(w.cwd, "wave", "cost", "--phase", w.part, "--json", env=w.env(CLAUDE_CODE_SESSION_ID=SID))
        s.eq("removed worktree: exit and the run found", (r.returncode in (0, 77), [x["run"] for x in json.loads(r.stdout)["workers"]["runs"]] if r.stdout.strip() else r.stderr[-200:]),
             (True, ["gone-1"]))
    finally:
        wr._cleanup_world(w)


def case_protected_worktree():
    """r1-F2.x: in a repo with default_branch_protected and a tracked .fwx/, the phase lives in the worktree and the session stores its folder
    relative to that worktree: the orchestrator is found from the bound session alone, no CLAUDE_CODE_SESSION_ID needed on `wave cost`.
    red: wave cost exits 77 with `cost: NOT RUN, NOT ARMED (orchestrator: looked for 0, found 0)` (the session reads `.fwx/...`, the lookup `../wt/.fwx/...`)."""
    main = helpers.toy_repo({"README": "toy\n", ".fwx/PROJECT.md": "# toy\n"})
    helpers.write(main, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"default_branch_protected": True}}))
    wt = helpers.add_worktree(main, "phase-branch")
    conf = helpers.mkdtemp("fwx-conf-")
    part = os.path.join(wt, ".fwx", "milestones", "v1", "phases", "01-toy")
    helpers.write(part, "audit.tsv", "date\tkind\tsha\tdetail\trc\n" + DAY + "T10:00:00Z\tstage\tabc\texecuting\t\n")
    helpers.write(os.path.join(conf, "projects", "toy-orchestrator"), SID + ".jsonl", line("b", "T10:01:00Z", read=1_000_000) + "\n")
    env = {"CLAUDE_CONFIG_DIR": conf}
    r = helpers.fwx(wt, "session", "attach", part, env=dict(env, CLAUDE_CODE_SESSION_ID=SID))
    s.eq("protected: session attach", r.returncode, 0)
    runs = os.path.join(main, ".git", "fwx", "runs", "r-1")
    helpers.write(runs, "state.json", json.dumps({"run": "r-1", "part_dir": part, "started": 1.0, "workers": {}}))
    r = helpers.fwx(wt, "wave", "cost", "--phase", part, env=env)
    s.ok("protected: the bound session finds the orchestrator", r.returncode == 0 and "cost: orchestrator claude-opus-5-5 1.0M tok $0.20, 1 calls" in r.stdout,
         "exit %d %s %s" % (r.returncode, r.stdout[:300], r.stderr[-200:]))
    # r2-F1.x: the same phase named from another checkout (the main one): the lookup follows the phase's own root, not the caller's
    # red: exit 77 `cost: NOT RUN, NOT ARMED (orchestrator: looked for 0, found 0)` (the lookup read `../<wt>/.fwx/...`)
    r = helpers.fwx(main, "wave", "cost", "--phase", part, env=env)
    s.ok("protected: the phase named from the main checkout finds the orchestrator", r.returncode == 0 and "cost: orchestrator claude-opus-5-5 1.0M tok $0.20, 1 calls" in r.stdout,
         "exit %d %s %s" % (r.returncode, r.stdout[:300], r.stderr[-200:]))


if __name__ == "__main__":
    import wave_run_world as wr
    case_close(wr)
    case_needs_owner(wr)
    case_no_run(wr)
    case_removed_worktree(wr)
    case_protected_worktree()
    s.done()
