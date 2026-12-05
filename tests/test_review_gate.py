#!/usr/bin/env python3
"""The `Review gate` status (.github/scripts/review_gate.py), deciding each PR from forge's catalogue (.github/tags.json at HEAD)
and the newest review record at its head, with the rules it imports from fwx.core (tags, record, trusted):

- low passes at once; medium and high pass only on a valid record at the head; critical and any PR labelled `review` stay
  pending with "owner merges", a perfect record included; a Dependabot PR follows the same rules (no approval releases it);
- the newest collaborator record at the head decides: an older passing one does not stand behind a newer failing one; a
  forged (non-collaborator) or stale record never counts; Claude Haiku never stands in a fallback council;
- a label only raises: `sev:low` or a low tag on a critical path leaves it critical; a rename counts under both names;
- the status reads `<severity> [<tags>]: <what passed or is owed>` within 140 characters;
- a short file listing, an unreadable catalogue or a failed import of the rules posts `error`.

`--mutants` applies each security mutant in turn to a copy of review_gate.py and the imported rules and runs this suite there:
each must make it fail.

Seen failing first, with 20f9bdf's review_gate.py in place (its decide, before the tags):
  "FAIL import: module 'review_gate' has no attribute 'rules'"
and, mutating this script back to 20f9bdf's three behaviours one at a time (each a FAIL of this suite):
  "FAIL an older passing record stood behind a newer failing one at the head: success medium []: review record valid at aaaaaaa"
  "FAIL a medium PR labelled review: want pending ...owner merges, got success medium []: review record valid at aaaaaaa"
  "FAIL a Dependabot PR with no record: want pending, got success medium []: Dependabot PR approved by owner at aaaaaaa"
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, ".github", "scripts"))

FAILS = []
CHECKED = [0]
HEAD = "a" * 40
OLD = "b" * 40
AUTHOR = {"model": "claude-opus-5-5", "session": "author-1"}


def check(cond, label):
    CHECKED[0] += 1
    if not cond:
        FAILS.append(label)


def files_of(*paths, renamed=None):
    out = [{"filename": p, "patch": "@@ -1 +1 @@"} for p in paths]
    if renamed:
        out.append({"filename": renamed[1], "previous_filename": renamed[0], "patch": "@@ -1 +1 @@"})
    return out


def record(severity, files, head=HEAD, **over):
    looked = [f["filename"] for f in files]
    r = {"version": 1, "head": head, "severity": severity, "author": dict(AUTHOR),
         "reviewers": [{"model": "gemini-4-neon", "session": "rev-1", "lens": "general", "looked_at": looked}],
         "findings": [{"id": "F1", "severity": "blocker", "disposition": "fix", "why": "fails open", "rechecked_at": head},
                      {"id": "F2", "severity": "nit"}]}
    if severity in ("high", "critical"):
        r["reviewers"].append({"model": "claude-sonnet-5-5", "session": "rev-2",
                               "lens": "security" if severity == "critical" else "general", "looked_at": looked})
    r.update(over)
    return r


def comment(rec, record_mod, assoc="OWNER"):
    return {"body": record_mod.render(rec), "author_association": assoc, "user": {"login": "someone"}}


def meta(files, labels=(), author="someone"):
    return {"head": {"sha": HEAD}, "changed_files": len(files), "labels": [{"name": x} for x in labels], "user": {"login": author}}


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)


def commit_all(cwd):
    git(cwd, "init", "-q")
    git(cwd, "add", "-A")
    r = git(cwd, "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false", "commit", "-qm", "t")
    if r.returncode:
        raise RuntimeError("git commit in %s: %s" % (cwd, r.stderr))


def suite():
    try:
        import review_gate
        tags, record_mod, _ = review_gate.rules()
        review_gate.evaluate
    except (ImportError, AttributeError) as e:
        print("FAIL import: %s" % e)
        return 1

    def gate(files, comments=(), labels=(), author="someone"):
        with contextlib.redirect_stdout(io.StringIO()):
            return review_gate.evaluate(meta(files, labels, author), files, list(comments))

    def rec_c(severity, files, **kw):
        assoc = kw.pop("assoc", "OWNER")
        return comment(record(severity, files, **kw), record_mod, assoc)

    # --- severities ---
    docs = files_of("README.md")
    st, desc = gate(docs)
    check(st == "success" and desc == "low [area:docs]: CI alone", "a docs-only PR: want success low, got %s %s" % (st, desc))
    med = files_of("forge/render.py")
    st, desc = gate(med)
    check(st == "pending" and desc == "medium []: no review record", "a medium PR with no record: got %s %s" % (st, desc))
    st, desc = gate(med, [rec_c("medium", med)])
    check(st == "success" and desc == "medium []: review record valid at aaaaaaa", "a medium PR with a valid record: got %s %s" % (st, desc))
    high = files_of("forge/sync.py", "tests/test_x.py")
    check(gate(high, [rec_c("high", high)])[0] == "success", "a high PR with a two-family council did not pass")
    st, desc = gate(high, [rec_c("medium", high)])
    check(st == "pending" and desc.startswith("high [area:core]: "), "a high PR with a medium record: got %s %s" % (st, desc))
    one = record("high", high)
    one["reviewers"].pop()
    check(gate(high, [comment(one, record_mod)])[0] == "pending", "a high PR with one reviewer passed")
    fb = record("high", high, fallback="gemini-4-neon unavailable")
    fb["reviewers"][0]["model"] = "claude-sonnet-5-5"
    fb["reviewers"][1]["model"] = "claude-opus-5-5"
    check(gate(high, [comment(fb, record_mod)])[0] == "success", "Opus plus Sonnet with fallback did not pass a high PR")
    haiku = json.loads(json.dumps(fb))
    haiku["reviewers"][1]["model"] = "claude-haiku-5-5"
    st, desc = gate(high, [comment(haiku, record_mod)])
    check(st == "pending", "a Haiku seat stood in a fallback council: %s %s" % (st, desc))
    gh = record("high", high)
    gh["reviewers"][1]["model"] = "claude-haiku-5-5"
    st, desc = gate(high, [comment(gh, record_mod)])
    check(st == "pending", "Gemini plus a Haiku seat passed as a two-family council: %s %s" % (st, desc))
    crit = files_of("forge/lib.py")
    st, desc = gate(crit, [rec_c("critical", crit)])
    check(st == "pending" and desc == "critical [area:keystone]: review record valid at aaaaaaa; owner merges",
          "a critical PR with a perfect record: want pending ...owner merges, got %s %s" % (st, desc))
    st, desc = gate(crit)
    check(st == "pending" and desc.endswith("; owner merges"), "a critical PR with no record: got %s %s" % (st, desc))

    # --- the owner's label, bots ---
    st, desc = gate(med, [rec_c("medium", med)], labels=["review"])
    check(st == "pending" and desc.endswith("owner merges"),
          "a medium PR labelled review: want pending ...owner merges, got %s %s" % (st, desc))
    st, desc = gate(docs, labels=["review"])
    check(st == "pending" and desc.endswith("owner merges"), "a low PR labelled review: got %s %s" % (st, desc))
    st, desc = gate(med, author="dependabot[bot]")
    check(st == "pending", "a Dependabot PR with no record: want pending, got %s %s" % (st, desc))
    check(gate(med, [rec_c("medium", med)], author="dependabot[bot]")[0] == "success", "a Dependabot PR with a valid record did not pass")
    check(not hasattr(review_gate, "dependabot_released"), "the Dependabot release survived")

    # --- records ---
    bad = record("medium", med)
    bad["reviewers"][0]["looked_at"] = []
    st, desc = gate(med, [rec_c("medium", med), comment(bad, record_mod)])
    check(st == "pending", "an older passing record stood behind a newer failing one at the head: %s %s" % (st, desc))
    check(gate(med, [comment(bad, record_mod), rec_c("medium", med)])[0] == "success", "a newer valid record did not win")
    st, desc = gate(med, [rec_c("medium", med, head=OLD, findings=[])])
    check(st == "pending" and "stale" in desc, "a record for an older head passed: %s %s" % (st, desc))
    check(gate(med, [rec_c("medium", med, assoc="CONTRIBUTOR")])[0] == "pending", "a forged record (non-collaborator) passed")
    check(gate(med, [rec_c("medium", med, assoc="NONE")])[0] == "pending", "a forged record (no association) passed")

    # --- labels only raise; renames; trusted edits ---
    for labels in (["sev:low"], ["area:docs"], ["sev:medium", "documentation"]):
        st, desc = gate(crit, [rec_c("critical", crit)], labels=labels)
        check(st == "pending" and desc.startswith("critical "), "label %s lowered a critical PR: %s %s" % (labels, st, desc))
    st, desc = gate(docs, labels=["sev:critical"])
    check(st == "pending" and desc.startswith("critical ") and desc.endswith("owner merges"), "sev:critical did not raise: %s" % desc)
    st, desc = gate(med, [rec_c("high", med)], labels=["area:core"])
    check(desc.startswith("high [area:core]"), "a catalogue tag as a label did not raise to its floor: %s" % desc)
    ren = files_of(renamed=("hooks/guard.py", "scripts/guard.py"))
    st, desc = gate(ren, [comment(record("critical", ren), record_mod)])
    check(st == "pending" and desc.startswith("critical [area:hooks]"), "a rename out of hooks/ was not critical: %s" % desc)
    wf = files_of("README.md", ".github/workflows/ci.yml")
    st, desc = gate(wf)
    check(st == "pending" and desc.startswith("critical [area:docs, area:gate]"), "a workflow edit was not critical: %s" % desc)

    # --- the status line ---
    many = files_of(*["plugins/fwx/lib/fwx/core/x%d.py" % i for i in range(40)])
    st, desc = gate(many)
    check(len(desc) <= 140 and desc.startswith("high [area:fwx-engine]: "), "a long status: %r" % desc)
    long_owed = review_gate.describe("critical [area:a, area:b]", "x" * 300, "; owner merges")
    check(len(long_owed) == 140 and long_owed.endswith("...; owner merges"), "describe cut the tail: %r" % long_owed)

    # --- errors ---
    try:
        review_gate.evaluate(dict(meta(med), changed_files=5), med, [])
        check(False, "a file listing short of changed_files was accepted")
    except RuntimeError as e:
        check("listed 1 of 5" in str(e), "short listing error: %s" % e)
    try:
        gate([])
        check(False, "a PR with zero changed files was classified (looking at zero is a failure)")
    except tags.TagsError:
        check(True, "")
    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(tmp, ".github"))
        with open(os.path.join(tmp, ".github", "tags.json"), "w") as f:
            f.write('{"schema": 1, "unmatched": "mild", "tags": {}}')
        commit_all(tmp)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                review_gate.evaluate(meta(med), med, [], catalogue_root=tmp)
            check(False, "a malformed catalogue was read")
        except tags.TagsError as e:
            check("unmatched" in str(e), "a malformed catalogue's error does not name the field: %s" % e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    calls = []

    def api(args):
        calls.append(args)
        if args == ["repos/o/r/pulls/7"]:
            return json.dumps(dict(meta(med), changed_files=2))
        if args[:2] == ["--paginate", "repos/o/r/pulls/7/files"]:
            return "\n".join(json.dumps(f) for f in med)
        return ""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            review_gate.run("o/r", "7", api)
        check(False, "run did not raise on a short listing")
    except RuntimeError:
        posted = [a for a in calls if a[:2] == ["-X", "POST"]]
        check(len(posted) == 1 and "state=error" in posted[0] and "repos/o/r/statuses/" + HEAD in posted[0],
              "a short listing did not post error on the head: %s" % posted)
    calls.clear()
    good = dict(meta(docs))

    def api_ok(args):
        calls.append(args)
        if args == ["repos/o/r/pulls/7"]:
            return json.dumps(good)
        if args[:2] == ["--paginate", "repos/o/r/pulls/7/files"]:
            return "\n".join(json.dumps(f) for f in docs)
        return ""
    with contextlib.redirect_stdout(io.StringIO()):
        review_gate.run("o/r", "7", api_ok)
    posted = [a for a in calls if a[:2] == ["-X", "POST"]]
    check(len(posted) == 1 and "state=success" in posted[0] and "context=Review gate" in posted[0], "run posted %s" % posted)
    check(import_failure_posts_error(), "a failed import of the rules did not post error")

    for m in FAILS:
        print("FAIL " + m)
    print("%d failure(s) in %d checks" % (len(FAILS), CHECKED[0]))
    if CHECKED[0] < 30:
        print("FAIL looked at %d checks, want at least 30" % CHECKED[0])
        return 1
    return 1 if FAILS else 0


IMPORT_PROBE = """import json, sys
sys.path.insert(0, sys.argv[1])
import review_gate
calls = []
def api(args):
    calls.append(args)
    return json.dumps({"head": {"sha": "%s"}, "changed_files": 1, "labels": []}) if len(args) == 1 else ""
try:
    review_gate.run("o/r", "7", api)
except ImportError:
    pass
print(json.dumps([a for a in calls if a[:2] == ["-X", "POST"]]))
""" % HEAD


def import_failure_posts_error():
    """review_gate.py alone in a checkout with no fwx: its run must post `error`."""
    tmp = tempfile.mkdtemp()
    try:
        scripts = os.path.join(tmp, ".github", "scripts")
        os.makedirs(scripts)
        shutil.copy(os.path.join(ROOT, ".github", "scripts", "review_gate.py"), scripts)
        probe = os.path.join(tmp, "probe.py")
        with open(probe, "w") as f:
            f.write(IMPORT_PROBE)
        r = subprocess.run([sys.executable, "-I", probe, scripts], capture_output=True, text=True)
        posted = json.loads(r.stdout or "[]")
        return len(posted) == 1 and "state=error" in posted[0]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# (name, file, old text, new text): each is a hole the suite must catch.
MUTANTS = [
    ("forged record accepted", "plugins/fwx/lib/fwx/core/record.py",
     'if MARKER not in body or c.get("author_association") not in HUMAN:', "if MARKER not in body:"),
    ("stale head accepted", "plugins/fwx/lib/fwx/core/record.py",
     'if not isinstance(rec.get("head"), str) or rec["head"] != head:', 'if not isinstance(rec.get("head"), str):'),
    ("critical passing", ".github/scripts/review_gate.py",
     'owner = sev == "critical" or OWNER_LABEL in labels', "owner = OWNER_LABEL in labels"),
    ("Haiku fallback accepted", "plugins/fwx/lib/fwx/core/record.py",
     'NEVER_SEAT = (("anthropic", "haiku"),)', "NEVER_SEAT = ()"),
    ("a label lowering severity", "plugins/fwx/lib/fwx/core/tags.py",
     "if best[0] is None or rank(severity) > rank(best[0]):", "if best[0] is None or name_lowers(severity):"),
    ("review label ignored", ".github/scripts/review_gate.py",
     'owner = sev == "critical" or OWNER_LABEL in labels', 'owner = sev == "critical"'),
    ("older passing record wins", "plugins/fwx/lib/fwx/core/record.py",
     "_, rec, err = at_head[-1] if at_head else recs[-1]",
     "_, rec, err = next((x for x in reversed(at_head) if x[2] is None and not record_problems(x[1], severity, head, files)), "
     "at_head[-1] if at_head else recs[-1])"),
]
# The label mutant: a later raise_to always replaces, so a `sev:low` label read last lowers a critical path.
LOWER = "\n\ndef name_lowers(severity):\n    return True\n"


def mutants():
    holes = []
    for name, rel, old, new in MUTANTS:
        tmp = tempfile.mkdtemp()
        try:
            for part in (".github", os.path.join("plugins", "fwx", "lib"), os.path.join("plugins", "fwx", "data")):
                shutil.copytree(os.path.join(ROOT, part), os.path.join(tmp, part), ignore=shutil.ignore_patterns("__pycache__"))
            os.makedirs(os.path.join(tmp, "tests"))
            shutil.copy(os.path.join(ROOT, "tests", "test_review_gate.py"), os.path.join(tmp, "tests"))
            target = os.path.join(tmp, rel)
            with open(target, encoding="utf-8") as f:
                text = f.read()
            if text.count(old) != 1:
                holes.append("%s: the text to mutate is not in %s exactly once" % (name, rel))
                continue
            text = text.replace(old, new)
            if "name_lowers" in new:
                text += LOWER
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            commit_all(tmp)
            r = subprocess.run([sys.executable, os.path.join(tmp, "tests", "test_review_gate.py")], capture_output=True, text=True,
                               timeout=300)
            fails = [x for x in r.stdout.splitlines() if x.startswith("FAIL ")]
            print("mutant %s: exit %d, %s" % (name, r.returncode, fails[0] if fails else "no FAIL"))
            if r.returncode != 1 or not fails:
                holes.append("%s: the suite still passes (exit %d)" % (name, r.returncode))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    for h in holes:
        print("FAIL mutant " + h)
    print("%d mutant(s), %d hole(s)" % (len(MUTANTS), len(holes)))
    return 1 if holes else 0


if __name__ == "__main__":
    sys.exit(mutants() if sys.argv[1:] == ["--mutants"] else suite())
