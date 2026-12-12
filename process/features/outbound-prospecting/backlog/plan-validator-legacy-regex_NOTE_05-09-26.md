---
name: report:plan-validator-legacy-regex
description: "Harness defect (not outbound-prospecting): validate-plan-artifact.mjs legacy-shape regex; a quick fix was in flight from another agent on 05-09-26"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: report
  feature: outbound-prospecting
  phase: cross-phase
---

# `validate-plan-artifact.mjs` legacy-shape regex defect

**Status:** **fix in progress 05-09-26** — a separate agent was applying a regex fix to
`.claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs` concurrently with the
outer-PLAN consistency review that filed this note.
**Scope:** harness defect. It is **not** an outbound-prospecting defect and gates nothing in this
program.
**Filed from:** the outer-PLAN consistency review of
`active/outbound-prospecting_02-09-26/`, 05-09-26. Recorded here because this program is the one
that ran the validator across nine artifacts and would be the first to notice a regression.

## Why it is recorded rather than fixed here

The consistency review is a plan-reconciliation pass with no mandate over `.claude/skills/`, and a
second agent was already editing the exact file. Two writers on one script is the collision this
program's own registry rules exist to prevent.

## Impact on this program: none observed

All nine outbound-prospecting artifacts validate at **0 failures, 0 warnings** both before and after
the reconciliation pass:

- `outbound-prospecting-umbrella_PLAN_05-09-26.md` — plan-artifact + umbrella-artifact validators
- the eight `phase-*_PLAN_05-09-26.md` files — plan-artifact + phase-stub validators

## What a future reader should check

If a plan artifact in this repo validates green but is structurally wrong (or red but structurally
fine), and the shape involved is a **legacy** plan layout (flat `PLAN.md`, `plan.md`, `phase-*.md`
rather than the `{slug}_{date}/` task-folder convention), suspect this regex before suspecting the
plan. Confirm against the current script; the concurrent fix may already have landed.

## Definition of done

The regex fix is committed; the validator is re-run across this program's nine artifacts and still
reports 0 failures; this note is closed.
