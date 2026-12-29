# Kaan (कान)

**Read a book aloud, get help with words you stumble on, and review what you remember.**

Kaan is Hindi for ear. It's an entry in the Read More Books track of the Sarvam Year-End Hackathon 2026. Kaan is the reading app, and its listening test shows when speech recognition can miss a quiet reader.

- **[Kaan](panna/)** (पन्ना, a page) is the app. Photograph a page of a printed book and read it out. Kaan follows you word by word, underlines the words that came out differently, and helps with them. Then it asks you about the page out loud, and again over the following weeks. It is built for ten Indian languages and English.
- **[Did it hear me?](LISTENING_TEST.md)** tests when loud noise makes Sarvam's speech recognition miss words. The result informed Kaan's warning when it can't hear a voice above room noise.

**[Try it](https://panna.raghav56.tech)** in a browser, or **[watch the video](https://panna.raghav56.tech/demo.mp4)** (about 2 minutes).

![A Hindi page after a reading. The word for blue is underlined, because the reader said the word for new](docs/reading.jpg)

*Kaan on the real Sarvam. The page says नीली (blue), the reader said नई (new), and Kaan underlined it.*

## What we tested with the live Sarvam API

- **Reading along, the harder test.** Synthetic voices read 220 pages' worth of text in eleven languages, some with planted slips and some over noise. The first run caught 65% of 524 slips and wrongly flagged 6.7% of good words. The misses led to two bugs, both about pages that mix scripts. With those fixed, the same recordings score 89% and 1.2%. Pages kept back from the tuning are being measured next.
- **Reading along, the easy test.** On the app's own sample pages it caught 70 of 70 slips and wrongly flagged 5 of 659 words.
- **The listening test.** Bulbul v3 generated the test readings, and Saaras v4 transcribed them. You can recheck every saved score without an API key.

## Run Kaan

You need Python 3.11 or newer and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```bash
cd panna
python3 start.py          # asks for the key once, checks each product (about ₹3), opens the app
python3 start.py demo     # no key: a stand-in answers, and the page says so
```

On Windows, type `python` instead of `python3`. No time to read, or no microphone? Open a sample page, here or on [the live site](https://panna.raghav56.tech), and press *Watch an example*. The live site runs on the owner's Sarvam credit and stops at about ₹100 a day. There is more in [panna/README.md](panna/README.md).

## See the listening test

Clone this repository and open `docs/index.html` in a browser to hear the clips and see what Saaras wrote. This rechecks the saved scores, with no key and at no cost:

```bash
uv run paired.py results/rows.json
uv run paired.py results/harder-rows.json
```

## What the listening test found

Letters wrong, out of every 100 spoken. The table and its limits are in [LISTENING_TEST.md](LISTENING_TEST.md).

| | No loud noise | Noise before | Same noise after | Noise on top |
|---|---:|---:|---:|---:|
| Normal voice | 0.8 | 0.9 | 0.9 | 7.8 |
| Faint voice | 0.7 | 0.7 | 0.6 | 56.5 |
| Voice buried in room hiss (follow-up) | 15.1 | 41.3 | 35.9 | not run |

- A noise before or after a voice you can hear did no real harm. The same noise on top of the words did.
- Once the voice was below the room's hiss, a loud noise anywhere in the clip hurt, and 17 of those 64 clips came back empty.

After ten seconds without a voice that stands out above room noise, Kaan tells the reader it can't hear them.

## Which Sarvam products it uses

| Product | In Kaan | In the listening test |
| --- | --- | --- |
| **Saaras v4** | Hears the reading, word by word with times, and the spoken answers | The model being tested |
| **Bulbul** | Reads sentences, hard words and questions (v4 Flash) | Speaks the test sentences (v3) |
| **Document AI** | Turns a photo of a page into text | |
| **Sarvam 105B** | Writes questions about the page and explains words | |
| **Sarvam Prism** | Judges how much of an answer was recalled | |
| **Mayura** | Puts a sentence into the reader's other language | |
| **Dictate** | Turns a spoken thought into a margin note | |

## Who wrote it

The repository owner, with AI coding agents. Kaan's code and the video, with its synthetic voice-over, were made with Claude, and the listening test with Claude and Codex. Kaan's code is under the [MIT licence](panna/LICENSE).
