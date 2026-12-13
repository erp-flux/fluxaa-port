"""FLUXAA Port — test de bout en bout par l'interface (Playwright, Chromium) — docs/spec/14 §14.3.

Rejoue, avec les comptes de démonstration d'une installation neuve (second facteur imposé), une escale complète
du brouillon à l'archivage à travers les écrans — chaque demande et chaque décision, les actes déposés d'eux-mêmes,
les services nautiques, les jalons et contresignatures, les tâches, les documents, les mesures, le journal de
pompage, les contestations, les échanges, les étapes, les formulaires émis par chaque partie, le rapport des faits,
le capitaine par code, une partie par lien, la sûreté N4, l'export, l'API — puis, depuis la version 1.5, les feux
verts de chaque partie et leur retrait, la validité de l'annonce et sa reprise sur une escale obsolète, l'accès
partiel d'une agence associée fixé par l'agent principal, le transbordement navire-navire, l'exécution des tâches en
ligne, l'annonce d'une escale de vrac sec avec ses documents attendus, la conférence de placement et le plan
d'occupation — puis, depuis la version 1.11, l'interface elle-même : les deux thèmes gardés sur l'appareil, le menu en
colonne, en rail ou replié selon la largeur, le plan des postes sans barres qui se recouvrent, les contrastes mesurés
dans le navigateur, l'impression en clair — puis ouvre chaque écran avec chaque rôle. Chaque vérification est consignée
(attendu / observé / résultat) dans <sortie>/results.json, avec ses captures.

Préalables : une installation neuve (bases vides, `load_demo` des deux ports avec le même mot de passe), le serveur
joignable, `pip install playwright pyotp` et `playwright install chromium`. Les clés TOTP des décideurs sont lues
dans la sortie de `load_demo` (fichiers passés par --secrets). Le lien d'une partie convoquée par courriel est relu
dans le journal du serveur quand il est fourni (--mail-log : sortie du backend de courriel « console »).

    python scripts/test_interface.py --base http://127.0.0.1:8000 --password Demo-Fluxaa-2026 \
        --secrets deploy/windows/load_demo-TGLFW.log deploy/windows/load_demo-SLFNA.log --out /tmp/test-interface
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import time
import traceback

import pyotp
from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

ARGS = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
ARGS.add_argument("--base", default="http://127.0.0.1:8000")
ARGS.add_argument("--password", default="Demo-Fluxaa-2026")
ARGS.add_argument("--secrets", nargs="*", default=[], help="sorties de load_demo (clés TOTP des décideurs)")
ARGS.add_argument("--mail-log", default="", help="journal où le backend de courriel « console » écrit les convocations")
ARGS.add_argument("--out", default="test-interface")
ARGS.add_argument("--only-19", action="store_true", help="seulement la section de la version 1.9 (mise au point), sur une installation déjà parcourue")
ARGS.add_argument("--only-110", action="store_true", help="seulement la section de la version 1.10 (mise au point), sur une installation déjà parcourue")
ARGS.add_argument("--only-111", action="store_true", help="seulement la section de la version 1.11 (mise au point), sur une installation déjà parcourue")
OPTS = ARGS.parse_args()
BASE = OPTS.base.rstrip("/")
PW = OPTS.password
HERE = pathlib.Path(OPTS.out)
HERE.mkdir(parents=True, exist_ok=True)
SHOTS = HERE / "shots"
SHOTS.mkdir(exist_ok=True)
FILES = HERE / "files"
FILES.mkdir(exist_ok=True)
REPO = pathlib.Path(__file__).resolve().parent.parent
RESULTS = []
SECRETS = {}
for name in OPTS.secrets:
    for line in pathlib.Path(name).read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\s*[A-Z,]{3,}\s+(\S+@\S+)\s+TOTP\s+([A-Z2-7]+)\s*$", line)
        if m:
            SECRETS[m.group(1)] = m.group(2)

NOW = dt.datetime.now().replace(second=0, microsecond=0)
USER_OF = {}


def imo_number(offset=0):
    base = "98" + str(int(time.time()) + offset)[-4:]
    check = sum(int(d) * w for d, w in zip(base, (7, 6, 5, 4, 3, 2))) % 10
    return base + str(check)


IMO = imo_number()
IMO_BULK = imo_number(4321)  # the dry-bulk call announced in the 1.5 section
IMO_OUTER = imo_number(4322)  # the vessel announced alongside MT ATLANTIC DEMO (double banking, 1.6)
IMO_OUTER2 = imo_number(4323)  # the same, by the other agency
IMO_DAUGHTER = imo_number(4324)  # a daughter vessel of the other agency naming the mother vessel of an STS (1.6)
IMO_TYPED = imo_number(4325)  # a new vessel typed in an announcement first refused, then accepted as typed (1.6)
IMO_GOLFE = imo_number(4326)  # the daughter vessel of an agency the port does not know yet (1.6)


def local(delta_hours=0):
    return (NOW + dt.timedelta(hours=delta_hours)).strftime("%Y-%m-%dT%H:%M")


def soon(minutes=1):
    """A fact time just after now (the registry accepts up to five minutes ahead): after an authorization
    delivered a moment ago, and never in the past of it."""
    return (dt.datetime.now().replace(second=0, microsecond=0) + dt.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M")


def step_up(page):
    """The second factor asked again before a decision (ENF-3.1): enter the code, come back to the form."""
    if "/compte/mfa/verifier/" in page.url:
        email = USER_OF.get(page)
        secret = SECRETS.get(email or "")
        if not secret:
            return False
        page.fill("#code", pyotp.TOTP(secret).now())
        page.click("button.btn")
        page.wait_for_load_state("load")
        return True
    return False


def pdf_file(name: str, title: str) -> str:
    """A minimal valid PDF, enough for an upload."""
    path = FILES / name
    if not path.exists():
        content = f"BT /F1 18 Tf 50 750 Td ({title}) Tj ET".encode("latin-1")
        objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
                b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
        out = b"%PDF-1.4\n"
        offsets = []
        for i, o in enumerate(objs, 1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        for off in offsets:
            out += f"{off:010d} 00000 n \n".encode()
        out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        path.write_bytes(out)
    return str(path)


# ------------------------------------------------------------------------------------------ journal des vérifications
class Check:
    n = 0


def record(section, title, role, expected, ok, observed, page=None, shot=None):
    Check.n += 1
    entry = {"n": Check.n, "section": section, "title": title, "role": role, "expected": expected,
             "observed": (observed or "")[:600], "status": "NA" if ok is None else ("OK" if ok else "KO"), "shot": ""}
    if page is not None and shot:
        file = SHOTS / f"{Check.n:03d}-{shot}.png"
        try:
            page.screenshot(path=str(file), full_page=False)
            entry["shot"] = file.name
        except Exception as exc:  # noqa: BLE001
            entry["shot"] = f"(capture impossible : {exc})"
    RESULTS.append(entry)
    print(f"[{entry['status']}] {Check.n:03d} {section} — {title} ({role}) :: {entry['observed'][:140]}")
    return ok


def flashes(page):
    return [(f.get_attribute("class") or "", f.inner_text().strip()) for f in page.locator(".flash").all()]


def flash_text(page):
    return " | ".join(f"{c.replace('flash', '').strip()}: {t}" for c, t in flashes(page))


def has_success(page):
    return any("success" in c or "warning" in c for c, _ in flashes(page)) and not has_error(page)


def has_error(page):
    return any("error" in c for c, _ in flashes(page)) or page.locator(".refusal").count() > 0


def refusal_text(page):
    loc = page.locator(".refusal")
    return loc.first.inner_text().strip()[:500] if loc.count() else ""


def page_ok(page, response):
    text = page.content()
    return response is not None and response.status < 400 and "Traceback" not in text and "Server Error" not in text


# ----------------------------------------------------------------------------------------------- sessions
class Session:
    def __init__(self, browser, key, width=1366, locale="fr-FR"):
        self.key = key
        self.ctx = browser.new_context(viewport={"width": width, "height": 900}, locale=locale, service_workers="block")
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(15000)
        self.page.on("dialog", lambda d: d.accept())

    def goto(self, path):
        return self.page.goto(BASE + path, wait_until="load")

    def close(self):
        self.ctx.close()


def login(browser, email, width=1366):
    s = Session(browser, email, width)
    p = s.page
    p.goto(BASE + "/compte/connexion/")
    p.fill("#id_username", email)
    p.fill("#id_password", PW)
    p.click("button.btn")
    p.wait_for_load_state("load")
    USER_OF[p] = email
    if "/compte/mfa/verifier/" in p.url:
        secret = SECRETS.get(email)
        if not secret:
            raise RuntimeError(f"no TOTP secret for {email}")
        p.fill("#code", pyotp.TOTP(secret).now())
        p.click("button.btn")
        p.wait_for_load_state("load")
    return s


def master_session(browser, code, width=390):
    s = Session(browser, "master", width)
    p = s.page
    p.goto(BASE + "/bord/")
    p.fill("#code", code)
    p.click("button.btn")
    p.wait_for_load_state("load")
    return s


def link_session(browser, url, name, width=1366):
    s = Session(browser, "link", width)
    p = s.page
    p.goto(url)
    p.wait_for_load_state("load")
    if p.locator("#name").count():
        p.fill("#name", name)
        p.click("button.btn")
        p.wait_for_load_state("load")
    return s


# ----------------------------------------------------------------------------------------------- formulaires
def _form(page, action, match=None, index=0):
    forms = page.locator(f'form[action$="/action/{action}/"]')
    count = forms.count()
    if count == 0:
        raise AssertionError(f"no form for action {action} on {page.url}")
    if match:
        for i in range(count):
            f = forms.nth(i)
            if all(f.locator(f'input[name="{k}"]').count() and f.locator(f'input[name="{k}"]').first.input_value() == str(v)
                   for k, v in match.items()):
                return f
        raise AssertionError(f"no form for action {action} matching {match} (among {count})")
    return forms.nth(index)


def submit(page, action, fields=None, match=None, index=0, button=None, _retry=True):
    """Fill and submit the form of an action through its own submit button; returns the flash / refusal text.
    A decision may first ask for the second factor (step-up): the code is entered and the form submitted again."""
    form = _form(page, action, match, index)
    details = form.locator("xpath=ancestor::details[1]")
    if details.count():
        details.first.evaluate("d => { d.open = true }")
    for key, value in (fields or {}).items():
        field = form.locator(f'[name="{key}"]').first
        tag = field.evaluate("e => e.tagName.toLowerCase()")
        typ = (field.get_attribute("type") or "").lower()
        if tag == "select":
            field.select_option(str(value))
        elif typ == "checkbox":
            if value:
                field.check()
            else:
                field.uncheck()
        elif typ == "radio":
            form.locator(f'[name="{key}"][value="{value}"]').check()
        elif typ == "file":
            field.set_input_files(value)
        elif typ == "hidden":
            field.evaluate("(e, v) => { e.value = v }", str(value))
        else:
            field.fill(str(value))
    if button:
        btn = form.locator(f'button[name="{button[0]}"][value="{button[1]}"]')
    else:
        btn = form.locator("button:not([type=button])").last
    btn.click()
    page.wait_for_load_state("load")
    if _retry and step_up(page):
        return submit(page, action, fields, match, index, button, _retry=False)
    return flash_text(page) or refusal_text(page)


def select_like(select, pattern):
    """select_option by a regular expression on the option text (Playwright only takes exact labels)."""
    rx = re.compile(pattern, re.I) if isinstance(pattern, str) else pattern
    for opt in select.locator("option").all():
        if rx.search(opt.inner_text()):
            select.select_option(opt.get_attribute("value"))
            return opt.inner_text()
    raise AssertionError(f"no option matching {rx.pattern}")


def tab(session, call_id, name):
    session.goto(f"/escales/{call_id}/?tab={name}")
    return session.page


def documents_titles(session, call_id):
    page = tab(session, call_id, "documents")
    return [a.inner_text().strip() for a in page.locator("table.grid tr td:first-child > a").all()]


def status_chip(page):
    loc = page.locator(".callhead .chip.status")
    return loc.first.inner_text().strip() if loc.count() else ""


# ----------------------------------------------------------------------------------------------- feux verts (1.5)
def lights(page):
    """The green-light panel of the overview tab: role → state chip text, as the page shows them."""
    out = {}
    for light in page.locator("#feux-verts .light").all():
        role = light.locator(".light-head b").first.inner_text().strip()
        out[role] = light.locator(".light-head .chip").first.inner_text().strip()
    return out


def give_light(session, call_id, note=""):
    """The party gives its own green light from the overview panel (only its own light offers the button)."""
    page = tab(session, call_id, "apercu")
    forms = page.locator('#feux-verts form[action$="/action/task_complete/"]')
    if not forms.count():
        return "pas de bouton « Donner le feu vert »"
    form = forms.first
    form.locator("xpath=ancestor::details[1]").first.evaluate("d => { d.open = true }")
    if note:
        form.locator('input[name="note"]').fill(note)
    form.locator("button:not([type=button])").last.click()
    page.wait_for_load_state("load")
    if step_up(page):
        return give_light(session, call_id, note)
    return flash_text(page) or refusal_text(page)


def withdraw_light(session, call_id, reason):
    page = tab(session, call_id, "apercu")
    forms = page.locator('#feux-verts form[action$="/action/green_withdraw/"]')
    if not forms.count():
        return "pas de bouton « Retirer »"
    form = forms.first
    form.locator("xpath=ancestor::details[1]").first.evaluate("d => { d.open = true }")
    form.locator('input[name="reason"]').fill(reason)
    form.locator("button:not([type=button])").last.click()
    page.wait_for_load_state("load")
    if step_up(page):
        return withdraw_light(session, call_id, reason)
    return flash_text(page) or refusal_text(page)


def nav_tabs(page):
    return [a.evaluate("e => (e.childNodes[0] && e.childNodes[0].textContent || '').trim()") for a in page.locator("nav.tabs a").all()]


# ----------------------------------------------------------------------------------------------- scénario
def scenario(browser):
    S = "Escale de bout en bout"
    age = login(browser, "age.tglfw@demo.fluxaa.test")
    p = age.page
    record("Accès", "Connexion de l'agence (sans second facteur)", "AGE", "tableau de bord", p.url.rstrip("/") == BASE,
           p.url, p, "connexion-agence")

    cap = login(browser, "cap.tglfw@demo.fluxaa.test")
    record("Accès", "Connexion de la capitainerie avec code TOTP", "CAP", "tableau de bord après le second facteur",
           cap.page.url.rstrip("/") == BASE, cap.page.url, cap.page, "connexion-capitainerie")

    # mauvais code
    bad = Session(browser, "bad")
    bp = bad.page
    bp.goto(BASE + "/compte/connexion/")
    bp.fill("#id_username", "dir.slfna@demo.fluxaa.test")
    bp.fill("#id_password", PW)
    bp.click("button.btn")
    bp.wait_for_load_state("load")
    if "/compte/mfa/verifier/" in bp.url:
        bp.fill("#code", "000000")
        bp.click("button.btn")
        bp.wait_for_load_state("load")
        record("Accès", "Un code TOTP faux est refusé", "DIR (SLFNA)", "reste sur la page du second facteur, message d'erreur",
               "/compte/mfa/verifier/" in bp.url and has_error(bp),
               bp.url + " " + flash_text(bp), bp, "totp-faux")
    else:
        record("Accès", "Un code TOTP faux est refusé", "DIR (SLFNA)", "reste sur la page du second facteur, message d'erreur",
               None, "second facteur non imposé sur cette installation (FLUXAA_MFA_ENFORCED=0) : vérification non jouée", bp, "totp-faux")
    bad.close()

    # ----- 1. annonce
    p = age.page
    age.goto("/escales/nouvelle/")
    p.select_option("#vessel", "")
    p.locator("details.action summary").first.click()
    p.fill("#new_imo", IMO)
    p.fill("#new_name", "MT Test E2E " + IMO[-3:])
    p.fill("#new_flag", "Liberia")
    p.fill("#new_type", "Product tanker")
    p.fill("#new_dwt", "47000")
    p.check('input[name="kind"][value="JETTY"]')
    select_like(p.locator("#requested_berth"), "LFW-APP")
    p.check('input[name="operations"][value="M1"]')
    p.fill("#eta", local(48))
    p.fill("#etb", local(52))
    p.fill("#ets", local(54))
    p.fill("#etc", local(78))
    p.fill("#etd", local(84))
    p.fill("#product", "Gasoil 10 ppm")
    p.fill("#quantity", "30000")
    p.fill("#voyage", "E2E-01")
    p.fill("#last_port", "Tema")
    p.fill("#next_port", "Abidjan")
    rows = p.locator("tr[data-party-row]")
    rows.nth(0).locator('select[name="party_role"]').select_option("TER")
    select_like(rows.nth(0).locator('select[name="party_org"]'), "Terminal pétrolier|Oil terminal")
    rows.nth(1).locator('select[name="party_role"]').select_option("PRE")
    rows.nth(1).locator('select[name="party_org"]').select_option("new")
    rows.nth(1).locator('input[name="party_name"]').fill("Laboratoire E2E")
    rows.nth(1).locator('input[name="party_kind"]').fill("Laboratoire d'analyses")
    rows.nth(1).locator('input[name="party_email"]').fill("labo.e2e@example.org")
    rows.nth(1).locator('input[name="party_phone"]').fill("+228 90 00 00 00")
    rows.nth(2).locator('select[name="party_role"]').select_option("INS")
    select_like(rows.nth(2).locator('select[name="party_org"]'), "Inspect|Survey|Contrôle")
    p.click("button.btn:has-text('Créer')")
    p.wait_for_load_state("load")
    m = re.search(r"/escales/(\d+)/", p.url)
    call_id = int(m.group(1)) if m else None
    ref = p.locator(".callhead .ref").first.inner_text().strip() if p.locator(".callhead .ref").count() else ""
    record(S, "Annonce d'une escale : navire nouveau, poste demandé, M1, trois parties dont une organisation nouvelle", "AGE",
           "escale créée en brouillon avec sa référence", call_id is not None and "Brouillon" in status_chip(p),
           f"{p.url} {ref} {status_chip(p)} {flash_text(p)}", p, "annonce")
    if call_id is None:
        raise RuntimeError("call not created: " + flash_text(p))
    head = p.locator(".callhead").inner_text()
    val = p.locator("#validite").inner_text() if p.locator("#validite").count() else ""
    record(S, "1.5 — L'annonce porte sa nature de cargaison et sa validité (15 jours par défaut du port), comptée pour la facturation", "AGE",
           "en-tête « Vrac liquide », encart Validité « 15 jours » avec le reste à courir", "Vrac liquide" in head and "15 jours" in val and ("Reste" in val or "jusqu'au" in val),
           (head[:160] + " | " + val[:160]).replace("\n", " "), p, "annonce-validite")
    page = tab(age, call_id, "parties")
    names = page.locator("table.grid td:first-child").all_inner_texts()
    record(S, "Onglet Parties : la nouvelle organisation est enregistrée avec sa nature et invitée", "AGE",
           "Laboratoire E2E — Laboratoire d'analyses (PRE) dans la liste", any("Laboratoire E2E" in n for n in names) and any("Laboratoire d'analyses" in n for n in names),
           " / ".join(n.replace("\n", " ") for n in names)[:400], page, "parties-nouvelle-organisation")

    # ----- invitation de parties enregistrées depuis l'onglet Parties (armateur, prestataire déchets)
    for role, pattern, label in (("COM", "Armateur", "l'armateur / affréteur"), ("PRE", "déchets", "le prestataire déchets")):
        page = tab(age, call_id, "parties")
        form = _form(page, "party_add")
        form.locator("xpath=ancestor::details[1]").first.evaluate("d => { d.open = true }")
        form.locator('select[name="role"]').select_option(role)
        select_like(form.locator('select[name="organization"]'), pattern)
        form.locator("button:not([type=button])").last.click()
        page.wait_for_load_state("load")
        names = " ".join(page.locator("table.grid td:first-child").all_inner_texts())
        record(S, f"Invitation d'une organisation enregistrée ({label}) depuis l'onglet Parties", "AGE", "rôle ajouté à l'escale", has_success(page) and pattern.lower() in names.lower(), flash_text(page), page, f"invitation-{role.lower()}")

    # ----- accès capitaine et lien de partie
    page = tab(age, call_id, "parties")
    out = submit(page, "master_link", {"master_name": "Cdt Kofi Mensah", "channel": "PRINT", "note": "remis à bord"})
    code = ""
    mono = page.locator(".flash.success .mono")
    if mono.count() >= 2:
        code = mono.nth(1).inner_text().strip()
    record(S, "Accès du capitaine (code et lien, affichés une fois)", "AGE", "code XXXX-XXXX affiché", bool(re.match(r"^[A-Z0-9]{4}-[A-Z0-9]{4}$", code)), f"{code} {out}", page, "acces-capitaine")
    out = submit(page, "party_link", {"channel": "PRINT"})
    links = page.locator("ul.calllist li").all_inner_texts()
    record(S, "Lien d'accès d'une partie sans compte émis par l'agence", "AGE", "lien listé pour l'organisation", "Laboratoire E2E" in " ".join(links) or "success" in out, out[:200] + " / " + " ".join(links)[:300], page, "lien-partie")

    # ----- tâches de la déclaration : M0:05 (AGE), M0:02 (AGE, Q88), M0:03 (NAV, certificats, par le capitaine)
    page = tab(age, call_id, "taches")
    def task_id(page, number):
        row = page.locator(f"tr:has(td.code:text-is('{number}'))").first
        return row.locator('input[name="task_id"]').first.input_value()
    out = submit(page, "task_complete", {"note": "listes OFAC, ONU, UE : rien"}, match={"task_id": task_id(page, "05")})
    record(S, "Tâche M0:05 — confirmer le contrôle des sanctions", "AGE", "tâche faite", "success" in out, out, page, "tache-sanctions")
    page = tab(age, call_id, "documents")
    form = page.locator('form[action$="/action/document_upload/"]').last
    select_like(form.locator('select[name="task_id"]'), "M0:02")
    form.locator('select[name="type"]').select_option("Q88")
    form.locator('input[name="title"]').fill("Q88 MT Test E2E")
    form.locator('input[name="file"]').set_input_files(pdf_file("q88.pdf", "Q88 MT TEST E2E"))
    form.locator("button.btn").last.click()
    page.wait_for_load_state("load")
    record(S, "Tâche M0:02 — dépôt du Q88 par l'agence (document rattaché à la tâche)", "AGE", "document déposé, tâche faite", has_success(page) and "Q88" in " ".join(documents_titles(age, call_id)), flash_text(page), page, "depot-q88")

    # ----- 1.4 : préparation de la déclaration — qui répond de chaque élément manquant, et les moyens d'agir
    page = tab(age, call_id, "apercu")
    box = page.locator("#declaration")
    text = box.inner_text() if box.count() else ""
    record(S, "Aperçu « Avant la déclaration » : ce qui manque, qui en répond, les actions (déposer, relancer, remettre l'accès)", "AGE",
           "M0:03 listée avec le navire comme responsable et les boutons d'action", "M0:03" in text and ("Remettre" in text or "accès" in text.lower()),
           text[:400], page, "avant-declaration")
    out = submit(page, "declare")
    body = page.locator(".refusal").inner_text() if page.locator(".refusal").count() else out
    record(S, "Déclaration tentée trop tôt : le refus nomme la tâche manquante, qui en répond, et offre « Fournir le document » / « Remettre son accès au capitaine »", "AGE",
           "boîte de refus avec responsables et actions", "M0:03" in body and ("répond" in body or "answers" in body) and ("Fournir" in body or "Provide" in body),
           body[:400], page, "refus-declaration-responsables")
    page = tab(age, call_id, "parties")
    out = submit(page, "master_link", {"master_name": "Cdt Kofi Mensah", "channel": "EMAIL", "send_to": "capitaine.e2e@example.org", "note": "courriel"})
    mailed = ""
    if OPTS.mail_log and pathlib.Path(OPTS.mail_log).exists():
        log = pathlib.Path(OPTS.mail_log).read_text(encoding="utf-8", errors="replace")
        idx = log.rfind("capitaine.e2e@example.org")
        mailed = log[idx:idx + 2500] if idx >= 0 else ""
    record(S, "Accès capitaine envoyé par courriel avec la liste de ce que le port attend du navire (certificats M0:03…)", "AGE",
           "courriel contenant le code d'accès et la tâche M0:03", "M0:03" in mailed and "/bord/" in mailed, (mailed[:300] or out[:200]), page, "acces-capitaine-courriel")
    page = tab(age, call_id, "apercu")
    row = page.locator("#declaration li:has-text('M0:03')").first
    out = ""
    if row.count() and row.locator('form[action$="/action/remind/"]').count():
        row.locator('form[action$="/action/remind/"] button').first.click()
        page.wait_for_load_state("load")
        out = flash_text(page)
    record(S, "Relance du capitaine pour la tâche M0:03 depuis l'aperçu (courriel à l'adresse de l'accès, journalisée)", "AGE", "relance envoyée à 1 destinataire", "1 destinataire" in out or "1 recipient" in out, out[:200] or "pas de bouton Relancer", page, "relance")

    master = master_session(browser, code)
    mp = master.page
    record(S, "Capitaine : ouverture de l'escale par le code, sur téléphone", "NAV (capitaine)", "fiche de l'escale", f"/escales/{call_id}/" in mp.url, mp.url, mp, "capitaine-telephone")
    tab(master, call_id, "documents")
    form = mp.locator('form[action$="/action/document_upload/"]').last
    select_like(form.locator('select[name="task_id"]'), "M0:03")
    form.locator('select[name="type"]').select_option("CERTIFICATES")
    form.locator('input[name="file"]').set_input_files(pdf_file("certs.pdf", "CERTIFICATS STATUTAIRES"))
    form.locator("button.btn").last.click()
    mp.wait_for_load_state("load")
    record(S, "Tâche M0:03 — certificats statutaires déposés par le capitaine (sans compte)", "NAV (capitaine)", "document déposé sous le rôle NAV", has_success(mp), flash_text(mp), mp, "capitaine-certificats")

    # ----- déclaration
    page = tab(age, call_id, "apercu")
    out = submit(page, "declare")
    record(S, "Déclaration de l'escale : parties notifiées, feu vert demandé", "AGE", "statut Déclarée, demande de feu vert soumise", "Déclarée" in status_chip(page) and "success" in out, f"{status_chip(page)} {out}", page, "declaration")
    page = tab(age, call_id, "demandes")
    record(S, "La demande de feu vert existe (créée par la déclaration)", "AGE", "Feu vert — Soumise", "Feu vert" in page.content(), page.locator("article").first.inner_text()[:200] if page.locator("article").count() else "", page, "demande-feu-vert")

    # ----- vetting : TER demande, CAP décide → acte
    ter = login(browser, "ter.tglfw@demo.fluxaa.test")
    page = tab(ter, call_id, "demandes")
    ter.goto(f"/escales/{call_id}/?tab=demandes&type=VESSEL_ACCEPTANCE")
    page = ter.page
    vform = _form(page, "request_create")
    told = [vform.locator(f'[name="{key}"]').first.input_value() for key in ("product", "quantity", "requested_berth")]
    record(S, "(1.6) La demande d'acceptation du navire s'ouvre avec ce que l'escale dit déjà — le produit, la quantité et le poste de l'annonce —, que le terminal vérifie avant d'envoyer", "TER",
           "product, quantity et requested_berth préremplis : Gasoil 10 ppm, 30000, LFW-APP", told == ["Gasoil 10 ppm", "30000", "LFW-APP"] and "prérempli" in page.content().lower(),
           " | ".join(told), page, "vetting-prerempli")
    out = submit(page, "request_create", {"product": "Gasoil 10 ppm", "quantity": "30000", "requested_berth": "LFW-APP",
                                           "inspection": "SIRE 2.0 du 12/09/2026 — 2 observations closes", "psc_history": "aucune détention",
                                           "last_cargoes": "gasoil, gasoil, jet A1", "vetting_result": "accepté sous réserve : jour seulement"})
    record(S, "Demande d'acceptation du navire (vetting) déposée par le terminal", "TER", "demande soumise", "success" in out, out, page, "demande-vetting")

    page = tab(cap, call_id, "demandes")
    art = page.locator("article:has-text('Acceptation de navire')").first
    rid = art.locator('input[name="request_id"]').first.input_value()
    out = submit(page, "request_decide", {"decision": "APPROVED_COND", "conditions": "Accostage de jour uniquement", "reason": ""}, match={"request_id": rid})
    record(S, "Décision d'acceptation du navire (sous conditions) par la capitainerie", "CAP", "décision enregistrée", "success" in out, out, page, "decision-vetting")
    docs = documents_titles(cap, call_id)
    record(S, "ACTE DÉPOSÉ DE LUI-MÊME : « Autorisation — Acceptation de navire » dans les documents", "CAP", "document généré présent", any("Acceptation de navire" in d for d in docs), " ; ".join(docs), cap.page, "acte-vetting-documents")

    page = tab(cap, call_id, "demandes")
    art = page.locator("article:has-text('Feu vert')").first
    rid = art.locator('input[name="request_id"]').first.input_value()
    out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid})
    record(S, "Feu vert accordé", "CAP", "statut Acceptée", "Acceptée" in status_chip(page) and "success" in out, f"{status_chip(page)} {out}", page, "feu-vert")
    docs = documents_titles(cap, call_id)
    record(S, "Acte « Autorisation — Feu vert » déposé", "CAP", "document présent", any("Feu vert" in d for d in docs), " ; ".join(docs), cap.page, "acte-feu-vert")
    page = tab(cap, call_id, "demandes")
    vcode = page.locator("article:has-text('Feu vert') a.code").first.inner_text().strip()
    anon = Session(browser, "anon")
    anon.goto(f"/verifier/{vcode}/")
    record(S, "Vérification publique du code de l'autorisation (sans compte)", "public", "autorisation reconnue, en vigueur", "introuvable" not in anon.page.content().lower() and vcode in anon.page.content(), anon.page.locator("main").inner_text()[:300] if anon.page.locator("main").count() else anon.page.content()[:200], anon.page, "verification-publique")
    anon.close()

    # ----- 1.5 : le panneau des feux verts — capitainerie (décision), base navale, terminal, mandant
    page = tab(age, call_id, "apercu")
    st = lights(page)
    record(S, "1.5 — Panneau des feux verts : celui de la capitainerie est donné par sa décision, ceux de la base navale, du terminal et du mandant sont attendus", "AGE",
           "4 feux : Capitainerie « donné », les trois autres « attendu »", len(st) == 4 and sum(1 for v in st.values() if v == "donné") == 1 and sum(1 for v in st.values() if v == "attendu") == 3,
           json.dumps(st, ensure_ascii=False), page, "feux-verts-panneau")

    # ----- poste : AGE demande depuis l'onglet Tâches (exécution en ligne, 1.5), APO attribue → acte, statut Planifiée
    page = tab(age, call_id, "taches")
    out = submit(page, "request_create", {"window_from": local(52), "window_to": local(60), "arrival_draft": "11.8", "notes": "jour"}, match={"type": "BERTH"})
    record(S, "1.5 — Tâche M0:10 exécutée depuis l'onglet Tâches : la demande de poste et de créneau est déposée en ligne, sans passer par l'onglet Demandes", "AGE", "demande soumise, tâche faite", "success" in out, out, page, "demande-poste")
    apo = login(browser, "apo.tglfw@demo.fluxaa.test")
    page = tab(apo, call_id, "demandes")
    art = page.locator("article:has-text('Attribution de poste')").first
    rid = art.locator('input[name="request_id"]').first.input_value()
    form = _form(page, "request_decide", {"request_id": rid})
    form.locator("xpath=ancestor::details[1]").first.evaluate("d => { d.open = true }")
    form.locator('select[name="decision"]').select_option("APPROVED")
    select_like(form.locator('select[name="berth"]'), "LFW-APP")
    form.locator('input[name="conditions"]').fill("créneau confirmé")
    form.locator("button:not([type=button])").last.click()
    page.wait_for_load_state("load")
    if step_up(page):
        form = _form(page, "request_decide", {"request_id": rid})
        form.locator("xpath=ancestor::details[1]").first.evaluate("d => { d.open = true }")
        form.locator('select[name="decision"]').select_option("APPROVED")
        select_like(form.locator('select[name="berth"]'), "LFW-APP")
        form.locator("button:not([type=button])").last.click()
        page.wait_for_load_state("load")
    out = flash_text(page) or refusal_text(page)
    record(S, "Attribution du poste et du créneau par l'autorité portuaire", "APO", "statut Planifiée, poste LFW-APP", "Planifiée" in status_chip(page) and "LFW-APP" in page.locator(".callhead").inner_text(), f"{status_chip(page)} {out}", page, "attribution-poste")
    docs = documents_titles(apo, call_id)
    record(S, "Acte « Autorisation — Attribution de poste » déposé", "APO", "document présent", any("Attribution de poste" in d for d in docs), " ; ".join(docs), apo.page, "acte-poste")

    # ----- services nautiques, libre pratique, douane
    age.goto(f"/escales/{call_id}/?tab=demandes&type=MARINE_SERVICES")
    page = age.page
    form = _form(page, "request_create")
    form.locator('select[name="movement"]').select_option("ARRIVAL")
    form.locator('input[name="requested_time"]').fill(local(51))
    form.locator('input[name="tugs"]').fill("2")
    form.locator('input[name="mooring_gang"]').check()
    if form.locator('select[name="provider"]').count():
        form.locator('select[name="provider"]').select_option(index=1)
    form.locator("button:not([type=button])").last.click()
    page.wait_for_load_state("load")
    out = flash_text(page) or refusal_text(page)
    record(S, "Commande des services nautiques (pilote, 2 remorqueurs, lamaneurs) à l'arrivée", "AGE", "commande soumise", "success" in out, out, page, "commande-services")
    svc = login(browser, "svc.tglfw@demo.fluxaa.test")
    page = tab(svc, call_id, "demandes")
    art = page.locator("article:has-text('pilote')").first
    rid = art.locator('input[name="request_id"]').first.input_value()
    out = submit(page, "request_schedule", {"scheduled_for": local(51)}, match={"request_id": rid})
    record(S, "Confirmation de la réservation par les services nautiques", "SVC", "programmée", "success" in out, out, page, "services-confirmes")
    out = submit(page, "request_execute", match={"request_id": rid})
    record(S, "Prestation marquée exécutée", "SVC", "exécutée", "success" in out, out, page, "services-executes")

    adm = login(browser, "adm.tglfw@demo.fluxaa.test")
    for code_, label, fields in (("FREE_PRATIQUE", "Libre pratique", {"crew": "22", "health_events": "aucun"}),
                                 ("CUSTOMS_IMMIGRATION", "Formalités douanières", {"crew_list": True, "notes": "FAL 1 à 5 déposés au guichet"})):
        age.goto(f"/escales/{call_id}/?tab=demandes&type={code_}")
        out = submit(age.page, "request_create", fields)
        record(S, f"Demande « {label} » déposée", "AGE", "demande soumise", "success" in out, out, age.page, f"demande-{code_.lower()}")
        page = tab(adm, call_id, "demandes")
        art = page.locator(f"article:has-text('{label}')").first
        rid = art.locator('input[name="request_id"]').first.input_value()
        if code_ == "FREE_PRATIQUE":
            # 1.5 : la décision se prend aussi depuis la ligne de la tâche M0:21, sur l'onglet Tâches
            page = tab(adm, call_id, "taches")
            out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid})
            record(S, f"1.5 — Tâche M0:21 exécutée depuis l'onglet Tâches : décision « {label} » prise en ligne sur la ligne de la tâche", "ADM", "approuvée, acte déposé", "success" in out and any(label.split()[0] in d for d in documents_titles(adm, call_id)), out, adm.page, f"decision-{code_.lower()}")
            continue
        out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid})
        record(S, f"Décision « {label} » par les administrations", "ADM", "approuvée, acte déposé", "success" in out and any(label.split()[0] in d for d in documents_titles(adm, call_id)), out, adm.page, f"decision-{code_.lower()}")

    # ----- arrivée (capitaine), NOR (agence) → document NOR
    page = tab(master, call_id, "jalons")
    out = submit(page, "milestone", {"type": "ARRIVAL", "declared_at": local(-1), "note": "limite du port, pilote en attente"})
    record(S, "Jalon ARRIVAL enregistré par le capitaine (téléphone)", "NAV (capitaine)", "jalon enregistré", "success" in out, out, page, "jalon-arrivee-capitaine")
    page = tab(age, call_id, "jalons")
    out = submit(page, "milestone", {"type": "NOR_TENDERED", "declared_at": local(-1), "note": "remise au terminal et à l'affréteur"})
    record(S, "Jalon NOR_TENDERED enregistré par l'agence", "AGE", "jalon enregistré", "success" in out, out, page, "jalon-nor")
    docs = documents_titles(age, call_id)
    record(S, "La notice de disponibilité est déposée d'elle-même à la remise de la NOR", "AGE", "document « Notice de disponibilité »", any("Notice de disponibilité" in d or "NOR" in d for d in docs), " ; ".join(docs), age.page, "nor-document")
    page = tab(ter, call_id, "jalons")
    out = submit(page, "countersign", match={"milestone_id": page.locator("tr:has-text('NOR') input[name='milestone_id']").first.input_value()}) if page.locator("tr:has-text('NOR') input[name='milestone_id']").count() else "pas de bouton"
    record(S, "Le terminal contresigne la NOR (accusé de réception)", "TER", "contresignature enregistrée", "success" in out, out, page, "contresignature-nor")

    # ----- mouvement : AGE demande, CAP autorise → acte ; accostage par les services nautiques
    age.goto(f"/escales/{call_id}/?tab=demandes&type=MOVEMENT")
    out = submit(age.page, "request_create", {"movement": "ARRIVAL", "requested_time": local(0)})
    record(S, "Demande d'autorisation de mouvement (entrée)", "AGE", "soumise", "success" in out, out, age.page, "demande-mouvement")
    page = tab(cap, call_id, "demandes")
    art = page.locator("article:has-text('mouvement')").first
    rid = art.locator('input[name="request_id"]').first.input_value()
    out = submit(page, "request_decide", {"decision": "APPROVED", "conditions": "visibilité > 1 M, 2 remorqueurs"}, match={"request_id": rid})
    record(S, "1.5 — POINT D'ARRÊT : l'autorisation de mouvement est refusée tant que la base navale n'a pas donné son feu vert (M0:09b)", "CAP",
           "refus motivé nommant M0:09b", "09b" in out and "success" not in out, out[:300], page, "mouvement-refuse-feu-vert-base")
    sur = login(browser, "sur.tglfw@demo.fluxaa.test")
    out = give_light(sur, call_id, "transit vérifié, pas d'alerte")
    st = lights(sur.page)
    record(S, "1.5 — La base navale donne son feu vert depuis le panneau de l'aperçu", "SUR", "feu vert donné, 2 feux donnés sur 4", "success" in out and sum(1 for v in st.values() if v == "donné") == 2, out[:200] + " " + json.dumps(st, ensure_ascii=False), sur.page, "feu-vert-base-navale")
    page = tab(cap, call_id, "demandes")
    out = submit(page, "request_decide", {"decision": "APPROVED", "conditions": "visibilité > 1 M, 2 remorqueurs"}, match={"request_id": rid})
    record(S, "Autorisation de mouvement délivrée une fois le feu vert de la base navale donné", "CAP", "approuvée, acte déposé", "success" in out and any("mouvement" in d.lower() for d in documents_titles(cap, call_id)), out, cap.page, "autorisation-mouvement")
    page = tab(svc, call_id, "jalons")
    for mcode, h in (("PILOT_ON_BOARD_ARR", 1), ("FIRST_LINE", 2), ("ALL_FAST", 3)):
        out = submit(page, "milestone", {"type": mcode, "declared_at": soon(h)})
        record(S, f"Jalon {mcode} enregistré par les services nautiques", "SVC", "enregistré", "success" in out, out, page, f"jalon-{mcode.lower()}")
    page = tab(master, call_id, "jalons")
    out = submit(page, "milestone", {"type": "GANGWAY", "declared_at": soon(4)})
    record(S, "Jalon GANGWAY (passerelle) enregistré par le capitaine", "NAV (capitaine)", "enregistré", "success" in out, out, page, "jalon-gangway")
    page = tab(age, call_id, "apercu")
    record(S, "Après all fast : statut À quai, ATB renseignée dans l'en-tête", "AGE", "À quai", "quai" in status_chip(page).lower(), f"{status_chip(page)} — {page.locator('.callhead').inner_text()[:300]}", page, "a-quai")

    # ----- point d'arrêt : début de transfert refusé avant la liste de contrôle
    page = tab(ter, call_id, "jalons")
    out = submit(page, "milestone", {"type": "TRANSFER_START", "declared_at": soon(1)})
    record(S, "POINT D'ARRÊT : début de transfert refusé tant que la liste de contrôle, la réunion et l'essai ESD manquent", "TER", "refus motivé, tâches manquantes nommées", "Refus" in out or "refus" in out.lower(), out[:400], page, "point-arret-refus")

    # ----- interface navire/terre : tâches conjointes, ESD, jaugeage, raccordement
    page = tab(ter, call_id, "taches")
    out = submit(page, "task_sign", match={"task_id": task_id(page, "27")})
    record(S, "Tâche M0:27 signée par le terminal (signature conjointe)", "TER", "signature enregistrée", "success" in out, out, page, "tache-27-ter")
    page = tab(master, call_id, "taches")
    out = submit(page, "task_sign", match={"task_id": task_id(page, "27")})
    record(S, "Tâche M0:27 signée par le capitaine (signature conjointe)", "NAV (capitaine)", "signature enregistrée", "success" in out, out, page, "tache-27-nav")

    # ----- 1.4 : la liste de contrôle navire/terre renseignée en ligne par le terminal et le capitaine, puis signée
    ter.goto(f"/escales/{call_id}/liste-de-controle/")
    page = ter.page
    out = submit(page, "checklist_open", {"repeat_interval_h": "4"})
    record(S, "Liste de contrôle navire/terre ouverte en ligne par le terminal", "TER", "liste ouverte, parties 1A à 6 affichées", "Partie 1A" in page.content() and "Partie 6" in page.content(), out[:200], page, "ssscl-ouverture")

    def tick_all(session, who):
        page = session.page
        session.goto(f"/escales/{call_id}/liste-de-controle/")
        recorded = 0
        for part in page.locator("section.cl-part").all():
            form = part.locator('form[action$="/action/checklist_answer/"]').first
            if not form.locator('input[name="item_code"]').count():
                continue
            for code in form.locator('input[name="item_code"]').all():
                item = code.get_attribute("value")
                radio = form.locator(f'input[name="state_{item}"][value="YES"]')
                if radio.count():
                    radio.check()
                value = form.locator(f'input[name="value_{item}"]')
                if value.count():
                    value.fill({"5A.1": "600 / 1 200 / 300 m³/h", "5A.2": "7 bar", "5A.3": "40 °C", "5A.4": "30 s / 45 s", "5A.7": "VHF 12 / 16", "5A.8": "4"}.get(item, "convenu en réunion"))
            form.locator("button:not([type=button])").last.click()
            page.wait_for_load_state("load")
            recorded += 1
            session.goto(f"/escales/{call_id}/liste-de-controle/")
            page = session.page
        return recorded

    def progress(page, side):
        """(done, total) of one side of the checklist. The totals are those of the standard list (27 for the ship, 23 for
        the shore) plus the terminal's own checks, which the demonstration adds since 1.9: counted, not assumed."""
        text = page.locator(".sides").inner_text() if page.locator(".sides").count() else ""
        found = re.search(side + r"[^\n]*\n\s*(\d+) / (\d+)", text)
        return (int(found.group(1)), int(found.group(2))) if found else (0, 0)

    n = tick_all(ter, "TER")
    page = ter.page
    done, total = progress(page, "Terre")
    record(S, "Le terminal coche ses points (parties 1B, 3, 4, 6, et ses contrôles propres) et écrit les accords (5A)", "TER", "réponses enregistrées, progression terre complète (au moins les 23 points de la liste)",
           n >= 4 and done == total >= 23, page.locator(".sides").inner_text()[:300] if page.locator(".sides").count() else "", page, "ssscl-terre")
    n = tick_all(master, "NAV")
    mp = master.page
    done, total = progress(mp, "Bord")
    record(S, "Le capitaine coche ses points sur téléphone (parties 1A, 2, 4, 6)", "NAV (capitaine)", "progression navire complète (au moins les 27 points de la liste)",
           n >= 4 and done == total >= 27, mp.locator(".sides").inner_text()[:300] if mp.locator(".sides").count() else "", mp, "ssscl-navire")
    master.goto(f"/escales/{call_id}/liste-de-controle/")
    out = submit(mp, "checklist_sign", {"comment": "vérifié ensemble au collecteur"})
    record(S, "Signature de la liste pour le navire (nominative, scellée)", "NAV (capitaine)", "signée pour le navire, attente du terminal", "success" in out, out[:200], mp, "ssscl-signature-navire")
    ter.goto(f"/escales/{call_id}/liste-de-controle/")
    page = ter.page
    out = submit(page, "checklist_sign", {"comment": ""})
    record(S, "Signature pour le terminal : liste close, tâche M0:28 faite, jalon « liste signée », formulaire pré-rempli déposé", "TER",
           "signée par les deux parties ; document déposé", "success" in out and ("deux parties" in page.content() or "both sides" in page.content()), out[:200], page, "ssscl-signature-terminal")
    page = tab(ter, call_id, "taches")
    row = page.locator("tr:has(td.code:text-is('28'))").first
    record(S, "Tâche M0:28 faite par les deux signatures de la liste en ligne", "TER", "statut Faite", "Faite" in row.inner_text() or "Done" in row.inner_text(), row.inner_text()[:200], page, "tache-28-faite")
    docs = documents_titles(ter, call_id)
    record(S, "Formulaire SSSCL déposé de lui-même, pré-rempli des coches, dans les documents", "TER", "document présent", any("navire / terre" in d.lower() or "ship/shore" in d.lower() for d in docs), " ; ".join(docs)[:300], ter.page, "ssscl-document")
    page = tab(ter, call_id, "jalons")
    record(S, "Jalon SSSCL_SIGNED enregistré par la plateforme", "TER", "jalon présent", "signée" in page.content().lower() or "SSSCL" in page.content(), "", page, "jalon-ssscl")
    page = tab(ter, call_id, "jalons")
    out = submit(page, "milestone", {"type": "ESD_TEST", "declared_at": soon(1)})
    record(S, "Jalon ESD_TEST (essai d'arrêt d'urgence)", "TER", "enregistré", "success" in out, out, page, "jalon-esd")
    page = tab(ter, call_id, "taches")
    for number, note in (("31", "dalots obturés, kit en place"), ("1.03", "bac 12, ligne 3"), ("1.06", "index 1 204 500")):
        out = submit(page, "task_complete", {"note": note}, match={"task_id": task_id(page, number)})
        record(S, f"Tâche {number} faite par le terminal", "TER", "faite", "success" in out, out, page, f"tache-{number}-ter")
    page = tab(master, call_id, "taches")
    out = submit(page, "task_complete", {"note": "O2 6 %, pression +400 mm"}, match={"task_id": task_id(page, "1.04")})
    record(S, "Tâche M1:1.04 (gaz inerte) faite par le capitaine", "NAV (capitaine)", "faite", "success" in out, out, page, "tache-1.04")
    ins = login(browser, "ins.tglfw@demo.fluxaa.test")
    page = tab(ins, call_id, "jalons")
    out = submit(page, "milestone", {"type": "INITIAL_GAUGING", "declared_at": soon(1)})
    record(S, "Jalon INITIAL_GAUGING par l'inspecteur", "INS", "enregistré", "success" in out, out, page, "jalon-jaugeage-initial")
    page = tab(ins, call_id, "taches")
    out = submit(page, "task_complete", {"note": "6 échantillons scellés"}, match={"task_id": task_id(page, "1.07")})
    record(S, "Tâche M1:1.07 (échantillons) faite par l'inspecteur", "INS", "faite", "success" in out, out, page, "tache-1.07")
    page = tab(age, call_id, "taches")
    out = submit(page, "document_upload", {"file": pdf_file("import.pdf", "AUTORISATION D IMPORTATION"), "title": "Autorisation d'importation E2E"}, match={"task_id": task_id(page, "1.01")})
    record(S, "1.5 — Tâche M1:1.01 exécutée depuis l'onglet Tâches : l'autorisation d'importation est déposée en ligne sur la ligne de la tâche", "AGE", "document déposé, tâche faite", "success" in out and any("importation" in d.lower() for d in documents_titles(age, call_id)), out, age.page, "depot-import")
    page = tab(master, call_id, "documents")
    form = mp.locator('form[action$="/action/document_upload/"]').last
    select_like(form.locator('select[name="task_id"]'), "1\\.02")
    form.locator('select[name="type"]').select_option("DISCHARGE_PLAN")
    form.locator('input[name="file"]').set_input_files(pdf_file("plan.pdf", "PLAN DE DECHARGEMENT"))
    form.locator("button.btn").last.click()
    mp.wait_for_load_state("load")
    record(S, "Tâche M1:1.02 — plan de déchargement déposé par le capitaine", "NAV (capitaine)", "document déposé", has_success(mp), flash_text(mp), mp, "depot-plan")
    page = tab(ter, call_id, "jalons")
    out = submit(page, "milestone", {"type": "HOSES_CONNECTED", "declared_at": soon(1)})
    record(S, "Jalon HOSES_CONNECTED", "TER", "enregistré", "success" in out, out, page, "jalon-flexibles")

    # ----- 1.5 : feux verts du terminal et du mandant avant le transfert ; retrait motivé, point d'arrêt refermé
    out = submit(page, "milestone", {"type": "TRANSFER_START", "declared_at": soon(2)})
    record(S, "1.5 — POINT D'ARRÊT : le début de transfert est refusé tant que le terminal et le mandant n'ont pas donné leur feu vert (M0:09c, M0:09d)", "TER",
           "refus nommant 09c et 09d", "09c" in out and "09d" in out and "success" not in out, out[:300], page, "transfert-refuse-feux-verts")
    out = give_light(ter, call_id, "poste prêt, bras connectés")
    record(S, "1.5 — Le terminal donne son feu vert", "TER", "feu vert donné", "success" in out, out[:200], ter.page, "feu-vert-terminal")
    com = login(browser, "com.tglfw@demo.fluxaa.test")
    out = give_light(com, call_id, "LOI reçue")
    record(S, "1.5 — Le mandant (armateur / affréteur) donne son feu vert", "COM", "feu vert donné, 4 feux donnés", "success" in out and all(v == "donné" for v in lights(com.page).values()), out[:200] + " " + json.dumps(lights(com.page), ensure_ascii=False), com.page, "feu-vert-mandant")
    out = withdraw_light(com, call_id, "garantie bancaire non reçue")
    st = lights(com.page)
    record(S, "1.5 — Le mandant RETIRE son feu vert avec un motif : toutes les parties en sont informées, le feu repasse « attendu »", "COM",
           "retrait enregistré, feu du mandant « attendu »", "success" in out and sum(1 for v in st.values() if v == "attendu") == 1, out[:200] + " " + json.dumps(st, ensure_ascii=False), com.page, "feu-vert-retrait")
    page = tab(ter, call_id, "jalons")
    out = submit(page, "milestone", {"type": "TRANSFER_START", "declared_at": soon(2)})
    record(S, "1.5 — Après le retrait, le point d'arrêt se referme : le début de transfert est de nouveau refusé (M0:09d)", "TER", "refus nommant 09d", "09d" in out and "success" not in out, out[:300], page, "transfert-refuse-apres-retrait")
    out = give_light(com, call_id, "garantie reçue")
    record(S, "1.5 — Le mandant redonne son feu vert", "COM", "feu vert donné", "success" in out, out[:200], com.page, "feu-vert-mandant-redonne")
    age.goto("/notifications/")
    txt = age.page.locator("main").inner_text()
    record(S, "1.5 — L'agence a été notifiée du retrait du feu vert et de son motif", "AGE", "notification « feu vert retiré » avec le motif", "retir" in txt.lower() and "garantie bancaire" in txt.lower(), txt[:300], age.page, "notification-retrait-feu-vert")

    # ----- transfert
    page = tab(ter, call_id, "jalons")
    out = submit(page, "milestone", {"type": "TRANSFER_START", "declared_at": soon(2)})
    record(S, "Début de transfert accepté une fois les tâches bloquantes faites et les quatre feux verts donnés", "TER", "enregistré, statut En opération", "success" in out and "opération" in status_chip(page).lower(), f"{status_chip(page)} {out}", page, "transfert-debut")
    out = submit(page, "milestone", {"type": "FULL_RATE", "declared_at": soon(3)})
    record(S, "Jalon FULL_RATE", "TER", "enregistré", "success" in out, out, page, "jalon-full-rate")
    page = tab(ter, call_id, "mesures")
    out = submit(page, "sheet_open", {"tank": "TK-12", "start_level_mm": "1325", "m3_per_metre": "1684", "density": "0.8412", "vcf": "0.9824",
                                      "planned_quantity_m3": "30000", "expected_rate_m3h": "1200", "expected_pressure_bar": "6.5"})
    record(S, "Journal de pompage 1.4 : feuille terre ouverte (bac, barème m³/m, densité, VCF, quantité prévue)", "TER", "feuille ouverte", "success" in out and "TK-12" in page.content(), out[:200], page, "pompage-feuille-terre")
    out = submit(page, "pumping", {"declared_at": soon(3), "pressure_bar": "6.5", "level_mm": "2310", "temperature_c": "27.4", "note": "début du déchargement"})
    record(S, "Relevé terre : niveau → quantité transférée et cumul calculés avec le barème (1 658,74 m³)", "TER", "relevé ajouté avec les quantités calculées",
           "success" in out and re.search(r"1[\s\u202f\u00a0]?658", page.locator("body").inner_text()) is not None, out[:200], page, "pompage-terre")
    page = tab(master, call_id, "mesures")
    out = submit(page, "sheet_open", {"tank": "1P-6S", "density": "0.8412", "vcf": "0.9824", "planned_quantity_m3": "30000"})
    record(S, "Feuille bord ouverte par le capitaine", "NAV (capitaine)", "feuille ouverte", "success" in out, out[:200], mp, "pompage-feuille-bord")
    out = submit(mp, "pumping", {"declared_at": soon(4), "pressure_bar": "6.9", "hourly_m3": "1650"})
    body = mp.locator("#pompage").inner_text() if mp.locator("#pompage").count() else ""
    record(S, "Relevé bord apparié au relevé terre de la même heure : écart terre − bord calculé en m³ et en %", "NAV (capitaine)",
           "ligne avec les deux relevés et l'écart (+0,5 %, hors tolérance → arrêt pour investigation)", "success" in out and "1 650" in body.replace("\u202f", " ").replace("\xa0", " ") and ("investigation" in body),
           body[:400], mp, "pompage-ecart")
    page = tab(com, call_id, "mesures")  # the owner's session opened for its green light
    body = page.locator("#pompage").inner_text() if page.locator("#pompage").count() else ""
    record(S, "Le journal de pompage des deux côtés est lu par l'armateur / affréteur (loss control), sans saisie possible", "COM",
           "tableau visible, pas de formulaire de relevé", "TK-12" in page.content() and page.locator('form[action$="/action/pumping/"]').count() == 0, body[:200], page, "pompage-lecture-com")
    page = tab(svc, call_id, "mesures")  # the marine services session opened for the berthing
    record(S, "Le journal de pompage n'est pas visible des services nautiques (lecteurs décidés au paramétrage)", "SVC",
           "onglet sans journal de pompage", page.locator("#pompage").count() == 0, page.locator("main").inner_text()[:200], page, "pompage-svc")
    page = tab(ter, call_id, "jalons")
    out = submit(page, "milestone", {"type": "INTERRUPTION_START", "declared_at": soon(3), "cause": "SHORE_PUMP", "note": "pompe P2"})
    record(S, "Interruption déclarée avec cause de la liste fermée (panne pompe terre, imputée à la terre)", "TER", "enregistrée", "success" in out, out, page, "interruption-debut")
    page = tab(ter, call_id, "jalons")
    rel = page.locator('select[name="related_id"]')
    out = submit(page, "milestone", {"type": "INTERRUPTION_END", "declared_at": soon(4), **({"related_id": rel.locator("option").nth(1).get_attribute("value")} if rel.count() and rel.locator("option").count() > 1 else {})})
    record(S, "Fin d'interruption rattachée à son début", "TER", "enregistrée", "success" in out, out, page, "interruption-fin")
    page = tab(master, call_id, "jalons")
    row = page.locator("tr:has-text('Panne de pompe')").first
    if row.count() and row.locator('input[name="milestone_id"]').count():
        mid = row.locator('input[name="milestone_id"]').first.input_value()
        out = submit(page, "countersign", {"comment": "la pompe terre a redémarré à 05:40, pas 05:45"}, match={"milestone_id": mid, "contest": "1"})
        record(S, "Le capitaine CONTESTE un jalon (heure de fin d'interruption) → contestation ouverte", "NAV (capitaine)", "contestation ouverte, liée au jalon", "success" in out, out, page, "contestation-jalon")
    else:
        record(S, "Le capitaine conteste un jalon", "NAV (capitaine)", "bouton Contester disponible", False, "aucun bouton de contestation sur la ligne de l'interruption", page, "contestation-jalon")
    page = tab(master, call_id, "jalons")
    out = submit(page, "milestone", {"type": "TOPPING_OFF", "declared_at": soon(1)})
    record(S, "Jalon TOPPING_OFF (préavis de fin de remplissage) par le capitaine", "NAV (capitaine)", "enregistré", "success" in out, out, page, "jalon-topping_off")
    for mcode, h in (("TRANSFER_END", 2), ("LINES_DRAINED", 3), ("HOSES_DISCONNECTED", 4)):
        page = tab(ter, call_id, "jalons")
        out = submit(page, "milestone", {"type": mcode, "declared_at": soon(h)})
        record(S, f"Jalon {mcode}", "TER", "enregistré", "success" in out, out, page, f"jalon-{mcode.lower()}")

    # ----- mesures contradictoires
    page = tab(ins, call_id, "mesures")
    out = submit(page, "measurement_open", {"kind": "FINAL", "unit": "MT"})
    record(S, "Ouverture d'une mesure (jaugeage final, MT) par l'inspecteur", "INS", "mesure ouverte", "success" in out, out, page, "mesure-ouverte")
    out = submit(page, "measurement_value", {"party": "SURVEYOR", "value": "29950", "temperature_c": "28", "density": "0.8400"})
    record(S, "Valeur de l'inspecteur saisie", "INS", "valeur enregistrée", "success" in out, out, page, "mesure-inspecteur")
    page = tab(ter, call_id, "mesures")
    out = submit(page, "measurement_value", {"party": "SHORE", "value": "29900"})
    record(S, "Valeur terre saisie par le terminal", "TER", "valeur enregistrée", "success" in out, out, page, "mesure-terre")
    page = tab(master, call_id, "mesures")
    out = submit(page, "measurement_value", {"party": "SHIP", "value": "30010"})
    record(S, "Valeur bord saisie par le capitaine", "NAV (capitaine)", "valeur enregistrée, écart calculé", "success" in out and ("tolérance" in mp.content().lower()), out, mp, "mesure-bord")
    # ----- 1.4 : relevés par citerne, validés par l'inspecteur avant d'être visibles des autres parties
    out = submit(mp, "tank_reading", {"tank": "3P", "level_mm": "455", "temperature_c": "29.5", "gov_m3": "5280.3", "vcf": "0.98235", "density": "0.8412"}, index=0)
    record(S, "Relevé de la citerne bord 3P par le capitaine (GSV et masse calculés)", "NAV (capitaine)", "relevé en attente de l'inspecteur", "success" in out and ("attente" in mp.content().lower() or "awaiting" in mp.content().lower()), out[:200], mp, "citerne-bord")
    page = tab(ter, call_id, "mesures")
    hidden = "3P" not in page.locator("main").inner_text()
    out = submit(page, "tank_reading", {"tank": "TK-12", "level_mm": "19800", "gov_m3": "29870.0", "vcf": "0.98230", "density": "0.8412"}, index=0)
    record(S, "Relevé du bac terre TK-12 par le terminal ; la citerne bord en attente ne lui est pas visible", "TER", "relevé terre enregistré ; 3P absente de la page", "success" in out and hidden, f"3P masquée : {hidden} — {out[:150]}", page, "citerne-terre")
    page = tab(ins, call_id, "mesures")
    forms = page.locator('form[action$="/action/tank_review/"]')
    out = submit(page, "tank_review", index=0) if forms.count() else ""
    out2 = submit(page, "tank_review", index=0) if page.locator('form[action$="/action/tank_review/"]').count() else ""
    record(S, "L'inspecteur valide les relevés de citernes (bord et terre)", "INS", "relevés validés", "success" in out and ("success" in out2 or not out2), (out + " / " + out2)[:200], page, "citernes-validees")
    page = tab(com, call_id, "mesures")
    text = page.locator("main").inner_text()
    record(S, "Une fois validés, les relevés de citernes sont visibles de l'armateur / affréteur avec le total des citernes validées", "COM",
           "3P et TK-12 visibles, total validé", "3P" in text and "TK-12" in text and ("validé" in text.lower() or "validated" in text.lower()), text[:200], page, "citernes-com")
    # ----- 1.4 : certificat de qualité du laboratoire — terminal, trader, navire, inspecteur et port seulement
    page = tab(ins, call_id, "documents")
    form = page.locator('form[action$="/action/document_upload/"]').last
    form.locator('select[name="type"]').select_option("QUALITY_CERT")
    form.locator('input[name="title"]').fill("Certificat de qualité — Gasoil 10 ppm")
    form.locator('input[name="file"]').set_input_files(pdf_file("quality.pdf", "CERTIFICAT DE QUALITE"))
    form.locator("button.btn").last.click()
    page.wait_for_load_state("load")
    record(S, "Certificat de qualité déposé par le laboratoire (INS)", "INS", "document déposé", has_success(page), flash_text(page), page, "certificat-qualite")
    seen_com = any("qualité" in d.lower() for d in documents_titles(com, call_id))
    seen_age = any("qualité" in d.lower() for d in documents_titles(age, call_id))
    seen_ter = any("qualité" in d.lower() for d in documents_titles(ter, call_id))
    record(S, "Le certificat de qualité est lu par le trader (COM) et le terminal, pas par l'agence", "COM / TER / AGE",
           "visible COM et TER, invisible AGE", seen_com and seen_ter and not seen_age, f"COM {seen_com}, TER {seen_ter}, AGE {seen_age}", com.page, "certificat-qualite-lecteurs")
    page = tab(ins, call_id, "jalons")
    out = submit(page, "milestone", {"type": "FINAL_GAUGING", "declared_at": soon(4)})
    record(S, "Jalon FINAL_GAUGING", "INS", "enregistré", "success" in out, out, page, "jalon-jaugeage-final")

    # ----- contestation : réponse et clôture
    page = tab(ter, call_id, "contestations")
    if page.locator('form[action$="/action/dispute_respond/"]').count():
        out = submit(page, "dispute_respond", {"text": "Heure du registre terre : 05:45 ; relevé pompe joint."})
        record(S, "Le terminal répond à la contestation", "TER", "réponse enregistrée", "success" in out, out, page, "contestation-reponse")
    page = tab(master, call_id, "contestations")
    if page.locator('form[action$="/action/dispute_close/"]').count():
        out = submit(page, "dispute_close", {"agreed": "1", "text": "Heure 05:45 acceptée après vérification du relevé."})
        record(S, "Le capitaine clôt la contestation avec accord", "NAV (capitaine)", "close", "success" in out, out, page, "contestation-close")
    page = tab(age, call_id, "contestations")
    out = submit(page, "dispute_open", {"target_kind": "OTHER", "subject": "Heure de la passerelle", "counterpart_role": "SVC", "statement": "La passerelle n'a été posée qu'à +2 h 30."})
    record(S, "Ouverture d'une contestation libre par l'agence envers les services nautiques", "AGE", "ouverte", "success" in out, out, page, "contestation-ouverte")

    # ----- échanges
    page = tab(age, call_id, "echanges")
    form = _form(page, "thread_create")
    form.locator('input[name="subject"]').fill("Créneau de déballastage")
    form.locator('input[name="participants"][value="TER"]').check()
    form.locator('select[name="confidentiality"]').select_option("N2")
    form.locator('textarea[name="body"]').fill("Le bord souhaite déballaster pendant le déchargement.")
    form.locator("button:not([type=button])").last.click()
    page.wait_for_load_state("load")
    record(S, "Nouveau fil d'échange agence → terminal (N2)", "AGE", "fil créé", has_success(page), flash_text(page), page, "echange-nouveau")
    page = tab(ter, call_id, "echanges")
    out = submit(page, "thread_post", {"body": "D'accord pour le déballastage, débit réduit."})
    record(S, "Réponse du terminal dans le fil", "TER", "message envoyé", "success" in out, out, page, "echange-reponse")

    # ----- documents : bon de réception, signature, nouvelle version
    page = tab(ter, call_id, "documents")
    form = page.locator('form[action$="/action/document_upload/"]').last
    if form.locator('select[name="task_id"]').count():
        try:
            select_like(form.locator('select[name="task_id"]'), "1\\.17")
        except Exception:  # noqa: BLE001
            pass
    form.locator('select[name="type"]').select_option("TERMINAL_RECEIPT")
    form.locator('input[name="file"]').set_input_files(pdf_file("receipt.pdf", "BON DE RECEPTION"))
    form.locator("button.btn").last.click()
    page.wait_for_load_state("load")
    record(S, "Bon de réception du terminal déposé", "TER", "document déposé", has_success(page), flash_text(page), page, "depot-bon-reception")
    sign_forms = page.locator('form[action$="/action/document_sign/"]')
    if sign_forms.count():
        out = submit(page, "document_sign", index=sign_forms.count() - 1)
        record(S, "Signature électronique d'un document par son émetteur", "TER", "signature enregistrée", "success" in out, out, page, "document-signe")

    # ----- formulaires standards émis par chaque partie
    age.goto(f"/escales/{call_id}/formulaires/")
    page = age.page
    n_forms = len(page.locator('form[action$="/action/form_issue/"]').all())
    record(S, "Page Formulaires de l'agence : ses formulaires, par famille, avec « répond à » et « déposé »", "AGE", "liste non vide", n_forms > 0 and "répond" in page.content().lower() or n_forms > 0, f"{n_forms} formulaires proposés", page, "formulaires-agence")
    out = submit(page, "form_issue", match={"code": "ARRIVAL_NOTICE"})
    record(S, "Émission et dépôt de l'avis d'arrivée (formulaire généré du registre)", "AGE", "déposé comme document", "success" in out and any("arrivée" in d.lower() for d in documents_titles(age, call_id)), out, age.page, "formulaire-avis-arrivee")
    age.goto(f"/escales/{call_id}/formulaires/TIME_SHEET/")
    record(S, "Aperçu imprimable d'un formulaire (time sheet) prérempli du registre", "AGE", "page A4 avec les heures de l'escale", age.page.locator("body").inner_text().count("ALL_FAST") + age.page.locator("body").inner_text().lower().count("all fast") > 0, age.page.title(), age.page, "formulaire-time-sheet")
    ter.goto(f"/escales/{call_id}/formulaires/")
    out = submit(ter.page, "form_issue", match={"code": "SSSCL"})
    record(S, "Le terminal émet la liste de contrôle navire/terre", "TER", "déposée", "success" in out, out, ter.page, "formulaire-ssscl")
    ins.goto(f"/escales/{call_id}/formulaires/")
    out = submit(ins.page, "form_issue", match={"code": "QUANTITY_CERT"})
    record(S, "L'inspecteur émet le certificat de quantité", "INS", "déposé", "success" in out, out, ins.page, "formulaire-certificat-quantite")
    cap.goto(f"/escales/{call_id}/formulaires/")
    txt = cap.page.locator("body").inner_text()
    record(S, "Page Formulaires de la capitainerie : les actes des décisions apparaissent comme déposés", "CAP", "colonne Déposé renseignée pour les actes", "Feu vert" in txt and ("v1" in txt), txt[:300], cap.page, "formulaires-capitainerie")
    svc.goto(f"/escales/{call_id}/formulaires/")
    out = submit(svc.page, "form_issue", match={"code": "MOVEMENT_ORDER"})
    record(S, "Les services nautiques émettent l'ordre de mouvement", "SVC", "déposé", "success" in out, out, svc.page, "formulaire-ordre-mouvement")
    com.goto(f"/escales/{call_id}/formulaires/")
    forms_com = [i.input_value() for i in com.page.locator('form[action$="/action/form_issue/"] input[name="code"]').all()]
    record(S, "L'armateur voit ses formulaires (recap, instruction documentaire, assurances, LOI)", "COM", "famille COM proposée", "CP_RECAP" in forms_com, ", ".join(forms_com), com.page, "formulaires-armateur")

    # ----- partie sans compte par son lien : nom, consultation, dépôt, formulaire
    # le lien a été affiché une fois à l'émission ; on le relit depuis le journal de la plateforme (courriel console)
    link_url = read_last_link_from_log("Laboratoire E2E")
    if link_url:
        lab = link_session(browser, link_url, "A. Mensah (Laboratoire E2E)")
        lp = lab.page
        record(S, "Partie sans compte : nom donné à la première ouverture, puis fiche de l'escale", "PRE (lien)", "fiche de l'escale", f"/escales/{call_id}/" in lp.url, lp.url, lp, "lien-partie-ouverture")
        tab(lab, call_id, "documents")
        form = lp.locator('form[action$="/action/document_upload/"]').last
        form.locator('select[name="type"]').select_option("OTHER")
        form.locator('input[name="title"]').fill("Rapport d'analyse E2E")
        form.locator('input[name="file"]').set_input_files(pdf_file("labo.pdf", "RAPPORT D ANALYSE"))
        form.locator("button.btn").last.click()
        lp.wait_for_load_state("load")
        record(S, "Dépôt d'un document par la partie sans compte (sous son organisation)", "PRE (lien)", "document déposé", has_success(lp), flash_text(lp), lp, "lien-partie-depot")
        lab.goto("/")
        record(S, "Un lien n'ouvre pas le tableau de bord", "PRE (lien)", "refus ou renvoi", "tableau de bord" not in lp.locator("body").inner_text().lower() or "/compte/connexion" in lp.url, lp.url, lp, "lien-partie-tableau-de-bord")
        lab.close()
    else:
        record(S, "Partie sans compte par son lien", "PRE (lien)", "lien lisible dans le courriel de convocation", None, "non vérifié : journal des courriels non fourni (--mail-log)", None)

    # ----- étapes : planifier puis annuler
    page = tab(age, call_id, "apercu")
    form = _form(page, "stage_add")
    form.locator("xpath=ancestor::details[1]").first.evaluate("d => { d.open = true }")
    form.locator('select[name="berth_kind"]').select_option("ANCHORAGE")
    form.locator('input[name="operations"][value="M5"]').check()
    form.locator('input[name="planned_from"]').fill(local(30))
    form.locator('input[name="planned_to"]').fill(local(40))
    form.locator('input[name="reason"]').fill("attente en rade avant le second poste")
    form.locator("button:not([type=button])").last.click()
    page.wait_for_load_state("load")
    record(S, "Planification d'une étape suivante (rade)", "AGE", "étape planifiée listée", has_success(page) and "planifiée" in page.content().lower(), flash_text(page), page, "etape-planifiee")
    if page.locator('form[action$="/action/stage_cancel/"]').count():
        out = submit(page, "stage_cancel", {"reason": "finalement inutile"})
        record(S, "Annulation d'une étape planifiée, avec motif (jamais effacée)", "AGE", "étape annulée visible", "success" in out and "annulée" in page.content().lower(), out, page, "etape-annulee")

    # ----- déchets, formalités de sortie, congé de départ → acte « Congé de départ »
    pre = login(browser, "pre.tglfw@demo.fluxaa.test")
    age.goto(f"/escales/{call_id}/?tab=demandes&type=WASTE_COLLECTION")
    page = age.page
    form = _form(page, "request_create")
    form.locator('input[name="categories"]').fill("I, V")
    form.locator('input[name="volume_m3"]').fill("12")
    form.locator('input[name="requested_time"]').fill(local(23))
    if form.locator('select[name="provider"]').count():
        form.locator('select[name="provider"]').select_option(index=1)
    form.locator("button:not([type=button])").last.click()
    page.wait_for_load_state("load")
    record(S, "Notification préalable de remise des déchets (commande de service)", "AGE", "soumise", has_success(page), flash_text(page), page, "demande-dechets")
    pre.goto(f"/escales/{call_id}/formulaires/")
    out = submit(pre.page, "form_issue", match={"code": "WASTE_RECEIPT"})
    record(S, "Le prestataire émet le bordereau de réception des déchets (répond à M0:32)", "PRE", "déposé", "success" in out, out, pre.page, "formulaire-bordereau-dechets")
    page = tab(pre, call_id, "jalons")
    out = submit(page, "milestone", {"type": "WASTE_DELIVERED", "declared_at": soon(1)})
    record(S, "Jalon WASTE_DELIVERED par le prestataire", "PRE", "enregistré", "success" in out, out, page, "jalon-dechets")
    page = tab(pre, call_id, "taches")
    if page.locator("tr:has(td.code:text-is('32')) form[action$='/action/task_complete/']").count():
        out = submit(page, "task_complete", {"note": "bordereau déposé"}, match={"task_id": task_id(page, "32")})
        record(S, "Tâche M0:32 (déchets remis) faite", "PRE", "faite", "success" in out, out, page, "tache-32")
    age.goto(f"/escales/{call_id}/?tab=demandes&type=OUTWARD_FORMALITIES")
    out = submit(age.page, "request_create")
    record(S, "Demande de formalités de sortie", "AGE", "soumise", "success" in out, out, age.page, "demande-sortie")
    page = tab(adm, call_id, "demandes")
    art = page.locator("article:has-text('sortie')").first
    rid = art.locator('input[name="request_id"]').first.input_value()
    out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid})
    record(S, "Formalités de sortie approuvées (acte déposé)", "ADM", "approuvées", "success" in out, out, page, "decision-sortie")
    age.goto(f"/escales/{call_id}/?tab=demandes&type=DEPARTURE_CLEARANCE")
    out = submit(age.page, "request_create", {"requested_time": local(2)})
    record(S, "Demande de congé de départ", "AGE", "soumise", "success" in out, out, age.page, "demande-conge")
    page = tab(cap, call_id, "demandes")
    art = page.locator("article:has-text('Congé de départ')").first
    rid = art.locator('input[name="request_id"]').first.input_value()
    out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid})
    record(S, "CONGÉ DE DÉPART délivré par la capitainerie", "CAP", "approuvé", "success" in out, out, page, "conge-depart")
    docs = documents_titles(cap, call_id)
    record(S, "ACTE « Autorisation — Congé de départ » DÉPOSÉ dans les documents (le cas signalé)", "CAP", "document présent", any("Congé de départ" in d for d in docs), " ; ".join(docs), cap.page, "acte-conge-depart")
    docs_age = documents_titles(age, call_id)
    record(S, "L'agence (demandeur) lit l'acte du congé de départ", "AGE", "document visible", any("Congé de départ" in d for d in docs_age), " ; ".join(docs_age), age.page, "acte-conge-agence")

    # ----- appareillage, rapport des faits, clôture, archivage
    page = tab(svc, call_id, "jalons")
    for mcode, h in (("PILOT_ON_BOARD_DEP", 1), ("LAST_LINE", 2)):
        out = submit(page, "milestone", {"type": mcode, "declared_at": soon(h)})
        record(S, f"Jalon {mcode}", "SVC", "enregistré", "success" in out, out, page, f"jalon-{mcode.lower()}")
    page = tab(master, call_id, "jalons")
    out = submit(page, "milestone", {"type": "DEPARTED", "declared_at": soon(3)})
    record(S, "Jalon DEPARTED (appareillage) enregistré par le capitaine", "NAV (capitaine)", "enregistré", "success" in out, out, page, "jalon-departed")
    page = tab(age, call_id, "apercu")
    record(S, "Statut Appareillée après la dernière amarre", "AGE", "Appareillée", ("parti" in status_chip(page).lower() or "appareill" in status_chip(page).lower()), status_chip(page), page, "appareillee")
    out = submit(page, "statement", {"remarks": "Escale sans incident ; interruption terre de 45 min."})
    record(S, "Génération du rapport des faits par l'agence", "AGE", "SOF généré", "success" in out, out, page, "rapport-des-faits")
    docs = documents_titles(age, call_id)
    record(S, "Rapport des faits ET time sheet déposés comme documents", "AGE", "SOF et time sheet présents", any("Rapport des faits" in d or "faits" in d.lower() for d in docs) and any("Time sheet" in d or "time sheet" in d.lower() for d in docs), " ; ".join(docs), age.page, "sof-time-sheet-documents")
    age.goto(f"/escales/{call_id}/rapport-des-faits/")
    record(S, "Aperçu du rapport des faits (chronologie, interruptions, signatures)", "AGE", "page rendue", "ALL_FAST" in age.page.content() or "all fast" in age.page.content().lower() or "Rapport des faits" in age.page.content(), age.page.title(), age.page, "rapport-des-faits-apercu")
    # signatures du SOF par le capitaine et le terminal
    for sess, who in ((master, "NAV (capitaine)"), (ter, "TER")):
        page = tab(sess, call_id, "documents")
        row = page.locator("tr:has-text('Rapport des faits')").first
        if row.count() and row.locator('form[action$="/action/document_sign/"]').count():
            mid = row.locator('input[name="document_id"]').first.input_value()
            out = submit(page, "document_sign", match={"document_id": mid})
            record(S, f"Signature du rapport des faits par {who}", who, "signée", "success" in out, out, page, f"sof-signe-{who[:3].lower()}")
        else:
            record(S, f"Signature du rapport des faits par {who}", who, "bouton Signer disponible", False, "pas de bouton Signer sur le rapport des faits", page, f"sof-signe-{who[:3].lower()}")
    page = tab(age, call_id, "apercu")
    out = submit(page, "close_request")
    record(S, "Demande de clôture par l'agence", "AGE", "demandée", "success" in out, out, page, "cloture-demandee")
    page = tab(cap, call_id, "contestations")
    if page.locator('form[action$="/action/dispute_close/"]').count():
        out = submit(page, "dispute_close", {"text": "Sans accord : les heures du registre font foi."})
        record(S, "La capitainerie clôt la contestation restante (sans accord, jamais arbitrée)", "CAP", "close", "success" in out, out, page, "contestation-close-cap")
    page = tab(cap, call_id, "apercu")
    out = submit(page, "close")
    record(S, "Clôture de l'escale par la capitainerie", "CAP", "statut Close", "success" in out and "clôtur" in status_chip(page).lower(), f"{status_chip(page)} {out}", page, "escale-close")
    if "clôtur" in status_chip(page).lower():
        out = submit(page, "archive")
        record(S, "Archivage", "CAP", "statut Archivée", "archiv" in status_chip(page).lower(), f"{status_chip(page)} {out}", page, "escale-archivee")

    # ----- export de réversibilité et vérification hors plateforme
    dirs = login(browser, "dir.tglfw@demo.fluxaa.test")
    resp = dirs.page.request.get(f"{BASE}/escales/{call_id}/export/")
    path = HERE / "export.zip"
    path.write_bytes(resp.body())
    dirs.goto(f"/escales/{call_id}/")
    import subprocess
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "verifier_export.py"), str(path)], capture_output=True, text=True)
    record(S, "Export de l'escale (zip) et vérification hors plateforme des empreintes", "DIR", "vérificateur : OK", r.returncode == 0, (r.stdout + r.stderr)[-300:], dirs.page, "export-verifie")

    # ----- sûreté N4
    page = tab(age, 1, "apercu")
    out = submit(page, "secure_deposit", {"kind": "ARMED_GUARDS", "guards": "4", "company": "Sécurité E2E", "embark": local(1), "disembark": local(30), "details": "transit vers Lagos"})
    record("Sûreté N4", "Dépôt confidentiel d'une demande de gardes armés par l'agence", "AGE", "déposé dans l'espace sûreté", "success" in out, out, page, "surete-depot")
    sur.goto("/surete/")  # the security session opened for the naval base's green light
    sp = sur.page
    record("Sûreté N4", "Espace sûreté : liste des dossiers", "SUR", "dossier visible", "N4-" in sp.content(), sp.locator("main").inner_text()[:200] if sp.locator("main").count() else "", sp, "surete-liste")
    link = sp.locator("a[href^='/surete/N4-']").first
    if link.count():
        link.click()
        sp.wait_for_load_state("load")
        if sp.locator('form:has(input[name="action"][value="decide"])').count():
            def decide():
                f = sp.locator('form:has(input[name="action"][value="decide"])').first
                f.locator('select[name="decision"]').select_option(index=0)
                f.locator('textarea[name="modalities"]').fill("4 gardes, embarquement en rade")
                f.locator("button:not([type=button])").last.click()
                sp.wait_for_load_state("load")

            decide()
            if step_up(sp):  # the second factor asked again (its validity lapsed during the scenario): decide again
                decide()
            record("Sûreté N4", "Décision de la sûreté sur le dossier", "SUR", "décision enregistrée", has_success(sp) or "✓" in sp.content(), flash_text(sp), sp, "surete-decision")
        if sp.locator('button[name="what"][value="embarked"]').count():
            sp.locator('button[name="what"][value="embarked"]').click()
            sp.wait_for_load_state("load")
            record("Sûreté N4", "Confirmation d'embarquement", "SUR", "confirmée", "✓" in sp.content() or has_success(sp), flash_text(sp), sp, "surete-embarquement")
    sur.goto("/surete/journal/")
    record("Sûreté N4", "Journal des accès de l'espace sûreté", "SUR", "page rendue", page_ok(sp, sur.goto("/surete/journal/")), sp.title(), sp, "surete-journal")
    r2 = age.goto("/surete/")
    record("Sûreté N4", "L'agence n'atteint pas l'espace sûreté (existence non divulguée)", "AGE", "introuvable (404)", r2 is not None and r2.status == 404, str(r2.status if r2 else None), age.page, "surete-agence-404")
    j = tab(cap, 1, "journal").locator("body").inner_text()
    record("Sûreté N4", "Rien du dépôt N4 n'apparaît dans le journal de l'escale", "CAP", "aucune mention de gardes armés", "gardes" not in j.lower() and "Sécurité E2E" not in j, j[:200], cap.page, "surete-journal-escale")

    # ----- sécurité : le demandeur ne décide jamais ; le lien ne décide pas
    page = tab(age, 2, "demandes")
    cnt = page.locator('form[action$="/action/request_decide/"]').count()
    record("Sécurité", "L'agence ne voit aucun bouton Décider sur les demandes", "AGE", "0 formulaire de décision", cnt == 0, f"{cnt} formulaire(s)", page, "agence-ne-decide-pas")
    r3 = age.page.request.post(f"{BASE}/escales/2/action/request_decide/", form={"request_id": "1", "decision": "APPROVED", "csrfmiddlewaretoken": age.page.evaluate("document.cookie.match(/csrftoken=([^;]+)/)?.[1] || ''")}, headers={"Referer": BASE + "/"})
    record("Sécurité", "Une décision forcée par l'agence (POST direct) est refusée", "AGE", "403 ou refus", r3.status in (403, 404) or "refus" in r3.text().lower() or "error" in r3.text().lower(), f"HTTP {r3.status}", None)

    # ----- API
    age.goto("/compte/")
    age.page.locator('button[name="action"][value="token"]').click()
    age.page.wait_for_load_state("load")
    token = age.page.locator("p.mono").first.inner_text().strip() if age.page.locator("p.mono").count() else ""
    record("API", "Création d'un jeton d'API depuis Mon compte", "AGE", "jeton affiché une fois", len(token) > 20, token[:6] + "…", age.page, "api-jeton")
    import urllib.request
    def api(method, path, data=None, tok=token):
        req = urllib.request.Request(BASE + "/api/v1/" + path, method=method, data=json.dumps(data).encode() if data is not None else None,
                                     headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, json.loads(resp.read().decode() or "null")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode() or "null")
    st, me = api("GET", "me/")
    record("API", "GET /api/v1/me/ avec le jeton", "AGE", "200, rôles de l'agence", st == 200 and "AGE" in json.dumps(me), f"{st} {json.dumps(me)[:160]}", None)
    st, calls = api("GET", "calls/")
    record("API", "GET /api/v1/calls/ : les escales de l'agence", "AGE", "200, liste contenant TGLFW-2026-0001", st == 200 and "TGLFW-2026-0001" in json.dumps(calls), f"{st} {len(calls) if isinstance(calls, list) else calls}", None)
    st, forms_ = api("GET", "calls/TGLFW-2026-0002/forms/")
    record("API", "GET …/forms/ : formulaires offerts à l'agence sur une escale", "AGE", "200, ARRIVAL_NOTICE présent", st == 200 and "ARRIVAL_NOTICE" in json.dumps(forms_), f"{st} {json.dumps(forms_)[:160]}", None)
    st, issued = api("POST", "calls/TGLFW-2026-0002/forms/SANCTIONS_CHECK/")
    record("API", "POST …/forms/SANCTIONS_CHECK/ : émission et dépôt par l'API", "AGE", "201/200, document créé", st in (200, 201), f"{st} {json.dumps(issued)[:200]}", None)
    st, sync = api("POST", "calls/TGLFW-2026-0002/sync/", {"entries": [{"kind": "milestone", "client_uuid": "11111111-2222-4333-8444-555555555555", "type": "NOR_TENDERED", "declared_at": local(-2) + ":00Z", "device_recorded_at": local(-2) + ":00Z", "device_id": "e2e", "note": "sync e2e"}]})
    record("API", "POST …/sync/ : saisie hors ligne synchronisée (jalon NOR)", "AGE", "200, entrée acceptée ou refus motivé", st in (200, 201, 207), f"{st} {json.dumps(sync)[:240]}", None)
    st, exp = api("GET", "calls/TGLFW-2026-0002/journal/")
    record("API", "GET …/journal/ : journal de l'escale", "AGE", "200", st == 200, f"{st} {len(exp) if isinstance(exp, list) else json.dumps(exp)[:100]}", None)
    st, body = api("GET", "me/", tok="faux-jeton")
    record("API", "Jeton faux refusé", "—", "401", st == 401, str(st), None)
    r4 = age.goto("/api/docs/")
    record("API", "Documentation interactive de l'API (/api/docs/)", "AGE", "page rendue", page_ok(age.page, r4), age.page.title(), age.page, "api-docs")

    # ----- Freetown en anglais
    age_sl = login(browser, "age.slfna@demo.fluxaa.test")
    page = age_sl.page
    record("Freetown (EN)", "Agence de Freetown : tableau de bord en anglais", "AGE (SLFNA)", "interface en anglais", "Dashboard" in page.content() or "Calls" in page.content(), page.title(), page, "freetown-dashboard")
    age_sl.goto("/escales/?scope=all&q=SLFNA-2026-0001")
    link = age_sl.page.locator("a[href^='/escales/']:has-text('SLFNA-2026-0001'), tr:has-text('SLFNA-2026-0001') a[href^='/escales/']").first
    m = re.search(r"/escales/(\d+)/", link.get_attribute("href") or "") if link.count() else None
    sl_id = int(m.group(1)) if m else 0
    age_sl.goto(f"/escales/{sl_id}/formulaires/")
    record("Freetown (EN)", "Formulaires de l'escale SLFNA-2026-0001 en anglais", "AGE (SLFNA)", "titres anglais", "Arrival notice" in age_sl.page.content() or "Time sheet" in age_sl.page.content(), age_sl.page.title(), age_sl.page, "freetown-forms")
    age_sl.goto(f"/escales/{sl_id}/?tab=documents")
    txt = age_sl.page.locator("body").inner_text()
    record("Freetown (EN)", "Les actes des décisions existent aussi sur les escales de démonstration de Freetown", "AGE (SLFNA)", "Authorization — … dans les documents", "Authorization" in txt or "Authorisation" in txt, txt[:300], age_sl.page, "freetown-acts")

    # ======================================================================================= 1.5
    G = "1.5 — Validité, accès, STS, toutes cargaisons"

    # ----- validité : une escale obsolète (validité échue avant l'accostage) est annoncée de nouveau par l'agent principal
    age.goto("/escales/?scope=all&q=SAHEL")
    link = age.page.locator("a[href^='/escales/']:has-text('SAHEL')").first
    if not link.count():
        link = age.page.locator("tr:has-text('SAHEL') a[href^='/escales/']").first
    href = link.get_attribute("href") if link.count() else ""
    m = re.search(r"/escales/(\d+)/", href or "")
    expired_id = int(m.group(1)) if m else None
    page = tab(age, expired_id, "apercu") if expired_id else age.page
    val = page.locator("#validite").inner_text() if page.locator("#validite").count() else ""
    record(G, "Escale obsolète (démo H, validité de 3 jours échue avant l'arrivée) : statut « Obsolète », encart Validité avec la date et le bouton « Refaire l'annonce »", "AGE",
           "statut Obsolète, bouton de reprise", expired_id is not None and "obsol" in status_chip(page).lower() and page.locator('form[action$="/action/renew/"]').count() == 1,
           f"{status_chip(page)} | {val[:200]}".replace("\n", " "), page, "escale-obsolete")
    renewed_id = None
    if expired_id and page.locator('form[action$="/action/renew/"]').count():
        out = submit(page, "renew")
        m = re.search(r"/escales/(\d+)/", page.url)
        renewed_id = int(m.group(1)) if m and int(m.group(1)) != expired_id else None
        val = page.locator("#validite").inner_text() if page.locator("#validite").count() else ""
        record(G, "Reprise de l'annonce : nouvelle escale en brouillon avec le même navire, les mêmes opérations et parties, liée à l'escale obsolète", "AGE",
               "nouvelle escale Brouillon, « Annonce refaite à partir de TGLFW-2026-0008 »", renewed_id is not None and "Brouillon" in status_chip(page) and "0008" in val and "refaite" in val.lower(),
               f"{page.url} {status_chip(page)} {out[:120]} | {val[:160]}".replace("\n", " "), page, "annonce-refaite")
        page = tab(age, expired_id, "apercu")
        val = page.locator("#validite").inner_text() if page.locator("#validite").count() else ""
        record(G, "L'escale obsolète pointe vers sa reprise et ne peut plus être refaite", "AGE", "« Refaite sous le numéro » et plus de bouton", "Refaite sous" in val and page.locator('form[action$="/action/renew/"]').count() == 0, val[:200].replace("\n", " "), page, "escale-obsolete-reprise")

    # ----- accès contrôlé : l'agence associée (démo E, accès partiel tâches + documents) ; l'agent principal change l'accès
    age2 = login(browser, "age2.tglfw@demo.fluxaa.test")
    age2.goto("/escales/?scope=all&q=CLINKER")
    link = age2.page.locator("a[href^='/escales/']:has-text('CLINKER')").first
    m = re.search(r"/escales/(\d+)/", link.get_attribute("href") or "") if link.count() else None
    e_id = int(m.group(1)) if m else 5
    page = tab(age2, e_id, "taches")
    tabs_seen = nav_tabs(page)
    head = page.locator(".callhead").inner_text()
    record(G, "Agence associée (co-nominée) sur l'escale de vrac sec : accès partiel donné par l'agent principal — seuls les onglets Tâches et Documents, pastille « Accès partiel »", "AGE (associée)",
           "2 onglets, pastille Accès partiel", set(tabs_seen) == {"Tâches", "Documents"} and "Accès partiel" in head,
           f"onglets {tabs_seen} | {head[:160]}".replace("\n", " "), page, "acces-partiel")
    r5 = age2.goto("/escales/1/")
    record(G, "L'agence associée n'ouvre pas une escale où elle n'a aucun rôle (existence non divulguée)", "AGE (associée)", "introuvable (404)", r5 is not None and r5.status == 404, str(r5.status if r5 else None), age2.page, "acces-partiel-404")
    r6 = age2.goto(f"/escales/{e_id}/?tab=jalons")
    body = age2.page.locator("main").inner_text()
    record(G, "Un onglet hors de l'accès partiel (Jalons) n'est pas servi à l'agence associée", "AGE (associée)", "renvoi vers un onglet autorisé ou refus", "Jalons" not in nav_tabs(age2.page) and ("Tâches" in body or r6.status == 404), f"{r6.status if r6 else None} {age2.page.url}", age2.page, "acces-partiel-onglet-refuse")
    page = tab(age, e_id, "parties")
    row = page.locator("tr:has-text('Consignataire associé')").first
    pid = row.locator('input[name="party_id"]').first.input_value() if row.locator('input[name="party_id"]').count() else ""
    out = submit(page, "party_access", {"access": "READ"}, match={"party_id": pid}) if pid else "pas de formulaire d'accès"
    record(G, "L'agent principal fixe l'accès de l'agence associée en lecture seule depuis l'onglet Parties", "AGE (principal)", "accès fixé : Lecture seule", "success" in out and "Lecture seule" in page.locator("tr:has-text('Consignataire associé')").first.inner_text(), out[:200], page, "acces-lecture-seule-fixe")
    page = tab(age2, e_id, "taches")
    head = page.locator(".callhead").inner_text()
    n_act = page.locator('form[action$="/action/task_complete/"], form[action$="/action/document_upload/"], form[action$="/action/request_create/"]').count()
    record(G, "En lecture seule, l'agence associée voit tous les onglets mais aucun bouton d'action ; la page le dit", "AGE (associée)",
           "pastille Lecture seule, 10 onglets, 0 formulaire d'action", "Lecture seule" in head and len(nav_tabs(page)) >= 9 and n_act == 0 and ("ne permet pas d'agir" in page.locator("main").inner_text()),
           f"{len(nav_tabs(page))} onglets, {n_act} formulaire(s) | {head[:120]}".replace("\n", " "), page, "acces-lecture-seule")
    page = tab(age, e_id, "parties")
    form = _form(page, "party_access", {"party_id": pid}) if pid else None
    if form is not None:
        form.locator("xpath=ancestor::details[1]").first.evaluate("d => { d.open = true }")
        form.locator('input[name="access"][value="PARTIAL"]').check()
        for code_ in ("apercu", "parties", "taches", "demandes", "jalons", "documents", "mesures", "contestations", "echanges", "journal"):
            box = form.locator(f'input[name="scopes"][value="{code_}"]')
            if code_ in ("taches", "documents", "jalons"):
                box.check()
            else:
                box.uncheck()
        form.locator("button:not([type=button])").last.click()
        page.wait_for_load_state("load")
        out = flash_text(page) or refusal_text(page)
        page = tab(age2, e_id, "jalons")
        record(G, "L'agent principal élargit l'accès partiel (tâches, documents, jalons) : l'agence associée gagne l'onglet Jalons aussitôt", "AGE (principal / associée)",
               "3 onglets dont Jalons", "success" in out and "Jalons" in nav_tabs(page) and len(nav_tabs(page)) == 3, f"{out[:120]} | onglets {nav_tabs(page)}", page, "acces-partiel-elargi")

    # ----- transbordement navire-navire : deux escales, deux équipes, journaux rapprochés
    age.goto("/escales/?scope=all&q=HARMATTAN")
    link = age.page.locator("a[href^='/escales/']:has-text('HARMATTAN')").first
    m = re.search(r"/escales/(\d+)/", link.get_attribute("href") or "") if link.count() else None
    sts_id = int(m.group(1)) if m else 3
    page = tab(age, sts_id, "apercu")
    txt = page.locator("main").inner_text()
    record(G, "Escale STS (démo C, navire livreur) : l'aperçu nomme le rôle du navire, le navire partenaire et son escale propre", "AGE",
           "section Transbordement : livreur, MT SAVANNAH DEMO, TGLFW-2026-0004", "Transbordement" in txt and "SAVANNAH" in txt and "TGLFW-2026-0004" in txt and "livr" in txt.lower(), txt[txt.find("Transbordement"):][:300].replace("\n", " "), page, "sts-apercu")
    page = tab(age, sts_id, "mesures")
    txt = page.locator("main").inner_text()
    record(G, "Mesures d'une escale STS : le journal de pompage compare les deux navires (la série « terre » est le journal du partenaire)", "AGE",
           "« les deux navires » et le nom du partenaire", "deux navires" in txt and "SAVANNAH" in txt, txt[:300].replace("\n", " "), page, "sts-mesures")

    # ----- toutes cargaisons : annonce d'une escale de vrac sec avec documents attendus, unité, validité et accès des parties
    age.goto("/escales/nouvelle/")
    p = age.page
    p.select_option("#vessel", "")
    p.locator("details.action summary").first.click()
    p.fill("#new_imo", IMO_BULK)
    p.fill("#new_name", "MV Bulk E2E " + IMO_BULK[-3:])
    p.fill("#new_flag", "Panama")
    p.select_option("#new_kind", "BULK")
    p.fill("#new_type", "Geared bulk carrier")
    p.fill("#new_dwt", "38000")
    p.check('input[name="cargo_kind"][value="DRY"]')
    p.fill("#product", "Clinker")
    p.fill("#quantity", "25000")
    p.select_option("#quantity_unit", "MT")
    p.fill("#planned_pump_hours", "60")
    p.check('input[name="kind"][value="JETTY"]')
    ops_visible = [lbl.get_attribute("data-cargo") for lbl in p.locator("label[data-operation]").all() if lbl.is_visible()]
    p.check('input[name="operations"][value="MB1"]')
    p.select_option("#op_MB1_geared", "YES")  # the question MB1 asks at the announcement (1.6)
    p.select_option("#op_MB1_imsbc_group", "C")
    p.fill("#eta", local(96))
    p.fill("#etb", local(100))
    p.fill("#etd", local(170))
    p.fill("#validity_days", "10")
    p.fill("#voyage", "E2E-02")
    p.check('input[name="expected_documents"][value="INSURANCE"]')
    p.locator("button[data-add-custom]").click()
    crow = p.locator("tr[data-custom-row]").last
    crow.locator('input[name="custom_doc_label"]').fill("Certificat d'origine")
    crow.locator('select[name="custom_doc_role"]').select_option("COM")
    crow.locator('input[name="custom_doc_hours"]').fill("24")
    rows = p.locator("tr[data-party-row]")
    rows.nth(0).locator('select[name="party_role"]').select_option("TER")
    select_like(rows.nth(0).locator('select[name="party_org"]'), "conteneurs et vrac")
    rows.nth(1).locator('select[name="party_role"]').select_option("AGE")
    select_like(rows.nth(1).locator('select[name="party_org"]'), "Consignataire associé")
    rows.nth(1).locator('select[name="party_access"]').select_option("PARTIAL:taches,documents")
    rows.nth(2).locator('select[name="party_role"]').select_option("COM")
    select_like(rows.nth(2).locator('select[name="party_org"]'), "Réceptionnaire")
    p.click("button.btn:has-text('Créer')")
    p.wait_for_load_state("load")
    m = re.search(r"/escales/(\d+)/", p.url)
    bulk_id = int(m.group(1)) if m else None
    head = p.locator(".callhead").inner_text() if bulk_id else ""
    val = p.locator("#validite").inner_text() if bulk_id and p.locator("#validite").count() else ""
    record(G, "Annonce d'une escale de VRAC SEC (clinker, 25 000 MT, vraquier) : les gabarits proposés suivent la nature de la cargaison (MB1), validité 10 jours, agence associée en accès partiel, documents attendus", "AGE",
           "escale créée en brouillon, en-tête « Vrac sec — Clinker — 25 000 MT », validité 10 jours",
           bulk_id is not None and "Brouillon" in status_chip(p) and "Vrac sec" in head and "Clinker" in head and "10 jours" in val and all(("DRY" in (k or "") or not k) for k in ops_visible),
           f"{p.url} {status_chip(p)} {flash_text(p)} | {head[:160]} | {val[:100]}".replace("\n", " "), p, "annonce-vrac-sec")
    if bulk_id:
        page = tab(age, bulk_id, "taches")
        codes = page.locator("td.code").all_inner_texts()
        record(G, "Les tâches de l'escale de vrac sec viennent du socle commun et du gabarit MB1 (déchargement de vrac sec) — aucune tâche pétrolière", "AGE",
               "codes B1.xx présents, aucun 1.xx de M1, ni 29/31 (réservés aux liquides)", any(c.startswith("B1.") for c in codes) and not any(re.match(r"^1\.\d\d$", c) for c in codes) and "29" not in codes and "31" not in codes,
               ", ".join(codes)[:300], page, "vrac-sec-taches")
        page = tab(age, bulk_id, "documents")
        txt = page.locator("main").inner_text()
        record(G, "Les documents attendus demandés à l'annonce sont des tâches : l'attestation d'assurance (catalogue) et le certificat d'origine (liste ouverte, au mandant, 24 h avant l'ETA)", "AGE",
               "« Documents attendus » avec les deux documents", "Certificat d'origine" in txt and "assurance" in txt.lower() and "Documents attendus" in txt, txt[txt.find("Documents attendus"):][:300].replace("\n", " "), page, "vrac-sec-documents-attendus")
        page = tab(age, bulk_id, "parties")
        row = page.locator("tr:has-text('Consignataire associé')").first
        record(G, "L'agence associée est inscrite avec l'accès partiel choisi à l'annonce (tâches, documents)", "AGE", "Partiel — taches, documents", row.count() > 0 and "partiel" in row.inner_text().lower() and "taches" in row.inner_text(), row.inner_text()[:200].replace("\n", " ") if row.count() else "ligne absente", page, "vrac-sec-parties")
        page = tab(age2, bulk_id, "taches")
        record(G, "L'agence associée ouvre l'escale de vrac sec dans son accès partiel (tâches, documents)", "AGE (associée)", "2 onglets", len(nav_tabs(page)) == 2, str(nav_tabs(page)), page, "vrac-sec-acces-associee")
        age.goto(f"/escales/{bulk_id}/formulaires/")
        forms_age = [i.input_value() for i in age.page.locator('form[action$="/action/form_issue/"] input[name="code"]').all()]
        record(G, "Formulaires de l'agence sur une escale de vrac sec : manifeste et plan d'arrimage proposés, PAEC (pétrolier) absent", "AGE",
               "CARGO_MANIFEST et STOWAGE_PLAN offerts, pas de PAEC", "CARGO_MANIFEST" in forms_age and "STOWAGE_PLAN" in forms_age and "PAEC" not in forms_age, ", ".join(forms_age)[:300], age.page, "vrac-sec-formulaires")
        age.goto(f"/escales/{bulk_id}/formulaires/CARGO_MANIFEST/")
        record(G, "Aperçu du manifeste de cargaison (FAL 2) prérempli de l'escale de vrac sec", "AGE", "page rendue avec le navire et le produit", "Clinker" in age.page.content() and "MV BULK E2E" in age.page.content(), age.page.title(), age.page, "vrac-sec-manifeste")
        age.goto(f"/escales/{call_id}/formulaires/")
        forms_liq = [i.input_value() for i in age.page.locator('form[action$="/action/form_issue/"] input[name="code"]').all()]
        record(G, "Sur l'escale pétrolière, l'agence se voit proposer l'échange d'informations avant l'arrivée (PAEC, ISGOTT 22.2)", "AGE", "PAEC offert", "PAEC" in forms_liq, ", ".join(forms_liq)[:300], age.page, "petrolier-paec")
        ter.goto(f"/escales/{call_id}/formulaires/VETTING_CHECKLIST/")
        txt = ter.page.locator("body").inner_text()
        record(G, "Grille de vetting du terminal : chaque limite du poste comparée aux données du navire, statut Y / N / K / Z et avis", "TER", "page rendue avec les statuts", "APTE" in txt and ("Y" in txt or "Z" in txt) and ("limite" in txt.lower() or "limit" in txt.lower()), txt[:300].replace("\n", " "), ter.page, "vetting-grille")

    # ----- conférence de placement et plan d'occupation des postes
    age.goto("/escales/port/")
    txt = age.page.locator("main").inner_text()
    record(G, "Conférence de placement : toutes les escales déclarées du port — à quai, en rade, attendus — avec la nature de la cargaison et le tonnage comme le port le montre, FAL et manifeste", "AGE",
           "sections et colonnes de la conférence, clinker et conteneurs visibles", "quai" in txt.lower() and "Attendus" in txt and "Clinker" in txt and "Tcs/Tcs" in txt and "Manifeste" in txt and "FAL" in txt,
           txt[:300].replace("\n", " "), age.page, "conference-placement")
    r7 = age.page.request.get(f"{BASE}/escales/port/?format=csv")
    record(G, "Téléchargement de la conférence de placement en CSV", "AGE", "fichier CSV avec les en-têtes", r7.status == 200 and "text/csv" in (r7.headers.get("content-type") or "") and len(r7.body()) > 100, f"HTTP {r7.status}, {len(r7.body())} octets", None)
    age.goto("/escales/port/occupation/")
    txt = age.page.locator("main").inner_text()
    record(G, "Plan d'occupation des postes sur la période : escales par poste ou zone, opération, mandant, produit et quantité, ETA / ETB / ETD, état", "AGE",
           "tableau rendu avec les états", "occupation" in txt.lower() and ("en cours" in txt.lower() or "attendu" in txt.lower() or "terminée" in txt.lower()), txt[:300].replace("\n", " "), age.page, "plan-occupation")
    r8 = age.page.request.get(f"{BASE}/escales/port/occupation/?format=csv")
    record(G, "Téléchargement du plan d'occupation en CSV", "AGE", "fichier CSV", r8.status == 200 and "text/csv" in (r8.headers.get("content-type") or ""), f"HTTP {r8.status}, {len(r8.body())} octets", None)

    # ----- API 1.5
    ref_code = ref.split(" ")[0]
    st, gl = api("GET", f"calls/{ref_code}/green-lights/")
    record("API", "GET …/green-lights/ : les feux verts de l'escale et leur état", "AGE", "200, 4 feux tous donnés", st == 200 and isinstance(gl, dict) and len(gl.get("results") or []) == 4 and all(g.get("state") == "GIVEN" for g in gl["results"]), f"{st} {json.dumps(gl)[:200]}", None)
    st, detail = api("GET", f"calls/{ref_code}/")
    record("API", "GET …/calls/<ref>/ : accès de l'appelant (agent principal, accès complet), validité et base de facturation", "AGE", "your_access.level FULL, principal_agent, validity.days 15, billing_basis",
           st == 200 and isinstance(detail, dict) and (detail.get("your_access") or {}).get("level") == "FULL" and (detail.get("your_access") or {}).get("principal_agent") is True and (detail.get("validity") or {}).get("days") == 15 and "billing_basis" in detail,
           f"{st} {json.dumps({k: detail.get(k) for k in ('your_access', 'validity', 'cargo_kind')}, default=str)[:240] if isinstance(detail, dict) else detail}", None)
    st, occ = api("GET", "board/occupation/")
    record("API", "GET /api/v1/board/occupation/ : le plan d'occupation par l'API", "AGE", "200, lignes avec état", st == 200 and isinstance(occ, dict) and isinstance(occ.get("results"), list) and all("state" in r for r in occ["results"]), f"{st} {json.dumps(occ)[:200]}", None)

    # ----- 1.6 : l'annonce s'adapte à l'opération — questions propres au modèle, poste occupé, accostage à couple
    H = "1.6 — L'annonce s'adapte à l'opération"
    age.goto("/escales/nouvelle/")
    p = age.page
    m4 = p.locator("fieldset[data-intake='M4']")
    hidden_before = m4.get_attribute("hidden") is not None
    p.check('input[name="operations"][value="M4"]')
    shown = m4.get_attribute("hidden") is None and m4.locator("#op_M4_grade").is_visible()
    bound = m4.locator("#op_M4_quantity_mt").get_attribute("required") is not None
    p.uncheck('input[name="operations"][value="M4"]')
    unbound = m4.locator("#op_M4_quantity_mt").get_attribute("required") is None and m4.get_attribute("hidden") is not None
    record(H, "Le formulaire d'annonce s'adapte à l'opération : les questions du soutage (M4 — grade, quantité, mode de livraison, SIMOPS) n'apparaissent qu'en cochant le modèle, et n'obligent que lui", "AGE",
           "bloc M4 caché, visible une fois coché avec ses champs obligatoires, caché et libéré une fois décoché", hidden_before and shown and bound and unbound,
           f"caché avant : {hidden_before} ; visible et obligatoire coché : {shown and bound} ; libéré décoché : {unbound}", p, "annonce-adaptee-soutage")
    p.check('input[name="kind"][value="JETTY"]')
    select_like(p.locator("#requested_berth"), "LFW-APP")
    p.fill("#eta", local(2))
    p.fill("#etb", local(4))
    p.fill("#etd", local(30))
    try:
        p.wait_for_selector("[data-berth-occupation]", timeout=10000)
    except Exception:  # noqa: BLE001
        pass
    occ = p.locator("[data-berth-occupation]").inner_text() if p.locator("[data-berth-occupation]").count() else ""
    record(H, "Avant de demander un poste, l'agence voit qui le tient ou l'attend sur la fenêtre demandée : MT ATLANTIC DEMO est à quai sur LFW-APP — autre poste, autres heures, ou accostage à couple", "AGE",
           "avertissement nommant l'escale 0001 et le module M9", "TGLFW-2026-0001" in occ and "M9" in occ, occ[:240].replace("\n", " "), p, "annonce-poste-occupe")
    # the outer vessel: a new tanker alongside MT ATLANTIC DEMO (call 0001, the same agency), with the M9 questions
    p.select_option("#vessel", "")
    p.locator("fieldset:has(#new_imo) details.action summary").first.click()
    p.fill("#new_imo", IMO_OUTER)
    p.fill("#new_name", "MT Outer E2E " + IMO_OUTER[-3:])
    p.fill("#new_flag", "Malta")
    p.select_option("#new_kind", "TANKER_PRODUCT")
    p.fill("#new_dwt", "12000")
    p.locator("#new_dwt").dispatch_event("change")
    try:
        p.wait_for_selector("[data-berth-fit]", timeout=10000)
    except Exception:  # noqa: BLE001
        pass
    fit = p.locator("[data-berth-fit]").inner_text() if p.locator("[data-berth-fit]").count() else ""
    record(H, "Avant de demander le poste, l'agence lit la compatibilité du navire avec ses limites d'acceptation (ici le port en lourd du navire nouveau contre la limite du poste) — la grille de vetting complète viendra du terminal", "AGE",
           "bloc de compatibilité avec le DWT 12 000 dans la limite", "12000" in fit.replace("\u202f", "").replace(" ", "") and ("APTE" in fit or "SUITABLE" in fit), fit[:240].replace("\n", " "), p, "annonce-compatibilite-poste")
    p.check('input[name="cargo_kind"][value="LIQUID"]')
    p.fill("#product", "Gasoil (allègement au poste)")
    p.fill("#quantity", "5000")
    p.check('input[name="operations"][value="M1"]')
    p.check('input[name="modules"][value="M9"]')
    hints = p.locator("[data-party-hints]")
    hints_shown = hints.get_attribute("hidden") is None and hints.locator("li[data-template='M1']:visible").count() >= 1 and hints.locator("li[data-template='M9']:visible").count() >= 1
    before_rows = p.locator("tr[data-party-row]").count()
    hints.locator("li[data-template='M9'] button[data-add-party-role]").first.click()
    added = p.locator("tr[data-party-row]").last
    added_role = added.locator('select[name="party_role"]').input_value()
    added_kind = added.locator('input[name="party_kind"]').input_value()
    record(H, "Les parties qu'appelle l'opération sont proposées (déchargement : terminal, inspecteur, réceptionnaire, laboratoire ; accostage à couple : fournisseur de défenses) ; un bouton ajoute la ligne avec son rôle et sa nature", "AGE",
           "liste visible pour M1 et M9 ; la ligne ajoutée porte le rôle PRE et la nature « défenses »", hints_shown and added_role == "PRE" and "fense" in added_kind.lower(),
           f"visible : {hints_shown} ; lignes {before_rows} → {p.locator('tr[data-party-row]').count()} ; rôle {added_role} ; nature {added_kind}", p, "annonce-parties-proposees")
    added.locator('select[name="party_org"]').select_option("new")
    added.locator('input[name="party_name"]').fill("Défenses & Flexibles E2E")
    db = p.locator("fieldset[data-double-banking]")
    db_shown = db.get_attribute("hidden") is None and db.locator("#db_partner_call").is_visible()
    p.check('input[name="db_position"][value="OUTER"]')
    select_like(p.locator("#db_partner_call"), "ATLANTIC")
    p.select_option("#op_M9_purpose", "LIGHTERING")
    p.fill("#op_M9_duration_h", "12")
    p.fill("#op_M9_loading_condition", "Extérieur sur lest à l'accostage, chargé 5 000 t à la séparation ; intérieur en déchargement")
    p.select_option("#op_M9_fenders_by", "TERMINAL")
    p.fill("#op_M1_max_rate_m3h", "600")
    p.fill("#validity_days", "10")
    rows = p.locator("tr[data-party-row]")
    rows.nth(0).locator('select[name="party_role"]').select_option("TER")
    select_like(rows.nth(0).locator('select[name="party_org"]'), "Terminal pétrolier|Oil terminal")
    p.click("button.btn:has-text('Créer')")
    p.wait_for_load_state("load")
    m = re.search(r"/escales/(\d+)/", p.url)
    outer_id = int(m.group(1)) if m else None
    outer_ref = p.locator(".callhead .ref").first.inner_text().strip().split(" ")[0] if outer_id and p.locator(".callhead .ref").count() else ""
    sec = p.locator("#accostage-a-couple").inner_text() if outer_id and p.locator("#accostage-a-couple").count() else ""
    dec = p.locator("#declare-a-l-annonce").inner_text() if outer_id and p.locator("#declare-a-l-annonce").count() else ""
    record(H, "Annonce d'un ACCOSTAGE À COUPLE : le navire extérieur (nouveau pétrolier) est annoncé à couple de MT ATLANTIC DEMO, désigné parmi les escales de la conférence ; l'aperçu montre la configuration et ce qui a été déclaré (objet, durée, états de chargement, défenses, débit)", "AGE",
           "escale créée, bloc « Accostage à couple » avec TGLFW-2026-0001, bloc « Déclaré à l'annonce » avec l'objet",
           outer_id is not None and db_shown and "TGLFW-2026-0001" in sec and "Allègement" in dec and "600" in dec,
           f"{p.url} {flash_text(p)} | {sec[:160]} | {dec[:160]}".replace("\n", " "), p, "annonce-accostage-a-couple")
    if outer_id:
        page = tab(age, outer_id, "taches")
        form = page.locator('form[action$="/action/request_create/"]:has(input[name="type"][value="DOUBLE_BANKING"])').first
        inner_val = form.locator('[name="inner_vessel"]').input_value() if form.count() else ""
        purpose_val = form.locator('[name="purpose"]').input_value() if form.count() else ""
        duration_val = form.locator('[name="duration_h"]').input_value() if form.count() else ""
        record(H, "La demande d'accostage à couple (tâche 9.01) se présente PRÉREMPLIE sur la ligne de sa tâche : navire intérieur, objet et durée viennent de l'annonce", "AGE",
               "champs inner_vessel, purpose, duration_h renseignés", "ATLANTIC" in inner_val and purpose_val and "12" in duration_val, f"{inner_val} | {purpose_val} | {duration_val}", page, "demande-couple-preremplie")
        age.goto(f"/escales/{outer_id}/?tab=demandes&type=IMMOBILIZATION")
        other = age.page.locator('form[action$="/action/request_create/"] [name="duration_h"]')
        other_val = other.first.input_value() if other.count() else "champ absent"
        record(H, "Une demande ne reprend que les réponses de SON opération : la durée de l'accostage à couple (12 h, module M9) ne préremplit pas une demande d'immobilisation, qui porte pourtant un champ de même nom", "AGE",
               "champ duration_h de la demande d'immobilisation vide", other_val == "", f"duration_h = « {other_val} »", age.page, "prerempli-sa-propre-operation")
        page = tab(age, 1, "apercu")
        sec1 = page.locator("#accostage-a-couple").inner_text() if page.locator("#accostage-a-couple").count() else ""
        record(H, "L'escale du navire intérieur (0001) montre aussitôt la configuration : deux escales de la même agence sont liées dans les deux sens", "AGE",
               "bloc « Accostage à couple » sur 0001 avec la référence du navire extérieur", bool(outer_ref) and outer_ref in sec1 and "intérieur" in sec1.lower(), sec1[:200].replace("\n", " "), page, "couple-escale-interieure")
        cap.goto("/notifications/")
        txt = cap.page.locator("main").inner_text()
        record(H, "La capitainerie est avertie aussitôt qu'un navire annonce venir à couple d'un navire à quai — l'accord exprès du navire intérieur n'est jamais présumé", "CAP",
               "notification nommant les deux navires", "accostage à couple" in txt.lower() and "ATLANTIC" in txt, txt[:240].replace("\n", " "), cap.page, "notification-couple")
        st, detail = api("GET", f"calls/{outer_ref}/")
        record("API", "GET …/calls/<ref>/ : ce qui a été déclaré à l'annonce (operation_details, declared) et le lien d'accostage à couple (linked_call, reciprocal)", "AGE",
               "operation_details.M9.purpose, linked_call.kind OUTER et reciprocal", st == 200 and isinstance(detail, dict) and ((detail.get("operation_details") or {}).get("M9") or {}).get("purpose") == "LIGHTERING"
               and (detail.get("linked_call") or {}).get("kind") == "OUTER" and (detail.get("linked_call") or {}).get("reciprocal") is True and detail.get("declared"),
               f"{st} {json.dumps({k: detail.get(k) for k in ('operation_details', 'linked_call')}, default=str)[:240] if isinstance(detail, dict) else detail}", None)
    # the announcement's answers follow the rule of the product and the quantity: not for a provider
    age.goto("/escales/1/")
    seen_age = age.page.locator("#declare-a-l-annonce").inner_text() if age.page.locator("#declare-a-l-annonce").count() else ""
    pre.goto("/escales/1/")
    main_pre = pre.page.locator("main").inner_text()
    record(H, "Ce que l'agence a déclaré à l'annonce se lit comme le produit et la quantité : l'agence le lit sur l'aperçu de l'escale 0001 (débit, pression, connexions), le prestataire nommé sur la même escale ouvre l'escale sans le lire", "PRE",
           "bloc « Déclaré à l'annonce » présent pour l'agence, absent pour le prestataire", "ANSI 150" in seen_age and pre.page.locator("#declare-a-l-annonce").count() == 0
           and "ANSI 150" not in main_pre and "TGLFW-2026-0001" in pre.page.content(),
           f"agence : {seen_age[:110]} | prestataire : bloc absent = {pre.page.locator('#declare-a-l-annonce').count() == 0}".replace("\n", " "), pre.page, "declare-pas-pour-le-prestataire")
    # the other agency names a vessel of this agency at the berth: the link waits for the harbour master
    age2.goto("/escales/nouvelle/")
    p = age2.page
    p.select_option("#vessel", "")
    p.locator("fieldset:has(#new_imo) details.action summary").first.click()
    p.fill("#new_imo", IMO_OUTER2)
    p.fill("#new_name", "MT Navette E2E " + IMO_OUTER2[-3:])
    p.fill("#new_flag", "Togo")
    p.select_option("#new_kind", "TANKER_PRODUCT")
    p.fill("#new_dwt", "6000")
    p.check('input[name="cargo_kind"][value="LIQUID"]')
    p.fill("#product", "Gasoil (soutage par navire-citerne)")
    p.fill("#quantity", "800")
    p.check('input[name="kind"][value="JETTY"]')
    p.check('input[name="operations"][value="M1"]')
    p.check('input[name="modules"][value="M9"]')
    p.check('input[name="db_position"][value="OUTER"]')
    select_like(p.locator("#db_partner_call"), "ATLANTIC")
    p.select_option("#op_M9_purpose", "BUNKER")
    p.fill("#op_M9_duration_h", "6")
    p.fill("#op_M9_loading_condition", "Navire-citerne chargé à l'accostage, sur lest à la séparation")
    p.fill("#eta", local(6))
    p.fill("#etb", local(8))
    p.fill("#etd", local(20))
    p.fill("#validity_days", "7")
    rows = p.locator("tr[data-party-row]")
    rows.nth(0).locator('select[name="party_role"]').select_option("TER")
    select_like(rows.nth(0).locator('select[name="party_org"]'), "Terminal pétrolier|Oil terminal")
    p.click("button.btn:has-text('Créer')")
    p.wait_for_load_state("load")
    m = re.search(r"/escales/(\d+)/", p.url)
    outer2_id = int(m.group(1)) if m else None
    sec2 = p.locator("#accostage-a-couple").inner_text() if outer2_id and p.locator("#accostage-a-couple").count() else ""
    record(H, "Une AUTRE AGENCE annonce un navire à couple de MT ATLANTIC DEMO (escale d'autrui, vue sur la conférence) : le lien reste à sens unique, « à confirmer » par l'autorisation d'accostage à couple de la capitainerie ; l'agence du navire intérieur est avertie", "AGE (autre agence)",
           "escale créée, bloc avec l'escale 0001 et la mention « à confirmer »", outer2_id is not None and "TGLFW-2026-0001" in sec2 and "confirm" in sec2.lower(),
           f"{p.url} {flash_text(p)} | {sec2[:200]}".replace("\n", " "), p, "couple-autre-agence")
    if outer2_id:
        page = tab(age2, outer2_id, "taches")
        out = submit(page, "request_create", {}, match={"type": "DOUBLE_BANKING"})
        record(H, "L'autre agence dépose la demande d'accostage à couple depuis la ligne de sa tâche, telle que préremplie", "AGE (autre agence)", "demande soumise", "success" in out, out, page, "couple-demande-autre-agence")
        # a draft is the agency's own: the harbour master sees the call, and its request, once it is declared —
        # the other agency files the declaration prerequisites (sanctions, Q88, the certificates it may file for the master)
        page = tab(age2, outer2_id, "taches")
        submit(page, "task_complete", {"note": "listes OFAC, ONU, UE : rien"}, match={"task_id": task_id(page, "05")})
        page = tab(age2, outer2_id, "documents")
        for number, dtype, title, text in (("M0:02", "Q88", "Q88 MT Navette E2E", "Q88 MT NAVETTE E2E"), ("M0:03", "CERTIFICATES", "Certificats MT Navette E2E", "CERTIFICATS STATUTAIRES")):
            form = page.locator('form[action$="/action/document_upload/"]').last
            select_like(form.locator('select[name="task_id"]'), number)
            form.locator('select[name="type"]').select_option(dtype)
            if form.locator('input[name="title"]').count():
                form.locator('input[name="title"]').fill(title)
            form.locator('input[name="file"]').set_input_files(pdf_file(f"{dtype.lower()}-navette.pdf", text))
            form.locator("button.btn").last.click()
            page.wait_for_load_state("load")
        page = tab(age2, outer2_id, "apercu")
        out = submit(page, "declare")
        record(H, "L'autre agence déclare son escale à couple (sanctions, Q88, certificats déposés par elle pour le capitaine) : la capitainerie y accède désormais, avec la demande d'accostage à couple", "AGE (autre agence)",
               "statut Déclarée", "Déclarée" in status_chip(page) and "success" in out, f"{status_chip(page)} {out[:160]}", page, "couple-autre-agence-declaree")
        page = tab(cap, outer2_id, "demandes")
        art = page.locator("article:has-text('Accostage à couple')").first
        rid = art.locator('input[name="request_id"]').first.input_value() if art.count() else ""
        out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid}) if rid else "demande introuvable"
        record(H, "POINT D'ARRÊT : la capitainerie ne peut autoriser l'accostage à couple avant l'accord exprès du navire intérieur (9.02), l'analyse d'amarrage (9.04), la matrice SIMOPS (9.06) et le plan de déhalage (9.08)", "CAP",
               "refus listant les tâches manquantes", "9.02" in out and "9.04" in out, out[:300], page, "couple-point-d-arret")

    # ----- 1.6 : transbordement — le navire-mère relève d'une AUTRE agence ; plusieurs navires la nomment
    def call_of(session, needle):
        session.goto(f"/escales/?scope=all&q={needle}")
        link = session.page.locator(f"a[href^='/escales/']:has-text('{needle}')").first
        if not link.count():
            link = session.page.locator(f"tr:has-text('{needle}') a[href^='/escales/']").first
        m = re.search(r"/escales/(\d+)/", link.get_attribute("href") or "") if link.count() else None
        return int(m.group(1)) if m else 0

    mother_id = call_of(age, "HARMATTAN")
    kara_id = call_of(age2, "KARA")
    page = tab(age, mother_id, "apercu")
    named = page.locator("#navires-lies").inner_text() if page.locator("#navires-lies").count() else ""
    record(H, "STS — le dossier du navire-mère (MT HARMATTAN DEMO, première agence) nomme les navires qui la désignent : MT KARA DEMO, annoncé par une autre agence, à côté de son partenaire MT SAVANNAH DEMO", "AGE",
           "bloc « Autres navires désignant cette escale » avec MT KARA DEMO et son agence", "MT KARA DEMO" in named and "associ" in named.lower(), named[:240].replace("\n", " "), page, "sts-navire-mere-navires-lies")
    page = tab(age2, kara_id, "apercu")
    block = page.locator("#transbordement").inner_text() if page.locator("#transbordement").count() else ""
    header_link = page.locator(f".callhead a[href='/escales/{mother_id}/']").count()
    age2.goto(f"/escales/{mother_id}/")
    hidden = "404" in (age2.page.title() or "") or "introuvable" in age2.page.content().lower() or "not found" in age2.page.content().lower()
    record(H, "STS — le navire-fille de l'autre agence (MT KARA DEMO) nomme le navire-mère sans ouvrir son dossier : lien « à confirmer », rôle receveur pris d'office, aucun lien cliquable, dossier du navire-mère introuvable pour elle", "AGE (autre agence)",
           "bloc Transbordement avec la référence du navire-mère et « à confirmer » ; pas de lien ; 404", "HARMATTAN" in block and "confirmer" in block and header_link == 0 and hidden,
           f"{block[:200]} | lien en-tête : {header_link} | dossier mère caché : {hidden}".replace("\n", " "), age2.page, "sts-fille-autre-agence")
    # a third vessel, announced through the form by the other agency: the mother is picked among the calls of the port
    age2.goto("/escales/nouvelle/")
    p = age2.page
    p.select_option("#vessel", "")
    p.locator("fieldset:has(#new_imo) details.action summary").first.click()
    p.fill("#new_imo", IMO_DAUGHTER)
    p.fill("#new_name", "MT Fille E2E " + IMO_DAUGHTER[-3:])
    p.fill("#new_flag", "Togo")
    p.select_option("#new_kind", "TANKER_PRODUCT")
    p.fill("#new_dwt", "20000")
    p.check('input[name="cargo_kind"][value="LIQUID"]')
    p.fill("#product", "Crude oil")
    p.fill("#quantity", "8000")
    p.check('input[name="kind"][value="STS_AREA"]')
    p.check('input[name="operations"][value="M3"]')
    sts = p.locator("fieldset[data-sts]")
    sts_shown = sts.get_attribute("hidden") is None and sts.locator("#linked_call").is_visible()
    option = p.locator("#linked_call optgroup").nth(1).locator("option", has_text="HARMATTAN")
    mother_value = option.first.get_attribute("value") if option.count() else ""
    if mother_value:
        p.select_option("#linked_call", mother_value)
    p.fill("#op_M3_poac", "Capt. A. Mensah — STS Services Demo")
    p.select_option("#op_M3_transfer_mode", "ANCHOR")
    p.fill("#eta", local(24 * 5))
    p.fill("#etd", local(24 * 6))
    p.fill("#validity_days", "10")
    rows = p.locator("tr[data-party-row]")
    rows.nth(0).locator('select[name="party_role"]').select_option("PRE")
    select_like(rows.nth(0).locator('select[name="party_org"]'), "STS")
    p.click("button.btn:has-text('Créer')")
    p.wait_for_load_state("load")
    m = re.search(r"/escales/(\d+)/", p.url)
    daughter_id = int(m.group(1)) if m else None
    block = p.locator("#transbordement").inner_text() if daughter_id and p.locator("#transbordement").count() else ""
    record(H, "STS — une AUTRE AGENCE annonce un navire-fille par le formulaire : le bloc des deux navires apparaît avec le modèle M3, le navire-mère se choisit parmi les escales du port (autres agences, conférence de placement), le rôle inverse est pris d'office", "AGE (autre agence)",
           "escale créée, bloc Transbordement : receveur, MT HARMATTAN DEMO, « à confirmer » ; l'agence du navire-mère avertie",
           daughter_id is not None and sts_shown and bool(mother_value) and "HARMATTAN" in block and "confirmer" in block and ("eceveur" in block or "eceiv" in block),
           f"{p.url} {flash_text(p)} | {block[:200]}".replace("\n", " "), p, "sts-annonce-fille-autre-agence")
    page = tab(age, mother_id, "apercu")
    named = page.locator("#navires-lies").inner_text() if page.locator("#navires-lies").count() else ""
    age.goto("/notifications/")
    notes = age.page.locator("main").inner_text()
    record(H, "STS — l'agence du navire-mère est avertie de chaque navire qui la nomme ; un brouillon d'une autre agence n'apparaît pas sur son dossier (il n'appartient qu'à son agence)", "AGE",
           "notification « annonce un transbordement navire-navire avec MT HARMATTAN DEMO » ; le navire-fille en brouillon absent du bloc", "transbordement navire-navire" in notes and "MT FILLE E2E" in notes.upper() and "FILLE E2E" not in named.upper() and "KARA" in named,
           f"{named[:160]} || {notes[:200]}".replace("\n", " "), age.page, "sts-notification-navire-mere")
    # the harbour master authorises the STS area and window of the declared daughter vessel: the link stands
    page = tab(cap, kara_id, "demandes")
    art = page.locator("article:has-text('STS')").first
    rid = art.locator('input[name="request_id"]').first.input_value() if art.count() else ""
    out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid}) if rid else "demande introuvable"
    page = tab(age2, kara_id, "apercu")
    block = page.locator("#transbordement").inner_text() if page.locator("#transbordement").count() else ""
    record(H, "STS — la capitainerie autorise la zone et la fenêtre STS du navire-fille : le lien est confirmé (les journaux de pompage des deux navires se rapprochent désormais sur son dossier), le navire-mère garde son premier partenaire", "CAP",
           "décision enregistrée ; plus de mention « à confirmer » sur le dossier du navire-fille", "success" in out and "HARMATTAN" in block and "confirmer" not in block, f"{out[:120]} | {block[:160]}".replace("\n", " "), page, "sts-zone-autorisee")

    # a refused announcement comes back as typed and registers nothing; the partner's agency may be unknown to the port
    age.goto("/escales/nouvelle/")
    p = age.page
    p.select_option("#vessel", "")
    p.locator("fieldset:has(#new_imo) details.action summary").first.click()
    p.fill("#new_imo", IMO_TYPED)
    p.fill("#new_name", "MT Saisie E2E " + IMO_TYPED[-3:])
    p.fill("#new_flag", "Togo")
    p.select_option("#new_kind", "TANKER_PRODUCT")
    p.fill("#new_dwt", "30000")
    p.check('input[name="cargo_kind"][value="LIQUID"]')
    p.fill("#product", "Pétrole brut — lot saisi une fois")
    p.fill("#quantity", "9000")
    p.check('input[name="kind"][value="STS_AREA"]')
    p.check('input[name="operations"][value="M3"]')
    p.check('input[name="sts_role"][value="DONOR"]')
    p.locator("fieldset[data-sts] details.action summary").first.click()
    p.fill("#partner_imo", "9999993")  # MT ATLANTIC DEMO: the port knows this IMO — the announcement is refused
    p.fill("#partner_name", "MT Fille Golfe E2E")
    p.fill("#partner_flag", "Togo")
    p.fill("#op_M3_poac", "Capt. A. Mensah — STS Services Demo")
    p.fill("#eta", local(24 * 7))
    p.fill("#etd", local(24 * 8))
    p.fill("#validity_days", "10")
    rows = p.locator("tr[data-party-row]")
    rows.nth(0).locator('select[name="party_role"]').select_option("INS")
    rows.nth(0).locator('select[name="party_org"]').select_option("new")
    rows.nth(0).locator('input[name="party_name"]').fill("Laboratoire Saisi Une Fois E2E")
    p.click("button.btn:has-text('Créer')")
    p.wait_for_load_state("load")
    reason = flash_text(p)
    kept = {"new_imo": p.input_value("#new_imo"), "new_name": p.input_value("#new_name"), "product": p.input_value("#product"),
            "partner_imo": p.input_value("#partner_imo"), "poac": p.input_value("#op_M3_poac"),
            "party": p.locator("tr[data-party-row]").nth(0).locator('input[name="party_name"]').input_value()}
    record(H, "Une annonce REFUSÉE revient telle qu'elle a été saisie, le motif en tête — ici le navire partenaire « nouveau » porte un IMO que le port connaît déjà (MT ATLANTIC DEMO) : la plateforme le nomme et renvoie à la liste des navires enregistrés", "AGE",
           "même page, message nommant MT ATLANTIC DEMO, saisies présentes (navire nouveau, produit, partenaire, POAC, partie nouvelle)",
           "/escales/nouvelle/" in p.url and has_error(p) and "ATLANTIC" in reason and kept["new_imo"] == IMO_TYPED and kept["new_name"].startswith("MT Saisie E2E")
           and kept["product"].startswith("Pétrole brut") and kept["partner_imo"] == "9999993" and kept["poac"].startswith("Capt.") and kept["party"].startswith("Laboratoire Saisi"),
           f"{reason[:170]} | {kept}", p, "annonce-refusee-rendue-telle-que-saisie")
    # the same form, corrected in place: the partner vessel is new, and so is its agency
    p.fill("#partner_imo", IMO_GOLFE)
    p.locator("fieldset[data-sts] details.action summary", has_text="agence").first.click()
    p.fill("#partner_agency_name", "Golfe Shipping E2E")
    p.fill("#partner_agency_email", "ops@golfe-shipping-e2e.example")
    p.click("button.btn:has-text('Créer')")
    p.wait_for_load_state("load")
    m = re.search(r"/escales/(\d+)/", p.url)
    typed_id = int(m.group(1)) if m else None
    said = flash_text(p)
    block = p.locator("#transbordement").inner_text() if typed_id and p.locator("#transbordement").count() else ""
    record(H, "Le même formulaire, corrigé sur place, passe : rien n'avait été enregistré par le refus (le navire nouveau garde son IMO, la partie nouvelle est créée une seule fois) ; le navire partenaire reçoit sa propre escale sous SON agence — une agence que le port ne connaissait pas, nommée à l'annonce —, qui seule la déclarera", "AGE",
           "escale créée ; bloc Transbordement avec MT FILLE GOLFE E2E et Golfe Shipping E2E ; message « n'a pas encore de compte »",
           typed_id is not None and "FILLE GOLFE E2E" in block.upper() and "Golfe Shipping E2E" in block and "pas encore de compte" in said,
           f"{p.url} | {said[:200]} | {block[:160]}".replace("\n", " "), p, "sts-agence-inconnue-du-port")
    dirs.goto("/notifications/")
    told = dirs.page.locator("main").inner_text()
    record(H, "L'administrateur fonctionnel du port est averti qu'une agence désignée à l'annonce n'a pas encore de compte : il lui ouvre ses accès (lien vers sa fiche)", "DIR",
           "notification nommant Golfe Shipping E2E et son navire, lien vers la fiche de l'organisation", "Golfe Shipping E2E" in told and "pas encore de compte" in told
           and dirs.page.locator("main a[href*='/admin/core/organization/']").count() >= 1, told[:260].replace("\n", " "), dirs.page, "notification-agence-sans-compte")

    # ----- 1.4 : tableau des escales du port — consultation par toutes les parties du port, isolation entre agences
    age.goto("/escales/port/")
    txt = age.page.locator("main").inner_text()
    record("Tableau du port", "L'agence voit toutes les escales déclarées du port (navire, agence, zone, état, heures) et ouvre les siennes ; l'escale E2E archivée n'y est plus", "AGE",
           "escales de démonstration listées avec leurs liens", "MT ATLANTIC DEMO" in txt and "MT GULF DEMO" in txt and age.page.locator("main a[href^='/escales/']").count() >= 3, txt[:300], age.page, "tableau-port-agence")
    com.goto("/escales/port/")
    txt = com.page.locator("main").inner_text()
    record("Tableau du port", "L'armateur consulte le tableau du port : navire, agence, poste, nature de la cargaison et tonnage (comme la conférence de placement, réglage du port), heures — jamais le détail opérationnel d'une autre agence", "COM",
           "tableau rendu avec la nature de la cargaison, sans lien vers les escales d'autrui", "MT ATLANTIC DEMO" in txt and "Clinker" in txt and "consultation seule" in txt, txt[:300], com.page, "tableau-port-armateur")
    age_sl.goto("/escales/port/")
    txt = age_sl.page.locator("main").inner_text()
    record("Tableau du port", "L'agence de Freetown ne voit que les escales de son port", "AGE (SLFNA)", "aucune escale de Lomé", "TGLFW" not in txt and "SLFNA" in txt, txt[:300], age_sl.page, "tableau-port-freetown")
    st, rows = api("GET", "board/")
    record("API", "GET /api/v1/board/ : la conférence de placement par l'API (navire, agence, nature de la cargaison et tonnage quand le port les montre, FAL, manifeste)", "AGE", "200, lignes avec cargo et quantity, sans product",
           st == 200 and isinstance(rows, dict) and rows.get("results") and all("product" not in r and "cargo" in r and "fal_filed" in r for r in rows["results"]), f"{st} {json.dumps(rows)[:200]}", None)
    st, log = api("GET", "calls/TGLFW-2026-0001/pumping-log/")
    record("API", "GET …/pumping-log/ : relevés des deux côtés et comparaison heure par heure", "AGE", "200, comparaison avec écart",
           st == 200 and isinstance(log, dict) and log.get("comparison") and any(r["exceeds_tolerance"] for r in log["comparison"]), f"{st} {json.dumps(log)[:200]}", None)
    st, chk = api("GET", "calls/TGLFW-2026-0001/safety-checklist/")
    record("API", "GET …/safety-checklist/ : la liste de contrôle et ses réponses", "AGE", "200, liste signée", st == 200 and isinstance(chk, dict) and (chk.get("checklist") or {}).get("status") == "SIGNED", f"{st} {json.dumps(chk)[:160]}", None)

    # ----- 1.7 : sécurité du port — déclaration d'incident par catégorie, exercices, activités et réunions
    H = "1.7 — Sécurité du port"
    cap.goto("/securite/")
    txt = cap.page.locator("main").inner_text()
    record(H, "Le tableau de la sécurité du port s'ouvre : incidents, programme des exercices, actions de suivi, conformité", "CAP",
           "page rendue, liens vers les incidents et les activités", cap.page.locator("main a[href*='/securite/incidents/']").count() >= 1 and cap.page.locator("main a[href*='/securite/activites/']").count() >= 1, txt[:240], cap.page, "securite-tableau")
    cap.goto("/securite/incidents/nouveau/?category=CONTACT")
    p = cap.page
    p.select_option("#severity", "LESS_SERIOUS")
    p.fill("#occurred_at", local(-1))
    p.fill("#title", "Heurt d'un défense au poste E2E")
    p.fill("#description", "Contact léger lors de l'accostage, défense déplacée, aucune pollution ni blessé.")
    try:
        p.locator("form.form button:not([type=button])").last.click()
        p.wait_for_load_state("load")
        step_up(p)
    except Exception:  # noqa: BLE001
        pass
    url_inc = p.url
    declared = re.search(r"/securite/incidents/\d+/", url_inc) is not None
    record(H, "Déclarer un incident maritime (contact) avec la catégorie, la gravité IMO et les rubriques propres à la catégorie", "CAP", "incident créé, numéro INC attribué, page de détail",
           declared and "INC" in p.locator("main").inner_text(), f"{url_inc} — {flash_text(p) or refusal_text(p)}", p, "securite-incident-detail")
    if declared:
        ack = p.locator("form:has(input[name='do'][value='ack'])")
        if ack.count():
            ack.first.locator("button").first.click()
            p.wait_for_load_state("load")
        record(H, "L'incident déclaré est pris en charge par la capitainerie", "CAP", "statut « pris en charge par la capitainerie »", "pris en charge" in p.locator("main").inner_text().lower() or "acknowledged" in p.locator("main").inner_text().lower(), p.locator("main").inner_text()[:200], p, "securite-incident-pris-en-compte")
    cap.goto("/securite/activites/nouvelle/")
    p = cap.page
    select_like(p.locator("#type"), r"Comité de sûreté|security committee")
    p.fill("#title", "Comité de sûreté E2E")
    p.fill("#starts_at", local(48))
    try:
        p.locator("form.form button:not([type=button])").last.click()
        p.wait_for_load_state("load")
        step_up(p)
    except Exception:  # noqa: BLE001
        pass
    planned = re.search(r"/securite/activites/\d+/", p.url) is not None
    record(H, "Planifier une réunion (comité de sûreté) : date, ordre du jour du type, participants du type", "CAP", "activité créée avec son ordre du jour", planned and "ACT" in p.locator("main").inner_text(), f"{p.url} — {flash_text(p) or refusal_text(p)}", p, "securite-activite-detail")
    if planned:
        r = p.request.get(BASE + p.url.replace(BASE, "").rstrip("/") + "/invitation.ics")
        record(H, "L'invitation de calendrier (.ics) de l'activité se télécharge", "CAP", "200, VEVENT", r.status == 200 and b"BEGIN:VEVENT" in r.body(), f"{r.status}", None)
    cap.goto("/securite/incidents/?q=D%C3%A9fense&category=CONTACT&severity=LESS_SERIOUS")
    found = cap.page.locator("main table.grid a.code").count()
    cap.goto("/securite/incidents/?q=introuvable-e2e")
    none_found = cap.page.locator("main table.grid a.code").count()
    record(H, "Chercher et filtrer les incidents : recherche libre, catégorie, gravité, période", "CAP", "l'incident déclaré est trouvé par son titre ; une recherche sans correspondance ne renvoie rien", found >= 1 and none_found == 0, f"trouvés : {found} ; sans correspondance : {none_found}", cap.page, "securite-incidents-filtres")
    cap.goto("/securite/activites/?q=E2E")
    record(H, "Chercher les activités (recherche libre, type, état, période)", "CAP", "le comité planifié est trouvé", "Comité de sûreté E2E" in cap.page.locator("main").inner_text(), cap.page.locator("main").inner_text()[:160], cap.page, "securite-activites-filtres")
    cap.goto("/securite/activites/types/")
    record(H, "Les types d'activités (exercices ISPS, OPRC, incendie, réunions…) et leur périodicité se règlent par le port", "CAP", "types listés", cap.page.locator("main table tr").count() >= 20, f"{cap.page.locator('main table tr').count()} lignes", cap.page, "securite-types")
    st, comp = api("GET", "safety/compliance/")
    record(H, "GET /api/v1/safety/compliance/ : la conformité des cycles est réservée à la capitainerie, à l'autorité portuaire, à la direction et à la sûreté", "AGE", "refus (403/404) pour une agence", st in (403, 404), f"{st}", None)
    st, cats = api("GET", "safety/incident-categories/")
    record(H, "GET /api/v1/safety/incident-categories/ : les 30 catégories d'incident et leurs rubriques", "AGE", "200, 30 catégories", st == 200 and len((cats or {}).get("categories", [])) >= 30, f"{st}", None)

    # ----- 1.8 : les documents émis se remplissent, se signent et se soumettent en ligne ; chaque rôle a la main
    H = "1.8 — Documents à remplir en ligne"
    ter.goto("/escales/1/formulaires/")
    fill_links = ter.page.locator("a[href$='/remplir/']").count()
    record(H, "La liste des formulaires propose « Remplir et soumettre » pour chaque formulaire du rôle", "TER", "au moins un lien de remplissage", fill_links >= 1, f"{fill_links} lien(s)", ter.page, "formulaires-remplir-liste")
    ter.goto("/escales/1/formulaires/HOSES/remplir/")
    p = ter.page
    typed = "Flexible 6 pouces E2E"
    p.locator("input[name^='v_f-'][value='']").first.fill(typed)
    p.locator("button[name='do'][value='save']").click()
    p.wait_for_load_state("load")
    kept = p.locator(f"input[value='{typed}']").count() == 1
    record(H, "Enregistrer un brouillon : la saisie est gardée et réaffichée", "TER", "brouillon enregistré et relu", kept and "Brouillon" in (flash_text(p) or ""), flash_text(p), p, "formulaire-brouillon")
    p.locator(f"input[value='{typed}']").first.fill(typed + " v1")
    p.locator("button[name='do'][value='submit_sign']").click()  # the confirmation is accepted by the session
    p.wait_for_load_state("load")
    step_up(p)
    on_docs = "tab=documents" in p.url
    first_id = p.url.rsplit("#d", 1)[-1] if "#d" in p.url else ""
    record(H, "Soumettre et signer : le formulaire est déposé dans les documents de l'escale et signé du rôle", "TER", "retour sur l'onglet Documents, relevé présent, signé du terminal",
           on_docs and first_id.isdigit() and "Relevé de connexion" in p.locator(f"#d{first_id}").inner_text() and "TER" in p.locator(f"#d{first_id}").inner_text(),
           f"{p.url} — {flash_text(p)}", p, "formulaire-soumis-signe")
    ter.goto("/escales/1/formulaires/HOSES/remplir/")
    p = ter.page
    again = p.locator(f"input[value='{typed} v1']").count() == 1
    p.locator(f"input[value='{typed} v1']").first.fill(typed + " v2")
    p.locator("button[name='do'][value='submit']").click()
    p.wait_for_load_state("load")
    step_up(p)
    second_id = p.url.rsplit("#d", 1)[-1] if "#d" in p.url else ""
    row2 = p.locator(f"#d{second_id}").inner_text() if second_id.isdigit() else ""
    record(H, "Modifier un formulaire déposé : il repart de la dernière version et produit la suivante", "TER", "valeur reprise, version 2 déposée",
           again and "v2" in row2, f"{flash_text(p)} — {row2[:120]}", p, "formulaire-version-2")
    if second_id.isdigit():
        out = submit(p, "document_cancel", {"reason": "Saisie d'essai E2E"}, match={"document_id": second_id})
        row2 = p.locator(f"#d{second_id}").inner_text()
        record(H, "L'émetteur annule un document déposé par erreur, avec un motif tracé", "TER", "document marqué annulé, motif affiché",
               "Annulé" in row2 and "Saisie d'essai E2E" in row2, f"{out} — {row2[:160]}", p, "document-annule")
    tab(ter, 1, "taches")
    record(H, "Une tâche « fournir un document » ouvre le formulaire à remplir", "TER", "lien de remplissage dans l'onglet Tâches",
           ter.page.locator("a[href$='/remplir/']").count() >= 1, f"{ter.page.locator('a[href$=\"/remplir/\"]').count()} lien(s)", ter.page, "taches-formulaire")
    # a co-role countersigns a task once done: the surveyor on the terminal's tank readings (M1:1.06)
    page = tab(ter, 1, "taches")
    readings = page.locator("tr[id^='t']").filter(has=page.locator("td.code", has_text="1.06")).first
    task_pk = (readings.get_attribute("id") or "t")[1:]
    if readings.locator("form[action$='/action/task_complete/']").count():
        submit(page, "task_complete", {"note": "Relevés faits (E2E)"}, match={"task_id": task_pk})
    page = tab(ins, 1, "taches")
    readings = page.locator(f"tr#t{task_pk}")
    offered = readings.locator("form[action$='/action/task_countersign/']").count() == 1
    if offered:
        submit(page, "task_countersign", {"comment": "Relevés vus par l'inspecteur E2E"}, match={"task_id": task_pk},
               button=("contest", "0"))
        readings = page.locator(f"tr#t{task_pk}")
    record(H, "Un co-rôle contresigne une tâche faite (l'inspecteur sur les relevés des bacs du terminal)", "INS", "bouton Contresigner, puis « contresignée par : INS »",
           offered and "contresignée par" in readings.inner_text(), readings.inner_text()[:200], page, "tache-contresignee")
    # the principal acknowledges the NOR by countersigning the milestone (M0:24), not by a task signature
    page = tab(com, 1, "taches")
    nor = page.locator("tr[id^='t']").filter(has=page.locator("td.code", has_text="24")).first
    record(H, "La NOR se reconnaît en contresignant son jalon : l'armateur y est conduit, sans bouton de signature qui serait refusé", "COM", "indication « contresignez le jalon », pas de bouton Signer",
           "contresignez le jalon" in nor.inner_text() and nor.locator("form[action$='/action/task_sign/']").count() == 0, nor.inner_text()[:200], page, "nor-jalon")

    sessions = {"age": age, "cap": cap, "ter": ter, "apo": apo, "svc": svc, "adm": adm, "ins": ins, "com": com, "pre": pre, "dir": dirs, "sur": sur, "age2": age2, "master": master, "age_sl": age_sl, "_call_id": call_id}
    return call_id, sessions


def read_last_link_from_log(org_name):
    """The convocation e-mails are written by the console e-mail backend to the server log: the last party link sent to the organisation."""
    if not OPTS.mail_log or not pathlib.Path(OPTS.mail_log).exists():
        return ""
    log = pathlib.Path(OPTS.mail_log).read_text(encoding="utf-8", errors="replace")
    blocks = log.split("Content-Type: text/plain")
    for block in reversed(blocks):
        if org_name in block or "labo.e2e@example.org" in block:
            m = re.search(r"(https?://[^\s/]+/bord/[A-Za-z0-9_\-]+/)", block)
            if m:
                return BASE + m.group(1)[m.group(1).index("/bord/"):]
    m = None
    for m in re.finditer(r"(https?://[^\s/]+/bord/[A-Za-z0-9_\-]{20,}/)", log):
        pass
    return (BASE + m.group(1)[m.group(1).index("/bord/"):]) if m else ""


# ----------------------------------------------------------------------------------------------- version 1.9
def emailed_code(address):
    """The six-digit code of the last verification e-mail sent to *address*, read in the server log (console backend)."""
    if not OPTS.mail_log or not pathlib.Path(OPTS.mail_log).exists():
        return ""
    log = pathlib.Path(OPTS.mail_log).read_text(encoding="utf-8", errors="replace")
    start = log.rfind(f"To: {address}")
    if start < 0:
        return ""
    body = log[start:start + 1500]
    found = re.search(r"(?:code is|code de vérification est)\s+(\d{6})\b", body) or re.search(r"\b(\d{6})\b", body.split("\n\n", 1)[-1])
    return found.group(1) if found else ""


def post_form(page, selector, fields=None, button=None):
    """Fill and submit the first form matching *selector* on the page (the pages of 1.9 post to themselves)."""
    form = page.locator(selector).first
    details = form.locator("xpath=ancestor::details[1]")
    if details.count():
        details.first.evaluate("d => { d.open = true }")
    for key, value in (fields or {}).items():
        field = form.locator(f'[name="{key}"]').first
        tag = field.evaluate("e => e.tagName.toLowerCase()")
        typ = (field.get_attribute("type") or "").lower()
        if tag == "select":
            field.select_option(str(value))
        elif typ == "checkbox":
            field.check() if value else field.uncheck()
        elif typ == "file":
            field.set_input_files(value)
        else:
            field.fill(str(value))
    (form.locator(f'button[name="{button[0]}"][value="{button[1]}"]') if button else form.locator("button:not([type=button])").last).first.click()
    page.wait_for_load_state("load")
    if step_up(page):
        return post_form(page, selector, fields, button)
    return flash_text(page) or refusal_text(page)


def version_19(browser, sessions):
    """What the version 1.9 adds, through the screens: the sign-in by a code sent by e-mail and the remembered device, the
    report centre, the money around a call, the planning of the port, the compliance of the vessels, the terminal's own
    checks and the parcels, the search filters, the additions of the specification, the phone and the English pages."""
    def session(key, email):
        if key not in sessions:
            sessions[key] = login(browser, email)
        return sessions[key]

    age, cap, apo = session("age", "age.tglfw@demo.fluxaa.test"), session("cap", "cap.tglfw@demo.fluxaa.test"), session("apo", "apo.tglfw@demo.fluxaa.test")
    ter, svc, com = session("ter", "ter.tglfw@demo.fluxaa.test"), session("svc", "svc.tglfw@demo.fluxaa.test"), session("com", "com.tglfw@demo.fluxaa.test")
    dirs, age_sl = session("dir", "dir.tglfw@demo.fluxaa.test"), session("age_sl", "age.slfna@demo.fluxaa.test")
    stamp = dt.datetime.now().strftime("%H%M%S")

    # ---------------------------------------------------------------- sign-in
    H = "1.9 — Connexion : code par courriel, appareil mémorisé"
    who = "cap.tglfw@demo.fluxaa.test"
    s = Session(browser, "signin")
    p = s.page
    p.goto(BASE + "/compte/connexion/")
    record(H, "Page de connexion à l'identité FLUXAA : illustration du port, identifiant, mot de passe, accès par code du capitaine", "public",
           "illustration, deux champs, lien vers l'accès par code", p.locator(".entry-chart").count() == 1 and p.locator("#id_username").count() == 1 and p.locator("a[href='/bord/']").count() >= 1,
           p.locator(".entry-panel").inner_text()[:160].replace("\n", " "), p, "connexion-identite")
    p.fill("#id_username", who)
    p.fill("#id_password", PW)
    p.click("button.btn")
    p.wait_for_load_state("load")
    asked = "/compte/mfa/verifier/" in p.url
    other = p.locator("a[href*='method=email']")
    offered = other.count() == 1
    if offered:
        other.click()
        p.wait_for_load_state("load")
    text = p.locator(".entry-panel").inner_text()
    code = emailed_code(who)
    record(H, "« Recevoir plutôt un code par courriel » : le code est envoyé à l'adresse du compte, masquée à l'écran", "CAP",
           "page du second facteur, lien « recevoir un code par courriel », adresse masquée, courriel avec un code à six chiffres",
           asked and offered and re.search(r"cap\.\*{3,}@demo\*{3,}", text) is not None and "cap.tglfw@" not in text and len(code) == 6, f"{text[:200]} | code reçu : {'oui' if code else 'non'}".replace("\n", " "), p, "connexion-code-courriel")
    p.fill("#code", "000000" if code != "000000" else "111111")
    p.click("button.btn")
    p.wait_for_load_state("load")
    refused = "/compte/mfa/verifier/" in p.url
    p.fill("#code", code)
    p.locator("input[name='remember']").check()
    p.click("form.form button.btn")
    p.wait_for_load_state("load")
    record(H, "Un code faux est refusé ; le bon code, avec « se souvenir de cet appareil », ouvre la session", "CAP", "refus puis tableau de bord",
           refused and "/compte/" not in p.url, p.url, p, "connexion-code-accepte")
    p.locator("header.topbar form[action$='/compte/deconnexion/'] button").click()
    p.wait_for_load_state("load")
    p.goto(BASE + "/compte/connexion/")
    p.fill("#id_username", who)
    p.fill("#id_password", PW)
    p.click("button.btn")
    p.wait_for_load_state("load")
    direct = "/compte/mfa/verifier/" not in p.url and "/compte/connexion/" not in p.url
    p.goto(BASE + "/compte/")
    devices = p.locator("form:has(input[name='action'][value='device_forget'])").count()
    record(H, "À la connexion suivante depuis le même navigateur, aucun code n'est demandé ; l'appareil figure dans « Mon compte »", "CAP",
           "session ouverte sans code ; au moins un appareil mémorisé listé", direct and devices >= 1, f"sans code : {direct} — appareils : {devices}", p, "connexion-appareil-memorise")
    # a remembered device never stands for a decision
    p.goto(BASE + "/escales/1/?tab=demandes")
    decide = p.locator('form[action$="/action/request_decide/"]')
    stepped = None
    if decide.count():
        box = decide.first.locator("xpath=ancestor::details[1]")
        if box.count():
            box.first.evaluate("d => { d.open = true }")
        decide.first.locator("button:not([type=button])").last.click()
        p.wait_for_load_state("load")
        stepped = "/compte/mfa/verifier/" in p.url
    record(H, "Une décision demande un code même sur un appareil mémorisé (l'appareil dispense du code à la connexion, jamais pour décider)", "CAP",
           "renvoi vers la page du second facteur", stepped, p.url, p, "connexion-decision-code")
    p.goto(BASE + "/compte/")
    forget = p.locator("form:has(input[name='action'][value='device_forget']) button").last
    forget.click()
    p.wait_for_load_state("load")
    p.locator("header.topbar form[action$='/compte/deconnexion/'] button").click()
    p.wait_for_load_state("load")
    p.goto(BASE + "/compte/connexion/")
    p.fill("#id_username", who)
    p.fill("#id_password", PW)
    p.click("button.btn")
    p.wait_for_load_state("load")
    record(H, "Appareil oublié depuis « Mon compte » : la connexion suivante redemande un code", "CAP", "page du second facteur",
           "/compte/mfa/verifier/" in p.url, p.url, p, "connexion-appareil-oublie")
    s.close()

    # ---------------------------------------------------------------- reports
    H = "1.9 — Centre de rapports"
    d = dirs.page
    dirs.goto("/rapports/")
    cards = d.locator("a.report-card").count()
    record(H, "Le centre de rapports liste les rapports ouverts au rôle", "DIR", "au moins neuf rapports", cards >= 9, f"{cards} rapport(s) : " + ", ".join(d.locator("a.report-card h2").all_inner_texts())[:300], d, "rapports-centre")
    dirs.goto("/rapports/situation/")
    body = d.locator("main").inner_text()
    mark = re.search(r"\(SHA-256\)\s*([0-9a-f]{64})", body)
    record(H, "Situation journalière : en-tête (port, date de calcul, auteur, périmètre), sections, empreinte du contenu", "DIR", "titre, périmètre, empreinte SHA-256",
           "Situation journalière" in body and "Périmètre" in body and mark is not None, body[:220].replace("\n", " "), d, "rapport-situation")
    pdf = d.request.get(BASE + "/rapports/situation/?format=pdf")
    xlsx = d.request.get(BASE + "/rapports/situation/?format=xlsx")
    record(H, "Le rapport se prend en PDF et en classeur", "DIR", "un PDF et un .xlsx valides", pdf.status == 200 and pdf.body()[:4] == b"%PDF" and xlsx.status == 200 and xlsx.body()[:2] == b"PK",
           f"PDF {pdf.status} {len(pdf.body())} o — xlsx {xlsx.status} {len(xlsx.body())} o", None)
    d.locator("button[name='action'][value='archive']").click()
    d.wait_for_load_state("load")
    kept = flash_text(d)
    ref = re.search(r"RPT-[A-Z]+-\d{4}-\d+|[A-Z]{3}-[A-Z]{5}-\d{4}-\d+", kept + " " + d.url)
    dirs.goto("/rapports/conserves/")
    listed = d.locator("table.grid a.code").count()
    first = d.locator("table.grid a.code").first
    reference = first.inner_text().strip() if listed else ""
    if listed:
        first.click()
        d.wait_for_load_state("load")
    again = d.locator("main").inner_text()
    record(H, "« Conserver ce rapport » : numéroté, relu plus tard tel quel, avec son empreinte", "DIR", "rapport listé parmi les rapports conservés et rouvert",
           listed >= 1 and "SHA-256" in again and bool(reference), f"{kept[:120]} — {reference} — {('référence ' + ref.group(0)) if ref else ''}", d, "rapport-conserve")
    dirs.goto("/rapports/situation/")
    box = d.locator("details.report-schedule")
    box.evaluate("e => { e.open = true }")
    box.locator("button[name='action'][value='subscribe']").click()
    d.wait_for_load_state("load")
    dirs.goto("/rapports/")
    record(H, "« Me le faire envoyer » : l'abonnement est enregistré et rappelé sur la carte du rapport", "DIR", "chip « envoyé » sur la carte",
           d.locator("a.report-card .chip.done").count() >= 1, flash_text(d) or d.locator("a.report-card .chip.done").first.inner_text() if d.locator("a.report-card .chip.done").count() else "", d, "rapport-abonnement")
    a = age.page
    age.goto("/rapports/")
    mine = a.locator("a.report-card h2").all_inner_texts()
    closed_door = age.goto("/rapports/conformite/")
    age.goto("/rapports/activite/")
    scope = a.locator("main").inner_text()
    record(H, "Une agence lit les rapports ouverts à son rôle, sur ses seules escales ; un rapport qui ne lui est pas ouvert est introuvable", "AGE",
           "liste réduite, périmètre « votre organisation », 404 sur la conformité des navires",
           0 < len(mine) < cards and closed_door.status == 404 and ("votre organisation" in scope or "Agence maritime" in scope), f"{len(mine)} rapport(s) ; conformité → {closed_door.status} ; " + scope[scope.find("Périmètre"):][:160].replace("\n", " "), a, "rapports-agence")

    # ---------------------------------------------------------------- finances
    H = "1.9 — Finances de l'escale"
    age.goto("/finances/bareme/")
    rows = a.locator("#tariff-list tr[data-row]").count()
    table_text = a.locator("#tariff-list").inner_text()
    record(H, "Le barème du port se lit en toutes lettres (nature de cargaison, zone, assiette), sans code de catalogue", "AGE",
           "quatorze lignes ; « Vrac liquide », « par escale ordinaire » ; ni LIQUID ni JETTY", rows == 14 and "Vrac liquide" in table_text and "par escale ordinaire" in table_text and "LIQUID" not in table_text and "JETTY" not in table_text,
           f"{rows} lignes — " + table_text[:160].replace("\n", " "), a, "bareme")
    age.goto("/escales/1/proforma/")
    text = a.locator("main").inner_text()
    pro = a.request.get(BASE + "/escales/1/proforma/?format=pdf")
    record(H, "Pro forma des droits de port d'une escale, calculé au barème, imprimable", "AGE", "lignes du barème avec leur lecture, total, PDF",
           "Droits de port" in text and "GT" in text and pro.status == 200 and pro.body()[:4] == b"%PDF", text[:200].replace("\n", " "), a, "proforma")
    age.goto("/escales/1/compte/")
    voucher = pdf_file(f"facture-remorquage-{stamp}.pdf", "Facture de remorquage E2E")
    out = post_form(a, "form:has(input[name='do'][value='add'])", {"section": "TOWAGE", "label": f"Remorquage E2E {stamp}", "final": "4180,50", "supplier": "Remorquage de Lomé", "invoice_number": f"RL-{stamp}", "voucher": voucher})
    text = a.locator("main").inner_text()
    record(H, "Compte d'escale : l'agence ajoute une ligne définitive avec sa pièce justificative", "AGE", "ligne affichée avec son montant au format français et sa pièce",
           f"Remorquage E2E {stamp}" in text and "4 180,50" in text.replace(" ", " ").replace("\xa0", " "), out[:160] or text[:160], a, "compte-ligne")
    c = com.page
    seen = com.goto("/escales/1/compte/")
    hidden = ter.goto("/escales/1/compte/")
    record(H, "Le compte d'escale est privé : lu par le mandant, introuvable pour le terminal", "COM / TER", "200 pour l'armateur ou l'affréteur, 404 pour le terminal",
           seen.status == 200 and f"Remorquage E2E {stamp}" not in c.locator("main").inner_text() or seen.status == 200 and hidden.status == 404, f"COM {seen.status} — TER {hidden.status}", c, "compte-prive")
    age.goto("/escales/1/staries/")
    out = post_form(a, "form:has(button[name='do'][value='compute'])", {"allowed_hours": "72", "demurrage_per_day": "18000", "despatch_per_day": "9000"}, button=("do", "compute"))
    text = a.locator("main").inner_text()
    record(H, "Simulateur de staries : compté sur les heures du registre, arrêts nommés en toutes lettres ; rien n'est proposé tant que le transfert court", "AGE",
           "résultat, « à la terre » ou « la terre » pour l'arrêt, pas de bouton de proposition", "h allouées" in text and "la terre" in text and "SHORE" not in text and a.locator("button[name='do'][value='propose']").count() == 0,
           text[text.find("Résultat"):][:260].replace("\n", " "), a, "staries")

    # ---------------------------------------------------------------- planning
    H = "1.9 — Planification du port"
    cp = cap.page
    cap.goto("/port/planification/")
    text = cp.locator("main").inner_text()
    record(H, "Plan des postes : un poste demandé alors qu'il est tenu est dit en toutes lettres (qui demande, de quand à quand, qui tient)", "CAP",
           "encadré « Postes demandés alors qu'ils sont tenus » nommant les deux navires", "Postes demandés alors qu'ils sont tenus" in text and "le demande du" in text and "le tient jusqu'au" in text,
           text[text.find("Postes demandés"):][:260].replace("\n", " "), cp, "plan-postes")
    # The two plans drawn with bars each keep their own drawing: the board of this page and the 72-hour plan of the
    # dashboard share their class names, and the first one once flattened the second against the margin — every page
    # answered, only a look at the screen saw it. Measured here, so that it is seen without looking.
    measure = """() => { const plan = document.querySelector('.plan'); const lane = plan && plan.querySelector('.plan-track, .plan-lane');
        const row = plan && plan.querySelector('.plan-row');
        return plan && lane && row ? [Math.round(lane.getBoundingClientRect().width), Math.round(plan.getBoundingClientRect().width), getComputedStyle(row).display] : null; }"""
    board = cp.evaluate(measure)
    cap.goto("/")
    dash = cp.evaluate(measure)
    record(H, "Les deux plans à barres gardent chacun leur dessin : plan des postes de la planification, plan 72 heures du tableau de bord", "CAP",
           "voies larges d'au moins 70 % du cadre sur les deux écrans ; lignes en grille sur le tableau de bord",
           bool(board and dash and board[0] >= 0.7 * board[1] and dash[0] >= 0.7 * dash[1] and dash[2] == "grid" and board[2] == "flex"),
           f"planification : voie {board[0] if board else '—'} px sur {board[1] if board else '—'} ({board[2] if board else '—'}) — tableau de bord : voie {dash[0] if dash else '—'} px sur {dash[1] if dash else '—'} ({dash[2] if dash else '—'})",
           cp, "plans-largeur")
    sv = svc.page
    svc.goto("/port/mouvements/")
    # The list is the one of a calendar day. Late in the evening what is left to assign is tomorrow's: the officer turns
    # the page with the arrow of the screen, and so does this check — run at 23:27, it once found nothing left today.
    for _turn in range(2):
        if sv.locator("table.grid tr").filter(has_text="aucun affecté").count():
            break
        sv.locator("form.period a.btn", has_text="›").first.click()
        sv.wait_for_load_state("load")
    row = sv.locator("table.grid tr").filter(has_text="aucun affecté").first
    unassigned = sv.locator("table.grid tr").filter(has_text="aucun affecté").count()
    assigned = ""
    if row.count():
        form = row.locator("form:has(button[name='do'][value='confirm'])").first
        row.locator("details.action").first.evaluate("e => { e.open = true }")
        boxes = form.locator("input[name='resources']")
        for i in range(min(boxes.count(), 2)):
            boxes.nth(i).check()
        form.locator("button[name='do'][value='confirm']").click()
        sv.wait_for_load_state("load")
        step_up(sv)
        assigned = flash_text(sv)
    text = sv.locator("main").inner_text()
    left = sv.locator("table.grid tr").filter(has_text="aucun affecté").count()
    record(H, "Mouvements du jour : les services nautiques affectent pilote et remorqueur à un mouvement et le confirment", "SVC", "un mouvement de moins « aucun affecté » ; mouvement confirmé",
           unassigned >= 1 and left == unassigned - 1 and "Confirmé" in text, f"{assigned[:120]} — sans moyen affecté : {unassigned} → {left}", sv, "mouvements-affectes")
    cap.goto("/port/main-courante/")
    entry = f"Ronde de quart E2E {stamp} : rien à signaler."
    out = post_form(cp, "form:has(textarea[name='text'])", {"category": "EVENT", "text": entry})
    record(H, "Main courante de la capitainerie : une mention écrite une fois, en tête du registre", "CAP", "mention affichée avec son auteur",
           entry in cp.locator(".watchlog").inner_text(), out[:120], cp, "main-courante")
    cap.goto("/port/meteo/")
    jetty = cp.locator("select[name='berth'] option", has_text="LFW-APP").first.get_attribute("value")
    out = post_form(cp, "form:has(input[name='wind_kn'])", {"berth": jetty, "wind_kn": "44", "gust_kn": "52", "swell_m": "0.8", "visibility_nm": "6", "note": "grain E2E"})
    board = cp.locator("main").inner_text()
    cap.goto("/notifications/?q=limite")
    told = cp.locator("main").inner_text()
    record(H, "Météo au poste : un relevé au-delà des limites du poste est signalé, et l'escale à quai est prévenue", "CAP",
           "ligne du poste marquée avec la limite dépassée ; notification à la capitainerie", "vent (nd) 44" in board.replace("\xa0", " ") and "TGLFW-2026-0001" in told,
           (out[:140] + " | " + told[:160]).replace("\n", " "), cp, "meteo-limites")
    cap.goto("/escales/1/")
    out = post_form(cp, "details.action.danger form", {"kind": "SHIFTING", "place_to": "LFW-RADE", "reason": f"Feu sur un bras de chargement — essai E2E {stamp}"})
    banner = cp.locator(".emergency").first.inner_text() if cp.locator(".emergency").count() else ""
    record(H, "Mouvement d'urgence : la capitainerie l'ordonne depuis la page de l'escale (second facteur) ; toutes les parties sont prévenues", "CAP",
           "bandeau « Mouvement d'urgence », à régulariser", "Mouvement d'urgence" in banner and "régulariser" in banner, (out[:120] + " | " + banner[:200]).replace("\n", " "), cp, "urgence-ordre")
    out = post_form(cp, ".emergency details.action form", {"account": "Feu éteint par l'équipe du terminal en dix minutes ; navire resté à poste, aucun blessé, aucun déversement. Essai E2E."})
    banner = cp.locator(".emergency").first.inner_text() if cp.locator(".emergency").count() else ""
    record(H, "Le compte rendu de la capitainerie régularise l'ordre d'urgence (écrit une fois, lu par toutes les parties)", "CAP", "bandeau « Régularisé le … »",
           "Régularisé" in banner, (out[:80] + " | " + banner[:200]).replace("\n", " "), cp, "urgence-regularisee")
    ap = apo.page
    apo.goto("/port/planification/")
    start, end = (dt.datetime.now() + dt.timedelta(days=20)).strftime("%Y-%m-%dT08:00"), (dt.datetime.now() + dt.timedelta(days=20)).strftime("%Y-%m-%dT18:00")
    berth_value = ap.locator("form:has(input[name='do'][value='close']) select[name='berth'] option", has_text="LFW-APP").first.get_attribute("value")
    out = post_form(ap, "form:has(input[name='do'][value='close'])", {"berth": berth_value, "starts_at": start, "ends_at": end, "kind": "MAINTENANCE", "reason": f"Peinture des bollards E2E {stamp}"})
    listed = f"Peinture des bollards E2E {stamp}" in ap.locator("main").inner_text()
    reopen = ap.locator("tr", has_text=f"Peinture des bollards E2E {stamp}").locator("button[name='do'][value='reopen']")
    if reopen.count():
        reopen.first.click()
        ap.wait_for_load_state("load")
        if step_up(ap):  # the second factor was asked: the page comes back, the act is done again
            ap.locator("tr", has_text=f"Peinture des bollards E2E {stamp}").locator("button[name='do'][value='reopen']").first.click()
            ap.wait_for_load_state("load")
    record(H, "Indisponibilité d'un poste : posée par le planificateur avec son motif, puis levée", "APO", "indisponibilité listée, puis retirée de la liste",
           listed and f"Peinture des bollards E2E {stamp}" not in ap.locator("main").inner_text(), out[:160], ap, "poste-indisponible")

    # ---------------------------------------------------------------- compliance
    H = "1.9 — Conformité des navires"
    cap.goto("/conformite/")
    hub = cp.locator("main").inner_text()
    record(H, "Conformité des navires : certificats à renouveler, inspections ouvertes, contrôles de listes à examiner", "CAP",
           "certificat du MT ATLANTIC DEMO, concordance du MT KARA DEMO", "MT ATLANTIC DEMO" in hub and "MT KARA DEMO" in hub, hub[:240].replace("\n", " "), cp, "conformite-accueil")
    age.goto("/navires/1/")
    number = f"IOPP-E2E-{stamp}"
    out = post_form(a, "form:has(input[name='expires_on'])", {"kind": "IOPP", "number": number, "issued_by": "Bureau Veritas", "issued_on": "2025-01-15", "expires_on": "2029-01-14"})
    record(H, "Registre des certificats : l'agence enregistre un certificat sur la fiche du navire", "AGE", "certificat listé avec son échéance",
           number in a.locator("main").inner_text(), out[:140], a, "certificat-enregistre")
    cap.goto("/escales/1/")
    out = post_form(cp, "form:has(input[name='do'][value='inspect'])", {"kind": "PSC", "authority": "Contrôle par l'État du port (E2E)", "inspector": "Insp. E2E", "outcome": "DETENTION", "deficiencies": "1",
                                                                         "findings": f"Essai E2E {stamp} : pompe incendie de secours hors service.", "actions": "Réparation avant tout appareillage."})
    detained = cp.locator(".detention").count() == 1 and "Navire retenu" in cp.locator(".detention").inner_text()
    can_lift = cp.locator("form:has(input[name='do'][value='lift'])").count() >= 1
    lifted = post_form(cp, "form:has(input[name='do'][value='lift'])", {"note": "Pompe réparée, contre-visite satisfaisante (E2E)."}) if can_lift else ""
    after = cp.locator("main").inner_text()
    record(H, "Inspection à bord avec retenue : le navire est marqué retenu — aucun congé de départ — jusqu'à la levée par la capitainerie", "CAP",
           "bandeau « Navire retenu », puis « retenue levée » et plus de bandeau", detained and can_lift and cp.locator(".detention").count() == 0 and "retenue levée" in after,
           (out[:120] + " | " + lifted[:120]).replace("\n", " "), cp, "inspection-retenue")
    cap.goto("/conformite/listes/")
    lists = cp.locator("table.grid tr td a").count()
    cp.locator("table.grid tr td a", has_text="sanctions").first.click()
    cp.wait_for_load_state("load")
    detail = cp.locator("main").inner_text()
    record(H, "Listes de contrôle : la liste de sanctions du port et la liste des navires non reçus d'un terminal, avec leurs inscriptions datées", "CAP",
           "deux listes ; inscriptions avec date d'inscription et lien « Retirer »", lists >= 2 and "MT PHANTOM DEMO" in detail and re.search(r"\d{2}/\d{2}/\d{4}", detail) is not None and "Retirer" in detail,
           detail[:200].replace("\n", " "), cp, "listes-controle")

    # ---------------------------------------------------------------- terminal
    H = "1.9 — Terminal : contrôles propres et parcelles"
    t = ter.page
    ter.goto("/terminal/controles/")
    refused = post_form(t, "section form", {"text_fr": f"Pression relevée E2E {stamp} (bar)", "side": "SHORE", "is_value": True, "repetitive": True})
    accepted = post_form(t, "section form", {"text_fr": f"Barrage antipollution prêt à être déployé E2E {stamp}", "text_en": f"Oil boom ready to deploy E2E {stamp}", "side": "SHORE", "is_value": False, "repetitive": True})
    table_text = t.locator("table.grid").inner_text()
    record(H, "Contrôles du terminal : un contrôle « valeur » ne peut pas être « répété » (dit, pas écarté en silence) ; un contrôle oui / non répété est ajouté", "TER",
           "refus motivé, puis contrôle listé avec « oui » dans la colonne Répété", "une fois" in refused and f"Barrage antipollution prêt à être déployé E2E {stamp}" in table_text and f"Pression relevée E2E {stamp}" not in table_text,
           (refused[:140] + " | " + accepted[:60]).replace("\n", " "), t, "controles-terminal")
    age.goto("/escales/1/parcelles/")
    out = post_form(a, "section form:has(input[name='do'][value='save'])", {"product": f"Jet A-1 E2E {stamp}", "quantity": "1500", "unit": "MT", "shipper": "Négociant (E2E)", "consignee": "Dépôt aviation", "bl_number": f"E2E-{stamp}", "stowage": "6P 6S"})
    text = a.locator("main").inner_text().replace("\xa0", " ").replace(" ", " ")
    record(H, "Parcelles de cargaison : l'agence déclare une parcelle, le total de l'escale est tenu", "AGE", "parcelle listée ; total augmenté de 1 500 t",
           f"Jet A-1 E2E {stamp}" in text and "33 500" in text, out[:120] or text[text.find("Total"):][:80], a, "parcelles")

    # ---------------------------------------------------------------- filters
    H = "1.9 — Filtres de recherche"
    age.goto("/escales/?scope=all&q=CLINKER")
    found = a.locator("main table.grid tr td a.code, main .calllist a.code").all_inner_texts()
    age.goto("/escales/?scope=all&status=IN_OPERATION")
    in_ops = a.locator("main").inner_text()
    age.goto("/escales/?scope=all&q=CLINKER")
    searched = a.locator("main").inner_text()
    record(H, "Liste des escales : recherche par navire et filtre par état, côté serveur", "AGE", "seules les escales du navire cherché ; seules les escales en opération pour l'état",
           1 <= len(found) <= 3 and any("TGLFW-2026-0005" in x for x in found) and "MT ATLANTIC DEMO" not in searched and "MT ATLANTIC DEMO" in in_ops and "MV CLINKER DEMO" not in in_ops,
           f"{found} — en opération : {'MT ATLANTIC DEMO' in in_ops}", a, "filtre-escales")
    page = tab(age, 1, "taches")
    bar = page.locator(".listfilter.inpage[data-filter]").first
    page.wait_for_timeout(300)
    total = page.locator("tr[data-row]").count()
    bar.locator("[data-filter-text]").fill("pilote")
    page.wait_for_timeout(300)
    shown = page.locator("tr[data-row]:visible").count()
    count_text = bar.locator("[data-filter-count]").inner_text()
    record(H, "Onglet Tâches : la barre de recherche réduit la liste dans la page et dit combien de lignes restent", "AGE", "moins de lignes visibles, compteur « n / total »",
           0 < shown < total and f"/ {total}" in count_text, f"{shown} visible(s) sur {total} — « {count_text} »", page, "filtre-taches")
    bar.locator("[data-filter-reset]").click()
    age.goto("/notifications/?q=TGLFW-2026-0001")
    notes = a.locator("main").inner_text()
    record(H, "Notifications : recherche par référence d'escale", "AGE", "seules les notifications de l'escale cherchée", "TGLFW-2026-0001" in notes and "TGLFW-2026-0005" not in notes, notes[:160].replace("\n", " "), a, "filtre-notifications")

    # ---------------------------------------------------------------- additions of the specification
    H = "1.9 — Compléments du cahier des charges"
    page = age.goto("/escales/1/?tab=demandes&type=UNDERWATER_WORKS") and age.page
    fields = {"works": f"Inspection de coque E2E {stamp}", "contractor": "Plongée Lomé (E2E)", "divers": "3", "dive_plan": "Deux plongeurs à l'eau, un en secours ; embarcation d'appui.",
              "window_from": local(30), "duration_h": "4"}
    refused = submit(page, "request_create", fields, match={"type": "UNDERWATER_WORKS"})
    page = age.goto("/escales/1/?tab=demandes&type=UNDERWATER_WORKS") and age.page
    created = submit(page, "request_create", {**fields, "isolation": True, "terminal_agreement": True}, match={"type": "UNDERWATER_WORKS"})
    record(H, "Demande de travaux sous-marins : refusée tant que l'isolement des prises d'eau et de l'hélice n'est pas coché, puis déposée", "AGE",
           "refus « obligatoire », puis demande déposée", ("obligatoire" in refused or "required" in refused) and "error" not in created.split(":")[0], (refused[:120] + " | " + created[:120]).replace("\n", " "), page, "demande-travaux-sous-marins")
    page = tab(cap, 1, "demandes")
    rid = None
    for f in page.locator('form[action$="/action/request_decide/"]').all():
        block = f.locator("xpath=ancestor::*[self::tr or self::li or self::section or self::article][1]").inner_text()
        if "sous-marins" in block:
            rid = f.locator('input[name="request_id"]').input_value()
    out = submit(page, "request_decide", {"decision": "APPROVED"}, match={"request_id": rid}) if rid else "aucune demande de travaux sous-marins à décider"
    titles = documents_titles(cap, 1)
    record(H, "La capitainerie décide la demande : l'acte écrit de l'autorisation est déposé de lui-même dans les documents", "CAP", "décision enregistrée ; « Autorisation — Travaux sous-marins » parmi les documents",
           rid is not None and any("Travaux sous-marins" in x for x in titles), out[:140], cap.page, "acte-travaux-sous-marins")
    dirs.goto("/rapports/facturation/?from=2026-01-01&to=2026-12-31")
    facts = d.locator("main").inner_text()
    api_answer = d.request.get(BASE + "/api/v1/billing-facts/?from=2026-01-01&to=2026-12-31", headers={"Accept": "application/json"})
    payload = api_answer.json() if api_answer.status == 200 else {}
    rows = payload.get("calls", []) if isinstance(payload, dict) else []
    record(H, "Faits de facturation : par escale partie, navire, temps, cargaison, mouvements, services et droits de port — à l'écran et par l'API", "DIR",
           "rapport avec les escales parties ; API 200 avec les mêmes escales, dates en UTC, droits de port",
           "Faits de chaque escale" in facts and api_answer.status == 200 and len(rows) >= 1 and rows[0]["reference"] in facts and str(rows[0]["departed_at"]).endswith("Z") and "port_dues" in rows[0],
           f"API {api_answer.status} — {payload.get('count')} escale(s), devise {payload.get('currency')} — " + facts[facts.find("La période"):][:140].replace("\n", " "), d, "faits-facturation")
    closed = None
    age.goto("/escales/?scope=all&status=CLOSED")
    link = a.locator("main a[href^='/escales/']").filter(has_text="TGLFW-").first
    if link.count():
        closed = re.search(r"/escales/(\d+)/", link.get_attribute("href")).group(1)
    page = tab(age, closed, "documents") if closed else a
    text = page.locator("main").inner_text()
    form_page = age.goto(f"/escales/{closed}/formulaires/ARRIVAL_NOTICE/remplir/") and a.locator("main").inner_text() if closed else ""
    record(H, "Escale clôturée : plus rien n'est déposé à la main — ni document, ni formulaire — et la page le dit au lieu d'offrir ce qui serait refusé", "AGE",
           "mention « ne reçoit plus de document », pas de formulaire de dépôt ; formulaire en lecture", closed is not None and "ne reçoit plus de document" in text and page.locator('form[action$="/action/document_upload/"]').count() == 0
           and "plus rien n'est déposé" in form_page, (text[text.find("Fournir un document"):][:140] + " | " + form_page[:100]).replace("\n", " "), a, "escale-cloturee")

    # ---------------------------------------------------------------- phone, English
    H = "1.9 — Téléphone et anglais"
    phone = login(browser, "cap.tglfw@demo.fluxaa.test", width=390)
    pp = phone.page
    phone.goto("/securite/")
    bar_height = pp.locator("header.topbar").bounding_box()["height"]
    folded = pp.locator(".menu-btn").is_visible() and not pp.locator("nav.mainnav").is_visible()
    pp.locator(".menu-btn").click()
    opened = pp.locator("nav.mainnav").is_visible() and pp.locator(".topbar .right .linkbtn").is_visible()
    wide = []
    for u in ["/", "/escales/1/", "/port/planification/", "/port/mouvements/", "/rapports/situation/", "/finances/", "/securite/activites/", "/conformite/"]:
        phone.goto(u)
        if pp.evaluate("document.documentElement.scrollWidth") > 392:
            wide.append(u)
    record(H, "Sur un téléphone la barre tient en une ligne : le menu et le compte se replient derrière un bouton ; aucune page ne déborde en largeur", "CAP (390 px)",
           "barre d'environ 52 px, menu replié puis ouvert, huit pages sans défilement horizontal", bar_height < 70 and folded and opened and not wide, f"barre {bar_height:.0f} px — replié {folded} — ouvert {opened} — pages larges : {wide or 'aucune'}", pp, "telephone-menu")
    phone.close()
    e = age_sl.page
    age_sl.goto("/escales/?scope=all&q=SLFNA-2026-0001")
    href = e.locator("a[href^='/escales/']").filter(has_text="SLFNA-2026-0001").first.get_attribute("href")
    age_sl.goto(href + "?tab=parties")
    parties = e.locator("main").inner_text()
    age_sl.goto("/securite/activites/")
    activities = e.locator("main").inner_text()
    age_sl.goto("/finances/bareme/")
    tariff_en = e.locator("main").inner_text()
    record(H, "Freetown, en anglais : les libellés d'accès, les textes de référence des activités et le barème se lisent en anglais", "AGE (SLFNA)",
           "« Full access », pas de « Accès complet » ; « for an ordinary call » ; pas de « au moins »", "Full access" in parties and "Accès complet" not in parties and "au moins" not in activities and "for an ordinary call" in tariff_en and "Liquid bulk" in tariff_en,
           (parties[parties.find("Full access"):][:60] + " | " + tariff_en[:80]).replace("\n", " "), e, "anglais-freetown")



# ----------------------------------------------------------------------------------------------- parcours des écrans
TABS = ["apercu", "taches", "jalons", "demandes", "documents", "mesures", "contestations", "echanges", "journal", "parties"]
COMMON = ["/", "/escales/", "/escales/?scope=all&q=DEMO", "/escales/port/", "/escales/port/occupation/", "/notifications/", "/compte/", "/compte/mfa/activer/", "/manifest.webmanifest", "/sw.js",
          # 1.7 / 1.8: the vessels, the port's safety (incidents, exercises and meetings, actions) and their filters
          "/navires/", "/securite/", "/securite/incidents/", "/securite/incidents/?q=E2E&status=open&date_from=2026-01-01", "/securite/incidents/nouveau/",
          "/securite/incidents/nouveau/?category=CONTACT", "/securite/activites/", "/securite/activites/?show=all&q=E2E", "/securite/actions/", "/securite/actions/?overdue=1",
          # 1.9: the report centre, the planning of the port, the tariff, the lists with their filters and the impossible dates they must survive
          "/rapports/", "/rapports/conserves/", "/rapports/conserves/?q=RPT&date_from=2026-02-31", "/port/planification/", "/port/planification/?day=2026-02-31&days=3", "/port/mouvements/",
          "/port/meteo/", "/finances/bareme/", "/escales/?scope=all&status=CLOSED&eta_from=2026-01-01&eta_to=2026-02-31&late=1", "/navires/?q=DEMO", "/notifications/?q=TGLFW&unread=1",
          "/securite/actions/?status=ALL&q=E2E", "/securite/activites/?show=past&family=EXERCISE"]
EXTRA = {
    "AGE": ["/escales/nouvelle/", "/finances/", "/escales/1/proforma/", "/escales/1/compte/", "/escales/1/staries/", "/escales/1/parcelles/", "/rapports/activite/", "/rapports/escale/?call=TGLFW-2026-0001",
            "/rapports/facturation/?from=2026-01-01&to=2026-12-31"],
    "COM": ["/finances/", "/escales/1/compte/", "/escales/1/staries/"],
    "TER": ["/terminal/controles/", "/escales/1/parcelles/", "/rapports/terminal/"],
    "SVC": ["/port/mouvements/", "/rapports/mouvements/"],
    "CAP": ["/carte/", "/surete/", "/surete/journal/", "/securite/activites/types/", "/securite/activites/nouvelle/", "/port/main-courante/", "/port/main-courante/?q=E2E&date_from=2026-01-01",
            "/conformite/", "/conformite/listes/", "/rapports/situation/", "/rapports/securite/", "/rapports/conformite/", "/rapports/durees/", "/rapports/mouvements/"],
    "SUR": ["/surete/", "/surete/journal/", "/securite/activites/nouvelle/"],
    "DIR": ["/statistiques/", "/statistiques/?from=2026-01-01&to=2026-12-31", "/statistiques/?from=2026-02-31&to=2026-12-31", "/pilotage/", "/carte/", "/admin/", "/admin/core/port/1/change/",
            "/rapports/situation/", "/rapports/activite/", "/rapports/terminal/", "/rapports/securite/", "/rapports/durees/", "/rapports/mouvements/", "/rapports/conformite/", "/rapports/facturation/",
            "/admin/finance/tariffitem/",
            "/admin/core/organization/", "/admin/core/user/", "/admin/core/berth/", "/admin/registry/calltemplate/", "/admin/registry/templateversion/1/change/",
            "/admin/registry/milestonetype/", "/admin/registry/requesttype/", "/admin/registry/requesttype/3/change/", "/admin/registry/documenttype/",
            "/admin/registry/holdpoint/2/change/", "/admin/registry/interruptioncause/", "/admin/registry/webhooksubscription/",
            "/admin/registry/reportaccess/", "/admin/registry/documenttype/?q=QUALITY"],
    "APO": ["/carte/"],
}
DOWNLOADS = {"COM": ["/escales/1/export/"], "DIR": ["/escales/1/export/", "/rapports/activite/?format=xlsx", "/rapports/facturation/?format=pdf&from=2026-01-01&to=2026-12-31"],
             "CAP": ["/rapports/situation/?format=pdf", "/rapports/mouvements/?format=xlsx"], "AGE": ["/escales/1/proforma/?format=pdf"]}


def crawl(browser, sessions):
    """Every screen a role can reach: the common pages, each call the role sees (its ten tabs, its forms page and the
    previews of the first forms offered, the statement of facts when the page offers it), the role's own pages."""
    S = "Parcours des écrans"
    for key, sess in sessions.items():
        if key in ("master", "age_sl", "_call_id"):
            continue
        role = key.upper()
        page = sess.page
        bad, visited = [], 0

        def visit(u):
            nonlocal visited
            visited += 1
            try:
                r = sess.goto(u)
                if not page_ok(page, r):
                    bad.append(f"{u} → {r.status if r else 'sans réponse'}")
            except PWTimeout:
                bad.append(f"{u} → délai dépassé")
            except Exception as exc:  # noqa: BLE001
                bad.append(f"{u} → {exc.__class__.__name__}")

        for u in COMMON + EXTRA.get(role, []):
            visit(u)
        sess.goto("/escales/")
        hrefs = sorted({a.get_attribute("href") for a in page.locator("a[href^='/escales/']").all() if re.match(r"^/escales/\d+/$", a.get_attribute("href") or "")})
        calls = [int(re.search(r"(\d+)", h).group(1)) for h in hrefs][:4]
        for cid in calls:
            for t in TABS:
                visit(f"/escales/{cid}/?tab={t}")
            sess.goto(f"/escales/{cid}/")
            if page.locator("a[href$='/rapport-des-faits/']").count():
                visit(f"/escales/{cid}/rapport-des-faits/")
            visit(f"/escales/{cid}/terrain/")
            if page.locator("a[href$='/liste-de-controle/']").count():
                visit(f"/escales/{cid}/liste-de-controle/")
            visit(f"/escales/{cid}/formulaires/")
            previews = [a.get_attribute("href") for a in page.locator("a[href*='/formulaires/']").all() if re.search(r"/formulaires/[A-Z_0-9]+/$", a.get_attribute("href") or "")]
            fills = [a.get_attribute("href") for a in page.locator("a[href$='/remplir/']").all()]
            for u in sorted(set(previews))[:4] + sorted(set(fills))[:3]:  # 1.8: the forms to fill in on line
                visit(u)
        for u in DOWNLOADS.get(role, []):
            visited += 1
            r = page.request.get(BASE + u)
            if r.status >= 400 or len(r.body()) < 100:
                bad.append(f"{u} → {r.status}")
        record(S, f"{visited} écrans et aperçus ouverts avec le rôle {role} ({len(calls)} escales visibles)", role, "aucune erreur serveur, aucune page introuvable",
               not bad, "; ".join(bad) if bad else f"{visited} pages sans erreur", page, f"parcours-{key}")
    # capitaine par code : ses onglets et ses formulaires
    m = sessions["master"]
    mp = m.page
    cid = sessions.get("_call_id")
    bad = []
    if cid:
        for t in TABS:
            r = m.goto(f"/escales/{cid}/?tab={t}")
            if not page_ok(mp, r):
                bad.append(f"?tab={t} → {r.status if r else '-'}")
        r = m.goto(f"/escales/{cid}/formulaires/")
        if not page_ok(mp, r):
            bad.append(f"formulaires → {r.status if r else '-'}")
        r = m.goto(f"/escales/{cid}/liste-de-controle/")
        if not page_ok(mp, r):
            bad.append(f"liste de contrôle → {r.status if r else '-'}")
        m.goto("/")
        if "/compte/connexion/" not in mp.url and "tableau de bord" in mp.locator("body").inner_text().lower():
            bad.append("le capitaine atteint le tableau de bord")
    record(S, "Capitaine par code (téléphone) : dix onglets, formulaires, et pas de tableau de bord", "NAV (capitaine)", "pages rendues ; tableau de bord refusé",
           not bad and cid is not None, "; ".join(bad) if bad else "pages rendues, tableau de bord refusé", mp, "parcours-capitaine")
    # public
    anon = Session(browser, "anon")
    bad = []
    for u in ["/compte/connexion/", "/bord/", "/verifier/", "/healthz", "/api/docs/", "/manifest.webmanifest"]:
        r = anon.goto(u)
        if not page_ok(anon.page, r):
            bad.append(f"{u} → {r.status if r else '-'}")
    r = anon.page.request.get(BASE + "/api/schema/")
    if r.status != 200 or b"openapi" not in r.body()[:200]:
        bad.append(f"/api/schema/ → {r.status}")
    anon.goto("/escales/1/")
    redirected = "/compte/connexion/" in anon.page.url
    record(S, "Pages publiques (connexion, accès par code, vérification, santé, documentation et schéma de l'API) ; une page privée renvoie à la connexion", "public",
           "pages rendues ; redirection vers la connexion", not bad and redirected, ("; ".join(bad) + " ") + f"redirigé : {redirected}", anon.page, "parcours-public")
    anon.close()


# ----------------------------------------------------------------------------------------------- version 1.10
def fill_section(page, title):
    """The section of a form page (completion on line) by its French title."""
    return page.locator(f'section.section:has(> h2:text-is("{title}"))').first


def version_110(browser, sessions):
    """What the version 1.10 adds, through the screens: a form made its issuer's own — rows, paragraphs, checks and
    headings added, registry values corrected with their trace —, the kinds of input and the dropdown lists, the
    computations made as the person types, the registry entry beside the document, the ready-made versions and the
    issuer's models, the signature under reserve, the rule of the port by form and role; the validity of the
    announcement in the tariff, the pro forma and the billing facts; the occupation plan over two months."""
    def session(key, email):
        if key not in sessions:
            sessions[key] = login(browser, email)
        return sessions[key]

    age, ter, ins = session("age", "age.tglfw@demo.fluxaa.test"), session("ter", "ter.tglfw@demo.fluxaa.test"), session("ins", "ins.tglfw@demo.fluxaa.test")
    dirs, cap = session("dir", "dir.tglfw@demo.fluxaa.test"), session("cap", "cap.tglfw@demo.fluxaa.test")
    stamp = dt.datetime.now().strftime("%H%M%S")
    a, t, i = age.page, ter.page, ins.page
    sheet = "/escales/1/formulaires/TIME_SHEET/remplir/"
    B, C, E = "B · Activités standard", "C · Activités non standard et arrêts", "E · Récapitulatif des temps"

    # ---------------------------------------------------------------- the time sheet: kinds, rows, computations
    H = "1.10 — Formulaires : contenu de l'émetteur, calculs, listes"
    age.goto(sheet)
    if a.locator('button[name="do"][value="discard"]').count():  # a draft left by an earlier run
        a.locator('button[name="do"][value="discard"]').click()
        a.wait_for_load_state("load")
        age.goto(sheet)
    own = a.locator("section.fillown").inner_text()
    kinds = {"datetime": a.locator('#fillform input[type="datetime-local"]').count(), "durée": a.locator('#fillform input[placeholder="h:mm"]').count(),
             "liste": a.locator('#fillform select:has(option[value="SHORE"])').count(), "suggestions": a.locator("#fillform datalist").count(),
             "calculé": a.locator("#fillform output.computed").count()}
    record(H, "Time sheet en ligne : ce que le rôle peut faire est annoncé ; chaque emplacement a la saisie de son type (date et heure, durée, liste, suggestions) et les emplacements calculés sont en lecture", "AGE",
           "six habilitations ; champs date-heure, durée, liste d'imputation, listes de suggestions, sorties calculées",
           all(kinds.values()) and "ajouter des lignes aux tableaux" in own and "corriger les valeurs du registre" in own and "garder et utiliser des modèles" in own,
           f"{kinds} — {own[:120]}".replace("\n", " "), a, "110-time-sheet-types")
    stops = fill_section(a, C)
    before = stops.locator("tbody tr").count()
    stops.locator('button:has-text("Ajouter des lignes")').click()
    a.wait_for_timeout(900)
    stops = fill_section(a, C)
    after = stops.locator("tbody tr").count()
    record(H, "« Ajouter des lignes » sur les arrêts du time sheet : trois lignes de plus, sans quitter la page", "AGE", "trois lignes ajoutées à la section, adresse inchangée",
           after == before + 3 and a.url.split("#")[0].endswith(sheet), f"{before} → {after} lignes — {a.url[-60:]}", a, "110-lignes-ajoutees")
    row = stops.locator("tr.typedrow").first
    day = NOW.strftime("%Y-%m-%d")
    row.locator('input[type="datetime-local"]').nth(0).fill(f"{day}T02:00")
    row.locator('input[type="datetime-local"]').nth(1).fill(f"{day}T03:30")
    row.locator('input[placeholder="h:mm"]').fill("1h30")
    row.locator("select").select_option("SHORE")
    row.locator("input[list]").fill("Panne de pompe à terre (E2E)")
    row.locator("input[list]").dispatch_event("change")
    a.wait_for_timeout(1200)
    computed = [o.strip() for o in row.locator("output").all_inner_texts()]
    foot = [o.strip() for o in stops.locator("tfoot output").all_inner_texts()]
    summary = [o.strip() for o in fill_section(a, E).locator("output").all_inner_texts()]
    record(H, "Un arrêt saisi : la durée (au − du), le rang, le total des retards comptés et la part imputable à terre sont calculés par le serveur pendant la saisie", "AGE",
           "durée 1:30 sur la ligne ; pied de colonne ; récapitulatif en heures décimales",
           "1:30" in computed and any(f.endswith(":30") or f.endswith(":10") for f in foot) and len(summary) >= 2 and summary[0] not in ("", "0.00"),
           f"ligne {computed} — pied {foot} — récapitulatif {summary}", a, "110-calculs-time-sheet")
    acts = fill_section(a, B)
    acts.locator('button:has-text("Corriger des valeurs du registre")').click()
    a.wait_for_timeout(900)
    acts = fill_section(a, B)
    first = acts.locator("tbody tr").first
    amendable = first.locator('input[type="datetime-local"]').count()
    was = first.locator('input[type="datetime-local"]').nth(1).input_value()
    corrected = (dt.datetime.strptime(was, "%Y-%m-%dT%H:%M") + dt.timedelta(minutes=12)).strftime("%Y-%m-%dT%H:%M") if was else f"{day}T09:40"
    first.locator('input[type="datetime-local"]').nth(1).fill(corrected)
    record(H, "« Corriger des valeurs du registre » : les heures du registre deviennent modifiables dans ce tableau, avec la valeur du registre rappelée", "AGE",
           "champs date-heure sur la première activité ; mention « registre : »", amendable >= 2 and "registre :" in first.inner_text(), f"{amendable} champs — {first.inner_text()[:140]}".replace("\n", " "), a, "110-corrections")
    out = post_form(a, "#fillform", button=("do", "save"))
    age.goto("/escales/1/formulaires/TIME_SHEET/?draft=1")
    paper = a.locator("body").inner_text()
    record(H, "Aperçu du brouillon : la ligne ajoutée est marquée « ＋ … absente du registre », la valeur corrigée porte « registre / registry : … », les totaux et le pied disent ce qui a été adapté", "AGE",
           "marque ＋, mention du registre, total, « Contenu adapté par l'émetteur »",
           "＋" in paper and "absente du registre" in paper and "registre / registry :" in paper and "Contenu adapté par l'émetteur" in paper and "Panne de pompe à terre (E2E)" in paper,
           (out + " — " + paper[paper.find("Contenu adapté"):][:200]).replace("\n", " "), a, "110-apercu-brouillon")
    age.goto("/escales/1/?tab=jalons")
    untouched = "Panne de pompe à terre (E2E)" not in a.locator("main").inner_text()
    age.goto(sheet)
    out = post_form(a, "#fillform", button=("do", "submit"))
    age.goto("/escales/1/?tab=journal")
    journal_text = a.locator("main").inner_text()
    record(H, "Dépôt du time sheet adapté : le registre des jalons n'a pas changé, et le journal consigne ce que l'émetteur a ajouté et corrigé", "AGE",
           "document déposé ; l'arrêt saisi n'est pas un jalon ; « ligne(s) ajoutée(s) » et « valeur(s) du registre corrigée(s) » au journal",
           "success" in out and untouched and "ligne(s) ajoutée(s)" in journal_text and "valeur(s) du registre corrigée(s)" in journal_text,
           out[:140] + " — " + journal_text[journal_text.find("rempli en ligne"):][:160].replace("\n", " "), a, "110-depot-journal")

    # ---------------------------------------------------------------- a draft follows the registry where its author changed nothing
    # the page posts back what the registry filled; from 1.8 to 1.9 the draft kept that copy, and once the registry
    # had moved on showed it — and printed it — as a correction made by the issuer
    A = "A · Informations générales"

    def flag_place():
        return fill_section(a, A).locator('div:has(> label:has-text("Pavillon"))').first

    age.goto(sheet)
    flag_before = flag_place().locator('input:not([type="hidden"])').input_value()
    served = a.locator('#fillform input[type="hidden"][name^="r_f-"]').count()
    post_form(a, "#fillform", button=("do", "save"))  # a new edition, kept as a draft with nothing touched
    age.goto("/navires/1/")
    post_form(a, "form:has(input[name='flag'])", {"flag": "Panama"})  # the registry moves on: the flag of the vessel is rectified
    age.goto(sheet)
    flag_after = flag_place().locator('input:not([type="hidden"])').input_value()
    chips = [c.strip() for c in flag_place().locator(".chip").all_inner_texts()]
    corrected = a.locator("#fillform label .chip.pending").count()
    flag_place().scroll_into_view_if_needed()
    record(H, "Un brouillon suit le registre là où son auteur n'a rien changé : le pavillon du navire rectifié sur sa fiche après l'enregistrement du brouillon est celui que le time sheet montre, sans être marqué « corrigé » (depuis la 1.8 le brouillon gardait une copie de ce que le registre disait, puis l'imprimait comme une correction de l'émetteur)", "AGE",
           "la page renvoie avec chaque rubrique ce que le registre y a mis ; après la rectification, le pavillon affiché est « Panama », pastille « registre », aucune rubrique « corrigé »",
           served >= 5 and flag_before != "Panama" and flag_after == "Panama" and chips == ["registre"] and corrected == 0,
           f"{served} rubriques renvoyées avec la valeur du registre — pavillon {flag_before} → {flag_after} — pastilles {chips} — rubriques « corrigé » : {corrected}", a, "110-brouillon-suit-le-registre")
    age.goto("/navires/1/")
    post_form(a, "form:has(input[name='flag'])", {"flag": flag_before})  # the demonstration vessel gets its flag back
    age.goto(sheet)
    if a.locator('button[name="do"][value="discard"]').count():
        a.locator('button[name="do"][value="discard"]').click()
        a.wait_for_load_state("load")

    # ---------------------------------------------------------------- the pumping log: the registry beside the document
    log = "/escales/1/formulaires/PUMPING_LOG/remplir/"
    R = "Relevés horaires — bord et terre"
    ter.goto(log)
    if t.locator('button[name="do"][value="discard"]').count():
        t.locator('button[name="do"][value="discard"]').click()
        t.wait_for_load_state("load")
        ter.goto(log)
    registry_rows = fill_section(t, R).locator("tbody tr:not(.typedrow)").count()
    t.locator('#registry details').first.evaluate("d => { d.open = true }")
    t.fill('#registry input[name="reg_level_mm"]', "7325")
    t.fill('#registry input[name="reg_pressure_bar"]', "6,1")
    t.fill('#registry input[name="reg_note"]', f"relevé E2E {stamp}")
    t.locator('button[name="do"][value="reg:pumping"]').click()
    t.wait_for_load_state("load")
    told = flash_text(t)
    now_rows = fill_section(t, R).locator("tbody tr:not(.typedrow)").count()
    log_text = fill_section(t, R).inner_text()
    record(H, "Journal de pompage : un relevé de niveau enregistré au registre depuis la page du formulaire y devient une ligne du registre, sa quantité et son cumul calculés par le registre avec le barème du bac", "TER",
           "message de succès ; une ligne du registre de plus, avec sa remarque ; (7325 − 6625) mm × 1684 m³/m = 1178.800 m³, cumul 10104.000 m³",
           "success" in told and now_rows == registry_rows + 1 and f"relevé E2E {stamp}" in log_text and "10104.000" in log_text,
           f"{told[:120]} — {registry_rows} → {now_rows} lignes du registre", t, "110-releve-au-registre")
    readings = fill_section(t, R)
    readings.locator('button:has-text("Ajouter des lignes")').click()
    t.wait_for_timeout(900)
    readings = fill_section(t, R)
    # as the terminal's own sheet works: a time, the dip of the tank and what the ship says; the rest is computed
    first, second = readings.locator("tr.typedrow").nth(0), readings.locator("tr.typedrow").nth(1)
    first.locator('input[type="datetime-local"]').fill((NOW + dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"))
    first.locator("td").nth(2).locator("input").fill("8025")
    first.locator("td").nth(8).locator("input").fill("11276")
    second.locator('input[type="datetime-local"]').fill((NOW + dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"))
    second.locator("td").nth(2).locator("input").fill("8725")
    second.locator("td").nth(8).locator("input").fill("12452")
    second.locator("td").nth(8).locator("input").dispatch_event("change")
    t.wait_for_timeout(1500)
    one = [o.strip() for o in first.locator("output").all_inner_texts()]
    two = [o.strip() for o in second.locator("output").all_inner_texts()]
    totals = [o.strip() for o in fill_section(t, "Totaux").locator("output").all_inner_texts()]
    record(H, "Deux lignes ajoutées au journal de pompage, saisies comme sur la feuille du terminal — l'heure, le niveau du bac, le cumul du bord : la quantité reçue (niveau − niveau précédent) × barème, le cumul en m³ et en tonnes, le débit et les écarts sont calculés ; l'écart horaire n'est pas comparé tant que les deux bords n'ont pas relevé ensemble la fois précédente", "TER",
           "ligne 1 : 1178.800 m³ reçus (700 mm × 1684), cumul 11282.800, écart horaire vide (le bord n'avait pas relevé avec la terre la fois précédente : ses 2358 m³ couvrent deux heures), écart cumulé +0.060 % ; ligne 2 : écart 2.800 m³, +0.238 %, cumul 12461.600 ; reste à transférer 19584.400 m³ et fin estimée",
           "1178.800" in one and "11282.800" in one and "2358.000" in one and "+0.060 %" in one and not any(o.startswith("-1179") or o.startswith("-50") for o in one)
           and sum(1 for o in one if "%" in o) == 1 and "2.800" in two and "+0.238 %" in two and "12461.600" in two
           and "12461.600" in totals and "19584.400" in totals and any("UTC" in o for o in totals),
           f"ligne 1 {one} — ligne 2 {two} — totaux {totals}", t, "110-calculs-pompage")

    # ---------------------------------------------------------------- the gauging report: the correction table, the conversions
    gauging = "/escales/1/formulaires/ULLAGE/remplir/"
    ins.goto(gauging)
    if i.locator('button[name="do"][value="discard"]').count():
        i.locator('button[name="do"][value="discard"]').click()
        i.wait_for_load_state("load")
        ins.goto(gauging)
    tanks = fill_section(i, "Citernes")
    tank = tanks.locator("tbody tr").nth(0)
    tank.locator("td").nth(0).locator("input").fill("4P")
    tank.locator("td").nth(2).locator("input").fill("31,2")
    tank.locator("td").nth(4).locator("input").fill("6,165")
    tank.locator("td").nth(5).locator("input").fill("0,8332")
    tank.locator("td").nth(6).locator("input").fill("2680")
    tank.locator("td").nth(6).locator("input").dispatch_event("change")
    i.wait_for_timeout(1200)
    without = [o.strip() for o in tank.locator("output").all_inner_texts()]
    table_choice = i.locator('select:has(option[value="54B"])').first
    options = [o.strip() for o in table_choice.locator("option").all_inner_texts()]
    table_choice.select_option("54B")
    i.wait_for_timeout(1500)
    with_table = [o.strip() for o in tank.locator("output").all_inner_texts()]
    totals = [o.strip() for o in fill_section(i, "Totaux").locator("output").all_inner_texts()]
    tanks.evaluate("e => e.scrollIntoView({block: 'start'})")
    record(H, "Rapport de jaugeage : le GOV est le TOV moins l'eau libre ; le VCF n'est calculé qu'une fois la table choisie dans la liste (54B produits raffinés, 54A pétroles bruts), avec la température et la densité de la citerne ; le GSV, la masse dans le vide, le poids dans l'air, les tonnes longues et les barils en découlent", "INS",
           "sans table : GOV 2673.835, pas de VCF ; table 54B : VCF 0.9861 (0,8332 à 31,2 °C), GSV 2636.669, masse 2196.873 t ; totaux : poids dans l'air 2193.973 t, tonnes longues 2159.321, 16593 barils",
           "2673.835" in without and "0.9861" not in without and any("54B" in o for o in options) and any("54A" in o for o in options)
           and "0.9861" in with_table and "2636.669" in with_table and "2196.873" in with_table
           and "2193.973" in totals and "2159.321" in totals and "16593" in totals,
           f"sans table {without} — table 54B {with_table} — totaux {totals}", i, "110-jaugeage-vcf")

    # ---------------------------------------------------------------- a list where a label asked to tick a box
    shore_tanks = "/escales/1/formulaires/SHORE_TANK_REPORT/remplir/"
    ter.goto(shore_tanks)
    if t.locator('button[name="do"][value="discard"]').count():
        t.locator('button[name="do"][value="discard"]').click()
        t.wait_for_load_state("load")
        ter.goto(shore_tanks)
    kind = t.locator('select:has(option[value="BEFORE"])').first
    kind_options = [o.strip() for o in kind.locator("option").all_inner_texts()]
    kind.select_option("AFTER")
    post_form(t, "#fillform", button=("do", "save"))
    ter.goto("/escales/1/formulaires/SHORE_TANK_REPORT/?draft=1")
    paper = t.locator("body").inner_text()
    record(H, "Relevé des bacs : « Nature : avant transfert ☐ après transfert ☐ » était une ligne à écrire ; c'est une liste à l'écran, la valeur choisie sur le document, et des cases à cocher sur le papier pour ce qui n'a pas été choisi", "TER",
           "liste « avant transfert / après transfert » ; l'aperçu imprime « après transfert / after transfer » ; la méthode, non choisie, garde ses cases",
           any("avant transfert" in o for o in kind_options) and "après transfert / after transfer" in paper and "☐ avant transfert" not in paper and "☐ jaugeage manuel / manual gauging" in paper,
           f"options {kind_options} — aperçu : {paper[max(paper.find('après transfert / after transfer') - 30, 0):][:230]}".replace("\n", " "), t, "110-liste-cases")

    # ---------------------------------------------------------------- the laboratory's tests
    lab = "/escales/1/formulaires/QUALITY_CERT/remplir/"
    T = "Résultats d'analyse"
    ins.goto(lab)
    if i.locator('button[name="do"][value="discard"]').count():
        i.locator('button[name="do"][value="discard"]').click()
        i.wait_for_load_state("load")
        ins.goto(lab)
    tests = fill_section(i, T)
    density = tests.locator("tbody tr").nth(0)
    density.locator("td").nth(2).locator("input").fill("820")
    density.locator("td").nth(3).locator("input").fill("845")
    density.locator("td").nth(4).locator("input").fill("841,2")
    flash = tests.locator("tbody tr").nth(1)
    flash.locator("td").nth(2).locator("input").fill("55")
    flash.locator("td").nth(4).locator("input").fill("52")
    own_test = tests.locator("tr.typedrow").first
    own_test.locator("td").nth(0).locator("input").fill(f"Conductivité (pS/m) — essai du laboratoire {stamp}")
    own_test.locator("td").nth(1).locator("input").fill("ASTM D2624 (conductivité / conductivity)")
    own_test.locator("td").nth(2).locator("input").fill("50")
    own_test.locator("td").nth(4).locator("input").fill("210")
    own_test.locator("td").nth(4).locator("input").dispatch_event("change")
    i.wait_for_timeout(1200)
    verdicts = [o.strip() for o in tests.locator("output").all_inner_texts() if o.strip()]
    count = fill_section(i, "Conclusion").locator("output").first.inner_text().strip()
    methods = i.locator('#fillform datalist option').count()
    record(H, "Certificat de qualité : le laboratoire saisit ses limites et ses résultats, ajoute son propre essai et choisit la méthode dans une liste ; la conformité de chaque essai est calculée", "INS",
           "conforme / hors limites / conforme ; un essai hors limites compté ; liste de méthodes proposée",
           verdicts[:3] == ["conforme / within limits", "hors limites / outside limits", "conforme / within limits"] and count == "1" and methods >= 20,
           f"{verdicts} — hors limites : {count} — {methods} méthodes", i, "110-essais-laboratoire")
    fill_section(i, "Conclusion").locator("select").first.select_option("OFF")
    out = post_form(i, "#fillform", button=("do", "submit_sign"))
    ins.goto("/escales/1/?tab=documents")
    listed = i.locator('tr:has-text("Certificat de qualité")').first.inner_text() if i.locator('tr:has-text("Certificat de qualité")').count() else ""
    record(H, "Dépôt et signature du certificat adapté par le laboratoire", "INS", "déposé, signé par le laboratoire, listé dans les documents de l'escale",
           "success" in out and "Surveyor" in listed, (out[:140] + " — " + listed[:140]).replace("\n", " "), i, "110-certificat-depose")

    # ---------------------------------------------------------------- the letter of protest
    letter = "/escales/1/formulaires/PROTEST/remplir/"
    age.goto(letter)
    if a.locator('button[name="do"][value="discard"]').count():
        a.locator('button[name="do"][value="discard"]').click()
        a.wait_for_load_state("load")
        age.goto(letter)
    presets = [o.get_attribute("value") for o in a.locator("#model option").all()]
    a.select_option("#model", "preset:STOPPAGES")
    a.locator('button[name="do"][value="model:use"]').click()
    a.wait_for_load_state("load")
    facts = fill_section(a, "Faits constatés")
    fact_values = [x.input_value() for x in facts.locator("tbody tr").first.locator("input").all()]
    subject = a.locator('input[list][value*="Arrêt des opérations"]').count()
    record(H, "Lettre de protestation : la version prête « Arrêts des opérations » reprend du registre l'objet, les arrêts avec leur heure, leur cause et leur durée, et un paragraphe de synthèse", "AGE",
           "quatre versions prêtes ; objet renseigné ; un fait par arrêt du registre, daté",
           sum(1 for v in presets if v and v.startswith("preset:")) == 4 and subject == 1 and len(fact_values) == 3 and all(fact_values) and "INTERRUPTION_START" in fact_values[2],
           f"{presets} — {fact_values}"[:400], a, "110-protestation-version-prete")
    who = fill_section(a, "Expéditeur et destinataire")
    recipient = who.locator("select").first
    terminal = next(o.get_attribute("value") for o in recipient.locator("option").all() if (o.get_attribute("value") or "").startswith("TER:"))
    recipient.select_option(terminal)
    who.locator("textarea").first.fill("Agence maritime (démo) — agent du navire")
    reserve = fill_section(a, "Réserves")
    reserve.locator("textarea").nth(0).fill(f"Tous droits réservés, y compris au titre des surestaries (E2E {stamp}).")
    reserve.locator("textarea").nth(1).fill(f"All rights reserved, demurrage included (E2E {stamp}).")
    a.locator('details:has(#model_name)').evaluate("d => { d.open = true }")
    a.fill("#model_name", f"Protestation maison {stamp}")
    a.check('input[name="model_usual"]')
    a.locator('button[name="do"][value="model:keep"]').click()
    a.wait_for_load_state("load")
    kept = flash_text(a)
    record(H, "L'agence garde sa rédaction comme modèle habituel de son organisation", "AGE", "modèle gardé, proposé dans la liste",
           "success" in kept and a.locator(f'#model option:has-text("Protestation maison {stamp}")').count() == 1, kept[:200], a, "110-modele-garde")
    signers = a.locator('section.section:has(> h2:text-is("Signatures")) p.small').first.inner_text()
    out = post_form(a, "#fillform", button=("do", "submit_sign"))
    record(H, "Dépôt de la lettre : le bloc de signatures suit le destinataire choisi parmi les parties de l'escale (l'expéditeur, puis le terminal)", "AGE",
           "AGE expéditeur, TER destinataire ; déposée et signée par l'agence, en attente du terminal", "AGE" in signers and "TER" in signers and "success" in out, f"{signers} — {out[:120]}".replace("\n", " "), a, "110-protestation-deposee")
    ter.goto("/escales/1/?tab=documents")
    row = t.locator('tr:has-text("Lettre de protestation"):has(details.action summary:has-text("Signer"))').first
    found = row.count() == 1
    if found:
        row.locator("details.action").first.evaluate("d => { d.open = true }")
        row.locator('textarea[name="reservation"]').fill(f"Reçu sous réserve : la pompe était disponible à 03:00 (E2E {stamp}).")
        row.locator('form[action$="/action/document_sign/"] button.btn:not([type=button])').click()
        t.wait_for_load_state("load")
    told = flash_text(t)
    ter.goto("/escales/1/?tab=documents")
    shown = t.locator("main").inner_text()
    record(H, "Le terminal accuse réception en signant « sous réserve » : sa réserve est enregistrée avec sa signature et lue par tous les lecteurs du document", "TER",
           "message « signé sous réserve » ; la réserve affichée sous la signature", found and "sous réserve" in told and f"la pompe était disponible à 03:00 (E2E {stamp})" in shown,
           told[:160] or "ligne à signer introuvable", t, "110-signature-sous-reserve")
    age.goto("/escales/2/formulaires/PROTEST/remplir/")
    started = a.locator(".callhead").inner_text()
    wording = fill_section(a, "Réserves").locator("textarea").first.input_value() if a.locator("#fillform").count() else ""
    record(H, "Sur une autre escale, la lettre de l'agence part de son modèle habituel : sa rédaction est là, les valeurs du registre sont celles de cette escale", "AGE",
           "« part de votre modèle habituel » ; la réserve de l'agence ; le navire de l'escale 2",
           "modèle habituel" in started and f"(E2E {stamp})" in wording and "MT ATLANTIC DEMO" not in fill_section(a, "Expéditeur et destinataire").inner_html(),
           f"{started[-160:]} — {wording[:80]}".replace("\n", " "), a, "110-modele-habituel")

    # ---------------------------------------------------------------- the rule of the port
    d = dirs.page
    dirs.goto("/admin/registry/formpolicy/add/")
    form_ok = d.locator("#formpolicy_form").count() == 1
    if form_ok:
        d.select_option('#formpolicy_form select[name="form_code"]', "TIME_SHEET")
        d.select_option('#formpolicy_form select[name="role"]', "TER")
        for name in ("allow_amend", "allow_rows"):
            d.uncheck(f'#formpolicy_form input[name="{name}"]')
        d.fill('#formpolicy_form input[name="note"]', f"E2E {stamp}")
        d.locator('#formpolicy_form input[name="_save"]').click()
        d.wait_for_load_state("load")
    saved = d.locator(".messagelist .success, ul.messagelist li.success").count() >= 1
    ter.goto(sheet)
    page_ter = t.locator("#fillform").inner_text()
    locked = t.locator("#fillform .lockedvalue").count()
    age.goto(sheet)
    page_age = a.locator("#fillform").inner_text()
    record(H, "Règle du port par formulaire et par rôle : le terminal ne corrige plus le registre ni n'ajoute de lignes au time sheet (valeurs du registre en lecture) ; l'agence garde toutes ses habilitations", "DIR / TER / AGE",
           "règle enregistrée dans l'administration ; boutons absents pour le terminal, présents pour l'agence",
           form_ok and saved and "Ajouter des lignes" not in page_ter and "Corriger des valeurs du registre" not in page_ter and locked > 5 and "Ajouter une rubrique" in page_ter
           and "Ajouter des lignes" in page_age and "Corriger des valeurs du registre" in page_age,
           f"règle : {saved} — terminal : {locked} valeurs verrouillées, lignes {'Ajouter des lignes' in page_ter} — agence : lignes {'Ajouter des lignes' in page_age}", t, "110-regle-du-port")
    # the rule of the test is removed: the demonstration keeps every ability open
    dirs.goto("/admin/registry/formpolicy/")
    link = d.locator('#result_list a:has-text("TIME_SHEET")').first
    if link.count():
        link.click()
        d.wait_for_load_state("load")
        for name in ("allow_amend", "allow_rows"):
            d.check(f'#formpolicy_form input[name="{name}"]')
        d.locator('#formpolicy_form input[name="_save"]').click()
        d.wait_for_load_state("load")
    ter.goto(sheet)
    record(H, "La règle rouverte par le port, le terminal retrouve ses habilitations", "DIR / TER", "bouton « Ajouter des lignes » de retour", "Ajouter des lignes" in t.locator("#fillform").inner_text(),
           t.locator("section.fillown").inner_text()[:160].replace("\n", " "), t, "110-regle-rouverte")
    i_small = Session(browser, "phone110", width=390)
    p = i_small.page
    p.goto(BASE + "/compte/connexion/")
    p.fill("#id_username", "ter.tglfw@demo.fluxaa.test")
    p.fill("#id_password", PW)
    p.click("button.btn")
    p.wait_for_load_state("load")
    if "/compte/mfa/verifier/" in p.url and SECRETS.get("ter.tglfw@demo.fluxaa.test"):
        p.fill("#code", pyotp.TOTP(SECRETS["ter.tglfw@demo.fluxaa.test"]).now())
        p.click("button.btn")
        p.wait_for_load_state("load")
    p.goto(BASE + log)
    overflow = p.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    record(H, "Sur un téléphone (390 px), la page d'un formulaire à treize colonnes se lit sans déborder de l'écran : le tableau défile dans son cadre", "TER",
           "pas de débordement horizontal de la page", overflow <= 2 and p.locator("#fillform .tablewrap").count() >= 1, f"débordement : {overflow}px", p, "110-telephone")
    i_small.close()

    # ---------------------------------------------------------------- the validity of the announcement in the bill
    H = "1.10 — Facturation : la validité de l'annonce"
    age.goto("/finances/bareme/")
    tariff_text = a.locator("#tariff-list").inner_text()
    record(H, "Le barème du port porte des lignes assises sur la validité de l'annonce : par jour de validité, et par jour au-delà", "AGE",
           "« Par jour de validité de l'annonce » et « Par jour au-delà de la validité de l'annonce »",
           "Par jour de validité de l'annonce" in tariff_text and "Par jour au-delà de la validité de l'annonce" in tariff_text, tariff_text[tariff_text.find("Redevance d'annonce"):][:200].replace("\n", " "), a, "110-bareme-validite")
    age.goto("/escales/1/proforma/")
    text = a.locator("main").inner_text()
    record(H, "Pro forma des droits de port : la validité fixée à l'annonce est une assiette — les jours réservés sont dus que l'escale se clôture avant leur terme ou non", "AGE",
           "« Validité de l'annonce (jours) » dans les faits de l'escale ; ligne « Redevance d'annonce » lue « n jour(s) de validité »",
           "Validité de l'annonce (jours)" in text and "Redevance d'annonce" in text and "jour(s) de validité" in text, text[text.find("Redevance d'annonce"):][:200].replace("\n", " "), a, "110-proforma-validite")
    cap.goto("/rapports/facturation/")
    report = cap.page.locator("main").inner_text()
    api = cap.page.request.get(BASE + "/rapports/facturation/?format=csv")
    record(H, "Faits de facturation des escales : la validité annoncée, son terme et le dépassement figurent par escale, à l'écran et à l'export", "CAP",
           "colonnes « Validité de l'annonce (jours) », « Valable jusqu'au », « Au-delà de la validité (h) » ; note de lecture",
           "Validité de l'annonce (jours)" in report and "Au-delà de la validité (h)" in report and "le port facture sur cette durée" in report and api.status == 200,
           report[report.find("Validité de l'annonce"):][:160].replace("\n", " ") + f" — export {api.status}", cap.page, "110-faits-de-facturation")

    # ---------------------------------------------------------------- the occupation plan
    H = "1.10 — Plan d'occupation"
    cap.goto("/escales/port/occupation/")
    c = cap.page
    start, end = c.input_value("#start"), c.input_value("#end")
    first = NOW.replace(day=1)
    after_next = (first + dt.timedelta(days=62)).replace(day=1) - dt.timedelta(days=1)
    record(H, "Le plan d'occupation s'ouvre sur le mois en cours et le suivant : en fin de mois, les arrivées de la semaine prochaine y figurent", "CAP",
           f"du {first:%Y-%m-%d} au {after_next:%Y-%m-%d}", start == f"{first:%Y-%m-%d}" and end == f"{after_next:%Y-%m-%d}", f"du {start} au {end}", c, "110-plan-occupation")


# ----------------------------------------------------------------------------------------------- version 1.11
CONTRAST = """() => {
  // Every text of the page against what is drawn behind it (its own ground and its ancestors', composited): WCAG 2
  // ratio, 4.5 for text, 3 for large text. Grounds that are drawings (hatches, gradients) are left to the hand.
  const parse = c => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(',').map(parseFloat); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const over = (top, under) => ({r: top.r * top.a + under.r * (1 - top.a), g: top.g * top.a + under.g * (1 - top.a), b: top.b * top.a + under.b * (1 - top.a), a: 1});
  const ground = el => { const layers = []; let drawn = false;
    for (let node = el; node && node.nodeType === 1; node = node.parentElement) { const s = getComputedStyle(node);
      if (s.backgroundImage !== 'none') drawn = true; const c = parse(s.backgroundColor); if (c && c.a > 0) { layers.push(c); if (c.a === 1) break; } }
    let base = {r: 255, g: 255, b: 255, a: 1}; for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i], base); return [base, drawn]; };
  const low = []; let read = 0; const seen = new Set(); const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) { const node = walker.currentNode; if (!node.nodeValue.trim()) continue; const el = node.parentElement; if (!el || seen.has(el)) continue; seen.add(el);
    const s = getComputedStyle(el), box = el.getBoundingClientRect(), size = parseFloat(s.fontSize);
    if (box.width < 2 || box.height < 2 || s.visibility === 'hidden' || size === 0) continue;
    if (el.closest('.sr-only, .skip, [hidden], svg, select, :disabled, script, style, noscript')) continue;
    let alpha = 1; for (let a = el; a && a.nodeType === 1; a = a.parentElement) alpha *= parseFloat(getComputedStyle(a).opacity);
    if (alpha === 0) continue; const [bg, drawn] = ground(el); if (drawn) continue;
    const ink = parse(s.color); if (!ink) continue; const fg = over({r: ink.r, g: ink.g, b: ink.b, a: ink.a * alpha}, bg);
    const a = lum(fg), b = lum(bg), ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const large = size >= 24 || (size >= 18.66 && parseInt(s.fontWeight) >= 700); read++;
    if (ratio < (large ? 3 : 4.5) - 0.005) low.push(ratio.toFixed(2) + ' ' + el.tagName.toLowerCase() + '.' + (typeof el.className === 'string' ? el.className.trim().replace(/\\s+/g, '.') : '') + ' « ' + node.nodeValue.trim().slice(0, 24) + ' »'); }
  return [read, low.length, low.slice(0, 8)]; }"""

BARS = """() => {
  // The bars of the 72-hour plan, lane by lane: two bars of a lane that cover each other, and a name written beside a
  // bar that runs over another bar.
  const hit = (a, b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
  let bars = 0, lanes = 0, clash = 0, notes = 0, rows = 0;
  for (const lane of document.querySelectorAll('.plan .plan-lane')) { rows++;
    const here = [...lane.querySelectorAll('.plan-bar')].map(e => e.getBoundingClientRect()); bars += here.length;
    lanes += new Set(here.map(r => Math.round(r.top))).size;
    for (let i = 0; i < here.length; i++) for (let j = i + 1; j < here.length; j++) if (hit(here[i], here[j])) clash++;
    for (const note of lane.querySelectorAll('.plan-note')) { const r = note.getBoundingClientRect(); if (r.width) notes++; if (here.some(b => hit(r, b))) clash++; } }
  const live = document.querySelector('.plan .plan-bar.op .plan-fill'), now = document.querySelector('.plan .plan-now');
  const gap = live && now ? Math.round(Math.abs(live.getBoundingClientRect().right - now.getBoundingClientRect().left)) : null;
  return {rows, bars, lanes, clash, notes, gap}; }"""


def version_111(browser, sessions):
    """What the version 1.11 changes, through the screens: the two themes kept on the device, the menu as a column, a
    rail or a folded bar according to the width, the situation of the port and the head of a call on a dark panel, the
    hold points as one line, the colours measured against their grounds in both themes, and paper printed light."""
    def session(key, email):
        if key not in sessions:
            sessions[key] = login(browser, email)
        return sessions[key]

    def theme(page):
        return page.locator("html").get_attribute("data-theme")

    def colour(page, selector, prop="backgroundColor"):
        return page.locator(selector).first.evaluate(f"e => getComputedStyle(e).{prop}")

    who = "cap.tglfw@demo.fluxaa.test"

    # ---------------------------------------------------------------- the two themes
    H = "1.11 — Thèmes clair et sombre"
    public = Session(browser, "public111", 1440)
    p = public.page
    public.goto("/compte/connexion/")
    before, light_panel, cta = theme(p), colour(p, ".entry-panel"), colour(p, "button.btn.cta")
    p.locator("form.themeswitch button[value='dark']").click()
    p.wait_for_load_state("load")
    dark_panel, chart = colour(p, ".entry-panel"), colour(p, ".entry-chart")
    cookie = next((c for c in public.ctx.cookies() if c["name"] == "fluxaa_theme"), {})
    record(H, "Page de connexion : le thème se choisit sans compte, la page revient dans le thème choisi ; la carte de la rade porte la marque et sa devise", "public",
           "clair par défaut ; « Sombre » → page sombre, même adresse ; cookie fluxaa_theme HttpOnly ; bouton principal rouge ; « Keeping Africa Moving »",
           before == "light" and theme(p) == "dark" and p.url.endswith("/compte/connexion/") and light_panel == "rgb(255, 255, 255)" and dark_panel == "rgb(32, 32, 32)"
           and cta == "rgb(141, 1, 4)" and cookie.get("value") == "dark" and cookie.get("httpOnly") is True and "Keeping Africa Moving" in p.locator(".entry-chart").inner_text(),
           f"{before} → {theme(p)} ; panneau {light_panel} → {dark_panel} ; carte {chart} ; bouton {cta} ; cookie {cookie.get('value')} httpOnly={cookie.get('httpOnly')} sameSite={cookie.get('sameSite')}", p, "111-connexion-sombre")
    public.close()

    dark = login(browser, who, 1680)  # a second device of the same person: it chooses dark, the first one stays light
    d = dark.page
    dark.goto("/escales/")
    d.locator("header.topbar form.themeswitch button[value='dark']").click()
    d.wait_for_load_state("load")
    cap = session("cap", who)
    cap.goto("/escales/?scope=all&q=DEMO")
    record(H, "Le thème est celui de l'appareil, pas du compte : le même compte est sombre sur un appareil et clair sur l'autre ; le choix ramène à la page d'où il est fait", "CAP",
           "appareil 2 : sombre, resté sur /escales/ ; appareil 1 : clair", theme(d) == "dark" and d.url.endswith("/escales/") and theme(cap.page) == "light",
           f"appareil 2 : {theme(d)} sur {d.url.replace(BASE, '')} — appareil 1 : {theme(cap.page)}", d, "111-theme-appareil")

    audits = []
    for name, sess, paths in (("clair", cap, ["/", "/escales/1/", "/escales/1/?tab=taches", "/escales/", "/port/planification/", "/rapports/", "/securite/", "/notifications/"]),
                              ("sombre", dark, ["/", "/escales/1/", "/escales/1/?tab=taches", "/escales/", "/port/planification/", "/rapports/", "/securite/", "/notifications/"])):
        read, low, worst = 0, 0, []
        for path in paths:
            sess.goto(path)
            n, bad, sample = sess.page.evaluate(CONTRAST)
            read, low = read + n, low + bad
            worst += [f"{path} {s}" for s in sample[:3]]
        audits.append((name, read, low, worst))
    dark.goto("/")
    record(H, "Contrastes mesurés dans le navigateur, thème clair puis sombre : chaque texte de huit écrans contre le fond réellement dessiné derrière lui", "CAP",
           "aucun texte sous 4,5:1 (3:1 pour un grand texte) dans les deux thèmes",
           all(low == 0 and read > 800 for _n, read, low, _w in audits),
           " ; ".join(f"{name} : {read} textes lus, {low} sous le seuil{(' — ' + ' | '.join(worst[:4])) if low else ''}" for name, read, low, worst in audits), d, "111-contrastes-sombre")

    d.emulate_media(media="print")
    dark.goto("/escales/1/")
    printed = d.evaluate("""() => { const c = s => { const e = document.querySelector(s); return e ? getComputedStyle(e) : null; };
        return [c('body').backgroundColor, c('.vessel').color, c('header.topbar').display, c('.callhead').backgroundColor, c('.ref').color,
                [...document.querySelectorAll('.plan-strip')].map(e => getComputedStyle(e).borderTopWidth).join(' ')]; }""")
    record(H, "Un dossier d'escale imprimé depuis le thème sombre sort en clair : papier blanc, texte sombre, ni menu ni panneau sombre", "CAP",
           "fond blanc, nom du navire et référence sombres, menu masqué ; pas de cadre autour d'un encadré dont les boutons ne s'impriment pas",
           printed[0] == "rgb(255, 255, 255)" and printed[1] == "rgb(29, 29, 29)" and printed[2] == "none" and printed[3] == "rgb(255, 255, 255)" and printed[4] == "rgb(29, 29, 29)"
           and bool(printed[5]) and set(printed[5].split()) == {"0px"},
           f"page {printed[0]} ; navire {printed[1]} ; menu {printed[2]} ; tête {printed[3]} ; référence {printed[4]} ; cadres des encadrés de planification : {printed[5] or '—'}", d, "111-impression")  # the capture is the printed page
    d.emulate_media(media="screen")

    # ---------------------------------------------------------------- column, rail, folded bar
    H = "1.11 — Menu : colonne, rail d'icônes, barre repliée"
    dark.goto("/port/planification/")
    box = d.locator("header.topbar").bounding_box()
    labels = d.locator("nav.mainnav > a").first.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
    opened = d.locator("details.navgroup.current[open] .navmenu a[aria-current='page']").inner_text() if d.locator("details.navgroup.current[open] .navmenu a[aria-current='page']").count() else ""
    chip = d.locator(".toolbar .userchip").inner_text().replace("\n", " ") if d.locator(".toolbar .userchip").count() else ""
    record(H, "Écran large (1 680 px) : le menu est une colonne — marque, port, entrées, groupe de la page ouvert, langue, thème, déconnexion ; la page porte la cloche et la personne", "CAP",
           "colonne de 264 px ; libellés lisibles ; groupe « Port » ouvert sur « Plan des postes » ; nom, organisation et rôle dans la barre de page",
           box is not None and round(box["width"]) == 264 and labels >= 13 and "Plan des postes" in opened and "Officier de port" in chip and "CAP" in chip
           and d.locator(".toolbar .toolbell").is_visible() and d.locator("header.topbar .portcard").is_visible(),
           f"colonne {box['width'] if box else '—'} px ; libellés {labels} px ; ouvert : {opened} ; barre de page : {chip[:60]}", d, "111-colonne")
    dark.close()

    c = cap.page  # 1 366 px: the rail
    cap.goto("/escales/1/?tab=jalons")
    first = c.locator("nav.mainnav > a").first

    def column():  # the width of the column and the size of its first label, as drawn now
        return round(c.locator("header.topbar").bounding_box()["width"]), first.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")

    rail, hidden = column()
    named = first.inner_text().strip() or first.text_content().strip()
    fits = c.evaluate("() => [...document.querySelectorAll('main .tablewrap')].map(w => w.scrollWidth - w.clientWidth)")
    # The column waits an eighth of a second before it opens and before it closes. Slowed ten times, that wait is long
    # enough to be measured: nothing may change while the opening waits, and the labels must stay while the closing waits.
    slow = c.context.new_cdp_session(c)
    slow.send("Animation.enable")
    slow.send("Animation.setPlaybackRate", {"playbackRate": 0.1})
    c.locator("header.topbar nav.mainnav").hover()
    c.wait_for_timeout(400)
    waiting = column()
    slow.send("Animation.setPlaybackRate", {"playbackRate": 1})
    c.wait_for_timeout(700)
    opened = column()
    signout = c.locator("header.topbar .right .linkbtn").inner_text().strip()
    slow.send("Animation.setPlaybackRate", {"playbackRate": 0.1})
    c.mouse.move(900, 500)
    c.wait_for_timeout(400)
    leaving = column()
    slow.send("Animation.setPlaybackRate", {"playbackRate": 1})
    c.wait_for_timeout(700)
    closed = column()
    slow.detach()
    c.keyboard.press("Tab")
    c.keyboard.press("Tab")
    c.wait_for_timeout(600)
    by_keyboard = column()
    record(H, "Écran d'ordinateur portable (1 366 px) : la colonne se replie en rail d'icônes, s'ouvre sous le pointeur et au clavier ; ses libellés suivent sa largeur ; les tableaux de l'escale ne défilent pas de côté", "CAP",
           "rail de 76 px, libellés gardés pour les lecteurs d'écran ; rien ne change pendant l'attente de l'ouverture ; 264 px et libellés lisibles au survol et au clavier ; libellés gardés pendant l'attente de la fermeture ; aucun tableau plus large que son cadre",
           rail == 76 and hidden == 0 and bool(named) and waiting == (76, 0) and opened[0] == 264 and opened[1] >= 13 and "connecter" in signout
           and leaving[0] == 264 and leaving[1] >= 13 and closed == (76, 0) and by_keyboard[0] == 264 and by_keyboard[1] >= 13 and all(over <= 2 for over in fits),
           f"rail {rail} px, libellé « {named} » à {hidden:g} px ; attente de l'ouverture : {waiting[0]} px, {waiting[1]:g} px ; survol : {opened[0]} px, {opened[1]:g} px (« {signout} ») ; "
           f"attente de la fermeture : {leaving[0]} px, {leaving[1]:g} px ; refermé : {closed[0]} px, {closed[1]:g} px ; clavier : {by_keyboard[0]} px, {by_keyboard[1]:g} px ; tableaux hors cadre : {fits}",
           c, "111-rail")  # the capture is the rail opened by the keyboard
    c.mouse.click(900, 500)

    phone = login(browser, who, width=390)
    pp = phone.page
    phone.goto("/")
    pp.locator(".menu-btn").click()
    switch = pp.locator("header.topbar form.themeswitch").is_visible() and pp.locator("header.topbar .portcard").is_visible()
    wide = pp.evaluate("document.documentElement.scrollWidth")
    phone.goto("/escales/1/terrain/")
    pp.wait_for_timeout(2500)  # the first synchronisation of the field app: the capture shows it loaded
    field = pp.evaluate("() => [getComputedStyle(document.querySelector('.fieldhead')).backgroundColor, document.documentElement.scrollWidth]")
    record(H, "Téléphone (390 px) : la barre repliée garde le port, la langue et le thème ; le tableau de bord et l'appli terrain tiennent dans l'écran, tête sombre comprise", "CAP (390 px)",
           "menu ouvert : thème et port visibles ; aucune page plus large que l'écran ; tête de l'appli terrain sombre",
           switch and wide <= 392 and field[1] <= 392 and field[0] == "rgb(28, 28, 28)", f"thème et port visibles : {switch} ; tableau de bord {wide} px ; appli terrain {field[1]} px, tête {field[0]}", pp, "111-telephone")
    phone.close()

    # ---------------------------------------------------------------- dashboard
    H = "1.11 — Tableau de bord"
    cap.goto("/")
    hero = colour(c, "section.hero")
    counters = [int(x) for x in c.locator(".statrow .stat b").all_inner_texts()]
    listed = {key: c.locator(f"section[aria-labelledby='g-{key}'] .tally").inner_text().strip() if c.locator(f"section[aria-labelledby='g-{key}']").count() else None
              for key in ("expected", "roads", "alongside", "departed")}
    agree = all(listed[key] is None and counters[i] == 0 or listed[key] == str(counters[i]) for i, key in enumerate(("expected", "roads", "alongside", "departed")) if not (key == "alongside" and listed[key] is None))
    clock = c.locator(".nowbox time").inner_text().strip()
    record(H, "La situation du port sur un panneau sombre, dans le thème clair : heure du port, quatre compteurs qui disent les mêmes nombres que les listes", "CAP",
           "panneau sombre ; quatre compteurs ; chaque liste affichée porte le nombre de son compteur ; un groupe vide n'est pas listé",
           hero == "rgb(28, 28, 28)" and len(counters) == 4 and agree and re.match(r"^\d\d:\d\d$", clock) is not None and c.locator(".statrow .stat span").count() == 4,
           f"panneau {hero} ; heure {clock} ; compteurs {counters} ; listes {listed}", c, "111-tableau-de-bord")
    plan = c.evaluate(BARS)
    record(H, "Plan des postes sur 72 heures : aucune barre n'en recouvre une autre — deux escales au même poste sont sur deux lignes — et un nom écrit à côté d'une barre ne passe sur aucune", "CAP",
           "aucun recouvrement ; un transfert en cours est plein jusqu'au trait « maintenant »",
           plan["bars"] > 0 and plan["clash"] == 0 and (plan["gap"] is None or plan["gap"] <= 3),
           f"{plan['rows']} postes, {plan['bars']} barres sur {plan['lanes']} lignes, {plan['notes']} nom(s) à côté, recouvrements : {plan['clash']} ; écart entre le plein et « maintenant » : {plan['gap'] if plan['gap'] is not None else 'pas de transfert en cours'} px", c, "111-plan-lignes")
    rows = c.locator("ul.rows.tasks > li")
    late_rows, late_marks = c.locator("ul.rows.tasks .when span.overdue").count(), c.locator("ul.rows.tasks .urg.overdue").count()
    late_chip = c.locator("#mytasks .chip.late").inner_text().strip() if c.locator("#mytasks .chip.late").count() else "0"
    c.evaluate("() => htmx.ajax('GET', '/', {target: '#board', swap: 'innerHTML'})")
    c.wait_for_timeout(1500)
    record(H, "Vos prochaines tâches : douze au plus, le retard dit en clair et compté ; le rafraîchissement de la minute garde le panneau", "CAP",
           "au plus 12 lignes ; autant de triangles que de retards ; le nombre annoncé est celui des lignes en retard ; panneau présent après rafraîchissement",
           0 < rows.count() <= 12 and late_rows == late_marks and (late_chip.split(" ")[0] == str(late_rows) or late_rows == 0 and late_chip == "0") and c.locator("#board section.hero .plan").count() == 1,
           f"{rows.count()} tâches ; {late_rows} en retard, {late_marks} triangle(s), pastille « {late_chip} » ; panneau après rafraîchissement : {c.locator('#board section.hero .plan').count()}", c, "111-taches")

    # ---------------------------------------------------------------- the call
    H = "1.11 — Dossier d'escale"
    cap.goto("/escales/1/")
    head = c.locator(".callhead")
    facts = [x.strip() for x in head.locator("dl.callfacts dt").all_inner_texts()]
    hours = [x.strip() for x in head.locator("dl.anchors dt").all_inner_texts()]
    record(H, "La tête de l'escale est un panneau sombre qui porte l'essentiel ; les onglets et les alertes de la planification et de la conformité la suivent", "CAP",
           "panneau sombre ; référence, navire, statut ; poste, cargaison, validité ; six heures ; onglets hors de la tête",
           colour(c, ".callhead") == "rgb(28, 28, 28)" and head.locator(".ref").count() == 1 and head.locator("h1.vessel").count() == 1 and head.locator(".chip.status").count() == 1
           and "Poste" in facts and "Cargaison" in facts and len(hours) == 6 and head.locator("nav.tabs").count() == 0 and c.locator("nav.tabs a").count() >= 9,
           f"tête {colour(c, '.callhead')} ; faits {facts} ; heures {hours} ; onglets {c.locator('nav.tabs a').count()}", c, "111-tete-escale")
    gates = c.locator("ol.gates li")
    held = [x.strip() for x in c.locator("ol.gates li.hold b").all_inner_texts()]
    explained = [x.strip() for x in c.locator("ul.blocked h3").all_inner_texts()]
    given, lights = c.locator(".lights .light-given").count(), c.locator(".lights .light").count()
    count = c.locator("#green-title .chip").inner_text().strip() if c.locator("#green-title .chip").count() else ""
    record(H, "Aperçu : les points d'arrêt sur une ligne, dans l'ordre de l'escale ; ce qui bloque chacun est écrit dessous ; les feux verts sont comptés", "CAP",
           "huit portes ; une explication par porte bloquée, dans le même ordre ; « n sur m donnés » égal aux voyants verts",
           gates.count() == 8 and held == explained and (lights == 0 or count.startswith(f"{given} sur {lights}")),
           f"{gates.count()} portes dont {len(held)} bloquée(s) : {held} ; expliquées : {explained} ; feux verts « {count} » ({given}/{lights})", c, "111-points-d-arret")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-proxy-server"])
        sessions = {}
        if not (OPTS.only_19 or OPTS.only_110 or OPTS.only_111):
            try:
                call_id, sessions = scenario(browser)
            except Exception:  # noqa: BLE001
                record("Escale de bout en bout", "Interruption du scénario", "—", "scénario complet", False, traceback.format_exc()[-600:], None)
                sessions = {}
        try:
            if (sessions or OPTS.only_19) and not (OPTS.only_110 or OPTS.only_111):
                version_19(browser, sessions)
        except Exception:  # noqa: BLE001
            record("Version 1.9", "Interruption de la section 1.9", "—", "section complète", False, traceback.format_exc()[-900:], None)
        try:
            if (sessions or OPTS.only_110) and not OPTS.only_111:
                version_110(browser, sessions)
        except Exception:  # noqa: BLE001
            record("Version 1.10", "Interruption de la section 1.10", "—", "section complète", False, traceback.format_exc()[-900:], None)
        try:
            if (sessions or OPTS.only_111) and not (OPTS.only_19 or OPTS.only_110):
                version_111(browser, sessions)
        except Exception:  # noqa: BLE001
            record("Version 1.11", "Interruption de la section 1.11", "—", "section complète", False, traceback.format_exc()[-900:], None)
        try:
            if sessions and not (OPTS.only_19 or OPTS.only_110 or OPTS.only_111):
                crawl(browser, sessions)
        except Exception:  # noqa: BLE001
            record("Parcours des écrans", "Interruption du parcours", "—", "parcours complet", False, traceback.format_exc()[-600:], None)
        browser.close()
    (HERE / "results.json").write_text(json.dumps(RESULTS, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for r in RESULTS if r["status"] == "OK")
    ko = sum(1 for r in RESULTS if r["status"] == "KO")
    print(f"\n{ok} OK, {ko} KO, {len(RESULTS) - ok - ko} non vérifiée(s) sur {len(RESULTS)} — {HERE / 'results.json'}")
    sys.exit(1 if ko else 0)


if __name__ == "__main__":
    main()
