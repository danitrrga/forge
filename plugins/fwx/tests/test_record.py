#!/usr/bin/env python3
"""core.record: the rules a review record must meet to stand for the review a parcel owes, the one set the gate imports.

A record is a PR comment by a collaborator holding MARKER and one ```json block: version 1, head (the SHA reviewed), severity,
author {model, session}, reviewers [{model, session, lens, looked_at}], findings [...], and `fallback` when Opus plus Sonnet
stand for a two-family council. Each rule below has its negative control: a valid record with one property broken, named by
its problem. Moved from 20f9bdf:.github/scripts/review_gate.py with severity in place of R0-R3 and these fixes: the fallback
counts only one Claude Opus and one Claude Sonnet (Haiku never counts for a council); the newest record at the head decides;
looked_at owes only the files GitHub shows a patch for; models are named by id, fwx's aliases mapped once; a reviewer of the
author's own model is refused only when no reviewer of another model is there (a Claude plus Gemini 4 Neon council whose Claude
seat is the executor's model passes, and so does an Opus plus Sonnet fallback over a Sonnet executor).

Seen red before the module existed: FAIL: import fwx.core.record. Then each fix reverted to 20f9bdf's behaviour in a copy of
core/record.py, seen red (first FAIL line):
  - Haiku counted and any two Claude models standing in with `fallback` (20f9bdf:review_gate.py:170-177):
      FAIL: high: Haiku + Sonnet with fallback fails: got [], want a problem naming Opus and Sonnet
  - every changed file owed in looked_at, binary or not (:166):
      FAIL: medium: one other-model reviewer who read every patched file passes: got ['reviewer 1 (claude-sonnet-5-5) did not read logo.png'], want []
  - any passing record wins, an older one over a newer failing one (:222):
      FAIL: the newest record at the head decides: an older passing one does not: ({...the older record...}, None)
  - a reviewer of the author's model refused even beside one of another model (:168):
      FAIL: high council whose Claude seat is the author's model (Claude + Gemini 4 Neon) passes: got ["every reviewer is the author's own model (claude-opus-5-5)"], want []
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
s = helpers.Suite()
try:
    from fwx.core import record
except ImportError as e:
    s.ok("import fwx.core.record", False, str(e))
    s.done()

HEAD = "a1b2c3d4e5f6a7b8c9d0a1b2c3d4e5f6a7b8c9d0"
FILES = [{"filename": "lib/a.py", "patch": "@@ -1 +1 @@"}, {"filename": "README.md", "patch": "@@ -1 +1 @@"},
         {"filename": "logo.png"}]
READ = ["lib/a.py", "README.md"]


def rec(severity="medium", reviewers=None, **kw):
    r = {"version": 1, "head": HEAD, "severity": severity, "author": {"model": "claude-opus-5-5", "session": "s-author"},
         "reviewers": reviewers if reviewers is not None else [
             {"model": "claude-sonnet-5-5", "session": "s-1", "lens": "general", "looked_at": list(READ)}],
         "findings": []}
    r.update(kw)
    return r


def seat(model, session, lens="general", looked=None):
    return {"model": model, "session": session, "lens": lens, "looked_at": list(READ if looked is None else looked)}


def problems(r, severity="medium", files=FILES):
    return record.record_problems(r, severity, HEAD, files)


def passes(label, r, severity="medium"):
    s.eq(label + " passes", problems(r, severity), [])


def fails(label, r, severity, word):
    got = problems(r, severity)
    s.ok(label + " fails", any(word in p for p in got), "got %r, want a problem naming %r" % (got, word))


passes("medium: one other-model reviewer who read every patched file", rec())
fails("medium: stale head", rec(head="f" * 40), "medium", "stale")
fails("medium: the record says low", rec(severity="low"), "medium", "the record says low")
fails("medium: the reviewer's session is the author's", rec(reviewers=[seat("claude-sonnet-5-5", "s-author")]), "medium", "session")
fails("medium: the one reviewer is the author's model", rec(reviewers=[seat("claude-opus-5-5", "s-1")]), "medium", "author's own model")
fails("medium: the author named by alias, the reviewer by id of the same model",
      rec(author={"model": "opus", "session": "s-author"}, reviewers=[seat("claude-opus-5-5", "s-1")]), "medium", "author's own model")
fails("medium: a model of no known family", rec(reviewers=[seat("mystery-1", "s-1")]), "medium", "family")
fails("medium: no reviewer", rec(reviewers=[]), "medium", "no reviewer")
fails("medium: a patched file not read", rec(reviewers=[seat("claude-sonnet-5-5", "s-1", looked=["README.md"])]), "medium",
      "did not read lib/a.py")
s.eq("a binary file (no patch) is not owed in looked_at", problems(rec()), [])
fails("medium: version 2", rec(version=2), "medium", "version")
s.eq("aliases map to ids", [record.model_id(m) for m in ("sonnet", "Opus", "haiku", "fable", "gemini-4-neon")],
     ["claude-sonnet", "claude-opus", "claude-haiku", "claude-fable", "gemini-4-neon"])
s.eq("families", [record.family(m) for m in ("sonnet", "claude-opus-5-5", "gemini-4-neon", "gpt-5", "mystery")],
     ["claude", "claude", "gemini", "openai", None])

# high: two families, or Opus plus Sonnet with `fallback`; Haiku never counts
council = [seat("claude-opus-5-5", "s-1"), seat("gemini-4-neon", "s-2")]
passes("high council whose Claude seat is the author's model (Claude + Gemini 4 Neon)", rec("high", council))
fallback = [seat("claude-opus-5-5", "s-1"), seat("claude-sonnet-5-5", "s-2")]
passes("high: Opus + Sonnet with fallback over a Sonnet executor",
       rec("high", fallback, author={"model": "sonnet", "session": "s-author"}, fallback="Gemini 4 Neon did not start"))
fails("high: Opus + Sonnet without fallback", rec("high", fallback), "high", "two model families")
haiku = [seat("claude-haiku-5-5", "s-1"), seat("claude-sonnet-5-5", "s-2")]
got = problems(rec("high", haiku, fallback="Neon down"), "high")
s.ok("high: Haiku + Sonnet with fallback fails", any("Opus" in p and "Sonnet" in p for p in got),
     "got %r, want a problem naming Opus and Sonnet" % got)
fails("high: Haiku + Gemini (Haiku never counts)", rec("high", [seat("claude-haiku-5-5", "s-1"), seat("gemini-4-neon", "s-2")]),
      "high", "two model")
fails("high: one reviewer", rec("high"), "high", "two")
fails("high: two seats of one model", rec("high", [seat("claude-sonnet-5-5", "s-1"), seat("claude-sonnet-5-5", "s-2")],
                                              fallback="x"), "high", "two")
# critical: the same plus one security lens
passes("critical: council with a security seat", rec("critical", [seat("claude-opus-5-5", "s-1", "security"), seat("gemini-4-neon", "s-2")]))
fails("critical: council with no security seat", rec("critical", council), "critical", "security")
s.ok("a critical record stands for a high parcel", problems(rec("critical", [seat("claude-opus-5-5", "s-1", "security"),
                                                                            seat("gemini-4-neon", "s-2")]), "high") == [])

# findings
def finding(**kw):
    f = {"id": "F1", "severity": "blocker", "disposition": "fix", "why": "", "rechecked_at": HEAD}
    f.update(kw)
    return f


passes("a fixed blocker re-checked at the head", rec(findings=[finding()]))
passes("a nit with no disposition", rec(findings=[finding(severity="nit", disposition=None)]))
fails("an open blocker", rec(findings=[finding(disposition=None)]), "medium", "open blocker")
fails("a blocker as consider", rec(findings=[finding(disposition="consider")]), "medium", "never consider")
fails("a dismissal with no why", rec(findings=[finding(severity="should", disposition="dismiss")]), "medium", "no why")
fails("a fixed blocker not re-checked at the head", rec(findings=[finding(rechecked_at="0" * 40)]), "medium", "not re-checked")
fails("a finding severity of no kind", rec(findings=[finding(severity="major")]), "medium", "major")


# parse_records and judge: collaborators only, the newest record at the head decides
def comment(r, who="MEMBER", raw=None):
    return {"author_association": who, "body": raw if raw is not None else record.render(r)}


good, bad = rec(), rec(reviewers=[seat("claude-sonnet-5-5", "s-1", looked=[])])
s.eq("render then parse gives the record back", [x[1] for x in record.parse_records([comment(good)])], [good])
s.eq("a non-collaborator's record is no record", record.parse_records([comment(good, who="NONE")]), [])
got = record.parse_records([comment(None, raw=record.MARKER + "\nno block")])
s.ok("a record with no json block is reported", bool(got and got[0][2] and "json" in got[0][2]), repr(got))
r, why = record.judge([comment(good), comment(bad)], "medium", HEAD, FILES)
s.ok("the newest record at the head decides: an older passing one does not", r is None and "did not read" in (why or ""), repr((r, why)))
r, why = record.judge([comment(bad), comment(good)], "medium", HEAD, FILES)
s.eq("a newer passing record over an older failing one passes", (r, why), (good, None))
r, why = record.judge([comment(good), comment(rec(head="e" * 40))], "medium", HEAD, FILES)
s.eq("a newer record for another head does not hide the one at the head", (r, why), (good, None))
r, why = record.judge([comment(rec(head="e" * 40))], "medium", HEAD, FILES)
s.ok("only a stale record: stale", r is None and "stale" in why, why)
r, why = record.judge([], "medium", HEAD, FILES)
s.eq("no record", (r, why), (None, "no review record"))
r, why = record.judge([comment(good, who="NONE")], "medium", HEAD, FILES)
s.eq("a forged record (not a collaborator) is no record", (r, why), (None, "no review record"))

# fix round (Sonnet review of PR 365). Red on 13b669e:
#   FAIL: an author with no model fails: got [], want a problem naming 'author'
#   FAIL: reviewers a number: a clean refusal: TypeError: 'int' object is not iterable
#   FAIL: the newest record at the head decides, malformed or not: a malformed newest record refuses: ({...the older record...}, None)
#   FAIL: critical: the security seat held by the author's model fails: got [], want a problem naming 'security'
fails("an author with no model", rec(author={"session": "s-author"}), "medium", "author")
fails("an author with no session", rec(author={"model": "claude-opus-5-5"}), "medium", "author")
fails("an author that is not an object", rec(author="opus"), "medium", "author")
for label, kw in (("reviewers not a list", {"reviewers": "claude-sonnet"}), ("findings not a list", {"findings": {"id": "F1"}}),
                  ("reviewers a number", {"reviewers": 3})):
    try:
        got = problems(rec(**kw))
        s.ok("%s: a clean refusal" % label, any("not a list" in p for p in got), repr(got))
    except Exception as e:  # noqa: BLE001
        s.ok("%s: a clean refusal" % label, False, "%s: %s" % (type(e).__name__, e))
broken = comment(None, raw=record.MARKER + "\n```json\n{not json\n```\n")
r, why = record.judge([comment(good), broken], "medium", HEAD, FILES)
s.ok("the newest record at the head decides, malformed or not: a malformed newest record refuses", r is None and "malformed" in (why or ""),
     repr((r, why)))
r, why = record.judge([broken, comment(good)], "medium", HEAD, FILES)
s.eq("a valid record after a malformed one passes", (r, why), (good, None))
# critical: the security seat is held by a model that is not Haiku and is not the author's (claude-opus-5-5)
sec_other = [seat("claude-sonnet-5-5", "s-1", "security"), seat("gemini-4-neon", "s-2")]
passes("critical: the security seat held by another model than the author's", rec("critical", sec_other), "critical")
passes("critical: the security seat held by the second provider", rec("critical", [seat("claude-opus-5-5", "s-1"),
                                                                                  seat("gemini-4-neon", "s-2", "security")]), "critical")
fails("critical: the security seat held by the author's model",
      rec("critical", [seat("claude-opus-5-5", "s-1", "security"), seat("gemini-4-neon", "s-2")]), "critical", "security")
fails("critical: the security seat held by Haiku",
      rec("critical", [seat("claude-haiku-5-5", "s-1", "security"), seat("claude-sonnet-5-5", "s-2"), seat("gemini-4-neon", "s-3")]),
      "critical", "security")
passes("critical: Opus + Sonnet fallback over a Sonnet executor, Opus on security",
       rec("critical", [seat("claude-opus-5-5", "s-1", "security"), seat("claude-sonnet-5-5", "s-2")],
           author={"model": "sonnet", "session": "s-author"}, fallback="Neon did not start"), "critical")
fails("critical: one reviewer of the author's model", rec("critical", [seat("claude-opus-5-5", "s-1", "security")]), "critical",
      "author's own model")

s.done()
