"""Typed values and computations of the forms completed on line (v1.10).

A place of a form has a *kind* — text, date and time, date, time, number, duration, choice. What a person types is
read once (``read``) into the form kept in the entry — a moment in UTC, a number with a point, ``h:mm`` — whatever
the keyboard and the language; it is shown again in the input of its kind (``for_input``) and printed the way the
forms print the values of the registry (``show``).

A place may be *computed*: a column from the other cells of its row and of the rows above (the time elapsed between
two moments, the quantity moved since the previous reading, a running total, a rate), the foot of a column from its
rows (sum, average, last value), a field from the tables and the other fields (the total of the delays counted, the
net operating time). The computations are written as small expressions — ``elapsed(start, end)``,
``acc(prev.cumulated, moved)``, ``sub(elapsed(t0, t1), sum(stops.counted))`` — read by this module only: no code of
a form, nothing typed by a person is ever evaluated as a program. They are computed by the server each time the form
is shown, saved or filed; the page asks the server for them as the person types.

In a row, a name is a column of the row; ``prev.name`` is that column in the row before, whatever it holds;
``above.name`` is that column in the nearest row above where it is filled, and ``above.name.other`` the column
*other* of that same row — a log read by two sides has rows where one of them wrote nothing, and the quantity a side
moved is counted since *its* reading before: ``sub(cum, above.cum)`` over ``elapsed(above.cum.at, at)``.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from datetime import timezone as dt_timezone
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from apps.core.numbers import parse_decimal

UTC = dt_timezone.utc


class Unreadable(ValueError):
    """What was typed is not a value of the kind of its place."""


# ------------------------------------------------------------------------------------------------ reading
_ISO_LOCAL = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?$")
_ISO_UTC = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|\+00:?00)$")
_FRENCH = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})\s+(?:à\s+)?(\d{1,2})\s*[:hH]\s*(\d{2})(\s*UTC)?$")
_DATE_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DATE_FR = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_TIME = re.compile(r"^(\d{1,2})\s*[:hH]\s*(\d{2})$")
_DURATION = re.compile(r"^([+\-−]?)\s*(\d+)\s*(?::|h|H)\s*([0-5]?\d)?\s*(?:min|mn|m)?$")
_MINUTES = re.compile(r"^(\d+)\s*(?:min|mn)$")
_NUMBER_HEAD = re.compile(r"^\s*([+\-−]?\d[\d\s  .,']*)")


def _moment(y, mo, d, h, mi, tz) -> datetime:
    try:
        naive = datetime(int(y), int(mo), int(d), int(h), int(mi))
    except ValueError as exc:
        raise Unreadable("date") from exc
    return naive.replace(tzinfo=tz).astimezone(UTC)


def read(kind: str, raw, tz=UTC) -> str:
    """The value typed in a place of this *kind*, in the form the entry keeps; ``""`` when nothing was typed. *tz* is
    the time zone of the port: a moment typed without a zone is a time of the port. Raises ``Unreadable``."""
    text = " ".join(str(raw or "").replace("\r\n", "\n").split()) if kind != "text" else str(raw or "").replace("\r\n", "\n").strip()
    if not text:
        return ""
    if kind == "datetime":
        if m := _ISO_UTC.match(text):
            return _moment(*m.groups(), UTC).strftime("%Y-%m-%dT%H:%MZ")
        if m := _ISO_LOCAL.match(text):
            return _moment(*m.groups(), tz).strftime("%Y-%m-%dT%H:%MZ")
        if m := _FRENCH.match(text):
            d, mo, y, h, mi, utc = m.groups()
            return _moment(y, mo, d, h, mi, UTC if utc else tz).strftime("%Y-%m-%dT%H:%MZ")
        raise Unreadable("datetime")
    if kind == "date":
        m = _DATE_ISO.match(text)
        parts = m.groups() if m else None
        if parts is None and (m := _DATE_FR.match(text)):
            parts = (m.group(3), m.group(2), m.group(1))
        if parts is None:
            raise Unreadable("date")
        try:
            return date(int(parts[0]), int(parts[1]), int(parts[2])).isoformat()
        except ValueError as exc:
            raise Unreadable("date") from exc
    if kind == "time":
        m = _TIME.match(text)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise Unreadable("time")
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    if kind == "number":
        try:
            return format(parse_decimal(text.replace("−", "-")), "f")
        except ValueError as exc:
            raise Unreadable("number") from exc
    if kind == "duration":
        return hm(_duration(text))
    return text


def _duration(text: str) -> timedelta:
    if m := _DURATION.match(text):
        sign, hours, minutes = m.groups()
        delta = timedelta(hours=int(hours), minutes=int(minutes or 0))
        return -delta if sign in ("-", "−") else delta
    if m := _MINUTES.match(text):
        return timedelta(minutes=int(m.group(1)))
    try:  # hours written as a number: 1,5 = 1 h 30
        hours = parse_decimal(text.replace("−", "-").rstrip("hH ").strip())
    except ValueError as exc:
        raise Unreadable("duration") from exc
    return timedelta(minutes=int((hours * 60).quantize(Decimal("1"), rounding=ROUND_HALF_UP)))


def hm(delta: timedelta | None) -> str:
    """Hours and minutes of a duration, as the time sheets write them (h:mm)."""
    if delta is None:
        return ""
    minutes = int(round(delta.total_seconds() / 60))
    sign = "−" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


# ------------------------------------------------------------------------------------------------ typed values
def value_of(kind: str, kept):
    """The value a computation works with, from what the entry keeps for a place of this kind: an aware moment, a
    date, a Decimal, a duration — or None."""
    if kept in (None, ""):
        return None
    if isinstance(kept, (datetime, date, Decimal, timedelta)):
        return _aware(kept)
    if isinstance(kept, (int, float)):
        return Decimal(str(kept))
    text = str(kept)
    try:
        if kind == "datetime":
            return datetime.strptime(read("datetime", text), "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)
        if kind == "date":
            return date.fromisoformat(read("date", text))
        if kind == "number":
            return Decimal(read("number", text))
        if kind == "duration":
            return _duration(text)
    except Unreadable:
        return sniff(text)
    return sniff(text)


def _aware(value):
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def sniff(text):
    """What a text printed by the registry stands for — ``19/11/2026 03:05 UTC`` is a moment, ``1:35`` a duration,
    ``12 500.250 MT`` a number — so that the rows of the registry and the rows a person adds are computed together.
    None when the text is none of these."""
    if text in (None, ""):
        return None
    if isinstance(text, (datetime, date, Decimal, timedelta)):
        return _aware(text)
    if isinstance(text, (int, float)):
        return Decimal(str(text))
    text = str(text).strip()
    if m := _FRENCH.match(text):
        d, mo, y, h, mi, _utc = m.groups()
        try:
            return _moment(y, mo, d, h, mi, UTC)  # the forms print the times of the registry in UTC
        except Unreadable:
            return None
    if _ISO_UTC.match(text) or _ISO_LOCAL.match(text):
        try:
            return datetime.strptime(read("datetime", text), "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)
        except Unreadable:
            return None
    if m := re.match(r"^([+\-−]?)(\d+):([0-5]\d)$", text):
        delta = timedelta(hours=int(m.group(2)), minutes=int(m.group(3)))
        return -delta if m.group(1) in ("-", "−") else delta
    if m := _NUMBER_HEAD.match(text):
        head = m.group(1).strip().rstrip(".,'").replace("−", "-")
        try:
            return parse_decimal(head)
        except ValueError:
            return None
    return None


# ------------------------------------------------------------------------------------------------ showing
def show(kind: str, kept, choices: list | None = None, language: str | None = None, short: bool = False) -> str:
    """A kept value as the forms print it: a moment as ``dd/mm/yyyy hh:mm UTC`` (like the times of the registry) —
    ``dd/mm hh:mm`` in the columns of the logs that write it *short* —, a date as ``dd/mm/yyyy``, a choice by its
    label — both languages on paper, the reader's on the screen."""
    if kept in (None, ""):
        return ""
    if isinstance(kept, datetime):
        moment = _aware(kept).astimezone(UTC)
        return f"{moment:%d/%m %H:%M}" if short else f"{moment:%d/%m/%Y %H:%M} UTC"
    if isinstance(kept, timedelta):
        return hm(kept)
    if isinstance(kept, date):
        return f"{kept:%d/%m/%Y}"
    text = str(kept)
    if kind == "datetime":
        moment = value_of("datetime", text)
        if not isinstance(moment, datetime):
            return text
        return f"{moment:%d/%m %H:%M}" if short else f"{moment:%d/%m/%Y %H:%M} UTC"
    if kind == "date":
        day = value_of("date", text)
        return f"{day:%d/%m/%Y}" if isinstance(day, date) else text
    if kind == "choice" and choices:
        for code, fr, en in choices:
            if code == text:
                if language == "fr":
                    return fr
                if language == "en":
                    return en
                return both(fr, en)
    return text


def both(fr: str, en: str) -> str:
    """A label in the two languages of a paper: ``navire / ship`` — and, when the two begin with the same name (an
    organisation and its role), the name once: ``Dépôt SA — Terminal / Terminal operator``."""
    if fr == en:
        return fr
    head, dash, _role = fr.rpartition(" — ")
    if dash and en.startswith(head + dash):
        return f"{fr} / {en[len(head) + len(dash):]}"
    return f"{fr} / {en}"


def for_input(kind: str, kept, tz=UTC) -> str:
    """A kept value as the input of its kind takes it back: the time of the port for a moment."""
    if kept in (None, ""):
        return ""
    if kind == "datetime":
        moment = value_of("datetime", kept)
        return moment.astimezone(tz).strftime("%Y-%m-%dT%H:%M") if isinstance(moment, datetime) else ""
    if kind == "date":
        day = value_of("date", kept)
        return day.isoformat() if isinstance(day, date) else ""
    return str(kept)


def fmt(result, kind: str = "text", decimals: int | None = None) -> str:
    """The result of a computation as it is written in its place."""
    if result is None:
        return ""
    if isinstance(result, timedelta):
        return hm(result)
    if isinstance(result, datetime):
        return f"{result.astimezone(UTC):%d/%m/%Y %H:%M} UTC"
    if isinstance(result, date):
        return f"{result:%d/%m/%Y}"
    if isinstance(result, Decimal):
        if decimals is None:  # as many decimals as the figures it was computed from, up to three; two for a ratio
            exponent = result.as_tuple().exponent
            natural = -exponent if isinstance(exponent, int) else 0
            decimals = max(natural, 0) if natural <= 3 else 2
        return format(result.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP), "f")
    if isinstance(result, Label):
        return result.both
    return str(result)


class Label:
    """A wording given by a computation (within / outside the limits), in both languages."""

    def __init__(self, code: str, fr: str, en: str):
        self.code, self.fr, self.en = code, fr, en

    @property
    def both(self) -> str:
        return f"{self.fr} / {self.en}"


WITHIN = Label("OK", "conforme", "within limits")
OUTSIDE = Label("OFF", "hors limites", "outside limits")


# ------------------------------------------------------------------------------------------------ expressions
_TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_][\w.]*)|(?P<op>[(),])|'(?P<str>[^']*)')")


@lru_cache(maxsize=512)
def parse(source: str):
    """``elapsed(start, end)`` → ("call", "elapsed", (("name", "start"), ("name", "end"))). Raises ValueError: an
    expression is written by the code of a form, and a wrong one must fail when the form is declared, not on a port."""
    tokens, pos = [], 0
    source = source.strip()
    while pos < len(source):
        m = _TOKEN.match(source, pos)
        if not m:
            raise ValueError(f"unreadable computation: {source!r}")
        pos = m.end()
        if m.group("str") is not None:
            tokens.append(("str", m.group("str")))
            continue
        tokens.append(("num", m.group("num")) if m.group("num") else ("name", m.group("name")) if m.group("name") else ("op", m.group("op")))

    def expr(i: int):
        kind, value = tokens[i]
        if kind == "num":
            return ("num", Decimal(value)), i + 1
        if kind == "str":
            return ("str", value), i + 1
        if kind != "name":
            raise ValueError(f"unreadable computation: {source!r}")
        if i + 1 < len(tokens) and tokens[i + 1] == ("op", "("):
            if value not in FUNCTIONS:
                raise ValueError(f"unknown computation {value!r} in {source!r}")
            args, j = [], i + 2
            if tokens[j] == ("op", ")"):
                return ("call", value, ()), j + 1
            while True:
                arg, j = expr(j)
                args.append(arg)
                if tokens[j] == ("op", ","):
                    j += 1
                    continue
                if tokens[j] == ("op", ")"):
                    return ("call", value, tuple(args)), j + 1
                raise ValueError(f"unreadable computation: {source!r}")
        return ("name", value), i + 1

    try:
        tree, end = expr(0)
    except IndexError as exc:
        raise ValueError(f"unreadable computation: {source!r}") from exc
    if end != len(tokens):
        raise ValueError(f"unreadable computation: {source!r}")
    return tree


def evaluate(source: str, resolve):
    """The value of an expression; *resolve(name)* gives the value of a place (or the list of the values of a column).
    A computation never fails a form: what cannot be computed is left empty."""
    try:
        return _eval(parse(source), resolve)
    except (ArithmeticError, TypeError, ValueError, OverflowError):
        return None


def names(source: str) -> set[str]:
    """The places an expression reads."""
    found: set[str] = set()

    def walk(node):
        if node[0] == "name":
            found.add(node[1])
        elif node[0] == "call":
            for arg in node[2]:
                walk(arg)

    walk(parse(source))
    return found


def _eval(node, resolve):
    if node[0] in ("num", "str"):
        return node[1]
    if node[0] == "name":
        return resolve(node[1])
    return FUNCTIONS[node[1]](*[_eval(arg, resolve) for arg in node[2]])


def _flat(args) -> list:
    out = []
    for arg in args:
        if isinstance(arg, (list, tuple)):
            out.extend(_flat(arg))
        else:
            out.append(arg)
    return out


def _known(args) -> list:
    return [a for a in _flat(args) if a is not None]


def _hours(value):
    if isinstance(value, timedelta):
        return Decimal(str(value.total_seconds())) / Decimal(3600)
    return value


def _elapsed(start, end):
    if not isinstance(start, datetime) or not isinstance(end, datetime) or end < start:
        return None
    return end - start


def _sub(a, b):
    if a is None or b is None:
        return None
    if isinstance(a, datetime) and isinstance(b, datetime):
        return a - b
    if isinstance(a, timedelta) != isinstance(b, timedelta):
        return None
    return a - b


def _add(*args):
    values = _flat(args)
    if not values or any(v is None for v in values):
        return None
    total = values[0]
    for v in values[1:]:
        total = total + v
    return total


def _acc(previous, moved):
    """A running total: what the row before held, plus what this row adds — the first row starts from nothing."""
    if moved is None:
        return None
    return moved if previous is None else previous + moved


def _mul(*args):
    values = _flat(args)
    if not values or any(v is None for v in values):
        return None
    product = Decimal(1)
    for v in values:
        product = product * _hours(v)
    return product


def _div(a, b):
    a, b = _hours(a), _hours(b)
    if a is None or b is None or b == 0:
        return None
    return a / b


def _pct(value, reference):
    difference = _sub(value, reference)
    reference = _hours(reference)
    if difference is None or not reference:
        return None
    return _hours(difference) / reference * 100


def _sum(*args):
    values = _known(args)
    if not values:
        return None
    total = values[0]
    for v in values[1:]:
        total = total + v
    return total


def _avg(*args):
    values = _known(args)
    if not values:
        return None
    if all(isinstance(v, timedelta) for v in values):
        return sum(values, timedelta()) / len(values)
    numbers = [_hours(v) for v in values]
    return sum(numbers, Decimal(0)) / len(numbers)


def _pick(which):
    def pick(*args):
        values = _known(args)
        if not values:
            return None
        return {"min": min, "max": max, "first": lambda v: v[0], "last": lambda v: v[-1]}[which](values)
    return pick


def _sumif(values, keys, wanted):
    """The sum of the values of a column on the rows where another column holds the wanted code — the delays counted
    that are attributable to the shore."""
    if not isinstance(values, (list, tuple)) or not isinstance(keys, (list, tuple)):
        return None
    return _sum([v for v, k in zip(values, keys) if k == wanted])


def _countif(keys, wanted):
    if not isinstance(keys, (list, tuple)):
        return None
    return Decimal(sum(1 for k in keys if k == wanted))


def _tm3(value):
    """A density in t/m³ from what a gauging report writes: 0.8450 (t/m³, kg/l) or 845.0 (kg/m³). Anything else — an
    API gravity, a slip of the keyboard — is not a density a weight may be computed with."""
    if not isinstance(value, Decimal):
        return None
    if Decimal("0.4") <= value <= Decimal("2"):
        return value
    if Decimal("400") <= value <= Decimal("2000"):
        return value / Decimal(1000)
    return None


# The volume correction factor of the petroleum measurement tables (ASTM D1250-80 / API MPMS ch. 11.1, 1980): the
# thermal expansion at 15 °C of a product is α = K0/ρ² + K1/ρ, with K0 and K1 by family of product — the family
# being told by the density at 15 °C itself in table 54B —, and VCF = exp(−α·Δt·(1 + 0.8·α·Δt)), Δt = t − 15.
VCF_TABLES = {
    # table: (lowest density, highest density, ((highest density of the family, K0, K1, A), …))
    "54A": (Decimal("610.5"), Decimal("1075.0"), ((Decimal("1075.0"), Decimal("613.9723"), Decimal("0"), None),)),          # crude oils
    "54B": (Decimal("653.0"), Decimal("1075.0"), ((Decimal("770.0"), Decimal("346.4228"), Decimal("0.4388"), None),         # gasolines
                                                    (Decimal("787.5"), Decimal("2680.3206"), Decimal("0"), Decimal("-0.00336312")),  # transition: α = A + B/ρ²
                                                    (Decimal("838.5"), Decimal("594.5418"), Decimal("0"), None),             # jet fuels, kerosenes
                                                    (Decimal("1075.0"), Decimal("186.9696"), Decimal("0.4862"), None))),     # gas oils, fuel oils
}


def vcf(table, density, temperature):
    """The volume correction factor to 15 °C of table 54A (crude oils) or 54B (refined products) for a density at
    15 °C — 0.8332 t/m³ or 833.2 kg/m³ — and an observed temperature in °C, as the standard computes it: the density
    taken to the nearest 0.5 kg/m³, the temperature to the nearest 0.05 °C, α to seven decimals, the factor to four —
    the figures of the printed tables. Nothing when no table is named, and nothing outside the densities and the
    temperatures the tables cover: a correction factor is never supposed."""
    spec = VCF_TABLES.get(str(table or "").strip().upper())
    rho = _tm3(density)
    if spec is None or rho is None or not isinstance(temperature, Decimal):
        return None
    lowest, highest, families = spec
    rho = ((rho * 2000).quantize(Decimal(1), rounding=ROUND_HALF_UP)) / 2
    t = ((temperature * 20).quantize(Decimal(1), rounding=ROUND_HALF_UP)) / 20
    hottest = Decimal("95") if rho <= Decimal("778.5") else Decimal("125") if rho <= Decimal("824.0") else Decimal("150")
    if not (lowest <= rho <= highest) or not (Decimal("-18") <= t <= hottest):
        return None
    _top, k0, k1, a = next(f for f in families if rho <= f[0])
    alpha = (a + k0 / (rho * rho)) if a is not None else (k0 / (rho * rho) + k1 / rho)
    alpha = alpha.quantize(Decimal("0.0000001"), rounding=ROUND_HALF_UP)
    dt = t - Decimal("15")
    exponent = -alpha * dt * (1 + Decimal("0.8") * alpha * dt)
    return exponent.exp().quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _after(moment, duration):
    """The moment a duration later — a number of hours, or a duration: after(last reading, remaining ÷ rate) is an
    estimated completion. Nothing for a duration that runs backwards."""
    if not isinstance(moment, datetime) or duration is None:
        return None
    seconds = duration.total_seconds() if isinstance(duration, timedelta) else float(Decimal(duration) * 3600)
    if seconds < 0 or seconds > 366 * 86400:
        return None
    return (moment + timedelta(seconds=seconds)).replace(second=0, microsecond=0)


def _lastwhere(values, *others):
    """The value of a column on the last row where it and the other columns all hold something:
    lastwhere(readings.at, readings.shore_cum) is the time of the last reading of the shore, whatever the ship wrote
    after it; lastwhere(readings.shore_cum, readings.ship_cum) is what the shore had cumulated at the last reading
    both sides took — the only one where their cumulated quantities are set against each other."""
    if not isinstance(values, (list, tuple)) or not others or not all(isinstance(other, (list, tuple)) for other in others):
        return None
    for row in zip(reversed(values), *(reversed(other) for other in others), strict=False):
        if all(cell is not None for cell in row):
            return row[0]
    return None


def _ifsame(a, b, value):
    """The value, unless two things are both known and differ — each side of a log had a reading before, and not on
    the same row: quantities that plainly cover different periods are not set against each other. A side with no
    reading before declares its quantity for the hour: it is compared."""
    return value if a is None or b is None or a == b else None


def _within(value, low, high):
    """Within the limits given (either may be missing); nothing to say without a value or without a limit."""
    value, low, high = _hours(value), _hours(low), _hours(high)
    if value is None or (low is None and high is None):
        return None
    return WITHIN if (low is None or value >= low) and (high is None or value <= high) else OUTSIDE


FUNCTIONS = {
    "elapsed": _elapsed,                       # elapsed(start, end): the time between two moments
    "hours": _hours,                           # hours(duration): a duration as a number of hours
    "sub": _sub, "add": _add, "mul": _mul, "div": _div,
    "acc": _acc,                               # acc(prev.total, moved): running total
    "pct": _pct,                               # pct(value, reference): (value − reference) ÷ reference × 100
    "abs": lambda v: None if v is None else abs(v),
    "neg": lambda v: None if v is None else -v,
    "ifblank": lambda v, other: other if v is None else v,
    "ifsame": _ifsame,                         # ifsame(above.a.at, above.b.at, value): nothing when both read before, apart
    "sum": _sum, "avg": _avg, "min": _pick("min"), "max": _pick("max"), "first": _pick("first"), "last": _pick("last"),
    "count": lambda *args: Decimal(len(_known(args))) if _known(args) else None,
    "sumif": _sumif, "countif": _countif,      # sumif(stops.counted, stops.side, 'SHORE')
    "within": _within,                         # within(value, minimum, maximum)
    "tm3": lambda v: _tm3(v),                  # tm3(density): a density as t/m³ — 0.845 or 845 kg/m³; never an API gravity
    "vcf": lambda table, density, temperature: vcf(table, density, temperature),  # vcf('54B', density, temperature)
    "after": _after,                           # after(moment, hours): the moment that much later
    "lastwhere": _lastwhere,                   # lastwhere(readings.shore_cum, readings.ship_cum): at the last reading of both
}
TOTALS = ("sum", "avg", "min", "max", "first", "last", "count")
