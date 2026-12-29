"""Settings, all from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    own_name: str
    tts_model: str
    voice: str


V4 = "bulbul:v4-flash"
BACKUP_VOICE = ("bulbul:v3", "ishita")  # speaks all eleven languages

# One voice per language, chosen for narration where the catalogue has one.
LANGUAGES = {
    lang.code: lang
    for lang in (
        Language("hi-IN", "Hindi", "हिन्दी", V4, "roopa_hi_narration"),
        Language("bn-IN", "Bengali", "বাংলা", V4, "roopa_bn_conversational"),
        Language("mr-IN", "Marathi", "मराठी", V4, "ritu_mr_narration"),
        Language("te-IN", "Telugu", "తెలుగు", V4, "kavitha_te_narration"),
        Language("ta-IN", "Tamil", "தமிழ்", V4, "gokul_ta_narration"),
        Language("gu-IN", "Gujarati", "ગુજરાતી", V4, "pooja_gu_conversational"),
        Language("kn-IN", "Kannada", "ಕನ್ನಡ", V4, "suchitra_kn_narration"),
        Language("ml-IN", "Malayalam", "മലയാളം", V4, "nimisha_ml_companion"),
        Language("pa-IN", "Punjabi", "ਪੰਜਾਬੀ", V4, "harpreet_pa_narration"),
        Language("od-IN", "Odia", "ଓଡ଼ିଆ", V4, "debasish_or_narration"),
        Language("en-IN", "English", "English", V4, "simran_en_narration"),
    )
}


@dataclass(frozen=True)
class Settings:
    api_key: str = ""
    base_url: str = "https://api.sarvam.ai"
    data_dir: Path = Path("data")
    stt_model: str = "saaras:v4"
    # Set both to use one text-to-speech model and voice for every language.
    tts_model: str = ""
    tts_voice: str = ""
    chat_model: str = "sarvam-105b"
    decision_model: str = "sarvam-prism"
    translate_model: str = "mayura:v1"
    dictate_model: str = "dictate-v1-2026-11-05"
    # Estimated rupees of Sarvam credit that may be spent in a day.
    daily_limit: float = 100.0
    visitor_limit: float = 25.0
    # SHA-256 of each access code that works, never a code itself. With any set, only people
    # who gave a code can spend credit, and the limit for one visitor no longer applies.
    access_codes: tuple[str, ...] = ()

    @property
    def demo(self) -> bool:
        """True when talking to the bundled stand-in instead of Sarvam."""
        return "sarvam.ai" not in self.base_url

    def voice_for(self, code: str) -> tuple[str, str]:
        lang = LANGUAGES[code]
        if self.tts_model:
            return self.tts_model, self.tts_voice
        return lang.tts_model, lang.voice


def from_env() -> Settings:
    env = os.environ.get
    d = Settings()
    return Settings(
        api_key=env("SARVAM_API_KEY", "").strip(),
        base_url=env("SARVAM_BASE_URL", d.base_url).rstrip("/"),
        data_dir=Path(env("PANNA_DATA_DIR", str(d.data_dir))),
        stt_model=env("PANNA_STT_MODEL", d.stt_model),
        tts_model=env("PANNA_TTS_MODEL", ""),
        tts_voice=env("PANNA_TTS_VOICE", ""),
        chat_model=env("PANNA_CHAT_MODEL", d.chat_model),
        decision_model=env("PANNA_DECISION_MODEL", d.decision_model),
        translate_model=env("PANNA_TRANSLATE_MODEL", d.translate_model),
        dictate_model=env("PANNA_DICTATE_MODEL", d.dictate_model),
        daily_limit=float(env("PANNA_DAILY_LIMIT_RS", d.daily_limit)),
        visitor_limit=float(env("PANNA_VISITOR_LIMIT_RS", d.visitor_limit)),
        access_codes=tuple(filter(None, env("PANNA_ACCESS_CODES_SHA256", "").lower().replace(",", " ").split())),
    )
