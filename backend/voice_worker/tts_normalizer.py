"""TTS text normalizer: currency, URLs, spaced phone digits, and brand pronunciation aliases."""

from __future__ import annotations

import re

BRAND_ALIASES = {
    "teloxtech": "Teh-lox-tech",
    "cal.com": "Cal dot com",
    "livekit": "Live Kit",
    "signalwire": "Signal Wire",
}

_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _int_to_words(n: int) -> str:
    if n < 0:
        return "minus " + _int_to_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        rem = n % 10
        return _TENS[n // 10] + (f" {_ONES[rem]}" if rem else "")
    if n < 1000:
        rem = n % 100
        return f"{_ONES[n // 100]} hundred" + (f" {_int_to_words(rem)}" if rem else "")
    if n < 1_000_000:
        rem = n % 1000
        return f"{_int_to_words(n // 1000)} thousand" + (f" {_int_to_words(rem)}" if rem else "")
    return str(n)


def _replace_currency(match: re.Match[str]) -> str:
    raw = match.group(1).replace(",", "")
    if "." in raw:
        dollars_s, cents_s = raw.split(".", 1)
        dollars = int(dollars_s or "0")
        cents = int((cents_s + "00")[:2])
        d_word = "dollar" if dollars == 1 else "dollars"
        if cents == 0:
            return f"{_int_to_words(dollars)} {d_word}"
        c_word = "cent" if cents == 1 else "cents"
        return f"{_int_to_words(dollars)} {d_word} and {_int_to_words(cents)} {c_word}"
    dollars = int(raw)
    return f"{_int_to_words(dollars)} {'dollar' if dollars == 1 else 'dollars'}"


def _replace_url(match: re.Match[str]) -> str:
    url = re.sub(r"^https?://", "", match.group(0), flags=re.IGNORECASE).rstrip("/")
    spoken = url.replace(".", " dot ").replace("/", " slash ").replace("-", " dash ")
    return re.sub(r"\s+", " ", spoken).strip()


def _replace_phone(match: re.Match[str]) -> str:
    digits = re.sub(r"\D+", "", match.group(0))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"{' '.join(_ONES[int(d)] for d in digits[:3])}, {' '.join(_ONES[int(d)] for d in digits[3:6])}, {' '.join(_ONES[int(d)] for d in digits[6:])}"
    return " ".join(_ONES[int(d)] for d in digits)


def normalize_for_tts(text: str) -> str:
    """Normalize currency, URLs, phone numbers, and brand aliases for natural Kokoro/Piper TTS."""
    out = (text or "").strip()
    if not out:
        return ""
    out = re.sub(r"https?://[^\s]+", _replace_url, out, flags=re.IGNORECASE)
    out = re.sub(r"\$(\d[\d,]*(?:\.\d{1,2})?)", _replace_currency, out)
    out = re.sub(r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b|\b03\d{9}\b", _replace_phone, out)
    for key, alias in BRAND_ALIASES.items():
        out = re.sub(rf"\b{re.escape(key)}\b", alias, out, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", out).strip()
