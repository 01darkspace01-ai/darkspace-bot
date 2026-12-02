import json
from functools import lru_cache
from pathlib import Path

LANGS = ("uz", "ru", "en")
DEFAULT_LANG = "ru"
_DIR = Path(__file__).parent / "locales"


@lru_cache
def _load(lang: str) -> dict[str, str]:
    return json.loads((_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def norm_lang(lang: str | None) -> str:
    return lang if lang in LANGS else DEFAULT_LANG


def guess_lang(language_code: str | None) -> str:
    code = (language_code or "").lower()
    if code.startswith("uz"):
        return "uz"
    if code.startswith("ru"):
        return "ru"
    if code.startswith("en"):
        return "en"
    return DEFAULT_LANG


def t(lang: str | None, key: str, **kwargs) -> str:
    lang = norm_lang(lang)
    text = _load(lang).get(key) or _load(DEFAULT_LANG).get(key) or key
    return text.format(**kwargs) if kwargs else text


def money(amount: int | None, lang: str | None) -> str:
    value = f"{int(amount or 0):,}".replace(",", " ")
    return f"{value} {t(lang, 'currency')}"
