"""The record of what plasma wrote.

plasma decides what in a shared file is its own without state (an exact command, a file shape, a
declaration), so something it wrote outlives its source: a permission taken out of a project stays in
settings.local.json, a hook row deleted from plasma/hooks.py keeps its entry in ~/.claude/settings.json.
This module remembers, per file, what the last run put there, so the next run can tell what it
stopped wanting and take only that out.

The registry is one machine file, <lib.STATE>/owned.json, never in a repo:

    {"version": 1, "claims": {"<absolute file path>": [claim, ...]}}
    claim = {"kind": "item|key|hook|file", "at": [JSON path ...], "sum": "<sha256 hex>", "owner": "<name>",
             "part": "<name>"}

`kind` says what the claim is: `item` one element of a list, `key` one key of an object, `hook` one hook
row, `file` the file itself. `at` locates it, and (kind, at) is the claim's identity, which `stale` compares:
two claims with the same kind and `at` are the same claim, whatever their sums. So for an item `at` ends in
a locator the caller picks that names the element and is not a secret (a permission string, a hook's
command), never a list index, which moves. `owner` is core, an
integration's name or a project. `part` is optional and names one writer's share of a file, so several writers
can claim in the same file without erasing each other: record(file, claims, apply, part="skills") replaces only
the claims of that part and previous(file, part) returns only those. Without `part` (None) a call means the
whole file's claims, and a claim without a "part" field (every registry written before parts
existed) counts as part None; the field is omitted when None, so the version stays 1. A part is a short string
such as "skills" or "system-doc"; "bak" is the one core uses for a `.bak` file plasma created (below).
Only the SHA-256 of a value is kept, never the value: a resolved env
holds secrets, and the record must not become another place they live. The file is written 0600, because
the hash of a short secret can be guessed.

A `.bak` that lib.write_text creates (backup=True, once ever) is claimed through claim_backup, called from
write_text's .bak branch: kind `file`, `at` [], `sum` the digest of its content as a string (the content itself
is never stored), part "bak", keyed by the .bak's own path, so that a later uninstall can delete it if it is
still what plasma copied. A `.bak` that existed before is never claimed: write_text does not create it.

How a caller uses it (hooks.reconcile_owned and skills.write_settings_local follow this pattern):

    prev, warn = owned.previous(path)                 # what the last run recorded for this file; print warn if any
    now = [owned.claim(kind, at, value, owner), ...]  # what this run puts there
    for c in owned.stale(prev, now):                  # claimed last time, not wanted now
        if owned.removable(c, current_value_at(c)):   # still exactly what plasma wrote
            remove it
        else:
            print("  ! %s: %s was edited, left in place" % (path, c["at"]))   # a hand-edited value is the user's
    owned.record(path, now, apply)                    # last, after the file was written

current(file, claim) reads that value the way the claim's writer wrote it, for every kind; plasma doctor's
`owned` row and plasma uninstall (plasma/uninstall.py) both compare through it.

With no previous record (a first run, or the file was lost) nothing is stale: forgetting a claim only ever
leaves a stray value in place, never removes one it should not. The same holds for a registry that cannot
be trusted.

Every function is stdlib only and none raises on a bad registry. `load` and `previous` return their warning
as a line in plasma's "  ! " style instead of printing it, so a caller that prints nothing (a hook's JSON
output) can still choose; the caller prints it. `record` takes an `apply` flag: False (a dry-run) writes
nothing, as does a checkout lib.may_write() refuses. It does not take lib.lock: its callers already run under
it (cmd_sync and session-start hold it in the parent process, and a generator subprocess taking it again
would block, lib.lock being an flock on a fresh descriptor). It reads, replaces one file's claims and writes
back, so two unlocked callers could lose each other's claims."""
import hashlib
import json
import os

from plasma import gitblock, lib, sysutil

VERSION = 1
KINDS = ("item", "key", "hook", "file")


def path():
    """The registry's location, read from lib.STATE at each call."""
    return os.path.join(lib.STATE, "owned.json")


def digest(value):
    """SHA-256 hex of `value` as canonical JSON: sorted keys, compact separators, non-ASCII kept."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def claim(kind, at, value, owner):
    """The claim for `value`, which plasma put at JSON path `at` (a list). Only its digest is kept."""
    return {"kind": kind, "at": list(at), "sum": digest(value), "owner": owner}


def _valid(doc):
    if not isinstance(doc, dict) or doc.get("version") != VERSION:
        return "version is not %d" % VERSION
    claims = doc.get("claims")
    if not isinstance(claims, dict):
        return "claims is not an object"
    for file, items in claims.items():
        if not isinstance(items, list):
            return "the claims of %s are not a list" % file
        for c in items:
            if not (isinstance(c, dict) and c.get("kind") in KINDS and isinstance(c.get("at"), list)
                    and isinstance(c.get("sum"), str) and isinstance(c.get("owner"), str)
                    and isinstance(c.get("part", ""), str)):
                return "a claim of %s is malformed" % file
    return None


def load():
    """(claims, warning): the registry's {file: [claim]}, and "" or one "  ! " line. A missing file is
    ({}, ""). One that cannot be read or parsed, has another version or the wrong shape is ({}, line)."""
    p = path()
    doc, e = lib.json_or_error(p)
    if isinstance(e, FileNotFoundError):
        return {}, ""
    if e is not None:
        return {}, "  ! could not read %s: %s -- no ownership record, nothing will be removed" % (p, e)
    why = _valid(doc)
    if why:
        return {}, "  ! could not use %s: %s -- no ownership record, nothing will be removed" % (p, why)
    return doc["claims"], ""


def previous(file, part=None):
    """(claims, warning): what the last run recorded for `file`, as load's warning goes with it. With a
    `part`, only that part's claims; None is the whole file's, a claim of any part included."""
    claims, warn = load()
    items = claims.get(file, [])
    if part is not None:
        items = [c for c in items if c.get("part") == part]
    return items, warn


def _identity(c):
    return (c["kind"], json.dumps(c["at"]))


def stale(prev, now):
    """The claims in `prev` whose identity (kind, at) is not among `now`'s, in `prev`'s order."""
    wanted = {_identity(c) for c in now}
    return [c for c in prev if _identity(c) not in wanted]


def removable(c, current_value):
    """Whether `current_value` is still what plasma wrote for claim `c`: its digest equals the claim's.
    An edited value is the user's now and is never removable; the caller names it on one line."""
    return digest(current_value) == c["sum"]


ANY = object()


def hooks_with(doc, event, command, matcher):
    """The well-formed entries of doc["hooks"][event] whose identity (lib.hook_line: the command, and an exec form's args) is
    `command`, in a group whose matcher is `matcher` (any group when `matcher` is ANY)."""
    hooks = doc.get("hooks")
    groups = hooks.get(event) if isinstance(hooks, dict) and isinstance(event, str) else None
    if not isinstance(groups, list):
        return []
    return [h for g in groups if isinstance(g, dict) and isinstance(g.get("hooks"), list)
            and (matcher is ANY or g.get("matcher") == matcher)
            for h in g["hooks"] if lib.hook_line(h) == command]


def hook_site(at):
    """(event, matcher, command) of a hook claim's `at`, in either of the two layouts the record keeps:
    ["hooks", event, command] is a project's settings.local.json claim, whose matcher is ANY (any group of
    the event); [event, matcher, command] is a claim in ~/.claude/settings.json or hooks.json."""
    return (at[1], ANY, at[2]) if at[0] == "hooks" else tuple(at)


def is_line(c):
    """Whether claim `c` is an ignore line: kind item, `at` ["line", <the line>]."""
    return c["kind"] == "item" and len(c["at"]) == 2 and c["at"][0] == "line"


def is_block(c):
    """Whether claim `c` is a block plasma/gitblock.py keeps in an ignore file: kind item, `at` ["block", NAME] or, in a
    file several projects share, ["block", NAME, tag] (block_tag); its value is the block's lines joined by newlines
    (gitblock.text_of)."""
    return c["kind"] == "item" and c["at"][:2] == ["block", gitblock.NAME] and len(c["at"]) in (2, 3)


def block_tag(c):
    """The tag of block claim `c` ("" for the untagged one)."""
    return c["at"][2] if len(c["at"]) == 3 else ""


def block_at(tag=""):
    """The `at` of the claim of the block of `tag`."""
    return ["block", gitblock.NAME] + ([tag] if tag else [])


def is_text(c):
    """Whether claim `c` is read from the file's text: an ignore line or the ignore block."""
    return is_line(c) or is_block(c)


def read_doc(file, c):
    """The document current() wants for claim `c` of `file`: None for a `file` claim (current reads that one
    itself) and for a file that is not there, the text for an ignore line or block, the parsed JSON object
    otherwise. Raises lib.Unreadable."""
    if c["kind"] == "file":
        return None
    return lib.read_text(file) if is_text(c) else lib.read_owned(file, None)


def unchanged(file, c, doc=None):
    """Whether claim `c` is found in `file` and still exactly what plasma wrote (current's value, removable);
    `doc` as for current."""
    found, value = current(file, c, doc)
    return found and removable(c, value)


def current(file, c, doc=None):
    """(found, value): what is now at claim `c`'s place in `file`, read the way its writer wrote it, for
    removable() to compare. It never prints, and a value never leaves the caller.
      file: a link is "symlink:<its target>" (sync_system_doc.py's AGENTS.md); a `.json` file its parsed JSON,
        any other file its text with newlines untranslated (a `.bak`,
        config.toml). Missing is not found; one that cannot be read or parsed is found with a value that
        is not the claim's.
      item ["line", L]: found when a line of the text file, stripped, is L (an ignore line); the value is L.
      item ["block", NAME]: found when the text holds plasma's ignore block (gitblock.held); the value is its lines,
        None when the markers are not one complete pair, so a broken block is found and never removable. A claim
        of three elements, ["block", NAME, tag], is the block of that tag.
      item [path..., v]: found when the list at `path` holds v; the value is v, the locator being the value.
      hook ["hooks", event, command]: an entry under the event, in any group (a project's settings.local.json).
      hook [event, matcher, command]: an entry in a group with that matcher (~/.claude/settings.json, hooks.json).
        Of several entries, the one still equal to the claim when there is one.
      key [path...]: the value at `path`.
    `doc`, when given, is the file already loaded (the parsed object, or the text for a line), so a caller with
    many claims in one file reads it once. Otherwise it is read here: a missing file is not found, and a JSON
    or text file that cannot be read raises lib.Unreadable."""
    kind, at = c["kind"], c["at"]
    if kind == "file":
        if os.path.islink(file):
            return True, "symlink:" + os.readlink(file)
        if not os.path.lexists(file):
            return False, None
        try:
            with open(file, encoding="utf-8", newline="") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            return True, None
        if file.endswith(".json"):
            try:
                return True, json.loads(text)
            except ValueError:
                return True, text
        return True, text
    if doc is None:
        doc = read_doc(file, c)
        if doc is None:
            return False, None
    if is_line(c):
        return any(l.strip() == at[1] for l in doc.splitlines()), at[1]
    if is_block(c):
        tag = block_tag(c)
        if gitblock.marker_error(doc, tag):
            return True, None
        return (True, gitblock.held(doc, tag)) if gitblock.span(doc, tag) else (False, None)
    if kind == "hook" and len(at) == 3:
        event, matcher, command = hook_site(at)
        found = hooks_with(doc, event, command, matcher)
        if not found:
            return False, None
        return True, next((h for h in found if removable(c, h)), found[0])
    if kind == "item" and not at:
        return False, None
    node = doc
    for k in (at[:-1] if kind == "item" else at):
        if not isinstance(node, dict) or k not in node:
            return False, None
        node = node[k]
    if kind == "item":
        return isinstance(node, list) and at[-1] in node, at[-1]
    return True, node


def record(file, claims, apply, part=None):
    """Replace the claims of `file` (an absolute path) with `claims`, leaving every other file's alone;
    no claims drops the file's entry. With a `part`, replace only that part's claims of `file` (each stored
    with its "part" field) and keep the file's other claims; none left drops the entry. Returns whether the registry was written: False for a dry-run
    (`apply` false) or when lib.may_write() refuses. A registry that cannot be read is replaced by one
    holding only this file's claims. Written through lib.write_json, 0600. A part whose stored claims already
    equal `claims` (same kind, at, sum and owner, in order) writes nothing: the replaced part moves to the end
    of the file's list, so a file with several parts (~/.claude.json holds one per project) would otherwise be
    rewritten on every run."""
    if not apply or not lib.may_write()[0]:
        return False
    registry, _ = load()  # a fresh dict on every call, so it is ours to change
    if part is not None:
        key = lambda c: (c["kind"], c["at"], c["sum"], c["owner"])
        if [key(c) for c in registry.get(file, []) if c.get("part") == part] == [key(c) for c in claims]:
            return False
        claims = [c for c in registry.get(file, []) if c.get("part") != part] + [dict(c, part=part) for c in claims]
    if claims:
        registry[file] = claims
    else:
        registry.pop(file, None)
    lib.write_json(path(), {"version": VERSION, "claims": registry}, mode=0o600, newline=True)
    return True


def forget_gone(parent, owner, apply):
    """Drop `owner`'s claims on the files in a folder directly below `parent` that is not there any more; the claim on a `.bak` (core's)
    goes with the last one on its file. Nothing for a dry-run."""
    claims = load()[0] if apply else {}

    def others(file):
        return any(c["owner"] != owner and c.get("part") != "bak" for c in claims.get(file, ()))
    for file, items in claims.items():
        if sysutil.is_inside(file, parent):
            child = os.path.relpath(os.path.realpath(file), os.path.realpath(parent)).split(os.sep)[0]
            if not os.path.lexists(os.path.join(parent, child)):
                kept = [c for c in items if (others(file.removesuffix(".bak")) if c.get("part") == "bak" else c["owner"] != owner)]
                if kept != items:
                    record(file, kept, apply)


def claim_backup(bak, apply):
    """Claim `bak`, a `.bak` file lib.write_text has just created, as kind `file` under part "bak": the
    digest of its content as a string, never the content. Nothing for a dry-run, a checkout that may not
    write, or a file that is missing or not UTF-8 (a stray file is left alone, the safe direction). It never
    raises: lib.write_text, its caller, has made the copy already."""
    try:
        with open(bak, encoding="utf-8", newline="") as fh:
            text = fh.read()
        record(bak, [claim("file", [], text, "core")], apply, part="bak")
    except (OSError, UnicodeDecodeError):
        pass


def claim_ignore_line(apply, ppath, entry, suffix, repo_owned, part, owner):
    """Claim the ignore line lib.ensure_ignored(apply, ppath, entry, repo_owned) has just ensured, whose
    summary suffix is `suffix`, as the item ["line", <the line>] of the file that holds it, under `part`:
    the repository's info/exclude (lib.exclude_site) for a repo-owned project, the project's .gitignore for
    any other. Only a line plasma added is claimed: the suffix says "+exclude" or "+gitignore" when it did. A
    line that was there before is not, and one claimed on an earlier run stays claimed while a line of the
    file is still it (current's test) and loses its claim once it is not. The claims of the same part for any
    other line are kept where they are: another project's, in a shared exclude file, or another writer's.
    Nothing for a dry-run (the suffix then says "would add"), where there is no repository, or where git cannot say which file."""
    if not apply or repo_owned and not lib.in_git_repo(ppath):
        return False
    site = lib.exclude_site(ppath, entry) if repo_owned else (os.path.join(ppath, ".gitignore"), entry)
    if site is None:
        return False
    file, line = site
    mine = ["line", line]
    added = suffix.startswith(" +exclude" if repo_owned else " +gitignore")
    now = claim("item", mine, line, owner)
    prev, _ = previous(file, part)
    out, seen = [], False
    for c in prev:
        if c["kind"] == "item" and c["at"] == mine:
            seen = True
            try:
                if added or current(file, now)[0]:
                    out.append(now)
            except lib.Unreadable:  # a file that cannot be read does not hold the line
                pass
        else:
            out.append(c)
    if added and not seen:
        out.append(now)
    return record(file, out, apply, part)


def block_removable(c, current_value):
    """Whether claim `c` may be taken out of its file now. A block is plasma's whatever stands between its markers (a
    sync rewrites it, so an uninstall removes it): it is removable unless its markers are broken (value None), which
    is named and left. Any other claim is removable while it is still what plasma wrote (removable)."""
    return current_value is not None if is_block(c) else removable(c, current_value)


def claim_ignore_block(apply, file, lines, part, owner, wrote, folded=(), tag=""):
    """Claim the ignore block `lines` (gitblock.lines_for) that plasma/ignoreblock.py has put in `file`, as the item
    ["block", NAME] under `part`. `wrote`: plasma wrote or rewrote it this run; a block that was there already and is
    not claimed is the project's own and stays unclaimed (the safe direction: plasma uninstall never removes it).
    `folded`: ignore lines the block replaces, whose item ["line", L] claims of the same part are released. `tag`: the
    block of one project in a file several share; only that tag's claim is replaced. The part's other claims stay where
    they are. Nothing for a dry-run."""
    if not apply:
        return False
    now = claim("item", block_at(tag), gitblock.text_of(lines), owner)
    prev, _ = previous(file, part)
    mine = lambda c: is_block(c) and block_tag(c) == tag  # noqa: E731
    out = [c for c in prev if not mine(c) and not (is_line(c) and c["at"][1] in folded)]
    if wrote or any(mine(c) for c in prev):
        out.append(now)
    return record(file, out, apply, part)


def release_block(apply, file, part, tag=""):
    """Drop the claim of the block of `tag` of `part` in `file`; the part's other claims, other tags' blocks included,
    stay."""
    if not apply:
        return False
    prev, _ = previous(file, part)
    return record(file, [c for c in prev if not (is_block(c) and block_tag(c) == tag)], apply, part)
