"""Build docs/index.html from out/: a short result, a chart and clips you can play."""
import argparse
import html
import json
import re
import tempfile
import zlib
from pathlib import Path

from hear import sarvam, sound
from paired import audit
from run import report as summarize_run

NAMES = {"hi-IN": "Hindi", "en-IN": "English", "ta-IN": "Tamil", "bn-IN": "Bengali"}
CSS = """
:root{--ink:#1b1d22;--soft:#5b616e;--line:#dfe2e8;--bg:#fbfbf9;--bar:#2f6f8f;--hot:#c2512d}
@media(prefers-color-scheme:dark){:root{--ink:#eceef2;--soft:#a3aab8;--line:#343946;--bg:#14161b;--bar:#6fb3d2;--hot:#ec8a63}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 system-ui,"Noto Sans Devanagari","Noto Sans Tamil","Noto Sans Bengali",sans-serif}
main{max-width:46rem;margin:auto;padding:3rem 1.25rem}h1{font-size:2.1rem;line-height:1.15;margin:0 0 .5rem}h2{font-size:1.2rem;margin:2.5rem 0 .75rem}
.soft{color:var(--soft)}.row{display:grid;grid-template-columns:minmax(9rem,1fr) 2fr 3.5rem;gap:.75rem;align-items:center;margin:.5rem 0}
.track{height:.9rem;background:var(--line);border-radius:3px}.bar{height:100%;background:var(--bar);border-radius:3px}.before .bar{background:var(--hot)}
table{width:100%;border-collapse:collapse;font-size:clamp(.8rem,3vw,1rem)}
caption{text-align:left;margin-bottom:.5rem}th,td{padding:.35rem .15rem;text-align:right;border-bottom:1px solid var(--line)}
th:first-child{text-align:left}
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
    easy = "No, not for a voice you can hear." if d["high"] < 0.02 else "Yes." if d["low"] > 0 else "Unclear."
    e, q = harder["char_error"], harder["before_minus_quiet"]
    rates = (f'{e["quiet"]:.0%} of letters were wrong without a loud noise, {e["before"]:.0%} with noise before the sentence '
             f'and {e["after"]:.0%} with noise after it.')
    hurt = q["low"] > 0 and e["after"] > e["quiet"]
    hard = f"But when the voice was buried in the room's hiss, a loud noise anywhere in the clip hurt: {rates}" if hurt else f"For a voice buried in the room's hiss, {rates}"
    return easy, hard


def timing_text(results):
    """How much worse noise before is than noise after, and whether one language carries the gap."""
    show = lambda v: f'{100 * v["mean"]:.1f} (range {100 * v["low"]:.1f} to {100 * v["high"]:.1f})'
    gap = results["overall"]["char_error_delta"]["before_minus_after"]
    text = f"Letters wrong with noise before the sentence, minus letters wrong with the same noise after it: {show(gap)} in 100."
    rest = results["without_language"]
    if rest:
        lang, least = min(rest.items(), key=lambda kv: abs(kv[1]["mean"]))
        text += f" Without {html.escape(NAMES.get(lang, lang))} it is {show(least)}."
        if gap["low"] > 0 >= least["low"]:
            text += " So the gap rests on one language, and we don't claim that noise before is worse."
    return text


def audio(folder, name, x, label):
    (folder / name).write_bytes(sound.to_wav(x))
    return f'<audio controls preload="none" src="clips/{name}" aria-label="{html.escape(label)}"></audio>'


def rebuild(client, model, r, condition, voice, db=None):
    speech = sound.from_wav(client.speak(r["text"], r["language"], r["speaker"], model))
    return sound.clip(speech, condition, voice, zlib.crc32(f"{r['language']}/{r['index']}/{r['speaker']}".encode()), db=db)


def examples(rows, client, model, folder, bad, voice, show, boost=0, db=None):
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
        if not re.fullmatch(r"[A-Za-z0-9_-]+", lang):
            raise ValueError("invalid language code")
        out.append(f'<div class="clip"><p class="soft">{NAMES.get(lang, lang)}</p><p>Said: {html.escape(v["quiet"]["text"])}</p>')
        for c in show:
            out.append(f'<p><b>{LABELS[c]}:</b> {html.escape(v[c]["heard"]) or "<i>nothing</i>"}</p>')
            if client is not None and not boost:
                out.append(audio(folder, f"{lang}-{c}.wav", rebuild(client, model, v[c], c, voice), LABELS[c]))
        if client is not None and boost:
            x = rebuild(client, model, v["quiet"], "quiet", voice, db) * 10 ** (boost / 20)
            out.append('<p class="soft">The quiet clip, made much louder so you can hear it:</p>' + audio(folder, f"{lang}-buried.wav", x, "Quiet clip, made louder"))
        out.append("</div>")
    return "".join(out) or "<p>No sentence got worse here.</p>"


def voices(rows):
    n = len({r["speaker"] for r in rows})
    return f"{n} voice" + "s" * (n != 1)


def empty_table(results):
    rows = []
    for lang, summary in results.items():
        if lang == "without_language":
            continue
        label = "All languages" if lang == "overall" else NAMES.get(lang, lang)
        counts = summary["timing"]["empty_pairs"]
        cells = "".join(f"<td>{counts[key]}</td>" for key in ("both", "before_only", "after_only", "neither"))
        rows.append(f'<tr><th scope="row">{html.escape(label)}</th>{cells}</tr>')
    return f"""<h2>Which sentences went missing?</h2>
<p>Sometimes Saaras wrote nothing at all. Here is each buried sentence heard twice, once with the noise before it and once with the same noise after it.</p>
<table><caption>How many sentences came back empty</caption>
<thead><tr><th scope="col">Language</th><th scope="col">Both times</th><th scope="col">Only before</th><th scope="col">Only after</th><th scope="col">Neither</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table>"""


def build(rows, report, harder_rows, harder, client, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)
        render(rows, report, harder_rows, harder, client, stage)
        install(stage, dest)


def install(stage, dest):
    """Keep unrelated files and restore overwritten outputs if installation fails."""
    clips = dest / "clips"
    if clips.is_symlink():
        raise ValueError("refusing to write through a clips symlink")
    files = sorted((stage / "clips").glob("*.wav"))
    if files:
        clips.mkdir(exist_ok=True)
    backups = stage / "previous"
    backups.mkdir()
    changes = []
    try:
        for src in [*files, stage / "index.html"]:
            target = dest / src.relative_to(stage)
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError(f"unsafe output {target.name}")
            backup = backups / src.name if target.exists() else None
            if backup:
                target.replace(backup)
            changes.append((target, backup))
            src.replace(target)
    except BaseException:
        for target, backup in reversed(changes):
            if backup:
                backup.replace(target)
            else:
                target.unlink(missing_ok=True)
        raise


def render(rows, report, harder_rows, harder, client, dest):
    audit(rows)
    follow_up = audit(harder_rows)["buried"]
    report = {**report, **summarize_run(rows)}
    harder = {**harder, "char_error": {
        c: v["char_error"] for c, v in summarize_run(harder_rows)["voices"]["buried"]["conditions"].items()
    }}
    *first, last = [html.escape(NAMES.get(k, k)) for k in sorted({r["language"] for r in rows})]
    languages = ", ".join(first) + " and " * bool(first) + last
    folder = dest / "clips"
    folder.mkdir()
    easy, hard = answer(report, harder)
    cells = lambda v: {c: x["char_error"] for c, x in report["voices"][v]["conditions"].items()}
    warning = "Start at low volume. The noise is loud. " if client is not None else ""
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Did it hear me?</title><style>{CSS}</style></head><body><main>
<h1>Did it hear me?</h1><p>Does a loud noise just before you speak make Sarvam's speech recognition miss your words?</p>
<p><b>{easy}</b> {hard}</p>
<h2>Letters wrong, out of every 100 spoken</h2>
<h3>Normal voice</h3>{bars(cells("normal"))}<h3>Faint voice</h3>{bars(cells("faint"))}<h3>Voice buried in hiss (follow-up)</h3>{bars(harder["char_error"])}
<h2>Noise on top of the words</h2><p class="soft">{warning}These are the biggest differences we found, not typical ones.</p>
{examples(rows, client, report["tts"], folder, "over", "normal", ("quiet", "over"))}
<h2>What it wrote for the buried voice</h2><p class="soft">Again the biggest differences, not typical ones.</p>
{examples(harder_rows, client, harder.get("tts", "bulbul:v3"), folder, "before", "buried", ("quiet", "before", "after"), boost=40, db=harder["voice_db"])}
{empty_table(follow_up)}
<h2>Is noise before worse than noise after?</h2><p>{timing_text(follow_up)}</p>
<p>Noise after a sentence cannot disturb a listener that works from start to end. If it does harm here, one possible reason is that the whole clip is turned down to suit its loudest part, which would push a very quiet voice out of reach. We can't see inside the model, so this is a guess.</p>
<h2>How it works</h2><p>Bulbul ({html.escape(report["tts"])}) reads {len({(r["language"], r["index"]) for r in rows})} everyday sentences in {languages}. We add one second of noise before, after or on top of each one. Saaras ({html.escape(report["stt"])}) writes down what it hears, and we count the letters it gets wrong. All versions of a sentence have the same length and the same speech.</p>
<p class="soft">Main test: {len(rows)} clips, {voices(rows)}. Follow-up: {len(harder_rows)} clips, {voices(harder_rows)}, planned after seeing the main result. Its voice level was chosen from the quiet clips only. The follow-up used {html.escape(harder.get("tts", "bulbul:v3"))}. The voices are synthetic and the noise is plain hiss, so real rooms may differ.</p></main></body></html>"""
    (dest / "index.html").write_text(body)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out", type=Path, default=Path("out"))
    a.add_argument("--dest", type=Path, default=Path("docs"))
    a.add_argument("--text-only", action="store_true", help="use saved results without speech files")
    a = a.parse_args()

    def missing(*args):
        raise SystemExit("Speech missing from cache. Use --text-only for an offline report.")

    client = None if a.text_only else sarvam.Sarvam(send=missing)
    load = lambda name: json.loads((a.out / name).read_text())
    build(load("rows.json"), load("report.json"), load("harder-rows.json"), load("harder.json"), client, a.dest)
