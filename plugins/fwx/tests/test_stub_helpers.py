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

# sysutil.program never names a .bat or .cmd: cmd.exe would parse the arguments (an `&` in a branch name runs a command). Seen red on
# Windows 11 with program() returning shutil.which's answer:
#   FAIL: sysutil.program does not resolve a .cmd shim: got '...\\fwx-cmd-...\\tool.CMD', want 'tool'
if sysutil.WINDOWS:
    c = helpers.mkdtemp("fwx-cmd-")
    helpers.write(c, "tool.cmd", "@echo off\r\necho %*\r\n")
    old = os.environ["PATH"]
    os.environ["PATH"] = c + os.pathsep + old
    try:
        s.eq("sysutil.program does not resolve a .cmd shim", sysutil.program("tool"), "tool")
    finally:
        os.environ["PATH"] = old
else:
    helpers.not_run_case("sysutil.program and a .cmd shim", "POSIX runs a program by name, no cmd.exe between")

helpers.cleanup()
s.done()
