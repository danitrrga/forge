# Context: 20-github-issues

## Intent
Owner (2026-12-17): "maybe we will also consider in the future use github issues instead of linear (since it doesnt give any real advantage right? correct me if im wrong pls" and "pls also create the context to discuss the phase in which i migrate from linear to github issues okey? should be phase 20."

Answer recorded in session (in response to "correct me if im wrong"): mostly right — Linear gives only two concrete things GitHub Issues lacks natively: (1) **private issues anchored to public repos** (so internal agent/machine defects don't leak publicly), and (2) **one fast cross-repo UI** across `forge`, `fwx`, `project-p`, and `project-a`. Recommendation accepted for now: keep Linear through Phase 14 and Heal 16 to avoid mid-heal migration churn, then weigh the full trade-off in this phase.

Why this came up during Heal 16 triage:
- Linear's free plan caps non-archived issues (active + closed) at 250 (already hit once in heal 08; now **93** live open in `forge` alone after closing 21 dead tickets + Phase 14 closing `DTC-396`, all sitting in `Backlog` at priority 0 with zero cycles or roadmaps used).
- Keeping Linear requires an extra secret (`LINEAR_API_KEY`, absent in Antigravity shells today), extra MCP config (`linear-forge` per project), and a 645-line custom GraphQL client (`lib/fwx/linear.py`, with its own 100-issue pagination limit), whereas every project and agent already uses GitHub (`gh` CLI, PRs, Actions, `Review gate`).
- Public contributors to `forge` and `fwx` cannot see or file issues in a private Linear workspace.

## What success means
fwx holds no tracker client, and no agent needs a Linear key, server or command to work on forge or fwx. The prompts, code and documents say what is true: issues of forge and fwx are in GitHub, each in its own repository. What an agent sees outside its task still reaches the session, and the session, not a worker, files it. No personal data, credential, name of another project or unfixed security weakness reaches a public issue, a public pull request body or a committed `.apex/` file. A project that keeps its issues in Linear still runs every fwx step, with its findings in the part report. Less code than before, counted over the two repositories together.

Two lists end the phase and go to the owner directly, never into `.apex/`: the open Linear issues of forge and fwx (public or private, the text to publish, what to drop), and everything that still reads the Linear key. Nothing is created in bulk, closed in bulk or removed before the owner answers. The fwx pull request says that it is merged after that answer, so the backlog does not go out of sight in between.

## Decisions
- The phase is run without a round with the owner, and what the lead decides goes under Assumptions. Owner: "Let's try to settle Phase 20 also. I think that can be run autonomously. It's not really needed for me."
- The Linear key stays as it is until the phase is done; then the owner deletes it. The phase ends with a checked list of everything that still reads it, in every project with fwx, forge or a Linear server, those outside the phase included, and changes nothing in them; the list goes to the owner directly, not into `.apex/`. Owner: "lets wait until we can delete with no problems".

## Assumptions
- The move is worth it, in its smallest form. Two trackers are already in use: forge took about 40 GitHub issues in three days (36 closed) while every open Linear issue sits in Backlog. Of Linear's two advantages, private issues fit a private repository, and `gh search issues --owner <owner> --state open` or a saved view on github.com/issues is the one view across repositories.
- fwx gets no GitHub client in place of the Linear one. `lib/fwx/linear.py`, `commands/linear.py`, `data/linear/`, their tests, routes, configuration keys, permission rules and the setup step in `forge-plugin.json` are deleted, and with them the Linear half of `tags sync` and `tags label --issue`; `severity` and `SEV` move to `commands/tags.py`, which still labels pull requests with them. An agent that reads or writes issues runs `gh issue` itself. Passed over: a `fwx issue` wrapper over `gh`, and a switch that keeps both trackers.
- The key's row in `forge-plugin.json` goes with the client. The next sync then takes the variable out of the sessions of every project with fwx; the key itself, in Linear and in the owner's credentials, is not touched. The checked list of its readers is made before that merge, and says for each project how its findings are filed afterwards.
- Gate 1, who files: an executor never files an issue. It reports `outside` items in the same shape as the reviewer, without `issue` and `issue_error`. The session that leads the phase reads them, writes the text itself and files only what it judges real and worth doing; the rest stays a line of the part report. Items of an attempt that did not merge are in its report in the run's folder but nothing shows them to the session today: the facts of the part list them too, by the smallest change the plan finds. A workflow that opens an issue with a fixed text, such as a failed nightly run, is not an agent filing.
- The text check: before the session publishes an issue text, title included, the check that the project names reads it; where a project names none, the session says the text was not checked. For forge and fwx it is `forge lint` with a mode for issue text, which reads the lines that start with `#` (the commit-message mode skips them), does not flag a bare date (as the lint already does for the documents), and fails when the private list is not there. Trace: two of forge's first 42 public issues held personal data until they were edited on 2026-12-21. No hook on `gh issue create`: the second opinion asked for one, but a word-matching hook has known ways round it and the check has not been tried yet; it is added if an issue leaks after the rule exists.
- Gate 2, where a finding goes: an engine defect or idea in the public repository it is about, forge or fwx; anything about one machine, a person, a credential, another project, or a security weakness that is not fixed yet, in the private stack repository. In doubt, private: a private issue can be written again in public, never the other way. The same line holds for a public pull request body and for a `filed:` entry of a stage row: there a private finding is only counted, with no place, text or fix, and the report given in the chat is whole.
- Gate 3, the key: `fwx phase new --issue` accepts `42`, `#42` and `VIT-42`; the folder number is the number in the key, as today. The `filed:` entry of a stage row accepts the same and `owner/repo#42`. Team mode reads only the number and contacts no tracker, so a team on Linear changes nothing. If the phase grows, the `--issue` half is the first thing cut.
- Gate 4, repeats: no marker and no client-made id. One session files, and it lists the open issues first (`gh issue list --state open --limit 200`, which without a label filter does not go through search), which also finds a duplicate in other words. A repeat that slips through is closed with `gh issue close --duplicate-of`.
- Gate 5, labels: an issue needs none, and the session sets none, as `skills/execute/SKILL.md` already says. No label is created in any repository by this phase. An issue that waits for a phase says it in its title, `[v2/14]` or `[to place]`, as the titles do today. The list of what waits for the owner in `fwx discuss --json` goes: no prompt reads it and nothing sets its labels.
- `skills/factory-issue` and the factory's return only change their words, to `gh issue create`, with the `factory` label made when it is missing. The heal v2/02 weighs deleting the unused factory plane: if that lands first, there is nothing to reword.
- Other projects get no change to their files, and three things change for them: `fwx linear`, its two permission rules and the variable go. Their findings reach the part report, and a session files them with whatever its own instructions name. A `linear_project` or `linear_key` left in a project file is accepted and ignored; `forge/lib.py` keeps the fields.
- The stack's `config/AGENT-SYSTEM.md` tells the agents of every project to file a forge problem in Linear. It changes in a pull request of the stack, worded so that an agent that may not open an issue tells the owner. ADR 0013 gets a successor that keeps its rule that an issue is never deleted.
- The Linear server entries and the Linear projects are retired by the owner after the move too, not by this phase.
- Two parts: forge's lint mode first, because fwx's prompts name it; then fwx, with forge's and the stack's remaining lines after it. Forge's pull request 512 and fwx's pull request 18 touch some of the same files: the plan starts from the heads that exist and names the files that can conflict. Nothing under fwx's `orca/` changes.
- No UI: a tracker and command line change.

## Surfaces
security

## Approved UI
none: no screen, component or flow is touched.

## Research
- `research/context-area-map.md`: every caller of the Linear client in both repositories, what is really lost, the key grammar, the size of the deletion.
- `research/context-github-facts.md`: what `gh issue` does, privacy, limits, what the personal-data lint covers, who files issues in the projects fwx borrows from.
- `research/context-whole-project.md`: the rules and documents that name Linear, the projects that have fwx, the case against the move.
- `research/council-r1-gemini.md`: the second opinion of another model family, asked blind, and what was taken from it.
- `research/claim-check.md`: each claim of this file against the code, and what the change touches that it did not name.
