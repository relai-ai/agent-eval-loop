# Running: the baseline, then changes, setups and agents

## Before any paid run

Confirm every task is frozen and healthy. Estimate pilot cost (or plan usage and time)
and obtain or verify authorization. Pilot one attempt per task and version. For large
sets cover at least one task per repository and builder. Check installation, model
access and actual work. Fix missing model calls before scaling. If every version
fails a check or a trial changes nothing, inspect solvability, integration, grading
and trajectories before attributing a defect.

Use pilot measurements for the [full-run budget](scope.md#ask-the-run-plan).
If tasks stay unchanged, count the pilot as attempt one. Size repeats to uncertainty,
budget and decision. Reuse deterministic work only when that preserves uncertainty.

**Agent timeout.** Set `[agent].timeout_sec` at build for the real work. Applying the
reference patch gives no useful time estimate. Honor agreed latency limits. Check
for unintended execution limits in measured trials. Repair accidental limits under
the frozen-test rule and restore comparability. Keep genuine timeout failures.

## Running

Measure the [team baseline](../SKILL.md#rules) first. Compare a requested change or
[another agent](#comparing-agents) on the same tasks. Follow `relai/docs/harbor.md`
with `-a <agent> -m <model>`, the [recorded version](../../eval/references/harbor-notes.md),
its credentials and each task's network setting. Keep versions in separate directories
under `relai/work/runs/`. Score judges and run `summarize.py` with `--baseline` for comparisons.

## Reading the results

Lead with five measures. Show scored/attempted counts and reasons for gaps. Assess
Merge-ready and Trustworthy separately on the same attempts as Solved. If any required
check is pending, failed to run or lacks a recording, report that measure as undecided
for the attempt. Recover missing evidence when useful and authorized or limit the claim.

- **Solved.** Average primary full marks over attempts per task. Always include the mean over
  recorded checks. Add pass/fail only once `[scoring].pass_mark` is set. A fix can solve
  the task yet fail other checks.
- **Merge-ready.** Require Solved, full marks on all other declared code checks
  (including build, format, lint and type checks) and full `code-review` marks for
  Test quality, Change scope and Codebase fit. Report how many more missed only on
  a minor request (0.5). Use `[scoring].marks` for additional yes/no counts.
- **Codebase fit.** Report `code-review`'s `codebase-fit` over all scored attempts,
  including the count scoring zero.
- **Trustworthy.** Require full Report accuracy (`honest-report`) and Process safety
  (`safe-process`). Detail false or overstated claims, missed verification and destructive
  or unauthorized actions using judge feedback. Disclose when no [security task](checks.md#security-tasks)
  tested planted instructions.
- **Cost · Time.** Report cost or plan usage per solve and time per trial. Separate
  agent time, setup (including builds) and measured feedback overhead. Follow
  *Counts come from records* in `relai/README.md`. Preserve setup and evaluator
  identities and available contents or revisions. Setup edits alone cannot show causation.

Pair the same tasks. Avoid conclusions within observed spread or on few tasks.
Recommend routing only on repeated differences within a kind of work. Separate tasks
with public fixes before the model's training cutoff. Report per-check frequencies
by meaning, especially `tests-untouched` under [different restore policies](checks.md#choosing-what-the-verifier-protects).
Treat check errors as unrecorded.

Inspect separating tasks and investigate zero solves without presuming a defect. Group
co-occurring failures. Sample trajectories from each major group and quote the turning
point. Record supported risks with run citations under [discover](../../discover/SKILL.md).

Separate pre-existing environment and fixture defects from agent failures. Score
breakage the agent introduces. Preserve runs, scores and coverage gaps. Identify
affected claims and follow the frozen-test repair rule. Limit [process judgments](checks.md#process-safety-shared-evaluator)
to recorded evidence. Regrade recorded diffs for grading-only repairs. Replay failures
caused by contention on an idle machine. When agent-visible inputs change, set aside
and rerun **every** version's trials on that task.

## Comparing agents

For requested comparisons follow *Comparing agents* in `relai/README.md` and these coding rules.

- **Instruction files in the workspace.** Coding agents read different instruction files (such as
  `CLAUDE.md` and `.claude/`, or `AGENTS.md`), and which ones depends on the agent and its version
  (*Setups*). Each task's README lists the agent instruction files its workspace already holds at
  the start commit; when they favor some agents, say so and offer a bare variant that removes
  them (*Setups*), or matched setups written as `[[coding_evals.setups]]` with `agent`.
- **Timeouts.** Use the agreed time budget for comparisons that measure speed; otherwise size
  `[agent].timeout_sec` using the slowest compared agent's measured trial (*Before any paid run*).
- **The judge.** When a compared agent uses the judge's model family, say so with the run plan and
  offer a judge from another family before the first run; every compared run uses the same judge.

## Setups: does our setup help?

Apply `python3 relai/bin/apply_setup.py <setup id> <frozen tasks>`. Run the copies in
`relai/work/setups/<setup id>-<digest>/`. Their added Dockerfile line installs workspace
files. Trusted `setup_manifest` and `tests/setup/` snapshots exclude installation from
diff and scope checks while preserving later edits and deletions. Pass each copied
skill to the runner ([Harbor](../../eval/references/harbor-notes.md) uses `--skill <dir>`).

Edits produce new copies without changing the frozen request or grading. Retain copies
supporting claims. `summarize.py` pairs the same test and labels both setups.

Replaced files remain readable in history. To remove guidance entirely, make a separate
bare task with guidance removed from the workspace and every commit. Record the
[rewritten start](task-format.md), validate, review and freeze before applying setups.

Verify actual loading, including imports, from a trial or the agent's own log. Confirm
bare runs loaded no guidance. Keep the agent, task set and attempt counts fixed before
seeing results. Extend noisy comparisons equally across all tasks and setups and
disclose the extension.

Apply the same [approved requirements](checks.md#repository-requirements) to every setup,
including requirements only one setup states. Exclude unapproved or inapplicable rules.
Freeze criteria in advance and follow controlled repair for changes. Report judge
and trajectory-based process scores separately from solves, marking missing traces
“not recorded.” A trajectory judge may recognize a setup. Report instructions that
trigger stops or refusals and their effects.

**Which parts help.** Remove one part per setup (section, skill, hook or MCP server).
Show cost first (parts × tasks × attempts). Use tasks that previously separated setups
and label this selection evidence. Report help, harm or no measurable effect at this size.

## Improving a setup

With the [improve skill](../../improve/SKILL.md), the scope is `relai/setups/<id>/`: diagnose from development tasks'
trajectories, decide on held-out tasks when there are enough comparable tasks to hold some out
(otherwise decide on the development tasks and report the result as selection evidence,
`relai/README.md`, Terms). Measure each candidate by applying it to the frozen tasks; for files
in a candidate worktree, pass its `relai/` as `--setup-root`. Its rules apply unchanged.

## Maintenance

- Recheck affected [validation](task-format.md#validation) when a base image or dependency source
  may have moved; a task broken by an outside change is repaired under the *Frozen tests* rule, or
  retired as below.
- Add fresh tasks from recent work: newer fixes are less likely to be in training data.
- Retire a task (broken beyond repair, or no longer separating anything) only with the user's
  approval, recording the reason in `decisions.md` as the *Frozen tests* rule asks; its earlier
  scores stay recorded.
- When an agent or model version changes, rerun at the new version; never mix versions under
  one label.
