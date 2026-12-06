---
name: verdict
description: Decide which coding agent, model or setup a team should use on its own repository, from two or more options, with a confidence for each difference and the cost and time trade-off. Builds tasks from the team's real work with the coding-evals skill when there are not enough. Use coding-evals to build evals, measure one agent, or compare without a decision.
---

# Verdict: which coding agent to use on this repository

The user names two or more options (a coding agent with a model, or a setup such as instruction
files, skills or hooks, in any mix) and gets the trade-off between them on their repository, with
how sure each difference is and what each costs, then a recommendation for the trade-off they
prefer. Everything about tasks, runs, checks and the headline metrics belongs to the
[coding-evals skill](../coding-evals/SKILL.md) and its rules apply unchanged: this skill adds the
decision. A **verdict** here is that result, backed by [the method](references/method.md); it is
the "justified method" that `relai/README.md` (*Terms*, Observations, not verdicts) asks for.
Elsewhere in the plugin the word means a single judgment: the user's feedback on a run, a
reviewer's pass or fail on a task, or maintainers' decisions on pull requests.

Read `relai/README.md`, or the bundled [contract](../start/template/README.md) when absent. The
steps below are a starting point: adapt their order and effort to the request and what already
exists.

## Agree what to measure

Establish the purpose with the shared [purpose guidance](../start/template/README.md#establish-the-purpose)
and ask with [the interaction guidance](../start/template/README.md#working-with-the-user):
options, consequences and a recommendation, the recommended option among them. Combine these with
the coding-evals scope and task-selection checkpoint when tasks still need building; skip what the
request, `decisions.md` or an agreement already settles. Users are rarely familiar with this
plugin's terms: whenever a question uses one (merge-ready, trustworthy, margin, confidence,
guardrail, attempt, judge panel), say in a sentence what it means in practice, in the words of
[method](references/method.md), *Explaining the terms*.

1. **The options**, each resolved to a `[[coding_evals.agents]]` or `[[coding_evals.setups]]`
   entry with its version, model, sign-in and reasoning effort
   ([scope](../coding-evals/references/scope.md), *Ask the run plan*), and whether agents are
   compared controlled or as deployed ([comparing](../coding-evals/references/comparing.md),
   *Comparing agents*). Reasoning effort changes both quality and cost, so ask it rather than
   assume each agent's default.
2. **What matters.** Which metrics the team cares about (merge-ready, solved, trustworthy,
   codebase fit) and which are guardrails, which flag an option that trails on them without
   removing it. Ask separately whether a cheaper option that is about as good would be acceptable.
   Offer metrics the team may want beside them: time per attempt, consistency across attempts, or
   a repository requirement already judged by the tasks; say that the script gives these no
   confidence, so the report states them as observations.
3. **The margin** that would change the team's choice and the confidence bars, with the defaults
   and their trade-offs in [method](references/method.md), *Decision settings*.
4. **Which tasks.** Selection follows coding-evals scope (*Ask what is still open at the scope
   checkpoint*, item 1). For a decision, recommend a representative mix of recent work unless the
   user's question is about hard cases or one area, and say that tasks every option solves, or
   none does, show no difference.
5. **Measurement effort.** The number of tasks and attempts, and what happens if the result is
   inconclusive, with the choices and recommendation in [method](references/method.md),
   *Measurement effort to offer*, and the cost of each choice. The number of tasks limits which
   claims are possible, so it is the user's choice; when it is below the minimum for an "as good
   as" claim, say that such a claim would carry a warning.
6. **The judges**, with their estimated cost and how a panel's scores are combined
   ([method](references/method.md), *Judges*).

Record the answers in `decisions.md` before the runs, and any choice the user delegated to you as
delegated. Which trade-off decides is asked at the end, with the results in hand. The coding-evals
pass mark does not apply to a verdict; skip that question.

## Build and run

Reuse frozen tasks when they fit the agreed purpose and selection. Possible contamination is
reported as [comparing](../coding-evals/references/comparing.md) (*Contamination*) describes and
does not exclude a task. When an option is a setup tuned on these tasks with the improve skill,
decide on tasks it was not tuned on, or report the result as selection evidence
([comparing](../coding-evals/references/comparing.md), *Improving a setup*). Build what is
missing with coding-evals, then run every option on the same frozen tasks and attempts as
[comparing](../coding-evals/references/comparing.md) (*Before any paid run*, *Running*,
*Comparing agents*) and `relai/README.md` (*Cost before spend*, *Resources and expectations*)
describe, including the pilot, budget, concurrency and judge questions. Before the judges score
merge-ready, check them against the maintainers' merged fixes ([method](references/method.md),
*Judges*).

## Decide

Copy [`scripts/verdict.py`](scripts/verdict.py) into `relai/bin/` and record the copy in
`relai/UPSTREAM.md`. It uses `summarize.py` and `_common.py` there, so bring those up to the
plugin's version first when they are older ([upgrades](../start/template/docs/upgrades.md)).

1. Run it without `--decide-on`, one `--option` per option, with `--out
   relai/records/verdict/<date>-<slug>/`, to get the trade-off. It leaves out tasks that not every
   option scored and lists them; it exits 2 when no task is shared.
2. When the result is not a clear call and extra attempts were agreed before the runs, run them
   for every option on the same frozen tasks and run the script again on all runs with
   `--extended`. When more tasks could settle it, recommend building them with the coding-evals
   skill as a next step; a verdict on the larger set is a new comparison.
3. Show the trade-off ([method](references/method.md), *Reading the results*) and ask which of
   its sides matters most to the team, with a recommendation tied to what they said before the
   runs. Then run the script again with the settings that express their choice, so the headline
   and card state it. Record the choice in `decisions.md`, and say in the report when it differs
   from the priorities stated before the runs.

## Report

Follow [method](references/method.md), *Reading the results*: the trade-off first, then the
choice and why, how sure each difference is, the limits, any extension of attempts, and what
would change the result. Give the path of `card.svg`; it shows option names and numbers only, and
a title when the user gives one (`--title`). The card is a starting point: when the trade-off has
more dimensions than it shows (more options or metrics, a second reading of the same attempts),
adapt it or add another, taking every number from `verdict.json`. Update `STATUS.md`.

## Done when

- The options, what matters, the margin, task selection, effort and judges were agreed with the
  user, or explicitly delegated, and recorded in `decisions.md` before the runs.
- Every option ran the same frozen tasks with the same attempts, and its judges were scored
  (coding-evals *Done when*, Run).
- The user saw the trade-off and chose which side matters most; `verdict.py` wrote
  `verdict.md`, `verdict.json` and `card.svg` for that choice under `relai/records/verdict/`, with
  the reading appended.
