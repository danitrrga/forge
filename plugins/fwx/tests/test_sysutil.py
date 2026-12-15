#!/usr/bin/env python3
"""lib/fwx/sysutil.py: what fwx does differently on Linux, Windows and macOS, in one module that imports nothing of forge.

Checks, each on the host it runs on (CI runs this file on the three systems): the lock (a second taker times out while a first
process holds it), open_append (LF bytes on every system), pid_alive (asks without signalling: the child is still running after),
spawn_group and kill_group (a grandchild ends with the group: a process group on POSIX, a job on Windows), write_private (a file the
user alone may read: 0600 on POSIX, one ACL entry, the user's, on Windows, read with icacls).

Seen red on Windows 11, with a naive module (`open(path, "a")`, `os.kill(pid, 0)`, `os.fchmod` for the private write):
  FAIL: open_append writes LF bytes: got b'a\\r\\nb\\r\\n', want b'a\\nb\\n'
  FAIL: pid_alive asks without signalling: the child still runs: got 3221225794, want None
  FAIL: write_private raised AttributeError: module 'os' has no attribute 'fchmod'
and with the private write as os.chmod(path, 0o600):
  FAIL: write_private: the user is the one ACL entry (icacls): got 3 entries
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

LIB = os.path.join(helpers.ROOT, "lib")
sys.path.insert(0, LIB)
from fwx import sysutil  # noqa: E402

s = helpers.Suite()
tmp = helpers.mkdtemp("fwx-sysutil-")


def t_lock():
    path = os.path.join(tmp, "lock")
    holder = subprocess.Popen([sys.executable, "-c", (
        "import sys, time; sys.path.insert(0, %r)\n"
        "from fwx import sysutil\n"
        "with sysutil.lock(%r, timeout=5):\n"
        "    print('held', flush=True)\n"
        "    time.sleep(3)\n") % (LIB, path)], stdout=subprocess.PIPE, text=True)
    try:
        s.eq("lock: the holder process took it", holder.stdout.readline().strip(), "held")
        t0 = time.monotonic()
        try:
            with sysutil.lock(path, timeout=0.5):
                got = "taken"
        except TimeoutError:
            got = "timeout"
        s.eq("lock: a second taker times out while the first holds it", got, "timeout")
        try:
            with sysutil.lock(path, timeout=None):
                got = "taken after %.1fs" % (time.monotonic() - t0)
        except Exception as e:
            got = "%s: %s" % (type(e).__name__, e)
        s.ok("lock(timeout=None) waits for the holder without a limit",
             got.startswith("taken after") and float(got.split()[-1][:-1]) > 1.5, "got %s" % got)
    finally:
        holder.wait(10)
    with sysutil.lock(path, timeout=2):
        got = "taken"
    s.eq("lock: free once the holder ended", got, "taken")


def t_append():
    path = os.path.join(tmp, "log.txt")
    for text in ("a\n", "b\n"):
        fd = sysutil.open_append(path)
        try:
            os.write(fd, text.encode("utf-8"))
        finally:
            os.close(fd)
    with open(path, "rb") as f:
        s.eq("open_append writes LF bytes", f.read(), b"a\nb\n")


def t_pid_alive():
    s.ok("pid_alive: this process", sysutil.pid_alive(os.getpid()))
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        s.ok("pid_alive: a running child", sysutil.pid_alive(child.pid))
        time.sleep(0.3)
        s.eq("pid_alive asks without signalling: the child still runs", child.poll(), None)
    finally:
        helpers.deliberate_kill("test_sysutil pid_alive: the sleeping child")
        child.kill()
        child.wait()
    s.ok("pid_alive: an ended child is not alive", not sysutil.pid_alive(child.pid))
    for bad in (0, -1, True, 2 ** 32 + os.getpid(), 2 ** 64):
        try:
            got = sysutil.pid_alive(bad)
        except Exception as e:
            got = type(e).__name__
        s.eq("pid_alive(%r) is False, outside the pid range" % bad, got, False)
    if os.name != "nt":
        z = subprocess.Popen(["sleep", "30"])
        helpers.deliberate_kill("test_sysutil pid_alive: a child left a zombie")
        z.kill()
        time.sleep(0.5)
        try:
            s.ok("pid_alive: a zombie (ended, not reaped) is not alive", not sysutil.pid_alive(z.pid))
        finally:
            z.wait()


def t_zombie_without_ps():
    # No /proc and no ps on PATH (macOS under a test's own PATH): the answer is unknown, and an unknown answer is "not a zombie", so
    # pid_alive keeps saying alive and a caller never ends or forgets a process on it.
    # Red at origin/master: FileNotFoundError: [WinError 2] ... / [Errno 2] No such file or directory: 'ps'
    old = os.environ["PATH"]
    os.environ["PATH"] = os.path.join(tmp, "no-ps")
    try:
        try:
            got = sysutil._zombie(os.getpid())
        except Exception as e:
            got = type(e).__name__
    finally:
        os.environ["PATH"] = old
    s.eq("_zombie with no ps: False, not an error", got, False)


GRANDCHILD = ("import subprocess, sys, time\n"
              "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
              "print(g.pid, flush=True)\n"
              "time.sleep(%d)\n")


def handle_growth(runs=25):
    """How many handles this process gained over `runs` spawn_group + wait without kill_group (Windows only)."""
    import ctypes
    import gc
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.GetProcessHandleCount.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))

    def count():
        gc.collect()
        n = wintypes.DWORD()
        k32.GetProcessHandleCount(k32.GetCurrentProcess(), ctypes.byref(n))
        return n.value
    for _ in range(3):  # warm up: the first calls load DLLs and cache handles
        sysutil.spawn_group([sys.executable, "-c", "pass"]).wait(30)
    before = count()
    for _ in range(runs):
        proc = sysutil.spawn_group([sys.executable, "-c", "pass"])
        proc.wait(30)
        del proc
    return count() - before


def t_group():
    for label, linger in (("a running parent", 60), ("a parent that already ended", 0)):
        proc = sysutil.spawn_group([sys.executable, "-c", GRANDCHILD % linger], stdout=subprocess.PIPE, text=True)
        grandchild = int(proc.stdout.readline())
        if not linger:
            proc.wait(10)
        s.ok("spawn_group, %s: the grandchild runs" % label, sysutil.pid_alive(grandchild))
        helpers.deliberate_kill("test_sysutil kill_group: the group of %s" % label)
        sysutil.kill_group(proc)
        proc.wait(10)
        deadline = time.monotonic() + 10
        while sysutil.pid_alive(grandchild) and time.monotonic() < deadline:
            time.sleep(0.1)
        alive = sysutil.pid_alive(grandchild)
        s.ok("kill_group, %s: the grandchild ends with the group" % label, not alive)
        if alive:
            helpers.deliberate_kill("test_sysutil kill_group: a grandchild the group kill missed")
            subprocess.run(["taskkill", "/F", "/PID", str(grandchild)] if os.name == "nt" else ["kill", "-9", str(grandchild)])

    class Stub:
        pid = 0
    try:
        sysutil.kill_group(Stub())
        got = "no error"
    except ValueError:
        got = "ValueError"
    s.eq("kill_group refuses pid 0 (it names this process's own group)", got, "ValueError")
    if os.name == "nt":
        grew = handle_growth()
        s.ok("spawn_group then wait, 25 times, leaks no job handle", grew < 5, "the process gained %d handles" % grew)
        # B3: concurrent kill_group calls must terminate and close the job handle at most once.
        import threading
        proc = sysutil.spawn_group([sys.executable, "-c", "import time; time.sleep(30)"])
        real_k32 = sysutil._kernel32
        k32 = real_k32()
        counts = {"term": 0, "close": 0}
        barrier = threading.Barrier(2)

        class SpyK32:
            def TerminateJobObject(self, h, code):
                counts["term"] += 1
                time.sleep(0.1)
                return k32.TerminateJobObject(h, code)

            def CloseHandle(self, h):
                counts["close"] += 1
                return k32.CloseHandle(h)

        spy = SpyK32()
        sysutil._kernel32 = lambda: spy
        errors = []

        def killer():
            try:
                barrier.wait(timeout=2)
                sysutil.kill_group(proc)
            except Exception as e:
                errors.append(e)

        try:
            t1 = threading.Thread(target=killer)
            t2 = threading.Thread(target=killer)
            t1.start()
            t2.start()
            t1.join(5)
            t2.join(5)
        finally:
            sysutil._kernel32 = real_k32
            proc.wait(10)
        s.eq("concurrent kill_group: TerminateJobObject and CloseHandle each run once", (counts["term"], counts["close"], errors), (1, 1, []))

        # N3: non-zero NtResumeProcess status raises OSError and terminates/cleans up the suspended process.
        import ctypes
        real_windll = ctypes.WinDLL

        class FakeNtdll:
            class _Fn:
                argtypes = None
                restype = None

                def __call__(self, h):
                    return -1073741823  # STATUS_UNSUCCESSFUL (0xC0000001)

            NtResumeProcess = _Fn()

        def patched_windll(name, *a, **kw):
            if name == "ntdll":
                return FakeNtdll()
            return real_windll(name, *a, **kw)

        ctypes.WinDLL = patched_windll
        res_err = None
        leaked_proc = None
        try:
            leaked_proc = sysutil.spawn_group([sys.executable, "-c", "import time; time.sleep(30)"])
        except OSError as e:
            res_err = e
        finally:
            ctypes.WinDLL = real_windll
            if leaked_proc is not None:
                sysutil.kill_group(leaked_proc)
                leaked_proc.wait(10)
        s.ok("NtResumeProcess non-zero status raises OSError", res_err is not None, "spawn_group returned without error")


def acl_entries(path):
    """The ACL entries icacls lists for `path` (lines with `:(`), whatever the system's language."""
    out = subprocess.run(["icacls", path], capture_output=True, text=True).stdout
    return [l.strip() for l in out.splitlines() if ":(" in l]


def t_private():
    path = os.path.join(tmp, "settings.json")
    try:
        sysutil.write_private(path, '{"a": 1}\n')
    except Exception as e:
        s.ok("write_private raised %s: %s" % (type(e).__name__, e), False)
        return
    with open(path, "rb") as f:
        s.eq("write_private: the content, LF", f.read(), b'{"a": 1}\n')
    if os.name == "nt":
        entries = acl_entries(path)
        user = os.environ.get("USERNAME", "").lower()
        s.ok("write_private: the user is the one ACL entry (icacls)", len(entries) == 1 and user in entries[0].lower(),
             "got %d entries" % len(entries))
    else:
        s.eq("write_private: mode 0600", os.stat(path).st_mode & 0o777, 0o600)
    s.eq("is_private: true on a write_private file", sysutil.is_private(path), True)
    plain = os.path.join(tmp, "plain.txt")
    with open(plain, "w", encoding="utf-8") as f:
        f.write("open\n")
    if os.name != "nt":
        os.chmod(plain, 0o644)
    s.eq("is_private: false on a default-permissions file", sysutil.is_private(plain), False)
    sysutil.write_private(path, "two\n")
    with open(path, "rb") as f:
        s.eq("write_private replaces an existing file", f.read(), b"two\n")
    calls, real_replace = [], os.replace

    def flaky(a, b):
        calls.append(a)
        if len(calls) < 3:
            raise PermissionError(13, "Access is denied (a reader holds the target)")
        return real_replace(a, b)

    os.replace = flaky
    try:
        sysutil.write_private(path, "retried\n")
        got = "written"
    except Exception as e:
        got = "%s: %s" % (type(e).__name__, e)
    finally:
        os.replace = real_replace
    with open(path, "rb") as f:
        s.eq("write_private retries a refused rename", (got, f.read(), len(calls)), ("written", b"retried\n", 3))
    real_new, seen = sysutil._new_temp, []

    def at_creation(p):
        fd, t = real_new(p)
        if os.name == "nt":
            seen.append(len(acl_entries(t)))
            try:
                with open(t, "rb"):
                    seen.append("a second reader opened the temp file before the secret was written")
            except PermissionError:
                pass
        else:
            seen.append(os.stat(t).st_mode & 0o777)
        return fd, t

    sysutil._new_temp = at_creation
    try:
        sysutil.write_private(path, "three\n")
    finally:
        sysutil._new_temp = real_new
    s.eq("write_private: the temp file is private (and unshared on Windows) from its creation", seen,
         [1] if os.name == "nt" else [0o600])


def t_read_json():
    import builtins
    import json
    from fwx.execute import run
    path = os.path.join(tmp, "read.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"a": 1}, f)
    real_open, calls = builtins.open, []

    def flaky(file, *a, **k):
        if os.fspath(file).endswith("state.json"):
            calls.append(file)
            if len(calls) == 1:
                raise PermissionError(13, "Access is denied (a replace holds the file)")
        return real_open(file, *a, **k)

    top = os.path.join(tmp, "top")
    os.makedirs(top)
    subprocess.run(["git", "init", "-q", top], check=True)
    folder = run.runs_folder(top)
    os.makedirs(os.path.join(folder, "r1"))
    with open(os.path.join(folder, "r1", "state.json"), "w", encoding="utf-8") as f:
        json.dump({"run": "r1"}, f)
    s.eq("read_json reads a file", sysutil.read_json(path), {"a": 1})
    builtins.open = flaky
    try:
        got = run.load_state(top, "r1")
        calls.clear()
        listed = [st.get("run") for st in run.all_states(top)]
    finally:
        builtins.open = real_open
    s.eq("a state read that collides with a replace once keeps the run", got, {"run": "r1"})
    s.eq("all_states still lists the run after one refused read", listed, ["r1"])
    try:
        sysutil.read_json(os.path.join(tmp, "missing.json"))
        got = "no error"
    except FileNotFoundError:
        got = "FileNotFoundError"
    s.eq("read_json passes a missing file on", got, "FileNotFoundError")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{bad")
    try:
        sysutil.read_json(path)
        got = "no error"
    except ValueError:
        got = "ValueError"
    s.eq("read_json passes bad JSON on", got, "ValueError")


for t in (t_lock, t_append, t_pid_alive, t_zombie_without_ps, t_group, t_private, t_read_json):
    try:
        t()
    except Exception as e:
        s.ok("%s raised %s: %s" % (t.__name__, type(e).__name__, e), False)
s.done()
