#!/usr/bin/env python3
"""install.sh as a person runs it on a machine that has nothing of plasma, on macOS or Linux, in throwaway homes:

    installer_run.py [--toolchain]     exit 0 when every check passed, 1 otherwise, 2 where install.sh does not run (Windows)

Each command runs in a new login session of the home (zsh on macOS, bash elsewhere), started with an empty environment and the
system's bare PATH, so it has only what the home's startup files give it. The engine installed is the HEAD of this checkout (full
history: a shallow one cannot be cloned), through a local repository.

- macOS only: install.sh started outside a session, where python3 is Apple's, exits 1 naming Python 3.11.4 and leaves the home as it was;
- the installer exits 0; a second run exits 0, says `nothing changed`, and leaves every file and link outside MOVING as it was;
- `plasma --help` and `plasma doctor` exit 0, and the hook commands, taken as written from the settings files, let the session
  start and `ls` through and refuse a write into the stack;
- --toolchain (real downloads, minutes): the example list copied into that stack, `plasma toolchain --fix` and doctor; then a second
  home with `--from` a stack repository that holds the list, a second run and doctor;
- the control, last: with the installer's PATH block taken out of the startup files, `plasma` is not found.

Each command is printed with its output and exit code.

Seen failing, on runners:
  plasma/cli.py without init's toolchain step, --toolchain, at `--from`: `! plasma init: failed -- doctor (exit 1)`, FAIL install.sh exits 0 -- exit 1
  the Linux-only install.sh, on macOS: `install.sh: this script is for Linux`, FAIL install.sh exits 0 -- exit 1
"""
import argparse
import getpass
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
MACOS = sys.platform == "darwin"
SHELL = "zsh" if MACOS else "bash"
BARE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
BREW = ("/opt/homebrew/bin/brew", "/usr/local/bin/brew")  # Apple silicon, Intel
BLOCK = '\n# plasma: ~/.local/bin on PATH (install.sh)\nexport PATH="$HOME/.local/bin:$PATH"\n'
RC_FILES = (".zshrc",) if MACOS else (".profile", ".bashrc")
# What a second run may change, and nothing else: mise writes its state the first time it is asked for its version, the rest is
# plasma's logs and state and the caches. A difference elsewhere is a defect of the installer, not a line to add here.
MOVING = (".local/state/mise/", ".plasma/logs/", ".plasma/state/", ".cache/", "Library/")

failures = []
looked = [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append(label + (" -- " + detail if detail else ""))
        print("FAIL " + failures[-1], flush=True)


def run(argv, home, shown):
    """(exit code, output) of argv in `home`, with nothing of this process's environment."""
    print("\n== [%s] %s" % (os.path.basename(home), shown), flush=True)
    user = getpass.getuser()
    env = {"HOME": home, "PATH": BARE_PATH, "USER": user, "LOGNAME": user, "TERM": "dumb", "LANG": "en_US.UTF-8",
           "GIT_TERMINAL_PROMPT": "0"}
    r = subprocess.run(argv, cwd=home, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, encoding="utf-8", errors="replace")
    print("%s>>> exit %d" % (r.stdout, r.returncode), flush=True)
    return r.returncode, r.stdout


def session(home, command):
    """The command in a new terminal of the person whose home it is."""
    return run([SHELL, "-lic", command], home, command)


def new_home(top, name):
    """macOS: Homebrew's line in ~/.zprofile, as Homebrew's installer asks. Linux: empty, since the ~/.profile some systems copy into a new
    home puts ~/.local/bin on PATH by itself, which would hide a missing block."""
    home = os.path.join(top, name)
    os.mkdir(home)
    if MACOS:
        brew = next((b for b in BREW if os.path.exists(b)), None)
        if not brew:
            sys.exit("installer_run: no Homebrew at %s, and its python3 is the one install.sh needs here" % " or ".join(BREW))
        with open(os.path.join(home, ".zprofile"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write('eval "$(%s shellenv)"\n' % brew)
    return home


def snapshot(home):
    """{path: SHA-256 of the file, or target of the link} of everything in the home but MOVING and *.pyc."""
    out = {}
    for folder, dirs, files in os.walk(home):
        for name in dirs + files:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, home)
            if rel.startswith(MOVING) or rel.endswith(".pyc"):
                continue
            if os.path.islink(path):
                out[rel] = "-> " + os.readlink(path)
            elif name in files:
                with open(path, "rb") as fh:
                    out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return out


def check_unchanged(label, before, home):
    after = snapshot(home)
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    check("%s leaves the home as it was (%d files and links compared)" % (label, len(before)), before and not changed, ", ".join(changed[:20]))


def install(home, remote, stack=None):
    """The installer, then the same command again."""
    command = "PLASMA_INSTALL_REPO=%s sh %s" % (shlex.quote(remote), shlex.quote(os.path.join(ROOT, "install.sh")))
    if stack:
        command += " --from " + shlex.quote(stack)
    code, _ = session(home, command)
    check("install.sh exits 0", code == 0, "exit %d" % code)
    if code:
        sys.exit("installer_run: FAIL, and nothing after the installer can run")
    before = snapshot(home)
    code, out = session(home, command)
    check("a second install.sh exits 0 and says nothing changed", code == 0 and "nothing changed" in out, "exit %d" % code)
    check_unchanged("a second install.sh", before, home)


def doctor(home, toolchain=False):
    code, out = session(home, "plasma doctor")
    rows = [l.split()[:2] for l in out.splitlines()]
    check("plasma doctor exits 0 with no FAIL", code == 0 and not any(r[:1] == ["FAIL"] for r in rows), "exit %d" % code)
    if toolchain:  # without the list this row is a SKIP, and doctor would pass having looked at no tool
        check("plasma doctor passes its toolchain row", ["PASS", "toolchain"] in rows)


def hook_command(settings, event, word):
    """The one command of `event` in the settings file that holds `word`, as written there."""
    with open(settings, encoding="utf-8") as fh:
        groups = json.load(fh).get("hooks", {}).get(event, [])
    found = [h["command"] for g in groups for h in g["hooks"] if word in h.get("command", "")]
    check("%s holds one %s command with %s" % (settings, event, word), len(found) == 1, "%d" % len(found))
    return found[0] if found else "false"


def hooks(home):
    """The hooks as Claude Code starts them in a session of the plasma project: `sh -c`, the event on stdin."""
    engine = os.path.join(home, ".plasma", "engine")
    start = hook_command(os.path.join(home, ".claude", "settings.json"), "SessionStart", "session-start")
    guard = hook_command(os.path.join(engine, ".claude", "settings.local.json"), "PreToolUse", "guard_tool_use.py")

    def fire(command, event):
        path = os.path.join(os.path.dirname(home), "event.json")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(dict(event, session_id="installer-run", cwd=engine), fh)
        return session(home, "cd %s && CLAUDE_PROJECT_DIR=%s sh -c %s < %s" % tuple(shlex.quote(w) for w in (engine, engine, command, path)))

    def bash(command):
        return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}}

    code, out = fire(start, {"hook_event_name": "SessionStart", "source": "startup"})
    # The command ends in `|| printf`, so it exits 0 without Python too: the message is what tells.
    check("the SessionStart hook runs", code == 0 and "could not run" not in out, "exit %d" % code)
    code, _ = fire(guard, bash("ls"))
    check("the guard lets `ls` through", code == 0, "exit %d" % code)
    code, out = fire(guard, bash("cp ~/.plasma/engine/examples/plasma.json ~/stack/config/plasma.json"))
    # An old python3 refuses `-P` with exit 2 as well: the word is what tells.
    check("the guard refuses a write into the stack", code == 2 and "BLOCKED" in out, "exit %d" % code)


def control(home):
    held = 0
    for path in (os.path.join(home, name) for name in RC_FILES):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            held += text.count(BLOCK)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text.replace(BLOCK, ""))
    check("the startup files hold the PATH block once", held == 1, "%d" % held)
    code, _ = session(home, "plasma --help")
    check("control: without the PATH block plasma is not found (exit 127)", code == 127, "exit %d" % code)


def engine_repository(top):
    """A bare repository whose default branch is this checkout's HEAD, detached or not."""
    remote = os.path.join(top, "engine.git")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "master", remote], check=True)
    subprocess.run(["git", "-C", remote, "fetch", "-q", ROOT, "HEAD:refs/heads/master"], check=True)
    return remote


def main(toolchain):
    top = os.path.realpath(tempfile.mkdtemp(prefix="installer-run-"))
    try:
        remote = engine_repository(top)
        if MACOS:
            home = new_home(top, "bare")
            before = snapshot(home)
            code, out = run(["sh", os.path.join(ROOT, "install.sh")], home, "sh install.sh, outside a session")
            check("with Apple's python3 install.sh exits 1 naming Python 3.11.4", code == 1 and "Python 3.11.4" in out, "exit %d" % code)
            check_unchanged("a refused install.sh", before, home)
        home = new_home(top, "home")
        install(home, remote)
        code, _ = session(home, "plasma --help")
        check("plasma --help exits 0 in a new session", code == 0, "exit %d" % code)
        doctor(home)
        hooks(home)
        if toolchain:
            shutil.copy(os.path.join(ROOT, "examples", "toolchain.json"), os.path.join(home, "stack", "config", "toolchain.json"))
            code, _ = session(home, "plasma toolchain --fix")
            check("plasma toolchain --fix exits 0", code == 0, "exit %d" % code)
            doctor(home, toolchain=True)
            code, _ = session(home, "cd ~/stack && git init -q && git add -A && "
                                    "git -c user.name=installer-run -c user.email=installer-run@example.com commit -q -m stack")
            check("the stack is a repository", code == 0, "exit %d" % code)
            second = new_home(top, "from")
            install(second, remote, os.path.join(home, "stack"))
            doctor(second, toolchain=True)
        control(home)
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print()
    for f in failures:
        print("FAIL installer_run: " + f)
    print("installer_run: %d failure(s) in %d checks" % (len(failures), looked[0]))
    return 1 if failures else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--toolchain", action="store_true", help="also install the pinned tools of the example list (real downloads)")
    options = ap.parse_args()
    if os.name == "nt":
        print("installer_run: NOT RUN, NOT ARMED: install.sh is for macOS and Linux")
        sys.exit(2)
    sys.exit(main(options.toolchain))
