# Context: 20-github-issues

## Intent
Owner (2026-12-17): "maybe we will also consider in the future use github issues instead of linear (since it doesnt give any real advantage right? correct me if im wrong pls" and "pls also create the context to discuss the phase in which i migrate from linear to github issues okey? should be phase 20."

Answer recorded in session (in response to "correct me if im wrong"): mostly right — Linear gives only two concrete things GitHub Issues lacks natively: (1) **private issues anchored to public repos** (so internal agent/machine defects don't leak publicly), and (2) **one fast cross-repo UI** across `forge`, `fwx`, `project-p`, and `project-a`. Recommendation accepted for now: keep Linear through Phase 14 and Heal 16 to avoid mid-heal migration churn, then weigh the full trade-off in this phase.

Why this came up during Heal 16 triage:
- Linear's free plan caps non-archived issues (active + closed) at 250 (already hit once in heal 08; now **93** live open in `forge` alone after closing 21 dead tickets + Phase 14 closing `DTC-396`, all sitting in `Backlog` at priority 0 with zero cycles or roadmaps used).
- Keeping Linear requires an extra secret (`LINEAR_API_KEY`, absent in Antigravity shells today), extra MCP config (`linear-forge` per project), and a 645-line custom GraphQL client (`lib/fwx/linear.py`, with its own 100-issue pagination limit), whereas every project and agent already uses GitHub (`gh` CLI, PRs, Actions, `Review gate`).
- Public contributors to `forge` and `fwx` cannot see or file issues in a private Linear workspace.

## What success means
Before freezing this context in `/fwx:discuss v2 --phase 20`: clarify whether replacing Linear with GitHub Issues eliminates the secret/MCP/250-cap overhead cleanly while preserving private-data safety on public repos, idempotent CLI/worker operations, cross-repo visibility, and `fwx` issue filing/reading (`fwx discuss`, `fwx tags`, `fwx phase new --issue`, executor `outside` filing).

## Open Design Gates (Proposals — Not Decided Yet; Resolve in `/fwx:discuss v2 --phase 20`)
Seeded as Phase `v2/20` (`20-github-issues`), leaving `audit.tsv` at stage null so `/fwx:discuss v2 --phase 20` starts fresh after Phase 14 / Heal 16:
1. **Autonomous executor `outside` public-leak safety (`brief.py:222-226`, `report.py:103-105`, `executor.md`):** Today executors run `fwx linear new` autonomously mid-wave with no human check and no personal-data lint. *Options for public GitHub repos (`danitrrga/forge`, `danitrrga/fwx`):* mandatory private-list lint pre-check vs. routing internal issues to a private triage repo (`danitrrga/stack`) vs. report-only (`outside`) in public repos with owner triage.
2. **Public vs. private issue split & `fwx` repo split:** *Question:* should personal/machine/credential issues (`DTC-130`-style, `DTC-36` home-server) move to `danitrrga/stack` and `fwx` issues (currently inside `forge`'s Linear project via `linear_project: "forge"`) move to `danitrrga/fwx`?
3. **Issue ID grammar & team phase numbering:** *Question:* how should hardcoded Linear `LETTERS-NUMBER` regexes (`[A-Z][A-Z0-9]*-\d+`) across `state.py:43,251-252,702-703,733` (`fwx phase new --issue` + numeric phase folder derivation), `report.py:41`, `commands/wave.py:254`, and `layout.py:4` adapt to `#N` / `owner/repo#N`?
4. **GitHub API semantics gaps (`linear.py:57-59,108-114,419,462-475,486-580`):** *Options:* use HTML idempotency markers (`<!-- fwx-id:<hash> -->`) checked via REST list (NOT lagged GitHub Search API) in place of Linear's client-UUID `comment_id`, handle single-valued `sev:*` / `phase:*` flat labels client-side, and map duplicate linking to GitHub close reasons (`duplicate` / `not_planned`) + comment.
5. **Cross-repo visibility, authority prose, & retirement:** *Questions:* per-repo `gh issue` vs. optional GitHub Project v2 view; handling open `DTC-*` issues, `ADR 0013`, `AGENTS.md` / `AGENTS.local.md` phase-authority wording ("file a Linear issue"), `linear-forge` MCP, and `LINEAR_API_KEY`.

## Assumptions
- `Surfaces: security` is listed because the phase drops `LINEAR_API_KEY` from project environments and introduces a public/private issue boundary where personal data (`forge lint`) must never leak into public GitHub Issues.
- No UI prototype is needed (`Approved UI` marked `none`) unless the discussion later adds a custom GitHub Project or dashboard view.

## Surfaces
security

## Approved UI
none: no UI surface (CLI/tracker workflow change; confirm in `/fwx:discuss v2 --phase 20`).

## Research
- Full cross-repo migration surface to map in `/fwx:discuss v2 --phase 20`:
  - **`danitrrga/fwx` repository (nested at `forge/plugins/fwx`, git-ignored by `forge`):** `lib/fwx/linear.py` (645 lines), `commands/linear.py`, `commands/discuss.py:47-96` (`waiting` age grouping via `linear.WAITING` + `updatedAt`), `execute/close.py:319` (`tags label --issue`), `execute/facts.py:56-71`, `skills/factory-issue/SKILL.md:20-25`, `permissions.json:6,14,69` (`Bash(gh api` is `owner_only` today — any replacement `fwx issue ...` needs measured allow rules), `forge-plugin.json:11-17` (`setup: ["python3 <PLUGIN>/bin/fwx linear project ensure <PROJECT>"]`, `LINEAR_API_KEY`), `AGENTS.md`.
  - **`forge` engine & stack:** `scripts/bench/auto_mode_actions.tsv:9-11` (rows O5–O7), `scripts/bench/measure_login.py:49`, `forge/lib.py:424-428,465` (`linear_project`, `linear_key` in `PROJECT_FIELDS` / `SHARED_FIELDS`), `forge/plugins.py:330-339,374` (`document()`), `forge/new.py:806` (`Linear` section + `setup`), `examples/forge.json`, `~/forge/config/mcp-registry.json` (`linear-forge`), `AGENTS.md` / `AGENTS.local.md`, and `.apex/adr/0013-issues-are-tracked-in-linear.md`.
  - **Pre-export scrub:** Inventory open `DTC-*` issues for private machine paths/credentials before any migration to public GitHub Issues, and verify `gh issue` non-interactive auth, label creation, and rate limits on Windows and Linux CI/workers.
- **Heal 16 trace & red-team sources:** See `../../heal/16-dev-chain-friction/research/council-r2-gemini-redteam.md` (Probe 4: 7 code-level Linear couplings across `fwx` and `forge`) and `../../heal/16-dev-chain-friction/research/trace-t4-backlog-hygiene-and-linear.md` (Cluster C2 + Section 4: `fwx linear` 100-cap pagination & label/title parity findings).
