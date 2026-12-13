"""The UI walk's app and its browser, through agent-browser 0.43.0 (the version Orca bundles, installed by forge's toolchain) in a headless
Chrome of its own: fwx walk start --dir D --part N --round K [--repo P]; stop (--run R | --dir D); browser --run R SESSION VERB...;
converge --run R. ui-walk.md (execute/references) is the user of each.

`start` runs `project.app_run.up` in --repo (default: the current repository), or, with `orca` on PATH, in a worktree of its own, `<part>-ui-walk-r<K>`
(made through execute/spawn.py: a child row of --repo when Orca lists it, at its HEAD; recorded as `worktree` in run.json), waits for the app, opens one probe session with the demo
login `up` left in `<run>/login.json`, sees the `ready` text, closes it and writes `<D>/ui-walk/<part>-<round>/run.json`. Exit 0 armed; 77 a
NOT RUN (printed `NOT RUN, NOT ARMED: ...`, never 0); 2 a usage error or an url that is not local or already answers; 1 any other failure,
with the app brought down. `stop` closes every session with a daemon file in the run's socket folder, ends a daemon pid that outlives `close`
(only one older than its pid file), removes the socket folder, profiles/ and login.json, runs `down`, writes down.json; exit 1 when a session
is left or the app still answers. After `down`, `stop` removes the walk's worktree (Orca `worktree rm` and `git branch -d`), and keeps it, saying why in
down.json's `worktree`, when it holds changes or the app still answers. `converge` turns the CONFIRMED and PLAUSIBLE rows of every verified-*.json into fix.json (the findings
`fwx wave run --fix` takes, a row with `duplicate_of` left out when the row it names is itself one of them and not a duplicate) and the CONTRADICTED rows, whole, into contradicted.json; UNVERIFIED rows are dropped; exit 1, nothing written, for
a kept row with no file, an unknown verdict or a repeated id. `browser` is the walkers' one way to the driver: it pins session (`<run>-SESSION`),
socket folder (a short folder of the temp dir, so a Unix socket path stays under 108 bytes, apart from ~/.agent-browser, which Orca uses),
profile and cwd, opens a session on its first call, lets through what the allow-list below names and chooses the path of every capture; exit 2
and nothing run for a refusal. A second `start` of a part and round keeps fix.json, contradicted.json, shots/ and downloads/, moves verified-*,
rechecked-* and findings-* to earlier/ and removes the rest.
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
from fwx.execute import orca, spawn, worktree_setup
from fwx.execute.base import WaveError, git, out

VERSION = "agent-browser 0.43.0"  # the version Orca bundles; any other is a NOT RUN
LOCAL = ("127.0.0.1", "localhost", "::1")
USAGE = ("usage: fwx walk start --dir D --part N --round K [--repo P] | fwx walk stop (--run R | --dir D)\n"
         "       fwx walk browser --run R SESSION VERB [ARGS...]\n")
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


def _env(run_dir, session):
    """The driver's environment: none of the caller's AGENT_BROWSER_*; the run's socket folder and session; and the empty config of that
    folder as the only one, so no ~/.agent-browser/config.json or ./agent-browser.json sets what BROWSER_FLAGS refuses."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENT_BROWSER_")}
    sock = _socket_dir(run_dir)
    env.update(AGENT_BROWSER_SOCKET_DIR=sock, AGENT_BROWSER_SESSION=session, AGENT_BROWSER_CONFIG=os.path.join(sock, "config.json"))
    return env


def _ab(run, session, args, timeout=60):
    """The driver for the session `session` (its whole name, `<run>-<name>`) of the run: its socket folder, session name and cwd, none of the caller's AGENT_BROWSER_*."""
    return _run([run["binary"]] + args, timeout=timeout, cwd=run["run_dir"], env=_env(run["run_dir"], session))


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


def _set_cookies(run, session, cookies):
    for c in cookies:
        args = ["cookies", "set", c["name"], c["value"], "--url", run["url"]]
        if isinstance(c.get("expires"), (int, float)) and c["expires"] > 0:  # a storage state writes -1 for a session cookie
            args += ["--expires", str(int(c["expires"]))]
        rc, out, err = _ab(run, session, args)
        if rc != 0:
            raise Failed("cookie %s was refused: %s" % (c["name"], err or out))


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
    _set_cookies(run, probe, cookies)
    rc, out, err = _ab(run, probe, ["open", run["url"]])
    if rc != 0:
        raise Failed("the probe could not open %s: %s" % (run["url"], err or out))
    if app.get("ready"):
        rc, out, err = _ab(run, probe, ["wait", "--text", app["ready"], "--timeout", str(int(limit * 1000))], timeout=limit + 30)
        if rc != 0:
            raise Failed("the ready text %r did not show at %s within %g s: %s" % (app["ready"], run["url"], limit, err or out))
    _ab(run, probe, ["close"])


def _ours(pid, pid_file):
    """Whether the process started no later than its pid file was written (the daemon writes it): a reused pid starts after. None when
    its start cannot be read."""
    started = sysutil.process_started(pid)
    return None if started is None else started <= os.path.getmtime(pid_file) + 2


def _make_worktree(run, run_dir, repo, part, rnd):
    """The walk's worktree `<part>-ui-walk-r<rnd>`, at the HEAD of `repo` and a child of it when Orca lists it (else a top-level row), recorded in
    run.json as it is made. Its path. Failed when Orca cannot make it."""
    top, here = config.repo_checkout(repo), os.path.realpath(repo)
    st = {"worktrees": []}

    def save():
        if st["worktrees"]:
            run["worktree"] = {k: st["worktrees"][0][k] for k in ("path", "branch", "id")}
        else:
            run.pop("worktree", None)
        _write(os.path.join(run_dir, "run.json"), run)

    try:
        sha = out(repo, "rev-parse", "HEAD")
        if not sha:
            raise WaveError("%s has no HEAD" % repo)
        listed = any(isinstance(r, dict) and r.get("path") and os.path.realpath(r["path"]) == here for r in orca.worktree_list())
        if not listed:
            orca.ensure_repo(top)
        branch, k = "fwx-wt/ui-walk-%s-r%s" % (part, rnd), 1
        while git(top, "show-ref", "--verify", "--quiet", "refs/heads/" + branch).returncode == 0:  # a kept walk worktree holds its branch; Orca checks an existing one out as it is
            k += 1
            branch = "fwx-wt/ui-walk-%s-r%s-a%d" % (part, rnd, k)
        path = spawn.create(st, save, main=config.main_checkout(repo), repo=top, run="ui-walk", name="%s-ui-walk-r%s" % (part, rnd), sha=sha,
                            branch=branch, role="ui-walk", unit="%s-%s" % (part, rnd), comment="fwx ui walk",
                            parent=here if listed else None)["path"]
        worktree_setup.run(path, config.setup_commands(path))  # Orca made it with --setup skip: the app's dependencies are not there yet
        return path
    except (WaveError, config.ConfigError, worktree_setup.SetupFailed) as e:
        raise Failed("the walk's worktree could not be made: %s" % e)


def _drop_worktree(rec, repo):
    """What `down.json` says of the walk's worktree: removed (and a note of a branch that stayed), or kept and why."""
    if not rec.get("path"):
        return "kept: run.json records no path, so Orca may hold a worktree of this walk (`orca worktree list` shows it)"
    try:
        notes = spawn.remove(rec, repo)
    except WaveError as e:
        return "kept: %s" % e
    return "; ".join(["removed"] + notes)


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
        except FileNotFoundError:
            pid = None  # `close` ended the daemon and it removed its file
        except (OSError, ValueError):
            sys.stderr.write("fwx walk: could not read the pid file of the session %s, so it was not ended\n" % name)
            left.append(name)
            continue
        mine = _ours(pid, os.path.join(sock, name + ".pid")) if pid and sysutil.pid_alive(pid) else False
        if mine is None:
            sys.stderr.write("fwx walk: could not verify the pid %d of the session %s, so it was not ended\n" % (pid, name))
            left.append(name)
            continue
        if mine:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
            _wait(lambda: not sysutil.pid_alive(pid), 5)
        (left if mine and sysutil.pid_alive(pid) else closed).append(name)
    _rm(sock)
    _rm(os.path.join(run_dir, "profiles"))
    _rm(os.path.join(run_dir, "login.json"))
    try:
        _, app, limit = _app(run["repo"])
    except (NotRun, Usage, config.ConfigError):
        app, limit = None, 30
    wt = run.get("worktree")
    if app:
        p = _sh(app["down"], (wt or {}).get("path") or run["repo"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
    answering = _answers(run["url"]) and not _wait(lambda: not _answers(run["url"]), min(limit, 30))
    down = {"sessions_closed": closed, "sessions_left": left, "app_answers": answering}
    if wt:
        down["worktree"] = "kept: the app still answers, so it still runs from there" if answering else _drop_worktree(wt, run["repo"])
    _write(os.path.join(run_dir, "down.json"), down)
    return down


def _start(argv):
    o = _opts(argv, ("--dir", "--part", "--round", "--repo"))
    if not all(k in o for k in ("--dir", "--part", "--round")) or not o["--part"].isdigit() or not o["--round"].isdigit():
        raise Usage("--dir, --part N and --round K are needed")
    if os.environ.get("FWX_FACTORY_CONTAINER") == "1":
        raise NotRun("the factory container has no browser for the app: the walk runs in a session on a machine with the app's ports")
    repo = os.path.realpath(o.get("--repo") or ".")
    cfg, app, limit = _app(repo)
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
    _write(os.path.join(sock, "config.json"), {})
    run = {"armed": False, "run_dir": run_dir, "repo": repo, "url": url, "binary": binary, "version": version, "socket_dir": sock,
           "capacity": config.cap(cfg, "reviewer")}
    _write(os.path.join(run_dir, "run.json"), run)  # before `up`, so `stop --dir` finds a start that was cut off
    cwd = repo
    if sysutil.find_program("orca") is not None:
        try:
            cwd = _make_worktree(run, run_dir, repo, o["--part"], o["--round"])
        except Failed:
            _stop_run(run_dir)
            raise
    env = dict(os.environ, FWX_WALK_STATE=os.path.join(run_dir, "login.json"))
    with open(os.path.join(run_dir, "up.log"), "wb") as log:
        up = sysutil.spawn_group([sysutil.posix_shell(), "-c", app["up"]], cwd=cwd, env=sysutil.shell_env(env), stdin=subprocess.DEVNULL,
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


# ---- browser: the allow-list of agent-browser 0.43.0 -------------------------------------------------------------------------------
# What a walk uses; every other verb of `agent-browser --help` (cookies, state, close, connect, session, install, doctor, record, clipboard,
# read, batch, trace, ... ) would leave the run, write where it likes or set the login, and is refused.
BROWSER_VERBS = ("click", "dblclick", "type", "fill", "press", "keyboard", "hover", "focus", "check", "uncheck", "select", "drag", "scroll",
                 "scrollintoview", "wait", "snapshot", "eval", "back", "forward", "reload", "get", "is", "find", "mouse", "storage", "console",
                 "errors", "highlight", "set", "network", "tab", "diff", "open", "pushstate", "vitals", "a11y", "upload", "download", "screenshot", "pdf")
BROWSER_FLAGS = ("--session", "--profile", "--headed", "--cdp", "--executable-path", "--extension", "--state", "--proxy", "--config", "--namespace",
                 "--restore", "--restore-save", "--session-name", "--auto-connect", "--provider", "-p", "--engine", "--init-script", "--args",
                 "--download-path", "--screenshot-dir", "--headers", "--cdp-headers", "--action-policy", "--enable", "--ca-cert", "--allow-file-access")
VALUE_FLAGS = ("--selector", "--tags")  # the flags of a11y and vitals that take a value
SUBVERBS = {"set": ("viewport", "device", "media", "offline", "geo"), "network": ("route", "unroute", "requests"), "diff": ("snapshot",)}
CAPTURE = {"screenshot": ("png", ("--full", "--annotate", "--json")), "pdf": ("pdf", ("--json",))}
SESSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\Z")
FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")


def _origin(url):
    """(host, port) of an http(s) url, or None. A backslash is refused: urlsplit keeps it in the authority, a browser reads it as /."""
    if "\\" in url:
        return None
    try:
        parts = urlsplit(url if "://" in url else "http://" + url)
        return (parts.hostname, parts.port or {"http": 80, "https": 443}.get(parts.scheme)) if parts.scheme in ("http", "https") else None
    except ValueError:
        return None


def _same_app(run, url):
    return _origin(url) is not None and _origin(url) == _origin(run["url"])


def _next_name(folder, prefix):
    """`prefix-k` with k the next free number among the files of folder, whatever their extension."""
    taken = [int(m.group(1)) for n in (os.listdir(folder) if os.path.isdir(folder) else []) for m in [re.match(re.escape(prefix) + r"-(\d+)(\.|\Z)", n)] if m]
    return "%s-%d" % (prefix, max(taken, default=0) + 1)


def _vet(run, session, args):
    """(argv for the driver, the capture path or None) or Usage with the reason of the refusal."""
    for a in args:
        if a.split("=", 1)[0] in BROWSER_FLAGS:
            raise Usage("%s is refused: it would leave the run's daemon, profile or browser, or write where it likes" % a.split("=", 1)[0])
    verb, rest = args[0], args[1:]
    if verb not in BROWSER_VERBS:
        raise Usage("%s is refused: a walk does not use it (the verbs of %s that it does are in the allow-list of walk.py)" % (verb, VERSION))
    sub, run_dir = rest[:1], run["run_dir"]
    if verb == "get" and sub == ["cdp-url"]:
        raise Usage("get cdp-url is refused: it hands out the debugging endpoint of the run's browser")
    if verb in SUBVERBS and (sub or [""])[0] not in SUBVERBS[verb]:
        raise Usage("%s %s is refused: only %s of it is walked" % (verb, (sub or [""])[0], ", ".join(SUBVERBS[verb])))
    if verb == "wait" and any(a.split("=", 1)[0] == "--download" for a in rest):
        raise Usage("wait --download is refused: its path would be the caller's")
    plain = [a for a, before in zip(rest, [""] + rest) if not a.startswith("-") and before not in VALUE_FLAGS]  # every other argument is an url
    urls = {"open": rest[:1] or [""], "pushstate": rest[:1] or [""], "tab": rest[1:2] if sub == ["new"] else [], "vitals": plain, "a11y": plain}
    for url in urls.get(verb, []):
        if not _same_app(run, url) and not (verb == "pushstate" and url.startswith("/") and not url.startswith("//") and "\\" not in url):
            raise Usage("%s %s is refused: the walk tests the app at %s only" % (verb, url, run["url"]))
    if verb == "tab" and sub and not (sub[0] in ("list", "close", "new") or re.fullmatch(r"t?\d+", sub[0])):
        raise Usage("tab %s is not a tab command of %s" % (sub[0], VERSION))
    if verb == "upload":
        files = [a for a in rest[1:] if not a.startswith("-")]
        for f in files:
            full = os.path.realpath(os.path.join(run_dir, f))
            if f.startswith("~") or os.path.commonpath([full, run_dir]) != run_dir:
                raise Usage("upload %s is refused: only a file under %s may be sent to the app" % (f, run_dir))
        if not files:
            raise Usage("upload needs a selector and a file under %s" % run_dir)
    if verb == "download":
        if len(rest) not in (1, 2) or (len(rest) == 2 and not FILE_NAME.match(rest[1])):
            raise Usage("download SELECTOR [NAME]: the file lands in %s, NAME is a bare file name" % os.path.join(run_dir, "downloads"))
        folder = os.path.join(run_dir, "downloads")
        os.makedirs(folder, exist_ok=True)
        return [verb, rest[0], os.path.join(folder, rest[1] if len(rest) == 2 else _next_name(folder, session) + ".download")], None
    if verb in CAPTURE:
        ext, flags = CAPTURE[verb]
        extra = [a for a in rest if a not in flags]
        if extra:
            raise Usage("%s takes only %s: the path is chosen by the wrapper (%s), got %r" % (verb, ", ".join(flags), os.path.join(run_dir, "shots"), extra[0]))
        folder = os.path.join(run_dir, "shots")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "%s.%s" % (_next_name(folder, session), ext))
        return [verb, path] + rest, path
    return args, None


def _begin(run, name, full):
    """The first call of a session: its profile, the login cookies, the app's url, the viewport, and sessions/NAME.json."""
    profile = os.path.join(run["run_dir"], "profiles", name)
    rc, out, err = _ab(run, full, ["--profile", profile, "open", "about:blank"])
    if rc != 0:
        raise Failed("the session %s did not open: %s" % (name, err or out))
    _set_cookies(run, full, _login_cookies(run["run_dir"], False))
    for args in (["open", run["url"]], ["set", "viewport", "1309", "818"]):
        rc, out, err = _ab(run, full, args)
        if rc != 0:
            raise Failed("%s failed for the session %s: %s" % (" ".join(args[:2]), name, err or out))
    os.makedirs(os.path.join(run["run_dir"], "sessions"), exist_ok=True)
    _write(os.path.join(run["run_dir"], "sessions", name + ".json"), {"session": name, "driver_session": full, "profile": profile, "url": run["url"]})


def _browser(argv):
    argv = list(argv)
    if argv[:1] != ["--run"] or len(argv) < 2:
        raise Usage("no run: fwx walk browser --run R SESSION VERB...")
    run_dir = os.path.realpath(argv[1])
    name, args = (argv[2] if len(argv) > 2 else ""), argv[3:]
    run = _read(os.path.join(run_dir, "run.json"))
    if not isinstance(run, dict) or not run.get("armed"):
        raise Usage("%s has no armed run (fwx walk start)" % run_dir)
    if os.path.exists(os.path.join(run_dir, "down.json")):
        raise Usage("the run %s is down" % run_dir)
    if not SESSION.match(name) or not args:
        raise Usage("SESSION is letters, digits, - and _; VERB follows it")
    run["run_dir"] = run_dir
    final, path = _vet(run, name, args)
    full = "%s-%s" % (os.path.basename(run_dir), name)
    if not os.path.exists(os.path.join(run_dir, "sessions", name + ".json")):
        _begin(run, name, full)
    try:
        r = subprocess.run([run["binary"]] + final, cwd=run_dir, env=_env(run_dir, full), capture_output=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed("the driver did not answer: %s" % e)
    for stream, data in ((sys.stdout, r.stdout), (sys.stderr, r.stderr)):
        stream.flush()
        stream.buffer.write(data)
        stream.buffer.flush()
    if r.returncode == 0 and path:
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            raise Failed("the driver said it saved %s, and the file is %s" % (path, "empty" if os.path.exists(path) else "missing"))
        print(path)
    return r.returncode


VERDICTS = ("CONFIRMED", "PLAUSIBLE", "CONTRADICTED", "UNVERIFIED")


def _text(v):
    return "\n".join(str(x) for x in v) if isinstance(v, list) else str(v if v is not None else "")


def _converge(argv):
    o = _opts(argv, ("--run",))
    if "--run" not in o:
        raise Usage("fwx walk converge --run R")
    run_dir = os.path.realpath(o["--run"])
    names = sorted(n for n in os.listdir(run_dir) if re.match(r"verified-.*\.json\Z", n))
    if not names:
        raise Failed("no verified-*.json in %s" % run_dir)
    fix, contradicted, dropped, seen = [], [], 0, {}
    for name in names:
        rows = _read(os.path.join(run_dir, name))
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise Failed("%s is not a list of rows" % name)
        for r in rows:
            rid = r.get("id")
            if rid in seen:
                raise Failed("the id %s is in %s and in %s" % (rid, seen[rid], name))
            seen[rid] = name
            verdict = r.get("verdict")
            if verdict not in VERDICTS:
                raise Failed("%s: row %s has the verdict %r, not one of %s" % (name, rid, verdict, ", ".join(VERDICTS)))
            if verdict == "UNVERIFIED":
                dropped += 1
            elif verdict == "CONTRADICTED":
                contradicted.append(r)
            else:
                if not (isinstance(r.get("file"), str) and r["file"].strip()):
                    raise Failed("%s: row %s names no file" % (name, rid))
                claim = "%s\nExpected: %s\nSteps:\n%s" % (_text(r.get("claim")), _text(r.get("expected")), _text(r.get("steps")))
                line = r.get("line")
                fix.append((r.get("duplicate_of"), {"id": rid, "file": r["file"], "line": line if isinstance(line, int) and not isinstance(line, bool) and line > 0 else 0,
                            "claim": claim, "evidence": _text(r.get("evidence")), "severity": r.get("severity")}))
    # a duplicate keeps its own row in the verifier's file and is not fixed twice, but only when the row it points at is fixed: a
    # CONFIRMED or PLAUSIBLE row that is not itself a duplicate; otherwise (UNVERIFIED, CONTRADICTED, unknown id, a pair pointing at each other) it stays
    originals = {f["id"] for dup, f in fix if not dup}
    fix = [f for dup, f in fix if not dup or dup not in originals]
    from fwx.execute import brief
    problems = brief.finding_problems(fix)
    if problems:
        raise Failed("fix.json would not pass finding_problems: " + "; ".join(problems))
    _write(os.path.join(run_dir, "fix.json"), fix)
    _write(os.path.join(run_dir, "contradicted.json"), contradicted)
    print(json.dumps({"fix": len(fix), "contradicted": len(contradicted), "dropped": dropped}))
    return 0


def main(argv):
    try:
        if argv[:1] == ["start"]:
            return _start(argv[1:])
        if argv[:1] == ["stop"]:
            return _stop(argv[1:])
        if argv[:1] == ["browser"]:
            return _browser(argv[1:])
        if argv[:1] == ["converge"]:
            return _converge(argv[1:])
        raise Usage("start, stop, browser or converge")
    except NotRun as e:
        print("NOT RUN, NOT ARMED: %s" % e)
        return 77
    except Usage as e:
        sys.stderr.write("fwx walk: %s\n%s" % (e, USAGE))
        return 2
    except (Failed, config.ConfigError, OSError) as e:
        sys.stderr.write("fwx walk: %s\n" % e)
        return 1
