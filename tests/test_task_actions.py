"""Every role has its hand on its tasks (v1.8): the role that carries a task out finds how, in the task's row; a role
that takes part without carrying it out is told who does and countersigns (or contests) it once done; a button never
offers an act the service would refuse. The catalogue itself is checked: every task of every template has a way to
be completed by the role it is assigned to."""
from __future__ import annotations

import re

import pytest

from apps.registry import catalog
from apps.registry.models import Dispute, DocumentType, MilestoneType, RequestType, Task
from apps.registry.services import calls as call_svc
from apps.registry.services import forms as form_svc
from apps.registry.services.rights import roles_with

from .conftest import act, force_done, make_call
from .test_web import login


def declared(world, **kwargs):
    call = make_call(world, **kwargs)
    force_done(call, ["M0:02", "M0:03", "M0:05"])
    call_svc.declare_call(call, act(world, call, "AGE"))
    return call


def row(client, call, task) -> str:
    page = client.get(f"/escales/{call.pk}/?tab=taches").content.decode()
    match = re.search(rf'<tr id="t{task.pk}"[^>]*>(.*?)</tr>', page, re.S)  # the row also carries what the search bar reads (v1.9)
    assert match, f"task {task.code} not on the page"
    return match.group(1)


def task_of(call, ref) -> Task:
    template, number = ref.split(":")
    return Task.objects.get(call=call, template_code=template, number=number)


@pytest.mark.django_db
def test_a_co_role_is_told_who_carries_the_task_out_then_countersigns_it(world, client):
    call = declared(world)
    task = task_of(call, "M1:1.06")  # read the receiving tanks: the terminal, with the surveyor
    assert task.role == "TER" and task.co_roles == ["INS"] and task.nature == "R"
    login(client, world, "INS")
    html = row(client, call, task)
    assert "task_complete" not in html  # the service refuses a co-role's completion of an entry task: no button
    assert "Carried out by TER" in html and "you countersign" not in html  # who does it, without an explanation
    login(client, world, "TER")
    assert "task_complete" in row(client, call, task)
    assert client.post(f"/escales/{call.pk}/action/task_complete/", {"task_id": task.pk, "note": "Gauges read"}).status_code == 302
    task.refresh_from_db()
    assert task.status == "DONE" and task.completed_role == "TER"
    assert "task_countersign" not in row(client, call, task)  # the one who did it does not countersign it
    login(client, world, "INS")
    assert "task_countersign" in row(client, call, task)
    client.post(f"/escales/{call.pk}/action/task_countersign/", {"task_id": task.pk, "comment": "Witnessed", "contest": "0"})
    assert task.signatures.filter(role="INS", kind="COUNTERSIGNED").count() == 1
    html = row(client, call, task)
    assert "countersigned:" in html and "INS" in html and "task_countersign" not in html
    client.post(f"/escales/{call.pk}/action/task_countersign/", {"task_id": task.pk})
    assert task.signatures.filter(role="INS").count() == 1  # answered once


@pytest.mark.django_db
def test_a_co_role_contests_a_task_with_its_grounds(world, client):
    call = declared(world)
    task = task_of(call, "M1:1.06")
    login(client, world, "TER")
    client.post(f"/escales/{call.pk}/action/task_complete/", {"task_id": task.pk})
    login(client, world, "INS")
    client.post(f"/escales/{call.pk}/action/task_countersign/", {"task_id": task.pk, "contest": "1", "comment": "Tank 4 not read"})
    assert task.signatures.filter(role="INS", kind="CONTESTED").exists()
    assert Dispute.objects.filter(call=call, target_kind="TASK", target_id=task.pk).exists()
    assert "contested:" in row(client, call, task)


@pytest.mark.django_db
def test_a_document_task_shows_the_way_to_each_of_its_roles(world, client):
    call = declared(world, operations=("M2",))
    task = task_of(call, "M2:2.04")  # the cleanliness certificate: the surveyor, with the ship and the terminal
    login(client, world, "TER")
    html = row(client, call, task)
    assert "Provided by INS" in html
    assert "document_upload" not in html  # the terminal does not issue this certificate: no upload it could not make
    login(client, world, "INS")
    html = row(client, call, task)
    assert "/formulaires/CLEANLINESS_CERT/remplir/" in html and "document_upload" in html


@pytest.mark.django_db
def test_the_statement_of_facts_task_leads_to_its_generation(world, client):
    call = declared(world)
    task = task_of(call, "M0:36")
    login(client, world, "AGE")
    html = row(client, call, task)
    assert "#statement" in html and "document_upload" not in html  # generated from the registry, never uploaded
    login(client, world, "TER")
    assert "Provided by AGE" in row(client, call, task)


@pytest.mark.django_db
def test_the_marine_services_carry_out_their_orders(world, client):
    call = declared(world)
    task = task_of(call, "M0:18")
    login(client, world, "SVC")
    html = row(client, call, task)
    assert "no order to carry out yet" in html and "request_decide" not in html


@pytest.mark.django_db
def test_the_principal_gives_its_green_light(world, client):
    call = declared(world, green_lights=False)
    task = task_of(call, "M0:09d")
    login(client, world, "COM")
    html = row(client, call, task)
    assert "Give the green light" in html and "task_complete" not in html
    overview = client.get(f"/escales/{call.pk}/").content.decode()
    assert "feux-verts" in overview and f'value="{task.pk}"' in overview
    client.post(f"/escales/{call.pk}/action/task_complete/", {"task_id": task.pk, "back": "?tab=apercu"})
    task.refresh_from_db()
    assert task.status == "DONE"


@pytest.mark.django_db
def test_the_nor_is_acknowledged_by_countersigning_its_milestone(world, client):
    call = declared(world)
    task = task_of(call, "M0:24")  # NOR acknowledged by the terminal and the principal
    assert task.joint and task.milestone_codes == ["NOR_TENDERED"]
    for role in ("TER", "COM"):
        login(client, world, role)
        html = row(client, call, task)
        assert "task_sign" not in html and 'href="?tab=jalons"' in html


@pytest.mark.django_db
def test_a_party_that_is_no_co_role_is_not_promised_a_countersignature(world, client):
    call = declared(world)
    task = task_of(call, "M1:1.19")  # the letter of protest: any party at work may issue it, none countersigns it
    assert task.role == "ANY" and not task.co_roles
    for role in ("SVC", "COM"):
        login(client, world, role)
        html = row(client, call, task)
        assert "Provided by" in html and "countersign" not in html


@pytest.mark.django_db
def test_every_task_of_the_catalogue_can_be_completed_by_its_role(world):
    """For every task of every template, the role it is assigned to has the act that completes it: the document it
    may issue (by upload or by a form), the request it may file or decide or carry out — whose act completes this
    task —, the milestone recorded (by itself or by the role the milestone belongs to, whose recording completes
    the task), the signature of a joint task, or the confirmation the service accepts."""
    port = world.port
    dtypes = {d.code: d for d in DocumentType.objects.filter(port=port)}
    rtypes = {r.code: r for r in RequestType.objects.filter(port=port)}
    mtypes = {m.code: m for m in MilestoneType.objects.filter(port=port)}
    form_roles: dict[str, set] = {}
    for f in form_svc.FORMS.values():
        form_roles.setdefault(f.document_type, set()).update(f.roles)
    problems = []
    for tpl in catalog.TEMPLATES:
        for _section, t in tpl["tasks"]:
            ref, owner = f"{tpl['code']}:{t['number']}", t["role"]
            if t["auto_event"]:
                continue
            if t["joint"]:
                roles = [owner, *t["co_roles"]]
                if t["milestone_codes"]:  # completed by the countersignatures of its milestone, one per role
                    ms = [mtypes.get(c) for c in t["milestone_codes"]]
                    ok = all(ms) and all(any(r in (m.countersigner_roles or []) for m in ms) for r in roles)
                else:  # completed by the signature of each role: an owner or charterer never signs a task
                    ok = "COM" not in roles
                if not ok:
                    problems.append((ref, owner, t["title_en"][:60]))
                continue
            if t["document_type_code"]:
                d = dtypes.get(t["document_type_code"])
                issuers = set(d.issuer_roles or []) or roles_with("C", "document") if d else set()
                ok = d is not None and (owner == "ANY" or owner in issuers or owner in form_roles.get(d.code, set())
                                        or (d.code == "SOF" and owner == "AGE"))
                if d is not None and d.generated and owner not in form_roles.get(d.code, set()) and d.code != "SOF":
                    ok = False
            elif t["request_type_code"]:
                r = rtypes.get(t["request_type_code"])
                if r is None:
                    ok = False
                elif t["request_side"] == "decide":
                    ok = (owner in r.decision_roles and ref in r.decision_completes) or \
                         (owner == r.executor_role and ref in (r.execution_completes or []) + (r.decision_completes or []))
                else:
                    ok = owner in r.requester_roles and ref in r.submit_completes
            elif t["milestone_codes"]:
                ms = [mtypes.get(c) for c in t["milestone_codes"]]
                ok = all(ms) and any(ref in (m.completes_tasks or []) for m in ms) \
                    and any(m.emitter_role in (owner, "ORIGIN") for m in ms)  # the owner records it itself
            else:
                ok = t["nature"] in ("C", "R", "D") and (owner != "COM" or t["green_light"])
            if not ok:
                problems.append((ref, owner, t["title_en"][:60]))
    assert problems == []


@pytest.mark.django_db
def test_the_shorter_titles_reach_the_open_calls_and_spare_the_ports_own_wording(world):
    from importlib import import_module

    from django.apps import apps

    migration = import_module("apps.registry.migrations.0028_shorter_task_titles")
    long_title = "Clôturer l'escale — refusé si contestation ouverte non tracée"
    current, over = declared(world), declared(world)
    for call in (current, over):
        Task.objects.filter(pk=task_of(call, "M0:39").pk).update(title_fr=long_title)
    own = task_of(current, "M0:20")
    Task.objects.filter(pk=own.pk).update(title_fr="Arrivée à la bouée — corroboration AIS")
    type(over).objects.filter(pk=over.pk).update(status="CLOSED")
    migration.shorten(apps, None)
    assert task_of(current, "M0:39").title_fr == "Clôturer l'escale"
    assert task_of(over, "M0:39").title_fr == long_title  # a call that is over keeps what it was worked with
    own.refresh_from_db()
    assert own.title_fr == "Arrivée à la bouée — corroboration AIS"
