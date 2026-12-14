"""What the tests share: git that ignores the machine's settings and the caller's GIT_* variables,
toy repos and worktrees, temp dirs that do not outlive the run, pass or fail, and `Suite`, which counts
what a test looked at.

copied-from: forge tests/sandbox.py @2c95776, adapted (git(), mkdtemp(), cleanup(); the rest is new)

The name does not match test_*.py, so `forge test fwx` never runs it; the tests import it.
"""
import atexit
import math
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
SESSION_VARS = ("CLAUDE_CODE_SESSION_ID", "ANTIGRAVITY_CONVERSATION_ID", "CODEX_THREAD_ID")
_made = []
_made_lock = threading.Lock()
_nogit = []  # the dirs mkdtemp_nogit made: git must not climb out of them


def clean_env(**extra):
    """This process's environment without GIT_* (a hook or a test run inside a repo exports GIT_DIR
    and GIT_INDEX_FILE, which would send a toy repo's commit into that repo), harness session ID
    variables or FWX_WAVE_RUN_RESULT (execute/relaunch.py), plus the two variables that turn off the user's and the system's git configuration. `extra` goes on top."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in SESSION_VARS and k != "FWX_WAVE_RUN_RESULT"}  # a relaunched run's result file is its own
    e.update(GIT_ENV)
    if _nogit:
        e["GIT_CEILING_DIRECTORIES"] = os.pathsep.join(_nogit)
    e.update(extra)
    return e


def git(cwd, *args):
    """git in cwd with no user or system config, no hooks and no signing, and no automatic
    maintenance (a background repack can write into a directory while it is being removed).
    Returns stdout; a failure raises with git's stderr."""
    r = subprocess.run(["git", "-C", cwd, "-c", "user.email=t@t", "-c", "user.name=t",
                        "-c", "init.defaultBranch=master", "-c", "core.hooksPath=/dev/null",
                        "-c", "commit.gpgsign=false", "-c", "maintenance.auto=false", "-c", "gc.auto=0"]
                       + list(args), env=clean_env(), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("git %s failed (%d): %s" % (" ".join(args), r.returncode, r.stderr.strip()))
    return r.stdout


QUIET_SPAWN_S = 0.06  # a Python child starts and ends in 0.02 s on a quiet machine; a quiet CI runner takes up to about 0.05 s


def time_scale():
    """How many times longer than a quiet machine a wall-clock bound of a test must be here: 1 on a quiet machine, more when this process
    is starved of CPU. forge test runs every file at nice 19 with idle I/O, so beside any busy process of nice 0 (another agent's suite)
    a child that starts in 0.02 s takes a second, and a 2.5 s limit that a fake worker must beat cannot hold. The scale is how long the
    median of five `python -c pass` children takes against QUIET_SPAWN_S, measured at this process's own priority, rounded up, at most 20.
    FWX_TEST_TIME_SCALE=N (a number of 1 or more) replaces the measurement."""
    forced = os.environ.get("FWX_TEST_TIME_SCALE")
    if forced:
        try:
            return max(1.0, float(forced))
        except ValueError:
            pass
    took = []
    for _ in range(5):
        began = time.monotonic()
        subprocess.run([sys.executable, "-c", "pass"], capture_output=True)
        took.append(time.monotonic() - began)
    return float(min(20, max(1, math.ceil(sorted(took)[2] / QUIET_SPAWN_S))))


_ports = []  # the reservations of this process, held until it ends
PORT_LOW, PORT_HIGH = 12000, 32000  # below Linux's ephemeral range (32768 and up): outgoing connections and `bind(0)` never land here


def deliberate_kill(where):
    """Say, on stdout, that this test kills a process on purpose (a hang it checks for): forge test's rerun of a file that a system SIGKILL
    cut (forge/testgroup.py `killed`) ignores the -9 texts of a file that printed this line."""
    print("DELIBERATE-KILL: %s" % where, flush=True)


def free_port():
    """A local TCP port that nothing listens on and that no other process of the test run is given. The port is picked at random
    below the ephemeral range and claimed under a name in the abstract Unix socket namespace (kernel-wide, no file, released when
    this process ends), so two test files running at once never receive the same one; the claim is held for the life of the
    process, the port itself is closed again for the caller to bind. Without abstract sockets (not Linux) it is `bind(0)`."""
    for _ in range(500 if sys.platform.startswith("linux") and hasattr(socket, "AF_UNIX") else 0):  # abstract Unix sockets are Linux-only: bind(0) elsewhere
        port = random.randint(PORT_LOW, PORT_HIGH)
        claim = socket.socket(socket.AF_UNIX)
        try:
            claim.bind("\0fwx-test-port-%d" % port)
        except OSError:
            claim.close()
            continue
        except (AttributeError, ValueError):
            claim.close()
            break
        probe = socket.socket()
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            claim.close()  # something outside the test run has it: not ours to give
            continue
        finally:
            probe.close()
        _ports.append(claim)
        return port
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


KEEP_ENV = "FWX_TEST_KEEP"


def keeping():
    """Whether the run was asked to keep its temp dirs for a look: FWX_TEST_KEEP=1 in the environment. Off by default:
    /tmp is RAM on this machine, so a failing run must not leave its toy repos there."""
    return os.environ.get(KEEP_ENV) == "1"


def mkdtemp(prefix):
    """A temp dir removed when the process ends however it ends (cleanup(), a failing check, an uncaught exception,
    sys.exit, SIGTERM), unless FWX_TEST_KEEP=1. SIGKILL and os._exit skip it."""
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    with _made_lock:
        _made.append(d)
    return d


def _in_work_tree(d):
    r = subprocess.run(["git", "-C", d, "rev-parse", "--is-inside-work-tree"], env=clean_env(), capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() == "true"


def mkdtemp_nogit(prefix="fwx-nogit-"):
    """A temp dir that is outside every git repository, for the cases that expect "not a git repository". An fwx executor
    sets TMPDIR inside its worktree's scratch folder (on purpose: Claude Code refuses an isolated agent's writes outside its
    worktree), so mkdtemp() there is inside a repository and fwx would resolve .fwx/ to the real main checkout and write
    into it (seen: `fwx milestone new` and `fwx phase new x` of test_state_cli.py made a real milestone and phase). So when the
    temp root is inside a work tree the dir is made under /tmp, and GIT_CEILING_DIRECTORIES names the dir itself, in this
    process and in clean_env(), so git cannot climb into a repository even if one is above /tmp."""
    base = tempfile.gettempdir()
    if _in_work_tree(base):  # Windows has no /tmp: the account's own temp folder, which TMPDIR does not name
        base = "/tmp" if not WINDOWS else os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Temp")
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix, dir=base))
    with _made_lock:
        _made.append(d)
        _nogit.append(d)
        os.environ["GIT_CEILING_DIRECTORIES"] = os.pathsep.join(_nogit)
    return d


def rmtree(d):
    """shutil.rmtree that also removes a tree holding a directory without write permission."""
    def writable(func, p, exc):
        try:
            os.chmod(os.path.dirname(p), 0o700)
            os.chmod(p, 0o700)
            func(p)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(d, onexc=lambda func, p, exc: writable(func, p, exc))
    else:
        shutil.rmtree(d, onerror=writable)


def remove(d):
    """Remove one dir mkdtemp made now, for a test that makes many (the peak in /tmp is what fills the RAM); kept with
    FWX_TEST_KEEP=1."""
    if not keeping():
        rmtree(d)
        with _made_lock:
            if d in _made:
                _made.remove(d)


def cleanup(failed=False, label="kept:"):
    """Remove every dir mkdtemp made so far. With FWX_TEST_KEEP=1 they are printed instead, so they can be looked at.
    `failed` is accepted for the callers that pass it and changes nothing: a failing run cleans too."""
    with _made_lock:
        dirs = list(_made)
        del _made[:]
    if keeping():
        if dirs:
            print(label, " ".join(dirs))
    else:
        for d in dirs:
            rmtree(d)


@atexit.register
def _unfinished():  # a test that crashed or exited before cleanup()
    if _made:
        cleanup(True, "kept (the run did not finish):")


def _on_sigterm(signum, frame):
    sys.exit(128 + signum)  # a SystemExit, so atexit runs: a timeout's `kill` must not leave the toy repos behind


if signal.getsignal(signal.SIGTERM) == signal.SIG_DFL:
    signal.signal(signal.SIGTERM, _on_sigterm)


WINDOWS = os.name == "nt"


def stub(d, name, code):
    """A fake tool `name` in the folder `d` that the OS runs from PATH: `code` is Python, run by this interpreter with the tool's
    arguments in sys.argv[1:]. POSIX: an extensionless executable whose first line names this interpreter. Windows: `<name>.exe`,
    the console-script launcher pip installs scripts with (distlib's t64.exe, then `#!"<python>"` and a zip holding the code as
    __main__.py): CreateProcess, fwx's sysutil.program and Git's bash all find it by name, and its arguments reach the code whole (a
    .cmd would hand them to cmd.exe, which cuts them at an `&`). The path of the tool."""
    os.makedirs(d, exist_ok=True)
    if not WINDOWS:
        return write(d, name, "#!%s\n%s" % (sys.executable, code), 0o755)
    import io
    import zipfile
    import pip._vendor.distlib as distlib  # the launcher pip itself uses; pip ships with every Python the tests run under
    with open(os.path.join(os.path.dirname(distlib.__file__), "t64.exe"), "rb") as f:
        launcher = f.read()
    py = write(d, name + ".py", code)  # run from beside the exe, so the code's __file__ is in `d` as on POSIX
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("__main__.py", "import runpy, sys\nsys.argv[0] = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (py, py))
    p = os.path.join(d, name + ".exe")
    with open(p, "wb") as f:
        f.write(launcher + b'#!"' + sys.executable.encode("utf-8") + b'"\n' + z.getvalue())
    return p


def link_tool(d, name, target=None):
    """The real tool `name` (or `target`) put in the folder `d`, for a test whose PATH holds only its own folders: a symlink on POSIX,
    a forwarding stub on Windows (where a symlink needs Developer Mode). None when the tool is not installed."""
    target = target or shutil.which(name)
    if not target:
        return None
    if not WINDOWS:
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, name)
        os.symlink(target, p)
        return p
    return stub(d, name, "import subprocess, sys\nsys.exit(subprocess.call([%r] + sys.argv[1:]))\n" % target)


def can_symlink():
    """Whether this account can make a symbolic link (not on Windows without Developer Mode)."""
    probe = os.path.join(tempfile.mkdtemp(prefix="fwx-link-probe-"), "l")
    try:
        os.symlink(".", probe)
        return True
    except OSError:
        return False
    finally:
        shutil.rmtree(os.path.dirname(probe), ignore_errors=True)


def not_run_case(what, why):
    """One case that cannot run here, said on stdout; the file's other cases still run (Suite.not_run would end the file with 77)."""
    print("NOT RUN, NOT ARMED: %s: %s" % (what, why), flush=True)


NO_LINK = "this account cannot make a symbolic link (Windows without Developer Mode)"
NO_FAKE_GIT = "a fake git on PATH: fwx starts git by name, and Windows runs a program by name only as an .exe"


def git_tools(d):
    """git, bash and sh reachable from a PATH that holds only the test's own folder `d`: the PATH value to use. POSIX: they are linked
    into `d`, which is the value. Windows: `d` and Git's own bin folder, which holds those three programs and nothing else (fwx starts
    git by name, and Windows runs a program by name only as an .exe)."""
    if not WINDOWS:
        for tool in ("git", "bash", "sh"):
            if shutil.which(tool):
                link_tool(d, tool)
        return d
    from fwx import sysutil  # the tests put lib/ on sys.path before calling this
    return d + os.pathsep + os.path.dirname(sysutil.posix_shell())


def write(root, rel, text, mode=None):
    p = os.path.join(root, *rel.split("/"))  # `rel` with /, the path in the system's form
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    if mode:
        os.chmod(p, mode)
    return p


_TOY_CACHE = {}


def toy_repo(files=None):
    """A new repo on master with one commit holding `files` ({path: text}, default one README)."""
    items = tuple(sorted((files or {"README": "toy\n"}).items()))
    tmpl = _TOY_CACHE.get(items)
    if tmpl is None or not os.path.isdir(tmpl):
        tmpl = mkdtemp("fwx-toy-base-")
        git(tmpl, "init", "-q", "-b", "master")
        for rel, text in items:
            write(tmpl, rel, text)
        git(tmpl, "add", "-A")
        git(tmpl, "commit", "-q", "-m", "toy")
        if len(_TOY_CACHE) < 16:
            _TOY_CACHE[items] = tmpl
    repo = mkdtemp("fwx-toy-")
    shutil.copytree(tmpl, repo, dirs_exist_ok=True)
    return repo


def add_worktree(repo, name):
    """A linked worktree of `repo` on a new branch `name`, in its own temp dir."""
    wt = os.path.join(mkdtemp("fwx-wt-"), name)
    git(repo, "worktree", "add", "-q", "-b", name, wt)
    return os.path.realpath(wt)


def fwx(cwd, *args, input=None, env=None):
    """This repo's bin/fwx run in cwd with clean_env(**env). The CompletedProcess, whatever its exit."""
    # bytes in, so Windows' text-mode pipe does not turn the input's \n into \r\n; out, the text with universal newlines as before
    r = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "fwx")] + list(args), cwd=cwd,
                       env=clean_env(**(env or {})), input=None if input is None else input.encode("utf-8"), capture_output=True)
    text = lambda b: b.decode("utf-8", "replace").replace("\r\n", "\n")
    return subprocess.CompletedProcess(r.args, r.returncode, text(r.stdout), text(r.stderr))


class Found(BaseException):
    """Raised by FirstFail to end a control run at the FAIL it was waiting for. A BaseException, so that a case's own
    `except Exception` does not swallow it; its `finally` blocks still run."""


class FirstFail:
    """The Suite of a control run (a mutant), which has to show one thing: a FAIL that `want` accepts. At the first such FAIL it
    raises Found, because the rest of the case would only add FAILs the control never reads. Same interface as Suite where
    cases use it (ok, eq, not_run); `fails` holds every FAIL up to and including the matching one and `checks` what ran.
    `want` is a function of one FAIL line. Use `run(case, *args)`: it catches Found and says whether the match was seen."""

    def __init__(self, want):
        self.want = want
        self.checks = 0
        self.fails = []
        self.seen = False

    def ok(self, label, cond, detail=""):
        self.checks += 1
        if not cond:
            self.fails.append("FAIL: %s%s" % (label, (": " + detail) if detail else ""))
            if self.want(self.fails[-1]):
                self.seen = True
                raise Found()
        return bool(cond)

    def eq(self, label, got, want):
        return self.ok(label, got == want, "got %r, want %r" % (got, want))

    def run(self, case, *args):
        try:
            case(*args)
        except Found:
            pass
        return self.seen


class Suite:
    """Counts what a test looked at. done() prints the FAIL lines and `N checks`, and exits 1 on a
    failure or on zero checks (a test that looked at nothing proves nothing)."""

    def __init__(self):
        self.checks = 0
        self.fails = []

    def ok(self, label, cond, detail=""):
        self.checks += 1
        if not cond:
            self.fails.append("FAIL: %s%s" % (label, (": " + detail) if detail else ""))
        return bool(cond)

    def eq(self, label, got, want):
        return self.ok(label, got == want, "got %r, want %r" % (got, want))

    def not_run(self, reason):
        """The test cannot run here: neither pass nor fail, exit 77."""
        cleanup(False)
        print("NOT RUN, NOT ARMED: %s" % reason)
        sys.exit(77)

    def done(self):
        sys.stdout.reconfigure(errors="backslashreplace")  # a FAIL line may carry text the console's code page lacks: print it, do not crash
        if self.checks == 0:
            self.fails.append("FAIL: no check ran")
        for line in self.fails:
            print(line)
        print("%d checks" % self.checks)
        cleanup(bool(self.fails))
        sys.exit(1 if self.fails else 0)


def inproc_runner(root=ROOT):
    """In-process equivalent of `runner(root)` for tests against `ROOT`: switches cwd and env cleanly,
    dispatches via bin/fwx's routes + fwx.commands.<mod>.main, and returns subprocess.CompletedProcess."""
    import contextlib
    import importlib
    import importlib.machinery
    import importlib.util
    import io
    lib_dir = os.path.join(root, "lib")
    if lib_dir not in sys.path:
        sys.path.insert(0, lib_dir)
    spec = importlib.util.spec_from_loader(
        "_fwx_bin_inproc",
        importlib.machinery.SourceFileLoader("_fwx_bin_inproc", os.path.join(root, "bin", "fwx")),
    )
    fwx_bin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fwx_bin)

    def run(cwd, *args, env=None, input=None):
        from fwx import routes
        argv = list(args)
        old_cwd = os.getcwd()
        old_env = os.environ.copy()
        old_stdin = sys.stdin
        new_env = clean_env(**(env or {}))
        so, se = io.StringIO(), io.StringIO()
        rc = 0
        try:
            os.chdir(cwd)
            os.environ.clear()
            os.environ.update(new_env)
            if input is not None:
                sys.stdin = io.StringIO(input)
            with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
                if not argv or argv[0] in ("help", "-h", "--help"):
                    fwx_bin.usage(sys.stdout)
                    rc = 0
                else:
                    old = routes.refusal(argv)
                    if old:
                        sys.stderr.write(old + "\n")
                        rc = 2
                    else:
                        got = routes.route(argv) if fwx_bin.NAME.match(argv[0]) else None
                        if got is None:
                            sys.stderr.write("fwx: unknown command: %s\n\n" % argv[0])
                            fwx_bin.usage(sys.stderr)
                            rc = 2
                        elif got[0] == "help":
                            fwx_bin.usage(sys.stdout, got[1])
                            rc = 0
                        elif got[0] == "verb?":
                            verbs = sorted({r[0].split()[1] for r in routes.objects()[got[1]] if len(r[0].split()) > 1 and not r[0].split()[1].startswith("--")})
                            sys.stderr.write("fwx %s: %s (%s)\n" % (got[1], "unknown verb: %s" % argv[1] if len(argv) > 1 else "needs a verb", "|".join(verbs)))
                            rc = 2
                        else:
                            mod = importlib.import_module("fwx.commands." + got[0])
                            try:
                                rc = mod.main(got[1]) or 0
                            except SystemExit as e:
                                rc = e.code if isinstance(e.code, int) else 1
        finally:
            sys.stdin = old_stdin
            os.chdir(old_cwd)
            os.environ.clear()
            os.environ.update(old_env)
        return subprocess.CompletedProcess(["fwx"] + argv, rc, so.getvalue(), se.getvalue())

    run.root = root
    return run
