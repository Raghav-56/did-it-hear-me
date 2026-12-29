# Matching speech to print in Kaan

29 December 2026 · Static source review for the accuracy team

**Keep three possibilities open when a word differs.** A reader can say another word, the recogniser can write another word, or the scanner can put the wrong word on the page. Vachan estimates which text fits the sentence. It has no independent test of what the reader said. Its classifier sees text, with no waveform, alternative transcript or scan crop.[45] A plausible word in a plausible sentence can still be a transcription error.

## How Vachan decides

I inspected the default branch when GitHub reported `fc74eec`. Links follow the default branch. I ran no external code or models.

1. **Receive a pause-delimited clip.** The segment route checks for a completed request with the same client identifier and can restrict a retry to one sentence. It transcribes with word times in verbatim mode, without supplying page vocabulary.[41][45]
2. **Choose a search region.** The normal window goes back five words or to the start of the sentence containing the last reached word, whichever is earlier. It looks up to 60 words ahead. A targeted reread searches only the chosen sentence and leaves overall progress alone.[39][42]
3. **Reduce spelling noise.** Unicode normalization, punctuation removal, numeral folding and script-specific rules come before alignment. Some vowel-length variants count as equal only on longer strings. Short function words keep more distinctions.[43]
4. **Place the transcript.** A dynamic program accounts for every heard word and may end anywhere on the page. Forward starts cost more than backing up. Text substitution costs the edit distance divided by the longer word length. A skip costs 0.70, an insertion 0.75, a filler 0.10. Joining two words in either direction costs 0.05 and requires exact equality after normalization.[39]
5. **Decide whether to move.** Vachan trims unsupported edge skips. It counts accepted page positions plus near substitutions at distance at most 0.34, divided by heard word count. Below 0.40 it holds position. This ratio can count two page words for one spoken compound. Accepted forward jumps fill in intervening skips. A targeted retry also checks both sentence edges.[39]
6. **Classify only the disagreements.** It filters out some repeats and false starts. Skips and inside-sentence additions follow explicit rules. It groups substitutions by sentence for Prism, which chooses among an equivalent form, a plausible scan fault and a reading slip.[39][42][45]
7. **Read confidence asymmetrically.** A variant needs probability at least 0.50 for acceptance. A reading slip needs at least 0.70. Below either threshold the app defers. A scan-fault choice has no equivalent confidence floor. A failed classifier request becomes uncertain.[40][42] The separate resolution route requires a user action to change the text.[44]

**Two details worth testing.** The unjudgeable-word exception converts a substitution to a match after the position check. An omitted number can still go through the separate skip path.[39][42] Vachan preserves a prior good word against a later skip, but a new substitution can overwrite it. Its explicit sentence retry can retain an earlier take.[42][41] For recall, a later partial retelling can be assessed only on missing points, carrying forward credit on the rest.[46]

Vachan tests clip joins, line jumps and vowel length.[47] Its public accuracy figures for changed and omitted words come from altering the reference text against recorded speech.[1] That procedure cannot measure how often a recogniser silently corrects a natural slip.

## Other approaches worth comparing

| Project | What the source checks | Lesson for Kaan |
| --- | --- | --- |
| Bolbo | Matches the recent transcript tail to nearby text. The long-tail path requires stronger evidence to jump far. It can retry with a shorter suffix.[51] | Require more than one common word before crossing a line. Test the short fallback independently. |
| Kirdaar | Advances, offers help or waits based on coverage, a continuous run and the amount of script matched.[53] | Separate evidence of position from evidence about one word. |
| Paathshaam | Checks word clarity relative to call noise and reserves an uncertain class for weak evidence. An empty transcript gets separate handling.[54][49] | A bad stretch of audio should not create a string of permanent practice cards. |
| PadhoSath | Compares normalized words by edit similarity, allows pairs to join and records long pauses independently of correctness.[48] | Measure pauses separately from mistakes. |
| Manan | Finds an ordered subsequence of similar tokens in a paragraph.[50] | Good baseline for coverage. A missing match alone cannot tell a substitution from an omission. |
| Maatra | Aligns sounds across the line, then decides at each printed word boundary whether the cost is low enough.[55] | Test whether moving a space changes which short word receives the mark. |
| Take a Part | Uses stronger similarity requirements for short words while following a script.[52] | A single letter can change the whole meaning of a short word. |

## How the other entries check memory

- **Separate reading from recall.** Limn maps speech to an idea and can return no match.[72] Maatra measures spoken words against a printed line, but it checks a retelling against individual story events. Invalid event scores cause an error, and 0.50 is the cutoff for including an event.[55][105]
- **Let the source limit the answer.** Yaad resolves selected line numbers back to the original text before checking each idea.[104] Parag-Y-26 drops an evidence identifier if the sentence is outside the valid set.[94] Folio rejects recall ranges outside the chapter.[68]
- **Keep uncertainty visible.** Krrishkumar125 sends low-confidence ideas to a second grader below 0.65.[65] ReadBack treats a second opinion below 0.75 as uncertain.[69] Manan's grading endpoint returns both the selected level and confidence.[101] These thresholds describe different questions and need separate calibration.
- **Measure the next visit.** PadhoSath excludes demo and uncertain outcomes from its first-review count.[100] Kirdaar distinguishes previews from recorded practice and schedules a morning return in India.[102] Sunao avoids duplicate questions from the same lines.[82]

For Kaan, I would measure the first unaided reading of a previously marked word on a later day. Keep the same-session replay out of that number. A better match within seconds shows what happened on that attempt, with no evidence yet about retention.

## First held-out result for Kaan

The published run at `810933e` reports 448 of 492 slips caught and 132 of 11,208 good words flagged on synthetic readings.[114][115] Break down the next error review by language. Tamil and Malayalam account for 89 of the 132 false marks. Hindi missed 12 of its 52 planted slips.[114] Inspect the affected recordings and separate word-boundary errors from substitutions before changing a shared threshold. Once these examples guide changes, reserve fresh pages for the next evaluation.

## What I would measure next

Kaan at `6aa4102` already protects a better prior mark, carries up to two unplaced words forward and restricts joins across scripts. Its normal window looks back 30 words. It requires matches for at least 35% of non-number speech, with a minimum of one and an extra guard for numbers.[59] Its sound costs and mixed-script checks make competitor thresholds poor defaults.[64][59]

- **First test jumps and restarts.** Use two consecutive sentences that share their first three words. Stop halfway through the second, start it again, then try an unrelated remark ending with one of those words. Count misplaced positions and false skips separately. Repeat with a genuine skipped line.
- **Then test spacing.** Pair a recogniser merge with a genuine missing short word between two longer words. Preserve examples across scripts, including a Latin name inside an Indic sentence. Count rescued merges and hidden omissions separately.
- **Test attribution with the same disagreement.** Use the same printed and transcribed pair in three fixtures. Change which of the scan, the audio and the transcript is wrong. A text-only decision sees identical inputs. Keep the reader's playback and override available, and require confirmation before changing print.
- **Keep measurement independent.** Report clean false marks, planted-slip detection and abstentions separately on unseen pages. Split synthetic audio, human audio with edited references and naturally occurring human slips. The root README's improved mixed-script scores reuse the tuning recordings.[56]

## Sources

[1] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/README.md
[39] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/lib/align.ts
[40] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/lib/verdict.ts
[41] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/app/api/pages/%5Bid%5D/segments/route.ts
[42] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/lib/reading.ts
[43] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/lib/text.ts
[44] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/app/api/mismatches/%5Bid%5D/resolve/route.ts
[45] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/lib/sarvam.ts
[46] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/app/api/pages/%5Bid%5D/recap/route.ts
[47] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/tests/align.test.ts
[48] https://raw.githubusercontent.com/nikhil822/Padho_Sath/HEAD/server/src/lib/compareReading.js
[49] https://raw.githubusercontent.com/aarushitandon0/PaathShaam/HEAD/backend/paathshaam/scoring.py
[50] https://raw.githubusercontent.com/jaggudada333/Manan/HEAD/lib/client/align.ts
[51] https://raw.githubusercontent.com/twok020101/bolbo/HEAD/web/book/follow.ts
[52] https://raw.githubusercontent.com/sidkhuntia/take-a-part/HEAD/public/js/follow.js
[53] https://raw.githubusercontent.com/nitishagar/kirdaar/HEAD/src/reading/follow.ts
[54] https://raw.githubusercontent.com/aarushitandon0/PaathShaam/HEAD/backend/paathshaam/align.py
[55] https://raw.githubusercontent.com/goodchanges/maatra/HEAD/lib/aloud.ts
[56] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/README.md
[59] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/panna/align.py
[64] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/panna/text.py
[65] https://raw.githubusercontent.com/Krrishkumar125/panna/HEAD/src/recall.mjs
[68] https://raw.githubusercontent.com/Arshgill01/folio/HEAD/recall_verification.py
[69] https://raw.githubusercontent.com/sk-nayaz/ReadBack/HEAD/server.js
[72] https://raw.githubusercontent.com/kadoo69/limn/HEAD/src/lib/sarvam/prism.ts
[82] https://raw.githubusercontent.com/SameerSri72/sunao/HEAD/recall.py
[94] https://raw.githubusercontent.com/Parag-Y-26/panna/HEAD/backend/story_engine.py
[100] https://raw.githubusercontent.com/nikhil822/Padho_Sath/HEAD/server/src/lib/schedule.js
[101] https://raw.githubusercontent.com/jaggudada333/Manan/HEAD/app/api/grade/route.ts
[102] https://raw.githubusercontent.com/nitishagar/kirdaar/HEAD/src/reading/schedule.ts
[104] https://raw.githubusercontent.com/mayanktiwari-cmd/Yaad/HEAD/lib/sarvam/teach.ts
[105] https://raw.githubusercontent.com/goodchanges/maatra/HEAD/lib/retelling.ts
[114] https://github.com/Raghav-56/kaan/blob/810933ea7f4bb38f87a12551cdc749d59d4aabcb/panna/results/bench-held-out.md
[115] https://github.com/Raghav-56/kaan/blob/810933ea7f4bb38f87a12551cdc749d59d4aabcb/panna/bench.py
