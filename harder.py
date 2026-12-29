"""Follow-up: is a voice buried in room hiss missed more often after a loud noise?

The main test was easy for Saaras, so this one lowers the voice until it struggles without any loud noise.
Rule fixed in advance: use the first level where 5% to 60% of letters are wrong in quiet clips."""
import json
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hear import sarvam, score, sound

LEVELS = (-70, -73, -67)  # dB; the room hiss is at -65


def clips(client, sentences, db, conditions):
    sound.VOICES["buried"] = db

    def one(job):
        lang, i, text, c = job
        speech = sound.from_wav(client.speak(text, lang, "shubh", "bulbul:v3"))
        wav = sound.to_wav(sound.clip(speech, c, "buried", zlib.crc32(f"{lang}/{i}/shubh".encode())))
        heard = client.listen(wav, lang)
        return dict(language=lang, index=i, speaker="shubh", voice="buried", condition=c, text=text, heard=heard, **score.errors(text, heard))

    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(one, [(lang, i, t, c) for lang, ts in sentences.items() for i, t in enumerate(ts) for c in conditions]))


def main():
    client, sentences = sarvam.Sarvam(), json.loads(Path("sentences.json").read_text())
    for db in LEVELS:
        quiet = clips(client, sentences, db, ["quiet"])
        error = sum(r["char_error"] for r in quiet) / len(quiet)
        print(f"{db} dB: {error:.1%} of letters wrong in quiet clips")
        if 0.05 <= error <= 0.6:
            break
    else:
        raise SystemExit("No level met the rule")
    rows = quiet + clips(client, sentences, db, ["before", "after"])
    result = {"voice_db": db, "room_db": sound.ROOM_DB,
              "char_error": {c: sum(r["char_error"] for r in rows if r["condition"] == c) / len(quiet) for c in ("quiet", "before", "after")},
              "before_minus_quiet": score.paired(rows, "before", "quiet"), "before_minus_after": score.paired(rows, "before", "after")}
    Path("out").mkdir(exist_ok=True)
    Path("out/harder-rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    Path("out/harder.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1), f"\n{client.calls} new API calls")


if __name__ == "__main__":
    main()
