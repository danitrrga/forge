#!/usr/bin/env python3
"""Two copies of Plasma for a person who builds it: a clean clone in ~/.plasma/engine that the machine runs and `plasma update` moves, and
their own folder, which stays theirs to build in. Run it from that folder:

    python scripts/maintenance/two_copies.py                    says what it would do and writes nothing
    python scripts/maintenance/two_copies.py --apply            does it
    python scripts/maintenance/two_copies.py --undo [--apply]   the machine runs the person's folder again

Which folder the machine runs is what the session-start row of ~/.claude/settings.json says. The clean clone's git configuration says which
folder the machine was moved from (`plasma.from`), the only one it goes back to. Each step is done only when it is not done yet, and a stop after
any of them leaves a machine that works from one of the two folders: the same command finishes it, and --undo goes back. A step that cannot
be done is found before the first one. The undo leaves the clean clone where it is, and the paths in the stack, which name the same folders
in both states.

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
import shlex  # noqa: E402
import subprocess  # noqa: E402
from plasma import guard, hooks, lib, plugins, swap, sysutil, update  # noqa: E402
from plasma.swap import Refused  # noqa: E402

CLEAN = os.path.join(lib.MACHINE, "engine")
HERE = os.path.join("scripts", "maintenance", "two_copies.py")
BIN = os.path.join("bin", "plasma")
ROW = "plasma session-start"  # the marker of the session-start row in plasma/hooks.py
LAUNCHERS = [os.path.join(plugins.bin_home(), n) for n in (("plasma.cmd", "plasma") if sysutil.WINDOWS else ("plasma",))]


def runs(root):
    """Whether this machine runs the checkout `root`."""
    installed = lib.installed_root()
    return installed is not None and sysutil.same(installed, root)


def told(key):
    """What the clean clone's own git configuration says for `key`, or None."""
    try:
        return swap._git(CLEAN, "config", "--local", key).rstrip("\n")
    except Refused:
        return None


def not_from(folder):
    """Why the machine, which runs the clean clone, does not go back to `folder`, or None."""
    came = told("plasma.from")
    if came and os.path.isabs(folder) and sysutil.same(came, folder) and os.path.isfile(os.path.join(folder, BIN)):
        return None
    return ('%s is not the folder this machine was moved from (%s). If you build Plasma in it, type `git -C "%s" config plasma.from "%s"` and run this again'
            % (folder, came or "the clean clone does not say which", CLEAN, folder))


def child(root, *args):
    """A program of the checkout `root`; its output is shown when it fails."""
    r = subprocess.run([sys.executable, *args], cwd=root, env=lib.git_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        print(r.stdout)
        raise Refused("`%s` of %s failed (exit %d); its output is above" % (" ".join(args), lib.short(root), r.returncode))


# ---------------------------------------------------------------- the steps: each gives (what it is, what does it or None when it is done)
def home_form():
    """This folder as `~/...`, which names it whichever copy reads it."""
    return "~/" + os.path.relpath(lib.ROOT, os.path.realpath(lib.HOME)).replace("\\", "/")


def stack_paths():
    """`<ROOT>` is the copy that reads it, so once the clean clone runs there is nothing left to tell apart."""
    raw = {} if runs(CLEAN) else lib.projects(raw=True)
    docs = {name: doc for name, doc in sorted(raw.items()) if (doc.get("project_path") or "").startswith(lib.ROOT_TOKEN)}
    if not docs:
        return "the projects in this folder are written as ~/... in the stack", None

    def do():
        for name, doc in docs.items():
            path = home_form() + doc["project_path"][len(lib.ROOT_TOKEN):]
            lib.write_json(os.path.join(lib.PROJECTS, name + ".claude.json"), dict(doc, project_path=path), mode="keep", newline=True)
    return "write %s as %s in the project files of your stack: %s" % (lib.ROOT_TOKEN, home_form(), ", ".join(docs)), do


def origin(repo):
    """(the address of `repo`'s `origin`, what tells whether two addresses are the same place)."""
    url = swap._git(repo, "remote", "get-url", "origin").strip()
    return url, (guard.slug_of(repo) or url).lower()


def check_guard(root, way_out=""):
    """Every project's command guard is about to be the one of `root`, and one that does not start lets every call through."""
    why = swap.guard_trial(root)
    if why:
        raise Refused("%s cannot take over, since every project would run its hooks: %s%s" % (lib.short(root), why, way_out))


def check_clean():
    """The clean clone can take over, and give back: the undo starts its copy of this script."""
    if not os.path.isdir(os.path.join(CLEAN, ".git")) or origin(CLEAN)[1] != origin(lib.ROOT)[1]:
        raise Refused("%s is there and is not a clone of this folder's `origin`: move it away and run this again" % CLEAN)
    if not all(os.path.isfile(os.path.join(CLEAN, p)) for p in (BIN, HERE)):
        raise Refused('the clean clone is a version without %s: merge it, type `git -C "%s" pull`, and run this again' % (HERE.replace("\\", "/"), CLEAN))
    check_guard(CLEAN, '\nOnce its `origin` is repaired, type `git -C "%s" pull` and run this again, or move the clone away' % CLEAN)


def clean_clone():
    if runs(CLEAN):
        return "the clean clone is in %s" % lib.short(CLEAN), None
    if os.path.lexists(CLEAN):
        check_clean()
        line, args = "bring the clean clone in %s up to date (`git pull --ff-only`)", ["-C", CLEAN, "pull", "-q", "--ff-only"]
    else:
        line, args = "clone the `origin` of this folder into %s", ["-C", lib.ROOT, "clone", "-q", "--", origin(lib.ROOT)[0], CLEAN]

    def do():
        if subprocess.run(["git", *args], env=lib.git_env()).returncode:
            raise Refused("git did not %s; its words are above" % line % lib.short(CLEAN))
        check_clean()
    return line % lib.short(CLEAN), do


def clone_config():
    keys = {"core.hooksPath": os.path.join(CLEAN, "githooks").replace("\\", "/"), "plasma.from": lib.ROOT}
    if all(told(k) == v for k, v in keys.items()):
        return "the clean clone has its git hooks, and says which folder the machine came from", None

    def do():
        for k, v in keys.items():
            swap._git(CLEAN, "config", k, v)
    return "set the git hooks of the clean clone, and write down there which folder the machine came from", do


def point(root):
    """The session-start row runs the checkout `root`, in one write: from then on that one may write this machine, and no other."""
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
                hook.update(lib.hook_fields(row))
        lib.write_json(hooks.USER_SETTINGS, doc, mode="keep", backup=True)


def session_row():
    if runs(CLEAN):
        return "this machine runs the clean clone", None
    return "make the clean clone the one this machine runs (the session-start row of %s)" % lib.short(hooks.USER_SETTINGS), lambda: point(CLEAN)


def setup_of(root):
    def do():
        check_guard(root)  # again: a run that goes on after a stop is past the step that tried it
        child(root, BIN, "skills", "--apply")
        child(root, BIN, "sync", "--apply", "--all")
    return "%s writes the setup of every project (`plasma skills --apply`, `plasma sync --apply --all`)" % lib.short(root), do


def in_launcher(root):
    """How a launcher script in ~/.local/bin names the checkout `root`, as the installers write it: by the way there from its own folder,
    with the slashes of `sh` or of `cmd`."""
    path = "../.." + ("~/.plasma/engine" if root == CLEAN else home_form())[1:] + "/bin/plasma"
    return [path.encode(), path.replace("/", "\\").encode()]


def starts(path, root):
    """Whether the launcher `path`, a link or a script, starts the checkout `root`."""
    if os.path.islink(path):
        return sysutil.same(path, os.path.join(root, BIN))
    text = update.content(path) or b""
    return any(name in text for name in in_launcher(root))


def launcher(old, new):
    """Only the folder it names changes: what else is in it, and one that starts neither copy, is the person's."""
    todo = [p for p in LAUNCHERS if starts(p, old)]
    if not todo:
        return "no `plasma` of %s starts %s" % (lib.short(plugins.bin_home()), lib.short(old)), None

    def do():
        for path in todo:
            if os.path.islink(path):
                lib.replace_symlink(os.path.join(new, BIN), path)
                continue
            text = update.content(path)
            for name, other in zip(in_launcher(old), in_launcher(new)):
                text = text.replace(name, other)
            update.put_back(path, text)
    return "`plasma` starts %s: %s" % (lib.short(new), ", ".join(map(lib.short, todo))), do


def row_back():
    if not runs(CLEAN):
        return "this machine does not run the clean clone", None
    check_guard(lib.ROOT)
    # By the clean clone's own copy of this script: it is the installed one, and Plasma's writers refuse any other.
    return "make this folder the one this machine runs (the session-start row of %s)" % lib.short(hooks.USER_SETTINGS), lambda: child(CLEAN, HERE, "--point", lib.ROOT)


STEPS = [stack_paths, clean_clone, clone_config, session_row, lambda: setup_of(CLEAN), lambda: launcher(lib.ROOT, CLEAN)]
UNDO = [row_back, lambda: setup_of(lib.ROOT), lambda: launcher(CLEAN, lib.ROOT)]


# ---------------------------------------------------------------- around them
def refusal():
    """Why this is not the folder to run it from, or None."""
    if lib.git_dir(lib.ROOT)[1]:
        return "%s is a linked worktree: run this from the main checkout" % lib.ROOT
    if sysutil.same(lib.ROOT, CLEAN):
        return "%s is the clean clone: run this from the folder you build Plasma in" % lib.ROOT
    if not sysutil.is_inside(lib.ROOT, lib.HOME):
        return "%s is outside your home folder, so your stack cannot name it as ~/...; move it below %s" % (lib.ROOT, lib.HOME)
    if lib.installed_root() is None:
        return "this machine runs Plasma from no folder yet: type `python bin/plasma sync --apply --all` here first"
    return not_from(lib.ROOT) if runs(CLEAN) else lib.may_write()[1]


def left_to_you(undo):
    """What the person does afterwards, a line for each thing."""
    out = []
    if not undo:
        frozen = sorted(n for n, p in lib.projects().items() if p.get("frozen"))
        if frozen:
            out.append("frozen projects, which Plasma does not write, go on running the guard of %s, which other sessions may now edit; keep it on a "
                       "clean commit, or take the freeze off: %s" % (lib.short(lib.ROOT), ", ".join(frozen)))
        for name in update.plugin_names():
            real = os.path.realpath(plugins.folder(name))
            if sysutil.is_inside(real, lib.ROOT):
                # A folder with no repository of its own would answer with this one's.
                slug = guard.slug_of(real) if os.path.exists(os.path.join(real, ".git")) else None
                command = update.add_command({"repo": slug or "OWNER/REPO", "plugin": name, "key_var": plugins.DEFAULT_KEY})
                out.append("plugin %s still runs from %s: %s installs its newest version" % (name, lib.short(real), command))
        if os.path.exists(os.path.join(lib.STACK, ".git")):
            out.append('commit and push the project files of your stack that changed: `git -C "%s" status` shows them' % lib.STACK)
    old, new = (CLEAN, lib.ROOT) if undo else (lib.ROOT, CLEAN)
    out += ["%s, left alone: it is not there, or not in the form this script knows; if it starts %s, point it at %s by hand"
            % tuple(map(lib.short, (p, old, new))) for p in LAUNCHERS if not starts(p, old) and not starts(p, new)]
    return out + ["restart the sessions that are open"]


def after_a_stop(steps, n):
    """What the person types when the step `n` of `steps` failed."""
    if steps is STEPS:
        return "The steps before this one are done, and Plasma works. The same command goes on from here; --undo --apply goes back."
    if n > 1:
        return "The steps before this one are done, and Plasma works. The same command goes on from here."
    return ("Nothing changed, and Plasma works. If the clean clone's copy of this script cannot run, move %s away, type "
            "`python bin/plasma sync --apply --all` here, and then the same command again." % lib.short(CLEAN))


def go(steps, apply):
    """The steps told, or done; the exit code."""
    for n, step in enumerate(steps, 1):
        line, do = step()
        print("%d. %s: %s" % (n, "already" if not do else "now" if apply else "would", line), flush=True)
        if do and apply:
            try:
                do()
            except (Refused, OSError, ValueError) as e:
                print("! %s\n%s" % (e, after_a_stop(steps, n)))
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
            why = not_from(a.point)
            if why:
                raise Refused(why)
            check_guard(a.point)
            point(a.point)
            return 0
        why = refusal()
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
