import hashlib
import sqlite3
import time
from datetime import UTC, date, datetime, timedelta

import pytest
from conftest import wav
from fastapi.testclient import TestClient

from panna import schedule
from panna.app import EXAMPLE_SLIPS, create_app
from panna.config import LANGUAGES, Settings
from panna.db import Store
from panna.samples import SAMPLES
from panna.sarvam import place_of, quote_is_on_page
from panna.slips import with_slips
from panna.text import split_page

TEXT = SAMPLES["hi-IN"]["text"]
SENTENCES = split_page(TEXT).sentences


def add(client, text=TEXT, language="hi-IN", **extra):
    response = client.post("/api/pages", json={"text": text, "language": language, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def clip(client, url, seconds=2.0, **data):
    return client.post(url, files={"clip": ("c.wav", wav(seconds), "audio/wav")}, data=data)


def read_aloud(client, mock, page, *stretches):
    read = client.post(f"/api/pages/{page}/reads").json()["id"]
    replies = []
    for k, stretch in enumerate(stretches):
        mock.next(saaras=[stretch])
        response = clip(client, f"/api/reads/{read}/clips", 3.0, offset=k * 3.0)
        assert response.status_code == 200, response.text
        replies.append(response.json())
    return read, replies


def test_scan_reads_a_photo_and_cleans_it(client, mock):
    photo = {"image": ("p.png", b"\x89PNG\r\n\x1a\n" + b"0" * 50, "image/png")}
    job = client.post("/api/scans", files=photo, data={"language": "hi-IN"}).json()["id"]
    for _ in range(5):
        result = client.get(f"/api/scans/{job}").json()
        if result["done"]:
            break
        time.sleep(0.01)
    assert result["text"].startswith("नीली किताब\nरविवार की सुबह")
    assert "7" not in result["text"] and "#" not in result["text"]
    assert mock.calls("document_ai")[0]["output_format"] == "md"


def test_scan_belongs_to_whoever_sent_it(client, settings):
    photo = {"image": ("p.jpg", b"\xff\xd8\xff" + b"0" * 50, "image/jpeg")}
    job = client.post("/api/scans", files=photo, data={"language": "hi-IN"}).json()["id"]
    client.cookies.clear()
    assert client.get(f"/api/scans/{job}").status_code == 404


def test_scan_refuses_other_files(client):
    pdf = {"image": ("p.pdf", b"%PDF-1.7", "application/pdf")}
    assert client.post("/api/scans", files=pdf, data={"language": "hi-IN"}).json()["detail"] == "bad_image"


def test_reading_a_whole_page(client, mock):
    page = add(client, book="नीली किताब")
    read, replies = read_aloud(client, mock, page["id"], *SENTENCES)
    assert replies[-1]["cursor"] == len(page["words"])
    report = client.post(f"/api/reads/{read}/finish").json()
    assert report["accuracy"] == 1.0
    assert report["look_again"] == []
    assert report["wpm"] > 0
    call = mock.calls("saaras")[0]
    assert (call["mode"], call["language"], call["model"]) == ("verbatim", "hi-IN", "saaras:v4")
    start = client.get("/api/start").json()
    assert start["pages_read"] == 1 and start["streak"] == 1
    assert client.get("/api/pages").json()[0]["report"]["accuracy"] == 1.0


def test_times_are_measured_from_the_start_of_reading(client, mock):
    page = add(client)
    _, replies = read_aloud(client, mock, page["id"], SENTENCES[0], SENTENCES[1])
    first = min(mark["start"] for mark in replies[1]["marks"].values())
    assert first == pytest.approx(3.0)


def test_misread_word_then_practice_then_settled(client, mock):
    page = add(client)
    slip = SENTENCES[0].replace("सुबह", "शाम")
    read, _ = read_aloud(client, mock, page["id"], slip)
    report = client.post(f"/api/reads/{read}/finish").json()
    assert report["look_again"] == [2]
    assert report["marks"][2]["heard"] == "शाम"

    base = f"/api/pages/{page['id']}/words/2"
    assert client.get(f"{base}/speech").headers["content-type"] == "audio/mpeg"
    assert mock.calls("bulbul")[-1]["pace"] == 0.75
    assert client.get(f"{base}/meaning", params={"to": "en-IN"}).json()["meaning"]
    mock.next(saaras=["शाम", "उम सुबह"])
    assert clip(client, f"{base}/try", 1.0).json() == {"right": False, "heard": "शाम"}
    assert clip(client, f"{base}/try", 1.0).json() == {"right": True, "heard": "सुबह"}
    assert client.post(f"{base}/settled").json()["look_again"] == []
    assert client.get(f"/api/pages/{page['id']}").json()["report"]["accuracy"] == 1.0


def test_nothing_heard_is_not_a_page_read(client, mock):
    page = add(client)
    read, replies = read_aloud(client, mock, page["id"], "")
    assert replies[0] == {"heard": "", "cursor": 0, "marks": {}}
    assert client.post(f"/api/reads/{read}/finish").json()["detail"] == "heard_nothing"
    assert client.get("/api/start").json()["pages_read"] == 0


def test_questions_recall_and_schedule(client, mock):
    page = add(client)
    read, _ = read_aloud(client, mock, page["id"], SENTENCES[0].replace("दुकान", "मकान"))
    client.post(f"/api/reads/{read}/finish")
    cards = client.post(f"/api/pages/{page['id']}/cards").json()
    assert len(cards) == 3
    assert client.post(f"/api/pages/{page['id']}/cards").json() == cards
    assert len(mock.calls("sarvam_105b")) == 1

    mock.next(saaras=["मीरा दुकान गई"], prism=[{"recall": [0, 0, 0.1, 0.9]}])
    good = clip(client, f"/api/cards/{cards[0]['id']}/answer").json()
    assert (good["level"], good["days"], good["sure"]) == (3, 1, True)
    assert mock.calls("saaras")[-1]["language"] == "unknown"
    state = mock.calls("prism")[-1]["state"]
    assert state["spoken_answer"] == "मीरा दुकान गई" and state["page"]

    mock.next(saaras=["पता नहीं"], prism=[{"recall": [0.95, 0.05, 0, 0]}])
    assert clip(client, f"/api/cards/{cards[1]['id']}/answer").json()["level"] == 0
    review = client.get("/api/review").json()
    assert [card["id"] for card in review] == [cards[2]["id"]]


def test_an_answer_that_contradicts_the_page_is_not_good_recall(client, mock):
    page = add(client)
    card = client.post(f"/api/pages/{page['id']}/cards").json()[0]
    mock.next(prism=[{"recall": [0, 0, 0.2, 0.8], "contradicts": 0.95}])
    assert clip(client, f"/api/cards/{card['id']}/answer").json()["level"] == 1


def test_when_prism_is_unsure_the_reader_decides(client, mock):
    page = add(client)
    card = client.post(f"/api/pages/{page['id']}/cards").json()[0]
    mock.next(prism=[{"recall": [0.25, 0.25, 0.25, 0.25], "confidence": 0.1}])
    reply = clip(client, f"/api/cards/{card['id']}/answer").json()
    assert reply["sure"] is False and "due" not in reply
    assert client.post(f"/api/cards/{card['id']}/self", json={"remembered": True}).json()["days"] == 1


def test_doubt_between_the_two_top_levels_still_counts_as_remembered(client, mock):
    page = add(client)
    card = client.post(f"/api/pages/{page['id']}/cards").json()[0]
    mock.next(prism=[{"recall": [0.05, 0.05, 0.45, 0.45], "confidence": 0.3}])
    reply = clip(client, f"/api/cards/{card['id']}/answer").json()
    assert reply["sure"] is True and reply["level"] >= 2


def test_doubt_about_whether_it_was_remembered_is_put_to_the_reader(client, mock):
    page = add(client)
    card = client.post(f"/api/pages/{page['id']}/cards").json()[0]
    mock.next(prism=[{"recall": [0.1, 0.3, 0.3, 0.3], "confidence": 0.2}])
    assert clip(client, f"/api/cards/{card['id']}/answer").json()["sure"] is False


def test_when_prism_is_down_the_answer_is_kept_and_the_reader_decides(client, mock):
    page = add(client)
    card = client.post(f"/api/pages/{page['id']}/cards").json()[0]
    mock.next(saaras=["दुकान में मिली"], prism=[{"status": 500}] * 3)
    reply = clip(client, f"/api/cards/{card['id']}/answer").json()
    assert reply["sure"] is False and reply["heard"] == "दुकान में मिली" and reply["answer"]


def test_hard_words_come_back_tomorrow(client, mock):
    page = add(client)
    read, _ = read_aloud(client, mock, page["id"], SENTENCES[0].replace("दुकान", "मकान"))
    client.post(f"/api/reads/{read}/finish")
    client.post(f"/api/pages/{page['id']}/cards")
    assert all(card["kind"] == "question" for card in client.get("/api/review").json())
    store = client.app.state.store
    word = store.one("SELECT * FROM cards WHERE kind = 'word'")
    assert word["prompt"] == "दुकान"
    assert date.fromisoformat(word["due"]) == datetime.now(UTC).date() + timedelta(days=1)
    mock.next(saaras=["दुकान"])
    assert clip(client, f"/api/cards/{word['id']}/answer", 1.0).json()["right"] is True


def test_questions_that_are_not_on_the_page_are_dropped(client, mock):
    page = add(client)
    real = {"question": "मीरा कहाँ गई?", "answer": "दुकान में", "quote": "मीरा पुरानी किताबों की दुकान में गई"}
    invented = {"question": "राजा कौन था?", "answer": "अकबर", "quote": "राजा अकबर दिल्ली में रहते थे"}
    mock.next(sarvam_105b=[{"title": "नीली किताब", "questions": [invented, real]}])
    cards = client.post(f"/api/pages/{page['id']}/cards").json()
    assert [card["prompt"] for card in cards] == ["मीरा कहाँ गई?"]
    assert client.get(f"/api/pages/{page['id']}").json()["label"] == "नीली किताब"


def test_broken_json_is_asked_for_again(client, mock):
    page = add(client)
    mock.next(sarvam_105b=["sorry, here you go: {oops"])
    assert len(client.post(f"/api/pages/{page['id']}/cards").json()) == 3
    assert len(mock.calls("sarvam_105b")) == 2


def test_speech_is_paid_for_once(client, mock):
    page = add(client)
    for _ in range(3):
        assert client.get(f"/api/pages/{page['id']}/sentences/0/speech").status_code == 200
    assert len(mock.calls("bulbul")) == 1


@pytest.mark.parametrize("code", LANGUAGES)
def test_every_language_end_to_end(client, mock, code):
    text = SAMPLES[code]["text"]
    page = add(client, text, code)
    read, _ = read_aloud(client, mock, page["id"], *page["sentences"])
    report = client.post(f"/api/reads/{read}/finish").json()
    assert report["accuracy"] == 1.0 and report["reached"] == len(page["words"])
    assert client.get(f"/api/pages/{page['id']}/sentences/0/speech").status_code == 200
    target = "hi-IN" if code == "en-IN" else "en-IN"
    assert client.get(f"/api/pages/{page['id']}/sentences/0/translation", params={"to": target}).json()["text"]
    assert len(client.post(f"/api/pages/{page['id']}/cards").json()) == 3
    assert clip(client, f"/api/pages/{page['id']}/note").json()["note"]


def test_notes_add_up_and_can_be_edited(client, mock):
    page = add(client)["id"]
    mock.next(dictate=["पहला विचार", "दूसरा विचार"])
    clip(client, f"/api/pages/{page}/note")
    assert clip(client, f"/api/pages/{page}/note").json()["note"] == "पहला विचार\nदूसरा विचार"
    assert client.patch(f"/api/pages/{page}", json={"note": "ठीक"}).json()["note"] == "ठीक"


@pytest.mark.parametrize(
    "status,code", [(403, "bad_key"), (402, "no_credits"), (400, "sarvam_refused"), (429, "sarvam_busy")]
)
def test_sarvam_failures_have_names(client, mock, status, code):
    page = add(client)["id"]
    mock.next(mayura=[{"status": status}] * 6)
    response = client.get(f"/api/pages/{page}/sentences/0/translation", params={"to": "en-IN"})
    assert (response.status_code, response.json()["detail"]) == (502, code)


def test_a_failed_clip_leaves_the_reading_alone(client, mock):
    page = add(client)["id"]
    read, _ = read_aloud(client, mock, page, SENTENCES[0])
    mock.next(saaras=[{"status": 400}])
    assert clip(client, f"/api/reads/{read}/clips").status_code == 502
    mock.next(saaras=[SENTENCES[1]])
    assert clip(client, f"/api/reads/{read}/clips").json()["cursor"] > 9


def test_no_key_says_so(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        assert client.get("/api/start").json()["ready"] is False
        page = add(client)["id"]
        assert client.get(f"/api/pages/{page}/sentences/0/speech").json()["detail"] == "no_key"


def test_spending_stops_at_the_limits(mock, tmp_path):
    settings = Settings(api_key="k", base_url=mock.url, data_dir=tmp_path, visitor_limit=0.4, daily_limit=0.9)
    photo = {"image": ("p.jpg", b"\xff\xd8\xff" + b"0" * 50, "image/jpeg")}

    def scan(client):
        return client.post("/api/scans", files=photo, data={"language": "hi-IN"})

    with TestClient(create_app(settings), base_url="https://testserver") as client:
        assert scan(client).status_code == 200
        assert scan(client).json()["detail"] == "visitor_limit"
        client.cookies.clear()
        assert scan(client).status_code == 200
        client.cookies.clear()
        assert scan(client).json()["detail"] == "day_limit"


def test_readers_cannot_see_each_other(client, mock):
    page = add(client)["id"]
    card = client.post(f"/api/pages/{page}/cards").json()[0]["id"]
    read = client.post(f"/api/pages/{page}/reads").json()["id"]
    client.cookies.clear()
    assert client.get("/api/pages").json() == []
    assert client.get(f"/api/pages/{page}").status_code == 404
    assert client.get(f"/api/cards/{card}/answer").status_code == 404
    assert client.post(f"/api/reads/{read}/finish").status_code == 404
    assert client.delete(f"/api/pages/{page}").status_code == 404


def test_forgetting_removes_everything(client, mock):
    page = add(client)["id"]
    client.post(f"/api/pages/{page}/cards")
    client.delete("/api/me")
    store = client.app.state.store
    assert [store.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in ("pages", "cards", "reads")] == [0, 0, 0]


def test_bad_clips_are_refused(client):
    page = add(client)["id"]
    read = client.post(f"/api/pages/{page}/reads").json()["id"]
    url = f"/api/reads/{read}/clips"
    assert client.post(url, files={"clip": ("c.wav", b"junk", "audio/wav")}).json()["detail"] == "bad_audio"
    assert clip(client, url, 30.0).json()["detail"] == "bad_audio"
    slow = {"clip": ("c.wav", wav(1.0, rate=8000), "audio/wav")}
    assert client.post(url, files=slow).json()["detail"] == "bad_audio"


def test_schedule():
    today, step, days = date(2026, 12, 30), -1, []
    for _ in range(7):
        step, due = schedule.after(step, 3, today)
        days.append((due - today).days)
    assert days == [1, 3, 7, 16, 35, 35, 35]
    assert schedule.after(3, 1, today) == (3, today + timedelta(days=16))
    assert schedule.after(3, 0, today) == (0, today + timedelta(days=1))


def test_quote_check_forgives_small_differences():
    assert quote_is_on_page("मीरा पुरानी किताबो की दुकान", TEXT)
    assert not quote_is_on_page("मीरा दिल्ली के राजा से मिली", TEXT)
    assert not quote_is_on_page("", TEXT)


def test_a_good_answer_says_which_words_stay_in_ink(client, mock):
    page = add(client)
    words = [w["core"] for w in page["words"]]
    assert [words[i] for i in place_of("मीरा पुरानी किताबो की दुकान", TEXT)] == ["मीरा", "पुरानी", "किताबों", "की", "दुकान"]
    card = client.post(f"/api/pages/{page['id']}/cards").json()[0]
    mock.next(prism=[{"recall": [0, 0, 0.1, 0.9]}])
    good = clip(client, f"/api/cards/{card['id']}/answer").json()
    assert good["kept"] and max(good["kept"]) < len(words)
    mock.next(prism=[{"recall": [0.95, 0.05, 0, 0]}])
    assert "kept" not in clip(client, f"/api/cards/{card['id']}/answer").json()
    assert client.post(f"/api/cards/{card['id']}/self", json={"remembered": True}).json()["kept"] == good["kept"]


def test_page_headers(client):
    response = client.get("/api/health")
    assert "script-src 'self'" in response.headers["content-security-policy"]
    cookie = client.get("/api/start").headers["set-cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie


def test_ids_are_never_used_twice(client):
    first = add(client)["id"]
    client.delete(f"/api/pages/{first}")
    assert add(client)["id"] != first


def test_going_over_questions_again_the_same_day_does_not_stretch_the_wait(client, mock):
    page = add(client)
    card = client.post(f"/api/pages/{page['id']}/cards").json()[0]["id"]
    assert [clip(client, f"/api/cards/{card}/answer").json()["days"] for _ in range(4)] == [1, 1, 1, 1]
    mock.next(prism=[{"recall": [1, 0, 0, 0]}])
    assert clip(client, f"/api/cards/{card}/answer").json()["days"] == 1


def test_numbers_do_not_become_word_cards(client, mock):
    page = add(client, "यह बात 1947 की है जब देश आज़ाद हुआ और लोग सड़कों पर आए। सब बहुत खुश थे।")
    read, _ = read_aloud(client, mock, page["id"], "यह बात की है जब देश आज़ाद हुआ और लोग आए सब बहुत खुश थे")
    client.post(f"/api/reads/{read}/finish")
    client.post(f"/api/pages/{page['id']}/cards")
    words = client.app.state.store.all("SELECT prompt FROM cards WHERE kind = 'word'")
    assert [w["prompt"] for w in words] == ["सड़कों"]


def test_deleting_takes_the_speech_too_unless_another_page_uses_it(client, mock):
    store = client.app.state.store
    first, second = add(client)["id"], add(client)["id"]
    for page in (first, second):
        client.get(f"/api/pages/{page}/sentences/0/speech")
    client.get(f"/api/pages/{first}/sentences/1/speech")
    files = lambda: len(list(store.speech.glob("*.mp3")))  # noqa: E731
    assert files() == 2
    client.delete(f"/api/pages/{first}")
    assert files() == 1
    client.delete("/api/me")
    assert files() == 0
    assert {row["reader"] for row in store.all("SELECT reader FROM spend")} == {"forgotten"}


def test_dropping_the_cookie_does_not_reset_the_limit_for_long(mock, tmp_path):
    settings = Settings(api_key="k", base_url=mock.url, data_dir=tmp_path, visitor_limit=0.4, daily_limit=100)
    photo = {"image": ("p.jpg", b"\xff\xd8\xff" + b"0" * 50, "image/jpeg")}
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        replies = []
        for _ in range(5):
            client.cookies.clear()
            replies.append(client.post("/api/scans", files=photo, data={"language": "hi-IN"}).status_code)
    assert replies == [200, 200, 200, 429, 429]


def test_speech_in_the_backup_voice_is_not_filed_under_the_refused_one(client, mock):
    page = add(client)["id"]
    mock.next(bulbul=[{"status": 400}])
    assert client.get(f"/api/pages/{page}/sentences/0/speech").status_code == 200
    assert client.get(f"/api/pages/{page}/sentences/0/speech").status_code == 200
    assert [c["speaker"] for c in mock.calls("bulbul")] == ["roopa_hi_narration", "ishita"]
    client.get(f"/api/pages/{page}/sentences/1/speech")
    assert mock.calls("bulbul")[-1]["speaker"] == "roopa_hi_narration"


def test_deleting_a_page_while_it_is_being_spoken(client, mock, monkeypatch):
    page = add(client)["id"]
    speak = client.app.state.sarvam.speak

    async def slowly(*args):
        spoken = await speak(*args)
        client.app.state.store.run("DELETE FROM pages WHERE id = ?", page)
        return spoken

    monkeypatch.setattr(client.app.state.sarvam, "speak", slowly)
    response = client.get(f"/api/pages/{page}/sentences/0/speech")
    assert (response.status_code, response.json()["detail"]) == (404, "no_page")


def test_an_example_has_slips_and_counts_for_nothing(client, mock):
    page = add(client)
    for k in range(len(SENTENCES)):
        assert client.get(f"/api/pages/{page['id']}/example/{k}/speech").headers["content-type"] == "audio/mpeg"
    assert client.get(f"/api/pages/{page['id']}/example/{len(SENTENCES)}/speech").status_code == 404
    spoken = [call["text"] for call in mock.calls("bulbul")]
    assert len(spoken) == len(SENTENCES) and spoken != SENTENCES
    read, _ = read_aloud(client, mock, page["id"], *spoken)
    report = client.post(f"/api/reads/{read}/finish?example=true").json()
    assert 2 <= len(report["look_again"]) <= 5
    start = client.get("/api/start").json()
    assert start["pages_read"] == 0 and start["streak"] == 0
    assert client.get("/api/pages").json()[0]["report"] is None


def test_every_language_has_an_example():
    for code, sample in SAMPLES.items():
        page = split_page(sample["text"])
        reading = with_slips(page, EXAMPLE_SLIPS)
        assert len(reading.sentences) == len(page.sentences), code
        assert 2 <= len(reading.swapped) + len(reading.dropped) <= 6, code


def test_scripts_are_served_as_scripts_whatever_the_computer_thinks(client):
    for path, kind in (("/app.js", "text/javascript"), ("/styles.css", "text/css"), ("/worklet.js", "text/javascript")):
        assert client.get(path).headers["content-type"].startswith(kind)


def test_an_example_keeps_every_sentence_of_a_talkative_page():
    page = split_page(" ".join(f"Wonderful! I walked to the {w} market yesterday." for w in ("old", "new", "big") * 9))
    for every in range(2, 20):
        assert len(with_slips(page, every).sentences) == len(page.sentences)


def test_questions_before_reading_leave_room_for_hard_words(client, mock):
    page = add(client)["id"]
    assert client.post(f"/api/pages/{page}/cards").json()
    read, _ = read_aloud(client, mock, page, SENTENCES[0].replace("सुबह", "किताब"))
    client.post(f"/api/reads/{read}/finish")
    before = len(client.post(f"/api/pages/{page}/cards").json())
    with sqlite3.connect(next(client.app.state.store.speech.parent.glob("*.db"))) as db:
        words = [w for (w,) in db.execute("SELECT prompt FROM cards WHERE kind = 'word'")]
    assert words == ["सुबह"] and before == 3


def test_settling_a_word_after_an_example_settles_it_in_the_readers_own_reading(client, mock):
    page = add(client)["id"]
    read, _ = read_aloud(client, mock, page, SENTENCES[0].replace("सुबह", "किताब"))
    missed = client.post(f"/api/reads/{read}/finish").json()["look_again"]
    example, _ = read_aloud(client, mock, page, SENTENCES[0])
    client.post(f"/api/reads/{example}/finish?example=true")
    assert missed and client.post(f"/api/pages/{page}/words/{missed[0]}/settled").json()["look_again"] == []


def test_the_demo_does_not_leave_its_beeps_in_the_browser(client):
    page = add(client)["id"]
    assert client.get(f"/api/pages/{page}/sentences/0/speech").headers["cache-control"] == "no-store"


# --- access codes ---------------------------------------------------------------

CODE, OTHER = "kaan-a-code-for-tests", "kaan-another-code"
digest = lambda code: hashlib.sha256(code.encode()).hexdigest()  # noqa: E731


def guarded(mock, folder, *codes, **more):
    settings = Settings(api_key="k", base_url=mock.url, data_dir=folder, access_codes=tuple(map(digest, codes)), **more)
    return TestClient(create_app(settings), base_url="https://testserver")


def spending(client, page, read, card):
    """One request to every route that costs credit."""
    sound = {"clip": ("clip.wav", wav(), "audio/wav")}
    photo = {"image": ("p.jpg", b"\xff\xd8\xff" + b"0" * 50, "image/jpeg")}
    return [
        client.post("/api/scans", files=photo, data={"language": "hi-IN"}),
        client.post(f"/api/reads/{read}/clips", files=sound),
        client.get(f"/api/pages/{page}/words/0/speech"),
        client.get(f"/api/pages/{page}/words/0/meaning?to=en-IN"),
        client.post(f"/api/pages/{page}/words/0/try", files=sound),
        client.get(f"/api/pages/{page}/sentences/0/speech"),
        client.get(f"/api/pages/{page}/example/0/speech"),
        client.get(f"/api/pages/{page}/sentences/0/translation?to=en-IN"),
        client.post(f"/api/pages/{page}/note", files=sound),
        client.post(f"/api/pages/{page}/cards"),
        client.get(f"/api/cards/{card}/speech"),
        client.post(f"/api/cards/{card}/answer", files=sound),
    ]


def test_nothing_is_spent_without_an_access_code(mock, tmp_path):
    with guarded(mock, tmp_path, CODE) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/start").json()["allowed"] is False
        page = add(client)["id"]
        read = client.post(f"/api/pages/{page}/reads").json()["id"]
        replies = spending(client, page, read, 1)
        assert {(r.status_code, r.json()["detail"]) for r in replies} == {(403, "need_access")}
        needs = [[d.call.__name__ for d in r.dependant.dependencies] for r in client.app.routes if hasattr(r, "dependant")]
        costly = [names for names in needs if "spender" in names]
        assert len(costly) == len(replies)  # a new route that spends belongs in the list above
        assert mock.calls() == []


def test_a_code_lets_a_browser_in_and_is_never_sent_back(mock, tmp_path):
    with guarded(mock, tmp_path, CODE, OTHER, visitor_limit=0.1) as client:
        wrong = client.post("/api/access", json={"code": "kaan-guess"})
        assert (wrong.status_code, wrong.json()["detail"]) == (403, "wrong_code")
        assert client.get("/api/start").json()["allowed"] is False
        right = client.post("/api/access", json={"code": f" {OTHER} "})
        assert right.json() == {"allowed": True}
        assert client.get("/api/start").json()["allowed"] is True
        page = add(client)["id"]
        for sentence in (0, 1, 0, 1):  # no limit for one person, whatever visitor_limit says
            assert client.get(f"/api/pages/{page}/sentences/{sentence}/speech").status_code == 200
        client.cookies.clear()
        assert client.get("/api/start").json()["allowed"] is False
        for reply in (wrong, right):
            assert OTHER not in reply.text + str(reply.headers) and digest(OTHER) not in reply.text + str(reply.headers)


def test_a_code_link_opens_the_page_and_leaves_the_address_clean(mock, tmp_path):
    with guarded(mock, tmp_path, CODE) as client:
        reply = client.get(f"/?code={CODE}&from=form", follow_redirects=False)
        assert (reply.status_code, reply.headers["location"]) == (303, "/?from=form")
        assert reply.headers["cache-control"] == "no-store"
        cookie = reply.headers["set-cookie"].lower()
        assert all(word in cookie for word in ("httponly", "secure", "samesite=lax"))
        assert CODE not in str(reply.headers) and digest(CODE) not in str(reply.headers)
        assert client.get("/api/start").json()["allowed"] is True
        client.cookies.clear()
        reply = client.get("/?code=nonsense", follow_redirects=False)
        assert reply.headers["location"] == "/?access=wrong_code#/access"
        assert client.get("/api/start").json()["allowed"] is False


def test_a_withdrawn_code_stops_working(mock, tmp_path):
    with guarded(mock, tmp_path, CODE, OTHER) as client:
        client.post("/api/access", json={"code": CODE})
        cookies = dict(client.cookies)
    with guarded(mock, tmp_path, OTHER) as client:
        client.cookies.update(cookies)
        assert client.get("/api/start").json()["allowed"] is False
        page = add(client)["id"]
        assert client.get(f"/api/pages/{page}/sentences/0/speech").json()["detail"] == "need_access"


def test_wrong_codes_are_limited(mock, tmp_path):
    with guarded(mock, tmp_path, CODE) as client:
        replies = [client.post("/api/access", json={"code": f"guess {n}"}).status_code for n in range(12)]
        assert replies == [403] * 10 + [429] * 2
        assert client.post("/api/access", json={"code": CODE}).status_code == 429
        assert "too_many_codes" in client.get(f"/?code={CODE}", follow_redirects=False).headers["location"]


def test_the_days_total_still_holds_with_a_code(mock, tmp_path):
    photo = {"image": ("p.jpg", b"\xff\xd8\xff" + b"0" * 50, "image/jpeg")}
    with guarded(mock, tmp_path, CODE, visitor_limit=0.1, daily_limit=0.9) as client:
        client.get(f"/?code={CODE}")
        said = [client.post("/api/scans", files=photo, data={"language": "hi-IN"}) for _ in range(3)]
        assert [r.status_code for r in said] == [200, 200, 429]
        assert said[2].json()["detail"] == "day_limit"


def test_without_codes_nothing_changes(client):
    assert client.get("/api/start").json()["allowed"] is True
    assert client.get("/?code=anything", follow_redirects=False).headers["location"] == "/"
    assert client.post("/api/access", json={"code": "anything"}).json() == {"allowed": True}


def test_a_database_from_before_access_codes_is_brought_up_to_date(tmp_path):
    old = sqlite3.connect(tmp_path / "panna.db")
    old.execute("CREATE TABLE readers (id TEXT PRIMARY KEY, created REAL NOT NULL, tz INTEGER NOT NULL DEFAULT 0, goal INTEGER NOT NULL DEFAULT 365)")
    old.execute("INSERT INTO readers VALUES ('someone', 1, 330, 365)")
    old.commit()
    old.close()
    store = Store(tmp_path)
    assert store.access("someone") == ""
    store.reader("someone", None)
    assert store.one("SELECT tz FROM readers WHERE id = 'someone'")["tz"] == 330
    store.close()
