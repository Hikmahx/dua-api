from typing import Literal, Optional

from pydantic import Field

from app.schemas.base import CamelModel
from app.schemas.library import LANGUAGES


class GenerateRequest(CamelModel):
    prompt: str = Field(min_length=1, max_length=300)
    language: LANGUAGES = "en"


class DuaDraft(CamelModel):
    """Fills the Add dua form. Only arabic_text is certain: the user fills in whatever is missing."""
    arabic_text: str
    title: Optional[str] = None
    transliteration: Optional[str] = None
    translation: Optional[str] = None
    source: Optional[Literal["quran", "hadith"]] = None
    reference: Optional[str] = None
    info: Optional[str] = None
    tags: list[str] = []
