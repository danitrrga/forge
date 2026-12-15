"""The review record: what a PR comment must say for the review a parcel owes to count, the one set of rules the review gate
imports from its base checkout and `fwx tags record` checks before it posts.

A record is a comment by a collaborator (OWNER, MEMBER, COLLABORATOR) holding MARKER and one ```json block (render writes it):

    {"version": 1, "head": "<sha reviewed>", "severity": "low|medium|high|critical",
     "author": {"model": "<id>", "session": "<id>"},
     "reviewers": [{"model": "<id>", "session": "<id>", "lens": "general|security|...", "looked_at": ["<path>", ...]}],
     "findings": [{"id", "severity": "blocker|should|nit", "disposition": "fix|consider|dismiss", "why", "rechecked_at"}],
     "fallback": "<why Opus plus Sonnet stand for a two-family council>"}

What a severity owes (record_problems): an author with a model and a session; every reviewer of a session of its own (not the
author's, not another reviewer's, compared without surrounding spaces), of a known family, who read every changed file (one GitHub
shows no patch for included); not every reviewer of the author's own model. `version` is the integer 1
(not `true`), and `reviewers` and `findings`, when present, are lists. Medium: one reviewer. High: two models of two families, or one Claude Opus and one Claude
Sonnet with `fallback` said; a Claude Haiku seat never counts toward a council. Critical: the same plus one reviewer with the
security lens whose model is neither Haiku nor the author's. Every finding that is not a nit has a
disposition; a blocker is never `consider`, a dismissal says why, a fixed blocker was re-checked at the head. The record's own
severity is at least the parcel's.

A reviewer may carry `read_at` (the head it read). One whose `read_at` is not the head must have a non-empty `looked_at` and counts
only beside `"recheck": true` reviewers—at least one at the head (`read_at == head`), each with a non-empty `looked_at` and a valid
`read_at`—whose `looked_at` across rounds together hold every owed file that seat's own lacks. A recheck is a fresh session (not the
author's, not another reviewer's), of a known family, not Haiku, not the author's model, and counts toward neither the two families,
nor the security lens, nor the "one reviewer" owed. `version` stays 1: a record with no `read_at` and no `recheck` is judged as before.

Models are named by id and read by one parser, model_id, through the table MODELS: an alias, a dated or versioned id, or a
provider's variant suffix (`claude-3-5-haiku-20241022`, `gemini-4-neon-0520`) gives (provider, family, tier), and an id no row
reads has no family and cannot count. Two ids of one (provider, tier) are one model; a new id is one row of the table. The newest collaborator record at the head decides (judge), malformed or not: a malformed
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
_TIERS = "opus|sonnet|haiku|fable"
_DATE = r"(?:[-@]\d{4}-?\d{2}-?\d{2}|-\d{4}|-\d{2}-\d{2}|-latest|-preview(?:-[\d-]+)?|-exp(?:-[\d-]+)?|-thinking)*"
_CONTEXT = re.compile(r"\[\d+[km]\]\Z")  # a context-window suffix (`[1m]`): the same model
# (pattern over the whole lower-case id, provider, family, the group that names the tier). One row per kind of id.
MODELS = [
    (r"(%s)" % _TIERS, "anthropic", "claude", 1),
    (r"claude-(%s)(?:-\d+(?:[-.]\d+)*)?%s" % (_TIERS, _DATE), "anthropic", "claude", 1),
    (r"claude-\d+(?:[-.]\d+)*-(%s)%s" % (_TIERS, _DATE), "anthropic", "claude", 1),
    (r"gemini-(\d+(?:\.\d+)?-(?:neon|pro|flash|flash-lite|ultra))(?:-(?:high|low|medium|thinking))?%s" % _DATE, "google", "gemini", 1),
    (r"(gpt-\d+(?:\.\d+)?(?:-codex|-mini|-nano|-pro)?)%s" % _DATE, "openai", "openai", 1),
    (r"(codex(?:-mini)?)%s" % _DATE, "openai", "openai", 1),
    (r"(o[134](?:-mini|-pro)?)%s" % _DATE, "openai", "openai", 1),
]
_MODELS = [(re.compile(rx + r"\Z"), prov, fam, grp) for rx, prov, fam, grp in MODELS]
FALLBACK = (("anthropic", "opus"), ("anthropic", "sonnet"))  # the one pair that stands for a two-family council
NEVER_SEAT = (("anthropic", "haiku"),)  # never counts toward a high or critical council
JSON_BLOCK = re.compile(r"```json\s*\n(.*?)\n```", re.S)


def model_id(model):
    """(provider, family, tier) of a model id or alias, or None for one no row of MODELS reads (or not a string)."""
    if not isinstance(model, str):
        return None
    m = _CONTEXT.sub("", model.strip().lower())
    for rx, prov, fam, grp in _MODELS:
        hit = rx.match(m)
        if hit:
            return prov, fam, hit.group(grp)
    return None


def same(model):
    """What makes two ids one model: (provider, tier), or None."""
    p = model_id(model)
    return (p[0], p[2]) if p else None


def family(model):
    p = model_id(model)
    return p[1] if p else None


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
    """The paths a reviewer must have read: every changed file, a plain path or GitHub's {filename, patch}. A file GitHub shows no
    patch for (binary, or cut as too large) is owed too: a reviewer opens it, or the record cannot say it was read."""
    return [f if isinstance(f, str) else (f.get("filename") or f.get("path")) for f in files]


def _council(revs, sev, fallback):
    counted = [r for r in revs if same(r.get("model")) and same(r.get("model")) not in NEVER_SEAT]
    stems = {same(r.get("model")) for r in counted}
    fams = {family(r.get("model")) for r in counted}
    if len(stems) < 2:
        return ["%s owes two models: two families, or one Claude Opus and one Claude Sonnet with `fallback` (Claude Haiku never "
                "counts)" % sev]
    if len(fams) >= 2:
        return []
    if not fallback:
        return ["%s owes two model families (or `fallback` saying why Opus and Sonnet stand in)" % sev]
    if not all(s in stems for s in FALLBACK):
        return ["`fallback` stands for one Claude Opus and one Claude Sonnet, not %s" % ", ".join(sorted(t for _, t in stems))]
    return []


def _names(paths):
    return ", ".join(paths[:3]) + (" and %d more" % (len(paths) - 3) if len(paths) > 3 else "")


def _unread(who, unread):
    return "%s did not read %s" % (who, _names(unread))


def record_problems(rec, severity, head, files):
    """What makes `rec` fail as the review of a `severity` parcel at `head` changing `files`; empty when it passes."""
    if not isinstance(rec, dict):
        return ["the record is not a JSON object"]
    out = []
    if type(rec.get("version")) is not int or rec["version"] != 1:
        out.append("version is %r, want 1" % rec.get("version"))
    if not isinstance(rec.get("head"), str) or rec["head"] != head:
        out.append("stale: the record is for %s, the head is %s" % (str(rec.get("head"))[:7], head[:7]))
    if not isinstance(rec.get("severity"), str) or rec["severity"] not in SEVERITIES or rank(rec["severity"]) < rank(severity):
        out.append("the record says %s, the parcel is %s" % (rec.get("severity"), severity))
    author = rec.get("author") if isinstance(rec.get("author"), dict) else {}
    if not all(isinstance(author.get(k), str) and author[k].strip() for k in ("model", "session")):
        out.append("the author's model and session are missing: who wrote the change cannot be told from its reviewers")
    elif model_id(author["model"]) is None:
        out.append("the author's model %r is no model fwx can read (core.record.MODELS): its reviewers cannot be told apart from it"
                   % author["model"])
    raw = rec.get("reviewers", [])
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
    mine = author.get("session").strip() if isinstance(author.get("session"), str) else None
    sessions = []
    seats, rechecks, recheck_files, stale = [], [], [], []
    for i, r in enumerate(revs):
        who = "reviewer %d (%s)" % (i + 1, r.get("model"))
        sid = r.get("session").strip() if isinstance(r.get("session"), str) else ""
        if not sid or sid == mine:
            out.append("%s: its session is missing, not a string or the author's" % who)
        elif sid in sessions:
            out.append("%s: the same session as another reviewer" % who)
        sessions.append(sid)
        if family(r.get("model")) is None:
            out.append("%s: no known model family" % who)
        looked = [f for f in r["looked_at"] if isinstance(f, str) and f.strip()] if isinstance(r.get("looked_at"), list) else []
        unread = [f for f in need if f not in looked]
        has_read_at = "read_at" in r
        read_at = r.get("read_at")
        bad_read_at = has_read_at and not (isinstance(read_at, str) and read_at.strip())
        if bad_read_at:
            out.append("%s: read_at is %r, want a commit sha" % (who, read_at))
        if "recheck" in r and type(r["recheck"]) is not bool:
            out.append("%s: recheck is %r, want true or false" % (who, r["recheck"]))
        if r.get("recheck") is True:
            if not has_read_at:
                out.append("%s: a recheck needs read_at" % who)
            if not looked:
                out.append("%s: a recheck read no file (looked_at is empty)" % who)
            elif has_read_at and not bad_read_at:
                recheck_files.append(looked)  # recheck files union across fix rounds beside a recheck at the head
                if read_at == head:
                    rechecks.append(looked)
            if same(r.get("model")) in NEVER_SEAT:
                out.append("%s: a Claude Haiku recheck never counts" % who)
            elif same(r.get("model")) is not None and same(r.get("model")) == same(author.get("model")):
                out.append("%s: a recheck of the author's own model" % who)
            continue
        seats.append(r)
        if has_read_at and not bad_read_at and read_at != head:
            if not looked:
                out.append("%s: read an earlier head with an empty looked_at" % who)
            stale.append((who, unread))
        elif unread:
            out.append(_unread(who, unread))
    if stale and not rechecks:
        out.append("%s read an earlier head: a recheck reviewer at %s is owed" % (stale[0][0], head[:7]))
    covered = {f for paths in recheck_files for f in paths} if rechecks else set()
    for who, unread in stale:
        left = [f for f in unread if f not in covered] if rechecks else []
        if left:
            out.append("%s read an earlier head and no recheck read %s" % (who, _names(left)))
    if not seats:
        out.append("no reviewer who is not a recheck")
    if seats and all(same(r.get("model")) is not None and same(r.get("model")) == same(author.get("model")) for r in seats):
        out.append("every reviewer is the author's own model (%s)" % author.get("model"))
    if rank(severity) >= rank("high"):
        out += _council(seats, severity, fallback)
    if rank(severity) >= rank("critical") and not any(
            r.get("lens") == "security" and same(r.get("model")) is not None and same(r.get("model")) not in NEVER_SEAT
            and same(r.get("model")) != same(author.get("model"))
            for r in seats):
        out.append("critical owes one reviewer with the security lens, of a model that is neither Claude Haiku nor the author's")
    findings = rec.get("findings", [])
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
        elif disp == "dismiss" and not (isinstance(f.get("why"), str) and f["why"].strip()):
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
