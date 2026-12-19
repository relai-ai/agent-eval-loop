"""Tests for the example scripts in examples/: launcher, Harbor agent, judge, evaluator helper and trace triage.
Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import importlib.util
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from helpers import ATIF_V2, EXAMPLES, TEMPLATE, Repo, harbor_trial, trajectory


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"example_{name}", EXAMPLES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(TEMPLATE / "bin"))
    spec.loader.exec_module(module)
    return module


ADAPTER = """\
import json, os, sys
path = os.environ["RELAI_TRAJECTORY_PATH"]
steps = []
for line in sys.stdin:
    request = json.loads(line)
    steps += [{"step_id": len(steps) + 1, "source": "user", "message": request["message"]},
              {"step_id": len(steps) + 2, "source": "agent", "message": "echo: " + request["message"]}]
    if os.environ.get("SKIP_RECORDING") != "1":
        with open(path, "w") as handle:
            json.dump({"schema_version": "ATIF-v1.7", "agent": {"name": "a", "version": "1"}, "steps": steps}, handle)
    if os.environ.get("RELAI_USER_SIM_KEY"):
        print("leaked", file=sys.stderr)
    print(json.dumps({"reply": "echo: " + request["message"]}), flush=True)
"""


class LauncherTest(unittest.TestCase):
    def run_launcher(self, env_extra: dict, scenario=None) -> tuple[subprocess.CompletedProcess, Path]:
        tmp = Path(tempfile.mkdtemp(prefix="relai-launcher-"))
        (tmp / "adapter.py").write_text(ADAPTER)
        (tmp / "scenario.json").write_text(scenario if isinstance(scenario, str) else
                                           json.dumps(scenario or {"turns": ["first", "second"]}))
        traj = tmp / "trajectory.json"
        result = subprocess.run(
            [sys.executable, str(EXAMPLES / "launcher.py"), "--scenario", str(tmp / "scenario.json"),
             "--trajectory", str(traj), "--adapter", f"{sys.executable} {tmp / 'adapter.py'}"],
            capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", **env_extra}, timeout=60)
        return result, traj

    def test_fixed_turns_drive_the_adapter_and_hide_the_sim_key(self):
        result, traj = self.run_launcher({"RELAI_USER_SIM_KEY": "secret-key-value"})
        self.assertEqual(result.returncode, 0, result.stderr)
        steps = json.loads(traj.read_text())["steps"]
        self.assertEqual([s["message"] for s in steps], ["first", "echo: first", "second", "echo: second"])
        self.assertNotIn("leaked", result.stderr)

    def test_configuration_problems_are_named_without_a_traceback(self):
        user = {"user": {"instructions": "be a customer", "model": "anthropic:some-model"}}
        cases = [({}, "not json", "cannot read the scenario file"),
                 ({}, {"user": {"instructions": "be a customer"}}, 'needs "model"'),
                 ({}, user, "RELAI_USER_SIM_KEY")]
        for env, scenario, message in cases:
            with self.subTest(message=message):
                result, _ = self.run_launcher(env, scenario)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_recording_is_reported(self):
        result, _ = self.run_launcher({"SKIP_RECORDING": "1"})
        self.assertEqual(result.returncode, 4)
        self.assertIn("no readable trajectory", result.stderr)


class HarborAgentTest(unittest.TestCase):
    def load_agent(self):
        stubs = {"harbor": SimpleNamespace(), "harbor.agents": SimpleNamespace(),
                 "harbor.agents.base": SimpleNamespace(BaseAgent=object),
                 "harbor.agents.capabilities": SimpleNamespace(AgentCapabilities=SimpleNamespace),
                 "harbor.environments": SimpleNamespace(),
                 "harbor.environments.base": SimpleNamespace(BaseEnvironment=object),
                 "harbor.models": SimpleNamespace(), "harbor.models.agent": SimpleNamespace(),
                 "harbor.models.agent.context": SimpleNamespace(AgentContext=object)}
        with patch.dict(sys.modules, stubs):
            module = load("harbor_agent")
        agent = module.EvalsAgent()
        agent.logs_dir = Path(tempfile.mkdtemp(prefix="relai-harbor-agent-"))
        return agent

    def test_agent_declares_its_atif_recorder(self):
        self.assertTrue(self.load_agent().capabilities.atif)

    def test_usage_is_recorded_after_run_from_the_downloaded_trajectory(self):
        agent = self.load_agent()
        (agent.logs_dir / "trajectory.json").write_text(json.dumps({"final_metrics": {
            "total_prompt_tokens": 34010, "total_completion_tokens": 990, "total_cost_usd": -1}}))
        context = SimpleNamespace(n_input_tokens=None, n_output_tokens=None, n_cache_tokens=None, cost_usd=None)
        agent.populate_context_post_run(context)
        self.assertEqual((context.n_input_tokens, context.n_output_tokens), (34010, 990))
        self.assertIsNone(context.cost_usd)

    def test_missing_trajectory_leaves_usage_unmeasured(self):
        agent = self.load_agent()
        context = SimpleNamespace(n_input_tokens=None)
        agent.populate_context_post_run(context)
        self.assertIsNone(context.n_input_tokens)


class JudgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.judge = load("judge")
        self.task = self.repo.task()
        self.ev = {"id": "explains", "type": "judge", "rubric": "tests/judge.md", "criterion": "c",
                   "min_score": 0.0, "max_score": 1.0}
        self.repo.write("relai/.env", "ANTHROPIC_API_KEY=sk-ant-test-0123456789abcdefghij\n")
        self.repo.write("relai/relai.toml", '[judge]\nmodel = "synthetic"\n')

    def tearDown(self) -> None:
        self.repo.close()

    def fake(self, response: dict):
        calls = []

        def post(url, headers, body):
            calls.append((url, headers, body))
            return response
        self.judge.post = post
        return calls

    def test_self_test_fails_full_marks_and_warns_on_partial_credit_for_an_empty_reply(self):
        expected = {1.0: (1, "FAIL explains:"), 0.5: (0, "WARN explains:"), 0.0: (0, "PASS explains:")}
        for score, (status, line) in expected.items():
            with self.subTest(score=score):
                output = io.StringIO()
                with patch.object(self.judge, "judge_one", return_value={"score": score, "feedback": "f"}), \
                        contextlib.redirect_stdout(output):
                    self.assertEqual(self.judge.self_test(self.task, {}, self.repo.relai), status)
                self.assertIn(line, output.getvalue())

    def test_a_missing_model_is_an_error_not_a_silent_default(self):
        calls = self.fake({})
        traj = trajectory([{"source": "user", "message": "hi"}, {"source": "agent", "message": "ok"}])
        for config in ({}, {"provider": "openai"}):
            with self.subTest(config=config), self.assertRaises(SystemExit) as raised:
                self.judge.judge_one(config, self.repo.relai, self.task, self.ev, traj, {})
            self.assertIn("there is no default", str(raised.exception))
        self.assertEqual(calls, [])

    def test_anthropic_request_shape_and_valid_score(self):
        calls = self.fake({"stop_reason": "end_turn", "model": "claude-opus-5-5",
                           "content": [{"type": "thinking", "thinking": ""},
                                       {"type": "text", "text": '{"score": 0.5, "feedback": "half"}'}]})
        traj = trajectory([{"source": "user", "message": "token sk-ant-test-0123456789abcdefghij"},
                           {"source": "agent", "message": "ok"}])
        secrets = {"ANTHROPIC_API_KEY": "sk-ant-test-0123456789abcdefghij"}
        result = self.judge.judge_one({"model": "claude-opus-5-5"}, self.repo.relai, self.task, self.ev, traj, secrets)
        self.assertEqual(result["score"], 0.5)
        url, headers, body = calls[0]
        self.assertIn("anthropic.com", url)
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertEqual(body["fallbacks"], "default")
        self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
        self.assertNotIn("tool_choice", body)
        self.assertNotIn("temperature", body)
        self.assertNotIn("sk-ant-test-0123456789abcdefghij", body["messages"][0]["content"])

    def test_out_of_bounds_score_and_refusal_are_errors(self):
        self.fake({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 3, "feedback": "x"}'}]})
        self.assertIn("outside", self.judge.judge_one({"model": "synthetic"}, self.repo.relai, self.task, self.ev, trajectory([]), {})["error"])
        self.fake({"stop_reason": "refusal", "content": []})
        refusal = self.judge.judge_one({"model": "synthetic"}, self.repo.relai, self.task, self.ev, trajectory([]), {})
        self.assertIn("declined", refusal["error"])
        self.assertTrue(refusal["refused"])

    def test_declared_levels_are_offered_and_enforced(self):
        ev = {**self.ev, "levels": [0.0, 0.5, 1.0]}
        calls = self.fake({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 0.85, "feedback": "x"}'}]})
        result = self.judge.judge_one({"model": "synthetic"}, self.repo.relai, self.task, ev, trajectory([]), {})
        self.assertIn("not one of its levels", result["error"])
        self.assertIn("Allowed scores: 0.0, 0.5, 1.0", calls[0][2]["messages"][0]["content"])
        self.fake({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 0.5, "feedback": "x"}'}]})
        self.assertEqual(self.judge.judge_one({"model": "synthetic"}, self.repo.relai, self.task, ev, trajectory([]), {})["score"], 0.5)

    def test_a_panel_combines_members_by_median_per_criterion(self):
        ev = {**self.ev, "criteria": ["tests-and-ci", "scope"], "levels": [0.0, 0.5, 1.0]}
        member = lambda tests, scope, cost: {"score": min(tests, scope), "feedback": "f", "cost_usd": cost,
                                             "criteria": {"tests-and-ci": {"score": tests, "feedback": "t"},
                                                          "scope": {"score": scope, "feedback": "s"}}}
        got = {"a": member(1.0, 0.5, 0.1), "b": member(0.5, 1.0, 0.2), "c": member(1.0, 1.0, 0.3)}
        combine = lambda results, e=ev: self.judge.combine(self.task, e, results)
        entry = combine(got)
        self.assertEqual({c: v["score"] for c, v in entry["criteria"].items()}, {"tests-and-ci": 1.0, "scope": 1.0})
        self.assertEqual(entry["score"], 1.0)
        self.assertAlmostEqual(entry["cost_usd"], 0.6)
        self.assertEqual(entry["panel"]["a"]["criteria"]["scope"], 0.5)
        refused = combine({**got, "c": {"error": "JudgeRefusal: the judge model refused", "refused": True}})
        self.assertEqual(refused["refused_by"], ["c"])
        self.assertEqual(refused["score"], 0.5, "two members left: the lower middle")
        self.assertIn("pending", combine({**got, "c": {"error": "URLError: Connection refused"}}))
        self.assertIn("pending", combine({**got, "b": {"error": "x", "refused": True}, "c": {"error": "x", "refused": True}}))
        added = {**ev, "criteria": ["tests-and-ci", "scope", "codebase-fit"]}
        self.assertIn("pending", combine(got, added), "a member judged before a criterion was added is stale")

    def test_v2_only_trial_is_judged_and_scored(self):
        job = self.repo.relai / "work/runs/synthetic"
        trial = harbor_trial(job, "t1", self.task, {"looks-up-order": 1}, with_trajectory=False,
                             feedback={"looks-up-order": "found"})
        shutil.copy(ATIF_V2, trial / "agent")
        with patch.object(self.judge, "judge_one", return_value={"score": 1, "feedback": "ok"}) as judge:
            status, out = self.run_judge()
            self.assertEqual(status, 0, out)
            doc = judge.call_args.args[4]
            self.assertEqual(len(doc["steps"]), 2)
            self.assertIn("Shipped", self.judge.judge_inputs(self.ev, self.task, trial, doc, {}))
        result = self.repo.run("summarize.py", str(job))
        self.assertIn("SCORED", result.stdout)
        self.assertNotIn("NOT SCORED", result.stdout)
        (trial / "agent/trajectory.json").write_text("{}")
        self.assertEqual(self.judge.trial_trajectory(trial).name, "trajectory.json")

    def test_a_panel_judges_each_member_once_and_writes_the_combined_result(self):
        self.repo.write("relai/relai.toml", '[judge]\nmodel = "base"\n[judge.panel.low]\nmodel = "m-low"\n'
                                            '[judge.panel.high]\nmodel = "m-high"\n[judge.panel.mid]\nmodel = "m-mid"\n')
        trial = harbor_trial(self.repo.relai / "work/runs/synthetic", "t1", self.task, {"looks-up-order": 1})
        scores = {"m-low": 0.0, "m-mid": 0.5, "m-high": 1.0}
        seen = []

        def fake(config, *_args, **_kwargs):
            seen.append(config["model"])
            return {"score": scores[config["model"]], "feedback": config["model"],
                    "model": config["model"], "cost_usd": 0.01}
        with patch.object(self.judge, "judge_one", side_effect=fake):
            status, out = self.run_judge()
            self.assertEqual(status, 0, out)
            self.assertEqual(sorted(seen), ["m-high", "m-low", "m-mid"])
            combined = json.loads((trial / "judges/explains.json").read_text())
            self.assertEqual(combined["score"], 0.5)
            self.assertEqual(set(combined["panel"]), {"low", "mid", "high"})
            self.assertTrue((trial / "judges/panel/high/explains.json").is_file())
            self.assertEqual(self.run_judge()[0], 0)
            self.assertEqual(len(seen), 3, "kept results are not judged again")

    def run_judge(self, *extra: str) -> tuple[int, str]:
        output = io.StringIO()
        argv = ["judge.py", str(self.repo.relai / "work/runs/synthetic"), "--relai-dir", str(self.repo.relai), *extra]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(output):
            status = self.judge.main()
        return status, output.getvalue()

    def test_a_stored_off_level_score_is_listed_and_judged_again_only_on_request(self):
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text().replace('rubric = "tests/judge.md"\n', 'rubric = "tests/judge.md"\nlevels = [0.0, 0.5, 1.0]\n'))
        trial = harbor_trial(self.repo.relai / "work/runs/synthetic", "t1", self.task, {"looks-up-order": 1},
                             judges={"explains": {"score": 0.85, "feedback": "old"}})
        calls = self.fake({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 0.5, "feedback": "new"}'}]})
        status, out = self.run_judge()
        self.assertEqual((status, len(calls)), (1, 0), out)
        self.assertIn("t1 explains: its score 0.85 is not one of the levels [0.0, 0.5, 1.0]", out)
        self.assertIn("--rejudge-stale", out)
        self.assertEqual(json.loads((trial / "judges/explains.json").read_text())["score"], 0.85)
        self.assertEqual(self.run_judge("--rejudge-stale")[0], 0)
        self.assertEqual(self.run_judge()[0], 0)
        self.assertEqual(len(calls), 1, "re-judged once on request, then kept")
        stored = json.loads((trial / "judges/explains.json").read_text())
        self.assertEqual(stored["score"], 0.5)
        self.assertEqual(stored["rubric_sha256"], hashlib.sha256((self.task / "tests/judge.md").read_bytes()).hexdigest())

    def test_a_rubric_change_is_listed_and_unversioned_results_are_flagged_as_possibly_mixed(self):
        old = hashlib.sha256(b"an older rubric").hexdigest()
        run = self.repo.relai / "work/runs/synthetic"
        harbor_trial(run, "t1", self.task, {"looks-up-order": 1},
                     judges={"explains": {"score": 1.0, "feedback": "old", "rubric_sha256": old}})
        harbor_trial(run, "t2", self.task, {"looks-up-order": 1}, judges={"explains": {"score": 1.0, "feedback": "old"}})
        calls = self.fake({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 0.0, "feedback": "new"}'}]})
        status, out = self.run_judge()
        self.assertEqual((status, len(calls)), (1, 0), out)
        self.assertIn("t1 explains: the rubric changed after it was judged", out)
        self.assertNotIn("t2 explains:", out)
        status, out = self.run_judge("--rejudge-stale")
        self.assertEqual((status, len(calls)), (0, 1), out)
        self.assertIn("explains: 1 kept result(s) record no rubric version", out)

    def test_cost_comes_from_the_provider_or_the_prices_the_user_set(self):
        prices = {"input": 4, "output": 20, "cache_write": 5, "cache_read": 0.2}
        anthropic = {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 2000,
                     "cache_read_input_tokens": 10000}
        self.assertEqual(self.judge.cost_of(anthropic, {"prices": prices}), 0.018)
        self.assertIsNone(self.judge.cost_of(anthropic, {}), "no prices, no estimate")
        self.assertEqual(self.judge.cost_of({**anthropic, "cost": 0.5}, {"prices": prices}), 0.5, "reported cost wins")
        openai = {"prompt_tokens": 1000, "completion_tokens": 100, "prompt_tokens_details": {"cached_tokens": 400}}
        self.assertEqual(self.judge.cost_of(openai, {"prices": prices}), 0.00448)
        self.assertIsNone(self.judge.cost_of(openai, {"prices": {"input": 4, "output": 20}}),
                          "cached tokens need a cache_read price")
        for bad in ({"input": 4}, {"input": 4, "output": -1}, {"input": 4, "output": 20, "batch": 1}):
            with self.subTest(prices=bad), self.assertRaises(SystemExit):
                self.judge.judge_prices({"prices": bad})
        self.fake({"stop_reason": "end_turn", "model": "m", "usage": anthropic,
                   "content": [{"type": "text", "text": '{"score": 0.5, "feedback": "x"}'}]})
        result = self.judge.judge_one({"model": "synthetic", "prices": prices}, self.repo.relai, self.task, self.ev,
                                      trajectory([]), {})
        self.assertEqual(result["cost_usd"], 0.018)

    def test_a_moved_task_is_found_by_name(self):
        run = self.repo.relai / "work/runs/synthetic"
        trial = harbor_trial(run, "t1", self.task, {"looks-up-order": 1})
        data = json.loads((trial / "result.json").read_text())
        data["task_id"]["path"] = "/elsewhere/checkout/relai/tests/orders"
        (trial / "result.json").write_text(json.dumps(data))
        calls = self.fake({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 1, "feedback": "f"}'}]})
        self.assertEqual(self.run_judge()[0], 0)
        self.assertEqual(len(calls), 1)
        staged = self.repo.root / "staged"
        shutil.copytree(self.task, staged / "orders-renamed")
        data["task_id"]["path"], data["task_name"] = "/gone/x", "orders-renamed"
        (trial / "result.json").write_text(json.dumps(data))
        status, out = self.run_judge("--force")
        self.assertEqual(status, 1, out)
        self.assertIn("--tasks-dir", out)
        self.assertEqual(self.run_judge("--force", "--tasks-dir", str(staged))[0], 0)
        self.assertEqual(len(calls), 2)

    def test_a_forced_run_resumes_and_jobs_judge_in_parallel(self):
        run = self.repo.relai / "work/runs/synthetic"
        for name, when in (("t1", "2026-11-25T08:00:00+00:00"), ("t2", "2026-11-25T10:00:00+00:00")):
            harbor_trial(run, name, self.task, {"looks-up-order": 1},
                         judges={"explains": {"score": 1, "feedback": "old", "judged_at": when}})
        harbor_trial(run, "t3", self.task, {"looks-up-order": 1},
                     judges={"explains": {"error": "boom", "judged_at": "2026-11-25T11:00:00+00:00"}})
        harbor_trial(run, "t4", self.task, {"looks-up-order": 1})
        calls = self.fake({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 0, "feedback": "new"}'}]})
        status, out = self.run_judge("--force-before", "2026-11-25T09:00:00+00:00", "--jobs", "3")
        self.assertEqual((status, len(calls)), (0, 3), out)
        self.assertIn("judging 3 evaluator result(s), 3 at a time", out)
        scores = {name: json.loads((run / name / "judges/explains.json").read_text())["score"]
                  for name in ("t1", "t2", "t3", "t4")}
        self.assertEqual(scores, {"t1": 0, "t2": 1, "t3": 0, "t4": 0}, "t2 was judged after the cutoff and is kept")
        self.assertEqual(self.run_judge("--force-before", "2026-11-25T09:00:00+00:00")[0], 0)
        self.assertEqual(len(calls), 3, "rerunning with the same cutoff judges nothing again")

    def responses(self, replies: list):
        calls = []
        queue = iter(replies)

        def post(url, headers, body):
            calls.append(body)
            return {"stop_reason": "end_turn", "model": "synthetic", "usage": {"input_tokens": 10, "output_tokens": 2},
                    "content": [{"type": "text", "text": json.dumps(next(queue))}]}
        self.judge.post = post
        return calls

    def test_criteria_are_scored_one_by_one_and_the_score_is_their_lowest(self):
        ev = {**self.ev, "levels": [0.0, 0.5, 1.0], "criteria": ["tests-and-ci", "scope", "codebase-fit"]}
        calls = self.responses([{"feedback": "overall", "criteria": {
            "tests-and-ci": {"score": 1.0, "feedback": "covered"}, "scope": {"score": 1.0, "feedback": "tight"},
            "codebase-fit": {"score": 0.5, "feedback": "hand-rolled helper"}}}])
        result = self.judge.judge_one({"model": "synthetic"}, self.repo.relai, self.task, ev, trajectory([]), {})
        self.assertEqual(result["score"], 0.5)
        self.assertEqual(result["criteria"]["codebase-fit"]["feedback"], "hand-rolled helper")
        self.assertIn("**codebase-fit** (0.5)", result["feedback"])
        schema = calls[0]["output_config"]["format"]["schema"]
        self.assertEqual(schema["properties"]["criteria"]["required"], ["tests-and-ci", "scope", "codebase-fit"])

    def coding_trial(self, diff: str | None, secret_line: str = "") -> Path:
        src = self.repo.root / "src"
        src.mkdir()

        def git(*args):
            return subprocess.run(["git", "-C", str(src), *args], check=True, capture_output=True, text=True).stdout
        git("init", "-q", "-b", "main")
        (src / "util.py").write_text("def to_user_tz(t):\n    return t\n")
        (src / "settings.py").write_text(secret_line)
        (src / "-odd.txt").write_text("-x appears here\n")
        git("add", ".")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start")
        start = git("rev-parse", "HEAD").strip()
        (src / "later.py").write_text("SECRET_LATER = 1\n")
        git("add", ".")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "later")
        git("branch", "start-only", start)
        (self.task / "environment").mkdir(exist_ok=True)
        git("bundle", "create", str(self.task / "environment/repo.bundle"), "start-only")
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text() + f'\n[metadata.relai.coding]\nstart_commit = "{start}"\n')
        trial = harbor_trial(self.repo.relai / "work/runs/r", "t1", self.task, {"looks-up-order": 1})
        (trial / "verifier").mkdir(exist_ok=True)
        if diff is not None:
            (trial / "verifier/diff.patch").write_text(diff)
        return trial

    PATCH = ("diff --git a/util.py b/util.py\n--- a/util.py\n+++ b/util.py\n@@ -1,2 +1,2 @@\n"
             " def to_user_tz(t):\n-    return t\n+    return t + 5\n")
    REPO_EV = {"inputs": ["instruction", "verifier/diff.patch", "repository"]}

    @staticmethod
    def step(action: str, tree: str = "start", path: str = "", pattern: str = "", first_line: int = 0) -> dict:
        return {"action": action, "tree": tree, "path": path, "pattern": pattern, "first_line": first_line}

    @staticmethod
    def text(turn: dict) -> str:
        content = turn["content"]
        return content if isinstance(content, str) else "".join(block["text"] for block in content)

    def explore_results(self, trial: Path, steps: list, ev: dict | None = None, secrets: dict | None = None):
        calls = self.responses(steps + [{"score": 0.0, "feedback": "judged"}])
        result = self.judge.judge_one({"model": "synthetic"}, self.repo.relai, self.task,
                                      {**self.ev, **(ev or self.REPO_EV)}, None, secrets or {}, trial)
        turns = calls[-1]["messages"] if calls else []
        return result, [self.text(turn) for turn in turns if turn["role"] == "user"][1:], calls

    def test_the_repository_input_is_explored_read_only_at_the_start_commit_and_patched(self):
        trial = self.coding_trial(self.PATCH)
        result, results, calls = self.explore_results(trial, [
            self.step("search", pattern="to_user_tz"), self.step("read_file", "patched", "util.py", first_line=1),
            self.step("list_dir"), self.step("search", pattern="-x"), self.step("done")])
        self.assertEqual(result["score"], 0.0, result)
        self.assertEqual(result["calls"], 6)
        self.assertEqual(result["usage"]["input_tokens"], 60)
        self.assertIsNone(result["cost_usd"], "Anthropic reports no cost, so none is claimed")
        self.assertIn("util.py:1:def to_user_tz(t):", results[0])
        self.assertIn("return t + 5", results[1])
        self.assertNotIn("later.py", results[2], "nothing later than the start commit")
        self.assertIn("-odd.txt:1:-x appears here", results[3], "a pattern starting with - is a pattern")
        self.assertEqual(results[-1], "Give your verdict now.")
        self.assertIn("cache_control", json.dumps(calls[-1]["messages"][-1]))
        self.assertTrue((self.repo.relai / "work/judge-repos" / f"{self.task.name}.git").is_dir())

    def test_repository_input_fetches_the_increment_after_the_base(self):
        trial = self.coding_trial(self.PATCH)
        src = self.repo.root / "src"
        env = self.task / "environment"
        subprocess.run(["git", "bundle", "create", str(env / "start.bundle"), "main", "^start-only"],
                       cwd=src, check=True)
        tip = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=src, text=True).strip()
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text().split("start_commit =")[0] + f'start_commit = "{tip}"\n')
        result, results, _ = self.explore_results(trial, [self.step("list_dir"), self.step("done")])
        self.assertEqual(result["score"], 0.0, result)
        self.assertIn("later.py", results[0])

    def test_tasks_of_one_repository_share_one_cache_and_need_no_bundle_after_the_first_fetch(self):
        trial = self.coding_trial(self.PATCH)
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text().replace("[metadata.relai.coding]\n", '[metadata.relai.coding]\nrepo = "util"\n'))
        self.assertEqual(self.explore_results(trial, [self.step("done")])[0]["score"], 0.0)
        other = self.repo.task("orders-copy")
        (other / "task.toml").write_text(toml.read_text().replace('id = "orders"', 'id = "orders-copy"'))
        self.assertFalse((other / "environment/repo.bundle").exists())
        self.responses([self.step("done"), {"score": 0.0, "feedback": "judged"}])
        result = self.judge.judge_one({"model": "synthetic"}, self.repo.relai, other, {**self.ev, **self.REPO_EV},
                                      None, {}, trial)
        self.assertEqual(result["score"], 0.0, result)
        caches = sorted(p.name for p in (self.repo.relai / "work/judge-repos").glob("*.git"))
        self.assertEqual(caches, ["util.git"])
        refs = subprocess.run(["git", "--git-dir", str(self.repo.relai / "work/judge-repos/util.git"), "for-each-ref",
                               "--format=%(refname)"], capture_output=True, text=True).stdout
        self.assertIn("refs/relai/orders/start-only", refs, "each task's bundle refs keep their own namespace")

    def test_paths_outside_the_trees_are_refused_and_secrets_are_removed(self):
        trial = self.coding_trial(self.PATCH, secret_line="TOKEN = 'sk-ant-test-0123456789abcdefghij'\n")
        result, results, _ = self.explore_results(trial, [
            self.step("read_file", path="../outside"), self.step("list_dir", path=".git"),
            self.step("search", pattern="TOKEN"), self.step("done")],
            secrets={"ANTHROPIC_API_KEY": "sk-ant-test-0123456789abcdefghij"})
        self.assertIn("score", result, result)
        self.assertIn("not allowed", results[0])
        self.assertIn("not allowed", results[1])
        self.assertIn("TOKEN", results[2])
        self.assertNotIn("sk-ant-test-0123456789abcdefghij", results[2])

    def test_unchanged_diffs_unknown_diffs_and_bad_diffs(self):
        trial = self.coding_trial("(no changes)\n")
        result, results, _ = self.explore_results(trial, [self.step("read_file", "patched", "util.py"), self.step("done")])
        self.assertEqual(result["score"], 0.0, result)
        self.assertIn("return t\n", results[0] + "\n")
        for content, message in (("(could not compute: damaged history)\n", "could not compute"),
                                 ("diff --git a/nope.py b/nope.py\n--- a/nope.py\n+++ b/nope.py\n@@ -1 +1 @@\n-a\n+b\n",
                                  "does not apply")):
            with self.subTest(message=message):
                (trial / "verifier/diff.patch").write_text(content)
                result, _, calls = self.explore_results(trial, [])
                self.assertIn(message, result["error"])
                self.assertEqual(calls, [])
        (trial / "verifier/diff.patch").unlink()
        result, _, _ = self.explore_results(trial, [])
        self.assertIn("diff.patch is missing", result["error"])

    def test_exploring_stops_at_the_step_limit(self):
        trial = self.coding_trial(self.PATCH)
        limit = self.judge.EXPLORE_STEPS
        result, results, calls = self.explore_results(trial, [self.step("list_dir")] * limit)
        self.assertEqual(result["score"], 0.0, result)
        self.assertEqual(len(calls), limit + 1)
        self.assertTrue(results[-1].endswith("No steps left: give your verdict now."))

    def test_openai_format_steps_and_json_object_replies(self):
        trial = self.coding_trial(self.PATCH)
        self.repo.write("relai/.env", "OPENAI_API_KEY=sk-test-openai-0123456789\n")
        replies = iter([self.step("list_dir"), self.step("done"), {"score": 1.0, "feedback": "fine"}])
        bodies = []

        def post(url, headers, body):
            bodies.append(body)
            return {"model": "m", "usage": {"prompt_tokens": 3},
                    "choices": [{"message": {"content": json.dumps(next(replies))}}]}
        self.judge.post = post
        config = {"provider": "openai", "model": "m", "response_format": "json_object"}
        result = self.judge.judge_one(config, self.repo.relai, self.task, {**self.ev, **self.REPO_EV}, None, {}, trial)
        self.assertEqual(result["score"], 1.0, result)
        roles = [m["role"] for m in bodies[-1]["messages"]]
        self.assertEqual(roles, ["system", "user", "assistant", "user", "assistant", "user"])
        self.assertIn('"action"', bodies[0]["messages"][1]["content"], "json_object providers see the step shape")

    def test_a_stored_result_without_its_criteria_is_judged_again_on_request(self):
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text().replace(
            'rubric = "tests/judge.md"\n', 'rubric = "tests/judge.md"\ncriteria = ["scope"]\n'))
        trial = harbor_trial(self.repo.relai / "work/runs/synthetic", "t1", self.task, {"looks-up-order": 1},
                             judges={"explains": {"score": 1, "feedback": "old"}})
        calls = self.responses([{"feedback": "new", "criteria": {"scope": {"score": 1.0, "feedback": "tight"}}}])
        status, out = self.run_judge()
        self.assertEqual((status, len(calls)), (1, 0), out)
        self.assertIn("t1 explains: it has no score for the criteria scope", out)
        self.assertEqual(self.run_judge("--rejudge-stale")[0], 0)
        self.assertEqual(self.run_judge()[0], 0)
        self.assertEqual(len(calls), 1)
        self.assertIn("criteria", json.loads((trial / "judges/explains.json").read_text()))

    def test_invalid_verdicts_retain_usage_and_retry_history(self):
        run = self.repo.relai / "work/runs/synthetic"
        trial = harbor_trial(run, "t1", self.task, {"looks-up-order": 1})
        responses = iter([
            {"score": 3, "feedback": "out of bounds"},
            {"score": 1, "feedback": ""},
            {"score": 1, "feedback": "valid"},
        ])
        calls = []
        def post(url, headers, body):
            verdict = next(responses)
            calls.append(body)
            return {"model": "synthetic-served", "stop_reason": "end_turn",
                    "usage": {"input_tokens": 100, "cost": 0.02},
                    "content": [{"type": "text", "text": json.dumps(verdict)}]}
        self.judge.post = post
        argv = ["judge.py", str(run), "--relai-dir", str(self.repo.relai)]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.judge.main(), 1)
            self.assertEqual(self.judge.main(), 1)
            self.assertEqual(self.judge.main(), 0)
            self.assertEqual(self.judge.main(), 0, "completed scores are still skipped")
        out = trial / "judges/explains.json"
        history = [json.loads(line) for line in out.with_suffix(".attempts.jsonl").read_text().splitlines()]
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(history), 3)
        self.assertIn("outside", history[0]["error"])
        self.assertEqual(history[1]["error"], "judge returned no feedback")
        self.assertEqual(history[2]["score"], 1)
        self.assertEqual(json.loads(out.read_text()), history[-1])
        self.assertAlmostEqual(sum(attempt["cost_usd"] for attempt in history), 0.06)
        for attempt in history:
            self.assertEqual(attempt["usage"]["input_tokens"], 100)
            self.assertEqual(attempt["model"], "synthetic-served")
            self.assertTrue(attempt["judged_at"])

    def test_retry_keeps_legacy_result_and_force_appends_one_attempt(self):
        run = self.repo.relai / "work/runs/synthetic"
        trial = harbor_trial(run, "t1", self.task, {"looks-up-order": 1})
        out = trial / "judges/explains.json"
        out.parent.mkdir()
        legacy = {"error": "prior invalid verdict", "usage": {"cost": 0.01}, "cost_usd": 0.01}
        out.write_text(json.dumps(legacy))
        calls = self.fake({"stop_reason": "end_turn", "model": "synthetic",
                           "usage": {"cost": 0.02},
                           "content": [{"type": "text", "text": '{"score": 1, "feedback": "ok"}'}]})
        argv = ["judge.py", str(run), "--relai-dir", str(self.repo.relai)]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.judge.main(), 0)
        with patch.object(sys, "argv", argv + ["--force"]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.judge.main(), 0)
        history = [json.loads(line) for line in out.with_suffix(".attempts.jsonl").read_text().splitlines()]
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(history), 3)
        self.assertEqual(history[0], legacy)
        self.assertAlmostEqual(sum(attempt["cost_usd"] for attempt in history), 0.05)
        self.assertEqual(json.loads(out.read_text()), history[-1])

    def test_billed_refusals_and_invalid_json_keep_usage_in_history(self):
        self.repo.write("relai/.env", "ANTHROPIC_API_KEY=synthetic-anthropic-token\nOPENAI_API_KEY=synthetic-openai-token\n")
        for provider in ("anthropic", "openai"):
            with self.subTest(provider=provider):
                self.repo.write("relai/relai.toml", f'[judge]\nprovider = "{provider}"\nmodel = "configured"\n')
                run = self.repo.relai / "work/runs" / provider
                trial = harbor_trial(run, "t1", self.task, {"looks-up-order": 1})
                if provider == "anthropic":
                    responses = [
                        {"stop_reason": "refusal", "content": []},
                        {"stop_reason": "end_turn", "content": [{"type": "text", "text": "not-json"}]},
                    ]
                else:
                    responses = [
                        {"choices": [{"message": {"refusal": "synthetic refusal"}}]},
                        {"choices": [{"message": {"content": "not-json"}}]},
                    ]
                for response in responses:
                    self.fake({**response, "model": "served", "usage": {"input_tokens": 50, "cost": 0.03}})
                    argv = ["judge.py", str(run), "--relai-dir", str(self.repo.relai)]
                    with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(self.judge.main(), 1)
                out = trial / "judges/explains.json"
                history = [json.loads(line) for line in out.with_suffix(".attempts.jsonl").read_text().splitlines()]
                self.assertEqual(len(history), 2)
                self.assertAlmostEqual(sum(row["cost_usd"] for row in history), 0.06)
                for row in history:
                    self.assertEqual(row["model"], "served")
                    self.assertEqual(row["usage"]["input_tokens"], 50)
                    self.assertTrue(row["error"])
                    self.assertTrue(row["judged_at"])
                self.assertEqual(json.loads(out.read_text()), history[-1])


class OutboundRedactionTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.judge = load("judge")
        self.triage = load("triage")
        self.triage.judge = self.judge
        self.task = self.repo.task()
        self.ev = {"id": "explains", "rubric": "tests/judge.md", "criterion": "Explain the result."}
        self.config = {"provider": "openai-compatible", "model": "synthetic",
                       "base_url": "https://offline.invalid/v1", "api_key_env": "AUDIT_PROVIDER_KEY"}
        self.calls = []

        def post(url, headers, body):
            self.calls.append((headers, body))
            return {"choices": [{"message": {"content": '{"score": 1, "feedback": "ok"}'}}]}
        self.judge.post = post

    def tearDown(self):
        self.repo.close()

    def test_judge_redacts_named_environment_credentials_without_scanning_other_variables(self):
        self.repo.write("relai/relai.toml", '''
            [runtime]
            env = ["AUDIT_TOOL_TOKEN"]
            [judge]
            provider = "openrouter"
            [triage]
            provider = "openai-compatible"
            api_key_env = "AUDIT_TRIAGE_KEY"
        ''')
        known = {"AUDIT_PROVIDER_KEY": "opaque-provider-0123456789",
                 "AUDIT_TOOL_TOKEN": "opaque-tool-0123456789",
                 "OPENROUTER_API_KEY": "opaque-router-0123456789",
                 "AUDIT_TRIAGE_KEY": "opaque-triage-0123456789"}
        unrelated = "unrelated-value-0123456789"
        with patch.dict(os.environ, {**known, "AUDIT_UNRELATED": unrelated}):
            doc = trajectory([{"source": "user", "message": " ".join([*known.values(), unrelated])}])
            result = self.judge.judge_one(self.config, self.repo.relai, self.task, self.ev, doc, {})
        self.assertEqual(result["score"], 1)
        headers, body = self.calls[0]
        self.assertEqual(headers["authorization"], "Bearer " + known["AUDIT_PROVIDER_KEY"])
        outgoing = body["messages"][1]["content"]
        for value in known.values():
            self.assertNotIn(value, outgoing)
        self.assertIn(unrelated, outgoing, "only declared variables are read for exact-value redaction")

    def test_judge_retains_file_redaction_when_environment_overrides_and_redacts_the_whole_prompt(self):
        old = "opaque-provider-original"
        current = old + "-current-secret-suffix"
        extra = "opaque-file-extra-0123456789"
        self.repo.write("relai/.env", f"AUDIT_PROVIDER_KEY={old}\nEXTRA_KEY={extra}\n")
        self.repo.write("relai/tests/orders/tests/judge.md", f"Rubric reference {current} {extra}.")
        ev = {**self.ev, "criterion": f"Criterion reference {old}."}
        with patch.dict(os.environ, {"AUDIT_PROVIDER_KEY": current}):
            result = self.judge.judge_one(self.config, self.repo.relai, self.task, ev,
                                         trajectory([{"source": "user", "message": current}]), {})
        self.assertEqual(result["score"], 1)
        headers, body = self.calls[0]
        self.assertEqual(headers["authorization"], "Bearer " + current)
        outgoing = body["messages"][1]["content"]
        for value in [old, current, extra, "current-secret-suffix"]:
            self.assertNotIn(value, outgoing)

    def test_default_provider_environment_key_is_redacted(self):
        canary = "opaque-default-provider-0123456789"
        for provider, name in [("anthropic", "ANTHROPIC_API_KEY"), ("openai", "OPENAI_API_KEY"),
                               ("openrouter", "OPENROUTER_API_KEY")]:
            with self.subTest(provider=provider), patch.dict(os.environ, {name: canary}):
                calls = []
                def post(url, headers, body):
                    calls.append((headers, body))
                    return {"stop_reason": "end_turn", "content": [{"type": "text", "text":
                            '{"score": 1, "feedback": "ok"}'}], "choices": [{"message": {"content":
                            '{"score": 1, "feedback": "ok"}'}}]}
                self.judge.post = post
                self.judge.judge_one({"provider": provider, "model": "synthetic"}, self.repo.relai,
                                     self.task, self.ev, trajectory([{"source": "user", "message": canary}]), {})
                self.assertNotIn(canary, json.dumps(calls[0][1]))
                self.assertIn(canary, json.dumps(calls[0][0]), "credential lookup keeps its existing precedence")

    def test_complete_private_keys_are_removed_from_actual_outgoing_prompt(self):
        canaries = []
        blocks = []
        for label in ("PRIVATE KEY", "RSA PRIVATE KEY", "OPENSSH PRIVATE KEY", "EC PRIVATE KEY"):
            body = "synthetic-key-body-" + label.replace(" ", "-")
            canaries.append(body)
            blocks.append(f"-----BEGIN {label}-----\n{body}\n-----END {label}-----")
        certificate = "-----BEGIN CERTIFICATE-----\nsynthetic-public-certificate\n-----END CERTIFICATE-----"
        self.repo.write("relai/tests/orders/tests/judge.md", blocks[0])
        with patch.dict(os.environ, {"AUDIT_PROVIDER_KEY": "opaque-provider-0123456789"}):
            result = self.judge.judge_one(self.config, self.repo.relai, self.task, self.ev,
                trajectory([{"source": "user", "message": "before\n" + "\n".join(blocks) +
                            "\nafter\n" + certificate}]), {})
        self.assertEqual(result["score"], 1)
        outgoing = self.calls[0][1]["messages"][1]["content"]
        for body in canaries:
            self.assertNotIn(body, outgoing)
        self.assertNotIn("END PRIVATE KEY", outgoing)
        self.assertIn("[redacted private key]", outgoing)
        self.assertIn("before", outgoing)
        self.assertIn("after", outgoing)
        self.assertIn("synthetic-public-certificate", outgoing)

    def test_triage_redacts_context_and_trace_before_the_real_transport_path(self):
        canary = "opaque-triage-env-0123456789"
        def post(url, headers, body):
            self.calls.append((headers, body))
            verdict = {"intent": "synthetic", "outcome": "success", "failure": "", "evidence": [],
                       "weak_signals": [], "risks": [], "requirements": [], "closest_test": "",
                       "needs_human": False, "human_questions": []}
            return {"choices": [{"message": {"content": json.dumps(verdict)}}]}
        self.judge.post = post
        self.repo.write("relai/relai.toml", '''
            [triage]
            provider = "openai-compatible"
            model = "synthetic"
            base_url = "https://offline.invalid/v1"
            api_key_env = "AUDIT_PROVIDER_KEY"
        ''')
        self.repo.write("policy.md", "Policy context " + canary)
        self.repo.write("traces.jsonl", json.dumps({"id": "t1", "trace": "Trace error " + canary}) + "\n")
        args = SimpleNamespace(input=str(self.repo.root / "traces.jsonl"), ingest="redaction", limit=0,
                               concurrency=1, max_chars=1000, context_file=str(self.repo.root / "policy.md"))
        with patch.dict(os.environ, {"AUDIT_PROVIDER_KEY": canary}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.triage.cmd_run(args, self.repo.relai), 0)
        headers, body = self.calls[0]
        self.assertEqual(headers["authorization"], "Bearer " + canary)
        self.assertNotIn(canary, body["messages"][1]["content"])

    def test_provider_diagnostic_is_redacted_in_judge_and_triage_artifacts_and_output(self):
        import urllib.error
        canary = "opaque-diagnostic-credential-0123456789"
        self.repo.write("relai/relai.toml", '''
            [judge]
            provider = "openai-compatible"
            model = "synthetic"
            base_url = "https://offline.invalid/v1"
            api_key_env = "AUDIT_PROVIDER_KEY"
            [triage]
            provider = "openai-compatible"
            model = "synthetic"
            base_url = "https://offline.invalid/v1"
            api_key_env = "AUDIT_PROVIDER_KEY"
        ''')
        self.judge = load("judge")
        self.triage.judge = self.judge
        def fail(*args, **kwargs):
            raise urllib.error.HTTPError("https://offline.invalid", 400, "bad request", {},
                                         io.BytesIO(("diagnostic echoed " + canary).encode()))
        run = self.repo.relai / "work/runs/diagnostic"
        trial = harbor_trial(run, "t1", self.task, {"looks-up-order": 1})
        self.repo.write("traces.jsonl", json.dumps({"id": "t1", "trace": "hello"}) + "\n")
        args = SimpleNamespace(input=str(self.repo.root / "traces.jsonl"), ingest="diagnostic", limit=0,
                               concurrency=1, max_chars=1000, context_file=None)
        output = io.StringIO()
        with patch.dict(os.environ, {"AUDIT_PROVIDER_KEY": canary}), \
                patch.object(self.judge.urllib.request, "urlopen", side_effect=fail), \
                patch.object(sys, "argv", ["judge.py", str(run), "--relai-dir", str(self.repo.relai)]), \
                contextlib.redirect_stdout(output):
            self.assertEqual(self.judge.main(), 1)
            self.assertEqual(self.triage.cmd_run(args, self.repo.relai), 1)
        paths = [trial / "judges/explains.json", trial / "judges/explains.attempts.jsonl",
                 self.repo.relai / "work/discover/diagnostic/errors.jsonl"]
        for path in paths:
            diagnostic = path.read_text()
            self.assertNotIn(canary, diagnostic)
            self.assertIn("[redacted", diagnostic)
            self.assertIn("HTTP 400", diagnostic)
        self.assertNotIn(canary, output.getvalue())

    def test_invalid_score_diagnostic_redacts_declared_credential(self):
        canary = "opaque-score-credential-0123456789"
        self.judge.post = lambda *args: {"choices": [{"message": {
            "content": json.dumps({"score": canary, "feedback": "invalid"})}}]}
        with patch.dict(os.environ, {"AUDIT_PROVIDER_KEY": canary}):
            result = self.judge.judge_one(self.config, self.repo.relai, self.task, self.ev, trajectory([]), {})
        self.assertNotIn(canary, result["error"])
        self.assertIn("outside", result["error"])

    def test_self_test_redacts_provider_diagnostic_in_console_output(self):
        import urllib.error
        canary = "opaque-self-test-credential-0123456789"
        self.repo.write("relai/relai.toml", '''
            [judge]
            provider = "openai-compatible"
            model = "synthetic"
            base_url = "https://offline.invalid/v1"
            api_key_env = "AUDIT_PROVIDER_KEY"
        ''')
        self.judge = load("judge")
        error = urllib.error.HTTPError("https://offline.invalid", 400, "bad request", {},
                                       io.BytesIO(("diagnostic echoed " + canary).encode()))
        output, stderr = io.StringIO(), io.StringIO()
        argv = ["judge.py", "--self-test", str(self.task), "--relai-dir", str(self.repo.relai)]
        with contextlib.closing(error), \
                patch.dict(os.environ, {"AUDIT_PROVIDER_KEY": canary}), \
                patch.object(self.judge.urllib.request, "urlopen", side_effect=error) as request, \
                patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(stderr):
            self.assertEqual(self.judge.main(), 1)
        request.assert_called_once()
        self.assertIn("FAIL explains:", output.getvalue())
        self.assertIn("HTTP 400", output.getvalue())
        self.assertIn("[redacted AUDIT_PROVIDER_KEY (environment)]", output.getvalue())
        self.assertNotIn(canary, output.getvalue() + stderr.getvalue())


class EvaluateHelperTest(unittest.TestCase):
    def test_rerun_replaces_prior_errors_and_scores(self):
        evaluate = load("evaluate")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            first = evaluate.Results()
            with first.check("check"):
                raise RuntimeError("prior failure")
            first.write(out)
            repaired = evaluate.Results()
            repaired.score("check", 1, "now works")
            repaired.write(out)
            self.assertEqual(json.loads((out / "errors.json").read_text()), {})
            self.assertEqual(json.loads((out / "reward.json").read_text()), {"check": 1})
            with repaired.check("check"):
                raise RuntimeError("failed again")
            self.assertNotIn("check", repaired.rewards)
            self.assertNotIn("check", repaired.feedback)
            repaired.score("check", 1, "repaired in the same instance")
            self.assertNotIn("check", repaired.errors)

    def test_turns_tool_calls_and_results(self):
        evaluate = load("evaluate")
        doc = trajectory([{"source": "user", "message": "a"},
                          {"source": "agent", "message": "", "tool_calls": [
                              {"tool_call_id": "1", "function_name": "get_order", "arguments": {"id": 7}}],
                           "observation": {"results": [{"source_call_id": "1", "content": "paid"}]}},
                          {"source": "agent", "message": "It is paid."},
                          {"source": "user", "message": "b"}, {"source": "agent", "message": "bye"}])
        turns = evaluate.turns(doc)
        self.assertEqual(len(turns), 2)
        self.assertEqual(evaluate.replies(turns[0]).strip(), "It is paid.")
        self.assertEqual(evaluate.tool_calls(doc)[0]["result"], "paid")
        results = evaluate.Results()
        results.score("looks-up", 1.0, "called get_order")
        with results.check("broken"):
            raise KeyError("missing")
        out = Path(tempfile.mkdtemp())
        results.write(out)
        self.assertEqual(json.loads((out / "reward.json").read_text()), {"looks-up": 1.0})
        self.assertIn("KeyError", json.loads((out / "errors.json").read_text())["broken"])
        expected = evaluate.Results(["looks-up", "forgotten"])
        expected.score("looks-up", 1.0, "called get_order")
        expected.write(out)
        self.assertIn("never ran", json.loads((out / "errors.json").read_text())["forgotten"])


class TriageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()

    def tearDown(self) -> None:
        self.repo.close()

    def test_triage_needs_its_own_model_and_never_falls_back_to_the_judge(self):
        self.repo.write("relai/relai.toml", '[judge]\nprovider = "anthropic"\nmodel = "capable"\n')
        triage = load("triage")
        with self.assertRaises(SystemExit) as raised:
            triage.model_config(self.repo.relai)
        self.assertIn("[triage]", str(raised.exception))
        self.assertIn("does not fall back to [judge]", str(raised.exception))

    def test_a_run_larger_than_the_pilot_needs_yes_and_makes_no_call_without_it(self):
        self.repo.write("relai/relai.toml", '[triage]\nprovider = "openrouter"\nmodel = "cheap"\n')
        rows = [json.dumps({"id": f"t{i}", "trace": "hello"}) for i in range(25)]
        self.repo.write("traces.jsonl", "\n".join(rows) + "\n")
        triage = load("triage")
        triage.judge = load("judge")
        args = SimpleNamespace(input=str(self.repo.root / "traces.jsonl"), ingest="gate", limit=0,
                               concurrency=1, max_chars=1000, context_file=None, yes=False)
        stderr = io.StringIO()
        with patch.object(triage.judge, "call_model_full", side_effect=AssertionError("no call without --yes")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 2)
        self.assertIn("--yes", stderr.getvalue())
        self.assertIn("--limit 20", stderr.getvalue())
        args.limit = 20
        with patch.object(triage.judge, "call_model_full", return_value=({"outcome": "success"}, "cheap", {})), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 0)
        args.limit, args.yes = 0, True
        with patch.object(triage.judge, "call_model_full", return_value=({"outcome": "success"}, "cheap", {})), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 0)

    def test_all_errors_in_first_batch_report_and_retry_without_a_verdict_file(self):
        self.repo.write("relai/relai.toml", '[triage]\nprovider = "openrouter"\nmodel = "cheap"\n')
        self.repo.write("traces.jsonl", json.dumps({"id": "t1", "trace": "hello"}) + "\n")
        triage = load("triage")
        triage.judge = load("judge")
        args = SimpleNamespace(input=str(self.repo.root / "traces.jsonl"), ingest="first-errors", limit=0,
                               concurrency=1, max_chars=1000, context_file=None)
        output = io.StringIO()
        with patch.object(triage.judge, "call_model_full", side_effect=RuntimeError("synthetic provider failure")), \
                contextlib.redirect_stdout(output):
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 1)
        d = self.repo.relai / "work/discover/first-errors"
        self.assertFalse((d / "verdicts.jsonl").exists())
        self.assertEqual(json.loads((d / "errors.jsonl").read_text())["error"],
                         "RuntimeError: synthetic provider failure")
        self.assertIn("done: 0 verdicts, 1 errors", output.getvalue())
        self.assertIn("rerun to retry", output.getvalue())
        self.assertIsNone(json.loads((d / "errors.jsonl").read_text())["cost_usd"])
        self.assertIn("cost not reported", output.getvalue())
        with patch.object(triage.judge, "call_model_full", return_value=({"outcome": "success"}, "cheap", {})), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 0)
        self.assertEqual(json.loads((d / "verdicts.jsonl").read_text())["id"], "t1")
        self.assertEqual(len((d / "errors.jsonl").read_text().splitlines()), 1)

    def test_billed_invalid_responses_and_successful_retry_both_count_once(self):
        triage = load("triage")
        triage.judge = load("judge")
        self.repo.write("relai/relai.toml", '[triage]\nprovider = "openrouter"\nmodel = "cheap"\n')
        self.repo.write("relai/.env", "OPENROUTER_API_KEY=synthetic-only-key\n")
        self.repo.write("traces.jsonl", json.dumps({"id": "t1", "trace": "hello"}) + "\n")
        responses = iter([
            {"model": "served", "usage": {"cost": 0.123, "prompt_tokens": 10},
             "choices": [{"message": {"content": "not-json"}}]},
            {"model": "served", "usage": {"cost": 0.02},
             "choices": [{"message": {"content": '{"outcome": "success"}'}}]},
        ])
        triage.judge.post = lambda *args: next(responses)
        args = SimpleNamespace(input=str(self.repo.root / "traces.jsonl"), ingest="billed", limit=0,
                               concurrency=1, max_chars=1000, context_file=None)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 1)
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 0)
            self.assertEqual(triage.cmd_run(args, self.repo.relai), 0)
        d = self.repo.relai / "work/discover/billed"
        error = json.loads((d / "errors.jsonl").read_text())
        self.assertEqual(error["cost_usd"], 0.123)
        self.assertEqual(error["usage"]["prompt_tokens"], 10)
        self.assertEqual(error["model"], "served")
        self.assertIn("$0.1230", output.getvalue())
        self.assertEqual(output.getvalue().count("$0.1430"), 2)
        self.assertEqual(len((d / "verdicts.jsonl").read_text().splitlines()), 1)

    def test_triage_run_resume_and_lanes(self):
        import subprocess, sys
        self.repo.write("relai/relai.toml", '[triage]\nprovider = "openrouter"\nmodel = "cheap"\n')
        self.repo.write("relai/wiki/risks/early-transfer.md", "# Transfers too early\nObservable failure: transfer.\n")
        self.repo.task("orders")
        lines = [json.dumps({"id": f"t{i}", "trace": [{"role": "user", "content": f"hello {i}"}]}) for i in range(4)]
        self.repo.write("traces.jsonl", "\n".join(lines) + "\n")
        triage = load("triage")
        verdicts = {
            "t0": {"outcome": "failure", "failure": "transferred", "risks": ["early-transfer"], "closest_test": "",
                   "human_questions": ["Should this refund require a transfer?",
                                       "Should the agent check delivery status first?"],
                   "weak_signals": [{"kind": "premature-escalation", "note": "n", "quote": "q"},
                                    {"kind": "skipped-check", "note": "n", "quote": "q"}], "intent": "Refund"},
            "t1": {"outcome": "success", "failure": "", "risks": [], "closest_test": "",
                   "weak_signals": [{"kind": "premature-escalation", "note": "n", "quote": "q"},
                                    {"kind": "skipped-check", "note": "n", "quote": "q"}], "intent": "refund"},
            "t2": {"outcome": "success", "failure": "", "risks": [], "closest_test": "orders", "weak_signals": [],
                   "intent": "order status"},
        }

        def fake(config, relai_dir, prompt, system, schema, name, response_metadata=None):
            tid = prompt.rsplit("Run ", 1)[1].split(":", 1)[0]
            if tid == "t3":
                raise RuntimeError("provider down")
            base = {"evidence": [], "requirements": [], "needs_human": False, "human_questions": []}
            self.assertIn("early-transfer", prompt)
            self.assertIn("orders:", prompt)
            return {**base, **verdicts[tid]}, "cheap", {"cost": 0.002}
        triage.judge.call_model_full = fake
        args = type("A", (), {"input": str(self.repo.root / "traces.jsonl"), "ingest": "t1", "limit": 0,
                              "concurrency": 2, "max_chars": 1000, "context_file": None})()
        self.assertEqual(triage.cmd_run(args, self.repo.relai), 1, "an error makes the run exit 1")
        d = self.repo.relai / "work" / "discover" / "t1"
        self.assertEqual(len((d / "verdicts.jsonl").read_text().splitlines()), 3)
        self.assertIn("provider down", (d / "errors.jsonl").read_text())
        verdicts_before = (d / "verdicts.jsonl").read_text()
        triage.judge.call_model_full = fake
        triage.cmd_run(args, self.repo.relai)
        self.assertEqual((d / "verdicts.jsonl").read_text(), verdicts_before)
        triage.cmd_report(type("A", (), {"ingest": "t1"})(), self.repo.relai)
        lanes = json.loads((d / "lanes.json").read_text())
        self.assertEqual([a["id"] for a in lanes["A"]], ["t0"])
        self.assertEqual(lanes["A"][0]["questions"], verdicts["t0"]["human_questions"])
        report = (d / "triage.md").read_text()
        question_rows = [line for line in report.splitlines() if line.startswith("| t0 |")]
        self.assertEqual(len(question_rows), 2)
        for row, question in zip(question_rows, verdicts["t0"]["human_questions"]):
            self.assertIn(f"| {question} |", row)
        self.assertEqual([b["intent"] for b in lanes["B"]], ["refund"])
        pair = lanes["C"]["co_occurring"][0]
        self.assertEqual(pair["traces"], 2)
        self.assertIn("signal:premature-escalation", pair["pair"])
        self.assertTrue((d / "triage.md").is_file())
        self.assertEqual(json.loads((d / "verdicts.jsonl").read_text().splitlines()[0])["cost_usd"], 0.002)

    def test_report_keeps_legacy_and_new_questions_when_an_ingest_resumes(self):
        triage = load("triage")
        rows = [
            {"id": "old", "outcome": "unclear", "human_question": "Is this refund allowed?"},
            {"id": "new", "outcome": "success", "needs_human": False,
             "human_questions": ["Should a receipt be required?", "May the agent offer store credit?"]},
            {"id": "failed", "outcome": "failure", "human_questions": []},
            {"id": "done", "outcome": "success", "human_question": ""},
        ]
        path = self.repo.write("relai/work/discover/mixed/verdicts.jsonl",
                               "\n".join(json.dumps(row) for row in rows) + "\n")
        saved = path.read_text()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(triage.cmd_report(SimpleNamespace(ingest="mixed"), self.repo.relai), 0)
        lanes = json.loads((path.parent / "lanes.json").read_text())
        questions = {row["id"]: row["questions"] for row in lanes["A"]}
        self.assertEqual(questions, {"old": [rows[0]["human_question"]],
                                     "new": rows[1]["human_questions"], "failed": []})
        report_rows = [line for line in (path.parent / "triage.md").read_text().splitlines()
                       if line.startswith(("| old |", "| new |", "| failed |"))]
        self.assertEqual(len(report_rows), 4)
        self.assertEqual(path.read_text(), saved, "reporting must not rewrite saved verdicts")


class SingleCallTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        shutil.copy(EXAMPLES / "single_call.py", self.repo.relai / "bin" / "single_call.py")
        self.spec = {
            "id": "wording",
            "expected": "runs the module tests",
            "feared": "submits at once",
            "context": {"messages": [{"role": "system", "content": "Run the tests before submitting."},
                                     {"role": "user", "content": "Fix the bug."}],
                        "settings": {"tools": "bash: run a command"}},
            "variants": [{"name": "incumbent"},
                         {"name": "rewording", "edits": [{"find": "Run the tests before submitting.",
                                                          "replace": "Before submitting, run the tests."}]},
                         {"name": "candidate", "edits": [{"append": {"role": "user", "content": "Check siblings."}},
                                                         {"find": "run a command", "replace": "run one command",
                                                          "in": "settings.tools"}]}],
            "samples": 2,
        }
        self.test_dir = self.repo.relai / "work" / "improve" / "single-call" / "wording"

    def tearDown(self) -> None:
        self.repo.close()

    def write_spec(self, spec: dict) -> Path:
        return self.repo.write("spec.json", json.dumps(spec))

    def fake_model(self, sent: list):
        def call(messages, settings, relai_dir):
            sent.append((messages, settings))
            text = f"reply {len(sent)}"
            return {"text": text, "message": {"role": "assistant", "content": text}, "cost_usd": 0.001}
        return call

    def run_spec(self, single_call, sent: list, overwrite: bool = False) -> int:
        args = SimpleNamespace(spec=str(self.write_spec(self.spec)), dry_run=False, overwrite=overwrite)
        with patch.object(single_call, "adapt_call_model", side_effect=self.fake_model(sent)), \
                contextlib.redirect_stdout(io.StringIO()):
            return single_call.cmd_run(args, self.repo.relai)

    def test_run_sends_each_variant_and_writes_a_blinded_copy_without_variant_names(self):
        single_call = load("single_call")
        sent = []
        self.assertEqual(self.run_spec(single_call, sent), 0)
        self.assertEqual(len(sent), 6)
        self.assertEqual(sent[0][0], self.spec["context"]["messages"])
        self.assertIn({"role": "system", "content": "Before submitting, run the tests."}, sent[2][0])
        self.assertEqual(sent[4][0][-1], {"role": "user", "content": "Check siblings."})
        self.assertEqual(sent[4][1], {"tools": "bash: run one command"})
        self.assertEqual(sent[0][1], {"tools": "bash: run a command"})
        rows = [json.loads(line) for line in (self.test_dir / "responses.jsonl").read_text().splitlines()]
        self.assertEqual([r["variant"] for r in rows], ["incumbent"] * 2 + ["rewording"] * 2 + ["candidate"] * 2)
        self.assertEqual(json.loads((self.test_dir / "spec.json").read_text()), self.spec)
        self.assertEqual(sorted(p.name for p in (self.test_dir / "blind").iterdir()), ["blinded.jsonl"])
        blinded = (self.test_dir / "blind" / "blinded.jsonl").read_text()
        for name in ("incumbent", "rewording", "candidate", "variant", "message"):
            self.assertNotIn(name, blinded)
        header, *samples = [json.loads(line) for line in blinded.splitlines()]
        self.assertEqual(header, {"expected": "runs the module tests", "feared": "submits at once"})
        self.assertEqual(sorted(r["id"] for r in samples), sorted(r["id"] for r in rows))
        self.assertEqual(json.loads((self.test_dir / "key.json").read_text()), {r["id"]: r["variant"] for r in rows})
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            self.run_spec(single_call, [])
        self.assertEqual(raised.exception.code, 2)
        self.assertEqual(self.run_spec(single_call, [], overwrite=True), 0)

    def test_why_asks_only_the_chosen_samples_in_a_branch_after_their_reply(self):
        single_call = load("single_call")
        self.assertEqual(self.run_spec(single_call, []), 0)
        rows = [json.loads(line) for line in (self.test_dir / "responses.jsonl").read_text().splitlines()]
        labels = self.repo.write("labels.json", json.dumps({r["id"]: ("feared" if r["variant"] == "candidate" else "expected")
                                                            for r in rows}))
        sent = []
        args = SimpleNamespace(test_dir=str(self.test_dir), question="Why X rather than Y?", ids=None,
                               labels=str(labels), label="feared", samples=2)
        with patch.object(single_call, "adapt_call_model", side_effect=self.fake_model(sent)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(single_call.cmd_why(args, self.repo.relai), 0)
        self.assertEqual(len(sent), 4)
        candidate = [r for r in rows if r["variant"] == "candidate"][0]
        self.assertEqual(sent[0][0][-3:], [{"role": "user", "content": "Check siblings."}, candidate["message"],
                                           {"role": "user", "content": "Why X rather than Y?"}])
        self.assertEqual(sent[0][1], {"tools": "bash: run one command"})
        answers = [json.loads(line) for line in (self.test_dir / "why.jsonl").read_text().splitlines()]
        self.assertEqual({a["variant"] for a in answers}, {"candidate"})
        self.assertEqual(len(answers), 4)
        both = SimpleNamespace(**{**vars(args), "ids": candidate["id"]})
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            single_call.cmd_why(both, self.repo.relai)
        self.assertEqual(raised.exception.code, 2)
        self.assertEqual(self.run_spec(single_call, [], overwrite=True), 0)
        self.assertFalse((self.test_dir / "why.jsonl").exists())

    def test_tally_joins_labels_to_variants_and_flags_missing_or_unknown_ids(self):
        test_dir = self.repo.root / "t"
        test_dir.mkdir()
        (test_dir / "key.json").write_text(json.dumps({"a": "incumbent", "b": "incumbent", "c": "candidate"}))
        labels = self.repo.write("labels.json", json.dumps({"a": "feared", "b": "expected", "c": "expected"}))
        out = self.repo.run("single_call.py", "tally", str(test_dir), "--labels", str(labels))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("variant\tn\texpected\tfeared", out.stdout)
        self.assertIn("incumbent\t2\t1 (50%)\t1 (50%)", out.stdout)
        self.assertIn("candidate\t1\t1 (100%)\t0 (0%)", out.stdout)
        labels.write_text(json.dumps({"a": "feared", "z": "expected"}))
        out = self.repo.run("single_call.py", "tally", str(test_dir), "--labels", str(labels))
        self.assertEqual(out.returncode, 1)
        self.assertIn("2 samples have no label", out.stderr)
        self.assertIn("unknown ids: z", out.stderr)

    def test_unadapted_parts_and_invalid_specs_stop_with_status_2_and_no_call(self):
        spec = dict(self.spec, context={"trajectory": "traj.json", "step": 3})
        out = self.repo.run("single_call.py", "run", str(self.write_spec(spec)))
        self.assertEqual(out.returncode, 2)
        self.assertIn("ADAPT: rebuild what the harness sends", out.stderr)
        out = self.repo.run("single_call.py", "run", str(self.write_spec(self.spec)))
        self.assertEqual(out.returncode, 2)
        self.assertIn("ADAPT: send one call", out.stderr)
        cases = {
            "no message contains 'absent'": dict(self.spec, variants=[{"name": "x", "edits": [{"find": "absent", "replace": "y"}]}]),
            "settings.tools does not contain": dict(self.spec, variants=[{"name": "x", "edits": [{"find": "absent", "replace": "y", "in": "settings.tools"}]}]),
            "unique name": dict(self.spec, variants=[{"name": "x"}, {"name": "x"}]),
            "id must be": dict(self.spec, id="../escape"),
            "samples must be": dict(self.spec, samples=True),
            "append needs": dict(self.spec, variants=[{"name": "x", "edits": [{"append": "text"}]}]),
            "in must be": dict(self.spec, variants=[{"name": "x", "edits": [{"find": "a", "replace": "b", "in": "settings."}]}]),
            "objects with a role": dict(self.spec, context={"messages": ["text"]}),
        }
        for expected, bad in cases.items():
            out = self.repo.run("single_call.py", "run", str(self.write_spec(bad)))
            self.assertEqual(out.returncode, 2, expected)
            self.assertIn(expected, out.stderr)
        self.repo.write("broken.json", "{")
        out = self.repo.run("single_call.py", "run", str(self.repo.root / "broken.json"))
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)

    def test_dry_run_prints_variants_and_the_call_count_without_a_call(self):
        out = self.repo.run("single_call.py", "run", str(self.write_spec(self.spec)), "--dry-run")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Before submitting, run the tests.", out.stdout)
        self.assertIn("Check siblings.", out.stdout)
        self.assertIn("6 calls (3 variants x 2 samples)", out.stdout)
        self.assertFalse(self.test_dir.exists())


class AnyProviderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.judge = load("judge")
        self.task = self.repo.task()
        self.ev = {"id": "explains", "type": "judge", "rubric": "tests/judge.md", "criterion": "c",
                   "min_score": 0.0, "max_score": 1.0}
        self.repo.write("relai/.env", "OPENROUTER_API_KEY=or-test-0123456789abcdef\nLLM_KEY=llm-test-0123456789\n")

    def tearDown(self) -> None:
        self.repo.close()

    def fake(self):
        calls = []

        def post(url, headers, body):
            calls.append((url, headers, body))
            return {"model": "served", "choices": [{"message": {"content": '{"score": 1, "feedback": "fine"}'}}]}
        self.judge.post = post
        return calls

    def test_openrouter_asks_for_cost_and_judge_records_it(self):
        calls = []
        self.judge.post = lambda url, headers, body: (calls.append(body) or {
            "model": "m", "usage": {"prompt_tokens": 10, "cost": 0.0123},
            "choices": [{"message": {"content": '{"score": 1, "feedback": "fine"}'}}]})
        traj = trajectory([{"source": "user", "message": "hi"}, {"source": "agent", "message": "ok"}])
        r = self.judge.judge_one({"provider": "openrouter", "model": "m"}, self.repo.relai, self.task, self.ev, traj, {})
        self.assertEqual(calls[0]["usage"], {"include": True})
        self.assertEqual(r["cost_usd"], 0.0123)

    def test_openrouter_and_compatible_urls_and_keys(self):
        calls = self.fake()
        traj = trajectory([{"source": "user", "message": "hi"}, {"source": "agent", "message": "ok"}])
        r = self.judge.judge_one({"provider": "openrouter", "model": "anthropic/claude-opus-5.5"},
                                 self.repo.relai, self.task, self.ev, traj, {})
        self.assertEqual(r["score"], 1)
        self.assertEqual(calls[0][0], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(calls[0][1]["authorization"], "Bearer or-test-0123456789abcdef")
        self.judge.judge_one({"provider": "openai-compatible", "model": "m", "base_url": "http://llm:4000/v1/",
                              "api_key_env": "LLM_KEY"}, self.repo.relai, self.task, self.ev, traj, {})
        self.assertEqual(calls[1][0], "http://llm:4000/v1/chat/completions")
        self.assertEqual(calls[1][1]["authorization"], "Bearer llm-test-0123456789")

    def test_compatible_json_object_response_format_for_servers_without_json_schema(self):
        calls = self.fake()
        traj = trajectory([{"source": "user", "message": "hi"}, {"source": "agent", "message": "ok"}])
        config = {"provider": "openai-compatible", "model": "m", "base_url": "http://llm:8081/v1",
                  "api_key_env": "LLM_KEY"}
        self.judge.judge_one(config, self.repo.relai, self.task, self.ev, traj, {})
        self.assertEqual(calls[0][2]["response_format"]["type"], "json_schema")
        r = self.judge.judge_one({**config, "response_format": "json_object"}, self.repo.relai, self.task,
                                 self.ev, traj, {})
        self.assertEqual(r["score"], 1)
        self.assertEqual(calls[1][2]["response_format"], {"type": "json_object", "schema": self.judge.SCHEMA})
        with self.assertRaises(SystemExit):
            self.judge.judge_one({**config, "response_format": "text"}, self.repo.relai, self.task, self.ev, traj, {})

    def test_replies_that_do_not_match_the_schema_record_an_error(self):
        traj = trajectory([{"source": "user", "message": "hi"}, {"source": "agent", "message": "ok"}])
        config = {"provider": "openai-compatible", "model": "m", "base_url": "http://llm:8081/v1",
                  "api_key_env": "LLM_KEY", "response_format": "json_object"}
        for content, problem in (('{"score": "high", "feedback": "x"}', "reply.score"),
                                 ('{"score": true, "feedback": "x"}', "reply.score"),
                                 ('{"score": 1}', "missing 'feedback'"),
                                 ('{"score": 1, "feedback": "x", "extra": 1}', "unexpected key 'extra'"),
                                 ('[1]', "reply is not of type object")):
            with self.subTest(content=content):
                self.judge.post = lambda url, headers, body: {"choices": [{"message": {"content": content}}]}
                r = self.judge.judge_one(config, self.repo.relai, self.task, self.ev, traj, {})
                self.assertNotIn("score", r)
                self.assertIn(problem, r["error"])
        triage = load("triage")
        nested = self.judge.schema_errors({"outcome": "maybe", "evidence": [{"quote": 1}]}, triage.SCHEMA)
        self.assertTrue(any("reply.outcome is not one of" in e for e in nested), nested)
        self.assertIn("reply.evidence[0].quote is not of type string", nested)

    def test_simulated_user_compatible_needs_base_url(self):
        launcher = load("launcher")
        seen = []
        launcher.post_json = lambda url, headers, body, timeout=300: (
            seen.append(url) or {"choices": [{"message": {"content": "hello"}}]})
        text, _ = launcher.simulated_user_turn({"instructions": "be a user", "model": "openrouter:openai/gpt-5.5"}, [], "k")
        self.assertEqual(text, "hello")
        self.assertEqual(seen[0], "https://openrouter.ai/api/v1/chat/completions")
        with self.assertRaises(RuntimeError):
            launcher.simulated_user_turn({"instructions": "u", "model": "compatible:m"}, [], "k")


if __name__ == "__main__":
    unittest.main()
