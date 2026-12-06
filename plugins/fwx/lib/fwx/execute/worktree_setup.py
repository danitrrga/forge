"""`fwx wave setup`: make a fresh worktree able to run the project's checks, by running `project.worktree_setup` in it.

A worktree is a checkout of the tracked files and nothing else: the project's installed dependencies (a `node_modules`, a
virtual environment) are not in it, so its own checks cannot run and every task would fail its gate for a reason that has
nothing to do with the task. `project.worktree_setup` is a list of shell commands (`["npm ci"]`); this module is the one place
that runs them, and `fwx wave setup`, `fwx base` (the first step of every executor) and `fwx wave new` (the phase
worktree, before its base runs) all call it, so that no agent has to remember it. It was chosen over a link to the main checkout's
dependencies (a task that changes the dependency file would write through the link into the main tree, and the link is an
untracked file that makes every clean-tree check refuse) and over a copy (hundreds of megabytes per worktree): a real install
is correct after a dependency change and shares nothing between concurrent tasks.

`run(cwd, commands, force=False, timeout=TIMEOUT_S, log_cap=LOG_CAP)` works in the linked worktree `cwd` is in (WaveError for the main checkout:
a command like `npm ci` there would replace the owner's own dependencies) and returns `{state, ran, log}`:
  none  no command is configured; nothing is touched
  noop  the marker says this worktree was set up against this list and these dependency files; nothing ran
  ran   every command ran, in order, each with a time limit of `timeout` seconds and an output limit of `log_cap` bytes
A command that fails, runs past either limit or leaves files behind raises SetupFailed, whose text is the one line a report quotes:
`worktree setup failed: <command> (exit N, log PATH)`. The commands after a failing one do not run, and no marker is written, so
the next call runs everything again. Another failure (the log or the marker cannot be written) is a WaveError, one line too.

At a limit the command's process group is killed (on Windows its job, `sysutil.spawn_group`), and so is every descendant found
through the process table (`/proc`, Linux only): a child that left the group with `setsid` while its parent, the shell, was still
running is covered. On Windows the job holds every descendant, a detached one whose parent already exited included, and nothing
leaves it. What stays uncovered on POSIX, because nothing links it to the command any more: a descendant that detached and whose
parent had already exited (init's now), anything a command that exited by itself left running (a daemonising tool such as a build
server is the project's own business), and, on macOS, every child outside the process group. Nothing is ever killed by name.

The output of every command goes to `<worktree>/.fwx-agent/worktree-setup.log` (rewritten by each run; `base.agent_root` makes
the folder and its `.gitignore`, which hides the log and the marker from git), through a pipe this module drains, so that the log
holds about `log_cap` bytes at most for the whole run (LOG_CAP, 32 MiB; the lines this module adds itself are not counted): a
command that writes past it is killed and the setup fails. After the last command `git status --porcelain`
(not counting `.fwx/`) must show nothing: a file the setup left that git does not ignore (the project's `.gitignore` must cover
what its setup creates), or a tracked file it changed, would make every later clean-tree check refuse the worktree, so it is named
and refused here instead. That holds for a tree that was already dirty too: its checks would refuse it all the same.

The marker `<worktree>/.fwx-agent/worktree-setup.json` holds the command list and a digest of the files that define the
dependencies (the lockfiles and manifests of DEPENDENCY_FILES, wherever they are in the tree, as they are on disk, the tracked ones
and the untracked ones git does not ignore). Beside it `worktree-setup-made.json` lists what the setup made: the git-ignored files
and folders (`node_modules/`) that appeared during a run, kept from run to run while they exist and written after a failed run too.
A changed list, a changed or a new dependency file, or a made folder that is gone or empty runs the setup again, anything else is
a no-op, and `force` runs it regardless. What it does not see: a dependency file that is not in DEPENDENCY_FILES (a `.tool-versions`),
a folder that was already there before the first run (it is not in the made list), a made folder that was replaced by another with
something in it, and a change to the dependency file made after the setup in a worktree nobody calls this in again (an executor's own
`npm install` is its own business). The phase worktree is covered: `prepare` calls this once at the start of a run and `integrate`
and `revert` after the branch changed under it, before their checks, and `fwx wave setup` is the call anywhere else.

When `fwx base` ends 43 it also leaves the line in `.fwx-agent/worktree-setup-failed.json` (`record_failure`), the fact that ends
a job (`fwx wave report` reads it, report.py `SETUP_RECORD`).

Imports only the standard library, fwx.sysutil and execute.base.
"""
import errno
import hashlib
import json
import os
import select
import signal
import subprocess
import threading
import time

from fwx import sysutil
from fwx.execute.base import AGENT_DIR, WaveError, agent_root, git, linked, require_top, toplevel

TIMEOUT_S = 15 * 60
LOG_CAP = 32 * 1024 * 1024
LOG = "worktree-setup.log"
MARKER = "worktree-setup.json"
MADE = "worktree-setup-made.json"
FAILED = "worktree-setup-failed.json"
# The files whose content says which dependencies the worktree needs. Names, not paths: each is looked for at any depth.
DEPENDENCY_FILES = ("package.json", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb",
                    "pyproject.toml", "uv.lock", "poetry.lock", "Pipfile.lock", "requirements*.txt",
                    "Gemfile.lock", "Cargo.lock", "go.sum", "composer.lock", ".nvmrc", ".npmrc")


class SetupFailed(Exception):
    """The setup did not leave a worktree that can run its checks; the text is the reason, in one line (or, for left files,
    one line then the files)."""


def _dependency_digest(top):
    """A digest of the dependency files of the worktree, tracked or untracked and not ignored: their paths and their content on disk."""
    r = git(top, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *[":(glob)**/" + name for name in DEPENDENCY_FILES])
    if r.returncode:
        raise WaveError("git ls-files failed in %s: %s" % (top, r.stderr.strip()))
    h = hashlib.sha256()
    for rel in sorted({p for p in r.stdout.split("\0") if p}):
        h.update(rel.encode("utf-8") + b"\0")
        try:
            with open(os.path.join(top, rel), "rb") as f:
                h.update(f.read())
        except OSError:
            h.update(b"<missing>")
        h.update(b"\0")
    return h.hexdigest()


def _status(top):
    """The lines of `git status --porcelain` with every untracked file listed by itself, not counting `.fwx/` (the documents the
    clean-tree checks do not count either, core.verify.is_dirty)."""
    r = git(top, "status", "--porcelain", "-uall", "--", ".", ":(exclude).fwx")
    if r.returncode:
        raise WaveError("git status failed in %s: %s" % (top, r.stderr.strip()))
    return {line for line in r.stdout.splitlines() if line.strip()}


def _ignored(top):
    """The git-ignored files and folders of the worktree, a folder that is all ignored as one entry (`deps/`), not counting the
    folders of this tool and of `.fwx/`."""
    r = git(top, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    if r.returncode:
        raise WaveError("git ls-files failed in %s: %s" % (top, r.stderr.strip()))
    return {p for p in r.stdout.split("\0") if p and p.split("/")[0] not in (AGENT_DIR, ".fwx")}


def _read_marker(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _read_list(path):
    """The list of strings in the JSON file `path`; empty when it is missing or is not one."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return [m for m in data if isinstance(m, str)] if isinstance(data, list) else []


def _present(top, rel):
    """Whether what the setup made is still there: a file, or a folder with something in it (an emptied one is not)."""
    path = os.path.join(top, rel)
    if rel.endswith("/"):
        try:
            return bool(os.listdir(path))
        except OSError:
            return False
    return os.path.exists(path)


def _valid(marker, fingerprint, top, made):
    """Whether the marker vouches for this worktree: the same list, the same dependency files, and what the setup made (`made`)
    still there."""
    return (isinstance(marker, dict) and marker.get("commands") == fingerprint["commands"]
            and marker.get("dependencies") == fingerprint["dependencies"] and all(_present(top, m) for m in made))


def _remember(path, kept, before, top):
    """Writes down what the setup made so far: what appeared (git-ignored, not there before the run) and what an earlier run made
    that is still there. Written after a failed run too, so that the next success does not take the half-made folder for one that was
    there before. Best effort: a file that cannot be written leaves the old list."""
    try:
        after = {e for e in _ignored(top) if _present(top, e)}  # an empty folder is not something to vouch for: it would never be "there"
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(sorted((after - before) | (set(kept) & after)), f)
            f.write("\n")
    except (OSError, WaveError):
        pass


def record_failure(cwd, line):
    """Leaves the line of a failed setup in `<worktree>/.fwx-agent/worktree-setup-failed.json`, which the workflow reads (`fwx base` calls this on exit 43): the end of a job on a failed setup is a fact the code wrote, not the words an agent chose
    for its report. Best effort: no record means the workflow falls back to the start of the agent's reason."""
    top = toplevel(cwd)
    if top is None:
        return
    try:
        with open(os.path.join(agent_root(top), FAILED), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"setup_failed": line.strip()}, f)
            f.write("\n")
    except OSError:
        pass


def clear_failure(cwd):
    top = toplevel(cwd)
    if top is not None:
        try:
            os.remove(os.path.join(os.path.realpath(top), AGENT_DIR, FAILED))
        except OSError:
            pass


def _descendants(pid):
    """The pids below `pid` in the process table (Linux `/proc`; empty where there is none)."""
    kids = {}
    try:
        names = os.listdir("/proc")
    except OSError:
        return []
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % name, "rb") as f:
                ppid = int(f.read().rsplit(b")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        kids.setdefault(ppid, []).append(int(name))
    return _walk(kids, pid)


def _walk(kids, pid):
    """Every pid below `pid` in `kids` ({parent: [children]})."""
    found, todo, seen = [], [pid], {pid}
    while todo:
        for kid in kids.get(todo.pop(), ()):
            if kid not in seen:  # a table in which two pids name each other (a pid reused during the walk) must not loop
                seen.add(kid)
                found.append(kid)
                todo.append(kid)
    return found


def _kill_tree(proc):
    """Ends the group of the command (`proc`, from sysutil.spawn_group: its job on Windows) and, on POSIX, every descendant the
    process table links to it, a child that left the group included (listed before anything dies, while the links are there)."""
    below = [] if sysutil.WINDOWS else _descendants(proc.pid)
    try:
        sysutil.kill_group(proc)
    except OSError:
        pass
    for p in below:
        try:
            os.kill(p, signal.SIGKILL)
        except OSError:
            pass


def _wait_exit(proc, timeout):
    """Wait up to `timeout` seconds for `proc` to exit. On POSIX, leaves `proc` unreaped when waitid/kqueue is available so
    `_kill_tree(proc)` in `finally` can end same-group children while `proc`'s PID/PGID cannot yet be reused."""
    if sysutil.WINDOWS:
        proc.wait(timeout=timeout)
        return
    if hasattr(os, "waitid") and hasattr(os, "WNOWAIT"):
        deadline = None if timeout is None else time.monotonic() + timeout
        delay = 0.0005
        while True:
            info = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
            if info is not None and info.si_pid:
                return
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(proc.args, timeout)
                delay = min(delay * 2, remaining, 0.05)
            else:
                delay = min(delay * 2, 0.05)
            time.sleep(delay)
    if hasattr(select, "kqueue") and hasattr(select, "KQ_FILTER_PROC"):
        kq = select.kqueue()
        try:
            kev = select.kevent(proc.pid, filter=select.KQ_FILTER_PROC,
                                flags=select.KQ_EV_ADD | select.KQ_EV_ONESHOT, fflags=select.KQ_NOTE_EXIT)
            try:
                kq.control([kev], 0, 0)
            except OSError as e:
                if e.errno == errno.ESRCH:
                    return
                raise
            if not kq.control(None, 1, timeout):
                raise subprocess.TimeoutExpired(proc.args, timeout)
            return
        finally:
            kq.close()
    proc.wait(timeout=timeout)


class _Pump(threading.Thread):
    """Copies the command's output from the pipe into the log, at most `cap` bytes of it, and says when there was more (it kills
    the command then). A child that kept the pipe open past the end of the command is let go of: `stop` ends the writing, and the
    pipe is closed only once this thread is no longer reading from it."""

    def __init__(self, stream, log, cap, written, proc, kill_lock=None):
        super().__init__(daemon=True)
        self.stream, self.src, self.log, self.cap, self.written, self.proc = stream, stream.fileno(), log, cap, written, proc
        self.kill_lock = kill_lock or threading.Lock()
        self.over = False
        self.lock = threading.Lock()
        self.stopped = False
        self.done = False
        self._closed = False

    def _close_locked(self):
        if not self._closed:
            self._closed = True
            try:
                self.stream.close()
            except OSError:
                pass

    def run(self):
        try:
            while True:
                chunk = os.read(self.src, 1 << 16)
                if not chunk:
                    return
                with self.lock:
                    if self.stopped:
                        return
                    room = self.cap - self.written
                    if len(chunk) > room and not self.over:
                        self.over = True
                        with self.kill_lock:
                            if sysutil.WINDOWS or self.proc.returncode is None:
                                _kill_tree(self.proc)
                    if room > 0:
                        self.log.write(chunk[:room])
                        self.log.flush()
                        self.written += min(len(chunk), room)
        except (OSError, ValueError):
            return
        finally:
            with self.lock:
                self.done = True
                if self.stopped:
                    self._close_locked()

    def stop(self):
        with self.lock:
            self.stopped = True
            if self.done:
                self._close_locked()


def _run_one(command, cwd, log, timeout, cap, written):
    """Run `command` with the shell in `cwd`, its output appended to the open file `log` (the log holds `written` bytes so far and
    never more than `cap`). Returns (why it failed or None when it exited 0, the bytes of the log). The command and everything it
    started live in one process group, which is killed at a limit and, on POSIX before reaping `proc` (or via its job on Windows),
    after a normal exit too; at a limit the descendants outside the group are killed too (`_kill_tree`)."""
    log.write(("$ %s\n" % command).encode("utf-8"))
    log.flush()
    try:
        proc = sysutil.spawn_group([sysutil.posix_shell(), "-c", command], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, env=sysutil.shell_env(dict(os.environ)))
    except OSError as e:
        return "could not start: %s" % e, written
    pump, why, kill_lock = None, None, threading.Lock()
    try:  # from here on an interrupt too (`_interruptible`) kills the group: nothing the command started runs on
        pump = _Pump(proc.stdout, log, cap, written + len(("$ %s\n" % command).encode("utf-8")), proc, kill_lock)
        pump.start()
        _wait_exit(proc, timeout)
    except subprocess.TimeoutExpired:
        why = "timed out after %d s" % timeout
    finally:
        with kill_lock:
            if sysutil.WINDOWS or proc.returncode is None:
                _kill_tree(proc)
            rc = proc.wait()
        if why is None and rc:
            why = "exit %d" % rc
        if pump is not None and pump.ident is not None:  # started
            pump.join(2)  # the pipe closes with the last process that holds it; a child that outlives the group is let go of
            pump.stop()
        else:
            proc.stdout.close()
    if pump.over:
        why = "output past %d bytes" % cap
    return why, pump.written


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def _interruptible():
    """{signal: old handler} of the signals now turned into KeyboardInterrupt. `fwx base` and `fwx wave setup` are processes of their own,
    where SIGTERM and SIGHUP keep their default action: Python dies with no `finally`, and the command's group, a session of its own, runs
    on. Only a signal at its default action is taken, in the main thread: a handler already set (`fwx wave run`'s raises KeyboardInterrupt
    and names the signal) is kept."""
    if threading.current_thread() is not threading.main_thread():
        return {}
    sigs = [s for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None)) if s is not None]
    return {s: signal.signal(s, _interrupt) for s in sigs if signal.getsignal(s) is signal.SIG_DFL}


def run(cwd, commands, force=False, timeout=TIMEOUT_S, log_cap=LOG_CAP):
    top = require_top(cwd)
    if not commands:
        return {"state": "none", "ran": 0, "log": None}
    if not linked(top):
        raise WaveError("worktree setup runs only in a linked worktree, and %s is the main checkout" % top)
    try:
        root = agent_root(top)
    except OSError as e:
        raise WaveError("cannot make the .fwx-agent folder of %s: %s" % (top, e))
    log_path, marker_path, made_path = os.path.join(root, LOG), os.path.join(root, MARKER), os.path.join(root, MADE)
    fingerprint = {"commands": list(commands), "dependencies": _dependency_digest(top)}
    made = _read_list(made_path)
    if not force and _valid(_read_marker(marker_path), fingerprint, top, made):
        return {"state": "noop", "ran": 0, "log": log_path}
    try:
        os.remove(marker_path)
    except FileNotFoundError:
        pass
    except OSError as e:
        raise WaveError("cannot remove %s: %s" % (marker_path, e))
    before = _ignored(top)
    swapped = _interruptible()
    try:
        with open(log_path, "wb") as log:
            written = 0
            for command in commands:
                started = time.monotonic()
                why, written = _run_one(command, top, log, timeout, log_cap, written)
                log.write(("# %.1f s\n" % (time.monotonic() - started)).encode("utf-8"))
                if why:
                    raise SetupFailed("worktree setup failed: %s (%s, log %s)" % (command, why, log_path))
    except OSError as e:
        raise WaveError("cannot write the log of the setup, %s: %s" % (log_path, e))
    finally:
        _remember(made_path, made, before, top)
        for s, old in swapped.items():
            signal.signal(s, old)
    left = sorted(_status(top))
    if left:
        raise SetupFailed("worktree setup failed: the worktree is not clean after the commands, which every clean-tree check would "
                          "refuse; what they create must be in the project's .gitignore (log %s):\n%s"
                          % (log_path, "\n".join("  " + line for line in left)))
    try:
        with open(marker_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(fingerprint, f)
            f.write("\n")
    except OSError as e:
        raise WaveError("cannot write the marker of the setup, %s: %s" % (marker_path, e))
    return {"state": "ran", "ran": len(commands), "log": log_path}


def summary(result):
    """The line that says what `run` did."""
    if result["state"] == "none":
        return "worktree setup: no worktree_setup configured"
    if result["state"] == "noop":
        return "worktree setup: already done for this worktree and its dependency files; `fwx wave setup --force` runs it again"
    n = result["ran"]
    return "worktree setup: %d command%s ran (log %s)" % (n, "" if n == 1 else "s", result["log"])
