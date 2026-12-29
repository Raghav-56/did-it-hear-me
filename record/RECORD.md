# Recording Kaan on the real Sarvam

This folder is only for making the demo video. It does not go to `main`.

## What it needs

- Kaan's key in `panna/.env` (already there on the owner's server; copy that file into this checkout's `panna/` folder if this is a fresh clone, and never print it or commit it).
- `uv`, or any Python 3.11 or newer with `playwright` and `imageio-ffmpeg` installed. Chromium comes from Playwright; to use one that is already installed, set `CHROME=/path/to/chromium`.

## Run it, from the repository root

```bash
(cd panna && python3 start.py check)      # sets Kaan up and checks each product, about Rs 3
uvx --from playwright playwright install --with-deps chromium
uv run --no-project --with playwright --with imageio-ffmpeg record/record.py
```

After the first two lines, only the last one is needed for another take. It costs a few rupees and takes about two minutes. It starts its own Kaan on a free port with an empty data folder, and stops it at the end.

## The narration

```bash
python3 record/narrate.py      # makes the clips that are missing from record/voice/, a few rupees
```

`record/lines.json` has each line with its Bulbul v3 voice and language.

To record with a real person's reading in place of Bulbul's, save it as `record/reader.m4a` (or .wav, .mp3, .ogg, .webm) before running `record.py`. That file is ignored by git, so it stays on the computer.

## What it records

One take, 1280x720 at 1.5x (1920x1080), 15 frames a second, with no sound in the picture file. The voice clips are saved beside it with the time each one was played, so they are added in the edit.

1. The home screen, then **Add a page from your book**.
2. The photo `panna/panna/check_page.jpg` going through Document AI, and the text that comes back.
3. The page read aloud. The reader is Bulbul, played into the page as if through a microphone, with one word said wrong on purpose (नीली read as नई).
4. The report, then **Hear it** and **Meaning** on the first word flagged.
5. Each recall question, a spoken answer in English, and what Kaan makes of it. The questions are not known beforehand, so there is an answer ready for each part of the page.
6. The page that comes back pale, with what was remembered taking ink again.

If a step fails, the take stops there and keeps what it has.

## What to send back, on a branch named `kaan-real`

- `record/out/take.mp4`, `record/out/take.json` and `record/out/*.mp3` (and `stopped.png` if there is one)
- the output of `python3 start.py check`, as `record/out/check.txt`, with no key in it
- the accuracy table: `cd panna && python3 start.py accuracy` puts it in `panna/README.md` (about Rs 25). Commit that file as it comes out, whatever the numbers are.

Before you push, make sure `git status` shows no `.env`, and search the files for `sk_`.

If something in Kaan itself fails on the real Sarvam, please send the exact error from the terminal too (without the key).
