"""Following a reader through a page.

Each time the reader pauses, the speech recogniser returns the words it heard.
`Follower` finds where on the page those words belong and gives every page word
a status:

    ok      heard as printed
    close   heard with a small difference (vowel length, aspiration, a nasal)
    free    not judged: numbers, and words in two scripts that are neither alike nor clearly different
    miss    something else was heard in its place
    skip    the reader went past it
    unread  not reached yet

A word can only move up this list. Going back to fix a word is good reading, and
it counts.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .text import Word, compare, consonants, core_of, has_digit, is_indic, same_script

OK, CLOSE, FREE, MISS, SKIP, UNREAD = "ok", "close", "free", "miss", "skip", "unread"
RANK = {UNREAD: 0, SKIP: 1, MISS: 2, FREE: 3, CLOSE: 4, OK: 5}

OK_AT = 0.93
CLOSE_AT = 0.66  # with no hard edit
CLOSE_LONG_AT = 0.85  # with one, which only a long word can reach
CLOSE_LATIN_AT = 0.9  # English comes back as dictionary words, so a small change is another word
OTHER_SCRIPT_AT = 0.6
NOT_THIS_WORD_AT = 0.25  # below this, with two consonants or more in each, it is another word in any script
OTHER_SCRIPT_SCORE = 0.2  # an unmatched word in another script: possible, but a last resort

LOOK_BACK = 30
LOOK_AHEAD = 40

SKIP_COST = 0.5  # a page word nobody said
EXTRA_COST = 0.6  # a heard word that is not on the page
JOIN_COST = 0.06  # two printed words heard as one, or the reverse
FREE_COST = 0.12  # each heard word a number takes up
MAX_FREE_WORDS = 7

# English number words, on their own or inside an Indian language ("नौ zero नौ").
# Other languages have too many forms to list, so there any word can fill a number.
NUMBER_WORDS = set(
    [
        "zero",
        "oh",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "thirteen",
        "fourteen",
        "fifteen",
        "sixteen",
        "seventeen",
        "eighteen",
        "nineteen",
        "twenty",
        "thirty",
        "forty",
        "fifty",
        "sixty",
        "seventy",
        "eighty",
        "ninety",
        "hundred",
        "thousand",
        "lakh",
        "crore",
        "million",
        "billion",
        "and",
        "point",
        "double",
        "triple",
        "percent",
        "rupees",
        "first",
        "second",
        "third",
    ]
)

LONG_PAUSE = 1.2  # seconds before a word that count as a hesitation
DEAD_AIR = 3.0  # silence longer than this is not reading time


@dataclass
class Heard:
    text: str
    start: float | None = None
    end: float | None = None


@dataclass
class Mark:
    status: str = UNREAD
    heard: str = ""
    start: float | None = None
    end: float | None = None

    def to_dict(self) -> dict:
        return {"status": self.status, "heard": self.heard, "start": self.start, "end": self.end}


def judge(printed: str, heard: str) -> tuple[str, float]:
    score, hard = compare(printed, heard)
    if not same_script(printed, heard):
        if score >= OTHER_SCRIPT_AT:
            return OK, score
        return (MISS if score < NOT_THIS_WORD_AT and consonants(printed, heard) >= 2 else FREE), OTHER_SCRIPT_SCORE
    if score >= OK_AT:
        return OK, score
    if not is_indic(printed[0]):
        return (CLOSE if score > CLOSE_LATIN_AT and hard == 0 else MISS), score
    if (score >= CLOSE_AT and hard == 0) or (score >= CLOSE_LONG_AT and hard == 1):
        return CLOSE, score
    return MISS, score


@dataclass
class _Step:
    page: tuple[int, ...]  # indexes into the window
    heard: tuple[int, ...]  # indexes into the heard words
    status: str


def _may_be_number(heard: str) -> bool:
    return has_digit(heard) or is_indic(heard[0]) or heard.lower() in NUMBER_WORDS


def _start_cost(i: int, cursor: int) -> float:
    """What it costs for a stretch to begin at word i when reading had got to `cursor`.

    Going back is nearly free. Jumping ahead costs more, but a skipped line should
    not cost ten times a skipped word.
    """
    if i <= cursor:
        return 0.02 * (cursor - i)
    ahead = i - cursor
    return 0.4 * min(ahead, 3) + 0.1 * max(0, ahead - 3)


def align(window: list[str], heard: list[str], cursor: int) -> list[_Step]:
    """Place `heard` inside `window`; `cursor` is where reading had got to.

    An edit-distance table whose start and end are loose on the page side:
    the stretch may begin a little earlier (re-reading) or later (skipping), and
    whatever follows it on the page is simply not read yet.
    """
    m, n = len(window), len(heard)
    big = float("inf")
    cost = [[big] * (n + 1) for _ in range(m + 1)]
    back: list[list[tuple[int, int, str] | None]] = [[None] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        cost[i][0] = _start_cost(i, cursor)

    def relax(i: int, j: int, value: float, di: int, dj: int, status: str) -> None:
        if value < cost[i][j] - 1e-9:
            cost[i][j] = value
            back[i][j] = (di, dj, status)

    for i in range(m + 1):
        for j in range(n + 1):
            if j:
                relax(i, j, cost[i][j - 1] + EXTRA_COST, 0, 1, "extra")
            if i and j:
                relax(i, j, cost[i - 1][j] + SKIP_COST, 1, 0, SKIP)
                printed, said = window[i - 1], heard[j - 1]
                if has_digit(printed):
                    longest = min(MAX_FREE_WORDS, j, 1 + sum(map(str.isdigit, printed)))
                    for k in range(1, longest + 1):
                        if not _may_be_number(heard[j - k]):
                            break
                        relax(i, j, cost[i - 1][j - k] + FREE_COST * k, 1, k, FREE)
                else:
                    status, score = judge(printed, said)
                    relax(i, j, cost[i - 1][j - 1] + (1.0 - score), 1, 1, status)
                    if j >= 2 and same_script(heard[j - 2], said):
                        status, score = judge(printed, heard[j - 2] + said)
                        if status in (OK, CLOSE):
                            relax(i, j, cost[i - 1][j - 2] + (1.0 - score) + JOIN_COST, 1, 2, status)
                    if i >= 2 and not has_digit(window[i - 2]) and same_script(window[i - 2], printed):
                        status, score = judge(window[i - 2] + printed, said)
                        if status in (OK, CLOSE):
                            relax(i, j, cost[i - 2][j - 1] + (1.0 - score) + JOIN_COST, 2, 1, status)

    i = min(range(m + 1), key=lambda k: (cost[k][n], k))
    j = n
    steps: list[_Step] = []
    while j:
        move = back[i][j]
        di, dj, status = move
        steps.append(_Step(tuple(range(i - di, i)), tuple(range(j - dj, j)), status))
        i, j = i - di, j - dj
    steps.reverse()
    return steps


@dataclass
class Follower:
    words: list[Word]
    marks: list[Mark] = field(default_factory=list)
    cursor: int = 0
    carry: list[Heard] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.marks:
            self.marks = [Mark() for _ in self.words]

    def hear(self, stretch: list[Heard]) -> list[int]:
        """Take the words of one stretch of speech; return the page words that changed."""
        heard = [Heard(core_of(h.text), h.start, h.end) for h in self.carry + stretch]
        heard = [h for h in heard if h.text]
        self.carry = []
        if not heard or not self.words:
            return []

        first = max(0, self.cursor - LOOK_BACK)
        last = min(len(self.words), self.cursor + int(1.5 * len(heard)) + LOOK_AHEAD)
        window = [w.core for w in self.words[first:last]]
        steps = align(window, [h.text for h in heard], self.cursor - first)

        placed = [s for s in steps if s.page and s.heard]
        matched = sum(len(s.heard) for s in placed if s.status in (OK, CLOSE))
        in_numbers = sum(len(s.heard) for s in placed if s.status == FREE and has_digit(window[s.page[0]]))
        enough = matched >= max(1, 0.35 * (len(heard) - in_numbers))
        if in_numbers and matched == 1 and first + placed[0].page[0] != self.cursor:
            enough = False  # a number can soak up any words, so one match elsewhere proves nothing
        if not enough:
            # Not this page. A word or two may be a hard word said alone, so
            # keep it for the next stretch; anything longer was conversation.
            if len(heard) <= 2:
                self.carry = heard
            return []

        changed: list[int] = []
        start_of_match = first + placed[0].page[0]
        end_of_match = first + placed[-1].page[-1]
        for i in range(self.cursor, start_of_match):
            if self._raise(i, self._passed(i)):
                changed.append(i)
        for step in steps:
            for i in step.page:
                i += first
                if not start_of_match <= i <= end_of_match:
                    continue
                if step.status == SKIP:
                    mark = self._passed(i)
                else:
                    said = [heard[k] for k in step.heard]
                    mark = Mark(step.status, " ".join(h.text for h in said), said[0].start, said[-1].end)
                if self._raise(i, mark):
                    changed.append(i)
        self.cursor = max(self.cursor, end_of_match + 1)
        return sorted(set(changed))

    def _passed(self, i: int) -> Mark:
        """Numbers are never judged, even when they seem to have been left out."""
        return Mark(FREE if has_digit(self.words[i].core) else SKIP)

    def _raise(self, i: int, mark: Mark) -> bool:
        if RANK[mark.status] <= RANK[self.marks[i].status]:
            return False
        self.marks[i] = mark
        return True

    # --- the report ---------------------------------------------------------

    def report(self) -> dict:
        reached = self.marks[: self.cursor]
        judged = [m for m in reached if m.status != FREE]
        right = [m for m in judged if m.status in (OK, CLOSE)]
        spoken = [(i, m) for i, m in enumerate(reached) if m.start is not None and m.end is not None]
        spoken.sort(key=lambda pair: pair[1].start)

        seconds, hesitations, previous = 0.0, [], None
        for i, mark in spoken:
            if previous is None:
                seconds += mark.end - mark.start
            else:
                before, last = previous
                gap = mark.start - last.end
                seconds += min(max(gap, 0.0), DEAD_AIR) + (mark.end - mark.start)
                same_sentence = self.words[i].sentence == self.words[before].sentence
                if gap >= LONG_PAUSE and i == before + 1 and same_sentence:
                    hesitations.append(i)
            previous = (i, mark)

        read = sum(m.status in (OK, CLOSE, FREE, MISS) for m in reached)
        minutes = seconds / 60
        return {
            "words": len(self.words),
            "reached": self.cursor,
            "accuracy": round(len(right) / len(judged), 4) if judged else None,
            "seconds": round(seconds, 1),
            "wpm": round(read / minutes) if minutes > 0.05 else None,
            "correct_wpm": round(len(right) / minutes) if minutes > 0.05 else None,
            "look_again": [i for i, m in enumerate(reached) if m.status in (MISS, SKIP)],
            "hesitations": hesitations,
        }

    # --- storage ------------------------------------------------------------

    def dump(self) -> dict:
        return {
            "cursor": self.cursor,
            "marks": [m.to_dict() for m in self.marks],
            "carry": [[h.text, h.start, h.end] for h in self.carry],
        }

    @classmethod
    def load(cls, words: list[Word], data: dict | None) -> Follower:
        if not data:
            return cls(words)
        return cls(
            words,
            [Mark(**m) for m in data["marks"]],
            data["cursor"],
            [Heard(*h) for h in data["carry"]],
        )
