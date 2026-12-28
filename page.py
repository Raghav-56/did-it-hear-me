"""Build docs/index.html from out/: a short result, a chart and clips you can play."""
import argparse
import html
import json
import shutil
import zlib
from pathlib import Path

from hear import sarvam, sound

NAMES = {"hi-IN": "Hindi", "en-IN": "English", "ta-IN": "Tamil", "bn-IN": "Bengali"}
CSS = """
:root{--ink:#1b1d22;--soft:#5b616e;--line:#dfe2e8;--bg:#fbfbf9;--bar:#2f6f8f;--hot:#c2512d}
@media(prefers-color-scheme:dark){:root{--ink:#eceef2;--soft:#a3aab8;--line:#343946;--bg:#14161b;--bar:#6fb3d2;--hot:#ec8a63}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 system-ui,"Noto Sans Devanagari","Noto Sans Tamil","Noto Sans Bengali",sans-serif}
main{max-width:46rem;margin:auto;padding:3rem 1.25rem}h1{font-size:2.1rem;line-height:1.15;margin:0 0 .5rem}h2{font-size:1.2rem;margin:2.5rem 0 .75rem}
.soft{color:var(--soft)}.row{display:grid;grid-template-columns:minmax(9rem,1fr) 2fr 3.5rem;gap:.75rem;align-items:center;margin:.5rem 0}
.track{height:.9rem;background:var(--line);border-radius:3px}.bar{height:100%;background:var(--bar);border-radius:3px}.before .bar{background:var(--hot)}
.clip{border-top:1px solid var(--line);padding:1rem 0}.clip p{margin:.3rem 0}audio{width:100%;height:2.4rem}
@media(max-width:34rem){.row{grid-template-columns:1fr 3.5rem}.track{grid-column:1/-1;grid-row:2}}
"""


LABELS = {"quiet": "No loud noise", "before": "Noise before the sentence", "after": "Same noise after the sentence", "over": "Same noise on top of it"}


def bars(cells):
    return "".join(f'<div class="row {c}"><span>{LABELS[c]}</span><div class="track"><div class="bar" style="width:{min(e, 1):.1%}"></div></div><b>{e:.0%}</b></div>'
                   for c, e in cells.items())


def answer(report, harder):
    """The two findings in words, taken from the numbers so the page cannot drift from the data."""
    d = report["voices"]["faint"]["before_minus_quiet"]
    easy = ("No, not for a voice you can hear." if d["high"] < 0.02 else "Yes." if d["low"] > 0 else "Unclear.")
    e, q = harder["char_error"], harder["before_minus_quiet"]
    hard = (f'But when the voice was buried in the room\'s hiss, a loud noise anywhere in the clip hurt: {e["quiet"]:.0%} of letters were wrong without it, '
            f'{e["before"]:.0%} with noise before the sentence and {e["after"]:.0%} with noise after it.') if q["low"] > 0 else "A voice buried in the room's hiss gave no clear effect either."
    return easy, hard


def audio(folder, name, x, label):
    (folder / name).write_bytes(sound.to_wav(x))
    return f'<audio controls preload="none" src="clips/{name}" aria-label="{html.escape(label)}"></audio>'


def rebuild(client, model, r, condition, voice):
    speech = sound.from_wav(client.speak(r["text"], r["language"], r["speaker"], model))
    return sound.clip(speech, condition, voice, zlib.crc32(f"{r['language']}/{r['index']}/{r['speaker']}".encode()))


def examples(rows, client, model, folder, bad, voice, show, boost=0):
    """One sentence per language: the largest rise in errors from the quiet clip to the `bad` one."""
    rows = [r for r in rows if r["voice"] == voice]
    by = {}
    for r in rows:
        by.setdefault((r["language"], r["index"], r["speaker"]), {})[r["condition"]] = r
    best = {}
    for k, v in by.items():
        rise = v[bad]["char_error"] - v["quiet"]["char_error"]
        if rise > 0 and rise > best.get(k[0], (0,))[0]:
            best[k[0]] = (rise, v)
    out = []
    for lang, (_, v) in best.items():
        out.append(f'<div class="clip"><p class="soft">{NAMES.get(lang, lang)}</p><p>Said: {html.escape(v["quiet"]["text"])}</p>')
        for c in show:
            out.append(f'<p><b>{LABELS[c]}:</b> {html.escape(v[c]["heard"]) or "<i>nothing</i>"}</p>')
            if not boost:
                out.append(audio(folder, f"{lang}-{c}.wav", rebuild(client, model, v[c], c, voice), LABELS[c]))
        if boost:
            x = rebuild(client, model, v["quiet"], "quiet", voice) * 10 ** (boost / 20)
            out.append('<p class="soft">The quiet clip, made much louder so you can hear it:</p>' + audio(folder, f"{lang}-buried.wav", x, "Quiet clip, made louder"))
        out.append("</div>")
    return "".join(out)


def build(rows, report, harder_rows, harder, client, dest):
    folder = dest / "clips"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    sound.VOICES["buried"] = harder["voice_db"]
    easy, hard = answer(report, harder)
    cells = lambda v: {c: x["char_error"] for c, x in report["voices"][v]["conditions"].items()}
    gap = harder["before_minus_after"]
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Did it hear me?</title><style>{CSS}</style></head><body><main>
<h1>Did it hear me?</h1><p>Does a loud noise just before you speak make Sarvam's speech recognition miss your words?</p>
<p><b>{easy}</b> {hard}</p>
<h2>Letters wrong, out of every 100 spoken</h2>
<h3>Normal voice</h3>{bars(cells("normal"))}<h3>Faint voice</h3>{bars(cells("faint"))}<h3>Voice buried in hiss (follow-up)</h3>{bars(harder["char_error"])}
<h2>Hear noise on top of the words</h2><p class="soft">Start at low volume: the noise is loud. These are the biggest differences we found, not typical ones.</p>
{examples(rows, client, report["tts"], folder, "over", "normal", ("quiet", "over"))}
<h2>What it wrote for the buried voice</h2><p class="soft">Again the biggest differences, not typical ones.</p>
{examples(harder_rows, client, report["tts"], folder, "before", "buried", ("quiet", "before", "after"), boost=40)}
<h2>What this suggests</h2><p>Noise after a sentence cannot disturb a listener that works from start to end, yet here it did nearly as much harm as noise before it. One possible reason is that the whole clip is turned down to suit its loudest part, which would push a very quiet voice out of reach. We can't see inside the model, so this is a guess. Noise before the sentence looked slightly worse than noise after it ({gap["mean"]:+.0%}, range {gap["low"]:+.0%} to {gap["high"]:+.0%}), but almost all of that gap came from Tamil. The harm also varied by language: English suffered most, and Bengali showed no clear harm. There were only eight sentences in each language.</p>
<h2>How it works</h2><p>Bulbul ({report["tts"]}) reads {len({(r["language"], r["index"]) for r in rows})} everyday sentences in Hindi, English, Tamil and Bengali. We add one second of noise before, after or on top of each one. Saaras ({report["stt"]}) writes down what it hears, and we count the letters it gets wrong. All versions of a sentence have the same length and the same speech.</p>
<p class="soft">Main test: {len(rows)} clips, two voices. Follow-up: {len(harder_rows)} clips, one voice, planned after seeing the main result. Its voice level was chosen from the quiet clips only. The voices are synthetic and the noise is plain hiss, so real rooms may differ.</p></main></body></html>"""
    (dest / "index.html").write_text(body)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out", type=Path, default=Path("out"))
    a.add_argument("--dest", type=Path, default=Path("docs"))
    a = a.parse_args()
    load = lambda name: json.loads((a.out / name).read_text())
    build(load("rows.json"), load("report.json"), load("harder-rows.json"), load("harder.json"), sarvam.Sarvam(), a.dest)
