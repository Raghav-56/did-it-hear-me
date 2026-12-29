# What sets Kaan apart in Read More Books

29 December 2026 · Sarvam Year-End Hackathon · Read More Books

**Let the reader hear what Kaan heard.** Vachan already follows a reader and revisits difficult words.[1] Manan adds a fluency history and spoken review.[13] Paathshaam excludes uncertain words when the line is noisy.[12] A demo that ends with a score and a quiz leaves the best part of Kaan out.

## What the entries offer

I reviewed the seven requested projects first, then selected 23 more from a GitHub search for December repositories mentioning Sarvam and "Read More Books" in their READMEs.[37] I focused on oral reading, word practice and recall. Two projects share a name, so I distinguish them by owner.

The table separates README claims and likely reader benefits from what I found in selected source files. I did not run rival code or verify official submission, deployment, performance, privacy or learning results. Private and unindexed projects are outside the search. Rival links follow the public branches and may change.

| Entry | What the reader does | What works well on paper | What the source shows |
| --- | --- | --- | --- |
| Vachan | Reads a scan, checks suspected speech or scan errors, retells the page later and can contribute audio to a shared book.[1] | A listener gives the reader a reason to finish. The reported human audio test altered the printed text, so its detection figures do not establish how often it catches natural slips.[1] | Aligns near the cursor and asks Prism about substitutions by sentence. The scan decision uses text alone. It keeps earlier takes on explicit sentence retries.[39][45][41] |
| Krrishkumar125 | Explains a section in another language, edits the transcript and compares two attempts on the same passages.[2] | Separates immediate recovery from next-day recall. Saved lines still work offline.[2] | Routes an idea to a second grader when the first probability falls below 0.65.[65] |
| Parag-Y-26 | Interrupts oral reading to ask about a character or word and gets a story map limited to the plot so far.[3] | Distinguishing printed dialogue from spoken commands matters in fiction. Its deployment and video fields were blank.[3] | Highlights a word within the transcript. Recall feedback drops references to unknown sentences.[97][94] |
| Limn | Starts with a belief, finds a passage that addresses it and can revisit the idea later.[4] | A refusal to suggest a weak match protects the reader's time. One person judged its reported matching exercise.[4] | Tracks which idea the speaker is discussing. A response can select no idea.[67][72] |
| Folio | Chooses a stretch of a PDF that fits a spare few minutes and checks a later account against the original page.[5] | Keeps figures and layout available when a reader needs to check a detail. Estimates for scans are rough.[5] | Rejects recall ranges outside the chapter and samples up to 12 pages by default.[68] |
| ReadBack | Explains a passage, inspects a possible contradiction beside the source and retries in an interview exercise.[6] | Lets a student work out an idea in a familiar language before answering in English. The reported speech checks used synthetic voices.[6] | Verifies the cited source index and treats a second verdict below 0.75 as uncertain.[69] |
| Yaad | Explains a hidden passage, fills gaps in a follow-up and revisits the same ideas after a day.[7] | Keeps the delayed check separate from the demo's accelerated review. Speech output covers fewer languages directly than input.[7] | Resolves evidence to actual source lines before grading ideas and withholds a suggested review rating on uncertainty.[104][70] |
| Manan | Reads a paragraph aloud, sees missed words and daily fluency, then answers questions about the page.[13] | Links the feedback to the photographed paragraph. The reader can check a definition without losing their place.[13] | Uses an ordered match of similar words to measure paragraph coverage. Recall grades include confidence.[50][101] |
| PadhoSath | Reads a schoolbook sentence, tries a doubtful word again and practises with a parent who gets spoken instructions.[9] | A child gets another chance before coaching begins. Unclear readings leave the review schedule alone.[9] | Scores normalized word pairs, including split or merged tokens. Long pauses are separate flags. First-review statistics exclude uncertain outcomes and demos.[48][100] |
| Paathshaam | Reads a textbook page by phone, practises words and answers questions. A teacher sees repeated difficulties.[12] | It withholds judgment on low-signal words. Its public walkthrough uses saved demo data, so it cannot establish how calls go with families.[12] | Weak audio can turn a doubtful substitution into an uncertain word. An empty call gets its own handling.[54][49] |
| Bolbo | Reads as the page advances, hears help at a difficult word and narrates a puppet story from memory.[11] | A hesitant reader gets a spoken prompt without collecting error marks.[11] | Uses recent letters to estimate position. A distant jump on the longer comparison needs extra evidence. A missing audio file need not block a text question.[51][103] |
| Maatra | Learns Kannada letters inside familiar words, reads the lines aloud and retells story events.[8] | Tests decoding and plot memory separately. Its authors saw most of the evaluation recordings while designing the rule.[8] | Aligns sounds across a line and decides whether each word matched at its boundary. A separate check scores each story event.[55][105] |
| Dhai Akhar | Gradually switches scripts, reads a page aloud and checks which words the recogniser matched.[10] | Tries unfamiliar words to see whether the reader can use the letters elsewhere. Its speech tests used computer voices.[10] | Matches letters across spaces and then counts hits within each printed word.[71] |
| Kirdaar · nitishagar | Plays a character, hears the scene with their own lines and answers the character on later days.[15] | The same character gives readers a reason to return. Its authors say they have yet to measure outcomes with readers.[15] | Combines coverage and an uninterrupted run with the amount of script matched to decide when to advance. Scheduled reviews fall at 9 am IST.[53][102] |
| Take a Part | Reads a role opposite prerecorded voices or takes a part in a text they bring along.[14] | The cast waits for the reader. The reported recognition trials cover partial lines and noise with simulated readers.[14] | Applies stricter matching to short words in a line.[52] |
| Jo Padha So Hua | Reads a Hindi story where a different spoken word changes the action on the page.[17] | A child can see a change in meaning and correct it. The authors have yet to test children's microphones.[17] | The last recognized choice in a defined position wins. This is a limited vocabulary for each scene.[87] |
| SMRITI · whyparamvir | Reads aloud to advance an illustrated scene and retells it afterwards.[16] | The scene waits during a pause. Tapping words gives readers a way to continue in a quiet room.[16] | Searches forward in a window sized to the transcript, with 14 words of extra room.[73] |
| Kahani Saathi · RajRudra06 | Brings home a page in another language, repeats sentences and retells the story to a character.[22] | A parent can first correct the scan and later compare the retelling to what the child said.[22] | Uses ordered word coverage. The highest feedback band starts at 80%.[79] |
| Jumbo Reads | Reads aloud beside an adult who chooses when to repeat a page. Hard words return before the next reading.[20] | The family can practise without recording the child.[20] | Keeps up to two trouble words per page and resets the wait after a difficult attempt.[77] |
| Anaganaga | Learns a script in stories and tries reading unfamiliar signs aloud.[21] | A sign tests whether the letters make sense outside the story. The authors report errors on photographed signs.[21] | Allows specific vowel and consonant variants when checking a spoken sign.[93] |
| PageQuest | Combines short readings with vocabulary, spoken practice and comprehension challenges.[18] | Makes understanding part of progress. The README says the scoring backend exists and the reader screens are unfinished.[18] | Uses an ordered word comparison and lists each missed spelling once. The repository also contains a reading modal, so the README's UI status may be stale.[75][98] |
| Sunao | Retells a photographed page and answers questions the next day about details missed or confused.[25] | Reads the source line back when the reader needs help or the grader is unsure.[25] | Avoids asking two new questions about overlapping source lines.[82] |
| Kitaab Band | Recalls a passage aloud while the app compares each line to the source.[19] | Shows a conflicting detail alongside the original while the reader is still speaking.[19] | Keeps provisional checks separate from the final result. A failed interim check need not stop listening.[88] |
| Boikawtha | Explains a chapter aloud and gets an interruption when the explanation grows vague.[26] | Targets the point where an explanation needs work. How often it interrupts unnecessarily remains unclear.[26] | A separate prompt helps a stalled reader resume even with an empty transcript.[83] |
| Reading Circle | Listens to a section, answers aloud and can compare an offline answer to the book.[23] | A failed microphone need not send the reader back to the beginning.[23] | Its language exercise splits hyphenated forms and aligns words by sound in order.[80] |
| Kitab · kckckc23 | Photographs a page, hears a translation and asks about a line by voice.[24] | Reopening the saved translation avoids paying for the same page again.[24] | Requests three questions and drops incomplete pairs. This filter alone cannot establish whether the page supports an answer.[81] |
| Blurt | Records a thought after reading and hears a recap based on it at the next sitting.[27] | Recalls what mattered to the reader when they put the book down.[27] | Groups notes into sessions and checks the last note for an open question.[84] |
| Shravan Smaran | Listens with family in different languages and revisits questions through scheduled cards.[28] | A reader's own questions become material for later practice.[28] | Stores the question reference and due date for each reader.[85] |
| Nisrit · Ranganath-09 | Marks confusing lines, writes what they remember and explains an idea aloud.[113] | The follow-up can address a gap the reader missed as well as one they noticed.[113] | The spoken explanation uses up to four retrieved passages. Its pass mark is 8 out of 10, while the quiz uses 7 for high accuracy.[109][110] |
| Readro | Looks up unfamiliar words and connects a passage to earlier parts of a PDF.[112] | Offers a way to check a reference without abandoning the book.[112] | The vocabulary route accepts a prompt and optional session identifier. I could not establish speech tracking from that route.[108] |
| Kaan at `6aa4102` | Reads a printed page, replays a marked word in their own voice and compares it with a slow reading. They can override the mark and later review words and meaning.[56][58][60] | The reader can inspect what the microphone picked up before trusting a mark. The original recording stays in the tab for replay, though ordinary reading clips go to Sarvam for transcription.[57][58] | A better match replaces the old one at the same page position. The app can already replay the surviving time range.[59][58] |

## What distinguishes Kaan

Kaan pairs a published experiment on speech buried in noise with a warning during reading and a replay of the reader's specific word beside a slower model voice.[62][58] A reader who disagrees can clear the underline. The server then uses the unresolved words when it first builds word cards.[58][60]
I found no other README describing that full sequence. Other projects cover individual parts, including uncertainty, replay and retries.[9][12][15]

Kaan compares sounds across nine Indic scripts, accepts close matches and gives credit when the reader goes back on their own.[64][59]
Its schedule can bring back both questions and words over five intervals.[60][63]

**Use the held-out result in the demo.** On 220 synthetic readings of previously unused pages, Kaan caught 448 of 492 planted slips and flagged 132 of 11,208 good words by mistake.[114][115] Hindi detection was 40 of 52, and Tamil had 58 false marks among 940 good words.[114] Those differences make a good case for letting readers check an underline. The 70 out of 70 result covers the easier samples. Neither test establishes accuracy for human readers.[56][57]

## Two changes to demonstrate

1. **Check the microphone before starting.** Compare a moment of room sound with a few seconds of reading on the device. Let the reader listen back and move closer before sending a page. Kaan's existing warning arrives ten seconds into a reading.[58][61] A level check can spot a weak signal, but cannot predict the transcript.
2. **Hear a word both times.** When a reader goes back to the same word unprompted, keep both clips available in the report. Today the better match replaces the earlier one.[59][58] Hearing both lets the reader judge what changed. Only a later, separately aligned reading of the same word qualifies. A manual override supplies no second recording.

Both changes use the browser's existing audio path. Neither needs an extra model request. The first helps before the reader sends speech for transcription. The second makes a successful retry audible even when the final page has no underlines.

## Patch checks

I built and verified the final diffs against local `origin/main` at `810933ea7f4bb38f87a12551cdc749d59d4aabcb`. The comparison above uses the earlier `6aa4102` snapshot. Both patches preserve the later home screen and recall changes.

**If combining reviews, apply Judge first.** Apply Judge's `01-first-page.patch` and `02-reading-feedback.patch`, then apply the two Rivals patches in either order. Both sequences passed syntax checks and all 30 Node tests on the combined frontend. In reverse order, Judge's feedback diff cannot find its original reading bar and report lines. The first-page diff alone works in either order. I left Judge's files untouched.

- `01-mic-check.patch` adds **Check my mic** to the reading controls. After a second of room sound, read the displayed words for four seconds. The result distinguishes silence, low contrast with the room, clipping and a signal above the room. Playback uses only the reading portion. A sustained non-speech sound can also pass this level check.
- `02-hear-both.patch` adds **Play both readings** to the report. Try a marked substitution, pause long enough for the underline, then reread the same phrase before finishing. When Kaan matches that word on a later clip, the reader can play both attempts in order. A skip, the built-in example, missing timing or an override alone cannot make a pair. Both attempts must reach the aligner separately. Leaving the reading clears the replay.

On fresh copies of the relevant files I ran `git apply --check` and `git apply --whitespace=error` for each diff alone and in both orders. From `panna/` I ran the following with Node 24.24.0.

```sh
node --check static/app.js
node --check static/audio.js
node --test --test-isolation=none tests/*.test.mjs
```

Before implementation the microphone tests had no capture function, and the existing one-word playback could not produce a pair. A regression test also caught a second microphone request while a spoken note awaited permission. The check now refuses to start during another recording. The baseline had 15 tests. I got 25 passes for patch 01, 20 for patch 02 and 30 together in either order.

I also exercised both interface languages with a temporary Node simulation of the page, microphone and requests. Kaan's Python aligner placed नई and then नीली at the same position. The playback contained both generated tones in sequence. The simulation covered an active note, permission denial, retry, closing during permission and starting a fresh reading. The check and both playbacks made zero network requests. I used no physical microphone, browser or live service. These checks cover the controls and audio handling. Recognition accuracy remains a separate question.

## Method

I used research for primary-source discovery, grounded-citations for the URL ledger, copy-taste and unslop for wording, and TDD for failing and passing checks. I inspected Kaan in this worktree at the local `origin/main`. I ran no rival code or live demos.

## Sources

[1] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/README.md
[2] https://raw.githubusercontent.com/Krrishkumar125/panna/HEAD/README.md
[3] https://raw.githubusercontent.com/Parag-Y-26/panna/HEAD/README.md
[4] https://raw.githubusercontent.com/kadoo69/limn/HEAD/README.md
[5] https://raw.githubusercontent.com/Arshgill01/folio/HEAD/README.md
[6] https://raw.githubusercontent.com/sk-nayaz/ReadBack/HEAD/README.md
[7] https://raw.githubusercontent.com/mayanktiwari-cmd/Yaad/HEAD/README.md
[8] https://raw.githubusercontent.com/goodchanges/maatra/HEAD/README.md
[9] https://raw.githubusercontent.com/nikhil822/Padho_Sath/HEAD/README.md
[10] https://raw.githubusercontent.com/JeevanR15/dhai-akhar/HEAD/README.md
[11] https://raw.githubusercontent.com/twok020101/bolbo/HEAD/README.md
[12] https://raw.githubusercontent.com/aarushitandon0/PaathShaam/HEAD/README.md
[13] https://raw.githubusercontent.com/jaggudada333/Manan/HEAD/README.md
[14] https://raw.githubusercontent.com/sidkhuntia/take-a-part/HEAD/README.md
[15] https://raw.githubusercontent.com/nitishagar/kirdaar/HEAD/README.md
[16] https://raw.githubusercontent.com/whyparamvir/SMRITI/HEAD/README.md
[17] https://raw.githubusercontent.com/boxed-dev/jo-padha-so-hua/HEAD/README.md
[18] https://raw.githubusercontent.com/Abhinay2007/PageQuest/HEAD/README.md
[19] https://raw.githubusercontent.com/AkagamiShankz007/SYEHack/HEAD/README.md
[20] https://raw.githubusercontent.com/vishesh-rathi/kahaani-saathi/HEAD/README.md
[21] https://raw.githubusercontent.com/PranavAdityaBoda/Anaganaga/HEAD/README.md
[22] https://raw.githubusercontent.com/RajRudra06/sarvam-hackathon-2026/HEAD/README.md
[23] https://raw.githubusercontent.com/Zugzwang-world/reading-circle/HEAD/README.md
[24] https://raw.githubusercontent.com/kckckc23/kitab/HEAD/README.md
[25] https://raw.githubusercontent.com/SameerSri72/sunao/HEAD/README.md
[26] https://raw.githubusercontent.com/soumyachk101/Boikawtha/HEAD/README.md
[27] https://raw.githubusercontent.com/vtbossss/blurt/HEAD/README.md
[28] https://raw.githubusercontent.com/myidentity/shravan-smaran/HEAD/README.md
[37] https://api.github.com/search/repositories?q=%22read+more+books%22+sarvam+in%3Areadme+created%3A%3E%3D2026-12-01&per_page=100
[39] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/lib/align.ts
[41] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/app/api/pages/%5Bid%5D/segments/route.ts
[45] https://raw.githubusercontent.com/ayushgade06/vachan/HEAD/lib/sarvam.ts
[48] https://raw.githubusercontent.com/nikhil822/Padho_Sath/HEAD/server/src/lib/compareReading.js
[49] https://raw.githubusercontent.com/aarushitandon0/PaathShaam/HEAD/backend/paathshaam/scoring.py
[50] https://raw.githubusercontent.com/jaggudada333/Manan/HEAD/lib/client/align.ts
[51] https://raw.githubusercontent.com/twok020101/bolbo/HEAD/web/book/follow.ts
[52] https://raw.githubusercontent.com/sidkhuntia/take-a-part/HEAD/public/js/follow.js
[53] https://raw.githubusercontent.com/nitishagar/kirdaar/HEAD/src/reading/follow.ts
[54] https://raw.githubusercontent.com/aarushitandon0/PaathShaam/HEAD/backend/paathshaam/align.py
[55] https://raw.githubusercontent.com/goodchanges/maatra/HEAD/lib/aloud.ts
[56] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/README.md
[57] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/README.md
[58] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/static/app.js
[59] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/panna/align.py
[60] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/panna/app.py
[61] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/static/chunker.js
[62] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/LISTENING_TEST.md
[63] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/panna/schedule.py
[64] https://github.com/Raghav-56/kaan/blob/6aa4102262c531f222ab547112082df83ab7e1c7/panna/panna/text.py
[65] https://raw.githubusercontent.com/Krrishkumar125/panna/HEAD/src/recall.mjs
[67] https://raw.githubusercontent.com/kadoo69/limn/HEAD/src/app/api/follow/route.ts
[68] https://raw.githubusercontent.com/Arshgill01/folio/HEAD/recall_verification.py
[69] https://raw.githubusercontent.com/sk-nayaz/ReadBack/HEAD/server.js
[70] https://raw.githubusercontent.com/mayanktiwari-cmd/Yaad/HEAD/lib/recall.ts
[71] https://raw.githubusercontent.com/JeevanR15/dhai-akhar/HEAD/lib/listen.mjs
[72] https://raw.githubusercontent.com/kadoo69/limn/HEAD/src/lib/sarvam/prism.ts
[73] https://raw.githubusercontent.com/whyparamvir/SMRITI/HEAD/src/lib/follow.ts
[75] https://raw.githubusercontent.com/Abhinay2007/PageQuest/HEAD/src/features/voice/score.ts
[77] https://raw.githubusercontent.com/vishesh-rathi/kahaani-saathi/HEAD/lib/practice.ts
[79] https://raw.githubusercontent.com/RajRudra06/sarvam-hackathon-2026/HEAD/src/lib/repeat/match.ts
[80] https://raw.githubusercontent.com/Zugzwang-world/reading-circle/HEAD/web/src/moments/language/compareWords.ts
[81] https://raw.githubusercontent.com/kckckc23/kitab/HEAD/app/api/recall/route.ts
[82] https://raw.githubusercontent.com/SameerSri72/sunao/HEAD/recall.py
[83] https://raw.githubusercontent.com/soumyachk101/Boikawtha/HEAD/src/app/api/check/route.ts
[84] https://raw.githubusercontent.com/vtbossss/blurt/HEAD/services/api/app/services/recaps.py
[85] https://raw.githubusercontent.com/myidentity/shravan-smaran/HEAD/server/smaran/cards.py
[87] https://raw.githubusercontent.com/boxed-dev/jo-padha-so-hua/HEAD/index.html
[88] https://raw.githubusercontent.com/AkagamiShankz007/SYEHack/HEAD/server/src/ws/recall.ts
[93] https://raw.githubusercontent.com/PranavAdityaBoda/Anaganaga/HEAD/web/engine.js
[94] https://raw.githubusercontent.com/Parag-Y-26/panna/HEAD/backend/story_engine.py
[97] https://raw.githubusercontent.com/Parag-Y-26/panna/HEAD/frontend/src/lib/wordHighlight.ts
[98] https://raw.githubusercontent.com/Abhinay2007/PageQuest/HEAD/src/features/reading/ReadAloudModal.tsx
[100] https://raw.githubusercontent.com/nikhil822/Padho_Sath/HEAD/server/src/lib/schedule.js
[101] https://raw.githubusercontent.com/jaggudada333/Manan/HEAD/app/api/grade/route.ts
[102] https://raw.githubusercontent.com/nitishagar/kirdaar/HEAD/src/reading/schedule.ts
[103] https://raw.githubusercontent.com/twok020101/bolbo/HEAD/worker/make/recall.ts
[104] https://raw.githubusercontent.com/mayanktiwari-cmd/Yaad/HEAD/lib/sarvam/teach.ts
[105] https://raw.githubusercontent.com/goodchanges/maatra/HEAD/lib/retelling.ts
[108] https://raw.githubusercontent.com/the-madhankumar/Readro/HEAD/src/backend/app/routes/vocab_routes.py
[109] https://raw.githubusercontent.com/Ranganath-09/Nisrith/HEAD/backend/src/nis/pravachana/service.py
[110] https://raw.githubusercontent.com/Ranganath-09/Nisrith/HEAD/backend/src/nis/manana/service.py
[112] https://raw.githubusercontent.com/the-madhankumar/Readro/main/ReadME.md
[113] https://raw.githubusercontent.com/Ranganath-09/Nisrith/master/Readme.md
[114] https://github.com/Raghav-56/kaan/blob/810933ea7f4bb38f87a12551cdc749d59d4aabcb/panna/results/bench-held-out.md
[115] https://github.com/Raghav-56/kaan/blob/810933ea7f4bb38f87a12551cdc749d59d4aabcb/panna/bench.py
