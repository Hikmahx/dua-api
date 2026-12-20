"""User codes: two initials + 6 random characters, e.g. BG7K3M9A.
The app must use the same USER_CODE_SUFFIX_LENGTH."""
import re
import secrets
import unicodedata
from typing import Callable, Optional

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 31 characters: no 0, O, 1, I, L
USER_CODE_SUFFIX_LENGTH = 6
FALLBACK_INITIALS = "UU"

_VALID = re.compile(rf"^[A-Z]{{2}}[{ALPHABET}]{{{USER_CODE_SUFFIX_LENGTH}}}$")


def _initial(name: Optional[str]) -> Optional[str]:
    """First letter of the name if it is a Latin letter (accents ignored: É -> E)."""
    if not name or not name.strip():
        return None
    first = unicodedata.normalize("NFD", name.strip())[0].upper()
    return first if "A" <= first <= "Z" else None


def initials(first_name: Optional[str], last_name: Optional[str]) -> str:
    a, b = _initial(first_name), _initial(last_name)
    return a + b if a and b else FALLBACK_INITIALS


def generate_user_code(
    first_name: Optional[str],
    last_name: Optional[str],
    random_choice: Callable[[str], str] = secrets.choice,  # cryptographically secure
) -> str:
    suffix = "".join(random_choice(ALPHABET) for _ in range(USER_CODE_SUFFIX_LENGTH))
    return initials(first_name, last_name) + suffix


def normalize_user_code(raw: str) -> str:
    """Case, spaces, hyphens and dashes are ignored."""
    return re.sub(r"[\s\-\u2010-\u2015]", "", raw).upper()


def is_valid_user_code(code: str) -> bool:
    return bool(_VALID.match(code))
