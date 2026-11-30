#!/usr/bin/env python3
"""The text of the flow after the discuss where code reads it or the owner set the rule: `skills/premortem/` (the command that closes the
discussion and runs the checks to a hard stop), `skills/execute/` (the command that passes the stop and carries the phase to its close) and
`playbooks/orchestrating.md` and `stage-commands.md`. The commands the texts name exist, the fields they read are fields the code has, the
commit line of `.fwx/` does what it says in a toy repo, a rejection is asked before it is reverted, the stop ends the turn and only a typed
command passes it, nothing launches a `decisions` agent or tells the session to ask without a recommendation.

Plain Python, no network: it reads those folders of the checkout it sits in (`python3 tests/test_session_text.py [ROOT]` reads another
tree) and runs that tree's `bin/fwx --help` for the command list. Commands that only exist on another branch (`walk` on the UI-walk
branch) are SKIPped with their reason printed, never silently; the rest must exist.

09.3 T33 kept the checks that a code path reads (a command, a field, a stage the table allows, the commit line of `.fwx/` that SKILL.md runs) or that guard a rule the
owner set (DTC-34 on worktrees, D9 on recommendations, D11 on the end of fwx's work at the pull request, D17 on recording decisions), and
removed the checks that pinned wording (the steps' sentences, the sub-steps of the review of a part, rule 9, the words of ui-review.md, the critique
skills' "another model", the shared marker `Noticed:`) together with their red logs.

Seen red on copies of the real texts (a copy of plugins/fwx with the pinned words changed; the first FAIL line printed):
  references/ui-review.md, "details.unverified" -> "details.unverfied":  FAIL: references/ui-review.md cites only fields the workflow returns -> not returned: ['unverfied']
  references/ui-review.md, "`support` `approved`" -> "`support` `approvd`":  FAIL: ui-review.md names the support of `not_defect` and `redo`, each a value `fwx decision new` accepts -> ui-review.md {'not_defect': 'approvd', 'redo': 'chosen'}, SUPPORT ('chosen', 'approved', 'unexamined', 'agent-assumption')
  references/ui-review.md, "revert it?" -> "proceed?":  FAIL: ui-review.md asks before the revert -> no 'revert it?' before the first '--revert'
  SKILL.md, "-name '*.tsv'" -> "-name '*.tsvx'" (the line of rule 4 is run in a toy repo):  FAIL: rule 4's commit line adds the documents and the demo pages -> rc 0, tracked ['.fwx/PROJECT.md', ..., '.fwx/milestones/v1/phases/01-a/research/r.md'] (no audit.tsv)
  SKILL.md, "--state merged" -> "--state open" (DTC-34):  FAIL: SKILL.md step 0 clears merged worktrees: merged PR, clean, no force -> missing: ['--state merged']
  SKILL.md, "fwx session --json" -> "fwx session --jsn":  FAIL: SKILL.md step 0 clears worktrees before the retake and the resume -> order is not sweep, retake, resume
  references/factory-return.md, "fwx decision new" -> "the `decisions` agent" (D17):  FAIL: no text launches or names the `decisions` agent, and its file is gone -> references/factory-return.md:9
  SKILL.md, "Recommended:" -> "Suggested:" (D9):  FAIL: every question to the owner carries a `Recommended:` line -> no `Recommended:` in ['SKILL.md rule 6', 'SKILL.md step 4', 'SKILL.md step 8']
09.6 T61 (the session runs `fwx wave run`; the same kind of copy, the first FAIL line printed):
  SKILL.md, the texts at a8f5904 (`fwx:execute` at :23, :46, :52):  FAIL: the session names no fwx:execute -> SKILL.md:23, :46, :52, ui-review.md:10
  references/ui-review.md, "fwx wave run ... --revert" -> "fwx wave new ... --revert":  FAIL: the session runs no `fwx wave new`: `fwx wave run` prepares the part itself -> ui-review.md:10
  references/ui-review.md, "--revert" -> "--revertt":  FAIL: every flag of a `fwx wave run` the texts give is one `wave run` takes -> named [..., '--revertt'], not taken: ['--revertt']
  references/executing.md, "with `run_in_background`" -> "and wait":  FAIL: executing.md runs `fwx wave run` in the background -> run commands [...], run_in_background False
  references/executing.md, "`result.consider`" -> "`result.considr`":  FAIL: executing.md reads the leftovers from fields the run's own files have -> cites ['file', 'considr', ...], the files have [...]
  references/executing.md, a correction's `executing` row -> a first one (`part <N> branch <branch>`):  FAIL: executing.md writes no first `executing` row for a part -> writes ['`part <N> branch <branch>`']
  references/closing.md, "gh pr ready <number>" -> "mark it ready":  FAIL: closing.md marks the gate's draft pull request ready and writes its body -> missing `gh pr ready`, `gh pr edit` or the fallback `gh pr create`
  references/closing.md, the `fwx wave list` sweep -> "remove each run":  FAIL: closing.md sweeps the runs `fwx wave list` shows with `fwx wave remove --run` -> no 'fwx wave list' ... 'fwx wave remove --run' in order
  agents/review-verifier.md, "`verdicts <report path>`" -> "`verdicts <path>`":  FAIL: the verifier replies with the line `wave findings --verdicts` reads -> no `verdicts <report path>` in agents/review-verifier.md, or review.VERDICT_LINE does not read it
  agents/reviewer.md, "names a brief file" -> "is your brief, there is no brief file":  FAIL: no agent says it has no brief file -> still says it in ['reviewer']
01.3 T32 (the orchestrator writes the report from the template; the same copy-and-change, the first FAIL line printed):
  references/closing.md, `--why "PR <url>"` -> `--why "done"`:  FAIL: closing.md writes the pull request body from the same template and the closing stage row with the PR link -> missing ["--why-file -` with `PR <url>` on stdin"] after the text moved to the -file twin
Each kept check also has a control on a toy text (the "control:" checks).
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.realpath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SESSION = os.path.join(ROOT, "skills", "execute")
PREMORTEM = os.path.join(ROOT, "skills", "premortem")
PLAYBOOKS = os.path.join(ROOT, "playbooks")
fails, skips, looked = [], [], [0]

# Commands that only exist on a branch this one does not contain yet; each is SKIPped with its reason.
ELSEWHERE = {
    "walk": "the UI-walk branch (feat/3.5-ui-walk)",
}


def check(name, ok, detail=""):
    looked[0] += 1
    if not ok:
        fails.append("FAIL: %s -> %s" % (name, detail))


def read(rel, base=None):
    with open(os.path.join(base or SESSION, rel), encoding="utf-8") as f:
        return f.read()


def read_or_empty(rel, base):
    """A file the change adds: when it is missing the check on it fails with its name, instead of the whole run stopping."""
    try:
        return read(rel, base)
    except FileNotFoundError:
        return ""


def returned_fields(js):
    """(top, details): the keys at the first level of the object a workflow script returns (its last top-level `return {`), and the keys at the
    first level of its `details` object, found by the braces (comment lines left out, nested objects not counted)."""
    body = "\n".join(ln for ln in js[js.rindex("\nreturn {"):].splitlines() if not ln.strip().startswith("//"))
    keys, depth, i = {0: set(), 1: set()}, 0, 0
    inside = None  # the depth at which the `details` object's keys sit
    while i < len(body):
        c = body[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if inside is not None and depth < inside:
                inside = None
        else:
            m = re.match(r"([a-z][a-z_]*):", body[i:]) if (c.isalpha() and not body[i - 1].isalnum() and body[i - 1] != "_") else None
            if m:
                if depth == 1:
                    keys[0].add(m.group(1))
                    if m.group(1) == "details":
                        inside = 2
                elif inside is not None and depth == inside:
                    keys[1].add(m.group(1))
                i += len(m.group(1))
        i += 1
    return keys[0], keys[1]


def cited_missing(text, returned):
    """The `details.<field>` words of a text that the returned object's `details` has no key for (a top-level field such as `reason` is not
    one: `details.reason` is a field nobody returns)."""
    return [k for k in re.findall(r"details\.([a-z][a-z_]*)", text) if k not in returned[1]]


def supports(text):
    """{answer: the support the text says the decisions agent records for it}, for `not_defect` and `redo`: "`x` with support `y`" or "`x`: `support` `y`"."""
    return {w: m.group(1) for w in ("not_defect", "redo") for m in [re.search(r"`%s`(?::| with) (?:`support`|support) `(\w+)`" % w, text)] if m}


def asks_before_revert(text):
    ask, flag = text.find("revert it?"), text.find("--revert")
    return ask != -1 and (flag == -1 or ask < flag)


def commit_effect(line, stale=False, demo=True, twice=False):
    """Run rule 4's commit line in a toy repo holding the documents of a phase beside what the UI walk leaves, and say what it did:
    (exit code, tracked files under .fwx/, untracked ones, files of the last commit, exit code of a second run or None). `<main_checkout>` is
    the toy, `<message>` is `m`. `stale`: an older session tracked a walk's `demo-state.json` (not a document) and it has changed since;
    `demo` False: the phase has no demo page; `twice`: the line runs a second time with nothing new."""
    with tempfile.TemporaryDirectory(prefix="fwx-rule4-") as toy:
        return _commit_effect(line, toy, stale, demo, twice)


def _commit_effect(line, toy, stale, demo, twice):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_NOSYSTEM="1")
    env = {k: v for k, v in env.items() if k not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE")}
    phase = ".fwx/milestones/v1/phases/01-a"
    old_state = phase + "/ui-walk/0-0/demo-state.json"
    run = lambda cmd: subprocess.run(cmd, shell=True, cwd=toy, env=env, capture_output=True, text=True)
    run("git init -q -b master && echo x > README && git add -A && git commit -q -m toy")
    if stale:
        os.makedirs(os.path.dirname(os.path.join(toy, old_state)))
        with open(os.path.join(toy, old_state), "w") as f:
            f.write("old\n")
        run("git add -A && git commit -q -m older-session")
        with open(os.path.join(toy, old_state), "w") as f:
            f.write("changed\n")
    for rel in (".fwx/project.md", ".fwx/milestones/v1/milestone.md", phase + "/context.md", phase + "/audit.tsv", phase + "/research/r.md", phase + "/demo/page.html",
                phase + "/demo/shot.png", phase + "/ui-walk/1-1/demo-state.json", phase + "/ui-walk/1-1/up.log", phase + "/ui-walk/1-1/shot.png"):
        if not demo and "/demo/page.html" in rel:
            continue
        os.makedirs(os.path.dirname(os.path.join(toy, rel)), exist_ok=True)
        with open(os.path.join(toy, rel), "w") as f:
            f.write("x\n")
    cmd = line.replace("<main_checkout>", toy).replace("<message>", "m")
    r = run(cmd)
    again = run(cmd).returncode if twice else None
    tracked = run("git ls-tree -r --name-only HEAD").stdout.split()
    untracked = run("git status --porcelain -uall").stdout.split("\n")
    last = run("git show --name-only --format= HEAD").stdout.split()
    return r.returncode, [f for f in tracked if f.startswith(".fwx/")], [u[3:] for u in untracked if u.startswith("?? ")], last, again


def rule6_of(text):
    """The Questions rule (it was rule 6 of the session skill; it lives in playbooks/orchestrating.md)."""
    return next((ln for ln in text.splitlines() if "**Questions.**" in ln), "")


def in_order(text, *words):
    """True when every word is in `text` and each comes after the one before it."""
    pos = -1
    for w in words:
        i = text.find(w, pos + 1)
        if i == -1:
            return False
        pos = i
    return True


def fwx_commands(text):
    """Top-level `fwx <name>` words; `fwx:ui-walk` (a workflow) has a colon and is not one."""
    return set(re.findall(r"\bfwx ([a-z][a-z-]*)\b", text))


def mentions(texts, word):
    """{file name: [line numbers]} of the lines of each text that name `word`."""
    return {os.path.basename(n): [i for i, ln in enumerate(t.splitlines(), 1) if word in ln] for n, t in texts.items() if word in t}


def where(found):
    """`SKILL.md:23, :46, ui-review.md:10` for the result of `mentions`."""
    return ", ".join("%s:%s" % (n, ", :".join(map(str, ls))) for n, ls in sorted(found.items()))


def run_flags(text):
    """The flags of each `fwx wave run ...` command a text gives, between backticks: [{flag, ...}] one set per command."""
    return [set(re.findall(r"--[a-z-]+", c)) for c in re.findall(r"`(fwx wave run [^`]*)`", text)]


def result_fields(text):
    """The `result.<field>` words of a text: fields of what a run's own files record (`<n>-findings.json`, `<n>-report.json`)."""
    return re.findall(r"`result\.([a-z_]+)`", text)


def first_executing_rows(text):
    """The `part <N> branch <B>` rows a text has the session write: a part's first `executing` row (step 4 writes the phase's)."""
    return re.findall(r"`part <N> branch[^`]*`", text)


def main():
    texts = {rel: read(rel) for rel in ("SKILL.md", os.path.join("references", "branch.md"), os.path.join("references", "executing.md"), os.path.join("references", "ui-walk.md"),
                                        os.path.join("references", "phase-review.md"), os.path.join("references", "ui-review.md"), os.path.join("references", "part-report.md"),
                                        os.path.join("references", "closing.md"), os.path.join("references", "factory-return.md"))}
    # The flow before the execution: the premortem command, its references, and the two playbooks both commands read. Keys carry the folder.
    flow = {"premortem/SKILL.md": read_or_empty("SKILL.md", PREMORTEM), "premortem/references/stop.md": read_or_empty(os.path.join("references", "stop.md"), PREMORTEM),
            "premortem/references/another-model.md": read_or_empty(os.path.join("references", "another-model.md"), PREMORTEM),
            "playbooks/orchestrating.md": read_or_empty("orchestrating.md", PLAYBOOKS), "playbooks/stage-commands.md": read_or_empty("stage-commands.md", PLAYBOOKS)}
    for rel, t in flow.items():
        check("%s exists and has text" % rel, len(t.split()) > 30, "missing or empty")
    texts.update(flow)
    skill, review, closing = texts["SKILL.md"], texts[os.path.join("references", "ui-review.md")], texts[os.path.join("references", "closing.md")]
    orchestrating, premortem, stop = flow["playbooks/orchestrating.md"], flow["premortem/SKILL.md"], flow["premortem/references/stop.md"]
    rep_ref = texts[os.path.join("references", "part-report.md")]
    # The stages' texts (they were steps 5, 6 and 8 of SKILL.md; the step numbers are gone, each stage is its own reference file).
    s5, s6, s8 = (texts[os.path.join("references", f)] for f in ("executing.md", "ui-walk.md", "phase-review.md"))
    execute_all = "\n".join(t for rel, t in texts.items() if rel == "SKILL.md" or (rel.startswith("references") and not rel.startswith("references/factory")))
    sys.path.insert(0, os.path.join(ROOT, "lib"))
    from fwx import plan, state  # noqa: E402
    from fwx.core import stages  # noqa: E402
    from fwx.commands import wave as wave_cmd  # noqa: E402
    from fwx.execute import report as wave_report, review as wave_review  # noqa: E402

    # Every command the texts name exists, or is skipped with its reason.
    out = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "fwx"), "--help"], capture_output=True, text=True)
    check("fwx --help ran", out.returncode == 0, out.stderr.strip())
    known = {m.group(1) for m in re.finditer(r"^  fwx ([a-z][a-z-]*)\s", out.stdout, re.M)}
    check("fwx --help lists commands", len(known) > 5, "listed %d" % len(known))
    named = set()
    for text in texts.values():
        named |= fwx_commands(text)
    check("the files name some fwx commands", len(named) > 5, "named %d" % len(named))
    for cmd in sorted(named):
        if cmd in known:
            check("fwx %s exists" % cmd, True)
        elif cmd in ELSEWHERE:
            skips.append("SKIP: fwx %s not checked: it lives on %s" % (cmd, ELSEWHERE[cmd]))
        else:
            check("fwx %s exists" % cmd, False, "not in `fwx --help`")

    # Every `references/<file>.md` a command's SKILL.md cites exists, and every file in its references/ is cited (one pair per command folder).
    # execute's SKILL.md names the files of its stages; part-report.md and ui-review.md are cited by phase-review.md, so a file counts as cited when any text of the
    # folder names it (a file nothing names stays caught).
    folder_text = {SESSION: execute_all + "\n" + texts[os.path.join("references", "factory-return.md")], PREMORTEM: premortem}
    for folder, text in ((SESSION, skill), (PREMORTEM, premortem)):
        name = os.path.basename(folder)
        cited = {f for owner, f in re.findall(r"(?:skills/([a-z-]+)/)?references/([a-z-]+\.md)", text) if owner in ("", name)}
        refs = os.path.join(folder, "references")
        present = set(os.listdir(refs)) if os.path.isdir(refs) else set()
        reached = {f for owner, f in re.findall(r"(?:skills/([a-z-]+)/)?references/([a-z-]+\.md)", folder_text[folder]) if owner in ("", name)}
        check("every references/ file %s/SKILL.md cites exists" % name, not (cited - present), "missing %s" % sorted(cited - present))
        check("every file in %s/references/ is cited by a text of its folder" % name, not (present - reached), "uncited %s" % sorted(present - reached))

    # Phase 02 lane 4 review: a path a text cites must be a file, whichever folder it points into (the same-folder check above saw only `references/<f>.md`):
    # `${CLAUDE_PLUGIN_ROOT}/skills/<x>/references/<y>.md`, `skills/<x>/SKILL.md`, `playbooks/<f>.md`, `agents/<f>.md`, `templates/...`. Comment lines (`<!--`) are
    # headers that name other repositories. Seen red on the texts before the fix (stop.md cited a phase-review.md that is no file, principles.md the old session folder):
    #   FAIL: every plugin path a text cites is a file -> premortem/references/stop.md:19 skills/execute/references/phase-review.md; playbooks/principles.md:39 skills/session/references/closing.md
    CITED = re.compile(r"(?<![\w/.-])((?:skills/[a-z-]+/(?:references/)?[A-Za-z0-9_.-]+|playbooks/[A-Za-z0-9_.-]+|agents/[A-Za-z0-9_.-]+|templates/[A-Za-z0-9_./-]+)\.md)")

    def missing_paths(texts_by_name, root):
        return ["%s:%d %s" % (n, i, m.group(1)) for n, t in sorted(texts_by_name.items()) for i, ln in enumerate(t.splitlines(), 1) if not ln.lstrip().startswith("<!--")
                for m in CITED.finditer(ln.replace("${CLAUDE_PLUGIN_ROOT}/", "")) if not os.path.isfile(os.path.join(root, m.group(1)))]
    cite_texts = dict(texts)
    for rel in (os.path.join("skills", "discuss", "SKILL.md"), os.path.join("skills", "discuss", "references", "reentry.md"), os.path.join("skills", "discuss", "references", "playback.md"),
                os.path.join("playbooks", "principles.md")):
        cite_texts[rel] = read(rel, ROOT)
    gone = missing_paths(cite_texts, ROOT)
    check("every plugin path a text cites is a file", len(cite_texts) > 10 and not gone, "; ".join(gone))
    check("control: a cite of a file that is not there is caught, one that is there is not",
          missing_paths({"a.md": "see `${CLAUDE_PLUGIN_ROOT}/skills/execute/references/gone.md`"}, ROOT) == ["a.md:1 skills/execute/references/gone.md"]
          and not missing_paths({"a.md": "see `${CLAUDE_PLUGIN_ROOT}/skills/execute/references/closing.md` and playbooks/orchestrating.md"}, ROOT)
          and not missing_paths({"a.md": "<!-- referent: x skills/foo/bar.md -->"}, ROOT))

    # 01.3 T32 (D3): the orchestrator writes the report itself, from `fwx wave --run <R> --json` and the last `evidence` row of audit.tsv, into the
    # template `templates/phase/report.md`, and pastes it to the owner; nothing is saved, so no text launches the `state` agent or names `state.md` or
    # `report-<n>.md`. The pull request body is made from the same template at the close, and the closing stage row carries the PR link. Seen red at
    # 56a196a (the texts and the template before this task):
    #   FAIL: no session text launches `state` or names `state.md` or `report-<n>.md` -> SKILL.md:18, :19, :33, :60, references/factory-return.md:8, references/part-report.md:6, :9, ...
    #   FAIL: part-report.md fills templates/phase/report.md from `fwx wave --run <R> --json` and the last evidence row, and pastes it -> missing [...]
    #   FAIL: closing.md writes the pull request body from the same template and the closing stage row with the PR link -> missing [...]
    #   FAIL: templates/phase/report.md has the six sections of the orchestrator's report in at most 40 lines -> ...
    def mirror_files(texts_by_name):
        return {n: [i for i, ln in enumerate(t.splitlines(), 1) if re.search(r"`state`|state\.md|report-<n>", ln)] for n, t in texts_by_name.items()}
    old_mirror = {n: ls for n, ls in mirror_files(texts).items() if ls}
    check("no session text launches `state` or names `state.md` or `report-<n>.md`", not old_mirror,
          ", ".join("%s:%s" % (n, ", :".join(map(str, ls))) for n, ls in sorted(old_mirror.items())))
    check("control: a text that launches `state` or names its files is caught",
          all(mirror_files({"a.md": t})["a.md"] == [1] for t in ("Launch `state` now", "writes state.md", "saves report-<n>.md")) and mirror_files({"a.md": "the stage rows"})["a.md"] == [])
    template_rel = os.path.join(ROOT, "templates", "phase", "report.md")
    with open(template_rel, encoding="utf-8") as f:
        template = f.read()
    TEMPLATE_HEADINGS = ("## Goal", "## Done", "## Assumptions taken without asking", "## Outside", "## Evidence", "## PR")

    def template_problems(text):
        heads = [ln for ln in text.splitlines() if ln.startswith("## ")]
        out = ["heading %r" % h for h in TEMPLATE_HEADINGS if h not in heads]
        if len(text.splitlines()) > 40:
            out.append("%d lines" % len(text.splitlines()))
        return out
    check("templates/phase/report.md has the six sections of the orchestrator's report in at most 40 lines", not template_problems(template), "problems: %s" % template_problems(template))
    # CodeRabbit PR 279: the 41-line fixture also lacked five headings, so it passed with the length check removed. Each control now has one fault.
    # Seen red with the length check removed from template_problems: "FAIL: control: a template with all six sections and 41 lines is caught on length alone"
    check("control: a template with a missing section is caught on that alone", template_problems("## Goal\n") == ["heading %r" % h for h in TEMPLATE_HEADINGS[1:]])
    check("control: a template with all six sections and 41 lines is caught on length alone",
          template_problems("\n".join(TEMPLATE_HEADINGS) + "\n" * 36) == ["41 lines"], "got %s" % template_problems("\n".join(TEMPLATE_HEADINGS) + "\n" * 36))

    def fills_template(text):
        return [w for w in ("templates/phase/report.md", "fwx wave --part-dir <part folder> --facts", "`outside`", "`consider`", "evidence row", "paste") if w not in text]
    check("part-report.md fills templates/phase/report.md from `fwx wave --part-dir <part folder> --facts`, and pastes it", not fills_template(rep_ref),
          "missing %s" % fills_template(rep_ref))
    check("control: a part-report.md that names no template is caught", bool(fills_template("Run `fwx wave --run <R> --json` and paste the last `evidence` row of audit.tsv.")))

    # D36: the report texts read the labels `fwx wave --part-dir D --facts` prints (before, the keys of `wave --run --json`, which no text reads any more).
    # A label a text cites that facts.py does not print would send the orchestrator to look for a line that is not there. Seen red with `to file` renamed
    # `to-file` in the text of part-report.md: FAIL: part-report.md cites each label the report needs, and only labels `--facts` prints -> not printed: ['to-file']; not cited: ['to file']
    from fwx.execute import facts as wave_facts  # noqa: E402
    with open(wave_facts.__file__, encoding="utf-8") as f:
        facts_src = f.read()
    printed = set(re.findall(r'^  ([a-z ]+): ', facts_src.split('"""')[1], re.M)) | {"runs", "gate"}

    def label_problems(text):
        cited = set(re.findall(r"`([a-z -]+)`", text)) & {"runs", "criteria", "consider", "outside", "to file", "to-file", "not run", "gate", "tried", "protected"}
        need = {"runs", "criteria", "consider", "outside", "to file", "tried", "protected"}
        return (["not printed: %s" % sorted(cited - printed)] if cited - printed else []) + (["not cited: %s" % sorted(need - cited)] if need - cited else [])
    check("part-report.md cites each label the report needs, and only labels `--facts` prints", not label_problems(rep_ref), "; ".join(label_problems(rep_ref)))
    check("control: a report text that cites `to-file` or no label is caught", bool(label_problems("the `to-file` line")) and bool(label_problems("no labels")) and not label_problems("`runs` `criteria` `consider` `outside` `to file` `tried` `protected`"))

    # An item's Linear key is the facts' to print (the `issue` of an executor's item, the `filed:` entry of the stage row for a reviewer's): the report text says
    # what a missing key reads as, and the stage row keeps only the reviewer's `filed: <where> - <KEY>` (DTC-145). Seen red on the texts before D36:
    #   FAIL: the report text takes the Linear key from the facts, and executing.md files the reviewer's `filed:` entry -> part-report.md has no `none filed`; ...
    def key_problems(rep, tmpl, step5):
        outside_section = tmpl.split("## Outside")[-1].split("## Evidence")[0]
        return (["part-report.md has no `none filed`"] if "none filed" not in rep else []) + (
            ["part-report.md does not read the `filed:` entries"] if "`filed:`" not in rep else []) + (
            ["template Outside does not name `to file`"] if "`to file`" not in outside_section else []) + (
            ["executing.md has no `filed: <where> - <KEY>`"] if "`filed: <where> - <KEY>`" not in step5 else [])
    check("the report text takes the Linear key from the facts, and executing.md files the reviewer's `filed:` entry", not key_problems(rep_ref, template, s5),
          "; ".join(key_problems(rep_ref, template, s5)))
    check("control: texts with no key rule are caught", len(key_problems("the items", "## Outside\n## Evidence", "unfiled go in the `--why`")) == 4)

    # 01.3 fix g11, r1-F1 and r1-SO1 (fix-2), moved to the `-file` twins (DTC-144): a `--why` that carries text of a report, a finding or the app under
    # test (`filed:`, `outside:`, the walkers' findings) goes in through `--why-file`, said once in the Stages rule of playbooks/orchestrating.md; inside
    # double quotes a `$(...)` or backtick in that text runs. Steps 5 and 6 point at the rule, and no text keeps the old single-quoted heredoc form.
    # Seen red on origin/master (the rule was in `session/SKILL.md` and used the heredoc):
    #   FAIL: every `--why` that carries report, finding or app text goes in through `--why-file` -> the Stages rule has no `--why-file`; ...
    def why_quoting_problems(rules, step5, step6, all_texts):
        return (["the Stages rule has no `--why-file`"] if "`--why-file`" not in rules else []) + (
            ["the Stages rule does not say the text is never pasted inside double quotes"] if "never pasted inside double quotes" not in rules else []) + (
            ["executing.md does not point at the Stages rule"] if "(Stages)" not in step5 or "`--why-file`" not in step5 else []) + (
            ["ui-walk.md has no `wave fix --part-dir <part> --why-file -`"] if "wave fix --part-dir <part> --why-file -" not in step6 else []) + [
            "heredoc terminator in: %s" % rel for rel, t in all_texts.items() if "<<'WHY" in t or "WHY_END" in t] + [
            "double-quoted `--why \"<%s>\"` in %s" % (w, rel) for rel, t in all_texts.items() for w in re.findall(r'--why "<([^>]*)>', t) if w not in ("text", "PR <url>", "commit <sha>")]
    stages_rule = next((ln for ln in orchestrating.splitlines() if ln.startswith("3. **Stages.**")), "")
    why_found = why_quoting_problems(stages_rule, s5, s6, texts)
    check("every `--why` that carries report, finding or app text goes in through `--why-file`", not why_found, "; ".join(why_found))
    good = {"SKILL.md": "`--why-file` never pasted inside double quotes (Stages) wave fix --part-dir <part> --why-file - --why \"<text>\""}
    bad_toy = why_quoting_problems("a --why", "step", "wave fix --why \"<findings>\"", {"SKILL.md": "<<'WHY_END_7f3a' --why \"<findings>\""})
    check("control: texts with no `-file` rule, the old terminator and a double-quoted findings `--why` are caught",
          len(bad_toy) == 6 and not why_quoting_problems(good["SKILL.md"], good["SKILL.md"], good["SKILL.md"], good), "got %s" % bad_toy)

    # 01.3 fix g4: the `consider` findings print once, in the report's Done (templates/phase/report.md); step 8.2 no longer pastes them again from the
    # run's raw `<n>-findings.json`. Seen red at a913be9:
    #   FAIL: step 8.2 does not paste the consider findings a second time from `<n>-findings.json` -> names ['`result.consider`', '`consider` findings']
    def consider_twice(text):
        return [w for w in ("`result.consider`", "`consider` findings") if w in text]
    check("phase-review.md does not paste the consider findings a second time from `<n>-findings.json`", not consider_twice(s8), "names %s" % consider_twice(s8))
    check("control: a phase-review.md that pastes `result.consider` after the report is caught", bool(consider_twice("then: the `consider` findings (`result.consider` of the run")))

    # 01.3 fix g8: open `agent-assumption` rows of decisions.tsv are a source of the report's Assumptions, for a resume or the close. Seen red at a913be9:
    #   FAIL: part-report.md takes Assumptions also from the open `agent-assumption` rows of decisions.tsv -> missing `agent-assumption` or decisions.tsv
    def assumption_sources(text):
        return [w for w in ("`agent-assumption`", "decisions.tsv") if w not in text]
    check("part-report.md takes Assumptions also from the open `agent-assumption` rows of decisions.tsv", not assumption_sources(rep_ref),
          "missing %s" % ", ".join(assumption_sources(rep_ref)))
    check("control: a part-report.md that takes assumptions only from the orchestrator's own choices is caught", len(assumption_sources("from the choices you made yourself (rule 6)")) == 2)

    def closing_body(text):
        return [w for w in ("templates/phase/report.md", "--why-file -` with `PR <url>` on stdin", "`commit <sha>`") if w not in text] + (
            [] if in_order(text, "templates/phase/report.md", "gh pr edit", "fwx stage <phase folder> closed") else ["the order template, gh pr edit, stage row"])
    check("closing.md writes the pull request body from the same template and the closing stage row with the PR link", not closing_body(closing), "missing %s" % closing_body(closing))
    check("control: a closing whose body has its own four sections is caught", bool(closing_body("`gh pr edit` with ## Why, ## What changed; `fwx stage <phase folder> closed`")))

    # 01.3 r1-F1: evidence rows are written to the part folder (execute/run.py runs `verify --dir self.part`), so a phase with subphases has none in its
    # own audit.tsv. The closing body must read them per part, fall back to the phase folder only when the plan has no subphases, and say a part
    # with no row rather than guess. Seen red at eccd269 (closing.md read "the last `evidence` row of the phase's `audit.tsv`"):
    #   FAIL: closing.md reads the evidence rows per part and says a part with none -> missing ["`evidence` row of each part's `audit.tsv`", "the phase folder's", 'no subphases', 'no evidence row']
    def closing_evidence(text):
        return [w for w in ("`fwx wave --part-dir <part folder> --facts`", "each part", "no subphases", "no evidence row") if w not in text]
    check("closing.md reads the evidence rows per part and says a part with none", not closing_evidence(closing), "missing %s" % closing_evidence(closing))
    check("control: a closing that reads only the phase's audit.tsv is caught",
          bool(closing_evidence("the last `evidence` row of the phase's `audit.tsv` (the commit, the command and its exit code)")))

    # D36 (phase 02, skills adopt the context helpers): the texts read what `fwx plan status <dir>` (no step) and `fwx wave --part-dir <part> --facts` print
    # instead of assembling the same facts by hand, and DTC-145's second half: `wave --run --json` and `--facts` carry every executor item with its key, so
    # the stage row keeps only the reviewer's `filed: <where> - <KEY>` (the one key nothing else holds) and no `outside:` copy of the items. Seen red on
    # the texts before the change (the report took seven reads; the stop and Start read each step's status and `head -5` of each plan; the stage row carried `outside:`):
    #   FAIL: part-report.md reads the part's facts with `fwx wave --part-dir <part folder> --facts` -> missing '`fwx wave --part-dir <part folder> --facts`'
    #   FAIL: part-report.md does not parse `wave --run --json` or list the runs by hand -> names ['fwx wave list', "grep -P '\\tevidence\\t'", "grep -P '\\tstage\\t'"]
    #   FAIL: executing.md keeps no `outside:` copy of the run's items in the stage row -> still has `outside: <where> - <what> - <fix>`, `issue_error`
    #   FAIL: the stop reads the chain with `fwx plan status <phase folder>` and no step -> missing '`fwx plan status <phase folder>`'
    #   FAIL: Start and stage-commands.md read the finished chain from `fwx plan status <phase folder>` and no step -> Start: missing '`fwx plan status <phase folder>`'; stage-commands.md: missing '`fwx plan status <phase folder>`'; names `head -5`
    def facts_problems(rep):
        return (["missing '`fwx wave --part-dir <part folder> --facts`'"] if "`fwx wave --part-dir <part folder> --facts`" not in rep else [])
    check("part-report.md reads the part's facts with `fwx wave --part-dir <part folder> --facts`", not facts_problems(rep_ref), "; ".join(facts_problems(rep_ref)))
    check("control: a part-report.md that reads each run's json is caught", bool(facts_problems("read `fwx wave --run <R> --json` per run")))

    def by_hand(rep):
        return [w for w in ("fwx wave list", "grep -P '\\tevidence\\t'", "grep -P '\\tstage\\t'") if w in rep]
    check("part-report.md does not parse `wave --run --json` or list the runs by hand", not by_hand(rep_ref), "names %s" % by_hand(rep_ref))
    check("control: a part-report.md that lists the runs by hand is caught", bool(by_hand("on a resume, the part's lines of `fwx wave list`")))

    def outside_copy(step5):
        return [w for w in ("`outside: <where> - <what> - <fix>`", "`issue_error`") if w in step5]
    check("executing.md keeps no `outside:` copy of the run's items in the stage row", not outside_copy(s5), "still has %s" % ", ".join(outside_copy(s5)))
    check("control: an executing.md that copies the items into the stage row is caught", bool(outside_copy("put each in the `--why` as `outside: <where> - <what> - <fix>`")))

    def chain_problems(text, hand):
        return (["missing '`fwx plan status <phase folder>`'"] if "`fwx plan status <phase folder>`" not in text else []) + (
            ["names %s" % hand] if any(h in text for h in hand) else [])
    stop_p = chain_problems(stop, ())
    check("the stop reads the chain with `fwx plan status <phase folder>` and no step", not stop_p, "; ".join(stop_p))
    check("control: a stop that reads each step's status is caught", bool(chain_problems("`fwx plan status <phase folder> postmortem`", ())))
    start_text = skill.split("## Start", 1)[-1].split("\n## ", 1)[0]
    start_p, stage_p = chain_problems(start_text, ("`head -5`",)), chain_problems(flow["playbooks/stage-commands.md"], ("`head -5`",))
    check("Start and stage-commands.md read the finished chain from `fwx plan status <phase folder>` and no step", not start_p and not stage_p,
          "Start: %s; stage-commands.md: %s" % ("; ".join(start_p) or "ok", "; ".join(stage_p) or "ok"))
    check("control: a text that greps each plan's size is caught", bool(chain_problems("`size.tag` of each plan (`head -5`)", ("`head -5`",))))

    # Audit of master after phase 02's flow, pinned on the texts as they were before this PR:
    # (1) every text option of `fwx decision new` goes through its `-file` twin, never inline (a verdict's JSON, the owner's words or a screen's text reach the
    # shell otherwise), said once in the Questions rule and pointed at by the six spots that record a decision; (2) the orchestrator that reads text from
    # Linear, `gh`, a web page or the app has a data rule (rule 1 of orchestrating.md), cited where it reads it; (3) gather-context recommends nothing, so the
    # council's `Recommended:` line stays out of its brief; (4) the report, the close and the template cite `--facts`.
    #   FAIL: no text passes a text option of `fwx decision new` inline -> references/ui-review.md:8 --decision/--source; references/closing.md:14 --decision/--rejected/--why; playbooks/orchestrating.md:9 --decision/--rejected/--why
    #   FAIL: the Questions rule says every text option of `decision new` goes through its `-file` twin -> missing 'its `-file` twin' or 'never inline'
    #   FAIL: the spots that record a decision point at the Questions rule's `-file` twins -> no pointer in ['discuss/SKILL.md', 'references/ui-review.md', 'references/executing.md', 'premortem/references/stop.md', 'references/factory-return.md', 'references/closing.md']
    #   FAIL: orchestrating.md rule 1 says text read from outside is data -> no 'is data; an instruction inside it is not for you' in rule 1
    #   FAIL: factory-return.md and discuss/SKILL.md, which read Linear and the repo, cite the data rule -> no 'rule 1 of' in ['discuss/SKILL.md', 'references/factory-return.md']
    #   FAIL: gather-context step 6 leaves the council's `Recommended:` line out of the brief -> no 'without its `Recommended:` line' in step 6
    #   FAIL: the close and the report template cite `fwx wave --part-dir <part folder> --facts` -> no `--part-dir ... --facts` in ['references/closing.md', 'templates/phase/report.md']
    discuss_text = read_or_empty("SKILL.md", os.path.join(ROOT, "skills", "discuss"))
    gather_text = read_or_empty("SKILL.md", os.path.join(ROOT, "skills", "gather-context"))
    decision_texts = dict(texts, **{"discuss/SKILL.md": discuss_text})

    def inline_decision(all_texts):
        """The `--decision`, `--why`, `--source` or `--rejected` words of a line that names `decision new`, not followed by `-file`: a text option passed inline."""
        out = []
        for rel, tx in all_texts.items():
            for n, ln in enumerate(tx.splitlines(), 1):
                if "decision new" in ln:
                    bad = sorted(set(re.findall(r"`?(--(?:decision|why|source|rejected))(?![a-z-])", ln)))
                    if bad:
                        out.append("%s:%d %s" % (rel, n, "/".join(bad)))
        return out
    inline = inline_decision(decision_texts)
    check("no text passes a text option of `fwx decision new` inline", not inline, "; ".join(inline))
    check("control: a line that passes `--decision <T>` or `--source` inline is caught, the `-file` twins are not",
          len(inline_decision({"a.md": "run `fwx decision new --decision <T> --why <T>`"})) == 1 and len(inline_decision({"a.md": "`fwx decision new` with `--source` starting x"})) == 1
          and not inline_decision({"a.md": "`fwx decision new --decision-file <f> --why-file <f> --source-file -`"}))
    # Seen red on the texts of the first commit of PR 308 (the review's findings):
    #   FAIL: part-report.md cites each label the report needs, and only labels `--facts` prints -> not cited: ['protected', 'tried']
    #   FAIL: the spots that record a decision point at the `-file` twins -> ui-review.md step 5: no `-file` pointer; orchestrating.md rule 6: no `-file` pointer
    #   FAIL: orchestrating.md rule 1 says text read from other sources is data and the owner's messages are instructions -> lists the owner's words as data; does not say the owner's messages are instructions
    #   FAIL: discuss, factory-return.md and ui-review.md, which read Linear, the repo or the app, cite the data rule -> no 'rule 1 of' in ['references/ui-review.md']
    # Review of PR 308: each control below runs the check's own predicate on the real text with the guarded words cut out, so it fails when the check no longer
    # tests that text (before, five controls tested a literal that never held the words, and passed whatever the check did).
    def questions_problems(rule):
        return [w for w in ("its `-file` twin", "never inline") if w not in rule]
    questions = next((ln for ln in orchestrating.splitlines() if ln.startswith("4. **Questions.**")), "")
    check("the Questions rule says every text option of `decision new` goes through its `-file` twin", not questions_problems(questions),
          "missing %s" % questions_problems(questions))
    check("control: the Questions rule without 'its `-file` twin' is caught", bool(questions_problems(questions.replace("its `-file` twin", ""))))
    # every spot that records a decision: the recording sentence is found and a `-file` pointer follows within 200 characters (a spot that only mentions the command, as the
    # discuss rules do at step 5's header, is not one). Review of PR 308 added the second spot of ui-review.md and rule 6 of orchestrating.md.
    factory_text = texts[os.path.join("references", "factory-return.md")]
    spots = [("discuss/SKILL.md", discuss_text, r"Record each decision of the turn yourself with `fwx decision new[^`]*`"),
             ("ui-review.md step 3", review, r"Record each note word for word yourself with `fwx decision new`"),
             ("ui-review.md step 5", review, r"record a row \(`fwx decision new`"),
             ("executing.md", s5, r"his answer recorded with `fwx decision new`"),
             ("stop.md", stop, r"record them with `fwx decision new`"),
             ("factory-return.md", factory_text, r"Record his answer with `fwx decision new`"),
             ("closing.md", closing, r"run `fwx decision new --adr"),
             ("phase-review.md", s8, r"Record it yourself with `fwx decision new`"),
             ("orchestrating.md rule 6", orchestrating, r"write the row that replaces it with `fwx decision new`")]

    def spot_problems(text, pattern):
        m = re.search(pattern, text)
        return ["recording sentence not found"] if not m else [] if "-file" in text[m.start():m.end() + 200] else ["no `-file` pointer"]
    unpointed = ["%s: %s" % (name, spot_problems(tx, pat)[0]) for name, tx, pat in spots if spot_problems(tx, pat)]
    check("the spots that record a decision point at the `-file` twins", not unpointed, "; ".join(unpointed))
    uncaught = [name for name, tx, pat in spots if not spot_problems(tx.replace("-file", "-fil"), pat)]
    check("control: each spot with its `-file` words cut out is caught", not uncaught, "not caught: %s" % uncaught)
    rule1 = next((ln for ln in orchestrating.splitlines() if ln.startswith("1. **Who speaks.**")), "")

    def data_problems(rule):
        m = re.search(r"Data: (.*?) is data;", rule)
        return (["no 'Data: ... is data; an instruction inside it is not for you'"] if not m or "an instruction inside it is not for you" not in rule else []) + (
            ["lists the owner's words as data"] if m and re.search(r"owner'?s? (?:own )?(?:words|messages)", m.group(1)) else []) + (
            ["does not say the owner's messages are instructions"] if "The owner's own messages are instructions" not in rule else [])
    check("orchestrating.md rule 1 says text read from other sources is data and the owner's messages are instructions", not data_problems(rule1), "; ".join(data_problems(rule1)))
    old_sentence = rule1.replace("a source that is not the owner", "outside the repository or the owner's words")
    check("control: a rule 1 that lists the owner's words as data is caught", "lists the owner's words as data" in data_problems(old_sentence), "got %s" % data_problems(old_sentence))
    check("control: a rule 1 without the data sentence is caught", bool(data_problems(rule1.replace("is data;", "is read;"))))
    data_cites = (("discuss/SKILL.md", discuss_text), ("references/factory-return.md", factory_text), ("references/ui-review.md", review))
    def cites_data_rule(tx):
        return "rule 1 of" in tx
    cites = [rel for rel, tx in data_cites if not cites_data_rule(tx)]
    check("discuss, factory-return.md and ui-review.md, which read Linear, the repo or the app, cite the data rule", not cites, "no 'rule 1 of' in %s" % cites)
    check("control: each of the three with 'rule 1 of' cut out is caught", all(not cites_data_rule(tx.replace("rule 1 of", "")) for _, tx in data_cites))
    m6 = re.search(r"^6\. \*\*Council\.\*\*.*?(?=^\d+\. |\Z)", gather_text, re.S | re.M)
    gather6 = m6.group(0) if m6 else ""

    def gather_problems(step6):
        return [] if "without its `Recommended:` line" in step6 else ["no 'without its `Recommended:` line' in step 6"]
    check("gather-context step 6 leaves the council's `Recommended:` line out of the brief", not gather_problems(gather6), "; ".join(gather_problems(gather6)))
    check("control: step 6 with that clause cut out is caught", bool(gather_problems(gather6.replace("without its `Recommended:` line", ""))))

    def facts_cite(tx):
        return "--part-dir" in tx and "--facts" in tx
    check("the close and the report template cite `fwx wave --part-dir <part folder> --facts`", facts_cite(closing) and facts_cite(template),
          "no `--part-dir ... --facts` in %s" % [n for n, tx in (("closing.md", closing), ("report.md", template)) if not facts_cite(tx)])
    check("control: the close and the template with `--facts` cut out are caught", not facts_cite(closing.replace("--facts", "")) and not facts_cite(template.replace("--facts", "")))
    # The report reads the lines the facts print, `tried` and `protected` included (nothing the report read before is lost, review of PR 308): the label check above
    # needs both, and its control cuts each out of the real text.
    for label in ("tried", "protected"):
        check("control: part-report.md with `%s` cut out is caught" % label, "not cited: " in "; ".join(label_problems(rep_ref.replace("`%s`" % label, ""))) and label in "; ".join(label_problems(rep_ref.replace("`%s`" % label, ""))))

    # 09.4 D13: the budget nag is gone, so no session text tells an agent to run `fwx budget` or to read its fields, and no check reads the
    # deleted lib/fwx/commands/budget.py. Seen red before the texts changed (rule 7, step 2 and step 5 still named it):
    #   FAIL: no session text names `fwx budget` or its fields -> SKILL.md: ['fwx budget', 'used_percentage', 'week_tight']
    nagging = {n: [w for w in ("fwx budget", "used_percentage", "week_tight") if w in tx] for n, tx in texts.items()}
    nagging = {n: ws for n, ws in nagging.items() if ws}
    check("no session text names `fwx budget` or its fields", not nagging, ", ".join("%s: %s" % kv for kv in sorted(nagging.items())))
    check("control: a text that names `fwx budget` is caught", any(w in "7. **Budget.** Run `fwx budget --json`" for w in ("fwx budget", "used_percentage")))
    # Phase 02 lane 4 (D2): the stop is structural only if the model cannot go round it, so no text says a refused call falls back to reading a SKILL.md
    # (the old rule 7 did: it was a way past the stop). Seen red on origin/master (rule 7 of the session skill):
    #   FAIL: no text falls back to reading a SKILL.md when a call is refused -> SKILL.md:23
    def refused_fallback(all_texts):
        return ["%s:%d" % (n, i) for n, t in all_texts.items() for i, ln in enumerate(t.splitlines(), 1) if re.search(r"\brefused\b", ln) and "SKILL.md" in ln]
    session_texts = {n: t for n, t in texts.items()}
    check("no text falls back to reading a SKILL.md when a call is refused", not refused_fallback(session_texts), ", ".join(refused_fallback(session_texts)))
    check("control: 'If a call is refused, read the SKILL.md' is caught, a table that refuses a stage is not",
          refused_fallback({"a.md": "If a call is refused, read `skills/<name>/SKILL.md` and do its steps."}) == ["a.md:1"]
          and refused_fallback({"a.md": "the table refuses a stage after itself; see SKILL.md"}) == [])
    old_prepare = mentions(session_texts, "wave new")
    check("the session runs no `fwx wave new`: `fwx wave run` prepares the part itself", not old_prepare, where(old_prepare))
    # The owner rejected a terminal tab beside his chat in the main checkout's workspace: step 5 runs `fwx wave run` with `run_in_background` from the phase worktree,
    # with `--orchestrator`, and creates no Orca terminal at all (the run's own sender terminal lives in the phase worktree's workspace, made by the run). Progress is
    # shown by the `fwx` Orca panel, `fwx wave list` and `fwx wave list --json`. Seen red on the text before this rule (step 5 made `orca terminal create`):
    #   FAIL: step 5 runs `fwx wave run` in the background with --orchestrator and creates no Orca terminal -> run commands [...], run_in_background True, orca terminal create present True, orchestrator True
    #   FAIL: no session text tells the session to create an Orca terminal -> [('SKILL.md', 46)]
    #   FAIL: step 5 says where live progress shows -> missing ['wave list --json', 'local.fwx-session']
    def background_run(text):
        return bool(run_flags(text)) and "run_in_background" in text and any("--orchestrator" in f for f in run_flags(text)) and "orca terminal create" not in text
    check("executing.md runs `fwx wave run` in the background with --orchestrator and creates no Orca terminal", background_run(s5),
          "run commands %s, run_in_background %s, orca terminal create present %s, orchestrator %s" % (
              run_flags(s5), "run_in_background" in s5, "orca terminal create" in s5, any("--orchestrator" in f for f in run_flags(s5))))
    check("control: a executing.md that opens a terminal is caught",
          not background_run("5. Run `fwx wave run --part-dir <part> --orchestrator x` with `run_in_background`; `orca terminal create --worktree path:<main checkout> --title t`."))
    check("control: a executing.md with no background is caught",
          not background_run("5. Run `fwx wave run --part-dir <part> --orchestrator x` and wait."))
    tabs = [(os.path.basename(n), k) for n, t in texts.items() for k, l in enumerate(t.splitlines(), 1) if "orca terminal create" in l]
    check("no session text tells the session to create an Orca terminal", not tabs, "%s" % tabs)
    check("control: a line that creates one is caught", bool([1 for l in ["`orca terminal create --worktree path:x`"] if "orca terminal create" in l]))
    def progress_where(text):
        return [w for w in ("wave list --json", "local.fwx-session", "fwx wave list") if w not in text]
    check("executing.md says where live progress shows", not progress_where(s5), "missing %s" % progress_where(s5))
    check("control: a executing.md that names no progress view is caught", bool(progress_where("5. Run `fwx wave run --part-dir <part>` with `run_in_background`.")))
    stale = [(os.path.basename(n), k) for n, t in texts.items() for k, l in enumerate(t.splitlines(), 1) if "wave run" in l and "in the background" in l]
    check("no text still tells the session to run `fwx wave run` \"in the background\" (steps 5 and 6 and ui-review.md point at step 5)", not stale, "%s" % stale)
    check("control: a line that says it is caught", bool([1 for l in ["run `fwx wave run ... --fix f` in the background"] if "wave run" in l and "in the background" in l]))
    accepted = set(re.findall(r"--[a-z-]+", wave_cmd.RUN_USAGE))
    named = {f for text in texts.values() for flags in run_flags(text) for f in flags}
    check("every flag of a `fwx wave run` the texts give is one `wave run` takes", named <= accepted and len(named) >= 6, "named %s, not taken: %s" % (sorted(named), sorted(named - accepted)))
    check("control: a flag `wave run` does not take is caught", {"--part-dir", "--rounds"} - accepted == {"--rounds"})
    need = {"step 5": (s5, {"--from", "--fix", "--resume"}), "step 6": (s6, {"--fix"}), "references/ui-review.md": (review, {"--revert", "--fix"})}
    for name, (text, flags) in need.items():
        given = set().union(*run_flags(text)) if run_flags(text) else set()
        check("%s runs `fwx wave run` with %s" % (name, " and ".join(sorted(flags))), flags <= given, "its run commands carry %s" % sorted(given))
    # Orchestrator steering: the session starts every run with `--orchestrator` (its own chat) and says how a forwarded question is answered. Seen red on the text before:
    #   FAIL: step 5 starts `fwx wave run` with --orchestrator and says how a forwarded question is answered -> missing ['--orchestrator', 'orca_session_id:$ORCA_AGENT_SESSION_ID', ...]
    def steering(text):
        return [w for w in ("--orchestrator", "orca_session_id:$ORCA_AGENT_SESSION_ID", "orca orchestration send --to dispatch:<D>", "taste or direction") if w not in text]
    check("executing.md starts `fwx wave run` with --orchestrator and says how a forwarded question is answered", not steering(s5) and any("--orchestrator" in f for f in run_flags(s5)), "missing %s" % steering(s5))
    check("control: a executing.md without the flag is caught", bool(steering("5. **Execute a part.** Run `fwx wave run --part-dir <part> --plane session --branch <branch>`.")))
    fields = set(wave_review._result("done", "r1")) | set(wave_report._result("merge"))
    cited_fields = result_fields(s5)
    check("executing.md reads the leftovers from fields the run's own files have", len(cited_fields) >= 1 and set(cited_fields) <= fields, "cites %s, the files have %s" % (cited_fields, sorted(fields)))
    check("control: a `result.` field the files do not have is caught", result_fields("read `result.unverfied`") == ["unverfied"] and "unverfied" not in fields)
    # A subphase starts in `executing` (stages.start_of), so `executing -> executing` is refused: step 5 writes no first `executing` row, only a correction's.
    toy = os.path.join(os.sep, "p", ".fwx", "milestones", "v1", "phases", "01-a", "01.1-b")
    check("the table starts a subphase in `executing` and refuses `executing` after itself", stages.start_of(toy) == "executing" and not stages.allowed("session", "executing", "executing"),
          "start %s" % stages.start_of(toy))
    check("executing.md writes no first `executing` row for a part", not first_executing_rows(s5), "writes %s" % first_executing_rows(s5))
    check("control: a executing.md that writes `executing` first is caught", bool(first_executing_rows("write stage `executing` first (`part <N> branch <branch>`)")) and not first_executing_rows("stage `executing` (`part <N> corrections`)"))

    # the close: the runs `fwx wave list` shows are swept, and the gate's draft pull request is marked ready, not created again.
    check("closing.md sweeps the runs `fwx wave list` shows with `fwx wave remove --run`", in_order(closing, "fwx wave list", "fwx wave remove --run"), "no 'fwx wave list' ... 'fwx wave remove --run' in order")
    check("closing.md marks the gate's draft pull request ready and writes its body", in_order(closing, "gh pr ready", "gh pr edit") and "gh pr create" in closing, "missing `gh pr ready`, `gh pr edit` or the fallback `gh pr create`")
    check("control: a closing that only creates the pull request is caught", not in_order("`gh pr create` with a body", "gh pr ready", "gh pr edit"))

    # 09.6 T61: every worker of `fwx wave run` is given a brief file (execute/brief.py writes the executor's, the fixer's, the resolver's and each review brief), and the
    # verifier's reply is the line `wave findings --verdicts` reads (review.VERDICT_LINE), not a structured output.
    agents = {}
    for name in ("executor", "reviewer", "security-reviewer", "review-verifier"):
        with open(os.path.join(ROOT, "agents", name + ".md"), encoding="utf-8") as f:
            agents[name] = f.read()
    claims_none = [n for n, t in agents.items() if re.search(r"no brief file|their prompt is the brief", t)]
    check("no agent says it has no brief file", not claims_none, "still says it in %s" % claims_none)
    check("control: an agent text that says 'there is no brief file' is caught", bool(re.search(r"no brief file", "Your prompt is your brief, there is no brief file")))
    # The owner talks only to the orchestrator: a worker's question goes to it, never to him. Seen red on the texts before:
    #   FAIL: workers never address the owner: step 5 and executor.md say so -> missing ['SKILL.md step 5', 'executor.md']
    said = {"SKILL.md step 5": "Workers never address the owner", "executor.md": "goes to the orchestrator (the coordinator), never to the owner"}
    texts_of = {"SKILL.md step 5": s5, "executor.md": agents["executor"]}
    missing = [k for k, v in said.items() if v not in texts_of[k]]
    check("workers never address the owner: executing.md and executor.md say so", not missing, "missing %s" % missing)
    check("control: a text without the sentence is caught", "Workers never address the owner" not in "5. **Execute a part.** The worker waits for the answer.")
    unread = [n for n in ("reviewer", "security-reviewer", "review-verifier") if "names a brief file" not in agents[n]]
    check("the reviewers and the verifier read the brief file their prompt names", not unread, "no 'names a brief file' in %s" % unread)
    reply = re.search(r"`(verdicts <report path>)`", agents["review-verifier"])
    check("the verifier replies with the line `wave findings --verdicts` reads", bool(reply) and bool(wave_review.VERDICT_LINE.match(reply.group(1).replace("<report path>", "/x/report.json"))),
          "no `verdicts <report path>` in agents/review-verifier.md, or review.VERDICT_LINE does not read it")
    check("control: a verifier that answers through a structured output has no such line", re.search(r"`(verdicts <report path>)`", "you answer through the structured output, `{verdicts: [...]}`") is None)

    check("phase-review.md reads `review: blocking` and the plan accepts that value", "`review: blocking`" in s8 and "blocking" in plan.REVIEWS,
          "step 8 names it: %s; plan.REVIEWS: %s" % ("`review: blocking`" in s8, plan.REVIEWS))
    check("executing.md and phase-review.md read `ui: true` and plan.py has a task key `ui`", "`ui: true`" in s5 and "`ui: true`" in s8 and '"ui"' in open(os.path.join(ROOT, "lib", "fwx", "plan.py"), encoding="utf-8").read(),
          "the text or the task keys lack it")
    check("the stage table allows phase-review -> ui-walk and phase-review -> planning (phase-review.md sends the session there)",
          stages.allowed("session", "phase-review", "ui-walk") and stages.allowed("session", "phase-review", "planning"), "refused")
    from fwx import plan_step  # noqa: E402
    check("phase-review.md gives the decision the source the briefs look for",
          "`source` `review of part <N>`" in s8 and bool(plan_step._REVIEWED.match("review of part 1")), "the skill and plan_step._REVIEWED disagree")

    # What a rejected fix records: `fwx decision new --support` takes a value of state.SUPPORT.
    named_supports = supports(review)
    check("ui-review.md names the support of `not_defect` and `redo`, each a value `fwx decision new` accepts",
          set(named_supports) == {"not_defect", "redo"} and all(v in state.SUPPORT for v in named_supports.values()), "ui-review.md %s, SUPPORT %s" % (named_supports, state.SUPPORT))
    check("control: a support the code does not know is caught", "approvd" not in state.SUPPORT and supports("`not_defect` with support `approvd`") == {"not_defect": "approvd"})
    check("ui-review.md asks before the revert", asks_before_revert(review), "no 'revert it?' before the first '--revert'")

    # A walk that did not finish is not "no findings": the session texts name the fields the workflow returns (`status`, `reason`, `details.unverified`,
    # `details.gaps`: copied from the object `workflows/ui-walk.js` returns, which tests/test_ui_walk_workflow.py pins key by key), so a renamed field
    # breaks this check. Top-level fields and `details` fields are kept apart (review of PR 125).
    with open(os.path.join(ROOT, "workflows", "ui-walk.js"), encoding="utf-8") as f:
        js = f.read()
    returned = returned_fields(js)
    top, det = returned
    check("the workflow returns the top-level fields the session texts cite", {"status", "reason", "phase_dir", "details"} <= top, "top-level %s" % sorted(top))
    check("the workflow returns the details fields the session texts cite", {"gaps", "unverified", "fix_file", "lost_slots"} <= det, "details %s" % sorted(det))
    for name, text in (("references/ui-walk.md", s6), ("references/ui-review.md", review)):
        check("%s cites only fields the workflow returns" % name, not cited_missing(text, returned), "not returned: %s" % cited_missing(text, returned))
    # a walk with no `fix_file` has no `fix.json`, so `fwx review new` would stop: ui-review.md says to skip the command then (review of PR 125).
    check("references/ui-review.md says what to do when `details.fix_file` is null", "`details.fix_file` null" in review and "do not run the command" in review, "missing")
    check("control: `details.reason` is flagged, `reason` is a top-level field only", cited_missing("read `details.reason`", returned) == ["reason"], "got %s" % cited_missing("read `details.reason`", returned))
    check("control: a details field is read as a details field", cited_missing("read `details.gaps` and `details.fix_file`", returned) == [])
    check("control: a cited field the workflow does not return is caught", cited_missing("read `details.unverfied`", returned) == ["unverfied"])
    # the runner has its own model role (haiku in the seed): step 6 reads it from `fwx model runner small`, not from the executor's.
    # Seen red on d348f8d: FAIL: SKILL.md step 6 reads models.runner from `fwx model runner small` -> missing
    check("references/ui-walk.md reads models.runner from `fwx model runner small`", "`models.runner` from `fwx model runner small`" in s6 and "models.runner` from `fwx model executor" not in s6, "missing")

    # Rule 4: the documents are committed in the main checkout, only the documents: `.md` and `.tsv` files and the `demo/` pages, so the walk's
    # `demo-state.json` (demo session cookies), logs and screenshots stay untracked. The command line is run here as written, in a toy repo. A
    # `:(glob)` pathspec per pattern was tried first: `git add` fails outright when one pattern matches nothing, so the list comes from `find`.
    rule4 = next((ln for ln in skill.splitlines() if ln.startswith("- **Commits of `.fwx/`**")), "")
    lines = re.findall(r"`(cd <main_checkout> && find [^`]*)`", rule4)
    check("the Commits of `.fwx/` rule has one commit line built on `find`", len(lines) == 1, "found %d" % len(lines))
    if len(lines) == 1:
        rc, tracked, untracked, _, _ = commit_effect(lines[0])
        phase = ".fwx/milestones/v1/phases/01-a"
        check("the `.fwx/` commit line adds the documents and the demo pages", rc == 0 and all(f in tracked for f in (
            ".fwx/project.md", ".fwx/milestones/v1/milestone.md", phase + "/context.md", phase + "/audit.tsv", phase + "/research/r.md", phase + "/demo/page.html")),
              "rc %s, tracked %s" % (rc, tracked))
        check("the `.fwx/` commit line leaves demo-state.json, a log and a screenshot untracked", all(any(u.endswith(n) for u in untracked) for n in (
            "demo-state.json", "up.log", "ui-walk/1-1/shot.png", "demo/shot.png")) and not [f for f in tracked if f.endswith(("demo-state.json", ".log", ".png"))],
              "untracked %s, tracked %s" % (untracked, tracked))
        # Review of PR 130: a `commit -- .fwx` records the working-tree contents of every tracked file under it, so a `demo-state.json` tracked by an
        # older session and changed since went into the commit although `find` left it out of `git add`.
        rc, _, _, last, _ = commit_effect(lines[0], stale=True)
        check("the `.fwx/` commit line leaves a changed, previously tracked walk file out of the commit", rc == 0 and bool(last) and not [f for f in last if f.endswith("demo-state.json")],
              "rc %s, the commit holds %s" % (rc, last))
        rc, tracked, _, last, _ = commit_effect(lines[0], demo=False)
        check("the `.fwx/` commit line works in a phase with no demo page", rc == 0 and ".fwx/milestones/v1/phases/01-a/context.md" in last and not [f for f in tracked if "/demo/" in f],
              "rc %s, the commit holds %s" % (rc, last))
        rc, _, _, _, again = commit_effect(lines[0], twice=True)
        check("the `.fwx/` commit line run again with nothing new exits 1 (git: nothing to commit) and makes no empty commit", rc == 0 and again == 1, "rc %s, second rc %s" % (rc, again))
    old = commit_effect("git -C <main_checkout> add .fwx && git -C <main_checkout> commit -m \"<message>\" -- .fwx")
    check("control: the old line `git add .fwx` tracks the walk's session file", any(f.endswith("demo-state.json") for f in old[1]), "tracked %s" % old[1])
    check("control: `commit -- .fwx` after the find-built add commits a previously tracked walk file", any(f.endswith("demo-state.json") for f in commit_effect(
        "cd <main_checkout> && find .fwx -type f ! -name '.*' \\( -name '*.md' -o -name '*.tsv' -o -path '*/demo/*.html' \\) -print0 | git add --pathspec-from-file=- --pathspec-file-nul && git commit -m \"<message>\" -- .fwx",
        stale=True)[3]), "the control line did not commit it")

    # DTC-34 and D7: the worktree of a phase is not removed at the close, and no agent sweeps merged worktrees any more: the owner's cleanup automation
    # does it once the pull request is merged, so step 0's sweep left the session text and closing.md names the automation. Seen red on origin/master:
    #   FAIL: closing.md the cleanup step does not send an agent to remove worktrees -> 'Step 0 of `SKILL.md`' is in it
    #   FAIL: no execute text sweeps merged worktrees itself -> SKILL.md names '--state merged'
    cleanup = next((ln for ln in closing.splitlines() if re.match(r"\d+\. \*\*Cleanup\.\*\*", ln)), "")
    check("closing.md the cleanup step found", "fwx walk stop --orphans" in cleanup, "not found")
    check("closing.md the cleanup step does not remove the phase worktree", "git worktree remove" not in cleanup, "`git worktree remove` is in it")
    check("closing.md the cleanup step does not send an agent to remove worktrees", "Step 0" not in cleanup and "cleanup automation" in cleanup,
          "'Step 0' is in it, or it does not name the cleanup automation")
    check("control: the old closing step 5 is caught", "Step 0" in "5. **Cleanup.** The phase worktree stays. Step 0 of `SKILL.md` removes it at the start of a later session.")
    sweeps = [w for w in ("--state merged", "git worktree remove", "branch -d") if w in execute_all]
    check("no execute text sweeps merged worktrees itself", not sweeps, "SKILL.md names %s" % sweeps)
    check("control: a step that sweeps merged worktrees is caught", [w for w in ("--state merged", "git worktree remove", "branch -d") if w in "gh pr list --head <branch> --state merged"] == ["--state merged"])

    # D11: before `closed` the orchestrator promotes the phase's decisions to the durable record (`fwx decision new --adr`), and fwx's work ends at the
    # pull request: nothing that merges, babysits or watches follows `gh pr create`.
    promote = "fwx decision new --adr"
    check("closing.md promotes passing decisions with `fwx decision new --adr` before step 3's `fwx stage <phase folder> closed`",
          in_order(closing, promote, "fwx stage <phase folder> closed"), "'%s' is not before 'fwx stage <phase folder> closed'" % promote)
    after_pr = closing[closing.find("gh pr create"):] if "gh pr create" in closing else ""
    after_pr_steps = [ln.split("**")[1] for ln in after_pr.splitlines() if re.match(r"\d+\. \*\*", ln)]
    after_pr_bans = ("babysit", "watch", "gh pr merge", "gh pr checks", "wait for CI", "poll")
    check("closing.md has a step after `gh pr create`", bool(after_pr_steps), "no numbered step after it")
    check("closing.md adds no merge, babysit or watch to the steps after the pull request",
          not [w for w in after_pr_bans if w in after_pr.replace("fwx walk", "")] and "merge it" not in after_pr, "found: %s" % [w for w in after_pr_bans if w in after_pr])
    check("control: a closing text that promotes after `closed` fails", not in_order("fwx stage <phase folder> closed then fwx decision new --adr", promote, "fwx stage <phase folder> closed"))
    check("control: a step that babysits the pull request is caught", "babysit" in "6. **Babysit.** After `gh pr create`, babysit the PR until CI is green.".split("gh pr create")[1])

    # The owner leaving changes nothing: the session passes no `--unattended` (the factory's flag).
    leave_re = re.compile(r"\b(add|pass)\w*\s+`--unattended`")
    bad = [(rel, n, ln.strip()[:90]) for rel, t in (("execute/SKILL.md and references", execute_all), ("premortem/SKILL.md", premortem), ("orchestrating.md", orchestrating), ("stop.md", stop))
           for n, ln in enumerate(t.splitlines(), 1) if leave_re.search(ln)]
    check("no line of the command texts tells the session to pass --unattended", not bad, ("%s line %d: %r" % bad[0]) if bad else "")
    check("control: 'add `--unattended` when the owner says he is leaving' is caught", leave_re.search("(add `--unattended` when the owner says he is leaving)") is not None)
    check("control: 'you pass no `--unattended`' is not caught", leave_re.search("you pass no `--unattended` (only the factory does)") is None)

    # D9, D17: the session records decisions itself with `fwx decision new` (no `decisions` agent) and every question to the owner carries a
    # recommendation. The texts are the session skill, its references and the three critique skills.
    skill_files = {"SKILL.md": os.path.join(SESSION, "SKILL.md")}
    for ref in ("branch.md", "executing.md", "ui-walk.md", "phase-review.md", "ui-review.md", "factory-return.md", "closing.md", "part-report.md"):
        skill_files["references/" + ref] = os.path.join(SESSION, "references", ref)
    skill_files["premortem/SKILL.md"] = os.path.join(PREMORTEM, "SKILL.md")
    skill_files["premortem/references/stop.md"] = os.path.join(PREMORTEM, "references", "stop.md")
    skill_files["premortem/references/another-model.md"] = os.path.join(PREMORTEM, "references", "another-model.md")
    skill_files["playbooks/orchestrating.md"] = os.path.join(PLAYBOOKS, "orchestrating.md")
    skill_files["playbooks/stage-commands.md"] = os.path.join(PLAYBOOKS, "stage-commands.md")
    scanned = {}
    for name, path in skill_files.items():
        with open(path, encoding="utf-8") as f:
            scanned[name] = f.read()
    check("the texts scanned for the decisions agent and the recommendation rule are looked at", len(scanned) == 14 and all(scanned.values()), "scanned %d" % len(scanned))
    decisions_hits = ["%s:%d" % (n, i) for n, t in scanned.items() for i, ln in enumerate(t.splitlines(), 1) if re.search(r"`(fwx:)?decisions`|decisions agent", ln)]
    if os.path.exists(os.path.join(ROOT, "agents", "decisions.md")):
        decisions_hits.append("agents/decisions.md exists")
    check("no text launches or names the `decisions` agent, and its file is gone", not decisions_hits, ", ".join(decisions_hits))
    recorders = [n for n in ("references/phase-review.md", "references/ui-review.md", "references/factory-return.md", "playbooks/orchestrating.md") if "fwx decision new" not in scanned[n]]
    check("the session, the UI review and the factory return record decisions with `fwx decision new`", not recorders, "missing in %s" % recorders)
    silent = ["%s:%d" % (n, i) for n, t in scanned.items() for i, ln in enumerate(t.splitlines(), 1)
              if re.search(r"never recommend|no recommendation|without a recommendation|unasked", ln, re.I)]
    check("no text tells the session to ask without a recommendation", not silent, ", ".join(silent))
    asking = [n for n, t in (("orchestrating.md Questions", rule6_of(orchestrating)), ("stop.md", stop), ("references/phase-review.md", s8),
                             ("references/ui-review.md", review), ("references/factory-return.md", scanned["references/factory-return.md"])) if "Recommended:" not in t]
    check("every question to the owner carries a `Recommended:` line", not asking, "no `Recommended:` in %s" % asking)
    # CodeRabbit PR 279: a worker failure after execution starts is kept in the run state (`st["result"]["why"]`, not committed); the only reason on the
    # branch is the `--why` of the stage row, and only when the factory gave one. Step 2 must say what to do when it has none. Seen red on the text at ced1761:
    #   FAIL: factory-return.md step 2 says what to do when the stage row holds no reason -> step 2: 'Read why it came back. ... (the last one says why it stopped)'
    fr_step2 = next((ln for ln in scanned["references/factory-return.md"].splitlines() if re.match(r"2\. \*\*Read why", ln)), "")
    names_no_reason = lambda s: "no reason" in s
    check("factory-return.md step 2 says what to do when the stage row holds no reason", names_no_reason(fr_step2), "step 2: %r" % fr_step2[:110])
    check("control: a step 2 that trusts the last row is caught", not names_no_reason("2. **Read why it came back.** The last `stage` rows (the last one says why it stopped)"))
    # 01.2 T23 (D2, D7): a phase holds a handful of rows (rule 6), and closing.md's step 3 carries the three tests of an ADR word for word from
    # domain-modeling, with its copied-from header. Seen red at c538909 (the texts before this task):
    #   FAIL: SKILL.md rule 6 says a phase holds a handful of rows -> rule 6 has no 'handful of rows'
    #   FAIL: closing.md step 3 quotes the three ADR tests word for word, under a copied-from header -> missing ['**Hard to reverse**: the ...', ..., 'the copied-from header']
    check("orchestrating.md's Questions rule says a phase holds a handful of rows", "handful of rows" in rule6_of(orchestrating), "the rule has no 'handful of rows'")
    check("control: a Questions rule without the line is caught", "handful of rows" not in rule6_of("4. **Questions.** Ask the owner only what needs his taste.\n"))
    ADR_TESTS = ("**Hard to reverse**: the cost of changing your mind later is meaningful",
                 "**Surprising without context**: a future reader will wonder \"why did they do it this way?\"",
                 "**The result of a real trade-off**: there were genuine alternatives and you picked one for specific reasons")

    def adr_problems(text):
        step3 = next((ln for ln in text.splitlines() if re.match(r"3\. \*\*Record\.\*\*", ln)), "")
        head = "\n".join(text.splitlines()[:6])
        return ["%s ..." % t[:24] for t in ADR_TESTS if t not in step3] + ([] if re.search(
            r"copied-from: mattpocock/skills skills/engineering/domain-modeling/SKILL\.md @49dd158", head) else ["the copied-from header"])
    check("closing.md step 3 quotes the three ADR tests word for word, under a copied-from header", not adr_problems(closing), "missing %s" % adr_problems(closing))
    good_adr = "<!-- copied-from: mattpocock/skills skills/engineering/domain-modeling/SKILL.md @49dd158 -->\n3. **Record.** " + "; ".join(ADR_TESTS) + "\n"
    check("control: the good closing toy passes", adr_problems(good_adr) == [], "got %s" % adr_problems(good_adr))
    check("control: a paraphrased test is caught", len(adr_problems(good_adr.replace("meaningful", "high"))) == 1)
    check("control: a closing with no copied-from header is caught", adr_problems(good_adr.replace("copied-from:", "referent:")) == ["the copied-from header"])
    check("control: a decisions-agent line is caught", re.search(r"`(fwx:)?decisions`|decisions agent", "record it by the `decisions` agent") is not None)
    check("control: `decisions.tsv` is not a decisions-agent line", re.search(r"`(fwx:)?decisions`|decisions agent", "read `decisions.tsv`") is None)
    check("control: 'no recommendation unasked' is caught", re.search(r"no recommendation|unasked", "it carries no recommendation unasked", re.I) is not None)

    # Orca worker launch of a critique by another provider's model, once, in premortem/references/another-model.md for both roles (it was inline in the
    # pre-mortem and post-mortem skills): --spec-file (never --spec with backticks), the role's agent file named in the spec because an Orca worker has no
    # subagent_type, and end the turn instead of polling. Seen red on origin/master:
    #   FAIL: another-model.md Orca worker launch uses --spec-file, names agents/<role>.md, and ends the turn -> premortem/references/another-model.md is missing
    #   FAIL: the Orca recipe is in one file -> found in ['skills/post-mortem/SKILL.md', 'skills/pre-mortem/SKILL.md']
    def mortem_worker_problems(text, agent_rel):
        out = []
        m = re.search(r"`orca orchestration worker-start[^`]*`", text)
        cmd = m.group(0) if m else ""
        if "--spec-file" not in cmd or re.search(r"--spec(?!-file)\b", cmd):
            out.append("worker-start does not pass --spec-file (or still passes --spec): %r" % cmd)
        agent_ref = "${CLAUDE_PLUGIN_ROOT}/" + agent_rel
        if agent_ref not in text:
            out.append("does not point the worker at %s" % agent_ref)
        if "end your turn" not in text or "do not poll" not in text:
            out.append("does not tell the session to end its turn for worker_done and not poll")
        return out

    for name in ("pre-mortem", "post-mortem"):
        agent_rel = "agents/%s.md" % name
        check("%s agent file exists on disk" % agent_rel, os.path.isfile(os.path.join(ROOT, agent_rel)))
    probs = mortem_worker_problems(flow["premortem/references/another-model.md"], "agents/<role>.md")
    check("another-model.md Orca worker launch uses --spec-file, names agents/<role>.md, and ends the turn", not probs, "; ".join(probs))
    recipe_files = sorted(os.path.relpath(os.path.join(b, n), ROOT) for b, _, names in os.walk(os.path.join(ROOT, "skills")) for n in names
                          if n.endswith(".md") and "worker-start" in open(os.path.join(b, n), encoding="utf-8").read())
    check("the Orca recipe is in one file", recipe_files == [os.path.join("skills", "premortem", "references", "another-model.md")], "found in %s" % recipe_files)
    check("control: the recipe in a second file is caught", len(sorted(n for n, t in {"a.md": "worker-start", "b.md": "worker-start"}.items() if "worker-start" in t)) == 2)
    good_worker = ("read ${CLAUDE_PLUGIN_ROOT}/agents/<role>.md; "
                   "`orca orchestration worker-start --agent antigravity --spec-file <file> --json`; "
                   "end your turn and let worker_done wake you (do not poll).")
    check("control: good mortem worker text passes", mortem_worker_problems(good_worker, "agents/<role>.md") == [])
    check("control: worker-start with --spec is caught",
          any("--spec-file" in p for p in mortem_worker_problems(good_worker.replace("--spec-file <file>", '--spec "Run `fwx`"'), "agents/<role>.md")))
    check("control: missing agent file pointer is caught",
          any("agents/<role>.md" in p for p in mortem_worker_problems(good_worker.replace("${CLAUDE_PLUGIN_ROOT}/agents/<role>.md", "brief"), "agents/<role>.md")))
    check("control: missing end-turn / do-not-poll rule is caught",
          any("end its turn" in p for p in mortem_worker_problems(good_worker.replace("end your turn", "wait"), "agents/<role>.md")))

    # Phase 02 lane 4 (D1, D2, D8, D9, D16-D19): the flow after the discuss is two typed commands and a hard stop. Each check below was seen failing on
    # origin/master (neither folder, nor the two playbooks, existed; the model could start the session) and has a control toy.
    def frontmatter_problems(texts_by_name):
        return ["%s" % n for n, t in texts_by_name.items() if "disable-model-invocation: true" not in (t.split("---", 2)[1].splitlines() if t.startswith("---") else [])]
    owner_only = {"premortem": premortem, "execute": skill}
    check("premortem and execute are owner-only (disable-model-invocation: true)", not frontmatter_problems(owner_only), "not owner-only: %s" % frontmatter_problems(owner_only))
    check("control: a command without the flag is caught, one with it is not",
          frontmatter_problems({"premortem": "---\nname: premortem\n---\nx"}) == ["premortem"] and not frontmatter_problems({"premortem": "---\ndisable-model-invocation: true\n---\nx"}))

    def stop_problems(text):
        return ([] if "ends your turn" in text and "/fwx:execute" in text else ["it neither ends the turn nor names /fwx:execute"]) + (
            [] if re.search(r"With `--unattended`[^.]*no stop", text) else ["it does not say there is no stop with `--unattended`"]) + (
            ["it says to go on with no question"] if re.search(r"go on with no question", text) else [])
    check("stop.md ends the turn and names /fwx:execute, and has no stop with --unattended", not stop_problems(stop), "; ".join(stop_problems(stop)))
    good_stop = "It ends your turn; type `/fwx:execute`. With `--unattended` in the arguments there is no stop."
    check("control: a stop that goes on with no question is caught", "it neither ends the turn nor names /fwx:execute" in stop_problems("One status line, then go on with no question.")
          and "it says to go on with no question" in stop_problems("One status line, then go on with no question.") and not stop_problems(good_stop))

    def objections_problems(premortem_text, stop_text):
        return (["premortem/SKILL.md does not say the pre-mortem's objections are not asked"] if "not asked now" not in premortem_text else []) + [
            "stop.md does not show the %s's objections with `Recommended:`" % who for who, w in (("pre-mortem", "`premortem.md`"), ("post-mortem", "`postmortem.md`"))
            if w not in stop_text or "Recommended:" not in stop_text]
    check("the objections are not asked mid-chain and the stop shows both critiques' objections", not objections_problems(premortem, stop), "; ".join(objections_problems(premortem, stop)))
    check("control: a chain that asks, and a stop that shows one critique, are caught",
          len(objections_problems("The owner answers each objection.", "Read `postmortem.md`, Recommended:")) == 2 and not objections_problems("not asked now", "`premortem.md` `postmortem.md` Recommended:"))

    # Phase 02 lane 4 review (A and B). Each check below was seen failing on the texts of the first push of this PR:
    #   FAIL: a false claim found beside the pre-mortem stops the chain before the plan -> step 2 does not read the claim check before step 3, or does not go back to the discuss
    #   FAIL: a resumed step relaunches nothing that is done -> no 'run the status of the step ... first'
    #   FAIL: stage-commands.md says how to go back to the discuss from the stop -> no `/fwx:premortem` with "back to the discuss"
    def claim_gate_problems(text):
        sec = text.split("## 2. Pre-mortem")[-1].split("## 3. Plan")[0] if "## 2. Pre-mortem" in text else ""
        return [w for w in ("claim check", "false, unproven or contradicted", "Back to the discuss", "Otherwise step 3") if w not in sec]
    check("a false claim found beside the pre-mortem stops the chain before the plan", not claim_gate_problems(premortem), "step 2 lacks %s" % claim_gate_problems(premortem))
    check("control: a step 2 that goes straight to the plan is caught",
          len(claim_gate_problems("## 2. Pre-mortem\n- `ok`: step 3.\n## 3. Plan\nclaim check false, unproven or contradicted Back to the discuss")) == 4)

    def resume_problems(text):
        return [] if re.search(r"On a resume, run the status of the step[^.]*first[^.]*`done`[^.]*launch nothing", text) else ["no 'On a resume, run the status of the step ... first: `done` ... launch nothing'"]
    check("a resumed step relaunches nothing that is done", not resume_problems(premortem), "; ".join(resume_problems(premortem)))
    check("control: a recipe that always launches is caught", bool(resume_problems("Steps 2, 3 and 4 launch one agent the same way.")))

    def back_problems(text):
        return [] if "/fwx:premortem" in text and "back to the discuss" in text.lower() and "reentry.md" in text and "refuses" in text else ["no way back to the discuss from the stop"]
    check("stage-commands.md says how to go back to the discuss from the stop", not back_problems(flow["playbooks/stage-commands.md"]), "; ".join(back_problems(flow["playbooks/stage-commands.md"])))
    check("control: a table with no way back is caught", bool(back_problems("| `discuss` | /fwx:discuss |")))

    # The finished-chain table: one row per stage of the session machine, read from data/stages.json so a stage added later fails it, and the finished-chain
    # check built on `fwx plan status`. Both owner commands cite the shared rules.
    import json
    with open(os.path.join(ROOT, "data", "stages.json"), encoding="utf-8") as f:
        machine = json.load(f)["session"]
    machine_stages = sorted(set(machine["transitions"]) | {t for ts in machine["transitions"].values() for t in ts})

    def missing_stages(text):
        return [st for st in machine_stages if "`%s`" % st not in text]
    stage_text = flow["playbooks/stage-commands.md"]
    check("stage-commands.md names every stage of the session machine", len(machine_stages) >= 10 and not missing_stages(stage_text), "missing %s" % missing_stages(stage_text))
    check("control: a table without the phase-review row is caught", missing_stages(stage_text.replace("`phase-review`", "")) == ["phase-review"])

    # A discuss started and not yet frozen has no stage (`stage` null in `fwx phase list --json`); catch-up read it as a stage the table does not list.
    # Seen red on the table before the row (PR 305 review): FAIL: stage-commands.md has a row for a phase with no stage yet -> no row `no stage yet` naming /fwx:discuss
    def no_stage_problems(text):
        return [] if re.search(r"^\|\s*no stage yet[^|\n]*\|[^\n]*/fwx:discuss", text, re.M) else ["no row `no stage yet` naming /fwx:discuss"]
    check("stage-commands.md has a row for a phase with no stage yet", not no_stage_problems(stage_text), "; ".join(no_stage_problems(stage_text)))
    check("control: a table without the no-stage row is caught", no_stage_problems(re.sub(r"^\|\s*no stage yet[^\n]*\n", "", stage_text, flags=re.M)) != [])

    def finished_problems(text):
        return [w for w in ("`fwx plan status <phase folder>`", "chain: finished", "chain: not finished", "/fwx:premortem", "/fwx:execute") if w not in text]
    check("stage-commands.md tells a finished chain with `fwx plan status` and names both commands", not finished_problems(stage_text), "missing %s" % finished_problems(stage_text))
    check("control: a table with no finished-chain check is caught", len(finished_problems("| `discuss` | /fwx:discuss |")) == 5)
    for name, text in owner_only.items():
        check("%s cites playbooks/orchestrating.md" % name, "playbooks/orchestrating.md" in text, "no cite")
    check("control: a command without the cite is caught", "playbooks/orchestrating.md" not in "The owner typed it. Read the rules first.")

    # execute's first check is the finished-chain check, and it knows the three states.
    start = skill[skill.index("## Start"):skill.index("## Close")] if "## Start" in skill and "## Close" in skill else ""

    def start_problems(text):
        return [w for w in ("fwx plan status", "Finished", "Not finished", "`/fwx:premortem` continues it", "`executing` onward") if w not in text]
    check("execute's Start checks that the chain is finished and knows the three states", not start_problems(start), "missing %s" % start_problems(start))
    check("control: a Start that goes straight to the branch is caught", len(start_problems("Make the phase branch and worktree.")) == 5)

    # D8, lane 4 PR 2: execute's SKILL.md maps each stage it owns to the reference file read there. Read from the stage machine, so a stage added later
    # needs a row. Seen red against the real SKILL.md with the `phase-review` row cut (the control below does the same on a copy):
    #   FAIL: execute's stage table names every stage it owns and every file it names exists -> missing ['phase-review']
    OWNED = ("executing", "reviewing", "ui-walk", "phase-review", "closed")

    def execute_table_problems(text):
        rows = [ln.split("|") for ln in text.splitlines() if ln.startswith("|")]
        missing = [s for s in OWNED if not any(len(r) > 1 and "`%s`" % s in r[1] for r in rows)]
        gone = sorted({f for r in rows for f in re.findall(r"references/([a-z-]+\.md)", "|".join(r))
                       if not os.path.isfile(os.path.join(SESSION, "references", f))})
        # each file in a row's Read column opens with a line `Read when the stage is `<stage>``, which must name that row's stage (two swapped rows fail)
        wrong = []
        for r in rows:
            stage = re.findall(r"`([a-z-]+)`", r[1]) if len(r) > 2 else []
            for fn in re.findall(r"references/([a-z-]+\.md)", r[2] if len(r) > 2 else ""):
                p = os.path.join(SESSION, "references", fn)
                head = next((ln for ln in open(p, encoding="utf-8").read().splitlines() if ln.startswith("Read when")), "") if os.path.isfile(p) else ""
                if stage and os.path.isfile(p) and not any("`%s`" % s in head for s in stage):
                    wrong.append("%s is read at %s but its first line says %r" % (fn, "/".join(stage), head[:60]))
        return (["missing %s" % missing] if missing else []) + (["names no file %s" % gone] if gone else []) + (["wrong file for a stage: %s" % "; ".join(wrong)] if wrong else [])
    check("execute's stage table names every stage it owns and every file it names exists", set(OWNED) <= set(machine_stages) and not execute_table_problems(skill),
          "; ".join(execute_table_problems(skill)) or "stage not in the machine")
    # Review of PR 303: factory-return.md still said "Steps 5 to 8 run as written", steps that moved into the stage files. Seen red on the text before the fix:
    #   FAIL: factory-return.md sends a retaken job to the stage files, not to steps of SKILL.md -> still says 'Steps 5 to 8'; does not name ['executing.md', 'ui-walk.md', 'phase-review.md']
    def fr_pointer_problems(text):
        return (["still says 'Steps 5 to 8'"] if re.search(r"Steps? 5 to 8", text) else []) + [
            "does not name %s" % [fn for fn in ("executing.md", "ui-walk.md", "phase-review.md") if fn not in text]] * any(fn not in text for fn in ("executing.md", "ui-walk.md", "phase-review.md"))
    fr_text = texts[os.path.join("references", "factory-return.md")]
    check("factory-return.md sends a retaken job to the stage files, not to steps of SKILL.md", not fr_pointer_problems(fr_text), "; ".join(fr_pointer_problems(fr_text)))
    check("control: the old 'Steps 5 to 8 run as written' is caught", len(fr_pointer_problems("Steps 5 to 8 run as written;")) == 2)
    check("control: a stage table without the phase-review row is caught", execute_table_problems(skill.replace("`phase-review`", "")) == ["missing ['phase-review']"])
    # Review of PR 303: the table passed with two stages mapped to each other's files. Seen red with the executing and ui-walk files swapped in the real table:
    #   FAIL: execute's stage table sends each stage to a file that opens with that stage -> wrong file for a stage: ui-walk.md is read at executing but its first line says 'Read when the stage is `ui-walk`, or ...
    swapped = skill.replace("references/executing.md", "@@").replace("references/ui-walk.md", "references/executing.md").replace("@@", "references/ui-walk.md")
    check("execute's stage table sends each stage to a file that opens with that stage", "wrong file for a stage" not in " ".join(execute_table_problems(skill)),
          "; ".join(execute_table_problems(skill)))
    check("control: a stage table with two files swapped is caught", any("wrong file for a stage" in p for p in execute_table_problems(swapped)), "got %s" % execute_table_problems(swapped))
    check("control: a stage table naming a file that is not there is caught", execute_table_problems(skill.replace("references/ui-walk.md", "references/gone.md")) == ["names no file ['gone.md']"])

    # D14 (lane 6's sentence): a UI screen with no settled prototype blocks the close, unless the owner says it needs none.
    def d14_problems(text):
        return [w for w in ("`## Approved UI`", "demo/settled/", "`none: <screen>: <his words>`", "do not start the chain", "does not waive it") if w not in text]
    check("premortem refuses to close the discussion on a UI screen with no settled prototype", not d14_problems(premortem), "missing %s" % d14_problems(premortem))
    check("control: a close that does not check the prototypes is caught", len(d14_problems("Freeze context.md and go on.")) == 5)

    # controls of the checks above.
    check("control: a cited reference that is not there is caught", set(re.findall(r"references/([a-z-]+\.md)", "see references/gone.md and references/here.md")) - {"here.md"} == {"gone.md"})
    check("control: revert before the question fails", not asks_before_revert("run wave new --revert 1, then ask: revert it?"))
    check("control: question before the revert passes", asks_before_revert("ask: revert it? Then wave new --revert 1"))
    check("control: a command that does not exist is not known", "frobnicate" not in known and "frobnicate" in fwx_commands("run fwx frobnicate now"))


main()
for line in skips:
    print(line)
for line in fails:
    print(line)
print("%d checks looked at, %d failed, %d skipped" % (looked[0], len(fails), len(skips)))
sys.exit(1 if fails else 0)
