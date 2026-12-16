"""`fwx wave close --phase DIR [--pr N] [--issue KEY]`: the close of a phase (12.4 T4): one review record at the PR's head that the review gate accepts.

Every part's review was judged over its own diff, so the records of the parts alone cannot show that a reviewer read every file of the phase
(core.record: `reviewer 1 (...) did not read <a file of the other part>`). The close computes the parcel of the whole phase (core.tags over the default branch's
merge-base to HEAD, with the tasks' tags and `ui` of the phase plan and its subparts), and asks for the seats that parcel owes (review.seats):
  - low: no record is owed, only the labels and the `Parcel:` line;
  - a phase of one part whose review already covered the base..head of the PR's head: that review stands, with no second pass (`reuse`): the record is built from
    the run's own files (the seats' last workers, what each read, the findings with their verdicts) and checked as the gate checks it;
  - a closing review of this phase that already ended `done` at the head (finished by `fwx wave run --resume`, or a close whose post failed): reused the same way;
  - else a closing review: a run of its own (`args.from == "close"`, run.py `close_review`) starts FRESH workers through orca.start for the seats over
    base..HEAD, then fixes any findings, runs the gate and re-checks over the fix diff (bounded by the close run's own rounds; rounds exhausted or a
    trusted edit ends it needs-owner).
The record is written to `<phase>/research/close-record.json`, checked by core.record, and posted with `fwx tags record --post --pr N`, the PR and the Linear issue
labelled by `fwx tags label` (a severity is only raised). With no GitHub origin, or no --pr, the post and the labels are SKIP lines and the record stays in
the phase folder. Prints `Parcel: <severity> [<tags>]: <why>` first: the line that goes to the top of the PR body.

`close(cwd, phase_dir, pr, issue, say, emit, orchestrator=None)` is the exit code (the closing run steers `orchestrator`, as `wave run --orchestrator` does), each line given to `emit` as it is known (the `Parcel:` line is the first, before the closing review's own progress lines): 0 done, 1 the record does not pass (or the closing review failed), 3 needs-owner;
WaveError for what stops it before anything is written. Imports the standard library, fwx.config, fwx.plan, fwx.plan_step, fwx.state, fwx.core and
execute.base, orca, prepare, review and run.
"""
import json
import os
import re
import subprocess
import sys

from fwx import config, plan, plan_step, state
from fwx.core import gh, record, tags, verify
from fwx.execute import orca, prepare, review, run as run_mod
from fwx.execute.base import WaveError, out, require_top

RECORD_FILE = os.path.join("research", "close-record.json")  # where the .fwx naming rule of `forge commit` takes it
UNIT = re.compile(r"r\d+(-review|-council|-sec|-recheck)?\Z")  # `-council` is the second seat's unit in the run folders of an earlier phase
STATUS = {0: "done", 1: "failed", 3: "needs-owner"}
SEATS = {"": "reviewer", "-review": "council", "-sec": "security-reviewer", "-recheck": "reviewer"}


def _tasks(phase):
    """(the phase's plan data, every task of its plan and its subparts' plans, the parts: subpart folders, or the phase itself, the criteria of the phase and of each part, a part's namespaced `<part>/C<n>`)."""
    paths = state.phase_paths(phase)
    try:
        data = plan.load_plan(paths["plan"])
    except (plan.PlanError, OSError) as e:
        raise WaveError("the plan of the phase cannot be read: %s" % e)
    parts = [str(p) for p in state.subphases(phase) if state.phase_paths(p)["plan"].is_file()]
    tasks, criteria = list(data["tasks"]), list(data["criteria"])
    for part in parts:
        try:
            sub = plan.load_plan(state.phase_paths(part)["plan"])
        except (plan.PlanError, OSError) as e:
            raise WaveError("the plan of %s cannot be read: %s" % (os.path.basename(part), e))
        tasks += sub["tasks"]
        criteria += [dict(c, id="%s/%s" % (os.path.basename(part).split("-")[0], c["id"])) for c in sub["criteria"]]
    return data, tasks, parts or [phase], criteria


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


def _concluded(steps, i):
    """Whether a `findings` step after index `i` reached an end (`done` or `fix`): a pass that was asked for and never concluded is no re-check."""
    return any(r.get("step") == "findings" and (r.get("result") or {}).get("next") in ("done", "fix") for r in steps[i + 1:])


def _landed(steps, at, ident):
    """Whether the fix of finding `ident` (routed by the `findings` step at index `at`) landed: a later final merge that was ok and named it (or a follow-up repair
    final merge after the branch with `ident` cleared `findings_check` and hit a red check or conflict), and a review pass after that merge whose findings were concluded."""
    carried = set()
    for j in range(at + 1, len(steps)):
        r = steps[j]
        step = r.get("step")
        if step == "review":
            carried.clear()
        elif step == "integrate":
            args, res = r.get("args") or {}, r.get("result") or {}
            ids = set(args.get("findings") or [])
            bad = (res.get("findings_check") or {}).get("ok") is False or bool(res.get("locked"))
            if res.get("ok") is True:
                landed = ids | carried
                carried.clear()
                if args.get("final") and ident in landed:
                    nxt = [k for k in range(j + 1, len(steps)) if steps[k].get("step") == "review"]
                    return bool(nxt) and _concluded(steps, nxt[0])
            elif ids and not bad:
                carried |= ids
    return False


def _suffix(unit):
    """The seat suffix of a unit: `-council` of an earlier phase's run is `-review`."""
    s = UNIT.match(unit).group(1) or ""
    return {"-council": "-review"}.get(s, s)


def record_of_run(top, st, head, parcel):
    """The review record the run `st` (its state.json) supports at `head`, or None when it holds no review. The seats are the units `rN`, `rN-review` (`rN-council` in an earlier phase's run),
    `rN-sec` and `rN-recheck`: each unit's LAST worker is the entry (its dispatch is the session) and the model is the one that worker was STARTED with (the run's record of the start, so a
    relaunched or fallen-back seat is named as it ran; an older run without it, the configuration's); `looked_at` is strictly what that worker reported reading, `read_at` is the pass's `to`
    commit, and fix-diff passes (`rN-recheck`, re-seated `rN-sec`) carry `recheck: true`. Findings are the rows of every pass (the last row of an id wins); a finding routed `fix` is `fixed:`
    only when its fix landed and a later pass concluded (a fixed blocker is then re-checked at the head); otherwise it is `not fixed:` and a blocker stays open. When the council runs on Claude,
    by the run's fallback or by configuration, `fallback` says so (core.record: Opus and Sonnet then stand for the two families)."""
    steps = run_mod.steps(top, st["run"])
    reviews = [r for r in steps if r.get("step") == "review"]
    if not reviews:
        return None
    models = st["args"]["models"]
    fall = st.get("fallback")
    reads = {(r.get("result") or {}).get("pass"): (r.get("result") or {}).get("to") for r in reviews}
    recheck_units = {row["unit"] for r in reviews for row in (r.get("result") or {}).get("reviewers") or [] if row.get("recheck")}
    workers = {}
    for w in sorted(st.get("workers", {}).values(), key=lambda w: w.get("started") or 0):
        if UNIT.match(w.get("unit") or ""):
            workers[w["unit"]] = w  # the last worker of a unit is its reviewer: a relaunched seat is named as it ran
    looked = {}
    for r in steps:
        if r.get("step") == "findings":
            for unit, files in ((r.get("result") or {}).get("looked_at") or {}).items():
                looked.setdefault(unit, set()).update(files)
    revs, council_on_claude = [], None
    suffixes = list(SEATS)
    for unit, last in sorted(workers.items(), key=lambda kv: (int(kv[0].split("-")[0][1:]), suffixes.index(_suffix(kv[0])))):
        tag, suffix = unit.split("-")[0], _suffix(unit)
        seat = SEATS[suffix]
        model = last.get("model") or ((fall or {}).get("model") if seat == "council" and fall else models["security_reviewer" if seat == "security-reviewer" else seat])
        if seat == "council" and (last.get("agent") == "claude" or (not last.get("agent") and fall)):
            council_on_claude = (fall or {}).get("why") or "the council seat runs on Claude (agents.council): Opus and Sonnet stand for the two model families"
        seen = set(looked.get(unit, set()))
        entry = {"model": model, "session": last.get("dispatch") or "%s/%s" % (st["run"], last["unit"]),
                 "lens": "security" if seat == "security-reviewer" else "general", "looked_at": sorted(seen)}
        if reads.get(tag):
            entry["read_at"] = reads[tag]
        is_recheck = unit in recheck_units or suffix == "-recheck" or (
            suffix == "-sec" and any(_suffix(u) == "-sec" and int(u.split("-")[0][1:]) < int(tag[1:]) for u in workers))
        if is_recheck:
            entry["recheck"] = True
        revs.append(entry)
    rows = {}
    for i, r in enumerate(steps):
        if r.get("step") == "findings":
            for row in (r.get("result") or {}).get("record") or []:
                rows[row["id"]] = dict(row, at=i)
    findings = []
    for row in rows.values():
        at = row.pop("at")
        if row["disposition"] == "fix":
            if _landed(steps, at, row["id"]):
                if row["severity"] == "blocker":
                    row["rechecked_at"] = head
            else:
                row["why"] = row["why"].replace("fixed:", "not fixed:", 1) if row["why"].startswith("fixed:") else row["why"]
        findings.append(row)
    rec = {"version": 1, "head": head, "severity": parcel["severity"],
           "author": {"model": models["fixer"], "session": "run:%s" % st["run"]}, "reviewers": revs, "findings": findings}
    if council_on_claude:
        rec["fallback"] = council_on_claude
    return rec


def _reuse(top, phase, base, head, parcel, files):
    """A record from a closing review of `phase` (`args.from == "close"`, say one finished by `fwx wave run --resume`) that ended `done`, whose first review began at `base`,
    whose last review covers `head` and whose last findings concluded `done`, when it passes the gate's rules: (record, run id), else None. A run that failed or
    stopped is never reused: its findings were not all fixed. A part's own run reviews nothing (it ends at its gate), so it has no review to reuse."""
    for st in reversed(run_mod.all_states(top)):
        args = st.get("args") or {}
        if os.path.realpath(args.get("part_dir") or "") != os.path.realpath(phase) or args.get("from") != "close" or st.get("state") != "done":
            continue
        steps = run_mod.steps(top, st["run"])
        reviews = [r for r in steps if r.get("step") == "review"]
        done = [r for r in steps if r.get("step") == "findings"]
        if not reviews or reviews[0].get("result", {}).get("from") != base or reviews[-1].get("result", {}).get("to") != head or not done or (done[-1].get("result") or {}).get("next") != "done":
            continue
        rec = record_of_run(top, st, head, parcel)
        if rec and not record.record_problems(rec, parcel["severity"], head, files):
            return rec, st["run"]
    return None


def _fresh(top, cfg, phase, data, tasks, criteria, base, head, say, orchestrator=None):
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
                   "reviewer": prepare._apart(cfg, "reviewer", size, tasks), "council": prepare._model(cfg, "council", size),
                   "review_verifier": prepare._model(cfg, "review-verifier", "small"), "security_reviewer": prepare._apart(cfg, "security-reviewer", size, tasks)},
        "agents": {r: config.agent(cfg, r) for r in ("executor", "reviewer", "council", "review-verifier", "security-reviewer")},
        "waves": [], "done": [], "plan_failures": [], "security": {"needed": bool(asked), "why": " and ".join(asked) or "not asked for"},
        "criteria": criteria, "fix": None, "revert": [], "from": "close", "control_findings": [],
    }
    lock = run_mod.lock_branch(top, branch)  # held to the end of the process, as `wave run` holds it
    try:
        status, line, kept = run_mod.drive(args, top, {"control": None, "orchestrator": orchestrator}, None)
    finally:
        lock.close()
    for k in kept:
        say("kept %s: %s" % (k["worktree"], k["why"]))
    return status, line, run_mod.load_state(top, run)


def _fwx(top, *words):
    r = subprocess.run([sys.executable, run_mod.FWX] + list(words), cwd=top, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def last_line(phase_dir, code, lines):
    """The close's last line, which the chat reads: `close <phase> <done|failed|needs-owner>: <the step lines joined by "; ">`."""
    return "close %s %s: %s" % (os.path.basename(os.path.normpath(phase_dir)), STATUS[code], "; ".join(lines))


def close(cwd, phase_dir, pr, issue, say, emit, orchestrator=None):
    """The exit code: the module's text. With an orchestrator, the one end mail (`[<phase>] close <status>`, the last line as its body) goes from the close's own
    terminal after the last step; the closing run sends none of its own."""
    lines = []

    def keep(line):
        lines.append(line)
        emit(line)
    code = _close(cwd, phase_dir, pr, issue, say, keep, orchestrator)
    if orchestrator and code in (0, 1, 3):
        term = orca.own_terminal()
        if term is None:
            say("no live Orca terminal of its own: the end mail to %s was not sent" % orchestrator)
        else:
            top = require_top(cwd)
            body = os.path.join(config.fwx_dir(top), "close-end-mail.md")
            try:
                os.makedirs(os.path.dirname(body), exist_ok=True)
                with open(body, "w", encoding="utf-8", newline="\n") as f:
                    f.write(last_line(phase_dir, code, lines) + "\n")
                orca.send_status(term, orchestrator, "[%s] close %s" % (os.path.basename(os.path.normpath(phase_dir)), STATUS[code]), body)
            except (orca.OrcaError, OSError) as e:
                say("the end mail to %s was not sent: %s" % (orchestrator, e))
    return code


def _close(cwd, phase_dir, pr, issue, say, emit, orchestrator=None):
    top = require_top(cwd)
    cfg = config.load(top)
    try:
        phase = plan_step.resolve(phase_dir)
    except plan_step.CannotRun as e:
        raise WaveError(str(e))
    head = out(top, "rev-parse", "HEAD")
    base = _merge_base(top, cfg, head)
    data, tasks, _, criteria = _tasks(phase)
    parcel = review.parcel(top, {"tasks": tasks}, cfg, base, head)
    emit("Parcel: " + tags.line(parcel))
    files = _files(top, base, head)
    rec, how = None, None
    if parcel["severity"] == "low":
        emit("record: not owed (a low parcel needs no review)")
    else:
        shut = _reuse(top, phase, base, head, parcel, files)
        if shut:
            rec, how = shut[0], "reused the closing review of run %s (it covered %s)" % (shut[1], head[:8])
        else:
            status, line, st = _fresh(top, cfg, phase, data, tasks, criteria, base, head, say, orchestrator)
            if status != "done" or not st:
                emit("closing review: %s" % line)
                return 3 if status == "needs-owner" else 1
            head = out(top, "rev-parse", "HEAD")  # the closing run's fixes moved the branch: the record is for the head they made
            base = _merge_base(top, cfg, head)
            files = _files(top, base, head)
            moved = review.parcel(top, {"tasks": tasks}, cfg, base, head)
            if moved != parcel:
                parcel = moved
                emit("Parcel: " + tags.line(parcel))
            rec, how = record_of_run(top, st, head, parcel), "closing review run %s: fresh seats over %s..%s" % (st["run"], base[:8], head[:8])
            if rec is None:
                emit("closing review: run %s recorded no review pass" % st["run"])
                return 1
        emit("record: " + how)
        problems = record.record_problems(rec, parcel["severity"], head, files)
        path = os.path.join(phase, RECORD_FILE)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, indent=2, sort_keys=True)
            f.write("\n")
        if problems:
            emit("record: %s (written to %s)" % (problems[0], path))
            return 1
        emit("record: valid, written to %s" % path)
    github = gh.is_github(top)
    if not github:
        emit("post: SKIP (origin is not GitHub): the record stays in %s" % os.path.join(phase, RECORD_FILE))
        emit("labels: SKIP (origin is not GitHub)")
        return 0
    if not pr:
        emit("post: SKIP (no --pr)")
        emit("labels: SKIP (no --pr)")
        return 0
    common = ["--base", base, "--phase", phase]
    rc, text = _fwx(top, "tags", "label", "--pr", str(pr), *common, *(["--issue", issue] if issue else []))
    for x in text.splitlines():
        emit("labels: " + x)
    labels_failed = bool(rc)
    code = 1 if rc else 0
    branch = out(top, "symbolic-ref", "--short", "-q", "HEAD")
    pushed = out(top, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + branch) if branch else None
    if rec is not None and pushed != rec["head"]:
        emit("post: SKIP (origin/%s is not at %s: push the branch, then run the close again)" % (branch or "HEAD", rec["head"]))
        return 1  # a close that did not post is not done: exit 0 would let the orchestrator move on with the gate pending
    elif rec is not None:
        rc, text = _fwx(top, "tags", "record", "--post", "--pr", str(pr), *common, os.path.join(phase, RECORD_FILE))
        emit("post: " + (text.splitlines() or [""])[-1])
        code = code or (1 if rc else 0)  # any failure, `NOT RUN, NOT ARMED` (exit 2) included: a close that did not post is not done
    if labels_failed:  # the labels can raise a PR to owner-merges and the arm reads them from GitHub: without them it would compute low
        emit("merge: SKIP (labels failed; not arming without the PR's labels)")
        return code
    rc, text = _fwx(top, "tags", "arm", "--pr", str(pr))
    for x in text.splitlines():
        emit("merge: " + x)
    return code or (1 if rc not in (0, 1, 77) else 0)  # 1 (SKIP, owner merges, an untrusted gate) and 77 (NOT RUN) are not a failure; 2 (gh failed) is
