"""What a Claude Code transcript cost: tokens per model id, and the API list-price $ where the model has a price.

Read-only. `read_transcript(path)` gives `{model id: {input, output, cache_read, write_5m, write_1h}}` from the usage of each assistant message,
each message counted once at its last line (Claude Code writes one message on a line per content block, and a streamed one grows).
`price(model, tokens)` is the $ or None: a model whose name holds no family of PRICE has no price, never $0 and never another model's rate.
`describe` is the one-line form. `projects_dir()` follows CLAUDE_CONFIG_DIR and `folder_key(path)` is the folder Claude Code keeps a working
directory's transcripts in.

PRICE is $ per million tokens (input, output, cache read) of the API list price, from the claude-api skill's table cached in November 2026; a
5-minute cache write is 1.25x input and a 1-hour one 2x. A transcript without the 5m/1h split counts all its writes as 5-minute ones.

Imports only the standard library.
"""
import json
import os
import re

PRICE = {"opus": (4.0, 20.0, 0.20), "sonnet": (2.0, 10.0, 0.10), "haiku": (0.10, 0.50, 0.01), "fable": (8.0, 40.0, 0.20)}
WRITE_5M, WRITE_1H = 1.25, 2.0
FIELDS = ("input", "output", "cache_read", "write_5m", "write_1h")


def projects_dir():
    return os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "projects")


def folder_key(path):
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def _tokens(usage):
    made = usage.get("cache_creation") or {}
    w5, w1 = made.get("ephemeral_5m_input_tokens"), made.get("ephemeral_1h_input_tokens")
    if w5 is None and w1 is None:
        w5, w1 = usage.get("cache_creation_input_tokens"), 0
    n = lambda v: v if isinstance(v, int) else 0  # noqa: E731
    return {"input": n(usage.get("input_tokens")), "output": n(usage.get("output_tokens")), "cache_read": n(usage.get("cache_read_input_tokens")),
            "write_5m": n(w5), "write_1h": n(w1)}


def read_transcript(path):
    """None when the file cannot be read; {} when it holds no usage."""
    try:
        f = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return None
    seen = {}  # message id (or the line number of one without) -> (model, tokens): the last line wins
    with f:
        for n, line in enumerate(f):
            try:
                m = json.loads(line).get("message")
            except (ValueError, AttributeError):
                continue
            if not isinstance(m, dict) or not isinstance(m.get("usage"), dict) or not isinstance(m.get("model"), str):
                continue
            seen[m.get("id") or "line%d" % n] = (m["model"], _tokens(m["usage"]))
    out = {}
    for model, t in seen.values():
        total = out.setdefault(model, dict.fromkeys(FIELDS, 0))
        for k in FIELDS:
            total[k] += t[k]
    return out


def price(model, t):
    family = next((k for k in PRICE if k in model.lower()), None)
    if family is None:
        return None
    pin, pout, pread = PRICE[family]
    return (t["input"] * pin + t["output"] * pout + t["cache_read"] * pread + t["write_5m"] * pin * WRITE_5M + t["write_1h"] * pin * WRITE_1H) / 1e6


def describe(model, t):
    p = price(model, t)
    tail = "no price for %s" % model if p is None else "$%.2f" % p
    return "%s: in %s, out %s, cache read %s, write 5m %s, write 1h %s | %s" % (
        model, *("{:,}".format(t[k]) for k in FIELDS), tail)
