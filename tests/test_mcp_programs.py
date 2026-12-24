#!/usr/bin/env python3
"""Which MCP servers a machine writes, and how a Windows program is written (heal 04).

The rule (mcp.missing_program, mcp.windows_argv):
  * a server whose command is a path (absolute, `~/...`, `<ROOT>/...`) is left out only when that file is not on this machine;
    on Windows also when it is not a file Windows starts: an .exe or .com, or an npm cmd-shim (below);
  * a bare program name is never left out on Linux or macOS: SessionStart inherits Claude Code's launch PATH, which may lack
    what a shell's PATH has (mise's node), and a server must not vanish at SessionStart and come back on a manual sync;
  * on Windows a bare name is resolved to an absolute .exe/.com on PATH, or to an npm cmd-shim on PATH, or left out (never
    written bare: Windows looks a bare name up in the current folder first).
An npm cmd-shim (`npx.cmd` and every npm server bin) is never written behind `cmd /c`, which re-parses its command line (`&`,
`%VAR%`): its fixed format names the script, `"%dp0%\\...\\cli.js" %*`, and node is `%dp0%\\node.exe` when there, else node on
PATH. It is written as `<node.exe> <script> args...`, a plain argv with no shell, after agy's `${VAR}` substitution. The
`npx.cmd` and `npm.cmd` that Node's installer puts beside node.exe have a form of their own and are read the same way. A batch
file that is neither, or whose script is missing, is left out naming why.

Child processes with sysutil.WINDOWS patched on (PATH's folders read as they are where the host is not Windows), PATH a toy
folder, and one run with it off.

Red on 4a1928f (this file as it is), 8 of 15, Linux and Windows alike (the toy PATH holds no cmd.exe):
  FAIL npm shim in a spaced folder: can start = 'its program toy-npx is a batch file and cmd.exe is in no PATH folder', want None
  FAIL npm shim in a spaced folder: node plus script, the args verbatim = ['toy-npx', ['-y', 'x&echo.INJECTED-ARG', '%USERNAME%']], want ['<nodejs>/node.exe', ['<nodejs>/node_modules/toy/cli.js', '-y', 'x&echo.INJECTED-ARG', '%USERNAME%']]
  FAIL agy: the same argv (the same)
  FAIL agy: the secret is substituted before, and passed whole = ['toy-npx', ['abc&echo.INJECTED-SECRET']], want ['<nodejs>/node.exe', ['<nodejs>/node_modules/toy/cli.js', 'abc&echo.INJECTED-SECRET']]
  FAIL old-format shim: node from PATH = ['toy-old', ['x']], want ['<bin2>/node.exe', ['<old>/node_modules/old/bin.js', 'x']]
  FAIL a batch file that is no npm shim: left out, saying so = False, want True
  FAIL a bare name found as an .exe: written as its absolute path = ['toy-exe', ['x']], want ['<bin>/toy-exe.exe', ['x']]
  FAIL POSIX: a bare name on no PATH folder is still written = 'its program toy-none is not in a PATH folder on this machine', want None
Red before the installer's form was read:
  FAIL the installer's npx.cmd: can start = 'its program <nodejs>/npx.cmd is a batch file that is no npm cmd-shim, which Windows does not start without cmd', want None
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures, looked = [], [0]

# npm's cmd-shim, the two formats it has written (the current one, and the one before 2019)
SHIM_NEW = ('@ECHO off\r\nGOTO start\r\n:find_dp0\r\nSET dp0=%~dp0\r\nEXIT /b\r\n:start\r\nSETLOCAL\r\nCALL :find_dp0\r\n\r\n'
            'IF EXIST "%dp0%\\node.exe" (\r\n  SET "_prog=%dp0%\\node.exe"\r\n) ELSE (\r\n  SET "_prog=node"\r\n'
            '  SET PATHEXT=%PATHEXT:;.JS;=;%\r\n)\r\n\r\nendLocal & goto #_undefined_# 2>NUL || title %COMSPEC% & '
            '"%_prog%"  "%dp0%\\{script}" %*\r\n')
SHIM_OLD = ('@IF EXIST "%~dp0\\node.exe" (\r\n  "%~dp0\\node.exe"  "%~dp0\\{script}" %*\r\n) ELSE (\r\n  @SETLOCAL\r\n'
            '  @SET PATHEXT=%PATHEXT:;.JS;=;%\r\n  node  "%~dp0\\{script}" %*\r\n)\r\n')
# The npx.cmd of Node's installer and zip, whole; npm.cmd is the same text with NPM for NPX and npm-cli.js for npx-cli.js.
NODE_NPX = (":: Created by npm, please don't edit manually.\r\n@ECHO OFF\r\n\r\nSETLOCAL\r\n\r\n"
            'SET "NODE_EXE=%~dp0\\node.exe"\r\nIF NOT EXIST "%NODE_EXE%" (\r\n  SET "NODE_EXE=node"\r\n)\r\n\r\n'
            'SET "NPM_PREFIX_JS=%~dp0\\node_modules\\npm\\bin\\npm-prefix.js"\r\n'
            'SET "NPX_CLI_JS=%~dp0\\node_modules\\npm\\bin\\npx-cli.js"\r\n'
            'FOR /F "delims=" %%F IN (\'CALL "%NODE_EXE%" "%NPM_PREFIX_JS%"\') DO (\r\n'
            '  SET "NPM_PREFIX_NPX_CLI_JS=%%F\\node_modules\\npm\\bin\\npx-cli.js"\r\n)\r\n'
            'IF EXIST "%NPM_PREFIX_NPX_CLI_JS%" (\r\n  SET "NPX_CLI_JS=%NPM_PREFIX_NPX_CLI_JS%"\r\n)\r\n\r\n'
            '"%NODE_EXE%" "%NPX_CLI_JS%" %*\r\n')


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


PROBE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from plasma import sysutil
if sys.argv[2] == "on" and not sysutil.WINDOWS:  # Windows patched on elsewhere: PATH's folders as they are (no drive letter)
    sysutil._path_dirs = lambda path=None: [d for d in (os.environ["PATH"] if path is None else path).split(os.pathsep) if os.path.isabs(d)]
sysutil.WINDOWS = sys.argv[2] == "on"
from plasma import mcp
from plasma.adapters import agy
reg, secrets = json.loads(sys.argv[3]), json.loads(sys.argv[4])
out = {}
for name, regdef in reg.items():
    d = mcp.resolved_server(name, regdef, secrets, [])
    a = agy._resolve_agy_server(name, regdef, secrets, []) or {}
    out[name] = {"missing": mcp.missing_program(regdef), "cmd": [d.get("command"), d.get("args")],
                 "agy": [a.get("command"), a.get("args")]}
print(json.dumps(out))
"""


def probe(top, windows, registry, path, secrets=None):
    env = sandbox.bare_env(os.path.join(top, "home"), os.path.join(top, "tmp"), PATH=path)
    r = subprocess.run([sys.executable, "-c", PROBE, sandbox.PLASMA, "on" if windows else "off", json.dumps(registry),
                        json.dumps(secrets or {})], env=env, capture_output=True, text=True, timeout=120)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        failures.append("probe ran = %r" % (r.stdout + r.stderr)[-800:])
        return {}


def put(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as fh:
        fh.write(text)
    os.chmod(path, 0o755)
    return path


def main():
    top = sandbox.mkdtemp("mcp-programs-")
    for d in ("home", "tmp"):
        os.makedirs(os.path.join(top, d))
    nodejs = os.path.join(top, "Program Files", "nodejs")  # a spaced folder, as on Windows
    bin_dir, bin2, old = (os.path.join(top, n) for n in ("bin", "bin2", "old"))
    node = put(os.path.join(nodejs, "node.exe"))
    script = put(os.path.join(nodejs, "node_modules", "toy", "cli.js"))
    put(os.path.join(nodejs, "toy-npx.cmd"), SHIM_NEW.replace("{script}", "node_modules\\toy\\cli.js"))
    put(os.path.join(nodejs, "toy-gone.cmd"), SHIM_NEW.replace("{script}", "node_modules\\gone\\cli.js"))
    npm_bin = os.path.join(nodejs, "node_modules", "npm", "bin")
    npx_script, npm_script = put(os.path.join(npm_bin, "npx-cli.js")), put(os.path.join(npm_bin, "npm-cli.js"))
    put(os.path.join(nodejs, "npx.cmd"), NODE_NPX)
    put(os.path.join(nodejs, "npm.cmd"), NODE_NPX.replace("NPX_CLI", "NPM_CLI").replace("npx-cli", "npm-cli"))
    node2 = put(os.path.join(bin2, "node.exe"))
    old_script = put(os.path.join(old, "node_modules", "old", "bin.js"))
    put(os.path.join(old, "toy-old.cmd"), SHIM_OLD.replace("{script}", "node_modules\\old\\bin.js"))
    put(os.path.join(bin_dir, "toy-bat.bat"), "@echo off\r\nsomething.exe %*\r\n")
    # the installer's last line in a batch file that is not npm's, and npm's file with a step added after it
    put(os.path.join(bin_dir, "toy-own.cmd"), NODE_NPX.split("\r\n", 1)[1])
    put(os.path.join(bin_dir, "toy-more.cmd"), NODE_NPX + "something.exe\r\n")
    exe = put(os.path.join(bin_dir, "toy-exe.exe"))
    path = os.pathsep.join([bin2, nodejs, old, bin_dir])  # bin2 first: node on PATH is bin2's, not the one beside npx
    hostile = ["-y", "x&echo.INJECTED-ARG", "%USERNAME%"]
    registry = {"shim": {"type": "stdio", "command": "toy-npx", "args": hostile},
                "secret": {"type": "stdio", "command": "toy-npx", "args": ["${TOY_SECRET}"]},
                "old": {"type": "stdio", "command": "toy-old", "args": ["x"]},
                "bat": {"type": "stdio", "command": "toy-bat"},
                "npx": {"type": "stdio", "command": "npx", "args": hostile},
                "npm": {"type": "stdio", "command": "npm", "args": ["exec", "x"]},
                "own": {"type": "stdio", "command": "toy-own"},
                "more": {"type": "stdio", "command": "toy-more"},
                "gone": {"type": "stdio", "command": "toy-gone"},
                "exe": {"type": "stdio", "command": "toy-exe", "args": ["x"]},
                "absexe": {"type": "stdio", "command": exe, "args": ["x"]},
                "nowhere": {"type": "stdio", "command": "toy-none", "args": ["x"]},
                "nofile": {"type": "stdio", "command": os.path.join(top, "no-such-launcher"), "args": []}}
    secrets = {"TOY_SECRET": "abc&echo.INJECTED-SECRET"}
    got = probe(top, True, registry, path, secrets)
    if got:
        want("npm shim in a spaced folder: can start", got["shim"]["missing"], None)
        want("npm shim in a spaced folder: node plus script, the args verbatim", got["shim"]["cmd"], [node, [script] + hostile])
        want("agy: the same argv", got["shim"]["agy"], [node, [script] + hostile])
        want("agy: the secret is substituted before, and passed whole", got["secret"]["agy"], [node, [script, secrets["TOY_SECRET"]]])
        want("old-format shim: node from PATH", got["old"]["cmd"], [node2, [old_script, "x"]])
        want("a batch file that is no npm shim: left out, saying so",
             isinstance(got["bat"]["missing"], str) and "npm" in got["bat"]["missing"], True)
        want("the installer's npx.cmd: can start", got["npx"]["missing"], None)
        want("the installer's npx.cmd: node beside it plus npm's npx-cli.js, the args verbatim", got["npx"]["cmd"], [node, [npx_script] + hostile])
        want("the installer's npm.cmd: node beside it plus npm-cli.js", got["npm"]["cmd"], [node, [npm_script, "exec", "x"]])
        for name in ("own", "more"):
            want("a batch file that only looks like the installer's (%s): left out" % name, "no npm cmd-shim" in (got[name]["missing"] or ""), True)
        want("a shim whose script is missing: left out", isinstance(got["gone"]["missing"], str), True)
        want("a bare name found as an .exe: written as its absolute path", got["exe"]["cmd"], [exe, ["x"]])
        want("an absolute .exe: unchanged (control)", got["absexe"]["cmd"], [exe, ["x"]])
        want("a bare name found nowhere: left out (control)", isinstance(got["nowhere"]["missing"], str), True)
        want("a path that is no file: left out", isinstance(got["nofile"]["missing"], str), True)
    got = probe(top, False, registry, path, secrets)
    if got:
        want("POSIX: a .cmd beside the name changes nothing", got["shim"]["cmd"], ["toy-npx", hostile])
        want("POSIX: agy unchanged", got["shim"]["agy"], ["toy-npx", hostile])
        want("POSIX: a bare name on no PATH folder is still written", got["nowhere"]["missing"], None)
        want("POSIX: a path that is no file is left out (control)", isinstance(got["nofile"]["missing"], str), True)
    sandbox.cleanup()
    for f in failures:
        print("FAIL", f)
    print("test_mcp_programs: %d checks, %d failures" % (looked[0], len(failures)))
    return 1 if failures or not looked[0] else 0


if __name__ == "__main__":
    sys.exit(main())
