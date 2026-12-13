"""`fwx tags`: the tag catalogue in force, the parcel of a change, and a review record checked or posted.

    fwx tags list   [--base REF] [--json]
    fwx tags check  [--base REF] [--phase DIR] [--labels a,b] [--json]
    fwx tags record --check FILE [--head SHA] [--base REF] [--phase DIR] [--labels a,b]
    fwx tags record --post --pr N FILE [--head SHA] [--base REF] [--phase DIR] [--labels a,b]
    fwx tags audit  [--base REF]
    fwx tags sync   [--base REF] [--apply]
    fwx tags label  --pr N [--issue KEY] [--base REF] [--phase DIR]
    fwx tags arm    --pr N [--base REF]

The catalogue is the one `REF` holds (core.tags.load), `REF` being `--base` or the project's `default_branch`. `check` prints the
parcel of REF...HEAD as `<severity> [<tags>]: <why>`, with the `tags` and `ui` of the phase's tasks (its plan.md and its
subphases'), the labels given, `protected_paths` and the trusted edits of the project's checks and `worktree_setup`. `record` judges a record file by
core.record against the parcel of REF...<head>: it prints `record valid` or the first problem; `--post` then puts it on the PR
as its newest marked comment (core.gh; an older one is never edited, so the posted record is the one the gate reads), and posts
nothing for an invalid record. Every verb looks at the working tree it runs in (`git rev-parse --show-toplevel`), a linked
worktree included, never the main checkout. `audit` warns, one `WARN` line per file, where reach
(core.reach: 10 or more non-test importers, high; named by a hook command of the committed .claude/settings.json, critical) is
above the file's floor in the catalogue REF holds (HEAD when no --base and no default_branch); it changes nothing, ends with what
it looked at (zero hook entries is NOT RUN, NOT ARMED: no hook was looked at), exits 1 when the committed settings are malformed,
and 77 (NOT RUN, NOT ARMED) in a repository with no tracked Python file. `sync` lists, for every tag of that catalogue, fwx's own
tags (core.tags.BUILTIN, which a parcel can carry whatever the catalogue says) and every severity (`sev:low`..`sev:critical`), the
labels the repository on GitHub (core.gh, case ignored as GitHub does) and the project's
Linear team (fwx.linear's sync_labels: the Severity group and its children, then the tags) lack; `--apply` adds those and nothing
else, never editing or deleting a label. GitHub is SKIP when origin is not on github.com and NOT RUN, NOT ARMED without gh or
its login; Linear is NOT RUN, NOT ARMED without LINEAR_API_KEY or project.linear_project; neither changes the exit code. Its
last line says how many labels it looked at. `label` computes the parcel of REF...HEAD (as `check`, without labels) and puts its
tags and its `sev:` label on PR N and, with `--issue`, on that Linear issue, through Client.label: a severity is only raised, the
lower `sev:` label removed in its place, an equal or higher one (a person's `sev:critical`) left alone, and no other label is
removed. Linear is SKIP without `--issue`; otherwise GitHub and Linear say SKIP and NOT RUN as in `sync`. A PR with auto-merge armed
(see `arm`) whose severity `label` raises to the catalogue's `owner_merges` or above is disarmed first, before the labels are posted.
`arm` turns GitHub's auto-merge on for PR N as the owner when the review gate would let it merge (core.arm says the four rules):
exit 0 armed or merged, 1 not armed (SKIP, owner merges, an untrusted `Review gate`), 77 gh missing or without a login (NOT RUN, NOT ARMED).

Without `--base`, the ref is the project's `default_branch`, else `origin/HEAD`: a repository with no fwx config works.

Exit 0 done (a valid record), 1 the catalogue, the parcel or the record is wrong, or Linear refused, 2 a bad option, git cannot
say, or gh failed.
"""
import glob
import json
import os
import re
import subprocess
import sys
import urllib.parse

from fwx import config, linear, plan
from fwx.core import arm, gh, reach, record, tags, trusted

USAGE = ("usage: fwx tags list [--base REF] [--json]\n"
         "       fwx tags check [--base REF] [--phase DIR] [--labels a,b] [--json]\n"
         "       fwx tags record (--check FILE | --post --pr N FILE) [--head SHA] [--base REF] [--phase DIR] [--labels a,b]\n"
         "       fwx tags audit [--base REF]\n"
         "       fwx tags sync [--base REF] [--apply]\n"
         "       fwx tags label --pr N [--issue KEY] [--base REF] [--phase DIR]\n"
         "       fwx tags arm --pr N [--base REF]\n")
VALUED = ("--base", "--phase", "--labels", "--check", "--pr", "--head", "--issue")


class Usage(Exception):
    pass


def _parse(argv):
    opts, rest, args = {}, [], list(argv)
    while args:
        a = args.pop(0)
        if a in VALUED:
            if not args:
                raise Usage("%s needs a value" % a)
            opts[a] = args.pop(0)
        elif a in ("--json", "--post", "--apply"):
            opts[a] = True
        elif a.startswith("-"):
            raise Usage("unknown option %r" % a)
        else:
            rest.append(a)
    return opts, rest


def _cfg():
    return config.load(".", quiet=True)


def _here():
    """The top level of the working tree the command runs in: a linked worktree is itself, never the main checkout, since its
    files and its HEAD are the change being classified."""
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if r.returncode:
        raise Usage("not inside a git working tree: %s" % (r.stderr.strip() or "git rev-parse failed"))
    return os.path.realpath(r.stdout.strip())


def _post(pr, body, repo):
    """Put the record on the PR as its newest marked comment, the one core.record.judge reads: `unchanged` when the newest marked
    comment already is this body, else a new comment (`created`). An older marked comment is never edited, so a record posted
    later always wins over it."""
    marked = [c for c in gh.pages("repos/{owner}/{repo}/issues/%d/comments" % pr, cwd=repo)
              if record.MARKER in (c.get("body") or "") and c.get("author_association") in record.HUMAN]  # judge's reading
    if marked and marked[-1].get("body") == body:
        return "unchanged"
    gh.api("repos/{owner}/{repo}/issues/%d/comments" % pr, "POST", {"body": body}, repo)
    return "created"


def _base(opts, cfg):
    base = opts.get("--base") or cfg["project"].get("default_branch") or _origin_head()
    if not base:
        raise Usage("no --base given, no project.default_branch configured and no origin/HEAD: say which ref holds the catalogue")
    return base


def _origin_head():
    """`origin/HEAD` when this repository has one (a clone does), else None: the default branch of a repository with no fwx config."""
    r = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "origin/HEAD^{commit}"], capture_output=True, text=True)
    return None if r.returncode else "origin/HEAD"


def _phase_inputs(dir_):
    """(planner tags, any ui task) of a phase folder's plan.md and its subphases'."""
    found, ui = [], False
    for path in [os.path.join(dir_, "plan.md")] + sorted(glob.glob(os.path.join(dir_, "*", "plan.md"))):
        if not os.path.isfile(path):
            continue
        try:
            data = plan.read_frontmatter(path)
        except plan.PlanError as e:
            raise tags.TagsError(str(e))
        for t in data.get("tasks") or []:
            if isinstance(t, dict):
                found += [x for x in t.get("tags") or [] if x not in found]
                ui = ui or t.get("ui") is True
    return found, ui


def _parcel(opts, cfg, repo, head):
    base = _base(opts, cfg)
    catalogue, source = tags.load(repo, base)
    paths = tags.changed(repo, base, head)
    planner, ui = _phase_inputs(opts["--phase"]) if opts.get("--phase") else ([], False)
    labels = [x for x in (opts.get("--labels") or "").split(",") if x]
    recipe = trusted.raw_commands(cfg["project"]["checks"] or []) or None
    p = tags.classify(paths, catalogue, tags=planner, labels=labels, protected=cfg["project"]["protected_paths"] or [],
                      trusted=trusted.trusted_edits(paths, recipe, setup=cfg["project"]["worktree_setup"] or ()), ui=ui)
    p.update(source=source, base=base, paths=paths)
    return p


def _diff_files(repo, base, head):
    """[{filename, patch}] of base...head, patch False for a binary file (git's numstat `-`), as GitHub omits its patch."""
    r = subprocess.run(["git", "-C", repo, "diff", "--numstat", "-M", "-z", "%s...%s" % (base, head)], capture_output=True, text=True,
                       encoding="utf-8")
    if r.returncode:
        raise tags.TagsError("git diff %s...%s failed: %s" % (base, head, r.stderr.strip()))
    fields, out, i = r.stdout.split("\0"), [], 0
    while i < len(fields) and fields[i]:
        added, _, path = fields[i].split("\t", 2)
        if not path:  # a rename: the old and the new name follow
            path, i = fields[i + 2], i + 3
        else:
            i += 1
        out.append({"filename": path, "patch": added != "-"})
    return out


def _list(opts):
    cfg = _cfg()
    catalogue, source = tags.load(_here(), _base(opts, cfg))
    if opts.get("--json"):
        print(json.dumps({"source": source, "catalogue": catalogue}, indent=2, sort_keys=True))
        return 0
    print("catalogue: %s" % source)
    print("unmatched: %s" % catalogue["unmatched"])
    width = max([len(n) for n in catalogue["tags"]] + [4])
    for name, t in sorted(catalogue["tags"].items()):
        print("  %s  %-8s  %d glob%s" % (name.ljust(width), t["floor"], len(t["paths"]), "" if len(t["paths"]) == 1 else "s"))
    return 0


def _check(opts):
    p = _parcel(opts, _cfg(), _here(), "HEAD")
    print(json.dumps(p, indent=2, sort_keys=True) if opts.get("--json") else tags.line(p))
    return 0


def _record(opts, rest):
    path = opts.get("--check") or (rest[0] if opts.get("--post") and len(rest) == 1 else None)
    if not path or (opts.get("--post") and not opts.get("--pr", "").isdigit()) or (opts.get("--check") and rest):
        raise Usage("say --check FILE, or --post --pr N FILE")
    try:
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError) as e:
        print("cannot read the record %s: %s" % (path, e))
        return 1
    cfg, repo = _cfg(), _here()
    asked = opts.get("--head") or "HEAD"
    r = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", asked + "^{commit}"], capture_output=True, text=True)
    if r.returncode:
        raise Usage("--head %s is not a commit here" % asked)
    head = r.stdout.strip()
    p = _parcel(opts, cfg, repo, head)
    problems = record.record_problems(rec, p["severity"], head, _diff_files(repo, p["base"], head))
    if problems:
        print(problems[0])
        return 1
    if not opts.get("--post"):
        print("record valid")
        return 0
    try:
        done = _post(int(opts["--pr"]), record.render(rec), repo)
    except gh.GhNotArmed as e:
        sys.stderr.write("fwx tags record: NOT RUN, NOT ARMED (%s)\n" % e)
        return 2
    except gh.GhError as e:
        sys.stderr.write("fwx tags record: %s\n" % e)
        return 2
    print("record valid; comment %s on #%s" % (done, opts["--pr"]))
    return 0


def _audit(opts):
    cfg, repo = _cfg(), _here()
    files = reach.tracked(repo)
    pys = [f for f in files if f.endswith(".py")]
    if not pys:
        print("fwx tags audit: NOT RUN, NOT ARMED (no Python file to measure)")
        return 77
    catalogue, source = tags.load(repo, opts.get("--base") or cfg["project"].get("default_branch") or "HEAD")
    counts, resolved = reach.fan_in(repo, files)
    try:
        commands = reach.hook_commands(repo)
    except ValueError as e:
        sys.stderr.write("fwx tags audit: %s\n" % e)
        return 1
    hooked = reach.hooked(commands or [], files)
    warns = 0
    for f in sorted(set(counts) | set(hooked)):
        if f in hooked:
            want, why = "critical", "named by a hook command of %s (%s)" % (reach.SETTINGS, ", ".join(hooked[f]))
        elif counts[f] >= reach.HIGH_IMPORTERS:
            want, why = "high", "%d non-test importers" % counts[f]
        else:
            continue
        has = tags.classify([f], catalogue)["severity"]
        if tags.rank(want) > tags.rank(has):
            warns += 1
            print("WARN %s: %s by %s; the catalogue says %s" % (f, want, why, has))
    print("catalogue: %s" % source)
    print("files: %d Python files, %d imports resolved, %d files with importers" % (len(pys), resolved, len(counts)))
    if commands is None:
        print("hooks: 0 entries (no committed %s): NOT RUN, NOT ARMED" % reach.SETTINGS)
    elif not commands:
        print("hooks: 0 entries: NOT RUN, NOT ARMED (no hook command in %s)" % reach.SETTINGS)
    else:
        print("hooks: %d entries" % len(commands))
    print("warnings: %d" % warns)
    return 0


COLORS = {"sev:low": "0e8a16", "sev:medium": "fbca04", "sev:high": "d93f0b", "sev:critical": "b60205"}
TAG_COLOR = "c5def5"


def _github_sync(repo, names, catalogue, apply):
    """(looked, missing, added) on GitHub, or None when it was not asked (SKIP or NOT RUN, said here)."""
    if not gh.is_github(repo):
        print("github: SKIP (origin is not GitHub)")
        return None
    try:
        have = {(l.get("name") or "").lower() for l in gh.pages("repos/{owner}/{repo}/labels", cwd=repo)}
    except gh.GhNotArmed as e:
        print("github: NOT RUN, NOT ARMED (%s)" % e)
        return None
    missing, added = [n for n in names if n.lower() not in have], []
    for n in missing:
        if not apply:
            print("github: missing %s" % n)
            continue
        t = catalogue["tags"].get(n)
        about = ("%s: %s" % (t["floor"], t.get("description") or n) if t else
                 "severity %s" % n[len(linear.SEV):] if linear.severity(n) is not None else "%s: fwx's own tag" % tags.BUILTIN[n])
        gh.api("repos/{owner}/{repo}/labels", "POST", {"name": n, "color": COLORS.get(n, TAG_COLOR), "description": about[:100]},
               repo)
        added.append(n)
        print("github: added %s" % n)
    return len(names), missing, added


def _tag_names(catalogue):
    """Every tag a parcel can carry: the catalogue's and fwx's own."""
    return sorted(set(catalogue["tags"]) | set(tags.BUILTIN))


def _linear(cfg, catalogue):
    """A Linear client of the project that may add every tag of `catalogue`, or None when it is not armed (said here)."""
    key, project = os.environ.get("LINEAR_API_KEY"), cfg["project"].get("linear_project")
    if not key or not project:
        print("linear: NOT RUN, NOT ARMED (%s not set)" % " and ".join(
            n for n, v in (("LINEAR_API_KEY", key), ("project.linear_project", project)) if not v))
        return None
    return linear.Client(key, project, cfg, tags=_tag_names(catalogue))


def _linear_sync(cfg, names, catalogue, apply):
    """(looked, missing, added) in Linear, or None when it is not armed (said here)."""
    client = _linear(cfg, catalogue)
    if client is None:
        return None
    r = client.sync_labels(names, apply=apply)
    for n in r["missing"]:
        print("linear: %s %s" % ("added" if n in r["created"] else "missing", n))
    return r["looked"], r["missing"], r["created"]


def _sync(opts):
    cfg, repo = _cfg(), _here()
    catalogue, source = tags.load(repo, opts.get("--base") or cfg["project"].get("default_branch") or "HEAD")
    names = _tag_names(catalogue) + [linear.SEV + x for x in tags.SEVERITIES]
    apply = bool(opts.get("--apply"))
    try:
        hub = _github_sync(repo, names, catalogue, apply)
    except gh.GhError as e:
        sys.stderr.write("fwx tags sync: %s\n" % e)
        return 2
    try:
        lin = _linear_sync(cfg, names, catalogue, apply)
    except linear.LinearError as e:
        sys.stderr.write("fwx tags sync: linear: %s\n" % e)
        return 1
    done = [x for x in (hub, lin) if x]
    print("catalogue: %s" % source)
    print("labels: looked at %d (github %s, linear %s), missing %d, added %d"
          % (sum(x[0] for x in done), hub[0] if hub else "not asked", lin[0] if lin else "not asked",
             sum(len(x[1]) for x in done), sum(len(x[2]) for x in done)))
    return 0


def _github_label(repo, pr, want, owner):
    """Put the labels `want` (tags and one severity) on PR `pr`, names compared ignoring case as GitHub does. The PR ends with one
    severity, the highest of its own and the computed one: an equal or higher `sev:` label of the PR keeps the computed one off,
    and every other `sev:` label of the PR is removed after the POST, so a failed POST never leaves the PR without a severity.
    Nothing else is removed. A PR with auto-merge armed whose severity ends at `owner` or above is disarmed before the POST: the owner
    merges it now, and the gate may not have run again by the time GitHub would."""
    if not gh.is_github(repo):
        print("github: SKIP (origin is not GitHub)")
        return
    path = "repos/{owner}/{repo}/issues/%d/labels" % pr
    try:
        have = [l.get("name") or "" for l in gh.pages(path, cwd=repo)]
    except gh.GhNotArmed as e:
        print("github: NOT RUN, NOT ARMED (%s)" % e)
        return
    sev = [n for n in want if linear.severity(n) is not None][0]
    on = [n for n in have if linear.severity(n) is not None]
    top = max(on, key=linear.severity) if on else None
    keep = top if top and linear.severity(top) >= linear.severity(sev) else sev
    if keep != sev:
        print("github: #%d keeps %s (the parcel is %s)" % (pr, keep, sev))
    if linear.severity(keep) >= tags.rank(owner):
        meta = gh.api("repos/{owner}/{repo}/pulls/%d" % pr, cwd=repo) or {}
        if meta.get("auto_merge"):
            arm.disarm(repo, meta["node_id"])
            print("github: #%d disarmed (%s is at or above owner_merges %s)" % (pr, keep, owner))
    lower = {n.lower() for n in have}
    add = [n for n in want if n.lower() not in lower and (n != sev or keep == sev)]
    remove = [n for n in on if n != keep]
    if add:
        gh.api(path, "POST", {"labels": add}, repo)
    for n in remove:
        gh.api("%s/%s" % (path, urllib.parse.quote(n, safe="")), "DELETE", None, repo)
    print("github: #%d added %s, removed %s" % (pr, ", ".join(add) or "none", ", ".join(remove) or "none"))


def _label(opts):
    if not re.fullmatch(r"[1-9][0-9]*", opts.get("--pr", ""), re.ASCII):
        raise Usage("label needs --pr N, a positive number")
    cfg, repo = _cfg(), _here()
    p = _parcel(dict(opts, **{"--labels": ""}), cfg, repo, "HEAD")
    want = p["tags"] + [linear.SEV + p["severity"]]
    print("parcel: %s" % tags.line(p))
    catalogue, _ = tags.load(repo, p["base"])
    try:
        _github_label(repo, int(opts["--pr"]), want, tags.owner_merges(catalogue))
    except gh.GhError as e:
        sys.stderr.write("fwx tags label: %s\n" % e)
        return 2
    if not opts.get("--issue"):
        print("linear: SKIP (no --issue)")
        return 0
    client = _linear(cfg, catalogue)
    if client is None:
        return 0
    try:
        r = client.label(opts["--issue"], want, [])
    except linear.LinearError as e:
        sys.stderr.write("fwx tags label: linear: %s\n" % e)
        return 1
    print("linear: %s added %s, removed %s%s" % (opts["--issue"], ", ".join(r["added"]) or "none", ", ".join(r["removed"]) or "none",
                                                 "; keeps %s" % r["kept"][0] if r.get("kept") else ""))
    return 0


def _arm(opts):
    if not re.fullmatch(r"[1-9][0-9]*", opts.get("--pr", ""), re.ASCII):
        raise Usage("arm needs --pr N, a positive number")
    cfg, repo = _cfg(), _here()
    catalogue, _ = tags.load(repo, _base(opts, cfg))
    try:
        return arm.run(int(opts["--pr"]), repo, catalogue, cfg["project"]["checks"], cfg["project"]["worktree_setup"],
                       lambda line: print(line))
    except gh.GhNotArmed as e:
        print("arm: NOT RUN, NOT ARMED (%s)" % e)
        return 77
    except gh.GhError as e:
        sys.stderr.write("fwx tags arm: %s\n" % e)
        return 2


def main(argv):
    verb, argv = (argv[0], argv[1:]) if argv else (None, [])
    try:
        opts, rest = _parse(argv)
        if verb == "list" and not rest:
            return _list(opts)
        if verb == "check" and not rest:
            return _check(opts)
        if verb == "record":
            return _record(opts, rest)
        if verb == "audit" and not rest:
            return _audit(opts)
        if verb == "sync" and not rest:
            return _sync(opts)
        if verb == "label" and not rest:
            return _label(opts)
        if verb == "arm" and not rest:
            return _arm(opts)
        raise Usage("unknown verb or argument")
    except Usage as e:
        sys.stderr.write("fwx tags: %s\n%s" % (e, USAGE))
        return 2
    except (tags.TagsError, plan.PlanError) as e:
        sys.stderr.write("fwx tags: %s\n" % e)
        return 1
    except config.ConfigError as e:
        sys.stderr.write("fwx tags: %s\n" % e)
        return 2
