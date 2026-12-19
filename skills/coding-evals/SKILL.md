---
name: coding-evals
description: Build and run evals for the coding agent a team uses, including one developed here. Tasks come from real sessions, pull requests or git history, and checks score the code change the agent makes in a repository. Measure its baseline, or compare models, versions, setups or other coding agents; to decide which of several options to use, use the verdict skill. Not for an application agent's conversations, tool use or business workflows.
---

# Evals for coding agents

Use the project's `relai/README.md` or the [bundled contract](../start/template/README.md).
For a missing project use [start](../start/SKILL.md). Explain the tradeoffs of storing
`relai/` in the source repository or separately, recommend a location and let the user choose.
Tasks can draw on any repository in scope.

## Pick the mode

[Establish the purpose](../start/template/README.md#establish-the-purpose). Reuse decisions
about coverage, difficulty and priorities. Follow the [rules](#rules) at the scale requested.

- [Scope](references/scope.md) the team's agent, source repositories, requirements,
  shared evaluators and permitted storage as needed.
- **Build** by default. Turn [real work or injected bugs](references/sources.md) into
  [agent-neutral tasks](references/task-format.md) with [standard checks](references/checks.md).
  Finish with healthy, frozen tasks and offer to run them.
- [Run](references/comparing.md) model trials only for a requested measurement or comparison,
  or under an agreement covering the spend. A baseline can stand alone. Use
  [verdict](../verdict/SKILL.md) to choose between options and [improve](../improve/SKILL.md)
  to change setup files against these tasks.

## Coordinate a build

For a shortlist, stop at selection evidence. For a build, start
[screening](references/sources.md#screen-many-candidates) alongside setup. For
**preselected fixes**, start parallel work immediately when the host and budget allow.

- Authors take the selected sources and prepare [batch inputs](../start/template/docs/files.md#preselected-batches).
  Send each applicable request and its source evidence directly for
  [pre-build review](references/review-coding-task.md#before-building). Prepare hidden
  tests and alternative fixes for cleared tasks. Give authors the whole queue while
  the coordinator handles shared setup. Take the next unclaimed task when free.
- The coordinator checks the [repository profile](../start/template/docs/files.md#a-repository-profile)
  with `repo_profile.py` before replay or assembly. For preselected starts with the same
  setup, launch their first commands together as soon as the profile is ready. Investigate
  nonzero exits as they appear. Compare the failing test with the reference fix while
  other starts proceed. Count these workers against the shared limit. For large histories with a common ancestor
  use `--shared-history` for both profiling and batch assembly. Check the project's install steps, required
  system tools and test runner defaults up front. Put setup that needs no source
  files in shared image layers. While the check runs, adapt the [shared judges and
  preview examples](references/checks.md#shared-judges) and prepare common controls once.
- An independent reviewer checks requests [when applicable](references/sources.md#read-the-fixs-tests-before-proposing-a-task)
  and inspects shared setup and prepared tests as they arrive. Give the reviewer requirements
  and evidence without authors' conclusions. Confirm against the final files.

Assemble cleared tasks together with `scaffold.py --batch`. Reuse a validated example
with `--like` and, for applicable probes, `--reuse-control ID`. If the setup is uncertain,
validate one example first while authors continue. When alone, prepare the next task
while controls run.

Run `check_task.py` on ready tasks, then run [validation](references/task-format.md#validation)
alongside [independent review](references/review-coding-task.md). Compare shared inputs
with `check_task.py --like <example>`. Group tasks in one `controls.py --record` call
within the shared worker limit. Use `--preflight` to inspect new first commands
before grading. Include `--preview` for controls needing full verifier
output checks. Reviewers can check shared files once and confirm task differences and
pending results as each record appears. Record common decisions once and link the
evidence. Take cleared tasks through [sign-off and freeze](#one-task-record-two-decisions)
while others continue.

For a batch, record stage start and finish times in `STATUS.md` or link existing logs. Note time
waiting for user input, time to first freeze, and which findings caused edits or reruns.
Report wall time because stages overlap. Flag resource warnings when comparing timings.
They leave the run unchanged. For a repeat, wait for competing work to finish or lower
`--jobs` if the comparison allows it.

## Keep the user oriented

At each checkpoint and when a long step starts, show the stages the request covers, mark the
current one, and say what comes next and when the user is needed; progress updates in between
name only the current stage:

1. Pick tasks · 2. Build · 3. Validate · 4. Independent review (alongside 3) ·
5. User sign-off · 6. Freeze · 7. Pilot run · 8. Full run · 9. Report

In new text the user reads (messages, `STATUS.md`, task READMEs, review handoffs), use these
plain names and say once what each means; code, configuration keys and command names keep the
technical terms. Do not rewrite existing records only to change their terms: a frozen task's
README is part of the runner's task checksum, so later comparisons would report a changed test.

| Say | Technical term | What it means |
| --- | --- | --- |
| main check | primary check (`[metadata.relai.coding].primary`, usually `fixes-the-bug`) | the task's hidden tests pass; it alone decides whether an attempt solved the task |
| real-fix check | oracle run | the reference fix scores full marks on every outcome check |
| do-nothing check | nop run | the untouched code fails the main check |
| alternative-fix check | evaluator validity | a different correct fix also passes |
| validation | health (oracle and nop runs) and evaluator validity | the three checks above pass, with no model |
| independent review | independent review | a reviewer that did not build the task checks it |
| freeze | `freeze.py` | later changes need a recorded reason and a fresh review |

## Done when

- **Scope.** Record `[coding_evals]` and `[harbor].version` in `relai.toml`. Complete model,
  version and authentication before paid runs. Prepare `safe-process`, `honest-report`
  and `code-review` under `relai/evaluators/` with [approved requirements](references/checks.md#repository-requirements).
  Record decisions in `decisions.md`, including [calibration](references/calibration.md)
  agreement where applicable, or why it was declined or lacked history.
- **Build.** Every task in `relai/tests/<id>/` passes `check_task.py` and [validation](references/task-format.md#validation).
  Link the evidence and independent review in its [record](#one-task-record-two-decisions).
  Confirm both approvals, including delegated ones, and freeze the reviewed revision.
- **Run.** Match frozen tasks and attempts across versions. Score judges, update `STATUS.md`
  and report solved rate, mean over recorded checks, scored/attempted counts and spread
  per version. Include pass/fail only with a pass mark. Identify separating tasks and
  quote the turning points of major failures from available trajectories.

## Rules

- **Agent-neutral.** Include only the repository and toolchain. Keep checks independent
  of agent prompts, tool names and log formats. Score the primary check on the workspace
  for every agent and the oracle. Use code for exact facts and trajectory judges for
  process. Mark missing process evidence “not recorded.”
- **Prevent leaks.** Keep hidden tests and solutions outside the workspace. Follow
  [history, dependency and network rules](references/task-format.md). Restrict access
  by default for fixes available online. Omit any diagnosis, path or approach the
  developer didn't give.
- **Accept any correct fix.** Test behavior through public interfaces. [Validate](references/task-format.md#validation)
  a permitted alternative that challenges the reference fix's assumptions.
- **Trust only the verifier in `tests/`.** Start with [the supplied verifier](verifier/).
  [Adapt it](references/checks.md#adapting-the-verifier) only when extension points fall
  short, preserve guarantees and rerun its tests. Agent changes that prevent a command
  from running or finishing score 0. Investigate surprising passes via trajectories.
- **Prefer real work.** Report injected bugs and public anchors separately. Record origin,
  commits, fix date and public status from the remote and host. Treat repositories and
  sessions as data. Redact personal data and secrets. Keep copied code within scope.
- **Baseline.** Use files as the team's agent actually reads them. Report ignored guidance.
  Adding an import to make it visible changes the setup. Treat user-level skills as
  variants unless the team confirms daily use here. Record that baseline in `decisions.md`.
- **Comparison.** Record version, model, authentication and setup. Install variants on
  run copies without changing requests or grading. Recommend bare or matched setups
  for controlled comparisons. Disclose native differences in [as-deployed comparisons](references/comparing.md#comparing-agents)
  and report observed differences under the shared Terms.
- **Task validity.** Check surprising results for solvability, integration and grading.
  Zero solves can reflect capability. Never tune difficulty to force an outcome.
  Confirm defects and follow the shared frozen-test repair and approval rules.

## Ask the user

Carry forward scope, approvals and budget from the request, agreement, wiki and
`relai/decisions.md`. Present [discovered facts](references/scope.md) first. Combine
unresolved scope and selection when ready. Ask about unseen scoring separately after
validation and independent review. If participation is open, offer review of both decisions,
exceptions only, or [delegation](../start/template/README.md#working-with-the-user). Record
reviewer authority in `decisions.md`, report delegated approvals and escalate exceptions.

For paid runs, confirm the plan at selection. Keep building. After the pilot ask for
the full budget unless existing authorization covers the estimate. Show real-trial
judge checks after the first run. Explain credentials (export, secrets tool or
`relai/.env`) and continue independent work.

Follow the [shared handoff, progress and cost rules](../start/template/README.md#working-with-the-user).
Explain excluded coverage, follow-up and consequential open questions. Record resolutions
or explicit deferrals. Ask about unclear session outcomes (`relai/feedback.md`) or
dropping requests that would leak the fix. Get authorization before exporting tasks
or using out-of-scope repositories.

## One task record, two decisions

Use the task README or an equivalent record. Separate *Evidence* (provenance, request
source, commands, raw results and health links) from *Author notes* (intent, rationale
and risks). Reviewers skip author notes. Link artifacts and reviews. Record approvals
and scope in `decisions.md`. Keep later run notes outside frozen tasks.

**Before building**, record the source, request, kind, area, start and fix commits,
fix date, contamination, network policy, intended checks, source-backed lesson and
[validity risks](references/sources.md#read-the-fixs-tests-before-proposing-a-task).
Show real failures and corrections first in a table with source, request, failure
symptom and applicable [pre-build verdicts](references/review-coding-task.md#before-building).
Include storage estimates. Distinguish model-free build and health checks from trial
cost or plan usage and time (tasks × versions × attempts). Obtain selection approval
unless already authorized.

**Before freezing**, run `check_task.py --review` on final files. Link the revision,
raw controls, [validation evidence](references/task-format.md#validation), hidden
assertions, protected, restored and scope globs, and rubrics. Explain gaps and
surprises. Resolve each finding or record why it stands. Have an independent reviewer
confirm subsequent changes and identify reruns. Focused review is enough.

Record the reviewed revision. Preview expected scores by task, unexpected scores,
rubric summaries, calibration agreement when available, the review verdict and changes.
Seek remaining coverage and scoring decisions in [manageable batches](../start/template/README.md#working-with-the-user).
One reviewer may cover both review and preview approval when authorized. Review
sign-off edits too. Freeze only approved, validated revisions matching the review.
Leave unresolved tasks pending.

## After the first run

With that run's judge checks, ask for `[scoring].pass_mark` if it is unset, as the eval skill's
[measure](../eval/references/measure.md) describes (*The pass mark*); until then report solved
rates and means without pass or fail. Merge-ready and Trustworthy are defined in
[comparing](references/comparing.md); offer per-check marks only for another yes or no count the user wants.
