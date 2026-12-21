---
name: loop
description: Continuously improve an AI agent under one agreement, repeating intake of new traces, feedback and evaluation results, experiments and verified changes, with approvals agreed up front. Use for continuous, autonomous or multi-iteration improvement as new evidence arrives, not for one fix or one evaluation run. Excludes scheduled prompts and polling.
---

# Loop: learn from new traces, fix, repeat

Coordinate `discover`, `eval` and `improve` under one contract. Inspect existing evidence
and runners. Read `relai/README.md` or the bundled [terms](../start/template/README.md#terms).
Use [start](../start/SKILL.md) only for needed managed records. Reuse project records
that preserve authorization, decisions and evidence instead of duplicating state.

## Two levels: learning iterations and experiments

- An **iteration** starts with a learning opportunity, such as new inputs, an unresolved
  question or a useful experiment on existing evidence. An investigation alone may
  produce [durable knowledge](../start/template/README.md#maintain-useful-knowledge).
- An **experiment round** within an iteration can include diagnosis without a patch.
  Count these rounds toward any round cap and track candidate attempts separately.
  Accepted changes become the incumbent. Keep other experiments isolated.

## Done when

- Save the approved contract in `relai/records/loop/state.json` (see `relai/docs/files.md`)
  and note it in `decisions.md`. Append each iteration to `iterations` and record each
  attempted candidate and decision in `relai/changes.md`.
- Support improvement claims with comparable objective and guardrail evidence, including
  the reason for reusing any baseline. For investigations, record findings and limits.
- At a [stopping condition](#stopping-conditions-and-recovery), update project records
  and report iteration triggers, experiments, candidates tried and kept, tiers, regressions
  and reasons for rejection. Include objective and guardrail evidence and limits, resource
  measurements, total spend, user decisions, benchmark coverage and delivery location.
  Report the benchmark final split only when authorized.

## Establish the loop agreement

Reuse a covering contract or establish one before starting. Apply the shared
[purpose guidance](../start/template/README.md#establish-the-purpose) and
[improvement agreement](../improve/SKILL.md#establish-the-improvement-agreement) to set
the objective, guardrails, bounds, evidence requirements, scope and delivery rule.
Carry decisions forward. Ask only about uncovered consequential choices and changed
boundaries before dependent work. Include the following in the contract.

- **Inputs.** Specify trace sources, suites and benchmarks, including any held-out sample
  and batch size per iteration. For [model triage](../discover/references/trace-triage.md),
  establish provider, model and permission to send trace text. With permission and
  budget, triage beyond the pilot size (`--yes` for the example script).
- **Length and budget.** Set an iteration limit or run until nothing new remains.
  Include any experiment limits per iteration. Set an overall ceiling and any
  per-iteration limits covering trials, judges and triage. Apply the
  [resource policy](../start/template/README.md#resources-and-expectations) at checkpoints
  and choose [measurement effort](../eval/references/measure.md) per decision.
- **Questions.** Recommend asking about ambiguous intent, conflicting requirements,
  irreversible or safety-sensitive behavior, judge disagreements with user verdicts,
  and product policy. Use the [interaction guidance](../start/template/README.md#working-with-the-user).
  Include routine decisions in the digest.
- **Approvals.** With `delegated` (default), fresh independent reviews cover scenario
  tables, grader previews and task lists under the shared delegated approval rules.
  With `supervised`, the user approves each scenario table, grader preview and kept
  change individually. Carry this choice into the build skills.
- **Check-ins.** Send a short digest after every iteration (default) or only at the end.
- **Watch mode** (optional). On the user's schedule, check the trace source and start
  an iteration only for new traces or answers. Exit quietly if nothing changed.
  Account for any host or model usage.
- **Delivery.** Accumulate kept changes on a branch for review by default. Use the
  user's working tree only if the contract permits it.

## The locked kernel

Within an iteration, hold comparison conditions, frozen tests, evaluators, held-out set,
acceptance and delivery rules stable. Change these or the budget only with covering
authorization. Follow the [adaptation policy](../start/template/README.md#adapting-supplied-implementations)
for in-scope implementation changes. Changes to measurement meaning need controlled
repair and a comparable baseline. Add tests only at iteration start after fresh review
and freeze. Measure the incumbent on them before comparing candidates.

## Suggested learning flow

Adapt the order, repeat or skip activities within the contract and stage rules. Load
guidance as needed. With adequate evals, start at improvement and return to discovery
if ambiguity emerges. Record adaptations affecting evidence, scope or delivery.

0. **Identify the opportunity.** Check new inputs, missing coverage and measurements,
   and existing evidence. If [generating proposals](../improve/references/improve-loop.md#generate-and-diversify-proposals)
   reveals no useful work, stop or wait in watch mode.
1. **Intake.** [Triage new traces](../discover/references/trace-triage.md) by trace ID.
   Read new feedback and answers.
2. **Filter by usefulness.** Archive routine runs. Update the wiki with settled requirements,
   risks and near misses. Propose reproducible tests from user corrections, coverage gaps,
   co-occurring weak signals or harder variants of passing tests. Record pending decisions
   in open questions or `feedback.md`. Ask together while continuing independent work.
3. **Grow the tests.** Use [eval](../eval/SKILL.md) to test the strongest proposals in
   both directions under relevant conditions. Follow contract approvals before freezing.
   Held-out tests are optional under the split rule.
4. **Establish starting evidence.** Reuse comparable incumbent runs or measure gaps.
   On benchmarks use exact development selections (`benchmark.py batch --case-ids ...`)
   and any agreed held-out sample. Reserve the final split for final assessment.
5. **Experiment.** Follow [At each moment of measured work](../improve/SKILL.md#at-each-moment-of-measured-work)
   and [improve-loop](../improve/references/improve-loop.md), including candidate selection.
6. **Verify delivery.** Compare before and after, check regressions and obtain fresh
   review of the actual diff.
7. **Accept or roll back.** Apply [Acceptance](../improve/references/improve-loop.md#execute-and-assess)
   and the delivery rule to the iteration's combined changes. Preserve the last accepted
   incumbent and tier, record rejected candidates, and reverify and review any revised diff.
   Each accepted iteration starts a new generation.
8. **Record and report.** Update `state.json` and `relai/STATUS.md`. At the agreed check-in,
   summarize the trigger, learning, tests added, experiments, candidate outcomes, comparisons,
   limitations and cumulative spend. Ask pending questions using the shared
   [reviewable handoff](../start/template/README.md#working-with-the-user). Raise blockers
   immediately. Seek explicit deferral and revisit deferred items when relevant.

## Stopping conditions and recovery

Stop at the agreed objective or limits, on user request, when judgment blocks all work,
or when no worthwhile authorized experiment remains after generating proposals. Follow
[improve-loop](../improve/references/improve-loop.md#record-learn-and-decide-what-comes-next)
for stalls, extensions and reasons for stopping with resources left.

After interruption or summarization, reread
[At each moment of measured work](../improve/SKILL.md#at-each-moment-of-measured-work)
and [reconcile the checkpoint with evidence](../improve/references/improve-loop.md#recover-after-interruption).
The loop summary cannot establish execution or acceptance. Never restart on unchanged
inputs to reset a round cap.
