# Sources and licences

| Source | Commit to use | Licence | What we take |
|---|---|---|---|
| `cosscom/ui` | `30e2d2bc4fdfa71087dd9d14cb309323023e7fd2` | MIT, "Copyright (c) 2025 coss.com and Origin UI". Whole repository MIT since `890a79a5` (2026-10-28, PR 915); AGPL-3.0 before, so nothing older | every primitive, from `apps/ui/registry/default/ui/` |
| `ski043/marshal-factory-v2` | `641b310ada40535c1968960d925a7ab44d2f217a` | MIT, "Copyright (c) 2026 Jan Marshal" | tokens (`apps/web/src/app/globals.css`), his adapted composites, list keys, shortcuts |
| `sean-brydon/devl.dev` | `4484fc08d1a461c08772b74612e1a2b5f725dcfd` | MIT for devl's own code, "Copyright (c) 2026 Sean Brydon", since `831db675` (2026-10-26) | the origin of most of marshal's composites; named beside him |
| `bklit/bklit-ui` | none | MIT, "Copyright (c) 2026 uixmat" | nothing planned. If a chart is copied from devl's `src/components/charts/`, it needs its own NOTICE entry; its `patterns/` folder has a licence of its own |
| `shadcn-ui/cn` (npm `cn`) | 0.5.2 | MIT | a dependency, as in marshal |
| Geist, Geist Mono | npm | OFL-1.1 | fonts, as a dependency |

Rules
- Never copy `src/components/ui/` from devl: its NOTICE says AGPL-3.0. Do not copy marshal's `ui/` either; take the same file from coss at the commit above. Marshal's 32 coss files differ from that commit only in one import line.
- Before copying a composite, check that no `ui/` code was pasted into it; replace any such part with the coss file.
- `native-select.tsx` of marshal is not in coss: leave it out.

Where each composite comes from (marshal, under `apps/web/src/components/`), with devl's name for it
| Piece | Marshal | devl |
|---|---|---|
| activity list | `job/replay/activity.tsx` (Offset, Line, Expandable, Box, Waterfall, Tool), `job/replay/working-out-loud.tsx`, `activity/activity-list.tsx` | run-replay, working-out-loud |
| plan rail with stats | `job/replay/run-replay.tsx` (StepNode, Plan, Stats, LiveDot, Rolling), `kit/stats.tsx` | run-replay |
| board card, column | `board/board-card.tsx`, `board/column.tsx`, `jobs/status-pill.tsx` | hairline-shell |
| list row | `jobs/jobs-list.tsx` | hairline-shell |
| one-decision inbox card | `inbox/inbox-request.tsx` (Frame, ActionButton), `inbox/inbox-list.tsx` (chips, header, footer) | triage-desk, go-no-go |
| empty state | `empty-pane.tsx` | first-project and others |
| charts | `insight/spend-chart.tsx`, `insight/spend-split-card.tsx`, `insight/spend-table.tsx` (Sparkline), `health/build-bars.tsx` | metric-card, split-card, sparkline-table, uptime-bars |
| command palette | `palette/palette.tsx`, `palette/shortcuts.ts`, `palette/rank.ts` | none named |
| keyboard lists | `kit/use-list-keys.ts` | none named |
