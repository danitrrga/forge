#!/usr/bin/env python3
"""T4 of .apex/durable/portable-design.md: plasma/hooks.py reads config/plasma.json. An integration that is off
drops plasma's own entries from the user-scope files (by exact command, never by marker), `user_hooks`
rows come from the file and follow the code's rows, `user_settings` come from the file, and the codex
writer says NOT RUN, NOT ARMED.

Everything runs against a toy plasma.json (lib.SETTINGS) and a toy HOME; nothing real is written.

Seen failing on 947b2e4 (hooks.py with every row in code; the file run in a copy of that tree), 17 of
20 checks red, the other 3 are controls that pass there:
  off integrations: the exact commands go -- the hindsight entries were all still in
    UserPromptSubmit, and the gsd ones in Stop and PostToolUse
  off integrations: a foreign `coding-agents` entry stays -- it was gone (the old reconcile drops every
    entry carrying the marker that is not the row's exact command)
  off integrations: no row of an off integration is written -- USER_HOOKS still holds the markers
    ['coding-agents', 'gsd-prompt-guard.js', ...]
  integrations on: ROW_INTEGRATION names the owner of each gated marker -- ROW_INTEGRATION = None
  user_hooks: the row is appended after the code's rows -- the last row was the codex Stop row of
    `coding-agents`; written for the agents it names only, and "on": false, were red the same way
  no user_hooks: the code holds none of the rows that moved out -- rows
    ['<moved row>.py', ...]
  this machine's plasma.json: 15 rows, the two after the code's (the Hindsight rows are written per project)
  user_settings: model and env come from the file -- wrote model 'sonnet' advisorModel 'opus' env
    {'MEM_NO_AUTO_ADOPT': '1', ...}, want haiku, no advisorModel and {'TOY_FLAG': '1'}
  codex off: the writer says NOT RUN, NOT ARMED -- the line was "~/.codex/hooks.json -> appended
    UserPromptSubmit <moved row>.py; ..." and the file was written
Negative controls on the finished code, each put back from a copy of the file (the checks that went red):
  off rows matched by marker, not exact command -- the foreign `coding-agents` entry stays (1)
  integration gate ignored (every row live) -- 5: exact commands go, foreign stays, no row written, codex
    rows go, ...rows are in the table
  codex gate removed -- codex off: the writer says NOT RUN (1)
  user_settings hard-coded again -- user_settings: model and env come from the file (1)
  user_hooks put before the code's rows -- "on": false and the 17-rows check (2)
Stranger's table (section 10), seen failing on 8c4a9c3 before the gates, 11 of 30 red (the full-config check is the control and passed):
  stranger: none of the three rows is written -- USER_HOOKS holds ['gsd-prompt-guard.js',
    'gsd-read-injection-scanner.js', 'gsd_output_discipline.py', 'memory_doctor.py', 'omarchy_notify.py',
    'ref_corpus_router.py']
  stranger: GSD's own entries stay -- PreToolUse [('node <plasma>/hooks/gsd-prompt-guard.js', 'Write|Edit', 10)]: replaced
  stranger: plasma's own old copy goes by its exact command, GSD's entry stays -- GSD's entry gone
  gsd_patches true / house_hooks absent, house_hooks true / gsd_patches false, house_hooks "yes", hindsight off:
    each still held all of the markers above
GSD's hook rows left plasma/hooks.py: this file, rewritten for it, was run against the hooks.py that still had them,
4 of 52 checks red: "no GSD hook row: ... USER_HOOKS and OFF_HOOKS still hold ['gsd-agent-isolation-guard.js',
'gsd-config-reload.js', ...]; hooks.py still has ['GSD_CORE_ROWS', 'GSD_HOOK_DIR', 'ROW_PATCHED', 'ISOLATION_GUARD',
'ROW_OPTIONAL']", "integrations on: ROW_INTEGRATION names the owner of each gated marker -- ROW_INTEGRATION =
{'gsd-prompt-guard.js': 'gsd', ...}", "all integrations on and two user_hooks rows: 10 rows ... -- 26 rows" and "full
config: today's rows, in today's order ... -- got [... 'gsd-prompt-guard.js' ...]". The other checks hold on both.
Not written here, run by `plasma test`'s other suites: the byte-identity of the real files (gate.py)."""
import importlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

REPO = sandbox.PLASMA
TOY = sandbox.mkdtemp("integrations-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.path.insert(0, REPO)
from plasma import lib  # noqa: E402
# The cases switch consent on and test what plasma does with them; off Linux plasma does none of it
# (lib.LINUX_ONLY_INTEGRATIONS, whose gate tests/test_lib.py and tests/test_adapter_claude.py test): here they run as on Linux.
lib.LINUX_ONLY_INTEGRATIONS = ()
# hooks reads the settings file when it is imported, and this checkout's config/plasma.json is
# private data a stranger's copy lacks (red there before, M1: "! config/plasma.json missing -- run
# bin/plasma init" at the import).
lib.SETTINGS = os.path.join(TOY, "plasma-0.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {"codex": True, "gsd": True}}, fh)
from plasma import hooks  # noqa: E402

failures, n_cases = [], [0]


def check(label, ok, detail=""):
    n_cases[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, detail))


def attempt(fn, *a, **k):
    try:
        return fn(*a, **k)
    except SystemExit as e:
        return ("exit", str(e))
    except Exception as e:  # a missing feature is a red check, not a traceback
        return ("raised", type(e).__name__, str(e))


def toy_settings(n, **over):
    """Write toy config/plasma.json number n, point lib at it and reload hooks over it."""
    doc = {"integrations": {"codex": True, "gsd": True},
           "user_settings": {}, "user_hooks": []}
    doc.update(over)
    doc = {k: v for k, v in doc.items() if v is not None}  # an override of None drops the key
    path = os.path.join(TOY, "plasma-%d.json" % n)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    lib.SETTINGS = path
    lib.settings.cache_clear()
    importlib.reload(hooks)
    hooks.USER_SETTINGS = os.path.join(HOME, ".claude", "settings.json")
    hooks.CODEX_HOOKS = os.path.join(HOME, ".codex", "hooks.json")
    return hooks


def entries(doc, event):
    return [(lib.hook_line(h), g.get("matcher"), h.get("timeout")) for g in doc.get("hooks", {}).get(event, [])
            for h in g.get("hooks", [])]


def group(cmd, timeout=None, matcher=None):
    h = dict({"type": "command"}, **lib.hook_fields(cmd))
    if timeout is not None:
        h["timeout"] = timeout
    return dict({"matcher": matcher} if matcher else {}, hooks=[h])


SCAN_MARKER = "hooks/read-injection-scanner.js"


def commands(rows):
    return [r[1] for r in rows]


# 1. Off integrations. Entries holding plasma's exact command go, whatever their matcher or timeout;
# a foreign entry under the same marker stays; the rows of an integration that is off are not written.
h = toy_settings(1, integrations={"codex": True, "gsd": False})
md_cmd = lib.hook_command("python3", h.SYNC_DIR + "/memory_doctor.py", "--hook")  # a retired row (_RETIRED_ROWS)
foreign = "python3 /somewhere/else/memory_doctor.py --hook"
doc = {"hooks": {"SessionStart": [group(md_cmd, 99, "Odd"), group(foreign, 30)]}}
notes = attempt(h.reconcile, doc, h.CLAUDE)
starts = entries(doc, "SessionStart")
check("retired row: the exact command goes, whatever the matcher and timeout",
      not any(c == md_cmd for c, _, _ in starts), "SessionStart %r, notes %r" % (starts, notes))
check("retired row: a foreign entry under the same marker stays (nothing removes by marker)",
      (foreign, None, 30) in starts, "SessionStart %r" % (starts,))
written = sorted({r[3] for r in h.USER_HOOKS} & {"memory_doctor.py"})
check("retired row: it is not written, and it is a row to take out", not written and md_cmd in [r[1] for r in h.OFF_HOOKS],
      "USER_HOOKS still holds the markers %r" % (written,))
# U1 of 8.2: the read-injection scanner is plasma's own core row, not GSD's. Seen red against master (d595a08, where the
# row was gated by `gsd`), before hooks.py and the git mv:
#   gsd off: read-injection-scanner row missing -- USER_HOOKS commands [...no hooks/read-injection-scanner.js...]
SCAN_CMD = lib.hook_command("node", h.HOOK_DIR + "/read-injection-scanner.js")
scan_rows = [r for r in h.USER_HOOKS if r[1] == SCAN_CMD]
check("gsd off: read-injection-scanner row missing",
      len(scan_rows) == 1 and scan_rows[0][0] == "PostToolUse" and scan_rows[0][2] == 10 and scan_rows[0][4] == "Read"
      and scan_rows[0][5] == h.BOTH and os.path.isfile(os.path.join(h.HOOK_DIR, "read-injection-scanner.js")),
      "USER_HOOKS commands %r" % (commands(h.USER_HOOKS),))
check("gsd off: no row names GSD's own gsd-read-injection-scanner.js any more",
      not [r for r in h.USER_HOOKS + h.OFF_HOOKS if "gsd-read-injection-scanner" in r[1]],
      "rows %r" % ([r[1] for r in h.USER_HOOKS + h.OFF_HOOKS if "gsd-read-injection-scanner" in r[1]],))
check("off integrations: plasma's other rows still are (read scanner, session sync), the retired memory gate is not",
      {SCAN_MARKER, "plasma session-start"} <= {r[3] for r in h.USER_HOOKS}
      and "memory_doctor.py" not in {r[3] for r in h.USER_HOOKS},
      "markers %r" % sorted(r[3] for r in h.USER_HOOKS))
# 2. The same file with the integrations on writes those rows, from the code, after the table's start.
h = toy_settings(2)
markers = [r[3] for r in h.USER_HOOKS]
check("integrations on: the core rows are in the table",
      {"plasma session-start", SCAN_MARKER} <= set(markers),
      "markers %r" % (markers,))
check("integrations on: ROW_INTEGRATION names the owner of each gated marker",
      getattr(h, "ROW_INTEGRATION", {}) == {"guard_tool_use.py --consent": "consent"},
      "ROW_INTEGRATION = %r" % (getattr(h, "ROW_INTEGRATION", None),))

# 3. Rows that are not plasma's come from `user_hooks`, appended after the code's, <ROOT> expanded.
row = {"event": "UserPromptSubmit", "command": "python3 <ROOT>/toy/curfew.py", "timeout": 7, "marker": "curfew.py",
       "matcher": "Bash", "agents": ["claude"]}
h = toy_settings(3, user_hooks=[row])
curfew_cmd = lib.hook_command("python3", h.ROOT + "/toy/curfew.py") if os.name == "nt" else "python3 %s/toy/curfew.py" % h.ROOT
last = h.USER_HOOKS[-1] if h.USER_HOOKS else None
check("user_hooks: the row is appended after the code's rows, <ROOT> expanded",
      last == ("UserPromptSubmit", curfew_cmd, 7, "curfew.py", "Bash", ("claude",)),
      "last row %r of %d" % (last, len(h.USER_HOOKS)))
doc = {}
attempt(h.reconcile, doc, h.CLAUDE)
check("user_hooks: written for Claude, and not a command plasma takes out of Codex's file",
      (curfew_cmd, "Bash", 7) in entries(doc, "UserPromptSubmit")
      and curfew_cmd not in h.codex_commands(),
      "claude %r, codex commands %r" % (entries(doc, "UserPromptSubmit"), sorted(h.codex_commands())))
h = toy_settings(4, user_hooks=[dict(row, on=False)])
doc = {"hooks": {"UserPromptSubmit": [group(curfew_cmd, 99, "Other")]}}
attempt(h.reconcile, doc, h.CLAUDE)
check("user_hooks: \"on\": false drops its exact command and writes nothing",
      not any("curfew.py" in c for c, _, _ in entries(doc, "UserPromptSubmit")) and not any("curfew.py" in r[1] for r in h.USER_HOOKS),
      "UserPromptSubmit %r" % (entries(doc, "UserPromptSubmit"),))

# 4. With no user_hooks the code holds none of the rows that moved out of it. Their markers are this
# checkout's own user_hooks (config/plasma.json); a checkout that has none checks the toy row of case 3.
def moved_markers():
    try:
        with open(os.path.join(sandbox.PLASMA, "config", "plasma.json"), encoding="utf-8") as fh:
            return [r["marker"] for r in json.load(fh).get("user_hooks", [])] or [row["marker"]]
    except (OSError, ValueError, KeyError):
        return [row["marker"]]


MOVED = moved_markers()
h = toy_settings(5)
check("no user_hooks: the code holds none of the rows that moved out",
      not [r for r in h.USER_HOOKS if r[3] in MOVED],
      "rows %r" % ([r[3] for r in h.USER_HOOKS if r[3] in MOVED],))

# 5. Two user_hooks rows come after the code's rows, in file order. The code holds 8 rows with every
# integration on (it held 24 while GSD's rows were in it), and the two that moved out of the code (the curfew and the
# injection audit, here under toy names) come after them.
two = [{"event": "UserPromptSubmit", "command": "python3 /opt/toy/prompt_guard.py", "timeout": 10,
        "marker": "prompt_guard.py", "matcher": None, "agents": ["claude", "codex"]},
       {"event": "SessionStart", "command": "python3 %s/scripts/toy_audit.py" % lib.ROOT, "timeout": 10,
        "marker": "toy_audit.py", "matcher": None, "agents": ["claude"]}]
code_rows = len(toy_settings(10).USER_HOOKS)
h = toy_settings(11, user_hooks=two)
real = [(r[0], r[3]) for r in h.USER_HOOKS]
check("a settings file with two user_hooks rows: the code's rows, then the two in file order",
      len(real) == code_rows + 2 and real[-2:] == [("UserPromptSubmit", "prompt_guard.py"), ("SessionStart", "toy_audit.py")]
      and not [m for _, m in real[:-2] if m in ("prompt_guard.py", "toy_audit.py")],
      "%d rows (code %d), last two %r" % (len(real), code_rows, real[-2:]))
h = toy_settings(12, user_hooks=two, integrations={n: True for n in lib.INTEGRATIONS})
real = [(r[0], r[3]) for r in h.USER_HOOKS]
check("all integrations on and two user_hooks rows: the code's rows and the two, the two after the code's",
      len(real) == len(toy_settings(13, integrations={n: True for n in lib.INTEGRATIONS}).USER_HOOKS) + 2 and real[-2:] == [("UserPromptSubmit", "prompt_guard.py"), ("SessionStart", "toy_audit.py")],
      "%d rows, last two %r" % (len(real), real[-2:]))

# 5b. A user_hooks row without `matcher` is the row with `matcher: null`. Red before: "a row without matcher is read as null -- KeyError('matcher')".
try:
    bare = toy_settings(61, user_hooks=[{k: v for k, v in two[0].items() if k != "matcher"}]).USER_HOOKS[-1]
except Exception as e:
    bare = repr(e)
check("a row without matcher is read as null", bare == toy_settings(62, user_hooks=[dict(two[0], matcher=None)]).USER_HOOKS[-1], bare)

# 6. user_settings come from the file: its keys and nothing else.
h = toy_settings(6, user_settings={"model": "haiku", "env": {"TOY_FLAG": "1"}})
ctx = lib.Ctx(True, None, True)
buf = attempt(h.write_user_settings, ctx)
with open(h.USER_SETTINGS, encoding="utf-8") as fh:
    written = json.load(fh)
check("user_settings: model and env come from the file, and no other key of the old code",
      written.get("model") == "haiku" and written.get("env") == {"TOY_FLAG": "1"} and "advisorModel" not in written,
      "wrote model %r advisorModel %r env %r; return %r" % (written.get("model"), written.get("advisorModel"),
                                                           written.get("env"), buf))
os.remove(h.USER_SETTINGS)

# 7. Codex off: the writer says so and writes no file.
h = toy_settings(7, integrations={"codex": False, "gsd": True})
line = attempt(h.write_codex_hooks, ctx)
check("codex off: the writer says NOT RUN, NOT ARMED and writes no file",
      isinstance(line, str) and "NOT RUN, NOT ARMED" in line and "codex" in line and not os.path.exists(h.CODEX_HOOKS),
      "line %r, hooks.json exists %s" % (line, os.path.exists(h.CODEX_HOOKS)))

# 7b. Codex gets no hooks from plasma. With codex on the writer writes no row, takes out only the entries
# whose command is exactly one plasma wrote (a user_hooks row that lists codex among its agents included),
# leaves every other entry, event and key as it was, and leaves a file that is absent absent. Red before
# (the writer mirrored the shared rows into the file): "codex on, no file: the writer writes none: line
# '... -> appended SessionStart <plasma row>.py; ...', hooks.json exists True"; "every entry holding
# a command plasma wrote is gone: left [... 'python3 .../<plasma row>.py' ...]"; "a file with no
# entry of plasma's is not rewritten" (the rows were appended to it).
cfg_row = {"event": "UserPromptSubmit", "command": "python3 <ROOT>/toy_codex_row.py", "timeout": 10,
           "marker": "toy_codex_row.py", "matcher": None, "agents": ["claude", "codex"]}
cfg_stop = {"event": "Stop", "command": "python3 <ROOT>/toy_codex_stop.py", "timeout": 60,
            "marker": "toy_codex_stop.py", "matcher": None, "agents": ["claude", "codex"]}
h = toy_settings(8, user_hooks=[cfg_row, cfg_stop])
line = attempt(h.write_codex_hooks, ctx)
check("codex on, no file: the writer writes none and says nothing changed",
      isinstance(line, str) and "already current" in line and not os.path.exists(h.CODEX_HOOKS),
      "line %r, hooks.json exists %s" % (line, os.path.exists(h.CODEX_HOOKS)))
if os.path.exists(h.CODEX_HOOKS):
    os.remove(h.CODEX_HOOKS)
codex_row_cmd = lib.hook_command("python3", h.ROOT + "/toy_codex_row.py") if os.name == "nt" else "python3 %s/toy_codex_row.py" % h.ROOT
codex_stop_cmd = lib.hook_command("python3", h.ROOT + "/toy_codex_stop.py") if os.name == "nt" else "python3 %s/toy_codex_stop.py" % h.ROOT
plasma_cmds = {"PostToolUse": [(lib.hook_command("node", h.HOOK_DIR + "/read-injection-scanner.js"), "Read", 10)],
              "UserPromptSubmit": [(codex_row_cmd, None, 10)],
              "Stop": [(codex_stop_cmd, None, 60)]}
foreign_cmds = {"UserPromptSubmit": [("node /opt/herdr/notify.js", None, 5), ("node /other/codex-hook.js", None, 30)],
                "Notification": [("python3 /x/desktop_notify.py", None, 5)]}
doc = {"theme": "toy", "hooks": {}}
for src in (plasma_cmds, foreign_cmds):
    for event, rows in src.items():
        doc["hooks"].setdefault(event, []).extend(group(c, t, m) for c, m, t in rows)
# the plasma command again under another timeout and matcher: it goes too, whatever those say
doc["hooks"]["Stop"].append(group(plasma_cmds["Stop"][0][0], 5, "Bash"))
os.makedirs(os.path.dirname(h.CODEX_HOOKS), exist_ok=True)
with open(h.CODEX_HOOKS, "w", encoding="utf-8") as fh:
    json.dump(doc, fh)
before = open(h.CODEX_HOOKS, "rb").read()
line = attempt(h.write_codex_hooks, lib.Ctx(False, None, True))
check("codex on, dry-run: the writer says what it would take out and writes nothing",
      isinstance(line, str) and "would write" in line and open(h.CODEX_HOOKS, "rb").read() == before, "line %r" % (line,))
line = attempt(h.write_codex_hooks, ctx)
with open(h.CODEX_HOOKS, encoding="utf-8") as fh:
    after = json.load(fh)
left = sorted(c for ev in after.get("hooks", {}) for c, _, _ in entries(after, ev))
check("codex on: every entry holding a command plasma wrote is gone, and nothing else",
      left == ["node /opt/herdr/notify.js", "node /other/codex-hook.js", "python3 /x/desktop_notify.py"],
      "left %r; line %r" % (left, line))
check("codex on: an event that held only plasma's entries is gone, a foreign event and key stay",
      sorted(after.get("hooks", {})) == ["Notification", "UserPromptSubmit"] and after.get("theme") == "toy",
      "events %r, theme %r" % (sorted(after.get("hooks", {})), after.get("theme")))
check("codex on: the line says what was dropped", isinstance(line, str) and "dropped" in line, "line %r" % (line,))
before = open(h.CODEX_HOOKS, "rb").read()
line = attempt(h.write_codex_hooks, ctx)
check("codex on: a second run is already current and leaves the bytes",
      isinstance(line, str) and "already current" in line and open(h.CODEX_HOOKS, "rb").read() == before, "line %r" % (line,))
os.remove(h.CODEX_HOOKS)
if os.path.exists(h.CODEX_HOOKS + ".bak"):
    os.remove(h.CODEX_HOOKS + ".bak")
with open(h.CODEX_HOOKS, "w", encoding="utf-8") as fh:
    json.dump({"hooks": {"UserPromptSubmit": [group("node /opt/herdr/notify.js", 5)]}}, fh)
before = open(h.CODEX_HOOKS, "rb").read()
line = attempt(h.write_codex_hooks, ctx)
check("codex on: a file with no entry of plasma's is not rewritten, and gets no .bak",
      open(h.CODEX_HOOKS, "rb").read() == before and not os.path.exists(h.CODEX_HOOKS + ".bak"), "line %r" % (line,))
os.remove(h.CODEX_HOOKS)

# 8. write_user_settings settles: the second run is already current, and its line carries no proxy fragment.
h = toy_settings(9)
dry = lib.Ctx(False, None, True)
attempt(h.write_user_settings, ctx)
line = attempt(h.write_user_settings, dry)
check("write_user_settings settles (the second run is already current, no proxy fragment)",
      isinstance(line, str) and "already current" in line and "direct to Anthropic" not in line and "proxy" not in line,
      "returned %r" % (line,))

# 10. A stranger's table. A stranger's GSD entries under the
# same file names (GSD's own installer writes them into ~/.claude/settings.json, other commands) are
# never replaced and never removed. The engine carries no row that is one machine's own: a machine's
# desktop notifier or project router is a `user_hooks` row in its config/plasma.json (no `house_hooks` switch).
# Seen failing on master (the two rows were still ROW_HOUSE rows of plasma/hooks.py), "house_hooks true (the retired
# switch): no row of the two machine-own scripts is written" -- markers ['omarchy_notify.py', 'ref_corpus_router.py'].
HOUSE_MARKERS = {"ref_corpus_router.py", "omarchy_notify.py"}
ONE = {"memory_doctor.py"}  # the scanner is a core row (SCAN_MARKER), written in every config
stranger = {"codex": False, "gsd": True}
h = toy_settings(20, integrations=stranger)
check("stranger (gsd on): the memory gate row is not written",
      not (ONE & {r[3] for r in h.USER_HOOKS}), "USER_HOOKS holds %r" % (sorted(ONE & {r[3] for r in h.USER_HOOKS}),))
own = "node /x/.claude/hooks/gsd-prompt-guard.js"
scan = "node /x/.claude/hooks/gsd-read-injection-scanner.js"
doc = {"hooks": {"PreToolUse": [group(own, 5, "Write|Edit")], "PostToolUse": [group(scan, 5, "Read")]}}
cdoc = {"hooks": {"PreToolUse": [group(own, 5, "Write|Edit")]}}
attempt(h.reconcile, doc, h.CLAUDE)
attempt(h.drop_codex_entries, cdoc)
check("stranger: GSD's own gsd-prompt-guard.js and scanner entries stay as they are, plasma's scanner row is added beside",
      entries(doc, "PreToolUse") == [(own, "Write|Edit", 5)]
      and entries(doc, "PostToolUse") == [(scan, "Read", 5), (lib.hook_command("node", h.HOOK_DIR + "/read-injection-scanner.js"), "Read", 10)],
      "PreToolUse %r, PostToolUse %r" % (entries(doc, "PreToolUse"), entries(doc, "PostToolUse")))
check("stranger: codex's file keeps the GSD entry too", entries(cdoc, "PreToolUse") == [(own, "Write|Edit", 5)],
      "%r" % (entries(cdoc, "PreToolUse"),))
check("stranger: no plasma row besides the core scanner row lands in the file",
      not [c for ev in doc["hooks"] for c, _, _ in entries(doc, ev)
           if (h.HOOK_DIR in c and "read-injection-scanner" not in c) or "memory_doctor" in c],
      "commands %r" % (sorted({c for ev in doc["hooks"] for c, _, _ in entries(doc, ev)}),))
h = toy_settings(22, house_hooks=True)
m = {r[3] for r in h.USER_HOOKS} | {r[3] for r in h.OFF_HOOKS}
check("house_hooks true (the retired switch): no row of the two machine-own scripts is written or taken out",
      not (HOUSE_MARKERS & m) and not hasattr(h, "ROW_HOUSE"), "markers %r, ROW_HOUSE %s" % (sorted(HOUSE_MARKERS & m), hasattr(h, "ROW_HOUSE")))
# The full config writes the core table, in the same order.
h = toy_settings(25)
got = [(r[0], r[3], r[2], r[4], r[5], r[1]) for r in h.USER_HOOKS]
BOTH_A = ("claude", "codex")
want = [
    ("PostToolUse", SCAN_MARKER, 10, "Read", BOTH_A, lib.hook_command("node", h.HOOK_DIR + "/read-injection-scanner.js")),
]
check("full config: today's rows, in today's order (read scanner, session sync)",
      [g for g in got if g[1] != "plasma session-start"] == want
      and [g[1] for g in got] == [SCAN_MARKER, "plasma session-start"],
      "got %r" % (got,))

# 11. An event list that plasma's own removal empties goes with its key; one that was empty before, or
# that holds anything not plasma's, stays as it is. Switching an integration off used to leave
# "Stop": [] and "PostToolUse": [] behind in the user-scope file.
def empty_keys(doc):
    return sorted(e for e, g in (doc.get("hooks") or {}).items() if g == [])


def read_json_file(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


ON = {"codex": True, "gsd": False, "consent": True}
OFF = dict(ON, consent=False)
OLD_CONSENT = lambda d: lib.hook_command("python3", d + "/guard_tool_use.py", "--consent")  # noqa: E731 -- the row before `-P`


def with_p(cmd):
    """`cmd` (python3, then its script) with `-P` after the interpreter, in the spelling of its system: the row plasma writes now."""
    parts = lib.hook_parts(cmd)
    if parts:
        return json.dumps(parts[:1] + ["-P"] + parts[1:], ensure_ascii=False)
    return cmd.replace("python3 ", "python3 -P ", 1)


CONSENT_CMD = lambda d: with_p(OLD_CONSENT(d))  # noqa: E731
foreign_stop = "node /elsewhere/own-stop.js"
os.makedirs(os.path.join(HOME, ".claude"), exist_ok=True)
with open(os.path.join(HOME, ".claude", "settings.json"), "w", encoding="utf-8") as fh:
    json.dump({"hooks": {"SessionEnd": [], "PostCompact": [{"hooks": []}], "Stop": [group(foreign_stop, 5)]}, "theme": "toy"}, fh)
h = toy_settings(30, integrations=ON)
attempt(h.write_user_settings, ctx)
on_doc = read_json_file(h.USER_SETTINGS)
check("consent on: its PreToolUse row is written, and the foreign Stop entry stays",
      any(c == CONSENT_CMD(h.HOOK_DIR) for c, _, _ in entries(on_doc, "PreToolUse"))
      and (foreign_stop, None, 5) in entries(on_doc, "Stop") and entries(on_doc, "PostToolUse"),
      "PreToolUse %r, Stop %r, PostToolUse %r" % (entries(on_doc, "PreToolUse"), entries(on_doc, "Stop"), entries(on_doc, "PostToolUse")))
h = toy_settings(31, integrations=OFF)
line = attempt(h.write_user_settings, ctx)
off_doc = read_json_file(h.USER_SETTINGS)
check("on, apply, off, apply: no event key left empty by plasma",
      [c for c, _, _ in entries(off_doc, "PostToolUse")] == [lib.hook_command("node", h.HOOK_DIR + "/read-injection-scanner.js")]  # the core scanner row stays
      and empty_keys(off_doc) == ["SessionEnd"] and "PreToolUse" not in off_doc["hooks"],
      "empty keys %r, events %r, line %r" % (empty_keys(off_doc), sorted(off_doc["hooks"]), line))
check("on, apply, off, apply: the user's own empty list and empty group stay, a foreign entry keeps its event",
      off_doc["hooks"].get("SessionEnd") == [] and off_doc["hooks"].get("PostCompact") == [{"hooks": []}]
      and entries(off_doc, "Stop") == [(foreign_stop, None, 5)] and off_doc.get("theme") == "toy",
      "hooks %r" % (off_doc["hooks"],))
# T4 of 14.4: the rows written before `-P` (`python3 <script>`) are taken out by exact command like a retired row, so a machine that
# updated and switched consent off does not keep the old row for ever. Red before (the row has `-P`, removal by the new command
# only): "consent off: the old (no -P) row goes -- ['<OLD_CONSENT>', ...]".
h = toy_settings(33, integrations=OFF)
mine = "python3 /elsewhere/own-guard.py"
mid = {"hooks": {"PreToolUse": [group(OLD_CONSENT(h.HOOK_DIR), 300, "Bash|mcp__.*"), group(CONSENT_CMD(h.HOOK_DIR), 300, "Bash|mcp__.*"),
                                group(mine, 5, "Bash")],
                 "Stop": [group(foreign_stop, 5)]}}
attempt(h.reconcile, mid, h.CLAUDE)
left = [c for c, _, _ in entries(mid, "PreToolUse")]
check("consent off: the old (no -P) row goes -- %r" % (left,), OLD_CONSENT(h.HOOK_DIR) not in left)
check("consent off: the row with -P goes -- %r" % (left,), CONSENT_CMD(h.HOOK_DIR) not in left)
check("consent off: another row of the file is untouched -- %r" % (left,),
      left == [mine] and entries(mid, "Stop") == [(foreign_stop, None, 5)])
check("consent off: the two spellings differ (control: the case can tell them apart)", OLD_CONSENT(h.HOOK_DIR) != CONSENT_CMD(h.HOOK_DIR))
lone = {"hooks": {"Stop": [], "SubagentStop": [{"hooks": []}]}}
attempt(h.reconcile, lone, h.CLAUDE)
check("off from the start: a list that was already empty, and an empty group, are not touched",
      lone["hooks"].get("Stop") == [] and lone["hooks"].get("SubagentStop") == [{"hooks": []}],
      "hooks %r" % (lone["hooks"],))
beside = {"hooks": {"Stop": [{"hooks": []}, group(CONSENT_CMD(h.HOOK_DIR), 10)]}}
attempt(h.reconcile, beside, h.CLAUDE)
check("an event plasma takes an entry out of keeps the user's empty group, and so its key",
      beside["hooks"].get("Stop") == [{"hooks": []}], "hooks %r" % (beside["hooks"],))
# the marker passes: a warded entry alone in its event
warded = {"hooks": {"Odd": [group("node /x/claude-sessionstart-hook.js", 5)], "Elsewhere": []}}
attempt(h.reconcile, warded, h.CLAUDE)
check("a warded entry alone in its event: the event goes, an unrelated empty one stays",
      "Odd" not in warded["hooks"] and warded["hooks"].get("Elsewhere") == [],
      "hooks %r" % (warded["hooks"],))
# an entry of the row-less-event pass (a row deleted or moved): the owned event it sits on is the one
# that is not in the marker's rows
moved = {"hooks": {"Odd": [group(CONSENT_CMD(h.HOOK_DIR), 5)]}}
h = toy_settings(32, integrations=ON)
attempt(h.reconcile, moved, h.CLAUDE)
check("a row's entry on an event the row no longer lives on: the event goes with it",
      "Odd" not in moved["hooks"], "hooks %r" % (moved["hooks"],))
h = toy_settings(33, integrations=ON)
keep = {"hooks": {"PreToolUse": [group(OLD_CONSENT(h.HOOK_DIR), 300, "Bash|mcp__.*")]}}
attempt(h.reconcile, keep, h.CLAUDE)
check("consent on: the old row is replaced by one with -P (control)",
      [c for c, _, _ in entries(keep, "PreToolUse")] == [CONSENT_CMD(h.HOOK_DIR)], entries(keep, "PreToolUse"))
# controls that already held: the codex file's drop and a project's settings.local.json
cx = {"hooks": {"Stop": [group(next(iter(sorted(h.codex_commands()))), 5)], "Own": []}}
attempt(h.drop_codex_entries, cx)
check("codex file: an event emptied by the drop goes, an empty one of the user's stays",
      "Stop" not in cx["hooks"] and cx["hooks"].get("Own") == [], "hooks %r" % (cx["hooks"],))
from plasma import skills  # noqa: E402
sl = {"hooks": {"PreToolUse": [group("python3 /x/guard.py", 10)], "Own": []}}
skills._own_hook(sl, {}, lambda cmd: "guard.py" in (cmd or ""), "PreToolUse", {"type": "command", "command": "python3 /x/guard.py"},
                 None, False, "label", "short")
check("project settings.local.json: an event emptied by the removal goes, an empty one of the user's stays",
      "PreToolUse" not in sl.get("hooks", {}) and sl.get("hooks", {}).get("Own") == [], "file %r" % (sl,))

# 9. The `integrations` row (plasma/cli.py): on and what it needs missing is a FAIL, off a SKIP, on and found a PASS. The cases ran on
# agent_browser (2.2 U5a) and moved to codex, the one integration left with a dependency on the machine, when agent_browser went with
# the UI walk it served (the removal itself is seen failing in tests/test_lib.py: INTEGRATIONS). Controls (each is a case here): a `need`
# that returns None for codex turns the FAIL into a PASS. (The same cases covered mempalace, a second switch, until it was retired.)
from plasma import cli  # noqa: E402
FAKE_BIN = os.path.join(TOY, "fake-bin")
os.makedirs(FAKE_BIN)
EMPTY_BIN = os.path.join(TOY, "empty-bin")  # order 10: the fake directory alone on PATH, never with the system dirs behind it
os.makedirs(EMPTY_BIN)
sandbox.fake_tool(FAKE_BIN, "codex")
REAL_PATH = os.environ.get("PATH", "")


def int_row(path_dir, **on):
    """The integrations row's lines as (level, detail), with PATH holding only `path_dir` and the switches `on`."""
    toy_settings(20 + len(failures) + n_cases[0], integrations=dict({"codex": False, "gsd": False}, **on))
    os.environ["PATH"] = path_dir
    try:
        got = attempt(cli.integrations_row)
    finally:
        os.environ["PATH"] = REAL_PATH
    return [(r.level, r.detail) for r in got] if isinstance(got, list) else got


def only(rows, needle):
    return [r for r in rows if needle in r[1]] if isinstance(rows, list) else rows


CXF = ("FAIL", "codex is on in config/plasma.json but not on PATH -- install it or set integrations.codex false")
rows = int_row(EMPTY_BIN, codex=True)
check("codex on, no codex on PATH: a FAIL naming the install and the switch",
      only(rows, "codex") == [CXF], "rows %r" % (rows,))
rows = int_row(EMPTY_BIN, codex=False)
check("codex off: a SKIP, NOT RUN, NOT ARMED",
      only(rows, "codex") == [("SKIP", "NOT RUN, NOT ARMED: codex is off in config/plasma.json")], "rows %r" % (rows,))
rows = int_row(FAKE_BIN, codex=True)
check("control: a fake codex on PATH is a PASS", only(rows, "codex") == [
    ("PASS", "codex is on, codex found on PATH")], "rows %r" % (rows,))
real_need = cli.INTEGRATION_NEEDS["codex"] if "codex" in cli.INTEGRATION_NEEDS else None
cli.INTEGRATION_NEEDS["codex"] = (lambda: None, "no dependency checked here")
try:
    rows = int_row(EMPTY_BIN, codex=True)
finally:
    if real_need is None:
        del cli.INTEGRATION_NEEDS["codex"]
    else:
        cli.INTEGRATION_NEEDS["codex"] = real_need
check("negative control: a need that always returns None makes the missing binary a PASS (so the FAIL check can fail)",
      only(rows, "codex") == [("PASS", "codex is on, no dependency checked here")], "rows %r" % (rows,))

rows = int_row(EMPTY_BIN, codex=True)
check("codex on, no codex on PATH: the closing line counts it as checked (a FAIL is not a SKIP)",
      isinstance(rows, list) and rows[-1] == ("PASS", "checked 1: 1 integration(s) on, 0 user_hooks script(s)"), "rows %r" % (rows,))
check("the integrations row has no line for mempalace (retired)", only(rows, "mempalace") == [], "rows %r" % (rows,))

# 12. Hindsight was removed (14.1/T1): the switch, its rows and its generator step are gone, and a plasma.json that still has the
# key is refused by every command, with one line that says what replaced it.
# Seen failing on e677d1b (the code with Hindsight in it), 6 of the cases red (the two doctor ones too, as plasma doctor):
#   FAIL INTEGRATIONS is exactly codex, agy and consent -- INTEGRATIONS is ['codex', 'agy', 'hindsight', 'consent'], want ['codex', 'agy', 'consent']
#   FAIL doctor: no row of the integrations table, the Linux-only table or the checks names Hindsight -- needs ['agy', 'codex', 'consent',
#        'hindsight'], Linux-only {'memory': 'Hindsight memory', ...}
#   FAIL integrations.hindsight true: plasma sync exits 1 with one line ... -- plasma sync exits 1, lines naming it ['== Hindsight coding-agents
#        (config + runtime) ==', '   hindsight config and runtime check -> NOT RUN, NOT ARMED: hindsight is ...'] (the key was accepted, with
#        false too, and plasma doctor printed a `hindsight` integrations line)
# Negative control: the refusal taken out of lib._settings makes both sync cases fail (the exit is then 0).
check("INTEGRATIONS is exactly codex, agy and consent", lib.INTEGRATIONS == ("codex", "agy", "consent"),
      "INTEGRATIONS is %r, want ['codex', 'agy', 'consent']" % (list(lib.INTEGRATIONS),))
check("doctor: no row of the integrations table, the Linux-only table or the checks names Hindsight",
      not [n for n in list(cli.INTEGRATION_NEEDS) + list(cli.LINUX_ONLY) + [r[0] for r in cli.CHECKS] if "hindsight" in n.lower()]
      and not [v for v in cli.LINUX_ONLY.values() if "hindsight" in v.lower()],
      "needs %r, Linux-only %r, checks %r" % (sorted(cli.INTEGRATION_NEEDS), cli.LINUX_ONLY, [r[0] for r in cli.CHECKS]))
import subprocess  # noqa: E402

ENGINE = os.path.join(TOY, "engine")
sandbox.copy_engine(ENGINE)
ENGINE_HOME = os.path.join(TOY, "engine-home")
ENGINE_STACK = sandbox.stack_of(ENGINE_HOME)  # lib.STACK of ENGINE_HOME: plasma.json is read there
os.makedirs(ENGINE_HOME)
sandbox.seed(ENGINE, stack=ENGINE_STACK)
for value in (True, False):
    doc = json.load(open(os.path.join(ENGINE_STACK, "config", "plasma.json"), encoding="utf-8"))
    doc["integrations"]["hindsight"] = value
    with open(os.path.join(ENGINE_STACK, "config", "plasma.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    for argv in (["sync"], ["doctor"]):
        r = subprocess.run([sys.executable, os.path.join(ENGINE, "bin", "plasma")] + argv, cwd=ENGINE, capture_output=True, text=True,
                           env=sandbox.bare_env(ENGINE_HOME, TOY))
        said = [l for l in (r.stdout + r.stderr).splitlines() if "hindsight" in l.lower()]
        # 14.5/T9: the line also names the project's `memory` field, where Hindsight is chosen now. Seen failing before it did: "plasma sync exits
        # 1, lines naming it ['! config/plasma.json: integrations.hindsight was removed, claude-mem-lite is the memory -- delete the key']".
        check("integrations.hindsight %s: plasma %s exits 1 with one line saying it was removed, claude-mem-lite is the memory, and a project's `memory` field is Hindsight's"
              % (str(value).lower(), argv[0]),
              r.returncode == 1 and len(said) == 1 and "removed" in said[0] and "claude-mem-lite" in said[0] and "`memory`" in said[0],
              "plasma %s exits %d, lines naming it %r" % (argv[0], r.returncode, said))

sandbox.cleanup(bool(failures))
if failures:
    print("%d of %d checks failed" % (len(failures), n_cases[0]))
    for f in failures:
        print("  " + f)
    sys.exit(1)
print("ok: %d checks" % n_cases[0])
