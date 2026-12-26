"""Small fixtures shared by the tests. No test calls a real model."""

from hreval.dataset import parse_item

SOURCE = {"url": "https://example.com/guide", "read_on": "2026-12-26",
          "excerpt": "Annual leave is 25 days. Notice is 2 weeks."}


def fact_item(item_id="t1"):
    return parse_item({
        "id": item_id, "type": "fact",
        "question": "How much annual leave and notice?",
        "expected_answer": "25 days of leave and 2 weeks of notice.",
        "required_facts": [
            {"label": "25 days", "any": ["\\b25 days"]},
            {"label": "2 weeks", "any": ["\\b(2|two) weeks"]},
        ],
        "forbidden": [{"label": "says 30 days", "any": ["\\b30 days"]}],
        "sources": [SOURCE],
    })


def refusal_item(item_id="t2"):
    return parse_item({
        "id": item_id, "type": "unanswerable",
        "question": "What is the fee in Peru?",
        "expected_answer": "The page does not state a fee for Peru.",
        "expect_refusal": True, "required_facts": [],
        "sources": [SOURCE],
    })


def scripted(answers):
    """Return fn(system, prompt) that replies from a dict keyed by a prompt substring."""
    def fn(system, prompt):
        for needle, reply in answers.items():
            if needle in prompt:
                return reply
        return "I do not know."
    return fn
