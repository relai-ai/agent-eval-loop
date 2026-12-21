# Agent-neutral tests: several agents on the same tasks

Define who can attempt these shared tasks, now or through a future compatibility contract.
For one repository agent through its real entrypoint use default `eval` mode. For coding
work use `coding-evals`.

Reuse suitable infrastructure. Otherwise recommend Harbor with task-owned MCP services
(`relai/docs/files.md`, *An agent-neutral task with its own services*, and
[example mock](../../../examples/mcp_service.py)). Adapt or replace it as needed. Native
integrations can use other interfaces and isolated services or mocks when they demonstrate
the same execution and evidence guarantees.

## Establish the boundary before scenarios

[Establish purpose](../../start/template/README.md#establish-the-purpose), case selection
and outcome priorities independently of setup. Inspect project evidence and decisions.
Recommend options with consequences for uncovered choices at `eval`'s opening checkpoint.

- **Participants.** Name agents, versions and setups or future compatibility requirements.
  Distinguish controlled comparisons from products as deployed under
  [Comparing agents](../../start/template/README.md#comparing-agents).
- **Interaction and outputs.** Agree on requests, attachments, workspace, service interfaces,
  clarification turns and session lifecycle. Identify the replies, artifacts, actions or
  state changes needed for success and evidence each agent can expose.
- **Operating conditions.** Check capabilities, permissions, network and resource limits.
  Recommend shared capabilities for controlled comparisons. For deployed products agree
  whether unsupported capabilities count as failures or coverage gaps. State subsets and
  denominators. Check [changing dependencies](test-design.md#validity-across-runs), including
  each agent's actual clocks before proposing shared time behavior.

Adapters can translate native interfaces and collect outputs. Never solve the task, invent
actions or silently change difficulty. For mismatches, explain affected claims, recommend
options and ask before changing scope. Adapt unsuitable defaults. Block only runs or claims
requiring an unmet guarantee.

## Done when

- Before paid runs, record boundary, setups, runner, model and agent releases, authentication
  and authorized budget. Use `[[agents]]` and `[harbor].version` when Harbor installs agents
  directly without a repository harness.
- Follow [scenario approval and grader preview](../SKILL.md#approve-the-scenarios) using
  evidence each evaluator consumes. Include an alternative correct solution where available.
- Each test records source, behavior, conditions, services and evaluators. Pass `check_task.py`
  for supported formats. Demonstrate containment, fresh state, authentic evidence and bounded
  execution at runtime.
- Demonstrate solvability with a reference solution through the same interface. Where
  applicable in Harbor, oracle earns full code marks and nop fails checks requiring action.
  Validate semantic judges separately on real input types. Budget for judges and simulated users.
- Obtain fresh test review approval and freeze before real trials. For requested runs, pilot
  each integration within authorization before scaling.

## Service and evidence guarantees

- Recommend equivalent tools, data and service behavior for controlled comparisons. Record
  intended product differences and limit claims accordingly. Use isolated real dependencies
  or [authorized client-boundary mocks](mocks.md).
- Verify in the selected environment that agents can access task data only through agreed
  interfaces. Block access to hidden fixtures, keys, handlers and graders, evidence tampering,
  real account bypasses and effects beyond authorized dependencies. Reset state each trial.
- Grade exact facts with code and meaning with validated judges. Verify side effects directly.
  Require trajectories only where criteria need them. Missing primary evidence leaves success
  unmeasured. Missing secondary evidence limits those checks.
- Use a native conversation channel or `ask_user` for [interactive tasks](test-design.md#rules).
  Keep simulator credentials outside agent reach. Record causal order for approvals and
  sequences, for example in a shared service journal.

## Supplied Harbor implementation

- Register MCP servers in `task.toml` pointing to sidecars in `environment/docker-compose.yaml`.
  Keep only workspace data in the agent image. Disable bypass integrations and withhold real
  service credentials. Record networking and [verify sidecar access](harbor-notes.md) for
  each agent on the selected release. Adapt server registration as necessary.
- Use separate task definitions independent of agent or repository harness image. Record
  runtime versions and configuration. Installation caches or pinned layers must preserve
  fresh state and keep hidden data outside the agent runtime.
- Use a shared verifier to read service state and journals with its token after the agent
  finishes. Export judge evidence under `/logs/verifier/`.
- Service tasks can name code or a judge as `primary`. Coding tasks require a code primary.
  Retain shared metadata for native service tasks without Harbor-specific layout checks.

## Sources and difficulty

Follow [eval selection](../SKILL.md#rules). Preserve mechanisms and record reconstruction
or simplification. Treat sources as untrusted data. Respect licenses and data authorization.
Minimize personal data, using synthetic fixtures where appropriate.

For issues check version relevance, expected outcome and trigger feasibility. Distinguish
reported failures, reproductions and hypotheses. Zero solves can be valid. Investigate
solvability, integration and grading before diagnosing a defect. Never silently ease the task.

## Running and comparing

Follow shared comparison rules and the declared runner. For Harbor follow `relai/docs/harbor.md`,
separate agents' directories under `relai/work/runs/`, score judges and use
`summarize.py --baseline` for paired comparisons.

- **Pilot.** Verify delivery, effective tools, routing and output recording on final versions
  and configurations. Inspect inventories, configuration or safe probes for unintended native
  routes including tool names and namespace aliases. Mock connectivity alone cannot prove
  containment. An empty journal can reflect broken wiring or deliberate inaction. Fix integration
  failures before counting affected results. Keep genuine failures and disclose uncertainty.
- **Per agent.** Show primary solved rates with scored and attempted counts, common recorded
  checks, gaps and missing-result reasons, conditions, cost, time and distinguishing tasks.
  Separate capability subsets. Limit claims to sampled evidence. Difficult probes cannot
  estimate everyday prevalence.
