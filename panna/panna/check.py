"""Check Panna against the real Sarvam API, from the command line.

    python -m panna.check                 one small call to each product (about Rs 3)
    python -m panna.check --accuracy      how often Panna flags the wrong word, in all 11 languages
    python -m panna.check --accuracy hi-IN ta-IN

It exits with 0 when everything answered, 1 when something did not, and 3 when Sarvam
turned the key away, so start.py knows to ask for it again.

The accuracy check makes its own test readings. Bulbul reads a sample page twice:
once exactly as printed, and once with known slips, where one word is swapped for
another or left out. Saaras transcribes both and Panna marks them. Anything flagged
in the first reading is a false alarm; any slip not flagged in the second is a miss.
A clear synthetic voice is easier than a person in a noisy room, so read the result
as the best case.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import logging
import sys
import time
import wave
from collections import defaultdict
from datetime import date
from pathlib import Path

from .align import MISS, SKIP, Follower
from .config import LANGUAGES, Settings, from_env
from .samples import SAMPLES
from .sarvam import Sarvam, SarvamError
from .slips import Reading, with_slips
from .text import Page, clean_parsed, split_page

PICTURE = Path(__file__).with_name("check_page.jpg")  # the Hindi sample, typeset like a book page


def wav_seconds(data: bytes) -> float:
    with wave.open(io.BytesIO(data)) as clip:
        return clip.getnframes() / clip.getframerate()


async def mark(sarvam: Sarvam, page: Page, reading: Reading, language: str, meter) -> set[int]:
    """Speak a reading, listen to it, and return the words Panna would flag."""
    follower = Follower(page.words)
    clock = 0.0
    for sentence in reading.sentences:
        audio, _ = await sarvam.speak(sentence, language, 1.0, meter, wav=True)
        seconds = wav_seconds(audio)
        if seconds > 29.5:
            print(f"  (skipped a {seconds:.0f} second sentence)", file=sys.stderr)
            continue
        heard = await sarvam.listen(audio, seconds, language, meter, verbatim=True)
        for word in heard:
            if word.start is not None and word.end is not None:
                word.start, word.end = word.start + clock, word.end + clock
        follower.hear(heard)
        clock += seconds + 0.5
    # Words after the last one placed were spoken too, so count them as passed over.
    return {i for i, m in enumerate(follower.marks) if m.status in (MISS, SKIP) or i >= follower.cursor}


async def accuracy(sarvam: Sarvam, languages: list[str], meter) -> list[dict]:
    async def one(code: str) -> dict:
        page = split_page(SAMPLES[code]["text"])
        slips = with_slips(page)
        plain = await mark(sarvam, page, Reading(page.sentences), code, meter)
        flagged = await mark(sarvam, page, slips, code, meter)
        made = set(slips.swapped + slips.dropped)
        return {
            "language": LANGUAGES[code].name,
            "words": len(page.words),
            "false_alarms": len(plain),
            "slips": len(made),
            "caught": len(made & flagged),
            "extra": len(flagged - made),
            "examples": [page.words[i].core for i in sorted(plain)][:4],
        }

    rows = []
    for code in languages:  # one at a time keeps well inside the rate limits
        try:
            rows.append(await one(code))
            print(f"  {rows[-1]['language']}: done", file=sys.stderr)
        except SarvamError as error:
            print(f"  {LANGUAGES[code].name}: failed ({error.code}: {error})", file=sys.stderr)
    return rows


def accuracy_table(rows: list[dict]) -> str:
    lines = [
        "| Language | Words read | Flagged by mistake | Slips made | Slips caught | Mistaken flags among slips |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        lines.append(
            f"| {r['language']} | {r['words']} | {r['false_alarms']} | {r['slips']} | {r['caught']} | {r['extra']} |"
        )
    if rows:
        total = {k: sum(r[k] for r in rows) for k in ("words", "false_alarms", "slips", "caught", "extra")}
        lines.append("| **All** | " + " | ".join(str(total[k]) for k in total) + " |")
        lines.append("")
        lines.append(
            f"False alarms: {100 * total['false_alarms'] / total['words']:.1f}% of words. "
            f"Slips caught: {100 * total['caught'] / max(1, total['slips']):.0f}%."
        )
        examples = [f"{r['language']}: {', '.join(r['examples'])}" for r in rows if r["examples"]]
        if examples:
            lines.append("")
            lines.append("Words flagged by mistake. " + ". ".join(examples) + ".")
    return "\n".join(lines)


TABLE_START, TABLE_END = "<!-- accuracy -->", "<!-- /accuracy -->"


def put_in_readme(readme: Path, table: str, day: date) -> bool:
    """Replace whatever stands between the two marks, so running the check again updates the table."""
    text = readme.read_text(encoding="utf-8")
    before, start, rest = text.partition(TABLE_START)
    _, end, after = rest.partition(TABLE_END)
    if not start or not end:
        return False
    note = f"Measured on {day.day} {day:%B %Y} against the live Sarvam API."
    readme.write_text(f"{before}{start}\n{note}\n\n{table}\n{end}{after}", encoding="utf-8")
    return True


def silence(seconds: float) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", ""))
        clip.writeframes(bytes(int(32000 * seconds)))
    return out.getvalue()


# What the reader loses while a product is not answering. Everything else goes on working.
WITHOUT = {
    "Saaras": "Panna cannot follow you as you read. Nothing else is worth trying until this works.",
    "Bulbul": "no spoken sentences, words or questions. Reading and recall still work.",
    "Sarvam 105B": "no questions after a page, and no word meanings. Reading still works.",
    "Sarvam Prism": "spoken answers cannot be scored. Reading still works.",
    "Document AI": "no pages from photos. The sample pages and typed or pasted text still work.",
    "Mayura": "no sentence translations.",
    "Dictate": "no spoken margin notes. Typed ones still work.",
}
HOPELESS = {
    "bad_key": "Sarvam did not accept this key, so the other checks would fail too.",
    "no_credits": "This account has no credits left, so the other checks would fail too.",
    "sarvam_unreachable": "Sarvam could not be reached. Check the internet connection, a VPN or a proxy.",
}


async def smoke(sarvam: Sarvam, meter, photo: bytes | None) -> dict[str, str]:
    """Call every product once. Returns the ones that failed, with the reason."""
    text = SAMPLES["hi-IN"]["text"]
    page = split_page(text)
    sentence = page.sentences[0]
    in_sentence = sum(word.sentence == 0 for word in page.words)
    kept: dict[str, bytes] = {}

    async def bulbul() -> str:
        kept["wav"], used = await sarvam.speak(sentence, "hi-IN", 1.0, meter, wav=True)
        said = f"spoke for {wav_seconds(kept['wav']):.1f} seconds"
        wanted = sarvam.settings.voice_for("hi-IN")
        if used != wanted:
            said += f". The voice {wanted[1]} was refused, so {used[1]} of {used[0]} spoke instead"
        return said

    def clip() -> tuple[bytes, float]:
        sound = kept.get("wav") or silence(1)
        return sound, wav_seconds(sound)

    async def saaras() -> str:
        heard = await sarvam.listen(*clip(), "hi-IN", meter, verbatim=True)
        if "wav" not in kept:
            return "took a silent clip; with Bulbul down there was no speech to try"
        follower = Follower(page.words)
        follower.hear(heard)
        said = " ".join(h.text for h in heard)
        if follower.cursor < in_sentence / 2:
            raise SarvamError("not_followed", f"heard: {said or 'nothing'}")
        timed = sum(h.start is not None for h in heard)
        return f"followed {follower.cursor} of {in_sentence} words, {timed} with times. Heard: {said}"

    async def dictate() -> str:
        return await sarvam.dictate(*clip(), "hi-IN", meter) or "took the clip and heard nothing in it"

    async def mayura() -> str:
        return await sarvam.translate(sentence, "hi-IN", "en-IN", meter)

    async def questions() -> str:
        made = await sarvam.questions(text, "hi-IN", meter)
        if not made["questions"]:
            raise SarvamError("no_questions", "it answered, but no question quoted the page")
        return f"{len(made['questions'])} questions. The first: {made['questions'][0]['question']}"

    async def prism() -> str:
        ask = ("मीरा कहाँ गई?", "पुरानी किताबों की दुकान में")
        good = await sarvam.grade(text, *ask, "She went to an old bookshop", meter)
        bad = await sarvam.grade(text, *ask, "मुझे याद नहीं", meter)
        if not good.score > bad.score:
            raise SarvamError("odd_grades", f"a right answer got {good.score:.2f} and a blank one {bad.score:.2f}")
        return f"a right answer got {good.score:.2f} of 3, a blank one {bad.score:.2f}"

    async def document_ai() -> str:
        picture = photo or PICTURE.read_bytes()
        kind = "image/png" if picture.startswith(b"\x89PNG") else "image/jpeg"
        job = await sarvam.scan_start(picture, kind, "hi-IN", meter)
        for _ in range(40):
            markup = await sarvam.scan_text(job)
            if markup is not None:
                break
            await asyncio.sleep(2)
        else:
            raise SarvamError("sarvam_slow", "still reading the picture after 80 seconds")
        found = split_page(clean_parsed(markup)).words
        if not found:
            raise SarvamError("no_text_found", "it answered, but with no text")
        if photo:
            return f"{len(found)} words: {' '.join(w.text for w in found[:15])}"
        read = {w.core for w in found}
        right = sum(w.core in read for w in page.words)
        return f"read {right} of {len(page.words)} words of a test picture"

    failed: dict[str, str] = {}
    for tried, (name, step) in enumerate((
        ("Bulbul", bulbul), ("Saaras", saaras), ("Sarvam 105B", questions), ("Sarvam Prism", prism),
        ("Document AI", document_ai), ("Mayura", mayura), ("Dictate", dictate),
    )):  # fmt: skip
        started = time.perf_counter()
        try:
            result = await step()
            print(f"ok      {name:13}{time.perf_counter() - started:5.1f}s  {result}", flush=True)
        except Exception as error:  # a surprise in one product should not hide the others
            code = error.code if isinstance(error, SarvamError) else type(error).__name__
            if code == "bad_key" and (tried == 0 or tried > len(failed)):
                code = "not_allowed"  # one refusal may be about the product; the key is wrong when the next refuses too
            failed[name] = code
            print(f"FAILED  {name:13}{time.perf_counter() - started:5.1f}s  {code}: {error}", flush=True)
            if code in HOPELESS:
                print(f"\n{HOPELESS[code]}")
                return failed
            print(f"        Without it: {WITHOUT[name]}", flush=True)
    if failed:
        print("\nSomething did not answer. The rest of Panna works, so it is still worth opening.")
    else:
        print("\nAll seven Sarvam products answered.")
    return failed


async def run(settings: Settings, args: argparse.Namespace) -> int:
    if not settings.api_key:
        print("There is no key yet. Run python3 start.py, or put SARVAM_API_KEY in .env.")
        return 3
    spent: dict[str, float] = defaultdict(float)

    def meter(product: str, rupees: float) -> None:
        spent[product] += rupees

    sarvam = Sarvam(settings)
    try:
        if args.accuracy is None:
            photo = open(args.photo, "rb").read() if args.photo else None  # noqa: SIM115
            print("Trying each Sarvam product once, for about Rs 3 of credit in all.\n")
            failed = await smoke(sarvam, meter, photo)
            if "bad_key" in failed.values():  # only when nothing at all took the key
                return 3
            good = not failed
        else:
            rows = await accuracy(sarvam, args.accuracy or list(LANGUAGES), meter)
            good = bool(rows)
            table = accuracy_table(rows)
            print(table)
            # A partial table, or one from the stand-in, has no place in the README.
            whole = len(rows) == len(LANGUAGES) and not settings.demo
            if args.readme and not whole:
                print(
                    f"\n{args.readme.name} was left alone: it takes only a table with every language.", file=sys.stderr
                )
            elif args.readme:
                done = put_in_readme(args.readme, table, date.today())
                where = (
                    f"is now in {args.readme.name}" if done else f"found no {TABLE_START} mark in {args.readme.name}"
                )
                print(f"\nThis table {where}.", file=sys.stderr)
    finally:
        await sarvam.close()
    print(f"\nEstimated cost: Rs {sum(spent.values()):.2f}", file=sys.stderr)
    return 0 if good else 1


def main() -> None:
    logging.getLogger("panna.sarvam").setLevel(logging.ERROR)  # each line below already says what went wrong
    parser = argparse.ArgumentParser(prog="python -m panna.check", description=__doc__.split("\n")[0])
    parser.add_argument("--accuracy", nargs="*", choices=list(LANGUAGES), metavar="CODE", help="languages, or all")
    parser.add_argument(
        "--readme", type=Path, help="a README to put the accuracy table in, once it covers every language"
    )
    parser.add_argument("--photo", help="a JPG or PNG of a printed Hindi page, for the Document AI check")
    sys.exit(asyncio.run(run(from_env(), parser.parse_args())))


if __name__ == "__main__":
    main()
