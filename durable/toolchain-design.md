# Third-party tools and versions: mise installs, plasma declares, locks and updates

Written 2026-10-22, after a mise update wiped plasma's global packages for the second time (first
2026-10-09). Status (section 8 is current; sections 1, 5 and 10 are the 2026-10-22 snapshot the plan was made from):
the owner approved the plan on 2026-10-22 (section 9); steps 1 to 7 are done; step 6 (`plasma update`) landed with PR 214 on
2026-11-23. Section 10 is the handoff of 2026-10-22.

## 1. Inventory, by shape

Measured on this machine today; "plasma checks" means a row of `plasma doctor`.

| Shape | What | Installed by | Pinned | Plasma checks | Updated by |
|---|---|---|---|---|---|
| A. npm global CLI | pnpm, neonctl, mcporter, @jackwener/opencli, @greirson/mcp-todoist, hindsight-control-plane, ccstatusline | `npm install -g` into the current node's prefix | `config/toolchain.json` | yes, `npm root -g` | nobody |
| C. pip library imported by plain `python3` | PyYAML, google-api-python-client, google-auth-oauthlib, requests, pillow | `pip install` into the current python | toolchain.json | yes | nobody |
| D. pip CLI | yt-dlp (also git-filter-repo, slopcheck in the same python, unpinned) | same | yt-dlp only | yes | nobody |
| E. uv tools | agent-reach, twitter-cli (plasma's agent-reach skill needs them); gallery-dl, litellm, manim, ngtui, piper-tts (The owner's own) | `uv tool install` | no | no | nobody |
| F. mise tools | node, python, claude, codex, gh, bun, gemini, copilot, crush, opencode, pi, tinytex, npm:playwright, all `latest` in `~/.config/mise/config.toml`; lefthook, gitleaks, actionlint, zizmor, shellcheck, pnpm, supabase installed on demand through `mise x tool@ver` | mise | per-use in repo-kit docs | no | `mise upgrade`, by hand |
| G. vendored skills | 9 outside skills (NOTICE.md: repo + commit, byte-identical); skill-creator by the vendored distribution decision (#563, 2026-09-09) | copied into `skills/` | commit in NOTICE.md | no | by hand, only when asked |
| I. plugins | ponytail, claude-mem-lite, superpowers, hindsight-memory, tex-display and others from 7 marketplaces | Claude Code | `installed_plugins.json` (version + sha) | no | Claude Code |
| J. MCP packages (snapshot 2026-10-22; done at step 5, section 8) | `npx -y` : firecrawl-mcp, @playwright/mcp@latest, mcp-remote, @21st-dev/magic@latest (floating); substack-mcp@1.3.0, rea-agents@6.5.0 (pinned); `uv run --with` libs (unpinned) for google, service-t, service-w | npx / uv at launch | mostly not | no | on every launch for floating ones |
| K. system | git, chromium (`/usr/bin/chromium` in the playwright MCP), mise, uv | pacman | no | git, claude, pnpm, codex only | pacman |

Untouched on purpose: the Hindsight daemon and its data.

Observations that decide things:
- The `google`, `service-w` and `service-t` MCP servers (gone from the registry since step 5) ran through `uv run --with`, so the
  `pip` libraries in toolchain.json serve only scripts (`scripts/tools/google_auth.py`,
  the design plugin's `taste/`), the repo-kit tests, and two outside skills that import `yaml` and `PIL`
  under plain `python3` and are installed unchanged (so cannot be given a PEP 723 header).
- `pnpm` is both an npm global and a mise tool (10.32.1 in both): two installs of one thing.
- toolchain.json's `_doc` says the 8 unpinned pip packages are out of scope; they are the owner's own
  (matplotlib, numpy, openpyxl, python-docx, lxml, nbtlib, git-filter-repo, slopcheck) and stay out.

## 2. Evidence (toy mise tree under /tmp, `MISE_DATA_DIR`/`MISE_CONFIG_DIR` pointed away from the machine)

1. An `npm:` tool pinned in mise installs to `installs/npm-<package>/<version>/`, no node
   version in the path, and its binaries resolve on PATH through `mise x`.
   The same on the machine: `npm:playwright` kept working through today's node bump.
2. `"pipx:yt-dlp"` installs to `installs/pipx-yt-dlp/2026.8.19/`; `yt-dlp --version` runs.
3. Fallow, an optional native dependency of an npm package (`optionalDependencies: fallow ^2.70.0`), is installed
   by mise's npm backend (it resolved fallow 2.104.0 and its `linux-x64-gnu` binary, signature
   "verified: yes").
4. mise reads `~/.config/mise/conf.d/*.toml`, so plasma can own one file without merging into
   `config.toml`.
5. `python.default_packages_file` (default `~/.default-python-packages`) is applied inside
   `mise install python@X`: installing 3.15.1 in the toy put PyYAML==6.0.3 and requests==2.34.2
   into it in the same step. Today's failure moment, with no hook and no race.
6. `mise ls --json` gives `{version, installed, active, install_path}` per tool, enough for a check
   that never calls `npm root -g`.
7. `mise latest npm:pnpm` says 12.15.0 while plasma pins 10.32.1: an update command has real
   work to do.

## 3. Options per shape, and the recommendation

**A, D (npm and pip CLIs): mise `npm:` and `pipx:` backends. Recommended.**
Options weighed: (a) keep global installs with a hardened `--fix`: it repairs after the fact and
raced mise once already; it is what failed twice. (b) A plasma-owned `npm --prefix` and venv:
version-independent too, but plasma then re-implements install, shims, PATH and upgrade, which mise
already does, and the owner chose mise. (c) Vendor into the repo: right for source plasma patches, wrong
for binaries and for packages with native parts (fallow). (d) mise backends: measured in 1 to 3;
upgrades with one tool; shims put every bin on PATH.

**C (pip libraries): `~/.default-python-packages` written by plasma, applied by mise at each new
python.** Options: (a) `uv run --with` / PEP 723 per script: robust, and right for scripts plasma
owns (`google_auth.py` can move later), impossible for the two outside skills that must stay
unchanged. (b) a plasma-owned venv: breaks at every python minor and needs its own activation.
(c) default packages: measured in 5; nothing to activate. Recommended, with (a) for new scripts.

**E (uv tools): `pipx:` entries in the same file.** mise's pipx backend uses uv when present;
agent-reach and twitter-cli move under the same declare/pin/check path. The owner's own uv tools stay
where they are, outside plasma.

**F (mise tools): one generated file, `conf.d/plasma.toml`.** the owner chose "everything plasma depends
on": node, python, claude, codex, gh, bun, pnpm, lefthook, gitleaks, actionlint, zizmor, shellcheck
and the npm/pipx entries; his `config.toml` keeps personal extras (opencode, pi, crush, gemini,
copilot, tinytex, playwright). Removes the duplicate pnpm.

**G (skills tracked online): mise `http:` entries pinned to a commit, materialised by `plasma skills`
(The owner, 2026-10-22: mise manages everything tracked online, plasma's own skills stay outside).**
mise's `github:` backend only lists releases that carry assets: `mattpocock/skills` and
`ibelick/ui-skills` returned "No versions found" (measured). The `http:` backend with
`https://github.com/<repo>/archive/{{ version }}.tar.gz` and the commit as `version` installed
`mattpocock/skills@49dd158` in 1.6 s, and `skills/engineering/codebase-design` came out
byte-identical to the vendored copy (only `NOTICE.md` differs). `mise latest` has no version list for
`http:`, so `plasma update` resolves the newest commit or tag with `git ls-remote` (no API rate limit)
and rewrites the pin. `plasma skills` then copies the skill directory out of the mise install and
writes `NOTICE.md` from the manifest entry (repo, path, commit, licence), so "installed unchanged"
stays true and a newcomer's `plasma init` rebuilds the copies from the lock instead of git carrying
them. Plasma-authored skills stay in git and are not in mise.

The owner asked whether this is the best way (2026-10-22). The alternatives, measured or reasoned:
- *`npx skills` (vercel-labs/skills 1.7.4, maintained):* copies byte-identical files, but with `-g` it
  writes straight into `~/.claude/skills/<name>`, which is plasma's symlink mirror, and a global install left no lock file or commit record
  (measured in a toy HOME). Rejected.
- *Vendored in git, as today:* simple and survives an upstream deletion, but the update is by hand, there is
  no "latest", and one skill (`anatomy`, the whole repository) is 25 MB of examples in git.
- *Git submodules:* not measured; every skill would drag a whole repository and every clone needs
  `--recurse-submodules`; the mirror would link into submodule paths.
- *mise `http:` pinned to a commit (chosen):* one pin per skill, in the lock, fetched on a fresh machine.
  Its weakness is that a vanished or force-pushed upstream commit cannot be fetched on a new machine, while
  git-vendored copies survive. Mitigation: give each `http:` entry a `checksum` (mise's http backend takes
  `checksum = "sha256:..."`), so a changed archive fails loudly; vendoring a tarball is the fallback if an
  upstream disappears.
The owner agreed on that evidence.

**I (plugins):** ponytail, claude-mem-lite and the rest are Claude Code marketplace plugins; mise
cannot install them. Plasma records version + sha in the lock and a later step can replay
`claude plugin install` from the lock.

**J (MCP packages): see section 5b.**

**K (system): documented and doctor-checked, not installed.** mise and uv become required rows of
`plasma init`'s preflight, like git.

## 4. Latest by default, locked per release

- `config/toolchain.json` (data; `examples/toolchain.json` is the template for a new user): two
  lists, `tools` (any mise spec as the name: `node`, `npm:pnpm`, `pipx:yt-dlp`) and `pip` (libraries
  under `python3`; since phase 23 that is the one `mise which python3` names from the home folder, on Windows the one
  Plasma runs in), each `{name, version, why, track}`; `track` is `latest` (default) or `frozen`
  with the reason in `why`. `version` is the exact pin that shipped.
- `config/plasma.lock.json` (data) records the same exact versions for what mise does not install:
  global plugins (version + sha), outside skills (repo + commit), pinned and
  resolved MCP packages. `plasma lock` writes it from what is installed; `plasma versions [--md]`
  prints tools and lock together, for release notes. A release is a commit of both plus a tag, so a
  newcomer's `plasma init` installs the versions the owner runs.
  **Since phase 23 (2026-12-23):** `plasma init` names the tools and libraries that the stack itself pins and runs
  `plasma toolchain --fix` before its skills step. A stack without `config/toolchain.json`, the default for a newcomer, installs nothing.
- The engine carries mechanism only (nothing personal in an engine file, CLAUDE.md rule 5); the
  opinionated set lives in the data files, which anyone edits.

## 5. Sync only syncs projects; updating is another tool (The owner, 2026-10-22)

Until step 2 `plasma sync` ran the skill links as well as agent config and system doc. Skill links
are about skills, not projects, so they left `plasma sync`
(`SYNC` and `SKILLS` in `plasma/cli.py` are the two lists now):

- `plasma sync`: agent config (MCP, settings, Codex mirrors) and the system doc, per project.
- Run on their own: `plasma update` (move every `track: latest` entry to upstream latest, run the
  gate, relock; `--apply` to write), `plasma toolchain` (check/`--fix` from the lock), `plasma skills`
  (relink the mirror, materialise upstream skills).
- **Decided (The owner, 2026-10-22): check and tell** (built at step 2). A session start writes nothing for the
  machine and prints one line, naming the command, when the `toolchain` row fails: a pip pin that stops building
  leaves a new python with no libraries (measured: mise warns, installs the python anyway, installs none of the
  libraries, not even the valid pins), and nothing else would tell the owner.

## 5b. MCP servers

Done at step 5 (2026-10-23): the six `npx` servers are pinned `npm:` tools in `config/toolchain.json`, launched
by binary name in `config/mcp-registry.json`; `service-w` and `service-t` are retired (gone from the registry);
`google` is replaced by `google-workspace` (`npm:@aaronsb/google-workspace-mcp`, launched by
`scripts/tools/google-workspace-mcp-launch`, which reads the OAuth client from `credentials/oauth/` at launch;
`scripts/tools/google-client-import` makes that file from a downloaded client JSON; Canvas deadlines, which the
new server has no tool for, are handed to project-L in `docs/handoff-project-l-google-swap.md`). The reasoning below is
the plan as approved; its "latest on npm today" figures are of 2026-10-22 and the pins are the manifest.

State before (2026-10-22): `google`, `service-w`, `service-t` were custom Python in `mcp-servers/`, run with `uv run --with`
(libraries unpinned); `project-p` (his own app) and `beeper` (`scripts/tools/beeper-mcp`) are custom;
six launch through `npx -y` (firecrawl-mcp, @playwright/mcp@latest, mcp-remote, @21st-dev/magic@latest,
substack-mcp@1.3.0, rea-agents@6.5.0); `todoist` is already `npm:@greirson/mcp-todoist`; posthog,
supabase, vercel, neon are remote URLs with nothing to install.

- **Install the six `npx` servers as `npm:` tools** and launch them by binary name: pinned, in the
  lock, updated by `plasma update`. Latest on npm today: firecrawl-mcp 3.33.4 (2026-10-20), @playwright/mcp
  0.0.83 (2026-09-28), mcp-remote 0.15.2 (2026-10-20), magic 0.2.3 (2026-09-09), substack 1.3.0, rea-agents
  6.7.0 (pinned 6.5.0). `@greirson/mcp-todoist` 1.0.3 was last published 2026-03-11, the one stale one.
- **Remove `service-w`** (used by projects tutor and project-l; unused, by the owner) and take **`service-t`**
  (project-c, project-l) out of what plasma ships; the code can stay in his own data or be deleted.
- **Replace `google`** (used by project-l and tutor; today Calendar, Gmail and one Canvas-deadlines tool)
  with `@aaronsb/google-workspace-mcp` 4.8.0 as `npm:`: Apache-2.0, last commit 2026-10-21, 12 tools over Gmail,
  Calendar, Drive, Docs, Sheets, Tasks, Meet and Contacts, one OAuth token file per account, each call
  names the account, accounts can be read-only, bring-your-own OAuth client, stdio. Risks (research
  agent, from READMEs, package metadata and the GitHub API; nothing run): one maintainer, 192 stars, no
  Canvas tool (that one function needs a home or goes), prompt-injection wrapping only covers Gmail HTML
  (issue 183). Runner-up `workspace-mcp` (taylorwilsdon, 3.4k stars, `pipx:`) has 120+ tools and an
  open multi-account stdio bug (issue 926), so it is the fallback, not the pick.
- The owner's condition (2026-10-22): yes to a replacement only if it is the best, most maintained, active
  repository. The research was one pass; at step 5 repeat it before wiring anything: stars, last commit and
  release, open multi-account bugs (is issue 926 of `workspace-mcp` fixed?), license, and whether Canvas
  deadlines can live somewhere else.
- `project-p` and `beeper` stay custom (not available anywhere else). The Hindsight servers are untouched.

## 7. Prior decisions found in memory

- Oct 9 and Oct 12 (#1989, #1991): the mise prefix lesson and `toolchain.json`; the `cramjam`
  note (does not build on python 3.15). This design replaces the check and the fix, keeps the file.
- Sept 9 (#563): skill-creator vendored into the skill-sync pipeline: vendored copies stay outside
  mise.

## 8. Build order and status

Each step is one commit, sandbox tests first (tests/sandbox.py), each behaviour with one control seen
failing. Nothing touches the real machine's mise, `~/.claude` or install state until step 7, where each real
change is approved.

1. **DONE.** `plasma/toolchain.py`, committed as engine 3c7799c (8 files) and private 095cb44 (31 files, see
   section 10). Manifest `config/toolchain.json` with `tools` and `pip` (exact pin, why, optional `track`
   and `options`), the generated `conf.d/plasma.toml` and `~/.default-python-packages`, `plasma toolchain
   [--fix]` and the doctor row on `mise ls --json` asked from `$HOME`. The old npm/pip code left
   `plasma/cli.py` (about 190 lines), `lib.NOT_ARMED` moved to `plasma/lib.py`, the fixture, template,
   README and `skills/new-project/SKILL.md` follow the new format. Controls: the suite was red first
   ("ImportError: cannot import name 'toolchain' from 'plasma'"); ten mutations of the module each fail it
   (messages in the test docstring). A Ponytail review of the first build found four defects, all fixed with
   a case seen failing: `options` that write TOML mise cannot parse (one typo would break every mise command,
   because conf.d is global), a traceback on an unwritable directory, an unreadable file called "not plasma's",
   and a pin that passes while mise resolves another version (now a WARN). Result: `plasma test` 59 of 60.
   The one failure, `test_sync_fixture`, is closed by step 4.
   Real machine: `plasma doctor`'s toolchain row FAILs for 9 entries (7 tools still raw npm/pip installs, the
   2 generated files absent), which is the state step 7 changes. The row reads real mise correctly (9 of 18
   tools PASS).
2. **DONE 2026-10-22, PR #7 (engine 94fab40).** `plasma sync` and a session start run agent config and system doc only;
   `plasma skills [--apply]` runs skill links (`plasma init` has a `skills` step before its sync); a
   session start prints one note for a failing `toolchain` row, in every session. Original plan: Take `skill links` out of `SYNC` (`plasma/cli.py:42`); `plasma sync` is agent
   config and system doc only. A new `plasma skills` command runs the relink and materialises upstream skills.
   Session start: the check-and-tell line (section 5) carries the `toolchain` row. Controls: `plasma sync --all` dry-run byte-identical apart from
   the removed steps.
3a. **DONE 2026-10-22, PR #8 (engine edb7938).** `plasma lock [--apply]` and `plasma versions [--md]` (`plasma/lockfile.py`): plugins
   (newest install of each, version and sha), outside skills (from each NOTICE.md: repo and commit, or npm package),
   the package of each `npx` MCP server as written (floating stays floating). First real lock
   written: 17 plugins, 9 skills, 6 MCP packages. **3b NEXT:** the `http:` pins and checksums for online
   skills, `NOTICE.md` generated from the manifest, `plasma skills` materialising them; it changes the real `skills/`,
   so each change goes through `consent-run`.
3b. **DONE 2026-10-22, PRs #10 and #11 (engine aee6da7, then the license line), adopted on the machine the same day.**
   A `skills` list in config/toolchain.json (name, `http:` source with a checksum, path, repo, `license_file` or a
   `license` line); `plasma skills` has an `online skills` step (`plasma/skillpins.py`) that copies the path out of the mise
   install byte for byte, generates NOTICE.md and makes the copy match. Adopted: 4 `http:` tools (anatomy, mattpocock/skills,
   ibelick/ui-skills, learnharness) installed through one `consent-run` script (backup `plasma.toml.bak.<epoch>`), 8 skills
   listed; real dry-run: all 8 files-identical to upstream, only 4 NOTICE.md differed (3 applied, learnharness points
   at its own LICENSE through a `license` line). `reverse-engineer-anything` (npm package) stays vendored. Still tracked in
   the private git history: the 8 skill directories (identical bytes, harmless); untracking them is not done. Known weak
   point: a GitHub archive tarball is not guaranteed byte-stable forever, so a checksum can start failing loudly; the
   fallback is vendoring a tarball.
3. (whole step, for the record) `plasma lock` and `plasma versions [--md]`; online skills as `http:` entries with a checksum, materialised by
   `plasma skills` (with `NOTICE.md` generated from the manifest and the copy checked byte-identical to the
   archive); `skills/<name>` for those no longer tracked in git (rebuilt from the lock).
4. **DONE 2026-10-23.** GSD moved to its successor package; `test_sync_fixture` went green.
5. **DONE 2026-10-23.** MCP cleanup (section 5b): service-w and service-t out of the registry, the six `npx` servers as pinned
   `npm:` tools launched by binary name (firecrawl-mcp, @playwright/mcp, mcp-remote, @21st-dev/magic,
   @conorbronsdon/substack-mcp, rea-agents), Google replaced by `google-workspace`
   (`npm:@aaronsb/google-workspace-mcp`, `scripts/tools/google-workspace-mcp-launch`, `scripts/tools/google-client-import`;
   the project-L side is `docs/handoff-project-l-google-swap.md`). The server fails to start until the OAuth client file exists
   and an account is authenticated with the server's `manage_accounts` tool. `mcp-servers/google-mcp.py`, which the registry no longer named, has been deleted.
6. `plasma update`: moves every `track: latest` entry (mise for tools, `git ls-remote` for skills), runs the
   gate, relocks.
7. **DONE 2026-10-22 (reduced), through two `consent-run` scripts** (`/tmp/plasma-migrate/`, gone with /tmp): `config.toml` backed up (`config.toml.bak.<epoch>`), its postinstall hook and `agent-reach-check` line removed, `conf.d/plasma.toml` and `~/.default-python-packages` written, the 7 raw npm/pip tools installed as mise tools. Two packages (mcp-todoist 113 and hindsight-control-plane 864 weekly downloads) were refused by mise's npm guard until the manifest set `allow_low_downloads` on them after a check. Result: `plasma toolchain` 25 PASS, doctor `toolchain` PASS. Deliberately left: `config.toml` keeps node, python, claude, codex, gh (so `mise upgrade` keeps updating them; trim when `plasma update` exists), and the old global npm/pip installs stay (PATH still resolves to them first; mise's copies are the ones that survive the next node bump). The original plan for this step, kept for the record: Machine migration, each real change approved by the owner and run through `consent-run` (The owner's rule in
   `~/.claude/CLAUDE.md`, 2026-10-22: his "yes" is a rubber stamp, so the script's `--why` says what is lost
   if it goes wrong and how to undo it): back up `~/.config/mise/config.toml`, write `conf.d/plasma.toml` and
   `~/.default-python-packages` (`plasma toolchain --fix`), trim `config.toml` to the personal extras, drop the
   postinstall hook and the `agent-reach-check` line from it, remove the now-duplicate global npm/pip
   installs, first `plasma lock`. First thing to test there: which wins when
   `config.toml` and `conf.d/plasma.toml` name the same tool (the check WARNs on it).

## 9. Decisions taken (The owner, 2026-10-22)

- mise is the mechanism for everything installable; plasma's engine carries the mechanism, and the opinionated
  set (his skills, tools and defaults, customisable) lives in data files with a template for a newcomer.
- Plasma follows upstream latest, and a release records the exact versions it shipped (the lock, shown by
  `plasma versions`), so a new install gets his current versions.
- `plasma sync` syncs projects only; skills and tools have their own commands.
- Plasma owns everything it depends on in `conf.d/plasma.toml`; his `config.toml` keeps personal extras.
- Updates are explicit (`plasma update`) plus a daily nag, not automatic.
- Session start: check and tell.
- Google: the best maintained, active candidate (aaronsb's, to be re-verified at step 5).
- Online skills: `http:` pins (investigated and agreed).
- The VS Code side: files he should open are given as `code -r <path>`; making every `.md` open rendered
  would need `"workbench.editorAssociations": {"*.md": "vscode.markdown.preview.editor"}` in
  `~/.config/Code/User/settings.json`, which he has not yet approved.

## 10. Handoff: where a new session starts

State: master, engine 3c7799c, one commit ahead of `origin/master` (e4eeaab); nothing was pushed. The
private history is at 095cb44. Today's commit used `plasma commit` with its default "every change" and swept 31
files into the private history, including unrelated ones (`benchmarks/token-ab/*`, `plasma-social-a.png`,
`hooks/.pytest_cache/*`); the owner was asked whether to redo it with only the toolchain files, no answer yet.

The owner's plan for the next session: bring plasma itself under the house repo conventions first, on branches
(`/new-project` skill, `skills/new-project/`; the repo kit `repo-kit/` with its `skeleton/python-uv`,
`rulesets/protect-default-branch.json` and add-ons, `.apex/durable/repo-template-design.md`, which notes the kit is a
scaffold run once and no longer opens PRs; project-P's and Project-A's GitHub conventions: branches, commits, CI),
then do steps 2 to 7 on branches with CI. `origin` is `github.com/danitrrga/plasma`. Questions to settle at
the start: which of those conventions apply to the engine repo and to the private history, and whether
step 1 gets a branch retroactively.

Follow-up proposal waiting for the owner's OK (2026-10-22, later): `docs/machine-split-design.md` (in the data history; its open queue is Linear DTC-149) covers
the `auto_prune` setting and the postinstall hook (which now runs the new `plasma toolchain --fix`, so the machine
migration should move ahead of steps 2 to 6), one source for the Hindsight version, a machine tier, and how the
local plasma relates to the one the owner publishes.

Open items, none blocking step 2:
- The two uv tools plasma's agent-reach skill needs (agent-reach, twitter-cli) are not in the manifest yet:
  confirm they are on PyPI before adding them as `pipx:` entries. `bun`, `playwright` and the other agent CLIs
  are his personal extras and stay in his `config.toml`.
- The first pass of `plasma doctor` also fails `memory` and `hindsight`; both are older than this work and the
  Hindsight daemon is out of scope.
- GitHub API rate limit (5,000 per hour, shared by every agent) was hit once today; use `git ls-remote`, raw
  URLs and `npm view` for version lookups.
- `~/.claude/CLAUDE.md` still says `xdg-open` for files he should open; for Markdown he asked for VS Code
  (`code -r`). Update the rule when he confirms.

Every measurement above used a throwaway mise tree under `/tmp` (`MISE_DATA_DIR`, `MISE_CONFIG_DIR`,
`MISE_CACHE_DIR` and `MISE_STATE_DIR` pointed away from the machine); those trees were deleted.

## 11. Video tools (2026-12-16)

`hyperframes` (`npm:hyperframes`, Apache-2.0) and the `higgsfield` CLI joined the manifest for the `video-edit` skill, with their skills as pins:
`http:higgsfield-ai-skills` (nine skills, only `higgsfield-generate` on by default) and `http:heygen-com-hyperframes` (`hyperframes`,
`hyperframes-cli`, `hyperframes-registry`, `media-use`), all in the `VIDEO_SET` of `config/plasma.json`. Two measured findings:

- **Higgsfield is `github:higgsfield-ai/cli`, not `npm:@higgsfield/cli`.** The npm package downloads its binary in a postinstall script and mise's
  npm backend skips postinstall: installed, but `binary not found ... vendor\hf.exe`. The release binary installs as `hf`, so the entry
  carries `rename_exe = "higgsfield"` (the name every higgsfield skill calls).
- **`npm:hyperframes` needs `trust_policy_excludes = ["chromium-bidi@157.0.8090-0"]`.** mise's trust policy refuses a transitive dependency
  published without the publisher evidence of its earlier versions. The package is GoogleChromeLabs' with Google's npm maintainers and the same
  publishing account as its neighbouring releases; only that version is exempt. Drop the option when it stops being needed.

`higgsfield auth login` is a browser sign-in done once per machine; the token stays in the CLI's own store, never in `credentials/`. After it,
`higgsfield workspace set <id>` picks the billing workspace (one is enough). On Windows the mise shims (`%LOCALAPPDATA%\mise\shims`) are not on
PATH by default, so `higgsfield` and `hyperframes` resolve there only once that folder is.
