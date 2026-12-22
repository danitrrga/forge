#!/usr/bin/env python3
"""`plasma run @NAME "PROMPT"` (plasma/run.py): one headless session of this project with a session profile, started from a
terminal or by an agent from its Bash tool; stdout carries only the final answer.

The world is test_profiles' (an engine copy, a toy HOME, the project `multi` with the profiles `toy-b` and `list`, `none` without
`profiles`, `frozen-p`) and a PATH that holds only a fake directory (claude, python3, git; ORDERS 10). The fake claude dumps its
argv, its stdin, its environment and its cwd, prints FAKE_STDOUT (a JSON result by default) and exits FAKE_EXIT.

Cases: 1 the child gets `--model sonnet` when none is given, the caller's otherwise, once; 2 stdout is the answer and only it
(--json: the whole JSON), stderr one line `profile P session ID cost USD`; 3 the exit code is the child's, and a child that exits 0
with `is_error`, or with output that is no result, is exit 1 (never an error counted as success); 4 the refusals (unknown name,
frozen, no profiles, bare @, not an @, no prompt, an empty prompt, no project, a --cwd that is no folder, claude not on PATH) are
exit 2 (127 for claude) with `plasma start`'s wording, the child not run and nothing written; 5 the child gets the profile flags
`plasma start @NAME` gives for the same profile (settings and servers files byte for byte), and no wider permissions: no
--permission-mode unless asked, never the skip flag; 6 the session record: profile, project, print, launcher pid, `parent` only
when CLAUDE_CODE_SESSION_ID is set, keyed by the --session-id the child got; 7 the prompt reaches claude on stdin, verbatim, never
through a shell and never as an argument (a prompt that starts with `-` is not a flag); 8 --cwd: the child runs there and the project
is that folder's; 9 PLASMA_PROFILE and PLASMA_PROJECT reach the child, the caller's PLASMA_SESSION does not, and a plasma switch in the
finished session is refused for its -p; 11 what the caller may ask: a prompt that is no UTF-8, a
--permission-mode outside default, plan, acceptEdits and dontAsk, an empty --model and a PLASMA_RUN_DEPTH of 2 or more (or no number) are
exit 2 with one line, nothing written; the child's PLASMA_RUN_DEPTH is one more than the caller's.

Written first and run against the code that had `plasma start @NAME` and no `run` subcommand: 47 FAIL lines (the exit was 2, "invalid
choice: 'run'"), the first "FAIL 1: no --model given: the child gets sonnet, once: None, want ['--model', 'sonnet']" and
"FAIL 3: the child's exit code is ours: 2, want 7".
Negative controls are no longer run; every behaviour of this file is a plain case that was seen failing first (the FAIL lines quoted in this docstring):
  skip-perms          the skip flag added to the child     -> "FAIL 5: no wider permissions than plasma start gives: ['--dangerously-skip-permissions'], want []"
  add-dir, tools-all  `--add-dir /`, `--tools default` added -> "FAIL 5: no wider permissions: the child's argv is exactly plasma start's flags plus ..."
  any-mode            any --permission-mode accepted       -> "FAIL 11: --permission-mode 'bypassPermissions': exit 2, one line ...: (0, {'argv': ..."
The fix round (review of the pull request) was written first and run against plasma/run.py at 08c8f43: 25 FAIL lines, among them
"FAIL 11: a prompt that is not UTF-8 (a Latin-1 byte): ...: (1, None, False, 11, True), want (2, None, True, 1, False)" (the traceback),
"FAIL 11: --permission-mode 'bypassPermissions': ...: (0, {'argv': [...", "FAIL 11: the child's PLASMA_RUN_DEPTH is 1 when the caller has none: None, want 1".
The cases that already passed (the weak ones the review named) were each seen failing on a one-line change of the engine (the cases stay):
  the no-`result` branch removed  -> "FAIL 3: a result document with no `result` text: ...: (1, '', False, False, True), want (1, '', True, True, False)"
  the non-zero exit branch removed -> "FAIL 3: a good document and a non-zero exit: ...: (3, 'the answer\n', False), want (3, '', True)"
  the prompt encoded with os.fsencode -> "FAIL 11: a prompt that is not UTF-8 (a Latin-1 byte): ...: (0, {'argv': ..."
  an empty --model accepted       -> "FAIL 11: an empty --model '': ...: (0, {'argv': ..."
  no depth limit                  -> "FAIL 11: PLASMA_RUN_DEPTH='2': refused ...: (0, {'argv': ..."
  the child's depth not counted up -> "FAIL 11: the child's PLASMA_RUN_DEPTH is 1 when the caller has none: 0, want 1"
  the record without `print`      -> "FAIL 9: plasma switch in a finished plasma run session is refused because it was started with -p ...: (0, False, ['<sid>.json']), want (2, True, False)"
The external review's round (head d74e26b) was written first and run against plasma/run.py and plasma/launch.py as they were: 4 FAIL lines:
"FAIL 4: a claude that cannot be started: ...: (1, 24, True, True, False), want (127, 1, True, False, True)" (a traceback, the record left),
"FAIL 3: is_error with a `result` that is a list: ...: (1, '', False, True), want (1, '', True, False)" (a TypeError),
"FAIL 3: --json with output that is no result: ...: (1, 'not json at all', True), want (1, '', True)",
"FAIL 11: PLASMA_RUN_DEPTH='999999999999': ...: (1, None, True, 10, False), want (2, None, True, 1, True)" (5000 digits: a ValueError).
One case is stricter on purpose and says so when it cannot run: the `--cwd` that cannot be entered (a process that can enter a mode-000 folder) is
NOT_ARMED, so the run ends with `NOT RUN, NOT ARMED: <why>` and exit 77, never a pass.
"""
import json
import os
import shutil
import subprocess
import sys
import uuid

if sys.platform == "darwin":  # Linux and Windows run it (14.5); macOS is listed in full-suites.yml as not run
    print("NOT RUN, NOT ARMED: plasma run (profiles) is not ported to macOS: its fakes and its parent-death cases were written for Linux and Windows")
    sys.exit(77)

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402
import test_profiles as tp  # noqa: E402

FAKE = """import json, os, sys
if sys.argv[1:] == ["--version"]:  # plasma asks it of a claude that ended at once with an error
    print("2.1.300 (Claude Code)")
    sys.exit(0)
with open(os.environ["FAKE_OUT"], "w") as fh:
    json.dump({"argv": sys.argv[1:], "stdin": sys.stdin.read(), "env": dict(os.environ), "cwd": os.getcwd(), "ppid": os.getppid(),
               "pid": os.getpid()}, fh)
sys.stdout.write(os.environ.get("FAKE_STDOUT", json.dumps({"type": "result", "subtype": "success", "is_error": False,
                 "result": "the answer", "session_id": "from-the-child", "total_cost_usd": 0.0123})))
sys.stderr.write(os.environ.get("FAKE_STDERR", ""))
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
"""
OK_JSON = {"type": "result", "subtype": "success", "is_error": False, "result": "the answer", "session_id": "from-the-child",
           "total_cost_usd": 0.0123}
NOT_ARMED = set()  # why a case could not run here: the run then ends with `NOT RUN, NOT ARMED` and exit 77, never a pass
SENTINEL_PROMPT = "line one\n$(touch {sentinel}); `touch {sentinel}`; 'quoted' \"double\" \\ ; & | > <\nline three é"


def jload(text):
    """The JSON object in `text`, or None: a missing document is a FAIL line, never a traceback."""
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


def cases():
    """The failure lines of every case."""
    failures = []

    def want(label, got, expected):
        if got != expected:
            failures.append("FAIL %s: %s, want %s" % (label, got, expected))

    w = tp.World(["multi", "none", "frozen-p", "insp"], skills=tp.SKILLS + ("toy-other",))
    tp.write_json(os.path.join(w.stack, "config", "mcp-registry.json"),
                  {"servers": {"toy-echo": {"type": "stdio", "command": "toy-echo", "args": [], "env": {}}}})
    home, multi = w.home, w.pp("multi")
    tp.write_json(os.path.join(home, ".claude", "settings.json"), {"enabledPlugins": {"p-def@m": True, "toy-plugin@x": True}})
    tp.write_json(os.path.join(home, ".claude.json"), {"projects": {}, "mcpServers": {}})
    sandbox.git(multi, "add", "-A")
    sandbox.git(multi, "commit", "-q", "--allow-empty", "-m", "c")
    fake_dir = os.path.join(w.root, "fakebin")
    fakebin.script(fake_dir, "claude", FAKE)
    fake_path = fakebin.path_with(fake_dir)
    dumps = sandbox.mkdtemp("plasma-dumps-")
    state = os.path.join(w.machine, "state")
    n = [0]

    def fenv(extra=None, fake=True):
        """(environment, the path the fake dumps to) of one run; `fake` is True (the fake claude), False (none) or the directory that is PATH."""
        n[0] += 1
        out = os.path.join(dumps, "dump-%d.json" % n[0])
        e = sandbox.bare_env(home, w.root, **dict(dict(FAKE_OUT=out), **(extra or {})))
        e["PATH"] = fake_path if fake is True else os.path.join(w.root, "nobin") if fake is False else fake  # a directory: that is the PATH
        return e, out

    def plasma(verb, args, cwd=multi, extra=None, fake=True):
        """(exit code, stdout, stderr, the fake's dump or None) of `plasma VERB ARGS`."""
        e, out = fenv(extra, fake)
        r = subprocess.run([sys.executable, os.path.join(w.plasma, "bin", "plasma"), verb] + args, cwd=cwd, env=e, capture_output=True,
                           text=True, stdin=subprocess.DEVNULL, timeout=120)
        dump = None
        if os.path.exists(out):
            with open(out) as fh:
                dump = json.load(fh)
        return r.returncode, r.stdout, r.stderr, dump

    def run(args, **k):
        return plasma("run", args, **k)


    def flag(argv, name):
        return argv[argv.index(name) + 1] if argv and name in argv and argv.index(name) + 1 < len(argv) else None

    def read(p):
        try:
            with open(p) as fh:
                return fh.read()
        except (OSError, TypeError):
            return None

    def tree():
        return w.files("")

    def records():
        d = os.path.join(state, "profile-sessions")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    # 1 --model: always passed, `sonnet` when the caller gave none.
    code, so, se, d = run(["@toy-b", "do the thing"])
    argv = d and d["argv"]
    want("1: no --model given: the child gets sonnet, once", argv and [a for a in argv if a == "--model"] + [flag(argv, "--model")],
         ["--model", "sonnet"])
    code, so, se, d = run(["@toy-b", "do the thing", "--model", "haiku"])
    argv = d and d["argv"]
    want("1: --model haiku: the child gets haiku, once", argv and ([a for a in argv if a == "--model"], flag(argv, "--model")), (["--model"], "haiku"))
    code, so, se, d = run(["--model", "opus", "@toy-b", "do the thing"])
    want("1: --model before the name works too", d and flag(d["argv"], "--model"), "opus")
    # a profile with instructions: the run writes its prompt file and names it, as plasma start does (review of PR 419)
    code, so, se, d = run(["@ins-only", "do the thing"], cwd=w.pp("insp"))
    pfile = d and flag(d["argv"], "--append-system-prompt-file")
    want("1: a profile's instructions reach the run as a prompt file", (code, bool(pfile), (read(pfile) or "").startswith("- a rule\n")), (0, True, True))
    want("1: the child is headless and asks for JSON", d and ("-p" in d["argv"], flag(d["argv"], "--output-format")), (True, "json"))

    # 2 stdout is the answer only; --json the whole document; stderr one line.
    code, so, se, d = run(["@toy-b", "do the thing"])
    want("2: stdout is the answer and only it", (code, so), (0, "the answer\n"))
    sid = d and flag(d["argv"], "--session-id")
    want("2: stderr is one line: profile, session, cost", se, "profile toy-b session from-the-child cost 0.0123 USD\n")
    code, so, se, d = run(["@toy-b", "do the thing", "--json"])
    want("2: --json: stdout is the whole document", (code, jload(so) or so), (0, OK_JSON))
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_STDERR="child noise\n"))
    want("2: the child's own stderr is not on stdout", (so, "child noise" in se), ("the answer\n", True))

    # 3 the exit code is the child's; an error of the child is never a success.
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_EXIT="7"))
    want("3: the child's exit code is ours", code, 7)
    bad = dict(OK_JSON, is_error=True, subtype="error_max_turns", result="")
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_STDOUT=json.dumps(bad)))
    want("3: exit 0 with is_error: exit 1, nothing on stdout, the reason on stderr", (code, so, "error_max_turns" in se), (1, "", True))
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_STDOUT="not json at all"))
    want("3: exit 0 with output that is no result: exit 1, nothing on stdout", (code, so, "result" in se), (1, "", True))
    code, so, se, d = run(["@toy-b", "do the thing", "--json"], extra=dict(FAKE_STDOUT="not json at all"))
    want("3: --json with output that is no result: exit 1, nothing on stdout, the reason on stderr", (code, so, "result" in se), (1, "", True))
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_STDOUT=""))
    want("3: exit 0 with no output: exit 1", code, 1)
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_STDOUT=json.dumps(dict(bad, result=["a", "list"]))))
    want("3: is_error with a `result` that is a list: exit 1, the subtype on stderr, no traceback",
         (code, so, "error_max_turns" in se, "Traceback" in se), (1, "", True, False))
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_EXIT="3", FAKE_STDOUT=json.dumps(dict(bad, result="boom"))))
    want("3: a failing child with a result: its code, no answer on stdout, the text on stderr", (code, so, "boom" in se), (3, "", True))
    code, so, se, d = run(["@toy-b", "do the thing", "--json"], extra=dict(FAKE_STDOUT=json.dumps(bad)))
    want("3: --json with is_error: the document is printed and the exit is 1", (code, (jload(so) or {}).get("subtype")), (1, "error_max_turns"))

    nores = {"type": "result", "subtype": "error_max_turns", "is_error": False}  # what claude prints at the turn limit: no `result` at all
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_STDOUT=json.dumps(nores)))
    want("3: a result document with no `result` text: exit 1, nothing on stdout, the reason and the subtype on stderr, no traceback",
         (code, so, "no `result` text" in se, "error_max_turns" in se, "Traceback" in se), (1, "", True, True, False))
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(FAKE_EXIT="3"))
    want("3: a good document and a non-zero exit: that exit, no answer on stdout, the exit named on stderr", (code, so, "claude exited 3" in se), (3, "", True))

    # 4 refusals: exit 2, one line with plasma start's wording, the child not run, nothing written.
    for label, args, cwd, why in (("a project without profiles", ["@toy-b", "hi"], w.pp("none"), "declares no profiles"),
                                  ("a frozen project", ["@list", "hi"], w.pp("frozen-p"), "frozen"),
                                  ("an unknown name", ["@toy-c", "hi"], multi, "toy-b"),
                                  ("a folder that is no project", ["@toy-b", "hi"], home, "not inside a project"),
                                  ("a bare @", ["@", "hi"], multi, "plasma list @"),
                                  ("a name with no @", ["toy-b", "hi"], multi, "is not a profile")):
        before = tree()
        code, so, se, d = run(args, cwd=cwd)
        want("4: %s: (exit, child not run, nothing written, stdout)" % label, (code, d, tree() == before, so), (2, None, True, ""))
        want("4: %s: one line with the reason %r, from plasma run" % (label, why),
             (len(se.strip().splitlines()), why in se, se.startswith("! plasma run")), (1, True, True))
    for args, cwd in ((["@toy-b", "hi"], w.pp("none")), (["@list", "hi"], w.pp("frozen-p")), (["@toy-c", "hi"], multi), (["@toy-b", "hi"], home)):
        _, _, start_err, _ = plasma("start", args[:1], cwd=cwd)
        _, _, run_err, _ = run(args, cwd=cwd)
        # 4.4 U2: each refusal ends with its own command's next step (`plasma run @toy-b "PROMPT"` here, `plasma start @toy-b` there)
        want("4: %s: the reason is plasma start's, word for word" % args[:1],
             run_err.replace("plasma run", "plasma start", 1).replace('`plasma run @toy-b "PROMPT"`', "`plasma start @toy-b`"), start_err)
    before = tree()
    for label, args in (("no prompt", ["@toy-b"]), ("an empty prompt", ["@toy-b", ""]), ("a blank prompt", ["@toy-b", "  \n "])):
        code, so, se, d = run(args)
        want("4: %s: exit 2, usage or reason, child not run, nothing written" % label,
             (code, d, tree() == before, "plasma run" in se and ("usage" in se or "prompt" in se)), (2, None, True, True))
    code, so, se, d = run(["@toy-b", "hi"], fake=False)
    want("4: claude not on PATH: exit 127 naming it, nothing written", (code, "claude" in se and "PATH" in se, tree() == before), (127, True, True))
    before_p = set(os.listdir(multi))  # a claude planted in the current folder, which Windows searches first
    fakebin.script(multi, "claude", FAKE)
    code, so, se, d = run(["@toy-b", "hi"], fake=False)
    want("4: a claude planted in the current folder is not run: exit 127", (code, d), (127, None))
    for name in set(os.listdir(multi)) - before_p:
        os.remove(os.path.join(multi, name))
    deadbin = os.path.join(w.root, "deadbin")  # the shim mise leaves once nothing requests claude: on PATH, and it only exits 1
    fakebin.script(deadbin, "claude", "import sys\nsys.exit('mise ERROR No version is set for shim: claude')\n")
    code, so, se, d = run(["@toy-b", "hi"], fake=fakebin.path_with(deadbin))
    want("4: a claude that does not run: its exit code and the official install command", (code, "https://claude.ai/install." in se), (1, True))
    badbin = os.path.join(w.root, "badbin")  # a claude that is found on PATH and cannot start: a script whose interpreter is not there, an .exe that is no program
    os.makedirs(badbin)
    bad = os.path.join(badbin, "claude.exe" if os.name == "nt" else "claude")
    with open(bad, "w") as fh:
        fh.write("not a program\n" if os.name == "nt" else "#!/nonexistent/interpreter\n")
    os.chmod(bad, 0o755)
    before_records = records()
    code, so, se, d = run(["@toy-b", "hi"], fake=badbin)
    want("4: a claude that cannot be started: exit 127, one line naming it, no traceback, the session record it wrote removed",
         (code, len(se.strip().splitlines()), "claude" in se, "Traceback" in se, records() == before_records), (127, 1, True, False, True))
    shut = os.path.join(w.root, "shut")
    os.mkdir(shut, 0o000)  # a folder that exists and cannot be entered: one line, never a traceback (red before the guard: "(1, ... Traceback")
    if os.name == "nt":  # no mode bit refuses a folder there, and an ACL that does is not what this case is about
        print("NOT RUN, NOT ARMED: the --cwd that cannot be entered case: Windows has no mode-000 folder (the rest of the file ran)")
    elif os.access(shut, os.X_OK):  # root, or CAP_DAC_OVERRIDE: the folder can be entered, so the handler under test is never reached
        NOT_ARMED.add("a mode-000 folder can be entered by this process (root or CAP_DAC_OVERRIDE): the --cwd that cannot be entered case did not run")
    else:
        code, so, se, d = run(["@toy-b", "hi", "--cwd", shut])
        want("4: a --cwd that cannot be entered: exit 2, one line that says so, no traceback",
             (code, d, len(se.strip().splitlines()), "cannot enter --cwd" in se, "Traceback" in se), (2, None, 1, True, False))
    os.chmod(shut, 0o700)
    code, so, se, d = run(["@toy-b", "hi", "--cwd", os.path.join(w.root, "nothing-here")])
    want("4: a --cwd that is no folder: exit 2", (code, d, "--cwd" in se), (2, None, True))

    # 5 the same profile flags as plasma start, and no wider permissions.
    code, _, _, started = plasma("start", ["@toy-b", "-p", "hi"])
    start_settings, start_mcp = (started["argv"][started["argv"].index(f) + 1] for f in ("--settings", "--mcp-config"))
    start_files = (read(start_settings), read(start_mcp))
    start_flags = started["argv"][:started["argv"].index("--session-id")]  # what plasma start gave claude before its own session id and the test's `-p hi`
    code, so, se, d = run(["@toy-b", "do the thing"])
    argv = d and d["argv"]
    child_files = (read(flag(argv, "--settings")), read(flag(argv, "--mcp-config")))
    sid = argv and flag(argv, "--session-id")
    want("5: the child gets the profile flags plasma start gives, in the same order", argv and argv[:len(start_flags)], start_flags)
    want("5: its settings and servers files are plasma start's, byte for byte, and are not empty", (child_files == start_files, all(child_files)), (True, True))
    # an equality, not a list of names: before it, `--add-dir /`, `--tools default` and `--permission-mode=bypassPermissions` added to the
    # child passed ("0 fail lines" for each, found by the review)
    want("5: no wider permissions: the child's argv is exactly plasma start's flags plus the session, model and output flags", argv,
         start_flags + ["--session-id", sid, "--model", "sonnet", "--output-format", "json", "-p"])
    want("5: the profile's own permissions are in --settings", json.loads(child_files[0] or "{}").get("permissions"), {"allow": ["Read"]})
    code, so, se, d = run(["@toy-b", "do the thing", "--permission-mode", "plan"])
    want("5: --permission-mode plan is passed when asked, and nothing else changes", d and d["argv"],
         start_flags + ["--session-id", d and flag(d["argv"], "--session-id"), "--model", "sonnet", "--permission-mode", "plan", "--output-format", "json", "-p"])
    code, so, se, d = run(["@code", "do the thing"])
    want("5: the default label: no profile flags, the model still passed", d and ([f for f in ("--settings", "--mcp-config") if f in d["argv"]], flag(d["argv"], "--model")),
         ([], "sonnet"))

    # 6 the session record.
    before = set(records())
    code, so, se, d = run(["@toy-b", "do the thing"], extra=dict(CLAUDE_CODE_SESSION_ID="outer-session-7"))
    sid = d and flag(d["argv"], "--session-id")
    try:
        uuid.UUID(sid)
        valid = True
    except (ValueError, TypeError, AttributeError):
        valid = False
    want("6: the child gets a --session-id that is a uuid", valid, True)
    rec = json.loads(read(os.path.join(state, "profile-sessions", "%s.json" % sid)) or "null")
    want("6: the record: profile, project, print, a launcher pid", rec and (rec["profile"], rec["project"], rec.get("print"), isinstance(rec["launcher_pid"], int)),
         ("toy-b", "multi", True, True))
    want("6: the record names the parent session", rec and rec.get("parent"), "outer-session-7")
    want("6: the record's launcher is the pid the child is told it runs under", rec and d and rec["launcher_pid"], d and int(d["env"].get("PLASMA_LAUNCHER_PID", 0)))
    if os.name != "nt":  # the Windows fake runs behind a .cmd, so its parent is cmd.exe
        want("6: the record's launcher is the child's parent", rec and d and rec["launcher_pid"], d and d["ppid"])
    code, so, se, d = run(["@toy-b", "do the thing"])
    rec = json.loads(read(os.path.join(state, "profile-sessions", "%s.json" % (d and flag(d["argv"], "--session-id")))) or "null")
    want("6: with no outer session there is no parent", rec and "parent" in rec, False)
    want("6: each run writes one record", len(set(records()) - before), 2)

    # 7 the prompt: stdin, verbatim, no shell.
    sentinel = os.path.join(w.root, "pwned")
    prompt = SENTINEL_PROMPT.format(sentinel=sentinel)
    code, so, se, d = run(["@toy-b", prompt])
    want("7: the prompt arrives on stdin, verbatim, and not in argv", d and (d["stdin"], any("touch" in a or "line one" in a for a in d["argv"])), (prompt, False))
    want("7: no shell ran what the prompt says", os.path.exists(sentinel), False)
    code, so, se, d = run(["@toy-b", "--", "--help me, I start with dashes"])
    want("7: a prompt that starts with dashes is a prompt, not a flag", d and (d["stdin"], "--help" in " ".join(d["argv"])), ("--help me, I start with dashes", False))
    code, so, se, d = run(["@toy-b", "-1 is a number"])
    want("7: a prompt with a dash and a space is a prompt", (code, d and d["stdin"]), (0, "-1 is a number"))

    # 8 --cwd.
    code, so, se, d = run(["@toy-b", "hi", "--cwd", multi], cwd=home)
    want("8: --cwd: the child runs there and the project is that folder's", (code, d and d["cwd"], d and d["env"].get("PLASMA_PROJECT")), (0, os.path.realpath(multi), "multi"))
    code, so, se, d = run(["@toy-b", "hi"])
    want("8: without --cwd the child runs in the current folder", d and d["cwd"], os.path.realpath(multi))

    # 9 the environment.
    code, so, se, d = run(["@toy-b", "hi"], extra=dict(PLASMA_SESSION="outer-plasma-session", PLASMA_LAUNCHER_PID="1"))
    sid = d and flag(d["argv"], "--session-id")
    want("9: PLASMA_PROFILE and PLASMA_PROJECT reach the child", d and (d["env"].get("PLASMA_PROFILE"), d["env"].get("PLASMA_PROJECT")), ("toy-b", "multi"))
    want("9: the child's PLASMA_SESSION is its own, not the caller's (a `plasma switch` in it must not restart the caller)",
         d and (d["env"].get("PLASMA_SESSION"), d["env"].get("PLASMA_LAUNCHER_PID") != "1"), (sid, True))
    switch_dir = os.path.join(state, "profile-switch")
    # the record's launcher is plasma run, dead by now: the test makes it its own pid, so that the refusal can only be the -p one
    # (before, the case passed on "not a session started by plasma start" and the mutant `print_mode=False` failed only case 6)
    rec_path = os.path.join(state, "profile-sessions", "%s.json" % sid)
    rec = json.loads(read(rec_path) or "{}")
    rec["launcher_pid"] = os.getpid()
    with open(rec_path, "w") as fh:
        json.dump(rec, fh)
    code, so, se, d = plasma("switch", ["@list"], cwd=multi, extra=dict(PLASMA_SESSION=sid or "none", PLASMA_LAUNCHER_PID=str(os.getpid())))
    want("9: plasma switch in a finished plasma run session is refused because it was started with -p, and writes no request",
         (code, "started with -p" in se, os.path.isdir(switch_dir) and os.listdir(switch_dir)), (2, True, False))

    # 11 what the caller may ask: a refusal is exit 2 with one line, the child not run, nothing written.
    before = tree()
    for label, p in (("a Latin-1 byte", "caf\udce9"), ("a stray 0xff", "a\udcffb")) if os.name != "nt" else ():  # argv bytes that are no UTF-8, as python decodes them; Windows argv is UTF-16: no such byte
        code, so, se, d = run(["@toy-b", p])
        want("11: a prompt that is not UTF-8 (%s): exit 2, one line, the child not run, nothing written, no traceback" % label,
             (code, d, tree() == before, len(se.strip().splitlines()), "Traceback" in se), (2, None, True, 1, False))
    for mode in ("bypassPermissions", "auto", "Plan", "", "plan,default"):
        code, so, se, d = run(["@toy-b", "hi", "--permission-mode", mode])
        want("11: --permission-mode %r: exit 2, one line naming the accepted values, the child not run, nothing written" % mode,
             (code, d, tree() == before, len(se.strip().splitlines()), all(m in se for m in ("default", "plan", "acceptEdits", "dontAsk"))),
             (2, None, True, 1, True))
    code, so, se, d = run(["@toy-b", "hi", "--permission-mode=bypassPermissions"])
    want("11: --permission-mode=bypassPermissions in one token is refused too", (code, d), (2, None))
    for mode in ("default", "plan", "acceptEdits", "dontAsk"):
        code, so, se, d = run(["@toy-b", "hi", "--permission-mode", mode])
        want("11: --permission-mode %s is passed once" % mode, (code, d and [a for a in d["argv"] if a == "--permission-mode"], d and flag(d["argv"], "--permission-mode")),
             (0, ["--permission-mode"], mode))
    before = tree()
    for model in ("", "  "):
        code, so, se, d = run(["@toy-b", "hi", "--model", model])
        want("11: an empty --model %r: exit 2, one line, the child not run, nothing written" % model,
             (code, d, tree() == before, len(se.strip().splitlines())), (2, None, True, 1))
    code, so, se, d = run(["@toy-b", "hi"])
    want("11: the child's PLASMA_RUN_DEPTH is 1 when the caller has none", d and d["env"].get("PLASMA_RUN_DEPTH"), "1")
    code, so, se, d = run(["@toy-b", "hi"], extra=dict(PLASMA_RUN_DEPTH="1"))
    want("11: a child of plasma run may call plasma run once more: it runs, and its own child has PLASMA_RUN_DEPTH 2",
         (code, d and d["env"].get("PLASMA_RUN_DEPTH")), (0, "2"))
    before = tree()
    for depth in ("2", "3", "x", "-1", "", "9" * 5000):  # 5000 digits pass isdigit() and make int() raise at CPython's conversion limit
        code, so, se, d = run(["@toy-b", "hi"], extra=dict(PLASMA_RUN_DEPTH=depth))
        want("11: PLASMA_RUN_DEPTH=%r: refused, exit 2, one line naming PLASMA_RUN_DEPTH, the child not run, nothing written" % depth[:12],
             (code, d, tree() == before, len(se.strip().splitlines()), "PLASMA_RUN_DEPTH" in se), (2, None, True, 1, True))
    return failures


def main():
    try:
        failures = cases()
        if failures:
            print("\n".join(failures))
            return 1
        print("ok: run")
        if NOT_ARMED:
            print("NOT RUN, NOT ARMED: " + "; ".join(sorted(NOT_ARMED)))
            return 77
        return 0
    finally:
        sandbox.cleanup()


if __name__ == "__main__":
    sys.exit(main())
