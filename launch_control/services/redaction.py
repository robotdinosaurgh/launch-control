"""Take personal details out of text that the user wants to share (LC-13b, D-056).

It removes what has a fixed form, such as addresses, and the words the user names. It cannot recognise a name, so the
user has to read the result before sharing it."""

import re
import unicodedata

REMOVED = "[removed]"
# The address parts start only where a word does: otherwise a long run of letters would be tried from each letter.
_FORMS = (
    r"(?:https?://|www\.)\S+",
    r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+",  # email
    r"(?<!\w)@\w[\w.-]*",  # a name on a platform
    # A user folder, with the spaces in its name when more of the path follows.
    r"(?<!\w)(?:[a-z]:)?[\\/](?:users|home)[\\/](?:[^\\/\r\n\"<>|:*?]{1,60}(?=[\\/])|[^\s\\/]+)",
    r"(?<!\w)\+\d[\d ()/.-]{6,}\d",  # a phone number with its country code; without one it could be any number
)
_CODE = re.compile(r"(?<!\w)[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*(?!\w)")


def _same(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _whole(word: str) -> str:
    """Ann is not in Planning. Scripts without capitals are often written without spaces, so there it is searched
    for everywhere."""

    def edge(ch: str) -> bool:
        return ch.isdecimal() or ch.lower() != ch.upper()

    body = r"\s+".join(re.escape(part) for part in word.split())
    return (r"(?<!\w)" if edge(word[0]) else "") + body + (r"(?!\w)" if edge(word[-1]) else "")


class Redactor:
    """Call it with each text. `codes` has every tester code in lower case, with what to show instead, or None."""

    def __init__(self, words: list[str], codes: dict[str, str | None]) -> None:
        self.removed = 0
        self._codes = codes
        self._words = sorted(
            {_same(w).strip() for w in words} - {""}, key=lambda w: (-len(w), w)
        )  # Anna Lee before Anna
        self._found: set[str] = set()
        self._each = [(w, re.compile(_whole(w), re.IGNORECASE)) for w in self._words]
        self._all = re.compile("|".join([*_FORMS, *(_whole(w) for w in self._words)]), re.IGNORECASE)

    def _code(self, m: re.Match[str]) -> str:
        code = m[0].lower()
        if code not in self._codes:
            return m[0]
        shown = self._codes[code]
        if shown is None:
            self.removed += 1
        return shown or REMOVED

    def __call__(self, text: str | None) -> str:
        text = _same(text or "")
        self._found.update(w for w, r in self._each if w not in self._found and r.search(text))
        out, end = [], 0
        for m in self._all.finditer(text):  # one pass, so nothing is replaced inside a replacement
            out += [_CODE.sub(self._code, text[end : m.start()]), REMOVED]
            self.removed += 1
            end = m.end()
        out.append(_CODE.sub(self._code, text[end:]))
        return "".join(out)

    def not_found(self) -> list[str]:
        """The words that are in none of the texts: perhaps they are spelled differently there."""
        return sorted(w for w in self._words if w not in self._found)
