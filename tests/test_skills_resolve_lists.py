#!/usr/bin/env python3
"""skills.resolve_lists: the layering of a project's lists (extras, common, common plugins, design), pinned.

A refactor has no behaviour to see red, so the cases below were written for the moved code and each was checked against a
mutant of it (the commit message lists them, with the failure line each gave). That the layering did not change is
shown by a differential run of the old script's functions against resolve_lists over 154 inputs and the real config
(the review of the PR), by scripts/sync/test_sync_skill_keep.py (the script end to end, in a toy world) and by
tests/test_profiles.py (profiles.resolve). tests/test_sync_fixture.py does not prove it: it never calls the resolver."""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forge import skills  # noqa: E402

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


TABLE = {
    "sets": {"web": ["w1", "w2"]},
    "extras": {"ex.claude.json": ["@web", "own"], "excl.claude.json": ["own"], "optx.claude.json": ["own"],
               "dx.claude.json": ["design-taste"]},
    "common_skills": ["c1", "c2"],
    "common_plugins": ["p1"],
    "common_permissions": {"allow": ["Bash(a)", "Bash(b)"]},
    "common_env": {"K": "~/x", "OFF": "v"},
    "common_opt_out": {"opt.claude.json": ["c2", "p1", "OFF"], "optx.claude.json": ["c2", "OFF"]},
    "common_exclude": ["excl.claude.json"],
    "design_permissions": {"allow": ["Read(d)"], "additionalDirectories": ["/d"]},
}
# A common_env value is written as config/forge.json has it (heal 04, E2): `~` stays, lib.resolved reads it as this HOME's.
# Red on 2bce86c: "FAIL: trimmed env = {'K': '<HOME>/x', 'OFF': 'v'}, want {'K': '~/x', 'OFF': 'v'}" (and the same for opt-out env).
HOME_X = "~/x"


def run(fn, prof, table=TABLE, **kw):
    before = copy.deepcopy(prof)
    out, notes = skills.resolve_lists(prof, table, fn, **kw)
    want("%s: the input is not changed" % fn, prof, before)
    return out, notes


# a trimmed project: the common skills and permissions are unioned after its own, and env is added as written
out, notes = run("t.claude.json", {"skills_keep": ["mine"], "plugins_keep": ["q"]})
want("trimmed skills", out["skills_keep"], ["mine", "c1", "c2"])
want("trimmed plugins", out["plugins_keep"], ["q", "p1"])
want("trimmed perms", out["permissions"], {"allow": ["Bash(a)", "Bash(b)"]})
want("trimmed env", out["env"], {"K": HOME_X, "OFF": "v"})
want("trimmed notes", notes, ["skills +['c1', 'c2']", "perms +2", "env K", "env OFF", "plugins +['p1']"])

# a project that keeps every skill gets no name unioned into skills_keep
out, _ = run("star.claude.json", {"skills_keep": ["*"]})
want("star skills", out["skills_keep"], ["*"])

# plugins_keep without skills_keep: the common skills become its list
out, notes = run("np.claude.json", {"plugins_keep": ["q"]})
want("no skills_keep", out["skills_keep"], ["c1", "c2"])
want("no skills_keep note", notes[0], "skills_keep = ['c1', 'c2'] (plugins_keep without skills_keep)")

# an opt-out is authoritative: removed from the project and not added
out, notes = run("opt.claude.json", {"skills_keep": ["mine", "c2"], "plugins_keep": ["p1"], "env": {"OFF": "old", "Z": "1"}})
want("opt-out skills", out["skills_keep"], ["mine", "c1"])
want("opt-out plugins", out["plugins_keep"], [])
want("opt-out env", out["env"], {"Z": "1", "K": HOME_X})
want("opt-out notes", notes, ["skills_keep -['c2'] (COMMON_OPT_OUT)", "skills +['c1']", "perms +2", "env K",
                              "env -OFF (COMMON_OPT_OUT)", "plugins_keep -['p1'] (COMMON_OPT_OUT)"])

# extras: a full replace in sorted order, a @SET expanded, the common skills folded in; a project in common_exclude gets
# neither the common skills nor the common permissions and env, but still the common plugins
out, notes = run("ex.claude.json", {"skills_keep": ["old"], "plugins_keep": []})
want("extras skills", out["skills_keep"], ["own", "w1", "w2", "c1", "c2"])
want("extras note", notes[0], "extras +['c1', 'c2', 'own', 'w1', 'w2'] -['old']")
out, notes = run("excl.claude.json", {"skills_keep": ["old"], "plugins_keep": []})
want("excluded skills", out["skills_keep"], ["own"])
want("excluded plugins (no exclude layer)", out["plugins_keep"], ["p1"])
want("excluded perms/env", ("permissions" in out, "env" in out), (False, False))

# extras=False (a profile of a project): the project's extras row is left out
out, _ = run("ex.claude.json", {"skills_keep": ["old"]}, extras=False)
want("no extras", out["skills_keep"], ["old", "c1", "c2"])

# the design set brings its file access, after the other layers have written skills_keep: here the extras row, not the
# file, puts design-taste in the list
out, notes = run("dx.claude.json", {"skills_keep": ["old"]})
want("design (from extras) allow", out["permissions"]["allow"], ["Bash(a)", "Bash(b)", "Read(d)"])
want("design (from extras) dirs", out["permissions"]["additionalDirectories"], ["/d"])
want("design (from extras) notes", notes[-2:], ["design perms +1", "design dirs +['/d']"])
out, notes = run("d.claude.json", {"skills_keep": ["design-taste"]})
want("design allow", out["permissions"]["allow"], ["Bash(a)", "Bash(b)", "Read(d)"])
want("design dirs", out["permissions"]["additionalDirectories"], ["/d"])
want("design notes", notes[-2:], ["design perms +1", "design dirs +['/d']"])

# extras only reorders: the file already holds the names, in its own order, so nothing is rewritten and the order stays
held = ["w2", "own", "c2", "w1", "c1"]
out, notes = run("ex.claude.json", {"skills_keep": list(held)})
want("extras order kept", out["skills_keep"], held)
want("extras no-op note", [n for n in notes if n.startswith("extras")], [])

# the opt-out holds in the extras fold-in too: the file is already what the row and the common skills (less c2) give
out, notes = run("optx.claude.json", {"skills_keep": ["own", "c1"]})
want("extras opt-out skills", out["skills_keep"], ["own", "c1"])
want("extras opt-out notes", notes, ["perms +2", "env K"])

# no trimming, no skills_keep: a project with neither list gets neither, and plugins_keep: [] is no plugin trimming either
out, _ = run("u.claude.json", {})
want("untrimmed: no skills_keep", "skills_keep" in out, False)
want("untrimmed: no plugins_keep", "plugins_keep" in out, False)
out, _ = run("e.claude.json", {"plugins_keep": []})
want("empty plugins_keep: no skills_keep", "skills_keep" in out, False)

# a missing table is an empty table
out, notes = run("bare.claude.json", {"skills_keep": ["a"]}, table={})
want("empty table", (out, notes), ({"skills_keep": ["a"]}, []))

# @SET: expansion, and an unknown set is an error that names the row
want("expand", skills.expand_extras({"f": ["@web", "x"]}, {"web": ["w1"]}), {"f": ["w1", "x"]})
try:
    skills.expand_extras({"f": ["@nope"]}, {})
    failures.append("an unknown @SET did not raise")
except ValueError as e:
    want("unknown set message", str(e), "config/forge.json skill_keep.extras[f] names @nope, which is not in skill_keep.sets")

# a skill_keep of None (config/forge.json without the table) is an empty table
try:
    want("skill_keep None", skills.resolve_lists({"skills_keep": ["a"]}, None, "x.claude.json"), ({"skills_keep": ["a"]}, []))
except Exception as e:  # noqa: BLE001
    failures.append("skill_keep None raised %s: %s" % (type(e).__name__, e))

for f in failures:
    print("FAIL:", f)
print("%d failure(s)" % len(failures) if failures else "ok")
sys.exit(1 if failures else 0)
