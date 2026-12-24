#!/usr/bin/env python3
"""plasma starts where only `python` (or only the `py` launcher) is on PATH: the githooks and bin/plasma.cmd.

A stock Windows has no `python3` (or only the Store's stub, which runs nothing), so a hook that runs bin/plasma through its
`#!/usr/bin/env python3` line refuses every commit. The githooks run bin/plasma through the first of `python3` and `python`
that runs; bin/plasma.cmd, for cmd.exe and PowerShell, through `python` or else `py -3`. Each case puts a stub interpreter
on a PATH that holds no other Python, in a folder whose path has a space, and reads what the stub was given: bin/plasma's
path, then the arguments as they were typed, and the stub's exit code back out of the launcher.

The bin/plasma.cmd cases need cmd.exe: elsewhere they print NOT RUN and the githooks cases carry the file.

Why bin/plasma.cmd is written as it is (kept here, since its size matters):
  - `python3` is not looked for: a stock Windows has none, or the Store's stub. Each candidate is probed first, since the Store's
    `python` stub is on PATH and runs nothing.
  - NoDefaultCurrentDirectoryInExePath: a bare name is looked up on PATH only, never in the working folder (a python.bat there would run).
  - The arguments pass through cmd.exe's own parsing once (no `call` before the program, which would parse them twice and expand %VAR%
    in them): an argument holding `"` together with & | < > ^ can still be read by cmd as a command. A program that passes arguments
    it did not write runs `python bin/plasma ...` instead.
  - cmd.exe reads the file again after each line, at the place where it was, so an update that replaces the file would have it run
    whatever stands there now. `& call exit /b %%errorlevel%%` is read with the run line, and nothing after it; `call` reads the exit
    code after the program ended, where a plain `& exit /b %errorlevel%` gives the one from before it. No space before the `&`: it
    would become part of an argument whose quote is still open. A quote left open swallows that ending: the line below it ends the file.
  - Under 990 bytes with CRLF: the files before this one go on at byte 1077 or 1268 of the file that replaces them, and past its end
    cmd stops with the right exit code.
Red on the file before: "replaced while it ran: runs = 2, want 1" and "size with CRLF = 1441, under 990 = False, want True"; with
`& exit /b` as the ending: "exit 77, replaced while it ran: exit code = 0, want 77".

Red before (githooks/pre-commit ran "$plasma" directly), Linux:
  FAIL pre-commit, python only: the stub's arguments = None, want ['<toy>/bin/plasma', 'lint', '--staged']
  (its stderr: /usr/bin/env: 'python3': No such file or directory)
Red on the hooks before 14.5/T5 (no -P, no --root, the engine from `git rev-parse --show-toplevel`), the same files, run with the new
expectation: the stub's arguments = ['<toy>/bin/plasma', 'lint', '--staged'], want ['-P', '<toy>/bin/plasma', 'lint', '--root', '<toy>', '--staged'].
Red in CI at 4c6ca956, Windows (the Portable job; sh found in Git\\bin, which holds no cygpath): "FileNotFoundError: [WinError 2] The system cannot
find the file specified" in native(); reproduced here with Git\\bin first on PATH.
Red in CI at 04e35830, Windows (the toy folder under /tmp, which a Windows shell spells that way): the stub's arguments =
['-P', '/tmp/a repo python/bin/plasma', 'lint', ...], want ['-P', 'C:/.../a repo python/bin/plasma', 'lint', ...]; reproduced here with TMPDIR
under the Temp folder. Linux and macOS (the toy PATH linked no dirname): 'githooks/pre-commit: 6: dirname: not found', exit code 1.
Red in CI at 4457291a, Windows (cygpath ran in the runner's environment, not the hook's): "the stub's arguments = ['-P', 'C:/Users/<8.3 short
name>/AppData/Local/Temp/a repo python/bin/plasma', ...], want ['-P', 'C:/Users/<long name>/AppData/Local/Temp/launchers-xxxx/a repo python/bin/plasma', ...]".
"""
import concurrent.futures
import json
import os
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

PLASMA = sandbox.PLASMA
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
    """`name` on PATH: logs its arguments one per line and exits `code`; `-c ...`, `-P -c ...`, `-3 -c ...` and `-3 -P -c ...` (the launchers' probe) exit 0."""
    p = os.path.join(bin_dir, name)
    with open(p, "w", newline="\n") as fh:
        fh.write('#!/bin/sh\n[ "$1" = "-c" ] && exit 0\n[ "$1" = "-P" ] && [ "$2" = "-c" ] && exit 0\n'
                 '[ "$1" = "-3" ] && [ "$2" = "-c" ] && exit 0\n[ "$1" = "-3" ] && [ "$2" = "-P" ] && [ "$3" = "-c" ] && exit 0\n'
                 'for a in "$@"; do printf "%%s\\n" "$a"; done > "%s"\nexit %d\n' % (log.replace("\\", "/"), code))
    os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if WINDOWS:  # cmd.exe finds a command through PATHEXT: the raw command line, as the launcher passed it
        with open(p + ".cmd", "w", newline="\r\n") as fh:
            fh.write('@echo off\nif "%%~1"=="-c" exit /b 0\nif "%%~1"=="-P" if "%%~2"=="-c" exit /b 0\n'
                     'if "%%~1"=="-3" if "%%~2"=="-c" exit /b 0\nif "%%~1"=="-3" if "%%~2"=="-P" if "%%~3"=="-c" exit /b 0\n'
                     'echo %%*> "%s"\nexit /b %d\n' % (log, code))


def tool_path(tmp, tools):
    """A PATH holding `tools` and no Python: each tool's own folder, or a link to the tool where that folder holds a Python
    (/usr/bin on Linux). None, with the reason in `notrun`, when a tool is missing or cannot be linked (Windows without
    Developer Mode refuses a link)."""
    links = os.path.join(tmp, "tools")
    os.makedirs(links, exist_ok=True)
    dirs = []
    for t in tools:
        where = shutil.which(t)
        if not where:
            notrun.append("githooks cases: %s is not on PATH" % t)
            return None
        d = os.path.dirname(where)
        if any(shutil.which(py, path=d) for py in PYTHONS):
            try:
                os.symlink(where, os.path.join(links, t))
            except OSError as e:
                notrun.append("githooks cases: %s shares its folder with a Python and cannot be linked apart (%s)" % (t, e))
                return None
            d = links
        if d not in dirs:
            dirs.append(d)
    return dirs


def native(sh, line, env):
    """The path a Windows shell spells /c/... or /tmp/... as the native Python is given it (C:/...): through cygpath, which the shell
    itself finds (Git for Windows puts sh in Git\\bin and cygpath in Git\\usr\\bin, so no folder of sh holds both), run in the
    environment the hook ran in: /tmp is that environment's temp folder, so the runner's own (a short RUNNER~1 spelling, no toy
    folder) is another place. A line that is not an absolute path is returned as it is."""
    if not WINDOWS or not line.startswith("/"):
        return line
    r = subprocess.run([sh, "-c", 'cygpath -m "$1"', "sh", line], capture_output=True, text=True, env=env)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else line


def read(log):
    if not os.path.exists(log):
        return None
    with open(log) as fh:
        return fh.read()


def githook_cases(tmp):
    hook_tools = ["git", "sh", "tr", "sed", "cat", "dirname"]
    dirs = tool_path(tmp, hook_tools)
    if dirs is None:
        return
    for py in ("python", "python3", "py"):
        top = os.path.join(tmp, "a repo %s" % py)
        os.makedirs(os.path.join(top, "bin"))
        shutil.copy2(os.path.join(PLASMA, "bin", "plasma"), os.path.join(top, "bin", "plasma"))
        shutil.copytree(os.path.join(PLASMA, "githooks"), os.path.join(top, "githooks"))
        sandbox.git(top, "init", "-q")
        with open(os.path.join(top, "a.txt"), "w") as fh:
            fh.write("a\n")
        sandbox.git(top, "add", "a.txt")
        bin_dir = os.path.join(tmp, "bin " + py)
        os.makedirs(bin_dir)
        log = os.path.join(tmp, "log-" + py)
        stub(bin_dir, py, log, 0)
        env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join([bin_dir] + dirs))
        plasma = os.path.join(top, "bin", "plasma")
        tip = "1" * 40
        # The hooks run `python -P bin/plasma lint ...` (the engine found from the hook's own folder) and name the repository they
        # are in with --root; a Windows shell spells the engine's path /c/... or /tmp/..., which a native Python is given converted.
        root = top.replace("\\", "/") if WINDOWS else top
        for hook, args, rest, stdin in (
                ("pre-commit", [], ["lint", "--root", root, "--staged"], None),
                ("commit-msg", ["msg file"], ["lint", "--message", "msg file"], None),
                ("pre-push", ["origin", "https://example.test/repo.git"], ["lint", "--root", root, "--range", "remote:https://example.test/repo.git.." + tip],
                 "refs/heads/x %s refs/heads/x %s\n" % (tip, "0" * 40))):
            if os.path.exists(log):
                os.remove(log)
            r = subprocess.run([shutil.which("sh"), os.path.join("githooks", hook)] + args, cwd=top, env=env,
                               input=stdin or "", capture_output=True, text=True)
            got = read(log)
            lines = None if got is None else [native(shutil.which("sh"), l, env) for l in got.splitlines()]
            prefix = (["-3"] if py == "py" else []) + ["-P", plasma.replace("\\", "/") if WINDOWS else plasma]
            want("%s, %s only: the stub's arguments (its stderr: %s)" % (hook, py, r.stderr.strip()[-200:]),
                 lines, prefix + rest)
            want("%s, %s only: exit code" % (hook, py), r.returncode, 0)
    # Neither runs: the hook refuses and says why.
    top = os.path.join(tmp, "a repo python")
    env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join(dirs))
    r = subprocess.run([shutil.which("sh"), os.path.join("githooks", "pre-commit")], cwd=top, env=env, capture_output=True, text=True)
    want("pre-commit, no Python: exit code", r.returncode, 1)
    want("pre-commit, no Python: it names python3, python and py", "neither python3, python nor py" in r.stderr, True)


def text_cases():
    """What keeps bin/plasma.cmd right when an update replaces it while it runs, read from its text on every system."""
    with open(os.path.join(PLASMA, "bin", "plasma.cmd"), "rb") as fh:
        lines = fh.read().splitlines()
    size = sum(len(l) + 2 for l in lines)
    want("bin/plasma.cmd: size with CRLF = %d, under 990" % size, size < 990, True)
    ends = [l.decode().partition(" %*")[2] for l in lines if l.startswith((b"python -P ", b"py -3 -P "))]
    want("bin/plasma.cmd: what follows the arguments on both run lines", ends, ["& call exit /b %%errorlevel%%"] * 2)


# bin/plasma of the replaced checkout: one line per run, then the real swap to the longer version, then the exit code asked for.
MOVES = """import os, sys
sys.path.insert(0, os.environ["ENGINE"])
from plasma import swap
print("ran", flush=True)
why = swap.move(os.environ["REPO"], os.environ["OLD"], os.environ["NEW"])
if why:
    print(why)
sys.exit(int(sys.argv[1]))
"""


def replaced_cases(tmp, interpreters, system):
    """bin/plasma.cmd replaced by a longer version while it runs, as `plasma update` does: the program runs once, nothing else is
    printed and its exit code comes back."""
    git_dirs = tool_path(tmp, ["git"])
    if git_dirs is None:
        return
    first = os.path.join(tmp, "replaced")
    os.makedirs(os.path.join(first, "bin"))
    shutil.copy2(os.path.join(PLASMA, ".gitattributes"), first)
    launcher = os.path.join(first, "bin", "plasma.cmd")
    shutil.copy2(os.path.join(PLASMA, "bin", "plasma.cmd"), launcher)
    with open(os.path.join(first, "bin", "plasma"), "w", newline="\n") as fh:
        fh.write(MOVES)
    sandbox.git(first, "init", "-q")
    sandbox.git(first, "add", "-A")
    sandbox.git(first, "commit", "-q", "-m", "old")
    old = sandbox.git(first, "rev-parse", "HEAD").strip()
    with open(launcher, "rb") as fh:
        head, _, rest = fh.read().partition(b"\r\n")
    longer = head + b"\r\n" + b"rem a longer text, as a newer version may have\r\n" * 8 + rest
    with open(launcher, "wb") as fh:
        fh.write(longer)
    sandbox.git(first, "commit", "-q", "-a", "-m", "new")
    new = sandbox.git(first, "rev-parse", "HEAD").strip()
    sandbox.git(first, "checkout", "-q", "--detach", old)

    def run(case):
        py, code = case
        repo = os.path.join(tmp, "replaced %s %d" % case)
        shutil.copytree(first, repo)
        env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join([interpreters[py], system] + git_dirs),
                               PATHEXT=".COM;.EXE;.BAT;.CMD", ENGINE=PLASMA, REPO=repo, OLD=old, NEW=new)
        r = subprocess.run([os.path.join(repo, "bin", "plasma.cmd"), str(code)], env=env, capture_output=True, text=True, timeout=120)
        with open(os.path.join(repo, "bin", "plasma.cmd"), "rb") as fh:
            return r, fh.read() == longer

    cases = [(py, code) for py in sorted(interpreters) for code in (0, 1, 2, 77)]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for (py, code), (r, moved) in zip(cases, pool.map(run, cases)):
            label = "bin/plasma.cmd, %s, exit %d, replaced while it ran: " % (py, code)
            want(label + "the longer file is there", moved, True)
            want(label + "runs", r.stdout.splitlines().count("ran"), 1)
            want(label + "printed", (r.stdout, r.stderr), ("ran\n", ""))
            want(label + "exit code", r.returncode, code)


def cmd_cases(tmp):
    if not WINDOWS:
        notrun.append("bin/plasma.cmd cases: no cmd.exe here")
        return
    system = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
    want("bin/plasma.cmd exists", os.path.exists(os.path.join(PLASMA, "bin", "plasma.cmd")), True)
    if not os.path.exists(os.path.join(PLASMA, "bin", "plasma.cmd")):
        return
    # The interpreter is a real one (a venv's python.exe, a copy of py.exe), since a .cmd stub would itself re-parse what it
    # is given; bin/plasma in the copy writes the argv it received and exits 3.
    copy = os.path.join(tmp, "a checkout", "bin")
    os.makedirs(copy)
    shutil.copy2(os.path.join(PLASMA, "bin", "plasma.cmd"), os.path.join(copy, "plasma.cmd"))
    with open(os.path.join(copy, "plasma"), "w") as fh:
        fh.write("import json, os, sys\nopen(os.environ['ARGV_LOG'], 'w', encoding='utf-8').write(json.dumps(sys.argv[1:]))\n"
                 "sys.exit(3)\n")
    launcher = os.path.join(copy, "plasma.cmd")
    interpreters = {}
    venv = os.path.join(tmp, "cmd venv")
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", venv], check=True, capture_output=True)
    interpreters["python"] = os.path.join(venv, "Scripts")
    if shutil.which("py"):
        interpreters["py"] = os.path.join(tmp, "cmd bin py")
        os.makedirs(interpreters["py"])
        shutil.copy2(shutil.which("py"), os.path.join(interpreters["py"], "py.exe"))
    else:
        notrun.append("bin/plasma.cmd through py: no py launcher here")
    # Windows starts a .cmd file as `cmd.exe /c "<file> <arguments>"`, and that line is parsed by cmd.exe before the file runs:
    # %VAR% expands, a bare ^ is eaten, and `"` with & | < > can start a command. No .cmd can undo that (a one-line file that
    # only forwards %* does the same), so bin/plasma.cmd is for a person typing, and a program passing arguments it did not
    # write runs `python bin/plasma`. What bin/plasma.cmd itself must hold: plain arguments arrive as typed, it parses the
    # rest no more than that one-line forwarder does (BARE), and a python.bat in the working folder never runs.
    # Red before (`call` on the run lines, no NoDefaultCurrentDirectoryInExePath):
    #   FAIL bin/plasma.cmd, python, spaces and a flag: nothing else ran = ['HIJACKED'], want []
    # and with the hijack fixed but `call` kept:
    #   FAIL bin/plasma.cmd, python, a quoted caret: the argv bin/plasma got (stderr: ) = ['c ^^ d'], want ['c ^ d']
    work = os.path.join(tmp, "cmd work")
    os.makedirs(work)
    hijack = os.path.join(work, "HIJACKED")
    for name in ("python.bat", "py.bat"):
        with open(os.path.join(work, name), "w", newline="\r\n") as fh:
            fh.write('@echo hijack> "%s"\n' % hijack)
    literal = (("spaces and a flag", ["a b", "--flag"]), ("a quoted caret", ["c ^ d"]))
    hostile = (("a caret", ["a^b"]), ("percent variables", ["%EVIL_ENV%", "hello %SECRET_X%"]),
               ("a quote and a command", ['a"&echo QB_PWN>qb.txt&rem']))
    log = os.path.join(tmp, "argv.json")

    def launch(cmd_file, bin_dir, args, **extra):
        for leftover in [log] + [os.path.join(work, n) for n in os.listdir(work) if n not in ("python.bat", "py.bat")]:
            if os.path.exists(leftover):
                os.remove(leftover)
        env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join([bin_dir, system]),
                               PATHEXT=".COM;.EXE;.BAT;.CMD", ARGV_LOG=log, EVIL_ENV="pwned", SECRET_X="leaked", **extra)
        r = subprocess.run([cmd_file] + args, cwd=work, env=env, capture_output=True, text=True)
        got = read(log)
        return (json.loads(got) if got is not None else None), r.returncode, sorted(
            n for n in os.listdir(work) if n not in ("python.bat", "py.bat")), r.stderr.strip()[-200:]

    for py, bin_dir in sorted(interpreters.items()):
        bare = os.path.join(copy, "bare-%s.cmd" % py)
        with open(bare, "w", newline="\r\n") as fh:
            fh.write('@%s "%%~dp0plasma" %%*\n' % ("py -3" if py == "py" else "python"))
        for label, args in literal:
            got, code, made, err = launch(launcher, bin_dir, args)
            want("bin/plasma.cmd, %s, %s: the argv bin/plasma got (stderr: %s)" % (py, label, err), got, args)
            want("bin/plasma.cmd, %s, %s: its exit code comes back" % (py, label), code, 3)
            want("bin/plasma.cmd, %s, %s: nothing else ran" % (py, label), made, [])
        for label, args in hostile:
            expected = launch(bare, bin_dir, args, NoDefaultCurrentDirectoryInExePath="1")
            got = launch(launcher, bin_dir, args)
            want("bin/plasma.cmd, %s, %s: the argv bin/plasma got, against a one-line forwarder" % (py, label), got[0], expected[0])
            want("bin/plasma.cmd, %s, %s: what ran, against a one-line forwarder" % (py, label), got[2], expected[2])
        # Red without the `exit /b` line under each run line: exit code = 1, want 3 (cmd went on to the next interpreter).
        want("bin/plasma.cmd, %s, a quote left open: exit code" % py, launch(launcher, bin_dir, ['a"b'])[1], 3)
    env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=system, PATHEXT=".COM;.EXE;.BAT;.CMD")
    r = subprocess.run([launcher, "doctor"], env=env, capture_output=True, text=True)
    want("bin/plasma.cmd, no Python: exit code", r.returncode, 1)
    want("bin/plasma.cmd, no Python: it says what to install", "3.11" in r.stderr and "python.org" in r.stderr, True)
    # Pre-3.11 python first on PATH (accepts -c "", rejects -P) with real py -3 behind it: falls through to py -3.
    if "py" in interpreters:
        old_py = os.path.join(tmp, "cmd old python")
        os.makedirs(old_py)
        with open(os.path.join(old_py, "python.cmd"), "w", newline="\r\n") as fh:
            fh.write('@echo off\nif "%~1"=="-c" exit /b 0\nexit /b 2\n')
        got, code, made, err = launch(launcher, os.pathsep.join([old_py, interpreters["py"]]), ["doctor"])
        want("bin/plasma.cmd, pre-3.11 python + py: falls through to py -3 (stderr: %s)" % err, (got, code), (["doctor"], 3))
    replaced_cases(tmp, interpreters, system)


# Each lookup that is followed by a start, asked for a program by name: {place: whether it had one to start}.
LOOKUPS = """
import argparse, contextlib, importlib.util, io, json, os, sys
sys.path.insert(0, sys.argv[1])
from plasma import cli, guard, launch, lib, plugins
spec = importlib.util.spec_from_file_location("prune_worktrees", os.path.join(sys.argv[1], "scripts", "maintenance", "prune_worktrees.py"))
prune = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prune)
def gh():
    try:
        guard.gh_api("GET", "x")
    except guard.GhError as e:
        return "not installed" not in str(e)
    return True
def metrics():
    lib.projects = lambda skipped=None: {"toy": {"project_path": os.getcwd()}}
    os.makedirs(os.path.join(lib.HOME, ".claude", "projects", cli.transcript_key(os.getcwd())), exist_ok=True)
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        cli.main(["metrics", "toy"])
    return "node is not on PATH" not in said.getvalue()
def terminal(word):
    lib.settings = lambda: {"profiles": {"terminal": [word]}}
    return launch._terminal()[0] is not None
print(json.dumps({"plugins": plugins._run(["plasma-tool", "rev-parse"], 30)[0] is not None, "guard": gh(),
                  "prune": prune.run(["plasma-tool", "rev-parse"])[0] != 127, "metrics": metrics(), "terminal": terminal("plasma-tool"),
                  "terminal, with its extension": terminal("plasma-tool.exe"), "terminal, its whole path": terminal(sys.argv[2])}))
"""


def path_cases(tmp):
    """plasma and its hooks start a program only from the folders of PATH. The program is a venv's python.exe under another name, which
    runs the file `rev-parse` it is told to."""
    if not WINDOWS:
        notrun.append("programs from PATH only: these rows are Windows' own")
        return
    work, held = os.path.join(tmp, "path work"), os.path.join(tmp, "path held")
    for d in (work, held):
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", d], check=True, capture_output=True)
    exe = os.path.join(work, "Scripts", "python.exe")
    for name in ("plasma-tool", "git", "node", "gh"):
        shutil.copy2(exe, os.path.join(work, name + ".exe"))
    whole = os.path.join(held, "plasma-tool.exe")
    shutil.copy2(exe, whole)
    shutil.copy2(exe, os.path.join(held, "node.exe"))
    # hooks/ponytail_subagent.py answers a session whose git dir holds the role reviewer: `rev-parse` names such a folder.
    gitdir, cfg = os.path.join(tmp, "path gitdir"), os.path.join(tmp, "path claude")
    os.makedirs(gitdir)
    os.makedirs(os.path.join(cfg, "plugins"))
    with open(os.path.join(gitdir, "apex-worker.json"), "w") as fh:
        json.dump({"role": "reviewer"}, fh)
    with open(os.path.join(work, "rev-parse"), "w") as fh:
        fh.write("print(%r)\n" % gitdir)
    with open(os.path.join(cfg, "plugins", "installed_plugins.json"), "w") as fh:
        json.dump({"plugins": {"ponytail@ponytail": [{"scope": "user", "installPath": cfg}]}}, fh)
    without = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
    holding = held + os.pathsep + without
    absent, control = "a program that no folder of PATH holds", "control: a program that a folder of PATH holds"

    def child(args, path=without, stdin="", **extra):
        env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=path, PATHEXT=".COM;.EXE;.BAT;.CMD", CLAUDE_CONFIG_DIR=cfg, **extra)
        env.pop("NoDefaultCurrentDirectoryInExePath", None)
        return subprocess.run([sys.executable, "-P"] + args, cwd=work, env=env, input=stdin, capture_output=True, text=True, timeout=60)

    # The ways into plasma, over a toy engine that starts a program.
    top = os.path.join(tmp, "path checkout")
    for d in ("bin", "plasma", "githooks", os.path.join("scripts", "dev")):
        os.makedirs(os.path.join(top, d))
    for f in ("bin/plasma", "plasma/__main__.py", "githooks/pre-commit"):
        shutil.copy2(os.path.join(PLASMA, f), os.path.join(top, f))
    open(os.path.join(top, "plasma", "__init__.py"), "w").close()
    tool = ("import subprocess\ndef main():\n    try:\n        subprocess.run(['plasma-tool', 'rev-parse'], capture_output=True)\n"
            "    except FileNotFoundError:\n        print('not there')\n    else:\n        print('started')\n")
    with open(os.path.join(top, "plasma", "cli.py"), "w") as fh:
        fh.write(tool)
    for way, args in (("bin/plasma", [os.path.join(top, "bin", "plasma")]), ("python -m plasma", ["-m", "plasma"])):
        for label, path, expected in ((absent, without, "not there"), (control, holding, "started")):
            r = child(args, path, PYTHONPATH=top)
            want("%s: %s (stderr: %s)" % (way, label, r.stderr.strip()[-200:]), r.stdout.strip(), expected)

    # githooks/pre-commit runs two programs of the engine, bin/plasma and the POSIX scan, in the folder that is committed.
    dirs = tool_path(tmp, ["git", "sh", "tr", "sed", "cat", "dirname"])
    if dirs is not None:
        with open(os.path.join(top, "scripts", "dev", "posix_calls.py"), "w") as fh:
            fh.write(tool + "main()\n")
        shutil.copy2(exe, os.path.join(top, "plasma-tool.exe"))
        sandbox.git(top, "init", "-q")
        sandbox.git(top, "add", "scripts/dev/posix_calls.py")
        pythons = os.path.join(held, "Scripts")
        for label, path, expected in ((absent, [pythons] + dirs, "not there"), (control, [held, pythons] + dirs, "started")):
            env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, PATH=os.pathsep.join(path))
            r = subprocess.run([shutil.which("sh"), os.path.join("githooks", "pre-commit")], cwd=top, env=env, capture_output=True, text=True, timeout=60)
            want("githooks/pre-commit: %s (stderr: %s)" % (label, r.stderr.strip()[-200:]), (r.returncode, r.stdout.split("\n")), (0, [expected, expected, ""]))

    # The places that look a program up and then start it. Red with `metrics` looked up by shutil.which: "the lookups: a program that
    # no folder of PATH holds = ['metrics', 'terminal, its whole path'], want ['terminal, its whole path']".
    for label, path, there in ((absent, without, []), (control, holding, ["metrics", "plugins", "prune", "terminal", "terminal, with its extension"])):
        r = child(["-c", LOOKUPS, PLASMA, whole], path)
        got = sorted(k for k, v in json.loads(r.stdout).items() if v) if r.returncode == 0 else r.stderr.strip()[-300:]
        want("the lookups: %s" % label, got, sorted(there + ["terminal, its whole path"]))

    ponytail = os.path.join(PLASMA, "hooks", "ponytail_subagent.py")
    r = child([ponytail], stdin=json.dumps({"hook_event_name": "SessionStart", "session_id": "s", "cwd": work}))
    want("hooks/ponytail_subagent.py, git: %s" % absent, (r.returncode, r.stdout, r.stderr), (0, "", ""))
    r = child([ponytail], stdin=json.dumps({"hook_event_name": "SubagentStart", "session_id": "s", "agent_type": "apex:reviewer"}))
    want("hooks/ponytail_subagent.py, node: %s" % absent, (r.returncode, "FileNotFoundError" in r.stderr), (0, True))


def main():
    tmp = sandbox.mkdtemp("launchers-")
    os.makedirs(os.path.join(tmp, "home"))
    githook_cases(tmp)
    text_cases()
    cmd_cases(tmp)
    path_cases(tmp)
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
