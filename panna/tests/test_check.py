import asyncio
import dataclasses
from datetime import date
from pathlib import Path

import pytest

from panna.check import (
    TABLE_END,
    TABLE_START,
    Reading,
    accuracy,
    accuracy_table,
    mark,
    put_in_readme,
    smoke,
    with_slips,
)
from panna.config import LANGUAGES
from panna.samples import SAMPLES
from panna.sarvam import Sarvam
from panna.text import split_page


def run(settings, job):
    async def body():
        sarvam = Sarvam(settings)
        try:
            return await job(sarvam)
        finally:
            await sarvam.close()

    return asyncio.run(body())


def ignore(product, rupees):
    pass


@pytest.mark.parametrize("code", LANGUAGES)
def test_every_planted_slip_is_caught_when_hearing_is_perfect(mock, settings, code):
    page = split_page(SAMPLES[code]["text"])
    slips = with_slips(page)
    assert len(slips.swapped) >= 3 and slips.dropped
    mock.next(saaras=page.sentences + slips.sentences)
    assert run(settings, lambda s: mark(s, page, Reading(page.sentences), code, ignore)) == set()
    flagged = run(settings, lambda s: mark(s, page, slips, code, ignore))
    assert flagged == set(slips.swapped + slips.dropped)


def test_accuracy_table(mock, settings):
    page = split_page(SAMPLES["hi-IN"]["text"])
    mock.next(saaras=page.sentences + with_slips(page).sentences)
    rows = run(settings, lambda s: accuracy(s, ["hi-IN"], ignore))
    table = accuracy_table(rows)
    assert "| Hindi |" in table and "False alarms: 0.0%" in table and "Slips caught: 100%" in table


GRADES = [{"recall": [0, 0, 0.1, 0.9]}, {"recall": [0.9, 0.1, 0, 0]}]


def test_smoke_reaches_every_product(mock, settings, capsys):
    mock.next(prism=GRADES)
    assert run(settings, lambda s: smoke(s, ignore, None)) == {}
    out = capsys.readouterr().out
    assert out.count("ok ") == 7 and "All seven" in out
    assert {c["product"] for c in mock.calls()} == {
        "bulbul", "saaras", "dictate", "mayura", "sarvam_105b", "prism", "document_ai",
    }  # fmt: skip


@pytest.mark.parametrize("product", ["bulbul", "saaras", "sarvam_105b", "document_ai", "mayura", "dictate"])
def test_one_product_down_does_not_hide_the_others(mock, settings, capsys, product):
    mock.next(prism=GRADES, **{product: [{"status": 400}] * 3})
    assert list(run(settings, lambda s: smoke(s, ignore, None)).values()) == ["sarvam_refused"]
    out = capsys.readouterr().out
    assert (
        sum(line.startswith("ok ") for line in out.splitlines()) == 6
        and "Without it:" in out
        and "lined up by a test" in out
    )


def test_a_wrong_key_stops_at_once(mock, settings, capsys):
    wrong = dataclasses.replace(settings, api_key="wrong")
    assert run(wrong, lambda s: smoke(s, ignore, None)) == {"Bulbul": "not_allowed", "Saaras": "bad_key"}
    assert len(mock.calls()) == 2 and "did not accept this key" in capsys.readouterr().out


def test_the_table_goes_into_the_readme_and_can_be_replaced(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("before\n<!-- accuracy -->\nold\n<!-- /accuracy -->\nafter\n")
    assert put_in_readme(readme, "| one |", date(2026, 12, 27)) and put_in_readme(readme, "| two |", date(2026, 12, 28))
    text = readme.read_text()
    assert text.startswith("before\n") and text.endswith("after\n") and "| two |" in text and "28 December 2026" in text
    assert "old" not in text and "| one |" not in text
    readme.write_text("no marks")
    assert not put_in_readme(readme, "| x |", date(2026, 12, 27))


def test_this_readme_has_a_place_for_the_table():
    text = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    assert 0 < text.find(TABLE_START) < text.find(TABLE_END)


@pytest.mark.parametrize("product,name", [("prism", "Sarvam Prism"), ("bulbul", "Bulbul")])
def test_a_403_from_one_product_is_not_the_key(mock, settings, capsys, product, name):
    mock.next(**({"prism": GRADES} | {product: [{"status": 403}]}))
    assert run(settings, lambda s: smoke(s, ignore, None)) == {name: "not_allowed"}
    assert "did not accept" not in capsys.readouterr().out


def test_a_refused_voice_is_mentioned(mock, settings, capsys):
    mock.next(bulbul=[{"status": 400}])
    assert run(settings, lambda s: smoke(s, ignore, None)) == {}
    assert "roopa_hi_narration was refused" in capsys.readouterr().out
