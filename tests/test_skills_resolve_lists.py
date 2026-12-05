#!/usr/bin/env python3
"""skills.resolve_lists: the layering of a project's lists (extras, common, common plugins, design), pinned.

A refactor has no behaviour to see red: this test was written for the moved code and passes on it. The byte-identity of
`forge sync` and of sync_skill_keep.py's dry-run against master (tests/test_sync_fixture.py --dump / --compare) is the proof
that the layering did not change; this test pins it in one place. Its negative control is the last check: a table the
layers must change, which would pass unchanged if resolve_lists returned its input."""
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
    "extras": {"ex.claude.json": ["@web", "own"], "excl.claude.json": ["own"]},
    "common_skills": ["c1", "c2"],
    "common_plugins": ["p1"],
    "common_permissions": {"allow": ["Bash(a)", "Bash(b)"]},
    "common_env": {"K": "~/x", "OFF": "v"},
    "common_opt_out": {"opt.claude.json": ["c2", "p1", "OFF"]},
    "common_exclude": ["excl.claude.json"],
    "design_permissions": {"allow": ["Read(d)"], "additionalDirectories": ["/d"]},
}
HOME_X = os.path.expanduser("~/x")


def run(fn, prof, table=TABLE, **kw):
    before = copy.deepcopy(prof)
    out, notes = skills.resolve_lists(prof, table, fn, **kw)
    want("%s: the input is not changed" % fn, prof, before)
    return out, notes


# a trimmed project: the common skills and permissions are unioned after its own, and env is expanded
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
want("opt-out notes", notes[:2], ["skills_keep -['c2'] (COMMON_OPT_OUT)", "skills +['c1']"])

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

# the design set brings its file access, after the other layers have written skills_keep
out, notes = run("d.claude.json", {"skills_keep": ["design-taste"]})
want("design allow", out["permissions"]["allow"], ["Bash(a)", "Bash(b)", "Read(d)"])
want("design dirs", out["permissions"]["additionalDirectories"], ["/d"])
want("design notes", notes[-2:], ["design perms +1", "design dirs +['/d']"])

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

# negative control: an input the layers must change is seen to change
out, _ = run("t.claude.json", {"skills_keep": ["mine"]})
want("control: the layers change the list", out["skills_keep"] != ["mine"], True)

for f in failures:
    print("FAIL:", f)
print("%d failure(s)" % len(failures) if failures else "ok")
sys.exit(1 if failures else 0)
