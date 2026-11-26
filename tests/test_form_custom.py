"""A form made one's own by its issuer, and computed by the platform (v1.10).

The issuer of a standard form rewrites, removes or adds the paragraphs of a statement or a mandate; adds rows to the
tables (the events of a time sheet, the readings of a pumping log, the tanks of a gauging report), checks or tests
to the lists, headings to the sections; corrects a value the registry gave — within what the port allows its role.
Places have a kind (date and time, number, duration, choice from a list) and the computations — a time elapsed, a
quantity, a rate, a total — are made by the server. Nothing of this touches the registry, and the filed document
says what the issuer added, rewrote or corrected."""
from __future__ import annotations

from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.core.models import Organization
from apps.registry.models import DocumentSignature, FormEntry, FormPolicy, FormTemplate, JournalEntry, Milestone
from apps.registry.services import documents as doc_svc
from apps.registry.services import forms
from apps.registry.services import measurements as meas_svc
from apps.registry.services.errors import PermissionRefused, RuleViolation
from apps.registry.services.forms import calc, fill
from apps.registry.services.forms.core import Col, F, checklist, fields, table, text

from .conftest import act, master
from .test_form_fill import body, declared, first_blank_field
from .test_web import login

UTC = dt_timezone.utc


def section(sections, title_en):
    return next(s for s in sections if s["title"][1] == title_en)


def named_cell(s, row, name):
    """The cell of the column called *name* in a row of the grid of a table."""
    return next(c for c in s["grid"][row] if getattr(c["col"], "name", "") == name)


def typed_rows(s):
    """The indexes of the rows a person types in (blank and added), in the grid of a table."""
    return [n for n, row in enumerate(s["grid"]) if row[0]["source"] == "typed"]


def type_row(s, row, **cells) -> dict:
    """The post of one typed row: the value of each named column."""
    return {f"v_{named_cell(s, row, name)['key']}": value for name, value in cells.items()}


def posted_over(sections, values: dict, post: dict) -> dict:
    """What an entry keeps once a page is posted over it — as ``fill.read_post`` does it, without a call: the values
    typed, and nothing for a place put back as the registry or the form gives it."""
    back: set = set()
    kept = {**values, **fill.parse(sections, post, untouched=back)}
    return {key: value for key, value in kept.items() if key not in back}


# ------------------------------------------------------------------------------------------------ kinds of values
def test_a_moment_is_typed_in_the_time_of_the_port_and_kept_in_utc():
    lome, paris = ZoneInfo("Africa/Lome"), ZoneInfo("Europe/Paris")
    assert calc.read("datetime", "2026-11-25T14:00", lome) == "2026-11-25T14:00Z"
    assert calc.read("datetime", "2026-11-25T14:00", paris) == "2026-11-25T13:00Z"   # the port is one hour ahead of UTC
    assert calc.read("datetime", "25/11/2026 14h00", paris) == "2026-11-25T13:00Z"   # the French keyboard
    assert calc.read("datetime", "25/11/2026 14:00 UTC", paris) == "2026-11-25T14:00Z"  # as the registry prints it
    assert calc.show("datetime", "2026-11-25T13:00Z") == "25/11/2026 13:00 UTC"       # printed like the registry
    assert calc.show("datetime", "2026-11-25T13:00Z", short=True) == "25/11 13:00"    # in the columns of a log
    assert calc.for_input("datetime", "2026-11-25T13:00Z", paris) == "2026-11-25T14:00"  # back in the input: port time
    with pytest.raises(calc.Unreadable):
        calc.read("datetime", "31/02/2026 10:00")


def test_numbers_durations_dates_and_times_are_read_whatever_the_keyboard():
    assert calc.read("number", "1 234,50") == "1234.50" and calc.read("number", "1234.5") == "1234.5"
    assert calc.read("duration", "1h30") == "1:30" and calc.read("duration", "1:05") == "1:05"
    assert calc.read("duration", "90 min") == "1:30" and calc.read("duration", "1,5") == "1:30"
    assert calc.read("date", "04/03/2026") == "2026-03-04" and calc.read("time", "5h06") == "05:06"
    for kind, wrong in (("number", "beaucoup"), ("duration", "long"), ("date", "32/01/2026"), ("time", "25:00")):
        with pytest.raises(calc.Unreadable):
            calc.read(kind, wrong)
    assert calc.read("number", "") == ""  # nothing typed is nothing kept


def test_a_label_in_the_two_languages_of_a_paper_names_an_organisation_once():
    assert calc.both("navire", "ship") == "navire / ship" and calc.both("VCF", "VCF") == "VCF"
    assert calc.both("Dépôt SA — Capitainerie", "Dépôt SA — Harbour master") == "Dépôt SA — Capitainerie / Harbour master"
    assert calc.show("choice", "CAP:3", [("CAP:3", "Dépôt SA — Capitainerie", "Dépôt SA — Harbour master")]) == "Dépôt SA — Capitainerie / Harbour master"
    assert calc.show("choice", "CAP:3", [("CAP:3", "Dépôt SA — Capitainerie", "Dépôt SA — Harbour master")], "en") == "Dépôt SA — Harbour master"


def test_what_the_registry_prints_is_read_back_for_the_computations():
    assert calc.sniff("25/11/2026 14:00 UTC") == datetime(2026, 11, 25, 14, 0, tzinfo=UTC)
    assert calc.sniff("1:35") == timedelta(hours=1, minutes=35)
    assert calc.sniff("12 500,250 MT") == Decimal("12500.250") and calc.sniff("+0.482 %") == Decimal("0.482")
    assert calc.sniff("Gasoil") is None


# ------------------------------------------------------------------------------------------------ computations
def test_a_computation_is_a_small_expression_never_a_program():
    values = {"start": datetime(2026, 11, 25, 14, 0, tzinfo=UTC), "end": datetime(2026, 11, 25, 15, 30, tzinfo=UTC),
              "moved": Decimal("900"), "prev.total": Decimal("100"), "c": [timedelta(hours=1), None, timedelta(minutes=30)], "s": ["SHORE", "SHIP", "SHORE"]}
    assert calc.evaluate("elapsed(start, end)", values.get) == timedelta(hours=1, minutes=30)
    assert calc.evaluate("div(moved, hours(elapsed(start, end)))", values.get) == Decimal("600")
    assert calc.evaluate("acc(prev.total, moved)", values.get) == Decimal("1000")
    assert calc.evaluate("hours(sumif(c, s, 'SHORE'))", values.get) == Decimal("1.5")
    assert calc.evaluate("pct(moved, prev.total)", values.get) == Decimal("800")
    assert calc.evaluate("within(moved, 800, 1000)", values.get) is calc.WITHIN
    assert calc.evaluate("within(moved, missing, 800)", values.get) is calc.OUTSIDE
    assert calc.evaluate("within(moved, missing, missing)", values.get) is None  # no limit, nothing to say
    # what cannot be computed is left empty: a missing value, an end before its start, a division by nothing
    assert calc.evaluate("elapsed(end, start)", values.get) is None
    assert calc.evaluate("div(moved, sub(moved, moved))", values.get) is None
    assert calc.evaluate("add(moved, missing)", values.get) is None
    # the value of a column on the last row where it and other columns all hold something: two sides of a log are
    # set against each other at a reading both took, not at the last of each
    log = {"at": [10, 11, 12, 13], "shore": [Decimal("0"), Decimal("1000"), Decimal("2000"), Decimal("3000")], "ship": [Decimal("0"), Decimal("990"), None, None]}
    assert calc.evaluate("lastwhere(shore, ship)", log.get) == Decimal("1000") and calc.evaluate("lastwhere(ship, shore)", log.get) == Decimal("990")
    assert calc.evaluate("lastwhere(at, shore, ship)", log.get) == 11 and calc.evaluate("lastwhere(at, shore)", log.get) == 13
    assert calc.evaluate("lastwhere(at, missing)", log.get) is None and calc.evaluate("lastwhere(ship, c)", {**log, "c": [None] * 4}.get) is None
    # a density is t/m³ (or kg/m³): an API gravity is never multiplied into a weight
    assert calc.FUNCTIONS["tm3"](Decimal("0.845")) == Decimal("0.845") and calc.FUNCTIONS["tm3"](Decimal("845")) == Decimal("0.845")
    assert calc.FUNCTIONS["tm3"](Decimal("35.2")) is None
    for wrong in ("__import__('os')", "elapsed(start", "start + end", "unknown(start)", "1e9"):
        with pytest.raises(ValueError):
            calc.parse(wrong)


@pytest.mark.django_db
def test_every_computation_of_every_form_reads_places_that_exist(world):
    """A computation names the places it reads: columns of its own table (those computed stand before it — a column
    the person may type instead, *free*, may be read before: it is then read as typed), the row before (``prev.``),
    the nearest row above where a column is filled (``above.``), the named fields of the form, columns of the named
    tables. A wrong name would leave a place silently empty on a port: it fails here instead."""
    call = declared(world, operations=("M1", "M4"))
    seen = 0
    for code in forms.FORMS:
        sections = forms.keyed_sections(call, code)
        field_names = {i["name"] for s in sections if s["kind"] == "fields" for i in s["items"] if i.get("name")}
        tables = {s["name"]: {c.name for c in s["columns"] if c.name} for s in sections if s["kind"] == "table" and s.get("name")}
        for s in sections:
            if s["kind"] == "table":
                names = [c.name for c in s["columns"]]
                assert len([n for n in names if n]) == len({n for n in names if n}), (code, "a column name used twice")
                if s.get("order_by"):
                    assert s["order_by"] in names, (code, s["order_by"])
                for ci, col in enumerate(s["columns"]):
                    assert not col.total or col.total in calc.TOTALS, (code, col.total)
                    if not col.calc:
                        continue
                    seen += 1
                    for name in calc.names(col.calc):
                        if name.startswith("above."):
                            for part in name[6:].split("."):
                                assert part in names, (code, col[1], name)
                            continue
                        bare = name[5:] if name.startswith("prev.") else name
                        if bare not in names:
                            assert not name.startswith("prev.") and bare in field_names, (code, col[1], name)
                            continue
                        read = s["columns"][names.index(bare)]
                        if not name.startswith("prev.") and read.calc and not read.free and bare != col.name:
                            assert names.index(bare) < ci, (code, col[1], f"{name} is computed after it")
            elif s["kind"] == "fields":
                for item in s["items"]:
                    if item.get("calc"):
                        seen += 1
                        for name in calc.names(item["calc"]):
                            if "." in name:
                                table_name, column = name.split(".", 1)
                                assert column in tables.get(table_name, ()), (code, item["en"], name)
                            else:
                                assert name in field_names, (code, item["en"], name)
    assert seen >= 30  # the time sheet, the pumping log, the gauging and tank reports, the certificates, the tallies


# ------------------------------------------------------------------------------------------------ the engine, on its own
def stops_table(rows, **kwargs):
    return table(("Arrêts", "Stoppages"),
                 [Col("N°", "No.", name="n", kind="number", decimals=0, always=True, calc="add(ifblank(prev.n, 0), 1)"),
                  Col("Du", "From", name="start", kind="datetime"), Col("Au", "To", name="end", kind="datetime"),
                  Col("Durée", "Elapsed", name="elapsed", kind="duration", calc="elapsed(start, end)", total="sum"),
                  Col("Compté", "Counted", name="counted", kind="duration", total="sum"),
                  Col("Imputable à", "Attributable to", name="side", kind="choice", choices=[("SHIP", "navire", "ship"), ("SHORE", "terre", "shore")]),
                  ("Description", "Description")], rows, name="stops", order_by="start", source="jalons INTERRUPTION du registre", **kwargs)


REGISTRY_STOP = ["1", "25/11/2026 16:00 UTC", "25/11/2026 16:40 UTC", "0:40", "0:40", "terre / shore", "Changement de bac"]


def test_rows_added_to_a_table_of_the_registry_are_ordered_numbered_computed_and_marked():
    sections = [stops_table([list(REGISTRY_STOP)]),
                fields(("Récapitulatif", "Summary"), [
                    F("Retards comptés (h)", "Delays counted (h)", "0.67", kind="number", decimals=2, calc="hours(sum(stops.counted))"),
                    F("dont terre (h)", "of which shore (h)", kind="number", decimals=2, calc="hours(sumif(stops.counted, stops.side, 'SHORE'))")])]
    assert not typed_rows(fill.keyed(sections)[0])  # no row is offered until the person asks for some
    values = fill.grow(sections, {}, "rows", sections[0]["skey"])
    s = fill.keyed(sections, values)[0]
    first, second = typed_rows(s)[:2]
    post = {**type_row(s, first, start="2026-11-25T14:00", end="2026-11-25T15:30", counted="1h30", side="SHIP"),
            **type_row(s, second, start="2026-11-25T18:00", end="2026-11-25T18:20", counted="0:20", side="SHORE")}
    values = {**values, **fill.parse(sections, post)}
    stops, summary = fill.apply_values(sections, values)
    printed = [[c["text"] for c in row["cells"]] for row in stops["printed"]]
    # in the order of the times: the row typed at 14:00 stands before the stoppage of the registry (16:00)
    assert [row[0] for row in printed] == ["1", "2", "3", ""]
    assert printed[0][1:6] == ["25/11/2026 14:00 UTC", "25/11/2026 15:30 UTC", "1:30", "1:30", "navire / ship"]
    assert printed[1][1:5] == REGISTRY_STOP[1:5] and printed[2][3] == "0:20"
    assert printed[3][2:5] == ["Total", "2:30", "2:30"]  # the foot of the columns, named in the column before them
    assert [row["added"] for row in stops["printed"]] == [True, False, True, False] and stops["has_added"]
    # the fields computed from the table: the registry said 0.67 h, the document says what it counts — and shows both
    counted, shore = summary["items"]
    assert counted["value"] == "2.50" and counted["corrected_from"] == "0.67" and shore["value"] == "1.00"
    html_marks = fill.said([stops, summary])
    assert html_marks["counts"]["rows_added"] == 2 and "2 ligne(s) ajoutée(s)" in html_marks["fr"]


def test_rows_typed_in_a_table_the_registry_does_not_fill_are_not_marked():
    sections = [table(("Citernes", "Tanks"), [("Citerne", "Tank"), Col("GOV", "GOV", name="gov", kind="number", total="sum")], [], blank_rows=2)]
    s = fill.keyed(sections)[0]
    values = fill.parse(sections, {f"v_{s['grid'][0][0]['key']}": "1P", f"v_{s['grid'][0][1]['key']}": "100,5",
                                   f"v_{s['grid'][1][0]['key']}": "1S", f"v_{s['grid'][1][1]['key']}": "200"})
    s = fill.apply_values(sections, values)[0]
    assert not s["has_added"] and [r["added"] for r in s["printed"]] == [False, False, False]
    assert [c["text"] for c in s["printed"][-1]["cells"]] == ["Total", "300.5"] and len(s["blank"]) == 0


def test_a_value_of_the_registry_is_corrected_only_once_the_table_is_opened_and_the_document_shows_both():
    sections = [stops_table([list(REGISTRY_STOP)])]
    s = fill.keyed(sections)[0]
    end = named_cell(s, 0, "end")
    assert end["fixed"] and end["key"] == "" and end["amend_key"]
    assert end["amend_key"] not in dict(fill.places(sections))  # closed: the registry value is not a place to type in
    values = {f"#amend:{s['skey']}": "1"}
    assert end["amend_key"] in dict(fill.places(fill.keyed(sections, values)))
    values.update(fill.parse(sections, {f"v_{end['amend_key']}": "2026-11-25T17:00"}))
    s = fill.apply_values(sections, values)[0]
    row = s["printed"][0]["cells"]
    assert row[2]["text"] == "25/11/2026 17:00 UTC" and row[2]["was"] == "25/11/2026 16:40 UTC"
    assert row[3]["text"] == "1:00" and row[3]["was"] == "0:40"  # the duration follows the correction, and says so
    assert row[4]["text"] == "0:40" and not row[4]["was"]          # the delay counted is the registry's: untouched
    assert s["has_amended"] and fill.changes([s])["corrections"] == 2
    # retyping the registry's own value withdraws the correction: nothing is kept for the place
    values = posted_over(sections, values, {f"v_{end['amend_key']}": "2026-11-25T16:40"})
    assert end["amend_key"] not in values and not fill.apply_values(sections, values)[0]["has_amended"]


def test_the_standard_rows_of_a_form_are_not_the_registry_s():
    """The tests of a certificate, the categories of a receipt are the standard content of the form: a row added to
    them is simply a row of the document, and a standard value changed is printed with the standard one — the word
    "registry" is kept for what the registry gave."""
    sections = [table(("Essais", "Tests"), [("Caractéristique", "Property"), ("Méthode", "Method"), ("Résultat", "Result")],
                      [["Point d'éclair", "ISO 2719", None]], blank_rows=1)]
    s = fill.keyed(sections, {})[0]
    assert not s["registry"] and s["can_amend"]
    values = {f"#amend:{s['skey']}": "1"}
    s = fill.keyed(sections, values)[0]
    values.update(fill.parse(sections, {f"v_{s['grid'][0][1]['amend_key']}": "ASTM D93", f"v_{s['grid'][0][2]['key']}": "62",
                                        f"v_{s['grid'][1][0]['key']}": "Conductivité", f"v_{s['grid'][1][2]['key']}": "210"}))
    s = fill.apply_values(sections, values)[0]
    assert [r["added"] for r in s["printed"]] == [False, False] and not s["has_added"]
    assert s["printed"][0]["cells"][1] == {"text": "ASTM D93", "was": "ISO 2719", "calc": False, "css": ""}
    assert fill.changes([s])["standard_changed"] == 1 and fill.changes([s])["corrections"] == 0 and fill.changes([s])["rows_added"] == 0
    assert "1 valeur(s) standard du formulaire modifiée(s)" in fill.said([s])["fr"]
    # a table that names its source is the registry's, even empty; one may also say so
    assert fill.keyed([table(("A", "A"), [("x", "x")], [], source="jalons")])[0]["registry"]
    assert not fill.keyed([table(("A", "A"), [("x", "x")], [], source="saisie", fed=False)])[0]["registry"]


def test_a_computed_place_declared_free_may_be_typed_and_what_is_typed_wins():
    sections = [table(("Citernes", "Tanks"), [("Citerne", "Tank"), Col("GOV", "GOV", name="gov", kind="number"), Col("VCF", "VCF", name="vcf", kind="number"),
                                               Col("Densité", "Density", name="density", kind="number"),
                                               Col("GSV", "GSV", name="gsv", kind="number", decimals=3, total="sum", free=True, calc="mul(gov, vcf)"),
                                               Col("Masse", "Weight", name="weight", kind="number", decimals=3, total="sum", free=True, calc="mul(gsv, tm3(density))")],
                      [], blank_rows=3, name="tanks"),
                fields(("Totaux", "Totals"), [F("GSV total", "Total GSV", kind="number", decimals=3, free=True, calc="sum(tanks.gsv)")])]
    s = fill.keyed(sections)[0]
    post = {**type_row(s, 0, gov="5342,100", vcf="0.98241", density="0.8412"),
            **type_row(s, 1, gov="1000", vcf="0.98", density="845", gsv="975.5"),   # the GSV read from the ship's tables; kg/m³
            **type_row(s, 2, gov="2000", vcf="0.99", density="35.2")}                # an API gravity: no weight is computed from it
    tanks, totals = fill.apply_values(sections, fill.parse(sections, post))
    rows = [[c["text"] for c in row["cells"]] for row in tanks["printed"]]
    assert rows[0][4:] == ["5248.132", "4414.729"]             # 5342.100 × 0.98241, then the GSV printed × 0.8412
    assert rows[1][4:] == ["975.5", "824.298"]                 # typed GSV kept as typed; 975.5 × 0.845
    assert rows[2][4:] == ["1980.000", ""]
    assert named_cell(tanks, 1, "gsv")["hint"] == "980.000"   # the computation is shown beside what was typed
    assert rows[3][4] == "8203.632" and totals["items"][0]["value"] == "8203.632"
    typed_total = {f"v_{totals['items'][0]['key']}": "8200"}
    assert fill.apply_values(sections, {**fill.parse(sections, post), **fill.parse(sections, typed_total)})[1]["items"][0]["value"] == "8200"


def test_a_computed_number_is_written_like_the_values_of_the_registry_in_its_column():
    sections = [table(("Relevés", "Readings"), [Col("Heure", "Time", name="at", kind="datetime", short=True),
                                                 Col("Terre", "Shore", name="shore", kind="number"), Col("Bord", "Ship", name="ship", kind="number"),
                                                 Col("Écart %", "Deviation %", kind="number", decimals=3, signed=True, suffix=" %", alert=Decimal("0.3"), calc="pct(shore, ship)")],
                      [[datetime(2026, 11, 25, 13, 38, tzinfo=UTC), "1844.0", "1843.0", "+0.054 %"]], blank_rows=2, order_by="at")]
    s = fill.keyed(sections)[0]
    assert s["grid"][0][0]["value"] == "25/11 13:38"  # a moment of the registry, written short as the logs do
    post = {**type_row(s, 1, at="2026-11-25T14:38", shore="1010", ship="1000"), **type_row(s, 2, at="2026-11-25T12:38", shore="995", ship="1000")}
    rows = [[c["text"] for c in row["cells"]] for row in fill.apply_values(sections, fill.parse(sections, post))[0]["printed"]]
    assert [r[0] for r in rows] == ["25/11 12:38", "25/11 13:38", "25/11 14:38"]
    assert [r[3] for r in rows] == ["-0.500 % !", "+0.054 %", "+1.000 % !"]  # signed, with its unit; "!" beyond the tolerance


def test_paragraphs_are_rewritten_removed_added_and_the_document_says_which_are_the_issuer_s():
    sections = [text(("Déclaration", "Statement"), [("Premier paragraphe.", "First paragraph."), ("Second paragraphe.", "Second paragraph.")])]
    s = fill.keyed(sections)[0]
    first, second = s["blocks"]
    values = fill.parse(sections, {f"v_{first['fr_key']}": "Ma rédaction.", f"v_{first['en_key']}": "First paragraph.",   # French rewritten only
                                   f"v_{second['fr_key']}": "", f"v_{second['en_key']}": ""})                            # emptied: removed
    values = fill.grow(sections, values, "pars", s["skey"])
    added = fill.keyed(sections, values)[0]["blocks"][-1]
    assert added["extra"]
    values.update(fill.parse(sections, {f"v_{added['fr_key']}": "Paragraphe ajouté.\nSur deux lignes.", f"v_{added['en_key']}": ""}))
    s = fill.apply_values(sections, values)[0]
    # a paragraph rewritten in one language only is printed in that language: the standard text of the other would say something else
    assert s["printed"] == [{"fr": "Ma rédaction.", "en": "", "own": True}, {"fr": "Paragraphe ajouté.\nSur deux lignes.", "en": "", "own": True}]
    assert s["blocks"][0]["stale"] == "en" and s["blocks"][1]["removed"] and s["has_own"]
    assert fill.changes([s]) == {"rows_added": 0, "paragraphs_own": 2, "paragraphs_removed": 1, "checks_added": 0, "headings_added": 0, "corrections": 0,
                                 "standard_changed": 0}
    # the standard wording typed again — with other spaces or line ends — is the standard wording: nothing is kept
    values = posted_over(sections, values, {f"v_{first['fr_key']}": "Premier  paragraphe.\r\n"})
    assert first["fr_key"] not in values and first["en_key"] not in values
    assert fill.apply_values(sections, values)[0]["printed"][0] == {"fr": "Premier paragraphe.", "en": "First paragraph.", "own": False}


def test_checks_and_headings_are_added_and_marked_as_the_issuer_s():
    sections = [checklist(("Essais", "Tests"), [("Étanchéité", "Tightness")]), fields(("Parties", "Parties"), [F("Terminal", "Terminal", "Depot")])]
    values = fill.grow(sections, fill.grow(sections, {}, "items", fill.keyed(sections)[0]["skey"]), "fields", sections[1]["skey"])
    checks, heads = fill.keyed(sections, values)
    line, extra = checks["lines"][-1], heads["extra"][0]
    values.update(fill.parse(sections, {f"v_{line['fr_key']}": "Essai du coupleur de rupture", f"v_{line['cells'][0]['key']}": "YES",
                                        f"v_{line['remark_key']}": "à 12 bar", f"v_{extra['label_key']}": "Courtier", f"v_{extra['value_key']}": "Brokers SA"}))
    checks, heads = fill.apply_values(sections, values)
    assert checks["items"][-1] == {"fr": "Essai du coupleur de rupture", "en": "Essai du coupleur de rupture", "marks": ["✔", "☐"], "remark": "à 12 bar", "own": True}
    assert not checks["items"][0]["own"] and len(checks["items"]) == 2  # the second check offered was not named: not printed
    assert heads["printed"][-1]["fr"] == "Courtier" and heads["printed"][-1]["value"] == "Brokers SA" and heads["printed"][-1]["own"]
    assert fill.changes([checks, heads])["checks_added"] == 1 and fill.changes([checks, heads])["headings_added"] == 1


def test_a_port_that_allows_nothing_leaves_the_form_as_it_was_before():
    sections = [stops_table([list(REGISTRY_STOP)], blank_rows=1), text(("Déclaration", "Statement"), [("Un.", "One.")]),
                checklist(("Essais", "Tests"), [("Étanchéité", "Tightness")]), fields(("Parties", "Parties"), [F("Terminal", "Terminal", "Depot"), F("Courtier", "Broker")])]
    asked = {f"#{what}:{s['skey']}": "5" for s in fill.keyed(sections) for what in fill.MOST} | {f"#amend:{fill.keyed(sections)[0]['skey']}": "1"}
    stops, statement, checks, parties = fill.keyed(sections, asked, fill.STRICT)
    assert len(typed_rows(stops)) == 1 and not stops["can_add"] and not stops["amending"]      # the blank row of the form, no more
    assert not statement["can_edit"] and all(not b["fr_key"] for b in statement["blocks"]) and len(statement["blocks"]) == 1
    assert not checks["can_add"] and len(checks["lines"]) == 1 and parties["extra"] == []
    assert parties["items"][0]["locked"] and not parties["items"][1]["locked"]  # the registry's value is read, the blank is typed
    keys = dict(fill.places(sections))
    assert parties["items"][0]["key"] not in keys and parties["items"][1]["key"] in keys
    # a value posted for a place the role may not use is not read — whatever the page sent
    forged = {f"v_{parties['items'][0]['key']}": "Autre dépôt", f"v_{named_cell(stops, 0, 'end')['amend_key']}": "2026-11-25T17:00"}
    assert fill.parse(sections, forged) == {}
    assert fill.apply_values(sections, {parties["items"][0]["key"]: "Autre dépôt"}, fill.STRICT)[3]["items"][0]["value"] == "Depot"


def test_added_places_have_a_limit_and_a_page_opened_earlier_never_takes_rows_back():
    sections = [stops_table([])]
    skey = fill.keyed(sections)[0]["skey"]
    values = {}
    for _ in range(40):
        try:
            values = fill.grow(sections, values, "rows", skey)
        except RuleViolation:
            break
    assert values[f"#rows:{skey}"] == str(fill.MOST["rows"])
    with pytest.raises(RuleViolation):
        fill.grow(sections, values, "rows", skey)
    with pytest.raises(RuleViolation):
        fill.grow(sections, values, "rows", "s-unknown")
    assert fill.parse_counts(sections, {f"n_rows_{skey}": "999999"})[f"#rows:{skey}"] == str(fill.MOST["rows"])


# ------------------------------------------------------------------------------------------------ what the port allows
@pytest.mark.django_db
def test_the_port_says_what_each_role_may_do_on_each_form(world):
    port = world.port
    assert fill.policy_for(port, "TIME_SHEET", ["AGE"]) == fill.FULL  # no rule: everything is allowed
    FormPolicy.objects.create(port=port, form_code="", role="", allow_amend=False)                      # every form, every role
    FormPolicy.objects.create(port=port, form_code="", role="NAV", allow_amend=False, allow_texts=False)  # the ship, on every form
    FormPolicy.objects.create(port=port, form_code="TIME_SHEET", role="", allow_amend=False, allow_rows=False)
    FormPolicy.objects.create(port=port, form_code="TIME_SHEET", role="AGE", allow_amend=True)          # the agency, on the time sheet
    assert fill.policy_for(port, "TIME_SHEET", ["AGE"]) == fill.FULL
    assert not fill.policy_for(port, "TIME_SHEET", ["TER"]).rows and fill.policy_for(port, "TIME_SHEET", ["TER"]).texts
    assert not fill.policy_for(port, "NOR", ["NAV"]).texts and fill.policy_for(port, "NOR", ["NAV"]).rows
    assert fill.policy_for(port, "NOR", ["AGE"]).texts and not fill.policy_for(port, "NOR", ["AGE"]).amend
    # a person holding two issuing roles has what either allows
    both = fill.policy_for(port, "TIME_SHEET", ["TER", "AGE"])
    assert both.rows and both.amend


@pytest.mark.django_db
def test_the_screen_and_the_filing_follow_the_rule_of_the_port(world, client):
    call = declared(world)
    FormPolicy.objects.create(port=world.port, form_code="NOR", role="AGE", allow_texts=False, allow_amend=False, allow_templates=False)
    age = act(world, call, "AGE")
    sections = fill.sections_for(call, "NOR", {}, age)
    statement = section(sections, "Statement")
    vessel = section(sections, "Vessel and call")["items"][0]
    assert not statement["can_edit"] and vessel["locked"]
    login(client, world, "AGE")
    page = client.get(f"/escales/{call.pk}/formulaires/NOR/remplir/").content.decode()
    assert f'name="v_{vessel["key"]}"' not in page and "lockedvalue" in page and "<textarea" in page  # the remarks stay typed
    assert "Add a paragraph" not in page and 'value="model:keep"' not in page
    # the master, whom no rule restricts, rewrites the statement of the same form
    nav = master(world, call)
    assert section(fill.sections_for(call, "NOR", {}, nav), "Statement")["can_edit"]
    # a forged post changes nothing of what the role may not touch
    entry = fill.open_entry(call, age, "NOR")
    block = fill.keyed(forms.keyed_sections(call, "NOR"))[2]["blocks"][0]
    fill.save(call, age, entry, {f"v_{vessel['key']}": "MT FORGED", f"v_{block['fr_key']}": "Texte forgé."})
    entry.refresh_from_db()
    assert entry.values == {}
    with pytest.raises(PermissionRefused):
        fill.add_places(call, age, entry, {}, "pars", statement["skey"])
    with pytest.raises(PermissionRefused):
        fill.keep_model(call, age, entry, {}, "Notre NOR")


# ------------------------------------------------------------------------------------------------ the forms, filed
@pytest.mark.django_db
def test_the_time_sheet_takes_events_added_by_its_issuer_and_computes_durations_and_totals(world):
    call = declared(world)
    age = act(world, call, "AGE")
    entry = fill.open_entry(call, age, "TIME_SHEET")
    sections = fill.sections_for(call, "TIME_SHEET", entry.values, age)
    activities, stops = section(sections, "B · Standard activities"), section(sections, "C · Non-standard activities and stoppages")
    assert named_cell(stops, 0, "side")["kind"] == "choice" and [c[0] for c in named_cell(stops, 0, "side")["col"].choices] == ["SHIP", "SHORE", "THIRD", "WEATHER"]
    entry = fill.add_places(call, age, entry, {}, "rows", activities["skey"])
    sections = fill.sections_for(call, "TIME_SHEET", entry.values, age)
    activities, stops, summary = section(sections, "B · Standard activities"), section(sections, "C · Non-standard activities and stoppages"), section(sections, "E · Time summary")
    b_row, (c1, c2) = typed_rows(activities)[0], typed_rows(stops)[:2]
    t0, t1 = (i for i in summary["items"] if i.get("name") in ("t0", "t1"))
    operation = next(c for c in activities["grid"][b_row] if c["en"] == "Operation")
    post = {**type_row(activities, b_row, start="2026-11-24T08:00", end="2026-11-24T09:15"), f"v_{operation['key']}": "Inspection des citernes / Tank inspection",
            **type_row(stops, c1, start="2026-11-24T20:00", end="2026-11-24T21:30", counted="1:30", side="SHORE"),
            **type_row(stops, c2, start="2026-11-24T12:00", end="2026-11-24T12:45", counted="0h45", side="SHIP"),
            f"v_{t0['key']}": "2026-11-24T10:00", f"v_{t1['key']}": "2026-11-25T10:00"}
    doc = fill.submit(call, age, entry, post)
    html = body(doc)
    # the activity added after the ten of the registry: numbered 11, its duration computed, marked as absent from the registry
    assert "<td class=\"num\"><span class=\"mark\">＋</span>11</td>" in html and "24/11/2026 08:00 UTC" in html and ">1:15<" in html
    assert "Inspection des citernes / Tank inspection" in html
    # the stoppages in the order of the times, their totals, and the summary computed from them
    assert html.index("24/11/2026 12:00 UTC") < html.index("24/11/2026 20:00 UTC")
    assert "navire / ship" in html and "terre / shore" in html and ">2:15<" in html
    printed = {i["en"]: i["value"] for i in section(fill.sections_for(call, "TIME_SHEET", entry.values, age), "E · Time summary")["items"]}
    assert printed["Total delays counted (h)"] == "2.25" and printed["of which attributable to shore (h)"] == "1.50"
    assert printed["Total net operating time (h)"] == "21.75"  # 24 h of operation − 2.25 h counted
    assert "ligne ajoutée par l'émetteur du document, absente du registre" in html and "Calculé par la plateforme" in html
    assert "Contenu adapté par l'émetteur" in html and "3 ligne(s) ajoutée(s)" in html
    # nothing of this entered the registry, and the journal says what the issuer made of the form
    assert not Milestone.objects.filter(call=call, type__code__startswith="INTERRUPTION").exists()
    filed = JournalEntry.objects.filter(call=call, action="form.submitted").latest("seq")
    assert filed.payload["rows_added"] == 3 and "3 ligne(s) ajoutée(s)" in filed.summary_fr and "3 row(s) added" in filed.summary_en


@pytest.mark.django_db
def test_the_pumping_log_computes_the_quantity_the_rate_and_the_deviations_of_the_rows_added(world):
    call = declared(world)
    ter = act(world, call, "TER")
    entry = fill.add_places(call, ter, fill.open_entry(call, ter, "PUMPING_LOG"), {}, "rows", section(forms.keyed_sections(call, "PUMPING_LOG"), "Hourly readings — ship and shore")["skey"])
    readings = section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), "Hourly readings — ship and shore")
    r1, r2, r3 = typed_rows(readings)[:3]
    post = {**type_row(readings, r1, at="2026-11-25T10:00", shore_cum="0", ship_cum="0", shore_p="6,2"),
            **type_row(readings, r2, at="2026-11-25T11:00", shore_cum="1200", ship_cum="1195", shore_p="6.4"),
            **type_row(readings, r3, at="2026-11-25T13:00", shore_cum="3700", ship_cum="3650", shore_moved="2499")}  # typed: it wins
    entry = fill.save(call, ter, entry, post)
    sections = fill.sections_for(call, "PUMPING_LOG", entry.values, ter)
    rows = [{c["col"].name or n: c["text"] for n, c in enumerate(row)} for row in section(sections, "Hourly readings — ship and shore")["ordered"]]
    assert rows[1]["shore_moved"] == "1200.000" and rows[1]["shore_rate"] == "1200.00" and rows[1]["ship_moved"] == "1195.000" and rows[1]["dev"] == "5.000"
    assert rows[2]["shore_moved"] == "2499" and rows[2]["shore_rate"] == "1249.50" and rows[2]["ship_moved"] == "2455.000"  # two hours since the reading before
    assert rows[1][10] == "+0.418 % !" and rows[2][11] == "+1.370 % !"  # beyond the tolerance of the port: flagged, never decided
    totals = {i["en"]: i["value"] for i in section(sections, "Totals")["items"]}
    assert totals["Shore cumulated (m³)"] == "3700.000" and totals["Ship cumulated (m³)"] == "3650.000"
    assert totals["Cumulated deviation shore − ship (m³)"] == "50.000" and totals["Duration of the pumping logged"] == "3:00"
    foot = section(sections, "Hourly readings — ship and shore")["total_cells"]
    assert foot[0]["text"] == "Bilan / Summary" and foot[1]["text"] == "moy. / avg 6.30" and foot[4]["text"] == "dernier / last 3700.000"
    assert not call.pumping_log.exists()  # rows of the document, not readings of the registry
    log = section(sections, "Hourly readings — ship and shore")
    # the log is the registry's, even when the registry holds no reading yet: every row typed is said absent from it
    assert log["has_added"] and [r["added"] for r in log["printed"]] == [True, True, True, False]


@pytest.mark.django_db
def test_a_quantity_is_counted_since_the_reading_before_it_on_the_same_side(world):
    """A row where one side read nothing: the next quantity of that side is counted since its own reading before —
    two hours, not one —, the rate of a side over the time since its own reading, and the hourly deviation, which
    would set two hours against one, is left empty; the cumulated deviation still says what it says. As the registry
    reads its own log. (The first expressions read the row before, whatever it held: a ship that had skipped a
    reading was shown −66 % against the shore on a discharge that balanced.)"""
    call = declared(world)
    ter = act(world, call, "TER")
    title = "Hourly readings — ship and shore"
    skey = section(forms.keyed_sections(call, "PUMPING_LOG"), title)["skey"]
    entry = fill.add_places(call, ter, fill.open_entry(call, ter, "PUMPING_LOG"), {}, "rows", skey)
    entry = fill.add_places(call, ter, entry, {}, "rows", skey)
    readings = section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), title)
    r1, r2, r3, r4, r5 = typed_rows(readings)[:5]
    post = {**type_row(readings, r1, at="2026-11-25T10:00", shore_cum="0", ship_cum="0"),
            **type_row(readings, r2, at="2026-11-25T11:00", shore_cum="1000", ship_cum="1000"),
            **type_row(readings, r3, at="2026-11-25T12:00", shore_cum="2000"),                    # the ship read nothing
            **type_row(readings, r4, at="2026-11-25T13:00", shore_cum="3000", ship_cum="3000"),
            **type_row(readings, r5, at="2026-11-25T14:00", shore_cum="4020", ship_cum="4000")}
    entry = fill.save(call, ter, entry, post)
    sections = fill.sections_for(call, "PUMPING_LOG", entry.values, ter)
    rows = [{c["col"].name or n: c["text"] for n, c in enumerate(row)} for row in section(sections, title)["ordered"]]
    assert rows[0]["shore_moved"] == "" and rows[0]["shore_rate"] == ""  # no reading before the first: nothing is supposed
    assert rows[1]["shore_moved"] == "1000.000" and rows[1]["ship_moved"] == "1000.000" and rows[1]["dev"] == "0.000" and rows[1][10] == "+0.000 %"
    assert rows[2]["shore_moved"] == "1000.000" and rows[2]["ship_moved"] == "" and rows[2]["dev"] == "" and rows[2][10] == "" and rows[2][11] == ""
    assert rows[3]["shore_moved"] == "1000.000" and rows[3]["shore_rate"] == "1000.00"   # the shore: one hour since 12:00
    assert rows[3]["ship_moved"] == "2000.000"                                           # the ship: two hours since 11:00
    assert rows[3]["dev"] == "" and rows[3][10] == ""                                    # one hour against two: not compared
    assert rows[3][11] == "+0.000 %"                                                     # the cumulated quantities are
    assert rows[4]["dev"] == "20.000" and rows[4][10] == "+2.000 % !" and rows[4][11] == "+0.500 % !"  # both read at 13:00: compared again
    # the totals set the cumulated quantities against each other at the last reading BOTH sides took: a reading of the
    # shore alone, an hour later, is the hour's pumping — not a deviation of 1 000 m³
    r6 = typed_rows(readings)[5]
    entry = fill.save(call, ter, entry, {**post, **type_row(readings, r6, at="2026-11-25T15:00", shore_cum="5000")})
    totals = {i["en"]: i["value"] for i in section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), "Totals")["items"]}
    assert totals["Shore cumulated (m³)"] == "5000.000" and totals["Ship cumulated (m³)"] == "4000.000"
    assert totals["Cumulated deviation shore − ship (m³)"] == "20.000" and totals["Cumulated deviation (%)"] == "0.500"
    assert totals["Cumulated deviation read at"] == "25/11/2026 14:00 UTC"


@pytest.mark.django_db
def test_a_pumping_log_typed_on_the_document_is_computed_from_the_dip_of_the_tank_like_the_terminal_sheet(world):
    """A terminal's own pumping sheet: the header gives the tank, its start dip, its calibration, the
    density and the VCF; each line is a time, a pressure, a dip and what the ship says it delivered. Everything else
    is a formula: received = (dip − dip before) ÷ 1000 × m³ per metre, tonnes = m³ × density × VCF, cumulated,
    remaining, deviation shore − ship. The document does the same when the registry holds no sheet."""
    call = declared(world)
    ter = act(world, call, "TER")
    title = "Hourly readings — ship and shore"
    sections = forms.keyed_sections(call, "PUMPING_LOG")
    sheet = section(sections, "Sheet Shore — receiving / delivering tank")
    header = {f"v_{i['key']}": v for i in sheet["items"] for name, v in (("start_dip", "2310"), ("m3_per_m", "1684"), ("density", "0,7463"), ("vcf", "0.9824"),
                                                                        ("planned_m3", "13000")) if i.get("name") == name}
    assert len(header) == 5  # the header of the shore is typed on the document: the registry has none
    entry = fill.add_places(call, ter, fill.open_entry(call, ter, "PUMPING_LOG"), header, "rows", section(sections, title)["skey"])
    readings = section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), title)
    r1, r2, r3 = typed_rows(readings)[:3]
    post = {**header,
            **type_row(readings, r1, at="2026-11-25T10:00", shore_p="6,2", shore_dip="2310"),                     # the start of the discharge
            **type_row(readings, r2, at="2026-11-25T11:00", shore_p="6,4", shore_dip="3000", ship_moved="1150"),
            **type_row(readings, r3, at="2026-11-25T12:00", shore_p="6,4", shore_dip="3500", ship_moved="845")}
    entry = fill.save(call, ter, entry, post)
    sections = fill.sections_for(call, "PUMPING_LOG", entry.values, ter)
    rows = [{c["col"].name or n: c["text"] for n, c in enumerate(row)} for row in section(sections, title)["ordered"]]
    assert rows[0]["shore_moved"] == "0.000" and rows[0]["shore_cum"] == "0.000" and rows[0]["shore_rate"] == ""
    assert rows[1]["shore_moved"] == "1161.960"                                  # (3000 − 2310) ÷ 1000 × 1684
    assert rows[1]["shore_cum"] == "1161.960" and rows[1]["shore_rate"] == "1161.96"
    assert rows[1]["shore_cum_t"] == "851.909"                                   # 1161.960 × 0.7463 × 0.9824 = 851.9085…
    assert rows[1]["ship_cum"] == "1150.000" and rows[1]["dev"] == "11.960" and rows[1][10] == "+1.040 % !"
    assert rows[2]["shore_moved"] == "842.000" and rows[2]["shore_cum"] == "2003.960" and rows[2]["shore_cum_t"] == "1469.234"
    assert rows[2]["ship_cum"] == "1995.000" and rows[2]["dev"] == "-3.000" and rows[2][10] == "-0.355 % !" and rows[2][11] == "+0.449 % !"
    head = {i["en"]: i["value"] for i in section(sections, "Sheet Shore — receiving / delivering tank")["items"]}
    assert head["Tons per metre"] == "1234.650" and head["Planned quantity (t)"] == "9531.147"   # 1684 × 0.73316512 ; 13000 × 0.73316512
    totals = {i["en"]: i["value"] for i in section(sections, "Totals")["items"]}
    assert totals["Shore cumulated (m³)"] == "2003.960" and totals["Shore cumulated (t)"] == "1469.234"
    assert totals["Remaining to transfer (m³)"] == "10996.040" and totals["Remaining to transfer (t)"] == "8061.913"
    # the average of the two rates read, 1001.98 m³/h: 10 996.040 m³ more take 10 h 58 after the last reading
    assert totals["Estimated completion at the average rate"] == "25/11/2026 22:58 UTC"
    # a quantity typed wins over the dip, and the cumulated quantity follows it
    entry = fill.save(call, ter, entry, {**post, **type_row(readings, r3, shore_moved="840")})
    rows = [{c["col"].name or n: c["text"] for n, c in enumerate(row)} for row in section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), title)["ordered"]]
    assert rows[2]["shore_moved"] == "840" and rows[2]["shore_cum"] == "2001.960"


@pytest.mark.django_db
def test_the_rows_added_to_the_log_of_the_registry_are_computed_with_the_calibration_of_its_sheet(world):
    """With a sheet of the shore in the registry, its header is the registry's — not typed — and the rows a person
    adds are computed with it, from the last dip of the registry: the figures the registry itself would compute."""
    call = declared(world)
    ter = act(world, call, "TER")
    shore = meas_svc.open_pumping_sheet(call, ter, tank="TK-101", start_level_mm="1325", m3_per_metre="1684", density="0.7463", vcf="0.9824",
                                        planned_quantity_m3="32000")
    t0 = timezone.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=5)
    e1 = meas_svc.add_pumping_entry(call, ter, declared_at=t0, sheet=shore, level_mm="2310")
    title = "Hourly readings — ship and shore"
    sections = forms.keyed_sections(call, "PUMPING_LOG")
    registry = {i["name"]: i["registry"] for i in section(sections, "Sheet Shore — receiving / delivering tank")["items"] if i.get("name")}
    assert registry["start_dip"] == "1325.0" and registry["m3_per_m"] == "1684.000" and registry["density"] == "0.7463" and registry["vcf"] == "0.98240"
    entry = fill.add_places(call, ter, fill.open_entry(call, ter, "PUMPING_LOG"), {}, "rows", section(sections, title)["skey"])
    readings = section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), title)
    later = timezone.localtime(t0 + timedelta(hours=1), fill.port_tz(call.port))
    entry = fill.save(call, ter, entry, type_row(readings, typed_rows(readings)[0], at=f"{later:%Y-%m-%dT%H:%M}", shore_dip="3000"))
    rows = [{c["col"].name or n: c["text"] for n, c in enumerate(row)} for row in section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), title)["ordered"]]
    assert rows[0]["shore_cum"] == str(e1.cumulative_m3) == "1658.740"
    # exactly what the registry computes for the same reading (test_loss_control: e2)
    assert rows[1]["shore_moved"] == "1161.960" and rows[1]["shore_cum"] == "2820.700" and rows[1]["shore_rate"] == "1161.96"
    assert rows[1]["shore_cum_t"] == str((Decimal("2820.700") * Decimal("0.7463") * Decimal("0.9824")).quantize(Decimal("0.001")))
    totals = {i["en"]: i["value"] for i in section(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), "Totals")["items"]}
    assert totals["Remaining to transfer (m³)"] == "29179.300"


@pytest.mark.django_db
def test_the_gauging_report_lists_the_validated_tanks_of_the_registry_and_computes_those_typed(world):
    call = declared(world)
    nav, ins = master(world, call), act(world, call, "INS")
    m = meas_svc.create_measurement(call, ins, "INITIAL", unit="MT", product="Gasoil")
    reading = meas_svc.add_tank_reading(m, nav, tank="1P", level_mm="412", temperature_c="29.5", density="0.8412", gov_m3="5342.100", vcf="0.98241")
    pending = meas_svc.add_tank_reading(m, nav, tank="1S", gov_m3="5000", vcf="0.98", density="0.8412")
    meas_svc.review_tank_reading(reading, ins, validate=True)
    titles = [s["title"][1] for s in forms.keyed_sections(call, "ULLAGE")]
    registry_title = next(t for t in titles if t.startswith("Ship tanks read in the registry"))
    sections = fill.sections_for(call, "ULLAGE", {}, ins)
    registry = section(sections, registry_title)
    assert [c["text"] for c in registry["printed"][0]["cells"]][:2] == ["1P", "0.412"] and len(registry["printed"]) == 2  # the validated tank and the foot
    assert pending.tank not in str(registry["printed"]) and not registry["can_add"]  # a pending reading is not the registry's word yet
    assert registry["printed"][-1]["cells"][9]["text"] == "5248.132"
    tanks = section(sections, "Tanks")
    entry = fill.open_entry(call, ins, "ULLAGE")
    kind = next(i for i in section(sections, "Gauging")["items"] if i["en"] == "Kind")
    assert kind["kind"] == "choice" and "☐ jaugeage initial / initial gauging" in kind["boxes"]  # on paper: boxes to tick
    doc = fill.submit(call, ins, entry, {**type_row(tanks, 0, gov="1000", vcf="0,98", density="0.845"), f"v_{tanks['grid'][0][0]['key']}": "2C",
                                         f"v_{kind['key']}": "INITIAL"})
    html = body(doc)
    assert ">980.000<" in html and ">828.100<" in html and "jaugeage initial / initial gauging" in html and "☐ jaugeage" not in html
    with pytest.raises(RuleViolation):
        fill.save(call, ins, fill.open_entry(call, ins, "ULLAGE"), {f"v_{kind['key']}": "MIDWAY"})  # a list is a list


def test_the_volume_correction_factor_is_the_one_of_the_tables_54a_and_54b():
    """ASTM D1250-80 / API MPMS 11.1: α = K0/ρ² + K1/ρ by family of product, VCF = exp(−α·Δt·(1 + 0.8·α·Δt)). The
    first two figures are those the terminal's own ullage report carries for a gas oil of 0.8332 at 31.2 and 31.5 °C;
    the others were worked out by hand, family by family."""
    D = Decimal
    assert calc.vcf("54B", D("0.8332"), D("31.2")) == D("0.9861") and calc.vcf("54B", D("0.8332"), D("31.5")) == D("0.9858")
    assert calc.vcf("54b", D("833.2"), D("31.2")) == D("0.9861")            # a density written in kg/m³ is the same density
    assert calc.vcf("54B", D("0.8487"), D("25.8")) == D("0.9910")           # gas oils and fuel oils: K0 186.9696, K1 0.4862
    assert calc.vcf("54B", D("0.9900"), D("50")) == D("0.9760")
    assert calc.vcf("54B", D("0.7463"), D("30")) == D("0.9818")             # gasolines: K0 346.4228, K1 0.4388
    assert calc.vcf("54B", D("0.7800"), D("28.4")) == D("0.9860")           # the transition zone: α = −0.00336312 + 2680.3206/ρ²
    assert calc.vcf("54B", D("0.8332"), D("15")) == D("1.0000") and calc.vcf("54B", D("0.8332"), D("5")) == D("1.0085")
    assert calc.vcf("54A", D("0.8332"), D("31.2")) == D("0.9856")           # a crude oil of the same density expands more: K0 613.9723
    # nothing is supposed: no table named, an API gravity for a density, a density or a temperature the tables do not cover
    for named, density, temperature in (("", "0.8332", "31.2"), (None, "0.8332", "31.2"), ("54C", "0.8332", "31.2"), ("54B", "35.2", "31.2"),
                                        ("54B", "0.6000", "20"), ("54B", "0.8332", "200"), ("54B", "0.7463", "110")):
        assert calc.vcf(named, D(density), D(temperature)) is None
    assert calc.vcf("54B", D("0.8332"), None) is None and calc.vcf("54B", None, D("20")) is None
    assert calc.evaluate("vcf(chosen, density, temp)", {"chosen": "54B", "density": D("0.8332"), "temp": D("31.5")}.get) == D("0.9858")


@pytest.mark.django_db
def test_the_gauging_report_computes_what_the_terminal_sheet_computes(world):
    """The ullage report of the terminal: gross volume less the water, the factor of table 54B for the temperature
    and the density of each tank, the volume at 15 °C, then the tonnes in vacuum and in air, the long tons and the
    barrels. The same figures here, from the same entries — and no factor at all until the table is named."""
    call = declared(world)
    ins = act(world, call, "INS")
    sections = fill.sections_for(call, "ULLAGE", {}, ins)
    tanks = section(sections, "Tanks")
    chosen = next(i for i in section(sections, "Gauging")["items"] if i.get("name") == "vcf_table")
    assert chosen["kind"] == "choice" and [code for code, _fr, _en in chosen["choices"]] == ["54B", "54A"]
    typed = {**type_row(tanks, 0, tov="2680,000", water="6,165", temp="31,2", density="0,8332"), f"v_{tanks['grid'][0][0]['key']}": "4P",
             **type_row(tanks, 1, gov="2676.435", temp="31.5", density="0.8332"), f"v_{tanks['grid'][1][0]['key']}": "4S"}
    entry = fill.save(call, ins, fill.open_entry(call, ins, "ULLAGE"), typed)

    def figures(values):
        sections = fill.sections_for(call, "ULLAGE", values, ins)
        rows = [{c["col"].name or n: c["text"] for n, c in enumerate(row)} for row in section(sections, "Tanks")["ordered"]]
        return rows, {i["en"]: i["value"] for i in section(sections, "Totals")["items"]}

    rows, totals = figures(entry.values)
    assert rows[0]["gov"] == "2673.835" and rows[0]["vcf"] == "" and rows[0]["gsv"] == ""       # no table named: no factor, no volume at 15 °C
    assert totals["Total GOV (m³)"] == "5350.270" and not totals["Total GSV (m³ @15 °C)"]
    entry = fill.save(call, ins, entry, {**typed, f"v_{chosen['key']}": "54B"})
    rows, totals = figures(entry.values)
    assert rows[0]["vcf"] == "0.9861" and rows[0]["gsv"] == "2636.669" and rows[0]["weight"] == "2196.873"   # 2673.835 × 0.9861 ; × 0.8332
    assert rows[1]["vcf"] == "0.9858" and rows[1]["gsv"] == "2638.430" and rows[1]["weight"] == "2198.340"
    assert totals["Total TOV (m³)"] == "2680.000" and totals["Total free water (m³)"] == "6.165"
    assert totals["Total GSV (m³ @15 °C)"] == "5275.099" and totals["Total mass (t, in vacuum)"] == "4395.213"
    assert totals["Total weight (t, in air)"] == "4389.410"            # 4395.213 − 0.0011 × 5275.099
    assert totals["Long tons"] == "4320.084"                           # × 0.984206
    assert totals["Factor m³ @15 °C → US barrels @60 °F (table 52)"] == "6.293" and totals["US barrels @60 °F"] == "33196"
    # the factor of the certificate, typed, wins over the table — and so does another factor of table 52
    factor = next(i for i in section(sections, "Totals")["items"] if i.get("name") == "t52")
    entry = fill.save(call, ins, entry, {**typed, f"v_{chosen['key']}": "54A", **type_row(tanks, 1, vcf="0,9860"), f"v_{factor['key']}": "6,290"})
    rows, totals = figures(entry.values)
    assert rows[0]["vcf"] == "0.9856" and rows[0]["gsv"] == "2635.332"      # table 54A for the first tank
    assert rows[1]["vcf"] == "0.9860" and rows[1]["gsv"] == "2638.965"      # the factor typed for the second
    assert totals["US barrels @60 °F"] == "33175"                           # (2635.332 + 2638.965) × 6.290


@pytest.mark.django_db
def test_what_was_a_box_to_tick_in_a_label_is_a_list(world):
    """“Kind: before transfer ☐ after transfer ☐” was a line to write on. It is a list on the screen, the value chosen
    on the document, and boxes to tick on paper when nobody chose (v1.10)."""
    call = declared(world, operations=("M1", "M4"))
    ter = act(world, call, "TER")
    sections = fill.sections_for(call, "SHORE_TANK_REPORT", {}, ter)
    kind = next(i for i in section(sections, "Measurement")["items"] if i["en"] == "Kind")
    assert kind["kind"] == "choice" and kind["boxes"] == "☐ avant transfert / before transfer   ☐ après transfert / after transfer"
    lines = next(i for i in section(sections, "Totals")["items"] if i["en"] == "Lines")
    volume = next(i for i in section(sections, "Totals")["items"] if i["en"] == "Volume of the lines (m³)")
    assert lines["kind"] == "choice" and volume["kind"] == "number"      # one line said two things: it is two places now
    doc = fill.submit(call, ter, fill.open_entry(call, ter, "SHORE_TANK_REPORT"), {f"v_{kind['key']}": "AFTER", f"v_{lines['key']}": "FULL", f"v_{volume['key']}": "12,5"})
    html = body(doc)
    assert "après transfert / after transfer" in html and "☐ avant transfert" not in html and "pleines / full" in html
    with pytest.raises(RuleViolation):
        fill.save(call, ter, fill.open_entry(call, ter, "SHORE_TANK_REPORT"), {f"v_{kind['key']}": "DURING"})
    # no label of a field asks to tick a box any more; the columns that still show one in their heading are lists too
    left = []
    for code in forms.FORMS:
        for s in forms.keyed_sections(call, code):
            if s["kind"] == "fields":
                left += [(code, i["fr"]) for i in s["items"] if "☐" in i["fr"]]
    assert left == []
    # a value of the registry given as the code of the list is printed by its label
    fal = next(code for code in forms.FORMS if any(i["en"] == "Movement" and i.get("registry") for s in forms.keyed_sections(call, code) if s["kind"] == "fields" for i in s["items"]))
    movement = next(i for s in fill.sections_for(call, fal, {}, act(world, call, "AGE")) if s["kind"] == "fields" for i in s["items"] if i["en"] == "Movement")
    assert movement["value"] in ("arrivée / arrival", "départ / departure")


@pytest.mark.django_db
def test_a_letter_of_protest_is_addressed_to_a_party_written_by_its_issuer_and_signed_under_reserve(world, client):
    call = declared(world)
    age, ter = act(world, call, "AGE"), act(world, call, "TER")
    entry = fill.open_entry(call, age, "PROTEST")
    sections = fill.sections_for(call, "PROTEST", entry.values, age)
    recipient = next(i for i in section(sections, "From and to")["items"] if i.get("name") == "recipient")
    subject = next(i for i in section(sections, "From and to")["items"] if i.get("name") == "subject")
    terminal = next(code for code, _fr, _en in recipient["choices"] if code.startswith("TER:"))
    assert subject["open"] and any("Slow pumping rate" in en for _c, _fr, en in subject["choices"])
    protest, facts = section(sections, "Protest"), section(sections, "Facts observed")
    entry = fill.add_places(call, age, entry, {}, "pars", protest["skey"])
    added = section(fill.sections_for(call, "PROTEST", entry.values, age), "Protest")["blocks"][-1]
    post = {f"v_{recipient['key']}": terminal, f"v_{subject['key']}": "Bras de chargement indisponible",   # a subject the list does not hold
            f"v_{added['fr_key']}": "Nous tenons le terminal pour responsable du temps perdu.", f"v_{added['en_key']}": "We hold the terminal responsible for the time lost.",
            **type_row(facts, 0, at="2026-11-25T08:00", fact="Bras n° 2 hors service à l'arrivée du navire", ref="jalon ALL_FAST")}
    # the signature block follows the recipient chosen: the issuer, then the terminal — no longer "agency and terminal" whoever writes
    assert fill.signature_block(call, forms.FORMS["PROTEST"], {}, "AGE")[1][0] == ""  # nobody chosen yet: the recipient signs on paper
    doc = fill.submit(call, age, entry, post, sign=True)
    assert doc.required_signers == ["AGE", "TER"] and doc.status == "ISSUED"
    html = body(doc)
    assert "Bras de chargement indisponible" in html and "We hold the terminal responsible for the time lost." in html
    assert 'class="own"' in html and "rédaction propre à l'émetteur du document" in html and "(TER)" in html
    # the facts of a letter are its issuer's: filling their table is completing the form, not adding to the registry's
    assert "1 paragraphe(s) propre(s)" in html and "ligne(s) ajoutée(s)" not in html and "absente du registre" not in html
    # the terminal acknowledges on line, under reserve: sealed with its signature, in the journal, on the documents tab
    login(client, world, "TER")
    client.post(f"/escales/{call.pk}/action/document_sign/", {"document_id": doc.pk, "reservation": "  Reçu sous réserve :\nle bras était disponible à 09:00. "})
    signature = DocumentSignature.objects.get(document=doc, role="TER")
    assert signature.reservation == "Reçu sous réserve : le bras était disponible à 09:00." and signature.seal
    plain = doc_svc.sign_document  # (the issuer's own signature carries no reservation)
    assert plain and DocumentSignature.objects.get(document=doc, role="AGE").reservation == ""
    signed = JournalEntry.objects.filter(call=call, action="document.signed").latest("seq")
    assert "sous réserve" in signed.summary_fr and "under reserve" in signed.summary_en and signed.payload["reservation"].startswith("Reçu sous réserve")
    page = client.get(f"/escales/{call.pk}/?tab=documents").content.decode()
    assert "le bras était disponible à 09:00." in page
    doc.refresh_from_db()
    assert doc.status == "SIGNED" and ter.label


@pytest.mark.django_db
def test_a_letter_written_by_the_terminal_is_signed_by_the_terminal_and_by_the_party_it_names(world):
    call = declared(world)
    ter = act(world, call, "TER")
    sections = fill.sections_for(call, "PROTEST", {}, ter)
    recipient = next(i for i in section(sections, "From and to")["items"] if i.get("name") == "recipient")
    codes = [code for code, _fr, _en in recipient["choices"]]
    assert "NAV:0" in codes  # the master answers through the access the agency gives him
    values = {recipient["key"]: "NAV:0"}
    assert [r for r, _l in fill.signature_block(call, forms.FORMS["PROTEST"], values, "TER")] == ["TER", "NAV"]
    own_role = next(c for c in codes if c.startswith("TER:"))
    assert [r for r, _l in fill.signature_block(call, forms.FORMS["PROTEST"], {recipient["key"]: own_role}, "TER")] == ["TER", ""]
    doc = fill.submit(call, ter, fill.open_entry(call, ter, "PROTEST"), {f"v_{recipient['key']}": "NAV:0", f"v_{section(sections, 'From and to')['items'][0]['key']}": "Terminal"})
    assert doc.required_signers == ["TER", "NAV"] and "Master of" in body(doc)


@pytest.mark.django_db
def test_a_ready_made_version_takes_its_facts_from_the_registry(world):
    call = declared(world)
    nav, age, ter, ins = master(world, call), act(world, call, "AGE"), act(world, call, "TER"), act(world, call, "INS")
    from apps.registry.services import milestones as ms_svc

    now = timezone.now().replace(second=0, microsecond=0)
    ms_svc.record_milestone(call, nav, "ARRIVAL", now - timedelta(hours=30))
    ms_svc.record_milestone(call, age, "NOR_TENDERED", now - timedelta(hours=29))
    m = meas_svc.create_measurement(call, ins, "FINAL", unit="MT")
    meas_svc.add_value(m, nav, "SHIP", "29950.000")
    meas_svc.add_value(m, ter, "SHORE", "29900.000")
    models = fill.models_for(call, age, "PROTEST")
    assert [p["id"] for p in models["presets"]] == ["preset:DELAY", "preset:STOPPAGES", "preset:QUANTITY", "preset:RATE"]
    entry = fill.start_from(call, age, fill.open_entry(call, age, "PROTEST"), "preset:QUANTITY")
    sections = fill.sections_for(call, "PROTEST", entry.values, age)
    facts = [[c["text"] for c in row["cells"]] for row in section(sections, "Facts observed")["printed"]]
    assert len(facts) == 1 and "bord / ship 29950.000 MT, terre / shore 29900.000 MT" in facts[0][1] and "-50.000 MT (-0.167 %)" in facts[0][1]
    assert next(i for i in section(sections, "From and to")["items"] if i.get("name") == "subject")["value"] == "Écart de quantité bord / terre / Ship / shore quantity difference"
    assert entry.values["#model"] == "Écart de quantité bord / terre (mesures du registre)"
    entry = fill.start_from(call, age, entry, "preset:DELAY")
    sections = fill.sections_for(call, "PROTEST", entry.values, age)
    facts = [[c["text"] for c in row["cells"]] for row in section(sections, "Facts observed")["printed"]]
    assert [f[2] for f in facts] == ["jalon / milestone ARRIVAL", "jalon / milestone NOR_TENDERED"] and facts[0][0] == calc.show("datetime", now - timedelta(hours=30))
    entry = fill.start_from(call, age, entry, "standard")
    assert entry.values == {}
    with pytest.raises(RuleViolation):
        fill.start_from(call, age, entry, "preset:UNKNOWN")


# ------------------------------------------------------------------------------------------------ the issuer's models
@pytest.mark.django_db
def test_an_organisation_keeps_its_wording_as_a_model_and_its_next_forms_start_from_it(world):
    call = declared(world)
    age = act(world, call, "AGE")
    entry = fill.open_entry(call, age, "PROTEST")
    sections = fill.sections_for(call, "PROTEST", entry.values, age)
    reservations, origin = section(sections, "Reservations"), section(sections, "From and to")
    block = reservations["blocks"][0]
    vessel = next(i for i in origin["items"] if i["en"] == "Vessel")
    sender = origin["items"][0]
    post = {f"v_{block['fr_key']}": "Tous droits réservés, y compris au titre des surestaries.", f"v_{block['en_key']}": "All rights reserved, demurrage included.",
            f"v_{sender['key']}": "Agence maritime — service opérations", f"v_{vessel['key']}": "MT CORRIGÉ"}  # a correction: it belongs to this call
    with pytest.raises(RuleViolation):
        fill.keep_model(call, age, entry, post, "   ")
    template = fill.keep_model(call, age, entry, post, "  Protestation   maison ", usual=True)
    assert template.name == "Protestation maison" and template.organization == age.org and template.is_default
    assert block["fr_key"] in template.values and sender["key"] in template.values and vessel["key"] not in template.values
    # another call of the same agency: the new letter starts from the model — wording and sender, the vessel from the registry
    other = declared(world)
    age2 = act(world, other, "AGE")
    values, where = fill.starting_values(other, age2, "PROTEST")
    assert where == "model" and values["#model"] == "Protestation maison"
    sections = fill.sections_for(other, "PROTEST", values, age2)
    assert section(sections, "Reservations")["printed"][0] == {"fr": "Tous droits réservés, y compris au titre des surestaries.", "en": "All rights reserved, demurrage included.", "own": True}
    assert next(i for i in section(sections, "From and to")["items"] if i["en"] == "Vessel")["value"] == f"{other.vessel.name} — IMO {other.vessel.imo}"
    assert fill.open_entry(other, age2, "PROTEST").values["#model"] == "Protestation maison"
    # the model of an organisation is its own: the terminal neither sees it nor starts from it
    ter = act(world, other, "TER")
    assert fill.models_for(other, ter, "PROTEST")["own"] == [] and fill.starting_values(other, ter, "PROTEST") == ({}, "")
    with pytest.raises(RuleViolation):
        fill.start_from(other, ter, fill.open_entry(other, ter, "PROTEST"), str(template.pk))
    with pytest.raises(PermissionRefused):
        fill.retire_model(other, ter, template.pk)
    # published by the port, it is offered to every issuer of the form; withdrawn by its organisation, it is no longer offered
    shared = FormTemplate.objects.create(port=world.port, organization=None, code="PROTEST", name="Modèle du port", values=template.values)
    assert [t.pk for t in fill.models_for(other, ter, "PROTEST")["port"]] == [shared.pk]
    started = fill.start_from(other, ter, fill.open_entry(other, ter, "PROTEST"), str(shared.pk))
    assert started.values["#model"] == "Modèle du port"
    fill.retire_model(other, age2, template.pk)
    assert fill.models_for(other, age2, "PROTEST")["own"] == [] and fill.starting_values(declared(world), act(world, call, "AGE"), "PROTEST")[1] == ""
    # a master, who has no organisation, keeps no model
    with pytest.raises(PermissionRefused):
        fill.keep_model(other, master(world, other), fill.open_entry(other, master(world, other), "PROTEST"), {}, "Bord")


# ------------------------------------------------------------------------------------------------ the page
@pytest.mark.django_db
def test_the_page_offers_the_input_of_each_kind_and_computes_as_the_person_types(world, client):
    call = declared(world)
    login(client, world, "AGE")
    url = f"/escales/{call.pk}/formulaires/TIME_SHEET/remplir/"
    page = client.get(url).content.decode()
    assert 'type="datetime-local"' in page and 'placeholder="h:mm"' in page and "<datalist" in page and 'inputmode="decimal"' in page
    assert '<option value="SHORE">' in page and 'hx-vals=\'{"do": "calc"}\'' in page and "<output id=\"o_" in page
    stops = section(fill.sections_for(call, "TIME_SHEET", {}, act(world, call, "AGE")), "C · Non-standard activities and stoppages")
    row = typed_rows(stops)[0]
    post = {**type_row(stops, row, start="2026-11-25T14:00", end="2026-11-25T15:30", counted="1h30", side="SHORE"), "do": "calc"}
    answer = client.post(url, post)
    html = answer.content.decode()
    index = stops["grid"].index(stops["grid"][row])
    assert answer.status_code == 200 and f'<output id="o_{stops["skey"]}_{index}_3" class="computed" hx-swap-oob="true">1:30</output>' in html
    assert f'id="o_{stops["skey"]}_t_4" class="computed" hx-swap-oob="true">1:30</output>' in html and ">1.50</output>" in html
    assert not FormEntry.objects.filter(call=call).exists()  # computing keeps nothing
    # an unreadable value does not break the computation; it is refused, in words, when the draft is saved
    assert client.post(url, {**post, f"v_{named_cell(stops, row, 'counted')['key']}": "longtemps"}).status_code == 200
    saved = client.post(url, {**post, "do": "save", f"v_{named_cell(stops, row, 'counted')['key']}": "longtemps"})
    assert "a duration is expected (h:mm)" in saved.content.decode() and 'value="longtemps"' in saved.content.decode()


@pytest.mark.django_db
def test_the_page_adds_places_opens_corrections_previews_the_draft_and_keeps_what_was_typed(world, client):
    call = declared(world)
    age = act(world, call, "AGE")
    login(client, world, "AGE")
    url = f"/escales/{call.pk}/formulaires/TIME_SHEET/remplir/"
    sections = fill.sections_for(call, "TIME_SHEET", {}, age)
    activities, remarks = section(sections, "B · Standard activities"), section(sections, "F · Exclusions, comments and remarks")
    comment = remarks["items"][1]
    before = len(activities["grid"])
    answer = client.post(url, {"do": f"more:rows:{activities['skey']}", f"v_{comment['key']}": "Typed before adding rows"})
    assert answer.status_code == 302 and answer["Location"].endswith(f"#s-{activities['skey']}")
    entry = FormEntry.objects.get(call=call, code="TIME_SHEET")
    assert entry.values[comment["key"]] == "Typed before adding rows"  # nothing typed is lost on the way
    assert len(section(fill.sections_for(call, "TIME_SHEET", entry.values, age), "B · Standard activities")["grid"]) == before + fill.STEP["rows"]
    client.post(url, {"do": f"amend:{activities['skey']}"})
    page = client.get(url).content.decode()
    amend_key = next(c["amend_key"] for c in activities["grid"][0] if c["amend_key"])
    assert f'name="v_{amend_key}"' in page and "Close the corrections" in page
    client.post(url, {"do": f"amend_off:{activities['skey']}", f"amend_{activities['skey']}": "1"})
    assert f'name="v_{amend_key}"' not in client.get(url).content.decode()
    preview = client.post(url, {"do": "preview", f"v_{comment['key']}": "Seen in the preview"})
    assert preview.status_code == 302 and preview["Location"].endswith("/formulaires/TIME_SHEET/?draft=1")
    assert "Seen in the preview" in client.get(preview["Location"]).content.decode()
    assert "Seen in the preview" not in client.get(f"/escales/{call.pk}/formulaires/TIME_SHEET/").content.decode()  # the blank form
    # the model kept from the page, then used and withdrawn from it
    kept = client.post(url, {"do": "model:keep", "model_name": "Time sheet maison", "model_usual": "1", f"v_{comment['key']}": "Nos remarques habituelles"}, follow=True)
    template = FormTemplate.objects.get(code="TIME_SHEET", name="Time sheet maison")
    assert template.is_default and "Time sheet maison" in kept.content.decode()
    client.post(url, {"do": "model:use", "model": "standard"})
    entry.refresh_from_db()
    assert entry.values == {}
    client.post(url, {"do": "model:use", "model": str(template.pk)})
    entry.refresh_from_db()
    assert entry.values[comment["key"]] == "Nos remarques habituelles" and entry.values["#model"] == "Time sheet maison"
    client.post(url, {"do": f"model:retire:{template.pk}"})
    template.refresh_from_db()
    assert not template.is_active


@pytest.mark.django_db
def test_an_event_is_recorded_in_the_registry_from_the_form_and_the_draft_is_kept(world, client):
    call = declared(world)
    login(client, world, "AGE")
    url = f"/escales/{call.pk}/formulaires/TIME_SHEET/remplir/"
    page = client.get(url).content.decode()
    assert 'id="registry"' in page and 'value="reg:milestone"' in page and '<option value="NOR_TENDERED">' in page
    comment = section(fill.sections_for(call, "TIME_SHEET", {}, act(world, call, "AGE")), "F · Exclusions, comments and remarks")["items"][1]
    at = (timezone.now() - timedelta(hours=2)).replace(second=0, microsecond=0)
    answer = client.post(url, {"do": "reg:milestone", "reg_type": "NOR_TENDERED", "reg_at": at.strftime("%Y-%m-%dT%H:%M"), "reg_note": "from the time sheet",
                               f"v_{comment['key']}": "Typed before recording"})
    assert answer.status_code == 302 and answer["Location"].endswith("#registry")
    milestone = Milestone.objects.get(call=call, type__code="NOR_TENDERED")
    assert milestone.emitter_role == "AGE" and milestone.note == "from the time sheet" and milestone.declared_at == at
    assert FormEntry.objects.get(call=call, code="TIME_SHEET").values[comment["key"]] == "Typed before recording"
    assert calc.show("datetime", at) in client.get(url).content.decode()  # the registry line now stands in the form
    # the registry keeps its rules: an event this role does not emit is refused, and the draft is still there
    refused = client.post(url, {"do": "reg:milestone", "reg_type": "TRANSFER_START", "reg_at": at.strftime("%Y-%m-%dT%H:%M"), f"v_{comment['key']}": "Kept after a refusal"})
    assert refused.status_code == 200 and not Milestone.objects.filter(call=call, type__code="TRANSFER_START").exists()
    assert "Kept after a refusal" in refused.content.decode()
    # a party that only reads the call is offered nothing to record
    login(client, world, "INS")
    assert 'id="registry"' not in client.get(f"/escales/{call.pk}/formulaires/ULLAGE/remplir/").content.decode() or 'value="reg:tank"' not in client.get(f"/escales/{call.pk}/formulaires/ULLAGE/remplir/").content.decode()


@pytest.mark.django_db
def test_a_reading_and_a_tank_are_recorded_in_the_registry_from_their_forms(world, client):
    call = declared(world)
    ins = act(world, call, "INS")
    m = meas_svc.create_measurement(call, ins, "INITIAL", unit="MT")
    login(client, world, "TER")
    at = (timezone.now() - timedelta(hours=1)).replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M")
    log = f"/escales/{call.pk}/formulaires/PUMPING_LOG/remplir/"
    assert 'value="reg:pumping"' in client.get(log).content.decode()
    client.post(log, {"do": "reg:pumping", "reg_at": at, "reg_pressure_bar": "6,2", "reg_cumulative_m3": "1200", "reg_hourly_m3": "1200"})
    reading = call.pumping_log.get()
    assert reading.side == "SHORE" and reading.cumulative_m3 == Decimal("1200") and reading.manifold_pressure_bar == Decimal("6.2")
    assert "1200.000" in client.get(log).content.decode()
    gauging = f"/escales/{call.pk}/formulaires/ULLAGE/remplir/"
    assert 'value="reg:tank"' in client.get(gauging).content.decode()
    client.post(gauging, {"do": "reg:tank", "reg_measurement": str(m.pk), "reg_tank": "T-12", "reg_gov_m3": "2231.3", "reg_vcf": "0.9823", "reg_density": "0.8412"})
    tank = m.tank_readings.get()
    assert tank.side == "SHORE" and tank.tank == "T-12" and tank.gsv_m3 == Decimal("2191.806") and tank.state == "PENDING"
    assert "Shore tanks read in the registry" not in client.get(gauging).content.decode()  # not before the surveyor validates it
    meas_svc.review_tank_reading(tank, ins, validate=True)
    assert "T-12" in client.get(gauging).content.decode()


@pytest.mark.django_db
def test_a_closed_call_and_a_reader_shape_nothing(world, client):
    call = declared(world)
    age = act(world, call, "AGE")
    entry = fill.open_entry(call, age, "TIME_SHEET")
    skey = section(forms.keyed_sections(call, "TIME_SHEET"), "B · Standard activities")["skey"]
    other = Organization.objects.create(port=world.port, name="Autre agence", kind="AGENCY") if False else None
    assert other is None
    call.status = "CANCELLED"
    call.save(update_fields=["status"])
    for attempt in (lambda: fill.add_places(call, age, entry, {}, "rows", skey), lambda: fill.open_corrections(call, age, entry, {}, skey),
                    lambda: fill.keep_model(call, age, entry, {}, "Modèle"), lambda: fill.start_from(call, age, entry, "standard"),
                    lambda: fill.save(call, age, entry, {})):
        with pytest.raises(RuleViolation):
            attempt()
    login(client, world, "AGE")
    page = client.get(f"/escales/{call.pk}/formulaires/TIME_SHEET/remplir/").content.decode()
    assert "This call is closed" in page and 'value="more:rows' not in page and 'id="registry"' not in page and 'value="model:keep"' not in page


# ------------------------------------------------------------------------------------------------ edges found on review
def test_a_choice_this_call_does_not_offer_is_no_choice():
    """A model or an earlier edition may carry the code of a closed list this call does not offer — the party a letter
    was addressed to on another call. It is neither shown, nor printed, nor read by the signature block."""
    sections = [fields(("Destinataire", "Recipient"), [F("À", "To", kind="choice", choices=[("TER:1", "Dépôt SA — Terminal", "Dépôt SA — Terminal operator")], name="recipient"),
                                                        F("Objet", "Subject", kind="choice", open=True, choices=[("0", "Retard", "Delay")])]),
                table(("Lignes", "Lines"), [("N°", "No."), Col("Purgé", "Drained", kind="choice", choices=[("YES", "oui", "yes")])], [], blank_rows=1)]
    to, subject = fill.keyed(sections)[0]["items"]
    cell = fill.keyed(sections)[1]["grid"][0][1]
    values = {to["key"]: "TER:999", subject["key"]: "Un objet que la liste ne propose pas", cell["key"]: "MAYBE", fill.keyed(sections)[1]["grid"][0][0]["key"]: "1"}
    who, lines = fill.apply_values(sections, values)
    assert who["items"][0]["value"] is None and who["items"][0]["kept"] == "" and "☐ Dépôt SA — Terminal / Terminal operator" in who["items"][0]["boxes"]
    assert who["items"][1]["value"] == "Un objet que la liste ne propose pas"  # an open list only suggests
    assert [c["text"] for c in lines["printed"][0]["cells"]] == ["1", ""]
    values[to["key"]] = "TER:1"
    assert fill.apply_values(sections, values)[0]["items"][0]["value"] == "Dépôt SA — Terminal / Terminal operator"


@pytest.mark.django_db
def test_a_model_keeps_what_is_reused_and_leaves_what_belongs_to_the_call(world):
    call = declared(world)
    age = act(world, call, "AGE")
    entry = fill.open_entry(call, age, "PROTEST")
    sections = fill.sections_for(call, "PROTEST", entry.values, age)
    head, facts = section(sections, "From and to"), section(sections, "Facts observed")
    by_name = {i.get("name") or i["en"]: i for i in head["items"]}
    terminal = next(code for code, _fr, _en in by_name["recipient"]["choices"] if code.startswith("TER:"))
    post = {f"v_{head['items'][0]['key']}": "Agence maritime — service opérations",            # a text the registry leaves blank: kept
            f"v_{by_name['subject']['key']}": "Débit de pompage insuffisant / Slow pumping rate",  # a suggestion of an open list: kept
            f"v_{by_name['recipient']['key']}": terminal,                                          # the party of THIS call: not kept
            f"v_{by_name['Date']['key']}": "2026-11-25",                                          # a date: not kept
            **type_row(facts, 0, at="2026-11-25T08:00", fact="Fait de cette escale", ref="jalon ALL_FAST")}  # the facts of this call: not kept
    template = fill.keep_model(call, age, entry, post, "Lettre type")
    kept = template.values
    assert kept[head["items"][0]["key"]] == "Agence maritime — service opérations" and kept[by_name["subject"]["key"]].startswith("Débit de pompage")
    assert by_name["recipient"]["key"] not in kept and by_name["Date"]["key"] not in kept
    assert not any(c["key"] in kept for row in facts["grid"] for c in row if c["key"]) and not any(k.startswith("#rows:") for k in kept)
    # the results of a certificate belong to the call; the laboratory's own test and its method are its model
    ins = act(world, call, "INS")
    lab = fill.open_entry(call, ins, "QUALITY_CERT")
    tests = section(fill.sections_for(call, "QUALITY_CERT", lab.values, ins), "Analysis results")
    own = typed_rows(tests)[0]
    cells = tests["grid"][own]
    lab_post = {f"v_{cells[0]['key']}": "Conductivité (pS/m)", f"v_{cells[1]['key']}": "ASTM D2624", f"v_{cells[2]['key']}": "50", f"v_{cells[4]['key']}": "210", f"v_{cells[5]['key']}": "OK"}
    lab_model = fill.keep_model(call, ins, lab, lab_post, "Essais du laboratoire").values
    assert lab_model[cells[0]["key"]] == "Conductivité (pS/m)" and lab_model[cells[1]["key"]] == "ASTM D2624" and lab_model[cells[2]["key"]] == "50"
    assert cells[4]["key"] not in lab_model and cells[5]["key"] not in lab_model  # the result and the verdict are this call's


@pytest.mark.django_db
def test_the_document_is_filed_under_the_rule_the_screen_showed(world):
    """A person who issues a form under two roles has what either allows — on the screen and in the filed document,
    whichever of its roles it files under."""
    from apps.core.models import User
    from apps.registry.services import calls as call_svc
    from apps.registry.services.context import actor_for_call

    from .conftest import force_done, make_call

    depot = Organization.objects.create(port=world.port, name="Depot and Services", allowed_roles=["TER", "PRE"], email="depot@org.test")
    user = User.objects.create_user(email="depot@test.local", password="pw-test-123456", full_name="Depot User", organization=depot, roles=["TER", "PRE"])
    call = make_call(world, parties=[(depot, "TER"), (depot, "PRE"), (world.orgs.surveyor, "INS")])
    force_done(call, ["M0:02", "M0:03", "M0:05"])
    call_svc.declare_call(call, act(world, call, "AGE"))
    FormPolicy.objects.create(port=world.port, form_code="PROTEST", role="TER", allow_texts=False)
    both = actor_for_call(call, user=user, strong_auth=True)
    assert {"TER", "PRE"} <= set(both.roles) and fill.policy_of(call, both, "PROTEST").texts
    assert not fill.policy_for(world.port, "PROTEST", ["TER"]).texts  # the terminal alone would not rewrite the letter
    entry = fill.open_entry(call, both, "PROTEST")
    block = section(fill.sections_for(call, "PROTEST", entry.values, both), "Reservations")["blocks"][0]
    doc = fill.submit(call, both, entry, {f"v_{block['fr_key']}": "Réserve propre au dépôt.", f"v_{block['en_key']}": "Reservation written by the depot."}, as_role="TER")
    assert doc.issuer_role == "TER" and "Reservation written by the depot." in body(doc)


# ------------------------------------------------------------------------------------------------ what a draft keeps
class _Posted(HTMLParser):
    """What a browser posts for the form ``#fillform`` of a page when nothing is touched: every named input, the
    chosen option of every list, the text of every text area — a control that is disabled posts nothing."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fields: dict = {}
        self.inside, self.select, self.area, self.option = False, None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.inside = a.get("id") == "fillform"
        if not self.inside or "disabled" in a:
            return
        if tag == "input" and a.get("name") and a.get("type") not in ("checkbox", "radio", "submit", "button", "file"):
            self.fields[a["name"]] = a.get("value") or ""
        elif tag == "input" and a.get("name") and a.get("type") in ("checkbox", "radio") and "checked" in a:
            self.fields[a["name"]] = a.get("value") or "on"
        elif tag == "select" and a.get("name"):
            self.select = a["name"]
            self.fields.setdefault(self.select, None)
        elif tag == "option" and self.select:
            if self.fields[self.select] is None or "selected" in a:
                self.fields[self.select] = a.get("value") or ""
        elif tag == "textarea" and a.get("name"):
            self.area = a["name"]
            self.fields[self.area] = ""

    def handle_data(self, data):
        if self.area:
            self.fields[self.area] += data

    def handle_endtag(self, tag):
        if tag == "form":
            self.inside = False
        elif tag == "select":
            self.select = None
        elif tag == "textarea" and self.area:
            self.fields[self.area] = self.fields[self.area].removeprefix("\n").replace("\n", "\r\n")  # as browsers post it
            self.area = None


def posted_by(page: str) -> dict:
    parser = _Posted()
    parser.feed(page)
    return {name: value or "" for name, value in parser.fields.items()}


def field_of(sections, label_en):
    return next(i for s in sections if s["kind"] == "fields" for i in s["items"] if i["en"] == label_en)


@pytest.mark.django_db
def test_a_draft_keeps_what_the_person_changed_never_a_copy_of_what_the_registry_said(world, client):
    """Found on the captures of the pumping log (26/11/2026), there since 1.8: the page posts back the values the
    registry filled, the draft kept them all, and once the registry had moved on they were shown — and printed — as
    corrections made by the issuer."""
    call = declared(world)
    ter = act(world, call, "TER")
    login(client, world, "TER")
    url = f"/escales/{call.pk}/formulaires/TERMINAL_RECEIPT/remplir/"
    first = fill.sections_for(call, "TERMINAL_RECEIPT", {}, ter)
    flag, berth = field_of(first, "Flag / type"), field_of(first, "Berth / area")
    remark, _label = first_blank_field(call, "TERMINAL_RECEIPT")
    assert flag["value"] == "Liberia — Product tanker"
    page = posted_by(client.get(url).content.decode())
    assert page[f"v_{flag['key']}"] == "Liberia — Product tanker" and page[f"r_{flag['key']}"] == "Liberia — Product tanker"  # what the registry gave, beside the place
    # the terminal corrects the berth and types a remark; it leaves the rest as the registry filled it
    assert client.post(url, {**page, f"v_{berth['key']}": "Jetty 2, inner side", f"v_{remark}": "Received at 14:05", "do": "save"}).status_code == 302
    entry = FormEntry.objects.get(call=call, code="TERMINAL_RECEIPT")
    assert entry.values[berth["key"]] == "Jetty 2, inner side" and entry.values[remark] == "Received at 14:05"
    assert flag["key"] not in entry.values  # nothing the person did: nothing to keep
    # the registry moves on (the flag of the vessel is rectified): the draft follows it, and keeps the one correction
    call.vessel.flag = "Panama"
    call.vessel.save()
    now = fill.sections_for(call, "TERMINAL_RECEIPT", entry.values, ter)
    assert field_of(now, "Flag / type")["value"] == "Panama — Product tanker" and field_of(now, "Flag / type")["corrected_from"] is None
    assert field_of(now, "Berth / area")["value"] == "Jetty 2, inner side" and field_of(now, "Berth / area")["corrected_from"] == "Quay / jetty"
    assert fill.changes(now)["corrections"] == 1
    # a page opened before the registry moved and posted after it: what the page showed then is no correction either
    opened = posted_by(client.get(url).content.decode())
    assert opened[f"v_{flag['key']}"] == "Panama — Product tanker" and opened[f"v_{berth['key']}"] == "Jetty 2, inner side"
    call.vessel.flag = "Malta"
    call.vessel.save()
    client.post(url, {**opened, "do": "save"})
    entry.refresh_from_db()
    assert flag["key"] not in entry.values and entry.values[berth["key"]] == "Jetty 2, inner side"
    now = fill.sections_for(call, "TERMINAL_RECEIPT", entry.values, ter)
    assert field_of(now, "Flag / type")["value"] == "Malta — Product tanker" and fill.changes(now)["corrections"] == 1
    # the filed document says one correction, and prints the registry's flag as the registry gives it
    doc = fill.submit(call, ter, entry, {})
    printed = body(doc)
    assert "Malta — Product tanker" in printed and "Liberia" not in printed and "Panama" not in printed
    assert printed.count("corrected by the issuer — registry:") == 1 and "corrected by the issuer — registry: Quay / jetty" in printed
    # the next edition starts from the last one: the correction is still the issuer's, the rest is the registry's of the day
    call.vessel.flag = "Liberia"
    call.vessel.save()
    again = posted_by(client.get(url).content.decode())
    assert again[f"v_{flag['key']}"] == "Liberia — Product tanker" and again[f"v_{berth['key']}"] == "Jetty 2, inner side"
    # typing the value of the registry back withdraws a correction
    client.post(url, {**again, f"v_{berth['key']}": "Quay / jetty", "do": "save"})
    draft = FormEntry.objects.get(call=call, code="TERMINAL_RECEIPT", status="DRAFT")
    assert berth["key"] not in draft.values and draft.values[remark] == "Received at 14:05"
    assert fill.changes(fill.sections_for(call, "TERMINAL_RECEIPT", draft.values, ter))["corrections"] == 0
    # a correction posted without the page (no “r_”) is kept when it differs from the registry, left when it does not
    client.post(url, {"do": "save", f"v_{berth['key']}": "Quay / jetty", f"v_{flag['key']}": "Liberia — Chemical tanker"})
    draft.refresh_from_db()
    assert berth["key"] not in draft.values and draft.values[flag["key"]] == "Liberia — Chemical tanker"


@pytest.mark.django_db
def test_a_figure_of_the_registry_shown_where_nothing_computes_is_not_kept_either(world, client):
    """A place computed when it can be and typed otherwise: when the computation has nothing to work with, the page
    shows what the registry says — the planned tonnes of a shore sheet opened without its cubic metres. Posted back
    as it was shown, it is no value typed; typed over, it is the person's."""
    call = declared(world)
    ter = act(world, call, "TER")
    meas_svc.open_pumping_sheet(call, ter, tank="TK-101", start_level_mm="1325", m3_per_metre="1684", planned_quantity_mt="23000")
    planned = field_of(fill.sections_for(call, "PUMPING_LOG", {}, ter), "Planned quantity (t)")
    assert planned["calc"] and planned["free"] and not planned["computed"] and planned["input"] == "23000.000" and planned["served"]
    login(client, world, "TER")
    url = f"/escales/{call.pk}/formulaires/PUMPING_LOG/remplir/"
    page = posted_by(client.get(url).content.decode())
    assert page[f"v_{planned['key']}"] == page[f"r_{planned['key']}"] == "23000.000"
    client.post(url, {**page, "do": "save"})
    entry = FormEntry.objects.get(call=call, code="PUMPING_LOG")
    assert planned["key"] not in entry.values
    client.post(url, {**page, f"v_{planned['key']}": "22950", "do": "save"})
    entry.refresh_from_db()
    assert entry.values[planned["key"]] == "22950"
    now = field_of(fill.sections_for(call, "PUMPING_LOG", entry.values, ter), "Planned quantity (t)")
    assert now["value"] == "22950" and now["corrected_from"] == "23000.000"


@pytest.mark.django_db
def test_a_table_opened_to_corrections_and_a_wording_left_as_it_is_keep_nothing(world, client):
    call = declared(world)
    age = act(world, call, "AGE")
    login(client, world, "AGE")
    sheet = f"/escales/{call.pk}/formulaires/TIME_SHEET/remplir/"
    activities = section(fill.sections_for(call, "TIME_SHEET", {}, age), "B · Standard activities")
    client.post(sheet, {"do": f"amend:{activities['skey']}"})
    page = posted_by(client.get(sheet).content.decode())
    amended = [name for name in page if name.startswith("v_a-")]
    assert amended  # the values of the registry are offered for correction…
    client.post(sheet, {**page, "do": "save"})
    entry = FormEntry.objects.get(call=call, code="TIME_SHEET")
    assert not [k for k in entry.values if k.startswith("a-")]  # …and none is kept when none was changed
    letter = f"/escales/{call.pk}/formulaires/PROTEST/remplir/"
    page = posted_by(client.get(letter).content.decode())
    block = section(fill.sections_for(call, "PROTEST", {}, age), "Reservations")["blocks"][0]
    assert page[f"v_{block['fr_key']}"].replace("\r\n", "\n").strip() == block["std_fr"].strip()
    client.post(letter, {**page, f"v_{block['en_key']}": "All our rights are reserved, in our own words.", "do": "save"})
    kept = FormEntry.objects.get(call=call, code="PROTEST").values
    assert kept[block["en_key"]] == "All our rights are reserved, in our own words."
    assert [k for k in kept if k.startswith("p-")] == [block["en_key"]]  # the standard wording left as it is, is not copied
    model = fill.keep_model(call, age, FormEntry.objects.get(call=call, code="PROTEST"), {}, "Réserves maison").values
    assert [k for k in model if k.startswith("p-")] == [block["en_key"]]  # a model keeps the wording the organisation wrote, not the standard of the day


@pytest.mark.django_db
def test_an_entry_kept_by_an_earlier_version_restarts_from_the_registry_where_the_registry_speaks(world, client):
    """Before 1.10 a draft and a filed edition kept a copy of every value the registry gave, beside what the person
    typed: nothing tells a correction from a copy. The migration marks those entries; where the registry speaks they
    restart from it, the page says how many places that concerns, and the first save turns the page."""
    from importlib import import_module

    from django.apps import apps as django_apps

    call = declared(world)
    ter = act(world, call, "TER")
    first = fill.sections_for(call, "TERMINAL_RECEIPT", {}, ter)
    flag, berth = field_of(first, "Flag / type"), field_of(first, "Berth / area")
    remark, _label = first_blank_field(call, "TERMINAL_RECEIPT")
    entry = FormEntry.objects.create(call=call, code="TERMINAL_RECEIPT", organization=ter.org, user=ter.user, author_label=ter.label,
                                     values={flag["key"]: "Liberia — Product tanker", berth["key"]: "Jetty 2", remark: "Typed with 1.9"})
    import_module("apps.registry.migrations.0027_form_entries_before_1_10").mark(django_apps, None)
    entry.refresh_from_db()
    assert entry.values[fill.EARLIER] == "1"
    call.vessel.flag = "Panama"
    call.vessel.save()
    sections = fill.sections_for(call, "TERMINAL_RECEIPT", entry.values, ter)
    assert field_of(sections, "Flag / type")["value"] == "Panama — Product tanker" and field_of(sections, "Berth / area")["value"] == "Quay / jetty"
    assert field_of(sections, _label)["value"] == "Typed with 1.9"  # what the registry leaves blank is the person's
    assert fill.changes(sections)["corrections"] == 0 and fill.left_to_registry(sections) == 2
    login(client, world, "TER")
    url = f"/escales/{call.pk}/formulaires/TERMINAL_RECEIPT/remplir/"
    page = client.get(url).content.decode()
    assert "kept with an earlier version" in page
    client.post(url, {**posted_by(page), f"v_{berth['key']}": "Jetty 2, inner side", "do": "save"})
    entry.refresh_from_db()
    assert fill.EARLIER not in entry.values and flag["key"] not in entry.values and entry.values[berth["key"]] == "Jetty 2, inner side"
    assert "kept with an earlier version" not in client.get(url).content.decode()
