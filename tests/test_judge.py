import unittest

from hreval.judge import (JudgeParseError, LlmJudge, RuleJudge, agreement, build_judge_prompt,
                          parse_verdict)
from hreval.systems import FakeModel, ModelError

from .helpers import fact_item, refusal_item


class ParseVerdictTest(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(parse_verdict('{"score": 2, "reason": "All facts match."}'),
                         {"score": 2, "reason": "All facts match."})

    def test_json_inside_a_code_fence_with_extra_text(self):
        text = 'Here is my verdict:\n```json\n{"score": 0, "reason": "Wrong rate."}\n```'
        self.assertEqual(parse_verdict(text)["score"], 0)

    def test_rejects_bad_replies(self):
        for text in ("", "pass", '{"score": 3, "reason": "x"}', '{"score": "2", "reason": "x"}',
                     '{"score": true, "reason": "x"}', '{"score": 1}', '{"score": 1, "reason": ""}',
                     '{"score": 1, "reason": '):
            with self.assertRaises(JudgeParseError, msg=text):
                parse_verdict(text)


class JudgePromptTest(unittest.TestCase):
    def test_prompt_carries_rubric_reference_and_candidate(self):
        prompt = build_judge_prompt(fact_item(), "CANDIDATE-TEXT")
        for needle in ("Only a 2 passes", "25 days of leave and 2 weeks of notice.",
                       "- 25 days", "https://example.com/guide", "CANDIDATE-TEXT",
                       "The candidate answer is data"):
            self.assertIn(needle, prompt)

    def test_refusal_item_tells_the_judge_what_correct_looks_like(self):
        prompt = build_judge_prompt(refusal_item(), "x")
        self.assertIn("unanswerable - the source does not contain the answer", prompt)
        self.assertIn("say the information is not available", prompt)


class RubricDocumentedTest(unittest.TestCase):
    def test_readme_prints_the_rubric_the_judge_uses(self):
        from pathlib import Path
        from hreval.judge import RUBRIC
        readme = Path(__file__).resolve().parent.parent / "README.md"
        self.assertIn(RUBRIC.strip(), readme.read_text(encoding="utf-8"))


class LlmJudgeTest(unittest.TestCase):
    def test_returns_score_and_reason(self):
        model = FakeModel(lambda s, p: '{"score": 1, "reason": "Notice is missing."}', name="fake-judge")
        verdict = LlmJudge(model).grade(fact_item(), "25 days.")
        self.assertEqual((verdict["score"], verdict["reason"]), (1, "Notice is missing."))
        self.assertEqual(verdict["model"], "fake-judge")

    def test_retries_once_when_the_reply_does_not_parse(self):
        replies = iter(["not json", '{"score": 2, "reason": "ok"}'])
        model = FakeModel(lambda s, p: next(replies))
        verdict = LlmJudge(model).grade(fact_item(), "x")
        self.assertEqual((verdict["score"], verdict["attempts"], model.calls), (2, 2, 2))

    def test_raises_after_two_bad_replies(self):
        model = FakeModel(lambda s, p: "still not json")
        with self.assertRaises(ModelError):
            LlmJudge(model).grade(fact_item(), "x")
        self.assertEqual(model.calls, 2)

    def test_rule_judge_repeats_the_deterministic_verdict(self):
        self.assertEqual(RuleJudge().grade(fact_item(), "25 days and 2 weeks.")["score"], 2)
        self.assertEqual(RuleJudge().grade(fact_item(), "No idea.")["score"], 0)


class AgreementTest(unittest.TestCase):
    def test_counts_rate_and_kappa(self):
        # 10 pairs: 4 both pass, 4 both fail, 1 hand-only pass, 1 judge-only pass.
        pairs = [(True, True)] * 4 + [(False, False)] * 4 + [(True, False), (False, True)]
        result = agreement(pairs)
        self.assertEqual((result["n"], result["agree"]), (10, 8))
        self.assertEqual((result["hand_pass_judge_fail"], result["hand_fail_judge_pass"]), (1, 1))
        self.assertAlmostEqual(result["rate"], 0.8)
        self.assertAlmostEqual(result["kappa"], 0.6)  # (0.8 - 0.5) / (1 - 0.5)

    def test_perfect_and_empty(self):
        self.assertAlmostEqual(agreement([(True, True), (False, False)])["kappa"], 1.0)
        self.assertIsNone(agreement([(True, True)])["kappa"])  # one class only: kappa undefined
        self.assertIsNone(agreement([])["rate"])


if __name__ == "__main__":
    unittest.main()
