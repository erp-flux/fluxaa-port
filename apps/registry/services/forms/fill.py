"""Completing a standard form on line (v1.8), and making it one's own (v1.10).

Fields, tables and boxes are typed on the screen, kept as a draft, submitted (filed into the call as a generated
document, version after version) and signed with the same electronic signature as any document.

What the registry knows is pre-filled. Since 1.10 the issuer of a form shapes its content, within what the port
allows its role (``Policy``): it rewrites, removes or adds the paragraphs of a statement or a mandate; adds rows to
any table — the events of a time sheet, the readings of a pumping log, the tanks of a gauging report — and checks
or tests to any list; adds headings of its own; corrects a value the registry gave (a field, or a cell of a row once
the table is opened to corrections). Nothing of this touches the registry: the filed document shows the corrected
value with what the registry said, marks the rows the issuer added to a table of the registry and the paragraphs
that are its own wording. Places have a kind (date and time, number, duration, choice): the screen offers the
matching input, and the places declared as computations — a time elapsed, a running total, a rate, the foot of a
column — are computed by the server (``calc``), never typed.

Every fillable place has a key derived from what it is — the section's title, the field's label, the row's own
values, the column's title, the rank of an added row — never from its position on the page: when the registry
changes between a draft and its submission (a row added to a table, a request decided), what was typed stays where
it was typed or, if its place is gone, is left out; it never moves to another line.

A draft keeps what the person made of the form, never a copy of what the page gave them: a value of the registry
left as it was filled, a standard paragraph left as it is worded are not kept — the next page shows the registry and
the wording of the day. (From 1.8 to 1.9 every value of the page was kept: once the registry had moved on, the copy
was shown and printed as a correction made by the issuer. The entries of those versions are marked ``EARLIER`` by
the migration ``registry.0027``: nothing tells their corrections from their copies, so where the registry speaks they
restart from it.)"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from ...models import FormEntry, PortCall
from .. import journal
from ..errors import PermissionRefused, RuleViolation, ensure_open
from . import calc, core

MAX_VALUE = 2000
EARLIER = "#earlier"  # the mark of an entry kept by a version before 1.10 (migration registry.0027)
_TIME_INPUT = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
STATES = [("", "☐"), ("YES", "✔"), ("NO", "✘"), ("NA", "n/a")]
SYMBOL = dict(STATES)
SYMBOL_OF_MARK = {"✔": "YES", "✘": "NO", "n/a": "NA"}

# Places a person adds (v1.10): none is shown until asked for (the page stays the form), each "add" brings a few,
# and a section takes no more than the most.
SPARE = {"rows": 0, "pars": 0, "items": 0, "fields": 0}
STEP = {"rows": 3, "pars": 1, "items": 2, "fields": 1}
MOST = {"rows": 80, "pars": 20, "items": 40, "fields": 20}


@dataclass(frozen=True)
class Policy:
    """What the issuer of a form may do to its content, beyond typing in the places left blank (v1.10). Set by the
    port for a form and a role (``FormPolicy``); everything is allowed unless the port says otherwise."""

    texts: bool = True      # rewrite, remove or add paragraphs (statements, mandates, reservations)
    rows: bool = True       # add rows to the tables (events, readings, tanks, lines)
    items: bool = True      # add checks or tests to the lists
    fields: bool = True     # add headings to the sections of fields
    amend: bool = True      # correct a value given by the registry — the document shows both
    templates: bool = True  # keep a completed form as a model and start from a model

    def allows(self, what: str) -> bool:
        return bool(getattr(self, what))


FULL = Policy()
STRICT = Policy(texts=False, rows=False, items=False, fields=False, amend=False, templates=False)
ABILITIES = ("texts", "rows", "items", "fields", "amend", "templates")


def policy_for(port, code: str, roles=()) -> Policy:
    """The abilities of the issuer of this form in this port: the rule written for the form and one of the roles, else
    for the form, else for the role on every form, else for every form; everything allowed when the port wrote none.
    A person holding several issuing roles has what any of them allows."""
    from ...models import FormPolicy

    rules = list(FormPolicy.objects.filter(port=port, form_code__in=[code, ""]))
    if not rules:
        return FULL
    roles = [r for r in roles] or [""]
    found = []
    for role in roles:
        ranked = sorted((r for r in rules if r.role in (role, "")), key=lambda r: (r.form_code == code, r.role == role), reverse=True)
        if not ranked:
            return FULL  # no rule speaks of this role: it may do everything, and so may the person who holds it
        found.append(ranked[0])
    return Policy(**{name: any(getattr(rule, f"allow_{name}") for rule in found) for name in ABILITIES})


def port_tz(call: PortCall):
    try:
        return ZoneInfo(call.port.timezone or "UTC")
    except Exception:  # noqa: BLE001 — an unknown zone name must not break a form
        return calc.UTC


# ------------------------------------------------------------------------------------------------ keys
def _key(prefix: str, *parts) -> str:
    raw = "\x1f".join(str(p) for p in parts)
    return f"{prefix}-{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:12]}"


def _occurrence(seen: dict, name: str) -> int:
    seen[name] = seen.get(name, 0) + 1
    return seen[name]


def _blank(value) -> bool:
    return value is None or str(value).strip() == ""


def _count(values: dict | None, what: str, skey: str) -> int:
    """How many places of this kind the person has asked for in a section (kept with the entry), within the limits."""
    try:
        asked = int((values or {}).get(f"#{what}:{skey}", SPARE[what]))
    except (TypeError, ValueError):
        asked = SPARE[what]
    return max(0, min(asked, MOST[what]))


def _cell_text(value, kind: str, short: bool = False) -> str:
    """A value given by the registry, as the form writes it."""
    if _blank(value):
        return ""
    if isinstance(value, (datetime, timedelta)):
        return calc.show(kind, value, short=short)
    return str(value)


def _given(kind: str, registry, choices: list, open_list, tz, short: bool = False) -> str:
    """What the control of a place posts when the person leaves it as the registry filled it: the text of the
    registry, the code of its choice, its moment at the time of the port — and nothing when the control cannot hold
    what the registry says (a text where a moment is expected, a label that is none of the choices)."""
    if _blank(registry):
        return ""
    if kind == "choice" and not open_list:
        return _choice_code(choices, registry) or ""
    if kind in ("datetime", "date"):
        return calc.for_input(kind, registry, tz)
    text = _cell_text(registry, kind, short)
    if kind == "time":
        return text.strip() if _TIME_INPUT.fullmatch(text.strip()) else ""
    return text


def _choice_code(choices: list, text) -> str | None:
    """The code of a choice from what the registry printed for it (its label in either language, or both)."""
    text = "" if text is None else str(text).strip()
    for code, fr, en in choices or []:
        if text in (code, fr, en, f"{fr} / {en}"):
            return code
    return None


def _same(a, b) -> bool:
    """Two wordings that differ only by their spaces and line ends are the same wording."""
    return " ".join(str(a or "").split()) == " ".join(str(b or "").split())


def keyed(sections: list[dict], values: dict | None = None, policy: Policy = FULL) -> list[dict]:
    """Give every fillable place of the sections its key and lay tables, checklists and texts out as the screen and
    the filing both read them. The registry's own values are kept aside the first time, so the function may be called
    again on the same sections. *values* tells how many rows, paragraphs, checks and headings the person asked to
    add, and which tables are open to corrections; *policy* what the issuer may add or change at all."""
    titles: dict = {}
    for s in sections:
        sid = (s["title"][0], _occurrence(titles, s["title"][0]))
        skey = s["skey"] = _key("s", *sid)
        kind = s["kind"]
        if kind == "fields":
            labels: dict = {}
            for item in s["items"]:
                item.setdefault("registry", item.get("value"))
                item.setdefault("kind", "text")
                item["key"] = _key("f", *sid, item["fr"], _occurrence(labels, item["fr"]))
                # a value of the registry is corrected only where the port lets the issuer do so
                item["locked"] = bool(not _blank(item["registry"]) and not policy.amend and not item.get("calc"))
            s["can_add"] = bool(s.get("addable", True) and policy.fields)
            s["extra"] = [{"n": n, "label_key": _key("f", *sid, "x", n, "label"), "value_key": _key("f", *sid, "x", n, "value"), "label": "", "value": ""}
                          for n in range(_count(values, "fields", skey) if s["can_add"] else 0)]
        elif kind == "table":
            if "registry_rows" not in s:
                s["registry_rows"] = [list(r) for r in s["rows"]]
                s["blank_count"] = len(s["blank"])
            columns = s["columns"] = [core.as_col(c) for c in s["columns"]]
            # whose content the given rows are: the registry's (a table that names its source), else the form's own
            s["registry"] = bool(s.get("source")) if s.get("fed") is None else bool(s["fed"])
            s["can_add"] = bool(s.get("addable", True) and policy.rows)
            s["can_amend"] = bool(policy.amend and s["registry_rows"])
            s["amending"] = bool(s["can_amend"] and (values or {}).get(f"#amend:{skey}") == "1")
            cols: dict = {}
            col_ids = [(c[0], _occurrence(cols, c[0])) for c in columns]
            signatures: dict = {}
            grid = []
            for row in s["registry_rows"]:
                signature = json.dumps([None if _blank(v) else _cell_text(v, columns[ci].kind, columns[ci].short) for ci, v in enumerate(row)], ensure_ascii=False)
                rid = ("r", signature, _occurrence(signatures, signature))
                cells = []
                for ci, v in enumerate(row):
                    col = columns[ci] if ci < len(columns) else core.as_col(("", ""))
                    fixed = not _blank(v)
                    cells.append({"key": "" if fixed or (col.calc and not col.free) else _key("t", *sid, *rid, *col_ids[ci]),
                                  "value": _cell_text(v, col.kind, col.short), "raw": v if fixed else None, "fixed": fixed,
                                  "calc": col.calc if (not fixed or col.always) else "", "kind": col.kind, "col": col,
                                  "amend_key": _key("a", *sid, *rid, *col_ids[ci]) if fixed and s["can_amend"] and not col.calc else "",
                                  "fr": col[0], "en": col[1], "source": "registry"})
                grid.append(cells)
            s["extra_count"] = _count(values, "rows", skey) if s["can_add"] else 0
            s["full"] = s["extra_count"] >= MOST["rows"]
            for bi in range(s["blank_count"] + s["extra_count"]):
                grid.append([{"key": "" if (c.calc and not c.free) else _key("t", *sid, "b", bi, *col_ids[ci]), "value": "", "raw": None, "fixed": False, "calc": c.calc,
                              "kind": c.kind, "col": c, "amend_key": "", "fr": c[0], "en": c[1], "source": "typed", "spare": bi >= s["blank_count"]}
                             for ci, c in enumerate(columns)])
            s["grid"] = grid
        elif kind == "checklist":
            if "registry_items" not in s:
                s["registry_items"] = list(s["items"])
            items: dict = {}
            lines = []
            for item in s["registry_items"]:
                if isinstance(item, dict):
                    fr, en, marks, remark = item["fr"], item["en"], list(item.get("marks") or []), item.get("remark") or ""
                else:
                    fr, en, marks, remark = item[0], item[1], [], ""
                iid = (fr, _occurrence(items, fr))
                cells = []
                for ci, c in enumerate(s["columns"]):
                    state = SYMBOL_OF_MARK.get(marks[ci] if ci < len(marks) else "", "")
                    cells.append({"key": _key("c", *sid, *iid, c[0], ci), "state": state, "fixed": bool(state), "fr": c[0], "en": c[1]})
                lines.append({"fr": fr, "en": en, "cells": cells, "remark_key": _key("c", *sid, *iid, "remark"),
                              "remark": remark, "remark_fixed": bool(remark)})
            s["can_add"] = bool(s.get("addable", True) and policy.items)
            s["extra_count"] = _count(values, "items", skey) if s["can_add"] else 0
            for n in range(s["extra_count"]):
                lines.append({"fr": "", "en": "", "extra": True, "n": n, "fr_key": _key("c", *sid, "x", n, "fr"), "en_key": _key("c", *sid, "x", n, "en"),
                              "cells": [{"key": _key("c", *sid, "x", n, c[0], ci), "state": "", "fixed": False, "fr": c[0], "en": c[1]} for ci, c in enumerate(s["columns"])],
                              "remark_key": _key("c", *sid, "x", n, "remark"), "remark": "", "remark_fixed": False})
            s["lines"] = lines
        elif kind == "text":
            if "standard" not in s:
                s["standard"] = [tuple(p) for p in s["paragraphs"]]
            s["can_edit"] = bool(s.get("editable", True) and policy.texts)
            seen: dict = {}
            blocks = []
            for fr, en in s["standard"]:
                pid = (fr[:240], _occurrence(seen, fr[:240]))
                blocks.append({"std_fr": fr, "std_en": en, "fr": fr, "en": en, "own": False, "extra": False,
                               "fr_key": _key("p", *sid, *pid, "fr") if s["can_edit"] else "", "en_key": _key("p", *sid, *pid, "en") if s["can_edit"] else ""})
            s["extra_count"] = _count(values, "pars", skey) if s["can_edit"] else 0
            for n in range(s["extra_count"]):
                blocks.append({"std_fr": "", "std_en": "", "fr": "", "en": "", "own": False, "extra": True, "n": n,
                               "fr_key": _key("p", *sid, "x", n, "fr"), "en_key": _key("p", *sid, "x", n, "en")})
            s["blocks"] = blocks
    return sections


def _clean(raw) -> str:
    return str(raw).replace("\r\n", "\n").strip()[:MAX_VALUE]


def _places(sections: list[dict], tz=calc.UTC):
    """Every place a person may type in, with what is needed to read it: its key, its kind, its choices, its label —
    and what the page gave it, when it gave something: the value of the registry (``given``, as its control posts
    it), the standard wording of a paragraph (``standard``)."""
    for s in sections:
        if s["kind"] == "fields":
            for item in s["items"]:
                if (not item.get("calc") or item.get("free")) and not item.get("locked"):
                    kind, choices, open_list = item.get("kind", "text"), item.get("choices") or [], item.get("open", False)
                    place = {"key": item["key"], "kind": kind, "choices": choices, "open": open_list, "fr": item["fr"], "en": item["en"], "field": True}
                    # (a place computed when it can be and typed otherwise shows the registry when nothing computes)
                    if not _blank(item.get("registry")):
                        place["given"] = _given(kind, item["registry"], choices, open_list, tz)
                    yield place
            for extra in s.get("extra", []):
                yield {"key": extra["label_key"], "kind": "text", "fr": s["title"][0], "en": s["title"][1]}
                yield {"key": extra["value_key"], "kind": "text", "fr": s["title"][0], "en": s["title"][1]}
        elif s["kind"] == "table":
            for row in s["grid"]:
                for cell in row:
                    key = cell["key"] or (cell.get("amend_key") if s.get("amending") else "")
                    if key:
                        col = cell.get("col")
                        kind, choices, open_list = cell.get("kind", "text"), getattr(col, "choices", []) or [], getattr(col, "open", False)
                        place = {"key": key, "kind": kind, "choices": choices, "open": open_list, "fr": cell["fr"], "en": cell["en"]}
                        if cell["fixed"]:  # a value of the registry (or of the standard form) offered for correction
                            place["given"] = _given(kind, cell["raw"], choices, open_list, tz, getattr(col, "short", False))
                        yield place
        elif s["kind"] == "checklist":
            for line in s["lines"]:
                if line.get("extra"):
                    yield {"key": line["fr_key"], "kind": "text", "fr": s["title"][0], "en": s["title"][1]}
                    yield {"key": line["en_key"], "kind": "text", "fr": s["title"][0], "en": s["title"][1]}
                for cell in line["cells"]:
                    if not cell["fixed"]:
                        yield {"key": cell["key"], "kind": "box", "fr": cell["fr"], "en": cell["en"]}
                if not line["remark_fixed"]:
                    yield {"key": line["remark_key"], "kind": "text", "fr": line["fr"], "en": line["en"]}
        elif s["kind"] == "text":
            for block in s.get("blocks", []):
                for key, standard in ((block["fr_key"], block["std_fr"]), (block["en_key"], block["std_en"])):
                    if key:
                        yield {"key": key, "kind": "text", "fr": s["title"][0], "en": s["title"][1], "standard": standard}


def places(sections: list[dict]):
    """(key, kind) of every place a person may type in: fields, empty cells, boxes and remarks not given by the
    registry and, since 1.10, the rows, checks, headings and paragraphs the issuer adds or rewrites. A computed
    place is not one of them."""
    for place in _places(sections):
        yield place["key"], place["kind"]


UNREADABLE = {
    "datetime": lambda: _("a date and time are expected (dd/mm/yyyy hh:mm)"),
    "date": lambda: _("a date is expected (dd/mm/yyyy)"),
    "time": lambda: _("a time is expected (hh:mm)"),
    "number": lambda: _("a number is expected"),
    "duration": lambda: _("a duration is expected (h:mm)"),
}


def _untouched(place: dict, raw, post) -> bool:
    """Did the person leave this place as the page gave it? A paragraph worded as the form words it; a field that
    holds what the registry said when the page was served (``r_<key>``, posted beside it) or what it says now; a
    cell of the registry opened to corrections and not changed."""
    if "standard" in place:
        return _same(raw, place["standard"])
    text = _clean(raw)
    served = post.get("r_" + place["key"]) if place.get("field") else None
    if served is not None and text == _clean(served):
        return True
    return "given" in place and text == _clean(place["given"])


def parse(sections: list[dict], post, prefix: str = "v_", *, strict: bool = True, tz=calc.UTC, untouched: set | None = None) -> dict:
    """The values posted for the places of the sections (``v_<key>``), read by the kind of each place: a box takes
    one of the four states, a moment, a number or a duration is kept in one form whatever the keyboard, a choice is
    one of those offered. Only those places are read. A place left as the page gave it — the value of the registry,
    the standard wording — is not a value typed: its key goes to *untouched*, nothing is kept for it."""
    from apps.core.models import pick

    values = {}
    for place in _places(sections, tz):
        key, kind = place["key"], place["kind"]
        raw = post.get(prefix + key)
        if raw is None:
            continue
        if kind != "box" and _untouched(place, raw, post):
            if untouched is not None:
                untouched.add(key)
            continue
        if kind == "box":
            if raw not in SYMBOL:
                if strict:
                    raise RuleViolation(_("A box of the form takes one of the states offered."))
                continue
            values[key] = raw
        elif kind == "choice" and not place.get("open"):
            raw = _clean(raw)
            if raw and raw not in {c[0] for c in place["choices"]}:
                if strict:
                    raise RuleViolation(_("“%(place)s”: choose one of the values offered.") % {"place": pick(place["fr"], place["en"])})
                continue
            values[key] = raw
        elif kind in UNREADABLE:
            try:
                values[key] = calc.read(kind, _clean(raw), tz)
            except calc.Unreadable:
                if strict:
                    raise RuleViolation(_("“%(place)s”: %(what)s.") % {"place": pick(place["fr"], place["en"]), "what": UNREADABLE[kind]()}) from None
                values[key] = _clean(raw)  # shown again as typed, beside the refusal
        else:
            values[key] = _clean(raw)
    return values


def parse_counts(sections: list[dict], post) -> dict:
    """What the page says about the places a person added: how many rows, paragraphs, checks and headings each
    section shows (``n_rows_<section>``…), and the tables opened to corrections (``amend_<section>``)."""
    out = {}
    for s in sections:
        skey = s["skey"]
        for what in SPARE:
            raw = post.get(f"n_{what}_{skey}")
            if raw is not None and str(raw).isdigit():
                out[f"#{what}:{skey}"] = str(min(int(raw), MOST[what]))
        if post.get(f"amend_{skey}") is not None:
            out[f"#amend:{skey}"] = "1" if post.get(f"amend_{skey}") == "1" else "0"
    return out


def grow(sections: list[dict], values: dict, what: str, skey: str) -> dict:
    """One more batch of rows, paragraphs, checks or headings in a section: the count kept with the entry."""
    if what not in SPARE or not any(s["skey"] == skey for s in sections):
        raise RuleViolation(_("Nothing can be added there."))
    current = _count(values, what, skey)
    if current >= MOST[what]:
        raise RuleViolation(_("This section cannot take more: file the form and continue on a second one."))
    return {**values, f"#{what}:{skey}": str(min(current + STEP[what], MOST[what]))}


# ------------------------------------------------------------------------------------------------ laying the values
def _typed_value(cell: dict, kept):
    return calc.value_of(cell.get("kind", "text"), kept)


def _row_values(row: list[dict]) -> dict:
    return {cell["col"].name: cell.get("typed") for cell in row if getattr(cell.get("col"), "name", "")}


def apply_values(sections: list[dict], values: dict | None, policy: Policy = FULL, tz=calc.UTC, language: str | None = None) -> list[dict]:
    """Lay the typed values over the pre-filled sections, compute what is computed, and shape the sections as the
    printed form and the screen render them (fields with a value, table rows, ticked boxes, remarks, paragraphs).
    Returns the same list."""
    values = values or {}
    keyed(sections, values, policy)
    tables: dict[str, dict] = {}
    for s in sections:
        if s["kind"] == "fields":
            _apply_fields(s, values, tz, language)
    # what the rows of the tables may read beside their own cells: the named fields of the form that hold a value of
    # the registry or of the person — the calibration of a tank, the table of correction chosen; never a computed one
    constants = {item["name"]: item["typed"] for s in sections if s["kind"] == "fields" for item in s["items"]
                 if item.get("name") and (not item.get("calc") or item.get("was_typed"))}
    for s in sections:
        if s["kind"] == "table":
            _apply_table(s, values, tz, language, constants)
            if s.get("name"):
                tables[s["name"]] = s
        elif s["kind"] == "checklist":
            _apply_checklist(s, values)
        elif s["kind"] == "text":
            _apply_text(s, values)
    _compute_fields(sections, tables)
    return sections


def _apply_fields(s: dict, values: dict, tz, language) -> None:
    earlier = values.get(EARLIER) == "1"
    s["left_to_registry"] = 0
    for item in s["items"]:
        registry = item["registry"]
        kind, choices = item.get("kind", "text"), item.get("choices") or []
        shown_registry = "" if registry is None else _cell_text(registry, kind)
        item["computed"] = False
        # what the page posts back when the person leaves the place as the registry filled it (``r_<key>``)
        item["given"] = _given(kind, registry, choices, item.get("open"), tz)
        item["served"] = bool(shown_registry) and (not item.get("calc") or bool(item.get("free"))) and not item.get("locked")
        typed = item["key"] in values and (not item.get("calc") or (item.get("free") and values[item["key"]] != "")) and not item.get("locked")
        if typed and earlier and item["served"]:
            # kept by a version that copied the registry beside what the person typed: the registry speaks again
            was = _offered(kind, values[item["key"]], choices, item.get("open"))
            s["left_to_registry"] += (calc.show(kind, was, choices, language) or "") != shown_registry
            typed = False
        if typed:
            kept = _offered(kind, values[item["key"]], choices, item.get("open"))
            item["kept"], item["was_typed"] = kept, True
            item["typed"] = _typed(kind, kept, choices)
            item["value"] = calc.show(kind, kept, choices, language) or None
            item["input"] = calc.for_input(kind, kept, tz) if kind in ("datetime", "date") else kept
            item["corrected_from"] = shown_registry if shown_registry and (item["value"] or "") != shown_registry else None
        else:
            item["kept"], item["was_typed"] = ("" if registry is None else registry), False
            if kind == "choice" and registry is not None and not item.get("open"):
                item["kept"] = _choice_code(choices, registry) or registry
            # a computation reads the code of a choice (the table of correction named), never a number found in its label
            item["typed"] = _typed(kind, item["kept"], choices) if kind == "choice" else _typed(kind, registry, choices)
            item["value"] = (calc.show(kind, registry, choices, language) or None) if registry is not None else None
            item["input"] = item["given"]
            item["corrected_from"] = None
        if not item.get("open") and kind == "choice":
            item["options"] = [(code, fr, en, code == item["kept"]) for code, fr, en in choices]
            # on paper, a choice nobody made is offered as boxes to tick
            item["boxes"] = "" if item["value"] else "   ".join(f"☐ {calc.both(fr, en)}" for _c, fr, en in choices)
    printed = [item for item in s["items"] if not item.get("extra")]
    for extra in s.get("extra", []):
        extra["label"] = values.get(extra["label_key"], "")
        extra["value"] = values.get(extra["value_key"], "")
        if extra["label"] or extra["value"]:
            printed.append({"fr": extra["label"] or "—", "en": "", "value": extra["value"] or None, "wide": len(extra["value"]) > 60, "extra": True,
                            "kind": "text", "registry": None, "key": "", "corrected_from": None, "own": True, "calc": "", "name": ""})
    s["printed"] = printed
    s["has_own"] = any(i.get("own") for i in printed)


def _apply_table(s: dict, values: dict, tz, language, constants: dict | None = None) -> None:
    columns = s["columns"]
    registry_count = len(s["registry_rows"])
    live = []  # the rows that hold something, in the order of the grid
    for ri, row in enumerate(s["grid"]):
        typed_any = False
        for cell in row:
            kind, col = cell.get("kind", "text"), cell.get("col")
            choices = getattr(col, "choices", []) or []
            short = getattr(col, "short", False)
            cell["was"], cell["hint"] = "", ""
            if cell["fixed"]:
                amended = values.get(cell["amend_key"]) if cell.get("amend_key") else None
                if amended is not None and amended != "" and calc.show(kind, amended, choices, short=short) != cell["value"]:
                    cell["kept"], cell["was"] = amended, cell["value"]
                    cell["text"] = calc.show(kind, amended, choices, short=short)
                    cell["typed"] = _typed(kind, amended, choices)
                    cell["input"] = calc.for_input(kind, amended, tz) if kind in ("datetime", "date") else amended
                else:
                    cell["kept"], cell["text"] = cell["value"], cell["value"]
                    cell["typed"] = (_choice_code(choices, cell["raw"]) if kind == "choice" else _minute(calc.sniff(cell["raw"]))) if cell["raw"] is not None else None
                    cell["input"] = _given(kind, cell["raw"], choices, getattr(col, "open", False), tz, short)
            elif cell["key"]:
                kept = _offered(kind, values.get(cell["key"], ""), choices, getattr(col, "open", False))
                cell["kept"] = kept
                cell["text"] = calc.show(kind, kept, choices, short=short)
                cell["typed"] = _typed(kind, kept, choices)
                cell["input"] = calc.for_input(kind, kept, tz) if kind in ("datetime", "date") else kept
                cell["value"] = kept
                typed_any = typed_any or bool(kept)
            else:  # computed
                cell["kept"], cell["text"], cell["typed"], cell["input"] = "", "", None, ""
            if kind == "choice" and not getattr(col, "open", False):
                chosen = cell["input"] if cell["fixed"] else cell["kept"]
                cell["options"] = [(code, fr, en, code == chosen) for code, fr, en in choices]
        if ri < registry_count or typed_any:
            live.append(row)
        for cell in row:
            cell["live"] = ri < registry_count or typed_any
    ordered = s["ordered"] = _ordered(s, live)
    _compute_rows(s, ordered, constants or {})
    # what the printed form shows: the registry's rows, the typed rows that hold something, in the order asked; a row
    # typed in a table fed by the registry is marked as absent from it
    mark_added = s["registry"]
    printed = []
    for row in ordered:
        source = row[0]["source"] if row else "typed"
        printed.append({"cells": [{"text": c["text"], "was": c.get("was", ""), "calc": bool(c.get("computed")), "css": _css(c.get("kind"), c["text"])} for c in row],
                        "added": source == "typed" and mark_added, "kind": source})
    s["has_added"] = any(r["added"] for r in printed)
    s["has_amended"] = any(c["was"] for r in printed for c in r["cells"])
    for row in s.get("footer", []):
        printed.append({"cells": [{"text": _cell_text(v, columns[ci].kind if ci < len(columns) else "text"), "was": "", "calc": False,
                                   "css": _css(columns[ci].kind if ci < len(columns) else "text", "" if _blank(v) else "x")}
                                  for ci, v in enumerate(row)], "added": False, "kind": "footer"})
    totals, any_total = _totals(s, ordered)
    if any_total:
        printed.append({"cells": [{"text": t, "was": "", "calc": True, "css": _css(columns[ci].kind if columns[ci].total else "text", t)} for ci, t in enumerate(totals)],
                        "added": False, "kind": "total"})
    s["totals"] = totals if any_total else []
    s["total_cells"] = [{"text": t, "total": bool(columns[ci].total), "num": columns[ci].kind in ("number", "duration")} for ci, t in enumerate(totals)]
    s["foot"] = [[_cell_text(v, columns[ci].kind if ci < len(columns) else "text") for ci, v in enumerate(row)] for row in s.get("footer", [])]
    s["printed"] = printed
    # what the platform computed in this table, named for the reader of the document
    computed = [c for ci, c in enumerate(columns) if c.calc and not c.always and any(row[ci].get("computed") for row in ordered)]
    names = [f"{c[0]} / {c[1]}" if c[0] != c[1] else c[0] for c in computed]
    if any_total:
        names.append("totaux / totals")
    s["computed_columns"] = ", ".join(names)
    s["rows"] = [[c["text"] for c in row] for row in s["grid"][:registry_count]] + _typed_blank(s, registry_count)
    used = sum(1 for row in s["grid"][registry_count:registry_count + s["blank_count"]] if any(c.get("kept") for c in row if c["key"]))
    s["blank"] = range(s["blank_count"] - used)


def _minute(value):
    """A moment of the registry as the document prints it — to the minute: the computations read what the reader
    reads (a rate over "13:38 → 14:38" is a rate over one hour, whatever the seconds the registry keeps)."""
    return value.replace(second=0, microsecond=0) if isinstance(value, datetime) else value


def _css(kind, text) -> str:
    """The classes of a printed cell: figures to the right, an empty cell tall enough to be written in by hand."""
    return " ".join(filter(None, ["num" if kind in ("number", "duration") else "", "" if text else "blank"]))


def _offered(kind: str, kept, choices: list, open_list) -> str:
    """What the entry keeps for a place, unless it is a choice this form does not offer here — a party chosen on
    another call and carried by a model, a code of an earlier version: such a value is no choice, it is left out."""
    if kind == "choice" and not open_list and kept and kept not in {code for code, _fr, _en in choices}:
        return ""
    return kept


def _typed(kind: str, kept, choices: list):
    """The value the computations read in a typed place: the code of a choice, else the value of its kind."""
    if kept in (None, ""):
        return None
    if kind == "choice":
        return str(kept)
    return calc.value_of(kind, kept) if kind != "text" else calc.sniff(kept)


def _typed_blank(s: dict, registry_count: int) -> list[list]:
    """The rows typed in the blank and added places, as plain texts, the trailing empty ones left out."""
    rows = [[c["text"] for c in row] for row in s["grid"][registry_count:]]
    typed = [any(c.get("kept") for c in row if c["key"]) for row in s["grid"][registry_count:]]
    while rows and not typed[-1]:
        rows.pop()
        typed.pop()
    return rows


def _ordered(s: dict, live: list) -> list:
    """The rows in the order the document prints them: by the moment of the column named in ``order_by`` when the
    table has one (a row without a moment keeps its place after those that have one), else as they come."""
    name = s.get("order_by")
    if not name:
        return live
    index = next((ci for ci, c in enumerate(s["columns"]) if c.name == name), None)
    if index is None:
        return live
    dated = [(row[index].get("typed"), n, row) for n, row in enumerate(live)]
    with_moment = sorted((d for d in dated if isinstance(d[0], datetime)), key=lambda d: (d[0], d[1]))
    return [d[2] for d in with_moment] + [d[2] for d in dated if not isinstance(d[0], datetime)]


def _compute_rows(s: dict, ordered: list, constants: dict | None = None) -> None:
    """The computed cells of each row, from the cells of the row and of the rows above it in the printed order: the
    row before (``prev.``), or the nearest row above where a column is filled (``above.``) — the reading before on
    the same side of a log —, and from the named fields of the form (*constants*: the calibration of the tank, the
    table of correction chosen). A row of the registry keeps what the registry gave for a computed column unless one
    of its cells was corrected."""
    constants = constants or {}
    previous: dict = {}
    filled: dict[str, dict] = {}  # column name → the values of the nearest row above that holds one in it
    for row in ordered:
        current = _row_values(row)
        corrected = any(c.get("was") for c in row)
        for cell in row:
            col = cell.get("col")
            source = getattr(col, "calc", "")
            if not source:
                continue
            if cell["fixed"] and not corrected and not col.always:
                continue

            def resolve(name, current=current, previous=previous):
                if name.startswith("prev."):
                    return previous.get(name[5:])
                if name.startswith("above."):
                    column, _dot, other = name[6:].partition(".")
                    return filled.get(column, {}).get(other or column)
                return current[name] if name in current else constants.get(name)

            result = _rounded(calc.evaluate(source, resolve), getattr(col, "decimals", None))
            text = _written(result, cell.get("kind", "text"), col)
            if cell["key"] and cell.get("kept"):
                cell["hint"] = text  # typed over the computation: what is typed wins, the computation is shown beside it
                continue
            if cell["fixed"] and result is None:
                continue
            if cell["fixed"] and text != cell["value"] and not col.always:
                cell["was"] = cell["value"]
            cell["text"], cell["typed"] = text, (result.code if isinstance(result, calc.Label) else result)
            cell["computed"] = result is not None
            if col.name:
                current[col.name] = cell["typed"]
        previous = current
        for name, value in current.items():
            if value is not None:
                filled[name] = current


def _rounded(result, decimals):
    """A computed number as its place writes it: what is printed is what the next computation reads (the weight of a
    tank is its printed GSV times its density, as the registry computes it and as a reader checks it)."""
    if isinstance(result, Decimal) and decimals is not None:
        return result.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    return result


def _written(result, kind: str, col) -> str:
    """A computed value as its column writes it: its decimals, its sign, its suffix, its mark beyond the threshold."""
    text = calc.fmt(result, kind, getattr(col, "decimals", None))
    if text and isinstance(result, Decimal):
        if getattr(col, "signed", False) and result >= 0:
            text = "+" + text
        text += getattr(col, "suffix", "")
        alert = getattr(col, "alert", None)
        if alert is not None and abs(result) > alert:
            text += " !"
    return text


TOTAL_TAGS = {"avg": "moy. / avg ", "last": "dernier / last ", "first": "premier / first ", "min": "min. ", "max": "max. ", "count": "n = "}


def _totals(s: dict, ordered: list) -> tuple[list[str], bool]:
    """The foot of the columns that ask for one (sum, average, last…), over the rows of the registry and the rows
    added — one text per column, empty when no column asks —, and whether any of them holds a value. What is not a
    sum says what it is (an average, the last value)."""
    columns = s["columns"]
    asked = [ci for ci, c in enumerate(columns) if c.total]
    if not asked:
        return [], False
    out, any_value = [], False
    for ci, col in enumerate(columns):
        if not col.total:
            out.append("")
            continue
        result = calc.FUNCTIONS[col.total]([row[ci].get("typed") for row in ordered]) if col.total in calc.TOTALS else None
        any_value = any_value or result is not None
        text = _written(result, col.kind, col)
        out.append(TOTAL_TAGS.get(col.total, "") + text if text else "")
    # the name of the row, in the column before the first foot (else the first column without one)
    label = asked[0] - 1 if asked[0] > 0 else next((ci for ci, c in enumerate(columns) if not c.total), None)
    if label is not None:
        out[label] = "Total" if all(columns[ci].total == "sum" for ci in asked) else "Bilan / Summary"
    return out, any_value


def _apply_checklist(s: dict, values: dict) -> None:
    items = []
    for line in s["lines"]:
        if line.get("extra"):
            line["fr"] = values.get(line["fr_key"], "")
            line["en"] = values.get(line["en_key"], "")
        for cell in line["cells"]:
            if not cell["fixed"]:
                cell["state"] = values.get(cell["key"], "")
        if not line["remark_fixed"]:
            line["remark"] = values.get(line["remark_key"], "")
        if line.get("extra") and not (line["fr"] or line["en"]):
            continue  # a check added but not named is not printed
        items.append({"fr": line["fr"] or line["en"], "en": line["en"] or line["fr"], "marks": [SYMBOL.get(c["state"], "☐") for c in line["cells"]],
                      "remark": line["remark"], "own": bool(line.get("extra"))})
    s["items"] = items
    s["has_own"] = any(i["own"] for i in items)


def _apply_text(s: dict, values: dict) -> None:
    """The paragraphs as filed: the standard wording, or the issuer's. A paragraph rewritten in one language only is
    printed in that language — the standard wording of the other would say something else."""
    printed = []
    for block in s.get("blocks", []):
        fr_typed = values.get(block["fr_key"]) if block["fr_key"] else None
        en_typed = values.get(block["en_key"]) if block["en_key"] else None
        fr = block["std_fr"] if fr_typed is None else fr_typed
        en = block["std_en"] if en_typed is None else en_typed
        fr_own, en_own = not _same(fr, block["std_fr"]), not _same(en, block["std_en"])
        block["fr"], block["en"] = fr, en
        block["own"] = fr_own or en_own
        block["removed"] = not block["extra"] and not fr and not en
        show_fr, show_en = fr, en
        if not block["extra"]:
            if fr_own and not en_own:
                show_en = ""
            elif en_own and not fr_own:
                show_fr = ""
        block["stale"] = "en" if (fr_own and not en_own and not block["extra"] and fr) else ("fr" if (en_own and not fr_own and not block["extra"] and en) else "")
        if show_fr or show_en:
            printed.append({"fr": show_fr, "en": show_en, "own": block["own"]})
    s["printed"] = printed
    s["paragraphs"] = [(p["fr"], p["en"]) for p in printed]
    s["has_own"] = any(p["own"] for p in printed)


def _compute_fields(sections: list[dict], tables: dict) -> None:
    """The computed fields, from the other fields and from the columns of the named tables — in the order they are
    written, so that a field may read one computed before it."""
    by_name: dict = {}
    for s in sections:
        if s["kind"] == "fields":
            for item in s["items"]:
                if item.get("name") and not item.get("calc"):
                    by_name[item["name"]] = item.get("typed") if item.get("kind") != "choice" else (item.get("kept") or None)

    def resolve(name):
        if "." in name:
            table_name, column = name.split(".", 1)
            section = tables.get(table_name)
            if section is None:
                return None
            index = next((ci for ci, c in enumerate(section["columns"]) if c.name == column), None)
            if index is None:
                return None
            return [row[index].get("typed") for row in section.get("ordered", [])]  # in the order printed: last() is the latest
        return by_name.get(name)

    for s in sections:
        if s["kind"] != "fields":
            continue
        for item in s["items"]:
            if not item.get("calc"):
                continue
            result = _rounded(calc.evaluate(item["calc"], resolve), item.get("decimals"))
            item["hint"] = ""
            if item.get("free") and values_typed(item):
                item["hint"] = calc.fmt(result, item.get("kind", "text"), item.get("decimals"))  # typed over the computation
            elif result is not None:
                item["value"] = calc.fmt(result, item.get("kind", "text"), item.get("decimals"))
                item["typed"] = result if not isinstance(result, calc.Label) else None
                registry = "" if item["registry"] is None else _cell_text(item["registry"], item.get("kind", "text"))
                item["corrected_from"] = registry if registry and registry != item["value"] else None
                item["computed"] = True
                if item.get("free"):
                    item["input"] = ""  # nothing typed: the input stays empty, the computation is shown beside it
                    item["hint"] = item["value"]
            if item.get("name"):
                by_name[item["name"]] = item.get("typed")


def values_typed(item: dict) -> bool:
    """Was this field typed by the person (rather than given by the registry or computed)?"""
    return bool(item.get("was_typed"))


def computed_places(sections: list[dict]) -> dict[str, str]:
    """What the server computed, by the identifier the page gives each computed place (the live update, v1.10)."""
    out = {}
    for s in sections:
        if s["kind"] == "fields":
            for item in s["items"]:
                if item.get("calc"):
                    out[f"o_{item['key']}"] = (item.get("hint") or "") if item.get("free") else (item.get("value") or "")
        elif s["kind"] == "table":
            for ri, row in enumerate(s["grid"]):
                for ci, cell in enumerate(row):
                    if cell.get("calc") and (not cell["fixed"] or cell["col"].always):
                        out[f"o_{s['skey']}_{ri}_{ci}"] = (cell.get("hint") or ("" if cell.get("kept") else cell.get("text", ""))) if cell["key"] else cell.get("text", "")
            for ci, total in enumerate(s.get("total_cells") or []):
                if total["total"]:
                    out[f"o_{s['skey']}_t_{ci}"] = total["text"]
    return out


# ------------------------------------------------------------------------------------------------ who signs
def present_roles(call: PortCall) -> set[str]:
    """The roles somebody can sign for on this call: the parties in force, and always the ship (the master signs
    through the access the agency gives)."""
    now = timezone.now()
    roles = {p.role for p in call.parties.filter(revoked_at__isnull=True) if p.is_active_at(now)}
    return roles | {"NAV"}


def signature_block(call: PortCall, form: core.Form, values: dict | None = None, issuer_role: str = "") -> list:
    """The signature block of the form: the one written with the form or, when it depends on what was typed (the
    party a letter of protest is addressed to), the one that follows from the values (v1.10)."""
    if form.signers_from is not None:
        block = form.signers_from(call, values or {}, issuer_role)
        if block:
            return list(block)
    return list(form.signers)


def signers_for(call: PortCall, form: core.Form, document_type: str, values: dict | None = None, issuer_role: str = "") -> list[str]:
    """The signatures a form filed on line asks for: the roles named in its signature block that are present on the
    call, plus those the port requires for this type of document."""
    from ...models import DocumentType

    dtype = DocumentType.objects.filter(port=call.port, code=document_type).first()
    required = list(dtype.signer_roles or []) if dtype else []
    present = present_roles(call)
    for role, _label in signature_block(call, form, values, issuer_role):
        if role in present and role not in required:
            required.append(role)
    return required


# ------------------------------------------------------------------------------------------------ entries
def _same_author(entry: FormEntry, actor) -> bool:
    """A draft belongs to the organisation that types it (its people share it), or to the access link it was typed
    through (a master, a party without an account)."""
    if actor.master is not None:
        return entry.master_id == actor.master.pk
    if entry.master_id is not None:
        return False
    if actor.org is not None and entry.organization_id is not None:
        return entry.organization_id == actor.org.pk
    return entry.user_id == getattr(actor.user, "pk", None)


def _allowed(call: PortCall, actor, code: str) -> core.Form:
    form = core.FORMS.get(code)
    if form is None or form not in core.available(call, actor):
        raise PermissionRefused(_("This form is not generated by your role."))
    return form


def policy_of(call: PortCall, actor, code: str) -> Policy:
    """What this person may do to the content of this form on this call: the port's rule for the form and the roles
    the person issues it with."""
    form = core.FORMS.get(code)
    roles = sorted(set(getattr(actor, "roles", ()) or ()) & form.roles) if form is not None and actor is not None else []
    return policy_for(call.port, code, roles)


def current(call: PortCall, actor, code: str) -> FormEntry | None:
    """The draft of this person's organisation (or access link) on this form, if any."""
    for entry in call.form_entries.filter(code=code, status=FormEntry.Status.DRAFT).order_by("-updated_at"):
        if _same_author(entry, actor):
            return entry
    return None


def last_submitted(call: PortCall, actor, code: str) -> FormEntry | None:
    """The last edition this organisation (or access link) filed of this form: a new edition starts from it. What
    another party filed of the same form is its own document, never a starting point."""
    for entry in call.form_entries.filter(code=code, status=FormEntry.Status.SUBMITTED).order_by("-submitted_at"):
        if _same_author(entry, actor):
            return entry
    return None


def starting_values(call: PortCall, actor, code: str) -> tuple[dict, str]:
    """What a new draft of this form starts from, and where that comes from: the values of the last edition this
    party filed (``last``), else the model its organisation keeps as its usual one (``model``, v1.10), else the
    form as the registry gives it (``""``)."""
    base = last_submitted(call, actor, code)
    if base is not None:
        return dict(base.values), "last"
    if policy_of(call, actor, code).templates:
        usual = usual_template(call, actor, code)
        if usual is not None:
            return {**usual.values, "#model": usual.name}, "model"
    return {}, ""


def open_entry(call: PortCall, actor, code: str) -> FormEntry:
    """The draft to work on: the existing one, or a new one starting from the values of the last edition filed —
    else, since 1.10, from the model the organisation keeps as its usual one for this form."""
    _allowed(call, actor, code)
    entry = current(call, actor, code)
    if entry is not None:
        return entry
    base = last_submitted(call, actor, code)
    values = starting_values(call, actor, code)[0]
    return FormEntry.objects.create(
        call=call, code=code, values=values, based_on=base, organization=actor.org,
        user=actor.user, master=actor.master, author_label=actor.label)


def sections_for(call: PortCall, code: str, values: dict, actor=None, language: str | None = None) -> list[dict]:
    """The sections as the screen shows them: pre-filled from the registry, then the typed values laid over and the
    computations made."""
    policy = policy_of(call, actor, code)
    return apply_values(core.keyed_sections(call, code, values=values, policy=policy), values, policy, port_tz(call), language)


def read_post(call: PortCall, actor, code: str, values: dict, post, *, strict: bool = True) -> dict:
    """The values of a draft once what the page posts is read over them: the places added (their count), the tables
    opened to corrections, then every place by its kind."""
    policy = policy_of(call, actor, code)
    sections = core.keyed_sections(call, code, values=values, policy=policy)
    counts = parse_counts(sections, post)
    for key, asked in counts.items():  # a page opened before rows were added elsewhere never takes them back
        if key.startswith("#") and not key.startswith("#amend:") and str(values.get(key, "0")).isdigit():
            counts[key] = str(max(int(asked), int(values.get(key, "0"))))
    merged = {**values, **counts}
    keyed(sections, merged, policy)
    untouched: set = set()
    tz = port_tz(call)
    parsed = parse(sections, post, strict=strict, tz=tz, untouched=untouched)
    out = {**merged, **parsed}
    for key in untouched:  # put back as the registry or the form gives it: a correction is withdrawn that way
        out.pop(key, None)
    if out.pop(EARLIER, None) == "1":
        # an entry of 1.8 or 1.9 kept a copy of what the registry said beside what the person typed: where the
        # registry speaks, only what this page posts as changed is the person's
        for place in _places(sections, tz):
            if place.get("field") and "given" in place and place["key"] not in parsed:
                out.pop(place["key"], None)
    return out


def _draft(call: PortCall, actor, entry: FormEntry) -> None:
    ensure_open(call)  # a frozen call takes no draft either: it could never be filed
    if entry.status != FormEntry.Status.DRAFT:
        raise RuleViolation(_("This form entry is no longer a draft."))
    if not _same_author(entry, actor):
        raise PermissionRefused(_("This draft belongs to another person."))
    _allowed(call, actor, entry.code)


def save(call: PortCall, actor, entry: FormEntry, post) -> FormEntry:
    _draft(call, actor, entry)
    entry.values = read_post(call, actor, entry.code, entry.values, post)
    entry.save(update_fields=["values", "updated_at"])
    return entry


def keep(call: PortCall, actor, entry: FormEntry, post) -> FormEntry:
    """Keep what is on the page as it is, readable or not yet — before leaving the page for a moment (a preview, a
    fact recorded in the registry): nothing typed is lost, and nothing is refused before the person saves or files."""
    _draft(call, actor, entry)
    entry.values = read_post(call, actor, entry.code, entry.values, post, strict=False)
    entry.save(update_fields=["values", "updated_at"])
    return entry


def add_places(call: PortCall, actor, entry: FormEntry, post, what: str, skey: str) -> FormEntry:
    """“Add rows”, “add a paragraph”, “add a check”, “add a heading”: what is on the page is kept, and the section
    shows one more batch of empty places."""
    _draft(call, actor, entry)
    policy = policy_of(call, actor, entry.code)
    needed = {"rows": "rows", "pars": "texts", "items": "items", "fields": "fields"}.get(what)
    if needed is None or not policy.allows(needed):
        raise PermissionRefused(_("The port does not let your role add this to the form."))
    values = read_post(call, actor, entry.code, entry.values, post, strict=False)
    entry.values = grow(core.keyed_sections(call, entry.code, values=values, policy=policy), values, what, skey)
    entry.save(update_fields=["values", "updated_at"])
    return entry


def open_corrections(call: PortCall, actor, entry: FormEntry, post, skey: str, *, on: bool = True) -> FormEntry:
    """Open a table to the correction of the values the registry gave (or close it: the corrections typed stay)."""
    _draft(call, actor, entry)
    if not policy_of(call, actor, entry.code).amend:
        raise PermissionRefused(_("The port does not let your role correct the values of the registry on this form."))
    values = read_post(call, actor, entry.code, entry.values, post, strict=False)
    entry.values = {**values, f"#amend:{skey}": "1" if on else "0"}
    entry.save(update_fields=["values", "updated_at"])
    return entry


def changes(sections: list[dict]) -> dict:
    """What the issuer made of the form, counted for the journal and for the readers of the document."""
    out = {"rows_added": 0, "paragraphs_own": 0, "paragraphs_removed": 0, "checks_added": 0, "headings_added": 0, "corrections": 0,
           "standard_changed": 0}
    for s in sections:
        if s["kind"] == "table":
            out["rows_added"] += sum(1 for row in s.get("printed", []) if row["added"])
            changed = sum(1 for row in s.get("printed", []) for cell in row["cells"] if cell["was"])
            out["corrections" if s.get("registry") else "standard_changed"] += changed
        elif s["kind"] == "text":
            out["paragraphs_own"] += sum(1 for b in s.get("blocks", []) if b.get("own") and (b["fr"] or b["en"]))
            out["paragraphs_removed"] += sum(1 for b in s.get("blocks", []) if b.get("removed"))
        elif s["kind"] == "checklist":
            out["checks_added"] += sum(1 for i in s.get("items", []) if isinstance(i, dict) and i.get("own"))
        elif s["kind"] == "fields":
            out["headings_added"] += sum(1 for i in s.get("printed", []) if i.get("extra"))
            out["corrections"] += sum(1 for i in s["items"] if i.get("corrected_from") and not i.get("calc"))
    return out


def said(sections: list[dict]) -> dict:
    """What the issuer made of the form, in words, for the foot of the document."""
    counts = changes(sections)
    return {"counts": counts, "any": any(counts.values()), "fr": _said(counts, "fr").lstrip(" —"), "en": _said(counts, "en").lstrip(" —")}


def left_to_registry(sections: list[dict]) -> int:
    """How many places of an entry kept by an earlier version hold something else than the registry says today — a
    correction or a copy of the registry of that day, nothing tells which: they are shown as the registry gives
    them, and the page says so."""
    return sum(s.get("left_to_registry", 0) for s in sections if s["kind"] == "fields")


def restore_text(call: PortCall, actor, entry: FormEntry, post, skey: str, index: int) -> FormEntry:
    """Put the standard wording of a paragraph back (the issuer's is dropped), or drop an added paragraph."""
    _draft(call, actor, entry)
    policy = policy_of(call, actor, entry.code)
    values = read_post(call, actor, entry.code, entry.values, post, strict=False)
    for s in keyed(core.keyed_sections(call, entry.code, values=values, policy=policy), values, policy):
        if s["kind"] == "text" and s["skey"] == skey and 0 <= index < len(s.get("blocks", [])):
            block = s["blocks"][index]
            for key in (block["fr_key"], block["en_key"]):
                values.pop(key, None)
    entry.values = values
    entry.save(update_fields=["values", "updated_at"])
    return entry


def _said(counts: dict, language: str) -> str:
    words = {
        "rows_added": ("ligne(s) ajoutée(s)", "row(s) added"), "paragraphs_own": ("paragraphe(s) propre(s) à l'émetteur", "paragraph(s) of the issuer's own"),
        "paragraphs_removed": ("paragraphe(s) standard retiré(s)", "standard paragraph(s) removed"), "checks_added": ("contrôle(s) ajouté(s)", "check(s) added"),
        "headings_added": ("rubrique(s) ajoutée(s)", "heading(s) added"), "corrections": ("valeur(s) du registre corrigée(s)", "registry value(s) corrected"),
        "standard_changed": ("valeur(s) standard du formulaire modifiée(s)", "standard value(s) of the form changed"),
    }
    parts = [f"{n} {words[k][0 if language == 'fr' else 1]}" for k, n in counts.items() if n]
    return (" — " + ", ".join(parts)) if parts else ""


@transaction.atomic
def submit(call: PortCall, actor, entry: FormEntry, post, *, sign: bool = False, signature_image: str = "", as_role: str | None = None,
           reservation: str = ""):
    """File the form with what was typed: a generated document (the next version of this party's document when it
    already filed one), to be signed by the roles of its signature block present on the call — at once by the person
    submitting when they ask. Returns the document."""
    from ..documents import sign_document

    entry = save(call, actor, entry, post)
    form = _allowed(call, actor, entry.code)
    sections = sections_for(call, entry.code, entry.values, actor)
    typed = any(v for k, v in entry.values.items() if not k.startswith("#"))
    filled = any(item.get("value") for s in sections if s["kind"] == "fields" for item in s["items"]) or typed
    if not filled:
        raise RuleViolation(_("Nothing to file: the form is empty."))
    roles = sorted(set(actor.roles) & form.roles)
    issuer_role = as_role if as_role in roles else (roles[0] if roles else "")
    doc = core.issue(call, actor, entry.code, as_role=as_role, values=entry.values,
                     signers=signers_for(call, form, form.document_type, entry.values, issuer_role))
    entry.status = FormEntry.Status.SUBMITTED
    entry.document = doc
    entry.as_role = doc.issuer_role
    entry.submitted_at = timezone.now()
    entry.save(update_fields=["status", "document", "as_role", "submitted_at", "updated_at"])
    made = changes(sections)
    journal.record(port=call.port, call=call, actor=actor, role=doc.issuer_role, action="form.submitted", obj=doc,
                   summary_fr=f"Formulaire « {form.title[0]} » rempli en ligne et déposé (version {doc.version}) par {actor.label}{_said(made, 'fr')}",
                   summary_en=f"Form “{form.title[1]}” completed on line and filed (version {doc.version}) by {actor.label}{_said(made, 'en')}",
                   visible_roles=_visibility(doc), payload={"form": entry.code, "entry": entry.pk, "version": doc.version, **{k: v for k, v in made.items() if v}})
    if sign:
        pending = [r for r in doc.required_signers if r in actor.roles]
        if not pending:
            raise RuleViolation(_("Your role does not sign this form."))
        sign_document(doc, actor, signature_image=signature_image, as_role=as_role if as_role in pending else None, reservation=reservation)
        doc.refresh_from_db()
    return doc


def discard(call: PortCall, actor, entry: FormEntry) -> FormEntry:
    if entry.status != FormEntry.Status.DRAFT or not _same_author(entry, actor):
        raise PermissionRefused(_("This draft cannot be discarded by you."))
    entry.status = FormEntry.Status.DISCARDED
    entry.save(update_fields=["status", "updated_at"])
    return entry


def _visibility(doc) -> list[str]:
    from ..documents import visibility_roles

    return visibility_roles(doc)


# ------------------------------------------------------------------------------------------------ models (v1.10)
REUSABLE = ("text",)  # the kinds of places a model keeps — with the suggestions of an open list


def _reusable(kind: str, open_list) -> bool:
    return kind in REUSABLE or (kind == "choice" and bool(open_list))


def model_values(sections: list[dict], values: dict) -> dict:
    """What of a completed form is worth keeping as a model for the next calls: the wording (paragraphs rewritten,
    removed, added), the checks and headings added, the rows added and the fields the registry leaves blank — for
    their texts. What belongs to this call stays with it: a correction of a registry value, an answer typed on a
    registry row, a ticked box, and every date, hour, number, duration or choice from a closed list (the party a
    letter is addressed to), as well as the tables and columns a form declares as one call's (``model=False``: the
    facts of a letter, the events of a time sheet, the results of a certificate)."""
    keep = {}

    def take(key):
        if key and key in values and values[key] != "":
            keep[key] = values[key]

    for s in sections:
        skey = s["skey"]
        if s["kind"] == "fields":
            for item in s["items"]:
                if item.get("registry") is None and not item.get("calc") and _reusable(item.get("kind", "text"), item.get("open")):
                    take(item["key"])
            for extra in s.get("extra", []):
                take(extra["label_key"])
                take(extra["value_key"])
            if any(values.get(e["label_key"]) or values.get(e["value_key"]) for e in s.get("extra", [])):
                keep[f"#fields:{skey}"] = str(_count(values, "fields", skey))
        elif s["kind"] == "table":
            if not s.get("model", True):
                continue
            registry_count = len(s["registry_rows"])
            used = False
            for row in s["grid"][registry_count:]:
                for cell in row:
                    col = cell.get("col")
                    if cell["key"] and getattr(col, "model", True) and _reusable(cell.get("kind", "text"), getattr(col, "open", False)):
                        take(cell["key"])
                        used = used or bool(values.get(cell["key"]))
            if used:
                keep[f"#rows:{skey}"] = str(_count(values, "rows", skey))
        elif s["kind"] == "checklist":
            used = False
            for line in s["lines"]:
                if line.get("extra"):
                    take(line["fr_key"])
                    take(line["en_key"])
                    used = used or bool(values.get(line["fr_key"]) or values.get(line["en_key"]))
            if used:
                keep[f"#items:{skey}"] = str(_count(values, "items", skey))
        elif s["kind"] == "text":
            used = False
            for block in s.get("blocks", []):
                for key in (block["fr_key"], block["en_key"]):
                    if key and key in values:  # an emptied paragraph is a choice too: the model leaves it out
                        keep[key] = values[key]
                        used = used or block["extra"]
            if used:
                keep[f"#pars:{skey}"] = str(_count(values, "pars", skey))
    return keep


def models_for(call: PortCall, actor, code: str) -> dict:
    """The models a person may start this form from: the ready-made versions written with the form, those the port
    publishes for every issuer, those of the person's organisation."""
    from ...models import FormTemplate

    form = core.FORMS.get(code)
    presets = [{"id": f"preset:{c}", "fr": label[0], "en": label[1]} for c, label, _b in (form.presets if form else ())]
    kept = FormTemplate.objects.filter(port=call.port, code=code, is_active=True)
    port_wide = [t for t in kept if t.organization_id is None]
    own = [t for t in kept if actor.org is not None and t.organization_id == actor.org.pk]
    return {"presets": presets, "port": port_wide, "own": own, "any": bool(presets or port_wide or own)}


def usual_template(call: PortCall, actor, code: str):
    """The model an organisation marked as its usual one for this form, if any."""
    from ...models import FormTemplate

    if actor.org is None:
        return None
    return FormTemplate.objects.filter(port=call.port, code=code, organization=actor.org, is_active=True, is_default=True).first()


def keep_model(call: PortCall, actor, entry: FormEntry, post, name: str, *, usual: bool = False):
    """Keep what is on the page as a model of the person's organisation, under a name: the next forms of this kind
    start from it when asked — or by themselves when it is the usual one."""
    from ...models import FormTemplate

    _draft(call, actor, entry)
    if not policy_of(call, actor, entry.code).templates:
        raise PermissionRefused(_("The port does not let your role keep models of this form."))
    if actor.org is None:
        raise PermissionRefused(_("A model is kept by an organisation: an access by link has none."))
    name = " ".join((name or "").split())[:80]
    if not name:
        raise RuleViolation(_("Name the model."))
    entry = save(call, actor, entry, post)
    sections = sections_for(call, entry.code, entry.values, actor)
    values = model_values(sections, entry.values)
    if not values:
        raise RuleViolation(_("Nothing to keep: the form holds only what belongs to this call."))
    template, _created = FormTemplate.objects.update_or_create(
        port=call.port, organization=actor.org, code=entry.code, name=name,
        defaults={"values": values, "author_label": actor.label[:200], "is_active": True, "is_default": usual})
    if usual:
        FormTemplate.objects.filter(port=call.port, organization=actor.org, code=entry.code, is_default=True).exclude(pk=template.pk).update(is_default=False)
    journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="form.model_kept", obj=call,
                  object_kind=f"form:{entry.code}", detail=name)
    return template


def retire_model(call: PortCall, actor, template_id) -> None:
    """An organisation withdraws one of its models (it is no longer offered; nothing is erased)."""
    from ...models import FormTemplate

    template = FormTemplate.objects.filter(port=call.port, pk=template_id, is_active=True).first() if str(template_id).isdigit() else None
    if template is None or actor.org is None or template.organization_id != actor.org.pk:
        raise PermissionRefused(_("This model is not one of your organisation's."))
    template.is_active, template.is_default = False, False
    template.save(update_fields=["is_active", "is_default", "updated_at"])


def start_from(call: PortCall, actor, entry: FormEntry, choice: str) -> FormEntry:
    """Start the draft again from a model — a ready-made version of the form, a model of the port or of the person's
    organisation — or from the standard form (``standard``). What was typed in the draft is replaced."""
    from ...models import FormTemplate

    _draft(call, actor, entry)
    form = core.FORMS[entry.code]
    policy = policy_of(call, actor, entry.code)
    if choice == "standard":
        entry.values = {}
    elif choice.startswith("preset:"):
        preset = next((p for p in form.presets if p[0] == choice[7:]), None)
        if preset is None:
            raise RuleViolation(_("Unknown model."))
        entry.values = {**named_values(call, entry.code, preset[2](call), policy, port_tz(call)), "#model": preset[1][0]}
    else:
        if not policy.templates:
            raise PermissionRefused(_("The port does not let your role use models of this form."))
        template = FormTemplate.objects.filter(port=call.port, code=entry.code, pk=choice, is_active=True).first() if choice.isdigit() else None
        if template is None or (template.organization_id is not None and (actor.org is None or template.organization_id != actor.org.pk)):
            raise RuleViolation(_("Unknown model."))
        entry.values = {**template.values, "#model": template.name}
    entry.save(update_fields=["values", "updated_at"])
    return entry


def named_values(call: PortCall, code: str, named: dict, policy: Policy = FULL, tz=calc.UTC) -> dict:
    """The values of a ready-made version, written by the names of the places (a field; ``section[2]`` for the third
    paragraph of a text and ``section[+]`` for the paragraphs it adds; a table for the rows it fills), turned into
    the keys of those places on this call — with the rows and paragraphs it needs beyond those of the form."""
    counts = {}
    for s in core.keyed_sections(call, code, values={}, policy=policy):
        if s["kind"] == "table" and s.get("name") and s["can_add"]:
            need = len(named.get(s["name"]) or []) - s["blank_count"]
            if need > 0:
                counts[f"#rows:{s['skey']}"] = str(min(need, MOST["rows"]))
        elif s["kind"] == "text" and s.get("name") and s["can_edit"]:
            added = named.get(f"{s['name']}[+]") or []
            if added:
                counts[f"#pars:{s['skey']}"] = str(min(len(added), MOST["pars"]))
    out = dict(counts)
    for s in core.keyed_sections(call, code, values=counts, policy=policy):
        if s["kind"] == "fields":
            for item in s["items"]:
                if item.get("name") in named and (not item.get("calc") or item.get("free")) and not item.get("locked"):
                    out[item["key"]] = _kept(item.get("kind", "text"), named[item["name"]], tz)
        elif s["kind"] == "text" and s.get("name") and s["can_edit"]:
            standard = [b for b in s["blocks"] if not b["extra"]]
            for index, block in enumerate(standard):
                pair = named.get(f"{s['name']}[{index}]")
                if pair is not None:
                    out[block["fr_key"]], out[block["en_key"]] = pair[0], pair[1]
            for block, pair in zip([b for b in s["blocks"] if b["extra"]], named.get(f"{s['name']}[+]") or []):
                out[block["fr_key"]], out[block["en_key"]] = pair[0], pair[1]
        elif s["kind"] == "table" and s.get("name") and named.get(s["name"]):
            for row, given in zip(s["grid"][len(s["registry_rows"]):], named[s["name"]]):
                for cell in row:
                    name = getattr(cell.get("col"), "name", "")
                    if cell["key"] and name in given:
                        out[cell["key"]] = _kept(cell.get("kind", "text"), given[name], tz)
    return out


def named_value(call: PortCall, code: str, values: dict | None, name: str):
    """What the entry keeps in the field of this name (the recipient chosen on a letter of protest)."""
    if not values:
        return None
    for s in core.keyed_sections(call, code):
        if s["kind"] == "fields":
            for item in s["items"]:
                if item.get("name") == name:
                    return _offered(item.get("kind", "text"), values.get(item["key"]) or "", item.get("choices") or [], item.get("open")) or None
    return None


def _kept(kind: str, value, tz) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return calc.value_of("datetime", value).strftime("%Y-%m-%dT%H:%MZ")
    try:
        return calc.read(kind, value, tz) if kind in UNREADABLE else str(value)
    except calc.Unreadable:
        return str(value)
