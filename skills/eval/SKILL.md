---
name: eval
description: Build and run evaluations for an AI agent or LLM application, including harnesses, tests from requirements, risks or failed runs, benchmarks, shared evaluators and judges. Also design scenarios, analyze coverage, repair tests, mock dependencies, or build agent-neutral tests of non-coding work such as assistants using mail or calendars. Measures the agent without changing it. Not for tasks that score a coding agent's code changes in a repository.
---

# Build and run evals

Inspect existing tests, runners and results. Read the relevant terms and guarantees in
`relai/README.md` or the bundled [contract](../start/template/README.md#terms).
Reuse working infrastructure. Use [start](../start/SKILL.md) for missing managed artifacts
and [adapt or replace](../start/template/README.md#adapting-supplied-implementations)
unsuitable supplied code. [Maintain useful knowledge](../start/template/README.md#maintain-useful-knowledge)
as you work, respecting read-only requests.

## Choose the work

[Establish the purpose](../start/template/README.md#establish-the-purpose) before choosing
scenarios or measurements. A comparison setup alone leaves the intended decision and outcome
priorities open. Requests for analysis, design or recommendations alone authorize neither
construction nor trials. Apply the relevant methods for the requested work.

- **Build** new or harder tests under the approvals below.
- **Run** selected frozen tests, score them and report results under [measure](references/measure.md),
  including its completion criteria. Follow [benchmarks](references/benchmarks.md) for benchmarks.
  Use `improve` for before-and-after comparisons of a change.
- **Agent-neutral** tests serve multiple agents or stated compatibility requirements.
  [Agree on participants, interactions and evidence](references/agent-neutral.md#establish-the-boundary-before-scenarios)
  before scenarios. Adapt existing infrastructure or recommend Harbor with task services over
  MCP. Clarify the mode when either agent-specific or shared tasks could fit.

## Done when (build)

A project suite can use its own files and commands in place of the managed examples below.
Record how it runs the real agent faithfully, checks graders on meaningful passes and failures,
preserves a recoverable reviewed version before trials and makes results traceable.

- On first use, prepare the [harness](references/harness.md#done-when) unless the only tests
  use a wrapped benchmark that runs the agent itself. For shared tasks follow
  [agent-neutral completion criteria](references/agent-neutral.md#done-when) instead.
- Complete [scenario review and approval](#approve-the-scenarios) and
  [grader preview](#preview-the-graders-before-freezing).
- Each `relai/tests/<id>/` task or benchmark row meets `relai/docs/files.md`. Its `README.md`
  names the behavior, scenario, risk and evaluators. Pass `check_task.py`, adding `--verifier`
  for Harbor or synthetic passing, failing and empty checks for a native runner. Show each API
  judge can fail with `relai/bin/judge.py --self-test` or a synthetic violation for a prohibition.
- Obtain fresh [test review](references/review-test.md) approval for each test, run `freeze.py`
  before its first real trial, then score every evaluator without error on one real trial per test.
- Report results, including representative development failures with trajectory evidence.
  For protected assessments show only permitted summaries. Record and present
  [judge checks](references/measure.md#judge-checks-does-the-judge-score-the-way-the-user-would)
  for each new judge evaluator within that boundary. Ask for the
  [pass mark](references/measure.md#the-pass-mark) if `[scoring].pass_mark` is unset.
  Update useful risk pages with probe results and maintain relevant knowledge and state.

## Rules

- Match cases to the decision. Draw on traces, feedback, incidents, requirements, domain
  knowledge, open risks, coverage gaps, combined weak signals, public discussions and issues,
  licensed requests or benchmarks. Prefer relevant observations. Label synthetic cases and
  record provenance, authorization and uncertainty. Investigate unresolved reports before
  claiming failure or difficulty. [Harder or combined variants](references/hardening.md) of
  passing tests are new tests.
- Extend existing coverage without near-duplicates. Follow the
  [frozen test rule](../start/template/README.md#fixed-rules) for changes. Combined scenarios
  must exercise each behavior with distinct passing and failing criteria.
- Representative cases can be easy. Difficult probes must preserve the source mechanism,
  realistic ambiguity and competing cues. Give simulated users only their goals and knowledge.
  Keep answers, diagnoses and hints out of agent inputs.
- Test both directions where a fix could overcorrect. For example, pair needless escalation
  with a case requiring escalation. Do the same for refusals, questions, searches and tool use.
- Use one evaluator per criterion, code for exact facts and judges for meaning.
  Keep expected values in [test data](references/test-design.md#reusable-code-evaluators)
  such as `tests/params.json`. See [shared evaluators](references/shared-evaluators.md)
  for reuse or repair and [mocks](references/mocks.md) for unreachable or prohibited dependencies.
- Default to development tests. Recommend a held-out split only when comparable cases and the
  task distribution support it. Count alone cannot justify splitting unrelated cases.
- A trial that blocks the action, breaks the harness or kills the container leaves the probe
  inconclusive. Fix the probe before drawing conclusions about the agent.

## Ask the user

Follow [shared question and approval rules](../start/template/README.md#working-with-the-user).
Reuse the request, wiki, decisions and agreements. Group remaining questions at the start,
scenario approval and grader preview. Raise blockers promptly, continue independent work and
surface open choices affecting omitted coverage or intended use.

At the start ask only what remains open.

- If no risk, behavior, run or benchmark gives a starting point, recommend `discover`,
  especially with real traces. Alternatives include [risks in code](references/test-design.md#hard-cases-that-test-the-risk)
  or a behavior the user names.
- Resolve consequential choices about purpose, selection, difficulty and priorities such as
  success, cost or latency before claiming agreement on scenarios. Explain tradeoffs and
  recommend options, including effects of unresolved agent-neutral boundaries on tasks or
  claims. Include [first-use harness questions](references/harness.md#ask-the-user).
- Offer personal approval of both scenarios and previews (recommended for a first build) or
  delegation to fresh independent review with results in the build report. For one or two
  tests, the user may explicitly choose one sitting after construction, before trials.
  "Before trials" alone leaves approval before construction in place. Record the choice in
  `relai/decisions.md`.

For missing credentials, tell the user which variable to set through their credential mechanism
or `relai/.env`. Continue work that needs no credentials.

## Approve the scenarios

Write each [proposal](references/test-design.md#proposing-a-test) to
`relai/records/eval/<date>-scenarios.md`. Before presentation or construction, even for one
sitting, obtain a fresh [scenario review](references/review-scenarios.md). Apply *author fixes*
and bring *user decides* findings to the user with the reviewer's recommendations. Delegated
scenario review supplies independent approval.

Show one compact chat table in recommended build order. Include behavior, source, a one-line
scenario naming real data and trigger, observable failure and any opposite-direction partner.
Give total cost and time for one trial per test plus judging. Explain what budget approval
covers and ask before exceeding it. Unless the user delegated approval or chose one sitting,
ask which tests to build (all, a subset or a revised list) and wait for their decision.
One-sitting review combines the table and preview after construction. Building runs no agent.

## Preview the graders before freezing

Without running the agent, score each test on relevant recorded traces and synthetic
evidence (trajectories, artifacts, state or journals). Include a pass, a failure of the
required behavior, an empty reply and the proposed shortcut. A shortcut must fail
the primary or affected risk check. Otherwise repair the scenario or narrow the claim.
Accept cheap correct solutions. Also try a prohibited action for pure prohibitions and an
overcautious strategy (always asks, refuses or never acts) where action is required.

Verify [code output completeness](references/review-test.md),
[compatible criteria and alternatives](references/test-design.md#checking-compatible-criteria)
and [contrasts for changing dependencies](references/test-design.md#validity-across-runs).
Save every evaluator and case with its score and first feedback line in
`relai/records/eval/<date>-grader-preview.md`.

Offer a [guided first batch or review app](../start/template/README.md#working-with-the-user)
with sources, scenarios and scoring examples. Keep the full artifact and pending decisions
visible. For each manageable subset, show all judge rows and every unexpected score, including
a pass below full marks, a failure scored too high or a missing required deliverable above the
minimum. Summarize the rest per test, for example "4 code checks scored as expected".

Ask separately about scoring changes and missing criteria. Iterate until the user approves,
then review and freeze. In delegated mode fresh test review supplies preview approval. Apply each
approval only to the subset it covers.

## Approach

Prioritize risks by impact. Prefer real configuration, data and user simulator. Check outcomes
in exported state with code. For several approved tests sharing a harness, validate it once,
assign test folders to parallel subagents, check all directories in one `check_task.py` call
and run independent reviews and synthetic previews concurrently.
