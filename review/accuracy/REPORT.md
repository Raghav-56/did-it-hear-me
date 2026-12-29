# Kaan accuracy review

On the saved dev readings, the patch raises slip detection from **467/524 to 524/524** and cuts false flags from **150/12,006 to 90/12,006**. The app itself marked **520/524** slips. The scorer credits four more because it treats every word beyond the cursor as a mistake. All four are repetitions of the same Hindi substitution at the end of a page.

The patch applies to origin/main at `810933ea7f4bb38f87a12551cdc749d59d4aabcb`. I ran the comparison at `8e7b5a95f2a84f7633427ee44ea929dc85d48d0b`. The scorer, matching code, slip generator, alignment tests and saved dev file are identical at both commits. Both include the mixed-script fixes in `6aa4102`, which already raised the original 341 catches to 467. This patch changes only the matcher and its tests.

## Saved dev results

Each language has 20 readings. Percentages use the scorer's rounding. The last column counts all words Kaan left unjudged, including slips.

| Language | Slips | Caught before | Caught after | Good words | False before | False after | Unjudged before / after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hindi | 56 | 48 (86%) | 56 (100%) | 1,314 | 9 (0.7%) | 9 (0.7%) | 38 / 20 |
| Bengali | 48 | 44 (92%) | 48 (100%) | 1,062 | 19 (1.8%) | 8 (0.8%) | 9 / 10 |
| Marathi | 44 | 44 (100%) | 44 (100%) | 1,046 | 7 (0.7%) | 3 (0.3%) | 24 / 19 |
| Telugu | 36 | 32 (89%) | 36 (100%) | 864 | 0 (0.0%) | 0 (0.0%) | 4 / 0 |
| Tamil | 48 | 43 (90%) | 48 (100%) | 1,012 | 50 (4.9%) | 33 (3.3%) | 68 / 0 |
| Gujarati | 52 | 44 (85%) | 52 (100%) | 1,208 | 0 (0.0%) | 0 (0.0%) | 38 / 20 |
| Kannada | 44 | 28 (64%) | 44 (100%) | 1,006 | 16 (1.6%) | 11 (1.1%) | 15 / 0 |
| Malayalam | 40 | 36 (90%) | 40 (100%) | 960 | 29 (3.0%) | 14 (1.5%) | 26 / 20 |
| Punjabi | 60 | 52 (87%) | 60 (100%) | 1,370 | 6 (0.4%) | 6 (0.4%) | 18 / 0 |
| Odia | 48 | 48 (100%) | 48 (100%) | 1,032 | 12 (1.2%) | 4 (0.4%) | 2 / 6 |
| English | 48 | 48 (100%) | 48 (100%) | 1,132 | 2 (0.2%) | 2 (0.2%) | 0 / 0 |
| **All** | **524** | **467 (89%)** | **524 (100%)** | **12,006** | **150 (1.2%)** | **90 (0.7%)** | **242 / 95** |

False flags fell from 24 to 14 on clean plain readings, 16 to 10 with hiss, 12 to 7 with competing speech, 29 to 18 on stumbles and 69 to 41 on good words in slip readings. Kaan caught 372/372 swaps and 152/152 drops by the benchmark rule, up from 319 and 148.

## What the benchmark measures

- All 220 rows and 670 clips were present. The clips contained 12,962 timed transcript tokens. None was empty or excluded. The splitter uses whitespace, keeps internal punctuation and attaches standalone punctuation to a neighbour. No transcript token contained multiple whitespace-separated words.
- After a half interval, the generator waits at least nine words between targets. Each needs at least four sound units. It drops every third target unless that would erase the sentence. It selects replacements from the same page below 0.4 similarity. I checked the saved zero-based positions against the actual `said` text. All 372 replacements changed the target, all 152 drops removed it, and every other word matched. All 44 stumble prompts preserved the printed words in order. Rebuilding prompts with newer main code changes 32 of 88 slip readings, including positions in eight. Scoring correctly uses the saved labels.
- The follower aligns each clip by edit distance in a window around the cursor. It allows skips, extra speech and rereading. A later reading can improve a mark. The scorer counts `miss`, `skip` and the unread tail. The app's review list contains only the first two. On main, 12 catches and 12 false flags came from unread tails. On the patch those counts are four and zero. Counting only actual review marks gives 455 catches and 138 false flags before, 520 and 90 after. An unjudged word counts against recall only when it was a planted slip.
- NFC handles decomposed vowel signs and canonical nukta forms. The sound model also ignores nukta, suppresses an inherent vowel after a virama and folds some final vowel signs. That can hide real contrasts. I found 70 non-NFC printed Bengali tokens and 16 non-NFC Kannada transcript tokens. No printed or heard tokens contained digits, ZWJ or ZWNJ. Tests cover joiners and native digits separately. The dev scores say nothing about number accuracy.

## What changed in the matcher

All 57 remaining misses on main targeted Latin words. Four came from one omission on the Kannada page. The aligner credited both `year engineers` for the transcription of `engineers` alone. A join now has to score higher than either component, in either direction. This allows genuine mixed-script joins such as `bus से` heard as `बससे`. It removed 18 false flags where two Malayalam page words shared one transcript token.

The other 53 misses were unjudged. Kaan now keeps partial sound similarity when placing uncertain words. Previously it assigned the same low score to every uncertain transcription. After one omission it could discard the remaining clip, as it did for eight good Bengali words. For an uncertain cross-script pair, Kaan checks the neighbouring matches before flagging a substitution. Both neighbours must match, both words must have consonants, and at least two edits must change more than half the longer consonant sequence. Numbers stay unjudged. The left match can come from the previous breath.

Tamil loanwords can use the same letters for voiced and unvoiced stops. The patch allows those pairs across scripts and reads English `dge` as one consonant. Longer Tamil words can match colloquial consonant clusters when the rest agrees. This removed 13 false flags. Kannada final short and long a can count as close when the shorter form ends in a bare consonant. That removed six. The patch keeps an explicit virama distinct in this rule.

## Limits and provenance

The patch cleared 70 old false flags and introduced 10. Three new flags pair English `boat` with Kannada `ಬೋರ್ಡ್`, and five involve Malayalam transcriptions of `laughed`. Tamil still has the highest false rate. Broader pronunciation rules can hide real slips. A transcript cannot tell us whether the voice, recognition or printed text caused a discrepancy.

There are only 131 distinct planted positions across two pages in 11 languages. Voices and noise reuse them. The 57 misses cover just 15 positions. I used these readings to develop the rules. The repeated runs check reproducibility, not generalization. The next useful evidence would be independently labelled human readings with natural slips and short-word contrasts.

The rival review in `~/kaan-review/rivals/MATCHING-NOTES.md` informed the two-neighbour check. Vachan and Kirdaar separate evidence of position from evidence about a word. I also used the notes' suggestions to compare merges with real omissions, test a restart after two sentences share an opening, and count abstentions separately. I copied no rival code and ran none.

## Reproduction

I ran these commands from the repository root with Python 3.14.4, pytest 9.2.0 and Ruff 0.17.8.

```sh
python3 panna/bench.py score panna/results/bench-dev.json
python3 -m pytest --noconftest -q panna/tests/test_align.py
ruff check panna/panna/align.py panna/panna/text.py panna/tests/test_align.py
ruff format --check panna/panna/align.py panna/panna/text.py panna/tests/test_align.py
git diff --check
```

I used an isolated test environment and skipped the service fixtures. The patch passed `git apply --check` on the baseline. All 132 alignment tests passed. The new join, substitution, Tamil, Kannada and joiner cases failed before their respective fixes. Both Ruff checks passed. I alternated five baseline and five patched score runs. Each side produced identical tables on all five runs. The saved file's SHA-256 was `a3eb18d9c95d7af91fd26a3a70c945d772d96d42830e1f3ad0adfdbb71c4bf86`. I used no Sarvam calls or held-out results.

I used the `diagnosing-bugs`, `systematic-debugging`, `pstack:tdd`, `pstack:benchmark-checklist` and `pstack:unslop` skills.
