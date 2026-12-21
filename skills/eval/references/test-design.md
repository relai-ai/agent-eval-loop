# Designing a test

Apply the [eval rules](../SKILL.md#rules). [Measure](measure.md) covers running and scoring.

## Rules

- Add only scenario, inputs and evaluators to each test. Keep shared execution in the
  integration (`relai/harness/` when used). For missing capabilities,
  [repair the harness](harness.md#repairing) and rerun its smoke test. Smoke checks
  establish integration health only.
- Use a behavior class for general expectations. Preserve the exact instance when the request,
  trace or value matters. For failed runs with feedback, keep the input faithful and put
  the lesson in the evaluators.
- Score whole turns. Missing recording structure raises an evaluator error.
- **Missing deliverables and prohibitions.** A missing required deliverable scores the minimum.
  Silence can satisfy a pure prohibition. Show the check can fail on a synthetic violation.
- Match real interaction. Script fixed user decisions and simulate replies that must adapt
  to the question. Accept equivalent paths, including proactive answers, that meet the goal
  and exercise the challenge. Report any untested capability even if the task succeeded.

## Ask the user

After checking code, requirements and prior decisions, [ask](../../start/template/README.md#working-with-the-user)
about remaining ambiguity in the target, expected outcome, grading method, criterion
applicability or whether a change needs a new test.

## Approach

### Choosing code or a judge

- Use code for facts the recording or state settles, including tool arguments, step order,
  database changes, edited files, JSON shape and exact numbers. Check state directly instead
  of accepting the agent's description.
- Match text only for required literals such as IDs or fixed phrases. Derive boundaries and
  normalization from the requirement. A substring cannot establish a whole-response match.
- Use judges for meaning across valid phrasings, including refusals, explanations, tone,
  correctness of prose claims and equivalent answers. Keyword lists and regexes miss variants.
- Split mixed criteria. For "looks up the order and explains the refund window", code checks
  the lookup and a judge checks the explanation.

### Execution cost

Estimate repeated execution and grading costs before committing to a portfolio. Use prior
records or an authorized pilot under the [resource policy](../../start/template/README.md#resources-and-expectations).
Share processing, evidence extraction and model work while keeping distinct scores and feedback.
Validate reduced judge context on meaningful passes and failures. Keep source evidence
inspectable. Changes in measurement meaning require controlled repair.

### Choosing what to evaluate from a run and feedback

Identify each criterion's source and applicability in existing rubrics, metadata or links to
the task, policy, interface contract or approved objective. Facts used to verify correctness
need not be communicated or acted upon. A trace, fixture, reference answer or grader suggestion
alone cannot establish an obligation.

- **Established.** Cover applicable requirements and user decisions without asking again.
  Explain what the recording cannot show.
- **Candidate.** Investigate suggested expectations with unclear authority or applicability.
  Raise consequential [open questions](../../start/template/README.md#working-with-the-user).
  Keep them out of mandatory passing conditions until settled.
- **Unsupported.** Omit checks lacking a reliable basis.

Keep confirmed criteria separate. Avoid exact checks for incidental wording or values.

### Validity across runs

Follow the [reproducible-task rule](../../start/template/README.md#fixed-rules). In scenario
and integration records, identify dependencies that could change meaning, correctness or
difficulty across trials, including time, policy, external data and service behavior. Document
how you control or check each relevant assumption.

For time-sensitive cases inspect runtime prompts, OS clocks and tools. Establish the reference
time and zone per trial. Align prompts, fixtures, simulated users and graders. Check that past
events have happened, deadlines remain actionable and holidays affect the answer. On Monday,
"Wednesday this week" still lies ahead.

Investigate feasible strategies.

- With normal clocks, generate cases relative to actual time. Verify relevant relationships
  and account for difficulty differences across instances.
- Control clocks only when the integration demonstrates consistency under agreed conditions.
  Mocking a service clock leaves other clocks unverified.
- Keep fixed dates for explicitly historical tasks when faithful.
- For necessary validity windows, guard each trial and report invalid attempts under the
  shared rule. Check before spending where possible.

At the harness or scenario checkpoint, [resolve uncovered choices](../../start/template/README.md#working-with-the-user)
affecting realism, coverage, compatibility, upkeep or cost. Recommend a strategy with evidence
and tradeoffs. Carry earlier decisions forward and pause only dependent work.

Derive changing answers from the instantiated scenario. Pass facts through declared
[hidden judge evidence](../../start/template/docs/files.md#scores) outside the agent's reach.
Explain their use in the rubric. Avoid stale keys and asking judges to infer today's date.

Preview correct alternatives, failures and shortcuts under conditions that could break an
assumption, such as weekday, month, year, holiday or daylight-saving boundaries. Verify the
affected check still rejects shortcuts even when correct answers pass. Scale effort to risk
and uncertainty. Use deterministic checks where sufficient. Offline time overrides cannot
prove control of live agent clocks.

Follow the frozen test rule for repairs. Preserve earlier evidence and disclose coverage
changes before comparing results. Replacing a public holiday with a company closure can
preserve business-day counting while losing public-holiday lookup.

### Checking compatible criteria

During design and preview, compare overlapping criteria in their applicable scenarios.
Distinct dimensions can score differently. Resolve incompatible demands and divergent readings
of one requirement against authoritative sources and decisions. For frozen graders, preserve
original results and follow controlled repair.

[Ask](../../start/template/README.md#working-with-the-user) about consequential ambiguity
with conflicting expectations, consequences and a recommendation. Ask immediately if scoring
or acceptance depends on it, otherwise at the next review before freezing or relying on the
measurement. Continue independent work.

Calibrate overlapping checks on the same examples. Try a valid omission of optional facts,
an alternative path and apparent success violating a requirement. Check literal boundaries.
Include relevant tool arguments and downstream summaries. Verify cited evidence supports
the verdict. Hidden facts can establish outcomes without proving what the agent knew.
Distinguish violations, missing evidence and untested challenges.

### Feedback the agent's owner can act on

Follow the [feedback contract](../../start/template/docs/files.md#feedback) for code and
judges. Supply requirement sources in accessible inputs or packaged rubrics.

### Reusable code evaluators

Read expected tool names, arguments, fields, literals and answers from data under `tests/`,
such as `tests/params.json` relative to the evaluator. Keep code reusable across tests.

### Hard cases that test the risk

- Prioritize open wiki risks (`proposed`, `admitted`, `refined`) by discovery ratings or
  investigate fragile code. [Record new risks](../../discover/references/wiki-rules.md#risks)
  before building.
- Assess the risk's value separately from probe validity. Retire weak risks and repair flawed
  tests. A flawed probe cannot disprove a risk.
- Look for ambiguity, adversarial inputs, conflicting instructions, transitions, errors,
  unsafe assumptions, extreme or malformed values, ordering, concurrency, partial outages
  and past regressions.
- Skip duplicates and rejected tests. Explain what makes a harder variant materially harder.
- Identify observable failures specific to the risk, each with a distinct evaluator where
  feasible. Only those failures can confirm the risk. Rule out excluded causes.
- After the first real run, [record the probe and update risk status](../../discover/references/wiki-rules.md#risks).

### Proposing a test

Before construction, record each design in the [scenario file](../SKILL.md#approve-the-scenarios).

- Link the agreed purpose, selection and priorities. Explain the case's contribution and
  source, including real run counts for triage gaps or named inputs for compound cases.
- Name covered risks and requirements, real data, operating conditions, intended difficulty,
  trigger, pass and fail outcomes, opposite-direction partner if any, and split.
- Identify invalidating conditions such as a blocked action or unreachable scenario. Include
  [changing dependencies and checks](#validity-across-runs).
- **Mechanism.** For failures or difficult probes explain why the source failed or risk is
  plausible and how evidence shows this scenario can trigger it. For ordinary coverage name
  the behavior. Narrow unsupported claims.
- **Shortcut.** Describe a strategy skipping required behavior or a claimed trigger and why
  the affected check rejects it. [Preview it](../SKILL.md#preview-the-graders-before-freezing).
  Preserve cheap correct solutions.

For defined coverage, map each in-scope behavior or finding to a scenario and observable
pass/fail distinction or explain the gap. Group only distinguishable behaviors.
For exploratory or prioritized requests, match selection and detail to the goal.

### Updating a test

Distinguish verifier corrections, extensions, changed intent and unrelated work. Give
unrelated work a new test. For updates keep the ID and unaffected cases and follow the
frozen test rule.

### Tests on an earlier revision of code

- Bundle only the target Git revision and its ancestors to preserve history without leaking fixes.
- Put the toolchain pinned by that revision's files, locks or CI first on `PATH`. Without
  a pin use the release current on the commit date.
- Record pre-existing failures under `tests/` to avoid blaming the agent. If the revision
  cannot build in a trial, choose another.
