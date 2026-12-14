#!/usr/bin/env python3
"""`fwx wave run --orchestrator` moves itself into an Orca terminal of its own (lib/fwx/execute/relaunch.py, lib/fwx/commands/wave.py `do_run`).

The run is relaunched in a new terminal of the checkout it runs from before anything is prepared, so that the owner watches the base checks and every
progress line scroll there; the process the chat started waits for the relaunched one and ends with its line and its exit code. The fake `orca` here
runs the command a `terminal create --command` is given through the real shell (PowerShell on Windows, sh elsewhere) in the background with
ORCA_TERMINAL_HANDLE set, as Orca types it into the terminal's shell, and `terminal show` says the terminal is live (or closed, when asked to). The parts
run here are refused before any worker (a part folder that does not exist, a run that does not exist), which is enough to see the line and the code
pass back: nothing here reads the real HOME, the real Orca or a real project.

Seen red before the relaunch existed (python tests/test_wave_run_terminal.py on Windows; paths cut to `...`):
  FAIL: relaunch: the line comes back on stdout: got '', want "fwx wave new: ...\\it's a $x part is not a folder"
  FAIL: relaunch: one `terminal create` in the checkout, titled after the part, with the command: got [], want 1 call
  FAIL: off (the relaunched run): it writes its code and line to the result file: got "unreadable: [Errno 2] No such file or directory: '...\\result.json'", want {'code': 2, ...}
  FAIL: closed terminal: exit 3: got 2, want 3
  FAIL: closed terminal: stderr names the run to resume: got ['fwx wave run: --resume run-x: no such run (`fwx wave list`)'], want ["fwx wave run: the run's terminal was closed ..."]
  FAIL: create fails: stderr names it: got "fwx: no .claude/fwx.json at ...; using defaults\\nfwx wave new: ... is not a folder\\n"
  FAIL: reporter: relaunch.py exists: cannot import name 'relaunch' from 'fwx.execute' (...)
"""
import io
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
from fwx import sysutil  # noqa: E402

S = helpers.Suite()
FWX = os.path.join(ROOT, "bin", "fwx")
ORCH = "orca_session_id:123e4567-e89b-12d3-a456-426614174000"
WINDOWS = os.name == "nt"
CLOSED = "fwx wave run: the run's terminal was closed before the run ended: see `fwx wave list`; resume with `fwx wave run --resume %s`"
CREATE_FAILED = "fwx wave run: could not open the run's terminal in Orca: "

FAKE = r'''
import json, os, subprocess, sys
d = os.environ["FAKE_ORCA_DIR"]
argv = sys.argv[1:]
with open(os.path.join(d, "calls.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": argv}) + "\n")
try:
    with open(os.path.join(d, "behave.json"), encoding="utf-8") as f:
        behave = json.load(f)
except OSError:
    behave = {}


def flag(name):
    return argv[argv.index(name) + 1] if name in argv else None


def say(result=None, error=None):
    print(json.dumps({"ok": error is None, "result": result, "error": error}))
    sys.exit(0 if error is None else 1)


def term_file(h):
    return os.path.join(d, h + ".json")


if argv[:2] == ["terminal", "create"]:
    if behave.get("create_fail"):
        say(error={"code": "runtime_unavailable", "message": "the fake Orca refuses"})
    h = "term_%d" % (len([x for x in os.listdir(d) if x.startswith("term_") and x.endswith(".json")]) + 1)
    where = (flag("--worktree") or "")[len("path:"):]
    info = {"title": flag("--title"), "worktree": flag("--worktree"), "shell": flag("--shell"), "command": flag("--command"),
            "closed": bool(behave.get("closed")), "pid": None}
    if info["command"] is not None and not info["closed"]:
        shell = ["powershell", "-NoProfile", "-NonInteractive", "-Command", info["command"]] if os.name == "nt" else ["sh", "-c", info["command"]]
        with open(os.path.join(d, h + ".log"), "w", encoding="utf-8") as log:
            p = subprocess.Popen(shell, cwd=where, env=dict(os.environ, ORCA_TERMINAL_HANDLE=h), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        info["pid"] = p.pid
    with open(term_file(h), "w", encoding="utf-8") as f:
        json.dump(info, f)
    say({"terminal": {"handle": h, "title": info["title"], "worktreePath": where}})
if argv[:2] == ["terminal", "show"]:
    h = flag("--terminal") or ""
    if not os.path.exists(term_file(h)):
        say(error={"code": "terminal_not_found", "message": "no live terminal %s" % h})
    with open(term_file(h), encoding="utf-8") as f:
        info = json.load(f)
    say({"terminal": dict({"handle": h, "connected": not info["closed"]}, **({"exitCause": "closed"} if info["closed"] else {}))})
say(error={"code": "unknown_command", "message": "the fake orca does not play %r" % argv})
'''


class World:
    """A toy repository (the phase worktree the run is started from) and a fake orca on a PATH of its own."""

    def __init__(self, behave=None):
        self.dir = helpers.mkdtemp("fwx-wrt-")
        self.repo = os.path.join(self.dir, "repo")
        os.makedirs(self.repo)
        helpers.git(self.repo, "init", "-q")
        helpers.git(self.repo, "commit", "-q", "--allow-empty", "-m", "base")
        self.fake = os.path.join(self.dir, "orca")
        os.makedirs(self.fake)
        self.bin = os.path.join(self.dir, "bin")
        helpers.stub(self.bin, "orca", FAKE)
        with open(os.path.join(self.fake, "behave.json"), "w", encoding="utf-8") as f:
            json.dump(behave or {}, f)
        self.part = os.path.join(self.dir, "it's a $x part")  # a space, a single quote and a `$`: the quoting of the typed command must keep it whole

    def env(self, **extra):
        e = helpers.clean_env(PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_ORCA_DIR=self.fake, FWX_TERMINAL_POLL_S="0.2",
                              FWX_ORCA_DISCOVER_S="0", PYTHONIOENCODING="utf-8", **extra)
        for k in ("ORCA_TERMINAL_HANDLE", "FWX_WAVE_RUN_RESULT"):  # a suite run inside a real Orca terminal, or a relaunched run, must not pass them on
            if k not in extra:
                e.pop(k, None)
        return e

    def run(self, *flags, **env):
        argv = [sys.executable, FWX, "wave", "run"] + list(flags)
        return subprocess.run(argv, cwd=self.repo, env=self.env(**env), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)

    def new_run(self, *flags, **env):
        return self.run("--part-dir", self.part, "--plane", "session", "--branch", "master", *flags, **env)

    def calls(self):
        try:
            with open(os.path.join(self.fake, "calls.jsonl"), encoding="utf-8") as f:
                return [json.loads(x)["argv"] for x in f if x.strip()]
        except OSError:
            return []

    def creates(self):
        return [a for a in self.calls() if a[:2] == ["terminal", "create"]]

    def terminal(self, h):
        with open(os.path.join(self.fake, h + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def log(self, h):
        try:
            with open(os.path.join(self.fake, h + ".log"), encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def stop(self):
        """End every command a fake terminal still runs, so that no relaunched run outlives the test."""
        for name in os.listdir(self.fake):
            if name.startswith("term_") and name.endswith(".json"):
                pid = self.terminal(name[:-5]).get("pid")
                if pid and sysutil.pid_alive(pid):
                    try:
                        if WINDOWS:
                            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=30)
                        else:
                            os.kill(pid, 9)
                    except (OSError, subprocess.TimeoutExpired):
                        pass


def flag(argv, name):
    return argv[argv.index(name) + 1] if name in argv else None


def same_path(a, b):
    return os.path.normcase(os.path.realpath(a or "")) == os.path.normcase(os.path.realpath(b or ""))


def result_path(command):
    """The result file the typed command names (FWX_WAVE_RUN_RESULT), whichever shell's syntax it is in."""
    if not command:
        return None
    for start in ("$env:FWX_WAVE_RUN_RESULT='", "FWX_WAVE_RUN_RESULT="):
        i = command.find(start)
        if i >= 0:
            rest = command[i + len(start):]
            if start.startswith("$env"):
                return rest[:rest.find("';")].replace("''", "'")
            rest = rest.lstrip("'")
            return rest[:min(x for x in (rest.find("'"), rest.find(" ")) if x >= 0)]
    return None


def case_relaunch(w):
    """(a) and (b): the run moves into a new terminal of its checkout, the line and the code come back, and an argument with a space, a quote and a `$`
    reaches the relaunched run whole."""
    r = w.new_run("--orchestrator", ORCH)
    want = "fwx wave new: %s is not a folder" % w.part
    S.eq("relaunch: the line comes back on stdout", r.stdout.strip(), want)
    S.eq("relaunch: the run's exit code comes back", r.returncode, 2)
    made = w.creates()
    S.ok("relaunch: one `terminal create` in the checkout, titled after the part, with the command", len(made) == 1 and same_path(flag(made[0], "--worktree")[len("path:"):], w.repo)
         and flag(made[0], "--title") == "fwx run it's a $x part" and bool(flag(made[0], "--command")), "got %r, want 1 call" % made)
    if not made:
        return
    S.eq("relaunch: PowerShell is asked for on Windows only", flag(made[0], "--shell"), "powershell.exe" if WINDOWS else None)
    S.ok("relaunch: the relaunched run ran in the terminal and wrote its reason there", want in w.log("term_1"), "log %r" % w.log("term_1")[-400:])
    shows = [a for a in w.calls() if a[:2] == ["terminal", "show"] and flag(a, "--terminal") == "term_1"]
    S.ok("relaunch: the relaunched run saw ORCA_TERMINAL_HANDLE and asked Orca about its own terminal -> %d shows" % len(shows), len(shows) >= 1)
    res = result_path(flag(made[0], "--command"))
    S.ok("relaunch: the result file is named in the command and removed once read -> %r" % res, bool(res) and not os.path.exists(res))

    w2 = World()
    try:
        r = w2.run("--resume", "run-x", "--orchestrator", ORCH)
        S.eq("relaunch (resume): the line and the code come back", (r.stdout.strip(), r.returncode), ("fwx wave run: --resume run-x: no such run (`fwx wave list`)", 2))
        S.eq("relaunch (resume): the terminal is titled after the run", [flag(a, "--title") for a in w2.creates()], ["fwx run run-x"])
    finally:
        w2.stop()


def case_off(w):
    """(c): no `--orchestrator`, a live Orca terminal of its own, or the mark of a relaunched run: the run stays in its process, as before."""
    r = w.new_run()
    S.ok("off (no --orchestrator): refused in process, on stderr", r.returncode == 2 and "is not a folder" in r.stderr and not r.stdout.strip(), "got %r %r" % (r.stdout, r.stderr))
    S.eq("off (no --orchestrator): no terminal made", w.creates(), [])
    os.makedirs(w.fake, exist_ok=True)
    with open(os.path.join(w.fake, "term_9.json"), "w", encoding="utf-8") as f:
        json.dump({"title": "chat", "worktree": "path:" + w.repo, "closed": False, "pid": None}, f)
    r = w.new_run("--orchestrator", ORCH, ORCA_TERMINAL_HANDLE="term_9")
    S.ok("off (inside a live Orca terminal): in process", r.returncode == 2 and "is not a folder" in r.stderr and not w.creates(), "got %r %r %r" % (r.stdout, r.stderr, w.creates()))
    res = os.path.join(w.dir, "result.json")
    r = w.new_run("--orchestrator", ORCH, FWX_WAVE_RUN_RESULT=res)
    S.ok("off (the relaunched run): in process", r.returncode == 2 and "is not a folder" in r.stderr and not w.creates(), "got %r %r %r" % (r.stdout, r.stderr, w.creates()))
    try:
        with open(res, encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError) as e:
        got = "unreadable: %s" % e
    S.eq("off (the relaunched run): it writes its code and line to the result file", got, {"code": 2, "line": "fwx wave new: %s is not a folder" % w.part})


def case_closed(w):
    """(d): the terminal is closed before the relaunched run wrote its result: exit 3, naming the run to resume."""
    r = w.run("--resume", "run-x", "--orchestrator", ORCH)
    S.eq("closed terminal: exit 3", r.returncode, 3)
    S.eq("closed terminal: stderr names the run to resume", r.stderr.strip().splitlines()[-1:], [CLOSED % "run-x"])
    r = w.new_run("--orchestrator", ORCH)
    S.eq("closed terminal (a new run, none recorded yet): exit 3, no run to name", (r.returncode, r.stderr.strip().splitlines()[-1:]), (3, [CLOSED % "<run>"]))
    runs = os.path.join(w.repo, ".git", "fwx", "runs")
    for name, branch, started in (("run-old", "master", time.time() - 3600), ("run-other", "other", time.time() + 600), ("run-new", "master", time.time() + 600)):
        os.makedirs(os.path.join(runs, name))
        with open(os.path.join(runs, name, "state.json"), "w", encoding="utf-8") as f:
            json.dump({"run": name, "branch": branch, "state": "active", "started": started}, f)
    r = w.new_run("--orchestrator", ORCH)
    S.eq("closed terminal (a new run): the run the terminal held, on the branch, started since", (r.returncode, r.stderr.strip().splitlines()[-1:]), (3, [CLOSED % "run-new"]))


def case_create_fails(w):
    """(e): Orca is there and cannot open the terminal: exit 2 naming it; the run never falls back to running in the chat's process."""
    r = w.new_run("--orchestrator", ORCH)
    S.eq("create fails: exit 2", r.returncode, 2)
    S.ok("create fails: stderr names it", r.stderr.startswith(CREATE_FAILED) and "runtime_unavailable" in r.stderr and "is not a folder" not in r.stderr, "got %r" % r.stderr)


def case_reporter():
    """What the relaunched run writes for its parent: the result line on stdout for a run that reached its end, else the first line of its last
    message on stderr (a red base prints its JSON on stdout and its reason on stderr), and an exit 1 naming an error that escaped."""
    try:
        from fwx.execute import relaunch
    except ImportError as e:
        S.ok("reporter: relaunch.py exists", False, str(e))
        return
    d = helpers.mkdtemp("fwx-wrt-rep-")
    res = os.path.join(d, "result.json")

    def read():
        with open(res, encoding="utf-8") as f:
            return json.load(f)

    def needs_owner(argv):
        print("base check passed at 0123abcd", flush=True)
        print("run r-1 needs-owner: a question is open", flush=True)
        return 3

    def red(argv):
        print(json.dumps({"verdict": "needs-owner"}))
        sys.stderr.write("fwx wave new: the base is red\nshown\nrounds 1/3\n")
        return 1

    def boom(argv):
        raise RuntimeError("boom")

    old, streams = os.environ.get("FWX_WAVE_RUN_RESULT"), (sys.stdout, sys.stderr)
    os.environ["FWX_WAVE_RUN_RESULT"] = res
    sys.stdout, sys.stderr = io.StringIO(), io.StringIO()  # what the stand-ins print is not this test's output
    try:
        S.eq("reporter: needs-owner passes its code", relaunch.reporting(needs_owner)([]), 3)
        S.eq("reporter: needs-owner writes the result line", read(), {"code": 3, "line": "run r-1 needs-owner: a question is open"})
        S.eq("reporter: a red base passes 1", relaunch.reporting(red)([]), 1)
        S.eq("reporter: a red base writes its reason, not its JSON", read(), {"code": 1, "line": "fwx wave new: the base is red"})
        try:
            relaunch.reporting(boom)([])
            S.ok("reporter: an escaped error is raised again", False)
        except RuntimeError:
            S.ok("reporter: an escaped error is raised again", True)
        S.eq("reporter: an escaped error is exit 1 naming it", read(), {"code": 1, "line": "fwx wave run: RuntimeError: boom"})
    finally:
        sys.stdout, sys.stderr = streams
        if old is None:
            os.environ.pop("FWX_WAVE_RUN_RESULT", None)
        else:
            os.environ["FWX_WAVE_RUN_RESULT"] = old


if __name__ == "__main__":
    worlds = []
    try:
        for case, behave in ((case_relaunch, None), (case_off, None), (case_closed, {"closed": True}), (case_create_fails, {"create_fail": True})):
            w = World(behave)
            worlds.append(w)
            began = time.monotonic()
            case(w)
            S.ok("%s ended in time -> %.0f s" % (case.__name__, time.monotonic() - began), time.monotonic() - began < 240)
        case_reporter()
    finally:
        for w in worlds:
            w.stop()
    S.done()
