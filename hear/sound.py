"""Build matched clips. Every version of a sentence has the same length and the same speech samples."""
import io
import wave

import numpy as np

RATE = 16000
LEAD, TAIL = 3.0, 1.75         # seconds of room before and after the sentence
BURST, GAP = 1.0, 0.5          # length of the noise and its distance from the sentence
ROOM_DB, BURST_DB = -65, -18   # RMS relative to full scale
VOICES = {"normal": -26, "faint": -46}
CONDITIONS = {
    "quiet": "No loud noise",
    "before": "Noise ends half a second before the sentence",
    "after": "The same noise, half a second after the sentence",
    "over": "The same noise on top of the first second",
}


def level(x, db):
    return x * (10 ** (db / 20) / (np.sqrt(np.mean(x**2)) + 1e-12))


def trim(x, floor_db=-40):
    """Cut silence at both ends so the gap to the noise is the same for every sentence."""
    n = RATE // 100
    frames = np.sqrt(np.mean(x[: len(x) // n * n].reshape(-1, n) ** 2, axis=1))
    loud = np.flatnonzero(frames > frames.max() * 10 ** (floor_db / 20))
    return x[loud[0] * n : (loud[-1] + 1) * n]


def clip(speech, condition, voice, seed, *, db=None):
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition}")
    speech = level(trim(np.asarray(speech, dtype=float)), VOICES[voice] if db is None else db)
    lead, tail = int(LEAD * RATE), int(TAIL * RATE)
    rng = np.random.default_rng(seed)  # same room and same burst in all four versions
    out = level(rng.normal(size=lead + len(speech) + tail), ROOM_DB)
    burst = level(rng.normal(size=int(BURST * RATE)), BURST_DB)
    ramp = int(0.01 * RATE)
    burst[:ramp] *= np.linspace(0, 1, ramp)
    burst[-ramp:] *= np.linspace(1, 0, ramp)
    out[lead : lead + len(speech)] += speech
    start = {
        "before": lead - int(GAP * RATE) - len(burst),
        "after": lead + len(speech) + int(GAP * RATE),
        "over": lead,
    }.get(condition)
    if start is not None:
        out[start : start + len(burst)] += burst
    return np.clip(out, -1, 1)


def to_wav(x):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).round().astype("<i2").tobytes())
    return buf.getvalue()


def from_wav(data):
    with wave.open(io.BytesIO(data)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("expected 16 kHz mono 16-bit audio")
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768
