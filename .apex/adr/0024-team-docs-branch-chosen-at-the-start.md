# A team's docs branch is chosen at the start

A team project can keep its `.apex/` documents on a shared branch (`fwx-docs`) instead of the default branch, a project setting off by default (phase 09, D35). The docs branch is chosen at the start: with `docs_branch` on, a clone's `.apex/` is set up once as a worktree of `fwx-docs`, and documents publish there; no code moves documents between the default branch and `fwx-docs`: switching a live team is a short written procedure, and fwx refuses to set up or publish while `docs_branch` disagrees with where origin's documents are. Owner, 2026-12-11 (D38): "a" (choose it at the start).

Rejected: a live switch, strict or reconciling (D37, and the carrying switch of D36).
