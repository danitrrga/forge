"""The runner of `forge test`: the engine's test files, each a plain script, started at the lowest priority, in their own process groups; and
the command itself (`cmd_test`, which lists the files and prints the lines of its own report).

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
Start order is SLOW_FIRST, then the largest file first (the slowest files of a suite are mostly its largest; a longest-first order keeps the last worker from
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

from .tmpscope import clean_env, private_tmp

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


# Suites `forge test` does not run unless asked (`forge test --mutants`), each with why: the file, relative
# to ROOT, and the reason. hooks/test_guard_mutants.py runs 74 mutants on max(2, cpu_count) workers, each a
# test_guard_tool_use.py of about six cores: it once took a voice detector from 0.3 s to 50+ s.
# hooks/test_consent_mutants.py runs the 38 of consent_guard.py the same way, each a test_consent_guard.py.
ON_DEMAND = {"hooks/test_guard_mutants.py": "74 mutants on every core, minutes of full CPU; it stalls the machine",
             "hooks/test_consent_mutants.py": "38 mutants on every core, each a run of the consent suite's toy git worlds"}


# The slowest engine files start first when files run at once: by size alone they begin late and the run waits for them. A stale name costs
# minutes, never a result. They are dealt round-robin to the 4 shards in this order, so the heaviest land in different shards.
SLOW_FIRST = (
    "tests/test_new.py", "tests/test_configure.py", "tests/test_publish.py", "tests/test_ask.py",
    "tests/test_run.py", "tests/test_switch.py", "tests/test_messages.py", "tests/test_profiles.py",
    "tests/test_doctor.py", "hooks/test_guard_tool_use.py", "tests/test_framework_ignore_block.py",
)


# The lines of a failing file's output that `forge test` prints under its FAIL line. A test's verdict (its FAIL lines, a traceback) comes last,
# and the whole output of a loud file would bury the other results in a CI log; the line that says how many were left out keeps the cut honest.
TAIL_LINES = 100


def failure_tail(output, code=None):
    """The last TAIL_LINES lines of a failing file's output, indented under its FAIL line, as one string starting with a newline. A file that
    printed nothing says how it ended instead (`code` is subprocess's: negative for a signal), since a silent death is the one case where
    the output cannot say it."""
    lines = output.splitlines()
    if not lines:
        how = ""
        if code is not None and code < 0:
            try:
                how = "; killed by %s" % signal.Signals(-code).name
            except ValueError:
                how = "; killed by signal %d" % -code
        elif code is not None:
            how = "; exit code %d" % code
        return "\n    (the file printed nothing%s)" % how
    cut = max(0, len(lines) - TAIL_LINES)
    head = ["    (%d earlier line(s) not shown)" % cut] if cut else []
    return "\n" + "\n".join(head + ["    " + l for l in lines[cut:]])


def default_workers():
    """How many files the run with no group starts at once when --jobs is not given: min(4, CPUs this process may use), 1 where the count is
    unknown. Four is what CI runs (--jobs 4) and what test_run, test_switch and test_messages use inside for their mutants; every child is niced
    (low_argv), so a foreground tool still gets its cores. Serial is --jobs 1."""
    return default_jobs(4)


def cmd_test(a):
    """forge test [--expect-not-run PATH[,PATH...]] [--jobs N] [--shard I/N] [--mutants]: every tracked test_*.py of the engine but the on-demand ones.

    A plugin's suite runs in the plugin's own repository, so a GROUP argument is a usage error (exit 2) that says where the suite is.
    --expect-not-run lets a CI job on another system name the files that cannot run there: a listed file that exits 77 is a SKIP line,
    EXPECTED NOT RUN; with a list, an unlisted 77 makes the run exit 77 (when nothing failed) and a listed path that is no test file exits 1.
    With no list a 77 keeps its WARN line and exit 0.
    --jobs N runs up to N files at once (default: min(4, CPUs); --jobs 1 runs them one after the other)."""
    group = getattr(a, "group", None)
    expect, jobs = getattr(a, "expect_not_run", None), getattr(a, "jobs", None)
    if group is not None:
        print("forge test: fwx's suite lives in fwx's own repository, run it there (this engine has no group)" if group == "fwx"
              else "forge test: unknown group %s (this engine has none: a plugin's suite lives in the plugin's own repository)" % group, file=sys.stderr)
        return 2
    from . import lib  # here and not at the top: the runner above imports without forge.lib (low_argv says why)
    declared, given_jobs, error = check(expect, jobs)
    if error:
        print(error, file=sys.stderr)
        return 2
    workers = given_jobs or default_workers()  # --jobs 1 is one file after the other
    shard, error = parse_shard(getattr(a, "shard", None))
    if error:
        print(error, file=sys.stderr)
        return 2
    # A git that fails (not a repository, not installed) or a list with no tests is a FAIL: until
    # an attack round either ran zero tests and printed "0 failures" with exit 0.
    try:
        r = lib.run_low(["git", "ls-files", "-z", "*test_*.py"], cwd=lib.ROOT, text=True, capture_output=True, env=clean_env())
    except OSError as e:
        return lib.report([lib.Result("FAIL", "git ls-files", "git could not run: %s" % e)])
    if r.returncode:
        return lib.report([lib.Result("FAIL", "git ls-files", "exit %d: %s" % (r.returncode, r.stderr.strip() or "(no stderr)"))])
    listed = set(r.stdout.split("\0"))
    # The pathspec's leading * also matches a prefix (contest_helper.py), so the basename is checked here.
    found = sorted(f for f in listed if not f.startswith("benchmarks/")
                   and os.path.basename(f).startswith("test_") and f.endswith(".py"))
    files = found
    if not files:
        return lib.report([lib.Result("FAIL", "git ls-files", "no tests found in %s" % lib.ROOT)])
    unknown = sorted(declared - set(files))
    for rel in unknown:  # a typo would silently un-declare the file
        print("forge test: --expect-not-run names %s, which is no test file of the run" % rel, file=sys.stderr)
    mutants = getattr(a, "mutants", False)
    results = []
    todo = []  # the files to run, in the order their lines are printed
    for f in files:
        if f in ON_DEMAND:
            if not mutants:  # said, never a PASS, and not counted in the summary (non-negotiable 7)
                results.append(lib.Result("SKIP", os.path.basename(f), "NOT RUN, on demand (%s): run `forge test --mutants`"
                                          % ON_DEMAND[f]))
                continue
        elif mutants:
            continue
        todo.append(f)
    if shard:  # the on-demand files are said in every slice and never dealt; the others go to slices in start_order's order
        mine = set(take_shard(start_order(todo, lib.ROOT, SLOW_FIRST), shard))
        print("shard %d/%d: %d of %d test file(s)" % (shard[0], shard[1], len(mine), len(todo)))
        if not mine:  # looking at zero is a failure
            results.append(lib.Result("FAIL", "shard %d/%d" % shard, "no test file in this slice: %d file(s) in %d slices" % (len(todo), shard[1])))
        todo = [f for f in todo if f in mine]

    failed_output = {}  # file -> its output, for the lines that end the run
    undeclared = []  # files that exited 77 without being listed, when a list was given

    def handle(f, code, output, secs, first):
        """The line of one finished file (execute calls this in the order of `todo`); `first` is what ended its first run when it
        was run once more, else None."""
        name = os.path.basename(f)
        if code == lib.NOT_RUN:
            # A test that lacks a tool or the network says so and exits 77: yellow, never a pass
            # (CLAUDE.md, rule 4). Its last line is why, after "NOT RUN: ".
            why = (output.strip().splitlines() or [f])[-1].removeprefix("NOT RUN: ")
            if f in declared:
                results.append(lib.Result("SKIP", name, "%s: %s" % (EXPECTED, why)))
                return
            if expect:
                undeclared.append(f)
            results.append(lib.Result("WARN", name, "NOT RUN, NOT ARMED: %s" % why))
        elif code == 0:
            if first:  # green only on the second run: a warning in the summary, never a quiet pass
                results.append(lib.Result("WARN", name, "passed on the second run (the first: %s)  %s  %.1fs" % (first, f, secs)))
            else:
                results.append(lib.Result("PASS", name, "%s  %.1fs" % (f, secs)))  # success is silent: its output is dropped; its seconds are not
        else:
            failed_output[f] = output
            again = "\n    (run twice; the first: %s, the second failed too)" % first if first else ""
            results.append(lib.Result("FAIL", name, "python3 %s%s%s" % (f, again, failure_tail(output, code))))

    # The one runner (execute): the children are niced, in their own process groups, without GIT_*, and a signal ends them all.
    # The lines are printed in the order of the file names whatever --jobs is, so the report and the exit code do not depend on it; the slow
    # files start first, then the largest (start_order), so the last worker does not begin the one long file.
    with private_tmp(clean_env()) as child_env:  # TMPDIR outside any checkout for the children, and gone after
        stopped = execute(todo, start_order(todo, lib.ROOT, SLOW_FIRST), lib.ROOT, child_env, workers, handle, "forge test")
    if stopped is not None:
        return stopped
    # The failed files named last (before the SUMMARY line): a reader that keeps only the tail of the output, as fwx's gate does, still sees them.
    rc = lib.report(results, failed_lines([(os.path.basename(f), failed_output[f]) for f in todo if f in failed_output]))
    if rc or unknown:
        return 1
    return lib.NOT_RUN if undeclared else 0
