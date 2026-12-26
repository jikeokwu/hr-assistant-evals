import json
import tempfile
import unittest
from pathlib import Path

from hreval import runner
from hreval.judge import LlmJudge, RuleJudge
from hreval.prompts import build_prompt
from hreval.systems import Completion, FakeModel, ModelError

from .helpers import fact_item, refusal_item, scripted

QUIET = {"log": lambda *_: None}


def good_model():
    """Right with the excerpt, wrong without it, and it invents a fee for Peru."""
    def fn(system, prompt):
        if "fee in Peru" in prompt:
            return "The fee in Peru is $299."
        if "Reference excerpts" in prompt:
            return "25 days of leave and 2 weeks of notice."
        return "30 days of leave."
    return FakeModel(fn, name="fake-sut")


class PromptTest(unittest.TestCase):
    def test_only_the_grounded_prompt_contains_the_excerpt(self):
        item = fact_item()
        self.assertNotIn("Annual leave is 25 days", build_prompt(item, "no_context"))
        grounded = build_prompt(item, "grounded")
        self.assertIn("Annual leave is 25 days", grounded)
        self.assertIn("https://example.com/guide", grounded)
        with self.assertRaises(ValueError):
            build_prompt(item, "other")

    def test_no_prompt_leaks_the_expected_answer(self):
        item = refusal_item()
        for config in ("no_context", "grounded"):
            self.assertNotIn(item.expected_answer, build_prompt(item, config))


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name) / "run"
        self.items = [fact_item("t1"), refusal_item("t2")]

    def tearDown(self):
        self.tmp.cleanup()

    def test_end_to_end_scores_both_layers(self):
        model = good_model()
        stats = runner.run_answers(self.items, model, self.run, dataset_sha256="abc", **QUIET)
        self.assertEqual(stats, {"answered": 4, "errors": 0, "skipped": 0})
        runner.run_judging(self.items, RuleJudge(), self.run, **QUIET)
        summary = runner.score_run(self.items, self.run, **QUIET)

        grounded, bare = summary["configs"]["grounded"], summary["configs"]["no_context"]
        self.assertEqual((grounded["n"], grounded["passed"]), (2, 1))
        self.assertEqual((bare["n"], bare["passed"]), (2, 0))
        self.assertEqual(grounded["passed_ids"], ["t1"])
        self.assertEqual(grounded["by_type"]["fact"], {"n": 1, "passed": 1})
        self.assertEqual(grounded["failure_kinds"], {"answered_unanswerable": 1})
        self.assertEqual(bare["failure_kinds"], {"wrong_or_incomplete": 1, "answered_unanswerable": 1})
        self.assertEqual(summary["dataset_sha256"], "abc")
        self.assertEqual(summary["models"]["system_under_test"], ["fake-sut"])

        rows = runner.read_jsonl(self.run / "results.jsonl")
        self.assertEqual(len(rows), 4)
        failed = next(r for r in rows if r["id"] == "t1" and r["config"] == "no_context")
        self.assertEqual(failed["deterministic"]["forbidden_hits"], ["says 30 days"])

    def test_resume_makes_no_second_call(self):
        model = good_model()
        runner.run_answers(self.items, model, self.run, **QUIET)
        self.assertEqual(model.calls, 4)
        stats = runner.run_answers(self.items, model, self.run, **QUIET)
        self.assertEqual((model.calls, stats["answered"], stats["skipped"]), (4, 0, 4))

        judge_model = FakeModel(lambda s, p: '{"score": 2, "reason": "ok"}')
        runner.run_judging(self.items, LlmJudge(judge_model), self.run, **QUIET)
        runner.run_judging(self.items, LlmJudge(judge_model), self.run, **QUIET)
        self.assertEqual(judge_model.calls, 4)

    def test_failed_calls_go_to_the_error_log_and_are_not_scored(self):
        class Flaky:
            name = "flaky"
            def complete(self, system, prompt):
                if "fee in Peru" in prompt:
                    raise ModelError("timed out", "timeout")
                return Completion("25 days of leave and 2 weeks of notice.", "flaky")

        stats = runner.run_answers(self.items, Flaky(), self.run, retries=1, **QUIET)
        self.assertEqual((stats["answered"], stats["errors"]), (2, 2))
        errors = runner.read_jsonl(self.run / "errors.jsonl")
        self.assertEqual({e["kind"] for e in errors}, {"timeout"})
        runner.run_judging(self.items, RuleJudge(), self.run, **QUIET)
        summary = runner.score_run(self.items, self.run, **QUIET)
        # The two failed calls are listed, and the pass rate covers scored answers only.
        self.assertEqual(len(summary["unanswered"]), 2)
        self.assertEqual(summary["configs"]["grounded"]["n"], 1)

    def test_retry_recovers_from_one_failure(self):
        state = {"calls": 0}
        def fn(system, prompt):
            state["calls"] += 1
            if state["calls"] == 1:
                raise ModelError("busy")
            return "25 days and 2 weeks."
        stats = runner.run_answers([fact_item()], FakeModel(fn), self.run, configs=("grounded",), **QUIET)
        self.assertEqual(stats["answered"], 1)
        self.assertEqual(runner.read_jsonl(self.run / "answers.jsonl")[0]["attempts"], 2)

    def test_layers_can_disagree_and_both_must_pass(self):
        runner.run_answers(self.items, good_model(), self.run, **QUIET)
        strict = FakeModel(lambda s, p: '{"score": 1, "reason": "Too vague."}')
        runner.run_judging(self.items, LlmJudge(strict), self.run, **QUIET)
        summary = runner.score_run(self.items, self.run, **QUIET)
        grounded = summary["configs"]["grounded"]
        self.assertEqual((grounded["deterministic_passed"], grounded["judge_passed"], grounded["passed"]), (1, 0, 0))
        self.assertIn({"id": "t1", "config": "grounded", "deterministic": True, "judge_score": 1},
                      summary["layer_disagreements"])

    def test_hand_labels_measure_the_judge(self):
        runner.run_answers(self.items, good_model(), self.run, **QUIET)
        runner.run_judging(self.items, RuleJudge(), self.run, **QUIET)
        labels = [
            {"id": "t1", "config": "grounded", "label": "pass"},
            {"id": "t1", "config": "no_context", "label": "fail"},
            {"id": "t2", "config": "grounded", "label": "pass"},  # the judge says fail here
        ]
        (self.run / "hand_labels.jsonl").write_text("\n".join(json.dumps(l) for l in labels))
        check = runner.score_run(self.items, self.run, **QUIET)["judge_vs_hand_labels"]
        self.assertEqual((check["n"], check["agree"], check["hand_pass_judge_fail"]), (3, 2, 1))
        self.assertEqual(check["disagreements"][0]["id"], "t2")

    def test_sample_rule_is_fixed(self):
        items = [fact_item(f"q{n:02d}") for n in range(1, 8)]
        self.assertEqual(runner.hand_label_sample(items),
                         [("q03", "no_context"), ("q06", "no_context"), ("q03", "grounded"), ("q06", "grounded")])


if __name__ == "__main__":
    unittest.main()
