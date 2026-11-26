"""Completing the standard forms on line (v1.8): typed, kept as a draft, submitted, signed by the roles of the
signature block present on the call, edited as the next version of the party's own document."""
from __future__ import annotations

import pytest
from django.conf import settings

from apps.core.models import Organization
from apps.registry.models import FormEntry, Task
from apps.registry.services import calls as call_svc
from apps.registry.services import documents as doc_svc
from apps.registry.services import forms
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.services.forms import fill
from apps.registry.services.forms.core import F, fields, table

from .conftest import act, force_done, make_call, master
from .test_web import login


def body(doc) -> str:
    with doc.file.storage.open(doc.file.name, "rb") as handle:
        return handle.read().decode()


def declared(world, **kwargs):
    call = make_call(world, **kwargs)
    force_done(call, ["M0:02", "M0:03", "M0:05"])
    call_svc.declare_call(call, act(world, call, "AGE"))
    return call


def first_blank_field(call, code):
    """The key and label of the first field the registry leaves blank and a person types freely (since 1.10 a
    field may be a date, a number, a choice from a list or a computation: those take values of their kind)."""
    for s in forms.keyed_sections(call, code):
        if s["kind"] == "fields":
            for item in s["items"]:
                if not item["value"] and item.get("kind", "text") == "text" and not item.get("calc"):
                    return item["key"], item["en"]
    raise AssertionError(f"no blank field on {code}")


# ------------------------------------------------------------------------------------------------ the whole course
@pytest.mark.django_db(databases=["default", "secure"])
def test_a_form_is_completed_saved_submitted_signed_and_edited(world, client):
    call = declared(world)
    task = Task.objects.get(call=call, template_code="M1", number="1.17")  # the terminal receipt, TER
    assert task.status == "PENDING"
    login(client, world, "TER")
    url = f"/escales/{call.pk}/formulaires/TERMINAL_RECEIPT/remplir/"
    key, _label = first_blank_field(call, "TERMINAL_RECEIPT")
    page = client.get(url)
    assert page.status_code == 200 and f'name="v_{key}"'.encode() in page.content and b"Submit and sign" in page.content
    assert not FormEntry.objects.filter(call=call).exists()  # looking creates nothing
    # a draft is kept and shown again
    assert client.post(url, {"do": "save", f"v_{key}": "Received at 14:05, tank 12"}).status_code == 302
    entry = FormEntry.objects.get(call=call, code="TERMINAL_RECEIPT")
    assert entry.status == "DRAFT" and entry.values[key] == "Received at 14:05, tank 12"
    assert b"Received at 14:05, tank 12" in client.get(url).content
    # submitting files a generated document carrying what was typed; the task is done at once, the signatures of
    # the signature block present on the call are asked
    response = client.post(url, {"do": "submit", f"v_{key}": "Received at 14:05, tank 12"})
    assert response.status_code == 302
    doc = call.documents.get(type__code="TERMINAL_RECEIPT")
    assert doc.generated and doc.version == 1 and doc.status == "ISSUED" and "Received at 14:05, tank 12" in body(doc)
    assert doc.required_signers == ["TER", "NAV", "INS"]
    task.refresh_from_db()
    assert task.status == "DONE"
    entry.refresh_from_db()
    assert entry.status == "SUBMITTED" and entry.document_id == doc.pk
    # editing again starts from the last values and files version 2 of the same document, signed at once
    page = client.get(url)
    assert b"Received at 14:05, tank 12" in page.content
    response = client.post(url, {"do": "submit_sign", f"v_{key}": "Received at 14:20, tank 12", "signature_image": ""})
    assert response.status_code == 302
    second = call.documents.filter(type__code="TERMINAL_RECEIPT").order_by("-version").first()
    assert second.version == 2 and second.previous_id == doc.pk and "Received at 14:20, tank 12" in body(second)
    assert set(second.signatures.values_list("role", flat=True)) == {"TER"} and second.status == "ISSUED"
    doc.refresh_from_db()
    assert doc.status == "REPLACED" and "Received at 14:05, tank 12" in body(doc)  # the earlier version stays readable
    # the other signers sign; then the document is frozen
    doc_svc.sign_document(second, master(world, call))
    doc_svc.sign_document(second, act(world, call, "INS"))
    second.refresh_from_db()
    assert second.status == "SIGNED"
    # nobody else's task was touched by the signatures
    assert not Task.objects.filter(call=call, evidence=f"document:{second.pk}").exists()


@pytest.mark.django_db(databases=["default", "secure"])
def test_a_task_waits_for_the_signatures_the_port_requires(world):
    """The cleanliness certificate is a type the port has signed by the ship and the terminal: filed on line by the
    surveyor, its task is done once they have signed."""
    call = declared(world, operations=("M2",))
    task = Task.objects.get(call=call, template_code="M2", number="2.04")
    ins = act(world, call, "INS")
    entry = fill.open_entry(call, ins, "CLEANLINESS_CERT")
    key, _label = first_blank_field(call, "CLEANLINESS_CERT")
    doc = fill.submit(call, ins, entry, {f"v_{key}": "Tanks 1-6 clean, dry, gas-free"}, sign=True)
    assert doc.required_signers == ["NAV", "TER", "INS"]
    task.refresh_from_db()
    assert task.status == "PENDING"
    doc_svc.sign_document(doc, master(world, call))
    task.refresh_from_db()
    assert task.status == "PENDING"
    doc_svc.sign_document(doc, act(world, call, "TER"))
    task.refresh_from_db()
    doc.refresh_from_db()
    assert doc.status == "SIGNED" and task.status == "DONE"


# ------------------------------------------------------------------------------------------------ keys and values
def test_typed_values_stay_where_they_were_typed_when_the_registry_changes():
    before = [
        fields(("Navire", "Vessel"), [F("Nom", "Name", "MT A"), F("Remarques", "Remarks")]),
        table(("Relevés", "Readings"), [("Bac", "Tank"), ("Niveau", "Level")], [["T1", None]], blank_rows=2),
    ]
    keyed = fill.keyed(before)
    remark_key = keyed[0]["items"][1]["key"]
    t1_level = keyed[1]["grid"][0][1]["key"]
    blank_first = keyed[1]["grid"][1][0]["key"]
    assert keyed[1]["grid"][0][0]["fixed"] and not keyed[1]["grid"][0][1]["fixed"]
    values = {remark_key: "Calm sea", t1_level: "8 420 mm", blank_first: "T9"}
    # the registry has moved on: a field before, a row before
    after = [
        fields(("Navire", "Vessel"), [F("Pavillon", "Flag", "Liberia"), F("Nom", "Name", "MT A"), F("Remarques", "Remarks")]),
        table(("Relevés", "Readings"), [("Bac", "Tank"), ("Niveau", "Level")], [["T0", None], ["T1", None]], blank_rows=2),
    ]
    fill.apply_values(after, values)
    assert after[0]["items"][2]["value"] == "Calm sea" and after[0]["items"][0]["value"] == "Liberia"
    assert after[1]["rows"][0] == ["T0", ""] and after[1]["rows"][1] == ["T1", "8 420 mm"] and after[1]["rows"][2] == ["T9", ""]
    # a row the registry no longer has: what was typed on it is left out, never moved to another row
    gone = [table(("Relevés", "Readings"), [("Bac", "Tank"), ("Niveau", "Level")], [["T2", None]], blank_rows=2)]
    fill.apply_values(gone, values)
    assert gone[0]["rows"][0] == ["T2", ""] and "8 420 mm" not in str(gone[0]["rows"])


def test_registry_values_of_a_table_are_not_typed_over_and_a_corrected_field_says_so():
    sections = fill.keyed([
        fields(("Escale", "Call"), [F("Destinataire", "Addressed to", "Terminal X")]),
        table(("Heures", "Times"), [("Événement", "Event"), ("Heure", "Time")], [["NOR", "12:00"]], blank_rows=1),
    ])
    places = dict(fill.places(sections))
    assert all(cell["key"] == "" for cell in sections[1]["grid"][0])  # the registry's row: nothing to type
    field_key = sections[0]["items"][0]["key"]
    values = fill.parse(sections, {f"v_{field_key}": "Terminal Y", "v_t-forged": "13:00"})
    assert values == {field_key: "Terminal Y"} and field_key in places
    fill.apply_values(sections, values)
    assert sections[0]["items"][0]["value"] == "Terminal Y" and sections[0]["items"][0]["corrected_from"] == "Terminal X"
    assert sections[1]["rows"][0] == ["NOR", "12:00"]


@pytest.mark.django_db
def test_a_corrected_field_shows_the_registry_value_on_the_filed_form(world):
    call = declared(world)
    sections = forms.keyed_sections(call, "TERMINAL_RECEIPT")
    item = next(i for s in sections if s["kind"] == "fields" for i in s["items"] if i["value"])
    html = forms.render(call, "TERMINAL_RECEIPT", values={item["key"]: "Corrected value"})
    assert "Corrected value" in html and "registry: " + str(item["value"]) in html.replace("&#x27;", "'")


@pytest.mark.django_db
def test_a_box_takes_one_of_the_states_offered(world, client):
    call = declared(world)
    code = next(c for c in forms.FORMS if any(s["kind"] == "checklist" and any(not cell["fixed"] for line in s["lines"] for cell in line["cells"])
                                              for s in forms.keyed_sections(call, c)) and forms.FORMS[c] in forms.available(call, act(world, call, "TER"))
                and forms.FORMS[c].document_type not in ("SSSCL", "BLU_CHECKLIST", "CARGO_SAFETY_CHECKLIST"))
    cell = next(cell for s in forms.keyed_sections(call, code) if s["kind"] == "checklist" for line in s["lines"] for cell in line["cells"])
    login(client, world, "TER")
    url = f"/escales/{call.pk}/formulaires/{code}/remplir/"
    assert client.post(url, {"do": "save", f"v_{cell['key']}": "BOGUS"}).status_code == 200  # shown again as typed, with the refusal
    assert not FormEntry.objects.filter(call=call, values__has_key=cell["key"]).exists()
    assert client.post(url, {"do": "save", f"v_{cell['key']}": "YES"}).status_code == 302
    assert FormEntry.objects.get(call=call, code=code).values[cell["key"]] == "YES"
    assert "✔" in forms.render(call, code, values={cell["key"]: "YES"})


def a_value_for(place: dict, n: int, code: str) -> tuple[str, str]:
    """What a person may type in a place of this kind (v1.10), and what the filed form must then show of it."""
    kind = place["kind"]
    if kind == "box":
        return "YES", "✔"
    if kind == "datetime":
        return "2026-03-04T05:06", "05:06"  # 04/03/2026 05:06 UTC, or 04/03 05:06 in the columns of a log
    if kind == "date":
        return "2026-03-04", "04/03/2026"
    if kind == "time":
        return "05:06", "05:06"
    if kind == "number":
        return f"{n}.5", f"{n}.5"
    if kind == "duration":
        return "1:15", "1:15"
    if kind == "choice" and not place.get("open"):
        chosen = place["choices"][0]
        return chosen[0], chosen[1]
    return f"typed{n}-{code}", f"typed{n}-{code}"


@pytest.mark.django_db
def test_every_form_can_be_completed(world):
    """Each of the standard forms lays out its places, takes typed values of the kind of each place over its
    registry values and renders them — and stays within what one post may carry."""
    call = declared(world)
    for code in forms.FORMS:
        sections = forms.keyed_sections(call, code)
        post, shown, n = {}, [], 0
        for place in fill._places(sections):
            n += 1
            post[f"v_{place['key']}"], expected = a_value_for(place, n, code)
            shown.append(expected)
        assert n == len(list(fill.places(sections)))
        assert n < settings.DATA_UPLOAD_MAX_NUMBER_FIELDS // 4, (code, n)
        values = fill.parse(sections, post)
        # a place posted as the registry filled it (the first choice of a list, when it is the registry's) is no value typed
        as_given = sum(1 for place in fill._places(sections) if place.get("given") == post[f"v_{place['key']}"])
        assert len(values) == n - as_given and as_given <= 2, (code, n, as_given)
        html = forms.render(call, code, values=values)
        for expected in shown:
            assert expected in html, (code, expected)
        assert fill.sections_for(call, code, values)


@pytest.mark.django_db
def test_a_form_grown_to_the_most_still_fits_in_one_post(world):
    """Rows, paragraphs, checks and headings added up to the most each section takes: the page still posts fewer
    fields than the platform accepts in one request (v1.10)."""
    call = declared(world)
    worst = ("", 0)
    for code in forms.FORMS:
        sections = forms.keyed_sections(call, code)
        most = {f"#{what}:{s['skey']}": str(fill.MOST[what]) for s in sections for what in fill.MOST}
        grown = list(fill._places(forms.keyed_sections(call, code, values=most)))
        served = sum(1 for place in grown if place.get("field") and "given" in place)  # what the registry said, posted beside its field
        n = len(grown) + served + len(most)
        worst = max(worst, (code, n), key=lambda x: x[1])
    assert worst[1] < settings.DATA_UPLOAD_MAX_NUMBER_FIELDS, worst


# ------------------------------------------------------------------------------------------------ who files, who signs
@pytest.mark.django_db
def test_signers_are_those_of_the_signature_block_present_on_the_call(world):
    call = declared(world, parties=[(world.orgs.terminal, "TER")])  # no surveyor on this call
    assert fill.signers_for(call, forms.FORMS["TERMINAL_RECEIPT"], "TERMINAL_RECEIPT") == ["TER", "NAV"]
    assert fill.signers_for(call, forms.FORMS["MDH"], "MDH") == ["NAV"]  # one role named twice signs once


@pytest.mark.django_db
def test_two_parties_filing_the_same_form_each_file_their_own(world):
    second = Organization.objects.create(port=world.port, name="Second Surveyor Ltd", allowed_roles=["INS"], email="ops@second.test")
    call = declared(world, parties=[(world.orgs.terminal, "TER"), (world.orgs.surveyor, "INS"), (second, "INS")])
    first = forms.issue(call, act(world, call, "INS"), "ULLAGE")
    from apps.core.models import User
    from apps.registry.services.context import actor_for_call

    user = User.objects.create_user(email="ins2@test.local", password="pw-test-123456", full_name="Second INS", organization=second, roles=["INS"])
    other = actor_for_call(call, user=user, strong_auth=True)
    theirs = forms.issue(call, other, "ULLAGE")
    assert theirs.version == 1 and theirs.previous_id is None and theirs.issuer_org == second
    again = forms.issue(call, act(world, call, "INS"), "ULLAGE")
    assert again.version == 2 and again.previous_id == first.pk
    theirs.refresh_from_db()
    assert theirs.status == "ISSUED"  # never replaced by another party's filing


@pytest.mark.django_db
def test_a_new_edition_starts_from_the_party_s_own_last_one(world):
    call = declared(world)
    ter = act(world, call, "TER")
    key, _label = first_blank_field(call, "HOSES")
    fill.submit(call, ter, fill.open_entry(call, ter, "HOSES"), {f"v_{key}": "Arm 2, 10 inch"})
    nav = master(world, call)
    assert fill.open_entry(call, nav, "HOSES").values == {}  # the ship's edition is its own
    assert fill.open_entry(call, ter, "HOSES").values[key] == "Arm 2, 10 inch"


@pytest.mark.django_db
def test_only_the_roles_of_the_form_fill_it_and_a_draft_stays_with_its_author(world, client):
    call = declared(world)
    login(client, world, "INS")
    assert client.get(f"/escales/{call.pk}/formulaires/HOSES/remplir/").status_code == 404  # not the surveyor's form
    assert client.get(f"/escales/{call.pk}/formulaires/NOPE/remplir/").status_code == 404
    ter = act(world, call, "TER")
    entry = fill.open_entry(call, ter, "HOSES")
    assert fill.current(call, act(world, call, "INS"), "HOSES") is None
    assert fill.current(call, master(world, call), "HOSES") is None  # the ship's access is not the terminal
    with pytest.raises(PermissionRefused):
        fill.save(call, master(world, call), entry, {})
    fill.discard(call, ter, entry)
    assert FormEntry.objects.get(pk=entry.pk).status == "DISCARDED"
    assert fill.current(call, ter, "HOSES") is None


@pytest.mark.django_db
def test_an_empty_form_is_not_filed_and_signing_needs_a_signing_role(world):
    call = declared(world)
    ter = act(world, call, "TER")
    blank = next(code for code, form in forms.FORMS.items() if form in forms.available(call, ter)
                 and not any(i["value"] for s in forms.keyed_sections(call, code) if s["kind"] == "fields" for i in s["items"]))
    with pytest.raises(RuleViolation):
        fill.submit(call, ter, fill.open_entry(call, ter, blank), {})
    assert not call.documents.filter(type__code=forms.FORMS[blank].document_type, generated=True).exists()


@pytest.mark.django_db
def test_the_safety_checklist_is_completed_on_its_own_page(world, client):
    call = declared(world)
    login(client, world, "TER")
    response = client.get(f"/escales/{call.pk}/formulaires/SSSCL/remplir/")
    assert response.status_code == 302 and response["Location"] == f"/escales/{call.pk}/liste-de-controle/"


@pytest.mark.django_db
def test_the_master_completes_a_form_through_the_link(world):
    call = declared(world)
    nav = master(world, call)
    key, _label = first_blank_field(call, "NOR")
    entry = fill.open_entry(call, nav, "NOR")
    doc = fill.submit(call, nav, entry, {f"v_{key}": "Received 14:05"}, sign=True)
    assert doc.issuer_role == "NAV" and "Received 14:05" in body(doc) and doc.issuer_master_id == nav.master.pk
    assert doc.signatures.filter(role="NAV").exists()


@pytest.mark.django_db
def test_the_documents_tab_offers_the_next_version_and_the_cancellation_to_the_issuer(world, client):
    call = declared(world)
    ter = act(world, call, "TER")
    key, _label = first_blank_field(call, "HOSES")
    doc = fill.submit(call, ter, fill.open_entry(call, ter, "HOSES"), {f"v_{key}": "Arm 2"})
    login(client, world, "TER")
    page = client.get(f"/escales/{call.pk}/?tab=documents").content.decode()
    assert f"/escales/{call.pk}/formulaires/HOSES/remplir/" in page and "document_cancel" in page
    login(client, world, "INS")
    page = client.get(f"/escales/{call.pk}/?tab=documents").content.decode()
    assert "document_cancel" not in page
    login(client, world, "TER")
    assert client.post(f"/escales/{call.pk}/action/document_cancel/", {"document_id": doc.pk, "reason": ""}).status_code == 302
    doc.refresh_from_db()
    assert doc.status == "ISSUED"  # a reason is required
    client.post(f"/escales/{call.pk}/action/document_cancel/", {"document_id": doc.pk, "reason": "Wrong arm"})
    doc.refresh_from_db()
    assert doc.status == "CANCELLED" and doc.cancel_reason == "Wrong arm"
    assert "Wrong arm" in client.get(f"/escales/{call.pk}/?tab=documents").content.decode()
