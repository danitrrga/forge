#!/usr/bin/env python3
"""Resync the cross-project capability baseline: which GLOBAL skills every project keeps,
plus the shared permission allowlist and env every project needs to use them.

WHY THIS EXISTS
  sync_agent_config.py full-replaces each project's settings.local.json `skillOverrides`
  every SessionStart (incl. /clear, resume, compact): "all global skills off EXCEPT
  project-local skills + this project's skills_keep". So a skill absent from skills_keep
  gets disabled on the next /clear -- the flapping that once switched a whole stack off in one project.

  The fix is declarative: list the skills a project must keep in its skills_keep, and this script
  keeps those lists complete (the COMMON layer) and names on a WARN line each name no skill installed here answers to (never
  pruned: config/ is shared, and another machine may have it).

  Project-LOCAL skills (.claude/skills/<name>/) are auto-kept by sync_agent_config.py and
  must NOT be listed here. Only GLOBAL skills (~/.claude/skills) need an entry.

THE LAYERS (the tables named below are config/forge.json skill_keep, see docs/portable-design.md (in the data history))
  1. EXTRAS           -- per-project skills_keep, a full replace for the projects listed in it (a project
                         with no row keeps the names it holds).
  2. COMMON_*         -- the capability baseline that belongs in EVERY project:
                         COMMON_SKILLS / COMMON_PERMISSIONS / COMMON_ENV, UNION-merged
                         into every project except COMMON_EXCLUDE. Union (not replace) so
                         hand-curated projects (a study-skill set, an ssh permission set)
                         survive untouched.
  Before this existed there was no way to say "this global skill goes everywhere" -- a new
  cross-cutting skill had to be pasted into 13 projects by hand.

USAGE
  python scripts/sync/sync_skill_keep.py            # dry-run (prints diffs)
  python scripts/sync/sync_skill_keep.py --apply     # write projects
  python scripts/sync/sync_skill_keep.py --check     # the dry-run, exit 1 when a project would change
                                                     # (forge doctor's "skill keep" row); never writes
  # then: python scripts/sync/sync_agent_config.py --apply   (propagate to settings.local.json)
"""
import os, sys
# Run as `python <this file>` the script's own folder is first on sys.path, so a stdlib-named file beside it would run in place of the stdlib's.
# `forge` is loaded by path from ROOT: neither ROOT nor a `forge` elsewhere on sys.path is ever imported.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
if __name__ == "__main__":
    sys.path[:] = [p for p in sys.path if not (p and os.path.realpath(p) == os.path.dirname(os.path.realpath(__file__)))]
if "forge" not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("forge", os.path.join(ROOT, "forge", "__init__.py"), submodule_search_locations=[os.path.join(ROOT, "forge")])
    sys.modules["forge"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["forge"])

HOME = os.path.expanduser("~")
GLOBAL_SKILLS = os.path.join(HOME, ".claude", "skills")
from forge import lib, skills  # noqa: E402
PROF = os.path.join(lib.STACK, "config", "projects")
CHECK = "--check" in sys.argv
if CHECK and "--apply" in sys.argv:
    sys.exit("! --check never writes: drop --apply (or drop --check to write)")
APPLY = lib.apply_allowed("--apply" in sys.argv)  # a worktree or a copy of forge writes nothing

# The tables are data, in config/forge.json's skill_keep (in the data history: docs/portable-design.md section 4); the
# WHY of each is the `_doc` key beside it there. Order is output (the unions append in list order),
# so nothing here sorts. `~` in a common_env value is written as it is (lib.resolved reads it as this HOME's), and `@group` in an extras row is
# the skills of that folder of skills/, in place. A missing key is an empty table, which is a stranger's forge.
SKILL_KEEP = lib.settings().get("skill_keep") or {}


def expand_extras(rows, table):
    """skills.expand_extras, an unknown `@group` exits 1."""
    try:
        return skills.expand_extras(rows, table)
    except ValueError as e:
        sys.exit("! %s" % e)


EXTRAS = expand_extras(SKILL_KEEP.get("extras") or {}, skills.groups(os.path.join(lib.STACK, "skills")))
COMMON_SKILLS = SKILL_KEEP.get("common_skills") or []
COMMON_PERMISSIONS = SKILL_KEEP.get("common_permissions") or {"allow": []}
COMMON_ENV = SKILL_KEEP.get("common_env") or {}
COMMON_PLUGINS = SKILL_KEEP.get("common_plugins") or []
COMMON_OPT_OUT = {fn: set(names) for fn, names in (SKILL_KEEP.get("common_opt_out") or {}).items()}
COMMON_EXCLUDE = set(SKILL_KEEP.get("common_exclude") or [])
# The layers themselves (extras, common, common plugins) are skills.resolve_lists, which this script and
# forge.profiles.resolve both call.


def installed_skills():
    """Every skill name a project could actually keep: the skills under ~/.claude/skills (a folder with a
    SKILL.md, skills.skill_dirs: the same rule as `forge config`'s configure.installed_skills).
    forge skills reach there as symlinks (relink_skills.py), standalone ones like
    omarchy lives there directly -- so this is the real universe, not `skills/`."""
    return set(skills.skill_dirs(GLOBAL_SKILLS))  # a stranger who has installed no skill yet: empty


def declared_names():
    """Every skill name config/forge.json declares: COMMON_SKILLS and the EXTRAS rows (their @groups expanded)."""
    names = set(COMMON_SKILLS)
    for row in EXTRAS.values():
        names.update(row)
    return names


def check_declared(installed):
    """Name a skill this script would write that is not installed here, and fail loudly on an opt-out that cannot mean anything.

    Set subtraction in sync_agent_config.py makes a dangling `skills_keep` entry a silent
    no-op, so a renamed or deleted skill used to sit in the projects forever while the
    SessionStart banner still counted it in "kept-global N". A declared name (COMMON_SKILLS, an EXTRAS row, a set) that is not in
    ~/.claude/skills is a WARN line, not an exit: config/ is shared by every machine, and a skill one machine lacks (installed on
    another one only) is not a typo there. A deleted or renamed skill is taken out of the tables by hand."""
    missing = []
    for name in COMMON_SKILLS:
        if name not in installed:
            missing.append("COMMON_SKILLS -> %s" % name)
    for fn, names in EXTRAS.items():
        for name in names:
            if name not in installed:
                missing.append("EXTRAS[%s] -> %s" % (fn, name))
    if missing:
        print("WARN declared skill(s) not installed in %s (kept in the projects: installed on another machine, or deleted -- then "
              "take it out of config/forge.json by hand):\n    %s" % (GLOBAL_SKILLS, "\n    ".join(missing)))
    bad = []
    # An opt-out naming something the COMMON layer does not carry is a typo that opts out of
    # nothing, and the name it meant keeps coming back.
    for fn, names in COMMON_OPT_OUT.items():
        for name in sorted(names):
            if name not in COMMON_SKILLS and name not in COMMON_PLUGINS and name not in COMMON_ENV:
                bad.append("COMMON_OPT_OUT[%s] -> %s is in none of COMMON_SKILLS, COMMON_PLUGINS, COMMON_ENV"
                           % (fn, name))
        if not os.path.exists(os.path.join(PROF, fn)):
            bad.append("COMMON_OPT_OUT[%s] -> no such project" % fn)
    if bad:
        sys.exit("! skill_keep.common_opt_out in config/forge.json opts out of nothing:\n    %s" % "\n    ".join(bad))


def dangling(d, installed):
    """The skills_keep entries of one project with no skill installed here, sorted. Never pruned: config/ is shared by every machine,
    and this one cannot tell a skill installed on another machine only from a deleted one, so pruning here would undo the other
    machine's file. They are named on a WARN line; a deleted skill is taken out of the project by hand."""
    return sorted({s for s in d.get("skills_keep") or [] if s != "*" and s not in installed})  # "*" = keep-all wildcard, not a name


def audit_trim(projects):
    """A state that looks like configuration and is really an accident.

    EMPTY skills_keep: trimming is ON and nothing is kept, so every global skill is off. That
    is what one project shipped with from the day the new-project skill created it -- every
    global skill and the whole COMMON layer dark for its entire life, surfacing only as "that command
    does nothing". Nobody has ever wanted this state on purpose."""
    notes = []
    for fn, d in projects.items():
        sk = d.get("skills_keep")
        if sk is None:
            continue
        if sk == []:
            notes.append("! %s has skills_keep: [] -- trimming ON, every global skill off. "
                         "Add it to EXTRAS (or delete the key to stop trimming)." % fn)
            continue
    return notes


def main():
    installed = installed_skills()
    check_declared(installed)
    declared = declared_names()  # named on check_declared's WARN line already
    print("MODE:", "APPLY" if APPLY else "DRY-RUN (pass --apply to write)")
    print("COMMON: %d skills, %d perms, %d env, %d plugins | excluded: %d\n"
          % (len(COMMON_SKILLS), len(COMMON_PERMISSIONS["allow"]),
             len(COMMON_ENV), len(COMMON_PLUGINS), len(COMMON_EXCLUDE)))

    for fn in EXTRAS:
        if not os.path.exists(os.path.join(PROF, fn)):
            print("  ! %s listed in EXTRAS but missing on disk" % fn)

    changed = 0
    seen = {}
    # The files lib.projects() reads (config/projects/*.claude.json), read the way it reads them:
    # one that cannot be read, is not an object or has a field of the wrong type is named and
    # skipped, the rest still run, and the exit is 1 at the end (a '!' line means exit 1).
    skipped = []
    # raw: the files as written. What is written back keeps `~` and `<ROOT>`, never this machine's paths (lib.resolved).
    profs = {name + ".claude.json": d for name, d in lib.projects(skipped, raw=True).items()}
    for fn, why in sorted(skipped):
        print("! %s unreadable: %s -- skipped" % (fn, why))
    for fn in sorted(profs):
        p = os.path.join(PROF, fn)
        d = profs[fn]
        notes = []

        # Layers 1-3 (extras, the common baseline, common plugins): one resolver. A project with a
        # shared file is resolved with the fields that file sets (they have one home, there), and only the others are written back.
        shared, _ = lib.shared_fields(d) if "shared" in d else (None, None)
        shared = shared or {}
        d, layer_notes = skills.resolve_lists({**d, **shared}, SKILL_KEEP, fn)
        d = {k: v for k, v in d.items() if k not in shared}
        # A key the shared file sets is the team's, whole: the layers cannot be written into it, so a note about it would never go
        # away. Only a change to what the project file itself holds is a change.
        if shared and d == profs[fn]:
            layer_notes = []
        notes += layer_notes

        seen[fn] = d
        missing = [n for n in dangling(d, installed) if n not in declared]
        if missing:
            print("  WARN %s keeps skill(s) not installed here, kept (installed on another machine, or deleted -- then take it out "
                  "by hand): %s" % (fn, ", ".join(missing)))
        if not notes:
            print("  = %-38s no change" % fn); continue
        changed += 1
        print("  ~ %-38s %s" % (fn, "; ".join(notes)))
        if APPLY:  # LF on every system (lib.write_text writes the text as given): the file is shared by every machine
            lib.write_text(p, lib.dumps(d) + "\n", mode="keep")

    audit = audit_trim(seen)
    if audit:
        print()
        for line in audit:
            print(line)

    print("\n%d project(s) %s." % (changed, "updated" if APPLY else "would change"))
    if CHECK:
        return 1 if changed or skipped else 0
    if changed and not APPLY:
        print("Re-run with --apply, then: python scripts/sync/sync_agent_config.py --apply")
    return 1 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
