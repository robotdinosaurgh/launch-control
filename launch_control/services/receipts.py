"""Receipts: files attached to an expense (LC-09b, D-044). The rules are in services/attachments.py."""

import sqlite3
from typing import Any

from launch_control.services import attachments

Row = dict[str, Any]
MAX_RECEIPTS = 20  # per expense
RECEIPT = attachments.Holder("expenses", "expense", "receipt", "receipts")


def add(c: sqlite3.Connection, p: str, expense: str, filename: str, data: bytes) -> str:
    return attachments.add(c, RECEIPT, p, expense, filename, data, MAX_RECEIPTS)


def remove(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    return attachments.remove(c, RECEIPT, p, i, rev)[0]


def attach(c: sqlite3.Connection, p: str, expenses: list[Row]) -> list[Row]:
    """Add to each expense the receipts it has, oldest first."""
    found = attachments.listed(c, RECEIPT, p, [e["id"] for e in expenses])
    return [{**e, "receipts": found[e["id"]]} for e in expenses]


def read(c: sqlite3.Connection, p: str, i: str) -> tuple[Row, bytes]:
    return attachments.read(c, RECEIPT, p, i)
