#!/usr/bin/env python3
"""The parts of the `portable` job of .github/workflows/checks.yml: on each system, every test file of the job runs in exactly one part.

The job's `matrix` has one row per runner (`os`, `part`, `parts`). The step `plasma itself` holds the one list of files and deals it to the
parts by turns; the other steps run in part 1. This test runs that step's own shell text for each row, with a `python` that only says which
file it was given, and reads the `if` of every other step that runs a test. The file is read as text, as tests/test_install_scripts.py does: PyYAML is not
on every machine.

Red before the job had parts: "FAIL the matrix has rows of os, part and parts -- got []".
Controls, each planted in a copy of the text on every run and wanted red: the row of part 2 taken out, a row given twice, a step of part 1
moved to a part no row has, the step given `parts` as its part, an `if`, a system and a row this
test cannot read, and the step passing over one file.
"""
import os
import re
import shutil
import subprocess
import sys
from collections import Counter

PLASMA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKS = os.path.join(PLASMA, ".github", "workflows", "checks.yml")
SH = shutil.which("sh")  # not bash: on Windows that can be WSL's
STEP = "plasma itself"
STUB = 'python() { echo "RAN $1"; }\n'
SYSTEMS = {"windows-latest": "Windows", "macos-latest": "macOS"}


def job(text):
    m = re.search(r"^  portable:\n(.*?)(?=^  \S|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def steps(body):
    """[(name, if, text)] of the job's steps."""
    out = []
    for s in re.split(r"^      - ", body[body.find("    steps:\n"):], flags=re.M)[1:]:
        s = re.sub(r"^\s*#.*\n", "", s, flags=re.M)
        name, cond = re.search(r"^(?:name|uses): (.*)$", s, re.M), re.search(r"^ +if: \$\{\{ ([^{}#]*) \}\}$", s, re.M)
        if re.search(r"^ *if\s*:", s, re.M) and not cond:
            raise ValueError("an `if` this test cannot read in the step %r" % (name.group(1) if name else s[:60]))
        out.append((name.group(1) if name else "", cond.group(1) if cond else "", s))
    return out


def runs_on(cond, row):
    """Whether a step with this `if` runs in `row`; a term this test does not know is an error, never a guess."""
    for term in filter(None, (t.strip() for t in cond.split("&&"))):
        if term == "!cancelled()":
            continue
        m = re.fullmatch(r"(runner\.os|matrix\.part) == '?(\w+)'?", term)
        if not m or m.group(1) == "runner.os" and m.group(2) not in SYSTEMS.values():
            raise ValueError("an `if` this test cannot read: %r" % term)
        if m.group(2) != (SYSTEMS[row[0]] if m.group(1) == "runner.os" else row[1]):
            return False
    return True


def problems(text):
    """What is wrong with the parts in this text of checks.yml, one line each; and the number of files looked at. A form this test cannot
    read is a problem too."""
    try:
        return read_parts(text)
    except ValueError as e:
        return [str(e)], 0


def read_parts(text):
    body = job(text)
    rows = re.findall(r"^ +- \{ os: ([\w-]+), part: (\d+), parts: (\d+) \}$", body, re.M)
    if not rows:
        return ["the matrix has rows of os, part and parts -- got []"], 0
    items = re.findall(r"^ {10,}- ", body[:body.find("    steps:\n")], re.M)
    if len(items) != len(rows):
        raise ValueError("every row of the matrix has the form { os: O, part: I, parts: N } -- got %d of %d" % (len(rows), len(items)))
    bad = ["a row for each system -- got %s" % sorted({r[0] for r in rows})] if {r[0] for r in rows} != set(SYSTEMS) else []
    found = steps(body)
    dealt = [s for n, _, s in found if n == STEP]
    if len(dealt) != 1:
        return bad + ["one step named %r -- got %d" % (STEP, len(dealt))], 0
    for line in ("PART: ${{ matrix.part }}", "PARTS: ${{ matrix.parts }}"):  # what the runs below give the step
        if not re.search(r"^ +%s$" % re.escape(line), dealt[0], re.M):
            bad.append("the step's env holds %s -- got no such line" % line)
    script = re.sub(r"^ {10}", "", dealt[0].split("run: |\n", 1)[1], flags=re.M)
    listed = re.findall(r"\S*test_\w+\.py", script)
    single = [(n, c, re.findall(r"^[^#\n]*python (\S*test_\w+\.py)", s, re.M)) for n, c, s in found if n != STEP]
    for system in SYSTEMS:
        ran = Counter()
        for row in (r for r in rows if r[0] == system):
            if any(n == STEP and runs_on(c, row) for n, c, _ in found):
                r = subprocess.run([SH, "-c", STUB + script], env=dict(os.environ, PART=row[1], PARTS=row[2]), capture_output=True, text=True, timeout=60)
                if r.returncode:
                    bad.append("%s part %s/%s: the step exits 0 -- got %d: %s" % (row + (r.returncode, r.stdout[-200:] + r.stderr[-200:])))
                ran.update(re.findall(r"^RAN (\S+)$", r.stdout, re.M))
            for _, c, files in single:
                if runs_on(c, row):
                    ran.update(files)
        want = Counter(listed)
        for _, c, files in single:
            if "runner.os" not in c or "'%s'" % SYSTEMS[system] in c:
                want.update(files)
        for f in sorted(set(want) | set(ran)):
            if ran[f] != 1:
                bad.append("%s: %s runs once -- got %d" % (system, f, ran[f]))
    return bad, len(listed) + sum(len(f) for _, _, f in single)


if not SH:
    print("NOT RUN, NOT ARMED: no sh on this machine")
    sys.exit(77)
with open(CHECKS, encoding="utf-8") as fh:
    TEXT = fh.read()
failures, looked = problems(TEXT)
if not looked:
    failures.append("test files looked at -- got 0")
if not failures:
    row2 = re.search(r"^ +- \{ os: windows-latest, part: 2.*\n", TEXT, re.M).group(0)
    part1 = re.search(r"^ +if: .*matrix\.part == 1.*\n", TEXT, re.M).group(0)
    for label, planted in (("no row for part 2", TEXT.replace(row2, "")), ("a row given twice", TEXT.replace(row2, row2 * 2)),
                           ("a step in a part no row has", TEXT.replace(part1, part1.replace("part == 1", "part == 9"), 1)),
                           ("a step given the wrong part", TEXT.replace("PART: ${{ matrix.part }}", "PART: ${{ matrix.parts }}")),
                           ("an `if` of another form", TEXT.replace(part1, "        if: false\n", 1)),
                           ("a system that is none", TEXT.replace("runner.os == 'Windows' && matrix.part", "runner.os == 'Win' && matrix.part", 1)),
                           ("a row of another form", TEXT.replace(row2, row2 + row2.rstrip() + " # again\n")),
                           ("a file the step passes over", TEXT.replace(STEP + "\n", STEP + "\n", 1).replace('python "$t" ||', '[ "$n" -eq 3 ] || python "$t" ||'))):
        if planted == TEXT or not problems(planted)[0]:
            failures.append("control: %s is found -- got nothing" % label)
for f in failures:
    print("FAIL %s" % f)
if failures:
    sys.exit(1)
print("ok: %d test files of the portable job, each in one part on each system" % looked)
