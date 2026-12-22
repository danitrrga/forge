# A part's agents run as Orca workers started by fwx wave run

A part's agents run as Orca workers started by the deterministic command `fwx wave run`, not through Claude Code's Workflow tool. The Workflow runtime has no shell, so every command needed an agent of its own; a Python driver keeps the control flow deterministic and on disk, and every worker is visible in Orca.

Rejected: a Workflow script with runner agents; the session driving each wave by hand; a coordinator agent per part.

Source: .apex/adr.tsv A3 (2026-11-25)
