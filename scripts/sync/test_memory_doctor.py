#!/usr/bin/env python3
"""memory_doctor.py's checks, driven through main() in-process on a toy CODEX_HOME.

main() runs with every path it reads pointed into a temp dir: the Codex config and hooks.json, the
known-empty backlog (absent) and the project list (one toy project with no memory, or the cases' own). Nothing under the real HOME is opened; the module is imported, never
run as a script, because the paths are module globals fixed at import time and setting HOME in a
worktree is refused by the permission classifier (round 7, S2's own evidence).

- A hooks.json that exists but does not parse (`{bad`), or parses to something that is not an
  object (`null`, `[1]`), FAILs with "hooks.json unreadable" and never says "every registered hook
  is trusted". Seen failing on b7d9773, load_json swallowed the ValueError and
  returned {}: "'{bad': exit 0, output '  PASS  codex-untrusted    every registered hook is
  trusted'", the same for `null`, and for `[1]`: "AttributeError: 'list' object has no attribute
  'get'" -- a traceback out of main().
- A missing hooks.json is no hooks, and still PASSes (the control): 0 examined.
- A manifest whose one hook carries a trust record PASSes and says 1 examined.
- A manifest with an untrusted hook WARNs, with the detail it always had.
- A manifest of the wrong shape at any depth (hooks, an event, a group, a group's hooks, a hook)
  FAILs the same way, and --hook still exits 0 with no traceback. Seen failing on 26b1cde:
  `{"hooks": ["x"]}` AttributeError: 'list' object has no attribute 'items';
  `{"hooks": {"SessionStart": ["x"]}}` AttributeError: 'str' object has no attribute 'get'; a
  string for an event's groups or a group's hooks enumerated characters.
- lib.hook_entries keeps the ORIGINAL indexes (the trust key is built from them) and counts what
  it skipped.
- A known-empty file that is broken or not an object FAILs by name instead of reading as "missing" or
  raising; a truncated settings.local.json FAILs by name.
- A project's `memory` field naming hindsight is a backend (14.5/T9): `backends_of` counts it, so memory-one-backend passes for it and
  FAILs for a project with it and claude-mem-lite both. With the client staged under the toy HOME, its line holds the two hook rows (by exact
  command, in its settings.local.json) and one `GET <url>/health` against a toy server on 127.0.0.1 that records every request and sees
  nothing else (the doctor never writes a memory); a stopped server, a server that does not answer inside the budget, a missing row and
  rows with no `node` on PATH are each a FAIL naming what is wrong; no client staged is NOT RUN, NOT ARMED naming the install command.
  Seen failing on the base commit, `backends_of` counting claude-mem-lite only, 13 of 46 cases red:
    FAIL backends_of: ([], ['claude-mem-lite'], ['claude-mem-lite'], [])
    FAIL server stopped: a FAIL naming the url (want FAIL with the server stopped, got PASS): exit 0; output ['  memory-one-backend -> NOT RUN,
      NOT ARMED: no project grants a backend, so there is nothing to look at']
  Negative control: the server never asked (hindsight-server taken out of check_hindsight) turns the stopped-server and the no-answer cases red.
"""
import contextlib
import http.server
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import traceback

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tests"))
import sandbox  # noqa: E402

# memory_doctor.py is loaded from a throwaway copy of the engine seeded with the fixtures' plasma.json (codex on,
# as the cases need), not from this checkout: the module reads config/plasma.json at import, and
# nothing here asserts anything about this machine's file. Red before, on a copy_engine copy in a toy HOME (M1):
# "! config/plasma.json missing -- run bin/plasma init" at this load (the file is the stack's, <stack>/config, of a toy HOME).
WORLD = sandbox.mkdtemp("memdoctor-world-")
sandbox.copy_engine(WORLD)
STACK = sandbox.stack_of(os.path.join(WORLD, "home"))  # lib.STACK of the toy HOME the module is loaded under: plasma.json is read there
sandbox.seed(WORLD, stack=STACK)
_saved_env = {v: os.environ.get(v) for v in sandbox.PROFILE_VARS}
sandbox.set_home(os.path.join(WORLD, "home"))  # before the load: lib.HOME, lib.STACK and the rest are computed there
spec = importlib.util.spec_from_file_location("memory_doctor", os.path.join(WORLD, "scripts", "sync", "memory_doctor.py"))
md = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(md)
finally:
    for _v, _val in _saved_env.items():
        if _val is None:
            os.environ.pop(_v, None)
        else:
            os.environ[_v] = _val

GOOD_HOOK = {"type": "command", "command": "echo toy"}
HOOK = {"hooks": {"SessionStart": [{"hooks": [GOOD_HOOK]}]}}


def write(p, text):
    with open(p, "w") as f:
        f.write(text)


def _invoke(hook=False):
    """main() once, with its state cleared and colour off. Returns (exit code or the traceback's last line, lines)."""
    md.COLOR = {k: "" for k in md.COLOR}
    md.DIM = md.OFF = ""
    for state in (md.fails, md.warns, md.backlog, md.known_still_failing, md.not_armed, md.looked, md.unstaged):
        state.clear()
    sys.argv = ["memory_doctor.py"] + (["--hook"] if hook else [])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            rc = md.main()
        except Exception:
            rc = traceback.format_exc().strip().splitlines()[-1]
    return rc, out.getvalue().splitlines()


def run_full(manifest, trusted=False, known=None, hook=False, settings=None):
    """main() against a fresh toy CODEX_HOME; manifest None means no hooks.json at all.
    known: raw text of the known-empty file, or None for none. settings: raw text of a toy project's
    settings.local.json (the project opts in to claude-mem-lite), or None for the one default project,
    which grants no memory at all (the row is then NOT RUN, NOT ARMED).
    Returns (exit code or the traceback's last line, every output line)."""
    home = sandbox.mkdtemp("memdoctor-test-")
    hooks = os.path.join(home, "hooks.json")
    config = os.path.join(home, "config.toml")
    write(config, '[hooks.state]\n%s = "x"\n' % json.dumps("%s:session_start:0:0" % hooks) if trusted else "")
    if manifest is not None:
        write(hooks, manifest)
    knownf = os.path.join(home, "known.json")
    if known is not None:
        write(knownf, known)
    md.CODEX_HOME, md.CODEX_USER_CONFIG = home, config
    md.KNOWN = knownf
    profs = {"base": {"project_path": os.path.join(home, "base")}}
    if settings is not None:
        proj = os.path.join(home, "proj")
        os.makedirs(os.path.join(proj, ".claude"))
        write(os.path.join(proj, ".claude", "settings.local.json"), settings)
        profs = {"toy": {"project_path": proj, "plugins_keep": [md.memory.LITE_PLUGIN]}}
    md.lib.projects = lambda skipped=None: profs
    md.known_map.clear()
    return _invoke(hook)


def harness(value):
    """The toy world's config/plasma.json with codex_harness set to `value` (a missing key when None)."""
    path = os.path.join(STACK, "config", "plasma.json")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    if value is None:
        doc.pop("codex_harness", None)
    else:
        doc["codex_harness"] = value
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    md.lib.settings.cache_clear()


def run(manifest, trusted=False):
    """Returns (exit code or the traceback's last line, the codex-untrusted lines of the output)."""
    rc, lines = run_full(manifest, trusted)
    return rc, [l for l in lines if "codex-untrusted" in l]


def integration(name, value):
    """The toy world's config/plasma.json with integrations.<name> set."""
    path = os.path.join(STACK, "config", "plasma.json")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc.setdefault("integrations", {})[name] = value
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    md.lib.settings.cache_clear()


def mb_run(profs, skipped=(), known=None, raw=None):
    """main() over a toy world whose project files are `profs` (as lib.projects() returns them) and `skipped` (files that could not
    be read); `raw` is the whole known-empty file, `known` its `known`. Returns (rc, lines)."""
    root = sandbox.mkdtemp("memdoctor-mb-")
    md.CODEX_HOME = os.path.join(root, "codex")
    integration("codex", False)
    md.KNOWN, md.HOME = os.path.join(root, "known.json"), root
    if known is not None:
        write(md.KNOWN, json.dumps({"known": known}))
    if raw is not None:
        write(md.KNOWN, json.dumps(raw))
    profs = {n: dict(p, project_path=os.path.join(root, p["project_path"])) for n, p in profs.items()}

    def projects(skipped_out=None):
        if skipped_out is not None:
            skipped_out.extend(skipped)
        return profs
    md.lib.projects = projects
    md.known_map.clear()
    return _invoke()


def has(lines, level, name, text=""):
    return any(ln.lstrip().startswith(level) and name in ln and text in ln for ln in lines)


def backend_cases(failures, cases):
    """memory-one-backend and memory-backend (check_one_backend): each project has the claude-mem-lite plugin; one without it, an
    unreadable project file, or looking at none while a backend is granted is a FAIL; a checkout that grants no backend is NOT RUN,
    NOT ARMED. The projects' folders are not there, so check_project says "not on this machine" and looks at nothing else.
    Seen red with check_one_backend's machine row made `check("machine", "memory-one-backend", True, detail)`:
      FAIL no backend beside one: memory-backend FAIL and the row FAILs: exit 1; output [... '  PASS  memory-one-backend 2 project(s) examined,
        1 with a backend, 1 failing (their lines are above)', ...]
      FAIL an unreadable project file: the row FAILs: exit 0; output ['  PASS  memory-one-backend 1 project(s) examined, 1 with a
        backend; 1 project file(s) could not be read: broken.claude.json']"""
    real = (md.KNOWN, md.CODEX_HOME, md.HOME, md.lib.projects)
    LITE = md.memory.LITE_PLUGIN

    def expect(label, ok, rc, lines):
        cases[0] += 1
        if not ok:
            failures.append("%s: exit %r; output %r" % (label, rc, [ln for ln in lines if "memory-" in ln]))
    try:
        rc, lines = mb_run({"toy": {"project_path": "toy", "plugins_keep": [LITE]}})
        expect("one backend (control): the row PASSes", has(lines, "PASS", "memory-one-backend", "1 project(s) examined, 1 with a backend")
               and not has(lines, "FAIL", "memory-"), rc, lines)
        rc, lines = mb_run({"toy": {"project_path": "toy", "plugins_keep": [LITE]}, "bare": {"project_path": "bare"}})
        # A project without a memory is allowed, and named. Red before: "exit 1; output [... '  FAIL  memory-backend     bare has no memory backend ...".
        expect("no backend beside one: a WARN naming the project, the row PASSes", rc == 0 and has(lines, "WARN", "memory-backend", "bare has no memory backend")
               and has(lines, "PASS", "memory-one-backend", "1 without one") and not has(lines, "FAIL", ""), rc, lines)
        rc, lines = mb_run({"toy": {"project_path": "toy", "plugins_keep": [LITE]}, "bare": {"project_path": "bare"}},
                           known={"bare/memory-backend": {"why": "none wanted", "since": "then"}})
        expect("a project declared without memory: KNOWN, no WARN and not stale", rc == 0 and has(lines, "KNOWN", "memory-backend", "none wanted")
               and not has(lines, "WARN", "") and not has(lines, "STALE", ""), rc, lines)
        # The same names beside `known` count for nothing, and the FAIL says where they go. Red before: exit 0 and no line naming the file.
        rc, lines = mb_run({"toy": {"project_path": "toy", "plugins_keep": [LITE]}}, raw={"_doc": "x", "bare/memory-backend": {"why": "none wanted", "since": "then"}})
        expect("a name outside `known`: a FAIL naming it and the shape", rc == 1 and has(lines, "FAIL", "known-empty", "bare/memory-backend")
               and has(lines, "FAIL", "known-empty", '{"known": {"NAME/memory-backend"'), rc, [ln for ln in lines if "known-empty" in ln] or lines)
        rc, lines = mb_run({"bare": {"project_path": "bare"}})
        expect("no project grants a backend: the row is NOT RUN, NOT ARMED", rc == 0 and has(lines, "", "memory-one-backend", "NOT RUN, NOT ARMED")
               and not has(lines, "FAIL", "memory-"), rc, lines)
        rc, lines = mb_run({"toy": {"project_path": "toy", "plugins_keep": [LITE]}}, skipped=[("broken.claude.json", "invalid JSON")])
        expect("an unreadable project file: the row FAILs", rc == 1 and has(
            lines, "FAIL", "memory-one-backend", "1 project file(s) could not be read: broken.claude.json"), rc, lines)
    finally:
        md.KNOWN, md.CODEX_HOME, md.HOME, md.lib.projects = real
        integration("codex", True)


def lite_installed_cases(failures, cases):
    """lite-capture-agrees: the plugin on in settings.local.json and not installed in Claude Code is a FAIL, since nothing captures then.
    Red before: "FAIL on and not installed: exit 1; output ['  PASS  lite-capture-agrees plugin enabled']"."""
    lite = md.memory.LITE_PLUGIN
    installed = os.path.join(md.lib.HOME, ".claude", "plugins", "installed_plugins.json")
    on = json.dumps({"enabledPlugins": {lite: True}})
    for label, doc, level, text in (("on and not installed", None, "FAIL", "claude plugin install " + lite),
                                    ("on, another plugin installed", {"plugins": {"other@market": [{"version": "1"}]}}, "FAIL", "claude plugin install " + lite),
                                    ("on and installed", {"plugins": {lite: [{"version": "1"}]}}, "PASS", "installed")):
        if doc is not None:
            os.makedirs(os.path.dirname(installed), exist_ok=True)
            write(installed, json.dumps(doc))
        rc, lines = run_full(None, settings=on)
        cases[0] += 1
        if not has(lines, level, "lite-capture-agrees", text):
            failures.append("%s: exit %r; output %r" % (label, rc, [ln for ln in lines if "lite-capture" in ln]))
    os.remove(installed)


def doctor_row_cases(failures, cases):
    """The `memory` row of `plasma doctor`, run in the toy engine over its real script: a project without a memory beside one that has it is a WARN
    naming it, with the command of the detailed check, which runs from any folder; a FAIL names that command too.
    Red before: "the row is a WARN naming the project: ['none', "... AttributeError: module 'plasma.cli' has no attribute 'memory_row' ..."]" (the row was a
    command, whose exit code is a PASS or a FAIL only)."""
    projects, home = os.path.join(STACK, "config", "projects"), os.path.join(WORLD, "home")
    for f in os.listdir(projects):
        os.remove(os.path.join(projects, f))
    for name, keep in (("toy", [md.memory.LITE_PLUGIN]), ("bare", [])):
        write(os.path.join(projects, name + ".claude.json"), json.dumps({"project": name, "project_path": "~/" + name, "plugins_keep": keep}))
    integration("codex", False)

    def row(*only):
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\nfrom plasma import cli\nr = cli.memory_row(*sys.argv[1:])\nprint(r.level)\nprint(r.detail)"
                            % WORLD, *only], cwd=home, env=sandbox.bare_env(home, WORLD), capture_output=True, text=True, timeout=60)
        return (r.stdout.splitlines() or ["none", r.stderr[-400:]])[:2]

    def expect(label, ok, got):
        cases[0] += 1
        if not ok:
            failures.append("%s: %r" % (label, got))
    try:
        got = row()
        expect("the row is a WARN naming the project", got[0] == "WARN" and "no memory backend" in got[1] and ": bare -- " in got[1], got)
        script = os.path.join(WORLD, "scripts", "sync", "memory_doctor.py").replace("\\", "/")
        expect("the row's command names the script by its full path", script in got[1].replace("\\", "/") and "--verbose" in got[1], got)
        expect("doctor NAME of the project that has one is no WARN", row("toy")[0] == "PASS", row("toy"))
        # The only memory a Hindsight one whose client is not on this machine: the row still names the project without one, and says what it did
        # not look at. Red before: "beside a Hindsight project with no client here: ['SKIP', 'NOT RUN, NOT ARMED: the Hindsight client is not staged ...".
        os.makedirs(os.path.join(home, "toy"))
        write(os.path.join(projects, "toy.claude.json"), json.dumps({"project": "toy", "project_path": "~/toy", "plugins_keep": [],
              "memory": {"backend": "hindsight", "url": "http://127.0.0.1:1", "bank": "toy"}}))
        got = row()
        expect("beside a Hindsight project with no client here", got[0] == "WARN" and ": bare; " in got[1] and "NOT RUN, NOT ARMED" in got[1], got)
        expect("that Hindsight project alone is a SKIP (control)", row("toy")[0] == "SKIP", row("toy"))
        write(os.path.join(projects, "broken.claude.json"), "{")
        got = row()
        expect("a FAIL names the same command", got[0] == "FAIL" and script in got[1].replace("\\", "/"), got)
    finally:
        integration("codex", True)


class HealthServer:
    """A toy Hindsight on 127.0.0.1 that records every request it gets as (method, path). GET .../health is a 200; a path under /hang holds the
    answer back until stop() so a client's own timeout is what ends the call; any other method is refused (and still recorded)."""

    def __init__(self):
        seen, release = self.seen, self.release = [], threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            def reply(self, code):
                seen.append((self.command, self.path))
                if self.path.startswith("/hang"):
                    release.wait(5)
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                self.reply(200 if self.path.endswith("/health") else 404)

            do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = lambda self: self.reply(405)

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.release.set()
        self.httpd.shutdown()
        self.httpd.server_close()


def hindsight_cases(failures, cases):
    """The `memory` field naming hindsight, through main() with a toy project folder and a toy HOME the client is staged under (or not)."""
    lib, dist = md.lib, os.path.join(md.lib.HOME, ".hindsight", "coding-agents", "dist")
    real = (md.KNOWN, md.CODEX_HOME, md.HOME, md.lib.projects, os.environ["PATH"], getattr(md, "HEALTH_TIMEOUT_S", None))
    LITE = md.memory.LITE_PLUGIN

    def expect(label, ok, rc, lines):
        cases[0] += 1
        if not ok:
            failures.append("%s: exit %r; output %r" % (label, rc, [ln for ln in lines if "hindsight" in ln or "memory-" in ln or "hs" in ln]))

    def stage(on):
        if on:
            os.makedirs(dist, exist_ok=True)
            for n in ("claude-hook.js", "claude-stop-hook.js"):
                write(os.path.join(dist, n), "// toy client\n")
        else:
            shutil.rmtree(os.path.join(md.lib.HOME, ".hindsight"), ignore_errors=True)

    def rows(*scripts):
        """settings.local.json text with the client's rows for `scripts` (event, script, timeout), as plasma writes them."""
        doc = {"hooks": {}}
        for event, script, timeout in scripts:
            line = lib.hook_command("node", os.path.join(dist, script))
            doc["hooks"].setdefault(event, []).append({"hooks": [dict(type="command", timeout=timeout, **lib.hook_fields(line))]})
        return json.dumps(doc)

    BOTH = (("UserPromptSubmit", "claude-hook.js", 30), ("Stop", "claude-stop-hook.js", 60))

    def run(url, settings, here=True, plugins=(), staged=True, path=None, hook=False):
        root = sandbox.mkdtemp("memdoctor-hs-")
        md.CODEX_HOME = os.path.join(root, "codex")
        integration("codex", False)
        md.KNOWN, md.HOME = os.path.join(root, "known.json"), root
        proj = os.path.join(root, "hs")
        if here:
            os.makedirs(os.path.join(proj, ".claude"))
            if settings is not None:
                write(os.path.join(proj, ".claude", "settings.local.json"), settings)
        prof = {"project_path": proj, "memory": {"backend": "hindsight", "url": url, "bank": "b"}, "plugins_keep": list(plugins)}
        md.lib.projects = lambda skipped=None: {"hs": prof}
        md.known_map.clear()
        stage(staged)
        if path is not None:
            os.environ["PATH"] = path
        try:
            return _invoke(hook)
        finally:
            os.environ["PATH"] = real[4]

    try:
        cases[0] += 1
        got = (md.backends_of({"memory": {"backend": "hindsight"}}), md.backends_of({"memory": {"backend": "hindsight"}, "plugins_keep": [LITE]}),
               md.backends_of({"plugins_keep": [LITE]}), md.backends_of({}))
        if got != (["hindsight"], ["claude-mem-lite", "hindsight"], ["claude-mem-lite"], []):
            failures.append("backends_of: %r" % (got,))

        srv = HealthServer()
        try:
            rc, lines = run(srv.url, rows(*BOTH))
            expect("a project whose memory field names hindsight is a backend: both rows and the server are PASS lines, the row PASSes",
                   rc == 0 and has(lines, "PASS", "memory-one-backend", "1 project(s) examined, 1 with a backend") and has(lines, "PASS", "hindsight-hooks")
                   and has(lines, "PASS", "hindsight-server", srv.url) and not has(lines, "FAIL", ""), rc, lines)
            expect("one GET /health, nothing else: the doctor writes no memory", srv.seen == [("GET", "/health")], rc, [repr(srv.seen)])
            rc, lines = run(srv.url + "/", rows(*BOTH))
            expect("a url with a trailing slash asks /health once more, still a GET", srv.seen == [("GET", "/health")] * 2 and rc == 0, rc,
                   lines + [repr(srv.seen)])
            rc, lines = run(srv.url, rows(*BOTH), plugins=[LITE])
            expect("hindsight and claude-mem-lite both: memory-one-backend FAILs (zero or two)",
                   rc == 1 and has(lines, "FAIL", "memory-backend", "two memory backends") and has(lines, "FAIL", "memory-one-backend", "1 failing"),
                   rc, lines)
            rc, lines = run(srv.url, rows(BOTH[0]))
            expect("the Stop row missing: a FAIL naming claude-stop-hook.js", rc == 1 and has(lines, "FAIL", "hindsight-hooks", "claude-stop-hook.js"),
                   rc, lines)
            rc, lines = run(srv.url, None)
            expect("no settings.local.json: a FAIL naming both rows", rc == 1 and has(lines, "FAIL", "hindsight-hooks", "claude-hook.js")
                   and has(lines, "FAIL", "hindsight-hooks", "claude-stop-hook.js"), rc, lines)
            empty_bin = sandbox.mkdtemp("memdoctor-nobin-")
            rc, lines = run(srv.url, rows(*BOTH), path=empty_bin)
            expect("the rows in and no node on PATH: a FAIL naming node", rc == 1 and has(lines, "FAIL", "hindsight-node", "node"), rc, lines)
            n = len(srv.seen)
            rc, lines = run(srv.url, rows(*BOTH), staged=False)
            expect("no client staged: NOT RUN, NOT ARMED naming the install command, neither a PASS nor a FAIL",
                   rc == 0 and has(lines, "", "hindsight", "NOT RUN, NOT ARMED")
                   and has(lines, "", "hindsight", "npx @vectorize-io/hindsight-coding-agents install claude-code")
                   and not has(lines, "PASS", "hindsight") and not has(lines, "FAIL", ""), rc, lines)
            expect("no client staged: the server is not asked", len(srv.seen) == n, rc, [repr(srv.seen)])
            # The row `plasma doctor` shows is the LAST line, and only one that starts NOT RUN, NOT ARMED is a SKIP; a middle line is not enough.
            # Red on the code that ended with the counts line: "FAIL no client staged: the last line, the memory row, is NOT RUN, NOT ARMED,
            # not a PASS-looking count: exit 0; output ['memory-last-line: 0 unexpected failure(s), 0 warning(s), 0 known.']".
            expect("no client staged: the last line, the memory row, is NOT RUN, NOT ARMED, not a PASS-looking count",
                   bool(lines) and lines[-1].startswith("NOT RUN, NOT ARMED: "), rc, ["memory-last-line: " + (lines[-1] if lines else "")])
            rc, lines = run(srv.url, rows(*BOTH), plugins=[LITE], staged=False)
            expect("no client staged but claude-mem-lite looked at beside it: two backends FAIL, the last line is the count, not NOT ARMED",
                   rc == 1 and bool(lines) and not lines[-1].startswith("NOT RUN, NOT ARMED"), rc, ["memory-last-line: " + (lines[-1] if lines else "")])
            rc, lines = run(srv.url, rows(*BOTH))
            expect("the client staged again: the last line is the count", bool(lines) and not lines[-1].startswith("NOT RUN, NOT ARMED"), rc, ["memory-last-line: " + (lines[-1] if lines else "")])
            rc, lines = run(srv.url, None, here=False)
            expect("a project folder that is not on this machine keeps the not-here note, no FAIL",
                   rc == 0 and has(lines, "", "hs is not on this machine") and not has(lines, "FAIL", ""), rc, lines)
            md.HEALTH_TIMEOUT_S = 0.3
            rc, lines = run(srv.url + "/hang", rows(*BOTH))
            expect("a server that does not answer inside the budget: a FAIL naming the url",
                   rc == 1 and has(lines, "FAIL", "hindsight-server", srv.url + "/hang"), rc, lines)
            md.HEALTH_TIMEOUT_S = real[5]
            expect("the budget is the --hook one, 5 s", (real[5] or 5) <= 5, 0, [repr(real[5])])
            expect("every request the toy server saw over all the cases was a GET", {m for m, _ in srv.seen} == {"GET"}, 0, [repr(srv.seen)])
        finally:
            srv.stop()
        gone = HealthServer()
        url = gone.url
        gone.stop()
        rc, lines = run(url, rows(*BOTH))
        expect("server stopped: a FAIL naming the url (want FAIL with the server stopped, got PASS)",
               rc == 1 and has(lines, "FAIL", "hindsight-server", url), rc, lines)
    finally:
        stage(False)
        md.KNOWN, md.CODEX_HOME, md.HOME, md.lib.projects, os.environ["PATH"] = real[:5]
        if real[5] is None:
            md.__dict__.pop("HEALTH_TIMEOUT_S", None)
        else:
            md.HEALTH_TIMEOUT_S = real[5]
        integration("codex", True)


def main():
    failures = []

    for bad in ("{bad", "null", "[1]"):
        rc, lines = run(bad)
        text = " | ".join(lines)
        if (rc != 1 or "every registered hook is trusted" in text
                or not any(l.lstrip().startswith("FAIL") and "hooks.json unreadable" in l for l in lines)):
            failures.append("%r: exit %s, output %r" % (bad, rc, text))

    rc, lines = run(None)
    if rc != 0 or not any(l.lstrip().startswith("PASS") and "0 examined" in l for l in lines):
        failures.append("missing hooks.json: exit %s, output %r" % (rc, " | ".join(lines)))

    # With `codex_harness` false or absent Codex gets no hook from plasma, so a config with no hook trust
    # record is the normal state, not a finding: a PASS line that says 0 examined, not a WARN. Red before:
    # "no trust records: exit 0, output ['  WARN  codex-trust        no hook trust records in <config.toml>',
    # ...]". The control is the case below: a trust record whose manifest is there still PASSes.
    for label, value in (("codex_harness false", False), ("codex_harness absent", None), ("codex_harness \"yes\"", "yes")):
        harness(value)
        rc, lines = run_full(None)
        if rc != 0 or any("codex-trust" in l and l.lstrip().startswith("WARN") for l in lines) \
                or not any("codex-trust" in l and l.lstrip().startswith("PASS") and "0 examined" in l for l in lines):
            failures.append("no trust records, %s: exit %s, output %r" % (label, rc, [l for l in lines if "codex-trust" in l]))
    # With it true plasma registers Codex hooks again, and Codex runs one only once it is trusted, so no
    # trust record is a WARN again (exit 0: a warning does not fail). Red before the switch reached this
    # line: "no trust records, codex_harness true: exit 0, output ['  PASS  codex-trust        no hook trust
    # records in <config.toml> (0 examined)', ...]". Negative control: the WARN made unreachable (the
    # branch always a PASS) reproduces that failure.
    harness(True)
    rc, lines = run_full(None)
    if rc != 0 or not any("codex-trust" in l and l.lstrip().startswith("WARN") and "no hook trust records" in l for l in lines) \
            or any("codex-trust" in l and l.lstrip().startswith("PASS") for l in lines):
        failures.append("no trust records, codex_harness true: exit %s, output %r" % (rc, [l for l in lines if "codex-trust" in l]))

    rc, lines = run(json.dumps(HOOK), trusted=True)
    if rc != 0 or not any(l.lstrip().startswith("PASS") and "every registered hook is trusted (1 examined)"
                          in l for l in lines):
        failures.append("one trusted hook: exit %s, output %r" % (rc, " | ".join(lines)))

    # With `codex_harness` true a hook in the manifest with no trust record WARNs (control: it is not "never
    # warn"; set explicitly here, the case used to lean on the harness(True) left by the block above).
    harness(True)
    rc, lines = run(json.dumps(HOOK))
    want = ("1 hook(s) registered with no trust record, so they do not fire until the next "
            "Codex session approves them: SessionStart echo toy")
    if rc != 0 or not any(l.lstrip().startswith("WARN") and want in l for l in lines):
        failures.append("one untrusted hook: exit %s, output %r" % (rc, " | ".join(lines)))

    # With `codex_harness` false, absent or not a boolean plasma registers no Codex hook, so a hook in the
    # manifest with no trust record is another program's: a PASS line with both counts, not a WARN. Red before:
    # "untrusted hook, codex_harness false: exit 0, output ['  WARN  codex-untrusted   1 hook(s) registered with
    # no trust record, so they do not fire until the next Codex session approves them: SessionStart echo toy']".
    # Negative control: the new condition removed (the branch always a WARN) reproduces that failure. An
    # unreadable manifest still FAILs whatever the switch says (the bad-manifest cases below, run with each value).
    for label, value in (("codex_harness false", False), ("codex_harness absent", None), ("codex_harness \"yes\"", "yes")):
        harness(value)
        rc, lines = run(json.dumps(HOOK))
        if rc != 0 or any(l.lstrip().startswith("WARN") for l in lines) or not any(
                l.lstrip().startswith("PASS") and "1 hook(s) registered with no trust record" in l and "(1 examined)" in l
                for l in lines):
            failures.append("untrusted hook, %s: exit %s, output %r" % (label, rc, " | ".join(lines)))
        rc, lines = run("{bad")
        if rc != 1 or not any(l.lstrip().startswith("FAIL") and "hooks.json unreadable" in l for l in lines):
            failures.append("unreadable manifest, %s: exit %s, output %r" % (label, rc, " | ".join(lines)))
    harness(True)

    cases = [6]

    def both(label, fail_name, fail_text, **kw):
        """The same input twice. A normal run exits 1 with the FAIL line. --hook exits 0, never
        a traceback, and prints only the summary line and the FAIL/WARN lines."""
        cases[0] += 2
        rc, lines = run_full(**kw)
        if rc != 1 or not any(l.lstrip().startswith("FAIL") and fail_name in l and fail_text in l
                              for l in lines):
            failures.append("%s: exit %r, wanted exit 1 and FAIL %s %r; output %r"
                            % (label, rc, fail_name, fail_text, lines[-4:]))
        rc, lines = run_full(hook=True, **kw)
        if rc != 0 or not lines or not lines[0].startswith("memory_doctor:") \
                or any(not l.startswith(("memory_doctor:", "FAIL", "WARN")) for l in lines):
            failures.append("%s --hook: exit %r, output %r" % (label, rc, lines))

    mixed = {"hooks": {"SessionStart": [{"hooks": ["x", GOOD_HOOK]}]}}
    bad_shapes = {
        "hooks is a list": {"hooks": ["x"]},
        "event is a string": {"hooks": {"SessionStart": "x"}},
        "group is a string": {"hooks": {"SessionStart": ["x"]}},
        "group hooks is a string": {"hooks": {"SessionStart": [{"hooks": "x"}]}},
        "hook is a string": {"hooks": {"SessionStart": [{"hooks": ["x"]}]}},
        "one bad entry beside a good one": mixed,
    }
    for label, doc in bad_shapes.items():
        both("manifest, " + label, "codex-untrusted", "hooks.json unreadable",
             manifest=json.dumps(doc))

    # The trust key counts the ORIGINAL positions: the good hook sits at index 1 of its group.
    cases[0] += 1
    try:
        entries, malformed = md.lib.hook_entries(mixed)
        if [(e, g, h) for e, g, h, _ in entries] != [("SessionStart", 0, 1)] or malformed != 1:
            failures.append("hook_entries: %r, %r malformed" % (entries, malformed))
    except Exception as e:                                    # noqa: BLE001 - report it
        failures.append("hook_entries: %s: %s" % (type(e).__name__, e))

    for raw in ("[1]", '{"known": [1]}'):
        both("known-empty " + raw, "known-empty", "unreadable", manifest=None, known=raw)
    both("truncated settings.local.json", "settings-local", "unreadable", manifest=None,
         settings='{"env": {')

    # A store whose database exists with zero rows says "0 observations", and one with a row is the
    # control that says "1 observations" and PASSes. Seen failing on 29b885e, the
    # zero-row detail was a bare "0": "FAIL store with 0 rows: wanted FAIL lite-store-has-rows
    # '0 observations'; output ['  FAIL  lite-store-has-rows 0', 'FAIL  toy/lite-store-has-rows: 0']".
    # LITE_ROOT points at a toy directory, because the
    # real one is under the checkout's data/.
    import sqlite3
    real_root = md.memory.LITE_ROOT
    try:
        for rows, verdict in ((0, "FAIL"), (1, "PASS")):
            cases[0] += 1
            md.memory.LITE_ROOT = os.path.join(sandbox.mkdtemp("memdoctor-lite-"), "lite")
            store = os.path.join(md.memory.LITE_ROOT, "toy")
            os.makedirs(store)
            con = sqlite3.connect(os.path.join(store, "claude-mem-lite.db"))
            con.execute("create table observations (project text)")
            con.executemany("insert into observations values ('x')", [()] * rows)
            con.commit()
            con.close()
            toy = json.dumps({"env": {"CLAUDE_MEM_DIR": store},
                              "enabledPlugins": {md.memory.LITE_PLUGIN: True}})
            rc, lines = run_full(None, settings=toy)
            want = "%d observations" % rows
            if not any(l.lstrip().startswith(verdict) and "lite-store-has-rows" in l and want in l
                       for l in lines):
                failures.append("store with %d rows: wanted %s lite-store-has-rows %r; output %r"
                                % (rows, verdict, want, [l for l in lines if "lite-store" in l]))
    finally:
        md.memory.LITE_ROOT = real_root

    backend_cases(failures, cases)
    lite_installed_cases(failures, cases)
    doctor_row_cases(failures, cases)
    hindsight_cases(failures, cases)
    for msg in failures:
        print("FAIL", msg)
    print("%d failure(s) over %d cases" % (len(failures), cases[0]))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
