#!/usr/bin/env python3
"""core.tags: a repository's tag catalogue, read from its base ref, and the parcel (severity and tags) of a change.

The catalogue is `.github/tags.json` at the ref fwx is given (`git show <ref>:...`, never the working tree), fwx's
data/tags.default.json when the ref has none, and an error naming the field when it is malformed. A parcel's severity is the
highest of: each changed path's highest floor (both names of a rename), the planner's tags, a person's `sev:` label and catalogue
tag labels, `protected_paths` (area:protected) and a non-empty trusted_edits (area:gate). Nothing lowers it, and the gate's own
files are critical whatever the catalogue says.

Seen red before the code existed (lib/fwx/core/tags.py absent; the test stops at the import):
  FAIL: import fwx.core.tags: cannot import name 'tags' from 'fwx.core'
Controls, each a copy of core/tags.py changed in one place, seen red (first FAIL line):
  - classify keeping the last path's floor instead of the highest:
      FAIL: hooks/a.py + README.md: want critical, got: got 'low', want 'critical'
  - the hard-coded gate paths dropped (the catalogue's floor wins):
      FAIL: a catalogue giving .github/workflows/** the floor low: .github/workflows/ci.yml want critical, got: got 'low', want 'critical'
  - load answering from a working-tree .github/tags.json when the ref has none:
      FAIL: base has none: want default, got: got 'working-tree catalogue', want 'default'
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
s = helpers.Suite()
try:
    from fwx.core import tags
except ImportError as e:
    s.ok("import fwx.core.tags", False, str(e))
    s.done()

CAT = {
    "schema": 1, "unmatched": "medium",
    "tags": {
        "area:docs": {"floor": "low", "paths": ["**/*.md"]},
        "area:hooks": {"floor": "critical", "paths": ["hooks/**"]},
        "area:core": {"floor": "high", "paths": ["lib/core.py"]},
        "area:low-ci": {"floor": "low", "paths": [".github/workflows/**"]},
        "surface:ui": {"floor": "medium", "paths": []},
    },
}


def cat():
    return tags.validate(json.loads(json.dumps(CAT)), "test")


def sev(paths, **kw):
    return tags.classify(paths, cat(), **kw)["severity"]


# classify: the highest floor over the paths, in any order
for paths in (["hooks/a.py", "README.md"], ["README.md", "hooks/a.py"]):
    s.eq("%s: want critical, got" % " + ".join(paths), sev(paths), "critical")
s.eq("README.md alone is low", sev(["README.md"]), "low")
s.eq("an unmatched path takes `unmatched`", sev(["src/x.py"]), "medium")
s.eq("docs + unmatched: the unmatched floor wins", sev(["README.md", "src/x.py"]), "medium")
p = tags.classify(["README.md", "lib/core.py"], cat())
s.eq("the parcel's tags are the union of its paths' tags", p["tags"], ["area:core", "area:docs"])
s.ok("the why names the path that set the severity", "lib/core.py" in p["why"], p["why"])
s.eq("line(): `<severity> [<tags>]: <why>`", tags.line(p), "high [area:core, area:docs]: %s" % p["why"])
# both names of a rename: the caller passes both, and a rename out of hooks/ stays critical
s.eq("a rename hooks/x.py -> docs/x.md: want critical", sev(["docs/x.md", "hooks/x.py"]), "critical")
# hard-coded gate paths
for path in (".github/workflows/ci.yml", ".github/tags.json", ".github/scripts/gate.py"):
    s.eq("a catalogue giving .github/workflows/** the floor low: %s want critical, got" % path, sev([path]), "critical")
s.ok("a hard-coded gate path carries area:gate", "area:gate" in tags.classify([".github/workflows/ci.yml"], cat())["tags"])
# what raises, and nothing lowers
s.eq("a planner tag raises", sev(["README.md"], tags=["area:hooks"]), "critical")
s.eq("a planner tag never lowers", sev(["hooks/a.py"], tags=["area:docs"]), "critical")
s.eq("a sev: label raises", sev(["README.md"], labels=["sev:high"]), "high")
s.eq("a sev: label never lowers", sev(["hooks/a.py"], labels=["sev:low"]), "critical")
s.eq("a catalogue tag as a label raises", sev(["README.md"], labels=["area:core"]), "high")
s.eq("an unknown label is ignored", sev(["README.md"], labels=["wontfix", "sev:urgent", "area:nope"]), "low")
p = tags.classify(["src/x.py"], cat(), protected=["src/**"])
s.eq("a protected_paths match adds area:protected, critical", (p["severity"], "area:protected" in p["tags"]), ("critical", True))
s.eq("a protected glob that matches nothing adds nothing", sev(["src/x.py"], protected=["db/**"]), "medium")
p = tags.classify(["README.md"], cat(), trusted=["the recipe .claude/fwx.json"])
s.eq("a non-empty trusted_edits adds area:gate, critical", (p["severity"], "area:gate" in p["tags"]), ("critical", True))
p = tags.classify(["README.md"], cat(), ui=True)
s.eq("a ui task adds surface:ui at its floor", (p["severity"], "surface:ui" in p["tags"]), ("medium", True))
s.ok("a task without ui adds no surface:ui (control)", "surface:ui" not in tags.classify(["README.md"], cat())["tags"])
try:
    tags.classify(["README.md"], cat(), tags=["area:nope"])
    s.ok("a planner tag the catalogue lacks is an error", False)
except tags.TagsError as e:
    s.ok("a planner tag the catalogue lacks is an error naming it", "area:nope" in str(e), str(e))
try:
    tags.classify([], cat())
    s.ok("zero changed paths is an error, never low", False)
except tags.TagsError as e:
    s.ok("zero changed paths is an error, never low", "no changed path" in str(e), str(e))

# validate: a malformed catalogue names the field
BAD = [
    ({"schema": 2}, "schema"),
    ({"unmatched": "urgent"}, "unmatched"),
    ({"tags": {"core": {"floor": "high", "paths": []}}}, "tags.core"),
    ({"tags": {"area:x": {"floor": "huge", "paths": []}}}, "tags.area:x.floor"),
    ({"tags": {"area:x": {"floor": "low", "paths": "a/**"}}}, "tags.area:x.paths"),
    ({"tags": {"area:x": {"floor": "low", "paths": ["a/{b,c}/**"]}}}, "tags.area:x.paths"),
    ({"tags": {"area:x": {"floor": "low", "paths": [], "flor": "x"}}}, "tags.area:x"),
    ({"policy": {}}, "policy"),
]
for change, field in BAD:
    data = json.loads(json.dumps(CAT))
    for k, v in change.items():
        if k == "tags":
            data["tags"].update(v)
        else:
            data[k] = v
    try:
        tags.validate(data, "x.json")
        s.ok("malformed (%s) is refused" % field, False)
    except tags.TagsError as e:
        s.ok("malformed (%s) is refused naming the field" % field, ("x.json: %s" % field) in str(e), str(e))
s.ok("the default catalogue validates", tags.default()[1] == "default")

# load: from the ref, never the working tree
repo = helpers.toy_repo({"README.md": "toy\n"})
helpers.git(repo, "checkout", "-q", "-b", "work")
helpers.write(repo, ".github/tags.json", json.dumps(CAT))
c, source = tags.load(repo, "master")
s.eq("base has none: want default, got", "default" if source == "default" else "working-tree catalogue", "default")
helpers.git(repo, "add", "-A")
helpers.git(repo, "commit", "-q", "-m", "catalogue")
s.eq("the branch's commit is not the base's", tags.load(repo, "master")[1], "default")
c, source = tags.load(repo, "work")
s.eq("the ref's catalogue is read", (source, sorted(c["tags"])), ("work:.github/tags.json", sorted(CAT["tags"])))
helpers.write(repo, ".github/tags.json", "{not json")
s.eq("a broken working tree does not matter", tags.load(repo, "work")[1], "work:.github/tags.json")
helpers.write(repo, ".github/tags.json", json.dumps(dict(CAT, schema=7)))
helpers.git(repo, "commit", "-qam", "broken")
try:
    tags.load(repo, "work")
    s.ok("a malformed catalogue at the ref is an error, never the default", False)
except tags.TagsError as e:
    s.ok("a malformed catalogue at the ref is an error naming the field", "work:.github/tags.json: schema" in str(e), str(e))
try:
    tags.load(repo, "nosuch")
    s.ok("a ref that is no commit is an error", False)
except tags.TagsError as e:
    s.ok("a ref that is no commit is an error naming it", "nosuch" in str(e), str(e))

# changed(): both names of a rename, from base...head
repo = helpers.toy_repo({"hooks/x.py": "x = 1\n" * 20, "docs/README.md": "toy\n"})
helpers.git(repo, "checkout", "-q", "-b", "work")
helpers.git(repo, "mv", "hooks/x.py", "docs/x.md")
helpers.git(repo, "commit", "-qm", "move")
got = tags.changed(repo, "master")
s.eq("changed() gives both names of a rename", sorted(got), ["docs/x.md", "hooks/x.py"])
s.eq("so a rename out of hooks/ is critical by the default", tags.classify(got, tags.default()[0])["severity"], "critical")

# a nested repository of a workspace reads its own catalogue, not the workspace's
outer = helpers.toy_repo({".github/tags.json": json.dumps(CAT)})
inner = os.path.join(outer, "sub")
os.makedirs(inner)
helpers.git(inner, "init", "-q", "-b", "master")
helpers.write(inner, "README.md", "inner\n")
helpers.git(inner, "add", "-A")
helpers.git(inner, "commit", "-qm", "inner")
s.eq("a nested repo with no catalogue reads the default, not the workspace's", tags.load(inner, "master")[1], "default")
own = {"schema": 1, "unmatched": "low", "tags": {"area:db": {"floor": "high", "paths": ["db/**"]}}}
helpers.write(inner, ".github/tags.json", json.dumps(own))
helpers.git(inner, "add", "-A")
helpers.git(inner, "commit", "-qm", "own")
c, source = tags.load(inner, "master")
s.eq("a nested repo reads its own catalogue", (source, sorted(c["tags"])), ("master:.github/tags.json", ["area:db"]))

# fix round (Sonnet review of PR 365): under-classification by the default catalogue and by a custom one. Red on 13b669e (the
# nocase block cut off, since `nocase` was an unknown field there), 26 FAIL lines, among them:
#   FAIL: default: requirements.txt is not low: low
#   FAIL: default: CLAUDE.md steers agents, at least medium: low
#   FAIL: default: .mcp.json is critical: got 'medium', want 'critical'
#   FAIL: default: .ENV is critical: got 'medium', want 'critical'
#   FAIL: a custom catalogue cannot set area:hooks to low (hooks/a.py): got 'low', want 'critical'
#   FAIL: a custom catalogue without fwx.json in any tag: .claude/fwx.json is still critical: got 'medium', want 'critical'
# and with it: TagsError: nocase: tags.area:secrets: unknown field 'nocase' (known: floor, paths, description)
D = tags.default()[0]
for path in ("requirements.txt", "CMakeLists.txt", "src/notes.txt"):
    s.ok("default: %s is not low" % path, tags.classify([path], D)["severity"] != "low", tags.classify([path], D)["severity"])
for path in ("CLAUDE.md", "sub/CLAUDE.local.md", "AGENTS.md", "AGENTS.local.md", "skills/x/SKILL.md", ".claude/agents/a.md",
             ".claude/commands/c.md", ".claude/skills/s/notes.md"):
    got = tags.classify([path], D)["severity"]
    s.ok("default: %s steers agents, at least medium" % path, tags.rank(got) >= tags.rank("medium"), got)
for path in ("README.md", "docs/guide.md", "LICENSE", "NOTICE", "CHANGELOG.md", "logo.png"):
    s.eq("default: %s is prose, low" % path, tags.classify([path], D)["severity"], "low")
for path in (".claude/settings.local.json", ".claude/hooks/pre.sh", ".mcp.json", ".pre-commit-config.yaml", ".githooks/pre-commit",
             "githooks/pre-push", "certs/server.pem", "deploy/id.key", ".ENV", "app/.Env.local", "certs/SERVER.PEM"):
    s.eq("default: %s is critical" % path, tags.classify([path], D)["severity"], "critical")
custom = tags.validate({"schema": 1, "unmatched": "low", "tags": {
    "area:hooks": {"floor": "low", "paths": ["hooks/**"]}, "area:secrets": {"floor": "low", "paths": ["**/.env"]},
    "area:gate": {"floor": "low", "paths": [".claude/fwx.json"]}}}, "custom")
for path, why in (("hooks/a.py", "area:hooks"), (".env", "area:secrets"), (".claude/fwx.json", "area:gate")):
    s.eq("a custom catalogue cannot set %s to low (%s)" % (why, path), tags.classify([path], custom)["severity"], "critical")
s.eq("a custom catalogue without fwx.json in any tag: .claude/fwx.json is still critical",
     tags.classify([".claude/fwx.json"], cat())["severity"], "critical")
nocase = tags.validate({"schema": 1, "unmatched": "low", "tags": {
    "area:secrets": {"floor": "critical", "paths": ["**/.env"], "nocase": True},
    "area:docs": {"floor": "low", "paths": ["**/*.md"]}}}, "nocase")
s.eq("a nocase tag matches .ENV", tags.classify([".ENV"], nocase)["severity"], "critical")
s.eq("a tag without nocase stays case-sensitive (control)", tags.classify(["README.MD"], nocase)["severity"], "low")
try:
    tags.validate({"schema": 1, "unmatched": "low", "tags": {"area:x": {"floor": "low", "paths": [], "nocase": "yes"}}}, "x.json")
    s.ok("nocase must be true or false", False)
except tags.TagsError as e:
    s.ok("nocase must be true or false, naming the field", "x.json: tags.area:x.nocase" in str(e), str(e))

s.done()
