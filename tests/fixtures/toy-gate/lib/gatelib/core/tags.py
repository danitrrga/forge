"""A toy tag catalogue: the surface forge guard reads from a gate provider (TagsError, validate, rank, classify, owner_merges)."""
from gatelib.core import globs

FILE = ".github/tags.json"
SEVERITIES = ("low", "medium", "high", "critical")


class TagsError(ValueError):
    pass


def rank(severity):
    return SEVERITIES.index(severity)


def validate(cat, label):
    if not isinstance(cat, dict) or cat.get("schema") != 1:
        raise TagsError("%s: schema: is %r, want 1" % (label, cat.get("schema") if isinstance(cat, dict) else cat))
    for name in ("unmatched", "owner_merges"):
        if name in cat and cat[name] not in SEVERITIES:
            raise TagsError("%s: %s: is %r, want one of %s" % (label, name, cat[name], ", ".join(SEVERITIES)))
    tags = cat.get("tags")
    if not isinstance(tags, dict):
        raise TagsError("%s: tags: is not a table" % label)
    for tag, row in tags.items():
        if not (isinstance(row, dict) and row.get("floor") in SEVERITIES and isinstance(row.get("paths"), list)):
            raise TagsError("%s: tags.%s: wants a floor and a list of paths" % (label, tag))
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
