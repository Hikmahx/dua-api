"""
Finds where a dua comes from by looking for its Arabic in the real texts.
No AI is involved, so a reference is never made up: it is found, or there is none.
"""
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).resolve().parents[2] / "data" / "sources"
BOOKS = {  # searched in this order, after the Quran
    "bukhari": "Sahih al-Bukhari",
    "muslim": "Sahih Muslim",
    "abudawud": "Sunan Abi Dawud",
    "tirmidhi": "Jami at-Tirmidhi",
    "nasai": "Sunan an-Nasai",
    "ibnmajah": "Sunan Ibn Majah",
    "malik": "Muwatta Malik",
}
MIN_WORDS = 3  # one or two words appear everywhere
# hadith books are full of short phrases that are not duas ("the Messenger of Allah said", salawat)
MIN_HADITH_WORDS = 5
STRICT_BOOKS = ("Sahih al-Bukhari", "Sahih Muslim")

QURAN_SPELLINGS = ["quran", "quran_uthmani", "quran_indopak"]  # searched in this order

MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u08d3-\u08ff\u0640\u200b-\u200f]")  # vowel signs and the like
NOT_ARABIC = re.compile("[^\u0621-\u064a]+")
SPLIT_ALEF = re.compile(r" ا(?=\s|$)")  # the mushaf file splits some words before their last alef
SAME_LETTER = str.maketrans("أإآٱىةؤئیکہ", "ااااي" + "هوي" + "يكه")  # spellings and keyboards people mix up


def normalize(text: str) -> str:
    """Bare letters and single spaces, so two spellings of the same words match."""
    bare = NOT_ARABIC.sub(" ", MARKS.sub("", text).translate(SAME_LETTER)).strip()
    return SPLIT_ALEF.sub("ا", bare)  # text copied from a mushaf file can carry the split too


def _original_words(text: str, needle: str) -> str:
    """The part of `text`, with its vowel signs, that matched `needle`."""
    bare, positions = "", []
    for index, char in enumerate(text):
        if MARKS.match(char):
            continue
        letter = char.translate(SAME_LETTER)
        if NOT_ARABIC.match(letter):
            if not bare or bare[-1] == " ":
                continue
            letter = " "
        bare += letter
        positions.append(index)
    for split in reversed(list(SPLIT_ALEF.finditer(bare.rstrip()))):  # the same joining normalize() does
        bare = bare[: split.start()] + bare[split.start() + 1 :]
        del positions[split.start()]
    start = f" {bare} ".index(f" {needle} ")
    end = positions[start + len(needle) - 1] + 1
    while end < len(text) and MARKS.match(text[end]):
        end += 1
    return text[positions[start]:end]


def _read(name: str) -> dict:
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


@lru_cache
def _quran(spelling: str) -> list:
    """One entry per surah: its text, and where each ayah starts in the normalized text."""
    surahs = {}
    bismillah = None
    for verse in _read(spelling)["quran"]:
        surah, ayah, text = verse["chapter"], verse["verse"], verse["text"]
        text = SPLIT_ALEF.sub("ا", text)
        bismillah = bismillah or text  # 1:1
        if ayah == 1 and surah != 1:
            text = text.removeprefix(bismillah).strip()  # this edition puts it in front
        surahs.setdefault(surah, []).append((ayah, text))

    result = []
    for surah, verses in surahs.items():
        starts, bare = [], ""
        for ayah, text in verses:
            starts.append((len(bare) + 1, ayah))
            bare += " " + normalize(text)
        result.append((surah, " ".join(text for _, text in verses), bare + " ", starts))
    return result


@lru_cache
def _hadiths() -> list:
    result = []
    for book, title in BOOKS.items():
        for hadith in _read(book)["hadiths"]:
            # arabicnumber is the numbering people quote. Muslim's looks like "3033.02"
            number = int(float(hadith.get("arabicnumber") or hadith["hadithnumber"]))
            result.append((f"{title} {number}", hadith["text"], f" {normalize(hadith['text'])} "))
    return result


def _search_quran(needle: str) -> Optional[dict]:
    for spelling in QURAN_SPELLINGS:
        for surah, text, bare, starts in _quran(spelling):
            at = bare.find(f" {needle} ")
            if at == -1:
                continue
            at += 1
            first = [ayah for start, ayah in starts if start <= at][-1]
            last = [ayah for start, ayah in starts if start <= at + len(needle) - 1][-1]
            reference = f"{surah}:{first}" if first == last else f"{surah}:{first}-{last}"
            return {"source": "quran", "reference": reference, "arabic_text": _original_words(text, needle)}
    return None


def find_reference(arabic_text: str, strict: bool = False) -> Optional[dict]:
    """
    {source, reference, arabic_text as the source writes it}, or None.
    strict: of the hadith books, only Bukhari and Muslim.
    """
    needle = normalize(arabic_text)
    if len(needle.split()) < MIN_WORDS:
        return None
    try:
        found = _search_quran(needle)
        if found or len(needle.split()) < MIN_HADITH_WORDS:
            return found
        for reference, text, bare in _hadiths():
            if strict and not reference.startswith(STRICT_BOOKS):
                continue
            if f" {needle} " in bare:
                return {"source": "hadith", "reference": reference, "arabic_text": _original_words(text, needle)}
    except FileNotFoundError:
        logger.warning("Source texts are missing: run python scripts/download_sources.py")
    return None
