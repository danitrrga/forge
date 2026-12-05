"""Reach: how much of a repository depends on a file, measured from its structure, for `fwx tags audit` only. Gate and plan time
never read it: the catalogue is the input there, and this only warns where the catalogue looks too low.

Two signals, over the files `git ls-files` lists:
- fan-in: the direct importers of each tracked Python file, by `ast`, test files left out (a `test_*.py` or `*_test.py`, or a file
  under a `tests/` or `test/` folder). `import a.b` and `from a import b` credit the file the dotted name resolves to, `a/b.py`
  before `a/__init__.py`; relative imports resolve from the importing file's package. A dotted name resolves by the end of a
  file's path, so no import root is configured: when several files end the same way, the one nearest the importer wins, and a
  tie credits none. HIGH_IMPORTERS or more: high.
- hooks: every tracked file, of any kind, that a hook command of the committed `.claude/settings.json` (as HEAD holds it) names:
  critical. Hooks a generator writes outside the repository are declared in the catalogue, not found here.

Imports the standard library.
"""
import ast
import json
import os
import re
import subprocess

HIGH_IMPORTERS = 10
SETTINGS = ".claude/settings.json"


def _git(repo, *args):
    return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True, encoding="utf-8")


def tracked(repo):
    r = _git(repo, "ls-files", "-z")
    if r.returncode:
        raise OSError("git ls-files failed in %s: %s" % (repo, r.stderr.strip()))
    return [p for p in r.stdout.split("\0") if p]


def is_test(path):
    parts = path.split("/")
    name = parts[-1]
    return name.startswith("test_") or name.endswith("_test.py") or "tests" in parts[:-1] or "test" in parts[:-1]


def _dotted(path):
    """The module path of a .py file as a list: pkg/__init__.py is ["pkg"], pkg/mod.py ["pkg", "mod"]."""
    parts = path[:-3].split("/")
    return parts[:-1] if parts[-1] == "__init__" else parts


def _index(pys):
    """{dotted suffix: [files]}: every tail of every file's module path."""
    idx = {}
    for p in pys:
        mod = _dotted(p)
        for i in range(len(mod)):
            idx.setdefault(".".join(mod[i:]), []).append(p)
    return idx


def _common(a, b):
    n = 0
    for x, y in zip(a.split("/"), b.split("/")):
        if x != y:
            break
        n += 1
    return n


def _resolve(name, idx, importer):
    cands = [c for c in idx.get(name, []) if c != importer]
    if len(cands) <= 1:
        return cands[0] if cands else None
    near = sorted(cands, key=lambda c: -_common(c, importer))
    return near[0] if _common(near[0], importer) > _common(near[1], importer) else None


def _names(tree, path):
    """The dotted names a file imports, each as the list of candidates to try in order (the submodule before its package)."""
    pkg = _dotted(path)[:-1] if not path.endswith("__init__.py") else _dotted(path)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [[a.name] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = pkg[:len(pkg) - (node.level - 1)] if node.level > 1 else pkg
                base = ".".join(up + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            for a in node.names:
                out.append([x for x in (base + "." + a.name if base else a.name, base) if x])
    return out


def fan_in(repo, files=None):
    """({python file: number of distinct non-test importers}, imports resolved)."""
    pys = [p for p in (files if files is not None else tracked(repo)) if p.endswith(".py")]
    idx = _index(pys)
    counts, resolved = {}, 0
    for p in pys:
        if is_test(p):
            continue
        try:
            with open(os.path.join(repo, p), encoding="utf-8") as f:
                tree = ast.parse(f.read(), p)
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
            continue
        hit = set()
        for cands in _names(tree, p):
            for name in cands:
                target = _resolve(name, idx, p)
                if target:
                    hit.add(target)
                    resolved += 1
                    break
        for t in hit:
            counts[t] = counts.get(t, 0) + 1
    return counts, resolved


def hook_commands(repo):
    """([(event, command)] of the committed settings, or None when HEAD has no .claude/settings.json. ValueError when the file
    is not JSON or its `hooks` is not an object: a broken file is not the same as no hooks."""
    r = _git(repo, "show", "HEAD:" + SETTINGS)
    if r.returncode:
        return None
    try:
        data = json.loads(r.stdout)
    except ValueError as e:
        raise ValueError("%s at HEAD is not JSON (%s)" % (SETTINGS, e))
    hooks = (data.get("hooks") if isinstance(data, dict) else None) or {}
    if not isinstance(data, dict) or not isinstance(hooks, dict):
        raise ValueError("%s at HEAD: hooks is not an object of events" % SETTINGS)
    out = []
    for event, groups in hooks.items():
        for g in groups if isinstance(groups, list) else []:
            for h in (g.get("hooks") if isinstance(g, dict) else None) or []:
                if isinstance(h, dict) and isinstance(h.get("command"), str):
                    out.append((event, h["command"]))
    return out


def hooked(commands, files):
    """{tracked file: [events]} for each file a hook command names (as a whole path, after a `/`, a quote or a space)."""
    out = {}
    for event, cmd in commands:
        for f in files:
            if re.search(r"(?:^|[\s/\"'=])" + re.escape(f) + r"(?:$|[\s\"';&|)])", cmd):
                out.setdefault(f, [])
                if event not in out[f]:
                    out[f].append(event)
    return out
