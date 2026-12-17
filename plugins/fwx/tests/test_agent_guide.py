#!/usr/bin/env python3
"""The agent guide (docs/agent-guide.md) says what fwx is made of, and the README stays a README.

The guide has one `### fwx <object>` section per object of `routes.py` (the first word of each row's name), and names every
agent, skill, playbook and stage of the plugin and every top-level key of `config.DEFAULTS` in backticks. The manifest's
`guide` names the file and it exists. The README keeps a short `## Use` list and a minimal `.claude/fwx.json` and holds no
table and no key-by-key list of the configuration. AGENTS.md and CONTRIBUTING.md exist and point at the guide.

No doctor-row sections: no manifest key declares doctor rows (the part's context says so), so there is nothing to match them
against; a manifest that grows a `doctor` list makes this test fail until the guide has a `### doctor: <row>` for each.

Seen red before the guide existed (the first run, with this file alone):
  FAIL: docs/agent-guide.md: no such file
  FAIL: forge-plugin.json: guide is '' not docs/agent-guide.md
Seen red with the guide written and the `### fwx tags` section deleted (the negative control below does the same on a copy):
  FAIL: routes.py object tags has no section in docs/agent-guide.md
Negative controls, in this file: a guide without one object's section, with a heading for an object routes.py lacks, without
an agent, a skill, a playbook, a stage and a config key named; a README with a table, with a configuration list and with
a `## Use` block of 40 lines; a manifest naming no guide; a manifest with a `doctor` row the guide lacks; an empty routes
table, and a link to a file that is not there, each fails with the message shown in its check.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import config, routes  # noqa: E402

GUIDE = "docs/agent-guide.md"
USE_MAX = 16  # lines of the README's `## Use` block: a short list, never the command table


def read(path):
    with open(os.path.join(helpers.ROOT, path), encoding="utf-8", newline="") as f:
        return f.read()


def names(folder, suffix=".md"):
    """The stems of the files of a folder, or of its folders' SKILL.md for skills."""
    d = os.path.join(helpers.ROOT, folder)
    if folder == "skills":
        return sorted(n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n, "SKILL.md")))
    return sorted(n[:-len(suffix)] for n in os.listdir(d) if n.endswith(suffix))


def stages():
    """Every stage that data/stages.json names, as a key or in a transition."""
    out = set()
    for table in json.loads(read("data/stages.json")).values():
        out.update(table["transitions"])
        out.update(s for to in table["transitions"].values() for s in to)
    return sorted(out)


def route_objects(rows):
    return sorted({r[0].split()[0] for r in rows})


def headings(text, prefix):
    return {m.group(1).strip() for m in re.finditer(r"^### %s (.+?)\s*$" % re.escape(prefix), text, re.M)}


def check_guide(text, objects, parts, manifest):
    """The problems of a guide: an object without its section, a section of no object, a part never named, a doctor row of the
    manifest without its section."""
    problems = []
    sections = headings(text, "fwx")
    for o in objects:
        if o not in sections:
            problems.append("routes.py object %s has no section in %s" % (o, GUIDE))
    for h in sorted(sections - set(objects)):
        problems.append("%s has a section '### fwx %s' for no routes.py object" % (GUIDE, h))
    for kind, items in parts:
        for item in items:
            if "`%s`" % item not in text:
                problems.append("%s %s is not named in backticks in %s" % (kind, item, GUIDE))
    rows = headings(text, "doctor:")
    for row in manifest.get("doctor", []):
        if row not in rows:
            problems.append("manifest doctor row %s has no section '### doctor: %s' in %s" % (row, row, GUIDE))
    return problems


def check_manifest(manifest):
    return [] if manifest.get("guide") == GUIDE else ["forge-plugin.json: guide is %r, not %s" % (manifest.get("guide", ""), GUIDE)]


def section(text, title):
    m = re.search(r"^## %s\s*$(.*?)(?=^## |\Z)" % re.escape(title), text, re.M | re.S)
    return m.group(1) if m else None


def check_readme(text):
    """A README with a short `## Use` list and a minimal `.claude/fwx.json`, and no table or configuration listing."""
    problems = []
    use = section(text, "Use")
    if use is None:
        problems.append("README.md has no '## Use' section")
    else:
        block = re.search(r"```[a-z]*\n(.*?)```", use, re.S)
        n = len(block.group(1).strip().splitlines()) if block else 0
        if n == 0:
            problems.append("README.md '## Use' holds no command list")
        elif n > USE_MAX:
            problems.append("README.md '## Use' lists %d lines, over %d: the full list is %s" % (n, USE_MAX, GUIDE))
    blocks = re.findall(r"```json\n(.*?)```", text, re.S)
    cfg = None
    for b in blocks:
        try:
            doc = json.loads(b)
        except ValueError:
            continue
        if isinstance(doc, dict) and "schema" in doc:
            cfg = doc
    if cfg is None:
        problems.append("README.md has no minimal .claude/fwx.json (a json block with `schema`)")
    elif cfg.get("schema") != 1 or any(k not in config.DEFAULTS for k in cfg):
        problems.append("README.md .claude/fwx.json example has a key config.DEFAULTS lacks, or a schema other than 1")
    elif len(cfg) > 4:
        problems.append("README.md .claude/fwx.json example has %d keys: minimal is at most 4" % len(cfg))
    if re.search(r"^\|.*\|\s*$", text, re.M):
        problems.append("README.md holds a table: commands and keys live in %s" % GUIDE)
    listed = [k for k in config.DEFAULTS if re.search(r"^- `%s`" % re.escape(k), text, re.M)]
    if listed:
        problems.append("README.md lists configuration keys one by one (%s): they live in %s" % (", ".join(listed), GUIDE))
    if GUIDE not in text:
        problems.append("README.md does not point at %s" % GUIDE)
    return problems


def broken_links(text, folder):
    """The relative markdown links `[x](target)` of a text whose file is not in `folder` (a URL or a `#anchor` is not looked at)."""
    out = []
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z]+:|#", target):
            continue
        if not os.path.exists(os.path.join(folder, target.split("#")[0])):
            out.append(target)
    return out


def check_docs(agents, contributing):
    problems = []
    if GUIDE not in agents:
        problems.append("AGENTS.md does not point at %s" % GUIDE)
    if len(agents.splitlines()) > 80:
        problems.append("AGENTS.md is %d lines, over 80: it is a contributor's page that links the guide" % len(agents.splitlines()))
    if not re.search(r"^## Philosophy\s*$", contributing, re.M):
        problems.append("CONTRIBUTING.md has no '## Philosophy' section")
    return problems


s = helpers.Suite()
objects = route_objects(routes.ROWS)
parts = (("agent", names("agents")), ("skill", names("skills")), ("playbook", names("playbooks")),
         ("stage", stages()), ("config key", sorted(config.DEFAULTS)))
s.ok("routes.py has objects", len(objects) > 0, "0 objects read")
for kind, items in parts:
    s.ok("%s names read" % kind, len(items) > 0, "0 read")
manifest = json.loads(read("forge-plugin.json"))

# the controls, on fixtures: each must fail with its message, and the clean text must pass
toy_objects, toy_parts = ["tags", "wave"], (("agent", ["executor"]), ("skill", ["discuss"]), ("playbook", ["style"]), ("stage", ["closed"]), ("config key", ["rounds"]))
toy = "### fwx tags\n### fwx wave\n`executor` `discuss` `style` `closed` `rounds`\n"
s.eq("toy guide passes", check_guide(toy, toy_objects, toy_parts, {}), [])
for label, text, want in (
    ("a missing object section", toy.replace("### fwx tags\n", ""), "routes.py object tags has no section in docs/agent-guide.md"),
    ("a section of no object", toy + "### fwx gone\n", "a section '### fwx gone' for no routes.py object"),
    ("an unnamed agent", toy.replace("`executor`", ""), "agent executor is not named"),
    ("an unnamed skill", toy.replace("`discuss`", ""), "skill discuss is not named"),
    ("an unnamed playbook", toy.replace("`style`", ""), "playbook style is not named"),
    ("an unnamed stage", toy.replace("`closed`", ""), "stage closed is not named"),
    ("an unnamed config key", toy.replace("`rounds`", ""), "config key rounds is not named"),
):
    probs = check_guide(text, toy_objects, toy_parts, {})
    s.ok("control: %s fails" % label, any(want in p for p in probs), repr(probs))
probs = check_guide(toy, toy_objects, toy_parts, {"doctor": ["fwx ignore"]})
s.ok("control: a doctor row without its section fails", any("doctor row fwx ignore has no section" in p for p in probs), repr(probs))
s.eq("a doctor row with its section passes", check_guide(toy + "### doctor: fwx ignore\n", toy_objects, toy_parts, {"doctor": ["fwx ignore"]}), [])
s.ok("control: a manifest naming no guide fails", check_manifest({}) != [] and check_manifest({"guide": "other.md"}) != [])
s.eq("a manifest naming the guide passes", check_manifest({"guide": GUIDE}), [])

ok_readme = "## Use\n\n```\nfwx help\n```\n\nSee docs/agent-guide.md.\n\n```json\n{ \"schema\": 1, \"rounds\": 3 }\n```\n"
s.eq("toy README passes", check_readme(ok_readme), [])
for label, text, want in (
    ("a table", ok_readme + "\n| a | b |\n| - | - |\n", "holds a table"),
    ("a key list", ok_readme + "\n- `rounds` (default `3`): the cap\n", "lists configuration keys one by one"),
    ("a long Use block", ok_readme.replace("fwx help\n", "fwx help\n" * 40), "over %d" % USE_MAX),
    ("no Use section", ok_readme.replace("## Use", "## Using"), "no '## Use' section"),
    ("no config example", ok_readme.replace("\"schema\"", "\"other\""), "no minimal .claude/fwx.json"),
    ("a config example of many keys", ok_readme.replace("\"rounds\": 3 }", "\"rounds\": 3, \"limits\": {}, \"paths\": {}, \"linear\": {}, \"agents\": {} }"), "minimal is at most 4"),
    ("no pointer to the guide", ok_readme.replace("docs/agent-guide.md", "elsewhere"), "does not point at"),
):
    probs = check_readme(text)
    s.ok("control: README with %s fails" % label, any(want in p for p in probs), repr(probs))
s.eq("toy AGENTS and CONTRIBUTING pass", check_docs("see docs/agent-guide.md\n", "## Philosophy\n"), [])
s.ok("control: AGENTS.md without the pointer fails", check_docs("nothing\n", "## Philosophy\n") != [])
s.ok("control: CONTRIBUTING.md without a philosophy fails", check_docs("docs/agent-guide.md\n", "## Other\n") != [])
s.ok("control: a link to a missing file is found", broken_links("see [x](no-such-file.md#a)", helpers.ROOT) == ["no-such-file.md#a"])
s.ok("control: a link to an existing file and a URL are not", broken_links("[r](README.md) [u](https://example.com/a) [h](#top)", helpers.ROOT) == [])
s.ok("control: an empty routes table reads no object", route_objects([]) == [])

# the real files
if not os.path.isfile(os.path.join(helpers.ROOT, GUIDE)):
    s.ok("%s exists" % GUIDE, False, "no such file")
else:
    guide = read(GUIDE)
    s.ok("the guide holds object sections", len(headings(guide, "fwx")) > 0, "0 sections read")
    for p in check_guide(guide, objects, parts, manifest):
        s.ok("guide", False, p)
    # the real guide minus one section fails with the message of the part's red
    cut = re.sub(r"^### fwx tags\s*$.*?(?=^### |^## |\Z)", "", guide, flags=re.M | re.S)
    probs = check_guide(cut, objects, parts, manifest)
    s.ok("control: the real guide without '### fwx tags' fails", "routes.py object tags has no section in docs/agent-guide.md" in probs, repr(probs))
for p in check_manifest(manifest):
    s.ok("manifest", False, p)
for p in check_readme(read("README.md")):
    s.ok("README", False, p)
for name in ("README.md", "AGENTS.md", "CONTRIBUTING.md", GUIDE):
    if os.path.isfile(os.path.join(helpers.ROOT, name)):
        folder = os.path.dirname(os.path.join(helpers.ROOT, name))
        s.eq("%s links to files that exist" % name, broken_links(read(name), folder), [])
for name in ("AGENTS.md", "CONTRIBUTING.md"):
    s.ok("%s exists" % name, os.path.isfile(os.path.join(helpers.ROOT, name)), "no such file")
if os.path.isfile(os.path.join(helpers.ROOT, "AGENTS.md")) and os.path.isfile(os.path.join(helpers.ROOT, "CONTRIBUTING.md")):
    for p in check_docs(read("AGENTS.md"), read("CONTRIBUTING.md")):
        s.ok("docs", False, p)
s.done()
