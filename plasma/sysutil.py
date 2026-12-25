"""Every operating-system-specific thing plasma does, done the same way on Linux, Windows and macOS.

The rest of plasma calls these instead of fcntl, pwd, os.kill, os.symlink or a text-mode write (scripts/dev/posix_calls.py refuses
a new raw call outside this module and apex's own sysutil, in its repository). Imports only the standard library, so the test
runner and a toy root can import it on any system.

- lock: an exclusive lock on a file, given up after `timeout` seconds (fcntl.flock; msvcrt.locking on Windows).
- pid_alive: whether a live process has a pid, without signalling it (os.kill(pid, 0) on Windows terminates the process).
- spawn_group / kill_group: a process started in a group of its own (a new session on POSIX, a job object on Windows), and the
  kill of everything in it, a grandchild whose parent already ended included, through the handle the caller holds.
- real_home: the user's home from the system's account database, never from HOME or USERPROFILE.
- canonical / is_inside: the one spelling of a path every comparison uses (prefixes, case, trailing dots and separators), and
  containment by whole components on it, False across drives.
- is_private / make_private / create_private: a file the user alone can read (mode 0600 on POSIX; on Windows a protected ACL whose one entry is the
  user's SID, since os.chmod only sets the read-only bit there).
- symlink / can_symlink: a real symbolic link on every system. On Windows without the privilege (Developer Mode off and not an
  administrator) SymlinkError says how to turn Developer Mode on; nothing stands in for the link: agy follows no junction and a copy
  goes stale.
- rmtree: a folder removed with the read-only files git leaves in it.
- interpreter: the running Python's absolute path, for command lines plasma writes.
- rule_path: an absolute path in the form a Claude Code permission rule matches it (`//srv/a`, `//c/src/a`; `/c/...` is void).
"""
import contextlib
import errno
import ntpath
import os
import posixpath
import re
import shutil
import signal as signal_mod
import stat
import subprocess
import sys
import tempfile
import threading
import time
import weakref

WINDOWS = os.name == "nt"
LINUX = sys.platform.startswith("linux")

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes
else:
    import fcntl
    import pwd
    import signal

DEV_MODE = ("Windows refused to make a symbolic link: plasma needs Developer Mode. Turn it on in Settings > System > For developers "
            "> Developer Mode, then run the command again.")
ERROR_PRIVILEGE_NOT_HELD = 1314
# The signals that ask a run to stop, for a handler that undoes what it made. Windows has no SIGHUP: a closed console ends the
# process with nothing Python can catch.
def stop_signals():
    """The signals that ask a run to stop on this platform, read when called (a suite that fakes Windows sets WINDOWS after import)."""
    return (signal_mod.SIGTERM, signal_mod.SIGINT) + (() if WINDOWS else (signal_mod.SIGHUP,))


STOP_SIGNALS = stop_signals()
PR_SET_PDEATHSIG = 1  # linux/prctl.h


class SymlinkError(OSError):
    """A symbolic link Windows refused for want of the privilege; the message says how to turn Developer Mode on."""


@contextlib.contextmanager
def lock(path, timeout=60):
    """`path` locked for this process for the block; TimeoutError after `timeout` seconds of another holder (None: no limit)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a+b") as f:
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            try:
                _take(f)
                break
            except OSError as e:
                if not _held_elsewhere(e):
                    raise  # EBADF, ENOLCK and the like: no other holder to wait for
                if deadline is not None and time.monotonic() > deadline:
                    raise TimeoutError("another process still holds %s after %ss" % (path, timeout))
                time.sleep(0.1)
        try:
            yield
        finally:
            _give(f)


def _held_elsewhere(e):
    """Whether a failed lock call means another process holds the lock: flock's EWOULDBLOCK (BlockingIOError) on POSIX;
    msvcrt.locking's EACCES (PermissionError) or EDEADLOCK on Windows."""
    if isinstance(e, BlockingIOError):
        return True
    return WINDOWS and (isinstance(e, PermissionError) or e.errno in (errno.EACCES, errno.EDEADLOCK))


def _take(f):
    if WINDOWS:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _give(f):
    if WINDOWS:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(f, fcntl.LOCK_UN)


def pid_alive(pid):
    """Whether a live process has this pid. Sends no signal. False for a value outside the system's pid range (Windows would wrap a
    larger one to 32 bits) and, on POSIX, for a zombie (ended, not yet reaped)."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0 or pid > (0xFFFFFFFF if WINDOWS else 0x7FFFFFFF):
        return False
    if WINDOWS:
        return _win_pid_alive(pid)
    return _exists(pid) and not _zombie(pid)


def _exists(pid):
    try:
        os.kill(pid, 0)  # POSIX signal 0 checks existence only; never reached on Windows, where it terminates
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def _zombie(pid):
    """Whether the process os.kill has just found has ended: a zombie, or one reaped since."""
    try:
        with open("/proc/%d/stat" % pid, "rb") as f:
            return f.read().rsplit(b")", 1)[1].split()[0] == b"Z"
    except (FileNotFoundError, ProcessLookupError):
        if os.path.isdir("/proc/self"):
            return not _exists(pid)  # a /proc mounted with hidepid lacks another user's live process too
    except OSError:
        pass
    # macOS has no /proc. Without an answer the process is not called a zombie: pid_alive stays True, so nothing ends or forgets it
    ps = find_program("ps")
    try:
        r = subprocess.run([ps, "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, encoding="utf-8", errors="replace") if ps else None
    except OSError:
        return False
    return bool(r) and r.stdout.strip().startswith("Z")


def _die_with_parent(parent):
    """A `preexec_fn`: the child gets KILL when process `parent` ends, however it ends (a SIGKILL included, which nothing in `parent` can
    answer). Linux's prctl; elsewhere nothing is set."""
    def prepare():
        if sys.platform.startswith("linux"):
            import ctypes as c  # the module's own `ctypes` exists only where WINDOWS was true at import
            libc = c.CDLL(None)
            libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL)
            if os.getppid() != parent:  # the parent was already gone before the call above
                os.kill(os.getpid(), signal.SIGKILL)
    return prepare


def _kill_on_close(k32, job):
    """The job `job` ends every process in it when its last handle closes, which is when the process that holds it ends, however it ends."""
    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
    info = Extended()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    return bool(k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)))  # JobObjectExtendedLimitInformation


def spawn_group(argv, die_with_parent=False, own_console=True, **popen):
    """subprocess.Popen(argv, **popen) in a group of its own, for kill_group: a new session on POSIX; on Windows a new job object
    the process joins while it is still suspended, so everything it ever starts is in the job, even after it exits. With
    `die_with_parent` the group ends when this process does, however it ends: the parent-death signal on Linux (a preexec_fn, which
    only POSIX has), the job's kill-on-close on Windows (the job's handle dies with us); on macOS nothing. With `own_console` False
    the child stays in this terminal's foreground group (a Ctrl-C reaches it, as for any child): on POSIX that is a plain Popen, no
    session of its own; on Windows the job is still made (a kill ends the whole tree: a claude behind a .cmd is two processes)."""
    if os.name != "nt":  # the host's own, never the WINDOWS flag: a suite that fakes Windows on Linux has no ctypes
        if die_with_parent:
            popen["preexec_fn"] = _die_with_parent(os.getpid())
        return subprocess.Popen(argv, start_new_session=own_console, **popen)
    flags = popen.pop("creationflags", 0) | (subprocess.CREATE_NEW_PROCESS_GROUP if own_console else 0) | 0x00000004  # CREATE_SUSPENDED
    proc = subprocess.Popen(argv, creationflags=flags, **popen)
    k32, ntdll = _kernel32(), ctypes.WinDLL("ntdll")
    ntdll.NtResumeProcess.restype = wintypes.LONG
    ntdll.NtResumeProcess.argtypes = (wintypes.HANDLE,)
    # the suspended process cannot end, so its pid cannot be reused before this handle is open
    h = k32.OpenProcess(0x0001 | 0x0100 | 0x0800, False, proc.pid)  # TERMINATE | SET_QUOTA | SUSPEND_RESUME
    if not h:
        proc.kill()
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        job = k32.CreateJobObjectW(None, None)
        if not job or not k32.AssignProcessToJobObject(job, h) or (die_with_parent and not _kill_on_close(k32, job)):
            err = ctypes.get_last_error()
            if job:
                k32.CloseHandle(job)
            k32.TerminateProcess(h, 1)
            raise ctypes.WinError(err)
        status = ntdll.NtResumeProcess(h)
        if status != 0:
            try:
                k32.TerminateJobObject(job, 1)
            finally:
                k32.CloseHandle(job)
            raise OSError("NtResumeProcess failed: NTSTATUS 0x%08x" % (status & 0xFFFFFFFF))
        proc.sysutil_job = [job, threading.Lock()]
        weakref.finalize(proc, _close_job, proc.sysutil_job)  # a group never killed still frees its job once the Popen is gone
    finally:
        k32.CloseHandle(h)
    return proc


def kill_group(proc):
    """Ends `proc` (from spawn_group) and everything in its group, through what the caller holds (the job on Windows, the session's
    group id on POSIX), never a bare pid it looked up. No error when it is already gone. Kill before reaping `proc` on POSIX: once
    the leader is reaped and its whole group has ended, the group id is free for another process."""
    if not isinstance(getattr(proc, "pid", None), int) or proc.pid <= 0:
        raise ValueError("kill_group needs a process from spawn_group, not pid %r (0 or less names this process's own group)"
                         % getattr(proc, "pid", None))
    if os.name != "nt":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return
    job = getattr(proc, "sysutil_job", None)
    if job is not None:
        with job[1]:
            h = job[0]
            job[0] = None
        if h:
            k32 = _kernel32()
            try:
                k32.TerminateJobObject(h, 1)
            finally:
                k32.CloseHandle(h)
    else:
        proc.kill()


def signal_group(proc, sig):
    """Passes `sig` on to `proc` (from spawn_group) and its group; no error when it is gone. POSIX: that signal to the group. Windows
    has no signals to send: INT is a Ctrl-Break to the group's console, and any other (TERM, the one that asks to end) ends the whole
    job, as kill_group does."""
    if os.name != "nt":
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            pass
        return
    if sig == signal_mod.SIGINT:  # only a child that has a console group of its own can be told, and that is the child of a headless run
        try:
            os.kill(proc.pid, signal_mod.CTRL_BREAK_EVENT)
        except OSError:
            pass
        return
    kill_group(proc)


def group_alive(proc):
    """Whether `proc`'s group (from spawn_group) still has a member: a POSIX group lives as long as one process does, the leader's end or
    not; a Windows job is asked how many processes it holds. A process spawn_group did not make has only itself."""
    if os.name != "nt":
        try:
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            return False
        return True
    job = getattr(proc, "sysutil_job", None)
    if job is None:
        return proc.poll() is None
    with job[1]:
        h = job[0]
        if not h:
            return False
        info = (ctypes.c_char * 48)()  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION: ActiveProcesses is the 11th DWORD, at 40
        k32 = _kernel32()
        k32.QueryInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
        if not k32.QueryInformationJobObject(h, 1, info, 48, None):
            return proc.poll() is None
        return ctypes.c_uint32.from_buffer(info, 40).value > 0


def spawn_detached(argv, **popen):
    """subprocess.Popen(argv, **popen) apart from this process's session and console, so a Ctrl-C or the end of this terminal does not
    reach it: a new session on POSIX, a detached process in a new group on Windows (0x00000008 DETACHED_PROCESS)."""
    if os.name != "nt":
        return subprocess.Popen(argv, start_new_session=True, **popen)
    return subprocess.Popen(argv, creationflags=popen.pop("creationflags", 0) | subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000008, **popen)


def _close_job(job):
    """Closes the job handle held in `job` ([handle, lock]), at most once."""
    with job[1]:
        h = job[0]
        job[0] = None
    if h:
        _kernel32().CloseHandle(h)


def real_home():
    """The user's home directory as the system records it, whatever HOME or USERPROFILE say; None when it has no record. The
    implementation is the host's own (os.name), never the WINDOWS flag: a suite that fakes Windows on Linux (WINDOWS = True) has no
    ctypes, and one that fakes Linux on Windows has no pwd."""
    if os.name == "nt":
        return _win_profile()
    try:
        return pwd.getpwuid(os.getuid()).pw_dir
    except KeyError:
        return None


def is_inside(path, root, pathmod=None):
    """Whether `path` is `root` or under it, by whole components, both sides compared in canonical() form. With no `pathmod` both are
    resolved on this host first; with one (ntpath or posixpath) they are compared as written, under that system's rules. ValueError
    for a Windows path naming an alternate data stream (`file:stream`) on either side, wherever it sits: no answer is safe for it."""
    m = pathmod or os.path
    if pathmod is None:
        canonical(path), canonical(root)  # a stream raises here: on Windows realpath turns `C:\\a:ads` into `a:ads`
        path, root = os.path.realpath(path), os.path.realpath(root)
    p, r = canonical(path, pathmod), canonical(root, pathmod)
    return p == r or p.startswith(r if r.endswith(m.sep) else r + m.sep)


def leads_out(path, root):
    """The real path of `path` when a link below `root` takes it out of `root`, else None. Both sides are resolved, so a `root` that is
    itself reached through a link is no reason. A target is_inside has no answer for counts as out."""
    real = os.path.realpath(path)
    try:
        return None if is_inside(real, root) else real
    except ValueError:
        return real


def is_link(path):
    """A symlink or, on Windows, an NTFS directory junction (os.path.islink is False for one)."""
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path)


def same(a, b):
    """Whether `a` and `b` name the same place: both resolved on this host, then compared in canonical() form (case-blind on Windows
    and macOS, separators and device prefixes unified on Windows)."""
    return canonical(os.path.realpath(a)) == canonical(os.path.realpath(b))


# The Win32 prefixes that name the same file as the plain path, matched without regard to case (lower-cased here).
_NT_PREFIXES = (("\\\\?\\unc\\", "\\\\"), ("\\\\.\\unc\\", "\\\\"), ("\\\\?\\", ""), ("\\\\.\\", ""))


def canonical(path, pathmod=None):
    """The one spelling of `path` that every comparison uses. Windows (ntpath): `/` as a backslash, the device prefixes (`?` or `.`
    between backslashes) and their UNC forms (any case) dropped, each name's trailing dots and spaces dropped (Windows does), `.`,
    `..` and doubled separators resolved, no trailing separator but on a drive root, case folded; ValueError for an alternate data
    stream.
    POSIX: normpath, case folded only for this host on macOS (APFS is case-blind by default). `pathmod` None is this host."""
    m = pathmod or os.path
    if m is not ntpath:
        p = posixpath.normpath(path)
        return p.casefold() if pathmod is None and sys.platform == "darwin" else p
    p = path.replace("/", "\\")
    low = p.lower()
    for prefix, plain in _NT_PREFIXES:
        if low.startswith(prefix):
            p = plain + p[len(prefix):]
            break
    drive, tail = ntpath.splitdrive(p)
    if ":" in tail:
        raise ValueError("%r names an alternate data stream" % path)
    tail = "\\".join(s if s in (".", "..") else s.rstrip(" .") for s in tail.split("\\"))
    drive, tail = ntpath.splitdrive(ntpath.normpath(drive + tail))
    tail = tail.rstrip("\\")
    if not tail and not drive.startswith("\\\\"):
        tail = "\\"  # a drive root keeps its separator; a share root has none
    return (drive + tail).casefold()


def is_private(path):
    """Whether only the user can read `path`: not a symbolic link, owned by the user, and no access for anyone else (mode bits on
    POSIX; on Windows every allowing ACE, the callback and object kinds included)."""
    if os.path.islink(path):
        return False
    if os.name == "nt":  # the host's own, never the WINDOWS flag: a suite that fakes Windows on Linux has no ctypes
        return _win_only_user(path)
    st = os.lstat(path)
    return st.st_uid == os.getuid() and (st.st_mode & 0o077) == 0


def make_private(path):
    """`path` readable and writable by the user alone."""
    if os.name == "nt":
        _win_set_only_user(path)
    else:
        os.chmod(path, 0o600)


def create_private(path):
    """A write descriptor of the new file `path`, the user's alone from its creation (0600; on Windows a protected ACL for the user,
    with no sharing while it is open), in binary mode. FileExistsError when `path` exists; a link there is never followed."""
    if os.name == "nt":
        return _win_create_private(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.fchmod(fd, 0o600)  # exact: the umask may have narrowed it
    except BaseException:
        os.close(fd)
        os.remove(path)
        raise
    return fd


def symlink(target, link):
    """`link` is a real symbolic link to `target` (relative targets resolve from the link's folder). SymlinkError on Windows
    without the privilege; nothing is made then."""
    is_dir = os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(link)), target))
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except OSError as e:
        if getattr(e, "winerror", None) == ERROR_PRIVILEGE_NOT_HELD:
            raise SymlinkError(DEV_MODE) from e
        raise


def can_symlink():
    """Whether this process may make a symbolic link, found by making one in a temporary folder (an administrator shell may
    without Developer Mode, so the registry would not say)."""
    d = tempfile.mkdtemp(prefix="plasma-link-")
    try:
        symlink(d, os.path.join(d, "probe"))
        return True
    except OSError:
        return False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def rmtree(path, ignore_errors=False):
    """shutil.rmtree for a tree with git objects in it: they are read-only, and Windows deletes no read-only file, so there the mark is
    lifted first. With `ignore_errors` what still cannot be removed is left without a word."""
    def lift(func, p, exc):
        try:
            if not WINDOWS or not isinstance(exc, PermissionError):
                raise exc
            os.chmod(p, stat.S_IWRITE)  # on Windows this changes a link itself, never what it points at
            func(p)
        except OSError:
            if not ignore_errors:
                raise
    if sys.version_info >= (3, 12):  # onerror is deprecated there
        shutil.rmtree(path, onexc=lift)
    else:
        shutil.rmtree(path, onerror=lambda func, p, info: lift(func, p, info[1]))


WINERROR_APP_CONTROL = 4551  # "An Application Control policy has blocked this file": Smart App Control refused an unsigned program


def smart_app_control():
    """Windows' Smart App Control: "on" (it runs only programs that are signed or known), "evaluation" (it watches, and may turn itself on),
    "off", or None (not Windows, or the value cannot be read)."""
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\CI\Policy") as key:
            value, _ = winreg.QueryValueEx(key, "VerifiedAndReputablePolicyState")
    except OSError:
        return None
    return {0: "off", 1: "on", 2: "evaluation"}.get(value)


def app_control_why(program):
    """Why `program` cannot run under Smart App Control, and what that means for plasma."""
    return ("Windows' Smart App Control blocks %s, which is not a signed program. plasma and its plugins do not need it; only a tool you "
            "pin in config/toolchain.json does. Turning Smart App Control off (Windows Security > App & browser control) is the only way "
            "to run it, and Windows cannot turn it back on without a reset" % program)


def _path_dirs(path=None):
    """The absolute directories of PATH (or `path`): quotes stripped on Windows, empty and relative entries (`.`, `bin`) skipped."""
    out = []
    for entry in (os.environ.get("PATH", "") if path is None else path).split(os.pathsep):
        d = entry.strip().strip('"') if WINDOWS else entry
        if d and (ntpath.isabs(d) and ntpath.splitdrive(d)[0] if WINDOWS else os.path.isabs(d)):
            out.append(d)
    return out


def find_program(name, path=None):
    """The full path of `name` in the absolute PATH directories, or None; never the current directory, which Windows searches
    first (`shutil.which`, CreateProcess) unless NoDefaultCurrentDirectoryInExePath is set, so a planted `node.exe` in a
    project folder would be run by a hook row. On Windows only `<name>.exe` or `<name>.com`, never a .bat or .cmd. Same rules
    as apex's sysutil `program()`; a program given as an absolute path is returned as it is when the file exists."""
    if os.path.isabs(name):
        return name if os.path.isfile(name) else None
    for d in _path_dirs(path):
        for ext in (".exe", ".com") if WINDOWS else ("",):
            p = os.path.join(d, name + ext)
            if os.path.isfile(p) and (WINDOWS or os.access(p, os.X_OK)):
                return p
    return None


def which(name, path=None, sh=False):
    """The first file `name` names in the absolute folders of `path` (PATH when None), or None: PATHEXT on Windows, the execute bit elsewhere;
    with `sh` on Windows, as Git Bash looks a bare name up (the name itself, or with .exe: never a .cmd). Only those folders: shutil.which
    also searches the current folder on Windows, where a planted or merely nearby file would be found."""
    exts = (["", ".exe"] if sh else [e for e in (os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD").split(";") if e]) if WINDOWS else [""]
    # a name that carries its extension (`wt.exe`) is looked up as written too, and an absolute path is the file it names
    if WINDOWS and os.path.splitext(name)[1].upper() in (e.upper() for e in exts if e):
        exts = [""] + exts
    for d in [""] if os.path.isabs(name) else _path_dirs(path):
        for e in exts:
            p = os.path.join(d, name + e)
            if os.path.isfile(p) and (WINDOWS or os.access(p, os.X_OK)):
                return p
    return None


def program(name, path=None):
    """find_program(), or FileNotFoundError: never a bare name, which Windows would resolve against the current directory."""
    found = find_program(name, path)
    if found is None:
        raise FileNotFoundError(errno.ENOENT, "program not found in an absolute PATH folder", name)
    return found


def interpreter():
    """The absolute path of the Python running plasma (`python3` is often not on PATH on Windows)."""
    return os.path.abspath(sys.executable or shutil.which("python3") or shutil.which("python"))


def rule_path(path, windows=None):
    """`path` (absolute) as the path part of a permission rule, `.` and `..` and doubled separators resolved: `//` + the path on
    POSIX (`/srv/a` -> `//srv/a`), `//<drive, lower-case>/<rest, forward slashes>` on Windows (`C:\\src\\a` or `\\\\?\\C:\\src\\a`
    -> `//c/src/a`; docs/harness-facts.md: `/c/...` refuses nothing). `windows` None is this host. ValueError for a relative path,
    and for a Windows path with no drive letter, for which no form is known to refuse anything: a rule that refuses nothing is worse
    than none."""
    if windows is None:
        windows = WINDOWS
    if ")" in path:  # it would end the rule (`Read(<path>/...)`) early
        raise ValueError("%r holds ')', which ends a permission rule early, so there is no deny-rule form for it" % path)
    if not windows:
        if not path.startswith("/"):
            raise ValueError("%r is not an absolute path, so there is no deny-rule form for it" % path)
        return "//" + posixpath.normpath(path).lstrip("/")
    p = path.replace("\\", "/")
    if p.startswith(("//?/", "//./")):
        p = p[4:]
    if len(p) < 3 or p[1:3] != ":/" or not p[0].isascii() or not p[0].isalpha():
        raise ValueError("%r does not start with a drive letter (C:\\...), so there is no deny-rule form for it" % path)
    return "//%s/%s" % (p[0].lower(), posixpath.normpath("/" + p[3:]).lstrip("/"))


# Windows: process, profile and ACL calls through ctypes (the standard library has none of them).

def _kernel32():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    k32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.LocalFree.argtypes = (ctypes.c_void_p,)
    return k32


def _win_pid_alive(pid):
    k32 = _kernel32()
    h = k32.OpenProcess(0x00100000 | 0x1000, False, pid)  # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() == 5  # access denied: it exists, owned by someone else
    try:
        return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT: not signalled, still running
    finally:
        k32.CloseHandle(h)


def _win_profile():
    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
    folderid_profile = GUID(0x5E6C858F, 0x0E22, 0x4760, (ctypes.c_ubyte * 8)(0x9A, 0xFE, 0xEA, 0x33, 0x17, 0xB6, 0x71, 0x73))
    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    out = ctypes.c_wchar_p()
    shell32.SHGetKnownFolderPath.argtypes = (ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p))
    if shell32.SHGetKnownFolderPath(ctypes.byref(folderid_profile), 0, None, ctypes.byref(out)):
        return None
    try:
        return out.value
    finally:
        ole32.CoTaskMemFree(out)


def _win_user_sid():
    """The current user's SID as a string (S-1-5-21-...), from the process token."""
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    adv.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    adv.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    adv.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.LocalFree.argtypes = (ctypes.c_void_p,)
    token = wintypes.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD()
        adv.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))  # TokenUser: first call asks the size
        buf = ctypes.create_string_buffer(size.value)
        if not adv.GetTokenInformation(token, 1, buf, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        sid = ctypes.c_void_p.from_buffer(buf).value  # TOKEN_USER starts with SID_AND_ATTRIBUTES.Sid
        s = ctypes.c_wchar_p()
        if not adv.ConvertSidToStringSidW(sid, ctypes.byref(s)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return s.value
        finally:
            k32.LocalFree(s)
    finally:
        k32.CloseHandle(token)


def _win_dacl_sddl(path):
    """The owner and DACL of `path` as SDDL text (O:S-1-...D:P(A;;FA;;;S-1-...)...)."""
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    adv.GetNamedSecurityInfoW.argtypes = (wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
                                          ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_wchar_p), ctypes.c_void_p)
    k32.LocalFree.argtypes = (ctypes.c_void_p,)
    sd = ctypes.c_void_p()
    rc = adv.GetNamedSecurityInfoW(path, 1, 5, None, None, None, None, ctypes.byref(sd))  # SE_FILE_OBJECT, OWNER | DACL
    if rc:
        raise ctypes.WinError(rc)
    try:
        s = ctypes.c_wchar_p()
        if not adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(sd, 1, 5, ctypes.byref(s), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return s.value
        finally:
            k32.LocalFree(s)
    finally:
        k32.LocalFree(sd)


def _win_only_user(path):
    return _sddl_private(_win_dacl_sddl(path), _win_user_sid(), _win_sid_text)


def _sddl_private(sddl, user, sid=lambda t: t):
    """Whether a security descriptor in SDDL (owner and DACL) leaves `path` to `user` alone: the owner is `user`, and every ACE that
    is not a deny (A, and the object and callback kinds OA, XA, ZA) is for `user`'s SID, at least one of them. `sid` turns a trustee
    as SDDL writes it into the S-1-... form: Windows writes some accounts as a two-letter alias (the built-in Administrator, RID 500,
    is `LA`, which a GitHub Windows runner runs as)."""
    owner = re.match(r"O:(S-[0-9-]+|[A-Z]{2})", sddl)
    i = sddl.find("D:")
    if not owner or sid(owner.group(1)) != user or i < 0:
        return False
    # The DACL's flags come before its first ACE; without P (protected) the parent's ACEs are inherited later.
    flags = re.match(r"[A-Z_]*", sddl[i + 2:]).group(0)
    if "P" not in flags.replace("NO_ACCESS_CONTROL", ""):
        return False
    aces = [a.split(";") for a in _sddl_aces(sddl[i + 2:])]
    allows = [a for a in aces if a[0] not in ("D", "OD", "XD")]
    return bool(allows) and all(len(a) > 5 and sid(a[5]) == user for a in allows)


def _win_sid_text(trustee):
    """A trustee of an SDDL string (`S-1-...` or an alias such as `LA`, `BA`, `SY`) as `S-1-...`; the text itself when Windows
    cannot read it, which then matches no user."""
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    adv.ConvertStringSidToSidW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p))
    adv.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))
    k32.LocalFree.argtypes = (ctypes.c_void_p,)
    p = ctypes.c_void_p()
    if not adv.ConvertStringSidToSidW(trustee, ctypes.byref(p)):
        return trustee
    try:
        s = ctypes.c_wchar_p()
        if not adv.ConvertSidToStringSidW(p, ctypes.byref(s)):
            return trustee
        try:
            return s.value
        finally:
            k32.LocalFree(s)
    finally:
        k32.LocalFree(p)


def _sddl_aces(dacl):
    """The ACE strings of an SDDL DACL (`P(A;;FA;;;S-1-...)(...)`), a callback ACE's own parentheses kept inside its string."""
    out, depth, start = [], 0, 0
    for i, c in enumerate(dacl):
        if c == "(":
            if depth == 0:
                start = i + 1
            depth += 1
        elif c == ")" and depth:
            depth -= 1
            if depth == 0:
                out.append(dacl[start:i])
        elif depth == 0 and c == ":":
            break  # the next part (S: a SACL) begins
    return out


def _win_only_user_sddl():
    sid = _win_user_sid()
    return "O:%sD:P(A;;FA;;;%s)" % (sid, sid)


@contextlib.contextmanager
def _win_sd(sddl):
    """A self-relative security descriptor built from `sddl`, freed after the block."""
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p)
    k32.LocalFree.argtypes = (ctypes.c_void_p,)
    sd = ctypes.c_void_p()
    if not adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield sd
    finally:
        k32.LocalFree(sd)


def _win_set_sddl(path, sddl):
    """`path`'s owner and DACL set from `sddl` (O:...D:P...), the DACL protected: the folder's inherited entries are dropped."""
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.GetSecurityDescriptorDacl.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL), ctypes.POINTER(ctypes.c_void_p),
                                              ctypes.POINTER(wintypes.BOOL))
    adv.GetSecurityDescriptorOwner.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL))
    adv.SetNamedSecurityInfoW.argtypes = (wintypes.LPWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
                                          ctypes.c_void_p, ctypes.c_void_p)
    with _win_sd(sddl) as sd:
        present, defaulted, dacl, owner = wintypes.BOOL(), wintypes.BOOL(), ctypes.c_void_p(), ctypes.c_void_p()
        if not adv.GetSecurityDescriptorDacl(sd, ctypes.byref(present), ctypes.byref(dacl), ctypes.byref(defaulted)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not adv.GetSecurityDescriptorOwner(sd, ctypes.byref(owner), ctypes.byref(defaulted)):
            raise ctypes.WinError(ctypes.get_last_error())
        info = 0x00000004 | 0x80000000 | (0x00000001 if owner.value else 0)  # DACL | PROTECTED_DACL | OWNER
        rc = adv.SetNamedSecurityInfoW(path, 1, info, owner if owner.value else None, None, dacl, None)
        if rc:
            raise ctypes.WinError(rc)


def _win_set_only_user(path):
    _win_set_sddl(path, _win_only_user_sddl())


def _win_create_private(path):
    """A file descriptor of the new file `path`, created with a protected ACL for the user alone and opened with no sharing: no
    other handle reads it between its creation and its first byte. FileExistsError when `path` exists."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p), ("bInheritHandle", wintypes.BOOL)]
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(SECURITY_ATTRIBUTES),
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    with _win_sd(_win_only_user_sddl()) as sd:
        sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), sd, False)
        # GENERIC_WRITE, share mode 0, CREATE_NEW, FILE_ATTRIBUTE_NORMAL
        h = k32.CreateFileW(path, 0x40000000, 0, ctypes.byref(sa), 1, 0x80, None)
    if h in (None, wintypes.HANDLE(-1).value):
        err = ctypes.get_last_error()
        if err in (80, 183):  # ERROR_FILE_EXISTS, ERROR_ALREADY_EXISTS
            raise FileExistsError(errno.EEXIST, "exists", path)
        raise ctypes.WinError(err)
    return msvcrt.open_osfhandle(h, 0)
