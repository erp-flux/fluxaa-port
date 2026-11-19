"""Completing a standard form on line (v1.8): fields, tables and boxes are typed on the screen, kept as a draft,
submitted (filed into the call as a generated document, version after version) and signed with the same
electronic signature as any document.

What the registry knows is pre-filled. A pre-filled *field* may be corrected (the filed document then shows the
corrected value and, beside it, what the registry said); the rows a *table* takes from the registry stay as the
registry has them — only their empty cells and the blank rows are typed — because those rows are the record of
the call (milestones, readings, pumping log), corrected at their source, never in a form.

Every fillable place has a key derived from what it is — the section's title, the field's label, the row's own
values, the column's title — never from its position: when the registry changes between a draft and its
submission (a row added to a table, a request decided), what was typed stays where it was typed or, if its place
is gone, is left out; it never moves to another line."""
from __future__ import annotations

import hashlib
import json

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from ...models import FormEntry, PortCall
from .. import journal
from ..errors import PermissionRefused, RuleViolation, ensure_open
from . import core

MAX_VALUE = 2000
STATES = [("", "☐"), ("YES", "✔"), ("NO", "✘"), ("NA", "n/a")]
SYMBOL = dict(STATES)
SYMBOL_OF_MARK = {"✔": "YES", "✘": "NO", "n/a": "NA"}


# ------------------------------------------------------------------------------------------------ keys
def _key(prefix: str, *parts) -> str:
    raw = "\x1f".join(str(p) for p in parts)
    return f"{prefix}-{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:12]}"


def _occurrence(seen: dict, name: str) -> int:
    seen[name] = seen.get(name, 0) + 1
    return seen[name]


def _blank(value) -> bool:
    return value is None or str(value).strip() == ""


def keyed(sections: list[dict]) -> list[dict]:
    """Give every fillable place of the sections its key and lay tables and checklists out as grids the screen and
    the filing both read. The registry's own values are kept aside (``registry``) the first time, so the function
    may be called again on the same sections."""
    titles: dict = {}
    for s in sections:
        sid = (s["title"][0], _occurrence(titles, s["title"][0]))
        kind = s["kind"]
        if kind == "fields":
            labels: dict = {}
            for item in s["items"]:
                item.setdefault("registry", item.get("value"))
                item["key"] = _key("f", *sid, item["fr"], _occurrence(labels, item["fr"]))
        elif kind == "table":
            if "registry_rows" not in s:
                s["registry_rows"] = [list(r) for r in s["rows"]]
                s["blank_count"] = len(s["blank"])
            cols: dict = {}
            col_ids = [(c[0], _occurrence(cols, c[0])) for c in s["columns"]]
            signatures: dict = {}
            grid = []
            for row in s["registry_rows"]:
                signature = json.dumps([None if _blank(v) else str(v) for v in row], ensure_ascii=False)
                rid = ("r", signature, _occurrence(signatures, signature))
                grid.append([{"key": _key("t", *sid, *rid, *col_ids[ci]) if _blank(v) else "", "value": "" if _blank(v) else str(v),
                              "fixed": not _blank(v), "fr": s["columns"][ci][0], "en": s["columns"][ci][1]}
                             for ci, v in enumerate(row)])
            for bi in range(s["blank_count"]):
                grid.append([{"key": _key("t", *sid, "b", bi, *col_ids[ci]), "value": "", "fixed": False,
                              "fr": c[0], "en": c[1]} for ci, c in enumerate(s["columns"])])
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
            s["lines"] = lines
    return sections


def _clean(raw) -> str:
    return str(raw).replace("\r\n", "\n").strip()[:MAX_VALUE]


def places(sections: list[dict]):
    """(key, kind) of every place a person may type in: fields, empty cells, boxes and remarks not given by the
    registry."""
    for s in sections:
        if s["kind"] == "fields":
            for item in s["items"]:
                yield item["key"], "text"
        elif s["kind"] == "table":
            for row in s["grid"]:
                for cell in row:
                    if not cell["fixed"]:
                        yield cell["key"], "text"
        elif s["kind"] == "checklist":
            for line in s["lines"]:
                for cell in line["cells"]:
                    if not cell["fixed"]:
                        yield cell["key"], "box"
                if not line["remark_fixed"]:
                    yield line["remark_key"], "text"


def parse(sections: list[dict], post, prefix: str = "v_", *, strict: bool = True) -> dict:
    """The values posted for the places of the sections (``v_<key>``). Only those places are read; a box takes one
    of the four states."""
    values = {}
    for key, kind in places(sections):
        raw = post.get(prefix + key)
        if raw is None:
            continue
        if kind == "box":
            if raw not in SYMBOL:
                if strict:
                    raise RuleViolation(_("A box of the form takes one of the states offered."))
                continue
            values[key] = raw
        else:
            values[key] = _clean(raw)
    return values


def apply_values(sections: list[dict], values: dict) -> list[dict]:
    """Lay the typed values over the pre-filled sections, in the shape the printed form renders (fields with a value,
    table rows, ticked boxes, remarks). Returns the same list."""
    keyed(sections)
    for s in sections:
        if s["kind"] == "fields":
            for item in s["items"]:
                registry = item["registry"]
                if item["key"] in values:
                    typed = values[item["key"]] or None
                    item["value"] = typed
                    shown = "" if registry is None else str(registry)
                    item["corrected_from"] = shown if shown and (typed or "") != shown else None
                else:
                    item["value"] = registry
                    item["corrected_from"] = None
        elif s["kind"] == "table":
            rows = []
            for row in s["grid"]:
                rows.append([cell["value"] if cell["fixed"] else values.get(cell["key"], "") for cell in row])
                for cell in row:
                    if not cell["fixed"]:
                        cell["value"] = values.get(cell["key"], "")
            registry_count = len(s["registry_rows"])
            typed_blank = rows[registry_count:]
            while typed_blank and not any(typed_blank[-1]):
                typed_blank.pop()
            s["rows"] = rows[:registry_count] + typed_blank
            s["blank"] = range(s["blank_count"] - len(typed_blank))
        elif s["kind"] == "checklist":
            items = []
            for line in s["lines"]:
                for cell in line["cells"]:
                    if not cell["fixed"]:
                        cell["state"] = values.get(cell["key"], "")
                if not line["remark_fixed"]:
                    line["remark"] = values.get(line["remark_key"], "")
                items.append({"fr": line["fr"], "en": line["en"], "marks": [SYMBOL.get(c["state"], "☐") for c in line["cells"]],
                              "remark": line["remark"]})
            s["items"] = items
    return sections


# ------------------------------------------------------------------------------------------------ who signs
def present_roles(call: PortCall) -> set[str]:
    """The roles somebody can sign for on this call: the parties in force, and always the ship (the master signs
    through the access the agency gives)."""
    now = timezone.now()
    roles = {p.role for p in call.parties.filter(revoked_at__isnull=True) if p.is_active_at(now)}
    return roles | {"NAV"}


def signers_for(call: PortCall, form: core.Form, document_type: str) -> list[str]:
    """The signatures a form filed on line asks for: the roles named in its signature block that are present on the
    call, plus those the port requires for this type of document."""
    from ...models import DocumentType

    dtype = DocumentType.objects.filter(port=call.port, code=document_type).first()
    required = list(dtype.signer_roles or []) if dtype else []
    present = present_roles(call)
    for role, _label in form.signers:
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


def open_entry(call: PortCall, actor, code: str) -> FormEntry:
    """The draft to work on: the existing one, or a new one starting from the values of the last edition filed."""
    _allowed(call, actor, code)
    entry = current(call, actor, code)
    if entry is not None:
        return entry
    base = last_submitted(call, actor, code)
    return FormEntry.objects.create(
        call=call, code=code, values=dict(base.values) if base else {}, based_on=base, organization=actor.org,
        user=actor.user, master=actor.master, author_label=actor.label)


def sections_for(call: PortCall, code: str, values: dict) -> list[dict]:
    """The sections as the screen shows them: pre-filled from the registry, then the typed values laid over."""
    return apply_values(core.keyed_sections(call, code), values)


def save(call: PortCall, actor, entry: FormEntry, post) -> FormEntry:
    ensure_open(call)  # a frozen call takes no draft either: it could never be filed
    if entry.status != FormEntry.Status.DRAFT:
        raise RuleViolation(_("This form entry is no longer a draft."))
    if not _same_author(entry, actor):
        raise PermissionRefused(_("This draft belongs to another person."))
    _allowed(call, actor, entry.code)
    sections = core.keyed_sections(call, entry.code)
    entry.values = {**entry.values, **parse(sections, post)}
    entry.save(update_fields=["values", "updated_at"])
    return entry


@transaction.atomic
def submit(call: PortCall, actor, entry: FormEntry, post, *, sign: bool = False, signature_image: str = "", as_role: str | None = None):
    """File the form with what was typed: a generated document (the next version of this party's document when it
    already filed one), to be signed by the roles of its signature block present on the call — at once by the person
    submitting when they ask. Returns the document."""
    from ..documents import sign_document

    entry = save(call, actor, entry, post)
    form = _allowed(call, actor, entry.code)
    sections = apply_values(core.keyed_sections(call, entry.code), entry.values)
    filled = any(item.get("value") for s in sections if s["kind"] == "fields" for item in s["items"]) or any(entry.values.values())
    if not filled:
        raise RuleViolation(_("Nothing to file: the form is empty."))
    doc = core.issue(call, actor, entry.code, as_role=as_role, values=entry.values,
                     signers=signers_for(call, form, form.document_type))
    entry.status = FormEntry.Status.SUBMITTED
    entry.document = doc
    entry.as_role = doc.issuer_role
    entry.submitted_at = timezone.now()
    entry.save(update_fields=["status", "document", "as_role", "submitted_at", "updated_at"])
    journal.record(port=call.port, call=call, actor=actor, role=doc.issuer_role, action="form.submitted", obj=doc,
                   summary_fr=f"Formulaire « {form.title[0]} » rempli en ligne et déposé (version {doc.version}) par {actor.label}",
                   summary_en=f"Form “{form.title[1]}” completed on line and filed (version {doc.version}) by {actor.label}",
                   visible_roles=_visibility(doc), payload={"form": entry.code, "entry": entry.pk, "version": doc.version})
    if sign:
        pending = [r for r in doc.required_signers if r in actor.roles]
        if not pending:
            raise RuleViolation(_("Your role does not sign this form."))
        sign_document(doc, actor, signature_image=signature_image, as_role=as_role if as_role in pending else None)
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
