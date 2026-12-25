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


def headline(report):
    d = report["voices"]["faint"]["before_minus_quiet"]
    span = f"{d['low']:+.0%} to {d['high']:+.0%}"
    if d["low"] > 0:
        return f"Yes, for faint voices: {d['mean']:.0%} more of the letters were wrong after a loud noise (range {span})."
    if d["high"] < 0:
        return f"No. Faint voices were heard slightly better after a loud noise ({d['mean']:+.0%}, range {span})."
    return f"No clear effect for faint voices ({d['mean']:+.0%}, range {span})."


def chart(report):
    out = []
    for v in ("faint", "normal"):
        cells = report["voices"][v]["conditions"]
        out.append(f"<h3>{v.capitalize()} voice</h3>")
        for c, text in sound.CONDITIONS.items():
            e = cells[c]["char_error"]
            out.append(f'<div class="row {c}"><span>{text}</span><div class="track"><div class="bar" style="width:{min(e, 1):.1%}"></div></div><b>{e:.0%}</b></div>')
    return "".join(out)


def clips(rows, client, model, folder, count=4):
    """The clearest failures after noise, one per language where possible, next to the quiet version."""
    key = lambda r: (r["language"], r["index"], r["speaker"], r["voice"])
    quiet = {key(r): r for r in rows if r["condition"] == "quiet"}
    worst = sorted((r for r in rows if r["condition"] == "before"), key=lambda r: quiet[key(r)]["char_error"] - r["char_error"])
    picked = []
    for r in worst:
        if r["language"] not in {p["language"] for p in picked} and len(picked) < count:
            picked.append(r)
    out = []
    for n, r in enumerate(picked):
        speech = sound.from_wav(client.speak(r["text"], r["language"], r["speaker"], model))
        seed = zlib.crc32(f"{r['language']}/{r['index']}/{r['speaker']}".encode())
        out.append(f'<div class="clip"><p class="soft">{NAMES.get(r["language"], r["language"])}, {r["voice"]} voice</p><p>Said: {html.escape(r["text"])}</p>')
        for side in (quiet[key(r)], r):
            name = f"{n}-{side['condition']}.wav"
            (folder / name).write_bytes(sound.to_wav(sound.clip(speech, side["condition"], side["voice"], seed)))
            label = "Quiet" if side["condition"] == "quiet" else "After noise"
            out.append(f'<p><b>{label}:</b> {html.escape(side["heard"]) or "<i>nothing</i>"}</p><audio controls preload="none" src="clips/{name}" aria-label="{label}"></audio>')
        out.append("</div>")
    return "".join(out)


def build(rows, report, client, dest, banner=""):
    folder = dest / "clips"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Did it hear me?</title><style>{CSS}</style></head><body><main>{banner}
<h1>Did it hear me?</h1><p>Does a loud noise just before you speak make Sarvam's speech recognition miss your words?</p>
<p><b>{headline(report)}</b></p>
<h2>Letters wrong, out of every 100 spoken</h2>{chart(report)}
<h2>Listen to the clearest differences</h2><p class="soft">Start at low volume: the noise is much louder than the faint voice. These are the biggest differences we found, not typical ones.</p>
{clips(rows, client, report["tts"], folder)}
<h2>How it works</h2><p>Bulbul ({report["tts"]}) reads {len({(r["language"], r["index"]) for r in rows})} everyday sentences. We add one second of noise before, after or on top of each one. Saaras ({report["stt"]}) writes down what it hears, and we count the letters it gets wrong. All four versions of a sentence have the same length and the same speech.</p>
<p class="soft">The voices are synthetic and the noise is plain hiss, so real rooms may differ. {len(rows)} clips in total.</p></main></body></html>"""
    (dest / "index.html").write_text(body)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out", type=Path, default=Path("out"))
    a.add_argument("--dest", type=Path, default=Path("docs"))
    a = a.parse_args()
    build(json.loads((a.out / "rows.json").read_text()), json.loads((a.out / "report.json").read_text()), sarvam.Sarvam(), a.dest)
