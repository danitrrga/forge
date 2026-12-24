"""plasma project add: a project set up to the whole system, new or already there; and plasma new @NAME, a session profile.

`plasma project add TARGET` takes a folder that exists (it is adopted) or a NAME to make (--template says what the new folder starts
from: a folder of examples/templates/). It prints what it sets up in sections: project file, instructions, plugins, .apex/, hooks and
guards, repository (the repo kit, the ruleset and the review gate), plugin setup, missing and doctor. Without --apply it
prints the same sections as a plan and writes nothing (it reads GitHub for the repository section; it writes there only with --apply).

What is written, in order: the folder (a made project: .gitignore, README.md, git init), the project file in config/projects/ (and with
--team the checkout's shared file, .claude/plasma-project.json, which holds the team's fields), the .apex/ folder when a listed plugin
keeps documents there (with `docs_branch` it is left to `apex docs branch`), and `plasma sync --apply NAME`. Those first writes are all or nothing: a failure or a signal takes out what this
run made. The steps after that talk to other programs (the repo kit, GitHub, each plugin's `setup` commands, `plasma doctor`): one that
fails is listed under `missing` with the words of the program that refused, and the rest of the run goes on. `--no-guard [WHY]` leaves
the guard out: the project file has no `default_branch_protected`, no repo kit and no review gate caller is written, and `missing` names
the review gate with WHY.

A plugin's `setup` commands (its plasma-plugin.json) run with <PROJECT> the project's name; that is how a plugin makes what it
needs for the project without plasma naming it.

Only the folder of the project and plasma's own project files are written. Never a CLAUDE.md, never anything outside `projects_dir`
or `--path`. Never inside the plasma checkout, and in a toy HOME never outside its world. Two runs at once take turns (STATE/new.lock).

`plasma new @NAME`, run in a project's folder, makes one profile of it (create_profile): the definition, when there is none, and the
`profiles` row; a profile row is read at a session start, so it syncs nothing."""
import contextlib
import copy
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

from plasma import ask, configure, guard, lib, mcp, plugins, profiles, suggest, sysutil

INTERRUPTED = "interrupted (Ctrl-C) -- nothing written"  # exit 130, the shell's code for it


KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\Z")  # \Z, not $: `$` also matches before one trailing newline


def framework_plugins(stack_plugins, plasma):
    """What `plugins_keep` holds for a framework project that did not choose its plugins (--plugin): every plugin the same project
    would have on without it. A project with no plugins_keep has no plugin map and so inherits the user scope's, so those come first;
    then the stack's, then skill_keep.common_plugins (sync adds those to a project that keeps plugins). Turning the framework on never
    turns a plugin off; the framework plugin itself is turned on by plasma, not listed."""
    user = lib.read_json(os.path.join(lib.HOME, ".claude", "settings.json"), quiet=True).get("enabledPlugins")
    on = [p for p, enabled in user.items() if enabled is True] if isinstance(user, dict) else []
    common = ((plasma.get("skill_keep") or {}).get("common_plugins") or [])
    return list(dict.fromkeys(on + list(stack_plugins) + [p for p in common if isinstance(p, str)]))


# The file a team commits in its checkout to say how the project is set up for everyone (lib.shared_fields reads it at every sync).
SHARED_FILE = ".claude/plasma-project.json"


def shared_in(folder):
    """Whether the checkout `folder` holds SHARED_FILE."""
    return os.path.isfile(os.path.join(os.path.expanduser(folder), *SHARED_FILE.split("/")))


def with_claude_plugins(project, name, fields, plasma):
    """A plugin that Claude Code loads turns on through `plugins_keep`, which names this member's own plugins and so is never shared:
    `project` gets it, and the common skills as `skills_keep` unless `fields` (the project's or the shared file's) sets its own."""
    if any("claude" in (plugins.load(n)[0] or {}).get("harness", ()) for n in fields.get("plugins") or []):
        project["plugins_keep"] = framework_plugins([], plasma)
        common = lib.common_skills_for("%s.claude.json" % name, plasma.get("skill_keep") or {})
        if "skills_keep" not in fields and common:
            project["skills_keep"] = common


def with_shared(project, name, plasma):
    """The project file for a checkout that holds SHARED_FILE, or (None, why not): `shared` points at it, and not one of the fields it
    sets is also written here (a field in both is a project error) -- the template's `servers: []` goes, and so do the common skills a
    shared `skills_keep` replaces. A shared `plugins` that Claude Code loads gets `plugins_keep` as --framework derives it, because the plugin
    is turned on through it and plugins_keep names this member's own plugins, so it cannot be shared. Checked as a sync reads it before any write."""
    project = dict(project, shared=SHARED_FILE)
    fields, why = lib.shared_fields(project)
    if why:
        return None, why
    for key in fields:
        project.pop(key, None)
    with_claude_plugins(project, name, fields, plasma)
    merged = lib.resolved({**project, **fields})
    why = lib.project_error(merged)
    if why:
        return None, "it would make a project every plasma sync refuses: %s" % why
    return project, None


def refuse(code, text, who="plasma new"):
    print("! %s: %s" % (who, text))
    return code


def write_file(undo, folder, filename, text):
    path = os.path.join(folder, filename)
    undo.append(("file", path))  # first: a write cut short by a signal still rolls back (rollback skips a file that is not there)
    lib.write_text(path, text)
    print("wrote  %s" % path)


def git_init(folder):
    try:
        subprocess.run(["git", "-C", folder, "init", "-q"], check=True, capture_output=True, text=True, env=lib.git_env())
    except FileNotFoundError:
        raise OSError("git init failed: git is not on PATH")
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or "").strip().splitlines()
        raise OSError("git init failed: %s" % (detail[-1] if detail else "exit %d" % e.returncode))
    print("ran    git init")


def save_copy(path, text):
    """A copy of `text` (what `path` holds now) in plasma's state folder, mode 0600: when putting the file back fails, it is the way back.
    OSError when it cannot be made, before anything is written."""
    os.makedirs(lib.STATE, exist_ok=True)
    copy_path = os.path.join(lib.STATE, "new-restore-%s-%d-%s" % (time.strftime("%Y%m%dT%H%M%S"), os.getpid(), os.path.basename(path)))
    lib.write_text(copy_path, text, mode=0o600)
    return copy_path


def forget(copy_path):
    try:
        os.unlink(copy_path)
    except OSError:
        pass


def rollback(steps):
    """Takes out what this run made, newest first. A folder only while it is empty: it never removes what it did not put there. A file
    that existed is put back from its text; if that fails the file keeps what this run wrote, its saved copy is kept, and the message
    says how to put it back (it is never to be removed: it is the project's registration). True when everything was undone."""
    stuck, unrestored = [], []
    for kind, path, *rest in reversed(steps):
        try:
            if kind == "restore":  # a file that existed: put back what it held
                try:
                    lib.write_text(path, rest[0], mode="keep")  # its mode too: the umask default turned a 0600 registry 0644
                except OSError as e:
                    unrestored.append((path, rest[1], e))
                    continue
                forget(rest[1])
                lib.record("wrote", path)
                continue
            elif kind == "file":
                os.unlink(path)
            elif kind == "tree":
                shutil.rmtree(path)
            else:
                os.rmdir(path)
            lib.record("rmtree" if kind == "tree" else "unlink", path)
        except FileNotFoundError:
            pass
        except OSError:
            stuck.append(path)
    if stuck:
        print("! plasma new: could not remove %s -- remove by hand" % ", ".join(stuck))
    for path, copy_path, why in unrestored:
        print("! plasma new: could not put back %s (%s), so it still holds what this run wrote. Its original content is saved; "
              "put it back with: cp %s %s" % (lib.short(path), why, shlex.quote(copy_path), shlex.quote(path)))
    return not (stuck or unrestored)


@contextlib.contextmanager
def creation_lock(timeout=60):
    """One `plasma new` at a time on this machine, from the checks to the last file. An flock on a file that stays: a run that
    dies frees it, so no stale lock is ever left to remove. Waiting past `timeout` is a TimeoutError."""
    path = os.path.join(lib.STATE, "new.lock")
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(sysutil.lock(path, timeout))
        except TimeoutError:
            raise TimeoutError("another plasma new still holds %s after %ds" % (path, timeout)) from None
        yield


@contextlib.contextmanager
def stopped_means_rollback():
    """TERM, INT and HUP (not on Windows) end the run as an exception, so what it made is taken out like after a failure."""
    def stop(signum, frame):
        raise SystemExit(128 + signum)
    old = {sig: signal.signal(sig, stop) for sig in sysutil.STOP_SIGNALS}
    try:
        yield
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)


def definition_changed(ctx):
    """The name of an existing profile definition that is not what the answers were checked against (changed, gone or unreadable now), or None."""
    for name, was in ctx.defs_read.items():
        try:
            if profiles.definition(name) != was:
                return name
        except profiles.ProfileError:
            return name
    return None


def end_note(made, complete):
    return "" if not made else " -- what this run made was removed" if complete else " -- the rollback is incomplete (see above)"


def target_error(target):
    """Why `target` cannot be the project's folder, or None (also when it is an empty folder that is already there)."""
    if os.path.islink(target):
        return "%s is a link, and plasma project add does not write through one" % target
    if os.path.lexists(target):
        if not os.path.isdir(target):
            return "%s exists and is not a folder" % target
        if os.listdir(target):
            return ("%s exists and is not empty, so nothing is written into it (if it is a project to adopt: plasma project add %s)"
                    % (target, target))
    return None


def world_error(target):
    """In a toy HOME (one that is not the uid's own) a project is made inside its world only: may_write() looks at the projects
    that exist, and this one does not exist yet. Same rule as there, for the new folder."""
    real_home = sysutil.real_home()
    if real_home is None:
        return "this account has no home on record, so whether HOME is a sandbox is unknown"
    if sysutil.same(lib.HOME, real_home):
        return None
    world = lib.world_dir()
    if sysutil.same(target, world) or not sysutil.is_inside(target, world):  # strictly inside, in sysutil's one spelling
        return "HOME is a sandbox (%s) and %s is outside its world (%s)" % (lib.HOME, target, world)
    return None


def confirmed(asker, a):
    """Whether the owner, who has just answered questions in a terminal, says yes to writing them (without --apply). False without a
    terminal or with --yes: that is the dry-run it always was."""
    if not asker.interactive or a.yes:
        return False
    if configure._ask("make it? [y/N] "):
        return True
    print("nothing written")
    return False


def describe(name, row, new_defs):
    """The lines of the plan that show the profile's definition and its row."""
    return ["  profile     @%s: definition config/profile-defs/%s.json is %s" % (name, name, "made" if name in new_defs else "used as it is"),
            "              skills %s; servers %s" % (", ".join(row.get("skills", [])) or "none",
                                                     ", ".join("%s=%s" % kv for kv in row.get("servers", {}).items()) or "none"),
            "  default     the project's own lists are the profile %r; the profiles are offered beside it" % ask.DEFAULT_LABEL]


def write_definitions(undo, new_defs):
    """config/profile-defs/<name>.json for each new definition, its folder first when it is not there. Each is on the undo list before
    the call that can fail."""
    if not new_defs:
        return
    folder = os.path.dirname(profiles.definition_path("x"))
    if not os.path.isdir(folder):
        undo.append(("dir", folder))
        os.mkdir(folder)
        lib.record("mkdir", folder)
    for pname, d in new_defs.items():
        write_file(undo, folder, pname + ".json", lib.dumps(d) + "\n")


def create_profile(a):
    """`plasma new @NAME`, run in a project's folder: a session profile NAME for that project, with the questions that
    belong to a profile (skills by sets and the final list, servers). Writes the definition (config/profile-defs/NAME.json, when there
    is none) and the project's `profiles` row; a profile row is read when a session starts, so nothing is synced. Exit 0 made (or
    planned), 1 a step failed or was cancelled, 2 a refusal or a missing answer."""
    name = a.path[1:]
    why = profiles.name_error(name)
    if why:
        return refuse(2, "%s is not a profile name: %s" % (a.path, why))
    try:
        project, _ = configure.project_here()
    except configure.Refusal as e:
        return refuse(2, str(e))
    project_file = os.path.join(lib.PROJECTS, project + ".claude.json")
    try:
        text = lib.read_text(project_file)
        doc = json.loads(text)
    except (lib.Unreadable, ValueError, TypeError) as e:
        return refuse(1, "%s cannot be read (%s)" % (lib.short(project_file), e))
    if doc.get("frozen"):
        return refuse(2, "project %s is frozen: plasma writes nothing for it, so a profile here would do nothing" % project)
    try:
        whole = configure.whole_note(project_file, text)
    except configure.Failure as e:
        return refuse(1, str(e))
    given = doc.get("profiles") if isinstance(doc.get("profiles"), dict) else {"default": ask.DEFAULT_LABEL, "offered": {}}
    if name == given["default"]:
        return refuse(2, "%s is the label of project %s's own lists (profiles.default), so it cannot also be a profile" % (name, project))
    if name in given["offered"]:
        return refuse(2, "project %s already offers @%s: change it with plasma config %s @%s" % (project, name, project, name))
    lib.settings.cache_clear()
    plasma = copy.deepcopy(lib.settings())
    ctx = ask.Context(project, plasma, doc)
    asker = ask.make_asker()
    try:
        target, bad = ask.gather(a, ctx, asker, name)
        row, new_defs = {}, {}
        if not bad:
            row, new_defs, bad = ask.apply(ctx, name, target)
    except KeyboardInterrupt:
        return refuse(130, INTERRUPTED)
    except ask.Cancelled as e:
        return refuse(1, "%s -- nothing written" % e)
    if bad:
        return refuse(2, "nothing written, %s" % "; ".join(bad))
    doc["profiles"] = {"default": given["default"], "offered": {**given["offered"], name: row}}
    why = lib.project_error(doc)
    if why:
        return refuse(2, "nothing written, the project file would not be valid: %s" % why)
    print("plasma new @%s: %s in project %s" % (name, "APPLY" if a.apply else "PLAN, nothing written (--apply makes it)", project))
    for line in describe(name, row, new_defs):
        print(line)
    print("  project     config/projects/%s.claude.json: profiles.offered.%s%s" % (
        project, name, "" if isinstance(json.loads(text).get("profiles"), dict) else
        " (and profiles.default %r: the project's own lists)" % given["default"]))
    if whole:
        print("              %s" % whole)
    try:
        if not (a.apply or confirmed(asker, a)):
            return 0
    except KeyboardInterrupt:
        return refuse(130, INTERRUPTED)
    writable, reason = lib.may_write()
    if not writable:
        print(reason)
        return 1
    undo, made, complete = [], False, True
    try:
        with creation_lock(), stopped_means_rollback():
            try:
                if lib.read_text(project_file) != text:
                    return refuse(2, "%s changed while the answers were asked; nothing written. Run the command again" % lib.short(project_file))
                taken = [n for n in new_defs if os.path.lexists(profiles.definition_path(n))]
                if taken:
                    return refuse(2, "config/profile-defs/%s.json exists now; nothing written. Run the command again" % taken[0])
                changed = definition_changed(ctx)
                if changed:
                    return refuse(2, "config/profile-defs/%s.json changed meanwhile; nothing written. Run the command again" % changed)
                write_definitions(undo, new_defs)
                saved = save_copy(project_file, text)
                undo.append(("restore", project_file, text, saved))  # before the write that can fail: the file is put back as it was
                lib.write_text(project_file, lib.dumps(doc) + "\n", mode="keep")
                print("wrote  %s" % os.path.relpath(project_file, lib.STACK))
                forget(saved)
            except BaseException:
                made = bool(undo)
                complete = rollback(steps=undo)  # still under the lock: the next plasma new reads the committed state or the restored one
                raise
    except BaseException as e:
        if not isinstance(e, Exception):
            print("! plasma new: stopped%s" % end_note(made, complete))
            raise
        print("! plasma new: %s%s" % (e, end_note(made, complete)))
        return 2 if isinstance(e, TimeoutError) else 1
    print("start it: plasma start @%s" % name)
    return 0


# A template is a folder of the checkout's examples/templates/: template.json and gitignore, each complete on its own (no code or text is
# shared between templates). The files are copied as they are with {{KEY}} replaced; the README text has no folder, so it is here.
TEMPLATES_DIR = os.path.join(lib.ROOT, "examples", "templates")
TEMPLATE_KEYS = ("description", "servers", "checks", "skill_sets")
PLACEHOLDER = re.compile(r"\{\{([A-Za-z][A-Za-z0-9_]*)\}\}")
README = "# {{NAME}}\n"
# The repo kit's variant (a folder of repo-kit/files) of each template; a template that is no key has none, and the kit is listed under `missing`.
KIT_VARIANT = {"python": "python-uv", "node": "node-pnpm", "next": "node-pnpm", "tauri": "node-pnpm"}
# What an adopted folder's manifest says its variant is (a package.json: node-npm when the project uses npm).
KIT_MANIFESTS = (("pyproject.toml", "python-uv"), ("package.json", "node-pnpm"))
KIT_CI = os.path.join(".github", "workflows", "ci.yml")
APEX_README = ("# .apex\n\nThe agent documents of this project: plans, status and checkpoints. They are committed with the project, "
              "so every session and every member reads the same ones.\n")
HANDOFF = "new-handoff.md"
NO_GUARD_WHY = "left out with --no-guard"


def template_names():
    return sorted(n for n in os.listdir(TEMPLATES_DIR) if os.path.isdir(os.path.join(TEMPLATES_DIR, n))) if os.path.isdir(TEMPLATES_DIR) else []


def substitute(where, files, values):
    """(files with every {{KEY}} replaced, errors, warnings). `files` is {file name: text}, `values` {KEY: text}. A {{KEY}} with
    no value is an error (`unresolved {{KEY}} in <where>/<file>`) and is left in the text, which is then never written;
    a value that no file used is a warning."""
    out, errors, used = {}, [], set()
    for fn, text in files.items():
        unresolved = []

        def put(m):
            if m.group(1) in values:
                used.add(m.group(1))
                return values[m.group(1)]
            if m.group(0) not in unresolved:
                unresolved.append(m.group(0))
            return m.group(0)
        out[fn] = PLACEHOLDER.sub(put, text)
        errors.extend("unresolved %s in %s/%s" % (u, where, fn) for u in unresolved)
    unused = sorted(set(values) - used)
    return out, errors, ["{{%s}} was given and nothing in %s used it" % (k, where) for k in unused]


def load_template(template, name):
    """(template.json read and checked, {gitignore, README.md} with the project's NAME in) of one template. ValueError, with one
    line, when a file is missing or wrong or a {{KEY}} has no value: that is found before anything is written."""
    where = "templates/%s" % template
    texts = {}
    for fn in ("template.json", "gitignore"):
        try:
            with open(os.path.join(TEMPLATES_DIR, template, fn), encoding="utf-8") as fh:
                texts[fn] = fh.read()
        except (OSError, ValueError) as e:
            raise ValueError("%s/%s cannot be read: %s" % (where, fn, e))
    try:
        doc = json.loads(texts["template.json"])
    except ValueError as e:
        raise ValueError("%s/template.json is not valid JSON: %s" % (where, e))
    if not isinstance(doc, dict):
        raise ValueError("%s/template.json is not a JSON object" % where)
    missing = [k for k in TEMPLATE_KEYS if k not in doc]
    if missing:
        raise ValueError("%s/template.json lacks %s" % (where, ", ".join(missing)))
    extra = sorted(set(doc) - set(TEMPLATE_KEYS))
    if extra:
        raise ValueError("%s/template.json has %s, which is no key of a template (the keys: %s)" % (where, ", ".join(extra), ", ".join(TEMPLATE_KEYS)))
    if not isinstance(doc["description"], str) or not all(isinstance(doc[k], list) and all(isinstance(x, str) for x in doc[k]) for k in TEMPLATE_KEYS[1:]):
        raise ValueError("%s/template.json: description is a text and servers, checks and skill_sets are lists of texts" % where)
    files, errors, _ = substitute(where, {"gitignore": texts["gitignore"], "README.md": README}, {"NAME": name})
    if errors:
        raise ValueError("; ".join(errors))
    return doc, files


def handoff_text(name, folder, template, checks, shared):
    """The handover document, examples/new-handoff.md with {{NAME}}, {{FOLDER}}, {{TEMPLATE}}, {{CHECKS}} and {{FILE}} (where the
    two values go: the team's file when `shared`) filled in. ValueError, with one line, when the file cannot be read or a {{KEY}} has no value."""
    from plasma import cli  # at call time: plasma/cli.py imports this module
    try:
        text = cli.example_text(HANDOFF)
    except OSError as e:
        raise ValueError("examples/%s cannot be read: %s" % (HANDOFF, e))
    out, errors, _ = substitute("examples", {HANDOFF: text}, {"NAME": name, "FOLDER": folder, "TEMPLATE": template or "adopted",
                                                              "FILE": "`%s`, the file the team commits in this repository" % SHARED_FILE if shared
                                                              else "`config/projects/%s.claude.json`, the project's file in plasma's data" % name,
                                                              "CHECKS": ", ".join("`%s`" % c for c in checks) or "none"})
    if errors:
        raise ValueError("; ".join(errors))
    return out[HANDOFF]


def path_like(arg):
    """Whether `arg` is written as a path (a name never is): it holds a separator or starts with . or ~."""
    return "/" in arg or os.sep in arg or arg[:1] in (".", "~")


def moved(a):
    """`plasma new` for anything but a profile: exit 2 with the command that replaces it."""
    return refuse(2, "plasma new no longer sets up a project: use `plasma project add %s%s` (a name to make needs --template, one of: %s)"
                  % (a.path, " --template " + a.stack if getattr(a, "stack", None) else "", ", ".join(template_names()) or "none"))


class Report:
    """What `project add` prints: one section at a time, each line a plan (without --apply) or what was done, and the list of
    what is missing (`failed`: a step that was tried and did not work, against one that cannot be done yet)."""

    def __init__(self, apply):
        self.apply, self.missing = apply, []

    def section(self, title):
        print("\n== %s ==" % title, flush=True)

    def say(self, text):
        print("  %s" % text, flush=True)

    def lack(self, what, why, failed=False):
        self.missing.append((what, why, failed))

    def step(self, text, fn, what, failed=True):
        """Runs `fn` with --apply, and says `would` without it. An error of the program `fn` talks to (a failed command, GitHub's
        refusal) is listed under missing as `what`, with the program's own words, and the run goes on. True when it worked."""
        if not self.apply:
            self.say("would: %s" % text)
            return True
        try:
            fn()
        except (guard.GhError, guard.GuardError, OSError, ValueError, subprocess.SubprocessError) as e:
            self.say("failed: %s" % text)
            self.lack(what, str(e).strip() or type(e).__name__, failed)
            return False
        self.say("done:  %s" % text)
        return True


def first_line(text):
    return next((l.strip() for l in (text or "").splitlines() if l.strip()), "")


def setup_env(plugin, project):
    """The variables a plugin's `env` names (plasma-plugin.json) that its setup command needs, from credentials/secrets.json: the secret the
    project's own field names, else the variable's own name, as sync writes them into a session. A variable the caller's shell holds is not
    replaced; a secret the store lacks is left out."""
    spec, _ = plugins.load(plugin)
    stored = mcp.load_secrets(quiet=True)
    out = {}
    for var, field in ((spec or {}).get("env") or {}).items():
        value = stored.get((project.get(field) if field else None) or var)
        if value and var not in os.environ:
            out[var] = value
    return out


def run_command(argv, cwd=None, extra_env=None):
    """Runs `argv`; OSError with the program's own last line when it cannot start or exits non-zero. A leading `python3` is this
    interpreter (on Windows `python3` is a launcher stub that runs nothing)."""
    argv = [sys.executable if i == 0 and w == "python3" else lib.expand(w) for i, w in enumerate(argv)]
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=dict(lib.git_env(), **(extra_env or {})))
    except FileNotFoundError:
        raise OSError("%s is not installed" % argv[0])
    if r.returncode:
        lines = [l.strip() for l in ((r.stderr or "") + (r.stdout or "")).splitlines() if l.strip()]
        raise OSError("%s exited %d: %s" % (os.path.basename(argv[0]), r.returncode, lines[-1] if lines else "no output"))
    return r


def adopt_or_make(a):
    """(target, name, make, parent) for `plasma project add TARGET`, or an int, the exit code of a refusal: TARGET is a folder that
    exists (adopted) or a bare name (made, in --path or projects_dir)."""
    arg = a.target
    isdir = os.path.isdir(os.path.expanduser(arg))
    if isdir:
        if a.template is not None or a.parent_dir is not None:
            return refuse(2, "%s is a folder that exists, so it is adopted as it is: --template and --path belong to making a project from a name" % arg, "plasma project add")
        target = os.path.realpath(os.path.expanduser(arg))
        name = a.name or os.path.basename(target)
        return target, name, False, None
    if path_like(arg):
        return refuse(1, "%s is not a directory (a path is only ever adopted; to make a project give its name alone, with --template and --path DIR)" % arg, "plasma project add")
    if a.name or a.writes_tracked_files:
        return refuse(2, "--name and --writes-tracked-files belong to adopting a folder, and %s is not one" % arg, "plasma project add")
    problems = []
    names = template_names()
    if not names:
        problems.append("there are no templates (no folder in %s)" % TEMPLATES_DIR)
    elif a.template is None:
        problems.append("--template is missing (one of: %s)" % ", ".join(names))
    elif a.template not in names:
        problems.append("--template: %s" % suggest.message("template", a.template, names))
    if a.parent_dir is not None:
        if not a.parent_dir.strip():
            return refuse(2, "--path is empty: give the folder to make the project in", "plasma project add")
        parent = os.path.abspath(os.path.expanduser(a.parent_dir))
        source = "--path %s" % a.parent_dir
    else:
        configured = lib.settings().get("projects_dir")
        source, parent = "projects_dir", None
        if configured is None:
            problems.append("no folder to make it in: pass --path DIR or set projects_dir in config/plasma.json")
        elif not isinstance(configured, str) or not os.path.isabs(os.path.expanduser(configured)):
            problems.append("projects_dir in config/plasma.json must be an absolute path or start with ~ (it is %r)" % (configured,))
        else:
            parent = os.path.expanduser(configured)
    if parent is not None and not os.path.isdir(parent):
        problems.append("%s is not a directory (it is not made for you): `mkdir %s`, or give --path DIR, or change projects_dir in config/plasma.json"
                        % (source if a.parent_dir is not None else "projects_dir (%s)" % parent, parent))
    if problems:
        return refuse(2, "nothing written, %s (no directory %s here: to adopt a directory, give its path)" % ("; ".join(problems), arg), "plasma project add")
    return os.path.join(os.path.realpath(parent), arg), arg, True, parent


def project_fields(a, template):
    """The fields a plain project gets from the flags, as the shared file or the project file holds them."""
    fields = {}
    if a.team:
        fields["team"] = True
    if a.plugin:
        fields["plugins"] = list(dict.fromkeys(a.plugin))
    if not a.no_guard:
        fields["default_branch_protected"] = True
    if template and template["checks"]:
        fields["checks"] = list(template["checks"])
    return fields


def uses_npm(target):
    """Whether the Node.js project in `target` uses npm: its `packageManager` says so, or, without one, its only lock file is npm's."""
    package = lib.read_json(os.path.join(target, "package.json"), quiet=True)
    manager = package.get("packageManager") if isinstance(package, dict) else None
    if isinstance(manager, str):
        return manager.split("@")[0] == "npm"
    has = lambda name: os.path.isfile(os.path.join(target, name))  # noqa: E731
    return (has("package-lock.json") or has("npm-shrinkwrap.json")) and not has("pnpm-lock.yaml")


def kit_variant(target, template_name, make):
    """The repo kit variant of the project: its template's, or (a folder that exists) the one its manifest says; None when it has none."""
    if make:
        return KIT_VARIANT.get(template_name)
    variant = next((v for manifest, v in KIT_MANIFESTS if os.path.isfile(os.path.join(target, manifest))), None)
    return "node-npm" if variant == "node-pnpm" and uses_npm(target) else variant


def kit_clashes(target, variant):
    """The paths of the kit that `target` already has: the kit overwrites no file, and with one there it writes none."""
    roots = [os.path.join(lib.ROOT, "repo-kit", "files", d) for d in ("common", variant)]
    rels = [os.path.relpath(os.path.join(d, n), root) for root in roots for d, _, names in os.walk(root) for n in names]
    return sorted(rel.replace(os.sep, "/") for rel in rels if os.path.lexists(os.path.join(target, rel)))


def doctor_fails(text):
    return [l for l in text.splitlines() if l.startswith("FAIL")]


def no(code, text):
    return refuse(code, text, "plasma project add")


def add(a, gh=None):  # noqa: C901
    """`plasma project add TARGET`. Exit 0 set up (or planned), 1 the world refuses or a step failed, 2 an answer is wrong or missing."""
    gh = gh or guard.gh_api
    if not os.path.exists(lib.SETTINGS):
        return no(1, "config/plasma.json missing -- run bin/plasma init")
    got = adopt_or_make(a)
    if isinstance(got, int):
        return got
    target, name, make, parent = got
    if not KEBAB.match(name):
        return no(2, "%r is not a project name (lowercase letters and digits, single dashes between them; it cannot start with @ or -)%s"
                      % (name, "" if make else " -- pass --name"))
    shared = shared_in(target)
    if shared and (a.team or a.plugin or a.no_guard):
        return no(2, "%s holds %s, which sets the project up for the team: --team, --plugin and --no-guard do not apply to it; "
                         "run plasma project add %s alone" % (a.target, SHARED_FILE, a.target))
    template = files = None
    if make:
        try:
            template, files = load_template(a.template, name)
        except ValueError as e:
            return no(2, "nothing written, %s" % e)
        if (target + os.sep).startswith(os.path.realpath(lib.ROOT) + os.sep):
            return no(2, "%s is inside the plasma checkout (%s): a project is never made there" % (target, lib.ROOT))
        why = world_error(target) or target_error(target)
        if why:
            return no(1, why)
    key = "%s.claude.json" % name
    project_file = os.path.join(lib.PROJECTS, key)
    if os.path.lexists(project_file):
        return no(1, "%s is already registered (config/projects/%s)" % (name, key))
    for other, prof in sorted(lib.projects().items()):
        if not make and prof.get("project_path") and sysutil.same(prof["project_path"], target):
            return no(1, "%s is already registered as the project %s (config/projects/%s.claude.json)" % (a.target, other, other))
    from plasma import cli
    project = json.loads(cli.example_text("project.claude.json"))
    project.update(project=name, project_path=lib.portable(target), writes_tracked_files=bool(a.writes_tracked_files))
    if a.no_command_guard:
        project.pop("command_guard", None)
    fields = {} if shared else project_fields(a, template)
    bad = plugins.list_error(fields.get("plugins", [])) or next(filter(None, (plugins.load(n)[1] for n in fields.get("plugins", []))), None)
    if bad:
        return no(2, "nothing written, %s" % bad)
    shared_text = None
    if shared:
        project, why = with_shared(project, name, lib.settings())
        if why:
            return no(2, "nothing written, %s: %s" % (SHARED_FILE, why))
        fields = lib.shared_fields(dict(project))[0] or {}
    elif a.team:
        project["shared"] = SHARED_FILE
        with_claude_plugins(project, name, fields, lib.settings())
    else:
        project.update(fields)
        with_claude_plugins(project, name, fields, lib.settings())
    why = lib.project_error(lib.resolved({**project, **fields}))
    if why:
        return no(2, "nothing written, the project file would not be valid: %s" % why)
    listed = list(fields.get("plugins") or [])
    keeps = [n for n in listed if (plugins.load(n)[0] or {}).get("ignore")]
    if a.team:
        # A protected default branch takes no save of a document, so a new team's live on a branch of their own; one that already commits
        # them keeps its way until it chooses. git_tracks says "tracked" where there is no repository, hence the question before it.
        if keeps and not a.no_guard and (make or not lib.in_git_repo(target) or not lib.git_tracks(target, ".apex")):
            fields["docs_branch"] = True
        shared_text = lib.dumps(fields) + "\n"
    on_docs_branch = fields.get("docs_branch") is True
    variant = kit_variant(target, a.template, make)
    asks = listed and not {"protected_paths", "checks_quick"} <= fields.keys()  # the two values the handover is about: a team's file may have both
    try:
        handoff = handoff_text(name, target, a.template, fields.get("checks", []), shared or a.team) if asks else None
    except ValueError as e:
        return no(2, "nothing written, %s" % e)
    if a.apply:
        ok, why = lib.may_write()
        if not ok:
            print(why)
            return 1
    out = Report(a.apply)
    print("plasma project add %s: %s" % (name, "APPLY" if a.apply else "PLAN, nothing written (--apply makes it)"))

    out.section("project file")
    if make:
        out.say("folder       %s" % target)
        out.say(".gitignore   template %s, written first; README.md; %s" % (a.template, "git init" if not a.no_git else "no git init (--no-git)"))
    else:
        out.say("folder       %s (adopted as it is)" % target)
    out.say("project      config/projects/%s%s" % (key, " (shared: %s holds the team's fields)" % SHARED_FILE if shared or a.team else ""))
    if shared_text:
        out.say("shared       %s: %s (committed by the team)" % (SHARED_FILE, ", ".join(fields)))
    elif shared:
        out.say("shared       %s is kept as it is: %s" % (SHARED_FILE, ", ".join(fields) or "no fields"))
    else:
        out.say("fields       %s" % (", ".join("%s=%s" % (k, json.dumps(v)) for k, v in fields.items()) or "none"))

    undo, made, complete = [], False, True
    if a.apply:
        try:
            with stopped_means_rollback(), creation_lock():
                try:
                    if os.path.lexists(project_file) or (make and target_error(target)):
                        return no(2, "another plasma project add got there first")
                    if make:
                        if not os.path.isdir(target):  # an empty folder that is already there is used, and a rollback leaves it
                            os.mkdir(target)
                            undo.append(("dir", target))
                            lib.record("mkdir", target)
                            print("made   %s/" % target)
                        write_file(undo, target, ".gitignore", files["gitignore"])
                        if not a.no_git:
                            undo.append(("tree", os.path.join(target, ".git")))
                            git_init(target)
                        write_file(undo, target, "README.md", files["README.md"])
                    if shared_text:
                        folder = os.path.join(target, ".claude")
                        if not os.path.lexists(folder):
                            os.mkdir(folder)
                            undo.append(("dir", folder))
                            lib.record("mkdir", folder)
                        write_file(undo, folder, os.path.basename(SHARED_FILE), shared_text)
                    if keeps and not on_docs_branch and not os.path.lexists(os.path.join(target, ".apex")):
                        folder = os.path.join(target, ".apex")
                        os.mkdir(folder)
                        undo.append(("dir", folder))
                        lib.record("mkdir", folder)
                        write_file(undo, folder, "README.md", APEX_README)
                    undo.append(("file", project_file))
                    lib.write_text(project_file, lib.dumps(project) + "\n")
                    print("wrote  %s" % os.path.relpath(project_file, lib.STACK))
                except BaseException:
                    made = bool(undo)
                    complete = rollback(undo)
                    raise
        except BaseException as e:
            if not isinstance(e, Exception):
                print("! plasma project add: stopped%s" % end_note(made, complete))
                raise
            print("! plasma project add: %s%s" % (e, end_note(made, complete)))
            return 2 if isinstance(e, TimeoutError) else 1

    out.section("instructions")
    names = [n for n in ("CLAUDE.md", "AGENTS.md") if os.path.isfile(os.path.join(target, n))]
    out.say("folder has %s" % (", ".join(names) or "no CLAUDE.md or AGENTS.md (plasma never writes one)"))
    out.say("sync writes the shared instruction document and the pointer to it%s" % (
        " in the folder's own files" if project.get("writes_tracked_files")
        else " beside them, never in a tracked file (the document copy only where the folder's .gitignore already ignores .claude/AGENT-SYSTEM.md)"))

    synced = True
    if a.apply:
        r = lib.run(["bin/plasma", "sync", "--apply", name], capture=True)
        synced = not r.returncode
        out.say("%s plasma sync --apply %s" % ("done: " if synced else "failed:", name))
        if not synced:
            out.lack("sync", "plasma sync --apply %s exited %d: %s" % (name, r.returncode, first_line(r.stderr or r.stdout)), True)
    else:
        out.say("would: plasma sync --apply %s" % name)

    out.section("plugins")
    if not listed:
        out.say("none listed (--plugin NAME lists one)")
    for n in listed:
        out.say("%-12s %s" % (n, "installed" if n in plugins.installed() else "NOT installed: plasma plugin add"))
        if n not in plugins.installed():
            out.lack("plugin %s" % n, "not installed: run `plasma plugin add`", False)

    out.section(".apex/")
    if keeps and on_docs_branch:
        out.say("%s: each `apex docs commit` pushes the documents to the branch apex-docs at once, and in a public repository everyone can read them"
                % ", ".join(keeps))
        out.say("next: `apex docs branch`, once in each clone, after the default branch is on origin; it makes the folder")
    elif keeps:
        out.say("%s: the folder is %s and its documents are committed with the project (the plugin's ignore block keeps them tracked)"
                % (", ".join(keeps), "made with a README" if a.apply else "made (README.md)"))
    else:
        out.say("none: no listed plugin keeps documents in the project")

    out.section("hooks and guards")
    out.say("plasma sync writes the project's .claude/settings.local.json: the hooks, the permissions, and the guards its fields ask for")
    out.say("guards       %s" % (", ".join(k for k in ("command_guard", "worktree_guard") if project.get(k)) or "none asked (command_guard, worktree_guard)"))

    out.section("repository (repo kit, ruleset and review gate)")
    git_ok = make and not a.no_git or lib.in_git_repo(target)  # a plan runs before the git init of --apply
    if variant:
        runtime, manager = variant.split("-")
        kit = ["repo-kit/kit.py", "render", "--into", target, "--runtime", runtime, "--package-manager", manager]
    if a.no_guard:
        out.say("repo kit     left out (--no-guard)")
    elif os.path.isfile(os.path.join(target, KIT_CI)):
        out.say("repo kit     already there (%s exists): kept as it is" % KIT_CI.replace(os.sep, "/"))
    elif variant is None:
        out.say("repo kit     no kit variant for this project")
        out.lack("repo kit", "no kit runtime for %s: render it by hand with repo-kit/kit.py" % ("template %s" % a.template if make else "this folder (no pyproject.toml or package.json)"), False)
    elif not git_ok:
        out.say("repo kit     needs a git repository")
        out.lack("repo kit", "%s is not a git repository: git init, then %s" % (target, shlex.join(kit)), False)
    elif kit_clashes(target, variant):
        there = ", ".join(kit_clashes(target, variant))
        out.say("repo kit     left out: the folder has its own %s" % there)
        out.lack("repo kit", "the folder has its own %s and the kit overwrites no file, so none of the kit was written: move that away and run %s, "
                             "or copy what you want from repo-kit/files" % (there, shlex.join(kit)), False)
    else:
        out.step("render the %s repo kit into the folder (CI, git hook, Dependabot, PR template)" % variant,
                 lambda: run_command([sys.executable, os.path.join(lib.ROOT, *kit[0].split("/"))] + kit[1:]), "repo kit")
    guard_section(out, a, name, target, fields, gh)

    out.section("plugin setup")
    commands = [(n, c) for n in listed for c in plugins.setup_commands(n, name)]
    if not commands:
        out.say("none: no listed plugin has a setup command")
    if commands and a.apply and not synced:
        out.say("not run: the sync failed")
    else:
        for n, c in commands:
            text = "%s: %s" % (n, c)
            if a.apply:
                try:
                    run_command(shlex.split(c), cwd=target, extra_env=setup_env(n, {**project, **fields}))
                except (OSError, ValueError, subprocess.SubprocessError) as e:
                    out.say("failed: %s" % text)
                    out.lack("%s setup" % n, str(e).strip() or type(e).__name__, True)
                else:
                    out.say("done:  %s" % text)
            else:
                out.say("would: %s" % text)

    out.section("missing")
    for what, why, _ in out.missing:
        out.say("%-14s %s" % (what, why))
    if not out.missing:
        out.say("nothing")

    out.section("doctor")
    code = 1 if any(failed for _, _, failed in out.missing) and a.apply else 0
    if not a.apply:
        out.say("would: plasma doctor %s" % name)
        return 0
    r = lib.run(["bin/plasma", "doctor", name], capture=True)
    print(r.stdout, end="")
    if r.stderr:
        print(r.stderr, end="")
    fails = doctor_fails(r.stdout)
    if (r.returncode and not any(l.startswith("FAIL") for l in r.stdout.splitlines())):
        fails = ["plasma doctor exited %d and printed no FAIL row" % r.returncode]
    if fails:
        print("! plasma project add: %s is registered, but plasma doctor %s fails: %s" % (
            name, name, " | ".join(l.strip() for l in fails)), flush=True)
        code = 1
    if handoff:
        print("\n== handover: paste this into claude, started in %s ==\n" % target)
        print(handoff.rstrip("\n"))
    print("\nopen a session in the folder: cd %s && claude" % shlex.quote(target), flush=True)
    return code


def guard_section(out, a, name, target, fields, gh):
    """The ruleset and the review gate of the repository (plasma/guard.py's steps for it). Reads GitHub in a plan as well, writes there
    only with --apply; a step GitHub refuses is listed under missing with GitHub's words, and the next step still runs."""
    if a.no_guard:
        out.say("ruleset      left out (--no-guard)")
        out.say("review gate  left out (--no-guard)")
        out.lack("review gate", a.no_guard_reason or NO_GUARD_WHY, False)
        return
    if not fields.get("default_branch_protected"):
        out.say("ruleset      not asked: the shared file does not set default_branch_protected")
        out.lack("review gate", "%s does not set default_branch_protected: add it there, then plasma guard %s --apply" % (SHARED_FILE, name), False)
        return
    eng = guard.Engine()
    try:
        eng.provider()
    except guard.GuardError as e:
        out.say("ruleset      not set up: %s" % e)
        out.lack("review gate", "%s: plasma guard %s --apply, once one is installed" % (e, name), False)
        return
    prof = {"project": name, "project_path": target, **fields}
    try:
        found = guard.find({**lib.projects(), name: prof}, os.path.join(lib.MACHINE, "plugins"), gh, name)
    except guard.GhError as e:
        out.say("ruleset      not looked at: %s" % e)
        out.lack("review gate", "%splasma guard: %s" % (lib.NOT_ARMED, e), False)
        return
    left = found.unreadable + found.skipped + found.not_looked
    if not found.repos:
        why = "; ".join(left) or "no repository to look at"
        out.say("ruleset      not set up: %s" % why)
        out.lack("review gate", "%s: create the repository on GitHub, then plasma guard %s --apply" % (why, name), False)
        return
    repo = found.repos[0]
    try:
        steps, notes = guard.plan(repo, gh, eng)
    except (guard.GhError, guard.GuardError, ValueError) as e:
        out.say("ruleset      could not be planned: %s" % e)
        out.lack("review gate", "%s: %s" % (repo.slug, e), True)
        return
    seen = set()
    for s in steps:
        what = "review gate" if "guard PR" in s.text else "actions policy" if "Actions policy" in s.text else "ruleset"
        seen.add(what)
        out.step("%s: %s" % (what, s.text), s.fn, what)
    blocked = [n for n in notes if n.startswith(guard.POLICY_BLOCKED)]
    for n in blocked:
        seen.add("actions policy")
        out.lack("actions policy", n, True)
    for what in ("ruleset", "review gate", "actions policy"):
        if what not in seen:
            out.say("%-12s nothing to change at %s" % (what, repo.slug))
    for n in notes:
        if n not in blocked:
            out.say(n)
