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
- one status per head commit: every open PR into the default branch at that head counts (labels and files united, records
  ordered by created_at), so a duplicate PR without the `review` label cannot post success on a head another PR holds;
- only an open PR into the default branch is judged, checked again right before the post (a retarget or a close mid-run posts
  nothing) (a stacked or closed PR gets nothing posted: a status keys on the head
  SHA), and nothing is posted when the head moved while deciding; the `review` label ignores case;
- every file of the checkout the gate imports is critical [area:gate], and a module planted in plugins/fwx/lib never stands in
  for the standard library (fwx's folder is appended to the import path).

The council's round on PR 366 was seen failing first (12 failures in 54 checks), among them:
  "FAIL a stacked PR (base b1): the gate posted [[... 'state=success' ...]], want nothing"
  "FAIL plugins/fwx/lib/fwx/__init__.py runs inside the gate: want critical [area:gate], got medium []"
  "FAIL a module planted in plugins/fwx/lib shadowed the standard library inside the gate"
  "FAIL a medium PR labelled Review: want pending ...owner merges, got success medium []"
  "FAIL the head moved before the post (a force-push): the gate posted [[...]], want nothing"

The second security pass (one status per head commit) was seen failing first (6 failures in 62 checks), among them the bypass:
  "FAIL PR 101 at a head PR 100 (labelled review) shares: want pending ...owner merges, posted [[... 'state=success' ...
   'description=medium []: review record valid at aaaaaaa']]"
  "FAIL a newer failing record on PR 100 did not override an older passing one on 101: [[... 'state=success' ...]]"
  "FAIL the PR was retargeted to b1 while deciding: the gate posted [[... 'state=success' ...]], want nothing"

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
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


class Variant:
    """One copy of the gate script and the checkout layout it runs in: `root` is the checkout's root inside forge's tree, `script_dir`
    and `lib_dir` are relative to it (fwx's package sits at lib/ in fwx's own repository, at plugins/fwx/lib in forge's)."""

    def __init__(self, key, root, script_dir, lib_dir):
        self.key, self.root, self.script_dir, self.lib_dir = key, root, script_dir, lib_dir
        self.script = os.path.join(root, *script_dir.split("/"), "review_gate.py")
        self.label = os.path.relpath(self.script, ROOT).replace(os.sep, "/")


# The gate still in forge's .github/ (until fwx's repository holds the only one) and the copy that moves to fwx's repository: both
# must judge the same fixture PRs to the same statuses.
VARIANTS = [Variant("forge", ROOT, ".github/scripts", "plugins/fwx/lib"),
            Variant("fwx", os.path.join(ROOT, "plugins", "fwx"), "gate", "lib")]
CURRENT = [VARIANTS[0]]

FAILS = []
CHECKED = [0]
HEAD = "a" * 40
OLD = "b" * 40
AUTHOR = {"model": "claude-opus-5-5", "session": "author-1"}


def check(cond, label):
    CHECKED[0] += 1
    if not cond:
        FAILS.append("[%s] %s" % (CURRENT[0].label, label))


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


def meta(files, labels=(), author="someone", base="master", state="open"):
    return {"head": {"sha": HEAD}, "changed_files": len(files), "labels": [{"name": x} for x in labels], "user": {"login": author},
            "base": {"ref": base}, "state": state}


def fake_gh(prs, default="master", after=None):
    """(api, calls): GitHub as `gh api` would answer for repo o/r holding `prs`, [(number, meta, files, comments)]. The open-PR
    listing is filtered as GitHub filters it (state open, base default); from its second read on, a PR shows `after[number]`."""
    calls, reads = [], {}
    by = {str(n): (dict(m, number=n), f, c) for n, m, f, c in prs}

    def now(n):
        m = by[n][0]
        return dict(m, **(after or {}).get(int(n), {})) if reads.get(n, 0) > 1 else m

    def api(args):
        calls.append(args)
        if args == ["repos/o/r"]:
            return json.dumps({"default_branch": default})
        if len(args) == 1 and args[0].startswith("repos/o/r/pulls/") and args[0][16:] in by:
            n = args[0][16:]
            reads[n] = reads.get(n, 0) + 1
            return json.dumps(now(n))
        if args[:1] == ["--paginate"] and args[1].startswith("repos/o/r/pulls?"):
            return "\n".join(json.dumps(m) for m, _, _ in by.values() if m["state"] == "open" and m["base"]["ref"] == default)
        for n, (_, f, c) in by.items():
            if args[:2] == ["--paginate", "repos/o/r/pulls/%s/files" % n]:
                return "\n".join(json.dumps(x) for x in f)
            if args[:2] == ["--paginate", "repos/o/r/issues/%s/comments" % n]:
                return "\n".join(json.dumps(x) for x in c)
        return ""
    return api, calls


def fake_api(pr, files, default="master", head_after=HEAD):
    """fake_gh with PR 7 alone; its second read shows `head_after`."""
    return fake_gh([(7, pr, files, [])], default, {7: {"head": {"sha": head_after}}})


def posts(calls):
    return [a for a in calls if a[:2] == ["-X", "POST"]]


def run_quiet(review_gate, api, pr="7"):
    with contextlib.redirect_stdout(io.StringIO()):
        return review_gate.run("o/r", pr, api)


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)


def commit_all(cwd):
    git(cwd, "init", "-q")
    git(cwd, "add", "-A")
    r = git(cwd, "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false", "commit", "-qm", "t")
    if r.returncode:
        raise RuntimeError("git commit in %s: %s" % (cwd, r.stderr))


def load(variant):
    """The variant's script as a module of its own name, imported from its file."""
    name = "review_gate_" + variant.key
    spec = importlib.util.spec_from_file_location(name, variant.script)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def suite():
    status = 0
    for v in VARIANTS:
        CURRENT[0] = v
        # Each script finds fwx by its own import path: what an earlier one imported must not stand in for it.
        for name in [m for m in sys.modules if m == "fwx" or m.startswith("fwx.")]:
            del sys.modules[name]
        path = list(sys.path)
        status |= suite_of(v)
        sys.path[:] = path
    for m in FAILS:
        print("FAIL " + m)
    print("%d failure(s) in %d checks" % (len(FAILS), CHECKED[0]))
    if CHECKED[0] < 30 * len(VARIANTS):
        print("FAIL looked at %d checks, want at least %d" % (CHECKED[0], 30 * len(VARIANTS)))
        return 1
    return 1 if FAILS or status else 0


def suite_of(v):
    try:
        review_gate = load(v)
        tags, record_mod, _ = review_gate.rules()
        review_gate.evaluate
    except (ImportError, AttributeError) as e:
        FAILS.append("[%s] import: %s" % (v.label, e))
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

    # --- a seat read at an earlier head passes only beside a recheck at the head that read what it lacks ---
    # (control of the "recheck requirement dropped" and "recheck counted toward the council" mutants)
    old_files = files_of("forge/sync.py")
    new_files = old_files + files_of("tests/test_x.py")
    stale = record("high", new_files)
    for seat in stale["reviewers"]:
        seat["read_at"] = OLD
        seat["looked_at"] = [f["filename"] for f in old_files]
    re_seat = {"model": "claude-sonnet-5-5", "session": "rev-3", "lens": "general", "looked_at": ["tests/test_x.py"],
               "read_at": HEAD, "recheck": True}
    ok = json.loads(json.dumps(stale))
    ok["reviewers"].append(re_seat)
    st, desc = gate(new_files, [comment(ok, record_mod)])
    check(st == "success", "seats at the old head plus a recheck that read the new file did not pass: %s %s" % (st, desc))
    st, desc = gate(new_files, [comment(stale, record_mod)])
    check(st == "pending", "seats at the old head with no recheck passed: %s %s" % (st, desc))
    lone = json.loads(json.dumps(ok))
    lone["reviewers"].pop(1)
    st, desc = gate(new_files, [comment(lone, record_mod)])
    check(st == "pending", "a recheck stood for the second council seat: %s %s" % (st, desc))
    empty_stale = json.loads(json.dumps(ok))
    empty_stale["reviewers"][0]["looked_at"] = []
    empty_stale["reviewers"][2]["looked_at"] = [f["filename"] for f in new_files]
    st, desc = gate(new_files, [comment(empty_stale, record_mod)])
    check(st == "pending", "a stale seat with empty looked_at passed beside a full recheck: %s %s" % (st, desc))
    empty_re = json.loads(json.dumps(ok))
    empty_re["reviewers"][0]["looked_at"] = [f["filename"] for f in new_files]
    empty_re["reviewers"][1]["looked_at"] = [f["filename"] for f in new_files]
    empty_re["reviewers"][2]["looked_at"] = []
    st, desc = gate(new_files, [comment(empty_re, record_mod)])
    check(st == "pending", "a recheck with empty looked_at passed when no new file was added: %s %s" % (st, desc))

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
    check(st == "pending" and desc.startswith("critical [area:docs, area:gate, area:protected]"), "a workflow edit was not critical: %s" % desc)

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
    # A symlink turned into a regular file is listed twice (removed + added) and counted once in changed_files. Red line before the
    # fix (PR 364): RuntimeError "listed 3 of 2 changed files" from evaluate. Control: a truly short listing still raises.
    tc = files_of("README.md") + [{"filename": "AGENTS.md", "status": "removed", "patch": "@@ -1 +0,0 @@"},
                                  {"filename": "AGENTS.md", "status": "added", "patch": "@@ -0,0 +1 @@"}]
    try:
        st, desc = review_gate.evaluate(dict(meta(tc), changed_files=2), tc, [])
        check(desc.startswith("medium ") or desc.startswith("low "), "a type change was decided oddly: %s" % desc)
    except RuntimeError as e:
        check(False, "a removed+added pair for one name was refused: %s" % e)
    try:
        review_gate.evaluate(dict(meta(tc), changed_files=3), tc, [])
        check(False, "a listing short of changed_files was accepted once duplicates were folded")
    except RuntimeError as e:
        check("listed 2 of 3" in str(e), "short listing after a type change: %s" % e)
    # The default protected paths (auth, permissions, billing, payments, migrations, drizzle) classify critical in the gate as in `fwx
    # wave review` (core.tags.classify adds them to a project's own list). Seen red before the fix:
    #   FAIL a default protected path (src/auth/login.py) was decided medium: got pending medium []: no review record
    st, desc = gate(files_of("src/auth/login.py"))
    check(desc.startswith("critical [") and "area:protected" in desc, "a default protected path (src/auth/login.py) was decided: %s %s" % (st, desc))
    st, desc = gate(files_of("src/ordinary/login.py"))
    check(desc.startswith("medium "), "control: a path no default covers stays medium: %s %s" % (st, desc))
    # A type change lists the name twice, each with its own patch: the last patch alone once stood for both, so a package.json
    # script edit in the first went unseen. A name seen twice has no patch to read, which trusted_edits takes as an edit it cannot
    # compare (critical). Seen red before the fix:
    #   FAIL a package.json listed twice, the first patch editing a check script, was decided medium: got pending medium []: no review record
    edit = "@@ -1,2 +1,2 @@\n-    \"test\": \"a\"\n+    \"test\": \"b\""
    quiet = "@@ -1,2 +1,2 @@\n     \"test\": \"b\"\n+    \"lint\": \"c\""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.makedirs(os.path.join(tmp, ".claude"))
        with open(os.path.join(tmp, ".claude", "fwx.json"), "w") as f:
            json.dump({"project": {"checks": ["npm run test"]}}, f)
        commit_all(tmp)
        for label, pair, want in (("listed twice", [edit, quiet], "critical "), ("listed once, the edit", [edit], "critical "),
                                  ("listed once, no script edit (control)", [quiet], "medium ")):
            fs = [{"filename": "package.json", "patch": x} for x in pair]
            with contextlib.redirect_stdout(io.StringIO()):
                st, desc = review_gate.evaluate(dict(meta(fs), changed_files=1), fs, [], catalogue_root=tmp)
            check(desc.startswith(want), "a package.json %s: want %s..., got %s %s" % (label, want, st, desc))
    try:
        gate([])
        check(False, "a PR with zero changed files was classified (looking at zero is a failure)")
    except tags.TagsError:
        check(True, "")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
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

    api, calls = fake_api(dict(meta(med), changed_files=2), med)
    try:
        run_quiet(review_gate, api)
        check(False, "run did not raise on a short listing")
    except RuntimeError:
        check(len(posts(calls)) == 1 and "state=error" in posts(calls)[0] and "repos/o/r/statuses/" + HEAD in posts(calls)[0],
              "a short listing did not post error on the head: %s" % posts(calls))
    api, calls = fake_api(meta(docs), docs)
    run_quiet(review_gate, api)
    check(len(posts(calls)) == 1 and "state=success" in posts(calls)[0] and "context=Review gate" in posts(calls)[0],
          "run posted %s" % posts(calls))

    # --- which PRs the gate speaks for: a status keys on (repo, sha, context), so only an open PR into the default branch ---
    # A stacked PR (b2 -> b1), or one whose base edits the gate, shares its head SHA with a PR into master: its success would
    # stand for that one. The same run serves issue_comment (the PR read by number), so the check covers both events.
    for label, pr, default in (("a stacked PR (base b1)", meta(docs, base="b1"), "master"),
                               ("a closed PR", meta(docs, state="closed"), "master"),
                               ("a PR into master where the default branch is main", meta(docs), "main")):
        api, calls = fake_api(pr, docs, default=default)
        run_quiet(review_gate, api)
        check(posts(calls) == [], "%s: the gate posted %s, want nothing" % (label, posts(calls)))
    api, calls = fake_api(meta(docs), docs, head_after="c" * 40)
    run_quiet(review_gate, api)
    check(posts(calls) == [], "the head moved before the post (a force-push): the gate posted %s, want nothing" % posts(calls))

    # --- one status per head commit: every open PR into the default branch at that head decides it together ---
    # A status keys on (repo, sha, context), not on the PR: PR 100 (labelled review, pending) and a duplicate PR 101 at the same
    # head with no label once posted success on that head. Labels, files and records of every such PR count; the newest record
    # at the head, over all of them, decides.
    dup = [(100, meta(med, labels=["review"]), med, []), (101, meta(med), med, [rec_c("medium", med)])]
    for n in ("100", "101"):
        api, calls = fake_gh(dup)
        run_quiet(review_gate, api, n)
        check(len(posts(calls)) == 1 and "state=pending" in posts(calls)[0] and any("owner merges" in x for x in posts(calls)[0]),
              "PR %s at a head PR 100 (labelled review) shares: want pending ...owner merges, posted %s" % (n, posts(calls)))
    other = dict(meta(docs), head={"sha": OLD})
    api, calls = fake_gh([(101, meta(docs), docs, []), (102, dict(other, labels=[{"name": "review"}]), docs, [])])
    run_quiet(review_gate, api, "101")
    check(len(posts(calls)) == 1 and "state=success" in posts(calls)[0], "a PR at another head counted: posted %s" % posts(calls))
    api, calls = fake_gh([(100, meta(med), med, [rec_c("medium", med)]), (101, meta(med), med, [])])
    run_quiet(review_gate, api, "101")
    check(len(posts(calls)) == 1 and "state=success" in posts(calls)[0], "a valid record on PR 100 at the shared head did not count for 101: %s" % posts(calls))
    bad = record("medium", med)
    bad["reviewers"][0]["looked_at"] = []
    older, newer = rec_c("medium", med), comment(bad, record_mod)
    older["created_at"], newer["created_at"] = "2001/01/01 00:00", "2001/01/02 00:00"
    api, calls = fake_gh([(100, meta(med), med, [newer]), (101, meta(med), med, [older])])
    run_quiet(review_gate, api, "101")
    check(len(posts(calls)) == 1 and "state=pending" in posts(calls)[0],
          "a newer failing record on PR 100 did not override an older passing one on 101: %s" % posts(calls))
    crit = files_of("forge/lib.py")
    api, calls = fake_gh([(100, meta(crit), crit, []), (101, meta(docs), docs, [])])
    run_quiet(review_gate, api, "101")
    check(len(posts(calls)) == 1 and "critical" in posts(calls)[0][-1], "the most restrictive files of the head did not decide: %s" % posts(calls))

    # --- right before the post: the PR is still open, into the default branch, at that head ---
    for label, change in (("retargeted to b1", {"base": {"ref": "b1"}}), ("closed", {"state": "closed"})):
        api, calls = fake_gh([(7, meta(docs), docs, [])], after={7: change})
        run_quiet(review_gate, api)
        check(posts(calls) == [], "the PR was %s while deciding: the gate posted %s, want nothing" % (label, posts(calls)))

    # --- the owner label ignores case ---
    st, desc = gate(med, [rec_c("medium", med)], labels=["Review"])
    check(st == "pending" and desc.endswith("owner merges"), "a medium PR labelled Review: want pending ...owner merges, got %s %s" % (st, desc))

    # --- owner_merges: the catalogue's severity from which the owner merges ---
    # Red before: FAIL owner_merges medium, a medium PR with a valid record: want pending ...; owner merges, got success medium []:
    # review record valid at aaaaaaa
    toy = {"schema": 1, "unmatched": "medium", "owner_merges": "medium",
           "tags": {"area:docs": {"floor": "low", "paths": ["README.md"]}, "area:core": {"floor": "high", "paths": ["forge/sync.py"]}}}
    toy_high = files_of("forge/sync.py")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.makedirs(os.path.join(tmp, ".github"))
        with open(os.path.join(tmp, ".github", "tags.json"), "w") as f:
            json.dump(toy, f)
        commit_all(tmp)

        def toy_gate(files, comments=()):
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    return review_gate.evaluate(meta(files), files, list(comments), catalogue_root=tmp)
                except tags.TagsError as e:
                    return "error", str(e)
        st, desc = toy_gate(med, [rec_c("medium", med)])
        check(st == "pending" and desc == "medium []: review record valid at aaaaaaa; owner merges",
              "owner_merges medium, a medium PR with a valid record: want pending ...; owner merges, got %s %s" % (st, desc))
        st, desc = toy_gate(toy_high, [rec_c("high", toy_high)])
        check(st == "pending" and desc.endswith("; owner merges"), "owner_merges medium, a high PR: want pending ...; owner merges, got %s %s" % (st, desc))
        st, desc = toy_gate(docs)
        check(st == "success" and desc == "low [area:docs]: CI alone", "owner_merges medium, a low PR: want success, got %s %s" % (st, desc))
    check(gate(med, [rec_c("medium", med)])[0] == "success", "no owner_merges, a medium PR with a valid record: want success (control)")

    # --- GATE_REPO: the caller's catalogue and recipe, the rules still this checkout's ---
    # Red before: FAIL GATE_REPO's catalogue: want pending critical [area:taste] ...; owner merges, got success low [area:docs]: CI alone
    taste = files_of("taste/a.md")
    caller = {"schema": 1, "unmatched": "low", "tags": {"area:taste": {"floor": "critical", "paths": ["taste/**"]}}}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.makedirs(os.path.join(tmp, ".github"))
        with open(os.path.join(tmp, ".github", "tags.json"), "w") as f:
            json.dump(caller, f)
        commit_all(tmp)
        before = os.environ.get("GATE_REPO")
        os.environ["GATE_REPO"] = tmp
        try:
            st, desc = gate(taste)
            check(st == "pending" and desc == "critical [area:taste]: no review record; owner merges",
                  "GATE_REPO's catalogue: want pending critical [area:taste] ...; owner merges, got %s %s" % (st, desc))
        finally:
            if before is None:
                del os.environ["GATE_REPO"]
            else:
                os.environ["GATE_REPO"] = before
    st, desc = gate(taste)
    check(st == "success" and desc.startswith("low [area:docs]"), "GATE_REPO unset: forge's own catalogue (control): got %s %s" % (st, desc))

    # --- what the gate executes is critical: every file it imports, and a module planted beside them ---
    rel = sorted(os.path.relpath(m.__file__, ROOT).replace(os.sep, "/") for m in list(sys.modules.values())
                 if getattr(m, "__file__", None) and os.path.realpath(m.__file__).startswith(ROOT + os.sep)
                 and not os.path.realpath(m.__file__).startswith(os.path.join(ROOT, "tests") + os.sep))
    check(len(rel) >= 6, "the gate imported %d files of the checkout, want its script and fwx's modules: %s" % (len(rel), rel))
    catalogue, _ = tags.load(ROOT, "HEAD")
    for p in rel + ["plugins/fwx/lib/shlex.py", "plugins/fwx/lib/fwx/__init__.py", "plugins/fwx/lib/fwx/core/__init__.py",
                    "plugins/fwx/data/tags.default.json"]:
        got = tags.classify([p], catalogue)
        check(got["severity"] == "critical" and "area:gate" in got["tags"],
              "%s runs inside the gate: want critical [area:gate], got %s" % (p, tags.line(got)))
    if v.key == "fwx":
        # In fwx's own repository the gate reads fwx's catalogue (.github/tags.json at the repository's root) and imports fwx's
        # package from lib/. Red before fwx had a catalogue of its own: `gate/review_gate.py` classified medium [] (no tag names it).
        for path, state, tag in (("gate/review_gate.py", "pending", "area:gate"), ("lib/fwx/core/record.py", "pending", "area:gate"),
                                 ("forge-plugin.json", "pending", "area:gate"), ("README.md", "success", "area:docs")):
            got = standalone_gate_judges([path])
            check(got[0] == state and tag in got[1].split("]: ")[0], "fwx's own repository, a PR changing %s: want %s %s, got %s" % (path, state, tag, got))
        got = standalone_gate_judges(["lib/fwx/commands/agent.py"])
        check(got[0] == "pending" and got[1].startswith("medium []"), "fwx's own repository, an unmatched path: want pending medium [], got %s" % (got,))
    check(planted_module_not_imported(v), "a module planted in %s shadowed the standard library inside the gate" % v.lib_dir)
    check(import_failure_posts_error(v), "a failed import of the rules did not post error")
    return 0


IMPORT_PROBE = """import json, sys
sys.path.insert(0, sys.argv[1])
import review_gate
calls = []
def api(args):
    calls.append(args)
    return json.dumps({"head": {"sha": "%s"}, "changed_files": 1, "labels": [], "state": "open", "base": {"ref": "master"}, "number": 7,
                       "default_branch": "master"}) if len(args) == 1 else ""
try:
    review_gate.run("o/r", "7", api)
except ImportError:
    pass
print(json.dumps([a for a in calls if a[:2] == ["-X", "POST"]]))
""" % HEAD


def import_failure_posts_error(v):
    """The script alone in a checkout with no fwx: its run must post `error`."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        scripts = os.path.join(tmp, *v.script_dir.split("/"))
        os.makedirs(scripts)
        shutil.copy(v.script, scripts)
        probe = os.path.join(tmp, "probe.py")
        with open(probe, "w") as f:
            f.write(IMPORT_PROBE)
        r = subprocess.run([sys.executable, "-I", probe, scripts], capture_output=True, text=True)
        posted = json.loads(r.stdout or "[]")
        return len(posted) == 1 and "state=error" in posted[0]


PLANT_PROBE = """import json, sys
sys.path.insert(0, sys.argv[1])
import review_gate
review_gate.rules()
print(json.dumps(sys.modules["shlex"].__file__))
"""


def planted_module_not_imported(v):
    """A copy of the gate and fwx with a shlex.py planted in fwx's lib folder: rules() must load the standard library's."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        shutil.copytree(os.path.dirname(v.script), os.path.join(tmp, *v.script_dir.split("/")))
        lib = os.path.join(tmp, *v.lib_dir.split("/"))
        shutil.copytree(os.path.join(v.root, *v.lib_dir.split("/")), lib, ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(lib, "shlex.py"), "w") as f:
            f.write("raise SystemExit('PLANTED shlex ran inside the gate')\n")
        probe = os.path.join(tmp, "probe.py")
        with open(probe, "w") as f:
            f.write(PLANT_PROBE)
        r = subprocess.run([sys.executable, "-I", probe, os.path.join(tmp, *v.script_dir.split("/"))], capture_output=True, text=True)
        return r.returncode == 0 and tmp not in (r.stdout or "")


STANDALONE_PROBE = """import contextlib, io, json, sys
sys.path.insert(0, sys.argv[1])
import review_gate
files = [{"filename": p, "patch": "@@ -1 +1 @@"} for p in sys.argv[2:]]
meta = {"head": {"sha": "%s"}, "changed_files": len(files), "labels": [], "user": {"login": "someone"}, "base": {"ref": "master"}, "state": "open"}
with contextlib.redirect_stdout(io.StringIO()):
    print(json.dumps(review_gate.evaluate(meta, files, [])), file=sys.stderr)
""" % HEAD


def standalone_gate_judges(paths):
    """fwx's folder alone as a git repository of its own (the layout of fwx's repository): the gate in it reads fwx's own catalogue
    and imports fwx's package from the same checkout. (state, description) of a PR changing `paths`."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        shutil.copytree(os.path.join(ROOT, "plugins", "fwx"), tmp, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "tests", "docs", "skills", "agents", "playbooks"))
        commit_all(tmp)
        probe = os.path.join(tmp, "..", "probe-%d.py" % os.getpid())
        with open(probe, "w") as f:
            f.write(STANDALONE_PROBE)
        try:
            r = subprocess.run([sys.executable, "-I", probe, os.path.join(tmp, "gate")] + list(paths), capture_output=True, text=True)
        finally:
            os.remove(probe)
        try:
            return tuple(json.loads(r.stderr.strip().splitlines()[-1]))
        except (ValueError, IndexError):
            return "error", (r.stderr or r.stdout)[-300:]


# (name, file, old text, new text): each is a hole the suite must catch. A mutant of the file SCRIPT is applied to each copy of the gate
# script in turn (LIBARG is where that copy names fwx's lib folder), since the suite judges both.
SCRIPT = "SCRIPT"
SCRIPTS = {".github/scripts/review_gate.py": '"plugins", "fwx", "lib"', "plugins/fwx/gate/review_gate.py": '"lib"'}
RAW_MUTANTS = [
    ("forged record accepted", "plugins/fwx/lib/fwx/core/record.py",
     'if MARKER not in body or c.get("author_association") not in HUMAN:', "if MARKER not in body:"),
    ("stale head accepted", "plugins/fwx/lib/fwx/core/record.py",
     'if not isinstance(rec.get("head"), str) or rec["head"] != head:', 'if not isinstance(rec.get("head"), str):'),
    ("critical passing", SCRIPT,
     "owner = reaches or OWNER_LABEL in [x.lower() for x in labels]", "owner = OWNER_LABEL in [x.lower() for x in labels]"),
    ("owner_merges ignored", SCRIPT,
     'tags.rank(tags.owner_merges(catalogue))', 'tags.rank("critical")'),
    ("Haiku fallback accepted", "plugins/fwx/lib/fwx/core/record.py",
     'NEVER_SEAT = (("anthropic", "haiku"),)', "NEVER_SEAT = ()"),
    ("a label lowering severity", "plugins/fwx/lib/fwx/core/tags.py",
     "if best[0] is None or rank(severity) > rank(best[0]):", "if best[0] is None or name_lowers(severity):"),
    ("review label ignored", SCRIPT,
     "owner = reaches or OWNER_LABEL in [x.lower() for x in labels]", "owner = reaches"),
    ("a PR into another branch judged", SCRIPT,
     ' and (m.get("base") or {}).get("ref") == default', ""),
    ("fwx's folder prepended to the import path", SCRIPT,
     'sys.path.append(os.path.join(ROOT, LIBARG))', 'sys.path.insert(0, os.path.join(ROOT, LIBARG))'),
    ("the owner label read with its case", SCRIPT,
     "OWNER_LABEL in [x.lower() for x in labels]", "OWNER_LABEL in labels"),
    ("the other PRs at the head ignored", SCRIPT,
     'group = [m for m in open_prs if m["head"]["sha"] == head and str(m["number"]) != str(pr)]', "group = []"),
    ("the PR not re-checked before the post", SCRIPT,
     "if not still(now):", "if now['head']['sha'] != head:"),
    ("recheck requirement dropped", "plugins/fwx/lib/fwx/core/record.py",
     "if stale and not rechecks:", "if False:"),
    ("empty stale looked_at accepted", "plugins/fwx/lib/fwx/core/record.py",
     'if not looked:\n                out.append("%s: read an earlier head with an empty looked_at" % who)',
     "if False:\n                pass"),
    ("empty recheck looked_at accepted", "plugins/fwx/lib/fwx/core/record.py",
     'if not looked:\n                out.append("%s: a recheck read no file (looked_at is empty)" % who)',
     "if False:\n                pass"),
    ("recheck counted toward the council", "plugins/fwx/lib/fwx/core/record.py",
     "out += _council(seats, severity, fallback)", "out += _council(revs, severity, fallback)"),
    ("older passing record wins","plugins/fwx/lib/fwx/core/record.py",
     "_, rec, err = at_head[-1] if at_head else recs[-1]",
     "_, rec, err = next((x for x in reversed(at_head) if x[2] is None and not record_problems(x[1], severity, head, files)), "
     "at_head[-1] if at_head else recs[-1])"),
]
MUTANTS = [(name + (" [%s]" % path if rel == SCRIPT else ""), path if rel == SCRIPT else rel,
            old.replace("LIBARG", SCRIPTS.get(path, "")), new.replace("LIBARG", SCRIPTS.get(path, "")))
           for name, rel, old, new in RAW_MUTANTS for path in (SCRIPTS if rel == SCRIPT else [rel])]
# The label mutant: a later raise_to always replaces, so a `sev:low` label read last lowers a critical path.
LOWER = "\n\ndef name_lowers(severity):\n    return True\n"


def mutants():
    holes = []
    for name, rel, old, new in MUTANTS:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for part in (".github", os.path.join("plugins", "fwx", "lib"), os.path.join("plugins", "fwx", "data"),
                         os.path.join("plugins", "fwx", "gate"), os.path.join("plugins", "fwx", ".github")):
                shutil.copytree(os.path.join(ROOT, part), os.path.join(tmp, part), ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy(os.path.join(ROOT, "plugins", "fwx", "forge-plugin.json"), os.path.join(tmp, "plugins", "fwx"))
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
    for h in holes:
        print("FAIL mutant " + h)
    print("%d mutant(s), %d hole(s)" % (len(MUTANTS), len(holes)))
    return 1 if holes else 0


if __name__ == "__main__":
    sys.exit(mutants() if sys.argv[1:] == ["--mutants"] else suite())
