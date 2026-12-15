#!/usr/bin/env python3
"""Single-call tests: send one model call per sample under several instruction variants, label a
blinded copy of the responses, tally the labels and ask the model why it chose as it did.
Standard library only.

  python3 relai/bin/single_call.py run <spec.json> [--dry-run] [--overwrite]
  python3 relai/bin/single_call.py tally <test dir> --labels <labels.json>
  python3 relai/bin/single_call.py why <test dir> --question TEXT (--ids ID,... | --labels FILE --label L) [--samples N]

A skeleton to adapt, not a working client. Two functions stop with an "ADAPT:" message until you
write them: adapt_build_context (rebuild what the harness sends at a decision point of a recorded
development trajectory) and adapt_call_model (one call through the project's runner or model
wrapper, which reads credentials itself and records spend). A spec that gives "messages" inline (a
constructed context) needs only adapt_call_model. why_branch works for replies in plain text;
adapt it when the decision is a tool call, because most model APIs require a tool result after a
tool call. Everything else is generic.

Spec (JSON):
  {"id": "review-wording",
   "expected": "the decision you want", "feared": "the decision you are trying to prevent",
   "context": {"trajectory": "<path>", "step": 12} or {"messages": [...], "settings": {...}},
   "variants": [{"name": "incumbent"},
                {"name": "rewording", "edits": [{"find": "old text", "replace": "new text"}]},
                {"name": "candidate", "edits": [{"append": {"role": "user", "content": "..."}}]}],
   "samples": 4}

Messages are objects with a role and, for find edits, string content. An edit with "find" replaces
the first occurrence in the first message whose content contains it, or with "in":
"settings.<key>" in that top-level string setting (for example a system prompt the call sends
outside the messages); it fails when the text is absent. An edit with "append" adds a message
after the context.

run writes relai/work/improve/single-call/<id>/: spec.json, variants.json (each variant's messages
and settings), responses.jsonl (one line per sample as it finishes: variant, response, cost),
key.json (id to variant) and blind/blinded.jsonl (the wanted and feared decisions, then the
responses shuffled under random ids with no variant names). Give a labeler only the blind/ folder.
Labels are a JSON object {"<id>": "<label>"}, for example expected, feared or other. tally prints
the rate of each label per variant; why branches after chosen samples, asks the question several
times and appends the answers to why.jsonl. --dry-run prints each variant's messages and the
number of calls without calling the model. Exit status: 0 done, 1 labels missing or unknown, 2 a
usage error or a part not yet adapted; errors raised by the adapted functions propagate.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import re
import secrets
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import relai_root

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def adapt_build_context(source: dict, relai_dir: Path) -> dict:
    """Return {"messages": [...], "settings": {...}} exactly as the harness sends them at the step."""
    raise NotImplementedError(
        "ADAPT: rebuild what the harness sends at source['step'] of the recorded development "
        "trajectory source['trajectory']: its system and task prompts, the history up to that step, "
        "tool definitions and model settings. A context that misses any of these tests wording only.")


def adapt_call_model(messages: list[dict], settings: dict, relai_dir: Path) -> dict:
    """Return {"text": str, "message": dict, "cost_usd": float | None} for one call.

    "text" is what a labeler reads: the reply's text plus a readable form of any tool call, so a
    decision made through a tool is visible. "message" is the assistant message as the API returned
    it, in the same form as the input messages.
    """
    raise NotImplementedError(
        "ADAPT: send one call through the project's runner or model wrapper with the harness's "
        "settings; it reads credentials itself and records spend where the improvement agreement "
        "expects it.")


def why_branch(messages: list[dict], reply_message: dict, question: str) -> list[dict]:
    """The context for a why question: the sample's context, its reply, then the question."""
    return messages + [reply_message, {"role": "user", "content": question}]


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(2)


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        fail(f"{path}: {error}")


def positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def edit_problem(edit) -> str | None:
    if not isinstance(edit, dict):
        return "an edit must be an object"
    if "append" in edit:
        message = edit["append"]
        if not (isinstance(message, dict) and isinstance(message.get("role"), str)):
            return "append needs a message with a role"
        return None
    if not (isinstance(edit.get("find"), str) and edit["find"] and isinstance(edit.get("replace"), str)):
        return "an edit needs a non-empty find and a replace, or append"
    target = edit.get("in", "messages")
    if target != "messages" and not (isinstance(target, str) and target.startswith("settings.") and target[9:]):
        return 'in must be "messages" or "settings.<key>"'
    return None


def load_spec(path: Path) -> dict:
    spec = read_json(path)
    if not isinstance(spec, dict):
        fail(f"{path}: the spec must be a JSON object")
    problems = []
    if not ID_RE.match(str(spec.get("id", ""))):
        problems.append("id must be letters, digits, dot, dash or underscore, starting with a letter or digit")
    context = spec.get("context")
    if not (isinstance(context, dict) and ("messages" in context or "trajectory" in context)):
        problems.append("context needs messages or a trajectory")
    elif "messages" in context and not (isinstance(context["messages"], list) and all(
            isinstance(m, dict) and isinstance(m.get("role"), str) for m in context["messages"])):
        problems.append("context messages must be a list of objects with a role")
    variants = spec.get("variants")
    if not isinstance(variants, list) or not variants:
        problems.append("variants must be a non-empty list")
    else:
        names = [v.get("name") if isinstance(v, dict) else None for v in variants]
        if not all(isinstance(n, str) and n for n in names) or len(set(names)) != len(names):
            problems.append("each variant needs a unique name")
        for variant in variants:
            edits = variant.get("edits", []) if isinstance(variant, dict) else []
            if not isinstance(edits, list):
                problems.append(f"variant {variant.get('name')}: edits must be a list")
                continue
            problems += [f"variant {variant.get('name')}: {p}" for p in map(edit_problem, edits) if p]
    if not positive_int(spec.get("samples", 1)):
        problems.append("samples must be a positive integer")
    if problems:
        fail(f"{path}: " + "; ".join(problems))
    return spec


def base_context(spec: dict, relai_dir: Path) -> dict:
    source = spec["context"]
    if "messages" in source:
        return {"messages": source["messages"], "settings": source.get("settings", {})}
    return adapt_build_context(source, relai_dir)


def apply_edits(context: dict, edits: list[dict], variant: str) -> dict:
    messages, settings = copy.deepcopy(context["messages"]), copy.deepcopy(context["settings"])
    for edit in edits:
        if "append" in edit:
            messages.append(copy.deepcopy(edit["append"]))
            continue
        find, replace, target = edit["find"], edit["replace"], edit.get("in", "messages")
        if target == "messages":
            for message in messages:
                content = message.get("content")
                if isinstance(content, str) and find in content:
                    message["content"] = content.replace(find, replace, 1)
                    break
            else:
                fail(f"variant {variant}: no message contains {find[:60]!r}")
        else:
            key = target.split(".", 1)[1]
            value = settings.get(key)
            if not (isinstance(value, str) and find in value):
                fail(f"variant {variant}: settings.{key} does not contain {find[:60]!r}")
            settings[key] = value.replace(find, replace, 1)
    return {"messages": messages, "settings": settings}


def total_cost(values: list) -> float | None:
    return None if any(v is None for v in values) else sum(values)


def spend_line(values: list) -> str:
    total = total_cost(values)
    return f"${total:.4f}" if total is not None else "unknown (a call reported no cost)"


def cmd_run(args, relai_dir: Path) -> int:
    spec = load_spec(Path(args.spec))
    context = base_context(spec, relai_dir)
    variants = {v["name"]: apply_edits(context, v.get("edits", []), v["name"]) for v in spec["variants"]}
    samples = spec.get("samples", 1)
    if args.dry_run:
        for name, built in variants.items():
            print(json.dumps({"variant": name, **built}, indent=2))
        print(f"{len(variants) * samples} calls ({len(variants)} variants x {samples} samples)")
        return 0
    out = relai_dir / "work" / "improve" / "single-call" / spec["id"]
    if out.exists():
        if not args.overwrite:
            fail(f"{out} exists; choose a new id, or pass --overwrite to replace it and any labels made for it")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "spec.json").write_text(json.dumps(spec, indent=2) + "\n")
    (out / "variants.json").write_text(json.dumps(variants, indent=2) + "\n")
    rows = []
    with (out / "responses.jsonl").open("w") as handle:
        for name, built in variants.items():
            for sample in range(samples):
                reply = adapt_call_model(built["messages"], built["settings"], relai_dir)
                row = {"id": secrets.token_hex(4), "variant": name, "sample": sample, "response": reply["text"],
                       "message": reply.get("message") or {"role": "assistant", "content": reply["text"]},
                       "cost_usd": reply.get("cost_usd")}
                handle.write(json.dumps(row) + "\n")
                handle.flush()
                rows.append(row)
    (out / "key.json").write_text(json.dumps({r["id"]: r["variant"] for r in rows}, indent=2) + "\n")
    blinded = [{"id": r["id"], "response": r["response"]} for r in rows]
    random.SystemRandom().shuffle(blinded)
    (out / "blind").mkdir(exist_ok=True)
    with (out / "blind" / "blinded.jsonl").open("w") as handle:
        handle.write(json.dumps({"expected": spec.get("expected"), "feared": spec.get("feared")}) + "\n")
        for row in blinded:
            handle.write(json.dumps(row) + "\n")
    print(f"{len(rows)} samples written to {out}; spend {spend_line([r['cost_usd'] for r in rows])}")
    return 0


def read_labels(path: str, key: dict) -> tuple[dict, list[str], list[str]]:
    labels = read_json(Path(path))
    if not isinstance(labels, dict):
        fail(f"{path}: labels must be a JSON object of id to label")
    return labels, sorted(set(key) - set(labels)), sorted(set(labels) - set(key))


def cmd_tally(args) -> int:
    test_dir = Path(args.test_dir)
    key = read_json(test_dir / "key.json")
    labels, missing, unknown = read_labels(args.labels, key)
    counts: dict[str, Counter] = {}
    for sample_id, variant in key.items():
        if sample_id in labels:
            counts.setdefault(variant, Counter())[labels[sample_id]] += 1
    names = sorted({label for c in counts.values() for label in c})
    print("variant\tn\t" + "\t".join(names))
    for variant in dict.fromkeys(key.values()):
        c = counts.get(variant, Counter())
        n = sum(c.values())
        print(f"{variant}\t{n}\t" + "\t".join(f"{c[label]} ({c[label] / n:.0%})" if n else "0" for label in names))
    if missing:
        print(f"{len(missing)} samples have no label", file=sys.stderr)
    if unknown:
        print(f"labels for unknown ids: {', '.join(unknown)}", file=sys.stderr)
    return 1 if missing or unknown else 0


def cmd_why(args, relai_dir: Path) -> int:
    test_dir = Path(args.test_dir)
    variants = read_json(test_dir / "variants.json")
    try:
        rows = {row["id"]: row for row in map(json.loads, (test_dir / "responses.jsonl").read_text().splitlines())}
    except (OSError, json.JSONDecodeError, KeyError) as error:
        fail(f"{test_dir / 'responses.jsonl'}: {error}")
    if args.ids and not (args.labels or args.label):
        chosen = [i.strip() for i in args.ids.split(",") if i.strip()]
    elif args.labels and args.label and not args.ids:
        labels, _, _ = read_labels(args.labels, rows)
        chosen = [i for i in rows if labels.get(i) == args.label]
    else:
        fail("give either --ids, or --labels with --label")
    unknown = [i for i in chosen if i not in rows]
    if unknown or not chosen:
        fail(f"no such samples: {', '.join(unknown)}" if unknown else "no samples chosen")
    if not positive_int(args.samples):
        fail("--samples must be a positive integer")
    costs = []
    with (test_dir / "why.jsonl").open("a") as handle:
        for sample_id in chosen:
            row = rows[sample_id]
            built = variants[row["variant"]]
            branch = why_branch(built["messages"], row["message"], args.question)
            for _ in range(args.samples):
                answer = adapt_call_model(branch, built["settings"], relai_dir)
                costs.append(answer.get("cost_usd"))
                handle.write(json.dumps({"id": sample_id, "variant": row["variant"], "question": args.question,
                                         "answer": answer["text"], "cost_usd": answer.get("cost_usd")}) + "\n")
                handle.flush()
    print(f"{len(costs)} answers appended to {test_dir / 'why.jsonl'}; spend {spend_line(costs)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--relai-dir")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("spec")
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--overwrite", action="store_true")
    tally = sub.add_parser("tally")
    tally.add_argument("test_dir")
    tally.add_argument("--labels", required=True)
    why = sub.add_parser("why")
    why.add_argument("test_dir")
    why.add_argument("--question", required=True)
    why.add_argument("--ids")
    why.add_argument("--labels")
    why.add_argument("--label")
    why.add_argument("--samples", type=int, default=3)
    args = parser.parse_args()
    try:
        if args.command == "tally":
            return cmd_tally(args)
        if args.command == "why":
            return cmd_why(args, relai_root(args.relai_dir))
        return cmd_run(args, relai_root(args.relai_dir))
    except NotImplementedError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
