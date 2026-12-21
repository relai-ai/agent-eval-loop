# Set up the harness

Run the real agent as a user would. Prove that a representative interaction produces a real
outcome and records the causal sequence behind it. Project-native records and commands can
replace the examples below where they preserve the same evidence. Use ATIF and the bundled
trial layout for consumers that require them.

## Start

Read the [execution guarantees](../../start/template/README.md#fixed-rules) and the relevant
`relai/docs/` formats. Check runner prerequisites and fix failures. Establish
[controls and evidence for changing dependencies](test-design.md#validity-across-runs).

## Done when

- A clean clone can run every test. Record the target, real configuration and evidence for
  it, live paths, entrypoints and judge settings in `relai.toml`. Explain `[runner].kind`
  and `[runner].isolation`.
- `relai/harness/` runs current source through the real entrypoint under reviewed containment.
  It records actual model messages, tool calls and results in causal order.
- For Harbor, record agent and image settings in `[harbor]`. Record the latest stable
  release at setup in `[harbor].version` and build from
  `[harbor.image]` alone with the trial engine. Use authorized dependencies. Check the bundled
  hosted recipe's extra constraints with `check_task.py --cloud` (`relai/docs/harbor.md`).
  Native integrations meet the [shared result contract](../../start/template/docs/native.md).
- `relai/harness/smoke/` checks a real outcome, with multiple turns and tool calls where
  applicable. Pass `check_task.py` and demonstrate grading on synthetic passes, failures and
  empty cases (`--verifier` for Harbor). Run a real smoke trial. Verify `check_trajectory.py`
  passes and `summarize.py` reports a score. Leave this integration check unfrozen.
- Show an edit to a live file in a scratch copy changes the next trial.
- A fresh [reviewer](review-harness.md) finds no blockers in code or trajectory. Fix findings
  at their source and have the reviewer recheck.
- Pass repository checks covering touched files. Confirm from the project's own runner
  listing that it collects nothing under `relai/`.

## Rules

- Reuse suitable project or benchmark runners and prefer project-native adapters. Otherwise
  recommend Harbor. If unavailable, explain why (for example missing `uv` or a stopped engine).
  Recommend a supported Docker-compatible engine or Podman, an authorized contained native
  runner (project or [example](../../../examples/native_runner.py) copied to `relai/bin/`),
  or a hosted runner. Continue independent work without bypassing containment.
  See [Checkers](../../start/template/README.md#checkers) for missing examples.
- For `[judge] mode = "api"`, install `judge.py` beside `_common.py` from the same plugin
  release in `relai/bin/` before judging, or adapt a provider to the judge contract in
  `relai/docs/files.md`. Preserve data authorization, credential redaction, score or error
  outputs and accurate usage reporting. Distinguish providers the example implements from
  those needing adapters.
- Use real defaults and README guidance to identify the configuration. Exclude test fixtures.
  Preserve the entrypoint, lifecycle (persistent object, replay or session ID), permissions
  and agent behavior. Never branch on tests, scenarios or answers.
- Keep the recorder under `relai/harness/`. Use an existing callback, hook or tracing option.
  If absent, add a minimal tested extension in project style, off by default. Project code
  must neither import RELAI nor read RELAI variables.
- Run real dependencies in the trial or declare credentials by name. Use only authorized
  [client-boundary mocks](mocks.md). Keep the agent, model calls and tool logic real.
- Use absolute paths (container paths for Harbor, declared per-trial paths for native).
  Smoke-test a turn through the runner before a full run. Exclude `relai/` additions from
  project tests, lint and builds. Keep caches out of build contexts.

## Ask the user

Reuse repository evidence and authorization. [Group unresolved decisions](../../start/template/README.md#working-with-the-user)
at setup or when they arise. Record answers and consequential assumptions in `relai/decisions.md`.

- Choose subagent or API judging and agree on the model. The example judge has no default.
  Before API judging, explain which provider receives trajectories and verify authorization.
  The example removes only declared secrets. Personal and customer data can still leave.
  The example hosted runner uses API judging. Other integrations must demonstrate execution
  and credential handling.
- Resolve competing real configurations and how to answer interactive permission prompts
  when applicable. Never invent permission rules.
- For inaccessible or prohibited dependencies, ask separately about each mock and side-effect
  destination under [mocks](mocks.md).

Tell the user which named variables to supply via their credential mechanism or `relai/.env`.
Never ask for values or read the secrets file. Wait for real scores to ask about the
[pass mark](measure.md#the-pass-mark).

## Approach

### The input channel

Replace only shell behavior invisible to the agent, such as prompt loops, blank-input
skipping, exit commands and signal handling. Keep normalization, guardrails and middleware
that affect what reaches the agent.

### Getting the deliverable to the evaluators

Expose only the trajectory and declared artifacts to graders. Keep digests, revisions and
input hashes separate.

- Return the actual reply and record it in the last agent step. Never invent steps.
- Direct file outputs to a per-trial path in Harbor's `/logs/agent/` or the native `agent/`
  directory. Declare them in the grading contract (`artifacts` for Harbor). Read other stores
  back after the turn.
- When grading changes, export changed paths and one unified diff per file.

### Recording

- Inspect installed event types and fields before coding to avoid silently dropping events.
  Record each model message directly, linking tool calls by ID to their results. Never
  reconstruct the sequence from final state.
- Separate pre-call text, post-result replies and completed messages within one response.
  Join stream fragments only within a single message identity. Tool-only output has empty
  text. Include model names, timing, usage and cost only as the runtime reports them.
- Write cumulative snapshots atomically through a unique adjacent temporary file and rename.
  Preserve earlier steps as an exact prefix. Serialize overlapping callbacks through one
  writer. Finish writes before each reply and exit, even on error.
- Preserve partial trajectories and original errors. Report recording failures to stderr
  without failing successful runs.

### Redaction

- Before writing, recursively replace secrets with a clear marker while retaining keys and
  structure. Include arguments, results, errors, metadata and reasoning.
- Detect fields and headers case-insensitively (authorization, cookie, token, password,
  secret, API key, credential). Scan text for headers, environment assignments and private keys.
- Remove every occurrence of values named in `[runtime].env`. Read only named variables.
  Never enumerate the environment for secrets.
- Filter event helpers and final writes. Preserve existing project redaction.

### Repairing

Report blockers and continue independent work. Preserve containment, measurement meaning
and actual evidence. Never fabricate missing output.

### Keeping setup fast

Overlap code review and live-file verification with the first smoke trial. Give the same
reviewer the trajectory, then the previous report and diff for rechecks. Keep author
reasoning out of review.

### Shared harness and the smoke test

Reuse the image, adapter, recorder and shared mocks under `relai/harness/` unchanged across
tests. Repair shared problems there. Keep smoke-specific inputs under `relai/harness/smoke/`.

### Smoke evaluators

Before running, identify the least evidence that proves real work from the project itself.
Check required calls, material arguments, short result fragments and representative turn
counts. Avoid guessing long replies or loosening checks just to pass.

## Finish

Report what you integrated and why, assumptions, changed files outside `relai/`, project checks
and results, smoke scores from `summarize.py` and commands to reproduce them.

For an optional Harbor pattern copy `harbor_agent.py` and `launcher.py` from `examples/` into
`relai/harness/`. Check [Harbor notes](harbor-notes.md) for silent failures.
