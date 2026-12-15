#!/usr/bin/env python3
"""`fwx wave run --orchestrator` moves itself into an Orca terminal of its own (lib/fwx/execute/relaunch.py, lib/fwx/commands/wave.py `do_run`).

The run is relaunched in a new terminal of the checkout it runs from before anything is prepared, so that the owner watches the base checks and every
progress line scroll there; the process the chat started waits for the relaunched one and ends with its line and its exit code. The fake `orca` here
runs the command a `terminal create --command` is given through the real shell (PowerShell on Windows, sh elsewhere) in the background, as Orca types it
into the terminal's shell: with Orca's environment, not the chat's (no FWX_* variable, no CLAUDE_CONFIG_DIR), ORCA_TERMINAL_HANDLE set and
FAKE_ORCA_CALLER=terminal, and a PATH with no orca on it. `terminal show` says the terminal is live, closed, detached or unreadable,
as the case asks. The parts run here are refused before any worker (a part folder that does not exist, a run on another branch), which is enough to see
the line and the code pass back: nothing here reads the real HOME, the real Orca or a real project.

Seen red before the relaunch existed (python tests/test_wave_run_terminal.py on Windows; paths cut to `...`):
  FAIL: relaunch: the line comes back on stdout: got '', want "fwx wave new: ...\\it's a $x part is not a folder"
  FAIL: relaunch: one `terminal create` in the checkout, titled after the part, with the command: got [], want 1 call
  FAIL: off (the relaunched run): it writes its code and line to the result file: got "unreadable: [Errno 2] No such file or directory: '...\\result.json'", want {'code': 2, ...}
  FAIL: closed terminal: exit 3: got 2, want 3
  FAIL: create fails: stderr names it: got "fwx: no .claude/fwx.json at ...; using defaults\\nfwx wave new: ... is not a folder\\n"
  FAIL: reporter: relaunch.py exists: cannot import name 'relaunch' from 'fwx.execute' (...)

The review round (PR 415), seen red on the first version of the relaunch (0b1ccd70: its relaunch.py, orca.py and wave.py under this test), first lines:
  FAIL: relaunch: the line comes back on stdout: got 'fwx wave new: orca is not on PATH: ...' (the terminal's environment lost the chat's PATH)
  FAIL: relaunch: the typed command carries no argument of the run (they go through launch.json): Set-Location -LiteralPath '...'; ...
  FAIL: relaunch: launch.json holds the run's arguments and folder: got (None, False), want ([...], True)
  FAIL: refusals: --resume of a run that does not exist: in process, no terminal: got 2 '' [['terminal', 'create', ...]]
  FAIL: refusals: a live run holds the branch: in process, no terminal: got True 2 '' [['terminal', 'create', ...]]
  FAIL: closed terminal: the line is on stdout too: got '', want "fwx wave run: the run's terminal was closed or its process ended ..."
  FAIL: closed terminal (a new run, none recorded yet): exit 3, start it again: got (3, ''), want (3, "... start it again with the same command")
  FAIL: no result: the typed command writes the exit of a run that never reached do_run: got (None, 'TIMEOUT')
  FAIL: never started: exit 2 naming the terminal: got (None, 'TIMEOUT')
  FAIL: dead pid: exit 3: got None, want 3
  FAIL: detached: a terminal that never showed live is not taken for closed: got (3, ''), want (2, "fwx wave new: ... is not a folder")
  FAIL: unreadable: an Orca that does not answer is not a closed terminal: got (2, 'fwx wave new: orca is not on PATH: ...'), ...
  FAIL: reporter: a SystemExit with a message writes it: got 'fwx wave run: exit 1', want 'fwx wave run: gone'
  FAIL: leak: the relaunched run's environment has no FWX_WAVE_RUN_RESULT -> True
  FAIL: leak: a `fwx wave run` the relaunched run starts leaves the result file alone: got (2, True)
  FAIL: launch: argv, folder and settings come from launch.json: got (['ignored'], False, None), want (['--part-dir', "it's x"], True, 'yes')
  FAIL: launch: the start marker names the relaunched run's pid: got None, want {'pid': ...}
`off (no orca on PATH)` held on that version too; its control is `wanted` without the PATH check, which makes it fail:
  FAIL: off (no orca on PATH): in process, no terminal asked for: got 2 '' "fwx wave run: could not open the run's terminal in Orca: orca terminal create: [Errno 2] program not found on PATH: 'orca'\n"

The last round (PR 415, on 82620e87), seen red there:
  FAIL: detach while live: the run's line and code come back: got (3, "fwx wave run: the run's terminal was closed or its process ended ..."), want (2, "fwx wave new: ... is not a folder")
  FAIL: create fails: the line is on stdout too: got ''
  FAIL: launch: launch.json (it may hold a token) is removed as soon as it is read: got True, want False
  FAIL: gave up: a run whose folder the waiting process removed runs nothing and says so, exit 2: got 0 [[]] "fwx wave run: cannot write ...started.json ..."
The PowerShell session check held there; its control is the typed command without its `Remove-Item Env:FWX_WAVE_RUN_RESULT`:
  FAIL: relaunch: the owner's PowerShell session keeps no FWX_WAVE_RUN_RESULT and gets its PYTHONIOENCODING back: got '[...\\result.json|owner]', want '[|owner]'
"""
import io
import json
import os
import re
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
ENDED = "fwx wave run: the run's terminal was closed or its process ended before the run ended: see `fwx wave list`; "
RESUME = ENDED + "resume with `fwx wave run --resume %s`"
AGAIN = ENDED + "no run was recorded yet: start it again with the same command"
CREATE_FAILED = "fwx wave run: could not open the run's terminal in Orca: "

FAKE = r'''
import json, os, re, shlex, subprocess, sys
d = os.environ["FAKE_ORCA_DIR"]
argv = sys.argv[1:]
with open(os.path.join(d, "calls.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": argv, "caller": os.environ.get("FAKE_ORCA_CALLER"), "probe": os.environ.get("FWX_PROBE")}) + "\n")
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


def folder_of(command):
    """The run's temp folder, as the typed command names it."""
    m = re.search(r"\$env:FWX_WAVE_RUN_RESULT=('(?:[^']|'')*')", command)
    if m:
        return os.path.dirname(m.group(1)[1:-1].replace("''", "'"))
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    for w in words:
        if w.startswith("FWX_WAVE_RUN_RESULT="):
            return os.path.dirname(w.split("=", 1)[1])
        if w.endswith("run.sh"):
            return os.path.dirname(w)
    return None


if argv[:2] == ["terminal", "create"]:
    if behave.get("create_fail"):
        say(error={"code": "runtime_unavailable", "message": "the fake Orca refuses"})
    h = "term_%d" % (len([x for x in os.listdir(d) if x.startswith("term_") and x.endswith(".json")]) + 1)
    where = (flag("--worktree") or "")[len("path:"):]
    cmd = flag("--command")
    info = {"title": flag("--title"), "worktree": flag("--worktree"), "shell": flag("--shell"), "command": cmd,
            "closed": bool(behave.get("closed")), "pid": None, "folder": folder_of(cmd) if cmd else None}
    if cmd is not None and not info["closed"]:
        if behave.get("dead_marker"):  # the run started and died without a word: its start marker names a pid that is gone
            with open(os.path.join(info["folder"], "started.json"), "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid()}, f)
        elif not behave.get("no_run"):  # Orca's environment, not the chat's: what the run needs of the chat's (its PATH to orca too) comes through launch.json
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith("FWX_") and k.upper() not in ("CLAUDE_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN", "PATH")}
            env["PATH"] = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep)
                                          if p and not any(os.path.exists(os.path.join(p, "orca" + x)) for x in ("", ".exe", ".cmd")))
            env.update(ORCA_TERMINAL_HANDLE=h, FAKE_ORCA_CALLER="terminal", **behave.get("env", {}))
            try:  # kept for the test: the run's folder is removed when it ends
                with open(os.path.join(info["folder"], "launch.json"), encoding="utf-8") as f, open(os.path.join(d, h + ".launch.json"), "w", encoding="utf-8") as g:
                    g.write(f.read())
            except (OSError, TypeError):
                pass
            if behave.get("session_probe") and os.name == "nt":  # what the owner's session holds once the typed command is done
                env["PYTHONIOENCODING"] = "owner"
                cmd += "; Set-Content -LiteralPath '%s' -Value ('[' + $env:FWX_WAVE_RUN_RESULT + '|' + $env:PYTHONIOENCODING + ']')" % os.path.join(d, h + ".session").replace("'", "''")
            shell = ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd] if os.name == "nt" else ["sh", "-c", cmd]
            with open(os.path.join(d, h + ".log"), "w", encoding="utf-8") as log:
                p = subprocess.Popen(shell, cwd=where, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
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
    if behave.get("show") == "error":
        say(error={"code": "runtime_unavailable", "message": "Orca is restarting"})
    if behave.get("show") == "detach_after_start" and info.get("folder") and os.path.exists(os.path.join(info["folder"], "started.json")):
        say({"terminal": {"handle": h, "connected": False}})  # live until the run started, then a pane let it go (an Orca reload)
    if behave.get("show") == "detached":  # made in the background, no pane has adopted it yet
        say({"terminal": {"handle": h, "connected": False}})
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
        self.part = os.path.join(self.dir, "it's a $x part")  # a space, a single quote and a `$`: it must reach the relaunched run whole

    def env(self, **extra):
        e = helpers.clean_env(**dict({"PATH": self.bin + os.pathsep + os.environ["PATH"], "FAKE_ORCA_DIR": self.fake, "FWX_TERMINAL_POLL_S": "0.2",
                                      "FWX_ORCA_DISCOVER_S": "0", "PYTHONIOENCODING": "utf-8", "FWX_PROBE": "forwarded"}, **extra))
        for k in ("ORCA_TERMINAL_HANDLE", "FWX_WAVE_RUN_RESULT"):  # a suite run inside a real Orca terminal, or a relaunched run, must not pass them on
            if k not in extra:
                e.pop(k, None)
        return e

    def run(self, *flags, timeout=60, verb="run", **env):
        """The command's result; a run still waiting after `timeout` seconds is killed and comes back with returncode None and stdout TIMEOUT."""
        argv = [sys.executable, FWX, "wave", verb] + list(flags)
        try:
            return subprocess.run(argv, cwd=self.repo, env=self.env(**env), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(argv, None, "TIMEOUT", "TIMEOUT")

    def new_run(self, *flags, **env):
        return self.run("--part-dir", self.part, "--plane", "session", "--branch", "master", *flags, **env)

    def phase(self):
        """A phase folder holding a plan of one task on README.md: its close is a low parcel, which needs no review and no GitHub."""
        folder = os.path.join(self.repo, "01-alpha")
        if os.path.exists(folder):
            return folder
        helpers.git(self.repo, "checkout", "-q", "-b", "phase")  # a parcel is never low by default: the phase branch changes README.md
        helpers.write(self.repo, "README.md", "x\n")
        helpers.git(self.repo, "add", "README.md")
        helpers.git(self.repo, "commit", "-q", "-m", "docs")
        helpers.write(folder, "plan.md", "---\n%s\n---\n\nbody\n" % json.dumps({"tasks": [{
            "id": "T1", "part": 1, "type": "feature", "wave": 1, "files": ["README.md"], "depends_on": [],
            "tests": [{"run": "python3 t.py", "measures": "m", "red": "r"}], "size": "small", "ui": False}],
            "size": {"tag": "small", "parts": 1, "agents": 2}, "criteria": [{"id": "C1", "text": "it works", "measure": "m1"}, {"id": "C2", "text": "it is tested", "measure": "m2"}], "not_built": [], "later": []}))
        return folder

    def close(self, *flags, **env):
        return self.run("--phase", self.phase(), *flags, verb="close", **env)

    def records(self):
        try:
            with open(os.path.join(self.fake, "calls.jsonl"), encoding="utf-8") as f:
                return [json.loads(x) for x in f if x.strip()]
        except OSError:
            return []

    def creates(self):
        return [c["argv"] for c in self.records() if c["argv"][:2] == ["terminal", "create"]]

    def terminal(self, h):
        with open(os.path.join(self.fake, h + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def log(self, h):
        try:
            with open(os.path.join(self.fake, h + ".log"), encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def slow_git(self):
        """A folder holding a `git` that waits 1.5 s and then runs the real one."""
        real = sysutil.find_program("git")
        d = os.path.join(self.dir, "slowgit")
        helpers.stub(d, "git", "import subprocess, sys, time\ntime.sleep(1.5)\nsys.exit(subprocess.call([%r] + sys.argv[1:]))\n" % real)
        return d

    def plant(self, name, branch, state="active", started=None, pid=None):
        """A run's state.json in the toy's fwx folder."""
        folder = os.path.join(self.repo, ".git", "fwx", "runs", name)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "state.json"), "w", encoding="utf-8") as f:
            json.dump({"run": name, "branch": branch, "state": state, "started": time.time() if started is None else started, "pid": pid, "args": {"plane": "session"}}, f)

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


def last(text):
    lines = [x for x in (text or "").strip().splitlines() if x.strip()]
    return lines[-1] if lines else ""


def case_relaunch(w):
    """(a) and (b): the run moves into a new terminal of its checkout, the line and the code come back, an argument with a space, a quote and a `$`
    reaches the relaunched run whole without being quoted into the command, and the relaunched run has the chat's FWX_* settings."""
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
    command = flag(made[0], "--command")
    S.ok("relaunch: the typed command carries no argument of the run (they go through launch.json)", "part" not in command and "orca_session_id" not in command, command)
    S.ok("relaunch: the relaunched run ran in the terminal and wrote its reason there", want in w.log("term_1"), "log %r" % w.log("term_1")[-400:])
    try:
        with open(os.path.join(w.fake, "term_1.launch.json"), encoding="utf-8") as f:
            launch = json.load(f)
    except (OSError, ValueError) as e:
        launch = {"unreadable": str(e)}
    env = launch.get("env") or {}
    S.eq("relaunch: launch.json holds the run's arguments and folder", (launch.get("argv"), same_path(launch.get("cwd"), w.repo)),
         (["--part-dir", w.part, "--plane", "session", "--branch", "master", "--orchestrator", ORCH], True))
    S.ok("relaunch: launch.json forwards the chat's FWX_* settings and PATH, and nothing else -> %r" % sorted(env),
         env.get("FWX_PROBE") == "forwarded" and env.get("FWX_TERMINAL_POLL_S") == "0.2" and "PATH" in {k.upper() for k in env}
         and all(k.upper().startswith("FWX_") or k.upper() in ("PATH", "CLAUDE_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN") for k in env) and "FWX_WAVE_RUN_RESULT" not in env)
    if WINDOWS:  # run.sh on POSIX is a process of its own: it leaves nothing in the owner's session to check
        session, deadline = None, time.monotonic() + 30
        while session is None and time.monotonic() < deadline:
            try:
                with open(os.path.join(w.fake, "term_1.session"), encoding="utf-8-sig") as f:
                    session = f.read().strip()
            except OSError:
                time.sleep(0.2)
        S.eq("relaunch: the owner's PowerShell session keeps no FWX_WAVE_RUN_RESULT and gets its PYTHONIOENCODING back", session, "[|owner]")
    folder = w.terminal("term_1").get("folder")
    S.ok("relaunch: the run's temp folder is named in the command and removed once read -> %r" % folder, bool(folder) and not os.path.exists(folder))

    w2 = World()
    try:
        w2.plant("run-r1", "other")
        r = w2.run("--resume", "run-r1", "--orchestrator", ORCH)
        # the terminal's PATH has no orca: the relaunched run passes `need_orca` only with the chat's PATH, which launch.json brings
        S.ok("relaunch (resume): the line and the code come back", r.returncode == 2 and r.stdout.strip().startswith("fwx wave run: run run-r1 works on other and the checkout"),
             "got %r %r" % (r.returncode, r.stdout))
        S.eq("relaunch (resume): the terminal is titled after the run", [flag(a, "--title") for a in w2.creates()], ["fwx run run-r1"])
    finally:
        w2.stop()


def case_close(w):
    """The close moves into a terminal of its own like a run: one `terminal create` titled after the phase, `'wave' 'close'` typed, its arguments and the
    chat's CLAUDE_CODE_SESSION_ID in launch.json, the close's last line (`close <phase> done: ...`) and its code back; a live run on the branch is refused
    at once with no terminal."""
    w.phase()
    r = w.close("--orchestrator", ORCH, CLAUDE_CODE_SESSION_ID="chat-session-1")
    made = w.creates()
    S.ok("close relaunch: one terminal create titled fwx close <phase>", len(made) == 1 and flag(made[0], "--title") == "fwx close 01-alpha"
         and same_path(flag(made[0], "--worktree")[len("path:"):], w.repo), "got %r, want 1 call" % made)
    S.eq("close relaunch: exit code", r.returncode, 0)
    S.ok("close relaunch: the last line is the close's, composed", re.fullmatch(r"close 01-alpha done: Parcel: low \[[^\]]*\]: .*; record: not owed.*; post: SKIP \(.*", last(r.stdout)) is not None,
         "got %r %r" % (last(r.stdout), r.stderr[-300:]))
    if not made:
        return
    if WINDOWS:  # on POSIX the verb is in run.sh, which is gone with the folder
        S.ok("close relaunch: the typed command runs wave close", "'wave' 'close'" in flag(made[0], "--command"), flag(made[0], "--command"))
    try:
        with open(os.path.join(w.fake, "term_1.launch.json"), encoding="utf-8") as f:
            launch = json.load(f)
    except (OSError, ValueError) as e:
        launch = {"unreadable": str(e)}
    S.eq("close relaunch: launch.json holds the close's arguments", launch.get("argv"), ["--phase", w.phase(), "--orchestrator", ORCH])
    S.eq("close relaunch: launch.json carries the chat's session id", (launch.get("env") or {}).get("CLAUDE_CODE_SESSION_ID"), "chat-session-1")

    before = len(w.creates())
    code = ("import json, os, sys, time\nsys.path.insert(0, %r)\nfrom fwx.execute import run\nlock = run.lock_branch(%r, 'phase')\n"
            "print('ready', flush=True)\ntime.sleep(60)\n") % (os.path.join(ROOT, "lib"), w.repo)
    holder = subprocess.Popen([sys.executable, "-c", code], cwd=w.repo, env=helpers.clean_env(), stdout=subprocess.PIPE, text=True)
    try:
        ready = holder.stdout.readline().strip() == "ready"
        w.plant("run-live", "phase", pid=holder.pid)
        r = w.close("--orchestrator", ORCH)
        S.ok("close refusals: a live run holds the branch: exit 2 at once, no terminal", ready and r.returncode == 2 and "run-live is already running" in r.stderr
             and len(w.creates()) == before, "got %r %r %r %r" % (ready, r.returncode, r.stderr[-300:], w.creates()[before:]))
    finally:
        holder.kill()
        holder.wait(timeout=30)


def case_close_closed(w):
    """The terminal of a close is closed before it wrote a result: exit 3, naming the run to resume and then the close again."""
    w.phase()
    w.plant("run-close", "phase", started=time.time() + 600)
    r = w.close("--orchestrator", ORCH)
    S.eq("close, closed terminal: exit 3", r.returncode, 3)
    S.ok("close, closed terminal: names the run to resume and the close again", "resume with `fwx wave run --resume run-close`" in last(r.stdout) and "`fwx wave close`" in last(r.stdout),
         "got %r" % last(r.stdout))


def case_off(w):
    """(c): no `--orchestrator`, a live Orca terminal of its own, the mark of a relaunched run, no `orca` on PATH, or a refusal that costs nothing to see:
    the run stays in its process, as before, and opens no terminal."""
    r = w.new_run()
    S.ok("off (no --orchestrator): refused in process, on stderr", r.returncode == 2 and "is not a folder" in r.stderr and not r.stdout.strip(), "got %r %r" % (r.stdout, r.stderr))
    S.eq("off (no --orchestrator): no terminal made", w.creates(), [])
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

    bare = os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if p and not sysutil.find_program("orca", path=p))
    S.ok("off (no orca): the PATH of the case has no orca", sysutil.find_program("orca", path=bare) is None)
    r = w.new_run("--orchestrator", ORCH, PATH=bare)
    S.ok("off (no orca on PATH): in process, no terminal asked for", r.returncode == 2 and CREATE_FAILED not in r.stderr and r.stderr.strip() and not r.stdout.strip(),
         "got %r %r %r" % (r.returncode, r.stdout, r.stderr))

    for label, plant, flags, says in (
            ("--resume of a run that does not exist", None, ("--resume", "run-x"), "no such run"),
            ("--resume of a run that ended", ("run-end", "master", "done"), ("--resume", "run-end"), "there is nothing to resume")):
        if plant:
            w.plant(*plant)
        before = len(w.creates())
        r = w.run(*flags, "--orchestrator", ORCH)
        S.ok("refusals: %s: in process, no terminal" % label, r.returncode == 2 and says in r.stderr and len(w.creates()) == before,
             "got %r %r %r" % (r.returncode, r.stderr[-300:], w.creates()[before:]))

    code = ("import json, os, sys, time\nsys.path.insert(0, %r)\nfrom fwx.execute import run\nlock = run.lock_branch(%r, 'master')\n"
            "folder = os.path.join(%r, '.git', 'fwx', 'runs', 'run-live')\nos.makedirs(folder, exist_ok=True)\n"
            "json.dump({'run': 'run-live', 'branch': 'master', 'state': 'active', 'pid': os.getpid(), 'started': time.time()}, open(os.path.join(folder, 'state.json'), 'w'))\n"
            "print('ready', flush=True)\ntime.sleep(60)\n") % (os.path.join(ROOT, "lib"), w.repo, w.repo)
    holder = subprocess.Popen([sys.executable, "-c", code], cwd=w.repo, env=helpers.clean_env(), stdout=subprocess.PIPE, text=True)
    try:
        ready = holder.stdout.readline().strip() == "ready"
        before = len(w.creates())
        r = w.new_run("--orchestrator", ORCH)
        S.ok("refusals: a live run holds the branch: in process, no terminal", ready and r.returncode == 2 and "run-live is already running" in r.stderr and len(w.creates()) == before,
             "got %r %r %r %r" % (ready, r.returncode, r.stderr[-300:], w.creates()[before:]))
    finally:
        holder.kill()
        holder.wait(timeout=30)


def case_closed(w):
    """(d): the terminal is closed before the relaunched run wrote its result: exit 3, on stdout and stderr, naming the run to resume."""
    w.plant("run-r1", "other")
    r = w.run("--resume", "run-r1", "--orchestrator", ORCH)
    S.eq("closed terminal: exit 3", r.returncode, 3)
    S.eq("closed terminal: stderr names the run to resume", last(r.stderr), RESUME % "run-r1")
    S.eq("closed terminal: the line is on stdout too", last(r.stdout), RESUME % "run-r1")
    r = w.new_run("--orchestrator", ORCH)
    S.eq("closed terminal (a new run, none recorded yet): exit 3, start it again", (r.returncode, last(r.stdout)), (3, AGAIN))
    for name, branch, started in (("run-old", "master", time.time() - 3600), ("run-other", "other", time.time() + 600), ("run-new", "master", time.time() + 600)):
        w.plant(name, branch, started=started)
    r = w.new_run("--orchestrator", ORCH)
    S.eq("closed terminal (a new run): the run the terminal held, on the branch, started since", (r.returncode, last(r.stdout)), (3, RESUME % "run-new"))


def case_create_fails(w):
    """(e): Orca is there and cannot open the terminal: exit 2 naming it; the run never falls back to running in the chat's process."""
    r = w.new_run("--orchestrator", ORCH)
    S.eq("create fails: exit 2", r.returncode, 2)
    S.ok("create fails: stderr names it", r.stderr.startswith(CREATE_FAILED) and "runtime_unavailable" in r.stderr and "is not a folder" not in r.stderr, "got %r" % r.stderr)
    S.ok("create fails: the line is on stdout too", last(r.stdout).startswith(CREATE_FAILED), "got %r" % r.stdout)


def case_no_result(w):
    """The typed command started a Python that never reached do_run (here: a PYTHONHOME that does not exist) while the terminal stays live: the command
    itself writes the exit, and the waiting process ends with it."""
    r = w.new_run("--orchestrator", ORCH)
    m = re.fullmatch(r"fwx wave run: the run exited (-?\d+) without a result", last(r.stdout))
    S.ok("no result: the typed command writes the exit of a run that never reached do_run", bool(m) and r.returncode == int(m.group(1)) and r.returncode != 0,
         "got %r" % ((r.returncode, last(r.stdout)),))


def case_never_started(w):
    """Nothing starts in the terminal (the command is never run) and it stays live: after FWX_TERMINAL_START_S the waiting process exits 2 naming the terminal."""
    began = time.monotonic()
    r = w.new_run("--orchestrator", ORCH, FWX_TERMINAL_START_S="1")
    S.ok("never started: exit 2 naming the terminal", r.returncode == 2 and last(r.stdout).startswith("fwx wave run: the run never started in its terminal `fwx run it's a $x part`"),
         "got %r" % ((r.returncode, last(r.stdout)),))
    S.ok("never started: within the bound -> %.0f s" % (time.monotonic() - began), time.monotonic() - began < 30)


def case_dead_pid(w):
    """The run started (its marker names its pid) and that process is gone with no result, the terminal still live: as a closed terminal."""
    r = w.new_run("--orchestrator", ORCH)
    S.eq("dead pid: exit 3", r.returncode, 3)
    S.eq("dead pid: the line", last(r.stdout), AGAIN)


def case_unsure(w, label, why):
    """A terminal Orca shows as not connected before a pane adopted it, or an Orca that does not answer `terminal show`, is never taken for a closed one:
    the run goes on and its line comes back."""
    r = w.new_run("--orchestrator", ORCH)
    S.eq("%s: %s" % (label, why), (r.returncode, last(r.stdout)), (2, "fwx wave new: %s is not a folder" % w.part))


def case_detach_live(w):
    """A pane lets the terminal go (Orca reloads) while the run is live: once the start marker names a pid, the pid decides, so the line and the code
    still come back. Every git call here takes a second and a half (a slow git first on the chat's PATH, which the relaunched run gets), so the run
    is live for several polls after its marker."""
    r = w.new_run("--orchestrator", ORCH, PATH=w.slow_git() + os.pathsep + w.bin + os.pathsep + os.environ["PATH"])
    S.eq("detach while live: the run's line and code come back", (r.returncode, last(r.stdout)), (2, "fwx wave new: %s is not a folder" % w.part))


def case_reporter():
    """What the relaunched run writes for its parent: the result line on stdout for a run that reached its end, else the first line of its last
    message on stderr (a red base prints its JSON on stdout and its reason on stderr), an exit 1 naming an error that escaped and the message of a
    SystemExit. It takes its argv, folder and the chat's settings from launch.json, marks its start with its pid, and hides FWX_WAVE_RUN_RESULT from
    everything it starts: a nested `fwx wave run` or do_run never writes the parent's result."""
    try:
        from fwx.execute import relaunch
    except ImportError as e:
        S.ok("reporter: relaunch.py exists", False, str(e))
        return
    d = helpers.mkdtemp("fwx-wrt-rep-")
    res = os.path.join(d, "result.json")
    repo = os.path.join(d, "repo")
    os.makedirs(repo)
    helpers.git(repo, "init", "-q")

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

    def bye(argv):
        sys.exit("fwx wave run: gone")

    seen = {}

    def nested(argv):
        seen["env"] = "FWX_WAVE_RUN_RESULT" in os.environ
        sub = subprocess.run([sys.executable, FWX, "wave", "run", "--part-dir", os.path.join(d, "missing"), "--plane", "session", "--branch", "master"],
                             cwd=repo, env=dict(os.environ), capture_output=True, text=True, timeout=60)
        seen["sub"] = (sub.returncode, os.path.exists(res))
        relaunch.reporting(lambda a: 2)([])
        seen["inner"] = os.path.exists(res)
        print("run r-2 done: nested", flush=True)
        return 0

    def launched(argv):
        seen["argv"], seen["cwd"], seen["probe"] = argv, os.getcwd(), os.environ.get("FWX_PROBE2")
        seen["launch_left"] = os.path.exists(os.path.join(d, "launch.json"))
        try:
            with open(os.path.join(d, "started.json"), encoding="utf-8") as f:
                seen["started"] = json.load(f)
        except (OSError, ValueError):
            seen["started"] = None
        print("run r-3 done: launched", flush=True)
        return 0

    old, streams, cwd = os.environ.get("FWX_WAVE_RUN_RESULT"), (sys.stdout, sys.stderr), os.getcwd()
    sys.stdout, sys.stderr = io.StringIO(), io.StringIO()  # what the stand-ins print is not this test's output
    try:
        for fn, code, line in ((needs_owner, 3, "run r-1 needs-owner: a question is open"), (red, 1, "fwx wave new: the base is red")):
            os.environ["FWX_WAVE_RUN_RESULT"] = res
            S.eq("reporter: %s passes its code" % fn.__name__, relaunch.reporting(fn)([]), code)
            S.eq("reporter: %s writes its line" % fn.__name__, read(), {"code": code, "line": line})
        os.environ["FWX_WAVE_RUN_RESULT"] = res
        try:
            relaunch.reporting(boom)([])
            S.ok("reporter: an escaped error is raised again", False)
        except RuntimeError:
            S.ok("reporter: an escaped error is raised again", True)
        S.eq("reporter: an escaped error is exit 1 naming it", read(), {"code": 1, "line": "fwx wave run: RuntimeError: boom"})
        os.environ["FWX_WAVE_RUN_RESULT"] = res
        try:
            relaunch.reporting(bye)([])
        except SystemExit:
            pass
        S.eq("reporter: a SystemExit with a message writes it", read().get("line"), "fwx wave run: gone")

        os.remove(res)
        os.environ["FWX_WAVE_RUN_RESULT"] = res
        relaunch.reporting(nested)([])
        S.ok("leak: the relaunched run's environment has no FWX_WAVE_RUN_RESULT -> %r" % seen.get("env"), seen.get("env") is False)
        S.ok("leak: a `fwx wave run` the relaunched run starts leaves the result file alone", seen.get("sub", (None, True))[1] is False, "got %r" % (seen.get("sub"),))
        S.ok("leak: a do_run inside the relaunched run leaves the result file alone", seen.get("inner") is False)
        S.eq("leak: the result is the relaunched run's own", read(), {"code": 0, "line": "run r-2 done: nested"})

        with open(os.path.join(d, "launch.json"), "w", encoding="utf-8") as f:
            json.dump({"argv": ["--part-dir", "it's x"], "cwd": repo, "env": {"FWX_PROBE2": "yes"}}, f)
        os.environ["FWX_WAVE_RUN_RESULT"] = res
        relaunch.reporting(launched)(["ignored"])
        S.eq("launch: argv, folder and settings come from launch.json", (seen.get("argv"), same_path(seen.get("cwd"), repo), seen.get("probe")), (["--part-dir", "it's x"], True, "yes"))
        S.eq("launch: the start marker names the relaunched run's pid", seen.get("started"), {"pid": os.getpid()})
        S.eq("launch: launch.json (it may hold a token) is removed as soon as it is read", seen.get("launch_left"), False)

        called = []
        sys.stderr = io.StringIO()
        os.environ["FWX_WAVE_RUN_RESULT"] = os.path.join(d, "gone", "result.json")
        code = relaunch.reporting(lambda a: called.append(a) or 0)([])
        said = sys.stderr.getvalue()
        S.ok("gave up: a run whose folder the waiting process removed runs nothing and says so, exit 2",
             code == 2 and not called and "the waiting process gave up" in said, "got %r %r %r" % (code, called, said))
    finally:
        sys.stdout, sys.stderr = streams
        os.chdir(cwd)
        os.environ.pop("FWX_PROBE2", None)
        if old is None:
            os.environ.pop("FWX_WAVE_RUN_RESULT", None)
        else:
            os.environ["FWX_WAVE_RUN_RESULT"] = old


if __name__ == "__main__":
    worlds = []
    try:
        for case, behave in ((case_relaunch, {"session_probe": True}), (case_detach_live, {"show": "detach_after_start"}), (case_close, None), (case_close_closed, {"closed": True}), (case_off, None), (case_closed, {"closed": True}), (case_create_fails, {"create_fail": True}),
                             (case_no_result, {"env": {"PYTHONHOME": os.path.join(os.sep, "no", "such", "python-home")}}),
                             (case_never_started, {"no_run": True}), (case_dead_pid, {"dead_marker": True}),
                             (lambda w: case_unsure(w, "detached", "a terminal that never showed live is not taken for closed"), {"show": "detached"}),
                             (lambda w: case_unsure(w, "unreadable", "an Orca that does not answer is not a closed terminal"), {"show": "error"})):
            w = World(behave)
            worlds.append(w)
            began = time.monotonic()
            case(w)
            S.ok("a case ended in time -> %.0f s" % (time.monotonic() - began), time.monotonic() - began < 300)
        case_reporter()
    finally:
        for w in worlds:
            w.stop()
    S.done()
