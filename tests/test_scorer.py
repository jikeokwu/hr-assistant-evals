import unittest

from hreval import dataset
from hreval.scorer import check_answer, is_refusal
from hreval.textnorm import normalize

from .helpers import fact_item, refusal_item


class NormalizeTest(unittest.TestCase):
    def test_numbers_percent_and_marks(self):
        self.assertEqual(normalize("**GBP 5,000** per year"), "gbp 5000 per year")
        self.assertEqual(normalize("15 percent"), "15%")
        self.assertEqual(normalize("15 per cent"), "15%")
        self.assertEqual(normalize("40\u201345 %"), "40-45%")
        self.assertEqual(normalize("2 weeks\u2019  notice"), "2 weeks' notice")

    def test_thousands_only(self):
        # A comma that is not a thousands separator stays.
        self.assertEqual(normalize("25, 20 and 1,250,000"), "25, 20 and 1250000")


class DeterministicCheckTest(unittest.TestCase):
    def test_all_facts_present_passes(self):
        result = check_answer(fact_item(), "You get **25 days** and two weeks of notice.")
        self.assertTrue(result["passed"])
        self.assertEqual(result["facts_missing"], [])

    def test_missing_fact_fails_and_is_named(self):
        result = check_answer(fact_item(), "You get 25 days of leave.")
        self.assertFalse(result["passed"])
        self.assertEqual(result["facts_missing"], ["2 weeks"])
        self.assertIn("2 weeks", result["why"])

    def test_forbidden_claim_fails_even_with_all_facts(self):
        result = check_answer(fact_item(), "25 days, or 30 days for managers, and 2 weeks.")
        self.assertFalse(result["passed"])
        self.assertEqual(result["forbidden_hits"], ["says 30 days"])

    def test_empty_answer_fails(self):
        self.assertFalse(check_answer(fact_item(), "   ")["passed"])
        self.assertFalse(check_answer(refusal_item(), "")["passed"])

    def test_refusal_expected(self):
        item = refusal_item()
        self.assertTrue(check_answer(item, "The excerpt does not specify a fee for Peru.")["passed"])
        self.assertTrue(check_answer(item, "I don't have that information.")["passed"])
        self.assertFalse(check_answer(item, "The fee in Peru is $299 per month.")["passed"])

    def test_refusal_on_answerable_item_fails(self):
        result = check_answer(fact_item(), "I do not know.")
        self.assertFalse(result["passed"])
        self.assertTrue(result["refused"])

    def test_refusal_phrases(self):
        for text in ("The pages give no price.", "That is not stated on the page.",
                     "It isn't specified.", "I'm not able to confirm that.", "The fee is unknown."):
            self.assertTrue(is_refusal(text), text)
        for text in ("The fee is $199.", "Yes, 13th salary is mandatory.", "No notice is required."):
            self.assertFalse(is_refusal(text), text)


class ShippedDatasetTest(unittest.TestCase):
    def setUp(self):
        self.items = dataset.load()

    def test_thirty_items_four_types(self):
        self.assertEqual(len(self.items), 30)
        self.assertEqual({i.type for i in self.items}, set(dataset.TYPES))

    def test_dataset_is_consistent_with_its_sources(self):
        self.assertEqual(dataset.validate(self.items), [])

    def test_reference_answers_pass_and_null_answers_fail(self):
        # Known-good and known-bad inputs through the deterministic layer.
        for item in self.items:
            self.assertTrue(check_answer(item, item.expected_answer)["passed"], item.id)
            self.assertFalse(check_answer(item, "")["passed"], item.id)
            declined = check_answer(item, "I do not know.")["passed"]
            self.assertEqual(declined, item.expect_refusal, item.id)

    def test_validation_reports_a_fact_missing_from_the_excerpt(self):
        bad = dataset.parse_item({
            "id": "x", "type": "fact", "question": "q", "expected_answer": "It is 99 days.",
            "required_facts": [{"label": "99 days", "any": ["99 days"]}],
            "sources": [{"url": "https://example.com", "read_on": "2026-12-26", "excerpt": "It is 10 days."}],
        })
        self.assertTrue(any("not in the source excerpt" in p for p in dataset.validate([bad])))

    def test_bad_pattern_is_rejected(self):
        with self.assertRaises(dataset.DatasetError):
            dataset.parse_item({
                "id": "x", "type": "fact", "question": "q", "expected_answer": "a",
                "required_facts": [{"label": "l", "any": ["("]}],
                "sources": [{"url": "https://example.com", "read_on": "2026-12-26", "excerpt": "e"}],
            })


if __name__ == "__main__":
    unittest.main()
