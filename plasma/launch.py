"""plasma start: claude started for one kind of session.

plasma start NAME [ARGS...]  claude started with the environment a named launcher declares in config/plasma.json
(`launchers`: {name: {"env": {VAR: value}}}). On POSIX the process is replaced (os.execvpe), so the terminal that ran it holds
claude and nothing of plasma stays behind; on Windows, which has no exec (os.execvpe there starts a new process and ends this one at
once), claude runs as a child that the launcher waits on and whose exit code is its own.

plasma start @NAME [--dry-run] [ARGS...]  claude started in the project of the current directory with its session profile
NAME (plasma/profiles.py), through per-process flags and no shared file: `--settings` carries the skills, plugins,
permissions and env of the profile, `--strict-mcp-config --mcp-config` its servers, `--append-system-prompt-file` the definition's instructions when it has any (a third
file, so the text is never in argv), and a new session gets `--session-id` and
a record (profiles.session_record). Nothing of the project is written and neither is ~/.claude.json, so two sessions of one
project can run two profiles at once. Both files are state under lib.STATE, regenerated at every start (the servers' file
holds resolved secrets, so both are 0600). ARGS may not carry --settings, --mcp-config, --strict-mcp-config or --append-system-prompt-file: the profile sets them
(the last --settings would win and replace the profile). claude runs as a child and its exit code is ours. `plasma start @` lists the
project's profiles.

plasma switch @NAME  inside a session started by `plasma start @A`: the profile of that session becomes NAME. It writes a request
(profiles.write_switch) and nothing else; the launcher that is claude's parent sees it while claude runs, ends its own child with
TERM (claude leaves a whole transcript, measured in 4.3 U0), and starts `claude --resume <id>` with NAME's flags, so the
conversation goes on with the new skills, plugins and servers. It signals nobody: a `plasma switch` outside such a session, or
whose launcher is gone, has nobody to restart claude: it opens a new terminal that runs `plasma start @NAME --resume ID --fork-session`
(ID is CLAUDE_CODE_SESSION_ID; `profiles.terminal` of config/plasma.json is the command that opens it: `xdg-terminal-exec`, or `wt -d .` on Windows, when it names none) and leaves the old session open, or
refuses with the command to run by hand when there is no id, no terminal, or a terminal program that ends at once with an error. That fork
is a session of ours like any other (its own record, under an id plasma picks and passes as `--session-id`), so a `plasma switch` inside it
restarts it in place. One that was started with -p (a relaunch would come back
interactive) refuses. Nothing is killed in any of them. The relaunch
carries the profile's flags, the options of CARRY_VALUE and CARRY_BOOL the session was started with, and `--resume`; a prompt is
never sent again, and any other argument is named on the launcher's line. A TERM or HUP to the launcher while a switch is being
honoured ends the session. A session can be switched when it is a new one (`plasma start @A`, the id is ours), a fork of `--resume ID`
(`--fork-session`: an id of ours too) or `--resume ID` of a uuid (the record goes under that id); `-c`, a title or a bare `--resume` have no id we know, and `plasma switch` refuses them.
`plasma switch` alone lists the profiles, the current one marked."""
import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import uuid

from plasma import adapters, lib, mcp, plugins, profiles, skills, sysutil

# claude's own flags that mean the session is not a new one, or already has the id the user chose: no `--session-id` of ours.
NOT_NEW = ("-r", "--resume", "-c", "--continue", "--session-id", "--from-pr")
PROFILE_FLAGS = ("--settings", "--mcp-config", "--strict-mcp-config", "--append-system-prompt-file")  # the flags a profile start sets itself
# What a relaunch repeats of the arguments the session was started with: an allowlist, not a parser of claude's command line. A prompt,
# -p and the session flags are never repeated; every other flag is named on the launcher's line. --add-dir takes every value up to
# the next flag, as claude's own parser does, and so do the tool lists: dropping a restriction would fail open.
VARIADIC = ("--add-dir", "--allowedTools", "--allowed-tools", "--disallowedTools", "--disallowed-tools")
# The user's own system-prompt flags too: a relaunch rebuilds the prompt from its flags (--system-prompt-snapshot off), so one left
# behind would be gone from what the model is told.
CARRY_VALUE = ("--model", "--permission-mode", "--effort", "--append-system-prompt", "--system-prompt", "--system-prompt-file") + VARIADIC
CARRY_BOOL = ("--dangerously-skip-permissions",)
PRINT_FLAGS = ("-p", "--print")
RESUME_FLAGS = ("-r", "--resume")  # the relaunch has its own --resume: the one the user gave is neither repeated nor named as dropped
POLL = 0.25  # seconds between two looks at the switch request while claude runs
AT_ONCE = 10  # seconds within which a claude that failed is asked whether it runs at all
KILL_AFTER = 15  # seconds a claude asked to end by a switch has before it is killed
SESSION_ID = "NEW-SESSION-UUID"  # what --dry-run prints where a start puts a fresh uuid4


def _launchers(doc):
    """The validated `launchers` table, or the message of the first thing wrong, naming its key."""
    table = doc.get("launchers", {})
    if not isinstance(table, dict):
        return None, "launchers is %s, not an object" % type(table).__name__
    for name, launcher in table.items():
        if not isinstance(launcher, dict):
            return None, "launchers.%s is %s, not an object" % (name, type(launcher).__name__)
        for key in launcher:
            if key != "env":
                return None, "launchers.%s.%s: only env is known" % (name, key)
        env = launcher.get("env", {})
        if not isinstance(env, dict):
            return None, "launchers.%s.env is %s, not an object" % (name, type(env).__name__)
        for var, value in env.items():
            if not var or "=" in var or "\0" in var:
                return None, "launchers.%s.env: %r is not a variable name" % (name, var)
            if not isinstance(value, str) or "\0" in value:
                return None, "launchers.%s.env.%s is not a string" % (name, var)
    return table, None


def cannot_exec(who, claude, error):
    """The line, and exit 127, for a claude that is on PATH and cannot be started (a missing interpreter, no permission)."""
    print("! %s: cannot start %s: %s; fix the program named on its first line, or %s and run this again" % (
        who, claude, error.strerror or error, adapters.get("claude").install_hint()), file=sys.stderr)
    return 127


def say_dead(who, env):
    """The line for a claude that does not run in this folder, where the start runs it; nothing for one that does."""
    claude = adapters.get("claude").detect(env.get("PATH", os.defpath), os.curdir)
    if claude.level != "PASS":
        print("! %s: %s" % (who, claude.detail), file=sys.stderr)


def say_if_dead(who, code, began, env):
    """`code`, the exit code of a claude started at `began` (time.monotonic()). One that failed within AT_ONCE seconds may be no claude at all
    (the shim mise leaves behind): only then is it asked whether it runs, so a start that works waits for nothing."""
    if code and time.monotonic() - began < AT_ONCE:
        say_dead(who, env)
    return code


def _refuse(why, who="plasma start"):
    print("! %s: %s" % (who, why), file=sys.stderr)
    return 2


def new_session(args):
    """Whether claude, started with `args`, begins a session whose id we pick: not a resume, not a continue, and no id of the
    user's own. Flags after `--` are the prompt's text."""
    for arg in args:
        if arg == "--":
            break
        if arg in NOT_NEW or arg.startswith(tuple(f + "=" for f in NOT_NEW if f.startswith("--"))):
            return False
    return True


def gave_session_id(args):
    """Whether `args` carry a `--session-id` of the user's own (flags after `--` are the prompt's text)."""
    for arg in args:
        if arg == "--":
            break
        if arg == "--session-id" or arg.startswith("--session-id="):
            return True
    return False


def forks(args):
    """Whether `args` ask claude for a fork of the conversation they resume (`--fork-session`). Flags after `--` are the prompt's text."""
    for arg in args:
        if arg == "--":
            break
        if arg == "--fork-session":
            return True
    return False


def resumed_id(args):
    """The conversation `--resume ID` / `-r ID` / `--resume=ID` of `args` names when ID is a uuid, else None (a title, a search term, no
    value, or no resume at all: no id of ours to record). Flags after `--` are the prompt's text."""
    for i, arg in enumerate(args):
        if arg == "--":
            break
        value = arg.split("=", 1)[1] if arg.startswith("--resume=") else args[i + 1] if arg in RESUME_FLAGS and i + 1 < len(args) else None
        if value is not None:
            try:
                return str(uuid.UUID(value))
            except ValueError:
                return None
    return None


def carry_args(args):
    """(the arguments of `args` a relaunch repeats, the flags it drops and names, whether the session is a print one). A prompt (what
    follows `--`, or what no flag owns) is dropped without a word, since it would be sent again; so is -p, which `plasma switch` refuses."""
    kept, dropped, printing, i = [], [], False, 0
    while i < len(args) and args[i] != "--":
        arg = args[i]
        name = arg.split("=", 1)[0]
        i += 1
        if name in CARRY_VALUE:
            kept.append(arg)
            if "=" not in arg:
                if name in VARIADIC:
                    while i < len(args) and not args[i].startswith("-"):
                        kept.append(args[i])
                        i += 1
                elif i < len(args):
                    kept.append(args[i])
                    i += 1
        elif name in CARRY_BOOL:
            kept.append(arg)
        elif name in RESUME_FLAGS:
            i += 1 if "=" not in arg and i < len(args) else 0
        elif name in PRINT_FLAGS:
            printing = True
        elif name == "--fork-session":
            pass  # the fork is made once, at the start: a relaunch resumes the fork's own id, and says nothing of the flag
        elif arg.startswith("-"):
            dropped.append(name)
    return kept, dropped, printing


def _secret(value, secrets, errors, what):
    """`value` with a `${NAME}` replaced by the secret NAME (never printed by a caller), and whether it was one."""
    m = mcp.VARRE.match(value) if isinstance(value, str) else None
    if not m:
        return value, False
    got = secrets.get(m.group(1))
    if got in ("", None):
        errors.append("%s -> secret %s is EMPTY/missing" % (what, m.group(1)))
        return value, True
    return got, True


def session_files(project, prof, profile, lists):
    """(the --settings document, the --mcp-config document, the env keys whose value is a secret, [(server, its missing secrets)] left
    out as sync does, mcp.armed) of a profile's `lists` (profiles.resolve), or raises profiles.ProfileError saying what could not be
    resolved. Nothing is written."""
    ppath = prof["project_path"]
    keep = set(lists["skills_keep"])
    on_machine = skills.global_skills() | skills.neighbour_skills(ppath)
    own = set(skills.skill_dirs(os.path.join(ppath, ".claude", "skills")))
    # The profile's skills on, every other global (or neighbouring) skill off, the project's own left as they are: skillOverrides
    # merges by key with settings.local.json, so a skill left unnamed keeps what the project's file says and `on` beats it.
    overrides = {} if "*" in keep else {s: "off" for s in sorted(on_machine - own - keep)}
    overrides.update({s: "on" for s in sorted(keep - {"*"})})
    # enabledPlugins merges by key with settings.local.json (measured), so a plugin this file leaves unnamed keeps what the project's
    # file says: every plugin of the machine is named here, the profile's on and the rest off, and the profile's set is what holds.
    on = set(lists["plugins_keep"])
    on.update(pl.plugin for pl in plugins.plans(prof))  # the plugins the project lists are the project's, whatever the profile
    enabled = {p: p in on for p in skills.plugin_universe()}
    enabled.update({p: True for p in on})
    reg_doc = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"))
    registry = reg_doc.get("servers") if isinstance(reg_doc, dict) and isinstance(reg_doc.get("servers"), dict) else {}
    secrets = mcp.load_secrets()
    errors, servers, env, from_secrets = [], {}, {}, set()
    # A store that failed to load says nothing about one secret: nothing is left out on it, and each secret is an error below.
    wanted, left = mcp.armed(lists["servers"], registry, secrets) if mcp.secrets_loaded() else (lists["servers"], [])
    for name in wanted:
        if name not in registry:
            errors.append("server '%s' is not in config/mcp-registry.json" % name)
            continue
        servers[name] = mcp.resolved_server(name, registry[name], secrets, errors)
    for key, value in lists["env"].items():
        env[key], secret = _secret(value, secrets, errors, "env %s" % key)
        if secret:
            from_secrets.add(key)
    if errors:
        raise profiles.ProfileError("profile '%s' of project '%s': %s" % (profile, project, "; ".join(errors)))
    doc = {"skillOverrides": overrides, "enabledPlugins": enabled}
    perms = mcp.with_denied_tools({"permissions": lists["permissions"]}, lists["servers"], registry)["permissions"]
    if perms:
        doc["permissions"] = perms
    if env:
        doc["env"] = env
    return doc, {"mcpServers": servers}, from_secrets, left


def _describe(doc, from_secrets):
    """What a dry-run says of the --settings document: its lists by name, and the env keys without a secret's value."""
    on = sorted(s for s, v in doc["skillOverrides"].items() if v == "on")
    off = [s for s, v in doc["skillOverrides"].items() if v == "off"]
    plugins = sorted(p for p, v in doc["enabledPlugins"].items() if v)
    return ["skills on: %s; %d off" % (", ".join(on) or "none", len(off)),
            "plugins on: %s; %d off" % (", ".join(plugins) or "none", len(doc["enabledPlugins"]) - len(plugins)),
            "permissions: %s" % json.dumps(doc.get("permissions", {}), sort_keys=True),
            "env: %s" % (", ".join("%s%s" % (k, " (a secret)" if k in from_secrets else "=" + v) for k, v in sorted(doc.get("env", {}).items())) or "none")]


def _run(claude, argv, env, watch=None, stopped=None, headless=False, **popen):
    """claude as a child, to its end; the exit code it gave (128 + the signal when a signal ended it). Ctrl-C goes to the whole
    foreground group, so claude has it already and we stay; a TERM or HUP aimed at us is passed on, and noted in the list `stopped`
    (the caller's) so that it does not start claude again. With `watch`, called every
    POLL seconds: once it says True the child is sent TERM (and KILL after KILL_AFTER seconds, so a claude that ignores it cannot
    keep the loop from going on). `popen` (stdin, stdout, cwd) goes to Popen as it is.
    `headless` is `plasma run`'s: nobody is at a terminal, so the child gets a session of its own (a Ctrl-C reaches only us, once) and
    every signal, INT too, is passed on to its whole group; and the child ends when we do (sysutil.spawn_group), so that a `plasma run`
    killed by its caller leaves no claude running and billing behind it. Everything that differs between systems is sysutil's: the
    group, its signals and its death with us; on Windows a TERM or HUP aimed at us never arrives, and ending the child is a kill."""
    sys.stdout.flush()
    grouped = headless or sysutil.WINDOWS  # POSIX signals the child alone (its group is the terminal's); Windows ends a tree, whose root may be a .cmd
    child = sysutil.spawn_group([claude] + argv, die_with_parent=grouped, own_console=headless, env=env, **popen)

    def send(sig):
        if grouped:
            sysutil.signal_group(child, sig)
        else:
            try:
                child.send_signal(sig)
            except ProcessLookupError:
                pass  # already gone

    mark = []  # headless: when a TERM or HUP of ours was passed on to the child's group; the KILL timer starts then, as at the deadline

    def stop(sig, _):
        if stopped is not None:
            stopped.append(sig)
        if headless and not mark:
            mark.append(time.monotonic())
        send(sig)

    def hard_kill():
        if grouped:
            sysutil.kill_group(child)
        else:
            child.kill()
    handlers = {sig: stop for sig in sysutil.stop_signals()}  # TERM, and HUP where the system has one
    handlers[signal.SIGINT] = (lambda s, _: send(s)) if headless else (lambda *_: None)
    saved = {sig: signal.signal(sig, handler) for sig, handler in handlers.items()}
    try:
        ended = None  # when the child was asked to end
        while True:
            if ended is None and mark:
                ended = mark[0]
            try:
                code = child.wait(timeout=POLL if watch or headless else None)
                break
            except subprocess.TimeoutExpired:
                if ended is None and watch and watch():
                    ended = time.monotonic()
                    send(signal.SIGTERM)
                elif ended is not None and time.monotonic() - ended > KILL_AFTER:
                    hard_kill()
        if headless and ended is None and mark:
            ended = mark[0]  # a TERM that came as claude was ending
        # Claude's end is not the group's: a member that ignores TERM (a tool claude started) is killed KILL_AFTER after the ask, and
        # the wait is bounded, so a member nobody reaps (a zombie under a parent that never collects it) cannot hold us.
        killed = None
        while headless and ended is not None and sysutil.group_alive(child):
            now = time.monotonic()
            if now - ended > KILL_AFTER:
                hard_kill()
                killed = killed or now
                if now - killed > KILL_AFTER:
                    break
            time.sleep(0.05)
    finally:
        for sig, old in saved.items():
            signal.signal(sig, old)
    return 128 - code if code < 0 else code


def _target(who, text):
    """(project, project file, profile) that `@NAME` (text) names in the project of the current directory, or the exit code of the
    refusal that was printed. The profile is "" for a bare `@`. The reasons are `plasma start`'s, for `plasma switch` too."""
    try:
        profile = profiles.parse_at(text)
    except ValueError as e:
        return _refuse("%s; `plasma list @` lists the profiles of this project" % e, who)
    found = profiles.project_here(os.getcwd())
    if not found:
        return _refuse(profiles.not_a_project(os.getcwd()), who)
    project, prof = found
    if not profile:
        return project, prof, ""
    given = prof.get("profiles")
    if prof.get("frozen") or not isinstance(given, dict):
        return _refuse("project '%s' %s" % (project, profiles.none_reason(project, prof)), who)
    known = [given["default"]] + list(given["offered"])
    if profile not in known:
        return _refuse(profiles.unknown_profile(who, project, profile, given, ' "PROMPT"' if who == "plasma run" else ""), who)
    return project, prof, profile


def _flags(project, prof, profile):
    """(the claude flags of `profile`, the --settings document, the --mcp-config document, the env keys that are secrets, the two
    paths they go to, the instructions file as (path, text) or None), or raises profiles.ProfileError. The default label is the
    project file as it is: no flags, no documents. Nothing is written."""
    if profile == prof["profiles"]["default"]:
        return [], None, None, None, None, None, None
    lists = profiles.resolve(project, prof, profile)
    settings, mcp_file, from_secrets, left = session_files(project, prof, profile, lists)
    for s, names in left:
        print("plasma: server %s left out: %ssecret %s is EMPTY/missing in credentials/secrets.json" % (s, lib.NOT_ARMED, ", ".join(names)), file=sys.stderr)
    base = os.path.join(lib.STATE, "profile-settings", project)
    settings_path, mcp_path = os.path.join(base, profile + ".json"), os.path.join(base, profile + ".mcp.json")
    # The definition's instructions reach this session only, through a file: argv is readable by every local user (`ps`), has a
    # length limit, and a first line that starts with `-` would read as a flag. None, no flag and no file, as before the field.
    prompt = (os.path.join(base, profile + ".prompt.md"), lists["instructions"]) if lists["instructions"] else None
    told = ["--append-system-prompt-file", prompt[0]] if prompt else []
    # --mcp-config takes any number of values and would swallow a prompt that follows it: a flag with one value comes after.
    return (told + ["--strict-mcp-config", "--mcp-config", mcp_path, "--settings", settings_path], settings, mcp_file, from_secrets,
            settings_path, mcp_path, prompt)


def _write_files(settings, mcp_file, settings_path, mcp_path, prompt=None):
    """The session's files, each 0600 (the servers' file holds resolved secrets): settings and servers, and the instructions."""
    files = []
    if settings is not None:
        files += [(settings_path, json.dumps(settings, indent=2) + "\n"), (mcp_path, json.dumps(mcp_file, indent=2) + "\n")]
    if prompt:
        files.append((prompt[0], prompt[1] + "\n"))
    for path, text in files:
        lib.write_text(path, text, mode=0o600)


def _resume_id(req, sid):
    """The conversation a relaunch resumes: the one the request names when it is a uuid (claude gave a new one after /clear), else
    the session's own. A value that is not an id never reaches claude's command line."""
    try:
        return str(uuid.UUID(str(req.get("resume"))))
    except ValueError:
        return sid


def _session(claude, argv, env, sid, project, profile, flags, carry=(), dropped=()):
    """claude for session `sid` under launcher `os.getpid()`, started again, resumed and with the flags of the other profile, for as
    long as a switch request of this launcher is there when claude ends; then its exit code. A request is taken (deleted) whether it
    is honoured or not; the one the watch accepted while claude ran is the one honoured, whatever its age by the time claude has ended.
    The profile is looked up in the project file as it is now, not as it was at the start. Whatever fails while a switch is honoured
    (the profile is gone, a server is not in the registry, a file cannot be written) the line says so and claude comes back with the
    profile it had, resumed: the terminal is never left without claude. Every pass needs a request
    of its own, which only `plasma switch` or a hand writes, so this ends with the first claude that ends without one, or when the launcher itself was told to stop (TERM, HUP): a claude
    that was ended for a switch is then not started again. `carry` is repeated at every relaunch; `dropped` is named."""
    me = os.getpid()
    note = "; not carried over: %s" % ", ".join(dropped) if dropped else ""
    stopped = []
    while True:
        seen = []  # what the watch accepted

        def watch():
            req = profiles.pending_switch(sid, me)
            if req:
                seen.append(req)
            return bool(req)

        code = _run(claude, argv, env, watch=watch, stopped=stopped)
        taken = profiles.take_switch(sid, me)  # deletes the file; its age is judged at the watch's look, not again now
        req = seen[0] if seen else taken
        if not req or stopped:
            return code
        target = req["to"]
        try:
            now = lib.projects().get(project) or {}
            given = now.get("profiles")
            if now.get("frozen") or not isinstance(given, dict) or target not in [given.get("default")] + list(given.get("offered") or []):
                raise profiles.ProfileError("project '%s' has no profile '%s'" % (project, target))
            new_flags, settings, mcp_file, _, settings_path, mcp_path, prompt = _flags(project, now, target)
            _write_files(settings, mcp_file, settings_path, mcp_path, prompt)
            rec = profiles.read_session(sid) or profiles.session_record(profile, project, me)
            rec.update(profile=target, at=round(time.time(), 3))
            profiles.write_session(sid, rec)
        except Exception as e:  # not only ProfileError and OSError: whatever it is, claude is started again
            why = e if isinstance(e, profiles.ProfileError) else getattr(e, "strerror", None) or "%s: %s" % (type(e).__name__, e)
            print("plasma: cannot switch to @%s (%s); claude comes back with @%s%s; fix that, then run `plasma switch @%s` again" % (
                target, why, profile, note, target), file=sys.stderr)
        else:
            print("plasma: profile %s \u2192 %s%s" % (profile, target, note))
            profile, flags = target, new_flags
            env = dict(env, PLASMA_PROFILE=profile)
        # claude reuses the system prompt a conversation recorded at its first request, on every resume: without this, a profile's
        # instructions would not follow the switch (nor the old one's go) until compaction, and A -> B -> C would bring A's back.
        argv = flags + ["--system-prompt-snapshot", "off"] + list(carry) + ["--resume", _resume_id(req, sid)]


def session_env(profile, project, sid):
    """The environment of a session `plasma start @NAME` or `plasma run @NAME` starts: ours plus PLASMA_PROFILE and PLASMA_PROJECT. The session
    the launcher can switch is its id and its own pid; a start with no id of ours (-c, a title, the picker) has no record and so cannot
    be switched, and must not carry the ones of an outer session it was started from."""
    env = dict(os.environ, PLASMA_PROFILE=profile, PLASMA_PROJECT=project)
    for var in ("PLASMA_SESSION", "PLASMA_LAUNCHER_PID"):
        env.pop(var, None)
    if sid:
        env.update(PLASMA_SESSION=sid, PLASMA_LAUNCHER_PID=str(os.getpid()))
    return env


def _profile(a):
    """plasma start @NAME [--dry-run] [ARGS...]."""
    args, dry = list(a.args), a.dry_run
    if args and args[0] == "--dry-run":
        dry, args = True, args[1:]
    found = _target("plasma start", a.name)
    if isinstance(found, int):
        return found
    project, prof, profile = found
    if not profile:
        return profiles.cmd_list(argparse.Namespace(target="@", json=False, names=False, session=None))
    given = prof["profiles"]
    settings = mcp_file = from_secrets = settings_path = mcp_path = prompt = None
    flags = []
    if profile != given["default"]:  # the default is the project file as it is: claude with no profile flags
        # Two --settings: claude keeps the last, so the user's would silently replace the profile while PLASMA_PROFILE says it is on.
        # Every position is checked, `--` included: whether claude reads a flag after it as one is not ours to bet on.
        for arg in args:
            if arg.split("=", 1)[0] in PROFILE_FLAGS:
                return _refuse("%s is set by the profile: a profile start refuses it in ARGS; run `plasma start @%s` without it" % (
                    arg.split("=", 1)[0], profile))
        try:
            flags, settings, mcp_file, from_secrets, settings_path, mcp_path, prompt = _flags(project, prof, profile)
        except profiles.ProfileError as e:
            return _refuse(str(e) + profiles.doctor_hint(project))
    fresh, resumes = new_session(args), resumed_id(args)
    # A fork of `--resume ID` is a session of ours under an id we pick (`--session-id NEW` goes with `--fork-session`: measured, claude
    # starts it and runs it under NEW; the original's record is not touched). A fork of what has no id we know (-c, a title), or one the
    # user gave an id of their own, has no record: the id claude gives it is not ours to know.
    forked = not fresh and forks(args) and resumes is not None and not gave_session_id(args)
    own = fresh or forked  # the session's id is one we pick and pass
    sid = str(uuid.uuid4()) if own else None if forks(args) else resumes  # the id of a session we can switch: ours, or the one `--resume` names
    env = session_env(profile, project, sid)
    claude = sysutil.which("claude", env.get("PATH", os.defpath))
    if not claude:
        print(profiles.claude_missing("plasma start"), file=sys.stderr)
        return 127
    # A resume or continue rebuilds the system prompt from this start's flags: the recorded one may hold another profile's instructions.
    snap = [] if fresh else ["--system-prompt-snapshot", "off"]
    argv = flags + snap + (["--session-id", sid] if own else []) + args
    carry, dropped, printing = carry_args(args)
    record = profiles.session_record(profile, project, os.getpid(), print_mode=printing) if sid else None
    if dry:
        print("plasma start @%s: a dry run, nothing is written and claude is not started" % profile)
        print("project      %s (%s)" % (project, prof["project_path"]))
        print("claude       %s" % claude)
        print("arguments    %s" % " ".join(SESSION_ID if own and x == sid else shlex.quote(x) for x in argv))
        print("environment  PLASMA_PROFILE=%s PLASMA_PROJECT=%s%s (added to this shell's)" % (
            profile, project, " PLASMA_SESSION=%s PLASMA_LAUNCHER_PID=(this launcher's pid)" % (SESSION_ID if own else sid) if sid else ""))
        print("would write")
        if settings is not None:
            print("  %s  (--settings)" % settings_path)
            for line in _describe(settings, from_secrets):
                print("      %s" % line)
            print("  %s  (--mcp-config: %s)" % (mcp_path, ", ".join(mcp_file["mcpServers"]) or "no server"))
        if prompt:
            print("  %s  (--append-system-prompt-file: %d line(s) of instructions)" % (prompt[0], len(prompt[1].split("\n"))))
        if record:
            print("  %s  (the session record; the id is %s)" % (profiles.session_path(SESSION_ID if own else sid),
                                                              "a new uuid4" if own else "the one of --resume"))
        else:
            print("  no session record: this session is %s" % ("a fork with no id of ours to pick" if forks(args)
                  else "continued, resumed by a title or has an id of the user's"))
        return 0
    try:
        _write_files(settings, mcp_file, settings_path, mcp_path, prompt)
        if record:
            profiles.write_session(sid, record)
    except lib.StoreRefused as e:  # a PermissionError, so before OSError: the guard's own words, not "the folder has to be writable"
        return _refuse(str(e))
    except OSError as e:
        return _refuse("cannot write the session's files under %s: %s%s" % (lib.STATE, e.strerror or e, profiles.state_hint()))
    began = time.monotonic()
    try:
        code = _session(claude, argv, env, sid, project, profile, flags, carry, dropped) if record else _run(claude, argv, env)
        return say_if_dead("plasma start", code, began, env)
    except OSError as e:  # claude passed `which` and still cannot start (a missing interpreter): the record says a session that never was
        if record:
            profiles.drop_session(sid)
        return cannot_exec("plasma start", claude, e)


def _launcher_above(sid):
    """The record of session `sid` when this process runs inside it: the id and the launcher's pid are in the environment plasma start
    gave claude, they match the record, and that launcher is alive; else None. Whatever is wrong here, nothing is signalled."""
    rec = profiles.read_session(sid)
    pid = rec.get("launcher_pid") if rec else None
    if not isinstance(pid, int) or os.environ.get("PLASMA_LAUNCHER_PID") != str(pid):
        return None
    return rec if sysutil.pid_alive(pid) else None


def switch(a):
    """plasma switch [@NAME]: the session this runs in changes to profile NAME; with no NAME (or a bare @) the profiles are listed, the
    current one marked. Exit 0 requested (or already on it, or a terminal opened: _fork_in_terminal), 2 refused with one line saying why
    and the command that fixes it."""
    who = "plasma switch"
    found = _target(who, a.target or "@")
    if isinstance(found, int):
        return found
    project, prof, profile = found
    if not profile:
        return profiles.cmd_list(argparse.Namespace(target="@", json=False, names=False, session=None))
    sid = os.environ.get("PLASMA_SESSION")
    rec = _launcher_above(sid)
    if rec is None:
        return _fork_in_terminal(who, project, prof, profile)
    if rec.get("project") != project:
        where = (lib.projects().get(rec.get("project")) or {}).get("project_path")
        return _refuse("this session belongs to project '%s', not to '%s': run `plasma switch @%s` from there%s" % (
            rec.get("project"), project, profile, " (cd %s)" % shlex.quote(where) if where else ""), who)
    if rec.get("print"):
        return _refuse("this session was started with -p: a relaunch would come back interactive, so it cannot be switched; "
                       "`plasma run @%s \"PROMPT\"` starts a new headless session with that profile" % profile, who)
    if rec.get("profile") == profile:
        print("plasma switch: already on @%s, nothing to do" % profile)
        return 0
    try:
        _flags(project, prof, profile)  # a profile that cannot be built now would leave the relaunch without it
    except profiles.ProfileError as e:
        return _refuse(str(e) + profiles.doctor_hint(project), who)
    try:
        profiles.write_switch(sid, profile, rec["launcher_pid"], _resume_id({"resume": os.environ.get("CLAUDE_CODE_SESSION_ID")}, sid))
    except lib.StoreRefused as e:
        return _refuse(str(e), who)
    except OSError as e:
        return _refuse("cannot write the request under %s: %s%s" % (lib.STATE, e.strerror or e, profiles.state_hint()), who)
    print("plasma switch: @%s requested; claude restarts in a moment and resumes this conversation" % profile)
    return 0


# What a new terminal must not inherit from the session that opens it: the variables that say whose session it is or connect to it (its
# id, its pid, its message socket and token), so that the new claude is nobody's child and cannot speak as that session. The last two
# are plasma start's own; the rest are Claude Code's, set in the environment of a Bash tool call (an Orca session's
# holds all of them). Not listed, because a fresh claude needs it: CLAUDE_CONFIG_DIR, and the login (CLAUDE_CODE_OAUTH_TOKEN).
SESSION_VARS = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_PID", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_CHILD_SESSION",
                "CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS", "CLAUDE_AGENT_SDK_VERSION", "CLAUDE_CODE_MESSAGING_SOCKET",
                "CLAUDE_CODE_MESSAGING_TOKEN", "PLASMA_SESSION", "PLASMA_LAUNCHER_PID")
TERMINAL_LINUX = ("xdg-terminal-exec",)  # profiles.terminal when config/plasma.json names none
TERMINAL_WINDOWS = ("wt", "-d", ".")  # Windows Terminal starts in its profile's folder (%USERPROFILE%), not its caller's: -d says the folder, which is the cwd it is started in
TERMINAL_LOOK = 1.5  # seconds `plasma switch` watches the new terminal's program: one that ends in that time with an error did not open


def _terminal():
    """(the words of the command that opens a terminal, None), or (None, why not). They are `profiles.terminal` of config/plasma.json
    (a list of words, `xdg-terminal-exec` by default, `wt -d .` on Windows), the program looked up on this process's PATH."""
    default = list(TERMINAL_WINDOWS if sysutil.WINDOWS else TERMINAL_LINUX)
    table = lib.settings().get("profiles", {})
    words = table.get("terminal", default) if isinstance(table, dict) else None
    if not (isinstance(words, list) and words and all(isinstance(w, str) and w and "\0" not in w for w in words)):
        return None, ("profiles.terminal of config/plasma.json is not a list of words (the default is %s): "
                      "set it to the command that opens a terminal, for example %s" % (json.dumps(default), json.dumps(default)))
    program = sysutil.which(words[0], os.environ.get("PATH", os.defpath))
    if not program:
        return None, "the terminal `%s` (profiles.terminal of config/plasma.json) is not on PATH: set it to the command that opens one" % words[0]
    return [program] + words[1:], None


def _fork_in_terminal(who, project, prof, profile):
    """`plasma switch @NAME` in a session no `plasma start` launched: nobody can restart claude, so a new terminal runs `plasma start @NAME
    --resume ID --fork-session` (a copy of this conversation under an id of its own, measured in 4.3 U0: the original transcript is not
    touched) and this session stays open. ID is CLAUDE_CODE_SESSION_ID, which Claude Code sets in a Bash tool call's environment.
    Nothing is signalled and nothing is written for the old session. The terminal is started detached, in this
    folder, never through a shell, and opens normally: it is a window the owner has to see. It is watched for TERMINAL_LOOK seconds,
    no longer: exit 0 once it was started and has not failed, 2 refused (also when its program ended at once with an error)."""
    try:
        sid = str(uuid.UUID(os.environ.get("CLAUDE_CODE_SESSION_ID") or ""))
    except ValueError:
        return _refuse("this is not a session started by `plasma start @NAME` (it has no launcher to restart claude) and its id "
                       "(CLAUDE_CODE_SESSION_ID) is not in the environment, so it cannot be forked into a new terminal: "
                       "run `plasma start @%s` in a terminal" % profile, who)
    again = "plasma start @%s --resume %s --fork-session" % (profile, sid)
    try:
        _flags(project, prof, profile)  # a terminal that opens on a refusal is worse than no terminal
    except profiles.ProfileError as e:
        return _refuse(str(e) + profiles.doctor_hint(project), who)
    words, why = _terminal()
    if why:
        return _refuse("%s; or run `%s` in a terminal" % (why, again), who)
    env = {k: v for k, v in os.environ.items() if k not in SESSION_VARS}
    argv = words + [sys.executable, os.path.join(lib.ROOT, "bin", "plasma"), "start", "@" + profile, "--resume", sid, "--fork-session"]
    try:
        child = sysutil.spawn_detached(argv, cwd=os.getcwd(), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        return _refuse("cannot open the terminal %s: %s; run `%s` in a terminal" % (words[0], e.strerror or e, again), who)
    # A short look, never a wait for the window: a terminal program that ends in it with an error opened nothing. One that ends with 0
    # may have handed the window to a terminal that was already running, which plasma cannot see; one still running opened.
    try:
        code = child.wait(timeout=TERMINAL_LOOK)
    except subprocess.TimeoutExpired:
        code = None
    if code:
        return _refuse("the terminal %s ended at once with exit code %d, so no window opened; run `%s` in a terminal" % (words[0], code, again), who)
    print("plasma switch: this session has no launcher to restart claude, so @%s opens in a new terminal as a fork of this conversation "
          "(`%s`)%s; this session stays open as it is" % (
              profile, again, "; the terminal command ended at once with exit 0, as one that hands over to a running terminal does, and plasma "
              "cannot see the window" if code == 0 else ""))
    return 0


def cmd(a):
    if a.name and a.name.startswith("@"):
        return _profile(a)
    if a.dry_run:
        return _refuse("--dry-run is for a profile: plasma start @NAME --dry-run")
    table, bad = _launchers(lib.settings())
    if bad:
        return _refuse("%s; fix `launchers` in config/plasma.json (each launcher is {\"env\": {NAME: value}}), then `plasma start` lists them" % bad)
    if not a.name:
        if not table:
            print("no launchers (add one under `launchers` in config/plasma.json)")
        for name, launcher in sorted(table.items()):
            print("%s  %s" % (name, " ".join(sorted(launcher.get("env", {}))) or "(no env)"))
        return 0
    if a.name not in table:
        print("! plasma start: unknown launcher %r (known: %s); `plasma start` lists them, `plasma list @` lists the profiles of this project" % (
            a.name, ", ".join(sorted(table)) or "none"), file=sys.stderr)
        return 2
    env = dict(os.environ, **table[a.name].get("env", {}))
    # not a session of a profile launcher, so not the switchable one it may run inside: a `plasma switch` from here would restart that one
    for var in ("PLASMA_SESSION", "PLASMA_LAUNCHER_PID"):
        env.pop(var, None)
    claude = sysutil.which("claude", env.get("PATH", os.defpath))
    if not claude:
        print(profiles.claude_missing("plasma start"), file=sys.stderr)
        return 127
    sys.stdout.flush()
    try:
        if sysutil.WINDOWS:  # os.execvpe there starts a new process and ends this one at once, so the terminal gets its prompt back under a running claude
            began = time.monotonic()
            return say_if_dead("plasma start", _run(claude, list(a.args), env), began, env)
        if os.path.basename(os.path.realpath(claude)) == "mise":  # asked before: there is no after an exec, and only a shim, since asking slows the start
            say_dead("plasma start", env)
        os.execvpe(claude, ["claude"] + a.args, env)
    except OSError as e:
        return cannot_exec("plasma start", claude, e)
