# Did it hear me?

Does a loud noise just before you speak make speech recognition miss your words?

Built for the Sarvam Year-End Hackathon 2026, Beta Testers track. **Status: the test is built and passes its offline checks. It has not been run on Sarvam's models yet, so there are no results here.**

## How it works

1. **Bulbul** reads 32 everyday sentences in Hindi, English, Tamil and Bengali.
2. We make four versions of each: no noise, one second of noise that ends half a second before the sentence, the same noise after it, and the same noise on top of it. Each comes in a normal and a faint voice.
3. **Saaras** writes down what it hears.
4. We count wrong words and letters, and compare versions of the same sentence.

The noise *after* the sentence is the fair comparison: same noise, same clip length, but it cannot affect what came earlier unless the system listens to the whole clip at once.

## Run it

You need Python 3.12 or later, [uv](https://docs.astral.sh/uv/) and a Sarvam API key.

```bash
export SARVAM_API_KEY=your-key
uv run run.py --dry          # show the number of clips and the cost
uv run run.py --first 1      # small trial
uv run run.py                # everything, about ₹41
uv run page.py               # build docs/index.html
uv run python -m unittest    # offline tests, no key needed
```

Answers are cached in `.cache/`, so a second run costs nothing. The run stops if the estimate is above ₹50.

To try another voice model, pass `--model` and `--speakers`, for example `--model bulbul:v4-flash --speakers simran_en_customer --languages en-IN`.

## Limits

- The voices are synthetic and the noise is plain hiss.
- The sentences were written by an AI and need a check by native Tamil and Bengali readers.
- We can only see what Saaras writes, not why.

## Who wrote it

The repository owner, with an AI coding agent (Claude). All the code here was written during the hackathon, from 25 December 2026. The idea is older; no earlier code is reused.
