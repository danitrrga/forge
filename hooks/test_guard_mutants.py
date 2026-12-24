#!/usr/bin/env python3
"""Mutation check for test_guard_tool_use.py: weakens guard_tool_use.py one rule at a
time and requires the suite to fail on every mutant. Runs under `plasma test --mutants`.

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
        ('        if t and set(t) <= PUNCT and "<" not in t and ">" not in t:', '        if t and set(t) <= PUNCT:'),
    "tokenizer: an empty quoted word taken as a separator (fix round, item 1)":
        ('        if t and set(t) <= PUNCT and "<" not in t and ">" not in t:',
         '        if set(t) <= PUNCT and "<" not in t and ">" not in t:'),
    "tokenizer: a substitution's body inside a word not parsed (item 2)":
        ('        for body in [b for st in stages for b in nested(st)] + substitutions(cmd):',
         '        for body in [b for st in stages for b in nested(st)]:'),
    "tokenizer: backtick bodies not parsed (item 2)":
        ('''    out, j = [m.group(1) for m in re.finditer(r"(?<!(?<!\\\\)\\\\)`((?:\\\\.|[^`\\\\])*)`?", text) if free(m.start())], 0''',
         '    out, j = [], 0'),
    "tokenizer: an unquoted heredoc's body taken as literal (item 2)":
        ('''QUOTED_HEREDOC = re.compile(r"<<-?[ \\t]*(['\\"])''', '''QUOTED_HEREDOC = re.compile(r"<<-?[ \\t]*(['\\"]?)'''),
    "tokenizer: the `$(cat <<'EOF')` idiom taken for any command (item 2)":
        ('CAT_HEREDOC = re.compile(r"\\s*cat\\s+', 'CAT_HEREDOC = re.compile(r"\\s*\\S+\\s+'),
    "tokenizer: the `$(cat <<'EOF')` idiom taken with more on its opener line (item 2)":
        ('\\1[ \\t]*\\n.*?^\\t*\\2', '\\1[^\\n]*\\n.*?^\\t*\\2'),
    "tokenizer: a doubled backslash taken as escaping the substitution after it (item 2)":
        ('re.finditer(r"(?<!(?<!\\\\)\\\\)\\$\\(", text)', 're.finditer(r"(?<!\\\\)\\$\\(", text)'),
    "tokenizer: a quoted ) closes a substitution (item 2)":
        ('''            quote = (None if ch == quote else quote) if quote else (ch if ch in "'\\"" else None)''',
         '            quote = None'),
    "tokenizer: the Windows second pass off":
        ('    for posix in (True, False) if "\\\\" in cmd else (True,):', '    for posix in (True,):'),
    "tokenizer: cmd /c is not shell code":
        ('        elif p == "cmd":', '        elif False:'),
    "tokenizer: powershell -Command is not shell code":
        ('        elif p in ("powershell", "pwsh"):', '        elif False:'),
    "tokenizer: .cmd and .bat not stripped from a program":
        ('    return re.sub(r"\\.(?:exe|cmd|bat)$", "", base)', '    return re.sub(r"\\.(?:exe)$", "", base)'),
    "tokenizer: message values taken wherever the program is in the stage, not as its verb (item 4)":
        ('        # word: the substitution runs.\n        w, (at, name) = self.words, self.verb()\n',
         '        # word: the substitution runs.\n        w, at = self.words, self.find(MESSAGE_TABLE)\n'
         '        at, name = (at, program(w[at])) if at is not None else (0, "")\n'),
    "tokenizer: message values for every subcommand (item 4)":
        ('        if len(rest) < len(subs) or any(s is None or r.lower() not in s for r, s in zip(rest, subs)):',
         '        if name not in MESSAGE_TABLE:'),
    "tokenizer: a message value skipped despite a substitution":
        ('        return {i for i in out if i < len(w) and not SUBSTITUTION.search(w[i])}',
         '        return {i for i in out if i < len(w)}'),
    "grep: the first operand skipped despite -e or -f (item 8)":
        ('        if es or any(c and c[1] == "f" for c in cs) or any(a.startswith(("--regexp", "--file")) for a in w[at + 1:stop]):',
         '        if False:'),
    "grep: the words after -- read as options (item 8)":
        ('        stop = w.index("--", at + 1) if "--" in w[at + 1:] else len(w)', '        stop = len(w)'),
    "grep: an option that takes a value before the operand ignored (item 8)":
        ('all(cs[j] and not cs[j][1] for j in range(at + 1, first))', 'True'),
    "tokenizer: nested shell strings not tokenized again":
        ('        for body in [b for st in stages for b in nested(st)] + substitutions(cmd):',
         '        for body in substitutions(cmd):'),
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
        ('    r"\\.config/gh/hosts\\.yml", r"\\.npmrc\\b", r"com\\.vercel\\.cli/(?:data/)?auth\\.json", r"github cli/hosts\\.yml",\n',
         ''),
    "K1: plasma's credentials/ and config/secrets dropped":
        ('    r"(?:^|[\\s/=])\\.claude\\.json", r"\\.aws/config\\b", PLASMA_CREDENTIALS,\n    PLASMA_CONFIG_SECRETS,',
         '    r"(?:^|[\\s/=])\\.claude\\.json", r"\\.aws/config\\b",\n   '),
    "K1: ~/.plasma/credentials dropped from the words of a command":
        ("PLASMA_CONFIG_SECRETS, MACHINE_CREDENTIALS, MACHINE_PROFILE_SETTINGS, STACK_CONFIG_SECRETS, STORE_DIRS,",
         "PLASMA_CONFIG_SECRETS, MACHINE_PROFILE_SETTINGS, STACK_CONFIG_SECRETS, STORE_DIRS,"),
    "K1: ~/.plasma/credentials dropped from the paths a file tool names":
        ("PLASMA_CONFIG_SECRETS_PATH, MACHINE_CREDENTIALS_PATH, STACK_CONFIG_SECRETS_PATH,",
         "PLASMA_CONFIG_SECRETS_PATH, STACK_CONFIG_SECRETS_PATH,"),
    "S1: the profile sessions' servers files dropped from the paths a file tool names":
        ("    MACHINE_PROFILE_SETTINGS_PATH,\n", "\n"),
    "K1: <stack>/config/secrets* dropped from the words of a command":
        ("PLASMA_CONFIG_SECRETS, MACHINE_CREDENTIALS, MACHINE_PROFILE_SETTINGS, STACK_CONFIG_SECRETS, STORE_DIRS,",
         "PLASMA_CONFIG_SECRETS, MACHINE_CREDENTIALS, MACHINE_PROFILE_SETTINGS, STORE_DIRS,"),
    "K1: <stack>/config/secrets* dropped from the paths a file tool names":
        ("PLASMA_CONFIG_SECRETS_PATH, MACHINE_CREDENTIALS_PATH, STACK_CONFIG_SECRETS_PATH,",
         "PLASMA_CONFIG_SECRETS_PATH, MACHINE_CREDENTIALS_PATH,"),
    "K1: the real path of a linked ~/.plasma not a name for its credentials (paths)":
        ('re.escape(norm(m)) + r"/credentials(?:/|$)" for m in MACHINES[1:]', 're.escape(norm(m)) + r"/credentials(?:/|$)" for m in []'),
    "K1: the real path of a linked ~/.plasma not a name for its credentials (words)":
        ('    r"(?:^|[\\s\'\\"=])" + re.escape(norm(m)) + r"/credentials\\b" for m in MACHINES[1:]])',
         '    r"(?:^|[\\s\'\\"=])" + re.escape(norm(m)) + r"/credentials\\b" for m in []])'),
    "K4: the stack's config/gateway.json and config/guard/ not harness files":
        ('    + [re.escape(p) + "/(?:" + STACK_HARNESS + ")" for st in STACKS for p in spellings(st)]))',
         '    ))'),
    "K1: plasma's stores written relatively not seen in plasma":
        ('    pats = SECRET_FILES + (PLASMA_RELATIVE_STORES if IN_PLASMA else []) + secrets',
         '    pats = SECRET_FILES + secrets'),
    "K1: plasma's relative stores counted in every project":
        ('    pats = SECRET_FILES + (PLASMA_RELATIVE_STORES if IN_PLASMA else []) + secrets',
         '    pats = SECRET_FILES + PLASMA_RELATIVE_STORES + secrets'),
    "K1: .ssh and .aws as directories dropped":
        ('STORE_DIRS, HOME_STORE_DIRS, APPDATA_STORE_DIRS, AGY_STORES_WORD,', 'HOME_STORE_DIRS, APPDATA_STORE_DIRS, AGY_STORES_WORD,'),
    "K1: the home store directories dropped":
        ('STORE_DIRS, HOME_STORE_DIRS, APPDATA_STORE_DIRS, AGY_STORES_WORD,', 'STORE_DIRS, APPDATA_STORE_DIRS, AGY_STORES_WORD,'),
    "K1: the project's secret_paths not read":
        ('    pats = SECRET_FILES + (PLASMA_RELATIVE_STORES if IN_PLASMA else []) + secrets',
         '    pats = SECRET_FILES + (PLASMA_RELATIVE_STORES if IN_PLASMA else [])'),
    "K1: cd and pushd are metadata":
        ('METADATA = {"ls", "stat", "test", "[", "du", "rm", "chmod", "mkdir"}',
         'METADATA = {"ls", "stat", "test", "[", "du", "rm", "chmod", "mkdir", "cd", "pushd"}'),
    "K1: the exception granted with a substitution in the command":
        ('    if st.raw or SUBSTITUTION.search(cmd):', '    if st.raw:'),
    "K1: the fallback grants the exception":
        ('    if st.raw or SUBSTITUTION.search(cmd):', '    if SUBSTITUTION.search(cmd):'),
    "K1: the exception judged on the first stage that names a store only":
        ('        if hit and not metadata(st, cmd):\n            return hit, store_word(hit, st.checked())\n',
         '        if hit:\n            return None if metadata(st, cmd) else (hit, store_word(hit, st.checked()))\n'),
    # ---- K2: file tools
    "K2: the protected-path loop off":
        ('            if any(re.search(pat, p) for p in spellings):\n                return "protected_file"',
         '            if False:\n                return "protected_file"'),
    "K2: no cwd join (a relative path passes)":
        ('    spellings = [norm(p) for p in (path, os.path.normpath(joined), os.path.realpath(joined))]',
         '    spellings = [norm(p) for p in (path,)]'),
    "K2: no realpath (a link into a store passes)":
        ('    spellings = [norm(p) for p in (path, os.path.normpath(joined), os.path.realpath(joined))]',
         '    spellings = [norm(p) for p in (path, os.path.normpath(joined))]'),
    "K2: NotebookEdit's notebook_path not read":
        ('FILE_PATH_KEYS = {"Grep": "path", "NotebookEdit": "notebook_path"}', 'FILE_PATH_KEYS = {"Grep": "path"}'),
    # ---- K3: git hooks bypassed, git config written
    "K3: --no-verify's prefixes not seen":
        ('NO_VERIFY = re.compile(r"^--no-v(?:e(?:r(?:i(?:f(?:y)?)?)?)?)?$")', 'NO_VERIFY = re.compile(r"^--no-verify$")'),
    "K3: commit -n not seen":
        ('            if not skip and "n" in c[0]:', '            if False:'),
    "K3: --no-verify inside a -c value (an alias) not seen (item 3)":
        ('    if any(NO_VERIFY.match(p) for c in configs for p in norm(c).split()):', '    if False:'),
    "K3: LEFTHOOK_BIN= not seen":
        ('|lefthook_bin=|', '|'),
    "K3: HUSKY=0 not seen":
        ('(?:lefthook|husky)=(?:0|false|off)', '(?:lefthook)=(?:0|false|off)'),
    "K3: GIT_CONFIG_PARAMETERS not seen":
        ('|lefthook_bin=|git_config_parameters"', '|lefthook_bin="'),
    "K3: GIT_CONFIG_KEY_n=core.hooksPath not seen (item 9)":
        (r'r"|git_config_key_\d+=core\.hookspath\b")', 'r"")'),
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
        ('        if ">" in op and target and (harness_word(target, harness) or plasma_refusal(target)):', '        if False:'),
    "K4: >| and &> not taken as writes":
        ('        if ">" in op and target and (harness_word(target, harness) or plasma_refusal(target)):',
         '        if op in (">", ">>") and target and (harness_word(target, harness) or plasma_refusal(target)):'),
    "K4: rm dropped from the write verbs":
        ('WRITE_VERBS = {"cp", "mv", "rm", ', 'WRITE_VERBS = {"cp", "mv", '),
    "K4: sed -i not taken as a write":
        ('    elif verb == "sed":\n        targets = operands if', '    elif verb == "sed":\n        targets = [] if'),
    "K4: git rm, mv, restore and checkout not taken as writes":
        ('        ops = rest[1:] if rest[:1] and rest[0] in ("rm", "mv", "restore", "checkout") else []', '        ops = []'),
    "K4: git mv not taken as a write (item 6)":
        ('rest[0] in ("rm", "mv", "restore", "checkout")', 'rest[0] in ("rm", "restore", "checkout")'),
    "K4: unlink and touch dropped from the write verbs (item 6)":
        ('"rm", "unlink", "touch", "tee",', '"rm", "tee",'),
    "K4: a harness path not matched once normalised (item 6)":
        ('def harness_word(word, harness):\n    w = canon(word)', 'def harness_word(word, harness):\n    w = norm(word)'),
    "K4: nice -n's value taken as the verb (item 5)":
        ('            i += 2 if w[i] in WRAPPER_VALUES.get(was, ()) else 1', '            i += 1'),
    "K4: the PowerShell and cmd verbs dropped":
        ('"dd", "set-content",\n               "add-content", "out-file", "remove-item", "move-item", "copy-item", "new-item", "del", "copy", "move"}',
         '"dd"}'),
    "K4: .claude, .git and .husky as whole words not seen":
        ('|(?:^|/)\\.(?:claude|git|husky)/?$', ''),
    "K4: plasma's relative hooks/ counted in every project":
        ('(IN_PLASMA and PLASMA_RELATIVE.match(w))', 'PLASMA_RELATIVE.match(w)'),
    "K4: the linked-worktree detection off":
        ('    if os.path.realpath(project) == PLASMA:\n        return True\n',
         '    if os.path.realpath(project) == PLASMA:\n        return True\n    return False\n'),
    # ---- K4 into plasma's own folders (T2): the engine checkout, <stack> and ~/.plasma, by the world rows of test_guard_tool_use.py
    "K4: the engine checkout not a protected folder":
        ('[("engine", canon(PLASMA))] + [("home", canon(h)) for h in STACKS + MACHINES]', '[("home", canon(h)) for h in STACKS + MACHINES]'),
    "K4: <stack> not a protected folder":
        ('[("engine", canon(PLASMA))] + [("home", canon(h)) for h in STACKS + MACHINES]', '[("engine", canon(PLASMA))] + [("home", canon(h)) for h in MACHINES]'),
    "K4: ~/.plasma not a protected folder":
        ('[("engine", canon(PLASMA))] + [("home", canon(h)) for h in STACKS + MACHINES]', '[("engine", canon(PLASMA))] + [("home", canon(h)) for h in STACKS]'),
    "K4: the real path of a linked <stack> and ~/.plasma not protected":
        ('[("engine", canon(PLASMA))] + [("home", canon(h)) for h in STACKS + MACHINES]',
         '[("engine", canon(PLASMA))] + [("home", canon(h)) for h in STACKS[:1] + MACHINES[:1]]'),
    "K4: a file judged by its spelling, not its real path (a link into a folder passes, and out of it is refused)":
        ('    zone = zone_of(real)\n', '    zone = zone_of(lexical)\n'),
    "K4: a link inside a protected folder to a clone judged as the folder itself":
        ('        target = zone and link_target(disk, zone[1])\n        if not target:\n            return None\n        zone = ("link", target)\n',
         '        if not zone:\n            return None\n'),
    "K4: a git operand not resolved against -C":
        ('        base = os.path.join(*dirs) if dirs else ""  # git joins each -C to the one before it', '        base = ""'),
    "K4: the project's own subtree refused too":
        ('    if within(canon(OWN_ROOT[0] or own), folder) and within(real, own):\n        return None\n', '    if False:\n        return None\n'),
    "K4: the exemption widened to a project whose folder holds the protected one (the ancestor direction)":
        ('    if within(canon(OWN_ROOT[0] or own), folder) and within(real, own):\n', '    if within(real, own):\n'),
    "K4: the exemption widened to a project whose folder holds or lies in the protected one":
        ('    if within(canon(OWN_ROOT[0] or own), folder) and within(real, own):\n', '    if (within(canon(OWN_ROOT[0] or own), folder) or within(folder, own)) and within(real, own):\n'),
    "K4: the plasma session exempt from the two homes (Option A)":
        ('    if kind == "engine" and own_in_plasma():', '    if kind in ("engine", "home") and own_in_plasma():'),
    "K4: the plasma session refused its engine tree":
        ('    if kind == "engine" and own_in_plasma():', '    if False:'),
    "K4: the engine tree of the plasma session judged by the call's folder, not by the repository": 
        ('    return OWN_PLASMA[0] if OWN[0] is not None else IN_PLASMA', '    return IN_PLASMA'),
    "K4: plasma_root_of walks past a nested repository's .git":
        ('        if os.path.exists(os.path.join(here, ".git")):\n            return None\n', ''),
    "K4: every git command naming a home refused":
        ('        ops = rest[1:] if rest[:1] and rest[0] in ("rm", "mv", "restore", "checkout") else []', '        ops = rest[1:]'),
    "K4: every checkout operand taken as a file":
        ('            if sub != ["checkout"] or dashed or os.path.exists(real_spellings(path)[2]):', '            if True:'),
    "K4: one refusal text for every project (the plasma session's names no file tool)":
        ('    if kind == "home" and own_in_plasma():', '    if False:'),
    # The git rm/mv allowance of the plasma session (the owner's correction of plan round 8): each widening must fail the suite.
    "K4: the plasma session's git rm/mv allowance widened to the machine folder (~/.plasma)":
        ('    if git_removal and kind == "home" and folder in map(canon, STACKS) and own_in_plasma():',
         '    if git_removal and kind == "home" and own_in_plasma():'),
    "K4: the git rm/mv allowance widened to every project":
        ('    if git_removal and kind == "home" and folder in map(canon, STACKS) and own_in_plasma():',
         '    if git_removal and kind == "home" and folder in map(canon, STACKS):'),
    "K4: the git rm/mv allowance widened to checkout and restore":
        ('plasma_refusal(f, rest[0] in ("rm", "mv"))', 'plasma_refusal(f, True)'),
    "K4: every write of the plasma session allowed into the stack (plasma_refusal)":
        ('    if git_removal and kind == "home" and folder in map(canon, STACKS) and own_in_plasma():',
         '    if kind == "home" and folder in map(canon, STACKS) and own_in_plasma():'),
    "K4: git rm/mv operands not judged as harness files (the allowance would take config/guard)":
        ('        return (next((t for t in targets if harness_word(t, harness)), None)\n                or next((f for f in git_files',
         '        return (None\n                or next((f for f in git_files'),
    "K4: the plasma session's refusal text for every project (it names the file tools)":
        ('    if kind == "home" and own_in_plasma():', '    if kind == "home":'),
    "K4: a redirect into plasma's own folders not refused":
        ('        if ">" in op and target and (harness_word(target, harness) or plasma_refusal(target)):', '        if ">" in op and target and harness_word(target, harness):'),
    "K4: a patch into plasma's own folders not refused":
        ('if harness_word(p, harness) or plasma_refusal(p)), None)', 'if harness_word(p, harness)), None)'),
    "K4: the write verbs' operands not judged against plasma's own folders":
        ('            or next((t for t in targets if not t.startswith("-") and plasma_refusal(t)), None))', '            or None)'),
    "K4: $HOME, ${HOME}, %USERPROFILE% and $env:USERPROFILE not expanded":
        ('    w = HOME + word[m.end():] if m else os.path.expanduser(word) if word.startswith("~") else word',
         '    w = os.path.expanduser(word) if word.startswith("~") else word'),
    # ---- K5: a stored credential printed to stdout
    "K5: the rule off":
        ('        if keyring_dump(st):', '        if False:'),
    "K5: the Windows pass not read":
        ('    for st in stages + extra:\n        if keyring_dump(st):', '    for st in stages:\n        if keyring_dump(st):'),
    "K5: a stored credential printed by a cmd/PowerShell command not refused":
        ('    if any(map(keyring_dump, stages)):', '    if False:'),
    "K5: 2> taken as a stdout redirect":
        ('fd in (None, "1") and target', 'target'),
    # ---- K6: a guard switched off by plasma's own command
    "K6: the rule off":
        ('        if not PLASMA_STARTS.match(program(w)):', '        if True:'),
    # ---- the wiring
    "a crash in main exits 1 (the call runs)":
        ("        guard_main(args)\n    except Exception as e:\n", "        guard_main(args)\n    except ZeroDivisionError as e:\n"),
    # ---- fail closed (part 10.3 T1): each turns a refusal of what the guard could not check into an allow
    "an unreadable call is allowed (fail-closed trap off)":
        ('    if call is None:\n        deny("the guard could not read this call', '    if call is None:\n        return\n        deny("'),
    "a crash while the module loads exits 1 (no excepthook)":
        ('    sys.excepthook = _crashed\n', '    pass\n'),
    # ---- Windows (T2) and the other harnesses (T3)
    "Windows: Claude Code's PowerShell tool not refused":
        ('    if tool == POWERSHELL_TOOL:\n', '    if False:\n'),
    "Windows: the cmd/PowerShell rules off for Codex and agy":
        ('RUN_BY_OTHER_SHELL[0] and windows_shells() and coarse_refusal', 'False and coarse_refusal'),
    "Windows: another shell not refused in a cmd/PowerShell command":
        ('    m = COARSE_SHELL.search(text)\n', '    m = None\n'),
    "Windows: a hook-bypass word not refused in a cmd/PowerShell command":
        ('    elif COARSE_BYPASS.search(text):\n', '    elif False:\n'),
    "Windows: a harness path not refused in a cmd/PowerShell command":
        ('        if hit:\n            why = "names a harness', '        if False:\n            why = "names a harness'),
    "Windows: a store not refused in a cmd/PowerShell command":
        ('            if store:\n', '            if False:\n'),
    "Windows: quotes and escapes kept in the coarse text":
        ('''    text = re.sub(r"[\\"'`^]", "", norm(cmd))''', '    text = norm(cmd)'),
    "Windows: Codex's commands not taken as cmd/PowerShell":
        ('            RUN_BY_OTHER_SHELL[0] = True\n            if tool == "exec_command":',
         '            pass\n            if tool == "exec_command":'),
    "Windows: agy's commands not taken as cmd/PowerShell":
        ('        RUN_BY_OTHER_SHELL[0] = True\n        return "Bash"', '        pass\n        return "Bash"'),
    "normaliser: a file tool's path not canon()-spelled":
        ('    spellings += [canon(p) for p in spellings]\n', '    pass\n'),
    "normaliser: an NTFS stream kept":
        ('n.split(":", 1)[0].rstrip(" .") or n for n in p.split("/")]', 'n.rstrip(" .") or n for n in p.split("/")]'),
    "normaliser: trailing dots kept":
        ('n if n in (".", "..") else n.split(":", 1)[0].rstrip(" .") or n for n in p.split("/")]', 'n if n in (".", "..") else n.split(":", 1)[0] or n for n in p.split("/")]'),
    "normaliser: . and .. not resolved":
        ('    return drive + (posixpath.normpath(p) if p else "")', '    return drive + p'),
    "normaliser: a command's words not canon()-spelled for the stores":
        ('        words = [x for w in st.checked() for x in dict.fromkeys((norm(w), canon(w)))]',
         '        words = [norm(w) for w in st.checked()]'),
    "nested shell: not refused":
        ('    shell = next((st.words[st.verb()[0]] for st in stages + extra if nested_shell(st)), None)',
         '    shell = None'),
    "nested shell: cmd not one":
        ('NESTED_SHELLS = {"powershell", "pwsh", "cmd", "wsl"}', 'NESTED_SHELLS = {"powershell", "pwsh", "wsl"}'),
    "nested shell: %COMSPEC% not one":
        ('(name in NESTED_SHELLS or bool(COMSPEC.match(norm(st.words[at]))))', '(name in NESTED_SHELLS)'),
    "Windows: git config writes not refused in a cmd/PowerShell command":
        ('    if coarse_git_config(text):\n', '    if False:\n'),
    "Windows: git config after a global option not seen":
        (r'''COARSE_GIT_CONFIG = re.compile(r"(?<![\w-])git(?:\.exe)?((?:\s+-\S+)*?)\s+config''',
         r'''COARSE_GIT_CONFIG = re.compile(r"(?<![\w-])git(?:\.exe)?()\s+config'''),
    "Windows: a write flag after a read flag not seen in git config":
        ('args[0] not in GIT_CONFIG_READ or any(a in GIT_CONFIG_WRITE for a in args)', 'args[0] not in GIT_CONFIG_READ'),
    "Windows: the coarse text split only on spaces before canon()":
        ('re.split(r"[\\s(),;=:]+", text)', 're.split(r"\\s+", text)'),
    "harness_paths: an absolute word joined to the cwd before canon()":
        ('    path = canon(os.path.expanduser(word)) if word.startswith("~") else w\n',
         '    path = canon(os.path.expanduser(word) if word.startswith("~") else os.path.join(CWD[0], word))\n'),
    "K3: the Windows pass not read for a hook bypass":
        ('    for st in stages + extra:\n        reason = hook_bypass(st)', '    for st in stages:\n        reason = hook_bypass(st)'),
    "K2: ~/.aws and ~/.kube as folders not protected":
        ('    r"/\\.(?:aws|kube)$",\n', ''),
    "Windows: the hook and git variables set in a cmd/PowerShell command not refused":
        ('                           r"|set-item\\s+(?:-path\\s+)?env:(?:husky|lefthook|git_)|%(?:husky|lefthook|git_\\w+)%\\s*="',
         '                           r""'),
    "Windows: bare .git and .claude not protected in a cmd/PowerShell command":
        ('|(?:^|[\\s/=:(,;])\\.(?:git|claude)(?=[\\s;|&),]|$)")', '")'),
    "Codex: an argv's items read with the metadata exception":
        ('        store = argv and store_named([Stage(argv, raw=True)], cmd, secrets)', '        store = None'),
    "Windows: the %APPDATA% store directories dropped":
        ('STORE_DIRS, HOME_STORE_DIRS, APPDATA_STORE_DIRS, AGY_STORES_WORD,', 'STORE_DIRS, HOME_STORE_DIRS, AGY_STORES_WORD,'),
    "harness_paths: resolved under the project only, not every root agy names":
        ('for h in out["harness_paths"] for root in dict.fromkeys([PROJECT] + ROOTS)]',
         'for h in out["harness_paths"] for root in [PROJECT]]'),
    "agy: a refusal not written on stdout":
        ('    if FROM_AGY[0]:\n        sys.stdout.write(', '    if False:\n        sys.stdout.write('),
    "agy: a refusal exits 0 (the decision alone)":
        ('        sys.stdout.flush()\n    sys.stderr.write(line + "\\n")\n    sys.exit(2)',
         '        sys.stdout.flush()\n        sys.exit(0)\n    sys.stderr.write(line + "\\n")\n    sys.exit(2)'),
    "agy: a tool's path arguments not read":
        ('    if tool.startswith(AGY):\n', '    if False:\n'),
    "agy: the project taken from the hook's working folder, not the call's paths":
        ('    if in_plasma or not os.environ.get("CLAUDE_PROJECT_DIR"):\n        set_project(',
         '    if False:\n        set_project('),
    "agy: plasma's rules only when the last path named is in plasma":
        ('    in_plasma = next((f for f in map(plasma_root_of, places) if f), None)',
         '    in_plasma = plasma_root_of(places[-1])'),
    "agy: a Cwd outside the workspace taken as the call's own folder (the model picks Cwd for each call)":
        ('        held = [r for r in roots if within(canon(real), canon(r))]', '        held = [real]'),
    "agy: the call's own folder judged plasma by the Cwd alone, not the workspace root that holds it":
        ('bool(plasma_root_of(real) and plasma_root_of(root))', 'bool(plasma_root_of(real))'),
    "agy: the call's own folder judged plasma by the workspace root alone, not the Cwd":
        ('bool(plasma_root_of(real) and plasma_root_of(root))', 'bool(plasma_root_of(root))'),
    "agy: a call with no folder of its own taken for the first path it names":
        ('    OWN[0] = OWN_ROOT[0] = os.path.abspath(os.sep)\n    OWN_PLASMA[0] = False\n',
         '    OWN[0] = OWN_ROOT[0] = os.path.realpath(run_in or cwd)\n    OWN_PLASMA[0] = False\n'),
    "agy: a call naming no path read with the hook's own folder":
        ('    if not places:\n        return None', '    if not places:\n        places = [os.getcwd()]'),
    "agy: a payload in both shapes read as agy's":
        ('    if "tool_name" in payload or "tool_input" in payload:\n        return None',
         '    if False:\n        return None'),
    "Codex: a patch onto the harness not refused":
        ('        target = next((p for p, _ in opened(tool, tool_input) if harness_word(p, harness) or plasma_refusal(p)), None)',
         '        target = None'),
    "Codex: a patch that is not text read as it can be":
        ('        if tool == "apply_patch" and not all(', '        if False and not all('),
    "Codex: a CRLF patch header not read":
        ('(.+?)[ \\t\\r]*$",', '(.+?)[ \\t]*$",'),
    "Codex: an indented patch header not read":
        ('PATCH_FILE = re.compile(r"^[ \\t]*\\*\\*\\*', 'PATCH_FILE = re.compile(r"^\\*\\*\\*'),
    "agy: grep_search's Includes not read as globs":
        ('        globs = [g for g in agy_strings(ti.get("Includes") or []) if g]', '        globs = []'),
    "agy: a plural Directories argument not read as a path":
        ('director(?:y|ies)|target', 'directory|target'),
    "agy: a path argument that is not a string read as it can be":
        ('    if any(agy_strings(v) is None for k, v in args.items()', '    if False and any(agy_strings(v) is None for k, v in args.items()'),
    "Codex: apply_patch's files not read":
        ('    if tool == "apply_patch":\n        return [(p, "")', '    if False:\n        return [(p, "")'),
    "a broken config runs the core":
        ('        deny("guard config: %s. Every call is refused until it is fixed; instead of retrying, "\n'
         '             "fix that file in plasma or ask the user." % e)',
         '        config = ([], [])'),
    "the alert log not written":
        ('        if reason in ("secret_dump_blocked", "keyring_dump_blocked"):', '        if False:'),
}
# A mutant no realistic command tells apart from the real guard goes here, with the reason.
# The mutant below is one half of a fix (Gemini pass 3), enough alone: the coarse text is split at `:` before canon(), and
# canon() now strips a stream from every name too, so no command tells the split's mutant apart.
MAY_SURVIVE = {"Windows: the coarse text split only on spaces before canon()"}
# On Windows the coarse rules read every command of Codex and agy as text before the word rules do, and refuse what these two mutants
# stop the word rules from refusing (a store named in an argv; the project's harness path): only Linux tells them apart.
if os.name == "nt":
    MAY_SURVIVE |= {"Codex: an argv's items read with the metadata exception",
                    "harness_paths: resolved under the project only, not every root agy names"}


def place(tmp, label, text):
    """Writes text as <tmp>/<label>/hooks/guard_tool_use.py, the layout of a plasma checkout:
    the guard finds plasma's hooks/ and config/guard/ from its own location, so a mutant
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
    r = subprocess.run([sys.executable, TEST], capture_output=True, text=True, encoding="utf-8", errors="replace",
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
    # The Windows spellings (S1 to S3 of the PR 364 security review) carry their own file and mutants.
    spelling = subprocess.run([sys.executable, os.path.join(HERE, "test_guard_windows_spellings.py"), "--mutants"]).returncode
    failed = not MUTANTS or missing or survived or spelling
    sandbox.cleanup(failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
