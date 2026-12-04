#!/usr/bin/env python3
"""The small helpers of forge/lib.py that replaced copies of the same few lines in several components: json_or_error (open
as UTF-8, json.load, and the OSError or ValueError handed back for the caller to word), load_module (a file of hooks/ or
scripts/ loaded by path), user_settings and local_settings (the two settings.json paths), unreadable_projects (the names
lib.projects left out, with why). Each copy they replaced behaved the same: the sync fixture's --compare and the suites'
counts are the evidence that nothing changed; this suite pins the helpers themselves.

Written before the helpers existed and seen failing on master: "AttributeError: module 'forge.lib' has no attribute
'json_or_error'". The controls, each seen failing on a mutated lib.py: a json_or_error catching Exception, "json_or_error(None)
(a caller's bug, not an unreadable file) = (None, TypeError('expected str, bytes or os.PathLike object, not NoneType')),
want 'raised TypeError'"; one reading latin-1, "json_or_error of a file that is not UTF-8 = (..., 'NoneType'), want (None,
'UnicodeDecodeError')"; a user_settings on a HOME frozen at import, "user_settings reads HOME when called = '<the real
HOME>/.claude/settings.json', want '<tmp>/home/.claude/settings.json'"."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forge import lib  # noqa: E402


def cases(tmp):
    """(failures, how many cases ran), every file under `tmp`."""
    failures, n = [], [0]

    def want(label, got, expected):
        n[0] += 1
        if got != expected:
            failures.append("%s = %r, want %r" % (label, got, expected))

    good, utf8, bad, lst, latin = (os.path.join(tmp, f) for f in ("good.json", "utf8.json", "bad.json", "list.json", "latin.json"))
    for path, data in ((good, b'{"a": 1}'), (utf8, '{"n": "é"}'.encode("utf-8")), (bad, b"{broken"), (lst, b"[1, 2]"),
                       (latin, b'{"n": "\xe9"}')):
        with open(path, "wb") as fh:
            fh.write(data)

    want("json_or_error of an object", lib.json_or_error(good), ({"a": 1}, None))
    want("json_or_error reads UTF-8 whatever the locale", lib.json_or_error(utf8), ({"n": "é"}, None))
    want("json_or_error does no shape check (a list comes back as is)", lib.json_or_error(lst), ([1, 2], None))
    doc, e = lib.json_or_error(os.path.join(tmp, "missing.json"))
    want("json_or_error of a missing file", (doc, type(e).__name__), (None, "FileNotFoundError"))
    doc, e = lib.json_or_error(bad)
    want("json_or_error of bad JSON", (doc, type(e).__name__), (None, "JSONDecodeError"))
    doc, e = lib.json_or_error(latin)
    want("json_or_error of a file that is not UTF-8", (doc, type(e).__name__), (None, "UnicodeDecodeError"))
    doc, e = lib.json_or_error(tmp)
    want("json_or_error of a directory", (doc, isinstance(e, OSError)), (None, True))
    try:
        got = lib.json_or_error(None)
    except TypeError:
        got = "raised TypeError"
    want("json_or_error(None) (a caller's bug, not an unreadable file)", got, "raised TypeError")

    mod_path = os.path.join(tmp, "toy_module.py")
    with open(mod_path, "w") as fh:
        fh.write("LOADS = []\nLOADS.append(1)\nVALUE = 'toy'\n")
    a, b = lib.load_module("forge_toy_a", mod_path), lib.load_module("forge_toy_a", mod_path)
    want("load_module runs the file", (a.__name__, a.VALUE, a.LOADS), ("forge_toy_a", "toy", [1]))
    want("load_module loads afresh on every call (a caller that wants one copy caches it)", a is b, False)
    want("load_module puts nothing in sys.modules", "forge_toy_a" in sys.modules, False)

    real_home = lib.HOME
    try:
        lib.HOME = os.path.join(tmp, "home")
        want("user_settings reads HOME when called", lib.user_settings(), os.path.join(tmp, "home", ".claude", "settings.json"))
    finally:
        lib.HOME = real_home
    want("user_settings under another home", lib.user_settings("/elsewhere"), os.path.join("/elsewhere", ".claude", "settings.json"))
    want("local_settings", lib.local_settings("/p/app"), os.path.join("/p/app", ".claude", "settings.local.json"))
    want("local_settings of an empty project_path", lib.local_settings(""), os.path.join(".claude", "settings.local.json"))

    want("unreadable_projects", lib.unreadable_projects([("a.claude.json", "why a"), ("b.c.claude.json", "why b")]),
         {"a": "why a", "b.c": "why b"})
    want("unreadable_projects of none", lib.unreadable_projects([]), {})

    return failures, n[0]


def main():
    with tempfile.TemporaryDirectory(prefix="forge-lib-helpers-") as tmp:
        failures, n = cases(tmp)
    for msg in failures:
        print("FAIL", msg)
    print("%d failure(s) over %d cases" % (len(failures), n))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
