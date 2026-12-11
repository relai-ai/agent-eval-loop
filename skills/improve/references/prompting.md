# Changing instructions given to a model

Use when a candidate changes a prompt, system message, tool description or other instruction that
a model reads. The [improve-loop](improve-loop.md) rules on diagnosis, proposals and acceptance
still apply.

## Learn how the model responds to instructions

Models differ in how they follow instructions: where an instruction is most effective (system
message, task message, or text injected later), how long they keep following it, whether they
follow numbered procedures or copy examples literally, and which formats they expect for tools.
Before writing instructions for a model you have not profiled in this project:

- Read the model's documentation: its model card, the provider's prompting guide and model page
  (recommended settings, reasoning modes, tool-call format, known weaknesses).
- Where it matters for the planned change, run a few single-call probes: send one request with
  a short instruction in different positions or forms and observe what the model does.

Record what you learn in the project's knowledge records so later rounds reuse it.

## Write instructions that change behavior

- Target a decision point seen in the trajectories, and say what to do there and when. "After the
  reproduction passes, run the existing tests for the changed module" can change behavior;
  "be careful" or "verify thoroughly" rarely does.
- When the harness can enforce or perform a step (run a check, show a result at the right
  moment, block an action), prefer that to asking the model to remember it.
- Change one thing at a time with a minimal diff. Try removing instructions as well as adding
  them; shorter prompts sometimes work better, and text the model ignores still costs context.
- Settings, instruction wording and selection steps can interact. Measure the combination you
  intend to keep rather than assuming individually helpful changes add up.

## Check compliance before measuring benefit

Before spending on behavioral comparisons, check that the model follows the new instruction.
Read the decision points in a few trajectories from a small run, or replay them:

- **Decision-point replay.** Take a development trajectory up to the step where behavior should
  change, keep that context fixed, and sample only the next model call under each instruction
  variant, several times each. Compare how often the next action changes. One call costs far
  less than a full run, so replays can screen wording, position and length cheaply.

Compliance is a prerequisite; confirm a benefit with behavioral runs. Use
only development trajectories for replays. Replay and probe calls are paid model use: record
their spend under the agreement, and ask when the agreement does not cover model calls outside
the declared runs ([resource policy](../../start/template/README.md#resources-and-expectations)).
Remove an instruction that the model does not follow, or that has no visible effect, rather than
adding emphasis.
