"""What plasma/uninstall.py and scripts/sync/sync_system_doc.py both need to know about the project copy of
AGENT-SYSTEM.md and the pointer block in CLAUDE.md: the banner that heads the copy, the canonical doc, the
markers around the block, and the rule for a file whose markers are not one complete pair. A module with no
argv, no lib.context and no sys.path edit, so uninstall imports it instead of running the script."""
import os

from plasma import lib, sysutil

ROOT_FS = lib.ROOT.replace("\\", "/")  # forward-slash form for doc text
STACK_FS = lib.STACK.replace("\\", "/")  # the stack, where the canonical doc lives


def home_form(path):
    """`path` with HOME written `~` and the rest in forward slashes: how the pointer block names a folder under HOME. The block lands
    in files a project or plasma's own data history tracks, which every machine shares, so it must read the same wherever HOME is.
    A path outside HOME comes back exactly as given (its own separators), as the block named it before."""
    p, home = path.replace("\\", "/"), lib.HOME.replace("\\", "/").rstrip("/")
    pc, hc = (p.lower(), home.lower()) if sysutil.WINDOWS else (p, home)  # Windows names a folder in any case
    return "~" + p[len(home):] if home and (pc == hc or pc.startswith(hc + "/")) else path


ROOT_DOC = home_form(ROOT_FS)  # this checkout as the pointer block names it: forward slashes, `~` under HOME
STACK_DOC = home_form(STACK_FS)  # the stack the same way: where a project's file (config/projects/) is


def doc_text(canon):
    """The project copy's body from the canonical doc's text: `<ROOT>` is this checkout (forward slashes), so the canonical doc,
    which every machine shares, names no machine's path."""
    return canon.replace(lib.ROOT_TOKEN, ROOT_FS)


# The canonical doc is the owner's own setup, so it lives in config/. A checkout installed before it moved there still has
# it in docs/ until the owner moves it, and the engine's code runs at its SessionStart in between: docs/ is read until
# config/ has the file, so the sync never stops on a missing doc and init never writes an example over the owner's.
LEGACY = os.path.join(lib.ROOT, "docs", "AGENT-SYSTEM.md")
_REL = "docs" if os.path.exists(LEGACY) and not os.path.exists(os.path.join(lib.STACK, "config", "AGENT-SYSTEM.md")) else "config"
CANON = os.path.join(lib.ROOT if _REL == "docs" else lib.STACK, _REL, "AGENT-SYSTEM.md")


def _banner(rel):
    return ("<!-- GENERATED — DO NOT EDIT. Synced from "
            + (ROOT_FS if rel == "docs" else STACK_FS) + "/" + rel + "/AGENT-SYSTEM.md by "
            "scripts/sync/sync_system_doc.py. Edit the canonical copy in plasma. -->\n\n")


GEN_BANNER = _banner(_REL)
# Both banners a copy plasma wrote can carry: a frozen project is never re-synced, so its copy can still name the other folder.
BANNERS = (_banner("config"), _banner("docs"))

BEGIN = "<!-- BEGIN PLASMA-SYSTEM-POINTER (managed by sync_system_doc.py) -->"
END = "<!-- END PLASMA-SYSTEM-POINTER -->"
# The pair written before the pointer was renamed. Still read, never written: a file that carries it is migrated to
# BEGIN/END on the next sync, and uninstall strips it.
OLD_BEGIN = "<!-- BEGIN LIFEOS-SYSTEM-POINTER (managed by sync_system_doc.py) -->"
OLD_END = "<!-- END LIFEOS-SYSTEM-POINTER -->"


def _count(text):
    return text.count(BEGIN), text.count(END), text.count(OLD_BEGIN), text.count(OLD_END)


def block_span(text):
    """(start, end, begin_marker, end_marker) of plasma's block in `text`, new pair or old pair, or None when
    `text` holds no complete pair. Callers check marker_error first; this takes the first BEGIN and the first
    END of the pair that is present."""
    for b_mark, e_mark in ((BEGIN, END), (OLD_BEGIN, OLD_END)):
        if b_mark in text and e_mark in text:
            return text.index(b_mark), text.index(e_mark) + len(e_mark), b_mark, e_mark
    return None


def has_marker(text):
    """True when `text` holds any plasma marker, new or old."""
    return any(c for c in _count(text))


def marker_error(text):
    """Why the markers in `text` are not plasma's one complete pair, or None when they are (or there are none).
    The block is replaced from the first BEGIN to the first END, so a BEGIN quoted in prose or left orphaned
    started the replacement and the user's text up to the END went with it (found in an attack round: the
    second sync took a note away). The rule: a file whose markers are
    not one complete pair is refused and named, never guessed at. The old pair counts as plasma's too, but one
    old and one new marker in the same file is an error: the sync would otherwise leave two blocks."""
    nb, ne, ob, oe = _count(text)
    if (nb or ne) and (ob or oe):
        return "markers of both the old and the new pointer block, plasma writes one"
    if ob or oe:
        nb, ne = ob, oe
        b_mark, e_mark = OLD_BEGIN, OLD_END
    else:
        b_mark, e_mark = BEGIN, END
    if nb != ne:
        return "%d BEGIN and %d END marker(s), not one complete pair" % (nb, ne)
    if nb > 1:
        return "%d BEGIN...END pairs, plasma writes one" % nb
    if nb and text.index(e_mark) < text.index(b_mark):
        return "the END marker comes before its BEGIN"
    return None
