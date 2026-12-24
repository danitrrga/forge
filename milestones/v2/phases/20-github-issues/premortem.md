---
{"verdict": "objections", "size_tag": "normal", "parts": 2, "round": 1}
---
## Verdict
objections: the phase is the right one and its small form fits the owner's words, but one assumption undoes the owner's decision about the key, private findings can still reach a public page by another door, and the open Linear issues are left out of sight.

## Failure reasons
1. **Deleting the manifest row takes the key away before the owner said.** The decision is that the key "stays as it is until the phase is done" and that nothing changes in the projects that read it. The second assumption deletes "the key in `forge-plugin.json`". That row is how forge puts `LINEAR_API_KEY` in the environment of every project with fwx, so the next sync takes it out of all of them. / evidence: the Linear key decision against that assumption, and `with_env` in `forge/plugins.py`.
   Plan: leave the `env` row until the owner has the list and deletes the key, then remove both together. If the row must go with the client, make the list first, and name each project that reads the variable by some other way than `fwx linear`.
2. **A private finding leaks through the part report.** Gate 2 sends an unfixed weakness, or anything about a machine or another project, to the private repository. Gate 1 keeps every other item as "a line of the part report", and that report becomes the body of a public pull request: its `Outside` section prints where, what and the fix of every item. The success criterion protects only "a public issue". / evidence: Gates 1 and 2, against `templates/phase/report.md` (`## Outside`) and step 1 of `skills/execute/references/closing.md` in fwx.
   Plan: the Gate 2 rule covers the pull request body and the `filed:` stage row too (`audit.tsv` is public). There a private item is a count, with no place, text or fix. The report pasted to the owner in the chat stays whole.
3. **The dry-run list can be the leak.** "The move of the open Linear issues is a dry-run list" does not say where the list lives, and this phase folder is public. The open issues include at least three weaknesses not fixed yet, and others about one machine, a credential or another project. / evidence: that sentence of the success section, against `.apex/.gitignore`, which does not cover this folder, and the 69 open issues read with `fwx linear list --open --json`.
   Plan: treat it as the decision already treats the list of what reads the key: straight to the owner, not into `.apex/`. Only its counts appear here.
4. **After the merge, most of the open work is invisible.** "Issues of forge and fwx live in GitHub" is false at the close: the client is deleted, but the move waits for the owner's go. `gh issue list` would show 5 open issues while 69 sit in Linear, so Gate 4's search for repeats and the pre-mortem's check both miss them. Two open heals also use those Linear keys as their backlog. / evidence: the success section and Gate 4, against both issue lists and the `Extent` of the two `01-engine-backlog` heals.
   Plan: make the list with `fwx linear list` before the task that deletes it, and as late as possible, since the heals are closing entries. Ask for the owner's go before the fwx pull request merges. If he has not answered, forge's Linear server stays the way to read them, and the prompts say so until the move.
5. **The lint would stop most of the existing issues, mainly for dates.** Run on the 69 open issues, `forge lint --message` finds a private-list hit in 50, and that mode skips lines that start with `#`. More than half of the hits are plain dates. "2 of forge's 42 public issues fail" suggests a rare event; for this backlog it is the normal case, and a session that meets the refusal each time will learn to go round it. / evidence: the "Before a text goes to a public repository" assumption, against that run.
   Plan: decide in the plan whether the issue mode exempts date patterns, as the lint already does for dated documents. The move rewrites or drops issues, it does not copy them.
6. **fwx has no "project's own check".** The assumption names forge's only. No personal-data check was found in fwx's workflows, guide or contributor text, yet fwx is public and will receive issues. / evidence: the same assumption, against a search of fwx's `.github/`, `docs/`, `CONTRIBUTING.md` and `README.md`.
   Plan: for fwx's issues the session runs forge's lint, which reads any file. fwx's prompts say "the check the project names" and, where there is none, that the text was not checked.
7. **Gate 5's labels do not exist where they are needed.** It says the severity and area labels are "already" on GitHub. That is true of forge; fwx's repository has none. No repository has a `factory` label, and `gh issue create --label` fails on a missing one, so `skills/factory-issue` would not "keep working". / evidence: Gate 5 and the `factory-issue` assumption, against `gh label list` on the three repositories and `research/context-github-facts.md`, section 1.
   Plan: run the GitHub half of `fwx tags sync --apply` for fwx, and have the factory skill create its label or file without it.
   DTC-184 overlaps: the owner asked there for one set of tags on issues from their creation. The plan says what this phase settles of it and narrows or closes the rest.
8. **Other projects lose their filing, and nobody told the owner.** "Other projects are not changed" is contradicted by the lines after it: they lose `fwx linear`. One other project names a Linear project in its file. "Whatever its own instructions name" was never checked, so there the findings may end in part reports nobody files. / evidence: that assumption, against section 3 and `Unproven` of `research/context-whole-project.md`.
   Plan: no second client. The list of what reads the key already goes through every project: add to it where each one's findings go afterwards, and give it to the owner before the merge.
9. **A rule outside both repositories still says Linear.** The stack's `config/AGENT-SYSTEM.md` tells the agents of every project to file a forge problem in Linear, and no decision line names it. Five project files deny `gh issue create`, so replacing the word alone gives those agents an order they cannot follow. / evidence: "every place in the prompts, code and documents", against that file's `Invariants` and those deny rules.
   Plan: include that line in the work (the stack has its own pull request) and word it as "tell the owner, or open an issue where you may". ADR 0013 gets a successor that keeps its rule that an issue is never deleted.
10. **"Less code than before in both repositories" may fail in forge.** The research estimates 85 lines removed and 47 added there, and leaves out the new lint mode, its tests and the new ADR. / evidence: that criterion, against section 6 of `research/context-area-map.md`.
   Plan: hold the criterion for the two repositories together. The lint mode is worth its lines.

## Size
normal, 2 parts: fwx, then forge with the stack's lines. About five tasks in fwx (delete the client, the `outside` items, the key forms, labels, prompts and guide) and four in forge (the lint mode, the generator fields, the documents and ADR, the two lists for the owner).

forge's lint mode has to be in place before fwx's prompts tell a session to use it, so that task lands first. PR 512 changes `forge/plugins.py`, `forge/lib.py` and `examples/forge.json`, and the open fwx heal works in the wave code this phase edits: start from a head that has them, or agree on the files.

If it grows, cut the key forms of Gate 3 first: only team mode requires `--issue`, and no project uses team mode. The `filed:` entry still has to read `#42`.

## Unproven
- `context.md` gained the decision about the Linear key while this was being written. It was read again and this file follows it.
- Which projects read `LINEAR_API_KEY` by a way other than `fwx linear`: not searched. The three Linear servers in the registry are plain addresses that do not name it.
- The owner's words were read only as `context.md` and `milestone.md` quote them, not in the original messages.
- How many of the 69 open issues belong in the private repository: they were searched by pattern, not read one by one. "Private issues are few" is therefore not shown.
- That fwx's remaining tests pass once the client is gone: nothing was deleted or run.
- That `gh issue create` fails on a missing label: taken from the research, which read the source. No issue was created to try it.
