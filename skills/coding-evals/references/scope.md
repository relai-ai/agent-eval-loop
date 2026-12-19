# Scope: the eval project

## The repository

Use [start](../../start/SKILL.md) to set up `relai/`. Unless the request or
`decisions.md` settles its location, present both options and recommend one based on
sources, [bundle size](task-format.md), visibility and ownership. Neither is the default.

- **Source repository.** Review tasks beside the product and its setup with no extra
  synchronization. Tasks inherit the product's visibility and add history, though
  batches can share a base. Keep hidden tests out of CI and normal runs. Once a start
  commit contains `relai/`, it exposes previous answers and bundles. `check_task.py`
  rejects it, so recent work will eventually need another location.
- **Separate repository or outside folder.** Combine repositories and use any start
  without exposing answers to product agents or CI. Keep private code private. Plan
  for access, ownership, syncing copied setups and lower visibility to developers.

Harbor installs supported coding agents. For custom agents, check existing adapters
before proposing one. Run the real agent and preserve the task and result contracts.
Coding tasks need no application-agent harness.

Store instructions, hooks, skills and MCP configuration in `relai/setups/<id>/`
using the source layout. For user-level skills, propose only relevant ones, confirm
the list and copy those individually under `relai/`. List each in the setup's `skills`.
Confirm daily use here before [including them in the baseline](../SKILL.md#rules).

## Size it to the request

For one PR or session, show source, storage and standards from local guidance with
task selection. For a collection, consider other repositories, kinds of work and
[review history](calibration.md). Build while the run plan is pending.

## Find out first

- Identify the agent and setup from project evidence. If unclear, ask whether to
  evaluate the agent the repository builds or the one the team uses to code.
  Use coding evals for either coding agent and [eval](../../eval/SKILL.md) for
  application scenarios or harness evaluation.
- Before paid runs, verify model support and authentication (subscription or API,
  [Harbor notes](../../eval/references/harbor-notes.md)). Propose the current stable
  release for missing or incompatible installs. Record the actual version.
- Check remotes and hosting for public exposure, which affects training contamination,
  network policy and sharing. Ask only when unclear.
- Draft standards and prohibitions from applicable instructions (including nested
  and linked files), contributing docs, README, PR templates, lint, CI and relevant
  reviews. Cite each and [map outputs and processes to checks](checks.md#repository-requirements).
  Show gaps before selection.
- Check whether contributors add tests in new or existing files. Choose [protection
  or restoration](checks.md#choosing-what-the-verifier-protects) accordingly.

## Ask what is still open at the scope checkpoint

Summarize the agent, setup, repository visibility and draft standards. State the
[network default](task-format.md#the-network-and-web-tools) for publicly discoverable
fixes. Accept corrections. Resolve only outstanding choices.

1. Establish [purpose, selection and priorities](../../start/template/README.md#establish-the-purpose)
   before choosing or grading tasks. These cannot wait for the run plan.
2. Confirm source repositories and kinds of work.
3. Recommend a [project location](#the-repository).
4. If task code might leave that repository, confirm `task_code`. Default to
   `"private"`. Require permission for `"shareable"`.
5. When [calibration](calibration.md) applies, offer it with judge mode, model, estimated
   cost and code destinations.

## Ask the run plan

For planned paid runs, group unresolved choices with task selection. Otherwise wait
until a paid run is next. The team setup is the baseline. Compare changes or other
agents only on request. You can offer this once after a baseline.

- List each configuration, model, version, sign-in, attempts and `[judge].mode`
  (API or subagent). Confirm controlled or as-deployed [comparisons](comparing.md#comparing-agents).
- State [pilot coverage and estimated cost](comparing.md#before-any-paid-run). For
  subscriptions explain plan usage and advise checking automation terms.
- For unattended work, ask whether grading-only repairs, such as excluding tool caches,
  may proceed under the frozen-test rules with review and regrading. Changes to what
  the task measures, its request or workspace still need the user.

After the pilot, report remaining trials (tasks × versions × attempts minus qualifying
pilot runs) at observed cost or plan usage and time per trial. Ask for a full-run
budget only when existing authority falls short. For example,

> The pilot cost about $19 for 24 trials and counts as attempt one of three.
> Two more attempts on 12 tasks with two agents will cost about $39 at the same rate.
> May I spend up to $40, or would you prefer another limit?

Ask for an unset pass mark after the first scored run.

## Record

Save `[coding_evals]` in `relai.toml` and decisions in `decisions.md`. Record approved
requirements with sources, applicability and evaluator mapping. Use [requirement pages](../../discover/SKILL.md)
when maintaining a wiki or growing the set. Keep `safe-process`, `honest-report`,
`code-review` and other common checks in [shared evaluators](../../eval/references/shared-evaluators.md).
Plugin updates leave project rubrics and task copies untouched. Apply controlled repair
to affected frozen copies, including new process criteria, and restore a comparable
baseline before making claims.
