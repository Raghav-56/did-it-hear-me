import base64
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import page
import run
from hear import sarvam, score, sound


def voice(seconds=2.0):
    t = np.arange(int(seconds * sound.RATE)) / sound.RATE
    x = np.sin(2 * np.pi * 180 * t) * (1 + np.sin(2 * np.pi * 3 * t)) * 0.2
    return np.r_[np.zeros(4000), x, np.zeros(6000)]


class Sound(unittest.TestCase):
    def test_versions_differ_only_where_they_should(self):
        c = {k: sound.clip(voice(), k, "normal", 7) for k in sound.CONDITIONS}
        self.assertEqual(len({len(x) for x in c.values()}), 1)
        lead, burst, gap = (int(v * sound.RATE) for v in (sound.LEAD, sound.BURST, sound.GAP))
        changed = np.flatnonzero(c["before"] != c["quiet"])
        self.assertGreaterEqual(changed[0], lead - gap - burst)
        self.assertLess(changed[-1], lead - gap)
        self.assertGreater(np.flatnonzero(c["after"] != c["quiet"])[0], len(c["quiet"]) - int(sound.TAIL * sound.RATE))
        self.assertGreaterEqual(np.flatnonzero(c["over"] != c["quiet"])[0], lead)

    def test_levels(self):
        for name, db in sound.VOICES.items():
            x = sound.clip(voice(), "quiet", name, 1)[int(sound.LEAD * sound.RATE):][: 2 * sound.RATE - 400]
            self.assertAlmostEqual(20 * np.log10(np.sqrt(np.mean(x**2))), db, delta=0.6)

    def test_wav_round_trip(self):
        x = sound.clip(voice(), "before", "normal", 3)
        np.testing.assert_allclose(sound.from_wav(sound.to_wav(x)), x, atol=1e-4)


class Score(unittest.TestCase):
    def test_punctuation_and_scripts(self):
        self.assertEqual(score.errors("कृपया रसोई की बत्ती बंद कर दीजिए।", "कृपया रसोई की बत्ती बंद कर दीजिए")["word_error"], 0)
        self.assertEqual(score.words("ড়"), score.words("ড\u09bc"))
        e = score.errors("turn left after the temple", "after the temple")
        self.assertAlmostEqual(e["word_error"], 0.4)
        self.assertTrue(score.errors("hello there", "")["heard_nothing"])

    def test_every_sentence_scores_zero_against_itself(self):
        for lang, texts in json.loads(Path("sentences.json").read_text()).items():
            self.assertEqual(len(texts), 8)
            for t in texts:
                self.assertEqual(score.errors(t, t)["char_error"], 0, lang)

    def test_paired_range(self):
        rows = [dict(language="en-IN", index=i, speaker="s", condition=c, char_error=v)
                for i in range(20) for c, v in (("before", 0.5 + i / 100), ("quiet", 0.1))]
        r = score.paired(rows, "before", "quiet")
        self.assertAlmostEqual(r["mean"], 0.495)
        self.assertTrue(r["low"] < 0.495 < r["high"])
        with self.assertRaises(ValueError):
            score.paired(rows[:-1], "before", "quiet")


class Whole(unittest.TestCase):
    def fake(self, path, body, kind):
        """Stands in for Sarvam: 'mishears' the first word if there is loud noise before the sentence."""
        if path == "/text-to-speech":
            text = json.loads(body)["text"]
            return {"audios": [base64.b64encode(sound.to_wav(voice(1 + len(text) / 20))).decode()]}
        self.assertIn(b'name="model"\r\n\r\nsaaras:v4', body)
        x = sound.from_wav(body[body.index(b"RIFF"): body.rindex(b"\r\n--")])
        # Tell the sentences apart by length, so answers stay right when clips are sent in parallel.
        length = len(x) / sound.RATE - sound.LEAD - sound.TAIL
        spoken = min(self.texts, key=lambda t: abs(1 + len(t) / 20 - length))
        early = np.sqrt(np.mean(x[int(1.6 * sound.RATE): int(2.4 * sound.RATE)] ** 2))
        return {"transcript": spoken.split(" ", 1)[1] if early > 0.05 else spoken}

    texts = ["turn left after the temple", "water the plants now"]

    def test_run_finds_a_planted_effect_and_caches(self):
        with tempfile.TemporaryDirectory() as tmp:
            trials = run.plan({"en-IN": self.texts}, ["shubh"])
            self.assertEqual(len(trials), 16)
            client = sarvam.Sarvam(tmp, send=self.fake)
            r = run.report(run.run(client, trials, "bulbul:v3"))
            for v in r["voices"].values():
                self.assertGreater(v["before_minus_quiet"]["low"], 0)
                self.assertEqual(v["conditions"]["after"]["word_error"], 0)
            self.assertEqual(client.calls, 2 + 16)
            rows = run.run(client, trials, "bulbul:v3")
            buried = [dict(q, voice="buried") for q in rows if q["voice"] == "faint" and q["condition"] != "over"]
            part = {c: 0.1 for c in ("quiet", "before", "after")}
            hard = dict(voice_db=-46, char_error=part, before_minus_quiet=score.paired(buried, "before", "quiet"), before_minus_after=score.paired(buried, "before", "after"))
            page.build(rows, dict(r, tts="bulbul:v3", stt="saaras:v4"), buried, hard, client, Path(tmp) / "site")
            made = (Path(tmp) / "site/index.html").read_text()
            self.assertIn("<b>Yes.</b>", made)
            self.assertIn("For a voice buried", made)  # the made-up listener is not hurt by noise after
            self.assertNotIn("Tamil", made.split("<body>")[1])
            self.assertIn("0% of letters were wrong without a loud noise", made)
            page.build(rows, dict(r, tts="bulbul:v3", stt="saaras:v4"), buried, hard, None, Path(tmp) / "offline")
            offline = (Path(tmp) / "offline/index.html").read_text()
            self.assertNotIn("<audio", offline)
            self.assertIn("water the plants now", offline)
            self.assertEqual([p.name for p in (Path(tmp) / "site/clips").glob("*.wav")], ["en-IN-buried.wav"])
            again = sarvam.Sarvam(tmp, send=lambda *a: self.fail("should use the cache"))
            run.run(again, trials, "bulbul:v3")

    def test_no_key_and_cost(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit):
            c = sarvam.Sarvam(tmp)
            c.key = None
            c.speak("hi", "en-IN", "shubh", "bulbul:v3")
        t = run.plan(json.loads(Path("sentences.json").read_text()), ["shubh", "ishita"])
        self.assertEqual(len(t), 512)
        self.assertLess(run.estimate(t, "bulbul:v3"), 60)


if __name__ == "__main__":
    unittest.main()
