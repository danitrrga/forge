#!/usr/bin/env python3
"""core.record: the rules a review record must meet to stand for the review a parcel owes, the one set the gate imports.

A record is a PR comment by a collaborator holding MARKER and one ```json block: version 1, head (the SHA reviewed), severity,
author {model, session}, reviewers [{model, session, lens, looked_at}], findings [...], and `fallback` when Opus plus Sonnet
stand for a two-family council. Each rule below has its negative control: a valid record with one property broken, named by
its problem. Moved from 20f9bdf:.github/scripts/review_gate.py with severity in place of R0-R3 and these fixes: the fallback
counts only one Claude Opus and one Claude Sonnet (Haiku never counts for a council); the newest record at the head decides;
looked_at owes every changed file, one GitHub shows no patch for (binary, or too large) included; models are named by id, fwx's aliases mapped once; a reviewer of the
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
         {"filename": "logo.png"}, {"filename": "big.lock", "patch": None}]
READ = ["lib/a.py", "README.md", "logo.png", "big.lock"]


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


def passes(label, r, severity):
    s.eq(label + " passes", problems(r, severity), [])


def fails(label, r, severity, word):
    got = problems(r, severity)
    s.ok(label + " fails", any(word in p for p in got), "got %r, want a problem naming %r" % (got, word))


passes("medium: one other-model reviewer who read every patched file", rec(), "medium")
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
# A file with no patch (binary, or GitHub's large-diff cut) is owed: a high PR once passed with looked_at=[] over such files.
# Red on the rule that skipped it: FAIL: medium: a binary file (no patch) not read fails: got [], want a problem naming 'did not read logo.png'
fails("medium: a binary file (no patch) not read", rec(reviewers=[seat("claude-sonnet-5-5", "s-1", looked=["lib/a.py", "README.md", "big.lock"])]),
      "medium", "did not read logo.png")
fails("medium: a file whose patch is None not read", rec(reviewers=[seat("claude-sonnet-5-5", "s-1", looked=["lib/a.py", "README.md", "logo.png"])]),
      "medium", "did not read big.lock")
fails("medium: version 2", rec(version=2), "medium", "version")
# model_id: one parser, one table. A new id is one row here and, when it is a new kind, one row of record.MODELS.
# Red on 8764441 (stem and family by prefix), among 25 such lines:
#   FAIL: model_id('claude-3-5-haiku-20241022'): got 'claude-3-5-haiku-20241022', want ('anthropic', 'claude', 'haiku')
#   FAIL: model_id('claudehaiku'): got 'claudehaiku', want None
CLAUDE = ("anthropic", "claude")
MODEL_ROWS = [
    ("sonnet", CLAUDE + ("sonnet",)), ("Opus", CLAUDE + ("opus",)), ("haiku", CLAUDE + ("haiku",)), ("fable", CLAUDE + ("fable",)),
    ("claude-sonnet-5-5", CLAUDE + ("sonnet",)), ("claude-opus-5-5", CLAUDE + ("opus",)), ("claude-haiku-5-5", CLAUDE + ("haiku",)),
    ("claude-3-5-haiku-20241022", CLAUDE + ("haiku",)), ("claude-3-opus-20240229", CLAUDE + ("opus",)),
    ("claude-3-5-sonnet-20241022", CLAUDE + ("sonnet",)), ("claude-sonnet-4-5@20250929", CLAUDE + ("sonnet",)),
    ("claude-fable-5-2", CLAUDE + ("fable",)), ("claudehaiku", None), ("claude-3", None), ("claude", None),
    ("gemini-4-neon", ("google", "gemini", "4-neon")), ("gemini-4-neon-0520", ("google", "gemini", "4-neon")),
    ("gemini-4-neon-high", ("google", "gemini", "4-neon")), ("Gemini-2.5-Pro", ("google", "gemini", "2.5-pro")),
    ("gemini-2.5-flash-preview-05-20", ("google", "gemini", "2.5-flash")),
    ("gpt-5", ("openai", "openai", "gpt-5")), ("gpt-5-codex", ("openai", "openai", "gpt-5-codex")),
    ("gpt-5.1-20011101", ("openai", "openai", "gpt-5.1")), ("codex", ("openai", "openai", "codex")),
    ("o3", ("openai", "openai", "o3")), ("o4-mini", ("openai", "openai", "o4-mini")),
    ("mystery-1", None), ("", None), (None, None), (3, None),
]
for given, want in MODEL_ROWS:
    s.eq("model_id(%r)" % (given,), record.model_id(given), want)

# high: two families, or Opus plus Sonnet with `fallback`; Haiku never counts
council = [seat("claude-opus-5-5", "s-1"), seat("gemini-4-neon", "s-2")]
passes("high council whose Claude seat is the author's model (Claude + Gemini 4 Neon)", rec("high", council), "high")
fallback = [seat("claude-opus-5-5", "s-1"), seat("claude-sonnet-5-5", "s-2")]
passes("high: Opus + Sonnet with fallback over a Sonnet executor",
       rec("high", fallback, author={"model": "sonnet", "session": "s-author"}, fallback="Gemini 4 Neon did not start"), "high")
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
passes("critical: council with a security seat", rec("critical", [seat("claude-sonnet-5-5", "s-1", "security"), seat("gemini-4-neon", "s-2")]),
       "critical")
fails("critical: council with no security seat", rec("critical", council), "critical", "security")
s.ok("a critical record stands for a high parcel", problems(rec("critical", [seat("claude-sonnet-5-5", "s-1", "security"),
                                                                            seat("gemini-4-neon", "s-2")]), "high") == [])

# findings
def finding(**kw):
    f = {"id": "F1", "severity": "blocker", "disposition": "fix", "why": "", "rechecked_at": HEAD}
    f.update(kw)
    return f


passes("a fixed blocker re-checked at the head", rec(findings=[finding()]), "medium")
passes("a nit with no disposition", rec(findings=[finding(severity="nit", disposition=None)]), "medium")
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

# round 2 (Gemini 4 Neon's security pass on 8764441). Red there:
#   FAIL: high: dated Haiku + Sonnet with fallback fails: got ['`fallback` stands for one Claude Opus and one Claude Sonnet, not claude-3, claude-sonnet'], want a problem naming 'two models'
#   FAIL: high: an undelimited claudehaiku + Gemini fails: got [], want a problem naming 'family'
#   FAIL: high: dated Opus + dated Sonnet with fallback passes: got ['high owes two models: two families, or one Claude Opus and one Claude Sonnet with `fallback` (Claude Haiku never counts)'], want []
#   FAIL: medium: a versioned id of the author's Gemini model fails: got [], want a problem naming "author's own model"
#   FAIL: medium: a padded copy of the author's session fails: got [], want a problem naming 'session'
#   FAIL: high: two seats of one session fails: got [], want a problem naming 'same session'
#   FAIL: version true fails: got [], want a problem naming 'version'
#   FAIL: findings false fails: got [], want a problem naming 'findings is not a list'
fails("high: dated Haiku + Sonnet with fallback", rec("high", [seat("claude-3-5-haiku-20241022", "s-1"), seat("claude-sonnet-5-5", "s-2")],
                                                    fallback="Neon down"), "high", "two models")
fails("high: an undelimited claudehaiku + Gemini", rec("high", [seat("claudehaiku", "s-1"), seat("gemini-4-neon", "s-2")]), "high", "family")
passes("high: dated Opus + dated Sonnet with fallback", rec("high", [seat("claude-3-opus-20240229", "s-1"),
                                                                     seat("claude-3-5-sonnet-20241022", "s-2")],
                                                            author={"model": "gemini-4-neon", "session": "s-author"}, fallback="x"), "high")
fails("medium: a versioned id of the author's Gemini model",
      rec(author={"model": "gemini-4-neon", "session": "s-author"}, reviewers=[seat("gemini-4-neon-0520", "s-1")]), "medium",
      "author's own model")
fails("high: two Gemini versions are one model", rec("high", [seat("gemini-4-neon", "s-1"), seat("gemini-4-neon-high", "s-2")]), "high",
      "two models")
fails("medium: a blank reviewer session", rec(reviewers=[seat("claude-sonnet-5-5", "  ")]), "medium", "session")
fails("medium: a padded copy of the author's session", rec(reviewers=[seat("claude-sonnet-5-5", " s-author ")]), "medium", "session")
fails("medium: a session that is not a string", rec(reviewers=[seat("claude-sonnet-5-5", 7)]), "medium", "session")
fails("high: two seats of one session", rec("high", [seat("claude-opus-5-5", "s-1"), seat("gemini-4-neon", "s-1 ")]), "high",
      "same session")
fails("version true", rec(version=True), "medium", "version")
fails("findings false", rec(findings=False), "medium", "findings is not a list")
fails("reviewers false", rec(reviewers=False), "medium", "reviewers is not a list")
fails("severity not a string", rec(severity=["high"]), "medium", "the record says")

# round 3 (Gemini 4 Neon's pass 2 on e85eef3): an author model the parser cannot read is a refusal, as a reviewer's is; the real
# ids with a context suffix or a thinking variant parse. Red on e85eef3:
#   FAIL: medium: an author model no row reads ('unknown') fails: got [], want a problem naming 'author'
#   FAIL: model_id('claude-opus-4-6[1m]'): got None, want ('anthropic', 'claude', 'opus')
#   FAIL: a dismissal whose why is true fails: got [], want a problem naming 'no why'
for model in ("unknown", "claude-opus-9-thinking-x", "gpt", ""):
    fails("medium: an author model no row reads (%r)" % model, rec(author={"model": model, "session": "s-author"}), "medium", "author")
    fails("critical: an author model no row reads (%r)" % model,
          rec("critical", [seat("claude-opus-5-5", "s-1", "security"), seat("gemini-4-neon", "s-2")],
              author={"model": model, "session": "s-author"}), "critical", "author")
for given, want in (("claude-opus-4-6[1m]", CLAUDE + ("opus",)), ("claude-opus-5-5-thinking", CLAUDE + ("opus",)),
                    ("claude-sonnet-4-5-20250929-thinking", CLAUDE + ("sonnet",)), ("opus[1m]", CLAUDE + ("opus",)),
                    ("claude-3-7-sonnet-20250219-thinking", CLAUDE + ("sonnet",)), ("gemini-4-neon[1m]", ("google", "gemini", "4-neon"))):
    s.eq("model_id(%r)" % given, record.model_id(given), want)
fails("medium: the author's [1m] id and the reviewer's plain id are one model",
      rec(author={"model": "claude-opus-5-5[1m]", "session": "s-author"}, reviewers=[seat("claude-opus-5-5", "s-1")]), "medium",
      "author's own model")
fails("critical: the security seat is the author's thinking variant",
      rec("critical", [seat("claude-opus-5-5", "s-1", "security"), seat("gemini-4-neon", "s-2")],
          author={"model": "claude-opus-5-5-thinking", "session": "s-author"}), "critical", "security")
fails("a dismissal whose why is true", rec(findings=[finding(severity="should", disposition="dismiss", why=True)]), "medium", "no why")

# Phase 18 (review at close): a seat that read an earlier head (`read_at`) counts only beside `recheck` reviewers at the head who
# read every owed file its `looked_at` lacks. A recheck is a fresh session, not Haiku, not the author's model, and counts toward
# neither the council nor the security lens. Red on the record.py before this rule (every case below passed or failed for the
# wrong reason, the first one first):
#   FAIL high: seats at H1 plus a recheck that read new.py passes: got ['reviewer 1 (claude-opus-5-5) did not read new.py', ...], want []
H1 = "1" * 40
NEW = FILES + [{"filename": "new.py", "patch": "@@ -0,0 +1 @@"}]
SAUTHOR = {"model": "claude-sonnet-5-5", "session": "s-author"}


def old(model, session, lens="general"):
    return dict(seat(model, session, lens), read_at=H1)


def recheck(model="claude-opus-5-5", session="s-re", looked=("new.py",), **kw):
    return dict({"model": model, "session": session, "lens": "general", "looked_at": list(looked), "read_at": HEAD, "recheck": True}, **kw)


def rnew(severity="high", seats=None, **kw):
    seats = seats if seats is not None else [old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"), recheck()]
    return rec(severity, seats, author=kw.pop("author", SAUTHOR), **kw)


def pnew(r, severity="high"):
    return problems(r, severity, NEW)


s.eq("high: seats at H1 plus a recheck that read new.py passes", pnew(rnew()), [])
s.eq("medium: one seat at H1 plus a recheck passes", pnew(rnew("medium", [old("claude-opus-5-5", "s-1"), recheck()]), "medium"), [])
s.eq("a seat at the head still owes every file", pnew(rnew("medium", [seat("claude-opus-5-5", "s-1"), recheck()]), "medium")[:1],
     ["reviewer 1 (claude-opus-5-5) did not read new.py"])


def nofail(label, r, severity, word):
    got = pnew(r, severity)
    s.ok(label + " fails", any(word in p for p in got), "got %r, want a problem naming %r" % (got, word))


nofail("a stale seat with no recheck", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2")]), "high", "recheck")
nofail("a recheck that did not read new.py", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                                                          recheck(looked=["lib/a.py"])]), "high", "new.py")
nofail("a recheck that read at the old head", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                                                            recheck(read_at=H1)]), "high", "recheck")
nofail("a Haiku recheck", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"), recheck("claude-haiku-5-5")]),
       "high", "Haiku")
nofail("a recheck by the author's model", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                                                       recheck("claude-sonnet-5-5")]), "high", "author's own model")
nofail("a recheck in the author's session", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                                                         recheck(session="s-author")]), "high", "session")
nofail("a recheck in a seat's session", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                                                     recheck(session="s-1")]), "high", "same session")
nofail("a recheck of no known model", rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                                                   recheck("mystery-1")]), "high", "family")
# the recheck counts toward neither the council nor the security lens
nofail("a recheck is not the second council model", rnew(seats=[old("claude-opus-5-5", "s-1"), recheck("gemini-4-neon")]), "high", "two")
nofail("a recheck is not the security seat",
       rnew("critical", [old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"), recheck(lens="security")]), "critical", "security")
nofail("a record of rechecks alone", rnew("medium", [recheck()]), "medium", "no reviewer")
nofail("a recheck that is not a boolean", rnew("medium", [old("claude-opus-5-5", "s-1"), recheck(recheck="yes")]), "medium", "recheck")
s.eq("critical: stale seats, a security seat among them, plus a recheck pass",
     pnew(rnew("critical", [old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2", "security"), recheck()]), "critical"), [])
# a pre-phase record (no read_at, no recheck) is unchanged: the seats at the head owe every file
s.eq("a pre-phase high record over the new file set owes new.py", pnew(rec("high", council, author=SAUTHOR))[:1],
     ["reviewer 1 (claude-opus-5-5) did not read new.py"])

# A close of two fix rounds has a recheck of the first fix (read at the head before it) and one of the second (read at the head):
# recheck files union across rounds beside at least one recheck at the head, while empty looked_at or malformed read_at fail closed.
s.eq("a superseded recheck beside one at the head passes",
     pnew(rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"), recheck(session="s-re1", read_at="2" * 40), recheck()])), [])
# F4: fix 1 added new.py (read by r2-recheck at H2), fix 2 edited lib/a.py only (read by r3-recheck at HEAD): passes beside a recheck at HEAD, fails without one
s.eq("two fix rounds: fix 1 added new.py read by r2-recheck, fix 2 edited lib/a.py read by r3-recheck passes",
     pnew(rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                      recheck(session="s-re1", read_at="2" * 40, looked=["lib/a.py", "new.py"]),
                      recheck(session="s-re2", read_at=HEAD, looked=["lib/a.py"])])), [])
nofail("two fix rounds without a recheck at head still fails",
       rnew(seats=[old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                   recheck(session="s-re1", read_at="2" * 40, looked=["lib/a.py", "new.py"])]), "high", "recheck")
# F1: stale primary seats with empty looked_at must never pass even beside a full recheck
nofail("critical: stale primary seats with empty looked_at",
       rnew("critical", [dict(seat("claude-opus-5-5", "s-1", looked=[]), read_at=H1),
                         dict(seat("gemini-4-neon", "s-2", "security", looked=[]), read_at=H1),
                         recheck(looked=READ + ["new.py"])]), "critical", "looked_at")
nofail("high: stale primary seat with blank-string looked_at",
       rnew("high", [dict(seat("claude-opus-5-5", "s-1", looked=["  "]), read_at=H1),
                     old("gemini-4-neon", "s-2"), recheck(looked=READ + ["new.py"])]), "high", "looked_at")
# F2: a recheck with empty or non-list looked_at fails even when no new file was added
fails("high: a recheck with empty looked_at when no new file was added",
      rnew("high", [old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"), recheck(looked=[])]), "high", "looked_at")
fails("high: a recheck with null looked_at when no new file was added",
      rnew("high", [old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"), dict(recheck(), looked_at=None)]), "high", "looked_at")
# F3: malformed read_at on a primary seat or recheck is refused
nofail("medium: primary seat with read_at null",
       rnew("medium", [dict(seat("claude-opus-5-5", "s-1", looked=["lib/a.py"]), read_at=None), recheck(looked=READ + ["new.py"])]), "medium", "read_at")
nofail("medium: primary seat with blank read_at",
       rnew("medium", [dict(seat("claude-opus-5-5", "s-1", looked=["lib/a.py"]), read_at="  "), recheck(looked=READ + ["new.py"])]), "medium", "read_at")
nofail("high: recheck with missing read_at beside a valid recheck",
       rnew("high", [old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                     {"model": "claude-opus-5-5", "session": "s-re1", "lens": "general", "looked_at": ["lib/a.py"], "recheck": True},
                     recheck(session="s-re2")]), "high", "read_at")
nofail("high: recheck with read_at null beside a valid recheck",
       rnew("high", [old("claude-opus-5-5", "s-1"), old("gemini-4-neon", "s-2"),
                     recheck(session="s-re1", read_at=None, looked=["lib/a.py"]), recheck(session="s-re2")]), "high", "read_at")

s.done()
