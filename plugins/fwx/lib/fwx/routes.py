"""The names of fwx's commands: tool, object, verb (`fwx phase new`), and the handler each one runs.

The one table. `bin/fwx` reads it to route, to list and to refuse an old name; nothing else decides what a command is called.
It is data and imports nothing, so a command that is asked for loads only its own module.

A row is (new name, old name, module, handler arguments, help):
  - new name: the words after `fwx`. An object alone (`wave`, `linear`, `session`) is the object's default
    verb. A word starting with `--` makes the row apply only when that flag is among the arguments (`linear list --waiting`);
    the flag is not passed on.
  - old name: what the command was called before the grammar (None: it did not change). It is refused: exit 2 and one line,
    `fwx <old>: now 'fwx <new>'`. That line is the only compatibility there is.
  - module, handler arguments: the file of lib/fwx/commands/ and the words put before the user's arguments, so the handler keeps
    the argument parsing it always had.
"""

ROWS = [
    # one word
    ("model", None, "model", [], "the model for a role and size: <role> <size>"),
    ("path", None, "model", ["path"], "where a file of the plugin is, on any harness: <file relative to the plugin's folder>"),
    ("rounds", None, "rounds", [], "count a job's implement-verify rounds against the cap: <dir> [--use MOTIVE | --reset MOTIVE] (or --use-file, --reset-file: PATH, - for stdin)"),
    ("stage", None, "stage", [], "change the stage of a phase or a job, only where data/stages.json allows it: <dir> <stage> [--why TEXT | --why-file PATH]"),
    ("verify", None, "verify", [], "run the project's checks on a clean tree at the exact commit and record the evidence: [--json] [--pr N] [--dir PATH]"),
    ("discuss", "discuss start", "discuss", ["start"], "what the discuss opens with, as one JSON: [--json] [--phase PHASE]"),
    # an agent as an Orca worker, for a session that has no `Agent` tool (Codex, agy)
    ("agent start", None, "agent", ["start"], "start a role's agent as an Orca worker with the brief in a file: <role> --brief FILE [--size S] [--agent A --model M] [--worktree P] [--title T]"),
    ("agent wait", None, "agent", ["wait"], "return once that worker settled, exit 0 when it succeeded, 124 past the timeout: <dispatch> [--timeout S] [--close TERMINAL]"),
    # the session, the phases, the milestones and the files of the state
    ("session", "state resolve", "state", ["resolve"], "which phase the session is in, binding it when exactly one is open: [--json] [--session ID]"),
    ("session attach", "state use", "state", ["use"], "bind the session to a phase folder, a subproject or the root"),
    ("phase list", "state list", "state", ["list"], "the milestones and phases of a scope, with each phase's stage"),
    ("phase find", None, "state", ["find"], "the folder of a phase or part by its number, as in `v1 --phase 8.1` (`.1` only for a part): [vM --phase N[.K]] [--json]"),
    ("phase new", "state new-phase", "state", ["new-phase"], "make the next phase folder and bind the session to it"),
    ("phase remove", "state cancel", "state", ["cancel"], "delete a phase whose discuss was cancelled, and nothing else"),
    ("heal new", None, "state", ["new-heal"], "make the next heal folder (fixes and the small features that fix a problem) of the current milestone: <slug> [--milestone vN] [--subproject S]"),
    ("subphase new", "state new-subphase", "state", ["new-subphase"], "make the next subphase folder of a phase"),
    ("milestone new", "state new-milestone", "state", ["new-milestone"], "make the next milestone (or vN, vN.M) of a scope"),
    ("audit", None, "state", ["audit"], "the rows of a folder's audit log, as TSV under its header: <dir> [--kind K] [--last N]"),
    ("docs commit", None, "state", ["commit-docs"], "commit the .md and .tsv files and the demo/ pages of .fwx/ in the main checkout: -m MESSAGE"),
    ("docs branch", None, "docs_branch", [], "set this clone up to keep .fwx/ on origin's fwx-docs branch (project.docs_branch), once per clone"),
    # the plan
    ("plan lint", "plan check", "plan", ["check"], "lint the plan files of a phase: <dir> [--json]"),
    ("plan brief", None, "plan", ["brief"], "the brief the agent of a step runs: <dir> <premortem|plan|postmortem> [--unattended] [--diff BASE..BRANCH] [--head]"),
    ("plan status", None, "plan", ["status"], "the status line of a step once it has run: <dir> <premortem|plan|postmortem> [--unattended]; <dir> alone: where the whole chain stands"),
    # Linear
    ("linear list", None, "linear", ["list"], "the issues of the project with a label, or in a phase: [--project NAME] --label L | --phase v2/14 [--json]"),
    ("linear list --waiting", "linear waiting", "linear", ["waiting"], "the issues waiting for the owner, and how many: [--json]"),
    ("linear list --open", None, "linear", ["open"], "the open issues of the project, labelled or not (state not completed, canceled or duplicate): [--json]"),
    ("linear project", None, "linear", ["project"], "make the Linear project in the team linear.team of .claude/fwx.json when Linear has none, and say it exists when it has: ensure NAME"),
    ("linear new", "linear create", "linear", ["create"], "create issues from JSON on stdin: --template T [--phase v2/14|to-place]"),
    ("linear comment", None, "linear", ["comment"], "comment on an issue, the body on stdin: ISSUE --kind K"),
    ("linear label", None, "linear", ["label"], "add and remove neutral labels (one phase:v2-14 or phase:to-place at most): ISSUE +L -L ..."),
    ("linear close", None, "linear", ["close"], "close an issue (done, or --canceled, or --duplicate-of KEY): ISSUE"),
    # the parcel of a change: its tags and severity, and its review record
    ("tags list", None, "tags", ["list"], "the tag catalogue in force and where it came from: [--base REF] [--json]"),
    ("tags check", None, "tags", ["check"], "the parcel of base...HEAD, `<severity> [<tags>]: <why>`: [--base REF] [--phase DIR] [--labels a,b] [--json]"),
    ("tags audit", None, "tags", ["audit"], "warn where 10+ importers or a hook command put a file above its catalogue floor: [--base REF]"),
    ("tags sync", None, "tags", ["sync"], "list the catalogue's tags and severities missing as GitHub and Linear labels; --apply adds them, never edits or deletes: [--base REF] [--apply]"),
    ("tags label", None, "tags", ["label"], "put the parcel of base...HEAD on its PR and Linear issue as labels, a severity only raised: --pr N [--issue KEY] [--base REF] [--phase DIR]"),
    ("tags arm", None, "tags", ["arm"], "arm GitHub's auto-merge on a PR as the owner when the review gate would let it merge, else say why not: --pr N [--base REF]"),
    ("tags record", None, "tags", ["record"], "check a review record, or post it on the PR: (--check FILE | --post --pr N FILE) [--head SHA] [--base REF]"),
    # the UI walk
    ("walk start", None, "walk", ["start"], "start the app and a headless browser for a part's walk, and arm the run: --dir D --part N --round K [--repo P]"),
    ("walk stop", None, "walk", ["stop"], "close a run's browser sessions, remove its login and profiles and stop the app: --run R | --dir D"),
    ("walk browser", None, "walk", ["browser"], "drive the run's headless browser as one session, through the agent-browser verbs a walk may use: --run R SESSION VERB [ARGS...]"),
    ("walk converge", None, "walk", ["converge"], "turn the verifiers' verified-*.json of a run into fix.json (for fwx wave run --fix) and contradicted.json: --run R"),
    # a pull request
    ("pr status", None, "pr", ["status"], "one line for a PR: its state, checks passed of total, the Review gate, auto-merge and head: N"),
    ("pr wait", None, "pr", ["wait"], "wait on a PR and print that line with its outcome: exit 0 merged, 1 failed or conflicting or closed, 3 the owner's move, 124 still waiting at --timeout (1500 s), 77 no gh: N [--timeout S]"),
    # a project's GitHub and Linear state
    # the waves of a part and the checkout an agent writes in
    ("wave", "wave summary", "wave", ["summary"], "did a run's gate pass (the default of `wave`): --run R [--part-dir D]; --part-dir D --facts: what a finished part left"),
    ("wave new", "wave prepare", "wave", ["prepare"], "prepare a part for `execute`: --part-dir D --plane session|factory --branch W [...]"),
    ("wave run", None, "wave", ["run"], "run a whole part as Orca workers, with the flags of `wave new`, or resume one: --part-dir D --plane session|factory --branch W [...] | --resume R"),
    ("wave close", None, "wave", ["close"], "close a phase: its parcel, and the one review record at the PR's head the gate accepts, posted with the labels: --phase D [--pr N] [--issue KEY]"),
    ("wave cost", None, "wave", ["cost"], "what a phase cost, per role, both budgets (the block `wave close` ends with): --phase D [--json]"),
    ("wave list", None, "wave", ["list"], "one line per run: id, part, branch, state, pid, open workers of the total, last step; `--json`: the same with the planned waves, the workers and the last events"),
    ("wave merge", "wave integrate", "wave", ["integrate"], "join the branches of a wave and run the gate: --part-dir D --run R (--branches B... | --final)"),
    ("wave report", None, "wave", ["report"], "judge an executor's report and say what comes next: --part-dir D --run R --unit U --line \"<last line>\" --plane session|factory"),
    ("wave review", None, "wave", ["review"], "write the briefs of a review pass: --part-dir D --run R --from A --to B [--security]"),
    ("wave findings", None, "wave", ["findings"], "read a review pass and say what comes next: --run R (--report \"<last line>\"... | --verdicts \"<last line>\") [--control-findings F]"),
    ("wave fix", "wave fix-round", "wave", ["fix-round"], "decide whether a failure may be fixed, spending a round: --part-dir D --why TEXT | --why-file PATH [--run R]"),
    ("wave revert", None, "wave", ["revert"], "undo the commits of findings: --part-dir D --run R --findings IDS"),
    ("wave remove", "wave cleanup", "wave", ["cleanup"], "remove what a run's waves left: --run R"),
    ("wave setup", None, "wave", ["setup"], "run the project's worktree setup in the current linked worktree: [--force]"),
    ("worktree phase", None, "worktree", ["phase"], "make the worktree of each repository of a phase, through Orca or git, and print {path, branch, id} per line: --phase D [--branch B]"),
    ("worktree seat", None, "worktree", ["seat"], "make the worktree of a second model's pre-mortem or post-mortem, under the phase worktree when one holds the phase branch, and print {path, branch, id}: --phase D --step premortem|postmortem"),
    ("worktree remove", None, "worktree", ["remove"], "remove a seat once the shared git setup is unchanged and it is clean; exit 3 on a change, 1 on a stray file: --path P"),
    ("base", "wave check-base", "wave", ["check-base"], "step 0 of an agent that writes: exit 42 unless the worktree starts at the commit: <sha> [--worktree P]"),
    ("scratch new", "wave scratch", "wave", ["scratch"], "the folder an agent writes its report and its TMPDIR in: <run> <unit>"),
]

# An old name that two new ones replaced, or that is now a command of another tool: the text after "now", whole.
OLD_EXTRA = {("test",): "'forge test fwx'"}
# A command that is gone with no new name: the words that name it, and the one line that says where its job went. Refused like an old
# name (exit 2, one line, `fwx <words>: <text>`), so an agent that still calls it learns what to do instead.
_DECISIONS_NOW = "gone: a phase's decisions are lines of `## Decisions` in its context.md, and an ADR is a file in .fwx/adr/"
GONE = {
    ("decision",): _DECISIONS_NOW,
    ("state", "decision"): _DECISIONS_NOW,
    ("project", "state"): "gone: use `fwx pr status N` (one PR, its checks and its gate), `gh run list --branch <default> --limit 1` (the default branch's CI) "
                          "and the tracker's own tool (open issues)",
}
# Options that come before the verb and take a value: `fwx linear --project NAME list`.
LEADING = {"linear": ("--project",)}
# The verb that `fwx OBJECT` alone runs, for an object whose default is one of its verbs (an object with a row of its own, such as
# `wave` or `session`, is that row's default).
DEFAULTS = {"linear": "list"}
# The one module whose handlers print their own argparse help for `-h` and `--help` after a verb: `route` leaves them that. For every
# other module the router answers with the object's table, so no handler runs (and none needs a key, a project or a configuration).
OWN_HELP = "state"


def words(name):
    return tuple(name.split())


def table():
    """{new words: row}, and {old words: new name} for every row whose name changed."""
    new = {words(r[0]): r for r in ROWS}
    old = {}
    for r in ROWS:
        if r[1] is not None:
            old[words(r[1])] = r[0]
    return new, old


def objects():
    """{object: [rows]} in table order: the groups of the listing."""
    out = {}
    for r in ROWS:
        out.setdefault(words(r[0])[0], []).append(r)
    return out


def refusal(argv):
    """The one line for an old name at the start of argv, or None when argv does not start with one."""
    _, old = table()
    for n in (3, 2, 1):
        key = tuple(argv[:n])
        if len(key) == n and key in old:
            return "fwx %s: now 'fwx %s'" % (" ".join(key), old[key])
    for n in (2, 1):
        key = tuple(argv[:n])
        if len(key) == n and key in OLD_EXTRA:
            return "fwx %s: now %s" % (" ".join(key), OLD_EXTRA[key])
    for n in (2, 1):
        key = tuple(argv[:n])
        if len(key) == n and key in GONE:
            return "fwx %s: %s" % (" ".join(key), GONE[key])
    return None


def route(argv):
    """(module, handler argv) for argv without the leading `fwx`. None when the first word is no object; ("verb?", object) when
    the object is known and its verb is not, or it has no default and none was given; ("help", object) for `fwx OBJECT --help` and for `-h` or `--help` right after a verb."""
    new, _ = table()
    if not argv:
        return None
    obj, rest = argv[0], list(argv[1:])
    verbs = {w[1] for w in new if len(w) > 1 and w[0] == obj and not w[1].startswith("--")}
    lead = []
    while rest and (rest[0] in LEADING.get(obj, ()) or any(rest[0].startswith(o + "=") for o in LEADING.get(obj, ()))):
        n = 1 if "=" in rest[0] else 2  # `--project NAME` or `--project=NAME`
        lead += rest[:n]
        rest = rest[n:]
    if verbs and rest and rest[0] in ("-h", "--help", "help"):
        return "help", obj
    if rest and rest[0] in verbs:
        verb, rest = rest[0], rest[1:]
    else:
        verb = DEFAULTS.get(obj)  # no verb: the object's default, with the options that were given
        if (obj,) not in new and verb is None:
            return ("verb?", obj) if verbs else None
    key = (obj, verb) if verb else (obj,)
    row = new[key]
    for k, r in new.items():  # a row that needs a flag: `linear list --waiting`
        if len(k) == len(key) + 1 and k[:len(key)] == key and k[-1].startswith("--") and k[-1] in rest:
            rest.remove(k[-1])
            row = r
            break
    if rest and rest[0] in ("-h", "--help") and row[2] != OWN_HELP:  # `fwx wave run --help`: help, and the handler never runs
        return "help", obj
    return row[2], row[3] + lead + rest


def shown(module, handler_argv):
    """The new name of the command a handler was started as, for the messages it writes: `phase new` for module `state` and
    [`new-phase`]. The module's own name when no row has it."""
    best = None
    for r in ROWS:
        n = len(r[3])
        if r[2] == module and list(handler_argv[:n]) == r[3] and (best is None or n > len(best[3])):
            best = r
    return best[0].split(" --")[0] if best else module.replace("_", "-")
