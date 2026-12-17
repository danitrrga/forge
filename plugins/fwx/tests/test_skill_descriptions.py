#!/usr/bin/env python3
"""Every skills/*/SKILL.md has a frontmatter description of 1 to 200 characters, as YAML reads the one-line value (quotes taken off).

Seen red before the skills were cut (the first FAIL lines):
  FAIL: execute: description is 269 characters, over 200
  (and premortem 209, catch-up 287, gather-context 309)
Invocation table, seen red before catch-up carried the flag:
  FAIL: catch-up: model-invocable, the table says owner-only
Table entry without a skill, seen red before the heal skill existed:
  FAIL: heal: in the invocation table, has a skill folder: no skills/heal/SKILL.md
Wayfinder, model-invocable, seen red with the table row and no skill folder:
  FAIL: wayfinder: in the invocation table, has a skill folder: no skills/wayfinder/SKILL.md
(and with the skill added and no row: `wayfinder: not in the invocation table`; with upstream's flag kept: `wayfinder: owner-only, the table says model-invocable`)
The owner's commands, model-invocable on his words, seen red before the flags came off and the descriptions changed:
  FAIL: discuss: owner-only, the table says model-invocable
  (and catch-up, execute, heal, premortem)
  FAIL: premortem: started on the owner's words: description does not say 'when the owner says'
  (and catch-up, discuss, execute, heal)
Negative controls, in this file: a 201-character description in a fixture fails, a 200-character one passes, an empty
skills folder fails with `0 skills read`, a missing description fails.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

MAX = 200

# skill -> True when only a typed command starts it (`disable-model-invocation: true`); a new skill folder must be added here
OWNER_ONLY = {
    "catch-up": False,
    "discuss": False,
    "execute": False,
    "heal": False,
    "factory-issue": True,
    "premortem": False,
    "gather-context": False,
    "wayfinder": False,
}
# the owner's commands: the model starts one when his own message asks for it in words, as well as when he types it, never
# on its own judgement (premortem is his sign-off, execute starts the code), so each description says so
ON_HIS_WORDS = ("catch-up", "discuss", "execute", "heal", "premortem")
# the gates (premortem his sign-off, execute the code, heal the session) say "only": a plain "Use when" reads as a hint
ONLY_ON_HIS_WORDS = ("execute", "heal", "premortem")


def on_his_words(desc, only=False):
    return ("only when the owner says" if only else "when the owner says") in (desc or "")


def owner_only(text):
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    return bool(m) and any(l.strip() == "disable-model-invocation: true" for l in m.group(1).splitlines())


def description(text):
    """The description of the frontmatter, or None. One-line values only: plain, 'single' or "double" quoted."""
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return None
    for line in m.group(1).splitlines():
        if line.startswith("description:"):
            v = line[len("description:"):].strip()
            if len(v) >= 2 and v[0] == v[-1] == '"':
                return json.loads(v)
            if len(v) >= 2 and v[0] == v[-1] == "'":
                return v[1:-1].replace("''", "'")
            return v
    return None


def check(skills_dir):
    """(problems, skills read) for a skills folder."""
    problems, read = [], 0
    for name in sorted(os.listdir(skills_dir)):
        path = os.path.join(skills_dir, name, "SKILL.md")
        if not os.path.isfile(path):
            continue
        read += 1
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        d = description(text)
        if name not in OWNER_ONLY:
            problems.append("%s: not in the invocation table" % name)
        elif owner_only(text) != OWNER_ONLY[name]:
            want = "owner-only" if OWNER_ONLY[name] else "model-invocable"
            problems.append("%s: %s, the table says %s" % (name, "model-invocable" if OWNER_ONLY[name] else "owner-only", want))
        if not d:
            problems.append("%s: no description" % name)
        elif len(d) > MAX:
            problems.append("%s: description is %d characters, over %d" % (name, len(d), MAX))
    if read == 0:
        problems.append("0 skills read in %s" % skills_dir)
    return problems, read


s = helpers.Suite()

# the controls, on fixtures
tmp = helpers.mkdtemp("skilldesc-")
for label, body, want in (
    ("201 characters", 'description: "%s"' % ("x" * 201), "over 200"),
    ("200 characters", "description: %s" % ("x" * 200), None),
    ("no description", "name: a", "no description"),
):
    d = os.path.join(tmp, label.replace(" ", "-"))
    os.makedirs(os.path.join(d, "gather-context"))
    with open(os.path.join(d, "gather-context", "SKILL.md"), "w", encoding="utf-8") as f:
        f.write("---\n%s\n---\nbody\n" % body)
    probs, n = check(d)
    s.ok("fixture %s read" % label, n == 1, str(n))
    if want:
        s.ok("fixture %s fails" % label, any(want in p for p in probs), repr(probs))
    else:
        s.eq("fixture %s passes" % label, probs, [])
toy = os.path.join(tmp, "toy")
os.makedirs(os.path.join(toy, "toy-skill"))
with open(os.path.join(toy, "toy-skill", "SKILL.md"), "w", encoding="utf-8") as f:
    f.write("---\nname: toy-skill\ndescription: x\n---\nbody\n")
probs, n = check(toy)
s.ok("a skill folder outside the table fails", any("not in the invocation table" in p for p in probs), repr(probs))
empty = os.path.join(tmp, "empty")
os.makedirs(empty)
probs, n = check(empty)
s.ok("an empty skills folder fails", n == 0 and any("0 skills read" in p for p in probs), repr(probs))

# no text asks the agent for a recommendation: the README states the rule too
def asks_recommendation(text):
    return re.search(r"recommendation with its reason", text) is not None


s.ok("negative control: the old README line is caught",
     asks_recommendation("the options, what each one implies and a recommendation with its reason, and you decide"))
with open(os.path.join(os.path.dirname(os.path.dirname(helpers.ROOT)), "README.md"), encoding="utf-8") as f:
    readme = f.read()
s.ok("the README asks for no recommendation with its reason", not asks_recommendation(readme),
     "README.md still says 'a recommendation with its reason'")

# wayfinder takes its phase from the caller, never from the session binding: a heal binds none, and a session may still
# hold an unrelated phase (r1-F1). The discuss cancels a re-entered phase by stage, as `phase remove` refuses one holding
# premortem.md or plan.md (r1-O1).
# Seen red before the fix:
#   FAIL: wayfinder: does not size the phase the session is bound to: skills/wayfinder/SKILL.md reads bound.phase_dir
#   FAIL: wayfinder: handles a call with no phase (from a heal): no 'no phase named' rule in skills/wayfinder/SKILL.md
#   FAIL: discuss: cancel of a phase holding premortem.md or plan.md goes by stage cancelled: no `fwx stage <phase> cancelled` in skills/discuss/SKILL.md
def skill(name):
    with open(os.path.join(helpers.ROOT, "skills", name, "SKILL.md"), encoding="utf-8", newline="") as f:
        return f.read()


def reads_binding(text):
    return "bound.phase_dir" in text


def has_no_phase_rule(text):
    return "no phase named" in text


def cancels_by_stage(text):
    return "fwx stage <phase> cancelled" in text and "session attach --root" in text


s.ok("negative control: a Start that reads the binding is caught", reads_binding("take the phase from `bound.phase_dir`"))
s.ok("wayfinder: does not size the phase the session is bound to", not reads_binding(skill("wayfinder")),
     "skills/wayfinder/SKILL.md reads bound.phase_dir")
s.ok("wayfinder: handles a call with no phase (from a heal)", has_no_phase_rule(skill("wayfinder")),
     "no 'no phase named' rule in skills/wayfinder/SKILL.md")
# o3-1: a heal never adds a feature, so called from a heal (no phase named) Wayfinder offers only the outcomes that take the
# growth out of the heal: options 3 to 6, never Plain Claude (1) or a heal (2).
# Seen red before the fix:
#   FAIL: wayfinder: from a heal offers only the options that leave the heal: no 'from a heal ... options 3 to 5' rule in skills/wayfinder/SKILL.md
def heal_offers_growth_only(text):
    return re.search(r"from a heal[^\n]*options 3 to 6", text, re.I) is not None


s.ok("negative control: a Size with all five options for a heal is caught", not heal_offers_growth_only("Offer these five options."))
s.ok("wayfinder: from a heal offers only the options that leave the heal", heal_offers_growth_only(skill("wayfinder")),
     "no 'from a heal ... options 3 to 6' rule in skills/wayfinder/SKILL.md")
# heal 13 D8: a heal fixes problems, small fixing features included, so no text says it never adds a feature. Red before:
#   FAIL: wayfinder: no heal text says a heal never adds a feature: 'never adds a feature' found in skills/wayfinder/SKILL.md
#   FAIL: routes: heal new is no longer 'maintenance and optimization only'
s.ok("wayfinder: no heal text says a heal never adds a feature", not re.search(r"never adds a feature|It is maintenance only", skill("wayfinder")),
     "'never adds a feature' found in skills/wayfinder/SKILL.md")
s.ok("negative control: the old wording is caught", re.search(r"never adds a feature", "a heal never adds a feature"))
with open(os.path.join(helpers.ROOT, "lib", "fwx", "routes.py"), encoding="utf-8") as f_:
    s.ok("routes: heal new is no longer 'maintenance and optimization only'", "maintenance and optimization only" not in f_.read())
# heal 14 L1 (heal 13's leftover): the project.md template's pointer line said the same; red before the template changed:
#   FAIL: template project.md: a heal session is not described as 'maintenance and optimization only'
with open(os.path.join(helpers.ROOT, "templates", "project.md"), encoding="utf-8") as f_:
    template = f_.read()
# The control used to be `"maintenance and optimization only" in "<the old wording>"`, a literal in a literal: it stayed green
# whatever the real check looked for. Now the check and its control call one predicate, so a predicate that looks for the wrong
# phrase fails the control; seen failing with the predicate's phrase changed to "ZZZ":
#   FAIL: negative control: the old template wording is caught
def says_maintenance_only(text):
    return "maintenance and optimization only" in text


s.ok("template project.md: a heal session is not described as 'maintenance and optimization only'", not says_maintenance_only(template))
s.ok("template project.md: a heal session is described as fixing problems", "fixes problems" in template)
s.ok("negative control: the old template wording is caught", says_maintenance_only("a heal session (maintenance and optimization only) in"))
s.ok("negative control: the new template wording is not flagged", not says_maintenance_only("a heal session (fixes problems) in"))
# Wayfinder offers one phase cut into parts, naming the real command (the planner's `fwx subphase new`), and recommends
# (the owner decides). Seen red against the text before the change (git show HEAD~:skills/wayfinder/SKILL.md):
#   FAIL: wayfinder: offers a phase with parts: no 'with parts' option naming `fwx subphase new` in skills/wayfinder/SKILL.md
#   FAIL: wayfinder: recommends one option with its reason: still 'State no pick line' in skills/wayfinder/SKILL.md
def offers_parts(text):
    return re.search(r"with parts[^\n]*`fwx subphase new", text) is not None


def recommends(text):
    return "recommendation with its reason" in text and "no pick line" not in text


s.ok("negative control: a Size without the parts option is caught", not offers_parts("3. **This phase.** One phase holds it."))
s.ok("negative control: a Size that forbids a pick line is caught", not recommends("State no pick line and no ranking; the owner decides:"))
s.ok("wayfinder: offers a phase with parts", offers_parts(skill("wayfinder")),
     "no 'with parts' option naming `fwx subphase new` in skills/wayfinder/SKILL.md")
s.ok("wayfinder: recommends one option with its reason", recommends(skill("wayfinder")),
     "still 'State no pick line' in skills/wayfinder/SKILL.md")
s.ok("negative control: a cancel by phase remove alone is caught", not cancels_by_stage("then `fwx phase remove <phase>`"))
s.ok("discuss: cancel of a phase holding premortem.md or plan.md goes by stage cancelled", cancels_by_stage(skill("discuss")),
     "no `fwx stage <phase> cancelled` in skills/discuss/SKILL.md")

# o3-2: re-entry calls Wayfinder with the phase folder beside the reason, since Wayfinder takes its phase only from its
# arguments and a call without one is a heal's (nothing to cancel).
# Seen red before the fix:
#   FAIL: reentry: passes the phase folder to wayfinder: no 'with the phase folder' on the wayfinder line of skills/discuss/references/reentry.md
def passes_folder(text):
    return any("fwx:wayfinder" in ln and "phase folder" in ln for ln in text.splitlines())


with open(os.path.join(helpers.ROOT, "skills", "discuss", "references", "reentry.md"), encoding="utf-8", newline="") as f:
    reentry = f.read()
s.ok("negative control: a wayfinder call with only the reason is caught",
     not passes_folder("runs the `fwx:wayfinder` skill with that reason before the rounds"))
s.ok("reentry: passes the phase folder to wayfinder", passes_folder(reentry),
     "no 'phase folder' on the wayfinder line of skills/discuss/references/reentry.md")
# o3-3: from a heal's growth step the new phase is opened for a later discuss, the session stays with the heal.
# Seen red before the fix:
#   FAIL: wayfinder: from a heal does not attach the session: no 'from a heal ... do not attach' rule in skills/wayfinder/SKILL.md
# `fwx phase new` binds the session by itself, so "do not attach" alone leaves the heal bound to the new phase; the rule
# must hand the session back with `fwx session attach --root`. Seen red against the wording-only rule:
#   FAIL: wayfinder: from a heal gives the session back: no 'from a heal ... session attach --root' line in skills/wayfinder/SKILL.md
def heal_keeps_session(text):
    return re.search(r"from a heal[^\n]*(do not|never) attach", text, re.I) is not None


def heal_gives_session_back(text):
    return re.search(r"from a heal[^\n]*fwx session attach --root", text, re.I) is not None


s.ok("negative control: a Make it that attaches from a heal is caught", not heal_keeps_session("then `fwx session attach <phase>`"))
s.ok("wayfinder: from a heal does not attach the session", heal_keeps_session(skill("wayfinder")),
     "no 'from a heal ... do not attach' rule in skills/wayfinder/SKILL.md")
s.ok("negative control: a heal rule that only says do not attach is caught",
     not heal_gives_session_back("From a heal, make the phase but do not attach the session."))
s.ok("wayfinder: from a heal gives the session back", heal_gives_session_back(skill("wayfinder")),
     "no 'from a heal ... session attach --root' line in skills/wayfinder/SKILL.md")


s.ok("negative control: the typed-only premortem description is caught",
     not on_his_words("Closes the discussion and runs the checks before any code. Use only when the owner types /fwx:premortem."))
s.ok("negative control: a premortem description without 'only' is caught",
     not on_his_words("Closes the discussion. Use when the owner says 'premortem' or types /fwx:premortem.", only=True))
for name in ON_HIS_WORDS:
    only = name in ONLY_ON_HIS_WORDS
    s.ok("%s: started on the owner's words" % name, on_his_words(description(skill(name)), only),
         "description does not say '%swhen the owner says'" % ("only " if only else ""))

# the real skills
probs, n = check(os.path.join(helpers.ROOT, "skills"))
print("%d skills read" % n)
s.ok("skills read", n > 0, "0 skills read")
for p in probs:
    s.ok(p, False)
for name in sorted(OWNER_ONLY):
    s.ok("%s: in the invocation table, has a skill folder" % name,
         os.path.isfile(os.path.join(helpers.ROOT, "skills", name, "SKILL.md")), "no skills/%s/SKILL.md" % name)
s.done()
