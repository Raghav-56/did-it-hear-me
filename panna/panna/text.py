"""Turning a page into words, and words into sounds that can be compared.

The Unicode blocks for Devanagari, Bengali, Gurmukhi, Gujarati, Odia, Tamil,
Telugu, Kannada and Malayalam were all laid out from the same ISCII plan: the
letter "ka" sits at offset 0x15 in every one of them. So a letter's offset
inside its block already says which sound it stands for, and one table can
compare words in nine scripts.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import groupby

INDIC_START, INDIC_END = 0x0900, 0x0D80
GURMUKHI_BLOCK, MALAYALAM_BLOCK, BENGALI_BLOCK = 2, 8, 1
SOUTHERN_BLOCKS = (5, 6, 7, 8)

# Offsets inside an Indic block.
CANDRABINDU, ANUSVARA, VISARGA = 0x01, 0x02, 0x03
NUKTA, VIRAMA = 0x3C, 0x4D
HA = 0x39
NASAL_CONSONANTS = {0x19, 0x1E, 0x23, 0x28, 0x29, 0x2E}

VOWEL_LETTERS = {
    0x05: "a", 0x06: "aa", 0x07: "i", 0x08: "ii", 0x09: "u", 0x0A: "uu",
    0x0B: "ri", 0x0D: "e", 0x0E: "e", 0x0F: "e", 0x10: "ai", 0x11: "o",
    0x12: "o", 0x13: "o", 0x14: "au",
}  # fmt: skip
VOWEL_SIGNS = {
    0x3E: "aa", 0x3F: "i", 0x40: "ii", 0x41: "u", 0x42: "uu", 0x43: "ri",
    0x45: "e", 0x46: "e", 0x47: "e", 0x48: "ai", 0x49: "o", 0x4A: "o",
    0x4B: "o", 0x4C: "au", 0x57: "au",
}  # fmt: skip
CHILLU = {0x7A: 0x23, 0x7B: 0x28, 0x7C: 0x30, 0x7D: 0x32, 0x7E: 0x33, 0x7F: 0x15}

LATIN_VOWELS = set("AEIOU")  # upper case, to keep them apart from the Indic vowels


def _pairs(cost: float, *groups: str) -> dict[tuple[str, str], float]:
    table = {}
    for group in groups:
        names = group.split()
        for x in names:
            for y in names:
                if x != y:
                    table[x, y] = cost
    return table


# How far apart two sounds are when they are not the same. Anything not listed
# here costs 1. Consonants are written as their block offset in hex.
NEAR = {
    **_pairs(0.25, "i ii", "u uu"),
    **_pairs(0.5, "a aa"),
    **_pairs(0.4, "e ai", "o au"),
    **_pairs(0.6, "e i", "o u"),
    # aspirated and plain
    **_pairs(0.4, "15 16", "17 18", "1a 1b", "1c 1d", "1f 20", "21 22", "24 25", "26 27", "2a 2b", "2c 2d"),
    # retroflex and dental
    **_pairs(0.4, "1f 24", "20 25", "21 26", "22 27"),
    # sibilants, nasals, laterals, flaps, v and b
    **_pairs(0.3, "36 37 38", "19 1e 23 28 29", "32 33 34", "30 31"),
    **_pairs(0.4, "2c 35", "21 30", "22 30"),
    **_pairs(0.5, "N 28", "N 2e", "N 23", "28 2e"),
    **_pairs(0.3, "s z"),  # organise and organize
}


@dataclass
class Word:
    i: int
    text: str  # as printed, with its punctuation
    core: str  # the part that is spoken
    sentence: int
    para: int


@dataclass
class Page:
    words: list[Word]
    sentences: list[str]

    def to_dict(self) -> dict:
        return {"words": [asdict(w) for w in self.words], "sentences": self.sentences}


def is_indic(char: str) -> bool:
    return INDIC_START <= ord(char) < INDIC_END


def has_digit(word: str) -> bool:
    return any(c.isdigit() for c in word)


def _is_word_char(c: str) -> bool:
    return unicodedata.category(c)[0] in "LMN" or c in "\u200c\u200d"


def core_of(token: str) -> str:
    """Strip punctuation from both ends, keep what is inside (hyphens, apostrophes)."""
    start, end = 0, len(token)
    while start < end and not _is_word_char(token[start]):
        start += 1
    while end > start and not _is_word_char(token[end - 1]):
        end -= 1
    return token[start:end]


SENTENCE_END = re.compile(r"[।॥.?!…][\"'”’)\]]*$")
ABBREVIATION = re.compile(r"^(?:[A-Za-z]|Mr|Mrs|Ms|Dr|St|डॉ|श्री|प्रो|[\u0900-\u0D7F]{1,2})\.$")


def split_page(text: str) -> Page:
    """Split page text into words that know their sentence and paragraph."""
    words: list[Word] = []
    sentences: list[str] = []
    current: list[str] = []
    glue = ""  # punctuation standing alone, joined to a neighbour

    def close() -> None:
        nonlocal current
        if current:
            sentences.append(" ".join(current))
            current = []

    for p, line in enumerate(x for x in text.split("\n") if x.strip()):
        for token in line.split():
            core = core_of(token)
            if not core:
                if words and words[-1].para == p and current:
                    words[-1].text += " " + token
                    current[-1] += " " + token
                    if SENTENCE_END.search(token):
                        close()
                else:
                    glue += token + " "
                continue
            token, glue = glue + token, ""
            words.append(Word(len(words), token, core, len(sentences), p))
            current.append(token)
            if SENTENCE_END.search(token) and not ABBREVIATION.match(token):
                close()
        close()
    return Page(words, sentences)


# --- sounds -----------------------------------------------------------------


def _indic_units(word: str) -> list[str]:
    """Consonants and vowels in order, with the inherent 'a' written out."""
    offsets: list[int] = []
    block = 0
    for char in word:
        code = ord(char) - INDIC_START
        block, off = divmod(code, 0x80)
        if block == GURMUKHI_BLOCK and off == 0x70:  # tippi is a nasal
            off = ANUSVARA
        elif block == GURMUKHI_BLOCK and off == 0x71:  # addak doubles a sound
            continue
        elif block == MALAYALAM_BLOCK and off in CHILLU:
            offsets += [CHILLU[off], VIRAMA]
            continue
        elif block == BENGALI_BLOCK and off == 0x4E:  # khanda ta
            offsets += [0x24, VIRAMA]
            continue
        if off in (NUKTA, VISARGA):
            continue
        offsets.append(ANUSVARA if off == CANDRABINDU else off)

    # Bengali writes a last "o" or leaves it out: দেখলো, দেখল.
    # So do Tamil, Telugu, Kannada and Malayalam with a last "u": யாரு, யார்.
    last = (0x4B,) if block == BENGALI_BLOCK else (0x41, 0x42) if block in SOUTHERN_BLOCKS else ()
    if len(offsets) > 3 and offsets[-1] in last:
        offsets.pop()

    units: list[str] = []
    n = len(offsets)
    k = 0
    while k < n:
        off = offsets[k]
        after = offsets[k + 1] if k + 1 < n else None
        if off == ANUSVARA:
            units.append("N")
        elif off in VOWEL_LETTERS:
            units.append(VOWEL_LETTERS[off])
        elif off in VOWEL_SIGNS:
            units.append(VOWEL_SIGNS[off])
        elif 0x15 <= off <= 0x39:
            if off in NASAL_CONSONANTS and after == VIRAMA and k + 2 < n and offsets[k + 2] != off:
                units.append("N")  # हिन्दी and हिंदी are the same word
                k += 2
                continue
            if off == HA and k and offsets[k - 1] == VIRAMA and units and units[-1] in ("N", "28", "2e", "32"):
                units.insert(-1, "39")  # ਉਨ੍ਹਾਂ and ਉਹਨਾਂ are the same word
            else:
                units.append(f"{off:x}")
            if after == VIRAMA:
                k += 2
                continue
            if after is not None and after not in VOWEL_SIGNS:
                units.append("a")
        k += 1
    return units


def _latin_units(word: str) -> list[str]:
    plain = unicodedata.normalize("NFD", word.lower())
    letters = [c for c in plain if c.isalpha() and not unicodedata.combining(c)]
    single = [c for k, c in enumerate(letters) if k == 0 or c != letters[k - 1]]
    return [c.upper() if c in "aeiou" else c for c in single]


# Printed one way and said another.
SAID = {"यह": "ये", "वह": "वो"}


@lru_cache(maxsize=20000)
def units(word: str) -> tuple[str, ...]:
    word = unicodedata.normalize("NFC", word)
    word = SAID.get(word, word)
    indic = [c for c in word if is_indic(c)]
    return tuple(_indic_units("".join(indic)) if indic else _latin_units(word))


def _sub_cost(x: str, y: str) -> float:
    if x == y:
        return 0.0
    near = NEAR.get((x, y))
    if near is not None:
        return near
    return 1.0


def _gap_cost(unit: str) -> float:
    if unit in ("a", "N"):
        return 0.3
    if unit == "2f":  # the glide in गये and गए
        return 0.4
    if unit in LATIN_VOWELS:  # colour and color
        return 0.5
    return 1.0


HARD = 0.9  # an edit this costly is a different sound, not a shade of the same one


def _distance(a: tuple[str, ...], b: tuple[str, ...]) -> tuple[float, int]:
    """Edit distance between two sound sequences, and how many edits were hard ones."""

    def add(cell: tuple[float, int], cost: float) -> tuple[float, int]:
        return cell[0] + cost, cell[1] + (cost >= HARD)

    row = [(0.0, 0)]
    for unit in b:
        row.append(add(row[-1], _gap_cost(unit)))
    for x in a:
        previous, row = row, [add(row[0], _gap_cost(x))]
        for j, y in enumerate(b, 1):
            row.append(
                min(
                    add(previous[j - 1], _sub_cost(x, y)),
                    add(previous[j], _gap_cost(x)),
                    add(row[j - 1], _gap_cost(y)),
                )
            )
    return row[-1]


# Rough consonant classes, used only to compare a word printed in one script
# with the same word heard in another ("school" and "स्कूल").
_INDIC_CLASS = {
    **dict.fromkeys(("15", "16"), "k"), **dict.fromkeys(("17", "18"), "g"),
    **dict.fromkeys(("1a", "1b", "1c", "1d"), "j"), **dict.fromkeys(("1f", "20", "24", "25"), "t"),
    **dict.fromkeys(("21", "22", "26", "27"), "d"), **dict.fromkeys(("2a", "2b"), "p"),
    **dict.fromkeys(("2c", "2d", "35"), "b"), **dict.fromkeys(("N", "19", "1e", "23", "28", "29", "2e"), "n"),
    **dict.fromkeys(("30", "31"), "r"), **dict.fromkeys(("32", "33", "34"), "l"),
    **dict.fromkeys(("36", "37", "38"), "s"),
}  # fmt: skip
_LATIN_CLASS = {
    "k": "k", "q": "k", "c": "k", "g": "g", "j": "j", "z": "j", "t": "t", "d": "d", "p": "p", "f": "p",
    "b": "b", "v": "b", "w": "b", "m": "n", "n": "n", "r": "r", "l": "l", "s": "s", "x": "s",
}  # fmt: skip


def _skeleton(word: str) -> str:
    if mixes_scripts(word):  # window-ରେ: each part by its own rules
        return "".join(_skeleton("".join(run)) for _, run in groupby(word, key=is_indic))
    if any(is_indic(c) for c in word):
        classes = [_INDIC_CLASS.get(u, "") for u in units(word)]
    else:
        spelled = "".join(_latin_units(word)).lower()
        for old, new in (("tion", "sn"), ("ch", "j"), ("sh", "s"), ("ph", "p"), ("th", "t"), ("ce", "s"), ("ci", "s")):
            spelled = spelled.replace(old, new)
        classes = [_LATIN_CLASS.get(c, "") for c in spelled]
    return "".join(classes)


def consonants(a: str, b: str) -> int:
    """How many consonants the shorter of two words has, for comparing them across scripts."""
    return min(len(_skeleton(a)), len(_skeleton(b)))


def mixes_scripts(word: str) -> bool:
    return any(map(is_indic, word)) and any(c.isalpha() and not is_indic(c) for c in word)


def same_script(a: str, b: str) -> bool:
    if mixes_scripts(a) or mixes_scripts(b):
        return False
    return any(map(is_indic, a)) == any(map(is_indic, b))


@lru_cache(maxsize=100000)
def compare(a: str, b: str) -> tuple[float, int]:
    """(similarity, hard edits). 1.0 is the same sounds, 0.0 is nothing in common."""
    if same_script(a, b):
        ua, ub = units(a), units(b)
        if not ua or not ub:
            return (1.0, 0) if a == b else (0.0, 9)
        if ua == ub:
            return 1.0, 0
        longest = max(len(ua), len(ub))
        if abs(len(ua) - len(ub)) > 0.7 * longest:
            return 0.0, 9
        cost, hard = _distance(ua, ub)
        return max(0.0, 1.0 - cost / longest), hard
    sa, sb = _skeleton(a), _skeleton(b)
    if not sa or not sb:
        return 0.0, 9
    row = list(range(len(sb) + 1))
    for i, x in enumerate(sa, 1):
        previous, row = row, [i]
        for j, y in enumerate(sb, 1):
            row.append(min(previous[j - 1] + (x != y), previous[j] + 1, row[-1] + 1))
    return max(0.0, 1.0 - row[-1] / max(len(sa), len(sb))), row[-1]


def similarity(a: str, b: str) -> float:
    return compare(a, b)[0]


# --- cleaning what Document AI returns --------------------------------------

_TAG_BREAK = re.compile(r"</?(?:p|div|br|h[1-6]|li|tr|table|ul|ol|blockquote)\b[^>]*>", re.I)


def clean_parsed(markup: str) -> str:
    """Markdown or HTML from Document AI to plain page text."""
    text = re.sub(r"<(style|script)\b.*?</\1>", "", markup, flags=re.S | re.I)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = _TAG_BREAK.sub("\n\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))

    blocks = []
    for block in re.split(r"\n\s*\n", text):
        lines = []
        for line in block.split("\n"):
            line = re.sub(r"^\s*(?:#{1,6}|>|[-*+](?=\s))\s*", "", line)
            line = re.sub(r"(\*\*|__|`)", "", line).replace("|", " ").strip()
            line = re.sub(r"(?<!\w)\*(\S.*?\S|\S)\*(?!\w)", r"\1", line)
            if not line or re.fullmatch(r"[\s\-–—:=_*.]*", line):
                continue
            if re.fullmatch(r"[\W_]*\d{1,4}[\W_]*", line):  # a page number on its own
                continue
            lines.append(line)
        if not lines:
            continue
        lengths = sorted(map(len, lines))
        verse = len(lines) >= 2 and lengths[len(lines) // 2] < 42 and lengths[-1] < 60
        if verse:
            blocks.append("\n".join(lines))
        else:
            joined = lines[0]
            for line in lines[1:]:
                joined = joined[:-1] + line if re.search(r"\S-$", joined) else f"{joined} {line}"
            blocks.append(joined)
    return "\n".join(blocks)
