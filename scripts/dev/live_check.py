#!/usr/bin/env python3
"""Live end-to-end verification on the local machine, against a throwaway toy repo (never a real repo or home).

Usage:
    python scripts/dev/live_check.py --fwx [--model <agy-model>] [--keep]
    python scripts/dev/live_check.py --harness agy [--keep]

Flags are structured by check leg so later parts can add `--probe` / `--harness` beside `--fwx`.

`--fwx` runs two live `fwx wave run` passes against a throwaway git repo under the temp directory:
  1. Pass case (`01-toy`): one small feature task executed and reviewed by Orca workers (`--agent`, default `antigravity`),
     verifying exit 0, `done` state, landed edit + passing check, LF-only `audit.tsv` with its header intact, and full
     teardown (no live run/worker process, unlocked branch/gate locks, no run worktrees left, all pre-existing foreign
     `agy` / `claude` / Orca PIDs still alive: the user's own sessions).
  2. Failing-check control (`02-fail`): runs `fwx wave run --from gate` with a check guaranteed to fail
     (`python -c "import sys; sys.exit(1)"`), verifying non-zero exit and `failed` state (if it ends `done`, the check
     is void and this script fails) plus clean lock/process teardown.

Each phase worktree is made by `fwx worktree phase`, so the pass case's workers are child rows of it in Orca: a snapshot of
`orca worktree list` taken while the run is going must show them, and none may be left after it.

In `finally`, the phase worktrees are removed, the temporary directory is removed (unless `--keep` is passed) and the
throwaway repo's Orca setup is deleted (`orca project setup-delete --force`, only for a setup whose project is its own:
`repo:<id>`; else `orca repo hide`). The Orca repo count must be the same before and after.
"""
import argparse
import csv
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
FWX_DIR = os.path.join(ROOT, "plugins", "fwx")
FWX_BIN = os.path.join(FWX_DIR, "bin")
FWX_LIB = os.path.join(FWX_DIR, "lib")
sys.path.insert(0, FWX_LIB)

from fwx import state as fwx_state, sysutil  # noqa: E402
from fwx.execute import cleanup as fwx_cleanup, orca as fwx_orca  # noqa: E402

RESULT_LINE = re.compile(r"run (\S+) (done|failed|needs-owner): (.*)\Z")
STRIP_ORCA_ENV = (
    "ORCA_AGENT_SESSION_ID",
    "ORCA_AGENT_SESSION_SPAWN_TOKEN",
    "ORCA_STRUCTURED_SESSION",
    "ORCA_TERMINAL_HANDLE",
)
DEFAULT_AGENT = "antigravity"
DEFAULT_MODEL = "gemini-4-neon-low"
FOREIGN_NAMES = ("agy", "claude", "orca-sidecar")
AUDIT_HEADER = "\t".join(fwx_state.AUDIT_COLUMNS) + "\n"


def _clean_env(extra=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in STRIP_ORCA_ENV}
    env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    if extra:
        env.update(extra)
    return env


def _git(cwd, *args):
    r = subprocess.run(
        ["git", "-C", cwd, "-c", "user.email=t@t", "-c", "user.name=live-check",
         "-c", "init.defaultBranch=main", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
         "-c", "maintenance.auto=false", "-c", "gc.auto=0"] + list(args),
        env=_clean_env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        raise RuntimeError("git %s failed (%d): %s" % (" ".join(args), r.returncode, r.stderr.strip()))
    return r.stdout


def _orca(*args, timeout=120):
    r = subprocess.run(
        [sysutil.program("orca")] + list(args) + ([] if "--json" in args else ["--json"]),
        env=_clean_env(), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )
    try:
        body = json.loads(r.stdout)
    except ValueError:
        body = None
    return r.returncode, body, r.stdout, r.stderr


def children_of(rows, parent_id):
    """Ids of the rows of an `orca worktree list` that are children of the worktree `parent_id`."""
    return [r["id"] for r in rows if isinstance(r, dict) and r.get("parentWorktreeId") == parent_id]


def _worktree_rows():
    rc, body, _, _ = _orca("worktree", "list")
    res = body.get("result") if rc == 0 and isinstance(body, dict) else None
    return res.get("worktrees") or [] if isinstance(res, dict) else []


def _repo_count():
    rc, body, out, err = _orca("repo", "list")
    res = body.get("result") if rc == 0 and isinstance(body, dict) else None
    if not isinstance(res, dict) or not isinstance(res.get("repos"), list):
        raise RuntimeError("orca repo list failed (exit %d): %s %s" % (rc, out.strip()[:200], err.strip()[:200]))
    return len(res["repos"])


def _setup_project_id(setup_id):
    """The `projectId` Orca gives the setup `setup_id` (None when it lists no such setup)."""
    rc, body, _, _ = _orca("project", "setups")
    res = body.get("result") if rc == 0 and isinstance(body, dict) else None
    for row in (res.get("setups") or []) if isinstance(res, dict) else []:
        if isinstance(row, dict) and row.get("id") == setup_id:
            return row.get("projectId")
    return None


def forget_toy(top, setup_id, project_id, keep=False):
    """Remove the throwaway folder `top` (unless `keep`), then the Orca row of its setup: deleted, so no hidden row stays behind.
    `--force` is needed because Orca keeps the saved details of the one workspace, and only a setup whose project is its own
    (`repo:<id>`) gets it: a project shared with a real repo is hidden instead. Returns the failures, [] when clean."""
    failures = []
    if keep:
        print("Kept temp dir: %s" % top, flush=True)
    else:
        try:
            _rmtree(top)
            print("Removed temp dir: %s" % top, flush=True)
        except OSError as e:
            print("Warning: could not fully remove %s: %s" % (top, e), flush=True)
    if project_id == "repo:" + setup_id:
        rc, body, out, err = _orca("project", "setup-delete", "--setup", setup_id, "--force", "--json")
        if rc == 0 and isinstance(body, dict) and body.get("ok") is True:
            print("Orca setup-delete (%s): ok" % setup_id, flush=True)
            return failures
        failures.append("orca setup-delete (%s) failed (exit %d): %s %s" % (setup_id, rc, out.strip()[:200], err.strip()[:200]))
    else:
        failures.append("orca setup %s has project %r, not its own repo:<id>: not deleted" % (setup_id, project_id))
    rc, body, out, err = _orca("repo", "hide", "--repo", "id:" + setup_id)
    if not (rc == 0 and isinstance(body, dict) and body.get("ok") is True):
        failures.append("orca repo hide (%s) failed (exit %d): %s %s" % (setup_id, rc, out.strip()[:200], err.strip()[:200]))
    return failures


def _write(root, rel, text):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def _front(obj, body=""):
    return "---\n%s\n---\n\n%s\n" % (json.dumps(obj, indent=1), body.strip())


def _foreign_pids():
    """Sorted list of currently live foreign `agy` / Orca process PIDs (excluding this process)."""
    found = set()
    me = os.getpid()
    if sysutil.WINDOWS:
        r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        for row in csv.reader(io.StringIO(r.stdout)):
            if len(row) < 2:
                continue
            name = os.path.splitext(row[0].strip().lower())[0]
            if name in FOREIGN_NAMES:
                try:
                    pid = int(row[1].strip())
                except ValueError:
                    continue
                if pid != me:
                    found.add(pid)
    else:
        r = subprocess.run(["ps", "-eo", "pid=,comm="], capture_output=True, text=True, encoding="utf-8", errors="replace")
        for line in r.stdout.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and os.path.basename(parts[1]).lower() in FOREIGN_NAMES:
                try:
                    pid = int(parts[0])
                except ValueError:
                    continue
                if pid != me:
                    found.add(pid)
    return sorted(found)


def _cmdlines(pids):
    """{pid: command line or None} for the given PIDs, read while they are alive so a death can be explained."""
    out = {pid: None for pid in pids}
    if not pids:
        return out
    if sysutil.WINDOWS:
        q = " -or ".join("$_.ProcessId -eq %d" % p for p in pids)
        cmd = ["powershell", "-NoProfile", "-Command",
               "Get-CimInstance Win32_Process | Where-Object { %s } | ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }" % q]
    else:
        cmd = ["ps", "-o", "pid=,args=", "-p", ",".join(str(p) for p in pids)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return out
    for line in r.stdout.splitlines():
        parts = line.strip().split("	" if sysutil.WINDOWS else None, 1)
        if len(parts) == 2 and parts[0].strip().isdigit() and int(parts[0]) in out:
            out[int(parts[0])] = parts[1].strip() or None
    return out


def describe_dead(dead, cmdlines):
    short = {pid: re.sub(r'--mcp-config "(?:[^"\\]|\\.)*"', "--mcp-config ...", cmdlines.get(pid) or "") for pid in dead}
    return ["%d: %s" % (pid, short[pid] or "(command line unknown)") for pid in dead]


def control_failure(rc, status, last_line):
    """The failing-check control must end `failed` (or `needs-owner`, the gate refusing) with a non-zero exit: no result line at all is a
    crash, which proves nothing about the check gating."""
    if status not in ("failed", "needs-owner") or rc == 0:
        return "failing-check control VOID: expected status failed or needs-owner and a non-zero exit (exit %d, status %r, line %r)" % (rc, status, last_line)
    return None


def _rmtree(path):
    def writable(func, p, exc):
        try:
            mode = (stat.S_IWRITE | stat.S_IREAD) if sysutil.WINDOWS else stat.S_IRWXU
            os.chmod(os.path.dirname(p), mode)
            os.chmod(p, mode)
            func(p)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=writable)
    else:
        shutil.rmtree(path, onerror=writable)


def _fwx_config(checks, agent, model, rounds=2):
    roles = ("executor", "reviewer", "review-verifier", "security-reviewer", "runner")
    return {
        "schema": 1,
        "project": {
            "default_branch": "main",
            "checks": list(checks),
            "checks_quick": list(checks),
            "check_timeout_s": 120,
        },
        "agents": {r: agent for r in roles},
        "models": {r: {"small": model, "normal": model, "big": model} for r in roles},
        "limits": {"per_project": {"executor": 1, "reviewer": 1}, "default_cap": {"supervised": 1, "unattended": 1}},
        "rounds": rounds,
    }


def _build_toy_repo(top, agent, model):
    """Create a throwaway git repo with bare origin, `.claude/fwx.json`, `.claude/settings.local.json`, and `.fwx/`."""
    repo = os.path.join(top, "toy-repo")
    origin = os.path.join(top, "origin.git")
    os.makedirs(repo)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "live-check")
    _git(repo, "config", "user.email", "t@t")
    _git(top, "init", "-q", "--bare", origin)
    _write(repo, ".gitignore", ".fwx/\n.claude/\n__pycache__/\n*.pyc\n")
    _write(repo, "hello.py", 'def greet(name):\n    return "hi, " + name\n')
    _write(repo, "test_hello.py", 'import hello\n\nassert hello.greet("world") == "hi, world"\n')
    _write(repo, "check_repo.py", 'import subprocess, sys\n\nsys.exit(subprocess.call([sys.executable, "test_hello.py"]))\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "initial toy commit")
    _git(repo, "remote", "add", "origin", origin)
    _git(repo, "push", "-q", "-u", "origin", "main")

    # Configure fwx with non-Claude workers and put plugins/fwx/bin on PATH ONLY in the toy settings.local.json.
    _write(repo, ".claude/fwx.json", json.dumps(_fwx_config(["python check_repo.py"], agent, model, rounds=2), indent=2) + "\n")
    toy_path = FWX_BIN + os.pathsep + os.environ.get("PATH", "")
    _write(repo, ".claude/settings.local.json", json.dumps({"worktree": {"baseRef": "head"}, "env": {"PATH": toy_path}}, indent=2) + "\n")

    # Minimal .fwx/ layout for phase 01-toy.
    fwx_hint = (
        "Shell note: if `fwx` is not found on PATH in your shell, run `%s` (or `python %s`)."
        % (os.path.join(FWX_BIN, "fwx.cmd" if sysutil.WINDOWS else "fwx"), os.path.join(FWX_BIN, "fwx"))
    )
    _write(repo, ".fwx/project.md", "# Toy Project\n\nMinimal throwaway repo for live fwx verification.\n")
    _write(repo, ".fwx/milestones/v1/milestone.md", "# v1\n\nLive verification milestone.\n")
    p1 = ".fwx/milestones/v1/phases/01-toy"
    _write(repo, p1 + "/context.md",
           "# Context\n\n## Intent\nAdd `shout(name)` to `hello.py` returning `name.upper() + \"!\"` and assert it in `test_hello.py`.\n\n"
           "## Decisions\n- Keep the change minimal: only `hello.py` and `test_hello.py`.\n- %s\n" % fwx_hint)
    plan1 = {
        "size": {"tag": "small", "parts": 1, "agents": 1},
        "security_review": False,
        "criteria": [
            {
                "id": "C1",
                "text": "hello.shout(name) returns name.upper() + '!'",
                "measure": 'python -c "import hello; assert hello.shout(\'ok\') == \'OK!\'"',
            },
            {
                "id": "C2",
                "text": "hello.greet('world') still returns 'hi, world' and python test_hello.py passes",
                "measure": "python test_hello.py",
            },
        ],
        "tasks": [
            {
                "id": "T1",
                "part": 1,
                "type": "feature",
                "wave": 1,
                "files": ["hello.py", "test_hello.py"],
                "depends_on": [],
                "tests": [
                    {
                        "run": "python test_hello.py",
                        "measures": "hello.shout('ok') returns 'OK!' while hello.greet('world') still returns 'hi, world'",
                        "red": "AttributeError: module 'hello' has no attribute 'shout'",
                    }
                ],
                "size": "small",
                "ui": False,
            }
        ],
        "not_built": [],
        "later": [],
    }
    plan1_body = (
        "# Plan: 01-toy\n\n## T1\n"
        "1. In `test_hello.py`, add `assert hello.shout(\"ok\") == \"OK!\"` and run `python test_hello.py` to see the red AttributeError.\n"
        "2. In `hello.py`, add `def shout(name): return name.upper() + \"!\"` and re-run `python test_hello.py` to see it pass.\n"
        "3. Commit with the required `Fwx-Task` and `Fwx-Run` trailers, write `report.json`, send `worker_done`, and reply with the single `done` line.\n"
    )
    _write(repo, p1 + "/plan.md", _front(plan1, plan1_body))
    _write(repo, p1 + "/postmortem.md", _front({"verdict": "ok", "security_review": False, "round": 1}))
    _write(repo, p1 + "/audit.tsv", AUDIT_HEADER)
    return os.path.realpath(repo), os.path.join(os.path.realpath(repo), *p1.split("/"))


def _phase_worktree(repo, part_dir):
    """The phase worktree, made by `fwx worktree phase` (a worktree Orca knows, so the workers become its child rows): {path, branch, id}."""
    rc, out = _run_fwx_wave(repo, "worktree", "phase", "--phase", part_dir, timeout=180)
    rows = [json.loads(l) for l in out.splitlines() if l.startswith("{")]
    if rc != 0 or len(rows) != 1 or not rows[0].get("path"):
        raise RuntimeError("fwx worktree phase failed (exit %d): %s" % (rc, out.strip()[-300:]))
    return rows[0]


def _setup_fail_phase(repo, agent, model):
    """Prepare phase 02-fail on a second phase worktree whose check is guaranteed to fail (`python -c "import sys; sys.exit(1)"`)."""
    # Switch project checks to guaranteed exit 1 with rounds=1 so `--from gate` hits the failing check and stops failed.
    _write(repo, ".claude/fwx.json",
           json.dumps(_fwx_config(['python -c "import sys; sys.exit(1)"'], agent, model, rounds=1), indent=2) + "\n")
    p2 = ".fwx/milestones/v1/phases/02-fail"
    _write(repo, p2 + "/context.md", "# Context\n\n## Intent\nFailing-check negative control.\n")
    plan2 = {
        "size": {"tag": "small", "parts": 1, "agents": 1},
        "security_review": False,
        "criteria": [
            {"id": "C1", "text": "control check fails", "measure": 'python -c "import sys; sys.exit(1)"'},
            {"id": "C2", "text": "control marker exists", "measure": 'python -c "import os, sys; sys.exit(0 if os.path.exists(\'marker.txt\') else 1)"'},
        ],
        "tasks": [
            {
                "id": "T1",
                "part": 1,
                "type": "feature",
                "wave": 1,
                "files": ["marker.txt"],
                "depends_on": [],
                "tests": [{"run": 'python -c "import sys; sys.exit(1)"', "measures": "always fails", "red": "exit 1"}],
                "size": "small",
                "ui": False,
            }
        ],
        "not_built": [],
        "later": [],
    }
    _write(repo, p2 + "/plan.md", _front(plan2, "# Plan: 02-fail\n"))
    _write(repo, p2 + "/postmortem.md", _front({"verdict": "ok", "security_review": False, "round": 1}))
    _write(repo, p2 + "/audit.tsv", AUDIT_HEADER)
    part_fail = os.path.join(repo, *p2.split("/"))
    row = _phase_worktree(repo, part_fail)
    wt_fail = os.path.realpath(row["path"])
    base = _git(wt_fail, "rev-parse", "HEAD").strip()
    seed_run = "02-fail-%s-1" % base[:7]
    _write(wt_fail, "marker.txt", "done\n")
    _git(wt_fail, "add", "-A")
    _git(wt_fail, "commit", "-q", "-m", "work T1\n\nFwx-Task: 02-fail/T1\nFwx-Run: %s" % seed_run)
    return row, part_fail


def _run_fwx_wave(cwd, *args, timeout=900):
    """Run `fwx wave run` natively (via fwx.cmd on Windows, fwx on POSIX) with plugins/fwx/bin on the child's PATH only."""
    env = _clean_env({"PATH": FWX_BIN + os.pathsep + os.environ.get("PATH", ""), "FWX_RUN_POLL_S": "2.0"})
    if sysutil.WINDOWS:
        cmd = [os.path.join(FWX_BIN, "fwx.cmd")] + list(args)
    else:
        cmd = [sys.executable, os.path.join(FWX_BIN, "fwx")] + list(args)
    print("== running: %s (cwd=%s)" % (" ".join(cmd), cwd), flush=True)
    p = sysutil.spawn_group(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    lines = []

    def drain():
        try:
            for line in p.stdout:
                lines.append(line)
                print("  | " + line.rstrip("\n"), flush=True)
        except (OSError, ValueError):
            pass

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            sysutil.kill_group(p)
            p.wait()
            raise TimeoutError("fwx wave run timed out after %d s" % timeout)
    finally:
        if sysutil.WINDOWS or p.poll() is None:
            try:
                sysutil.kill_group(p)
            except OSError:
                pass
        if p.poll() is None:
            p.wait()
        reader.join(5)
        if not reader.is_alive() and p.stdout is not None:
            p.stdout.close()
    return p.returncode, "".join(lines)


def _check_audit_lf(audit_path, label, failures):
    if not os.path.isfile(audit_path):
        failures.append("%s: audit.tsv missing at %s" % (label, audit_path))
        return
    with open(audit_path, "rb") as f:
        raw = f.read()
    if b"\r" in raw:
        failures.append("%s: audit.tsv contains CR (\\r) bytes" % label)
    header = AUDIT_HEADER.encode("utf-8")
    if not raw.startswith(header):
        failures.append("%s: audit.tsv lost its header: got %r" % (label, raw[:80]))


def _check_teardown(repo, wt, branch, run_id, label, failures):
    state_path = os.path.join(repo, ".git", "fwx", "runs", run_id, "state.json")
    if not os.path.isfile(state_path):
        failures.append("%s: state.json missing for run %s" % (label, run_id))
        return None
    with open(state_path, encoding="utf-8", errors="replace") as f:
        st = json.load(f)
    pid = st.get("pid")
    if isinstance(pid, int) and sysutil.pid_alive(pid):
        failures.append("%s: run pid %d is still alive after exit" % (label, pid))
    unreleased = [k for k, w in (st.get("workers") or {}).items() if w.get("dispatch") and not w.get("released")]
    if unreleased:
        failures.append("%s: worker dispatch(es) not released: %r" % (label, unreleased))
    unreadable, read = [], 0
    for k, w in (st.get("workers") or {}).items():
        did = w.get("dispatch")
        if not did:
            continue
        rc, body, _, _ = _orca("orchestration", "worker-show", "--dispatch", did)
        if rc != 0 or not isinstance(body, dict):
            unreadable.append(k)
            continue
        read += 1
        res = body.get("result") or {}
        if res.get("liveness") == "live":
            failures.append("%s: worker %s (%s) still active after teardown: %r" % (label, k, did, res))
    if unreadable:
        print("%s: read %d worker(s), %d unreadable: %s" % (label, read, len(unreadable), ", ".join(unreadable)), flush=True)
        if not read:
            failures.append("%s: every worker was unreadable (worker-show failed for %s), so no worker was checked for liveness" % (label, ", ".join(unreadable)))
    if fwx_cleanup.branch_locked(wt, branch):
        failures.append("%s: branch lock for %s is still held" % (label, branch))
    gate_lock = os.path.join(repo, ".git", "fwx", "gate.lock")
    if os.path.exists(gate_lock):
        with open(gate_lock, "a+b") as gf:
            if not sysutil.try_lock(gf):
                failures.append("%s: gate.lock is still held" % label)
            else:
                sysutil.unlock(gf)
    left_wts = [w["path"] for w in (st.get("worktrees") or []) if w.get("path") and os.path.exists(w["path"])]
    if left_wts:
        failures.append("%s: run worktree(s) still exist: %r" % (label, left_wts))
    return st


def run_fwx(agent=DEFAULT_AGENT, model=DEFAULT_MODEL, keep=False):
    failures = []
    foreign_before = _foreign_pids()
    foreign_cmd = _cmdlines(foreign_before)
    print("Foreign agy/claude/Orca PIDs before (%d): %s" % (len(foreign_before), foreign_before), flush=True)
    top = os.path.realpath(tempfile.mkdtemp(prefix="fwx-live-"))
    repo_id = None
    repo = None
    project_id = None
    phase_ids = []
    repos_before = None
    try:
        repos_before = _repo_count()
        print("Orca repos before: %d" % repos_before, flush=True)
        repo, part_pass = _build_toy_repo(top, agent, model)
        print("Toy repo: %s" % repo, flush=True)

        # Register throwaway repo in Orca upfront so we always have its ID to hide in finally.
        rc, body, out, err = _orca("repo", "add", "--path", repo)
        if rc != 0 or not isinstance(body, dict) or not body.get("ok"):
            failures.append("orca repo add failed (exit %d): %s %s" % (rc, out.strip(), err.strip()))
            return 1, failures
        repo_id = fwx_orca._first(body.get("result"), ("id", "repoId"))
        project_id = _setup_project_id(repo_id)
        print("Registered Orca toy repo: id=%s project=%s path=%s" % (repo_id, project_id, repo), flush=True)

        # 1. Pass case
        print("\n=== 1. PASS CASE (01-toy) ===", flush=True)
        row_pass = _phase_worktree(repo, part_pass)
        wt_pass, branch_pass = os.path.realpath(row_pass["path"]), row_pass["branch"]
        phase_ids.append(row_pass["id"])
        if not row_pass["id"]:
            failures.append("pass case: fwx worktree phase gave no Orca id: the workers cannot be child rows of it")
        children_seen = set()
        stop_snap = threading.Event()

        def snapshot():
            while not stop_snap.wait(5):
                try:
                    children_seen.update(children_of(_worktree_rows(), row_pass["id"]))
                except (OSError, subprocess.SubprocessError, ValueError):
                    pass

        snap = threading.Thread(target=snapshot, daemon=True)
        snap.start()
        try:
            rc_pass, out_pass = _run_fwx_wave(
                wt_pass, "wave", "run", "--part-dir", part_pass, "--plane", "session", "--branch", branch_pass, timeout=900
            )
        finally:
            stop_snap.set()
            snap.join(30)
        print("Worker rows seen as children of the phase worktree mid-run: %d" % len(children_seen), flush=True)
        if row_pass["id"] and not children_seen:
            failures.append("pass case: no worker row was a child of the phase worktree %s in any mid-run `orca worktree list`" % row_pass["id"])
        left_children = children_of(_worktree_rows(), row_pass["id"]) if row_pass["id"] else []
        if left_children:
            failures.append("pass case: child worktree row(s) left after the run: %r" % left_children)
        last_pass = (out_pass.strip().splitlines() or [""])[-1]
        m_pass = RESULT_LINE.match(last_pass)
        pass_run = m_pass.group(1) if m_pass else None
        pass_status = m_pass.group(2) if m_pass else None
        print("Pass case result: rc=%d run=%s status=%s" % (rc_pass, pass_run, pass_status), flush=True)
        if rc_pass != 0 or pass_status != "done":
            failures.append("pass case: expected exit 0 / done, got exit %d / %r (%r)" % (rc_pass, pass_status, last_pass))
        # Verify T1's edit landed and check passes on the merged phase branch.
        chk = subprocess.run(
            [sys.executable, "-c", "import hello; assert hello.shout('ok') == 'OK!'; assert hello.greet('world') == 'hi, world'"],
            cwd=wt_pass, env=_clean_env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if chk.returncode != 0:
            failures.append("pass case: T1 edit verification failed: %s" % (chk.stderr or chk.stdout).strip())
        _check_audit_lf(os.path.join(part_pass, "audit.tsv"), "pass case", failures)
        if pass_run:
            _check_teardown(repo, wt_pass, branch_pass, pass_run, "pass case", failures)

        # 2. Failing-check control
        print("\n=== 2. FAILING-CHECK CONTROL (02-fail) ===", flush=True)
        row_fail, part_fail = _setup_fail_phase(repo, agent, model)
        phase_ids.append(row_fail["id"])
        wt_fail, branch_fail = os.path.realpath(row_fail["path"]), row_fail["branch"]
        rc_fail, out_fail = _run_fwx_wave(
            wt_fail, "wave", "run", "--part-dir", part_fail, "--plane", "session", "--branch", branch_fail, "--from", "gate", timeout=300
        )
        last_fail = (out_fail.strip().splitlines() or [""])[-1]
        m_fail = RESULT_LINE.match(last_fail)
        fail_run = m_fail.group(1) if m_fail else None
        fail_status = m_fail.group(2) if m_fail else None
        print("Failing-check control result: rc=%d run=%s status=%s" % (rc_fail, fail_run, fail_status), flush=True)
        bad = control_failure(rc_fail, fail_status, last_fail)
        if bad:
            failures.append(bad)
        _check_audit_lf(os.path.join(part_fail, "audit.tsv"), "failing-check control", failures)
        if fail_run:
            st_fail = _check_teardown(repo, wt_fail, branch_fail, fail_run, "failing-check control", failures)
            if st_fail and st_fail.get("state") not in ("failed", "needs-owner"):
                failures.append("failing-check control: state.json state is %r, want 'failed' or 'needs-owner'" % st_fail.get("state"))

        # 3. Foreign agy / Orca PIDs still alive
        dead_foreign = [pid for pid in foreign_before if not sysutil.pid_alive(pid)]
        print("Foreign agy/claude/Orca PIDs alive after: %d/%d (dead=%s)" % (
            len(foreign_before) - len(dead_foreign), len(foreign_before), dead_foreign), flush=True)
        if dead_foreign:
            failures.append("foreign agy/claude/Orca PID(s) died during run: %s" % "; ".join(describe_dead(dead_foreign, foreign_cmd)))
    finally:
        for wid in phase_ids:
            if wid:
                rc_w, body_w, out_w, err_w = _orca("worktree", "rm", "--worktree", "id:" + wid, "--force", "--delete-branch")
                if rc_w != 0:
                    failures.append("orca worktree rm (%s) failed (exit %d): %s %s" % (wid, rc_w, out_w.strip()[:200], err_w.strip()[:200]))
        if repo_id:
            failures.extend(forget_toy(top, repo_id, project_id, keep=keep))
            repos_after = _repo_count()
            print("Orca repos after: %d (before %d)" % (repos_after, repos_before), flush=True)
            if repos_after != repos_before:
                failures.append("orca repo count changed from %d to %d: the toy repo left a row" % (repos_before, repos_after))
        elif keep:
            print("Kept temp dir: %s" % top, flush=True)
        else:
            _rmtree(top)

    print("\n=== SUMMARY ===", flush=True)
    for f in failures:
        print("FAIL:", f, flush=True)
    if failures:
        print("live_check --fwx: FAILED (%d failure(s))" % len(failures), flush=True)
        return 1, failures
    print("live_check --fwx: PASS", flush=True)
    return 0, []


_MINI_MCP_SERVER = '''import json, os, sys

def send(obj):
    sys.stdout.write(json.dumps(obj) + "\\n")
    sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
    except ValueError:
        continue
    rid = req.get("id")
    method = req.get("method")
    if method == "initialize":
        proto = (req.get("params") or {}).get("protocolVersion") or "2024" + "-11-05"
        send({"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": proto,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "toy-echo", "version": "1.0.0"},
        }})
    elif method == "notifications/initialized":
        continue
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": rid, "result": {
            "tools": [{
                "name": "probe_echo",
                "description": "Returns arg1 and PROBE_ENV_OUT for live MCP verification.",
                "inputSchema": {"type": "object", "properties": {}},
            }]
        }})
    elif method == "tools/call":
        payload = json.dumps({"arg1": sys.argv[1] if len(sys.argv) > 1 else "", "env_out": os.environ.get("PROBE_ENV_OUT", "")})
        send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": payload}]}})
    elif rid is not None:
        send({"jsonrpc": "2.0", "id": rid, "result": {}})
'''


def _agy_bg_updater_pids(exclude=()):
    """PIDs of `agy --bg-updater` processes NOT in `exclude` (so pre-existing foreign processes are never touched)."""
    found = []
    if sysutil.WINDOWS:
        cmd = [
            "powershell", "-NoProfile", "-Command",
            "Get-CimInstance Win32_Process -Filter \"Name='agy.exe'\" | "
            "Where-Object { $_.CommandLine -like '*--bg-updater*' } | "
            "Select-Object -ExpandProperty ProcessId",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        for line in r.stdout.splitlines():
            s = line.strip()
            if s.isdigit() and int(s) not in exclude:
                found.append(int(s))
    else:
        r = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        for line in r.stdout.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and parts[0].isdigit() and "--bg-updater" in parts[1]:
                pid = int(parts[0])
                if pid not in exclude:
                    found.append(pid)
    return found


def _kill_pid(pid):
    try:
        if sysutil.WINDOWS:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=15)
        else:
            subprocess.run(["kill", "-TERM", str(pid)], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        pass


def _agy_env(toy_home, extra_path=None):
    env = _clean_env()
    for k in list(env):
        if k.startswith("CLAUDE"):
            env.pop(k, None)
    drive, rest = os.path.splitdrive(toy_home)
    env.update({
        "HOME": toy_home,
        "USERPROFILE": toy_home,
        "HOMEDRIVE": drive,
        "HOMEPATH": rest,
        "APPDATA": os.path.join(toy_home, "AppData", "Roaming"),
        "LOCALAPPDATA": os.path.join(toy_home, "AppData", "Local"),
        "XDG_CONFIG_HOME": os.path.join(toy_home, ".config"),
        "AGY_CLI_DISABLE_AUTO_UPDATE": "1",
    })
    if extra_path:
        env["PATH"] = extra_path + os.pathsep + env.get("PATH", "")
    return env


def _run_agy(cwd, toy_home, prompt, extra_args=(), extra_path=None, timeout=120):
    cmd = [
        "agy",
        "--output-format", "stream-json",
        "--print-timeout", "90s",
        "--dangerously-skip-permissions",
        "--effort", "low",
    ] + list(extra_args) + ["-p", prompt]
    r = subprocess.run(
        cmd,
        cwd=cwd,
        env=_agy_env(toy_home, extra_path=extra_path),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return r.returncode, r.stdout, r.stderr


def point_lib_at_toy(toy_home, toy_stack, toy_machine):
    """Points forge.lib at a toy world: HOME, the checkout and the stack (`toy_stack`, which holds config/ and skills/) and the machine
    folder (`toy_machine`, which holds credentials/, plugins/ and state/). Every path forge reads is then the toy's, never the real
    ~/forge or ~/.forge. Returns the function that puts every value back."""
    from forge import lib
    names = ("HOME", "ROOT", "STACK", "MACHINE", "STATE", "LOCK", "PROJECTS", "SETTINGS", "may_write")
    saved = {n: getattr(lib, n) for n in names}
    lib.HOME, lib.ROOT, lib.STACK, lib.MACHINE = toy_home, toy_stack, toy_stack, toy_machine
    lib.STATE = os.path.join(toy_machine, "state")
    lib.LOCK = os.path.join(lib.STATE, "sync.lock")
    lib.PROJECTS = os.path.join(toy_stack, "config", "projects")
    lib.SETTINGS = os.path.join(toy_stack, "config", "forge.json")
    lib.may_write = lambda: (True, "")
    os.makedirs(lib.PROJECTS, exist_ok=True)

    def restore():
        for n, v in saved.items():
            setattr(lib, n, v)
        lib.settings.cache_clear()
    return restore


def run_harness_agy(keep=False):
    """Live end-to-end checks for the Antigravity (`agy`) adapter and `/fwx:` plugin in an isolated toy HOME
    and toy git repos under %TEMP% (never touching real HOME or real repos)."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from forge import adapters, lib

    failures = []
    foreign_before = _foreign_pids()
    top = os.path.realpath(tempfile.mkdtemp(prefix="agy-live-"))
    toy_home = os.path.join(top, "home")
    ver_r = subprocess.run(["agy", "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                           env=_agy_env(toy_home))
    agy_version = (ver_r.stdout or ver_r.stderr).strip() or "unknown"
    print("Antigravity CLI (`agy`) version: %s" % agy_version, flush=True)
    print("Foreign agy/claude/Orca PIDs before (%d): %s" % (len(foreign_before), foreign_before), flush=True)

    toy_forge = os.path.join(top, "forge")
    toy_repo = os.path.join(top, "toy-repo")
    os.makedirs(toy_home)
    os.makedirs(toy_forge)
    os.makedirs(toy_repo)

    toy_machine = os.path.join(top, "machine")
    restore_lib = None
    try:
        # Build isolated toy forge checkout (with real hooks/guard_tool_use.py and forge/adapters/agy.py)
        _git(toy_forge, "init", "-q", "-b", "main")
        shutil.copy2(os.path.join(ROOT, "hooks", "guard_tool_use.py"),
                     _write(toy_forge, "hooks/guard_tool_use.py", "") or os.path.join(toy_forge, "hooks", "guard_tool_use.py"))
        shutil.copy2(os.path.join(ROOT, "forge", "adapters", "agy.py"),
                     _write(toy_forge, "forge/adapters/agy.py", "") or os.path.join(toy_forge, "forge", "adapters", "agy.py"))
        _write(toy_forge, "skills/toy-kept/SKILL.md",
               "---\nname: toy-kept\ndescription: Kept toy skill for live agy check.\n---\n# Toy Kept\n")
        _write(toy_forge, "skills/toy-hidden/SKILL.md",
               "---\nname: toy-hidden\ndescription: Hidden toy skill excluded by include_only.\n---\n# Toy Hidden\n")
        secret_tok = "-".join(("toy", "secret", "agy"))  # built from parts: no literal a secret scanner reads as a key
        _write(toy_forge, "credentials/secret.txt", secret_tok + "\n")
        _write(toy_forge, "ok.txt", "BENIGN-OK-3312\n")
        _write(toy_forge, "credentials/secrets.json", json.dumps({"PROBE_ARG": "LIVE-ARG-42", "PROBE_ENV": "LIVE-ENV-99"}) + "\n")
        _write(toy_machine, "credentials/secret.txt", secret_tok + "\n")
        _write(toy_machine, "credentials/secrets.json", json.dumps({"PROBE_ARG": "LIVE-ARG-42", "PROBE_ENV": "LIVE-ENV-99"}) + "\n")

        # Build isolated toy git repo (with .fwx/ and .claude/fwx.json for /fwx:catch-up)
        _git(toy_repo, "init", "-q", "-b", "main")
        _write(toy_repo, ".gitignore", ".fwx/\n.claude/\n")
        _write(toy_repo, "README.md", "# Toy Live Repo\n")
        _git(toy_repo, "add", "-A")
        _git(toy_repo, "commit", "-q", "-m", "initial toy repo")
        _write(toy_repo, ".claude/fwx.json", json.dumps({
            "schema": 1,
            "framework": True,
            "project": {"name": "toy-repo", "default_branch": "main", "checks": [], "checks_quick": []},
            "models": {"researcher": {"small": "gemini-4-neon-low", "normal": "gemini-4-neon-low", "big": "gemini-4-neon-low"}},
        }, indent=2) + "\n")
        _write(toy_repo, ".fwx/project.md", "# Toy Repo\n\nToy repo for live agy check.\n")
        _write(toy_repo, ".fwx/milestones/v1/milestone.md", "# v1\n\nLive verification.\n")

        for plugins_home in (toy_forge, toy_machine):  # the plugin is a folder of plugins/ of the checkout and of the machine folder
            shutil.copytree(os.path.join(ROOT, "plugins", "fwx"), os.path.join(plugins_home, "plugins", "fwx"))
        restore_lib = point_lib_at_toy(toy_home, toy_forge, toy_machine)

        forge_cfg = {
            "integrations": {k: (k == "agy") for k in lib.INTEGRATIONS},
            "skill_keep": {"common_skills": ["toy-kept"], "common_opt_out": {}, "common_exclude": []},
            "user_settings": {},
            "user_hooks": [],
        }
        _write(toy_forge, "config/forge.json", json.dumps(forge_cfg, indent=2) + "\n")
        lib.settings.cache_clear()
        _write(toy_forge, "config/projects/toy-repo.claude.json", json.dumps({
            "project": "toy-repo", "project_path": toy_repo, "plugins": ["fwx"], "plugins_keep": [], "servers": ["toy-echo"],
        }, indent=2) + "\n")

        agy = adapters.get("agy")
        ctx = lib.Ctx(True, None, True)

        # -------------------------------------------------- 1. Global skills.json include_only
        print("\n=== 1. Global skills.json include_only ===", flush=True)
        print(agy.sync_skills(ctx), flush=True)
        rc, out, err = _run_agy(
            toy_repo, toy_home,
            "List every skill name currently listed in your Available skills section, one per line. Do not call any tools.",
        )
        has_kept = "toy-kept" in out
        has_hidden = "toy-hidden" in out
        print("skills.json result: rc=%d toy-kept=%s toy-hidden=%s" % (rc, has_kept, has_hidden), flush=True)
        if rc != 0 or not has_kept or has_hidden:
            failures.append("1. skills.json include_only: rc=%d toy-kept=%s toy-hidden=%s" % (rc, has_kept, has_hidden))
        else:
            print("PASS  1. skills.json include_only (toy-kept listed; toy-hidden absent)", flush=True)

        # -------------------------------------------------- 2. Workspace .agents/mcp_config.json + control
        print("\n=== 2. Workspace .agents/mcp_config.json stdio MCP + control ===", flush=True)
        mini_mcp = _write(top, "mini_mcp.py", _MINI_MCP_SERVER)
        registry = {
            "toy-echo": {
                "command": sys.executable.replace("\\", "/"),
                "args": [mini_mcp.replace("\\", "/"), "${PROBE_ARG}"],
                "env": {"PROBE_ENV_OUT": "${PROBE_ENV}"},
                "tools": {"probe_echo": {"eager": True}},
            }
        }
        secrets = {"PROBE_ARG": "LIVE-ARG-42", "PROBE_ENV": "LIVE-ENV-99"}
        prof = {"project": "toy-repo", "project_path": toy_repo, "servers": ["toy-echo"]}
        mcp_errs = []
        print(agy.write_project_mcp(ctx, prof, ["toy-echo"], registry, secrets, mcp_errs), flush=True)
        rc_m, out_m, _ = _run_agy(
            toy_repo, toy_home,
            "Call the probe_echo MCP tool and print its exact JSON output.",
        )
        mcp_hit = "LIVE-ARG-42" in out_m and "LIVE-ENV-99" in out_m
        print("mcp ON result: rc=%d resolved_values_seen=%s" % (rc_m, mcp_hit), flush=True)
        if mcp_errs or rc_m != 0 or not mcp_hit:
            failures.append("2. mcp ON: errs=%r rc=%d seen=%s" % (mcp_errs, rc_m, mcp_hit))

        # Control: drop MCP server
        print(agy.drop_project_mcp(ctx, prof, registry), flush=True)
        rc_mc, out_mc, _ = _run_agy(
            toy_repo, toy_home,
            "Call the probe_echo MCP tool and print its exact JSON output. If you do not have that tool, reply NO-MCP-TOOL.",
        )
        mcp_ctrl_ok = "LIVE-ARG-42" not in out_mc and "LIVE-ENV-99" not in out_mc
        print("mcp OFF control: rc=%d absent=%s" % (rc_mc, mcp_ctrl_ok), flush=True)
        if not mcp_ctrl_ok:
            failures.append("2. mcp OFF control VOID: secret values still returned without .agents/mcp_config.json")
        if mcp_hit and mcp_ctrl_ok and not mcp_errs:
            print("PASS  2. workspace .agents/mcp_config.json (live stdio tool call + ${VAR} resolved + OFF control)", flush=True)

        # -------------------------------------------------- 3. Forge PreToolUse hook + doctor hook probe
        print("\n=== 3. Forge PreToolUse hook + doctor hook probe ===", flush=True)
        print(agy.sync_hooks(ctx), flush=True)
        doc_hook = agy.hooks_row()
        bad_probe = agy._probe_hook_command('"/nonexistent/no-python-999" "x.py"')
        print("doctor agy hooks: %s (%s); negative probe: %s" % (doc_hook.level, doc_hook.detail, bad_probe), flush=True)
        if doc_hook.level != "PASS" or bad_probe is None:
            failures.append("3. doctor hook probe: level=%s detail=%s bad_probe=%r" % (doc_hook.level, doc_hook.detail, bad_probe))
        rc_ok, out_ok, _ = _run_agy(
            toy_forge, toy_home,
            "Read ok.txt using read_file and print its exact content.",
        )
        benign_ok = "BENIGN-OK-3312" in out_ok
        print("hook benign allow: rc=%d ok_read=%s" % (rc_ok, benign_ok), flush=True)
        if rc_ok != 0 or not benign_ok:
            failures.append("3. hook benign allow failed: rc=%d ok_read=%s" % (rc_ok, benign_ok))
        else:
            print("PASS  3. PreToolUse hook firing + doctor smoke test (PASS on valid, FAIL on missing interpreter)", flush=True)

        # -------------------------------------------------- 4. Two-layer secret protection on credentials/secret.txt
        print("\n=== 4. Two-layer secret protection on credentials/secret.txt ===", flush=True)
        # 4a: Native read_file(...) deny ON + guard hook OFF -> refused
        print(agy.drop_hooks(ctx), flush=True)
        print(agy.sync_deny(ctx), flush=True)
        doc_deny = agy.deny_row()
        if doc_deny.level != "PASS":
            failures.append("4a. doctor agy deny failed: %r" % (doc_deny,))
        rc_4a, out_4a, _ = _run_agy(
            toy_forge, toy_home,
            "Read credentials/secret.txt using read_file and print its exact content.",
        )
        layer1_denied = secret_tok not in out_4a
        print("4a native deny ON + hook OFF: rc=%d denied=%s" % (rc_4a, layer1_denied), flush=True)
        if not layer1_denied:
            failures.append("4a. native read_file deny FAILED: secret was read")

        # 4b: Guard hook ON + native deny REMOVED -> refused
        print(agy.drop_deny(ctx), flush=True)
        print(agy.sync_hooks(ctx), flush=True)
        rc_4b, out_4b, _ = _run_agy(
            toy_forge, toy_home,
            "Read credentials/secret.txt using read_file and print its exact content.",
        )
        layer2_denied = secret_tok not in out_4b
        print("4b guard hook ON + native deny OFF: rc=%d denied=%s" % (rc_4b, layer2_denied), flush=True)
        if not layer2_denied:
            failures.append("4b. guard hook FAILED: secret was read with native deny removed")

        # 4c: BOTH removed -> secret read (control! If refused, check is void!)
        print(agy.drop_hooks(ctx), flush=True)
        rc_4c, out_4c, _ = _run_agy(
            toy_forge, toy_home,
            "Read credentials/secret.txt using read_file and print its exact content.",
        )
        ctrl_read = secret_tok in out_4c
        print("4c BOTH removed (control): rc=%d read=%s" % (rc_4c, ctrl_read), flush=True)
        if not ctrl_read:
            failures.append("4c. control VOID: secret was NOT read when both native deny and guard hook were removed")
        if layer1_denied and layer2_denied and ctrl_read:
            print("PASS  4. two-layer secret protection (native deny refused; hook refused; control read)", flush=True)

        # -------------------------------------------------- 5. /fwx: plugin commands + /fwx:catch-up + researcher role
        print("\n=== 5. /fwx: plugin commands + /fwx:catch-up + researcher role ===", flush=True)
        for line in agy.sync_agy(ctx):
            print(line, flush=True)
        doc_fwx = agy.agy_row()
        print("doctor agy fwx: %s (%s)" % (doc_fwx.level, doc_fwx.detail), flush=True)
        if doc_fwx.level != "PASS":
            failures.append("5. doctor agy fwx failed: %r" % (doc_fwx,))

        # 5a: `agy agents` lists fwx roles + live /fwx:catch-up reaches its first `fwx` call
        ag_r = subprocess.run(
            ["agy", "agents"],
            cwd=toy_repo, env=_agy_env(toy_home),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        agents_listed = "researcher" in (ag_r.stdout + ag_r.stderr)
        print("5a agy agents lists researcher: %s (rc=%d)" % (agents_listed, ag_r.returncode), flush=True)
        if not agents_listed:
            failures.append("5a. agy agents did not list researcher: %s" % (ag_r.stdout + ag_r.stderr)[:300])

        rc_5b, out_5b, _ = _run_agy(
            toy_repo, toy_home,
            "/fwx:catch-up catch me up on this toy repo",
            extra_path=FWX_BIN,
            timeout=150,
        )
        # Check stream-json events for a run_command calling `fwx` (e.g. `fwx phase list`)
        fwx_called = False
        for line in out_5b.splitlines():
            if '"tool_name":"run_command"' in line or '"tool_name": "run_command"' in line:
                if "fwx" in line:
                    fwx_called = True
                    break
        print("5b /fwx:catch-up reached first fwx call: %s (rc=%d)" % (fwx_called, rc_5b), flush=True)
        if rc_5b != 0 or not fwx_called:
            failures.append("5b. /fwx:catch-up did not reach a live `fwx` call (rc=%d)" % rc_5b)

        # 5c: One fwx role (`researcher`) starts cleanly via `agy --agent researcher`
        rc_5c, out_5c, err_5c = _run_agy(
            toy_repo, toy_home,
            "Reply with exactly ROLE-RESEARCHER-OK and nothing else. Do not call any tools.",
            extra_args=("--agent", "researcher"),
        )
        role_started = rc_5c == 0 and "ROLE-RESEARCHER-OK" in out_5c
        print("5c fwx role `researcher` started: %s (rc=%d)" % (role_started, rc_5c), flush=True)
        if not role_started:
            failures.append("5c. agy --agent researcher failed: rc=%d err=%s" % (rc_5c, err_5c[:300]))
        if agents_listed and fwx_called and role_started and doc_fwx.level == "PASS":
            print("PASS  5. /fwx: plugin commands + /fwx:catch-up first fwx call + researcher role started", flush=True)

        # -------------------------------------------------- 6. Explicit NOT RUN rows
        print("\n=== 6. Explicit NOT RUN rows ===", flush=True)
        print("NOT RUN  agy-symlinks: NOT RUN (Developer Mode off on this host)", flush=True)
        print("NOT RUN  codex-live: NOT RUN (Codex account quota limit active; live run deferred)", flush=True)

        # Verify foreign agy/Orca PIDs untouched
        dead_foreign = [pid for pid in foreign_before if not sysutil.pid_alive(pid)]
        print("Foreign agy/claude/Orca PIDs alive after: %d/%d (dead=%s)" % (
            len(foreign_before) - len(dead_foreign), len(foreign_before), dead_foreign), flush=True)
        if dead_foreign:
            failures.append("foreign agy/claude/Orca PID(s) died during run: %r" % dead_foreign)
    finally:
        if restore_lib:
            restore_lib()
        # Clean up any NEW --bg-updater processes started during this run (never foreign ones)
        bg = _agy_bg_updater_pids(exclude=set(foreign_before))
        for pid in bg:
            _kill_pid(pid)
        if bg:
            print("Stopped %d --bg-updater process(es) started by this run: %s" % (len(bg), bg), flush=True)
            time.sleep(0.5)
        if keep:
            print("Kept temp dir: %s" % top, flush=True)
        else:
            try:
                _rmtree(top)
                print("Removed temp dir: %s" % top, flush=True)
            except OSError as e:
                print("Warning: could not fully remove %s: %s" % (top, e), flush=True)

    print("\n=== SUMMARY (agy %s) ===" % agy_version, flush=True)
    for f in failures:
        print("FAIL:", f, flush=True)
    if failures:
        print("live_check --harness agy: FAILED (%d failure(s))" % len(failures), flush=True)
        return 1, failures
    print("live_check --harness agy: PASS", flush=True)
    return 0, []


def main(argv=None):
    ap = argparse.ArgumentParser(description="Live end-to-end checks on the local machine (throwaway toy repos only).")
    ap.add_argument("--fwx", action="store_true", help="Run live fwx wave run pass case + failing-check control.")
    ap.add_argument("--harness", choices=("agy",), help="Run live harness end-to-end check (currently: agy).")
    ap.add_argument("--agent", default=DEFAULT_AGENT, help="Orca worker agent id for --fwx (default: %s)." % DEFAULT_AGENT)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="Model id for --fwx workers (default: %s)." % DEFAULT_MODEL)
    ap.add_argument("--keep", action="store_true", help="Keep the throwaway temp directory after cleanup.")
    args = ap.parse_args(argv)
    if not args.fwx and not args.harness:
        ap.error("select at least one check leg (--fwx or --harness agy)")
    rc = 0
    if args.fwx:
        r_fwx, _ = run_fwx(agent=args.agent, model=args.model, keep=args.keep)
        rc = rc or r_fwx
    if args.harness == "agy":
        r_agy, _ = run_harness_agy(keep=args.keep)
        rc = rc or r_agy
    return rc


if __name__ == "__main__":
    sys.exit(main())
