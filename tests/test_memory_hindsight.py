#!/usr/bin/env python3
"""A project's `memory` field wires Hindsight (plasma/memory.py): the server `hindsight` joins its MCP servers, two hook rows and the
connection's env go into its settings.local.json, all only on a machine whose Hindsight client is staged
(~/.hindsight/coding-agents/dist/claude-hook.js). Runs a copy of the engine in a toy HOME with toy projects (tests/sandbox.py), through
`plasma sync --apply`; nothing real is read or written. The registry the toy world holds has the one `hindsight` entry, as the stack's does.

Seen failing on the base commit, before plasma/memory.py read the field (this file as it is, 20 of 37 checks red; the rest are controls that
hold there too: the field taken out, the second sync, the valid-field control):
  FAIL loopback: UserPromptSubmit row claude-hook.js (timeout 30) -- got False, want True   (no UserPromptSubmit row: the field is not read)
  FAIL loopback: the server hindsight is in the project's MCP config -- got False, want True
  FAIL loopback: the connection env -- got {'HINDSIGHT_API_URL': None, 'HINDSIGHT_BANK_ID': None, ...}, want {'HINDSIGHT_API_URL': 'http://127.0.0.1:9077', ...}
  FAIL no client: one line names the installer -- got 0, want 1
  FAIL the integrations.hindsight line names the project's memory field -- got False, want True
  FAIL a memory field with no url: the project is refused naming memory.url -- got (0, False), want (1, False)
The two cases that guard against a wiring that ignores the machine pass on the base commit (nothing is wired there); each was seen red against a
throwaway version of the code, which makes them negative controls:
  a load step that joins the server while the client is absent: FAIL no client: server hindsight written on a machine with no staged claude-hook.js
  a version that wires without looking for the client:          FAIL no client: rows written on a machine with no ~/.hindsight/coding-agents
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

sys.path.insert(0, sandbox.PLASMA)
from plasma import lib  # noqa: E402  (only lib.hook_command and lib.hook_line, which read no HOME)

failures = []
n_checks = [0]


def want(label, got, expected):
    n_checks[0] += 1
    if got != expected:
        failures.append("%s -- got %r, want %r" % (label, got, expected))


INSTALL = "npx @vectorize-io/hindsight-coding-agents install claude-code"
REGISTRY = {"servers": {"toy-echo": {"type": "stdio", "command": "toy-echo", "args": [], "env": {}},
                        "hindsight": {"type": "stdio", "command": "node", "args": ["~/.hindsight/coding-agents/dist/mcp-server.js"], "env": {},
                                      "deny_tools": ["hindsight_capture_initiative"]}}}
ENV_KEYS = ("HINDSIGHT_API_URL", "HINDSIGHT_BANK_ID", "HINDSIGHT_AUTO_INJECT", "HINDSIGHT_RETAIN_SESSIONS", "HINDSIGHT_API_TOKEN")


def project_file(world, field):
    with open(os.path.join(world["stack"], "config", "projects", "hs.claude.json"), "w", encoding="utf-8") as fh:
        doc = {"project": "hs", "project_path": world["path"], "servers": ["toy-echo"], "skills_keep": ["*"]}
        if field is not None:
            doc["memory"] = field
        json.dump(doc, fh)


def world(tmp, field, staged=True):
    """A toy engine, home and project `hs` whose memory field is `field` (absent when None); the Hindsight client staged under the toy HOME or not."""
    root, home = os.path.join(tmp, "plasma"), os.path.join(tmp, "home")
    stack, machine = sandbox.stack_of(home), os.path.join(home, ".plasma")
    sandbox.copy_engine(root)
    sandbox.seed(root, stack=stack)
    sandbox.git(root, "init", "-q")
    sandbox.git(root, "add", "-A")
    projects = os.path.join(stack, "config", "projects")
    for f in os.listdir(projects):
        os.remove(os.path.join(projects, f))
    with open(os.path.join(stack, "config", "mcp-registry.json"), "w", encoding="utf-8") as fh:
        json.dump(REGISTRY, fh)
    path = os.path.join(tmp, "projects", "hs")
    os.makedirs(os.path.join(path, ".claude"))
    sandbox.git(path, "init", "-q")
    os.makedirs(os.path.join(machine, "credentials"))
    secrets = os.path.join(machine, "credentials", "secrets.json")
    with open(secrets, "w", encoding="utf-8") as fh:
        json.dump({"HS_TOKEN": "toy-token-value"}, fh)
    os.chmod(secrets, 0o600)
    dist = os.path.join(home, ".hindsight", "coding-agents", "dist")
    if staged:
        os.makedirs(dist)
        for name in ("claude-hook.js", "claude-stop-hook.js", "mcp-server.js"):
            with open(os.path.join(dist, name), "w") as fh:
                fh.write("// toy client\n")
    sandbox.installed_settings(home, root)
    w = {"root": root, "home": home, "stack": stack, "machine": machine, "path": path, "dist": dist,
         "env": sandbox.bare_env(home, tmp), "tmp": tmp}
    project_file(w, field)
    return w


def sync(w, *extra, only="hs"):
    r = subprocess.run([sys.executable, os.path.join(w["root"], "bin", "plasma"), "sync", "--apply"] + ([only] if only else []) + list(extra), cwd=w["root"],
                       env=w["env"], capture_output=True, text=True, timeout=300)
    return r.returncode, (r.stdout + r.stderr).splitlines()


def read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def written(w):
    """(settings.local.json, the project's mcpServers in ~/.claude.json, the claims of the settings file)."""
    sl = read(os.path.join(w["path"], ".claude", "settings.local.json"))
    cj = read(os.path.join(w["home"], ".claude.json"))
    key = [k for k in cj.get("projects", {}) if k.replace("\\", "/").rstrip("/").endswith("/projects/hs")]
    servers = cj.get("projects", {}).get(key[0], {}).get("mcpServers", {}) if key else {}
    claims = [c for f, cs in read(os.path.join(w["machine"], "state", "owned.json")).get("claims", {}).items()
              if f.replace("\\", "/").endswith("hs/.claude/settings.local.json") for c in cs]
    return sl, servers, claims


def rows(sl, event):
    return [h for g in (sl.get("hooks") or {}).get(event, []) for h in g.get("hooks", [])]


def row(w, sl, event, script, timeout):
    """The entry of `event` running `script` of the staged client, or None; its identity is the one lib.hook_command builds."""
    cmd = lib.hook_command("node", os.path.join(w["dist"], script))
    found = [h for h in rows(sl, event) if lib.hook_line(h) == cmd]
    return cmd, (found[0] if found and found[0].get("timeout") == timeout else None)


def wired(label, w, url, token, expect_in=True):
    """Every piece of the wiring is there (or, with expect_in False, none of it)."""
    sl, servers, claims = written(w)
    env = sl.get("env") or {}
    ups, ups_cmd = row(w, sl, "UserPromptSubmit", "claude-hook.js", 30)[::-1]
    stop, stop_cmd = row(w, sl, "Stop", "claude-stop-hook.js", 60)[::-1]
    if not expect_in:
        want(label + ": no hindsight server", "hindsight" in servers, False)
        want(label + ": no UserPromptSubmit or Stop row of the client",
             [h for e in ("UserPromptSubmit", "Stop") for h in rows(sl, e) if "claude-hook.js" in lib.hook_line(h) or "claude-stop-hook.js" in lib.hook_line(h)], [])
        want(label + ": no HINDSIGHT_ env", sorted(k for k in env if k.startswith("HINDSIGHT_")), [])
        want(label + ": no claim of a client row", [c for c in claims if c["kind"] == "hook" and "claude-hook.js" in json.dumps(c["at"])], [])
        return
    want(label + ": the server hindsight is in the project's MCP config", "hindsight" in servers, True)
    want(label + ": UserPromptSubmit row claude-hook.js (timeout 30)", ups is not None, True)
    want(label + ": Stop row claude-stop-hook.js (timeout 60)", stop is not None, True)
    want(label + ": the rows are claimed by the project", sorted(c["at"][-1] for c in claims if c["kind"] == "hook" and c["owner"] == "hs"
                                                                  and c["at"][-1] in (ups_cmd, stop_cmd)), sorted([ups_cmd, stop_cmd]))
    want(label + ": the connection env", {k: env.get(k) for k in ENV_KEYS if k != "HINDSIGHT_API_TOKEN"},
         {"HINDSIGHT_API_URL": url, "HINDSIGHT_BANK_ID": "b", "HINDSIGHT_AUTO_INJECT": "recall", "HINDSIGHT_RETAIN_SESSIONS": "true"})
    want(label + ": HINDSIGHT_API_TOKEN is the secret's value only when the field names one", env.get("HINDSIGHT_API_TOKEN"),
         "toy-token-value" if token else None)


tmp = sandbox.mkdtemp("memory-hindsight")

# --- loopback url, a token: the whole wiring, no `servers` entry for hindsight
port_url = "http://127.0.0.1:9077"
FIELD = {"backend": "hindsight", "url": port_url, "bank": "b", "token": "${HS_TOKEN}"}
w = world(os.path.join(tmp, "a"), FIELD)
code, out = sync(w)
want("loopback: sync exits 0", code, 0)
want("the project file does not list hindsight in servers", read(os.path.join(w["stack"], "config", "projects", "hs.claude.json"))["servers"], ["toy-echo"])
wired("loopback", w, port_url, True)

# --- a second sync changes nothing
snap = sandbox.manifest(w["path"]), sandbox.manifest(w["home"])
code, out = sync(w)
want("a second sync exits 0", code, 0)
want("a second sync changes nothing", (sandbox.manifest(w["path"]), sandbox.manifest(w["home"])) == snap, True)

# --- the field out: rows, env and server go
project_file(w, None)
code, out = sync(w)
want("the field taken out: sync exits 0", code, 0)
wired("field taken out", w, port_url, False, expect_in=False)

# --- a url that is not loopback is the same wiring; no token field, no HINDSIGHT_API_TOKEN
remote = "https://hindsight.example.org"
w = world(os.path.join(tmp, "b"), {"backend": "hindsight", "url": remote, "bank": "b"})
code, out = sync(w)
want("non-loopback: sync exits 0", code, 0)
wired("non-loopback, no token", w, remote, False)

# --- no client staged: none of it, and one line naming the installer
w = world(os.path.join(tmp, "c"), FIELD, staged=False)
code, out = sync(w)
want("no client: sync exits 0", code, 0)
sl, servers, claims = written(w)
want("no client: server hindsight written on a machine with no staged claude-hook.js", "hindsight" in servers, False)
want("no client: rows written on a machine with no ~/.hindsight/coding-agents",
     [h for e in ("UserPromptSubmit", "Stop") for h in rows(sl, e) if "claude-" in lib.hook_line(h) and "hook.js" in lib.hook_line(h)], [])
want("no client: no HINDSIGHT_ env", sorted(k for k in (sl.get("env") or {}) if k.startswith("HINDSIGHT_")), [])
want("no client: one line names the installer", len([l for l in out if INSTALL in l]), 1)
# Red before: "... got [(False, False)], want [(True, True)]" (the reader met the two `!` lines of the next sync unwarned).
want("no client: that line says what the next sync needs and what it takes out",
     [("config/mcp-registry.json" in l, "takes out" in l and "intended" in l) for l in out if INSTALL in l], [(True, True)])
want("no client: that line is NOT RUN, NOT ARMED", [l for l in out if INSTALL in l and lib.NOT_ARMED.strip() in l] != [], True)

# --- the line says it is the project's field that the refusal names
w = world(os.path.join(tmp, "d"), None)
doc = read(os.path.join(w["stack"], "config", "plasma.json"))
doc.setdefault("integrations", {})["hindsight"] = True
with open(os.path.join(w["stack"], "config", "plasma.json"), "w", encoding="utf-8") as fh:
    json.dump(doc, fh)
code, out = sync(w)
said = [l for l in out if "hindsight" in l.lower()]
want("integrations.hindsight: plasma sync exits 1", code, 1)
want("the integrations.hindsight line names the project's memory field", len(said) == 1 and "`memory`" in said[0], True)

# --- a memory field of the wrong shape is a project error naming the key
BAD = (("no url", {"backend": "hindsight", "bank": "b"}, "memory.url"),
       ("a backend other than hindsight", {"backend": "mem0", "url": port_url, "bank": "b"}, "memory.backend"),
       ("a token that is not a ${NAME}", {"backend": "hindsight", "url": port_url, "bank": "b", "token": "plain-secret"}, "memory.token"),
       ("no bank", {"backend": "hindsight", "url": port_url}, "memory.bank"),
       ("a url that is not http", {"backend": "hindsight", "url": "ftp://x", "bank": "b"}, "memory.url"),
       ("a url with credentials", {"backend": "hindsight", "url": "https://user:pass@hindsight.example.org", "bank": "b"}, "memory.token"),
       ("a url with a username", {"backend": "hindsight", "url": "https://user@hindsight.example.org", "bank": "b"}, "memory.token"),
       ("a url that cannot be parsed", {"backend": "hindsight", "url": "http://[::1", "bank": "b"}, "memory.url"),
       ("not an object", "hindsight", "memory"))
w = world(os.path.join(tmp, "e"), None)
for label, field, key in BAD:
    project_file(w, field)
    code, out = sync(w, only="--all")  # `sync NAME` refuses it before any generator runs
    named = [l for l in out if key in l and "nothing written for this project" in l]
    want("a memory field with %s: the project is refused naming %s" % (label, key), (len(named), "hindsight" in written(w)[1]), (1, False))
project_file(w, {"backend": "hindsight", "url": "ftp://user:ftp-secret-val@hindsight.example.org", "bank": "b"})
code, out = sync(w, only="--all")
want("non-http url with credentials: refused without echoing the password",
     (any("memory.token" in l and "nothing written for this project" in l for l in out), any("ftp-secret-val" in l for l in out)), (True, False))
project_file(w, {"backend": "hindsight", "url": port_url, "bank": "b", "token": "${HS_TOKEN}"})  # the control: the same file, valid, is accepted
code, out = sync(w, only="--all")
want("control: the valid field is no project error", [l for l in out if "nothing written for this project" in l], [])

# --- http:// is for an address of this computer, any other is https://. Seen failing: "memory.url http://192.0.2.10:9077 is refused, saying
# https:// -- got None, want True" (and the four hosts beside it); "http://[::1" raised ValueError: Invalid IPv6 URL out of every sync.
def url_error(url):
    return lib.project_error({"project": "hs", "memory": {"backend": "hindsight", "url": url, "bank": "b"}})


for url in ("http://localhost:9077", "http://LOCALHOST", "http://127.0.0.1:9077", "http://127.8.9.10", "http://[::1]:9077", "https://hindsight.example.org"):
    want("memory.url %s is accepted" % url, url_error(url), None)
for url in ("http://hindsight.example.org", "http://192.0.2.10:9077", "http://[2001:db8::1]", "http://127.0.0.1.example.org", "http://localhost.example.org"):
    why = url_error(url)
    want("memory.url %s is refused, saying https://" % url, why and "memory.url" in why and "https://" in why and "localhost" in why, True)
# plasma adds /health to the address, so one with a query or a fragment is refused. Seen failing: "memory.url with ?key=toy-key is refused,
# naming memory.token and not the address -- got None, want True" (and the two beside it).
for tail in ("?key=toy-key", "#toy-key", "/?"):
    why = url_error("https://hindsight.example.org" + tail)
    want("memory.url with %s is refused, naming memory.token and not the address" % tail,
         why and "memory.url" in why and "memory.token" in why and "toy-key" not in why and "example.org" not in why, True)
# The refusal does not repeat the address, which may hold a secret. Seen failing: "the refusal of http://hindsight.example.org/?key=toy-key
# leaves the address out -- got True, want False".
for url in ("http://hindsight.example.org/?key=toy-key", "ftp:user:toy-key@hindsight.example.org"):
    want("the refusal of %s leaves the address out" % url, "toy-key" in url_error(url), False)

# --- missing `node` on Linux (windows=False) refuses derive_hindsight too (no hooks written without the server)
empty_path = os.path.join(tmp, "no-node")
os.makedirs(empty_path)
probe = ("import json, sys; sys.path.insert(0, sys.argv[1]); from plasma import memory, sysutil; "
         "sysutil.WINDOWS = False; p = {'memory': {'backend': 'hindsight', 'url': 'http://127.0.0.1:9077', 'bank': 'b'}}; "
         "errs = memory.derive_hindsight(p, 'hs.claude.json'); print(json.dumps([errs, 'hooks' in p, 'env' in p]))")
pr = subprocess.run([sys.executable, "-P", "-c", probe, w["root"]], env=dict(w["env"], PATH=empty_path), capture_output=True, text=True, timeout=60)
got = json.loads(pr.stdout.strip()) if pr.returncode == 0 else [pr.stderr]
want("linux no-node: derive_hindsight refuses naming node and writes neither hooks nor env",
     (pr.returncode, len(got[0]) == 1 and "node" in got[0][0], got[1], got[2]) if len(got) == 3 else got, (0, True, False, False))

sandbox.cleanup(bool(failures))
if failures:
    for f in failures:
        print("FAIL " + f)
    print("%d of %d checks failed" % (len(failures), n_checks[0]))
    sys.exit(1)
print("ok: %d checks" % n_checks[0])
