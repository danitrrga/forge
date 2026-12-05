#!/usr/bin/env python3
"""The commit status `Review gate` of a PR: who reviews and who merges follows from the tags of what the PR changes.

Parcel: fwx.core.tags classifies the PR's changed paths (both names of a rename, from GitHub's file listing) by the catalogue
`.github/tags.json` as HEAD of this checkout holds it, with the PR's labels (a `sev:` label or a catalogue tag only raise) and
fwx.core.trusted's edits to what the checks run (the recipe `.claude/fwx.json` at HEAD, when one is committed). The rules,
this script and the catalogue are all the default branch's: .github/workflows/review-gate.yml runs on pull_request_target and
issue_comment, checks out the base or default branch and never the PR, and reads the PR through the API alone.

Only an open PR into the repository's default branch is judged: a status keys on (repo, sha, context), so one posted for a
stacked PR or a closed one would stand for a PR into the default branch that shares its head; for those nothing is posted, and
nothing either when the head moved while deciding (that push's own run decides).

Decision: low passes at once. Medium and high pass when the newest collaborator review record at the head passes
fwx.core.record (judge). Critical, or any PR labelled `review`, never passes here: pending, "owner merges", and the owner's merge
is what releases it. A bot's PR follows the same rules. The status reads `<severity> [<tags>]: <what passed or is owed>`.

Run with GH_TOKEN, REPO and PR in the environment. Once the head is known, any failure (a failed import of the rules, an
unreadable catalogue or recipe, a file listing that falls short) posts `error`, so a status left by an earlier run cannot stand.
"""
import json
import os
import subprocess
import sys

CONTEXT = "Review gate"
OWNER_LABEL = "review"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
RECIPE = ".claude/fwx.json"


def rules():
    """fwx's tags, record and trusted modules, imported from this checkout (the base side): an ImportError when it has none. The
    folder is appended, so a module put beside fwx's package can never stand in for one of the standard library."""
    sys.path.append(os.path.join(ROOT, "plugins", "fwx", "lib"))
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


def decide(parcel, labels, head, files, comments, record):
    """(state, description) of the status for a classified parcel."""
    sev = parcel["severity"]
    owner = sev == "critical" or OWNER_LABEL in [x.lower() for x in labels]
    head_part = "%s [%s]" % (sev, ", ".join(parcel["tags"]))
    tail = "; owner merges" if owner else ""
    if sev == "low":
        return ("pending" if owner else "success"), describe(head_part, "CI alone", tail)
    rec, owed = record.judge(comments, sev, head, files)
    what = "review record valid at %s" % head[:7] if rec else owed
    if owner:
        return "pending", describe(head_part, what, tail)
    return ("success" if rec else "pending"), describe(head_part, what)


def evaluate(meta, files, comments, catalogue_root=ROOT):
    """(state, description) of a PR: `meta` GitHub's pull, `files` its file listing, `comments` its issue comments."""
    tags, record, trusted = rules()
    if len(files) != meta["changed_files"]:
        raise RuntimeError("listed %d of %d changed files" % (len(files), meta["changed_files"]))
    paths = list(dict.fromkeys([f["filename"] for f in files] + [f["previous_filename"] for f in files if f.get("previous_filename")]))
    catalogue, source = tags.load(catalogue_root, "HEAD")
    checks, setup = recipe(catalogue_root)
    if checks is None:
        print("checks: NOT RUN, NOT ARMED (no %s committed; trusted_edits reads the recipe paths and the workflows only)" % RECIPE)
    changed = [{"path": f["filename"], "previous_path": f.get("previous_filename"), "patch": f.get("patch")} for f in files]
    labels = [x["name"] for x in meta.get("labels") or []]
    parcel = tags.classify(paths, catalogue, labels=labels, trusted=trusted.trusted_edits(changed, checks, setup=setup))
    print("catalogue %s: %s" % (source, tags.line(parcel)))
    return decide(parcel, labels, meta["head"]["sha"], files, comments, record)


def gh(args):
    r = subprocess.run(["gh", "api"] + args, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("gh api %s: exit %d: %s" % (" ".join(args), r.returncode, r.stderr.strip()))
    return r.stdout


def run(repo, pr, api=gh):
    meta = json.loads(api(["repos/%s/pulls/%s" % (repo, pr)]))
    head = meta["head"]["sha"]
    default = json.loads(api(["repos/%s" % repo]))["default_branch"]
    if meta.get("state") != "open" or (meta.get("base") or {}).get("ref") != default:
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
        files = lines("repos/%s/pulls/%s/files" % (repo, pr))
        comments = lines("repos/%s/issues/%s/comments" % (repo, pr))
        state, desc = evaluate(meta, files, comments)
    except Exception as e:
        post("error", "the gate could not decide: %s" % e)
        raise
    now = json.loads(api(["repos/%s/pulls/%s" % (repo, pr)]))["head"]["sha"]
    if now != head:
        print("%s: the head moved from %s to %s while deciding: nothing posted (the push's own run decides)" % (CONTEXT, head[:7], now[:7]))
        return 0
    post(state, desc)
    print("%s on %s (%d files, %d comments): %s, %s" % (CONTEXT, head[:7], len(files), len(comments), state, desc))
    return 0


if __name__ == "__main__":
    sys.exit(run(os.environ["REPO"], os.environ["PR"]))
