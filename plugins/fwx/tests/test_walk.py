#!/usr/bin/env python3
"""`fwx walk` (commands/walk.py) on a toy local app (python's http.server, started by `app_run.up` in the checkout `--repo` names; its page
shows the ready text only with the cookie `up` leaves in FWX_WALK_STATE) and the fake agent-browser (fake_agent_browser.py), each program alone
on a PATH of the test's own folders; nothing reads the real home, Orca or a real browser.

Seen red before the code existed (every `fwx walk` was "unknown command"): `FAIL: no driver: exit 2, want 77`, `FAIL: a start of the toy
app: exit 2, want 0`. One-line mutants of walk.py seen red: the version not compared (`FAIL: agent-browser 0.42.0 armed a run: exit 0, want
77`); stop leaving login.json (`FAIL: login.json left in the phase folder`); AGENT_BROWSER_SOCKET_DIR unset (`FAIL: AGENT_BROWSER_SOCKET_DIR not
set: ...`); a cookie set with --domain (`FAIL: cookies set with --domain 127.0.0.1`); NOT RUN returning 0 (`FAIL: no driver: exit 0, want 77`).

The toy app binds without HTTPServer.server_bind, whose socket.getfqdn("127.0.0.1") took 35 s on the macOS runner before the app
listened (DTC-192). Red there (run 48295937523): `FAIL: mise's pinned agent-browser is the driver: exit 1, want 0: fwx walk:
http://127.0.0.1:49276/ did not answer within 20 s (up exited 0; ...)`; diagnosed in run 48410145981 (getfqdn 35.01 s, the app without it
answering after 0.3 s). With the app answering, stop on macOS could not read a daemon's start, since `ps` was not on the test's PATH (run
48415531723: `FAIL: a process no younger than its pid file is ended by stop: got True, want False`, `FAIL: stop exit 1, want 0`), so BIN
links ps.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
for _k in helpers.SESSION_VARS:
    os.environ.pop(_k, None)
s = helpers.Suite()
from fwx import sysutil  # noqa: E402

TESTS = os.path.dirname(os.path.realpath(__file__))
FAKE_ORCA = os.path.join(TESTS, "fake_orca.py")
SCALE = helpers.time_scale()
READY = "READY-TEXT"
NO_DRIVER = "NOT RUN, NOT ARMED: no agent-browser 0.43.0 (found: %s): run forge toolchain --fix, or install agent-browser 0.43.0 on PATH"
NO_CHROME = "NOT RUN, NOT ARMED: agent-browser found no Chrome: install Google Chrome or Chromium, or run %s install (Chrome for Testing)"


def fwd(p):
    return p.replace("\\", "/")


APP = r'''
import http.server, json, os, socketserver, sys, threading, time
state, port = os.environ.get("TOY_STATE"), int(sys.argv[1])
def note(name, text, mode="a"):
    if state:
        with open(os.path.join(state, name), mode, encoding="utf-8") as f:
            f.write(text)
note("up-cwd.txt", os.getcwd() + "\n")
note("up-count", "x")
note("up-env.json", json.dumps({"FWX_WALK_STATE": os.environ.get("FWX_WALK_STATE")}), "w")
if os.environ.get("FWX_WALK_STATE") and not os.environ.get("TOY_NO_LOGIN"):
    with open(os.environ["FWX_WALK_STATE"], "w", encoding="utf-8") as f:
        json.dump({"cookies": [{"name": "sess", "value": "abc", "expires": -1}, {"name": "keep", "value": "k1", "expires": int(time.time()) + 3600}], "origins": []}, f)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/__quit":
            note("down-count", "x")
            self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()
            threading.Thread(target=srv.shutdown).start()
            return
        body = ("READY-TEXT logged in" if "sess=abc" in self.headers.get("Cookie", "") else "login page").encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
class Server(http.server.HTTPServer):
    def server_bind(self):  # HTTPServer's own calls socket.getfqdn before it listens: 35 s on the macOS runner
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", port
srv = Server(("127.0.0.1", port), H)
srv.serve_forever()
'''

BIN = helpers.mkdtemp("fwx-walk-bin-")
APPDIR = helpers.mkdtemp("fwx-walk-app-")
helpers.write(APPDIR, "app.py", APP)
PATH = helpers.git_tools(BIN)
if os.name != "nt":  # stop reads a daemon's start with `ps` where there is no /proc (macOS); without it every stop said "could not verify"
    helpers.link_tool(BIN, "ps")
SHELL_SAFE = fwd(sys.executable)


def fake_ab(d, name="agent-browser", version="0.43.0"):
    return helpers.stub(d, name, "import os, sys\nos.environ['FAKE_AB_VERSION'] = %r\nsys.path.insert(0, %r)\nimport fake_agent_browser\n"
                                 "sys.exit(fake_agent_browser.main(sys.argv[1:]))\n" % (version, TESTS))


AB = fake_ab(BIN)


def answers(url):
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=2).read()
        return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


def quit_app(url):
    if answers(url):
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + "__quit", timeout=5).read()
        except OSError:
            pass
        end = time.monotonic() + 10 * SCALE
        while answers(url) and time.monotonic() < end:
            time.sleep(0.1)


class World:
    """A toy repo whose .claude/fwx.json names the toy app, a phase folder, a state folder for the app and the fake's log."""

    def __init__(self, app_run=None, with_app_run=True, path=PATH, env=None, orca=False, setup=None):
        self.port = helpers.free_port()
        self.url = "http://127.0.0.1:%d/" % self.port
        self.state = helpers.mkdtemp("fwx-walk-state-")
        self.default_dir = helpers.mkdtemp("fwx-walk-default-")  # stands for ~/.agent-browser
        self.tmp = helpers.mkdtemp("fwx-walk-tmp-")
        self.phase = helpers.mkdtemp("fwx-walk-phase-")
        self.log = os.path.join(self.state, "ab.log")
        app = {"up": "%s %s %d >%s 2>&1 &" % (shlex.quote(SHELL_SAFE), shlex.quote(fwd(os.path.join(APPDIR, "app.py"))), self.port,
                                                    shlex.quote(fwd(os.path.join(self.state, "app.log")))),
               "down": "%s -c %s" % (shlex.quote(SHELL_SAFE), shlex.quote("import urllib.request; urllib.request.urlopen('%s__quit').read()" % self.url)),
               "run": "", "url": self.url, "login": "demo user", "ready": READY, "ready_timeout_s": 20 * SCALE}
        app.update(app_run or {})
        if setup:  # an app that needs what worktree_setup installs: `up` refuses to start without it
            app["up"] = "test -f deps.ok || exit 9; " + app["up"]
        cfg = {"project": {"app_run": app}} if with_app_run else {"project": {}}
        if setup:
            cfg["project"]["worktree_setup"] = setup
        files = {"README": "toy\n", ".claude/fwx.json": json.dumps(cfg)}
        if setup:
            files[".gitignore"] = "deps.ok\n"
        self.orca_dir = None
        if orca:  # a fake orca first on PATH; the repository is named alpha, as Orca names the folder of its worktrees after it
            self.orca_dir = helpers.mkdtemp("fwx-walk-orca-")
            helpers.stub(os.path.join(self.orca_dir, "bin"), "orca", "import runpy, sys\nsys.argv[0] = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (FAKE_ORCA, FAKE_ORCA))
            path = os.path.join(self.orca_dir, "bin") + os.pathsep + path
            self.repo = os.path.join(helpers.mkdtemp("fwx-walk-ws-"), "alpha")
            os.makedirs(self.repo)
            helpers.git(self.repo, "init", "-q", "-b", "master")
            for rel, text in files.items():
                helpers.write(self.repo, rel, text)
            helpers.git(self.repo, "add", "-A")
            helpers.git(self.repo, "commit", "-q", "-m", "toy")
            self.repo = os.path.realpath(self.repo)
        else:
            self.repo = os.path.realpath(helpers.toy_repo(files))
        self.env = {"PATH": path, "TOY_STATE": self.state, "FAKE_AB_LOG": self.log, "FAKE_AB_DEFAULT_DIR": self.default_dir,
                    "TMPDIR": self.tmp, "TEMP": self.tmp, "TMP": self.tmp}
        if self.orca_dir:
            self.env["FAKE_ORCA_DIR"] = self.orca_dir
        self.env.update(env or {})
        self.run_dir = os.path.join(self.phase, "ui-walk", "1-1")

    def walk(self, *args, cwd=None, env=None):
        return helpers.fwx(cwd or self.repo, "walk", *args, env=dict(self.env, **(env or {})))

    def start(self, *extra, **kw):
        return self.walk("start", "--dir", self.phase, "--part", "1", "--round", "1", *extra, **kw)

    def stop(self):
        return self.walk("stop", "--run", self.run_dir)

    def browser(self, session, *args, run=True, env=None):
        return self.walk("browser", *(("--run", self.run_dir) if run else ()), session, *args, env=env)

    def config_text(self, sock):
        try:
            with open(os.path.join(sock, "config.json"), encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return None

    def calls(self):
        try:
            with open(self.log, encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.strip()]
        except OSError:
            return []

    def orca_calls(self, *prefix):
        try:
            with open(os.path.join(self.orca_dir, "calls.jsonl"), encoding="utf-8") as f:
                rows = [json.loads(x)["argv"] for x in f if x.strip()]
        except OSError:
            rows = []
        return [r for r in rows if r[:len(prefix)] == list(prefix)]

    def phase_worktree(self, commit=True):
        """An Orca worktree of the repository on a branch of its own, one commit ahead of master: what `--repo` names in a phase."""
        r = subprocess.run([sys.executable, FAKE_ORCA, "worktree", "create", "--repo", "path:" + self.repo, "--name", "phase", "--branch", "fwx/phase",
                            "--base-branch", "master", "--setup", "skip", "--comment", "", "--no-parent"],
                           env=helpers.clean_env(**self.env), capture_output=True, text=True, encoding="utf-8")
        wt = os.path.realpath(json.loads(r.stdout)["result"]["worktree"]["path"])
        if commit:
            self.advance(wt)
        return wt

    def advance(self, wt):
        helpers.write(wt, "more-%d.txt" % len(os.listdir(wt)), "x\n")
        helpers.git(wt, "add", "-A")
        helpers.git(wt, "commit", "-q", "-m", "more")

    def count(self, name):
        try:
            with open(os.path.join(self.state, name), encoding="utf-8") as f:
                return len(f.read())
        except OSError:
            return 0

    def json(self, rel):
        try:
            with open(os.path.join(self.run_dir, rel), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        quit_app(self.url)


def out(r):
    return r.stdout + r.stderr


def up_cwd(w):
    return open(os.path.join(w.state, "up-cwd.txt"), encoding="utf-8").read().strip().splitlines()[-1] if w.count("up-count") else None  # the last start's


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


# ---- finding the driver (D14, C3) ---------------------------------------------------------------------------------------------

with World(path=helpers.git_tools(helpers.mkdtemp("fwx-walk-empty-"))) as w:
    r = w.start()
    s.eq("no driver: exit %d, want 77" % r.returncode, r.returncode, 77)
    s.ok("no driver: the line names the fix", NO_DRIVER % "none" in out(r), out(r))
    s.eq("no driver: up never ran", w.count("up-count"), 0)

old_dir = helpers.mkdtemp("fwx-walk-old-")
fake_ab(old_dir, version="0.42.0")
with World(path=old_dir + os.pathsep + helpers.git_tools(helpers.mkdtemp("fwx-walk-git-"))) as w:
    r = w.start()
    s.eq("agent-browser 0.42.0 armed a run: exit %d, want 77" % r.returncode, r.returncode, 77)
    s.ok("0.42.0: the line says what was found", "(found: " in out(r) and "0.42.0" in out(r) and "no agent-browser 0.43.0" in out(r), out(r))
    s.eq("0.42.0: up never ran", w.count("up-count"), 0)

home = helpers.mkdtemp("fwx-walk-home-")
ran = os.path.join(home, "ran")
for rel in ("Programs/orca/resources", "orca/resources", "Orca/resources", ".local/share/orca/resources", "opt/Orca/resources"):
    for name in ("agent-browser-win32-x64", "agent-browser-linux-x64", "agent-browser-darwin-arm64"):
        helpers.stub(os.path.join(home, rel), name, "open(%r, 'a').write('x')\nprint('agent-browser 0.43.0')\n" % ran)
with World(path=helpers.git_tools(helpers.mkdtemp("fwx-walk-empty-")), env={"HOME": home, "USERPROFILE": home, "LOCALAPPDATA": home, "APPDATA": home, "XDG_DATA_HOME": home}) as w:
    r = w.start()
    s.ok("the resources/ agent-browser ran", not os.path.exists(ran), "Orca's install folder was searched")
    s.eq("Orca's resources/ present, nothing on PATH: exit %d, want 77" % r.returncode, r.returncode, 77)

mise_dir = helpers.mkdtemp("fwx-walk-mise-")
pinned = fake_ab(helpers.mkdtemp("fwx-walk-pinned-"))
helpers.stub(mise_dir, "mise", "import sys\nsys.exit(3) if sys.argv[1:] != ['which', 'agent-browser'] else print(%r)\n" % pinned)
path_dir = helpers.mkdtemp("fwx-walk-pathab-")
fake_ab(path_dir, version="0.42.0")
with World(path=mise_dir + os.pathsep + path_dir + os.pathsep + helpers.git_tools(helpers.mkdtemp("fwx-walk-git-"))) as w:
    r = w.start()
    run = w.json("run.json") or {}
    s.eq("mise's pinned agent-browser is the driver: exit %d, want 0: %s %s" % (r.returncode, out(r)[-600:], (open(os.path.join(w.state, "app.log"), encoding="utf-8", errors="replace").read()[-800:] if os.path.exists(os.path.join(w.state, "app.log")) else "no app.log")), r.returncode, 0)
    s.ok("run.json records the pinned binary and its version", same(run.get("binary", "?"), pinned) and run.get("version") == "agent-browser 0.43.0", str(run))
    w.stop()

# ---- start: the order of the probe, the isolation, the repo ------------------------------------------------------------------

with World(env={"AGENT_BROWSER_SESSION": "evil", "AGENT_BROWSER_HEADED": "1", "AGENT_BROWSER_PROFILE": "evil"}) as w:
    wt = helpers.add_worktree(w.repo, "work")  # another checkout of the project than the one the command runs in: it carries the project's .claude/fwx.json
    r = w.start("--repo", wt)
    s.eq("a start of the toy app: exit %d, want 0" % r.returncode, r.returncode, 0)
    run = w.json("run.json") or {}
    s.ok("run.json: armed, with its fields", run.get("armed") is True and all(k in run for k in ("run_dir", "repo", "url", "binary", "version", "socket_dir", "capacity")), str(run))
    s.ok("run.json: the repo is the one --repo named", same(run.get("repo", "?"), wt), str(run))
    s.ok("no orca on PATH: run.json has no worktree", "worktree" not in run, str(run))
    cwd_up = up_cwd(w)
    s.ok("up ran in %s, not %s" % (cwd_up, wt), cwd_up is not None and same(cwd_up, wt), "up ran in %r, want %r" % (cwd_up, wt))
    s.eq("up ran once", w.count("up-count"), 1)
    login = os.path.join(w.run_dir, "login.json")
    seen = json.load(open(os.path.join(w.state, "up-env.json"), encoding="utf-8")).get("FWX_WALK_STATE") if w.count("up-count") else None
    s.ok("up ran with FWX_WALK_STATE=<run>/login.json", seen is not None and same(seen, login), "got %r" % (seen,))
    sock = run.get("socket_dir", "")
    s.ok("the socket folder is fwxw-<8 hex> in the system temp dir", re.fullmatch(r"fwxw-[0-9a-f]{8}", os.path.basename(sock)) is not None
         and same(os.path.dirname(sock), w.tmp), sock)
    calls = w.calls()
    s.ok("the probe made calls", len(calls) >= 4, str(len(calls)))
    probe_env_ok = [c for c in calls if c["argv"] != ["--version"]]
    s.ok("AGENT_BROWSER_SOCKET_DIR not set: the daemon would share ~/.agent-browser with Orca",
         bool(probe_env_ok) and all(same(c["env"].get("AGENT_BROWSER_SOCKET_DIR", "?"), sock) for c in probe_env_ok), str(probe_env_ok[:1]))
    s.ok("every call: session <run>-probe, nothing of the caller's AGENT_BROWSER_*",
         bool(probe_env_ok) and all(set(c["env"]) == {"AGENT_BROWSER_SOCKET_DIR", "AGENT_BROWSER_SESSION", "AGENT_BROWSER_CONFIG"} and c["env"]["AGENT_BROWSER_SESSION"] == "1-1-probe"
                                    for c in probe_env_ok), str(probe_env_ok[:2]))
    s.ok("every call runs with the run folder as cwd", bool(probe_env_ok) and all(same(c["cwd"], w.run_dir) for c in probe_env_ok), str(probe_env_ok[:1]))
    # s6-1: config discovery is off, the one config being an empty {} in the socket folder. Red at 37aaa3a: FAIL: every call: session
    # <run>-probe, nothing of the caller's AGENT_BROWSER_* (the env held no AGENT_BROWSER_CONFIG)
    s.ok("every call loads only the empty config of the socket folder", all(same(c["env"].get("AGENT_BROWSER_CONFIG", "?"), os.path.join(sock, "config.json"))
                                                                         for c in probe_env_ok), str(probe_env_ok[:1]))
    s.ok("that config is an empty object", w.config_text(sock) == "{}", w.config_text(sock))
    argvs = [c["argv"] for c in probe_env_ok]
    first = argvs[0] if argvs else []
    s.ok("the first call opens the session with --profile <run>/profiles/probe",
         first[:1] == ["--profile"] and same(first[1], os.path.join(w.run_dir, "profiles", "probe")) and "open" in first, str(first))
    sets = [i for i, a in enumerate(argvs) if a[:2] == ["cookies", "set"]]
    waits = [i for i, a in enumerate(argvs) if a[:1] == ["wait"] or "wait" in a[:2]]
    s.ok("ready waited before the last cookie set", bool(sets) and bool(waits) and min(waits) > max(sets), "sets %s, waits %s" % (sets, waits))
    s.eq("one cookies set per cookie of login.json", [(argvs[i][2], argvs[i][3]) for i in sets], [("sess", "abc"), ("keep", "k1")])
    for i in sets:
        a = argvs[i]
        s.ok("cookies set with --domain 127.0.0.1", "--domain" not in a and "--path" not in a, str(a))
        s.ok("a cookie is set for the app's url", a[a.index("--url") + 1] == w.url if "--url" in a else False, str(a))
    s.ok("--expires only on the cookie that has one", ["--expires" in argvs[i] for i in sets] == [False, True], str([argvs[i] for i in sets]))
    opens = [i for i, a in enumerate(argvs) if "open" in a and w.url in a]
    s.ok("the app's url opens after the cookies and before the wait", bool(opens) and bool(sets) and max(sets) < min(opens) < min(waits or [0]), str(argvs))
    wait_args = argvs[min(waits)] if waits else []
    s.ok("the ready text is waited for with a timeout", READY in wait_args and "--timeout" in wait_args, str(wait_args))
    s.eq("the probe session closes last", argvs[-1] if argvs else None, ["close"])
    s.eq("the default agent-browser folder gets nothing", os.listdir(w.default_dir), [])
    s.ok("login.json holds the cookies `up` wrote", os.path.exists(login))
    w.stop()

# heal 08 lane C: start reads app_run from the repo --repo names, as stop does, not from the current directory. Red at 5c74626: FAIL: start --repo
# of a repository with app_run, run from one without: exit 3 (the project has no app_run ...)
with World() as w2, World(with_app_run=False) as w:
    r = w.start("--repo", w2.repo)
    s.eq("start --repo reads that repo's app_run: exit %d, want 0: %s" % (r.returncode, out(r)[-300:]), r.returncode, 0)
    cwd_up = up_cwd(w)
    s.ok("up ran in the --repo checkout", cwd_up is not None and same(cwd_up, w2.repo), "got %r, want %r" % (cwd_up, w2.repo))
    w.stop()
    quit_app(w2.url)

with World() as w:
    r = w.start()
    cwd_up = up_cwd(w)
    s.ok("without --repo up runs in the current repository", cwd_up is not None and same(cwd_up, w.repo), "got %r, want %r" % (cwd_up, w.repo))
    w.stop()

# an app that answers before `up`, an url that is not local: exit 2 and `up` never runs
w = World()
try:
    squat = subprocess.Popen([sys.executable, os.path.join(APPDIR, "app.py"), str(w.port)], env=helpers.clean_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + 10 * SCALE
    while not answers(w.url) and time.monotonic() < end:
        time.sleep(0.1)
    r = w.start()
    s.eq("an app already answering at the url: exit %d, want 2" % r.returncode, r.returncode, 2)
    s.eq("an app already answering: up never ran", w.count("up-count"), 0)
finally:
    quit_app(w.url)
    if squat.poll() is None:
        squat.kill()
    squat.wait()

# ---- an url that is not local is exit 2, NOT RUN is exit 77, never 0 (D5, D8); `up` never runs ---------------------------------------
for label, kw, needles, code in (
        ("an url that is not local", {"app_run": {"url": "http://example.com/"}}, (), 2),
        ("the factory container", {"env": {"FWX_FACTORY_CONTAINER": "1"}}, ("NOT RUN, NOT ARMED",), 77),
        ("no app_run", {"with_app_run": False}, ("NOT RUN, NOT ARMED", "app_run"), 77),
        ("app_run.run set", {"app_run": {"run": "rig run --"}}, ("NOT RUN, NOT ARMED", "app_run.run", "ports"), 77)):
    w = World(**kw)
    r = w.start()
    s.eq("%s: exit %d, want %d" % (label, r.returncode, code), r.returncode, code)
    s.ok("%s: the line holds %s" % (label, needles), all(n in out(r) for n in needles), out(r))
    s.eq("%s: up never ran" % label, w.count("up-count"), 0)

with World(env={"FAKE_AB_NO_CHROME": "1"}) as w:
    r = w.start()
    s.eq("no Chrome: exit %d, want 77" % r.returncode, r.returncode, 77)
    s.ok("no Chrome: the line names the install", re.search(re.escape(NO_CHROME % "@@").replace("@@", ".+"), out(r)) is not None, out(r))
    run = w.json("run.json")
    s.ok("armed: true with no browser", not (run or {}).get("armed"), str(run))
    s.eq("no Chrome: down ran", w.count("down-count"), 1)
    s.ok("no Chrome: nothing answers on the app's port", not answers(w.url))
    s.ok("no Chrome: no login.json, no socket folder left", not os.path.exists(os.path.join(w.run_dir, "login.json"))
         and not any(n.startswith("fwxw-") for n in os.listdir(w.tmp)), str(os.listdir(w.tmp)))

with World(env={"TOY_NO_LOGIN": "1"}) as w:
    r = w.start()
    s.eq("a login that leaves no cookie: exit %d, want 1" % r.returncode, r.returncode, 1)
    s.ok("a failed start brings the app down", not answers(w.url) and w.count("down-count") == 1)

# ---- stop --------------------------------------------------------------------------------------------------------------------

other = helpers.mkdtemp("fwx-walk-orca-daemons-")  # stands for ~/.agent-browser, which Orca uses
with World() as w:
    s.eq("start before stop", w.start().returncode, 0)
    run = w.json("run.json") or {}
    sock = run.get("socket_dir", "")
    sess_env = lambda d, name: helpers.clean_env(PATH=PATH, FAKE_AB_LOG=w.log, FAKE_AB_DEFAULT_DIR=w.default_dir, AGENT_BROWSER_SOCKET_DIR=d, AGENT_BROWSER_SESSION=name)
    for d, name in ((sock, "w1"), (sock, "w2"), (other, "w1")):
        subprocess.run([AB, "open", w.url], env=sess_env(d, name), capture_output=True)
    os.makedirs(os.path.join(w.run_dir, "profiles", "w1"), exist_ok=True)
    s.ok("w1 and w2 of the run have daemon files", all(os.path.exists(os.path.join(sock, n + ".pid")) for n in ("w1", "w2")))
    before = len(w.calls())
    r = w.stop()
    s.eq("stop exit %d, want 0" % r.returncode, r.returncode, 0)
    closes = [c for c in w.calls()[before:] if c["argv"] == ["close"]]
    s.eq("stop runs close for each session with a daemon file", sorted(c["env"]["AGENT_BROWSER_SESSION"] for c in closes), ["w1", "w2"])
    s.ok("every close runs in the run's socket folder", bool(closes) and all(same(c["env"].get("AGENT_BROWSER_SOCKET_DIR", "?"), sock) for c in closes), str(closes))
    s.ok("a daemon outside the run's socket folder was closed", os.path.exists(os.path.join(other, "w1.pid")), str(os.listdir(other)))
    s.ok("the socket folder is gone", not os.path.exists(sock))
    s.ok("profiles/ is gone", not os.path.exists(os.path.join(w.run_dir, "profiles")))
    s.ok("login.json left in the phase folder", not os.path.exists(os.path.join(w.run_dir, "login.json")))
    s.ok("stop exit 0 while :%d answers" % w.port, not answers(w.url))
    s.eq("down.json", w.json("down.json"), {"sessions_closed": ["w1", "w2"], "sessions_left": [], "app_answers": False})
    s.eq("down ran once", w.count("down-count"), 1)

# a daemon `close` does not end is ended by its pid, then forgotten; a pid file older than its process (the pid was reused) is not the
# run's daemon, and stop leaves that process alone. Red before the check (r1-S4): FAIL: a live process that started after its pid file was
# written was ended by stop
for stale in (False, True):
    with World(env={"FAKE_AB_CLOSE_LEAVES": "1"}) as w:
        s.eq("start before stop (stale %s)" % stale, w.start().returncode, 0)
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        try:
            pid_file = helpers.write((w.json("run.json") or {}).get("socket_dir"), "w9.pid", str(sleeper.pid))
            if stale:
                os.utime(pid_file, (time.time() - 120, time.time() - 120))
            r = w.stop()
            try:
                sleeper.wait(timeout=2 * SCALE)
            except subprocess.TimeoutExpired:
                pass
            s.eq("a process %s its pid file is %s by stop" % ("older than" if stale else "no younger than", "left alone" if stale else "ended"),
                 sleeper.poll() is None, stale)
            s.eq("stop exit %d, want 0" % r.returncode, r.returncode, 0)
        finally:
            sleeper.kill()
            sleeper.wait()

# a pid whose start cannot be read is neither killed nor counted closed (r2c-2). Red before: FAIL: stop with an unreadable start: exit 0,
# sessions_left [], want 1 and ['w9']
from fwx.commands import walk as walk_cmd  # noqa: E402
import tempfile  # noqa: E402
with World(env={"FAKE_AB_CLOSE_LEAVES": "1"}) as w:
    s.eq("start before the unreadable start", w.start().returncode, 0)
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    real, env0, tmp0 = sysutil.process_started, dict(os.environ), tempfile.tempdir
    try:
        helpers.write((w.json("run.json") or {}).get("socket_dir"), "w9.pid", str(sleeper.pid))
        sysutil.process_started, tempfile.tempdir = (lambda pid: None), w.tmp
        os.environ.update(w.env)  # the in-process stop reads the same PATH and temp dir as the subprocess ones
        rc = walk_cmd.main(["stop", "--run", w.run_dir])
        s.eq("stop with an unreadable start: exit %d, want 1; sessions_left %s" % (rc, (w.json("down.json") or {}).get("sessions_left")),
             (rc, [x for x in (w.json("down.json") or {}).get("sessions_left", []) if x == "w9"], sleeper.poll()), (1, ["w9"], None))
    finally:
        sysutil.process_started, tempfile.tempdir = real, tmp0
        os.environ.clear()
        os.environ.update(env0)
        sleeper.kill()
        sleeper.wait()

# r2s-1: the ps fallback of process_started answers None when ps cannot run, and never raises. Red before: AttributeError: module
# 'fwx.sysutil' has no attribute '_ps_started'
real_find = sysutil.find_program
sysutil.find_program = lambda name, path=None: os.path.join(w.tmp, "no-such-ps")
try:
    s.eq("no ps to run: the start is unknown", sysutil._ps_started(os.getpid()), None)
finally:
    sysutil.find_program = real_find

# r3s-2: a truncated /proc stat line is an unknown start, not an IndexError. Red before: IndexError: list index out of range
if not sysutil.WINDOWS:
    import io
    sysutil.open, sysutil.find_program = (lambda *a, **k: io.BytesIO(b"1 (x) S")), (lambda name, path=None: None)
    try:
        s.eq("a truncated stat line: the start is unknown", sysutil.process_started(os.getpid()), None)
    finally:
        del sysutil.open
        sysutil.find_program = real_find

# s6-4: a pid file that is there and unreadable is a session left, not closed. Red before: FAIL: stop with an unreadable pid file: exit 0, want 1
with World(env={"FAKE_AB_CLOSE_LEAVES": "1"}) as w:
    s.eq("start before the unreadable pid file", w.start().returncode, 0)
    helpers.write((w.json("run.json") or {}).get("socket_dir"), "w9.pid", "not a pid")
    r = w.stop()
    s.ok("stop with an unreadable pid file: exit %d, want 1" % r.returncode, r.returncode == 1 and "w9" in (w.json("down.json") or {}).get("sessions_left", []), out(r))

# a `down` that leaves the app up: stop says so and exits 1
with World(app_run={"down": "true", "ready_timeout_s": 4 * SCALE}) as w:
    s.eq("start before the stop that cannot stop", w.start().returncode, 0)
    r = w.stop()
    s.eq("stop exit 0 while :%d answers: exit %d, want 1" % (w.port, r.returncode), r.returncode, 1)
    s.eq("down.json says the app answers", (w.json("down.json") or {}).get("app_answers"), True)

# stop --dir: every run under <dir>/ui-walk/ with a run.json and no down.json, and no other
with World() as w:
    s.eq("start before stop --dir", w.start().returncode, 0)
    done = os.path.join(w.phase, "ui-walk", "9-1")
    helpers.write(done, "run.json", json.dumps({"armed": True, "run_dir": done, "repo": w.repo, "url": w.url, "socket_dir": "x"}))
    helpers.write(done, "down.json", '{"sessions_closed": [], "sessions_left": [], "app_answers": false, "marker": 1}')
    r = w.walk("stop", "--dir", w.phase)
    s.eq("stop --dir exit %d, want 0" % r.returncode, r.returncode, 0)
    s.ok("stop --dir stopped the open run", w.json("down.json") is not None and not answers(w.url))
    s.eq("stop --dir left the run that had a down.json alone", json.load(open(os.path.join(done, "down.json"), encoding="utf-8")).get("marker"), 1)

# ---- the recheck contract ----------------------------------------------------------------------------------------------------

with World() as w:
    wt2 = helpers.add_worktree(w.repo, "fixed")
    s.eq("first start", w.start().returncode, 0)
    for rel in ("fix.json", "contradicted.json", "shots/w1-1.png", "downloads/x.txt", "verified-t1.json", "rechecked-t1.json", "findings-w1.md",
                "sessions/w1.json", "profiles/w1/Default", "notes.txt"):
        helpers.write(w.run_dir, rel, "first walk\n")
    s.eq("stop of the first walk", w.stop().returncode, 0)
    r = w.start("--repo", wt2)
    s.eq("the second start of the same part and round: exit %d, want 0" % r.returncode, r.returncode, 0)
    here = lambda rel: os.path.exists(os.path.join(w.run_dir, rel))
    s.ok("fix.json gone after the second start", here("fix.json"))
    s.ok("contradicted.json kept", here("contradicted.json"))
    s.ok("shots/w1-1.png kept", here("shots/w1-1.png"))
    s.ok("downloads/ kept", here("downloads/x.txt"))
    for rel in ("verified-t1.json", "rechecked-t1.json", "findings-w1.md"):
        s.ok("%s moved into earlier/" % rel, here("earlier/" + rel) and not here(rel))
    s.ok("sessions/w1.json of the first walk still there", not here("sessions/w1.json"))
    s.ok("profiles/w1 of the first walk still there", not here("profiles/w1"))
    s.ok("down.json of the first walk removed", not here("down.json"))
    run = w.json("run.json") or {}
    s.ok("the recheck serves the checkout it was given", same(run.get("repo", "?"), wt2), str(run))
    s.ok("the recheck's login.json is the new walk's", here("login.json"))
    w.stop()

# ---- walk browser ------------------------------------------------------------------------------------------------------------

EVIL = {"AGENT_BROWSER_SESSION": "evil", "AGENT_BROWSER_HEADED": "1", "AGENT_BROWSER_PROFILE": "evil", "AGENT_BROWSER_SOCKET_DIR": "/nowhere"}
ls = lambda d: sorted(os.listdir(d)) if os.path.isdir(d) else []
size = lambda f: os.path.getsize(f) if os.path.exists(f) else 0
with World() as w:
    r = w.browser("w1", "snapshot", run=False)
    s.eq("walk browser with no run: exit %d, want 2" % r.returncode, r.returncode, 2)
    s.eq("walk browser: a run that was never started: exit 2", w.browser("w1", "snapshot").returncode, 2)
    s.eq("start before walk browser", w.start().returncode, 0)
    sock = (w.json("run.json") or {}).get("socket_dir", "")
    mark = len(w.calls())
    r = w.browser("w1", "snapshot", env=EVIL)
    s.eq("snapshot: exit %d, want 0" % r.returncode, r.returncode, 0)
    s.eq("snapshot's output passes through unchanged", r.stdout, "(empty page)\n")
    mine = [c for c in w.calls()[mark:]]
    s.ok("snapshot ran without AGENT_BROWSER_SOCKET_DIR", bool(mine) and all(same(c["env"].get("AGENT_BROWSER_SOCKET_DIR", "?"), sock) for c in mine), str(mine[:1]))
    s.ok("every call: session 1-1-w1, nothing of the caller's AGENT_BROWSER_*",
         bool(mine) and all(c["env"].get("AGENT_BROWSER_SESSION") == "1-1-w1" and set(c["env"]) == {"AGENT_BROWSER_SOCKET_DIR", "AGENT_BROWSER_SESSION", "AGENT_BROWSER_CONFIG"} for c in mine), str(mine[:1]))
    s.ok("every call runs with the run folder as cwd", bool(mine) and all(same(c["cwd"], w.run_dir) for c in mine), str(mine[:1]))
    argvs = [c["argv"] for c in mine]
    s.eq("the first call of a session: profile, cookies, the app's url, the viewport, then the command",
         [a[2:] if a[:1] == ["--profile"] else a for a in argvs],
         [["open", "about:blank"], ["cookies", "set", "sess", "abc", "--url", w.url], ["cookies", "set", "keep", "k1", "--url", w.url,
          "--expires", (argvs[2][-1] if len(argvs) > 2 and argvs[2] else "")], ["open", w.url], ["set", "viewport", "1309", "818"], ["snapshot"]])
    s.ok("the first call opens --profile <run>/profiles/w1", bool(argvs) and argvs[0][:1] == ["--profile"] and same(argvs[0][1], os.path.join(w.run_dir, "profiles", "w1")), str(argvs[:1]))
    rec = w.json("sessions/w1.json")
    s.ok("sessions/w1.json records the session", isinstance(rec, dict) and rec.get("session") == "w1", str(rec))
    mark = len(w.calls())
    s.eq("a second call: exit 0", w.browser("w1", "snapshot").returncode, 0)
    s.eq("a second call of the session only runs the command", [c["argv"] for c in w.calls()[mark:]], [["snapshot"]])
    s.eq("w2: exit 0", w.browser("w2", "snapshot").returncode, 0)
    opens = [c for c in w.calls() if c["argv"][:1] == ["--profile"]]
    profiles = sorted(c["argv"][1] for c in opens if c["env"].get("AGENT_BROWSER_SESSION") != "1-1-probe")
    s.ok("w1 and w2 share profiles/w1", len(set(profiles)) == 2 and all(re.search(r"profiles[\\/]w[12]\Z", x) for x in profiles), str(profiles))
    s.ok("two sessions, two daemons and two cookie jars", all(os.path.exists(os.path.join(sock, "1-1-%s.%s" % (n, k))) for n in ("w1", "w2") for k in ("pid", "cookies")), str(ls(sock)))
    s.eq("the default agent-browser folder gets nothing", ls(w.default_dir), [])

    # D4: what a walker needs passes; what leaves the app, the run or the machine is refused with exit 2 and nothing run.
    # Representative pass/refuse cases run through `w.browser` (subprocess); the full allowlist/denylist matrix calls
    # `walk._vet` directly in-process (the exact gate `_browser` invokes before launching the driver).
    from fwx.commands import walk as walk_cmd
    run_doc = {"run_dir": os.path.realpath(w.run_dir), "url": w.url}

    def refused(label, *args, session="w1"):
        before = len(w.calls())
        r = w.browser(session, *args)
        s.ok("%s ran" % label, r.returncode == 2 and len(w.calls()) == before, "exit %d, %d new calls: %s" % (r.returncode, len(w.calls()) - before, out(r)))

    def passes(label, *args):
        r = w.browser("w1", *args)
        s.ok("%s refused" % label, r.returncode == 0, "exit %d: %s" % (r.returncode, out(r)))

    def vet_passes(label, *args):
        try:
            walk_cmd._vet(run_doc, "w1", list(args))
            s.ok("%s refused" % label, True)
        except walk_cmd.Usage as e:
            s.ok("%s refused" % label, False, str(e))

    def vet_refused(label, *args):
        try:
            got = walk_cmd._vet(run_doc, "w1", list(args))
            s.ok("%s ran" % label, False, "allowed: %r" % (got,))
        except walk_cmd.Usage:
            s.ok("%s ran" % label, True)

    other = "http://127.0.0.1:%d/" % (w.port + 1)
    passes("click @e1", "click", "@e1")
    for args in (("click", "@e1"), ("fill", "@e2", "hello"), ("get", "box", "@e3"), ("get", "title"), ("is", "visible", "#x"), ("eval", "document.title"),
                 ("console",), ("errors",), ("network", "requests"), ("scroll", "down", "300"), ("wait", "--text", READY), ("set", "viewport", "390", "844"),
                 ("set", "media", "dark"), ("set", "device", "iPhone 14"), ("tab", "list"), ("tab", "2"), ("tab", "close"), ("tab", "new", w.url + "x"),
                 ("open", w.url + "other"), ("reload",), ("back",), ("snapshot", "-i"), ("find", "role", "button", "click"), ("press", "Tab"),
                 ("a11y", "--selector", "main"), ("a11y", "--selector", "a.btn"), ("a11y", "--selector", "#nav.item"), ("a11y", "--selector", "div.content"), ("a11y", "--selector", "#main.nav"), ("vitals", "127.0.0.1:%d" % w.port), ("a11y", "--tags", "wcag2a"), ("vitals", "--json", w.url + "x")):
        vet_passes(" ".join(args), *args)
    inside = os.path.join(w.run_dir, "fixture.txt")
    helpers.write(w.run_dir, "fixture.txt", "x\n")
    passes("upload @e5 <run>/fixture.txt", "upload", "@e5", inside)
    passes("download @e6 into the run", "download", "@e6")
    dl = ([c["argv"] for c in w.calls() if c["argv"][:1] == ["download"]] or [[]])[-1]
    s.ok("download's path is under <run>/downloads", len(dl) == 3 and same(os.path.dirname(dl[2]), os.path.join(w.run_dir, "downloads")), str(dl))

    refused("open https://example.com", "open", "https://example.com")
    refused("snapshot --session", "snapshot", "--session", "x")
    refused("cookies get", "cookies", "get")
    vet_refused("open another port", "open", other)
    vet_refused("open with the app's host as the user name", "open", "http://127.0.0.1:%d@example.com/" % w.port)
    # r1-S1/S2, red before: FAIL: open with a backslash in the authority ran: exit 0, 0 new calls ...; vitals --json an other port ran
    vet_refused("open with a backslash in the authority", "open", "http://127.0.0.1:%d\\@127.0.0.1:%d/" % (w.port + 1, w.port))
    vet_refused("pushstate with a backslash", "pushstate", "/\\127.0.0.1:%d/" % (w.port + 1))
    for verb in ("vitals", "a11y"):
        vet_refused("%s --json an other port" % verb, verb, "--json", other)
    # r2c-3: a scheme-less target is an url too; the value of a flag is not. Red at b9cb2f8: each form below ran (exit 0, 1 new call), and
    # `a11y --selector a.btn` was refused
    for host in ("127.0.0.1:%d" % (w.port + 1), "127.0.0.1:%d/v" % (w.port + 1), "localhost:%d" % (w.port + 1), "[::1]:%d" % (w.port + 1), "192.0.2.5",
                 "intranet", "HTTP:/x", "http:/127.0.0.1:%d/" % (w.port + 1), "http:127.0.0.1:%d" % (w.port + 1)):
        vet_refused("vitals %s" % host, "vitals", host)
        vet_refused("a11y --json %s" % host, "a11y", "--json", host)
    vet_refused("tab new https://example.com", "tab", "new", "https://example.com")
    for flag, val in (("--session", "x"), ("--profile", "/x"), ("--headed", None), ("--cdp", "9222"), ("--executable-path", "/x"), ("--extension", "/x"),
                      ("--state", "/x"), ("--proxy", "http://x"), ("--profile=/x", None)):
        vet_refused("snapshot %s" % flag, "snapshot", flag, *([val] if val else []))
    vet_refused("a flag before the verb", "--session", "x", "snapshot")
    for verb in (("cookies", "get"), ("state", "save", "/x"), ("close",), ("connect", "9222"), ("session", "list"), ("install",), ("doctor",),
                 ("record", "start", "/x"), ("clipboard", "read"), ("set", "headers", "{}"), ("set", "credentials", "u", "p"), ("read", w.url),
                 ("batch", "open https://example.com"), ("frobnicate",), ("get", "cdp-url"), ("network", "har", "start", "/x")):
        vet_refused(" ".join(verb), *verb)
    vet_refused("upload ~/notes.txt", "upload", "@e5", "~/notes.txt")
    vet_refused("upload from outside the run", "upload", "@e5", helpers.write(helpers.mkdtemp("fwx-walk-elsewhere-"), "n.txt", "x"))
    vet_refused("upload next to the run through ..", "upload", "@e5", os.path.join(w.run_dir, "..", "n.txt"))
    vet_refused("download to a path", "download", "@e6", "/x/y")
    # heal 08 lane C: `wait --download` is refused by its name, with or without `=path`. Red at 5c74626: FAIL: wait --download=/x ran: exit 0, 1 new calls
    vet_refused("wait --download", "wait", "--download")
    vet_refused("wait --download=/x", "wait", "--download=/x")
    vet_refused("wait --download /x", "wait", "--download", "/x")

    # captures: the wrapper chooses the path, under <run>/shots, numbered per session
    shots = os.path.join(w.run_dir, "shots")
    refused("a screenshot path from the caller (capture written outside <run>/shots)", "screenshot", os.path.join(w.tmp, "mine.png"))
    refused("a pdf path from the caller", "pdf", os.path.join(w.tmp, "mine.pdf"))
    r = w.browser("w1", "screenshot")
    first = os.path.join(shots, "w1-1.png")
    s.eq("screenshot: exit %d, want 0" % r.returncode, r.returncode, 0)
    s.ok("screenshot: the wrapper prints the path written", same(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "?", first), out(r))
    s.ok("capture written outside <run>/shots", size(first) > 0 and ls(w.default_dir) == [] and ls(shots) == ["w1-1.png"], str(ls(shots)))
    r = w.browser("w1", "screenshot", "--full", "--annotate")
    s.ok("--full and --annotate pass", r.returncode == 0 and os.path.exists(os.path.join(shots, "w1-2.png")), out(r))
    r = w.browser("w1", "pdf")
    s.ok("pdf: <run>/shots/w1-3.pdf", r.returncode == 0 and size(os.path.join(shots, "w1-3.pdf")) > 0, out(r))
    r = w.browser("w2", "screenshot")
    s.ok("another session numbers its own: shots/w2-1.png", r.returncode == 0 and os.path.exists(os.path.join(shots, "w2-1.png")), out(r))
    rd = lambda f: open(f, "rb").read() if os.path.exists(f) else None
    before = rd(first)
    s.eq("stop of the first walk", w.stop().returncode, 0)
    s.eq("walk browser after stop: exit 2", w.browser("w1", "snapshot").returncode, 2)
    s.eq("the recheck's start", w.start().returncode, 0)
    r = w.browser("w1", "screenshot")
    s.ok("shots/w1-1.png overwritten by the recheck", rd(first) == before and before is not None and os.path.exists(os.path.join(shots, "w1-4.png")), out(r) + str(sorted(ls(shots))))
    w.stop()

with World(env={"FAKE_AB_NO_SHOT": "1"}) as w:
    s.eq("start before the empty capture", w.start().returncode, 0)
    r = w.browser("w1", "screenshot")
    s.eq("a capture that left no file: exit %d, want 1" % r.returncode, r.returncode, 1)
    w.stop()

# ---- converge: the verifiers' rows into fix.json and contradicted.json ----------------------------------------------------------

from fwx.execute import brief  # noqa: E402


def row(id, verdict, **kw):
    r = {"id": id, "verdict": verdict, "claim": "claim " + id, "screen": "home", "steps": ["open /", "click Save"],
         "expected": "a toast", "evidence": ["shots/w1-1.png", "no toast"], "file": "src/app.js", "line": 12, "severity": "medium"}
    r.update(kw)
    return r


import contextlib, io  # noqa: E402
from fwx.commands import walk as walk_cmd  # noqa: E402


def converge(rows_by_file, via_cli=False):
    d = helpers.mkdtemp("fwx-walk-conv-")
    for name, rows in rows_by_file.items():
        helpers.write(d, name, json.dumps(rows))
    if via_cli:
        return d, helpers.fwx(d, "walk", "converge", "--run", d)
    so, se = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
        rc = walk_cmd.main(["converge", "--run", d])
    return d, subprocess.CompletedProcess(["fwx", "walk", "converge", "--run", d], rc, so.getvalue(), se.getvalue())


def load(d, name):
    with open(os.path.join(d, name), encoding="utf-8") as f:
        return json.load(f)


d, r = converge({"verified-a.json": [row("T1-1", "CONFIRMED"), row("T1-2", "PLAUSIBLE", line=None, file="src/b.js"),
                                     row("T1-3", "CONTRADICTED", file=None), row("T1-5", "UNVERIFIED")],
                 "verified-b.json": [row("T2-1", "CONFIRMED", severity="high")]}, via_cli=True)
s.eq("converge: exit %d, want 0" % r.returncode, r.returncode, 0)
fix = load(d, "fix.json") if os.path.exists(os.path.join(d, "fix.json")) else []
ids = [f.get("id") for f in fix]
s.ok("fix.json lacks T1-2 (PLAUSIBLE)", "T1-2" in ids, str(ids))
s.ok("fix.json holds the CONFIRMED rows and nothing else", sorted(ids) == ["T1-1", "T1-2", "T2-1"], str(ids))
s.eq("finding_problems: %s" % brief.finding_problems(fix), brief.finding_problems(fix), [])
one = next((f for f in fix if f.get("id") == "T1-2"), {})
s.eq("line is 0 when the verifier gave none", one.get("line"), 0)
s.ok("claim carries the expected result and the steps", all(x in str(one.get("claim")) for x in ("claim T1-2", "a toast", "open /", "click Save")), str(one))
s.ok("evidence is one string", one.get("evidence") == "shots/w1-1.png\nno toast", repr(one.get("evidence")))
con = load(d, "contradicted.json") if os.path.exists(os.path.join(d, "contradicted.json")) else []
s.eq("contradicted.json holds the row whole", con, [row("T1-3", "CONTRADICTED", file=None)])
s.ok("counts printed", all(x in r.stdout for x in ('"fix": 3', '"contradicted": 1', '"dropped": 1')), r.stdout)

d, r = converge({"verified-a.json": [row("T1-4", "CONFIRMED", file=None)]})
s.ok("converge exit %d with T1-4 naming no file" % r.returncode, r.returncode == 1 and "T1-4" in out(r) and "verified-a.json" in out(r), out(r))
s.ok("nothing written after a refusal", not os.path.exists(os.path.join(d, "fix.json")))
d, r = converge({"verified-a.json": [row("T1-6", "MAYBE")]})
s.ok("a verdict outside the four: exit %d" % r.returncode, r.returncode == 1 and "T1-6" in out(r), out(r))
d, r = converge({"verified-a.json": [row("T1-7", "CONFIRMED")], "verified-b.json": [row("T1-7", "PLAUSIBLE")]})
s.ok("a repeated id: exit %d" % r.returncode, r.returncode == 1 and "T1-7" in out(r) and "verified-" in out(r), out(r))
d, r = converge({})
s.ok("no verified file: exit %d, want 1" % r.returncode, r.returncode == 1, out(r))

# heal 08 lane C: a row with `duplicate_of` keeps its own row in the verifier's file and is not fixed twice. Red at 5c74626:
#   FAIL: fix.json holds the rows that are not duplicates: ['T1-1', 'T1-2', 'T1-3']
d, r = converge({"verified-a.json": [row("T1-1", "CONFIRMED"), row("T1-2", "CONFIRMED", duplicate_of="T1-1"), row("T1-3", "PLAUSIBLE", duplicate_of=None),
                                     row("T1-4", "CONTRADICTED", duplicate_of="T1-1")]})
ids = [f.get("id") for f in load(d, "fix.json")] if os.path.exists(os.path.join(d, "fix.json")) else []
s.ok("fix.json holds the rows that are not duplicates: %s" % ids, ids == ["T1-1", "T1-3"], str(ids))
# a duplicate is skipped only when the row it points at is itself fixed (CONFIRMED or PLAUSIBLE, not a duplicate, in these files); else it stays a fix row.
# Red at c49189c: FAIL: duplicate of an UNVERIFIED row stays in fix: [] (likewise CONTRADICTED, missing id, two rows duplicating each other)
for label, rows, want in (("an UNVERIFIED row", [row("T1-1", "UNVERIFIED"), row("T1-2", "CONFIRMED", duplicate_of="T1-1")], ["T1-2"]),
                          ("a CONTRADICTED row", [row("T1-1", "CONTRADICTED"), row("T1-2", "CONFIRMED", duplicate_of="T1-1")], ["T1-2"]),
                          ("a missing id", [row("T1-2", "CONFIRMED", duplicate_of="T9-9")], ["T1-2"]),
                          ("each other", [row("T1-1", "CONFIRMED", duplicate_of="T1-2"), row("T1-2", "CONFIRMED", duplicate_of="T1-1")], ["T1-1", "T1-2"]),
                          ("a row in another verified file", [row("T1-2", "CONFIRMED", duplicate_of="T2-1")], None)):
    files = {"verified-a.json": rows}
    if want is None:
        files["verified-b.json"] = [row("T2-1", "CONFIRMED")]
        want = ["T2-1"]
    d2, r2 = converge(files)
    ids = sorted(f.get("id") for f in load(d2, "fix.json")) if os.path.exists(os.path.join(d2, "fix.json")) else []
    s.ok("duplicate of %s: fix %s, want %s" % (label, ids, want), ids == want, out(r2))
s.ok("a duplicate does not count in fix: %s" % r.stdout.strip(), '"fix": 2' in r.stdout, r.stdout)

# r1-F1: every severity the verifier's agent file prescribes is one converge takes. Red before ui-verifier.md named low, medium, high:
#   FAIL: converge takes the verifier's severity 'major': exit 1 (fwx walk: fix.json would not pass finding_problems: finding 1: severity 'major' is not one of low, medium, high)
AGENTS = os.path.join(ROOT, "agents")
prescribed = re.findall(r"`(\w+)`", re.search(r"Score the severity[^(]*\(([^)]*)\)", open(os.path.join(AGENTS, "ui-verifier.md"), encoding="utf-8").read()).group(1))
walker = re.search(r"### F<n> · <type> · <([\w|]+)>", open(os.path.join(AGENTS, "ui-walker.md"), encoding="utf-8").read()).group(1).split("|")
s.eq("ui-walker.md writes the verifier's severities", walker, prescribed)  # red before: ['blocker', 'major', 'minor', 'cosmetic'] != ['high', 'medium', 'low']
s.ok("ui-verifier.md names its severities", len(prescribed) >= 3, str(prescribed))
for sev in prescribed:
    d, r = converge({"verified-a.json": [row("T1-1", "CONFIRMED", severity=sev)]})
    s.ok("converge takes the verifier's severity %r: exit %d" % (sev, r.returncode), r.returncode == 0, out(r))

# r1-F2: each `fwx model ROLE SIZE` of the orchestrator's reference runs. Red before: FAIL: `fwx model ui-verifier normal` exits 2 (fwx model: unknown role 'ui-verifier' ...)
ref = open(os.path.join(ROOT, "skills", "execute", "references", "ui-walk.md"), encoding="utf-8").read()
cmds = re.findall(r"`fwx model ([\w-]+) ([\w|]+)`", ref)
s.ok("ui-walk.md names its model commands", len(cmds) >= 3, str(cmds))
model_repo = helpers.toy_repo()
for role, sizes in cmds:
    for size in sizes.split("|"):
        r = helpers.fwx(model_repo, "model", role, size)
        s.ok("`fwx model %s %s` exits %d, want 0: %s" % (role, size, r.returncode, out(r)[:120]), r.returncode == 0)

# ---- the walk's own worktree (16.3 T1): with orca on PATH `up` runs in `<part>-ui-walk-r<K>`, a child row of the phase worktree --------------
# Seen red before the code: FAIL walk worktree: up ran in <phase wt>, want <workspaces>/alpha/1-ui-walk-r1; orca calls: []
with World(orca=True) as w:
    phase = w.phase_worktree()
    head = helpers.git(phase, "rev-parse", "HEAD").strip()
    r = w.start("--repo", phase)
    s.eq("orca: start exit %d, want 0: %s" % (r.returncode, out(r)[-300:]), r.returncode, 0)
    want = os.path.join(w.orca_dir, "workspaces", "alpha", "1-ui-walk-r1")
    cwd_up = up_cwd(w)
    creates = [c for c in w.orca_calls("worktree", "create") if "--name" in c and c[c.index("--name") + 1] == "1-ui-walk-r1"]
    s.ok("walk worktree: up ran in %s, want %s; orca calls: %s" % (cwd_up, want, creates), cwd_up is not None and same(cwd_up, want), "")
    s.eq("orca asked for one 1-ui-walk-r1", len(creates), 1)
    c = creates[0] if creates else []
    flag = lambda n: c[c.index(n) + 1] if n in c else None
    s.eq("orca asked: --parent-worktree is the phase worktree", flag("--parent-worktree"), "path:" + phase)
    s.ok("orca asked: no --no-parent beside a parent", "--no-parent" not in c, " ".join(c))
    s.eq("orca asked: --repo is the repository, not the phase worktree", flag("--repo"), "path:" + w.repo)
    s.eq("orca asked: --base-branch is the phase worktree's HEAD", flag("--base-branch"), head)
    s.eq("orca asked: --setup skip", flag("--setup"), "skip")
    run = w.json("run.json") or {}
    rec = run.get("worktree") or {}
    s.ok("run.json: worktree has path, branch and id", same(rec.get("path", "?"), want) and rec.get("branch") and str(rec.get("id", "")).startswith("wt_"), str(run))
    s.ok("run.json: repo is still the phase worktree", same(run.get("repo", "?"), phase), str(run))
    s.eq("the worktree is at the phase worktree's HEAD", helpers.git(want, "rev-parse", "HEAD").strip() if os.path.isdir(want) else None, head)
    r = w.stop()
    s.eq("orca: stop exit %d, want 0: %s" % (r.returncode, out(r)[-300:]), r.returncode, 0)
    s.ok("stop removed the worktree folder", not os.path.exists(want), want)
    s.eq("stop asked Orca to remove it, once", len(w.orca_calls("worktree", "rm")), 1)
    s.ok("stop deleted the branch (git branch -d)", bool(rec.get("branch")) and helpers.git(w.repo, "branch", "--list", rec["branch"]).strip() == "", helpers.git(w.repo, "branch", "--list"))
    s.eq("down ran once, before the worktree went", w.count("down-count"), 1)
    s.eq("down.json says the worktree is removed", (w.json("down.json") or {}).get("worktree"), "removed")
    # the recheck after a fix: the phase branch moved, so the new worktree is at the new HEAD
    w.advance(phase)
    head2 = helpers.git(phase, "rev-parse", "HEAD").strip()
    s.ok("the phase branch moved", head2 != head, head)
    r = w.start("--repo", phase)
    s.eq("orca: second start exit %d, want 0: %s" % (r.returncode, out(r)[-300:]), r.returncode, 0)
    cwd2 = up_cwd(w)
    s.ok("a second start: up ran in a worktree at the new HEAD", cwd2 is not None and os.path.isdir(cwd2) and helpers.git(cwd2, "rev-parse", "HEAD").strip() == head2, "up ran in %s" % cwd2)
    s.eq("a second start asked Orca for a second worktree", len([x for x in w.orca_calls("worktree", "create") if "--name" in x and x[x.index("--name") + 1] == "1-ui-walk-r1"]), 2)
    # a worktree that holds changes is kept, with why, and the app is down all the same
    if cwd2 and os.path.isdir(cwd2):
        helpers.write(cwd2, "stray.txt", "x\n")
    r = w.stop()
    s.eq("a worktree with changes: stop exit %d, want 0: %s" % (r.returncode, out(r)[-300:]), r.returncode, 0)
    s.ok("a worktree with changes is kept", bool(cwd2) and os.path.exists(os.path.join(cwd2, "stray.txt")), cwd2)
    kept = (w.json("down.json") or {}).get("worktree", "")
    s.ok("down.json says it was kept and why: %s" % kept, kept.startswith("kept") and "uncommitted" in kept, kept)
    s.ok("the app is down though the worktree stayed", not answers(w.url))
    # a start after a kept one gets a fresh worktree of its own
    r = w.start("--repo", phase)
    s.eq("a start after a kept worktree: exit %d, want 0: %s" % (r.returncode, out(r)[-300:]), r.returncode, 0)
    cwd3 = up_cwd(w)
    s.ok("a start after a kept worktree: up ran in another one", cwd3 is not None and not same(cwd3, cwd2), "%s" % cwd3)
    w.stop()

# the walk's worktree is prepared like any other: project.worktree_setup runs in it before `up`
# Seen red before the fix: FAIL: setup: start exit 1, want 0: ... up exited 9 (deps.ok missing in the walk's worktree)
with World(orca=True, setup=["echo ok > deps.ok"]) as w:
    phase = w.phase_worktree()
    r = w.start("--repo", phase)
    s.eq("worktree_setup: start exit %d, want 0: %s" % (r.returncode, out(r)[-300:]), r.returncode, 0)
    cwd_up = up_cwd(w)
    s.ok("worktree_setup ran in the walk's worktree (%s)" % cwd_up, cwd_up is not None and os.path.isfile(os.path.join(cwd_up, "deps.ok")), "")
    w.stop()
# a failing setup fails the start and takes the worktree away (negative control of the check above)
with World(orca=True, setup=["exit 5"]) as w:
    phase = w.phase_worktree()
    r = w.start("--repo", phase)
    s.eq("failing worktree_setup: start exit %d, want 1" % r.returncode, r.returncode, 1)
    s.ok("failing worktree_setup: the failure is the setup's (not an `up` that lacks deps.ok): %s" % out(r)[-300:], "worktree setup failed: exit 5" in out(r), "")
    s.eq("failing worktree_setup: the worktree was removed", len(w.orca_calls("worktree", "rm")), 1)

# the part's repo is not an Orca worktree: a top-level row; a start that fails takes its worktree away again
with World(orca=True, env={"FAKE_AB_NO_CHROME": "1"}) as w:
    r = w.start()
    s.eq("orca, no Chrome: exit %d, want 77" % r.returncode, r.returncode, 77)
    creates = w.orca_calls("worktree", "create")
    s.ok("a repo Orca does not list gets a top-level row", len(creates) == 1 and "--no-parent" in creates[0] and "--parent-worktree" not in creates[0], str(creates))
    s.eq("a failed start removed its worktree", (len(w.orca_calls("worktree", "rm")), os.listdir(os.path.join(w.orca_dir, "workspaces", "alpha")) if os.path.isdir(os.path.join(w.orca_dir, "workspaces", "alpha")) else []), (1, []))

s.done()
