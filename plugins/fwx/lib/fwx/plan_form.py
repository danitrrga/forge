"""The form of the plan files and what a script can check in them: the second half of `fwx plan lint`.

referent: pstack plugins/pstack/skills/poteto-mode/scripts/check-plan.mjs @36885ea (the headings in order, the intro under ten
lines, the code-fence logic) and the plan-form prototype (history, undefined ids, `file:line` cites, a budget). pstack's prose
style rules (dashes, quotes, colons), lanes, perf boxes and appendices are not adopted: they belong to its program format.

`plan.check_phase` calls `check(dir, seen, out)` once, after the structure checks: `seen` is {file relative to `dir`: frontmatter
or None} of every plan file it read (`plan.md` and the `plan.md` of each subphase), `out` its result, to which this adds
errors and warnings as `<file>: <field>: <reason>`. A plan file whose frontmatter did not load is left alone here: its
structure error is the one to fix first. Everything is an error but the first budget step.

Per plan file: no edit history (git is the history); no `T<n>` or `C<n>` in the prose that `tasks` or `criteria` does not define; every `` `file:line` `` cite points at a file with that line (in the phase folder or the checkout of the part's
repository, the main checkout when it has none); a plan's `repo` is a repo of `project.repos`; a task's `tags` names a tag of the repository's catalogue (core.tags, read at the default branch of the part's repository, else HEAD); a non-empty `## Size` when the plan exceeds its band or differs from `premortem.md`; a task lists at most 12 files without a warning, 15 without a `## Size` that says why, 25 at all (`fwx wave run` never lints, so an approved plan is not hit). Nothing caps the `## Goal` or the
body, and `plan.md` has no required heading. `premortem.md`: `## Verdict`, `## Failure reasons`, and the verdict matches the failure
reasons listed. `postmortem.md`: `## Verdict`, `## Findings` and `## Needs from the owner before executing`; each finding (a list item under `## Findings`) has a severity and an `evidence:` field, a blocker or warning
with `unproven` evidence is an error, and the verdict matches the findings; `security_review` is true when a task writes a file
that `DEFAULT_PROTECTED_PATHS` or `project.protected_paths` cover (the `protected_paths` of the part's repo instead, when it has one); with no `postmortem.md`, the same rule applies to `plan.md`'s own `security_review` when it is false, and a small plan must say it.

A heading is required only where a script reads it (`## Verdict`, `## Findings`, `## Failure reasons` and the post-mortem's needs
section); no order of headings is checked.

What cannot run says so: a cite with no main checkout to look in, a protected-path check with no configuration, and task tags
with no repository or catalogue to read, give a
`NOT RUN, NOT ARMED` warning (neither a pass nor an error). A cite or a protected path the plan does not have is nothing to look at
and gives nothing.

Imports the standard library, `config`, `plan`, `core.globs` and `core.tags`; the checks that need git or the configuration reach them only when
a cite or a task asks.
"""
import os
import re

from fwx import config, plan
from fwx.core import globs, tags

HEADINGS = {
    "premortem.md": ("Verdict", "Failure reasons"),
    "postmortem.md": ("Verdict", "Findings", "Needs from the owner before executing"),
}
SEVERITIES = ("blocker", "warning", "info")
# Files one task may list: a warning above the first, an error above the second unless `## Size` says why, an error above the third always.
TASK_FILES_WARN, TASK_FILES_UNSIZED, TASK_FILES_MAX = 12, 15, 25

_HISTORY = re.compile(r"(?:Ajustado el|Revisado el|Adjusted on)\s+(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/.]\d{1,2}[/.]\d{2,4})", re.I)
_ID = re.compile(r"(?<![\w/.:])([TC]\d+)(?![\w/]|\.\w)")
_CITE = re.compile(r"`([\w./-]+\.(?:md|py|mjs|js|ts|tsx|jsx|json|sh|txt|toml|tsv|yml|yaml|html|css|sql|rs|go|rb|java|c|h|cpp|ini|cfg)):(\d+)(?:-(\d+))?`")
_SUBPROJECT = re.compile(r"/subprojects/([^/]+)/milestones/")
_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$")
_SEVERITY = re.compile(r"^[\s*_\[(]*(blocker|warning|info)\b", re.I)
_EVIDENCE = re.compile(r"\bevidence:\s*(.*?)\s*(?:/\s*(?:owner|hint):|\Z)", re.I | re.S)
_NONE = re.compile(r"\W*none\W*\Z", re.I)


def _scan(path):
    """(body lines [(text, in_code)], {heading: [lines under it]}, [headings in order]) of a file; the first of two equal
    headings wins; None when the file cannot be read."""
    try:
        body = plan._body(path)
    except plan.PlanError:
        return None
    sections, order, kept = {}, [], None
    for text, code in body:
        if not code and text.startswith("## "):
            name = text[3:].strip()
            order.append(name)
            kept = sections.setdefault(name, []) if name not in sections else None
        elif kept is not None:
            kept.append((text, code))
    return body, sections, order


def _items(lines):
    """The list items of a section, outside code fences: the text of each, continuation lines and deeper items included.
    An item whose text is `None` is no item."""
    items, base = [], None
    for text, code in lines:
        if code or not text.strip():
            continue
        m = _ITEM.match(text)
        if m and (base is None or len(m.group(1)) <= base):
            base = len(m.group(1)) if base is None else base
            items.append(m.group(2))
        elif items:
            items[-1] += "\n" + text.strip()
    return [i for i in items if not _NONE.match(i)]


class _Form:
    def __init__(self, dir, out):
        self.dir, self.errors, self.warnings = dir, out["errors"], out["warnings"]
        self._main = False  # not looked for yet; then (root, None) or (None, why)
        self._cfg = False  # likewise: (configuration, None) or (None, why)

    def error(self, rel, field, reason):
        self.errors.append("%s: %s: %s" % (rel, field, reason))

    def warn(self, rel, field, reason):
        self.warnings.append("%s: %s: %s" % (rel, field, reason))

    def cfg(self):
        """(configuration, None), or (None, why not)."""
        if self._cfg is False:
            try:
                self._cfg = (config.load(self.dir, quiet=True), None)
            except config.ConfigError as e:
                self._cfg = (None, str(e))
        return self._cfg

    def repo(self, rel):
        """The repository of `project.repos` the plan file `rel` works in (`part_repo`), or None."""
        cfg, _ = self.cfg()
        return part_repo(os.path.dirname(os.path.join(self.dir, rel)), cfg) if cfg else None

    def checkout(self, rel):
        """(where the cites of plan file `rel` are looked up, None), or (None, why not): the repository of its part when that is
        declared, else the main checkout."""
        root, why = self.main()
        cfg = self.cfg()[0]
        entry = cfg["project"]["repos"].get(self.repo(rel)) if cfg else None
        if root is not None and entry:
            root = os.path.realpath(os.path.join(root, entry["path"]))
        return root, why

    def main(self):
        """(main checkout, None), or (None, why not)."""
        if self._main is False:
            try:
                self._main = (os.path.realpath(config.main_checkout(self.dir)), None)
            except config.ConfigError as e:
                self._main = (None, str(e))
        return self._main

    def headings(self, rel, scanned):
        for h in HEADINGS[os.path.basename(rel)]:
            if h not in scanned[2]:
                self.error(rel, "## " + h, "missing")


def part_repo(part_dir, cfg):
    """The repository of `project.repos` a part works in: the `repo` of the plan.md of `part_dir`, else the subproject the folder is
    in when `project.repos` names it, else None. The plan's name is returned as written, so a name `project.repos` lacks reaches
    the caller (`fwx plan lint` reports it)."""
    try:
        named = plan.read_frontmatter(os.path.join(str(part_dir), "plan.md")).get("repo")
    except plan.PlanError:
        named = None
    if isinstance(named, str) and named.strip():
        return named
    m = _SUBPROJECT.search(os.path.abspath(str(part_dir)).replace(os.sep, "/"))
    return m.group(1) if m and m.group(1) in cfg["project"]["repos"] else None


def _in(root, rel):
    """The real path of `rel` under `root` when it is a file there, else None (a path that leaves `root` is not one)."""
    p = os.path.realpath(os.path.join(root, rel))
    return p if (p == root or p.startswith(root + os.sep)) and os.path.isfile(p) else None


def _lines_of(path):
    with open(path, "rb") as f:
        data = f.read()
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def _prose(body):
    return [t for t, code in body if not code]


def _history(f, rel, body):
    for text in _prose(body):
        for m in _HISTORY.finditer(text):
            f.error(rel, "body", 'edit history in the plan (git is the history): "%s"' % m.group(0))


def _ids(f, rel, body, data):
    defined = {"T": {t["id"] for t in plan._tasks_of(data)},
               "C": {c["id"] for c in data.get("criteria", []) if isinstance(c, dict) and isinstance(c.get("id"), str)}
               if isinstance(data.get("criteria"), list) else set()}
    where = {"T": "tasks", "C": "criteria"}
    seen = set()
    for text in _prose(body):
        for m in _ID.finditer(text):
            i = m.group(1)
            if i not in defined[i[0]] and i not in seen:
                seen.add(i)
                f.error(rel, "body", "%s is not defined in %s" % (i, where[i[0]]))


def _cites(f, rel, body):
    """Each `file:line` cite of the prose: a file of the phase folder or of the checkout of the part's repository (the main
    checkout when it has none), with that line."""
    unlooked, why = 0, None
    done = set()
    for text in _prose(body):
        for m in _CITE.finditer(text):
            name, first, last = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
            if m.group(0) in done:
                continue
            done.add(m.group(0))
            path = _in(os.path.realpath(f.dir), name)
            if path is None:
                root, why = f.checkout(rel)
                if root is None:
                    unlooked += 1
                    continue
                path = _in(root, name)
            if path is None:
                f.error(rel, "body", "cited file not found: " + name)
            elif first < 1 or last < first:
                f.error(rel, "body", "%s:%s is not a line%s" % (name, m.group(2) if last == first else "%s-%s" % (m.group(2), m.group(3)),
                                                                "" if last == first else " range"))
            elif last > _lines_of(path):
                f.error(rel, "body", "%s:%d is past its end (%d lines)" % (name, last, _lines_of(path)))
    if unlooked:
        f.warn(rel, "body", "NOT RUN, NOT ARMED: %d cite(s) not looked at, no main checkout (%s)" % (unlooked, why))


def _size(f, rel, data, sections, premortem):
    """A plan that warned about its size says why in `## Size`; a task that lists too many files is warned about, or refused (see TASK_FILES_*)."""
    size = data.get("size") if isinstance(data.get("size"), dict) else {}
    tag, tasks = size.get("tag"), plan._tasks_of(data)
    reasons = []
    if tag in plan.BAND and len(tasks) > plan.BAND[tag]:
        reasons.append("the plan exceeds the %s band (%d tasks, %d allowed)" % (tag, len(tasks), plan.BAND[tag]))
    if premortem is not None and rel == "plan.md":
        for field, mine, theirs in (("size.tag", tag, premortem["size_tag"]), ("size.parts", size.get("parts"), premortem["parts"])):
            if mine != theirs:
                reasons.append("%s is %s and premortem.md says %s" % (field, mine, theirs))
    text = "\n".join(t for t, _ in sections.get("Size", [])).strip()
    for t in tasks:
        n = len(t["files"]) if isinstance(t.get("files"), list) else 0
        where = "%s: tasks[%s].files" % (rel, t["id"])
        if n > TASK_FILES_MAX:
            f.errors.append("%s: %d files, over %d: split the task" % (where, n, TASK_FILES_MAX))
        elif n > TASK_FILES_UNSIZED and not text:
            f.errors.append("%s: %d files, over %d, and ## Size does not say why the task cannot be split" % (where, n, TASK_FILES_UNSIZED))
        if TASK_FILES_WARN < n <= TASK_FILES_MAX:
            f.warnings.append("%s: %d files, over %d: split it by area into tasks with disjoint files so they share a wave" % (where, n, TASK_FILES_WARN))
    if not reasons:
        return
    if not text:
        f.error(rel, "## Size", "%s, but %s: say why" % ("missing" if "Size" not in sections else "empty", "; ".join(reasons)))


def _valid(path, problems):
    """The frontmatter of a file when it loads and passes `problems`, else None."""
    try:
        data = plan.read_frontmatter(path)
    except plan.PlanError:
        return None
    return None if problems(data) else data


def _premortem(f, rel, data, sections):
    reasons = _items(sections.get("Failure reasons", []))
    if data["verdict"] == "ok" and reasons:
        f.error(rel, "## Failure reasons", "verdict ok with a failure reason listed")
    if data["verdict"] == "objections" and not reasons:
        f.error(rel, "## Failure reasons", "verdict objections with no failure reason listed")


def _postmortem(f, rel, data, sections):
    count = {k: 0 for k in SEVERITIES}
    for n, item in enumerate(_items(sections.get("Findings", [])), 1):
        m = _SEVERITY.match(item)
        if not m:
            f.error(rel, "findings[%d]" % n, "no severity (blocker, warning or info first)")
            continue
        sev = m.group(1).lower()
        count[sev] += 1
        ev = _EVIDENCE.search(item)
        if not ev:
            f.error(rel, "findings[%d]" % n, "no evidence: field")
        elif not ev.group(1).strip():
            f.error(rel, "findings[%d]" % n, "evidence: empty")
        elif sev != "info" and ev.group(1).lstrip(" `*_\"'").lower().startswith("unproven"):
            f.error(rel, "findings[%d]" % n, "unproven evidence on a %s" % sev)
    if data["verdict"] == "ok":
        for sev in ("blocker", "warning"):
            if count[sev]:
                f.error(rel, "findings", "verdict ok with a %s finding" % sev)
    if data["verdict"] == "objections" and not count["blocker"] + count["warning"]:
        f.error(rel, "findings", "verdict objections without a blocker or warning finding")


# The list is core.tags's (the review gate reads it there, and every parcel is classified by it); NOTICE names its source.
DEFAULT_PROTECTED_PATHS = tags.DEFAULT_PROTECTED_PATHS


def protected_glob(protected, name):
    """The first glob of `protected` that covers the file or folder `name` of a task, else None (`fwx wave new` asks the same question)."""
    p = plan._norm(name) if isinstance(name, str) else ""
    return next((g for g in protected if p and (globs.matches(p, g) or globs.matches(p + "/", g))), None)


def protected_paths(cfg, repo=None):
    """The globs a task may not write without the security review: `project.protected_paths` (the `protected_paths` of the entry
    of `project.repos` that `repo` names, which replaces the workspace's), then `DEFAULT_PROTECTED_PATHS` (the list `fwx wave new` and
    `fwx wave integrate` read too, so a plan is judged by the same list they are)."""
    own = (cfg["project"].get("repos") or {}).get(repo, cfg["project"]).get("protected_paths")
    own = [g for g in own if isinstance(g, str)] if isinstance(own, list) else []
    return own + list(DEFAULT_PROTECTED_PATHS)


def _security(f, rel, seen):
    """security_review (postmortem.md's, or plan.md's when the plan has no post-mortem) is true when a task writes a path the project protects."""
    tasks = [(r, t) for r, d in seen.items() if d is not None for t in plan._tasks_of(d) if isinstance(t.get("files"), list)]
    if not tasks:
        return
    cfg, why = f.cfg()
    if cfg is None:
        f.warn(rel, "security_review", "NOT RUN, NOT ARMED: the protected paths are unknown (%s)" % why)
        return
    for r, t in tasks:
        protected = protected_paths(cfg, f.repo(r))
        for name in t["files"]:
            glob = protected_glob(protected, name)
            if glob:
                f.error(rel, "security_review", "task %s%s touches a protected path (%s): security_review must be true"
                        % (t["id"], "" if r == "plan.md" else " of " + r, glob))
                break


def _repo_names(f, seen):
    """Each plan file's `repo` is one of `project.repos`."""
    for rel, data in seen.items():
        name = data.get("repo") if data is not None else None
        if not isinstance(name, str) or not name.strip():
            continue
        cfg, why = f.cfg()
        if cfg is None:
            f.warn(rel, "repo", "NOT RUN, NOT ARMED: project.repos is unknown (%s)" % why)
        elif name not in cfg["project"]["repos"]:
            f.error(rel, "repo", "%s names no repo of project.repos (%s)" % (name, ", ".join(cfg["project"]["repos"]) or "none"))


def _task_tags(f, seen):
    """Each task's `tags` names a tag of the repository's catalogue: `.github/tags.json` at the default branch of the part's
    repository (its `project.repos` entry's `default_branch`, else `project.default_branch` for a part of the workspace itself,
    else HEAD), fwx's default when that ref has none."""
    for rel, data in seen.items():
        named = [t for t in plan._tasks_of(data or {}) if isinstance(t.get("tags"), list) and t["tags"]]
        if not named:
            continue
        cfg, why = f.cfg()
        root, why_root = f.checkout(rel)
        if cfg is None or root is None:
            f.warn(rel, "tasks[%s].tags" % named[0].get("id"), "NOT RUN, NOT ARMED: the catalogue is unknown (%s)" % (why or why_root))
            continue
        try:
            entry = cfg["project"]["repos"].get(f.repo(rel))
            branch = entry.get("default_branch") if entry else cfg["project"].get("default_branch")
            catalogue, _ = tags.load(root, branch or "HEAD")
        except tags.TagsError as e:
            f.warn(rel, "tasks[%s].tags" % named[0].get("id"), "NOT RUN, NOT ARMED: %s" % e)
            continue
        for t in named:
            for name in t["tags"]:
                if isinstance(name, str) and tags.floor(catalogue, name) is None:
                    f.error(rel, "tasks[%s].tags" % t.get("id"), "%s is not in the catalogue" % name)


def check(dir, seen, out):
    """Add the form errors and warnings of the phase folder `dir` to `out`; see the module text."""
    f = _Form(dir, out)
    _repo_names(f, seen)
    _task_tags(f, seen)
    pre_path = os.path.join(dir, "premortem.md")
    premortem = _valid(pre_path, plan._premortem_problems) if os.path.exists(pre_path) else None
    for rel, data in seen.items():
        scanned = _scan(os.path.join(dir, rel)) if data is not None else None
        if scanned is None:
            continue
        body, sections, _ = scanned
        _history(f, rel, body)
        _ids(f, rel, body, data)
        _cites(f, rel, body)
        _size(f, rel, data, sections, premortem)
    for name, semantic in (("premortem.md", _premortem), ("postmortem.md", _postmortem)):
        path = os.path.join(dir, name)
        scanned = _scan(path) if os.path.exists(path) else None
        if scanned is None:
            continue
        f.headings(name, scanned)
        data = _valid(path, plan._premortem_problems if name == "premortem.md" else plan._postmortem_problems)
        if data is not None:
            semantic(f, name, data, scanned[1])
    post_path = os.path.join(dir, "postmortem.md")
    post = _valid(post_path, plan._postmortem_problems) if os.path.exists(post_path) else None
    if post is not None and post["security_review"] is False:
        _security(f, "postmortem.md", seen)
    elif not os.path.exists(post_path) and isinstance(seen.get("plan.md"), dict) and seen["plan.md"].get("security_review") is False:
        _security(f, "plan.md", seen)  # a small plan skips the post-mortem: the planner's value gets the same rule
    elif (not os.path.exists(post_path) and isinstance(seen.get("plan.md"), dict) and "security_review" not in seen["plan.md"]
          and (seen["plan.md"].get("size") or {}).get("tag") == "small" and (seen["plan.md"].get("size") or {}).get("parts") == 1):
        # `wave new` (execute/prepare.py) refuses this one-part plan, so lint says it first; a multi-part index plan is never read there
        f.error("plan.md", "security_review", "missing: a small plan that skips the post-mortem says whether it needs the security review (true or false)")
