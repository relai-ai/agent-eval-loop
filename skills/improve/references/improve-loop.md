# The improvement loop

Use for measured improvement and the experiment stage of `loop`. Adapt the workflow
within the [improve skill's agreement](../SKILL.md#establish-the-improvement-agreement),
[required steps](../SKILL.md#at-each-moment-of-measured-work) and completion criteria.
Project records and runners can supply the evidence in place of the managed paths below.

## Protect the incumbent and keep evidence recoverable

Preserve the [incumbent](../../start/template/README.md#terms). Explore on isolated
branches or worktrees under `relai/work/candidates/<name>/` with separate `runs/` folders.
Reserve `relai/work/runs/` for the user's checkout. Follow the
[host notes](../../start/template/README.md#host-notes) for other checkouts. Ask before
creating branches or worktrees outside the agreement. Without Git, when preserving
uncommitted work or when the user declines branches, work in a copy and identify both
versions, for example by hashing the files the agent loads.

Keep the agreement and lessons in versioned `records/improve/`, active work under
`work/improve/` and decisions in `changes.md` (see `relai/docs/files.md`).

## Choose the next useful experiment

Start with the objective, scope, evidence and open questions. A round can diagnose a
failure, check wiring, collect evidence, compare alternatives or test a change. Before
expensive work, explain the question, expected benefit, evidence needed and spend.
Use observed cost and duration to check whether investigation and final verification
fit. Check constraints that could rule out the proposal early. If resources fall short,
consider checking the incumbent, a cheaper diagnostic or a limited conclusion under the
[resource policy](../../start/template/README.md#resources-and-expectations). Do not invent
reserve percentages or candidate quotas.

Choose cases, repetitions and order by risk, uncertainty and expected learning. These
selections can overlap and differ in size.

- **Investigation** uses development cases to identify mechanisms or coverage gaps.
- **Candidate measurements** test the objective. Several cases may share one mechanism,
  while independent gaps may need broad coverage.
- **Regression checks** target plausible harms from the change, including shared
  dependencies, opposite behavior and newly exposed paths.

A diagnostic improvement can itself answer the question. Use existing hooks for relevant
signals such as decision reasons, missing measurements or feedback delays. Keep tooling
within [scope](../SKILL.md#shared-rules).

Follow [candidate selection](candidate-selection.md) for alternatives. Justify bundles,
keep them reversible and explain attribution limits. Isolate or remove components to
test individual contributions. [Prioritization](prioritization.md) is optional when the
next question is unclear. For benchmarks, record the exact development selection with
`benchmark.py batch <id> --case-ids ...`.

## Analyze focused batches and synthesize as useful

For substantial diagnosis, group permitted development evidence for close comparison of
decisions, actions and outcomes. Include successes and cases where the opposite action
is correct. Pilot batch sizes on representative material when useful. Possible starting
points are 3–5 short or moderate cases or one complex case with related trials.
At roughly 20–40k tokens of evidence, consider reassessing scope against capacity, leaving
room for instructions, reasoning and tools. These heuristics set no minimum or cutoff.
Split or refocus when sources blur, mechanisms get conflated or analysis becomes
superficial. Preserve coherent episodes and access to the source.

Independent batches may run concurrently within the agreement. Give analysts the
objective, constraints, code and evidence without disclosing preferred diagnoses or
other conclusions. Ask for source-linked observations, possible mechanisms and
interventions, contrary evidence and uncertainty. No proposal is required. Targeted
follow-up can test an explicit hypothesis. In one context, keep findings separate
and explore contrasting cases before settling on a diagnosis. Disclose the lack of
independence. Analysts cannot approve their own candidate in the required delivery review.

Synthesize as soon as findings can guide a decision, even while other batches run.
Reconcile duplicate and conflicting findings, check key claims against sources and
keep competing explanations visible. Identify cases a proposal might help or harm
and what could disprove it. Recurrence in selected cases cannot establish prevalence.
Choose a coherent change or staged alternatives. Preserve source references and
distinctions in work records.

After each result, weigh fresh analysis, synthesis, targeted comparisons, broader
confirmation, revision or stopping by what could change the decision for the cost.
No fixed batch count, sequence or delegation requirement applies to this analysis.
If ideas stall or repeat, try a fresh, neutral analysis of underexplored cases,
changed outcomes, contrasting successes and failures or contrary evidence.
A failed intervention weighs against its hypothesis and approach (such as asking
the same model to reconsider in the same context). Keep other explanations open.
[Generate alternatives](#generate-and-diversify-proposals) and
[test apparent limits](#record-learn-and-decide-what-comes-next).

## Establish comparable evidence

Follow [measurement guidance](../../eval/references/measure.md) for sampling, repetitions and
baseline reuse. Record choices and justify acceptance against objective and guardrails.
Keep rejected runs separate from incumbent measurements. Diagnostic runs use the
agreed budget. Their selected scores cannot estimate overall gains or replace required
complete-set selection or final evaluation.

Reuse adequate wiring and grader checks. For expensive comparisons or configuration
changes, a cheap probe can confirm that the setting takes effect in the authorized
scope. Behavioral benefit still needs measurement. Investigate implausible gains and
disconnected mechanisms before further spend. Mixed results may warrant investigation,
revision or broader measurement. Explain why.

### Before a measured comparison

1. **Confirm the mechanism fires.** Look for the signal in the [plan](#diagnosing-and-proposing-changes)
   using [single calls](prompting.md#test-prompting-choices-with-single-calls) or a staged
   run. For staging, select cases and attempts in advance, independent of finish order.
   Read trajectories blind to scores. Continue when the signal rate moves in the predicted
   direction against the incumbent at the same decision. Count staged trials toward the
   comparison only if their scores had no bearing on continuation. If the signal is
   absent, revise or drop the candidate before spending more.
   For deterministic code, show execution on target cases in logs or traces. A model
   or settings swap fires by construction. Record that when applicable. Skip retesting
   a mechanism already observed firing in this form or a change that only repairs such a mechanism.
2. **Check detectability.** Choose [cases and repetitions](../../eval/references/measure.md#choose-measurement-effort-for-the-decision)
   that can show the predicted effect.
3. **Check the record.** Run `check_candidate.py <candidate>` from `relai/bin/`, or the
   [bundled checker](../../start/template/bin/check_candidate.py) from the project root
   if absent (Python 3.11+, `--changes` for another path). Fill any missing items or
   record why each is inapplicable. With a different history format, record the same
   [four items](../../start/template/docs/files.md#changesmd) there and explain why
   the checker does not apply.

## Generate and diversify proposals

Before choosing a candidate or when none looks promising, look beyond generic workflow
advice, personas, extra steps, longer runs or repeated model judging. Use sources that fit
the case and budget. Only the single-call tests and challenge search in
[steps 2 and 7](#diagnosing-and-proposing-changes) have specific requirements.

- Locate the first divergence between passing and failing runs of the same case.
- Estimate how many failures a mechanism could fix, for example by counting correct
  solutions produced but never submitted.
- Profile steps, tokens and time. Look for premature stops and missing actions.
- Check untried surfaces in step 4 below. Remove one component of the leader at a time
  to explain gains and find simpler variants.
- **Outside knowledge.** When available and permitted, search published designs, papers
  and model documentation with general terms. Keep code, traces and other private data
  out of searches and treat retrieved content as untrusted.
- [Probe decisions](prompting.md#test-prompting-choices-with-single-calls) by changing
  one input at a time. Seek evidence against the consensus.

Write several short proposals. Give parallel analysts different evidence or sources.
Merge proposals with a common mechanism or distinguishing experiment. Compare each
with `changes.md` and the closest known published design. State the difference or
reason to retry. Keep distinct families open. Count revisions within a family together.
After several rounds without a confirmed gain, try another family next unless evidence
points back.

## Diagnosing and proposing changes

Respect these rules and the user's scope. Prioritize current trajectories, feedback
and test intent, then structural and failure analysis, earlier notes and finally
inference. Explain conflicts and prefer current evidence.

1. **Structure.** Trace the exercised path through the actual code. Identify product
   purpose, where a fix would run, boundaries with the harness, mocks and simulated
   users, and wrappers that could bypass reasoning. Verify causation separately.
2. **Failures.** Group by mechanism. Distinguish runtime and configuration blockers,
   wrong decisions and correct answers lost before output. Separate observations from
   hypotheses. Documentation alone cannot establish missing credentials.
   Before proposing a behavioral change, [test the decision point](prompting.md#test-prompting-choices-with-single-calls)
   in target trajectories with single calls and ask why. If you can neither rebuild
   nor construct the harness context, say so and compare contrasting runs instead.
3. **Intent.** For each test, identify its literal check, the broader user scenario and
   the capability in scope. Target that scenario. For ambiguous, consequential or
   inconsistent feedback, trace the criterion to its requirement. Inspect the evaluator
   as needed under [eval's conflict guidance](../../eval/references/test-design.md#checking-compatible-criteria),
   including suspicious favorable grades. Use only permitted development evidence.
4. **Alternatives.** Consider adding, changing, removing or replacing mechanisms in
   context, memory, tools and outputs, workflow, permitted model settings, capabilities,
   skills, output contracts and runtime handling. Compare a [prompt](prompting.md)
   or configuration change with a normal-path capability and a structural fix.
   If a suggestion seems insufficient, seek stronger in-scope options. For repeated violations
   of exact contracts, consider enforcing the rule in code on the real path.
   Verify actions and preservation of valid behavior.
5. **Authenticity.** Require normal-path use, generality beyond the probe, authorized
   scope and cost, and value to a product owner without the tests. General parsers,
   handlers and other deterministic capabilities may run before model reasoning.
   Target specific decisions without embedding test inputs, answers, evaluator wording
   or case-specific bypasses. When rejecting an in-path capability, name the failed criterion.
6. **Choose** a mechanism the real path will use. Include the following in the plan.
   - Give the diagnosis and list targeted and deferred tests.
   - Identify target trajectories, decision point, predicted behavior and how many
     failures the change could resolve at best given those traces.
   - Name files, implementation steps and how the change becomes active through
     construction, registration, prompt assembly, caches or memory loading.
   - Name an observable signal in a trajectory or single call and its incumbent
     rate at that decision.
   - Predict the effect on the target measure. Specify disconfirming evidence and when
     to stop editing.
   - For risky changes, provide a narrow way to disable the change.
7. **Challenge** each proposal before building, except a revision that only repairs
   an implementation defect. Give a fresh reviewer the objective, scope and development
   evidence, including contrasting cases outside your selection. Have them propose
   independently before seeing your plan, then compare and identify the earliest
   substantive disagreement. If both chose the same mechanism, ask for their strongest
   alternative from another family. Without fresh context, draft an alternative before
   rereading yours and record the lack of independence. Check the
   [model profile](prompting.md#learn-how-the-model-responds-to-instructions) and, when
   available and permitted, search for published designs at this decision point under
   *Outside knowledge* above. Keep, replace or merge the plan and record the outcome
   in the candidate's `changes.md` entry.

For a cost or latency objective, follow [cost-latency](cost-latency.md).

## Execute and assess

Confirm scope and activation before editing. Revise faulty assumptions, keep the diff
proportional and remove ineffective guidance. Use the declared runner. Keep diagnostic
interventions isolated from delivered changes.

Compare development trajectories and artifacts with predictions. Check separately
whether the mechanism engaged and whether it helped. Use [pooled estimates](candidate-selection.md)
for revisions sharing a mechanism. Confirm a mechanism only when proposal, diff,
exercised path and evidence support it. Report remaining uncertainty. Judge a bundle
as a whole unless separate evidence supports attribution.

Repair incomplete or miswired candidates and measure again before rejecting the
mechanism. Count repairs toward any candidate or attempt limit. If blocked by a limit,
report the defect, the untested mechanism and what an extension could establish.

Choose additional measurements when they can affect the decision within budget.
Preserve benchmark commits and splits and record runs. Without a held-out split,
limit claims to the inputs tested. Before acceptance, offer a short probe of unseen
variants (different wording or inputs requiring the same behavior), record its result
in `changes.md` and propose missed variants through `eval`.

**Acceptance.** At the end, apply the delivery rule and compare the delivered version
with the incumbent at the start. Use paired resampling over tests as in
[verdict](../../verdict/references/method.md), or the agreed method, to estimate the
effect interval and chance of improvement. Label results as follows.

- *Confirmed better* when the whole interval favors improvement and any agreed
  minimum effect is met.
- *Likely better, unconfirmed* when the estimate favors improvement but the interval
  includes no change.
- *No sign of improvement* otherwise.

These tiers describe results without gating measurement. Confirmation requires an estimate
independent of selection, such as a fresh run or a family estimate.
Otherwise report at most unconfirmed. An unexercised mechanism weakens a behavioral
claim but alone need not block delivery. For [cost or latency](cost-latency.md),
apply tiers to the resource measure and require behavioral preservation and evidence
of the savings mechanism.

Verify the delivered revision with [regression coverage](regression.md) justified by
reach, risks and claims. Deliver only with evidence that guardrails hold and no blockers
in a [fresh review](review-change.md). Re-review after rollback or any later edit.
Lead with the leader's effect, interval, chance of improvement, mechanism evidence and
cost of resolving uncertainty. Then name the delivered version, tier and delivery rule.

## Record, learn and decide what comes next

Record the question, source and run links, observations, decision, spend and next step.
Count experiment rounds including diagnosis against any round cap. Report attempts
separately and give each a `changes.md` entry. Keep chat updates concise and link
detailed evidence. Update existing lessons with scope, supporting and contrary evidence,
implementation failures and reasons to retry. Optional numeric votes cannot measure
confidence.

When stalled, investigate capability or coverage gaps, unreachable content, structural
issues, faulty measurement, infrastructure or insufficient evidence. Revisit
[focused batches](#analyze-focused-batches-and-synthesize-as-useful). Never weaken a
test because the agent fails.

Continue authorized work without asking again. If no proposal is ready, [generate
options](#generate-and-diversify-proposals). Each run needs a question and expected
learning. Reserve resources for verification.
Common reasons to stop include the following.

- You met and confirmed the agreed objective. A leading or confirmed candidate alone
  cannot end maximization or minimization. Passing behavior checks alone cannot end
  resource optimization.
- You reached an agreed limit on money, time, rounds, attempts or candidates.
- Observed costs show the remaining allowance cannot cover useful measurement and
  final verification. Show both costs and the remainder.
- An uncovered decision or measurement defect blocks all work. Otherwise pause only
  dependent work.
- The user asks to stop.

When stopping with resources left, explain why in the report and records, what the
evidence establishes and what further resources could test. If no promising work
remains, list proposal sources and families considered, untested options and reasons.
Support any claimed ceiling with evidence. Within the agreement, test changed information,
context or process, for example with an [oracle variant](prompting.md#test-prompting-choices-with-single-calls).
Before stopping, [redesign comparisons](../../eval/references/measure.md#choose-measurement-effort-for-the-decision)
that cannot show plausible effects or narrow the claim, and repair defective candidates
within limits. Seek authorization before an extension and explain what it would enable.

## Recover after interruption

Maintain `work/improve/state.json` (see `relai/docs/files.md`) at each
[required step](../SKILL.md#at-each-moment-of-measured-work). Before acting after
interruption, handoff or context loss, reread the checkpoint, latest `changes.md`
entries, current step in the skill and linked guidance.

Reconcile the agreement (authorization), checkpoint (next step), run artifacts
(execution and scores) and decisions (acceptance) with the source and worktrees.
Notes are hypotheses. Loop summaries, benchmark records, timestamps and phase labels
cannot establish acceptance. Preserve conflicts and mark unresolved work. Resume partial
runs and pending judges without counting stale results as new. Rerun only unrecoverable
work. Never apply a candidate twice or promote an unverified version. Pause dependent
work and ask about consequential choices.

For example, acceptance of A and an interrupted checkpoint for B leave both the checkout
and B's measured source to verify. Inspect both before resuming. Continue the same
iteration unless a new learning opportunity within the agreement warrants another.
Never restart to reset a limit.
