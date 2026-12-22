# forge: agent reference

For an agent that sets forge up, repairs a `forge doctor` FAIL, edits a person's stack or works on the engine. It is not loaded at the
start of a session: `AGENTS.md` (the engine's own guide) and the `AGENT-SYSTEM.md` that forge copies into each managed project link it,
and every `forge doctor` FAIL line ends with `| doc: docs/agent-guide.md#doctor-<row>`, the section of this file that explains that row.
The installed copy is `~/.forge/engine/docs/agent-guide.md`. `README.md` is the human's guide; this file is the reference behind it, and
`tests/test_agent_guide.py` fails when a command or a doctor row has no section here.

## 1. Two homes and the engine

| Folder | Holds | Written by |
|---|---|---|
| `~/.forge/engine` | the engine: this repository's checkout (`bin/forge`, `forge/`, `hooks/`, `scripts/`, `examples/`) | `git pull` (`forge update forge --apply`) |
| `~/stack` | the person's setup: `config/` (`forge.json`, `projects/NAME.claude.json`, `mcp-registry.json`, `AGENT-SYSTEM.md`, `toolchain.json`) and `skills/` | the person and their agent, with file tools; a git repository of their own when they keep one (the path is fixed: to keep it elsewhere, make `~/stack` a symbolic link to that folder) |
| `~/.forge` | the machine: `credentials/secrets.json`, `data/`, `logs/`, `state/`, `plugins/` | forge's commands |

A plugin (fwx, a design plugin) is a repository of its own that `forge plugin add OWNER/REPO` pins in `config/toolchain.json`; forge downloads
and unpacks it itself into `~/.forge/data/plugins/NAME/COMMIT` (no mise, so Windows' Smart App Control has no unsigned program to block)
and links `~/.forge/plugins/NAME` to it. A plugin's `forge-plugin.json` declares what it brings, from the keys in `forge/plugins.py` `KEYS`: `skills`,
`scripts`, `instructions`, `harness`, `permissions_file`, `ignore`, `settings`, `setup`, `guide`, `worktrees`, `env`, `catalogue` and `gate`.
forge names no plugin in its code: every doctor row below that concerns plugins is written for any of them.

The engine writes only from the installed checkout (`lib.may_write()`): a linked git worktree, a plain copy and a toy HOME write nothing,
or only their own toy world. That is why a change to the engine is made in a worktree and reaches the machine by a merge and a pull.

## 2. Data flow and write safety

Every generated file comes from a source file by a generator, and a generated file is never edited by hand:

| Generated | From | By |
|---|---|---|
| `~/.claude.json` (the project keys), a project's `.claude/settings.local.json`, `.mcp.json` entries | `config/projects/NAME.claude.json`, `config/mcp-registry.json`, `config/forge.json` | `forge sync` |
| the hook rows and deny rules of `~/.claude/settings.json` (merged, never replaced) | `forge/hooks.py`, `config/forge.json` (`user_hooks`, `user_settings`) | `forge sync --apply --all` |
| `~/.claude/skills/*` links, online skills, plugin CLIs in `~/.local/bin` | `skills/`, the online-skills manifest, each plugin's `bin/` | `forge skills` |
| a project's `.claude/AGENT-SYSTEM.md` | the stack's `config/AGENT-SYSTEM.md` | `forge sync` (`sync_system_doc.py`) |
| Codex and Antigravity files | the same project files, with the integration on | `forge sync` |

Every generator is a dry-run until `--apply`: run it, read what would change, then apply. A SessionStart hook runs `forge session-start`, which syncs
only the project that opened and always exits 0, so a broken sync never blocks a session. A project marked `frozen` gets nothing. forge keeps an
ownership record (`~/.forge/state/owned.json`) of what it last wrote into each file, so it changes only a value it wrote and still finds unchanged;
a value a person edited stays and is named on a `!` line. Two runs at once take turns on a lock. `.bak` files are written once, ever: git is the rollback.

To change something: edit the source (the stack's `config/` or `skills/`, a project's file), dry-run the generator, apply, restart the session.
`forge doctor NAME` says what is still off.

## 3. The stack: skills, groups, import and export

A skill is a folder `skills/<group>/<name>/SKILL.md` or `skills/<name>/SKILL.md`; a group is a folder of skills and links flat by the skill's own
name, so two skills with one name are a FAIL (`skills` row). `skills_keep` in a project file decides which skills a project loads (`["*"]` is all;
`@group` names every skill of a group). `forge import SRC --group G --server S --apply` copies skill groups and registry servers from another
stack and records the source, the commit and a sha256 per file in `config/imports.json`; `--update` takes upstream's changes and keeps, naming
them, the files that were edited. `forge export --group G --server S OUT` writes the same shape for another person to import. A server whose
entry holds a literal secret is refused.

## 4. Plugins and harness adapters

`forge plugin add OWNER/REPO[@COMMIT]` pins a repository (forge downloads and unpacks it, a private one reads the secret named by `--key-var`, default
`GITHUB_TOKEN`); `forge plugin add NAME --edit PATH` links a folder of one's own. A project lists a plugin in its `plugins` field and
`forge sync --apply NAME` brings its skills, instructions, settings file and hooks to that project. The settings file is filled from
`plugin_settings.<plugin>` of `config/forge.json`; the same field in the project's file changes only the keys it names, for that project alone.
`forge skills --apply` links each plugin's
`bin/` entries into `~/.local/bin` (a link; on Windows a `.cmd` shim for cmd.exe and PowerShell and an extensionless sh shim for Git Bash,
which runs no `.cmd` by its bare name), so a bare plugin command resolves in any shell; `forge plugin add` and `forge plugin remove` run that
step themselves.

Harness adapters (`forge/adapters/`) write for each agent: `claude` always, `codex` and `agy` (Antigravity) while their switch is on in
`config/forge.json` (`integrations`). What each gets is the generated table `docs/harness-support.md`; this guide never copies it. With an
integration off forge writes none of its files and removes only what it wrote itself, matched by exact command.

## 5. Projects, profiles and shared files

A project is one file, `config/projects/NAME.claude.json`: its path, the servers it takes from the registry, the skills and plugins it keeps,
permissions, env and hooks. The accepted fields and their types are `PROJECT_FIELDS` in `forge/lib.py`; a field of the wrong type is named
in an error and the project is left out of every sync until it is fixed (`project` row of `forge doctor NAME`). A few fields change what forge may
touch: `frozen` (forge writes nothing), `writes_tracked_files` (forge may write files git tracks in the project; by default it writes none),
`command_guard` and `worktree_guard` (the hooks of section 6), `memory` (a backend, below) and `shared` (a team's file inside the repository).

A session profile (`@NAME`) is a variant of one project: its own skills, servers, permissions and env, passed to `claude` by flags, so no
file of the project is written and two windows run two profiles. `forge new @NAME` makes one, `forge start @NAME` runs it, `forge switch` changes
the one a session runs, `forge run @NAME "PROMPT"` runs one headless.

A project's `memory` backend is claude-mem-lite (`claude-mem-lite` in `plugins_keep`) or Hindsight (a `memory` field: `{"backend": "hindsight", "url",
"bank", "token": "${NAME}"?}`; a loopback `url` is a server on this machine, another is a remote one). With Hindsight, forge writes the server, the two
session hooks and the connection env only on a machine where the client is staged at `~/.hindsight/coding-agents/dist/`; elsewhere it writes none and
the doctor says `NOT RUN, NOT ARMED` (see `### doctor: memory`). A project has exactly one backend, or its name is in `config/memory-known-empty.json`.

## 6. The write-deny boundary, and secrets

What forge denies an agent to write is layered, and the layers do not cover the same calls:

- **`Edit` deny rules are native to Claude Code and cover the built-in file tools only** (`Edit`, `Write` and the tools that edit through them).
  forge writes `Edit(//<path>/**)` for the engine, the stack, `~/.forge` and the harness's own files in every managed project but the one that is
  allowed to change them. A shell command is not a file tool: the rule never sees it.
- **K4 in `hooks/guard_tool_use.py` is the word-matching extra layer for Bash**, on while `command_guard` is true for the project. It is the default
  for new projects (`forge project add`), and `--no-command-guard` opts a project out. It reads a command's words and refuses a write into a
  protected folder (`>`, `cp`, `mv`, `rm`, `git restore`) and a read of a credential store. It does not run or fully parse a language:
  an interpreter one-liner that builds its path, obfuscation, a script written in one call and run in the next all get past it (`KNOWN_GAPS` in
  `hooks/test_guard_tool_use.py` lists them).
- **Full shell containment needs an OS sandbox**, which Claude Code runs on Linux and macOS and not on native Windows. Where there is none, the deny
  rules and K4 are the protection, so keep both on.
- **A session of the forge project writes `~/stack` and `~/.forge` with the file tools only.** K4 refuses `>`, `cp`, `mv` and `git restore` into
  them from a shell; the commands of forge itself (`forge init`, `forge sync`, `forge plugin add`) do the writes a setup needs, since K4 passes a run
  and refuses a write. Any other change there is an edit with the file tools, or a change in the stack's own repository.

Secrets live in `~/.forge/credentials/secrets.json` (mode 600). A registry entry or a project file names one as `${VAR}`, in `env` or `headers`
only, never in `args`. Read-denies cover `credentials/` for both the file tools (`SECRET_DENY` in `forge/hooks.py`, the harness refuses) and Bash
(the guard). Never read, print or copy a value from it. `forge lint` scans the engine's files for home paths, addresses and keys before a commit or a push.

## 7. Commands

Every command takes `--help`. Without `--apply` a command that writes only prints what it would write. An exit code of 1 is a failure, 2 a usage error,
77 a check that could not run (`NOT RUN, NOT ARMED`).

### forge sync
`forge sync [NAME | --all] [--apply] [--migrate]` regenerates each project's files (section 2). With a NAME: that project only, no user-scope file; with `--all`:
every project and the user-scope files; with neither: a dry-run over all. `--apply` needs NAME or `--all`. `--migrate` moves a project's CLAUDE.md and
CLAUDE.local.md to AGENTS.md and AGENTS.local.md. Run it from the installed checkout: elsewhere it writes nothing and says so. Lines that begin with `!` are problems.

### forge skills
`forge skills [--apply]` writes what belongs to the user rather than a project: the online skills, the skill links in `~/.claude/skills` and each plugin's
`bin/` entries in `~/.local/bin`. A file there that forge did not write is left alone, and so is a name that already resolves elsewhere on PATH.

### forge prune
`forge prune [--apply]` lists, then removes, the worktrees whose pull request merged and Orca's hidden throwaway rows. A worktree goes only when its status is clean,
nothing uses it, it is not locked and GitHub says a pull request from its exact branch merged with no later commit. It needs `orca` and `gh`; without them it prints
`NOT RUN, NOT ARMED` and exits 77. `--apply` is refused outside the installed checkout.

### forge guard
`forge guard [NAME | --all] [--apply]` sets up the pull-request guard in each repository whose project file says `default_branch_protected`: auto-merge on, a ruleset with a
pull-request rule, the review gate's caller workflow (a PR) and, on a public repository, the Actions policy that allows `pull_request_target`. A dry-run without `--apply`;
`--apply` writes to GitHub and needs a NAME or `--all`. It exits 1 and names the policy when one of the owner's Actions policies blocks the gate. The `pr guard` doctor row says when it is owed.

The ruleset accepts the status `Review gate` only from the GitHub Actions app, once the gate was seen posting there (a workflow of the pull request itself can still post that status); the way back is to set
the check's source to "any source" in the repository's ruleset settings, and, since the next `--apply` binds it again, to revert the binding in `forge/guard.py` too.

### forge doctor
`forge doctor [NAME]` prints one `PASS`, `WARN`, `FAIL` or `SKIP` line per check and a `SUMMARY:` line, and exits 1 on a FAIL. `NAME` scopes each check to a project and adds the
rows `project` and `generated`. A FAIL line ends with `| doc: docs/agent-guide.md#doctor-<row>`, the section of section 9 that explains it. A check with nothing to look at is
a SKIP that starts `NOT RUN, NOT ARMED`: neither a pass nor a failure.

### forge metrics
`forge metrics NAME [--baseline] [--usage] [--json]` reads a project's Claude Code transcripts and prints what a session loads before its first message (`--baseline`), or
which skills, servers, plugins and agents the project really uses and what each costs (`--usage`, with `--since`, `--until`, `--by-profile`).

### forge test
`forge test [--mutants] [--jobs N] [--shard I/N] [--expect-not-run PATH,...]` runs every tracked `test_*.py` of the engine, up to four at once at the lowest priority. `--mutants` runs
only the on-demand guard mutants. Exit 0: all passed; 77: a test could not run and was not declared in `--expect-not-run`; 1: a failure; 2: a usage error. A plugin's suite
runs in the plugin's own repository, so a group argument is refused.

### forge plugin
`forge plugin add OWNER/REPO[@COMMIT]`, `add NAME --edit PATH`, `list`, `remove NAME` and `update NAME [--apply]` manage forge plugins (section 4). `add` pins the repository in `config/toolchain.json` and
downloads and unpacks it itself (no mise), then makes its `bin/` commands reachable as `forge skills --apply` does; `update` moves the pin (a dry-run without `--apply`). Windows needs Developer Mode, since a plugin's skills are linked.

### forge toolchain
`forge toolchain [--fix]` checks the third-party tools that `config/toolchain.json` pins (mise installs the tools, forge itself the plugin pins, pip the libraries; mise's `forge.toml` and the pip file are needed only when
the list holds something for them). `--fix` installs what is missing at its pinned version and never upgrades what is present; neither uninstalls anything. A machine without a `claude` that runs gets a WARN with the
official install command. The `toolchain` row runs the same check, less that WARN, which is in the `integrations` row.

### forge start
`forge start NAME [ARGS...]` starts `claude` with the environment of the launcher NAME of `config/forge.json`; `forge start @NAME [--dry-run]` starts it with a profile of this
project, by flags alone. `--dry-run` prints the arguments, the environment and the files and starts nothing. An unknown name exits 2, no `claude` on PATH exits 127. A `claude` that is there and does not run (the shim mise leaves)
keeps its own exit code, and forge adds the official install command; a launcher on Linux and macOS, which becomes `claude`, asks a mise shim (`claude --version`) before and says it then; it asks no other `claude`.

### forge list
`forge list [NAME | @ | @NAME] [--json] [--names] [--session ID]` shows every project with a short card, one project's full card (where each skill comes from), the profiles this
folder's project offers (`@`) or one profile with its difference from the default.

### forge config
`forge config [NAME] [@PROFILE] --on|--off TYPE:NAME ... [--apply|--yes] [--json]` changes a project's skills (`skill:`), groups (`set:`), servers (`server:`) and options (`option:ui`,
`command_guard`, `enableAllProjectMcpServers`) each in the layer that owns it, in one all-or-nothing write. Without a terminal it is a dry-run unless `--apply`. `--names` lists
every value the flags take.

### forge switch
`forge switch @NAME` inside a session that `forge start @A` started restarts claude with profile NAME and resumes the conversation; in any other session it opens a new terminal
(`profiles.terminal` of `config/forge.json`) that resumes the session in a fork, and kills nothing. Without NAME it lists the profiles.

### forge run
`forge run @NAME "PROMPT" [--model M] [--cwd DIR] [--permission-mode MODE] [--timeout SECONDS] [--json]` runs one headless session with a profile and prints only its final answer
(with `--json`, claude's whole result). The model is `sonnet` unless given. After the timeout the child gets TERM and later KILL and the command exits 124. A `forge run` inside
a `forge run` inside a `forge run` is refused.

### forge shim
`forge shim [--shell fish|zsh|bash]` prints a shell function `claude` that runs `forge start @NAME` for `claude @NAME` and the real claude for any other call; `forge shim --check @NAME`
is the probe the function asks. Nothing is installed: the person writes the output into their shell's own file. On Windows use `forge start @NAME`.

### forge lock
`forge lock [--apply]` records the versions of what mise does not install (plugins, outside skills, MCP packages) in `config/forge.lock.json`.

### forge update
`forge update [NAME... | --all] [--apply]` shows what each `track: latest` entry of `config/toolchain.json` would move to; NAME may also be a plugin or `forge` (the engine: `git pull --ff-only` of a clone under `~/.forge`), and `--all` covers the entries, the plugins, the engine and the stack (`~/stack`, pulled the same way when it is a git repository);
`--apply` needs a NAME or `--all`, writes the file, then runs `forge toolchain --fix`, `forge skills --apply` (when an archive changed) and `forge lock --apply`, stopping at the first failure. `--check [--md]`
prints the pins and the lock as they are, asking upstream nothing.

### forge session-start
`forge session-start` is the SessionStart hook: it syncs only the project the session opened in, reports only what changed or failed and always exits 0.

### forge lint
`forge lint (--staged | --all | --range A..B | --message FILE | --issue FILE) [--root DIR] [--docs]` scans for personal data that must not be published: home paths, addresses, private IP ranges, tailnet names,
private-key headers, files over 1 MiB, fonts and unpinned images. `--all` is every engine file, `--range` the commits of a push (messages too), `--root` another repository's. The git hooks
in `githooks/` run it on every commit, message and push. `--docs` is the docs branch's mode: a bare date is not flagged (the text there records decisions by date) and every other pattern is;
the hooks pick it for the branch `fwx-docs` (a push to that ref, a commit on that branch), so a date in an engine commit is still refused.
`--issue FILE` reads the text of an issue before it is published: the title on the first line of FILE, then the body. Lines that start with `#` are read (they are headings there) and a
bare date is not flagged. Exit 0 is clean, 1 a hit, and 2 a text that was not checked, never a pass: no private list (`NOT RUN, NOT ARMED`), a file that is empty or one that is not UTF-8.

### forge init
`forge init [--yes] [--with a,b] [--without a,b] [--from REPO [--path DIR]]` is the first run. It checks python, git, `claude`, `pnpm` and `codex`, then writes the two homes: `~/stack` (`config/forge.json`,
a project file for the engine's checkout, an empty registry, `config/AGENT-SYSTEM.md`, an empty `skills/`; `--from REPO` clones a repository there as the stack, refused when `~/stack` holds anything; `--path DIR` clones into DIR and makes `~/stack` a symbolic link to it, refused without `--from`, when DIR exists and is not empty, when `~/stack` exists, and
when the process may not make a link, as on Windows without Developer Mode) and
`~/.forge` (`credentials/secrets.json`, mode 600). Then it runs `forge skills --apply`, `forge sync --apply --all` and exits with `forge doctor`'s status.
On a machine that is already initialised it refuses (exit 1, `already initialised -- run forge doctor`), except when the `git hooks` row FAILs: it then sets `core.hooksPath` and nothing else (exit 0).

### forge new
`forge new @NAME [--groups [@P:]G,G] [--skills [@P:]a,b] [--server [@P:]N] [--yes] [--apply]` makes the session profile NAME for the project of the current folder (asks, in a terminal, what no flag
answers). `forge new NAME` and `forge new PATH` exit 2 naming `forge project add`.

### forge project
`forge project add` is its only verb (below); `forge project` alone is a usage error.

### forge project add
`forge project add DIR|NAME [--template T] [--path DIR] [--name NAME] [--writes-tracked-files] [--team] [--plugin P] [--no-guard [--no-guard-reason WHY]] [--no-command-guard] [--no-git] [--apply]`
sets a project up to the whole system and prints a plan (project file, instructions, plugins, `.fwx/`, hooks and guards, repository, plugin setup, missing, doctor) without `--apply`. `DIR` adopts a folder as
it is; `NAME --template T` makes the project in `projects_dir` (or `--path`) from one folder of `examples/templates/`. By default it turns `command_guard` on (`--no-command-guard` leaves it out) and
writes no file git tracks in the project. A step another program refuses (GitHub, a plugin's setup command) is listed under `missing` and the rest goes on. It refuses a name already registered and one that is not kebab-case.

### forge completion
`forge completion fish|zsh|bash` prints the completion script of a shell: the commands and flags from the parser, and the projects, profiles and `--on`/`--off` values asked of forge at each tab.
Nothing is installed; the person writes the output into their shell's own file.

### forge import
`forge import SRC [--group NAME] [--server NAME] [--update] [--apply]` takes skill groups and registry servers from another stack (a folder or a git URL) into this one (section 3).
Profiles, projects, hooks, `forge.json` and credentials are never taken, and the output names them as left out.

### forge export
`forge export [--group NAME] [--server NAME] OUT` writes skill groups and registry servers of this stack as a folder that another forge imports. `OUT` must be absent or empty.

### forge uninstall
`forge uninstall [NAME | --integration N] [--apply]` lists, then takes out, what forge wrote: each value of the ownership record that is still unchanged, then what is forge's by construction (skill links,
a project's `.agents/skills` links, the guard hook entries, the copies of `AGENT-SYSTEM.md`), then forge's SessionStart row and last the record. A value that was edited stays and is named on a `!` line.
`--integration N` takes out one integration's share once it is off; `NAME` one frozen project's, its servers under a folder it was in before included. The checkout stays: the command prints how to delete it and never runs it.

## 8. Setup recipes

**A fresh machine.** The person's agent runs `install.sh` (Linux) or `install.ps1` (Windows) from the engine's repository: it checks git and Python, fetches mise at a pinned version and
checks its SHA-256, clones the engine into `~/.forge/engine`, makes `forge` resolve from `~/.local/bin` in Git Bash and PowerShell, runs `forge init` (`--from REPO` for the person's own stack) and ends by
saying where it left things. Then `forge plugin add danitrrga/fwx`, `forge project add DIR`, `forge doctor`; `forge new @NAME` makes a profile before `forge start @NAME` has one to start. The scripts and these commands do the writes into `~/stack` and `~/.forge`; anything else there is
a file-tool edit from a session of the forge project (section 6). Windows needs Developer Mode on (`developer mode` row).

**A second machine with the same stack.** A project whose folder is elsewhere there needs a link at its `project_path` (the `projects here` row prints the command); forge writes its MCP servers under
the folder's real path, where Claude Code reads them. To leave a tool out on one system, give its entry in the stack's `config/toolchain.json` an `os` list (`"os": ["linux"]`; also `windows`, `macos`): two machines with the
same system get the same tools. A server is left out by not having what it needs: leave its secret out of that machine's `credentials/secrets.json`, or do not install its program (off Windows this is seen only
for a `command` that is a path). `forge sync` and the `server programs` row name what was left out.

**Adopt a project.** `forge project add ~/code/app` (dry-run), read the plan, then `--apply`; `forge doctor app` says what is left. A clone that holds `.claude/forge-project.json` is a team's: forge registers it
with `shared` pointing at that file and the team's fields come from the repository.

**Add a server.** One entry in `config/mcp-registry.json` (a secret as `${VAR}`, its value in `credentials/secrets.json`), the name in the project's `servers`, then `forge sync --apply NAME`.

**Add a skill.** A folder in `skills/` with a `SKILL.md`, then `forge skills --apply`; a project loads it when its `skills_keep` names it.

**Work on the engine from a clone.** `forge plugin add NAME --edit PATH` links a plugin you are editing. For the engine itself work in a git worktree: only the installed checkout writes.

**Update.** `forge update --all --apply` (the engine, the stack, the plugins and the pins), then `forge skills --apply`, `forge sync --apply --all` and `forge doctor`.

## 9. Doctor rows

Each row below is one check of `forge doctor`. A line names the project or file it found and, usually, the command that fixes it. `forge doctor NAME` runs the project-scoped set; the rows `project`
and `generated` exist only there.

### doctor: project
`forge doctor NAME` only: the project's file `config/projects/NAME.claude.json` reads and every field has its type. A FAIL names the field; fix the file by hand, since until then every sync leaves the
project out. See `PROJECT_FIELDS` in `forge/lib.py`.

### doctor: generated
`forge doctor NAME` only: the dry-run of `forge sync NAME` writes nothing. A WARN counts pending writes, which a session start in the project writes. A FAIL means the dry-run exits non-zero, with `!` lines
`forge sync NAME` shows. Fix: `forge sync --apply NAME`, or the `!` line it names. A frozen project is a PASS: forge writes nothing for it.

### doctor: skill refs
Every name in a project's `skills_keep` is installed on this machine (`scripts/sync/verify_skill_refs.py`). A WARN names a skill kept but not installed, which may live on another machine of the person's.
A FAIL is an empty `skills_keep`, a project file that cannot be read, or a `skill_keep.extras` row of `config/forge.json` whose `@group` is no group folder of `skills/`. Fix: correct the project's
`skills_keep` or that row, or install the skill (`forge skills --apply`).

### doctor: skills
The skills of `skills/` with their group folders. A FAIL names two folders that hold a skill of one name, since only one can be linked. A SKIP means there is no skill yet (the stack's own data). Fix:
rename or delete one of the two folders: a skill's name is its folder's, wherever the group puts it.

### doctor: skill names
A project skill (`<project>/.claude/skills/NAME`) named like a global one is a WARN `project:skill`: the project's copy hides the global one. A FAIL means no project could be read at all. Fix: rename the project
skill, or delete it if it was meant to be the global one. Frozen projects are skipped.

### doctor: project roots
A FAIL when a project with skills of its own sits inside another project's git repository: Claude Code applies the outer project's settings there too, and an outer "off" beats the inner "on", so the nested
project's own skills never show. Fix: `git init` in the nested project's folder and ignore it from the outer repository, one repository per project.

### doctor: frozen drift
For each frozen project, the keys of `settings.local.json` that differ from what forge would write if it were not frozen. A WARN names them: Claude Code rewrites that file itself (approvals, permissions), so
drift is expected. A FAIL means a frozen project exists and none could be compared. Fix: lift `frozen` in the project file to bring the file back to the generator's output, or leave it.

### doctor: instruction files
A block that another tool wrote into a project's AGENTS.md or CLAUDE.md (turbo, `next dev`, a `<!-- BEGIN:name -->` marker) is a WARN with its file and line. A project folder with no AGENTS.md or CLAUDE.md is a SKIP (NOT RUN, NOT ARMED: add one); a FAIL means files exist and none could be read. forge never writes
in a project, so the change is in that project's repository.

### doctor: agents md
Each project's AGENTS.md is a real file: a FAIL when it is a symlink or a stub that points at CLAUDE.md; a WARN when a CLAUDE.md, CLAUDE.local.md or `.claude/CLAUDE.md` in the project or any folder above it shadows
AGENTS.md in Claude Code, and when AGENTS.md expanded with the files it includes (`@path` or `@[label](path)`, a missing file counting nothing) is over 24,000 bytes, which Antigravity truncates. A FAIL
also when it checked no project. Fix: `forge sync --migrate --apply NAME`, or trim AGENTS.md or the file it includes.

### doctor: command guard
For every project with `command_guard: true`: the PreToolUse entry of `hooks/guard_tool_use.py` is in its `settings.local.json`, the guard's config in the stack (`config/guard/NAME.json`) parses, and the wired command
refuses a canary (`cat ~/.npmrc`) and allows `git status`. The line is named `guard NAME`. Fix: `forge sync --apply NAME`; if the entry is there, `hooks/guard_tool_use.py` itself does not refuse and the engine is at fault.

### doctor: worktree guard
For every project with `worktree_guard` on: exactly the canonical entry (matcher included) is wired and a probe in a toy worktree is refused as it should. A FAIL when no project turns it on and it was asked for.
Fix: `forge sync --apply NAME`; if the entry is there, `hooks/worktree_guard.py` does not refuse.

### doctor: ponytail
For every project that wires `hooks/ponytail_subagent.py`: it runs once under SubagentStart, once under UserPromptSubmit (and once under SessionStart for fwx's reviewer workers). A FAIL names the probe that failed;
the usual cause is the Ponytail plugin missing: `claude plugin install ponytail@ponytail`. A SKIP when no project wires it, and for a wiring project whose folder is not on this machine (nothing is written there, so nothing is probed).
Fix for a missing plugin: `claude plugin marketplace add DietrichGebert/ponytail` first (Claude Code must know the marketplace), then the `claude plugin install` above.

### doctor: memory
`scripts/sync/memory_doctor.py`: memory is the one subsystem that fails silently, so each project is checked on its own backend. Exactly one backend per project (`memory-backend` FAILs for none or for two; a project may be
declared empty in `config/memory-known-empty.json` as `NAME/memory-backend`). claude-mem-lite: its store directory exists and is writable, rows were written, no session is stuck `active`, the plugin is enabled.
**Hindsight** (a `memory` field naming it), with the client staged at `~/.hindsight/coding-agents/dist/claude-hook.js`: `hindsight-hooks`, the two rows `claude-hook.js` (UserPromptSubmit) and `claude-stop-hook.js` (Stop) are in the
project's `settings.local.json` by exact command (fix: `forge sync --apply NAME`); `hindsight-node`, `node` is on PATH (the rows run it); `hindsight-server`, one `GET <url>/health` answers within five seconds (a stopped
server is a FAIL naming the URL). The check never writes a memory. **With no client staged** the project's line is `NOT RUN, NOT ARMED: the client is not staged on this machine, so nothing was looked at -- run
`npx @vectorize-io/hindsight-coding-agents install claude-code``: another machine runs that Hindsight, and the row is neither a PASS nor a FAIL. Codex checks (`codex-trust`, `codex-untrusted`) run while Codex is on. The row runs on Windows too.

### doctor: toolchain
`config/toolchain.json`'s tools (mise; a plugin pin is forge's own download), npm and pip libraries and files are installed at their pinned
versions, a file counting as current when the list holds nothing for it. On Windows with Smart App Control on, mise cannot run (it is not signed)
and the FAIL says so; only a tool pinned for mise needs it. A FAIL lists each failing entry; a WARN a pip library present at another version, which nothing here changes. Fix:
`forge toolchain --fix` installs what is missing and never upgrades what is present.

### doctor: owned
The ownership record (`~/.forge/state/owned.json`): every value forge last wrote is compared with its file. A WARN names a claim whose value changed or went since forge wrote it, by file and `at`, never a value; a FAIL
means the record cannot be read. A SKIP: nothing was recorded yet. Fix: `forge sync --apply --all` rewrites the record from what forge writes; an entry changed by hand is left alone, or repaired when its row still exists.

### doctor: integrations
One line per integration of `config/forge.json` (`codex`, `agy`, `consent`): a FAIL when it is on and what it needs is missing (the tool is not on PATH), a SKIP when it is off; one per `user_hooks` row that names a script, a
FAIL when the file is not there (a prompt or tool-call hook that cannot start exits 2 and refuses everything); and a closing count. A WARN when `claude` is not on PATH
or does not run (the shim mise leaves once nothing requests claude), with the official install command of the system: Claude Code updates itself, so forge neither pins nor installs it. Fix: install the missing tool, restore the script,
or switch the integration off.

### doctor: consent
Linux only. While `integrations.consent` is off it is a SKIP. On, the first problem is a FAIL with its fix: `hooks/consent_guard.py` cannot be loaded, `config/gateway.json` is missing or invalid, the adapter is missing
(it needs Omarchy and `gum`), no project declares `production` (the window would never open), `~/.claude/settings.json` lacks the `--consent` entry with `"onFailure": "block"`, or the smoke test (a push to a production branch
with no one to ask must exit 2 with `CONSENT_UNATTENDED:`) fails. On Windows and macOS the row is a SKIP, since the window is Linux-only.

### doctor: powershell deny
Windows only: each managed project's `settings.local.json` has the deny rule for Claude Code's PowerShell tool (Claude uses Git Bash, whose commands the guard reads). A FAIL names the project; fix: `forge sync --apply NAME`.
A SKIP elsewhere.

### doctor: codex hooks
By `codex_harness` in `config/forge.json`: false (the default), `~/.codex/hooks.json` must hold no command forge wrote; true, it must hold every row forge writes. A FAIL names the difference or a file that does not parse.
Fix: `forge sync --apply --all` brings the file in line; a file that does not parse is Codex's own to repair. A SKIP while Codex is off.

### doctor: codex trust
With Codex and `codex_harness` on, every managed project is `trust_level = "trusted"` in `~/.codex/config.toml`. A WARN when that file does not exist yet; a FAIL when it marks a project untrusted or omits one. Fix: open the project
once in Codex and trust it.

### doctor: codex skill gaps
Projects whose `common_opt_out` (on a common skill) or `common_exclude` Codex cannot enforce: it has no per-project hiding of a global skill. Informational; the project's trim holds for Claude Code only.

### doctor: agy hooks
With Antigravity on: forge's PreToolUse entry in `~/.gemini/config/hooks.json` is the matcher and command forge renders, and that command allows a benign `read_file` and denies one of a secrets path (a hook that always allows
must not pass). Fix: `forge sync --apply --all`. A SKIP while agy is off.

### doctor: agy deny
With Antigravity on: every secret-read deny rule is in `~/.gemini/antigravity-cli/settings.json`. Fix: `forge sync --apply --all`.

### doctor: agy fwx
With Antigravity on and a project that lists a plugin agy loads: the plugin is registered in `~/.gemini/config/plugins.json`, and its agents are translated into `~/.gemini/config/agents/`. Fix: `forge sync --apply --all`; a translated
agent file that forge did not write is left in place and named.

### doctor: agy skill gaps
Projects whose `common_opt_out` or `common_exclude` Antigravity cannot enforce: it has no per-project hiding of a global skill. Informational.

### doctor: harness gaps
One SKIP per feature a harness that writes on this run does not get (its entry in `docs/harness-support.md`), so the doctor names what forge cannot give it. Nothing to fix; `codex_harness` true gives Codex hooks and MCP servers.

### doctor: secret deny
Every rule of `SECRET_DENY` (`forge/hooks.py`) is in `permissions.deny` of `~/.claude/settings.json`: the harness's own refusal of the secret stores, which no hook stands in for. A FAIL names each missing rule, or says the file
is missing, unreadable or holds a `permissions` of the wrong shape (the fix is then by hand). A WARN when the checkout's path cannot be named in a rule. Fix: `forge sync --apply --all`.

### doctor: secret store
`~/.forge/credentials/secrets.json` is there and holds a JSON object: every reader opens it directly, so no `${VAR}` resolves without it. A FAIL when it is missing (a `config/secrets.json` beside it may hold the values:
move it) or not an object; fix: create it as `{}` with mode 600 (`forge init` does). A WARN while an old `config/secrets.json` is a file or folder that can hold stale values: compare it with the store, then delete it.

### doctor: framework ignore
For every project that lists a plugin with an `ignore` block, git answers as the plugin needs for sample paths (its working documents not ignored, its per-project file and worktree folders ignored), asked of a scratch repository
with the project's layout. A FAIL names the path and the rule `file:line` that is wrong (the machine's global ignore file included). Fix: `forge sync --apply NAME` rewrites the block; `framework_ignore_block: false` in the project
file switches it off. A SKIP when no project lists such a plugin.
`.claude/fwx.json` (the generated file) holds this machine's paths (`main_checkout`, the `production` list): never commit it. In a project with `writes_tracked_files: false` forge never overwrites a copy the repository tracks (committed from another machine,
say): the sync prints `NOT written: tracked by the repo: untrack it or set writes_tracked_files ...`, and this row FAILs, with or without `framework_ignore_block: false`. Fix: `git rm --cached .claude/fwx.json` and commit (the block or the
exclude then keeps it out), or take `writes_tracked_files` out of the project file so forge owns the tracked files.

### doctor: framework fields
For every project that lists a plugin with a settings file, which of the plugin's fields (`protected_paths`, `checks_quick`) the project file leaves unset. A SKIP, `NOT RUN, NOT ARMED`, names them: they need someone who knows the project.
A FAIL names a project that lists the plugin but cannot be served (no `plugins_keep`, or the plugin's manifest was refused).

### doctor: framework tags
For every project that lists a plugin with a `catalogue`, which tag catalogue it reads (the project's `.github/tags.json` on the default branch, or the plugin's) and how many tags and `protected_paths` globs it counted. A FAIL names the
project, the cause and the file to edit. When fwx refuses a `project.repos.NAME.path` entry, the cause is the plugin, not the catalogue: NAME not installed is `forge plugin add OWNER/NAME` (or `forge plugin add NAME --edit PATH`),
and an entry pointing at a plugin linked outside the workspace (fwx takes only a folder inside it) is fixed by a path inside the workspace or by taking the entry out of `project.repos`. A SKIP when none could be asked (no git, no default branch).

### doctor: pr guard
Every guarded repository (`default_branch_protected`) has auto-merge on, a ruleset with a pull-request rule and `Review gate` accepted only from GitHub Actions (or from another app, if the owner chose one), the review gate's caller on the default branch with one pin, a catalogue holding the protected paths, and, if public, the Actions
policy that allows `pull_request_target`. A FAIL names what is missing and the command: `forge guard NAME --apply`.
A FAIL that `Review gate` is accepted from any source comes without the command while the gate was not seen posting: open a pull request on which it posts first. A SKIP when no repository asks, or `gh`, its login or the network is missing.

### doctor: profiles
For every project that declares `profiles`: each offered profile resolves, is not empty and has session files that can be built, and a `claude` that runs is on PATH, at a version that takes profile instructions. A FAIL names `project/profile` and the
cause, or gives the official install command. A SKIP when no project declares profiles. A project whose folder is not on this machine is left out and named in the detail. It runs on Windows too.

### doctor: doctor_extra
The `doctor_extra` rows of `config/forge.json`: `[name, argv, fix]`, each a command that exits 0 when healthy, shown as a row of its own (the last line of its output, and its fix when it fails). A row that is not that shape is a FAIL,
never skipped; with an optional fourth element `needs` it is a SKIP where that program is missing. Fix: what the row's own fix says.

### doctor: local plugins
A FAIL while `local_plugins` in `config/forge.json` is not empty: nothing reads it any more. A SKIP when the key is empty. Fix: link the folder with `forge plugin add NAME --edit PATH`, then empty `local_plugins`.

### doctor: developer mode
Windows: this process may make a symbolic link. A FAIL when Developer Mode is off and the account is not an administrator: forge links each skill and the projects' AGENTS.md, and nothing stands in for a link. Fix: Settings > System >
For developers > Developer Mode, then a new shell. Always a PASS on Linux and macOS.

### doctor: portable config
One stack serves every machine, so the data holds no absolute home path, only `~/...` and `<STACK>/...`. A FAIL names each `file:key`, the value and its portable form. The count of files it read is in the line; zero is a FAIL.
Fix: write the portable form in that file.

### doctor: stale engine path
`config/` and `skills/` are the person's stack (`<STACK>`, `~/stack`), not folders of the checkout (`<ROOT>`), so a `<ROOT>/config/...` or `<ROOT>/skills/...` in `forge.json` or a project file points at a folder that is gone.
A FAIL names each reference and its `<STACK>` form. Fix: write the `<STACK>` form.

### doctor: server programs
The registry servers that the projects on this machine list, and whether this machine can start each (a path that is no file, a program that is not an `.exe` on Windows). A WARN names each server left out here and the projects that list it:
the generator leaves it out of them and the shared config keeps it for the machine that has the program. Fix: install the program, or leave it. A SKIP line of the same row names each server left out because its secret is missing
in `credentials/secrets.json`, with the secret's name: add it to that file and run `forge sync --apply --all`, or leave it missing to keep the server off this machine. A profile's server whose secret is
missing is left out too: `forge start @PROFILE`, `forge run` and `forge switch` name it on stderr and the `profiles` row in its detail. A missing secret of a profile's own `env` still refuses the start.

### doctor: projects here
The registered projects whose folder is not on this machine, named on one SKIP line: forge writes nothing for them, and a `project_path` with a typo looks the same, so it stays visible. Fix: correct `project_path` if it is a typo; if the folder is elsewhere on this machine, make a link at that path with the command the row prints, then `forge sync --apply NAME`.

### doctor: plugins
Each forge plugin a project lists is a folder of `~/.forge/plugins/` with a `forge-plugin.json` the reader takes. A FAIL names a missing one with where to get it, or why its manifest was refused (and a `guide` it names that is not a file).
Fix: `forge plugin add OWNER/REPO`, or correct the manifest.

### doctor: plugin cli
Each entry of an installed plugin's `bin/` resolves, from a plain process's PATH, to the link or shim `forge skills` made in `~/.local/bin` (how Antigravity and Codex, and any shell, reach a bare `fwx`). On Windows each entry is looked up twice: the `.cmd` shim as
cmd.exe and PowerShell find it (PATHEXT), and the sh shim as Git Bash finds a bare name (never a `.cmd`). A FAIL names the entry and the fix:
`forge skills --apply`, or add `~/.local/bin` to PATH (a new shell), or rename a command that already resolves elsewhere. A SKIP when no installed plugin has a `bin/` entry.

### doctor: long paths
Windows: a WARN names each repository where a worktree would put a tracked file at 260 characters or more while its `core.longpaths` is not true. Fix: `git config core.longpaths true` in that repository. Always a PASS elsewhere.

### doctor: hook programs
Every hook of `~/.claude/settings.json` can start: a FAIL names each whose program is not an existing file (the interpreter of a deleted virtualenv or an older Python) or whose first word no PATH folder holds. A row that is a shell script (first word `if`, `case`, `[`, `exec`, ...), as Orca's are, has no program to look for: the detail counts it apart, and a settings file of only such rows is a SKIP. Claude Code lets a call through when its hook cannot
start, and SessionStart cannot repair itself. Fix: `forge sync --apply --all` rewrites forge's own rows with the current interpreter; remove or repair a row that is not forge's (its own tool repairs it; `forge sync` does not).

### doctor: git hooks
`core.hooksPath` of forge's own checkout is the absolute path of its `githooks/` (in a linked worktree, the main checkout's, where the shared config lives). A FAIL names the cause: unset, relative (the old `githooks`, which git reads
from the folder a hook runs in, so a worktree of a branch with no `githooks/`, such as the `.fwx/` worktree of `fwx-docs`, ran no personal-data check at all), or another folder. Fix: run `forge init`: on a machine that is already initialised it sets that one path and nothing else (exit 0) when this row FAILs, and with the path right it is the refusal `already initialised`.
The hooks find `bin/forge` from their own folder. A SKIP (NOT RUN, NOT ARMED) when the checkout is not a git repository.

### doctor: orca leftovers
How many worktrees and hidden Orca rows `forge prune` would remove, counted offline (a merge is judged by the local `origin/<default>`). A WARN with the count: run `forge prune`. A SKIP when `orca` is missing or will not answer;
a FAIL when it lists no worktree at all.
