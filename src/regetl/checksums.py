"""Check-digit validation for ISINs (ISO 6166) and LEIs (ISO 17442)."""
import re

ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
LEI_RE = re.compile(r"^[A-Z0-9]{18}[0-9]{2}$")


def _letters_to_digits(code: str) -> str:
    """A->10, B->11 ... Z->35; digits stay as they are."""
    return "".join(str(int(ch, 36)) for ch in code)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:          # double every second digit from the right
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def is_valid_isin(isin) -> bool:
    if not isinstance(isin, str) or not ISIN_RE.match(isin):
        return False
    return _luhn_ok(_letters_to_digits(isin))


def is_valid_lei(lei) -> bool:
    if not isinstance(lei, str) or not LEI_RE.match(lei):
        return False
    return int(_letters_to_digits(lei)) % 97 == 1     # ISO 7064 MOD 97-10


def isin_check_digit(first11: str) -> str:
    """Return the check digit that makes first11 + digit a valid ISIN."""
    for d in "0123456789":
        if _luhn_ok(_letters_to_digits(first11 + d)):
            return d
    raise ValueError(first11)


def lei_check_digits(first18: str) -> str:
    return f"{98 - int(_letters_to_digits(first18 + '00')) % 97:02d}"
