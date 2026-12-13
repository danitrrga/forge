# referent: none, own code: no source arms GitHub's auto-merge from a review gate's own verdict
"""Arm GitHub's auto-merge on a PR as the owner, only when the review gate would let it merge.

`run(pr, repo, checks, setup, say)` applies four rules to PR `pr` of the repository checked out at `repo` and says,
one line through `say` each time it refuses; it returns the exit code the `fwx tags arm` verb exits with:

  1. `gh` is present and logged in: else GhNotArmed (the verb says NOT RUN, NOT ARMED, exit 77).
  2. The PR is open, not a draft and based on the default branch, `allow_auto_merge` is on, and the rules of the default branch
     require the status `Review gate`: else SKIP, exit 1.
  3. The severity of the PR's files and its current labels is below the `owner_merges` of the catalogue the default branch holds
     now (read through the contents API, as the gate reads it: never the PR's base) and the PR has no `review` label (matched as
     the gate matches it, ignoring case): else `not armed: owner merges`, exit 1. The parcel is the gate's: both names of a
     rename, the labels only raising, the trusted edits of the recipe.
  4. `Review gate` on the head, when it has a status, names that same severity (its description opens with it) and does not say
     `owner merges`: else `not armed: Review gate says ...`, exit 1. A head with no status yet is armed: the gate has not run, and a new push has none.

All four hold: GraphQL `enablePullRequestAutoMerge` (MERGE, expecting this head). GitHub answers "clean status" when the PR could
merge at once, and the mutation is then refused: `gh pr merge N --merge --match-head-commit <sha>` merges it, but only when `Review
gate` is success at that sha and names that severity; else `not merged`, exit 1. Never `--admin`. Exit 0 armed or merged; a gh
failure (GhError) is the caller's, exit 2.

`disarm(pr, repo, node_id)` is the label verb's: GraphQL `disablePullRequestAutoMerge`.

Imports fwx.core.gh, tags, trusted and sysutil.
"""
import base64
import binascii
import json
import subprocess
import urllib.parse

from fwx import sysutil
from fwx.core import gh, tags, trusted

GATE = "Review gate"
OWNER_LABEL = "review"  # the gate's own (.github/scripts/review_gate.py)

ENABLE = ("mutation($id: ID!, $sha: GitObjectID!) { enablePullRequestAutoMerge(input: "
          "{pullRequestId: $id, mergeMethod: MERGE, expectedHeadOid: $sha}) { pullRequest { number } } }")
DISABLE = "mutation($id: ID!) { disablePullRequestAutoMerge(input: {pullRequestId: $id}) { pullRequest { number } } }"


def disarm(repo, node_id):
    gh.api("graphql", "POST", {"query": DISABLE, "variables": {"id": node_id}}, repo)


def _parcel(pr, repo, catalogue, labels, checks, setup):
    listed = gh.pages("repos/{owner}/{repo}/pulls/%d/files" % pr, cwd=repo)
    paths = list(dict.fromkeys([f["filename"] for f in listed] + [f["previous_filename"] for f in listed if f.get("previous_filename")]))
    changed = [{"path": f["filename"], "previous_path": f.get("previous_filename"), "patch": f.get("patch")} for f in listed]
    return tags.classify(paths, catalogue, labels=labels, trusted=trusted.trusted_edits(changed, checks or None, setup=setup or ()))


def _catalogue(repo, default):
    """The catalogue the default branch holds now, as the gate reads it; fwx's own when that branch has none."""
    path = "repos/{owner}/{repo}/contents/%s?ref=%s" % (tags.FILE, urllib.parse.quote(default, safe=""))
    try:
        got = gh.api(path, cwd=repo)
    except gh.GhError as e:
        if "HTTP 404" in str(e):
            return tags.default()[0]
        raise
    try:
        return tags.validate(json.loads(base64.b64decode((got or {})["content"])), "%s:%s" % (default, tags.FILE))
    except (KeyError, TypeError, ValueError, binascii.Error, tags.TagsError) as e:
        raise gh.GhError("%s at %s is not a catalogue (%s)" % (tags.FILE, default, e))


def _gate(repo, sha):
    """The newest status `Review gate` of `sha` as (state, severity it names, whether it says owner merges), or (None, None, False) when it has none."""
    got = gh.api("repos/{owner}/{repo}/commits/%s/status" % sha, cwd=repo) or {}
    for st in got.get("statuses") or []:
        if st.get("context") == GATE:
            desc = st.get("description") or ""
            return st.get("state"), desc.split(" ", 1)[0], "owner merges" in desc.lower()
    return None, None, False


def _merge(pr, repo, sha):
    try:
        r = subprocess.run([sysutil.program("gh"), "pr", "merge", str(pr), "--merge", "--match-head-commit", sha], cwd=repo,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=gh.TIMEOUT_S)
    except FileNotFoundError:
        raise gh.GhNotArmed("gh is not installed or not on PATH")
    except (OSError, subprocess.TimeoutExpired) as e:
        raise gh.GhError("gh pr merge %d did not run (%s)" % (pr, e))
    if r.returncode:
        raise gh.GhError("gh pr merge %d failed (%d): %s" % (pr, r.returncode, r.stderr.strip() or r.stdout.strip() or "no output"))


def run(pr, repo, checks, setup, say):
    meta = gh.api("repos/{owner}/{repo}/pulls/%d" % pr, cwd=repo) or {}
    info = gh.api("repos/{owner}/{repo}", cwd=repo) or {}
    default, sha = info.get("default_branch"), (meta.get("head") or {}).get("sha")
    skip = (None if meta.get("state") == "open" else "#%d is %s, not open" % (pr, meta.get("state")),
            "#%d is a draft" % pr if meta.get("draft") else None,
            None if (meta.get("base") or {}).get("ref") == default else
            "#%d is based on %s, not on the default branch %s" % (pr, (meta.get("base") or {}).get("ref"), default),
            None if info.get("allow_auto_merge") else "the repository does not allow auto-merge")
    why = next((x for x in skip if x), None)
    if not why:
        rules = gh.pages("repos/{owner}/{repo}/rules/branches/%s" % urllib.parse.quote(default, safe=""), cwd=repo)
        required = {c.get("context") for r in rules if r.get("type") == "required_status_checks"
                    for c in (r.get("parameters") or {}).get("required_status_checks") or []}
        why = None if GATE in required else "the rules of %s do not require %s" % (default, GATE)
    if why:
        say("SKIP (%s): nothing armed" % why)
        return 1
    catalogue = _catalogue(repo, default)
    labels = [x.get("name") or "" for x in meta.get("labels") or []]
    parcel = _parcel(pr, repo, catalogue, labels, checks, setup)
    sev = parcel["severity"]
    if tags.rank(sev) >= tags.rank(tags.owner_merges(catalogue)) or OWNER_LABEL in [x.lower() for x in labels]:
        say("not armed: owner merges (%s)" % tags.line(parcel))
        return 1
    state, named, owner = _gate(repo, sha)
    if owner:
        say("not armed: %s says owner merges: the PR is the owner's" % GATE)
        return 1
    if state is not None and named != sev:
        say("not armed: %s says %s, the parcel is %s: its verdict is not trusted until the gate has run again" % (GATE, named or "nothing", sev))
        return 1
    try:
        gh.api("graphql", "POST", {"query": ENABLE, "variables": {"id": meta["node_id"], "sha": sha}}, repo)
    except gh.GhNotArmed:
        raise
    except gh.GhError as e:
        if "clean status" not in str(e).lower():
            raise
        if state != "success":
            say("not merged: #%d is clean but %s is %s at %s" % (pr, GATE, state or "not posted", sha[:7]))
            return 1
        _merge(pr, repo, sha)
        say("merged: #%d at %s (%s success, %s)" % (pr, sha[:7], GATE, sev))
        return 0
    say("armed: #%d (%s) merges by itself once %s and the checks pass" % (pr, sev, GATE))
    return 0
