"""Small Sarvam client: Bulbul for speech, Saaras for listening. Every answer is cached on disk."""
import base64
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

URL = "https://api.sarvam.ai"
RUPEES = {"bulbul:v3": 3.0, "bulbul:v4-flash": 2.0}  # per 1,000 characters, pay as you go, Dec 2026
STT_RUPEES = 0.49                                     # per minute


def _transcript(response):
    if not isinstance(response, dict) or not isinstance(response.get("transcript"), str):
        raise ValueError("Expected a string transcript in the speech-to-text result")
    return response["transcript"]


class Sarvam:
    def __init__(self, cache=".cache", key=None, send=None):
        self.key = key or os.environ.get("SARVAM_API_KEY")
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.send = send or self._send
        self.calls = 0

    def _send(self, path, body, kind):
        if not self.key:
            raise SystemExit("Set SARVAM_API_KEY first. See the README.")
        req = urllib.request.Request(URL + path, body, {"api-subscription-key": self.key, "Content-Type": kind})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:300]
                if e.code not in (429, 500, 502, 503) or "seat_budget" in detail or attempt == 4:
                    raise RuntimeError(f"Sarvam said {e.code}: {detail}") from None
                time.sleep(2**attempt)

    def _cached(self, name, make):
        path = self.cache / name
        if not path.exists():
            self.calls += 1
            data = make()
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
        return path.read_bytes()

    def speak(self, text, language, speaker, model):
        body = json.dumps({"text": text, "language_code": language, "speaker": speaker, "model": model,
                           "speech_sample_rate": 16000, "output_audio_codec": "wav"}, sort_keys=True).encode()
        name = "tts-" + hashlib.sha256(body).hexdigest() + ".wav"
        return self._cached(name, lambda: base64.b64decode(self.send("/text-to-speech", body, "application/json")["audios"][0]))

    def listen(self, wav, language, model="saaras:v4"):
        fields = {"model": model, "mode": "transcribe", "language_code": language}
        name = "stt-" + hashlib.sha256(json.dumps(fields, sort_keys=True).encode() + wav).hexdigest() + ".json"

        def make():
            edge = uuid.uuid4().hex
            parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
            parts += [f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="clip.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(), wav, f"\r\n--{edge}--\r\n".encode()]
            answer = self.send("/speech-to-text", b"".join(parts), f"multipart/form-data; boundary={edge}")
            return json.dumps({"transcript": _transcript(answer)}, ensure_ascii=False).encode()

        return _transcript(json.loads(self._cached(name, make)))
