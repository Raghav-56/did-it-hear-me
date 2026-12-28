import unittest

from hear import score
from paired import audit


def fixture():
    return [
        dict(language=lang, index=0, speaker=speaker, voice=voice, condition=c,
             text="hi", heard=h, **score.errors("hi", h))
        for lang in ("en-IN", "test")
        for voice in ("soft", "normal")
        for speaker in ("one", "two")
        for c in ("before", "after", "quiet")
        for h in ["" if (lang, speaker, voice, c) == ("en-IN", "one", "soft", "before") else "hi"]
    ]


class Audit(unittest.TestCase):
    def test_matched_speakers_and_separate_levels(self):
        data = audit(fixture()[::-1])
        soft = data["soft"]
        self.assertEqual(soft["en-IN"]["counts"]["before"], {"clips": 2, "empty": 1})
        delta = soft["overall"]["char_error_delta"]["before_minus_after"]
        self.assertEqual(delta["sentences"], 2)
        self.assertEqual(delta["mean"], .25)
        self.assertEqual(soft["without_language"]["en-IN"]["mean"], 0)
        self.assertEqual(soft["without_language"]["test"]["mean"], .5)
        self.assertEqual(data["normal"]["overall"]["char_error_delta"]["before_minus_quiet"]["mean"], 0)

    def test_invalid_data(self):
        rows = fixture()
        for bad, reason in [
            ([], "empty"), (rows[1:], "incomplete"), (rows + rows[:1], "duplicate"),
            (rows[:-1] + [dict(rows[-1], text="bye")], "reference"),
            (rows[:-1] + [dict(rows[-1], heard="")], "inconsistent"),
            ([r for r in rows if r["condition"] != "quiet"], "condition"),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                audit(bad)
