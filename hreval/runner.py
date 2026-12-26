"""Run the stages: answer, judge, score. Each stage writes files in a run folder.

    meta.json         what ran: models, dataset hash, prompts
    answers.jsonl     one row per (question, configuration) that produced an answer
    judgments.jsonl   one row per answer that the judge graded
    errors.jsonl      calls that failed (timeouts, bad output); never scored
    hand_labels.jsonl optional hand labels, used to measure the judge
    results.jsonl     answers joined with both scoring layers
    summary.json      the pass rates that the report and the regression check read

The answer and judge stages append as they go and skip rows that exist, so a
stopped run continues where it stopped without repeating model calls.
"""

from __future__ import annotations

import json
import platform
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .judge import PASS_SCORE, RUBRIC, agreement
from .prompts import CONFIGS, SYSTEM_PROMPT, build_prompt
from .scorer import check_answer
from .systems import ModelError

_LOCK = threading.Lock()
NO_RETRY = {"model_mismatch", "refused"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_jsonl(path) -> list:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_jsonl(path, row: dict) -> None:
    with _LOCK, open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_json(path, data) -> None:
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def update_meta(run_dir, **fields) -> dict:
    path = Path(run_dir) / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    meta.update(fields)
    write_json(path, meta)
    return meta


def _pool(tasks, worker, concurrency: int) -> list:
    if not tasks:
        return []
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        return list(pool.map(worker, tasks))


def run_answers(items, model, run_dir, configs=CONFIGS, concurrency=1, retries=1,
                dataset_sha256="", log=print) -> dict:
    """Send every question to the system under test, once per configuration."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    update_meta(
        run_dir, run=run_dir.name, harness_version=__version__, python=platform.python_version(),
        dataset_sha256=dataset_sha256, n_items=len(items), configs=list(configs),
        system_under_test=model.name, system_prompt=SYSTEM_PROMPT,
    )
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    if "started_at" not in meta:
        update_meta(run_dir, started_at=now())

    done = {(r["id"], r["config"]) for r in read_jsonl(run_dir / "answers.jsonl")}
    tasks = [(item, cfg) for cfg in configs for item in items if (item.id, cfg) not in done]

    def worker(task):
        item, cfg = task
        error = None
        for attempt in range(1, retries + 2):
            try:
                completion = model.complete(SYSTEM_PROMPT, build_prompt(item, cfg))
            except ModelError as exc:
                error = exc
                if exc.kind in NO_RETRY:
                    break
                continue
            if not completion.text:
                error = ModelError("the model returned an empty answer", "empty")
                continue
            append_jsonl(run_dir / "answers.jsonl", {
                "id": item.id, "config": cfg, "answer": completion.text, "model": completion.model,
                "attempts": attempt, "latency_s": round(completion.latency_s, 2),
                "usage": completion.usage, "at": now(),
            })
            log(f"answered {item.id} {cfg}")
            return True
        append_jsonl(run_dir / "errors.jsonl", {
            "stage": "answer", "id": item.id, "config": cfg, "kind": error.kind,
            "message": str(error), "at": now(),
        })
        log(f"ERROR    {item.id} {cfg}: {error}")
        return False

    outcomes = _pool(tasks, worker, concurrency)
    return {"answered": sum(outcomes), "errors": len(outcomes) - sum(outcomes), "skipped": len(done)}


def run_judging(items, judge, run_dir, concurrency=1, retries=1, log=print) -> dict:
    """Grade every stored answer that has no judgment yet."""
    run_dir = Path(run_dir)
    by_id = {item.id: item for item in items}
    update_meta(run_dir, judge=judge.name, rubric=RUBRIC)
    done = {(r["id"], r["config"]) for r in read_jsonl(run_dir / "judgments.jsonl")}
    tasks = [a for a in read_jsonl(run_dir / "answers.jsonl")
             if (a["id"], a["config"]) not in done and a["id"] in by_id]

    def worker(answer):
        error = None
        for _ in range(retries + 1):
            try:
                verdict = judge.grade(by_id[answer["id"]], answer["answer"])
            except ModelError as exc:
                error = exc
                if exc.kind in NO_RETRY:
                    break
                continue
            append_jsonl(run_dir / "judgments.jsonl", {
                "id": answer["id"], "config": answer["config"], **verdict, "at": now(),
            })
            log(f"judged   {answer['id']} {answer['config']} -> {verdict['score']}")
            return True
        append_jsonl(run_dir / "errors.jsonl", {
            "stage": "judge", "id": answer["id"], "config": answer["config"], "kind": error.kind,
            "message": str(error), "at": now(),
        })
        log(f"ERROR    judge {answer['id']} {answer['config']}: {error}")
        return False

    outcomes = _pool(tasks, worker, concurrency)
    return {"judged": sum(outcomes), "errors": len(outcomes) - sum(outcomes), "skipped": len(done)}


def _failure_kind(item, det: dict) -> str:
    if item.expect_refusal:
        return "answered_unanswerable"
    if det["refused"] and not det["facts_found"]:
        return "abstained"
    return "wrong_or_incomplete"


def hand_label_sample(items, configs=CONFIGS, every=3) -> list:
    """The fixed sample for hand labels: every third question, in every configuration.

    The rule is fixed in code so that nobody picks the sample after seeing scores.
    """
    return [(item.id, cfg) for cfg in configs
            for n, item in enumerate(items, 1) if n % every == 0]


def score_run(items, run_dir, log=print) -> dict:
    """Join answers with both layers. Write results.jsonl and summary.json."""
    run_dir = Path(run_dir)
    by_id = {item.id: item for item in items}
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    configs = meta.get("configs", list(CONFIGS))
    answers = {(r["id"], r["config"]): r for r in read_jsonl(run_dir / "answers.jsonl")}
    judgments = {(r["id"], r["config"]): r for r in read_jsonl(run_dir / "judgments.jsonl")}
    labels = {(r["id"], r["config"]): r for r in read_jsonl(run_dir / "hand_labels.jsonl")}

    results, unanswered, unjudged = [], [], []
    for cfg in configs:
        for item in items:
            key = (item.id, cfg)
            answer = answers.get(key)
            if answer is None:
                unanswered.append({"id": item.id, "config": cfg})
                continue
            verdict = judgments.get(key)
            if verdict is None:
                unjudged.append({"id": item.id, "config": cfg})
                continue
            det = check_answer(item, answer["answer"])
            judge_pass = verdict["score"] >= PASS_SCORE
            passed = det["passed"] and judge_pass
            row = {
                "id": item.id, "type": item.type, "config": cfg, "question": item.question,
                "expected_answer": item.expected_answer, "answer": answer["answer"],
                "answer_model": answer["model"], "deterministic": det,
                "judge": {"score": verdict["score"], "reason": verdict["reason"],
                          "model": verdict.get("model"), "passed": judge_pass},
                "passed": passed,
                "failure_kind": None if passed else _failure_kind(item, det),
                "sources": [s.url for s in item.sources],
            }
            if key in labels:
                row["hand_label"] = labels[key]["label"]
            results.append(row)

    with open(run_dir / "results.jsonl", "w", encoding="utf-8") as handle:
        for row in results:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = summarize(results, configs)
    summary.update(
        run=meta.get("run", run_dir.name), dataset_sha256=meta.get("dataset_sha256", ""),
        n_items=len(by_id), unanswered=unanswered, unjudged=unjudged,
        error_log_rows=len(read_jsonl(run_dir / "errors.jsonl")),
        models={
            "system_under_test": sorted({r["answer_model"] for r in results}),
            "judge": sorted({str(r["judge"]["model"]) for r in results}),
        },
        usage=_usage(answers.values(), judgments.values()),
        scored_at=now(),
    )
    write_json(run_dir / "summary.json", summary)
    log(f"scored {len(results)} answers; {len(unanswered)} unanswered, {len(unjudged)} unjudged")
    return summary


def _usage(answers, judgments) -> dict:
    def total(rows, key):
        return sum((r.get("usage") or {}).get(key) or 0 for r in rows)
    answers, judgments = list(answers), list(judgments)
    return {
        "answer_calls": len(answers), "judge_calls": len(judgments),
        "answer_output_tokens": total(answers, "output_tokens"),
        "judge_output_tokens": total(judgments, "output_tokens"),
        "answer_cost_usd": round(total(answers, "cost_usd"), 4),
        "judge_cost_usd": round(total(judgments, "cost_usd"), 4),
        "answer_latency_s_mean": round(sum(r.get("latency_s", 0) for r in answers) / len(answers), 2) if answers else None,
    }


def summarize(results, configs) -> dict:
    """Compute every number the report prints, from the result rows alone."""
    per_config = {}
    for cfg in configs:
        rows = [r for r in results if r["config"] == cfg]
        by_type = {}
        for row in rows:
            cell = by_type.setdefault(row["type"], {"n": 0, "passed": 0})
            cell["n"] += 1
            cell["passed"] += int(row["passed"])
        kinds = {}
        for row in rows:
            if not row["passed"]:
                kinds[row["failure_kind"]] = kinds.get(row["failure_kind"], 0) + 1
        n = len(rows)
        passed = sum(r["passed"] for r in rows)
        per_config[cfg] = {
            "n": n,
            "passed": passed,
            "rate": passed / n if n else None,
            "deterministic_passed": sum(r["deterministic"]["passed"] for r in rows),
            "judge_passed": sum(r["judge"]["passed"] for r in rows),
            "by_type": by_type,
            "failure_kinds": kinds,
            "passed_ids": sorted(r["id"] for r in rows if r["passed"]),
        }
    disagreements = [
        {"id": r["id"], "config": r["config"], "deterministic": r["deterministic"]["passed"],
         "judge_score": r["judge"]["score"]}
        for r in results if r["deterministic"]["passed"] != r["judge"]["passed"]
    ]
    labeled = [r for r in results if "hand_label" in r]
    judge_check = agreement((r["hand_label"] == "pass", r["judge"]["passed"]) for r in labeled)
    judge_check["disagreements"] = [
        {"id": r["id"], "config": r["config"], "hand_label": r["hand_label"],
         "judge_score": r["judge"]["score"]}
        for r in labeled if (r["hand_label"] == "pass") != r["judge"]["passed"]
    ]
    det_check = agreement((r["hand_label"] == "pass", r["deterministic"]["passed"]) for r in labeled)
    return {
        "metric": "an answer passes when the deterministic check passes and the judge gives 2",
        "configs": per_config,
        "layer_disagreements": disagreements,
        "judge_vs_hand_labels": judge_check,
        "deterministic_vs_hand_labels": det_check,
    }
