#!/usr/bin/env python3
r"""lib/fwx/execute/cost.py (17 T1): one Claude Code transcript read into tokens per model id, priced from a dated table.

A fixture transcript holds a 5-minute and a 1-hour cache write, one Opus message repeated on three lines (Claude Code writes a message once per
content block), an Opus and a Sonnet call, a call of a model the table does not know and a line that is not JSON. It must give the exact tokens
per model id and the exact $ (1-hour writes at 2x input, 5-minute at 1.25x, a message once); the unknown model shows its tokens and
`no price for <id>`, never a $ and never $0. The projects folder follows CLAUDE_CONFIG_DIR; a worktree path gives Claude Code's folder key.

Seen red on the negative controls, each a variant of cost.py (module constants patched for the run, see `variants`):
  every cache write at 1.25x (heal 09's tok.py):  FAIL: fixture $: got {'claude-opus-5-5': 16.2, 'claude-sonnet-5-5': 11.5}, want {'claude-opus-5-5': 19.2, 'claude-sonnet-5-5': 13.0}
  every line counted:                             FAIL: output tokens: got 300000, want 100000
  an unknown model priced as Sonnet:              FAIL: unknown model: got '$6.75', want 'no price for claude-mystery-9'
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib"))
from fwx.execute import cost  # noqa: E402

s = helpers.Suite()
M = 1_000_000


def msg(mid, model, inp, out, cr, w5, w1):
    return json.dumps({"type": "assistant", "message": {"id": mid, "model": model, "role": "assistant", "usage": {
        "input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr, "cache_creation_input_tokens": w5 + w1,
        "cache_creation": {"ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": w1}}}})


opus = msg("msg_a", "claude-opus-5-5", 1 * M, 100_000, 1 * M, 1 * M, 1 * M)
lines = [
    json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}),
    opus, opus, opus,                                             # one message on three lines
    "this line is not JSON {",
    msg("msg_b", "claude-sonnet-5-5", 2 * M, 500_000, 0, 0, 1 * M),
    msg("msg_c", "claude-mystery-9", 3 * M, 50_000, 0, 100_000, 0),
    "",
]
tmp = helpers.mkdtemp("fwx-cost-")
tr = os.path.join(tmp, "t.jsonl")
with open(tr, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

got = cost.read_transcript(tr)
s.eq("models", sorted(got), ["claude-mystery-9", "claude-opus-5-5", "claude-sonnet-5-5"])
o = got.get("claude-opus-5-5", {})
s.eq("output tokens", o.get("output"), 100_000)
s.eq("opus tokens", (o.get("input"), o.get("cache_read"), o.get("write_5m"), o.get("write_1h")), (1 * M, 1 * M, 1 * M, 1 * M))
sn = got.get("claude-sonnet-5-5", {})
s.eq("sonnet tokens", (sn.get("input"), sn.get("output"), sn.get("write_5m"), sn.get("write_1h")), (2 * M, 500_000, 0, 1 * M))
u = got.get("claude-mystery-9", {})
s.eq("unknown tokens", (u.get("input"), u.get("output"), u.get("write_5m")), (3 * M, 50_000, 100_000))

# opus: in 4 + out 2.0 + read 0.2 + 5m 5.0 + 1h 8.0; sonnet: in 4 + out 5 + 1h 4
s.eq("fixture $", {m: round(cost.price(m, got[m]), 4) for m in ("claude-opus-5-5", "claude-sonnet-5-5")},
     {"claude-opus-5-5": 19.2, "claude-sonnet-5-5": 13.0})
s.eq("unknown model: price", cost.price("claude-mystery-9", u), None)
# r1-F4: the one-line form shows tokens beside the $, and an unknown model's tokens beside `no price for` (never a $)
text = cost.figure({"claude-mystery-9": u})
s.eq("unknown model", text, "no price for claude-mystery-9 (3.1M tok)")
s.ok("unknown model: no $", "$" not in text, text)
s.eq("opus line", cost.figure({"claude-opus-5-5": o}), "claude-opus-5-5 4.1M tok $19.20")
s.eq("each model by name: the priced ones, then the unpriced", cost.figure({"claude-opus-5-5": o, "claude-mystery-9": u, "claude-sonnet-5-5": sn}),
     "claude-opus-5-5 4.1M tok $19.20 + claude-sonnet-5-5 3.5M tok $13.00 + no price for claude-mystery-9 (3.1M tok)")  # o-r2-F1.x red: got '7.6M tok $32.20 + ...'
s.eq("no tokens", cost.figure({}), "no tokens")
s.eq("human", [cost.human(n) for n in (999, 1000, 790_604, 999_949, 999_950, 999_999, 1_000_000)],
     ["999", "1.0k", "790.6k", "999.9k", "1.0M", "1.0M", "1.0M"])  # o-r2-F2 red: got '1000.0k' for 999_950 and 999_999

# no transcript line of a model, no usage: nothing priced as zero
s.eq("empty file", cost.read_transcript(os.path.join(tmp, "missing.jsonl")), None)
empty = os.path.join(tmp, "e.jsonl")
open(empty, "w").write("not json\n")
s.eq("no usage at all", cost.read_transcript(empty), {})

# the same message id with a growing usage (streaming) counts once, at its last line
grow = os.path.join(tmp, "g.jsonl")
open(grow, "w").write("\n".join([msg("m1", "claude-opus-5-5", 1, 10, 0, 0, 0), msg("m1", "claude-opus-5-5", 1, 90, 0, 0, 0)]) + "\n")
s.eq("repeated message: last line", cost.read_transcript(grow)["claude-opus-5-5"]["output"], 90)

# a transcript without the cache_creation split: all of it is a 5-minute write
old = os.path.join(tmp, "o.jsonl")
open(old, "w").write(json.dumps({"message": {"id": "x", "model": "claude-haiku-5-5", "usage": {
    "input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 7}}}) + "\n")
s.eq("no split: 5m", cost.read_transcript(old)["claude-haiku-5-5"]["write_5m"], 7)

# the projects folder and the folder key
env = dict(os.environ)
try:
    os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(tmp, "cfg")
    s.eq("CLAUDE_CONFIG_DIR", cost.projects_dir(), os.path.join(tmp, "cfg", "projects"))
    del os.environ["CLAUDE_CONFIG_DIR"]
    s.eq("default projects", cost.projects_dir(), os.path.join(os.path.expanduser("~"), ".claude", "projects"))
finally:
    os.environ.clear()
    os.environ.update(env)
s.eq("key, posix worktree", cost.folder_key("/srv/work/p/17-T1"), "-srv-work-p-17-T1")
s.eq("key, windows worktree", cost.folder_key("D:\\work\\p\\17-T1"), "D--work-p-17-T1")
s.eq("key, dots and underscores", cost.folder_key("/a/b.c/d_e"), "-a-b-c-d-e")

s.done()
