"""What fwx does differently on Linux, Windows and macOS, in one module. It imports nothing of forge (the plugin stands alone), so
it carries its own copy of the few calls forge's forge/sysutil.py also has.

- lock: an exclusive lock on a file, given up after `timeout` seconds (fcntl.flock; msvcrt.locking on Windows); try_lock, wait_lock
  and unlock do the same on a file the caller keeps open (a lock held for the life of the process).
- open_append: a binary descriptor whose every write lands whole at the end of the file, LF on every system (a text-mode append writes CRLF on Windows).
- pid_alive: whether a live process has a pid, without signalling it (os.kill(pid, 0) on Windows terminates the process).
- spawn_group / kill_group: a process started in a group of its own (a new session on POSIX, a job object on Windows), and the
  kill of everything in it, a grandchild whose parent already ended included, through the handle the caller holds.
- posix_shell / shell_env: the bash a project's command runs in (Git's on Windows, never the WSL launcher) and its environment
  (MSYS_NO_PATHCONV=1 on Windows).
- write_private / is_private: a file the user alone may read, from before it is in place (0600 on POSIX; on Windows a protected
  ACL whose one entry is the user's SID: os.fchmod does not exist there and os.chmod only sets the read-only bit).
"""
import contextlib
import errno
import json
import os
import re
import secrets
import subprocess
import threading
import time
import weakref

WINDOWS = os.name == "nt"

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes
else:
    import signal


@contextlib.contextmanager
def lock(path, timeout=60):
    """`path` locked for this process for the block; TimeoutError after `timeout` seconds of another holder (None: no limit)."""
    with open(path, "a+b") as f:
        wait_lock(f, timeout, path)
        try:
            yield
        finally:
            unlock(f)


def try_lock(f):
    """Locks the open binary file `f` exclusively now: True, or False when another holder has it; any other failure is raised.
    The lock goes with the process however it ends."""
    try:
        _take(f)
        return True
    except OSError as e:
        if not _held_elsewhere(e):
            raise  # EBADF, ENOLCK and the like: no other holder to wait for
        return False


def wait_lock(f, timeout=None, name=None):
    """Locks the open binary file `f`, waiting for another holder; TimeoutError after `timeout` seconds (None: no limit)."""
    deadline = None if timeout is None else time.monotonic() + timeout
    while not try_lock(f):
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError("another process still holds %s after %ss" % (name or f.name, timeout))
        time.sleep(0.1)


def unlock(f):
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
        import fcntl  # here, not at the top: every fwx module imports without fcntl, as on Windows (tests/test_state.py)
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _give(f):
    if WINDOWS:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_UN)


def open_append(path):
    """A binary file descriptor of `path` (made when missing) whose every os.write lands whole at the end of the file, however many
    processes or threads append at once: O_APPEND on POSIX; on Windows a handle with append access alone (FILE_APPEND_DATA), since
    the C runtime's O_APPEND seeks to the end and then writes, two steps another writer can come between."""
    if not WINDOWS:
        return os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    k32 = _kernel32()
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                wintypes.HANDLE)
    # FILE_APPEND_DATA | SYNCHRONIZE | FILE_READ_ATTRIBUTES (fstat), share read, write and delete, OPEN_ALWAYS, NORMAL
    h = k32.CreateFileW(os.path.abspath(path), 0x0004 | 0x00100000 | 0x0080, 0x7, None, 4, 0x80, None)
    if h in (None, wintypes.HANDLE(-1).value):
        err = ctypes.get_last_error()
        raise OSError(errno.ENOENT if err in (2, 3) else errno.EACCES, ctypes.FormatError(err).strip(), path, err)
    return msvcrt.open_osfhandle(h, os.O_APPEND)


def pid_alive(pid):
    """Whether a live process has this pid. Sends no signal. False for a value outside the system's pid range (Windows would wrap a
    larger one to 32 bits) and, on POSIX, for a zombie (ended, not yet reaped)."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0 or pid > (0xFFFFFFFF if WINDOWS else 0x7FFFFFFF):
        return False
    if WINDOWS:
        return _win_pid_alive(pid)
    try:
        os.kill(pid, 0)  # POSIX signal 0 checks existence only; never reached on Windows, where it terminates
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return not _zombie(pid)


def process_started(pid):
    """When a live process started (seconds since the epoch, to the second), or None when it cannot be read."""
    if WINDOWS:
        k32 = _kernel32()
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            times = [wintypes.FILETIME() for _ in range(4)]
            k32.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
            if not k32.GetProcessTimes(h, *[ctypes.byref(t) for t in times]):
                return None
            return ((times[0].dwHighDateTime << 32 | times[0].dwLowDateTime) - 116444736000000000) / 1e7
        finally:
            k32.CloseHandle(h)
    try:  # Linux: the start in clock ticks after boot, no program needed
        with open("/proc/%d/stat" % pid, "rb") as f:
            ticks = int(f.read().rsplit(b")", 1)[1].split()[19])
        with open("/proc/stat", "rb") as f:
            boot = int(re.search(rb"^btime (\d+)", f.read(), re.M).group(1))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    return _ps_started(pid)


def _ps_started(pid):
    """The start of a process from `ps` (macOS has no /proc), or None when ps cannot run or says nothing."""
    ps = find_program("ps")
    try:
        r = subprocess.run([ps, "-o", "etime=", "-p", str(pid)], capture_output=True, text=True, encoding="utf-8", errors="replace") if ps else None
    except OSError:
        return None
    m = re.fullmatch(r"(?:(?:(\d+)-)?(\d+):)?(\d+):(\d+)", r.stdout.strip()) if r else None  # [[dd-]hh:]mm:ss
    if not m:
        return None
    d, h, mi, sec = (int(x or 0) for x in m.groups())
    return time.time() - (((d * 24 + h) * 60 + mi) * 60 + sec)


def _zombie(pid):
    try:
        with open("/proc/%d/stat" % pid, "rb") as f:
            return f.read().rsplit(b")", 1)[1].split()[0] == b"Z"
    except FileNotFoundError:
        if os.path.isdir("/proc/self"):
            return False  # gone between the two looks: not alive either way, and os.kill said it existed
    except OSError:
        pass
    # macOS has no /proc. Without an answer the process is not called a zombie: pid_alive stays True, so nothing ends or forgets it
    ps = find_program("ps")
    try:
        r = subprocess.run([ps, "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, encoding="utf-8", errors="replace") if ps else None
    except OSError:
        return False
    return bool(r) and r.stdout.strip().startswith("Z")


def spawn_group(argv, **popen):
    """subprocess.Popen(argv, **popen) in a group of its own, for kill_group: a new session on POSIX; on Windows a new job object
    the process joins while it is still suspended, so everything it ever starts is in the job, even after it exits."""
    if not WINDOWS:
        return subprocess.Popen(argv, start_new_session=True, **popen)
    flags = popen.pop("creationflags", 0) | subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000004  # CREATE_SUSPENDED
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
        if not job or not k32.AssignProcessToJobObject(job, h):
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
    if not WINDOWS:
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


def _close_job(job):
    """Closes the job handle held in `job` ([handle, lock]), at most once."""
    with job[1]:
        h = job[0]
        job[0] = None
    if h:
        _kernel32().CloseHandle(h)


def _path_dirs(path=None):
    """Absolute directories from PATH (or `path`), stripping quotes on Windows and skipping empty/relative entries."""
    raw = os.environ.get("PATH", "") if path is None else path
    out = []
    for entry in raw.split(os.pathsep):
        d = entry.strip().strip('"') if WINDOWS else entry
        if not d:
            continue
        if WINDOWS:
            drive, rest = os.path.splitdrive(d)
            if not drive or not (rest.startswith("\\") or rest.startswith("/")):
                continue
        elif not os.path.isabs(d):
            continue
        out.append(d)
    return out


def find_program(name, path=None):
    """Full path of `name` in absolute PATH directories, or None. On Windows only `<name>.exe` or `<name>.com` (never .bat/.cmd,
    and never CWD); on POSIX an executable regular file."""
    for d in _path_dirs(path):
        if WINDOWS:
            for ext in (".exe", ".com"):
                p = os.path.join(d, name + ext)
                if os.path.isfile(p):
                    return p
        else:
            p = os.path.join(d, name)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return None


def program(name, path=None):
    """Full path of tool `name` in absolute PATH directories; FileNotFoundError when missing (never a bare name that Windows
    CreateProcess would resolve against CWD, and never a .bat/.cmd that cmd.exe would re-parse)."""
    found = find_program(name, path=path)
    if found is None:
        raise FileNotFoundError(errno.ENOENT, "program not found on PATH", name)
    return found


def posix_shell():
    """The bash a project's command runs in (`[posix_shell(), "-c", command]`). On Windows it is Git's, found from git.exe, since Git
    for Windows puts only its cmd folder on PATH outside Git Bash; a bash.exe under System32 or WindowsApps is the WSL launcher and
    never taken. FileNotFoundError when none is found on Windows, so a planted bash.exe in CWD is never run."""
    if not WINDOWS:
        return find_program("bash") or "/bin/sh"
    git = find_program("git")
    if git:
        d = os.path.dirname(os.path.abspath(git))  # <Git>\cmd, <Git>\bin, <Git>\mingw64\bin or <Git>\ucrt64\bin
        for up in (d, os.path.dirname(d), os.path.dirname(os.path.dirname(d))):
            for rel in (("bin", "bash.exe"), ("usr", "bin", "bash.exe")):
                p = os.path.join(up, *rel)
                if os.path.isfile(p):
                    return p
    for d in _path_dirs():
        p = os.path.join(d, "bash.exe")
        if os.path.isfile(p) and not re.search(r"\\(system32|windowsapps)\\", "\\%s\\" % os.path.normcase(os.path.abspath(d))):
            return p
    raise FileNotFoundError(errno.ENOENT, "bash.exe not found on PATH", "bash")


def shell_env(env):
    """`env` for a command run by posix_shell: on Windows with MSYS_NO_PATHCONV=1, so Git's bash passes an argument such as `/c/x`
    or `/tmp` to a native program as written instead of turning it into a Windows path. A copy; the same dict elsewhere."""
    if not WINDOWS:
        return env
    env = dict(env)
    env["MSYS_NO_PATHCONV"] = "1"
    return env


def is_private(path):
    """Whether only the user can read `path`: not a symbolic link, owned by the user, and no access for anyone else (mode bits on
    POSIX; on Windows every allowing ACE, the callback and object kinds included)."""
    if os.path.islink(path):
        return False
    if WINDOWS:
        return _win_only_user(path)
    st = os.lstat(path)
    return st.st_uid == os.getuid() and (st.st_mode & 0o077) == 0


def replace(src, dst, retries=5, backoff=0.05):
    """`os.replace(src, dst)`, retried with a growing pause on PermissionError (Windows: another process holds `dst` open for reading)."""
    for n in range(retries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if n == retries - 1:
                raise
            time.sleep(backoff * (2 ** n))


def read_json(path, retries=5, backoff=0.05):
    """The JSON in `path`, a read refused with PermissionError retried with a growing pause (Windows: a replace of the file is in flight), as
    `replace` retries the write. A missing file (FileNotFoundError) and bad JSON (ValueError) go to the caller."""
    for n in range(retries):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except PermissionError:
            if n == retries - 1:
                raise
            time.sleep(backoff * (2 ** n))


def write_private(path, text, retries=5, backoff=0.05):
    """`path` holds `text` (UTF-8, newlines as given), readable by the user alone from the temp file's creation, before a byte is
    written, to its rename into place. A refused rename (Windows: a reader holds the target open) is retried with a growing pause;
    the old file is kept when it never succeeds."""
    path = os.path.abspath(path)
    fd, tmp = _new_temp(path)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
        replace(tmp, path, retries=retries, backoff=backoff)
    finally:
        if os.path.lexists(tmp):
            os.remove(tmp)


def _new_temp(path):
    """(fd, name) of a new temp file beside `path`, created exclusively and private from its creation (0600; on Windows a
    protected ACL for the user alone, opened with no sharing)."""
    d, base = os.path.split(path)
    while True:
        tmp = os.path.join(d, "%s.%s.tmp" % (base, secrets.token_hex(4)))
        try:
            if WINDOWS:
                return _create_private(tmp), tmp
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.fchmod(fd, 0o600)
            return fd, tmp
        except FileExistsError:
            continue


def _win_pid_alive(pid):
    k32 = _kernel32()
    h = k32.OpenProcess(0x00100000 | 0x1000, False, pid)  # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() == 5  # access denied: it exists, owned by someone else
    try:
        return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT: not signalled, still running
    finally:
        k32.CloseHandle(h)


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


def _user_sid():
    """The current user's SID as a string (S-1-5-21-...), from the process token."""
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), _kernel32()
    adv.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    adv.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    adv.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))
    token = wintypes.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD()
        adv.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))  # TokenUser: the first call asks the size
        buf = ctypes.create_string_buffer(size.value)
        if not adv.GetTokenInformation(token, 1, buf, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        s = ctypes.c_wchar_p()
        if not adv.ConvertSidToStringSidW(ctypes.c_void_p.from_buffer(buf).value, ctypes.byref(s)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return s.value
        finally:
            k32.LocalFree(s)
    finally:
        k32.CloseHandle(token)


def _create_private(path):
    """A file descriptor of the new file `path`, created with a protected ACL whose one entry (and owner) is the user, opened with
    no sharing: no other handle reads it between its creation and its first byte. FileExistsError when `path` exists."""
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), _kernel32()

    class SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p), ("bInheritHandle", wintypes.BOOL)]
    adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(SECURITY_ATTRIBUTES),
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    sid = _user_sid()
    sd = ctypes.c_void_p()
    if not adv.ConvertStringSecurityDescriptorToSecurityDescriptorW("O:%sD:P(A;;FA;;;%s)" % (sid, sid), 1, ctypes.byref(sd), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), sd, False)
        h = k32.CreateFileW(path, 0x40000000, 0, ctypes.byref(sa), 1, 0x80, None)  # GENERIC_WRITE, no sharing, CREATE_NEW, NORMAL
    finally:
        k32.LocalFree(sd)
    if h in (None, wintypes.HANDLE(-1).value):
        err = ctypes.get_last_error()
        if err in (80, 183):  # ERROR_FILE_EXISTS, ERROR_ALREADY_EXISTS
            raise FileExistsError(errno.EEXIST, "exists", path)
        raise ctypes.WinError(err)
    return msvcrt.open_osfhandle(h, 0)


def _win_dacl_sddl(path):
    """The owner and DACL of `path` as SDDL text (O:S-1-...D:P(A;;FA;;;S-1-...)...)."""
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), _kernel32()
    adv.GetNamedSecurityInfoW.argtypes = (wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
                                          ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_wchar_p), ctypes.c_void_p)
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
    return _sddl_private(_win_dacl_sddl(path), _user_sid(), _win_sid_text)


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
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), _kernel32()
    adv.ConvertStringSidToSidW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p))
    adv.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))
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
