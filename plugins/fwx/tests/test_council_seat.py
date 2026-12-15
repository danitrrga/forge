#!/usr/bin/env python3
r"""The council's second seat (12.4 T2): lib/fwx/config.py, lib/fwx/execute/prepare.py, lib/fwx/execute/run.py.

A high or critical parcel owes two model families (core.record). The seat is the role `council`: its worker agent defaults to antigravity and its
model to gemini-4-neon (Gemini 4 Neon), and `fwx wave run` starts it through `orca.start` like any role. When Orca cannot start that agent the seat
becomes the other Claude model of Opus and Sonnet beside the reviewer (core.record's one fallback pair) and the run says why in its state (`fallback`), where the close reads the
text the record carries. Haiku is never a council seat: config refuses it. A reviewer whose model would be the executor's own is moved up to Opus
by prepare.py, so a medium record never fails on "every reviewer is the author's own model".

The fake Orca is tests/fake_orca.py behind a wrapper that refuses `worker-start --agent antigravity` (the control: the plain fake accepts it).

Seen red on the code before it (python3 tests/test_council_seat.py; the role did not exist, so config named it unknown):
  FAIL: defaults: the council seat is antigravity: got 'claude', want 'antigravity'
  FAIL: models.council haiku is refused naming the seat: load accepted it
  FAIL: prepare, defaults: the council model: got None, want 'gemini-4-neon'
  FAIL: prepare, medium seat: executor and reviewer both sonnet -> the reviewer is the other Claude model: got 'sonnet', want 'opus'
  FAIL: run, Orca accepts antigravity: the council seat's agent: got 'claude', want 'antigravity'
  FAIL: run, Orca refuses antigravity: the council falls back to Claude Sonnet beside the Opus reviewer: ...
"""
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
import test_wave_prepare as wp  # noqa: E402
from test_wave_prepare import ok_args, runner  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
from fwx import config  # noqa: E402

for k in [k for k in os.environ if k.startswith("GIT_")]:  # a hook run exports GIT_DIR: not for these toy repos
    del os.environ[k]

s = helpers.Suite()


def load(cwd):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        try:
            return config.load(cwd=cwd)
        except config.ConfigError as e:
            return e


def put(main, data):
    helpers.write(main, ".claude/fwx.json", json.dumps(dict({"schema": 1}, **data)))


def case_config(S):
    main = helpers.toy_repo()
    cfg = load(main)
    S.ok("defaults: a ConfigError would hide the rest", isinstance(cfg, dict), str(cfg))
    if not isinstance(cfg, dict):
        return
    try:
        agent, models = config.agent(cfg, "council"), {config.model(cfg, "council", z) for z in config.SIZES}
    except config.ConfigError as e:
        agent, models = "ConfigError: %s" % str(e)[:80], None
    S.eq("defaults: the council seat is antigravity", agent, "antigravity")
    S.eq("defaults: the council model, at every size", models, {"gemini-4-neon"})
    for label, data in (("haiku on Claude", {"models": {"council": {z: "haiku" for z in config.SIZES}}, "agents": {"council": "claude"}}),
                        ("a Haiku id on agy", {"models": {"council": {z: "claude-haiku-4-5" for z in config.SIZES}}, "agents": {"council": "antigravity"}})):
        put(main, data)
        got = load(main)
        S.ok("models.council %s is refused naming the seat" % label, isinstance(got, config.ConfigError) and "council" in str(got) and "haiku" in str(got).lower(),
             "load accepted it" if not isinstance(got, config.ConfigError) else str(got)[:200])
    put(main, {"models": {"council": {z: "opus" for z in config.SIZES}}, "agents": {"council": "claude"}})
    got = load(main)
    S.ok("control: Claude Opus on Claude is accepted", isinstance(got, dict), str(got)[:200])
    put(main, {"models": {"reviewer": {"normal": "haiku"}}})
    got = load(main)
    S.ok("control: Haiku stays allowed for the roles that are not the council", isinstance(got, dict), str(got)[:200])


def _set_scene_cfg(sc, cfg):
    doc = {"schema": 1, "project": {"checks": ["true"]}}
    doc.update(cfg)
    helpers.write(sc.repo, ".claude/fwx.json", json.dumps(doc))


def case_prepare(R, S):
    sc = wp.Scene()
    a = ok_args(S, "prepare, defaults", sc.prepare(R))
    m = a.get("models") or {}
    S.eq("prepare, defaults: the council model", m.get("council"), "gemini-4-neon")
    S.eq("prepare, defaults: the council's agent", (a.get("agents") or {}).get("council"), "antigravity")
    both = {"models": {r: {z: "sonnet" for z in config.SIZES} for r in ("executor", "reviewer", "security-reviewer")}}
    _set_scene_cfg(sc, both)
    m = ok_args(S, "prepare, medium seat", sc.prepare(R)).get("models") or {}
    S.eq("prepare, medium seat: executor and reviewer both sonnet -> the reviewer is the other Claude model", (m.get("fixer"), m.get("reviewer")), ("sonnet", "opus"))
    S.eq("prepare, medium seat: the security reviewer is not the author's model either", m.get("security_reviewer"), "opus")
    other = {"models": {"executor": {z: "opus" for z in config.SIZES}, "reviewer": {z: "sonnet" for z in config.SIZES}}}
    _set_scene_cfg(sc, other)
    m = ok_args(S, "prepare, control", sc.prepare(R)).get("models") or {}
    S.eq("prepare, control: a reviewer that already differs from the executor is left alone", (m.get("fixer"), m.get("reviewer")), ("opus", "sonnet"))
    same_opus = {"models": {r: {z: "opus" for z in config.SIZES} for r in ("executor", "reviewer")}}
    _set_scene_cfg(sc, same_opus)
    m = ok_args(S, "prepare, opus author", sc.prepare(R)).get("models") or {}
    S.eq("prepare, an Opus author gets a Sonnet reviewer: a record's reviewer is never the author's model (council fix O6)", m.get("reviewer"), "sonnet")
    ok = {"agents": {"reviewer": "antigravity"}, "models": {"reviewer": {z: "gemini-4-neon" for z in config.SIZES}}}
    _set_scene_cfg(sc, ok)
    m = ok_args(S, "prepare, a reviewer on another agent", sc.prepare(R)).get("models") or {}
    S.eq("prepare, control: a reviewer on another agent is left alone", m.get("reviewer"), "gemini-4-neon")
    mixed = {"models": {"executor": {"small": "sonnet", "normal": "opus", "big": "opus"}, "reviewer": {z: "opus" for z in config.SIZES}}}
    sc2 = wp.Scene(config=mixed, size="normal", tasks=[wp.task("T1", 1, ["src/a.py"], size="small"), wp.task("T2", 2, ["src/b.py"], size="big")])
    m = ok_args(S, "prepare, tasks of two sizes", sc2.prepare(R)).get("models") or {}
    S.eq("prepare, tasks of two sizes: the reviewer differs from the executor of each task's own size (opus is T2's, so sonnet is not T1's either: none is free, opus stays)",
         (m.get("executor"), m.get("reviewer")), ({"T1": "sonnet", "T2": "opus"}, "opus"))
    one = {"models": {"executor": {"small": "sonnet", "normal": "sonnet", "big": "opus"}, "reviewer": {z: "sonnet" for z in config.SIZES}}}
    _set_scene_cfg(sc2, one)
    m = ok_args(S, "prepare, a task of another size", sc2.prepare(R)).get("models") or {}
    S.eq("prepare, a task of another size: a Sonnet reviewer beside a Sonnet task (plan size normal) and an Opus task has no free model: the configured one stays", m.get("reviewer"), "sonnet")
    third = {"models": {"executor": {"small": "sonnet", "normal": "haiku", "big": "haiku"}, "reviewer": {z: "sonnet" for z in config.SIZES}}}
    _set_scene_cfg(sc2, third)
    m = ok_args(S, "prepare, a small task is Sonnet", sc2.prepare(R)).get("models") or {}
    S.eq("prepare, a Sonnet task of a small size and a Sonnet reviewer by the plan's size: the reviewer is moved to Opus (O6)", m.get("reviewer"), "opus")


class Closed:
    """The result line of the closing run, as `wr.line_of` matches a part run's: group 1 its run id, 2 its status."""

    def __init__(self, run, status):
        self.run, self.status = run, status

    def group(self, n):
        return {0: "run %s %s" % (self.run, self.status), 1: self.run, 2: self.status}[n]


def close_all(w):
    """A part run reviews nothing: the part runs, then `wave close` runs the seats. (the close's process, the Closed match or None)"""
    import wave_run_world as wr
    wr.line_of(w.run(root=ROOT))
    r = helpers.fwx(w.cwd, "wave", "close", "--phase", w.part, env=w.env())
    ids = [x for x in w.runs() if (w.state(x).get("args") or {}).get("from") == "close"]
    return r, (Closed(ids[-1], w.state(ids[-1])["state"]) if ids else None)


def refusing_orca(w):
    """The world's `orca` as a wrapper that refuses worker-start for the agent antigravity and says so in refused.log; everything else is the fake's."""
    fake = os.path.join(helpers.ROOT, "tests", "fake_orca.py")
    code = ("import json, os, runpy, sys\n"
            "if '--agent' in sys.argv and sys.argv[sys.argv.index('--agent') + 1] == 'antigravity':\n"
            "    open(os.path.join(%r, 'refused.log'), 'a').write(sys.argv[sys.argv.index('--model') + 1] + '\\n')\n"
            "    print(json.dumps({'ok': False, 'error': {'code': 'agent_unavailable', 'message': 'agent antigravity is not installed'}}))\n"
            "    sys.exit(1)\n"
            "sys.argv[0] = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (w.dir, fake, fake))
    helpers.stub(w.bin, "orca", code)


def case_run(S):
    import wave_run_world as wr
    for refuse in (False, True):
        label = "run, Orca %s antigravity" % ("refuses" if refuse else "accepts")
        w = wr.world(tasks=[wp.task("T1", 1, ["hooks/a.py"])], behave={"files": {"T1": {"hooks/a.py": "x\n"}}})
        try:
            if refuse:
                refusing_orca(w)
            r, m = close_all(w)
            S.ok("%s: done" % label, bool(m) and m.group(2) == "done", "exit %d, out %r, err %r" % (r.returncode, r.stdout[-200:], r.stderr[-300:]))
            by = {x["unit"]: x for x in w.starts()}
            S.eq("%s: the seats started" % label, [u for u in by if u != "T1"], ["r1", "r1-review", "r1-sec"])
            council = by.get("r1-review") or {}
            S.eq("%s: the reviewer is Claude Opus (the executor is Sonnet)" % label, ((by.get("r1") or {}).get("agent"), (by.get("r1") or {}).get("model")), ("claude", "opus"))
            if not refuse:
                S.eq("%s: the council seat's agent and model" % label, (council.get("agent"), council.get("model")), ("antigravity", "gemini-4-neon"))
                S.eq("%s: no fallback is recorded" % label, w.state(m.group(1)).get("fallback") if m else "no run", None)
            else:
                refused = open(os.path.join(w.dir, "refused.log")).read() if os.path.exists(os.path.join(w.dir, "refused.log")) else ""
                S.eq("%s: Orca was asked for gemini-4-neon first" % label, refused.split(), ["gemini-4-neon"])
                S.eq("%s: the council falls back to Claude Sonnet beside the Opus reviewer (the pair the record accepts)" % label, (council.get("agent"), council.get("model")), ("claude", "sonnet"))
                fb = (w.state(m.group(1)).get("fallback") or {}) if m else {}
                S.ok("%s: the run records why" % label, "antigravity" in str(fb.get("why")) and fb.get("model") == "sonnet", str(fb))
                S.ok("%s: Haiku is never the stand-in" % label, all("haiku" not in str(x.get("model")) for x in by.values()), str([x.get("model") for x in by.values()]))
                from fwx.execute import close
                head = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
                rec = close.record_of_run(w.cwd, w.state(m.group(1)), head, {"severity": "critical"}) if m else {}
                S.ok("a council that fell back: the record carries `fallback` with the reason", "antigravity" in str(rec.get("fallback")), str(rec.get("fallback")))
                S.ok("a council that fell back: the council's model is the one started", "sonnet" in [r["model"] for r in rec.get("reviewers", [])], str(rec.get("reviewers")))
        finally:
            wr._cleanup_world(w)


def set_models(w, models=None, agents=None):
    p = os.path.join(w.scene.repo, ".claude", "fwx.json")
    cfg = json.load(open(p))
    cfg.setdefault("models", {}).update(models or {})
    cfg.setdefault("agents", {}).update(agents or {})
    json.dump(cfg, open(p, "w"))


def case_seat_record(S):
    """What was started is what the record says (council fix O1, O4, O5). Seen red on 53df866:
      FAIL: a relaunched council seat starts on antigravity again -> got [('antigravity', 'gemini-4-neon'), ('claude', 'opus')]
      FAIL: a Haiku reviewer is raised on a critical parcel -> got 'haiku'
      FAIL: a council configured on Claude: the record carries `fallback` -> got None"""
    import wave_run_world as wr
    sys.path.insert(0, os.path.join(ROOT, "lib"))
    from fwx.execute import close
    crit = [wp.task("T1", 1, ["hooks/a.py"])]
    behave = {"files": {"T1": {"hooks/a.py": "x\n"}}}

    def rec_of(w, run):
        head = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
        return close.record_of_run(w.cwd, w.state(run), head, {"severity": "critical"})
    w = wr.world(tasks=crit, behave=dict(behave, units={"r1-review": ["garbled", "ok"]}))
    try:
        m = close_all(w)[1]
        S.ok("relaunch: the run is done", bool(m) and m.group(2) == "done", "")
        got = [(x["agent"], x["model"]) for x in w.starts() if x["unit"] == "r1-review"]
        S.eq("a relaunched council seat starts on antigravity again", got, [("antigravity", "gemini-4-neon")] * 2)
        rec = rec_of(w, m.group(1)) if m else {"reviewers": []}
        S.eq("relaunch: the record's models are the ones started", sorted(r["model"] for r in rec["reviewers"]), sorted(["opus", "gemini-4-neon", "opus"]))
        S.ok("relaunch: no fallback is claimed", "fallback" not in rec, str(rec.get("fallback")))
    finally:
        wr._cleanup_world(w)
    for label, kw, want in (("critical", dict(tasks=crit, behave=behave), "opus"), ("medium", dict(tasks=[wp.task("T1", 1, ["src/a.py"])]), "haiku")):
        w = wr.world(**kw)
        try:
            set_models(w, {"reviewer": {z: "haiku" for z in config.SIZES}})
            close_all(w)
            by = {x["unit"]: x for x in w.starts()}
            S.eq("a Haiku reviewer is raised on a %s parcel only when it owes a council" % label if label == "critical" else "a Haiku reviewer is left alone on a medium parcel (control)",
                 (by.get("r1") or {}).get("model"), want if label != "critical" else "opus")
        finally:
            wr._cleanup_world(w)
    w = wr.world(tasks=crit, behave=behave)
    try:
        set_models(w, {"council": {z: "sonnet" for z in config.SIZES}}, {"council": "claude"})
        m = close_all(w)[1]
        rec = rec_of(w, m.group(1)) if m else {}
        S.ok("a council configured on Claude: the record carries `fallback` saying so", "council" in str(rec.get("fallback")), str(rec.get("fallback")))
        S.eq("a council configured on Claude: Opus beside Sonnet", sorted(r["model"] for r in rec.get("reviewers", [])), ["opus", "opus", "sonnet"])
    finally:
        wr._cleanup_world(w)


if __name__ == "__main__":
    case_seat_record(s)
    case_config(s)
    case_prepare(helpers.inproc_runner(ROOT), s)
    case_run(s)
    s.done()
