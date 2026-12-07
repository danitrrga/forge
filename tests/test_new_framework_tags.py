#!/usr/bin/env python3
"""12.5 T1: `forge new NAME --framework` gives the project its own editable tag catalogue: `.github/tags.json`, a copy of fwx's default
(plugins/fwx/data/tags.default.json) written after the project file, only when the project has none. The dry-run shows the line and
writes nothing; without --framework no `.github` is made. Everything runs in a toy world of tests/test_new.py (World): nothing real is touched.

Seen failing first, on the code before forge/new.py wrote the file:
  FAIL --framework --apply: the project has no .github/tags.json: ['.claude', '.git', '.gitignore', 'README.md']
Controls (a world whose forge/new.py has one line changed; each must be caught by the case named):
  the file written even when one exists:  FAIL write_tags over an existing .github/tags.json changed it
  no check that the default is readable:   FAIL a missing default catalogue was not refused
  --framework not required for the write:  FAIL a project without --framework got .github/tags.json
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
import test_new as tn  # noqa: E402

DEFAULT = os.path.join(sandbox.FORGE, "plugins", "fwx", "data", "tags.default.json")
looked = [0]


def world(tag, with_default=True, mutate=()):
    w = tn.World(tag, mutate=mutate, framework=True)  # World copies the default catalogue into its engine copy (sandbox.SPARE leaves plugins/ out)
    if not with_default:
        os.unlink(w.path("plugins", "fwx", "data", "tags.default.json"))
    return w


def default_bytes():
    with open(DEFAULT, "rb") as fh:
        return fh.read()


def case_made(w):
    bad = []
    looked[0] += 1
    before = w.fingerprint()
    code, out = w.forge("new", "demo", "--stack", "node", "--framework")
    if code != 0 or w.fingerprint() != before or ".github/tags.json" not in out:
        bad.append("dry-run: exit %d, tree changed %s, names .github/tags.json %s" % (code, w.fingerprint() != before, ".github/tags.json" in out))
    code, out = w.forge("new", "demo", "--stack", "node", "--framework", "--apply")
    if code != 0:
        return bad + ["--framework --apply: exit %d: %s" % (code, tn.tail(out, 5))]
    path = os.path.join(w.project("demo"), ".github", "tags.json")
    if not os.path.isfile(path):
        return bad + ["--framework --apply: the project has no .github/tags.json: %s" % sorted(os.listdir(w.project("demo")))]
    with open(path, "rb") as fh:
        if fh.read() != default_bytes():
            bad.append("the project's .github/tags.json is not fwx's default, byte for byte")
    if sorted(os.listdir(os.path.join(w.project("demo"), ".github"))) != ["tags.json"]:
        bad.append(".github holds more than tags.json")
    code, out = w.forge("new", "plain", "--stack", "node", "--apply")
    if code != 0:
        bad.append("plain --apply: exit %d" % code)
    elif os.path.lexists(os.path.join(w.project("plain"), ".github")):
        bad.append("a project without --framework got .github/tags.json")
    return bad


def case_existing(w):
    """write_tags leaves a file that exists byte-identical (a configuration the project already edited)."""
    looked[0] += 1
    target = os.path.join(w.top, "existing")
    os.makedirs(os.path.join(target, ".github"))
    mine = b'{"schema": 1, "tags": {}}\r\n'
    path = os.path.join(target, ".github", "tags.json")
    with open(path, "wb") as fh:
        fh.write(mine)
    code = "import sys; from forge import new; sys.exit(0 if new.write_tags([], sys.argv[1], 'changed') is False else 3)"
    r = subprocess.run([sys.executable, "-c", code, target], cwd=w.root, env=dict(w.env, PYTHONPATH=w.root), capture_output=True, text=True)
    with open(path, "rb") as fh:
        kept = fh.read() == mine
    if r.returncode != 0 or not kept:
        return ["write_tags over an existing .github/tags.json changed it (exit %d, kept %s): %s" % (r.returncode, kept, tn.tail(r.stderr, 3))]
    return []


def case_missing(w):
    looked[0] += 1
    before = w.fingerprint()
    code, out = w.forge("new", "demo", "--stack", "node", "--framework", "--apply")
    if code != 2 or "tags.default.json" not in out or w.fingerprint() != before:
        return ["a missing default catalogue was not refused (exit %d, tree changed %s): %s" % (code, w.fingerprint() != before, tn.tail(out, 3))]
    return []


def run_case(tag, fn, **kw):
    w = world(tag, **kw)
    try:
        return w.anchors_missing or fn(w)
    finally:
        w.close()


def main():
    failures = []
    for f in run_case("tags", case_made):
        failures.append("real: " + f)
    for f in run_case("tagsx", case_existing):
        failures.append("real: " + f)
    for f in run_case("tagsm", case_missing, with_default=False):
        failures.append("real: " + f)
    new = os.path.join("forge", "new.py")
    for name, fn, kw, mutate, must in (
            ("overwrite an existing file", case_existing, {}, [(new, "    if os.path.lexists(path):\n        return False\n    folder", "    folder")],
             "write_tags over an existing"),
            ("no readable-default check", case_missing, {"with_default": False},
             [(new, "    if not isinstance(doc, dict):\n        raise ValueError(\"%s is missing", "    if False:\n        raise ValueError(\"%s is missing")], "missing default catalogue was not refused"),
            ("written without --framework", case_made, {}, [(new, "                if a.framework:\n                    write_tags(undo, target, tags)", "                if True:\n                    write_tags(undo, target, tags_text())")],
             "without --framework got")):
        got = run_case("tagsc", fn, mutate=mutate, **kw)
        looked[0] += 1
        print("control %-30s -> %s" % (name, (got[0] if got else "NOT SEEN FAILING")[:100]))
        if not any(must in g for g in got):
            failures.append("control %s: not caught by a case naming %r (got %s)" % (name, must, got[:2]))
    if looked[0] < 6:
        failures.append("looked at %d cases, want at least 6" % looked[0])
    for f in failures:
        print("FAIL " + f)
    print("%d case(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup(bool(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
