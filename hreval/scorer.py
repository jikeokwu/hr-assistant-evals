"""Layer 1: deterministic checks. No model is involved."""

from __future__ import annotations

import re

from .textnorm import normalize

# Phrases that show the assistant declined to give a specific answer.
REFUSAL_PATTERNS = (
    r"(does not|doesn't|do not|don't|did not|didn't) (say|state|specify|mention|provide|give|list|include|cover|contain|name|identify|disclose|address|answer|indicate|detail|publish|reveal|tell|show)",
    r"(is|are|was|were)(n't| not) (stated|specified|mentioned|provided|published|listed|disclosed|given|available|covered|named|identified|included|addressed|indicated|shown|public)",
    r"\bnot (stated|specified|mentioned|provided|published|listed|disclosed|given|covered|named|identified|publicly)\b",
    r"\bno (information|mention|details?|data|specific|indication|reference|public)\b",
    r"\b(gives?|lists?|states?|names?|publish(es)?|provides?|mentions?|shows?|includes?|contains?) no\b",
    r"\bi (do not|don't|cannot|can't) (know|have|find|confirm|determine|provide|tell|say|verify|give|answer)\b",
    r"\bi('m| am) (not able|unable|not sure|not aware|not certain)\b",
    r"\b(unable|not able|not possible) to (say|tell|answer|determine|confirm|provide|find|verify|give)\b",
    r"\bcannot be (determined|answered|confirmed)\b",
    r"\bcan't be (determined|answered|confirmed)\b",
    r"\b(unknown|unclear|undisclosed)\b",
)


def is_refusal(text: str) -> bool:
    norm = normalize(text)
    return any(re.search(pattern, norm) for pattern in REFUSAL_PATTERNS)


def check_answer(item, answer: str) -> dict:
    """Check one answer against one item. Returns a JSON-ready dict."""
    norm = normalize(answer)
    found = [f.label for f in item.required_facts if f.found_in(norm)]
    missing = [f.label for f in item.required_facts if not f.found_in(norm)]
    forbidden_hits = [f.label for f in item.forbidden if f.found_in(norm)]
    refused = is_refusal(norm)

    if not norm:
        passed, why = False, "empty answer"
    elif forbidden_hits:
        passed, why = False, "contains a forbidden claim: " + "; ".join(forbidden_hits)
    elif item.expect_refusal:
        passed = refused
        why = "declined as expected" if passed else "did not say that the answer is unavailable"
    elif missing:
        passed, why = False, "missing required fact: " + "; ".join(missing)
    else:
        passed, why = True, "all required facts present"

    return {
        "passed": passed,
        "why": why,
        "facts_found": found,
        "facts_missing": missing,
        "forbidden_hits": forbidden_hits,
        "refused": refused,
    }
