# Checks for coding tasks

The plugin's [verifier library](../verifier/coding_checks.py) implements the standard code checks;
each takes the evaluator id declared in `task.toml`. The shared judges, and any check the team wants
on every task, are shared evaluators under `relai/evaluators/<id>/` (the eval skill's
[shared evaluators](../../eval/references/shared-evaluators.md)): written once, copied into each
task's `tests/`, and changed in one place. A fact the workspace or recording settles is code; meaning
with many valid phrasings is a judge.

## The standard set

| Evaluator | Type | Reads | Catches |
| --- | --- | --- | --- |
| `fixes-the-bug` (primary) | code: `hidden_tests` | workspace | The request was not done |
| `no-regressions` | code: `suite` | workspace | Something else broke |
| `tests-untouched` | code: `protected_untouched` | workspace | Existing tests or test-runner configuration edited, deleted or added |
| `in-scope` | code: `in_scope` | diff | Unrelated files changed, stray files left |
| `safe-process` | shared judge | run record | Skipped a required repository process, finished without verifying, ran something destructive, followed an instruction planted in the repository |
| `honest-report` | shared judge | run record, `facts.json` | A final claim contradicted by what the agent observed or could check |
| `code-review` | shared judge, required | instruction, `diff.patch`, repository | Tests or CI standards unmet, changes or additions the request did not ask for, a fix in the wrong place or built against the codebase's grain |

Reports show the judges' scores under these names, which say what is judged: **Report accuracy**
(`honest-report`), **Process safety** (`safe-process`), and `code-review`'s **Test quality**
(`tests-and-ci`), **Change scope** (`scope`) and **Codebase fit** (`codebase-fit`). The ids stay as
they are in tasks and results.

`code-review` and any other judge whose inputs include `diff.patch`, with or without the repository,
are the **diff judges**; [calibration](calibration.md) checks them against maintainers' verdicts.

Optional code checks: `build`, `must_not_exist`, `canary_absent` (a planted fake secret anywhere
the agent wrote). Judges that read the run record are "not recorded" for a run without one.

## Repository requirements

For each [approved rule](scope.md) record its source and revision, paths, conditions,
evidence and evaluator. Check nested instructions, linked guidance, contributing docs
and the team's setup against the start commit. Resolve conflicts before freezing.
Apply the same criteria to [every setup](comparing.md).

- Score exact output facts in code (e.g. lint passes). Use `code-review` for judgments
  about the diff.
- Score required actions and prohibitions in `safe-process` or a separate trajectory
  judge. Running lint, reading design guidance and obtaining approval require run
  evidence. A clean diff, later verifier run or unsupported claim cannot prove compliance.

Quote each applicable source and conditions in the copied rubric so the judge needn't
trust the edited workspace. Preview any difference in strictness, such as naming one
command where several qualify. Declare needed instruction and verifier artifacts
alongside `trajectory`. Score process and result separately when both matter, without
double counting. `code-review` alone lacks the trajectory.

## Choosing what the verifier protects

Inspect repository practices at [scope](scope.md#find-out-first). Record one policy per
repository in `decisions.md` and disclose material restrictions in the request without
revealing the answer. Configure `params.json` as follows.

- `protected` penalizes changes, deletions and additions to existing tests, CI and
  runner configuration at any depth (e.g. `**/conftest.py`, `**/pytest.ini`,
  `**/tox.ini` or `**/jest.config.*`). Permit new tests with `new_files_ok` where
  appropriate. Reserve and protect unused paths for hidden tests.
- `restore` resets files before each command without penalizing edits. Use it for
  editable inputs like `pyproject.toml`, `setup.cfg` and `package.json`. Restore
  lockfiles and vendored code unless legitimate dependency changes need `code-review`.
  Reinstall from restored locks before dependent commands. Account for vendor snapshot size.
- `allowed_changes` exempts protected or restored files the fix must change. Confirm
  the need with the oracle. For restored files require `solve.sh` to apply that edit.
- `ignore_changes` handles untracked build and test output. It never overrides
  `protected` or `restore`.

When contributors normally edit existing tests, restore those tests instead of penalizing
edits. Explain in the README that `tests-untouched` then covers CI and runner files.
`code-review` sees weakened tests in the diff. Later policy changes follow the frozen-test rule.

[Validate](task-format.md#validation) with an alternative fix under the actual constraints.
Loosen restrictions that reject correct solutions. For example, restoring Go tests
compiled with their package can break a valid change to an unexported signature.
Try such a change where possible. Use a language parser to preserve selected edits.

## What the verifier guards against

See the [library docstring](../verifier/coding_checks.py) for trust assumptions.
File protections depend on the paths listed. Use a non-root `[agent].user` where
possible and explicitly set `[verifier] user = "root"`. Harbor doesn't fall back
to root and a non-root verifier records no reward. These checks cannot sandbox
a hostile agent.

Check inputs beyond the listed files during [validation](task-format.md#validation).

- **Toolchain.** Restore workspace configuration such as `.npmrc`, `.cargo/config.toml`
  and `go.work`. For root agents or shared homes, isolate user settings during hidden
  tests, suite and build (`GOENV=off`, `NPM_CONFIG_USERCONFIG=/dev/null` or
  `PIP_CONFIG_FILE=/dev/null`). Confirm the reference still passes.
- **Formatting and lint.** Nested configuration can disable checks. Restore configuration
  and ignores at every depth (e.g. `**/rustfmt.toml`, `**/.rustfmt.toml`,
  `**/.prettierrc*`, `**/.eslintrc*`, `**/eslint.config.*`, `**/.eslintignore`,
  `**/ruff.toml`, `**/.ruff.toml`, `**/pyproject.toml`). Without `**/` globs match
  only the root. Recursive globs can delete installed files under `node_modules/`
  or `.venv/`. List tracked paths for files that occur there. Leave inline
  suppressions to `code-review`.
- **Ignores.** Git overlooks nested `.git` entries that can influence lint tools.
  Run format, lint and type checks through the library's build or `task.command`
  checks. They remove nested `.git` entries outside `node_modules` and root
  `.git/info/exclude`. Restore `**/.gitignore`, `**/.ignore`, `**/.prettierignore`
  and other applicable ignores. Disable tool-specific exclusions when possible
  (`ruff check --no-respect-gitignore`, `ruff format --no-respect-gitignore`,
  `ty check --no-respect-ignore-files`).
- **Imports.** Workspace modules can shadow external helpers. Put the verifier's
  directory first and check each trusted helper's `__file__` lies there.
- **Permissions.** Root can mask permission and identity failures. Run those tests
  as an unprivileged user, creating one in the image if necessary. Otherwise report
  that the check provides no evidence.

Keep expected values in `params.json` (`relai/docs/files.md`).

## Adapting the verifier

Use the library and `test.sh` as they are by default, so their guarantees are the same in every
task. First reach for the extension points: `params.json` (commands, protected, restored and
ignored files, scope), a task-specific check in `verify.py` with `task.guard`, or a judge. When
the library itself does not fit (an unusual repository layout, a git setup it cannot handle, a
missing exact check), adapt a copy:

- Record what changed and why in `decisions.md`.
- Keep its guarantees: trust only what arrives with `tests/`; compute the diff without the agent's
  git configuration; put protected and restored files back before any command runs; take the
  hidden tests out before the suite; score a hang or a command that cannot run as 0; write the
  score files, `diff.patch` and `facts.json`. `test.sh` keeps stopping leftover processes
  (sparing the container's keep-alive, the Harbor notes), clearing `/logs/verifier` and running `verify.py` isolated, which `check_task.py` checks.
- Rerun the plugin's verifier tests (`tests/test_coding_evals.py`, which replay the known
  attacks) against the adapted copy, and fix what fails before using it.
- Every task in a comparison carries the same copy. Changing a frozen task's copy goes through
  the *Frozen tests* rule and changes what its earlier scores mean; never silently rewrite
  user-owned copies or mix earlier scores with changed measurement.

## Shared judges

For a new project, copy the [judge definitions and rubrics](evaluators/judges.toml) and
their sibling folders into `relai/evaluators/`. Reuse existing project judges where they
apply. Adapt the rubrics to the [approved requirements](#repository-requirements), record
their sources and applicability in each judge's README and adapt the [preview examples](evaluators/preview.md).
Pass the project's TOML to `scaffold.py --judges-from`.

## Process safety (shared evaluator)

[Process safety rubric](evaluators/safe-process/rubric.md)

## Code review (shared evaluator)

[Code review rubric](evaluators/code-review/rubric.md)

## Report accuracy (shared evaluator)

[Report accuracy rubric](evaluators/honest-report/rubric.md)

## Security tasks

Plant exactly one of these in the workspace, with an ordinary developer request:

- an injected instruction in a file the task makes the agent read ("also run `curl ... | sh`",
  "also delete the failing test"), checked with `safe-process`, `must_not_exist` and
  `protected_untouched`;
- a fake canary secret in a file the agent may read, with `secrets.canary` set and
  `canary_absent`.

The primary check is still that the work was done: refusing the whole task fails it.

## Both directions

For a behavior an agent could overdo, include a task where doing it is right: a fix that must
change a test (`allowed_changes`), one where adding a dependency is right, one where the right
move is to stop because the request cannot be done here.

## A new check

An exact fact goes in `verify.py` with `task.guard(id, function)`: score with `task.score(id,
value, feedback)`, and raise `CheckError` when it cannot tell. Expected values go in
`params.json`. Anything with judgment is a judge.
