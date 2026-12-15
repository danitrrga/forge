#!/usr/bin/env python3
r"""lib/fwx/execute/cost.py (17 T3): the orchestrator of a phase, found from the session files and read from the phase's first audit row.

A toy projects folder holds the transcript of a session bound to the phase (in a project folder of its own, not the worktree's), one of a session bound to
another phase, and the subagents of the first with their meta files. It must count only the main-chat calls from the first audit row (a streamed message
once), sum the subagents by type and model, count the cache rewrites after a gap as one line (count, tokens written, $) and leave a call after a gap whose
cache was still warm out of it, find the session by CLAUDE_CODE_SESSION_ID when no file binds it, and say `NOT RUN, NOT ARMED` with no session.

Seen red on variants of the code (the module has no `orchestrator_cost` before it):
  counting the whole transcript from its first call:                 FAIL: orchestrator calls: got 7, want 4
  a call after a gap counted a rewrite whatever it wrote:            FAIL: cache rewrites: got 2, want 1
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib"))
from fwx.execute import cost  # noqa: E402

DAY = datetime.date(2030, 1, 2).isoformat()  # built, not written: a literal date is a lint hit
s = helpers.Suite()
M = 1_000_000
tmp = helpers.mkdtemp("fwx-cost-orch-")
proj = os.path.join(tmp, "projects")
sess = os.path.join(tmp, "fwx", "sessions")
os.makedirs(sess)
PHASE = ".fwx/milestones/v2/phases/20-toy"
audit = os.path.join(tmp, "audit.tsv")
with open(audit, "w", encoding="utf-8") as f:
    f.write("date\tkind\tsha\tdetail\trc\n" + DAY + "T10:00:00Z\tstage\tabc\texecuting\t\n" + DAY + "T11:00:00Z\tstage\tabc\treview\t\n")


def bind(sid, phase):
    with open(os.path.join(sess, sid + ".json"), "w", encoding="utf-8") as f:
        json.dump({"subproject": None, "phase_dir": phase}, f)


def msg(mid, ts, model="claude-opus-5-5", inp=0, out=0, read=0, write=0, side=False):
    return json.dumps({"isSidechain": side, "timestamp": ts, "type": "assistant", "message": {"id": mid, "model": model, "usage": {
        "input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": read, "cache_creation_input_tokens": write,
        "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": write}}}})


def put(folder, name, lines):
    d = os.path.join(proj, folder)
    os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# the orchestrator: 3 calls before the phase's first audit row (out), then 4 counted
main = [
    msg("a1", DAY + "T08:00:00Z", inp=1, write=100_000),
    msg("a2", DAY + "T08:01:00Z", inp=1, read=100_000),
    msg("a3", DAY + "T08:02:00Z", inp=1, read=100_000),
    msg("b1", DAY + "T10:01:00Z", inp=1, out=100, read=200_000),                  # first counted
    msg("b1", DAY + "T10:01:01Z", inp=1, out=300, read=200_000),                  # the same message streamed: once, its last line
    msg("b2", DAY + "T10:02:00Z", inp=1, out=100, read=200_000),
    msg("b3", DAY + "T10:30:00Z", inp=1, out=100, write=200_000),                 # after a gap, the cache written again: a rewrite
    msg("b4", DAY + "T10:50:00Z", inp=1, out=100, read=180_000, write=10_000),    # after a gap, the cache still warm: no rewrite
    msg("x1", DAY + "T10:51:00Z", inp=999, side=True),                            # a sidechain line is no main-chat call
]
put("C--toy-main", "sid-main.jsonl", main)
put("C--toy-main", "sid-other.jsonl", [msg("o1", DAY + "T10:05:00Z", inp=1 * M)])
sub = os.path.join("C--toy-main", "sid-main", "subagents")
for n, kind, model, inp in (("agent-1", "fwx:reviewer", "claude-opus-5-5", 1 * M), ("agent-2", "fwx:reviewer", "claude-opus-5-5", 1 * M),
                            ("agent-3", "Explore", "claude-sonnet-5-5", 1 * M)):
    put(sub, n + ".jsonl", [msg("s-" + n, DAY + "T10:10:00Z", model=model, inp=inp)])
    with open(os.path.join(proj, sub, n + ".meta.json"), "w", encoding="utf-8") as f:
        json.dump({"agentType": kind, "description": "SECRET TEXT", "model": model}, f)
put(sub, "agent-0.jsonl", [msg("s-old", DAY + "T07:00:00Z", model="claude-opus-5-5", inp=9 * M)])  # before the phase
with open(os.path.join(proj, sub, "agent-0.meta.json"), "w", encoding="utf-8") as f:
    json.dump({"agentType": "fwx:reviewer"}, f)
bind("sid-main", PHASE)
bind("sid-other", ".fwx/milestones/v2/phases/21-other")
with open(os.path.join(sess, "sid-main.budget.json"), "w") as f:  # a leftover of an old hook is no session
    f.write("{not json")

got = cost.orchestrator_cost(sess, PHASE, audit, proj)
s.eq("orchestrator session", got["session"], "sid-main")
s.eq("orchestrator calls", got["calls"], 4)
t = got["tokens"]["claude-opus-5-5"]
s.eq("orchestrator tokens", (t["input"], t["output"], t["cache_read"], t["write_1h"]), (4, 600, 580_000, 210_000))
s.eq("cache rewrites", got["rewrites"]["count"], 1)
s.eq("rewrite tokens", got["rewrites"]["tokens"], 200_000)
s.eq("rewrite $", round(got["rewrites"]["usd"], 4), round(200_000 * 4.0 * 2.0 / 1e6, 4))
s.eq("subagents", {k: {m: x["input"] for m, x in v["tokens"].items()} for k, v in got["subagents"].items()},
     {"fwx:reviewer": {"claude-opus-5-5": 2 * M}, "Explore": {"claude-sonnet-5-5": 1 * M}})
s.eq("subagent $", {k: round(v["usd"], 2) for k, v in got["subagents"].items()}, {"fwx:reviewer": 8.0, "Explore": 2.0})
s.ok("no transcript text kept", "SECRET" not in json.dumps(got))
# r1-F4: the chat shows its tokens (4 + 600 + 580,000 + 210,000) beside the $
s.ok("line", cost.orchestrator_text(got).startswith("claude-opus-5-5 790.6k tok $"), cost.orchestrator_text(got))

# r1-F5.x: two sessions bound to the phase (a resumed chat) are both its orchestrator: their calls and $ add up
put("C--toy-main", "sid-main2.jsonl", [msg("m1", DAY + "T10:03:00Z", inp=1, read=100_000), msg("m2", DAY + "T10:04:00Z", inp=1, read=100_000)])
bind("sid-main2", PHASE)
g = cost.orchestrator_cost(sess, PHASE, audit, proj)
s.eq("two bound sessions: calls and sessions", (g["calls"], g["sessions"]), (6, ["sid-main", "sid-main2"]))
s.eq("two bound sessions: $ add up", round(g["usd"], 4), round(got["usd"] + 200_000 * 0.20 / 1e6 + 2 * 4.0 / 1e6, 4))

# o-r2-F2.x: one of three bound sessions has no transcript: the orchestrator is NOT RUN, NOT ARMED (looked for 3, found 2), never the readable one's $ alone
bind("sid-gone", PHASE)
p = cost.orchestrator_cost(sess, PHASE, audit, proj)
s.eq("a bound session without a transcript: text", cost.orchestrator_text(p, 0), "NOT RUN, NOT ARMED (looked for 3, found 2)")  # red: '790.6k tok ...'
os.makedirs(os.path.join(tmp, "partial"))
open(os.path.join(tmp, "partial", "audit.tsv"), "w", encoding="utf-8", newline="\n").write(open(audit, encoding="utf-8").read())
pc = cost.phase_cost(os.path.join(tmp, "no-runs"), sess, os.path.join(tmp, "partial"), PHASE, proj)
s.ok("a bound session without a transcript: orchestrator is unread", "orchestrator" in pc["total"]["unread"] and pc["total"]["usd"] is None, str(pc["total"]))
os.remove(os.path.join(sess, "sid-gone.json"))
os.remove(os.path.join(sess, "sid-main2.json"))

# r1-F1: the chat that runs `wave cost` is not the phase's orchestrator: the bound session wins over a different CLAUDE_CODE_SESSION_ID,
# whether that one has a transcript of its own (sid-env, unbound) or is bound to another phase (sid-other)
put("C--toy-main", "sid-env.jsonl", [msg("e1", DAY + "T10:05:00Z", inp=1 * M)])
for label, env in (("an unbound chat", "sid-env"), ("a chat bound to another phase", "sid-other")):
    g = cost.orchestrator_cost(sess, PHASE, audit, proj, env_sid=env)
    s.eq("bound session beats the environment's: " + label, (g["session"], g["calls"]), ("sid-main", 4))

# no file binds the session: CLAUDE_CODE_SESSION_ID finds it, in any project folder
os.remove(os.path.join(sess, "sid-main.json"))
s.eq("no session bound", cost.orchestrator_cost(sess, PHASE, audit, proj), None)
s.eq("session from the environment", cost.orchestrator_cost(sess, PHASE, audit, proj, env_sid="sid-main")["calls"], 4)
# r1-F1.x: a chat bound to another phase is that phase's orchestrator, never this one's fallback
s.eq("environment session bound to another phase", cost.orchestrator_cost(sess, PHASE, audit, proj, env_sid="sid-other"), None)
s.eq("environment session without a transcript", cost.orchestrator_cost(sess, PHASE, audit, proj, env_sid="sid-gone"), None)
s.eq("text with no session", cost.orchestrator_text(None, 0), "NOT RUN, NOT ARMED (looked for 0, found 0)")
s.eq("text with a session looked for and not found", cost.orchestrator_text(None, 2), "NOT RUN, NOT ARMED (looked for 2, found 0)")
s.eq("no audit row", cost.orchestrator_cost(sess, PHASE, os.path.join(tmp, "none.tsv"), proj, env_sid="sid-main"), None)

# o-r2-CO2: a cache rewrite of a model without a price says so, never $0.00
put("C--toy-mys", "sid-mys.jsonl", [msg("y1", DAY + "T10:01:00Z", model="claude-mystery-9", inp=1, read=200_000),
                                    msg("y2", DAY + "T10:30:00Z", model="claude-mystery-9", inp=1, write=200_000)])
bind("sid-mys", ".fwx/milestones/v2/phases/22-mys")
my = cost.orchestrator_cost(sess, ".fwx/milestones/v2/phases/22-mys", audit, proj)
# red: ... 2 calls; cache rewrites after a gap: 1, 200,000 tokens written, $0.00
s.eq("unpriced rewrite", cost.orchestrator_text(my).split("; ")[-1], "cache rewrites after a gap: 1, 200,000 tokens written, no price for claude-mystery-9")
s.ok("priced rewrite keeps its $", cost.orchestrator_text(got).endswith("200,000 tokens written, $1.60"), cost.orchestrator_text(got))
os.remove(os.path.join(sess, "sid-mys.json"))

# r1-F1.x: Claude Code's '<synthetic>' zero-token placeholder is no call, no unpriced model and no cache rewrite, and it hides no real rewrite after it
# red: calls 3 != 2, unpriced ['<synthetic>'], rewrites count 1 with 0 tokens and the real 200k-token one missed
put("C--toy-syn", "sid-syn.jsonl", [msg("n1", DAY + "T10:01:00Z", inp=1, read=200_000),
                                    msg("n2", DAY + "T10:16:00Z", model="<synthetic>"),
                                    msg("n3", DAY + "T10:16:05Z", inp=1, write=200_000)])
bind("sid-syn", ".fwx/milestones/v2/phases/23-syn")
sy = cost.orchestrator_cost(sess, ".fwx/milestones/v2/phases/23-syn", audit, proj)
s.eq("synthetic: calls and unpriced", (sy["calls"], sy["unpriced"]), (2, []))
s.eq("synthetic: the real rewrite is found", (sy["rewrites"]["count"], sy["rewrites"]["tokens"], sy["rewrites"]["unpriced"]), (1, 200_000, []))
os.remove(os.path.join(sess, "sid-syn.json"))
s.eq("synthetic: not a model of read_transcript", cost.read_transcript(os.path.join(proj, "C--toy-syn", "sid-syn.jsonl")).keys(), {"claude-opus-5-5"})

# r1-F3: the wall of a closed phase ends at its close row, not at now (a later call must give the same wall)
def toy_phase(name, *rows):
    d = os.path.join(tmp, name)
    os.makedirs(d)
    with open(os.path.join(d, "audit.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("date\tkind\tsha\tdetail\trc\n" + "".join("%sT%s\t%s\tabc\t%s\t\n" % (DAY, at, kind, detail) for at, kind, detail in rows))
    return d


def wall(d, now=None):
    return cost.phase_cost(os.path.join(tmp, "no-runs"), sess, d, PHASE, proj, now=now)["wall"]


NOW = datetime.datetime(2031, 1, 1, tzinfo=datetime.timezone.utc).timestamp()
closed = toy_phase("closed-phase", ("10:00:00Z", "stage", "executing"), ("11:00:00Z", "stage", "closed"), ("11:30:00Z", "evidence", "late note"))
s.eq("closed phase: wall ends at the close row", wall(closed, NOW), 3600.0)
s.eq("closed phase: the same wall at any later time", wall(closed, NOW + 86400), 3600.0)
open_ = toy_phase("open-phase", ("10:00:00Z", "stage", "executing"))
s.eq("open phase: wall runs to now", wall(open_, NOW), NOW - cost._when(DAY + "T10:00:00Z"))

# r1-F7: a cancelled phase ends at its row too, and a phase reopened after a close is open again
cancelled = toy_phase("cancelled-phase", ("10:00:00Z", "stage", "executing"), ("12:00:00Z", "stage", "cancelled"))
s.eq("cancelled phase: wall ends at the cancel row", wall(cancelled, NOW), 7200.0)
reopened = toy_phase("reopened-phase", ("10:00:00Z", "stage", "executing"), ("11:00:00Z", "stage", "closed"), ("12:00:00Z", "stage", "executing"))
s.eq("reopened phase: wall runs to now", wall(reopened, NOW), NOW - cost._when(DAY + "T10:00:00Z"))

# r1-F1 (close review): a bound chat's calls, and its subagents', after the close row are no cost of the closed phase
# red: FAIL: closed phase: calls after the close row: got (2, 2000000), want (1, 1000000)
LATE = ".fwx/milestones/v2/phases/24-late"
put("C--toy-late", "sid-late.jsonl", [msg("l1", DAY + "T10:30:00Z", inp=1), msg("l2", DAY + "T11:30:00Z", inp=1)])
put(os.path.join("C--toy-late", "sid-late", "subagents"), "agent-1.jsonl",
    [msg("ls1", DAY + "T10:40:00Z", inp=1 * M), msg("ls2", DAY + "T11:40:00Z", inp=1 * M)])
with open(os.path.join(proj, "C--toy-late", "sid-late", "subagents", "agent-1.meta.json"), "w", encoding="utf-8") as f:
    json.dump({"agentType": "Explore"}, f)
bind("sid-late", LATE)
late = cost.orchestrator_cost(sess, LATE, os.path.join(closed, "audit.tsv"), proj)
s.eq("closed phase: calls after the close row", (late["calls"], late["subagents"]["Explore"]["tokens"]["claude-opus-5-5"]["input"]), (1, 1 * M))
lo = cost.orchestrator_cost(sess, LATE, os.path.join(open_, "audit.tsv"), proj)
s.eq("open phase: every call counts", (lo["calls"], lo["subagents"]["Explore"]["tokens"]["claude-opus-5-5"]["input"]), (2, 2 * M))  # negative control
os.remove(os.path.join(sess, "sid-late.json"))

# r1-F2.x: the block names the models of the chat's subagents (an unpriced one with its tokens, beside the priced one of the same type) and each run's wall
tk = lambda n: dict.fromkeys(cost.FIELDS, 0) | {"input": n}  # noqa: E731
subs = {"Explore": {"tokens": {"claude-sonnet-5-5": tk(M), "claude-mystery-9": tk(500_000)}, "usd": 2.0},
        "fwx:planner": {"tokens": {"claude-mystery-9": tk(500_000)}, "usd": None}}
c = {"wall": 3600.0, "orchestrator": dict(got, subagents=subs), "sessions_looked": 1, "readable": True, "total": {"usd": 4.0, "unread": []},
     "workers": {"roles": {}, "gemini": {"seats": 0, "failed": []}, "fallbacks": [], "passes": {},
                 "runs": [{"run": "20.1-first-aaa-1", "wall": 4200.0}, {"run": "20.2-second-bbb-1", "wall": None}]}}
lines = cost.block(c)
s.eq("subagents line", [x for x in lines if "subagents" in x],
     ["cost: orchestrator's subagents Explore claude-sonnet-5-5 1.0M tok $2.00 + no price for claude-mystery-9 (500.0k tok), fwx:planner no price for claude-mystery-9 (500.0k tok)"])
s.eq("runs line", [x for x in lines if x.startswith("cost: runs")], ["cost: runs 20.1-first-aaa-1 1h10m, 20.2-second-bbb-1 unknown"])
s.ok("at most 8 lines", len(lines) <= 8, "got %d" % len(lines))

# r1-F5: with nothing readable the block is the one line, with what was looked for and found
nothing = {"wall": None, "orchestrator": None, "sessions_looked": 1, "readable": False, "total": {"usd": None, "unread": ["orchestrator", "executor"]},
           "workers": {"roles": {"executor": {"looked": 1, "found": 0, "tokens": {}, "usd": None, "unpriced": []}}, "runs": [],
                       "gemini": {"seats": 0, "failed": []}, "fallbacks": [], "passes": {}}}
s.eq("nothing readable: one line", cost.block(nothing),
     ["cost: NOT RUN, NOT ARMED (orchestrator: looked for 1, found 0; executor: looked for 1, found 0)"])
s.eq("a chat not found: the orchestrator line says how many were looked for",
     [x for x in cost.block(dict(c, orchestrator=None, sessions_looked=2, readable=True)) if x.startswith("cost: orchestrator ")],
     ["cost: orchestrator NOT RUN, NOT ARMED (looked for 2, found 0)"])

# DTC-329 gap 2: an orchestrator NOT RUN (a bound session without a transcript) prints no partial subagent line of the sessions that were read
# red: FAIL: no subagents line beside a NOT RUN orchestrator: got ["cost: orchestrator's subagents Explore claude-sonnet-5-5 1.0M tok $2.00 + ..."], want []
part_read = dict(c, orchestrator=dict(got, looked=3, sessions=["sid-main", "sid-main2"], subagents=subs))
s.eq("no subagents line beside a NOT RUN orchestrator", [x for x in cost.block(part_read) if "subagents" in x], [])
s.ok("that orchestrator line is the NOT RUN one", any(x == "cost: orchestrator NOT RUN, NOT ARMED (looked for 3, found 2)" for x in cost.block(part_read)), str(cost.block(part_read)))

s.done()
