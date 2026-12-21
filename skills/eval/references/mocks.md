# Mock a dependency

Use the selected integration or [build a harness](harness.md) as needed.

## Done when

- Document every mock and journal every call under the [mock contract](../../start/template/docs/files.md#mocks).
- Demonstrate in a trial that mocked calls reach the mock and its real hosts remain blocked.
- Grade side effects such as refunds or sent email from the journal.
- Pass the smoke test again. Re-freeze any frozen test gaining a state file under the
  [frozen test rule](../../start/template/README.md#fixed-rules).

## Rules

Prefer isolated real dependencies using project images, compose files or seeds. Confine effects
to authorized test services or sandbox accounts. When real dependencies cannot meet those
guarantees, use authorized mocks at the client boundary (base URL, MCP command or client
function) through project configuration. Reachability cannot authorize production actions.

## Ask the user

Group uncovered mock choices and destinations. Name the dependency and reason for each.
If declined, use a suitable authorized isolated dependency or ask how trials should handle it.
Never substitute production actions.

## Approach

### Preserve the declared service contract

- Match server tool names, descriptions and input and output schemas.
- For functions replace implementation only. Preserve names, signatures, docstrings and schemas.
- Reproduce handled error types and shapes. Deliver service failures through the real interface
  instead of crashing the mock.

Before freeze, check consequential defaults (such as search scope), implicit side effects,
partial results and unsupported calls against documentation or observed service behavior.
Align descriptions and annotations. Cite the source in `MOCKS.md`. For synthetic or adapted
interfaces state the contract, material differences and resulting limits on claims.

### Fail closed

- Fail unmatched calls visibly and journal them. Never invent defaults or call the real service.
- Patch only from `relai/harness/` when a RELAI variable is set. Project code never reads it.
- Loopback redirects miss hard-coded IPs, HTTP proxies and `localhost`. Check actual routing
  and verify calls in the journal.

### Keep mock files out of the agent's view

Hide definitions, handlers and fixtures from the agent under container or reviewed host
containment. Fixtures may reveal answers.

### Shared mocks and per-test state

Keep shared logic in `relai/harness/mocks/`. Tests supply starting state and arguments only.
Use matching for routing and stateful handlers for business rules. Branch on arguments or state.

### Deterministic and self-contained

- Start each trial with a fresh explicit state object and journal changes. Avoid mutable globals.
- Seed randomness and ID sequences. Inspect actual clocks before
  [choosing clock behavior](test-design.md#validity-across-runs).
- Never import the agent's project. Base URL and MCP servers listen only inside the trial.
- Justify additional files, outbound calls and subprocesses by task need. Preserve containment,
  authorization and evidence. Account for simulated-user data and provider cost.

### In an agent-neutral test

Use the agreed [interaction boundary](agent-neutral.md) and runner. Harbor supplies MCP
sidecars. Other isolated interfaces can meet the same guarantees.

### Read a near miss as evidence

For an unmatched legitimate call, correct the matching rule. Otherwise fix the scenario
and wiring. Never mask a mismatch with a catch-all.
