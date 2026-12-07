#!/usr/bin/env python3
"""`.coderabbit.yaml` keeps the properties the owner's decisions rest on (its review is optional, never a required check;
the merge gate is `Review gate`): CodeRabbit reviews only when asked (auto_review off, no label or keyword trigger), requests
changes and approves (auto_approvals on), approves only within one risk limit and carries no per-path overrides (they were the
retired approval gate's risky paths; the tags in .github/tags.json say what is risky now), cannot be paused, runs no
docstring-coverage check, skips only Dependabot, and can commit, push or open a PR through no finishing touch. The schema check
(https://coderabbit.ai/integrations/schema.v2.json) needs the network and is not run here.

AGENTS.md's "Branches and CI" describes the tag gate (claude_md_problems): the status `Review gate`, who merges each severity
(agents below critical, the owner critical), the `review` label, the review record, CodeRabbit optional, and no word of the
retired approval status. That check needs no PyYAML and runs first.

Needs PyYAML; without it this prints NOT RUN, NOT ARMED and exits 0 (rule 4 of AGENTS.md).

Controls, each a copy of the real config with one property broken that `problems` must name. Seen
failing first, before .coderabbit.yaml existed: "FAIL .coderabbit.yaml is missing". The on-request check was seen
failing first against the config that still had auto_review on: "FAIL auto_review.enabled is not false:
CodeRabbit would review every PR, not only on request". The no-overrides property was seen failing first against the
config that still had them: "FAIL auto_approvals.overrides is set: ...". The CLAUDE.md check against the section that
described the CodeRabbit gate: "FAIL AGENTS.md Branches and CI: no `Review gate`". """
import copy
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
# (what AGENTS.md's section must say, a regex over it); RETIRED must not appear.
SAYS = [("`Review gate`", r"`Review gate`"), ("`.github/tags.json`", r"\.github/tags\.json"),
        ("agents merge below critical", r"[Aa]gents? merges?"), ("critical: the owner merges", r"critical[^\n]*the owner merges"),
        ("the `review` label", r"`review`"), ("the review record", r"review record"),
        ("CodeRabbit optional", r"CodeRabbit is optional")]
RETIRED = "CodeRabbit " + "approval"


def section(text, title):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), text, re.S | re.M)
    return m.group(1) if m else ""


def claude_md_problems(text):
    body = section(text, "Branches and CI")
    if not body:
        return ["AGENTS.md has no Branches and CI section"]
    out = ["AGENTS.md Branches and CI: no %s" % what for what, rx in SAYS if not re.search(rx, body)]
    if RETIRED in text:
        out.append("AGENTS.md still names the retired status %r" % RETIRED)
    return out


TOUCHES = ("docstrings", "unit_tests", "simplify", "autofix", "fix_ci", "resolve_merge_conflict")


def problems(cfg):
    """Each way the config breaks a property above; looks at the whole of it, never at zero keys."""
    r = cfg.get("reviews") or {}
    aa, ar, ft = r.get("auto_approvals") or {}, r.get("auto_review") or {}, r.get("finishing_touches") or {}
    out = []
    if aa.get("enabled") is not True:
        out.append("auto_approvals.enabled is not true: CodeRabbit would neither request changes nor approve")
    if "request_changes_workflow" in r:
        out.append("request_changes_workflow beside auto_approvals: two names for one switch is a config error")
    if aa.get("max_merge_risk") not in ("minimal", "low", "moderate", "high", "critical"):
        out.append("auto_approvals.max_merge_risk is not a level: approval would not depend on risk")
    if aa.get("allow_author_approval") is not False:
        out.append("allow_author_approval is not false: the PR author could force an approval")
    if "overrides" in aa:
        out.append("auto_approvals.overrides is set: per-path limits were the retired approval gate's; the tags decide now")
    if ar.get("enabled") is not False:
        out.append("auto_review.enabled is not false: CodeRabbit would review every PR, not only on request")
    if ar.get("labels") or ar.get("description_keyword"):
        out.append("auto_review.labels or description_keyword opens a second automatic trigger: a review must come only from a comment")
    if ar.get("auto_pause_after_reviewed_commits") != 0:
        out.append("auto_pause_after_reviewed_commits is not 0: a paused review leaves the required check green")
    if ar.get("ignore_usernames") != ["dependabot[bot]"]:
        out.append("ignore_usernames is %s, want only dependabot[bot]" % ar.get("ignore_usernames"))
    if ((r.get("pre_merge_checks") or {}).get("docstrings") or {}).get("mode") != "off":
        out.append("pre_merge_checks.docstrings.mode is not off: forge has no docstring convention to enforce")
    for t in TOUCHES:
        if (ft.get(t) or {}).get("enabled") is not False:
            out.append("finishing_touches.%s is not off: CodeRabbit could write to the repo" % t)
    if ft.get("custom"):
        out.append("finishing_touches.custom has recipes: CodeRabbit could write to the repo")
    if not [p for p in r.get("path_instructions") or [] if p.get("path") == "**" and "personal" in p.get("instructions", "")]:
        out.append("no path_instructions entry carries the nothing-personal rule for every path")
    return out


def main():
    with open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8") as f:
        md = f.read()
    md_fails = ["FAIL " + m for m in claude_md_problems(md)]
    for what, rx in SAYS:
        if not any(what in m for m in claude_md_problems(re.sub(rx, "", md))):
            md_fails.append("FAIL control AGENTS.md without %s was not reported" % what)
    if not any("retired" in m for m in claude_md_problems(md + " " + RETIRED)):
        md_fails.append("FAIL control AGENTS.md naming the retired status was not reported")
    for m in md_fails:
        print(m)
    try:
        import yaml
    except ImportError:
        print("NOT RUN, NOT ARMED: PyYAML is not installed, so .coderabbit.yaml was not read")
        return 1 if md_fails else 0
    p = os.path.join(ROOT, ".coderabbit.yaml")
    if not os.path.exists(p):
        print("FAIL .coderabbit.yaml is missing")
        return 1
    with open(p, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    failures = md_fails + ["FAIL " + m for m in problems(cfg)]

    def broken(label, mutate, needle):
        c = copy.deepcopy(cfg)
        mutate(c["reviews"])
        if not any(needle in m for m in problems(c)):
            failures.append("FAIL control %s: problems() did not name %r" % (label, needle))

    broken("auto_approvals off", lambda r: r["auto_approvals"].update(enabled=False), "auto_approvals.enabled")
    broken("legacy key", lambda r: r.update(request_changes_workflow=True), "request_changes_workflow")
    broken("no limit", lambda r: r["auto_approvals"].pop("max_merge_risk"), "max_merge_risk")
    broken("author approval", lambda r: r["auto_approvals"].update(allow_author_approval=True), "author")
    broken("an override back", lambda r: r["auto_approvals"].update(overrides=[{"paths": ["hooks/**"], "max_merge_risk": "low"}]),
           "overrides")
    broken("auto review on", lambda r: r["auto_review"].update(enabled=True), "auto_review.enabled")
    broken("label trigger", lambda r: r["auto_review"].update(labels=["security"]), "second automatic trigger")
    broken("pause", lambda r: r["auto_review"].update(auto_pause_after_reviewed_commits=5), "paused")
    broken("ignored users", lambda r: r["auto_review"].update(ignore_usernames=[]), "ignore_usernames")
    broken("autofix on", lambda r: r["finishing_touches"].update(autofix={"enabled": True}), "finishing_touches.autofix")
    broken("a touch left out", lambda r: r["finishing_touches"].pop("fix_ci"), "finishing_touches.fix_ci")
    broken("docstrings check on", lambda r: r.pop("pre_merge_checks"), "docstrings")
    broken("no personal rule", lambda r: r.update(path_instructions=[]), "nothing-personal")
    for m in failures[len(md_fails):]:
        print(m)
    print("%d failure(s); read %d top-level and %d reviews keys" % (len(failures), len(cfg), len(cfg["reviews"])))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
