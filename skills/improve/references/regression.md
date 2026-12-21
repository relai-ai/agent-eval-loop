# Check a change for regressions

Use existing project checks when sufficient. Managed paths below have project-native
equivalents. Preserve the evidence and coverage limits without requiring a new directory.

## Done when

Explain why the selected checks could catch harm, what changed, which regressions
the evidence supports and what remains unresolved or uncovered.

## Rules

- Compare relevant frozen tests before and after the change under the
  [shared terms](../../start/template/README.md#terms). Record any missing test or baseline.
- Run the baseline before editing or in a separate pre-change checkout. Without Git
  or when protecting uncommitted work, [copy and identify the source](improve-loop.md#protect-the-incumbent-and-keep-evidence-recoverable).
- Run and score as the [measurement guide](../../eval/references/measure.md) describes.

## Approach

### Choosing the checks

- Trace the mechanism and product surface to the actual evaluators. Include adjacent
  code sharing a module, prompt section or tool. Tags and wiki history can suggest risks.
  Verify current test definitions and compare prior scores only for matching tests and setups.
- Exclude the smoke test, execution-only checks and unsettled scoring. Explain exclusions.
  If none remain, report “no independent regression coverage”.
- Size the selection to the risks. When capping coverage, identify unscreened pools
  and the highest-risk omitted tests with the failures they could catch.

### Gaps become tests

For important unmeasured behavior, propose a relevant test through [eval](../../eval/SKILL.md).
Skip unrelated checks.

### Reading the results

Use `summarize.py <after> --baseline <before>` for managed runs. When no baseline
is recoverable, report after-only evidence and its limits. Identify differences in
conditions, attempt counts and uncertainty. Investigate low scores and failed runs.
An unchanged mean, one high score or no observed regression cannot establish safety.
