#!/usr/bin/env python3
"""plasma/hooks.py SECRET_DENY: a platform-aware builder, Claude Code's own OAuth store in the list, and the
`secret deny` row of `plasma doctor`. Runs in-process against a toy HOME; nothing real is read or written.

1. hooks.secret_deny(root, windows): on Windows an absolute path is written `//<drive, lower-case>/<rest, forward
   slashes>` (measured on native Windows, Claude Code 2.1.335: `Read(//c/work/a/plasma/credentials/**)` refuses the
   file; `/C:\\...` and `/c/...` do not, docs/harness-facts.md). Elsewhere the output is what `"/%s/..." % ROOT` always gave,
   byte for byte (the Linux list is spelled out below, not taken from hooks.py). The platform is a parameter, so both
   forms are tested here on Linux. `~/` rules are the same on both (`~` is %USERPROFILE%, measured).
   Seen failing on master (this file against its plasma/hooks.py), the first lines:
     FAIL windows form: raised AttributeError: module 'plasma.hooks' has no attribute 'secret_deny'
     FAIL the OAuth store is denied to Read -- missing Read(~/.claude/.credentials.json)
     FAIL doctor row: no `secret deny` row in cli.CHECKS
2. Read(~/.claude/.credentials.json), Claude Code's own OAuth store, is a rule (it was in none).
3. The `secret deny` row: FAIL naming the fix when the user-scope settings.json lacks a SECRET_DENY rule (or is not
   there, or does not parse, or holds a `permissions` or `deny` that is not an object or a list, `null` included: the
   fix is then by hand, since plasma sync leaves that shape alone); PASS saying how many rules it looked at. There is no
   SKIP: SECRET_DENY is built when hooks is imported, so a root the builder refuses raises ValueError there, before the
   row can run.
Negative controls, each mutation put back, each seen red: the old `"/%s/..." % ROOT` form for a Windows root (1: the
two root rules come out `/C:\\work\\...`); the drive letter left upper-case (1); the OAuth rule dropped (the rule
check and the row's PASS); the row comparing none of the rules (the FAIL checks)."""
import importlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("secret-deny-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, sysutil  # noqa: E402

lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import hooks  # noqa: E402
from plasma import cli  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
SETTINGS = os.path.join(HOME, ".claude", "settings.json")
hooks.USER_SETTINGS = SETTINGS
failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:600])


def build(root, windows):
    try:
        return hooks.secret_deny(root, windows=windows)
    except Exception as e:  # a missing builder is a red check, not a traceback
        return "raised %s: %s" % (type(e).__name__, e)


# The 20 rules, spelled out: the 24 there were, less the four of ~/.hindsight/ when Hindsight left.
HOME_RULES = [
    "Read(~/.claude.json*)", "Read(~/.claude/.credentials.json)",
    "Read(//**/.mcp.json)", "Read(//**/.codex/config.toml)",
    "Read(~/.npmrc)", "Read(~/.config/gh/hosts.yml)", "Read(~/.git-credentials)",
    "Read(~/.local/share/com.vercel.cli/**)", "Read(~/.vercel/auth.json)", "Read(~/.supabase/access-token)",
    "Read(~/.aws/credentials)", "Read(~/.aws/config)", "Read(~/.kube/config)", "Read(~/.docker/config.json)",
    "Read(~/.ssh/id_rsa)", "Read(~/.ssh/id_ed25519)", "Read(~/.ssh/id_ecdsa)", "Read(~/.ssh/id_dsa)"]


def spelled(cred, secrets):
    return [cred, secrets] + HOME_RULES


# 1. Linux and macOS: a POSIX root is `/` + root, as `"/%s/credentials/**" % ROOT` gave: byte for byte.
posix = build("/srv/a/engine", False)
check("posix form", posix == spelled("Read(//srv/a/engine/credentials/**)", "Read(//srv/a/engine/config/secrets*)"), posix)
def this_machine():
    try:
        return hooks.secret_deny(hooks.ROOT, os.name == "nt", stack=lib.home_paths(lib.STACK), machine=lib.home_paths(lib.MACHINE))
    except Exception as e:
        return "raised %s: %s" % (type(e).__name__, e)


check("the module's SECRET_DENY is the builder's output for this machine", hooks.SECRET_DENY == this_machine(),
      (hooks.SECRET_DENY[:5], this_machine() if isinstance(this_machine(), str) else ""))

# 2. Windows: //<drive lower-case>/<rest with forward slashes>.
want_win = spelled("Read(//c/work/a/engine/credentials/**)", "Read(//c/work/a/engine/config/secrets*)") + hooks.WINDOWS_STORES
for label, root in (("backslashes", "C:\\work\\a\\engine"), ("forward slashes", "C:/work/a/engine"),
                    ("lower-case drive", "c:\\work\\a\\engine"), ("trailing separator", "C:\\work\\a\\engine\\"),
                    ("mixed separators", "C:\\work/a\\engine")):
    got = build(root, True)
    check("windows form: %s" % label, got == want_win, got if isinstance(got, str) else got[:2])
got = build("D:\\work\\engine", True)
check("windows form: another drive, upper-case letter lowered",
      isinstance(got, list) and got[:2] == ["Read(//d/work/engine/credentials/**)", "Read(//d/work/engine/config/secrets*)"], got)
got = build("C:\\work\\a\\engine", True)
bad = [r for r in got if "\\" in r or "C:" in r or r.startswith("Read(/C")] if isinstance(got, list) else got
check("windows form: no backslash, no drive colon, no upper-case drive in any rule (the forms Claude Code does not refuse)",
      bad == [], bad)
old = "Read(/%s/credentials/**)" % "C:\\work\\a\\engine"
check("control: the old formula on a Windows root is the form Claude Code does not refuse, and not the builder's",
      old == "Read(/C:\\work\\a\\engine/credentials/**)" and old not in (got if isinstance(got, list) else []), old)
# `~/` and `//**/` rules are the same on both platforms, and so are their order and number; Windows then adds its stores
# (tests/test_deny_paths.py holds that they are Windows-only).
if isinstance(posix, list) and isinstance(got, list):
    check("the platform changes the two root rules only, then Windows adds its stores",
          posix[2:] + hooks.WINDOWS_STORES == got[2:] and len(posix) == 20, (len(posix), len(got)))
# A root the form cannot name is an error, never a guess: `/C:\...` would be a rule that refuses nothing.
for label, root in (("a POSIX root", "/srv/a/plasma"), ("a UNC path", "\\\\server\\share\\plasma"), ("a relative path", "plasma")):
    got = build(root, True)
    check("windows form: %s is a ValueError" % label,
          isinstance(got, str) and got.startswith("raised ValueError"), got if isinstance(got, str) else got[:2])
# The platform is the argument's: the same call under both values differs on the root rules only, in one process.
check("an injected platform, not os.name", build("C:\\a\\b", True) != build("C:\\a\\b", False), "same output for both")

# 3. The OAuth store.
check("the OAuth store is denied to Read -- missing Read(~/.claude/.credentials.json)",
      "Read(~/.claude/.credentials.json)" in hooks.SECRET_DENY, hooks.SECRET_DENY)
check("SECRET_DENY has no duplicate", len(set(hooks.SECRET_DENY)) == len(hooks.SECRET_DENY)
      == 23 + (len(hooks.WINDOWS_STORES) if os.name == "nt" else 0), len(hooks.SECRET_DENY))


# 4. The doctor row.
def put(doc):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS, "w", encoding="utf-8") as fh:
        fh.write(doc if isinstance(doc, str) else json.dumps(doc))


def row():
    try:
        return cli.secret_deny_row()
    except Exception as e:
        return lib.Result("RAISED", "secret deny", "%s: %s" % (type(e).__name__, e))


def drop():
    if os.path.exists(SETTINGS):
        os.remove(SETTINGS)


check("doctor row: no `secret deny` row in cli.CHECKS",
      {n: c for n, c, _ in cli.CHECKS}.get("secret deny") is getattr(cli, "secret_deny_row", 0), [n for n, _, _ in cli.CHECKS])
every = list(hooks.SECRET_DENY)
put({"theme": "dark", "permissions": {"deny": ["Read(//x/foreign)"] + every}})
r = row()
check("doctor row: every rule there is a PASS that says how many it looked at",
      r.level == "PASS" and "%d rule" % len(every) in r.detail, (r.level, r.detail))
for gone in every:  # each rule, one at a time
    put({"permissions": {"deny": [x for x in every if x != gone]}})
    r = row()
    check("doctor row: %s missing is a FAIL naming it and the fix" % gone,
          r.level == "FAIL" and gone in r.detail and "plasma sync --apply --all" in r.detail and "1 of %d" % len(every) in r.detail,
          (r.level, r.detail))
put({"permissions": {"deny": every[:5]}})
r = row()
check("doctor row: several missing, all counted", r.level == "FAIL" and ("%d of %d" % (len(every) - 5, len(every))) in r.detail,
      (r.level, r.detail))
put({"theme": "dark"})
r = row()
check("doctor row: no permissions at all is a FAIL (the Windows machine's state)", r.level == "FAIL" and "plasma sync" in r.detail,
      (r.level, r.detail))
for label, doc in (("deny is a string", {"permissions": {"deny": "Read(//x)"}}), ("permissions is a list", {"permissions": ["x"]}),
                   ("the file does not parse", "{not json")):
    put(doc)
    r = row()
    check("doctor row: %s is a FAIL, not a PASS over nothing" % label, r.level == "FAIL", (r.level, r.detail))
# A shape plasma sync leaves alone ("! permissions is not an object, left alone"; `null` included, which setdefault keeps) must
# not be sent to `plasma sync --apply --all`, which cannot repair it: the fix is by hand, then sync.
# Seen failing on the previous commit (a null key was read as an absent one):
#   FAIL doctor row: permissions is null: the fix is by hand, then plasma sync -- ('FAIL', '24 of 24 secret-read deny rules
#        are missing from ~/.claude/settings.json: Read(//tmp/...
#   FAIL doctor row: deny is null: the fix is by hand, then plasma sync -- (the same)
for label, doc in (("permissions is null", {"permissions": None}), ("deny is null", {"permissions": {"deny": None}}),
                   ("deny is a string", {"permissions": {"deny": "Read(//x)"}}), ("permissions is a list", {"permissions": ["x"]}),
                   ("deny is an object", {"permissions": {"deny": {}}})):
    put(doc)
    r = row()
    check("doctor row: %s: the fix is by hand, then plasma sync" % label,
          r.level == "FAIL" and "by hand" in r.detail and "permissions.deny" in r.detail and r.detail.rstrip().endswith("then plasma sync --apply --all"),
          (r.level, r.detail))
for label, doc in (("permissions is absent", {"theme": "dark"}), ("deny is absent", {"permissions": {"allow": []}})):
    put(doc)
    r = row()  # a key that is not there is what sync does fix
    check("doctor row: %s: sync alone is the fix (control: the by-hand wording is only for a wrong shape)" % label,
          r.level == "FAIL" and "by hand" not in r.detail and r.detail.endswith("-- plasma sync --apply --all"), (r.level, r.detail))
drop()
r = row()
check("doctor row: no settings.json is a FAIL naming the fix", r.level == "FAIL" and "plasma sync --apply --all" in r.detail,
      (r.level, r.detail))

# 5. The two homes (14.2): the secrets are in `~/.plasma/credentials` and `<stack>/config/secrets*`, whatever the engine's path is.
# Seen failing before the change (this section against the previous hooks.py, codex.py and agy.py):
#   FAIL two homes, posix: no rule for ~/.plasma/credentials/** -- raised TypeError: secret_deny() got an unexpected keyword argument 'stack'
#   FAIL codex rules: no pattern for ~/.plasma/credentials -- (the paths name <engine>/credentials only)
#   FAIL agy rules: no read_file for ~/.plasma/credentials -- (the paths name <engine>/credentials only)
def homes(root, stack, machine, windows):
    try:
        return hooks.secret_deny(root, windows=windows, stack=[stack], machine=[machine])
    except Exception as e:
        return "raised %s: %s" % (type(e).__name__, e)


SN = "stack"  # the stack's folder name in a path these rules name
got = homes("/srv/a/engine", "/srv/h/" + SN, "/srv/h/.plasma", False)
want = ["Read(//srv/h/.plasma/credentials/**)", "Read(//srv/h/%s/config/secrets*)" % SN]
check("two homes, posix: no rule for the machine folder's credentials and the stack's secrets -- %s" % (got if isinstance(got, str) else ""),
      isinstance(got, list) and all(r in got for r in want), got)
check("two homes, posix: the engine's own two rules stay while the move is not done (old checkouts keep their secrets there)",
      isinstance(got, list) and "Read(//srv/a/engine/credentials/**)" in got and "Read(//srv/a/engine/config/secrets*)" in got, got)
got_w = homes("C:\\src\\a\\engine", "C:\\Users\\user\\" + SN, "C:\\Users\\user\\.plasma", True)
want_w = ["Read(//c/Users/user/.plasma/credentials/**)", "Read(//c/Users/user/%s/config/secrets*)" % SN]
check("two homes, windows: //c/ forms -- %s" % (got_w if isinstance(got_w, str) else ""),
      isinstance(got_w, list) and all(r in got_w for r in want_w), got_w)
check("two homes, windows: no backslash and no upper-case drive in any rule",
      isinstance(got_w, list) and not [r for r in got_w if "\\" in r or "C:" in r], got_w)
try:
    both = hooks.secret_deny("/srv/a/engine", windows=False, stack=["/srv/h/" + SN, "/srv/real/kept"], machine=["/srv/h/.plasma"])
except Exception as e:
    both = "raised %s: %s" % (type(e).__name__, e)
check("two homes, a symlinked stack: the link's path and its real path both get the secrets rule -- %s" % (both if isinstance(both, str) else ""),
      isinstance(both, list) and "Read(//srv/h/%s/config/secrets*)" % SN in both and "Read(//srv/real/kept/config/secrets*)" in both, both)
check("control: with no home given, no rule names a home (the list a bare call gave is unchanged)",
      build("/srv/a/engine", False) == spelled("Read(//srv/a/engine/credentials/**)", "Read(//srv/a/engine/config/secrets*)"), "")
try:
    mod_ok = ("Read(%s/credentials/**)" % sysutil.rule_path(lib.MACHINE) in hooks.SECRET_DENY
              and "Read(%s/config/secrets*)" % sysutil.rule_path(lib.STACK) in hooks.SECRET_DENY)
except AttributeError as e:
    mod_ok = "raised %s" % e
check("the module's SECRET_DENY names this machine's two homes (no rule for ~/.plasma/credentials/**)", mod_ok is True, (mod_ok, hooks.SECRET_DENY[:6]))
# 6. The profile sessions' servers files (launch.py: ~/.plasma/state/profile-settings/<project>/<profile>.mcp.json) hold the MCP servers' resolved
# secrets and are named neither `.mcp.json` nor under credentials/: a Read of one was not denied.
# Seen failing: FAIL profile-settings: no rule for ~/.plasma/state/profile-settings/** -- ['Read(//srv/h/.plasma/credentials/**)', ...]
check("profile-settings: the machine folder's state/profile-settings/** is denied to Read (posix and windows)",
      isinstance(got, list) and "Read(//srv/h/.plasma/state/profile-settings/**)" in got
      and isinstance(got_w, list) and "Read(//c/Users/user/.plasma/state/profile-settings/**)" in got_w, (got, got_w))
check("profile-settings: the module's SECRET_DENY names this machine's",
      "Read(%s/state/profile-settings/**)" % sysutil.rule_path(lib.MACHINE) in hooks.SECRET_DENY, hooks.SECRET_DENY[:8])
check("profile-settings: control, no rule for the rest of state/ (the lock and the logs stay readable)",
      isinstance(got, list) and not [r for r in got if "/state/" in r and "profile-settings" not in r], got)
check("lib.home_paths: a plain folder gives one path",
      getattr(lib, "home_paths", lambda p: None)(os.path.realpath(TOY)) == [os.path.realpath(TOY)], "")

from plasma.adapters import agy, codex  # noqa: E402

for label, windows, root, stack, machine, home in (
        ("posix", False, "/srv/a/engine", "/srv/h/plasma", "/srv/h/.plasma", "/srv/h"),
        ("windows", True, "C:\\src\\a\\engine", "C:\\Users\\user\\plasma", "C:\\Users\\user\\.plasma", "C:\\Users\\user")):
    fwd = lambda x: x.replace("\\", "/")  # noqa: E731
    try:
        cpaths = codex._secret_rule_paths(root=root, windows=windows, stack=[stack], machine=[machine])
        arules = agy.secret_deny_rules(root=root, home=home, windows=windows, stack=[stack], machine=[machine])
    except TypeError as e:
        cpaths, arules = "raised TypeError: %s" % e, "raised TypeError: %s" % e
    for want_c in (fwd(machine) + "/credentials", fwd(machine) + "/credentials/secrets.json", fwd(stack) + "/config/secrets.json"):
        check("codex rules, %s: no pattern for %s -- %s" % (label, want_c, cpaths if isinstance(cpaths, str) else ""),
              isinstance(cpaths, list) and want_c in cpaths, cpaths)
    for want_a in ("read_file(%s)" % (fwd(machine) + "/credentials"), "read_file(%s)" % (fwd(stack) + "/config/secrets.json")):
        check("agy rules, %s: no %s -- %s" % (label, want_a, arules if isinstance(arules, str) else ""),
              isinstance(arules, list) and want_a in arules, arules)
check("agy and codex: this machine's rules (no arguments) name the two homes",
      any(r.endswith("/.plasma/credentials)") for r in agy.secret_deny_rules()) and any(p.endswith("/.plasma/credentials") for p in codex._secret_rule_paths()),
      (agy.secret_deny_rules()[:3], codex._secret_rule_paths()[:3]))
if failures:
    print("%d of %d checks failed" % (len(failures), n_checks[0]))
    sys.exit(1)
print("ok: %d checks" % n_checks[0])
