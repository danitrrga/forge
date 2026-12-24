#!/usr/bin/env python3
"""Small fixes of the low-severity batch (issues 466, 471, 473, 476): each check was seen failing on the code before the fix.

  466 "SKIP-doc" counted as a change      -> "1 change(s) applied" for a repo-owned project whose .gitignore lacks the doc line
                                             (control: with the line the doc copy is written, one change)
  471 uninstall leftovers                 -> `uninstall._leftovers` did not exist on master; on the PR's first head it named the plugin installs
                                             of mise whenever ~/.local/share/mise/installs existed, with no http-* entry in it
                                             (control: with one it is named)
  the PATH block in every shell file      -> `uninstall names every shell file that holds the PATH block -- ['.profile']`, and with the block
                                             in ~/.zshrc alone `uninstall names no shell file without the PATH block -- []`
  473 plasma shim --help                   -> showed the fish line only
  476 plasma --version                     -> printed the usage (exit 2)
Controls: the version check also demands the commit be the checkout's own, so an empty answer never passes."""
import ast
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("low-fixes-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)

failures = []


def check(label, ok, detail=""):
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:500])


def plasma(*args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "plasma")] + list(args), capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


code, out = plasma("--version")
head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True).stdout.strip()
check("plasma --version prints the engine's commit and exits 0", code == 0 and out.startswith("plasma ") and head in out and "usage" not in out.lower(), (code, out))

code, out = plasma("shim", "--help")
check("plasma shim --help gives the bash and zsh lines beside fish", code == 0 and "--shell bash" in out and "--shell zsh" in out and "--shell fish" in out, out)


engine, stack = os.path.join(TOY, "plasma"), sandbox.stack_of(HOME)
sandbox.copy_engine(engine)
sandbox.seed(engine, stack=stack)
sandbox.git(engine, "init", "-q")
sandbox.git(engine, "add", "-A")
projects = os.path.join(stack, "config", "projects")
for f in os.listdir(projects):
    os.remove(os.path.join(projects, f))
repo = os.path.join(TOY, "projects", "own")
os.makedirs(repo)
sandbox.git(repo, "init", "-q")
with open(os.path.join(repo, ".gitignore"), "w") as fh:
    fh.write("node_modules/\n")
with open(os.path.join(projects, "own.claude.json"), "w") as fh:
    json.dump({"project": "own", "project_path": repo, "servers": [], "writes_tracked_files": False}, fh)
sandbox.installed_settings(HOME, engine)
env = sandbox.bare_env(HOME, TOY)



WINDOWS = os.name == "nt"
REMOVE = "Remove-Item -Recurse -Force -LiteralPath" if WINDOWS else "rm -rf"

# 471: the leftovers an uninstall names, asked in the toy engine copy: the plugin installs of mise only when an http-* entry is in that folder.
LEFT = ("import argparse, os, sys; sys.path.insert(0, sys.argv[1])\nfrom plasma import uninstall\n"
        "uninstall._user_path = lambda: sys.argv[2]\nreal = os.listdir\n"
        "def listdir(path='.'):\n    if path == sys.argv[3]:\n        raise PermissionError(13, 'denied', path)\n    return real(path)\n"
        "os.listdir = listdir\nrun = uninstall.Run(False)\n")


def leftovers(user_path="", unreadable="", call="uninstall.main(argparse.Namespace(integration=None, project=None, apply=False))"):
    r = subprocess.run([sys.executable, "-c", LEFT + call, engine, user_path, unreadable], cwd=engine, env=env, capture_output=True, text=True, timeout=120)
    return (r.stdout + r.stderr).splitlines()


installs = os.path.join(HOME, *(("AppData", "Local") if WINDOWS else (".local", "share")), "mise", "installs")
for sub in ("python", "node"):
    os.makedirs(os.path.join(installs, sub))
lines = leftovers()
check("471: a mise/installs folder without http-* is not named", lines and not any("http-" in l for l in lines), lines)
http = os.path.join(installs, "http-toy-plugin")
os.makedirs(http)
lines = leftovers()
check("471 control: an http-* entry is named, with the command that removes it and no pattern",
      any("a mise `http:` install" in l and l.endswith("%s %s" % (REMOVE, "'%s'" % http if WINDOWS else http)) for l in lines), lines)
# Red before: "FAIL a folder that cannot be read does not end the list -- [... \"PermissionError: [Errno 13] denied: '...installs'\"]".
lines = leftovers(unreadable=installs)
check("a folder that cannot be read does not end the list", any("your stack" in l for l in lines) and not any("Error" in l for l in lines), lines)

# Each printed command runs where the person stands. Red before, on Windows: "FAIL a folder's command is this system's -- ['   ~\\stack  your
# stack: ...: rm -rf C:\\...\\home\\stack']", a line that fails in PowerShell and does nothing in Git Bash.
line = next((l for l in lines if "your stack" in l), "")
check("a folder's command is this system's", line.endswith("%s %s" % (REMOVE, "'%s'" % stack if WINDOWS else stack)), lines)
head = next((l for l in lines if l.startswith("Left in place")), "")
check("the list says PowerShell on Windows only", head and ("PowerShell" in head) == WINDOWS, lines)

# The command removes the folder it names and no other, run in the shell it is for. Red before, in PowerShell: "FAIL the command for 'box[ab]' removes
# that folder alone -- (True, False)" (it removed boxa), and for the quotes "(True, True)" (PowerShell ends the text at each of them).
SHELL = [shutil.which("powershell") or "pwsh", "-NoProfile", "-Command"] if WINDOWS else ["sh", "-c"]
for name, other in (("box[ab]", "boxa"), ("it's \u2018a\u2019 \u201ab\u201b", "its a b")):
    named, near = os.path.join(TOY, name), os.path.join(TOY, other)
    os.makedirs(named)
    os.makedirs(near)
    r = subprocess.run([sys.executable, "-c", LEFT + "print(ascii(uninstall._remove_command(sys.argv[4])))", engine, "", "", named],
                       cwd=engine, env=env, capture_output=True, text=True, timeout=120)
    subprocess.run(SHELL + [ast.literal_eval(r.stdout)], cwd=TOY, env=env, capture_output=True, timeout=300)
    got = os.path.exists(named), os.path.exists(near)
    check("the command for %a removes that folder alone" % name, got == (False, True), got)

# What install.ps1 made in ~/.local/bin, told from a person's own file of the name; and the marketplace entries of plugin folders.
# Red before: "FAIL install.ps1's two commands are named -- []", "FAIL the user PATH entry is named -- [...]", "FAIL the marketplace of a plugin
# folder is named with its command, another is not -- [...]".
bin_home = os.path.join(HOME, ".local", "bin")
os.makedirs(bin_home, exist_ok=True)

# Both install scripts put mise there, and nothing tells it from the person's own. Red before: "FAIL mise is named, as perhaps the person's own -- []".
check("no mise, none named (control)", not any("your own mise" in l for l in leftovers()))
mise = os.path.join(bin_home, "mise.exe" if WINDOWS else "mise")
open(mise, "w").close()
lines = [l for l in leftovers() if "your own mise" in l]
check("mise is named, as perhaps the person's own", len(lines) == 1 and REMOVE in lines[0] and os.path.basename(mise) in lines[0], lines)

# Red before: "FAIL a ~/.local/bin that cannot be read is a `!` line, not a traceback -- [... \"PermissionError: [Errno 13] denied: '...bin'\"]".
lines = leftovers(unreadable=bin_home, call="uninstall._by_construction(run, uninstall.Scope(argparse.Namespace(integration=None, project=None), []))\nprint(run.failed)")
check("a ~/.local/bin that cannot be read is a `!` line, not a traceback", lines[-1:] == ["True"] and any(l.startswith("  ! ") and "bin" in l for l in lines), lines)


def commands_named(cmd_text, sh_text):
    for name, text in (("plasma.cmd", cmd_text), ("plasma", sh_text)):
        with open(os.path.join(bin_home, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    return sorted(os.path.basename(l.split()[0].replace("\\", "/")) for l in leftovers() if "install.ps1" in l and REMOVE.split()[0] in l)


if WINDOWS:
    named = commands_named('@"%~dp0..\\..\\.plasma\\engine\\bin\\plasma.cmd" %*\n', "#!/bin/sh\n# plasma for Git Bash, written by install.ps1: x\n")
    check("install.ps1's two commands are named", named == ["plasma", "plasma.cmd"], named)
    named = commands_named("@echo mine\n", "#!/bin/sh\necho mine\n")
    check("a person's own files of those names are not (control)", named == [], named)
    lines = leftovers("C:\\Windows;" + bin_home.upper() + "\\")
    check("the user PATH entry is named", any("user PATH" in l for l in lines), lines)
    lines = leftovers("C:\\Windows")
    check("a user PATH without the folder is not (control)", not any("user PATH" in l for l in lines), lines)
registry = os.path.join(HOME, ".claude", "plugins", "known_marketplaces.json")
os.makedirs(os.path.dirname(registry), exist_ok=True)
with open(registry, "w", encoding="utf-8") as fh:
    json.dump({"toy": {"source": {"source": "directory", "path": os.path.join(HOME, ".plasma", "plugins", "toy")}},
               "theirs": {"source": {"source": "directory", "path": os.path.join(HOME, "theirs")}},
               "online": {"source": {"source": "github", "repo": "o/r"}}}, fh)
lines = [l for l in leftovers() if "marketplace" in l]
check("the marketplace of a plugin folder is named with its command, another is not",
      len(lines) == 1 and lines[0].endswith("claude plugin marketplace remove toy"), lines)

# The PATH block of install.sh: every shell file that holds it is named, and one that does not is not.
BLOCK = '\n# plasma: ~/.local/bin on PATH (install.sh)\nexport PATH="$HOME/.local/bin:$PATH"\n'


def path_block_files(**holds):
    """The shell files the leftovers name for the PATH block, when each of `holds` (name without its dot) is there with the block or without it."""
    for name, has in holds.items():
        with open(os.path.join(HOME, "." + name), "w", encoding="utf-8") as fh:
            fh.write("alias ll='ls -l'\n" + (BLOCK if has else ""))
    return sorted(os.path.basename(l.split()[0]) for l in leftovers() if "PATH block" in l)


named = path_block_files(profile=True, bashrc=True, zshrc=True)
check("uninstall names every shell file that holds the PATH block", named == [".bashrc", ".profile", ".zshrc"], named)
named = path_block_files(profile=False, bashrc=False, zshrc=True)
check("uninstall names no shell file without the PATH block", named == [".zshrc"], named)

# 466: a repo-owned project whose .gitignore lacks the doc line: the doc copy is not written, and that is no change.
def doc_sync():
    r = subprocess.run([sys.executable, os.path.join(engine, "scripts", "sync", "sync_system_doc.py"), "--apply", "own"], cwd=engine, env=env,
                       capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


code, out = doc_sync()
check("466: no .gitignore line for the doc: 0 changes applied, exit 0", code == 0 and "0 change(s)" in out and "SKIP-doc" not in out, (code, out))
check("466: the doc copy was not written", not os.path.exists(os.path.join(repo, ".claude", "AGENT-SYSTEM.md")), out)
with open(os.path.join(repo, ".gitignore"), "a") as fh:
    fh.write(".claude/AGENT-SYSTEM.md\n")
code, out = doc_sync()
check("466 control: with the line the doc copy is written and counted", code == 0 and "1 change(s)" in out
      and os.path.exists(os.path.join(repo, ".claude", "AGENT-SYSTEM.md")), (code, out))

sandbox.cleanup(bool(failures))
print("%d failure(s)" % len(failures) if failures else "ok")
sys.exit(1 if failures else 0)
