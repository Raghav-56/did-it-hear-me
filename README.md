# Kaan (कान)

**Read a page of your own book aloud. Kaan follows every word, helps with the ones you trip on, and asks you about it later.**

Kaan is Hindi for ear. It's an entry in the Read More Books track of the Sarvam Year-End Hackathon 2026, for ten Indian languages and English.

**[Watch the video](https://kaan.raghav56.tech/demo.mp4?v=2)** (a minute and a half), or **[open Kaan](https://kaan.raghav56.tech)**. The home page is open to anyone. Reading a page uses my Sarvam credit, so it needs an access code: the judges have one, and you can [ask for one](https://github.com/Raghav-56/kaan/issues/new?title=Access+to+Kaan). With your own Sarvam key, [run it yourself](#run-it-yourself).

![A Hindi page after a reading, with the word for blue underlined because the reader said the word for new](docs/reading.jpg)

*Raghav reading a page to Kaan, on the live Sarvam API. The page says नीली (blue). He read नई (new), one planned slip, and Kaan underlined it.*

## What it does

1. **Any printed page.** Photograph it, and Document AI turns it into text.
2. **It follows you.** Saaras hears each stretch of speech, Kaan places every word on the page, and the page takes ink as you read. A word that came out differently is underlined.
3. **It helps, and you have the last word.** Tap a word to hear it, see what it means in that sentence, and try it again. If Kaan misheard, press *I had it right*.
4. **It asks you about the page.** Answer aloud, in any language. If Kaan isn't sure you got it, it says so and lets you decide.
5. **What you remembered stays in ink.** Kaan asks again after 1, 3, 7, 16 and 35 days.

![A Hindi question answered in English, marked "All of it", with the line on the page that holds the answer](docs/recall.jpg)

*Kaan asks in Hindi what colour the book was. A synthetic voice answers in English, and Kaan marks it against the line from the page.*

## How well it hears

On pages kept back until the code was final, with synthetic voices, in all eleven languages:

| | |
| --- | ---: |
| Planted slips caught | **91%** (448 of 492) |
| Good words wrongly flagged | **1.2%** (132 of 11,208) |

Some languages do worse. It caught 77% of the slips in Hindi and 82% in Bengali, and it wrongly flagged 6.2% of good Tamil words and 3.3% in Malayalam. Hiss or people talking in the background made little difference.

This is the first and only run on those pages. An earlier set of pages was used to improve the matching: there it went from 65% of slips caught and 6.7% of good words flagged to 89% and 1.2%. On the app's own short sample pages it caught 70 of 70, but those are easier.

One person, Raghav, has read one short page to it: it caught the planned slip and flagged nothing else. Most test pages were machine-translated. How well Kaan follows other people, children or a busy room isn't measured, and neither is whether the reminders help.

The numbers can be counted again from the saved results, with no key: `python3 bench.py score results/bench-held-out.json` in `panna/`, after `python3 start.py demo` has set it up.

**[Did it hear me?](LISTENING_TEST.md)** is a separate listening test, with 608 clips, of when a loud noise makes Saaras miss words. Noise before or after a voice you can hear did no real harm, and noise on top did. Once a voice sank below the room's own hiss, words got lost, so Kaan tells you when no voice stands out from the room.

## Run it yourself

You need Python 3.11 or newer and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```bash
cd panna
python3 start.py          # asks for the key once, checks each product (about ₹3), opens the app
python3 start.py demo     # no key: a stand-in answers, and the page says so
```

On Windows, type `python` instead of `python3`. The app is in `panna/`, its first name, which means page. [Its README](panna/README.md) explains how it follows a reader, how it's tested, and how to host it. The live site runs on the owner's Sarvam credit, for people with an access code, and stops at about ₹100 a day.

## The seven Sarvam products in it

| Product | Its job |
| --- | --- |
| **Saaras v4** | Hears the reading, word by word with times, and the spoken answers in any language |
| **Bulbul v4 Flash** | Reads sentences, hard words and questions aloud |
| **Document AI** | Turns a photo of a page into text |
| **Sarvam 105B** | Writes questions tied to a line on the page, and explains words |
| **Sarvam Prism** | Judges how much of an answer was recalled, and how sure it is |
| **Mayura** | Puts a sentence into the reader's other language |
| **Dictate** | Turns a spoken thought into a margin note |

The listening test and the video's narration use Bulbul v3.

## Licence

The app's code is under the [MIT licence](panna/LICENSE).
