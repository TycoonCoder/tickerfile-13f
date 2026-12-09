"""What-changed bullets and the interpretation block. Plan section 8.

Status: skeleton. Phase 1 fills the bodies.

Fixed rules, not a model. Same input gives the same output, byte for byte. A rule
change bumps COPY_RULES, which is published as `meta.json` `copyRules`.

Bullets are selected in the table order of plan section 8.3 and capped at 6. The
interpretation takes the first matching shape in section 8.4, then up to two
sentences that each carry a number from the entry. Maximum 420 characters. If a
sentence does not fit, drop it; never truncate mid-sentence.

Language rules, section 8.5: no cause, no prediction, no "bought" or "sold", no
"because", "suggests", "likely", "will". Always attach the period to a claim.
"""

from __future__ import annotations

COPY_RULES = 1


def what_changed(entry: dict, view: str) -> list[str]:
    """Return the bullets for a stock or a fund entry. At most 6."""
    raise NotImplementedError("Phase 1")


def interpretation(entry: dict, view: str) -> str:
    """Return the paragraph for a stock or a fund entry. At most 420 characters."""
    raise NotImplementedError("Phase 1")


def format_shares(n: int) -> str:
    """3.61 billion, 12.3 million, or 1,234. Plan section 8.6."""
    raise NotImplementedError("Phase 1")


def format_value(n: int) -> str:
    """$928 billion, $412 million, or $8,400. Plan section 8.6."""
    raise NotImplementedError("Phase 1")


def format_percent(ratio: float) -> str:
    """One decimal place: 28.4%. Plan section 8.6."""
    raise NotImplementedError("Phase 1")
