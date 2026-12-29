import json
import tempfile
import unittest
from pathlib import Path

from hear.sarvam import Sarvam


class TranscriptTest(unittest.TestCase):
    def test_invalid_reply_never_becomes_a_scored_result(self):
        for reply in ({}, None, [], {"transcript": None}, {"transcript": False},
                      {"transcript": 0}, {"transcript": []}, {"transcript": 7}):
            with self.subTest(reply=reply), tempfile.TemporaryDirectory() as cache:
                replies = iter([reply, {"transcript": "hello"}])
                client = Sarvam(cache, send=lambda *args: next(replies))
                with self.assertRaisesRegex(ValueError, "transcript"):
                    client.listen(b"audio", "en-IN")
                self.assertEqual(list(Path(cache).iterdir()), [])
                self.assertEqual(client.listen(b"audio", "en-IN"), "hello")
                self.assertEqual(client.calls, 2)

    def test_valid_cached_strings(self):
        for text in ("", "  ", "नमस्ते", "வணக்கம்"):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as cache:
                client = Sarvam(cache, send=lambda *args: {"transcript": text})
                self.assertEqual(client.listen(b"audio", "hi-IN"), text)
                self.assertEqual(client.listen(b"audio", "hi-IN"), text)
                self.assertEqual(client.calls, 1)

    def test_malformed_cache_is_preserved_without_resending(self):
        with tempfile.TemporaryDirectory() as cache:
            client = Sarvam(cache, send=lambda *args: {"transcript": "ok"})
            client.listen(b"audio", "en-IN")
            path, = Path(cache).glob("stt-*.json")
            for value in ({}, {"transcript": None}, {"transcript": []}):
                path.write_text(json.dumps(value))
                with self.assertRaisesRegex(ValueError, "transcript"):
                    client.listen(b"audio", "en-IN")
                self.assertEqual(json.loads(path.read_text()), value)
                self.assertEqual(client.calls, 1)
