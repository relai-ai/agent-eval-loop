---
name: improve
description: Change an AI agent or LLM application and verify the change. Fix a failing behavior, raise performance against an agreed objective, compare prompts, models or settings, reduce cost or latency, or check a change for regressions. Covers one fix, comparison or bounded improvement effort. Excludes ordinary bugs outside an AI agent.
---

# Improve the agent

## Choose the verification path first

Use the [purpose guidance](../start/template/README.md#establish-the-purpose) to decide what
evidence would answer the request. Inspect existing tests, runners and results.

- **Direct deterministic fix.** Reproduce the defect or missing capability, verify with
  project checks and relevant agent evals as needed, and review the diff proportionally.
  No separate questionnaire, harness, frozen suite or optimization loop is required.
  A prompt-loading test establishes wiring only.
- **Check a change.** Run the available checks that could catch harm. For an existing
  agent suite, follow [regression](references/regression.md).
- **Assess existing results.** A recommendation with evidence limits can suffice. Read
  only the relevant guidance and skip unnecessary experiments.
- **Measured improvement.** Agent performance claims need comparable behavioral evidence.
  Read `relai/README.md` or the bundled [terms](../start/template/README.md#terms). Reuse
  project infrastructure. Use [start](../start/SKILL.md) for missing managed records or
  checkers and [eval](../eval/SKILL.md) for missing measurement capabilities or coverage.
  Follow [improve-loop](references/improve-loop.md) for diagnosis, synthesis and staged
  experiments, plus [cost-latency](references/cost-latency.md) for resource objectives.

On every path, [maintain useful knowledge](../start/template/README.md#maintain-useful-knowledge)
and respect read-only requests.

## Establish the improvement agreement

Reuse the request, project evidence and any covering loop contract. Ordinary improvement
requests seek a delivered change within existing authorization. Apply the shared
[resource policy](../start/template/README.md#resources-and-expectations). Ask only about
unresolved intent, conflicts, missing authorization or changes to these boundaries before
dependent work.

- **Objective and guardrails.** Connect the desired outcome, decision metric and guardrail
  bounds to the case distribution and user priorities. Treat unrelated issue tests as
  guardrails. Clarify conflicts without inventing weights or thresholds.
- **Scope.** Identify permitted files, models, settings, supporting work and exclusions.
- **Resources.** Check required spending and integration limits, including confirmed
  maximum concurrency before parallel runs. If you may make calls outside declared runs,
  such as [single-call tests](references/prompting.md), settle allowance coverage and
  spend recording now.
- **Evidence and delivery.** Reuse agreed check-ins and expectations. Record a provisional
  [measurement and verification plan](../eval/references/measure.md). Default to a branch
  or worktree for review. Use the user's checkout only when authorized. Follow the user's
  [delivery rule](references/improve-loop.md#execute-and-assess), such as delivering only
  confirmed improvements. Without a preference, deliver a likely but unconfirmed leader
  labeled as such, subject to guardrails and review.

Keep the agreement and consequential user choices in `relai/records/improve/plan.json`
(see `relai/docs/files.md`), the covering loop contract or equivalent project records.

Within these limits, choose and explain your experimental plan. Allocate resources across
analysis, candidates and confirmation. Adapt cases, candidate counts, batches, repetitions,
coverage, concurrency and order as evidence and resources change. Record these as your
decisions. Estimates and unsuccessful attempts inform planning without creating new quotas
or approval points. Report exhaustion and ask before exceeding any limit.

For coding-agent evaluations, improve the team's [setup](../coding-evals/references/comparing.md)
in `relai/setups/<id>/` and apply each candidate to frozen tasks without re-freezing.
For [agent-neutral tests](../eval/references/agent-neutral.md), improve one agent's setup
or its code if developed here. Use other agents' scores only as context.

## At each moment of measured work

Read the linked guidance when each step applies. Update the checkpoint each time. For
any inapplicable step, record why there or in the candidate's `changes.md` entry.

- **Starting, resuming or missing earlier context**, including after summarization,
  [recover the checkpoint and latest decisions](references/improve-loop.md#recover-after-interruption)
  before acting.
- **Before the first candidate**, reuse or write each model's
  [instruction profile](references/prompting.md#learn-how-the-model-responds-to-instructions)
  using permitted documentation and authorized single-call tests.
- **When diagnosing behavioral failures**, test the decision point with single calls
  and ask the model why before proposing changes. Follow
  [diagnosis step 2](references/improve-loop.md#diagnosing-and-proposing-changes),
  including its fallback for unavailable context. Confirm benefits with runs.
- **Before choosing a candidate or when none is ready**,
  [widen the options](references/improve-loop.md#generate-and-diversify-proposals).
  For alternatives or revisions, follow [candidate selection](references/candidate-selection.md).
- **Before building**, [plan and challenge](references/improve-loop.md#diagnosing-and-proposing-changes)
  the proposal (steps 6 and 7), including a search for published designs when available
  and permitted. Use [prompting](references/prompting.md) for instruction changes.
- **Before comparing**, [confirm activation](references/improve-loop.md#before-a-measured-comparison),
  check that the comparison can show the predicted effect and run the candidate checker.
- **When maximizing or minimizing**, continue within the agreement even after confirming
  a leader. Build on it when useful and compare against the incumbent too.
- **Before stopping with resources left**,
  [justify stopping](references/improve-loop.md#record-learn-and-decide-what-comes-next).

## Done when

For a direct fix, report verified behavior, checks, delivery location and uncertainty.
For a regression check, report comparisons, regressions and gaps including missing tests
or baselines. For measured work, meet these conditions.

- Compare baseline and candidate runs. Record selection, sampling, baseline reuse,
  differing counts and unmatched cases. Follow the
  [adaptation policy](../start/template/README.md#adapting-supplied-implementations)
  for supporting tools and restore comparability before claiming improvement.
- Follow [Acceptance](references/improve-loop.md#execute-and-assess). Material unmeasured
  risks can block delivery. A [fresh review](references/review-change.md) of the
  delivered diff and evidence must find no blockers. Repeat it after any change.
- Record every attempt in `relai/changes.md` or equivalent history. Update managed
  `relai/STATUS.md`. Report the objective, comparisons, remaining failures, candidates,
  selection basis, spend, delivery location and evidence limits, or why none survived.
  When a recommendation or delivery changes work per run, compare measured cost and
  duration per run with baseline or identify missing measurements.
- For exploration only, report findings, each candidate's tier and remaining verification.
  You may retain promising candidates for follow-up without delivering a change.

## Shared rules

- Confirm activation on the real path. Check cases requiring the opposite behavior,
  downstream effects and other users of shared code or instructions. Limit the change and
  claims to tested behavior where coverage falls short.
- Distinguish in-scope agent crashes you may fix from measurement infrastructure failures.
- Improve observability, signals or feedback speed when useful and authorized. Explain
  benefits, effort and tradeoffs before asking to expand scope or settle an uncovered
  consequential choice. Leave unrelated ideas for follow-up. Report runner gains
  separately from agent gains.

## Additional rules for measured improvement

- Diagnose only from development trajectories. Record benchmark runs with
  `benchmark.py record`. State the experiment's purpose and attribution limits.
  Keep test inputs, answers, evaluator wording and case-specific bypasses out of the agent under the
  [authenticity rule](references/improve-loop.md#diagnosing-and-proposing-changes).
- Separate runtime failures and evaluator errors from behavioral scores. Investigate and
  rerun missing evidence when useful and authorized. Report gaps and assess
  comparability yourself, taking summarizer notices into account.
- Pause optimization against a suspect test. Use [eval](../eval/references/test-design.md#checking-compatible-criteria)
  to investigate separately. Preserve raw scores and disagreement evidence even for
  favorable grades. A score alone cannot establish a defect. Ask when disagreement affects
  acceptance. Preserve criteria and selection rules. Continue unaffected work only while
  the objective and guardrails remain assessable. Repair under the *Frozen tests* rule
  in `relai/README.md` (`freeze.py --begin-repair` once agreed) and restore comparable
  measurements before reuse.
