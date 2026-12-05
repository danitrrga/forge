#!/usr/bin/env python3
"""Mutation check for test_guard_tool_use.py: weakens guard_tool_use.py one rule at a
time and requires the suite to fail on every mutant. Runs under `forge test`.

Copied from a downstream project's .claude/hooks/mutate_guard.py at d923f2ce, renamed so
`forge test` runs it, less the downstream project's 6 mutants of rules the core does not carry (the
GUARD_BYPASS toggle and environment switch, LEFTHOOK_BIN set and nested, the pause
file's Write/Edit check and its lexical form; the core has the LEFTHOOK_BIN rule since a later round,
and the mutants numbered 10 are its own); docs/command-guard-design.md. Of the downstream project's
100 left, five search a text forge changed and are rewritten (marked); the mutants numbered
1 to 7 are forge's additions and the "config:" ones its per-project config file.

Why it exists: the independent review (harness-security.md M2) weakened
the guard 25 ways and 11 of those weakened guards still passed the suite of the time.
A suite that cannot tell a working guard from a broken one proves nothing. The mutants
below cover the review's 25 where the rule still exists, plus every rule added since.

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
    # The review's mutants, mapped onto the current code.
    "segment naming a secret is never dangerous (the 13-leak version)":
        ("        if seg_names_secret(pat, seg) and not inert_segment(pat, seg):\n            return True\n", ""),
    "drop the indirect read ($_ after naming a secret)":
        # Rewritten in forge: an awk program that opens nothing is blanked first (8b).
        ("    return any(INDIRECT_READ.search(AWK_PROGRAM.sub(awk_fields, seg)) for seg in segs)", "    return False"),
    "inert_segment always true":
        ("def inert_segment(pat, seg):\n", "def inert_segment(pat, seg):\n    return True\n"),
    # Rewritten in forge: the destination's name is what counts (8b), not every path's.
    "relocate: the source keeps the secret name, not the destination":
        ("bool(re.search(pat, paths[-1]))", "bool(re.search(pat, paths[0]))"),
    "grep and rg always inert (content search of a secret)":
        # Rewritten in forge: everything but a name-only reader prints lines (FORGE_BLOCK 38 and 41).
        ("`grep -C 3 . .env.local` passed.\n        return only_pattern_names(pat, cmd, args, part)",
         "`grep -C 3 . .env.local` passed.\n        return True"),
    "drop the process.env / import.meta.env lookbehind (over-block)":
        # Rewritten in forge: the env pattern carries ENV_TEMPLATE (addition 1).
        (r'r"(?<!process)(?<!process\\)(?<!meta)(?<!meta\\)\.env(?!(?:', r'r"\.env(?!(?:'),
    "drop KEYRING_DUMP check":
        ("if KEYRING_DUMP.search(low) and not REDIRECT_TO_FILE.search(cmd):", "if False:"),
    "drop PROTECTED_FILES check (Read/Write/Edit)":
        # Rewritten in forge: the loop also takes the config's secret_paths and every spelling of the path
        # (as given, joined to the cwd, its realpath: H4 and PR #329).
        ("            for pat in PROTECTED_FILES + secrets:\n                if any(re.search(pat, p) for p in spellings):\n"
         "                    deny(",
         "            for pat in PROTECTED_FILES + secrets:\n                if False:\n                    deny("),
    # A file tool's path resolved against the cwd and through its links, NotebookEdit's path, and a crash
    # that refuses instead of exiting 1 (FORGE_FILE_CASES 16, FILE_CWD_CASES, CRASH_CASES).
    "file tools match the path as given only (a relative path passes)":
        ("    spellings = (path, os.path.normpath(joined), os.path.realpath(joined))", "    spellings = (path,)"),
    "file tools do not follow a symlink (also H4's protected-file check skips the resolved path)":
        ("    spellings = (path, os.path.normpath(joined), os.path.realpath(joined))",
         "    spellings = (path, os.path.normpath(joined))"),
    "NotebookEdit's notebook_path is not read":
        ('FILE_PATH_KEYS = {"Grep": "path", "NotebookEdit": "notebook_path"}', 'FILE_PATH_KEYS = {"Grep": "path"}'),
    "a crash in main exits 1 (the call runs)":
        ("        guard_main(args)\n    except Exception as e:\n", "        guard_main(args)\n    except ZeroDivisionError as e:\n"),
    # FORGE_BLOCK 38: the directory rewrite reads the command name past the wrappers.
    "cd_resolved takes a wrapper for the command name":
        ("                _, cw, _, chdir = command_words(words[k:end], reads)\n",
         "                cw, chdir = words[k:end], \"\"\n"),
    # FORGE_BLOCK 39 and ROOTED: a wrapper's chdir moves the stage, xargs' argument file is read.
    "cd_resolved ignores env -C and sudo -D":
        ("                    here = bases + moved + [x for a in moved if GLOB.search(a) for x in globbed_store_dirs(a)]\n",
         "                    here = bases\n"),
    "cd_resolved skips xargs' argument file stuck to its option":
        ('                read_words = {x: v for x in words[k:end] if x.startswith("-") for v in reads if v and x.endswith(v)}\n',
         "                read_words = {}\n"),
    # FORGE_BLOCK 40: every word of the stage is read, a glob chdir names store directories, nested chdirs add up.
    "cd_resolved skips the words before the command name (a wrapper's option values)":
        ("            if k == name_at:\n                continue\n", "            if k <= name_at:\n                continue\n"),
    "a glob chdir names no store directory":
        ("                    here = bases + moved + [x for a in moved if GLOB.search(a) for x in globbed_store_dirs(a)]\n",
         "                    here = bases + moved\n"),
    "a nested env -C replaces the outer one":
        ("                            chdir = os.path.join(chdir, value) if chdir else value\n",
         "                            chdir = value\n"),
    "command_words does not report xargs -a":
        ('                        elif (name, c) == ("xargs", "a") and reads is not None:', "                        elif False:"),
    "command_words does not report xargs --arg-file":
        ('                elif a.split("=", 1)[0] == "--arg-file" and name == "xargs" and reads is not None:',
         "                elif False:"),
    "inert_command ignores xargs' argument file":
        ("    if any(re.search(pat, r) for r in reads):\n        return False  #", "    if False:\n        return False  #"),
    "echoes counts xargs -a FILE echo as an echo":
        ("    return not any(pat is None or re.search(pat, r) for r in reads) and bool(words) and", "    return bool(words) and"),
    # FORGE_BLOCK 41, FORGE_ALLOW 41, FILE_CWD_CASES: the Neon review of a30fff2.
    "the directory rewrite reaches a wrapper's -C value (env -C ~ grep -rn foo src refused)":
        ("            if not hit and cmdname in DIR_READERS and k > name_at:\n",
         "            if not hit and cmdname in DIR_READERS:\n"),
    "the lowercased env -c is not an option with a value":
        ('"env": "uCSc"', '"env": "uCS"'),
    "echoes refuses every xargs argument file":
        ("not any(pat is None or re.search(pat, r) for r in reads)", "not any(True for r in reads)"),
    "Grep with no path is not checked":
        ('            path = path or "."', "            path = path"),
    "Grep's glob is not read":
        ("            if isinstance(glob, str) and glob:\n", "            if False:\n"),
    "drop harness write block":
        ("    if harness_write(pcmd):", "    if False:"),
    "drop DANGEROUS_SHELL loop":
        ("            deny(reason)\n    for d in OOB_DOMAINS:", "            pass\n    for d in OOB_DOMAINS:"),
    "drop out-of-band domains":
        # Rewritten in forge: the message says what to do instead.
        ('            deny("out-of-band exfiltration domain matched (%s). Instead, send nothing "\n'
         '                 "there; ask the user if a collector is really needed" % d)', "            pass"),
    "drop .pem from SECRET_FILES":
        (r'r"credentials\.json", *SSH_KEYS, r"\.pem\b",', r'r"credentials\.json", *SSH_KEYS,'),
    "drop id_ed25519 from SECRET_FILES":
        # Rewritten in forge: SSH_KEYS carries id_ecdsa and id_dsa after it (addition 4).
        (r'SSH_KEYS = (r"id_rsa\b", r"id_ed25519\b", ', r'SSH_KEYS = (r"id_rsa\b", '),
    "drop backslash-newline join":
        ('    low = re.sub(r"\\\\\\r?\\n", " ", low)\n    segs', "    segs"),
    # Rules added after the independent review.
    "drop the lefthook bypass checks":
        ("    reason = hook_bypass(pcmd)\n    if reason:", "    reason = None\n    if reason:"),
    "drop the issue-create rule (gh issue create passes in every project)":
        ("    reason = issue_create_refusal(pcmd)\n    if reason:", "    reason = None\n    if reason:"),
    "issue-create rule needs a backlog script again (gh issue create passes where there is none)":
        ("    for seg in pieces(pcmd):\n        if _creates_issue(seg):\n            return (\"gh issue create is refused:",
         "    if not any(os.path.isfile(os.path.join(d, \"scripts\", \"backlog\", \"backlog.mjs\")) for d in (PROJECT, CWD[0])):\n"
         "        return None\n    for seg in pieces(pcmd):\n        if _creates_issue(seg):\n            return (\"gh issue create is refused:"),
    "drop the Orca chat rule (a second chat of the same agent opens)":
        ("    reason = orca_chat_refusal(pcmd) if \"orca\" in low else None\n", "    reason = None\n"),
    "Orca chat rule counts every agent's chats, not the launched agent's":
        ("str(a.get(\"agent\")).lower() == agent]", "True]"),
    "Orca chat rule ignores ORCA_NEW_TOPIC":
        ("    has_topic = has_topic or any(n == \"ORCA_NEW_TOPIC\" and v.strip() for n, v in assigns)\n", ""),
    "Orca chat rule takes an empty ORCA_NEW_TOPIC as a reason":
        ("n == \"ORCA_NEW_TOPIC\" and v.strip()", "n == \"ORCA_NEW_TOPIC\""),
    "Orca chat rule covers claude too":
        ("agent in ORCA_OWN_AGENTS else", "False else"),
    "Orca chat rule asks only the working directory, no walk up to the worktree":
        ("ORCA_WALK_UP = 6", "ORCA_WALK_UP = 1"),
    "Orca chat rule crashes when orca is not installed (exit 1 does not block, but the note is lost)":
        ("        except OSError as e:\n            return None, \"orca did not run", "        except ZeroDivisionError as e:\n            return None, \"orca did not run"),
    "Orca chat rule waits for a slow orca without a limit":
        ("                               timeout=left, stdin", "                               timeout=None, stdin"),
    "drop git commit -n":
        ('        if re.match(r"^-[a-zA-Z]+$", a) and "n" in a[1:]:', "        if False:"),
    "drop .env.example exclusion (over-block)":
        # Rewritten in forge: the exclusion is every template, not .env.example alone.
        (r'''\.env(?!(?:\.[\w-]+)*?\." + ENV_TEMPLATE + r"(?![\w.-]))\b"''', r'''\.env\b"'''),
    "drop the glob patterns":
        (r'r"\.en[*?\[]", r"\.\[e\]", r"\.e\{",', ""),
    "drop the name-fragment pattern":
        ("""    r"(?:^|[\\s=/'\\"])\\.en?(?=$|[\\s;&|'\\"}]|\\$)",\n""", ""),
    "drop .mcp.json and codex from SECRET_FILES":
        (r'r"\.mcp\.json", r"\.codex[\\/]config\.toml",', ""),
    "drop the user-level credential stores":
        (r'r"\.config/gh/hosts\.yml", r"\.npmrc\b", r"com\.vercel\.cli/auth\.json",', ""),
    "prose args lose their substitutions (-m \"$(cat secret)\" passes)":
        ('seg = seg[:a0] + (" ".join(subs) or "PROSE") + seg[b0:]', 'seg = seg[:a0] + "PROSE" + seg[b0:]'),
    "prose treatment for every command (ssh 'cat secret' passes)":
        ("tuple(strip_prefix(words)[:2]) in PROSE_BEARING:", "True:"),
    "prose split ignores pipes (gh pr list | sh -c '...' passes)":
        ('PROSE_SEP = re.compile(r"&&|\\|\\||[;&|\\n]")', 'PROSE_SEP = re.compile(r"&&|\\|\\||[;\\n]")'),
    "unquoted prose heredocs lose their substitutions":
        ('            if not quoted and ("$(" in body', '            if False and ("$(" in body'),
    "a prose heredoc line may carry another command before the idiom":
        (r'_PLAIN = r"[^;&|<>`$()\n]*?"', r'_PLAIN = r".*?"'),
    "a prose heredoc line may start with any command":
        (r'_LEAD = r"^(?P<lead>(?:[^<\n]*?(?:&&|;))?)\s*"', r'_LEAD = r"^(?P<lead>.*?)"'),
    "gh release counts as a message verb (uploads a file)":
        (r'gh\s+(?:pr|issue)\s+(?:create|edit|comment|review|close)', r'gh\s+(?:pr|issue|release)\s+\w+'),
    "prose heredoc stripped without its closing delimiter (bash agrees, may survive)":
        ("        if end is None:\n            continue\n", "        if end is None:\n            end = len(lines)\n"),
    "prose idiom accepted inside an open quote":
        ('        if before.endswith("\\\\") or split_words(before) is None:',
         '        if before.endswith("\\\\"):'),
    "shell words not checked (quote-split names pass)":
        ("    return tokens is not None and any(re.search(pat, t) for t in tokens)", "    return False"),
    "drop pipe-to-exec (ls secret | xargs cat)":
        ('    if PIPE_TO_EXEC.search("|".join(blank_grep_patterns(st) for st in rest)):\n        return False\n', ""),
    "cp/ln destination read as the first path, not the last":
        ("        dest, srcs = paths[-1:], paths[:-1]", "        dest, srcs = paths[:1], paths[1:]"),
    "drop cp -t":
        ('            if (a == "--target-directory" or (m and not m.group(1))) and i + 1 < len(args):', "            if False:"),
    "drop sed -i / perl -i":
        ("""    elif cmd in ("sed", "perl") and any(""", """    elif False and any("""),
    "drop redirect targets":
        # Rewritten in forge: a `>` in quotes is text unless the command runs quoted text (8f).
        # Rewritten in forge: each redirect word is expanded for braces (round 9).
        ("    out = [(t, WRITE) for m in REDIRECT_TARGET.finditer(seg)\n"
         "           for t in brace_words(m.group(1) + (\"(\" if m.group(1).endswith(\"$\") and seg[m.end():m.end() + 1] == \"(\" else \"\"))\n"
         "           if not any(a <= seg.find(\">\", m.start()) < b for a, b in spans)]", "    out = []"),
    "drop nested bash -c":
        ('    bodies = nested_bodies(words, NESTING_SHELLS + ("xargs",))\n    if not bodies:', '    bodies = []\n    if not bodies:'),
    "drop interpreter writes":
        ("        if WRITEISH.search(c) and any(", "        if False and any("),
    "ignore cd inside the command":
        ("                base = os.path.join(base, d)", "                pass"),
    "ignore variables when resolving write targets":
        ("                if harness_target(t2 if t2 is not None else t, level) or", "                if harness_target(t, level) or"),
    "an unknown cd target moves the directory away (bypass)":
        ("            if d is not None:\n                base = os.path.join(base, d)",
         "            base = os.path.join(base, d) if d is not None else '/nonexistent'"),
    "no prose stripping (commit messages block)":
        ("    pcmd = strip_prose(cmd)", "    pcmd = cmd"),
    "every mention of hooksPath counts as a set (over-block)":
        ('    if "hookspath" in low.translate(_UNQUOTE) and hookspath_set(cmd):', '    if "hookspath" in low.translate(_UNQUOTE):'),
    "git config core.hooksPath <value> not seen":
        ("            if after or \"xargs\" in wrappers:\n                return True", "            pass"),
    "drop -c core.hooksPath= and GIT_CONFIG_* env":
        ('    if re.search(r"-c\\s*core\\.hookspath\\s*=|git_config_(?:key|parameters|count)", low):', "    if False:"),
    "drop .git/config from the harness paths":
        ('    r"|(?:^|/)\\.git/config$"\n', ""),
    "drop interpreter heredocs":
        ("+ list(heredoc_code(cmd))", ""),
    "drop pipe split in harness writes":
        ("        for part in split_pipes(seg):", "        for part in [seg]:"),
    "harness scope: any path counts, scratch copies too (over-block)":
        ("    if not inside:\n        return False", "    if False:\n        return False"),
    "harness scope: nothing counts":
        ("    if not inside:\n        return False", "    if True:\n        return False"),
    "the hooks' bytecode cache is not the harness (a forged .pyc can be written)":
        ("    if not inside:\n        return False", '    if not inside or "/__pycache__" in real:\n        return False'),
    "drop git checkout/restore of harness files":
        ('        if sub and sub[0] in ("checkout", "restore"):', "        if False:"),
    "drop git rm / git mv of harness files":
        ('        elif sub and sub[0] in ("rm", "mv"):', "        elif False:"),
    "drop the Grep path check":
        # Rewritten in forge: Grep's key is a row of FILE_PATH_KEYS, beside NotebookEdit's.
        ('FILE_PATH_KEYS = {"Grep": "path", ', "FILE_PATH_KEYS = {"),
    # Rules added in the fix round after the break-it round on PR #23.
    "U11 log dir made outside the try (an unwritable log exits 1)":
        # Rewritten in forge: the variable is FORGE_GUARD_LOG_DIR.
        ('    try:\n        log_dir = os.environ.get("FORGE_GUARD_LOG_DIR") or os.path.join(ROOT, "logs")\n        os.makedirs(log_dir, exist_ok=True)\n',
         '    log_dir = os.environ.get("FORGE_GUARD_LOG_DIR") or os.path.join(ROOT, "logs")\n    os.makedirs(log_dir, exist_ok=True)\n    try:\n'),
    "U14 git global options not skipped":
        ('    while i < len(args) and args[i].startswith("-"):', "    while False:"),
    "U44 only the full --no-verify":
        (r'r"--no-v(?:e(?:r(?:i(?:f(?:y)?)?)?)?)?(?![\w-])"', r'r"--no-verify\b"'),
    "U46 -t only as its own word":
        ('m = re.match(r"^-[a-zA-Z]*t(.*)$", a) if cmd != "rsync" else None', 'm = re.match(r"^-t()$", a) if cmd != "rsync" else None'),
    "U47 the harness dirs do not count":
        ("    return (level >= WRITE and real in HARNESS_DIRS) or (level >= WHOLE and real == PROJECT)", "    return False"),
    "U47 the repo root counts for every write (cp x . blocked)":
        ("(level >= WHOLE and real == PROJECT)", "(real == PROJECT)"),
    "U47 deletes count like writes (rm -rf . passes)":
        ("        out += [(p, WHOLE) for p in paths]", "        out += [(p, WRITE) for p in paths]"),
    "U47 a copy's destination/<source name> not checked":
        ('                out.append((d, WHOLE) if whole else (os.path.join(d, name), WRITE))', "                pass"),
    "U47 a contents sync counts as a named copy":
        ('                whole = s.endswith("/") or s.endswith("/.") or not name', "                whole = False"),
    "U47 a move's sources not checked":
        ("        if cmd == \"mv\":\n            out += [(s, WHOLE) for s in srcs]", "        if cmd == \"mv\":\n            pass"),
    "U47 globs in a target not expanded":
        # Rewritten in forge: the answer is kept per target (round 9), so `return any(` moved.
        ("    if GLOB.search(p):\n        # Asked once", "    if False:\n        # Asked once"),
    "U47 no stand-in name for a glob":
        ('] + ["_g_"] if GLOB.search(part)', '] if GLOB.search(part)'),
    "U47 glob names matched anywhere, not where the harness is (over-block)":
        ("        hit = HARNESS_PATH.match(os.path.relpath(real, root))", "        hit = HARNESS_PATH.search(real)"),
    "U73 a link's source not checked":
        ("            out += [(s, WRITE) for s in srcs]", "            pass"),
    "U17 the Read tool may open the user-level stores":
        # Rewritten in forge: `\\b`, not `$`, after each name (round 9).
        ('    r"/\\.secrets\\b", r"/\\.config/gh/hosts\\.yml\\b", r"/\\.npmrc\\b", r"com\\.vercel\\.cli/auth\\.json\\b",\n', ""),
    "U17 the Read tool may open a test login":
        # Rewritten in forge: the first entry ends in `\\b`, not `$` (round 9).
        ('    r"credentials[^/]*\\.local\\b", r"/\\.dev-credentials[^/]*$",\n', ""),
    "a test login readable from Bash":
        ('    r"credentials[^/\\s\'\\"]*\\.local\\b", r"\\.dev-credentials\\b",\n', ""),
    "Hindsight's client config and control token readable from Bash":
        ('    r"coding-agent\\.json", r"control\\.token",\n', ""),
    "the Read tool may open the .bak copy of Hindsight's client config":
        # Rewritten in forge: control.token lost its `$` too (round 9), so only this one is put back.
        ('r"/coding-agent\\.json", r"/control\\.token",', 'r"/coding-agent\\.json$", r"/control\\.token",'),
    "U72 drop the aws, kube and docker stores":
        ('    r"\\.aws/credentials\\b", r"\\.kube/config\\b", r"\\.docker/config\\.json\\b",\n', ""),
    "pipeline judged by its first command (ls | cat secret passes)":
        ("    parts = [p for p in stages if seg_names_secret(pat, p)]\n    return bool(parts) and all(inert_command(pat, p) for p in parts)",
         "    return inert_command(pat, seg)"),
    "find always inert (find -exec cat passes)":
        ('        return not any(a in ("-exec", "-execdir", "-ok", "-okdir") for a in args)', "        return True"),
    "find never inert (over-block)":
        ('    if cmd == "find":', "    if False:"),
    "U13 a grep for a secret's name counts as a read (over-block)":
        ("`grep -C 3 . .env.local` passed.\n        return only_pattern_names(pat, cmd, args, part)",
         "`grep -C 3 . .env.local` passed.\n        return False"),
    "U13 every grep that names a secret is a search for its name":
        ("def only_pattern_names(pat, cmd, args, seg):\n", "def only_pattern_names(pat, cmd, args, seg):\n    return True\n"),
    "Python heredoc prose not blanked (over-block)":
        ("    text = _python_prose(_prose_heredocs(cmd))", "    text = _prose_heredocs(cmd)"),
    "a Python heredoc that starts a process is blanked too":
        ("    if any(t.type == tokenize.NAME and", "    if False and any(t.type == tokenize.NAME and"),
    "a one-word Python literal counts as prose":
        (r'and re.search(r"\S\s+\S", words):', r'and True:'),
    "an unquoted heredoc counts as Python prose":
        (r"""(?:(['\"])(\w+)\1|\\(\w+))""", r"""(?:(['\"]?)(\w+)\1|\\(\w+))"""),
    "U64 no public-key exemption (over-block)":
        ("    if (pat in SSH_KEYS and", "    if (False and"),
    "U13 an e inside a flag cluster read as -E (grep -ei <secret> passes)":
        ('"grep": set("abcghilnopqrstuvwxyz")', '"grep": set("abceghilnopqrstuvwxyz")'),
    "rm of a secret counts as a read (over-block)":
        ('"du", "wc", "file", "rm", "tree"}', '"du", "wc", "file", "tree"}'),
    "U64 a rebuilt name counts as a public key":
        ('            and not re.search(r"\\$\\{|\\$\\(|`", low) and not PIPE_TO_EXEC.search(low)):', "            ):"),
    "a pipe into the shell's `.` is not an exec (| . /dev/stdin passes)":
        (r"|parallel|while|source)\b|\.(?=\s|$))", r"|parallel|while|source)\b)"),
    # A nested shell whose body has a ; or a pipe.
    "harness writes: no quote-aware cut":
        ("    if _segments_write(split_unquoted(text, SEGMENT_SPLIT), pipeline, start):\n        return True\n", ""),
    "segments(): no quote-aware cut":
        ("    return blind + [s for s in split_unquoted(text, SEGMENT_SPLIT) if s not in seen]", "    return blind"),
    "pieces(): later commands of a pipe not checked":
        ("for p in [s] + pipeline(s)[1:]]", "for p in [s]]"),
    "git commit -n not looked for inside a nested shell":
        ("        return any(commit_n(p) for a in bodies for p in pieces(a))", "        return False"),
    # jq whose filter names `.env` as a JSON field.
    "jq always inert (jq -R . <secret> passes)":
        ("        return only_jq_path_names(pat, args, part)", "        return True"),
    "jq never inert (over-block)":
        ("        return only_jq_path_names(pat, args, part)", "        return False"),
    "jq file operands not checked":
        ("    return not any(re.search(pat, f) for f in files)", "    return True"),
    "jq string literal naming a secret not checked":
        ("    if any(re.search(pat, s) for s in JQ_STRING.findall(filt)):", "    if False:"),
    "jq accepts any long option (--from-file)":
        ("            if a not in JQ_BOOL_LONG:", "            if False:"),
    "jq accepts any short flag (-f)":
        ("            if not set(a[1:]) <= JQ_BOOL_SHORT:", "            if False:"),
    "grep ignores a substitution in the segment":
        ('    if reads_behind(seg):\n        return False\n    ops = grep_operands(cmd, args)', '    ops = grep_operands(cmd, args)'),
    "jq ignores a substitution in the segment":
        ('    if reads_behind(seg):\n        return False\n    positional = []', "    positional = []"),
    # forge's additions (docs/command-guard-design.md), one or more each.
    "1. .env.example is the only template":
        ('ENV_TEMPLATE = r"(?:example|sample|template|dist)"', 'ENV_TEMPLATE = r"(?:example)"'),
    "1. Bash: a template word anywhere makes a template (.env.sample.local passes)":
        (r'''+ ENV_TEMPLATE + r"(?![\w.-]))\b"''', r'''+ ENV_TEMPLATE + r"\b)\b"'''),
    "1. Read: a template word anywhere makes a template (.env.sample.local opens)":
        ('+ ENV_TEMPLATE + r"$)|$)"', '+ ENV_TEMPLATE + r")|$)"'),
    "1. Read: a template only right after .env (.env.tunnel.sample protected)":
        (r'''r"\.env(?:\.(?!(?:[^/]*\.)?" + ENV_TEMPLATE''', r'''r"\.env(?:\.(?!" + ENV_TEMPLATE'''),
    "2. base64: any pipe counts again (| base64 -d | head refused)":
        (r'''    r"(\|\s*(?:sudo''', r'''    r"(\||\|\s*(?:sudo'''),
    "2. base64: a pipe into an interpreter passes":
        (r'''|python[\d.]*|perl|ruby|node|php|deno|bun|source|eval|xargs)\b"''', r''')\b"'''),
    "2. base64: a pipe into the shell's `.` passes":
        (r'''    r"|\|\s*\.(?=\s|$)|\$\(''', r'''    r"|\$\('''),
    "2. base64: a decode inside a substitution passes":
        (r'''|\$\(|`|<\(|\bsh\b''', r'''|\bsh\b'''),
    "3. forge's hooks/ and config/guard/ are not harness":
        ('MACHINE_HARNESS = [os.path.join(FORGE, "hooks"), os.path.join(FORGE, "config", "guard"),', "MACHINE_HARNESS = ["),
    "3. forge's config/guard/ is not harness":
        (', os.path.join(FORGE, "config", "guard"),', ","),
    "3. the directories that hold forge's harness do not count":
        ("    if level >= WRITE and real in MACHINE_DIRS:", "    if False:"),
    "3. forge's harness checked only inside the project":
        ("    if any(real == b or real.startswith(b + \"/\") for b in MACHINE_HARNESS):\n        return True\n", ""),
    "3. a glob does not expand to guard/":
        ('"lefthook-local.yml", "guard", ', '"lefthook-local.yml", '),
    "4. Bash may print ~/.claude.json":
        (r'''    r"(?:^|[\s/=])\.claude\.json", r"\.aws/config\b", FORGE_CREDENTIALS,''', r'''    r"\.aws/config\b", FORGE_CREDENTIALS,'''),
    "4. .claude.json anywhere in a name (forge's projects refused)":
        (r'''    r"(?:^|[\s/=])\.claude\.json", r"\.aws/config\b",''', r'''    r"\.claude\.json", r"\.aws/config\b",'''),
    "8d. a quote before .claude.json counts again (forge's project code refused)":
        (r'''    r"(?:^|[\s/=])\.claude\.json", r"\.aws/config\b",''', r'''    r"(?:^|[\s/'\"=])\.claude\.json", r"\.aws/config\b",'''),
    "4. Bash may print ~/.aws/config":
        (r''', r"\.aws/config\b", FORGE_CREDENTIALS,''', r''', FORGE_CREDENTIALS,'''),
    "4. Bash may print forge's credentials/":
        (r''', r"\.aws/config\b", FORGE_CREDENTIALS,''', r''', r"\.aws/config\b",'''),
    "4. the Read tool may open the new stores":
        (r'''    r"/\.claude\.json", r"/\.aws/config\b", r"/id_ecdsa", r"/id_dsa", FORGE_CREDENTIALS_PATH,''', ""),
    "4. id_ecdsa and id_dsa are not keys in Bash":
        (r''', r"(?<!\w)id_ecdsa\b", r"(?<!\w)id_dsa\b")''', ")"),
    "4. the .pub exemption knows only rsa and ed25519 (cat id_ecdsa passes)":
        ("id_(?:rsa|ed25519|ecdsa|dsa)(?!", "id_(?:rsa|ed25519)(?!"),
    "4. key names unanchored (valid_dsa.py refused)":
        (r'''r"(?<!\w)id_ecdsa\b", r"(?<!\w)id_dsa\b"''', r'''r"id_ecdsa\b", r"id_dsa\b"'''),
    "4. forge's credentials/ only as an absolute path":
        (r'''FORGE_CREDENTIALS = r"(?:^|[\s/'\"=])" + _FORGE_NAME''', r'''FORGE_CREDENTIALS = r"/" + _FORGE_NAME'''),
    "5. HUSKY=0 passes":
        ('    if any(n == "husky" and SWITCH_OFF.match(v) for n, v in assigns):', "    if False:"),
    "5. LEFTHOOK=0 passes":
        ('    if any(n == "lefthook" and SWITCH_OFF.match(v) for n, v in assigns):', "    if False:"),
    "5. quotes are text, not the shell's (LEFTHOOK='0', 'LEFTHOOK'=0, \"HUSKY\"=0, 'LEFTHOOK_BIN'=x pass)":
        ('        words = split_words(REDIRECTION.sub(" ", seg))\n        if words is None:\n            found',
         '        words = REDIRECTION.sub(" ", seg).split()\n        if words is None:\n            found'),
    "5. .husky/ is not a harness path":
        ('    r"|(?:^|/)\\.husky(?:/|$)"\n', ""),
    "5. a glob does not expand to .husky":
        ('"guard", ".husky",', '"guard",'),
    "6. ~/.codex/hooks.json is not harness":
        (',\n                   os.path.join(HOME, ".codex", "hooks.json")]', "]"),
    "6. ~/.codex does not count as a directory that holds it":
        (', os.path.join(HOME, ".codex")}', "}"),
    "6. a glob does not expand to hooks.json":
        ('".husky",\n                 "hooks.json")', '".husky")'),
    "7. redirections read as values (git config core.hooksPath 2>&1 refused)":
        ('            words = split_words(REDIRECTION.sub(" ", stage))', "            words = split_words(stage)"),
    "7. a redirection's target read as a value (> /tmp/h refused)":
        (r'''|\s*[^\s;&|<>()'\"]+)")''', r'''|[^\s;&|<>()'\"]+)")'''),
    "7. a redirection eats the value after its target (> /tmp/h /x passes)":
        (r'''|\s*[^\s;&|<>()'\"]+)")''', r'''|\s*.*)")'''),
    # 8. The friction fixes from the replay of one project's recorded commands, each in both directions.
    "8b. cd and mkdir inert even with a substitution":
        ("        return not SUBSTITUTES.search(part)\n", "        return True\n"),
    "8b. cd, pushd and mkdir not inert (over-block)":
        ('NO_SUBSTITUTION = {"cd", "pushd", "mkdir"}', "NO_SUBSTITUTION = set()"),
    "8b. awk inert whatever its program opens":
        ("    return len(args) == i + 1 and not AWK_OPENS.search(args[i])", "    return len(args) == i + 1"),
    "8b. awk inert with a file operand":
        ("    return len(args) == i + 1 and not AWK_OPENS.search(args[i])",
         "    return len(args) >= i + 1 and not AWK_OPENS.search(args[i])"),
    "8b. awk never inert (over-block)":
        ("        return inert_awk(args, part)", "        return False"),
    "8b. an awk program blanked even when it can open":
        ("    return m.group(0) if AWK_OPENS.search(m.group(2)) else m.group(1)",
         "    return m.group(1)"),
    "8b. awk's $N read as the shell's arguments (over-block)":
        ("INDIRECT_READ.search(AWK_PROGRAM.sub(awk_fields, seg))", "INDIRECT_READ.search(seg)"),
    "8b. a grep flag with its number attached not understood (over-block)":
        ('            if not set(a[1:].rstrip("0123456789")) <= (bools | {"m"} if a[-1].isdigit() else bools):',
         "            if not set(a[1:]) <= bools:"),
    "8b. ssh inert whatever its remote command":
        ("                and not any(re.search(pat, a) for a in args[:-1]) and not secret_dump(pat, bodies[0]))",
         "                and not any(re.search(pat, a) for a in args[:-1]))"),
    "8b. a move into a secret name not inert (over-block)":
        ("bool(re.search(pat, paths[-1]))", "all(re.search(pat, p) for p in paths)"),
    "8c. a loop variable not replaced by the name it lists":
        ('        low = re.sub(r"\\$\\{%s\\}|\\$%s(?!\\w)" % (var, var), lambda _: name, low)', "        pass"),
    "8c. echo and printf inert however loud the command":
        ("    quiet = not LOUD.search(low)", "    quiet = True"),
    "8c. a redirect into a file is not loud":
        (r'''SUBSTITUTES.pattern + r"|>(?!\s*(?:&|/dev/null\b))|"''', r'''SUBSTITUTES.pattern + r"|"'''),
    "8c. a loop header with a substitution skipped":
        (r'''\s+in\s+([^`$<>()[\]{}:,]*?)\s*$")''', r'''\s+in\s+(.*?)\s*$")'''),
    "8c. a Python for loop read as a shell loop header":
        (r'''\s+in\s+([^`$<>()[\]{}:,]*?)\s*$")''', r'''\s+in\s+([^`$<>()]*?)\s*$")'''),
    "8c. echo and printf never inert (over-block)":
        ("        if seg in headers or (quiet and echoes(seg, pat)):", "        if seg in headers:"),
    "8c. loop headers never skipped (over-block)":
        ("        if seg in headers or (quiet", "        if False or (quiet"),
    "8c. if is not a prefix (over-block)":
        ('"else", "if", "elif", "while"', '"else", "while"'),
    # Owner decision (option b): a file-writing heredoc's body is matched like any other text. The mutants of
    # runs_later, LEAVES_FILE, SHOWS_FILE and SHELL_STARTUP went with that code; this one puts the blanking back
    # (the idiom as it stood), and FORGE_BLOCK 42's five same-call bypasses must kill it.
    "8e. a file-writing heredoc's body is blanked again (same-call bypass)":
        ('PROSE_HEREDOC = [\n', 'PROSE_HEREDOC = [\n    re.compile(_LEAD + r"cat\\s*>>?\\s*(?P<t>[^\\s;&|<>`()]+)\\s*" + _DELIM),\n'),
    # The prose scan follows bash's heredocs (FORGE_BLOCK 43): walking a non-idiom body blanks live commands again.
    "8f. the scan walks a non-idiom heredoc's body (an idiom-looking line in it blanks live commands)":
        ("        if inside:\n            continue\n", ""),
    "8f. a terminator with leading spaces ends a << body (bash strips nothing there)":
        ("terminators[0].setdefault(ln, [])", "terminators[0].setdefault(ln.strip(), [])"),
    "8f. a <<- terminator indented with spaces ends the body (bash strips leading tabs only)":
        ('terminators[1].setdefault(ln.lstrip("\\t"), [])', "terminators[1].setdefault(ln.strip(), [])"),
    "8f. a << body ends at a tab-indented terminator (the <<- table for every heredoc)":
        ("terminators[bool(o.group(1))]", "terminators[1]"),
    "8f. only the first heredoc of a line is followed":
        ("for o in HEREDOC_OPENER.finditer(lines[at]):", "for o in list(HEREDOC_OPENER.finditer(lines[at]))[:1]:"),
    "8f. a delimiter quoted with \\ inside \"...\", $'...' or $\"...\" is undone as plain quotes (body ends early)":
        ("        if _UNDONE_QUOTING.search(o.group(2)):\n            return len(lines)\n", ""),
    "8f. the Write tool hint keys on any > (fd redirects included)":
        ('FILE_WRITE_ON_LINE = re.compile(r"(?:^|[^\\d&>])[&1]?>>?\\|?(?!&)(?!\\s*/dev/null\\b)|\\btee\\b")',
         'FILE_WRITE_ON_LINE = re.compile(r">|\\btee\\b")'),
    # The hint goes with a refusal only when the file-writing heredoc's body caused it (NO_WRITE_HINT's
    # --no-verify and store-read rows after a plain body).
    "8f. the Write tool hint is attached to every refusal of a call that opens a file-writing heredoc":
        ('DENY_NOTE[0] = WRITE_HINT if body_caused(cmd, secrets) else ""', "DENY_NOTE[0] = WRITE_HINT"),
    "8f. the hint is not reset before the guard-config refusal":
        ('    DENY_NOTE[0] = ""\n    try:', "    try:"),
    "8e. text fed to grep is code (over-block)":
        ('    re.compile(_LEAD + r"(?:grep|rg)\\b" + _PLAIN + _DELIM),\n', ""),
    "8e. a pathspec after -F - makes the message code (over-block)":
        ('r"(?:-F|--file)\\s*-(?=\\s|<)" + _PLAIN + _DELIM', 'r"(?:-F|--file)\\s*-\\s*" + _DELIM'),
    "8f. a `>` in quotes is text even where quoted text runs as shell":
        ("            for t, level in write_targets(part, not RUNS_QUOTED.search(seg)):",
         "            for t, level in write_targets(part, True):"),
    "8f. awk's own redirect is not seen":
        ("|[gmn]?awk|perl|ruby)\\b\")", "|perl|ruby)\\b\")"),
    "8f. a `>` in quotes is a redirect again (over-block)":
        ("    spans = _quoted_spans(seg) if quoted_text else []", "    spans = []"),
    "8g. printf -v counts as printing a name":
        ('(words[0] == "printf" and not any(\n        w.startswith("-v") for w in words[1:]))', 'words[0] == "printf"'),
    "8g. an interpreter's spawn does not run quoted text":
        ("|exec\\w*|spawn\\w*|system|popen|subprocess|child_process|", "|exec|"),
    "9. a tool_name that is not a string crashes the guard":
        ("    if not tool or not isinstance(tool, str):", "    if not tool:"),
    "9. a one-word commit message is never prose (git commit -m .env refused)":
        ('        seg = ONE_WORD_MESSAGE.sub(r"\\1PROSE", seg)\n', ""),
    "9. a one-word message may be a word the shell expands (-m .env* passes)":
        ('_WORD = r"[^\\s\'\\"`$()<>*?\\[\\]{}\\\\;&|]+"', '_WORD = r"[^\\s\'\\"]+"'),
    "9. a one-word message may run on into the next word (-m .env* passes)":
        ('(?:%s|\'%s\'|\\"%s\\")(?=\\s|$)"', '(?:%s|\'%s\'|\\"%s\\")"'),
    "9. any word before -m (git commit --author -m .env passes)":
        ("(?:\\s+(?:-[aqsv]+|--(?:amend|no-edit|all|quiet|signoff|allow-empty|verbose)))*", "(?:\\s+\\S+)*"),
    "10. LEFTHOOK_BIN is not looked for (LEFTHOOK_BIN=/bin/true git commit passes)":
        ('    if any(n == "lefthook_bin" for n, v in assigns):', '    if False:'),
    "10. an assignment is looked for as text anywhere (echo \"LEFTHOOK_BIN=$LEFTHOOK_BIN\" refused)":
        ('        words = split_words(REDIRECTION.sub(" ", seg))\n        if words is None:', '        words = None\n        if words is None:'),
    "10. export, declare and typeset are not assignments (export LEFTHOOK_BIN=/bin/true passes)":
        ("        if rest and os.path.basename(rest[0]) in ENV_DECLARERS:", "        if False:"),
    "10. a nested shell's or eval's body is not read (bash -c 'LEFTHOOK_BIN=/bin/true git commit' passes)":
        ("        for body in bodies:\n            found += command_assignments(body, depth + 1)", "        for body in bodies:\n            pass"),
    "10. a command substitution's body is not read (echo \"$(HUSKY=0 git push)\" passes)":
        ("        bodies += [b for w in words if SUBSTITUTION_OPEN.search(w) for b in SUBSTITUTION_OPEN.split(w)[1:]]\n", ""),
    "10. a command the shell cannot parse is not read as text (an open quote passes)":
        ("            found += [(m.group(1), m.group(2)) for m in LOOSE_ASSIGNMENT.finditer(seg)]", "            found += []"),
    "10. a later command of a pipe is not a command (ls | LEFTHOOK_BIN=/bin/true git commit passes)":
        ("    for seg in pieces(text):\n        words = split_words(REDIRECTION", "    for seg in segments(text):\n        words = split_words(REDIRECTION"),
    "10. LEFTHOOK_BIN refused wherever it is named (unset, grep and echo refused)":
        ('    if "hookspath" in low.translate(_UNQUOTE) and hookspath_set(cmd):\n        return "overriding',
         '    if "lefthook_bin" in low:\n        return "LEFTHOOK_BIN chooses the hooks binary"\n'
         '    if "hookspath" in low.translate(_UNQUOTE) and hookspath_set(cmd):\n        return "overriding'),
    "11. a pipe's later command read as the value (git config core.hooksPath | head -1 refused)":
        ("        for stage in pipeline(seg):", "        for stage in [seg]:"),
    "11. a setter inside sh -c / eval is not looked for":
        ("                if any(hookspath_set(a) for a in bodies):\n                    return True\n", ""),
    "11. an unquoted eval's command is not read (eval git config core.hooksPath /x passes)":
        ('            if words and words[0] == "eval":\n                words = words[1:]\n', ""),
    "11. --unset of core.hooksPath allowed":
        ("            if any(w in GIT_CONFIG_UNSET for w in before):\n                return True\n", ""),
    "11. a read flag no longer lets core.hooksPath through (--get refused)":
        ("            if any(w in GIT_CONFIG_READ for w in before):\n                continue\n", ""),
    "12. ~/.hindsight/*.json|token|env not a credential store in Bash":
        ('FORGE_CREDENTIALS, HINDSIGHT_STORE,\n    FORGE_CONFIG_SECRETS,\n]', 'FORGE_CREDENTIALS,\n    FORGE_CONFIG_SECRETS,\n]'),
    "12. ~/.hindsight/*.json|token|env not a protected file":
        ('FORGE_CREDENTIALS_PATH,\n    HINDSIGHT_STORE, FORGE_CONFIG_SECRETS_PATH,\n]', 'FORGE_CREDENTIALS_PATH,\n    FORGE_CONFIG_SECRETS_PATH,\n]'),
    "12. ~/.hindsight/ subdirectories read as stores (over-block)":
        ("(?:profiles/[^/\\s'\\\"]*\\.env|[^/\\s'\\\"]*\\.(?:json|token|env))", "(?:profiles/[^/\\s'\\\"]*\\.env|.*\\.(?:json|token|env))"),
    "13. $PWD not expanded to the working directory":
        ('    env["PWD"] = start\n    groups = []', '    groups = []'),
    "13. $PWD not moved by a cd of the command":
        ('                env["PWD"] = base\n', ""),
    "14. git grep is never a name-only search (git grep -n '\\.env' -- docs refused)":
        ('    if cmd == "git grep":\n        return only_pattern_names(pat, cmd, args, part)\n', ""),
    "14. git grep's pathspecs after -- read as the pattern (-- .env passes)":
        ('            others.extend(args[i + 1:])\n            break\n', "            patterns.extend(args[i + 1:])\n            break\n"),
    "15. config/secrets* not a credential store in Bash (secrets.yaml)":
        ('FORGE_CREDENTIALS, HINDSIGHT_STORE,\n    FORGE_CONFIG_SECRETS,\n]', 'FORGE_CREDENTIALS, HINDSIGHT_STORE,\n]'),
    "15. config/secrets* not a protected file":
        ('    HINDSIGHT_STORE, FORGE_CONFIG_SECRETS_PATH,\n]', '    HINDSIGHT_STORE,\n]'),
    "16. the cd-resolved text is not checked":
        ("    texts = [plow, resolved]\n", "    texts = [plow]\n"),
    "16. a cd of the command is not followed":
        ('                bases = bases + [where] if i and seps[i - 1] == "||" else [where]\n', "                pass\n"),
    "16. a cd after || replaces the places the command may be in":
        ('bases = bases + [where] if i and seps[i - 1] == "||" else [where]', "bases = [where]"),
    "16. a relative word is not resolved against a cd to something unreadable":
        ("            if stage_unsure and not os.path.isabs(e) and STORE_SHAPED_NAME.search(e.lower()):", "            if False:"),
    "16. an absolute cd leaves the guard unsure":
        ("                unsure = unsure and not os.path.isabs(d)\n", "                unsure = unsure\n"),
    "16. a glob or substitution in a cd's path is readable":
        ('UNREADABLE_DIR = re.compile(r"[$`*?\\[{(]")', 'UNREADABLE_DIR = re.compile(r"(?!)")'),
    "16. the event's cwd is not where the command starts":
        ("    bases, unsure, env, out = [CWD[0]], False,", "    bases, unsure, env, out = [os.sep], False,"),
    "16. a subshell's opening parenthesis hides its cd":
        ("        words = split_words(marked)\n", "        words = split_words(seg)\n"),
    "16. a word that is an option is resolved as a path":
        # Rewritten in forge: the character class lost `*?[`, which a glob branch reads (round 9).
        ('            if w.startswith("-") or re.search(r"[\\s{},;<>()|&`]", w):\n                continue\n', ""),
    "16. git's subcommand is resolved as a path (git log in credentials/ refused)":
        ('                subcommand = cmdname == "git"\n', '                subcommand = False\n'),
    "16. a segment of only a closing parenthesis crashes cd_resolved":
        ("        if not words:\n            out.append(seg)\n            continue\n        env[\"PWD\"]", "        env[\"PWD\"]"),
    # The per-project config file, one or more per key and per refusal.
    "config: secret_paths left out of the Bash check":
        ("    for pat in SECRET_FILES + secrets:", "    for pat in SECRET_FILES:"),
    "config: secret_paths left out of the protected-file check":
        ("            for pat in PROTECTED_FILES + secrets:", "            for pat in PROTECTED_FILES:"),
    "config: secret_paths matched case-sensitively":
        ('        secrets.append("(?i)" + pat)', "        secrets.append(pat)"),
    "config: harness_paths ignored":
        ("    for b in PROJECT_HARNESS:\n        if real == b or real.startswith(b + \"/\"):\n            return True\n",
         "    for b in PROJECT_HARNESS:\n"),
    "config: the directories that hold a harness_path do not count":
        ('        if level >= WRITE and real.startswith(PROJECT + "/") and b.startswith(real + "/"):', "        if False:"),
    "config: a harness_path's parent counts up to the filesystem root (git restore . refused)":
        ('        if level >= WRITE and real.startswith(PROJECT + "/") and b.startswith(real + "/"):',
         '        if level >= WRITE and b.startswith(real.rstrip("/") + "/"):'),
    "config: a glob does not expand to a harness_path's name":
        ("    known = HARNESS_NAMES + tuple(os.path.basename(b) for b in PROJECT_HARNESS)", "    known = HARNESS_NAMES"),
    "config: a file that does not parse runs the core alone":
        ('        raise ValueError("%s does not parse (%s)" % (path, e))', "        return [], []"),
    "config: unknown keys accepted":
        ("    if unknown:\n        raise ValueError(", "    if False:\n        raise ValueError("),
    "config: an entry without its why accepted":
        ("set(e) != set(ENTRY_KEYS[key])", "not set(e) >= {field}"),
    "config: an invalid regex accepted":
        ('            raise ValueError("%s: secret_paths pattern %r is not a regex (%s)" % (path, pat, e))', "            continue"),
    "config: the project name not checked (../ reaches out of config/guard/)":
        ('    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$", name):', "    if False:"),
    "config: other arguments ignored":
        ('    if len(argv) != 2 or argv[0] != "--project":', "    if False:"),
    "config: a refusal of the config lets the call through":
        # Rewritten in forge: the message says what to do instead.
        ('        deny("guard config: %s. Every call is refused until it is fixed; instead of retrying, "\n'
         '             "fix that file in forge or ask the user." % e)', "        return"),
    # The consent window (1.1 U1a): the four named mutants first, then one per rule of the validator.
    "consent: clave desconocida aceptada":
        ('    unknown = sorted(set(obj) - set(allowed))\n    if unknown:', '    unknown = sorted(set(obj) - set(allowed))\n    if False:'),
    "consent: config/gateway.json is not harness":
        ('                   os.path.join(FORGE, "config", "gateway.json"), os.path.join(FORGE, "scripts", "consent"),\n', '                   os.path.join(FORGE, "scripts", "consent"),\n'),
    "consent: scripts/consent is not harness":
        ('                   os.path.join(FORGE, "config", "gateway.json"), os.path.join(FORGE, "scripts", "consent"),\n', '                   os.path.join(FORGE, "config", "gateway.json"),\n'),
    "consent: adapter fuera de scripts/consent aceptado":
        ('    if not real.startswith(folder + "/"):', "    if False:"),
    "consent: the adapter's links and .. are not resolved":
        ('    real = os.path.realpath(os.path.join(root, "scripts", "consent", "omarchy") if value == "omarchy"',
         '    real = os.path.abspath(os.path.join(root, "scripts", "consent", "omarchy") if value == "omarchy"'),
    "consent: the adapter folder matched by prefix (scripts/consent-evil passes)":
        ('    if not real.startswith(folder + "/"):', "    if not real.startswith(folder):"),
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
        ('    if os.environ.get("FORGE_CONSENT") == "unattended":', "    if False:"),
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
    "consent: the adapter is left running after the cap":
        ("            os.killpg(proc.pid, signal.SIGKILL)", "            proc.kill()"),
    # Round 9: a directory that holds a store (FORGE_BLOCK and FORGE_ALLOW 17).
    "directory operands: no command reads the directory it is given":
        ("if not hit and cmdname in DIR_READERS and k > name_at:", "if False:"),
    "directory operands: every command reads the directory (over-block)":
        ("if not hit and cmdname in DIR_READERS and k > name_at:", "if not hit and cmdname and k > name_at:"),
    "directory operands: ~/.hindsight/profiles is not a store directory":
        ('    if low == home + "/.hindsight/profiles":', "    if False:"),
    "directory operands: ~/.hindsight is not a store directory":
        ('    if low == home + "/.hindsight":', "    if False:"),
    "directory operands: forge's config/ is not a store directory":
        ('    if low.endswith("/" + _FORGE_BASE + "/config"):', "    if False:"),
    "directory operands: the repository root is a store directory (over-block)":
        ('    if low.endswith("/" + _FORGE_BASE + "/config"):',
         '    if low.endswith("/" + _FORGE_BASE + "/config") or low == PROJECT.lower():'),
    # Round 9: Read refuses a store's renamed copy (FORGE_FILE_CASES 13), which the `$` anchors let through.
    "Read: .npmrc anchored again":
        (r'r"/\.npmrc\b"', r'r"/\.npmrc$"'),
    "Read: ovcli.conf anchored again":
        (r'r"ovcli\.conf", r"/claude-code\.json"', r'r"ovcli\.conf$", r"/claude-code\.json"'),
    "Read: gate.token anchored again":
        (r'r"gate\.token", r"secrets\.(?:json|env)",', r'r"gate\.token$", r"secrets\.(?:json|env)",'),
    "Read: secrets.json and secrets.env anchored again":
        (r'r"secrets\.(?:json|env)",', r'r"secrets\.(?:json|env)$",'),
    "Read: control.token anchored again":
        (r'r"/coding-agent\.json", r"/control\.token",', r'r"/coding-agent\.json", r"/control\.token$",'),
    "Read: .envrc anchored again":
        (r'r"\.envrc\b", r"credentials\.json",', r'r"\.envrc$", r"credentials\.json",'),
    "Read: .pem anchored again":
        (r'r"\.pem\b", r"\.key\b"', r'r"\.pem$", r"\.key\b"'),
    "Read: .key anchored again":
        (r'r"\.pem\b", r"\.key\b"', r'r"\.pem\b", r"\.key$"'),
    "Read: .secrets anchored again":
        (r'r"/\.secrets\b"', r'r"/\.secrets$"'),
    "Read: gh hosts.yml anchored again":
        (r'r"/\.config/gh/hosts\.yml\b"', r'r"/\.config/gh/hosts\.yml$"'),
    "Read: vercel cli auth.json anchored again":
        (r'r"com\.vercel\.cli/auth\.json\b"', r'r"com\.vercel\.cli/auth\.json$"'),
    "Read: .git-credentials anchored again":
        (r'r"/\.git-credentials\b"', r'r"/\.git-credentials$"'),
    "Read: supabase access-token anchored again":
        (r'r"/\.supabase/access-token\b"', r'r"/\.supabase/access-token$"'),
    "Read: vercel auth.json anchored again":
        (r'r"/\.vercel/auth\.json\b"', r'r"/\.vercel/auth\.json$"'),
    "Read: aws credentials anchored again":
        (r'r"/\.aws/credentials\b", r"/\.kube', r'r"/\.aws/credentials$", r"/\.kube'),
    "Read: aws config anchored again":
        (r'r"/\.aws/config\b", r"/id_ecdsa"', r'r"/\.aws/config$", r"/id_ecdsa"'),
    "Read: kube config anchored again":
        (r'r"/\.kube/config\b"', r'r"/\.kube/config$"'),
    "Read: docker config anchored again":
        (r'r"/\.docker/config\.json\b",', r'r"/\.docker/config\.json$",'),
    "Read: a test login's copy anchored again":
        (r'r"credentials[^/]*\.local\b", r"/\.dev-credentials[^/]*$",', r'r"credentials[^/]*\.local$", r"/\.dev-credentials[^/]*$",'),
    # Round 9: `.env_prod` and `.env2` are env files (FORGE_BLOCK and FORGE_ALLOW 19, FORGE_FILE_CASES 14).
    "Bash: .env_prod and .env2 pass again":
        (r'''    r"(?:^|[\s/'\"=])\.env(?=[_\d])(?!(?:[\w-]*[._])?" + ENV_TEMPLATE + r"(?![\w.-]))",''', ""),
    "Bash: .env_example is no template (over-block)":
        (r'''\.env(?=[_\d])(?!(?:[\w-]*[._])?" + ENV_TEMPLATE + r"(?![\w.-]))",''', r'''\.env(?=[_\d])",'''),
    "Bash: `cfg.env_file` in code is an env file (over-block)":
        (r'''r"(?:^|[\s/'\"=])\.env(?=[_\d])''', r'''r"\.env(?=[_\d])'''),
    "Read: .env_prod and .env2 pass again":
        (r'''    r"(?:^|/)\.env(?:[_-](?!(?:[^/]*[._-])?" + ENV_TEMPLATE + r"$)|\d)",''', ""),
    "Read: .env_example is no template (over-block)":
        (r'''(?:^|/)\.env(?:[_-](?!(?:[^/]*[._-])?" + ENV_TEMPLATE + r"$)|\d)''', r'''(?:^|/)\.env(?:[_-]|\d)'''),
    "Read: .env2 passes again":
        (r'''ENV_TEMPLATE + r"$)|\d)",''', r'''ENV_TEMPLATE + r"$))",'''),
    "Read: .env-prod passes again":
        (r'''(?:^|/)\.env(?:[_-](?!''', r'''(?:^|/)\.env(?:[_](?!'''),
    "Read: `src/cfg.env_file.ts` is an env file (over-block)":
        (r'''r"(?:^|/)\.env(?:[_-](?!''', r'''r"\.env(?:[_-](?!'''),
    # Round 9: the glob candidates are lazy and share one budget (FAST_CASES; they run in real
    # subprocesses with a 10 s limit even here, so a mutant that hangs fails fast instead of stalling).
    "glob candidates: no budget (a bare-star glob of six parts hangs)":
        ("for c in counted(glob_candidates(p)))", "for c in glob_candidates(p))"),
    "glob candidates: the same target is asked once per cut (the budget runs out at three stars)":
        ("        if key not in GLOB_SEEN:\n", "        if True:\n"),
    "glob candidates: past the budget the write goes through (fail open)":
        ("    except OverBudget:\n        OVER_BUDGET[0] = True\n        return True\n",
         "    except OverBudget:\n        OVER_BUDGET[0] = True\n        return False\n"),
    "glob candidates: the budget never runs out":
        ("        if BUDGET[0] < 0:\n            raise OverBudget", "        if False:\n            raise OverBudget"),
    "glob candidates: the budget is not renewed for the next call":
        ("    BUDGET[0], OVER_BUDGET[0] = CANDIDATE_BUDGET, False\n", "    pass\n"),
    "glob candidates: a refusal past the budget says it wrote a harness path":
        ("        if OVER_BUDGET[0]:\n", "        if False:\n"),
    # Round 9: brace expansion in a write target (FORGE_BLOCK and FORGE_ALLOW 21, FAST_CASES).
    "braces: a redirect target is not expanded":
        ('for t in brace_words(m.group(1) + (', 'for t in [m.group(1) + ('),
    "braces: the words of a command are not expanded":
        ("for w in brace_words(word)]", "for w in [word]]"),
    "braces: a brace without a comma is a group (over-block)":
        ("            if commas and (best is None or start < best[0]):", "            if best is None or start < best[0]:"),
    "braces: only the first alternative of a group is read":
        ("    for part in parts:\n        yield from brace_expansions", "    for part in parts[:1]:\n        yield from brace_expansions"),
    "braces: an empty alternative is dropped":
        ("    for part in parts:\n        yield from brace_expansions(word[:start] + part",
         "    for part in [p for p in parts if p]:\n        yield from brace_expansions(word[:start] + part"),
    "braces: nested groups are not expanded":
        ("        yield from brace_expansions(word[:start] + part + word[end + 1:])",
         "        yield word[:start] + part + word[end + 1:]"),
    "braces: the alternatives are not counted against the budget":
        ("    return list(counted(brace_expansions(word)))", "    return list(brace_expansions(word))"),
    "braces: a word with a space or a quote is a name too (over-block)":
        ('''    if "{" not in word or "," not in word or re.search(r"[\\s'\\"]", word):''',
         '''    if "{" not in word or "," not in word:'''),
    "braces: a word too long to expand is let through":
        ("    if len(word) > 2000:", "    if False:"),
    # Round 9: a cd inside a group (FORGE_BLOCK and FORGE_ALLOW 20).
    "groups: a subshell's cd is not followed (the group is not opened)":
        ('        if s.startswith("("):\n            opens.append("(")', '        if False:\n            opens.append("(")'),
    "groups: a brace group's cd is not followed (the group is not opened)":
        ('        elif s.startswith("{") and s[1:2].isspace():', "        elif False:"),
    "groups: the group's closing parenthesis stays on its last word":
        ("        if s.endswith(\")\"):\n            s = s[:-1]", "        if False:\n            s = s[:-1]"),
    "groups: a subshell's cd outlives it":
        ('                if kind == "(" and closer == ")":', "                if False:"),
    "groups: a brace group's cd ends with it (over-block)":
        ('                if kind == "(" and closer == ")":', "                if True:"),
    "groups: a group's cd is not undone because the group is not recorded":
        ("        groups += [(kind, base, dict(env)) for kind in opens]\n", ""),
    "groups: a hooksPath set inside a group is not seen":
        ("for w in ungroup(words)]", "for w in words]"),
    "groups: a hooksPath's `)` stays on its value":
        ("    if opened and words:\n        last = words[-1]", "    if False:\n        last = words[-1]"),
    # Round 9: a glob over a store name (FORGE_BLOCK and FORGE_ALLOW 18).
    "store globs: a glob is not matched against the store names":
        ('            if e is not None and GLOB.search(e) and not re.search(r"[$`]", e):', "            if False:"),
    "store globs: any glob that fnmatches a bare store name counts (over-block)":
        ("        if not dirs and pin < GLOB_PIN:", "        if False:"),
    "store globs: a glob must pin more than the names have (under-block)":
        ("GLOB_PIN = 3", "GLOB_PIN = 99"),
    "store globs: forge's names are matched in every project (over-block)":
        ("        dirs = [_FORGE_BASE if d == _FORGE_DIR else d for d in names[:-1]]",
         "        dirs = [d for d in names[:-1] if d != _FORGE_DIR]"),
    "store globs: forge's names never match":
        ("        dirs = [_FORGE_BASE if d == _FORGE_DIR else d for d in names[:-1]]",
         "        dirs = [d for d in names[:-1]]"),
    "store globs: a store's backup is not a store":
        ('or fnmatch.fnmatchcase(name + ".bak", last)', ""),
    "store globs: `*` as a file name is the string, not any name":
        ('        if name != "*" and not (fnmatch', '        if not (fnmatch'),
    "store globs: a glob after a cd is not resolved against the directory it moved to":
        ("store_glob(os.path.normpath(os.path.join(b, e))) for b in here)", "store_glob(os.path.normpath(os.path.join(PROJECT, e))) for b in here)"),
    # Round 9b.
    "nested shells: the body is not walked as a command of its own (cd, variables)":
        ("            if _nested_write(part, base, env):\n                return True\n", ""),
    "nested shells: the body starts from the repository, not from the directory the command is in":
        ("        where = _run_dir(base, chdir, env)\n        for a in bodies:\n", "        where = PROJECT\n        for a in bodies:\n"),
    "wrappers: a leading NAME=value is not handed to a nested shell":
        ('            assigns.append(tuple(w.split("=", 1)))\n', "            pass\n"),
    "wrappers: what env sets is not handed to a nested shell":
        ('            elif name == "env" and ASSIGNMENT.match(a):\n                assigns.append(tuple(a.split("=", 1)))\n',
         '            elif name == "env" and ASSIGNMENT.match(a):\n                pass\n'),
    "wrappers: nice, timeout and stdbuf are commands, not wrappers":
        ('"nice": "n", "timeout": "sk", "exec": "a", "stdbuf": "ioe",', '"exec": "a",'),
    "wrappers: xargs is a command, not a wrapper":
        ('    "xargs": "InPdLaEs", ', "    "),
    "wrappers: timeout's duration is read as the command":
        ('        i += 1 if name == "timeout" and i < len(words) else 0', "        i += 0"),
    "wrappers: an option's value is read as the command (env -u NAME)":
        ('"sudo": "ughpCDRTU", "env": "uCSc",', '"sudo": "ughpCDRTU", "env": "CSc",'),
    "wrappers: env -C and sudo -D do not move the command":
        ('                        if (name, c) in (("env", "C"), ("sudo", "D")):\n                            chdir = os.path.join(chdir, value) if chdir else value',
         '                        if (name, c) in (("env", "C"), ("sudo", "D")):\n                            pass'),
    "wrappers: env --chdir does not move the command":
        ('                if a.split("=", 1)[0] == "--chdir":\n                    chdir = os.path.join(chdir, value) if chdir else value','                if a.split("=", 1)[0] == "--chdir":\n                    pass'),
    "wrappers: env -S is not split into a command":
        ('                            spliced = split_words(value) or []\n                        break', '                            spliced = []\n                        break'),
    "braces in a read: the expanded text is not checked":
        ("    if braced != scmd:\n", "    if False:\n"),
    "braces in a read: the expanded text is not resolved against a cd":
        ("cd_resolved(braced, SECRET_FILES + secrets).lower()]", "braced.lower()]"),
    "braces in a read: running out of the budget crashes (exit 1 is not a block)":
        ("    except OverBudget:\n        deny(\"this command names more brace", "    except ZeroDivisionError:\n        deny(\"this command names more brace"),
    "braces in a read: the budget is what the write check left":
        ("    BUDGET[0] = CANDIDATE_BUDGET\n    try:\n        braced", "    try:\n        braced"),
    "braces in a read: `${...}` is expanded":
        ('        elif word.startswith("${", i):', "        elif False:"),
    "braces in a read: a quote does not keep a brace from expanding":
        ("        elif c in \"'\\\"\":\n            j = i + 1\n            while j < n and word[j] != c:", "        elif False:\n            j = i + 1\n            while j < n and word[j] != c:"),
    "braces in a read: a backslash does not keep a brace from expanding":
        ('        if c == "\\\\":\n            out.append(_mask(word[i:i + 2]))', '        if False:\n            out.append(_mask(word[i:i + 2]))'),
    "braces in a read: ; & | do not end a word":
        ('WORD_END = " \\t\\r\\n;&|()<>"', 'WORD_END = " \\t\\r\\n()<>"'),
    "ancestors: a directory above a store is not walked":
        ("                if not hit and recursive_reader(cmdname, stage):", "                if False:"),
    "ancestors: any reader of a directory above a store, recursive or not (grep foo ~)":
        ("                if not hit and recursive_reader(cmdname, stage):", "                if not hit and True:"),
    "ancestors: the repository root and `.` there are refused":
        ("a not in (PROJECT, start_cwd) and (f := store_below(a))", "(f := store_below(a))"),
    "ancestors: cp -r is not a recursive reader":
        ('set("rRa") & set(short)) or any(w in ("--recursive", "--archive") for w in words)\n    if cmdname == "rsync"', 'set("") & set(short)) or any(w in ("--recursive", "--archive") for w in words)\n    if cmdname == "rsync"'),
    "ancestors: rsync -a is not a recursive reader":
        ('bool(set("ra") & set(short))', 'bool(set("") & set(short))'),
    "name listings: rg --files reads the files":
        ('"--quiet", "--files")', '"--quiet")'),
    "name listings: tree reads the files":
        ('"file", "rm", "tree"}', '"file", "rm"}'),
    "read cd: a subshell's cd outlives it":
        ('                if kind == "(" and closer == ")":\n                    bases, unsure, env = saved[0]', '                if False:\n                    bases, unsure, env = saved[0]'),
    "read cd: a brace group's cd ends with it":
        ('                if kind == "(" and closer == ")":\n                    bases, unsure, env = saved[0]', '                if closer in ")}":\n                    bases, unsure, env = saved[0]'),
    "read cd: the groups a segment opens are not remembered":
        ("        groups += [(kind, (bases, unsure, dict(env))) for kind in opens]\n", ""),
    "glob prune: every glob is expanded, whatever its literal prefix":
        ("            GLOB_SEEN[key] = glob_reaches_harness(p) and any(", "            GLOB_SEEN[key] = True and any("),
    "glob prune: a part that climbs out with .. does not count":
        ('    if ".." in parts[k:]:\n        return True\n', ""),
    "glob prune: a directory above the harness is pruned":
        ("or r.startswith(low + \"/\") for r in roots)", "for r in roots)"),
    "glob prune: a directory inside the harness is pruned":
        ("return any(low == r or low.startswith(r + \"/\") or r.startswith", "return any(low == r or r.startswith"),
    "glob prune: husky is not a root":
        ('\n             + [os.path.join(PROJECT, ".husky")]]', "]"),
    "glob prune: the literal prefix of an absolute path is the working directory":
        ('"/" if p.startswith("/") else ""', '""'),
    "substitution targets: a command substitution under a harness directory is a write elsewhere":
        (" or substitution_in_harness(t2 or t):", ":"),
    "substitution targets: a redirect target cut at the `(` of a substitution is the whole target":
        ('("(" if m.group(1).endswith("$") and seg[m.end():m.end() + 1] == "(" else "")', '""'),
    "substitution targets: the blanks inside a substitution split the word":
        ("split_words(fuse_substitutions(seg))", "split_words(seg)"),
    "substitution targets: a substitution at the start is judged by no directory":
        ('before[:before.rfind("/") + 1] or "."', 'before[:before.rfind("/") + 1] or ""'),
    "git config: a word after the key that starts with - is an option":
        ("            if after or \"xargs\" in wrappers:", "            if any(not w.startswith(\"-\") for w in after) or \"xargs\" in wrappers:"),
    "git config: a read mode after the key makes the call a read":
        ("            if any(w in GIT_CONFIG_READ for w in before):", "            if any(w in GIT_CONFIG_READ for w in rest):"),
    "git config: xargs does not hand the key a value":
        ('            if after or "xargs" in wrappers:', "            if after:"),
    "git config: only a command named git exactly is git":
        ('if not words or os.path.basename(words[0]) != "git" or "config" not in words:', 'if not words or words[0] != "git" or "config" not in words:'),
    "git commit -n: only a command named git exactly is git":
        ('    if len(words) < 2 or os.path.basename(words[0]) != "git":', '    if len(words) < 2 or words[0] != "git":'),
    "pipe into a shell: core.hooksPath in its input is not looked for":
        ('        if any("hookspath" in before.lower().translate(_UNQUOTE) for before in piped_shell_inputs(seg)):', "        if False:"),
    "pipe into a shell: a harness path in its input is not looked for":
        ("        if any(names_harness(before) for seg in cut for before in piped_shell_inputs(seg)):", "        if False:"),
    "pipe into a shell: sh script.sh reads its input too":
        ('    return (name in STDIN_SHELLS and "-s" in words[1:]) or all(a == "-" or a.startswith("-") for a in words[1:])', "    return True"),
    "pipe into a shell: only a bare sh reads its input (bash -s, sh -e do not)":
        ('    return (name in STDIN_SHELLS and "-s" in words[1:]) or all(a == "-" or a.startswith("-") for a in words[1:])', "    return not words[1:]"),
    "pipe into an interpreter: none is one (printf 'tee .claude/settings.json' | python3 passes)":
        ("    if name not in STDIN_SHELLS and not STDIN_INTERPRETERS.match(name):", "    if name not in STDIN_SHELLS and True:"),
    "pipe into an interpreter: an operand is no program (python3 -m json.tool refused)":
        ('    return (name in STDIN_SHELLS and "-s" in words[1:]) or all(a == "-" or a.startswith("-") for a in words[1:])',
         '    return (name in STDIN_SHELLS and "-s" in words[1:]) or True'),
    "pipe into an interpreter: -s is a shell's switch only (python3 -s script.py refused)":
        ('    return (name in STDIN_SHELLS and "-s" in words[1:]) or all(', '    return ("-s" in words[1:]) or all('),
    "pipe into an interpreter: python with a version (python3.12) is not one":
        ("^(?:python[\\d.]*|perl", "^(?:python3?|perl"),
    "pipe into an interpreter: perl is not one": ("python[\\d.]*|perl|ruby|node|php|lua", "python[\\d.]*|ruby|node|php|lua"),
    "pipe into an interpreter: ruby is not one": ("python[\\d.]*|perl|ruby|node|php|lua", "python[\\d.]*|perl|node|php|lua"),
    "pipe into an interpreter: node is not one": ("python[\\d.]*|perl|ruby|node|php|lua", "python[\\d.]*|perl|ruby|php|lua"),
    "pipe into an interpreter: php is not one": ("python[\\d.]*|perl|ruby|node|php|lua", "python[\\d.]*|perl|ruby|node|lua"),
    "pipe into an interpreter: lua is not one": ("|lua|luajit|", "|luajit|"),
    "pipe into an interpreter: luajit is not one": ("|lua|luajit|", "|lua|"),
    "pipe into an interpreter: tclsh is not one": ("|luajit|tclsh)$", "|luajit)$"),
    "pipe into an awk: awk is not looked at": ('AWKS = ("awk", "gawk", "mawk", "nawk")', 'AWKS = ()'),
    "pipe into an awk: gawk is not one": ('AWKS = ("awk", "gawk", "mawk", "nawk")', 'AWKS = ("awk", "mawk", "nawk")'),
    "pipe into an awk: mawk is not one": ('AWKS = ("awk", "gawk", "mawk", "nawk")', 'AWKS = ("awk", "gawk", "nawk")'),
    "pipe into an awk: nawk is not one": ('AWKS = ("awk", "gawk", "mawk", "nawk")', 'AWKS = ("awk", "gawk", "mawk")'),
    "pipe into an awk: -f - is not a program from stdin": ('in (["-"], ["/dev/stdin"])', 'in (["/dev/stdin"],)'),
    "pipe into an awk: -f /dev/stdin is not a program from stdin": ('in (["-"], ["/dev/stdin"])', 'in (["-"],)'),
    "pipe into an awk: any word before a dash is -f (awk '{print}' - refused)":
        ('any(a == "-f" and args[i + 1:i + 2]', 'any(args[i + 1:i + 2]'),
    "pipe into an awk: system() in the program is not a shell":
        ('AWK_SYSTEM = re.compile(r"\\bsystem\\s*\\(")', 'AWK_SYSTEM = re.compile(r"\\bsystem_\\s*\\(")'),
    "base64 decode: lua, tclsh and an awk that runs its input are not interpreters":
        ('                    and not any(piped_shell_inputs(seg) for seg in segments(low))):',
         '                            ):'),
    "name-only readers: an xargs of a name-only grep is an executor":
        ('rest = [" true " if xargs_names_only(st) else st for st in stages]', "rest = [st for st in stages]"),
    "name-only readers: the long forms are not name-only":
        ("        if a in NAME_ONLY_LONG:\n            return True\n", ""),
    "name-only readers: -C (lowercased -c) with a number is a count":
        ('            if "c" in a and not set(a) & set("lq") and i + 1 < len(args) and args[i + 1].isdigit():\n                continue\n', ""),
    "name-only readers: --json prints lines even with -l":
        ('or "--json" in args:', ":"),
    "name-only readers: any command with -c, -l or -q is name-only":
        ('    if cmd not in ("grep", "egrep", "fgrep", "rg") or', "    if False or"),
    "name-only readers: a -l after other options is not seen":
        ('        if re.match(r"^-[a-z]*[lcq][a-z]*$", a):', '        if i == 0 and re.match(r"^-[a-z]*[lcq][a-z]*$", a):'),
    # False-positive round (a 30-day audit of the guard's own refusals). Each fix is pinned from both
    # sides: a mutant that removes it fails the allow case it opened, a mutant that widens it fails the
    # block case that keeps it narrow (the FP groups of test_guard_tool_use.py).
    "fp: commit -n reads every stage of a pipe (the -n of tail is commit's)":
        ("split_words(pipeline(seg)[0])", "split_words(seg)"),
    "fp: commit -n reads the last stage of a pipe, not commit's own":
        ("split_words(pipeline(seg)[0])", "split_words(pipeline(seg)[-1])"),
    "fp: a grep pattern is read as a flag (--no-verify in a pattern)":
        ('(?![\\w-])", blank_grep_patterns(low)):', '(?![\\w-])", low):'),
    "fp: a grep that substitutes keeps its pattern blanked":
        ("        if not found or reads_behind(stage):", "        if not found:"),
    "fp: a grep option the guard does not read is skipped (rg --pre runs its value)":
        ('            if "=" not in a:\n                return None\n            others.append(a)',
         '            others.append(a)'),
    "fp: the base64 pipe check reads grep patterns (a|bun in a regex)":
        ("PIPE_TO_SHELL.search(blank_grep_patterns(low))", "PIPE_TO_SHELL.search(low)"),
    "fp: iex matches inside any word (a base64 payload holds it)":
        ("(?<![\\w-])iex(?![\\w-])", "iex"),
    "fp: iex is no pipe into a shell":
        ("|(?<![\\w-])iex(?![\\w-])", ""),
    "fp: the inert check reads grep patterns as pipes (grep -E 'a|bash')":
        ('"|".join(blank_grep_patterns(st) for st in rest)', '"|".join(rest)'),
    "fp: any backslash before .env is the regex's escape":
        (r"(?<!process)(?<!process\\)(?<!meta)(?<!meta\\)\.env(?!(?:", r"(?<!process)(?<!\\)(?<!meta)\.env(?!(?:"),
    "fp: the credential rule reads exclusion operands":
        ("    scmd = blank_exclusions(pcmd)", "    scmd = pcmd"),
    "fp: --exclude-from is an exclusion":
        ('(?<=\\s)(--exclude(?:-dir)?)(=|\\s+)', '(?<=\\s)(--exclude[\\w-]*)(=|\\s+)'),
    "fp: --include is an exclusion":
        ('(?<=\\s)(--exclude(?:-dir)?)(=|\\s+)', '(?<=\\s)(--(?:ex|in)clude(?:-dir)?)(=|\\s+)'),
    "fp: --exclude is one for every command":
        ('        if name in ("grep", "egrep", "fgrep", "rg", "tar", "rsync"):', "        if True:"),
    "fp: a rg glob that selects is an exclusion":
        ("(['\"]?)![^\\s'\"`$();&|<>]*\\3", "(['\"]?)!?[^\\s'\"`$();&|<>]*\\3"),
    "fp: any git pathspec magic is an exclusion":
        ("(?:!|\\^|\\(exclude\\))[^\\s", "(?:!|\\^|\\([a-z]+\\))[^\\s"),
    "fp: a < inside quotes reads a file":
        ("    rest, last = [], 0\n    for a, b in _quoted_spans(seg):\n        rest.append(seg[last:a])\n",
         "    return bool(re.search(r\"\\$\\(|`|<\", seg))\n    rest, last = [], 0\n    for a, b in _quoted_spans(seg):\n        rest.append(seg[last:a])\n"),
    "fp: a substitution inside double quotes reads nothing":
        ("        if seg[a] == '\"':\n", "        if False:\n"),
    # PR-S1 security council fixes (C1, C2, H1, H2, H4).
    "PY heredoc blanked whatever its command word":
        ("        if not _is_python_cmd(text, m):\n            continue\n", ""),
    "inert_command ignores substitutions":
        ("    while SUBSTITUTES.search(clean):\n", "    while False:\n"),
    "file-list flags inert":
        ("    if _reads_file_list(cmd, args):\n        return False\n", ""),
    "git global -c/--config-env not read":
        ('                if any(o.startswith(("core.hookspath", "-ccore.hookspath", "--config-env=core.hookspath")) for o in gopts):\n                    return True\n', ""),
    "PY_HEREDOC gap crosses (":
        ('r"[^;&|<>`(\\n])*?', 'r"[^;&|<>`\\n])*?'),
    "PY_RUNNERS accepts any launched program":
        ('    return bool(PY_COMMAND.match(os.path.basename(words[i]).lower()))', '    return True'),
    "PY_RUNNERS value flag treated as boolean":
        ('        if a in PY_RUNNER_VALUE_OPTS:\n            i += 2\n', '        if a in PY_RUNNER_VALUE_OPTS:\n            i += 1\n'),
    "hookspath top prefilter ignores shell quoting":
        ('if "hookspath" in low.translate(_UNQUOTE) and hookspath_set(cmd):', 'if "hookspath" in low and hookspath_set(cmd):'),
    "hookspath stage prefilter ignores shell quoting":
        ('if "hookspath" not in stage.lower().translate(_UNQUOTE):', 'if "hookspath" not in stage.lower():'),
}
# A mutant no realistic command tells apart from the real guard: bash also reads an
# unterminated heredoc to the end, so nothing after it runs either way. The backslash-
# newline join was on this list too, with the reason "it only makes the guard stricter";
# `cat \<newline>ls <secret>` shows it does not, and a case now kills it (break-it, U65).
MAY_SURVIVE = {"prose heredoc stripped without its closing delimiter (bash agrees, may survive)"}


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
    # Mutants run side by side; each suite stops at its first failing case. Run one
    # after another with the full suite each, this took 377 s on the downstream project's CI runner.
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
