"""Write the Markdown report and the failure examples from a scored run."""

from __future__ import annotations

import json
import math
from pathlib import Path

from .dataset import TYPES
from .runner import read_jsonl

KIND_TEXT = {
    "abstained": "said it did not know, when the source answers the question",
    "wrong_or_incomplete": "gave a wrong or incomplete answer",
    "answered_unanswerable": "did not decline cleanly when the source has no answer",
}


def wilson(passed: int, n: int, z: float = 1.96):
    """95% Wilson score interval for a pass rate."""
    if n == 0:
        return None
    p = passed / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, center - half), min(1.0, center + half)


def sign_test(first_only: int, second_only: int):
    """Two-sided exact sign test on the questions whose outcome changed.

    The two configurations answer the same questions, so the comparison is
    paired. Returns the p-value, or None when no question changed.
    """
    n = first_only + second_only
    if n == 0:
        return None
    tail = sum(math.comb(n, i) for i in range(min(first_only, second_only) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def pct(passed: int, n: int) -> str:
    return "n/a" if not n else f"{100 * passed / n:.1f}%"


def cell(passed: int, n: int) -> str:
    return "n/a" if not n else f"{passed}/{n} ({pct(passed, n)})"


def _interval(passed: int, n: int) -> str:
    bounds = wilson(passed, n)
    return "n/a" if bounds is None else f"{100 * bounds[0]:.0f}% to {100 * bounds[1]:.0f}%"


def _one_line(text: str, limit: int = 160) -> str:
    flat = " ".join(str(text).split()).replace("|", "/")
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def _quote(text: str) -> str:
    return "\n".join("> " + line for line in str(text).strip().splitlines())


def build_report(summary: dict, results: list, meta: dict) -> str:
    configs = list(summary["configs"])
    lines = [f"# Evaluation report: {summary['run']}", ""]
    expected = summary["n_items"] * len(configs)
    lines += [
        f"- Scored at: {summary.get('scored_at', 'unknown')}",
        f"- System under test: `{meta.get('system_under_test', 'unknown')}`, "
        f"served by {', '.join(summary['models']['system_under_test']) or 'unknown'}",
        f"- Judge: `{meta.get('judge', 'unknown')}`, served by {', '.join(summary['models']['judge']) or 'unknown'}",
        f"- Evaluation set: {summary['n_items']} questions, sha256 `{summary['dataset_sha256'][:12]}`",
        f"- Answers scored: {len(results)} of {expected}. "
        f"Not answered: {len(summary['unanswered'])}. Answered but not judged: {len(summary['unjudged'])}.",
        f"- Passing rule: {summary['metric']}.",
        "",
    ]
    if summary["unanswered"] or summary["unjudged"]:
        missing = [f"{m['id']} ({m['config']})" for m in summary["unanswered"] + summary["unjudged"]]
        lines += ["Calls that failed are not scored and are not counted as wrong answers: "
                  + ", ".join(missing) + ".", ""]

    lines += ["## Pass rate per configuration", "",
              "| Configuration | Scored | Pass (both layers) | 95% interval | Deterministic layer | Judge layer |",
              "|---|---|---|---|---|---|"]
    for cfg in configs:
        c = summary["configs"][cfg]
        lines.append(f"| {cfg} | {c['n']} | {cell(c['passed'], c['n'])} | {_interval(c['passed'], c['n'])} "
                     f"| {cell(c['deterministic_passed'], c['n'])} | {cell(c['judge_passed'], c['n'])} |")
    lines += ["", "The interval is a Wilson score interval from one run. It shows how wide "
              "the uncertainty is with this many questions.", ""]

    lines += ["## Pass rate per question type", "",
              "| Question type | " + " | ".join(configs) + " |", "|---|" + "---|" * len(configs)]
    for qtype in TYPES:
        cells = []
        for cfg in configs:
            t = summary["configs"][cfg]["by_type"].get(qtype, {"n": 0, "passed": 0})
            cells.append(cell(t["passed"], t["n"]))
        lines.append(f"| {qtype} | " + " | ".join(cells) + " |")
    lines.append("")

    if len(configs) == 2:
        first, second = configs
        a, b = set(summary["configs"][first]["passed_ids"]), set(summary["configs"][second]["passed_ids"])
        scored_a = {r["id"] for r in results if r["config"] == first}
        scored_b = {r["id"] for r in results if r["config"] == second}
        both = sorted(scored_a & scored_b)
        groups = [
            (f"Fail with {first}, pass with {second}", [i for i in both if i not in a and i in b]),
            (f"Pass with {first}, fail with {second}", [i for i in both if i in a and i not in b]),
            ("Pass with both", [i for i in both if i in a and i in b]),
            ("Fail with both", [i for i in both if i not in a and i not in b]),
        ]
        lines += [f"## What changed between {first} and {second}", "",
                  "| Outcome | Questions | Ids |", "|---|---|---|"]
        for label, ids in groups:
            lines.append(f"| {label} | {len(ids)} | {', '.join(ids) or '-'} |")
        gained, lost = len(groups[0][1]), len(groups[1][1])
        p_value = sign_test(gained, lost)
        if p_value is not None:
            lines += ["", f"The two configurations answer the same questions, so the comparison is paired. "
                      f"Exact two-sided sign test on the {gained + lost} questions that changed "
                      f"({gained} against {lost}): p = {p_value:.3f}."]
        lines.append("")

    lines += ["## Failure kinds", "", "| Kind | " + " | ".join(configs) + " |",
              "|---|" + "---|" * len(configs)]
    for kind, text in KIND_TEXT.items():
        counts = [str(summary["configs"][cfg]["failure_kinds"].get(kind, 0)) for cfg in configs]
        lines.append(f"| {text} | " + " | ".join(counts) + " |")
    lines += ["", "The kind comes from the deterministic layer. The failure examples file has "
              "every failed answer with the judge's reason.", ""]

    by_key = {(r["id"], r["config"]): r for r in results}
    lines += ["## Where the two layers disagree", ""]
    if summary["layer_disagreements"]:
        lines += ["| Question | Configuration | Deterministic | Judge score | Judge reason |", "|---|---|---|---|---|"]
        for d in summary["layer_disagreements"]:
            row = by_key[(d["id"], d["config"])]
            lines.append(f"| {d['id']} | {d['config']} | {'pass' if d['deterministic'] else 'fail'} "
                         f"| {d['judge_score']} | {_one_line(row['judge']['reason'])} |")
        lines += ["", "An answer must pass both layers, so each row above counts as a failure.", ""]
    else:
        lines += ["The layers agree on every scored answer.", ""]

    check = summary["judge_vs_hand_labels"]
    det_check = summary["deterministic_vs_hand_labels"]
    lines += ["## Judge check against hand labels", ""]
    if check["n"]:
        kappa = "n/a" if check["kappa"] is None else f"{check['kappa']:.2f}"
        det_kappa = "n/a" if det_check["kappa"] is None else f"{det_check['kappa']:.2f}"
        lines += [
            f"- Hand-labeled answers: {check['n']} (every third question, in every configuration)",
            f"- Judge agrees with the hand label on {cell(check['agree'], check['n'])}; Cohen's kappa {kappa}",
            f"- Both pass: {check['both_pass']}. Both fail: {check['both_fail']}. "
            f"Hand pass, judge fail: {check['hand_pass_judge_fail']}. "
            f"Hand fail, judge pass: {check['hand_fail_judge_pass']}.",
            f"- Deterministic layer agrees with the hand label on {cell(det_check['agree'], det_check['n'])}; "
            f"Cohen's kappa {det_kappa}",
        ]
        for d in check["disagreements"]:
            row = by_key[(d["id"], d["config"])]
            lines.append(f"- Disagreement: {d['id']} ({d['config']}) hand label {d['hand_label']}, "
                         f"judge score {d['judge_score']}: {_one_line(row['judge']['reason'])}")
        lines.append("")
    else:
        lines += ["No hand labels were found for this run, so the judge is unmeasured.", ""]

    usage = summary.get("usage") or {}
    lines += [
        "## Calls", "",
        f"- Answer calls stored: {usage.get('answer_calls', 0)}. Judge calls stored: {usage.get('judge_calls', 0)}.",
        f"- Rows in the error log: {summary.get('error_log_rows', 0)}.",
        f"- Mean answer latency: {usage.get('answer_latency_s_mean')} s.",
        f"- Cost reported by the model client: answers ${usage.get('answer_cost_usd', 0)}, "
        f"judge ${usage.get('judge_cost_usd', 0)}.",
        "",
    ]
    return "\n".join(lines)


def build_failures(summary: dict, results: list) -> str:
    failed = [r for r in results if not r["passed"]]
    lines = [f"# Failure examples: {summary['run']}", "",
             f"{len(failed)} of {len(results)} scored answers failed. Each entry shows the answer as the "
             "model wrote it, the deterministic verdict and the judge's reason.", ""]
    for row in failed:
        det = row["deterministic"]
        lines += [
            f"## {row['id']} · {row['type']} · {row['config']}", "",
            f"**Question.** {row['question']}", "",
            f"**Expected.** {row['expected_answer']}", "",
            "**Answer.**", "", _quote(row["answer"]), "",
            f"**Deterministic layer.** {'pass' if det['passed'] else 'fail'}: {det['why']}", "",
            f"**Judge.** score {row['judge']['score']}: {row['judge']['reason']}", "",
            f"**Failure kind.** {KIND_TEXT.get(row['failure_kind'], row['failure_kind'])}", "",
            "**Source.** " + ", ".join(row["sources"]), "",
        ]
    return "\n".join(lines)


def write_report(run_dir, out_dir) -> dict:
    run_dir, out_dir = Path(run_dir), Path(out_dir)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    results = read_jsonl(run_dir / "results.jsonl")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text(build_report(summary, results, meta), encoding="utf-8")
    (out_dir / "failures.md").write_text(build_failures(summary, results), encoding="utf-8")
    return {"report": str(out_dir / "report.md"), "failures": str(out_dir / "failures.md")}
