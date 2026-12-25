"""Run the test: Bulbul speaks, we add noise, Saaras listens, we count what it misses."""
import argparse
import json
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hear import sarvam, score, sound


def plan(sentences, speakers, conditions=tuple(sound.CONDITIONS), voices=tuple(sound.VOICES)):
    return [dict(language=lang, index=i, text=t, speaker=s, voice=v, condition=c)
            for lang, texts in sentences.items() for i, t in enumerate(texts)
            for s in speakers for v in voices for c in conditions]


def estimate(trials, model):
    spoken = {(t["text"], t["speaker"]) for t in trials}
    chars = sum(len(text) for text, _ in spoken)
    minutes = len(trials) * (sound.LEAD + sound.TAIL + 3.5) / 60  # sentences run about 3.5 s
    return chars / 1000 * sarvam.RUPEES.get(model, 3.0) + minutes * sarvam.STT_RUPEES


def run(client, trials, model, workers=6):
    def one(t):
        speech = sound.from_wav(client.speak(t["text"], t["language"], t["speaker"], model))
        seed = zlib.crc32(f"{t['language']}/{t['index']}/{t['speaker']}".encode())
        wav = sound.to_wav(sound.clip(speech, t["condition"], t["voice"], seed))
        heard = client.listen(wav, t["language"])
        return dict(t, heard=heard, **score.errors(t["text"], heard))

    with ThreadPoolExecutor(workers) as pool:  # six at once stays under 150 requests a minute
        # Record each sentence once before its noisy versions need it.
        list(pool.map(lambda x: client.speak(*x, model), sorted({(t["text"], t["language"], t["speaker"]) for t in trials})))
        return list(pool.map(one, trials))


def report(rows):
    out = {"clips": len(rows), "voices": {}}
    for v in sorted({r["voice"] for r in rows}):
        part = [r for r in rows if r["voice"] == v]
        cell = {c: {k: sum(r[k] for r in g) / len(g) for k in ("word_error", "char_error", "heard_nothing")}
                for c in sound.CONDITIONS if (g := [r for r in part if r["condition"] == c])}
        out["voices"][v] = {"conditions": cell,
                            "before_minus_quiet": score.paired(part, "before", "quiet"),
                            "before_minus_after": score.paired(part, "before", "after")}
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--languages", nargs="*", help="for example hi-IN en-IN; all four by default")
    p.add_argument("--speakers", nargs="*", default=["shubh", "ishita"])
    p.add_argument("--model", default="bulbul:v3")
    p.add_argument("--first", type=int, help="only the first N sentences of each language")
    p.add_argument("--max-rupees", type=float, default=50, help="stop before spending more than this")
    p.add_argument("--out", type=Path, default=Path("out"))
    p.add_argument("--dry", action="store_true", help="show the plan and the cost, then stop")
    a = p.parse_args()
    sentences = json.loads(Path("sentences.json").read_text())
    sentences = {k: v[: a.first] for k, v in sentences.items() if not a.languages or k in a.languages}
    if not sentences:
        p.error("no such language in sentences.json")
    trials = plan(sentences, a.speakers)
    cost = estimate(trials, a.model)
    print(f"{len(trials)} clips, about ₹{cost:.0f} before the cache")
    if a.dry:
        return
    if cost > a.max_rupees:
        raise SystemExit(f"Over the ₹{a.max_rupees:.0f} limit. Raise it with --max-rupees.")
    client = sarvam.Sarvam()
    rows = run(client, trials, a.model)
    a.out.mkdir(exist_ok=True)
    (a.out / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    result = dict(report(rows), tts=a.model, stt="saaras:v4", speakers=a.speakers)
    (a.out / "report.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1), f"\n{client.calls} new API calls")


if __name__ == "__main__":
    main()
