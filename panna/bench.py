#!/usr/bin/env python3
"""A bigger accuracy test than `start.py accuracy`: new pages, more voices, noise, and stumbles.

    python3 bench.py run dev         read the two pages used for tuning
    python3 bench.py run held-out    read the two pages kept back until tuning is over
    python3 bench.py run book        the same two pages, translated in formal, book-like language
    python3 bench.py score FILE ...  count again from saved results, with no key and at no cost

`run` needs the key in .env. Each part takes some minutes and about Rs 190, prints what it
spent, and stops by itself at Rs 260. Everything Saaras wrote is saved in results/, so a
change to how Kaan marks words can be scored again without calling Sarvam.

The four pages were written in English for this test, by Claude, and put into ten languages
by Mayura. For dev and held-out it was asked for everyday language, which came back with many
English words left in English letters, harder than most books. All the readers are Bulbul's synthetic voices. For each page and voice there are
three readings:

    plain      as printed; anything flagged is a mistake
    slips      about one word in nine swapped for another or left out; those should be flagged
    stumbles   words said twice, begun and begun again, or a few words gone back over, with
               every word right in the end; anything flagged is a mistake

The first voice's plain and slips readings are also heard with room hiss, and again with
three other people talking, both 10 dB below the reader.
"""

from __future__ import annotations

import array
import asyncio
import io
import json
import math
import os
import random
import subprocess
import sys
import time
import wave
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
RATE = 16000
BELOW = 10.0  # dB
STOP_AT = 260.0  # rupees for one part
AT_ONCE = 8

PAGES = {
    "dev": {
        "rain": "The rain began just after lunch. Leela pulled the clothes off the line and ran inside. "
        "Her brother was already at the window, counting the drops on the glass.\n"
        "By evening the lane had turned into a small river. A paper boat came past, then another. "
        "Leela laughed, because she knew who was making them. Her neighbour waved from his balcony.",
        "bridge": "The old bridge was built by people whose names nobody remembers. It has stood through many floods. "
        "Every morning farmers cross it with vegetables and milk.\n"
        "Last year the engineers came to measure its stones. They found that it was still strong. "
        "The village asked them to repair the railing and leave everything else as it was.",
    },
    "held-out": {
        "clock": "Grandfather's clock stopped on a Tuesday. He opened the back with a small knife and looked inside. "
        "A spider had made its home between two wheels.\n"
        "He did not want to hurt it. He carried it to the garden on a leaf and cleaned the wheels with oil. "
        "That night the clock struck nine, and everyone in the house looked up and smiled.",
        "mango": "The mango tree behind the school belongs to everyone. In summer the older children climb it and the "
        "younger ones wait below with their bags open.\n"
        "One year a storm broke its largest branch. The teacher planted a piece of it near the gate. "
        "Now there are two trees, and the second one is almost as tall as the wall.",
    },
}
PAGES["book"] = PAGES["held-out"]
VOICES = ("shubh", "priya", "ritu", "simran")  # Bulbul v3 voices, one a page, beside each language's own voice


def the_key() -> None:
    """Start again inside Kaan's own Python, with the settings from .env, as start.py does."""
    import start

    start.install()
    if os.environ.get("PANNA_BENCH") != "1":
        env = start.settings() | {"PANNA_BENCH": "1"}
        sys.exit(subprocess.run([str(start.PYTHON), str(HERE / "bench.py"), *sys.argv[1:]], env=env).returncode)


# --- readings ---------------------------------------------------------------------


def stumble(page) -> tuple[list[str], int]:
    """Every word right in the end, but not in one go. Returns the sentences and how many stumbles."""
    by_sentence = defaultdict(list)
    for word in page.words:
        by_sentence[word.sentence].append(word.text)
    made, kind, sentences = 0, 0, []
    for number in sorted(by_sentence):
        words, said, since = by_sentence[number], [], 4
        for i, word in enumerate(words):
            since += 1
            if since >= 7 and len(word) >= 4:
                since, made = 0, made + 1
                if kind % 3 == 0:  # the word twice
                    said += [word.strip("।.,!?") + ",", word]
                elif kind % 3 == 1:  # back over the last two words
                    said += [word.strip("।.,!?") + ",", *words[max(0, i - 2) : i + 1]]
                else:  # begun, and begun again
                    said += [word[: max(2, len(word) // 2)] + "...", word]
                kind += 1
            else:
                said.append(word)
        sentences.append(" ".join(said))
    return sentences, made


def clips_of(sentences: list[str]) -> list[str]:
    """Two or three sentences to a clip, about what fits between two breaths of a quick reader."""
    clips, now = [], ""
    for sentence in sentences:
        if now and len(now) + len(sentence) > 170:
            clips.append(now)
            now = ""
        now = f"{now} {sentence}".strip()
    return [*clips, now] if now else clips


# --- sound ------------------------------------------------------------------------


def samples(wav: bytes) -> array.array:
    with wave.open(io.BytesIO(wav)) as clip:
        assert clip.getframerate() == RATE and clip.getsampwidth() == 2, "not 16 kHz, 16 bit"
        data = array.array("h", clip.readframes(clip.getnframes()))
        return data[:: clip.getnchannels()]


def to_wav(data) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setparams((1, 2, RATE, 0, "NONE", ""))
        clip.writeframes(array.array("h", (max(-32768, min(32767, round(x))) for x in data)).tobytes())
    return out.getvalue()


def level(data) -> float:
    return math.sqrt(sum(x * x for x in data) / max(1, len(data))) or 1.0


def under(voice, noise) -> bytes:
    gain = level(voice) / level(noise) * 10 ** (-BELOW / 20)
    return to_wav([v + gain * n for v, n in zip(voice, noise, strict=True)])


def hiss(length: int, seed: str) -> list[float]:
    noise = random.Random(seed)
    return [noise.gauss(0, 1000) for _ in range(length)]


def others_talking(length: int, others: list) -> list[float]:
    mix = [0.0] * length
    for k, other in enumerate(others):
        loud = level(other)
        for i in range(length):
            mix[i] += other[(i + k * 7919) % len(other)] / loud
    return mix


# --- running ----------------------------------------------------------------------


async def run(part: str) -> Path:
    from panna.config import LANGUAGES, from_env
    from panna.sarvam import FAILURES, Sarvam, SarvamError, _explain
    from panna.slips import with_slips
    from panna.text import split_page

    sarvam = Sarvam(from_env())
    spent = defaultdict(float)
    gate = asyncio.Semaphore(AT_ONCE)

    def meter(product: str, rupees: float) -> None:
        spent[product] += rupees

    async def call(ask):
        """One call, tried again while Sarvam is busy."""
        for wait in (5, 15, 30, 60, None):
            if sum(spent.values()) > STOP_AT:
                raise RuntimeError(f"stopped at Rs {STOP_AT:.0f}")
            try:
                async with gate:
                    return await ask()
            except SarvamError as error:
                if wait is None or error.code not in ("sarvam_busy", "sarvam_slow", "sarvam_unreachable"):
                    raise
                await asyncio.sleep(wait)

    async def formal(text: str, source: str, target: str, meter) -> str:
        try:
            result = await sarvam._sdk.text.translate(
                input=text, source_language_code=source, target_language_code=target,
                model=sarvam.settings.translate_model, mode="formal",
            )  # fmt: skip
        except FAILURES as error:
            raise _explain(error) from error
        meter("mayura", len(text) * 2 / 1000)
        return result.translated_text

    async def page_in(name: str, english: str, code: str) -> str:
        if code == "en-IN":
            return english
        ask = formal if part == "book" else sarvam.translate
        parts = [await call(lambda p=p: ask(p, "en-IN", code, meter)) for p in english.split("\n")]
        return "\n".join(" ".join(p.split()) for p in parts)

    async def hear(wavs: list[bytes], code: str) -> list:
        async def one(wav: bytes):
            seconds = len(wav) / 2 / RATE
            if seconds > 29.5:
                return None
            words = await call(lambda: sarvam.listen(wav, seconds, code, meter, verbatim=True))
            return {"seconds": round(seconds, 2), "words": [[w.text, w.start, w.end] for w in words]}

        return await asyncio.gather(*(one(w) for w in wavs))

    async def reading(code: str, name: str, text: str, k: int) -> list[dict]:
        page = split_page(text)
        slips = with_slips(page)
        stumbled, stumbles = stumble(page)
        kinds = {"plain": page.sentences, "slips": slips.sentences, "stumbles": stumbled}
        model, own = sarvam.settings.voice_for(code)
        rows, spoken = [], {}
        for who, (tts, voice) in enumerate(((model, own), ("bulbul:v3", VOICES[k % len(VOICES)]))):
            for kind, sentences in kinds.items():
                texts = clips_of(sentences)
                wavs = await asyncio.gather(
                    *(
                        call(lambda t=t, tts=tts, voice=voice: sarvam._speak(t, code, 1.0, meter, True, tts, voice))
                        for t in texts
                    )
                )
                spoken[who, kind] = [samples(w) for w in wavs]
                rows.append(
                    {"voice": voice, "kind": kind, "noise": "none", "said": texts, "heard": await hear(wavs, code)}
                )
        rest = [clip for (who, _), clips in spoken.items() if who == 1 for clip in clips]
        for kind in ("plain", "slips"):
            for noise in ("hiss", "talking"):
                mixed = []
                for i, clip in enumerate(spoken[0, kind]):
                    seed = f"{code} {name} {kind} {i}"
                    bed = (
                        hiss(len(clip), seed)
                        if noise == "hiss"
                        else others_talking(len(clip), random.Random(seed).sample(rest, min(3, len(rest))))
                    )
                    mixed.append(await asyncio.to_thread(under, clip, bed))
                rows.append(
                    {"voice": own, "kind": kind, "noise": noise, "said": clips_of(kinds[kind]),
                     "heard": await hear(mixed, code)}
                )  # fmt: skip
        for row in rows:
            row |= {"language": code, "page": name, "text": text, "stumbles": stumbles}
            if row["kind"] == "slips":
                row |= {"swapped": slips.swapped, "dropped": slips.dropped}
        print(
            f"  {LANGUAGES[code].name}, {name}: done, Rs {sum(spent.values()):.0f} so far", file=sys.stderr, flush=True
        )
        return rows

    async def language(k: int, code: str) -> list[dict]:
        rows = []
        for n, (name, english) in enumerate(PAGES[part].items()):
            try:
                rows += await reading(code, name, await page_in(name, english, code), k + n)
            except (SarvamError, RuntimeError) as error:
                print(f"  {LANGUAGES[code].name}, {name}: failed ({error})", file=sys.stderr, flush=True)
        return rows

    began = time.time()
    found = await asyncio.gather(*(language(k, code) for k, code in enumerate(LANGUAGES)))
    await sarvam.close()
    RESULTS.mkdir(exist_ok=True)
    file = RESULTS / f"bench-{part}.json"
    rows = [row for rows in found for row in rows]
    about = {
        "part": part, "day": time.strftime("%Y-%m-%d"), "minutes": round((time.time() - began) / 60, 1),
        "rupees": {k: round(v, 2) for k, v in spent.items()}, "rows": rows,
    }  # fmt: skip
    file.write_text(json.dumps(about, ensure_ascii=False, indent=0))
    print(f"\nSaved {file.name}. Spent about Rs {sum(spent.values()):.0f}.\n")
    return file


# --- counting ---------------------------------------------------------------------


def flagged(row: dict) -> tuple[set[int], object, object]:
    from panna.align import MISS, SKIP, Follower, Heard
    from panna.text import split_page

    page = split_page(row["text"])
    follower, clock = Follower(page.words), 0.0
    for clip in row["heard"]:
        if clip is None:
            continue
        follower.hear(
            [Heard(t, None if s is None else s + clock, None if e is None else e + clock) for t, s, e in clip["words"]]
        )
        clock += clip["seconds"] + 0.5
    return {i for i, m in enumerate(follower.marks) if m.status in (MISS, SKIP) or i >= follower.cursor}, page, follower


def score(files: list[Path], show: bool) -> None:
    from panna.config import LANGUAGES

    totals = defaultdict(lambda: defaultdict(int))
    for file in files:
        for row in json.loads(file.read_text())["rows"]:
            if any(clip is None for clip in row["heard"]):
                continue  # a clip too long to send: that reading is not counted
            marks, page, follower = flagged(row)
            made = set(row.get("swapped", []) + row.get("dropped", []))
            for group in (f"{row['kind']}, {row['noise']}", LANGUAGES[row["language"]].name, "all"):
                t = totals[group]
                t["good words"] += len(page.words) - len(made)
                t["wrongly flagged"] += len(marks - made)
                t["slips"] += len(made)
                t["caught"] += len(marks & made)
                t["readings"] += 1
            if show:
                for i in sorted(marks - made) + sorted(made - marks):
                    print(
                        f"{'FALSE' if i not in made else 'MISSED'}\t{row['language']}\t{row['page']}\t{row['voice']}\t"
                        f"{row['kind']}/{row['noise']}\t{page.words[i].core}\t{follower.marks[i].status}\t"
                        f"{follower.marks[i].heard}"
                    )
    print("| | Readings | Good words | Wrongly flagged | Slips | Caught |\n| --- | ---: | ---: | ---: | ---: | ---: |")
    for group, t in totals.items():
        share = f"{t['wrongly flagged']} ({100 * t['wrongly flagged'] / max(1, t['good words']):.1f}%)"
        caught = f"{t['caught']} ({100 * t['caught'] / t['slips']:.0f}%)" if t["slips"] else ""
        print(f"| {group} | {t['readings']} | {t['good words']} | {share} | {t['slips'] or ''} | {caught} |")


def main() -> None:
    sys.path.insert(0, str(HERE))
    args = sys.argv[1:]
    if args[:1] == ["run"] and args[1:] and args[1] in PAGES:
        the_key()
        score([asyncio.run(run(args[1]))], show=False)
    elif args[:1] == ["score"] and args[1:]:
        score([Path(a) for a in args[1:] if a != "--show"], show="--show" in args)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
