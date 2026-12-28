"""The « Vigie » interface of 1.11: two themes kept on the device, the shell of every page, the dashboard and the head
of a call drawn on a dark panel. What is tested here is what a template or a stylesheet could silently lose: the
choice of theme, the lines of the 72-hour plan, the words that tell a deadline, the classes the two themes hang on."""
from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.template import Context, Template
from django.utils import timezone, translation

from apps.core.context_processors import THEME_COOKIE, THEMES
from apps.planning import services as planning
from apps.registry import views
from apps.registry.models import Berth, PortCall
from apps.registry.services import calls as call_svc
from apps.registry.templatetags import fluxaa as tags

from .conftest import act, force_done, make_call
from .test_web import login

STYLESHEET = Path(settings.BASE_DIR) / "static" / "css" / "fluxaa.css"


# ---------------------------------------------------------------------------------------------------- the theme
@pytest.mark.django_db
def test_the_theme_is_a_cookie_of_the_device_set_without_an_account(client):
    page = client.get("/compte/connexion/").content.decode()
    assert 'data-theme="light"' in page and 'action="/compte/theme/"' in page  # light by default, the choice offered
    response = client.post("/compte/theme/", {"theme": "dark", "next": "/compte/connexion/"})
    assert response.status_code == 302 and response["Location"] == "/compte/connexion/"
    cookie = response.cookies[THEME_COOKIE]
    assert cookie.value == "dark" and cookie["httponly"] and cookie["samesite"] == "Lax" and int(cookie["max-age"]) == 365 * 24 * 3600
    assert 'data-theme="dark"' in client.get("/compte/connexion/").content.decode()
    client.post("/compte/theme/", {"theme": "light"})
    assert 'data-theme="light"' in client.get("/compte/connexion/").content.decode()


@pytest.mark.django_db
def test_the_theme_view_takes_two_values_a_post_and_a_page_of_this_site(client):
    assert THEMES == ("light", "dark")
    assert client.get("/compte/theme/").status_code == 405  # a link cannot change it
    response = client.post("/compte/theme/", {"theme": "sepia", "next": "https://elsewhere.example/"})
    assert response.cookies[THEME_COOKIE].value == "light"  # an unknown value is the default one
    assert response["Location"] == "/"  # and the redirect never leaves the site
    client.cookies[THEME_COOKIE] = "<script>"  # a cookie edited by hand is not written in the page
    page = client.get("/compte/connexion/").content.decode()
    assert 'data-theme="light"' in page and "<script>\"" not in page


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_shell_offers_theme_and_language_and_names_the_reader(client, world):
    login(client, world, "CAP")
    client.cookies[THEME_COOKIE] = "dark"
    page = client.get("/escales/").content.decode()
    assert '<html lang="en" data-theme="dark">' in page and '<body class="app"' in page
    head = page[page.index('<header class="topbar">'):page.index("</header>")]
    for expected in ('class="portcard"', 'class="mainnav"', 'action="/compte/langue/"', 'action="/compte/theme/"',
                     'action="/compte/deconnexion/"', 'name="theme" value="dark" aria-pressed="true"'):
        assert expected in head, expected
    bar = page[page.index('<div class="toolbar">'):page.index('<main id="main">')]
    assert 'class="userchip"' in bar and "User CAP" in bar and "Port Authority" in bar and ">UC<" in bar  # name, organisation, initials
    assert bar.count('<span class="role"') == 1 and ">CAP<" in bar
    client.logout()
    public = client.get("/verifier/").content.decode()
    # 1.12: the public page of verification is a door like the others — the entry layout, no bar of its own.
    assert '<body class="entry"' in public and 'class="toolbar"' not in public and 'data-scene="station"' in public


# ---------------------------------------------------------------------------------------------------- the plan
def bar(left, width, **extra):
    return {"left": left, "width": width, **extra}


def test_bars_that_overlap_take_separate_lines_and_bars_that_follow_share_one():
    first, second, third = bar(0, 40), bar(30, 30), bar(60, 20)
    assert views.plan_lanes([first, second, third]) == 2
    assert (first["lane"], second["lane"], third["lane"]) == (0, 1, 0)  # the third starts after the first ended
    assert (first["top"], second["top"]) == (11, 11 + views.PLAN_LANE)
    assert views.plan_lanes([]) == 1  # an empty row keeps one line


def test_a_bar_too_short_for_a_name_has_it_written_beside_it_and_keeps_that_room():
    late, early, wide = bar(88, 12), bar(5, 3), bar(20, 40)
    views.plan_lanes([late, early, wide])
    assert late["note"] == "before" and late["note_at"] == 12  # written before the bar: its right edge at 100 − 88 %
    assert early["note"] == "after" and early["note_at"] == 8  # written after the bar: from its right edge
    assert wide["note"] == ""
    assert early["room"] == (5, 8 + views.PLAN_NOTE) and late["room"] == (88 - views.PLAN_NOTE, 100)
    neighbour, short = bar(60, 14), bar(80, 10)  # the name of the short one would be written over its neighbour
    assert views.plan_lanes([neighbour, short]) == 2 and short["lane"] != neighbour["lane"]


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_plan_gives_each_row_its_height_and_a_transfer_its_share_already_lived(world):
    now = timezone.now()
    berth = Berth.objects.filter(port=world.port, kind=Berth.Kind.JETTY).first()
    inner = make_call(world)
    PortCall.objects.filter(pk=inner.pk).update(status="IN_OPERATION", berth=berth, ata=now - timedelta(hours=8),
                                                atb=now - timedelta(hours=6), etd=now + timedelta(hours=18))
    outer = make_call(world, eta=now + timedelta(hours=4))
    PortCall.objects.filter(pk=outer.pk).update(status="PLANNED", berth=berth, etb=now + timedelta(hours=6), etd=now + timedelta(hours=30))
    calls = list(PortCall.objects.filter(pk__in=[inner.pk, outer.pk]).select_related("vessel", "berth", "requested_berth"))
    plan = views.build_plan(world.port, calls, now)
    row = next(r for r in plan["rows"] if r["berth"] == berth)
    assert row["lanes"] == 2 and row["height"] == 22 + 2 * views.PLAN_LANE - 6  # the two calls overlap: two lines
    live = next(b for b in row["bars"] if b["op"])
    assert live["elapsed"] == 25.0  # six hours lived of twenty-four
    assert plan["now"] == pytest.approx(16.67, abs=0.01)  # the plan opens twelve hours before now: one sixth of 72 h
    assert all(r["lanes"] >= 1 and r["height"] >= 54 for r in plan["rows"])


@pytest.mark.django_db(databases=["default", "secure"])
def test_a_vessel_alongside_after_her_estimated_departure_still_holds_her_berth(world):
    now = timezone.now()
    berth = Berth.objects.filter(port=world.port, kind=Berth.Kind.JETTY).first()
    call = make_call(world)
    PortCall.objects.filter(pk=call.pk).update(status="IN_OPERATION", berth=berth, ata=now - timedelta(hours=50),
                                               atb=now - timedelta(hours=48), etd=now - timedelta(hours=20))

    def drawn():
        """Her bar on the 72-hour plan, on the plan of the port, and whether an announcement is told of her."""
        call.refresh_from_db()
        board = next(r for r in views.build_plan(world.port, [call], now)["rows"] if r["berth"] == berth)["bars"]
        plan = next(r for r in planning.berth_plan(world.port, now - timedelta(hours=2), now + timedelta(hours=48), world.users["CAP"])
                    if r["berth"] == berth)["items"]
        asked = call_svc.berth_occupation(world.port, berth, now - timedelta(minutes=30), now + timedelta(hours=12))
        return board, plan, asked

    board, plan, asked = drawn()
    assert len(board) == 1 and board[0]["right"] == pytest.approx(16.67, abs=0.01) and board[0]["elapsed"] == 100.0  # up to now
    assert len(plan) == 1 and plan[0]["end"] >= now and asked == [call]
    PortCall.objects.filter(pk=call.pk).update(status="DEPARTED", atd=now - timedelta(hours=20))  # gone: the berth is free
    assert drawn() == ([], [], [])


# ---------------------------------------------------------------------------------------------------- words and marks
def test_a_deadline_is_told_as_a_distance_from_now():
    now = timezone.now()
    assert tags.until(now + timedelta(hours=6, minutes=10), now) == "in 6 h"
    assert tags.until(now + timedelta(minutes=41), now) == "in 41 min"
    assert tags.until(now - timedelta(days=1, hours=2, minutes=5), now) == "1 d 2 h late"
    assert tags.until(now - timedelta(days=3), now) == "3 d late"
    assert tags.until(now + timedelta(seconds=20), now) == "now" and tags.until(None, now) == ""
    assert tags.is_past(now - timedelta(minutes=1), now) and not tags.is_past(now + timedelta(minutes=1), now) and not tags.is_past(None, now)
    with translation.override("fr"):
        assert tags.until(now - timedelta(days=1, hours=2), now) == "retard de 1 j 2 h"
        assert tags.until(now + timedelta(hours=30), now) == "dans 1 j 6 h"


def test_a_long_title_is_set_in_two_parts_and_loses_nothing():
    title = "Decide on the acceptance of the vessel, with its validity and conditions — reason for refusal in N3"
    head, tail = tags.title_parts(title)
    assert head == "Decide on the acceptance of the vessel" and tail == "with its validity and conditions — reason for refusal in N3"
    assert tags.title_parts("Publish the operating limits of the berth (wind, swell, current)") == \
        ("Publish the operating limits of the berth", "wind, swell, current")
    assert tags.title_parts("Close the call") == ("Close the call", "") and tags.title_parts("") == ("", "")
    assert tags.title_parts("Hand over, sign") == ("Hand over, sign", "")  # the opening words are never cut


def test_units_initials_and_icons():
    assert tags.unit_parts("Average waiting at anchorage (h)") == ("Average waiting at anchorage", "h")
    assert tags.unit_parts("Blocking tasks done on time (%)") == ("Blocking tasks done on time", "%")
    assert tags.unit_parts("Open disputes") == ("Open disputes", "")
    assert tags.unit_parts("Share of dead time (established jointly)") == ("Share of dead time (established jointly)", "")  # not a unit
    assert tags.initials("Officier de port TGLFW") == "OP" and tags.initials("Kofi Mensah") == "KM"
    assert tags.initials("cap@test.local") == "CT" and tags.initials("") == "?"
    drawn = Template("{% load fluxaa %}{% icon 'anchor' %}|{% icon 'nothing' %}|{% icon 'bell' 'big' %}").render(Context())
    first, unknown, third = drawn.split("|")
    assert first.startswith('<svg class="ico" viewBox="0 0 24 24" aria-hidden="true" focusable="false">') and unknown == ""
    assert 'class="ico big"' in third
    assert set(re.findall(r'{% icon "([a-z]+)"', "".join(p.read_text(encoding="utf-8") for p in (Path(settings.BASE_DIR) / "templates").rglob("*.html")))) <= set(tags.ICONS)


# ---------------------------------------------------------------------------------------------------- the pages
@pytest.mark.django_db(databases=["default", "secure"])
def test_the_dashboard_tells_the_port_on_one_panel_then_who_is_alongside_and_what_waits(client, world):
    now = timezone.now()
    berth = Berth.objects.filter(port=world.port, kind=Berth.Kind.JETTY).first()
    call = make_call(world)
    force_done(call, ["M0:02", "M0:03", "M0:05"])
    call_svc.declare_call(call, act(world, call, "AGE"))
    PortCall.objects.filter(pk=call.pk).update(status="IN_OPERATION", berth=berth, ata=now - timedelta(hours=9), atb=now - timedelta(hours=6),
                                                t0=now - timedelta(hours=4), etd=now + timedelta(hours=30))  # half of the plan: room for its end
    login(client, world, "CAP")
    page = client.get("/").content.decode()
    hero = page[page.index('<section class="hero on-dark"'):page.index('aria-labelledby="g-alongside"')]
    counted = page[page.index('<div class="statrow">'):page.index('<section class="hero on-dark"')]  # above the plan, on the head of the page
    assert counted.count('<div class="stat ') == 4 and "<b>1</b><span>Alongside / in operation</span>" in counted
    assert counted.count('<div class="stat zero ') == 3 and 'class="plan-nowtag"' in hero and 'class="plan-fill"' in hero
    assert f'<b>{berth.code}</b>' in hero and "estimated departure" in hero
    card = page[page.index('aria-labelledby="g-alongside"'):page.index('aria-labelledby="mytasks"')]
    for expected in (call.vessel.name, call.reference, "Product tanker — Liberia", "Gasoil", "Test Agency", "Passage so far", "Open the file",
                     'class="seg wait"', 'class="seg transfer"'):
        assert expected in card, expected
    assert 'aria-labelledby="g-roads"' not in page and 'aria-labelledby="g-departed"' not in page  # empty groups are counted, not listed
    assert 'id="mytasks"' in page and 'id="kpi-title"' in page and page.count('<div class="kpi"') == 7
    board = page[page.index('class="grid callboard"'):page.index("</table>")]  # every call on one line: hold points, next time
    assert board.count('<tbody aria-labelledby="t-alongside"') == 1 and board.count('<i class="passed">') == 6 and "<b>ETD</b>" in board
    assert "6 of 8 hold points passed" in board and "On time" in board
    fragment = client.get("/", headers={"HX-Request": "true"}).content.decode()
    assert "<html" not in fragment and 'class="hero on-dark"' in fragment  # the minute's refresh brings the body alone


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_head_of_a_call_and_its_hold_points(client, world):
    call = make_call(world)
    login(client, world, "AGE")
    page = client.get(f"/escales/{call.pk}/").content.decode()
    head = page[page.index('<div class="callhead">'):page.index('<nav class="tabs"')]
    for expected in (f'<div class="ref">{call.reference}', f'<h1 class="vessel">{call.vessel.name}</h1>', 'class="chip status st-DRAFT"',
                     '<dl class="callfacts">', '<dt>Cargo</dt>', "Gasoil"):
        assert expected in head, expected
    passage = page[page.index('<section class="passage on-dark"'):page.index('<ol class="gates">')]  # its times, on their own dark panel
    assert 'class="strip-track"' in passage and '<dl class="anchors">' in passage and passage.count("<dt>") == 6
    assert 'class="passage' not in client.get(f"/escales/{call.pk}/?tab=taches").content.decode()  # the overview alone draws it
    gates = page[page.index('<ol class="gates">'):page.index("</ol>")]
    assert gates.count("<li ") == 8 and 'class="hold"' in gates and gates.count('class="node"') == 8
    blocked = page[page.index('<ul class="blocked">'):page.index("</ul>", page.index('<ul class="blocked">'))]
    assert blocked.count("<h3>") == gates.count('class="hold"') and "M0:02" in blocked  # what holds each gate that is held
    assert re.search(r'<span class="chip (done|pending)">\d of \d given</span>', page)
    assert '<div class="callhead">' in client.get(f"/escales/{call.pk}/formulaires/").content.decode()  # the same head on the forms
    assert "on-dark" in client.get(f"/escales/{call.pk}/terrain/").content.decode()  # the field app keeps its dark one


@pytest.mark.django_db(databases=["default", "secure"])
def test_the_title_of_a_page_is_words_never_markup(client, world):
    """The access-code page carried a block of links inside its <title> from 1.9 to 1.10: the tab of the browser read
    « Master's access<div class="entry-links">… ». Seen on a capture of 1.11; no title holds a tag any more."""
    call = make_call(world)
    pages = ["/compte/connexion/", "/bord/", "/verifier/"]
    for path in pages:
        title = re.search(r"<title>(.*?)</title>", client.get(path).content.decode(), re.S).group(1)
        assert "<" not in title and title.strip().endswith("— FLUXAA Port"), (path, title)
    login(client, world, "AGE")
    for path in ["/", "/escales/", f"/escales/{call.pk}/", f"/escales/{call.pk}/formulaires/", f"/escales/{call.pk}/terrain/", "/navires/", "/notifications/", "/compte/",
                 "/rapports/", "/securite/", "/port/planification/", "/finances/bareme/"]:
        response = client.get(path)
        assert response.status_code == 200, path
        title = re.search(r"<title>(.*?)</title>", response.content.decode(), re.S).group(1)
        assert "<" not in title and title.strip().endswith("— FLUXAA Port"), (path, title)


# ---------------------------------------------------------------------------------------------------- the stylesheet
def _block(text: str, selector: str) -> str:
    start = text.index(selector + " {")
    return text[start:text.index("\n}", start)]


def test_the_dark_theme_only_redefines_tokens_the_light_theme_declares():
    text = STYLESHEET.read_text(encoding="utf-8")
    light = set(re.findall(r"(--[a-z0-9-]+):", _block(text, ":root")))
    dark = set(re.findall(r"(--[a-z0-9-]+):", _block(text, ':root[data-theme="dark"], .on-dark')))
    assert len(light) > 50 and dark and dark <= light, sorted(dark - light)
    colours = {name for name in light if name.startswith(("--st-", "--seg-", "--ink", "--surface", "--line"))} | {
        "--paper", "--side", "--raised", "--strong", "--accent", "--cta", "--solid", "--solid-ink", "--est", "--now", "--now-ink", "--booked", "--focus"}
    assert colours <= dark, sorted(colours - dark)  # a colour of the interface left out of the dark theme would stay light
    used = set(re.findall(r"var\((--[a-z0-9-]+)", text))
    assert used <= light, sorted(used - light)  # no rule reads a token nobody declares
    printed = text[text.index("@media print {"):]
    assert ':root, :root[data-theme="dark"], .on-dark {' in printed and "color-scheme: light" in printed  # paper is light


def test_colours_of_the_page_come_from_tokens_after_the_head_of_the_stylesheet():
    """A colour written in full in a rule stays the same in both themes. The few that are meant to — the drawing of the
    sign-in chart, the green of a transfer on the dark plan, white on a solid button — are listed; a new one is a
    choice to make, not an oversight."""
    text = STYLESHEET.read_text(encoding="utf-8")
    body = text[text.index("\n* { box-sizing: border-box; }"):]
    body = re.sub(r"^@media print \{.*\}$", "", body, flags=re.M)  # paper has its own colours: the print rules of one line…
    body = re.sub(r"^@media print \{\n.*?^\}", "", body, flags=re.S | re.M)  # …and the print blocks
    assert len(body.split("\n")) > 900, "the stylesheet was not read as expected"
    found = {}
    for number, line in enumerate(body.split("\n")):
        if line.startswith((".chart .c-", ".entry-", "body.entry")):  # the chart of the entry pages: dark in both themes
            continue
        for colour in re.findall(r"#[0-9A-Fa-f]{3,8}\b", line):
            found.setdefault(colour.upper(), []).append(line.split("{")[0].strip()[:60])
    allowed = {"#FFF", "#000", "#EDD1A3", "#1F7A54", "#2FA36F", "#E4F4EC", "#D9A441", "#C2453A"}
    assert set(found) <= allowed, {c: found[c][:3] for c in set(found) - allowed}
