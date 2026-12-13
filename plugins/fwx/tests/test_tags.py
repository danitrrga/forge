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

# owner_merges: the severity from which the owner merges; one of the four, critical when absent.
# Red before: FAIL a catalogue with owner_merges medium did not load: owner_merges: unknown field (known: schema, about, unmatched, tags)
for sv in tags.SEVERITIES:
    try:
        got = tags.owner_merges(tags.validate(dict(json.loads(json.dumps(CAT)), owner_merges=sv), "x.json"))
        s.eq("owner_merges %s is read back: got" % sv, got, sv)
    except (tags.TagsError, AttributeError) as e:
        s.ok("a catalogue with owner_merges %s did not load" % sv, False, str(e))
try:
    s.eq("owner_merges absent: want critical, got", tags.owner_merges(cat()), "critical")
except AttributeError as e:
    s.ok("owner_merges absent is critical", False, str(e))
for bad_value in ("urgent", None, 3, ["high"]):
    try:
        tags.validate(dict(json.loads(json.dumps(CAT)), owner_merges=bad_value), "x.json")
        s.ok("owner_merges %r is refused" % (bad_value,), False)
    except tags.TagsError as e:
        s.ok("owner_merges %r is refused naming the field" % (bad_value,), "x.json: owner_merges:" in str(e) and "not one of" in str(e), str(e))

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
any_case = tags.validate({"schema": 1, "unmatched": "low", "tags": {
    "area:secrets": {"floor": "critical", "paths": ["**/.env"]}, "area:docs": {"floor": "low", "paths": ["**/*.md"]}}}, "any-case")
s.eq("every catalogue glob ignores case: **/.env matches .ENV", tags.classify([".ENV"], any_case)["severity"], "critical")
s.eq("a protected glob ignores case", tags.classify(["SRC/x.py"], any_case, protected=["src/**"])["severity"], "critical")

# round 2 (Gemini 4 Neon's security pass on 8764441): every catalogue match ignores case, and the hook, secret, gate and
# agent-config paths of the default match at any depth; the .codex paths are classed. Each listed input and its class. Red there:
#   FAIL: every catalogue glob ignores case: **/.env matches .ENV: got 'low', want 'critical'
#   FAIL: default class of claude.md: want medium with area:agent-config: got ('low', ['area:docs'])
#   FAIL: default class of .GITHUB/workflows/ci.yml: want critical with area:gate: got ('medium', [])
#   FAIL: default class of sub/.mcp.json: want critical with area:hooks: got ('medium', [])
CLASS = [
    ("CLAUDE.md", "medium", "area:agent-config"), ("claude.md", "medium", "area:agent-config"),
    ("agents.md", "medium", "area:agent-config"), ("AGENTS.md", "medium", "area:agent-config"),
    ("skills/x/skill.md", "medium", "area:agent-config"), ("skills/x/SKILL.md", "medium", "area:agent-config"),
    (".Claude/agents/evil.md", "medium", "area:agent-config"), ("pkg/.claude/agents/a.md", "medium", "area:agent-config"),
    (".codex/instructions.md", "medium", "area:agent-config"), (".codex/AGENTS.md", "medium", "area:agent-config"),
    (".CLAUDE/fwx.json", "critical", "area:gate"), (".claude/fwx.json", "critical", "area:gate"),
    (".GITHUB/workflows/ci.yml", "critical", "area:gate"), (".github/workflows/ci.yml", "critical", "area:gate"),
    ("sub/.github/workflows/ci.yml", "critical", "area:gate"),
    (".mcp.json", "critical", "area:hooks"), ("sub/.mcp.json", "critical", "area:hooks"), (".MCP.json", "critical", "area:hooks"),
    (".claude/settings.json", "critical", "area:hooks"), ("sub/.claude/settings.json", "critical", "area:hooks"),
    ("sub/.claude/settings.local.json", "critical", "area:hooks"), ("sub/.claude/hooks/x.sh", "critical", "area:hooks"),
    (".codex/hooks.json", "critical", "area:hooks"), (".codex/config.toml", "critical", "area:hooks"),
    ("sub/.codex/config.toml", "critical", "area:hooks"), ("sub/.pre-commit-config.yaml", "critical", "area:hooks"),
    ("sub/.husky/pre-commit", "critical", "area:hooks"), ("sub/.githooks/pre-push", "critical", "area:hooks"), ("src/hooks/useThing.ts", "medium", None),
    (".ENV", "critical", "area:secrets"), ("app/.env.local", "critical", "area:secrets"), ("CERT.PEM", "critical", "area:secrets"),
    ("deploy/ID.KEY", "critical", "area:secrets"),
    ("README.md", "low", "area:docs"), ("readme.MD", "low", "area:docs"), ("LICENSE", "low", "area:docs"),
    ("requirements.txt", "medium", None), ("src/app.py", "medium", None),
]
for path, want, tag in CLASS:
    p = tags.classify([path], D)
    s.ok("default class of %s: want %s%s" % (path, want, " with " + tag if tag else ""),
         p["severity"] == want and (tag is None or tag in p["tags"]), "got %r" % ((p["severity"], p["tags"]),))
custom = tags.validate({"schema": 1, "unmatched": "low", "tags": {}}, "empty")
for path in (".CLAUDE/fwx.json", ".GITHUB/workflows/ci.yml", ".github/TAGS.json", "sub/.github/scripts/gate.py"):
    s.eq("an empty catalogue: the gate path %s is critical" % path, tags.classify([path], custom)["severity"], "critical")

# round 3: schema true is not 1, and composite actions are gate files. Red on e85eef3:
#   FAIL: schema true is refused naming schema   (validate accepted it)
#   FAIL: an empty catalogue: the gate path .github/actions/setup/action.yml is critical: got 'low', want 'critical'
try:
    tags.validate(dict(CAT, schema=True), "x.json")
    s.ok("schema true is refused naming schema", False)
except tags.TagsError as e:
    s.ok("schema true is refused naming schema", "x.json: schema" in str(e), str(e))
for path in (".github/actions/setup/action.yml", "sub/.GITHUB/actions/x/action.yaml"):
    s.eq("an empty catalogue: the gate path %s is critical" % path, tags.classify([path], custom)["severity"], "critical")

# a phase tag (`phase:v2-14`, `phase:to-place`) is a recognised namespace with no paths and no floor: it is carried and listed, and
# never changes the severity. Red before core/tags.py knew it:
#   FAIL: planner tag phase:v2-14 on README.md: no TagsError   (TagsError: planner tag phase:v2-14 is not in the catalogue)
#   FAIL: labelled phase:v2-14 is listed in the parcel's tags: got ['area:docs'], want [..., 'phase:v2-14']
for good in ("phase:v2-14", "phase:v1.9-03", "phase:v2-3.1", "phase:to-place"):
    s.ok("%s is a phase tag" % good, tags.is_phase(good))
for bad in ("phase:", "phase:v2", "phase:v2-", "phase:2-14", "phase:v2-14-x", "phase:to-place2", "Phase:v2-14", "area:v2-14", "v2-14"):
    s.ok("%s is not a phase tag" % bad, not tags.is_phase(bad))
for how in ("labels",):
    p = tags.classify(["README.md"], cat(), **{how: ["phase:v2-14"]})
    s.eq("%s phase:v2-14 on README.md: severity stays low" % how, p["severity"], "low")
    s.ok("%s phase:v2-14 is listed in the parcel's tags" % how, "phase:v2-14" in p["tags"], str(p))
    p = tags.classify(["hooks/a.py"], cat(), **{how: ["phase:to-place"]})
    s.eq("%s phase:to-place on hooks/a.py: severity stays critical" % how, p["severity"], "critical")
s.eq("a phase label raises nothing: the why is the path's", tags.classify(["README.md"], cat(), labels=["phase:v2-14"])["why"],
     "README.md is area:docs")
# review fix (PR 400): a plan cannot carry a phase tag (plan lint and `fwx tags label` refuse it; a plan's phase is its folder), so the
# planner-tag branch is gone. Red before: FAIL: planner tag phase:v2-14 is refused: no TagsError
for bad in ("phase:v2-14", "phase:oops"):
    try:
        tags.classify(["README.md"], cat(), tags=[bad])
        s.ok("planner tag %s is refused" % bad, False, "no TagsError")
    except tags.TagsError as e:
        s.ok("planner tag %s is refused" % bad, bad in str(e), str(e))
# \d matches other scripts' digits: red before: FAIL: phase:v٢-14 is not a phase tag
s.ok("a phase tag with an Arabic-Indic digit is not a phase tag", not tags.is_phase("phase:v\u0662-14"))
s.eq("a label phase:oops is ignored like any unknown label", tags.classify(["README.md"], cat(), labels=["phase:oops"])["tags"],
     ["area:docs"])
try:
    tags.validate(dict(CAT, tags=dict(CAT["tags"], **{"phase:v2-14": {"floor": "critical", "paths": ["**"]}})), "x.json")
    s.ok("a catalogue cannot define a phase tag", False)
except tags.TagsError as e:
    s.ok("a catalogue cannot define a phase tag", "phase:v2-14" in str(e), str(e))

s.done()
