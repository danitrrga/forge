"""The review record: what a PR comment must say for the review a parcel owes to count, the one set of rules the review gate
imports from its base checkout and `fwx tags record` checks before it posts.

A record is a comment by a collaborator (OWNER, MEMBER, COLLABORATOR) holding MARKER and one ```json block (render writes it):

    {"version": 1, "head": "<sha reviewed>", "severity": "low|medium|high|critical",
     "author": {"model": "<id>", "session": "<id>"},
     "reviewers": [{"model": "<id>", "session": "<id>", "lens": "general|security|...", "looked_at": ["<path>", ...]}],
     "findings": [{"id", "severity": "blocker|should|nit", "disposition": "fix|consider|dismiss", "why", "rechecked_at"}],
     "fallback": "<why Opus plus Sonnet stand for a two-family council>"}

What a severity owes (record_problems): an author with a model and a session; every reviewer of another session than the
author's, of a known family, who read every file GitHub shows a patch for (a binary file has none and is not owed); not every
reviewer of the author's own model. Medium: one reviewer. High: two models of two families, or one Claude Opus and one Claude
Sonnet with `fallback` said; a Claude Haiku seat never counts toward a council. Critical: the same plus one reviewer with the
security lens whose model is neither Haiku nor the author's. Every finding that is not a nit has a
disposition; a blocker is never `consider`, a dismissal says why, a fixed blocker was re-checked at the head. The record's own
severity is at least the parcel's.

Models are named by id; fwx's aliases (ALIASES) map once to the id's stem. Two ids of one stem (`claude-sonnet`,
`claude-sonnet-5-5`) are one model. The newest collaborator record at the head decides (judge), malformed or not: a malformed
record cannot show it is for another head, so it counts as one at the head, and an older passing record does not stand behind it.

Moved from the stopped PR B (commit 20f9bdf, .github/scripts/review_gate.py), with severities for its classes and the fixes above.
Imports fwx.core.tags and the standard library.
"""
import json
import re

from fwx.core.tags import SEVERITIES, rank

MARKER = "<!-- fwx:review-record -->"
HUMAN = ("OWNER", "MEMBER", "COLLABORATOR")
FINDING_SEVERITIES = ("blocker", "should", "nit")
DISPOSITIONS = ("fix", "consider", "dismiss")
ALIASES = {"sonnet": "claude-sonnet", "opus": "claude-opus", "haiku": "claude-haiku", "fable": "claude-fable"}
# A model's family from the start of its id; an id that matches none has no family and cannot count.
FAMILIES = (("claude", "claude"), ("gemini", "gemini"), ("gpt", "openai"), ("codex", "openai"), ("o3", "openai"), ("o4", "openai"))
FALLBACK = ("claude-opus", "claude-sonnet")  # the one pair that stands for a two-family council
NEVER_SEAT = ("claude-haiku",)  # never counts toward a high or critical council
JSON_BLOCK = re.compile(r"```json\s*\n(.*?)\n```", re.S)


def model_id(model):
    m = str(model or "").strip().lower()
    return ALIASES.get(m, m)


def stem(model):
    """One model whatever its version: `claude-sonnet` for `claude-sonnet-5-5`; any other id whole."""
    m = model_id(model)
    if m.startswith("claude-"):
        return "-".join(m.split("-")[:2])
    return m


def family(model):
    m = model_id(model)
    return next((f for prefix, f in FAMILIES if m.startswith(prefix)), None)


def render(rec):
    """The comment body of a record."""
    return "%s\n```json\n%s\n```\n" % (MARKER, json.dumps(rec, indent=2, sort_keys=True))


def parse_records(comments):
    """[(comment, record or None, error or None)] for each collaborator's comment holding MARKER, oldest first. A comment from
    anyone else is no record at all."""
    out = []
    for c in comments:
        body = c.get("body") or ""
        if MARKER not in body or c.get("author_association") not in HUMAN:
            continue
        m = JSON_BLOCK.search(body.split(MARKER, 1)[1])
        if not m:
            out.append((c, None, "no ```json block after the marker"))
            continue
        try:
            out.append((c, json.loads(m.group(1)), None))
        except ValueError as e:
            out.append((c, None, "not JSON (%s)" % e))
    return out


def owed(files):
    """The paths a reviewer must have read: GitHub's file list ({filename, patch}) keeps those with a patch; a plain path is owed."""
    out = []
    for f in files:
        if isinstance(f, str):
            out.append(f)
        elif f.get("patch"):
            out.append(f.get("filename") or f.get("path"))
    return out


def _council(revs, sev, fallback):
    counted = [r for r in revs if stem(r.get("model")) not in NEVER_SEAT]
    stems = {stem(r.get("model")) for r in counted}
    fams = {family(r.get("model")) for r in counted} - {None}
    if len(stems) < 2:
        return ["%s owes two models: two families, or one Claude Opus and one Claude Sonnet with `fallback` (Claude Haiku never "
                "counts)" % sev]
    if len(fams) >= 2:
        return []
    if not fallback:
        return ["%s owes two model families (or `fallback` saying why Opus and Sonnet stand in)" % sev]
    if not all(s in stems for s in FALLBACK):
        return ["`fallback` stands for one Claude Opus and one Claude Sonnet, not %s" % ", ".join(sorted(stems))]
    return []


def record_problems(rec, severity, head, files):
    """What makes `rec` fail as the review of a `severity` parcel at `head` changing `files`; empty when it passes."""
    if not isinstance(rec, dict):
        return ["the record is not a JSON object"]
    out = []
    if rec.get("version") != 1:
        out.append("version is %r, want 1" % rec.get("version"))
    if rec.get("head") != head:
        out.append("stale: the record is for %s, the head is %s" % (str(rec.get("head"))[:7], head[:7]))
    if rec.get("severity") not in SEVERITIES or rank(rec["severity"]) < rank(severity):
        out.append("the record says %s, the parcel is %s" % (rec.get("severity"), severity))
    author = rec.get("author") if isinstance(rec.get("author"), dict) else {}
    if not all(isinstance(author.get(k), str) and author[k].strip() for k in ("model", "session")):
        out.append("the author's model and session are missing: who wrote the change cannot be told from its reviewers")
    raw = rec.get("reviewers") or []
    if not isinstance(raw, list):
        out.append("reviewers is not a list")
        raw = []
    revs = [r for r in raw if isinstance(r, dict)]
    if len(revs) != len(raw):
        out.append("a reviewer is not an object")
    if not revs:
        out.append("no reviewer")
    fallback = isinstance(rec.get("fallback"), str) and rec["fallback"].strip()
    need = owed(files)
    for i, r in enumerate(revs):
        who = "reviewer %d (%s)" % (i + 1, r.get("model"))
        if not r.get("session") or r.get("session") == author.get("session"):
            out.append("%s: its session is missing or the author's" % who)
        if family(r.get("model")) is None:
            out.append("%s: no known model family" % who)
        looked = r.get("looked_at") if isinstance(r.get("looked_at"), list) else []
        unread = [f for f in need if f not in looked]
        if unread:
            out.append("%s did not read %s" % (who, ", ".join(unread[:3]) + (" and %d more" % (len(unread) - 3) if len(unread) > 3 else "")))
    if revs and all(stem(r.get("model")) == stem(author.get("model")) for r in revs):
        out.append("every reviewer is the author's own model (%s)" % model_id(author.get("model")))
    if rank(severity) >= rank("high"):
        out += _council(revs, severity, fallback)
    if rank(severity) >= rank("critical") and not any(
            r.get("lens") == "security" and stem(r.get("model")) not in NEVER_SEAT and stem(r.get("model")) != stem(author.get("model"))
            for r in revs):
        out.append("critical owes one reviewer with the security lens, of a model that is neither Claude Haiku nor the author's")
    findings = rec.get("findings") or []
    if not isinstance(findings, list):
        out.append("findings is not a list")
        findings = []
    for f in findings:
        if not isinstance(f, dict):
            out.append("a finding is not an object")
            continue
        fid, sev, disp = f.get("id", "?"), f.get("severity"), f.get("disposition")
        if sev not in FINDING_SEVERITIES:
            out.append("finding %s: severity %r is not one of %s" % (fid, sev, "/".join(FINDING_SEVERITIES)))
            continue
        if sev == "nit":
            continue
        if disp is None:
            out.append("finding %s: an open %s (no disposition)" % (fid, sev))
        elif disp not in DISPOSITIONS:
            out.append("finding %s: disposition %r is not one of %s" % (fid, disp, "/".join(DISPOSITIONS)))
        elif sev == "blocker" and disp == "consider":
            out.append("finding %s: a blocker is never consider" % fid)
        elif disp == "dismiss" and not str(f.get("why") or "").strip():
            out.append("finding %s: dismissed with no why" % fid)
        elif sev == "blocker" and disp == "fix" and f.get("rechecked_at") != head:
            out.append("finding %s: a fixed blocker not re-checked at %s" % (fid, head[:7]))
    return out


def judge(comments, severity, head, files):
    """(record, None) when the newest collaborator record at `head` passes; (None, the first thing owed) otherwise. A malformed
    record counts as one at the head. Without one, the newest record of all says what is owed (stale)."""
    recs = parse_records(comments)
    if not recs:
        return None, "no review record"
    at_head = [x for x in recs if x[2] is not None or not isinstance(x[1], dict) or x[1].get("head") == head]
    _, rec, err = at_head[-1] if at_head else recs[-1]
    if err:
        return None, "malformed record: %s" % err
    problems = record_problems(rec, severity, head, files)
    return (None, problems[0]) if problems else (rec, None)
