#!/usr/bin/env python3
"""The commit status `Review gate` of a PR: who reviews and who merges follows from the tags of what the PR changes.

Parcel: fwx.core.tags classifies the PR's changed paths (both names of a rename, from GitHub's file listing) by the catalogue
`.github/tags.json` as HEAD of this checkout holds it, with the PR's labels (a `sev:` label or a catalogue tag only raise) and
fwx.core.trusted's edits to what the checks run (the recipe `.claude/fwx.json` at HEAD, when one is committed). The rules,
this script and the catalogue are all the default branch's: .github/workflows/review-gate.yml (beside this folder, at the root of fwx's
repository, which is also the root of this script's checkout: fwx's package is in lib/) runs on pull_request_target and
issue_comment, checks out the base or default branch and never the PR, and reads the PR through the API alone.

A status keys on (repo, sha, context), not on the PR, so the gate decides a head commit: from every open PR into the
repository's default branch at that head (a duplicate PR, a fork's), with their labels and changed files united and their
records ordered by created_at, the newest at the head deciding (evaluate_head). The PR that triggered the run must itself be
open into the default branch at that head, when the run starts and again right before the post; otherwise nothing is posted
(a stacked, closed, retargeted or force-pushed PR: its own event decides).

Called from another repository (GATE_REPO names its checkout), the catalogue and the recipe are that repository's, read at its
HEAD, while the rules and this script are always the checkout this file is in (the gate provider's, pinned by the caller).

Decision: low passes at once. Medium and high pass when the newest collaborator review record at the head passes
fwx.core.record (judge). A PR at or above the catalogue's `owner_merges` (critical when it has none), or labelled `review`, never
passes here: pending, "owner merges", and the owner's merge is what releases it. A bot's PR follows the same rules. The status reads `<severity> [<tags>]: <what passed or is owed>`.

Run with GH_TOKEN, REPO and PR in the environment. Once the head is known, any failure (a failed import of the rules, an
unreadable catalogue or recipe, a file listing that falls short) posts `error`, so a status left by an earlier run cannot stand.
"""
import json
import os
import subprocess
import sys

CONTEXT = "Review gate"
OWNER_LABEL = "review"
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
RECIPE = ".claude/fwx.json"


def rules():
    """fwx's tags, record and trusted modules, imported from this checkout (the base side): an ImportError when it has none. The
    folder is appended, so a module put beside fwx's package can never stand in for one of the standard library."""
    sys.path.append(os.path.join(ROOT, "lib"))
    from fwx.core import record, tags, trusted
    return tags, record, trusted


def recipe(root):
    """(checks, worktree_setup) of the recipe committed at HEAD of `root`, or (None, ()) when there is none."""
    if subprocess.run(["git", "-C", root, "cat-file", "-e", "HEAD:" + RECIPE], capture_output=True).returncode:
        return None, ()
    r = subprocess.run(["git", "-C", root, "show", "HEAD:" + RECIPE], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError("cannot read %s at HEAD: %s" % (RECIPE, r.stderr.strip()))
    project = json.loads(r.stdout).get("project") or {}
    return project.get("checks"), project.get("worktree_setup") or ()


def describe(head_part, what, tail=""):
    """`<head_part>: <what><tail>` in GitHub's 140 characters, cutting `what` first."""
    room = 140 - len(head_part) - 2 - len(tail)
    if len(what) > room:
        what = what[:max(room - 3, 0)] + "..."
    return ("%s: %s%s" % (head_part, what, tail))[:140]


def decide(parcel, labels, head, files, comments, record, reaches):
    """(state, description) of the status for a classified parcel; `reaches` says its severity is at or above the catalogue's
    `owner_merges`."""
    sev = parcel["severity"]
    owner = reaches or OWNER_LABEL in [x.lower() for x in labels]
    head_part = "%s [%s]" % (sev, ", ".join(parcel["tags"]))
    tail = "; owner merges" if owner else ""
    if sev == "low":
        return ("pending" if owner else "success"), describe(head_part, "CI alone", tail)
    rec, owed = record.judge(comments, sev, head, files)
    what = "review record valid at %s" % head[:7] if rec else owed
    if owner:
        return "pending", describe(head_part, what, tail)
    return ("success" if rec else "pending"), describe(head_part, what)


def evaluate(meta, files, comments, catalogue_root=None):
    """(state, description) of a PR: `meta` GitHub's pull, `files` its file listing, `comments` its issue comments."""
    return evaluate_head([(meta, files, comments)], catalogue_root)


def evaluate_head(prs, catalogue_root=None):
    """(state, description) of one head commit from every open PR into the default branch at it, [(meta, files, comments)]: a
    status keys on the commit, not the PR, so their labels are united (a label only raises), their changed files too (the most
    restrictive class wins), and their collaborator records ordered by created_at (the newest at the head decides)."""
    tags, record, trusted = rules()
    catalogue_root = catalogue_root or os.environ.get("GATE_REPO") or ROOT
    for meta, files, _ in prs:
        # A type change (a symlink made a regular file) is listed twice, removed and added, and counted once in changed_files:
        # compare distinct names. A short listing still refuses, and the merge below folds a repeated name into one file.
        listed = len({f["filename"] for f in files})
        if listed != meta["changed_files"]:
            raise RuntimeError("listed %d of %d changed files" % (listed, meta["changed_files"]))
    head = prs[0][0]["head"]["sha"]
    # A name listed twice (a type change, or two PRs at the head) keeps no patch: one of its patches cannot stand for both.
    merged = {}
    for f in (f for _, fs, _ in prs for f in fs):
        merged[f["filename"]] = dict(f, patch=None) if f["filename"] in merged else f
    files = list(merged.values())
    labels = list(dict.fromkeys(x["name"] for m, _, _ in prs for x in m.get("labels") or []))
    comments = sorted((c for _, _, cs in prs for c in cs), key=lambda c: c.get("created_at") or "")
    paths = list(dict.fromkeys([f["filename"] for f in files] + [f["previous_filename"] for f in files if f.get("previous_filename")]))
    catalogue, source = tags.load(catalogue_root, "HEAD")
    checks, setup = recipe(catalogue_root)
    if checks is None:
        print("checks: NOT RUN, NOT ARMED (no %s committed; trusted_edits reads the recipe paths and the workflows only)" % RECIPE)
    changed = [{"path": f["filename"], "previous_path": f.get("previous_filename"), "patch": f.get("patch")} for f in files]
    parcel = tags.classify(paths, catalogue, labels=labels, trusted=trusted.trusted_edits(changed, checks, setup=setup))
    print("catalogue %s: %s" % (source, tags.line(parcel)))
    reaches = tags.rank(parcel["severity"]) >= tags.rank(tags.owner_merges(catalogue))
    return decide(parcel, labels, head, files, comments, record, reaches)


def gh(args):
    r = subprocess.run(["gh", "api"] + args, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("gh api %s: exit %d: %s" % (" ".join(args), r.returncode, r.stderr.strip()))
    return r.stdout


def run(repo, pr, api=gh):
    meta = json.loads(api(["repos/%s/pulls/%s" % (repo, pr)]))
    head = meta["head"]["sha"]
    default = json.loads(api(["repos/%s" % repo]))["default_branch"]

    def still(m):
        return m.get("state") == "open" and (m.get("base") or {}).get("ref") == default and m["head"]["sha"] == head

    if not still(meta):
        # A status keys on (repo, sha, context): one posted for a PR into another branch, or a closed one, would stand for any
        # PR into the default branch that shares this head.
        print("%s: PR %s is %s into %s, not an open PR into %s: nothing posted" % (CONTEXT, pr, meta.get("state"),
                                                                                  (meta.get("base") or {}).get("ref"), default))
        return 0

    def lines(path):
        return [json.loads(x) for x in api(["--paginate", path, "--jq", ".[]"]).splitlines() if x]

    def post(state, desc):
        api(["-X", "POST", "repos/%s/statuses/%s" % (repo, head), "-f", "state=" + state, "-f", "context=" + CONTEXT,
             "-f", "description=" + desc[:140]])

    try:
        # Every open PR into the default branch at this head (a duplicate, a fork's): the status is the commit's, so all of them
        # decide it together. The listing lacks changed_files, so each is read in full.
        open_prs = lines("repos/%s/pulls?state=open&base=%s&per_page=100" % (repo, default))
        group = [m for m in open_prs if m["head"]["sha"] == head and str(m["number"]) != str(pr)]
        metas = [meta] + [x for x in (json.loads(api(["repos/%s/pulls/%s" % (repo, m["number"])])) for m in group) if still(x)]
        prs = [(m, lines("repos/%s/pulls/%s/files" % (repo, m["number"])), lines("repos/%s/issues/%s/comments" % (repo, m["number"])))
               for m in metas]
        state, desc = evaluate_head(prs)
    except Exception as e:
        post("error", "the gate could not decide: %s" % e)
        raise
    now = json.loads(api(["repos/%s/pulls/%s" % (repo, pr)]))
    if not still(now):
        print("%s: PR %s changed while deciding (now %s into %s at %s): nothing posted (its own event decides)" % (
            CONTEXT, pr, now.get("state"), (now.get("base") or {}).get("ref"), now["head"]["sha"][:7]))
        return 0
    post(state, desc)
    print("%s on %s (PRs %s): %s, %s" % (CONTEXT, head[:7], ", ".join(str(m["number"]) for m in metas), state, desc))
    return 0


if __name__ == "__main__":
    sys.exit(run(os.environ["REPO"], os.environ["PR"]))
