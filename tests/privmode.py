"""What "a file the user alone can read" means in a suite, on every system: sysutil.is_private (mode 0600 on POSIX, a protected ACL
for the user on Windows, where st_mode & 0o777 reads 0o666 whatever the ACL says). A suite that asserted `st_mode & 0o777 == 0o600`
uses these instead, so one assertion holds on Linux, macOS and Windows.

    is_private(path)   the file is the user's alone
    loosen(path)       the file readable by others again: 0644 on POSIX; on Windows the folder's inherited ACL, as a plain new file gets
    narrow(path)       the file the user's alone (sysutil.make_private)
    state(path)        'private' or 'loose', for a failure message (with the octal mode on POSIX)
    mode(path)         st_mode & 0o777 on POSIX; None on Windows, where it says nothing
    umask_mode(path)   whether the file carries the umask's default (0666 & ~umask) on POSIX; on Windows, whether it is not private
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forge import sysutil  # noqa: E402

WINDOWS = sysutil.WINDOWS


def is_private(path):
    return sysutil.is_private(path)


def loosen(path):
    if WINDOWS:
        with open(path, "rb") as f:
            data = f.read()
        os.remove(path)
        with open(path, "wb") as f:
            f.write(data)
    else:
        os.chmod(path, 0o644)


def narrow(path):
    sysutil.make_private(path)


def mode(path):
    return None if WINDOWS else os.stat(path).st_mode & 0o777


def state(path):
    return "private" if sysutil.is_private(path) else "loose"


def desc(path):
    m = mode(path)
    return state(path) + ("" if m is None else " (%s)" % oct(m))


def umask_mode(path):
    if WINDOWS:
        return not sysutil.is_private(path)
    um = os.umask(0)
    os.umask(um)
    return mode(path) == 0o666 & ~um
