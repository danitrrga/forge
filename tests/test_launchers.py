#!/usr/bin/env python3
"""forge starts where only `python` (or only the `py` launcher) is on PATH: the githooks and bin/forge.cmd.

A stock Windows has no `python3` (or only the Store's stub, which runs nothing), so a hook that runs bin/forge through its
`#!/usr/bin/env python3` line refuses every commit. The githooks run bin/forge through the first of `python3` and `python`
that runs; bin/forge.cmd, for cmd.exe and PowerShell, through `python` or else `py -3`. Each case puts a stub interpreter
on a PATH that holds no other Python, in a folder whose path has a space, and reads what the stub was given: bin/forge's
path, then the arguments as they were typed, and the stub's exit code back out of the launcher.

The bin/forge.cmd cases need cmd.exe: elsewhere they print NOT RUN and the githooks cases carry the file.

Red before (githooks/pre-commit ran "$forge" directly), Linux:
  FAIL pre-commit, python only: the stub's arguments = None, want ['<toy>/bin/forge', 'lint', '--staged']
  (its stderr: /usr/bin/env: 'python3': No such file or directory)
"""
import os
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

FORGE = sandbox.FORGE
WINDOWS = os.name == "nt"
failures = []
notrun = []
looked = [0]
PYTHONS = ("python", "python3", "py")


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def stub(bin_dir, name, log, code):
    """`name` on PATH: logs its arguments one per line and exits `code`; `-c ...` (the launchers' probe) exits 0."""
    p = os.path.join(bin_dir, name)
    with open(p, "w", newline="\n") as fh:
        fh.write('#!/bin/sh\n[ "$1" = "-c" ] && exit 0\n[ "$1" = "-3" ] && shift\n'
                 'for a in "$@"; do printf "%%s\\n" "$a"; done > "%s"\nexit %d\n' % (log.replace("\\", "/"), code))
    os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if WINDOWS:  # cmd.exe finds a command through PATHEXT: the raw command line, as the launcher passed it
        with open(p + ".cmd", "w", newline="\r\n") as fh:
            fh.write('@echo off\nif "%%~1"=="-c" exit /b 0\nif "%%~1"=="-3" if "%%~2"=="-c" exit /b 0\n'
                     'echo %%*> "%s"\nexit /b %d\n' % (log, code))


def tool_path(tmp, tools):
    """A PATH holding `tools` and no Python: each tool's own folder, or a link to the tool where that folder holds a Python
    (/usr/bin on Linux)."""
    links = os.path.join(tmp, "tools")
    os.makedirs(links, exist_ok=True)
    dirs = []
    for t in tools:
        where = shutil.which(t)
        if not where:
            return None
        d = os.path.dirname(where)
        if any(shutil.which(py, path=d) for py in PYTHONS):
            os.symlink(where, os.path.join(links, t))
            d = links
        if d not in dirs:
            dirs.append(d)
    return dirs


def read(log):
    if not os.path.exists(log):
        return None
    with open(log) as fh:
        return fh.read()


def githook_cases(tmp):
    hook_tools = ["git", "sh", "tr", "sed", "cat"]
    dirs = tool_path(tmp, hook_tools)
    if dirs is None:
        notrun.append("githooks cases: one of %s is not on PATH" % hook_tools)
        return
    for py in ("python", "python3"):
        top = os.path.join(tmp, "a repo %s" % py)
        os.makedirs(os.path.join(top, "bin"))
        shutil.copy2(os.path.join(FORGE, "bin", "forge"), os.path.join(top, "bin", "forge"))
        shutil.copytree(os.path.join(FORGE, "githooks"), os.path.join(top, "githooks"))
        sandbox.git(top, "init", "-q")
        with open(os.path.join(top, "a.txt"), "w") as fh:
            fh.write("a\n")
        sandbox.git(top, "add", "a.txt")
        bin_dir = os.path.join(tmp, "bin " + py)
        os.makedirs(bin_dir)
        log = os.path.join(tmp, "log-" + py)
        stub(bin_dir, py, log, 0)
        env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join([bin_dir] + dirs))
        forge = os.path.join(top, "bin", "forge")
        for hook, args, rest in (("pre-commit", [], ["lint", "--staged"]),
                                 ("commit-msg", ["msg file"], ["lint", "--message", "msg file"])):
            if os.path.exists(log):
                os.remove(log)
            r = subprocess.run([shutil.which("sh"), os.path.join("githooks", hook)] + args, cwd=top, env=env,
                               capture_output=True, text=True)
            got = read(log)
            want("%s, %s only: the stub's arguments (its stderr: %s)" % (hook, py, r.stderr.strip()[-200:]),
                 got.splitlines() if got is not None else None, [forge.replace("\\", "/") if WINDOWS else forge] + rest)
            want("%s, %s only: exit code" % (hook, py), r.returncode, 0)
    # Neither runs: the hook refuses and says why.
    top = os.path.join(tmp, "a repo python")
    env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join(dirs))
    r = subprocess.run([shutil.which("sh"), os.path.join("githooks", "pre-commit")], cwd=top, env=env, capture_output=True, text=True)
    want("pre-commit, no Python: exit code", r.returncode, 1)
    want("pre-commit, no Python: it names python3 and python", "neither python3 nor python" in r.stderr, True)


def cmd_cases(tmp):
    if not WINDOWS:
        notrun.append("bin/forge.cmd cases: no cmd.exe here")
        return
    system = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
    want("bin/forge.cmd exists", os.path.exists(os.path.join(FORGE, "bin", "forge.cmd")), True)
    if not os.path.exists(os.path.join(FORGE, "bin", "forge.cmd")):
        return
    copy = os.path.join(tmp, "a checkout", "bin")
    os.makedirs(copy)
    for name in ("forge", "forge.cmd"):
        shutil.copy2(os.path.join(FORGE, "bin", name), os.path.join(copy, name))
    launcher = os.path.join(copy, "forge.cmd")
    args = ["a b", "--flag"]
    for py in ("python", "py"):
        bin_dir = os.path.join(tmp, "cmd bin " + py)
        os.makedirs(bin_dir)
        log = os.path.join(tmp, "cmd-log-" + py)
        stub(bin_dir, py, log, 3)
        env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join([bin_dir, system]),
                               PATHEXT=".COM;.EXE;.BAT;.CMD")
        r = subprocess.run([launcher] + args, env=env, capture_output=True, text=True)
        got = read(log)
        want("bin/forge.cmd, %s only: the stub's command line (stderr: %s)" % (py, r.stderr.strip()[-200:]),
             got.strip() if got is not None else None,
             ("-3 " if py == "py" else "") + subprocess.list2cmdline([os.path.join(copy, "forge")] + args))
        want("bin/forge.cmd, %s only: the stub's exit code comes back" % py, r.returncode, 3)
    env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=system, PATHEXT=".COM;.EXE;.BAT;.CMD")
    r = subprocess.run([launcher, "doctor"], env=env, capture_output=True, text=True)
    want("bin/forge.cmd, no Python: exit code", r.returncode, 1)
    want("bin/forge.cmd, no Python: it says what to install", "python.org" in r.stderr, True)


def main():
    tmp = sandbox.mkdtemp("launchers-")
    os.makedirs(os.path.join(tmp, "home"))
    githook_cases(tmp)
    cmd_cases(tmp)
    want("checks looked at", looked[0] >= 8, True)
    for n in notrun:
        print("NOT RUN " + n)
    for f in failures:
        print("FAIL " + f)
    print("%d check(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
