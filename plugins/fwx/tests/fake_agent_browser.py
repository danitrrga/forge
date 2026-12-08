"""A fake `agent-browser` for test_walk.py: the commands `fwx walk start` and `stop` send, with the answers 0.43.0 gave in a live probe.

Probed 2026-12-08 on Windows 11 with Orca's copy of the binary (`agent-browser 0.43.0`), one session, a fresh `--profile`, a short
`AGENT_BROWSER_SOCKET_DIR`, cwd with no agent-browser.json. Text output starts with a check mark; `--json` answers
`{"success":..,"data":..,"error":..}`. What the real tool printed (rc in brackets):
  --version                                  `agent-browser 0.43.0` [0]
  --profile P open <url>  (cold)             stdout `✓ ` and `  <url>`, stderr `[agent-browser] launched browser` [0]; the socket folder then
                                             holds <session>.{config,engine,pid,port,stream,target,version}; <session>.pid is the daemon's pid
  --profile P open about:blank               the same, so a session can launch before its cookies
  cookies set N V --url U                    `✓ Done` [0]; also with --expires <unix seconds>, --httpOnly, --secure, --sameSite Lax,
                                             --http-only and --same-site (the camelCase spellings are legacy, still accepted)
  cookies set N V --domain D --path /        `CDP error (Network.setCookies): Invalid cookie fields` [1] on 127.0.0.1, with or without
                                             --expires or --url (research/headless-probe.md rows 19-22)
  open <url>  (the session is running)       `✓ ` and `  <url>` [0]
  wait --text T [--timeout MS]               `T` [0]; the text missing: `Wait timed out after 1500ms` [1] (--json: success false, error)
  get text body                              the page's text [0]
  close                                      `✓ Browser closed` [0]
  open with AGENT_BROWSER_EXECUTABLE_PATH set to a missing file: stderr `✗ Auto-launch failed: Failed to launch Chrome at "<path>": The
                                             system cannot find the file specified. (os error 2)` [1], and the session's daemon files stay
Not probed, so not faked: any other verb answers `Unknown command` [2].

The fake keeps its state in the socket folder it is given (the default folder, when the variable is unset, is FAKE_AB_DEFAULT_DIR: the
stand-in for ~/.agent-browser, which Orca uses): <session>.pid, <session>.cookies and <session>.page. A page is what an http GET with
the stored cookies answered, so a toy app that shows its ready text only with a cookie works. Every call is a JSON line of
FAKE_AB_LOG: {argv, env (the AGENT_BROWSER_* variables), cwd}.
  FAKE_AB_VERSION         the version printed by --version (default 0.43.0)
  FAKE_AB_NO_CHROME=1     `open` fails as above
  FAKE_AB_CLOSE_LEAVES=1  `close` answers `✓ Browser closed` and leaves the daemon files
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


def main(argv):
    sock = os.environ.get("AGENT_BROWSER_SOCKET_DIR") or os.environ["FAKE_AB_DEFAULT_DIR"]
    session = os.environ.get("AGENT_BROWSER_SESSION", "default")
    log = os.environ.get("FAKE_AB_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"argv": argv, "cwd": os.getcwd(), "env": {k: v for k, v in os.environ.items() if k.startswith("AGENT_BROWSER_")}}) + "\n")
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
    if verb == "close":
        if os.environ.get("FAKE_AB_CLOSE_LEAVES") != "1":
            for path in state.values():
                if os.path.exists(path):
                    os.remove(path)
        return _out(OK + " Browser closed", as_json)
    return _fail("Unknown command: %s" % " ".join(args), as_json, rc=2)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
