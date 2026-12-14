#!/usr/bin/env python3
"""`orca.prepare_worker` copies the main checkout's `.claude/settings.local.json` (which can carry
resolved secrets in `env`) into a linked worktree. A planted symlink at `.claude/settings.local.json`
or at `.claude` must never cause `prepare_worker` to write secrets to the symlink's target: it must
raise `WaveError` naming the destination and its resolved target, leaving the target and link intact,
and open the file with `O_NOFOLLOW` to close the TOCTOU window between the resolve check and open().

Seen red on 7b560c1 (8 FAILs over 14 checks):
  FAIL: symlinked settings.local.json raises WaveError: prepare_worker returned without raising
  FAIL: symlinked settings.local.json error names dest and resolved target: got None
  FAIL: symlinked settings.local.json leaves leak.txt unchanged: got '{\n "env": {\n  "TOKEN": "fake-secret",\n  "FORCE_PROMPT_CACHING_5M": "1"\n }\n}\n', want 'untouched\n'
  FAIL: symlinked .claude dir raises WaveError: prepare_worker returned without raising
  FAIL: symlinked .claude dir error names dest and resolved target: got None
  FAIL: symlinked .claude dir writes nothing into escape_dir: got ['settings.local.json'], want []
  FAIL: TOCTOU racing symlink raises WaveError via O_NOFOLLOW: prepare_worker returned without raising
  FAIL: TOCTOU racing symlink leaves race_leak.txt unchanged: got '{\n "env": {\n  "TOKEN": "fake-secret",\n  "FORCE_PROMPT_CACHING_5M": "1"\n }\n}\n', want 'untouched\n'

Mutants killed (plants removed):
  - orca.py resolve check -> `if False:` (4 FAILs over 14 checks):
      FAIL: symlinked settings.local.json error names dest and resolved target: got "cannot prepare the worktree ...: [Errno 40] Too many levels of symbolic links: '...'"
      FAIL: symlinked .claude dir raises WaveError: prepare_worker returned without raising
      FAIL: symlinked .claude dir error names dest and resolved target: got None
      FAIL: symlinked .claude dir writes nothing into escape_dir: got ['settings.local.json'], want []
  - orca.py `O_NOFOLLOW` dropped from `os.open` flags (2 FAILs over 14 checks):
      FAIL: TOCTOU racing symlink raises WaveError via O_NOFOLLOW: prepare_worker returned without raising
      FAIL: TOCTOU racing symlink leaves race_leak.txt unchanged: got '{\n "env": {\n  "TOKEN": "fake-secret",\n  "FORCE_PROMPT_CACHING_5M": "1"\n }\n}\n', want 'untouched\n'

10.6 T4: the copy is written through fwx.sysutil.write_private (a private temp file renamed into place: 0600 on POSIX, a user-only ACL
on Windows), so a link planted after the resolve check is replaced, never written through; the exclude line is written with forward
slashes on every OS. A case that needs a symbolic link prints NOT RUN where the account cannot make one (Windows without Developer
Mode). Seen red on Windows 11 before the change:
  FAIL: normal worktree: prepare_worker raised AttributeError: module 'os' has no attribute 'fchmod'
and, with the private write in place but SETTINGS still os.path.join('.claude', 'settings.local.json'):
  FAIL: normal worktree: git status in the worktree is clean: got '?? .claude/\n', want ''
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.execute import orca  # noqa: E402
from fwx.execute.base import WaveError  # noqa: E402

s = helpers.Suite()
os.umask(0o022)
probe = os.path.join(helpers.mkdtemp("fwx-link-"), "l")
try:
    os.symlink(".", probe)
    CAN_LINK = True
except OSError:
    CAN_LINK = False


def make_scene(name):
    """A main toy repo with a secret in .claude/settings.local.json and a linked worktree."""
    main = helpers.toy_repo()
    helpers.write(main, ".claude/settings.local.json", json.dumps({"env": {"TOKEN": "fake-secret"}}), 0o600)
    wt = helpers.add_worktree(main, name)
    return main, wt


def case_link_file():
    """worktree's .claude/settings.local.json symlinked to ../leak.txt -> WaveError, target untouched."""
    main, wt = make_scene("link-file")
    leak = helpers.write(wt, "leak.txt", "untouched\n")
    dest = os.path.join(wt, ".claude", "settings.local.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    os.symlink(os.path.join("..", "leak.txt"), dest)
    err = None
    try:
        orca.prepare_worker(main, wt, "executor", "run-1", "T1")
    except WaveError as e:
        err = str(e)
    s.ok("symlinked settings.local.json raises WaveError", err is not None, "prepare_worker returned without raising")
    s.ok("symlinked settings.local.json error names dest and resolved target",
         err is not None and dest in err and os.path.realpath(leak) in err and "NOT written: it resolves to" in err,
         "got %r" % (err,))
    s.eq("symlinked settings.local.json leaves leak.txt unchanged", open(leak, encoding="utf-8").read(), "untouched\n")
    s.ok("symlinked settings.local.json preserves the symlink", os.path.islink(dest))


def case_link_dir():
    """worktree's .claude directory symlinked to ../escape_dir -> WaveError, escape_dir untouched."""
    main, wt = make_scene("link-dir")
    escape = os.path.join(os.path.dirname(wt), "escape_dir")
    os.makedirs(escape)
    claude_dir = os.path.join(wt, ".claude")
    os.symlink(os.path.join("..", "escape_dir"), claude_dir)
    dest = os.path.join(wt, ".claude", "settings.local.json")
    err = None
    try:
        orca.prepare_worker(main, wt, "executor", "run-1", "T1")
    except WaveError as e:
        err = str(e)
    s.ok("symlinked .claude dir raises WaveError", err is not None, "prepare_worker returned without raising")
    s.ok("symlinked .claude dir error names dest and resolved target",
         err is not None and dest in err and os.path.join(os.path.realpath(escape), "settings.local.json") in err
         and "NOT written: it resolves to" in err,
         "got %r" % (err,))
    s.eq("symlinked .claude dir writes nothing into escape_dir", os.listdir(escape), [])
    s.ok("symlinked .claude dir preserves the symlink", os.path.islink(claude_dir))


def case_race():
    """A symlink planted after the resolve check and before the write is replaced by the private file, never written through."""
    main, wt = make_scene("race-file")
    leak = helpers.write(wt, "race_leak.txt", "untouched\n")
    dest = os.path.join(wt, ".claude", "settings.local.json")
    real_out = orca.out
    planted = [False]

    def plant_during_git(*args):
        if not planted[0]:
            planted[0] = True
            os.symlink(os.path.join("..", "race_leak.txt"), dest)
        return real_out(*args)

    orca.out = plant_during_git
    try:
        orca.prepare_worker(main, wt, "executor", "run-1", "T1")
    except WaveError:
        pass
    finally:
        orca.out = real_out
    s.ok("TOCTOU racing symlink was planted", planted[0])
    s.eq("TOCTOU racing symlink leaves race_leak.txt unchanged", open(leak, encoding="utf-8").read(), "untouched\n")
    s.ok("TOCTOU racing symlink is not written through: the destination is a regular file or the link, never the target's content",
         os.path.islink(dest) or "fake-secret" in open(dest, encoding="utf-8").read())


for label, case in (("symlinked settings.local.json", case_link_file), ("symlinked .claude dir", case_link_dir),
                    ("TOCTOU racing symlink", case_race)):
    if CAN_LINK:
        case()
    else:
        print("NOT RUN, NOT ARMED: %s: this account cannot make a symbolic link (Windows without Developer Mode)" % label)

# Negative control: normal worktree copies settings.local.json cleanly, user-only.
main, wt = make_scene("normal")
try:
    orca.prepare_worker(main, wt, "executor", "run-1", "T1")
except Exception as e:  # noqa: BLE001 - the red run's AttributeError is the finding
    s.ok("normal worktree: prepare_worker raised %s: %s" % (type(e).__name__, e), False)
dest = os.path.join(wt, ".claude", "settings.local.json")
s.ok("normal worktree writes a regular settings.local.json", os.path.isfile(dest) and not os.path.islink(dest))
if os.name == "nt":
    out = subprocess.run(["icacls", dest], capture_output=True, text=True).stdout
    entries = [l.strip() for l in out.splitlines() if ":(" in l]
    user = os.environ.get("USERNAME", "").lower()
    s.ok("normal worktree writes settings.local.json for the user alone (icacls: one entry, the user)",
         len(entries) == 1 and user in entries[0].lower(), "got %r" % entries)
else:
    s.eq("normal worktree writes settings.local.json at 0600", os.stat(dest).st_mode & 0o777 if os.path.isfile(dest) else None, 0o600)
text = open(dest, encoding="utf-8").read() if os.path.isfile(dest) else ""
s.eq("normal worktree merges FORCE_PROMPT_CACHING_5M alongside env", json.loads(text) if text.strip() else text,
     {"env": {"TOKEN": "fake-secret", "FORCE_PROMPT_CACHING_5M": "1"}})
common = helpers.git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
exclude = os.path.join(common, "info", "exclude")
lines = open(exclude, encoding="utf-8").read().splitlines() if os.path.isfile(exclude) else []
s.ok("normal worktree: info/exclude names .claude/settings.local.json with forward slashes", ".claude/settings.local.json" in lines, repr(lines[-3:]))
s.eq("normal worktree: git status in the worktree is clean", helpers.git(wt, "status", "--porcelain"), "")


def case_review_roles():
    """A review role's copy starts lean (heal 09, item 9: 18-19k of a worker's 45k start-up tokens are listings a seat never uses): every plugin off but
    fwx and ponytail (the user scope's too), no project MCP server, every global skill off (the user skills folder under CLAUDE_CONFIG_DIR and the keys
    already in skillOverrides). An executor's copy is the source's (negative control). Seen red before the change (python3 tests/test_worker_settings_link.py):
      FAIL: review roles: reviewer: plugins off but fwx and ponytail: got {'fwx@fwx': True, 'ponytail@ponytail': True, 'design@shop': True}, want {..., 'design@shop': False, 'global@shop': False}"""
    home = helpers.mkdtemp("fwx-home-")
    for name in ("alpha", "beta"):
        helpers.write(os.path.join(home, "skills", name), "SKILL.md", "---\nname: %s\n---\n" % name)
    helpers.write(os.path.join(home, "skills", ".hidden"), "SKILL.md", "x")  # a dot folder and a folder with no SKILL.md are no skill
    helpers.write(os.path.join(home, "skills", "synced"), "notes.txt", "x")
    helpers.write(home, "settings.json", json.dumps({"enabledPlugins": {"global@shop": True, "fwx@fwx": True}}))
    source = {"env": {"TOKEN": "fake-secret"}, "enabledPlugins": {"fwx@fwx": True, "ponytail@ponytail": True, "design@shop": True},
              "enableAllProjectMcpServers": True, "enabledMcpjsonServers": ["db"], "skillOverrides": {"gamma": "off"}, "model": "opus"}
    old_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    os.environ["CLAUDE_CONFIG_DIR"] = home
    try:
        for role in ("reviewer", "security-reviewer", "review-verifier", "post-mortem", "executor"):
            main = helpers.toy_repo()
            helpers.write(main, ".claude/settings.local.json", json.dumps(source), 0o600)
            wt = helpers.add_worktree(main, "lean-" + role)
            orca.prepare_worker(main, wt, role, "run-1", "r1")
            got = json.load(open(os.path.join(wt, ".claude", "settings.local.json"), encoding="utf-8"))
            if role == "executor":
                s.eq("review roles, control: an executor's copy is the source's", got, dict(source, env={"TOKEN": "fake-secret", "FORCE_PROMPT_CACHING_5M": "1"}))
                continue
            s.eq("review roles: %s: plugins off but fwx and ponytail" % role, got.get("enabledPlugins"),
                 {"fwx@fwx": True, "ponytail@ponytail": True, "design@shop": False, "global@shop": False})
            s.eq("review roles: %s: no project MCP server" % role, (got.get("enableAllProjectMcpServers"), got.get("enabledMcpjsonServers")), (False, []))
            s.eq("review roles: %s: every global skill off" % role, got.get("skillOverrides"), {"alpha": "off", "beta": "off", "gamma": "off"})
            s.eq("review roles: %s: the rest is kept" % role, (got.get("model"), got.get("env")), ("opus", {"TOKEN": "fake-secret", "FORCE_PROMPT_CACHING_5M": "1"}))
        # PR 421 F2: a plugin the user scope sets false, with no local entry, stays false (it was read as a key and set true). Seen red before:
        #   FAIL: review roles: a plugin the user turned off stays off: got {'fwx@fwx': True, 'ponytail@ponytail': True}, want {'fwx@fwx': True, 'ponytail@ponytail': False}
        helpers.write(home, "settings.json", json.dumps({"enabledPlugins": {"ponytail@ponytail": False, "fwx@fwx": False}}))
        main = helpers.toy_repo()
        helpers.write(main, ".claude/settings.local.json", json.dumps({"enabledPlugins": {"fwx@fwx": True}}), 0o600)
        wt = helpers.add_worktree(main, "lean-user-off")
        orca.prepare_worker(main, wt, "reviewer", "run-1", "r1")
        got = json.load(open(os.path.join(wt, ".claude", "settings.local.json"), encoding="utf-8"))
        s.eq("review roles: a plugin the user turned off stays off", got.get("enabledPlugins"), {"fwx@fwx": True, "ponytail@ponytail": False})
    finally:
        if old_dir is None:
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
        else:
            os.environ["CLAUDE_CONFIG_DIR"] = old_dir


case_review_roles()
s.done()
