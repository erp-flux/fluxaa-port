"""Versions 1 and 2 of the interface, shown to the client side by side (apps/core/designs.py): the choice is kept on the
device, both read the same data, and neither may serve the pages of the other."""
from __future__ import annotations

from pathlib import Path

import pytest
from django.conf import settings

from apps.core import designs

from .conftest import make_call
from .test_web import login

V1, V2 = "css/fluxaa-v1.css", "css/fluxaa.css"


@pytest.mark.django_db
def test_the_link_opens_a_version_and_the_device_keeps_it(client, settings):
    settings.FLUXAA_DEFAULT_DESIGN = "1"
    first = client.get("/compte/connexion/")
    page = first.content.decode()
    assert V1 in page and V2 not in page and "Version 2" not in page and designs.DESIGN_COOKIE not in first.cookies
    response = client.get("/compte/connexion/?v=2")
    cookie = response.cookies[designs.DESIGN_COOKIE]
    assert V2 in response.content.decode() and cookie.value == "2" and cookie["httponly"] and cookie["samesite"] == "Lax"
    page = client.get("/compte/connexion/").content.decode()  # the next pages stay on it
    assert V2 in page and V1 not in page and "Version 1" not in page
    assert V2 in client.get("/compte/connexion/?v=9").content.decode()  # an unknown value changes nothing
    assert V1 in client.get("/compte/connexion/?v=1").content.decode()
    assert V1 in client.get("/compte/connexion/").content.decode()


@pytest.mark.django_db
def test_the_link_holds_through_the_sign_in(client, settings):
    settings.FLUXAA_DEFAULT_DESIGN = "1"
    response = client.get("/?v=2")
    assert response.status_code == 302 and response.cookies[designs.DESIGN_COOKIE].value == "2"
    assert V2 in client.get(response["Location"]).content.decode()


@pytest.mark.django_db(databases=["default", "secure"])
def test_both_versions_open_the_same_pages_on_the_same_data(client, world):
    call = make_call(world)
    login(client, world, "AGE")
    tabs = [f"/escales/{call.pk}/?tab={tab}" for tab in
            ("apercu", "taches", "jalons", "demandes", "documents", "mesures", "contestations", "echanges", "journal", "parties")]
    for url in ["/", "/escales/", "/escales/nouvelle/", "/navires/", f"/navires/{call.vessel_id}/", "/escales/port/",
                "/escales/port/occupation/", f"/escales/{call.pk}/formulaires/", *tabs]:
        for version, sheet, other in (("1", V1, V2), ("2", V2, V1), ("1", V1, V2)):  # and back: the pages kept in memory stay apart
            client.cookies[designs.DESIGN_COOKIE] = version
            response = client.get(url)
            page = response.content.decode()
            assert response.status_code == 200 and sheet in page and other not in page, (url, version)
            if url.startswith(f"/escales/{call.pk}/?"):
                assert call.vessel.name in page and call.reference in page, (url, version)
    assert designs.current() == settings.FLUXAA_DEFAULT_DESIGN  # nothing of a request is left for the next one


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_field_app_keeps_one_design_for_offline_use(client, world):
    call = make_call(world)
    login(client, world, "AGE")
    client.cookies[designs.DESIGN_COOKIE] = "1"
    page = client.get(f"/escales/{call.pk}/terrain/").content.decode()
    assert V2 in page and V1 not in page


def test_every_page_of_version_1_replaces_a_page_of_version_2():
    root = Path(settings.BASE_DIR)
    for page in (root / "templates_v1").rglob("*.html"):
        assert (root / "templates" / page.relative_to(root / "templates_v1")).exists(), page
