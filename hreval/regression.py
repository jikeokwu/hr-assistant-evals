"""Regression mode: compare a scored run with a stored baseline."""

from __future__ import annotations

from .runner import now


def make_baseline(summary: dict) -> dict:
    """Keep the numbers a later run must not fall below."""
    return {
        "run": summary["run"],
        "created_at": now(),
        "dataset_sha256": summary["dataset_sha256"],
        "metric": summary["metric"],
        "configs": {
            cfg: {"n": c["n"], "passed": c["passed"], "rate": c["rate"], "passed_ids": c["passed_ids"]}
            for cfg, c in summary["configs"].items()
        },
    }


def compare(summary: dict, baseline: dict, tolerance: float = 0.0,
            allow_dataset_change: bool = False) -> dict:
    """Return {"ok", "problems", "notes"}. Any problem means the check fails.

    ``tolerance`` is the drop in pass rate, as a fraction, that is still accepted.
    A run that scored fewer answers than the baseline fails, so that model errors
    cannot hide a regression.
    """
    problems, notes = [], []
    if summary.get("dataset_sha256") != baseline.get("dataset_sha256"):
        message = "the evaluation set changed since the baseline, so the rates are not comparable"
        (notes if allow_dataset_change else problems).append(message)
    for cfg, base in baseline["configs"].items():
        current = summary["configs"].get(cfg)
        if current is None or not current["n"]:
            problems.append(f"{cfg}: no scored answers in this run")
            continue
        if current["n"] < base["n"]:
            problems.append(f"{cfg}: scored {current['n']} answers, baseline scored {base['n']}")
        drop = base["rate"] - current["rate"]
        line = (f"{cfg}: pass rate {100 * current['rate']:.1f}% "
                f"({current['passed']}/{current['n']}), baseline {100 * base['rate']:.1f}% "
                f"({base['passed']}/{base['n']})")
        if drop > tolerance + 1e-9:
            problems.append(line + f", a drop of {100 * drop:.1f} points")
        else:
            notes.append(line)
        newly_failing = sorted(set(base["passed_ids"]) - set(current["passed_ids"]))
        if newly_failing:
            notes.append(f"{cfg}: passed in the baseline, not passing now: {', '.join(newly_failing)}")
    return {"ok": not problems, "problems": problems, "notes": notes}
