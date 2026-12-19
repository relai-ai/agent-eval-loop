# Changing instructions given to a model

Use for prompts, system messages, tool descriptions and other model instructions, or
to investigate a model decision. Follow [improve-loop](improve-loop.md) for diagnosis,
proposals, bundles and acceptance.

## Learn how the model responds to instructions

Before the first candidate, reuse or write a short profile for each model. Consult
model cards, prompting guides and provider documentation when available and permitted.
Run a few single-call tests with the same request and a short instruction in different
positions or forms. Check what matters for the change, such as placement, persistence,
numbered steps, literal copying of examples or tool formats. Save the profile in project
knowledge (for example `records/improve/notes.md`) for later rounds and reviewers.
Extend it when a change relies on behavior it omits.

## Write instructions that change behavior

- Target a decision seen in trajectories. Name the trigger and action, for example
  “After the reproduction passes, run the existing tests for the changed module.”
- Prefer harness enforcement when it can run a check, show a result at the right
  moment or block an action.
- Keep edits small. Try removing instructions as well as adding them.
- If the model acts prematurely, test asking it to state the general rule or expected
  behavior first.
- Measure the intended combination of settings, wording and selection steps. Their
  effects can interact.

## Test prompting choices with single calls

Recreate the harness's next model call several times per variant to probe a decision,
choose wording, position or length, or [check activation](improve-loop.md#before-a-measured-comparison).
Confirm benefits with behavioral runs. A single call tests only the next decision.

Settle [authorization and spend recording](../SKILL.md#establish-the-improvement-agreement)
before calling. If the agreement leaves calls uncovered, ask first. Use development
evidence only. Route requests through the project runner, model wrapper or helper that
reads its own [credentials](../../start/template/README.md#fixed-rules). Reuse one helper
across rounds. Adapt [single_call.py](../../../examples/single_call.py) for sampling,
blinding, tallying labels and asking follow-up questions.

- **Context.** Rebuild a development trajectory at the decision with harness prompts,
  tools and settings. Missing any of these limits the test to wording. For earlier
  changes such as a system template, swap it into the recorded context and note that
  the history predates it. If necessary, construct a short context posing the decision.
  A model profile can use a request without history.
- **Before sending**, specify the desired and unwanted decisions. Include the incumbent.
  For wording-only or small effects, add a meaning-neutral rewording of the incumbent
  to distinguish the content's effect from generic rephrasing.
- **Label responses** against those decisions. Read a copy without variant names yourself
  or have a subagent unfamiliar with the plan label it. Compare decision rates by variant.
- **Ask why** for the incumbent's error and variants that leave the decision unchanged.
  Branch after the response and sample a neutral question several times, for example
  “What made you choose X over Y?” Explanations may be retrospective. Test each
  hypothesis in another call by changing the input it identifies.
- **Vary one input at a time.** Add or remove information, show related code or results,
  remove a misleading test or reorder context. An oracle variant supplies information
  needed for a correct decision, such as a related defect's location. A changed decision
  suggests an information gap. Investigate how the normal path could obtain it within
  scope without evaluation answers. An unchanged decision supports a possible model limit.
