import time

import pytest

from panna.align import CLOSE, FREE, MISS, OK, SKIP, UNREAD, Follower, Heard, judge
from panna.text import clean_parsed, similarity, split_page

HINDI = "रविवार की सुबह मीरा पुरानी किताबों की दुकान में गई। वहाँ एक कोने में धूल से ढकी एक नीली किताब रखी थी। उसने किताब उठाई और पहला पन्ना खोला।"


def said(text, start=0.0, each=0.4):
    return [Heard(w, start + k * each, start + k * each + 0.35) for k, w in enumerate(text.split())]


def statuses(f):
    return [m.status for m in f.marks]


@pytest.mark.parametrize(
    "a,b",
    [
        ("हिन्दी", "हिंदी"),
        ("सम्बन्ध", "संबंध"),
        ("पढ़ना", "पढना"),
        ("चाँद", "चांद"),
        ("ਪੰਜਾਬ", "ਪਂਜਾਬ"),
        ("അവൻ", "അവന്"),
        ("हठात्", "हठात"),
        ("color", "Color"),
    ],
)
def test_spelling_variants_are_the_same_word(a, b):
    assert similarity(a, b) == 1.0


@pytest.mark.parametrize(
    "printed,heard,status",
    [
        ("किताब", "किताब", OK),
        ("दिन", "दीन", CLOSE),
        ("खाना", "काना", CLOSE),
        ("है", "हैं", CLOSE),
        ("का", "की", MISS),
        ("समाधान", "संविधान", MISS),
        ("நூலகம்", "நூலகம்", OK),
        ("పుస్తకం", "పుస్తకం", OK),
        ("ಪುಸ್ತಕ", "ಮನೆ", MISS),
        ("library", "liberty", MISS),
        ("school", "स्कूल", OK),
        ("स्कूल", "school", OK),
        ("Netflix", "कल", MISS),  # another script, and nothing alike
        ("window-ରେ", "ୱିଣ୍ଡୋରେ", OK),  # an English word with an Odia ending
        ("window-ରେ", "ପାଣିରେ", FREE),
        ("ਉਨ੍ਹਾਂ", "ਉਹਨਾਂ", CLOSE),
        ("দেখলো", "দেখল", OK),
        ("யாரு", "யார்", OK),
        ("यह", "ये", OK),
        ("strong", "राहिले", MISS),
    ],
)
def test_judge(printed, heard, status):
    assert judge(printed, heard)[0] == status


def test_perfect_reading():
    page = split_page(HINDI)
    f = Follower(page.words)
    f.hear(said(HINDI))
    assert set(statuses(f)) == {OK}
    assert f.report()["accuracy"] == 1.0
    assert f.report()["look_again"] == []


def test_words_arrive_in_stretches():
    page = split_page(HINDI)
    f = Follower(page.words)
    words = HINDI.split()
    for k in range(0, len(words), 7):
        f.hear(said(" ".join(words[k : k + 7]), start=k * 0.4))
    assert set(statuses(f)) == {OK}
    assert f.cursor == len(page.words)


def test_unread_tail_is_not_a_mistake():
    f = Follower(split_page(HINDI).words)
    f.hear(said("रविवार की सुबह मीरा"))
    assert statuses(f)[:4] == [OK] * 4
    assert set(statuses(f)[4:]) == {UNREAD}


def test_misread_and_skipped_words():
    f = Follower(split_page(HINDI).words)
    f.hear(said("रविवार की शाम मीरा पुरानी की दुकान में गई"))
    marks = statuses(f)
    assert marks[2] == MISS and f.marks[2].heard == "शाम"
    assert marks[5] == SKIP
    assert marks.count(OK) == 8


def test_going_back_to_fix_a_word_counts():
    f = Follower(split_page(HINDI).words)
    f.hear(said("रविवार की शाम मीरा"))
    assert statuses(f)[2] == MISS
    f.hear(said("सुबह मीरा पुरानी किताबों की", start=3))
    assert statuses(f)[:7] == [OK] * 7


def test_a_later_slip_does_not_undo_a_word_already_read():
    f = Follower(split_page(HINDI).words)
    f.hear(said("रविवार की सुबह मीरा पुरानी"))
    f.hear(said("शाम मीरा पुरानी किताबों की", start=3))
    assert statuses(f)[2] == OK


def test_skipping_a_line_marks_it():
    page = split_page(HINDI)
    f = Follower(page.words)
    f.hear(said(page.sentences[0]))
    f.hear(said(page.sentences[2], start=9))
    skipped = [w.sentence for w, m in zip(page.words, f.marks, strict=True) if m.status == SKIP]
    assert skipped and set(skipped) == {1}


def test_talk_that_is_not_the_page_is_ignored():
    f = Follower(split_page(HINDI).words)
    f.hear(said("रविवार की सुबह"))
    before = statuses(f)
    assert f.hear(said("अरे मम्मी बाद में आता हूँ अभी रुको ना", start=2)) == []
    assert statuses(f) == before


def test_a_hard_word_said_alone_is_kept_for_the_next_stretch():
    f = Follower(split_page("वह बहुत प्रफुल्लित हुआ और घर चला गया।").words)
    f.hear(said("वह बहुत"))
    assert f.hear(said("परफेक्ट", start=2)) == []
    f.hear(said("हुआ और घर", start=4))
    assert statuses(f)[:6] == [OK, OK, MISS, OK, OK, OK]


def test_numbers_are_not_judged():
    f = Follower(split_page("यह बात 1947 की है जब देश आज़ाद हुआ।").words)
    f.hear(said("यह बात उन्नीस सौ सैंतालीस की है जब देश आजाद हुआ"))
    marks = statuses(f)
    assert marks[2] == FREE
    assert marks.count(OK) == 8


def test_joined_and_split_words():
    f = Follower(split_page("इसलिए वह धीरे-धीरे चला और रुक गया").words)
    f.hear(said("इस लिए वह धीरे धीरे चला और रुकगया"))
    assert set(statuses(f)) == {OK}


def test_repeated_words_stay_in_order():
    text = "एक राजा था। एक रानी थी। एक राजा का घर था। एक रानी का घर था।"
    f = Follower(split_page(text).words)
    f.hear(said("एक राजा था"))
    assert f.cursor == 3
    f.hear(said("एक रानी थी", start=2))
    assert f.cursor == 6
    f.hear(said("एक राजा का घर था", start=4))
    assert f.cursor == 11
    assert set(statuses(f)[:11]) == {OK}


def test_pace_and_hesitation():
    f = Follower(split_page("वह बहुत प्रफुल्लित हुआ").words)
    f.hear([Heard("वह", 0, 0.3), Heard("बहुत", 0.4, 0.8), Heard("प्रफुल्लित", 2.6, 3.4), Heard("हुआ", 3.5, 4.0)])
    report = f.report()
    assert report["hesitations"] == [2]
    assert report["seconds"] == 4.0
    assert report["wpm"] == 60


def test_state_survives_storage():
    page = split_page(HINDI)
    f = Follower(page.words)
    f.hear(said("रविवार की शाम मीरा"))
    again = Follower.load(page.words, f.dump())
    again.hear(said("पुरानी किताबों की दुकान", start=5))
    assert again.cursor == 8


def test_long_page_is_fast():
    text = " ".join(HINDI.replace("मीरा", f"मीरा{'क' * (k % 5)}") for k in range(20))
    page = split_page(text)
    f = Follower(page.words)
    started = time.perf_counter()
    words = text.split()
    for k in range(0, len(words), 40):
        f.hear(said(" ".join(words[k : k + 40]), start=k))
    assert f.cursor == len(page.words)
    assert (time.perf_counter() - started) / (len(words) / 40) < 0.6


def test_split_page_keeps_punctuation_and_sentences():
    page = split_page("“चलो,” उसने कहा — अभी!\nनई पंक्ति।")
    assert [w.core for w in page.words] == ["चलो", "उसने", "कहा", "अभी", "नई", "पंक्ति"]
    assert page.words[2].text == "कहा —"
    assert page.sentences == ["“चलो,” उसने कहा — अभी!", "नई पंक्ति।"]
    assert [w.para for w in page.words] == [0, 0, 0, 0, 1, 1]


def test_abbreviations_do_not_end_sentences():
    assert len(split_page("Dr. Rao met J. Bose. They talked.").sentences) == 2


def test_clean_parsed_markdown_and_html():
    md = "# अध्याय एक\n\n![img](data:image/png;base64,AAA)\n\nयह **पहली** पंक्ति है जो काफ़ी लंबी है और अगली पंक्ति तक जाती है\nऔर यहाँ पूरी होती है।\n\n12\n"
    assert clean_parsed(md) == "अध्याय एक\nयह पहली पंक्ति है जो काफ़ी लंबी है और अगली पंक्ति तक जाती है और यहाँ पूरी होती है।"
    assert clean_parsed("<h1>Policy &amp; more</h1><p>One.</p><p>Two.</p>") == "Policy & more\nOne.\nTwo."


def test_verse_keeps_its_lines():
    verse = "पहली छोटी पंक्ति\nदूसरी छोटी पंक्ति\nतीसरी छोटी पंक्ति"
    assert clean_parsed(verse).count("\n") == 2


def test_a_word_left_out_just_before_a_pause():
    f = Follower(split_page("उसने धूल झाड़ी और पहला पन्ना खोला। फिर वह हँसी।").words)
    f.hear(said("उसने धूल झाड़ी और पहला खोला"))
    assert statuses(f)[4:7] == [OK, SKIP, OK]


@pytest.mark.parametrize("seed", range(40))
def test_random_readings(seed):
    """Slips, repeats, fillers and pauses anywhere: nothing read well may end up flagged."""
    import random

    from panna.samples import SAMPLES

    rng = random.Random(seed)
    page = split_page(rng.choice(list(SAMPLES.values()))["text"])
    f = Follower(page.words)
    stream, dropped = [], set()
    i = 0
    while i < len(page.words):
        if rng.random() < 0.05 and i > 0 and i - 1 not in dropped:
            dropped.add(i)
        else:
            stream.append(page.words[i].core)
            if rng.random() < 0.06:
                stream.append(page.words[i].core)  # says it twice
            if rng.random() < 0.04:
                stream.append("हम्म")
        i += 1
    k = 0
    while k < len(stream):
        n = rng.randint(3, 14)
        f.hear(said(" ".join(stream[k : k + n]), start=k * 0.4))
        k += n
    flagged = {i for i, m in enumerate(f.marks) if m.status in (MISS, SKIP, UNREAD)}
    assert len(flagged - dropped) <= 1
    assert len(dropped - flagged) <= 1


@pytest.mark.parametrize("aside", ["wait one second please I am coming", "अरे मम्मी बाद में आता हूँ", "हाँ हाँ ठीक है बाबा रुको"])
@pytest.mark.parametrize("text", [HINDI, "यह बात 1947 की है जब देश आज़ाद हुआ।"])
def test_side_talk_never_moves_the_page(text, aside):
    f = Follower(split_page(text).words)
    f.hear(said(" ".join(w.core for w in f.words[:2])))
    before = (f.cursor, statuses(f))
    f.hear(said(aside, start=5))
    assert (f.cursor, statuses(f)) == before


def test_a_number_between_two_pauses():
    f = Follower(split_page("यह बात 1947 की है जब देश आज़ाद हुआ।").words)
    f.hear(said("यह बात"))
    f.hear(said("उन्नीस सौ सैंतालीस की", start=2))
    f.hear(said("है जब देश आज़ाद हुआ", start=5))
    assert statuses(f) == [OK, OK, FREE, OK, OK, OK, OK, OK, OK]


def test_a_number_left_out_is_not_flagged():
    f = Follower(split_page("यह बात 1947 की है जब देश आज़ाद हुआ।").words)
    f.hear(said("यह बात की है जब देश आज़ाद हुआ"))
    assert f.report()["look_again"] == []


@pytest.mark.parametrize(
    "pair",
    [
        "in on",
        "his has",
        "is as",
        "of if",
        "men man",
        "bad bed",
        "then than",
        "live love",
        "on one",
        "made mad",
        "country county",
    ],
)
def test_small_changes_make_other_words_in_english(pair):
    assert judge(*pair.split())[0] == MISS


@pytest.mark.parametrize("pair", ["colour color", "organise organize", "Meera meera"])
def test_english_spellings(pair):
    assert judge(*pair.split())[0] in (OK, CLOSE)


def test_hyphenated_line_breaks_are_joined():
    assert "किताबों" in clean_parsed(
        "यह एक बहुत लंबी पंक्ति है जिसमें पुरानी और नई कि-\nताबों की बात की गई है, और यह चलती जाती है।"
    )


def test_english_numbers_take_only_number_words():
    f = Follower(split_page("In 1947 the country became free.").words)
    f.hear(said("in nineteen forty seven the country became free"))
    assert statuses(f) == [OK, FREE, OK, OK, OK, OK]


def test_an_english_word_on_an_indian_page_is_not_swallowed_by_its_neighbour():
    f = Follower(split_page("एक paper की नाव आई।").words)
    f.hear(said("एक खिड़की की नाव आई"))
    assert statuses(f) == [OK, MISS, OK, OK, OK]
