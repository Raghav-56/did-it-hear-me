#!/usr/bin/env python3
"""Start Panna. Works on Linux, macOS and Windows, and needs only Python 3.11 or newer.

python3 start.py             ask for the key once, check every Sarvam product, open the app
python3 start.py check       check the products again (about Rs 3)
python3 start.py accuracy    measure how often Panna flags the wrong word, and put the
                             table in README.md (about Rs 25, a few minutes)
python3 start.py demo        look around with no key; nothing is really heard
"""

from __future__ import annotations

import getpass
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

OLDEST = (3, 11)
HERE = Path(__file__).resolve().parent
VENV = HERE / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ENV = HERE / ".env"
CHECKED = VENV / "checked"
KEY_PAGE = "https://indus.sarvam.ai/key-management"
BAD_KEY = 3  # what panna.check exits with when Sarvam turns the key away


def works(python: str) -> bool:
    """Whether this really is a new enough Python that can make the private copy. Some are only pointers."""
    ask = f"import sys, ensurepip; sys.exit(sys.version_info < {OLDEST})"
    return subprocess.run([python, "-c", ask], capture_output=True).returncode == 0


def newer_python() -> str | None:
    """A Python that is new enough, on a computer whose usual one is not. macOS comes with 3.9."""
    for minor in range(14, OLDEST[1] - 1, -1):
        found = shutil.which(f"python3.{minor}")
        if found and works(found):
            return found
    launcher = shutil.which("py") if os.name == "nt" else None
    if launcher:
        ask = subprocess.run([launcher, "-3", "-c", "import sys; print(sys.executable)"],
                             capture_output=True, text=True)  # fmt: skip
        if ask.returncode == 0 and works(ask.stdout.strip()):
            return ask.stdout.strip()
    return None


def install() -> None:
    """A private copy of the libraries, made once and again only when the list changes."""
    wanted = (HERE / "requirements.txt").read_text()
    done = VENV / "installed.txt"
    if PYTHON.exists() and done.exists() and done.read_text() == wanted:
        return
    print("Installing what Panna needs. This happens once and takes a minute or two.")
    uv = shutil.which("uv")
    if uv:
        steps = [
            [uv, "venv", "--quiet", "--allow-existing", str(VENV)],
            [uv, "pip", "install", "--quiet", "--python", str(PYTHON), "-r", "requirements.txt"],
        ]
    else:
        steps = [
            [sys.executable, "-m", "venv", str(VENV)],
            [str(PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", "requirements.txt"],
        ]
    for step in steps:
        if subprocess.run(step, cwd=HERE).returncode:
            shutil.rmtree(VENV, ignore_errors=True)
            sys.exit(
                "\nThat did not work. Check the internet connection. On Ubuntu or Debian, also try:\n"
                f"    sudo apt install python3.{sys.version_info[1]}-venv\n"
                "then run this again. With Docker instead: see README.md."
            )
    done.write_text(wanted)


def plain(value: str) -> str:
    """A value from .env without its quotes, or without the comment after it."""
    value = value.strip()
    if value[:1] in ("'", '"'):
        return value[1:].split(value[0])[0]
    return re.split(r"(?:^|\s)#", value)[0].strip()


def settings() -> dict[str, str]:
    """What .env holds. Something set in the shell wins over it."""
    found = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8-sig").splitlines():
            name, equals, value = line.strip().partition("=")
            if equals and not name.startswith("#"):
                found[name.strip().removeprefix("export ").strip()] = plain(value)
    # Without the last one, Windows cannot print Indian scripts in some terminals.
    return {name: value for name, value in found.items() if value} | dict(os.environ) | {"PYTHONUTF8": "1"}


def clean_key(typed: str) -> str:
    """The key in what was pasted: some people copy the whole line of an .env file."""
    typed = "".join(c for c in typed if c.isprintable()).strip()
    return typed.removeprefix("export ").removeprefix("SARVAM_API_KEY").strip(" =").strip("'\"").strip()


def ask_for_key() -> None:
    """Take the key without showing it, and keep it only in .env on this computer."""
    print(f"\nPanna needs your Sarvam key. Create one at {KEY_PAGE}")
    key = ""
    while not key:
        key = clean_key(getpass.getpass("Paste it here and press Enter (it stays hidden): "))
        if not key:
            print("Nothing arrived. If Ctrl+V does nothing in this terminal, try Ctrl+Shift+V or a right click.")
        elif not key.isascii() or " " in key:
            print("That doesn't look like a key. Copy only the key and paste it again.")
            key = ""
    print(f"Got {len(key)} characters.")
    lines = (ENV if ENV.exists() else HERE / ".env.example").read_text(encoding="utf-8-sig").splitlines()
    lines = [line for line in lines if not line.strip().removeprefix("export ").startswith("SARVAM_API_KEY")]
    ENV.touch(mode=0o600)
    ENV.write_text("\n".join([f"SARVAM_API_KEY={key}", *lines]) + "\n", encoding="utf-8")
    CHECKED.unlink(missing_ok=True)
    print("Saved in .env, which git ignores.\n")


def check(*more: str) -> int:
    return subprocess.run([str(PYTHON), "-m", "panna.check", *more], cwd=HERE, env=settings()).returncode


def check_until_the_key_works() -> int:
    while True:
        if not settings().get("SARVAM_API_KEY"):
            ask_for_key()
        result = check()
        if result != BAD_KEY:
            break
        if "SARVAM_API_KEY" in os.environ:
            sys.exit("That key came from SARVAM_API_KEY in this terminal. Unset it, or set the right one.")
        ask_for_key()
    if result == 0:
        CHECKED.touch()
    return result


def free_port(first: int) -> int:
    for port in range(first, first + 20):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)):
                return port
    sys.exit(f"Ports {first} to {first + 19} are all in use. Set PORT to a free one.")


def open_when_ready(address: str) -> None:
    here = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a proxy cannot reach this computer
    for _ in range(100):
        try:
            here.open(f"{address}/api/health", timeout=1)
        except OSError:
            time.sleep(0.2)
        else:
            print(f"\nPanna is open at {address}\nUse Chrome, and allow the microphone. Press Ctrl+C here to stop.\n")
            webbrowser.open(address)
            return


def serve(env: dict[str, str]) -> int:
    port = free_port(int(env.get("PORT", "8000")))
    threading.Thread(target=open_when_ready, args=(f"http://localhost:{port}",), daemon=True).start()
    return subprocess.run([str(PYTHON), "-m", "panna"], cwd=HERE, env=env | {"PORT": str(port)}).returncode


def demo() -> int:
    """The stand-in answers, and nothing it says is kept: its beeps must not turn up in the real app."""
    port = free_port(8901)
    stand_in = subprocess.Popen(
        [str(PYTHON), "-m", "mock_sarvam.server"], cwd=HERE, env=dict(os.environ) | {"MOCK_PORT": str(port)}
    )
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
            fake = {"SARVAM_API_KEY": "demo", "SARVAM_BASE_URL": f"http://127.0.0.1:{port}", "PANNA_DATA_DIR": data}
            fake |= {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
            return serve(settings() | fake)
    finally:
        stand_in.terminate()


def main() -> None:
    if sys.version_info < OLDEST:
        newer = newer_python()
        if newer:
            sys.exit(subprocess.run([newer, str(HERE / "start.py"), *sys.argv[1:]]).returncode)
        have = ".".join(map(str, sys.version_info[:2]))
        sys.exit(
            f"Panna needs Python 3.11 or newer, and this is {have}. Get one from https://www.python.org/downloads/\n"
            "(or, on a Mac with Homebrew: brew install python), open a new terminal and run this again.\n"
            "With Docker instead: see README.md."
        )
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what not in ("", "check", "accuracy", "demo"):
        sys.exit(__doc__)
    install()
    if what == "demo":
        sys.exit(demo())
    if what == "check":
        sys.exit(check_until_the_key_works())
    if what == "accuracy":
        if not settings().get("SARVAM_API_KEY"):
            ask_for_key()
        sys.exit(check("--readme", "README.md", "--accuracy", *sys.argv[2:]))
    if not CHECKED.exists() or not settings().get("SARVAM_API_KEY"):
        check_until_the_key_works()
    sys.exit(serve(settings()))


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
