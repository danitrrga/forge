#!/usr/bin/env python3
"""`fwx walk` (3.5 U3): lib/fwx/commands/walk.py.

Every case goes through `bin/fwx walk` in a toy repo. No case opens a browser: `agent-browser`, `npx` (Playwright CLI), `ffmpeg`,
`docker` and the rig prefix are fakes that record their argv, their cwd and the AGENT_BROWSER_* variables in a log, and the only
directory on the PATH of the command under test is the one holding them (ORDERS.md rule 10: `python3` and `git` are symlinked in,
nothing else of the system). The app is a detached `python3 -m http.server` that the toy app's `up` starts and its `down` kills;
the ports are free ones the test picked. Every temp dir is made by helpers.mkdtemp, removed at exit, and each app a case started
is stopped in a `finally`.

Seen red before the command existed (python3 tests/test_walk.py; `fwx walk` was not a command, so every call exited 2):
  FAIL: url guard: up with https://app.example.test: exit 2 naming the URL: got (2, 'fwx: unknown command: walk ...'), want (2, True)
  FAIL: probe: a server already answering: the app's up was not run: ... (the app was never reached)
  FAIL: up, the base case: stdout is JSON: got <not JSON: ''>, want an object
  (and the same first line for each of the 11 cases of the unit)

Controls: each case also runs on a copy of bin/ and lib/ with one line of walk.py changed (`MUTANTS`, each `old` is in the file
exactly once) and must fail with the text shown; the good code passes first (363 checks). The unit's eleven controls, the FAIL
line each mutant produced:
  1  url guard removed:       FAIL: url guard: up with https://app.example.test: exit: got 1, want 2
  2  probe removed:           FAIL: probe: a server already answering: exit: got 1, want 2
  3  refusal lists emptied:   FAIL: ab guard: --cdp 9222 snapshot: exit: rc 0:   (and: connect 9222; no --idle-timeout: "carries --idle-timeout")
  4  count ignores the env:   FAIL: down: a process with the run's mark in its environment: exit: got 0, want 1
  5  agent_browser ignored:   FAIL: switch off: exit and JSON: got (0, {'armed': True, ...
  6  run "" as a prefix:      FAIL: run "": ab was called: got [], want ['agent-browser', 'agent-browser', 'agent-browser']
     run "" as absent:        FAIL: run "": run is the empty string, not an absent field: {'armed': True, 'run': None, ...
  7  one app, two walkers:    FAIL: container: 1 app for 2 walkers: got 1, want 2
     containers not removed:  FAIL: container: down removed both by their exact names: got [], want [['rm', '-f', ...
  8  FWX_FACTORY_CONTAINER ignored: FAIL: factory: host app_run used in container mode: the toy app_run up ran
     run dir outside the job: FAIL: factory: run dir outside the job dir: got '.../ui-walk/1-1', want '<job>/ui-walk/1-1'
  9  contradicted in fix.json:FAIL: findings: contradicted finding in fix.json: got ['F1', 'F2', 'F3'], want ['F1', 'F2']
  10 ids numbered:            FAIL: review page: item ids 01,02,03, want F1,F2,F3 (the finding's id, not a number)
     clip kept as webm:       FAIL: review page: figure src is .webm: [..., 'figs/F1-clip.webm', ...]
     no ffmpeg run anyway:    FAIL: review page: no ffmpeg: exit: got 1, want 0
  11 unanswered counted:      FAIL: review answers: open item F3 in accepted: accepted ['F1', 'F3']
The rest of MUTANTS (walk.py's own guards, the rig prefix, the sockets, pw, arm-control, sweep, capacity) each name their FAIL text.
"""
import base64
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
s = helpers.Suite()
PY = sys.executable
GIT = shutil.which("git")
SLEEP = shutil.which("sleep")
URL_OFF = "https://app.example.test"
PNG = b"\x89PNG\r\n\x1a\n"

FAKE = """#!%(py)s
import json, os, sys
rec = {"prog": os.path.basename(sys.argv[0]), "argv": sys.argv[1:], "cwd": os.getcwd(),
       "env": {k: v for k, v in os.environ.items() if k.startswith("AGENT_BROWSER_")}}
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(rec) + "\\n")
%(tail)s
"""
# The commands the pinned agent-browser knows: the top-level words of `agent-browser --help` of AB_VERSION (the Core, Navigation, Get Info,
# Check State, Find, Mouse, Browser Settings (`set`), Network, Storage, Tabs, Diff, Debug, Streaming, WebMCP, React, Performance, A11y, SPA, Init
# scripts, Batch, Auth, Plugins, Confirmation, Sessions, MCP, Chat, Dashboard, Setup and `skills` sections), and the settings of `set`. The fake
# agent-browser of this file and of test_screenshot.py refuses any other command with the real tool's line and exit code (`Unknown command: viewport`,
# exit 1: measured on 0.41.1), so a step the real tool would reject cannot pass here. Update it with the version: `agent-browser --help`.
AB_VERSION = "0.41.1"
AB_COMMANDS = ("open read click dblclick type fill press keyboard hover focus check uncheck select drag upload download scroll scrollintoview wait screenshot pdf "
               "snapshot eval connect close back forward reload get is find mouse set network cookies storage tab diff trace profiler record console errors "
               "highlight inspect clipboard stream webmcp react vitals a11y pushstate removeinitscript batch auth plugin confirm deny session mcp chat "
               "dashboard install upgrade doctor profiles skills "
               # accepted by 0.41.1 though `--help` does not print them (probed by running each with no argument: `Missing arguments for: goto`,
               # `✓ Browser closed`, never `Unknown command`); `walk.py` names goto, navigate and state in its own guards
               "goto navigate quit exit state frame dialog window").split()
# `agent-browser set --help` lists viewport, device, geo, offline, headers, credentials and media; `agent-browser set bogus` answers
# `Valid options: viewport, device, geo, geolocation, offline, headers, credentials, auth, media` (geolocation and auth are aliases)
AB_SET = "viewport device geo geolocation offline headers credentials auth media".split()
AB_GUARD = '''
_COMMANDS, _SET = %r, %r
_VALUED = ("--namespace", "--session", "--idle-timeout", "--screenshot-dir", "--args", "--allowed-domains", "--init-script", "--executable-path", "--state")
_a, _i = sys.argv[1:], 0
while _i < len(_a) and _a[_i].startswith("-"):
    _i += 2 if _a[_i] in _VALUED else 1
if _a[_i:_i + 1] and (_a[_i] not in _COMMANDS or (_a[_i] == "set" and _a[_i + 1:_i + 2] and _a[_i + 1] not in _SET)):
    sys.stderr.write("Unknown command: %%s\\n" %% _a[_i])
    sys.exit(1)
''' % (AB_COMMANDS, AB_SET)
TAILS = {
    "agent-browser": AB_GUARD + """
# `get url` answers FAKE_PAGE_URL (the page the session is on); a `screenshot` with no path writes FAKE_SHOT_PATH and prints a line that names
# it (the real tool's names the path after `Screenshot saved to`), when the case sets them.
if _a[_i:_i + 2] == ["get", "url"]:
    sys.stdout.write(os.environ.get("FAKE_PAGE_URL", "") + "\\n")
    sys.exit(0)
if _a[_i:] == ["screenshot"] and os.environ.get("FAKE_SHOT_PATH"):
    open(os.environ["FAKE_SHOT_PATH"], "wb").write(b"PNG")
    sys.stdout.write("Screenshot saved to " + os.environ["FAKE_SHOT_PATH"] + "\\n")
    sys.exit(0)
# The read-back of arm-control asks the page for the target's style and rendered box with a call of the browser's eval command whose code
# carries the word fwx: and answers with the line that code builds, `fwx:<font-size>|<font-weight>|<width>x<height>` (a string result comes
# back quoted: measured live). FAKE_READ says what the page holds, as (without the plant, with it):
#   changes (the default): 24px/700 in 300x40, then 16px/400 in 300x30      same: 16px/400 in 300x30 both times (the title already has the
#   planted style)      weight: 16px/500, then 16px/400, the box 300x30 both times (a style that changes nothing a reader can see)
#   grow10: the box goes from 300x30 to 310x30     missing: no title     vanish: a title without the plant, none with it
# FAKE_QUOTE=1 wraps the line in quotes (the shape of a string result is not measured; the parser takes both).
# The plant is on from the moment the session was launched with --init-script, or the plant's code was run on the page by eval, until a
# `close`; FAKE_INIT=ignore is a browser that drops the --init-script (the launch path the walkers use does not plant: the F-3 defect).
planted = os.environ["FAKE_LOG"] + ".planted"
if "--init-script" in sys.argv and os.environ.get("FAKE_INIT") != "ignore":
    open(planted, "w").write(sys.argv[sys.argv.index("--init-script") + 1])  # the plant's script: the dead page a planted click goes to is in it
if "eval" in sys.argv and "MutationObserver" in sys.argv[-1]:
    open(planted, "w").write("1")
if _a[_i:_i + 1] == ["close"] and os.path.exists(planted):
    os.remove(planted)
if _a[_i:_i + 1] == ["close"] and os.environ.get("FAKE_CLOSE_RC"):
    sys.exit(int(os.environ["FAKE_CLOSE_RC"]))  # a close that fails (the session is left up)
if _a[_i:_i + 1] == ["open"]:
    open(os.environ["FAKE_LOG"] + ".url", "w").write(sys.argv[-1])  # the page the session is on, for the dead-page probe below
# The dead-page probe loads the proposed dead route in a session with no plant and asks the page's status and whether it draws a not-found text:
# `fwx:status|<responseStatus>|soft`. FAKE_DEAD says what the app answers there:
#   missing (the default): 404     exists: 200 and an ordinary page     soft: 200 and a not-found page     first: 200 for `...-old`, 404 for any other
#   unknown: the browser gives no status (an empty one), an ordinary page
if "eval" in sys.argv and "fwx:status" in sys.argv[-1]:
    url = open(os.environ["FAKE_LOG"] + ".url").read() if os.path.exists(os.environ["FAKE_LOG"] + ".url") else ""
    line = {"missing": "fwx:status|404|", "exists": "fwx:status|200|", "soft": "fwx:status|200|soft", "unknown": "fwx:status||",
            "first": "fwx:status|200|" if url.endswith("-old") else "fwx:status|404|"}[os.environ.get("FAKE_DEAD", "missing")]
    print('"%s"' % line if os.environ.get("FAKE_QUOTE") else line)
    sys.exit(0)
# The functional control's proof asks the page three things with a call of the eval command, each whose code carries its own marker word:
# `fwx:link` (which link to another screen of the app the page holds: answers `fwx:link|<path>|<text>`, or `fwx:missing`), `fwx:clicked` (click
# the link to <path>: `fwx:clicked`, or `fwx:nolink`) and `fwx:at|` (where the page is now: `fwx:at|<pathname>`). FAKE_LINK says what the page does:
#   works (the default): the link leads to /projects, and to /projects-old in a session launched with the plant     none: no link on the page
#   same: the link leads to /projects in both sessions (the plant changes nothing)     stuck: the link leads nowhere (the page stays on /board) without the plant
#   vanish: the link is gone in the session launched with the plant     stay: the plant's click does not leave the page     other: it lands on /elsewhere
#   FAKE_HERE is the (percent-encoded) path the page is on when it does not move (default /board)
if "eval" in sys.argv and any(w in sys.argv[-1] for w in ("fwx:link", "fwx:clicked", "fwx:at|")):
    mode, on, code = os.environ.get("FAKE_LINK", "works"), os.path.exists(planted), sys.argv[-1]
    if "fwx:link" in code:
        line = "fwx:missing" if mode == "none" else "fwx:link|%2Fprojects|Projects"
    elif "fwx:clicked" in code:
        line = "fwx:nolink" if mode == "vanish" and on else "fwx:clicked"
    else:
        import urllib.parse
        here = urllib.parse.quote(os.environ.get("FAKE_HERE", "/board"), safe="")  # what encodeURIComponent makes of the page's (percent-encoded) pathname
        import re
        script = open(planted).read() if on else ""
        dead = re.search(r'DEAD = "([^"]*)"', open(script).read()).group(1) if script.startswith("/") and os.path.exists(script) else "/projects-old"
        line = "fwx:at|" + {"works": ("/projects", dead), "same": ("/projects", "/projects"), "stuck": (here, dead),
                            "none": ("/board", "/board"), "vanish": ("/projects", "/projects"), "stay": ("/projects", here),
                            "other": ("/projects", "/elsewhere")}[mode][1 if on else 0]
    print('"%s"' % line if os.environ.get("FAKE_QUOTE") else line)
    sys.exit(int(os.environ.get("FAKE_RC", "0")))
if "eval" in sys.argv and "fwx:" in sys.argv[-1]:
    mode = os.environ.get("FAKE_READ", "changes")
    reads = {"changes": ("fwx:24px|700|300x40", "fwx:16px|400|300x30"), "same": ("fwx:16px|400|300x30",) * 2,
             "weight": ("fwx:16px|500|300x30", "fwx:16px|400|300x30"), "grow10": ("fwx:16px|400|300x30", "fwx:16px|400|310x30"),
             "vanish": ("fwx:24px|700|300x40", "fwx:missing")}
    line = "fwx:missing" if mode == "missing" else reads[mode][1 if os.path.exists(planted) else 0]
    print('"%s"' % line if os.environ.get("FAKE_QUOTE") else line)
sys.exit(int(os.environ.get("FAKE_RC", "0")))
""",
    "npx": 'sys.exit(int(os.environ.get("FAKE_RC", "0")))',
    "fakerig": 'i = sys.argv.index("--"); os.execvp(sys.argv[i + 1], sys.argv[i + 1:])',
    "ffmpeg": 'open(sys.argv[-1], "wb").write(b"RIFF")',
    "docker": """
db = os.environ["FAKE_DOCKER"]
names = [n for n in open(db).read().split() if n] if os.path.exists(db) else []
if sys.argv[1:2] == ["ps"]:
    print("\\n".join(names))
elif sys.argv[1:3] == ["rm", "-f"]:
    open(db, "w").write("\\n".join(n for n in names if n != sys.argv[3]) + "\\n")
""",
}
UP = """import json, os, socket, subprocess, sys
port, pidfile = int(sys.argv[1]), sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(here, "up-ran"), "a").write("x\\n")
with open(pidfile + ".env", "a") as f:
    f.write(json.dumps({k: v for k, v in os.environ.items() if k.startswith("FWX_WALK_")}) + "\\n")
if os.environ.get("FWX_WALK_STATE"):
    json.dump({"cookies": [{"name": "sess", "value": "s3cret", "domain": "localhost", "path": "/"},
                           {"name": "last", "value": "pwd", "domain": "localhost", "path": "/"}], "origins": []},
              open(os.environ["FWX_WALK_STATE"], "w"))
if os.environ.get("FAKE_DOCKER") and os.environ.get("FWX_WALK_NAME"):
    open(os.environ["FAKE_DOCKER"], "a").write(os.environ["FWX_WALK_NAME"] + "\\n")
if len(sys.argv) > 3 and sys.argv[3] == "fail":
    sys.exit(1)
c = socket.socket()
busy = c.connect_ex(("127.0.0.1", port)) == 0
c.close()
if not busy:
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True, cwd=here)
    open(pidfile, "a").write(str(p.pid) + "\\n")
"""
DOWN = """import os, signal, sys
here = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(here, "down-ran"), "a").write("x\\n")
pidfile = sys.argv[1]
for pid in (open(pidfile).read().split() if os.path.exists(pidfile) else []):
    try:
        os.kill(int(pid), signal.SIGTERM)
    except OSError:
        pass
if os.path.exists(pidfile):
    os.remove(pidfile)
"""


# The calls below name a walk command by its key in walk.COMMANDS (`up`, `down`, `findings`, ...), the name its function has; these are the
# words after `fwx` that run it (the grammar's; tests/test_commands_table.py holds the table itself).
WALK_WORDS = {"up": ("walk", "start"), "down": ("walk", "stop"), "sweep": ("walk", "stop", "--orphans"), "findings": ("walk", "converge"),
              "arm-control": ("control", "new"), "control-judge": ("control", "judge"), "review-page": ("review", "new"), "review-answers": ("review", "read")}


def walk_words(args):
    """The argv after `fwx` of a call written as walk.COMMANDS names it: the words of the grammar for that command, else `walk ...`."""
    if args and args[0] in WALK_WORDS:
        return WALK_WORDS[args[0]] + tuple(args[1:])
    return ("walk",) + tuple(args)


def runner(root):
    def run(cwd, *args, env=None):
        return subprocess.run([sys.executable, os.path.join(root, "bin", "fwx")] + list(args), cwd=cwd,
                              env=helpers.clean_env(**(env or {})), capture_output=True, text=True)
    run.root = root
    return run


def copy_tree(root, *patches):
    """A copy of bin/, lib/, data/ and templates/ of `root` with each (path, old, new) applied; each `old` is in its file exactly once."""
    dest = helpers.mkdtemp("fwx-walk-tree-")
    for d in ("bin", "lib", "data", "templates"):
        if os.path.isdir(os.path.join(root, d)):
            shutil.copytree(os.path.join(root, d), os.path.join(dest, d), ignore=shutil.ignore_patterns("__pycache__"))
    for path, old, new in patches:
        p = os.path.join(dest, path)
        text = open(p, encoding="utf-8").read()
        assert text.count(old) == 1, "control: %r is in %s %d times, want 1" % (old, path, text.count(old))
        open(p, "w", encoding="utf-8").write(text.replace(old, new))
    return dest


def free_port():
    return helpers.free_port()


def script(path, text):
    helpers.write(os.path.dirname(path), os.path.basename(path), text, 0o755)
    return path


SCENES = []  # every Scene made; stop_scenes() ends what their `up` left, for a control run cut short by helpers.FirstFail


def stop_scenes():
    while SCENES:
        SCENES.pop().stop()


class Scene:
    """A toy repo with its configuration, an app (`up.py`/`down.py` in the repo) and the fakes on the only PATH."""

    def __init__(self, ab=True, prefix="", container=False, url_tpl=None, limits=None, app=True, firefox=True, fake_up=None, limits_raw=None):
        SCENES.append(self)
        self.port = free_port()
        self.pidfile = None
        self.url = "http://127.0.0.1:%d" % self.port
        files = {"README": "toy\n", "up.py": UP, "down.py": DOWN, ".gitignore": "*.pid*\nup-ran\ndown-ran\n"}
        self.repo = helpers.toy_repo(files)
        self.pidfile = os.path.join(self.repo, "app.pid")
        self.run_dir_root = helpers.mkdtemp("fwx-walk-phase-")
        app_run = {"up": "python3 up.py %d %s" % (self.port, self.pidfile), "run": prefix,
                   "down": "python3 down.py %s" % self.pidfile, "url": url_tpl or self.url}
        if container:
            app_run["container"] = True
        cfg = {"schema": 1, "integrations": {"agent_browser": ab},
               "project": {"app_run": app_run if app else None}}
        if limits is not None:
            cfg["limits"] = {"per_project": limits}
        if limits_raw is not None:  # the whole `limits` table as a file has it (the removed keys included)
            cfg["limits"] = limits_raw
        helpers.write(self.repo, ".claude/fwx.json", json.dumps(cfg))
        self.bin = helpers.mkdtemp("fwx-walk-bin-")
        for name, target in (("python3", PY), ("git", GIT)):
            os.symlink(target, os.path.join(self.bin, name))
        self.state = helpers.mkdtemp("fwx-walk-state-")
        self.log = os.path.join(self.state, "calls.jsonl")
        for name, tail in TAILS.items():
            self.fake(name)
        self.docker = os.path.join(self.state, "docker.txt")
        self.home = helpers.mkdtemp("fwx-walk-home-")
        self.browsers = helpers.mkdtemp("fwx-walk-browsers-")
        if firefox:
            os.makedirs(os.path.join(self.browsers, "firefox-1569"))
        self.env = {"PATH": self.bin, "FAKE_LOG": self.log, "FAKE_DOCKER": self.docker,
                    "HOME": self.home, "PLAYWRIGHT_BROWSERS_PATH": self.browsers, "FWX_FACTORY_CONTAINER": "",
                    "FWX_WALK_OWNER_PID": str(os.getpid()),
                    "FWX_WALK_POLL_S": "0.05"}  # the cases are about what the walk does, not about how long it pauses between two looks (case_poll)
        self.started = []

    def fake(self, name):
        script(os.path.join(self.bin, name), FAKE % {"py": PY, "tail": TAILS[name]})

    def drop(self, name):
        os.remove(os.path.join(self.bin, name))

    def calls(self, prog=None):
        if not os.path.exists(self.log):
            return []
        recs = [json.loads(line) for line in open(self.log, encoding="utf-8") if line.strip()]
        return [r for r in recs if prog is None or r["prog"] == prog]

    def clear(self):
        for f in (self.log, self.log + ".planted"):
            if os.path.exists(f):
                os.remove(f)

    def up(self, R, *extra, part=1, rnd=1, env=None, tramos=None):
        args = ["walk", "start", "--dir", self.run_dir_root, "--part", str(part), "--round", str(rnd), "--repo", self.repo]
        if tramos:
            args += ["--tramos", str(tramos)]
        r = R(self.repo, *args, *extra, env=dict(self.env, **(env or {})))
        return r, obj(r.stdout)

    def walk(self, R, *args, env=None):
        return R(self.repo, *walk_words(args), env=dict(self.env, **(env or {})))

    def stop(self):
        """Kill what `up` left behind, whatever the case did."""
        for pf in [self.pidfile]:
            for p in (open(pf).read().split() if os.path.exists(pf) else []):
                try:
                    os.kill(int(p), 15)
                except OSError:
                    pass
            if os.path.exists(pf):
                os.remove(pf)  # a second stop() (stop_scenes) must not signal a pid the system has given to something else


def obj(text):
    try:
        v = json.loads(text.strip().splitlines()[-1]) if text.strip() else None
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def jfile(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def case_url_guard(R, S):
    """Control 1."""
    sc = Scene()
    try:
        app = json.dumps({"up": "python3 up.py %d %s fail" % (sc.port, sc.pidfile), "run": "", "down": "true", "url": URL_OFF})
        r, o = sc.up(R, "--app", app)
        S.eq("url guard: up with %s: exit" % URL_OFF, r.returncode, 2)
        S.ok("url guard: up with %s: exit 2 naming the URL" % URL_OFF, URL_OFF in r.stderr, r.stderr)
        S.ok("url guard: the app's up was not run", not os.path.exists(os.path.join(sc.repo, "up-ran")))
        for url in ("http://x.localhost:3000", "http://[::1]:3000", "http://localhost:3000"):
            sc.clear()
            app = json.dumps({"up": "python3 up.py %d %s fail" % (sc.port, sc.pidfile), "run": "", "down": "true", "url": url})
            r, o = sc.up(R, "--app", app)
            S.ok("url guard: %s is local, so up is run (and fails in the toy)" % url,
                 r.returncode == 1 and os.path.exists(os.path.join(sc.repo, "up-ran")), "rc %d: %s" % (r.returncode, r.stderr))
        r, o = sc.up(R)
        S.ok("url guard: a local server arms", r.returncode == 0 and o and o.get("armed") is True, "rc %d %s %s" % (r.returncode, r.stdout, r.stderr))
    finally:
        sc.stop()


def case_probe(R, S):
    """Control 2."""
    sc = Scene()
    srv = subprocess.Popen([PY, "-m", "http.server", str(sc.port), "--bind", "127.0.0.1"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, cwd=sc.state)
    try:
        for _ in range(50):
            c = socket.socket()
            ok = c.connect_ex(("127.0.0.1", sc.port)) == 0
            c.close()
            if ok:
                break
            time.sleep(0.1)
        app = json.dumps({"up": "python3 up.py %d %s fail" % (sc.port, sc.pidfile), "run": "", "down": "true", "url": sc.url})
        r, o = sc.up(R, "--app", app)
        S.eq("probe: a server already answering: exit", r.returncode, 2)
        S.ok("probe: a server already answering: says so", "already answering before up" in r.stderr and sc.url in r.stderr, r.stderr)
        S.ok("probe: a server already answering: the app's up was not run", not os.path.exists(os.path.join(sc.repo, "up-ran")))
    finally:
        srv.terminate()
        srv.wait()
        sc.stop()


NS = """#!%(py)s
import os, sys
mode = os.environ["FAKE_NS"]
with open(os.path.join(os.environ["FAKE_NS_DIR"], "calls"), "a") as f:
    f.write(" ".join(sys.argv[1:5] + sys.argv[-1:]) + "\\n")
print("200" if mode == "always" or (mode == "after" and os.path.exists("up-ran")) else "error: refused")
"""


def case_run_prefix(R, S):
    """An app brought up through a `run` prefix lives where the prefix says (a private network), so `up` asks from there, never from
    the host. `fakens run --` stands for the prefix: it answers the probe from FAKE_NS (none: nothing answers there, always: the app is
    there, after: the app answers once `up` has run). Seen red on the code that asked from the host (FWX_WALK_WAIT_S=6 keeps the wait short):
      FAIL: run prefix: a host server the prefix cannot see: up armed: rc 2: fwx walk start: http://127.0.0.1:N is already answering before up: another app (or a run that was not closed) is there
      FAIL: run prefix: the app answers inside the prefix only after up: up armed: rc 1: fwx walk start: nothing answered at http://127.0.0.1:N within 6 s after up
      FAIL: run prefix: an app already answering inside the prefix: exit: got 1, want 2   (the host saw nothing, so the guard never bit)"""
    def scene(mode):
        sc = Scene(prefix="fakens run --")
        script(os.path.join(sc.bin, "fakens"), NS % {"py": PY})
        sc.env.update(FAKE_NS=mode, FAKE_NS_DIR=sc.state, FWX_WALK_WAIT_S="6")
        return sc
    nothing_up = "python3 -c \"open('up-ran', 'w').close()\""
    # a host server on the app's port that the prefix cannot see: not the app, so up arms (the pre-up check asks inside the prefix)
    sc = scene("none")
    srv = subprocess.Popen([PY, "-m", "http.server", str(sc.port), "--bind", "127.0.0.1"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, cwd=sc.state)
    try:
        for _ in range(50):
            c = socket.socket()
            ok = c.connect_ex(("127.0.0.1", sc.port)) == 0
            c.close()
            if ok:
                break
            time.sleep(0.1)
        app = json.dumps({"up": "python3 up.py %d %s" % (sc.port, sc.pidfile), "run": "fakens run --", "down": "true", "url": sc.url})
        # nothing answers inside the prefix, and up leaves nothing that answers there: the post-up wait must time out, not take the host server
        r, o = sc.up(R, "--app", app)
        S.ok("run prefix: a host server the prefix cannot see: up ran", os.path.exists(os.path.join(sc.repo, "up-ran")), "rc %d: %s" % (r.returncode, r.stderr))
        S.ok("run prefix: a host server is not the app: the wait asks inside the prefix too (exit 1, nothing answered)",
             r.returncode == 1 and "nothing answered at %s" % sc.url in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
    finally:
        srv.terminate()
        srv.wait()
        sc.stop()
    sc = scene("after")
    srv = subprocess.Popen([PY, "-m", "http.server", str(sc.port), "--bind", "127.0.0.1"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, cwd=sc.state)
    try:
        for _ in range(50):
            c = socket.socket()
            ok = c.connect_ex(("127.0.0.1", sc.port)) == 0
            c.close()
            if ok:
                break
            time.sleep(0.1)
        app = json.dumps({"up": nothing_up, "run": "fakens run --", "down": "true", "url": sc.url})
        r, o = sc.up(R, "--app", app)
        S.ok("run prefix: a host server the prefix cannot see: up armed", r.returncode == 0 and o and o.get("armed") is True,
             "rc %d: %s %s" % (r.returncode, r.stdout, r.stderr))
        got = open(os.path.join(sc.state, "calls")).read().splitlines() if os.path.exists(os.path.join(sc.state, "calls")) else []
        S.ok("run prefix: the probe went through the prefix, asking for the app's url, before and after up",
             [ln.split()[-1] for ln in got] == [sc.url] * 2 and all(ln.startswith("run -- python3 -c ") for ln in got), str(got)[:300])
        if o and o.get("run_dir"):
            sc.walk(R, "down", "--run", o["run_dir"])
    finally:
        srv.terminate()
        srv.wait()
        sc.stop()
    # the host port is free and the app answers inside the prefix only after up: up waits and arms
    sc = scene("after")
    try:
        app = json.dumps({"up": nothing_up, "run": "fakens run --", "down": "true", "url": sc.url})
        r, o = sc.up(R, "--app", app)
        S.ok("run prefix: the app answers inside the prefix only after up: up armed", r.returncode == 0 and o and o.get("armed") is True,
             "rc %d: %s %s" % (r.returncode, r.stdout, r.stderr))
        if o and o.get("run_dir"):
            sc.walk(R, "down", "--run", o["run_dir"])
    finally:
        sc.stop()
    # the guard still bites: something already answers inside the prefix's network
    sc = scene("always")
    try:
        app = json.dumps({"up": nothing_up, "run": "fakens run --", "down": "true", "url": sc.url})
        r, o = sc.up(R, "--app", app)
        S.eq("run prefix: an app already answering inside the prefix: exit", r.returncode, 2)
        S.ok("run prefix: an app already answering inside the prefix: says so", "already answering before up" in r.stderr and sc.url in r.stderr, r.stderr)
        S.ok("run prefix: an app already answering inside the prefix: up was not run", not os.path.exists(os.path.join(sc.repo, "up-ran")))
    finally:
        sc.stop()


def armed(sc, R, S, label, **kw):
    r, o = sc.up(R, **kw)
    if not S.ok("%s: up armed" % label, r.returncode == 0 and o and o.get("armed") is True, "rc %d: %s %s" % (r.returncode, r.stdout, r.stderr)):
        return None
    return o


def case_up(R, S):
    """What `up` leaves: run.json, the state file the app wrote, the capacity, the owner."""
    sc = Scene()
    try:
        o = armed(sc, R, S, "up, the base case")
        if not o:
            return
        rd = os.path.join(sc.run_dir_root, "ui-walk", "1-1")
        S.eq("up: run_dir", o.get("run_dir"), rd)
        S.eq("up: url", o.get("url"), sc.url)
        S.eq("up: capacity role", (o.get("capacity") or {}).get("role"), "ui-walker")
        S.eq("up: the quota is for two walkers per tramo, one tramo until the workflow knows them", (o.get("capacity") or {}).get("want"), 2)
        run = jfile(os.path.join(rd, "run.json")) or {}
        S.eq("up: run.json holds the url", run.get("url"), sc.url)
        S.eq("up: run.json holds one app", [a["url"] for a in run.get("apps", [])], [sc.url])
        env = [json.loads(line) for line in open(sc.pidfile + ".env")]
        S.eq("up: FWX_WALK_STATE", env[0].get("FWX_WALK_STATE"), os.path.join(rd, "demo-state.json"))
        S.ok("up: the app wrote the demo session where it was told", os.path.exists(os.path.join(rd, "demo-state.json")))
        S.ok("up: no FWX_WALK_NAME outside container mode", "FWX_WALK_NAME" not in env[0], str(env[0]))
        S.eq("up: the app's processes carry the run's mark", env[0].get("FWX_WALK_RUN"), run.get("namespace"))
        # a second up of the same part and round: the app answers now, so it is refused
        r2, _ = sc.up(R)
        S.ok("up: twice on one run is refused, the app answers", r2.returncode == 2 and "already answering" in r2.stderr, r2.stderr)
        r = sc.walk(R, "down", "--run", rd)
        S.eq("up: down", r.returncode, 0)
    finally:
        sc.stop()
    # an app whose up fails: exit 1 with the log's tail, nothing armed
    sc = Scene()
    try:
        app = json.dumps({"up": "python3 up.py %d %s fail" % (sc.port, sc.pidfile), "run": "", "down": "true", "url": sc.url})
        r, o = sc.up(R, "--app", app)
        S.ok("up: a failing up exits 1", r.returncode == 1 and "up failed" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
        S.ok("up: a failing up leaves no run.json", not os.path.exists(os.path.join(sc.run_dir_root, "ui-walk", "1-1", "run.json")))
    finally:
        sc.stop()


def case_ab_guard(R, S):
    """Control 3."""
    sc = Scene()
    try:
        o = armed(sc, R, S, "ab guard")
        if not o:
            return
        rd = o["run_dir"]
        ns = jfile(os.path.join(rd, "run.json"))["namespace"]

        def ab(*args):
            return sc.walk(R, "ab", "--run", rd, "w1", *args)
        sc.clear()
        # Leading valued flags (`--timeout 5000 ...`, `--state <path> ...`) shifted the command word out of `head`, and `eval --base64=` / `-b...`
        # skipped the base64 decoder. Seen red on master 7b560c1 before the fix:
        #   FAIL: ab guard: --state /tmp/fwx-walk-phase-etm6l4zu/ui-walk/1-1/s.json dashboard: exit: rc 0:
        #   FAIL: ab guard: --timeout 5000 --headers x read https://evil.example/: exit: rc 1: Unknown command: 5000
        #   FAIL: ab guard: --timeout 5000 dashboard: exit: rc 1: Unknown command: 5000
        #   FAIL: ab guard: eval --base64=ZmV0Y2goImh0dHBzOi8vZXZpbC5leGFtcGxlIik=: exit: rc 0:
        #   FAIL: ab guard: eval -bZmV0Y2goImh0dHBzOi8vZXZpbC5leGFtcGxlIik=: exit: rc 0:
        #   FAIL: ab guard: a refused call never reached the binary: got [{'prog': 'agent-browser', ...}], want []
        evil_b64 = base64.b64encode(b'fetch("https://evil.example")').decode()
        ok_b64 = base64.b64encode(b'1+1').decode()
        for args in (["--cdp", "9222", "snapshot"], ["--cdp=9222", "snapshot"], ["snapshot", "--cdp", "9222"], ["connect", "9222"],
                     ["--profile", "x", "open", sc.url], ["--auto-connect", "snapshot"], ["--headed", "open", sc.url], ["auth", "login", "x"],
                     ["--state", "/etc/passwd", "open", sc.url], ["--state", os.path.join(rd, "s.json"), "dashboard"],
                     ["--namespace", "other", "snapshot"], ["snapshot", "--namespace", "other"],
                     ["--session", "other", "snapshot"], ["--allowed-domains", "example.test", "snapshot"], ["batch", "open x"],
                     ["--timeout", "5000", "--headers", "x", "read", "https://evil.example/"], ["--timeout", "5000", "dashboard"],
                     ["--json", "--timeout", "5000", "read", "https://evil.example/"],
                     ["--json", "--timeout", "5000", "dashboard"],
                     ["--json", "--timeout", "5000", "--headers", "x", "read", "https://evil.example/"],
                     ["open", "https://a.example.test"], ["open", "a.example.test/x"], ["goto", "http://evil.example.test"],
                     ["tab", "new", "https://a.example.test"], ["open", "file:///etc/passwd"],
                     ["eval", "location = 'https://a.example.test/x'"], ["eval", "fetch(`https://a.example.test/x`)"],
                     ["eval", "--base64=" + evil_b64], ["eval", "-b" + evil_b64]):
            r = ab(*args)
            S.ok("ab guard: %s: exit" % " ".join(args), r.returncode == 2 and "fwx walk ab: refused" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        r = ab("--json", "--timeout", "5000", "read", "https://evil.example/")
        S.ok("ab guard: --json --timeout names the leading flag",
             r.returncode == 2 and "--timeout before the command word is refused" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        S.eq("ab guard: a refused call never reached the binary", sc.calls(), [])
        sc.clear()
        for args in (["snapshot", "-i"], ["open", sc.url + "/x"], ["fill", "@e1", "connect"], ["eval", "1+1"],
                     ["eval", "fetch('%s/api')" % sc.url], ["eval", "--base64=" + ok_b64], ["eval", "-b" + ok_b64],
                     ["--state", os.path.join(rd, "s.json"), "snapshot"]):
            sc.clear()
            r = ab(*args)
            calls = sc.calls("agent-browser")
            S.ok("ab guard: %s: accepted, exit" % " ".join(args), r.returncode == 0 and len(calls) >= 1, "rc %d: %s" % (r.returncode, r.stderr))
            last = calls[-1]["argv"] if calls else []
            for want in ("--namespace", ns, "--session", "w1", "--idle-timeout", "20m", "--screenshot-dir", "--args",
                         "--font-render-hinting=none", "--allowed-domains"):
                S.ok("ab guard: %s: carries %s" % (" ".join(args), want), want in last, str(last))
            S.ok("ab guard: %s: the user's words come last" % " ".join(args), last[-len(args):] == list(args), str(last))
        # the namespace is the run's, not the session's; the screenshots go where the run says
        run = jfile(os.path.join(rd, "run.json"))
        S.ok("ab guard: screenshots under the git common dir", run["shots"].startswith(
            os.path.join(sc.repo, ".git", "fwx", "walks")), run["shots"])
        # the child never sees an AGENT_BROWSER_ variable the walker exported
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w1", "snapshot", env={"AGENT_BROWSER_PROFILE": "/srv/profile"})
        S.ok("ab guard: AGENT_BROWSER_PROFILE from the caller is dropped", all("AGENT_BROWSER_PROFILE" not in c["env"] for c in sc.calls()),
             str(sc.calls()))
        # without --run the only open run of the repository is the one meant
        sc.clear()
        r = sc.walk(R, "ab", "w1", "snapshot")
        S.ok("ab guard: no --run, one open run: that run", r.returncode == 0 and ns in sc.calls("agent-browser")[-1]["argv"], "rc %d %s" % (r.returncode, r.stderr))
        # a missing binary is NOT RUN, not an error of the walk
        sc.drop("agent-browser")
        r = ab("snapshot")
        S.ok("ab guard: no agent-browser on the PATH: NOT RUN, NOT ARMED, exit 77", r.returncode == 77 and "NOT RUN, NOT ARMED: agent-browser missing" in r.stderr,
             "rc %d: %s" % (r.returncode, r.stderr))
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_ab_session(R, S):
    """What `ab` does around a session: the demo session by cookies, the init script at launch, `run` only on the launch."""
    sc = Scene(prefix="fakerig run --")
    try:
        o = armed(sc, R, S, "ab session")
        if not o:
            return
        rd = o["run_dir"]
        S.eq("ab session: run is the prefix", o.get("run"), "fakerig run --")
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/board")
        S.eq("ab session: arm-control exit", r.returncode, 0)
        # arm-control read the page in session w1 and closed it (case_arm_control_readback checks that); this case is about `ab`'s own session
        # handling, so it starts from no session even under the mutant that keeps one after `close`
        mark = os.path.join(rd, "sessions", "ab-w1")
        if os.path.exists(mark):
            os.remove(mark)
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w1", "open", sc.url + "/board")
        S.eq("ab session: first call exit", r.returncode, 0)
        recs = sc.calls()
        progs = [c["prog"] for c in recs]
        S.eq("ab session: only the call that launches the daemon goes through the rig prefix", progs,
             ["fakerig", "agent-browser", "agent-browser", "agent-browser", "agent-browser"])
        ab_calls = [c for c in recs if c["prog"] == "agent-browser"]
        S.eq("ab session: the first call is a cookie of the demo session, with the app's url", ab_calls[0]["argv"][-6:],
             ["cookies", "set", "sess", "s3cret", "--url", sc.url])
        S.eq("ab session: the second cookie follows", ab_calls[1]["argv"][-6:], ["cookies", "set", "last", "pwd", "--url", sc.url])
        S.eq("ab session: then the viewport, then the user's command", ab_calls[2]["argv"][-5:], ["set", "viewport", "1309", "818", "1.1"])
        S.ok("ab session: --init-script rides on the launch only", "--init-script" in ab_calls[0]["argv"] and all(
            "--init-script" not in c["argv"] for c in ab_calls[1:]), str([c["argv"] for c in ab_calls]))
        S.eq("ab session: the user's command last", ab_calls[-1]["argv"][-2:], ["open", sc.url + "/board"])
        sock = os.path.join(sc.home, ".agent-browser")
        S.eq("ab session: the calls after the launch find the daemon through the socket dir",
             [c["env"].get("AGENT_BROWSER_SOCKET_DIR") for c in ab_calls], [None, sock, sock, sock])
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w1", "snapshot", "-i")
        recs = sc.calls()
        S.eq("ab session: a later call is not wrapped and starts no cookies", [(c["prog"], c["argv"][-2:]) for c in recs],
             [("agent-browser", ["snapshot", "-i"])])
        S.eq("ab session: a later call carries the socket dir", recs[0]["env"].get("AGENT_BROWSER_SOCKET_DIR"), sock)
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w1", "close")
        S.eq("ab session: close exit", r.returncode, 0)
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w1", "snapshot")
        S.eq("ab session: after close the next call launches again (through the prefix)", sc.calls()[0]["prog"], "fakerig")
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w2", "snapshot")
        S.eq("ab session: another session launches on its own", sc.calls()[0]["prog"], "fakerig")
        S.ok("ab session: a walker session (w2) launches with the planted control", any("--init-script" in c["argv"] for c in sc.calls()), str(sc.calls()))
        # only the walkers carry the plant: a verifier (v1) launches without the init script, with the planted control armed all the same.
        # Seen red on the branch before it: FAIL: ab session: a verifier session (v1) launches without the planted control: [['run', '--', 'agent-browser', '--namespace'], ...
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "v1", "open", sc.url + "/board")
        S.eq("ab session: a verifier session: exit", r.returncode, 0)
        S.ok("ab session: a verifier session (v1) launches without the planted control",
             len(sc.calls()) > 1 and not any("--init-script" in c["argv"] for c in sc.calls()), str([c["argv"][:4] for c in sc.calls()]))
        # `close` of a session no agent opened (no mark): nothing to close, so no browser is launched just to close it, and it is not a failure.
        # Seen red on the branch before it: FAIL: ab session: close of a session never opened: no browser call: got ['fakerig', 'agent-browser', 'agent-browser', 'agent-browser'], want []
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w9", "close")
        S.eq("ab session: close of a session never opened: exit", r.returncode, 0)
        S.eq("ab session: close of a session never opened: no browser call", [c["prog"] for c in sc.calls()], [])
        S.ok("ab session: and it leaves no session mark", not os.path.exists(os.path.join(rd, "sessions", "ab-w9")))
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w9", "close", "--all")
        S.ok("ab session: close --all is not a no-op (it reaches the other sessions of the run)",
             r.returncode == 0 and any(c["argv"][-2:] == ["close", "--all"] for c in sc.calls()), "rc %d %s" % (r.returncode, [c["argv"][-2:] for c in sc.calls()]))
        r = sc.walk(R, "ab", "--run", rd, "bad name", "snapshot")
        S.eq("ab session: a session name with a space is refused", r.returncode, 2)
        sc.clear()
        r = sc.walk(R, "down", "--run", rd)
        S.ok("ab session: down closes the namespace through the socket dir", any(
            c["argv"][-2:] == ["close", "--all"] and c["env"].get("AGENT_BROWSER_SOCKET_DIR") == sock for c in sc.calls("agent-browser")),
             str(sc.calls()))
    finally:
        sc.stop()


REFUSED_COMMANDS = ("inspect", "stream", "dashboard", "mcp", "plugin", "install", "upgrade", "doctor", "profiles")


def case_ab_commands(R, S):
    """`ab` refuses the agent-browser commands that open a window or a listener or reach outside the session (3.5 U3b).

    Seen red before the refusal existed (`ab inspect` and `ab stream enable` were passed to the binary):
      FAIL: ab commands: inspect: exit 2 naming the word: rc 0:
      FAIL: ab commands: stream enable: exit 2 naming the word: rc 0:
      FAIL: ab commands: nothing refused reached the binary: got [{'prog': 'agent-browser', ...
    """
    sc = Scene()
    try:
        o = armed(sc, R, S, "ab commands")
        if not o:
            return
        rd = o["run_dir"]
        sc.clear()
        for args in (["inspect"], ["stream", "enable"], ["stream", "enable", "--port", "9999"], ["--json", "stream", "status"], ["dashboard", "start"],
                     ["mcp"], ["plugin", "add", "x"], ["install"], ["upgrade"], ["doctor", "--fix"], ["profiles"]):
            r = sc.walk(R, "ab", "--run", rd, "w1", *args)
            word = [a for a in args if not a.startswith("-")][0]
            S.ok("ab commands: %s: exit 2 naming the word" % " ".join(args),
                 r.returncode == 2 and "fwx walk ab: refused" in r.stderr and word in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        r = sc.walk(R, "ab", "--run", rd, "w1", "read", "https://a.example.test/x")
        S.ok("ab commands: read <url> outside the app: refused (the CLI fetches it, not the browser)", r.returncode == 2, "rc %d: %s" % (r.returncode, r.stderr))
        S.eq("ab commands: nothing refused reached the binary", sc.calls(), [])
        # the words a walker needs, and a refused word typed as text, still go through
        for args in (["snapshot"], ["screenshot"], ["console"], ["errors"], ["get", "text", "h1"], ["wait", "10"], ["fill", "@e1", "inspect"],
                     ["type", "@e1", "stream"], ["eval", "1+1"], ["record", "start", os.path.join(rd, "c.webm")], ["read"],
                     # words the real 0.41.1 accepts though its `--help` does not print them (the fake takes them too, so a test of the guards on
                     # them is possible; red before: `Unknown command: goto` from the fake):
                     ["goto", sc.url], ["navigate", sc.url], ["quit"], ["set", "geolocation", "1", "2"]):
            sc.clear()
            r = sc.walk(R, "ab", "--run", rd, "w1", *args)
            S.ok("ab commands: %s: still accepted" % " ".join(args), r.returncode == 0 and sc.calls("agent-browser")
                 and sc.calls("agent-browser")[-1]["argv"][-len(args):] == list(args), "rc %d: %s" % (r.returncode, r.stderr))
        # A verifier session's `close` in a run with one app: no browser was opened, so it is a no-op with exit 0 (the workflow counts it as a
        # confirmed close and keeps the slot free). The container run with several apps refuses `v<k>` (see case_container; the session-to-app
        # assignment is a unit of its own), but this run is not affected.
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "v1", "close")
        S.ok("ab commands: a verifier session's close in a run with one app is a no-op, exit 0", r.returncode == 0 and sc.calls() == [], "rc %d: %s %s" % (r.returncode, r.stderr, sc.calls()))
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_ab_viewport(R, S):
    """The first call of a session sets the viewport the `pw` path uses, once (3.5 U3b).

    Seen red before the code existed (`ab` passed only cookies and the user's command to the binary):
      FAIL: ab viewport: the first open sets the viewport once: got 0, want 1
      FAIL: ab viewport: it comes before the user's command: ...
    """
    sc = Scene()
    try:
        o = armed(sc, R, S, "ab viewport")
        if not o:
            return
        rd = o["run_dir"]

        def sized(calls):
            return [c["argv"][c["argv"].index("viewport") - (c["argv"][c["argv"].index("viewport") - 1] == "set"):]
                    for c in calls if "viewport" in c["argv"]]
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w1", "open", sc.url + "/a")
        calls = sc.calls("agent-browser")
        S.eq("ab viewport: first open exit", r.returncode, 0)
        S.eq("ab viewport: the first open sets the viewport once, with the pw size and scale", sized(calls), [["set", "viewport", "1309", "818", "1.1"]])
        S.eq("ab viewport: it comes before the user's command, which is last", [c["argv"][-1] for c in calls][-1], sc.url + "/a")
        S.ok("ab viewport: it carries the session", all("w1" in c["argv"] for c in calls), str([c["argv"] for c in calls]))
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w1", "open", sc.url + "/b")
        S.eq("ab viewport: a second open of the same session does not repeat it", sized(sc.calls("agent-browser")), [])
        sc.clear()
        # (the real tool has no top-level `viewport`, the fake refuses it with exit 1: these two checks use `set viewport` and want exit 0, as the
        # review of PR 125 asked; before, they passed on calls the fake had rejected)
        r = sc.walk(R, "ab", "--run", rd, "w1", "set", "viewport", "1440", "900")
        S.eq("ab viewport: an explicit viewport is accepted", r.returncode, 0)
        S.eq("ab viewport: an explicit viewport is passed through untouched", [c["argv"][-4:] for c in sc.calls("agent-browser")],
             [["set", "viewport", "1440", "900"]])
        # a session whose first call is the caller's own viewport keeps only that one
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w2", "set", "viewport", "1440", "900")
        S.eq("ab viewport: a first call that is a viewport is accepted", r.returncode, 0)
        S.eq("ab viewport: a first call that is a viewport is not preceded by ours", sized(sc.calls("agent-browser")), [["set", "viewport", "1440", "900"]])
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w3", "set", "viewport", "800", "600")
        S.eq("ab viewport: `set viewport` as the first call likewise", sized(sc.calls("agent-browser")), [["set", "viewport", "800", "600"]])
        # another session sizes on its own
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w4", "open", sc.url + "/c")
        S.eq("ab viewport: another session is sized on its own", len(sized(sc.calls("agent-browser"))), 1)
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_run_empty(R, S):
    """Control 6."""
    sc = Scene(prefix="")
    try:
        r, o = sc.up(R)
        S.ok('run "": armed', r.returncode == 0 and o and o.get("armed") is True, r.stderr)
        S.ok('run "": run is the empty string, not an absent field', o is not None and o.get("run") == "", str(o))
        rd = (o or {}).get("run_dir")
        if not rd:
            return
        sc.clear()
        r = sc.walk(R, "ab", "--run", rd, "w1", "snapshot")
        calls = sc.calls()
        S.eq('run "": ab was called', [c["prog"] for c in calls], ["agent-browser"] * 4)
        S.eq('run "": ab runs in the repo', {c["cwd"] for c in calls}, {sc.repo})
        S.ok('run "": no socket dir without a prefix', all("AGENT_BROWSER_SOCKET_DIR" not in c["env"] for c in calls), str(calls))
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


BOUNDARY_URLS = ["http://localhost:3000/", "http://127.0.0.1:3000/x", "http://other.localhost:3000/", "http://sub.other.localhost/", "http://198.51.100.7:3000/",
                 "http://[::1]:3000/", "http://a.example.test/", "http://localhost.example.test/"]
NODE = shutil.which("node")


def pac_table(cfg, urls):
    """({url: True when the config's proxy-autoconfig script lets Firefox reach it directly}, why): the script run by node, with the host as
    Firefox passes it (no brackets round an IPv6 literal). (None, why) when the config has no such script, (None, "node") with no node."""
    prefs = cfg.get("browser", {}).get("launchOptions", {}).get("firefoxUserPrefs") or {}
    src = prefs.get("network.proxy.autoconfig_url") or ""
    if prefs.get("network.proxy.type") != 2 or not src.startswith("data:text/javascript,"):
        return None, "got no PAC: %r" % prefs
    if not NODE:
        return None, "node"
    js = unquote(src[len("data:text/javascript,"):]) + (
        "\nfor (const u of JSON.parse(process.argv[1])) console.log(JSON.stringify([u, FindProxyForURL(u, new URL(u).hostname.replace(/^\\[|\\]$/g, ''))]))")
    r = subprocess.run([NODE, "-e", js, json.dumps(urls)], capture_output=True, text=True, timeout=30)
    if r.returncode:
        return None, "the script did not run: %s" % r.stderr[-200:]
    got = {u: v for u, v in (json.loads(line) for line in r.stdout.splitlines() if line.strip())}
    return {u: v == "DIRECT" for u, v in got.items()}, ""


def case_pw(R, S):
    sc = Scene(prefix="fakerig run --")
    try:
        o = armed(sc, R, S, "pw")
        if not o:
            return
        rd = o["run_dir"]
        ns = jfile(os.path.join(rd, "run.json"))["namespace"]
        sc.clear()
        r = sc.walk(R, "pw", "--run", rd, "w1", "open", sc.url)
        S.eq("pw: open exit", r.returncode, 0)
        recs = sc.calls()
        S.eq("pw: open goes through the rig prefix, once", [c["prog"] for c in recs], ["fakerig", "npx"])
        argv = recs[-1]["argv"]
        S.eq("pw: offline, no install, the pinned CLI", argv[:3], ["--offline", "--no-install", "@playwright/cli@0.1.23"])
        S.ok("pw: the session is the run's", "-s=%s-w1" % ns in argv, str(argv))
        S.ok("pw: Firefox from the run's config", argv[-4:-2] == ["--browser", "firefox"] and argv[-2] == "--config", str(argv))
        cfg = jfile(argv[-1]) or {}
        # The Firefox context starts logged in like `ab` does: the app's own storageState (the file its `up` left) is the context's. Seen red
        # on the base (the context had the viewport only, so a Firefox walker met the login screen):
        #   FAIL: pw: the config is Firefox, headless, 1309x818 at 1.1, with the demo session: got (..., {'viewport': {...}, 'deviceScaleFactor': 1.1}), want (..., {..., 'storageState': '<run>/demo-state.json'})
        S.eq("pw: the config is Firefox, headless, 1309x818 at 1.1, with the demo session", (
            cfg.get("browser", {}).get("browserName"), cfg.get("browser", {}).get("launchOptions", {}).get("headless"),
            cfg.get("browser", {}).get("contextOptions")),
             ("firefox", True, {"viewport": {"width": 1309, "height": 818}, "deviceScaleFactor": 1.1, "storageState": os.path.join(rd, "demo-state.json")}))
        # Firefox has no counterpart of `ab`'s --allowed-domains (Playwright's origin filter is no boundary and blind to redirects), so the
        # config carries a proxy-autoconfig script (a `data:` URL, Firefox's own `network.proxy.autoconfig_url`) that lets the app's hosts
        # through (exact host names, as `--allowed-domains` does) and sends every other host to a proxy nothing listens on: a link or a
        # redirect out of the app is refused by the browser. Measured live on toy pages (Playwright Firefox 158 through @playwright/cli
        # 0.1.23): with no rule a 302 to another host was followed and that server answered; with a static proxy and `bypass=localhost` a
        # redirect to `other.localhost` was still followed (the bypass matches the suffix); with the script it is refused
        # (`NS_ERROR_PROXY_CONNECTION_REFUSED`), as are another loopback address and every other name, while the app's own hosts load.
        # Seen red on the base (PR 103 review threads, "Enforce the local-app boundary for Firefox" and the review of PR 125; no rule, then a
        # static proxy that let `*.localhost` through):
        #   FAIL: pw: the config carries a proxy-autoconfig script for the app's hosts: got no PAC: {}
        hosts = (jfile(os.path.join(rd, "run.json")) or {}).get("hosts")
        S.ok("pw: the run has the app's hosts to let through", bool(hosts) and "127.0.0.1" in hosts, repr(hosts))
        # the same table of URLs through both browsers' guards: `ab` by `fwx walk ab open` (its arg guard, and --allowed-domains = the hosts)
        # and `pw` by the script the config carries, run by node; they must agree on every URL
        ab_allowed = {}
        for u in BOUNDARY_URLS:
            sc.clear()
            ab_allowed[u] = sc.walk(R, "ab", "--run", rd, "w1", "open", u).returncode == 0
        S.ok("pw/ab boundary: the table has urls of both kinds", True in ab_allowed.values() and False in ab_allowed.values(), repr(ab_allowed))
        S.eq("pw/ab boundary: `ab` lets through only the app's hosts, exact", {u for u, ok in ab_allowed.items() if ok},
             {u for u in BOUNDARY_URLS if urlsplit(u).hostname in (hosts or [])})
        pw_allowed, why = pac_table(cfg, BOUNDARY_URLS)
        if why == "node":
            print("NOT RUN, NOT ARMED: node is not on the PATH: the Firefox boundary table was not checked")
        else:
            S.ok("pw: the config carries a proxy-autoconfig script for the app's hosts", pw_allowed is not None, why)
            S.eq("pw/ab boundary: Firefox and Chromium refuse the same urls (the sink for the rest)", pw_allowed, ab_allowed)
        first_cfg = argv[-1]
        # an app that left no session file (the state is only a path until `up` writes it): no storageState, the launch still works
        os.remove(os.path.join(rd, "demo-state.json"))
        sc.clear()
        S.eq("pw: no session file: open exit", sc.walk(R, "pw", "--run", rd, "w2", "open", sc.url).returncode, 0)
        # Two sessions opened one after the other each name their own config file: with one shared `pw.config.json` a container run's second
        # open could overwrite the first's before the CLI read it, and the first browser would load the second app's demo session.
        # Seen red on the base (PR 103 review thread, "Use a separate Playwright configuration file for each session"):
        #   FAIL: pw: a second session's config is its own file and leaves the first's alone: got (False, False), want (True, True)
        second_cfg = sc.calls("npx")[-1]["argv"][-1]
        S.eq("pw: a second session's config is its own file and leaves the first's alone", (
            first_cfg != second_cfg, "storageState" in (((jfile(first_cfg) or {}).get("browser") or {}).get("contextOptions") or {})), (True, True))
        # the boundary is the run's, not a walker's: a verifier's Firefox session (`v*`) is held to it too (a mutant that set it only for `w*`
        # sessions passed every check of the first version of this case)
        sc.clear()
        S.eq("pw: a verifier's session opens", sc.walk(R, "pw", "--run", rd, "v1", "open", sc.url).returncode, 0)
        vcfg = jfile(sc.calls("npx")[-1]["argv"][-1]) or {}
        S.ok("pw: a verifier's session (v1) has the same boundary as a walker's", vcfg.get("browser", {}).get("launchOptions", {}).get("firefoxUserPrefs") ==
             cfg.get("browser", {}).get("launchOptions", {}).get("firefoxUserPrefs") and bool(vcfg.get("browser", {}).get("launchOptions", {}).get("firefoxUserPrefs")), repr(vcfg))
        S.ok("pw: no session file: the context has no storageState (Playwright would refuse a missing file)",
             "storageState" not in ((jfile(sc.calls("npx")[-1]["argv"][-1]) or {}).get("browser", {}).get("contextOptions") or {}), str(sc.calls("npx")[-1]["argv"]))
        sc.clear()
        sc.walk(R, "pw", "--run", rd, "w1", "snapshot")
        S.eq("pw: a later call is not wrapped", [c["prog"] for c in sc.calls()], ["npx"])
        sc.clear()
        r = sc.walk(R, "pw", "--run", rd, "w1", "goto", "https://a.example.test")
        S.ok("pw: an outside url is refused", r.returncode == 2 and sc.calls() == [], "rc %d %s" % (r.returncode, r.stderr))
        r = sc.walk(R, "pw", "--run", rd, "w1", "open", sc.url, "--browser", "chromium")
        S.ok("pw: the browser is not the caller's to choose", r.returncode == 2 and sc.calls() == [], "rc %d %s" % (r.returncode, r.stderr))
        shutil.rmtree(os.path.join(sc.browsers, "firefox-1569"))
        r = sc.walk(R, "pw", "--run", rd, "w2", "open", sc.url)
        S.ok("pw: no Firefox: NOT RUN, NOT ARMED: Playwright Firefox missing", r.returncode == 77 and
             "NOT RUN, NOT ARMED: Playwright Firefox missing" in r.stderr and sc.calls() == [], "rc %d %s" % (r.returncode, r.stderr))
        os.makedirs(os.path.join(sc.browsers, "firefox-1569"))
        sc.clear()
        sc.walk(R, "down", "--run", rd)
        S.ok("pw: down closes the Playwright session it opened", any(c["prog"] == "npx" and "close" in c["argv"] and "-s=%s-w1" % ns in c["argv"]
                                                                      for c in sc.calls()), str(sc.calls()))
    finally:
        sc.stop()


def case_hygiene(R, S):
    """3.5 acceptance, second pass, D8 and D9: what a walk leaves behind, and where its captures go. A toy HOME (Scene.home) holds
    agent-browser's namespaces folder, so nothing reads the real one.
    Red before the change (python3 tests/test_walk.py, the code of f8a3082):
      FAIL: hygiene pw: the config's outputDir is the run's captures folder: got None, want '.../fwx/walks/<ns>/shots'
      FAIL: hygiene pw: a later call runs in the captures folder, not in the project: got '<repo>', want '<shots>'
      FAIL: hygiene capture path: ab screenshot /tmp/v1b.png: exit: got 0, want 2   (and the same for pw --filename and --filename=)
      FAIL: hygiene down: the target files of the namespace are gone: got ['a.target', 'b.target'], want []"""
    sc = Scene()
    try:
        o = armed(sc, R, S, "hygiene")
        if not o:
            return
        rd = o["run_dir"]
        run = jfile(os.path.join(rd, "run.json"))
        ns, shots = run["namespace"], run["shots"]
        # D9: Playwright's CLI keeps its files in the captures folder (outputDir), and runs there
        sc.clear()
        S.eq("hygiene pw: open exit", sc.walk(R, "pw", "--run", rd, "w1", "open", sc.url).returncode, 0)
        argv = sc.calls("npx")[-1]["argv"]
        S.eq("hygiene pw: the config's outputDir is the run's captures folder", (jfile(argv[-1]) or {}).get("outputDir"), shots)
        sc.clear()
        sc.walk(R, "pw", "--run", rd, "w1", "snapshot")
        S.eq("hygiene pw: a later call runs in the captures folder, not in the project", os.path.realpath(sc.calls("npx")[-1]["cwd"]), os.path.realpath(shots))
        # D8: no capture goes to a temp folder
        for label, tool, args in (("ab screenshot /tmp/v1b.png", "ab", ["screenshot", "/tmp/v1b.png"]),
                                  ("ab screenshot @e1 /tmp/v1b.png", "ab", ["screenshot", "@e1", "/tmp/v1b.png"]),
                                  ("ab screenshot /dev/shm/v.png", "ab", ["screenshot", "/dev/shm/v.png"]),
                                  ("pw screenshot --filename /tmp/v1b.png", "pw", ["screenshot", "--filename", "/tmp/v1b.png"]),
                                  ("pw screenshot --filename=/tmp/v1b.png", "pw", ["screenshot", "--filename=/tmp/v1b.png"])):
            sc.clear()
            r = sc.walk(R, tool, "--run", rd, "w1", *args)
            S.ok("hygiene capture path: %s: exit 2, nothing run, says where the capture goes" % label,
                 r.returncode == 2 and sc.calls() == [] and "temp folder" in r.stderr and shots in r.stderr, "rc %d %s calls %s" % (r.returncode, r.stderr, sc.calls()))
        for label, tool, args in (("ab screenshot (no path)", "ab", ["screenshot"]),
                                  ("ab screenshot @e1 in the captures folder", "ab", ["screenshot", "@e1", os.path.join(shots, "a.png")]),
                                  ("ab screenshot in the walker's scratch folder", "ab", ["screenshot", os.path.join(rd, "w1-scratch", "a.png")]),
                                  ("ab screenshot a path outside any temp folder", "ab", ["screenshot", "/srv/profile/a.png"]),  # not the toy repo: it is itself under /tmp
                                  ("ab fill with a /tmp word (typed text, not a path)", "ab", ["fill", "@e1", "/tmp/v1b.png"]),
                                  ("pw screenshot (no filename)", "pw", ["screenshot"]),
                                  ("pw screenshot --filename in the captures folder", "pw", ["screenshot", "--filename", os.path.join(shots, "a.png")]),
                                  ("pw screenshot --filename relative", "pw", ["screenshot", "--filename", "a.png"])):
            sc.clear()
            r = sc.walk(R, tool, "--run", rd, "w1", *args)
            S.ok("hygiene capture path: %s: runs" % label, r.returncode == 0 and len(sc.calls()) >= 1, "rc %d %s" % (r.returncode, r.stderr))
        # D9: down removes the *.target files of this namespace only
        base = os.path.join(sc.home, ".agent-browser", "namespaces")
        mine, other = os.path.join(base, ns, "run"), os.path.join(base, "another-walk", "run")
        for d, names in ((mine, ("a.target", "b.target")), (other, ("c.target",))):
            os.makedirs(d)
            for n in names:
                open(os.path.join(d, n), "w").close()
        r = sc.walk(R, "down", "--run", rd)
        S.eq("hygiene down: exit", r.returncode, 0)
        S.eq("hygiene down: the target files of the namespace are gone", sorted(os.listdir(mine)) if os.path.isdir(mine) else [], [])
        S.eq("hygiene down: another walk's target file stays", os.listdir(other), ["c.target"])
        steps = (jfile(os.path.join(rd, "down.json")) or {}).get("steps", [])
        S.eq("hygiene down: down.json says how many it removed", [x.get("removed") for x in steps if "target" in x.get("step", "")], [2])
    finally:
        sc.stop()


def case_arm_control(R, S):
    sc = Scene()
    try:
        o = armed(sc, R, S, "arm-control")
        if not o:
            return
        rd = o["run_dir"]
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", "https://a.example.test/board")
        S.eq("arm-control: a screen outside the app is refused", r.returncode, 2)
        S.ok("arm-control: nothing written for it", not os.path.exists(os.path.join(rd, "control.json")))
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/board")
        S.eq("arm-control: exit", r.returncode, 0)
        c = jfile(os.path.join(rd, "control.json")) or {}
        S.eq("arm-control: control.json names the screen", c.get("screen"), sc.url + "/board")
        S.eq("arm-control: and its path", c.get("path"), "/board")
        script_text = open(c.get("script", os.devnull), encoding="utf-8").read() if c.get("script") else ""
        S.ok("arm-control: the init script acts on that route only", '"/board"' in script_text and "location.pathname" in script_text, script_text[:200])
        S.ok("arm-control: with a MutationObserver that watches no attribute",
             "MutationObserver" in script_text and "attributes" not in script_text, script_text[:300])
        S.ok("arm-control: the main title takes the body's size and weight",
             "font-size" in script_text and "font-weight" in script_text and "h1" in script_text, script_text[:300])
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_arm_control_readback(R, S):
    """D14: the control is proved visible on the screen it is armed on, or the arming fails. Seen red on the branch before the read-back
    (arm-control wrote control.json without opening the page; the lines below are that run, FAKE_READ naming what the page holds):
      FAIL: arm-control read-back: control.json records both readings: got [None, None], want [{'font-size': '24px', 'font-weight': '700'}, {'font-size': '16px', 'font-weight': '400'}]
      FAIL: arm-control read-back: reads, plants (the init script's code), reads again: []
      FAIL: arm-control read-back: the probe session is closed last (the walkers launch their own): got [], want ['close']
      FAIL: arm-control read-back: the title already has the planted style: exit: got 0, want 1
      FAIL: arm-control read-back: the title already has the planted style: says no visible change, and where: rc 0:
      FAIL: arm-control read-back: a failed arming leaves no control.json (an old plant is not kept)
      FAIL: arm-control read-back: no title on the screen: exit: got 0, want 1
      FAIL: arm-control read-back: no title on the screen: says target not found, and where: rc 0:
    (a) is the positive control of (b) and (c): the same call, the same fake, only what the page holds differs."""
    def scene(read, quote=False):
        sc = Scene()
        sc.env.update(FAKE_READ=read, FWX_WALK_CONTROL_WAIT_S="1")
        if quote:
            sc.env["FAKE_QUOTE"] = "1"
        return sc
    screen = "/board"
    # (a) the target is there and the plant changes its computed style: armed, both readings recorded, the browser left closed
    sc = scene("changes")
    try:
        o = armed(sc, R, S, "arm-control read-back")
        if not o:
            return
        rd = o["run_dir"]
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen)
        S.eq("arm-control read-back: the plant changes the style: exit", r.returncode, 0)
        c = jfile(os.path.join(rd, "control.json")) or {}
        rb = c.get("readback") or {}
        S.eq("arm-control read-back: control.json records both readings", [rb.get("before"), rb.get("after")],
             [{"font-size": "24px", "font-weight": "700"}, {"font-size": "16px", "font-weight": "400"}])
        S.ok("arm-control read-back: and the selector they were read from", "h1" in str(rb.get("selector")), str(rb))
        S.eq("arm-control read-back: the boxes are recorded beside the styles", rb.get("box"),
             {"before": {"width": 300, "height": 40}, "after": {"width": 300, "height": 30}})
        calls = [x["argv"] for x in sc.calls("agent-browser")]
        reads = [i for i, a in enumerate(calls) if "eval" in a and "fwx:" in a[-1]]
        inits = [i for i, a in enumerate(calls) if "--init-script" in a]
        # F-3 (the plant went to the page by an eval of its code, not by the launch the walkers' sessions use). Seen red on the base:
        #   FAIL: arm-control read-back: reads without the plant, then in a session launched with the plant (the walkers' launch path): reads [2, 4], launches with --init-script []
        S.ok("arm-control read-back: reads without the plant, then in a session launched with the plant (the walkers' launch path)",
             len(reads) == 2 and len(inits) == 1 and reads[0] < inits[0] < reads[1], "reads %r, launches with --init-script %r" % (reads, inits))
        S.ok("arm-control read-back: the code is never run on the page by hand",
             not any("eval" in a and "MutationObserver" in a[-1] for a in calls), repr([a[-1][:40] for a in calls if "eval" in a]))
        ctl_script = c.get("script") or ""
        S.ok("arm-control read-back: the launch carries the init script control.json names, which holds the plant",
             len(inits) == 1 and ctl_script in calls[inits[0]] and "MutationObserver" in open(ctl_script, encoding="utf-8").read(), repr(calls[inits[0]][:6] if inits else None))
        S.eq("arm-control read-back: the probe session is closed last (the walkers launch their own)", [a[-1] for a in calls][-1:], ["close"])
        S.ok("arm-control read-back: and no session mark is left", not os.path.exists(os.path.join(rd, "sessions", "ab-w1")))
        # (b) the title already has the planted style: nothing a walker could see; refuses, and the earlier control.json does not survive
        sc.env["FAKE_READ"] = "same"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen)
        S.eq("arm-control read-back: the title already has the planted style: exit", r.returncode, 1)
        S.ok("arm-control read-back: the title already has the planted style: says no visible change, and where",
             "no visible change" in r.stderr and sc.url + screen in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        S.eq("arm-control read-back: the title already has the planted style: one line", len(r.stderr.strip().splitlines()), 1)
        out = obj(r.stdout) or {}
        S.ok("arm-control read-back: and the same reason on stdout as {armed: false} (the workflow's runner hands back stdout only)",
             out.get("armed") is False and "no visible change" in str(out.get("reason")), r.stdout)
        S.ok("arm-control read-back: a failed arming leaves no control.json (an old plant is not kept)", not os.path.exists(os.path.join(rd, "control.json")))
        # (c) no title on the screen
        sc.env["FAKE_READ"] = "missing"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen)
        S.eq("arm-control read-back: no title on the screen: exit", r.returncode, 1)
        S.ok("arm-control read-back: no title on the screen: says target not found, and where, before any plant is launched",
             "target not found" in r.stderr and sc.url + screen in r.stderr and "fresh walker session" not in r.stderr
             and not any("--init-script" in x["argv"] for x in sc.calls("agent-browser")), "rc %d: %s" % (r.returncode, r.stderr))
        S.ok("arm-control read-back: no title on the screen: nothing written", not os.path.exists(os.path.join(rd, "control.json")))
        # (d) the layout is what counts: a plant that changes the style and leaves the title's box as it was (a weight 500 title already at the
        # body's size) is refused, with both boxes in the reason. Seen red on the branch before it (the read-back compared styles):
        #   FAIL: arm-control read-back: a weight-only change that leaves the box as it was: exit: got 0, want 1
        #   FAIL: arm-control read-back: a box that grew 10 px arms it (the default is 1 px): exit: got 1, want 0   (same style, wider box)
        #   FAIL: arm-control read-back: a 10 px change with FWX_WALK_CONTROL_MIN_BOX_PX=10: armed: got 1, want 0
        #   FAIL: arm-control read-back: the boxes are recorded beside the styles: got None, want {'before': {'width': 300, 'height': 40}, 'after': {'width': 300, 'height': 30}}
        sc.env["FAKE_READ"] = "weight"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen)
        S.eq("arm-control read-back: a weight-only change that leaves the box as it was: exit", r.returncode, 1)
        S.ok("arm-control read-back: and the reason says no visible change, where, and both boxes",
             "no visible change" in r.stderr and sc.url + screen in r.stderr and r.stderr.count("300x30") == 2 and len(r.stderr.strip().splitlines()) == 1, r.stderr)
        S.ok("arm-control read-back: and nothing is written", not os.path.exists(os.path.join(rd, "control.json")))
        # (e) a box that changes by the constant (default 1 px, so any change) arms it, both boxes recorded
        sc.env["FAKE_READ"] = "grow10"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen)
        S.eq("arm-control read-back: a box that grew 10 px arms it (the default is 1 px): exit", r.returncode, 0)
        rb = (jfile(os.path.join(rd, "control.json")) or {}).get("readback") or {}
        S.eq("arm-control read-back: the boxes are recorded beside the styles", rb.get("box"),
             {"before": {"width": 300, "height": 30}, "after": {"width": 310, "height": 30}})
        S.eq("arm-control read-back: and the number the change was measured against", rb.get("min_box_px"), 1)
        # (f) the number is one constant read from the environment: 50 refuses the same 10 px, 10 still arms it (at least, not more than)
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen, env={"FWX_WALK_CONTROL_MIN_BOX_PX": "50"})
        S.eq("arm-control read-back: a 10 px change with FWX_WALK_CONTROL_MIN_BOX_PX=50: exit", r.returncode, 1)
        S.ok("arm-control read-back: and the reason names the number and both boxes",
             "no visible change" in r.stderr and "50" in r.stderr and "300x30" in r.stderr and "310x30" in r.stderr, r.stderr)
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen, env={"FWX_WALK_CONTROL_MIN_BOX_PX": "10"})
        S.eq("arm-control read-back: a 10 px change with FWX_WALK_CONTROL_MIN_BOX_PX=10: armed", r.returncode, 0)
        S.eq("arm-control read-back: and the number recorded is the one in force", ((jfile(os.path.join(rd, "control.json")) or {}).get("readback") or {}).get("min_box_px"), 10)
        # a string result may come back quoted
        sc.env.update(FAKE_READ="changes", FAKE_QUOTE="1")
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + screen)
        S.eq("arm-control read-back: a quoted answer is read too: exit", r.returncode, 0)
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_down_count(R, S):
    """Control 4."""
    sc = Scene()
    sleeper = None
    try:
        o = armed(sc, R, S, "down")
        if not o:
            return
        rd = o["run_dir"]
        ns = jfile(os.path.join(rd, "run.json"))["namespace"]
        sleeper = subprocess.Popen([SLEEP, "300"], env=dict(os.environ, FWX_WALK_RUN=ns), stdout=subprocess.DEVNULL)
        r = sc.walk(R, "down", "--run", rd)
        d = obj(r.stdout) or {}
        S.eq("down: a process with the run's mark in its environment: exit", r.returncode, 1)
        S.ok("down: the process is named by its pid", str(sleeper.pid) in r.stdout + r.stderr, r.stdout + r.stderr)
        S.eq("down: down.json holds the pids left", [p.get("pid") for p in (jfile(os.path.join(rd, "down.json")) or {}).get("left", [])], [sleeper.pid])
        S.ok("down: it says how many it looked at", isinstance(d.get("looked"), int) and d["looked"] > 0, str(d))
        helpers.deliberate_kill("test_walk")
        sleeper.kill()
        sleeper.wait()
        sleeper = None
        r = sc.walk(R, "down", "--run", rd)
        d = obj(r.stdout) or {}
        S.eq("down: without it: exit", r.returncode, 0)
        S.ok("down: without it: looked at N processes", "looked at" in r.stderr and " processes" in r.stderr and d.get("looked", 0) > 0 and d.get("left") == [],
             "%s %s" % (r.stderr, d))
        S.ok("down: the app's own down was run", os.path.exists(os.path.join(sc.repo, "down-ran")))
        S.ok("down: nothing answers at the url any more", not _answers(sc.port))
        # by the run's directory or by its namespace: both name the run
        r = sc.walk(R, "down", "--run", ns)
        S.eq("down: by namespace", r.returncode, 0)
        r = sc.walk(R, "down", "--run", "no-such-run")
        S.eq("down: a run nobody knows is exit 2", r.returncode, 2)
        # a failing down of the app is a failure of down
        helpers.write(sc.repo, "down.py", "import sys\nsys.exit(3)\n")
        r = sc.walk(R, "down", "--run", rd)
        S.ok("down: the app's down failing is exit 1", r.returncode == 1 and "down" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    finally:
        if sleeper:
            helpers.deliberate_kill("test_walk")
            sleeper.kill()
            sleeper.wait()
        sc.stop()


def _answers(port):
    c = socket.socket()
    c.settimeout(1)
    try:
        return c.connect_ex(("127.0.0.1", port)) == 0
    finally:
        c.close()


def case_off(R, S):
    """Control 5, and `up` without an app."""
    sc = Scene(ab=False)
    try:
        r, o = sc.up(R)
        S.ok("switch off: exit and JSON", r.returncode == 0 and bool(o) and o.get("armed") is False and "agent_browser" in o.get("reason", ""),
             "got (%d, %s) %s" % (r.returncode, o, r.stderr))
        S.ok("switch off: NOT RUN, NOT ARMED on stderr", "NOT RUN, NOT ARMED" in r.stderr, r.stderr)
        S.ok("switch off: the app's up was not run", not os.path.exists(os.path.join(sc.repo, "up-ran")))
    finally:
        sc.stop()
    sc = Scene(app=False)
    try:
        r, o = sc.up(R)
        S.ok("no app_run: NOT RUN, NOT ARMED, exit 0, armed false", r.returncode == 0 and o and o.get("armed") is False and
             "NOT RUN, NOT ARMED" in r.stderr and "app_run" in r.stderr, "got (%d, %s) %s" % (r.returncode, o, r.stderr))
        r, o = sc.up(R, "--app", json.dumps({"up": "x", "down": "y", "url": "http://localhost:1"}))
        S.ok("--app with a missing key: exit 2 naming it", r.returncode == 2 and "run" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    finally:
        sc.stop()


def case_container(R, S):
    """Control 7."""
    sc = Scene(container=True, url_tpl=None, limits={"ui-walker": 2})
    try:
        tpl = sc.url + "/{name}"
        app = {"up": "python3 up.py %d %s" % (sc.port, sc.pidfile), "run": "fakerig run --name {name} --", "down": "python3 down.py %s" % sc.pidfile,
               "url": tpl, "container": True}
        r, o = sc.up(R, "--app", json.dumps(app))
        if not S.ok("container: armed", r.returncode == 0 and o and o.get("armed") is True, "rc %d %s %s" % (r.returncode, r.stdout, r.stderr)):
            return
        rd = o["run_dir"]
        run = jfile(os.path.join(rd, "run.json")) or {}
        apps = run.get("apps", [])
        S.eq("container: 1 app for 2 walkers", len(apps), 2)
        if len(apps) != 2:
            return
        S.eq("container: capacity", ((o.get("capacity") or {}).get("allowed"), (o.get("capacity") or {}).get("container")), (2, True))
        envs = [json.loads(line) for line in open(sc.pidfile + ".env")]
        names = [e.get("FWX_WALK_NAME") for e in envs]
        ns = run["namespace"]
        S.eq("container: two ups with FWX_WALK_NAME <run>-w<k>", names, [ns + "-w1", ns + "-w2"])
        S.eq("container: each app has its own demo state", [e.get("FWX_WALK_STATE") for e in envs],
             [os.path.join(rd, "demo-state-w1.json"), os.path.join(rd, "demo-state-w2.json")])
        S.eq("container: the urls follow the names", [a["url"] for a in apps], [sc.url + "/" + ns + "-w1", sc.url + "/" + ns + "-w2"])
        S.eq("container: the run prefix follows the names", [a["run"] for a in apps], ["fakerig run --name %s-w%d --" % (ns, k) for k in (1, 2)])
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w2", "open", sc.url + "/" + ns + "-w2")
        recs = sc.calls()
        S.eq("container: ab w2 goes through the second app's prefix", [c["argv"][:3] for c in recs if c["prog"] == "fakerig"],
             [["run", "--name", ns + "-w2"]])
        cookie = [c["argv"] for c in recs if c["prog"] == "agent-browser"][0]
        S.eq("container: ab w2 uses the second app's url", cookie[-1], sc.url + "/" + ns + "-w2")
        r = sc.walk(R, "ab", "--run", rd, "w3", "snapshot")
        S.ok("container: a third walker has no app", r.returncode == 2 and "w3" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
        # What a container run with fewer apps than the workflow's sessions does today (the ui-walk workflow names sessions `w1`..`w5` and `v1`..):
        # a verifier session has no app either, so its every call, `close` included, exits 2. A run with one app (container false) takes any
        # session name: `ab session` and `pw` above use w2, w3 and v1 on it. The session-to-app assignment is its own unit; this pins both sides.
        r = sc.walk(R, "ab", "--run", rd, "v1", "close")
        S.ok("container: a verifier session has no app either, `close` included (known, left: the workflow's v<k> sessions need slot numbers)",
             r.returncode == 2 and "v1" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
        r = sc.walk(R, "ab", "--run", rd, "main", "snapshot")
        S.ok("container: a session that is not w<k> has no app", r.returncode == 2, "rc %d %s" % (r.returncode, r.stderr))
        # the toy up declared the two containers; its down does not remove them: `down` does, by exact name
        helpers.write(sc.state, "docker.txt", "%s-w1\n%s-w2\nother-%s-w1\nunrelated\n" % (ns, ns, ns))
        sc.clear()
        r = sc.walk(R, "down", "--run", rd)
        d = obj(r.stdout) or {}
        S.eq("container: down exit", r.returncode, 0)
        S.eq("container: down removed both by their exact names", [c["argv"] for c in sc.calls("docker") if c["argv"][:2] == ["rm", "-f"]],
             [["rm", "-f", ns + "-w1"], ["rm", "-f", ns + "-w2"]])
        S.eq("container: how many containers are left", (d.get("containers") or {}).get("left"), [])
        S.eq("container: the others are left alone", open(sc.docker).read().split(), ["other-%s-w1" % ns, "unrelated"])
        S.ok("container: the app's down ran once per app", len(open(os.path.join(sc.repo, "down-ran")).read().split()) == 2)
        # a container that docker cannot remove is a failure of down, and counted
        sc.fake("docker")
        script(os.path.join(sc.bin, "docker"), FAKE % {"py": PY, "tail": 'if sys.argv[1:2] == ["ps"]:\n    print(os.environ["FAKE_STUCK"])\nelse:\n    sys.exit(1)'})
        r = sc.walk(R, "down", "--run", rd, env={"FAKE_STUCK": ns + "-w1"})
        d = obj(r.stdout) or {}
        S.ok("container: a container still there after down: exit 1 and counted", r.returncode == 1 and (d.get("containers") or {}).get("left") == [ns + "-w1"],
             "rc %d %s" % (r.returncode, d))
        sc.drop("docker")
        r = sc.walk(R, "down", "--run", rd)
        S.ok("container: no docker to ask is exit 1, said", r.returncode == 1 and "docker" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    finally:
        sc.stop()
    # a cap of 0 is an error and starts nothing, never "no limit" (D90)
    sc = Scene(container=True, limits={"ui-walker": 0})
    try:
        r, o = sc.up(R)
        S.ok("container: a cap of 0: exit 2 naming the key, the app not started", r.returncode == 2 and "limits.per_project.ui-walker" in r.stderr and
             not os.path.exists(os.path.join(sc.repo, "up-ran")), "rc %d %s" % (r.returncode, r.stderr))
    finally:
        sc.stop()


def case_cap(R, S):
    """The quota of walkers is a number of the configuration, never measured, and `start` prints it for the workflow (D90): `capacity` is
    `{role, want, cap, allowed, container}` with `want` 2 per tramo (1 tramo unless --tramos), `cap` the configuration's number for the role
    ui-walker (`limits.per_project.ui-walker`, else `limits.default_cap.supervised`, 3) and `allowed` the smaller of the two. The keys
    `limits` used to carry are ignored, and a cap that is not a positive whole number refuses the run before the app starts.

    Red on master (the walk asked `fwx capacity`, which read /proc/meminfo; the toy has none now, so it could not answer):
      FAIL: cap: no limits in the file: the default cap of 3, two walkers for one tramo: got {'role': 'ui-walker', 'want': 2, 'allowed': 1, 'note': 'capacity unavailable (rc 1: ...): a quota of 1'}, want {...'cap': 3, 'allowed': 2...}
    """
    def shape(sc, *extra):
        r, o = sc.up(R, *extra)
        return r, o, (o or {}).get("capacity")
    sc = Scene()
    try:
        r, o, c = shape(sc)
        S.eq("cap: no limits in the file: the default cap of 3, two walkers for one tramo", c,
             {"role": "ui-walker", "want": 2, "cap": 3, "allowed": 2, "container": False})
        if o:
            rd = o["run_dir"]
            S.eq("cap: run.json carries the same", (jfile(os.path.join(rd, "run.json")) or {}).get("capacity"), c)
            sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()
    sc = Scene(limits={"ui-walker": 1})
    try:
        r, o, c = shape(sc)
        S.eq("cap: per_project.ui-walker 1: one walker", (c or {}).get("cap"), 1)
        S.eq("cap: per_project.ui-walker 1: allowed 1", (c or {}).get("allowed"), 1)
        if o:
            sc.walk(R, "down", "--run", o["run_dir"])
    finally:
        sc.stop()
    sc = Scene(limits={"ui-walker": 4})
    try:
        r, o, c = shape(sc, "--tramos", "3")
        S.eq("cap: three tramos want 6, the cap of 4 allows 4", ((c or {}).get("want"), (c or {}).get("cap"), (c or {}).get("allowed")), (6, 4, 4))
        if o:
            sc.walk(R, "down", "--run", o["run_dir"])
    finally:
        sc.stop()
    # the removed keys and `on: false` change nothing: the cap is read, and nothing reads the memory
    sc = Scene(limits_raw={"on": False, "ram_min_free_gb": 3, "ram_per_agent_mb": 512, "default_cap": {"supervised": 2, "unattended": 6}})
    try:
        r, o, c = shape(sc)
        S.ok("cap: a file with the removed limits keys starts, the cap is read (2) and `on: false` is no \"unlimited\"",
             r.returncode == 0 and (c or {}).get("cap") == 2 and (c or {}).get("allowed") == 2, "rc %d %s %s" % (r.returncode, c, r.stderr))
        if o:
            sc.walk(R, "down", "--run", o["run_dir"])
    finally:
        sc.stop()
    for what, raw in (("per_project 0", {"per_project": {"ui-walker": 0}}), ("default_cap null", {"default_cap": None}),
                      ("supervised 'many'", {"default_cap": {"supervised": "many"}})):
        sc = Scene(limits_raw=raw)
        try:
            r, o, c = shape(sc)
            S.ok("cap: %s: exit 2 naming the key, the app not started" % what, r.returncode == 2 and "limits." in r.stderr and not os.path.exists(os.path.join(sc.repo, "up-ran")),
                 "rc %d %s" % (r.returncode, r.stderr))
        finally:
            sc.stop()


FACTORY_CONST = 'FACTORY_UI_DIR = "/opt/fwx/ui"'


def case_factory(R, S):
    """Control 8: the case runs on a copy of the tree whose FACTORY_UI_DIR (the module's constant) is a toy folder."""
    ui = helpers.mkdtemp("fwx-walk-ui-")
    R = runner(copy_tree(R.root, (W, FACTORY_CONST, "FACTORY_UI_DIR = %r" % ui)))
    sc = Scene()
    try:
        job = helpers.mkdtemp("fwx-walk-job-")
        script(os.path.join(ui, "up"), "#!%s\nimport json, os, subprocess, sys\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui-up-ran'), 'a').write(os.environ.get('FWX_WALK_STATE', 'no-state') + '\\n')\n"
               "p = subprocess.Popen([sys.executable, '-m', 'http.server', '%d', '--bind', '127.0.0.1'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)\n"
               "open(%r, 'a').write(str(p.pid) + '\\n')\nprint('booting')\nprint(json.dumps({'url': %r}))\n" % (PY, sc.port, sc.pidfile, sc.url))
        script(os.path.join(ui, "down"), "#!%s\nimport os\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui-down-ran'), 'a').write('x\\n')\n"
               "import signal\nfor p in (open(%r).read().split() if os.path.exists(%r) else []):\n    os.kill(int(p), signal.SIGTERM)\nif os.path.exists(%r): os.remove(%r)\n" % (PY, sc.pidfile, sc.pidfile, sc.pidfile, sc.pidfile))
        r = sc.walk(R, "up", "--dir", job, "--part", "1", "--round", "1", "--repo", sc.repo, env={"FWX_FACTORY_CONTAINER": "1"})
        o = obj(r.stdout) or {}
        S.ok("factory: armed", r.returncode == 0 and o.get("armed") is True, "rc %d %s %s" % (r.returncode, r.stdout, r.stderr))
        S.ok("factory: the image's up was run", os.path.exists(os.path.join(ui, "ui-up-ran")), "the image's up never ran")
        S.ok("factory: host app_run used in container mode", not os.path.exists(os.path.join(sc.repo, "up-ran")), "the toy app_run up ran")
        S.eq("factory: the url is the last line of up", o.get("url"), sc.url)
        S.eq("factory: run dir outside the job dir", o.get("run_dir"), os.path.join(job, "ui-walk", "1-1"))
        S.eq("factory: the state file reaches the image's up", open(os.path.join(ui, "ui-up-ran")).read().strip(), os.path.join(job, "ui-walk", "1-1", "demo-state.json"))
        rd = o.get("run_dir")
        if rd:
            r = sc.walk(R, "down", "--run", rd, env={"FWX_FACTORY_CONTAINER": "1"})
            S.eq("factory: down exit", r.returncode, 0)
            S.ok("factory: down ran the image's down and not app_run's", os.path.exists(os.path.join(ui, "ui-down-ran")) and
                 not os.path.exists(os.path.join(sc.repo, "down-ran")), "image down ran: %s, host down ran: %s" % (
                     os.path.exists(os.path.join(ui, "ui-down-ran")), os.path.exists(os.path.join(sc.repo, "down-ran"))))
    finally:
        sc.stop()
    # an image whose up prints no url on its last line is not armed
    sc = Scene()
    try:
        job = helpers.mkdtemp("fwx-walk-job-")
        script(os.path.join(ui, "up"), "#!%s\nprint('no json here')\n" % PY)
        script(os.path.join(ui, "down"), "#!%s\n" % PY)
        r = sc.walk(R, "up", "--dir", job, "--part", "1", "--round", "1", "--repo", sc.repo, env={"FWX_FACTORY_CONTAINER": "1"})
        S.ok("factory: an up with no url on its last line: exit 1", r.returncode == 1 and "url" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    finally:
        sc.stop()


def case_findings(R, S):
    """Control 9."""
    rd = helpers.mkdtemp("fwx-walk-run-")

    def f(i, verdict, sev="major"):
        return {"id": i, "file": "src/a.ts", "line": 3, "claim": "claim " + i, "evidence": "e", "severity": sev, "screen": "/x", "verdict": verdict}
    helpers.write(rd, "verified-1.json", json.dumps([f("F1", "CONFIRMED"), f("F2", "PLAUSIBLE", "minor"), f("F4", "NOT REPRODUCED")]))
    helpers.write(rd, "verified-2.json", json.dumps({"findings": [f("F3", "CONTRADICTED", "cosmetic"), f("F5", "DUPLICATE")]}))
    r = runner_walk(R, "findings", "--run", rd)
    d = obj(r.stdout) or {}
    S.eq("findings: exit", r.returncode, 0)
    fix = jfile(os.path.join(rd, "fix.json")) or []
    con = jfile(os.path.join(rd, "contradicted.json")) or []
    S.eq("findings: contradicted finding in fix.json", [x["id"] for x in fix], ["F1", "F2"])
    S.eq("findings: contradicted.json", [x["id"] for x in con], ["F3"])
    S.eq("findings: the counts", d.get("counts"), {"confirmed": 1, "plausible": 1, "contradicted": 1, "dropped": 2})
    S.eq("findings: severity in the 3.4 words (blocker and major high, minor medium, cosmetic low)", [x["severity"] for x in fix] + [x["severity"] for x in con],
         ["high", "medium", "low"])
    S.eq("findings: the paths", (d.get("fix_file"), d.get("contradicted_file")), (os.path.join(rd, "fix.json"), os.path.join(rd, "contradicted.json")))
    # a second pass changes nothing it already wrote
    r = runner_walk(R, "findings", "--run", rd)
    S.eq("findings: twice", [x["id"] for x in jfile(os.path.join(rd, "fix.json"))], ["F1", "F2"])
    # nothing to read, a finding with no id, two with one id, an unknown verdict
    empty = helpers.mkdtemp("fwx-walk-run-")
    r = runner_walk(R, "findings", "--run", empty)
    S.ok("findings: no verified-*.json is exit 2 (looking at zero)", r.returncode == 2 and "verified" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    for label, body in (("no id", [{"verdict": "CONFIRMED"}]), ("a repeated id", [f("F1", "CONFIRMED"), f("F1", "PLAUSIBLE")]),
                        ("an unknown verdict", [f("F1", "MAYBE")])):
        bad = helpers.mkdtemp("fwx-walk-run-")
        helpers.write(bad, "verified-1.json", json.dumps(body))
        r = runner_walk(R, "findings", "--run", bad)
        S.ok("findings: %s is exit 2" % label, r.returncode == 2 and not os.path.exists(os.path.join(bad, "fix.json")), "rc %d %s" % (r.returncode, r.stderr))


def case_planted_captures(R, S):
    """A walker's `screenshot` taken on the control's route is a picture of the plant, whichever finding it is attached to later (review of
    PR 125: a finding filed under /billing can carry a picture of /settings). `fwx walk ab` notes the route at the moment of the capture:
    after a `screenshot` in a session that launched with the plant it asks the page for its url (`get url`) and lists the picture in
    `control-pictures.txt` when the route is the control's, or when the route cannot be read (a doubt is not a clean picture). The tool's own
    output goes through unchanged. Verifier sessions and runs with no control.json are not looked at. Seen red on the base:
      FAIL: planted captures: a walker's capture of the control's route is listed: got [], want ['<shots>/on-settings.png']"""
    sc = Scene()
    try:
        o = armed(sc, R, S, "planted captures")
        if not o:
            return
        rd = o["run_dir"]
        shots = jfile(os.path.join(rd, "run.json"))["shots"]
        listing = os.path.join(rd, "control-pictures.txt")

        def listed():
            return [ln for ln in open(listing, encoding="utf-8").read().splitlines() if ln] if os.path.exists(listing) else []

        def shoot(session, page, name, *path):
            pic = os.path.join(shots, name)
            return sc.walk(R, "ab", "--run", rd, session, "screenshot", *path, env={"FAKE_PAGE_URL": page, "FAKE_SHOT_PATH": pic}), pic
        r, _ = shoot("w1", sc.url + "/settings", "before-the-plant.png")
        S.eq("planted captures: no control.json, nothing is looked at", (r.returncode, listed(), [c["argv"][-2:] for c in sc.calls("agent-browser") if "url" in c["argv"]]), (0, [], []))
        sc.walk(R, "ab", "--run", rd, "w1", "close")
        helpers.write(rd, "init.js", "//")
        helpers.write(rd, "control.json", json.dumps({"screen": sc.url + "/settings", "path": "/settings", "script": os.path.join(rd, "init.js")}))
        sc.walk(R, "ab", "--run", rd, "w2", "close")
        r, pic = shoot("w2", sc.url + "/settings/", "on-settings.png")
        S.ok("planted captures: the tool's own output goes through", r.returncode == 0 and "Screenshot saved to " + pic in r.stdout, "rc %d %s" % (r.returncode, r.stdout))
        S.eq("planted captures: a walker's capture of the control's route is listed", listed(), [pic])
        r, _ = shoot("w2", sc.url + "/billing", "on-billing.png")
        S.eq("planted captures: a capture of another route is not", listed(), [pic])
        r, _ = shoot("v1", sc.url + "/settings", "verifier.png")
        S.eq("planted captures: a verifier's capture is not (its browser has no plant)", listed(), [pic])
        explicit = os.path.join(shots, "named.png")
        r, _ = shoot("w2", sc.url + "/settings?tab=2", "ignored.png", explicit)
        S.eq("planted captures: a capture with a path of the caller's is listed under that path", listed(), [pic, explicit])
        r, pic3 = shoot("w2", "", "unreadable.png")
        S.eq("planted captures: a page whose route cannot be read is listed (a doubt is not a clean picture)", listed(), [pic, explicit, pic3])
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_findings_control_pictures(R, S):
    """The planted control is restyled by an init script that every walker's browser loads, so a walker's screenshot of the control screen
    shows the shrunken title. A genuine finding the walkers filed on that screen carries such screenshots as its `evidence`, which `findings`
    copies to fix.json (the fixer) and `review-page` shows the owner as the `today` figure. `findings` leaves the pictures of the control's
    screen out of `evidence` (listing them in `evidence_dropped`) and keeps every other row and every text. Seen red on the base:
      FAIL: control pictures: a finding on the control's screen keeps no walker picture: got ['/.../walker-1.png', 'the title is cut off'], want ['the title is cut off']
      FAIL: control pictures: the owner's page shows no `today` picture of the control's screen: got ['today'], want []"""
    rd = helpers.mkdtemp("fwx-walk-run-")
    os.makedirs(os.path.join(rd, "shots"))
    pics = {n: os.path.join(rd, "shots", "walker-%s.png" % n) for n in ("1", "2", "3", "4", "5", "6", "7")}
    vpic = os.path.join(rd, "shots", "verifier-5.png")  # a verifier's own capture: its browser never carried the plant
    for p in list(pics.values()) + [vpic]:
        with open(p, "wb") as fh:
            fh.write(PNG)

    def f(i, screen, evidence, **kw):
        return dict({"id": i, "file": "src/a.ts", "line": 3, "claim": "claim " + i, "evidence": evidence, "severity": "major", "screen": screen,
                     "verdict": "CONFIRMED", "expected": "x", "type": "layout", "kind": "observed"}, **kw)
    rows = [f("T1-1", "/settings", [pics["1"], "the title is cut off"]), f("T1-2", "http://127.0.0.1:3000/settings/?tab=a", pics["2"]),
            f("T1-3", "/billing", [pics["3"]]), f("T1-4", "/settings", {"before": pics["4"], "note": "the title is cut off", "all": [pics["4"], "x"]}),
            f("T1-5", "/settings", [pics["5"]], evidence_verifier=[vpic]),
            # a finding filed under another route that carries a picture `fwx walk ab` listed as taken on the control's route (review of PR 125)
            f("T1-6", "/billing", [pics["6"], "seen from the billing page"]),
            # object evidence on another screen: its text and its picture reach the review item
            f("T1-7", "/billing", {"before": pics["7"], "note": "seven"})]
    helpers.write(rd, "control-pictures.txt", pics["6"] + "\n")
    helpers.write(rd, "verified-T1.json", json.dumps({"findings": rows}))
    helpers.write(rd, "control.json", json.dumps({"screen": "http://127.0.0.1:3000/settings", "path": "/settings", "script": os.path.join(rd, "init.js")}))
    r = runner_walk(R, "findings", "--run", rd)
    S.eq("control pictures: exit", r.returncode, 0)
    fix = {x["id"]: x for x in jfile(os.path.join(rd, "fix.json")) or []}
    S.eq("control pictures: a finding on the control's screen keeps no walker picture", (fix.get("T1-1") or {}).get("evidence"), ["the title is cut off"])
    S.eq("control pictures: ...and says which it left out", (fix.get("T1-1") or {}).get("evidence_dropped"), [pics["1"]])
    S.eq("control pictures: the same screen as an absolute url with a trailing slash and a query, evidence a single path", (
        (fix.get("T1-2") or {}).get("evidence"), (fix.get("T1-2") or {}).get("evidence_dropped")), ([], [pics["2"]]))
    S.eq("control pictures: another screen keeps its evidence and has no list of dropped ones", (
        (fix.get("T1-3") or {}).get("evidence"), "evidence_dropped" in (fix.get("T1-3") or {})), ([pics["3"]], False))
    # Seen red on a11691f: FAIL: control pictures: a picture listed as taken on the control's route is left out wherever it is attached: got [...walker-6.png, 'seen from the billing page'], want ['seen from the billing page']
    S.eq("control pictures: a picture listed as taken on the control's route is left out wherever it is attached", (
        (fix.get("T1-6") or {}).get("evidence"), (fix.get("T1-6") or {}).get("evidence_dropped")), (["seen from the billing page"], [pics["6"]]))
    # evidence given as an object is filtered by the same rule (its picture values go, its text stays), and the verifier's own capture
    # (`evidence_verifier`, taken in a browser without the plant) is never dropped. Seen red on 1afad4d:
    #   FAIL: control pictures: evidence given as an object is filtered by the same rule: got ({'before': '.../walker-4.png', ...}, None), want ({'note': ..., 'all': ['x']}, [...])
    S.eq("control pictures: evidence given as an object is filtered by the same rule", ((fix.get("T1-4") or {}).get("evidence"), (fix.get("T1-4") or {}).get("evidence_dropped")),
         ({"note": "the title is cut off", "all": ["x"]}, [pics["4"], pics["4"]]))
    S.eq("control pictures: the verifier's own capture is kept, the walker's is not", ((fix.get("T1-5") or {}).get("evidence_verifier"), (fix.get("T1-5") or {}).get("evidence"),
         (fix.get("T1-5") or {}).get("evidence_dropped")), ([vpic], [], [pics["5"]]))
    fixed = os.path.join(helpers.mkdtemp("fwx-walk-fixed-"), "fixed.json")
    helpers.write(os.path.dirname(fixed), "fixed.json", json.dumps([{"id": "T1-1", "commit": "a1"}, {"id": "T1-3", "commit": "c3"}, {"id": "T1-4", "commit": "d4"},
                                                                    {"id": "T1-5", "commit": "e5"}, {"id": "T1-7", "commit": "g7"}]))
    r = runner_walk(R, "review-page", "--run", rd, "--fixed", fixed)
    S.eq("control pictures: the review page is built", r.returncode, 0)
    items = {i["id"]: i for i in (jfile(os.path.join(rd, "review", "decisions.json")) or {}).get("items", [])}
    caps = {k: [fg["caption"] for fg in v["figures"]] for k, v in items.items()}
    S.eq("control pictures: the owner's page shows no `today` picture of the control's screen", caps.get("T1-1"), [])
    S.eq("control pictures: and still shows the other screen's", caps.get("T1-3"), ["today"])
    # what was left out is said on the item, not left as an empty space, and the verifier's capture is the picture the owner gets instead
    # Seen red on 1afad4d: FAIL: control pictures: the item says a picture was left out and why: ['Screen: /settings', 'Commit: a1', 'the title is cut off']
    S.ok("control pictures: the item says a picture was left out and why", any("left out" in w and "planted control" in w for w in items.get("T1-1", {}).get("what", [])),
         repr(items.get("T1-1", {}).get("what")))
    S.ok("control pictures: an item with nothing left out says nothing of it", not any("left out" in w for w in items.get("T1-3", {}).get("what", [])), repr(items.get("T1-3", {}).get("what")))
    S.eq("control pictures: the verifier's own capture is the item's picture", caps.get("T1-5"), ["verified"])
    # evidence given as an object is rendered on the review item (its text, and its pictures as figures), not skipped. Seen red on a11691f:
    #   FAIL: control pictures: an object's retained text reaches the item: ['Screen: /settings', ...] has no 'x'
    S.ok("control pictures: an object's retained text reaches the item", all(w in items.get("T1-4", {}).get("what", []) for w in ("the title is cut off", "x")),
         repr(items.get("T1-4", {}).get("what")))
    S.eq("control pictures: an object's picture is a figure and its text is on the item", (caps.get("T1-7"), "seven" in items.get("T1-7", {}).get("what", [])), (["today"], True))
    # no control in the run (a recheck's folder, or a walk whose plant was refused): nothing is left out
    rd2 = helpers.mkdtemp("fwx-walk-run-")
    helpers.write(rd2, "verified-T1.json", json.dumps({"findings": [f("T1-1", "/settings", [pics["1"]])]}))
    runner_walk(R, "findings", "--run", rd2)
    S.eq("control pictures: with no control.json the evidence is as it came", (jfile(os.path.join(rd2, "fix.json")) or [{}])[0].get("evidence"), [pics["1"]])
    # a control.json that names no route cannot say which pictures to leave out: exit 2, nothing written (not read as "no control")
    rd3 = helpers.mkdtemp("fwx-walk-run-")
    helpers.write(rd3, "verified-T1.json", json.dumps({"findings": [f("T1-1", "/settings", [pics["1"]])]}))
    helpers.write(rd3, "control.json", json.dumps({"screen": "http://127.0.0.1:3000/settings"}))
    r = runner_walk(R, "findings", "--run", rd3)
    S.ok("control pictures: a control.json with no route is exit 2 and writes no fix.json", r.returncode == 2 and not os.path.exists(os.path.join(rd3, "fix.json")),
         "rc %d %s" % (r.returncode, r.stderr))


def runner_walk(R, *args, env=None):
    """`fwx walk ...` from a toy folder with the fakes' PATH (ffmpeg is added by the case that needs it)."""
    return R(CWD[0], *walk_words(args), env=env or {"PATH": FAKE_DIR_FOR[0]})


FAKE_DIR_FOR = [None]
CWD = [None]


def fixed_run(fix_ids=("F1", "F2", "F3", "F4"), contra="F5", with_clip=True, images=("F1", "F2")):
    """A run folder with fix.json, contradicted.json and their evidence: F1 has a clip; the ids in `images` have a picture before
    and after (a fix) and the contradicted one a picture before; the others have a sentence."""
    rd = helpers.mkdtemp("fwx-walk-run-")
    os.makedirs(os.path.join(rd, "shots"))
    for i in list(images) + [contra]:
        for kind in ("today", "built"):
            with open(os.path.join(rd, "shots", "%s-%s.png" % (kind, i)), "wb") as fh:
                fh.write(PNG)
    helpers.write(rd, "shots/clip1.webm", "webm")

    def f(i, **kw):
        d = {"id": i, "file": "src/a.ts", "line": 3, "claim": "claim %s" % i, "evidence": "a sentence for %s" % i,
             "severity": "high", "screen": "/board", "expected": "title bigger", "type": "hierarchy", "kind": "observed"}
        if i in images or i == contra:
            d["evidence"] = os.path.join(rd, "shots", "today-%s.png" % i)
        if i in images:
            d["evidence_after"] = os.path.join(rd, "shots", "built-%s.png" % i)
        if i == "F1" and with_clip:
            d["clip"] = os.path.join(rd, "shots", "clip1.webm")
        d.update(kw)
        return d
    helpers.write(rd, "fix.json", json.dumps([f(i) for i in fix_ids]))
    helpers.write(rd, "contradicted.json", json.dumps([f(contra, kind="judgement")]))
    return rd


def case_review_page(R, S):
    """Control 10."""
    bindir = helpers.mkdtemp("fwx-walk-bin-")
    for name, target in (("python3", PY), ("git", GIT)):
        os.symlink(target, os.path.join(bindir, name))
    logdir = helpers.mkdtemp("fwx-walk-log-")
    log = os.path.join(logdir, "calls.jsonl")
    script(os.path.join(bindir, "ffmpeg"), FAKE % {"py": PY, "tail": TAILS["ffmpeg"]})
    env = {"PATH": bindir, "FAKE_LOG": log}
    rd = fixed_run(("F1", "F2"), "F3")
    fixed = os.path.join(helpers.mkdtemp("fwx-walk-fixed-"), "fixed.json")
    helpers.write(os.path.dirname(fixed), "fixed.json", json.dumps([{"id": "F1", "commit": "abc1234"}, {"id": "F2", "commit": "def5678"}]))
    r = runner_walk(R, "review-page", "--run", rd, "--fixed", fixed, env=env)
    S.eq("review page: exit", r.returncode, 0)
    page = jfile(os.path.join(rd, "review", "decisions.json")) or {}
    items = page.get("items", [])
    ids = [i.get("id") for i in items]
    S.ok("review page: item ids 01,02,03, want F1,F2,F3 (the finding's id, not a number)", ids == ["F1", "F2", "F3"],
         "item ids %s, want F1,F2,F3" % ",".join(ids) if ids else "no items")
    S.eq("review page: the asks", [i.get("ask") for i in items], ["Keep this fix?", "Keep this fix?", "Change what was approved to this?"])
    caps = [[fg.get("caption") for fg in i.get("figures", [])] for i in items]
    S.ok("review page: today and built on a fix, today on a contradicted", "today" in caps[0] and "built" in caps[0] and "built" in caps[1] and caps[2] == ["today"], str(caps))
    figs = [fg for i in items for fg in i.get("figures", [])]
    S.ok("review page: every figure exists next to decisions.json", all(os.path.exists(os.path.join(rd, "review", fg["src"])) for fg in figs), str(figs))
    S.ok("review page: figure src is .webm", not any(fg["src"].endswith(".webm") for fg in figs), str([fg["src"] for fg in figs]))
    S.ok("review page: with a clip and ffmpeg the figure is .webp", any(fg["src"].endswith(".webp") for fg in items[0]["figures"]),
         str([fg["src"] for fg in items[0]["figures"]]))
    ff = [json.loads(line) for line in open(log)] if os.path.exists(log) else []
    S.ok("review page: ffmpeg asked for 640 px, 12 fps, libwebp_anim, quality 60", len(ff) == 1 and all(
        w in " ".join(ff[0]["argv"]) for w in ("libwebp_anim", "fps=12", "scale=640:-1", "-quality 60")), str(ff))
    S.ok("review page: a finding's text evidence and commit are in the item", "abc1234" in json.dumps(items[0]), json.dumps(items[0]))
    S.ok("review page: top-level fields of the verdict format", set(page) <= {"title", "intro", "items", "v", "run"} and page.get("title"), str(sorted(page)))
    keys = {k for i in items for k in i}
    S.ok("review page: only fields the verdict builder knows", keys <= {"id", "title", "what", "figures", "ask", "recommend", "options", "needs_note"}, str(keys))
    # the verdict of a fix has three choices, and the two that refuse it need the owner's reason (3.5 review U3; the choice keys are the contract of
    # review-answers). Seen red on the branch before it:
    #   FAIL: review page: a fix has the choices ok, redo and not_defect: got [[], []], want [['ok', 'redo', 'not_defect'], ['ok', 'redo', 'not_defect']]
    #   FAIL: review page: redo and not_defect need a note: got [None, None], want [['redo', 'not_defect'], ['redo', 'not_defect']]
    S.eq("review page: a fix has the choices ok, redo and not_defect", [[o.get("key") for o in i.get("options", [])] for i in items[:2]], [["ok", "redo", "not_defect"]] * 2)
    S.ok("review page: and each choice says what it is", all(o.get("text") for i in items[:2] for o in i.get("options", [])) and len(items[0].get("options", [])) == 3,
         json.dumps(items[0].get("options")))
    S.eq("review page: redo and not_defect need a note", [i.get("needs_note") for i in items[:2]], [["redo", "not_defect"]] * 2)
    S.ok("review page: a contradicted item keeps its yes/no", "options" not in items[2] and "needs_note" not in items[2] and items[2].get("ask"), json.dumps(items[2]))
    m = jfile(os.path.join(rd, "review", "map.json")) or {}
    S.eq("review page: map.json says which items are fixes and which are contradicted", {k: v["kind"] for k, v in m.items()}, {"F1": "fix", "F2": "fix", "F3": "contradicted"})
    # no ffmpeg
    os.remove(os.path.join(bindir, "ffmpeg"))
    rd2 = fixed_run(("F1", "F2"), "F3")
    r = runner_walk(R, "review-page", "--run", rd2, "--fixed", fixed, env=env)
    S.eq("review page: no ffmpeg: exit", r.returncode, 0)
    S.ok("review page: no ffmpeg: NOT RUN, NOT ARMED: ffmpeg missing", "NOT RUN, NOT ARMED: ffmpeg missing" in r.stderr, r.stderr)
    items2 = (jfile(os.path.join(rd2, "review", "decisions.json")) or {}).get("items", [])
    S.eq("review page: no ffmpeg: still three items", [i["id"] for i in items2], ["F1", "F2", "F3"])
    S.ok("review page: no ffmpeg: the item carries the captures and gives the clip's path", not any(
        fg["src"].endswith((".webm", ".webp")) for fg in items2[0]["figures"]) and os.path.join(rd2, "shots", "clip1.webm") in json.dumps(items2[0]),
         json.dumps(items2[0]))
    # bad input
    bad = os.path.join(os.path.dirname(fixed), "bad.json")
    helpers.write(os.path.dirname(fixed), "bad.json", json.dumps([{"id": "F9", "commit": "abc1234"}]))
    r = runner_walk(R, "review-page", "--run", rd2, "--fixed", bad, env=env)
    S.ok("review page: a fixed id that is no finding is exit 2", r.returncode == 2 and "F9" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    rd3 = fixed_run(("F1", "F2"), "F3")
    os.remove(os.path.join(rd3, "shots", "built-F2.png"))
    r = runner_walk(R, "review-page", "--run", rd3, "--fixed", fixed, env=env)
    S.ok("review page: an evidence image that is missing is exit 2 naming it", r.returncode == 2 and "built-F2.png" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))


def tree_hashes(rd):
    """{relative path: sha256} of every file under a run folder."""
    got = {}
    for base, _, names in os.walk(rd):
        for n in names:
            p = os.path.join(base, n)
            with open(p, "rb") as fh:
                got[os.path.relpath(p, rd)] = hashlib.sha256(fh.read()).hexdigest()
    return got


def case_review_answers(R, S):
    """Control 11, and the verdict of a walk's fixes (3.5 review, unit U3): `redo` and `not_defect` are two lists, each with the note and the
    fix's commit; a pick that needs a note and has none is `missing_note` and `open`; FILE is the pasted text, prose around the JSON included.
    Seen red on the branch before it (review-answers knew `ok`/`no`, printed `rejected` and stopped at the page's own `missing_note` key):
      FAIL: review answers: exit: got 2, want 0
      FAIL: review answers: a redo with its note and the fix's commit (null when the run holds none): got None, want [{'id': 'F2', 'note': 'the clip is too slow', 'commit': 'cF2'}, ...]
      FAIL: review answers: a redo with a blank note is missing_note: got None, want ['F3']
      FAIL: review answers: the run folder changes only in review/answers.json: got [], want ['review/answers.json']
      FAIL: review answers: a fix answered `no` is open, in neither list: {'accepted': [], 'rejected': [{'id': 'F2', 'note': 'x'}], ...
    (the keys, the commit and the prose cases fail the same way; 19 FAILs in all)"""
    bindir = helpers.mkdtemp("fwx-walk-bin-")
    for name, target in (("python3", PY), ("git", GIT)):
        os.symlink(target, os.path.join(bindir, name))
    env = {"PATH": bindir}
    rd = fixed_run(("F1", "F2", "F3", "F4", "F6", "F7"), "F5", with_clip=False)  # F1..F4, F6, F7 are fixes, F5 is contradicted
    fixed = os.path.join(helpers.mkdtemp("fwx-walk-fixed-"), "fixed.json")
    # F7 has no commit in the data the page was built from
    helpers.write(os.path.dirname(fixed), "fixed.json", json.dumps([{"id": i, "commit": "c" + i} for i in ("F1", "F2", "F3", "F4", "F6")] + [{"id": "F7"}]))
    r = runner_walk(R, "review-page", "--run", rd, "--fixed", fixed, env=env)
    S.eq("review answers: the page for the case", r.returncode, 0)
    answers = {"v": 2, "F1": {"pick": "ok"}, "F2": {"pick": "redo", "note": "the clip is too slow"}, "F3": {"pick": "redo", "note": "   "},
               "F4": {"pick": "ok"}, "F5": {"pick": "ok"}, "F6": {"pick": "not_defect", "note": "on purpose"}, "F7": {"pick": "redo", "note": "still wrong"},
               "open": ["F3"], "missing_note": ["F3"], "stale": ["F4"], "global": "thanks"}
    af = os.path.join(helpers.mkdtemp("fwx-walk-ans-"), "pasted.txt")
    adir = os.path.dirname(af)
    helpers.write(adir, "pasted.txt", json.dumps(answers) + "\n")
    before = tree_hashes(rd)
    r = runner_walk(R, "review-answers", "--run", rd, af, env=env)
    d = obj(r.stdout) or {}
    S.eq("review answers: exit", r.returncode, 0)
    S.eq("review answers: the keys printed", sorted(d), ["accepted", "contradicted_wanted", "missing_note", "not_defect", "open", "redo", "stale"])
    S.ok("review answers: open item F3 in accepted", d.get("accepted") == ["F1"], "accepted %s" % d.get("accepted"))
    S.eq("review answers: a redo with its note and the fix's commit (null when the run holds none)", d.get("redo"),
         [{"id": "F2", "note": "the clip is too slow", "commit": "cF2"}, {"id": "F7", "note": "still wrong", "commit": None}])
    S.eq("review answers: a not_defect with its note and commit", d.get("not_defect"), [{"id": "F6", "note": "on purpose", "commit": "cF6"}])
    S.eq("review answers: a contradicted one he wants", d.get("contradicted_wanted"), ["F5"])
    S.eq("review answers: a redo with a blank note is open", d.get("open"), ["F3"])
    S.eq("review answers: a redo with a blank note is missing_note", d.get("missing_note"), ["F3"])
    S.ok("review answers: and it is in neither list of picks", all(x["id"] != "F3" for k in ("redo", "not_defect") for x in d.get(k, [])), str(d))
    S.eq("review answers: stale (answered ok, but not accepted)", d.get("stale"), ["F4"])
    S.ok("review answers: a stale id is in no other list", all("F4" not in json.dumps(v) for k, v in d.items() if k != "stale"), str(d))
    S.eq("review answers: review/answers.json is what is printed", jfile(os.path.join(rd, "review", "answers.json")), d)
    after = tree_hashes(rd)
    S.eq("review answers: the run folder changes only in review/answers.json",
         sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)), ["review/answers.json"])
    first = d
    # the pasted text: prose before and after, two v 2 objects (the last wins), pretty-printed, stray braces in the prose
    older = {"v": 2, "F1": {"pick": "redo", "note": "old"}}
    helpers.write(adir, "prose.txt", "Here are my answers {not json}:\n" + json.dumps(older) + "\nno wait, this one:\n" + json.dumps(answers, indent=2) + "\nthanks {x\n")
    r = runner_walk(R, "review-answers", "--run", rd, os.path.join(adir, "prose.txt"), env=env)
    S.eq("review answers: prose around the JSON, two v 2 objects: the last wins and the result is the same", obj(r.stdout), first)
    helpers.write(adir, "oneline.txt", "my answers " + json.dumps(answers) + " end")
    r = runner_walk(R, "review-answers", "--run", rd, os.path.join(adir, "oneline.txt"), env=env)
    S.eq("review answers: the object in the middle of a line", obj(r.stdout), first)
    helpers.write(adir, "v1.txt", json.dumps(answers) + "\n" + json.dumps({"F1": {"pick": "redo", "note": "x"}, "v": 1}))
    r = runner_walk(R, "review-answers", "--run", rd, os.path.join(adir, "v1.txt"), env=env)
    S.eq("review answers: a later object that is not v 2 does not win", obj(r.stdout), first)
    # an item missing from the answers and from `open` is open all the same; a contradicted one he declines is neither
    helpers.write(adir, "wait2.out", json.dumps({"v": 2, "F1": {"pick": "ok"}, "F5": {"pick": "no"}}))
    r = runner_walk(R, "review-answers", "--run", rd, os.path.join(adir, "wait2.out"), env=env)
    d = obj(r.stdout) or {}
    S.eq("review answers: what he did not touch is open", d.get("open"), ["F2", "F3", "F4", "F6", "F7"])
    S.eq("review answers: untouched is not missing_note", d.get("missing_note"), [])
    S.eq("review answers: a contradicted one declined is not wanted", d.get("contradicted_wanted"), [])
    # the old `no` of a fix meant two things and counts for neither
    helpers.write(adir, "oldno.txt", json.dumps({"v": 2, "F2": {"pick": "no", "note": "x"}}))
    r = runner_walk(R, "review-answers", "--run", rd, os.path.join(adir, "oldno.txt"), env=env)
    d = obj(r.stdout) or {}
    S.ok("review answers: a fix answered `no` is open, in neither list", "F2" in d.get("open", []) and d.get("redo") == [] and d.get("not_defect") == [], str(d))
    # not an answer, an id the page never had, no page
    helpers.write(adir, "junk.out", 'no json here {"v": 1}\n')
    r = runner_walk(R, "review-answers", "--run", rd, os.path.join(adir, "junk.out"), env=env)
    S.ok("review answers: no v 2 object in the file is exit 2, one line", r.returncode == 2 and len(r.stderr.strip().splitlines()) == 1, "rc %d %s" % (r.returncode, r.stderr))
    helpers.write(adir, "other.out", json.dumps({"v": 2, "F9": {"pick": "ok"}}))
    r = runner_walk(R, "review-answers", "--run", rd, os.path.join(adir, "other.out"), env=env)
    S.ok("review answers: an id the page never had is exit 2", r.returncode == 2 and "F9" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    r = runner_walk(R, "review-answers", "--run", helpers.mkdtemp("fwx-walk-run-"), af, env=env)
    S.ok("review answers: a run with no page is exit 2", r.returncode == 2, "rc %d %s" % (r.returncode, r.stderr))


def case_sweep(R, S):
    sc = Scene()
    port2 = free_port()
    url2 = "http://127.0.0.1:%d" % port2
    dead = subprocess.Popen([SLEEP, "0"])
    dead.wait()
    try:
        r, a = sc.up(R, part=1, rnd=1)
        S.ok("sweep: a run with a live owner", r.returncode == 0 and a and a.get("armed"), r.stderr)
        # the second run lives in the same repo as the first (the walks folder is the repository's), owned by a process that is gone
        app = json.dumps({"up": "python3 up.py %d %s" % (port2, sc.pidfile + "2"), "run": "", "down": "python3 down.py %s" % (sc.pidfile + "2"), "url": url2})
        r, b = sc.up(R, "--app", app, part=1, rnd=2, env={"FWX_WALK_OWNER_PID": str(dead.pid)})
        S.ok("sweep: a run whose owner is gone", r.returncode == 0 and b and b.get("armed"), r.stderr)
        if not (a and b):
            return
        r = sc.walk(R, "ab", "w1", "snapshot")
        S.ok("sweep: two open runs and no --run: exit 2", r.returncode == 2 and "--run" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
        r = sc.walk(R, "sweep")
        d = obj(r.stdout) or {}
        S.eq("sweep: exit", r.returncode, 0)
        S.eq("sweep: looked at two runs", d.get("looked"), 2)
        S.eq("sweep: took down the one without an owner", [x.get("run_dir") for x in d.get("swept", [])], [b["run_dir"]])
        S.eq("sweep: left the one with a live owner", [x.get("run_dir") for x in d.get("kept", [])], [a["run_dir"]])
        S.ok("sweep: the swept run's app is down", not _answers(port2))
        S.ok("sweep: the kept run's app still answers", _answers(sc.port))
        S.ok("sweep: down.json written for the swept run", os.path.exists(os.path.join(b["run_dir"], "down.json")))
        r = sc.walk(R, "down", "--run", a["run_dir"])
        S.eq("sweep: the kept run goes down by hand", r.returncode, 0)
        r = sc.walk(R, "sweep")
        d = obj(r.stdout) or {}
        S.ok("sweep: a closed run is not swept again", r.returncode == 0 and d.get("swept") == [] and d.get("looked") == 0, str(d))
    finally:
        sc.stop()
        for pf in (sc.pidfile + "2",):
            for p in (open(pf).read().split() if os.path.exists(pf) else []):
                try:
                    os.kill(int(p), 15)
                except OSError:
                    pass


def case_usage(R, S):
    sc = Scene()
    for argv in ([], ["bogus"], ["up"], ["ab"], ["ab", "w1"], ["pw"], ["arm-control"], ["findings"], ["review-page"], ["review-answers"], ["down"],
                  ["check-screens"], ["up", "--bogus"], ["capacity"], ["up", "--dir", "x", "--part", "x", "--round", "1"]):
        r = sc.walk(R, *argv)
        S.ok("usage: walk %s: exit 2 and a usage line" % " ".join(argv), r.returncode == 2 and any(w in r.stderr for w in ("usage: fwx", "needs a verb", "unknown verb")), "rc %d %s" % (r.returncode, r.stderr))
    h = R(sc.repo, "help")
    S.ok("`fwx help` lists walk", "walk" in h.stdout, h.stdout)


DOWNENV = """import json, os
with open("down-env.jsonl", "a") as f:
    f.write(json.dumps({k: v for k, v in os.environ.items() if k.startswith("FWX_WALK_")}) + "\\n")
"""


def case_rollback_env(R, S):
    """When an app's `up` fails, the rollback runs its `down` with the environment that app's `up` had (FWX_WALK_NAME, FWX_WALK_RUN,
    FWX_WALK_STATE): a container teardown by name (`docker rm -f "$FWX_WALK_NAME"`) needs it, and no run.json exists yet for `down` or
    `sweep` to recover the startup from. Seen red on the base (the rollback got the caller's environment):
      FAIL: rollback: the down of the failed app ran with the env its up had: got {}, want {'FWX_WALK_NAME': '<ns>-w1', 'FWX_WALK_RUN': '<ns>', 'FWX_WALK_STATE': '<run>/demo-state-w1.json'}"""
    sc = Scene(container=True, limits={"ui-walker": 2})
    try:
        helpers.write(sc.repo, "downenv.py", DOWNENV)
        app = {"up": "python3 up.py %d %s fail" % (sc.port, sc.pidfile), "run": "", "down": "python3 downenv.py", "url": sc.url + "/{name}", "container": True}
        r, o = sc.up(R, "--app", json.dumps(app))
        S.ok("rollback: a failing up exits 1", r.returncode == 1 and "up failed" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
        upenv = [json.loads(line) for line in open(sc.pidfile + ".env")]
        downenv = [json.loads(line) for line in open(os.path.join(sc.repo, "down-env.jsonl"))] if os.path.exists(os.path.join(sc.repo, "down-env.jsonl")) else []
        S.eq("rollback: the down of the failed app ran with the env its up had", downenv, upenv[:1])
        S.ok("rollback: that env names the container", bool(downenv) and downenv[0].get("FWX_WALK_NAME", "").endswith("-w1"), str(downenv))
    finally:
        sc.stop()


def case_up_restart(R, S):
    """A second `up` of the same part and round (a recheck, or a rerun after a failed one) starts clean. Seen red on the base:
      FAIL: restart: control.json of the earlier run is gone: it is still there
      FAIL: restart: a verified file of the earlier run is not left for `findings`: ['verified-T9.json']
      FAIL: restart: down leaves no session mark: ['ab-w1']
      FAIL: restart: the first call after the restart launches again (the demo session is set): calls []
    The marker case is the real consequence: a mark that `down` left made the next `ab` see an open browser and skip the demo session."""
    sc = Scene()
    try:
        o = armed(sc, R, S, "restart")
        if not o:
            return
        rd = o["run_dir"]
        S.eq("restart: first call exit", sc.walk(R, "ab", "--run", rd, "w1", "open", sc.url).returncode, 0)
        S.ok("restart: the session has its mark", os.path.exists(os.path.join(rd, "sessions", "ab-w1")))
        sc.walk(R, "pw", "--run", rd, "w1", "open", sc.url)
        S.eq("restart: down", sc.walk(R, "down", "--run", rd).returncode, 0)
        S.eq("restart: down leaves no session mark", sorted(os.listdir(os.path.join(rd, "sessions"))) if os.path.isdir(os.path.join(rd, "sessions")) else [], [])
        helpers.write(rd, "control.json", json.dumps({"screen": sc.url + "/a", "path": "/a", "script": os.path.join(rd, "init.js")}))
        helpers.write(rd, "verified-T9.json", json.dumps([{"id": "T9-1", "verdict": "CONFIRMED"}]))
        # A recheck's capture is joined to a finding by id (`review-page`), and a new walk numbers its findings T9-1 again: the earlier
        # recheck's file must not stay where the page reads it. Seen red on the base (PR 103 review thread, "Exclude recheck captures from
        # earlier walk invocations"):
        #   FAIL: restart: a rechecked file of the earlier run is not left for `review-page`: ['rechecked-T9.json']
        helpers.write(rd, "rechecked-T9.json", json.dumps({"findings": [{"id": "T9-1", "verdict": "NOT REPRODUCED", "evidence_after": "/srv/old-after.png"}]}))
        # a tramo id is whatever the tramos agent named it (`safe` in ui-walk.js lets any letter or digit start it): not only `T<n>`. A glob
        # narrowed to `rechecked-T*.json` passed the first version of this case.
        helpers.write(rd, "rechecked-x7.json", json.dumps({"findings": [{"id": "x7-1", "verdict": "NOT REPRODUCED", "evidence_after": "/srv/old-after.png"}]}))
        # CodeRabbit review of PR 198: a findings file of the earlier invocation stayed, and a breaker that returned without writing its own was
        # judged on it. Seen red on 1b18fd7:  FAIL: restart: a findings file of the earlier run is not left for the control judge: ['findings-w1.md']
        helpers.write(rd, "findings-w1.md", "### F1 · bug · major\n- Observed: the address became /projects-old\n")
        r, o2 = sc.up(R)
        if not S.ok("restart: up armed again", r.returncode == 0 and o2 and o2.get("armed") is True, "rc %d %s" % (r.returncode, r.stderr)):
            return
        S.eq("restart: a findings file of the earlier run is not left for the control judge", sorted(f for f in os.listdir(rd) if f.startswith("findings-")), [])
        S.ok("restart: and it is kept, not deleted (findings)", os.path.exists(os.path.join(rd, "earlier", "findings-w1.md")))
        S.ok("restart: control.json of the earlier run is gone", not os.path.exists(os.path.join(rd, "control.json")), "it is still there")
        S.eq("restart: a verified file of the earlier run is not left for `findings`", sorted(f for f in os.listdir(rd) if f.startswith("verified-")), [])
        S.ok("restart: and it is kept, not deleted", os.path.exists(os.path.join(rd, "earlier", "verified-T9.json")))
        S.eq("restart: a rechecked file of the earlier run is not left for `review-page`", sorted(f for f in os.listdir(rd) if f.startswith("rechecked-")), [])
        S.ok("restart: and it is kept, not deleted (rechecked)", os.path.exists(os.path.join(rd, "earlier", "rechecked-T9.json"))
             and os.path.exists(os.path.join(rd, "earlier", "rechecked-x7.json")))
        sc.clear()
        sc.walk(R, "ab", "--run", rd, "w1", "snapshot")
        S.ok("restart: the first call after the restart launches again (the demo session is set)",
             any(c["argv"][-6:-4] == ["cookies", "set"] for c in sc.calls("agent-browser")), "calls %s" % [c["argv"][-6:] for c in sc.calls("agent-browser")])
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_finding_ids(R, S):
    """A finding id names files (the review figures, the clip), so one that is a path is refused before any file is built from it.
    Seen red on the base (`findings` took any non-empty string, and `review-page` joined it into the figures folder):
      FAIL: finding ids: ../../escape (CONTRADICTED): exit: got 0, want 2
      FAIL: finding ids: review-page with the id ../../evil: exit: got 0, want 2
      FAIL: finding ids: review-page with the id ../../evil: nothing was written outside review/: ['evil-today-1.png']
    A normal id (F1, T1-3, a.b_c) is the negative control: it still goes through, and every other test of the file uses them."""
    for label, fid in (("../../escape", "../../escape"), ("a/b", "a/b"), ("a\\b", "a\\b"), ("empty after trim", " "), ("leading dot", ".hidden")):
        bad = helpers.mkdtemp("fwx-walk-run-")
        helpers.write(bad, "verified-1.json", json.dumps([{"id": fid, "file": "a.ts", "line": 1, "claim": "c", "evidence": "e", "severity": "minor",
                                                           "verdict": "CONTRADICTED"}]))
        r = runner_walk(R, "findings", "--run", bad)
        S.ok("finding ids: %s (CONTRADICTED): exit 2, nothing written" % label, r.returncode == 2 and not os.path.exists(os.path.join(bad, "contradicted.json"))
             and "id" in r.stderr, "rc %d %s" % (r.returncode, r.stderr))
    ok = helpers.mkdtemp("fwx-walk-run-")
    helpers.write(ok, "verified-1.json", json.dumps([{"id": i, "file": "a.ts", "line": 1, "claim": "c", "evidence": "e", "severity": "minor", "verdict": "CONTRADICTED"}
                                                     for i in ("F1", "T1-3", "a.b_c")]))
    r = runner_walk(R, "findings", "--run", ok)
    S.ok("finding ids: F1, T1-3 and a.b_c are ids", r.returncode == 0 and [x["id"] for x in jfile(os.path.join(ok, "contradicted.json"))] == ["F1", "T1-3", "a.b_c"],
         "rc %d %s" % (r.returncode, r.stderr))
    # a contradicted.json that was not made by `findings` (the review page builds file names from it too)
    rd = fixed_run(("F1",), "F3", images=("F3",))
    con = jfile(os.path.join(rd, "contradicted.json"))
    con[0]["id"] = "../../evil"
    helpers.write(rd, "contradicted.json", json.dumps(con))
    fixed = os.path.join(helpers.mkdtemp("fwx-walk-fixed-"), "fixed.json")
    helpers.write(os.path.dirname(fixed), "fixed.json", json.dumps([{"id": "F1", "commit": "abc1234"}]))
    r = runner_walk(R, "review-page", "--run", rd, "--fixed", fixed)
    S.eq("finding ids: review-page with the id ../../evil: exit", r.returncode, 2)
    S.eq("finding ids: review-page with the id ../../evil: nothing was written outside review/",
         sorted(f for f in os.listdir(rd) if f.startswith("evil")), [])


def case_review_recheck(R, S):
    """The recheck's capture of a fixed finding is its `built` figure on the review page. The verifier of a recheck saves it in
    rechecked-<tramo>.json (`evidence_after`), not in fix.json, so the page joins it by finding id; a finding the recheck did not cover
    keeps what fix.json has. Seen red on the base (review-page read fix.json only):
      FAIL: review recheck: F1 has today and built (the recheck's capture): got ['today'], want ['today', 'built']"""
    bindir = helpers.mkdtemp("fwx-walk-bin-")
    for name, target in (("python3", PY), ("git", GIT)):
        os.symlink(target, os.path.join(bindir, name))
    env = {"PATH": bindir}
    rd = fixed_run(("F1", "F2", "F4"), "F3", images=("F1", "F2", "F3"), with_clip=False)
    fix = jfile(os.path.join(rd, "fix.json"))
    fix[0].pop("evidence_after")  # F1: the walk's own fix.json has no `built`; only the recheck does
    helpers.write(rd, "fix.json", json.dumps(fix))
    with open(os.path.join(rd, "shots", "after-F1.png"), "wb") as fh:
        fh.write(PNG)
    helpers.write(rd, "rechecked-T1.json", json.dumps({"findings": [{"id": "F1", "verdict": "NOT REPRODUCED", "evidence_after": os.path.join(rd, "shots", "after-F1.png")},
                                                                    {"id": "F2", "verdict": "NOT REPRODUCED"}]}))
    fixed = os.path.join(helpers.mkdtemp("fwx-walk-fixed-"), "fixed.json")
    helpers.write(os.path.dirname(fixed), "fixed.json", json.dumps([{"id": "F1", "commit": "a1"}, {"id": "F2", "commit": "b2"}, {"id": "F4", "commit": "c4"}]))
    r = runner_walk(R, "review-page", "--run", rd, "--fixed", fixed, env=env)
    S.eq("review recheck: exit", r.returncode, 0)
    items = {i["id"]: i for i in (jfile(os.path.join(rd, "review", "decisions.json")) or {}).get("items", [])}
    caps = {k: [fg["caption"] for fg in v["figures"]] for k, v in items.items()}
    S.eq("review recheck: F1 has today and built (the recheck's capture)", caps.get("F1"), ["today", "built"])
    S.eq("review recheck: F2 was rechecked without a capture and keeps the one fix.json has", caps.get("F2"), ["today", "built"])
    S.eq("review recheck: F4 was not rechecked and has no figure", caps.get("F4"), [])


def case_arm_control_root(R, S):
    """The plant's route test is the same for `/` as for any route: the page's pathname with its trailing slashes cut is `""` for the
    root, and the plant stores `/`. Seen red on the base (the script compared `""` with `"/"`, so on the root screen it never applied
    and arm-control's read-back refused it as `no visible change`):
      FAIL: arm-control root: the plant restyles the title on /: got {}, want {'font-size': '16px', 'font-weight': '400'}
    The same script on another route is the negative control: it leaves the title alone."""
    if not shutil.which("node"):
        sys.stderr.write("NOT RUN, NOT ARMED: node missing: the plant's route match for the root screen was not run\n")
        return
    sc = Scene()
    try:
        o = armed(sc, R, S, "arm-control root")
        if not o:
            return
        rd = o["run_dir"]
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/")
        S.eq("arm-control root: exit", r.returncode, 0)
        c = jfile(os.path.join(rd, "control.json")) or {}
        S.eq("arm-control root: the plant's path", c.get("path"), "/")
        harness = ("let styled = {};\n"
                   "const h = {dataset: {}, style: {setProperty(k, v) { styled[k] = v; }}};\n"
                   "global.location = {pathname: process.argv[3]};\n"
                   "global.document = {querySelector: () => h, body: {}, addEventListener() {}};\n"
                   "global.getComputedStyle = () => ({fontSize: '16px', fontWeight: '400'});\n"
                   "global.MutationObserver = class { observe() {} };\n"
                   "eval(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
                   "console.log(JSON.stringify(styled));\n")
        hp = os.path.join(helpers.mkdtemp("fwx-walk-node-"), "harness.js")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(harness)
        for pathname, want in (("/", {"font-size": "16px", "font-weight": "400"}), ("/other", {})):
            out = subprocess.run(["node", hp, c["script"], pathname], capture_output=True, text=True)
            got = json.loads(out.stdout.strip().splitlines()[-1]) if out.stdout.strip() else out.stderr[-200:]
            S.eq("arm-control root: the plant restyles the title on %s" % pathname if want else "arm-control root: it leaves the title alone on %s" % pathname, got, want)
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_arm_control_launch_path(R, S):
    """F-3: the control is proved in a browser launched the way the walkers' sessions are (control.json written first, so the launch carries
    --init-script), not by running its code on the page by hand. A fake agent-browser that drops --init-script (FAKE_INIT=ignore: the
    walkers' launch path does not plant) is the case that exposed it. Seen red on the base (it ran the code by eval, so the plant showed
    on the page and the arming passed):
      FAIL: arm-control launch path: a browser that ignores --init-script: exit: got 0, want 1
      FAIL: arm-control launch path: a browser that ignores --init-script: says no visible change, in a fresh walker session, and where: rc 0:
      FAIL: arm-control launch path: a browser that ignores --init-script: no control.json is left
    The same call on a browser that takes the script is the negative control (armed, the readings differ)."""
    sc = Scene()
    sc.env["FWX_WALK_CONTROL_WAIT_S"] = "1"
    try:
        o = armed(sc, R, S, "arm-control launch path")
        if not o:
            return
        rd = o["run_dir"]
        label = "arm-control launch path: a browser that ignores --init-script"
        sc.env["FAKE_INIT"] = "ignore"
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/board")
        S.eq(label + ": exit", r.returncode, 1)
        S.ok(label + ": says no visible change, in a fresh walker session, and where",
             "no visible change" in r.stderr and "fresh walker session" in r.stderr and sc.url + "/board" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        S.ok(label + ": the same reason on stdout as {armed: false}", (obj(r.stdout) or {}).get("armed") is False, r.stdout)
        S.ok(label + ": no control.json is left", not os.path.exists(os.path.join(rd, "control.json")))
        shots = (jfile(os.path.join(rd, "run.json")) or {}).get("shots", "")
        S.ok(label + ": and no init script", bool(shots) and not os.path.exists(os.path.join(shots, "init.js")), shots)
        del sc.env["FAKE_INIT"]
        sc.env["FAKE_READ"] = "vanish"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/board")
        S.eq("arm-control launch path: a title that is gone in the planted session: exit", r.returncode, 1)
        S.ok("arm-control launch path: a title that is gone in the planted session: says target not found, in a fresh walker session, one line",
             "target not found" in r.stderr and "fresh walker session" in r.stderr and len(r.stderr.strip().splitlines()) == 1, "rc %d: %s" % (r.returncode, r.stderr))
        S.ok("arm-control launch path: a title that is gone in the planted session: no control.json is left", not os.path.exists(os.path.join(rd, "control.json")))
        del sc.env["FAKE_READ"]
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/board")
        S.eq("arm-control launch path: a browser that takes the script: exit", r.returncode, 0)
        S.ok("arm-control launch path: a browser that takes the script: control.json is there", os.path.isfile(os.path.join(rd, "control.json")))
        # armed again over the earlier plant: the reading without the plant is still taken before any launch that carries it
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/board")
        calls = [x["argv"] for x in sc.calls("agent-browser")]
        first_read = next((i for i, a in enumerate(calls) if "eval" in a and "fwx:" in a[-1]), None)
        first_init = next((i for i, a in enumerate(calls) if "--init-script" in a), None)
        S.ok("arm-control launch path: armed again over an earlier plant, the first reading is taken with no plant",
             r.returncode == 0 and first_read is not None and first_init is not None and first_read < first_init, "rc %d reads %r launch %r" % (r.returncode, first_read, first_init))
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_arm_control_functional(R, S):
    """MVP of the UI walk: the planted control is a functional fault a walker meets by using the screen, not a look. The critic is the only axis
    that can see a title shrunk to body size and it is off, so no live walk ever found that control. The default kind is now `functional`: the first
    link to another screen of the app (the navigation first) leads to a page that does not exist, as a user finds it by clicking. The proof, as the
    hierarchy control's is: the link is clicked in a session with no plant (where it must leave the screen), then in a fresh one launched with the
    plant the way the walkers' are (where it must land somewhere else). Seen red on master (`fwx control new` planted the title and read its box):
      FAIL: arm-control functional: control.json says what kind it is: got 'hierarchy', want 'functional'
      FAIL: arm-control functional: the link the plant breaks and where it leads are recorded: got None, want {'link': '/projects', 'dead': '/projects-old', ...}
      FAIL: arm-control functional: a screen with no link to another screen: exit: got 0, want 1
    The cases after the first are its negative controls: the same call and the same fake, only what the page does differs."""
    sc = Scene()
    sc.env["FWX_WALK_CONTROL_WAIT_S"] = "1"
    try:
        o = armed(sc, R, S, "arm-control functional")
        if not o:
            return
        rd = o["run_dir"]
        screen = sc.url + "/board"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--screen", screen)
        S.eq("arm-control functional: exit", r.returncode, 0)
        c = jfile(os.path.join(rd, "control.json")) or {}
        S.eq("arm-control functional: control.json says what kind it is", c.get("kind"), "functional")
        S.eq("arm-control functional: the link the plant breaks and where it leads are recorded",
             {k: c.get(k) for k in ("screen", "path", "link", "link_text", "dead")},
             {"screen": screen, "path": "/board", "link": "/projects", "link_text": "Projects", "dead": "/projects-old"})
        S.eq("arm-control functional: and where the link led with the plant and without it",
             (c.get("readback") or {}).get("lands"), {"before": "/projects", "after": "/projects-old"})
        calls = [x["argv"] for x in sc.calls("agent-browser")]
        marks = [("link" if "fwx:link" in a[-1] else "click" if "fwx:clicked" in a[-1] else "status" if "fwx:status" in a[-1] else "at") if "eval" in a and "fwx:" in a[-1] else
                 "init" if "--init-script" in a else "close" if a[-1] == "close" else "" for a in calls]
        marks = [m for m in marks if m]
        S.eq("arm-control functional: the link is chosen, clicked and followed with no plant, the dead page is read, then the same click in a session launched with the plant, and closed",
             marks, ["link", "click", "at", "close", "status", "close", "init", "click", "at", "close"])
        ctl_script = c.get("script") or ""
        text = open(ctl_script, encoding="utf-8").read() if ctl_script and os.path.isfile(ctl_script) else ""
        S.ok("arm-control functional: the init script holds the route, the link and the dead page, and listens to clicks in the capture phase",
             all(w in text for w in ('"/board"', '"/projects"', '"/projects-old"', 'addEventListener("click"', "location.assign", "stopImmediatePropagation")) and "}, true);" in text,
             text[:400])
        S.ok("arm-control functional: it changes nothing in the page (no hydration fingerprint, nothing a walker could take for tooling)",
             not any(w in text for w in ("MutationObserver", "dataset", "setProperty", "setAttribute", "console.")), text[:400])
        S.ok("arm-control functional: the walkers' launch carries the init script control.json names",
             any(ctl_script in a for a in calls if "--init-script" in a), repr([a[:6] for a in calls if "--init-script" in a]))
        S.ok("arm-control functional: no session mark is left", not os.path.exists(os.path.join(rd, "sessions", "ab-w1")))
        # a quoted answer is read too
        sc.env["FAKE_QUOTE"] = "1"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--screen", screen)
        S.eq("arm-control functional: a quoted answer is read too: exit", r.returncode, 0)
        del sc.env["FAKE_QUOTE"]
        # refusals: each one is exit 1, one line saying where and why, {armed: false} on stdout and no control.json, no init script
        shots = (jfile(os.path.join(rd, "run.json")) or {}).get("shots", "")
        for mode, label, words in (("none", "a screen with no link to another screen", ("target not found", "link")),
                                   ("stuck", "a link that leads nowhere even without the plant", ("target not found", "does not leave")),
                                   ("same", "a plant that changes where the link leads", ("no visible change", "/projects")),
                                   ("vanish", "a link that is gone in the session launched with the plant", ("target not found", "fresh walker session"))):
            sc.env["FAKE_LINK"] = mode
            sc.clear()
            r = sc.walk(R, "arm-control", "--run", rd, "--screen", screen)
            S.eq("arm-control functional: %s: exit" % label, r.returncode, 1)
            S.ok("arm-control functional: %s: says why, and where, in one line" % label,
                 all(w in r.stderr for w in words) and screen in r.stderr and len(r.stderr.strip().splitlines()) == 1, "rc %d: %s" % (r.returncode, r.stderr))
            S.ok("arm-control functional: %s: the same reason on stdout as {armed: false}" % label, (obj(r.stdout) or {}).get("armed") is False, r.stdout)
            S.ok("arm-control functional: %s: nothing is left a walker could meet" % label,
                 not os.path.exists(os.path.join(rd, "control.json")) and not os.path.exists(os.path.join(shots, "init.js")))
        del sc.env["FAKE_LINK"]
        sc.env["FAKE_INIT"] = "ignore"
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--screen", screen)
        S.eq("arm-control functional: a browser that drops the init script: exit", r.returncode, 1)
        S.ok("arm-control functional: a browser that drops the init script: no visible change, in a fresh walker session",
             "no visible change" in r.stderr and "fresh walker session" in r.stderr, r.stderr)
        del sc.env["FAKE_INIT"]
        # the hierarchy control is still there, asked for by name; an unknown kind is a usage error
        sc.clear()
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", screen)
        S.eq("arm-control functional: --kind hierarchy still plants the title", (r.returncode, (jfile(os.path.join(rd, "control.json")) or {}).get("kind")), (0, "hierarchy"))
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "bogus", "--screen", screen)
        S.ok("arm-control functional: an unknown kind is exit 2 and a usage line", r.returncode == 2 and "usage: fwx control new" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_arm_control_review(R, S):
    """CodeRabbit's review of PR 198, on the arming. Seen red on 1b18fd7:
      FAIL: arm-control review: the dead page already exists: exit: got 0, want 1
      FAIL: arm-control review: the first dead page exists, the next is missing: the next is planted: got (0, '/projects-old'), want (0, '/projects-gone')
      FAIL: arm-control review: the plant's click stays on the start page: exit: got 0, want 1
      FAIL: arm-control review: the plant's click lands on another page than the dead one: exit: got 0, want 1
      FAIL: arm-control review: the probe session cannot be closed: says so, in one line: fwx control new: arm-control: no visible change ...
      FAIL: arm-control review: the final control.json cannot be written: exit: ...
      FAIL: arm-control review: a start page given decoded, the browser reports it encoded, the link leads nowhere: exit: got 0, want 1
    (the default call, in case_arm_control_functional, is the positive control of each: the same screen and fake, only what the page does differs)"""
    sc = Scene()
    sc.env["FWX_WALK_CONTROL_WAIT_S"] = "1"
    try:
        o = armed(sc, R, S, "arm-control review")
        if not o:
            return
        rd = o["run_dir"]
        screen = sc.url + "/board"
        shots = (jfile(os.path.join(rd, "run.json")) or {}).get("shots", "")

        def arm(env=None, screen=screen):
            sc.clear()
            r = sc.walk(R, "arm-control", "--run", rd, "--screen", screen, env=env)
            return r, jfile(os.path.join(rd, "control.json")) or {}

        def nothing_left(label):
            S.ok("%s: nothing is left a walker could meet" % label, not os.path.exists(os.path.join(rd, "control.json")) and not os.path.exists(os.path.join(shots, "init.js")))
        # (a) the proposed dead page must be missing, in the session with no plant, before it is planted
        label = "arm-control review: the dead page already exists"
        r, c = arm({"FAKE_DEAD": "exists"})
        S.eq(label + ": exit", r.returncode, 1)
        S.ok(label + ": the reason names the page and says it is not missing", "/projects-old" in r.stderr and "not missing" in r.stderr and len(r.stderr.strip().splitlines()) == 1, r.stderr)
        S.ok(label + ": the same reason on stdout as {armed: false}", (obj(r.stdout) or {}).get("armed") is False, r.stdout)
        nothing_left(label)
        r, c = arm({"FAKE_DEAD": "first"})
        S.eq("arm-control review: the first dead page exists, the next is missing: the next is planted", (r.returncode, c.get("dead")), (0, "/projects-gone"))
        S.ok("arm-control review: ... and the init script sends the click there",
             bool(c.get("script")) and '"/projects-gone"' in open(c["script"], encoding="utf-8").read())
        r, c = arm({"FAKE_DEAD": "soft"})
        S.eq("arm-control review: a page that answers 200 and draws a not-found text is missing", (r.returncode, c.get("dead")), (0, "/projects-old"))
        label = "arm-control review: the browser gives no status and the page is an ordinary one"
        r, c = arm({"FAKE_DEAD": "unknown"})
        S.eq(label + ": exit", r.returncode, 1)
        S.ok(label + ": the reason says it could not confirm the page is missing", "not missing" in r.stderr, r.stderr)
        nothing_left(label)
        # (d) the plant's click must land exactly on the dead page
        for mode, label in (("stay", "the plant's click stays on the start page"), ("other", "the plant's click lands on another page than the dead one")):
            r, c = arm({"FAKE_LINK": mode})
            S.eq("arm-control review: %s: exit" % label, r.returncode, 1)
            S.ok("arm-control review: %s: says it did not land on the dead page" % label,
                 "did not land on /projects-old" in r.stderr and screen in r.stderr and len(r.stderr.strip().splitlines()) == 1, r.stderr)
            nothing_left("arm-control review: " + label)
        # the probe session must close, both times, or the arming fails
        label = "arm-control review: the probe session cannot be closed"
        r, c = arm({"FAKE_CLOSE_RC": "1"})
        S.eq(label + ": exit", r.returncode, 1)
        S.ok(label + ": says so, in one line", "could not be closed" in r.stderr and len(r.stderr.strip().splitlines()) == 1, r.stderr)
        S.ok(label + ": the same reason on stdout as {armed: false}", (obj(r.stdout) or {}).get("armed") is False, r.stdout)
        nothing_left(label)
        # the final control.json cannot be written: the provisional plant is taken back
        label = "arm-control review: the final control.json cannot be written"
        os.makedirs(os.path.join(rd, "control.json.tmp"))
        r, c = arm()
        S.ok(label + ": exit is not 0", r.returncode != 0, "rc %d: %s" % (r.returncode, r.stdout[-200:]))
        nothing_left(label)
        os.rmdir(os.path.join(rd, "control.json.tmp"))
        # a start page given decoded, which the browser reports encoded: a link that leads nowhere is still refused
        label = "arm-control review: a start page given decoded, the browser reports it encoded, the link leads nowhere"
        r, c = arm({"FAKE_LINK": "stuck", "FAKE_HERE": "/caf%C3%A9"}, screen=sc.url + "/caf\u00e9")
        S.eq(label + ": exit", r.returncode, 1)
        S.ok(label + ": says the link does not leave the screen", "does not leave" in r.stderr, r.stderr)
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_arm_control_functional_plant(R, S):
    """The init script of the functional control, run by node against a page made of stubs: on the control's route a click on a link to the broken
    screen (any spelling of its path) goes to the dead page, with the click stopped before the page's own handlers (a router listens on the
    root, the plant on the window in the capture phase); on any other route, on any other link, off the app, for a link that opens a tab and
    for a click on no link, nothing happens. Seen red on master (no functional plant: control.json had no `link`, so there was nothing to run):
      FAIL: arm-control functional plant: node ran the init script: no record
    The unplanted route and the other link are the negative controls of the planted one."""
    if not shutil.which("node"):
        sys.stderr.write("NOT RUN, NOT ARMED: node missing: the functional plant's script was not run\n")
        return
    sc = Scene()
    sc.env["FWX_WALK_CONTROL_WAIT_S"] = "1"
    try:
        o = armed(sc, R, S, "arm-control functional plant")
        if not o:
            return
        rd = o["run_dir"]
        r = sc.walk(R, "arm-control", "--run", rd, "--screen", sc.url + "/board")
        S.eq("arm-control functional plant: exit", r.returncode, 0)
        c = jfile(os.path.join(rd, "control.json")) or {}
        harness = ("const handlers = [];\n"
                   "global.addEventListener = (type, fn, capture) => handlers.push({type, fn, capture});\n"
                   "const here = process.argv[3], at = JSON.parse(process.argv[4]);\n"
                   "const went = [];\n"
                   "global.location = {pathname: here, origin: 'http://app.test', assign: (u) => went.push(u)};\n"
                   "eval(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
                   "for (const a of at) if (a) a.hasAttribute = (n) => n === 'download' && !!a.download;\n"
                   "const out = {listeners: handlers.map((h) => [h.type, h.capture]), cases: []};\n"
                   "for (const a of at) {\n"
                   "  const seen = {prevented: 0, stopped: 0};\n"
                   "  const target = a === null ? {closest: () => null} : {closest: () => a};\n"
                   "  const e = {target, preventDefault() { seen.prevented++; }, stopImmediatePropagation() { seen.stopped++; }};\n"
                   "  went.length = 0;\n"
                   "  for (const h of handlers) if (h.type === 'click') h.fn(e);\n"
                   "  out.cases.push({went: went.slice(), prevented: seen.prevented, stopped: seen.stopped});\n"
                   "}\n"
                   "console.log(JSON.stringify(out));\n")
        hp = os.path.join(helpers.mkdtemp("fwx-walk-node-"), "harness.js")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(harness)
        links = [{"origin": "http://app.test", "pathname": "/projects", "target": ""},          # the broken link
                 {"origin": "http://app.test", "pathname": "/projects/", "target": "_self"},    # the same link, spelled with a slash
                 {"origin": "http://app.test", "pathname": "/contact", "target": ""},           # another link of the page
                 {"origin": "http://other.test", "pathname": "/projects", "target": ""},        # the same path on another site
                 {"origin": "http://app.test", "pathname": "/projects", "target": "_blank"},    # a link that opens a tab
                 {"origin": "http://app.test", "pathname": "/projects", "target": "", "download": True},  # a download of the same path (CodeRabbit)
                 None]                                                                          # a click on no link
        want_hit = {"went": ["/projects-old"], "prevented": 1, "stopped": 1}
        want_miss = {"went": [], "prevented": 0, "stopped": 0}

        def run_in(route):
            out = subprocess.run(["node", hp, c.get("script", os.devnull), route, json.dumps(links)], capture_output=True, text=True)
            return json.loads(out.stdout.strip().splitlines()[-1]) if out.stdout.strip() else None
        got = run_in("/board")
        S.ok("arm-control functional plant: node ran the init script", got is not None, "no record")
        if got is None:
            return
        S.eq("arm-control functional plant: it listens to clicks, in the capture phase", got["listeners"], [["click", True]])
        S.eq("arm-control functional plant: on the control's route the broken link goes to the dead page and the click is stopped",
             got["cases"][:2], [want_hit, want_hit])
        S.eq("arm-control functional plant: another link, another site, a link that opens a tab, a download of the same path and a click on no link are left alone",
             got["cases"][2:], [want_miss] * 5)
        S.eq("arm-control functional plant: on any other route nothing happens", run_in("/projects")["cases"], [want_miss] * 7)
        S.eq("arm-control functional plant: the route is compared without its trailing slash", run_in("/board/")["cases"][:1], [want_hit])
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


JUDGE_FINDINGS = {
    "w1": """# Findings (breaker)

### F1 · bug · minor
- Screen: %(url)s/board (width 1309, light, Chromium)
- Kind: observed
- Expected: the PROJECTS link opens the projects page
- Steps: 1. open %(url)s/board 2. click PROJECTS in the navigation
- Observed: the address became %(url)s/projects-old and the page says "404 | This page could not be found." (seen 3 of 3)
- Evidence: shots/f1.png

### F2 · layout · cosmetic
- Screen: %(url)s/board
- Observed: the footer text is small.

## Covered
the board.
""",
    "w2": """# Findings (breaker, second tramo)

### F1 · bug · major
- Observed: the contact form clears itself.

## Tooling
- clicking PROJECTS landed on %(url)s/projects-old (not filed: the click may have been the tool's).
""",
}


def case_control_judge(R, S):
    """`fwx control judge --run R FILE...`: whether the walkers found the planted functional fault, decided by code from what they wrote, not by
    an agent's reading: a finding block (`### F<n>`, not a note under Tooling) that names the dead page the plant sends the link to. It prints `{screen, found, finding, why, looked_at}`
    with `finding` as `<session>-F<n>` (the id `fwx walk converge` rows carry as `source`); exit 0 for found and for not found, 2 for a control
    that is not a functional one or no file, 1 for a file it cannot read. Seen red on master (there was no `control judge`; an agent judged):
      FAIL: control judge: the breaker's finding of the dead link: exit: got 2, want 0
      FAIL: control judge: the breaker's finding of the dead link: found: got None, want True
    A run whose breaker wrote only other findings, a note under Tooling that names the dead page, a finding that names the link and says nothing
    of a missing page, and a page whose name only starts like the dead one are the negative controls: each is `found: false`.
    (Only the dead page counts, whole: see case_control_judge_exact.)"""
    sc = Scene()
    try:
        o = armed(sc, R, S, "control judge")
        if not o:
            return
        rd = o["run_dir"]
        sc.env["FWX_WALK_CONTROL_WAIT_S"] = "1"
        r = sc.walk(R, "arm-control", "--run", rd, "--screen", sc.url + "/board")
        S.eq("control judge: the control is planted", r.returncode, 0)
        files = {}
        for k, text in JUDGE_FINDINGS.items():
            files[k] = os.path.join(rd, "findings-%s.md" % k)
            with open(files[k], "w", encoding="utf-8") as f:
                f.write(text % {"url": sc.url})

        def judge(*paths):
            r = sc.walk(R, "control-judge", "--run", rd, *paths)
            return r, obj(r.stdout) or {}
        label = "control judge: the breaker's finding of the dead link"
        r, j = judge(files["w1"])
        S.eq(label + ": exit", r.returncode, 0)
        S.eq(label + ": found, and which finding", (j.get("found"), j.get("finding")), (True, "w1-F1"))
        S.ok(label + ": says why, and how much it looked at", "projects-old" in str(j.get("why")) and j.get("looked_at") == {"files": 1, "findings": 2}, r.stdout)
        S.eq(label + ": and the screen", j.get("screen"), sc.url + "/board")
        S.eq(label + ": and the dead page it looked for (the workflow takes the note rows that name it)", j.get("dead"), "/projects-old")
        r, j = judge(files["w2"], files["w1"])
        S.eq("control judge: found in the second of two files, with the session of that file", (r.returncode, j.get("found"), j.get("finding"), (j.get("looked_at") or {}).get("files")),
             (0, True, "w1-F1", 2))
        # not found: other findings only; the dead page named only in a note under Tooling
        other = os.path.join(rd, "findings-w3.md")
        with open(other, "w", encoding="utf-8") as f:
            f.write("### F1 · bug · minor\n- Observed: the footer is small.\n\n## Tooling\n- clicking PROJECTS landed on %s/projects-old (not filed)\n" % sc.url)
        r, j = judge(other)
        S.eq("control judge: other findings, and the dead page only in a note under Tooling: not found", (r.returncode, j.get("found"), j.get("finding")), (0, False, None))
        S.eq("control judge: and it says it looked at one finding", j.get("looked_at"), {"files": 1, "findings": 1})
        # the link named with a missing page, no address
        named = os.path.join(rd, "findings-w4.md")
        with open(named, "w", encoding="utf-8") as f:
            f.write("### F3 · bug · major\n- Observed: clicking Projects in the nav shows a 404 page.\n")
        r, j = judge(named)
        S.eq("control judge: the link named with a 404 but not the dead page: not found (a real 404 never counts)", (j.get("found"), j.get("finding")), (False, None))
        named_ok = os.path.join(rd, "findings-w5.md")
        with open(named_ok, "w", encoding="utf-8") as f:
            f.write("### F1 · layout · minor\n- Observed: the Projects link is hard to read on a phone.\n")
        r, j = judge(named_ok)
        S.eq("control judge: the link named with no missing page: not found", j.get("found"), False)
        bare = os.path.join(rd, "findings-w7.md")
        with open(bare, "w", encoding="utf-8") as f:
            f.write("### F2 · bug · minor\n- Steps: 1. click the second item of the menu\n- Observed: the address bar reads %s/projects-old.\n" % sc.url)
        r, j = judge(bare)
        S.eq("control judge: the dead page named with no word of the link or of a missing page: found", (j.get("found"), j.get("finding")), (True, "w7-F2"))
        near = os.path.join(rd, "findings-w6.md")
        with open(near, "w", encoding="utf-8") as f:
            f.write("### F1 · bug · minor\n- Observed: %s/projects-older answers with a list.\n" % sc.url)
        r, j = judge(near)
        S.eq("control judge: a page whose name only starts like the dead one: not found", j.get("found"), False)
        # exits
        undecodable = os.path.join(rd, "findings-w8.md")
        with open(undecodable, "wb") as f:
            f.write(b"### F1 \xff\xfe\n- Observed: \x80\n")
        r, _ = judge(undecodable)
        S.ok("control judge: a file that is not text: exit 1 and the file named, no traceback (CodeRabbit; red on 1b18fd7: a UnicodeDecodeError traceback)",
             r.returncode == 1 and "findings-w8.md" in r.stderr and "Traceback" not in r.stderr, "rc %d: %s" % (r.returncode, r.stderr[-300:]))
        r, _ = judge()
        S.ok("control judge: no file: exit 2 and a usage line", r.returncode == 2 and "usage: fwx control judge" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        r, _ = judge(os.path.join(rd, "findings-none.md"))
        S.ok("control judge: a file that is not there: exit 1, and the file named", r.returncode == 1 and "findings-none.md" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        r = sc.walk(R, "arm-control", "--run", rd, "--kind", "hierarchy", "--screen", sc.url + "/board")
        r, _ = judge(files["w1"])
        S.ok("control judge: a hierarchy control is not judged by code: exit 2", r.returncode == 2 and "functional" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        os.remove(os.path.join(rd, "control.json"))
        r, _ = judge(files["w1"])
        S.ok("control judge: no control.json: exit 1 and the file named", r.returncode == 1 and "control.json" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


def case_control_judge_exact(R, S):
    """Review of PR 198, finding 1 (fails open) and finding 2. The judge counts a finding only for the planted dead route, as a whole path
    (`/about-old`, from a bare path or an address, with a query or punctuation after it), never for the link's own path or text: with the link
    `/` the path matched the `//` of any address, and `/about` matched `/about/team` and `/about.png`, so a real 404 counted as the control and
    `dropControl` took that real finding from the fixer. A note under Outside is read with the same rule (a walker is told to file what is outside
    its screens there, and the dead page is another route); the finding it gives is null (a note is no row to drop). A block ends at the next
    heading or section label, at a rule, or at a paragraph that is no field of the finding, so a plain-text Tooling or Outside after the last block
    is not part of it. CodeRabbit's review added: the route's case is kept (`/About-Old` is another route than `/about-old`), the whole address is read
    (IPv6 brackets; `/about-old;preview` is another route), an encoded and a decoded spelling are the same, and only a real label opens an Outside
    note (a sentence that starts with "Outside" does not). Seen red on 1b18fd7:
      FAIL: control judge exact: link /about: the dead route's name in another case (/About-Old is another route) is not the control: got (0, True, 'w1-F1'), want (0, False, None)
      FAIL: control judge exact: link /about: the dead route in an IPv6 address is the control: got (0, False, None), want (0, True, 'w1-F1')
      FAIL: control judge exact: link /about: a sentence that starts with Outside and names the dead route is not the control: got (0, True, None), want (0, False, None)
    Seen red on 355a8e5:
      FAIL: control judge exact: link /: a real 404 on another screen is not the control: got True, want False
      FAIL: control judge exact: link /about: a nested route (/about/team) is not the control: got True, want False
      FAIL: control judge exact: link /about: an image that is not found (/about.png) is not the control: got True, want False
      FAIL: control judge exact: link /about: the link's text and "not found" are not the control: got True, want False
      FAIL: control judge exact: link /about: a note under Outside that names the dead route: found: got (False, None), want (True, None)
      FAIL: control judge exact: a plain-text Tooling after the last block is not part of it: got True, want False"""
    def judge(ctl, *texts):
        rd = helpers.mkdtemp("fwx-walk-run-")
        helpers.write(rd, "control.json", json.dumps(dict({"screen": "http://localhost:3000/home", "path": "/home", "kind": "functional"}, **ctl)))
        paths = []
        for i, text in enumerate(texts):
            paths.append(os.path.join(rd, "findings-w%d.md" % (i + 1)))
            with open(paths[-1], "w", encoding="utf-8") as f:
                f.write(text)
        r = runner_walk(R, "control-judge", "--run", rd, *paths)
        return r, obj(r.stdout) or {}
    root = {"link": "/", "link_text": "Logo", "dead": "/index-old"}
    about = {"link": "/about", "link_text": "About", "dead": "/about-old"}

    def block(observed, screen="http://localhost:3000/home"):
        return "### F1 · bug · major\n- Screen: %s (width 1309)\n- Kind: observed\n- Observed: %s\n" % (screen, observed)
    for label, ctl, text in (
            ("link /: a real 404 on another screen", root, block("the avatar says 'page not found'", "http://localhost:3000/contact")),
            ("link /: a block with an address and a 404", root, block("the page returned 404", "http://localhost:3000/projects")),
            ("link /: a block that says does not exist", root, block("the image does not exist")),
            ("link /about: a nested route (/about/team)", about, block("GET /about/team returned 404")),
            ("link /about: an image that is not found (/about.png)", about, block("/about.png returned 404")),
            ("link /about: a route that only ends like the dead one (/team/about-old)", about, block("the address /team/about-old answers 404")),
            ("link /about: the link's text and \"not found\"", about, block("the About page shows 'image not found'")),
            ("link /about: the link and the dead page's name in prose", about, block("About: page not found")),
            ("link /about: a route that only starts like the dead one (/about-older)", about, block("the address /about-older answers 404")),
            ("link /about: the link's own path and a 404", about, block("clicking /about answers 404")),
            ("link /: the root path and a 404", root, block("the / route answers 404")),
            ("link /about: the dead route's name in another case (/About-Old is another route)", about, block("the address http://localhost:3000/About-Old answers 404")),
            ("link /about: the dead route with parameters (/about-old;preview)", about, block("it went to /about-old;preview (404)")),
            ("link /about: a sentence that starts with Outside and names the dead route", about, block("the footer is small") + "\nOutside navigation is excluded; /about-old is an example.\n")):
        r, j = judge(ctl, text)
        S.eq("control judge exact: %s is not the control" % label, (r.returncode, j.get("found"), j.get("finding")), (0, False, None))
    for label, ctl, text in (
            ("link /: the dead route in an address with a port", root, block("the address became http://localhost:3000/index-old and the page says 404")),
            ("link /about: the dead route as a bare path in backticks", about, block("it went to `/about-old` (404)")),
            ("link /about: the dead route with a query and a closing sentence", about, block("it went to http://localhost:3000/about-old?from=nav.")),
            ("link /about: the dead route, scheme and host in capitals, path as planted, with a slash", about, block("the address is HTTP://LOCALHOST:3000/about-old/")),
            ("link /about: the dead route in an IPv6 address", about, block("the address became http://[::1]:3000/about-old (404)")),
            ("link /about: the dead route in a Markdown link", about, block("it went to [the page](/about-old).")),
            ("link /about: the dead route in parentheses", about, block("it went to (/about-old) and 404")),
            ("link /caf%C3%A9: the dead route written decoded", {"link": "/caf%C3%A9", "link_text": "Cafe", "dead": "/caf%C3%A9-old"}, block("it went to /café-old (404)"))):
        r, j = judge(ctl, text)
        S.eq("control judge exact: %s is the control" % label, (r.returncode, j.get("found"), j.get("finding")), (0, True, "w1-F1"))
    # the Outside notes: a walker files what is outside its screens there, and the dead route is another route
    for label, tail in (("a heading", "## Outside\n- http://localhost:3000/about-old answers 404 (seen from /home)\n"),
                        ("a plain-text label", "Outside\n- /about-old answers 404\n"),
                        ("a bold label", "**Outside**\n- /about-old answers 404\n")):
        r, j = judge(about, block("the footer is small") + "\n## Covered\nthe home page\n\n" + tail)
        S.eq("control judge exact: link /about: a note under Outside (%s) that names the dead route: found, and no finding to drop" % label,
             (r.returncode, j.get("found"), j.get("finding")), (0, True, None))
        S.ok("control judge exact: link /about: ... and says it was the Outside note, of which file", "Outside" in str(j.get("why")) and "w1" in str(j.get("why")), r.stdout)
    for label, tail in (("a colon", "Outside: /about-old answers 404\n"), ("a bold label with a colon", "**Outside:** /about-old answers 404\n")):
        r, j = judge(about, block("the footer is small") + "\n" + tail)
        S.eq("control judge exact: link /about: an Outside note with %s: found, and no finding to drop" % label, (r.returncode, j.get("found"), j.get("finding")), (0, True, None))
    r, j = judge(about, "Outside navigation is excluded; /about-old is an example.\n")
    S.eq("control judge exact: link /about: a sentence that starts with Outside, with no finding at all, is not a note", (r.returncode, j.get("found")), (0, False))
    r, j = judge(about, block("the footer is small") + "\n## Outside\n- http://localhost:3000/about.png answers 404\n- /about/team answers 404\n")
    S.eq("control judge exact: link /about: a note under Outside about a real 404 is not the control", (r.returncode, j.get("found")), (0, False))
    # Tooling is no finding, wherever it starts, and it ends the block before it
    for label, tail in (("a heading", "## Tooling\n- the click landed on /about-old (not filed)\n"),
                        ("a plain-text label", "Tooling\n- the click landed on /about-old (not filed)\n"),
                        ("a paragraph that is no field", "\nThe click landed on /about-old, which I took for the tool.\n"),
                        ("a rule and a paragraph", "---\nnote: /about-old answered 404\n")):
        r, j = judge(about, block("the footer is small") + tail)
        S.eq("control judge exact: a plain-text Tooling after the last block is not part of it" if label == "a plain-text label"
             else "control judge exact: after the last block, %s is not part of it" % label, (r.returncode, j.get("found")), (0, False))
    # fields of a finding keep their lines (a numbered list, an indented continuation)
    r, j = judge(about, "### F2 · bug · major\n- Steps:\n  1. open /home\n  2. click About\n- Observed: the address became\n  /about-old and the page says 404\n- Evidence: x.png\n")
    S.eq("control judge exact: a finding's own indented lines are still read", (j.get("found"), j.get("finding")), (True, "w1-F2"))


LINK_VIEW = r"""
const view = JSON.parse(process.argv[3]);
const mk = (a, i) => ({
  origin: a.origin || "http://app.test", pathname: a.path, target: a.target || "", textContent: a.text || a.path,
  hasAttribute: (n) => n === "download" && !!a.download, click() { global.clicked = i; },
  getClientRects: () => (a.rects === 0 ? [] : [{}]),
  getBoundingClientRect: () => Object.assign({left: 10, top: 10, right: 110, bottom: 40, width: 100, height: 30}, a.box || {}),
  style: a.style || {},
});
const links = view.links.map(mk);
global.location = {pathname: view.here || "/home", origin: "http://app.test"};
global.innerWidth = 1309; global.innerHeight = 818;
global.getComputedStyle = (el) => Object.assign({display: "inline", visibility: "visible"}, el.style);
global.document = {querySelectorAll: (sel) => links.filter((l, i) => view.links[i].in.some((s) => sel.startsWith(s)) || sel === "a[href]")};
const answer = String(eval(process.argv[2]));
console.log(answer + (global.clicked === undefined ? "" : "#" + global.clicked));
"""


def case_link_pick_visible(R, S):
    """Review of PR 198, finding 3. The link the plant breaks is the one a walker can click at the walks' viewport (1309 x 818): a nav that is in the
    page but hidden (a mobile menu: display none, visibility hidden, no box, or off the screen to the left or right) is skipped for the next link.
    CodeRabbit's review added a link below the screen, and the click on the link the pick chose (the first of its path in the same order, with the
    same rules: not a link that opens a tab, not a download). Seen red on 1b18fd7:
      FAIL: link pick visible: a body link that opens a tab before the nav link: the click is on the very link the pick chose: got 'fwx:clicked#0', want 'fwx:clicked#1'
      FAIL: link pick visible: a link below the screen is skipped for the next link: got 'fwx:link|%2Fmenu|Menu', want ...
    Seen red on 355a8e5 (the first link of the page was picked whatever it looked like):
      FAIL: link pick visible: a hidden menu first (display none): picked '/menu' (fwx:link|%2Fmenu|Menu), want '/projects'
      FAIL: link pick visible: a link off the screen to the left: ...
    A page with only hidden links gives `fwx:missing` (no link, so the arming says target not found); a visible link first is the negative control."""
    if not shutil.which("node"):
        sys.stderr.write("NOT RUN, NOT ARMED: node missing: the link pick was not run\n")
        return
    code = subprocess.run([sys.executable, "-c", "import sys, json; sys.path.insert(0, sys.argv[1]); from fwx.commands import walk; print(json.dumps([walk.LINK_PICK_JS, walk.LINK_CLICK_JS % json.dumps('/projects')]))",
                           os.path.join(R.root, "lib")], capture_output=True, text=True)
    if not S.ok("link pick visible: the pick and click code was read from walk.py", code.returncode == 0 and code.stdout.strip(), code.stderr[-300:]):
        return
    pick, click = json.loads(code.stdout)
    hp = os.path.join(helpers.mkdtemp("fwx-walk-node-"), "harness.js")
    with open(hp, "w", encoding="utf-8") as f:
        f.write(LINK_VIEW)

    def run(js, links):
        out = subprocess.run(["node", hp, js, json.dumps({"links": links})], capture_output=True, text=True)
        return out.stdout.strip().splitlines()[-1] if out.stdout.strip() else "error: " + out.stderr[-200:]
    good = {"path": "/projects", "text": "Projects", "in": ["nav"]}
    for label, hidden in (("a hidden menu first (display none)", {"style": {"display": "none"}, "rects": 0}),
                          ("a link with visibility hidden", {"style": {"visibility": "hidden"}}),
                          ("a link with no box (width 0)", {"box": {"width": 0, "height": 0, "right": 10, "bottom": 10}}),
                          ("a link off the screen to the left", {"box": {"left": -300, "right": -200}}),
                          ("a link off the screen to the right", {"box": {"left": 1400, "right": 1500}}),
                          ("a link in an element with no layout (no client rects)", {"rects": 0})):
        links = [dict({"path": "/menu", "text": "Menu", "in": ["nav"]}, **hidden), good]
        got = run(pick, links)
        S.eq("link pick visible: %s: skipped for the next link" % label, got, "fwx:link|%2Fprojects|Projects")
        links = [dict({"path": "/projects", "text": "Projects", "in": ["nav"]}, **hidden)]
        S.eq("link pick visible: %s, alone: no link" % label, run(pick, links), "fwx:missing")
        S.eq("link pick visible: %s: the click finds no link to it either" % label, run(click, links), "fwx:nolink")
    S.eq("link pick visible: a visible link first is picked (the first)", run(pick, [{"path": "/menu", "text": "Menu", "in": ["nav"]}, good]), "fwx:link|%2Fmenu|Menu")
    S.eq("link pick visible: the click finds the visible link", run(click, [good]), "fwx:clicked#0")
    # CodeRabbit: a link below the screen (a closed menu translated down), and the click on the very link the pick chose
    S.eq("link pick visible: a link below the screen is skipped for the next link",
         run(pick, [{"path": "/menu", "text": "Menu", "in": ["nav"], "box": {"top": 900, "bottom": 940}}, good]), "fwx:link|%2Fprojects|Projects")
    nav = {"path": "/projects", "text": "Projects", "in": ["nav"]}
    for label, first in (("a body link that opens a tab before the nav link", {"path": "/projects", "text": "Body", "in": [], "target": "_blank"}),
                         ("a body download of the same path before the nav link", {"path": "/projects", "text": "Body", "in": [], "download": True}),
                         ("a visible body link of the same path before the nav link", {"path": "/projects", "text": "Body", "in": []}),
                         ("a nav link that opens a tab before the nav link", {"path": "/projects", "text": "Tab", "in": ["nav"], "target": "_blank"}),
                         ("a nav download of the same path before the nav link", {"path": "/projects", "text": "File", "in": ["nav"], "download": True})):
        S.eq("link pick visible: %s: the pick is the nav link" % label, run(pick, [first, nav]), "fwx:link|%2Fprojects|Projects")
        S.eq("link pick visible: %s: the click is on the very link the pick chose" % label, run(click, [first, nav]), "fwx:clicked#1")


def case_functional_pictures(R, S):
    """A functional plant changes nothing a screenshot shows, so the pictures a walker took of the control's screen are the app's own and a
    genuine finding on that screen keeps them (the hierarchy plant's pictures are left out because the title in them is the plant's). A
    control.json with no `kind` is the older hierarchy control, as before. Seen red on master (the pictures of the control's screen were left
    out whatever the plant):
      FAIL: functional pictures: a finding on the control's screen keeps its walker picture: got [], want ['.../walker-1.png']
      FAIL: functional pictures: a capture of the control's route is not listed: got ['.../on-board.png'], want []
    The same call with `kind: hierarchy` is the negative control (the picture is left out, and the existing case holds the rest)."""
    rd = helpers.mkdtemp("fwx-walk-run-")
    os.makedirs(os.path.join(rd, "shots"))
    pic = os.path.join(rd, "shots", "walker-1.png")
    with open(pic, "wb") as fh:
        fh.write(PNG)
    row = {"id": "T1-1", "file": "src/a.ts", "line": 3, "claim": "c", "evidence": [pic, "the form clears"], "severity": "major", "screen": "/board",
           "verdict": "CONFIRMED", "expected": "x", "type": "bug", "kind": "observed"}
    helpers.write(rd, "verified-T1.json", json.dumps({"findings": [row]}))
    for kind, want, dropped in (("functional", [pic, "the form clears"], None), ("hierarchy", ["the form clears"], [pic])):
        helpers.write(rd, "control.json", json.dumps({"screen": "http://localhost:3000/board", "path": "/board", "kind": kind, "script": os.path.join(rd, "init.js")}))
        r = runner_walk(R, "findings", "--run", rd)
        got = (jfile(os.path.join(rd, "fix.json")) or [{}])[0]
        S.eq("functional pictures: %s control: exit" % kind, r.returncode, 0)
        S.eq("functional pictures: a finding on the control's screen keeps its walker picture" if kind == "functional"
             else "functional pictures: a hierarchy control still leaves it out", (got.get("evidence"), got.get("evidence_dropped")), (want, dropped))
    # `ab` lists the pictures of the control's route only for a plant that restyles the page
    sc = Scene()
    try:
        o = armed(sc, R, S, "functional pictures")
        if not o:
            return
        rd = o["run_dir"]
        shots = jfile(os.path.join(rd, "run.json"))["shots"]
        listing = os.path.join(rd, "control-pictures.txt")
        for kind in ("functional", "hierarchy"):
            if os.path.exists(listing):
                os.remove(listing)
            sc.walk(R, "ab", "--run", rd, "w2", "close")
            helpers.write(rd, "init.js", "//")
            helpers.write(rd, "control.json", json.dumps({"screen": sc.url + "/board", "path": "/board", "kind": kind, "script": os.path.join(rd, "init.js")}))
            shot = os.path.join(shots, "on-board-%s.png" % kind)
            r = sc.walk(R, "ab", "--run", rd, "w2", "screenshot", env={"FAKE_PAGE_URL": sc.url + "/board", "FAKE_SHOT_PATH": shot})
            seen = [ln for ln in open(listing, encoding="utf-8").read().splitlines() if ln] if os.path.exists(listing) else []
            S.eq("functional pictures: a capture of the control's route is %s (%s control)" % ("not listed" if kind == "functional" else "listed", kind),
                 (r.returncode, seen), (0, [] if kind == "functional" else [shot]))
        sc.walk(R, "down", "--run", rd)
    finally:
        sc.stop()


class Pages:
    """A toy app on a port chosen free at run time, in a thread of this process: /ok answers 200, /docs/docs 404, /go-local redirects to /ok
    and /go-away to a host that is not local. `hits` lists the paths it was asked for."""

    def __init__(self, port=0):
        import http.server
        import threading
        outer = self
        self.hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.hits.append(self.path)
                # /go-away leaves for an address that is not local by name (127.0.0.2) and that nothing listens at, so a probe that followed it
                # would fail on the refused connection, whatever a runner's resolver does with a name: with example.test here, a CI resolver
                # that sent it back in a loop made the followed redirect end as the 302 the test wants, and the mutant "a redirect off the app is
                # followed" passed all 38 checks (CI run 45746798155)
                code, loc = {"/go-local": (302, outer.url + "/ok"), "/go-away": (302, "http://127.0.0.2:1/ok"),
                             "/docs/docs": (404, None)}.get(self.path, (200, None))
                self.send_response(code)
                if loc:
                    self.send_header("Location", loc)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


def take_over(sc):
    """A Pages server on the toy app's own port, once `up` armed: the screens of check-screens must be on the app's origin, so the toy app's server
    (a plain file server that `up` started) is stopped and this one answers there instead."""
    sc.stop()
    for _ in range(50):
        try:
            return Pages(sc.port)
        except OSError:
            time.sleep(0.1)
    raise OSError("the toy app's port did not come free")


def declare_login(sc):
    path = os.path.join(sc.repo, ".claude", "fwx.json")
    cfg = jfile(path)
    cfg["project"]["app_run"]["login"] = "python3 login.py"
    helpers.write(sc.repo, ".claude/fwx.json", json.dumps(cfg))


def case_check_screens(R, S):
    """F-1: `fwx walk check-screens --run R --screens JSON` asks each screen through the probe `up` uses (the app's `run` prefix, local
    redirects followed, any other redirect refused) and exits 1 naming each screen that does not answer 2xx. Seen red before it existed
    (the walk went on to walk /docs/docs for 13 minutes in the rehearsal; every call exited 2 with the usage line):
      FAIL: check-screens: all answer 200: exit: got 2, want 0
      FAIL: check-screens: one answers 404: exit: got 2, want 1
      FAIL: check-screens: one answers 404: stderr names the screen and the status: rc 2: fwx walk: usage ...
    The all-200 call is the negative control of the 404 one: same command, same toy app, only the path differs."""
    sc = Scene()
    pg = None
    try:
        o = armed(sc, R, S, "check-screens")
        if not o:
            return
        rd = o["run_dir"]
        pg = take_over(sc)

        def check(*paths):
            r = sc.walk(R, "check-screens", "--run", rd, "--screens", json.dumps([p if "://" in p else pg.url + p for p in paths]))
            return r, obj(r.stdout) or {}
        r, out = check("/ok", "/other")
        S.eq("check-screens: all answer 200: exit", r.returncode, 0)
        S.eq("check-screens: all answer 200: JSON", (out.get("checked"), out.get("bad"), [x.get("status") for x in out.get("screens", [])]), (2, 0, [200, 200]))
        r, out = check("/ok", "/docs/docs", "/other")
        S.eq("check-screens: one answers 404: exit", r.returncode, 1)
        S.ok("check-screens: one answers 404: stderr names the screen and the status", pg.url + "/docs/docs" in r.stderr and "404" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        S.ok("check-screens: one answers 404: stderr does not name the screens that answer", "/ok" not in r.stderr and "/other" not in r.stderr, r.stderr)
        S.eq("check-screens: one answers 404: JSON says which", [(x.get("url"), x.get("status"), x.get("ok")) for x in out.get("screens", [])],
             [(pg.url + "/ok", 200, True), (pg.url + "/docs/docs", 404, False), (pg.url + "/other", 200, True)])
        S.eq("check-screens: one answers 404: checked and bad", (out.get("checked"), out.get("bad")), (3, 1))
        r, out = check("/go-local")
        S.eq("check-screens: a redirect to a local host is followed: exit", r.returncode, 0)
        S.eq("check-screens: a redirect to a local host is followed: the final status", [x.get("status") for x in out.get("screens", [])], [200])
        r, out = check("/go-away")
        S.eq("check-screens: a redirect to a host that is not local is not followed: exit", r.returncode, 1)
        S.ok("check-screens: a redirect to a host that is not local is not followed: it names the screen and the redirect's status",
             pg.url + "/go-away" in r.stderr and "302" in r.stderr, r.stderr)
        r, out = check("/docs/docs", "/go-away", "/ok")
        S.ok("check-screens: every bad screen is named, not the first", pg.url + "/docs/docs" in r.stderr and pg.url + "/go-away" in r.stderr, r.stderr)
        pg.hits.clear()
        r, out = check("http://example.test/ok", "file:///etc/hostname", "/ok")
        S.eq("check-screens: a screen that is not on the app: exit", r.returncode, 1)
        S.ok("check-screens: a screen that is not on the app: named, and not asked", "example.test/ok" in r.stderr and "file:///etc/hostname" in r.stderr
             and "not on the app" in r.stderr and "etc/hostname" not in "".join(pg.hits), "rc %d: %s hits %r" % (r.returncode, r.stderr, pg.hits))
        pg.hits.clear()
        r, out = check("/ok", "/ok")
        S.eq("check-screens: a screen listed twice is asked once", (out.get("checked"), pg.hits), (1, ["/ok"]))
        # A screen is text an agent wrote: spaces and non-ASCII characters are quoted as a browser would, so a healthy page is not failed.
        # Seen red on 26d1cf6: FAIL: check-screens: a space and non-ASCII characters are quoted: exit: got 1, want 0
        #   (screen http://127.0.0.1:P/sp ace is not answered: error: URL can't contain control characters. '/sp ace' ...)
        pg.hits.clear()
        r, out = check("/sp ace", "/caf\u00e9", "/q?q=hello world")
        S.eq("check-screens: a space and non-ASCII characters are quoted: exit", r.returncode, 0)
        S.eq("check-screens: a space and non-ASCII characters are quoted: what the app was asked", pg.hits, ["/sp%20ace", "/caf%C3%A9", "/q?q=hello%20world"])
        # A screen is on the app's own origin: another local port (another service) or a port that is no number is refused, named, not asked.
        # Seen red on 26d1cf6: FAIL: check-screens: a screen on another local port: never asked: got ['/ok'], want []
        other = Pages()
        try:
            r, out = check(other.url + "/ok", "http://127.0.0.1:notaport/ok", "/ok")
            S.eq("check-screens: a screen on another local port: exit", r.returncode, 1)
            S.ok("check-screens: a screen on another local port: both refused screens named, 'not on the app', one line each",
                 other.url + "/ok" in r.stderr and "notaport" in r.stderr and r.stderr.count("not on the app") == 2 and len(r.stderr.strip().splitlines()) == 2, r.stderr)
            S.eq("check-screens: a screen on another local port: never asked", other.hits, [])
        finally:
            other.stop()
        # No status is not a pass: a refused connection is named as not answered (fail closed). The server is stopped for it.
        gone = pg.url
        pg.stop()
        pg = None
        r, out = check(gone + "/ok")
        S.eq("check-screens: a refused connection: exit", r.returncode, 1)
        S.ok("check-screens: a refused connection: named as not answered, with the reason", "screen %s/ok is not answered: error" % gone in r.stderr, r.stderr)
        S.eq("check-screens: a refused connection: the row is not ok and has no number", [(x.get("ok"), isinstance(x.get("status"), int)) for x in out.get("screens", [])], [(False, False)])
        # nothing to look at is a refusal, not a pass; a usage error is exit 2
        for label, argv in (("an empty list", ["--screens", "[]"]), ("not JSON", ["--screens", "nope"]), ("a list of numbers", ["--screens", "[1]"]), ("no --screens", [])):
            r = sc.walk(R, "check-screens", "--run", rd, *argv)
            S.ok("check-screens: %s: exit 2 and a usage line" % label, r.returncode == 2 and "usage: fwx walk check-screens" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        r = sc.walk(R, "check-screens", "--screens", "[]")
        S.eq("check-screens: no --run: exit 2", r.returncode, 2)
        sc.walk(R, "down", "--run", rd)
    finally:
        if pg:
            pg.stop()
        sc.stop()
    # An app that declares a login: the probe has no demo session, so what a screen answers says nothing about the walk. Nothing is asked, the
    # command says NOT RUN, NOT ARMED per screen and exits 0, and the workflow goes on as it did before check-screens existed.
    # Seen red on 26d1cf6: FAIL: check-screens login: exit: got 1, want 0 (screen .../docs/docs answers 404, the app's own login page answered 404 to the probe)
    sc = Scene()
    pg = None
    try:
        declare_login(sc)
        o = armed(sc, R, S, "check-screens login")
        if not o:
            return
        pg = take_over(sc)
        r = sc.walk(R, "check-screens", "--run", o["run_dir"], "--screens", json.dumps([pg.url + "/ok", pg.url + "/docs/docs"]))
        out = obj(r.stdout) or {}
        S.eq("check-screens login: exit", r.returncode, 0)
        S.ok("check-screens login: NOT RUN, NOT ARMED on stdout and stderr, with the reason", str(out.get("not_run")).startswith("NOT RUN, NOT ARMED: ") and "app_run.login" in str(out.get("not_run"))
             and "NOT RUN, NOT ARMED: " in r.stderr, "%s | %s" % (r.stdout, r.stderr))
        S.eq("check-screens login: every screen is listed as not checked", [(x.get("url"), x.get("checked")) for x in out.get("screens", [])],
             [(pg.url + "/ok", False), (pg.url + "/docs/docs", False)])
        S.eq("check-screens login: nothing looked at, nothing bad", (out.get("checked"), out.get("bad")), (0, 0))
        S.eq("check-screens login: the app was not asked", pg.hits, [])
        sc.walk(R, "down", "--run", o["run_dir"])
    finally:
        if pg:
            pg.stop()
        sc.stop()
    # the probe runs from where the app lives: through the app's `run` prefix, as the selftest's does
    sc = Scene(prefix="fakerig run --")
    pg = None
    try:
        o = armed(sc, R, S, "check-screens prefix")
        if not o:
            return
        pg = take_over(sc)
        sc.clear()
        r = sc.walk(R, "check-screens", "--run", o["run_dir"], "--screens", json.dumps([pg.url + "/ok"]))
        S.eq("check-screens prefix: exit", r.returncode, 0)
        S.ok("check-screens prefix: the screen was asked through the rig prefix", [c["prog"] for c in sc.calls()] == ["fakerig"] and pg.hits == ["/ok"],
             "%r hits %r" % ([c["prog"] for c in sc.calls()], pg.hits))
        sc.walk(R, "down", "--run", o["run_dir"])
    finally:
        if pg:
            pg.stop()
        sc.stop()


def case_check_screens_apps(R, S):
    """A run with several apps (one per walker, `container`): each screen belongs to the app whose host (or its local alias) AND port it has, and is
    asked through that app's own run prefix. A single-app run (case_check_screens) is the same rule with one app. Seen red on 74eff2f (the host and
    the port were matched against two sets of the whole run, and every screen went through the first app's prefix):
      FAIL: check-screens apps: each screen is probed through the run prefix of the app that owns it (only the second app has one): got [], want ['fakerig']
      FAIL: check-screens apps: a screen on the first app's host and the second app's port is refused: exit: got 0, want 1
    A screen of the second app through the second app's prefix is the negative control of both."""
    sc = Scene()
    one, two = Pages(), Pages()
    try:
        rd = os.path.join(sc.run_dir_root, "multi")
        a_url, b_url = "http://a.localhost:%d" % int(one.url.rsplit(":", 1)[1]), "http://b.localhost:%d" % int(two.url.rsplit(":", 1)[1])
        helpers.write(rd, "run.json", json.dumps({"armed": True, "repo": sc.repo, "factory": False, "container": True, "run": "", "url": a_url,
                                                  "hosts": ["a.localhost", "b.localhost", "localhost", "127.0.0.1"],
                                                  "apps": [{"name": "w-1", "url": a_url, "run": ""}, {"name": "w-2", "url": b_url, "run": "fakerig run --"}]}))
        sc.clear()
        r = sc.walk(R, "check-screens", "--run", rd, "--screens", json.dumps([one.url + "/ok", two.url + "/ok"]))
        S.eq("check-screens apps: a screen of each app: exit", r.returncode, 0)
        S.eq("check-screens apps: each screen is probed through the run prefix of the app that owns it (only the second app has one)",
             [c["prog"] for c in sc.calls()], ["fakerig"])
        S.eq("check-screens apps: and both were asked", (one.hits, two.hits), (["/ok"], ["/ok"]))
        one.hits.clear()
        two.hits.clear()
        cross = "http://a.localhost:%s/ok" % two.url.rsplit(":", 1)[1]
        r = sc.walk(R, "check-screens", "--run", rd, "--screens", json.dumps([cross]))
        S.eq("check-screens apps: a screen on the first app's host and the second app's port is refused: exit", r.returncode, 1)
        S.ok("check-screens apps: a screen on the first app's host and the second app's port is refused: named, 'not on the app', not asked",
             cross in r.stderr and "not on the app" in r.stderr and one.hits == [] and two.hits == [], "%s hits %r %r" % (r.stderr, one.hits, two.hits))
    finally:
        one.stop()
        two.stop()
        sc.stop()


class Looks:
    """A port where every connection is counted and closed at once: nothing answers there, so each look at the app (`answering`) is one connection
    and the count is how many times the wait looked, whatever the speed of the machine."""

    def __init__(self):
        import threading
        self.count = 0
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(16)
        self.sock.settimeout(0.05)
        self.url = "http://127.0.0.1:%d" % self.sock.getsockname()[1]
        self.done = False
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while not self.done:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.count += 1
            conn.close()

    def stop(self):
        self.done = True
        self.thread.join(5)
        self.sock.close()


def case_poll(R, S):
    """FWX_WALK_POLL_S is the pause between two looks at the app (default 0.5 s). The case counts the looks the wait makes at an app that never
    answers, in a window of 4 s (FWX_WALK_WAIT_S): with a pause of 2 s that is the look before `up`, the first look after it and one more, so
    at most 4 connections and at least 2; a wait that ignores the variable and pauses 0.5 s looks about nine times. Counting looks does not depend
    on how fast the machine is (the first version measured that `up` took at least 2 s with an app answering after a second, and its mutant, a
    wait that ignores the variable, passed that bound on a slow runner: `FAIL: control poll: the wait for the app ignores FWX_WALK_POLL_S: the case
    fails: the mutant passed all 8 checks`). Seen red on the base walk.py (no knob, the pause was a fixed 0.5 s):
      FAIL: poll: FWX_WALK_POLL_S=2: the pause between two looks is 2 s, so the wait looked at most 4 times in 4 s: counted 9 looks
      FAIL: poll: the module reads FWX_WALK_POLL_S: unset: got "AttributeError: module 'fwx.commands.walk' has no attribute 'POLL_S'", want '0.5 0.5'"""
    sc = Scene()
    looks = Looks()
    try:
        app = json.dumps({"up": "true", "run": "", "down": "true", "url": looks.url})
        r, o = sc.up(R, "--app", app, env={"FWX_WALK_POLL_S": "2", "FWX_WALK_WAIT_S": "4"})
        S.ok("poll: an app that never answers: up gives up, naming the wait", r.returncode == 1 and "nothing answered" in r.stderr, "rc %d: %s" % (r.returncode, r.stderr))
        S.ok("poll: FWX_WALK_POLL_S=2: the pause between two looks is 2 s, so the wait looked at most 4 times in 4 s", looks.count <= 4, "counted %d looks" % looks.count)
        S.ok("poll: and it did look (looking at nothing is no pass)", looks.count >= 2, "counted %d looks" % looks.count)
    finally:
        looks.stop()
        sc.stop()
    # the module's own reading of the variable: unset 0.5, a number above 0 taken, anything else ignored
    probe = "import sys; sys.path.insert(0, %r); from fwx.commands import walk; print(walk.POLL_S, walk.SETTLE_POLL_S)" % os.path.join(R.root, "lib")
    for label, value, want in (("unset", None, "0.5 0.5"), ("0.05", "0.05", "0.05 0.05"), ("not a number", "abc", "0.5 0.5"), ("zero", "0", "0.5 0.5"),
                               ("negative", "-1", "0.5 0.5"), ("a minute and more", "61", "0.5 0.5")):
        e = helpers.clean_env(**({"FWX_WALK_POLL_S": value} if value else {}))
        if value is None:
            e.pop("FWX_WALK_POLL_S", None)
        r = subprocess.run([PY, "-c", probe], env=e, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        got = r.stdout.strip() if r.returncode == 0 else (r.stderr.strip().splitlines() or [""])[-1]
        S.eq("poll: the module reads FWX_WALK_POLL_S: %s" % label, got, want)


CASES = [case_url_guard, case_probe, case_run_prefix, case_up, case_ab_guard, case_ab_session, case_ab_commands, case_ab_viewport, case_run_empty, case_pw, case_hygiene, case_arm_control, case_arm_control_readback, case_down_count,
         case_off, case_container, case_cap, case_factory, case_findings, case_review_page, case_review_answers, case_sweep,
         case_usage, case_rollback_env, case_up_restart, case_finding_ids, case_review_recheck, case_arm_control_root, case_planted_captures, case_findings_control_pictures,
         case_arm_control_launch_path, case_arm_control_functional, case_arm_control_review, case_arm_control_functional_plant, case_control_judge, case_control_judge_exact, case_link_pick_visible, case_functional_pictures,
         case_check_screens, case_check_screens_apps, case_poll]

W = "lib/fwx/commands/walk.py"
# (name, case, old text, new text, the FAIL text it must produce); each `old` is in walk.py exactly once, and a control whose `old`
# has gone is an error, never a silent pass. The first eleven are the unit's controls, in its order.
MUTANTS = [
    ("poll: the wait for the app ignores FWX_WALK_POLL_S", case_poll, "        time.sleep(POLL_S)\n    return False", "        time.sleep(0.5)\n    return False",
     "poll: FWX_WALK_POLL_S=2: the pause between two looks is 2 s"),
    ("poll: a bad value is taken", case_poll, "    return v if 0 < v <= 60 else 0.5", "    return v", "poll: the module reads FWX_WALK_POLL_S: zero"),
    ("1 url guard", case_url_guard, 'if a["url"] and not local_host(a["url"]):', "if False:", "url guard: up with https://app.example.test: exit: got 1, want 2"),
    ("2 probe", case_probe, 'if a["url"] and answering(a["url"], a["run"], repo):', "if False:", "probe: a server already answering: exit: got 1, want 2"),
    ("2 pre-up asked from the host", case_run_prefix, 'if a["url"] and answering(a["url"], a["run"], repo):', 'if a["url"] and answering(a["url"]):',
     "run prefix: a host server the prefix cannot see: up armed"),
    ("2 post-up asked from the host", case_run_prefix, 'if not wait_for(a["url"], a["run"], repo):', 'if not wait_for(a["url"]):',
     "run prefix: the app answers inside the prefix only after up: up armed"),
    ("2 guard off inside the prefix", case_run_prefix, 'if a["url"] and answering(a["url"], a["run"], repo):', "if False:",
     "run prefix: an app already answering inside the prefix: exit: got 0, want 2"),
    ("3 refused flags", case_ab_guard, 'REFUSED_FLAGS = ("--cdp", "--auto-connect", "--profile", "--headed")', "REFUSED_FLAGS = ()",
     "ab guard: snapshot --cdp 9222: exit"),
    ("3 refused words", case_ab_guard, 'REFUSED_WORDS = ("connect", "auth", "batch", "chat")', "REFUSED_WORDS = ()", "ab guard: connect 9222: exit"),
    ("3 no idle timeout", case_ab_guard, '"--idle-timeout", IDLE_TIMEOUT, ', "", "ab guard: snapshot -i: carries --idle-timeout"),
    ("3 no font flag", case_ab_guard, '"--args", FONT_ARGS, ', "", "ab guard: snapshot -i: carries --font-render-hinting=none"),
    ("3 open url unchecked", case_ab_guard, "urls = words[at + 1:]", "urls = []", "ab guard: open https://a.example.test: exit"),
    ("3 eval url unchecked", case_ab_guard, "urls += [m for c in code for m in URL_IN_CODE.findall(c)]", "pass",
     "ab guard: eval location = 'https://a.example.test/x': exit"),
    ("3 leading flag shifts command", case_ab_guard, 'return "%s before the command word is refused: write the command first" % t', "break",
     "ab guard: --timeout 5000 --headers x read https://evil.example/: exit"),
    ("3 --state value shifts command", case_ab_guard, 'elif t in ("--enable", "--state"):', 'elif t == "--enable":',
     "dashboard: exit"),
    ("3 eval --base64= unchecked", case_ab_guard, 't.split("=", 1)[1] if t.startswith("--base64=") else', 'None if t.startswith("--base64=") else',
     "ab guard: eval --base64="),
    ("3 eval -b attached unchecked", case_ab_guard, 't[2:] if t.startswith("-b") and len(t) > 2 else None)', "None)",
     "ab guard: eval -b"),
    ("3 state anywhere", case_ab_guard, 'if not inside(path, run["run_dir"]):', "if False:", "ab guard: --state /etc/passwd open"),
    ("3 own flags by the caller", case_ab_guard, 'if flag_in(t, OWN_FLAGS) or (pw and flag_in(t, ("-s",))):', "if False:",
     "ab guard: snapshot --namespace other: exit"),
    ("3 caller's AGENT_BROWSER_ kept", case_ab_guard, 'e = {k: v for k, v in os.environ.items() if not k.startswith("AGENT_BROWSER_")}',
     "e = dict(os.environ)", "ab guard: AGENT_BROWSER_PROFILE from the caller is dropped"),
    ("4 count without the environment", case_down_count, 'marked = marked or any(e.partition(b"=")[2] == ns.encode() for e in f.read().split(b"\\0"))',
     "marked = marked or False", "down: a process with the run's mark in its environment: exit: got 0, want 1"),
    ("4 left does not fail down", case_down_count, "return res, 0 if ok and not left else 1", "return res, 0 if ok else 1",
     "down: a process with the run's mark in its environment: exit: got 0, want 1"),
    ("5 switch ignored", case_off, 'if not cfg["integrations"].get("agent_browser"):', "if False:", "switch off: exit and JSON"),
    ("6 run '' as a prefix", case_run_empty, 'prefix = shlex.split(app["run"])\n    seen = ',
     'prefix = [app["run"]]\n    seen = ', 'run "": ab was called'),
    ("6 run '' as absent", case_run_empty, '"run": apps[0]["run"], "hosts"', '"run": apps[0]["run"] or None, "hosts"', 'run "": run is the empty string'),
    ("7 one app for two walkers", case_container, 'names = [ns + "-w%d" % k for k in range(1, cap["allowed"] + 1)] if container else [ns]',
     'names = [ns + "-w1"] if container else [ns]', "container: 1 app for 2 walkers: got 1, want 2"),
    ("7 containers not removed", case_container, 'subprocess.run(["docker", "rm", "-f", n], capture_output=True, text=True)', "pass",
     "container: down removed both by their exact names"),
    ("7 containers left not a failure", case_container, 'ok = ok and containers["left"] == []', "ok = ok",
     "container: a container still there after down: exit 1 and counted"),
    ("7 a cap of 0 still starts", case_container, 'cap = config.cap(cfg, "ui-walker", unattended=factory)', "cap = 3", "container: a cap of 0: exit 2 naming the key"),
    ("8 factory variable ignored", case_factory, 'factory = os.environ.get("FWX_FACTORY_CONTAINER") == "1"', "factory = False",
     "factory: host app_run used in container mode"),
    ("8 run dir outside the job dir", case_factory, 'run_dir = os.path.join(os.path.abspath(o["--dir"]), "ui-walk", "%d-%d" % (part, rnd))',
     'run_dir = os.path.join(repo, "ui-walk", "%d-%d" % (part, rnd))', "factory: run dir outside the job dir"),
    ("8 factory down is app_run's", case_factory, '"down": shlex.quote(os.path.join(FACTORY_UI_DIR, "down"))', '"down": "python3 down.py x"',
     "factory: down ran the image's down and not app_run's"),
    ("9 contradicted in fix.json", case_findings, 'if verdict in ("CONFIRMED", "PLAUSIBLE"):', 'if verdict in ("CONFIRMED", "PLAUSIBLE", "CONTRADICTED"):',
     "findings: contradicted finding in fix.json"),
    ("9 no files is fine", case_findings, "if not files:", "if False:", "findings: no verified-*.json is exit 2"),
    ("10 ids numbered", case_review_page, '"items": items})', '"items": [dict(i, id="%02d" % n) for n, i in enumerate(items, 1)]})',
     "review page: item ids 01,02,03, want F1,F2,F3"),
    ("10 clip kept as webm", case_review_page, 'return [{"src": name, "caption": "clip"}], []', 'return [{"src": name[:-5] + ".webm", "caption": "clip"}], []',
     "review page: figure src is .webm"),
    ("10 no ffmpeg run anyway", case_review_page, 'if not shutil.which("ffmpeg"):', "if False:", "review page: no ffmpeg: exit"),
    ("10 unknown fixed id", case_review_page, 'if x["id"] not in fix:', "if False:", "review page: a fixed id that is no finding is exit 2"),
    ("10 missing picture", case_review_page, "if not os.path.isfile(p):", "if False:", "review page: an evidence image that is missing is exit 2"),
    ("10 no choices on a fix", case_review_page, "notes, choices=True))", "notes))", "review page: a fix has the choices ok, redo and not_defect"),
    ("10 no needs_note", case_review_page, "item.update(options=[dict(c) for c in FIX_CHOICES], needs_note=list(NEEDS_NOTE))",
     "item.update(options=[dict(c) for c in FIX_CHOICES])", "review page: redo and not_defect need a note"),
    ("11 unanswered counted", case_review_answers, 'pick = a.get("pick")', 'pick = a.get("pick") or "ok"', "review answers: what he did not touch is open"),
    ("11 stale counted", case_review_answers, "        if fid in stale:\n            continue", "        if False:\n            continue",
     "review answers: a stale id is in no other list"),
    ("11 no note needed", case_review_answers, "if isinstance(note, str) and note.strip():", "if True:", "review answers: a redo with a blank note is open"),
    ("11 the first object wins", case_review_answers, "found, at = v, end", "return v", "review answers: prose around the JSON, two v 2 objects: the last wins"),
    ("11 commit not carried", case_review_answers, '"commit": m.get("commit")}', '"commit": None}', "review answers: a redo with its note and the fix's commit"),
    ("11 not_defect is a redo", case_review_answers, 'out[pick].append({"id": fid', 'out["redo"].append({"id": fid', "review answers: a not_defect with its note and commit"),
    ("ab: the prefix on every call", case_ab_session, 'rc = execute((prefix if launch else []) + ["agent-browser"] + a, env, run["repo"], quiet, seen',
     'rc = execute(prefix + ["agent-browser"] + a, env, run["repo"], quiet, seen',
     "ab session: only the call that launches the daemon goes through the rig prefix"),
    ("ab: no socket dir", case_ab_session, 'env = clean_env({"AGENT_BROWSER_SOCKET_DIR": socket_dir()} if prefix and not launch else None)',
     "env = clean_env()", "ab session: a later call carries the socket dir"),
    ("ab: no cookies", case_ab_session, 'for name, value in cookies_of(app["state"]):', "for name, value in []:",
     "ab session: the first call is a cookie of the demo session"),
    ("ab: no init script", case_ab_session, "if fresh and planted:", "if False:", "ab session: --init-script rides on the launch only"),
    ("ab: the plant on a verifier", case_ab_session, ' and not session.startswith("v") and os.path.isfile(ctl)', " and os.path.isfile(ctl)", "ab session: a verifier session (v1) launches without the planted control"),
    ("ab: close of a session never opened launches it", case_ab_session, 'if fresh and words[:1] == ["close"] and "--all" not in args:', "if False:",
     "ab session: close of a session never opened: no browser call"),
    ("ab: close --all is a no-op too", case_ab_session, 'if fresh and words[:1] == ["close"] and "--all" not in args:', 'if fresh and words[:1] == ["close"]:',
     "ab session: close --all is not a no-op"),
    ("ab: close keeps the session", case_ab_session, 'if "close" in words:', "if False:", "ab session: after close the next call launches again"),
    ("ab: commands refused", case_ab_commands, 'REFUSED_COMMANDS = (', 'REFUSED_COMMANDS = () and (', "ab commands: inspect: exit 2 naming the word"),
    ("ab: no viewport", case_ab_viewport, "if sized_first:", "if False:", "ab viewport: the first open sets the viewport once"),
    ("ab: viewport on every call", case_ab_viewport, "if sized_first:", "if True:", "ab viewport: a second open of the same session does not repeat it"),
    ("ab: viewport over the caller's", case_ab_viewport, "sized_first = fresh and not own_size", "sized_first = fresh",
     "ab viewport: a first call that is a viewport is not preceded by ours"),
    ("pw: not offline", case_pw, '"npx", "--offline", "--no-install", ', '"npx", "--no-install", ', "pw: offline, no install, the pinned CLI"),
    ("pw: no Firefox check", case_pw, "if not os.path.isdir(os.path.join(pw_browsers(), PW_FIREFOX)):", "if False:", "pw: no Firefox"),
    ("arm-control: any screen", case_arm_control, 'if host_of(screen) not in run["hosts"]:', "if False:", "arm-control: a screen outside the app is refused"),
    ("arm-control: no visible change accepted", case_arm_control_readback, "if max(abs(after[2] - before[2]), abs(after[3] - before[3])) < CONTROL_MIN_BOX_PX:", "if False:",
     "arm-control read-back: the title already has the planted style: exit"),
    ("arm-control: the styles decide, not the box", case_arm_control_readback, "if max(abs(after[2] - before[2]), abs(after[3] - before[3])) < CONTROL_MIN_BOX_PX:",
     "if after[:2] == before[:2]:", "arm-control read-back: a weight-only change that leaves the box as it was: exit"),
    ("arm-control: the box number is not from the environment", case_arm_control_readback, 'int(os.environ.get("FWX_WALK_CONTROL_MIN_BOX_PX") or 1)', "1",
     "arm-control read-back: a 10 px change with FWX_WALK_CONTROL_MIN_BOX_PX=50: exit"),
    ("arm-control: the box must change by more than the number", case_arm_control_readback, ") < CONTROL_MIN_BOX_PX:", ") <= CONTROL_MIN_BOX_PX:",
     "arm-control read-back: a 10 px change with FWX_WALK_CONTROL_MIN_BOX_PX=10: armed"),
    ("arm-control: the boxes not recorded", case_arm_control_readback, '"box": {"before": box(before), "after": box(after)}, ', "",
     "arm-control read-back: the boxes are recorded beside the styles"),
    ("arm-control: a missing target accepted", case_arm_control_readback, "if before is None:", "if False:",
     "arm-control read-back: no title on the screen: says target not found, and where, before any plant is launched"),
    ("arm-control: an old control.json kept", case_arm_control_launch_path, "os.remove(ctl_file)", "pass",
     "arm-control launch path: armed again over an earlier plant, the first reading is taken with no plant"),
    ("arm-control: the reason not on stdout", case_arm_control_readback, 'say({"armed": False, "reason": str(e)})', "pass",
     "arm-control read-back: and the same reason on stdout"),
    ("arm-control: the probe session left open", case_arm_control_readback, 'browser_call(run, ["close"])', "pass",
     "arm-control read-back: the probe session is closed last"),
    ("sweep: every owner alive", case_sweep, "return start is not None and start == w.get(\"owner_start\")", "return True",
     "sweep: took down the one without an owner"),
    ("8 temp capture path allowed", case_hygiene, 'return temp_path_problem(args, run, pw, run["shots"] if pw else run["repo"])', "return None",
     "hygiene capture path: ab screenshot /tmp/v1b.png: exit 2"),
    ("8 run folder not exempt", case_hygiene, 'if not (inside(full, run["run_dir"]) or inside(full, run["shots"])) and any(', "if any(",
     "hygiene capture path: ab screenshot @e1 in the captures folder: runs"),
    ("8 every path is a temp path", case_hygiene, 'and any(inside(full, d) for d in temps):', "and True:",
     "hygiene capture path: ab screenshot a path outside any temp folder: runs"),
    ("8 fill words read as paths", case_hygiene, 'elif words[:1] == ["screenshot"]:', "elif words[:1]:",
     "hygiene capture path: ab fill with a /tmp word"),
    ("9 pw outputDir missing", case_hygiene, '"outputDir": run["shots"],', '"x": 0,', "hygiene pw: the config's outputDir"),
    ("9 pw runs in the project", case_hygiene, 'run["repo"] if prefix else run["shots"])', 'run["repo"])', "hygiene pw: a later call runs in the captures folder"),
    ("9 target files kept", case_hygiene, '"removed": drop_targets(ns)', '"removed": 0', "hygiene down: the target files of the namespace are gone"),
    ("9 every namespace's targets", case_hygiene, 'os.path.join(socket_dir(), "namespaces", ns, "run")', 'os.path.join(socket_dir(), "namespaces", "*", "run")',
     "hygiene down: another walk's target file stays"),
    ("rollback with the caller's env", case_rollback_env, "stop_apps(started, repo, lambda a: app_env(a, ns, container, env_base))",
     "stop_apps(started, repo, lambda a: env_base)", "rollback: the down of the failed app ran with the env its up had"),
    ("control.json kept at up", case_up_restart, '("down.json", "run.json", "control.json", "control-pictures.txt")', '("down.json", "run.json")', "restart: control.json of the earlier run is gone"),
    ("verified files kept at up", case_up_restart, 'os.replace(old, os.path.join(run_dir, "earlier", os.path.basename(old)))', "pass",
     "restart: a verified file of the earlier run is not left for `findings`"),
    ("session marks kept by down", case_up_restart, 'for p in glob.glob(os.path.join(rd, "sessions", "ab-*")) + glob.glob(os.path.join(rd, "sessions", "pw-*")):',
     "for p in []:", "restart: down leaves no session mark"),
    ("finding id not checked", case_finding_ids, "if not brief.ID.match(fid):", "if False:", "finding ids: ../../escape (CONTRADICTED)"),
    ("recheck captures not joined", case_review_recheck, 'dict(f, evidence_after=after[x["id"]]) if x["id"] in after else f', "f",
     "review recheck: F1 has today and built"),
    ("pw: no proxy for outside hosts", case_pw, 'launch = {"headless": True, "firefoxUserPrefs": {"network.proxy.type": 2, "network.proxy.autoconfig_url": pw_pac(run["hosts"])}}',
     'launch = {"headless": True}', "pw: the config carries a proxy-autoconfig script"),
    ("pw: the boundary only for walker sessions", case_pw, 'launch = {"headless": True, "firefoxUserPrefs": {"network.proxy.type": 2, "network.proxy.autoconfig_url": pw_pac(run["hosts"])}}',
     'launch = {"headless": True, "firefoxUserPrefs": {"network.proxy.type": 2, "network.proxy.autoconfig_url": pw_pac(run["hosts"])}} if session.startswith("w") else {"headless": True}', "pw: a verifier's session (v1) has the same boundary as a walker's"),
    ("pw: hosts matched by suffix", case_pw, '.indexOf(h)>=0?', '.some(function(x){return h.slice(-x.length)===x})?',
     "pw/ab boundary: Firefox and Chromium refuse the same urls"),
    ("pw: one config file for every session", case_pw, '"pw.config-%s.json" % session', '"pw.config.json"', "pw: a second session's config is its own file"),
    ("rechecked files kept at up, only those of a tramo named T<n>", case_up_restart, 'glob.glob(os.path.join(run_dir, "rechecked-*.json"))',
     'glob.glob(os.path.join(run_dir, "rechecked-T*.json"))', "restart: a rechecked file of the earlier run is not left for `review-page`"),
    ("rechecked files kept at up", case_up_restart, ' + glob.glob(os.path.join(run_dir, "rechecked-*.json"))\n', "\n",
     "restart: a rechecked file of the earlier run is not left for `review-page`"),
    ("a control.json with no route is read as no control", case_findings_control_pictures, 'if not isinstance(route, str) or not route.startswith("/"):', "if False:",
     "control pictures: a control.json with no route is exit 2 and writes no fix.json"),
    ("a listed picture is kept wherever it is attached", case_findings_control_pictures, "(on_route or os.path.realpath(resolve(rd, v)) in taint)", "on_route",
     "control pictures: a picture listed as taken on the control's route is left out wherever it is attached"),
    ("a capture on the control's route is not listed", case_planted_captures, "if url and route_of(url) != ctl.get(\"path\"):\n        return", "if True:\n        return",
     "planted captures: a walker's capture of the control's route is listed"),
    ("a capture of a page whose route cannot be read is not listed", case_planted_captures, 'if url and route_of(url) != ctl.get("path"):', 'if route_of(url or "") != ctl.get("path"):',
     "planted captures: a page whose route cannot be read is listed"),
    ("a capture of another route is listed", case_planted_captures, 'if url and route_of(url) != ctl.get("path"):', "if False:",
     "planted captures: a capture of another route is not"),
    ("a verifier's capture is listed", case_planted_captures, 'planted = not os.environ.get("FWX_WALK_NO_CONTROL") and not session.startswith("v") and os.path.isfile(ctl)',
     'planted = not os.environ.get("FWX_WALK_NO_CONTROL") and os.path.isfile(ctl)', "planted captures: a verifier's capture is not"),
    ("the tool's output swallowed", case_planted_captures, "                sys.stdout.write(r.stdout)\n", "", "planted captures: the tool's own output goes through"),
    ("object evidence is not rendered", case_findings_control_pictures, "        elif isinstance(x, dict):\n            for y in x.values():\n                yield from leaves(y)\n", "",
     "control pictures: an object's picture is a figure and its text is on the item"),
    ("evidence given as an object kept whole",case_findings_control_pictures, "return {k: x for k, (x, gone) in ((k, strip(y)) for k, y in v.items()) if not gone}, False",
     "return v, False", "control pictures: evidence given as an object is filtered by the same rule"),
    ("a picture left out is not said on the item", case_findings_control_pictures, 'if isinstance(left, list) and left else ""]', 'if False else ""]',
     "control pictures: the item says a picture was left out and why"),
    ("the verifier's own capture is not shown", case_findings_control_pictures, 'seen, t4 = figures_of(rd, rev, fid, "verified", f.get("evidence_verifier"))',
     "seen, t4 = [], []", "control pictures: the verifier's own capture is the item's picture"),
    ("the control's pictures reach the fixer",case_findings_control_pictures, 'return dict(f, evidence=kept, evidence_dropped=left) if left else f', "return f",
     "control pictures: a finding on the control's screen keeps no walker picture"),
    ("firefox without the demo session", case_pw, 'if os.path.isfile(app["state"]):', "if False:", "pw: the config is Firefox, headless, 1309x818 at 1.1, with the demo session"),
    ("root route never matches", case_arm_control_root, '|| "/") !== PATH', ') !== PATH', "arm-control root: the plant restyles the title on /"),
    ("check-screens: any status is ok", case_check_screens, "ok = got.isdigit() and 200 <= int(got) < 300", "ok = got.isdigit()",
     "check-screens: one answers 404: exit: got 0, want 1"),
    ("check-screens: a failing run exits 0", case_check_screens, "return 1 if bad else 0", "return 0", "check-screens: one answers 404: exit: got 0, want 1"),
    ("check-screens: a screen off the app is asked for", case_check_screens, "if app is None:  # a screen is agent-written text", "if False:  # a screen is agent-written text",
     "check-screens: a screen that is not on the app: named, and not asked"),
    ("check-screens: a redirect off the app is followed", case_check_screens,
     'return super().redirect_request(req, fp, code, msg, headers, newurl) if host in LOCAL or host.endswith(".localhost") else None',
     "return super().redirect_request(req, fp, code, msg, headers, newurl)", "check-screens: a redirect to a host that is not local is not followed: it names the screen"),
    ("check-screens: only the first bad screen is named", case_check_screens, "    for r in bad:\n", "    for r in bad[:1]:\n",
     "check-screens: every bad screen is named, not the first"),
    ("check-screens: a screen listed twice is asked twice", case_check_screens, "urls = list(dict.fromkeys(screens))", "urls = list(screens)",
     "check-screens: a screen listed twice is asked once"),
    ("check-screens: an empty list is a pass", case_check_screens, "or not screens or not all(", "or not all(", "check-screens: an empty list: exit 2 and a usage line"),
    ("arm-control: the plant is written after the proof", case_arm_control_launch_path, "    arm()\n    after = read_fresh(run, screen)", "    after = read_fresh(run, screen)",
     "arm-control launch path: a browser that takes the script: exit"),
    ("arm-control: control.json left after a refusal", case_arm_control_launch_path, "for left in (ctl_file, script):", "for left in (script,):",
     "arm-control launch path: a browser that ignores --init-script: no control.json is left"),
    ("check-screens: asked from the host, not through the prefix", case_check_screens, 'got = ask(quote(u, safe=SAFE_URL), app["run"], run["repo"])', 'got = ask(quote(u, safe=SAFE_URL), "", run["repo"])',
     "check-screens prefix: the screen was asked through the rig prefix"),
    ("arm-control: a title gone in the planted session accepted", case_arm_control_launch_path, "if after is None:", "if False:",
     "arm-control launch path: a title that is gone in the planted session: says target not found"),
    ("check-screens: a probe error counted ok", case_check_screens, "ok = got.isdigit() and 200 <= int(got) < 300", "ok = (not got.isdigit()) or 200 <= int(got) < 300",
     "check-screens: a refused connection: exit"),
    ("check-screens: stderr says answers for every status", case_check_screens, '"is not answered: %s" % r["status"]', '"answers %s" % r["status"]',
     "check-screens: a refused connection: named as not answered"),
    ("check-screens: a screen is not quoted", case_check_screens, "got = ask(quote(u, safe=SAFE_URL), app[\"run\"], run[\"repo\"])", "got = ask(u, app[\"run\"], run[\"repo\"])",
     "check-screens: a space and non-ASCII characters are quoted: exit"),
    ("check-screens: every screen through the first app's prefix", case_check_screens_apps, 'got = ask(quote(u, safe=SAFE_URL), app["run"], run["repo"])',
     'got = ask(quote(u, safe=SAFE_URL), run["apps"][0]["run"], run["repo"])', "check-screens apps: each screen is probed through the run prefix of the app that owns it"),
    ("check-screens: any port of any app", case_check_screens_apps, 'and port_of(url) == port_of(a["url"])', 'and port_of(url) in {port_of(b["url"]) for b in run["apps"]}',
     "check-screens apps: a screen on the first app's host and the second app's port is refused"),
    ("check-screens: any port of the app's host", case_check_screens, "and port_of(url) == port_of(a[\"url\"])", "",
     "check-screens: a screen on another local port: both refused screens named"),
    ("check-screens: an app with a login is judged", case_check_screens, "if login_declared(run):\n        why = ", "if False:\n        why = ",
     "check-screens login: exit"),
    ("arm-control: init.js left after a refusal", case_arm_control_launch_path, "for left in (ctl_file, script):", "for left in (ctl_file,):",
     "arm-control launch path: a browser that ignores --init-script: and no init script"),
    ("cap: the tramos are not doubled", case_cap, "cap = capacity(cfg, tramos * 2, container, factory)", "cap = capacity(cfg, tramos, container, factory)",
     "cap: three tramos want 6"),
    ("cap: allowed is what was asked for", case_cap, '"allowed": min(want, cap)', '"allowed": want', "cap: per_project.ui-walker 1: allowed 1"),
    ("functional: the default kind is the hierarchy one", case_arm_control_functional, 'if o.get("--kind", "functional") == "functional":\n        return arm_functional',
     'if o.get("--kind", "hierarchy") == "functional":\n        return arm_functional', "arm-control functional: control.json says what kind it is"),
    ("functional: a link that leads nowhere is planted on", case_arm_control_functional, "    if before == path:\n", "    if False:\n",
     "arm-control functional: a link that leads nowhere even without the plant: exit"),
    ("functional: a plant that changes nothing is accepted", case_arm_control_functional, "        if after == before:\n", "        if False:\n",
     "arm-control functional: a plant that changes where the link leads: says why, and where, in one line"),
    ("functional: a failed arming leaves control.json", case_arm_control_functional,
     '        for left in (script, ctl_file, ctl_file + ".tmp"):  # a plant that was not proved visible stays nowhere a walker could meet it\n            if os.path.isfile(left):\n                os.unlink(left)\n        if isinstance(e, Stop) and e.code == 1:\n            say({"reason": str(e), "armed": False})\n        raise\n    say(ctl)',
     "        raise\n    say(ctl)", "arm-control functional: a screen with no link to another screen: nothing is left a walker could meet"),
    ("functional plant: bubbling phase", case_arm_control_functional_plant, "  }, true);\n})();", "  }, false);\n})();", "arm-control functional plant: it listens to clicks, in the capture phase"),
    ("functional plant: every route", case_arm_control_functional_plant, "    if (norm(location.pathname) !== PATH) return;\n    const a = e.target", "    const a = e.target",
     "arm-control functional plant: on any other route nothing happens"),
    ("functional plant: every link", case_arm_control_functional_plant, " || norm(a.pathname) !== LINK ||", " ||",
     "arm-control functional plant: another link, another site, a link that opens a tab, a download of the same path and a click on no link are left alone"),
    ("functional plant: the click goes on to the page's handlers", case_arm_control_functional_plant, "    e.stopImmediatePropagation();\n", "",
     "arm-control functional plant: on the control's route the broken link goes to the dead page and the click is stopped"),
    ("judge exact: any word that ends like the dead page", case_control_judge_exact, 'if (unquote(path).rstrip("/") or "/") == dead:', 'if (unquote(path).lower()).endswith(dead):',
     "control judge exact: link /about: a route that only ends like the dead one (/team/about-old) is not the control"),
    ("judge exact: a route that only starts like the dead page", case_control_judge_exact, 'if (unquote(path).rstrip("/") or "/") == dead:', 'if (unquote(path).lower()).startswith(dead):',
     "control judge exact: link /about: a route that only starts like the dead one (/about-older) is not the control"),
    ("judge exact: the link's own path names the fault", case_control_judge_exact, 'if (unquote(path).rstrip("/") or "/") == dead:', 'if (unquote(path).rstrip("/") or "/").lower() in (dead, ctl["link"]):',
     "control judge exact: link /about: the link's own path and a 404 is not the control"),
    ("judge exact: Outside is not read", case_control_judge_exact, 'why = names_the_fault("\\n".join(outside), ctl)', "why = None",
     "control judge exact: link /about: a note under Outside (a heading) that names the dead route: found"),
    ("judge exact: a paragraph after the last block is part of it", case_control_judge_exact, '        if mode == "finding" and blank and not FIELD.match(line):\n            mode = None\n', "",
     "control judge exact: after the last block, a paragraph that is no field is not part of it"),
    ("judge exact: a plain-text label does not end a block", case_control_judge_exact, 'or re.match(r"^\\s*(?:-{3,}|_{3,}|\\*{3,})\\s*$", line) or lab:', 'or re.match(r"^\\s*(?:-{3,}|_{3,}|\\*{3,})\\s*$", line):',
     "control judge exact: a plain-text Tooling after the last block is not part of it"),
    ("judge exact: a rule does not end a block", case_control_judge_exact, "(?:-{3,}|_{3,}|\\*{3,})", "(?:-{300,}|_{300,}|\\*{300,})",
     "control judge exact: after the last block, a rule and a paragraph is not part of it"),
    ("link pick: hidden links are picked", case_link_pick_visible, '&& !a.hasAttribute("download") && vis(a);', '&& !a.hasAttribute("download");',
     "link pick visible: a hidden menu first (display none): skipped for the next link"),
    ("link pick: a link with no layout", case_link_pick_visible, "    if (a.getClientRects().length === 0) return false;\n", "",
     "link pick visible: a link in an element with no layout (no client rects): skipped for the next link"),
    ("link pick: display and visibility", case_link_pick_visible, ' && cs.display !== "none" && cs.visibility !== "hidden"', "",
     "link pick visible: a link with visibility hidden: skipped for the next link"),
    ("link pick: an empty box", case_link_pick_visible, "return r.width > 0 && r.height > 0 && ", "return ",
     "link pick visible: a link with no box (width 0): skipped for the next link"),
    ("link pick: off the screen", case_link_pick_visible, " && r.right > 0 && r.left < innerWidth && r.bottom > 0 && r.top < innerHeight;", ";",
     "link pick visible: a link off the screen to the left: skipped for the next link"),
    ("link click: a hidden link is clicked", case_link_pick_visible, 'if (ok(a) && norm(a.pathname) === LINK) {', 'if (norm(a.pathname) === LINK) {',
     "link pick visible: a hidden menu first (display none): the click finds no link to it either"),
    ('judge exact: the route case is folded', case_control_judge_exact, 'if (unquote(path).rstrip("/") or "/") == dead:', 'if (unquote(path).rstrip("/") or "/").lower() == dead.lower():',
     "control judge exact: link /about: the dead route's name in another case (/About-Old is another route) is not the control"),
    ('judge exact: a sentence is a label', case_control_judge_exact, 'return m if m and (m.group(1) or m.group(3) or m.group(4) or m.group(5) or not m.group(6).strip()) else None', 'return m',
     'control judge exact: link /about: a sentence that starts with Outside and names the dead route is not the control'),
    ('judge exact: a word is cut at brackets', case_control_judge_exact, 'WORD = re.compile(r"[\\s\\"\'`<>]+|\\]\\(")', 'WORD = re.compile(r"[\\s\\"\'`<>\\[\\];]+|\\]\\(")',
     'control judge exact: link /about: the dead route in an IPv6 address is the control'),
    ('judge exact: an encoded path is not decoded', case_control_judge_exact, 'dead = unquote(ctl["dead"]).rstrip("/") or "/"', 'dead = ctl["dead"].rstrip("/") or "/"',
     'control judge exact: link /caf%C3%A9: the dead route written decoded is the control'),
    ('judge: a file that is not text', case_control_judge, 'except ValueError as e:  # not UTF-8 text', 'except KeyError as e:  # not UTF-8 text',
     'control judge: a file that is not text'),
    ('judge: the dead page is not named', case_control_judge, '"found": found is not None, "finding": found["finding"] if found else None, "dead": ctl["dead"],', '"found": found is not None, "finding": found["finding"] if found else None,',
     'and the dead page it looked for'),
    ('review: an existing page is a dead page', case_arm_control_review, 'if m and ((m.group(1) and int(m.group(1)) >= 400) or m.group(2)):', 'if True:',
     'arm-control review: the dead page already exists: exit'),
    ('review: any landing is the dead page', case_arm_control_review, '        if after != dead:\n', '        if False:\n',
     "arm-control review: the plant's click stays on the start page: exit"),
    ('review: a failed close is not checked', case_arm_control_review, '    if rc:\n        raise Stop("arm-control: the probe session could not be closed', '    if False:\n        raise Stop("arm-control: the probe session could not be closed',
     'arm-control review: the probe session cannot be closed: says so, in one line'),
    ('review: control.json is published unguarded', case_arm_control_review, '        write_json(ctl_file + ".tmp", ctl)  # published whole: a walker\'s launch never reads half a control.json\n        os.replace(ctl_file + ".tmp", ctl_file)\n', '        pass\n',
     'arm-control review: the final control.json cannot be written: exit is not 0'),
    ('review: paths are compared as written', case_arm_control_review, '    return quote(unquote(p), safe="/:@!$&\'()*+,;=-._~")', '    return p',
     'arm-control review: a start page given decoded'),
    ('review: the earlier findings stay', case_up_restart, '                + glob.glob(os.path.join(run_dir, "findings-*.md")))', '                + [])',
     'restart: a findings file of the earlier run is not left'),
    ('review: a link below the screen is visible', case_link_pick_visible, ' && r.bottom > 0 && r.top < innerHeight;', ' && r.bottom > 0;',
     'link pick visible: a link below the screen is skipped'),
    ('review: the click is on the first visible link', case_link_pick_visible, '      if (ok(a) && norm(a.pathname) === LINK) {', '      if (vis(a) && norm(a.pathname) === LINK) {',
     'the click is on the very link the pick chose'),
    ('review: a download is broken by the plant', case_arm_control_functional_plant, ' || a.hasAttribute("download")) return;', ') return;',
     'a download of the same path'),
    ("judge: found whatever was written", case_control_judge, 'say({"screen": ctl["screen"], "found": found is not None,', 'say({"screen": ctl["screen"], "found": True,',
     "control judge: other findings, and the dead page only in a note under Tooling: not found"),
    ("functional pictures: a functional plant taints the pictures", case_functional_pictures, '    if isinstance(ctl, dict) and ctl.get("kind", "hierarchy") != "hierarchy":', '    if False:',
     "functional pictures: a finding on the control's screen keeps its walker picture"),
    ("functional pictures: ab lists them anyway", case_functional_pictures, 'restyled = planted and read_json(ctl, "control.json").get("kind", "hierarchy") == "hierarchy"',
     "restyled = planted", "functional pictures: a capture of the control's route is not listed (functional control)"),
]


def guarded(case, R, S):
    """A case that raises is a FAIL of its own (a crash must not hide the cases after it)."""
    try:
        case(R, S)
    except Exception as e:  # noqa: BLE001
        S.ok("%s: raised" % case.__name__, False, "%s: %s" % (type(e).__name__, e))


MUTANT_MARK = "MUTANT-RESULT "


def setup_world():
    CWD[0] = helpers.mkdtemp("fwx-walk-cwd-")
    FAKE_DIR_FOR[0] = helpers.mkdtemp("fwx-walk-bin-")
    for name, target in (("python3", PY), ("git", GIT)):
        os.symlink(target, os.path.join(FAKE_DIR_FOR[0], name))


def one_mutant(i):
    """Runs mutant `i` alone, in this process (a worker of the pool below), and prints its result as one MUTANT_MARK JSON line.
    A mutant has its own process because the scenes, CWD and fake PATH are module state and `stop_scenes()` ends every scene of the
    process, so two mutants in one process would kill each other's app."""
    setup_world()
    name, case, old, new, needle = MUTANTS[i]
    m = helpers.FirstFail(lambda f, needle=needle: needle in f)  # the control reads one FAIL: the case stops at it
    out = {"built": None, "fails": [], "checks": 0}
    try:
        tree = copy_tree(ROOT, (W, old, new))
    except (AssertionError, OSError) as e:
        out["built"] = str(e)
        print(MUTANT_MARK + json.dumps(out))
        return
    m.run(guarded, case, runner(tree), m)
    stop_scenes()
    helpers.remove(tree)
    out.update(fails=m.fails, checks=m.checks)
    print(MUTANT_MARK + json.dumps(out))


def pool_mutants():
    """Every mutant in its own process, min(4, CPUs) at a time, started before the real cases (which run in this process meanwhile).
    Returns the results in the order of MUTANTS, so the lines printed come out the same on every run."""
    def work(i):
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "--mutant", str(i)], capture_output=True, text=True)
        lines = [l for l in r.stdout.splitlines() if l.startswith(MUTANT_MARK)]
        if r.returncode or len(lines) != 1:
            return {"built": "the worker ended with rc %d and %d result lines: %s" % (r.returncode, len(lines), (r.stderr or r.stdout)[-300:]),
                    "fails": [], "checks": 0}
        return json.loads(lines[0][len(MUTANT_MARK):])
    pool = ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1))
    return pool, [pool.submit(work, i) for i in range(len(MUTANTS))]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--mutant":
        one_mutant(int(sys.argv[2]))
        sys.exit(0)
    pool, pending = pool_mutants()
    setup_world()
    real = runner(ROOT)
    for case in CASES:
        guarded(case, real, s)
    ran = 0
    for (name, case, old, new, needle), fut in zip(MUTANTS, pending):
        res = fut.result()
        if res["built"]:
            s.ok("control %s: built" % name, False, res["built"])
            continue
        ran += 1
        fails = res["fails"]
        s.ok("control %s: the case fails" % name, bool(fails), "the mutant passed all %d checks" % res["checks"])
        s.ok("control %s: fails with %r" % (name, needle), any(needle in f for f in fails),
             "FAILs: %s" % "; ".join(f[:140] for f in fails[:3]))
    pool.shutdown()
    s.ok("the mutants ran: %d of %d" % (ran, len(MUTANTS)), ran == len(MUTANTS) and ran > 0)
    print("%d mutants ran" % ran)
    s.done()
