# copied-from: marshal-factory lib/github/pulls.ts (`upsertComment`) @999ad209598517a4c826073b5a0edc2a4097a4fa, ported to
# `gh api`.
"""The thin adapter over `gh api`: API calls, pagination, and the one marked comment on a PR.

Every call is `gh api <path>` run in the repository's checkout (`{owner}` and `{repo}` in a path are gh's placeholders for
the checkout's remote), with the caller's environment (`gh` reads its own token). A failure of `gh` is `GhError` with gh's
own message; a list that is still full after MAX_PAGES pages is `GhError` too, because a truncated list is a wrong answer.

`upsert_comment(pr, marker, body)` edits in place the comment of the PR that carries `marker`, or creates one: it returns
`"created"`, `"updated"` or `"unchanged"` (the body already is the one asked for). The comments are read page by page.

`is_github(cwd)` says whether the checkout's origin is on github.com, so a caller can SKIP GitHub for another host.

A missing `gh` or a missing login is `GhNotArmed` (a `GhError`): the caller says NOT RUN, NOT ARMED instead of answering with an
empty list.

Imports only the standard library and fwx.sysutil.
"""
import json
import re
import subprocess
import urllib.parse

from fwx import sysutil

PER_PAGE = 100
MAX_PAGES = 30
TIMEOUT_S = 60


class GhError(Exception):
    """`gh` failed, is missing, or answered something that is not what was asked for."""


class GhNotArmed(GhError):
    """`gh` is not installed or has no login: nothing was asked of GitHub, so no answer is not an empty answer."""


NO_LOGIN_EXIT = 4  # gh's own "authentication required" exit code, with this first line of its message
_NO_LOGIN = "To get started with GitHub CLI"


def api(path, method="GET", body=None, cwd=None):
    """The JSON `gh api` answers for `path` (None for an empty answer). `body` (a dict) is sent as the JSON request."""
    try:
        cmd = [sysutil.program("gh"), "api", "--method", method, path] + (["--input", "-"] if body is not None else [])
        r = subprocess.run(cmd, cwd=cwd, input=None if body is None else json.dumps(body), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
    except FileNotFoundError:
        raise GhNotArmed("gh is not installed or not on PATH")
    except subprocess.TimeoutExpired:
        raise GhError("gh api %s did not answer within %d s" % (path, TIMEOUT_S))
    except OSError as e:
        raise GhError("cannot run gh (%s)" % e)
    if r.returncode:
        if r.returncode == NO_LOGIN_EXIT and (r.stderr or "").startswith(_NO_LOGIN):
            raise GhNotArmed("gh has no login: %s" % r.stderr.strip().splitlines()[0])
        raise GhError("gh api %s failed (%d): %s" % (path, r.returncode, r.stderr.strip() or r.stdout.strip() or "no output"))
    if not r.stdout.strip():
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise GhError("gh api %s answered something that is not JSON: %.200s" % (path, r.stdout.strip()))


def pages(path, key=None, cwd=None):
    """Every item of a paginated list, page after page until one is not full. `key` names the list inside an object
    answer (`check_runs`); without it the answer is the list. GhError when the last allowed page is still full."""
    items = []
    for page in range(1, MAX_PAGES + 1):
        sep = "&" if "?" in path else "?"
        got = api("%s%sper_page=%d&page=%d" % (path, sep, PER_PAGE, page), cwd=cwd)
        batch = (got or {}).get(key) if key else got
        if not isinstance(batch, list):
            raise GhError("gh api %s answered %s, not a list%s" % (path, type(got).__name__, " under " + key if key else ""))
        items += batch
        if len(batch) < PER_PAGE:
            return items
    raise GhError("gh api %s still had a full page after %d pages: the list is truncated" % (path, MAX_PAGES))


_SCP = re.compile(r"[^@/:]+@github\.com:", re.IGNORECASE)  # git's scp-like form, user@host:path, which has no scheme


def is_github(cwd):
    """True when the checkout's `origin` is on github.com (https, ssh or scp form); False with no origin or any other host."""
    r = subprocess.run(["git", "-C", cwd, "remote", "get-url", "origin"], capture_output=True, text=True)
    url = r.stdout.strip()
    if r.returncode or not url:
        return False
    if "://" not in url:
        return bool(_SCP.match(url))
    try:
        u = urllib.parse.urlsplit(url)
        return u.scheme.lower() in ("https", "ssh") and (u.hostname or "") == "github.com"
    except ValueError:
        return False


def _pr_number(pr):
    if isinstance(pr, bool) or not isinstance(pr, int) or pr < 1:
        raise ValueError("a PR is a positive number, got %r" % (pr,))
    return pr


def upsert_comment(pr, marker, body, cwd=None):
    """Edit in place the comment of `pr` that carries `marker`, or create one. `body` must carry the marker too, or the
    next call would not find it. Returns `created`, `updated` or `unchanged`."""
    pr = _pr_number(pr)
    if not marker or marker not in body:
        raise ValueError("the body must carry the marker %r, or the next run could not find the comment" % (marker,))
    base = "repos/{owner}/{repo}/issues"
    for c in pages("%s/%d/comments" % (base, pr), cwd=cwd):
        if marker in (c.get("body") or ""):
            if c["body"] == body:
                return "unchanged"
            api("%s/comments/%d" % (base, c["id"]), "PATCH", {"body": body}, cwd)
            return "updated"
    api("%s/%d/comments" % (base, pr), "POST", {"body": body}, cwd)
    return "created"
