#!/usr/bin/env python3
"""Mutation check for test_consent_guard.py: weakens consent_guard.py one rule at a time and requires the suite to
fail on every mutant. On demand (`plasma test --mutants`), as test_guard_mutants.py is.

The consent mutants moved here from test_guard_mutants.py with the consent code, each unchanged: the old text of
every one is found in consent_guard.py's consent section. Each mutant is written as the scratch checkout's
hooks/consent_guard.py beside the real guard_tool_use.py, and the suite calls `guard_tool_use.py --consent`.

Run: python3 hooks/test_consent_mutants.py
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tests"))
import sandbox  # noqa: E402

SRC = open(os.path.join(HERE, "consent_guard.py"), encoding="utf-8").read()
GUARD_SRC = open(os.path.join(HERE, "guard_tool_use.py"), encoding="utf-8").read()
TEST = os.path.join(HERE, "test_consent_guard.py")

MUTANTS = {
    # The consent window (1.1 U1a): the four named mutants first, then one per rule of the validator.
    "consent: clave desconocida aceptada":
        ('    unknown = sorted(set(obj) - set(allowed))\n    if unknown:', '    unknown = sorted(set(obj) - set(allowed))\n    if False:'),
    "consent: adapter fuera de scripts/consent aceptado":
        ('    if not real.startswith(folder + os.sep):', "    if False:"),
    "consent: the adapter's links and .. are not resolved":
        ('    real = os.path.realpath(os.path.join(root, "scripts", "consent", "omarchy") if value == "omarchy"',
         '    real = os.path.abspath(os.path.join(root, "scripts", "consent", "omarchy") if value == "omarchy"'),
    "consent: the adapter folder matched by prefix (scripts/consent-evil passes)":
        ('    if not real.startswith(folder + os.sep):', "    if not real.startswith(folder):"),
    "consent: timeout_s not checked":
        ("        if isinstance(t, bool) or not isinstance(t, int) or t <= 0:", "        if False:"),
    "consent: a rule's match not checked":
        ('            if r["match"] not in CONSENT_MATCHES:', "            if False:"),
    "consent: a rule without risks accepted":
        ('            if not r["risks"]:', "            if False:"),
    "consent: a repeated rule id accepted":
        ('or r["id"] in seen:', ":"),
    "consent: production's keys not checked":
        ('        _only_keys("production", value, PRODUCTION_KEYS)', "        pass"),
    "consent: production of the project file not checked":
        ('        err = production_error(prof["production"])', "        err = None"),
    # E7: project_path read as plasma's lib.expand reads it. Each is the negative control of its spelling.
    "consent: a <ROOT>/... project_path not expanded":
        ('    if p == "<ROOT>" or p.startswith(("<ROOT>/", "<ROOT>\\\\")):', "    if False:"),
    "consent: a ~/... project_path not expanded":
        ('    if p == "~" or p.startswith("~/") or (os.name == "nt" and p.startswith("~\\\\")):', "    if False:"),
    "consent: a project_path that is not absolute accepted":
        ("        if not os.path.isabs(pp):", "        if False:"),
    "consent: the shallowest project is the project's":
        ("    return max(inside, key=lambda p: len(p[\"project_path\"])) if inside else None",
         "    return min(inside, key=lambda p: len(p[\"project_path\"])) if inside else None"),
    "consent: a bad configuration lets the call through":
        ("        consent_error(str(e))\n    raw = sys.stdin.read()", "        return\n    raw = sys.stdin.read()"),
    # The consent window (1.1 U1b): the seven the plan names, then one per behaviour of the matching.
    "consent: refspec ignorado":
        ("    for s in specs:\n        plus, body", "    for s in []:\n        plus, body"),
    "consent: push sin refspec ignorado":
        ('    if not specs:\n        if "tags" in flags:', '    if False:\n        if "tags" in flags:'),
    "consent: --all ignorado":
        ('    if "all" in flags:\n        rem = remote or "origin"', '    if False:\n        rem = remote or "origin"'),
    "consent: refspec ilegible tratado como no producción":
        ("        if UNREADABLE_REFSPEC.search(body):", "        if False:"),
    "consent: prefijo de comando que nunca casa":
        ("    return efirst in names and ew[1:] == w[1:len(ew)]", "    return False"),
    "consent: shells anidados no mirados":
        ("    for body in consent_bodies(words):\n        if depth >= CONSENT_DEPTH:", "    for body in []:\n        if depth >= CONSENT_DEPTH:"),
    "consent: herramienta MCP nunca comparada":
        ("        named = [p for p in projects if tool in _consent_entries(p)]", "        named = []"),
    "consent: the source of a refspec decides, not its destination":
        ("        if dst not in branches:\n            continue", "        if src not in branches:\n            continue"),
    "consent: --dry-run is a push":
        ('    if "dry-run" in flags:\n        return False, []', '    if False:\n        return False, []'),
    "consent: a push of tags only is a match":
        ('        if "tags" in flags:\n            return False, []', '        if False:\n            return False, []'),
    "consent: --force does not say it rewrites":
        ('            if plus or "force" in flags:', "            if False:"),
    "consent: a cd is not followed":
        ('            moved = [_consent_dir(d, args[0] if args else "~", env) for d in dirs]', "            moved = list(dirs)"),
    "consent: git -C is not followed":
        ("                    wd = _consent_dir(d, where, env)", "                    wd = d"),
    "consent: a worktree outside the project is not resolved":
        ("            if common:\n                p = consent_project", "            if False:\n                p = consent_project"),
    "consent: a rule missing from gateway.json still matches":
        ('    push_rule, cmd_rule = rule_of.get("production.branches"), rule_of.get("production.commands")',
         '    push_rule, cmd_rule = rule_of.get("production.branches") or cfg["rules"][0], rule_of.get("production.commands") or cfg["rules"][0]'),
    "consent: git has no time cap":
        ("proc.communicate(timeout=GIT_CAP_S)", "proc.communicate(timeout=None)"),
    # The consent window (1.1 U1c): the four the plan names, then one per behaviour of the request and the cap.
    "consent: desatendido abre ventana":
        ('    if os.environ.get("PLASMA_CONSENT") == "unattended":', "    if False:"),
    "consent: una salida distinta de 0 se toma como sí":
        ('    return {0: "approved", 1: "declined", 4: "timeout"}.get(code, "error"), (', '    return "approved", ('),
    "consent: el tope vencido se toma como sí":
        ('            proc.wait()\n            return "timeout", ""', '            proc.wait()\n            return "approved", ""'),
    "consent: el registro no se escribe":
        ('            os.write(fd, line.encode("utf-8"))', "            pass"),
    "consent: the request is left on disk":
        ("            shutil.rmtree(folder, ignore_errors=True)", "            pass"),
    "consent: the request is readable by others":
        ("os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)", "os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)"),
    "consent: a missing adapter is taken as a yes":
        ('    if not (os.path.isfile(adapter) and os.access(adapter, os.X_OK)):\n        finish("error"',
         '    if not (os.path.isfile(adapter) and os.access(adapter, os.X_OK)):\n        return\n        finish("error"'),
    "consent: adapter exit 3 taken as declined":
        ('.get(code, "error"), (', '.get(code, "declined"), ('),
    "consent: adapter stderr dropped":
        ('        reason = _one_line(fh.read(4096).decode("utf-8", "replace").strip().split("\\n")[0], CONSENT_COMMAND_LOG)', '        reason = ""'),
    # The adapter's killpg, not the git cap's (the same line, 4 columns left, came first and was the one mutated).
    "consent: the adapter is left running after the cap":
        ("            try:\n                os.killpg(proc.pid, signal.SIGKILL)", "            try:\n                proc.kill()"),
    # Rejections the CodeRabbit round of the move added: a tool event that cannot be read, and a project file that
    # cannot be read or has no project_path, each refused instead of waved through.
    "consent: stdin that does not parse lets the call through":
        ('        consent_error("the hook\'s stdin is not a JSON tool event', '        return\n        consent_error("the hook\'s stdin is not a JSON tool event'),
    "consent: stdin that is not an object lets the call through":
        ("    if not isinstance(payload, dict):\n        consent_error(", "    if not isinstance(payload, dict):\n        return\n        consent_error("),
    "consent: a project file that cannot be read is skipped":
        ('            raise ValueError("%s cannot be read (%s: %s), so the guard', '            continue\n            raise ValueError("%s cannot be read (%s: %s), so the guard'),
    "consent: a project file without project_path is skipped":
        ('            raise ValueError("%s has no project_path string', '            continue\n            raise ValueError("%s has no project_path string'),
}

# Mutants of guard_tool_use.py's hand-over, each written beside the unmutated consent_guard.py.
GUARD_MUTANTS = {
    # The except removed (narrowed to an exception the load never raises): a consent_guard.py that cannot be loaded
    # crashes with exit 1, which does not block, instead of refusing with CONSENT_ERROR and exit 2.
    "hand-over: a consent_guard.py that cannot be loaded crashes instead of refusing":
        ("        entry = mod.consent_main\n    except Exception as e:", "        entry = mod.consent_main\n    except ZeroDivisionError as e:"),
    # A consent_main that is not a function is not refused: entry() raises TypeError outside the try, exit 1.
    "hand-over: a consent_main that is not a function crashes instead of refusing":
        ("        if not callable(mod.consent_main):", "        if False:"),
}


def place(tmp, label, text, guard_text=GUARD_SRC):
    """Writes text as <tmp>/<label>/hooks/consent_guard.py next to a copy of the real guard_tool_use.py, the layout
    of a plasma checkout: `guard_tool_use.py --consent` loads the consent_guard.py beside it, and both find plasma
    from their own location, so a mutant written anywhere else would fail every case and count as killed. Returns
    the guard's path, the entry point the suite calls."""
    d = os.path.join(tmp, label, "hooks")
    os.makedirs(d)
    open(os.path.join(d, "consent_guard.py"), "w", encoding="utf-8").write(text)
    path = os.path.join(d, "guard_tool_use.py")
    open(path, "w", encoding="utf-8").write(guard_text)
    return path


def run_mutant(item):
    """Writes one mutant (of consent_guard.py, or of guard_tool_use.py when `of_guard`) and runs the suite against it,
    stopping at its first failure."""
    i, name, old, new, tmp, of_guard = item
    if of_guard:
        return name, suite_verdict(place(tmp, "m%03d" % i, SRC, GUARD_SRC.replace(old, new, 1)))
    return name, suite_verdict(place(tmp, "m%03d" % i, SRC.replace(old, new, 1)))


# The suite's own fail-fast line (test_consent_guard.py's main): a run that ends any other way did not fail a case.
FAIL_FAST = "FAILED (fail-fast): "


def verdict(returncode, stdout):
    """What one suite run says about the guard it ran against: "killed" only on the suite's explicit fail-fast failure
    (exit 1 and its marker), "survived" on exit 0, and "inconclusive" for anything else (a signal, a crash, a traceback),
    which is not a kill: a mutant that crashed the suite was never shown to be caught by a case. Red before (a mutant
    that SIGKILLs the suite, added as a control): it was counted "killed", as was every nonzero exit."""
    if returncode == 1 and FAIL_FAST in stdout:
        return "killed"
    return "survived" if returncode == 0 else "inconclusive"


def suite_verdict(guard_path):
    """Runs the suite in-process and fail-fast against guard_path and gives its verdict. Its
    temp dirs go beside the mutant's dir, never inside the checkout the guard protects, so a
    fail-fast exit leaves nothing the harness does not remove. The umask is fixed at 022: under
    077 a request created 0666 is 0600 all the same, and the mutant that makes it readable by
    others survived (red before, the harness run under `umask 077`: "SURVIVED  consent: the
    request is readable by others")."""
    tmpdir = os.path.dirname(os.path.dirname(guard_path)) + "-tmp"
    os.makedirs(tmpdir)
    r = subprocess.run([sys.executable, TEST], capture_output=True, text=True, umask=0o022,
                       env=dict(os.environ, GUARD_UNDER_TEST=guard_path, TMPDIR=tmpdir,
                                GUARD_TEST_FAIL_FAST="1", GUARD_TEST_INPROC="1"))
    return verdict(r.returncode, r.stdout)


def main():
    # verdict's negative controls: a run killed by a signal, a crash with exit 1 but no fail-fast line, and any other
    # exit are no kill.
    for rc, out, want in ((1, FAIL_FAST + "x", "killed"), (0, "all pass", "survived"), (-9, "", "inconclusive"),
                          (1, "Traceback (most recent call last):", "inconclusive"), (2, FAIL_FAST + "x", "inconclusive")):
        if verdict(rc, out) != want:
            print("verdict(%r, %r) is %r, want %r" % (rc, out, verdict(rc, out), want))
            return 1
    tmp = sandbox.mkdtemp("guard-mut-")
    missing, work = [], []
    every = [(n, m, False) for n, m in MUTANTS.items()] + [(n, m, True) for n, m in GUARD_MUTANTS.items()]
    for i, (name, (old, new), of_guard) in enumerate(every):
        # Exactly once: replace(old, new, 1) mutates the first of several, which may be the wrong place (red before:
        # "NOT APPLIED (its text occurs 2 times, want 1): consent: the adapter is left running after the cap", whose
        # first occurrence was the git cap's killpg, not the adapter's).
        n = (GUARD_SRC if of_guard else SRC).count(old)
        if n != 1:
            missing.append((name, n))
        else:
            work.append((i, name, old, new, tmp, of_guard))
    if missing:
        for name, n in missing:
            print("  NOT APPLIED (its text occurs %d times, want 1): %s" % (n, name))
        print("mutants: %d, not applied: %d; none run" % (len(every), len(missing)))
        sandbox.cleanup(["not applied"])
        return 1
    # The in-process mode must pass against the real guard first, in the same layout as the
    # mutants. Otherwise a mode or a location that fails everything would count every mutant
    # as killed.
    base = suite_verdict(place(tmp, "unmutated", SRC))
    if base != "survived":
        print("the suite does not pass against the unmutated consent_guard.py in the in-process mode (%s); "
              "no mutant result would mean anything" % base)
        sandbox.cleanup(["unmutated"])
        return 1
    survived, inconclusive = [], []
    # Mutants run side by side; each suite stops at its first failing case to keep runtime bounded.
    with ThreadPoolExecutor(max_workers=max(2, os.cpu_count() or 2)) as pool:
        for name, got in pool.map(run_mutant, work):
            print("  %-12s  %s" % ({"killed": "killed", "survived": "SURVIVED"}.get(got, "INCONCLUSIVE"), name))
            if got == "survived":
                survived.append(name)
            elif got != "killed":
                inconclusive.append(name)
    print("mutants: %d, survived: %d, inconclusive: %d" % (len(every), len(survived), len(inconclusive)))
    failed = not MUTANTS or not GUARD_MUTANTS or survived or inconclusive
    sandbox.cleanup(failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
