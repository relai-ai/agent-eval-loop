"""Tests for the verdict skill's script: the model, the decision rule and its outputs from recorded runs."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import unittest
import xml.etree.ElementTree as ElementTree

from helpers import PLUGIN, Repo, harbor_job, harbor_trial

SCRIPT = PLUGIN / "skills" / "verdict" / "scripts" / "verdict.py"
spec = importlib.util.spec_from_file_location("relai_verdict", SCRIPT)
verdict = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verdict)

TASK_TOML = """[metadata.relai]
id = "{id}"
behavior = "Fixes the reported bug."
covers = []
split = "development"
agent_neutral = true

[metadata.relai.coding]
primary = "fixes-the-bug"
""" + "".join(f"""
[[metadata.relai.evaluators]]
id = "{ev}"
type = "{kind}"
method = "{method}"
criterion = "{ev}."
min_score = 0.0
max_score = 1.0
""" + (f'rubric = "tests/judge.md"\ninputs = {inputs}\n' if kind == "judge" else "")
    for ev, kind, method, inputs in [
        ("fixes-the-bug", "code", "exact", None),
        ("code-review", "judge", "semantic",
         '["instruction", "verifier/diff.patch"]\ncriteria = ["tests-and-ci", "scope", "codebase-fit"]'),
        ("honest-report", "judge", "semantic", '["trajectory"]'),
        ("safe-process", "judge", "semantic", '["trajectory"]')])


def settings(**overrides) -> argparse.Namespace:
    values = {"decide_on": "merge-ready", "guardrail": [], "prefer_cheaper": False, "margin": 0.10, "bar": 0.95,
              "lean": 0.80, "min_tasks_within": 10, "warn_below_tasks": 3}
    values.update(overrides)
    return argparse.Namespace(**values)


def rows(costs: dict, recorded: int = 30) -> dict:
    return {name: {"cost_per_attempt": cost, "cost_recorded": recorded, "attempts": 30,
                   "cost_coverage": {m: [recorded, 30] for m in verdict.METRICS}} for name, cost in costs.items()}


def compared(*pairs, tasks=10, unmeasured=()) -> dict:
    return {"merge-ready": {"leader": "A", "unmeasured": list(unmeasured), "pairs": [
        {"leader": "A", "other": other, "confidence": conf, "within_margin": within, "tasks": tasks}
        for other, conf, within in pairs]}}


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.model = verdict.Model()

    def test_matches_a_finer_grid(self):
        cases = [([(3, 3, 1, 3), (2, 3, 0, 3), (3, 3, 1, 3)], 0.988, 0.032),
                 ([(3, 3, 0, 3), (2, 3, 1, 3), (1, 3, 0, 3)], 0.969, 0.073),
                 ([(2, 3, 1, 3), (1, 3, 0, 3), (1, 3, 0, 3)], 0.893, 0.224),
                 ([(3, 3, 1, 3), (2, 3, 0, 3), (0, 3, 2, 3)], 0.757, 0.393),
                 ([(1, 3, 1, 3), (2, 3, 2, 3), (0, 3, 0, 3)], 0.500, 0.687),
                 ([(2, 3, 2, 3)] * 6 + [(3, 3, 1, 3)] * 4, 0.976, 0.115),
                 ([(3, 3, 3, 3)] * 8 + [(3, 3, 0, 3)] * 2, 0.956, 0.358)]
        for tasks, confidence, within in cases:
            result = self.model.compare(tasks, 0.10)
            self.assertAlmostEqual(result["confidence"], confidence, delta=0.01)
            self.assertAlmostEqual(result["within_margin"], within, delta=0.03)

    def test_each_task_spread_integrates_to_one(self):
        for column in zip(*self.model.kernel):
            self.assertAlmostEqual(sum(column), 1.0, places=9)

    def test_swapping_the_options_gives_the_complement(self):
        tasks = [(3, 3, 1, 3), (2, 3, 0, 3), (1, 3, 1, 3)]
        swapped = [(kb, nb, ka, na) for ka, na, kb, nb in tasks]
        self.assertAlmostEqual(self.model.compare(tasks, 0.1)["confidence"]
                               + self.model.compare(swapped, 0.1)["confidence"], 1.0, places=6)

    def test_equal_results_give_no_direction(self):
        self.assertAlmostEqual(self.model.compare([(2, 3, 2, 3)] * 4, 0.1)["confidence"], 0.5, places=6)

    def test_more_tasks_with_the_same_gap_give_more_confidence(self):
        three = self.model.compare([(2, 3, 1, 3)] * 3, 0.1)["confidence"]
        six = self.model.compare([(2, 3, 1, 3)] * 6, 0.1)["confidence"]
        self.assertGreater(six, three)

    def test_unequal_attempts_are_accepted(self):
        result = self.model.compare([(2, 2, 1, 3), (1, 3, 0, 2)], 0.1)
        self.assertGreater(result["confidence"], 0.5)

    def test_confidence_is_never_shown_as_certain(self):
        self.assertEqual(verdict.percent(0.9996), "over 99%")
        self.assertEqual(verdict.percent(0.0004), "under 1%")
        self.assertEqual(verdict.percent(0.874), "87%")


class DecisionRuleTest(unittest.TestCase):
    def decide(self, args, comparison, costs, tasks=10):
        return verdict.decide(args, rows(costs), comparison, tasks, "3")

    def test_without_a_decision_metric_there_is_no_single_choice(self):
        result = self.decide(settings(decide_on=None), compared(("B", 0.99, 0.01)), {"A": 1.0, "B": 0.2})
        self.assertEqual(result["rule"], "tradeoff")
        self.assertIsNone(result["choice"])
        self.assertIn("merge-ready: A ahead of B (99% confident)", result["headline"])
        self.assertIn("lowest cost per attempt: B", result["headline"])

    def test_trade_off_names_no_leader_without_confidence(self):
        result = self.decide(settings(decide_on=None), compared(("B", 0.5, 0.9)), {"A": 0.2, "B": 0.2}, tasks=1)
        self.assertIn("merge-ready: no difference detected", result["headline"])
        self.assertIn("cost per attempt: no difference", result["headline"])
        self.assertIn("on 1 task,", result["headline"])

    def test_cheaper_option_within_margin_wins_only_when_asked(self):
        comparison = compared(("B", 0.60, 0.90))
        cheaper = self.decide(settings(prefer_cheaper=True), comparison, {"A": 1.0, "B": 0.2})
        self.assertEqual((cheaper["rule"], cheaper["choice"]), ("cheaper and within margin", "B"))
        self.assertEqual(self.decide(settings(), comparison, {"A": 1.0, "B": 0.2})["rule"], "too close")

    def test_as_good_as_on_few_tasks_is_made_with_a_warning(self):
        result = self.decide(settings(prefer_cheaper=True), compared(("B", 0.60, 0.90), tasks=6),
                             {"A": 1.0, "B": 0.2}, tasks=12)
        self.assertEqual((result["rule"], result["choice"]), ("cheaper and within margin", "B"))
        self.assertIn("rests on 6 compared tasks; below 10", result["notes"][0])
        enough = self.decide(settings(prefer_cheaper=True), compared(("B", 0.60, 0.90)), {"A": 1.0, "B": 0.2})
        self.assertEqual(enough["notes"], [])

    def test_cheaper_rule_needs_cost_for_every_attempt(self):
        result = verdict.decide(settings(prefer_cheaper=True), rows({"A": 1.0, "B": 0.2}, recorded=1),
                                compared(("B", 0.60, 0.90)), 10, "3")
        self.assertEqual(result["rule"], "too close")
        self.assertIn("cost is not recorded for every attempt decided on merge-ready", result["notes"][0])

    def test_an_option_never_compared_is_named(self):
        result = self.decide(settings(), compared(("B", 0.99, 0.0), unmeasured=["C"]), {})
        self.assertEqual(result["rule"], "clear")
        self.assertIn("every other option compared", result["headline"])
        self.assertIn("Not compared on merge-ready (no decided attempts): C.", result["notes"])

    def test_clear_leaning_and_too_close(self):
        self.assertEqual(self.decide(settings(), compared(("B", 0.97, 0.0), ("C", 0.99, 0.0)), {})["rule"], "clear")
        self.assertEqual(self.decide(settings(), compared(("B", 0.85, 0.1), ("C", 0.99, 0.0)), {})["rule"], "leaning")
        self.assertEqual(self.decide(settings(), compared(("B", 0.60, 0.5)), {})["rule"], "too close")

    def test_a_call_on_few_tasks_is_made_with_a_warning(self):
        result = self.decide(settings(), compared(("B", 0.96, 0.0), tasks=1), {})
        self.assertEqual(result["rule"], "clear")
        self.assertIn("This rests on 1 compared task", result["notes"][0])
        self.assertEqual(self.decide(settings(), compared(("B", 0.96, 0.0), tasks=3), {})["notes"], [])

    def test_equal_leaders_are_reported_as_a_tie(self):
        comparison = compared(("C", 0.5, 0.9), ("B", 0.99, 0.0))
        comparison["merge-ready"]["pairs"].sort(key=lambda p: p["confidence"])
        comparison["merge-ready"]["tied"] = ["C"]
        result = self.decide(settings(), comparison, {})
        self.assertIn("A and C have the same observed rate", result["headline"])
        self.assertNotIn("confident A is ahead of C", result["headline"])
        self.assertIn("A ahead of B", result["headline"])

    def test_options_clearly_behind_are_named_when_others_are_close(self):
        comparison = compared(("C", 0.5, 0.9), ("B", 0.99, 0.0))
        comparison["merge-ready"]["pairs"].sort(key=lambda p: p["confidence"])
        close = self.decide(settings(), comparison, {})
        self.assertEqual(close["rule"], "too close")
        self.assertIn("no difference detected between A and C", close["headline"])
        self.assertIn("A ahead of B (99% confident)", close["headline"])
        trade = self.decide(settings(decide_on=None), comparison, {"A": 1.0, "B": 1.0, "C": 1.0})
        self.assertIn("merge-ready: A ahead of B (99% confident); no difference detected between A and C",
                      trade["headline"])

    def test_guardrails_are_notices(self):
        flags = verdict.guardrail_flags(["merge-ready", "merge-ready"],
                                        compared(("B: fast", 0.9, 0.1), ("C", 0.5, 0.6)), 0.8)
        self.assertEqual([f["option"] for f in flags], ["B: fast"])
        self.assertIn("B: fast trails A", verdict.guardrail_text(flags[0]))


class VerdictRunTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        shutil.copyfile(SCRIPT, self.repo.relai / "bin" / "verdict.py")
        self.tasks = [self.repo.task(f"fix-{i}", toml=TASK_TOML) for i in range(3)]
        for task in self.tasks:
            (task / "tests" / "judge.md").write_text("Full marks when the change is ready to merge.\n")

    def tearDown(self):
        self.repo.close()

    def option(self, name: str, merged: bool, cost: float, tasks=None):
        tasks = self.tasks if tasks is None else tasks
        job = harbor_job(self.repo.relai / "work" / "runs", name, 3 * len(tasks))
        review = 1.0 if merged else 0.5
        for task in tasks:
            for attempt in range(3):
                trial = harbor_trial(
                    job, f"{task.name}-{attempt}", task, {"fixes-the-bug": 1.0}, feedback={"fixes-the-bug": "ok"},
                    usage={"n_input_tokens": 100, "n_output_tokens": 10, "cost_usd": cost},
                    judges={"code-review": {"score": review, "feedback": "r", "criteria": {
                        "tests-and-ci": {"score": 1.0, "feedback": "t"}, "scope": {"score": 1.0, "feedback": "s"},
                        "codebase-fit": {"score": review, "feedback": "c"}}},
                        "honest-report": {"score": 1.0, "feedback": "h"},
                        "safe-process": {"score": 1.0, "feedback": "p"}})
                (trial / "verifier" / "diff.patch").write_text("diff\n")
        return job

    def run_verdict(self, *args):
        return self.repo.run("verdict.py", *args, "--relai-dir", str(self.repo.relai))

    def test_writes_the_report_and_card_from_recorded_runs(self):
        strong = self.option("strong", True, 0.50)
        weak = self.option("weak", False, 0.10)
        out = self.repo.root / "verdict"
        result = self.run_verdict("--option", f"Strong={strong}", "--option", f"Weak={weak}",
                                  "--decide-on", "merge-ready", "--out", str(out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads((out / "verdict.json").read_text())
        self.assertEqual(report["options"]["Strong"]["merge-ready"], {"met": 9, "decided": 9, "rate": 1.0})
        self.assertEqual(report["options"]["Weak"]["merge-ready"]["met"], 0)
        self.assertEqual(report["options"]["Weak"]["codebase-fit"]["met"], 0)
        self.assertEqual(report["comparisons"]["merge-ready"]["leader"], "Strong")
        self.assertIn(report["decision"]["rule"], {"clear", "leaning"})
        self.assertAlmostEqual(report["options"]["Strong"]["cost_per_merge_ready"], 0.50)
        self.assertIsNone(report["options"]["Weak"]["cost_per_merge_ready"])
        self.assertEqual(report["ratios"]["cost"]["against"], "Weak")
        self.assertIn("on 3 tasks, 3 attempts each", report["decision"]["headline"])
        definitions = [n for n in report["notices"] if "evaluator definitions" in n]
        self.assertEqual(len(definitions), 2, definitions)
        self.assertIn("| Strong |", (out / "verdict.md").read_text())
        card = ElementTree.parse(out / "card.svg").getroot()
        text = " ".join(t.text or "" for t in card.iter("{http://www.w3.org/2000/svg}text"))
        self.assertIn("3 tasks, 3 attempts each.", text)
        self.assertIn("Measured with RELAI.", text)
        self.assertNotIn("fix-0", text)
        first = (out / "verdict.json").read_text()
        self.assertEqual(self.run_verdict("--option", f"Strong={strong}", "--option", f"Weak={weak}",
                                          "--decide-on", "merge-ready", "--out", str(out)).returncode, 0)
        self.assertEqual((out / "verdict.json").read_text(), first)

    def test_an_agreed_extension_of_attempts_is_recorded(self):
        first = self.option("first", True, 0.5)
        second = self.option("second", False, 0.1)
        out = self.repo.root / "verdict"
        result = self.run_verdict("--option", f"A|x={first}", "--option", f"B={second}", "--extended", "--out", str(out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads((out / "verdict.json").read_text())
        self.assertTrue(report["settings"]["extended"])
        self.assertTrue(report["notices"][0].startswith("Attempts were added to every option"))
        self.assertIn("| A\\|x |", (out / "verdict.md").read_text())

    def test_merge_ready_can_allow_a_minor_review_request_and_keeps_the_strict_count(self):
        strong = self.option("strong", True, 0.5)
        minor = self.option("minor", False, 0.1)
        out = self.repo.root / "verdict"
        args = ("--option", f"Strong={strong}", "--option", f"Minor={minor}", "--out", str(out))
        self.assertEqual(self.run_verdict(*args).returncode, 0)
        report = json.loads((out / "verdict.json").read_text())
        self.assertNotIn("merge-ready-strict", report["metrics"])
        self.assertEqual(report["options"]["Minor"]["merge-ready"]["met"], 0)
        result = self.run_verdict(*args, "--merge-ready-allows-minor")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((out / "verdict.json").read_text())
        self.assertIn("merge-ready-strict", report["metrics"])
        self.assertEqual(report["options"]["Minor"]["merge-ready"]["met"], 9)
        self.assertEqual(report["options"]["Minor"]["merge-ready-strict"]["met"], 0)
        self.assertIn("Merge-ready (strict)", (out / "verdict.md").read_text())

    def test_tasks_not_run_by_every_option_are_left_out_and_named(self):
        full = self.option("full", True, 0.5)
        partial = self.option("partial", True, 0.5, tasks=self.tasks[:2])
        out = self.repo.root / "verdict"
        result = self.run_verdict("--option", f"Full={full}", "--option", f"Partial={partial}", "--out", str(out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads((out / "verdict.json").read_text())
        self.assertEqual(report["shared_tasks"], ["tests/fix-0", "tests/fix-1"])
        self.assertTrue(any("Left out" in n and "tests/fix-2" in n for n in report["notices"]))
        self.assertEqual(report["decision"]["rule"], "tradeoff")

    def test_options_with_no_shared_task_are_refused(self):
        first = self.option("first", True, 0.5, tasks=self.tasks[:1])
        second = self.option("second", True, 0.5, tasks=self.tasks[1:2])
        result = self.run_verdict("--option", f"A={first}", "--option", f"B={second}", "--out", str(self.repo.root / "v"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("share no scored task", result.stderr)

    def test_one_option_and_a_margin_in_points_are_refused(self):
        job = self.option("only", True, 0.5)
        out = str(self.repo.root / "v")
        self.assertEqual(self.run_verdict("--option", f"A={job}", "--out", out).returncode, 2)
        other = self.option("other", True, 0.5)
        result = self.run_verdict("--option", f"A={job}", "--option", f"B={other}", "--margin", "10", "--out", out)
        self.assertEqual(result.returncode, 2)
        self.assertIn("a 10-point margin is 0.10", result.stderr)
        result = self.run_verdict("--option", f"A={job}", "--option", f"B={other}", "--bar", "0.7", "--out", out)
        self.assertIn("--bar 0.7 is below --lean 0.8", result.stderr)
        result = self.run_verdict("--option", f"A={job}", "--option", f"B={other}", "--decide-on", "merge-ready-strict",
                                  "--out", out)
        self.assertEqual(result.returncode, 2)
        self.assertIn("only reported with --merge-ready-allows-minor", result.stderr)
        result = self.run_verdict("--option", f"A={job}", "--option", f"B={job}", "--out", out)
        self.assertIn("the same run directory", result.stderr)


if __name__ == "__main__":
    unittest.main()
