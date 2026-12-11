# Changing instructions given to a model

Use when a candidate changes a prompt, system message, tool description or other instruction that
a model reads. The [improve-loop](improve-loop.md) rules on diagnosis, proposals, bundles and
acceptance still apply.

## Learn how the model responds to instructions

Models differ in how they follow instructions: where an instruction is most effective (system
message, task message, or text injected later), how long they keep following it, whether they
follow numbered procedures or copy examples literally, and which formats they expect for tools.
When a change depends on how this model treats instructions and the project has no record of it,
read the model's documentation (its model card, the provider's prompting guide and model page),
and consider a few single-call probes: one request with a short instruction in different
positions or forms. Record what you learn in the project's knowledge records so later rounds
reuse it.

## Write instructions that change behavior

- Target a decision point seen in the trajectories, and say what to do there and when. For
  example, "After the reproduction passes, run the existing tests for the changed module" names a
  moment and an action; "be careful" names neither.
- When the harness can enforce or perform a step (run a check, show a result at the right
  moment, block an action), prefer that to asking the model to remember it.
- Prefer a minimal diff, and try removing instructions as well as adding them; shorter prompts
  sometimes work better.
- Settings, instruction wording and selection steps can interact. Measure the combination you
  intend to keep rather than assuming individually helpful changes add up.

## Check compliance before measuring benefit

Before spending on behavioral comparisons, check that the model follows the new instruction.
Read the decision points in a few trajectories from a small run, or replay them:

- **Decision-point replay.** Take a development trajectory up to the step where behavior should
  change, keep that context fixed, and sample only the next model call under each instruction
  variant, several times each. Compare how often the next action changes. One call costs far
  less than a full run, so replays can screen wording, position and length cheaply. A replay
  that does not reproduce the harness's full context (its prompts, tool definitions and
  settings) screens wording only.

Compliance is a prerequisite; confirm a benefit with behavioral runs. Use only development
trajectories for replays. Make probe and replay calls through the project's runner or model
wrapper, or another helper that reads credentials itself ([Secrets](../../start/template/README.md#fixed-rules)),
so you never read secret values and the spend is recorded where the agreement expects it. Their
coverage under the allowance is settled with the improvement agreement (the improve skill,
*Resources*); when an existing agreement does not cover them, ask before the first such call.
