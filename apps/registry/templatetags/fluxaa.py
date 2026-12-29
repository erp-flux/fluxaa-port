from datetime import datetime
from decimal import Decimal, InvalidOperation
from html import unescape

from django import template
from django.template.loader_tags import BLOCK_CONTEXT_KEY
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

from apps.core import designs
from apps.core.dates import parse_datetime
from apps.core.models import pick
from apps.core.roles import role_label
from apps.registry import labels

register = template.Library()

STATE_CLASS = {"COUNTERSIGNED": "done", "TACIT": "tacit", "CONTESTED": "contested", "PENDING": "pending"}
ALERT_CLASS = {"REMINDER": "reminder", "LATE": "late", "ESCALATED": "escalated"}


@register.filter
def daytime(value):
    """A date and time in a list that may run over more than a year: day, month and time, and the year as soon as it is
    not the current one — “05/12 19:19” read in November is taken for next month when it was last December."""
    if not value:
        return ""
    local = timezone.localtime(value) if timezone.is_aware(value) else value
    return formats.date_format(local, "d/m/Y H:i" if local.year != timezone.localdate().year else "d/m H:i")


@register.filter
def role_name(code):
    return role_label(code)


@register.filter
def stop_side(code):
    """SHORE → « la terre »: the side a stop is attributed to, in the language of the reader."""
    return labels.stop_side(code)


@register.filter
def stop_side_paper(code):
    """SHORE → « terre / shore », for a paper printed in the two languages."""
    return labels.stop_side_paper(code)


@register.filter
def decimal_mark(text):
    """« 22.0 » → « 22,0 » for a French reader: a figure prepared as text takes the decimal mark of the language."""
    return text if text is None else str(text).replace(".", formats.get_format("DECIMAL_SEPARATOR"))


@register.filter
def get(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def state_class(state):
    return STATE_CLASS.get(state, "pending")


@register.filter
def state_label(state):
    return {
        "COUNTERSIGNED": _("countersigned"), "TACIT": _("tacit"), "CONTESTED": _("contested"), "PENDING": _("pending"),
    }.get(state, state)


@register.filter
def alert_class(level):
    return ALERT_CLASS.get(level, "")


@register.filter
def alert_label(level):
    return {"REMINDER": _("Due soon"), "LATE": _("Late"), "ESCALATED": _("Escalated")}.get(level, "")


@register.filter
def task_status_class(status):
    return {"DONE": "done", "NA": "na"}.get(status, "pending")


@register.filter
def bilingual(obj, field):
    return pick(getattr(obj, f"{field}_fr", "") or obj.get(f"{field}_fr", ""), getattr(obj, f"{field}_en", "") or obj.get(f"{field}_en", "")) \
        if isinstance(obj, dict) else pick(getattr(obj, f"{field}_fr", ""), getattr(obj, f"{field}_en", ""))


@register.filter
def nature_label(code):
    return {"F": _("Provide a document"), "R": _("Enter data"), "D": _("Decide"), "C": _("Confirm execution"),
            "S": _("Sign")}.get(code, code)


@register.filter
def short_hash(value, length=12):
    return (value or "")[: int(length)]


def _format_value(value, field: dict) -> str:
    """Human rendering of a value entered through a configurable request form."""
    if value is None or value == "":
        return "—"
    ftype = field.get("type", "text")
    if isinstance(value, bool) or ftype == "boolean":
        return _("Yes") if value in (True, "true", "True", "on", "1", 1) else _("No")
    if ftype == "select":
        for option in field.get("options") or []:
            if isinstance(option, dict) and str(option.get("value")) == str(value):
                return pick(option.get("label_fr", ""), option.get("label_en", "")) or str(value)
        return str(value)
    if ftype == "datetime" or (isinstance(value, str) and len(value) >= 16 and value[4:5] == "-" and "T" in value):
        moment = parse_datetime(value) if isinstance(value, str) else value
        if isinstance(moment, datetime):
            if timezone.is_naive(moment):
                moment = timezone.make_aware(moment)
            return formats.date_format(timezone.localtime(moment), "d/m/Y H:i")
    if ftype in ("number", "integer"):
        try:
            return formats.number_format(Decimal(str(value)).normalize(), use_l10n=True, force_grouping=True)
        except (InvalidOperation, ValueError):
            return str(value)
    return str(value)


@register.filter
def request_fields(req):
    """(label, value) pairs of a request's form data, labelled and formatted after the type's form schema."""
    schema = [f for f in (req.type.form_schema or []) if isinstance(f, dict) and f.get("key")]
    by_key = {f["key"]: f for f in schema}
    data = req.data or {}
    keys = [f["key"] for f in schema if f["key"] in data] + [k for k in data if k not in by_key]
    rows = []
    for key in keys:
        field = by_key.get(key, {})
        label = pick(field.get("label_fr", ""), field.get("label_en", "")) or key.replace("_", " ").capitalize()
        rows.append((label, _format_value(data[key], field)))
    return rows


@register.filter
def auth_state(auth):
    """valid / expired / cancelled / upcoming — computed at display time, whatever the scheduler has done."""
    if auth.is_cancelled:
        return "cancelled"
    now = timezone.now()
    if now < auth.valid_from:
        return "upcoming"
    return "valid" if now < auth.valid_until else "expired"


@register.filter
def auth_state_label(state):
    return {"valid": _("valid"), "expired": _("expired"), "cancelled": _("cancelled"),
            "upcoming": _("not yet in force")}.get(state, state)


@register.filter
def auth_state_class(state):
    return {"valid": "done", "expired": "na", "cancelled": "contested", "upcoming": "pending"}.get(state, "pending")


@register.filter
def label_parts(label):
    """Split a frozen actor label "Name — Organisation" into its two parts for display."""
    name, _sep, rest = (label or "").partition(" — ")
    return name, rest


# ---------------------------------------------------------------------------------------------- interface 1.11
# Line icons of the interface: drawn on a 24-unit grid, stroked with the colour of the text around them. They are
# decoration beside a word (aria-hidden): no meaning is carried by an icon alone.
ICONS = {
    "mark": '<path d="M3 15c3 3 6 3 9 0s6-3 9 0M12 3v9M8 7h8"/>',
    "grid": '<path d="M3 12l9-8 9 8M5 10v10h14V10"/>',
    "anchor": '<path d="M3 15c3 3 6 3 9 0s6-3 9 0M12 3v9"/>',
    "ship": '<path d="M3 15c3 3 6 3 9 0s6-3 9 0M5 13l1-5h12l1 5M10 8V5h4v3"/>',
    "port": '<circle cx="12" cy="5" r="2"/><path d="M12 7v14M5 13c0 5 3 8 7 8s7-3 7-8M8 11h8"/>',
    "report": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "shield": '<path d="M12 3l8 4v5c0 5-4 8-8 9-4-1-8-4-8-9V7z"/>',
    "coins": '<rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/>',
    "spark": '<path d="M12 3.5l1.8 5.2 5.2 1.8-5.2 1.8L12 17.5l-1.8-5.2L5 10.5l5.2-1.8zM18.5 16v4M16.5 18h4"/>',
    "cog": '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2.5M12 18v2.5M3.5 12H6M18 12h2.5M6 6l1.8 1.8M16.2 16.2L18 18M6 18l1.8-1.8M16.2 7.8L18 6"/>',
    "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4"/>',
    "check": '<path d="M5 12.8l4.4 4.4L19 7.4"/>',
    "lock": '<rect x="5.5" y="11" width="13" height="9" rx="2"/><path d="M8.5 11V8a3.5 3.5 0 0 1 7 0v3"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "alert": '<path d="M12 4.5l8.5 15h-17zM12 10.5v4M12 17.3v.2"/>',
    "arrow": '<path d="M7.5 16.5l9-9M9.5 7.5h7v7"/>',
    "logout": '<path d="M14 4h5v16h-5M10 8l-4 4 4 4M6 12h9"/>',
    "phone": '<rect x="7" y="3" width="10" height="18" rx="2.2"/><path d="M11 17.8h2"/>',
    "sun": '<circle cx="12" cy="12" r="3.6"/><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6L18 18M6 18l1.4-1.4M16.6 7.4L18 6"/>',
    "moon": '<path d="M19.5 14.2A7.8 7.8 0 0 1 9.8 4.5a7.8 7.8 0 1 0 9.7 9.7z"/>',
    "doc": '<path d="M7 3.5h7l4.5 4.5v12.5H7zM14 3.5V8h4.5"/>',
    "eye": '<path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="M11 12l8.5-8.5M16 7l2.5 2.5M13.5 9.5l2 2"/>',
    "stamp": '<path d="M9 3.5h6v4.5l1.5 4h-9L9 8zM5 12h14v4H5zM5 20h14"/>',
    "chevron": '<path d="M9.5 6l6 6-6 6"/>',
    "vessel": '<path d="M2.5 8.2h11.8l7.2 3.8-7.2 3.8H2.5z" fill="currentColor" stroke="none"/>',
}


ICONS_V1 = {  # the drawings of version 1 that differ (apps/core/designs.py)
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.6"/><rect x="13" y="4" width="7" height="4.6" rx="1.6"/><rect x="13" y="11.6" width="7" height="8.4" rx="1.6"/><rect x="4" y="14" width="7" height="6" rx="1.6"/>',
    "anchor": '<circle cx="12" cy="5.4" r="2.2"/><path d="M12 7.6V21M5 13.5c.5 4.3 3.3 7.5 7 7.5s6.5-3.2 7-7.5M8.5 11.4h7"/>',
    "ship": '<path d="M3 14.5h18l-2.2 5.5H5.2zM7 14.5v-4h10v4M10 10.5V7h4v3.5M12 7V4"/>',
    "port": '<path d="M3.5 20.5h17M6 20.5V9l6-4.5L18 9v11.5M10 20.5v-5h4v5"/>',
    "report": '<path d="M7 3.5h7l4.5 4.5v12.5H7zM14 3.5V8h4.5M10 12.5h5M10 16h5"/>',
    "shield": '<path d="M12 3l7 2.8v5.4c0 4.4-2.9 7.9-7 9.8-4.1-1.9-7-5.4-7-9.8V5.8z"/>',
    "coins": '<rect x="3" y="6.5" width="18" height="11" rx="2"/><circle cx="12" cy="12" r="2.6"/>',
    "bell": '<path d="M6 16.5v-5a6 6 0 0 1 12 0v5l1.6 2.2H4.4zM10 21.2h4"/>',
    "logout": '<path d="M10 4.5H5.5v15H10M14.5 8.5L18 12l-3.5 3.5M18 12H9.5"/>',
}


@register.simple_tag
def icon(name, cls=""):
    """<svg> of a line icon; an unknown name draws nothing."""
    body = ICONS_V1.get(name) if designs.current() == "1" else None
    body = body or ICONS.get(name)
    if body is None:
        return ""
    return format_html('<svg class="ico{}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">{}</svg>',
                       f" {cls}" if cls else "", mark_safe(body))  # noqa: S308 — the drawings above, no input


@register.filter
def until(moment, now=None):
    """The distance from now to a time, in words: « in 6 h », « 1 d 2 h late », « now ». Minutes under one hour,
    hours under one day, then days and hours — the figure a harbour master weighs a deadline with."""
    if not moment:
        return ""
    seconds = (moment - (now or timezone.now())).total_seconds()
    minutes = int(abs(seconds) // 60)
    if minutes < 1:
        return _("now")
    if minutes < 60:
        span = _("%(n)d min") % {"n": minutes}
    elif minutes < 24 * 60:
        span = _("%(n)d h") % {"n": minutes // 60}
    else:
        days, hours = minutes // 1440, (minutes % 1440) // 60
        span = _("%(n)d d") % {"n": days}
        if hours:
            span += " " + _("%(n)d h") % {"n": hours}
    return (_("%(span)s late") if seconds < 0 else _("in %(span)s")) % {"span": span}


@register.filter
def is_past(moment, now=None):
    return bool(moment) and moment < (now or timezone.now())


@register.filter
def title_parts(title):
    """A long title of task in two parts for display: what is to be done, then its precisions — cut at the first
    comma, dash or parenthesis found after the opening words. Nothing is dropped: the two parts say the whole title."""
    text = (title or "").strip()
    cuts = [i for i in (text.find(", ", 12), text.find(" — ", 12), text.find(" (", 12)) if i > 0]
    if not cuts:
        return text, ""
    cut = min(cuts)
    head, tail = text[:cut], text[cut:].lstrip(" ,—")
    if tail.startswith("(") and tail.endswith(")") and tail.count("(") == 1:
        tail = tail[1:-1]
    return head, tail


@register.filter
def unit_parts(label):
    """« Average waiting at anchorage (h) » → the label and its unit, to set the unit beside the figure."""
    text = (label or "").strip()
    if text.endswith(")") and " (" in text:
        head, _sep, unit = text.rpartition(" (")
        if 0 < len(unit) <= 5:
            return head, unit[:-1]
    return text, ""


@register.filter
def initials(name):
    """Two letters for the round badge of a person or of an organisation."""
    words = [w for w in "".join(c if c.isalnum() else " " for c in (name or "")).split()
             if len(w) > 2 or not w.islower()]
    letters = "".join(w[0] for w in words[:2]).upper()
    return letters or "?"


# ---------------------------------------------------------------------------------------------- the trail of a page
# Where a page stands under the main menu: its namespace, or its own name when the namespace holds several entries.
# The words are those of the menu (templates/base.html), so that the trail and the menu never say two things.
_TRAIL_PAGES = {
    "registry:vessel_list": ("Vessels", "registry:vessel_list"), "registry:vessel_detail": ("Vessels", "registry:vessel_list"),
    "registry:board": ("Port", None), "registry:board_occupation": ("Port", None), "registry:berth_occupation": ("Port", None),
    "registry:statistics": ("Reports", "reporting:centre"), "registry:calibration": ("Reports", "reporting:centre"),
    "registry:call_list": ("Calls", "registry:call_list"), "registry:call_create": ("Calls", "registry:call_list"),
    "finance:tariff": ("Port", None),
}
_TRAIL_SPACES = {
    "ais": ("Port", None), "planning": ("Port", None), "terminal": ("Port", None), "reporting": ("Reports", "reporting:centre"),
    "safety": ("Safety", "safety:hub"), "secure": ("Safety", "safety:hub"), "compliance": ("Safety", "safety:hub"),
    "finance": ("Finances", "finance:hub"),
}
_PORT_SIDE = {"CAP", "APO", "DIR", "SUR", "ADM"}


@register.simple_tag(takes_context=True)
def crumbs(context):
    """The trail shown in the bar of a page: the port (or one's own organisation), the entry of the menu, the call when
    the page belongs to one, then the title of the page itself — the one its <title> carries, read from its block."""
    from apps.registry.models import PortCall

    request, user, port = context.get("request"), context.get("user"), context.get("PORT")
    match = getattr(request, "resolver_match", None)
    if match is None or user is None:
        return []
    organization = getattr(user, "organization", None)
    root = port.name if port and (organization is None or _PORT_SIDE & set(user.roles or [])) else getattr(organization, "name", "")
    trail = [{"label": root, "url": reverse("registry:dashboard")}] if root else []
    call = context.get("call")
    call = call if isinstance(call, PortCall) and call.pk else None
    entry = ("Calls", "registry:call_list") if call else _TRAIL_PAGES.get(match.view_name) or _TRAIL_SPACES.get(match.namespace)
    if entry:
        trail.append({"label": _(entry[0]), "url": reverse(entry[1]) if entry[1] else ""})
    blocks = context.render_context.get(BLOCK_CONTEXT_KEY)
    block = blocks.get_block("title") if blocks else None
    title = unescape(" ".join(block.nodelist.render(context).split())) if block else ""
    if call:
        trail.append({"label": call.reference, "url": reverse("registry:call_detail", args=[call.pk])})
        title = "" if match.view_name == "registry:call_detail" else title.replace(f" — {call.reference}", "").replace(f" ({call.reference})", "")
    if title and title != trail[-1]["label"] if trail else title:
        trail.append({"label": title, "url": ""})
    return trail
