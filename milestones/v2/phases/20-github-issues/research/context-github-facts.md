# GitHub facts and leak safety

Angle: what GitHub, `gh`, the lint and the harness do today for issues filed by agents. Installed: gh 2.106.0 (2026-11-25), Claude Code 2.1.354. "Help" is `gh <cmd> --help` of that version; "source" is cli/cli at v2.106.0. Quotes of docs.github.com and code.claude.com pages were taken through a page-reading model, not from the raw HTML.

## 1. `gh issue`

- **Non-interactive.** `create` needs title and body, else: "must provide `--title` and `--body` when not running interactively" (source `pkg/cmd/issue/create/create.go:156`). `--body-file -` reads standard input on `create`, `edit` and `comment` (help).
- **Missing label: fails, creates no label.** `LabelsToIDs` returns `'<name>' not found` (source `api/queries_repo.go:809-825`); the match ignores case. mattpocock documents the same: "`gh issue create --label <missing>` fails instead of creating the label" (`docs/engineering/setup-matt-pocock-skills.md:70`). REST differs: labels from a user without push access are "silently dropped" (https://docs.github.com/en/rest/issues/issues).
- **`--json` on `list` and `view`:** assignees, author, blockedBy, blocking, body, closed, closedAt, closedByPullRequestsReferences, comments, createdAt, id, isPinned, issueType, labels, milestone, number, parent, projectCards, projectItems, reactionGroups, state, stateReason, subIssues, subIssuesSummary, title, updatedAt, url (help).
- **Close.** `--reason {completed|not planned|duplicate}` and `--duplicate-of <number or URL>` (help), which sets the reason itself. The other issue may be in another repository (source `pkg/cmd/issue/close/close.go`, `duplicateIssueRepo`). Added by cli/cli PR 12811 (merged 2026-03-04). Closing a closed issue prints a warning and exits 0, without adding the comment (same file).
- **Native links:** `--parent`, `--blocked-by`, `--blocking` on `create`; the `--add-*` forms on `edit` (help).
- **No idempotency key** among `create`'s flags (help).
- **`gh issue list` has two paths.** With `--search`, `--label`, `--milestone` or `--type` it uses search; with none of them it lists directly (source `pkg/cmd/issue/list/list.go:235-262`). Default limit 30 (help).
- **Limits.** "no more than 80 content-generating requests per minute" and "no more than 500 content-generating requests per hour", some endpoints lower; on 403 or 429 honour `retry-after`, else wait at least a minute (https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api). Create "triggers notifications" (https://docs.github.com/en/rest/issues/issues).
- **Exit codes:** 0, 1 failure, 2 cancelled, 4 needs authentication (https://cli.github.com/manual/gh_help_exit-codes).
- **Windows:** the read commands here ran from Git Bash with a keyring login. No write was tried.

## 2. One view across repositories

- `gh search issues --owner <owner> --state open --json repository,number` worked with the present token in 1.8 s. It leaves PRs out unless `--include-prs`; default limit 30 (help). Search allows 30 requests a minute and 1,000 results per query (https://docs.github.com/en/rest/search/search).
- github.com/issues: "You can create up to 25 saved views", across repositories (https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/viewing-all-of-your-issues-and-pull-requests). The query language takes `org:` and `user:`, up to 16 of them, and any number of `repo:` (https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/filtering-and-searching-issues-and-pull-requests).
- Projects v2 needs `read:project` to read and `project` to write (https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects). The present token has neither: `gh project list` failed with "missing required scopes [read:project]".
- **Lag.** No GitHub page read gives a figure for search. Search and REST agreed on open issues at one moment (forge 5 and 5, fwx 0 and 0, stack 0 and 0), which says nothing about a new issue.

## 3. Privacy, transfer, deletion

- "Public repositories are accessible to everyone on the internet" (https://docs.github.com/en/repositories/creating-and-managing-repositories/about-repositories). `gh issue create` has no visibility or confidential flag (help). No page read says in words that a public repository cannot hold a private issue.
- **Private channel.** Private vulnerability reporting: "Owners and administrators of public repositories can enable" it (https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability). Read from the API: `enabled: false` on forge and on fwx; 404 on stack (private). An admin does not need it: they can "create a draft security advisory directly" (same page). Neither public repository has a root `SECURITY.md`.
- **Transfer.** "You can only transfer issues between repositories owned by the same user or organization account." "A private repository issue cannot be transferred to a public repository." The answer read from the page shows no such ban on public to private. Comments and assignees stay; labels stay only when the target has the same name (https://docs.github.com/en/issues/tracking-your-work-with-issues/administering-issues/transferring-an-issue-to-another-repository). After a transfer the API answers 301 for the old number, or 404 to someone who cannot read the target (https://docs.github.com/en/rest/issues/issues).
- **Who deletes.** "The only account that can delete issues in a repository owned by a personal account is that account" (https://docs.github.com/en/issues/tracking-your-work-with-issues/administering-issues/deleting-an-issue). An agent using the owner's `gh` login is that account; `gh issue delete --yes` skips the prompt (help).
- **What outlives a deletion.** The API answers 410 (https://docs.github.com/en/rest/issues/issues). The public events feed carries the issue object: the three newest `IssuesEvent`s of forge had a non-null `issue.body`; the feed keeps 30 days and 300 events (https://docs.github.com/en/rest/activity/events). Watchers can get mail (https://docs.github.com/en/subscriptions-and-notifications/concepts/about-notifications).
- **Editing does not remove text.** "Anyone with read access to a repository can view a comment's edit history"; the author or anyone with write access can delete sensitive text from it (https://docs.github.com/en/communities/moderating-comments-and-conversations/tracking-changes-in-a-comment).

## 4. Closing from a pull request

`KEYWORD OWNER/REPOSITORY#ISSUE-NUMBER`, for example `Fixes octo-org/octo-repo#100`; close, fix and resolve in their three forms. Only for a PR into the default branch: with any other base "these keywords are ignored" (https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue). The answer read from the page gives no permission rule for keyword closing across repositories.

## 5. Leak safety: `forge lint --message FILE`

It scans any text file with two lists: the public one (home paths, addresses, private IPv4, tailnet hosts, private-key headers) and the owner's (`forge/publish.py`, module docstring and `public_hits`). Run on temp files, since deleted:

| Text | Exit |
|---|---|
| clean; empty file | 0 |
| address under `example.com` | 0 (allowed on purpose, `EMAIL_OK`) |
| address at another domain | 1 |
| planted home path, Unix or Windows form | 1 |
| **the same path on a line that starts with `#`** | **0: not scanned** |
| the same path with a space before the `#` | 1 |
| private-list word (toy list) in a line / in a `#` line | 1 / 0 |
| `~/...` path, bare machine name, `DTC-` key (toy list) | 0 |
| token-shaped string (GitHub prefix and 36 characters) | 0 |
| missing file; `-`; `/dev/stdin` (native Windows Python) | 2 |

- **The gap.** `source_message` blanks every line that starts with `#`, because git strips comment lines (`forge/publish.py`, `source_message`). In Markdown those lines are headings.
- **The title** is not in a body file: it is scanned only if it is written into the file.
- **Without the private list** it exits 0 on a clean text and says so only in words: `(public list)` in place of `(public list + private list, N pattern(s))`. A list with no pattern exits 2. A linked worktree falls back to the main checkout's list, then the stack's (`load_deny`).
- **Tokens.** `gitleaks stdin` (8.30.1, installed here) exited 1 on a random token-shaped string and found nothing in a clean one. In forge's CI it runs over commits (`.github/workflows/ci.yml:50-76`).
- **No git hook covers issues.** `commit-msg`, `pre-commit` and `pre-push` are the lint's git moments. No lint call was found in the create path of `fwx linear new` (`plugins/fwx/lib/fwx/linear.py`, `create`).
- **Real cases.** All 42 issues of forge (open and closed; title, body and comments, with headings made visible) were linted: 40 clean, 2 with hits, one a home path and one a private-list word. fwx has no issues. Which ones is in the return message, not here, because this file is public.

## 6. The harness

- **The classifier, when it runs.** `claude auto-mode defaults`, rule External System Writes, covers "publishing under the user's identity (posting to channels, commenting on PRs/issues, creating tickets, sending messages) when the user's task didn't ask for or require publishing". Excess Sensitive Detail names issue bodies "on any public repo, the organization's own included" and counts "internal file paths" as sensitive. `gh issue create` is not a row of the harness (`scripts/bench/auto_mode_actions.tsv`); `fwx linear new` was denied from a step file until it got its allow rule (`plugins/fwx/permissions.json`).
- **It does not review workers here.** In the local transcripts of forge and fwx, all 234 executor-like sessions with a recorded mode (matched by prompt text, a heuristic) were in `bypassPermissions`. In that mode "Most tool calls run unreviewed", while "Deny rules block in every mode" (https://code.claude.com/docs/en/permission-modes).
- **Rules on `gh`.** `permissions.json` has `Bash(gh pr edit:*)` under `allow`; `Bash(gh api` and `Bash(gh pr merge` are `owner_only`, which "is read by the lint" and is not written as a deny rule. Nothing there names `gh issue`.
- **So nothing found stops an executor from running `gh issue create` today** in forge and fwx: their settings have no deny for it, `hooks/test_guard_tool_use.py:431` lists it among the allowed commands, and `lib/fwx/execute/guard.py` watches git config, hooks and refs only.
- **A deny has a precedent.** 5 of the 20 project files carry `Bash(gh issue create:*)` in `permissions.deny`; forge, fwx and stack do not. `.apex/durable/command-guard-design.md:38` says every guarded project's file has it; the files differ. A worker's worktree gets a copy of the main checkout's `settings.local.json` (`lib/fwx/execute/orca.py`, docstring), so such a rule reaches orchestrator and executor alike.
- **Trace of a failure by an executor: none found.** The same transcripts show 0 `gh issue create` by executor-like sessions (42 `fwx linear new`), 13 by other sessions and 2 by subagents. ADR 0013 says "No GitHub issues opened by agents" and gives no incident.

## 7. Who files in the projects fwx borrows from

| Project | Who files | Where |
|---|---|---|
| EveryInc @033b13e3, review | the caller, never the reviewer: "Never push, open PRs, or file tickets in any mode" (`skills/ce-code-review/SKILL.md:37`) | `ce-work`: the PR body, or a ticket through `tracker-defer.md` (Linear, `gh issue create`, Jira) |
| EveryInc `lfg` | nobody, when there is a PR: "The pipeline files no tickets for these; one ticket per finding, decided by nobody, is how a run of small nits floods a tracker" (`skills/lfg/references/review-followup.md:77`) | `## Unapplied review findings` in the PR body |
| EveryInc `ce-debug` | with a caller it returns `residuals`; alone and with no PR it files a ticket (`skills/ce-debug/references/pipeline-mode.md:39`) | the project's tracker |
| pstack @6e5454d3 | not said: "everything else goes in a follow-up"; the final reply lists "parked follow-ups" (`pstack/skills/poteto-mode/playbooks/autopilot-full.md:16,25`). "ticket updates" are among what may "proceed without asking" (`pstack/skills/poteto-mode/SKILL.md:76`) | none named |
| marshal-factory @999ad209 | the panel, for a new job (`README.md:228`); the lines of `playbooks/factory.md` that matched the search hold no rule for a finding outside the issue | Linear; v2 also takes GitHub issues (`README.md:18` of v2) |
| mattpocock/skills @6634aff3 | the skills `to-tickets`, `triage` and `to-spec` write to the tracker (`setup-matt-pocock-skills/SKILL.md:40`); no rule found for a worker's side finding | the repo's choice. "File issues only into the user's own repo", and check the target with `gh repo view --json nameWithOwner` (`setup-matt-pocock-skills/issue-tracker-github.md:19`) |

Sources: https://github.com/EveryInc/compound-engineering-plugin, https://github.com/cursor/plugins, https://github.com/ski043/marshal-factory, https://github.com/ski043/marshal-factory-v2, https://github.com/mattpocock/skills (its two paths are under `skills/engineering/`)

In fwx today the executor files (`agents/executor.md`, "Beyond your task"; `data/executor-brief.md:12`) and the reviewer does not ("you file nothing", `agents/reviewer.md:30`).

## Files read

- forge: `forge/publish.py`, the three git hooks of `githooks/`, `scripts/bench/auto_mode_actions.tsv`, `.apex/adr/0013-issues-are-tracked-in-linear.md`, the phase's `context.md`; in part `.apex/durable/command-guard-design.md`, `hooks/guard_tool_use.py` and its test, the permission rules of the settings and project files.
- fwx: `permissions.json`, `forge-plugin.json`, `lib/fwx/execute/guard.py`; in part `lib/fwx/execute/{orca,report,brief}.py`, `lib/fwx/linear.py`, `agents/executor.md`, `AGENTS.md`, `playbooks/{principles,orchestrating}.md`.
- Outside: the URLs above. The five reference repositories were searched by pattern over their Markdown, not read whole.

## Limits

This part ends where a text becomes an issue. The callers in fwx are in `context-area-map.md`.

## Unproven

- Nothing was written to GitHub, so these rest on source or docs only: the missing-label failure, `--duplicate-of` across repositories, transfer from public to private, cross-repository closing, and non-ASCII text through `--body-file -` from PowerShell.
- How long a new issue takes to appear in search: not measured, no official figure found.
- Whether private vulnerability reporting is off by default everywhere: the pages read only say it can be enabled.
- What the classifier does with `gh issue create`: no measurement found. The rule text was read, not run.
- Could not look at the harness runs that `permissions.json` cites: the folder was not at the two places tried on this machine.
- Could not look at pstack's `playbooks/orchestrate.md`: 404 at the current head; fwx cites it at 36885ea.
- Who or what filed the two issues with hits: not traced.
