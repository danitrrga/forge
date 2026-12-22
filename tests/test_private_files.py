#!/usr/bin/env python3
"""A secret-bearing file plasma writes is the user's alone on every system, and a second write of the same text rewrites nothing.

lib.write_text(mode=0o600) and its once-ever .bak, mcp.loose_secrets and lib.chmod(path, 0o600) go through plasma/sysutil.py: mode 0600
on POSIX, a protected ACL for the user alone on Windows (os.chmod sets only the read-only bit there, and st_mode & 0o777 reads 0o666
whatever the ACL says). The bytes written are the text's own: LF stays LF on Windows.

Red before (native Windows, plasma/lib.py comparing st_mode & 0o777 with 0o600):
  FAIL a second write of the same text = 1 rewrite(s), want 0
  FAIL the written file is the user's alone = False, want True
  FAIL loose_secrets after the write = ['...secret.json'], want []
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

TMP = sandbox.mkdtemp("plasma-private-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, mcp, sysutil  # noqa: E402

failures = []
looked = [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def acl(path):
    """What Windows records for `path` (owner and DACL in SDDL) and who this process is: printed with a failure, so a runner's
    account (an administrator's elevated token there) shows what it differs in."""
    if not sysutil.WINDOWS or not os.path.exists(path):
        return ""
    try:
        return " [sddl %s, user %s]" % (sysutil._win_dacl_sddl(path), sysutil._win_user_sid())
    except OSError as e:
        return " [sddl unreadable: %s]" % e


def loosen(path):
    """`path` readable by others again: 0644 on POSIX; on Windows the folder's inherited ACL, as a plain new file gets."""
    if sysutil.WINDOWS:
        with open(path, "rb") as f:
            data = f.read()
        os.remove(path)
        with open(path, "wb") as f:
            f.write(data)
    else:
        os.chmod(path, 0o644)


def main():
    d = os.path.join(TMP, "w")
    os.makedirs(d)
    p = os.path.join(d, "secret.json")
    puts = [0]
    real_put = lib._put

    def counting_put(*a, **k):
        puts[0] += 1
        return real_put(*a, **k)
    lib._put = counting_put
    try:
        lib.write_text(p, '{"a": 1}\n', mode=0o600)
        with open(p, "rb") as f:
            want("the bytes written", f.read(), b'{"a": 1}\n')
        want("the written file is the user's alone%s" % acl(p), sysutil.is_private(p), True)
        want("loose_secrets after the write", mcp.loose_secrets(p), [])
        puts[0] = 0
        lib.write_text(p, '{"a": 1}\n', mode=0o600)
        want("a second write of the same text, rewrite(s)", puts[0], 0)

        # the once-ever .bak of a secret-bearing file is the user's alone too
        lib.write_text(p, '{"a": 2}\n', mode=0o600, backup=True)
        want("the .bak exists", os.path.exists(p + ".bak"), True)
        want("the .bak is the user's alone", sysutil.is_private(p + ".bak"), True)
        want("the file after a backed-up write is the user's alone", sysutil.is_private(p), True)

        # a file made readable by others is named loose, and lib.chmod(..., 0o600) makes it private again
        loosen(p)
        want("loose_secrets of a loosened file", mcp.loose_secrets(p), [p])
        lib.chmod(p, 0o600)
        want("loose_secrets after lib.chmod 600", mcp.loose_secrets(p), [])
        want("is_private after lib.chmod 600%s" % acl(p), sysutil.is_private(p), True)

        # content current but the mode loosened: the next write corrects the mode (control: the no-rewrite case above is not
        # just a write_text that never writes)
        loosen(p)
        puts[0] = 0
        lib.write_text(p, '{"a": 2}\n', mode=0o600)
        want("a write over a loosened file with the same text, rewrite(s)", puts[0], 1)
        want("that file is the user's alone again", sysutil.is_private(p), True)

        # a loosened .bak is corrected by the next write that keeps one
        loosen(p + ".bak")
        want("loose_files of a loosened .bak", mcp.loose_files([p + ".bak"]), [p + ".bak"])
        lib.write_text(p, '{"a": 2}\n', mode=0o600, backup=True)
        want("the loosened .bak after the next backed-up write is the user's alone", sysutil.is_private(p + ".bak"), True)

        # mode "keep" on a private file keeps it private
        lib.write_text(p, '{"a": 3}\n', mode="keep")
        want("a 'keep' write over a private file is the user's alone", sysutil.is_private(p), True)
    finally:
        lib._put = real_put


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_private_files: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
