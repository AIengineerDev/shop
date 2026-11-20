---
description: Drive a spec or a plan through the whole chain — plan, build, verify, review, accept, ship — stopping only at the gates that need a human.
argument-hint: <spec path or plan path>
---

Drive `$1` through every stage of `run-plan`, back to back, in this
session.

## First, work out what `$1` is

**A path under `specs/`** — the spec has been written and human-reviewed, and the
plan does not exist yet. Do stage 0 below, then continue into the chain.

**A path under `plans/`** — skip stage 0 and start at build.

If `$1` is a spec and a matching `plans/NN-*.plan.md` already exists, say so and ask
which to use rather than silently regenerating one over it.

### 0 · plan

Spawn `implementation-planner` with the spec path. It will ask
whether to plan for a single implementer or parallel agent tracks — answer from the
spec's own scope, and say in your report which you chose and why.

Then spawn `plan-verifier` against the **plan** before building.

That check is not ceremony. Nobody is reviewing this plan by hand — that is the
point of this command — and in this repository plans have shipped with import-path
arithmetic that was simply wrong, a helper signature that introduced a fresh
`pnpm arch` violation, and a contract section missing two of the response shapes its
own later phase required. Each was caught by an agent that read the plan against the
code. Catching them here costs minutes; catching them at `accept` costs a rebuild.

If the verifier finds the plan internally inconsistent or missing a requirement the
spec states, **stop and report** — a bad plan is a human decision, not something to
build around. Follow that skill's procedure exactly — the same agents, the same run file,
the same fix loop. This command changes only *who types the next stage*: you do,
instead of waiting for the human.

Run the stages in order and do not stop between them:

1. **build** — `implementer`
2. **verify** — `plan-verifier` on **sonnet**, against the PLAN
3. **review** — `architecture-reviewer` + `/security-review`, then the fix loop
   (review → `implementation-planner` remediation plan → `implementer` → review),
   **at most twice**
4. **accept** — `plan-verifier` on **opus**, against the SPEC
5. **ship** — `doc-writer`, then `engineering-insights`

Update `plans/NN-*.run.md` after every stage, as the skill requires. A fresh chat
must be able to resume from it.

## Stop, and ask, at these four points — they are not yours to decide

- A stage's agent asks a question. Relay it; never answer on its behalf.
- The fix loop reaches round 2 with findings still open. A third round means a
  disputed finding or a fix that keeps moving the problem.
- `accept` reports `not met`. The chain lost a requirement between documents; the
  fix is a new plan, not a remediation phase.
- There is no plan at `$1`, or more than one run is open.

## Two things this command does NOT do

- **It does not write the spec or the plan.** Both are manual steps before it. If
  `$1` does not exist, say so and stop — the answer is to run
  `implementation-planner`, not to improvise a plan.
- **It does not commit, push, or open a PR.** Report what landed and stop.

## Before the review stage, commit

`/security-review` computes its own diff and cannot see untracked files. Committing
the built work first is the difference between a real review and a clean report on
nothing. This has produced a false all-clear twice in this repository.

## In the closing report, in this order

What shipped · the fix loop's final round and whether it closed · **the unverified
acceptance criteria list** · any `not met` still standing.

The third is the one most likely to be forgotten and the one that matters most: no
`test-writer` runs in this chain, so nothing will ever write those tests. State the
list, or the accepted gap silently becomes a false claim.

Then offer `/workflow-retro` in one sentence — and stop. It is
human-invoked only.
