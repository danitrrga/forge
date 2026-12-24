#!/usr/bin/env python3
"""Sync the canonical agent-system doc into every managed project + wire a pointer.

WHY
  Agents keep breaking the shared config system through amnesia / editing the wrong (generated)
  file. The cure is one canonical explainer, present and current in every project, referenced from
  each project's real AGENTS.md so Claude Code, agy and Codex read the same rules without needing
  a symbolic link.

WHAT IT DOES (idempotent, dry-run by default)
  Canonical doc: <stack>/config/AGENT-SYSTEM.md
  For each managed project (derived from config/projects/*.claude.json project_path):
    1. copy the doc -> <project>/.claude/AGENT-SYSTEM.md  (with a GENERATED banner)
    2. ensure <project>/.gitignore ignores .claude/AGENT-SYSTEM.md (and AGENTS.local.md when
       present or migrating)
    3. ensure <project>/AGENTS.md exists as a real file and contains the pointer block
       (replaced between stable markers -> never touches the rest of the file)

  With `--migrate`, also migrates a managed project from the old CLAUDE.md layout:
    - unlinks an old `AGENTS.md -> CLAUDE.md` symlink cleanly (and releases its ownership claim);
    - renames `CLAUDE.md` -> `AGENTS.md` and `CLAUDE.local.md` -> `AGENTS.local.md` without
      clobbering an existing target (refuses and names both if a conflict exists);
    - writes the local-include lines (`@AGENTS.local.md` and `@[local](AGENTS.local.md)`) once;
    - ensures `AGENTS.local.md` is git-ignored in git repositories.

  What it creates and could not recognise afterwards is recorded in the ownership record
  (plasma/owned.py, part "system-doc"): the ignore line(s) of step 2, only when this run made them.
  The copy and the pointer block are recognisable by their content and markers, and need no claim.

USAGE
  python scripts/sync/sync_system_doc.py            # dry-run (prints what would change)
  python scripts/sync/sync_system_doc.py --apply     # write
  python scripts/sync/sync_system_doc.py --migrate [--apply]  # migrate CLAUDE.md -> AGENTS.md

Runs from `plasma session-start`, scoped to the session's own project.
"""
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

from plasma import lib, owned, sysutil  # noqa: E402
from plasma.system_doc import BEGIN, CANON, END, GEN_BANNER, ROOT_DOC, STACK_DOC, block_span, doc_text, home_form, marker_error  # noqa: E402
# main() sets these from the argv it is handed (a SessionStart run writes its own project only; a refused --apply is a dry-run):
# read at import, a run loaded in-process would parse its caller's argv.
CTX = lib.Ctx(False, None, True)
MIGRATE = False
WORLD = None
PART = "system-doc"  # this script's share of the ownership record's claims on a file
DOC_ENTRY = ".claude/AGENT-SYSTEM.md"
LOCAL_FILE = "AGENTS.local.md"
INCLUDE_CLAUDE = "@AGENTS.local.md"
INCLUDE_AGY = "@[local](AGENTS.local.md)"
INCLUDES = (INCLUDE_CLAUDE, INCLUDE_AGY)

# La linea en blanco tras BEGIN no es cosmetica. `gsd-tools
# generate-claude-md` normaliza el fichero dejando un renglon vacio entre el
# marcador y el encabezado; este guion lo escribia sin el. Los dos corren en cada
# SessionStart, asi que se lo quitaban y se lo ponian por turnos y el fichero
# aparecia sucio en `git status` para siempre. Un fichero permanentemente sucio
# ensena a la gente a no mirar `git status`, que es exactamente el modo de fallo
# que el .gitignore de otro proyecto lleva documentando: no da error,
# da silencio.
POINTER = (
    BEGIN + "\n\n"
    "## Shared agent-config system\n\n"
    "This project's MCP servers, skills, plugins, and memory are governed by a **shared system "
    "rooted in plasma** (`" + ROOT_DOC + "`). Generated files here "
    "(`.claude/settings.local.json`, `~/.claude.json`) are **overwritten on every "
    "SessionStart** — do not hand-edit them. `.mcp.json` is NOT one of them: nothing generates "
    "it, so it is yours to maintain and it will never be corrected.\n\n"
    "**Before changing any MCP server, skill, plugin, secret, or memory store, read "
    "[`.claude/AGENT-SYSTEM.md`](.claude/AGENT-SYSTEM.md)** — it explains what to edit in plasma "
    "`config/` and which generator to run. Editing the wrong file silently breaks across "
    "sessions.\n"
    + END
)


# How a verdict paragraph opens, here and in a plugin's `instructions`: a project with its own keeps only that one.
UI_LEAD = "**A UI change that needs a choice from the owner**"


def ui_paragraph(proj_dir, profs):
    """The paragraph a project with a user interface (`"ui": true` in its file) and its own `verdict_command` gets: a visual choice
    goes on a verdict page, never into a chat question, and the command is the project's. A project without the command gets none
    from here: the generic verdict tool is a plugin's, and its paragraph comes from the plugin's `instructions`."""
    mine = [p for p in profs.values()
            if p.get("ui") is True and not p.get("frozen") and p.get("project_path")
            and os.path.normpath(p["project_path"]) == proj_dir]
    own = next((p["verdict_command"] for p in mine
                if isinstance(p.get("verdict_command"), str) and p["verdict_command"].strip()), None)
    if not own:
        return ""
    return ("\n" + UI_LEAD + " (variants to compare, review findings to triage, changed "
            "screenshots to accept) goes on a verdict page, never into a chat question. In this project the command is `"
            + own.strip() + "`: use it; this file describes how it is used. End your "
            "message with the `xdg-open` line it prints.\n")


def plugins_paragraph(proj_dir, profs, own_ui=False):
    """The `instructions` of each plasma plugin a live project of this folder lists (plasma/plugins.py), one paragraph each, `<PLUGIN>`
    written as this checkout's home form plus `/plugins/<name>`. A plugin that has no folder, that plugins.load refuses or that has
    no instructions adds nothing; a project that lists none keeps its block byte for byte. With `own_ui` (the project has its own
    verdict paragraph) a plugin's paragraph that opens with UI_LEAD is left out, since the two name different commands."""
    from plasma import plugins  # here, not at the top: plasma/plugins.py imports lib, as sync_system_doc does
    names = list(dict.fromkeys(n for p in profs.values()
                               if not p.get("frozen") and p.get("project_path") and os.path.normpath(p["project_path"]) == proj_dir
                               and isinstance(p.get("plugins"), list) for n in p["plugins"]))
    out = ""
    for name in names:
        spec, _ = plugins.load(name)
        text = spec["instructions"].strip() if spec else ""
        if own_ui:
            text = "\n\n".join(p for p in text.split("\n\n") if not p.startswith(UI_LEAD))
        if text:
            out += "\n" + plugins.cross(text.replace(plugins.TOKEN, home_form(plugins.folder(name))), lambda n: home_form(plugins.folder(n))) + "\n"
    return out


def profiles_paragraph(proj_dir, profs):
    """The paragraph a project that declares `profiles` gets: how an agent hands a task to another profile. Nothing else loads
    on every session of the project and says that it can, and AGENT-SYSTEM.md is read only when the configuration is touched.
    Only a live project that declares them is eligible (a frozen file sharing the folder is not: plasma writes nothing for it), and
    the paragraph names that project and its folder: Claude Code also loads this file in a project nested inside it, where
    `plasma list @` and `plasma run @NAME` read that project's profiles, so the two commands are said to be run from this folder.
    PLASMA_PROFILE is set by `plasma start @NAME` and `plasma run @NAME` (launch.session_env), so it is said for those two only.
    A project that declares none gets nothing, and its block stays byte for byte what it was."""
    names = sorted(n for n, p in profs.items()
                   if isinstance(p.get("profiles"), dict) and not p.get("frozen") and p.get("project_path")
                   and os.path.normpath(p["project_path"]) == proj_dir)
    if not names:
        return ""
    return ("\n**To hand a task to another profile of this project** (`%s`, in `%s`), run `plasma list @` and `plasma run @PROFILE "
            "\"PROMPT\"` from that folder, never from a project nested inside it, which has its own profiles or none; `run` "
            "prints only that session's final answer. `PLASMA_PROFILE` is this session's profile when plasma started it with "
            "`plasma start @NAME` or `plasma run @NAME`; a session started any other way has no such variable.\n"
            % (names[0], home_form(proj_dir)))


def pointer(proj_dir, profs):
    """POINTER, plus a note when a frozen project lies below proj_dir. Harnesses load a parent
    directory's AGENTS.md in every session below it, so every session of a frozen project reads the dev
    project's ~/dev/AGENTS.md, whose "overwritten on every SessionStart" and AGENT-SYSTEM.md
    pointer are false for a frozen project: plasma writes nothing there (a study of that project,
    section 1.3 point 3; plan step 4)."""
    frozen = sorted(n for n, p in profs.items() if p.get("frozen") and p.get("project_path")
                    and os.path.normpath(p["project_path"]).startswith(proj_dir + os.sep))
    ui = ui_paragraph(proj_dir, profs)
    extra = ui + plugins_paragraph(proj_dir, profs, bool(ui)) + profiles_paragraph(proj_dir, profs)
    base = POINTER[:-len(END)] + extra + END if extra else POINTER
    if not frozen:
        return base
    note = "".join(
        "**Not in `%s`, a frozen project:** plasma writes nothing there, so its files are not "
        "regenerated at SessionStart and a `.claude/AGENT-SYSTEM.md` in it, if any, is a stale "
        "copy. Why, and how to lift it: `_frozen_doc` in `%s/config/projects/%s.claude.json`.\n"
        % (home_form(os.path.normpath(profs[n]["project_path"])), STACK_DOC, n) for n in frozen)
    return base[:-len(END)] + "\n" + note + END


def read_projects():
    """({file name: project} for every project, read once; whether one was left out). One that
    cannot be read or is not a JSON object is named on a '!' line and left out: until attack round
    3 each of this script's three readers json.loaded every file unguarded, so one `{broken`,
    `null` or list project aborted the whole run with a traceback and no project got its doc."""
    if WORLD:
        profs, skipped = WORLD.projects()
    else:
        skipped = []
        profs = lib.projects(skipped)
    for name, reason in skipped:
        print("  ! could not read %s: %s" % (os.path.join(lib.PROJECTS, name), reason))
    return profs, bool(skipped)


def _read(p):
    return open(p, encoding="utf-8", newline="").read() if os.path.exists(p) else None


def _is_link(path):
    """A symlink or, on Windows, an NTFS directory junction (os.path.islink is False for one)."""
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path)


def doc_copy_refused(proj_dir):
    """Why the doc copy is not written, or None. lib.write_text writes the real path, so a `.claude` that is a link or junction,
    or a copy that is a symlink, would write a file outside the project: refused unless the real path stays inside it."""
    claude = os.path.join(proj_dir, ".claude")
    dst = os.path.join(claude, "AGENT-SYSTEM.md")
    for p in (claude, dst):
        if _is_link(p):
            return "SKIP-doc(%s is a link, which plasma does not write through)" % os.path.relpath(p, proj_dir).replace(os.sep, "/")
    try:
        if not sysutil.is_inside(os.path.realpath(dst), os.path.realpath(proj_dir)):
            return "SKIP-doc(.claude resolves outside the project)"
    except ValueError:
        return "SKIP-doc(the path names an alternate data stream)"
    return None


def ensure_doc_copy(proj_dir, changes):
    dst = os.path.join(proj_dir, ".claude", "AGENT-SYSTEM.md")
    refused = doc_copy_refused(proj_dir)
    if refused:
        changes.append((refused, dst))
        return
    want = GEN_BANNER + doc_text(open(CANON, encoding="utf-8").read())
    if lib.holds(dst, want):
        return
    changes.append(("copy", dst))
    if CTX.apply:
        lib.write_text(dst, want)


def ensure_gitignore(proj_dir, changes, entry=DOC_ENTRY):
    """Whether `entry` may be written: git ignores it, or there is no git. Two of the managed
    directories are not checkouts -- ~/dev, which is where the omarchy repair agent runs, and
    a second plain project directory -- and a .gitignore there is a file no git will ever read. A
    .gitignore that is a symlink is not written through, and git does not read one: unless git
    ignores the doc some other way, that is reported, not repaired, and the doc is not copied."""
    if not lib.in_git_repo(proj_dir):
        return True
    gi = os.path.join(proj_dir, ".gitignore")
    ignored, suffix = lib.ensure_ignored(CTX.apply, proj_dir, entry, False)
    owned.claim_ignore_line(CTX.apply, proj_dir, entry, suffix, False, PART, "core")
    if not ignored:
        changes.append(("SKIP-gitignore(a symlink, which git does not read)", gi))
    elif suffix:
        changes.append(("gitignore", gi))
    return ignored


def tracked_link(proj_dir):
    """Why AGENTS.md is not written where git tracks it as a symlink and core.symlinks is false, with the repair, or None. The file
    here is then plain text (or missing), but `git add` keeps the link's mode, so the commit would hold a link whose target is the
    whole document. With core.symlinks true git records the real file, such as the one --migrate has just put in a link's place."""
    agents = os.path.join(proj_dir, "AGENTS.md")
    if os.path.islink(agents) or not lib.in_git_repo(proj_dir) \
            or not (lib._git_out(proj_dir, "ls-files", "-s", "--", "AGENTS.md") or "").startswith("120000 ") \
            or lib._git_out(proj_dir, "config", "--get", "--type=bool", "core.symlinks") != "false":
        return None
    # The text first, while git still has it staged. --cached keeps the file. Without -f git refuses to remove a file with another
    # version staged, and to add one an ignore rule matches.
    return ("git tracks it as a symlink and core.symlinks is false, so a commit would make its text the link's target; to repair it, in its "
            "folder: make sure AGENTS.md holds the document's text (it may be missing, or hold only the old link's target), then run "
            "`git rm --cached -f AGENTS.md` and `git add -f AGENTS.md`")


def agents_md_refused(proj_dir):
    """Why AGENTS.md is not written, or None. lib.write_text writes a symlink's target, so a
    symlinked AGENTS.md (such as an unmigrated AGENTS.md -> CLAUDE.md or a foreign link) or a hard
    link to CLAUDE.md is refused rather than writing through the link or splitting the pair."""
    agents, claude_md = os.path.join(proj_dir, "AGENTS.md"), os.path.join(proj_dir, "CLAUDE.md")
    if os.path.islink(agents):
        return "SKIP-agents-md(a symlink, which plasma does not write through)"
    if os.path.isfile(agents) and os.path.isfile(claude_md) and not os.path.islink(claude_md) \
            and os.path.samefile(agents, claude_md):
        return "SKIP-agents-md(the same file as CLAUDE.md)"
    why = tracked_link(proj_dir)
    return "SKIP-agents-md(%s)" % why if why else None


class MarkerError(ValueError):
    """AGENTS.md holds a BEGIN or END marker that is not one complete ordered pair."""


class MigrateError(ValueError):
    """A project's CLAUDE.md / AGENTS.md state cannot be migrated without clobbering a file."""


def _missing_includes(text):
    lines = {l.strip() for l in text.splitlines()}
    return [inc for inc in INCLUDES if inc not in lines]


def _append_includes(text):
    missing = _missing_includes(text)
    if not missing:
        return text
    sep = "" if text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
    return text + sep + "\n".join(missing) + "\n"


def ensure_pointer(proj_dir, fname, changes, text, initial=None, add_includes=False):
    p = os.path.join(proj_dir, fname)
    cur = initial if initial is not None else _read(p)
    why = marker_error(cur) if cur is not None else None
    if why:
        raise MarkerError("%s: %s" % (fname, why))
    if cur is None:
        # create a minimal file that is just the pointer (plus includes when migrating)
        changes.append(("create", p))
        new = text + "\n"
        if add_includes:
            changes.append(("add-includes", p))
            new = _append_includes(new)
        if CTX.apply:
            lib.write_text(p, new)
        return
    span = block_span(cur)  # the new pair or the old one; either is replaced by the new
    if span:
        pre = cur[: span[0]]
        post = cur[span[1]:]
        new = pre + text + post  # replace the managed block exactly, keep the rest
        changed = False
        if new != cur:
            changes.append(("update-pointer", p))
            changed = True
        if add_includes and _missing_includes(new):
            changes.append(("add-includes", p))
            new = _append_includes(new)
            changed = True
        if not changed:
            return
        if CTX.apply:
            lib.write_text(p, new)
        return
    # append the pointer block at the end, preserving existing content
    changes.append(("append-pointer", p))
    sep = "" if cur.endswith("\n\n") else ("\n" if cur.endswith("\n") else "\n\n")
    new = cur + sep + "\n" + text + "\n"
    if add_includes and _missing_includes(new):
        changes.append(("add-includes", p))
        new = _append_includes(new)
    if CTX.apply:
        lib.write_text(p, new)


def migrate_files(proj_dir, changes):
    """Migrate a managed project's CLAUDE.md -> AGENTS.md and CLAUDE.local.md -> AGENTS.local.md.
    Unlinks an old plasma `AGENTS.md -> CLAUDE.md` symlink cleanly before renaming. Refuses
    (MigrateError) if both real files exist or if a foreign symlink would be clobbered. Returns
    the text AGENTS.md will hold in dry-run (None when AGENTS.md on disk should be read directly)."""
    claude_md = os.path.join(proj_dir, "CLAUDE.md")
    agents_md = os.path.join(proj_dir, "AGENTS.md")
    claude_local = os.path.join(proj_dir, "CLAUDE.local.md")
    agents_local = os.path.join(proj_dir, "AGENTS.local.md")

    why = tracked_link(proj_dir)
    if why:
        raise MigrateError("AGENTS.md: " + why)
    old_agents_link = False
    if os.path.islink(agents_md):
        target = os.readlink(agents_md)
        if target == "CLAUDE.md":
            old_agents_link = True
        else:
            raise MigrateError("AGENTS.md is a symlink to %s; resolve by hand before migrating" % target)
    if os.path.islink(claude_md):
        raise MigrateError("CLAUDE.md is a symlink; resolve by hand before migrating")
    if os.path.lexists(claude_md) and os.path.lexists(agents_md) and not old_agents_link:
        raise MigrateError("both CLAUDE.md and AGENTS.md exist; merge them by hand so AGENTS.md is not clobbered")
    if os.path.islink(claude_local):
        raise MigrateError("CLAUDE.local.md is a symlink; resolve by hand before migrating")
    if os.path.lexists(claude_local) and os.path.lexists(agents_local):
        raise MigrateError("both CLAUDE.local.md and AGENTS.local.md exist; merge them by hand so AGENTS.local.md is not clobbered")

    # The rename of CLAUDE.local.md is only safe when git will ignore AGENTS.local.md afterwards: a symlinked .gitignore is not
    # written through and git does not read it, so refuse before anything is renamed.
    if os.path.lexists(claude_local) and lib.in_git_repo(proj_dir) and os.path.islink(os.path.join(proj_dir, ".gitignore"))             and not lib.git_ignores(proj_dir, LOCAL_FILE):
        raise MigrateError(".gitignore is a symlink, which git does not read and plasma does not write through, so AGENTS.local.md "
                           "would be left un-ignored; make .gitignore a real file before migrating")

    src_check = claude_md if os.path.lexists(claude_md) else (agents_md if os.path.isfile(agents_md) and not old_agents_link else None)
    if src_check is not None:
        why = marker_error(_read(src_check) or "")
        if why:
            raise MarkerError("%s: %s" % (os.path.basename(src_check), why))

    if old_agents_link:
        changes.append(("unlink-agents-symlink", agents_md))
        if CTX.apply:
            lib.unlink(agents_md)
            owned.record(agents_md, [], True, PART)

    initial = None
    if os.path.lexists(claude_md):
        changes.append(("rename-claude-md", agents_md))
        if CTX.apply:
            os.replace(claude_md, agents_md)
            lib.record("wrote", agents_md)
            lib.record("unlink", claude_md)
        else:
            initial = _read(claude_md)

    if os.path.lexists(claude_local):
        changes.append(("rename-claude-local", agents_local))
        if CTX.apply:
            os.replace(claude_local, agents_local)
            lib.record("wrote", agents_local)
            lib.record("unlink", claude_local)

    return initial


def main(argv=None, world=None):
    """Returns the exit code by plasma/sync.py agent_config's rule: 1 exactly when a line printed
    here starts with '!' (a project left out, one that raised), and the other projects still run. It once
    returned None, so every one of those exited 0. A project whose folder is not on this machine is a plain line, not an
    error: one config serves every machine (heal 04, E6)."""
    from plasma import plugins  # here, not at the top: as in plugins_paragraph
    global CTX, MIGRATE, WORLD
    WORLD = world
    if argv is not None:  # a caller that sets CTX and MIGRATE itself (the tests) hands none
        CTX, MIGRATE = lib.context(argv), "--migrate" in argv
    if not os.path.exists(CANON):
        sys.exit("! canonical doc missing: %s" % CANON)
    print("MODE:", "APPLY" if CTX.apply else "DRY-RUN (pass --apply to write)")
    profs, failed = read_projects()
    # Named by file, as --project and the session scope name them, in the order of their paths.
    managed = sorted(((n, p) for n, p in profs.items() if p.get("project_path")),
                     key=lambda kv: os.path.normpath(kv[1]["project_path"]))
    print("managed projects: %d (%d repo-owned)\n"
          % (len(managed), sum(lib.repo_owns_tracked_files(p) for _, p in managed)))
    total = []
    for tag, prof in managed:
        if not CTX.wants(tag):
            continue
        proj_dir = os.path.normpath(prof["project_path"])
        if not os.path.isdir(proj_dir):
            print("  %s: not on this machine -- nothing written" % proj_dir)
            continue
        changes = []
        if prof.get("frozen"):  # nothing written at all
            print("  = %-20s frozen: nothing written" % tag)
            continue
        try:
            if lib.repo_owns_tracked_files(prof):
                # Plasma writes nothing git tracks here: no pointer block in AGENTS.md and no
                # .gitignore line. The doc copy is still written, but only where the repo's own
                # ignore rules already cover it.
                idle = "up to date (repo-owned: AGENTS.md, .gitignore left alone)"
                if not MIGRATE:
                    if lib.git_ignores(proj_dir, DOC_ENTRY):
                        ensure_doc_copy(proj_dir, changes)
                    else:
                        # Not a change and not a refusal to show at every session start: said on the project's own line, with the two fixes.
                        idle = ("up to date (repo-owned; the doc copy is not written: .gitignore does not ignore .claude/AGENT-SYSTEM.md -- "
                                "add that line to it, or set writes_tracked_files true)")
            elif MIGRATE:
                idle = "up to date"
                initial = migrate_files(proj_dir, changes)
                ignore = []
                if ensure_gitignore(proj_dir, ignore, DOC_ENTRY):
                    ensure_doc_copy(proj_dir, changes)
                    ensure_gitignore(proj_dir, ignore, LOCAL_FILE)
                changes += ignore
                ensure_pointer(proj_dir, "AGENTS.md", changes, pointer(proj_dir, profs),
                               initial=initial, add_includes=True)
                agents_path = os.path.join(proj_dir, "AGENTS.md")
                if CTX.apply and not os.path.islink(agents_path) and owned.previous(agents_path, PART)[0]:
                    owned.record(agents_path, [], True, PART)  # a stale claim on what was once a link
            else:
                idle = "up to date"
                # The ignore line first, so the doc never exists un-ignored; reported in the old order.
                ignore = []
                if ensure_gitignore(proj_dir, ignore, DOC_ENTRY):
                    ensure_doc_copy(proj_dir, changes)
                    if os.path.lexists(os.path.join(proj_dir, LOCAL_FILE)):
                        ensure_gitignore(proj_dir, ignore, LOCAL_FILE)
                changes += ignore
                refused = agents_md_refused(proj_dir)
                if refused:
                    changes.append((refused, os.path.join(proj_dir, "AGENTS.md")))
                else:
                    if not (plugins.refused(prof) and block_span(_read(os.path.join(proj_dir, "AGENTS.md")) or "")):  # its paragraph stays, as the rest does
                        ensure_pointer(proj_dir, "AGENTS.md", changes, pointer(proj_dir, profs))
                    agents_path = os.path.join(proj_dir, "AGENTS.md")
                    if CTX.apply and owned.previous(agents_path, PART)[0]:
                        owned.record(agents_path, [], True, PART)
        except (MarkerError, MigrateError) as e:
            suffix = " -- left as it is, fix the markers by hand" if isinstance(e, MarkerError) else ""
            print("  ! %-20s %s%s" % (tag, e, suffix))
            failed = True
            continue
        except Exception as e:
            # Adversarial testing: none of these had a try/except, so a
            # permission error, a mid-write race, or any other exception on ONE project
            # aborted the whole run with a traceback -- projects sorted after the
            # failing one never got touched. One project's filesystem trouble should not
            # block every other project's sync.
            print("  ! %-20s ERROR: %s -- skipped, other projects unaffected" % (tag, e))
            failed = True
            continue
        print("  ~ %-20s %s" % (tag, ", ".join("%s:%s" % (a, os.path.basename(b)) for a, b in changes))
              if changes else "  = %-20s %s" % (tag, idle))
        total += changes
    print("\n%d change(s) %s." % (len(total), "applied" if CTX.apply else "would apply"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
