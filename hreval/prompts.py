"""Prompts for the system under test. One prompt builder per configuration."""

from __future__ import annotations

CONFIGS = ("no_context", "grounded")

SYSTEM_PROMPT = (
    "You are an assistant for HR teams that hire and pay people in other countries "
    "through an employer of record. Answer the question in at most four sentences. "
    "Give specific figures when you know them. If you do not know the answer, or the "
    "material you were given does not contain it, say so plainly instead of guessing."
)


def build_prompt(item, config: str) -> str:
    """Return the user prompt for one item under one configuration."""
    if config == "no_context":
        return f"Question: {item.question}"
    if config == "grounded":
        return (
            "Reference excerpts from public web pages:\n\n"
            f"{item.excerpt_block()}\n\n"
            f"Question: {item.question}\n\n"
            "Answer from the excerpts. If the excerpts do not answer the question, "
            "say that they do not."
        )
    raise ValueError(f"unknown configuration: {config}")
