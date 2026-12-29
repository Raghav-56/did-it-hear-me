# Kaan (कान), the app

**Read a page aloud. Remember it.**

Photograph a page of any printed book and read it out. Kaan follows you word by word and the page takes ink as you go. It underlines the words that came out differently, says them for you, and explains them in your language. Then it asks you about the page, out loud, and again over the following weeks.

**No time to read, or no microphone?** Press *Watch it catch a slip* on the home page, or *Watch an example* on any page. Bulbul reads it with a few words wrong on purpose, and Kaan follows and underlines them as it would for you. That works in every language here, including the ones you don't read.

It works in Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Punjabi, Odia and English. Built for the Sarvam Year-End Hackathon, in the Read More Books track.

**Status:** it runs on the live Sarvam API at [kaan.raghav56.tech](https://kaan.raghav56.tech), where reading needs an access code. Tested with synthetic voices, and by one person reading one short page.

![A Hindi page after a reading, with the word for blue underlined because the reader said the word for new](../docs/reading.jpg)

*After a reading, on the live Sarvam API. The page says नीली (blue), and Kaan heard नई (new).*

*Kaan is Hindi for "ear". The code still uses the app's first name, panna, which means "page".*

## Why reading aloud

Most people who resolve to read more do not run out of books. They drift off the page, stall on words they are unsure of, and cannot say a week later what they read. Reading aloud keeps you on the page. Being asked about it later is what makes it stay.

Reading tutors with a fixed library already exist. Kaan works with the book in your hand, in the language it is printed in.

## Run it

You need Python 3.11 or newer and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```bash
cd panna
python3 start.py
```

It asks for the key once, calls each of the seven Sarvam products to see that they answer (about ₹3 of credit), and opens the app. If one is not answering, it says what Kaan will be missing and carries on. Allow the microphone when the browser asks. On Windows, type `python` instead of `python3`.

`python3 start.py check` runs those checks again. `python3 start.py demo` needs no key: a stand-in answers instead of Sarvam. It cannot hear, and the page says so.

With Docker instead:

```bash
cp .env.example .env                                  # put your key in SARVAM_API_KEY
docker compose run --rm --build panna python -m panna.check
docker compose up                                     # http://localhost:8000
```

## What each Sarvam product does

| Product | Its job in Kaan |
| --- | --- |
| **Document AI** (Sarvam Vision) | Turns a photo of a page into text |
| **Saaras v4** | Hears the reading, in `verbatim` mode with a time for every word. Also hears single words and spoken answers |
| **Bulbul** | Reads a sentence, a hard word slowly, or a question, with a v4 Flash voice for each language |
| **Sarvam 105B** | Writes questions about the page, and explains a word in the sense it has in that sentence |
| **Sarvam Prism** | Judges how much of the answer you recalled, and how sure it is |
| **Mayura** | Puts a sentence into your other language |
| **Dictate** | Turns a rambling thought about the page into a clean margin note |

All the calls are in [`panna/sarvam.py`](panna/sarvam.py). A page read, checked and questioned costs roughly ₹2 at December 2026 prices.

## How it works

```
mic ─ cut at each breath ─ Saaras (verbatim, word times) ─ align with the page ─ ink, underlines
photo ─ Document AI ─ page text ─┤
                                 └ Sarvam 105B ─ questions ─ spoken answer ─ Prism ─ next date
```

**Following the reader.** Speech is cut where the reader breathes, so clips stay well under the 30 seconds one request allows and the page answers while they are still reading ([`static/chunker.js`](static/chunker.js)). Each clip's words are placed on the page by an edit-distance alignment that may start a little earlier (you went back) or later (you skipped a line) than where you had got to ([`panna/align.py`](panna/align.py)). A word you go back and fix counts as read. Talk that does not match the page is left out.

**Comparing sounds, not spellings.** हिन्दी and हिंदी are one word. दिन and दीन are close, and count as read; का and की do not. English is stricter, because its recogniser answers in dictionary words: *in* is never *on*. The nine Indic scripts here share one layout in Unicode, so a single table of sounds, with small costs for vowel length, aspiration and nasals, compares words in all of them ([`panna/text.py`](panna/text.py)).

**Not helping the recogniser cheat.** Saaras can be given key terms to listen for. Giving it the page would make it hear what is printed and hide the slips, so Kaan never does.

**Saying when it can't hear.** The [listening test](../LISTENING_TEST.md) found that words get lost once a voice sinks below the room's own noise. If no voice has stood out from the room after ten seconds, Kaan says so.

**Being careful about being wrong.** A recogniser makes mistakes, so an underline means "something else was heard", never "you are wrong". You can play your own voice next to Bulbul's, try again, or say you had it right. Numbers are not judged. When Prism's odds are spread out, or it does not answer, Kaan says it is unsure and lets you grade yourself.

**Questions that come from the page.** 105B must quote the words that hold each answer. A question whose quote is not on the page is thrown away.

**When it asks again.** After 1, 3, 7, 16 and 35 days, moving up on a good answer and back to tomorrow on a blank. Words you stumbled on come back too.

## Tests, and what they do not show

```bash
pip install -r requirements.txt pytest
python -m pytest
node --test tests/*.test.mjs
```

The tests run against [`mock_sarvam/`](mock_sarvam/server.py), which checks requests against Sarvam's documented rules and answers in the documented shapes, taking the strict reading where the docs are silent. They cover all eleven languages end to end, forty random readings with skips and repeats, and every failure the interface has a message for. They show that Kaan is right when it hears right. They say nothing about how well it hears.

That is measured with the real API, in two tests. Both use synthetic voices, so real readers will be harder.

**The harder one** is [`bench.py`](bench.py): 220 readings in eleven languages by several voices, some with planted slips, stumbles, hiss, or people talking behind. It has two sets of pages. One was used to improve the matching ([results](results/bench-dev.md)). The other was kept back and run once, on the final code ([results](results/bench-held-out.md)): **91% of slips caught (448 of 492), and 1.2% of good words wrongly flagged (132 of 11,208)**. The weakest were Hindi, with 77% of slips caught, and Tamil, with 6.2% of good words flagged.

```bash
python3 bench.py score results/bench-held-out.json   # count it again from the saved answers, no key
python3 bench.py run held-out                        # run it again, about ₹170
```

**The easy one** reads each language's sample page once as printed and once with planted slips:

```bash
python3 start.py accuracy   # about ₹25
```

<!-- accuracy -->
Measured on 29 December 2026 against the live Sarvam API.

| Language | Words read | Flagged by mistake | Slips made | Slips caught | Mistaken flags among slips |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hindi | 70 | 1 | 7 | 7 | 0 |
| Bengali | 59 | 1 | 6 | 6 | 3 |
| Marathi | 57 | 0 | 5 | 5 | 0 |
| Telugu | 53 | 0 | 6 | 6 | 0 |
| Tamil | 53 | 0 | 6 | 6 | 1 |
| Gujarati | 59 | 0 | 6 | 6 | 0 |
| Kannada | 53 | 0 | 6 | 6 | 1 |
| Malayalam | 53 | 1 | 6 | 6 | 1 |
| Punjabi | 72 | 2 | 8 | 8 | 2 |
| Odia | 57 | 0 | 6 | 6 | 0 |
| English | 73 | 0 | 8 | 8 | 0 |
| **All** | 659 | 5 | 70 | 70 | 8 |

False alarms: 0.8% of words. Slips caught: 100%.

Words flagged by mistake. Hindi: पर. Bengali: শোনাল. Malayalam: അന്നു. Punjabi: ਧੂੜ, ਝਾੜੀ.
<!-- /accuracy -->

## Limits

- One page at a time, printed text, up to 6,000 characters.
- Saaras may tidy a slip into the printed word, and then Kaan misses it.
- A long aside right before a number can be taken for the number.
- Names and rare words are flagged by mistake more often than common ones.
- The sample pages were machine-written and need a native reader's eye.

## Privacy and shared links

Recordings go to Sarvam to be transcribed and are not stored by Kaan. Your own-voice playback stays in the browser tab. Readers are anonymous, known by a cookie, and "Delete everything of mine" removes their pages, notes, answers and cached speech.

On a public link everyone spends your credits, so Kaan stops at an estimated ₹100 a day in total and ₹25 for each visitor, with a looser limit for each address in case someone clears their cookies. You can also set access codes, so that only people who have one can use credit. All of this is in `.env`. See [docs/deploy.md](docs/deploy.md) to put it behind Caddy.

## Licence

MIT. Typefaces: Anek by Ek Type, Tiro Indic by Tiro Typeworks, and Noto Serif, under the SIL Open Font License.
