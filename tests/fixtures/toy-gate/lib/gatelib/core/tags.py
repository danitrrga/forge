"""A toy tag catalogue: the surface plasma guard reads from a gate provider (TagsError, validate, rank, classify, owner_merges)."""
import re

from gatelib.core import globs

FILE = ".github/tags.json"
SEVERITIES = ("low", "medium", "high", "critical")
NAME = re.compile(r"(area|surface):[a-z0-9][a-z0-9-]*\Z")
TOP_KEYS = ("schema", "about", "unmatched", "owner_merges", "tags")
TAG_KEYS = ("floor", "paths", "description")


class TagsError(ValueError):
    pass


def rank(severity):
    return SEVERITIES.index(severity)


def validate(cat, label):
    """A catalogue as the provider's real validate takes it (the same fields, the same tag names, the same refusals) or a TagsError
    `<label>: <field>: <reason>`: a toy that took more would pass a catalogue the real gate answers with an error on every PR."""
    def bad(field, reason):
        raise TagsError("%s: %s: %s" % (label, field, reason))
    if not isinstance(cat, dict):
        bad("(top)", "not a JSON object")
    for k in cat:
        if k not in TOP_KEYS:
            bad(k, "unknown field (known: %s)" % ", ".join(TOP_KEYS))
    if type(cat.get("schema")) is not int or cat["schema"] != 1:
        bad("schema", "is %r, want 1" % cat.get("schema"))
    if cat.get("unmatched") not in SEVERITIES:
        bad("unmatched", "is %r, not one of %s" % (cat.get("unmatched"), "|".join(SEVERITIES)))
    if "owner_merges" in cat and cat["owner_merges"] not in SEVERITIES:
        bad("owner_merges", "is %r, not one of %s" % (cat["owner_merges"], "|".join(SEVERITIES)))
    if not isinstance(cat.get("tags"), dict):
        bad("tags", "not an object of tags")
    for name, t in cat["tags"].items():
        field = "tags.%s" % name
        if not NAME.match(name):
            bad(field, "a tag is named area:<word> or surface:<word>")
        if not isinstance(t, dict):
            bad(field, "not an object")
        for k in t:
            if k not in TAG_KEYS:
                bad(field, "unknown field %r (known: %s)" % (k, ", ".join(TAG_KEYS)))
        if t.get("floor") not in SEVERITIES:
            bad(field + ".floor", "is %r, not one of %s" % (t.get("floor"), "|".join(SEVERITIES)))
        paths = t.get("paths")
        if not isinstance(paths, list) or not all(isinstance(g, str) and g for g in paths):
            bad(field + ".paths", "not a list of globs")
        for g in paths:
            if "{" in g:
                bad(field + ".paths", "%r: no braces; write one glob per alternative" % g)
    return cat


def owner_merges(cat):
    return cat.get("owner_merges", "critical")


def classify(paths, cat):
    sevs, named = [], set()
    for p in paths:
        held = {t: row["floor"] for t, row in cat["tags"].items() if any(globs.matches(p, g, nocase=True) for g in row["paths"])}
        named.update(held)
        sevs.append(max(held.values(), key=rank) if held else cat.get("unmatched", "medium"))
    return {"severity": max(sevs, key=rank) if sevs else "low", "tags": sorted(named)}


def line(got):
    return "%s [%s]" % (got["severity"], ", ".join(got["tags"]))
