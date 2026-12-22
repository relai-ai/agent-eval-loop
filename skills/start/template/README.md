<!-- relai 0.1.4 -->
# relai/

Keep requirements and risks in `wiki/`, evaluations in `tests/` and measured changes
in `changes.md`. See `STATUS.md` for progress and next steps. Anyone can run and extend
this project with the declared runner and bundled Python checkers, without the plugin.

Read the sections relevant to your task. Adapt activities to the requested outcome.
Keep later options brief. Approval of a finding or priority alone authorizes no further
stage. Respect evidence, authorization, budget and measurement rules throughout.

Direct fixes and native regression checks need no eval setup. Maintain [useful knowledge](#maintain-useful-knowledge)
and reuse existing records when they preserve the evidence. This layout is the RELAI
default. Checker formats apply only to their consumers. [Adapt or replace implementations](#adapting-supplied-implementations)
within scope and verify the affected guarantees.

| File | Read it when |
| --- | --- |
| `docs/files.md` | Writing or reading `relai.toml`, a test, scores, judges, mocks, the wiki, `feedback.md`, `changes.md`, the decision records under `records/` or the state under `work/` |
| `docs/harbor.md` | Running Harbor, or setting up a hosted runner for pull requests |
| `docs/native.md` | Writing or using a native runner |
| `docs/board.md` | Rewriting `STATUS.md` |
| `docs/upgrades.md` | Copying or upgrading supplied files, including task verifiers |

## Fixed rules

Choose how to start the agent, build adapters and images, design tests and invoke
the runner within these rules.

1. **Declared runner.** Record the choice and reason. Use Harbor at `[harbor].version`
   by default, or a project or benchmark runner meeting `docs/native.md`.
2. **Recorded trials.** Record real model messages, tool calls and results in causal
   order. Each evaluator returns an in-bounds score on any declared `levels` plus
   feedback, or an explicit error. Native formats are fine except where consumers
   require ATIF or the bundled layout. Without a trajectory, agent-neutral tasks
   can use workspace, service state, journals or declared outputs. Mark checks
   needing that trajectory “not recorded.” Missing primary evidence leaves success
   unmeasured. Document recording limits and retain evidence for every claim.
3. **Containment.** Use containers by default. Host trials require explicit authorization
   (possibly already agreed) and reviewed sandboxing or simulated tool boundaries.
   Block access to hidden tests, graders, credentials, other trials and unrelated
   files, and prevent outside effects. Launchers, working directories and environment
   allowlists alone cannot isolate trials. The example native runner provides no sandbox.
4. **Live source.** Supply behavior-changing files (`[target].live_paths` in `relai.toml`)
   from current source on every trial. Never bake them into the image.
5. **Frozen tests.** Changes require `freeze.py --reason`, a `decisions.md` entry and
   fresh review. After recording user agreement or existing authority for a repair,
   `freeze.py --begin-repair` opens it until refreeze and suppresses repeated edit
   prompts. Never use it to bypass approval. Independent reviewers need fresh context.
   Scale review to consequences, including focused diff review for routine direct fixes.
6. **Secrets.** Users supply credentials through the project mechanism or `relai/.env`.
   Refer to secrets by name. Coding agents must never read or print values. Helpers
   may use named credentials for authentication and redaction without exposing them.
7. **Mocks.** Obtain or confirm authorization (`decisions.md`). Replace only a dependency's
   client boundary. Keep the agent, model and tool logic real.
8. **Reproducible tasks.** Declare authorized dependencies for the chosen environment.
   Require hosted portability only when needed. See `docs/harbor.md` for the bundled
   hosted builder. Other integrations must demonstrate equivalent guarantees.
   Identify conditions essential to the scenario, expected outcome and claimed difficulty.
   Control dependencies where practical and recheck variable conditions before relying on
   scores. Enforce known mechanical restrictions with executable guards, before execution
   where possible. Retain actual conditions and evidence. Report violations as invalid
   or unmeasured through explicit error or validity reporting. Exclude them from success
   rates and distinguish them from agent failures.

## Terms

- **Evaluated agent.** Establish its purpose and operating context from project evidence. Use
  those expectations when analyzing behavior or designing tests; keep important unresolved
  assumptions explicit. A conversational interface or simulated user is appropriate only when
  it fits the agent being evaluated.
- **Splits.** Every test is `development` (the default: its runs may be read for diagnosis),
  `held-out` (optional: scored to decide whether a change is kept, never read for diagnosis), or
  `final` (a benchmark's test split: reported only, at the end or when the user asks). Scores
  used repeatedly for keep-or-reject decisions are selection evidence, not an independent final
  assessment; say so when reporting them.
  Held-out scores may continue supporting selection under the agreement with that disclosure;
  reuse does not automatically exhaust them. Diagnostic inspection changes their assessment
  role: record that change, and do not later call the inspected evidence untouched assessment.
- **Comparable runs.** Identify the intended intervention: the agent's code, prompts, model or
  settings may change. Hold the relevant measurement conditions (tests, grading, runner behavior,
  tool versions and external conditions) stable, or explain differences and which conclusions they
  support. Each side's measured source must be recoverable; a commit plus an unexplained dirty tree
  is not. `summarize.py` computes observed differences for matched case identifiers and raises
  notices about evidence limitations, including changed tests or runners. A numeric delta or
  successful exit does not establish comparability. Reuse a baseline with a rationale, and report
  unmatched cases and each side's scored/attempted counts.
- **Observations, not verdicts.** `summarize.py` describes means and variability. A higher mean
  is not a win, an equal mean is not equivalence or absence of harm, and a stronger claim needs
  its own justified method, such as the `verdict` skill's for choosing between coding agents.
- **Agreement.** The objective, guardrails, scope, budget, check-ins and delivery for improvement
  work: the user's existing instructions, an improvement agreement (`records/improve/plan.json`), or
  a loop contract (`records/loop/state.json`). The **objective** is the measure that must improve
  (behavioral success, cost or latency); **guardrails** are the other measures a change must
  keep within agreed bounds. During a loop its contract is the active agreement, including
  covered improvement work; otherwise use the current improvement agreement. Do not create
  conflicting duplicate budgets.
- **Incumbent.** The last accepted version of the agent, initially the user's code.

## Comparing agents

Before designing coding or service comparisons, identify participants or compatibility
needs, inputs, interaction lifecycle, outputs, permissions and available evidence.
Recommend ways to resolve consequential conflicts and continue independent work.

- **Question.** Match models to compare harnesses. Use native defaults to compare
  products. For controlled comparisons recommend bare agents or matched guidance in
  each agent's files. Verify effective guidance and disclose intentional differences.
- **Conditions.** Keep frozen tasks, grading, effective permissions, service access and
  resources stable except for intended differences. Recommend equal attempts and
  adequate timeouts. Explain differences and report timeouts. Hitting an agreed limit
  can be a result in itself.
- **Coverage.** Prefer shared capabilities for controlled comparisons. Agree whether
  missing product capabilities count as failures or coverage gaps. Report eligible,
  attempted and scored counts per subset. Document exclusions alongside the summarizer,
  which sees only attempts.
- **Scoring.** Report primary full marks as solved rate with scored/attempted counts.
  Coding requires a workspace code primary. Semantic service tasks may use a validated
  judge. Missing evidence cannot establish success. Rank only on common recorded checks.
  Show coverage and separate additional checks and capability subsets.
- **Cost.** Give tokens, time and cost with recording coverage, per attempt and per
  solved task where useful. Compare money only on a shared basis. Token prices cannot
  establish subscription charges.
- **Uncertainty.** Pair tasks against a baseline (`bin/summarize.py --baseline`) when
  helpful. Report unmatched cases, selection effects and uncertainty. Limit conclusions to what
  the sample size and difficulty support.

## Maintain useful knowledge

Across skills, maintain EvalsWiki (`wiki/`), local state and reusable assets when future
work benefits. Respect scope, read-only requests and opt-outs. Answer immediate questions
without requiring setup. Inspect existing records first. Update or initialize them as
needed and retire superseded conclusions.

Give each durable requirement, decision, supported risk, correction, lesson and open
question one home. Preserve its evidence, applicability and uncertainty. Keep protected
assessment contents out of optimizer-visible knowledge. Link summaries to the source
instead of copying evidence or synchronizing counts by hand. Report material changes.

Reuse and consolidate project scripts, adapters and queries for concrete needs. Preserve
user changes. Leave reusable work runnable in the project's language and conventions.
Use project-relative defaults and separate variable inputs such as selections, datasets
and output paths. Keep fixture ids, expected counts, domain checks and assumptions
explicit where useful. Weigh maintenance cost against likely reuse.

## Layout

| Path | What it holds | Committed |
| --- | --- | --- |
| `STATUS.md` | Progress board and next step (`docs/board.md`) | yes |
| `relai.toml` | Target and its configuration, live paths, runner, judge settings | yes |
| `changes.md` | Every attempted change to the agent: what, why, before/after, kept or not | yes |
| `feedback.md` | The user's feedback on specific runs and judge scores, and what each answer became | yes |
| `decisions.md` | The user's choices and the coding agent's stated assumptions, newest last | yes |
| `UPSTREAM.md` | Source versions/commits and adaptations of copied files (`docs/upgrades.md`); an existing equivalent record is fine | yes |
| `docs/` | The detailed contracts listed above | yes |
| `bin/` | The shared checkers (below), plus any example script copied from the plugin | yes |
| `harness/` | How the agent runs in a trial: adapter, recorder, image recipe; `mocks/` with `MOCKS.md`; `smoke/`, the smoke test | yes |
| `wiki/` | `requirements/`, `risks/`, `open-questions/`: one page per item; `index.md`; `attachments/` for cited trace excerpts | yes |
| `tests/<id>/` | Focused tests, with distinguishable criteria for combined behaviors | yes |
| `benchmarks/<id>/` | A benchmark from another repository: its README, and its case template and `cases/` (import) or its adapter (wrap) | yes |
| `evaluators/<id>/` | Criteria shared across tests | yes |
| `setups/<id>/` | A team's setup for coding agents, laid out as in a repository root (the `coding-evals` skill) | yes |
| `repos/<key>/` | A repository profile: what every coding task built from that repository shares (`docs/files.md`, *A repository profile*) | yes |
| `frozen.json` | Digests of frozen tests (written by `freeze.py`) | yes |
| `records/` | Decision records teammates need: scenario tables and grader previews (`eval/`), fresh reviews (`reviews/`), the improvement agreement and lessons (`improve/`), the loop contract and iterations (`loop/`), decisions between coding agents (`verdict/`), screened task candidates and why each was kept or dropped (`eval/screening/<key>.json`, written by `screen.py`) | yes |
| `.env` | Secret values | never |
| `work/` | `runs/` (measurements of this checkout), `candidates/<name>/` (worktrees and runs of proposed changes, never mixed into `runs/`), `setups/<id>-<digest>/` (run copies of frozen coding tasks with a setup installed, built by `apply_setup.py`), `improve/state.json` (resume checkpoint), `judge-repos/` (read-only copies of task repositories the example judge reads), `controls/` (`controls.py` records, read by `freeze.py --require-controls`), `profiles/` (`repo_profile.py` records), `screening/<key>/` (a bare copy of the source repository and replay logs), `benchmarks/<id>/ledger.json`, scratch | never |

## Checkers

The checkers use Python 3.11+ and the standard library. Harbor checks use `[harbor].version`
through `uv`. See [Adapting supplied implementations](#adapting-supplied-implementations).
The table describes project writes. Checks are read-only unless indicated.
Exit status 0 means success, 1 means findings (including a changed frozen test) and 2 means
a usage or environment error. Errors go to stderr. `--json` prints machine-readable output
on stdout, except `summarize.py --json <path>`, which writes the full evidence to that file.

| Command | Use it |
| --- | --- |
| `python3 relai/bin/check_task.py relai/tests/<id> [--cloud] [--verifier [--fixture DIR]]` | After writing or changing a test. For coding tasks, `--review` shows the current revision and local control results. `--like TASK` also compares shared inputs with an example. `--cloud` additionally checks the bundled hosted-builder recipe; local checks do not require anonymous public images. `--verifier` (Harbor only) runs the verifier in the local container engine on a synthetic normal and empty-reply trajectory; `--fixture DIR` adds files to `/logs/agent` |
| `python3 relai/bin/check_task.py relai/tests/<id> --results DIR [--expect-error ID]` | Offline validation of one preview case's verifier output against every declared code evaluator. Repeat `--expect-error` for intentional negative-control errors. Checks scores, bounds, feedback and errors without infrastructure checks or execution; behavioral correctness and judge previews still need review |
| `python3 relai/bin/check_task.py relai/work/<copy> --frozen tests/<id>` | On a repair copy kept outside `tests/`: compares it with the frozen test and lists the files that differ |
| `python3 relai/bin/controls.py relai/tests/<id> ... [--jobs N] [--preview ID,...] [--record]` | Validate coding tasks in fresh offline containers. Save results under `work/controls/`, full feedback for previews, and passing evidence in the unfrozen task README with `--record`. Use `--plan` to inspect commands, `--preflight` to check first commands, `--only` for a subset and `--fresh` to bypass reuse. See `--help` before cleaning images |
| `python3 relai/bin/repo_profile.py <key> [--commit REV] [--repeat N] [--fresh] [--plan]` | Check a [repository profile](docs/files.md#a-repository-profile) before assembly. Report hangs, inconsistent exits and workspace changes. Writes to `work/profiles/` and `work/screening/` |
| `python3 relai/bin/screen.py <key> inventory\|add\|replay\|case\|design\|verdict\|show\|status` | Find changes in Git history, replay tests offline and record selection evidence and [candidate designs](docs/files.md#candidate-designs). Writes to `records/eval/screening/` and `work/screening/` |
| `python3 relai/bin/scaffold.py <key> <candidate id> ... (--like TASK \| --verifier DIR)` | Create tasks from a profile and [prepared inputs](docs/files.md#prepared-task-inputs), update each candidate's `task` field in the screening record and cache files under `work/screening/`. Use `--like` to reuse validated setup or [`--batch`](docs/files.md#preselected-batches) for preselected fixes |
| `python3 relai/bin/check_trajectory.py <file> [--turns N]` | On a trial’s ATIF v1 JSON or [consolidated v2 JSONL](docs/harbor.md#trial-trajectories) |
| `python3 relai/bin/check_candidate.py <candidate> [--changes PATH] [--state PATH]` | Before a candidate's measured comparison under the `improve` skill; checks its `changes.md` entry has the labeled lines `docs/files.md` lists and notes a missing or incomplete checkpoint |
| `python3 relai/bin/check_wiki.py [relai]` | After changing the wiki or a test's `covers`; checks typed pages, a present wiki index and managed attachment JSON syntax, not factual fidelity |
| `python3 relai/bin/summarize.py <run dir> [--baseline <dir>] [--details] [--json <path>]` | During or after a run; concise by default (a run in progress also shows trials finished of the total and not finished), `--details` for full tables, `--json` for complete per-attempt evidence and candidate/baseline/comparison warnings. Notices do not change the exit status. Comparison JSON reports `observed_change` (`higher`, `lower`, `equal`, `not-comparable`) and descriptive `noise`/`se` |
| `python3 relai/bin/freeze.py relai/tests/<id>` | Record the digest in `frozen.json` before the first real run. Use `--reason` to re-freeze a change, `--begin-repair --reason` to open an agreed repair, `--check` to report, `--require-controls [--controls PATH]` to refuse unless `controls.py` (or Harbor oracle and nop trials) passed on the current files |
| `python3 relai/bin/apply_setup.py <setup id> relai/tests/<id> [...] [--setup-root DIR]` | Apply a team’s setup to run copies under `work/setups/` and record its digest. The frozen tasks stay unchanged |
| `python3 relai/bin/run_queue.py relai/work/runs/<run-id> init\|run\|status` | Writes only to the given run directory. `init --tasks ... --agents <ids>` queues every (task, agent) pair, `run` starts one Harbor job per pair still missing trials and resumes after a restart, retrying only missing attempts, `status` shows each pair (the `coding-evals` skill) |
| `python3 relai/bin/benchmark.py init\|sample\|batch\|record\|fidelity\|exclude\|coverage <id>` | Write the ledger under `work/benchmarks/`. Use `init` to set splits and sample size. Choose a `batch`, `record` each run, check `fidelity` against the benchmark scorer and `exclude` cases that cannot be scored fairly |

Example scripts (a Harbor agent and launcher, a native runner, an API judge, a trace triager, a
skeleton for single-call tests and a code-evaluator helper) live in the plugin's `examples/`. None
is part of `relai/` until an integration chooses it; then it is copied, owned and adapted like any
project code, or replaced by a project-native equivalent that meets the same contract. Some
installs (the Skills CLI, Gemini CLI or a manual copy of the skills) do not include `examples/`:
then fetch the needed file from the plugin repository (github.com/relai-ai/agent-eval-loop) at the
installed version, or write a project-native equivalent.

## Adapting supplied implementations

When an example or helper fails or doesn't fit, diagnose it and repair, adapt, replace
or bypass it within scope. Verify execution, recording, measurement and safety guarantees
with focused checks. Reuse applicable plugin tests without requiring the whole suite.
Disclose limitations. A failed script alone cannot establish agent failure or block
independent work.

Record differences relevant to the claim. An adapter or parser fix can preserve meaning.
Changes to grading, coverage, relevant conditions or acceptance criteria require controlled
repair and comparable evidence before optimization resumes. Never drop a failing check
just to claim success.

## Prerequisites

Check these before the first trial, and again when a trial fails for an environment reason. Check
keys by name only: confirm `NAME=` is present in the environment or `relai/.env` without reading
or printing the value.

- **Every runner:** Python 3.11+ for the checkers; every key `relai.toml` names is set:
  `[runtime].env`, and with API judges `[judge].api_key_env` or the provider's default
  (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`).
- **Harbor:** `uv`; a running container engine Harbor drives locally (`docs/harbor.md`) that runs
  containers and shows temp-directory files through bind mounts. A mount the engine
  cannot see arrives empty without an error (VM-based engines such as Colima may share only the
  home directory), so keep mounted paths, including `TMPDIR` for the checkers, under the home
  directory. A task with a restricted network also needs the engine's image builder for Harbor's
  egress sidecar (`docker buildx` on a Docker CLI; the Harbor notes).
- **Native:** the integration declares and checks its own runtime and containment (Fixed rules, *Containment*).
- **When Harbor or a container engine is missing:** tell the user what is missing and the
  alternatives: start or install a supported engine, a native runner with authorized containment
  (`docs/native.md`), or a hosted runner (`docs/harbor.md`). For the supplied Harbor service-task
  layout, choose an environment supporting Harbor's multi-container tasks (`docker` or another
  with Compose support). Native integrations demonstrate equivalent guarantees through their
  own infrastructure.

## Establish the purpose

Before consequential selection, design or optimization, distinguish the agent's purpose
from what the user wants to learn or decide. Check the request, evidence and agreements
first. Record assumptions separately from confirmed choices. Ask only about consequential
gaps and pause only dependent work. Exploration can leave later decisions open.

- **Intended use.** Clarify whether the goal is finding weaknesses, estimating everyday
  reliability, detecting regressions, selecting a product or improving a workflow.
  Choosing participants or setups alone leaves that open.
- **Selection.** Explain how sources, difficulty and the mix of representative tasks,
  known failures and difficult probes serve that goal. Disclose selection bias.
  Never report failure-selected results as typical or promise that a hard case will fail.
- **Priorities.** Define success (solved rate, all-check pass rate or another measure).
  Identify objectives, guardrails and informational metrics. Leave unresolved weights
  and tradeoffs to the user. Evaluation budget alone says nothing about runtime preferences.

Apply those choices to scenarios, instrumentation, sampling, acceptance and reporting.
Before cost or timing comparisons define what counts (agent work, setup, judging),
the unit (attempt or solve) and the relevant response or completion event. Disclose
missing metrics and limit claims accordingly.

## Working with the user

- **Approval points.** Confirm consequential choices outside existing authorization,
  including priorities, scenarios, grader previews and improvement agreements.
  Report findings directly. Restate consequential changes after discussion and finish
  the request. Clarification alone never authorizes a later stage.
- **Delegated approvals.** Users may delegate scenario or task selection and scoring
  previews to fresh independent review. Check agreements, loop settings and `decisions.md`.
  If participation is open, offer delegation once at the first build checkpoint.
  Record the answer in `decisions.md`. Reuse settled choices while they still apply.
- **Recommendation first.** Use the host's question tool when available, otherwise chat.
  Explain the decision and practical consequences in plain language. Lead with a supported
  recommendation. Distinguish findings, defaults, what the answer approves and what can
  wait. Group related decisions but keep each independently answerable. Never require
  a file edit to reply. Append answers and consequential assumptions to `decisions.md`.
- **Unfinished decisions.** Raise consequential open questions at a useful checkpoint,
  including nonblocking ones. Explain coverage gaps and follow-up implications. Resolve
  or explicitly defer each. Record when to revisit it. Check existing items on later
  requests and resurface only relevant, actionable or changed questions.
- **Connected review.** Use stable references across chat, app and board. Link directly
  to the item and its evidence. Apply answers from any surface to the authoritative
  record. Reconcile stale views before asking again. Explain changes and remaining work.
  Distinguish comments, verdicts, policy and approvals. Record the approved subset,
  revision and limits. Reassess affected approvals after changes. Reviewed markers
  and partial approvals never cover unseen scoring or other items.
- **When the user is asked.** Questions wait for a natural moment; only a blocking item
  interrupts a step.

  | Moment | What is asked |
  | --- | --- |
  | End of `discover` | Consequential unresolved choices relevant to the request, including nonblocking policy questions and feedback on runs; resolve or explicitly defer them, explaining coverage and follow-up implications |
  | Start of an `eval` build | Only what is still open: where to start when there are no risks, what the results will decide, how involved to be (delegated approvals), and on first use the harness setup questions |
  | `eval` scenario approval and grader preview | Approval of the scenario table (with the build's cost) and of the grader preview, in manageable subsets |
  | End of an `eval` run whose judges scored real trials for the first time, or after a rubric change | That run's judge checks, while the run is fresh, and the pass mark if it is unset |
  | `coding-evals` scope and task selection | Unresolved scope and task selection, combined when ready, and how involved to be (delegated approvals); the run plan when paid runs are planned; reuse existing authorization |
  | `coding-evals` check preview before freezing | Scoring and coverage approval still needed, with the independent review's verdict, in manageable subsets; a delegated independent review may cover it |
  | Before the `coding-evals` pilot (the first paid run) | What the run plan left open |
  | After the `coding-evals` pilot | The full-run budget, from the pilot's measured cost, unless an approved budget covers it |
  | End of the first `coding-evals` run that scored real trials | Its judge checks, and the pass mark if it is unset |
  | Each `loop` iteration's digest | Everything pending; a blocking item is asked at once, and only it pauses the loop |
  | Whenever the user asks | Everything pending |

  Group by decision effort. Recommend manageable batches or bulk choices. Prioritize
  blockers, likely failures, judge checks, then other questions. Close moot items first
  (`docs/files.md`, `feedback.md`). Report the remaining count on the board. Keep
  deferred items pending.
- **Reviewable handoffs.** Lead with findings and distinguish decisions needing a
  verdict. Recommend a first batch and offer guided chat or a suitable app. Link to
  the relevant view, explain what to inspect and ask for the current decision.
  For trace feedback or source episodes, check the existing app and offer the
  `trace-review` skill even for small batches. Above the [review app threshold](#defaults),
  if no suitable app exists, build or extend one immediately and explain where to
  review. Keep chat available throughout.
- **Updates.** Lead with the answer, uncertainty and next useful action. Update `STATUS.md`
  for RELAI-managed state. Keep optional detail in linked records.
- **Closing summary.** Name deliverables and locations, sources, checks, approvals and
  delegations. State coverage, evidence counts, limits and useful follow-up. Link details.
- **Counts come from records.** Read counts, outcomes and spend from results, including
  during runs (`bin/summarize.py` for supplied runners). Report remaining allowance in
  its recorded units and scope. Avoid completion percentages and unsupported forecasts.
  Check spend visibility before scaling. If usage is missing, use authorized provider
  records when available. Isolate runs by key or sequential use without unrelated traffic.
  Distinguish tokens, price-based estimates and actual charges. Unattributable spend
  remains unknown.
- **Cost before spend.** Before paid runs state trials × attempts and cost and time per
  trial, using past measurements where available and labeling estimates. For long runs
  show how to monitor progress via the runner or `bin/summarize.py` and report completion.

### Resources and expectations

Reuse existing records and instructions for objectives, guardrails, allowed methods,
scope, resources, check-ins and delivery. Record consequential decisions there. Ask
before exceeding authority or changing limits. Respect restrictions throughout. The
`improve` skill covers experiment planning.

Identify relevant caps (money, active or elapsed time, attempts), scope and whether
they are cumulative or additional. Keep experiment allowances separate from runtime
limits on the evaluated agent. Changing runtime limits needs applicable authorization
and comparability checks.

Before the first parallel trials or judges, confirm a maximum with the user across
all batches and judge runs. Recommend concurrency using free memory, measured runner
footprint, provider limits and available time. Explain speed versus memory pressure,
disruption and failures, including local load from remote trials. Keep all work
stoppable, including remote jobs. Stop only processes you started.

Before substantial spend, assess feasibility from comparable records or an authorized
pilot. Distinguish estimates and uncertainty from usage. If the allowance limits the
result, recommend a narrower scope, different measurement effort or justified extension.
Continue independent work. Reassess when costs, failures or another revision change
the expected outcome or capacity for final verification. Raise tradeoffs while the user
can redirect work. Overruns, transfers and resets require new authorization.

At stopping points state the binding constraint, findings and unsupported conclusions.
Recommend more resources only for a credible step that could change the decision. Explain
what it could teach and any measurement defect or missing approach that must be resolved
first. Report inconclusive results or no accepted change when warranted.

### Host notes

- Measuring another checkout (a worktree for a change, or the pre-change revision for a
  baseline): it gets the same `relai/` (copy it if it is not committed, and link `relai/.env`
  without reading it), and the harness runs that checkout's source.
- When independent review is required, use a reviewer with fresh context, such as a subagent
  without inherited history. Give it the review brief and the paths, never your own conclusions.

## Defaults

Starting points, not rules. Change them here or in an agreement, and record why in `decisions.md`.

| Default | Value |
| --- | --- |
| Questions per sitting | 8 |
| Judge flagged for low agreement | below 90% over 3 or more judge checks |
| Judge checks per new or changed judge | 1 or 2 (a high and a low score) |
| Labelled pull request revisions per repository for judge calibration (`coding-evals`) | about 10, recent, at least 3 accepted and 3 changed; declined ones when the history has them |
| Traces that call for triage instead of reading each in full | about 50 or more |
| Review app threshold: traces to review above which RELAI builds a review app without asking | 5 |
| Triage pilot before a full run | 20 traces |
| Benchmark fidelity pilot | 3 to 5 cases |
| Benchmark split small enough to run whole | under about 50 cases |
| Benchmark held-out sample (`benchmark.py init --held-out-n`) | 80 cases |
| Derived benchmark splits (`--derive-splits`, only when agreed) | 60/20/20 by category; or a fifth of development when only the validation split is missing |
| Board history | last 5 runs per test; last 5 changes |
| Priority suggestion (the `improve` skill's `prioritization.md`) | decay 0.7, exploration 0.3 |
