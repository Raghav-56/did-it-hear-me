# Did it hear me?

Does a loud noise just before you speak make speech recognition miss your words?

Built for the Sarvam Year-End Hackathon 2026. It is now part of [Kaan](README.md), in the Read More Books track.

## Results so far (25 December 2026, by language added 28 December)

Letters wrong, out of every 100 spoken. Voices by `bulbul:v3`, recognition by `saaras:v4`.

| | No loud noise | Noise before | Same noise after | Noise on top |
|---|---:|---:|---:|---:|
| Normal voice | 0.8 | 0.9 | 0.9 | 7.8 |
| Faint voice | 0.7 | 0.7 | 0.6 | 56.5 |
| Voice buried in room hiss (follow-up) | 15.1 | 41.3 | 35.9 | not run |

- **A noise before the sentence does not hurt a voice you can hear.** The difference is 0.0 to 0.3 letters in 100 (256 clips, 32 sentences).
- **For a voice just below the room's hiss, a loud noise anywhere in the clip hurts,** even after the sentence: 26 more letters in 100 with noise before (range 14 to 39). It depends on the language, as the next table shows.
- **Often it writes nothing at all.** With a loud noise, 17 of the 64 buried clips came back empty. Without one, none of 32 did. Moving the noise from before the sentence to after it hardly changed this: 8 of the 32 sentences came back empty both times, 1 only with noise before, and 6 of the 8 were English.
- One possible reason is that the whole clip is turned down to suit its loudest part. We can't see inside the model, so this is a guess.

The buried voice, by language (8 sentences each, so these are rough):

| | No loud noise | Noise before | Same noise after |
|---|---:|---:|---:|
| English | 15.0 | 76.8 | 76.8 |
| Hindi | 10.6 | 25.0 | 26.3 |
| Tamil | 32.5 | 60.0 | 39.2 |
| Bengali | 2.3 | 3.6 | 1.3 |

- English suffered most, and Bengali showed no clear harm.
- **Correction, 28 December:** we first wrote that noise before is slightly worse than noise after, by 5 letters in 100. That gap comes almost entirely from Tamil. Without Tamil it is 0.3 (range -1.0 to 2.2), so we no longer claim it.

`paired.py` checks every saved score in `results/` and makes these comparisons. The language split was looked at after the results were in.

The follow-up (`harder.py`) was planned after seeing the main result and uses one voice. Its voice level was chosen from the quiet clips only.

## How it works

1. **Bulbul** reads 32 everyday sentences in Hindi, English, Tamil and Bengali.
2. We make four versions of each: no noise, one second of noise that ends half a second before the sentence, the same noise after it, and the same noise on top of it. Each comes in a normal and a faint voice.
3. **Saaras** writes down what it hears.
4. We count wrong words and letters, and compare versions of the same sentence.

The noise *after* the sentence is the fair comparison: same noise, same clip length, but it cannot affect what came earlier unless the system listens to the whole clip at once.

## Run it

To see the results and hear the clips, clone this repository and open `docs/index.html` in a browser.

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/). These commands need no API key and cost nothing:

```bash
uv run paired.py results/harder-rows.json   # recheck the follow-up scores, compare by language
uv run paired.py results/rows.json          # the same for the main test
uv run page.py --text-only --out results --dest out/page   # rebuild the page without clips
uv run python -m unittest                   # tests
uv run run.py --dry                         # show the number of clips and the cost
```

To run the test again you need a Sarvam API key. New results go to `out/`:

```bash
export SARVAM_API_KEY=your-key
uv run run.py --first 1      # small trial
uv run run.py                # main test, about ₹41
uv run harder.py             # follow-up with a buried voice, about ₹11
uv run page.py               # build docs/index.html from both
```

Answers are cached in `.cache/`, so a second run costs nothing. The run stops if the estimate is above ₹50.

To try another voice model, pass `--model` and `--speakers`, for example `--model bulbul:v4-flash --speakers simran_en_customer --languages en-IN`.

## Limits

- The voices are synthetic and the noise is plain hiss.
- The sentences were written by an AI and need a check by native Tamil and Bengali readers.
- We can only see what Saaras writes, not why.
- These results counted a missing transcript as an empty one, and the saved answers can't tell the two apart. Sarvam's documentation says the field is always present. The code now stops with an error if it isn't.

## Who wrote it

The repository owner, with AI coding agents (Claude and Codex). All the code here was written during the hackathon, from 25 December 2026. The idea is older; no earlier code is reused.
