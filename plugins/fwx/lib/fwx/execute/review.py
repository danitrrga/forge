"""Read a review pass: `fwx wave review` writes its briefs, `fwx wave findings` reads what the reviewers and the verifier returned (09.5 T53).

`review(cwd, part_dir, run, frm, to, security, steps)` numbers the pass (`r1`, `r2` ... by the `review` calls the run's own files record) and writes the
brief of the reviewer, and of the security reviewer when `security` is set, the post-mortem asks for it (`security_review`) or the run's last
`wave merge --final` named a protected path (execute.js: `A.security.needed || st.protected.length > 0`). `next` is `launch`: the session launches
each agent of `reviewers` with its brief, then calls `findings`.

`findings(cwd, part_dir, run, lines, verdicts, control, steps)` is `wave findings`. `lines` are the last lines of the reviewers' replies, every
reviewer of the pass each time (a reviewer whose line is missing or unusable is a miss); `verdicts` is the last line of the verifier's reply. It
decides what reviewPass() of execute.js decides at d348f8d (readReview, validFinding, the criteria rule, asFinding, the routing of the verdicts) and
prints `next`:
  relaunch  nothing usable from `relaunch[*].unit`, the first time: launch it again with its brief and `note`, no round spent
  stop      a second miss: the run ends failed with `why` (`gap` is the line for the part report)
  verify    more than three items: the verifier's brief is `brief`, its unit `unit`; call `findings --verdicts` with its reply
  fix       `ids` are to be fixed: `why` is the text of `fwx wave fix --why`, `brief` the fixer's, `unit` its unit (what `wave report --unit` takes), `head` the BASE it
            starts from, `ids` the value of `wave merge --findings`
  owner     no brief could be written for the fixer (a protected path or a critical parcel no longer stops the run here: the PR it ends in waits for the owner's merge)
  done      nothing to fix; `file` are the reviewer's large `outside` items, for the session to file as Linear issues
Every result also carries `items` (the pass's findings with their ids), `outside_of` (the outside item each id came from), `reported`, `criteria`
and the groups `fix`, `consider`, `note`, `dismissed`, `file` with `routes` (id -> group): what the part report reads.

The one behaviour that is not a port is the threshold: the verifier runs only above `THRESHOLD` items (D10), where execute.js ran it on any. Below
it every item is fixed, a large `outside` item excepted (it is too big for a round: it goes to `file`).
D25 (09-trim): an item of severity `low` (the verifier's, else the reviewer's) goes to `consider`, never to `fix`: only medium and high cost a fix
round and a new gate. So does an item whose file no commit of the worktree can carry (`_uncommittable`: under `.fwx/`, outside the worktree, or git-ignored and
untracked), and it counts nothing towards the threshold.

State is read from the run's own recorded calls (`steps`, oldest first), never from variables of a running script: the pass, its items, and the
misses of each unit (a unit's name holds its pass, so a miss of one pass never counts in the next). Only a `report.json` inside the folder
`fwx scratch new <run> <unit>` makes is read. Imports the standard library, fwx.config, fwx.plan, fwx.state and execute.base,
brief, integrate, prepare and report.
"""
import json
import os
import re

from fwx import config, plan, state
from fwx.core import evidence, tags, trusted
from fwx.execute import brief, integrate, prepare
from fwx.execute.base import WaveError, git, out, require_top
from fwx.execute.report import match_reply, norm_path, outside_problem, read_report, read_report_json
from fwx.util import nonblank

THRESHOLD = 3
REVIEW_LINE = re.compile(r"reviewed (\S+) looked_at=(\d+) findings=(\d+) criteria_no=(\d+) criteria_unproven=(\d+)\Z")
VERDICT_LINE = re.compile(r"verdicts (\S+)\Z")
VERDICTS = ("fix", "consider", "note", "dismiss")
SEVERITIES = ("none", "low", "medium", "high")
CATCHABLE = ("code", "check", "rule", "none")
# The one table from this module's findings onto core.record's (12.4 T3): a finding's severity (the verifier's, else the reviewer's) and the group its route put it in.
RECORD_SEVERITY = {"high": "blocker", "medium": "should", "low": "nit", "none": "nit"}
RECORD_DISPOSITION = {"fix": "fix", "consider": "consider", "note": "consider", "dismissed": "dismiss", "file": "consider"}
MET = ("yes", "no", "unproven")
OUTSIDE = {"reviewer": "O", "council": "CO"}  # the prefix of the ids of a seat's `outside` items: the security reviewer's are `SO<k>`


def _protected(steps):
    """The protected paths the run's last `wave merge --final` named."""
    for rec in reversed(steps):
        if rec.get("step") == "integrate" and (rec.get("args") or {}).get("final"):
            return [p for p in (rec.get("result") or {}).get("protected") or [] if isinstance(p, str)]
    return []


def _evidence(steps, head):
    """The evidence line of the run's last `wave merge --final` when its gate passed at `head`, else None."""
    for rec in reversed(steps):
        if rec.get("step") == "integrate" and (rec.get("args") or {}).get("final"):
            ran = (rec.get("result") or {}).get("verify") or {}
            line = ran.get("line") if rec.get("exit") == 0 and ran.get("rc") == 0 else None
            return line if isinstance(line, str) and line.split()[1:2] == [head] else None
    return None


def _context(top, part_dir, run):
    """(plan data, owner paths, ctx) of the part, as the briefs of `wave merge` take them. A phase folder with subphases (the close of a phase) holds, beside its
    own, every subpart's criteria, namespaced `<part>/C<n>` (`18.2/C1`) and every subpart's tasks, and ctx names each subpart's plan."""
    part = integrate._resolve_part(part_dir)
    try:
        data = plan.load_plan(state.phase_paths(part)["plan"])
        subs = {os.path.basename(str(s)): plan.load_plan(state.phase_paths(s)["plan"]) for s in state.subphases(part)}
    except (plan.PlanError, OSError) as e:
        raise WaveError("the plan of the part cannot be read: %s" % e)
    data = dict(data, criteria=list(data["criteria"]), tasks=list(data["tasks"]))
    for name, sub in subs.items():
        data["criteria"] += [dict(c, id="%s/%s" % (name.split("-")[0], c["id"])) for c in sub["criteria"]]
        data["tasks"] += sub["tasks"]
    owner = state.phase_paths(integrate._owner_dir(part))
    paths = {"context": str(owner["context"]), "plan": str(state.phase_paths(part)["plan"])}
    if subs:
        paths["subplans"] = {name: str(state.phase_paths(os.path.join(part, name))["plan"]) for name in subs}
    return data, owner, {"run": run, "part": os.path.basename(part), "folder": brief.folder_of(config.fwx_dir(top), run), "paths": paths}


def _write(path, facts, text):
    missing = [p for p in facts["context_files"] if not os.path.isfile(p)]
    if missing:
        raise WaveError("%s: CONTEXT names %s, which is not there" % (facts["unit"], ", ".join(missing)))
    try:
        brief.put(path, text)
    except OSError as e:
        raise WaveError("cannot write %s: %s" % (path, e))
    return path


# ---------------------------------------------------------------------------------------------------- wave review

def parcel(top, data, cfg, base, to):
    """The parcel {severity, tags, why} of the part's own files over `base..to` (12.4): the highest floor of its paths in the catalogue the base holds, the
    planner's tags of the plan's tasks, `protected_paths`, the trusted edits of the checks and a `ui` task. WaveError when it cannot be computed."""
    try:
        catalogue, _ = tags.load(top, base)
        planner = list(dict.fromkeys(t for task in data["tasks"] for t in task.get("tags") or []))
        paths = integrate._changed(top, base, cfg, to)
        recipe = trusted.raw_commands(cfg["project"]["checks"] or []) or None
        edits = trusted.trusted_edits(paths, recipe, setup=cfg["project"]["worktree_setup"] or ())
        return tags.classify(paths, catalogue, tags=planner, protected=cfg["project"]["protected_paths"] or [], trusted=edits,
                             ui=any(task["ui"] for task in data["tasks"]))
    except tags.TagsError as e:
        raise WaveError("the parcel of %s..%s cannot be computed: %s" % (base[:8], to[:8], e))


def seats(severity, security=False):
    """The seats a parcel of `severity` owes, in order: low none; medium one reviewer; high also the council seat (the second family); critical, or `security`
    (the post-mortem or a protected path asked for it), also the security reviewer."""
    out = ["reviewer"] * (severity != "low") + ["council"] * (tags.rank(severity) >= tags.rank("high"))
    return out + ["security-reviewer"] * (severity == "critical" or bool(security))


UNIT = {"reviewer": ("", "review-%s"), "council": ("-review", "review-%s-review"), "security-reviewer": ("-sec", "review-%s-sec"), "recheck": ("-recheck", "review-%s-recheck")}


def _critical_floor(top, cfg, base, frm, to):
    """Whether the paths of `frm..to` alone reach a critical floor in the base's catalogue (a protected path included), whatever the phase's own tags are."""
    paths = integrate._changed(top, frm, cfg, to)
    if not paths:
        return False
    try:
        catalogue, _ = tags.load(top, base)
        edits = trusted.trusted_edits(paths, trusted.raw_commands(cfg["project"]["checks"] or []) or None, setup=cfg["project"]["worktree_setup"] or ())
        return tags.classify(paths, catalogue, protected=cfg["project"]["protected_paths"] or [], trusted=edits)["severity"] == "critical"
    except tags.TagsError as e:
        raise WaveError("the parcel of %s..%s cannot be computed: %s" % (frm[:8], to[:8], e))


def review(cwd, part_dir, run, frm, to, security, steps):
    """(0, result): the pass's briefs. Raises WaveError for what stops it before it writes anything.
    The seats follow the parcel of the run's base..`to`, recomputed at each pass: a seat that never ran reads the whole run from its base, a seat that ran reads the
    commits since `frm`. After a fix round (DTC-304) the seats that ran are replaced by one `recheck` (unit `rN-recheck`, role reviewer) over the fix diff, whose brief names
    the fixed findings and lists the phase's files; the security reviewer is seated again, over the fix diff, only when it ran and a fixed finding is its own or the fix
    reaches a critical floor; a seat newly owed reads the whole run. A parcel that owes no seat has `reviewers: []` and `next: done`."""
    top = require_top(cwd)
    for ref in (frm, to):
        if out(top, "rev-parse", "--verify", "--quiet", ref + "^{commit}") is None:
            raise WaveError("%s is not a commit of this repository" % ref)
    data, owner, ctx = _context(top, part_dir, run)
    try:
        cfg = config.load(top)
        asked = prepare._security_why(data, owner["postmortem"], cfg)  # as `wave new` decides it: a small plan may have no post-mortem
    except (config.ConfigError, state.StateError) as e:
        raise WaveError(str(e))
    prior = [r for r in steps if r.get("step") == "review"]
    base = ((prior[0].get("result") or {}).get("from") if prior else None) or frm
    ran = {s for r in prior for s in (r.get("result") or {}).get("seats") or []}
    last = _newest(steps, "findings")
    fixed = bool(prior) and (last or {}).get("next") == "fix"
    p = parcel(top, data, cfg, base, to)
    tag = "r%d" % (1 + len(prior))
    protected = _protected(steps)
    gate_line = _evidence(steps, out(top, "rev-parse", "--verify", "--quiet", to + "^{commit}"))
    why = (["--security"] if security else []) + asked + (["the last final merge named a protected path"] if protected else [])
    wants = bool(why)
    why += ["the parcel is critical"] * (p["severity"] == "critical")
    goal = plan.section(owner["context"], "Intent")
    prototypes = plan.section(owner["context"], "Approved UI") if any(x["ui"] for x in data["tasks"]) else None
    made, seen = [], []
    owed = seats(p["severity"], wants)
    plan_ = []  # (seat, start, whole)
    if fixed and owed:
        plan_.append(("recheck", frm, False))
    for seat in owed:
        if not prior:
            plan_.append((seat, frm, True))
        elif seat not in ran:
            plan_.append((seat, base, True))
        elif not fixed:
            plan_.append((seat, frm, False))
        elif seat == "security-reviewer" and (any((last.get("seat_of") or {}).get(i) == seat for i in last.get("ids") or []) or _critical_floor(top, cfg, base, frm, to)):
            plan_.append((seat, frm, False))
    for seat, start, whole in plan_:
        suffix, name = UNIT[seat]
        kind = "security-reviewer" if seat == "security-reviewer" else "reviewer"
        unit = tag + suffix
        recheck = seat == "recheck"
        diff_files = integrate._changed(top, start, cfg, to)
        # an earlier recheck stops counting once the head moves, so a later one lists every file the fixes changed since the first review, not only its own round's
        own = integrate._changed(top, (prior[0].get("result") or {}).get("to") or start, cfg, to) if recheck else diff_files
        only = diff_files if diff_files != sorted(integrate._diff_names(top, "%s..%s" % (start, to))) else None
        want_crit = kind == "reviewer" and not recheck
        facts = brief.review_facts(kind, tag, unit, start, to, ctx, criteria=data["criteria"] if want_crit else (), protected=protected, only=only,
                                   goal=goal if want_crit else None, prototypes=prototypes if want_crit else None, whole=whole, files=own, evidence=gate_line,
                                   fixed=last.get("fix") or [] if recheck else ())
        row = {"role": kind, "unit": unit, "brief": _write(brief.review_path(ctx["folder"], name % tag), facts, brief.render_review(facts))}
        made.append(dict(row, seat=seat) if seat == "council" else dict(row, recheck=True) if recheck or (fixed and not whole) else row)
        seen.append(seat)
    common = {"pass": tag, "from": frm, "to": to, "reviewers": made, "seats": seen, "security": " and ".join(why) or "not asked for", "protected": protected, "parcel": p}
    if not made:
        return 0, dict(common, next="done", why="the parcel is %s: no review is owed" % p["severity"])
    return 0, dict(common, next="launch", why="launch each reviewer with its brief, then `fwx wave findings --run %s --report \"<last line of each reply>\"...`" % run)


# ---------------------------------------------------------------------------------------------------- reading a reviewer

def _valid(f):
    return (isinstance(f, dict) and all(nonblank(f.get(k)) for k in ("id", "file", "claim", "evidence"))
            and isinstance(f.get("line"), int) and not isinstance(f.get("line"), bool) and f.get("severity") in brief.SEVERITY)


def _read_review(top, line, run, unit, want=()):
    """None when the line names no report of `unit`; else (report, rejection): the report is None for a miss, and the rejection is the
    reason when the report was read but is one to write again. `want` are the criterion ids the report must answer (the general reviewer's)."""
    m, file = match_reply(REVIEW_LINE, 1, top, line, run, unit)
    if not m:
        return None
    if int(m.group(2)) == 0:
        return None, None
    rep, why = read_report(file)
    if rep is None:
        return None, why
    if not isinstance(rep, dict) or not isinstance(rep.get("looked_at"), list) or not rep["looked_at"]:
        return None, "`looked_at` lists the files you read, and it is empty or missing"
    if not isinstance(rep.get("findings"), list):
        return None, "`findings` is a list (empty when there is none)"
    if not isinstance(rep.get("criteria"), list):
        return None, "`criteria` is a list, one result per criterion of the plan"
    for k, f in enumerate(rep["findings"], 1):
        if not _valid(f):
            return None, "finding %d needs `id`, `file`, `claim` and `evidence` as text, an integer `line` and a `severity` of %s" % (k, ", ".join(brief.SEVERITY))
    # a defect nearby is an `outside` item with its fix; a reviewer fixes nothing and files nothing, so `issue` is null
    why = outside_problem(rep, "reviewer", False)
    if why:
        return None, why
    rep["outside"] = rep.get("outside", [])
    for c in rep["criteria"]:
        if not (isinstance(c, dict) and isinstance(c.get("id"), str) and c.get("met") in MET and isinstance(c.get("evidence"), str)):
            return None, "each criterion is `{id, met (one of %s), evidence}`, got %s" % (", ".join(MET), json.dumps(c)[:80])
        # a criterion that is not met is also a finding: a report where no finding names it lacks what it was asked for
        if c["met"] == "no" and not any(c["id"] in "%s %s" % (f["claim"], f["evidence"]) for f in rep["findings"]):
            return None, "criterion %s is not met and no finding names it: the claim or the evidence of the finding that reports it contains `%s`" % (c["id"], c["id"])
    left = [i for i in want if i not in {c["id"] for c in rep["criteria"]}]
    if left:  # `criteria: []` would otherwise let a review with nothing checked end as done
        return None, "the report has no result for criteria %s: `criteria` holds one entry per criterion of the plan" % ", ".join(left)
    return rep, None


def _prior(steps, unit):
    """(misses, rejection) of a unit: the `relaunch` results of the run's `findings` calls that named it."""
    n, rejected = 0, None
    for rec in steps:
        if rec.get("step") != "findings":
            continue
        for x in (rec.get("result") or {}).get("relaunch") or []:
            if x.get("unit") == unit:
                n += 1
                rejected = rejected or x.get("rejected")
    return n, rejected


def _result(next_, tag, **kw):
    r = {"next": next_, "why": "", "pass": tag, "unit": None, "ids": [], "brief": None, "head": None, "reported": 0, "items": [], "outside_of": {},
         "fix": [], "consider": [], "note": [], "dismissed": [], "file": [], "routes": {}, "criteria": [], "relaunch": [], "gap": None}
    r.update(kw)
    return r


def _missed(steps, tag, misses, **kw):
    """The result for units that returned nothing usable: a launch again with no round spent, or, for a unit that already had that, the end of the run.
    `misses` are {role, unit, brief, rejected, note}."""
    for m in misses:
        prior, earlier = _prior(steps, m["unit"])
        rejected = m["rejected"] or earlier
        if prior >= 1:
            why = "%s returned a report that was rejected: %s" % (m["role"], rejected) if rejected else "%s did not return" % m["role"]
            return _result("stop", tag, why=why, gap=why, **kw)
    why = "; ".join("%s %s: %s" % (m["role"], m["unit"], m["rejected"] or m["note"].strip() or "no usable report") for m in misses)
    return _result("relaunch", tag, why=why, relaunch=[dict(m, note=m["note"] or ("\nYour last report was rejected, so write it again: %s." % m["rejected"] if m["rejected"] else ""))
                                                       for m in misses], **kw)


# ---------------------------------------------------------------------------------------------------- the items of a pass

def _as_finding(ident, o):
    """An `outside` item as the finding a fixer or the verifier takes, of severity low: a defect the diff did not make is considered, not fixed, unless the
    verifier raises it."""
    return {"id": ident, "file": norm_path(re.sub(r":\d+\Z", "", o["where"])), "line": int(o["where"].rsplit(":", 1)[1]), "claim": o["what"],
            "evidence": "seen outside the diff or the task, not made by it; the fix its finder proposes: " + o["fix"], "severity": "low"}


def _items(tag, units, reports, control):
    """(items, outside_of, criteria, seat_of): the findings of the pass in order, ids prefixed by it (`r1-F1`: a reviewer numbers from F1 every time, and
    `wave merge --findings` and `wave revert` find a commit by its id); an `outside` item of a reviewer is one too, numbered `O<k>` (`SO<k>` for the
    security reviewer's). `seat_of` is the seat each id came from (a control finding has none)."""
    items, outside_of, seen, criteria, seat_of, who = [], {}, set(), {}, {}, [None]

    def take(f, o=None):
        ident = "%s-%s" % (tag, re.sub(r"[^A-Za-z0-9._-]", "_", str(f["id"])))
        while ident in seen:
            ident += ".x"
        seen.add(ident)
        items.append(dict({k: f[k] for k in brief.FINDING_KEYS}, id=ident))
        if who[0]:
            seat_of[ident] = who[0]
        if o is not None:
            outside_of[ident] = o

    for role, unit in units:
        rep = reports[unit]
        who[0] = role
        for f in rep["findings"]:
            take(f)
        for k, o in enumerate(rep["outside"], 1):
            take(_as_finding("%s%d" % (OUTSIDE.get(role, "SO"), k), o), o)
        for c in rep["criteria"]:
            criteria[c["id"]] = {"id": c["id"], "met": c["met"], "evidence": c["evidence"]}
    who[0] = None
    if tag == "r1" and control:
        for f in control:
            take(f)
    return items, outside_of, list(criteria.values()), seat_of


def _large(outside_of, ident):
    o = outside_of.get(ident)
    return o is not None and o["size"] == "large"


def _uncommittable(top, it, outside_of):
    """No commit of the worktree `top` can carry a finding's file: it is under `.fwx/` (executors may not write there), outside `top`, or git-ignored and
    untracked (data another history owns). An `outside` item is judged by its `where` as the reviewer wrote it: `norm_path` has stripped its `/` and `..`."""
    o = outside_of.get(it["id"])
    raw = re.sub(r":\d+\Z", "", o["where"]) if o else it["file"]
    if ".fwx" in it["file"].replace("\\", "/").split("/"):
        return True
    root = os.path.realpath(top)
    real = os.path.realpath(os.path.join(root, os.path.expanduser(raw.strip())))
    if os.path.commonpath([root, real]) != root:
        return True
    r = git(top, "check-ignore", "-z", "--stdin", input=os.path.relpath(real, root) + "\0")  # exit 0: ignored; a tracked file is never reported
    return r.returncode == 0


def _route(top, items, outside_of, by):
    """(groups, routes, severities) of the items. `by` is {id: verdict} from the verifier, or None below the threshold: every item is then to fix, but a
    `low` one and one no commit can carry (listed for the owner). `severities` is the severity each id ended with."""
    groups = {"fix": [], "consider": [], "note": [], "dismissed": [], "file": []}
    routes, severities = {}, {}
    for it in items:
        ident = it["id"]
        d = (by or {}).get(ident)
        verdict = d["verdict"] if d else "fix"
        severity = d["severity"] if d and d["severity"] in brief.SEVERITY else it["severity"]
        severities[ident] = severity
        forced = _uncommittable(top, it, outside_of)
        if _large(outside_of, ident) and verdict == "fix" and not forced:
            # too big for a fix round whatever its severity: returned for the session to file as a Linear issue
            groups["file"].append(outside_of[ident])
            routes[ident] = "file"
            continue
        demoted = verdict == "fix" and (forced or severity == "low")
        if demoted:
            verdict = "consider"  # D25: a finding of severity low is listed for the owner, verified or not; only medium and high cost a fix round and a new gate
        if verdict == "fix":
            groups["fix"].append(dict(it, severity=severity))
            routes[ident] = "fix"
        elif verdict == "consider":
            groups["consider"].append({"id": ident, "file": it["file"], "line": it["line"], "claim": it["claim"], "severity": severity if demoted else d["severity"]})
            routes[ident] = "consider"
        elif verdict == "note":
            groups["note"].append({"id": ident, "claim": it["claim"]})
            routes[ident] = "note"
        else:
            groups["dismissed"].append({"id": ident, "reason": d["reason"]})
            routes[ident] = "dismissed"
    return groups, routes, severities


def record_rows(items, groups, routes, severities):
    """The findings of a routed pass as core.record's rows {id, severity, disposition, why} (RECORD_SEVERITY, RECORD_DISPOSITION); `why` is the verifier's reason
    for a dismissal and the finding's claim otherwise. `rechecked_at` of a fixed blocker is the closer's to add: it is the head the fix was re-checked at."""
    reasons = {d["id"]: d["reason"] for d in groups["dismissed"]}
    rows = []
    for it in items:
        route = routes[it["id"]]
        why = (reasons.get(it["id"]) or "").strip() or ("%s: %s" % ("fixed" if route == "fix" else "not fixed", it["claim"]))
        rows.append({"id": it["id"], "severity": RECORD_SEVERITY[severities[it["id"]]], "disposition": RECORD_DISPOSITION[route], "why": why})
    return rows


def _fixer(top, part_dir, run, fix):
    """(unit, path of the fixer's brief, head): the brief of `brief.fix_facts` for the findings to fix, the findings in a file beside it."""
    data, _, ctx = _context(top, part_dir, run)
    cfg = config.load(top)
    unit, path = brief.next_unit(ctx["folder"], "fix")
    source = os.path.join(ctx["folder"], "briefs", "_findings-%s.json" % unit)
    os.makedirs(os.path.dirname(source), exist_ok=True)
    with open(source, "x", encoding="utf-8", newline="\n") as f:
        json.dump(fix, f, indent=1)
        f.write("\n")
    try:
        quick = integrate.fill_base(top, cfg, out(top, "rev-parse", "HEAD"), evidence.project_commands(cfg["project"]["checks_quick"]))  # `{base}` as the commit it stands for, as the other fixers' briefs
        facts = brief.fix_facts(fix, source, data["tasks"], quick, data["size"]["tag"], ctx, unit, subparts=list(ctx["paths"].get("subplans") or ()))
        problems = brief.missing(facts)
        if problems:
            raise WaveError("; ".join(problems))
        brief.put(path, brief.render(facts))
    except BaseException:
        os.unlink(source)  # next_unit counts the brief files only: a source left alone would make the next call's exclusive open fail for good
        raise
    return unit, path, out(top, "rev-parse", "HEAD")


def _conclude(top, part_dir, run, tag, steps, items, outside_of, criteria, groups, routes, severities=None, **kw):
    """The result of a pass whose items are routed: the fixer's brief for what is left to fix, else the end of the review. `record` holds the pass's findings as the
    record's rows (record_rows)."""
    common = dict(items=items, outside_of=outside_of, criteria=criteria, reported=len(items), routes=routes, record=record_rows(items, groups, routes, severities or {}),
                  parcel=((_newest(steps, "review") or {}).get("parcel")), **groups)
    common.update(kw)
    fix = groups["fix"]
    if fix:
        ids = [f["id"] for f in fix]
        why = "review findings to fix: %s" % ", ".join(ids)
        try:
            unit, path, head = _fixer(top, part_dir, run, fix)
        except (WaveError, config.ConfigError, state.StateError, plan.PlanError, OSError) as e:
            return _result("owner", tag, why="no brief could be written for the fixer (%s): %s" % (e, why), **common)
        # `unit` is the fixer's, which `wave report --unit` reads, and not the verifier's that `common` may carry
        return _result("fix", tag, why=why, ids=ids, brief=path, head=head, **dict(common, unit=unit))
    protected = _protected(steps)  # a protected path makes the parcel critical (area:protected): the run goes on to the PR the gate holds for the owner, it does not stop here
    why = "nothing is left to fix" + ("; protected path: %s" % ", ".join(protected) if protected else "")
    return _result("done", tag, why=why, **common)


# ---------------------------------------------------------------------------------------------------- wave findings

def _controls(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise WaveError("--control-findings %s cannot be read as a JSON list of findings (%s)" % (path, e))
    problems = brief.finding_problems(data) if isinstance(data, list) else ["it is not a list"]
    if problems:
        raise WaveError("--control-findings %s: %s" % (path, "; ".join(problems)))
    return data


def _newest(steps, step, want=None):
    for rec in reversed(steps):
        if rec.get("step") == step and (want is None or (rec.get("result") or {}).get("next") == want):
            return rec["result"]
    return None


def findings(cwd, part_dir, run, lines, verdicts, control, steps):
    """(0, result) of `wave findings`: the reports of a pass (`lines`) or the verdicts of its verifier (`verdicts`), as the module's text says."""
    top = require_top(cwd)
    if verdicts is not None:
        return 0, _judge(top, part_dir, run, verdicts, steps)
    passed = _newest(steps, "review")
    if passed is None:
        raise WaveError("run %s has no `fwx wave review` call: there is no review pass to read" % run)
    tag = passed["pass"]
    units = [(x.get("seat") or x["role"], x["unit"]) for x in passed["reviewers"]]
    reports, misses = {}, []
    asked = [c["id"] for c in _context(top, part_dir, run)[0]["criteria"]]
    for x in passed["reviewers"]:
        found = None
        for line in lines:
            found = _read_review(top, line, run, x["unit"], asked if x["role"] == "reviewer" and not x.get("recheck") else ())
            if found is not None:
                break
        rep, rejected = found if found else (None, None)
        if rep is None:
            misses.append({"role": x["role"], "unit": x["unit"], "brief": x["brief"], "rejected": rejected, "note": "", "seat": x.get("seat")})
        else:
            reports[x["unit"]] = rep
    if misses:
        return 0, _missed(steps, tag, misses)
    items, outside_of, criteria, seat_of = _items(tag, units, reports, _controls(control) if control else [])
    looked = {u: list(r["looked_at"]) for u, r in reports.items()}  # and seat_of, which a later pass reads to seat the lens whose finding was fixed
    seat_of = dict(seat_of)  # what each seat read: the closing record says it (`wave close` reads it back from the run's files)
    if not items:
        return 0, _conclude(top, part_dir, run, tag, steps, items, outside_of, criteria, _route(top, [], {}, None)[0], {}, looked_at=looked, seat_of=seat_of)
    council = tags.rank((passed.get("parcel") or {}).get("severity") or "low") >= tags.rank("high")  # a high or critical parcel: every finding has a verdict, whatever the count
    if council or sum(not _uncommittable(top, i, outside_of) for i in items) > THRESHOLD:  # what `_route` lists for the owner anyway is no reason to run a verifier
        unit, ctx = tag + "-verifier", _context(top, part_dir, run)[2]
        facts = brief.review_facts("review-verifier", tag, unit, passed["from"], passed["to"], ctx, items=items, owes_record=_owes((passed.get("parcel") or {}).get("severity")))
        path = _write(brief.review_path(ctx["folder"], "verify-%s" % tag), facts, brief.render_review(facts))
        return 0, _result("verify", tag, why="more than %d items: launch the verifier with its brief, then `fwx wave findings --run %s --verdicts \"<last line of its reply>\"`"
                          % (THRESHOLD, run), unit=unit, brief=path, items=items, outside_of=outside_of, criteria=criteria, reported=len(items), looked_at=looked, seat_of=seat_of, parcel=passed.get("parcel"))
    groups, routes, severities = _route(top, items, outside_of, None)
    return 0, _conclude(top, part_dir, run, tag, steps, items, outside_of, criteria, groups, routes, severities, looked_at=looked, seat_of=seat_of)


def _owes(severity):
    """Whether a parcel of `severity` owes a review record (anything above low does): a blocker in it is fixed or dismissed, never considered."""
    return severity is not None and severity != "low"


def _read_verdicts(top, line, run, unit, items, owes=True):
    """(by, note): `by` is {id: verdict} when the line names the verifier's report and it covers every item; else None and the reason."""
    m, file = match_reply(VERDICT_LINE, 1, top, line, run, unit)
    if not m:
        return None, ""
    rep = read_report_json(file)
    if rep is None:
        return None, ""
    if not isinstance(rep, dict) or not isinstance(rep.get("verdicts"), list):
        return None, "the report is `{verdicts: [...]}`"
    by = {}
    for k, d in enumerate(rep["verdicts"], 1):
        bad = None
        if not (isinstance(d, dict) and nonblank(d.get("id"))):
            bad = "it has no `id`"
        elif d.get("verdict") not in VERDICTS:
            bad = "`verdict` is one of %s, got %s" % (", ".join(VERDICTS), json.dumps(d.get("verdict")))
        elif d.get("severity") not in SEVERITIES:
            bad = "`severity` is one of %s, got %s" % (", ".join(SEVERITIES), json.dumps(d.get("severity")))
        elif not isinstance(d.get("reason"), str) or ("catchable_by" in d and d["catchable_by"] not in CATCHABLE):
            bad = "it needs a `reason` and, when it has `catchable_by`, one of %s" % ", ".join(CATCHABLE)
        elif owes and d["verdict"] in ("consider", "note") and d["severity"] == "high":
            bad = "%s is a blocker (severity high): a blocker is fixed or dismissed with a reason, never `%s`" % (d["id"], d["verdict"])
        if bad:
            return None, "verdict %d: %s" % (k, bad)
        by.setdefault(d["id"], d)
    missing = [i["id"] for i in items if i["id"] not in by]
    if missing:
        return None, "no verdict for %s: one verdict per finding id, exactly as written in the brief" % ", ".join(missing)
    return by, ""


def _judge(top, part_dir, run, line, steps):
    """The result of the verifier's reply `line`: its verdicts routed, or its miss."""
    waiting = _newest(steps, "findings", "verify")
    if waiting is None:
        raise WaveError("no review pass of run %s waits for the verifier: `fwx wave findings --report` says `verify` when one does" % run)
    tag, unit, items, outside_of, criteria = waiting["pass"], waiting["unit"], waiting["items"], waiting["outside_of"], waiting["criteria"]
    by, note = _read_verdicts(top, line, run, unit, items, _owes((waiting.get("parcel") or {}).get("severity")))
    if by is None:
        miss = {"role": "review-verifier", "unit": unit, "brief": waiting["brief"], "rejected": None, "note": "\nYour last report was rejected, so write it again: %s." % note if note else ""}
        return _missed(steps, tag, [miss], unit=unit, brief=waiting["brief"], items=items, outside_of=outside_of, criteria=criteria, reported=len(items))
    groups, routes, severities = _route(top, items, outside_of, by)
    return _conclude(top, part_dir, run, tag, steps, items, outside_of, criteria, groups, routes, severities, unit=unit, looked_at=waiting.get("looked_at"), seat_of=waiting.get("seat_of"))
