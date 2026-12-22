#!/usr/bin/env python3
"""The design-token add-on (plugins/design/addons/design-tokens, `kit.py render --with design-tokens`):
rendered into a toy repo whose token CSS holds two colour tokens, then run with node's own test
runner against a real ESLint, eslint-plugin-tailwindcss and Tailwind v4.

Those packages are not plasma's, and neither is the source project's. The toy's node_modules is a link to
the one `kit.py deps` installs: pnpm at the versions of addons/design-tokens/lint-deps/'s lockfile,
in ~/.cache/plasma/design-lint ($PLASMA_DESIGN_LINT_CACHE moves it). $DESIGN_LINT_NODE_MODULES, when
set, names a node_modules to use instead, and one that lacks the packages FAILS. Where the packages
cannot be installed for want of pnpm or the registry, the test prints "NOT RUN: <why>" and exits 77,
which `plasma test` shows as a WARN; an install that fails with the registry reachable is a FAIL.
Either way it never reads as a pass: a skip could pass without running.

Green: `node --test tools/design-lint/` passes in the toy, and prints how many tokens, source
files and RuleTester cases it inspected, each above zero. `eslint` on a file with an invented class
exits 1; on a file with only an arbitrary value (`p-[3px]`) it exits 0 and says warning.

The ratchet (the spec's piece 5): in a copy holding a phantom class, a raw colour and a palette colour
(three errors, in two files) and an arbitrary value (a warning), `eslint --suppress-all` exits 0 and
writes eslint-suppressions.json counting the three errors in two files and none of the warning
(suppressions are for errors only); a rerun exits 0; a new file with a violation exits 1 naming it; a
file that already had one and gains a second exits 1; the same copy without the suppressions file
exits 1. The test prints the counts it saw and fails when either is not the one above.

Each control breaks one thing in a copy of the toy and the run must fail naming it:
  rgb out of the colour pattern          rules.test.mjs: "Should have 1 error but had 0"
  phantom rule off in config.mjs         phantom.test.mjs: "is not at error"
  arbitrary-value rule at error          phantom.test.mjs: "is not at warn"
  tokens only in :root, none in @theme   phantom.test.mjs: "no --color-* token in an @theme block"
  token CSS an empty file                phantom.test.mjs: the same message
  source globs that match nothing        phantom.test.mjs: "no file matches"
  a class the CSS really defines         phantom.test.mjs: "zz-phantom-probe-9z was not reported as a phantom class"
Seen failing first, before the cache (before the cache existed): under `unshare -rn` with an empty cache the test
exited 0 with "0 failure(s)", because it had linked the source project's node_modules, which plasma must not
need; test_kit.py's test_deps holds the offline case now. Before `kit.py --with` existed: "kit.py: error: unrecognized arguments: --with
design-tokens"; and with the toy's eslint.config not enabling JSX, "Parsing error: Unexpected token <"
(the probe then reported no rule at all, so phantom.test.mjs now fails on a fatal message too)."""
import json
import os
import shutil
import subprocess
import sys

KIT = os.path.dirname(os.path.realpath(__file__))
PLASMA = os.path.dirname(KIT)
sys.path.insert(0, os.path.join(PLASMA, "tests"))
sys.path.insert(0, KIT)
import kit  # noqa: E402
import sandbox  # noqa: E402

failures = []
NEEDED = kit.LINT_NEEDED
not_run = []
CSS = '@import "tailwindcss";\n@theme {\n  --color-brand: #123456;\n  --color-surface: #fafafa;\n}\n'
CONFIG_TS_TO_JS = (
    ("./src/app/globals.css", "./src/app.css"),
    ("'src/**/*.{ts,tsx,js,jsx}'", "'src/**/*.{js,jsx}'"),
    ("'src/__design_probe__.tsx'", "'src/__design_probe__.jsx'"),
)
# Flat config reads JSX only when told to: the project's own block, as a real project has one.
ESLINT_CONFIG = ("import { designTokens } from './tools/design-lint/config.mjs';\n"
                 "export default [{ files: ['**/*.{js,jsx}'], languageOptions: "
                 "{ parserOptions: { ecmaFeatures: { jsx: true } } } }, ...designTokens];\n")


def env():
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(sandbox.GIT_ENV, NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1")
    return e


def run(args, cwd=None):
    r = subprocess.run(args, cwd=cwd, env=env(), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def modules():
    """The node_modules directory the toy links to, or None after recording why not: a failure,
    or in not_run when the packages cannot be installed here."""
    given = os.environ.get("DESIGN_LINT_NODE_MODULES")
    if given:
        missing = [n for n in NEEDED if not os.path.isdir(os.path.join(given, n))]
        if missing:
            failures.append("%s lacks %s: DESIGN_LINT_NODE_MODULES wants a node_modules with eslint 9, "
                            "eslint-plugin-tailwindcss 4 and tailwindcss 4" % (given, ", ".join(missing)))
            return None
        return given
    found, bad = kit.lint_modules()
    if bad and bad[0] == kit.NOT_RUN:
        not_run.append(bad[1])
    elif bad:
        failures.append("kit.py deps: %s" % bad[1])
    return found


def write(d, rel, text):
    p = os.path.join(d, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def edit(d, rel, old, new):
    p = os.path.join(d, rel)
    with open(p, encoding="utf-8") as f:
        text = f.read()
    if old not in text:
        failures.append("setup: %r is not in %s" % (old, rel))
        return
    write(d, rel, text.replace(old, new, 1))


def toy(deps):
    """A git repo holding the add-on as `kit.py render --with design-tokens` writes it, a two-token
    CSS, one source file and an eslint.config that imports the project block."""
    d = sandbox.mkdtemp("design-tokens-")
    run(["git", "init", "-q", "-b", "main", d])
    rc, out = run([sys.executable, os.path.join(KIT, "kit.py"), "render", "--into", d, "--runtime", "node",
                   "--with", "design-tokens"])
    if rc:
        failures.append("render --with design-tokens: exit %d: %s" % (rc, out.strip()))
        return None
    for old, new in CONFIG_TS_TO_JS:
        edit(d, "tools/design-lint/config.mjs", old, new)
    write(d, "src/app.css", CSS)
    write(d, "src/Card.jsx", 'export const Card = () => <div className="bg-brand text-surface p-4" />;\n')
    write(d, "eslint.config.mjs", ESLINT_CONFIG)
    write(d, "package.json", '{"type": "module"}\n')
    os.symlink(deps, os.path.join(d, "node_modules"))
    return d


def copy(src):
    d = sandbox.mkdtemp("design-tokens-ctl-")
    shutil.copytree(src, d, dirs_exist_ok=True, symlinks=True)
    return d


def node_test(d):
    return run(["node", "--test", "tools/design-lint/"], cwd=d)


def eslint(d, rel):
    return run(["node", "node_modules/eslint/bin/eslint.js", rel], cwd=d)


def ratchet(src):
    """The bulk-suppression ratchet over a copy of the toy that holds one violation of each rule."""
    d = copy(src)
    write(d, "src/Phantom.jsx", 'export const P = () => <div className="zz-phantom-probe-9z" />;\n')
    write(d, "src/Arbitrary.jsx", 'export const A = () => <div className="p-[3px] bg-brand" />;\n')
    write(d, "src/Colour.jsx", 'export const C = () => <div style={{ color: "#fff" }} className="bg-blue-500" />;\n')
    rc, out = eslint(d, "src")
    if rc != 1:
        failures.append("ratchet: eslint before suppressing: exit %d, want 1: %s" % (rc, out.strip()[-600:]))
    rc, out = run(["node", "node_modules/eslint/bin/eslint.js", "src", "--suppress-all"], cwd=d)
    if rc != 0:
        failures.append("ratchet: eslint --suppress-all: exit %d, want 0: %s" % (rc, out.strip()[-600:]))
    try:
        with open(os.path.join(d, "eslint-suppressions.json"), encoding="utf-8") as f:
            held = json.load(f)
    except (OSError, ValueError) as e:
        failures.append("ratchet: eslint-suppressions.json not written: %s" % e)
        return
    counts = {(f, r): v["count"] for f, rules in held.items() for r, v in rules.items()}
    print("ratchet: %d violation(s) suppressed over %d file(s)" % (sum(counts.values()), len(held)))
    if sorted(counts) != [("src/Colour.jsx", "design/no-palette-colour"), ("src/Colour.jsx", "design/no-raw-colour"),
                          ("src/Phantom.jsx", "tailwindcss/no-custom-classname")] or set(counts.values()) != {1}:
        failures.append("ratchet: suppressions %s, want one each of the three error rules over Colour.jsx and Phantom.jsx" % counts)
    rc, out = eslint(d, "src")
    if rc != 0 or "design/no-raw-colour" in out:
        failures.append("ratchet: a rerun over the suppressed code: exit %d, want 0: %s" % (rc, out.strip()[-600:]))
    write(d, "src/New.jsx", 'export const N = () => <div style={{ color: "#abc" }} />;\n')
    rc, out = eslint(d, "src")
    if rc != 1 or "src/New.jsx" not in out or "design/no-raw-colour" not in out:
        failures.append("ratchet: a new file with a raw colour: exit %d, want 1 naming src/New.jsx: %s" % (rc, out.strip()[-600:]))
    os.remove(os.path.join(d, "src", "New.jsx"))
    write(d, "src/Colour.jsx", 'export const C = () => <div style={{ color: "#fff" }} className="bg-blue-500 text-white" />;\n')
    rc, out = eslint(d, "src")
    if rc != 1 or "text-white" not in out:
        failures.append("ratchet: a file that gains a second palette colour: exit %d, want 1 naming text-white: %s" % (rc, out.strip()[-600:]))
    os.remove(os.path.join(d, "eslint-suppressions.json"))
    write(d, "src/Colour.jsx", 'export const C = () => <div style={{ color: "#fff" }} className="bg-blue-500" />;\n')
    rc, out = eslint(d, "src")
    if rc != 1:
        failures.append("control ratchet: without eslint-suppressions.json: exit %d, want 1" % rc)


def control(src, label, needle, change):
    """Break a copy of the toy with `change`; the node tests must fail and name `needle`."""
    d = copy(src)
    change(d)
    rc, out = node_test(d)
    if rc == 0 or needle not in out:
        failures.append("control %s: exit %d without %r: %s" % (label, rc, needle, out.strip()[-1200:]))


def main():
    if not shutil.which("node"):
        failures.append("node not found")
    deps = modules() if not failures else None
    d = toy(deps) if deps else None
    if d:
        rc, out = node_test(d)
        if rc:
            failures.append("design-lint tests in the toy: exit %d: %s" % (rc, out.strip()[-2000:]))
        for line in ("2 colour token(s) in ./src/app.css", "1 source file(s) matched by src/**/*.{js,jsx}",
                     "RuleTester case(s) over 3 rule(s)"):
            if line not in out:
                failures.append("the tests did not print %r: %s" % (line, out.strip()[-1200:]))
        write(d, "src/Phantom.jsx", 'export const P = () => <div className="zz-phantom-probe-9z" />;\n')
        write(d, "src/Arbitrary.jsx", 'export const A = () => <div className="p-[3px] bg-brand" />;\n')
        rc, out = eslint(d, "src/Phantom.jsx")
        if rc != 1 or "tailwindcss/no-custom-classname" not in out:
            failures.append("eslint on an invented class: exit %d, want 1 naming no-custom-classname: %s" % (rc, out.strip()))
        rc, out = eslint(d, "src/Arbitrary.jsx")
        if rc != 0 or "warning" not in out or "tailwindcss/no-arbitrary-value" not in out:
            failures.append("eslint on p-[3px]: exit %d, want 0 with a no-arbitrary-value warning: %s" % (rc, out.strip()))
        write(d, "src/Colour.jsx", 'export const C = () => <div style={{ color: "#fff" }} className="bg-blue-500" />;\n')
        rc, out = eslint(d, "src/Colour.jsx")
        if rc != 1 or "design/no-raw-colour" not in out or "design/no-palette-colour" not in out:
            failures.append("eslint on #fff and bg-blue-500: exit %d, want 1 naming both design rules: %s" % (rc, out.strip()))
        ratchet(d)
        for f in ("Phantom", "Arbitrary", "Colour"):
            os.remove(os.path.join(d, "src", f + ".jsx"))
        lint = "tools/design-lint/"
        control(d, "rgb out of the colour pattern", "Should have 1 error but had 0",
                lambda c: edit(c, lint + "rules.mjs", "(?:rgba?|hsla?|", "(?:hsla?|"))
        control(d, "phantom rule off", "is not at error",
                lambda c: edit(c, lint + "config.mjs", "'tailwindcss/no-custom-classname': ['error'",
                               "'tailwindcss/no-custom-classname': ['off'"))
        control(d, "arbitrary value at error", "is not at warn",
                lambda c: edit(c, lint + "config.mjs", "'tailwindcss/no-arbitrary-value': 'warn'",
                               "'tailwindcss/no-arbitrary-value': 'error'"))
        control(d, "tokens only in :root", "no --color-* token in an @theme block",
                lambda c: write(c, "src/app.css", '@import "tailwindcss";\n:root {\n  --color-brand: #123456;\n}\n'))
        control(d, "empty token CSS", "no --color-* token in an @theme block",
                lambda c: write(c, "src/app.css", ""))
        control(d, "globs that match nothing", "no file matches",
                lambda c: edit(c, lint + "config.mjs", "'src/**/*.{js,jsx}'", "'nowhere/**/*.{js,jsx}'"))
        control(d, "a class the CSS really defines", "zz-phantom-probe-9z",
                lambda c: write(c, "src/app.css", CSS + "@utility zz-phantom-probe-9z { color: red; }\n"))
    for m in failures:
        print("FAIL", m)
    print("%d failure(s)" % len(failures))
    sandbox.cleanup(failures)
    if not failures and not_run:
        print("NOT RUN: %s" % not_run[0])
        sys.exit(kit.NOT_RUN)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
