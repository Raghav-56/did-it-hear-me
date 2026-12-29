"""Readings with known mistakes in them, for the accuracy check and for the example on a page."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .text import Page, similarity, units


@dataclass
class Reading:
    sentences: list[str]  # what gets spoken
    swapped: list[int] = field(default_factory=list)
    dropped: list[int] = field(default_factory=list)


def with_slips(page: Page, every: int = 9) -> Reading:
    """The page with about one word in `every` swapped or dropped, the same way each time."""
    reading = Reading([])
    spoken: dict[int, list[str]] = defaultdict(list)
    size = Counter(word.sentence for word in page.words)
    since = every // 2
    for word in page.words:
        since += 1
        text = word.text
        if since >= every and len(units(word.core)) >= 4:
            since = 0
            if (len(reading.swapped) + len(reading.dropped)) % 3 == 2 and size[
                word.sentence
            ] > 1:  # a sentence cannot be left out whole
                reading.dropped.append(word.i)
                continue
            others = [w.core for w in page.words if similarity(w.core, word.core) < 0.4 and len(units(w.core)) >= 4]
            if others:
                text = text.replace(word.core, others[word.i % len(others)])
                reading.swapped.append(word.i)
        spoken[word.sentence].append(text)
    reading.sentences = [" ".join(spoken[k]) for k in sorted(spoken)]
    return reading
