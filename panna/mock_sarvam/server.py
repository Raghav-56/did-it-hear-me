"""A stand-in for Sarvam's API, for tests and for trying the screens without a key.

It checks requests against the documented rules and answers in the documented
shapes (docs.sarvam.ai, read on 27 December 2026). Where the docs are silent it takes
the strict reading. It understands nothing: it cannot hear or read. It remembers
the last page text it was shown and pretends to have heard the next stretch of it.
The exception is a clip that it spoke itself: it knows what that says.

Tests can line up exact answers with POST /_mock/next.
"""

import base64
import io
import json
import math
import re
import struct
import uuid
import wave
import zlib
from collections import defaultdict, deque

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

LANGS = {"hi-IN", "bn-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN", "en-IN", "gu-IN"}
V3_VOICES = {"shubh", "ishita", "priya", "ritu", "simran", "roopa"}
V4_VOICES = {
    "roopa_hi_narration", "roopa_bn_conversational", "ritu_mr_narration", "kavitha_te_narration",
    "gokul_ta_narration", "pooja_gu_conversational", "suchitra_kn_narration", "nimisha_ml_companion",
    "harpreet_pa_narration", "debasish_or_narration", "simran_en_narration",
}  # fmt: skip
SPEECH_FIELDS = {
    "file", "model", "mode", "language_code", "with_timestamps", "timestamp_granularity",
    "input_audio_codec", "keyterms",
}  # fmt: skip
DICTATE_FIELDS = {"file", "language_code", "mode", "style", "vocabulary", "context", "output_rules", "model"}
QUESTION_KEYS = {"type", "instructions", "criteria"}
WORDS_PER_SECOND = 2.2

SAMPLE_SCAN = (
    "# नीली किताब\n\nरविवार की सुबह मीरा पुरानी किताबों की दुकान में गई। वहाँ एक कोने में धूल से ढकी एक नीली किताब रखी थी। "
    "उसने किताब उठाई, धूल झाड़ी और पहला पन्ना खोला।\n\n7\n"
)


class Refused(HTTPException):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(status, {"error": {"request_id": "mock", "message": message, "code": code}})


def known_fields(form, allowed: set[str]) -> None:
    """Refuse a field the endpoint does not have, and the word null where a value should be."""
    for name, value in form.multi_items():
        if name not in allowed:
            raise Refused(400, "invalid_request_error", f"unknown field {name}")
        if value in ("", "null"):
            raise Refused(400, "invalid_request_error", f"{name} must not be empty or null")


def decisiveness(odds: list[float]) -> float:
    """Prism's confidence for a score: the distance of the odds from the top level, scaled.

    The docs give no formula. This one reproduces the figure in their example (0.916).
    """
    top = odds.index(max(odds))
    return max(0.0, 1 - 2 * sum(p * abs(k - top) for k, p in enumerate(odds)) / (len(odds) - 1))


def as_blocks(markdown: str) -> list[dict]:
    """Markdown as the blocks Document AI returns, with their kinds."""
    blocks = []
    for part in markdown.strip().split("\n\n"):
        text = part.strip()
        kind = "section-title" if text.startswith("#") else "page-number" if text.isdigit() else "paragraph"
        blocks.append(
            {
                "block_id": f"p1-b{len(blocks) + 1}",
                "text": text.lstrip("# "),
                "layout_tag": kind,
                "reading_order": len(blocks) + 1,
                "coordinates": {"x1": 80, "y1": 74, "x2": 505, "y2": 134},
                "bbox_norm": [0.048, 0.0592, 0.3029, 0.1072],
            }
        )
    return blocks


def tone(seconds: float, pitch: int = 220) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", ""))
        n = int(16000 * seconds)
        clip.writeframes(
            b"".join(struct.pack("<h", int(3000 * math.sin(k / 16000 * pitch * math.tau))) for k in range(n))
        )
    return out.getvalue()


def create_mock() -> FastAPI:
    app = FastAPI()
    app.state.calls = []
    app.state.next = defaultdict(deque)
    app.state.page = SAMPLE_SCAN
    app.state.place = 0
    app.state.jobs = {}
    app.state.spoken = {}  # audio it made -> the words in it

    @app.exception_handler(Refused)
    async def refused(_: Request, error: Refused):
        return JSONResponse(error.detail, status_code=error.status_code)

    def begin(product: str, key: str | None, **details) -> object:
        """Log the call, check the key, and return a lined-up answer if there is one."""
        app.state.calls.append({"product": product, **details})
        if not key or key in ("missing", "wrong"):
            raise Refused(
                401 if product == "document_ai" else 403, "invalid_api_key_error", "Invalid or missing API key"
            )
        if app.state.next[product]:
            answer = app.state.next[product].popleft()
            if isinstance(answer, dict) and "status" in answer:
                raise Refused(answer["status"], "mock_error", "lined up by a test")
            return answer
        return None

    def new_page(text: str) -> None:
        if text.strip() and text != app.state.page:
            app.state.page, app.state.place = text, 0

    @app.post("/_mock/next")
    async def line_up(body: dict):
        for product, answers in body.items():
            app.state.next[product].extend(answers)
        return {}

    @app.get("/_mock/calls")
    async def calls():
        return app.state.calls

    # --- Saaras ----------------------------------------------------------------

    @app.post("/speech-to-text")
    async def stt(
        request: Request,
        file: UploadFile = File(),
        model: str = Form("saaras:v4"),
        mode: str = Form("transcribe"),
        language_code: str = Form("unknown"),
        timestamp_granularity: str | None = Form(None),
        api_subscription_key: str | None = Header(None),
    ):
        data = await file.read()
        with wave.open(io.BytesIO(data)) as clip:
            seconds = clip.getnframes() / clip.getframerate()
        lined_up = begin(
            "saaras", api_subscription_key, mode=mode, language=language_code, seconds=seconds, model=model
        )
        known_fields(await request.form(), SPEECH_FIELDS)
        if seconds > 30:
            raise Refused(400, "invalid_request_error", "Audio is longer than 30 seconds")
        if mode not in {"transcribe", "translate", "verbatim", "translit", "codemix"}:
            raise Refused(400, "invalid_request_error", "mode")
        if language_code not in LANGS | {"unknown"}:
            raise Refused(400, "invalid_request_error", "language_code")
        if timestamp_granularity == "word" and (model != "saaras:v4" or mode == "translate"):
            raise Refused(400, "invalid_request_error", "word timestamps need saaras:v4")

        if lined_up is not None:
            words = lined_up.split()
        elif data in app.state.spoken:
            words = app.state.spoken[data].split()
        elif mode == "verbatim":
            printed = re.sub(r"[#*]", "", app.state.page).split()
            count = max(1, round(seconds * WORDS_PER_SECOND))
            start = app.state.place if app.state.place < len(printed) else 0
            words = printed[start : start + count]
            app.state.place = start + count
            words = [w[::-1] if (start + k) % 17 == 11 and len(w) > 3 else w for k, w in enumerate(words)]
        else:
            words = ["मीरा", "को", "नीली", "किताब", "मिली"]
        each = seconds / max(1, len(words))
        body = {
            "request_id": str(uuid.uuid4()),
            "transcript": " ".join(words),
            "language_code": None if not words else ("hi-IN" if language_code == "unknown" else language_code),
            "language_probability": 0.98,
        }
        if timestamp_granularity == "word":  # now and then a word could not be timed
            body["words"] = [
                {"text": w, "start": None, "end": None}
                if k % 23 == 22
                else {"text": w, "start": round(k * each, 3), "end": round((k + 0.85) * each, 3)}
                for k, w in enumerate(words)
            ]
        return body

    # --- Bulbul ------------------------------------------------------------------

    @app.post("/text-to-speech")
    async def tts(body: dict, api_subscription_key: str | None = Header(None)):
        begin("bulbul", api_subscription_key, **body)
        if body.get("language_code") not in LANGS or not 1 <= len(body.get("text", "")) <= 2500:
            raise Refused(400, "invalid_request_error", "language_code or text")
        voice, model = body.get("speaker"), body.get("model", "bulbul:v3")
        if voice and voice not in {"bulbul:v3": V3_VOICES, "bulbul:v4-flash": V4_VOICES}.get(model, {voice}):
            raise Refused(400, "invalid_request_error", f"speaker {voice} is not available on {model}")
        if not 0.5 <= body.get("pace", 1.0) <= 2.0:
            raise Refused(400, "invalid_request_error", "pace")
        if body.get("speech_sample_rate", 22050) not in {8000, 16000, 22050, 24000, 32000, 44100, 48000}:
            raise Refused(400, "invalid_request_error", "speech_sample_rate")
        if body.get("output_audio_codec", "wav") not in {
            "mp3", "linear16", "mulaw", "alaw", "opus", "flac", "aac", "wav",
        }:  # fmt: skip
            raise Refused(400, "invalid_request_error", "output_audio_codec")
        wanted = body.get("output_audio_codec", "wav") == "wav"  # only the checks ask for WAV, to listen to it
        sound = tone(
            len(body["text"].split()) / WORDS_PER_SECOND,
            150 + zlib.crc32(body["text"].encode()) % 200,
        )
        if wanted:
            app.state.spoken[sound] = body["text"]
        return {"request_id": "mock", "audios": [base64.b64encode(sound).decode()]}

    # --- Mayura --------------------------------------------------------------------

    @app.post("/translate")
    async def translate(body: dict, api_subscription_key: str | None = Header(None)):
        begin("mayura", api_subscription_key, **body)
        if len(body["input"]) > 1000 or body["target_language_code"] not in LANGS:
            raise Refused(400, "invalid_request_error", "input or target_language_code")
        return {
            "request_id": "mock",
            "translated_text": f"[demo translation into {body['target_language_code']}]",
            "source_language_code": body["source_language_code"],
        }

    # --- Sarvam 105B -----------------------------------------------------------------

    @app.post("/v2/chat/completions")
    async def chat(body: dict, api_subscription_key: str | None = Header(None)):
        lined_up = begin("sarvam_105b", api_subscription_key, **body)
        user = body["messages"][-1]["content"]
        if body.get("reasoning_effort") not in {None, "none", "low", "medium", "high", "max"}:
            raise Refused(400, "invalid_request_error", "reasoning_effort")
        if body.get("max_tokens", 0) > 4096:
            raise Refused(400, "invalid_request_error", "max_tokens is above the Starter limit")
        if body.get("reasoning_effort") != "none" and "response_format" in body:
            content = None  # thinking can use up the whole budget
        elif lined_up is not None:
            content = lined_up if isinstance(lined_up, str) else json.dumps(lined_up, ensure_ascii=False)
        elif body["response_format"]["json_schema"]["name"] == "word_meaning":
            content = json.dumps({"meaning": "[demo meaning]"})
        else:
            page = re.search(r"<page>\n(.*)\n</page>", user, re.S).group(1)
            new_page(page)
            sentences = [s.strip() for s in re.split(r"(?<=[।.?!])\s+", page.replace("\n", " ")) if len(s.split()) > 3]
            content = json.dumps(
                {
                    "title": " ".join(page.split()[:3]),
                    "questions": [
                        {
                            "question": f"[demo question {k}] {' '.join(s.split()[:4])}…?",
                            "answer": s,
                            "quote": " ".join(s.split()[:8]),
                        }
                        for k, s in enumerate(sentences[:3], 1)
                    ],
                },
                ensure_ascii=False,
            )
        return {
            "id": "mock", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": content, "refusal": None, "reasoning_content": None, "tool_calls": None,
            }, "logprobs": None}],
            "usage": {"prompt_tokens": 400, "completion_tokens": 200, "total_tokens": 600},
        }  # fmt: skip

    # --- Sarvam Prism ------------------------------------------------------------------

    @app.post("/v2/systemone")
    async def decide(body: dict, api_subscription_key: str | None = Header(None)):
        lined_up = begin("prism", api_subscription_key, **body) or {}
        answers = {}
        for name, question in body["questions"].items():
            if set(question) - QUESTION_KEYS:
                raise Refused(422, "unprocessable_entity_error", f"questions.{name}: unknown key")
            if question["type"] == "noul":
                answers[name] = {"type": "noul", "noul": lined_up.get(name, 0.03)}
            elif question["type"] == "score":
                levels = question["criteria"]
                if not 2 <= len(levels) <= 10:
                    raise Refused(422, "unprocessable_entity_error", "criteria")
                blank = "याद नहीं" in str(body["state"])  # the one answer it can tell apart
                odds = lined_up.get(name, [0.9, 0.07, 0.02, 0.01] if blank else [0.02, 0.08, 0.25, 0.65])
                mean = sum(k * p for k, p in enumerate(odds))
                answers[name] = {
                    "type": "score",
                    "score": mean,
                    "confidence": round(lined_up.get("confidence", decisiveness(odds)), 4),
                    "legend": {str(k): text for k, text in enumerate(levels)},
                    "probabilities": {str(k): p for k, p in enumerate(odds)},
                }
            else:
                raise Refused(422, "unprocessable_entity_error", "type")
        return {"model": body["model"], "answers": answers, "usage": {"input_tokens": 500, "output_tokens": 0}}

    # --- Dictate -------------------------------------------------------------------------

    @app.post("/v2/dictate")
    async def dictate(
        request: Request,
        file: UploadFile = File(),
        language_code: str = Form("unknown"),
        model: str = Form("dictate-v1-2026-11-05"),
        api_subscription_key: str | None = Header(None),
    ):
        lined_up = begin("dictate", api_subscription_key, language=language_code, model=model)
        known_fields(await request.form(), DICTATE_FIELDS)
        if language_code == "od-IN":
            raise Refused(400, "invalid_request_error", "Dictate takes or-IN")
        text = "[demo note] दादी वाला हिस्सा अच्छा लगा।" if lined_up is None else lined_up
        return {
            "request_id": "mock", "model": model, "transcript": f"उम्म {text}", "text": text,
            "language_code": language_code, "corrections": [], "degraded": None,
            "usage": {"audio_duration_s": 1.0, "words": 5, "llm_input_tokens": 100, "llm_output_tokens": 10},
        }  # fmt: skip

    # --- Document AI -----------------------------------------------------------------------

    usage = {"pages_total": 1, "pages_processed": 1, "pages_succeeded": 1, "pages_failed": 0}

    @app.post("/doc-ai/v1/job/parse", status_code=201)
    async def parse(request: Request, api_subscription_key: str | None = Header(None)):
        form = await request.form()
        lined_up = begin(
            "document_ai", api_subscription_key, language=form.get("language"), output_format=form.get("output_format")
        )
        if form.get("output_format") not in {"html", "md", "json"}:
            raise Refused(400, "invalid_request_error", "output_format")
        if form.get("language") not in LANGS:  # the real one says nothing and assumes an Indic page
            raise Refused(400, "invalid_request_error", "language")
        job = str(uuid.uuid4())
        app.state.jobs[job] = {"polls": 0, "content": lined_up or SAMPLE_SCAN}
        return {
            "job_id": job,
            "run_id": "mock",
            "status": "pending",
            "created_at": "2026-12-25T00:00:00Z",
            "usage": usage,
        }

    @app.get("/doc-ai/v1/job/{job}/status")
    @app.get("/doc-ai/v1/job/{job}")
    async def job_status(job: str):
        app.state.jobs[job]["polls"] += 1
        status = "completed" if app.state.jobs[job]["polls"] >= 2 else "running"
        now = "2026-12-25T00:00:00Z"
        return {
            "job_id": job, "status": status, "pipeline": "digitise", "usage": usage,
            "created_at": now, "updated_at": now,
        }  # fmt: skip

    @app.get("/doc-ai/v1/job/{job}/results")
    async def results(job: str):
        if app.state.jobs[job]["polls"] < 2:
            raise Refused(409, "RESULTS_NOT_READY", "The job has not finished")
        content = app.state.jobs[job]["content"]
        page = {
            "page_num": 1, "status": "completed", "image_width": 1240, "image_height": 1754,
            "blocks": as_blocks(content),
        }  # fmt: skip
        document = {
            "filename": "page.jpg", "page_count": 1, "language": "hi-IN", "status": "completed",
            "partial": False, "warnings": [], "pages": [page],
        }  # fmt: skip
        return {"type": "digitise", "job_id": job, "status": "completed", "usage": usage, "documents": [document]}

    return app


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(create_mock(), host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("MOCK_PORT", "8901")))
