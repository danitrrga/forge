"""`fwx wave run` with an orchestrator moves itself into an Orca terminal of its own, where the owner watches it (commands/wave.py `do_run`).

The orchestrator chat starts the run as a background process, so whatever the run prints goes into a file only the chat reads, and the base checks
(execute/prepare.py, many minutes on a slow machine) run before anything shows in Orca. So, before it prepares anything, a run started with
`--orchestrator` from outside a live Orca terminal (`orca.own_terminal()` is None) with `orca` on PATH starts itself again in a new terminal of the
checkout it runs from, `fwx run <part folder or resumed run>` (`orca terminal create --command`: Orca types the command into the terminal's shell,
PowerShell on Windows, and sets ORCA_TERMINAL_HANDLE there, so `Run.sender` adopts that terminal and leaves it open with the run's last line). The
relaunched run carries FWX_WAVE_RUN_RESULT, the path of a result file in a temp folder of its own: it never relaunches again, and `reporting` writes
`{"code": N, "line": ...}` there however `do_run` ends. The first process waits for that file (every POLL_S; FWX_TERMINAL_POLL_S), prints the line on stdout,
removes the folder and exits with the code, so the chat's background command ends as it did when the run was its own.

Orca present and the terminal not made is exit 2 naming the error, never a run in the chat's process (with Orca there, fwx does not fall back
silently). The terminal seen closed on two polls in a row with no result yet is exit 3 naming the run to resume. Imports the standard library,
fwx.sysutil, fwx.util and execute.orca and run.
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
POLL_S = 2.0
FWX = os.path.join(orca.PLUGIN, "bin", "fwx")
LINE = re.compile(r"run \S+ (done|failed|needs-owner): ")
CLOSED = "fwx wave run: the run's terminal was closed before the run ended: see `fwx wave list`; resume with `fwx wave run --resume %s`\n"
PS_QUOTES = "'\u2018\u2019\u201a\u201b"  # PowerShell ends a single-quoted string at any of these: each is doubled inside one


def wanted(orchestrator):
    """Whether this `wave run` moves into a terminal of its own: an orchestrator, `orca` on PATH, not already in a live Orca terminal, not the relaunched run."""
    if not orchestrator or os.environ.get(RESULT):
        return False
    try:
        sysutil.program("orca")
    except FileNotFoundError:
        return False
    return orca.own_terminal() is None


def _ps(s):
    return "'" + "".join(c * 2 if c in PS_QUOTES else c for c in s) + "'"


def command(cwd, result, argv):
    """The line typed into the terminal's shell: from `cwd`, this interpreter runs bin/fwx `wave run` with `argv`, FWX_WAVE_RUN_RESULT=`result`."""
    if os.name == "nt":
        return "Set-Location -LiteralPath %s; $env:%s=%s; $env:PYTHONIOENCODING='utf-8'; & %s" % (
            _ps(cwd), RESULT, _ps(result), " ".join(_ps(a) for a in [sys.executable, FWX, "wave", "run"] + list(argv)))
    return "cd %s && %s=%s PYTHONIOENCODING=utf-8 %s" % (shlex.quote(cwd), RESULT, shlex.quote(result),
                                                         " ".join(shlex.quote(a) for a in [sys.executable, FWX, "wave", "run"] + list(argv)))


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        return {"code": 1, "line": "fwx wave run: the run's result %s cannot be read: %s" % (path, e)}
    if not isinstance(got, dict) or not isinstance(got.get("code"), int) or not isinstance(got.get("line"), str):
        return {"code": 1, "line": "fwx wave run: the run's result %s is not {code, line}: %s" % (path, json.dumps(got)[:200])}
    return got


def _run_on(top, branch, since):
    """The newest active run on `branch` started since `since`: the one the closed terminal held."""
    from fwx.execute import run as run_mod
    found = [st for st in run_mod.all_states(top) if st.get("branch") == branch and st.get("state") == "active" and (st.get("started") or 0) >= since - 1]
    return found[-1].get("run") if found else None


def run_in_terminal(top, argv, got):
    """Start `wave run argv` in a new Orca terminal of `top` and wait for it: (prints its line) its exit code; 2 when the terminal cannot be made, 3 when it
    was closed before the run ended. `got` is the parsed flags (the title and the run to resume)."""
    began = time.time()
    name = got.get("--resume") or os.path.basename(os.path.normpath(got["--part-dir"]))
    folder = tempfile.mkdtemp(prefix="fwx-wave-run-")
    res = os.path.join(folder, "result.json")
    try:
        try:
            handle = orca.terminal_create(top, "fwx run %s" % name, command(os.getcwd(), res, argv))
        except orca.OrcaError as e:
            sys.stderr.write("fwx wave run: could not open the run's terminal in Orca: %s\n" % e)
            return 2
        poll, gone = env_seconds("FWX_TERMINAL_POLL_S", POLL_S), 0
        while True:
            done = _read(res)
            if done is None:
                gone = 0 if orca.terminal_alive(handle) else gone + 1
                done = _read(res)  # the run may have ended between the two reads
            if done is not None:
                print(done["line"], flush=True)
                return done["code"]
            if gone >= 2:  # two polls in a row: one failed `terminal show` does not end a run that goes on
                sys.stderr.write(CLOSED % (got.get("--resume") or _run_on(top, got.get("--branch"), began) or "<run>"))
                return 3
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


def _write(path, code, line):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"code": code, "line": line}, f)
        os.replace(tmp, path)
    except OSError as e:
        sys.stderr.write("fwx wave run: cannot write the result for the waiting process to %s: %s\n" % (path, e))


def reporting(fn):
    """`fn` (`do_run`) as it is; in the relaunched run (FWX_WAVE_RUN_RESULT set) it also writes its code and line to that file, however it ends."""
    @functools.wraps(fn)
    def wrapped(argv):
        path = os.environ.get(RESULT)
        if not path:
            return fn(argv)
        out, err = _Tee(sys.stdout), _Tee(sys.stderr)
        sys.stdout, sys.stderr = out, err
        code, line = 1, None
        try:
            code = fn(argv)
            return code
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
            raise
        except BaseException as e:
            line = "fwx wave run: %s: %s" % (type(e).__name__, e)
            raise
        finally:
            sys.stdout, sys.stderr = out.stream, err.stream
            _write(path, code, line or _line(code, out, err))
    return wrapped
