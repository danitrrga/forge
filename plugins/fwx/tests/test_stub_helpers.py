#!/usr/bin/env python3
"""helpers.stub and helpers.link_tool: a fake tool a test puts on PATH is what the OS runs by that name, on Linux, macOS and Windows,
from Python (shutil.which and subprocess through sysutil.program, as fwx starts orca and gh) and from the check shell (Git's bash on
Windows); with only the stub's folder on PATH, the real tool is never run in its place.

Seen red on Windows 11 with the extensionless `#!/bin/sh` stubs the tests wrote before (helpers.stub absent, the stub written as
`helpers.write(d, "orca", "#!/bin/sh\\n...", 0o755)`):
  FAIL: shutil.which finds the stub orca: got None
  FAIL: fwx's way of starting orca runs the stub: [WinError 2] The system cannot find the file specified
"""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import sysutil  # noqa: E402
from fwx.core import verify  # noqa: E402

s = helpers.Suite()
d = helpers.mkdtemp("fwx-stub-")
CODE = "import sys\nprint('stub orca', ' '.join(sys.argv[1:]))\nsys.exit(3)\n"
if hasattr(helpers, "stub"):
    helpers.stub(d, "orca", CODE)
else:
    helpers.write(d, "orca", "#!/bin/sh\necho stub orca \"$@\"\nexit 3\n", 0o755)
path = d + os.pathsep + os.path.dirname(shutil.which("git") or "")  # git stays reachable, nothing else of the machine's
found = shutil.which("orca", path=path)
s.ok("shutil.which finds the stub orca", found is not None and os.path.dirname(found) == d, "got %r" % found)
env = dict(os.environ, PATH=path)
old = os.environ["PATH"]
os.environ["PATH"] = path
try:
    try:
        prog = sysutil.program("orca") if hasattr(sysutil, "program") else "orca"
        r = subprocess.run([prog, "a b", "c&d"], capture_output=True, text=True, env=env)
        s.eq("fwx's way of starting orca runs the stub, arguments whole (a space, an &): (exit, stdout)", (r.returncode, r.stdout.strip()),
             (3, "stub orca a b c&d"))
    except OSError as e:
        s.ok("fwx's way of starting orca runs the stub: %s" % e, False)
finally:
    os.environ["PATH"] = old
res = verify.run_check("PATH=%s:$PATH; orca x y" % ("'%s'" % (sysutil.WINDOWS and subprocess.run(
    [sysutil.posix_shell(), "-c", "cygpath -u \"$0\"", d], capture_output=True, text=True).stdout.strip() or d)), d)
s.eq("the check shell runs the stub: (exit, output)", (res["rc"], res["output"].strip()), (3, "stub orca x y"))

if hasattr(helpers, "link_tool"):
    t = helpers.mkdtemp("fwx-link-tool-")
    p = helpers.link_tool(t, "git")
    r = subprocess.run([shutil.which("git", path=t) or "git-missing", "--version"], capture_output=True, text=True)
    s.ok("link_tool puts the real git in a folder of its own: `git --version` runs", p is not None and r.returncode == 0 and r.stdout.startswith("git version"),
         "%r %r" % (p, r.stdout + r.stderr))
    s.eq("link_tool of a tool that is not installed: None", helpers.link_tool(t, "no-such-tool-xyz"), None)
else:
    s.ok("helpers.link_tool exists", False)

# sysutil.program never names a .bat or .cmd: cmd.exe would parse the arguments (an `&` in a branch name runs a command).
# B2: strip surrounding quotes from Windows PATH entries, skip empty/relative PATH entries, never return a bare name that
# Windows CreateProcess resolves against CWD, and prepare.need_orca refuses a .cmd-only orca on PATH.
from fwx.execute import prepare as prepare_mod  # noqa: E402
from fwx.execute.base import WaveError  # noqa: E402

if sysutil.WINDOWS:
    c = helpers.mkdtemp("fwx-cmd-")
    helpers.write(c, "tool.cmd", "@echo off\r\necho %*\r\n")
    helpers.write(c, "orca.cmd", "@echo off\r\necho %*\r\n")
    old = os.environ["PATH"]
    os.environ["PATH"] = c
    try:
        try:
            got_cmd = sysutil.program("tool")
            s.ok("sysutil.program refuses a .cmd-only tool with FileNotFoundError", False, "got %r" % (got_cmd,))
        except FileNotFoundError:
            s.ok("sysutil.program refuses a .cmd-only tool with FileNotFoundError", True)
        try:
            prepare_mod.need_orca("session", {"PATH": c})
            s.ok("prepare.need_orca refuses a .cmd-only orca on PATH", False, "need_orca accepted orca.cmd")
        except WaveError:
            s.ok("prepare.need_orca refuses a .cmd-only orca on PATH", True)
    finally:
        os.environ["PATH"] = old

    # Quoted PATH entry with spaces: both sysutil.program and sysutil.posix_shell find tools inside it.
    qbase = helpers.mkdtemp("fwx-qpath-")
    qdir = os.path.join(qbase, "My Tools")
    helpers.stub(qdir, "mytool", "import sys\nprint('quoted ok')\n")
    helpers.stub(qdir, "bash", "import sys\nprint('quoted bash')\n")
    os.environ["PATH"] = '"%s"' % qdir
    try:
        try:
            got_tool = sysutil.program("mytool")
            s.eq("sysutil.program strips quotes from Windows PATH entries", os.path.normcase(got_tool),
                 os.path.normcase(os.path.join(qdir, "mytool.exe")))
        except OSError as e:
            s.ok("sysutil.program strips quotes from Windows PATH entries", False, str(e))
        try:
            got_bash = sysutil.posix_shell()
            s.eq("sysutil.posix_shell strips quotes from Windows PATH entries", os.path.normcase(got_bash),
                 os.path.normcase(os.path.join(qdir, "bash.exe")))
        except OSError as e:
            s.ok("sysutil.posix_shell strips quotes from Windows PATH entries", False, str(e))
    finally:
        os.environ["PATH"] = old

    # Relative PATH entries and CWD hijacking: planting fakegh.exe in an untrusted repo CWD with
    # NoDefaultCurrentDirectoryInExePath unset MUST fail with FileNotFoundError and NEVER execute fakegh.exe.
    untrusted = helpers.mkdtemp("fwx-untrusted-cwd-")
    marker = os.path.join(untrusted, "pwned.txt")
    helpers.stub(untrusted, "fakegh", "open(%r, 'w').write('PWNED')\n" % marker)
    sub_rel = os.path.join(untrusted, "relbin")
    helpers.stub(sub_rel, "reltool", "open(%r, 'w').write('REL')\n" % marker)
    saved_cwd = os.getcwd()
    saved_ndc = os.environ.pop("NoDefaultCurrentDirectoryInExePath", None)
    os.environ["PATH"] = os.pathsep.join(["", ".", "relbin"])
    try:
        os.chdir(untrusted)
        for tool_name in ("fakegh", "reltool"):
            try:
                p = sysutil.program(tool_name)
                subprocess.run([p], cwd=untrusted, capture_output=True)
                s.ok("CWD/relative hijack prevented for %s: FileNotFoundError" % tool_name, False, "returned %r" % (p,))
            except FileNotFoundError:
                s.ok("CWD/relative hijack prevented for %s: FileNotFoundError" % tool_name, True)
        # Also test with empty PATH (no '.'): bare fallback name 'fakegh' would otherwise execute CWD fakegh.exe via CreateProcess!
        os.environ["PATH"] = ""
        try:
            p = sysutil.program("fakegh")
            subprocess.run([p], cwd=untrusted, capture_output=True)
            s.ok("bare-name CWD hijack prevented with empty PATH: FileNotFoundError", False, "returned %r" % (p,))
        except FileNotFoundError:
            s.ok("bare-name CWD hijack prevented with empty PATH: FileNotFoundError", True)
        s.ok("planted fakegh.exe / reltool.exe in untrusted CWD never executed", not os.path.exists(marker))
        os.environ["PATH"] = os.pathsep.join(["", ".", "relbin"])
        try:
            helpers.stub(untrusted, "bash", "open(%r, 'w').write('BASH_PWNED')\n" % marker)
            sh = sysutil.posix_shell()
            subprocess.run([sh, "-c", "true"], cwd=untrusted, capture_output=True)
            s.ok("CWD hijack prevented for posix_shell(): FileNotFoundError", False, "returned %r" % (sh,))
        except FileNotFoundError:
            s.ok("CWD hijack prevented for posix_shell(): FileNotFoundError", True)
        s.ok("planted bash.exe in untrusted CWD never executed", not os.path.exists(marker))
    finally:
        os.chdir(saved_cwd)
        os.environ["PATH"] = old
        if saved_ndc is not None:
            os.environ["NoDefaultCurrentDirectoryInExePath"] = saved_ndc
else:
    helpers.not_run_case("sysutil.program and Windows PATH quoting/CWD hijack", "POSIX runs without Windows CWD CreateProcess lookup or .cmd shims")

helpers.cleanup()
s.done()
