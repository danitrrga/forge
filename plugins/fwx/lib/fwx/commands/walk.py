"""The UI walk's app and its browser: fwx walk start --dir D --part N --round K [--repo P]; fwx walk stop (--run R | --dir D).

A walk drives the project's app in a headless Chrome of its own, through agent-browser 0.43.0 (the version Orca bundles, installed by
forge's toolchain). `start` runs `project.app_run.up` in the checkout `--repo` names (default: the current repository), waits for the
app, opens one probe session with the demo login `up` left in `<run>/login.json`, sees the `ready` text, closes it and writes
`<D>/ui-walk/<part>-<round>/run.json`: {armed, run_dir, repo, url, binary, version, socket_dir, capacity}. Exit 0 armed; 77 a NOT RUN
(no driver of that version, no Chrome, no `app_run`, `app_run.run` set, the factory container), printed as `NOT RUN, NOT ARMED: ...`
and never exit 0; 2 a usage error or an url that is not local or already answers; 1 any other failure, with the app brought down.
`stop` closes every session that has a daemon file in the run's socket folder, ends a daemon pid that outlives `close`, removes the
socket folder, `<run>/profiles` and `<run>/login.json`, runs `down`, waits for the url to stop answering and writes down.json
{sessions_closed, sessions_left, app_answers}; exit 1 when a session is left or the app still answers. `stop --dir D` does that for
each run under D/ui-walk/ with a run.json and no down.json.

Every call of the driver runs with AGENT_BROWSER_SOCKET_DIR (a short folder of the system temp dir, so a Unix socket path stays under
108 bytes, and apart from ~/.agent-browser, which Orca uses), AGENT_BROWSER_SESSION, cwd `<run>`, and none of the caller's AGENT_BROWSER_*
variables. A second `start` of a part and round reuses its folder: fix.json, contradicted.json, shots/ and downloads/ stay; verified-*,
rechecked-* and findings-* go to earlier/; run.json, down.json, login.json, sessions/ and profiles/ go.
"""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from fwx import config, sysutil

VERSION = "agent-browser 0.43.0"  # the version Orca bundles; any other is a NOT RUN
LOCAL = ("127.0.0.1", "localhost", "::1")
USAGE = "usage: fwx walk start --dir D --part N --round K [--repo P] | fwx walk stop (--run R | --dir D)\n"
MOVED = re.compile(r"(verified-.*\.json|rechecked-.*\.json|findings-.*\.md)\Z")
DROPPED = ("run.json", "down.json", "login.json", "sessions", "profiles")
NO_CHROME = ("Failed to launch Chrome", "Auto-launch failed")


class NotRun(Exception):
    pass


class Failed(Exception):
    pass


class Usage(Exception):
    pass


def _opts(argv, want):
    out, i = {}, 0
    while i < len(argv):
        if argv[i] not in want or i + 1 >= len(argv) or argv[i + 1].startswith("--"):
            raise Usage("unknown or incomplete argument %r" % argv[i])
        out[argv[i]] = argv[i + 1]
        i += 2
    return out


def _answers(url):
    """Whether anything answers an http request at url (any status counts)."""
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=2).read()
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False
    return True


def _wait(until, seconds):
    end = time.monotonic() + seconds
    while True:
        if until():
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.2)


def _rm(path):
    for _ in range(20):  # Windows holds a profile open for a moment after its browser ends
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.exists(path):
            os.remove(path)
        if not os.path.exists(path):
            return
        time.sleep(0.25)


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(path, data):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1)
        f.write("\n")


def _mine(path):
    """Whether `path` is a folder of this user (the socket folder's name in the shared temp dir is predictable, so a pid file in a
    folder someone else made is never trusted)."""
    return os.path.isdir(path) and not os.path.islink(path) and (os.name == "nt" or os.lstat(path).st_uid == os.getuid())


def _socket_dir(run_dir):
    return os.path.join(tempfile.gettempdir(), "fwxw-" + hashlib.sha1(os.path.realpath(run_dir).encode("utf-8")).hexdigest()[:8])


def _sh(command, cwd, env=None, **popen):
    return subprocess.Popen([sysutil.posix_shell(), "-c", command], cwd=cwd, env=sysutil.shell_env(env or dict(os.environ)), **popen)


def _run(argv, timeout=30, **kw):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **kw)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", str(e)


def _driver():
    """(binary, version line): the toolchain's pinned install when mise is on PATH, else `agent-browser` on PATH; NotRun unless
    one prints exactly VERSION. Orca's install folder is never looked in."""
    found, tried = [], []
    mise = sysutil.find_program("mise")
    if mise:
        rc, out, _ = _run([mise, "which", "agent-browser"])
        if rc == 0 and out:
            found.append(out.splitlines()[0])
    on_path = sysutil.find_program("agent-browser")
    if on_path and on_path not in found:
        found.append(on_path)
    for binary in found:
        rc, out, _ = _run([binary, "--version"])
        if rc == 0 and out == VERSION:
            return binary, out
        tried.append("%s (%s)" % (binary, out if rc == 0 else "no version"))
    raise NotRun("no %s (found: %s): run forge toolchain --fix, or install %s on PATH" % (VERSION, ", ".join(tried) or "none", VERSION))


def _ab(run, session, args, timeout=60):
    """The driver for the session `session` (its whole name, `<run>-<name>`) of the run: its socket folder, session name and cwd, none of the caller's AGENT_BROWSER_*."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENT_BROWSER_")}
    env["AGENT_BROWSER_SOCKET_DIR"] = _socket_dir(run["run_dir"])
    env["AGENT_BROWSER_SESSION"] = session
    return _run([run["binary"]] + args, timeout=timeout, cwd=run["run_dir"], env=env)


def _app(cwd):
    cfg = config.load(cwd, quiet=True)
    app = cfg["project"].get("app_run")
    if not app:
        raise NotRun("the project has no app_run, so there is no app to walk (project.app_run in .claude/fwx.json)")
    if app.get("run"):
        raise NotRun("app_run.run is set (%r): the browser needs the app's ports on this machine, and `run` keeps them inside another "
                     "network; expose them on 127.0.0.1 and leave app_run.run empty" % app["run"])
    for key in ("up", "down", "url"):
        if not isinstance(app.get(key), str) or not app[key].strip():
            raise Usage("app_run.%s is missing or not a string" % key)
    limit = app.get("ready_timeout_s", 30)
    if isinstance(limit, bool) or not isinstance(limit, (int, float)) or limit <= 0:
        raise Usage("app_run.ready_timeout_s is %r, not a number of seconds above 0" % (limit,))
    return cfg, app, limit


def _prepare(run_dir):
    """The recheck contract: what a second start of the same part and round keeps, moves and removes."""
    os.makedirs(os.path.join(run_dir, "earlier"), exist_ok=True)
    for name in os.listdir(run_dir):
        if MOVED.match(name):
            os.replace(os.path.join(run_dir, name), os.path.join(run_dir, "earlier", name))
        elif name in DROPPED:
            _rm(os.path.join(run_dir, name))


def _login_cookies(run_dir, declared):
    data = _read(os.path.join(run_dir, "login.json"))
    cookies = (data or {}).get("cookies") if isinstance(data, dict) else None
    if not cookies:
        if declared:
            raise Failed("app_run.login is set, but `up` left no cookie in %s" % os.path.join(run_dir, "login.json"))
        return []
    for c in cookies:
        if not isinstance(c, dict) or not isinstance(c.get("name"), str) or not isinstance(c.get("value"), str):
            raise Failed("login.json holds a cookie without a name and a value")
    return cookies


def _probe(run, app, limit):
    """One session that opens, logs in with the cookies of login.json, sees the ready text and closes. `--domain` and `--path` are
    refused by agent-browser on 127.0.0.1 (`Invalid cookie fields`), so every cookie is set for the app's url."""
    cookies = _login_cookies(run["run_dir"], app.get("login"))
    probe = "%s-probe" % os.path.basename(run["run_dir"])
    rc, out, err = _ab(run, probe, ["--profile", os.path.join(run["run_dir"], "profiles", "probe"), "open", "about:blank"])
    if rc != 0:
        if any(m in out + err for m in NO_CHROME):
            raise NotRun("agent-browser found no Chrome: install Google Chrome or Chromium, or run %s install (Chrome for Testing)" % run["binary"])
        raise Failed("the probe session did not open: %s" % (err or out))
    for c in cookies:
        args = ["cookies", "set", c["name"], c["value"], "--url", run["url"]]
        if isinstance(c.get("expires"), (int, float)) and c["expires"] > 0:  # a storage state writes -1 for a session cookie
            args += ["--expires", str(int(c["expires"]))]
        rc, out, err = _ab(run, probe, args)
        if rc != 0:
            raise Failed("cookie %s was refused: %s" % (c["name"], err or out))
    rc, out, err = _ab(run, probe, ["open", run["url"]])
    if rc != 0:
        raise Failed("the probe could not open %s: %s" % (run["url"], err or out))
    if app.get("ready"):
        rc, out, err = _ab(run, probe, ["wait", "--text", app["ready"], "--timeout", str(int(limit * 1000))], timeout=limit + 30)
        if rc != 0:
            raise Failed("the ready text %r did not show at %s within %g s: %s" % (app["ready"], run["url"], limit, err or out))
    _ab(run, probe, ["close"])


def _stop_run(run_dir):
    """Everything `stop` does for one run; the down.json it wrote."""
    run = _read(os.path.join(run_dir, "run.json"))
    if not isinstance(run, dict):
        raise Usage("no run.json in %s" % run_dir)
    run["run_dir"] = run_dir
    sock, closed, left = _socket_dir(run_dir), [], []
    names = sorted(f[:-4] for f in os.listdir(sock) if f.endswith(".pid")) if _mine(sock) else []
    for name in names:
        _ab(run, name, ["close"])
    for name in names:
        try:
            with open(os.path.join(sock, name + ".pid"), encoding="utf-8") as f:
                pid = int(f.read().strip())
        except (OSError, ValueError):
            pid = None
        if pid and sysutil.pid_alive(pid):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
            _wait(lambda: not sysutil.pid_alive(pid), 5)
        (left if pid and sysutil.pid_alive(pid) else closed).append(name)
    _rm(sock)
    _rm(os.path.join(run_dir, "profiles"))
    _rm(os.path.join(run_dir, "login.json"))
    try:
        _, app, limit = _app(run["repo"])
    except (NotRun, Usage, config.ConfigError):
        app, limit = None, 30
    if app:
        p = _sh(app["down"], run["repo"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
    answering = _answers(run["url"]) and not _wait(lambda: not _answers(run["url"]), min(limit, 30))
    down = {"sessions_closed": closed, "sessions_left": left, "app_answers": answering}
    _write(os.path.join(run_dir, "down.json"), down)
    return down


def _start(argv):
    o = _opts(argv, ("--dir", "--part", "--round", "--repo"))
    if not all(k in o for k in ("--dir", "--part", "--round")) or not o["--part"].isdigit() or not o["--round"].isdigit():
        raise Usage("--dir, --part N and --round K are needed")
    if os.environ.get("FWX_FACTORY_CONTAINER") == "1":
        raise NotRun("the factory container has no browser for the app: the walk runs in a session on a machine with the app's ports")
    repo = os.path.realpath(o.get("--repo") or ".")
    cfg, app, limit = _app(".")
    binary, version = _driver()
    url = app["url"]
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or parts.hostname not in LOCAL:
        raise Usage("app_run.url %s is not local (127.0.0.1, localhost or ::1)" % url)
    if _answers(url):
        raise Usage("something already answers at %s: stop it before a walk starts one" % url)
    run_dir = os.path.realpath(os.path.join(o["--dir"], "ui-walk", "%s-%s" % (o["--part"], o["--round"])))
    os.makedirs(run_dir, exist_ok=True)
    _prepare(run_dir)
    sock = _socket_dir(run_dir)
    _rm(sock)
    os.makedirs(sock, mode=0o700)
    run = {"armed": False, "run_dir": run_dir, "repo": repo, "url": url, "binary": binary, "version": version, "socket_dir": sock,
           "capacity": config.cap(cfg, "reviewer")}
    _write(os.path.join(run_dir, "run.json"), run)  # before `up`, so `stop --dir` finds a start that was cut off
    env = dict(os.environ, FWX_WALK_STATE=os.path.join(run_dir, "login.json"))
    with open(os.path.join(run_dir, "up.log"), "wb") as log:
        up = sysutil.spawn_group([sysutil.posix_shell(), "-c", app["up"]], cwd=repo, env=sysutil.shell_env(env), stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT)
    try:
        if not _wait(lambda: _answers(url) or (up.poll() not in (None, 0)), limit) or not _answers(url):
            raise Failed("%s did not answer within %g s (up exited %s; its output is in %s)" % (url, limit, up.poll(), os.path.join(run_dir, "up.log")))
        _probe(run, app, limit)
    except (NotRun, Failed, Usage):
        _stop_run(run_dir)
        raise
    run["armed"] = True
    _write(os.path.join(run_dir, "run.json"), run)
    print(json.dumps(run))
    return 0


def _stop(argv):
    o = _opts(argv, ("--run", "--dir"))
    if ("--run" in o) == ("--dir" in o):
        raise Usage("exactly one of --run R and --dir D")
    if "--run" in o:
        runs = [os.path.realpath(o["--run"])]
    else:
        base = os.path.join(o["--dir"], "ui-walk")
        runs = [os.path.realpath(os.path.join(base, n)) for n in sorted(os.listdir(base)) if os.path.isdir(base)] if os.path.isdir(base) else []
        runs = [r for r in runs if os.path.exists(os.path.join(r, "run.json")) and not os.path.exists(os.path.join(r, "down.json"))]
    bad = 0
    for run_dir in runs:
        down = _stop_run(run_dir)
        print("%s: %s" % (run_dir, json.dumps(down)))
        bad += bool(down["sessions_left"] or down["app_answers"])
    if not runs and "--dir" in o:
        print("no open run under %s" % o["--dir"])
    return 1 if bad else 0


def main(argv):
    try:
        if argv[:1] == ["start"]:
            return _start(argv[1:])
        if argv[:1] == ["stop"]:
            return _stop(argv[1:])
        raise Usage("start or stop")
    except NotRun as e:
        print("NOT RUN, NOT ARMED: %s" % e)
        return 77
    except Usage as e:
        sys.stderr.write("fwx walk: %s\n%s" % (e, USAGE))
        return 2
    except (Failed, config.ConfigError, OSError) as e:
        sys.stderr.write("fwx walk: %s\n" % e)
        return 1
