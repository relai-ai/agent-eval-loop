# Measure: run tests and report

Reuse the project runner and records where they meet the evidence requirements. The examples
below use RELAI paths. [Build missing capabilities](harness.md) only as needed.

## Done when

- Run selected tests under `relai/work/runs/<run-id>/` with the declared runner.
- Score every judge evaluator or report its blocker. Use `relai/bin/judge.py <run dir>` for
  API mode or fresh subagents under `relai/docs/files.md` for subagent mode.
- Report `summarize.py <run dir>` results, evidence limits and links. Update `relai/STATUS.md`.
  Leave the agent, tests and measurement logic unchanged.

## Rules

- Before selection or instrumentation, [establish the purpose](../../start/template/README.md#establish-the-purpose),
  case distribution and outcome priorities. Capture the metrics the decision needs, including
  measurement boundaries and missing data.
- Pass only required variables. Read result files even after a successful exit. For Harbor,
  follow `relai/docs/harbor.md` and [Harbor notes](harbor-notes.md).
- Estimate duration and cost from representative trials or a pilot. Follow the
  [resource policy](../../start/template/README.md#resources-and-expectations) for feasibility,
  limits and follow-up.
- Report suspected test defects. Repairs belong to Build under the
  [frozen test rule](../../start/template/README.md#fixed-rules).
- Reuse deterministic work only when measurement meaning holds. Cached stochastic agent or
  judge outputs cannot count as independent attempts.

## Approach

### Deciding whether to run

Pick the smallest selection answering the question, preferring relevant tests the change
updated. Exclude smoke tests. Name the tests and attempts up front. For a coverage gap,
explain it and recommend no action, a wiki update or a new test as appropriate.

Check [validity conditions](../../start/template/README.md#fixed-rules) before execution,
including restrictions a batch could cross. Use integration guards and recorded conditions
even when digests match and grading succeeds. Report invalid attempts separately through
the integration's error or validity mechanism.

### Showing what happened

Lead with the decision or answer, uncertainty and useful next action. Show coverage,
resources and all material new problems. Separate scored passes, scored failures, evaluator
errors, runtime failures and unscored attempts. Identify every test `summarize.py` flags as
unfrozen or changed. Keep partial runs, missing measurements and infrastructure problems visible.

Group development failures by mechanism. Include representative evaluator feedback and the
earliest relevant wrong turn the trajectory shows. Link remaining cases. For held-out and
final evidence, give only permitted assessment summaries. Follow the
[isolated review boundary](../../improve/references/review-change.md) for content inspection.

Inspect complete tables with `summarize.py --details`. Save the summary, per-attempt references
and integrity warnings with `--json <work-path>`. Link permitted files and trajectories.
Identify retrievable source, setup and evaluator revisions per run where available. Explain
missing statuses and give resource units. Separate agent time from feedback time when known.
Recorded costs alone cannot verify subscription charges.

### Outcomes beyond pass and fail

- A runtime failure leaves the trial unscored. Mention an agent crash when permitted evidence
  establishes it.
- For no scores and no evaluator errors, report no verdict. Point to verifier output and
  test evaluators.
- For provider refusals, invalid keys or exhausted quotas, identify the scoring blocker and
  affected runs. Exclude these from agent failures.

### Evaluator errors

Report each message and offer a [separate repair](shared-evaluators.md). After repair rescore
the selected recordings where possible without widening selection or rerunning the agent.

### Running in parallel

Score completed trials while others run. Serialize tests sharing a dependency or mock state
that cannot handle concurrent calls.

### Choose measurement effort for the decision

Choose and record sampling, repetitions, stopping criteria and revisions within the agreement.
Before spending, identify meaningful change, distribution, guardrails, observed variation,
uncertainty, consequences and budget. Match effort to the claim, whether a deterministic fix,
behavioral gain or resource saving.

For comparisons, inspect baseline variation. Consistent passes or failures alone reveal little
about small effects. Record the predicted effect and what the design can resolve. If noise
could mask it, adjust selection (for example varying cases plus regression checks),
repetitions or the claim. Preserve required complete sets. Remeasure baseline cases selected
by prior outcomes or exclude the selection attempts from comparison.

Record why a reused baseline is comparable (`relai/README.md`, Terms). Check validity on
both sides. Qualify differences in generated difficulty even when frozen files match.
Recover unexplained dirty snapshots or rerun. Re-establish uncertain baselines and disclose
inadequate or unrepresentative evidence.

`summarize.py` reports observations. Identical scores can show zero spread despite uncertainty.
Unavailable estimates are null. `noise` and `se` describe the sample. Per-test estimates assume
independent attempts. Across-test estimates summarize matched deltas without establishing
transfer to new tasks. There is no default confidence threshold.

Collect more evidence while it can affect the decision within authorization. Stop at the limit
or when further work loses value, even if inconclusive. Retain and budget every attempt,
including infrastructure reruns. Resample stochastic upstream builds as well as scoring.

### Judge checks: does the judge score the way the user would?

After the first real development scores and after rubric changes, add checks per judge
evaluator to `relai/feedback.md` (count in Defaults). Select high and low scores. Quote the
graded turn and feedback and recommend agreement or disagreement. Ask with the question
tool at run end, or in the iteration digest under `loop`. [Repair](shared-evaluators.md)
judges flagged for low agreement on the board and rescore their runs.

When a decisive judge score has borderline feedback, use a second fresh judge. Bring
disagreement to the user as a judge check.

Never inspect protected-only trajectories or copy feedback into optimizer-visible checks.
Use isolated review if needed. Return only permitted assessments and limits. Disclose missed
calibration without creating a new split automatically.

### The pass mark

Until `[scoring].pass_mark` is set, report means without pass or fail. After the first real
scores, ask alongside judge checks. Explain the rule in `relai/docs/files.md`, show test means
and attempt spread, and recommend a value grounded in those results and the decision.
Show which tests it would pass and fail. Record the answer in `relai.toml` and `decisions.md`.
Revisit only at user request because it changes board verdicts.

For per-check decisions, offer `[scoring].marks` then too. Show attempt counts meeting a few
candidate marks. Let the user choose or leave marks unset. Neither setting has a default.
