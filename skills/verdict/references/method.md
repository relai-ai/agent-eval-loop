# How the verdict is computed and reported

## The model

`verdict.py` compares two options task by task. For each task it counts the attempts that met a
metric out of those decided, for both options. A hierarchical logistic model treats the tasks as
a sample of the repository's work: each task has its own difficulty, shared by both options, and
the leader's advantage varies from task to task around a typical advantage. The script reports:

- **Confidence the leader is ahead:** the posterior probability that the typical advantage is
  above zero.
- **Gap:** a 90% interval for the typical advantage, in rate points at the options' pooled rate.
- **Within margin:** the probability that the leader's advantage is under the agreed margin.

Repeated attempts on one task count for less than new tasks, because the model separates
variation between tasks from variation between attempts. The priors are weakly informative and
fixed in the script, so the same runs always give the same numbers.

The model was checked on the 900 recorded trials of the [RELAI coding-agent evaluation
suite](https://arxiv.org/abs/2612.02506) (50 tasks from 20 public repositories, six coding
agents, three attempts each). Task subsets were drawn from each half of the repositories in
turn, using the script's priors, and the stated confidence was compared with how often the
subset's leader also led across all tasks of its half:

| Tasks | Comparisons with a 95% call | Calls that were right | "Within 10 points" stated at 80% when the leader was really over 10 points ahead |
| --- | --- | --- | --- |
| 3 | 2% | 90% to 95% | 33% to 41% |
| 6 | 7% to 9% | 96% to 98% | 19% to 25% |
| 10 | 10% to 13% | 98% to 99% | 7% to 16% |
| 15 | 13% to 20% | almost all | 3% to 7% |

Among those agents most gaps were under 10 points, so "too close to call" was the common correct
answer. Between-task variation was two to five times the variation between attempts of one task,
and over half the tasks gave both options the same result. Cost and time differences were
clear on 3 tasks.

## Measurement effort to offer

Offer these with the estimated cost of each (tasks × options × attempts at the measured or
estimated cost per trial), recommending one for the decision and budget:

| Choice | Tasks | What it can support |
| --- | --- | --- |
| Quick look | 3 to 5 | Cost and time; a quality difference only when it is large (about 15 points or more). Usually "too close to call". No "as good as" claim |
| Standard | about 10 | Quality differences of about 10 points or more |
| Thorough | 15 to 20 | Differences of 5 to 10 points, and "as good as" claims |

Three attempts per task is the default; more tasks narrow the answer faster than more attempts.

For an inconclusive result, offer:

1. **Report it** with what limited it and what more evidence could show (the default).
2. **An extension agreed now**, used only if the first result is not a clear call (rule `leaning`
   or `too close`): a named number of extra tasks (for example 5 at a time, up to a total) and
   its cost cap. Extending after
   seeing results makes a wrong call slightly more likely (in the check above, extending 3 to 6
   to 9 tasks was right 93% to 97% of the time at a 95% bar; 5 to 10 to 15 was right 97% to
   98%), so the report says the tasks were extended and when.
3. **Pause and ask** with the result in hand.

An extension adds the same new tasks for every option, built and frozen like the first ones,
with the same attempts.

## Decision settings

Each setting is a `verdict.py` option, recorded in `decisions.md` before the runs:

| Setting | Default | Meaning |
| --- | --- | --- |
| `--decide-on` | none | The metric the decision rests on. Without it the report shows the trade-off and picks no option |
| `--guardrail` | none | Metrics on which trailing the leader is reported for that option |
| `--prefer-cheaper` | off | When a cheaper option is within the margin of the leader, choose it |
| `--margin` | 0.10 | The difference in rate the user would act on, as a fraction (0.10 is 10 points). A wider margin makes "as good as" easier to reach and less strict |
| `--bar` | 0.95 | Confidence for a clear call. Lower bars give more calls and more wrong ones |
| `--lean` | 0.80 | Confidence for "leaning" and for guardrail notices |
| `--within-bar` | 0.80 | Confidence that a cheaper option is within the margin |
| `--min-tasks-within` | 10 | Fewest compared tasks for an "as good as" claim |

The script applies the rule in its docstring and records its name in `verdict.json`
(`decision.rule`); the coding agent does not overrule it. When the user's priorities do not fit
these settings (for example a cost cap, or time as the deciding measure), run without
`--decide-on`: the headline then states the trade-off, and the reading applies the user's rule to
it.

## Reading the results

The report is `verdict.md` beside `verdict.json` and `card.svg`. Lead the chat summary with the
headline, then the options table, then a short reading that someone who was not in the
conversation can follow:

- What each option is ahead on, with its confidence, and what it costs per attempt and in time.
- The trade-off the user faces when no option leads on everything, in terms of their stated
  priorities.
- What limits the result: the number of tasks, how they were selected, tasks or attempts left
  out and why, the judge that scored merge-ready, codebase fit and trustworthy, instruction
  files that favor some agents, and possible contamination.
- What would change it: for example "about 10 more tasks would show whether the 8-point gap
  holds".

Wording: state the task count and attempts with every confidence; write "no difference detected"
rather than "equal" or "the same"; write "on this repository's tasks" rather than "a better
model"; report a guardrail notice beside the headline it qualifies. Append the reading to
`verdict.md` under *Reading*.
