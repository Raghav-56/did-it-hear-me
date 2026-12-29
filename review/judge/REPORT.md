# Kaan judge review

29 December 2026 · Sarvam Year-End Hackathon · Read More Books

**Lead with a word the judge can check.** In my live Hindi example, the page said वहाँ and Saaras heard रखी. Kaan underlined वहाँ. That comparison explains the product faster than the opening promise to remember a page.

Kaan follows a reader through a printed page in 11 languages. The reader can replay a word, dispute a mark, and answer questions about the text. The strongest reason to return is the next day's question. A judge can reveal the answer, check its source, and grade their recall. Kaan then tells the reader when to return.

## The first 30 seconds

I opened the live site in a fresh browser session. At 390 × 844, I saw the heading, 11 language choices, and part of the story. The sample button started 1,024 pixels below the top. The button to add a book page started at 1,193 pixels. Opening the sample revealed a second choice between reading, listening, and watching.

I chose **Watch an example** once and measured the screen during playback. Ten words matched by 3.9 seconds. The first underline appeared by 8.3 seconds and the second by 13 seconds. These are observations from one run. They exclude navigation and startup.

These measurements describe the first visit. During the review, `origin/main` added **Watch it catch a slip** to Home and removed empty progress on first use. I saw the new button on the live site during my final check. The patches preserve both changes.

## Ten fixes in order of judge impact

The file references below use the unpatched branch. Frontend paths start in `panna/static/`. Each numbered patch applies on its own. They also apply together in order.

### 1. Put the example beside the language it will use

The judge can start the wrong story. On the new branch, `app.js:183-184` puts the one-tap button before the language choices. An English interface starts with a Hindi sample. The earlier live build hid the example behind a button that sounded like a microphone request.

[01-first-page.patch](01-first-page.patch) puts the language, story title, and playback controls together above the text. It identifies the microphone-free option and keeps **Open this page** for readers who want to speak. The first screen also offers **Add a page from your book**.

### 2. Give judges a working video link

The video link in `README.md:10` returned HTTP 404 with a JSON response, including at 20:44 IST. The older video in `docs/` shows a stand-in. Either route can leave a judge unsure whether the app works.

[03-judge-guide.patch](03-judge-guide.patch) links to the tracked screen recording in `record/out/`. I checked its frames and media streams. It runs for 110 seconds without audio. The guide points to the result at 0:36 and the first question at 0:52. It discloses the shared credit limit before the instructions.

### 3. Show how Sarvam and Kaan divide the work

The old introduction says the app helps with hard words. The explanation of intentional changes appears only after playback starts in `strings.js:42-43`. A judge may wonder whether the underline is scripted too.

[01-first-page.patch](01-first-page.patch) explains the changed reading and shows an example from the recorded demo, नीली versus नई. This pair differs from my live sample. [03-judge-guide.patch](03-judge-guide.patch) explains that Bulbul reads a changed script. Saaras v4 receives the audio without the printed page. Kaan compares the transcript with the page. The reader can check both sounds.

### 4. Put recall beside the reading result

On my live phone result, **Now recall the page** started at y = 1,226. The four flagged words and the note controls came first. See `app.js:475-498`. A judge who stops here misses the reason to read again tomorrow.

[02-reading-feedback.patch](02-reading-feedback.patch) puts recall beside the result and explains that the reader can reveal the answer without speaking. The question screen explains how Saaras and Prism handle spoken answers. The guide points to the supporting passage. The local phone result put the button at y = 225.

### 5. Separate replay gains from accuracy on new readers

The root guide at `README.md:18-20` mixes tuning results and a sample story. The saved first-run report still lists a different score. A judge needs to know which pages the developers used to adjust Kaan.

[03-judge-guide.patch](03-judge-guide.patch) leads with the first test on pages set aside before tuning. I reproduced **448 of 492 slips caught** and **132 of 11,208 correct words flagged** from the saved transcripts. Tamil accounted for 58 of those false flags. No test here estimates human accuracy.

The guide preserves the development baseline of 341 of 524 caught and 810 of 12,006 correct words flagged. My replay after the two mixed-script fixes gave 467 of 524 and 150 of 12,006. The 70 of 70 sample result has its own row. Future results belong in a new row with the test pages and matcher version.

### 6. Make the marks legible and the score fair

The marigold underline on white measures 2.03 to 1. During the example the page gives no key for solid and dotted lines. Also, `strings.js:54-59` can say every word came through after a partial read. The calculation in `panna/panna/align.py` only judges words up to the cursor and excludes unscored words.

[02-reading-feedback.patch](02-reading-feedback.patch) darkens the marks and paper focus rings to 4.73 to 1. It keeps the gold ribbon, explains both line styles, and leaves unread text pale. The result reports the position reached and the share of checked words that matched. It separates the example from personal progress.

### 7. Explain how Kaan uses photos and voice clips

On the live phone homepage the voice disclosure began at y = 1,478. The photo picker in `app.js:233-291` did not explain who reads the image. An empty paste prompted advice about photographing a page.

[02-reading-feedback.patch](02-reading-feedback.patch) names Document AI by the photo control and explains voice transcription beside the reading controls. It offers paste, gives the 6,000-character limit, and returns focus to the empty field. Home tells readers where to return to their saved pages and notes.

### 8. Keep the book legible across scripts and screen sizes

The live Hindi language target measured 31 × 37 pixels. Selecting a different language rebuilt every button in `app.js:155-163`, so the focused control disappeared. The sample title and the page headline both used level one.

[01-first-page.patch](01-first-page.patch) uses the bundled script fonts, keeps buttons in place, and gives each at least 44 × 44 pixels. The story has its own level-two title. On desktop, the explanation sits beside the sheet. A phone stacks them in reading order.

### 9. Make it possible to check a word by keyboard

The page accepted arrow keys and Enter, but the hint in `strings.js:52` only mentioned tapping. Opening the panel left focus behind it. The panel had no accessible name or height limit. An English button on a Hindi page also inherited a Hindi language tag.

[02-reading-feedback.patch](02-reading-feedback.patch) highlights the current word, names the panel, moves focus to Close, and returns it to the word on Escape. The panel scrolls on short screens. The patch gives the story, questions, and quotations their own language tags.

### 10. Prevent a failed example from playing on the next page

In `app.js:131-148`, the branch saves an audio context before it knows whether page creation succeeded. Only a later reader screen clears it. A failed request can leave the next page with a pending playback request. I found this risk in the code.

[01-first-page.patch](01-first-page.patch) keeps playback with the requested page, locks both sample actions while the request runs, and closes unused audio. I simulated a failed request and clicked both actions repeatedly. The page sent one request. The buttons recovered, and the next page opened silently. Reloading during a separate example also returned to an idle reader.

## Checks and limits

I checked all three diffs independently against `origin/main` at `810933e`. I then applied them in order and compared the result with all six edited files. They matched byte for byte.

| Local viewport in CSS pixels | Bottom of example button | Horizontal overflow |
| --- | ---: | ---: |
| [320 × 568](shots/small-phone.png) | 553 | 0 |
| [390 × 844](shots/home-phone.png) | 586 | 0 |
| 640 × 800 | 521 | 0 |
| 1000 × 560 | 401 | 0 |
| [1440 × 900](shots/home-desktop.png) | 357 | 0 |

- I used one live Hindi example through the site. I made no direct Sarvam calls. The remaining walkthroughs used the local stand-in with scripted replies. The screenshots show simulated responses. I also tested the live-mode notices locally with the same stand-in.
- All 11 sample choices kept focus and selected the matching script.
- [The Hindi interface](shots/hindi-phone.png) fit at 390 px. Submitting [an empty page](shots/add-phone.png) returned focus to the text field. Stopping playback returned to the reading controls. Back showed zero pages read.
- Enter opened help for की. At 85 ms the Close button had focus. Escape returned to की. The [phone result](shots/result-phone.png) and [desktop result](shots/result-desktop.png) both led to [the answer and its source](shots/recall-phone.png). Self-grading scheduled review for tomorrow.
- The app and alignment suites passed 170 tests with one warning. The JavaScript audio tests passed. English and Hindi have the same interface keys.
- I did not test a human voice, a physical phone, or a screen reader. A native speaker should review the edited Hindi before release.
- The patches leave the matcher, service configuration, credit limits, and deployment alone. I made no commits, pushes, or deployments.

## Skills used

For the wording and report I used `copy-taste`, `unslop`, `writing-guidelines`, `technical-writing`, `in-your-own-words`, and `ste100`. For layout and verification I used `frontend-design`, `design-taste-frontend`, `accessibility-review`, and `verify-like-a-user`.
