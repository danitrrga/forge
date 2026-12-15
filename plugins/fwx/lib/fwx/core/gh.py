# copied-from: marshal-factory lib/github/pulls.ts (`upsertComment`) @999ad209598517a4c826073b5a0edc2a4097a4fa, ported to
# `gh api`.
"""The thin adapter over `gh api`: API calls, pagination, and the one marked comment on a PR.

Every call is `gh api <path>` run in the repository's checkout (`{owner}` and `{repo}` in a path are gh's placeholders for
the checkout's remote), with the caller's environment (`gh` reads its own token). A failure of `gh` is `GhError` with gh's
own message; a list that is still full after MAX_PAGES pages is `GhError` too, because a truncated list is a wrong answer.

`upsert_comment(pr, marker, body)` edits in place the comment of the PR that carries `marker`, or creates one: it returns
`"created"`, `"updated"` or `"unchanged"` (the body already is the one asked for). The comments are read page by page.

`origin(cwd)` is the `(owner, name)` of the checkout's origin on github.com (None for another host or none), and `is_github(cwd)` whether
there is one, so a caller can SKIP GitHub for another host.

A missing `gh` or a missing login is `GhNotArmed` (a `GhError`): the caller says NOT RUN, NOT ARMED instead of answering with an
empty list.

One retry rule for reads (`retry`, which `api` applies and `ci_gate.base_green` calls around its own `gh` run): a read that fails on
a transient error (a timeout, an HTTP 5xx, a connection reset, an EOF) is run again, TRIES in all, after a backoff of
`FWX_GH_BACKOFF_S` seconds (BACKOFF_S) times the number of tries so far. A read is a GET, or a POST to `graphql` whose query, past
leading whitespace and `#` comments, does not start with `mutation`: `api` decides it from the method, the path and the body. A
write, an HTTP 4xx and a missing `gh` or login are called once.

Imports only the standard library, fwx.sysutil and fwx.util.
"""
import json
import re
import subprocess
import time
import urllib.parse

from fwx import sysutil
from fwx.util import env_seconds

PER_PAGE = 100
MAX_PAGES = 30
TIMEOUT_S = 60
TRIES = 3
BACKOFF_S = 2.0


class GhError(Exception):
    """`gh` failed, is missing, or answered something that is not what was asked for."""


class GhNotArmed(GhError):
    """`gh` is not installed or has no login: nothing was asked of GitHub, so no answer is not an empty answer."""


NO_LOGIN_EXIT = 4  # gh's own "authentication required" exit code, with this first line of its message
_NO_LOGIN = "To get started with GitHub CLI"


_TRANSIENT = re.compile(r"HTTP 5\d\d|time(?:d )?\s?out|connection reset|\bEOF\b", re.IGNORECASE)


def is_read(path, method="GET", body=None):
    """True for a call that changes nothing on GitHub, so that doing it twice is harmless: a GET, or a POST to `graphql` whose query,
    past leading whitespace and `#` comments, is not a mutation. A POST to graphql with no query text is not known to be a read."""
    if method == "GET":
        return True
    if method != "POST" or path != "graphql" or not isinstance(body, dict) or not isinstance(body.get("query"), str):
        return False
    lines = [x.strip() for x in body["query"].splitlines()]
    text = next((x for x in lines if x and not x.startswith("#")), "")
    return bool(text) and not text.startswith("mutation")


def retry(run):
    """The result of `run()`, a function that runs `gh` once and returns its CompletedProcess or raises TimeoutExpired, run again after a
    transient failure (a timeout, or a non-zero exit whose message `_TRANSIENT` knows) up to TRIES in all. The last try's result is
    handed back, or its TimeoutExpired raised; any other exception (gh not found) ends it at once."""
    for tried in range(1, TRIES + 1):
        try:
            r = run()
        except subprocess.TimeoutExpired:
            if tried == TRIES:
                raise
        else:
            if not r.returncode or tried == TRIES or not _TRANSIENT.search("%s\n%s" % (r.stderr or "", r.stdout or "")):
                return r
        time.sleep(env_seconds("FWX_GH_BACKOFF_S", BACKOFF_S) * tried)


def api(path, method="GET", body=None, cwd=None):
    """The JSON `gh api` answers for `path` (None for an empty answer). `body` (a dict) is sent as the JSON request. A read is retried after
    a transient failure (see `retry`); a write is called once."""
    try:
        cmd = [sysutil.program("gh"), "api", "--method", method, path] + (["--input", "-"] if body is not None else [])
        once = lambda: subprocess.run(cmd, cwd=cwd, input=None if body is None else json.dumps(body), capture_output=True,
                                      text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
        r = retry(once) if is_read(path, method, body) else once()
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


def origin(cwd):
    """(owner, name) of the checkout's `origin` when it is on github.com (https, ssh or scp form), else None: no origin, another host,
    or a URL that names no repository."""
    r = subprocess.run(["git", "-C", cwd, "remote", "get-url", "origin"], capture_output=True, text=True)
    url = r.stdout.strip()
    if r.returncode or not url:
        return None
    if "://" not in url:
        if not _SCP.match(url):
            return None
        path = url.split(":", 1)[1]
    else:
        try:
            u = urllib.parse.urlsplit(url)
            if u.scheme.lower() not in ("https", "ssh") or (u.hostname or "") != "github.com":
                return None
        except ValueError:
            return None
        path = u.path
    parts = [x for x in path.strip("/").removesuffix(".git").split("/") if x]
    return (parts[0], parts[1]) if len(parts) == 2 else None


def is_github(cwd):
    """True when the checkout's `origin` is on github.com and names a repository."""
    return origin(cwd) is not None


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
