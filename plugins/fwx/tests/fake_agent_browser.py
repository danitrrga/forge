"""A fake `agent-browser` for test_walk.py, answering as 0.43.0 did in a live probe (Windows 11, Orca's copy, one session, a fresh
`--profile`, a short AGENT_BROWSER_SOCKET_DIR). Text output starts with a check mark; `--json` answers {success, data, error}.
  --version `agent-browser 0.43.0`; open <url> `✓ ` and `  <url>` (a cold one: stderr `[agent-browser] launched browser`, and the socket
  folder holds <session>.pid, the daemon's pid); cookies set N V --url U [--expires S] `✓ Done`, with --domain/--path `CDP error
  (Network.setCookies): Invalid cookie fields` [1]; wait --text T [--timeout MS] `T`, else `Wait timed out after MSms` [1]; close `✓ Browser
  closed`; open with a missing Chrome: `✗ Auto-launch failed: Failed to launch Chrome at ...` [1], the daemon files staying; screenshot
  <path> writes it and says `✓ Screenshot saved to <path>` (no path: into ~/.agent-browser/tmp/screenshots); tab list/new/close; snapshot
  of a blank page `(empty page)`. Any other verb answers `✓ Done` (its real text was not probed; `pdf <path>` also writes its file).
State is kept in the socket folder (the default, FAKE_AB_DEFAULT_DIR, stands for ~/.agent-browser, which Orca uses): <session>.pid,
.cookies and .page (what an http GET with the stored cookies answered, so a toy app can show its ready text only with a cookie). Every
call is a JSON line of FAKE_AB_LOG: {argv, env (the AGENT_BROWSER_* variables), cwd}. FAKE_AB_VERSION sets the version; FAKE_AB_NO_CHROME=1
fails `open`; FAKE_AB_CLOSE_LEAVES=1 makes `close` leave the daemon files; FAKE_AB_NO_SHOT=1 makes captures write nothing.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

OK = "✓"
NO_CHROME = '✗ Auto-launch failed: Failed to launch Chrome at "%s": The system cannot find the file specified. (os error 2)'
COOKIE_FLAGS_WITH_VALUE = ("--url", "--expires", "--sameSite", "--same-site")
COOKIE_FLAGS_ALONE = ("--httpOnly", "--http-only", "--secure")


def _out(text, as_json, data=None):
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"success": True, "data": data or {}, "error": None}) if as_json else text)
    return 0


def _fail(text, as_json, rc=1, stream=None):
    if as_json:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"success": False, "data": None, "error": text}))
    else:
        sys.stderr.reconfigure(encoding="utf-8")
        print(text, file=stream or sys.stderr)
    return rc


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _cookies_set(args, as_json, state):
    name, value, rest, url, expires = args[0], args[1], args[2:], None, None
    i = 0
    while i < len(rest):
        flag = rest[i]
        if flag in ("--domain", "--path"):
            return _fail("CDP error (Network.setCookies): Invalid cookie fields", as_json)
        if flag in COOKIE_FLAGS_ALONE:
            i += 1
        elif flag in COOKIE_FLAGS_WITH_VALUE and i + 1 < len(rest):
            if flag == "--url":
                url = rest[i + 1]
            if flag == "--expires":
                expires = rest[i + 1]
            i += 2
        else:
            return _fail("unknown flag or extra argument: %s" % flag, as_json)
    cookies = _read(state["cookies"], {})
    cookies[name] = {"value": value, "expires": expires, "url": url}
    with open(state["cookies"], "w", encoding="utf-8") as f:
        json.dump(cookies, f)
    return _out(OK + " Done", as_json)


def _open(url, as_json, state):
    if os.environ.get("FAKE_AB_NO_CHROME") == "1":
        with open(state["pid"], "w") as f:  # the real daemon had started: its files stay
            f.write(str(os.getpid()))
        return _fail(NO_CHROME % os.path.join(os.path.dirname(state["pid"]), "missing-chrome"), as_json, stream=sys.stderr)
    first = not os.path.exists(state["pid"])
    if first:
        with open(state["pid"], "w") as f:
            f.write(str(os.getpid()))
    text = ""
    if url.startswith("http"):
        header = "; ".join("%s=%s" % (k, v["value"]) for k, v in _read(state["cookies"], {}).items())
        req = urllib.request.Request(url, headers={"Cookie": header} if header else {})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10) as r:
                text = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
        except OSError as e:
            return _fail("net::ERR_CONNECTION_REFUSED at %s (%s)" % (url, e), as_json)
    with open(state["page"], "w", encoding="utf-8") as f:
        f.write(text)
    if first:
        sys.stderr.write("[agent-browser] launched browser\n")
    return _out("%s \n  %s" % (OK, url), as_json)


def _wait(args, as_json, state):
    if args[:1] != ["--text"] or len(args) < 2:
        return _fail("Unknown wait mode", as_json, rc=2)
    ms = 25000
    if args[2:3] == ["--timeout"] and len(args) > 3:
        ms = int(args[3])
    end = time.monotonic() + ms / 1000
    while True:
        try:
            with open(state["page"], encoding="utf-8") as f:
                if args[1] in f.read():
                    return _out(args[1], as_json, {"text": args[1], "waited": "text"})
        except OSError:
            pass
        if time.monotonic() >= end:
            return _fail("Wait timed out after %dms" % ms, as_json)
        time.sleep(0.05)


def _capture(rest, as_json, ext, label):
    pos = [a for a in rest if not a.startswith("--")]
    path = pos[0] if pos else os.path.join(os.environ["FAKE_AB_DEFAULT_DIR"], "tmp", "screenshots", "screenshot-%d.%s" % (time.time_ns() // 1000000, ext))
    if os.environ.get("FAKE_AB_NO_SHOT") != "1":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"PNG fake " + str(time.time_ns()).encode())  # a different file each call
    return _out("%s %s saved to %s" % (OK, label, path), as_json)


def _tab(rest, as_json):
    if rest[:1] == ["new"]:
        return _out(rest[1] if len(rest) > 1 else "about:blank", as_json)
    if rest[:1] == ["close"]:
        return _out("%s Tab [t2] closed" % OK, as_json)
    return _out("→ [t1] about:blank - about:blank", as_json)


def main(argv):
    sock = os.environ.get("AGENT_BROWSER_SOCKET_DIR") or os.environ["FAKE_AB_DEFAULT_DIR"]
    session = os.environ.get("AGENT_BROWSER_SESSION", "default")
    log = os.environ.get("FAKE_AB_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"argv": argv, "cwd": os.getcwd(), "env": {k: v for k, v in os.environ.items() if k.startswith("AGENT_BROWSER_")}}) + "\n")
    cfg = os.environ.get("AGENT_BROWSER_CONFIG")
    if cfg and not os.path.isfile(cfg):  # as the real tool: a missing --config file is an error
        return _fail("config file not found: %s" % cfg, False)
    args, as_json, profile = list(argv), False, None
    while args and args[0] in ("--json", "--profile"):
        if args[0] == "--json":
            as_json = True
            args = args[1:]
        else:
            profile, args = args[1], args[2:]
    if args == ["--version"]:
        print("agent-browser %s" % os.environ.get("FAKE_AB_VERSION", "0.43.0"))
        return 0
    os.makedirs(sock, exist_ok=True)
    state = {k: os.path.join(sock, "%s.%s" % (session, k)) for k in ("pid", "cookies", "page")}
    verb, rest = (args[0], args[1:]) if args else ("", [])
    if profile and verb == "open":
        os.makedirs(profile, exist_ok=True)
    if verb == "open" and len(rest) == 1:
        return _open(rest[0], as_json, state)
    if verb == "cookies" and rest[:1] == ["set"] and len(rest) >= 3:
        return _cookies_set(rest[1:], as_json, state)
    if verb == "wait":
        return _wait(rest, as_json, state)
    if verb == "screenshot":
        return _capture(rest, as_json, "png", "Screenshot")
    if verb == "pdf" and rest:
        return _capture(rest, as_json, "pdf", "PDF")
    if verb == "tab":
        return _tab(rest, as_json)
    if verb == "snapshot":
        return _out("(empty page)", as_json)
    if verb == "close" and os.environ.get("FAKE_AB_CLOSE_LEAVES") != "1":
        for path in state.values():
            if os.path.exists(path):
                os.remove(path)
    return _out(OK + (" Browser closed" if verb == "close" else " Done"), as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
