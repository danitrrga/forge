"""Read and write the Linear issues of this project: fwx linear [--project NAME] {list|list --waiting|comment|label|close|new} ...

  list --label L [--json]       the issues of the project with the neutral label L (state with its type, labels, updatedAt)
  list --phase V [--json]       the issues of the project in phase V (`v2/14`, or `to-place`): its discuss and planning list them
  list --waiting [--json]       the issues waiting for the owner, and how many; --json is {"count": N, "issues": [...]}
  list --open [--json]          the open issues of the project, labelled or not: state type not completed, canceled or duplicate
  comment ISSUE --kind K        stdin is the body; the comment starts with `<!-- fwx:K -->`; a repeat creates nothing
  label ISSUE +L -L ...         add and remove neutral labels (never `factory` or `review` off, never a label that is not ours);
                                a phase is `+phase:v2-14` or `+phase:to-place`: one per issue, a new one replaces the old, and
                                v2-14 must be a phase folder of .fwx/milestones (to-place, "place it at the next planning", always passes)
  close ISSUE                   move the issue to its team's completed state; --canceled to a canceled one, --duplicate-of KEY
                                by a duplicate relation to KEY (Linear then closes it into the team's Duplicate state); one line, `already closed` is a no-op
  project ensure NAME           make the Linear project NAME in the team `linear.team` of .claude/fwx.json (a team key) when Linear has
                                none by that name; `exists` and no change when it has: what `forge project add` runs for a new project
  new --template T [--phase V]  stdin is JSON: one issue {title, context, expected, ...} or a list of them; the keys are
                                the ones lib/fwx/linear.py lists in FIELDS plus `title`, `labels` and `phase`, and an issue gets
                                exactly the neutral labels it names (none if it names none: `factory` is set apart); `--phase V`
                                (`v2/14` or `to-place`) is the phase of every issue with no `phase` field of its own

The project is `project.linear_project` of .claude/fwx.json; `--project` is needed only without it, and with it must say
the same. The key is `LINEAR_API_KEY` in the environment. `FWX_LINEAR_ENDPOINT` points the client at a fake server and
is accepted only on 127.0.0.1 (the client refuses any other address, so the key never leaves for one).

Exit 0 done, 2 usage or refusal (another project's issue, a label that is not ours, an unknown template, a project not
named), 1 any other failure (Linear unreachable or refusing). Without `LINEAR_API_KEY`: `LINEAR_API_KEY is not set: <fix>`,
exit 2, no request.
"""
import json
import os
import sys

from fwx import config, linear, state

USAGE = ("usage: fwx linear [--project NAME] list --label L [--json]\n"
         "       fwx linear [--project NAME] list --phase V [--json]   (V: v2/14 or to-place)\n"
         "       fwx linear [--project NAME] list --waiting [--json]\n"
         "       fwx linear [--project NAME] list --open [--json]\n"
         "       fwx linear [--project NAME] comment ISSUE --kind K   (body on stdin)\n"
         "       fwx linear [--project NAME] label ISSUE +LABEL -LABEL ...\n"
         "       fwx linear [--project NAME] close ISSUE [--canceled | --duplicate-of KEY]\n"
         "       fwx linear project ensure NAME   (the project in the team `linear.team` of .claude/fwx.json)\n"
         "       fwx linear [--project NAME] new --template T [--phase V]   (JSON on stdin: one issue or a list)\n")
KEY = "LINEAR_API_KEY"
ENDPOINT = "FWX_LINEAR_ENDPOINT"
REFUSED = ("forbidden", "usage", "no_template", "missing_label", "not_found")  # the request cannot be done: exit 2


class Usage(Exception):
    pass


def take_value(args, flag):
    """Remove `flag VALUE` or `flag=VALUE` from args and return the value (None when absent)."""
    for i, a in enumerate(args):
        if a == flag:
            if i + 1 >= len(args):
                raise Usage("%s needs a value" % flag)
            value = args[i + 1]
            del args[i:i + 2]
            return value
        if a.startswith(flag + "="):
            del args[i]
            return a[len(flag) + 1:]
    return None


def take_flag(args, flag):
    if flag in args:
        args.remove(flag)
        return True
    return False


def project_name(cfg, asked):
    """The Linear project: the configured one, which `--project` may only repeat, or `--project` alone when the
    configuration names none."""
    configured = cfg["project"].get("linear_project")
    if configured:
        if asked is not None and asked != configured:
            raise Usage("--project %s is not this project's Linear project (%s): the client is fixed to that one"
                        % (asked, configured))
        return configured
    if not asked:
        raise Usage("no Linear project: name it with --project NAME, or set project.linear_project in .claude/fwx.json")
    return asked


def read_stdin(what):
    text = sys.stdin.read()
    if not text.strip():
        raise Usage("%s: nothing on stdin" % what)
    return text


def known_phases(cwd=None):
    """The `phase:<milestone>-<NN>` labels of the phase folders of this project's .fwx (and its subprojects'); none when it has
    no .fwx, which leaves only `phase:to-place`."""
    try:
        root = state.plan_root(cwd)
        out = []
        for sub in [None] + state.subprojects(root):
            scope = state.scope_root(root, sub)
            out += ["phase:%s-%s" % (m, p.name.split("-", 1)[0]) for m in state.milestones(scope) for p in state.phases(scope, m)]
        return out
    except (OSError, state.StateError, config.ConfigError):
        return []


def line(issue):
    return "%s  %s  [%s]  %s" % (issue["identifier"], issue["state"]["name"], ", ".join(issue["labels"]), issue["title"])


def show(issues, as_json):
    if as_json:
        print(json.dumps(issues, indent=2))
    else:
        for i in issues:
            print(line(i))


def ensure_project(client, args, team):
    if args[:1] != ["ensure"] or len(args) != 2:
        raise Usage("project needs `ensure NAME` and nothing else")
    if not team:
        raise Usage("no Linear team: set linear.team (a team key) in .claude/fwx.json, in the plugin's table of config/forge.json")
    got = client.ensure_project(team)
    print("%s %s %s" % ("created" if got["created"] else "exists", "Linear project", got["name"]))


def run(client, sub, args):
    if sub == "list":
        label, phase, as_json = take_value(args, "--label"), take_value(args, "--phase"), take_flag(args, "--json")
        if (label is None) == (phase is None) or args:
            raise Usage("list needs --label L or --phase V, one of them, and takes nothing else")
        if label is None:
            label = linear.phase_label(phase)
            client.phase_known(label)
        show(client.issues(label), as_json)
    elif sub == "waiting":
        as_json = take_flag(args, "--json")
        if args:
            raise Usage("list --waiting takes only --json")
        if as_json:
            issues = client.waiting()
            print(json.dumps({"count": len(issues), "issues": issues}, indent=2))
        else:
            team = client.project()["team"]["key"]  # first, so a key into another workspace is not `0 waiting`
            issues = client.waiting()
            print("%d waiting in %s (team %s)" % (len(issues), client.project_name, team))
            show(issues, False)
    elif sub == "open":
        as_json = take_flag(args, "--json")
        if args:
            raise Usage("list --open takes only --json")
        show(client.open(), as_json)
    elif sub == "comment":
        kind = take_value(args, "--kind")
        if not kind or len(args) != 1:
            raise Usage("comment needs ISSUE and --kind K")
        got = client.comment(args[0], kind, read_stdin("comment"))
        print("%s %s %s" % ("commented" if got["created"] else "already commented", args[0], got["id"]))
    elif sub == "label":
        if not args or any(a[0] not in "+-" or len(a) < 2 for a in args[1:]) or len(args) < 2:
            raise Usage("label needs ISSUE and at least one +LABEL or -LABEL")
        add = [a[1:] for a in args[1:] if a[0] == "+"]
        remove = [a[1:] for a in args[1:] if a[0] == "-"]
        got = client.label(args[0], add, remove)
        print("%s: added %s, removed %s" % (args[0], ", ".join(got["added"]) or "none", ", ".join(got["removed"]) or "none"))
    elif sub == "close":
        canceled, dup = take_flag(args, "--canceled"), take_value(args, "--duplicate-of")
        if len(args) != 1 or (canceled and dup):
            raise Usage("close needs ISSUE and at most one of --canceled or --duplicate-of KEY")
        got = client.close(args[0], canceled=canceled, duplicate_of=dup)
        if not got["changed"]:
            print("%s already closed: %s%s" % (got["identifier"], got["state"],
                                              "; no duplicate link made" if got["duplicate_of"] else ""))
        elif got["duplicate_of"]:
            print("%s closed: duplicate of %s (%s)" % (got["identifier"], got["duplicate_of"], got["state"]))
        else:
            print("%s closed: %s" % (got["identifier"], got["state"]))
    elif sub == "create":
        template, phase = take_value(args, "--template"), take_value(args, "--phase")
        if not template or args:
            raise Usage("new needs --template T, and --phase V if you like, and takes nothing else")
        try:
            items = json.loads(read_stdin("new"))
        except ValueError as e:
            raise Usage("new: stdin is not JSON (%s): one issue as an object, or a list of them" % e)
        items = [items] if isinstance(items, dict) else items
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise Usage("new: stdin is an issue (an object) or a list of issues")
        for got in client.create(template, items, phase=phase):
            print("%s  %s  %s" % (got["identifier"], got["url"], "created" if got["created"] else "already there"))
    else:
        raise Usage("unknown subcommand %r" % sub)


def main(argv):
    args = list(argv)
    try:
        asked = take_value(args, "--project")
        if not args:
            sys.stderr.write(USAGE)
            return 2
        if args[0] in ("-h", "--help", "help"):
            sys.stdout.write(USAGE)
            return 0
        sub = args.pop(0)
        if sub not in ("list", "waiting", "open", "comment", "label", "close", "create", "project"):
            raise Usage("unknown subcommand %r" % sub)
        try:
            cfg = config.load()
        except config.ConfigError as e:
            sys.stderr.write("fwx linear: %s\n" % e)
            return 2
        if sub == "project":
            if asked is not None or len(args) != 2:
                raise Usage("project needs `ensure NAME` and takes no --project")
            project = args[1]
        else:
            project = project_name(cfg, asked)
        key = os.environ.get(KEY)
        if not key:
            sys.stderr.write("%s is not set: forge puts it in the environment of a project with the framework (run "
                             "`forge sync --apply --all`); without forge, export your own Linear personal API key as %s. Nothing was sent.\n"
                             % (KEY, KEY))
            return 2
        client = linear.Client(key, project, cfg, endpoint=os.environ.get(ENDPOINT) or linear.ENDPOINT,
                               phases=known_phases())
        if sub == "project":
            ensure_project(client, args, (cfg.get("linear") or {}).get("team"))
        else:
            run(client, sub, args)
    except Usage as e:
        sys.stderr.write("fwx linear: %s\n%s" % (e, USAGE))
        return 2
    except linear.LinearError as e:
        sys.stderr.write("fwx linear: %s\n" % e)
        for done in getattr(e, "created", []):  # a create that stopped part way says what it already made
            print("%s  %s  %s" % (done["identifier"], done["url"], "created" if done["created"] else "already there"))
        return 2 if e.code in REFUSED else 1
    return 0
