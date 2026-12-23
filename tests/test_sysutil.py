#!/usr/bin/env python3
"""plasma/sysutil.py: every operating-system-specific thing plasma does, the same way on Linux, Windows and macOS.

Each check runs on the host it is on (CI runs this file on the three systems); the pure ones (containment, the deny-rule path form)
also run with the other system's path rules, so Linux checks the Windows forms too. Exit 0 all passed, 1 a FAIL, 77 when the only
thing missing is a real symbolic link on a machine that may not make one (Windows without Developer Mode, outside CI).

Seen red on Windows 11 (54 checks, 28 FAIL), with a naive module whose every function is the one-liner plasma used before it:
  pid_alive as os.kill(pid, 0) (on Windows that is TerminateProcess):
    FAIL pid_alive: the child still runs after it was asked about: got exit code 3221225794
  is_inside through os.path.commonpath, C: against D::
    FAIL is_inside raised for D:\\x under C:\\a: ValueError: Paths don't have the same drive
  symlink as os.symlink, with WinError 1314 (lib.replace_symlink's call):
    FAIL symlink without the privilege: got OSError: [WinError 1314] A required privilege is not held by the client, want SymlinkError naming Developer Mode
  rule_path rendering the void form `/c/...`:
    FAIL rule_path('C:\\src\\a\\plasma', windows): got '/c/src/a/plasma', want '//c/src/a/plasma'
  lock as a no-op, real_home from expanduser, make_private as os.chmod(0o600):
    FAIL lock: a second taker waits and times out while the first holds it: got taken
    FAIL real_home comes from the system, not HOME or USERPROFILE: got the temp folder HOME was set to, want the profile folder
    FAIL make_private then is_private: the file is the user's alone
"""
import errno
import ntpath
import os
import posixpath
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sandbox  # noqa: E402
from plasma import sysutil  # noqa: E402

FAILS = []
NOT_RUN = []
LOOKED = [0]


def check(cond, msg):
    LOOKED[0] += 1
    if not cond:
        FAILS.append(msg)
        print("FAIL " + msg)


def privilege_error():
    """The OSError Windows raises for a symbolic link without SeCreateSymbolicLinkPrivilege, on any host."""
    e = OSError(errno.EPERM, "A required privilege is not held by the client")
    try:
        e.winerror = 1314
    except AttributeError:
        e = OSError(None, "A required privilege is not held by the client", None, 1314)
    return e


class Patched:
    """os.<name> replaced for the block."""

    def __init__(self, name, fn):
        self.name, self.fn = name, fn

    def __enter__(self):
        self.old = getattr(os, self.name)
        setattr(os, self.name, self.fn)

    def __exit__(self, *a):
        setattr(os, self.name, self.old)


def t_lock(tmp):
    path = os.path.join(tmp, "lock")
    holder = subprocess.Popen([sys.executable, "-c", (
        "import sys, time; sys.path.insert(0, %r)\n"
        "from plasma import sysutil\n"
        "with sysutil.lock(%r, timeout=5):\n"
        "    print('held', flush=True)\n"
        "    time.sleep(3)\n") % (ROOT, path)], stdout=subprocess.PIPE, text=True)
    try:
        check(holder.stdout.readline().strip() == "held", "lock: the holder process took the lock")
        t0 = time.monotonic()
        try:
            with sysutil.lock(path, timeout=0.5):
                got = "taken"
        except TimeoutError:
            got = "timeout"
        check(got == "timeout", "lock: a second taker waits and times out while the first holds it: got %s" % got)
        check(time.monotonic() - t0 < 2.5, "lock: the timeout is kept")
        try:
            with sysutil.lock(path, timeout=None):
                got = "taken after %.1fs" % (time.monotonic() - t0)
        except Exception as e:
            got = "%s: %s" % (type(e).__name__, e)
        check(got.startswith("taken after") and float(got.split()[-1][:-1]) > 1.5,
              "lock(timeout=None) waits for the holder without a limit: got %s" % got)
    finally:
        holder.wait(10)
    with sysutil.lock(path, timeout=2):
        with open(os.path.join(tmp, "inside"), "w") as f:
            f.write("x")
    check(os.path.exists(os.path.join(tmp, "inside")), "lock: free once the holder ended")
    # Only "another holder" is waited for: any other failure of the lock call is raised at once, not blamed on another sync after
    # the whole timeout (Sonnet's review of 10.4). Red before: "lock: an EBADF from the lock call is raised at once: got TimeoutError".
    real_take = sysutil._take

    def broken(f):
        raise OSError(errno.EBADF, "Bad file descriptor")
    sysutil._take = broken
    try:
        try:
            with sysutil.lock(path, timeout=0.3):
                got = "taken"
        except TimeoutError:
            got = "TimeoutError"
        except OSError as e:
            got = "OSError %d" % e.errno
    finally:
        sysutil._take = real_take
    check(got == "OSError %d" % errno.EBADF, "lock: an EBADF from the lock call is raised at once: got %s" % got)


def sleeper():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])


def t_pid_alive(tmp):
    check(sysutil.pid_alive(os.getpid()), "pid_alive: this process is alive")
    child = sleeper()
    try:
        check(sysutil.pid_alive(child.pid), "pid_alive: a running child is alive")
        time.sleep(0.3)
        code = child.poll()
        check(code is None, "pid_alive: the child still runs after it was asked about: got exit code %s" % code)
    finally:
        sandbox.deliberate_kill("test_sysutil pid_alive: the sleeping child")
        child.kill()
        child.wait()
    check(not sysutil.pid_alive(child.pid), "pid_alive: an ended child is not alive")
    check(not sysutil.pid_alive(0x3FFFFFF0), "pid_alive: a pid no process has is not alive")
    for bad in (0, -1, True, 2 ** 32 + os.getpid(), 2 ** 64):
        try:
            got = sysutil.pid_alive(bad)
        except Exception as e:
            got = type(e).__name__
        check(got is False, "pid_alive(%r) is False, outside the pid range: got %r" % (bad, got))
    if os.name != "nt":
        z = subprocess.Popen(["sleep", "30"])
        sandbox.deliberate_kill("test_sysutil pid_alive: a child left a zombie")
        z.kill()
        time.sleep(0.5)
        try:
            check(not sysutil.pid_alive(z.pid), "pid_alive: a zombie (ended, not reaped) is not alive")
        finally:
            z.wait()


def t_pid_gone(tmp):
    """A process that ends and is reaped between pid_alive's two looks: os.kill found it, /proc no longer has it. Red before the fix:
      FAIL pid_alive: gone before its /proc file is opened is not alive: got True
      FAIL pid_alive: gone before its /proc file is read is not alive: got True
    A /proc mounted with hidepid lacks another user's live process too, so os.kill is asked again. Red before that:
      FAIL pid_alive: another user's process that /proc hides is alive: got False"""
    keep = sysutil.WINDOWS, sysutil.find_program, os.kill, os.path.isdir
    try:
        sysutil.WINDOWS, sysutil.find_program = False, lambda name: None
        found, gone, refused = None, ProcessLookupError(), PermissionError()
        for label, error, proc, kills, want in (  # kills: what os.kill answers, look by look
                ("gone before its /proc file is opened is not alive", FileNotFoundError(), True, (found, gone), False),
                ("gone before its /proc file is read is not alive", ProcessLookupError(), True, (found, gone), False),
                ("another user's, gone before its /proc file is opened, is not alive", FileNotFoundError(), True, (refused, gone), False),
                ("another user's process that /proc hides is alive", FileNotFoundError(), True, (refused, refused), True),
                ("a system without /proc, and no ps to ask, stays alive", FileNotFoundError(), False, (found, found), True)):
            def fake_open(*a, **k):
                raise error

            def fake_kill(pid, sig, answers=iter(kills)):
                answer = next(answers)
                if answer:
                    raise answer
            sysutil.open, os.path.isdir, os.kill = fake_open, lambda p: proc, fake_kill
            got = sysutil.pid_alive(4242)
            check(got is want, "pid_alive: %s: got %r" % (label, got))
        del sysutil.open
        os.kill, os.path.isdir = keep[2:]
        if sys.platform.startswith("linux"):  # the same against the real /proc
            check(not sysutil.pid_alive(0x3FFFFFF0), "pid_alive: a pid the real /proc does not have is not alive")
    finally:
        sysutil.WINDOWS, sysutil.find_program, os.kill, os.path.isdir = keep
        vars(sysutil).pop("open", None)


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


def t_group(tmp):
    for label, linger in (("a running parent", 60), ("a parent that already ended", 0)):
        parent = sysutil.spawn_group([sys.executable, "-c", GRANDCHILD % linger], stdout=subprocess.PIPE, text=True)
        grandchild = int(parent.stdout.readline())
        if not linger:
            parent.wait(10)
        check(sysutil.pid_alive(grandchild), "kill_group, %s: the grandchild runs before the kill" % label)
        sandbox.deliberate_kill("test_sysutil kill_group: the group of %s" % label)
        sysutil.kill_group(parent)
        parent.wait(10)
        deadline = time.monotonic() + 10
        while sysutil.pid_alive(grandchild) and time.monotonic() < deadline:
            time.sleep(0.1)
        alive = sysutil.pid_alive(grandchild)
        if alive:
            sandbox.deliberate_kill("test_sysutil kill_group: a grandchild the group kill missed")
            subprocess.run(["taskkill", "/F", "/PID", str(grandchild)] if os.name == "nt" else ["kill", "-9", str(grandchild)])
        check(not alive, "kill_group, %s: the grandchild ends with the group" % label)

    class Stub:
        pid = 0
    try:
        sysutil.kill_group(Stub())
        got = "no error"
    except ValueError:
        got = "ValueError"
    check(got == "ValueError", "kill_group refuses pid 0 (it names this process's own group): got %s" % got)
    if os.name == "nt":
        grew = handle_growth()
        check(grew < 5, "spawn_group then wait, 25 times, leaks no job handle: the process gained %d handles" % grew)


def t_real_home(tmp):
    before = sysutil.real_home()
    check(bool(before) and os.path.isdir(before), "real_home names a directory: got %r" % before)
    saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH")}
    try:
        for k in saved:
            os.environ[k] = tmp
        after = sysutil.real_home()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    check(after == before, "real_home comes from the system, not HOME or USERPROFILE: got %r, want %r" % (after, before))


INSIDE = [
    # (path, root, pathmod, want)
    ("/a/b/c", "/a/b", posixpath, True),
    ("/a/b", "/a/b", posixpath, True),
    ("/a/bc", "/a/b", posixpath, False),
    ("/A/b", "/a", posixpath, False),
    ("/a/b/../../etc", "/a/b", posixpath, False),
    ("C:\\Src\\A\\x", "c:\\src\\a", ntpath, True),
    ("C:/Src/A/x", "C:\\Src\\A", ntpath, True),
    ("C:\\a\\bc", "C:\\a\\b", ntpath, False),
    ("D:\\x", "C:\\a", ntpath, False),
    ("D:\\a\\x", "C:\\a", ntpath, False),
    ("\\\\srv\\share\\x", "C:\\a", ntpath, False),
    # the spellings Windows resolves to the same file (security review of 10.2): each was False while the path is inside
    ("\\\\?\\C:\\a\\credentials\\secret.txt", "C:\\a\\credentials", ntpath, True),
    ("C:\\a\\credentials\\secret.txt", "\\\\?\\C:\\a\\credentials", ntpath, True),
    ("C:\\a\\credentials \\new.txt", "C:\\a\\credentials", ntpath, True),
    ("C:\\a.\\b", "C:\\a", ntpath, True),
    ("C:\\a. .\\b", "C:\\a", ntpath, True),
    ("\\\\SRV\\Share\\a", "\\\\srv\\share", ntpath, True),
    ("\\\\?\\UNC\\srv\\share\\a", "\\\\srv\\share", ntpath, True),
    ("\\\\srv\\share", "\\\\srv\\share", ntpath, True),
    ("\\\\srv\\other\\a", "\\\\srv\\share", ntpath, False),
    ("C:\\a\\..\\b", "C:\\a", ntpath, False),
    ("C:\\", "C:\\", ntpath, True),
    ("C:\\x", "C:\\", ntpath, True),
    # an alternate data stream (`file:stream`) is refused, whichever side carries it
    ("C:\\a:ads", "C:\\a", ntpath, ValueError),
    ("C:\\a\\x:ads", "C:\\a", ntpath, ValueError),
    ("C:\\a\\x", "C:\\a:ads", ntpath, ValueError),
]

# Every spelling Windows gives one path (round 1 and round 2 of the security review): each row is a way to write a path, and
# every spelling of a name must give the one canonical form. A new spelling is one row.
#   (label, how to write a drive path "C:\\rest", how to write a UNC path "\\\\srv\\share\\rest")
SPELLINGS = [
    ("plain", lambda d, r: "%s:\\%s" % (d, r), lambda r: "\\\\srv\\share\\%s" % r),
    ("forward slashes", lambda d, r: "%s:/%s" % (d, r.replace("\\", "/")), lambda r: "//srv/share/" + r.replace("\\", "/")),
    ("upper case", lambda d, r: ("%s:\\%s" % (d, r)).upper(), lambda r: ("\\\\srv\\share\\%s" % r).upper()),
    ("\\\\?\\ prefix", lambda d, r: "\\\\?\\%s:\\%s" % (d, r), lambda r: "\\\\?\\UNC\\srv\\share\\%s" % r),
    ("\\\\?\\ prefix, lower-case unc", lambda d, r: "\\\\?\\%s:\\%s" % (d.lower(), r), lambda r: "\\\\?\\unc\\srv\\share\\%s" % r),
    ("\\\\.\\ prefix", lambda d, r: "\\\\.\\%s:\\%s" % (d, r), lambda r: "\\\\.\\UNC\\srv\\share\\%s" % r),
    ("\\\\.\\ prefix, lower-case unc", lambda d, r: "\\\\.\\%s:\\%s" % (d, r), lambda r: "\\\\.\\unc\\srv\\share\\%s" % r),
    ("//?/ prefix", lambda d, r: "//?/%s:/%s" % (d, r.replace("\\", "/")), lambda r: "//?/UNC/srv/share/" + r.replace("\\", "/")),
    ("trailing separator", lambda d, r: "%s:\\%s\\" % (d, r), lambda r: "\\\\srv\\share\\%s\\" % r),
    ("trailing dots and spaces", lambda d, r: "%s:\\%s. ." % (d, r), lambda r: "\\\\srv\\share\\%s. ." % r),
    ("a doubled separator", lambda d, r: "%s:\\\\%s" % (d, r), lambda r: "\\\\srv\\share\\\\%s" % r),
]
# (root rest, path rest, inside?) under C: and under \\srv\share; "" is the drive or share root itself
NAMES = [
    ("a\\credentials", "a\\credentials\\secret.txt", True),
    ("a\\credentials", "a\\credentials", True),
    ("", "a\\credentials", True),
    ("a\\credentials", "a\\credentialsx\\s", False),
    ("a\\credentials", "a\\other", False),
]


def t_spellings(tmp):
    looked = 0
    for name, drive, unc in SPELLINGS:
        for _, drive2, unc2 in SPELLINGS:
            for root_rest, path_rest, want in NAMES:
                for kind, root, path in (("drive", drive("C", root_rest) if root_rest else drive("C", ""), drive2("C", path_rest)),
                                         ("unc", unc(root_rest) if root_rest else unc(""), unc2(path_rest))):
                    if not root_rest and name.startswith("trailing dots"):
                        continue  # "C:\\. ." is not a spelling of the root
                    looked += 1
                    try:
                        got = sysutil.is_inside(path, root, pathmod=ntpath)
                    except Exception as e:
                        got = "%s: %s" % (type(e).__name__, e)
                    if got is not want:
                        check(False, "is_inside(%r, %r) [%s]: got %r, want %r" % (path, root, kind, got, want))
    for _, drive, unc in SPELLINGS:
        for got, want in ((sysutil.canonical(drive("C", "a\\credentials"), ntpath), "c:\\a\\credentials"),
                          (sysutil.canonical(unc("a\\credentials"), ntpath), "\\\\srv\\share\\a\\credentials")):
            check(got == want, "canonical(...) is one form: got %r, want %r" % (got, want))
    check(looked > 1000, "the spelling table looked at %d pairs" % looked)


# A path naming an alternate data stream raises wherever the stream sits: inside the root, on the root itself, on an ancestor, on a
# sibling or outside. Checked with ntpath and, on Windows, on the host too (os.path.realpath turns `C:\\a:ads` into `a:ads` there).
STREAMS = [
    ("C:\\a\\x:ads", "C:\\a"),
    ("C:\\a:ads", "C:\\a"),
    ("C:\\a:ads:$DATA", "C:\\a"),
    ("C:\\b:x", "C:\\a"),
    ("C:\\:x", "C:\\a\\b"),
    ("D:\\b:x", "C:\\a"),
    ("C:\\a\\x", "C:\\a:ads"),
    ("C:\\a\\x", "C:\\b:x"),
    ("\\\\srv\\share\\a:x", "\\\\srv\\share\\a"),
]


def t_streams(tmp):
    for path, root in STREAMS:
        for mod in (ntpath, None) if os.name == "nt" else (ntpath,):
            try:
                got = sysutil.is_inside(path, root, pathmod=mod)
            except ValueError:
                got = ValueError
            except Exception as e:
                got = "%s: %s" % (type(e).__name__, e)
            check(got is ValueError, "is_inside(%r, %r) on %s raises for a stream: got %r"
                  % (path, root, mod.__name__ if mod else "the host", got))


def t_inside(tmp):
    for path, root, mod, want in INSIDE:
        try:
            got = sysutil.is_inside(path, root, pathmod=mod)
        except Exception as e:
            got = type(e)
            if want is not ValueError or got is not ValueError:
                check(False, "is_inside raised for %s under %s: %s: %s" % (path, root, type(e).__name__, e))
                continue
        check(got is want, "is_inside(%r, %r) on %s: got %r, want %r" % (path, root, mod.__name__, got, want))
    sub = os.path.join(tmp, "in", "x")
    os.makedirs(sub)
    check(sysutil.is_inside(sub, tmp), "is_inside on the host: a real subfolder")
    check(not sysutil.is_inside(tmp, sub), "is_inside on the host: the parent is not inside the child")


U = "S-1-5-21-1-2-3-1001"
SDDL = [
    # (security descriptor as SDDL, private for user U?)
    ("O:%sD:P(A;;FA;;;%s)" % (U, U), True),
    ("O:%sD:PAI(A;;FA;;;%s)(D;;FA;;;WD)" % (U, U), True),
    ("O:%sD:P(A;;FA;;;%s)(XA;;FR;;;WD;(Member_of {SID(BA)}))" % (U, U), False),
    ("O:%sD:P(A;;FA;;;%s)(OA;;FR;;;WD)" % (U, U), False),
    ("O:%sD:P(A;;FA;;;%s)(ZA;;FR;;;WD;(x == 1))" % (U, U), False),
    ("O:%sD:P(A;;FA;;;%s)(A;;FR;;;SY)" % (U, U), False),
    ("O:BAD:P(A;;FA;;;%s)" % U, False),
    ("D:P(A;;FA;;;%s)" % U, False),
    ("O:%sD:" % U, False),
    ("O:%sD:NO_ACCESS_CONTROL" % U, False),
    # Not protected: the folder's ACEs flow in later, so the file is not the user's alone (Neon's review of 10.4). Red before:
    # "_sddl_private('O:...D:(A;;FA;;;...)'): got True, want False" and the same for D:AI(...ID...).
    ("O:%sD:(A;;FA;;;%s)" % (U, U), False),
    ("O:%sD:AI(A;ID;FA;;;%s)" % (U, U), False),
]


def t_private_sddl(tmp):
    # A trustee written as an alias: the built-in Administrator (RID 500, a GitHub Windows runner's account) is `LA` in SDDL.
    # Red before (the alias compared as text; and _sddl_private took no resolver): on windows-latest
    #   FAIL make_private then is_private: the file is the user's alone  (sddl O:LAD:P(A;;FA;;;LA), user S-1-5-21-...-500)
    alias = {"LA": U}.get
    for sddl, want in (("O:LAD:P(A;;FA;;;LA)", True), ("O:LAD:P(A;;FA;;;LA)(A;;FR;;;WD)", False)):
        try:
            got = sysutil._sddl_private(sddl, U, lambda t: alias(t, t))
        except Exception as e:
            got = type(e).__name__
        check(got is want, "_sddl_private(%r) with LA meaning the user: got %r, want %r" % (sddl, got, want))
    check(sysutil._sddl_private("O:LAD:P(A;;FA;;;LA)", U) is False, "_sddl_private: an alias is no SID without a resolver")
    if os.name == "nt":
        check(sysutil._win_sid_text("LA").endswith("-500") and sysutil._win_sid_text("SY") == "S-1-5-18",
              "_win_sid_text: LA is the RID 500 account and SY is S-1-5-18: got %r, %r"
              % (sysutil._win_sid_text("LA"), sysutil._win_sid_text("SY")))
        check(sysutil._win_sid_text(sysutil._win_user_sid()) == sysutil._win_user_sid(), "_win_sid_text: a SID string is itself")
    for sddl, want in SDDL:
        try:
            got = sysutil._sddl_private(sddl, U)
        except Exception as e:
            got = type(e).__name__
        check(got is want, "_sddl_private(%r): got %r, want %r" % (sddl, got, want))
    if os.name == "nt":
        path = os.path.join(tmp, "callback")
        os.close(sysutil.create_private(path))
        sid = sysutil._win_user_sid()
        sysutil._win_set_sddl(path, "O:%sD:P(A;;FA;;;%s)(XA;;FR;;;WD;(Member_of {SID(BA)}))" % (sid, sid))
        check(not sysutil.is_private(path), "is_private on Windows: a callback ACE granting Everyone is not private")
    else:
        target = os.path.join(tmp, "real")
        os.close(sysutil.create_private(target))
        link = os.path.join(tmp, "link")
        os.symlink(target, link)
        check(not sysutil.is_private(link), "is_private refuses a symbolic link, even to a private file")


def t_private(tmp):
    path = os.path.join(tmp, "secret")
    with open(path, "w") as f:
        f.write("x")
    if os.name != "nt":
        os.chmod(path, 0o644)
    check(not sysutil.is_private(path), "is_private: a file made with the default permissions is not private")
    sysutil.make_private(path)
    check(sysutil.is_private(path), "make_private then is_private: the file is the user's alone")
    with open(path) as f:
        check(f.read() == "x", "make_private keeps the file readable by its owner")
    p2 = os.path.join(tmp, "secret2")
    os.close(sysutil.create_private(p2))
    check(sysutil.is_private(p2), "create_private makes a private file")
    if os.name != "nt":
        check((os.stat(p2).st_mode & 0o777) == 0o600, "a private file is 0600 on POSIX: got %o" % (os.stat(p2).st_mode & 0o777))
    else:
        os.chmod(path, 0o600)
        p3 = os.path.join(tmp, "secret3")
        with open(p3, "w") as f:
            f.write("z")
        os.chmod(p3, 0o600)
        check(not sysutil.is_private(p3), "is_private on Windows reads the ACL, not os.chmod's read-only bit")


def t_symlink(tmp):
    target = os.path.join(tmp, "target")
    os.makedirs(target)
    link = os.path.join(tmp, "nolink")

    def refused(*a, **k):
        raise privilege_error()

    with Patched("symlink", refused):
        try:
            sysutil.symlink(target, link)
            got = "no error"
        except sysutil.SymlinkError as e:
            got = str(e)
        except OSError as e:
            got = "OSError: %s" % e
        check("Developer Mode" in got and "Settings > System > For developers" in got,
              "symlink without the privilege: got %s, want SymlinkError naming Developer Mode" % got)
        check(not os.path.lexists(link), "symlink without the privilege leaves nothing at the link (no junction, no copy)")
        check(sysutil.can_symlink() is False, "can_symlink is False where a link is refused")
    able = sysutil.can_symlink()
    if not able:
        if os.environ.get("CI"):
            check(False, "can_symlink is True on the CI runners")
        else:
            NOT_RUN.append("a real symbolic link: this machine may not make one (on Windows, Developer Mode is off)")
        return
    dlink = os.path.join(tmp, "dlink")
    sysutil.symlink(target, dlink)
    check(os.path.islink(dlink) and os.path.isdir(dlink), "symlink to a folder is a real symbolic link that resolves")
    fpath = os.path.join(target, "f.txt")
    with open(fpath, "w") as f:
        f.write("f")
    flink = os.path.join(tmp, "flink")
    sysutil.symlink(fpath, flink)
    check(os.path.islink(flink) and os.path.isfile(flink), "symlink to a file is a real symbolic link that resolves")
    rlink = os.path.join(tmp, "rlink")
    sysutil.symlink("target", rlink)
    check(os.path.islink(rlink) and os.path.isdir(rlink), "a relative link to a folder resolves from the link's folder")


def t_rmtree(tmp):
    """A folder with a read-only file, as git's objects are, is gone: Windows refuses to delete one, and shutil.rmtree(ignore_errors=True)
    left the folder and said nothing. Red with that call as rmtree: "FAIL rmtree, ignore_errors=True: a folder with a read-only file
    is still there". What cannot be removed raises, or is left in silence when errors are ignored."""
    for ignore in (False, True):
        d = os.path.join(tmp, "tree-%s" % ignore)
        os.makedirs(os.path.join(d, "objects"))
        blob = os.path.join(d, "objects", "blob")
        open(blob, "w").close()
        os.chmod(blob, 0o444)
        try:
            sysutil.rmtree(d, ignore_errors=ignore)
        except OSError as e:
            check(False, "rmtree, ignore_errors=%s: raised %r" % (ignore, e))
        check(not os.path.exists(d), "rmtree, ignore_errors=%s: a folder with a read-only file is still there" % ignore)
    try:
        sysutil.rmtree(d)
        check(False, "rmtree of a missing folder: want FileNotFoundError, got nothing")
    except FileNotFoundError:
        check(True, "")
    sysutil.rmtree(d, ignore_errors=True)


def t_rmtree_link(tmp):
    """A tree with a link to a folder outside it is gone, and the outside folder keeps its file, content and modes. On Windows the link
    is read-only, a junction and then a symbolic link: its removal is refused, so rmtree's lift runs on the link. Python 3.11 to 3.14
    change the mark of the link itself there. Red with lift on os.path.realpath(p): "FAIL rmtree of a tree with a junction: the outside
    folder changed: got (33060, 16895, 'kept'), want (33060, 16749, 'kept')". Red with a lift
    that skips symbolic links: "FAIL rmtree of a tree with a symbolic link: raised PermissionError"."""
    outside = os.path.join(tmp, "outside")
    blob = os.path.join(outside, "blob")
    os.mkdir(outside)
    with open(blob, "w") as fh:
        fh.write("kept")
    os.chmod(blob, 0o444)
    kinds = [("symbolic link", sysutil.symlink)]
    if sysutil.WINDOWS:
        import _winapi
        os.chmod(outside, 0o555)
        if not sysutil.can_symlink():
            NOT_RUN.append("rmtree of a tree with a read-only symbolic link: this machine may not make one (Developer Mode is off)")
            kinds = []
        kinds.insert(0, ("junction", _winapi.CreateJunction))

    def state():
        with open(blob) as fh:
            return os.stat(blob).st_mode, os.stat(outside).st_mode, fh.read()
    before = state()
    for kind, make in kinds:
        d = os.path.join(tmp, "tree-" + kind)
        link = os.path.join(d, "link")
        os.mkdir(d)
        make(outside, link)
        if sysutil.WINDOWS:
            os.chmod(link, 0o444)
        try:
            sysutil.rmtree(d)
        except OSError as e:
            check(False, "rmtree of a tree with a %s: raised %s" % (kind, type(e).__name__))
        check(not os.path.lexists(d), "rmtree of a tree with a %s: it is still there" % kind)
        after = state()
        check(after == before, "rmtree of a tree with a %s: the outside folder changed: got %r, want %r" % (kind, after, before))
    sysutil.rmtree(outside)


def t_interpreter(tmp):
    exe = sysutil.interpreter()
    check(os.path.isabs(exe) and os.path.isfile(exe), "interpreter is an absolute path to a file: got %r" % exe)
    r = subprocess.run([exe, "-c", "import sys; print(sys.version_info[0])"], capture_output=True, text=True)
    check(r.stdout.strip() == "3", "interpreter runs Python 3: got %r" % r.stdout)


RULES = [
    ("/srv/a/plasma", False, "//srv/a/plasma"),
    ("C:\\src\\a\\plasma", True, "//c/src/a/plasma"),
    ("C:/src/a/plasma/", True, "//c/src/a/plasma"),
    ("D:\\x", True, "//d/x"),
    # `..`, doubled separators and the \\?\ prefix normalised on both branches (review of 10.2)
    ("/srv/a/../b", False, "//srv/b"),
    ("/srv//a/", False, "//srv/a"),
    ("//srv/a", False, "//srv/a"),
    ("C:\\src\\..\\a", True, "//c/a"),
    ("C:\\src\\\\a", True, "//c/src/a"),
    ("\\\\?\\C:\\src\\a", True, "//c/src/a"),
]


def t_rule_path(tmp):
    for path, windows, want in RULES:
        got = sysutil.rule_path(path, windows=windows)
        check(got == want, "rule_path(%r, %s): got %r, want %r" % (path, "windows" if windows else "posix", got, want))
        check(got.startswith("//") and not got.startswith("///"), "rule_path(%r) starts with exactly // (never /c/...): got %r" % (path, got))
    for bad in ("/srv/a", "\\\\srv\\share\\a", "a\\b"):
        try:
            got = sysutil.rule_path(bad, windows=True)
        except ValueError:
            got = "ValueError"
        check(got == "ValueError", "rule_path(%r, windows) refuses a path with no drive letter: got %r" % (bad, got))
    for bad in ("c/src/a", "", "src"):
        try:
            got = sysutil.rule_path(bad, windows=False)
        except ValueError:
            got = "ValueError"
        check(got == "ValueError", "rule_path(%r, posix) refuses a relative path: got %r" % (bad, got))
    here = sysutil.rule_path(ROOT)
    check(here.startswith("//"), "rule_path on the host gives the // form: got %r" % here)


def main():
    for t in (t_lock, t_pid_alive, t_pid_gone, t_group, t_real_home, t_inside, t_streams, t_spellings, t_private_sddl, t_private, t_symlink, t_rmtree, t_rmtree_link, t_interpreter, t_rule_path):
        tmp = sandbox.mkdtemp("sysutil-")
        try:
            t(tmp)
        except Exception as e:
            check(False, "%s raised %s: %s" % (t.__name__, type(e).__name__, e))
    sandbox.cleanup()
    check(LOOKED[0] > 30, "the checks looked at something")
    print("%d checks, %d FAIL" % (LOOKED[0], len(FAILS)))
    if FAILS:
        return 1
    if NOT_RUN:
        for n in NOT_RUN:
            print("NOT RUN, NOT ARMED: " + n)
        return 77
    return 0


if __name__ == "__main__":
    sys.exit(main())
