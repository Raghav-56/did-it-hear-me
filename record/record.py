"""Record Kaan running on the real Sarvam, for the demo video. See RECORD.md.

Reads no key: Kaan loads its own from panna/.env, and nothing here prints or saves it.
"""

import argparse
import asyncio
import base64
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
PANNA = HERE.parent / "panna"
OUT = HERE / "out"

# What is on panna/panna/check_page.jpg, with one word said wrong on purpose (नीली, blue, read as नई, new).
READ = (
    "नीली किताब। "
    "रविवार की सुबह मीरा पुरानी किताबों की दुकान में गई। वहाँ एक कोने में धूल से ढकी एक नई किताब रखी थी। "
    "उसने किताब उठाई, धूल झाड़ी और पहला पन्ना खोला। "
    "पन्ने पर किसी ने पेंसिल से लिखा था, रोज़ एक पन्ना पढ़ना, पर ज़ोर से पढ़ना। मीरा मुस्कुराई। "
    "उस रात उसने दादी को पहला पन्ना पढ़कर सुनाया। दादी ने आँखें बंद कर लीं और कहा, कल दूसरा पन्ना सुनाना।"
)
# As printed. A person's own reading (reader.mp3) is of these two sentences, with the same wrong word.
TWO_SENTENCES = "रविवार की सुबह मीरा पुरानी किताबों की दुकान में गई। वहाँ एक कोने में धूल से ढकी एक नीली किताब रखी थी।"

# The questions are Sarvam 105B's own and not known beforehand, so there is an answer for each part of the page.
ANSWERS = {
    "when": "It was a Sunday morning.",
    "where": "At the old bookshop. The book was in a corner, covered in dust.",
    "who": "It was Meera. She went to the old bookshop on Sunday morning.",
    "found": "She found a blue book in a corner of the old bookshop, covered in dust.",
    "written": "Someone had written in pencil: read one page every day, but read it aloud.",
    "grandmother": "She read the first page to her grandmother, who said, read me the second page tomorrow.",
}


def answer_for(question: str) -> str:
    for name, signs in (
        ("written", ("लिख", "पेंसिल")),
        ("grandmother", ("दादी", "रात")),
        ("when", ("कब", "किस दिन", "कौन से दिन", "किस समय")),
        ("where", ("कहाँ", "कहां", "किस जगह")),
        ("who", ("कौन", "किसने", "किसे")),
    ):
        if any(sign in question for sign in signs):
            return name
    return "found"


# A microphone the script can speak into: a faint room, plus whatever __say plays.
MIC = """
(() => {
  let ctx, out;
  const live = () => {
    if (!ctx) {
      ctx = new AudioContext();
      const n = ctx.sampleRate * 2, b = ctx.createBuffer(1, n, ctx.sampleRate), d = b.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * 0.0008;
      out = ctx.createGain();
      const room = new AudioBufferSourceNode(ctx, { buffer: b, loop: true });
      room.connect(out); room.start();
    }
    return ctx;
  };
  navigator.mediaDevices.getUserMedia = async () => {
    const to = live().createMediaStreamDestination();
    await ctx.resume();
    out.connect(to);
    return to.stream;
  };
  window.__say = async (b64) => {
    live(); await ctx.resume();
    const raw = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)).buffer;
    const buffer = await ctx.decodeAudioData(raw);
    await new Promise((done) => {
      const s = new AudioBufferSourceNode(ctx, { buffer });
      s.onended = done; s.connect(out); s.start();
    });
  };
})();
"""
POINTER = """
(() => { const d = document.createElement('div'); d.id = 'ptr';
  d.style.cssText = 'position:fixed;width:30px;height:30px;border-radius:50%;background:rgba(245,166,35,.55);' +
    'border:3px solid #f5a623;z-index:999;left:900px;top:500px;transform:translate(-50%,-50%);' +
    'transition:left .45s,top .45s;pointer-events:none';
  document.body.append(d); })()
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


async def voices(play, base: str) -> dict:
    """The reader's voice, made by Kaan's own Bulbul calls, as a separate visitor."""
    other = await play.request.new_context(base_url=base)
    made = {}
    (OUT / "reader.mp3").unlink(missing_ok=True)
    for name, language, text in (("read", "hi-IN", READ), *((k, "en-IN", v) for k, v in ANSWERS.items())):
        reply = await other.post("/api/pages", data={"text": text, "language": language})
        assert reply.ok, await reply.text()
        page = await reply.json()
        parts = []
        for i in range(20):
            sound = await other.get(f"/api/pages/{page['id']}/sentences/{i}/speech", timeout=60_000)
            if sound.status == 404:
                break
            assert sound.ok, f"speech failed: {sound.status} {await sound.text()}"
            parts.append(await sound.body())
            (OUT / f"{name}{i}.mp3").write_bytes(parts[-1])
        assert parts, "no speech came back"
        made[name] = parts
    await other.dispose()
    own = next((HERE / f"reader.{kind}" for kind in ("wav", "mp3", "ogg", "webm", "m4a") if (HERE / f"reader.{kind}").exists()), None)
    if own:  # a real person's reading; as an mp3, because Playwright's Chromium cannot open an m4a
        file = OUT / "reader.mp3"
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(own), "-ac", "1", "-b:a", "128k", str(file)], check=True)
        made["read"] = [file.read_bytes()]
    return made


async def take(base: str, allow_demo: bool) -> None:
    async with async_playwright() as play:
        voice = await voices(play, base)
        browser = await play.chromium.launch(
            executable_path=os.environ.get("CHROME") or None,
            args=["--autoplay-policy=no-user-gesture-required", "--no-sandbox", *os.environ.get("CHROME_ARGS", "").split()],
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720}, device_scale_factor=1.5, locale="en-IN", bypass_csp=True
        )
        await context.add_init_script(MIC)
        page = await context.new_page()
        page.on("pageerror", lambda e: print("page error:", e))
        await page.goto(base)
        await page.wait_for_selector(".tongues button")
        await page.wait_for_timeout(1000)
        await page.evaluate(POINTER)
        start = await (await context.request.get(f"{base}/api/start")).json()
        if start["demo"] and not allow_demo:
            sys.exit("This Kaan is on the stand-in, not the real Sarvam. Check panna/.env.")

        cdp = await context.new_cdp_session(page)
        frames, marks, said, t0, on = [], {}, [], time.monotonic(), True
        shots = Path(tempfile.mkdtemp(prefix="panna-frames-"))
        # Some versions of Chromium ignore device_scale_factor here, so ask for the size outright.
        size = {"x": 0, "y": 0, "width": 1280, "height": 720, "scale": 1}
        first = await cdp.send("Page.captureScreenshot", {"format": "png"})
        wide = int.from_bytes(base64.b64decode(first["data"])[16:20], "big")
        size["scale"] = 1920 / wide
        outright = wide < 1920 or bool(os.environ.get("CLIP"))
        now = lambda: round(time.monotonic() - t0, 3)  # noqa: E731

        async def film():
            while on:
                at = now()
                if outright:  # the box is measured from the top of the page, not of the window
                    size["y"] = await page.evaluate("scrollY")
                clip = {"clip": size} if outright else {}
                shot = await cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92, **clip})
                file = shots / f"{len(frames):05}.jpg"
                file.write_bytes(base64.b64decode(shot["data"]))
                frames.append((at, file))
                await asyncio.sleep(0.02)

        async def press(selector: str):
            spot = page.locator(selector).first
            await spot.scroll_into_view_if_needed()
            box = await spot.bounding_box()
            await page.evaluate(
                "([x, y]) => { const d = document.getElementById('ptr'); d.style.left = x + 'px'; d.style.top = y + 'px'; }",
                [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2],
            )
            await page.wait_for_timeout(650)
            await spot.click()

        async def say(name: str):
            for i, sound in enumerate(voice[name]):
                file = "reader.mp3" if name == "read" and (OUT / "reader.mp3").exists() else f"{name}{i}.mp3"
                said.append({"file": file, "at": now()})
                await page.evaluate("(b) => __say(b)", base64.b64encode(sound).decode())
                await page.wait_for_timeout(900)

        filming = asyncio.create_task(film())
        found: dict = {}
        try:
            marks["home"] = now()
            await page.wait_for_timeout(2500)
            await press("text=Add a page from your book")
            await page.wait_for_selector("input[type=file]", state="attached")
            marks["add"] = now()
            await page.wait_for_timeout(1200)
            await page.set_input_files("input[type=file]", str(PANNA / "panna" / "check_page.jpg"))
            await page.wait_for_function("document.querySelector('textarea').value.length > 20", timeout=100_000)
            marks["scanned"] = now()
            found["scanned_text"] = await page.input_value("textarea")
            await page.wait_for_timeout(2500)
            if (OUT / "reader.mp3").exists():  # a person was asked to read two sentences, so keep those two
                await page.fill("textarea", TWO_SENTENCES)
                await page.wait_for_timeout(1500)
            await press(".sheet .go >> nth=-1")
            await page.wait_for_selector("text=Start reading")
            marks["page"] = now()
            await page.wait_for_timeout(1500)
            await press("text=Start reading")
            marks["start"] = now()
            await page.wait_for_timeout(1500)
            await say("read")
            marks["read"] = now()
            await page.wait_for_timeout(4000)  # the last words come back
            await press("text=I have finished")
            await page.wait_for_selector(".after h2", timeout=60_000)
            await page.wait_for_timeout(800)
            marks["report"] = now()
            found["report"] = await page.inner_text(".after")
            await page.wait_for_timeout(2500)
            if await page.locator(".hard li").count():
                marks["word"] = now()
                await press(".hard li:first-child >> text=Hear it")
                await page.wait_for_timeout(2500)
                await press(".hard li:first-child >> text=Meaning")
                await page.wait_for_timeout(7000)
                found["word"] = await page.inner_text(".hard li:first-child")
            await press("text=Now recall the page")
            marks["asked"] = now()
            await page.wait_for_selector("text=Answer aloud", timeout=90_000)
            for k in range(3):  # every question the page was given, then the page that keeps what was remembered
                n = "" if k == 0 else str(k + 1)
                await page.wait_for_function("document.querySelector('.controls .go, .keepsake, .sheet > h1')", timeout=60_000)
                if not await page.locator("text=Answer aloud").count():
                    break
                marks["question" + n] = now()
                found["question" + n] = await page.inner_text("main")
                await page.wait_for_timeout(3000)
                await press("text=Answer aloud")
                marks["answer" + n] = now()
                await page.wait_for_timeout(900)
                await say(answer_for(found["question" + n]))
                await press("text=That is my answer")
                marks["answered" + n] = now()
                # Prism either grades the answer (.level) or, when unsure, asks the reader whether they remembered it.
                verdict = page.locator(".level").or_(page.get_by_role("button", name="Yes, I did"))
                await verdict.first.wait_for(timeout=60_000)
                marks["verdict" + n] = now()
                await page.wait_for_timeout(5000 if k == 0 else 2500)
                found["verdict" + n] = await page.inner_text("main")
                unsure = page.get_by_role("button", name="Yes, I did")
                if await unsure.count():
                    await press("text=Yes, I did")
                    await page.wait_for_selector(".level")
                    await page.wait_for_timeout(800)
                await press("text=Next")
                await page.wait_for_timeout(300)
            marks["kept"] = now()
            await page.evaluate("document.getElementById('ptr').style.display = 'none'")
            await page.wait_for_timeout(7000)
            found["kept"] = await page.evaluate(
                "() => [...document.querySelectorAll('.keepsake .ok')].map((w) => w.textContent).join(' ')"
            )
            marks["done"] = now()
        except Exception as error:  # keep what there is: part of a take can still be used
            found["stopped_by"] = f"{type(error).__name__}: {str(error)[:300]}"
            found["notice"] = await page.evaluate("document.getElementById('notice')?.textContent || ''")
            marks["stopped"] = now()
            await page.screenshot(path=OUT / "stopped.png")
            print("The take stopped early:", found["stopped_by"], "| on the page:", found["notice"])
        on = False
        await filming
        await browser.close()

    listing = shots / "list.txt"
    lines = []
    for (at, file), (then, _) in zip(frames, frames[1:] + [(frames[-1][0] + 0.1, None)], strict=True):
        lines += [f"file '{file}'", f"duration {then - at:.4f}"]
    listing.write_text("\n".join([*lines, f"file '{frames[-1][1]}'"]))
    subprocess.run(
        [ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-vf",
         "fps=15,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "17", str(OUT / "take.mp4")],
        check=True,
    )  # fmt: skip
    about = {"demo": start["demo"], "marks": marks, "said": said, "frames": len(frames), "found": found}
    (OUT / "take.json").write_text(json.dumps(about, ensure_ascii=False, indent=1))
    print(json.dumps(about, ensure_ascii=False, indent=1))


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--allow-demo", action="store_true", help="for trying this script on the stand-in")
    allow_demo = ask.parse_args().allow_demo
    OUT.mkdir(exist_ok=True)
    python = PANNA / ".venv" / "bin" / "python"
    if not python.exists():
        sys.exit("Set Kaan up first: cd panna && python3 start.py check")
    port = free_port()
    sys.path.insert(0, str(PANNA))
    import start as panna_start  # its settings() reads panna/.env

    env = {**panna_start.settings(), "PORT": str(port), "HOST": "127.0.0.1", "PANNA_DATA_DIR": tempfile.mkdtemp(prefix="panna-take-"),
           "PANNA_VISITOR_LIMIT_RS": "60"}  # fmt: skip
    server = subprocess.Popen([str(python), "-m", "panna"], cwd=PANNA, env=env)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"{base}/api/health", timeout=1)
                break
            except OSError:
                time.sleep(0.5)
        asyncio.run(take(base, allow_demo))
    finally:
        server.terminate()
    for file in OUT.iterdir():  # nothing here should ever hold a key, and this makes sure
        if re.search(rb"sk_[A-Za-z0-9_-]{8}", file.read_bytes()):
            file.unlink()
            print("Removed", file.name, "because it looked like it held a key.")


if __name__ == "__main__":
    main()
