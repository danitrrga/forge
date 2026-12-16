"""GitHub CI as the gate of the end of a part (D26), and as the check of a base (D22).

`run(root, sha, cfg, say, timeout, protected)` is the gate `verify.verify(ci=True)` takes before it runs the project's checks. With a
GitHub origin, the CI workflow `CI_WORKFLOW` at `sha` and a `gh` that answers, it pushes the checkout's branch (`git push origin
refs/heads/<b>:refs/heads/<b>`: never forced, never a branch of `protected`, the default and production branches), finds the open pull
request of that branch or opens a draft one (once), and polls the `pull_request` runs of that workflow on `sha` until all are completed.
It returns the evidence dict, `{sha, clean, source: "ci", commands, rc}`: green (rc 0, one command `ci:<workflow>:run-<ids>` with rc 0)
only when at least one run ended and all ended `success`; red (rc 1, one command per failed job, `ci:<workflow>:run-<id>:<job>`, the run's
URL said) when one ended `failure`. It returns None, after one `say` line, only when the project has no CI the gate can use, and the caller runs the local gate: no
branch or a protected one, no GitHub origin, no CI file at `sha`. With CI it never lets the local gate stand in: a pull request that conflicts
(CI does not run on it) raises `Conflict`, which `verify` returns as `verify.CONFLICT` and `execute.integrate` answers by merging the default branch
into the phase branch; `gh` missing or not answering, a push that was rejected or failed, a run that ended any other way (cancelled, skipped), no
run within `NO_RUN_S`, no result within `timeout` raise `CiStop`, which `verify` returns as exit 2 (the owner decides). Fail closed, as the base
check does: not being able to ask is never green.

The only `git push` of lib/fwx is here, and it is not forced (tests/test_single_writer.py reads the code to check it): the gate runs
inside `fwx wave run`, where no session step can come between the final merge and the review, and a push writes the remote, not the branch.
`FWX_CI_POLL_S` and `FWX_CI_NO_RUN_S` shorten the two waits, for the tests.

`start(root, sha, cfg, say, protected)` and `look(root, pend, say)` are the same gate cut in two, for CI after every wave (`project.wave_ci`, execute/run.py): `start`
pushes (the same push, never forced) and returns the pending verdict at once; `look` is one look at it, by the head sha, so a resumed run asks again. The wave's
CI is never a stop: whatever cannot be asked or answered is "lost" and the final gate, unchanged, decides. A red verdict carries `tails` (`_log_tails`: per failed
job the end of its failed steps' log, redacted) for the fixer.

`base_green(top, base, say, cfg)` is D22's check of a base that came from the default branch: a green push run of `CI_WORKFLOW` on `base`. A
project with CI (`has_ci`) never falls back to the local checks: it waits for a run in progress and raises `CiStop` for any other answer but green.

Imports the standard library, fwx.sysutil, core.evidence and core.gh (and core.verify inside `_log_tails`, for its redaction: verify imports this module).
"""
import os
import re
import subprocess
import time
from urllib.parse import quote

from fwx import sysutil
from fwx.core import evidence, gh
from fwx.util import env_seconds

CI_WORKFLOW = ".github/workflows/ci.yml"  # the workflow whose last job is `All checks`; on a push to the default branch it runs every suite
CI_TIMEOUT_S = 20  # one `gh api` of the base check
GIT_TIMEOUT_S = 30
PUSH_TIMEOUT_S = 120
POLL_S = 15.0
NO_RUN_S = 300.0  # how long a pushed sha may have no run before CI is taken for not running it
_GITHUB = re.compile(r"(?:https?://(?:[^/@]+@)?|ssh://git@|git@)github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?\Z")


def _git(root, *args, timeout=GIT_TIMEOUT_S):
    """git in `root`, never asking for a password: the CompletedProcess, or one with exit 124 (out of time) or 127 (no git)."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(list(args), 124, "", "git %s did not finish in %d s" % (args[0], timeout))
    except OSError as e:
        return subprocess.CompletedProcess(list(args), 127, "", "cannot run git (%s)" % e)


def _first_line(text, limit=160):
    return ((text or "").strip().splitlines() or [""])[0][:limit]


def _repo(root):
    """((owner, repo), why not): the GitHub repository of `origin`."""
    r = _git(root, "remote", "get-url", "origin")
    url = r.stdout.strip() if r.returncode == 0 else ""
    configured = _git(root, "config", "--get", "remote.origin.url").stdout.strip()  # `get-url` applies `insteadOf`: a GitHub URL rewritten to a mirror still names the repository
    found = _GITHUB.match(url) or _GITHUB.match(configured)
    if not found:
        return None, "the origin is not a GitHub repository" if url else "no origin remote"
    return found.groups(), None


class CiStop(Exception):
    """The project has CI (`has_ci`) and CI cannot give the answer: the caller stops and the owner decides; the checks are never run here in its
    place. `detail` is the text for whoever reads the stop (the failed jobs of a red run)."""

    def __init__(self, why, detail="", red=False, tails=None):
        super().__init__(why)
        self.detail, self.red, self.tails = detail, red, tails or {}  # `tails`: a red run's failed jobs' log tails (`_log_tails`), for the fixer of the base  # `red`: CI ran the commit and it failed (a verdict), not an answer that is missing or undecided


class Conflict(Exception):
    """The pull request of the branch conflicts with its base, so CI does not run on it: the caller merges the base into the branch."""

    def __init__(self, number):
        super().__init__("pull request #%d conflicts with its base, and CI does not run on a conflicting pull request" % number)
        self.number = number


def has_ci(root, sha):
    """True when the project has CI at `sha`: the origin is a GitHub repository and `CI_WORKFLOW` is in the tree of `sha`."""
    return _repo(root)[0] is not None and _git(root, "cat-file", "-e", "%s:%s" % (sha, CI_WORKFLOW)).returncode == 0


def _failed_jobs(top, found, run_id):
    """The names of the failed jobs of a run, best effort (the run is red either way)."""
    try:
        got = gh.api("repos/%s/%s/actions/runs/%s/jobs?per_page=100" % (found[0], found[1], run_id), cwd=top) or {}
        return [j.get("name") for j in got.get("jobs") or [] if isinstance(j, dict) and j.get("conclusion") == "failure" and j.get("name")]
    except gh.GhError:
        return []


_STAMP = re.compile(r"\A\d{4}-\d\d-\d\dT[\d:.]+Z ?")
LOG_TIMEOUT_S = 60  # `gh run view --log-failed` downloads the logs of the run


def _log_tails(top, found, run_id, jobs):
    """{job: the end of its failed steps' log} for the failed `jobs` of a run, redacted and cut to `verify.tail`'s lines and characters (the fixer reads
    it, so it need not ask for the log). Best effort: a gh that is missing, slow or failing, or a log in another shape, gives {} and the fixer has the
    names, as before; this never changes a verdict."""
    from fwx.core import verify  # not at the top: core.verify imports this module
    if not jobs:
        return {}
    try:
        cmd = [sysutil.program("gh"), "run", "view", str(run_id), "-R", "%s/%s" % found, "--log-failed"]
        r = gh.retry(lambda: subprocess.run(cmd, cwd=top, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                            stdin=subprocess.DEVNULL, timeout=LOG_TIMEOUT_S))
    except (subprocess.TimeoutExpired, OSError):
        return {}
    if r.returncode != 0:
        return {}
    lines = {}
    for row in r.stdout.splitlines():  # `<job>\t<step>\t<timestamp> <line>`
        job, _, rest = row.partition("\t")
        if job in jobs and rest:
            step, _, text = rest.partition("\t")
            lines.setdefault(job, []).append("%s: %s" % (step, _STAMP.sub("", text)))
    return {job: verify.tail("\n".join(got)) for job, got in lines.items() if got}


def base_green(top, base, say, cfg):
    """True when GitHub has run `CI_WORKFLOW` on a push of the sha `base` to `project.default_branch` (that one name), at least once, and
    every such run is completed with the conclusion success. Only when that push query finds no run is the sha asked for in any event (a
    base that is a phase-branch commit, never pushed to the default branch, has the run of its pull request). A run queued or in progress is polled until it completes (`FWX_CI_POLL_S`), for at most
    `project.check_timeout_s`, and then judged. When the project has no CI (`has_ci` false: no GitHub origin, no workflow at `base`) any other
    answer is False with one stderr line saying why, and the caller runs the checks here. When it has CI, a red run, no run, a gh that is missing
    or fails, or a run still going at the limit raises CiStop: the checks are never run here in its place. No row is written for a CI answer."""
    def no(why):
        say("base checks: CI not used (%s); running the checks here" % why)
        return False

    def undecided(why, detail="", hint=""):
        if not has_ci(top, base):
            return no(why)
        raise CiStop("base %s: CI cannot show it green: %s%s" % (base[:8], why, hint), detail)

    found, why = _repo(top)
    if not found:
        return no(why)
    branch = ((cfg or {}).get("project") or {}).get("default_branch")
    if not isinstance(branch, str) or not branch:
        return undecided("project.default_branch is not set", hint=": set it so CI can be asked")
    limit = ((cfg or {}).get("project") or {}).get("check_timeout_s") or 1200
    poll, started = env_seconds("FWX_CI_POLL_S", POLL_S), time.monotonic()
    root = "repos/%s/%s/actions/runs?head_sha=%s" % (found[0], found[1], base)
    api = "%s&event=push&branch=%s&per_page=100" % (root, quote(branch, safe=""))  # the base of a run that came from the default branch
    anywhere = "%s&per_page=100" % root  # the base is a phase-branch commit that never got a push run: its pull request's run counts
    jq = '.workflow_runs[] | [.path, .status, (.conclusion // ""), (.id | tostring), (.html_url // "")] | @tsv'
    told = False

    def rows_of(query):
        try:
            cmd = [sysutil.program("gh"), "api", query, "--jq", jq]  # a read: gh.retry runs it again after a transient failure
            r = gh.retry(lambda: subprocess.run(cmd, cwd=top, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                                stdin=subprocess.DEVNULL, timeout=CI_TIMEOUT_S))
        except subprocess.TimeoutExpired:
            return undecided("gh did not answer in %d s" % CI_TIMEOUT_S)
        except OSError as e:
            return undecided("cannot run gh: %s" % e, hint=" (install or log in to gh)")
        if r.returncode != 0:
            return undecided("gh failed: %s" % ((r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[0][:120]), hint=" (install or log in to gh)")
        rows = [line.split("\t") + ["", "", "", "", ""] for line in r.stdout.splitlines()]
        return [x for x in rows if x[0].split("@")[0] == CI_WORKFLOW]  # a path may carry its ref, as in `_runs`

    while True:
        got = rows_of(api)
        if got is False:
            return False
        if not got:
            got = rows_of(anywhere)
            if got is False:
                return False
        if not got:
            return undecided("no run of %s for %s on %s or on any pull request: the base is a phase-branch commit that no CI has run" % (CI_WORKFLOW, base[:7], branch),
                             hint="; run `fwx wave run ... --from gate` to judge the head, or push it so the pull request's CI runs")
        if any(x[1] != "completed" for x in got):
            if not has_ci(top, base):
                return no("%s on %s is %s" % (CI_WORKFLOW, branch, ", ".join(sorted({x[1] for x in got if x[1] != "completed"}))))
            if time.monotonic() - started >= limit:
                return undecided("%s on %s was still running after %d s (project.check_timeout_s)" % (CI_WORKFLOW, branch, limit))
            if not told:
                told = True
                say("base checks: waiting for %s on %s (%s)" % (CI_WORKFLOW, base[:7], ", ".join(x[4] or x[3] for x in got if x[1] != "completed")))
            time.sleep(poll)
            continue
        bad = [x for x in got if x[2] != "success"]
        if bad:
            if not has_ci(top, base):
                return no("%s on %s is %s" % (CI_WORKFLOW, branch, ", ".join(sorted({" ".join(x[1:3]).strip() for x in bad}))))
            lines, tails = [], {}
            for x in bad:
                jobs = _failed_jobs(top, found, x[3])
                tails.update(_log_tails(top, found, x[3], jobs))
                lines.append("run %s %s: %s, failed jobs: %s" % (x[3], x[2] or "with no conclusion", x[4] or "no URL", ", ".join(jobs) or "none named"))
            raise CiStop("base %s is red in CI: %s" % (base[:8], "; ".join(lines)), "\n".join(lines), red=any(x[2] == "failure" for x in bad), tails=tails)  # a cancelled, skipped or unfinished run proves nothing: only `failure` is a red verdict
        say("base checks: CI passed %s (%s on %s, success)" % (base[:7], CI_WORKFLOW, branch))
        return True


def _pull(root, owner, repo, branch, cfg, say, info):
    """The number of the open pull request from `branch`: the one that exists, else a draft opened now (to the default branch, from
    `info`, GitHub's answer for the repository, when the project does not name it)."""
    base = "repos/%s/%s" % (owner, repo)
    open_ = gh.api("%s/pulls?state=open&head=%s" % (base, quote("%s:%s" % (owner, branch), safe=":/")), cwd=root)
    if isinstance(open_, list) and open_ and isinstance(open_[0], dict) and isinstance(open_[0].get("number"), int):
        return open_[0]["number"]
    target = ((cfg.get("project") or {}).get("default_branch")) or (info if isinstance(info, dict) else {}).get("default_branch")
    if not isinstance(target, str) or not target:
        raise gh.GhError("the default branch of %s/%s is not known: set project.default_branch" % (owner, repo))
    made = gh.api("%s/pulls" % base, "POST", {"title": "fwx: %s" % branch, "head": branch, "base": target, "draft": True,
                                              "body": "Opened by the fwx gate so that CI runs on the phase branch. The session marks it ready at the close."}, cwd=root)
    if not isinstance(made, dict) or not isinstance(made.get("number"), int):
        raise gh.GhError("GitHub did not answer with the number of the draft pull request")
    say("opened draft pull request #%d for %s" % (made["number"], branch))
    return made["number"]


def _runs(root, owner, repo, sha):
    """The `pull_request` runs of `CI_WORKFLOW` on `sha`: [{id, status, conclusion, html_url}]."""
    got = gh.api("repos/%s/%s/actions/runs?head_sha=%s&event=pull_request&per_page=100" % (owner, repo, sha), cwd=root) or {}
    runs = got.get("workflow_runs") if isinstance(got, dict) else None
    if not isinstance(runs, list):
        raise gh.GhError("GitHub answered the runs of %s with no workflow_runs" % sha[:7])
    return [r for r in runs if isinstance(r, dict) and str(r.get("path") or "").split("@")[0] == CI_WORKFLOW]


def _evidence(sha, commands, rc):
    return {"sha": sha, "clean": True, "source": evidence.CI_SOURCE, "commands": commands, "rc": rc}


def _verdict(root, owner, repo, sha, runs, say):
    """(evidence, None) for finished runs that decide the gate, (None, why) when they do not (`run` then stops: the project has CI, so the checks are not run here)."""
    failed = [r for r in runs if r.get("conclusion") == "failure"]
    if failed:
        commands, urls, tails = [], [], {}
        for r in failed:
            jobs = _failed_jobs(root, (owner, repo), r.get("id")) if isinstance(r.get("id"), int) else []  # the names are for the fixer; the run is red either way
            tails.update(_log_tails(root, (owner, repo), r.get("id"), jobs))
            url = r.get("html_url") if isinstance(r.get("html_url"), str) and r.get("html_url") else ""
            if url and url not in urls:
                urls.append(url)
            say("CI failed at %s: run %s, failed jobs: %s, %s" % (sha[:7], r.get("id"), ", ".join(jobs) or "none named", url or "no URL"))
            commands += [{"cmd": "ci:%s:run-%s:%s" % (CI_WORKFLOW, r.get("id"), j), "rc": 1} for j in jobs] or [{"cmd": "ci:%s:run-%s" % (CI_WORKFLOW, r.get("id")), "rc": 1}]
        ev = _evidence(sha, commands, 1)
        if urls:
            ev["urls"] = urls
        if tails:
            ev["tails"] = tails
        return ev, None
    odd = sorted({"run %s ended %s" % (r.get("id"), r.get("conclusion") or "with no conclusion") for r in runs if r.get("conclusion") != "success"})
    if odd:
        return None, "; ".join(odd)
    ids = ",".join(str(r.get("id")) for r in runs)
    return _evidence(sha, [{"cmd": "ci:%s:run-%s" % (CI_WORKFLOW, ids), "rc": 0}], 0), None


def _ready(root, sha, protected):
    """((owner, repo, branch), None) when CI can be asked about `sha` of the checkout's branch, else (None, why not): the checkout is on no branch or on a
    default or production one (`protected`: never pushed), the origin is no GitHub repository, or `CI_WORKFLOW` is not at `sha`."""
    branch = _git(root, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
    if not branch:
        return None, "the checkout is on no branch"
    if branch in protected:
        return None, "%s is a default or a production branch: the gate never pushes it" % branch
    found, why = _repo(root)
    if not found:
        return None, why
    if _git(root, "cat-file", "-e", "%s:%s" % (sha, CI_WORKFLOW)).returncode:
        return None, "%s is not at %s" % (CI_WORKFLOW, sha[:7])
    return found + (branch,), None


def run(root, sha, cfg, say, timeout, protected):
    """The evidence of the CI run of `sha`, or None when the project has no CI the gate can use (the local gate runs: no branch, a protected
    one, no GitHub origin, no CI file at `sha`). With CI, every other case raises: Conflict for a pull request that conflicts with its base,
    CiStop for the rest (`gh` missing or not answering, a rejected push, a run that ended any way but success or failure, no run within
    `NO_RUN_S`, no result within `timeout`): the checks are never run here in place of CI. `say` receives the progress lines."""
    def no(why):
        say("CI gate not used (%s); running the checks here" % why)
        return None

    def stop(why):
        say("CI gate stopped (%s); the checks are not run here, the project has CI" % why)
        raise CiStop(why)

    found, why = _ready(root, sha, protected)
    if not found:
        return no(why)
    owner, repo, branch = found
    try:
        info = gh.api("repos/%s/%s" % (owner, repo), cwd=root)  # gh answers before anything is pushed
    except gh.GhError as e:
        return stop("%s (install or log in to gh)" % _first_line(str(e)))
    pushed = _git(root, "push", "origin", "refs/heads/%s:refs/heads/%s" % (branch, branch), timeout=PUSH_TIMEOUT_S)
    if pushed.returncode:
        return stop("the push of %s failed: %s" % (branch, _first_line(pushed.stderr or pushed.stdout)))
    say("pushed %s at %s" % (branch, sha[:7]))
    poll, patience, started = env_seconds("FWX_CI_POLL_S", POLL_S), env_seconds("FWX_CI_NO_RUN_S", NO_RUN_S), time.monotonic()
    try:
        number = _pull(root, owner, repo, branch, cfg, say, info)
        say("waiting for CI on pull request #%d" % number)
        told = False
        while True:
            pr = gh.api("repos/%s/%s/pulls/%d" % (owner, repo, number), cwd=root) or {}
            if pr.get("mergeable") is False and (pr.get("head") or {}).get("sha") == sha:  # right after a push GitHub may still answer for the old head
                raise Conflict(number)
            runs = _runs(root, owner, repo, sha)
            if runs and not told:  # the run exists: its address, for whoever watches the wait
                told = True
                say("CI run %s" % ", ".join(str(r.get("html_url") or r.get("id")) for r in runs))
            waited = time.monotonic() - started
            if runs and all(r.get("status") == "completed" for r in runs):
                ev, why = _verdict(root, owner, repo, sha, runs, say)
                return ev if ev else stop(why)
            if not runs and waited >= patience:
                return stop("no run of %s for %s in %d s" % (CI_WORKFLOW, sha[:7], patience))
            if waited >= timeout:
                return stop("no result from CI in %d s (project.check_timeout_s)" % timeout)
            time.sleep(poll)
    except gh.GhError as e:
        return stop(_first_line(str(e)))


def start(root, sha, cfg, say, protected):
    """CI after a wave (`project.wave_ci`): push the checkout's branch at `sha` (never forced) and find or open its draft pull request, and return at once with
    the pending verdict `{sha, branch, number, since}` (the caller keeps it, in a file: a resume asks again by `sha`), or None, after one `say` line, when CI
    cannot be asked (the cases in which `run` returns None, a gh that does not answer, a push that was rejected): the final gate then is the one that decides.
    The wave's CI never stops the run."""
    found, why = _ready(root, sha, protected)
    if not found:
        say("wave CI not used (%s)" % why)
        return None
    owner, repo, branch = found
    try:
        info = gh.api("repos/%s/%s" % (owner, repo), cwd=root)
        pushed = _git(root, "push", "origin", "refs/heads/%s:refs/heads/%s" % (branch, branch), timeout=PUSH_TIMEOUT_S)
        if pushed.returncode:
            say("wave CI not started (the push of %s failed: %s)" % (branch, _first_line(pushed.stderr or pushed.stdout)))
            return None
        number = _pull(root, owner, repo, branch, cfg, say, info)
    except gh.GhError as e:
        say("wave CI not started (%s)" % _first_line(str(e)))
        return None
    say("pushed %s at %s: CI runs while the next wave starts" % (branch, sha[:7]))
    return {"sha": sha, "branch": branch, "number": number, "since": time.time()}


def look(root, pend, say):
    """One look at the pending verdict of `start`: ("running", None), ("done", the evidence dict, green or red like `run`'s) or ("lost", why): the pull
    request conflicts, a run ended any other way, no run appeared in `NO_RUN_S`, or gh does not answer. A lost verdict is not a failure: the final gate decides."""
    found, _why = _repo(root)
    if not found:
        return "lost", "the origin is no GitHub repository"
    owner, repo = found
    sha = pend["sha"]
    try:
        pr = gh.api("repos/%s/%s/pulls/%d" % (owner, repo, pend["number"]), cwd=root) or {}
        if pr.get("mergeable") is False and (pr.get("head") or {}).get("sha") == sha:
            return "lost", "pull request #%d conflicts with its base" % pend["number"]
        runs = _runs(root, owner, repo, sha)
        if not runs:
            if time.time() - pend["since"] >= env_seconds("FWX_CI_NO_RUN_S", NO_RUN_S):
                return "lost", "no run of %s for %s" % (CI_WORKFLOW, sha[:7])
            return "running", None
        if not all(r.get("status") == "completed" for r in runs):
            return "running", None
        ev, why = _verdict(root, owner, repo, sha, runs, say)
        return ("done", ev) if ev else ("lost", why)
    except gh.GhError as e:
        return "lost", _first_line(str(e))
