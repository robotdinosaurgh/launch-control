"""Small value checks shared by several routes."""

import re


from launch_control.errors import fail


def month(v):
    if v and not (isinstance(v, str) and re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", v)):
        fail("Invalid planning month")
    return v or None


def title(v):
    if not isinstance(v, str) or not v.strip() or len(v) > 500:
        fail("Title required (max 500 characters)")
    return v.strip()
