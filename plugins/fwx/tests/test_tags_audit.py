#!/usr/bin/env python3
"""`fwx tags audit` and core.reach: where the code's structure says a file matters more than its catalogue floor.

Reach, measured only here and never at gate or plan time: a Python file with 10 or more direct non-test importers is high
(`from pkg import mod` credits pkg/mod.py, not pkg/__init__.py), and any tracked file a hook command of the committed
`.claude/settings.json` names is critical. One WARN per file whose computed floor is above its catalogue floor, a closing count of
the files and hook entries looked at, exit 0; the audit writes nothing. No tracked .py: NOT RUN, NOT ARMED, exit 77.

Seen red before the code existed (no `audit` verb):
  FAIL: 10 non-test importers, unmatched: one WARN naming pkg/core.py: got (2, []), want (0, 1)
Controls, each a copy of core/reach.py changed in one place, seen red (the FAIL line that names it):
  - test importers counted too:
      FAIL: 9 non-test plus 5 test importers: silent: got (0, ['WARN pkg/core.py: high by 14 non-test importers; the catalogue says medium']), want (0, [])
  - the threshold read as more than 10 (HIGH_IMPORTERS = 11):
      FAIL: 10 non-test importers, unmatched: one WARN naming pkg/core.py: got (0, []), want (0, 1)
  - hook commands followed only to .py files:
      FAIL: a hook command running tools/guard.sh: a critical WARN: []
  - `from pkg import mod` credited to pkg/__init__.py:
      FAIL: an empty package marker is not warned: ['WARN pkg/__init__.py: high by 10 non-test importers; the catalogue says medium']
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

s = helpers.Suite()


def audit(repo, *args):
    r = helpers.fwx(repo, "tags", "audit", "--base", "HEAD", *args)
    return r.returncode, [l for l in r.stdout.splitlines() if l.startswith("WARN")], r.stdout, r.stderr


def fixture(importers, tests=0, extra=None):
    files = {"pkg/__init__.py": "", "pkg/core.py": "X = 1\n"}
    for i in range(importers):
        files["app/m%d.py" % i] = "from pkg import core\n"
    for i in range(tests):
        files["tests/test_m%d.py" % i] = "import pkg.core\n"
    files.update(extra or {})
    return helpers.toy_repo(files)


code, warns, out, err = audit(fixture(10))
s.eq("10 non-test importers, unmatched: one WARN naming pkg/core.py", (code, [w for w in warns if "pkg/core.py" in w][:1] and 1),
     (0, 1))
s.ok("the WARN says high and the catalogue's floor", any("pkg/core.py" in w and "high" in w and "medium" in w for w in warns), repr(warns))
s.ok("an empty package marker is not warned", not any("pkg/__init__.py" in w for w in warns), repr(warns))
s.ok("the closing line counts the Python files", "files: 12 Python" in out, out)
s.ok("no committed settings: hooks: 0 entries (no committed .claude/settings.json)",
     "hooks: 0 entries (no committed .claude/settings.json)" in out, out)
code, warns, out, err = audit(fixture(9, tests=5))
s.eq("9 non-test plus 5 test importers: silent", (code, warns), (0, []))
code, warns, out, err = audit(fixture(10, extra={".github/tags.json": json.dumps(
    {"schema": 1, "unmatched": "medium", "tags": {"area:core": {"floor": "high", "paths": ["pkg/core.py"]}}})}))
s.eq("a catalogue already at high: silent", warns, [])
code, warns, out, err = audit(fixture(10, extra={"pkg/__init__.py": "from pkg.core import X\n"}))
s.ok("a package that re-exports still credits pkg/core.py", any("pkg/core.py" in w for w in warns), repr(warns))

# hooks: any tracked file a hook command of the committed .claude/settings.json names
SETTINGS = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "bash \"$CLAUDE_PROJECT_DIR\"/tools/guard.sh"}]}]}}
repo = fixture(1, extra={"tools/guard.sh": "#!/bin/sh\nexit 0\n", ".claude/settings.json": json.dumps(SETTINGS)})
code, warns, out, err = audit(repo)
s.ok("a hook command running tools/guard.sh: a critical WARN", any("tools/guard.sh" in w and "critical" in w for w in warns), repr(warns))
s.ok("hooks: 1 entries", "hooks: 1 entries" in out, out)
repo = fixture(1, extra={"tools/guard.sh": "#!/bin/sh\nexit 0\n", ".claude/settings.json": json.dumps({"permissions": {}})})
code, warns, out, err = audit(repo)
s.eq("control: no hooks key: hooks: 0 entries and no hook WARN", ("hooks: 0 entries" in out, [w for w in warns if "guard" in w]),
     (True, []))
helpers.write(repo, ".claude/settings.json", json.dumps(SETTINGS))
code, warns, out, err = audit(repo)
s.eq("an uncommitted settings change is not read", [w for w in warns if "guard" in w], [])

# the audit writes nothing
repo = fixture(10)
before = helpers.git(repo, "status", "--porcelain")
audit(repo)
s.eq("the audit writes nothing", helpers.git(repo, "status", "--porcelain"), before)

# no Python
repo = helpers.toy_repo({"README.md": "x\n"})
code, warns, out, err = audit(repo)
s.eq("no tracked .py: NOT RUN, NOT ARMED, exit 77", (code, out.strip()), (77, "fwx tags audit: NOT RUN, NOT ARMED (no Python file to measure)"))

# forge, when this fwx sits in it: with forge/lib.py's line removed from forge's catalogue (or no catalogue), the audit names it
forge = os.path.dirname(os.path.dirname(helpers.ROOT))
if os.path.isfile(os.path.join(forge, "forge", "lib.py")):
    listed = subprocess.run(["git", "-C", forge, "ls-files", "*.py"], capture_output=True, text=True, env=helpers.clean_env()).stdout.split()
    files = {}
    for rel in listed:
        try:
            with open(os.path.join(forge, rel), encoding="utf-8") as f:
                files[rel] = f.read()
        except (OSError, UnicodeDecodeError):
            pass
    cat = subprocess.run(["git", "-C", forge, "show", "HEAD:.github/tags.json"], capture_output=True, text=True, env=helpers.clean_env())
    if cat.returncode == 0:
        data = json.loads(cat.stdout)
        for t in data["tags"].values():
            t["paths"] = [g for g in t["paths"] if g != "forge/lib.py"]
        files[".github/tags.json"] = json.dumps(data)
    code, warns, out, err = audit(helpers.toy_repo(files))
    s.ok("forge without forge/lib.py's line: the audit names forge/lib.py", any(w.startswith("WARN forge/lib.py:") for w in warns),
         "%d %r" % (code, warns[:5]))

# fix round: zero hook entries is NOT RUN, NOT ARMED (rule 4), and a malformed settings.json is reported, never read as zero.
# Red on 13b669e:
#   FAIL: no committed settings: the hooks line says NOT RUN, NOT ARMED: WARN pkg/core.py: ... hooks: 0 entries (no committed .claude/settings.json) ...
#   FAIL: a malformed .claude/settings.json is reported, exit 1: got (0, False), want (1, True)
#   FAIL: hooks that are not an object are reported, exit 1: got (0, False), want (1, True)
code, warns, out, err = audit(fixture(10))
s.ok("no committed settings: the hooks line says NOT RUN, NOT ARMED",
     any(l.startswith("hooks: 0 entries (no committed .claude/settings.json)") and "NOT RUN, NOT ARMED" in l for l in out.splitlines()), out)
repo = fixture(1, extra={".claude/settings.json": json.dumps({"permissions": {}})})
code, warns, out, err = audit(repo)
s.ok("settings without hooks: hooks: 0 entries, NOT RUN, NOT ARMED",
     any(l.startswith("hooks: 0 entries") and "NOT RUN, NOT ARMED" in l for l in out.splitlines()), out)
repo = fixture(1, extra={".claude/settings.json": "{not json"})
code, warns, out, err = audit(repo)
s.eq("a malformed .claude/settings.json is reported, exit 1", (code, ".claude/settings.json" in err and "not JSON" in err), (1, True))
repo = fixture(1, extra={".claude/settings.json": json.dumps({"hooks": ["not", "an", "object"]})})
code, warns, out, err = audit(repo)
s.eq("hooks that are not an object are reported, exit 1", (code, "hooks" in err), (1, True))
code, warns, out, err = audit(fixture(1, extra={"tools/guard.sh": "x\n", ".claude/settings.json": json.dumps(SETTINGS)}))
s.ok("with hook entries the hooks line has no NOT RUN (control)",
     any(l.startswith("hooks: 1 entries") and "NOT RUN" not in l for l in out.splitlines()), out)

# round 2: a hooks list is malformed, not empty. Red on 8764441:
#   FAIL: hooks as a list is reported, exit 1: got (0, False), want (1, True)
repo = fixture(1, extra={".claude/settings.json": json.dumps({"hooks": []})})
code, warns, out, err = audit(repo)
s.eq("hooks as a list is reported, exit 1", (code, "hooks" in err), (1, True))

s.done()
