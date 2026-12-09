#!/usr/bin/env python3
"""Every skills/*/SKILL.md has a frontmatter description of 1 to 200 characters, as YAML reads the one-line value (quotes taken off).

Seen red before the skills were cut (the first FAIL lines):
  FAIL: execute: description is 269 characters, over 200
  (and premortem 209, catch-up 287, gather-context 309)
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
            d = description(f.read())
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
    os.makedirs(os.path.join(d, "a"))
    with open(os.path.join(d, "a", "SKILL.md"), "w", encoding="utf-8") as f:
        f.write("---\n%s\n---\nbody\n" % body)
    probs, n = check(d)
    s.ok("fixture %s read" % label, n == 1, str(n))
    if want:
        s.ok("fixture %s fails" % label, any(want in p for p in probs), repr(probs))
    else:
        s.eq("fixture %s passes" % label, probs, [])
empty = os.path.join(tmp, "empty")
os.makedirs(empty)
probs, n = check(empty)
s.ok("an empty skills folder fails", n == 0 and any("0 skills read" in p for p in probs), repr(probs))

# the real skills
probs, n = check(os.path.join(helpers.ROOT, "skills"))
print("%d skills read" % n)
s.ok("skills read", n > 0, "0 skills read")
for p in probs:
    s.ok(p, False)
s.done()
