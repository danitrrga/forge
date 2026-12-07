#!/usr/bin/env python3
"""An npm-installed MCP server on Windows (heal 04): npm puts `npx` and every server's bin on PATH as a `.cmd` shim, which
sysutil.find_program (an .exe or .com only) does not accept and Claude Code does not start without `cmd /c`. The engine writes
such a server, with no per-OS data, as Claude Code's documented native-Windows form, `cmd /c <program> args...`: the command is
the absolute cmd.exe found on PATH and the program the shim's absolute path (never a bare name, which Windows would look up in
the current folder first). The same form reaches ~/.claude.json and Codex's config (mcp.resolved_server) and agy's
(_resolve_agy_server); mcp.missing_program then counts the server as one this machine can start. A server found nowhere is
still left out, and a program found as an .exe is written as it is.

Runs in child processes with sysutil.WINDOWS patched on (on Linux too) and PATH a toy folder holding a fake cmd.exe, a
`toy-npx.cmd`, a `toy-bat.bat` and a `toy-exe.exe`. A last case with WINDOWS off proves the POSIX output does not change.

Red on 668b77b + lanes B and C merged (a4e447d), this file as it is:
  FAIL shim: missing_program says it can start = 'its program toy-npx is not in a PATH folder on this machine', want None
  FAIL shim: resolved_server writes cmd /c <shim> args = ('toy-npx', ['-y', 'pkg']), want ('<bin>/cmd.exe', ['/c', '<bin>/toy-npx.cmd', '-y', 'pkg'])
  FAIL shim: agy writes cmd /c <shim> args (the same)
  FAIL bat: resolved_server (the same, toy-bat.bat)
  FAIL absolute .cmd: missing_program says it can start = 'its program ... is not an .exe or .com, so Windows cannot start it'
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures, looked = [], [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


PROBE = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from forge import sysutil
if sys.argv[2] == "on" and not sysutil.WINDOWS:  # Windows patched on elsewhere: PATH's folders as POSIX ones (no drive letter)
    import os
    sysutil._path_dirs = lambda path=None: [d for d in os.environ["PATH"].split(os.pathsep) if os.path.isabs(d)]
sysutil.WINDOWS = sys.argv[2] == "on"
from forge import mcp
from forge.adapters import agy
reg = json.loads(sys.argv[3])
out = {}
for name, regdef in reg.items():
    d = mcp.resolved_server(name, regdef, {}, [])
    a = agy._resolve_agy_server(name, regdef, {}, []) or {}
    out[name] = {"missing": mcp.missing_program(regdef), "cmd": [d.get("command"), d.get("args")],
                 "agy": [a.get("command"), a.get("args")]}
print(json.dumps(out))
"""


def probe(top, windows, registry, bin_dir):
    env = sandbox.bare_env(os.path.join(top, "home"), os.path.join(top, "tmp"), PATH=bin_dir)
    r = subprocess.run([sys.executable, "-c", PROBE, sandbox.FORGE, "on" if windows else "off", json.dumps(registry)],
                       env=env, capture_output=True, text=True, timeout=120)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        failures.append("probe ran = %r" % (r.stdout + r.stderr)[-800:])
        return {}


def main():
    top = sandbox.mkdtemp("mcp-cmd-shim-")
    bin_dir = os.path.join(top, "bin")
    for d in (bin_dir, os.path.join(top, "home"), os.path.join(top, "tmp")):
        os.makedirs(d)
    for n in ("cmd.exe", "toy-npx.cmd", "toy-bat.bat", "toy-exe.exe"):
        with open(os.path.join(bin_dir, n), "w") as fh:
            fh.write("@echo off\n")
        os.chmod(os.path.join(bin_dir, n), 0o755)
    cmd_exe, npx, bat = (os.path.join(bin_dir, n) for n in ("cmd.exe", "toy-npx.cmd", "toy-bat.bat"))
    registry = {"shim": {"type": "stdio", "command": "toy-npx", "args": ["-y", "pkg"]},
                "bat": {"type": "stdio", "command": "toy-bat"},
                "absolute": {"type": "stdio", "command": npx, "args": ["x"]},
                "exe": {"type": "stdio", "command": "toy-exe", "args": ["x"]},
                "nowhere": {"type": "stdio", "command": "toy-none", "args": ["x"]}}
    got = probe(top, True, registry, bin_dir)
    if got:
        want("shim: missing_program says it can start", got["shim"]["missing"], None)
        want("shim: resolved_server writes cmd /c <shim> args", got["shim"]["cmd"], [cmd_exe, ["/c", npx, "-y", "pkg"]])
        want("shim: agy writes cmd /c <shim> args", got["shim"]["agy"], [cmd_exe, ["/c", npx, "-y", "pkg"]])
        want("bat: resolved_server writes cmd /c <bat>", got["bat"]["cmd"], [cmd_exe, ["/c", bat]])
        want("absolute .cmd: missing_program says it can start", got["absolute"]["missing"], None)
        want("absolute .cmd: resolved_server writes cmd /c <it> args", got["absolute"]["cmd"], [cmd_exe, ["/c", npx, "x"]])
        want("exe: written as it is (control)", got["exe"]["cmd"], ["toy-exe", ["x"]])
        want("nowhere: still left out (control)", got["nowhere"]["missing"] is not None, True)
        want("nowhere: written as it is where a caller asks (control)", got["nowhere"]["cmd"], ["toy-none", ["x"]])
    got = probe(top, False, registry, bin_dir)
    if got:
        want("POSIX: a .cmd beside the name changes nothing", got["shim"]["cmd"], ["toy-npx", ["-y", "pkg"]])
        want("POSIX: agy unchanged", got["shim"]["agy"], ["toy-npx", ["-y", "pkg"]])
    sandbox.cleanup()
    for f in failures:
        print("FAIL", f)
    print("test_mcp_cmd_shim: %d checks, %d failures" % (looked[0], len(failures)))
    return 1 if failures or not looked[0] else 0


if __name__ == "__main__":
    sys.exit(main())
