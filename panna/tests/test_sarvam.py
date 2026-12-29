"""Panna against the shapes in Sarvam's docs, including the ones where its pages disagree."""

import asyncio

import httpx
import pytest
from conftest import wav

from panna.config import BACKUP_VOICE, Settings
from panna.sarvam import Sarvam, SarvamError, page_markup
from panna.text import clean_parsed


def ignore(product, rupees):
    pass


def ask(settings, job):
    async def body():
        sarvam = Sarvam(settings)
        try:
            return await job(sarvam)
        finally:
            await sarvam.close()

    return asyncio.run(body())


def answering(settings, *responses):
    """A Sarvam whose plain HTTP calls get these answers in turn. Returns it and the requests it made."""
    waiting, made = list(responses), []

    def answer(request):
        made.append(request)
        status, body = waiting.pop(0)
        return httpx.Response(status, json=body) if not isinstance(body, str) else httpx.Response(status, text=body)

    sarvam = Sarvam(settings)
    sarvam._http = httpx.AsyncClient(base_url="https://sarvam.test", transport=httpx.MockTransport(answer))
    return sarvam, made


BLOCKS = [
    {"text": "दूसरा हिस्सा।", "layout_tag": "paragraph", "reading_order": 3},
    {"text": "नीली किताब", "layout_tag": "section-title", "reading_order": 2},
    {"text": "अध्याय १", "layout_tag": "header", "reading_order": 1},
    {"text": "42", "layout_tag": "page-number", "reading_order": 4},
]


def test_a_photo_comes_back_as_blocks_or_as_content():
    assert clean_parsed(page_markup({"blocks": BLOCKS})) == "नीली किताब\nदूसरा हिस्सा।"
    assert clean_parsed(page_markup({"content": "# नीली किताब\n\nदूसरा हिस्सा।\n\n42"})) == "नीली किताब\nदूसरा हिस्सा।"
    assert page_markup({"blocks": []}) == page_markup({}) == ""


def test_text_is_kept_when_every_block_is_called_furniture():
    assert page_markup({"blocks": [{"text": "अकेली पंक्ति", "layout_tag": "header"}]}) == "अकेली पंक्ति"


def test_a_failed_scan_gives_sarvams_reason():
    failed = {"documents": [{"error": {"code": "DOCUMENT_UNREADABLE", "message": "corrupt"}, "pages": []}]}
    sarvam, _ = answering(Settings(api_key="k"), (200, {"status": "failed"}), (200, failed))
    with pytest.raises(SarvamError) as caught:
        asyncio.run(sarvam.scan_text("job"))
    assert caught.value.code == "scan_failed" and "DOCUMENT_UNREADABLE" in str(caught.value)


def test_saaras_gets_only_documented_fields():
    body = {"transcript": "रोज़ पढ़ो", "words": [{"text": "रोज़", "start": 0.1, "end": 0.4}, {"text": "पढ़ो"}]}
    sarvam, made = answering(Settings(api_key="k"), (200, body))
    heard = asyncio.run(sarvam.listen(wav(1), 1.0, "hi-IN", ignore, verbatim=True))
    assert [(h.text, h.start) for h in heard] == [("रोज़", 0.1), ("पढ़ो", None)]
    sent = made[0].read()
    for field in (b"model", b"mode", b"language_code", b"timestamp_granularity", b"file"):
        assert b'name="' + field + b'"' in sent
    assert b"keyterms" not in sent


def test_a_busy_moment_is_waited_out():
    busy = (429, {"error": {"code": "rate_limit_exceeded_error", "message": "slow down"}})
    sarvam, made = answering(Settings(api_key="k"), busy, (200, {"transcript": "हाँ"}))
    assert asyncio.run(sarvam.listen(wav(1), 1.0, "hi-IN", ignore, verbatim=True))[0].text == "हाँ"
    assert len(made) == 2


def test_a_spent_seat_budget_is_about_credits_not_waiting():
    spent = (429, {"error": {"code": "seat_budget_exhausted_error", "message": "budget used"}})
    sarvam, _ = answering(Settings(api_key="k"), spent, spent, spent)
    with pytest.raises(SarvamError) as caught:
        asyncio.run(sarvam.listen(wav(1), 1.0, "hi-IN", ignore, verbatim=True))
    assert caught.value.code == "no_credits"


def test_an_answer_that_is_not_json_is_a_named_failure():
    sarvam, _ = answering(Settings(api_key="k"), (200, "<html>gateway</html>"))
    with pytest.raises(SarvamError):
        asyncio.run(sarvam.listen(wav(1), 1.0, "hi-IN", ignore, verbatim=True))


def test_a_refused_voice_falls_back_to_one_that_speaks_everything(mock, settings):
    mock.next(bulbul=[{"status": 400}])
    audio, voice = ask(settings, lambda s: s.speak("नमस्ते", "hi-IN", 1.0, ignore))
    assert audio and voice == BACKUP_VOICE
    assert (mock.calls("bulbul")[-1]["model"], mock.calls("bulbul")[-1]["speaker"]) == BACKUP_VOICE


def test_only_a_refusal_about_the_voice_is_remembered(mock, settings, monkeypatch):
    async def twice(sarvam):
        return [(await sarvam.speak(text, "hi-IN", 1.0, ignore))[1][1] for text in ("एक", "दो")]

    mock.next(bulbul=[{"status": 400}])  # says nothing about the voice
    assert ask(settings, twice) == ["ishita", "roopa_hi_narration"]
    monkeypatch.setattr("mock_sarvam.server.V4_VOICES", set())  # refuses the speaker by name
    assert ask(settings, twice) == ["ishita", "ishita"]
    assert [c["speaker"] for c in mock.calls("bulbul")][-3:] == ["roopa_hi_narration", "ishita", "ishita"]


def test_thinking_is_off_when_a_schema_is_asked_for(mock, settings):
    ask(settings, lambda s: s.questions("रविवार की सुबह मीरा पुरानी किताबों की दुकान में गई।", "hi-IN", ignore))
    call = mock.calls("sarvam_105b")[0]
    assert call["reasoning_effort"] == "none" and call["max_tokens"] <= 4096


def test_a_busy_service_is_not_blamed_on_the_photo():
    busy = (503, {"error": {"code": "unavailable"}})
    sarvam, _ = answering(Settings(api_key="k"), (200, {"status": "failed"}), busy, busy, busy)
    with pytest.raises(SarvamError) as caught:
        asyncio.run(sarvam.scan_text("job"))
    assert caught.value.code == "sarvam_busy"


def test_a_failed_scan_with_no_results_still_says_to_take_it_again():
    sarvam, _ = answering(Settings(api_key="k"), (200, {"status": "failed"}), (404, {"error": {"code": "not_found"}}))
    with pytest.raises(SarvamError) as caught:
        asyncio.run(sarvam.scan_text("job"))
    assert caught.value.code == "scan_failed"
