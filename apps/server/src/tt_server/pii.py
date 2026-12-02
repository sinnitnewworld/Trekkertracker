"""Personal-data screen for booking references and labels (TRD T-REG-2, D12).

Heuristic by design: it rejects values that *look like* personal data, and the error tells the partner
which field to fix. False positives are preferred to letting personal data in.
"""
import re

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_PHONE = re.compile(r"(?:\+?\d[\s-]?){10,}")  # 10+ digits, optional + and separators
_AADHAAR = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)
_WORD = re.compile(r"^[A-Z][a-z]{2,}$")
# Words that make a label look like a group description rather than a name.
_GROUP_WORDS = {
    "group", "team", "batch", "morning", "evening", "family", "school", "college", "office", "friends", "club",
    "corporate", "students", "trekkers", "weekend", "day", "night", "camp", "base", "summit", "first", "second",
    "third", "blue", "red", "green", "yellow", "orange", "alpha", "bravo", "charlie", "north", "south", "east",
    "west", "trail", "route", "ridge", "peak",
}


def screen(value: str) -> str | None:
    """Returns a reason if the value looks like personal data, else None."""
    if _EMAIL.search(value):
        return "Looks like an email address"
    if _AADHAAR.search(value):
        return "Looks like an Aadhaar number"
    if _PHONE.search(value):
        return "Looks like a phone number"
    if _PAN.search(value):
        return "Looks like a PAN number"
    words = value.split()
    if len(words) >= 2 and all(_WORD.match(w) for w in words) and not ({w.lower() for w in words} & _GROUP_WORDS):
        return "Looks like a person's name"
    return None
