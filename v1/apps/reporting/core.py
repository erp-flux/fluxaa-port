"""The report centre (v1.9): what a report is, who reads it, over which calls.

A report is a list of sections — figures, tables, paragraphs — computed from the registry for one reader. The same
sections feed the screen, the printable page, the PDF and the spreadsheet, and their fingerprint is printed on each:
a paper can be checked against the run that was kept.

Scope. A report never shows more than the application shows its reader: it is computed from the calls on which the
reader's organisation holds a role — a terminal its own berth, an agency its own vessels; the authorities the port
placed on every call (its default parties) read the whole port. The port administrator reads every declared call, as
on the statistics page. A draft belongs to its agency alone. Nothing of the security space (N4) ever enters a report.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.core.dates import parse_date
from apps.core.models import Berth, Organization
from apps.registry.models import CallStatus, PortCall
from apps.registry.services import rights

MANAGEMENT_ROLES = frozenset({"CAP", "APO", "DIR"})   # read the tables that serve to run the port (delays, cycles)
MIN_GROUP = 5                                          # below this count a median is not shown to a third party


# ---------------------------------------------------------------------------------------------- formatting
def fr() -> bool:
    return not (translation.get_language() or "fr").lower().startswith("en")


def pick(text_fr: str, text_en: str) -> str:
    return text_fr if fr() else text_en


def when(value, *, day: bool = True) -> str:
    """A moment in the port's time zone: 18/11 14:05 — with its year when it is not the current one."""
    if value is None:
        return ""
    local = timezone.localtime(value) if isinstance(value, datetime) else value
    if isinstance(local, datetime):
        if not day:
            return local.strftime("%H:%M")
        return local.strftime("%d/%m %H:%M") if local.year == timezone.localdate().year else local.strftime("%d/%m/%Y %H:%M")
    return local.strftime("%d/%m/%Y")


def day_label(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def hours(delta) -> float | None:
    if delta is None:
        return None
    seconds = delta.total_seconds() if isinstance(delta, timedelta) else float(delta) * 3600
    return round(seconds / 3600, 1)


def num(value, decimals: int = 1):
    """A figure kept as a number (the spreadsheet sums it), rounded for reading."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        value = float(value)
    return round(value, decimals) if decimals else int(round(value))


def median(values) -> float | None:
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    mid = len(values) // 2
    return round(values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2, 1)


def average(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else None


# ---------------------------------------------------------------------------------------------- sections
def plain(value):
    """A cell as plain data (text, number or nothing): what is stored, fingerprinted and written to the files."""
    if value is None or isinstance(value, (str, int, float)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return when(value)
    return str(value)  # translated labels and anything else with a wording


def kpis(title: str, items: list[tuple], note: str = "") -> dict:
    """items: (label, value[, hint])."""
    return {"kind": "kpis", "title": str(title), "note": str(note),
            "kpis": [{"label": str(i[0]), "value": plain(i[1]) if i[1] is not None else "—", "hint": str(i[2]) if len(i) > 2 else ""}
                     for i in items]}


def table(title: str, columns: list, rows: list[list], *, note: str = "", empty: str = "", links: list | None = None,
          total: list | None = None) -> dict:
    """columns: label, or (label, "n") for a figure aligned to the right. links: one URL (or "") per row, for the
    screen only. total: a last line in bold."""
    cols = [{"label": str(c[0]), "num": c[1] == "n"} if isinstance(c, tuple) else {"label": str(c), "num": False} for c in columns]
    clean = [[("" if cell is None else plain(cell)) for cell in row] for row in rows]
    return {"kind": "table", "title": str(title), "columns": cols, "rows": clean, "note": str(note),
            "empty": str(empty or _("Nothing to show for this selection.")), "links": list(links or []),
            "total": [("" if c is None else plain(c)) for c in total] if total else []}


def text(title: str, paragraphs: list[str]) -> dict:
    return {"kind": "text", "title": str(title), "paragraphs": [str(p) for p in paragraphs if p], "note": ""}


# ---------------------------------------------------------------------------------------------- parameters
@dataclass
class Params:
    """What the reader chose. Dates are days of the port; the period includes both of its ends."""

    day: date | None = None
    start: date | None = None
    end: date | None = None
    berth: Berth | None = None
    terminal: Organization | None = None
    agency: Organization | None = None
    cargo: str = ""
    call: PortCall | None = None
    raw: dict = field(default_factory=dict)

    @property
    def start_at(self) -> datetime:
        return timezone.make_aware(datetime.combine(self.start, datetime.min.time()), timezone.get_current_timezone())

    @property
    def end_at(self) -> datetime:
        return timezone.make_aware(datetime.combine(self.end + timedelta(days=1), datetime.min.time()), timezone.get_current_timezone())

    def period_label(self) -> str:
        return pick(f"du {day_label(self.start)} au {day_label(self.end)}", f"from {day_label(self.start)} to {day_label(self.end)}")

    def filters(self) -> list[tuple[str, str]]:
        out = []
        if self.berth is not None:
            out.append((_("Berth"), self.berth.code))
        if self.terminal is not None:
            out.append((_("Terminal"), str(self.terminal)))
        if self.agency is not None:
            out.append((_("Agency"), str(self.agency)))
        if self.cargo:
            from apps.registry.models import CargoKind

            out.append((_("Kind of cargo"), str(CargoKind(self.cargo).label)))
        if self.call is not None:
            out.append((_("Call"), self.call.reference))
        return out

    def stored(self) -> dict:
        """What a subscription or an archive keeps: the choices, never the dates (they follow the schedule)."""
        return {k: v for k, v in (("berth", self.berth.pk if self.berth else None), ("terminal", self.terminal.pk if self.terminal else None),
                                  ("agency", self.agency.pk if self.agency else None), ("cargo", self.cargo or None),
                                  ("call", self.call.pk if self.call else None)) if v}


def parse_params(port, data, *, default_days: int = 30) -> Params:
    """Read the reader's choices from a query string or a stored subscription; anything unknown is ignored."""
    from apps.registry.models import CargoKind

    def get(key):
        value = data.get(key, "") if data is not None else ""
        return str(value).strip() if value not in (None, "") else ""

    today = timezone.localdate()
    day = parse_date(get("day")) if get("day") else None
    start = parse_date(get("from")) if get("from") else None
    end = parse_date(get("to")) if get("to") else None
    if end is None or end > today + timedelta(days=366):
        end = today
    if start is None or start > end:
        start = end - timedelta(days=default_days - 1)
    if (end - start).days > 366 * 3:
        start = end - timedelta(days=366 * 3)
    params = Params(day=day or today, start=start, end=end, raw={k: get(k) for k in ("day", "from", "to", "berth", "terminal", "agency", "cargo", "call")})
    if get("berth").isdigit():
        params.berth = Berth.objects.filter(port=port, pk=int(get("berth"))).first()
    if get("terminal").isdigit():
        params.terminal = Organization.objects.filter(port=port, pk=int(get("terminal"))).first()
    if get("agency").isdigit():
        params.agency = Organization.objects.filter(port=port, pk=int(get("agency"))).first()
    if get("cargo") in CargoKind.values:
        params.cargo = get("cargo")
    if get("call"):
        ref = get("call")
        params.call = PortCall.objects.filter(port=port).filter(pk=int(ref)).first() if ref.isdigit() else \
            PortCall.objects.filter(port=port, reference__iexact=ref).first()
    return params


# ---------------------------------------------------------------------------------------------- scope
def whole_port(actor) -> bool:
    """The port administrator reads every declared call; everyone else the calls of their organisation."""
    user = actor.user
    return bool(user is not None and (user.is_port_admin or user.is_superuser))


def manages_port(actor) -> bool:
    return whole_port(actor) or bool(set(actor.roles) & MANAGEMENT_ROLES)


def calls_in_scope(actor):
    """The calls a reader's reports are computed from (see the module's note). Drafts are left out: a draft is the
    working paper of its agency, not a fact of the port."""
    if actor.user is None:
        return PortCall.objects.none()
    qs = PortCall.objects.filter(port=actor.port).exclude(status=CallStatus.DRAFT)
    if not whole_port(actor):
        qs = qs.filter(pk__in=rights.call_queryset_for_user(actor.user).values("pk"))
    return qs


def apply_filters(qs, params: Params):
    if params.berth is not None:
        qs = qs.filter(berth=params.berth) | qs.filter(berth__isnull=True, requested_berth=params.berth)
    if params.terminal is not None:
        qs = qs.filter(parties__organization=params.terminal, parties__role="TER", parties__revoked_at__isnull=True)
    if params.agency is not None:
        qs = qs.filter(agency=params.agency)
    if params.cargo:
        qs = qs.filter(cargo_kind=params.cargo)
    return qs.distinct()


def scope_note(actor) -> str:
    if whole_port(actor):
        return _("Every declared call of the port (port administrator).")
    return _("The calls on which %(org)s holds a role.") % {"org": actor.org}


# ---------------------------------------------------------------------------------------------- catalogue
@dataclass(frozen=True)
class Spec:
    code: str                      # also the key of the port's reading rights (ReportAccess)
    slug: str                      # the word of its address: /rapports/<slug>/
    title: tuple[str, str]
    purpose: tuple[str, str]
    params: tuple[str, ...]        # what the filter form offers: "day", "period", "berth", "terminal", "agency", "cargo"
    build: object                  # callable(actor, params) -> (subtitle, sections)
    frequency: str = "MONTHLY"     # what a subscription defaults to
    group: str = "port"

    @property
    def label(self) -> str:
        return pick(*self.title)

    @property
    def about(self) -> str:
        return pick(*self.purpose)


CATALOGUE: dict[str, Spec] = {}


def register(spec: Spec) -> Spec:
    CATALOGUE[spec.code] = spec
    return spec


def by_slug(slug: str) -> Spec | None:
    return next((s for s in CATALOGUE.values() if s.slug == slug), None)


def can_read(actor, code: str) -> bool:
    """The port decides who reads each report (Settings › Report access); the port administrator always may."""
    if actor.user is not None and (actor.user.is_port_admin or actor.user.is_superuser):
        return True
    return rights.can_read_report(actor, code)


def readable(actor) -> list[Spec]:
    return [s for s in CATALOGUE.values() if can_read(actor, s.code)]


# ---------------------------------------------------------------------------------------------- a report
def fingerprint(report: dict) -> str:
    material = {k: report[k] for k in ("code", "title", "subtitle", "filters", "sections")}
    return hashlib.sha256(json.dumps(material, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def build(code: str, actor, params: Params) -> dict:
    """Compute a report for a reader. The result is plain data (JSON-ready): it is what gets rendered, exported,
    fingerprinted and — when kept — stored."""
    spec = CATALOGUE[code]
    subtitle, sections = spec.build(actor, params)
    now = timezone.now()
    report = {
        "code": code, "title": spec.label, "subtitle": subtitle,
        "port": {"code": actor.port.code, "name": actor.port.name, "timezone": actor.port.timezone},
        "filters": [{"label": label, "value": value} for label, value in params.filters()],
        "scope": scope_note(actor),
        "generated_at": now.isoformat(), "generated_local": timezone.localtime(now).strftime("%d/%m/%Y %H:%M"),
        "author": actor.label, "sections": sections, "reference": "",
    }
    report["sha256"] = fingerprint(report)
    return report


def paper(port, author: str, *, code: str, title: str, subtitle: str, sections: list, scope: str, filters: list | None = None) -> dict:
    """A paper built outside the catalogue (a pro forma, a port account, a laytime statement) in the shape of a
    report: the same page, the same files, the same fingerprint."""
    now = timezone.now()
    report = {
        "code": code, "title": str(title), "subtitle": str(subtitle),
        "port": {"code": port.code, "name": port.name, "timezone": port.timezone},
        "filters": [{"label": str(label), "value": str(value)} for label, value in (filters or [])], "scope": str(scope),
        "generated_at": now.isoformat(), "generated_local": timezone.localtime(now).strftime("%d/%m/%Y %H:%M"),
        "author": author, "sections": sections, "reference": "",
    }
    report["sha256"] = fingerprint(report)
    return report
