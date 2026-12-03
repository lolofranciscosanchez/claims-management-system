# Jira backlog import

`backlog.csv` contains 8 epics and 31 stories/tasks (≈99 story points), ready to import into a **Jira Cloud Free** project.

## Jira keys vs `Issue Id`
The `Issue Id` column only links items during the import (e.g. a story to its epic). **It is not the Jira key.** Jira numbered the imported items itself:

| Items in `backlog.csv` | `Issue Id` | Jira key | Example |
|---|---|---|---|
| Epics | 1–8 | Issue Id **+ 1** → `CMS-2` … `CMS-9` | Claims API: Issue Id 4 → `CMS-5` |
| Stories and tasks | 100–130 | Issue Id **− 90** → `CMS-10` … `CMS-40` | Load seed data: Issue Id 108 → `CMS-18` |

Items created later directly in Jira are not in the CSV and continue from `CMS-41` (US-08b, split from US-08 in Sprint 0).

Always use the Jira key in branches, commits, PRs and documentation (e.g. `feature/CMS-18-seed-data`, `CMS-24` for the catalog endpoints).

## Labels
- `sprint-0` … `sprint-4`: suggested sprint (see `docs/agile/sprint-plan.md`).
- `hands-on`: done by me personally (process modeling, key SQL, core business logic).
- `agent-review`: implemented with an AI coding assistant and reviewed by me.

## How to import
1. Create a Jira project → **Scrum** template → key **`CMS`**.
2. ⚙ Settings → **System** → **External system import** → **CSV** (or, in team-managed projects, *Import work items* from the project's `...` menu).
3. Upload `backlog.csv`, encoding UTF-8.
4. Map fields: `Issue Id` → Issue Id, `Parent Id` → Parent Id, `Issue Type`, `Summary`, `Description`, `Priority`, both `Labels` columns → Labels, `Story Points` → Story point estimate.
5. Create Sprint 0 … Sprint 4 on the backlog and drag tickets according to their `sprint-n` label.
