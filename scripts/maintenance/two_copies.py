#!/usr/bin/env python3
"""Two copies of Plasma for a person who builds it: a clean clone in ~/.plasma/engine that the machine runs and `plasma update` moves, and
their own folder, which stays theirs to build in. Run it from that folder:

    python scripts/maintenance/two_copies.py                    says what it would do and writes nothing
    python scripts/maintenance/two_copies.py --apply            does it
    python scripts/maintenance/two_copies.py --undo [--apply]   the machine runs the person's folder again

Which folder the machine runs is what the session-start row of ~/.claude/settings.json says; nothing else is kept about it. Each step is done
only when it is not done yet, and a stop after any of them leaves a machine that works from one of the two folders: the same command finishes
it, and --undo goes back. A step that cannot be done is found before the first one. The undo leaves the clean clone where it is, and the
paths in the stack, which name the same folders in both states.

Exit 0 done, or looked; 1 refused, a run is open, or a step failed."""
import os, sys
# Run as `python <this file>` the script's own folder is first on sys.path, so a stdlib-named file beside it would run in place of the stdlib's.
# `plasma` is loaded by path from ROOT: neither ROOT nor a `plasma` elsewhere on sys.path is ever imported.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
if __name__ == "__main__":
    sys.path[:] = [p for p in sys.path if not (p and os.path.realpath(p) == os.path.dirname(os.path.realpath(__file__)))]
if "plasma" not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("plasma", os.path.join(ROOT, "plasma", "__init__.py"), submodule_search_locations=[os.path.join(ROOT, "plasma")])
    sys.modules["plasma"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["plasma"])
import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from plasma import guard, hooks, lib, plugins, swap, sysutil, update  # noqa: E402
from plasma.swap import Refused  # noqa: E402

CLEAN = os.path.join(lib.MACHINE, "engine")
HERE = os.path.join("scripts", "maintenance", "two_copies.py")
BIN = os.path.join("bin", "plasma")
ROW = "plasma session-start"  # the marker of the session-start row in plasma/hooks.py
KEPT = ".before-two-copies"  # what the launcher was, beside it
LAUNCHERS = [os.path.join(plugins.bin_home(), n) for n in (("plasma.cmd", "plasma") if sysutil.WINDOWS else ("plasma",))]


def runs(root):
    """Whether this machine runs the checkout `root`."""
    installed = lib.installed_root()
    return installed is not None and sysutil.same(installed, root)


def child(root, *args):
    """A program of the checkout `root`; its output is shown when it fails."""
    r = subprocess.run([sys.executable, *args], cwd=root, env=lib.git_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        print(r.stdout)
        raise Refused("`%s` of %s failed (exit %d); its output is above" % (" ".join(args), lib.short(root), r.returncode))


# ---------------------------------------------------------------- the steps: each gives (what it is, what does it or None when it is done)
def in_stack(folder):
    """{path: document} of the project files whose `project_path` is `folder`, as written there, or lies below it."""
    docs = {os.path.join(lib.PROJECTS, name + ".claude.json"): doc for name, doc in sorted(lib.projects(raw=True).items())}
    return {path: doc for path, doc in docs.items() if ((doc.get("project_path") or "").replace("\\", "/") + "/").startswith(folder + "/")}


def home_form():
    """This folder as `~/...`, which names it whichever copy reads it; None when it lies outside the home folder."""
    if sysutil.is_inside(lib.ROOT, lib.HOME):
        return "~/" + os.path.relpath(os.path.realpath(lib.ROOT), os.path.realpath(lib.HOME)).replace("\\", "/")


def stack_paths():
    files, form = {} if runs(CLEAN) else in_stack(lib.ROOT_TOKEN), home_form()  # once the clean clone runs, <ROOT> is that one
    if not files:
        return "the projects in this folder are written as ~/... in the stack", None
    if form is None:
        raise Refused("%s is outside your home folder, so your stack cannot name it as ~/...; move it below %s" % (lib.ROOT, lib.HOME))

    def do():
        for path, doc in files.items():
            lib.write_json(path, dict(doc, project_path=form + doc["project_path"][len(lib.ROOT_TOKEN):]), mode="keep", newline=True)
    return "write %s as %s in your stack: %s" % (lib.ROOT_TOKEN, form, ", ".join(os.path.basename(p) for p in files)), do


def origin(repo):
    """(the address of `repo`'s `origin`, what tells whether two addresses are the same place)."""
    url = swap._git(repo, "remote", "get-url", "origin").strip()
    slug, folder = guard.slug_of(repo), os.path.join(repo, url)
    return url, slug.lower() if slug else os.path.realpath(folder) if os.path.isdir(folder) else url


def check_clean():
    """The clean clone can take over, and give back: the undo starts its copy of this script."""
    if not os.path.isdir(os.path.join(CLEAN, ".git")) or origin(CLEAN)[1] != origin(lib.ROOT)[1]:
        raise Refused("%s is there and is not a clone of this folder's `origin`: move it away and run this again" % CLEAN)
    if not all(os.path.isfile(os.path.join(CLEAN, p)) for p in (BIN, HERE)):
        raise Refused('the clean clone is a version without %s: merge it, type `git -C "%s" pull`, and run this again' % (HERE.replace("\\", "/"), CLEAN))
    if sysutil.WINDOWS:
        launcher_texts()


def clean_clone():
    if os.path.lexists(CLEAN):
        check_clean()
        return "the clean clone is in %s" % lib.short(CLEAN), None
    url = origin(lib.ROOT)[0]

    def do():
        if subprocess.run(["git", "-C", lib.ROOT, "clone", "-q", "--", url, CLEAN], env=lib.git_env()).returncode:
            raise Refused("git did not clone the `origin` of %s" % lib.ROOT)
        check_clean()
    return "clone the `origin` of this folder into %s" % lib.short(CLEAN), do


def git_hooks():
    folder = os.path.join(CLEAN, "githooks").replace("\\", "/")
    if os.path.isdir(CLEAN) and lib._git_out(CLEAN, "config", "--local", "core.hooksPath") == folder:
        return "the clean clone has its git hooks", None
    return "set the git hooks of the clean clone", lambda: swap._git(CLEAN, "config", "core.hooksPath", folder)


def point(root):
    """The session-start row runs the checkout `root`, in one write: from then on that one may write this machine, and no other."""
    if not os.path.isfile(os.path.join(root, BIN)):
        raise Refused("%s is not a checkout of Plasma" % root)
    row = next(command for _, command, _, marker, _, _ in hooks.USER_HOOKS if marker == ROW)
    here, there = lib.ROOT + "/bin/plasma", root + "/bin/plasma"
    if lib.hook_parts(row):
        here, there = here.replace("\\", "/"), there.replace("\\", "/")
        row = json.dumps([there if p == here else p for p in lib.hook_parts(row)], ensure_ascii=False)
    else:
        row = row.replace(shlex.quote(here), shlex.quote(there), 1)
    with lib.lock():
        doc = lib.read_owned(hooks.USER_SETTINGS)
        for _, _, _, hook in lib.hook_entries(doc)[0]:
            command, args = hook.get("command"), hook.get("args")
            if isinstance(command, str) and any(os.path.isfile(os.path.join(r, BIN)) for r in lib.session_start_roots(command, args)):
                fields = lib.hook_fields(row)
                hook.update(fields)
                if "args" not in fields:
                    hook.pop("args", None)
        lib.write_json(hooks.USER_SETTINGS, doc, mode="keep", backup=True)
    if not runs(root):
        raise Refused("%s does not name %s after it was written" % (lib.short(hooks.USER_SETTINGS), root))


def session_row():
    if runs(CLEAN):
        return "this machine runs the clean clone", None
    return "make the clean clone the one this machine runs (the session-start row of %s)" % lib.short(hooks.USER_SETTINGS), lambda: point(CLEAN)


def setup_of(root):
    def do():
        child(root, BIN, "skills", "--apply")
        child(root, BIN, "sync", "--apply", "--all")
    return "%s writes the setup of every project (`plasma skills --apply`, `plasma sync --apply --all`)" % lib.short(root), do


def held(path):
    """What `path` holds: where a link leads, a file's bytes, or None."""
    if os.path.islink(path):
        return os.readlink(path)
    if os.path.isfile(path):
        with open(path, "rb") as fh:
            return fh.read()


def starts_clean(path):
    """Whether the launcher `path` starts the clean clone, whoever wrote it."""
    if os.path.islink(path):
        return sysutil.same(path, os.path.join(CLEAN, BIN))
    return b"/.plasma/engine/bin/plasma" in (held(path) or b"").replace(b"\\", b"/")


def launcher_texts():
    """{name: text} of the two launchers on Windows, as the clean clone's install.ps1 writes them."""
    with open(os.path.join(CLEAN, "install.ps1"), encoding="utf-8") as fh:
        text = fh.read()
    cmd, sh = re.search(r'^ *\$cmd = "(.*)"$', text, re.M), re.search(r"^ *\$wrapper = @'\n(.*?\n)'@$", text, re.M | re.S)
    if not (cmd and sh):
        raise Refused("install.ps1 of the clean clone does not say how `plasma` is started")
    return {"plasma.cmd": re.sub("`(.)", lambda m: {"r": "\r", "n": "\n"}.get(m[1], m[1]), cmd[1]), "plasma": sh[1]}


def launcher():
    todo = [p for p in LAUNCHERS if not starts_clean(p)]
    if not todo:
        return "`plasma` starts the clean clone", None
    for path in todo:
        if held(path) is not None and held(path + KEPT) not in (None, held(path)):
            raise Refused("%s is there from an earlier move and is not what %s is now: move it away and run this again" % (path + KEPT, path))

    def do():
        os.makedirs(plugins.bin_home(), exist_ok=True)
        for path in todo:
            if os.path.lexists(path) and not os.path.lexists(path + KEPT):
                shutil.copy2(path, path + KEPT, follow_symlinks=False)
            if sysutil.WINDOWS:
                plugins._put_shim(path, launcher_texts()[os.path.basename(path)])
            else:
                lib.replace_symlink(os.path.join(CLEAN, BIN), path)
    return "`plasma` starts the clean clone: %s (what is there now is kept beside it, as *%s)" % (", ".join(map(lib.short, todo)), KEPT), do


def row_back():
    if not runs(CLEAN):
        return "this machine does not run the clean clone", None
    # By the clean clone's own copy of this script: it is the installed one, and Plasma's writers refuse any other.
    return "make this folder the one this machine runs (the session-start row of %s)" % lib.short(hooks.USER_SETTINGS), lambda: child(CLEAN, HERE, "--point", lib.ROOT)


def launcher_back():
    kept = [p for p in LAUNCHERS if os.path.lexists(p + KEPT)]
    ours = [p for p in LAUNCHERS if p not in kept and starts_clean(p)]
    if not kept + ours:
        return "`plasma` is as it was", None

    def do():
        for path in kept:
            os.replace(path + KEPT, path)
        for path in ours:
            os.unlink(path)
    return "; ".join((["put back %s" % ", ".join(map(lib.short, kept))] if kept else []) +
                     (["remove %s, which starts the clean clone and had nothing before it" % ", ".join(map(lib.short, ours))] if ours else [])), do


STEPS = [stack_paths, clean_clone, git_hooks, session_row, lambda: setup_of(CLEAN), launcher]
UNDO = [row_back, lambda: setup_of(lib.ROOT), launcher_back]


# ---------------------------------------------------------------- around them
def refusal(undo):
    """Why this is not the folder to run it from, or None."""
    if lib.git_dir(lib.ROOT)[1]:
        return "%s is a linked worktree: run this from the main checkout" % lib.ROOT
    if sysutil.same(lib.ROOT, CLEAN):
        return "%s is the clean clone: run this from the folder you build Plasma in" % lib.ROOT
    installed = lib.installed_root()
    if installed is None and not undo:
        return "this machine runs Plasma from no folder yet: type `python bin/plasma sync --apply --all` here first"
    if installed is not None and not runs(CLEAN) and not runs(lib.ROOT):
        return "this machine runs Plasma from %s, which is neither this folder nor %s" % (installed, CLEAN)
    return None if runs(CLEAN) else lib.may_write()[1] or None


def left_to_you(undo):
    """What the person does afterwards, a line or more for each thing."""
    out = []
    if not undo:
        frozen = sorted(n for n, p in lib.projects().items() if p.get("frozen"))
        if frozen:
            out.append("frozen projects, which Plasma does not write, go on running the guard of %s: %s" % (lib.short(lib.ROOT), ", ".join(frozen)))
        for name in update.plugin_names():
            real = os.path.realpath(plugins.folder(name))
            if sysutil.is_inside(real, lib.ROOT):
                # A folder with no repository of its own would answer with this one's.
                slug = None if sysutil.same(lib.git_dir(real)[0], lib.git_dir(lib.ROOT)[0]) else guard.slug_of(real)
                out.append("plugin %s still runs from %s: %s" % (name, lib.short(real), "%s installs its newest version" % update.add_command(
                    {"repo": slug, "plugin": name, "key_var": plugins.DEFAULT_KEY}) if slug else "it has no repository on GitHub to install it from"))
    if os.path.exists(os.path.join(lib.STACK, ".git")) and home_form():
        status = swap._git(lib.STACK, "status", "--porcelain", "-z", "-uall", "--", "config/projects", GIT_OPTIONAL_LOCKS="0")
        edited = {entry[3:] for entry in status.split("\0")}
        rel = {os.path.relpath(p, lib.STACK).replace("\\", "/") for p in in_stack(home_form())} & edited
        if not undo and not runs(CLEAN):
            rel |= {os.path.relpath(p, lib.STACK).replace("\\", "/") for p in in_stack(lib.ROOT_TOKEN)}
        if rel:
            files = " ".join(sorted(rel))
            out.append("\n".join(["your stack changed; commit and push it:"] + ['    git -C "%s" %s' % (lib.STACK, c) for c in (
                "add -- " + files, 'commit -m "plasma: the projects in my own folder" -- ' + files, "push")]))
    return out + ["restart the sessions that are open"]


def go(steps, apply):
    """The steps told, or done; the exit code."""
    for n, step in enumerate(steps, 1):
        line, do = step()
        print("%d. %s: %s" % (n, "already" if not do else "now" if apply else "would", line), flush=True)
        if do and apply:
            try:
                do()
            except (Refused, OSError, ValueError) as e:
                print("! %s\nThe steps before this one are done, and Plasma works. The same command goes on from here; --undo --apply goes back." % e)
                return 1
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="do it; without this it only tells")
    ap.add_argument("--undo", action="store_true", help="the machine runs this folder again")
    ap.add_argument("--point", metavar="FOLDER", help=argparse.SUPPRESS)  # the undo's first step, run in the clean clone's copy
    a = ap.parse_args(argv)
    try:
        if a.point:
            lib.require_write()
            point(a.point)
            return 0
        why = refusal(a.undo)
        if why:
            raise Refused(why)
        if update.runs_open() and a.apply:
            return 1
        steps = UNDO if a.undo else STEPS
        for step in steps:  # one that cannot be done is refused here, before the first of them
            step()
        code = update.alone(lambda: go(steps, True)) if a.apply else go(steps, False)
        if code:
            return code
        print("\n%s:" % ("left to you" if a.apply else "left to you afterwards"))
        for line in left_to_you(a.undo):
            print("  " + line)
        if not a.apply:
            print("\nnothing was written; the same command with --apply does it")
        return 0
    except (Refused, OSError, ValueError) as e:
        print("! %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
