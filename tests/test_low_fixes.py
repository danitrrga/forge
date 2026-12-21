#!/usr/bin/env python3
"""Small fixes of the low-severity batch (issues 466, 471, 473, 476): each check was seen failing on the code before the fix.

  466 "SKIP-doc" counted as a change      -> "1 change(s) applied" for a repo-owned project whose .gitignore lacks the doc line
                                             (control: with the line the doc copy is written, one change)
  471 uninstall leftovers                 -> `uninstall._leftovers` did not exist on master; on the PR's first head it named the plugin installs
                                             of mise whenever ~/.local/share/mise/installs existed, with no http-* entry in it
                                             (control: with one it is named)
  473 forge shim --help                   -> showed the fish line only
  476 forge --version                     -> printed the usage (exit 2)
(475, the optional LINEAR_API_KEY of `forge project add`, is checked in tests/test_new.py, a_setup_failures.)
Controls: the version check also demands the commit be the checkout's own, so an empty answer never passes."""
import json
import os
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


def forge(*args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "forge")] + list(args), capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


code, out = forge("--version")
head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True).stdout.strip()
check("forge --version prints the engine's commit and exits 0", code == 0 and out.startswith("forge ") and head in out and "usage" not in out.lower(), (code, out))

code, out = forge("shim", "--help")
check("forge shim --help gives the bash and zsh lines beside fish", code == 0 and "--shell bash" in out and "--shell zsh" in out and "--shell fish" in out, out)


engine, stack = os.path.join(TOY, "forge"), sandbox.stack_of(HOME)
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



# 471: the leftovers an uninstall names, asked in the toy engine copy: the plugin installs of mise only when an http-* entry is in that folder.
LEFT = ("import sys; sys.path.insert(0, sys.argv[1])\nfrom forge import uninstall\n"
        "class R:\n    def say(self, t):\n        print(t)\nuninstall._leftovers(R())\n")


def leftovers():
    r = subprocess.run([sys.executable, "-c", LEFT, engine], cwd=engine, env=env, capture_output=True, text=True, timeout=120)
    return (r.stdout + r.stderr).splitlines()


installs = os.path.join(HOME, ".local", "share", "mise", "installs")
for sub in ("python", "node"):
    os.makedirs(os.path.join(installs, sub))
lines = leftovers()
check("471: a mise/installs folder without http-* is not named", lines and not any("http-" in l for l in lines), lines)
os.makedirs(os.path.join(installs, "http-toy-plugin"))
lines = leftovers()
check("471 control: with an http-* entry the plugin installs are named, with the command that removes them",
      any("plugin installs under `http-*`" in l and "rm -rf" in l and "http-*" in l for l in lines), lines)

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
