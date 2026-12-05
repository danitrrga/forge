#!/usr/bin/env python3
"""Mutation check for test_guard_tool_use.py: weakens guard_tool_use.py one rule at a
time and requires the suite to fail on every mutant. Runs under `forge test --mutants`.

Why it exists: a test suite that cannot tell a working guard from a weakened one proves
nothing. Mutants cover the security invariants only (CLAUDE.md rule 3): each one is the
negative control of its rule, and every allow row of the suite is the control against
over-refusal.

Run: python3 hooks/test_guard_mutants.py
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tests"))
import sandbox  # noqa: E402

SRC = open(os.path.join(HERE, "guard_tool_use.py"), encoding="utf-8").read()
TEST = os.path.join(HERE, "test_guard_tool_use.py")

MUTANTS = {
    # ---- the tokenizer
    "tokenizer: commenters back to # (the rest of a line after `a#b` is lost)":
        ('lx.whitespace, lx.commenters, lx.whitespace_split = " \\t\\r", "", True',
         'lx.whitespace, lx.commenters, lx.whitespace_split = " \\t\\r", "#", True'),
    "tokenizer: whitespace_split off (`:` splits a word)":
        ('lx.whitespace, lx.commenters, lx.whitespace_split = " \\t\\r", "", True',
         'lx.whitespace, lx.commenters, lx.whitespace_split = " \\t\\r", "", False'),
    "tokenizer: a redirect token taken as a separator":
        ('        if set(t) <= PUNCT and "<" not in t and ">" not in t:', '        if set(t) <= PUNCT:'),
    "tokenizer: the Windows second pass off":
        ('    for posix in (True, False) if "\\\\" in cmd else (True,):', '    for posix in (True,):'),
    "tokenizer: cmd /c is not shell code":
        ('        elif p == "cmd":', '        elif False:'),
    "tokenizer: powershell -Command is not shell code":
        ('        elif p in ("powershell", "pwsh"):', '        elif False:'),
    "tokenizer: .cmd and .bat not stripped from a program":
        ('    return re.sub(r"\\.(?:exe|cmd|bat)$", "", base)', '    return re.sub(r"\\.(?:exe)$", "", base)'),
    "tokenizer: message values skipped for every program":
        ('        at = self.find(MESSAGE_PROGRAMS)\n        out = set()\n        if at is None:\n            return out\n',
         '        at = 0\n        out = set()\n'),
    "tokenizer: a message value skipped despite a substitution":
        ('            if w in MESSAGE_OPTS and i + 1 < len(self.words) and not SUBSTITUTION.search(self.words[i + 1]):',
         '            if w in MESSAGE_OPTS and i + 1 < len(self.words):'),
    "tokenizer: nested shell strings not tokenized again":
        ('            for body in nested(st):', '            for body in []:'),
    "stdin read with the locale's encoding":
        ('    raw = sys.stdin.buffer.read().decode("utf-8", "replace")', '    raw = sys.stdin.read()'),
    # ---- K1: a credential store named
    "K1: the env store patterns dropped":
        (r'(?<!process)(?<!process[\\/])(?<!meta)(?<!meta[\\/])\.env(?!', r'(?<!process)(?<!process[\\/])(?<!meta)(?<!meta[\\/])\.envNEVER(?!'),
    "K1: the json stores dropped":
        ('    r"secrets\\.json", r"secrets\\.env",\n', ''),
    "K1: the key names dropped":
        ('    r"credentials\\.json", *SSH_KEYS, r"\\.pem\\b",\n', '    r"credentials\\.json", r"\\.pem\\b",\n'),
    "K1: the user CLI stores dropped":
        ('    r"\\.config/gh/hosts\\.yml", r"\\.npmrc\\b", r"com\\.vercel\\.cli/auth\\.json",\n', ''),
    "K1: Hindsight's store dropped":
        ('FORGE_CREDENTIALS, HINDSIGHT_STORE,\n', 'FORGE_CREDENTIALS,\n'),
    "K1: forge's credentials/ and config/secrets dropped":
        ('    r"(?:^|[\\s/=])\\.claude\\.json", r"\\.aws/config\\b", FORGE_CREDENTIALS, HINDSIGHT_STORE,\n    FORGE_CONFIG_SECRETS,',
         '    r"(?:^|[\\s/=])\\.claude\\.json", r"\\.aws/config\\b", HINDSIGHT_STORE,\n   '),
    "K1: forge's stores written relatively not seen in forge":
        ('    pats = SECRET_FILES + (FORGE_RELATIVE_STORES if IN_FORGE else []) + secrets',
         '    pats = SECRET_FILES + secrets'),
    "K1: forge's relative stores counted in every project":
        ('    pats = SECRET_FILES + (FORGE_RELATIVE_STORES if IN_FORGE else []) + secrets',
         '    pats = SECRET_FILES + FORGE_RELATIVE_STORES + secrets'),
    "K1: .ssh and .aws as directories dropped":
        ('FORGE_CONFIG_SECRETS, STORE_DIRS, HOME_STORE_DIRS, HINDSIGHT_DIRS,', 'FORGE_CONFIG_SECRETS, HOME_STORE_DIRS, HINDSIGHT_DIRS,'),
    "K1: the home store directories dropped":
        ('FORGE_CONFIG_SECRETS, STORE_DIRS, HOME_STORE_DIRS, HINDSIGHT_DIRS,', 'FORGE_CONFIG_SECRETS, STORE_DIRS, HINDSIGHT_DIRS,'),
    "K1: ~/.hindsight's bare directories dropped":
        ('FORGE_CONFIG_SECRETS, STORE_DIRS, HOME_STORE_DIRS, HINDSIGHT_DIRS,', 'FORGE_CONFIG_SECRETS, STORE_DIRS, HOME_STORE_DIRS,'),
    "K1: the project's secret_paths not read":
        ('    pats = SECRET_FILES + (FORGE_RELATIVE_STORES if IN_FORGE else []) + secrets',
         '    pats = SECRET_FILES + (FORGE_RELATIVE_STORES if IN_FORGE else [])'),
    "K1: cd and pushd are metadata":
        ('METADATA = {"ls", "stat", "test", "[", "du", "rm", "chmod", "mkdir"}',
         'METADATA = {"ls", "stat", "test", "[", "du", "rm", "chmod", "mkdir", "cd", "pushd"}'),
    "K1: the exception granted with a substitution in the command":
        ('    if st.raw or SUBSTITUTION.search(cmd):', '    if st.raw:'),
    "K1: the fallback grants the exception":
        ('    if st.raw or SUBSTITUTION.search(cmd):', '    if SUBSTITUTION.search(cmd):'),
    "K1: the exception judged on the first stage that names a store only":
        ('        if hit and not metadata(st, cmd):\n            return hit\n',
         '        if hit:\n            return None if metadata(st, cmd) else hit\n'),
    # ---- K2: file tools
    "K2: the protected-path loop off":
        ('                if any(re.search(pat, p) for p in spellings):\n                    return "protected_file"',
         '                if False:\n                    return "protected_file"'),
    "K2: no cwd join (a relative path passes)":
        ('    spellings = (path, os.path.normpath(joined), os.path.realpath(joined))', '    spellings = (path,)'),
    "K2: no realpath (a link into a store passes)":
        ('    spellings = (path, os.path.normpath(joined), os.path.realpath(joined))',
         '    spellings = (path, os.path.normpath(joined))'),
    "K2: NotebookEdit's notebook_path not read":
        ('FILE_PATH_KEYS = {"Grep": "path", "NotebookEdit": "notebook_path"}', 'FILE_PATH_KEYS = {"Grep": "path"}'),
    # ---- K3: git hooks bypassed, git config written
    "K3: --no-verify's prefixes not seen":
        ('NO_VERIFY = re.compile(r"^--no-v(?:e(?:r(?:i(?:f(?:y)?)?)?)?)?$")', 'NO_VERIFY = re.compile(r"^--no-verify$")'),
    "K3: commit -n not seen":
        ('            elif re.match(r"^-[a-zA-Z]+$", a) and "n" in a[1:]:', '            elif False:'),
    "K3: LEFTHOOK_BIN= not seen":
        ('|lefthook_bin=|', '|'),
    "K3: HUSKY=0 not seen":
        ('(?:lefthook|husky)=(?:0|false|off)', '(?:lefthook)=(?:0|false|off)'),
    "K3: GIT_CONFIG_* not seen":
        ('|lefthook_bin=|git_config_(?:parameters|count|key_)', '|lefthook_bin='),
    "K3: -c core.hooksPath without = not read":
        ('            if a in ("-c", "--config-env"):\n                configs.append(args[i + 1])\n',
         '            if a in ("-c", "--config-env"):\n                pass\n'),
    "K3: git's global options not stepped over":
        ('    while i < len(args) and args[i].startswith("-"):', '    while False:'),
    "K3: the git word read only as the command word":
        ('    at = st.find({"git"})\n    if at is None:\n        return None\n',
         '    at = 0 if st.words and program(st.words[0]) == "git" else None\n    if at is None:\n        return None\n'),
    "K3: git config takes a read flag after the key":
        ('rest[1].lower() not in GIT_CONFIG_READ', 'not any(a.lower() in GIT_CONFIG_READ for a in rest[1:])'),
    "K3: git config ignores a write flag":
        ('\n                                   or any(a.lower() in GIT_CONFIG_WRITE for a in rest)', ''),
    # ---- K4: shell writes to the harness
    "K4: the rule off":
        ('        target = written(st, harness)\n', '        target = None\n'),
    "K4: a redirect target ignored":
        ('        if ">" in op and target and harness_word(target, harness):', '        if False:'),
    "K4: >| and &> not taken as writes":
        ('        if ">" in op and target and harness_word(target, harness):',
         '        if op in (">", ">>") and target and harness_word(target, harness):'),
    "K4: rm dropped from the write verbs":
        ('WRITE_VERBS = {"cp", "mv", "rm", ', 'WRITE_VERBS = {"cp", "mv", '),
    "K4: sed -i not taken as a write":
        ('    elif verb == "sed":\n        targets = operands if', '    elif verb == "sed":\n        targets = [] if'),
    "K4: git rm, restore and checkout not taken as writes":
        ('        targets = rest[1:] if rest[:1] and rest[0] in ("rm", "restore", "checkout") else []', '        targets = []'),
    "K4: the PowerShell and cmd verbs dropped":
        ('"dd", "set-content", "add-content",\n               "out-file", "remove-item", "move-item", "copy-item", "new-item", "del", "copy", "move"}',
         '"dd"}'),
    "K4: .claude, .git and .husky as whole words not seen":
        ('|(?:^|/)\\.(?:claude|git|husky)/?$', ''),
    "K4: forge's relative hooks/ counted in every project":
        ('(IN_FORGE and FORGE_RELATIVE.match(w))', 'FORGE_RELATIVE.match(w)'),
    "K4: the linked-worktree detection off":
        ('    if os.path.realpath(project) == FORGE:\n        return True\n',
         '    if os.path.realpath(project) == FORGE:\n        return True\n    return False\n'),
    # ---- K5: keyring printed to stdout
    "K5: the rule off":
        ('        if keyring_dump(st):', '        if False:'),
    "K5: 2> taken as a stdout redirect":
        ('fd in (None, "1") and target', 'target'),
    # ---- the wiring
    "a crash in main exits 1 (the call runs)":
        ("        guard_main(args)\n    except Exception as e:\n", "        guard_main(args)\n    except ZeroDivisionError as e:\n"),
    "a broken config runs the core":
        ('        deny("guard config: %s. Every call is refused until it is fixed; instead of retrying, "\n'
         '             "fix that file in forge or ask the user." % e)',
         '        config = ([], [])'),
    "the alert log not written":
        ('        if reason in ("secret_dump_blocked", "keyring_dump_blocked"):', '        if False:'),
}
# A mutant no realistic command tells apart from the real guard goes here, with the reason. None today.
MAY_SURVIVE = set()


def place(tmp, label, text):
    """Writes text as <tmp>/<label>/hooks/guard_tool_use.py, the layout of a forge checkout:
    the guard finds forge's hooks/ and config/guard/ from its own location, so a mutant
    written anywhere else would fail every case that depends on them and count as killed."""
    d = os.path.join(tmp, label, "hooks")
    os.makedirs(d)
    path = os.path.join(d, "guard_tool_use.py")
    open(path, "w", encoding="utf-8").write(text)
    return path


def run_mutant(item):
    """Writes one mutant and runs the suite against it, stopping at its first failure."""
    i, name, old, new, tmp = item
    return name, suite_fails(place(tmp, "m%03d" % i, SRC.replace(old, new, 1)))


def suite_fails(guard_path):
    """Runs the suite in-process and fail-fast against guard_path; True when it fails. Its
    temp dirs go beside the mutant's dir, never inside the checkout the guard protects, so a
    fail-fast exit leaves nothing the harness does not remove."""
    tmpdir = os.path.dirname(os.path.dirname(guard_path)) + "-tmp"
    os.makedirs(tmpdir)
    r = subprocess.run([sys.executable, TEST], capture_output=True, text=True,
                       env=dict(os.environ, GUARD_UNDER_TEST=guard_path, TMPDIR=tmpdir,
                                GUARD_TEST_FAIL_FAST="1", GUARD_TEST_INPROC="1"))
    return r.returncode != 0


def main():
    tmp = sandbox.mkdtemp("guard-mut-")
    # The in-process mode must pass against the real guard first, in the same layout as the
    # mutants. Otherwise a mode or a location that fails everything would count every mutant
    # as killed.
    if suite_fails(place(tmp, "unmutated", SRC)):
        print("the suite fails against the unmutated guard in the in-process mode; "
              "no mutant result would mean anything")
        sandbox.cleanup(["unmutated"])
        return 1
    survived, missing, work = [], [], []
    for i, (name, (old, new)) in enumerate(MUTANTS.items()):
        if old not in SRC:
            missing.append(name)
        else:
            work.append((i, name, old, new, tmp))
    # Mutants run side by side; each suite stops at its first failing case to keep runtime bounded.
    with ThreadPoolExecutor(max_workers=max(2, os.cpu_count() or 2)) as pool:
        for name, killed in pool.map(run_mutant, work):
            print("  %s  %s" % ("killed  " if killed else "SURVIVED", name))
            if not killed and name not in MAY_SURVIVE:
                survived.append(name)
    print("mutants: %d, not applied: %d, survived: %d" % (len(MUTANTS), len(missing), len(survived)))
    for n in missing:
        print("  NOT APPLIED (the code it mutates moved): %s" % n)
    failed = not MUTANTS or missing or survived
    sandbox.cleanup(failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
