"""Word errors and paired comparisons."""
import unicodedata

import numpy as np


def words(text):
    # Keep letters, vowel signs and digits; drop punctuation. NFKC joins equivalent Indic spellings.
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(c if unicodedata.category(c)[0] in "LMN" else "" if c in "'’\u200c\u200d" else " " for c in text)
    return text.split()


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def errors(truth, heard):
    """Share of words wrong and share of characters wrong. Characters are kinder to joined words."""
    t, h = words(truth), words(heard)
    chars = "".join(t)
    return {
        "word_error": distance(t, h) / len(t),
        "char_error": distance(chars, "".join(h)) / len(chars),
        "heard_nothing": not h,
    }


def paired(rows, a, b, key="char_error", draws=10000):
    """Mean of a minus b on the same sentence, with a 95% bootstrap range over sentences."""
    by = {}
    for r in rows:
        by.setdefault((r["language"], r["index"], r["speaker"]), {})[r["condition"]] = r[key]
    if not by or any(a not in v or b not in v for v in by.values()):
        raise ValueError("incomplete pairs")
    names = sorted({k[:2] for k in by})  # voices reading one sentence stay together
    d = np.array([np.mean([v[a] - v[b] for k, v in by.items() if k[:2] == n]) for n in names])
    boot = d[np.random.default_rng(0).integers(len(d), size=(draws, len(d)))].mean(axis=1)
    return {"mean": float(d.mean()), "low": float(np.percentile(boot, 2.5)), "high": float(np.percentile(boot, 97.5)), "sentences": len(d)}
