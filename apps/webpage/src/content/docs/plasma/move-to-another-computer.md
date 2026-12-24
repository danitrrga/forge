---
title: Move to another computer
description: Track your Plasma stack in a private git repository and clone the same setup onto a second computer.
---

Your Plasma setup lives in `~/stack`. Put that folder in a private git repository on your first computer, then install Plasma on your second computer with `--from` pointing to that repository. Plasma creates no repository and pushes nothing on its own.

| What | How it reaches the second computer |
|---|---|
| Project files, server list, profiles, skills, `plasma.json`, pins | Cloned from your `~/stack` git repository |
| Pinned plugins and tools | Downloaded from `config/toolchain.json` |
| Secrets in `~/.plasma/credentials/secrets.json` | Typed by you in an editor, never in git |
| Browser sign-ins and Claude Code plugins | Signed in or installed on each computer |
| Project repositories | Cloned from each project's own remote |
| Generated agent files, `~/.plasma/state`, `logs`, `data`, chat history | Regenerated locally or kept per computer |

To share one repository with teammates, see [Set up a team project](/docs/set-up-a-team-project/).

## Put your stack in git

On your first computer, check that no file hardcodes your home folder path:

```sh
plasma doctor
```

Look for `PASS` on `portable config`. Also check `~/stack/config/mcp-registry.json` so every key or token uses a `${NAME}` placeholder.

Initialize git in `~/stack` and commit it:

```sh
cd ~/stack
git init -b main
git add -A
git commit -m "my stack"
```

`~/.plasma/credentials/` sits outside `~/stack` and is ignored by `.gitignore`.

Create an empty private repository on GitHub or another git host, since `~/stack` lists your project and server names. The next command pushes your stack to that remote:

```sh
git remote add origin git@github.com:you/stack.git
git push -u origin main
```

Keep `-u` so `plasma update` knows which upstream branch to pull from later.

## Set up the second computer

Install git, Python, and Claude Code, sign in to Claude Code, give git access to your private stack repository, and turn on Developer Mode on Windows.

Download `install.sh` or `install.ps1` first; see [Install Plasma](/docs/install/). The next command downloads Plasma, clones your stack from the remote, and installs every tool and plugin pinned in `config/toolchain.json`. Pass only a repository you trust:

```sh
sh install.sh --from git@github.com:you/stack.git
```

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -From git@github.com:you/stack.git
```

```text
cloned [...]/stack.git into ~/stack
[...]
relink_skills: 1 skills | 1 linked, 0 pruned
[...]
== shop.claude.json  (1 servers) ==
   ~/code/shop: not on this machine -- nothing written
```

Open `~/.plasma/credentials/secrets.json` in an editor and enter the values for each `${NAME}` your servers use.

Clone the projects you want on this computer into the same paths used on the first computer:

```sh
git clone ADDRESS ~/code/shop
```

Projects you do not clone are skipped safely. Link your skills, sync every present project, and check health:

```sh
plasma skills --apply
plasma sync --all --apply
plasma doctor
```

Sign in to any browser-authenticated tool server in its project folder with `claude mcp login NAME`. For the Claude Code plugins listed in `plugins_keep`, add each marketplace with `claude plugin marketplace add SOURCE`, then run `claude plugin install NAME@MARKETPLACE`.

## Put a project in a different folder

Each project file stores one `project_path` for all computers. Do not edit `project_path` on the second computer, or the first computer breaks on its next pull. Instead, create the parent folder if needed and link the expected path to the real folder, for example `~/work/webshop` at `~/code/shop`:

```sh
ln -s ~/work/webshop ~/code/shop
```

```powershell
cmd /c mklink /J "%USERPROFILE%\code\shop" "%USERPROFILE%\work\webshop"
```

Then run `plasma sync shop --apply`.

## Leave something out on one computer

Both computers read the same stack, so by default both get everything in it. You can still have something on one of them only.

- **A tool server that needs a secret**: do not write the secret into `~/.plasma/credentials/secrets.json` on the other computer. The sync leaves that server out there, says so, and writes the rest.
- **A tool server that is a program**: do not install the program on the other computer. On Windows the sync leaves the server out and says so. On Linux and macOS it does this only when `command` is a path.
- **A pinned tool**: name the systems that get it, for example `"os": ["linux"]`, in its entry in `config/toolchain.json`. The other names are `macos` and `windows`. Two computers with the same system get the same tools.
- **A project**: do not clone it.

A missing secret in the `env` field of a project file is different: the sync ends with an error until the secret is there; see [Project settings](/docs/project-settings/#env).

## Keep both computers in sync

After editing `~/stack` or running `plasma config --apply`, `plasma project add --apply`, `plasma plugin add`, or `plasma update`, commit and push `~/stack`. Update plugins on one computer only.

The first two commands below contact your remote and download any newly pinned tools or plugins. On the other computer, run them in order:

```sh
git -C ~/stack pull --ff-only
plasma toolchain --fix
plasma skills --apply
plasma sync --all --apply
plasma doctor
```

`plasma update` does all of this in one command, but it also moves tools and plugins to versions the first computer may not have.

## If something goes wrong

### `~/stack` already exists

```text
! plasma init: already initialised -- run plasma doctor
```

An earlier install created `~/stack` with `config/plasma.json` (an uninitialized folder prints `! plasma init --from: ~/stack holds files already -- nothing written`). Move or rename `~/stack`, then run `plasma init --yes --from git@github.com:you/stack.git`.

### Both computers changed the stack

```text
! stack: ~/stack has local commits that its upstream lacks [...]
```

Put your commits on top of the incoming ones, then push:

```sh
git -C ~/stack pull --rebase
git -C ~/stack push
```

If git stops with a conflict in `config/toolchain.json`, both computers updated the same part. Take the incoming version, because the next `plasma update` finds the newest one again:

```sh
git -C ~/stack checkout --ours config/toolchain.json
git -C ~/stack add config/toolchain.json
git -C ~/stack rebase --continue
```

Do the same for `config/plasma.lock.json` if git names it. During a rebase, `--ours` means the incoming version.
