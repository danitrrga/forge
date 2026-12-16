"""`fwx wave run` and `fwx wave close` with an orchestrator move themselves into an Orca terminal of their own, where the owner watches them (commands/wave.py
`do_run` and `do_close`: `verb` below is `run` or `close`, which changes the typed `wave <verb>`, the terminal's title, the messages and the way back to the
run to resume; everything else is one path, so that a run and a close start and end alike).

The orchestrator chat starts the run as a background process, so whatever the run prints goes into a file only the chat reads, and the base checks
(execute/prepare.py, many minutes on a slow machine) run before anything shows in Orca. So, before it prepares anything, a run started with
`--orchestrator` from outside a live Orca terminal (`orca.own_terminal()` is None) with `orca` on PATH starts itself again in a new terminal of the
checkout it runs from, `fwx run <part folder or resumed run>` (`orca terminal create --command`: Orca types the command into the terminal's shell,
PowerShell on Windows, and sets ORCA_TERMINAL_HANDLE there, so `Run.sender` adopts that terminal and leaves it open with the run's last line). The
refusals that cost nothing to see (`--resume` of a run that does not exist or has ended, a live run on the branch) stay in the chat's process, so they
open no terminal.

The run's temp folder (`fwx-wave-run-*` in the temp dir) holds launch.json, private to the user: the run's arguments, its folder, and the settings of
the chat's process it must keep, since the terminal has Orca's environment (every FWX_* variable, CLAUDE_CONFIG_DIR, GH_TOKEN, GITHUB_TOKEN, PATH: only
variables the process already has). So the typed command names only the interpreter, bin/fwx and FWX_WAVE_RUN_RESULT, the folder's result.json, and
nothing of the run is quoted into a shell. On Windows it sets that variable for the one call and removes it after (the owner's session keeps nothing);
on POSIX it runs `sh <folder>/run.sh`, which works from any login shell. Either way, when the run ends with no result (an interpreter that never
reached `do_run`, a hard kill), the command writes `the run exited <code> without a result` itself.

In the relaunched run, `reporting` reads FWX_WAVE_RUN_RESULT once and takes it out of the environment (nothing it starts, nor a `do_run` inside it,
writes that file), marks its start with its pid (started.json), takes launch.json's arguments, folder and settings, and writes `{"code": N, "line": ...}`
to the result however `do_run` ends. The first process waits (every POLL_S; FWX_TERMINAL_POLL_S), prints the line on stdout, removes the folder and exits
with the code, so the chat's background command ends with the run's last line and exit code; the progress, stderr and a red base's JSON stay in the
terminal. Orca present and the terminal not made is exit 2 naming the error, never a run in the chat's process (with Orca there, fwx does not fall back
silently). No start marker within START_S (FWX_TERMINAL_START_S) is exit 2 naming the terminal, and a run that starts after that, its folder gone,
runs nothing. Two polls in a row with no result where the terminal is said closed, or the marked pid is gone (once the run marked its start, its pid
decides; before, a terminal no longer connected after a live answer counts), is exit 3 naming the run to resume; an Orca that does not answer is never
taken for a closed terminal. launch.json is removed as soon as the run read it. Imports the standard library, fwx.sysutil, fwx.util and execute.orca and run.
"""
import functools
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import time

from fwx import sysutil
from fwx.execute import orca
from fwx.util import env_seconds

RESULT = "FWX_WAVE_RUN_RESULT"
POLL_S, START_S = 2.0, 120.0
FWX = os.path.join(orca.PLUGIN, "bin", "fwx")
LINE = re.compile(r"(run|close) \S+ (done|failed|needs-owner): ")
FORWARDED = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN", "PATH")  # with every FWX_* but RESULT: what the run keeps of the chat's environment
ENDED = "fwx wave %s: the run's terminal was closed or its process ended before the %s ended: see `fwx wave list`; "
PS_QUOTES = "'‘’‚‛"  # PowerShell ends a single-quoted string at any of these: each is doubled inside one
_relaunched = False  # this process is the relaunched run: it never relaunches again


def wanted(orchestrator, top, got):
    """Whether this `wave run` moves into a terminal of its own: an orchestrator, `orca` on PATH, not already in a live Orca terminal, not the relaunched
    run, and none of the refusals `do_run` sees at once (`--resume` of no run or of an ended one, a live run on the branch). A close has no such flags
    (`got` empty: `do_close` refused a live run itself)."""
    if not orchestrator or _relaunched or os.environ.get(RESULT):
        return False
    try:
        sysutil.program("orca")
    except FileNotFoundError:
        return False
    from fwx.execute import run as run_mod
    branch = got.get("--branch")
    if "--resume" in got:
        saved = run_mod.load_state(top, got["--resume"]) if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", got["--resume"]) else None
        if not saved or saved.get("state") != "active":
            return False
        branch = saved.get("branch")
    if isinstance(branch, str) and run_mod.holder(top, branch):
        return False
    return orca.own_terminal() is None


def _ps(s):
    return "'" + "".join(c * 2 if c in PS_QUOTES else c for c in s) + "'"


def command(folder, verb="run"):
    """The line typed into the terminal's shell for the `wave <verb>` whose temp folder is `folder`."""
    res, tmp = os.path.join(folder, "result.json"), os.path.join(folder, "fallback.json")
    if os.name == "nt":
        return ("try { $fwxEnc=$env:PYTHONIOENCODING; $fwxRc=1; $env:%(var)s=%(res)s; $env:PYTHONIOENCODING='utf-8'; & %(exe)s %(fwx)s 'wave' %(verb)s; $fwxRc=$LASTEXITCODE } "
                "finally { Remove-Item Env:%(var)s -ErrorAction SilentlyContinue; $env:PYTHONIOENCODING=$fwxEnc; "
                "if ((Test-Path -LiteralPath %(dir)s) -and -not (Test-Path -LiteralPath %(res)s)) { "
                "Set-Content -LiteralPath %(tmp)s -Encoding Ascii -ErrorAction SilentlyContinue "
                "-Value ('{\"code\": ' + [int]$fwxRc + ', \"line\": \"fwx wave %(what)s: the %(what)s exited ' + [int]$fwxRc + ' without a result\"}'); "
                "Move-Item -LiteralPath %(tmp)s -Destination %(res)s -Force -ErrorAction SilentlyContinue } }") % {
                    "var": RESULT, "verb": _ps(verb), "what": verb, "res": _ps(res), "tmp": _ps(tmp), "dir": _ps(folder), "exe": _ps(sys.executable), "fwx": _ps(FWX)}
    q = shlex.quote
    script = ("env %s=%s PYTHONIOENCODING=utf-8 %s %s wave " + verb + "\nrc=$?\n"
              "if [ -d %s ] && [ ! -e %s ]; then\n"
              "  printf '{\"code\": %%d, \"line\": \"fwx wave " + verb + ": the " + verb + " exited %%d without a result\"}\\n' \"$rc\" \"$rc\" > %s 2>/dev/null && mv -f %s %s 2>/dev/null\n"
              "fi\n") % (RESULT, q(res), q(sys.executable), q(FWX), q(folder), q(res), q(tmp), q(tmp), q(res))
    with open(os.path.join(folder, "run.sh"), "w", encoding="utf-8", newline="\n") as f:
        f.write(script)
    return "sh %s" % q(os.path.join(folder, "run.sh"))


def _read(path):
    try:
        got = sysutil.read_json(path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        return {"code": 1, "line": "fwx wave run: the run's result %s cannot be read: %s" % (path, e)}
    if not isinstance(got, dict) or not isinstance(got.get("code"), int) or not isinstance(got.get("line"), str):
        return {"code": 1, "line": "fwx wave run: the run's result %s is not {code, line}: %s" % (path, json.dumps(got)[:200])}
    return got


def _pid(folder):
    try:
        pid = sysutil.read_json(os.path.join(folder, "started.json")).get("pid")
    except (OSError, ValueError, AttributeError):
        return None
    return pid if isinstance(pid, int) and not isinstance(pid, bool) else None


def _run_on(top, branch, since):
    """The newest active run on `branch` started since `since`: the one the closed terminal held."""
    from fwx.execute import run as run_mod
    found = [st for st in run_mod.all_states(top) if st.get("branch") == branch and st.get("state") == "active" and (st.get("started") or 0) >= since - 1]
    return found[-1].get("run") if found else None


def _say(line, code):
    """`line` on stderr and on stdout, whose last line is what the chat reads."""
    sys.stderr.write(line + "\n")
    print(line, flush=True)
    return code


def run_in_terminal(top, argv, got, verb="run", branch=None):
    """Start `wave <verb> argv` in a new Orca terminal of `top` and wait for it: (prints its line) its exit code; 2 when the terminal cannot be made or
    nothing starts in it, 3 when it was closed or the process ended before the run did. `got` is the parsed flags (the title, the run to resume);
    `branch` is the checkout's, for a close (a run's is in `got`)."""
    began = time.time()
    name = got.get("--resume") or os.path.basename(os.path.normpath(got["--part-dir"] if verb == "run" else got["--phase"]))
    title = "fwx %s %s" % (verb, name)
    branch = branch or got.get("--branch")
    folder = tempfile.mkdtemp(prefix="fwx-wave-run-")
    res = os.path.join(folder, "result.json")
    try:
        env = {k: v for k, v in os.environ.items() if (k.upper().startswith("FWX_") and k.upper() != RESULT) or k.upper() in FORWARDED}
        sysutil.write_private(os.path.join(folder, "launch.json"), json.dumps({"argv": list(argv), "cwd": os.getcwd(), "env": env}))
        try:
            handle = orca.terminal_create(top, title, command(folder, verb))
        except orca.OrcaError as e:
            return _say("fwx wave %s: could not open the %s's terminal in Orca: %s" % (verb, verb, e), 2)
        poll, start_s = env_seconds("FWX_TERMINAL_POLL_S", POLL_S), env_seconds("FWX_TERMINAL_START_S", START_S)
        waited, seen, gone, pid = time.monotonic(), False, 0, None
        while True:
            done = _read(res)
            if done is None:
                pid = pid or _pid(folder)
                state = orca.terminal_state(handle)
                seen = seen or state == "alive"
                # once the run marked its start, its pid decides (a pane that lets the terminal go on an Orca reload is no end); before, a detach after a live answer
                ended = state == "closed" or (not sysutil.pid_alive(pid) if pid is not None else seen and state == "detached")
                gone = gone + 1 if ended else 0
                done = _read(res)  # the run may have ended between the two reads
            if done is not None:
                print(done["line"], flush=True)
                return done["code"]
            if gone >= 2:  # two polls in a row, so that the command's own line about an exit without a result lands first
                run = got.get("--resume") or _run_on(top, branch, began)
                again = ", then run `fwx wave close` again" if verb == "close" else ""
                return _say(ENDED % (verb, verb) + ("resume with `fwx wave run --resume %s`%s" % (run, again) if run else "no run was recorded yet: start it again with the same command"), 3)
            if pid is None and time.monotonic() - waited > start_s and _pid(folder) is None:
                return _say("fwx wave %s: the %s never started in its terminal `%s` within %d s: see that terminal in Orca" % (verb, verb, title, start_s), 2)
            time.sleep(poll)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class _Tee:
    """A stream that keeps what was written to it (the tail, and the last write that was not blank) and passes everything on."""

    def __init__(self, stream):
        self.stream, self.text, self.last = stream, "", ""

    def write(self, s):
        if s.strip():
            self.last = s
        self.text = (self.text + s)[-8192:]
        return self.stream.write(s)

    def __getattr__(self, name):
        return getattr(self.stream, name)


def _line(code, out, err):
    """The run's line: its result line on stdout when it reached its end, else the first line of its last message on stderr."""
    lines = [x.strip() for x in out.text.splitlines() if x.strip()]
    if code in (0, 1, 3) and lines and LINE.match(lines[-1]):
        return lines[-1]
    first = [x.strip() for x in err.last.splitlines() if x.strip()]
    return first[0] if first else lines[-1] if lines else "fwx wave run: exit %s" % code


def _write(path, data):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f)
        sysutil.replace(tmp, path)
    except OSError as e:
        sys.stderr.write("fwx wave run: cannot write %s for the waiting process: %s\n" % (path, e))


def _launch(folder):
    """launch.json of the run's folder: (argv, cwd, env), or None when there is none (a test, or a run started by hand with the variable)."""
    try:
        with open(os.path.join(folder, "launch.json"), encoding="utf-8") as f:
            got = json.load(f)
    except FileNotFoundError:
        return None
    try:  # it may hold the chat's tokens: gone as soon as it is read, even if the waiting process is killed before its own cleanup
        os.remove(os.path.join(folder, "launch.json"))
    except OSError:
        pass
    if not isinstance(got, dict) or not isinstance(got.get("argv"), list) or not isinstance(got.get("cwd"), str) or not isinstance(got.get("env"), dict):
        raise ValueError("launch.json is not {argv, cwd, env}")
    return [str(a) for a in got["argv"]], got["cwd"], {str(k): str(v) for k, v in got["env"].items()}


def reporting(fn, verb="run"):
    """`fn` (`do_run`, or `do_close` with verb `close`) as it is; in the relaunched run (FWX_WAVE_RUN_RESULT set) it also takes launch.json and writes its code and line to that file,
    however it ends. The variable is taken out of the environment first: what the run starts must never write the parent's result."""
    @functools.wraps(fn)
    def wrapped(argv):
        global _relaunched
        path = os.environ.pop(RESULT, None)
        if not path:
            return fn(argv)
        _relaunched = True
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):  # the waiting process gave up (its start bound) and removed the folder: nobody waits for this run
            sys.stderr.write("fwx wave %s: the waiting process gave up and removed %s, so this %s does not start: start it again from the chat\n" % (verb, folder, verb))
            return 2
        _write(os.path.join(folder, "started.json"), {"pid": os.getpid()})
        out, err = _Tee(sys.stdout), _Tee(sys.stderr)
        sys.stdout, sys.stderr = out, err
        code, line = 1, None
        try:
            launch = _launch(folder)
            if launch:
                argv, cwd, env = launch
                os.chdir(cwd)
                os.environ.update(env)
            code = fn(argv)
            return code
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
            line = None if isinstance(e.code, int) or e.code is None else str(e.code)
            raise
        except BaseException as e:
            line = "fwx wave %s: %s: %s" % (verb, type(e).__name__, e)
            raise
        finally:
            sys.stdout, sys.stderr = out.stream, err.stream
            _write(path, {"code": code, "line": line or _line(code, out, err)})
    return wrapped
