"""The web app: a small JSON API and the static page that uses it."""

import asyncio
import hashlib
import hmac
import io
import json
import mimetypes
import secrets
import time
import wave
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import schedule
from .align import CLOSE, MISS, OK, SKIP, Follower, judge
from .config import BACKUP_VOICE, LANGUAGES, Settings, from_env
from .db import Store
from .samples import SAMPLES
from .sarvam import Sarvam, SarvamError, place_of
from .slips import with_slips
from .text import clean_parsed, has_digit, split_page

STATIC = Path(__file__).resolve().parent.parent / "static"

# Windows keeps these in its registry, where other programs change them. A browser
# will not run a script that arrives as plain text.
for ending, kind in (
    (".js", "text/javascript"),
    (".css", "text/css"),
    (".svg", "image/svg+xml"),
    (".woff2", "font/woff2"),
):
    mimetypes.add_type(kind, ending)

MAX_IMAGE = 8 * 1024 * 1024
MAX_CLIP_SECONDS = 29.5  # Saaras takes clips of up to 30 seconds in one request
MAX_PAGE_CHARS = 6000
MAX_WORD_CARDS = 5
SLOW, NATURAL = 0.75, 1.0
PEOPLE_PER_ADDRESS = 3
WRONG_CODES = 10  # wrong access codes taken from one address in an hour
EXAMPLE_SLIPS = 18  # in an example reading, about one word in this many is wrong

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; "
    "media-src 'self' blob:; connect-src 'self'; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'"
)


class NewPage(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_PAGE_CHARS)
    language: str
    book: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=60)


class Goal(BaseModel):
    goal: int = Field(ge=1, le=5000)


class Edit(BaseModel):
    note: str = Field(max_length=2000)


class AccessCode(BaseModel):
    code: str = Field(min_length=1, max_length=200)


class SelfGrade(BaseModel):
    remembered: bool


def fail(status: int, code: str) -> HTTPException:
    return HTTPException(status, detail=code)


def known_language(code: str) -> str:
    if code not in LANGUAGES:
        raise fail(400, "unknown_language")
    return code


async def read_clip(upload: UploadFile) -> tuple[bytes, float]:
    """A 16 kHz mono 16-bit WAV, as the recorder in the page makes them, and its length."""
    data = await upload.read(3_000_000)
    try:
        with wave.open(io.BytesIO(data)) as clip:
            if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (1, 2, 16000):
                raise fail(400, "bad_audio")
            seconds = clip.getnframes() / 16000
    except (wave.Error, EOFError) as error:
        raise fail(400, "bad_audio") from error
    if not 0.1 <= seconds <= MAX_CLIP_SECONDS:
        raise fail(400, "bad_audio")
    return data, seconds


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = Store(settings.data_dir)
        app.state.sarvam = Sarvam(settings)
        yield
        await app.state.sarvam.close()
        app.state.store.close()

    app = FastAPI(title="Kaan", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
    spent_from: dict[tuple[str, str], float] = defaultdict(float)  # (day, address); never written down
    wrong_codes: dict[tuple[int, str], int] = defaultdict(int)  # (hour, address)
    scans: dict[str, str] = {}  # scan id -> reader, so nobody can poll someone else's page

    # --- access codes ----------------------------------------------------------

    def address(request: Request) -> str:
        return request.client.host if request.client else ""

    def cookie(request: Request, response: Response) -> str:
        """The name in this browser's cookie, or a new one."""
        name = request.cookies.get("panna", "")
        if len(name) != 32 or not name.isalnum():
            name = secrets.token_hex(16)
            secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
            response.set_cookie(
                "panna", name, max_age=400 * 86400, httponly=True, samesite="lax", secure=secure
            )  # fmt: skip
        return name

    def listed(given: str) -> bool:
        """Whether a hash belongs to a code that still works. Compares with all of them, in constant time."""
        return sum(hmac.compare_digest(given.encode(), code.encode()) for code in settings.access_codes) > 0

    def unlock(reader: str, request: Request, code: str) -> str | None:
        """Lets a reader in if the code is right. Otherwise says what was wrong."""
        slot = (int(time.time() // 3600), address(request))
        if wrong_codes.get(slot, 0) >= WRONG_CODES:
            return "too_many_codes"
        given = hashlib.sha256(code.strip().encode()).hexdigest()
        if listed(given):
            app.state.store.allow(reader, given)
            return None
        for old in [key for key in wrong_codes if key[0] != slot[0]]:
            del wrong_codes[old]
        wrong_codes[slot] += 1
        return "wrong_code"

    @app.middleware("http")
    async def headers(request: Request, call_next):
        code = request.query_params.get("code")
        if code is not None and request.method == "GET" and not request.url.path.startswith("/api/"):
            # Follow the link to the home page without the code, so it stays out of the address bar.
            rest = [(k, v) for k, v in request.query_params.multi_items() if k not in ("code", "access")]
            response = RedirectResponse("/", 303, headers={"Cache-Control": "no-store"})
            wrong = None
            if settings.access_codes:
                name = cookie(request, response)
                app.state.store.reader(name, None)
                wrong = unlock(name, request, code[:200])
            if wrong:
                rest.append(("access", wrong))
            query = f"?{urlencode(rest)}" if rest else ""
            response.headers["Location"] = f"/{query}{'#/access' if wrong else ''}"
        else:
            response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "microphone=(self), camera=(self)"
        if not request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.exception_handler(SarvamError)
    async def sarvam_failed(_: Request, error: SarvamError):
        return JSONResponse({"detail": error.code}, status_code=502)

    # --- who is asking -------------------------------------------------------

    class Reader:
        """The anonymous person behind a cookie, with their storage and their spending."""

        def __init__(self, reader: str, host: str) -> None:
            self.id = reader
            self.host = host
            self.store: Store = app.state.store
            self.sarvam: Sarvam = app.state.sarvam

        def today(self) -> date:
            return self.store.today(self.id)

        def page(self, page: int) -> dict:
            row = self.store.one("SELECT * FROM pages WHERE id = ? AND reader = ?", page, self.id)
            if not row:
                raise fail(404, "no_page")
            return row

        def read(self, read: int) -> tuple[dict, dict]:
            row = self.store.one("SELECT * FROM reads WHERE id = ?", read)
            if not row:
                raise fail(404, "no_read")
            return row, self.page(row["page"])

        def card(self, card: int) -> tuple[dict, dict]:
            row = self.store.one("SELECT * FROM cards WHERE id = ?", card)
            if not row:
                raise fail(404, "no_card")
            return row, self.page(row["page"])

        def meter(self, product: str, rupees: float) -> None:
            day = datetime.now(UTC).date().isoformat()
            self.store.charge(day, self.id, product, rupees)
            spent_from[day, self.host] += rupees

    async def reader(request: Request, response: Response) -> Reader:
        name = cookie(request, response)
        try:
            tz = max(-840, min(840, int(request.headers.get("x-tz", "0"))))
        except ValueError:
            tz = 0
        app.state.store.reader(name, tz)
        return Reader(name, address(request))

    def may_spend(who: Reader) -> bool:
        return not settings.access_codes or listed(who.store.access(who.id))

    async def spender(who: Annotated[Reader, Depends(reader)]) -> Reader:
        """A reader whose request will cost Sarvam credit."""
        if not may_spend(who):
            raise fail(403, "need_access")
        if not settings.api_key and not settings.demo:
            raise fail(503, "no_key")
        day = datetime.now(UTC).date().isoformat()
        if who.store.spent(day) >= settings.daily_limit:
            raise fail(429, "day_limit")
        if settings.access_codes:
            return who  # someone with a code has only the day's total to keep to
        if who.store.spent(day, who.id) >= settings.visitor_limit:
            raise fail(429, "visitor_limit")
        # A cookie is easily thrown away; an address less so. Several people may share one.
        if spent_from[day, who.host] >= settings.visitor_limit * PEOPLE_PER_ADDRESS:
            raise fail(429, "visitor_limit")
        return who

    Who = Annotated[Reader, Depends(reader)]
    Spender = Annotated[Reader, Depends(spender)]
    Clip = Annotated[UploadFile, File()]

    # --- shared pieces -------------------------------------------------------

    async def speech(who: Reader, page: dict, text: str, pace: float) -> FileResponse:
        """Bulbul's audio, kept on disk so the same words are never paid for twice."""
        language = page["language"]

        def named(voice: tuple[str, str]) -> str:
            return hashlib.sha256(json.dumps([*voice, language, pace, text]).encode()).hexdigest()

        kept = [named(voice) for voice in (settings.voice_for(language), BACKUP_VOICE)]
        name = next((n for n in kept if (who.store.speech / f"{n}.mp3").exists()), None)
        audio = None
        if name is None:
            audio, voice = await who.sarvam.speak(text, language, pace, who.meter)
            name = named(voice)
            who.page(page["id"])  # it may have been deleted while Bulbul was speaking
        path = who.store.speech / f"{name}.mp3"
        who.store.run("INSERT OR IGNORE INTO speech VALUES (?, ?)", name, page["id"])
        if audio is not None:
            partial = path.with_suffix(f".{secrets.token_hex(4)}")
            partial.write_bytes(audio)
            partial.replace(path)
        # The demo runs at the same address as the real thing, so a browser must not keep its beeps.
        keep = "no-store" if settings.demo else "private, max-age=86400"
        return FileResponse(path, media_type="audio/mpeg", headers={"Cache-Control": keep})

    def show_page(who: Reader, row: dict, full: bool = False) -> dict:
        last = who.store.one(
            "SELECT report, day FROM reads WHERE page = ? AND finished IS NOT NULL ORDER BY finished DESC", row["id"]
        )
        shown = {key: row[key] for key in ("id", "book", "label", "language", "note", "created")}
        shown["report"] = json.loads(last["report"]) if last else None
        shown["read_on"] = last["day"] if last else None
        if full:
            shown |= split_page(row["text"]).to_dict()
        return shown

    def show_card(card: dict, page: dict) -> dict:
        shown = {key: card[key] for key in ("id", "kind", "prompt", "due", "step")}
        return shown | {"page": page["id"], "book": page["book"], "label": page["label"], "language": page["language"]}

    # --- settings and progress -------------------------------------------------

    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True}

    @app.post("/api/access")
    async def access(body: AccessCode, request: Request, who: Who) -> dict:
        if settings.access_codes and (wrong := unlock(who.id, request, body.code)):
            raise fail(429 if wrong == "too_many_codes" else 403, wrong)
        return {"allowed": True}

    @app.get("/api/start")
    async def start(who: Who) -> dict:
        today = who.today()
        goal = who.store.one("SELECT goal FROM readers WHERE id = ?", who.id)["goal"]
        pages = who.store.one(
            "SELECT COUNT(DISTINCT reads.page) AS n FROM reads JOIN pages ON pages.id = reads.page "
            "WHERE reader = ? AND day IS NOT NULL", who.id,
        )["n"]  # fmt: skip
        days = {
            row["day"]
            for row in who.store.all(
                "SELECT DISTINCT day FROM reads JOIN pages ON pages.id = reads.page WHERE reader = ? AND day IS NOT NULL",
                who.id,
            )
        }
        streak, day = 0, today if today.isoformat() in days else today - timedelta(days=1)
        while day.isoformat() in days:
            streak, day = streak + 1, day - timedelta(days=1)
        due = who.store.one(
            "SELECT COUNT(*) AS n FROM cards JOIN pages ON pages.id = cards.page WHERE reader = ? AND due <= ?",
            who.id, today.isoformat(),
        )["n"]  # fmt: skip
        return {
            "demo": settings.demo,
            "ready": bool(settings.api_key) or settings.demo,
            "allowed": may_spend(who),
            "languages": [
                {"code": lang.code, "name": lang.name, "own_name": lang.own_name} for lang in LANGUAGES.values()
            ],
            "samples": SAMPLES,
            "goal": goal,
            "pages_read": pages,
            "streak": streak,
            "due": due,
        }

    @app.put("/api/goal")
    async def set_goal(body: Goal, who: Who) -> dict:
        who.store.run("UPDATE readers SET goal = ? WHERE id = ?", body.goal, who.id)
        return {"goal": body.goal}

    @app.delete("/api/me")
    async def forget_me(who: Who, response: Response) -> dict:
        who.store.forget(who.id)
        response.delete_cookie("panna")
        return {"deleted": True}

    # --- adding a page -------------------------------------------------------

    @app.post("/api/scans")
    async def scan(who: Spender, image: Clip, language: Annotated[str, Form()]) -> dict:
        known_language(language)
        data = await image.read(MAX_IMAGE + 1)
        if len(data) > MAX_IMAGE:
            raise fail(413, "image_too_big")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            kind = "image/png"
        elif data.startswith(b"\xff\xd8\xff"):
            kind = "image/jpeg"
        else:
            raise fail(400, "bad_image")
        job = await who.sarvam.scan_start(data, kind, language, who.meter)
        scans[job] = who.id
        while len(scans) > 1000:  # abandoned scans, oldest first
            scans.pop(next(iter(scans)))
        return {"id": job}

    @app.get("/api/scans/{job}")
    async def scan_result(job: str, who: Who) -> dict:
        if scans.get(job) != who.id:
            raise fail(404, "no_scan")
        markup = await who.sarvam.scan_text(job)
        if markup is None:
            return {"done": False}
        scans.pop(job, None)
        text = clean_parsed(markup)[:MAX_PAGE_CHARS]
        if not text:
            raise fail(422, "no_text_found")
        return {"done": True, "text": text}

    @app.post("/api/pages")
    async def add_page(body: NewPage, who: Who) -> dict:
        known_language(body.language)
        if not split_page(body.text).words:
            raise fail(422, "no_text_found")
        page = who.store.run(
            "INSERT INTO pages (reader, book, label, language, text, created) VALUES (?, ?, ?, ?, ?, ?)",
            who.id, body.book.strip(), body.label.strip(), body.language, body.text.strip(), time.time(),
        )  # fmt: skip
        return show_page(who, who.page(page), full=True)

    @app.get("/api/pages")
    async def list_pages(who: Who) -> list[dict]:
        rows = who.store.all("SELECT * FROM pages WHERE reader = ? ORDER BY created DESC LIMIT 500", who.id)
        return [show_page(who, row) for row in rows]

    @app.get("/api/pages/{page}")
    async def get_page(page: int, who: Who) -> dict:
        return show_page(who, who.page(page), full=True)

    @app.patch("/api/pages/{page}")
    async def edit_page(page: int, body: Edit, who: Who) -> dict:
        who.page(page)
        who.store.run("UPDATE pages SET note = ? WHERE id = ?", body.note.strip(), page)
        return show_page(who, who.page(page))

    @app.delete("/api/pages/{page}")
    async def delete_page(page: int, who: Who) -> dict:
        who.page(page)
        who.store.run("DELETE FROM pages WHERE id = ?", page)
        who.store.sweep_speech()
        return {"deleted": page}

    # --- reading aloud -------------------------------------------------------

    @app.post("/api/pages/{page}/reads")
    async def start_read(page: int, who: Who) -> dict:
        who.page(page)
        return {"id": who.store.run("INSERT INTO reads (page, started) VALUES (?, ?)", page, time.time())}

    @app.post("/api/reads/{read}/clips")
    async def hear(read: int, who: Spender, clip: Clip, offset: Annotated[float, Form(ge=0)] = 0.0) -> dict:
        """One stretch of reading. `offset` is when it began, in seconds since the reader pressed start."""
        wav, seconds = await read_clip(clip)
        async with locks[read]:
            row, page = who.read(read)
            if row["finished"]:
                raise fail(409, "read_finished")
            heard = await who.sarvam.listen(wav, seconds, page["language"], who.meter, verbatim=True)
            for word in heard:
                if word.start is not None and word.end is not None:
                    word.start, word.end = round(word.start + offset, 3), round(word.end + offset, 3)
            follower = Follower.load(split_page(page["text"]).words, json.loads(row["state"] or "null"))
            changed = await asyncio.to_thread(follower.hear, heard)
            who.store.save_state(read, follower.dump())
        return {
            "heard": " ".join(word.text for word in heard),
            "cursor": follower.cursor,
            "marks": {i: follower.marks[i].to_dict() for i in changed},
        }

    @app.post("/api/reads/{read}/finish")
    async def finish(read: int, who: Who, example: bool = False) -> dict:
        """The report on a reading. An example is reported on too, but counts for nothing."""
        async with locks[read]:
            row, page = who.read(read)
            follower = Follower.load(split_page(page["text"]).words, json.loads(row["state"] or "null"))
            report = follower.report()
            if not report["reached"]:
                raise fail(422, "heard_nothing")
            if not example:
                who.store.finish(read, report, who.today())
        locks.pop(read, None)
        return report | {"marks": [mark.to_dict() for mark in follower.marks]}

    # --- one word ------------------------------------------------------------

    def printed_word(page: dict, index: int):
        content = split_page(page["text"])
        if not 0 <= index < len(content.words):
            raise fail(404, "no_word")
        word = content.words[index]
        return word, content.sentences[word.sentence]

    @app.get("/api/pages/{page}/words/{index}/speech")
    async def say_word(page: int, index: int, who: Spender) -> FileResponse:
        row = who.page(page)
        word, _ = printed_word(row, index)
        return await speech(who, row, word.core, SLOW)

    @app.get("/api/pages/{page}/words/{index}/meaning")
    async def word_meaning(page: int, index: int, to: str, who: Spender) -> dict:
        row = who.page(page)
        word, sentence = printed_word(row, index)
        meaning = await who.sarvam.meaning(word.core, sentence, row["language"], known_language(to), who.meter)
        return {"word": word.core, "meaning": meaning}

    @app.post("/api/pages/{page}/words/{index}/try")
    async def try_word(page: int, index: int, who: Spender, clip: Clip) -> dict:
        row = who.page(page)
        word, _ = printed_word(row, index)
        wav, seconds = await read_clip(clip)
        heard = await who.sarvam.listen(wav, seconds, row["language"], who.meter, verbatim=True)
        return best_match(word.core, [h.text for h in heard])

    def best_match(printed: str, heard: list[str]) -> dict:
        """People say "um, <word>", so look at every word, and every pair in case it was split."""
        options = heard + [a + b for a, b in pairwise(heard)]
        judged = [(*judge(printed, text), text) for text in options]
        if not judged:
            return {"right": False, "heard": ""}
        status, _, text = max(judged, key=lambda item: (item[0] in (OK, CLOSE), item[1]))
        right = status in (OK, CLOSE)
        return {"right": right, "heard": text if right else " ".join(heard)}

    # --- one sentence --------------------------------------------------------

    def sentence_of(page: dict, index: int) -> str:
        sentences = split_page(page["text"]).sentences
        if not 0 <= index < len(sentences):
            raise fail(404, "no_sentence")
        return sentences[index]

    @app.get("/api/pages/{page}/sentences/{index}/speech")
    async def say_sentence(page: int, index: int, who: Spender) -> FileResponse:
        row = who.page(page)
        return await speech(who, row, sentence_of(row, index), NATURAL)

    @app.get("/api/pages/{page}/example/{index}/speech")
    async def say_with_slips(page: int, index: int, who: Spender) -> FileResponse:
        """A sentence of the example reading, where Bulbul gets a few words wrong on purpose."""
        row = who.page(page)
        sentence_of(row, index)
        reading = with_slips(split_page(row["text"]), EXAMPLE_SLIPS)
        return await speech(who, row, reading.sentences[index], NATURAL)

    @app.get("/api/pages/{page}/sentences/{index}/translation")
    async def translate_sentence(page: int, index: int, to: str, who: Spender) -> dict:
        row = who.page(page)
        text = sentence_of(row, index)
        if known_language(to) == row["language"]:
            raise fail(400, "same_language")
        return {"text": await who.sarvam.translate(text, row["language"], to, who.meter)}

    # --- a thought about the page --------------------------------------------

    @app.post("/api/pages/{page}/note")
    async def speak_note(page: int, who: Spender, clip: Clip) -> dict:
        row = who.page(page)
        wav, seconds = await read_clip(clip)
        text = await who.sarvam.dictate(wav, seconds, row["language"], who.meter)
        if not text:
            raise fail(422, "heard_nothing")
        note = f"{row['note']}\n{text}".strip()[:2000]
        who.store.run("UPDATE pages SET note = ? WHERE id = ?", note, page)
        return {"note": note}

    # --- remembering ---------------------------------------------------------

    @app.post("/api/pages/{page}/cards")
    async def make_cards(page: int, who: Spender) -> list[dict]:
        """Questions about the page, and the words that are still hard. Made once per page."""
        async with locks[-page]:
            row = who.page(page)
            add = "INSERT INTO cards (page, kind, prompt, answer, quote, due) VALUES (?, ?, ?, ?, ?, ?)"
            if not row["asked"]:
                made = await who.sarvam.questions(row["text"], row["language"], who.meter)
                if not made["questions"]:
                    raise SarvamError("no_questions")
                today = who.today().isoformat()
                for item in made["questions"]:
                    who.store.run(add, page, "question", item["question"], item["answer"], item["quote"], today)
                who.store.run("UPDATE pages SET asked = 1 WHERE id = ?", page)
                if made["title"] and not row["label"]:
                    who.store.run("UPDATE pages SET label = ? WHERE id = ?", made["title"][:60], page)
                row = who.page(page)
            # Someone may look at the questions first and read the page later, so the words can come later too.
            if not who.store.one("SELECT 1 FROM cards WHERE page = ? AND kind = 'word'", page):
                tomorrow = (who.today() + timedelta(days=1)).isoformat()
                for word, sentence in hard_words(who, row):
                    who.store.run(add, page, "word", word, word, sentence, tomorrow)
        cards = who.store.all("SELECT * FROM cards WHERE page = ? AND kind = 'question' ORDER BY id", page)
        return [show_card(card, row) for card in cards]

    def hard_words(who: Reader, page: dict) -> list[tuple[str, str]]:
        last = who.store.one(
            "SELECT state FROM reads WHERE page = ? AND finished IS NOT NULL ORDER BY finished DESC", page["id"]
        )
        if not last or not last["state"]:
            return []
        content = split_page(page["text"])
        follower = Follower.load(content.words, json.loads(last["state"]))
        rows = [
            (word.core, content.sentences[word.sentence])
            for word, mark in zip(content.words, follower.marks, strict=True)
            if mark.status in (MISS, SKIP) and len(word.core) > 2 and not has_digit(word.core)
        ]
        unique = list({word: (word, sentence) for word, sentence in rows}.values())
        return sorted(unique, key=lambda pair: -len(pair[0]))[:MAX_WORD_CARDS]

    @app.post("/api/pages/{page}/words/{index}/settled")
    async def settle_word(page: int, index: int, who: Who) -> dict:
        """The reader has now said the word right, or says they had it right all along."""
        row = who.page(page)
        printed_word(row, index)
        last = who.store.one("SELECT * FROM reads WHERE page = ? AND finished IS NOT NULL ORDER BY finished DESC", page)
        if last and last["state"]:
            follower = Follower.load(split_page(row["text"]).words, json.loads(last["state"]))
            follower.marks[index].status = OK
            who.store.save_state(last["id"], follower.dump())
            if last["finished"]:
                who.store.run("UPDATE reads SET report = ? WHERE id = ?", json.dumps(follower.report()), last["id"])
                return follower.report()
        return {}

    @app.get("/api/review")
    async def review(who: Who) -> list[dict]:
        rows = who.store.all(
            "SELECT cards.* FROM cards JOIN pages ON pages.id = cards.page "
            "WHERE reader = ? AND due <= ? ORDER BY due, cards.id LIMIT 20", who.id, who.today().isoformat(),
        )  # fmt: skip
        return [show_card(row, who.page(row["page"])) for row in rows]

    @app.get("/api/cards/{card}/speech")
    async def say_card(card: int, who: Spender) -> FileResponse:
        row, page = who.card(card)
        return await speech(who, page, row["prompt"], SLOW if row["kind"] == "word" else NATURAL)

    def file_answer(who: Reader, card: dict, level: int) -> dict:
        """Move the card on. Going over it again before it is due is practice, and earns no longer wait."""
        today, due = who.today(), date.fromisoformat(card["due"])
        if due <= today or level == 0:
            step, due = schedule.after(card["step"], level, today)
            who.store.run("UPDATE cards SET step = ?, due = ? WHERE id = ?", step, due.isoformat(), card["id"])
        who.store.run("UPDATE cards SET asked = asked + 1 WHERE id = ?", card["id"])
        return {"level": level, "due": due.isoformat(), "days": (due - today).days}

    @app.post("/api/cards/{card}/answer")
    async def answer(card: int, who: Spender, clip: Clip) -> dict:
        row, page = who.card(card)
        wav, seconds = await read_clip(clip)
        if row["kind"] == "word":
            heard = await who.sarvam.listen(wav, seconds, page["language"], who.meter, verbatim=True)
            match = best_match(row["prompt"], [h.text for h in heard])
            return match | {"quote": row["quote"], "sure": True} | file_answer(who, row, 3 if match["right"] else 0)

        # Answers may be in any language, so let Saaras work out which.
        heard = await who.sarvam.listen(wav, seconds, "unknown", who.meter, verbatim=False)
        said = " ".join(h.text for h in heard).strip()
        if not said:
            raise fail(422, "heard_nothing")
        shown = {"heard": said, "answer": row["answer"], "quote": row["quote"], "sure": False}
        try:
            grade = await who.sarvam.grade(page["text"], row["prompt"], row["answer"], said, who.meter)
        except SarvamError:
            return shown  # better to ask the reader than to lose what they said
        if not grade.sure:
            return shown  # the reader decides, through /self
        shown["sure"] = True
        level = min(grade.level, 1) if grade.wrong > 0.7 else grade.level
        return shown | file_answer(who, row, level) | kept(row, page, level)

    def kept(card: dict, page: dict, level: int) -> dict:
        """The words of the page that a good answer keeps in ink."""
        if card["kind"] == "word" or level < 2:
            return {}
        return {"kept": list(place_of(card["quote"], page["text"]))}

    @app.post("/api/cards/{card}/self")
    async def self_grade(card: int, body: SelfGrade, who: Who) -> dict:
        row, page = who.card(card)
        level = 2 if body.remembered else 0
        return file_answer(who, row, level) | kept(row, page, level)

    @app.get("/api/cards/{card}/answer")
    async def reveal(card: int, who: Who) -> dict:
        row, _ = who.card(card)
        return {"answer": row["answer"], "quote": row["quote"]}

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
