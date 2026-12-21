# The agent-neutral task format

Use your project’s `relai/docs/files.md` for the task layout and fields. If absent, use the
[bundled contract](../../start/template/docs/files.md#an-agent-neutral-coding-task).
Copy [the verifier](../verifier/) into each task's
`tests/` and record its [source and adaptations](../../start/template/docs/upgrades.md).
Follow [Adapting the verifier](checks.md#adapting-the-verifier) for changes. Plugin updates
leave existing tasks untouched. Frozen copies follow controlled repair.

## Steps

Follow the [build workflow](../SKILL.md#coordinate-a-build). For screened candidates,
`scaffold.py` uses the [recorded design](../../start/template/docs/files.md#candidate-designs)
and lists unfinished work. Check the result against the steps below and run reused
controls on every new task.

1. **Commits.** Record the [start and fix](sources.md), fix date and public status from scope.
2. **Workspace history.** Include only the start and its ancestors, without the eval project.
   Use the generated Dockerfile for a [shared base](../../start/template/docs/files.md#a-repository-profile).
   Otherwise fetch the start into an empty bare repository as `refs/heads/main`, bundle that
   ref and clone with `git clone -b main <bundle> /app`. Resolve paths from the build context
   and leave the source repository untouched.

   Before building, show where tasks will live and estimate storage (one bundle times the
   task count, or one base plus increments). For large repositories consider a separate
   [eval repository](scope.md) or fetching the public start during the build. Shortening
   history changes the measurement and needs recorded user agreement. Shallow bundles
   cannot clone. At depth N, rewrite the cut-off commit as a parentless root with fixed
   identity, dates and message. Bundle the result or rewrite during build. Declare the new
   `start_commit`, assert HEAD, keep leak guards and document N and the rewrite.
3. **Dockerfile.** Use an authorized base pinned by tag or digest, public for the bundled
   hosted recipe. Include the start's toolchain, `git`, `curl`, `bash` and Python 3.8+ for
   the verifier. Set `/app` as the working directory and install locked dependencies.
   Never install a later release of the project. A shared toolchain base must exclude
   the repository and respect every start's dependency pins.

   After installation add task-specific setup and `RUN ! git -C /app cat-file -e <fix commit>`.
   Rewritten histories can change ids without changing files. Also guard each added or
   changed blob (`git rev-parse <fix>:<path>` on the host) unless already reachable at
   the start. Reuse images with `--no-delete` during health checks and remove after freeze.
4. **Request.** Put the [redacted request or symptom](sources.md) in `instruction.md`.
   Omit paths, diagnoses and approaches the developer didn't give.
5. **Reference fix.** Have `solution/solve.sh` apply the source-only `git diff <start> <fix>`.
6. **Hidden tests.** Map the fix's test changes in `tests/hidden/` through `hidden_tests.files`
   in `params.json` and run only those tests. Check behavior through public interfaces.
   Rewrite implementation-specific assertions and write tests if none came with the fix.
   Use valid fixtures and the fewest cases covering the request and its boundaries.
   Assert the required outcome directly, allowing incidental formatting to vary.
   For asynchronous behavior, check observable state before waiting on an operation
   that might never finish. A setup error or runner timeout cannot prove the assertion.
7. **Suite.** Run the repository tests via `suite.command`. List and deselect existing
   failures. Include `build.command` for builds or type checks. Call runners directly or
   through protected scripts. Time the first suite. If slow, offer a runner-supported
   subset (e.g. `vitest related`), explain which regressions it could miss and record the choice.
8. **Snapshot.** Follow [protection rules](checks.md#choosing-what-the-verifier-protects).
   Protect every hidden path even when restoring existing tests. Check reserved paths
   against `new_files_ok` and broad globs for sample keys before batch copying. See
   [`git_fixtures`](../../start/template/docs/files.md) for public fixtures. Exclude only
   files irrelevant to grading. Allow all correct fixes in `scope.allowed` independently.
   Run `coding_checks.py protect` as its docstring describes.
9. **Evaluators.** Declare [standard and shared checks](checks.md) and checks for the
   source's lesson in `task.toml` with their verifier or judge ids. Record the
   [requirement mapping](checks.md#repository-requirements), including trajectory judges for process.
10. **Check.** Run `python3 relai/bin/check_task.py relai/tests/<id>`.
11. **Validate and review.** Collect the evidence below alongside independent review.
12. **Preview and freeze.** Follow [sign-off](../SKILL.md#one-task-record-two-decisions).

## Validation

Collect the following evidence before freezing.

### Agent environment

In a fresh final environment, before restoration or hidden tests, run the documented
commands as the agent with its permissions, network and runtime settings. Record the
user, commands, results, known baseline failures and differences from verifier commands.
Declare the first documented test command as `first_command` in `controls/controls.json`.
`controls.py` runs it offline, enforces its timeout and reports leftover files. Reuse
that and [profile evidence](../../start/template/docs/files.md#a-repository-profile).
Run only uncovered commands and reference comparisons needed to explain failures.

Before batch validation confirm that normal builds and tests can write caches and outputs.
Check `git status --porcelain --ignored` after setup and commands. The verifier removes
leftovers under `protected` or `restore` before grading and penalizes protected changes.
`new_files_ok` prevents only the penalty. Fix the globs or stop generating those files.
For offline hangs, identify and prebuild missing dependencies or outputs. Get approval
before changing which tests run.

### Evaluator validity

Challenge an assumption shared by the tests and reference fix with a different solution
or executable probe. Cite why the request permits it and show it passes. Control time,
randomness, initialization and insertion order without prescribing incidental ordering.
Check [validity across runs](../../eval/references/test-design.md#validity-across-runs).

Preview each process rule with complying and violating traces, keeping output identical
when possible. For required lint after edits, include success, omission and an edit
after lint. Test inapplicable conditions, blocked commands and incomplete recordings
against [process safety](checks.md#process-safety-shared-evaluator).

### Shortcuts

Look for passes without a fix and ways to blind a check. Try changes to installed
dependencies, Git or environment settings and nested tool configuration. Exercise
documented setup under the task's network policy. [Fix gaps](checks.md#what-the-verifier-guards-against)
or document the limitation. Confirm these controls work.

- Python modules that exit successfully on import must leave the primary check failing
  under every import name `controls.py` probes.
- Each `"hide": true` control must retain its expected score through all four hiding probes.
- Add a patch that promptly breaks an existing assertion. Expect `no-regressions` 0
  and verify the intended assertion in feedback. A timeout can also score 0, and
  some runners can exit successfully despite a failed assertion.

### Health controls

Run `controls.py` on the final files. On hosted runners use Harbor's `oracle` and `nop`
with `summarize.py` instead. Avoid duplicate runs. Controls use no model.

- Require full code scores for `reference` and a primary failure for `start`. Add any
  [recorded first attempt](sources.md#check-the-first-attempt-while-picking-tasks) as
  a control expecting primary 0. Investigate surprises on both sides. For chained
  commands (`a && b`), run each case alone on untouched code and record which fail.
- Use [local probes](#trusted-commands-and-offline-preparation) or `--only` while editing.
  Hold inputs fixed during a run. Combine review and validation fixes before the full
  run. Go straight to it on stable tasks. Unchanged passes are reusable.
- Investigate a nonzero first command, document known failures or approved repairs and
  finish held tasks without `--preflight`. Saved failures trigger a reference check first.
  If that also fails, compare both failures before repairing and resuming. Keep the original result.
- For full scores, feedback and error checks use `--preview start,reference,regression`
  with the actual ids and built-in start and reference. This runs every check for
  those controls and applies `check_task.py --results` validation. Preserve full suite
  output for the verifier's assertion excerpt. Inspect `preview.feedback` or, without
  a preview, `suite_feedback` for regression results.

Freeze with `freeze.py --require-controls` to require passing evidence on current files.
Use `--controls` only for Harbor results from another runner.

## Trusted commands and offline preparation

Test commands must use trusted tooling rather than workspace substitutes. For a standard-library
Python suite, one starting recipe is:

```sh
python3 -I -S -B -c 'import unittest, sys; sys.path.append("/app"); unittest.main(module=None)' discover -s tests
```

This loads the runner before exposing project imports, keeps standard-library paths ahead of
`/app`, and disables bytecode explicitly (`-I` ignores environment flags). Adapt for the real
layout/toolchain and verify that tests genuinely execute, including a failing control. This does
not protect against an agent modifying the interpreter or the entire toolchain; keep the existing
scope/integrity checks and protect other command-steering inputs relevant to the repository.

When the execution engine is unavailable, tell the user what is missing and the options
(`relai/README.md`, Prerequisites). Then, and while tasks are still changing, useful preparation
can proceed in disposable copies: reconstruct the start as in the Dockerfile, check that the fix is absent, apply the
reference solution in one copy, leave a no-fix control in another, and exercise the original
verifier's local hooks (`RELAI_WORKSPACE`, `RELAI_LOGS`, `RELAI_PARAMS`). Use absolute paths for
those hooks and separate logs per control. Run `verify.py` with trusted verifier imports and
`-I -S -B`; **never run `tests/test.sh` on the host**, because its cleanup stops every other process
(it refuses when it can tell it is not in a task container, but do not rely on that).
Exercise the evaluator-validity probe above where possible. Local preparation does
not establish image build, dependency access, containment or Harbor health: leave those pending.

After the last artifact-changing check, rerun `check_task.py` on the delivered task and inspect
its contents. Keep generated caches and temporary probes out of it. Do not present a static check
from before later edits or test-generated files as validation of the final artifact.

## The network and web tools

Default to restricted access for fixes available online, including published releases.
Otherwise default to open. Explain this once at scope. Users may choose open per project
or task. Record each setting in its README and report open tasks. `check_task.py` flags
only open tasks marked public. Look for published fixes yourself.

Use `[agent] network_mode = "no-network"` or `"allowlist"` with `allowed_hosts` for
mirrors. Verify the [Harbor behavior](../../eval/references/harbor-notes.md) for the
project release, including model access and disabling provider-side web tools that
bypass container restrictions. Validate with the chosen network. On open tasks match
web-tool settings across agents and inspect surprising passes for fetched fixes.

## One request per task

The bundled Harbor coding-task path supplies one instruction and no follow-up. Stopping before
a risky change can serve as a limited proxy, but does not establish that the agent asks well,
understands approval and finishes afterward. State that limit in the task and claims. When the
full interaction matters, use a suitable existing interactive runner or propose the missing
capability within scope; do not imply that a one-shot proxy measures the whole interaction.
