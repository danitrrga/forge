# One public history; the owner's setup lives in the stack

Superseded by [0031](0031-the-documents-on-a-branch-of-their-own.md) on where the documents are: the branch `apex-docs`, not the default branch. The rest holds.

forge's folder has one git history, and it is public. The engine and fwx's documents of the forge project (`.apex/`) are in it: forge's
default branch is protected, so as fwx says for such a project, the documents ride on the phase's pull request rather than a
`fwx-docs` branch. They are scrubbed of personal data like any engine file (`forge lint`, the public and private lists), but their
dates are kept: in `.apex/` a date records a decision (`DATED_DATA` in `forge/publish.py`). What is not to be published is ignored, not
versioned elsewhere: `.apex/AGENTS.local.md` (the setup of one machine) and the like. The owner's own setup (config, skills, personal
tools and hooks) is the stack, `~/stack`, a private repository of its own; credentials, data, logs and state are `~/.forge`, in no
history.

Supersedes "One folder, two git histories" (the private data history `.forge-data.git`, routed by `forge commit`) and "The data history
is backed up to one private repository": the data history was deleted at the end of phase 14.5, its history not kept (owner: "we don't
need the history"). Its still-used files moved to the stack, the documents agents need were published here, the rest was dropped.

Rejected: a `fwx-docs` branch (fwx refuses `docs_branch` beside a protected default branch); keeping the private history beside the
public one.

Source: phase 14.5, step 4 (2026-12-20).
