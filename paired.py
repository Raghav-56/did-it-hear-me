"""Run python paired.py out/harder-rows.json or python paired.py out/rows.json offline."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from hear import score


def audit(rows):
    """Recompute saved scores and check the matched design before resampling."""
    if not rows:
        raise ValueError("empty experiment")
    texts = {}
    groups = defaultdict(list)
    seen = set()
    conditions = {r["condition"] for r in rows}
    if conditions not in ({"quiet", "before", "after"}, {"quiet", "before", "after", "over"}):
        raise ValueError("unexpected condition set")
    for r in rows:
        sentence = r["language"], r["index"]
        if texts.setdefault(sentence, r["text"]) != r["text"]:
            raise ValueError("inconsistent reference")
        key = sentence, r["speaker"], r["voice"], r["condition"]
        if key in seen:
            raise ValueError("duplicate observation")
        seen.add(key)
        for field, value in score.errors(r["text"], r["heard"]).items():
            if r[field] != value:
                raise ValueError(f"inconsistent {field}")
        groups[r["voice"]].append(r)
    result = {}
    for voice, part in sorted(groups.items()):
        speakers = {r["speaker"] for r in part}
        if len(part) != len(texts) * len(speakers) * len(conditions):
            raise ValueError("incomplete design")
        result[voice] = {"overall": summarize(part)}
        languages = sorted({r["language"] for r in part})
        result[voice]["without_language"] = {
            lang: score.paired([r for r in part if r["language"] != lang], "before", "after")
            for lang in languages if len(languages) > 1
        }
        for lang in languages:
            result[voice][lang] = summarize([r for r in part if r["language"] == lang])
    return result


def timing(rows):
    """Count matched transcript outcomes and omit one whole sentence at a time."""
    pairs = defaultdict(dict)
    for r in rows:
        pairs[r["language"], r["index"], r["speaker"]][r["condition"]] = r

    empty = dict(both=0, before_only=0, after_only=0, neither=0)
    changes = defaultdict(list)
    for (lang, index, _), pair in sorted(pairs.items()):
        before, after = pair["before"], pair["after"]
        b, a = before["heard_nothing"], after["heard_nothing"]
        if b and a:
            empty["both"] += 1
        elif b:
            empty["before_only"] += 1
        elif a:
            empty["after_only"] += 1
        else:
            empty["neither"] += 1
        changes[lang, index].append(before["char_error"] - after["char_error"])

    deltas = {key: fmean(values) for key, values in changes.items()}
    result = {"empty_pairs": empty, "leave_one_sentence_out": None}
    if len(deltas) > 1:
        total = sum(deltas.values())
        result["leave_one_sentence_out"] = [
            {"language": lang, "index": index,
             "before_minus_after": (total - delta) / (len(deltas) - 1)}
            for (lang, index), delta in deltas.items()
        ]
    return result


def summarize(rows):
    conditions = sorted({r["condition"] for r in rows})
    counts = {}
    for condition in conditions:
        part = [r for r in rows if r["condition"] == condition]
        counts[condition] = {"clips": len(part), "empty": sum(r["heard_nothing"] for r in part)}
    pairs = [(c, "quiet") for c in conditions if c != "quiet"] + [("before", "after")]
    return {"counts": counts, "timing": timing(rows), "char_error_delta": {
        f"{a}_minus_{b}": score.paired(rows, a, b) for a, b in pairs
    }}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(json.loads(args.rows.read_text(encoding="utf-8"))), indent=2))
