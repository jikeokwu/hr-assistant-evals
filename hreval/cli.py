"""Command line entry point: python3 -m hreval <command>."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import dataset, regression, report, runner
from .judge import LlmJudge, RuleJudge
from .prompts import CONFIGS
from .scorer import check_answer
from .systems import make_model

EXIT_OK, EXIT_REGRESSION, EXIT_USAGE = 0, 1, 2


def make_judge(spec: str):
    return RuleJudge() if spec == "rule" else LlmJudge(make_model(spec))


def _load(args):
    items = dataset.load(args.data)
    problems = dataset.validate(items)
    if problems:
        raise dataset.DatasetError("; ".join(problems))
    return items


def cmd_validate(args) -> int:
    items = dataset.load(args.data)
    problems = dataset.validate(items)
    for problem in problems:
        print("PROBLEM", problem)
    counts = {}
    for item in items:
        counts[item.type] = counts.get(item.type, 0) + 1
    print(f"{len(items)} questions: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    # Known-good and known-bad answers through the deterministic layer.
    oracle = sum(check_answer(i, i.expected_answer)["passed"] for i in items)
    decline = sum(check_answer(i, "I do not know.")["passed"] for i in items)
    empty = sum(check_answer(i, "")["passed"] for i in items)
    print(f"deterministic layer: reference answers pass {oracle}/{len(items)}, "
          f"'I do not know.' passes {decline}/{len(items)}, empty answers pass {empty}/{len(items)}")
    return EXIT_USAGE if problems else EXIT_OK


def cmd_answer(args) -> int:
    items = _load(args)
    if args.limit:
        items = items[: args.limit]
    stats = runner.run_answers(
        items, make_model(args.model), args.run, configs=args.configs,
        concurrency=args.concurrency, dataset_sha256=dataset.sha256(args.data),
    )
    print(json.dumps(stats))
    return EXIT_OK


def cmd_judge(args) -> int:
    stats = runner.run_judging(_load(args), make_judge(args.judge), args.run, concurrency=args.concurrency)
    print(json.dumps(stats))
    return EXIT_OK


def cmd_score(args) -> int:
    summary = runner.score_run(_load(args), args.run)
    for cfg, c in summary["configs"].items():
        print(f"{cfg}: {report.cell(c['passed'], c['n'])}")
    return EXIT_OK


def cmd_report(args) -> int:
    print(json.dumps(report.write_report(args.run, args.out)))
    return EXIT_OK


def cmd_run(args) -> int:
    for step in (cmd_answer, cmd_judge, cmd_score, cmd_report):
        step(args)
    return EXIT_OK


def cmd_sample(args) -> int:
    """Print the fixed hand-label sample: the answers, without any score."""
    items = {item.id: item for item in _load(args)}
    answers = {(r["id"], r["config"]): r for r in runner.read_jsonl(Path(args.run) / "answers.jsonl")}
    for item_id, cfg in runner.hand_label_sample(list(items.values())):
        answer = answers.get((item_id, cfg))
        if answer is None:
            continue
        item = items[item_id]
        print(f"=== {item_id} | {cfg} | {item.type}\nQ: {item.question}\n"
              f"EXPECTED: {item.expected_answer}\nANSWER: {answer['answer']}\n")
    return EXIT_OK


def cmd_baseline(args) -> int:
    summary = json.loads((Path(args.run) / "summary.json").read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    runner.write_json(out, regression.make_baseline(summary))
    print(f"baseline written to {out}")
    return EXIT_OK


def cmd_check(args) -> int:
    summary = json.loads((Path(args.run) / "summary.json").read_text(encoding="utf-8"))
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    outcome = regression.compare(summary, baseline, tolerance=args.tolerance,
                                 allow_dataset_change=args.allow_dataset_change)
    for note in outcome["notes"]:
        print("note:", note)
    for problem in outcome["problems"]:
        print("REGRESSION:", problem)
    print("check passed" if outcome["ok"] else "check failed")
    return EXIT_OK if outcome["ok"] else EXIT_REGRESSION


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hreval", description=__doc__)
    parser.add_argument("--data", default=None, help="path to the evaluation set (default: data/questions.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(func=func)
        return p

    add("validate", cmd_validate, "check the evaluation set against its own sources")

    def model_args(p):
        p.add_argument("--run", required=True, help="run folder")
        p.add_argument("--model", required=True, help="fake | cmd:<command> | claude-cli:<model> | anthropic:<model>")
        p.add_argument("--configs", nargs="+", default=list(CONFIGS), choices=CONFIGS)
        p.add_argument("--concurrency", type=int, default=3)
        p.add_argument("--limit", type=int, default=0, help="only the first N questions")

    def judge_args(p):
        p.add_argument("--judge", required=True, help="rule | cmd:<command> | claude-cli:<model> | anthropic:<model>")

    model_args(add("answer", cmd_answer, "send the questions to the system under test"))
    p = add("judge", cmd_judge, "grade the stored answers with the LLM judge")
    p.add_argument("--run", required=True)
    p.add_argument("--concurrency", type=int, default=3)
    judge_args(p)
    add("score", cmd_score, "apply both layers and write results.jsonl and summary.json").add_argument("--run", required=True)
    p = add("report", cmd_report, "write report.md and failures.md")
    p.add_argument("--run", required=True)
    p.add_argument("--out", default="report")
    p = add("run", cmd_run, "answer, judge, score and report in one command")
    model_args(p)
    judge_args(p)
    p.add_argument("--out", default="report")
    add("sample", cmd_sample, "print the answers to label by hand").add_argument("--run", required=True)
    p = add("baseline", cmd_baseline, "store a run as the baseline")
    p.add_argument("--run", required=True)
    p.add_argument("--out", default="baseline/baseline.json")
    p = add("check", cmd_check, "exit 1 when the pass rate is below the baseline")
    p.add_argument("--run", required=True)
    p.add_argument("--baseline", default="baseline/baseline.json")
    p.add_argument("--tolerance", type=float, default=0.0, help="accepted drop, as a fraction (0.05 = 5 points)")
    p.add_argument("--allow-dataset-change", action="store_true")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (dataset.DatasetError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
