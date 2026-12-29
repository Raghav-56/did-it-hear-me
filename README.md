# Kaan (कान)

**Read a page aloud. Remember it. And know when the listener can be trusted.**

Kaan is Hindi for ear. It is one project for the Sarvam Year-End Hackathon 2026, in the Read More Books track, in two parts:

- **[Panna](panna/)** (पन्ना, a page) is the app. Photograph a page of a printed book and read it out. Panna follows you word by word, underlines the words that came out differently, and helps with them. Then it asks you about the page out loud, and again over the following weeks. It is built for ten Indian languages and English.
- **[Did it hear me?](LISTENING_TEST.md)** is the listening test. An app like this is only as good as its hearing, so this measures when a loud noise makes Sarvam's speech recognition miss your words.

[Watch the video](docs/demo.mp4) (under 2 minutes)

![A Hindi page after reading: one word underlined because something else was heard, one dotted because it was passed over](panna/docs/reading.png)

*Panna after a reading, staged with a stand-in for Sarvam.*

## What has run on the real Sarvam, and what has not

- **The listening test has.** Its results come from Bulbul v3 and Saaras v4, and every saved score can be rechecked without a key.
- **Panna has not, yet.** It is written to Sarvam's published documentation and tested against a stand-in that follows those documents. The screens in the video and the picture above come from the stand-in. How well Panna hears real readers is not measured.

## Run Panna

You need Python 3.11 or newer and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```bash
cd panna
python3 start.py          # asks for the key once, checks each product (about ₹3), opens the app
python3 start.py demo     # no key: a stand-in answers, and the page says so
```

On Windows, type `python` instead of `python3`. No time to read, or no microphone? Open a sample page and press *Watch an example*. There is more in [panna/README.md](panna/README.md).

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

The two parts were built separately, in the same days. One thing has crossed over so far: because of the last result, Panna now tells the reader when no voice stands out from the room, instead of leaving them with a page that doesn't move.

## Which Sarvam products it uses

| Product | In Panna | In the listening test |
| --- | --- | --- |
| **Saaras v4** | Hears the reading, word by word with times, and the spoken answers | The model being tested |
| **Bulbul** | Reads sentences, hard words and questions (v4 Flash) | Speaks the test sentences (v3) |
| **Document AI** | Turns a photo of a page into text | |
| **Sarvam 105B** | Writes questions about the page and explains words | |
| **Sarvam Prism** | Judges how much of an answer was recalled | |
| **Mayura** | Puts a sentence into the reader's other language | |
| **Dictate** | Turns a spoken thought into a margin note | |

## Who wrote it

The repository owner, with AI coding agents. Panna's code and the video, with its synthetic voice-over, were made with Claude, and the listening test with Claude and Codex. Panna's code is under the [MIT licence](panna/LICENSE).
