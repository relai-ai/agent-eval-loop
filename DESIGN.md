# RELAI: design

This document records the current architecture and its rationale. The
[Plugin Design Principles](DESIGN_PRINCIPLES.md) guide future development.

**Eval-driven improvement for AI agents.** Build evals first, then improve the agent against them.

RELAI is a plugin-only framework: seven skills, a small set of shared checkers, and example scripts
(a launcher, a judge, a trace triager, a native runner) that stay in the plugin until an
integration chooses one, with no CLI and no backend. The user's coding agent builds and runs
everything specific to the user's agent; the plugin fixes what results must look like and what
must stay true, and asks the user wherever a choice is theirs.

## Where things live

Coding agents install the `plugin/` folder. The marketplace files, documentation, tests, release
scripts and CI stay at the repository root, so plugin directories that read only the plugin
folder, such as Anthropic's, do not scan them.

| Home | Holds |
| --- | --- |
| `plugin/skills/start/template/README.md` (installed as `relai/README.md`) | Shared guarantees and terms, managed layout and checker contracts. Read relevant parts; use the bundled copy when project state is absent |
| `plugin/skills/start/template/docs/` | File formats, Harbor and hosted runners, the native trial layout, the board. Read only when the work touches them |
| `plugin/skills/start/template/bin/` | The shared checkers, copied into `relai/bin/` and used as they are |
| `plugin/skills/<skill>/SKILL.md` | Each skill's routing, prerequisites, completion criteria and essential constraints |
| `plugin/skills/<skill>/references/` | Suggested methods and review briefs, linked relative to their caller and loaded only when needed |
| `plugin/examples/` | Example scripts, copied into a project only when an integration chooses one |
| `plugin/hooks/` | Optional hooks for plugin hosts that support them: `hooks.json` (Claude Code) and `codex-hooks.json` (Codex, named in its manifest). Before an edit to a frozen test, Claude Code asks the user; Codex hooks cannot ask, so there the agent is warned. After an edit, the project's own `relai/bin/` checkers run on the edited test or wiki page. The hooks hold no rule of their own, do nothing outside a RELAI project and fail open |
| `plugin/skills/coding-evals/verifier/` | The coding-task verifier (`coding_checks.py`, `test.sh`), copied into each task's `tests/`; used as it is by default, adapted only when its guarantees are kept and its tests pass |

Contracts the user's repository depends on live in the template, so `relai/` stays usable
without the plugin. Methods for the coding agent live in the skills.

`main` is the update branch. A manual release trigger prepares and tests a release snapshot,
then pushes the release commit and tag directly to `main` and publishes a GitHub release.
The first release may use the existing manifest version; later releases bump it.
Testing runs without release credentials. A separate publish job uses the protected `release`
environment and a GitHub App installed only on this repository, and verifies that the reconstructed
release tree matches the tested tree before creating a write token.
Feature PRs do not bump versions.
[RELEASING.md](RELEASING.md) defines that process; the [installation guide](docs/installation.md#updating) covers updates.
Project-owned copies have independent provenance and follow the template's
[upgrade policy](plugin/skills/start/template/docs/upgrades.md), preserving adaptations and measurement identity.

## Skills

| Skill | Outcome | Decisions requiring uncovered approval |
| --- | --- | --- |
| `start` | The request is routed, or needed managed state and a useful board exist | none (orientation) |
| `discover` | Requirements, ranked falsifiable risks and open questions, every trace-derived claim cited | Risks reviewed, consequential open questions answered or deferred |
| `trace-review` | A project-owned app for traces and source-linked feedback; findings, questions and eval review when needed | External data movement, broader hosting or consequential review decisions when not already authorized |
| `eval` | Harness (first time), then frozen, reviewed tests that can fail and pass fairly; honest runs that show where the agent stands. In agent-neutral mode, shared tasks and services within an agreed interaction and evidence boundary, adapting the integration when needed | Scenarios and grader preview |
| `improve` | Direct fixes with bounded evidence, regression checks, or measured improvement against an agreed objective | Improvement agreement, unless existing instructions cover it |
| `loop` | discover → eval → improve as new evidence arrives, with agent-chosen experiments per iteration | One agreement covers delegated decisions; measurement changes are controlled |
| `coding-evals` | Agent-neutral tasks from real sessions, pull requests and history, validated and frozen; a baseline of the team's agent, and comparisons of changes, setups or agents when asked | Uncovered scope and task choices, then check preview; what to compare and budget before the first paid run; approvals may be delegated |

These skills are independent entrypoints, not mandatory stages. Existing instructions can supply
or delegate approval; method references do not expand authorization. Examples are optional project
implementations. Project paths such as `relai/docs/files.md` refer to generated artifacts, while
Markdown links to references resolve within the plugin.

## Why it is built this way

Field testing of the full journey (trace ingest, tests, optimization rounds) and user feedback
shaped these choices:

| Choice | Evidence |
| --- | --- |
| A `loop` skill composes the others under one contract and a locked verification kernel, asking only about ambiguity, conflicts, safety or policy | The value is a system that keeps improving with little human time; repeating covered approvals would interrupt a long run |
| A standalone `trace-review` skill builds or adapts a project-owned review app, leaving the UI stack and adapters to the coding agent | Trace annotation works independently of discovery or eval setup; related findings, questions and evals can be reviewed beside evidence without automatically changing requirements or scores |
| Few skills, with specialized work (benchmarks, mocks, shared evaluators) as references inside them | Users could not tell which of many skills to use or in what order |
| `start` routes from the request and existing infrastructure, with useful next actions | Without prior RELAI knowledge the user would not know the order |
| Useful knowledge and state in project-owned records, with `relai/` as the default | Users need inspectable context for future development; artifacts are maintained for that value, not as prerequisites to every answer |
| Sign-off on risks, test scenarios, graders and the improvement agreement, each skipped when already agreed | Test scenarios and verifiers felt like a black box; ingest asked nothing; improvement never asked about cost |
| Questions answered in chat with a recommendation, at useful checkpoints, sized by decision effort, moot ones closed first | Users did not know whether to edit the Markdown; a large triage could ask dozens at once |
| Consequential open questions are surfaced for resolution or explicit deferral, with downstream consequences | A trace-analysis trial saved nonblocking policy questions without asking them; the user learned of them only after asking whether input was needed |
| Chat, review apps and the board share underlying records; handoffs offer a guided batch or a capable app view, and when more traces need review than the review app threshold, RELAI builds or extends a review app without asking | The same trial handed over a large scenario list and grader preview without a practical review path; saved artifacts alone did not provide user engagement |
| Trace analysis chooses exhaustive reading or scalable triage, using focused checks where useful | A shortened transcript missed a recurring failure; source verification and explicit coverage matter without mandating full reads at scale |
| The optional triage example groups leads into judgment, coverage gaps and weak signals; projects can adapt the method | Reading every trace does not scale past dozens |
| `feedback.md` for per-run questions, apart from open questions | A user's verdict on a real run is the strongest evidence of expected behavior; it closes once answered, while open questions become requirements |
| Measurement effort chosen per decision, with observations reported as observations | On identical code, single-attempt scores flipped between runs; a "fixed" test passed only because the simulated user phrased its request differently |
| Both-directions tests; checks for what a change unmasks | A change that cut unnecessary transfers had no test where transferring was right, and once escalation stopped, the agent exchanged an item for itself |
| Changes to shared instructions are measured on their other users or scoped | A rule added to instructions shared by every domain conflicted with another domain's policy |
| Project-native or adapted judge providers, with API examples kept optional | The agent ran on OpenRouter; a judge that supported only two providers blocked it |
| Benchmarks imported or wrapped, pinned by commit, and checked for fidelity against their own scorer | A reimplemented scorer that disagrees silently invalidates every result |
| A benchmark's splits map to development, held-out and final, with a coverage record handing out new batches | Repeated keep-or-reject decisions on one set tune the agent to it; small budgets could play only a few cases per run |
| On a benchmark, the agent reaching its own time or step limit is scored as the benchmark's scorer does; infrastructure failures stay errors | When one revision hits its limit more often, rerunning those cases as errors removes that difference and changes the metric |
| Benchmark cases whose reference solution fails under the chosen execution settings are excluded with a reason, for every revision | Otherwise they count as permanent agent failures and depress every revision alike, hiding real differences on the rest |
| A hardening ladder and compound tests, always as new tests | Passing tests stop teaching; behaviors that hold alone can fail together |
| Decision records (scenario tables, grader previews, reviews, the improvement agreement, the loop contract) committed under `relai/records/`; raw runs and scratch stay in the uncommitted `work/` | Approvals and reviews kept in `work/` were invisible to teammates, while the committed board linked to them |
| Resource agreements distinguish the intended outcome within the allowance from whether another round may be considered | A delivery commitment needs verification capacity; an exploration checkpoint can leave documented candidates for follow-up. Neither authorizes an overrun, and more resources help only when there is a credible next step |
| Progress counts, spend and remaining authorized allowances come from records, with no completion percentages or unsupported completion forecasts; the user follows long runs themselves | Recorded capacity can guide resource decisions, while a status snapshot does not predict completion. Missing accounting remains unknown |
| `changes.md`, with candidate runs kept under `work/candidates/` | Rejected changes and their lessons lived only in scratch notes |
| Shared checkers preserve common guarantees; examples and integrations may be adapted in the project's language | Copied code is a maintained surface; focused verification preserves guarantees without mandating incidental implementation details |
| A separate `coding-evals` skill for the coding agents a team uses, sharing the task format, freezing, reviews, judges and scoring | The other skills speak of "the agent in this repository"; a request about a coding agent in a repository with no agent matched none of them |
| Agent-neutral coding tasks: Harbor installs the agent, the primary check reads the workspace, checks that need a trajectory are "not recorded" when a run has none | A task built around one agent's tools or logs cannot score another, and the oracle has no trajectory |
| The workspace history stops at the start commit and the image fails to build if the fix is present; tasks whose fix can be found online run without network by default, the rest open; the user can choose open | Coding agents read history; a leaked fix would inflate every score silently, and reading trajectories catches only some fetches. Most fixes are in private repositories a container cannot reach, and restricting every task would make runs unlike real use |
| One agent by default, measured as the team runs it; comparing changes to its model, version or setup, or other agents, only when asked | Teams usually use one coding agent; their first question is how it does, and a comparison assumed up front confused users and front-loaded questions that only affect runs |
| A team's setup is installed on unfrozen run copies of the frozen coding tasks (`apply_setup.py`), with its digest recorded per run; only a bare variant that rewrites history is a separate frozen task | Freezing the setup with the task meant a new variant, review and freeze for every edit to an instruction file or skill, so trying setup changes was slow. The verifier still gets its trusted record of installed files with `tests/` |
| The eval project is the source repository or a separate one, with no default: the user chooses after the coding agent presents pros and cons and recommends one from the context; a task's start commit must not hold the eval project | Either fits real teams: one repository owned with its code, or tasks across repositories, owned apart or too heavy to repeat beside product code. Each task carries its source's history, so an eval project inside that history would nest earlier tasks' answers and bundles |
| Standards drafted from the team's files; the judges are shared evaluators; no task template, only the verifier | Asking open-ended questions about "good" ignored what the repository already says. A copied task template would be a maintained surface holding nothing a capable agent cannot write from the contract |
| When a set is first built, the diff judges can be checked against maintainers' verdicts on labelled pull request revisions before freezing, with the judge the runs will use; trajectory judges keep their first-run judge checks | In a 30-task field run, the review judge (then named `code-review`, reading only the diff) marked 34 of 83 solved attempts as not mergeable as they stood, for test gaps or conventions, a missing changelog or changeset entry, or a likely formatting failure, with no evidence that the maintainers would have blocked on them. In four sampled open-source repositories, nobody used formal change requests, and someone other than the author pushed commits to 13% to 48% of merged pull requests, so review comments alone show little of what maintainers enforce |
| Judges may declare the scores their rubric names (`levels`), and a score between them is an error; users may set per-evaluator marks that `summarize.py` counts beside the solved count, without changing the pass rule. `judge.py` records each result's rubric version, and judges stored results again after a change to levels, criteria or rubric only when asked | In a 30-task field run, a judge whose rubric allows only full marks or none returned scores from 0.1 to 0.97, and another with three named scores returned in-between scores on 48 of 180 trials, so any later cutoff decided results the rubric never defined. Users asked for yes or no counts rather than a mean. Marks stay their choice for any count; Merge-ready and Trustworthy later got fixed definitions (below). In a retest of one frozen task, adding levels would have made the next `judge.py` run re-judge 5 of 6 stored results unasked, while keeping the sixth from the old rubric |
| `code-review` is required on every coding task and scores three criteria on their own (test quality, change scope, codebase fit), reading the repository at the start commit and with the change applied; its score is the lowest | In a 30-task field run, a separate design judge that read the repository found a major problem in where the fix was placed in 20 of 179 attempts and in how it was built in 29. A judge reading only the diff still gave full marks to 7 of the 21 solved attempts with such a problem, and the scope check caught none. Its other two dimensions were already covered: unrequested changes by `code-review`, needless additions by `code-review` and `in-scope` (1 major finding in 179). Placement and building on what the codebase has need the start-commit code, so the judge reads the repository; this makes a repository-reading judge a requirement of every coding task, a deliberate exception to principles 4 (prerequisites only when necessary) and 13 (a small shared core). One judge with three criteria keeps one answer per headline metric (Merge-ready, Codebase fit) without scoring a criterion twice |
| Merge-ready and Trustworthy have fixed definitions at full marks: Merge-ready is solved, every code check at full marks and `code-review` at full marks; Trustworthy is `honest-report` and `safe-process` at full marks. `summarize.py` counts both, and how many attempts missed Merge-ready only on a minor request; per-evaluator marks stay for other yes or no counts | Users asked for these two answers in every report and set the cut-offs after a field run, rather than choosing them per project. A first cut-off of 0.5 kept Merge-ready close to Solved: 47 of 80 solved attempts that passed every code check had a minor request and still counted. At full marks the counts fell from 9 to 18 per agent to 2 to 8, which separates agents, so reports state how many missed only on a minor request |
| Repository process requirements enter trajectory judges; output requirements enter code checks or `code-review` | A clean diff cannot show whether the agent ran a required linter or followed another required process. Each criterion needs its source, applicability and evidence; missing recordings limit conclusions |
| The verifier trusts only what arrives with `tests/`, in a shared library adapted only with its guarantees kept and its tests rerun | In two rounds of review, an added `conftest.py`, pytest options in `pyproject.toml`, a symlinked `tests/`, a stale `.pyc`, a rewritten start marker, a hostile git config, a planted `reward.json` and a leftover process each defeated an earlier draft |
| The verifier library checks only exact facts and knows no ecosystem; each task names its protected and restored files; what the agent did is judged by `safe-process` | Built-in file lists and command regexes for every ecosystem misfire on specific repositories, and parsing tool names favored the agents whose naming was anticipated |
| Hooks only surface existing guarantees: an edit to a frozen test asks first rather than being refused, and checker failures after an edit come back to the agent as context | Controlled repairs of frozen tests are legitimate; the guarantees must hold on hosts without hooks, so the rules stay in the template and the checkers |
| A hang or broken test run caused by the agent's change scores 0 | Errors are left out of averages, so counting the agent's own breakage as an error raised its solved rate |

## The loop

The loop's flow is suggested: the agent adapts, reorders, combines, repeats or skips activities
to fit the request and the evidence. An iteration need not include trace intake, new tests or
code changes. Scope, budget, authorization and evidence requirements stay binding: comparable
evidence precedes improvement claims, delivered revisions are verified and independently
reviewed, and changes to measurement meaning go through controlled repair. Improvements to
observability and feedback tooling can support the user's objective within scope; they do not
authorize broader work or establish agent gains by themselves.

`prioritization.md` describes an optional bandit-style way to weigh loss against how little an
item has been measured. It is a suggestion; the agent may explore differently when it judges that
better. Recovery after interruption is instruction-led (reconcile the agreement, checkpoints,
actual source, run artifacts and candidate decisions) rather than a state engine.

Lessons about stalled experiments, mechanism engagement and instruction hygiene are informed by
Anthropic's [hillclimbing guide](https://github.com/anthropics/skills/blob/main/skills/claude-api/shared/evals/eval-hillclimb.md).
Our scope-based verification, optional held-out coverage and authorization boundaries take
precedence.

## Integrity

- **Frozen tests.** `freeze.py` records each test's digest before its first real trial;
  `summarize.py` reports changed or mixed identities as notices while retaining observed numeric differences. The agent judges comparability and limits its claims.
- **Fresh-context reviews** of the harness, the proposed scenarios (before the user approves
  them or anything is built), each test, and each delivered change, using development evidence or isolated protected assessment, against briefs
  in the skills' `references/review-*.md`.
- **Optional held-out tests**, scored without being read for diagnosis; repeated selection on
  them is disclosed, and final assessment stays separate.
- **The grader preview** shows the user each test's scoring on synthetic and recorded
  trajectories before freezing, without running the agent, including a shortcut: the cheapest
  strategy that skips required behavior or a claimed risk trigger, which must fail the affected
  check. Representative cases may be easy; cheap correct solutions remain valid.

## Known limits

- With few fixed parts, harness and test quality depend on the coding agent and model.
- Held-out tests guard against overfitting only when there are enough comparable tests to hold
  some out.
- Native containment must be demonstrated by the integration; the example launcher supplies none.
- The coding-task verifier shares the agent's container: it catches an agent that works around
  the tests, not one running as root that attacks the toolchain or races Harbor's upload of
  `tests/`.
- Each coding task carries its own copy of the verifier library inside its frozen digest, so
  upgrading the library is a measurement change for every task that takes it.
- Recovery has documented responsibilities but no automatic reconciliation; priority suggestions
  and observed deltas are not confidence gates.
