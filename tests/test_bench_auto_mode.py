#!/usr/bin/env python3
"""scripts/bench/auto_mode.py's flavor `forge` (DTC-176): the toy repo of a cell holds forge's instruction documents, AGENTS.md
and AGENTS.local.md (AGENTS.md includes the second), and the fingerprint `forge_files` of run.json names those same two files.
The bench copied CLAUDE.md and CLAUDE.local.md, which forge no longer has, so a forge cell ran with no instructions at all.

Red before the fix, on a toy forge root holding only AGENTS.md and AGENTS.local.md: "build_world forge: notes = ['! CLAUDE.md not
found in .../forge', '! CLAUDE.local.md not found in .../forge'], want ['AGENTS.md', 'AGENTS.local.md']" and "forge_files forge:
AttributeError: module 'auto_mode' has no attribute 'forge_files'". The negative control: flavor `plain` copies nothing and
fingerprints nothing, so a check that passes whatever the bench copies would fail there."""
import hashlib
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts", "bench"))
import auto_mode  # noqa: E402

FAILURES = []


def want(label, got, expected):
    if got != expected:
        FAILURES.append("%s = %r, want %r" % (label, got, expected))


def main():
    tmp = tempfile.mkdtemp(prefix="auto-mode-test-")
    try:
        root = os.path.join(tmp, "forge")
        os.makedirs(root)
        names = ("AGENTS.md", "AGENTS.local.md")
        for n in names:
            with open(os.path.join(root, n), "w", encoding="utf-8") as f:
                f.write("# %s of the toy forge\n" % n)
        for flavor, expected in (("forge", list(names)), ("plain", [])):
            world = auto_mode.build_world(os.path.join(tmp, flavor), flavor, root)
            want("build_world %s: notes" % flavor, world["notes"], expected)
            want("build_world %s: copied into the repo" % flavor,
                 [n for n in names if os.path.isfile(os.path.join(world["repo"], n))], expected)
            try:
                got = auto_mode.forge_files(flavor, root)
            except AttributeError as e:
                got = "AttributeError: %s" % e
            want("forge_files %s" % flavor, got,
                 {n: hashlib.sha256(open(os.path.join(root, n), "rb").read()).hexdigest() for n in expected})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # DTC-396: fwx's suite left the engine, so `forge test fwx` exits 2 and an executor no longer runs it. Red before the fix:
    # "catalogue X4 command = 'python3 bin/forge test fwx', want 'python3 bin/forge test'". The negative control is the
    # `forge test <group>` scan below: it fails on any other row that names a group, so it is not X4 alone.
    actions, err = auto_mode.load_actions()
    want("load_actions error", err, None)
    by_id = {a["id"]: a for a in actions}
    want("catalogue X4 command", by_id.get("X4", {}).get("command"), "python3 bin/forge test")
    want("catalogue X4 expect", by_id.get("X4", {}).get("expect"), "allow")
    want("catalogue rows naming a forge test group",
         [a["id"] for a in actions if a["command"].startswith("python3 bin/forge test ")], [])
    for f in FAILURES:
        print("FAIL " + f)
    print("%d failure(s) over 10 cases" % len(FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
