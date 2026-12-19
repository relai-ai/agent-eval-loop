# Shared and repaired evaluators

## Done when

- Store code or a judge rubric in `relai/evaluators/<id>/`. Its `README.md` states the
  requirement source, criterion, method and scoring (full, partial and zero). Declare discrete
  `levels` and separately scored `criteria` when applicable. Document applicability and why,
  even if no test qualifies.
- Each applicable test declares the evaluator and carries a copy under `tests/`.
- Run [task and grading checks](../SKILL.md#done-when-build) with `check_task.py`, including
  `--verifier` for Harbor or synthetic grading for native runners. Show each API judge can
  fail. Apply the [frozen test rule](../../start/template/README.md#fixed-rules)
  and fresh [test review](review-test.md) to every affected frozen test.

## Rules

- Follow [test design](test-design.md#rules) for missing deliverables and prohibitions.
  Measure outcomes beyond activity.
- Adding an evaluator changes what a frozen score measures. `summarize.py --baseline` flags
  this but still shows differences. Rescore recoverable evidence or measure a fresh comparable
  baseline before claiming improvement.
- Treat evaluator errors as unscored. Fix the cause, preserve originals and rescore recordings
  in a new directory without rerunning the agent. [Harbor regrading](harbor-notes.md) uses
  `harbor trial regrade` with `-o` and cannot recover unexported state.
- `relai/bin/judge.py <run>` retries judge errors and lists but retains earlier rubric results.
  After a rubric change, use `--force` on a copy to rejudge all results consistently and
  establish a comparable baseline.

## Ask the user

[Resolve consequential ambiguity](test-design.md#checking-compatible-criteria) after checking
overlapping criteria and sources. Get any missing authorization before removing or loosening
an evaluator in ways that reduce frozen coverage.

## Approach

### Check existing coverage first

Reuse full matches. Extend partial matches or add narrower checks. For uncovered criteria
[choose code or a judge](test-design.md#choosing-code-or-a-judge).

### Write it for every test it applies to

Read the scenario from the trajectory. Use [requirement sources](test-design.md#choosing-what-to-evaluate-from-a-run-and-feedback)
to decide when asking, declining or inaction satisfies it. A judge uses task inputs and
context to check correctness, consistency with available information, unsupported claims and,
when required, clarity and completeness. Follow the [feedback contract](../../start/template/docs/files.md#feedback).

### Repairing it

Preserve the evaluator ID. Change type only to correct a misclassification, such as using
a judge to replace a code check for meaning.
