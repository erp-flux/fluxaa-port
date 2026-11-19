"""Dates and times typed by people or sent by machines: forms, filters in an address, the API, the AIS streams.

Django's parsers answer None to a text that is not a date, but raise ``ValueError`` for a well-formed text that
names a day or an hour that does not exist (31 February, 25 o'clock). Read through these two functions, both cases
are the same answer — None: the caller ignores the value (a filter) or refuses it with its own message (a form, the
API). A wrong date is the reader's mistake, never a server error (v1.9)."""
from __future__ import annotations

from datetime import date, datetime

from django.utils import dateparse


def parse_date(value) -> date | None:
    """``YYYY-MM-DD`` → the date, or None when the text is not a date that exists."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    try:
        return dateparse.parse_date(value.strip())
    except ValueError:
        return None


def parse_datetime(value) -> datetime | None:
    """An ISO 8601 date and time → the moment (naive or aware, as written), or None when it does not exist."""
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    try:
        return dateparse.parse_datetime(value.strip())
    except ValueError:
        return None
