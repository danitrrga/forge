---
title: Add someone else's skill
description: Copy a third-party skill folder into your stack, pin a skill to a Git commit and checksum, or import a group of skills from another stack.
---

Read a skill before you add it. A skill contains instructions your coding agent will follow, and Plasma never checks whether those instructions are safe.

Copy a skill's folder into `~/stack/skills/`, such as `~/stack/skills/release-notes/`, with `SKILL.md` directly inside it. Then link it into `~/.claude/skills/`:

```sh
plasma skills --apply
```

```text
[...]
== plasma: skill links ==
relink_skills: 1 skills | 1 linked, 0 pruned
```

`1 linked, 0 pruned` confirms `~/.claude/skills/release-notes` points to `~/stack/skills/release-notes`.

Plasma treats the copied folder like a skill you wrote yourself. You can edit it freely, and you update it by copying newer files by hand. Run `plasma skills --apply` after copying a folder, because starting a session does not create skill links. On Windows, creating links requires Developer Mode.

New sessions load the skill right away; type `/skills` to check.

## Pin a skill to a repository commit

Choose pinning when you want Plasma to download a skill from a public Git repository, verify its SHA-256 digest, and keep your copy matching the exact commit you reviewed. Pinning requires `mise`, which the Plasma installer sets up.

Describe the archive under `tools` and the skill under `skills` in `~/stack/config/toolchain.json`:

`~/stack/config/toolchain.json`

```json
{
  "tools": [
    {
      "name": "http:anthropic-skills",
      "version": "719bc4d770751e89b8937629f83a2f87bcdef070",
      "track": "latest",
      "why": "the archive the skill skill-creator is copied from",
      "options": {
        "url": "https://github.com/anthropics/skills/archive/{{ version }}.tar.gz",
        "checksum": "sha256:3cce505f5f3ef363856f38535b31374ffff6508a323cfa0c6383a27b7f13e6ae"
      }
    }
  ],
  "skills": [
    {
      "name": "skill-creator",
      "source": "http:anthropic-skills",
      "path": "skills/skill-creator",
      "repo": "https://github.com/anthropics/skills",
      "license_file": "skills/skill-creator/LICENSE.txt",
      "why": "makes and improves skills"
    }
  ]
}
```

Set `version` to a commit hash rather than a branch or `latest`. Omit `path` to copy the entire repository. Every field shown is required except `track`, and a `license` string can replace `license_file`. [Stack settings](/docs/stack-settings/#the-pin-list-toolchainjson) explains the other keys in this file.

The next command downloads the archive from GitHub and checks its digest:

```sh
plasma toolchain --fix
```

```text
[...]
PASS  http:anthropic-skills  719bc4d770751e89b8937629f83a2f87bcdef070 (installed by --fix)
[...]
```

`PASS` confirms the archive downloaded and matched `checksum`.

Copy the skill into your stack and link it:

```sh
plasma skills --apply
```

```text
[...]
skill-creator: created (19 files)
[...]
== plasma: skill links ==
relink_skills: 2 skills | 1 linked, 0 pruned
```

`created (19 files)` and `1 linked` confirm Plasma wrote two places on disk:

- `~/stack/skills/skill-creator/` holds the copied files and a generated `NOTICE.md` recording the repository, commit, and license.
- `~/.claude/skills/skill-creator` links to that folder.

Do not edit files inside a pinned skill folder, because the next `plasma skills --apply` restores the original (`skill-creator: changed: SKILL.md`). Copy the folder under a different name in `~/stack/skills/` if you want to modify it.

## Update or remove a pinned skill

Check GitHub for a newer commit without changing files:

```sh
plasma update http:anthropic-skills
```

Apply the newer commit and its updated checksum:

```sh
plasma update http:anthropic-skills --apply
```

To remove `skill-creator`, follow this order:

1. Remove its entry from `skills` in `~/stack/config/toolchain.json`, and remove `skill-creator` from any project `skills_keep` list.
2. Delete `~/stack/skills/skill-creator/`.
3. Run `plasma skills --apply` to prune the link; if the `skills` entry stays in `toolchain.json`, this command recreates the folder.
4. Remove the archive's entry from `tools` in `~/stack/config/toolchain.json`. A file with no entries is harmless, so you can keep it or delete it.

## Import a group from another stack

If someone shares a Plasma stack as a folder or a Git repository, you can copy a *group* (a folder of skills such as `skills/writing/`) from it:

```sh
plasma import other-stack --group writing --apply
```

Plasma copies the group into `~/stack/skills/` and records where each file came from, without linking them yet. Link the imported skills:

```sh
plasma skills --apply
```

Run `plasma import` later with `--update` to take upstream changes while keeping files you edited.

Every linked skill reaches all projects unless filtered with `skills_keep`; see [Add a skill](/docs/add-a-skill/).

## If something goes wrong

### `plasma skills --apply` says the archive is not installed

```text
! skill-creator: http:anthropic-skills@719b[...] is not installed ([...]) -- run plasma toolchain --fix
```

Plasma tried to copy the skill before its archive was downloaded. Run `plasma toolchain --fix`, then run `plasma skills --apply` again.

### `plasma toolchain --fix` reports a checksum mismatch

```text
[...] failed (exit 1): Actual:   sha256:3cce505f[...]
```

The downloaded archive does not match `checksum` in `~/stack/config/toolchain.json`. For a new pin, inspect the archive before copying the printed `sha256:` digest into `toolchain.json`. For an existing pin, check why the upstream archive changed before updating it.
