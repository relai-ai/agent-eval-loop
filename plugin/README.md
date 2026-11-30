# RELAI plugin

RELAI helps a coding agent build evaluations for an AI agent and then improve the agent against
them. It works from your agent's code and traces, or, for a coding agent, from its sessions, pull
requests and git history. This folder is the plugin that Claude Code, Codex and other coding
agents install: seven skills in `skills/`, optional hooks in `hooks/`, and example scripts in
`examples/`.

You start a skill with a plain-language request, such as "Use RELAI's start skill to see where
this agent stands." See the [project README](https://github.com/relai-ai/agent-eval-loop#readme)
for use cases, installation, cost and data handling.

RELAI needs Python 3.11 or later. Running evaluations also needs a container engine or your own
runner, and access to the models you test.
