# Plasma

<img src="docs/assets/banner.png" alt="Plasma: the logo, a ring of fine white dust bent into three lobes, beside the name on a dark ground" width="100%">

[Website](https://plasma.danitrrga.com) · [Docs](https://plasma.danitrrga.com/docs/)

**An agentic development platform for Claude Code: it sets up every project from one checkout (skills, MCP servers, hooks, project files) and takes each change from discuss to plan, parallel worktree execution and review.**

[![ci](https://github.com/danitrrga/plasma/actions/workflows/ci.yml/badge.svg)](https://github.com/danitrrga/plasma/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

Plasma is the power: it gives your agents their tools in every project. Apex is the rules that hold that power: the tightest
point of a corner, where you hold the line at speed. They are two jobs of one product.

**It sets up the agents of every project.** Every project you work on with an agent grows its own skills, MCP servers,
hooks and permissions. Copy them by hand and they drift: one project has the new server, another still has the old
token, a third lost a hook months ago. Plasma keeps all of it in one checkout. Each project gets a small file, one
generator writes every project's files from it, and a SessionStart hook brings the project you open up to date before
the session starts.

**It runs the work with them.** Apex, Plasma's agentic workflow, takes a change from discuss to plan, runs it in parallel
git worktrees and reviews it. It is the part of Plasma this README leads with:
[The agentic workflow](#the-agentic-workflow).

## Why Plasma

- **One command.** `plasma sync --apply --all` regenerates every project's configuration from the same source.
- **Per-project files.** Each project picks its MCP servers, skills, plugins, permissions, env and hooks in
  one JSON file. Untrimmed, it loads everything you have.
- **Dry-run first, every write declared.** Without `--apply`, `plasma sync` only lists what would change. With
  it, every file written is named.
- **`plasma doctor` names what is broken and the command that fixes it.** One PASS / FAIL / SKIP / WARN line
  per check, exit 1 on a FAIL.
- **Optional integrations that switch off cleanly.** Codex, agy and the consent window are each one switch.
  Turning one off removes only the entries Plasma wrote.
- **An agentic workflow that Plasma installs and configures.** Apex (a repository of its own that `plasma plugin add` installs) is a Claude Code plugin that takes work
  from discuss to plan, parallel worktree execution and review. A project turns it on by listing `apex` in its `plugins`
  (see [The agentic workflow](#the-agentic-workflow)).
- **A personal-data guard.** `plasma lint` and the git hooks refuse a commit that carries a home path,
  an email address, a private IP or a private key, so your own config never leaks into a public repository.

## The agentic workflow

Apex lives in its own repository: a Claude Code plugin with a command line, `apex`. It is how Plasma runs
work, not only how it sets it up. Plasma installs and configures it per project: `"plugins": ["apex"]` in its project file, then
`plasma sync --apply NAME` writes the one file it reads, `.claude/apex.json` (models per role,
round cap, limits, checks; it holds machine paths, so never commit it). Take `apex` out of the list and Plasma takes it all out again (`"framework": true` is
refused). Apex
replaces the GSD integration, and its changes are reviewed in the same pull requests as the engine's.

Each item below says whether it is **built** (on the default branch), **parked** (built and merged, not in use) or
**planned**. A plan is never described as shipped. [What exists today](#what-exists-today) names the command or file
behind every "built".

### Two ways in, one tree, and a loop

- **A supervised session.** You open a chat. The work goes through discuss, pre-mortem, plan, post-mortem on the plan,
  execution in git worktrees, review, a report and the close. The orchestrator is
  the only agent that talks to you. Every other agent gets, by path in its brief, what its job needs and returns a short answer
  with a path. Built and merged from discuss to close, the premortem and execute commands included.
- **The factory.** It takes a GitHub issue labelled `factory` and runs the same steps with nobody watching, each job in
  its own container. Only work on a closed list of mechanical changes is offered to it, every change gets three
  attempts, and in the trial mode it never merges. Afterwards it merges into an integration branch, never into your
  main branch, and you pass that on when you choose. Planned; the pieces around it are built (the stage machine,
  the skill that offers it work).
- **The weekly improvement.** Once a week an agent reads the transcripts of the week and proposes changes to the
  system. It applies Musk's algorithm in series, one agent per step: question the requirement, delete, simplify,
  accelerate, automate, in that order and never faster before the earlier steps are done. Each proposal names the layer
  its fix goes in (the next section) and a reviewer lowers it to the highest layer that works. Planned.

### The opinions behind it

1. **Fix it in code first.** The order of fixes is: code (make the mistake impossible: one owner for each piece of
   state, one way to do each task, a generated list instead of a copied one), then a static check (lint, test, CI, with
   a failure message that says what to use instead), then prose, then a skill. Prose is only for judgment, because
   nothing fails when an agent skips it. A skill is added only when the mistake has happened twice and no layer above
   covers it. This is the inverted pyramid that Lauren Tan, who wrote pstack, describes. A rule without exceptions
   names what enforces it; without an enforcer it is written as a guideline. Built as the rules in
   Apex's `playbooks/principles.md`; each proposal's `layer` field of the weekly improvement is planned.
2. **Every deciding step is a command, not the model's judgement.** Whether the work
   is good is `apex verify`, which runs the project's checks on a clean tree at the exact commit. How many fix rounds a
   job may spend is `apex rounds`. How many agents of a role run at once is the cap in the configuration, a fixed number that
   `apex wave new` prints; nothing is measured. Which model a launch uses is `apex model <role> <size>`, read from the project's file, never from a
   prompt. Which stage may follow which is `apex stage`, from a table. The orchestrator runs the command and acts on
   what it prints; it does not ask itself the question. Built.
3. **A check is seen to fail before it is trusted.** A test is written first and run against the current code, and the
   failure message is kept. A check that looked at zero things fails. A check that could not run prints
   `NOT RUN, NOT ARMED` and is neither a pass nor a fail; a skipped, neutral or cancelled result from an outside check is
   not green either. The reason: CodeRabbit reports success when it skips a review, and a CI job that times out ends as
   cancelled, not failed. Built: this is the rule of Plasma's own test suite, and `plasma test` exits 77 for a run where a
   test could not run.
4. **Two critiques of every plan.** A pre-mortem comes before the plan: small, fast and cheap, it stops you planning
   work you did not ask for. A post-mortem comes after: much harder, and it asks how each requirement of the plan will be
   verified. An objection is a claim to judge, not something to build: it is checked against the code before the plan
   changes (Every's rule: risk has no natural limit, any design has one more way to fail). A script checks the plan's
   structure first (`apex plan lint`). Built.
5. **You are asked only what is yours.** A question to you is about taste or direction. It comes with the options and
   what each one implies, and you decide; the agent says what it would pick, in its own words, when it has an opinion. What the system can settle alone
   it settles, notes and goes on. Built in the discuss skill.
6. **Whoever checks did not make it.** Reviewers, a verifier that re-checks each finding, and a security reviewer are
   agents other than the executors, and they may find nothing. A dead agent, an empty return or a missing file is a
   failure to report, never "no findings". Built in `apex wave run`.
7. **Every agent gets what its job needs, by path, in its brief.** Once the problem is stated, each launch names the files
   its role reads (the plan and the decisions for an executor, the goal and success criteria for a reviewer), and critics and
   reviewers get files, never the author's reasoning. No text is injected into every agent, so a prompt carries only what
   its agent uses. Built in the brief builders of `apex wave run` and the agent files.
8. **Delete before adding.** What always loads costs the most: a study of repository context files (arXiv 2602.11988)
   found that they tend to lower task success and raise cost. The improvement pass deletes before it simplifies and simplifies before it
   automates. The orchestrator also keeps its own context small by delegating: if it compacts before the post-mortem,
   it delegated too little, and that is a signal. Guideline for now.
9. **Clean by construction.** What the system creates (temporary files, worktrees, toy repositories) it removes
   itself, also when it fails. Anything worth keeping is versioned, never left in a temp directory, and nothing assumes
   an operating system.

### Borrowed on purpose

Most of the design is copied from people who do this well, kept short, and every playbook, skill and workflow names its
source in a `referent:` line.

- **pstack** (Lauren Tan): the layers of a fix, the shape of the playbooks, a plan as a list of boxes, the rule that
  an agent's own report does not count when a verifier disagrees.
- **marshal**: the factory, with a label that opts work in and three fix rounds per job.
- **Every's compound engineering**: the brainstorm that the discuss follows, risk as a claim to judge.
- **Matt Pocock**: grilling for the discuss and ticket-writing for the factory's issues; his sandcastle was studied for
  running agents in containers.
- **GSD**: what Apex replaces, and where its phases and waves come from.
- **Elon Musk**: the five-step algorithm of the weekly improvement.

### What exists today

- **Built, on the default branch:** Apex's skills (`discuss`, `premortem`, `execute`, `heal`, `wayfinder`, `gather-context`, `recap`, `catch-up` and `factory-issue`) and the agents of the pre-mortem, plan and post-mortem; `apex wave run`
  (a part's waves of executors in worktrees, each agent an Orca worker, up to three fix rounds per job, the gate, reviewers, the verifier, the
  security reviewer; the gate is GitHub CI when it can answer and the project's `checks` here when not, and a check CI cannot run goes in `checks_quick`); the project's state under `.apex/`; the stage table;
  the `premortem` and `execute` skills that carry a work item from the close of the discuss to the close of the phase; and Plasma's
  plugin step (`plasma plugin add`, the project's `plugins` list) that installs and configures all of it.
- **Memory:** a project's `memory` backend is claude-mem-lite (a plugin in its `plugins_keep`) or Hindsight (a `memory` field holding its server's `https://` URL and bank,
  wired by Plasma where Hindsight's client is staged); the doctor's `memory` row checks whichever the project has.
- **Retired:** MemPalace, a memory store that was tried and removed.
- **Planned, not built:** the factory's unattended runner and the weekly improvement.

```sh
apex --help                                     # every command, one line each
```

Apex's own README has the command list, the configuration file and the install steps.

## Quickstart

The agent you already have (Claude Code, in Orca) installs Plasma: ask it to, or run the same commands yourself. Each script is in this repository;
download it and read it before you run it, since Plasma never pipes a download into a shell. It checks git and Python (and says the command that installs
a missing one), fetches mise at a pinned version and checks its SHA-256, clones the engine into `~/.plasma/engine`, makes `plasma` resolve in every shell
the agent types in (Git Bash and PowerShell on Windows) and runs `plasma init`, which makes your stack at `~/stack`. It does not install Claude Code, and a
second run changes nothing and says so. `--from REPO` (Windows: `-From REPO`) clones your own stack repository into `~/stack` and installs the
tools and libraries that stack pins, so name only a stack you trust.

### Linux

```sh
curl -fsSLO https://raw.githubusercontent.com/danitrrga/plasma/master/install.sh
sh install.sh                      # ends by saying what it set up and what is missing
```

Then open a new terminal, since the one you ran it in may not find `plasma` yet:

```sh
plasma plugin add danitrrga/apex   # apex, the agentic workflow, is a repository of its own
plasma project add <dir>           # register a project; `plasma new @NAME` then makes a profile for `plasma start @NAME`
plasma doctor                      # what is broken, and how to fix it
```

### macOS

The same commands as on [Linux](#linux), on a Mac with Apple silicon or an Intel processor.

1. Have two things first; `install.sh` stops before it writes anything when one is missing, and says what to run:
   - git, from Apple's Command Line Tools: `xcode-select --install`.
   - Python 3.11.4 or newer, from Homebrew (`brew install python3`) or [python.org](https://www.python.org/downloads/): Apple's own is too old.
     Open a new terminal after installing it.
2. After `sh install.sh`, open a new terminal and run the `plasma` commands there. Unless `~/.local/bin` is on PATH already, the installer adds it at
   the end of `~/.zshrc`. If your shell is not zsh, first add the line to its startup file yourself: for bash (`~/.bash_profile`)
   `export PATH="$HOME/.local/bin:$PATH"`, for fish (`~/.config/fish/config.fish`) `fish_add_path ~/.local/bin`.
3. Start Claude Code from a terminal, not from the Dock. Plasma's hooks run the `python3` of the PATH that Claude Code started with. An app opened
   from the Dock does not get your shell's PATH, so it finds Apple's Python: the hooks cannot run on it, and the command guard then refuses every
   command. `python3 --version` in that terminal must say 3.11.4 or newer, also when you use pyenv or nvm.

### Pinned tools in your own terminals (Linux and macOS)

`config/toolchain.json` of your stack pins tools, and mise installs them. Plasma leaves your shell as it is, so your terminals do not find those
tools until you activate mise. If you want them there, add the line of your shell at the end of its startup file:

```sh
eval "$(~/.local/bin/mise activate zsh)"      # zsh: ~/.zshrc
eval "$(~/.local/bin/mise activate bash)"     # bash: ~/.bashrc on Linux, ~/.bash_profile on macOS
```

If you had mise before Plasma, write `mise` in place of `~/.local/bin/mise`. The cost: mise then picks each version by folder. In a project that
pins a Python older than 3.11.4, `python3` is that old one, and in a Claude Code started there Plasma's hooks do not work and the command guard
can refuse every command. Leave the line out if you use Claude Code in such a project.

### Windows 11

1. Turn on Developer Mode first: Settings > System > For developers > Developer Mode. Plasma links skills with symbolic links,
   which Windows refuses without it; `install.ps1` stops before it clones anything and says so until it is on. Nothing else needs an admin,
   and nothing else needs changing: leave Smart App Control as it is. It blocks mise, which is not signed, so with it on `install.ps1` leaves
   mise out; Plasma and its plugins do not need it (`plasma plugin add` downloads a plugin itself), only a tool you pin in `config/toolchain.json` does.
2. Have Python 3.11.4 or newer, Git for Windows (its Bash is what Claude Code runs commands in), Orca and its command line (`orca` on `PATH`;
   `apex wave run` needs it) and Claude Code. When git or Python is missing, the script prints the `winget install` line.
3. In PowerShell:

```powershell
Invoke-WebRequest https://raw.githubusercontent.com/danitrrga/plasma/master/install.ps1 -OutFile install.ps1
powershell -ExecutionPolicy Bypass -File install.ps1
```

Then open a new terminal, since the one you ran it in may not find `plasma` yet:

```powershell
plasma plugin add danitrrga/apex   # with agy or codex on, it also puts `apex` in ~/.local/bin
plasma project add <dir>           # register a project; `plasma new @NAME` then makes a profile for `plasma start @NAME`
plasma doctor
```

`install.ps1` puts `~/.local/bin` on your user PATH, so every new terminal finds `plasma`. A shell or agent session that was already open keeps
the PATH it started with: the script says so, and until that session restarts it runs Plasma by the full path the script prints.

The scripts and Plasma's own commands do every write the install needs in the two homes, `~/stack` and `~/.plasma`. Any other change there is made with the
agent's file tools, from a session of the Plasma project (`~/.plasma/engine`): the guard refuses a shell write into them.

Then, per project:

```sh
plasma project add ~/code/myproject --apply                         # adopts an existing project: registers it, syncs it
plasma project add myproject --template generic --apply             # or makes one in projects_dir, then syncs it
plasma doctor myproject                                             # each check scoped to it
```

`plasma project add` on a clone that holds `.claude/plasma-project.json` reads the team's setup from that file (it says so and registers the
project with `shared` pointing at it), so a `git pull` brings later changes of the team's setup to you; the file is the team's,
not yours to edit through Plasma.

On Windows Plasma writes Claude Code's hooks in exec form (the Python that runs Plasma, no shell), renders its deny rules in the form
Windows' Claude Code honours, denies Claude Code's PowerShell tool in every project it manages (Claude uses Git Bash, whose commands
the guard reads) and keeps secret files private to your account. Profiles (`plasma start @NAME`), the toolchain and the memory check run there too.
What stays Linux-only for now: the consent window, skill-bench, the shell completion and the prune timer (on Windows a scheduled task, see
[Cleaning up](#cleaning-up)); `plasma doctor` says so. What each harness gets is in `docs/harness-support.md`, and every command and doctor row is
in [`docs/agent-guide.md`](docs/agent-guide.md).

### Your first skill and server

A skill is a folder in your stack's `skills/` (`~/stack/skills/`) with a `SKILL.md`; Plasma links it where Claude Code finds it. Run this in
your own terminal: in a Claude Code project with `command_guard` on, the guard refuses a shell command that writes into `~/stack` or `~/.plasma`, so an agent
writes the file with its Write tool instead (from a session of the Plasma project) and runs only `plasma skills --apply`:

```sh
mkdir -p ~/stack/skills/hello && printf -- '---\nname: hello\ndescription: Say hello.\n---\nSay hello.\n' > ~/stack/skills/hello/SKILL.md
plasma skills --apply                   # links skills/hello into ~/.claude/skills
```

A server is one entry in `config/mcp-registry.json` (a secret as `${NAME}`, also inside a longer value such as
`Bearer ${NAME}`, its value in `credentials/secrets.json`), listed in the
`servers` of a project's file `config/projects/NAME.claude.json`; then `plasma sync --apply NAME` writes it for that
project, and `plasma doctor NAME` checks it.

### Updating Plasma

```sh
plasma update
```

It brings the engine (`~/.plasma/engine`), your plugins, your stack (when `~/stack` is a git repository) and the tools of
`config/toolchain.json` to their newest version, writes the setup of every project again and checks it with `plasma doctor`. With nothing
new it still writes and checks, so running it again finishes an update that was cut off. `plasma update --dry-run` shows what would move and
writes nothing.

- **It goes back by itself.** When the new version is broken, the engine, the plugins and the stack return to the version you had, and the
  command prints the checks that failed and exits 1. A problem you had before the update does not count. A tool that does not install is
  named with what to run and undoes nothing.
- **An open run stops it.** Before it touches anything it asks your plugins whether work is running. An open run is named, and so is a plugin
  that does not answer, with what repairs it, and a project whose file cannot be read, with the file to repair. A plugin that
  cannot be asked is named and stops nothing: look for its open work yourself.
- **What is yours stays.** An engine or a plugin that is a folder of your own does not move, and the command says so first. A stack with
  commits or edits of yours in the way stays as it is, with the commands to type. New pins are written into the stack and never committed:
  the end of the update names the files to commit and push.

Sessions that are open go on working; restart them to give them everything that is new.

The first update from an older version still runs that version's code, so it needs the old commands once:

```sh
plasma update --apply --all
plasma skills --apply
plasma sync --apply --all
plasma doctor
```

**If you build Plasma** and your machine runs the folder you build it in, `plasma update` leaves that engine where it is. A script moves the
machine to a clean copy in `~/.plasma/engine`, which the update keeps new, and your folder stays for building. A clean copy that is there
already is brought up to date. Run it from your folder (on Windows `python`); without `--apply` it only tells what it would do:

```sh
python3 scripts/maintenance/two_copies.py
python3 scripts/maintenance/two_copies.py --apply
```

The way back, and what changes for your folder, is in [`docs/agent-guide.md`](docs/agent-guide.md#8-setup-recipes) under "Two copies".

Your setup is in two homes, outside the engine's checkout, so an update of the engine never touches it: the stack `~/stack` holds your `config/`
(`plasma.json`, the project files, the registry) and `skills/`; the machine folder `~/.plasma` holds `credentials/`, `data/`, `logs/`,
`state/` and the Plasma plugins you installed (`plugins/`). Both are yours; the engine's own git never sees either. To keep the stack
elsewhere (say with your other clones), make `~/stack` a symbolic link to that folder: Plasma and its guard follow the link.

A project file names one `project_path` for every machine that shares the stack. On a machine where the project's folder is elsewhere, make a
link at that path (`ln -s FOLDER PROJECT_PATH`; on Windows `cmd /c mklink /J "PROJECT_PATH" "FOLDER"`), then run `plasma sync --apply NAME`.

`plasma init` checks python, git, `claude`, `pnpm`, `node`, `codex` and `agy`, one line each. It asks one question
for each of Codex and Antigravity that it found: manage its config too. `--yes` takes every detected default,
`--with a,b` and `--without a,b` switch integrations, and `--from REPO` clones a repository into `~/stack` as your stack.
It then writes your data into the two homes: `config/plasma.json` (your switches), a project file for the checkout
itself, an empty MCP registry, `credentials/secrets.json` (mode 600), `config/AGENT-SYSTEM.md` and an empty
`skills/`. When the stack holds `config/toolchain.json`, it names the tools and libraries pinned there and installs them with
`plasma toolchain --fix`, which downloads and can take several minutes. Then it runs `plasma skills --apply`, then
`plasma sync --apply --all`, which installs the SessionStart hook, and last `plasma doctor`. It exits 1 when any of these steps
fails, and the others still run. After a failed toolchain step, finish with `plasma toolchain --fix`, then `plasma skills --apply`.

`plasma project add DIR|NAME [--template T] [--path DIR] [--name NAME] [--writes-tracked-files] [--team] [--plugin P] [--no-guard
--no-guard-reason WHY] [--no-git] [--apply]` sets a project up to the whole system, new or already there. Without `--apply` it prints
the plan (the sections project file, instructions, plugins, `.apex/`, hooks and guards, repository, plugin setup, missing and doctor) and
writes nothing. A step another program refuses (GitHub, a plugin's setup command) is listed under `missing` with its words and the
rest goes on.

- `plasma project add DIR` adopts the folder DIR as it is: it writes `config/projects/NAME.claude.json` in the stack and runs
  `plasma sync --apply NAME`. It refuses a name already registered and a name that is not kebab-case (`--name` gives one). By default
  Plasma writes no file git tracks in the project: no pointer in its `CLAUDE.md`, no `.gitignore` line; `--writes-tracked-files` allows it.
- `plasma project add NAME --template T` makes the project in `projects_dir` of `config/plasma.json` (or in `--path DIR`, which must
  exist) from the template T, one folder of `examples/templates/`: its folder, `git init` (`--no-git` leaves it out), the template's
  `.gitignore` written first, a one-line `README.md`, the project file and the sync. The folder must be new or empty and not a link, is never
  inside the checkout, and in a toy HOME never outside its world; two runs at once take turns, and a failure, TERM or INT after the first
  write removes what the run made.
- `--team` records the team's fields in the checkout's `.claude/plasma-project.json`, which the project file points at; on a clone that
  holds that file, `plasma project add` reads them from it. `--plugin P` (repeat) lists a Plasma plugin of `plugins/`, and each one's setup
  commands run with `--apply`.
- The repository's guard (the repo kit, the ruleset, the review gate's caller and, on a public repository, the Actions policy that allows `pull_request_target`) is set up with the project; `--no-guard
  --no-guard-reason WHY` leaves it out and says why under `missing`. The repo kit of a Node.js project uses npm when its `packageManager` or
  its lock file says npm, and pnpm otherwise. When the folder has a file of its own where the kit has one, the kit writes nothing and `missing` names the file.

`plasma new @NAME` (profiles only, below) makes a session profile; `plasma new NAME` and `plasma new PATH` exit 2 naming `plasma project add`.

## Profiles

A profile is a named variant of one project (`@docs`, `@code`): its own skills, servers, permissions and env, started by flags, so
no file of the project is written and two windows can run two profiles at once. The flags of each command are in [Commands](#commands)
and in its `--help`.

```sh
plasma project add myapp --template generic --apply  # once: the project
cd ~/code/myapp && plasma new @code --apply           # then a profile (asks what no flag answers, in a terminal)
cd ~/code/myapp
plasma list @                        # the profiles this project offers; `plasma list @docs` is one, with its difference from the default
claude @docs                         # a session with profile docs; plain `claude` starts the default as before
plasma switch @code                  # inside that session: claude restarts as code and resumes the conversation
plasma run @code "list your skills"  # from a session or script: one headless run in another profile, only its answer on stdout
plasma config @docs --off skill:grilling --on set:writing      # change one profile's skills and sets (dry-run without a terminal; --apply writes)
plasma new @review --apply           # add a profile to the project of this folder (asks what no flag answers, in a terminal)
plasma doctor myapp                  # where to look when something fails: each check, scoped to the project
```

`claude @docs` needs the shell function `plasma shim` prints; without it, `plasma start @docs` does the same. The completion
(`claude @<TAB>`, commands, projects, `--on`/`--off` values) is a script per shell. Neither is installed for you; each is written once
into the shell's own files (fish shown; `plasma shim --help` and `plasma completion --help` give the zsh and bash lines):

```sh
plasma shim --shell fish > ~/.config/fish/conf.d/plasma-claude.fish
plasma completion fish > ~/.config/fish/conf.d/plasma-completion.fish
```

To undo either, delete the file: `claude` is the binary again.

## How it works

You edit the sources. Every run rewrites the outputs, so a hand edit there is lost.

| You write | Command | Plasma writes |
|---|---|---|
| `config/projects/<name>.claude.json`, `config/mcp-registry.json` (a secret as `${VAR}`), `credentials/secrets.json` (git-ignored) | `plasma sync`, also run by a SessionStart hook for the project you open | the project's `.claude/settings.local.json`, its MCP servers in `~/.claude.json` and, with Codex on, its `.codex/config.toml` |
| `skills/<name>/SKILL.md` | `plasma skills` | a link per skill in `~/.claude/skills` |

`plasma doctor` checks both sides.

A project file, `config/projects/<name>.claude.json`, holds the project's path, the MCP servers it gets from
`config/mcp-registry.json`, the skills and plugins it keeps, permissions, env and hooks. The accepted fields
and their types are `PROJECT_FIELDS` in `plasma/lib.py`, and `plasma sync` names a field of the wrong type,
or one it does not know, instead of guessing.

A folder of agents, with one folder for each, takes a single file for all of them (`"type": "bots"`): every folder directly
below gets the same guard, plugins and permissions, a new one at its first chat. Start from `examples/bots.claude.json`;
[the agent guide](docs/agent-guide.md#a-folder-of-bots) says what such a file may hold.

`plasma sync` writes the per-project keys in `~/.claude.json`, each project's `.claude/settings.local.json`,
the hook rows in `~/.claude/settings.json` (merged, never replaced) and, with Codex on, `~/.codex/` and each
project's `.codex/config.toml`. `plasma skills` writes what belongs to the user rather than to a project: the
online skills, the links in `~/.claude/skills` and each installed plugin's `bin/` entries in `~/.local/bin` (a symlink; on Windows a `<name>.cmd` shim holding the plugin's own `.cmd` text, and for Git Bash, which runs no `.cmd` by its bare name, an sh shim `<name>`; `plasma plugin add` and `remove` run this step too), so Antigravity and Codex find a plugin's command the way Claude Code does by itself; it runs only with `agy` or `codex` on (with neither on, `plasma skills --apply` makes nothing and removes what it made), a file there that Plasma did not write is left alone, and so is a name that already resolves elsewhere on PATH. `plasma doctor`'s `plugin cli` row checks the command resolves from PATH. These files are generated and overwritten on
every run, so edit the project file, not them. The SessionStart hook runs `plasma session-start`, which syncs only
the project you opened, reports only what changed or failed, and always exits 0: a broken sync never blocks a
session. A project marked `frozen` gets nothing.

`plasma/hooks.py` also writes a few hook rows that are safe on any machine: the SessionStart sync, the memory check
and the read scanner. A hook that belongs to one machine (a desktop notifier, a router for one project's files) is
your own row: put it in `user_hooks` in `config/plasma.json`, with its script under your own files.

Next to Orca: Plasma takes out only the hook rows and servers it wrote, matched by exact command, so Orca's own hook
rows and the servers it launches stay, and `plasma doctor` does not flag them. The user-scope `mcpServers` of
`~/.claude.json` is cleared on every run by design (a server there reaches every project): the first sync names the
servers and keeps a copy of them in `~/.plasma/credentials/user-scope-mcp-servers.json` (mode 600, never removed by an uninstall; another server under a name kept there goes beside it as `name-2`), so add the
ones you want to `config/mcp-registry.json` and list them in a project. Each project's servers are rewritten from its project file: do not use Orca's "Move to Orca" on a server Plasma manages, since the next sync
puts it back.

## Integrations

Each one is a switch under `integrations` in `config/plasma.json`. Set it to `true` and run
`plasma sync --apply --all`. Switching one off removes only the entries Plasma itself wrote, never a hook you
installed another way.

| Integration | What it adds | What it needs | Default |
|---|---|---|---|
| `codex` | `~/.codex/skills`, each project's `.codex/config.toml` and `.agents/skills` links (the project's own skills, its extras and the skills of each plugin it lists, a name of your own winning one a plugin holds; a link of exactly the shape `~/.plasma/plugins/<plugin>/skills/<its name>` is Plasma's by its shape, even if you made it by hand; `.agents/skills` is shared by Codex and Antigravity, so a plugin whose `harness` names either is seen by both), so Codex sees the same skills; with `codex_harness` true in `config/plasma.json` also its hook rows in `~/.codex/hooks.json` (the command guard is not one of them) and each project's MCP servers in `.codex/config.toml`, with it false (the default, Codex as a reviewer) neither, and Plasma takes out only what it wrote | `codex` on PATH | off; `init` offers it when `codex` is found |
| `agy` | for Antigravity: your common skills in `~/.gemini/config/skills.json`, the command guard in `~/.gemini/config/hooks.json` (in every folder), read-deny rules for your secret stores in `~/.gemini/antigravity-cli/settings.json`, each project's MCP servers in `.agents/mcp_config.json` (git-ignored) and its `.agents/skills` links, and the agents of a listed plugin whose `harness` names agy in `~/.gemini/config/agents/` | `agy` on PATH | off; `init` offers it when `agy` is found |
| `consent` | one user-scope `PreToolUse` hook row (`hooks/guard_tool_use.py --consent`, `onFailure: block`) that makes a push to a production branch, a command, or an MCP tool that acts on production wait for a yes in a window of its own; production is each project's `production` field and the rules are in `config/gateway.json` | Omarchy and `gum` for the built-in adapter, `python3` | off. Roll back: set `integrations.consent` to `false` and run `plasma sync --apply --all`, which removes the row even when `config/gateway.json` is broken |

## Bring your own skills

Plasma ships **no skills**. Put yours in `~/stack/skills/<name>/SKILL.md` and run
`plasma skills --apply`. Plasma links each one into `~/.claude/skills`, and each project's `skills_keep` decides
which of them a project loads (`["*"]` for all). With two skills, `review` and `release`, a project that lists only `review` gets
`"release": "off"` in its `.claude/settings.local.json`. A project without the key loads every skill; with a `plugins_keep`, and
common skills named in your setup, it gets only those. Your skills live in `~/stack`, outside the engine's checkout, so an update of the engine never
touches them, and you can put `~/stack` under a git history of your own.

Third-party skills come from their own repositories, for example Anthropic's `skill-creator`,
`kepano/obsidian-skills` and `Panniantong/Agent-Reach`.

## Measure a skill: skill-bench

Does a skill make the agent better, and at what cost? `scripts/bench/skill_bench.py` answers with numbers. Each
task in `benchmarks/skill-bench/tasks/` is a small repository, a prompt in the owner's voice and an oracle that
scores the result, plus a correct answer, a second correct answer built differently and the plausible wrong one.
`validate` proves every oracle can fail and can pass before any score is trusted.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/fig-bench-dark.png"><img src="docs/assets/fig-bench.png" alt="skill-bench in five steps: a task such as logic-datetime-02 with its repository and an oracle of 8 checks; validate, where the ideal and alternative answers pass and the naive one fails; the arms, no skill and your skill, k runs each; each run as claude -p in its own config directory; a paired report per task. Arms that ran on different models are refused." width="100%"></picture>

`run` logs in with a long-lived token, not with your own login. Run `claude setup-token` once and store the token under the key
PLASMA_MEASURE_OAUTH_TOKEN in the secret store (credentials/secrets.json); without it `run` refuses to start. `validate` and `report` need no token.

```sh
python3 scripts/bench/skill_bench.py validate          # every task: the ideal and alt answers pass, the naive one fails
python3 scripts/bench/skill_bench.py run --arm none --arm mine=skills/my-skill --k 3
python3 scripts/bench/skill_bench.py report --base none # paired comparison, tokens and time per arm
```

Each run is `claude -p` in its own config directory (no user hooks, skills or `CLAUDE.md`), inside bubblewrap
when installed. Results go to `$XDG_DATA_HOME/plasma/skill-bench/runs/`. Every run records its model id and Claude
Code version, and `report` refuses to compare arms that ran on different models. `calibrate` and `--tasks hard`
keep only the tasks a model can still fail. A project can keep its own tasks, with hidden tests, in
`.bench/tasks/`. The format and the statistics are in `benchmarks/skill-bench/README.md`, the sources and their
licences in `SOURCES.md`.

## Safety

- **Never writes outside its scope.** Only the installed checkout writes: a linked worktree or a plain copy of
  it writes nothing, and a toy HOME may only write its own toy world. Your own `CLAUDE.md`, `AGENTS.md` and
  `.gitignore` in a project are never written by `plasma project add` (a project it makes gets its own, new, `.gitignore`).
- **Dry-run by default.** `plasma sync` without `--apply` lists every file it would write and writes none.
- **Secrets stay in one place.** The registry refers to a secret as `${VAR}`, resolved from the git-ignored
  `credentials/secrets.json`. A server whose secret is missing is not written: `plasma sync` prints a `NOT RUN, NOT ARMED` line naming the secret to add and still writes the project's other servers.
- **No personal data in the public history.** `plasma lint --all` scans every engine file for home
  paths, email addresses, private IPv4 ranges, tailnet host names, private-key headers, access tokens, files over 1 MiB and
  font or image files, except an image pinned by path and sha256 in `PUBLIC_ASSETS` (`plasma/publish.py`) after
  someone has looked at it. An optional `config/publish-deny.txt` adds your own patterns. The hooks in `githooks/`
  run it on every commit, commit message and push.

## Security

Secrets are kept from an agent by two layers:

- **The harness's native deny rules are the primary control.** Plasma writes them for the file tools
  (`SECRET_DENY` in `plasma/hooks.py`); the harness itself refuses the read, whatever the agent typed.
- **The guard is a second, weaker layer** (`hooks/guard_tool_use.py`, a `PreToolUse` hook). It runs in Claude Code, in each
  project whose `command_guard` is true, and in Antigravity (agy), in every folder, while `integrations.agy` is true. **A Codex session has
  no guard**: Plasma never writes it for Codex. With `codex_harness` true a Codex session has only the rules of `.codex/rules/plasma.rules`,
  which forbid common shell reads of the secret stores; with it false it has neither layer. The guard reads the
  words of a command or the path of a file tool and refuses a credential store, a git-hook bypass, a write to the harness's own files, a command that prints a
  stored credential (a keyring entry, a login token as `gh auth token` does, or a server's environment as `claude mcp get` does) and a Plasma command that switches a
  guard off (`plasma config --off option:command_guard` and `plasma uninstall`, with `--apply`): a person runs those two in
  their own terminal. A call it cannot read, or a crash, is refused.

The `Edit` deny rules are native to Claude Code and cover the built-in file tools only; a shell command is not one. K4 in `hooks/guard_tool_use.py`
is the word-matching extra layer for Bash, on while a project's `command_guard` is true: the default for new projects, and
`--no-command-guard` of `plasma project add` opts out. A session of the Plasma project writes `~/stack` and `~/.plasma` with the file tools only: K4 refuses a
shell write into them, and Plasma's own commands (`plasma init`, `plasma sync`, `plasma plugin add`) do the writes a setup needs.

The two layers overlap only for the file tools of Claude Code and Antigravity. For a shell command they run (a read in Bash or
PowerShell), the guard is the only layer.

On Windows the shell is Bash (Git for Windows). The guard refuses another shell started from any tool, Claude's Bash
included (`powershell`, `pwsh`, `cmd`, `wsl`, `%COMSPEC%`), and Claude Code's PowerShell tool outright; the Claude
adapter renders the native deny rule for that tool in every managed project, so there it has two layers. A command that agy runs, which goes to cmd or PowerShell there, is judged by coarse rules on its whole
text: it is refused when it names a protected path or store anywhere, prints a stored credential, starts another shell (`cmd /c`, `powershell`,
`pwsh`, `-EncodedCommand`) or carries a hook-bypass word (`--no-verify`, `core.hooksPath`, `HUSKY=0`).
On Windows any 8.3-shaped word (`CLAUDE~1`, `MCP~1.JSO`) is refused, git revisions included (write `HEAD~~` or a hash): it opens a protected file
under another spelling.

What the guard cannot stop, on purpose: it matches words, it does not run or fully parse a language. Arbitrary
PowerShell or .NET (`[IO.File]::ReadAllText($p)` with a path built at run time), obfuscation (a path built from
pieces, a glob, `-EncodedCommand`, base64), an interpreter one-liner that computes its path (`python -c`,
`node -e`), and a script written in one call and run in the next all get past it. Its test suite lists the known
cases (`KNOWN_GAPS` in `hooks/test_guard_tool_use.py`). Full shell containment needs an OS sandbox, which Claude Code
runs on Linux and macOS and not on native Windows; there the deny rules and the guard are the protection, so keep the deny rules on.

## Commands

```
plasma init [--yes] [--with a,b] [--without a,b] [--from REPO]   first run for a new checkout
plasma project add DIR|NAME [--template T] [--path DIR] [--name NAME] [--writes-tracked-files] [--team] [--plugin P] [--no-guard --no-guard-reason WHY] [--no-git] [--apply]  adopt a folder or make a project, set up to the whole system
plasma new @NAME [--groups [@P:]G,G] [--skills [@P:]a,b] [--server [@P:]N] [--yes] [--apply]  make profile @NAME for the project of this folder (asks what no flag answers, in a terminal)
plasma sync [NAME | --all] [--apply]                         what would change (or change it), per project
plasma skills [--apply]                                      online skills from the manifest, the skill links in ~/.claude/skills, each plugin's bin/ in ~/.local/bin
plasma doctor [NAME]                                         one line per check; exit 1 on a FAIL
plasma prune [--apply]                                       the worktrees whose pull request merged and Orca's hidden throwaway rows: what would go, or remove them (see Cleaning up)
plasma plugin add OWNER/REPO | list | remove NAME | update NAME   add, list, remove or update a plasma plugin (apex is one): a pin of a GitHub repository, or `add NAME --edit PATH` a link to a folder of your own
plasma guard [NAME | --all] [--apply]                        set up the PR guard (auto-merge, the ruleset, the gate's caller PR, and for a public repository the Actions policy that allows `pull_request_target`) in each repository whose settings say `default_branch_protected`: a dry-run unless `--apply`; `plasma doctor` has the `pr guard` row (a FAIL names `plasma guard NAME --apply`; a private repository out of Actions minutes holds every PR)
plasma test [--mutants]                                      every tracked test_*.py, up to 4 at once at nice 19 (--jobs N; 1 is serial; --expect-not-run P,..); a group argument is refused: apex's suite runs in its own repository
plasma toolchain [--fix]                                     the third-party tools config/toolchain.json pins, installed by mise (a plugin pin by plasma)
plasma start NAME [ARGS...]                                  claude started with the environment a launcher of config/plasma.json declares
plasma start @NAME [--dry-run] [ARGS...]                     claude started with a profile of this project, by flags alone: no file of the project is written
plasma list [NAME] [--json] [--names]                        every project with a short card, or one project's full card (where each skill comes from); `--json` says the same as the text
plasma list @ | @NAME [--json] [--names] [--session ID]      the profiles a project declares, or one of them with its difference from the default
plasma config [NAME] [@PROFILE] --on|--off TYPE:NAME ... [--apply|--yes] [--json]   change a project's skills (`skill:`), skill sets (`set:`), servers (`server:`) and options (`option:ui`, `command_guard`, `enableAllProjectMcpServers`), each in the layer that owns it (a common skill in `common_opt_out`, an extras skill in its row, a profile's skill in its row), as many as wanted in one all-or-nothing write; a skill that arrives through a set is refused with the two commands that work; a dry-run without a terminal unless `--apply` or `--yes`, `[y/N]` in one
plasma switch @NAME                                          inside a session started by `plasma start @A` (new, or `--resume UUID`; not `-c`, a title or a bare `--resume`): claude restarts with profile NAME and resumes the conversation
plasma run @NAME "PROMPT" [--model M] [--cwd DIR] [--permission-mode MODE] [--timeout SECONDS] [--json]       one headless session with profile NAME (an agent launching another): only its final answer on stdout (with --json, claude's whole JSON result), `sonnet` unless --model; MODE is default, plan, acceptEdits or dontAsk; the child is sent TERM after --timeout seconds (default 1800) and KILL KILL_AFTER (15 s) later if it ignores it, exit 124, and a plasma run inside a plasma run inside a plasma run is refused
plasma shim [--shell fish|zsh|bash] | --check @NAME         print a shell function `claude`: `claude @NAME` runs `plasma start @NAME` when this project offers that profile (or it is the default label); any other `claude`, `claude @notes.md` (a file mention) included, is the real one, and a plain `claude` is never wrapped nor probed (the probe costs about 33 ms), so in a project with profiles it starts the default as before
plasma completion fish|zsh|bash                          print the completion script of a shell (nothing is installed): commands and flags from the parser, and the projects, this directory's `@` profiles and the `--on`/`--off` values (`plasma config --names`) asked of `plasma` at each tab; `claude @` completes too, every other `claude` word is left to what completed it before
plasma lock [--apply]                                        record the versions mise does not install (plugins, outside skills, MCP packages)
plasma update [--dry-run]                                    everything to its newest version (the engine, the plugins, the stack and the tools), the setup written and checked, and back to the old version when the new one is broken; `--dry-run` shows what would move and writes nothing (see Updating Plasma)
plasma update NAME... [--apply]                              only these: an entry of config/toolchain.json, a plugin or `plasma` (the engine); a dry-run unless `--apply`
plasma update --check [--md]                                 the toolchain pins and the lock as they are now, for release notes (asks upstream nothing)
plasma lint [--root DIR] --all                               personal data in the files the engine publishes (--root: another repository's)
plasma lint --issue FILE                                     the text of an issue before it is published, its title on the first line; exit 2 means it was not checked
plasma metrics NAME [--baseline]                             a project's harness cost, from its Claude Code transcripts
plasma uninstall [NAME | --integration N] [--apply]          take out what plasma wrote (see Uninstall)
```

Every command takes `--help`, and `docs/agent-guide.md` has a section for each. A doctor check with nothing to look at (no skills, an integration that is off,
no toolchain file) prints `SKIP ... NOT RUN, NOT ARMED`, which is neither a pass nor a failure. A check that is
on and broken is a FAIL that names the fix. `plasma doctor NAME` shows only the rows that concern one project.
The `project roots` row fails a project that has skills of its own and sits inside another project's git
repository: Claude Code applies the outer project's settings there too, and the outer "off" wins over the inner
"on". The fix is one repository per project.

`plasma start NAME [ARGS...]` starts `claude` with the environment of the launcher NAME, declared in
`config/plasma.json` as `"launchers": {"orq": {"env": {"CACHE_TAX_AUTOWARM": "on"}}}`: one kind of session carries a
variable and the others do not. It replaces itself with `claude`, passes every argument after NAME untouched
(`plasma start orq --model opus -c`), and lists the launchers when given no name. An unknown name or a malformed
table exits 2; no `claude` on PATH exits 127.

## Cleaning up

Agents leave worktrees behind, and review clones and live tests leave hidden rows in Orca. `plasma prune` lists what it would
remove and why it keeps the rest (a dry-run); `plasma prune --apply` removes it, only from the installed checkout. A worktree goes
only when its status is clean, nothing is using it, it is not locked and GitHub says a pull request from its exact branch merged
into the default branch with no later commit; nothing is ever forced. It needs `orca` and `gh` on PATH (otherwise `NOT RUN, NOT ARMED`,
exit 77). `plasma doctor` has an `orca leftovers` row that warns with the count and says `run plasma prune`; it asks GitHub nothing, so
it judges a merge by your local `origin/<default>`, so its count can differ from `plasma prune`'s (a squash merge is missed there).

To run it on a schedule, nothing is installed for you. Linux: a user systemd timer that runs `python3 bin/plasma prune --apply` hourly.
Windows, an hourly scheduled task, made once by hand from the checkout:

```
schtasks /create /tn "plasma prune" /sc hourly /tr "python <checkout>\bin\plasma prune --apply"
```

## Requirements

- Linux (x64), macOS (Apple silicon or Intel), or Windows 11 with Developer Mode on.
- Python 3.11.4 or newer (Plasma unpacks a plugin with tarfile's data filter), git, and Claude Code (`claude`).
- Optional: `codex` for the Codex integration, `node` for the read-injection scanner hook.

`plasma init` checks each one and says which are missing.

## Uninstall

`plasma uninstall` lists what it would take out; `plasma uninstall --apply` takes it out. It removes what Plasma
wrote and nothing else: each value its ownership record (`~/.plasma/state/owned.json`) says Plasma wrote and
that is still unchanged, then what is Plasma's by construction (the skill links into the checkout, the commands of
your plugins in `~/.local/bin`, a project's `.agents/skills` links, the guard hook entries, the copy of `AGENT-SYSTEM.md`, the pointer block in `CLAUDE.md`,
`~/.cache/plasma`), then Plasma's SessionStart row and last the record
itself. A value you edited stays and is named on a `!` line; a setting Plasma removed falls back to Claude Code's
default, nothing earlier is restored. Your own hooks, permission rules and `.gitignore` lines stay.

It leaves, and says so: any `.bak`
older than the record, the `~/.claude.json.bak` that holds your user-scope servers from before Plasma, what the install script put in
`~/.local/bin` and on PATH, the plugins' marketplace entries in Claude Code, a project's server that has a name of your registry and is not on the record, your credentials, data and stack, and the checkout. Each has the command
that removes it beside it (on Windows for PowerShell), which Plasma never runs.
`--integration N` takes out one integration's share once it is off in `config/plasma.json`; a project NAME (`plasma uninstall NAME`) one
project's, once it is frozen or its file deleted.

## Not a fit?

Plasma is a per-machine registry. If you want configuration that travels with each repository, look at
[rulesync](https://github.com/dyoshikawa/rulesync) and [ruler](https://github.com/intellectronica/ruler).

## Contributing

[`CONTRIBUTING.md`](CONTRIBUTING.md) says how to propose a change and `AGENTS.md` is the guide for working on the engine. Commit with plain git. Before you open a pull request:

```sh
python3 bin/plasma test                   # every test, in sandboxes that never touch your HOME (apex's suite runs in apex's own repository)
python3 bin/plasma lint --all     # no personal data in the engine
python3 bin/plasma init                   # sets core.hooksPath to this checkout's githooks (absolute): the personal-data guard on every commit and push
```

`plasma init` sets `core.hooksPath` for you, also on a machine that is already initialised (it then sets only that path). CI runs `lint`, a fresh-install test and the tests that read the documentation
on every push and pull request, and the engine suite on every push to the default branch. A pull request runs
the suite unless every path it changes is documentation (`.github/scripts/select_suites.py` holds the rules).

## License

Apache License 2.0, see [`LICENSE`](LICENSE), for the whole repository. Third-party notices are in [`NOTICE`](NOTICE).
