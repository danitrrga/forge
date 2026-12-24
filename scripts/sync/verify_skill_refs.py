#!/usr/bin/env python3
"""Fail if any project's skills_keep keeps nothing or cannot be read; exit 3 (a WARN) when it names a skill not installed here.

Set subtraction in plasma/skills.py write_settings_local makes a dangling entry a silent no-op, so a
renamed or deleted skill would otherwise sit in the projects forever while the
SessionStart banner kept counting it in "kept-global N". Exit 0 = every name resolves.

A name that is not installed on THIS machine is not a defect of the project: the skill can be installed on another machine of the
user's (omarchy and diagnose-crash live only on the Linux one). It exits DANGLING (3) and prints each project's names as
`! NAME  N dangling: a, b`, which the doctor's row (cli.skill_refs_row) turns into a WARN. Any other problem exits 1, and wins
over a dangling name: exit 1 if a project's skills_keep is [] or its file cannot be read, or no project was read at all.

An EMPTY skills_keep fails too. `[]` is not "keep nothing on purpose", it
is trimming switched on with nothing behind it: every global skill off, no message anywhere.
One project was created that way by the new-project skill and ran its whole life with every
global skill and the entire COMMON layer dark, the only symptom being a command that did
nothing. A project that really wants no trimming drops the key instead.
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
from plasma import lib, skills  # noqa: E402

DANGLING = 3  # the exit code of a run whose only problem is names not installed on this machine: the doctor's WARN


def main(only=None):
    """Every project, or `only` one (`plasma doctor NAME`)."""
    # The generator's own definition of an installed skill: a dot directory (~/.claude/skills/.trash)
    # is not one, so `skills_keep: [".trash"]` passed here while the generator never kept it.
    installed = skills.global_skills()
    dangling = 0
    bad = []  # one line per problem, each with its project: the last line of the output is the doctor's row
    read = names = 0  # projects read, and skill names looked at (a wildcard is not a name)
    # A project lib cannot read is skipped by lib.projects(); it is counted here, so a broken
    # project still exits 1 as the json.load traceback did, now on its own line.
    skipped = []
    for name, prof in lib.projects(skipped).items():
        if only not in (None, name):
            continue
        read += 1
        keep = prof.get("skills_keep")
        if keep is None:
            print("  - %-28s no skills_keep (untrimmed pass-through)" % name)
            continue
        if keep == []:
            bad.append("%s: skills_keep is []" % name)
            print("  ! %-28s skills_keep: [] -- trimming ON, every global skill off" % name)
            continue
        if "*" in keep:
            # Keep-all wildcard (plasma): not a skill name, so it can never dangle.
            print("  = %-28s keep-all wildcard (*), %d installed skills available"
                  % (name, len(installed)))
            continue
        names += len(keep)
        missing = [s for s in keep if s not in installed]
        if missing:
            dangling += len(missing)
            print("  ! %-28s %d dangling: %s" % (name, len(missing), ", ".join(missing)))
        else:
            print("  = %-28s %3d names, all resolve" % (name, len(keep)))
    for fname, why in skipped if only is None else ():
        bad.append("%s could not be read" % fname)
        print("  ! %-28s could not be read: %s" % (fname, why))
    if not read and (only or not skipped):
        bad.append("no project read")
        print("  ! no project read: looked at zero skills_keep lists")
    seen = "looked at %d project(s), %d name(s)" % (read, names)
    verdict = ("%d problem(s): %s" % (len(bad), "; ".join(bad)) if bad else "%d name(s) not installed on this machine" % dangling if dangling
               else "every skills_keep name resolves, none empty")
    print("\n%d installed skills | %s | %s" % (len(installed), seen, verdict))
    return 1 if bad else DANGLING if dangling else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
