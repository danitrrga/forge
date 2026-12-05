"""What fwx does differently on Linux, Windows and macOS, in one module. It imports nothing of forge (the plugin stands alone), so
it carries its own copy of the few calls forge's forge/sysutil.py also has.

- lock: an exclusive lock on a file, given up after `timeout` seconds (fcntl.flock; msvcrt.locking on Windows).
- append_lf: one append of UTF-8 bytes in a single write, LF on every system (a text-mode append writes CRLF on Windows).
- pid_alive: whether a process exists, without signalling it (os.kill(pid, 0) on Windows terminates the process).
- spawn_group / kill_group: a process started in a group of its own (a new session on POSIX, a job object on Windows), and the
  kill of everything in it, a grandchild included.
- write_private: a file the user alone may read, from before it is in place (0600 on POSIX; on Windows a protected ACL whose one
  entry is the user's SID: os.fchmod does not exist there and os.chmod only sets the read-only bit).
"""
import contextlib
import errno
import os
import secrets
import subprocess
import time

WINDOWS = os.name == "nt"

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes
else:
    import fcntl
    import signal


@contextlib.contextmanager
def lock(path, timeout=60):
    """`path` locked for this process for the block; TimeoutError after `timeout` seconds of another holder."""
    with open(path, "a+b") as f:
        deadline = time.monotonic() + timeout
        while True:
            try:
                _take(f)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError("another process still holds %s after %ss" % (path, timeout))
                time.sleep(0.1)
        try:
            yield
        finally:
            _give(f)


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


def append_lf(path, text):
    """`text` appended to `path` (made when missing) as UTF-8 bytes, in one write."""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o644)
    try:
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)


def pid_alive(pid):
    """Whether a process with this pid exists. Sends no signal."""
    if pid <= 0:
        return False
    if WINDOWS:
        k32 = _kernel32()
        h = k32.OpenProcess(0x00100000 | 0x1000, False, pid)  # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5  # access denied: it exists, owned by someone else
        try:
            return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT: still running
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)  # POSIX signal 0 checks existence only
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def spawn_group(argv, **popen):
    """subprocess.Popen(argv, **popen) in a group of its own, for kill_group. On Windows the process joins a new job right after it
    starts; what it starts before that instant is outside the job, and kill_group's taskkill /T still ends its tree."""
    if not WINDOWS:
        return subprocess.Popen(argv, start_new_session=True, **popen)
    proc = subprocess.Popen(argv, creationflags=popen.pop("creationflags", 0) | subprocess.CREATE_NEW_PROCESS_GROUP, **popen)
    k32 = _kernel32()
    job = k32.CreateJobObjectW(None, None)
    if job:
        h = k32.OpenProcess(0x0001 | 0x0100, False, proc.pid)  # PROCESS_TERMINATE | PROCESS_SET_QUOTA
        if h and k32.AssignProcessToJobObject(job, h):
            proc.fwx_job = job
        else:
            k32.CloseHandle(job)
        if h:
            k32.CloseHandle(h)
    return proc


def kill_group(proc):
    """Ends `proc` (from spawn_group) and everything in its group. No error when it is already gone."""
    if not WINDOWS:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return
    job = getattr(proc, "fwx_job", None)
    if job:
        k32 = _kernel32()
        k32.TerminateJobObject(job, 1)
        k32.CloseHandle(job)
        proc.fwx_job = None
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def write_private(path, text):
    """`path` holds `text` (UTF-8, newlines as given), readable by the user alone from the temp file's creation, before a byte is
    written, to its rename into place."""
    path = os.path.abspath(path)
    fd, tmp = _new_temp(path)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
        os.replace(tmp, path)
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
