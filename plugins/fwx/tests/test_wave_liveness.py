#!/usr/bin/env python3
"""Branch-lock liveness for `fwx wave run` and `fwx wave remove`, and `fwx wave list` on a broken `.claude/fwx.json`.

A killed `fwx wave run` leaves `state.json` with `"state": "active"` and its old PID; if the OS later reuses that PID for
an unrelated process, checking `/proc/<pid>` alone falsely blocks `--resume` and `wave remove`. The exclusive `flock` on
the branch lock (`run.lock_branch`) is held by the kernel only while a live driver process runs, so the lock decides
liveness. When `state.json` omits `branch`, `cleanup._refuse_live` fails closed to the PID check. `fwx wave list` also
catches `config.ConfigError` and exits 2 in one line instead of printing a traceback on an unreadable `.claude/fwx.json`.

Red before the fix (python3 plugins/fwx/tests/test_wave_liveness.py on 7b560c1, 13 of 23 checks failed):
  FAIL: stale active + live unrelated pid: wave remove exits 0: got 2, want 0
  FAIL: stale active + live unrelated pid: wave remove is not refused as still running: stderr='fwx wave remove: run 01-alpha-be41d10-1 is still running (pid 1677): its worktrees and report folders are in use; remove them after it ends\n'
  FAIL: stale active + live unrelated pid: wave remove cleared scratch: /tmp/fwx-wt-4lbcgk95/phase/.fwx-agent/01-alpha-be41d10-1/r1
  FAIL: stale active + live unrelated pid: wave run --resume is not refused as already running: exit=2 stderr='fwx wave run: run 01-alpha-be41d10-1 is already running on phase (pid 1677): wait for it, or start again with `fwx wave run --resume 01-alpha-be41d10-1` once it ended\n' stdout=''
  FAIL: stale active + live unrelated pid: wave run --resume entered drive: exit=2 stderr='fwx wave run: run 01-alpha-be41d10-1 is already running on phase (pid 1677): wait for it, or start again with `fwx wave run --resume 01-alpha-be41d10-1` once it ended\n' stdout=''
  FAIL: broken fwx.json (plain): exit 2: got 1, want 2
  FAIL: broken fwx.json (plain): exactly one stderr line: got 46, want 1
  FAIL: broken fwx.json (plain): stderr starts with fwx wave list:: stderr='Traceback (most recent call last):\n  File ".../plugins/fwx/lib/fwx/config.py", line 125, in _read\n    data = json.loads(text)...'
  FAIL: broken fwx.json (plain): no Python traceback: stderr='Traceback (most recent call last):...'
  FAIL: broken fwx.json (--json): exit 2: got 1, want 2
  FAIL: broken fwx.json (--json): exactly one stderr line: got 46, want 1
  FAIL: broken fwx.json (--json): stderr starts with fwx wave list:: stderr='Traceback (most recent call last):...'
  FAIL: broken fwx.json (--json): no Python traceback: stderr='Traceback (most recent call last):...'

`fwx wave list` (plain and `--json`) and `run.holder` decide liveness by the same branch lock (`run.running`). Red before (on 444f9ee,
they asked the pid alone; the live-lock-holder control passed):
  FAIL: stale active + live unrelated pid: wave list --json alive: got [True], want [False]
  FAIL: stale active + live unrelated pid: wave list says dead: stdout='01-alpha-ebe6de1-1 part=01-alpha branch=phase active pid=10830 alive workers=0/0 step=wave 1'
  FAIL: stale active + live unrelated pid: run.holder: got '01-alpha-ebe6de1-1', want 'None'
An ended run is not running and its branch lock is never probed for it (`wave list` is polled; the probe holds the lock for an instant).
Red before (on 0064d1e, `running` probed every row whose pid answered):
  FAIL: ended run, live pid, lock held: wave list --json alive: got [True], want [False]
  FAIL: ended run, live pid, lock held: wave list says dead: stdout='01-alpha-da914fd-1 part=01-alpha branch=phase done pid=1388193 alive workers=0/0 step=wave 1'
  FAIL: ended run, live pid: wave list and holder never probe the branch lock: got '2', want '0'
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
PY = sys.executable

s = helpers.Suite()  # no /proc gate: cleanup reads a pid's liveness through fwx.sysutil without it (10.6 T3)


def make_stub_orca():
    """A PATH directory with a stub `orca` that exits 1 immediately so `wave run --resume` passes `need_orca` and fails fast in `drive`."""
    bin_dir = helpers.mkdtemp("fwx-stub-orca-")
    helpers.stub(bin_dir, "orca", "import sys\nsys.stderr.write('stub orca: not running\\n')\nsys.exit(1)\n")
    return bin_dir


def make_scene(branch="phase"):
    repo = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n.claude/\n"})
    helpers.write(repo, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"checks": ["true"]}}))
    wt = helpers.add_worktree(repo, branch)
    head = helpers.git(wt, "rev-parse", "HEAD").strip()
    part = os.path.join(wt, ".fwx", "milestones", "v1", "phases", "01-alpha")
    os.makedirs(part, exist_ok=True)
    run_id = "01-alpha-%s-1" % head[:7]
    runs_dir = os.path.join(repo, ".git", "fwx", "runs")
    run_dir = os.path.join(runs_dir, run_id)
    os.makedirs(run_dir, exist_ok=True)
    return repo, wt, head, part, run_id, run_dir


def write_active_state(run_dir, run_id, branch, part, wt, head, pid, include_branch=True):
    st = {
        "run": run_id,
        "part_dir": part,
        "plane": "session",
        "pid": pid,
        "state": "active",
        "step": "wave 1",
        "orca_run": None,
        "workers": {},
        "worktrees": [],
        "steps": [],
        "args": {
            "run": run_id,
            "part_dir": part,
            "plane": "session",
            "branch": branch,
            "checkout": wt,
            "base": head,
            "cap": 1,
            "waves": [{"n": 1, "tasks": [], "serial": False}],
            "done": [],
            "fix": None,
            "revert": None,
            "from": None,
            "unattended": False,
            "security": {"needed": False},
            "models": {},
        },
        "flags": {"control": None, "orchestrator": None},
        "forwarded": {},
        "announced": [],
        "result": None,
        "started": 1000.0,
    }
    if include_branch:
        st["branch"] = branch
    helpers.write(run_dir, "state.json", json.dumps(st))


def stop_proc(proc):
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                helpers.deliberate_kill("test_wave_liveness: stop_proc SIGKILL fallback")
                proc.kill()
                proc.wait(timeout=5)
    except OSError:
        pass


def check_list(wt, run_id, pid, want, label):
    """`wave list --json`, `wave list` and `run.holder` agree with the branch lock on whether the run lives."""
    got = helpers.fwx(wt, "wave", "list", "--json")
    rows = [x for x in json.loads(got.stdout)["runs"] if x.get("run") == run_id] if got.returncode == 0 else []
    s.eq("%s: wave list --json alive" % label, [x.get("alive") for x in rows], [want])
    plain = helpers.fwx(wt, "wave", "list")
    s.ok("%s: wave list says %s" % (label, "alive" if want else "dead"),
         ("pid=%d %s " % (pid, "alive" if want else "dead")) in plain.stdout, "stdout=%r" % plain.stdout[:300])
    probe = ("import sys\nsys.path.insert(0, %r)\nfrom fwx.execute import run\nst = run.holder(%r, 'phase')\nprint(st and st['run'])\n"
             % (os.path.join(ROOT, "lib"), wt))
    res = subprocess.run([PY, "-c", probe], cwd=wt, env=helpers.clean_env(), capture_output=True, text=True)
    s.eq("%s: run.holder" % label, res.stdout.strip(), run_id if want else "None")


def check_ended(wt, run_dir, run_id, pid):
    """An ended run is not running whatever its pid and its branch's lock say, and `wave list` (the Orca panel polls it) never probes the lock
    for it: the probe holds LOCK_EX for an instant, and a `wave run` starting on that branch then would fail `lock_branch`."""
    path = os.path.join(run_dir, "state.json")
    with open(path, encoding="utf-8") as f:
        st = json.load(f)
    st["state"] = "done"
    helpers.write(run_dir, "state.json", json.dumps(st))
    got = helpers.fwx(wt, "wave", "list", "--json")
    rows = [x for x in json.loads(got.stdout)["runs"] if x.get("run") == run_id] if got.returncode == 0 else []
    s.eq("ended run, live pid, lock held: wave list --json alive", [x.get("alive") for x in rows], [False])
    plain = helpers.fwx(wt, "wave", "list")
    s.ok("ended run, live pid, lock held: wave list says dead", ("pid=%d dead " % pid) in plain.stdout, "stdout=%r" % plain.stdout[:300])
    probe = ("import sys\nsys.path.insert(0, %r)\nfrom fwx.execute import run, cleanup\ncalls = []\n"
             "cleanup.branch_locked = lambda top, branch: calls.append(branch) or True\n"
             "run.listing(%r); run.listing_json(%r); run.holder(%r, 'phase')\nprint(len(calls))\n" % (os.path.join(ROOT, "lib"), wt, wt, wt))
    res = subprocess.run([PY, "-c", probe], cwd=wt, env=helpers.clean_env(), capture_output=True, text=True)
    s.eq("ended run, live pid: wave list and holder never probe the branch lock", res.stdout.strip(), "0")


def case_stale_active_reused_pid():
    """Case 1: stale active state.json naming a live unrelated PID (no branch lock held) blocks neither `wave remove` nor `wave run --resume`."""
    _, wt, head, part, run_id, run_dir = make_scene()
    stub_bin = make_stub_orca()
    env = {"PATH": stub_bin + os.pathsep + os.environ.get("PATH", "")}
    proc = subprocess.Popen([PY, "-c", "import time; time.sleep(60)"])
    try:
        write_active_state(run_dir, run_id, "phase", part, wt, head, proc.pid)
        scratch = os.path.join(wt, ".fwx-agent", run_id, "r1")
        helpers.write(scratch, "report.json", "{}\n")

        rem = helpers.fwx(wt, "wave", "remove", "--run", run_id, env=env)
        s.eq("stale active + live unrelated pid: wave remove exits 0", rem.returncode, 0)
        s.ok("stale active + live unrelated pid: wave remove is not refused as still running",
             "is still running" not in rem.stderr, "stderr=%r" % rem.stderr[:240])
        s.ok("stale active + live unrelated pid: wave remove cleared scratch", not os.path.exists(scratch), scratch)

        write_active_state(run_dir, run_id, "phase", part, wt, head, proc.pid)
        check_list(wt, run_id, proc.pid, False, "stale active + live unrelated pid")

        # Restore active state for --resume check
        write_active_state(run_dir, run_id, "phase", part, wt, head, proc.pid)
        res = helpers.fwx(wt, "wave", "run", "--resume", run_id, env=env)
        s.ok("stale active + live unrelated pid: wave run --resume is not refused as already running",
             "is already running on" not in res.stderr,
             "exit=%d stderr=%r stdout=%r" % (res.returncode, res.stderr[:240], res.stdout[:240]))
        s.ok("stale active + live unrelated pid: wave run --resume entered drive",
             ("run %s resumed:" % run_id) in res.stdout,
             "exit=%d stderr=%r stdout=%r" % (res.returncode, res.stderr[:240], res.stdout[:240]))
    finally:
        stop_proc(proc)


def case_live_lock_holder():
    """Case 2 (negative control): a real live lock holder still causes BOTH `wave run --resume` and `wave remove` to refuse with exact messages."""
    _, wt, head, part, run_id, run_dir = make_scene()
    stub_bin = make_stub_orca()
    env = {"PATH": stub_bin + os.pathsep + os.environ.get("PATH", "")}
    holder_code = (
        "import sys, time\n"
        "sys.path.insert(0, %r)\n"
        "from fwx.execute import run\n"
        "lock = run.lock_branch(%r, %r)\n"
        "print('LOCKED', flush=True)\n"
        "time.sleep(60)\n"
        % (os.path.join(ROOT, "lib"), wt, "phase")
    )
    holder = subprocess.Popen(
        [PY, "-c", holder_code],
        cwd=wt,
        env=helpers.clean_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready = holder.stdout.readline().strip()
        if not s.eq("live lock holder: child acquired branch lock", ready, "LOCKED"):
            return
        write_active_state(run_dir, run_id, "phase", part, wt, head, holder.pid)
        scratch = os.path.join(wt, ".fwx-agent", run_id, "r1")
        helpers.write(scratch, "report.json", "{}\n")

        want_run = (
            "run %s is already running on %s (pid %s): wait for it, or start again with `fwx wave run --resume %s` once it ended"
            % (run_id, "phase", holder.pid, run_id)
        )
        res = helpers.fwx(wt, "wave", "run", "--resume", run_id, env=env)
        s.eq("live lock holder: wave run --resume exits 2", res.returncode, 2)
        s.ok("live lock holder: wave run --resume prints exact refusal", want_run in res.stderr,
             "got %r, want substring %r" % (res.stderr[:300], want_run))

        want_rem = (
            "run %s is still running (pid %d): its worktrees and report folders are in use; remove them after it ends"
            % (run_id, holder.pid)
        )
        rem = helpers.fwx(wt, "wave", "remove", "--run", run_id, env=env)
        s.eq("live lock holder: wave remove exits 2", rem.returncode, 2)
        s.ok("live lock holder: wave remove prints exact refusal", want_rem in rem.stderr,
             "got %r, want substring %r" % (rem.stderr[:300], want_rem))
        s.ok("live lock holder: scratch left untouched", os.path.exists(scratch), scratch)
        with open(os.path.join(run_dir, "state.json"), encoding="utf-8") as f:
            s.eq("live lock holder: state untouched", json.load(f).get("state"), "active")
        check_list(wt, run_id, holder.pid, True, "live lock holder")
        check_ended(wt, run_dir, run_id, holder.pid)
    finally:
        stop_proc(holder)


def case_missing_branch_fails_closed():
    """Fail-closed guard: active state.json without `branch` and with a live PID still refuses `wave remove`."""
    _, wt, head, part, run_id, run_dir = make_scene()
    proc = subprocess.Popen([PY, "-c", "import time; time.sleep(60)"])
    try:
        write_active_state(run_dir, run_id, "phase", part, wt, head, proc.pid, include_branch=False)
        rem = helpers.fwx(wt, "wave", "remove", "--run", run_id)
        s.eq("missing branch in state.json: wave remove exits 2", rem.returncode, 2)
        s.ok("missing branch in state.json: wave remove fails closed",
             "is still running (pid %d)" % proc.pid in rem.stderr,
             "stderr=%r" % rem.stderr[:240])
    finally:
        stop_proc(proc)


def case_broken_fwx_json_wave_list():
    """Case 3: broken `.claude/fwx.json` makes `fwx wave list` (and `--json`) exit 2 with one `fwx wave list:` line and no traceback."""
    ws = helpers.mkdtemp("fwx-broken-cfg-")
    helpers.write(ws, ".claude/fwx.json", "{\n")
    sub = os.path.join(ws, "sub")
    os.makedirs(sub)
    helpers.git(sub, "init", "-q", "-b", "master")
    helpers.write(sub, "README", "nested\n")
    helpers.git(sub, "add", "-A")
    helpers.git(sub, "commit", "-q", "-m", "init")

    for label, extra in (("plain", ()), ("--json", ("--json",))):
        r = helpers.fwx(sub, "wave", "list", *extra)
        lines = [line for line in r.stderr.splitlines() if line.strip()]
        s.eq("broken fwx.json (%s): exit 2" % label, r.returncode, 2)
        s.eq("broken fwx.json (%s): stdout empty" % label, r.stdout, "")
        s.eq("broken fwx.json (%s): exactly one stderr line" % label, len(lines), 1)
        s.ok("broken fwx.json (%s): stderr starts with fwx wave list:" % label,
             bool(lines) and lines[0].startswith("fwx wave list:"),
             "stderr=%r" % r.stderr[:300])
        s.ok("broken fwx.json (%s): no Python traceback" % label,
             "Traceback" not in r.stderr,
             "stderr=%r" % r.stderr[:300])


def case_dead_run_retired():
    """DTC-303: an `active` run whose pid is gone and whose branch lock is free is retired by `wave remove`: state `failed` with the why,
    its unreleased worker stopped and released through Orca (a refusal is named in the JSON, exit stays 0), and `wave list` shows it `failed`.
    Red before the fix: `FAIL: a dead run is retired by wave remove: state got 'active', want 'failed'`."""
    _, wt, head, part, run_id, run_dir = make_scene()
    calls = os.path.join(helpers.mkdtemp("fwx-orca-calls-"), "calls.txt")
    stub_bin = helpers.mkdtemp("fwx-stub-orca-log-")
    helpers.stub(stub_bin, "orca", "import sys\nwith open(%r, 'a') as f:\n    f.write(' '.join(sys.argv[1:]) + '\\n')\n"
                 "if 'worker-stop' in sys.argv and 'dsp_bad' in sys.argv:\n    sys.stderr.write('refused\\n')\n    sys.exit(1)\n"
                 "print('{\"ok\": true, \"result\": {}}')\n" % calls)
    env = {"PATH": stub_bin + os.pathsep + os.environ.get("PATH", "")}
    gone = subprocess.Popen([PY, "-c", "pass"])
    gone.wait()
    write_active_state(run_dir, run_id, "phase", part, wt, head, gone.pid)
    path = os.path.join(run_dir, "state.json")
    with open(path, encoding="utf-8") as f:
        st = json.load(f)
    st["workers"] = {"T1/1": {"unit": "T1", "role": "executor", "worktree": os.path.join(wt, "w1"), "dispatch": "dsp_ok", "state": "running", "released": False},
                     "T2/1": {"unit": "T2", "role": "executor", "worktree": os.path.join(wt, "w2"), "dispatch": "dsp_bad", "state": "running", "released": False},
                     "T3/1": {"unit": "T3", "role": "executor", "worktree": os.path.join(wt, "w3"), "dispatch": "dsp_done", "state": "done", "released": True}}
    helpers.write(run_dir, "state.json", json.dumps(st))
    rem = helpers.fwx(wt, "wave", "remove", "--run", run_id, env=env)
    s.eq("a dead run is retired by wave remove: exit", rem.returncode, 0)
    with open(path, encoding="utf-8") as f:
        after = json.load(f)
    s.eq("a dead run is retired by wave remove: state", after.get("state"), "failed")
    s.eq("a dead run is retired by wave remove: why", (after.get("result") or {}).get("why"), "retired by wave remove: process %d dead" % gone.pid)
    log = open(calls, encoding="utf-8").read() if os.path.exists(calls) else ""
    s.ok("the unreleased worker got stop and release", "worker-stop --dispatch dsp_ok" in log and "worker-release --dispatch dsp_ok" in log, log)
    s.ok("a released worker is left alone", "dsp_done" not in log, log)
    s.ok("a refused stop is named in the JSON", "dsp_bad" in rem.stdout and "refused" in rem.stdout, rem.stdout[:400])
    s.ok("the worker whose release was refused is not marked released", after["workers"]["T2/1"].get("released") is False)
    s.ok("the released worker is marked released", after["workers"]["T1/1"].get("released") is True)
    got = helpers.fwx(wt, "wave", "list", "--json")
    rows = [x for x in json.loads(got.stdout)["runs"] if x.get("run") == run_id] if got.returncode == 0 else []
    s.eq("wave list shows the run failed", [x.get("state") for x in rows], ["failed"])


case_stale_active_reused_pid()
case_dead_run_retired()
case_live_lock_holder()
case_missing_branch_fails_closed()
case_broken_fwx_json_wave_list()
s.done()
