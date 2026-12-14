# Changing instructions given to a model

Use when a candidate changes a prompt, system message, tool description or other instruction that a
model reads, or when probing why the model makes a decision. The [improve-loop](improve-loop.md)
rules on diagnosis, proposals, bundles and acceptance still apply.

## Learn how the model responds to instructions

Models differ in how they follow instructions: where an instruction is most effective (system
message, task message, or text injected later), how long they keep following it, whether they
follow numbered procedures or copy examples literally, and which formats they expect for tools.
Before the first candidate, unless the project already records it, write a short profile of each
model the agent uses. Read the model's documentation (its model card, the provider's prompting
guide and model page) when web access is available and permitted, and run a few single-call
probes: one request with a short instruction in different positions or forms. Record the profile
in the project's knowledge records (for example `records/improve/notes.md`) so later rounds and
challengers reuse it, and extend it when a change depends on a behavior it does not cover.

## Write instructions that change behavior

- Target a decision point seen in the trajectories, and say what to do there and when. For
  example, "After the reproduction passes, run the existing tests for the changed module" names a
  moment and an action; "be careful" names neither.
- When the harness can enforce or perform a step (run a check, show a result at the right
  moment, block an action), prefer that to asking the model to remember it.
- Prefer a minimal diff, and try removing instructions as well as adding them; shorter prompts
  sometimes work better.
- When the model shows little reasoning before acting, test instructions that have it state the
  general rule or the expected behavior before it acts.
- Settings, instruction wording and selection steps can interact. Measure the combination you
  intend to keep rather than assuming individually helpful changes add up.

## Check compliance before measuring benefit

Confirming that a mechanism fires before a measured comparison
([improve-loop](improve-loop.md#before-a-measured-comparison)) means, for an instruction, checking
that the model follows it. Read the decision points in the trajectories of a staged subset chosen
in advance, or replay them:

- **Decision-point replay.** Take a development trajectory up to the step where behavior should
  change, keep that context fixed, and sample only the next model call under each instruction
  variant, several times each. Compare how often the next action changes. One call costs far
  less than a full run, so replays can screen wording, position and length cheaply. A replay
  that does not reproduce the harness's full context (its prompts, tool definitions and
  settings) screens wording only. Build the replay helper once and reuse it across rounds: from a
  recorded development trajectory, it rebuilds what the harness sent at a chosen step, sends one
  call with a variant, and records the response and spend.

Compliance is a prerequisite; confirm a benefit with behavioral runs. Use only development
trajectories for replays. Make probe and replay calls through the project's runner or model
wrapper, or another helper that reads credentials itself ([Secrets](../../start/template/README.md#fixed-rules)),
so you never read secret values and the spend is recorded where the agreement expects it. Their
coverage under the allowance is settled with the improvement agreement (the improve skill,
*Resources*); when an existing agreement does not cover them, ask before the first such call.

## Probe a decision

To learn why the model makes a decision, as well as whether an instruction changes it, use the
same replay setup and the same evidence and spend rules:

- **Vary the input.** Replay the decision point with one change at a time: add or remove a piece
  of information, show related code or test results, remove a misleading test, or reorder the
  context. The changes that alter the decision show what it depends on. An oracle replay supplies
  the information a correct decision needs, for example where a related defect is, taken only
  from permitted development evidence. If the decision then changes, the gap is information; next
  ask whether an in-scope change could obtain it on the normal path without evaluation answers.
  If the decision does not change, that supports a limit of the model.
- **Ask for the rationale.** In a branch of the same context, after the decision, ask a
  contrastive question: why it chose this action rather than a specific alternative. Sample the
  answer several times.

A model's explanation of its own choice can be reconstructed after the fact and may not name the
real cause. Use rationales to form hypotheses, and test each by changing the input it points to.
