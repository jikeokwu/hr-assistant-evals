"""Text normalization shared by the deterministic checks."""

from __future__ import annotations

import re
import unicodedata

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")
_QUOTES = {ord("\u2018"): "'", ord("\u2019"): "'", ord("\u201c"): '"', ord("\u201d"): '"'}


def normalize(text: str) -> str:
    """Lowercase the text and remove differences that do not change meaning.

    "5,000" becomes "5000", "15 percent" becomes "15%", typographic dashes
    and quotes become ASCII, and Markdown emphasis marks are removed.
    """
    out = unicodedata.normalize("NFKC", text or "").lower()
    out = out.translate(_DASHES).translate(_QUOTES)
    out = re.sub(r"[*_`#]", "", out)
    out = re.sub(r"(?<=\d),(?=\d{3}\b)", "", out)
    out = re.sub(r"\s*\b(per cent|percent)\b", "%", out)
    out = re.sub(r"(?<=\d)\s+%", "%", out)
    return re.sub(r"\s+", " ", out).strip()
