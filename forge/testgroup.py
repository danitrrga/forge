"""The runner of `forge test`: the engine's test files, each a plain script, started at the lowest priority, in their own process groups, and
summarised by forge/cli.py (`cmd_test`, which lists the files and prints the lines of its own report).

`execute` is the one runner, so a change to how a test file is run is made once. Each child is `python -u FILE` behind `ionice -c3` and
`nice -n 19` (low_argv: a foreground tool keeps its cores; -u keeps a traceback in its place among the lines printed before it), with the
environment minus every GIT_* variable (inside a git hook GIT_DIR points at the repository being committed, and a test that builds its own
repositories must not reach it) and a TMPDIR that is outside any checkout.

Each test is a plain script that runs itself, prints its FAIL lines and exits 1 on any; one that cannot run (a tool, a key or the network is
missing) prints `NOT RUN, NOT ARMED: <reason>` as its last line and exits 77.

`--expect-not-run PATH[,PATH...]` (repeatable, also `--expect-not-run=PATH`) declares tests that cannot run where this is called from
(CI has no key, no private tree). A declared test that exits 77 prints `EXPECTED NOT RUN: PATH: reason` and no longer turns the exit to
77; an undeclared 77 still does. A declared test that runs counts as any other, so a failing one is still 1. A declared path that is no test
file is 1 (a typo would silently un-declare it). Why a flag and not a list file: the reason sits beside the command in the workflow, and
there is no second file to forget.

`--shard I/N` runs only the I-th of N slices of the files (1 <= I <= N), so CI can run the slices on separate runners: a suite that is
CPU-bound on one runner gets shorter only with more runners, never with more files at once. The files are dealt one by one, largest
first, to slices 1, 2, .. N, N, .. 2, 1, 1, 2, ..: the slices together are every file, once, and the few big files land in different slices. The
first line printed says how much the slice looked at (`shard I/N: K of M test file(s)`); a slice that gets no file is a failure.
`--shard` is a usage error (exit 2) for anything but `I/N` of whole numbers, and given twice.

`--jobs N` runs up to N files at once (default: the CPUs this process may use, at most 4 for `forge test`; `--jobs 1` is one file after another).
Each file is still its own process with its own exit code, its output captured whole, so a failing file's lines are never mixed with
another's. What a reader sees does not depend on N: the per-file lines and the summary are printed in the order of the file names, each
as soon as it and every file before it has finished, so for a given set of results the output and the exit code are the same at any N.
Start order is the caller's slow-first list, then the largest file first (the slowest files of a suite are mostly its largest; a longest-first order keeps the last worker from
starting the one long file; a duration table would have to be written somewhere and would rot, and the size costs one `stat`). Each
child runs in its own session: SIGINT, SIGTERM or SIGHUP to the runner sends SIGTERM to every running child's whole process group (the
test's own cleanup runs), SIGKILL to what is left after 5 s, and exits 128 + the signal, so nothing a test started outlives the run.
SIGKILL of the runner itself cannot be caught and leaves them.

A file that was killed by a signal (a negative exit code), or that exits non-zero with a sign in its output that a process it started was killed
by SIGKILL (KILL_MARKS: `rc=-9`, `rc -9`, `exit: got -9`, `-SIGKILL`, `Signals.SIGKILL`, `(-9, `, `got -9, want`), says nothing about the code: it is run
once more (`killed`). Green the second time is a PASS plus a WARN line that names the file, what killed the first run and says it passed on the second run;
red twice is a FAIL, never a third run. An exit 1 with no such mark is never rerun, and neither is one whose output holds DELIBERATE-KILL (the test
killed a process itself, a hang it was checking for: its -9 is the product's failure). The mark is looked for in the text only: a file that dies of a
signal itself is rerun either way.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .tmpscope import clean_env, private_tmp  # noqa: F401  (cli.py and the tests reach both here)

NOT_RUN = "NOT RUN, NOT ARMED"
EXPECTED = "EXPECTED NOT RUN"
NAME = "forge test"  # what the messages say
MAX_DEFAULT_JOBS = 8
GRACE_S = 5
STOP = tuple(getattr(signal, n) for n in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, n))  # Windows has no SIGHUP
WINDOWS = os.name == "nt"


def low_argv(argv):
    """`argv` behind `ionice -c3` and `nice -n 19` (each only where the program exists): the command line of a heavy child that must not
    take the machine from a foreground tool (forge test; a voice detector once went from 0.3 s to 50+ s under it).
    The priority is inherited by the child's own children. It is set by the `nice` and `ionice` programs, not by a
    `preexec_fn`: `forge test --jobs N` starts these children from threads, and Python's docs say a preexec_fn can
    deadlock the child when threads exist. (`nice -n 19` adds 19 to the parent's value, which the kernel caps at 19.)
    Both programs exec the command, so the process that was started is the command: its pid, its process group and its exit code.
    Here and not in forge.lib, which imports fcntl, so the runner imports on Windows; there neither program is looked for (Git for
    Windows' `nice` starts the command as a second process instead of becoming it)."""
    if WINDOWS:
        return list(argv)
    ionice, nice = shutil.which("ionice"), shutil.which("nice")
    return ([ionice, "-c3"] if ionice else []) + ([nice, "-n", "19"] if nice else []) + list(argv)


# What a test prints when a process it started was killed (its own exit code is then 1): `rc=-9`, `rc -9`, `exit -9`, `exit: got -9`, `-SIGKILL`, `Signals.SIGKILL`, `(-9, `.
# The word before -9 matters: a bare -9 is also a number in a table. -90 and `exit 9` do not match.
DELIBERATE = "DELIBERATE-KILL"  # a test that kills a process on purpose prints this line when it does (helpers.deliberate_kill); its output then never counts as a system kill
KILL_MARKS = (re.compile(r"\b(?:rc|exit(?: code)?|returncode)\W{0,3}(?:got\W+)?-9\b"), re.compile(r"-SIGKILL\b"),
              re.compile(r"Signals\.SIGKILL"), re.compile(r"\(-9, "), re.compile(r"\bgot -9, want\b"))  # the last two: a CalledProcessError of a killed child, a printed (code, ...) tuple


def killed(code, output):
    """Why a finished file may be run once more, or None: it died of a non-stop signal (code < 0, excluding SIGINT/SIGTERM/SIGHUP), or it
    failed (not 0, not 77) with a KILL_MARKS match in its output. A plain failure, a pass, a NOT RUN and Ctrl-C are never retried."""
    if code is None:  # the runner was stopped before the file started
        return None
    if code < 0:
        if -code in STOP:  # user interrupt or runner termination: never re-run
            return None
        try:
            return "killed by %s" % signal.Signals(-code).name
        except ValueError:
            return "killed by signal %d" % -code
    if code not in (0, 77) and DELIBERATE not in output:  # a kill the test issued on purpose is the product's failure, never the system's
        for pat in KILL_MARKS:
            m = pat.search(output)
            if m:
                return "its output holds %s" % m.group(0)
    return None


def failed_lines(failed):
    """The lines that end a run's output when files failed: `failed` is [(name, output)]; one line each, the name and the first FAIL
    line of its output (else its last line) with a count of the others, so a tail of the output names every failed file. [] for none."""
    if not failed:
        return []
    out = ["Failed files (%d):" % len(failed)]
    for name, output in failed:
        lines = [l.strip() for l in output.splitlines() if l.strip()]
        marks = [l for l in lines if l.startswith("FAIL")]
        why = (marks[0] if marks else lines[-1] if lines else "(no output)")
        out.append("  %s: %s%s" % (name, why[:140], " (+%d more FAIL lines)" % (len(marks) - 1) if len(marks) > 1 else ""))
    return out


def check(expect_values, jobs_values):
    """(declared paths, jobs, None) from what argparse collected, or (None, None, one error line). `jobs` is None when --jobs was not given."""
    out = set()
    for value in expect_values or []:
        names = [n.strip() for n in value.split(",")]
        if not all(names):
            return None, None, "%s: --expect-not-run takes PATH[,PATH...], got %r" % (NAME, value)
        out.update(names)
    jobs = None
    if len(jobs_values or []) > 1:
        return None, None, "%s: --jobs given twice" % NAME
    for value in jobs_values or []:
        if not (value.isascii() and value.isdigit() and int(value) >= 1):
            return None, None, "%s: --jobs wants a whole number of 1 or more, got %r" % (NAME, value)
        jobs = int(value)
    return out, jobs, None


def parse_shard(values):
    """((I, N) or None, None) from what argparse collected for --shard, or (None, one error line); None for "not given"."""
    if not values:
        return None, None
    if len(values) > 1:
        return None, "%s: --shard wants I/N, given twice" % NAME
    parts = values[0].split("/")
    if len(parts) == 2 and all(p.isascii() and p.isdigit() for p in parts) and 1 <= int(parts[0]) <= int(parts[1]):
        return (int(parts[0]), int(parts[1])), None
    return None, "%s: --shard wants I/N with 1 <= I <= N (both whole numbers), got %r" % (NAME, values[0])


def start_order(files, root, slow_first):
    """The order the files start in and are dealt to the slices in: `slow_first` (the caller's list), then the largest first, ties by name."""
    return sorted(files, key=lambda f: (f not in slow_first, slow_first.index(f) if f in slow_first else 0,
                                        -_size(os.path.join(root, f)), f))


def take_shard(order, shard):
    """The files of slice (I, N) of `order`, dealt as a snake: the first N files to slices 1..N, the next N to N..1, and so on, so the
    slice that got the heaviest file of one round gets the lightest of the next (a plain 1..N, 1..N deal gave the first and the N+1-th, both
    heavy, to slice 1). None is the whole list."""
    if shard is None:
        return list(order)
    i, n = shard
    return [f for p, f in enumerate(order) if (p % n if (p // n) % 2 == 0 else n - 1 - p % n) == i - 1]


def default_jobs(cap=MAX_DEFAULT_JOBS):
    """How many files run at once when --jobs is not given: the CPUs this process may use (a taskset or a cpuset counts), at most `cap`."""
    try:
        cpus = len(os.sched_getaffinity(0))
    except AttributeError:
        cpus = os.cpu_count() or 1
    return max(1, min(cpus, cap))


class Interrupted(Exception):
    def __init__(self, signum):
        Exception.__init__(self, signum)
        self.signum = signum


class Children:
    """The running test processes, each the leader of its own process group, so that one call can end them all."""

    def __init__(self):
        self.lock = threading.Lock()
        self.live = {}
        self.stopped = False

    def run(self, rel, root, env):
        """(exit code, output, seconds, why) of one test file; its stdout and stderr in one string, as a single `subprocess.run` gave.
        A file that `killed` says it was is run once more, and what that second run gave is the result; `why` is what ended the first run
        (None when there was no second run)."""
        code, out, secs = self._once(rel, root, env)
        why = killed(code, out)
        if why is None:
            return code, out, secs, None
        code, out, again = self._once(rel, root, env)
        return code, out, secs + again, why

    def _once(self, rel, root, env):
        with self.lock:
            if self.stopped:
                return None, "", 0.0
            began = time.monotonic()
            p = subprocess.Popen(low_argv([sys.executable, "-u", rel]), cwd=root, env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
            self.live[p.pid] = p
        try:
            out, _ = p.communicate()
        finally:
            with self.lock:
                self.live.pop(p.pid, None)
        return p.returncode, out, time.monotonic() - began

    def kill_all(self):
        """SIGTERM to every group, SIGKILL to what is still there after GRACE_S. Returns how many were running. Windows has no process
        group to signal: `taskkill /T /F` ends each test and every process it started, at once."""
        with self.lock:
            self.stopped = True
            groups = list(self.live)
            procs = list(self.live.values())
        if WINDOWS:
            for p in procs:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdin=subprocess.DEVNULL, capture_output=True)
            end = time.monotonic() + GRACE_S
            while time.monotonic() < end and any(p.poll() is None for p in procs):
                time.sleep(0.02)
            return len(procs)
        for sig, wait in ((signal.SIGTERM, GRACE_S), (signal.SIGKILL, 0)):
            for pgid in groups:
                try:
                    os.killpg(pgid, sig)
                except OSError:
                    pass
            end = time.monotonic() + wait
            while time.monotonic() < end and any(_group_alive(g) for g in groups):
                time.sleep(0.02)
        return len(groups)


def _size(path):
    """Bytes of a file; 0 for one the listing has and the disk no longer has: it still gets its FAIL line from running it."""
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _group_alive(pgid):
    try:
        os.killpg(pgid, 0)
    except OSError:
        return False
    return True


def execute(files, start, root, env, jobs, handle, name):
    """The one runner. Run the test files `files` (paths relative to `root`, which is each child's working directory; `start` is the same
    files in the order they begin in) with `env`, up to `jobs` at once, and call `handle(rel, code, output, seconds, why)` for each, in
    the order of `files`, as soon as it and every file before it has finished (so what a reader sees does not depend on `jobs`). `output`
    is a child's stdout and stderr in one string; `why` is what ended its first run when a second was made (Children.run), else None.
    Returns None when every file was handled, or, when a signal stopped the run, 128 + the signal, after a line on stderr naming `name`
    and the signal: every child's process group has been ended by then. Any other exception ends the children too, and goes on."""
    children = Children()
    pool = ThreadPoolExecutor(max_workers=jobs)

    def stop(signum, frame):
        raise Interrupted(signum)

    old = {s: signal.signal(s, stop) for s in STOP}  # before the first child starts: no window in which a signal leaves one running
    try:
        futures = {rel: pool.submit(children.run, rel, root, env) for rel in start}
        for rel in files:
            code, output, secs, why = futures[rel].result()
            handle(rel, code, output, secs, why)
    except Interrupted as e:
        for s in STOP:  # no second signal may cut the cleanup short
            signal.signal(s, signal.SIG_IGN)
        n = children.kill_all()
        pool.shutdown(wait=True, cancel_futures=True)
        sys.stderr.write("%s: interrupted by %s; ended %d running test file(s)\n" % (name, signal.Signals(e.signum).name, n))
        return 128 + e.signum
    except BaseException:  # a child that could not start, a closed stdout: leave nothing running either
        children.kill_all()
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    pool.shutdown(wait=True)
    return None
