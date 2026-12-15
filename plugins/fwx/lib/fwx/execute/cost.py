"""What a Claude Code transcript cost: tokens per model id, and the API list-price $ where the model has a price.

Read-only. `read_transcript(path)` gives `{model id: {input, output, cache_read, write_5m, write_1h}}` from the usage of each assistant message,
each message counted once at its last line (Claude Code writes one message on a line per content block, and a streamed one grows).
`price(model, tokens)` is the $ or None: a model whose name holds no family of PRICE has no price, never $0 and never another model's rate.
`figure(tokens)` is the one-line form: tokens beside the $, `no price for <model>` with its tokens for a model without one. `projects_dir()` follows CLAUDE_CONFIG_DIR and `folder_key(path)` is the folder Claude Code keeps a working
directory's transcripts in.

PRICE is $ per million tokens (input, output, cache read) of the API list price, from the claude-api skill's table cached in November 2026; a
5-minute cache write is 1.25x input and a 1-hour one 2x. A transcript without the 5m/1h split counts all its writes as 5-minute ones.

`workers_cost(runs_dir, part_dir, projects)` reads the runs of a phase (a run whose part is the folder or sits inside it) and attributes each worker the run
state holds to a role: its tokens from the transcripts in the folder of its own worktree, each worktree counted once, so a relaunched or fallen-back seat is
billed from its own folder and never twice. A Claude worker whose folder or transcript is missing makes its whole role `NOT RUN, NOT ARMED (looked for N, found M)`,
never $0; a worker of another agent is a Gemini seat, counted and never priced. Roles come from the unit: `fix*` and `resolve*` fixer, `*-verifier` verifier, `rN-council` council
and `rN-review` council fallback (a Claude seat of the second review seat), `rN-recheck` recheck, `rN-sec` security, `rN` reviewer, `T*` executor.

`orchestrator_cost(sessions, phase_rel, audit, projects, env_sid=None)` reads the chat of the phase: its session is a file of the sessions folder bound to the phase
(`phase_rel`, the folder relative to the checkout) or CLAUDE_CODE_SESSION_ID (`env_sid`), its transcript is `<sid>.jsonl` in any project folder. Only the main-chat
calls from the first row of the phase's audit file count, a wake's reads included; its subagents are summed by agent type (their meta file) and model. A cache rewrite is
a call more than 5 minutes after the previous one that wrote at least half of its context; they are one line (count, tokens written, $). None when no session
or no first row is found. Only numbers, models, agent types and session ids are kept, never text.

Imports only the standard library and `fwx.state` (which names the audit file).
"""
import glob
import datetime
import json
import os
import re
import time

from fwx import state

PRICE = {"opus": (4.0, 20.0, 0.20), "sonnet": (2.0, 10.0, 0.10), "haiku": (0.10, 0.50, 0.01), "fable": (8.0, 40.0, 0.20)}
WRITE_5M, WRITE_1H = 1.25, 2.0
FIELDS = ("input", "output", "cache_read", "write_5m", "write_1h")
ROLES = ("executor", "fixer", "reviewer", "security", "verifier", "council fallback", "recheck")
NOT_ARMED = "NOT RUN, NOT ARMED"
SYNTHETIC = "<synthetic>"  # Claude Code's local placeholder row: no API call, every count 0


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
            if not isinstance(m, dict) or not isinstance(m.get("usage"), dict) or not isinstance(m.get("model"), str) or m["model"] == SYNTHETIC:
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


def human(n):
    return "%.1fM" % (n / 1e6) if n >= 999_950 else "%.1fk" % (n / 1e3) if n >= 1e3 else str(n)


def figure(tokens):
    """`{model: tokens}` as `<model> <n> tok $x` for each model with a price, then `no price for <model> (<n> tok)` for each without; `no tokens` for none."""
    got = {m: price(m, t) for m, t in tokens.items()}
    parts = ["%s %s tok $%.2f" % (m, human(sum(tokens[m].values())), got[m]) for m in sorted(tokens) if got[m] is not None]
    parts += ["no price for %s (%s tok)" % (m, human(sum(tokens[m].values()))) for m in sorted(tokens) if got[m] is None]
    return " + ".join(parts) or "no tokens"


def _role(unit):
    if unit.startswith(("fix", "resolve")):  # a conflict resolver runs on the fixer's model
        return "fixer"
    if unit.endswith("-verifier"):
        return "verifier"
    if unit.endswith(("-review", "-council")):
        return "council fallback"
    if unit.endswith("-recheck"):
        return "recheck"
    if unit.endswith("-sec"):
        return "security"
    if re.fullmatch(r"r\d+", unit):
        return "reviewer"
    return "executor" if re.fullmatch(r"T\d+.*", unit) else None


def _one_line(text):
    return " ".join(str(text or "").splitlines()[:1]).strip()[:160]


def _plan_path(path):
    """A part's path from its last `.fwx` folder on, `/` separated, so the phase's runs are found from the main checkout once their worktree is gone;
    a path with no `.fwx` is its own normalized self."""
    parts = os.path.normcase(os.path.normpath(path or "")).replace("\\", "/").split("/")
    return "/".join(parts[len(parts) - parts[::-1].index(".fwx"):]) if ".fwx" in parts else "/".join(parts)


def _states(runs_dir, part_dir):
    """The states of the runs whose part is `part_dir` or inside it (compared by `_plan_path`), oldest first."""
    part = _plan_path(part_dir)
    found = []
    for name in sorted(os.listdir(runs_dir)) if os.path.isdir(runs_dir) else []:
        try:
            with open(os.path.join(runs_dir, name, "state.json"), encoding="utf-8") as f:
                st = json.load(f)
        except (OSError, ValueError):
            continue
        there = _plan_path(st.get("part_dir")) if isinstance(st, dict) else ""
        if there == part or there.startswith(part + "/"):
            found.append((name, st))
    found.sort(key=lambda x: (x[1].get("started") or 0, x[0]))
    return found


def _wall(runs_dir, name, st):
    """From the run's start to its newest numbered step but the cleanup, which the phase's close writes long after the run ended."""
    ends = [os.path.getmtime(p) for p in glob.glob(os.path.join(runs_dir, name, "*.json"))
            if re.match(r"\d+-", os.path.basename(p)) and not re.match(r"\d+-cleanup\.json", os.path.basename(p))]
    return round(max(ends) - st["started"], 1) if ends and isinstance(st.get("started"), (int, float)) else None


def _folder_tokens(projects, worktree):
    """Tokens per model of every transcript in the worktree's folder, or None when the folder holds none."""
    files = glob.glob(os.path.join(projects, folder_key(worktree), "**", "*.jsonl"), recursive=True)
    out, read = {}, 0
    for f in files:
        got = read_transcript(f)
        if got is None:
            continue
        read += 1
        _add(out, got)
    return out if read else None


def workers_cost(runs_dir, part_dir, projects=None):
    """`{runs: [{run, wall}], roles: {role: {looked, found, tokens, usd, unpriced}}, gemini: {seats, failed: [{unit, why}]}, fallbacks: [{run, why}],
    passes: {rN: seats}}`; `usd` is None where a role has no price at all or could not be read."""
    projects = projects or projects_dir()
    out = {"runs": [], "roles": {}, "gemini": {"seats": 0, "failed": []}, "fallbacks": [], "passes": {}}
    seen = set()  # a worktree is billed once
    seats = {}
    for name, st in _states(runs_dir, part_dir):
        out["runs"].append({"run": name, "wall": _wall(runs_dir, name, st)})
        fb = st.get("fallback")
        if isinstance(fb, dict):
            out["fallbacks"].append({"run": name, "why": _one_line(fb.get("why"))})
        for w in (st.get("workers") or {}).values():
            if not isinstance(w, dict) or not w.get("agent") or not isinstance(w.get("unit"), str):
                continue
            unit, role = w["unit"], _role(w["unit"])
            if w["agent"] != "claude":
                out["gemini"]["seats"] += 1
                if w.get("state") in ("failed", "stopped"):  # a seat out of quota is stopped, then the run falls back
                    # a stopped seat's last line is what it was saying when cut off; the run's fallback says why it stopped
                    why = fb.get("why") if w.get("state") == "stopped" and isinstance(fb, dict) and fb.get("why") else None
                    why = why or _one_line(w.get("line")) or (fb.get("why") if isinstance(fb, dict) else "")
                    out["gemini"]["failed"].append({"unit": unit, "why": _one_line(why)})
            if role in ("reviewer", "council fallback", "security"):  # the panel of a pass; a recheck is one fresh seat beside it
                m = re.match(r"r(\d+)", unit)
                if m:
                    seats.setdefault("r" + m.group(1), set()).add((name, unit))
            if w["agent"] != "claude" or role is None or not w.get("worktree") or w["worktree"] in seen:
                continue
            seen.add(w["worktree"])
            r = out["roles"].setdefault(role, {"looked": 0, "found": 0, "tokens": {}, "usd": None, "unpriced": []})
            r["looked"] += 1
            tokens = _folder_tokens(projects, w["worktree"])
            if tokens is None:
                continue
            r["found"] += 1
            _add(r["tokens"], tokens)
    for r in out["roles"].values():
        priced = [price(m, t) for m, t in r["tokens"].items()]
        r["unpriced"] = sorted(m for m, p in zip(r["tokens"], priced) if p is None)
        r["usd"] = sum(p for p in priced if p is not None) if any(p is not None for p in priced) else None
    out["passes"] = {k: len(v) for k, v in sorted(seats.items(), key=lambda x: int(x[0][1:]))}
    return out


def _count(items, fixed):
    """`items` is `{(run, id): {route, severity, file}}`, `fixed` a set of such keys."""
    got = dict(found=len(items), fix=0, fixed=0, consider=0, dismissed=0)
    for k, it in items.items():
        if it["route"] in ("fix", "consider", "dismissed"):
            got[it["route"]] += 1
        got["fixed"] += it["route"] == "fix" and k in fixed
    return got


def _steps(runs_dir, name, kind):
    """The parsed `N-<kind>.json` steps of a run, in step order."""
    paths = [p for p in glob.glob(os.path.join(runs_dir, name, "*-%s.json" % kind)) if os.path.basename(p).split("-")[0].isdigit()]
    for p in sorted(paths, key=lambda p: int(os.path.basename(p).split("-")[0])):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and isinstance(d.get("result"), dict):
            yield d


def findings_cost(runs_dir, part_dir):
    """`{runs, total, part, close, by_severity: {severity: counts}, close_fix_files}` of the phase's runs, counts being `{found, fix, fixed, consider, dismissed}`: a finding
    once per run and id (its last `findings` step gives its route and verified severity), `fixed` when an `integrate` step of its run that merged a fix for it succeeded.
    A close run has `args.from == "close"` (falling back to `-close-<sha>-<n>` only for older states without `args.from`); `close_fix_files` are the files of the findings its fixes fixed."""
    items, fixed, close_keys = {}, set(), set()
    runs = _states(runs_dir, part_dir)
    for name, st in runs:
        for d in _steps(runs_dir, name, "findings"):
            r = d["result"]
            for it in r.get("items") or []:
                if isinstance(it, dict) and isinstance(it.get("id"), str):
                    items.setdefault((name, it["id"]), {"route": "note"}).update(severity=it.get("severity") or "unknown", file=it.get("file"))
            for i, route in (r.get("routes") or {}).items():
                if (name, i) in items:
                    items[(name, i)]["route"] = route
            for group in ("fix", "consider"):
                for it in r.get(group) or []:
                    if isinstance(it, dict) and (name, it.get("id")) in items and it.get("severity") in ("low", "medium", "high"):
                        items[(name, it["id"])]["severity"] = it["severity"]
        carried = set()
        for d in _steps(runs_dir, name, "*"):
            if d.get("step") == "review":
                carried.clear()
            elif d.get("step") == "integrate":
                r = d["result"]
                ids = set((d.get("args") or {}).get("findings") or [])
                bad = (r.get("findings_check") or {}).get("ok") is False or bool(r.get("locked"))
                if r.get("ok") is True:
                    fixed |= {(name, i) for i in (ids | carried)}
                    carried.clear()
                elif ids and not bad:
                    carried |= ids
        args = st.get("args") if isinstance(st.get("args"), dict) else {}
        is_close = (args.get("from") == "close") if "from" in args else bool(re.search(r"-close-[^-]+-\d+$", name))
        if is_close:
            close_keys |= {k for k in items if k[0] == name}
    close = {k: v for k, v in items.items() if k in close_keys}
    return {"runs": len(runs), "total": _count(items, fixed), "part": _count({k: v for k, v in items.items() if k not in close_keys}, fixed),
            "close": _count(close, fixed),
            "by_severity": {s: _count({k: v for k, v in items.items() if v["severity"] == s}, fixed) for s in sorted({v["severity"] for v in items.values()})},
            "close_fix_files": sorted({v["file"] for k, v in close.items() if v["route"] == "fix" and k in fixed and v["file"]})}


def role_text(r):
    """The figure of a role (see `figure`), or NOT RUN, NOT ARMED with what was looked for."""
    if r["found"] < r["looked"]:
        return "%s (looked for %d, found %d)" % (NOT_ARMED, r["looked"], r["found"])
    return figure(r["tokens"])


GAP = 300
SESSION_FILE = re.compile(r"[A-Za-z0-9._-]+\.json")


def _when(text):
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _calls(path, since, main_only, until=None):
    """`[(time, model, tokens)]` of the calls at or after `since` (and at or before `until`, when given), a message once at its last line, oldest first; None when unreadable."""
    try:
        f = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return None
    seen = {}
    with f:
        for n, line in enumerate(f):
            try:
                d = json.loads(line)
                m = d.get("message")
            except (ValueError, AttributeError):
                continue
            if not isinstance(m, dict) or not isinstance(m.get("usage"), dict) or not isinstance(m.get("model"), str) or m["model"] == SYNTHETIC:
                continue
            if main_only and d.get("isSidechain"):
                continue
            at = _when(d.get("timestamp"))
            if at is not None and at >= since and (until is None or at <= until):
                seen[m.get("id") or "line%d" % n] = (at, m["model"], _tokens(m["usage"]))
    return sorted(seen.values(), key=lambda c: c[0])


def _sum(calls):
    out = {}
    for _, model, t in calls:
        _add(out, {model: t})
    return out


def _usd(tokens):
    priced = [price(m, t) for m, t in tokens.items()]
    return sum(p for p in priced if p is not None) if any(p is not None for p in priced) else None


def _first_row(audit):
    try:
        with open(audit, encoding="utf-8") as f:
            rows = [r.split("\t")[0] for r in f.read().splitlines()[1:] if r.strip()]
    except OSError:
        return None
    return _when(rows[0]) if rows else None


def _closed_at(audit):
    """When the phase's last stage row names a closed stage (`closed`, `cancelled`), else None."""
    try:
        with open(audit, encoding="utf-8") as f:
            rows = [r.split("\t") for r in f.read().splitlines()[1:] if r.strip()]
    except OSError:
        return None
    stages = [r for r in rows if len(r) > 3 and r[1] == "stage"]
    return _when(stages[-1][0]) if stages and stages[-1][3].split(" ", 1)[0] in state.CLOSED_STAGES else None


def _sessions(sessions, phase_rel, env_sid):
    want = os.path.normpath(phase_rel).replace(os.sep, "/")
    found, elsewhere = [], set()
    for name in sorted(os.listdir(sessions)) if os.path.isdir(sessions) else []:
        if not SESSION_FILE.fullmatch(name) or name.endswith(".budget.json"):
            continue
        try:
            with open(os.path.join(sessions, name), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        there = data.get("phase_dir") if isinstance(data, dict) else None
        if not isinstance(there, str):
            continue
        if os.path.normpath(there).replace(os.sep, "/") == want:
            found.append(name[:-5])
        else:
            elsewhere.add(name[:-5])
    return found or ([env_sid] if env_sid and env_sid not in elsewhere else [])


def _add(into, tokens):
    for model, t in tokens.items():
        total = into.setdefault(model, dict.fromkeys(FIELDS, 0))
        for k in FIELDS:
            total[k] += t[k]


def _session(sid, start, projects, until=None):
    """`(calls, rewrites, subagents)` of one session's transcript from `start` to `until` (None: no end), or None when it has none."""
    files = glob.glob(os.path.join(glob.escape(projects), "*", glob.escape(sid) + ".jsonl"))
    calls = _calls(files[0], start, True, until) if files else None
    if calls is None:
        return None
    rewrites = {"count": 0, "tokens": 0, "usd": 0.0, "unpriced": []}
    for (before, _, _), (at, model, t) in zip(calls, calls[1:]):
        written = t["write_5m"] + t["write_1h"]
        if at - before > GAP and written > 0 and written * 2 >= written + t["input"] + t["cache_read"]:
            rewrites["count"] += 1
            rewrites["tokens"] += written
            cost = price(model, dict(dict.fromkeys(FIELDS, 0), write_5m=t["write_5m"], write_1h=t["write_1h"]))
            if cost is None:
                rewrites["unpriced"] = sorted(set(rewrites["unpriced"]) | {model})
            else:
                rewrites["usd"] += cost
    subs = {}
    for meta in glob.glob(os.path.join(glob.escape(os.path.dirname(files[0])), glob.escape(sid), "subagents", "*.meta.json")):
        try:
            with open(meta, encoding="utf-8") as f:
                kind = json.load(f).get("agentType")
        except (OSError, ValueError, AttributeError):
            continue
        got = _calls(meta[:-len(".meta.json")] + ".jsonl", start, False, until)
        if got and isinstance(kind, str):
            _add(subs.setdefault(kind, {}), _sum(got))
    return calls, rewrites, subs


def orchestrator_cost(sessions, phase_rel, audit, projects=None, env_sid=None):
    """`{session, sessions, looked, calls, tokens, usd, unpriced, rewrites: {count, tokens, usd, unpriced}, subagents: {type: {tokens, usd}}}` summed over every session of the phase
    that has a transcript (`session` is the first), or None."""
    projects = projects or projects_dir()
    start = _first_row(audit)
    if start is None:
        return None
    found, tokens, subs = [], {}, {}
    n = 0
    rewrites = {"count": 0, "tokens": 0, "usd": 0.0, "unpriced": []}
    bound = _sessions(sessions, phase_rel, env_sid)
    for sid in bound:
        got = _session(sid, start, projects, _closed_at(audit))
        if got is None:
            continue
        calls, rw, sub = got
        found.append(sid)
        n += len(calls)
        _add(tokens, _sum(calls))
        for k in ("count", "tokens", "usd"):
            rewrites[k] += rw[k]
        rewrites["unpriced"] = sorted(set(rewrites["unpriced"]) | set(rw["unpriced"]))
        for kind, tk in sub.items():
            _add(subs.setdefault(kind, {}), tk)
    if not found:
        return None
    return {"session": found[0], "sessions": found, "looked": len(bound), "calls": n, "tokens": tokens, "usd": _usd(tokens),
            "unpriced": sorted(m for m, t in tokens.items() if price(m, t) is None), "rewrites": rewrites,
            "subagents": {k: {"tokens": v, "usd": _usd(v)} for k, v in sorted(subs.items())}}


def orchestrator_text(o, looked=0):
    """The chat's figure like a role's, then the rewrites; NOT RUN, NOT ARMED with how many sessions were looked for when none was found."""
    if o is None or o["looked"] > len(o["sessions"]):
        return "%s (looked for %d, found %d)" % (NOT_ARMED, o["looked"] if o else looked, len(o["sessions"]) if o else 0)
    text = figure(o["tokens"])
    r = o["rewrites"]
    priced = ["$%.2f" % r["usd"]] if r["usd"] or not r["unpriced"] else []
    cost = " + ".join(priced + ["no price for " + m for m in r["unpriced"]])
    return "%s, %d calls; cache rewrites after a gap: %d, %s tokens written, %s" % (text, o["calls"], r["count"], "{:,}".format(r["tokens"]), cost)


def _usds(*figures):
    got = [x for x in figures if x is not None]
    return sum(got) if got else None


def phase_cost(runs_dir, sessions, phase, phase_rel, projects=None, env_sid=None, now=None):
    """`{wall, orchestrator, sessions_looked, workers, total, readable, findings}` of a phase folder: workers_cost, orchestrator_cost and findings_cost together. `total` is `{usd, unread}`: the $ of
    what could be priced and what could not be read (`orchestrator`, a role); `readable` is whether any Claude token was read at all."""
    audit = str(state.phase_paths(phase)["audit"])
    workers = workers_cost(runs_dir, phase, projects)
    orch = orchestrator_cost(sessions, phase_rel, audit, projects, env_sid)
    start = _first_row(audit)
    end = _closed_at(audit)
    wall = round((end if end is not None else now if now is not None else time.time()) - start, 1) if start is not None else None
    whole = bool(orch) and orch["looked"] == len(orch["sessions"])
    unread = [] if whole else ["orchestrator"]
    unread += [k for k, r in workers["roles"].items() if r["found"] < r["looked"]]
    usd = _usds(*(r["usd"] for r in workers["roles"].values() if r["found"] == r["looked"]))
    if whole:
        usd = _usds(usd, orch["usd"], *(s["usd"] for s in orch["subagents"].values()))
    read = bool(orch) or any(r["found"] for r in workers["roles"].values())
    return {"wall": wall, "orchestrator": orch, "sessions_looked": len(_sessions(sessions, phase_rel, env_sid)), "workers": workers,
            "total": {"usd": usd, "unread": unread}, "readable": read, "findings": findings_cost(runs_dir, phase)}


def _hm(sec):
    if sec is None:
        return "unknown"
    m = int(sec // 60)
    return "%dh%02dm" % (m // 60, m % 60)


def _span(sec):
    return "wall " + _hm(sec)


def block(c):
    """The printed lines of a phase cost, at most 8 (with nothing readable, the one NOT RUN, NOT ARMED line): total, orchestrator, its subagents, the wall of each run, the workers by role, the Gemini seats, the council fallbacks."""
    w, orch, tot = c["workers"], c["orchestrator"], c["total"]
    if not c["readable"]:
        return ["cost: %s (%s)" % (NOT_ARMED, "; ".join(["orchestrator: looked for %d, found 0" % c["sessions_looked"]] +
                                                       ["%s: looked for %d, found %d" % (k, r["looked"], r["found"]) for k, r in w["roles"].items()]))]
    total = "$%.2f" % tot["usd"] if tot["usd"] is not None else "no price"
    tail = "; not read: %s" % ", ".join(tot["unread"]) if tot["unread"] else ""
    lines = ["cost: total %s (Claude API list price, tokens as the transcripts say), %s%s" % (total, _span(c["wall"]), tail),
             "cost: orchestrator %s" % orchestrator_text(orch, c["sessions_looked"])]
    if orch and orch["subagents"] and orch["looked"] == len(orch["sessions"]):  # a NOT RUN orchestrator shows no partial figure
        lines.append("cost: orchestrator's subagents " + ", ".join("%s %s" % (k, figure(v["tokens"])) for k, v in orch["subagents"].items()))
    if w["runs"]:
        lines.append("cost: runs " + ", ".join("%s %s" % (r["run"], _hm(r["wall"])) for r in w["runs"]))
    roles = [(k, w["roles"][k]) for k in ROLES if k in w["roles"]]
    lines.append("cost: workers " + (", ".join("%s %s" % (k, role_text(r)) for k, r in roles) if roles else "none run"))
    g = w["gemini"]
    seats = ", ".join("%s: %d" % kv for kv in w["passes"].items())
    lines.append("cost: gemini %d seats (not priced: no token data)%s; %d ended failed%s" % (
        g["seats"], " [" + seats + " review seats per pass]" if seats else "", len(g["failed"]),
        ": " + "; ".join(" ".join(x for x in (f["unit"], f["why"]) if x) for f in g["failed"]) if g["failed"] else ""))
    fb = w["fallbacks"]
    lines.append("cost: council fallbacks %d%s" % (len(fb), ": " + "; ".join("%s %s" % (f["run"], f["why"]) for f in fb) if fb else ""))
    return lines
