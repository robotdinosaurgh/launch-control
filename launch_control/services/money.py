"""Amounts of money (D-029, D-043): exact decimal text outside, integer minor units in the database.

Every conversion is here, so the UI never does arithmetic on money."""

import re

from launch_control.errors import fail

# ISO 4217 minor units (D-029): currencies that do not use 2 decimal places. Every other
# 3-letter code uses 2. Codes without minor units (precious metals, testing, "no currency") are refused.
CURRENCY_EXPONENTS = {
    **dict.fromkeys("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF".split(), 0),
    **dict.fromkeys("BHD IQD JOD KWD LYD OMR TND".split(), 3),
    **dict.fromkeys("CLF UYW".split(), 4),
}


NO_MINOR_UNITS = frozenset("XAG XAU XBA XBB XBC XBD XDR XPD XPT XSU XTS XUA XXX".split())


# The largest amount that can be entered. Hundreds of thousands of them still add up within SQLite's integers.
MAX_MINOR = 10**13


def exponent(currency: str) -> int:
    return CURRENCY_EXPONENTS.get(currency, 2)


def too_precise(currency: str) -> str:
    return f"{currency} amounts allow at most {exponent(currency)} decimal places"


def to_minor(text: str, currency: str, field: str) -> int:
    """What a user typed, as minor units, exactly: nothing is rounded. Thousands separators are refused, because
    1,250 is 1250 in one place and 1.25 in another."""
    places = exponent(currency)
    found = re.fullmatch(r"([0-9]+)(?:\.([0-9]+))?", text.strip())
    if not found:
        example = "1250.50" if places else "1250"
        fail(f"Enter an amount like {example}, without a sign, currency or thousands separator", field=field)
    decimals = (found[2] or "").rstrip("0")
    if len(decimals) > places:
        fail(too_precise(currency), field=field)
    minor = int(found[1] + decimals.ljust(places, "0"))
    if minor > MAX_MINOR:
        fail(f"This amount is too large (at most {to_text(MAX_MINOR, currency)})", field=field)
    return minor


def to_text(minor: int, currency: str) -> str:
    """Minor units as a plain decimal with all the places of the currency: 125050 USD is 1250.50."""
    places = exponent(currency)
    digits = str(abs(minor)).rjust(places + 1, "0")
    text = f"{digits[:-places]}.{digits[-places:]}" if places else digits
    return ("-" if minor < 0 else "") + text
