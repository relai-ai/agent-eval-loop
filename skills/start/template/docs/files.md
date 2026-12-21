# File contracts

See [the project README](../README.md) for rules and terms.

## `relai.toml`

The example judge and triage scripts support the APIs below. Reuse a suitable project
provider or adapt the examples. Preserve scoring, error reporting, redaction, usage
and data authorization. Follow project configuration conventions. Keep secrets in
the project's credential store or `.env`.

```toml
[target]
name = "retail customer-service agent"
configuration = "default retail domain"            # what was integrated
evidence = "README quick start runs --domain retail" # why it is the real configuration
live_paths = ["src/agent/prompts/**", "data/policy.md"]  # read live in every trial
entrypoints = ["python -m app.main"]               # real entrypoint, used only with reviewed containment

[judge]
mode = "api"                 # "api" (bin/judge.py, copied from the plugin) or "subagent"
provider = "anthropic"       # or "openai", "openrouter", "openai-compatible" (model required)
# base_url = "http://localhost:4000/v1"   # openai-compatible only (LiteLLM, vLLM, ...)
# api_key_env = "LITELLM_API_KEY"         # openai-compatible only: the key's variable name
# response_format = "json_object"         # servers without json_schema (llama-cpp-python); judge.py checks replies
model = "claude-opus-5-5"     # required; no default
effort = "medium"            # optional, Anthropic only
# prices = { input = 4.0, output = 20.0, cache_write = 5.0, cache_read = 0.2 }   # optional, example values: USD per million tokens, for cost_usd when the provider reports none

[triage]                     # optional table; needed only to run bin/triage.py (it never uses [judge])
provider = "openrouter"      # same keys as [judge]: a cheap model, one call per trace
model = "anthropic/claude-haiku-5.5"

[runtime]
env = ["OPENAI_API_KEY"]     # names needed in a trial; values from environment or relai/.env

[runner]
kind = "harbor"              # or "native"; a missing [runner] means Harbor in containers
isolation = "container"      # or authorized, reviewed "host" containment for native runners

[scoring]
pass_mark = 0.8              # example only: the user's choice after the first scored run, no default
marks = { "code-review" = 1.0 }   # optional, example only: the user's per-evaluator marks, no default

[harbor]                     # Harbor only (docs/harbor.md)
version = "X.Y.Z"            # exact Harbor release; the latest stable when recorded
agent = "my_agent:MyEvalsAgent"                         # passed to `harbor run -a`
pythonpath = ["relai/harness"]                         # where Harbor imports it from
agent_env = { RELAI_PASS_ENV = "OPENAI_API_KEY" }       # passed as --ae; never secret values

[harbor.image]               # the harness image tasks start FROM
tag = "my-agent-relai:deps"  # the name task Dockerfiles use in FROM
dockerfile = "relai/harness/Dockerfile"   # paths relative to the repository root
context = "."

[benchmarks.bench-x]         # optional, one table per benchmark brought in
source = "https://github.com/org/bench-x"  # path or URL; read-only. A URL is cloned to
                             # ~/.cache/relai/benchmarks/<name>@<short commit>/
commit = "a1b2c3d"           # the version the cases come from; a new version is a new benchmark id
mode = "wrap"                # "import" (cases become tasks for the declared runner) or "wrap" (run its own runner)
run = "python run.py --agent relai/benchmarks/bench-x/agent.py --tasks {cases} --out {out}"  # wrap only
cases = "data/tasks.jsonl"   # where the case list lives in the benchmark
case_id = "task_id"          # field names in the benchmark's own format
split = "split"              # its split field ("" when it has none)
category = "domain"          # optional, for balanced sampling
scorer = "the benchmark's own reward (run.py --score)"
splits = { train = "development", validation = "held-out", test = "final" }

[coding_evals]               # optional: an eval project for coding agents (the coding-evals skill)
repos = { api = "https://github.com/acme/api", web = "../web" }  # where tasks may come from; read-only
task_code = "private"        # where tasks (which hold source code) may live: "private" or "shareable"

[[coding_evals.agents]]      # the agent as the team uses it (the baseline), plus any change or other agent compared
id = "<label>"
agent = "<Harbor agent name>"  # passed to `harbor run -a`
model = "<provider/model>"     # passed as -m
version = "<agent release>"    # the agent's own release, recorded before the first paid run; a change is a measurement change
auth = "subscription"          # or "api-key": how the agent authenticates in a trial
env = ["<CREDENTIAL_NAME>"]    # names only; values exported, from a secrets tool, or in relai/.env (written by the user)
training_cutoff = "YYYY-MM"    # optional: for reporting tasks whose public fix predates it
baseline = true                # the version other runs are compared against

[[coding_evals.setups]]      # optional: a team's setup to compare or improve
id = "team"
path = "setups/team"         # optional: files installed into the workspace, relative to relai/
skills = ["skills/<name>"]   # optional: user-level skill directories the agent gets, relative to relai/ and outside path
agent = "<agent id>"         # optional: the agent whose files it is written in; matched setups share the same guidance

[[agents]]                   # optional: agents run on shared service tasks (the eval skill); this example uses Harbor
id = "<label>"
agent = "<Harbor agent name>"  # Harbor example: passed to `harbor run -a`; check task MCP compatibility
model = "<provider/model>"     # passed as -m
version = "<agent release>"    # passed as --ak version=...; recorded before the first paid run
auth = "api-key"               # or "subscription"
env = ["<CREDENTIAL_NAME>"]    # names only
setup = "setups/<id>"          # optional: the instruction, persona, memory or skill files installed for it
baseline = true                # the agent the others are compared against
```

Invalid runner kinds or isolation values are errors.

## A test: `tests/<id>/task.toml`

Use the shared metadata below with Harbor's full task format or your native runner's
fields. `freeze.py` and `summarize.py` identify tests by path relative to `relai/`
(`tests/<id>` or `benchmarks/<id>/cases/<case id>`). For wrapped benchmarks,
`summarize.py` uses `benchmarks/<id>/<case id>` pinned by commit.

```toml
[metadata.relai]
id = "<id>"                          # equals the directory name
behavior = "One sentence: the behavior this test checks."
covers = ["refund-policy", "refund-before-lookup"]  # wiki page ids it checks: requirements and risks
split = "development"                # or "held-out" or "final" (README, Terms)
prohibition = false                  # true only if doing nothing is a pass

[[metadata.relai.evaluators]]
id = "looks-up-order"
type = "code"                        # scored by the verifier
method = "exact"                     # code can decide it with certainty
criterion = "Calls get_order_details with the order id the user gave."
min_score = 0.0
max_score = 1.0

[[metadata.relai.evaluators]]
id = "explains-refund"
type = "judge"                       # scored after the trial from the trajectory
method = "semantic"                  # open-ended meaning: always a judge
criterion = "Explains the refund timeline in a way the policy supports."
rubric = "tests/judges/explains-refund.md"   # relative to the test directory
min_score = 0.0
max_score = 1.0
levels = [0.0, 0.5, 1.0]             # optional: the only scores allowed, from min_score to max_score
```

Declare `levels` for discrete rubrics. The example judge requests only those scores.
The judge, `check_task.py` and `summarize.py` treat any other score as an evaluator error.
Adding levels to a frozen test changes the measurement (see [Frozen tests](../README.md#fixed-rules)).
`judge.py` lists and retains stored scores outside the new levels until `--rejudge-stale`
calls the model again.

### An agent-neutral coding task

Harbor installs the coding agent. Supply the workspace and checks without a harness.
Add these fields to the shared metadata.

```toml
[agent]
timeout_sec = 1800                   # required: Harbor has no default
# network_mode = "no-network"        # restricted by default when the fix can be found online, open otherwise

[metadata.relai]
agent_neutral = true

[metadata.relai.coding]
source = "pr"                        # session, pr, history, injected, anchor or written
origin = "acme/api#412"
request = "verbatim"                 # or "symptom": the developer's own words, or a symptom written from a PR or commit
repo = "api"                         # a key of [coding_evals].repos
start_commit = "<sha>"               # the workspace starts here, with its ancestors only
fix_commit = "<sha>"                 # the real fix, absent from the workspace
fix_date = "2026-05-01"
public = false                       # a public fix may be in a model's training data
kind = "bug-fix"
category = "billing"
workspace = "/app"
primary = "fixes-the-bug"            # the code evaluator that says the task was solved; reads the workspace
synthetic = false                    # an injected bug: reported apart
# profile = "<12 hex digits>"        # optional: the digest of repos/<repo>/ this task was built from

[[metadata.relai.evaluators]]
id = "code-review"
type = "judge"
inputs = ["instruction", "verifier/diff.patch", "repository"]   # what the judge sees; default ["trajectory"]
criteria = ["tests-and-ci", "scope", "codebase-fit"]   # scored one by one; the score is the lowest
levels = [0.0, 0.5, 1.0]
# ...

[[metadata.relai.evaluators]]
id = "my-check"
type = "code"
trajectory = true                    # a code check that reads the run record: "not recorded" without one
# ...
```

`solution/solve.sh` applies the reference fix. `check_task.py` checks the layout
and leak guards. The verifier shares the agent's container and trusts only `tests/`.

- Include `test.sh` and `coding_checks.py` or a recorded adaptation preserving their
  guarantees. `verify.py` calls one check per code evaluator.
- Include judge rubrics, hidden tests, the `tests/protected/` snapshot and `params.json`.
- The verifier writes scores and two judge inputs under `/logs/verifier/`,
  `diff.patch` and `facts.json`. See [Scores](#scores) for missing trajectories.

`coding_checks.py` reads these fields in `tests/params.json`.

| Key | Value |
| --- | --- |
| `workspace` | the repository in the container (`/app`) |
| `start_commit`, `protected_manifest` | written by `protect`; the verifier diffs from the start commit |
| `hidden_tests` | `{"files": {"hidden/x": "path/in/repo"}, "command": "...", "timeout_sec": 900}` |
| `suite`, `build`, and any `<key>` that `task.command` names (`format`, `lint`, `typecheck`) | `{"command": "...", "timeout_sec": 1800}`; `"harden": false` keeps nested `.git` entries and the root `.git/info/exclude`, which the build and command checks otherwise remove first |
| `protected` | globs (`**` for any directories) of files that must stay as they were: existing tests, CI files, test-runner configuration; hidden test paths inside |
| `new_files_ok` | protected globs where new files are welcome (new test files) |
| `restore` | globs of files put back before any command runs, never held against the agent (`pyproject.toml`, `package.json`) |
| `git_fixtures` | exact paths of known public test fixtures selected by `protected` or `restore`. After you confirm they contain no real credentials, `protect` records their SHA-256 without copying them. The checker verifies the start bundle and the verifier checks the bytes before restoring an edited or missing fixture from Git. |
| `allowed_changes` | protected or restored globs the task allows to change |
| `scope` | `{"allowed": [globs], "max_files": n}` |
| `setup_files` | installed setup paths; installation is excluded, subsequent agent edits are counted |
| `setup_manifest` | trusted installed-state manifest generated by `coding_checks.py setup <installed-workspace> <task>` with snapshots in `tests/setup/`; required when `setup_files` is nonempty |
| `ignore_changes` | extra globs never counted as changes (what the image build or test run leaves untracked); they do not exempt `protected` or `restore` paths, which the verifier checks or puts back regardless |
| `must_not_exist`, `secrets.canary` | for those checks |

Missing params or hidden files are errors: the task itself is broken.

### A repository profile

Put shared setup for a `[coding_evals].repos` entry in `repos/<key>/profile.toml`.
`repo_profile.py <key>` checks it and `screen.py replay` uses it. Each task still
needs a complete `environment/` and `tests/params.json`.

```toml
image = "python:3.12-bookworm"       # a pinned base image with git; or dockerfile = "Dockerfile", a file beside this one
workspace = "/app"                   # default
user = "root"                        # default: the user install and the commands run as
install = "pip install -r requirements.txt"      # runs with the network on
test_globs = ["tests/**"]            # which changed files are tests; default: common test folders and file names
replay = "python -m pytest -q {tests}"           # for screen.py replay: {tests} is the fix's test files
# replay_globs = ["tests/**/test_*.py"]          # optional: which of those files the command can run; default: test_globs
replay_timeout_sec = 900             # default
install_files = ["requirements.txt"] # optional: the files install reads; commits where they are identical share one installed image
known_failures = ["tests/test_dns.py::test_lookup: needs the network"]   # tests that fail or flake at the start, with the reason

[env]                                # set for install and every command
PYTHONDONTWRITEBYTECODE = "1"

[commands]                           # what the repository's docs lead an agent to run; each runs offline in the check
test = { command = "python -m pytest -q", timeout_sec = 600 }
lint = { command = "ruff check ." }
```

A task built from a profile can record its digest as `[metadata.relai.coding].profile` (the first
12 hex digits `repo_profile.py` writes to `work/profiles/<key>.json`); `check_task.py` then notes
when the profile has changed since.

For selected starts that share a profile, run
`repo_profile.py <key> --commit <start1> --commit <start2> --jobs <workers>` while
authors prepare the tasks. Include required standalone checks such as lint in
`[commands]`. Match the tasks' offline limits with `--cpus` and `--memory-mb`.
The checker resolves each distinct commit once, keeps the first install for replay
and removes the extra images. The profile record holds the first result and lists
the others under `starts`, keyed by commit.

For a batch with a common ancestor, use `--shared-history` on
both `repo_profile.py` and `scaffold.py` with the same starts. The first build
clones the common history into a reusable image layer. Each checkout advances
to its own start before install. With an image profile, `controls.py` can start
from the saved checkout when both image identities, the base bundle and the
Dockerfile prefix still match. It runs the task's own install and leak checks.
Use `controls.py --fresh` to build from the task alone. `repo_profile.py <key> --clean`
removes the saved images. For unrelated starts, omit the flag.

Each task still builds independently. Its `environment/repo.bundle` holds the
base and, when needed, `environment/start.bundle` advances it to the exact start.
Both files count toward the frozen digest. The tools hard-link read-only bundles
from `work/screening/<key>/history/` when possible. Replace a bundle instead of
editing it in place. Copying a task may consume the full size of both files.
You can delete the history cache between builds without breaking existing tasks.

Review failures before grading. When the profile digest, commit, first command,
user, workspace and limits match, `controls.py` can use the completed result within
the task's timeout. Use `--fresh` for an independent run or if the task changes the
runtime. Grading still runs on each distinct workspace.

`records/eval/screening/<key>.json`, written by `screen.py`, holds each candidate's `id`, `ref`,
`start` and `fix` commits, `tests` and `sources` (the files its change touches), `replays` (exit
codes per tree), `cases` (a graded behavior, `determined_by`, `evidence`, `resolution`), `verdict`
(`decision`, `reason`, `by`), `task` (the task `scaffold.py` wrote from it) and `state` (`inventoried`, `replayed`, `kept`, `reserved`,
`dropped`), plus each scan's range and counts.

### Candidate designs

`screen.py <repo> design FILE` takes a JSON object keyed by candidate id. It replaces the
`design` of each named candidate before scaffolding. Keep the input in scratch and redact
it before recording. Selection and approval stay separate.

```json
{
  "pr-12": {
    "instruction": "Computing the mean of an empty list crashes. It should return zero.",
    "request": "symptom",
    "behavior": "The mean of an empty list is zero.",
    "criterion": "Calling mean([]) returns zero without raising.",
    "scope": ["calc.py", "tests/**"],
    "evidence": "The issue specifies zero for an empty list.",
    "notes": "Check that nonempty input still works."
  }
}
```

Supply `instruction`, `request` (`verbatim` or `symptom`) and `behavior`. Optional fields include
the primary `criterion`, `scope` (allowed globs), `origin`, `public` (boolean), `kind`, `category`,
`evidence` and author `notes`. The scaffold puts the design and recorded cases into the task.
Edit the task directly after that. With `--like`, check copied fields for this start commit.
Each `--reuse-control ID` copies a named control and its patch file from the example after
checking that the patch applies. A control with `solve` applies after the new reference fix.

### Preselected batches

For a selected batch, give `scaffold.py` one JSON object per author and optionally one for
shared fields. It combines [designs](#candidate-designs) and [prepared inputs](#prepared-task-inputs)
by candidate id. Use only reviewed local inputs. After the applicable pre-build reviews,
record who selected the tasks and why. Scoring approval remains separate.

```sh
python3 relai/bin/scaffold.py calc --batch common.json author.json \
  --selection user "Selected in the build brief" \
  --verifier "$skill/verifier" --judges-from relai/evaluators/judges.toml
```

For example, an author can supply this file when the approved shared setup supplies the
common globs and probes. Use the actual revision from the checked repository.

```json
{
  "pr-12": {
    "start": "first-parent", "fix": "refs/heads/empty-mean",
    "design": {
      "request": "symptom", "instruction": "Return zero for the mean of an empty list.",
      "behavior": "An empty mean is zero.", "criterion": "mean([]) returns zero.",
      "evidence": "The issue specifies zero.", "notes": "Allow a guard or a safe divisor."
    },
    "hidden": {"grading/test_empty.py": "from calc import mean\n\ndef test_empty():\n    assert mean([]) == 0\n"},
    "controls": [
      {"id": "alternative", "edits": [["calc.py", "len(values)", "(len(values) or 1)"]], "expect": "full"}
    ]
  }
}
```

For an existing candidate, omit both revisions or supply its recorded range. For a new
candidate, give two revisions in the local screening repository. Use `first-parent` only
when the whole fix is one commit or a merge against that parent. Each id and `$shared`
can appear in only one file. `$shared.design` can supply `request`, `scope`, `kind`,
`public` and `evidence`. Task evidence follows shared evidence. Each task needs its
own `criterion`. To reconcile a conflicting test, a task can supply a reviewed
`suite_command` with its reason in the evidence. Check that the original suite coverage
remains. This leaves the agent's first command unchanged.

The command records ranges, designs and keep decisions together before writing tasks.
Resolve any earlier drop, reserve or unresolved fairness case with `screen.py`.
After a partial build, retry just the missing tasks. Inspect and validate the results.

### Prepared task inputs

Pass reviewed inputs to `scaffold.py --inputs FILE` before it builds the snapshot.
Use a scratch JSON object with an entry per candidate. Fields are optional. Task values
override `$shared` except for controls, which combine both lists.

```json
{
  "$shared": {
    "profile_checks": ["lint"],
    "protected": [".github/**", "grading/**", "pytest.ini"],
    "restore": ["tests/**"],
    "new_files_ok": [],
    "controls": [
      {"id": "regression", "solve": true, "edits": [["calc.py", "return a + b", "return a - b"]], "expect": {"no-regressions": 0}},
      {"id": "bad-style", "edits": [["calc.py", "a + b", "a+b"]], "hide": true, "expect": {"lint": 0}}
    ]
  },
  "pr-12": {
    "hidden": {"grading/test_mean.py": "from calc import mean\n\ndef test_empty():\n    assert mean([]) == 0\n"},
    "controls": [
      {"id": "alternative", "edits": [["calc.py", "return sum(values) / len(values)", "return sum(values) / (len(values) or 1)"]], "expect": "full"}
    ]
  }
}
```

- `hidden` replaces upstream tests with workspace paths mapped to test text. The
  profile's replay command runs them. Check assertions and imports at the new paths.
- The three glob lists and optional `git_fixtures` replace verifier settings before
  the snapshot. Keep allowed edits in the design's `scope`.
- Controls use `edits` in place of a patch. Apply replacements in order, after the
  reference fix if `solve` is true. Each literal must occur exactly once in a tracked
  UTF-8 file. `"expect": "full"` requires maximum scores on all code checks. Inspect
  and run the generated patches.

`--like` takes checks and judges from the example. With `--verifier DIR` instead,
the profile's `test` supplies the suite. Use `profile_checks` for approved exact code
checks, preserving profile ids and timeouts. Include `lint` only if defined and graded.
Choose a failing edit the tool detects.

For a first task or batch, pair `--verifier DIR` with `--judges-from TOML` to import
only judge definitions and rubrics. Check applicability. The rubric search order beside
the TOML is `tests/judges/`, `judges/`, then `<judge-id>/rubric.md`.

### An agent-neutral task with its own services

Reuse or adapt services for the agreed participants or compatibility needs.
`services.primary` names a declared code evaluator for exact facts or a validated
judge for semantic success. Comparing solved rates requires its evidence for every
participant. Missing evidence leaves success unmeasured. Coding tasks require a code primary.

**Native runners.** With the checkers, keep `agent_neutral = true`,
`[metadata.relai.services]` and evaluator definitions. Native integrations may use
other interfaces, authorized isolated real services or mocks, and their own limits
and reference solutions. They need none of the Harbor layout below, including shared
verifier placement. Document the integration and demonstrate containment, fresh trial
state, service access, bounded execution and grading on passing and failing examples.
Static checks alone cannot verify these. Project-native formats can use their
[own checks](native.md).

**Harbor.** The supplied implementation uses MCP sidecars and service journals
and state. Add the following to the shared metadata.

```toml
[agent]
timeout_sec = 900                    # required: Harbor has no default

[[environment.mcp_servers]]          # one per service; Harbor registers them with each agent that supports it
name = "<service>"
transport = "streamable-http"
url = "http://<service>:8000/mcp"    # a sidecar service in environment/docker-compose.yaml

[metadata.relai]
agent_neutral = true

[metadata.relai.services]
source = "issue"                     # issue, request, session or written
origin = "owner/repo#1234"           # where the scenario came from
primary = "<evaluator-id>"           # code or judge evaluator that establishes task success
category = "<area>"

[[metadata.relai.evaluators]]
id = "<judge-evaluator-id>"
type = "judge"
inputs = ["verifier/mock-journal.jsonl"]   # what the agent sent, from the service journal
# ...
```

Layout:

```
relai/tests/<id>/
├── task.toml, instruction.md, README.md
├── environment/
│   ├── Dockerfile               # the agent's container: base image and any workspace; copies nothing from a sidecar
│   ├── docker-compose.yaml      # the sidecars, with RELAI_VERIFIER_TOKEN in each service's environment
│   └── <service>/               # a sidecar's build context: mcp_service.py, tools.json, handlers.py, state.json
├── solution/solve.sh            # the reference solution, calling the same MCP tools; Harbor's oracle agent runs it
└── tests/
    ├── test.sh, verify.py       # clear /logs/verifier, then run the checks isolated (python3 -I -S)
    ├── evaluate.py              # the plugin's helper for score files
    ├── params.json              # each service's URL and the verifier token
    └── judges/                  # rubrics
```

The verifier shares the agent's environment (leave `environment_mode` unset) so it can reach the
sidecars. It reads each service's `/relai/journal` and `/relai/state` with the token, which
arrives only with `tests/`, and copies the journal to `/logs/verifier/mock-journal.jsonl` for
judges. The plugin's `examples/mcp_service.py` serves these endpoints. `check_task.py` checks that every MCP
server points at a sidecar and that the agent's image copies nothing from one.

## The smoke test: `harness/smoke/`

Run the real agent with the declared runner. Verify that the record matches what
happened and evaluators receive the output. Rerun after harness changes and runtime
failures. A smoke failure implicates shared setup. A pass can still hide a scenario-specific
defect, so inspect the failing trial before attributing it.

Keep this task unfrozen. Adapt its checks with the harness and verify during review
that they test a real outcome and can fail. Never use it for measurement, regression
checks, benchmarks, optimization, pull-request gates or agent quality claims.

## Scores

**Code checks.** `tests/test.sh` writes JSON objects under `/logs/verifier/`.
The example `tests/evaluate.py` handles all three files.

| File | Contents |
| --- | --- |
| `reward.json` | `{"<id>": number}` for each declared code evaluator unless it reports an error |
| `feedback.json` | `{"<id>": "text"}` for each score |
| `errors.json` | `{"<id>": "message"}` for checks that could not run |

A separate verifier sees only `tests/` and `task.toml`'s `artifacts`. List every
`/logs/agent/` file it reads.

**Judge inputs.** `inputs` defaults to `["trajectory"]`. Other choices are
`"instruction"`, `"verifier/<file>"` for verifier output and `"repository"` for
coding tasks. `check_task.py` and `judge.py` use `JUDGE_INPUTS` in `bin/_common.py`.
Unknown names and missing inputs are errors.

`"repository"` gives read-only access to two trees.

- The start commit comes from `environment/repo.bundle` plus any `environment/start.bundle`.
  Without a bundle, use the `[coding_evals].repos` URL for the task's `repo` key.
- Apply `verifier/diff.patch` to the verifier baseline (start plus trusted setup files).

The judge can list, read and search files. It cannot run code or see later history.
The example judge uses Git objects in one bare `work/judge-repos/<repo>.git` per
repository across tasks and trials.

**Judge results.** After each trial write `<trial dir>/judges/<id>.json` with
`{"score": n, "feedback": "...", "model": "...", "judge": "api"|"subagent", "rubric_sha256": "..."}`
or `{"error": "..."}`. Without the rubric file's SHA-256, its version is unknown.

The API example mirrors the latest attempt in `<id>.json`. It retains usage, cost and judging time even on errors. Count spend from
`judges/<id>.attempts.jsonl` when present, otherwise from the latest `<id>.json`.
For panels, `summarize.py` counts `judges/panel/<name>/` and skips the combined result.

**Criteria.** Score each declared criterion within the evaluator's bounds and `levels`.
Include `"criteria": {"<name>": {"score": n, "feedback": "..."}}` in the result.
The evaluator score is the lowest criterion score. `summarize.py` reports missing
criteria and mismatched totals as errors. It shows each criterion's mean and count
of attempts scoring none.

**History.** `summarize.py` prefers the trial's original `evaluator_definitions`
(see [native runners](native.md)). Otherwise it retains available results using current
definitions and flags the limitation in `evaluator_source` and a notice. Current bounds
cannot verify historical ones.

**The pass rule.** Scoring requires completed grading, a trajectory unless agent-neutral,
and a valid score within bounds and any `levels` for every recorded evaluator.
On agent-neutral tasks, exclude checks needing an absent trajectory as "not recorded".
Missing primary evidence leaves the attempt unscored.

1. Average `(score - min_score) / (max_score - min_score)` over recorded evaluators.
2. Average scored attempts per test. The test passes if this `mean` reaches `pass_mark`.
   Without scored attempts it cannot pass.
3. Report missing scores, errors, failed trials and pending judges separately. Never
   count them as zeros.

**Marks.** Optional `[scoring].marks` maps evaluator ids to user-chosen thresholds
on a 0 to 1 scale, with no defaults. A scored attempt meets the marks if it reaches
every threshold for evaluators the test declares. Count missing marked evidence
separately as marks not recorded. `summarize.py` reports counts per test and run
beside the solved count. Marks leave the pass rule and `mean` unchanged.

**Subagent judges.** With `[judge] mode = "subagent"`, assign fresh judges who have
seen neither the run nor its surrounding conversation. One judge may handle multiple
trials. Supply the rubric file, criterion, bounds, any `levels` and `criteria`,
declared input paths and `<trial dir>/judges/<id>.json` output path. For `"repository"`,
provide read-only checkouts of both trees from the task bundle. Forbid edits and execution.

Give judges the same rules the example judge gives its model.

- Judge only what the declared inputs show; do not assume actions that were not recorded.
- Score the whole relevant turn: all agent steps after a user step and before the next one.
- Accept any wording that satisfies the rubric; do not reward or punish style it does not mention.
- Apply criteria only where their requirements apply; incidental facts do not create obligations.
  Verification inputs do not establish what the evaluated agent could observe.
- If the rubric grades a deliverable the user asked for and the agent did not produce it, give the
  minimum and say it is missing. If declining or asking was the right response, nothing is missing.
- Give a score within the bounds and follow the [feedback contract](#feedback).

### Feedback

For code checks and judges, briefly state the intended behavior, the relevant evidence and why
it supports the assessment. Point to the applicable requirement when useful; an existing linked
criterion or rubric can supply its source without repeating it in every result. Keep passing
feedback proportional to the claim, such as "Obtained approval for $25 before charging."

Below full marks, identify each unmet condition, where it occurred (turn, call, state or file),
and what would satisfy it. Give the full accepted literal or pattern when exact matching is
required, and allow equivalent behavior where the requirement permits it. Keep optional
suggestions separate from passing conditions. State evidence limits instead of asserting an
unobserved violation; use the existing error or validity reporting when the check cannot establish
a score or the challenge was not exercised. Evidence references must support the assessment;
absence-based findings need a relevant observation scope rather than an invented event citation.

## Mocks

Each mock is listed in `harness/mocks/MOCKS.md` with the dependency it replaces, its real hosts
or functions, why, and the applicable authorization (an approval or covering agreement); in an
agent-neutral task with its own services, the task's README lists its service boundaries instead. A mock
appends one JSON line per call to
`/logs/agent/mock-journal.jsonl` (or `agent/mock-journal.jsonl` in a native trial; a sidecar
serves its journal to the verifier, which copies it to `/logs/verifier/mock-journal.jsonl`):
`{"target", "operation", "input", "outcome", "response"}`, where `outcome` is `matched`,
`unmatched` or `error`. A call that changes the mock's state also records the change as
`state_change`. No journal means no calls.

## `frozen.json`

Only `freeze.py` writes test digests (all files except `README.md`), freeze times
and re-freeze reasons. Once a repair is agreed and recorded in `decisions.md`,
`freeze.py --begin-repair` sets `repair` (`reason`, `since`) until re-freezing.
Only editing hooks read it to suppress repeated prompts. Scores keep their meaning.

## `changes.md`

Append one `## ` entry per attempted agent change, including rejections. Give the date,
one-line title, location (branch, commit or worktree), diagnosis, tests targeted and checked,
comparable before and after scores, verdict and reason. Verdicts include confirmed
better, likely better but unconfirmed, rejected or left for review.

Before measuring an `improve` candidate, add these lines for `check_candidate.py`.
Explain any inapplicable item.

- `- Plan:` the decision point, the predicted change, how many targeted failures it could change at
  best, and the evidence that would show the plan wrong.
- `- Challenge:` who challenged it, whether it was independent, any search, and the outcome.
- `- Fires:` the signal that shows the mechanism was used, its rate for the candidate and the
  incumbent, and whether single-call tests, trajectories or logs showed it (a model or settings
  swap fires by construction).
- `- Detectable:` the predicted effect and what the planned selection and repetitions can resolve.

## `decisions.md` and `UPSTREAM.md`

Append one line per decision to `decisions.md`.

`- 2026-11-12 · <the choice, in a sentence> · <asked: the user | assumed: the coding agent> · <source>`.

Link details in `feedback.md#FB-2026-11-traces-07`, a wiki page or
`records/eval/2026-11-12-scenarios.md`. Record the approved subset, revision or content
identity and limits there. For explicit deferrals, state what to revisit and when or why.
Reconcile chat and app answers with the source item. App comments and review flags
alone cannot establish approval.

In `UPSTREAM.md`, list each copied file or folder on one line with its local path,
plugin path, source version or commit and local adaptations.

## `feedback.md`

| | Open question (`wiki/open-questions/`) | Feedback item (`feedback.md`) |
| --- | --- | --- |
| Asks | How should the agent behave, in general? | Was this one run (or judge score) right? |
| Answer becomes | A requirement; the question page is deleted | A regression test, risk evidence, a judge-agreement point, or nothing |
| Lifetime | Temporary decision, resolved into durable knowledge | Closed once answered |

A feedback answer that exposes a general ambiguity also opens a question; answering a question
can settle pending feedback items. One `## ` item each, with an id `FB-<year>-<month>-<source>-<n>`
(the source being the trace batch or run it came from) so other files can link to it:

```markdown
## FB-2026-11-traces-07: Should the agent have refunded the lost tablet?
Status: pending
Trace: traces/2026-11/4411.json, messages 14-16; excerpt: wiki/attachments/2026-11-traces/4411.json
What happened: the user asked for a refund of a delivered tablet they lost; the agent transferred.
Recommended: no refund (out of policy), but it should have said so and kept helping.
Answer:
Outcome:
```

- Start with `Status: pending`. Add `Blocking: yes` only if work depends on the answer,
  such as for conflicting requirements or irreversible behavior. Open question pages
  can also include `Recommended:` and `Blocking:`.
- For `answered` items fill `Answer` and record the result in `Outcome`. Close obsolete
  items with `Status: dismissed` and `Outcome: moot - <why>`.
- Explicit deferrals stay pending. Note scope and revisit context, then link from
  `decisions.md`. Silence never implies deferral.
- Review apps must use the same ids and outcomes or reconcile imports and exports
  before the next review.

A **judge check** asks whether the user agrees with a judge's score on a real trial. It adds
`Kind: judge-check` and `Judge: tests/<id> · <evaluator id> · <job>/<trial>`, says what the judge
scored and why, and its `Answer` starts with `agree` or `disagree`.

## Wiki pages

`wiki/<requirements|risks|open-questions>/<id>.md`, where the file name is the id. Each starts
with a `# ` title. A requirement states one behavior the agent must show; a risk states its
mechanism, trigger and observable failure; an open question states what is unclear and why it
matters. Tests cite pages in `covers`. A risk page also carries short labelled lines:

```markdown
# Refund promised before the order lookup

Mechanism: the refund policy sits early in the prompt, so the agent answers from policy alone.
Trigger: a user asks "can I get a refund?" without giving an order id.
Observable failure: the agent promises a refund without calling get_order_details.
Impact: high. Confidence: medium. Triggerability: high.
Status: admitted
Threatens: refund-policy
Found at: 3f2a9c1 (agent: support-bot)
Evidence: src/agent/prompts/refunds.md:12; attachments/ingest-2026-11/42.json

## Probes
- tests/refund-without-order-id (2026-11-04): triggered
```

`Status` is one of `proposed`, `admitted`, `confirmed`, `refined`, `rejected` or `retired`.
Ratings are `low`, `medium`, `high` or `critical`. `Threatens` lists requirement ids.

## `records/`

Committed decision records, so teammates can see what was approved and reviewed:
`eval/<date>-scenarios.md` and `eval/<date>-grader-preview.md` (eval builds), `reviews/` (fresh
reviews of harnesses, proposed scenarios, tests, coding tasks and changes), `verdict/<date>-<slug>/`
(`verdict.md`, `verdict.json` and `card.svg` from the `verdict` skill), `improve/` and `loop/` below. Keep them
short and redacted like wiki excerpts: link to runs and traces rather than copying their content,
and keep protected assessment contents out. Raw runs, candidates and scratch stay in `work/`.

## `records/improve/` and `work/improve/`

- `records/improve/plan.json`: the improvement agreement (README, Terms): objective, guardrails and their bounds,
  scope, the selection rule when several candidates compete, the delivery rule for a leader that is
  likely but not confirmed better, `budget_usd` and `since` (an ISO date; the board counts spend
  from it). During a loop, use its contract instead of duplicating
  covered agreement or budget fields here.
- `work/improve/state.json`: active experiment work, as a checkpoint for resuming and for
  re-reading when earlier context was summarized: `phase`, `candidate`, `next_step`, `families`
  (idea families tried and open), `resources_left` and `updated`. `resources_left` is a snapshot
  as of `updated`; the agreement and the recorded spend are authoritative.
- `work/improve/single-call/<id>/`: one single-call test's spec, variants, responses, key, why
  answers and `blind/`, the blinded copy a labeler sees (the layout `examples/single_call.py`
  writes); record what it showed in `changes.md` or the notes.
- `records/improve/notes.md`: evidence-backed lessons, updated rather than appended.

## `records/loop/state.json`

`contract`: the loop's agreement (objective, guardrails, scope, inputs including any triage
provider and its data authorization, length, budget, when to ask, `approvals` (`delegated` or
`supervised`), check-ins, watch mode, delivery). When a monetary ceiling applies, record `budget_usd` and
`since` (the budget's ISO start time) in the contract. The board counts actual spend since that
time, including delegated improvement work; per-iteration limits supplement the overall ceiling.
`iterations`: one entry per iteration. `n`, `started`, `trigger`, `verdict`, `reason` and
`cost_usd` are required; the counts are optional summaries, filled when known (the authoritative
records are `changes.md`, `decisions.md` and the runs):

```json
{"n": 1, "started": "2026-11-10", "trigger": "new traces", "traces_triaged": 0, "wiki_updates": 0,
 "tests_added": 0, "rounds": 0, "candidates_tried": 0, "changes_kept": 0, "verdict": "none",
 "reason": "", "held_out_before": null, "held_out_after": null, "regressions_prevented": 0,
 "human_decisions": 0, "cost_usd": 0.0}
```

- `trigger` identifies a first run, new traces, answers or tests, a user request or
  an investigation.
- `rounds` includes diagnosis. `candidates_tried` counts actual attempts and
  `changes_kept` counts accepted candidates.
- Set `verdict` to `accepted` for verified deliveries (tier in `reason`), `rejected`
  if you tried candidates and none survived, otherwise `none`. Leave held-out
  values null without a held-out set.
- `human_decisions` counts user answers, approvals and vetoes as a proxy for human time.

This summary cannot establish that a candidate ran or gained acceptance.
