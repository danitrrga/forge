"""What a finished part left, in one short fixed shape: `fwx wave --part-dir D --facts`.

The part report and the pull request body at the close read the same facts from the part's runs, the part's audit file and the
project's configuration; this prints them once, in the order the report fills them, so nobody pipes `fwx wave --run R --json`
through a one-liner of their own. Exit as `fwx wave --run R` does for the part's newest run: 0 the gate passes, 1 it fails, 2 there
is nothing to say (no run of the part, or no evidence row).

The lines, always all of them (`none` when empty):
  part <folder>: <state of the newest run> (run <R>), rounds <used>/<cap>
  gate: <pass|fail|none>[: <why>]: <the evidence line>
  runs: each counted run with its counts of findings, or `review: not run` when no review pass of it ended; the runs that only reverted are named and skipped (they carry no review)
  criteria: how many were checked, and each one not met or unproven with its evidence (`not run (no review)` when no counted run was reviewed;
      the same for `consider` and `to file`, and `not run (no executor report)` for `outside` when no executor's report was merged: a count taken
      from nothing is never printed as zero)
  consider: the reviewer's items that were not fixed
  outside: the items the executors reported outside their task, each with its Linear key (the `issue` of the item), `none filed` when it
      has none, `no Linear` when the project has no Linear project
  to file: the reviewers' large items, each with the key of the `filed: <where> - <KEY>` entry of the part's `stage` rows
  not run: what the runs say they could not do (their `gaps`)
  tried: one entry per fix round the runs spent (`<used>/<cap>: <why>`), `none` when no round ran
  protected: the protected paths the part's final merge changed, `none` when it changed none
The facts of a run are `integrate._kept`'s: the same ones `fwx wave --run R --json` has. Imports the standard library, fwx.config,
fwx.state, fwx.plan_step, fwx.core.rounds and execute.integrate.
"""
import os
import re

from fwx import config, plan_step, state
from fwx.core import rounds
from fwx.execute import integrate
from fwx.execute.base import WaveError

FILED = re.compile(r"filed: (\S.*?) - ([A-Z][A-Z0-9]*-\d+)")
REVIEWED = ("fix", "owner", "done")  # the `wave findings` results that end a review pass, as `integrate._kept` counts them
GROUPS = ("reported", "fixed", "consider", "note", "dismissed")


def _same(a, b):
    def real(p):
        try:
            return os.path.realpath(plan_step.resolve(p))
        except plan_step.CannotRun:
            return os.path.realpath(str(p))
    return bool(a) and bool(b) and real(a) == real(b)


def _line(text, n=160):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 3] + "..."


def _count(found, group):
    v = found.get(group)
    return v if isinstance(v, int) else len(v or [])


def _keyed(o, linear, filed=None):
    """`where - what - fix [KEY]` of one outside item: its own `issue`, else the key a stage row filed it under, else why there is none."""
    key = o.get("issue") or (filed or {}).get(o.get("where")) or ("none filed" if linear else "no Linear")
    return "%s - %s - %s [%s]" % (_line(o.get("where")), _line(o.get("what")), _line(o.get("fix")), key)


def build(top, part_dir, states, steps_of):
    """(exit code, text) of the part `part_dir`. `states` are the runs' state files, oldest first; `steps_of(run)` the calls a run recorded."""
    mine = [st for st in states if _same(st.get("part_dir"), part_dir)]
    if not mine:
        raise WaveError("no run of %s (`fwx wave list`): there is nothing a part left" % part_dir)
    newest = mine[-1]
    counted = [st for st in mine if not (st.get("args") or {}).get("revert")]
    code, gate = integrate.run_summary(part_dir, newest["run"], steps_of(newest["run"]), newest)
    rows = state.read_rows(state.phase_paths(part_dir)["audit"])
    linear = bool(config.load(top)["project"].get("linear_project"))
    filed = {}
    for r in rows:
        if r.get("kind") == "stage":
            for where, key in FILED.findall(r.get("detail", "")):
                filed[where] = key
    steps = {st["run"]: steps_of(st["run"]) for st in counted}
    kept = {st["run"]: integrate._kept(top, steps[st["run"]], gate["head"], st["run"]) for st in counted}
    result = newest.get("result") if isinstance(newest.get("result"), dict) else {}
    state_word = "running" if newest.get("state") == "active" else newest.get("state")
    out = ["part %s: %s (run %s), rounds %s" % (os.path.basename(os.path.normpath(part_dir)), state_word, newest["run"], gate["rounds"] or "unknown")]
    if newest.get("state") not in ("active", "done") and result.get("why"):
        out[0] += ": " + _line(result["why"])
    out.append("gate: %s%s: %s" % (gate["gate"], ": " + _line(gate["why"]) if gate["why"] else "", gate["evidence_line"] or "no evidence row"))
    reviewed = [st for st in counted if any(r.get("step") == "findings" and (r.get("result") or {}).get("next") in REVIEWED for r in steps[st["run"]])]
    reported = [st for st in counted if any(r.get("step") == "report" and (r.get("result") or {}).get("next") == "merge" for r in steps[st["run"]])]
    runs = ["%s (%s)" % (st["run"], ", ".join("%s %d" % (g, _count(kept[st["run"]]["findings"], g)) for g in GROUPS) if st in reviewed else "review: not run")
            for st in counted]
    skipped = [st["run"] for st in mine if st not in counted]
    out.append("runs: %s%s" % ("; ".join(runs) or "none", "; skipped, revert only: " + ", ".join(skipped) if skipped else ""))
    criteria, consider, outside, to_file, gaps, tried, protected = {}, [], [], [], [], [], []
    for st in counted:
        k = kept[st["run"]]
        criteria.update({c["id"]: c for c in k["criteria"]})
        consider += k["findings"]["consider"]
        outside += k["outside"]
        to_file += k["findings"]["outside"]
        gaps += [g for g in k["gaps"] if g not in gaps]
        tried += k["tried"]
        protected += [p for p in k["protected"] if p not in protected]
    if reviewed:
        out.append("criteria: %d checked, %d not met" % (len(criteria), sum(1 for c in criteria.values() if c.get("met") != "yes")))
        out += ["  %s %s: %s" % (c["id"], c.get("met"), _line(c.get("evidence"))) for c in criteria.values() if c.get("met") != "yes"]
    else:
        out.append("criteria: not run (no review)")
    for label, items, text, ran, why in (("consider", consider, lambda f: "%s:%s [%s] %s" % (f.get("file"), f.get("line"), f.get("severity"), _line(f.get("claim"))),
                                          reviewed, "no review"),
                                         ("outside", outside, lambda o: _keyed(o, linear), reported, "no executor report"),
                                         ("to file", to_file, lambda o: _keyed(o, linear, filed), reviewed, "no review")):
        if not ran:
            out.append("%s: not run (%s)" % (label, why))
            continue
        seen = []
        for it in items:
            line = text(it)
            if line not in seen:
                seen.append(line)
        out.append("%s (%d):" % (label, len(seen)) if seen else "%s: none" % label)
        out += ["  " + line for line in seen]
    out.append("not run: %s" % ("; ".join(_line(g) for g in gaps) or "none"))
    out.append("tried: %s" % ("; ".join(_line(x, 100) for x in tried) or "none"))
    out.append("protected: %s" % (", ".join(_line(x, 100) for x in protected) or "none"))
    return code, "\n".join(out) + "\n"
