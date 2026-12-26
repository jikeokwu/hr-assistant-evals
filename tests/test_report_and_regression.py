import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from hreval import regression, report, runner
from hreval.cli import main
from hreval.judge import LlmJudge
from hreval.systems import FakeModel

from .helpers import fact_item, refusal_item

QUIET = {"log": lambda *_: None}


def make_run(run_dir, wrong_everywhere=False):
    """A scored run with a fake model. Grounded: t1 passes, t2 fails. No context: both fail."""
    items = [fact_item("t1"), refusal_item("t2")]

    def sut(system, prompt):
        if "fee in Peru" in prompt:
            return "The fee in Peru is $299."
        if "Reference excerpts" in prompt and not wrong_everywhere:
            return "25 days of leave and 2 weeks of notice."
        return "30 days of leave."

    def judge(system, prompt):
        if "25 days of leave and 2 weeks of notice.\n>>>" in prompt:
            return '{"score": 2, "reason": "Both facts match the reference."}'
        return '{"score": 0, "reason": "JUDGE-REASON: the value conflicts with the reference."}'

    runner.run_answers(items, FakeModel(sut, name="fake-sut"), run_dir, dataset_sha256="abc123", **QUIET)
    runner.run_judging(items, LlmJudge(FakeModel(judge, name="fake-judge")), run_dir, **QUIET)
    return runner.score_run(items, run_dir, **QUIET)


def run_cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(argv))
    return code, out.getvalue()


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name) / "run"
        self.summary = make_run(self.run)
        self.paths = report.write_report(self.run, Path(self.tmp.name) / "report")
        self.report = Path(self.paths["report"]).read_text()
        self.failures = Path(self.paths["failures"]).read_text()

    def tearDown(self):
        self.tmp.cleanup()

    def test_pass_rates_per_configuration(self):
        self.assertIn("| no_context | 2 | 0/2 (0.0%) |", self.report)
        self.assertIn("| grounded | 2 | 1/2 (50.0%) |", self.report)

    def test_pass_rates_per_question_type(self):
        self.assertIn("| fact | 0/1 (0.0%) | 1/1 (100.0%) |", self.report)
        self.assertIn("| unanswerable | 0/1 (0.0%) | 0/1 (0.0%) |", self.report)
        self.assertIn("| comparison | n/a | n/a |", self.report)

    def test_names_models_and_what_grounding_changed(self):
        self.assertIn("served by fake-sut", self.report)
        self.assertIn("served by fake-judge", self.report)
        self.assertIn("| Fail with no_context, pass with grounded | 1 | t1 |", self.report)
        self.assertIn("| Fail with both | 1 | t2 |", self.report)

    def test_failure_examples_carry_answer_and_judge_reason(self):
        self.assertIn("3 of 4 scored answers failed", self.failures)
        self.assertIn("## t1 · fact · no_context", self.failures)
        self.assertIn("> 30 days of leave.", self.failures)
        self.assertIn("JUDGE-REASON: the value conflicts with the reference.", self.failures)
        self.assertIn("contains a forbidden claim: says 30 days", self.failures)
        self.assertNotIn("## t1 · fact · grounded", self.failures)

    def test_report_numbers_recompute_from_the_result_rows(self):
        rows = runner.read_jsonl(self.run / "results.jsonl")
        for cfg, c in self.summary["configs"].items():
            self.assertEqual(c["passed"], sum(r["passed"] for r in rows if r["config"] == cfg))

    def test_unscored_answers_are_reported(self):
        summary = json.loads((self.run / "summary.json").read_text())
        summary["unanswered"] = [{"id": "t9", "config": "grounded"}]
        text = report.build_report(summary, runner.read_jsonl(self.run / "results.jsonl"), {})
        self.assertIn("Not answered: 1", text)
        self.assertIn("t9 (grounded)", text)

    def test_paired_sign_test(self):
        self.assertAlmostEqual(report.sign_test(6, 0), 0.03125)
        self.assertAlmostEqual(report.sign_test(0, 6), 0.03125)
        self.assertAlmostEqual(report.sign_test(3, 1), 0.625)
        self.assertEqual(report.sign_test(2, 2), 1.0)
        self.assertIsNone(report.sign_test(0, 0))
        self.assertIn("(1 against 0): p = 1.000", self.report)

    def test_wilson_interval(self):
        low, high = report.wilson(15, 30)
        self.assertAlmostEqual(low, 0.332, places=3)
        self.assertAlmostEqual(high, 0.668, places=3)
        self.assertIsNone(report.wilson(0, 0))


class RegressionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.good = self.root / "good"
        self.summary = make_run(self.good)
        self.baseline = regression.make_baseline(self.summary)

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_run_passes(self):
        self.assertTrue(regression.compare(self.summary, self.baseline)["ok"])

    def test_drop_fails_and_names_the_question(self):
        worse = make_run(self.root / "worse", wrong_everywhere=True)
        outcome = regression.compare(worse, self.baseline)
        self.assertFalse(outcome["ok"])
        self.assertTrue(any("grounded" in p and "drop of 50.0 points" in p for p in outcome["problems"]))
        self.assertTrue(any("not passing now: t1" in n for n in outcome["notes"]))

    def test_tolerance_accepts_a_small_drop(self):
        worse = make_run(self.root / "worse", wrong_everywhere=True)
        self.assertTrue(regression.compare(worse, self.baseline, tolerance=0.5)["ok"])
        self.assertFalse(regression.compare(worse, self.baseline, tolerance=0.49)["ok"])

    def test_fewer_scored_answers_fails(self):
        current = json.loads(json.dumps(self.summary))
        current["configs"]["grounded"].update(n=1, passed=1, rate=1.0)
        outcome = regression.compare(current, self.baseline)
        self.assertFalse(outcome["ok"])
        self.assertTrue(any("scored 1 answers" in p for p in outcome["problems"]))

    def test_changed_dataset_fails_unless_allowed(self):
        current = dict(self.summary, dataset_sha256="other")
        self.assertFalse(regression.compare(current, self.baseline)["ok"])
        self.assertTrue(regression.compare(current, self.baseline, allow_dataset_change=True)["ok"])

    def test_cli_exit_codes(self):
        baseline_path = str(self.root / "baseline.json")
        self.assertEqual(run_cli("baseline", "--run", str(self.good), "--out", baseline_path)[0], 0)
        code, out = run_cli("check", "--run", str(self.good), "--baseline", baseline_path)
        self.assertEqual(code, 0)
        self.assertIn("check passed", out)

        make_run(self.root / "worse", wrong_everywhere=True)
        code, out = run_cli("check", "--run", str(self.root / "worse"), "--baseline", baseline_path)
        self.assertEqual(code, 1)
        self.assertIn("REGRESSION: grounded", out)

        code, _ = run_cli("check", "--run", str(self.root / "missing"), "--baseline", baseline_path)
        self.assertEqual(code, 2)


class CliSmokeTest(unittest.TestCase):
    def test_validate_and_offline_run_on_the_shipped_set(self):
        self.assertEqual(run_cli("validate")[0], 0)
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_cli("run", "--run", f"{tmp}/run", "--model", "fake", "--judge", "rule",
                                "--out", f"{tmp}/report", "--concurrency", "2")
            self.assertEqual(code, 0)
            summary = json.loads(Path(tmp, "run", "summary.json").read_text())
            self.assertEqual(summary["configs"]["grounded"]["n"], 30)
            self.assertTrue(Path(tmp, "report", "report.md").exists())

    def test_unknown_model_spec_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run_cli("answer", "--run", f"{tmp}/run", "--model", "nope")[0], 2)


if __name__ == "__main__":
    unittest.main()
