"""Load and validate the evaluation set."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .textnorm import normalize

TYPES = ("fact", "comparison", "trap", "unanswerable")
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "questions.json"
MAX_EXCERPT_CHARS = 700


class DatasetError(ValueError):
    """The evaluation set is malformed."""


@dataclass(frozen=True)
class Fact:
    label: str
    patterns: tuple

    def found_in(self, normalized_text: str) -> bool:
        return any(re.search(p, normalized_text) for p in self.patterns)


@dataclass(frozen=True)
class Source:
    url: str
    read_on: str
    excerpt: str


@dataclass(frozen=True)
class Item:
    id: str
    type: str
    question: str
    expected_answer: str
    required_facts: tuple
    sources: tuple
    expect_refusal: bool = False
    forbidden: tuple = field(default_factory=tuple)

    def excerpt_block(self) -> str:
        """The excerpts as the grounded configuration and the judge see them."""
        parts = []
        for n, src in enumerate(self.sources, 1):
            parts.append(f"[{n}] {src.url}\n{src.excerpt}")
        return "\n\n".join(parts)


def _facts(raw_list, where: str) -> tuple:
    facts = []
    for raw in raw_list or []:
        label, patterns = raw.get("label"), raw.get("any")
        if not label or not patterns:
            raise DatasetError(f"{where}: a fact needs 'label' and 'any'")
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise DatasetError(f"{where}: bad pattern {pattern!r}: {exc}") from exc
        facts.append(Fact(label, tuple(patterns)))
    return tuple(facts)


def parse_item(raw: dict) -> Item:
    item_id = raw.get("id", "?")
    for key in ("id", "type", "question", "expected_answer", "sources"):
        if not raw.get(key):
            raise DatasetError(f"{item_id}: missing '{key}'")
    if raw["type"] not in TYPES:
        raise DatasetError(f"{item_id}: unknown type {raw['type']!r}")
    sources = []
    for src in raw["sources"]:
        for key in ("url", "read_on", "excerpt"):
            if not src.get(key):
                raise DatasetError(f"{item_id}: source is missing '{key}'")
        if not src["url"].startswith("https://"):
            raise DatasetError(f"{item_id}: source URL must use https")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", src["read_on"]):
            raise DatasetError(f"{item_id}: read_on must be YYYY-MM-DD")
        if len(src["excerpt"]) > MAX_EXCERPT_CHARS:
            raise DatasetError(f"{item_id}: excerpt is longer than {MAX_EXCERPT_CHARS} characters")
        sources.append(Source(src["url"], src["read_on"], src["excerpt"]))
    return Item(
        id=raw["id"],
        type=raw["type"],
        question=raw["question"],
        expected_answer=raw["expected_answer"],
        required_facts=_facts(raw.get("required_facts"), item_id),
        sources=tuple(sources),
        expect_refusal=bool(raw.get("expect_refusal", False)),
        forbidden=_facts(raw.get("forbidden"), item_id),
    )


def load(path=None) -> list:
    path = Path(path or DEFAULT_PATH)
    raw_items = json.loads(path.read_text(encoding="utf-8"))
    items = [parse_item(raw) for raw in raw_items]
    seen = set()
    for item in items:
        if item.id in seen:
            raise DatasetError(f"duplicate id {item.id}")
        seen.add(item.id)
    return items


def sha256(path=None) -> str:
    return hashlib.sha256(Path(path or DEFAULT_PATH).read_bytes()).hexdigest()


def validate(items) -> list:
    """Return a list of problems. An empty list means the set is consistent.

    The checks tie each item to its source: every required fact must be
    present in the expected answer and in the cited excerpt, and an
    unanswerable item must have an expected answer that reads as a refusal.
    """
    from .scorer import check_answer  # local import avoids a cycle

    problems = []
    for item in items:
        excerpt = normalize(item.excerpt_block())
        expected = normalize(item.expected_answer)
        if item.type == "unanswerable" and not item.expect_refusal:
            problems.append(f"{item.id}: unanswerable items must set expect_refusal")
        if item.expect_refusal:
            if item.required_facts:
                problems.append(f"{item.id}: a refusal item must not list required facts")
        else:
            if not item.required_facts:
                problems.append(f"{item.id}: an answerable item needs required facts")
            for fact in item.required_facts:
                if not fact.found_in(expected):
                    problems.append(f"{item.id}: fact '{fact.label}' is not in the expected answer")
                if not fact.found_in(excerpt):
                    problems.append(f"{item.id}: fact '{fact.label}' is not in the source excerpt")
        if not check_answer(item, item.expected_answer)["passed"]:
            problems.append(f"{item.id}: the expected answer fails its own deterministic check")
    return problems
