"""start.py's own reading of .env, which has to agree with what people write there."""

import start


def test_env_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        "\ufeff# a comment\nSARVAM_API_KEY=sk_abc # mine\nexport PANNA_DAILY_LIMIT_RS=200\t# rupees\n"
        "PANNA_TTS_VOICE='a # b'\nPANNA_TTS_MODEL=\nPORT=\"8080\"\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(start, "ENV", env)
    for name in ("SARVAM_API_KEY", "PANNA_DAILY_LIMIT_RS", "PANNA_TTS_VOICE", "PANNA_TTS_MODEL", "PORT"):
        monkeypatch.delenv(name, raising=False)
    found = start.settings()
    assert found["SARVAM_API_KEY"] == "sk_abc" and found["PANNA_DAILY_LIMIT_RS"] == "200"
    assert found["PANNA_TTS_VOICE"] == "a # b" and found["PORT"] == "8080" and "PANNA_TTS_MODEL" not in found


def test_a_new_key_replaces_the_old_and_keeps_the_rest(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("SARVAM_API_KEY=old\nPANNA_DAILY_LIMIT_RS=50\n")
    monkeypatch.setattr(start, "ENV", env)
    monkeypatch.setattr(start, "CHECKED", tmp_path / "checked")
    monkeypatch.setattr(start.getpass, "getpass", lambda _: " 'new' ")
    start.ask_for_key()
    assert env.read_text() == "SARVAM_API_KEY=new\nPANNA_DAILY_LIMIT_RS=50\n"


def test_a_key_survives_however_it_was_pasted():
    for typed in (
        "sk_abc",
        " sk_abc \n",
        "'sk_abc'",
        "SARVAM_API_KEY=sk_abc",
        'export SARVAM_API_KEY="sk_abc"',
        "\x16sk_abc",
    ):
        assert start.clean_key(typed) == "sk_abc", typed
    assert start.clean_key("\x16") == ""  # Ctrl+V in a terminal that does not paste


def test_nothing_pasted_asks_again(tmp_path, monkeypatch):
    typed = iter(["\x16", "मेरी key", "two words", "sk_abc"])
    monkeypatch.setattr(start, "ENV", tmp_path / ".env")
    monkeypatch.setattr(start, "CHECKED", tmp_path / "checked")
    monkeypatch.setattr(start.getpass, "getpass", lambda _: next(typed))
    start.ask_for_key()
    assert (tmp_path / ".env").read_text(encoding="utf-8").startswith("SARVAM_API_KEY=sk_abc\n")
