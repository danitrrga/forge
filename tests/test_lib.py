#!/usr/bin/env python3
"""forge/lib.py decides which project a session writes, so a wrong answer rewrites someone
else's config: until a fix every session start in forge or in a second project rewrote all 19 projects and
hot-reloaded a frozen project's sessions. This builds projects, a nested project, a linked worktree and
an unregistered repo in a temp dir and checks every answer, then the lock.

The None cases are the negative control: a resolver that always finds the nearest project
would hand the worktree and the unregistered repo to a real project. The worktree cases were
seen to fail by mutation: without `if linked: return None` resolve_project(app-wt/src) is
'wtsrc', and with context's may_write guard replaced by `if False:` an --apply from a worktree
scopes to every project: "context worktree --apply [] = (None, True), want (set(), False)"
(re-seen when hook_scope folded into context).

may_write() is checked against a temp HOME's settings.json naming no checkout, this one, one no
longer on disk, another, two, or holding bad JSON. Each refusal was seen to fail by mutation: without the installed-root comparison, "names another checkout (a copy) =
(True, ''), want (False, 'forge: ... is not the checkout this machine runs (...) -- nothing
written')" and "scope --apply from a copy = (None, True), want (set(), False)" (context's, re-seen
again); with bad JSON read as None,
"settings.json unparseable refuses = (True, False)"; without the two-checkouts refusal, "settings.json
two different checkouts refuses = (True, False)"; keeping a dead entry, "names a checkout no longer
on disk (forge relocated) = (False, ...)".

require_write() is may_write() as an exit 1, for the scripts that must not fall through to a
dry-run. Seen failing: before it existed, "AttributeError: module 'forge.lib' has no
attribute 'require_write'"; printing and returning as apply_allowed does, "require_write from a
copy = 'returned', want 'forge: ...'"; exiting always, "require_write from this checkout = '',
want 'returned'". The copy refusal gained "; apply from <installed>": before, "names another
checkout (a copy) = (False, '... -- nothing written'), want (False, '... -- nothing written; apply
from .../installed')".

A toy HOME only writes a toy world. Before that rule, "a toy HOME, one project outside = (True,
'')"; with the real-HOME exemption removed, "the real HOME with no forge entry, projects anywhere
(a fresh machine) = (False, 'forge: HOME is a sandbox ...')". The session-start case feeds cli the
real refusal from every step it runs: before the pattern it "showed ''"; without the deduplication it
showed the refusal four times, and since the app session runs two steps twice, as
"agent config: forge: cannot tell ... | system doc: forge: cannot tell ...".

Seen failing before their fixes (round 2): "context ('--project', 'app', '--project',
'dev') = ({'app'}, False), want the exit 'forge: --project given more than once'"; "projects() on an
unreadable directory = {}, want PermissionError"; "session start from the cwd .../dev/app gave its
steps CLAUDE_PROJECT_DIR [None, None, None, None]". With the flag-as-name guard deleted, "context
('--project', '--apply') exited with 'forge: unknown project: --apply (...)', want 'unknown project:
(none given) (...)'" -- the old substring check passed that mutation. Both scope messages were
re-seen by mutation on when hook_scope folded into context."""
import argparse
import contextlib
import inspect
import io
import json
import os
import re
import stat
import subprocess
import sys
import types


sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from forge import cli, lib  # noqa: E402
import sandbox  # noqa: E402
from sandbox import git  # noqa: E402
import privmode  # noqa: E402
WINDOWS = os.name == "nt"
NOT_RUN = []  # cases this system cannot arm, each with why; printed at the end, neither a pass nor a fail
EISDIR = "[Errno 13] Permission denied" if WINDOWS else "[Errno 21] Is a directory"  # what opening a directory raises


class Loose(int):
    """What a Windows file not private to the user reads as: Windows keeps no POSIX mode, only whether the ACL is the user's
    alone (tests/privmode.py), so it equals every mode but 0600."""
    def __eq__(self, other):
        return isinstance(other, int) and other != 0o600

    def __ne__(self, other):
        return not self == other

    __hash__ = int.__hash__

    def __repr__(self):
        return "loose"


def mode_of(p):
    """st_mode & 0o777 on POSIX; on Windows 0o600 for a private file, else Loose."""
    if WINDOWS:
        return 0o600 if privmode.is_private(p) else Loose(0o644)
    return os.stat(p).st_mode & 0o777


def set_mode(p, mode):
    """os.chmod on POSIX; on Windows 0600 is privmode.narrow and any other mode privmode.loosen."""
    if not WINDOWS:
        os.chmod(p, mode)
    elif mode == 0o600:
        privmode.narrow(p)
    else:
        privmode.loosen(p)


def can_link(case):
    """Whether this system makes symbolic links; when it refuses them, `case` is recorded NOT RUN."""
    if lib.sysutil.can_symlink():
        return True
    NOT_RUN.append("%s: this system refuses symbolic links (Windows without Developer Mode)" % case)
    return False
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # lib.ROOT is a toy by the time a late part runs
FIXTURES = os.path.join(REPO, "tests", "fixtures", "config")


def checker():
    """(want, failures): want(label, got, expected) records one case, and a failure when they differ."""
    failures, n = [], [0]

    def want(label, got, expected):
        n[0] += 1
        if got != expected:
            failures.append("%s = %r, want %r" % (label, got, expected))
    want.count = lambda: n[0]
    return want, failures


def raised(fn, *a, **k):
    """fn's result, or ('raised', the exception type's name, its text)."""
    try:
        return fn(*a, **k)
    except Exception as e:
        return ("raised", type(e).__name__, str(e))


def read_cases(tmp):
    """read_json, read_owned, Unreadable, dumps and short (design §2; S1 items 3, 4 and 8).

    read_json is the old lenient load(), warning line included: S2 swaps it in with the dry-run
    byte-identical. Seen failing on a mutated copy: with the warning's two leading
    spaces dropped, "read_json on bad JSON = ({}, '! could not read .../bad.json: Expecting property
    name ...'), want ({}, '  ! could not read .../bad.json: ...')". read_owned's `missing` is shared
    between calls, so it is handed back as a copy: returning it as is, "read_owned missing, after a
    caller mutated the last one = {'mutated': 1}, want {}". Unreadable subclassing Exception instead
    of ValueError, which may_write() catches: "read_owned of bad JSON = (False, ...), want (True,
    ...)". dumps is the comparison form and must be the write_atomic bytes; with indent=3, "dumps(sample)
    = '{\\n   \"b\": [...', want '{\\n  \"b\": [...'". short() reads lib.HOME when called, which the
    tests patch; with the real home baked in, "short(HOME/x) = '.../home/user', want '~/x'"."""
    want, failures = checker()
    d = os.path.join(tmp, "read")
    os.makedirs(d)
    bad, lst, missing = (os.path.join(d, n) for n in ("bad.json", "list.json", "missing.json"))
    with open(bad, "w") as f:
        f.write("{not json")
    with open(lst, "w") as f:
        f.write("[1]")
    parse_err = "Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"

    def quiet_read(*a, **k):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            got = raised(lib.read_json, *a, **k)
        return got, out.getvalue()
    want("read_json on bad JSON", quiet_read(bad), ({}, "  ! could not read %s: %s\n" % (bad, parse_err)))
    want("read_json on bad JSON, quiet", quiet_read(bad, quiet=True), ({}, ""))
    want("read_json on bad JSON with a default", quiet_read(bad, {"d": 1}, quiet=True), ({"d": 1}, ""))
    want("read_json missing", quiet_read(missing), ({}, ""))
    want("read_json missing with a default", quiet_read(missing, []), ([], ""))
    want("read_json of a list", quiet_read(lst), ([1], ""))

    got = lib.read_owned(missing)
    got["mutated"] = 1
    want("read_owned missing, after a caller mutated the last one", lib.read_owned(missing), {})
    want("read_owned missing=None", lib.read_owned(missing, missing=None), None)
    obj = os.path.join(d, "obj.json")
    with open(obj, "w") as f:
        f.write('{"k": [1]}')
    want("read_owned of an object", lib.read_owned(obj), {"k": [1]})
    for label, p, reason in (("bad JSON", bad, parse_err), ("a list", lst, "top level is list, not an object"),
                             ("a directory", d, "%s: %r" % (EISDIR, d))):
        try:
            got = lib.read_owned(p)
        except lib.Unreadable as e:
            got = (isinstance(e, ValueError), e.path, e.reason)
        want("read_owned of %s" % label, got, (True, p, reason))

    sample = {"b": [1, {"ü": "ñ"}], "a": None, "e": {}}
    # Checked once against the old write_atomic, extracted with ast from sync_agent_config.py at
    # 9bccdb7: b'{\n  "b": [\n    1,\n    {\n      "\xc3\xbc": "\xc3\xb1"\n    }\n  ],\n  "a": null,\n  "e": {}\n}'
    want("dumps(sample)", lib.dumps(sample), '{\n  "b": [\n    1,\n    {\n      "ü": "ñ"\n    }\n  ],\n  "a": null,\n  "e": {}\n}')
    want("short(HOME/x)", lib.short(os.path.join(lib.HOME, "x")), "~" + os.sep + "x")
    want("short(elsewhere)", lib.short("/elsewhere/x"), "/elsewhere/x")
    return failures, want.count()


def project_type_cases(tmp):
    """project_error: the one place that knows each project field's type (PROJECT_FIELDS). Red
    before it existed: "AttributeError: module 'forge.lib' has no attribute
    'project_error'". A present field must have its type, null included; a field the table does
    not name is not checked; a bool is not an int and an int is not a bool."""
    want, failures = checker()
    ok = {"project": "x", "project_path": "/p", "servers": ["a"], "skills_keep": ["*"], "plugins_keep": [],
          "env": {"K": "v"}, "permissions": {"allow": ["Bash(ls:*)"]}, "frozen": True,
          "writes_tracked_files": False, "enableAllProjectMcpServers": False,
          "mcpjson_approved": [], "mcpjson_disabled": ["s"], "hooks": {"E": []}, "command_guard": True, "_doc": 1, "some_unknown_key": 5}
    for label, prof, expected in (
            ("an empty project", {}, None),
            ("every field well typed, unknown fields ignored", ok, None),
            ("a JSON list", [1], "the project is not a JSON object"),
            ("null", None, "the project is not a JSON object"),
            ("servers null", {"servers": None}, "servers is not a list of strings"),
            ("servers [5]", {"servers": [5]}, "servers is not a list of strings"),
            ("skills_keep a string", {"skills_keep": "*"}, "skills_keep is not a list of strings"),
            ("project_path 5", {"project_path": 5}, "project_path is not a string"),
            ("frozen 1", {"frozen": 1}, "frozen is not a boolean"),
            ("env a list", {"env": []}, "env is not a JSON object of strings"),
            ("an env value 1", {"env": {"K": 1}}, "env is not a JSON object of strings"),
            ("permissions a list", {"permissions": []}, "permissions is not a JSON object"),
            ("hooks a list", {"hooks": []}, "hooks is not a JSON object"),
            ("hooks null", {"hooks": None}, "hooks is not a JSON object"),
            ("command_guard 1", {"command_guard": 1}, "command_guard is not a boolean"),
            ("command_guard null", {"command_guard": None}, "command_guard is not a boolean"),
            ("command_guard \"true\"", {"command_guard": "true"}, "command_guard is not a boolean"),
            # `ui` marks a project with a user interface (its pointer block then says where a visual choice goes). Red before:
            # "project_error(ui \"yes\") = None, want 'ui is not a boolean'" (and 1, null).
            # memory_lite_store, read by forge/memory.py, names another project's store. Red on 444f9ee:
            # "project_error(memory_lite_store 7) = None, want 'memory_lite_store is not a string'".
            ("memory_lite_store a name", {"memory_lite_store": "shared"}, None),
            ("memory_lite_store 7", {"memory_lite_store": 7}, "memory_lite_store is not a null or a string"),
            # null is the key absent to forge/memory.py (lite_store_name), so the project must not leave every sync for it.
            # Red with the plain str row: "project_error(memory_lite_store null) = 'memory_lite_store is not a string', want None".
            ("memory_lite_store null", {"memory_lite_store": None}, None),
            ("ui true", {"ui": True}, None),
            ("ui \"yes\"", {"ui": "yes"}, "ui is not a boolean"),
            ("ui 1", {"ui": 1}, "ui is not a boolean"),
            ("ui null", {"ui": None}, "ui is not a boolean"),
            # `verdict_command` is the command a ui project's pointer block names for a verdict page: a non-empty string.
            # Red before the field existed: "project_error(verdict_command 5) = None, want 'verdict_command is not a string'"
            # (and null, ["x"]); "project_error(verdict_command \"\") = None, want 'verdict_command is empty'" (and blank).
            ("verdict_command set", {"verdict_command": "pnpm verdict <dir>"}, None),
            ("verdict_command 5", {"verdict_command": 5}, "verdict_command is not a string"),
            ("verdict_command null", {"verdict_command": None}, "verdict_command is not a string"),
            ("verdict_command a list", {"verdict_command": ["x"]}, "verdict_command is not a string"),
            ("verdict_command empty", {"verdict_command": ""}, "verdict_command is empty"),
            ("verdict_command blank", {"verdict_command": "  "}, "verdict_command is empty"),
            # Round 10: a worktree_guard object whose "on" is not a boolean read as off, the doctor PASSed.
            # Red before: "project_error(worktree_guard.on "true") = None, want 'worktree_guard.on is not a
            # boolean'" (and 1, null); "project_error(worktree_guard true, no project) = None, want 'project
            # is missing, and worktree_guard is on (its command names the project)'" (7 of 274 failed).
            ("worktree_guard.on \"true\"", {"worktree_guard": {"on": "true"}}, "worktree_guard.on is not a boolean"),
            ("worktree_guard.on 1", {"worktree_guard": {"on": 1}}, "worktree_guard.on is not a boolean"),
            ("worktree_guard.on null", {"worktree_guard": {"on": None}}, "worktree_guard.on is not a boolean"),
            ("worktree_guard.on false", {"worktree_guard": {"on": False, "worktree_dirs": []}}, None),
            ("worktree_guard {} with a project", {"project": "x", "worktree_guard": {}}, None),
            # Round 10: no "project" and a guard on made sync write `--project None`.
            ("command_guard on, no project", {"command_guard": True}, "project is missing, and command_guard is on (its command names the project)"),
            ("worktree_guard true, no project", {"worktree_guard": True}, "project is missing, and worktree_guard is on (its command names the project)"),
            ("worktree_guard {}, no project", {"worktree_guard": {}}, "project is missing, and worktree_guard is on (its command names the project)"),
            ("worktree_guard on, project \"\"", {"project": "", "worktree_guard": True}, "project is missing, and worktree_guard is on (its command names the project)"),
            ("guards off, no project", {"command_guard": False, "worktree_guard": {"on": False}}, None),
            ("a guard on, project named", {"project": "x", "command_guard": True, "worktree_guard": True}, None),
            # 2.2 U5a: the framework's project fields. Red before they had a row: "project_error(framework \"true\") = None,
            # want 'framework is not a boolean'", the same for factory "auto" (want 'factory is not "off" or "trial"') and
            # checks "pnpm test" (want 'checks is not a list of strings'); a bool, "off", "trial" and lists pass.
            ("framework true", {"framework": True}, None),
            ("framework \"true\"", {"framework": "true"}, "framework is not a boolean"),
            ("framework 1", {"framework": 1}, "framework is not a boolean"),
            ("factory off", {"factory": "off"}, None),
            ("factory trial", {"factory": "trial"}, None),
            ("factory \"auto\"", {"factory": "auto"}, 'factory is not "off" or "trial"'),
            ("factory \"merge-branch\"", {"factory": "merge-branch"}, 'factory is not "off" or "trial"'),
            ("factory true", {"factory": True}, "factory is not a string"),
            ("factory_ui_bugs true", {"factory_ui_bugs": True}, None),
            ("factory_ui_bugs \"yes\"", {"factory_ui_bugs": "yes"}, "factory_ui_bugs is not a boolean"),
            ("checks a list", {"checks": ["pnpm test", "pnpm lint"]}, None),
            ("checks \"pnpm test\"", {"checks": "pnpm test"}, "checks is not a list of strings"),
            ("checks [5]", {"checks": [5]}, "checks is not a list of strings"),
            ("protected_paths a list", {"protected_paths": ["db/migrations/**"]}, None),
            ("protected_paths \"db/**\"", {"protected_paths": "db/**"}, "protected_paths is not a list of strings"),
            ("protected_paths [null]", {"protected_paths": [None]}, "protected_paths is not a list of strings")):
        want("project_error(%s)" % label, raised(lambda: lib.project_error(prof)), expected)
    # Control (2.2 U5a): the factory row is what rejects "auto". With the row taken out of PROJECT_FIELDS the same project
    # passes ("project_error(factory \"auto\", no factory row) = None"), so the check above is able to fail.
    saved_fields = dict(lib.PROJECT_FIELDS)
    lib.PROJECT_FIELDS.pop("factory", None)
    try:
        want("control: project_error(factory \"auto\") with no factory row", raised(lambda: lib.project_error({"factory": "auto"})), None)
    finally:
        lib.PROJECT_FIELDS.clear()
        lib.PROJECT_FIELDS.update(saved_fields)

    # projects() leaves out a project of the wrong shape and names it in `skipped`, as it does an
    # unreadable one, so every caller is protected and not only forge/sync.py. Red before:
    # "projects() beside a project_path 5 = ({'ok': {...}, 'pp5': {...}}, []), want
    # ({'ok': ...}, [('pp5.claude.json', 'project_path is not a string')])" and "resolve_project
    # beside a project_path 5 = ('raised', 'TypeError', 'expected str, bytes or os.PathLike
    # object, not int')".
    d = os.path.join(tmp, "typed-projects")
    os.makedirs(d)
    for n, text in (("ok", '{"project_path": "/x"}'), ("pp5", '{"project_path": 5}')):
        with open(os.path.join(d, n + ".claude.json"), "w") as f:
            f.write(text)
    real_projects, lib.PROJECTS = lib.PROJECTS, d
    skipped = []
    got = raised(lib.projects, skipped)
    want("projects() beside a project_path 5", (got, skipped),
         ({"ok": {"project_path": "/x"}}, [("pp5.claude.json", "project_path is not a string")]))
    want("resolve_project beside a project_path 5", raised(lib.resolve_project, "/x/sub"), "ok")
    lib.PROJECTS = real_projects
    return failures, want.count()


def production_load_cases(tmp):
    """project_error of a project with `production` loads hooks/consent_guard.py for its one definition of the field.
    A checkout where that file is missing or cannot be loaded gives one error naming it, which projects() reports as
    a skipped project, instead of a traceback out of every projects() caller; with the file there the validation is
    the guard's. Red before, against bd80cf7 (the load not caught): "project_error(production) without
    hooks/consent_guard.py = ('raised', 'FileNotFoundError', ...), want an error naming hooks/consent_guard.py", the
    same with 'SyntaxError' for a file that is not Python, and "projects() without hooks/consent_guard.py = ('raised',
    'FileNotFoundError', ...)"."""
    want, failures = checker()
    real_root, real_projects = lib.ROOT, lib.PROJECTS
    prod = {"production": {"branches": ["main"], "commands": []}}
    try:
        for i, (label, text) in enumerate((("without hooks/consent_guard.py", None),
                                           ("with a hooks/consent_guard.py that is not Python", "def production_error(:\n"),
                                           ("with a hooks/consent_guard.py without production_error", "X = 1\n"))):
            root = os.path.join(tmp, "prodload-%d" % i)
            os.makedirs(os.path.join(root, "hooks"))
            if text is not None:
                with open(os.path.join(root, "hooks", "consent_guard.py"), "w") as f:
                    f.write(text)
            lib.ROOT = root
            lib._production_error.cache_clear()
            got = raised(lib.project_error, prod)
            want("project_error(production) %s is one line naming hooks/consent_guard.py: %r" % (label, got),
                 isinstance(got, str) and "hooks/consent_guard.py" in got and "\n" not in got, True)
            if text is None:
                d = os.path.join(root, "projects")
                os.makedirs(d)
                with open(os.path.join(d, "p.claude.json"), "w") as f:
                    json.dump(dict(prod, project_path="/x"), f)
                lib.PROJECTS = d
                skipped = []
                got = raised(lib.projects, skipped)
                want("projects() %s skips the project with that error" % label,
                     (got, [n for n, why in skipped if "hooks/consent_guard.py" in why]), ({}, ["p.claude.json"]))
                lib.PROJECTS = real_projects
        # The real file: validation unchanged.
        lib.ROOT = REPO
        lib._production_error.cache_clear()
        want("project_error(a valid production) with the real hooks/consent_guard.py", raised(lib.project_error, prod), None)
        got = raised(lib.project_error, {"production": {"branches": "main"}})
        want("project_error(production.branches a string) is the guard's error",
             isinstance(got, str) and "branches" in got and "consent_guard" not in got, True)
    finally:
        lib.ROOT, lib.PROJECTS = real_root, real_projects
        lib._production_error.cache_clear()
    return failures, want.count()


RACER = """import os, sys, time
sys.path.insert(0, sys.argv[1])
from forge import lib
p, tag, go = sys.argv[2:5]
while not os.path.exists(go):
    time.sleep(0.001)
for i in range(200):
    lib.write_text(p, tag * 300000 + str(i), mode=0o600)
"""


def holds_cases(tmp):
    """holds(path, text): whether `path` already holds `text`, byte for byte. It is write_text's
    unchanged-content check and forge/mcp.py's for .codex/config.toml; the latter read with
    universal newlines and raised on a file that is not UTF-8. Red before it existed:
    "AttributeError: module 'forge.lib' has no attribute 'holds'". Read with universal newlines
    (newline="" removed), "CRLF against LF text = True, want False", and write_text's byte-exact
    cases, which now go through holds, stay red: "a CRLF target is rewritten to the LF text =
    b'a\\r\\nb', want b'a\\nb'", the lone-CR one and "CRLF text over the same CRLF bytes keeps the
    mtime"."""
    want, failures = checker()
    d = os.path.join(tmp, "holds")
    os.makedirs(os.path.join(d, "a-directory"))

    def put(name, data):
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    holds = lambda *a: raised(lib.holds, *a)
    want("identical bytes", holds(put("same", "a\nbü".encode()), "a\nbü"), True)
    want("CRLF against LF text", holds(put("crlf", b"a\r\nb"), "a\nb"), False)
    want("a missing file", holds(os.path.join(d, "missing"), "a"), False)
    want("a file that is not UTF-8", holds(put("latin", b"\xff"), "ÿ"), False)
    want("a directory", holds(os.path.join(d, "a-directory"), ""), False)
    return failures, want.count()


def write_cases(tmp):
    """write_text and write_json (S1 items 1 and 2): write_atomic_text verbatim, with the .bak made
    optional and four additions -- no temp file left by any exception, fsync, mode='keep', and a
    check() that can refuse the temp file before it is renamed into place.

    Each was seen failing on a mutated copy of lib.py, and the red is quoted by its
    case. Where a case needs the old behaviour for its control, the mutation restores it."""
    want, failures = checker()
    d = os.path.join(tmp, "write")
    os.makedirs(d)
    mask = os.umask(0o022)
    leftovers = lambda: sorted(n for n in os.listdir(d) if ".tmp" in n)

    def put(p, text, mode=None):
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        if mode is not None:
            set_mode(p, mode)

    def body(p):
        with open(p, encoding="utf-8") as f:
            return f.read()

    # Unchanged content is not rewritten. Red with the skip removed: "unchanged content keeps the
    # mtime = 1790751939745779867, want 1000000000000000000" (the rewrite's own mtime).
    p = os.path.join(d, "same.txt")
    lib.write_text(p, "a", mode=0o600)
    os.utime(p, ns=(10 ** 18, 10 ** 18))
    lib.write_text(p, "a", mode=0o600)
    want("unchanged content keeps the mtime", os.stat(p).st_mtime_ns, 10 ** 18)

    # A target that is not UTF-8 is replaced, not a crash: the unchanged-content check read it as
    # text and caught only OSError. Red before the fix: "a target that is not UTF-8 = (('raised',
    # 'UnicodeDecodeError', ...), ...), want (None, 'b')" -- verbatim from write_atomic_text.
    latin = os.path.join(d, "latin1.txt")
    with open(latin, "wb") as f:
        f.write(b"caf\xe9")
    got = raised(lib.write_text, latin, "b")
    want("a target that is not UTF-8", (got if got is None else got[:2], body(latin) if got is None else None), (None, "b"))

    # The unchanged-content check is byte-exact: read with universal newlines, a target holding
    # CRLF (or a lone CR) compared equal to the LF text and was never rewritten, so `path` did not
    # hold `text`. Red before the fix: "a CRLF target is rewritten to the LF text =
    # b'a\r\nb', want b'a\nb'" and "a lone-CR target is rewritten to the LF text = b'a\rb', want
    # b'a\nb'". The control, text that is itself CRLF over the same bytes, is skipped: it was red
    # too, the same defect's other face (read as 'a\nb', never equal, rewritten every run): "CRLF
    # text over the same CRLF bytes keeps the mtime = (b'a\r\nb', 1790762008140344091), want
    # (b'a\r\nb', 1000000000000000000)".
    raw = lambda p: open(p, "rb").read()
    for label, old in (("a CRLF target", b"a\r\nb"), ("a lone-CR target", b"a\rb")):
        crlf = os.path.join(d, "crlf.txt")
        with open(crlf, "wb") as f:
            f.write(old)
        lib.write_text(crlf, "a\nb")
        want("%s is rewritten to the LF text" % label, raw(crlf), b"a\nb")
    with open(crlf, "wb") as f:
        f.write(b"a\r\nb")
    os.utime(crlf, ns=(10 ** 18, 10 ** 18))
    lib.write_text(crlf, "a\r\nb")
    want("CRLF text over the same CRLF bytes keeps the mtime", (raw(crlf), os.stat(crlf).st_mtime_ns), (b"a\r\nb", 10 ** 18))
    if WINDOWS:
        NOT_RUN.append("unchanged content, another mode: Windows keeps no mode but 0600 (lib.mode_is)")
    else:
        lib.write_text(p, "a", mode=0o640)
        want("unchanged content, another mode: the mode is applied", mode_of(p), 0o640)

    # A secret over a loose file: the file and its once-ever .bak are 0600 (~/.claude.json.bak was
    # 644 once). Red with the .bak created at the umask default and never chmodded: "mode
    # 0600 over 0644: the .bak = 420, want 384". A loose .bak beside current content is tightened
    # too; red with that block skipped: "a loose .bak beside current content = 420, want 384".
    p = os.path.join(d, "secret.json")
    put(p, "old", 0o644)
    lib.write_text(p, "new", mode=0o600, backup=True)
    want("mode 0600 over 0644: the file", (body(p), mode_of(p)), ("new", 0o600))
    want("mode 0600 over 0644: the .bak", mode_of(p + ".bak"), 0o600)
    want("mode 0600 over 0644: the .bak holds the old text", body(p + ".bak"), "old")
    lib.write_text(p, "newer", mode=0o600, backup=True)
    want("the .bak is once-ever", body(p + ".bak"), "old")
    set_mode(p + ".bak", 0o644)
    lib.write_text(p, "newer", mode=0o600, backup=True)
    want("a loose .bak beside current content", mode_of(p + ".bak"), 0o600)
    # A .bak that is a link is someone else's file: never copied to or chmodded through. Red with
    # the islink test dropped: "a linked .bak's target = ('theirs', 384), want ('theirs', 420)".
    if can_link("a linked .bak's target"):
        other = os.path.join(d, "someone-elses")
        put(other, "theirs", 0o644)
        p = os.path.join(d, "linked-bak.json")
        put(p, "old", 0o644)
        os.symlink(other, p + ".bak")
        lib.write_text(p, "new", mode=0o600, backup=True)
        want("a linked .bak's target", (body(other), mode_of(other)), ("theirs", 0o644))

    # backup=False, the default, makes no .bak. Red with `backup` ignored (the old always-on copy):
    # "backup=False makes no .bak = True, want False".
    p = os.path.join(d, "nobak.txt")
    put(p, "old")
    lib.write_text(p, "new")
    want("backup=False makes no .bak", os.path.lexists(p + ".bak"), False)

    # A symlinked path: its target is written and the link kept. Red without the realpath: "a
    # symlinked path: link kept, target written = (False, 'old'), want (True, 'new')".
    if can_link("a symlinked path"):
        target = os.path.join(d, "real.txt")
        put(target, "old")
        p = os.path.join(d, "link.txt")
        os.symlink("real.txt", p)
        lib.write_text(p, "new")
        want("a symlinked path: link kept, target written", (os.path.islink(p), body(target)), (True, "new"))

    # A replace that fails once lands through the first retry name. Red with the retries removed:
    # "a replace failing once = (('raised', 'OSError', 'write_text: could not atomically replace
    # .../flaky.txt (...): None'), None), want (None, 'v')".
    p = os.path.join(d, "flaky.txt")
    calls, real_replace = [], os.replace

    def flaky(src, dst):
        calls.append(os.path.basename(src))
        if len(calls) == 1:
            raise OSError(18, "Invalid cross-device link")
        return real_replace(src, dst)
    os.replace = flaky
    try:
        got = raised(lib.write_text, p, "v")
    finally:
        os.replace = real_replace
    pid = os.getpid()
    want("a replace failing once", (got, body(p) if os.path.exists(p) else None), (None, "v"))
    want("a replace failing once: the names tried", calls, ["flaky.txt.tmp.%d" % pid, "flaky.txt.tmp0.%d" % pid])
    want("a replace failing once: temp files left", leftovers(), [])

    # A write that raises leaves no temp file and the old text: a lone surrogate cannot be encoded.
    # Red with the cleanup loop emptied (the old code had none around the first write): "a raising
    # write: temp files left = [..., 'raising.txt.tmp.<pid>'], want []".
    p = os.path.join(d, "raising.txt")
    put(p, "old")
    got = raised(lib.write_text, p, "bad \udc80")
    want("a raising write", (got[:2], body(p)), (("raised", "UnicodeEncodeError"), "old"))
    want("a raising write: temp files left", leftovers(), [])

    # check(tmp) sees the temp file before the rename and refuses it by raising. Red with check
    # ignored: "check() raising leaves the target unchanged = (None, 'new'), want (('raised',
    # 'ValueError', 'refused'), 'old')".
    p = os.path.join(d, "checked.txt")
    put(p, "old")
    seen = []

    def refuse(t):
        seen.append((body(t), mode_of(t)))
        raise ValueError("refused")
    got = raised(lib.write_text, p, "new", mode=0o600, check=refuse)
    want("check() raising leaves the target unchanged", (got, body(p)), (("raised", "ValueError", "refused"), "old"))
    want("check() saw the temp file's text and mode", seen, [("new", 0o600)])
    want("check() raising: temp files left", leftovers(), [])
    lib.write_text(p, "new", check=lambda t: None)
    want("check() passing", body(p), "new")

    # mode='keep' is rotate_secret's rule: the target's own mode, 0600 when there is none. Red
    # with 'keep' read as None: "mode='keep' preserves 0600 = 420, want 384".
    p = os.path.join(d, "kept.txt")
    put(p, "old", 0o600)
    lib.write_text(p, "new", mode="keep")
    want("mode='keep' preserves 0600", mode_of(p), 0o600)
    put(p, "old", 0o640)
    lib.write_text(p, "new", mode="keep", backup=True)
    want("mode='keep' preserves 0640, .bak too", (mode_of(p), mode_of(p + ".bak")), (0o640, 0o640))
    lib.write_text(os.path.join(d, "kept-new.txt"), "x", mode="keep")
    want("mode='keep' on a new file", mode_of(os.path.join(d, "kept-new.txt")), 0o600)

    # fsync=True syncs the file before the rename and its directory after. Red with the directory
    # sync dropped: "fsync=True syncs = ['file'], want ['file', 'dir']".
    synced, real_fsync = [], os.fsync

    def spy(fd):
        synced.append("dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
        return real_fsync(fd)
    os.fsync = spy
    try:
        lib.write_text(os.path.join(d, "synced.txt"), "x", fsync=True)
        # Windows: the file alone. Red there before lib skipped the directory: "PermissionError: [Errno 13] Permission denied:
        # '...\\write'" from os.open of the directory.
        want("fsync=True syncs", synced, ["file"] if WINDOWS else ["file", "dir"])
        del synced[:]
        lib.write_text(os.path.join(d, "unsynced.txt"), "x")
        want("fsync=False syncs", synced, [])
    finally:
        os.fsync = real_fsync

    # write_json's bytes are the old write_atomic's (checked once against it, as in read_cases).
    # Red with indent=3: "write_json bytes = b'{\n   \"b\": ...', want b'{\n  \"b\": ...'".
    sample = {"b": [1, {"ü": "ñ"}], "a": None, "e": {}}
    old = b'{\n  "b": [\n    1,\n    {\n      "\xc3\xbc": "\xc3\xb1"\n    }\n  ],\n  "a": null,\n  "e": {}\n}'
    p = os.path.join(d, "doc.json")
    lib.write_json(p, sample)
    with open(p, "rb") as f:
        want("write_json bytes", f.read(), old)
    lib.write_json(p, sample, newline=True, ensure_ascii=True)
    with open(p, "rb") as f:
        want("write_json newline, ensure_ascii", f.read(), old.replace(b"\xc3\xbc", b"\\u00fc").replace(b"\xc3\xb1", b"\\u00f1") + b"\n")

    # Two processes writing one path 200 times each, as two SessionStart runs racing did: each
    # write lands whole, and neither leaves a temp file. Red with one fixed ".tmp" name (the
    # old code), in 5 runs of 5: "two writers: exit codes = ([0, 1], [[], ["FileNotFoundError:
    # [Errno 2] No such file or directory: '.../raced.txt.tmp'"]]), want ([0, 0], [[], []])". The
    # payload is large and both wait for `go`, so the loops overlap: two fresh interpreters would
    # otherwise finish 200 small writes one after the other, and the red would never fire.
    p, go = os.path.join(d, "raced.txt"), os.path.join(d, "go")
    here = os.path.dirname(os.path.dirname(os.path.abspath(lib.__file__)))
    racers = [subprocess.Popen([sys.executable, "-c", RACER, here, p, tag, go], stderr=subprocess.PIPE, text=True)
              for tag in "AB"]
    open(go, "w").close()
    errs = [r.communicate()[1] for r in racers]
    want("two writers: exit codes", ([r.returncode for r in racers], [e.strip().splitlines()[-1:] for e in errs]),
         ([0, 0], [[], []]))
    last = body(p)
    want("two writers: the file holds one whole write",
         (len(last) > 300000 and last[0] in "AB" and last[:300000] == last[0] * 300000 and last[300000:].isdigit()), True)
    want("two writers: temp files left", leftovers(), [])
    os.umask(mask)
    return failures, want.count()


def git_cases(tmp):
    """in_git_repo, git_ignores, git_tracks and gitignore_has (S1 item 5), sync_agent_config's
    copies moved. git runs with no user or system config: a global core.excludesFile would decide
    what check-ignore says. Seen failing on a mutated copy, each red quoted by its case."""
    want, failures = checker()
    saved = {k: os.environ.get(k) for k in sandbox.GIT_ENV}
    os.environ.update(sandbox.GIT_ENV)
    repo, plain = os.path.join(tmp, "gitrepo"), os.path.join(tmp, "plain", "sub")
    os.makedirs(os.path.join(repo, "tracked"))
    os.makedirs(os.path.join(repo, "other"))
    os.makedirs(plain)
    git(repo, "init", "-q")
    with open(os.path.join(repo, ".gitignore"), "w") as f:
        f.write("*.log\n.codex/\n.agents\n")
    open(os.path.join(repo, "tracked", "a.txt"), "w").close()
    open(os.path.join(repo, "other", "b.txt"), "w").close()
    git(repo, "add", ".gitignore", "tracked/a.txt")
    git(repo, "commit", "-q", "-m", "x")
    want("the temp dir is under no repository (else the plain cases prove nothing)", lib.git_dir(plain)[0], None)

    # The walk, not a git fork per project. Red with the answer inverted: "in_git_repo(repo/other) = False, want True".
    want("in_git_repo(repo/other)", lib.in_git_repo(os.path.join(repo, "other")), True)
    want("in_git_repo(plain)", lib.in_git_repo(plain), False)
    # Red with the return code ignored: "git_ignores(repo, x.txt) = True, want False".
    want("git_ignores(repo, x.log)", lib.git_ignores(repo, "x.log"), True)
    want("git_ignores(repo, x.txt)", lib.git_ignores(repo, "x.txt"), False)
    want("git_ignores(plain, x.log)", lib.git_ignores(plain, "x.log"), False)
    # git_tracks fails closed: where git cannot answer, the directory is treated as tracked and
    # nothing is touched. Red with a failed git read as "nothing tracked": "git_tracks(plain, sub)
    # = False, want True".
    want("git_tracks(repo, tracked)", lib.git_tracks(repo, "tracked"), True)
    want("git_tracks(repo, other)", lib.git_tracks(repo, "other"), False)
    want("git_tracks(plain, sub)", lib.git_tracks(plain, "sub"), True)
    want("git_tracks(a missing dir, x)", lib.git_tracks(os.path.join(tmp, "missing"), "x"), True)
    # A git hook exports GIT_DIR and GIT_WORK_TREE, and git then ignores -C: both questions must still be asked of the
    # project's repository (lib.git_env, as _git_out does). Red on 444f9ee, the decoy (which ignores and tracks nothing)
    # answered: "git_ignores(repo, x.log) under a decoy's GIT_DIR = False, want True" and "git_tracks(repo, tracked)
    # under a decoy's GIT_DIR = False, want True".
    decoy = os.path.join(tmp, "decoy")
    os.makedirs(decoy)
    git(decoy, "init", "-q")
    os.environ["GIT_DIR"], os.environ["GIT_WORK_TREE"] = os.path.join(decoy, ".git"), decoy
    try:
        want("git_ignores(repo, x.log) under a decoy's GIT_DIR", lib.git_ignores(repo, "x.log"), True)
        want("git_tracks(repo, tracked) under a decoy's GIT_DIR", lib.git_tracks(repo, "tracked"), True)
    finally:
        del os.environ["GIT_DIR"], os.environ["GIT_WORK_TREE"]

    # gitignore_has reads the line itself; `.agents` counts for `.agents/`. Red with the
    # slash-less form dropped: "gitignore_has(repo, .agents/) = False, want True".
    want("gitignore_has(repo, .codex/)", lib.gitignore_has(repo, ".codex/"), True)
    want("gitignore_has(repo, .agents/)", lib.gitignore_has(repo, ".agents/"), True)
    want("gitignore_has(repo, .other/)", lib.gitignore_has(repo, ".other/"), False)
    want("gitignore_has(no .gitignore)", lib.gitignore_has(plain, ".codex/"), False)
    # A .gitignore that is a symlink proves nothing: git does not read one. Red with the islink
    # test dropped: "gitignore_has(a symlinked .gitignore) = True, want False".
    if can_link("gitignore_has(a symlinked .gitignore)"):
        linked = os.path.join(tmp, "linked-gi")
        os.makedirs(linked)
        os.symlink(os.path.join(repo, ".gitignore"), os.path.join(linked, ".gitignore"))
        want("gitignore_has(a symlinked .gitignore)", lib.gitignore_has(linked, ".codex/"), False)
    # One that cannot be read raises Unreadable, so whether the entry is ignored is unknown and the
    # caller writes nothing. Red with only OSError caught: "gitignore_has(a .gitignore not UTF-8) =
    # ('raised', 'UnicodeDecodeError', ...), want ('Unreadable', .../.gitignore)".
    for label, make in (("a .gitignore that is a directory", lambda gi: os.makedirs(gi)),
                        ("a .gitignore not UTF-8", lambda gi: open(gi, "wb").write(b"\xff\n"))):
        where = os.path.join(tmp, label.replace(" ", "-"))
        os.makedirs(where)
        make(os.path.join(where, ".gitignore"))
        got = raised(lib.gitignore_has, where, ".codex/")
        try:
            lib.gitignore_has(where, ".codex/")
        except lib.Unreadable as e:
            got = ("Unreadable", e.path)
        except Exception:
            pass
        want("gitignore_has(%s)" % label, got, ("Unreadable", os.path.join(where, ".gitignore")))
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    return failures, want.count()


def symlink_cases(tmp):
    """replace_symlink (S1 item 6): a link repointed through a temp link and a rename is never
    absent, where the unlink-then-symlink pairs (relink_skills, the codex skill mirror)
    lose it when symlink() fails after the unlink -- and relink goes on past that since 781b620.

    The control is in the test: the old pair, run under the same failing symlink(), must lose the
    link, or the case proves nothing. Seen failing on a mutated copy, replace_symlink
    written as that pair: "replace_symlink with symlink() failing: the link = None, want 'new'"."""
    want, failures = checker()
    if not can_link("replace_symlink, every case"):
        return failures, want.count()
    d = os.path.join(tmp, "links")
    os.makedirs(d)
    link = os.path.join(d, "skill")
    target = lambda: os.readlink(link) if os.path.islink(link) else None
    leftovers = lambda: sorted(n for n in os.listdir(d) if ".tmp" in n)

    os.symlink("old", link)
    lib.replace_symlink("new", link)
    want("replace_symlink repoints", (target(), leftovers()), ("new", []))
    lib.replace_symlink("fresh", os.path.join(d, "absent"))
    want("replace_symlink creates", os.readlink(os.path.join(d, "absent")), "fresh")
    open("%s.tmp.%d" % (link, os.getpid()), "w").close()  # a leftover at the temp name
    # Red with the leftover not removed first: "replace_symlink over a leftover temp = (('raised',
    # 'FileExistsError', "[Errno 17] File exists: 'newer' -> '.../skill.tmp.<pid>'"), 'new', [...])".
    got = raised(lib.replace_symlink, "newer", link)
    want("replace_symlink over a leftover temp", (got, target(), leftovers()), (None, "newer", []))

    def old_pair(tgt, lnk):
        os.unlink(lnk)
        os.symlink(tgt, lnk)
    real_symlink = os.symlink

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    for label, fn in (("the unlink-then-symlink control", old_pair), ("replace_symlink", lib.replace_symlink)):
        if os.path.lexists(link):
            os.unlink(link)
        real_symlink("new", link)
        os.symlink = full
        try:
            got = raised(fn, "other", link)
        finally:
            os.symlink = real_symlink
        if fn is old_pair:
            want("%s loses the link (else this case proves nothing)" % label, target(), None)
        else:
            want("%s with symlink() failing" % label, got[:2], ("raised", "OSError"))
            want("%s with symlink() failing: the link" % label, target(), "new")
            want("%s with symlink() failing: temp links left" % label, leftovers(), [])

    # Red with no cleanup after a refused rename: "replace_symlink over a real directory =
    # (('raised', 'IsADirectoryError'), True, ['real-dir.tmp.<pid>']), want (..., True, [])".
    real_dir = os.path.join(d, "real-dir")
    os.makedirs(os.path.join(real_dir, "kept"))
    got = raised(lib.replace_symlink, "x", real_dir)
    want("replace_symlink over a real directory", (got[:2], os.path.isdir(os.path.join(real_dir, "kept")), leftovers()),
         (("raised", "PermissionError" if WINDOWS else "IsADirectoryError"), True, []))
    return failures, want.count()


def record_cases(tmp):
    """lib.record and the helpers that call it: each real change on disk is one line in the file
    FORGE_WRITE_LOG names, a change not made is none, and a log that cannot be written never fails
    the write. cli.written turns one step's lines into its session-start note.

    Seen failing on a mutated copy: with replace_symlink's and symlink's record calls
    gone, "symlink = (None, []), want (None, ['link D/l'])"; with record's `except OSError` gone,
    "write_text with a log that cannot be opened = (('raised', 'IsADirectoryError', ...), 'd'),
    want (None, 'd')" -- the write made, and the run failed anyway."""
    want, failures = checker()
    d = os.path.join(tmp, "record")
    os.makedirs(d)
    log = os.path.join(tmp, "record.log")
    saved = os.environ.get("FORGE_WRITE_LOG")

    def logged(fn, *a, **k):
        """(what fn returned or raised, the log's lines it added)."""
        open(log, "w").close()
        got = raised(fn, *a, **k)
        with open(log, encoding="utf-8") as f:
            return got, [slashed(l.replace(d, "D")) for l in f.read().splitlines()]
    # The log spells a path the system's way; the cases spell it with "/" (a no-op on POSIX).
    slashed = lambda l: l if os.sep == "/" else l.replace(os.sep, "/")
    os.environ["FORGE_WRITE_LOG"] = log
    try:
        p = os.path.join(d, "f.txt")
        want("write_text, a new file", logged(lib.write_text, p, "a", mode=0o600), (None, ["wrote D/f.txt"]))
        want("write_text, the same text", logged(lib.write_text, p, "a", mode=0o600), (None, []))
        set_mode(p, 0o644)
        want("write_text, the same text with a loose mode", logged(lib.write_text, p, "a", mode=0o600),
             (None, ["wrote D/f.txt"]))
        want("write_text with a backup", logged(lib.write_text, p, "b", mode=0o600, backup=True),
             (None, ["wrote D/f.txt.bak", slashed("wrote " + os.path.join(lib.STATE, "owned.json")), "wrote D/f.txt"]))
        # the new .bak is claimed in forge's ownership record (forge/owned.py claim_backup), hence the middle line
        set_mode(p + ".bak", 0o644)
        want("write_text, the same text beside a loose .bak", logged(lib.write_text, p, "b", mode=0o600, backup=True),
             (None, ["chmod D/f.txt.bak"]))

        def refuse(tmp_path):
            raise ValueError("refused")
        got, lines = logged(lib.write_text, p, "c", check=refuse)
        want("write_text refused by check()", (got[:2], lines), (("raised", "ValueError"), []))
        link = os.path.join(d, "l")
        if can_link("record: symlink, replace_symlink, unlink"):
            want("symlink", logged(lib.symlink, "x", link), (None, ["link D/l"]))
            want("replace_symlink", logged(lib.replace_symlink, "y", link), (None, ["link D/l"]))
            want("unlink", logged(lib.unlink, link), (None, ["unlink D/l"]))
        want("chmod", logged(lib.chmod, p, 0o600), (None, ["chmod D/f.txt"]))
        want("makedirs, a new directory", logged(lib.makedirs, os.path.join(d, "a", "b")), (None, ["mkdir D/a/b"]))
        want("makedirs, one already there", logged(lib.makedirs, os.path.join(d, "a", "b")), (None, []))
        # The change is made before its line: a log nobody can append to must not fail it.
        os.environ["FORGE_WRITE_LOG"] = d
        want("write_text with a log that cannot be opened", (raised(lib.write_text, p, "d"), open(p).read()), (None, "d"))
        os.environ["FORGE_WRITE_LOG"] = log
        # A file name that is not UTF-8 reaches Python surrogate-escaped. The write is made, so its
        # line must not raise either; it is backslash-escaped, keeping the log UTF-8 for cli's
        # strict read. Red before the fix: "write_text to a file name that is not
        # UTF-8 = (('raised', 'UnicodeEncodeError', "'utf-8' codec can't encode character '\\udce9'
        # in position 39: surrogates not allowed"), []), want (None, ['wrote D/caf\\\\udce9.txt'])" -- the file
        # written, and the call raised anyway.
        if sys.platform == "darwin":  # APFS refuses the name itself: "[Errno 92] Illegal byte sequence", so no write to log
            NOT_RUN.append("write_text to a file name that is not UTF-8: macOS's file system refuses such a name")
        else:
            want("write_text to a file name that is not UTF-8", logged(lib.write_text, os.path.join(d, "caf\udce9.txt"), "x"),
                 (None, [slashed("wrote D/caf\\udce9.txt")]))
        os.environ.pop("FORGE_WRITE_LOG")
        want("write_text with no log", logged(lib.write_text, p, "e"), (None, []))
    finally:
        if saved is None:
            os.environ.pop("FORGE_WRITE_LOG", None)
        else:
            os.environ["FORGE_WRITE_LOG"] = saved

    h = lib.HOME
    lines = [("wrote", h + "/.claude.json"), ("wrote", "/p/a"), ("chmod", h + "/.claude.json"), ("wrote", "/p/a"),
             ("wrote", "/p/b"), ("wrote", "/p/c"), ("link", "/p/l"), ("wrote", cli.CACHE + "a-stamp")]
    want("cli.written: per kind in the order seen, each path once, forge's cache left out",
         cli.written(lines), "wrote 4 file(s): ~/.claude.json, /p/a, /p/b +1 more; chmod 1: ~/.claude.json; linked 1: /p/l")
    want("cli.written, only the cache", cli.written([("wrote", cli.CACHE + "x")]), "")

    # cli.CHANGED keeps the warnings, failures and refusals, and no longer the lines that only say
    # something was written: the write log names those.
    for line, shown in (
            ("  ~ other-app            copy:AGENT-SYSTEM.md, SKIP-agents-md(non-forge content):AGENTS.md", True),
            ("relink_skills: 86 skills | 0 linked, 0 pruned | BLOCKED(real dir in mirror): ~/.claude/skills/x", True),
            # The native-memory unlink that printed this is deleted; its line is no longer one of ours. Seen failing on master
            # (2bbcdb2): "FAIL cli.CHANGED shows 'relink_skills: memory unlink failed: ...' = True, want False".
            ("relink_skills: memory unlink failed: [Errno 13] Permission denied", False),
            ("   ! any failure at all", True),
            ("  ! app                  ERROR: boom -- skipped, other projects unaffected", True),
            # sync_system_doc's only ERROR line starts with '!'; an ERROR anywhere else in a step's
            # output (a third-party installer, say) is not one of ours. Red while CHANGED had a bare
            # '| ERROR' alternative (round 5): "FAIL cli.CHANGED shows 'some ERROR in text' = True,
            # want False".
            ("  ! app ERROR: boom -- skipped, other projects unaffected", True),
            ("some ERROR in text", False),
            ("forge: /x is a linked worktree -- nothing written; apply from the main checkout", True),
            ("   ~/.claude.json -> wrote", False),
            ("relink_skills: 86 skills | 86 linked, 0 pruned", False),
            ("  ~ app                  copy:AGENT-SYSTEM.md, create:CLAUDE.md", False),
            ("   wrote 2 changed: a.md, b.md", False),
            ("chmod 600 ~/.claude.json (it carries resolved secrets)", False),
            ("   ~/.codex/hooks.json -> repaired PostToolUse hooks/read-injection-scanner.js [Read]", False)):
        want("cli.CHANGED shows %r" % line, bool(cli.CHANGED.search(line)), shown)
    return failures, want.count()


def cli_test_cases(tmp):
    """cmd_test (forge test) in-process, lib.ROOT pointed at toy dirs. A failed `git ls-files` (not a
    repository, or no git on PATH) and a list with no tests are each a FAIL and exit 1. Seen failing
    on b6222aa, where each printed "SUMMARY: 0 passed, 0 warnings, 0 failures" and
    returned 0: "forge test outside a git repository = (True, 0, False, False), want (True, 1, True,
    True)", "forge test in a repo with no tests = (0, False), want (1, True)", the same for "a repo
    with only a benchmarks/ test", and "forge test with no git on PATH = ('raised',
    'FileNotFoundError'), want (1, True)". The control, a repo with one passing tracked test, is
    (0, PASS) before and after."""
    want, failures = checker()
    root, real_path = lib.ROOT, os.environ.get("PATH", "")

    def forge_test():
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = cli.cmd_test(None)
        return rc, out.getvalue()

    def toy(name, tests):
        d = os.path.join(tmp, "cmdtest", name)
        os.makedirs(d)
        if tests is not None:
            git(d, "init", "-q")
            for rel in tests:
                rel, code = rel if isinstance(rel, tuple) else (rel, 0)
                os.makedirs(os.path.dirname(os.path.join(d, rel)) or d, exist_ok=True)
                with open(os.path.join(d, rel), "w") as f:
                    f.write("import sys\nprint('NOT RUN: no registry')\nsys.exit(%d)\n" % code)
                git(d, "add", rel)
        return d

    try:
        lib.ROOT = toy("nogit", None)
        # Only a toy that is really outside every repository proves the case.
        outside = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=lib.ROOT, capture_output=True).returncode != 0
        rc, out = forge_test()
        want("forge test outside a git repository", (outside, rc, "not a git repository" in out,
                                                     "SUMMARY: 0 passed, 0 warnings, 1 failures" in out), (True, 1, True, True))
        for name, tests in (("empty", []), ("bench-only", ["benchmarks/test_x.py"])):
            lib.ROOT = toy(name, tests)
            rc, out = forge_test()
            want("forge test in a repo with %s" % ("no tests" if not tests else "only a benchmarks/ test"),
                 (rc, "no tests found" in out), (1, True))
        lib.ROOT = toy("ok", ["test_ok.py"])
        rc, out = forge_test()
        want("control: forge test with one passing tracked test", (rc, "PASS" in out and "test_ok.py" in out,
                                                                  "SUMMARY: 1 passed, 0 warnings, 0 failures" in out),
             (0, True, True))
        # A test that could not run exits 77 (repo-kit/kit.py NOT_RUN): a WARN that says so and why, never a PASS.
        lib.ROOT = toy("notrun", ["test_ok.py", ("test_off.py", 77)])
        rc, out = forge_test()
        want("forge test with a test that exits 77 (NOT RUN)",
             (rc, "WARN  test_off.py" in out and "NOT RUN, NOT ARMED: no registry" in out,
              "SUMMARY: 1 passed, 1 warnings, 0 failures" in out), (0, True, True))
        # Only a file whose basename starts with test_ and ends .py is a test. Red on c40e9bd (pathspec
        # '*test_*.py'): "forge test with a tracked helper that merely contains test_ = (1, True, False), want
        # (0, False, True)": contest_helper.py (exit 3) ran and printed "FAIL  contest_helper.py".
        lib.ROOT = toy("helper", ["test_ok.py", ("contest_helper.py", 3), ("sub/latest_x.py", 3), ("test_notes.txt", 3)])
        rc, out = forge_test()
        want("forge test with a tracked helper that merely contains test_", (rc, "contest_helper" in out or "latest_x" in out
             or "test_notes" in out, "SUMMARY: 1 passed, 0 warnings, 0 failures" in out), (0, False, True))
        lib.ROOT = toy("subdir", ["sub/test_deep.py"])
        rc, out = forge_test()
        want("control: a test in a subdirectory is found", (rc, "PASS  test_deep.py" in out), (0, True))
        # A name with a space is one test. Red on c40e9bd (r.stdout.split()): "forge test with a file name
        # containing a space = (1, False, False), want (0, True, True)": FAIL file.py and FAIL test_my.
        lib.ROOT = toy("space", ["test_my file.py"])
        rc, out = forge_test()
        want("forge test with a file name containing a space", (rc, "PASS  test_my file.py" in out,
                                                                "SUMMARY: 1 passed, 0 warnings, 0 failures" in out), (0, True, True))
        lib.ROOT = toy("failing", ["test_ok.py", ("test_bad.py", 1)])
        rc, out = forge_test()
        want("control: forge test with a test that exits 1", (rc, "FAIL  test_bad.py" in out,
                                                              "SUMMARY: 1 passed, 0 warnings, 1 failures" in out), (1, True, True))
        # An on-demand suite (hooks/test_guard_mutants.py: 326 mutants on every core, minutes of full CPU) is
        # not run by default and says so: a SKIP line naming how to run it, never a PASS, and not in the
        # summary's counts (non-negotiable 7). Its toy exits 1, so a run of it would be a FAIL.
        lib.ROOT = toy("ondemand", ["test_ok.py", ("hooks/test_guard_mutants.py", 1)])
        rc, out = forge_test()
        want("forge test skips the on-demand mutant suite and says it was not run",
             (rc, "SKIP  test_guard_mutants.py" in out and "NOT RUN" in out and "forge test --mutants" in out,
              "FAIL" in out, "PASS  test_guard_mutants.py" in out,
              "SUMMARY: 1 passed, 0 warnings, 0 failures" in out), (0, True, False, False, True))
        # fwx's suite (plugins/fwx/tests) is a group of its own, `forge test fwx` (forge/testgroup.py, tested in
        # tests/test_test_group.py), with its own exit codes (77, --expect-not-run) and minutes of work: `forge test` with no
        # group does not run it and says so in one SKIP line, never a PASS and not in the summary's counts. Its toys exit 1,
        # so a run of them would be a FAIL. Red on master: the line named `python3 plugins/fwx/bin/fwx test`, which is gone.
        lib.ROOT = toy("fwx-owned", ["test_ok.py", ("plugins/fwx/tests/test_a.py", 1), ("plugins/fwx/tests/test_b.py", 1)])
        rc, out = forge_test()
        want("forge test leaves plugins/fwx to `forge test fwx` and says so",
             (rc, "SKIP  plugins/fwx" in out and "2 tracked test_*.py file(s)" in out and "run `forge test fwx`" in out
              and "bin/fwx" not in out, "FAIL" in out,
              "PASS  test_a.py" in out, "SUMMARY: 1 passed, 0 warnings, 0 failures" in out), (0, True, False, False, True))
        lib.ROOT = toy("fwx-none", ["test_ok.py"])
        rc, out = forge_test()
        want("control: no plugins/fwx tests, no fwx line", (rc, "plugins/fwx" in out), (0, False))
        # --mutants runs only the on-demand suites: test_bad.py (exit 1) is not run, the mutant toy is.
        lib.ROOT = toy("ondemand-only", [("test_bad.py", 1), ("hooks/test_guard_mutants.py", 0)])
        with contextlib.redirect_stdout(io.StringIO()) as o:
            rc = cli.cmd_test(argparse.Namespace(mutants=True))
        out = o.getvalue()
        want("forge test --mutants runs only the on-demand suites",
             (rc, "PASS  test_guard_mutants.py" in out, "test_bad.py" in out,
              "SUMMARY: 1 passed, 0 warnings, 0 failures" in out), (0, True, False, True))
        # A child of forge test runs at the lowest CPU priority and, where ionice exists, in the idle I/O
        # class, so a dictation tool on the same machine keeps its cores (measured: voxtype's voice
        # detector 0.3 s -> 50+ s while forge test ran). Under a parent already at nice 19 this proves nothing.
        # `>= 19`: a parent already niced makes `nice -n 19` add past 19, and macOS caps at 20 where Linux caps at 19.
        lib.ROOT = toy("prio", ["test_nice.py", "test_ionice.py"])
        for name, code in (("test_nice.py", "import os, sys\nsys.exit(0 if os.getpriority(os.PRIO_PROCESS, 0) >= 19 else 1)\n"),
                           ("test_ionice.py", "import os, shutil, subprocess, sys\n"
                            "w = shutil.which('ionice')\n"
                            "sys.exit(0 if not w or 'idle' in subprocess.run([w, '-p', str(os.getpid())], "
                            "capture_output=True, text=True).stdout else 1)\n")):
            with open(os.path.join(lib.ROOT, name), "w") as f:
                f.write(code)
        if WINDOWS:
            NOT_RUN.append("a child of forge test runs at nice 19: the runner lowers no priority on Windows (testgroup.low_argv)")
        else:
            rc, out = forge_test()
            want("a child of forge test runs at nice 19 and in the idle I/O class",
                 (rc, "PASS  test_nice.py" in out, "PASS  test_ionice.py" in out), (0, True, True))
        # preexec_fn runs Python between fork and exec, which Python's docs say can deadlock the child when other threads exist: with
        # --jobs N the children are started from pool threads, so no child of forge test gets one, with or without --jobs.
        lib.ROOT = toy("nopreexec", ["test_p%d.py" % i for i in range(4)])
        started, real_popen = [], subprocess.Popen

        def spy(*a, **k):  # every process starts through Popen, subprocess.run's own and the runner's (forge/testgroup.py) alike
            started.append(k.get("preexec_fn"))
            return real_popen(*a, **k)

        subprocess.Popen = spy
        try:
            for jobs in (None, ["2"]):
                del started[:]
                with contextlib.redirect_stdout(io.StringIO()) as o:
                    rc = cli.cmd_test(argparse.Namespace(mutants=False, jobs=jobs))
                want("forge test, jobs %s: the 4 files and the file list ran, none with a preexec_fn" % jobs,
                     (rc, len(started), [c for c in started if c is not None], o.getvalue().count("PASS  test_p")), (0, 6, [], 4))  # 6 runs: the file list, testgroup.private_tmp's probe, the 4 files
        finally:
            subprocess.Popen = real_popen
        os.environ["PATH"] = os.path.join(tmp, "cmdtest", "no-bin")
        got = raised(forge_test)
        want("forge test with no git on PATH", (got[0], "git" in got[1]) if isinstance(got[0], int) else got[:2], (1, True))
    finally:
        os.environ["PATH"] = real_path
        lib.ROOT = root
    return failures, want.count()


def settings_cases(tmp):
    """lib.settings(), lib.on() and INTEGRATIONS (docs/portable-design.md sections 4 and 5, T2): the
    one data file the engine reads, and the switch every integration is gated by. Red on the code
    before them: "AttributeError: module 'forge.lib' has no attribute 'SETTINGS'" and, with that one
    constant added, "AttributeError: module 'forge.lib' has no attribute 'settings'", which is every
    case here (a missing file must exit with the `!` line, on("codex") on a file holding false must be False).

    A missing file is an exit 1 with the `!` line, never an empty dict: an engine that read {} would
    switch every integration off and write a stranger's settings from nothing. config/forge.json
    (the fixture's, all on) and examples/forge.json (a stranger's) are loaded as the real files: the stranger's has
    every integration off and no personal data.

    Each case was seen failing on a mutated copy of lib.py: a missing file returning {},
    "settings with no file = {}, want ('exit', '! config/forge.json missing -- run bin/forge init')";
    bool() for `is True`, "on('hindsight') on the string 'false' = True, want False"; the unknown-name check
    dropped, "on('codeX'), a name that is no integration = False, want True"; the deepcopy dropped,
    "settings after a caller mutated the last one = True, want False"; lru_cache(maxsize=0), "a file
    rewritten after it was read (cached) = False, want True"; the object check dropped, "settings on a
    list = False, want True"; and on examples/forge.json with codex true, "examples/forge.json
    integrations, all off = {'codex': True, ...}, want {'codex': False, ...}".

    The values of the machine's file are not asserted here:
    the tasks that wire it in compare the generated output, which is the proof they were copied right."""
    want, failures = checker()
    d = os.path.join(tmp, "settings")
    os.makedirs(d)
    real = lib.SETTINGS
    missing_line = "! config/forge.json missing -- run bin/forge init"

    def put(name, text):
        p = os.path.join(d, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def exits(fn, *a):
        try:
            return fn(*a)
        except SystemExit as e:
            return ("exit", e.code)

    try:
        lib.settings.cache_clear()
        lib.SETTINGS = os.path.join(d, "absent.json")
        want("settings with no file", exits(lib.settings), ("exit", missing_line))
        want("on('codex') with no file", exits(lib.on, "codex"), ("exit", missing_line))

        lib.SETTINGS = put("off.json", '{"integrations": {"codex": false, "gsd": true, "hindsight": "false"}}')
        want("on('codex') on a file holding false", lib.on("codex"), False)
        # D5: `gsd` is no longer an integration, so even a file that still holds the key true cannot make it one, and a
        # caller that names it fails loudly. Red on 987388c: "on('gsd') on a file still holding the leftover key true is
        # a ValueError = False, want True" (lib.on returned the file's True), and "lib.gsd_patched is gone = True, want False".
        want("on('gsd') on a file still holding the leftover key true is a ValueError",
             str(raised(lib.on, "gsd")).startswith("('raised', 'ValueError'"), True)
        want("lib.gsd_patched is gone", hasattr(lib, "gsd_patched"), False)
        want("on('hindsight') on the string 'false'", lib.on("hindsight"), False)
        want("on('codeX'), a name that is no integration", str(raised(lib.on, "codeX")).startswith("('raised', 'ValueError'"), True)

        got = lib.settings()
        got["x"] = 1
        want("settings after a caller mutated the last one", "x" in lib.settings(), False)

        # A key of an integration forge no longer has (a machine's file written while Jev or caveman
        # existed) is ignored, not an error: the table is only ever read by name, and a name outside
        # INTEGRATIONS is a ValueError only for a caller that asks. Red on the commit before each removal:
        # "on('jev') on a file that still carries the removed key = False, want True" (jev was an
        # integration then). Caveman, with "caveman" put back in INTEGRATIONS: "on('caveman') on a file
        # that still carries the removed key = False, want True" (no raise: it was an integration again).
        # With lib.on raising on any key of the table outside INTEGRATIONS (an engine that does not
        # tolerate a machine's old key): "ValueError: unknown integration key in the table", a crash at
        # the on('codex') of the next line before any want() runs.
        # MemPalace was retired the same way (never switched on; its file keeps `"mempalace": false`). Red on 70059b8, with
        # "mempalace" in the loop below and in the file above: "on('mempalace') on a file that still carries the removed key = False,
        # want True" (it was an integration, so lib.on answered the file's false instead of raising).
        lib.SETTINGS = put("legacy.json", '{"integrations": {"codex": true, "jev": false, "caveman": true, "mempalace": false, "agent_browser": true}}')
        want("on('codex') on a file that still carries removed integrations' keys", lib.on("codex"), True)
        want("on('hindsight') with its key absent beside them", lib.on("hindsight"), False)
        # agent_browser went with the UI walk it served (nothing asks for the tool any more): a machine's forge.json may keep the key. Red on
        # master, with agent_browser still in INTEGRATIONS: "on('agent_browser') on a file that still carries the removed key = True, want ..."
        for gone in ("jev", "caveman", "mempalace", "agent_browser"):
            want("on(%r) on a file that still carries the removed key" % gone,
                 str(raised(lib.on, gone)).startswith("('raised', 'ValueError'"), True)

        lib.SETTINGS = put("later.json", '{"integrations": {"codex": true}}')
        want("a path read first time", lib.on("codex"), True)
        put("later.json", '{"integrations": {"codex": false}}')
        want("a file rewritten after it was read (cached)", lib.on("codex"), True)
        lib.settings.cache_clear()
        want("the same file after cache_clear", lib.on("codex"), False)

        lib.SETTINGS = put("nokeys.json", "{}")
        want("a file with no integrations key", [lib.on(n) for n in lib.INTEGRATIONS], [False] * len(lib.INTEGRATIONS))

        # Heal 04, E3: the Linux-only integrations are off off Linux whatever the shared file says, and switched_on() is the
        # file's word (doctor's integrations row tells the two apart). Red at 2bce86c: "AttributeError: module 'forge.lib'
        # has no attribute 'LINUX_ONLY_INTEGRATIONS'", and with it and switched_on (= on) added, "off Linux, on() of each Linux-only
        # integration switched on = [True, True], want [False, False]".
        from forge import sysutil
        lib.SETTINGS = put("all-on.json", json.dumps({"integrations": {n: True for n in lib.INTEGRATIONS}}))
        saved = sysutil.LINUX
        try:
            only = list(lib.LINUX_ONLY_INTEGRATIONS)
            want("the Linux-only integrations", sorted(only), ["consent", "hindsight"])
            sysutil.LINUX = False
            want("off Linux, on() of each Linux-only integration switched on", [lib.on(n) for n in only], [False] * len(only))
            want("off Linux, switched_on() of each is the file's true", [lib.switched_on(n) for n in only], [True] * len(only))
            want("off Linux, on() of the others (control)", [lib.on(n) for n in lib.INTEGRATIONS if n not in only],
                 [True] * (len(lib.INTEGRATIONS) - len(only)))
            sysutil.LINUX = True
            want("on Linux, on() of each Linux-only integration switched on (control)", [lib.on(n) for n in only], [True] * len(only))
        finally:
            sysutil.LINUX = saved

        for label, text in (("bad JSON", "{not json"), ("a list", "[1]")):
            lib.SETTINGS = put(label.replace(" ", "-") + ".json", text)
            got = exits(lib.settings)
            want("settings on %s" % label, isinstance(got, tuple) and str(got[1]).startswith("! config/forge.json unreadable"), True)
    finally:
        lib.SETTINGS = real
        lib.settings.cache_clear()

    want("INTEGRATIONS", lib.INTEGRATIONS, ("codex", "agy", "hindsight", "consent"))
    ours = json.load(open(os.path.join(FIXTURES, "forge.json")))
    want("tests/fixtures/config/forge.json integrations, all on",
         ours["integrations"], {"codex": True, "hindsight": True})  # consent is absent from the fixture: off
    theirs = json.load(open(os.path.join(REPO, "examples", "forge.json")))
    want("examples/forge.json integrations, all off", theirs["integrations"], {n: False for n in lib.INTEGRATIONS})
    for key, empty in (("user_settings", {}), ("user_hooks", []), ("instruction_files_skip", []),
                       ("doctor_extra", [])):
        want("examples/forge.json %s" % key, theirs.get(key), empty)
    want("examples/forge.json has no session_wait", "session_wait" in theirs, False)
    # 2.2 U5a: the framework section is the seed of the model table and nothing of anyone's machine. Red before:
    # "examples/forge.json framework = None, want a table".
    fw = theirs.get("framework")
    want("examples/forge.json has a framework section", isinstance(fw, dict), True)
    fw = fw if isinstance(fw, dict) else {}
    seed = {r: {z: "sonnet" for z in ("small", "normal", "big")} for r in (
        "orchestrator", "researcher", "demo", "pre-mortem", "planner", "post-mortem", "executor",
        "reviewer", "review-verifier", "security-reviewer", "skill-proposer", "runner")}
    seed["planner"] = {z: "opus" for z in seed["planner"]}
    seed["runner"] = {z: "haiku" for z in seed["runner"]}
    want("examples/forge.json framework.models is the seed of the model table", fw.get("models"), seed)
    want("examples/forge.json framework.plugin_source is a documentation value",
         fw.get("plugin_source"), {"source": "git", "url": "https://example.org/fwx.git"})
    want("examples/forge.json framework.linear.labels is empty", fw.get("linear"), {"labels": {}})
    want("examples/forge.json framework: limits off, rounds 3, unattended critique rounds 2, paths empty",
         (fw.get("limits"), fw.get("rounds"), fw.get("critique_rounds_unattended"), fw.get("paths")),
         ({"on": False, "per_project": {}, "ram_min_free_gb": 0}, 3, 2, {}))
    # The factory's thresholds and the weekly improvement's switches went with fwx's keys for them, which nothing read.
    want("examples/forge.json framework has no factory or weekly table", (fw.get("factory"), fw.get("weekly")), (None, None))
    # The UI walk (fwx PRs #350, #351) is deleted and with it what only it read: the agent_browser integration, the app_run project field,
    # the walk's config table and roles. No engine, plugin or doc file (not a test, not the benchmarks) names one of them any more. Red on
    # master: "no engine file still names a deleted UI-walk leftover: want [], got ['README.md: agent_browser', 'forge/cli.py: agent_browser', ...]".
    gone_words = re.compile(r"agent_browser|agent-browser|\bapp_run\b|APP_RUN_KEYS|\bUI walk\b|ui-walker|ui-verifier|RETIRED_ROLES|_drop_retired|walk selftest|demo-state\.json")
    named = []
    for top in ("README.md", "bin", "forge", "scripts", "hooks", "examples", os.path.join("plugins", "fwx")):
        start = os.path.join(REPO, top)
        for dirpath, dirnames, files in (os.walk(start) if os.path.isdir(start) else [(os.path.dirname(start), [], [top])]):
            dirnames[:] = [d for d in dirnames if d not in ("tests", "__pycache__", ".git", "docs")]
            for f in files:
                if f.startswith("test_") or f.endswith((".pyc", ".svg", ".excalidraw")):
                    continue
                path = os.path.join(dirpath, f)
                try:
                    text = open(path, encoding="utf-8").read()
                except (OSError, UnicodeDecodeError):
                    continue
                named += ["%s: %s" % (os.path.relpath(path, REPO), m) for m in sorted(set(gone_words.findall(text)))]
    want("no engine file still names a deleted UI-walk leftover", named, [])
    want("CONTROL: the leftover pattern catches each word", [bool(gone_words.search(w)) for w in (
        "integrations.agent_browser", "agent-browser open", "prof.get(\"app_run\")", "the UI walk starts", "RETIRED_ROLES", "_drop_retired(cfg)")], [True] * 6)
    want("examples/forge.json skill_keep tables are empty",
         {k: v for k, v in theirs.get("skill_keep", {}).items()
          if not k.startswith("_") and any(v.values() if isinstance(v, dict) else v)}, {})
    return failures, want.count()


def may_write_real_home_cases(tmp):
    """Toy-HOME may_write() branches for real_home permission handling (forge/lib.py:1021)
    and nested-checkout containment (forge/lib.py:1033).

    Seen failing by mutation on forge/lib.py:
    - Replacing `if os.access(real_home, os.X_OK):` with `if False:`:
      "FAIL may_write traversable real_home with 0000 .claude = (True, ''), want (False, True)"
      (1 failure(s) over 318 cases).
    - Replacing `if os.access(real_home, os.X_OK):` with `if True:`:
      "FAIL may_write untraversable 0000 real_home allows separate toy world = (False, 'forge: HOME is a sandbox (.../h6-real-home/toy-home) and cannot tell which checkout .../h6-real-home/fake-real-home runs: permission denied -- nothing written'), want (True, '')"
      (1 failure(s) over 318 cases).
    - Replacing `if common in (world_dir, real_installed):` with `if common == world_dir:`:
      "FAIL may_write nested copy inside real_installed = (True, ''), want (False, True)"
      (1 failure(s) over 318 cases)."""
    want, failures = checker()
    base = os.path.join(tmp, "h6-real-home")
    toy_home = os.path.join(base, "toy-home")
    toy_forge = os.path.join(base, "toy-world", "forge")
    empty_projects = os.path.join(base, "empty-projects")
    os.makedirs(toy_home)
    os.makedirs(toy_forge)
    os.makedirs(empty_projects)

    real_root, real_home, real_projects, saved_user_lookup = lib.ROOT, lib.HOME, lib.PROJECTS, lib.sysutil.real_home
    saved_env = {var: os.environ.get(var) for var in lib.WRITE_ENV}
    toy_env = sandbox.bare_env(toy_home, base)
    try:
        lib.HOME = toy_home
        lib.PROJECTS = empty_projects
        for var in lib.WRITE_ENV:
            if var in toy_env:
                os.environ[var] = toy_env[var]
            else:
                os.environ.pop(var, None)

        # Traversable real_home (0700) with unreadable .claude (0000) fails closed with
        # "permission denied"; untraversable real_home itself (0000, as host /root under
        # `unshare -rn`) treats real_installed as None and allows a separate toy world.
        if WINDOWS:
            NOT_RUN.append("may_write with a mode-000 real home or .claude: chmod cannot take a Windows directory's rights")
        elif os.geteuid() != 0:  # root (CAP_DAC_OVERRIDE) bypasses mode-000 directories
            fake_real_home = os.path.join(base, "fake-real-home")
            claude_dir = os.path.join(fake_real_home, ".claude")
            os.makedirs(claude_dir)
            with open(os.path.join(claude_dir, "settings.json"), "w") as f:
                f.write("{}")
            os.chmod(fake_real_home, 0o700)
            lib.ROOT = toy_forge
            lib.sysutil.real_home = lambda: fake_real_home
            try:
                os.chmod(claude_dir, 0o000)
                ok, msg = lib.may_write()
                got = (ok, True) if (not ok and "permission denied" in msg and fake_real_home in msg) else (ok, msg)
                want("may_write traversable real_home with 0000 .claude", got, (False, True))

                os.chmod(claude_dir, 0o700)
                os.chmod(fake_real_home, 0o000)
                want("may_write untraversable 0000 real_home allows separate toy world",
                     lib.may_write(), (True, ""))
            finally:
                os.chmod(fake_real_home, 0o700)
                os.chmod(claude_dir, 0o700)

        # A copy nested inside real_installed has world_dir strictly under real_installed, so
        # commonpath((real_installed, world_dir)) == real_installed != world_dir; may_write()
        # must refuse and name real_installed.
        real_home_nested = os.path.join(base, "real-home-nested")
        real_installed = os.path.realpath(os.path.join(base, "real", "forge"))
        nested_copy = os.path.join(real_installed, "sub", "copy")
        os.makedirs(os.path.join(real_installed, "bin"))
        open(os.path.join(real_installed, "bin", "forge"), "w").close()
        os.makedirs(nested_copy)
        sandbox.installed_settings(real_home_nested, real_installed)
        lib.sysutil.real_home = lambda: real_home_nested
        lib.ROOT = nested_copy
        ok, msg = lib.may_write()
        got = (ok, True) if (not ok and real_installed in msg) else (ok, msg)
        want("may_write nested copy inside real_installed", got, (False, True))

        # Positive control: a disjoint toy world beside the same real_home_nested is allowed.
        lib.ROOT = toy_forge
        if WINDOWS:  # a toy HOME must lie in its world there while the profile refusal stands
            lib.HOME = os.path.join(os.path.dirname(toy_forge), "home")
            os.makedirs(lib.HOME, exist_ok=True)
            env = sandbox.bare_env(lib.HOME, base)
            for var in lib.WRITE_ENV:
                if var in env:
                    os.environ[var] = env[var]
        want("control: may_write disjoint toy world beside real_installed", lib.may_write(), (True, ""))
    finally:
        lib.ROOT, lib.HOME, lib.PROJECTS, lib.sysutil.real_home = real_root, real_home, real_projects, saved_user_lookup
        for var, val in saved_env.items():
            if val is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = val
    return failures, want.count()


def may_write_world_cases(tmp):
    """may_write's world checks compare paths through sysutil (council fix, phase 10 part 4).

    - The real installed checkout named in another case than the world: on Windows and macOS (case-blind file systems) it is the
      same folder, so a copy nested in it, or a world holding it, is refused. Red before, with os.path.commonpath compared as
      strings: the case's own message.
    - A toy HOME whose world holds the real home (the real checkout under a toy USERPROFILE, or the world being the real home) is
      refused even when the real home names no checkout. Red before: "(True, '')".
    - Windows, while its profile refusal stands: a HOME outside the world is refused. Red before: "(True, '')"."""
    want, failures = checker()
    base = os.path.realpath(os.path.join(tmp, "world-cases"))
    os.makedirs(base)
    saved = (lib.ROOT, lib.HOME, lib.PROJECTS, lib.installed_root, lib.sysutil.real_home)
    saved_env = {var: os.environ.get(var) for var in lib.WRITE_ENV}
    empty = os.path.join(base, "empty-projects")
    os.makedirs(empty)
    try:
        for var in lib.WRITE_ENV:
            os.environ.pop(var, None)
        lib.PROJECTS = empty
        real_home = os.path.join(base, "real-home")
        os.makedirs(real_home)
        lib.sysutil.real_home = lambda: real_home
        if WINDOWS or sys.platform == "darwin":
            installed = os.path.join(base, "Real", "Forge")
            copy = os.path.join(installed, "sub", "copy")
            os.makedirs(copy)
            toy_home = os.path.join(installed, "sub", "home")
            os.makedirs(toy_home)
            for spelled in (installed.upper(), installed.lower()):
                lib.installed_root = lambda home=None, s=spelled: None if home is None else s
                lib.ROOT, lib.HOME = copy, toy_home
                ok, msg = lib.may_write()
                want("may_write a copy nested in the installed checkout spelled %s" % ("upper" if spelled.isupper() else "lower"),
                     (ok, "holds the checkout this machine runs" in msg), (False, True))
                # A copy beside it: its world (base/Real) holds the installed checkout.
                lib.ROOT = os.path.join(base, "Real", "copy")
                lib.HOME = os.path.join(base, "Real", "home")
                os.makedirs(lib.ROOT, exist_ok=True)
                os.makedirs(lib.HOME, exist_ok=True)
                ok, msg = lib.may_write()
                want("may_write a world holding the installed checkout spelled %s" % ("upper" if spelled.isupper() else "lower"),
                     (ok, "holds the checkout this machine runs" in msg), (False, True))
        lib.installed_root = lambda home=None: None
        # The world (the folder holding the checkout) holds the real home: refused, no installed checkout needed.
        lib.ROOT = os.path.join(base, "forge")
        lib.HOME = os.path.join(base, "toy-home")
        os.makedirs(lib.HOME)
        ok, msg = lib.may_write()
        want("may_write a world that holds the real home", (ok, real_home in msg), (False, True))
        # Control: the same world without the real home in it writes.
        lib.sysutil.real_home = lambda: os.path.join(tmp, "elsewhere-home")
        want("control: may_write a world beside the real home", lib.may_write(), (True, ""))
        # forge new's same rule for the folder it makes: the world itself is not inside the world. Red before: None for it.
        from forge import new
        world = os.path.dirname(lib.ROOT)
        want("new.world_error of the world itself", new.world_error(world) is not None, True)
        want("new.world_error of the world spelled in another case", new.world_error(world.swapcase()) is not None, True)
        want("control: new.world_error of a folder in the world", new.world_error(os.path.join(world, "projects", "x")), None)
        if WINDOWS:
            outside = os.path.join(tmp, "outside-home")
            os.makedirs(outside, exist_ok=True)
            lib.HOME = outside
            ok, msg = lib.may_write()
            want("may_write a toy HOME outside its world (Windows)", (ok, "outside" in msg), (False, True))
        else:
            NOT_RUN.append("may_write a toy HOME outside its world: the rule holds on Windows only (its profile refusal)")
    finally:
        lib.ROOT, lib.HOME, lib.PROJECTS, lib.installed_root, lib.sysutil.real_home = saved
        for var, val in saved_env.items():
            if val is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = val
    return failures, want.count()


def main():
    # The world's forge.json is the toy all-on fixture, never this checkout's config/forge.json: a
    # stranger's engine copy has none. Red there before (M1, in the data history: docs/archive/audits/portable-measure.md):
    # "FileNotFoundError: .../config/forge.json" from settings_cases' read of it.
    lib.SETTINGS = os.path.join(FIXTURES, "forge.json")
    lib.settings.cache_clear()
    tmp = sandbox.mkdtemp("lib-test-")
    dev, prof_dir = os.path.join(tmp, "dev"), os.path.join(tmp, "projects")
    os.makedirs(prof_dir)
    for name, rel in (("dev", ""), ("app", "app"), ("vault", "app/vault")):
        os.makedirs(os.path.join(dev, rel, "src"), exist_ok=True)
        with open(os.path.join(prof_dir, name + ".claude.json"), "w") as f:
            json.dump({"project_path": os.path.join(dev, rel).rstrip(os.sep)}, f)
    git(os.path.join(dev, "app"), "init", "-q")
    git(os.path.join(dev, "app"), "commit", "-q", "--allow-empty", "-m", "x")
    git(os.path.join(dev, "app"), "worktree", "add", "-q", os.path.join(dev, "app-wt"))
    # A project whose directory is inside the linked worktree, below its root: only the
    # worktree check refuses it -- the nested-repo check sees the worktree root above the project.
    os.makedirs(os.path.join(dev, "app-wt", "src"))
    with open(os.path.join(prof_dir, "wtsrc.claude.json"), "w") as f:
        json.dump({"project_path": os.path.join(dev, "app-wt", "src")}, f)
    os.makedirs(os.path.join(dev, "newrepo", "sub"))
    git(os.path.join(dev, "newrepo"), "init", "-q")
    lib.PROJECTS = prof_dir
    lib.ROOT = tmp  # not a worktree, wherever the test itself is run from
    lib.HOME = os.path.join(tmp, "home")  # no settings.json yet: the real one names the real checkout
    # A toy HOME is not a toy world while the environment names this machine's directories: may_write refuses a toy
    # HOME whose XDG_CONFIG_HOME (or another lib.WRITE_ENV variable) points outside it. Red before this line, run
    # from a session that has the real XDG_CONFIG_HOME set: "may_write names this checkout = (False, 'forge: HOME is
    # a sandbox (...) but XDG_CONFIG_HOME points outside it (...) -- nothing written'), want (True, '')" (14 cases).
    toy = sandbox.bare_env(lib.HOME, tmp)
    for var in lib.WRITE_ENV:
        if var in toy:
            os.environ[var] = toy[var]
        else:
            os.environ.pop(var, None)

    cases = {
        os.path.join(dev, "app"): "app",
        os.path.join(dev, "app", "src"): "app",
        os.path.join(dev, "app", "vault"): "vault",  # deepest project wins
        dev: "dev",
        os.path.join(dev, "app-wt"): None,  # a linked worktree writes nothing
        os.path.join(dev, "app-wt", "src"): None,  # ... nor does a project inside one
        os.path.join(dev, "newrepo", "sub"): None,  # an unregistered repo is not `dev`'s
        "/": None,
    }
    failures = ["resolve_project(%s) = %r, want %r" % (p, lib.resolve_project(p), want)
                for p, want in cases.items() if lib.resolve_project(p) != want]

    def scope(argv, applying):
        """context's (only, globals) for argv, with --apply added when `applying`."""
        return tuple(lib.context(argv + (["--apply"] if applying else []))[1:])

    # session_scope is the one place that says a session gets its own project and forge's session
    # also the user-scope files. No project here is called forge, so only this reaches its True.
    # Red before it existed: "session_scope('forge') = ('raised', 'AttributeError',
    # \"module 'forge.lib' has no attribute 'session_scope'\"), want ({'forge'}, True)"; with
    # `name == "forge"` replaced by False, "session_scope('forge') = ({'forge'}, False), want
    # ({'forge'}, True)".
    sessions = {"forge": ({"forge"}, True), "vault": ({"vault"}, False), None: (set(), False)}
    for n, want in sessions.items():
        got = raised(lambda: tuple(lib.session_scope(n)))
        if got != want:
            failures.append("session_scope(%r) = %r, want %r" % (n, got, want))
    # The loop above compares tuple(...), so a session_scope returning a plain tuple passed it, and
    # cli's session start reads session_scope(name).globals. Red with session_scope returning
    # `({name} if name else set(), name == "forge")`: "session_scope returned
    # [('tuple', False), ('tuple', False), ('tuple', False)], want a lib.Scope with .globals, for
    # forge, vault and no project" -- the loop above stayed green on that mutation.
    kinds = [(type(got).__name__, getattr(got, "globals", None) == want[1] and isinstance(got, lib.Scope))
             for got, want in ((raised(lib.session_scope, n), want) for n, want in sessions.items())]
    if kinds != [("Scope", True)] * len(sessions):
        failures.append("session_scope returned %r, want a lib.Scope with .globals, for forge, vault and no project" % kinds)

    os.environ.pop("CLAUDE_PROJECT_DIR", None)
    scopes = {"terminal": (scope([], False), (None, True)),
              "--project": (scope(["--project", "app"], True), ({"app"}, False)),
              # argparse's other spelling; unmatched, it ran unscoped: every project and the user files
              "--project=app": (scope(["--project=app"], True), ({"app"}, False))}
    os.environ["CLAUDE_PROJECT_DIR"] = os.path.join(dev, "app", "vault")
    scopes["session"] = (scope([], True), ({"vault"}, False))
    scopes["--all in a session"] = (scope(["--all"], True), (None, True))
    # The SessionStart path: an unregistered session dir is silently nobody's.
    os.environ["CLAUDE_PROJECT_DIR"] = os.path.join(dev, "newrepo", "sub")
    scopes["unregistered session"] = (scope([], True), (set(), False))
    failures += ["context %s = %r, want %r" % (k, got, want) for k, (got, want) in scopes.items() if got != want]
    os.environ.pop("CLAUDE_PROJECT_DIR", None)

    # A mistyped --project is an error, not a silent no-op that prints OK. A flag in the name's
    # place is "(none given)", not a project called "--apply"; a second --project is refused
    # rather than dropped (argv.index took the first, argparse in `forge sync` keeps the last).
    bad = {("--project",): "unknown project: (none given) (known: app, dev, vault, wtsrc)",
           ("--project", "--apply"): "unknown project: (none given) (known: app, dev, vault, wtsrc)",
           ("--project", "nosuch"): "unknown project: nosuch (known: app, dev, vault, wtsrc)",
           ("--project", "app", "--project", "dev"): "forge: --project given more than once",
           ("--project=app", "--project", "dev"): "forge: --project given more than once"}
    for argv, want in bad.items():
        try:
            got = scope(list(argv), False)
            failures.append("context %r = %r, want the exit %r" % (argv, got, want))
        except SystemExit as e:
            if want not in str(e.code):
                failures.append("context %r exited with %r, want %r" % (argv, e.code, want))

    # A projects directory that cannot be listed is an error, not "no projects": glob swallowed
    # the PermissionError, and every caller then saw a machine with no projects.
    if WINDOWS:
        NOT_RUN.append("projects() on an unreadable directory: chmod cannot take a Windows directory's read right")
    elif os.geteuid() != 0:  # root reads a mode-000 directory anyway
        locked = os.path.join(tmp, "locked-projects")
        os.makedirs(locked)
        open(os.path.join(locked, "a.claude.json"), "w").write("{}")
        os.chmod(locked, 0)
        real_projects, lib.PROJECTS = lib.PROJECTS, locked
        try:
            failures.append("projects() on an unreadable directory = %r, want PermissionError" % lib.projects())
        except PermissionError:
            pass
        lib.PROJECTS = real_projects
        os.chmod(locked, 0o755)

    # A project that is not a JSON object is left out, not a crash: may_write and resolve_project
    # call .get on every project, and one holding `null` raised AttributeError in both, so from a
    # session start too. The generator reports the file itself ('! could not read', '! no
    # project_path'). Red before: "projects() over bad projects = ('raised', 'JSONDecodeError', ...)"
    # and "resolve_project beside a null project = ('raised', 'AttributeError', "'list' object has
    # no attribute 'get'")".
    bad = os.path.join(tmp, "bad-projects")
    os.makedirs(bad)
    for n, text in (("ok", '{"project_path": "/x"}'), ("null", "null"), ("list", "[1]"), ("broken", "{nope")):
        open(os.path.join(bad, n + ".claude.json"), "w").write(text)
    real_projects, lib.PROJECTS = lib.PROJECTS, bad
    got = raised(lib.projects)
    if got != {"ok": {"project_path": "/x"}}:
        failures.append("projects() over bad projects = %r, want only 'ok'" % (got,))
    os.remove(os.path.join(bad, "broken.claude.json"))
    got = raised(lib.resolve_project, "/x/sub")
    if got != "ok":
        failures.append("resolve_project beside a null project = %r, want 'ok'" % (got,))
    lib.PROJECTS = real_projects

    # A linked worktree of forge writes nothing, whatever the scope; a dry-run there is untouched.
    lib.ROOT = os.path.join(dev, "app-wt")
    wt = {}
    with contextlib.redirect_stdout(io.StringIO()):
        for argv in ([], ["--all"], ["--project", "app"]):
            wt["worktree --apply %r" % argv] = (scope(argv, True), (set(), False))
        wt["worktree dry-run"] = (scope([], False), (None, True))
    failures += ["context %s = %r, want %r" % (k, got, want) for k, (got, want) in wt.items() if got != want]
    lib.ROOT = tmp

    # Only the checkout this machine's SessionStart hook runs may write. Once, two copies
    # of forge in /tmp -- plain copies, not worktrees -- rewrote ~20 projects' CLAUDE.md pointers
    # with their own path and registered a project in master.
    settings = os.path.join(lib.HOME, ".claude", "settings.json")
    other, gone = os.path.join(tmp, "installed"), os.path.join(tmp, "moved-away")
    for d in (tmp, other):
        os.makedirs(os.path.join(d, "bin"), exist_ok=True)
        open(os.path.join(d, "bin", "forge"), "w").close()

    def names(*roots, text=None):
        """settings.json whose SessionStart hook runs each root's bin/forge, or holding `text`."""
        if text is None:
            sandbox.installed_settings(lib.HOME, *roots, hooks={"Stop": "not a list"}, theme="dark")
            return
        os.makedirs(os.path.dirname(settings), exist_ok=True)
        with open(settings, "w") as f:
            f.write(text)

    copy_msg = "forge: %s is not the checkout this machine runs (%s) -- nothing written; apply from %s" % (
        tmp, other, other)
    guard = {}

    def exits():
        """The code require_write() exited with, or "returned"."""
        try:
            lib.require_write()
        except SystemExit as e:
            return e.code
        return "returned"
    guard["no settings.json (a fresh machine)"] = (lib.may_write(), (True, ""))
    names()
    guard["no forge entry (the harness's toy HOME before its first apply)"] = (lib.may_write(), (True, ""))
    names(tmp)
    guard["names this checkout"] = (lib.may_write(), (True, ""))
    guard["require_write from this checkout"] = (exits(), "returned")
    guard["installed_root, named"] = (lib.installed_root(), tmp)
    # lib.SESSION_START is the one rule for "this row runs forge's session-start" (uninstall reads it
    # too): a row of another command that only starts with it is no SessionStart row. Seen failing on
    # ebc4601, where installed_root's regex had no end: "may_write installed_root, only a session-start-audit row = '<tmp>/installed', want None".
    names(text=json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command":
                           "python3 %s/bin/forge session-start-audit" % other}]}]}}))
    guard["installed_root, only a session-start-audit row"] = (lib.installed_root(), None)
    # A checkout whose path holds a space or a backslash is still recognised (council fix of 10.4): the regex (\S+)/bin/forge
    # captured 'Smith\forge' or nothing, so forge read as uninstalled. Red before: "installed_root, a path with a space ... = None"
    # and "session_start_roots ... = AttributeError ... no attribute 'session_start_roots'".
    spaced = os.path.join(tmp, "has space", "forge")
    os.makedirs(os.path.join(spaced, "bin"), exist_ok=True)
    open(os.path.join(spaced, "bin", "forge"), "w").close()
    for label, command in (("quoted", 'python3 "%s/bin/forge" session-start' % spaced),
                           ("unquoted, as hooks.py renders it", "python3 %s/bin/forge session-start || printf x" % spaced)):
        names(text=json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": command}]}]}}))
        guard["installed_root, a path with a space, %s" % label] = (raised(lib.installed_root), os.path.realpath(spaced))
    names(text=json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "python3",
                                                                  "args": [os.path.join(spaced, "bin", "forge"), "session-start"]}]}]}}))
    guard["installed_root, the exec form (command and args)"] = (raised(lib.installed_root), os.path.realpath(spaced))
    root_sp = "C:\\work\\some project\\forge"
    roots = lambda *a, **k: raised(lambda: [r for r in lib.session_start_roots(*a, **k)])  # noqa: E731
    guard["session_start_roots, a Windows path with a space"] = (
        root_sp in (roots("python3 %s/bin/forge session-start" % root_sp, windows=True) or []), True)
    guard["session_start_roots, a quoted Windows path"] = (
        root_sp in (roots('python "%s\\bin\\forge" session-start' % root_sp, windows=True) or []), True)
    guard["session_start_roots, the exec form on Windows"] = (
        root_sp in (roots("python", [root_sp + "\\bin\\forge", "session-start"], windows=True) or []), True)
    guard["session_start_roots, another command"] = (roots("python3 %s/bin/forge session-start-audit" % root_sp, windows=True), [])
    names(gone)
    guard["names a checkout no longer on disk (forge relocated)"] = (lib.may_write(), (True, ""))
    names(other)
    guard["names another checkout (a copy)"] = (lib.may_write(), (False, copy_msg))
    guard["require_write from a copy"] = (exits(), copy_msg)  # exit 1 with it, not a dry-run
    with contextlib.redirect_stdout(io.StringIO()) as out:
        guard["scope --apply from a copy"] = (scope(["--all"], True), (set(), False))
    guard["scope's message from a copy"] = (out.getvalue(), copy_msg + "\n")
    guard["scope dry-run from a copy"] = (scope(["--all"], False), (None, True))

    # lib.context (S1 item 7): its one may_write() call is also Ctx.apply's answer, where
    # sync_agent_config called may_write() a second time to downgrade APPLY. Seen failing on a
    # mutated copy: with the apply flag not downgraded, "context --apply from a copy =
    # ((True, set(), False), 1, ...), want ((False, set(), False), 1, ...)"; with a second may_write()
    # for it, "context --apply from this checkout = ((True, None, True), 2, ''), want ((True, None,
    # True), 1, '')"; with the unknown-project exit moved after the refusal, "context --apply
    # --project nosuch from a copy = ((False, set(), False), 1, 'forge: ... is not the checkout ...'),
    # want (('exit', 'forge: unknown project: nosuch'), 0, '')"; with Ctx.wants() ignoring a None scope, "Ctx.wants = (True, False, False, False), want
    # (True, False, True, False)"; with context returning a plain tuple, "context returns a Ctx =
    # ('raised', 'AttributeError', \"'tuple' object has no attribute '_asdict'\"), want {'apply':
    # False, 'only': None, 'globals': True}" (re-seen when hook_scope folded into context).
    real_may_write = lib.may_write

    def ctx_of(argv, **kw):
        """(the Ctx as a tuple or ('exit', code), how often may_write() ran, what was printed)."""
        calls = []
        lib.may_write = lambda: (calls.append(1), real_may_write())[1]
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                got = tuple(lib.context(argv, **kw))
        except SystemExit as e:
            got = ("exit", str(e.code).split(" (known")[0])
        finally:
            lib.may_write = real_may_write
        return got, len(calls), out.getvalue()
    guard["context --apply from a copy"] = (ctx_of(["--all", "--apply"]), ((False, set(), False), 1, copy_msg + "\n"))
    guard["context dry-run from a copy"] = (ctx_of(["--all"]), ((False, None, True), 0, ""))
    guard["context --apply --project nosuch from a copy"] = (ctx_of(["--apply", "--project", "nosuch"]),
                                                             (("exit", "forge: unknown project: nosuch"), 0, ""))
    names(tmp)
    guard["context --apply from this checkout"] = (ctx_of(["--apply"]), ((True, None, True), 1, ""))
    guard["context --apply --project app"] = (ctx_of(["--apply", "--project", "app"]), ((True, {"app"}, False), 1, ""))
    # lib.context has no `invert`: the one generator that applied unless --dry-run now applies on --apply like the rest.
    # Seen failing on master (2bbcdb2): "may_write context takes no invert = 'invert', want 'no'"
    guard["context takes no invert"] = (("invert" in inspect.signature(lib.context).parameters) and "invert" or "no", "no")
    wants = lambda ctx, name: ctx.wants(name)
    guard["Ctx.wants"] = ((wants(lib.Ctx(True, {"app"}, False), "app"), wants(lib.Ctx(True, {"app"}, False), "dev"),
                           wants(lib.Ctx(False, None, True), "dev"), wants(lib.Ctx(False, set(), False), "app")),
                          (True, False, True, False))
    guard["context returns a Ctx"] = (raised(lambda: lib.context([])._asdict()),
                                      {"apply": False, "only": None, "globals": True})
    lib.ROOT = os.path.join(dev, "app-wt")
    names(lib.ROOT)
    guard["a worktree, even the named one"] = (lib.may_write()[0], False)
    guard["a worktree's message"] = (lib.may_write()[1].endswith("is a linked worktree -- nothing written; apply from the main checkout"), True)
    lib.ROOT = tmp
    for label, kw in (("unparseable", {"text": "{not json"}), ("two different checkouts", {})):
        names(tmp, other, **kw)
        ok, why = lib.may_write()
        guard["settings.json %s refuses" % label] = ((ok, why.startswith("forge: cannot tell which checkout this machine runs")
                                                      and settings in why and "fix it by hand" in why), (False, True))
    # installed_root reads through read_owned since S1 and keeps each refusal's exact text, captured
    # from the lib before the move. Seen failing with the OSError branch dropped: "may_write
    # when settings.json is a directory = '... runs: /…/settings.json is not valid JSON ([Errno 21] Is a
    # directory: ...) ...', want '... runs: [Errno 21] Is a directory: ...'".
    refusal = "forge: cannot tell which checkout this machine runs: %s -- nothing written; fix it by hand"
    for label, body, text in (
            ("bad JSON", b"{not json", "%s is not valid JSON (Expecting property name enclosed in double quotes: "
                                       "line 1 column 2 (char 1))" % settings),
            ("a list", b"[1]", "%s is not a JSON object" % settings),
            ("not UTF-8", b"\xff", "%s is not valid JSON ('utf-8' codec can't decode byte 0xff in position 0: "
                                   "invalid start byte)" % settings),
            ("a directory", None, "%s: %r" % (EISDIR, settings))):
        if os.path.isfile(settings):
            os.remove(settings)
        if body is None:
            os.makedirs(settings)
        else:
            with open(settings, "wb") as f:
                f.write(body)
        guard["may_write when settings.json is %s" % label] = (lib.may_write(), (False, refusal % text))
    os.rmdir(settings)

    # A toy HOME only writes a toy world: the incident's agents set HOME to a scratch dir, so no
    # settings.json named any checkout, and the copy's projects still named the real projects.
    guard["a toy HOME, every project beside the checkout"] = (lib.may_write(), (True, ""))
    outside = os.path.join(prof_dir, "outside.claude.json")
    with open(outside, "w") as f:
        f.write('{"project_path": "/nonexistent-forge-guard/outside"}')
    guard["a toy HOME, one project outside"] = (lib.may_write(), (False, "forge: HOME is a sandbox (%s) but projects "
                                                              "point outside it (outside) -- nothing written" % lib.HOME))
    saved_real_home = lib.sysutil.real_home
    lib.sysutil.real_home = lambda: lib.HOME
    guard["the real HOME with no forge entry, projects anywhere (a fresh machine)"] = (lib.may_write(), (True, ""))

    # A uid with no passwd entry (a container, `unshare` with no mapping; sysutil.real_home() is None
    # then) cannot say whether HOME is a sandbox: it refuses, in the house style cli.CHANGED shows at
    # session start. Red before the fix: "may_write with a uid missing from passwd = ('raised',
    # 'KeyError', "'getpwuid(): uid not found: 4242'"), want (False, True, True)". The message is
    # pinned: a fix that falls through to the toy-HOME check instead (real_home = "/nonexistent") also
    # refuses here, as "HOME is a sandbox ... -- nothing written" (outside.claude.json is present), and
    # is fail-open once every project is in-world. Red on that mutation: "may_write with a
    # uid missing from passwd = (False, False, True), want (False, True, True)".
    lib.sysutil.real_home = lambda: None
    try:
        got = raised(lib.may_write)
    finally:
        lib.sysutil.real_home = saved_real_home
    guard["with a uid missing from passwd"] = (
        got if got[0] == "raised" else (got[0], got[1].startswith("forge: this account has no home on record")
                                        and got[1].endswith(" -- nothing written"),
                                        bool(cli.CHANGED.search(got[1]))), (False, True, True))
    lib.sysutil.real_home = saved_real_home
    os.remove(outside)
    failures += ["may_write %s = %r, want %r" % (k, got, want) for k, (got, want) in guard.items() if got != want]

    # `forge sync X --all` contradicts itself: argparse refuses it.
    cli.cmd_sync = lambda a: 0  # never run the real generators
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            got = cli.main(["sync", "app", "--all"])
        failures.append("forge sync app --all returned %r, want a usage error" % got)
    except SystemExit as e:
        if e.code != 2:
            failures.append("forge sync app --all exited %r, want 2" % e.code)

    lib.STATE, lib.LOCK = tmp, os.path.join(tmp, "sync.lock")
    take = ("import msvcrt,time; f=open(%r,'a+b'); f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)" if WINDOWS else
            "import fcntl,time; f=open(%r,'a'); fcntl.flock(f, fcntl.LOCK_EX)")
    held = subprocess.Popen([sys.executable, "-c", (take + "; print(1, flush=True); time.sleep(5)") % lib.LOCK],
                            stdout=subprocess.PIPE)
    held.stdout.readline()
    try:
        with lib.lock(timeout=0.5):
            failures.append("lock taken while another process held it")
    except TimeoutError:
        pass
    sandbox.deliberate_kill("test_lib")
    held.kill()
    held.wait()
    with lib.lock(timeout=2):
        pass

    # A master session start that writes nothing because of a refusal says so: forge/cli.py's
    # CHANGED filter is all the user sees of a SessionStart. The two steps an app session runs
    # print the same line.
    names(tmp, text="{not json")
    why = lib.may_write()[1]
    os.remove(settings)
    real_run = lib.run
    lib.run = lambda args, capture=False, env=None: subprocess.CompletedProcess(args, 0, why + "\nMODE: DRY-RUN\n", "")
    os.environ["CLAUDE_PROJECT_DIR"] = os.path.join(dev, "app")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        cli.cmd_session_start(None)
    os.environ.pop("CLAUDE_PROJECT_DIR")
    msg = json.loads(out.getvalue() or "{}").get("systemMessage", "")
    if not why or msg.count(why) != 1:
        failures.append("session start refused by %r showed %r, want the refusal exactly once" % (why, msg))

    # With no CLAUDE_PROJECT_DIR the session start resolves its project from the cwd, and the
    # generators it runs must get that same directory: they scope themselves by the variable
    # alone (lib.context), and without it every one of them ran over all projects and the user files.
    # A machine check (a command with --check) is no generator and needs no project: it is recorded apart.
    # None runs any more (the GSD runtime's left with forge skills' gsd step).
    seen_env, ran, checks = [], [], []

    def record(args, capture=False, env=None):
        if "--check" in args:
            checks.append(args)
        else:
            seen_env.append((env or {}).get("CLAUDE_PROJECT_DIR"))
            ran.append(args[0])
        return subprocess.CompletedProcess(args, 0, "", "")
    lib.run = record
    cwd = os.getcwd()
    os.chdir(os.path.join(dev, "app"))
    with contextlib.redirect_stdout(io.StringIO()):
        cli.cmd_session_start(None)
    os.chdir(cwd)
    if not seen_env or set(seen_env) != {os.path.join(dev, "app")}:
        failures.append("session start from the cwd %s gave its steps CLAUDE_PROJECT_DIR %r"
                        % (os.path.join(dev, "app"), seen_env))

    # A session start runs the two steps that write a project, in every session, forge's too: skill links
    # left it for forge skills (step 2 of docs/toolchain-design.md). Red on 26a3ed5:
    # "session start in forge ran ['scripts/sync/relink_skills.py', 'scripts/sync/sync_gsd_runtime.py',
    # 'scripts/sync/sync_agent_config.py', 'scripts/sync/sync_system_doc.py'], want
    # ['scripts/sync/sync_agent_config.py', 'scripts/sync/sync_system_doc.py']".
    # And it runs no machine check of the GSD runtime. Red on c0309a2: "session start in app ran [...] and
    # checked [['scripts/sync/sync_gsd_runtime.py', '--check', '--all']], want [...] and []" (the same for "in forge").
    project_steps = ["scripts/sync/sync_agent_config.py", "scripts/sync/sync_system_doc.py"]
    check_args = []
    if ran != project_steps or checks != check_args:
        failures.append("session start in app ran %r and checked %r, want %r and %r" % (ran, checks, project_steps, check_args))
    forge_dir, forge_prof = os.path.join(dev, "forge"), os.path.join(prof_dir, "forge.claude.json")
    os.makedirs(forge_dir)
    with open(forge_prof, "w") as f:
        json.dump({"project_path": forge_dir}, f)
    del ran[:], checks[:]
    os.environ["CLAUDE_PROJECT_DIR"] = forge_dir
    with contextlib.redirect_stdout(io.StringIO()):
        cli.cmd_session_start(None)
    os.environ.pop("CLAUDE_PROJECT_DIR")
    os.remove(forge_prof)
    os.rmdir(forge_dir)
    if ran != project_steps or checks != check_args:
        failures.append("session start in forge ran %r and checked %r, want %r and %r" % (ran, checks, project_steps, check_args))

    # A project lib.projects() leaves out is named at every session start. Left out silently, a
    # session in that project resolved to no project (or to a shallower one) and synced nothing
    # with no sign why. Red before: "session start beside an unreadable project showed ''".
    broken = os.path.join(prof_dir, "broken.claude.json")
    with open(broken, "w") as f:
        f.write("null")
    lib.run = lambda args, capture=False, env=None: subprocess.CompletedProcess(args, 0, "", "")
    os.environ["CLAUDE_PROJECT_DIR"] = os.path.join(dev, "app")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        cli.cmd_session_start(None)
    os.environ.pop("CLAUDE_PROJECT_DIR")
    os.remove(broken)
    msg = json.loads(out.getvalue() or "{}").get("systemMessage", "")
    if "broken.claude.json" not in msg:
        failures.append("session start beside an unreadable project showed %r" % msg)
    lib.run = real_run

    more = 0
    for part in (read_cases, project_type_cases, production_load_cases, holds_cases, write_cases, git_cases, symlink_cases,
                 record_cases, cli_test_cases, settings_cases, may_write_real_home_cases, may_write_world_cases):
        f, n = part(tmp)
        failures += f
        more += n

    for msg in failures:
        print("FAIL", msg)
    for why in NOT_RUN:
        print("NOT RUN:", why)
    print("%d failure(s) over %d cases" % (len(failures), len(cases) + len(sessions) + len(scopes) + len(bad) + len(wt) + len(guard) + 8 + more))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
