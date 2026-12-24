#!/usr/bin/env python3
"""Phase 10 part 8 (T3): Doctor checks enforcing C2 ("Nothing silently disables AGENTS.md").

Checks:
  1. `agents md` is registered in `cli.CHECKS` and `cli.project_checks`.
  2. Shadow check: walks the project directory AND every ancestor up to the filesystem/drive root,
     WARNing on any `CLAUDE.md`, `CLAUDE.local.md`, or `.claude/CLAUDE.md` (naming the exact file
     and how to fix) and PASSing once removed (control).
  3. User-scope `~/.claude/CLAUDE.md`: a note in the PASS summary (not a WARN) saying it is unproven live whether it shadows
     project AGENTS.md; PASSes once removed.
  4. Stub check: FAILs when `AGENTS.md` is a symlink pointing to `CLAUDE.md` or contains a stub
     include (`@CLAUDE.md`, `@./CLAUDE.md`, `@[...](CLAUDE.md)`); PASSes when replaced with real
     content (and does not false-positive on prose mentioning `` `CLAUDE.md` ``).
  5. Size check: WARNs (DTC-402: not a FAIL; the stub check above stays one) when `AGENTS.md` expanded with its unique local include(s) exceeds
     `AGENTS_MD_MAX_BYTES` (24,000 bytes, agy's truncation cap); counts each unique included file
     once even when both `@AGENTS.local.md` and `@[local](AGENTS.local.md)` appear; handles include
     cycles and missing local files cleanly; PASSes once trimmed to <= 24,000 bytes.
  6. Frozen projects SKIP when named (`only`), skipped in full run; missing directory with live
     projects FAILs (looking at zero is a failure).

  7. 14.5/T3: an AGENTS.md that includes `@.apex/AGENTS.local.md` (where the private part lives once it moves) passes whether the
     included file exists or not, and its size counts the include only when it is there; README.md and AGENTS.md say what the
     engine now is (Quickstart through install.sh and install.ps1 then `plasma plugin add`, profiles and the toolchain run on Windows,
     the memory backends, the write-deny boundary of 14.4-hardening with the sandbox sentence, commits by plain git); and git does not
     ignore CONTRIBUTING.md. Seen failing on the base of 14.5/T3 (the include cases passed there: the reader already returns 0 for a
     missing file, so they are characterization, with the present and oversize cases as the controls): "FAIL: Quickstart does not name
     install.sh", "FAIL: README says profiles and the toolchain stay Linux-only", "FAIL: README's sandbox sentence does not say Claude
     Code's OS sandbox runs on Linux and macOS and not on native Windows", and `git check-ignore --no-index -v CONTRIBUTING.md` prints
     `.gitignore:7:/*`.

Red-first output before implementation (recorded on base 2c951cf):
  FAIL cli.agents_md_row exists -- None
  FAIL `agents md` is registered in cli.CHECKS -- ['skill refs', ..., 'long paths']
  2 checks, 2 failed
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("instruction-doctor-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)

sys.path.insert(0, sandbox.PLASMA)
from plasma import cli, lib, sysutil  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.SETTINGS = os.path.join(TOY, "plasma.json")  # lib.projects() reads the skill_keep table: the toy has an empty one
with open(lib.SETTINGS, "w", encoding="utf-8", newline="\n") as _fh:
    _fh.write("{}\n")

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:600])


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def write_json(p, doc):
    write(p, json.dumps(doc, indent=2) + "\n")


def remove_if(p):
    if os.path.lexists(p):
        os.unlink(p)


def lines(*parts):
    """The lines joined, one newline after each (an `@name.md` line built here is not read as an address by plasma lint)."""
    return "\n".join(parts) + "\n"


def read_bytes(p):
    with open(p, "rb") as fh:
        return fh.read()


def link_dir(target, link):
    """A directory link: a symlink, or on Windows an NTFS junction (no privilege needed, os.path.islink() is False for it)."""
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(os.path.abspath(target), link)
    else:
        os.symlink(target, link)


def as_list(res):
    return res if isinstance(res, list) else [res]


def levels_and_text(res):
    rows = as_list(res)
    return [r.level for r in rows], "\n".join(r.detail for r in rows)


README = os.path.join(sandbox.PLASMA, "README.md")
AGENTS = os.path.join(sandbox.PLASMA, "AGENTS.md")
CONTRIBUTING = os.path.join(sandbox.PLASMA, "CONTRIBUTING.md")


def text_of(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def section_of(text, heading):
    """The text from the line `heading` to the next heading of the same or a higher level ('' when there is none)."""
    level = len(heading.split()[0])
    out, on = [], False
    for line in text.splitlines():
        m = re.match(r"^(#+)\s", line)
        if on and m and len(m.group(1)) <= level:
            break
        if line.strip() == heading:
            on = True
        if on:
            out.append(line)
    return "\n".join(out)


def git_ignored(path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=sandbox.PLASMA, env=env).returncode == 0


# What 14.4-hardening shipped, as a document says it (whitespace flattened): the same four statements in README.md's Security and AGENTS.md.
BOUNDARY = (
    ("says that Edit deny rules cover the built-in file tools only", r"`Edit`.{0,120}built-in file tools.{0,40}only"),
    ("says that K4 in hooks/guard_tool_use.py is the layer for Bash while command_guard is on", r"K4.{0,240}`command_guard`"),
    ("says command_guard is the default for new projects and --no-command-guard opts out", r"default for new projects.{0,80}`--no-command-guard`"),
    ("says that a session of the plasma project writes ~/stack and ~/.plasma with the file tools only",
     r"plasma project.{0,200}`~/stack`.{0,60}`~/\.plasma`.{0,100}file tools only"),
)
SANDBOX = ("says Claude Code's OS sandbox runs on Linux and macOS, not on native Windows", r"OS sandbox.{0,200}Linux and macOS.{0,60}native Windows")


def boundary_problems(text, extra=()):
    flat = " ".join(text.split())
    return [msg for msg, rx in BOUNDARY + tuple(extra) if not re.search(rx, flat)]


def doc_checks():
    readme, agents = text_of(README), text_of(AGENTS)
    check("README.md and AGENTS.md are there to be read", len(readme) > 1000 and len(agents) > 1000, (len(readme), len(agents)))

    quick = section_of(readme, "## Quickstart")
    install = quick.split("### Your first skill")[0]
    check("Quickstart is there to look at", len(install) > 200, len(install))
    pos = [install.find(x) for x in ("install.sh", "install.ps1")]
    check("Quickstart names install.sh and install.ps1, each followed by plasma plugin add",
          min(pos) >= 0 and all(install.find("plasma plugin add", p) > p for p in pos), pos)
    # The installer is a child process: the PATH it sets never reaches the shell it was typed in, so the plasma commands need a new one.
    # Red before: "FAIL Quickstart says to open a new terminal between install.sh and plasma plugin add", the same for install.ps1, and "FAIL the macOS
    # steps put the new terminal right after `sh install.sh`, before the plasma commands -- 2. Run the commands, then open a new terminal.".
    for run in ("\nsh install.sh", "-File install.ps1"):
        start = install.find(run)
        between = install[start:install.find("\nplasma plugin add", start)] if start >= 0 else ""
        check("Quickstart says to open a new terminal between %s and plasma plugin add" % run.split()[-1], "open a new terminal" in between, between)
    mac = " ".join(section_of(readme, "### macOS").split())
    check("the macOS steps put the new terminal right after `sh install.sh`, before the plasma commands",
          re.search(r"`sh install\.sh`, open a new terminal and run the `plasma` commands there", mac), mac[mac.find("2. "):][:160])
    check("Quickstart has no git clone and no bin\\plasma.cmd step", "git clone" not in install and "plasma.cmd" not in install, install[:300])

    linux = re.findall(r"[^.]*Linux-only[^.]*\.", readme)
    check("README says what stays Linux-only (one sentence to look at)", len(linux) == 1, len(linux))
    sentence = " ".join(linux[0].split()) if linux else ""
    check("README no longer says profiles or the toolchain stay Linux-only", not re.search(r"(?i)profiles|toolchain", sentence), sentence)
    check("README names what stays Linux-only: the consent window, skill-bench, shell completion and the prune timer",
          all(w in sentence for w in ("consent window", "skill-bench", "completion", "prune timer")), sentence)
    check("control: the old sentence is refused", re.search(r"(?i)profiles|toolchain",
          "Profiles, the consent window and the toolchain stay Linux-only for now.") is not None)

    memory = [" ".join(m.group(0).split()) for m in re.finditer(r"^- \*\*Memory:\*\*.*(?:\n  .*)*", readme, re.M)]
    check("README's memory line is there", len(memory) == 1, memory)
    check("README's memory line names claude-mem-lite and Hindsight as a project's `memory` backend",
          bool(memory) and all(w in memory[0] for w in ("claude-mem-lite", "Hindsight", "`memory`")) and "removed" not in memory[0], memory)

    security = section_of(readme, "## Security")
    check("README's Security section is there to look at", len(security) > 500, len(security))
    for msg in boundary_problems(security, [SANDBOX]):
        check("README's Security section " + msg, False)
    check("README's sandbox sentence no longer lists macOS among the systems without one", "Windows and macOS the deny rules" not in readme)
    for msg in boundary_problems(agents):
        check("AGENTS.md " + msg, False)
    check("README.md and AGENTS.md link docs/agent-guide.md", "docs/agent-guide.md" in readme and "docs/agent-guide.md" in agents)
    for label, text in (("README.md", readme), ("AGENTS.md", agents)):
        check("%s says a change is committed with plain git, not plasma commit" % label, "plasma commit" not in text and "plain git" in text)

    # Controls: each statement is found when written and named when cut.
    good = " ".join(["`Edit` rules cover the built-in file tools only.", "K4 in `hooks/guard_tool_use.py` covers Bash while `command_guard` is on.",
                     "It is the default for new projects, and `--no-command-guard` opts out.",
                     "A session of the plasma project writes `~/stack` and `~/.plasma` with the file tools only.",
                     "Claude Code's OS sandbox runs on Linux and macOS, not on native Windows."])
    check("control: the whole boundary is found", boundary_problems(good, [SANDBOX]) == [], boundary_problems(good, [SANDBOX]))
    for sentence in good.split(". ")[:4] + [good.split(". ")[-1]]:
        cut = good.replace(sentence, "x")
        check("control: a boundary without %r is named" % sentence[:30], len(boundary_problems(cut, [SANDBOX])) == 1, boundary_problems(cut, [SANDBOX]))

    contrib = text_of(CONTRIBUTING)
    check("CONTRIBUTING.md is there and says how to verify a change", all(w in contrib for w in ("AGENTS.md", "plasma test", "plasma lint")), contrib[:200])
    check("git does not ignore CONTRIBUTING.md", not git_ignored("CONTRIBUTING.md"))
    check("control: git ignores a path the plain .gitignore lists (git_ignored can say yes)", git_ignored("credentials/token.json"))


def main():
    row_fn = getattr(cli, "agents_md_row", None)
    check("cli.agents_md_row exists", callable(row_fn), row_fn)
    check("`agents md` is registered in cli.CHECKS",
          any(name == "agents md" and cmd is row_fn for name, cmd, _ in cli.CHECKS),
          [name for name, _, _ in cli.CHECKS])
    if not callable(row_fn):
        print("%d checks, %d failed" % (n_checks[0], len(failures)))
        sandbox.cleanup(bool(failures))
        sys.exit(1)

    real_projects = lib.PROJECTS
    try:
        pdir = os.path.join(TOY, "cfg-projects")
        os.makedirs(pdir)
        lib.PROJECTS = pdir

        # Build nested tree: TOY/tree/mid/leaf/app
        tree = os.path.join(TOY, "tree")
        mid = os.path.join(tree, "mid")
        leaf = os.path.join(mid, "leaf")
        app = os.path.join(leaf, "app")
        os.makedirs(app)
        write_json(os.path.join(pdir, "app.claude.json"), {"project": "app", "project_path": app})
        write(os.path.join(app, "AGENTS.md"), "\n".join([
            "# app", "", "Mentions `CLAUDE.md` in prose only.", "", "@AGENTS.local.md", "@[local](AGENTS.local.md)", "",
        ]))

        # Registered in project_checks
        pchecks = [n for n, _, _ in cli.project_checks("app", {"project_path": app}, None)]
        check("`agents md` is in cli.project_checks", "agents md" in pchecks, pchecks)

        # Ancestor walk reaches filesystem/drive root
        anc_fn = getattr(cli, "_ancestors", None)
        check("_ancestors helper exists and reaches filesystem/drive root",
              callable(anc_fn) and len(anc_fn(app)) >= 4 and os.path.dirname(anc_fn(app)[-1]) == anc_fn(app)[-1],
              anc_fn(app) if callable(anc_fn) else None)

        # Clean baseline PASS (also tests prose mention of `CLAUDE.md` is not a false positive and missing local include is OK)
        lv, txt = levels_and_text(row_fn())
        check("clean project PASSes (all)", lv == ["PASS"] and "1 project" in txt, (lv, txt))
        lv, txt = levels_and_text(row_fn("app"))
        check("clean project PASSes (scoped)", lv == ["PASS"] and "1 project" in txt, (lv, txt))

        # --- Shadow checks: project dir AND every ancestor
        shadow_targets = [
            ("project CLAUDE.md", os.path.join(app, "CLAUDE.md")),
            ("project CLAUDE.local.md", os.path.join(app, "CLAUDE.local.md")),
            ("project .claude/CLAUDE.md", os.path.join(app, ".claude", "CLAUDE.md")),
            ("parent CLAUDE.md", os.path.join(leaf, "CLAUDE.md")),
            ("grandparent CLAUDE.local.md", os.path.join(mid, "CLAUDE.local.md")),
            ("grandparent .claude/CLAUDE.md", os.path.join(mid, ".claude", "CLAUDE.md")),
            ("great-grandparent CLAUDE.md", os.path.join(tree, "CLAUDE.md")),
        ]
        for label, path in shadow_targets:
            write(path, "# shadow\n")
            lv, txt = levels_and_text(row_fn("app"))
            # Red on the FAIL row: "FAIL shadow WARN, not FAIL, on project CLAUDE.md: levels ['FAIL']"; with the shadow
            # lines moved into warns and the old summary: "FAIL no PASS beside a shadow: levels ['WARN', 'PASS']"
            check("shadow WARN, not FAIL, on %s (names file)" % label,
                  lv.count("WARN") >= 1 and "FAIL" not in lv and lib.short(path) in txt, (lv, txt))
            check("no PASS beside a shadow on %s: the summary is WARN" % label, "PASS" not in lv and lv[-1] == "WARN", (lv, txt))
            remove_if(path)
            lv2, txt2 = levels_and_text(row_fn("app"))
            check("control PASS after removing %s" % label, lv2 == ["PASS"], (lv2, txt2))

        # --- The advice fits the project: the migrate command only where it renames the file, never "remove" the only instructions.
        # Red before, on each case below: "says ... run `plasma sync --migrate --apply app` or remove/rename <the file>".
        ag, real_ag = os.path.join(app, "AGENTS.md"), text_of(os.path.join(app, "AGENTS.md"))
        migrate = "`plasma sync --migrate --apply app`"
        for label, rel, target, there, tracked, want, never in (
            ("plasma writes, no AGENTS.md", "CLAUDE.md", "AGENTS.md", False, True, migrate, "remove"),
            ("plasma writes, both files", "CLAUDE.md", "AGENTS.md", True, True, "remove", migrate),
            ("the repository's own files, no AGENTS.md", "CLAUDE.md", "AGENTS.md", False, False, "rename it to ", "remove"),
            ("the repository's own files, both files", "CLAUDE.md", "AGENTS.md", True, False, "remove", migrate),
            ("the repository's own files, a local file", "CLAUDE.local.md", "AGENTS.local.md", False, False, ".gitignore", migrate),
            (".claude/CLAUDE.md, no AGENTS.md", ".claude/CLAUDE.md", "AGENTS.md", False, True, "rename it to ", migrate),
            ("a folder above, no AGENTS.md there", "../CLAUDE.md", "../AGENTS.md", True, True, "rename it to ", migrate),
        ):
            write_json(os.path.join(pdir, "app.claude.json"), {"project": "app", "project_path": app, "writes_tracked_files": tracked})
            shadow = os.path.normpath(os.path.join(app, rel))
            write(shadow, "# shadow\n")
            if not there:
                remove_if(ag)
            _, txt = levels_and_text(row_fn("app"))
            named = migrate == want or lib.short(os.path.normpath(os.path.join(app, target))) in txt
            check("advice, %s: says %s and never %s" % (label, want, never), want in txt and never not in txt and named, txt)
            remove_if(shadow)
            write(ag, real_ag)

        # A file the project's claude_md_excludes names is not loaded. Red before: "(['WARN', 'WARN'], 'app: ... shadows AGENTS.md ...".
        write(os.path.join(leaf, "CLAUDE.md"), "# not loaded\n")
        write_json(os.path.join(pdir, "app.claude.json"), {"project": "app", "project_path": app, "claude_md_excludes": ["**/leaf/CLAUDE.md"]})
        lv, txt = levels_and_text(row_fn("app"))
        check("an excluded CLAUDE.md is no shadow", lv == ["PASS"], (lv, txt))
        remove_if(os.path.join(leaf, "CLAUDE.md"))
        write_json(os.path.join(pdir, "app.claude.json"), {"project": "app", "project_path": app})

        # --- User-scope ~/.claude/CLAUDE.md -> WARN (unproven live) + control PASS
        user_claude = os.path.join(HOME, ".claude", "CLAUDE.md")
        write(user_claude, "# user global claude\n")
        lv, txt = levels_and_text(row_fn("app"))
        # Issue 474 row: it WARNed twice on Omarchy's default symlink, the second line a clean result labelled WARN (seen failing: ['WARN', 'WARN']).
        check("~/.claude/CLAUDE.md is a note in one PASS row, noting unproven live (no WARN for a claim nobody proved)",
              lv == ["PASS"] and "CLAUDE.md" in txt and "unproven" in txt.lower(),
              (lv, txt))
        remove_if(user_claude)
        lv2, txt2 = levels_and_text(row_fn("app"))
        check("control PASS after removing ~/.claude/CLAUDE.md", lv2 == ["PASS"], (lv2, txt2))

        # A shadow next to a stub AGENTS.md still FAILs (negative control: the shadow demotion must not swallow it).
        write(os.path.join(app, "CLAUDE.md"), "# shadow\n")
        write(os.path.join(app, "AGENTS.md"), "@CLAUDE.md\n")
        lv, txt = levels_and_text(row_fn("app"))
        check("stub AGENTS.md still FAILs beside a shadow", "FAIL" in lv, (lv, txt))
        # The migrate command refuses two real files. Red before: "... stub pointing to CLAUDE.md (@CLAUDE.md) -- replace with a real
        # AGENTS.md (`plasma sync --migrate --apply app`)".
        check("a stub beside its CLAUDE.md: no migrate command", "--migrate" not in txt, txt)
        remove_if(os.path.join(app, "CLAUDE.md"))
        write(os.path.join(app, "AGENTS.md"), "\n".join([
            "# app", "", "Mentions `CLAUDE.md` in prose only.", "", "@AGENTS.local.md", "@[local](AGENTS.local.md)", "",
        ]))

        # --- Stub checks
        ag = os.path.join(app, "AGENTS.md")
        clean_ag = "\n".join(["# app", "", "@AGENTS.local.md", "@[local](AGENTS.local.md)", ""])
        for label, body in (
            ("@CLAUDE.md stub", "@CLAUDE.md\n"),
            ("@./CLAUDE.md stub", "# wrapper\n@./CLAUDE.md\n"),
            ("@[claude](CLAUDE.md) stub", "@[claude](CLAUDE.md)\n"),
        ):
            write(ag, body)
            lv, txt = levels_and_text(row_fn("app"))
            check("stub FAIL on %s" % label, "FAIL" in lv and "AGENTS.md" in txt and "CLAUDE.md" in txt, (lv, txt))
            write(ag, clean_ag)
            lv2, txt2 = levels_and_text(row_fn("app"))
            check("control PASS after replacing %s" % label, lv2 == ["PASS"], (lv2, txt2))

        if sysutil.can_symlink():
            remove_if(ag)
            os.symlink("CLAUDE.md", ag)
            lv, txt = levels_and_text(row_fn("app"))
            check("stub FAIL on AGENTS.md -> CLAUDE.md symlink",
                  "FAIL" in lv and "AGENTS.md" in txt and "symlink" in txt.lower(), (lv, txt))
            remove_if(ag)
            write(ag, clean_ag)
            lv2, txt2 = levels_and_text(row_fn("app"))
            check("control PASS after replacing symlink", lv2 == ["PASS"], (lv2, txt2))

        # --- Size checks (cap = 24,000 bytes)
        cap = getattr(cli, "AGENTS_MD_MAX_BYTES", 24000)

        # DTC-402: oversize is a WARN, not a FAIL. Red before the change (base d3602fc7): "FAIL size WARN when AGENTS.md alone is cap+1
        # bytes -- (['FAIL'], '... expanded size is 24001 bytes (cap 24000 ...')" and the same for the expanded-size case. The
        # summary must not claim "no stub or oversize file" next to a WARN that names one. The stub FAIL stays: a stub that is
        # also over the cap is one FAIL (the stub) and no size line.
        write(ag, "a" * (cap + 1))
        lv, txt = levels_and_text(row_fn("app"))
        check("size WARN when AGENTS.md alone is cap+1 bytes (no FAIL)",
              "WARN" in lv and "FAIL" not in lv and str(cap + 1) in txt and str(cap) in txt, (lv, txt))
        check("the summary beside an oversize WARN does not say there is no oversize file",
              "no stub file" in txt and "oversize file" not in txt, (lv, txt))
        write(ag, "@CLAUDE.md\n" + "a" * (cap + 1))
        lv, txt = levels_and_text(row_fn("app"))
        check("a stub that is also over the cap stays a FAIL, with no size line",
              lv == ["FAIL"] and "stub" in txt and "expanded size" not in txt, (lv, txt))

        write(ag, "a" * cap)
        lv, txt = levels_and_text(row_fn("app"))
        check("control PASS when AGENTS.md alone is exactly cap bytes", lv == ["PASS"], (lv, txt))

        # Expanded size with BOTH include syntaxes pointing to AGENTS.local.md (must count AGENTS.local.md ONCE!)
        header = "@AGENTS.local.md\n@[local](AGENTS.local.md)\n"
        ag_body = header + ("x" * (12000 - len(header)))
        write(ag, ag_body)
        loc = os.path.join(app, "AGENTS.local.md")
        write(loc, "y" * 12001)  # 12000 + 12001 = 24001 > 24000 -> FAIL
        lv, txt = levels_and_text(row_fn("app"))
        check("size WARN when expanded AGENTS.md + AGENTS.local.md is cap+1 bytes (no FAIL)",
              "WARN" in lv and "FAIL" not in lv and "24001" in txt, (lv, txt))

        write(loc, "y" * 11500)  # 12000 + 11500 = 23500 <= 24000 (would be 35000 if double-counted!) -> PASS
        lv, txt = levels_and_text(row_fn("app"))
        check("control PASS when expanded size is 23500 bytes (AGENTS.local.md counted once, not twice)",
              lv == ["PASS"], (lv, txt))

        # Include cycle must terminate cleanly and count each file once
        write(loc, "@AGENTS.md\n" + "y" * 100)
        lv, txt = levels_and_text(row_fn("app"))
        check("include cycle terminates and PASSes under cap", lv == ["PASS"], (lv, txt))
        remove_if(loc)
        write(ag, clean_ag)

        # 14.5/T3: the private part of the instructions moves to `.apex/AGENTS.local.md`; the include reads whether it is there or not.
        apex_local = os.path.join(app, ".apex", "AGENTS.local.md")
        write(ag, lines("# app", "@.apex/AGENTS.local.md", "@[local](.apex/AGENTS.local.md)"))
        own = len(read_bytes(ag))
        lv, txt = levels_and_text(row_fn("app"))
        check("an AGENTS.md that includes @.apex/AGENTS.local.md passes with that file missing", lv == ["PASS"] and "1 project" in txt, (lv, txt))
        check("a missing include adds nothing to the size", cli._expanded_agents_bytes(ag, app) == own, (cli._expanded_agents_bytes(ag, app), own))
        write(apex_local, "z" * 500)
        lv, txt = levels_and_text(row_fn("app"))
        check("an AGENTS.md that includes @.apex/AGENTS.local.md passes with that file there", lv == ["PASS"], (lv, txt))
        check("an include that is there is counted once, by both syntaxes", cli._expanded_agents_bytes(ag, app) == own + 500,
              (cli._expanded_agents_bytes(ag, app), own + 500))
        write(apex_local, "z" * cap)  # control: the row does read the include (own + cap > cap)
        lv, txt = levels_and_text(row_fn("app"))
        check("control: an oversize @.apex/AGENTS.local.md WARNs", "WARN" in lv and "FAIL" not in lv and str(own + cap) in txt, (lv, txt))
        remove_if(apex_local)
        write(ag, clean_ag)

        # --- Council round of part 8 (SF3, B3, SF1, SF4); each seen failing on 6f088c5, quoted per check.
        # SF3: an @CLAUDE.md inside a code fence is an example, not a stub. Red: "FAIL fenced @CLAUDE.md is not a stub -- (['FAIL'], ...stub pointing to CLAUDE.md"
        write(ag, lines("# app", "", "```markdown", "@CLAUDE.md", "```", "", "~~~", "@CLAUDE.md", "~~~"))
        lv, txt = levels_and_text(row_fn("app"))
        check("fenced @CLAUDE.md is not a stub", lv == ["PASS"], (lv, txt))
        # Negative control: after the fence closes, the same line is a stub again.
        write(ag, lines("# app", "```", "@CLAUDE.md", "```", "@CLAUDE.md"))
        lv, txt = levels_and_text(row_fn("app"))
        check("an @CLAUDE.md after a closed fence is still a stub", "FAIL" in lv, (lv, txt))
        # Red: "FAIL stub FAIL on @.\CLAUDE.md -- (['PASS'], ...)" (and the same for the other three)
        for label, body in (("@.\\CLAUDE.md", "@.\\CLAUDE.md\n"), ("@.claude/CLAUDE.md", "@.claude/CLAUDE.md\n"),
                            ("@CLAUDE.local.md", "@CLAUDE.local.md\n"), ("@[x](.claude/CLAUDE.md)", "@[x](.claude/CLAUDE.md)\n")):
            write(ag, body)
            lv, txt = levels_and_text(row_fn("app"))
            check("stub FAIL on %s" % label, "FAIL" in lv and "AGENTS.md" in txt, (lv, txt))
        # B3: `@layer:base` (CSS) names an alternate data stream on Windows and crashed the row.
        # Red on win32: "FAIL @layer:base outside a fence does not crash the row -- (['CRASH'], \"crashed: ValueError: '...\layer:base' names an alternate data stream\")"
        for label, body in (("outside a fence", lines("# app", "@layer:base", "@foo:bar", "@file.md:10")),
                            ("inside a fence", "# app\n```css\n@layer:base\n```\n")):
            write(ag, body)
            try:
                lv, txt = levels_and_text(row_fn("app"))
            except ValueError as e:
                lv, txt = ["CRASH"], "crashed: ValueError: %s" % e
            check("@layer:base %s does not crash the row" % label, lv == ["PASS"], (lv, txt))
        # SF1: each file counts once by real path, includes stay inside the project, only a prefix of a file is read.
        write(ag, lines("# app", "@AGENTS.local.md") + "a" * 100)
        size_alone = len(read_bytes(ag))
        if sysutil.can_symlink():
            os.symlink("AGENTS.md", os.path.join(app, "AGENTS.local.md"))
            # Red: "FAIL a symlink alias of AGENTS.md is not counted twice -- (2x, x)"
            check("a symlink alias of AGENTS.md is not counted twice",
                  cli._expanded_agents_bytes(ag, app) == size_alone, (cli._expanded_agents_bytes(ag, app), size_alone))
            remove_if(os.path.join(app, "AGENTS.local.md"))
        else:
            print("NOT RUN, NOT ARMED: a symlink alias of AGENTS.md (no symlink here; Windows needs Developer Mode)")
        write(ag, "# app\n@sub/AGENTS.md\n" + "a" * 100)
        size_alone = len(read_bytes(ag))
        link_dir(app, os.path.join(app, "sub"))  # sub -> app: a directory link cycle
        # Red: "FAIL a directory link cycle does not multiply the size -- (6x, x)"
        check("a directory link cycle does not multiply the size",
              cli._expanded_agents_bytes(ag, app) == size_alone, (cli._expanded_agents_bytes(ag, app), size_alone))
        (os.rmdir if sys.platform == "win32" else os.unlink)(os.path.join(app, "sub"))  # a junction goes with rmdir, a symlink with unlink; the target stays
        check("the cycle link's target is still there", os.path.isfile(ag))
        outside = os.path.join(TOY, "outside-include.md")
        write(outside, "o" * 5000)
        write(ag, "# app\n@../../../../outside-include.md\n@%s\n" % outside.replace("\\", "/"))
        # Red: "FAIL an include outside the project is not followed -- (10000+, own size)"
        check("an include outside the project is not followed",
              cli._expanded_agents_bytes(ag, app) == len(read_bytes(ag)), (cli._expanded_agents_bytes(ag, app), len(read_bytes(ag))))
        # Control: an include inside the project is still counted.
        write(os.path.join(app, "inner.md"), "i" * 77)
        write(ag, lines("# app", "@inner.md"))
        check("an include inside the project is counted", cli._expanded_agents_bytes(ag, app) == len(read_bytes(ag)) + 77,
              cli._expanded_agents_bytes(ag, app))
        # Cap: an include line past the first INCLUDE_READ_CAP bytes of a file is never read.
        write(os.path.join(app, "tiny.md"), "t" * 10)
        write(ag, lines("# app", "a" * (cli.INCLUDE_READ_CAP + 50), "@tiny.md"))
        check("only a bounded prefix of a file is read for includes",
              cli._expanded_agents_bytes(ag, app) == len(read_bytes(ag)), (cli._expanded_agents_bytes(ag, app), len(read_bytes(ag))))
        remove_if(os.path.join(app, "inner.md"))
        remove_if(os.path.join(app, "tiny.md"))
        write(ag, clean_ag)

        # SF4: a user-scope CLAUDE.md WARN plus a project whose directory is missing: the summary row is a WARN, not a PASS.
        # Red: "FAIL summary row is WARN when a directory is missing next to a user CLAUDE.md -- (['WARN', 'PASS'], ...)"
        write_json(os.path.join(pdir, "ghost.claude.json"), {"project": "ghost", "project_path": os.path.join(TOY, "no-ghost")})
        write(user_claude, "# user global claude\n")
        lv, txt = levels_and_text(row_fn())
        check("summary row is WARN when a directory is missing next to a user CLAUDE.md",
              lv == ["WARN"] and "missing directory: ghost" in txt, (lv, txt))
        remove_if(user_claude)
        os.remove(os.path.join(pdir, "ghost.claude.json"))

        # --- Frozen and missing-dir cases
        fz = os.path.join(TOY, "frozen-proj")
        os.makedirs(fz)
        write(os.path.join(fz, "CLAUDE.md"), "# frozen shadow ignored\n")
        write_json(os.path.join(pdir, "fz.claude.json"), {"project": "fz", "project_path": fz, "frozen": True})
        lv, txt = levels_and_text(row_fn("fz"))
        check("frozen project SKIPs when named", lv == ["SKIP"], (lv, txt))
        lv, txt = levels_and_text(row_fn())
        check("frozen project skipped in full run (app still PASSes)", lv == ["PASS"] and "1 project" in txt, (lv, txt))

        # Live project with missing dir only -> FAIL (looking at zero is a failure)
        os.remove(os.path.join(pdir, "app.claude.json"))
        os.remove(os.path.join(pdir, "fz.claude.json"))
        write_json(os.path.join(pdir, "gone.claude.json"), {"project": "gone", "project_path": os.path.join(TOY, "no-such-dir")})
        lv, txt = levels_and_text(row_fn())
        check("live project with missing dir FAILs (checked 0)", lv == ["FAIL"] and "0" in txt, (lv, txt))
    finally:
        lib.PROJECTS = real_projects

    doc_checks()
    print("%d checks, %d failed" % (n_checks[0], len(failures)))
    sandbox.cleanup(bool(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
