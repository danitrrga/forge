"""`fwx wave close --phase DIR [--pr N] [--issue KEY]`: the close of a phase (12.4 T4): one review record at the PR's head that the review gate accepts.

Every part's review was judged over its own diff, so the records of the parts alone cannot show that a reviewer read every file of the phase
(core.record: `reviewer 1 (...) did not read <a file of the other part>`). The close computes the parcel of the whole phase (core.tags over the default branch's
merge-base to HEAD, with the tasks' tags and `ui` of the phase plan and its subparts), and asks for the seats that parcel owes (review.seats):
  - low: no record is owed, only the labels and the `Parcel:` line;
  - a phase of one part whose review already covered the base..head of the PR's head: that review stands, with no second pass (`reuse`): the record is built from
    the run's own files (the seats' last workers, what each read, the findings with their verdicts) and checked as the gate checks it;
  - else a closing review: a run of its own (`args.from == "close"`, run.py `close_review`) starts FRESH workers through orca.start for the seats over
    base..HEAD (run.py released each part's reviewers as they settled and finish() removed their worktrees, so none is reused). It writes nothing: a finding
    to fix ends it needs-owner.
The record is written to `<phase>/close-record.json`, checked by core.record, and posted with `fwx tags record --post --pr N`, the PR and the Linear issue
labelled by `fwx tags label` (a severity is only raised). With no GitHub origin, or no --pr, the post and the labels are SKIP lines and the record stays in
the phase folder. Prints `Parcel: <severity> [<tags>]: <why>` first: the line that goes to the top of the PR body.

`close(cwd, phase_dir, pr, issue, say, emit)` is the exit code, each line given to `emit` as it is known (the `Parcel:` line is the first, before the closing review's own progress lines): 0 done, 1 the record does not pass (or the closing review failed), 3 needs-owner;
WaveError for what stops it before anything is written. Imports the standard library, fwx.config, fwx.plan, fwx.plan_step, fwx.state, fwx.core and
execute.base, orca, prepare, review and run.
"""
import glob
import json
import os
import re
import subprocess
import sys

from fwx import config, plan, plan_step, state
from fwx.core import gh, record, tags, verify
from fwx.execute import prepare, review, run as run_mod
from fwx.execute.base import WaveError, out, require_top

RECORD_FILE = "close-record.json"
UNIT = re.compile(r"r\d+(-council|-sec)?\Z")
SEATS = {"": "reviewer", "-council": "council", "-sec": "security-reviewer"}


def _tasks(phase):
    """(the phase's plan data, every task of its plan and its subparts' plans, the parts: subpart folders, or the phase itself)."""
    paths = state.phase_paths(phase)
    try:
        data = plan.load_plan(paths["plan"])
    except (plan.PlanError, OSError) as e:
        raise WaveError("the plan of the phase cannot be read: %s" % e)
    parts = sorted(os.path.dirname(p) for p in glob.glob(os.path.join(phase, "*", "plan.md")))
    tasks = list(data["tasks"])
    for part in parts:
        try:
            tasks += plan.load_plan(state.phase_paths(part)["plan"])["tasks"]
        except (plan.PlanError, OSError) as e:
            raise WaveError("the plan of %s cannot be read: %s" % (os.path.basename(part), e))
    return data, tasks, parts or [phase]


def _merge_base(top, cfg, head):
    for name in sorted(verify.default_names(top, cfg)):
        for ref in ("refs/remotes/origin/" + name, "refs/heads/" + name):
            mb = out(top, "merge-base", head, ref)
            if mb:
                return mb
    raise WaveError("no default branch to compare %s with: set project.default_branch in the configuration" % head[:8])


def _files(top, base, head):
    """The files base...head changes, both names of a rename: what each reviewer of the record must have read."""
    try:
        return tags.changed(top, base, head)
    except tags.TagsError as e:
        raise WaveError(str(e))


def _steps(top, run):
    folder = os.path.join(config.fwx_dir(top), "runs", run)
    names = sorted((f for f in os.listdir(folder) if re.match(r"\d+-", f)), key=lambda f: int(f.split("-")[0])) if os.path.isdir(folder) else []
    found = []
    for name in names:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict):
            found.append(rec)
    return found


def record_of_run(top, st, head, parcel):
    """The review record the run `st` (its state.json) supports at `head`, or None when it holds no review. The seats are the units `rN`, `rN-council` and `rN-sec`:
    each seat's LAST worker is the reviewer (its dispatch is the session), the model is the run's (the council's fallback model when Orca could not start
    it), `looked_at` is everything the seat reported reading over the run, and the findings are the rows of every pass (the last row of an id wins; a
    fixed blocker is re-checked at the head when a pass came after it)."""
    steps = _steps(top, st["run"])
    reviews = [r for r in steps if r.get("step") == "review"]
    if not reviews:
        return None
    models = st["args"]["models"]
    fall = st.get("fallback")
    workers = {}
    for w in sorted(st.get("workers", {}).values(), key=lambda w: w.get("started") or 0):
        m = UNIT.match(w.get("unit") or "")
        if m:
            workers.setdefault(m.group(1) or "", []).append(w)
    looked = {}
    for r in steps:
        if r.get("step") == "findings":
            for unit, files in ((r.get("result") or {}).get("looked_at") or {}).items():
                looked.setdefault(unit, set()).update(files)
    revs = []
    for suffix, seat in SEATS.items():
        mine = workers.get(suffix)
        if not mine:
            continue
        units = {w["unit"] for w in mine}
        model = (fall or {}).get("model") if seat == "council" and fall else models["security_reviewer" if seat == "security-reviewer" else seat]
        revs.append({"model": model, "session": mine[-1].get("dispatch") or "%s/%s" % (st["run"], mine[-1]["unit"]),
                     "lens": "security" if seat == "security-reviewer" else "general",
                     "looked_at": sorted(set().union(*(looked.get(u, set()) for u in units)))})
    rows, last_findings = {}, -1
    for i, r in enumerate(steps):
        if r.get("step") == "findings":
            for row in (r.get("result") or {}).get("record") or []:
                rows[row["id"]] = dict(row, at=i)
            last_findings = i
    last_review = max(i for i, r in enumerate(steps) if r.get("step") == "review")
    findings = []
    for row in rows.values():
        at = row.pop("at")
        if row["severity"] == "blocker" and row["disposition"] == "fix" and last_review > at:
            row["rechecked_at"] = head
        findings.append(row)
    rec = {"version": 1, "head": head, "severity": parcel["severity"],
           "author": {"model": models["fixer"], "session": "run:%s" % st["run"]}, "reviewers": revs, "findings": findings}
    if fall:
        rec["fallback"] = fall["why"]
    return rec


def _reuse(top, part, base, head, parcel, files):
    """A record from a run of this single part whose last review covers `head`, when it passes the gate's rules: (record, run id), else None."""
    for st in reversed(run_mod.all_states(top)):
        args = st.get("args") or {}
        if os.path.realpath(args.get("part_dir") or "") != os.path.realpath(part) or args.get("from") == "close":
            continue
        reviews = [r for r in _steps(top, st["run"]) if r.get("step") == "review"]
        if not reviews or reviews[-1].get("result", {}).get("to") != head:
            continue
        rec = record_of_run(top, st, head, parcel)
        if rec and not record.record_problems(rec, parcel["severity"], head, files):
            return rec, st["run"]
    return None


def _fresh(top, cfg, phase, data, base, head, say):
    """The closing review: a run of its own, driven to its end. (status, line, state of the run)."""
    paths = state.phase_paths(phase)
    branch = out(top, "symbolic-ref", "--short", "-q", "HEAD")
    if not branch:
        raise WaveError("the checkout %s is on no branch (detached HEAD): the closing review runs on the phase branch" % top)
    prepare.need_orca("session")
    size = data["size"]["tag"]
    try:
        asked = prepare._security_why(data, paths["postmortem"], cfg)
    except WaveError:
        asked = []
    run = prepare._run_id(top, os.path.basename(phase) + "-close", head)
    args = {
        "run": run, "plane": "session", "unattended": False, "cap": prepare._cap(cfg, False), "linear": False, "part_dir": phase, "phase_dir": phase,
        "checkout": top, "branch": branch, "base": base, "isolation": "native",
        "paths": {"context": str(paths["context"]), "plan": str(paths["plan"]), "postmortem": str(paths["postmortem"]), "config": os.path.join(config.main_checkout(top), config.FILE)},
        "models": {"runner": prepare._model(cfg, "runner", "small"), "executor": {}, "fixer": prepare._model(cfg, "executor", size),
                   "reviewer": prepare._apart(cfg, "reviewer", size), "council": prepare._model(cfg, "council", size),
                   "review_verifier": prepare._model(cfg, "review-verifier", "small"), "security_reviewer": prepare._apart(cfg, "security-reviewer", size)},
        "agents": {r: config.agent(cfg, r) for r in ("executor", "reviewer", "council", "review-verifier", "security-reviewer")},
        "waves": [], "done": [], "plan_failures": [], "security": {"needed": bool(asked), "why": " and ".join(asked) or "not asked for"},
        "criteria": data["criteria"], "fix": None, "revert": [], "from": "close", "control_findings": [],
    }
    lock = run_mod.lock_branch(top, branch)  # held to the end of the process, as `wave run` holds it
    try:
        status, line, kept = run_mod.drive(args, top, {"control": None, "orchestrator": None}, None)
    finally:
        lock.close()
    for k in kept:
        say("kept %s: %s" % (k["worktree"], k["why"]))
    return status, line, run_mod.load_state(top, run)


def _fwx(top, *words):
    r = subprocess.run([sys.executable, run_mod.FWX] + list(words), cwd=top, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def close(cwd, phase_dir, pr, issue, say, emit):
    """The exit code: the module's text."""
    top = require_top(cwd)
    cfg = config.load(top)
    try:
        phase = plan_step.resolve(phase_dir)
    except plan_step.CannotRun as e:
        raise WaveError(str(e))
    head = out(top, "rev-parse", "HEAD")
    base = _merge_base(top, cfg, head)
    data, tasks, parts = _tasks(phase)
    parcel = review.parcel(top, {"tasks": tasks}, cfg, base, head)
    emit("Parcel: " + tags.line(parcel))
    files = _files(top, base, head)
    rec, how = None, None
    if parcel["severity"] == "low":
        emit("record: not owed (a low parcel needs no review)")
    else:
        got = _reuse(top, parts[0], base, head, parcel, files) if len(parts) == 1 else None
        if got:
            rec, how = got[0], "reused the review of run %s (it covered %s with no second pass)" % (got[1], head[:8])
        else:
            status, line, st = _fresh(top, cfg, phase, data, base, head, say)
            if status != "done" or not st:
                emit("closing review: %s" % line)
                return 3 if status == "needs-owner" else 1
            rec, how = record_of_run(top, st, head, parcel), "closing review run %s: fresh seats over %s..%s" % (st["run"], base[:8], head[:8])
            if rec is None:
                emit("closing review: run %s recorded no review pass" % st["run"])
                return 1
        emit("record: " + how)
        problems = record.record_problems(rec, parcel["severity"], head, files)
        path = os.path.join(phase, RECORD_FILE)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, indent=2, sort_keys=True)
            f.write("\n")
        if problems:
            emit("record: %s (written to %s)" % (problems[0], path))
            return 1
        emit("record: valid, written to %s" % path)
    github = gh.is_github(top)
    if not github:
        emit("post: SKIP (origin is not GitHub): the record stays in %s" % phase)
        emit("labels: SKIP (origin is not GitHub)")
        return 0
    if not pr:
        emit("post: SKIP (no --pr)")
        emit("labels: SKIP (no --pr)")
        return 0
    common = ["--base", base, "--phase", phase]
    code = 0
    if rec is not None:
        rc, text = _fwx(top, "tags", "record", "--post", "--pr", str(pr), *common, os.path.join(phase, RECORD_FILE))
        emit("post: " + (text.splitlines() or [""])[-1])
        code = code or (1 if rc == 1 else 0)
    rc, text = _fwx(top, "tags", "label", "--pr", str(pr), *common, *(["--issue", issue] if issue else []))
    for x in text.splitlines():
        emit("labels: " + x)
    return code or (1 if rc == 1 else 0)
