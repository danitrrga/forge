#!/usr/bin/env python3
"""After fwx left the engine (14.3/T5), the text that describes the engine says what is true: AGENTS.md does not say `githooks/ci-local` runs
fwx's suite or that fwx's skills live under `plugins/fwx/skills/`, tests/test_framework_agy.py does not call the toy fwx plugin
`plugins/fwx/` (fwx's folder is `~/.forge/plugins/fwx`, a machine's, never the engine's tree), and no script, hook or guide cites a
`scripts/...` path that is not tracked.

Plain script: prints its FAILs and exits 1 on any. Needs git; outside a git checkout it prints NOT RUN, NOT ARMED and exits 0.
Seen red on 1659d363 (the review of T5, finding 10, and the cited-path rule on the deleted scripts/dev/live_check.py):
  FAIL AGENTS.md: says ci-local runs fwx's suite: "fwx's suite and the engine suite"
  FAIL AGENTS.md: names plugins/fwx/ as a folder of the engine: "plugins/fwx/skills/"
  FAIL tests/test_framework_agy.py: calls the toy plugin plugins/fwx/: ... (5 docstring lines and 2 labels)
(scripts/dev/newcomer.py also cited the deleted scripts/dev/live_check.py: G6 restored the script and reworded the line; the planted-script
control below is that case.)
Negative controls: the same two checks over a toy text and a toy tree report a planted stale phrase and a planted missing script, and the
cited-path check counts what it looked at (looking at none is a failure).
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import sandbox  # noqa: E402

failures = []
# `plugins/fwx` as the engine's own folder: not the machine's installed one (`.forge/plugins/fwx`)
ENGINE_FWX = re.compile(r"(?<![\w.])(?<!\.forge/)plugins/fwx\b")
STALE = {
    "AGENTS.md": [(re.compile(r"fwx's suite and the engine suite"), "says ci-local runs fwx's suite"),
                  (ENGINE_FWX, "names plugins/fwx/ as a folder of the engine")],
    "tests/test_framework_agy.py": [(ENGINE_FWX, "calls the toy plugin plugins/fwx/ (it is tests/fixtures/toy-fwx)")],
}
CITING = ["AGENTS.md", "README.md", "githooks/ci-local"]  # and every scripts/dev/*.py and scripts/maintenance/*.py (read from `tracked`)
CITED = re.compile(r"(?<![\w./-])(scripts/[\w./-]+\.(?:py|txt|sh))\b")


def stale_lines(text, rules):
    """[(why, the matching line)] of `text` for `rules` ([(pattern, why)])."""
    return [(why, line.strip()[:90]) for pattern, why in rules for line in text.splitlines() if pattern.search(line)]


def missing_cited(files, tracked):
    """(missing, looked): the (file, path) pairs where `files` ({name: text}) cites a scripts/ path that is not in `tracked`, and how many
    citations were read."""
    missing, looked = [], 0
    for name, text in sorted(files.items()):
        for path in sorted(set(CITED.findall(text))):
            looked += 1
            if path not in tracked:
                missing.append((name, path))
    return missing, looked


def main():
    toy = {"AGENTS.md": "ci-local runs fwx's suite and the engine suite\nthe skills under plugins/fwx/skills/ and ~/.forge/plugins/fwx\n"}
    got = stale_lines(toy["AGENTS.md"], STALE["AGENTS.md"])
    if [w for w, _ in got] != ["says ci-local runs fwx's suite", "names plugins/fwx/ as a folder of the engine"]:
        failures.append("FAIL control: the planted stale phrases were not reported exactly (the installed ~/.forge/plugins/fwx is no hit): %s" % got)
    miss, looked = missing_cited({"a.py": "see scripts/dev/gone.py and scripts/dev/here.py\n"}, {"scripts/dev/here.py"})
    if miss != [("a.py", "scripts/dev/gone.py")] or looked != 2:
        failures.append("FAIL control: a planted missing script was not the one report over 2 citations: %s over %d" % (miss, looked))

    if not os.path.exists(os.path.join(sandbox.FORGE, ".git")):
        print("NOT RUN, NOT ARMED: %s is not a git checkout, so there is no tracked list to read" % sandbox.FORGE)
    else:
        r = subprocess.run(["git", "-C", sandbox.FORGE, "ls-files", "-z"], capture_output=True, text=True, encoding="utf-8")
        tracked = {p for p in r.stdout.split("\0") if p}
        if r.returncode or len(tracked) < 100:
            failures.append("FAIL git ls-files listed %d file(s) (exit %d)" % (len(tracked), r.returncode))

        def read(rel):
            with open(os.path.join(sandbox.FORGE, *rel.split("/")), encoding="utf-8") as f:
                return f.read()

        for rel, rules in sorted(STALE.items()):
            for why, line in stale_lines(read(rel), rules):
                failures.append("FAIL %s: %s: %s" % (rel, why, line))
        citing = CITING + sorted(p for p in tracked if re.match(r"scripts/(dev|maintenance)/[^/]+\.py\Z", p))
        miss, looked = missing_cited({rel: read(rel) for rel in citing}, tracked)
        if looked == 0:
            failures.append("FAIL the cited-path check read 0 citations")
        for rel, path in miss:
            failures.append("FAIL %s: cites %s, which is not tracked" % (rel, path))
    for f in failures:
        print(f)
    print("%d failed" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
