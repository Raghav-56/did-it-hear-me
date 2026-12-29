"""Make the video's narration with Sarvam's Bulbul v3, one clip a line. See RECORD.md.

    python3 record/narrate.py            make the clips that are missing
    python3 record/narrate.py open hi    make these again

Reads no key itself: Panna loads its own from panna/.env, and nothing here prints or saves it.
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PANNA = HERE.parent / "panna"
OUT = HERE / "voice"


async def make(again: list[str]) -> None:
    from panna.config import from_env
    from panna.sarvam import Sarvam

    spent = []
    sarvam = Sarvam(from_env())
    OUT.mkdir(exist_ok=True)
    for line in json.loads((HERE / "lines.json").read_text(encoding="utf-8")):
        file = OUT / f"{line['id']}.mp3"
        if file.exists() and line["id"] not in again:
            continue
        sound = await sarvam._speak(
            line["say"], line["lang"], line.get("pace", 1.0), lambda _, rs: spent.append(rs), False, "bulbul:v3", line["voice"]
        )
        file.write_bytes(sound)
        print(f"{line['id']}: {line['voice']}, {len(sound) // 1024} KB")
    await sarvam.close()
    print(f"Done, about Rs {sum(spent):.2f}.")


if __name__ == "__main__":
    sys.path.insert(0, str(PANNA))
    if os.environ.get("PANNA_NARRATE") != "1":
        import start

        start.install()
        env = start.settings() | {"PANNA_NARRATE": "1"}
        sys.exit(subprocess.run([str(start.PYTHON), str(HERE / "narrate.py"), *sys.argv[1:]], env=env).returncode)
    asyncio.run(make(sys.argv[1:]))
