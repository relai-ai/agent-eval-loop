"""Validate code evaluator output from offline files and live control previews."""

from __future__ import annotations

import json
import math

from _common import Report, declared_evaluators, normalized, on_level, score_levels


def verifier_object(raw: str, name: str, case: str, report: Report) -> dict:
    try:
        data = json.loads(raw)
    except ValueError as exc:
        report.error(f"{case}: cannot read {name} as JSON: {exc}")
        return {}
    if isinstance(data, dict):
        return data
    if name == "reward.json":
        report.error(f"{case}: reward.json must be an object of evaluator id to number")
    else:
        report.error(f"{case}: {name} must be a JSON object keyed by evaluator id")
    return {}


def validate_scores(config: dict, case: str, report: Report, rewards: dict, feedback: dict, errors: dict,
                    expected_errors: set[str] | None = None, error_hint: str = "") -> list[float]:
    expected_errors = expected_errors or set()
    evaluators = declared_evaluators(config)
    codes = [ev for ev in evaluators if ev.get("type") == "code"]
    code_ids = {ev["id"] for ev in codes}
    for ev_id in sorted(expected_errors - code_ids):
        report.error(f"{case}: expected error {ev_id!r} is not a declared code evaluator")
    for ev_id, error in errors.items():
        if ev_id in rewards:
            report.error(f"{case}: evaluator {ev_id} has both a score and an error")
        if not isinstance(error, str) or not error.strip():
            report.error(f"{case}: evaluator {ev_id} has no error message")
        if ev_id not in expected_errors:
            report.error(f"{case}: evaluator {ev_id} reported an unexpected error: {str(error)[-600:]}.{error_hint}")
    scores = []
    for ev in codes:
        ev_id, low, high = ev["id"], ev.get("min_score", 0.0), ev.get("max_score", 1.0)
        if ev_id in expected_errors:
            if ev_id not in errors:
                report.error(f"{case}: evaluator {ev_id} did not report its expected error")
            continue
        if ev_id in errors:
            continue
        value = rewards.get(ev_id)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            report.error(f"{case}: reward.json has no numeric score for declared evaluator {ev_id}")
            continue
        if not low <= value <= high:
            report.error(f"{case}: evaluator {ev_id} scored {value}, outside [{low}, {high}]")
        elif not on_level(value, score_levels(ev)):
            report.error(f"{case}: evaluator {ev_id} scored {value}, not one of its levels {score_levels(ev)}")
        message = feedback.get(ev_id)
        if not isinstance(message, str) or not message.strip():
            report.error(f"{case}: feedback.json has no feedback for evaluator {ev_id}")
        scores.append(normalized(value, low, high))
    declared = {ev["id"] for ev in evaluators}
    for key in rewards:
        if key not in declared:
            report.warn(f"{case}: reward.json key {key!r} is not a declared evaluator")
    return scores
