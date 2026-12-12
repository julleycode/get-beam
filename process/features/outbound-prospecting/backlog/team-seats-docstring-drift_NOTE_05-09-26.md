---
name: report:outbound-team-seats-docstring-drift
description: "team_member.py and team.py docstrings assert 'There is deliberately NO workspace entity' — stale the moment Phase 1 lands, but owned by uncommitted work in another session; amend only after that feature commits"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: report
  feature: outbound-prospecting
  phase: phase-1
---

# Team-seats docstrings go stale when Phase 1 lands

**Status:** open, deliberately deferred. Created at the outer-PLAN consistency review, 05-09-26.
**Defers from:** `active/outbound-prospecting_02-09-26/phase-01-workspace-prospect-store_PLAN_05-09-26.md`
§Team-Seats Coexistence and its Step E3.
**Acceptance criterion:** none directly. This is documentation correctness, not behavior — but a
docstring that states the opposite of what the schema does is a trap for the next reader.

## The drift

Two docstrings assert there is no workspace entity:

- `apps/api/models/team_member.py:4`
- `apps/api/services/team.py:4`

Both sentences become false the moment Phase 1's `workspaces` table ships.

## Why Phase 1 must not fix them

Both files belong to the **uncommitted team-seats / RBAC work owned by another session**. Phase 1's
blast radius formally excludes all five team-seats files, and the umbrella's hard safety constraints
say so verbatim: "Phase 1 edits **none** of the five team-seats files."

Editing them would also be actively unsafe here. A concurrent session's `git rebase --continue` has
previously swept another agent's edits to tracked files in this worktree — "leave it in the worktree,
don't commit" is not a safe pattern in this repo.

Phase 1's reuse is import-only and needs no edit:

```
apps/api/services/workspace_access.py
  from apps.api.models.team_member import ROLE_ORDER      # models/team_member.py:42
  from apps.api.services.team import get_membership_role  # services/team.py:49
```

## The amendment, when it becomes safe

**Trigger:** the team-seats/RBAC feature is committed AND Phase 1 has landed.

Reword both docstrings to state the real boundary — seats live on `team_members` keyed by owner;
`Workspace` is a separate owner-keyed tenancy container for outbound objects; neither grants
entitlement to the other. G-5 (the long-term workspace-vs-seats boundary) is the operator gate that
would change this again, so keep the wording descriptive rather than prescriptive.

## Definition of done

Both docstrings describe the shipped schema; this note is closed; if G-5 later moves seats onto the
Workspace, that program updates them again rather than reopening this note.
