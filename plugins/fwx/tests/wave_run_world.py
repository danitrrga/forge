"""The toy world of the `fwx wave run` tests (test_wave_run_core, _resume, _steer, _terminal and _signals; test_wave_review, test_close_record, test_council_seat,
test_guard and scripts/bench/wave_cost.py import it): a Scene with a fake `orca` (tests/fake_orca.py) on a PATH of its own, and the helpers that
start, steer, stop and read a run. It holds no case and runs nothing: each test file builds its own `helpers.Suite()` and its own CASES.
Split out of test_wave_run.py, whose cases now sit in the test_wave_run_* files."""
import json

import os

import re

import subprocess

import sys

import threading

import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

import helpers  # noqa: E402

from test_wave_prepare import CRIT, Scene, front, task  # noqa: E402

ROOT = helpers.ROOT

sys.path.insert(0, os.path.join(ROOT, "lib"))

from fwx import state as state_mod, sysutil  # noqa: E402

from fwx.core import stages as stages_mod  # noqa: E402

from fwx.execute import orca as orca_mod  # noqa: E402

FAKE = os.path.join(ROOT, "tests", "fake_orca.py")

T = helpers.time_scale()  # 1 on a quiet machine; a starved one (forge test runs at nice 19) makes every child of the toy run slower, so every wall-clock bound below grows with it

LIMIT = 2.5 * T

IDLE = 0.4 * T

STEER_LIMIT = 5 * T  # case_steer: a parked question is stopped after 3 * limit, and 3 * 2.5 s left a loaded CI runner too little margin

LINE = re.compile(r"run (\S+) (done|failed|needs-owner): (.*)\Z")

BAD = "python3 -c \"import os,sys; sys.exit(1 if os.path.exists('BAD') else 0)\""

THREE = [task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"]), task("T3", 2, ["src/c.py"])]

FILES = {"T1": {"src/a.py": "a1\n"}, "T2": {"src/b.py": "b1\n"}, "T3": {"src/c.py": "c1\n"}}

class World:
    """A Scene (toy repo, phase worktree, the part's plan) with a fake orca on a PATH of its own."""

    def __init__(self, tasks=None, recipe=("true",), cap=1, behave=None, registered=(), nested=None, rounds=None):
        self.scene = Scene(tasks=tasks or THREE, recipe=recipe, settings={"worktree": {"baseRef": "head"}, "env": {"KEEP_ME": "1"}}, nested=nested,
                           config=dict({"limits": {"per_project": {"executor": cap}, "default_cap": {"supervised": 3, "unattended": 4}}}, **({"rounds": rounds} if rounds else {})))
        sc = self.scene
        self.repo, self.cwd, self.part = sc.code, sc.cwd, sc.part  # the repository the part works in: the workspace's own, or a nested one
        self.dir = helpers.mkdtemp("fwx-orca-")
        self.bin = os.path.join(self.dir, "bin")
        helpers.stub(self.bin, "orca", "import runpy, sys\nsys.argv[0] = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (FAKE, FAKE))
        self.behave = dict({"files": FILES, "criteria": [c["id"] for c in CRIT], "registered": list(registered)}, **(behave or {}))
        self.set_behave()
        self.common = os.path.join(sc.repo, ".git")  # fwx's folder is the workspace's, whichever repo the part works in
        self.procs = []
        self._lock = threading.Lock()
        self._stopped = False

    def _track(self, p):
        with self._lock:
            self.procs.append(p)
            stopped = self._stopped
        if stopped:
            self.stop()
            raise RuntimeError("world stopped")
        return p

    def set_behave(self):
        helpers.write(self.dir, "behave.json", json.dumps(self.behave))

    def env(self, **extra):
        e = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "FAKE_ORCA_DIR": self.dir, "CLAUDE_CONFIG_DIR": self.scene.conf,
             "FWX_RUN_POLL_S": "0.05", "FWX_RUN_IDLE_S": str(IDLE), "FWX_RUN_LIMIT_S": str(LIMIT),
             "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
             "ORCA_AGENT_SESSION_ID": "leak", "ORCA_AGENT_SESSION_SPAWN_TOKEN": "leak", "ORCA_STRUCTURED_SESSION": "leak",
             # Every run here is a relaunched one (execute/relaunch.py), so `--orchestrator` stays in this process: this fake orca never runs a
             # `terminal create --command`, and a relaunch would wait on it forever. In production a run with `--orchestrator` always arrives with
             # a terminal handle of its own (the one it relaunched itself into); test_wave_run_terminal.py has the relaunch.
             "FWX_WAVE_RUN_RESULT": os.path.join(self.dir, "result.json")}
        e.update(extra)
        env = helpers.clean_env(**e)
        if "ORCA_TERMINAL_HANDLE" not in extra:  # a suite run inside a real Orca terminal inherits its handle: only a case that sets it may have it
            env.pop("ORCA_TERMINAL_HANDLE", None)
        return env

    def argv(self, root, *flags, part=None):
        return [sys.executable, os.path.join(root, "bin", "fwx"), "wave", "run", "--part-dir", part or self.part, "--plane", "session", "--branch", "phase"] + list(flags)

    def run(self, *flags, root=ROOT, cwd=None, part=None, **env):
        p = self._track(sysutil.spawn_group(self.argv(root, *flags, part=part), cwd=cwd or self.cwd, env=self.env(**env),
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        try:
            out, err = p.communicate(timeout=120 * T)
        except subprocess.TimeoutExpired:
            kill_group(p)
            p.communicate()
            raise
        return subprocess.CompletedProcess(p.args, p.returncode, out, err)

    def second_part(self, repo, phase="02-beta", tasks=None):
        """Another part of the workspace, working in nested repo `repo`: its phase worktree on branch `phase` (the first part's branch name), its
        plan naming the repo and its post-mortem. (the worktree, the part's folder)"""
        sc = self.scene
        cwd = sc.worktree(repo)
        part = os.path.join(sc.repo, ".fwx", "milestones", "v1", "phases", phase)
        plan = {"size": {"tag": "normal", "parts": 1, "agents": 2}, "criteria": CRIT, "tasks": tasks or [task("T1", 1, ["src/a.py"])],
                "not_built": [], "later": [], "repo": repo}
        helpers.write(part, "plan.md", front(plan))
        helpers.write(part, "postmortem.md", front({"verdict": "ok", "security_review": False, "round": 1}))
        helpers.write(part, "context.md", "# context\n")
        return cwd, part

    def fwx(self, *args):
        return helpers.fwx(self.cwd, *args, env={"CLAUDE_CONFIG_DIR": self.scene.conf})

    def calls(self):
        try:
            with open(os.path.join(self.dir, "state.lock"), "a+b") as lock_f:
                sysutil.wait_lock(lock_f)
                with open(os.path.join(self.dir, "calls.jsonl"), encoding="utf-8") as f:
                    return [json.loads(line) for line in f if line.strip()]
        except OSError:
            return []

    def starts(self):
        return [c["start"] for c in self.calls() if "start" in c]

    def dispatches(self):
        try:
            with open(os.path.join(self.dir, "state.json"), encoding="utf-8") as f:
                return json.load(f)["dispatches"]
        except (OSError, ValueError):
            return {}

    def runs(self):
        folder = os.path.join(self.common, "fwx", "runs")
        return sorted(d for d in os.listdir(folder) if os.path.exists(os.path.join(folder, d, "state.json"))) if os.path.isdir(folder) else []

    def state(self, run):
        return sysutil.read_json(os.path.join(self.common, "fwx", "runs", run, "state.json"))

    def steps(self, run, step):
        folder = os.path.join(self.common, "fwx", "runs", run)
        found = []
        for name in sorted(os.listdir(folder), key=lambda n: int(n.split("-")[0]) if n.split("-")[0].isdigit() else 0):
            if re.match(r"\d+-%s\.json\Z" % step, name):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    found.append(json.load(f))
        return found

    def worktrees(self):
        out = helpers.git(self.repo, "worktree", "list", "--porcelain")
        return [line.split(" ", 1)[1] for line in out.splitlines() if line.startswith("worktree ")]

    def state_json(self):
        try:
            with open(os.path.join(self.dir, "state.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def terminals(self):
        try:
            with open(os.path.join(self.dir, "state.json"), encoding="utf-8") as f:
                return json.load(f).get("terminals", {})
        except (OSError, ValueError):
            return {}

    def edit_fake_state(self, edit):
        """`edit(data)` on the fake's state.json, made while holding its state.lock: a fake call is the whole of one lock hold (load, work, save), so
        once the lock is ours none is in flight, one that was killed has ended (its lock goes with its last file), and none that starts next can save a
        registry it read before the edit. Without the lock a call of a run that was cut a moment ago can still replace the edited file with its stale copy
        (DTC-340: 'terminal resume (gone): terminals made: got 1, want 2' on CI)."""
        path = os.path.join(self.dir, "state.json")
        with open(os.path.join(self.dir, "state.lock"), "a+b") as lock_f:
            sysutil.wait_lock(lock_f, timeout=30)
            try:
                data = sysutil.read_json(path)
                edit(data)
                tmp = "%s.%d.edit" % (path, os.getpid())
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                sysutil.replace(tmp, path)
            finally:
                sysutil.unlock(lock_f)

    def put_done(self, tasks=("T1", "T2", "T3"), findings=()):
        """Tasks already on the phase branch, committed as an executor's merge leaves them (`Fwx-Task` and `Fwx-Run`)."""
        base = helpers.git(self.cwd, "rev-parse", "HEAD").strip()
        run = "01-alpha-%s-1" % base[:7]
        for t in tasks:
            for rel, text in FILES[t].items():
                helpers.write(self.cwd, rel, text)
            helpers.git(self.cwd, "add", "-A")
            helpers.git(self.cwd, "commit", "-q", "-m", "work %s\n\nFwx-Task: 01-alpha/%s\nFwx-Run: %s" % (t, t, run))
        for f in findings:
            helpers.write(self.cwd, "src/f-%s.txt" % f, "x\n")
            helpers.git(self.cwd, "add", "-A")
            helpers.git(self.cwd, "commit", "-q", "-m", "fix %s\n\nFwx-Finding: %s\nFwx-Run: %s" % (f, f, run))

    def stop(self):
        with self._lock:
            self._stopped = True
            procs = list(self.procs)
        for p in procs:
            if p.poll() is None:
                helpers.deliberate_kill("wave_run_world")
                try:
                    if sysutil.WINDOWS or os.getpgid(p.pid) == p.pid:
                        sysutil.kill_group(p)
                    else:
                        p.kill()
                except OSError:
                    pass
                try:
                    p.wait()
                except OSError:
                    pass

WORLDS = []

WORLDS_LOCK = threading.Lock()

def world(**kw):
    w = World(**kw)
    with WORLDS_LOCK:
        WORLDS.append(w)
    return w

def _cleanup_world(w):
    """Stop a world and remove its folders now (test_wave_review, test_close_record and test_council_seat call it per case)."""
    w.stop()
    with WORLDS_LOCK:
        if w in WORLDS:
            WORLDS.remove(w)
    dirs = [w.dir, w.scene.repo, w.scene.conf]
    wt_parent = os.path.dirname(w.scene.cwd)
    if os.path.basename(wt_parent).startswith("fwx-wt-"):
        dirs.append(wt_parent)
    stub = w.scene.env.get("PATH", "").split(os.pathsep)[0]
    if stub and os.path.basename(stub).startswith("fwx-orca-stub-"):
        dirs.append(stub)
    for d in dirs:
        helpers.remove(d)

def line_of(r):
    m = LINE.match(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else None
    return m

def units(w):
    return [x["unit"] for x in w.starts()]


# ---------------------------------------------------------------------------------------------------------------------- the loop

def stop_lags(w, run, unit, stopped, since=None):
    """Seconds from `since` (default: the runner's own start stamp of `unit` in state.json) to each recorded stop. The fake's call
    time `t` is taken after the fake process boots, so measuring from the fake's `worker-start` lags the runner's limit clock by that boot time
    (up to ~0.7 s on a loaded 4-CPU CI runner: `stopped after [2.2] s` against a 2.5 s limit). In a multi-worker wave, when the earliest worker
    hits LIMIT first, `finish()` tears down later-started siblings immediately, so pass the earliest worker's `started` as `since`."""
    rec = w.state(run)["workers"].get("%s/1" % unit) or {}
    t0 = since if since is not None else rec.get("started")
    return [t - t0 for t in stopped] if t0 else []

def end_rows(w, run):
    """The stage rows of the part's audit.tsv that name run `run` (the one a failed or needs-owner run writes as it ends)."""
    return [x for x in state_mod.read_rows(os.path.join(w.part, "audit.tsv")) if x.get("kind") == "stage" and run in x.get("detail", "")]

def journal_units(w, verb="report"):
    """The units of the `wave <verb>` steps in the journal of the world's run, in the order they were made (none while state.json is being replaced: Windows refuses the read)."""
    try:
        steps = w.state(w.runs()[0])["steps"] if w.runs() else []
    except (OSError, ValueError):
        return []
    return [x["words"][x["words"].index("--unit") + 1] for x in steps if x["words"][:2] == ["wave", verb] and "--unit" in x["words"]]

def recorded(w, unit):
    """Whether the state of the world's run holds a started worker of `unit`: a test that cuts a run once the fake has logged that worker's start cuts it
    while the run may still be inside `orca.start` (the worker not yet recorded), so such a cut waits for this instead."""
    try:
        st = w.state(w.runs()[0]) if w.runs() else {}
    except (OSError, ValueError):
        return False
    return any(x.get("unit") == unit and x.get("dispatch") for x in (st.get("workers") or {}).values())

ORCH = "orca_session_id:11111111-2222-3333-4444-555555555555"

NEW_ORCH = "orca_session_id:99999999-8888-7777-6666-555555555555"

def orchestra(w, *args):
    """A call to the fake orca as the orchestrator makes it: from its own chat (session variables in the environment, no `--from`)."""
    return subprocess.run([os.path.join(w.bin, "orca")] + list(args) + ["--json"], env=w.env(), capture_output=True, text=True, timeout=60)

def sent(w, to):
    """What the run sent to `to`: [{to, type, subject, body, sender}] in order."""
    return [dict(c["send"], sender=c.get("sender")) for c in w.calls() if c.get("send") and c["send"]["to"] == to and not c.get("refused")]

def wait_for(pred, secs=20 * T):
    end = time.time() + secs
    while time.time() < end:
        got = pred()
        if got:
            return got
        time.sleep(0.05)
    return None

def start_run(w, root, *flags, **env):
    p = sysutil.spawn_group(w.argv(root, *flags), cwd=w.cwd, env=w.env(**env), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return w._track(p)

def kill_group(p):
    helpers.deliberate_kill("kill_group")
    try:
        sysutil.kill_group(p)  # the whole group: a fake orca call in flight would save a stale state.json after it
    except OSError:
        pass
    p.wait()

def finish_run(p, timeout=60):
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(p)
        out, err = p.communicate()
    return subprocess.CompletedProcess(p.args, p.returncode, out, err)

def seed_phase_row(w):
    """The phase worktree as a row of the fake's `worktree list`, as Orca lists a worktree it manages."""
    st = w.state_json() or {"repos": [], "runs": 0, "n": 0, "dispatches": {}, "launches": {}}
    st.setdefault("wts", {})["wt_phase"] = {"id": "wt_phase", "path": os.path.realpath(w.cwd), "branch": "phase"}
    helpers.write(w.dir, "state.json", json.dumps(st))

def creates(w):
    return [c["argv"] for c in w.calls() if c["argv"][:2] == ["worktree", "create"]]

def flag_of(argv, name):
    return argv[argv.index(name) + 1] if name in argv else None
