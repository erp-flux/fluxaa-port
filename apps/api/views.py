"""Public API v1 (CDC architecture orientation 5). Every rule is enforced by the services layer."""
from __future__ import annotations

from datetime import datetime

from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.ais import services as ais_svc
from apps.core.dates import parse_datetime
from apps.core.models import Berth, Organization
from apps.registry.models import (
    ACTIVE_STATUSES,
    Document,
    Measurement,
    Milestone,
    MilestoneType,
    PortCall,
    PumpingLogSheet,
    ServiceRequest,
    TankReading,
    Task,
    Thread,
    Vessel,
)
from apps.registry.services import board as board_svc
from apps.registry.services import calls as call_svc
from apps.registry.services import checklist as checklist_svc
from apps.registry.services import correspondence, disputes, exports, journal, preparation, reports, rights
from apps.registry.services import documents as doc_svc
from apps.registry.services import draughts as draught_svc
from apps.registry.services import forms as form_svc
from apps.registry.services import intake as intake_svc
from apps.registry.services import measurements as meas_svc
from apps.registry.services import milestones as ms_svc
from apps.registry.services import requests as req_svc
from apps.registry.services import stages as stage_svc
from apps.registry.services import tasks as task_svc
from apps.registry.services import vessels as vessel_svc
from apps.registry.services.access import call_and_actor
from apps.registry.services.context import port_actor
from apps.registry.services.errors import NotVisible, PermissionRefused, RuleViolation
from apps.registry.services.sync import process_batch

from . import representations as rep

JSON = OpenApiTypes.OBJECT


def when(value, field="datetime") -> datetime | None:
    if value in (None, ""):
        return None
    parsed = parse_datetime(value) if isinstance(value, str) else value
    if parsed is None:
        raise RuleViolation(f"Invalid date/time for '{field}' (ISO 8601 expected).")
    return parsed


def pk_of(value):
    """A posted identifier as an integer, or None when empty or not a number (no object matches, no server error)."""
    try:
        return int(str(value).strip()) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


class CallAPIView(APIView):
    permission_classes = [IsAuthenticated]
    # reading a call's records through the API is written to the access journal, as on screen (ENF-3.4)
    audit_kind = ""
    # the part of the file the view belongs to: a partial access reads and acts in its tabs only, a reading access
    # never acts (FLX-CDC-002 v1.5, EXG-R-04); "" = the overview, read by everyone with a role
    scope = ""

    def resolve(self, request, reference):
        call, actor = call_and_actor(request, reference)
        if self.scope:
            allowed = rights.allowed_tabs(actor, call)
            if allowed is not None and self.scope not in allowed:
                raise NotVisible()
        if request.method != "GET":
            rights.require_act(actor, call, self.scope or "apercu")
        if request.method == "GET" and self.audit_kind:
            journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                          object_kind=self.audit_kind, detail="api", request=request._request)
        return call, actor


# ============================================================================ identity & calls
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=JSON, summary="Current identity, organisation and roles")
    def get(self, request):
        user = request.user
        if getattr(user, "master", None) is not None:
            link = user.master
            return Response({"kind": "master" if link.is_master else "link", "name": link.master_name,
                             "organization": str(link.organization) if link.organization_id else None,
                             "call": link.call.reference, "link": link.pk, "roles": [link.role],
                             "expires_at": rep.dt(link.expires_at)})
        return Response({"kind": "user", "name": user.full_name, "email": user.email,
                         "organization": str(user.organization) if user.organization_id else None,
                         "port": user.port.code if user.port else None, "roles": sorted(user.role_set),
                         "mfa_enabled": user.mfa_enabled})


class CallListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="calls_list", responses=JSON, summary="Calls on which your organisation holds a role")
    def get(self, request):
        user = request.user
        if getattr(user, "master", None) is not None:
            return Response({"results": [rep.call_summary(user.master.call)]})
        qs = rights.call_queryset_for_user(user).select_related("vessel", "berth")
        if request.query_params.get("active") in ("1", "true"):
            qs = qs.filter(status__in=ACTIVE_STATUSES)
        if status := request.query_params.get("status"):
            qs = qs.filter(status=status)
        role_set = user.role_set
        results = [rep.call_summary(c) for c in qs.order_by("-eta")[:200] if c.status != "DRAFT" or "AGE" in role_set]
        return Response({"results": results})

    @extend_schema(request=JSON, responses=JSON, summary="Create a call (shipping agency only)")
    @transaction.atomic  # a refused creation registers nothing on the way (a new organisation, the other vessel's call)
    def post(self, request):
        data = request.data
        actor = port_actor(request.user)
        vessel = Vessel.objects.filter(port=actor.port, imo=str(data.get("vessel_imo", ""))).first()
        if vessel is None:
            raise RuleViolation("Unknown vessel: register it first (POST /api/v1/vessels/).")
        parties = []
        for item in data.get("parties", []):  # an open list: a registered organisation, or a new one by name
            if item.get("organization_id"):
                org = Organization.objects.filter(port=actor.port, pk=item.get("organization_id")).first()
                if org is None:
                    raise RuleViolation("Unknown organisation in parties.")
            else:
                org = call_svc.register_organization(actor, name=str(item.get("name", "")), role=str(item.get("role", "")),
                                                     kind=str(item.get("kind", "")), email=str(item.get("email", "")),
                                                     phone=str(item.get("phone", "")))
            parties.append((org, item.get("role"), item.get("access", "FULL"), item.get("scopes", [])))
        berth = Berth.objects.filter(port=actor.port, code=data.get("requested_berth")).first() if data.get("requested_berth") else None
        linked = PortCall.objects.filter(port=actor.port, reference=data.get("linked_call")).first() if data.get("linked_call") else None

        def partner_agency(item):
            # the other vessel's agency: a registered agency (agency_id) or one the port does not know yet, named
            # on the spot (agency_name, agency_email?, agency_phone? — v1.6); neither: the announcing agency itself
            chosen = Organization.objects.filter(port=actor.port, pk=item.get("agency_id")).first() if item.get("agency_id") else None
            if item.get("agency_id") and chosen is None:
                raise RuleViolation("Unknown agency_id for the other vessel.")
            return call_svc.partner_agency(actor, organization=chosen, name=str(item.get("agency_name", "")),
                                           email=str(item.get("agency_email", "")), phone=str(item.get("agency_phone", "")))

        sts_partner = None
        if data.get("sts_partner"):  # {"vessel_imo", "agency_id"? | "agency_name"?, "role"?}: the partner vessel's own call (v1.5)
            item = data["sts_partner"]
            partner_vessel = Vessel.objects.filter(port=actor.port, imo=str(item.get("vessel_imo", ""))).first()
            if partner_vessel is None:
                raise RuleViolation("Unknown partner vessel: register it first (POST /api/v1/vessels/).")
            sts_partner = {"vessel": partner_vessel, "agency": partner_agency(item), "role": item.get("role", "")}
        db_partner = None
        if data.get("double_banking"):  # {"position", "call_reference"} or {"position", "vessel_imo", "agency_id"? | "agency_name"?} (v1.6)
            item = data["double_banking"]
            db_call = PortCall.objects.filter(port=actor.port, reference=str(item.get("call_reference", ""))).first() if item.get("call_reference") else None
            db_vessel = Vessel.objects.filter(port=actor.port, imo=str(item.get("vessel_imo", ""))).first() if item.get("vessel_imo") else None
            if db_call is None and db_vessel is None:
                raise RuleViolation("double_banking names the other vessel: call_reference, or vessel_imo (registered first).")
            db_partner = {"call": db_call, "vessel": db_vessel, "agency": partner_agency(item) if db_call is None else None,
                          "position": item.get("position", "OUTER")}
        codes = ["M0", *data.get("operations", []), *data.get("modules", [])]
        call = call_svc.create_call(
            request.user, vessel=vessel, eta=when(data.get("eta"), "eta"), requested_berth_kind=data.get("operating_area"),
            operations=data.get("operations", []), modules=data.get("modules", []), requested_berth=berth,
            etb=when(data.get("etb")), ets=when(data.get("ets")), etc=when(data.get("etc")), etd=when(data.get("etd")),
            product=data.get("product", ""), quantity=data.get("quantity") or None,
            quantity_unit=data.get("quantity_unit", "MT"), voyage_number=data.get("voyage", ""),
            last_port=data.get("last_port", ""), next_port=data.get("next_port", ""), parties=parties,
            linked_call=linked, link_kind=data.get("link_kind", ""),
            planned_pump_hours=data.get("planned_pump_hours") or None, batch_reference=data.get("batch_reference", ""),
            cargo_kind=data.get("cargo_kind", "LIQUID"), validity_days=data.get("validity_days"),
            sts_role=data.get("sts_role", ""), sts_partner=sts_partner,
            expected_documents=data.get("expected_documents", []), custom_documents=data.get("custom_documents", []),
            operation_details=intake_svc.parse_intake_mapping(actor.port, codes, data.get("operation_details")),
            db_partner=db_partner,
        )
        return Response(rep.call_detail(call, call_and_actor(request, call.reference)[1]), status=201)


class VesselView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="vessels_list", responses=JSON, summary="Vessels of the port, with their particulars")
    def get(self, request):
        actor = port_actor(request.user)
        q = (request.query_params.get("q") or "").strip()
        qs = Vessel.objects.filter(port=actor.port)
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(imo__icontains=q))
        return Response({"results": [rep.vessel_dict(v) | {"editable": vessel_svc.can_edit(actor, v)} for v in qs.order_by("name")[:300]]})

    @extend_schema(request=JSON, responses=JSON, summary="Register a vessel with its particulars (agency)")
    def post(self, request):
        actor = port_actor(request.user)
        if "AGE" not in actor.roles:
            raise PermissionRefused("Vessel records are created by the agency.")
        data = request.data
        vessel = Vessel(port=actor.port, imo=str(data.get("imo", "")), name=data.get("name", ""),
                        flag=data.get("flag", ""), vessel_type=data.get("type", ""), vessel_kind=data.get("kind") or "TANKER_PRODUCT")
        from django.core.exceptions import ValidationError

        try:
            remarks = vessel_svc.validated(vessel, vessel_svc.parse(data))
            vessel.full_clean()
        except ValidationError as exc:
            raise RuleViolation("; ".join(f"{k}: {', '.join(v)}" for k, v in exc.message_dict.items())) from None
        if Vessel.objects.filter(port=actor.port, imo=vessel.imo).exists():
            raise RuleViolation(f"IMO {vessel.imo} is already registered in the port.")
        vessel.save()
        return Response({"id": vessel.pk, "imo": vessel.imo, "name": vessel.name, "remarks": remarks}, status=201)


class VesselDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _vessel(self, request, pk):
        actor = port_actor(request.user)
        vessel = Vessel.objects.filter(port=actor.port, pk=pk).first()
        if vessel is None:
            raise NotVisible()
        return actor, vessel

    @extend_schema(operation_id="vessels_retrieve", responses=JSON, summary="A vessel's particulars")
    def get(self, request, pk):
        actor, vessel = self._vessel(request, pk)
        return Response(rep.vessel_dict(vessel) | {"editable": vessel_svc.can_edit(actor, vessel)})

    @extend_schema(request=JSON, responses=JSON, summary="Update a vessel's particulars (its agency, the harbour master) — recorded in the journal")
    def patch(self, request, pk):
        actor, vessel = self._vessel(request, pk)
        remarks = vessel_svc.update(actor, vessel, request.data)
        return Response(rep.vessel_dict(vessel) | {"remarks": remarks})


class DraughtView(CallAPIView):
    @extend_schema(operation_id="draughts_list", responses=JSON, summary="Draughts of the call by phase, with the checks")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        return Response(rep.draughts_view(call, actor))

    @extend_schema(request=JSON, responses=JSON, summary="State a draught: condition ARRIVAL|OPERATION|DEPARTURE, fwd_m, aft_m, optional mid_m, displacement_t, water_density, source, note")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        d = request.data
        draught_svc.declare(call, actor, condition=d.get("condition", ""), fwd=d.get("fwd_m"), aft=d.get("aft_m"), mid=d.get("mid_m"),
                            displacement=d.get("displacement_t"), density=d.get("water_density"), source=d.get("source", ""),
                            note=d.get("note", ""))
        return Response(rep.draughts_view(call, actor), status=201)


class CallDetailView(CallAPIView):
    @extend_schema(operation_id="calls_retrieve", responses=JSON, summary="Call detail as visible by you")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                      object_kind="call", request=request._request)
        return Response(rep.call_detail(call, actor))


class CallActionView(CallAPIView):
    @extend_schema(request=JSON, responses=JSON, summary="Life-cycle action: declare | estimates | cancel | close-request | close | archive | statement-of-facts | invite | remind | renew | party-access | green-light-withdraw | documents-request")
    def post(self, request, reference, action):
        call, actor = self.resolve(request, reference)
        data = request.data
        if action == "declare":
            call_svc.declare_call(call, actor)
        elif action == "estimates":
            call_svc.update_estimates(call, actor, reason=data.get("reason", ""),
                                      **{k: when(data.get(k), k) for k in call_svc.ESTIMATE_FIELDS if data.get(k)})
        elif action == "cancel":
            call_svc.cancel_call(call, actor, data.get("reason", ""))
        elif action == "close-request":
            call_svc.confirm_closure(call, actor)
        elif action == "close":
            call_svc.close_call(call, actor)
        elif action == "archive":
            call_svc.archive_call(call, actor)
        elif action == "statement-of-facts":
            doc = reports.issue_statement_of_facts(call, actor)
            return Response(rep.document_dict(doc), status=201)
        elif action == "remind":  # the agency or the harbour master reminds the party of a pending task (EXG-Q-09)
            task = Task.objects.filter(call=call, pk=pk_of(data.get("task_id"))).first()
            if task is None or not rights.task_visible(actor, task):
                raise NotVisible()
            reached = preparation.remind(call, actor, task)
            return Response({"task": task.code, "reached": reached})
        elif action == "invite":  # the open list of the parties: a registered organisation, or a new one by name
            if data.get("organization_id"):
                org = Organization.objects.filter(port=call.port, pk=pk_of(data.get("organization_id"))).first()
                if org is None:
                    raise RuleViolation("Unknown organisation.")
            else:
                org = call_svc.register_organization(actor, name=str(data.get("name", "")), role=str(data.get("role", "")),
                                                     kind=str(data.get("kind", "")), email=str(data.get("email", "")),
                                                     phone=str(data.get("phone", "")))
            call_svc.add_party(call, actor, org, str(data.get("role", "")), access=str(data.get("access", "FULL")),
                               scopes=data.get("scopes", []))
        elif action == "renew":  # an obsolete, cancelled or rejected announcement is made again (v1.5, EXG-R-02)
            new = call_svc.renew_call(call, actor)
            return Response(rep.call_detail(new, call_and_actor(request, new.reference)[1]), status=201)
        elif action == "party-access":  # the principal agent gives a party all or part of the file (EXG-R-04)
            party = call.parties.filter(pk=pk_of(data.get("party_id")), revoked_at__isnull=True).first()
            if party is None:
                raise NotVisible()
            call_svc.set_party_access(call, actor, party, str(data.get("access", "FULL")), data.get("scopes", []))
        elif action == "green-light-withdraw":  # a green light given is withdrawn with a reason (EXG-R-03)
            task = Task.objects.filter(call=call, pk=pk_of(data.get("task_id"))).first()
            if task is None or not rights.task_visible(actor, task):
                raise NotVisible()
            task_svc.withdraw_green_light(task, actor, str(data.get("reason", "")))
        elif action == "documents-request":  # documents asked for beyond the templates (EXG-R-06)
            created = task_svc.request_documents(call, actor, document_types=list(data.get("expected_documents", [])),
                                                 custom=list(data.get("custom_documents", [])))
            return Response({"tasks": [rep.task_dict(t) for t in created]}, status=201)
        else:
            raise NotVisible()
        call.refresh_from_db()
        return Response(rep.call_detail(call, actor))


class GreenLightView(CallAPIView):
    @extend_schema(responses=JSON, summary="The green-light panel of the call: each party's go-ahead, its state, who gave it, when")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        return Response({"results": [rep.green_light_dict(row) for row in task_svc.green_lights(call)]})


# ============================================================================ tasks
class TaskListView(CallAPIView):
    scope = "taches"
    audit_kind = "tasks"

    @extend_schema(responses=JSON, summary="Tasks visible to your roles (EF-5.7)")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        tasks = rights.visible_tasks(actor, call).prefetch_related("signatures")
        return Response({"results": [rep.task_dict(t) for t in tasks]})


class TaskActionView(CallAPIView):
    scope = "taches"
    @extend_schema(request=JSON, responses=JSON, summary="complete | sign | countersign | not-applicable")
    def post(self, request, reference, task_id, action):
        call, actor = self.resolve(request, reference)
        task = Task.objects.filter(call=call, pk=task_id).first()
        if task is None or not rights.task_visible(actor, task):
            raise NotVisible()
        data = request.data
        if action == "complete":
            task_svc.complete_task(task, actor, note=data.get("note", ""), role=data.get("role"))
        elif action == "sign":
            task_svc.sign_task(task, actor, role=data.get("role"), comment=data.get("note", ""))
        elif action == "countersign":
            task_svc.countersign_task(task, actor, contest=bool(data.get("contest")), comment=data.get("comment", ""),
                                      role=data.get("role"))
        elif action == "not-applicable":
            task_svc.mark_not_applicable(task, actor, data.get("reason", ""), role=data.get("role"))
        else:
            raise NotVisible()
        task.refresh_from_db()
        return Response(rep.task_dict(task))


# ============================================================================ milestones
class MilestoneListView(CallAPIView):
    scope = "jalons"
    audit_kind = "milestones"

    @extend_schema(responses=JSON, summary="Milestones (contradictory timeline)")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        items = rights.visible_milestones(actor, call).prefetch_related("signatures")
        return Response({"results": [rep.milestone_dict(m) for m in items]})

    @extend_schema(request=JSON, responses=JSON, summary="Record a milestone (single emitter; hold points apply)")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        data = request.data
        related = None
        if data.get("related_id"):
            related = Milestone.objects.filter(call=call, pk=data["related_id"]).first()
        rectifies = Milestone.objects.filter(call=call, pk=data["rectifies_id"]).first() if data.get("rectifies_id") else None
        m = ms_svc.record_milestone(
            call, actor, data.get("type", ""), when(data.get("declared_at"), "declared_at"),
            cause_code=data.get("cause", ""), cause_reason=data.get("cause_reason", ""), note=data.get("note", ""),
            related=related, as_role=data.get("role"), rectifies=rectifies,
            rectification_reason=data.get("rectification_reason", ""), client_uuid=data.get("client_uuid") or None,
            source="PAPER" if data.get("paper") else "ONLINE",
        )
        return Response(rep.milestone_dict(m), status=201)


class MilestoneCountersignView(CallAPIView):
    scope = "jalons"
    @extend_schema(request=JSON, responses=JSON, summary="Countersign or contest a milestone")
    def post(self, request, reference, milestone_id):
        call, actor = self.resolve(request, reference)
        m = Milestone.objects.filter(call=call, pk=milestone_id).first()
        if m is None or not rights.milestone_visible(actor, m):
            raise NotVisible()
        ms_svc.countersign_milestone(m, actor, contest=bool(request.data.get("contest")),
                                     comment=request.data.get("comment", ""), as_role=request.data.get("role"))
        return Response(rep.milestone_dict(m))


# ============================================================================ requests
class RequestListView(CallAPIView):
    scope = "demandes"
    audit_kind = "requests"

    @extend_schema(responses=JSON, summary="Requests and authorizations visible to you")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        return Response({"results": [rep.request_dict(r, actor) for r in rights.visible_requests(actor, call)]})

    @extend_schema(operation_id="requests_create", request=JSON, responses=JSON, summary="Create (and submit) a request")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        req = req_svc.create_request(call, actor, request.data.get("type", ""), request.data.get("data", {}),
                                     submit=request.data.get("submit", True) is not False, as_role=request.data.get("role"),
                                     provider=request.data.get("provider"))
        return Response(rep.request_dict(req, actor), status=201)


class RequestActionView(CallAPIView):
    scope = "demandes"
    @extend_schema(operation_id="requests_action", request=JSON, responses=JSON,
                   summary="submit | review | decide (2FA: X-MFA-Code) | schedule | execute | cancel")
    def post(self, request, reference, request_id, action):
        call, actor = self.resolve(request, reference)
        req = ServiceRequest.objects.filter(call=call, pk=request_id).select_related("type").first()
        if req is None or not rights.request_visible(actor, req):
            raise NotVisible()
        data = request.data
        if action == "submit":
            req_svc.submit_request(req, actor)
        elif action == "review":
            req_svc.take_under_review(req, actor)
        elif action == "decide":
            berth = Berth.objects.filter(port=call.port, code=data.get("berth")).first() if data.get("berth") else None
            req_svc.decide_request(req, actor, data.get("decision", ""), reason=data.get("reason", ""),
                                   conditions=data.get("conditions", ""), valid_from=when(data.get("valid_from")),
                                   valid_until=when(data.get("valid_until")), berth=berth, scope=data.get("scope", ""))
        elif action == "schedule":
            req_svc.schedule_request(req, actor, when(data.get("scheduled_for"), "scheduled_for"))
        elif action == "execute":
            req_svc.execute_request(req, actor, note=data.get("note", ""))
        elif action == "cancel":
            req_svc.cancel_request(req, actor, data.get("reason", ""))
        else:
            raise NotVisible()
        req.refresh_from_db()
        return Response(rep.request_dict(req, actor))


# ============================================================================ documents
class StageListView(CallAPIView):
    audit_kind = "stages"

    @extend_schema(operation_id="stages_list", responses=JSON, summary="Stages of the call (areas in sequence)")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        return Response({"results": [_stage_json(s) for s in stage_svc.summary(call)]})

    @extend_schema(operation_id="stages_create", request=JSON, responses=JSON,
                   summary="Plan the next stage (agency or harbour master): berth_kind, operations[], berth?, planned_from?, planned_to?, reason?")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        data = request.data
        berth = Berth.objects.filter(port=call.port, code=data.get("berth")).first() if data.get("berth") else None
        operations = data.get("operations") or []
        if isinstance(operations, str):
            operations = [operations]
        stage = stage_svc.add_stage(call, actor, berth_kind=str(data.get("berth_kind", "")), operations=list(operations),
                                    berth=berth, planned_from=when(data.get("planned_from"), "planned_from"),
                                    planned_to=when(data.get("planned_to"), "planned_to"), reason=str(data.get("reason", "")))
        return Response(_stage_json(next(s for s in stage_svc.summary(call) if s["order"] == stage.order)), status=201)


class StageCancelView(CallAPIView):
    @extend_schema(operation_id="stages_cancel", request=JSON, responses=JSON, summary="Cancel a planned stage (reason)")
    def post(self, request, reference, stage_id):
        call, actor = self.resolve(request, reference)
        stage = call.stages.filter(pk=stage_id).first()
        if stage is None:
            raise NotVisible()
        stage_svc.cancel_stage(call, actor, stage, str(request.data.get("reason", "")))
        return Response(_stage_json(next(s for s in stage_svc.summary(call) if s["order"] == stage.order)))


def _stage_json(row: dict) -> dict:
    return {**row, "planned_from": rep.dt(row["planned_from"]), "planned_to": rep.dt(row["planned_to"]),
            "atb": rep.dt(row["atb"]), "atd": rep.dt(row["atd"])}


class FormListView(CallAPIView):
    scope = "documents"
    audit_kind = "forms"

    @extend_schema(operation_id="forms_list", responses=JSON,
                   summary="Standard forms you may generate on this call (one structure: header, body, signatures, seal)")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        return Response({"results": [_form_json(f) for f in form_svc.available(call, actor)]})


class FormView(CallAPIView):
    scope = "documents"
    @extend_schema(operation_id="forms_render", responses=OpenApiTypes.BINARY,
                   summary="The form rendered as a printable HTML page, pre-filled from the registry")
    def get(self, request, reference, code):
        call, actor = self.resolve(request, reference)
        form = form_svc.FORMS.get(code)
        if form is None or form not in form_svc.available(call, actor):
            raise NotVisible()
        journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="view", obj=call,
                      object_kind=f"form:{code}", detail="api", request=request._request)
        return HttpResponse(form_svc.render(call, code, actor), content_type="text/html; charset=utf-8")

    @extend_schema(operation_id="forms_file", request=None, responses=JSON,
                   summary="Generate the form and file it in the call's documents (fingerprinted, under your role)")
    def post(self, request, reference, code):
        call, actor = self.resolve(request, reference)
        doc = form_svc.issue(call, actor, code)
        return Response(rep.document_dict(doc), status=201)


def _form_json(form) -> dict:
    family_fr, family_en = form.family_label
    return {"code": form.code, "document_type": form.document_type, "title_fr": form.title[0], "title_en": form.title[1],
            "standard_fr": form.standard[0], "standard_en": form.standard[1], "roles": sorted(form.roles),
            "family": form.family, "family_fr": family_fr, "family_en": family_en,
            "purpose_fr": form.purpose[0] if form.purpose else "", "purpose_en": form.purpose[1] if form.purpose else "",
            "answers": list(form.answers), "templates": sorted(form.templates), "needs_link": form.needs_link,
            "signers": [{"role": role, "label_fr": fr, "label_en": en} for role, (fr, en) in form.signers],
            # v1.10 — the signature block of this form follows what its issuer types (the party a letter is addressed to)
            "signers_follow_entry": form.signers_from is not None,
            "landscape": form.landscape}


class DocumentListView(CallAPIView):
    scope = "documents"
    audit_kind = "documents"

    @extend_schema(responses=JSON, summary="Documents visible to you")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        return Response({"results": [rep.document_dict(d) for d in rights.visible_documents(actor, call)]})

    @extend_schema(request={"multipart/form-data": JSON}, responses=JSON, summary="Upload a document (multipart: file, type)")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise RuleViolation("A file is required.")
        task = Task.objects.filter(call=call, pk=request.data.get("task_id")).first() if request.data.get("task_id") else None
        previous = Document.objects.filter(call=call, pk=request.data.get("previous_id")).first() if request.data.get("previous_id") else None
        doc = doc_svc.upload_document(call, actor, request.data.get("type", ""), uploaded,
                                      title=request.data.get("title", ""), confidentiality=request.data.get("confidentiality", ""),
                                      counterpart_role=request.data.get("counterpart_role", ""), task=task, previous=previous,
                                      as_role=request.data.get("role"))
        return Response(rep.document_dict(doc), status=201)


class DocumentDownloadView(CallAPIView):
    scope = "documents"
    @extend_schema(responses=OpenApiTypes.BINARY, summary="Download a document (access is audited)")
    def get(self, request, reference, document_id):
        call, actor = self.resolve(request, reference)
        doc = Document.objects.filter(call=call, pk=document_id).select_related("type").first()
        if doc is None or not rights.document_visible(actor, doc):
            raise NotVisible()
        journal.audit(port=call.port, call=call, user=actor.user, master=actor.master, action="download", obj=doc,
                      request=request._request)
        # the type recognised from the content (PDF, images) or the platform's own HTML; anything a party
        # declared is served as plain bytes, never as a script or a page of this site
        known = doc.mime_type in doc_svc.SNIFFED_TYPES or (doc.generated and doc.mime_type == "text/html")
        response = FileResponse(doc.file.open("rb"), as_attachment=True, filename=doc.original_name,
                                content_type=doc.mime_type if known else "application/octet-stream")
        response["Content-Security-Policy"] = "sandbox; default-src 'none'"
        return response


class DocumentSignView(CallAPIView):
    scope = "documents"
    @extend_schema(request=JSON, responses=JSON, summary="Sign a document (optional hand-drawn signature PNG; optional reservation — signed under reserve)")
    def post(self, request, reference, document_id):
        call, actor = self.resolve(request, reference)
        doc = Document.objects.filter(call=call, pk=document_id).first()
        if doc is None or not rights.document_visible(actor, doc):
            raise NotVisible()
        doc_svc.sign_document(doc, actor, signature_image=request.data.get("signature_image", ""),
                              as_role=request.data.get("role"), reservation=str(request.data.get("reservation") or ""))
        doc.refresh_from_db()
        return Response(rep.document_dict(doc))


# ============================================================================ measurements & pumping log
class MeasurementListView(CallAPIView):
    scope = "mesures"
    audit_kind = "measurements"

    @extend_schema(responses=JSON, summary="Measurements (ship / shore / surveyor) with the tank readings you may read")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        if not rights.measurements_visible(actor):
            raise NotVisible()
        return Response({"results": [rep.measurement_dict(m, actor) for m in call.measurements.all()]})

    @extend_schema(request=JSON, responses=JSON, summary="Open a measurement")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        m = meas_svc.create_measurement(call, actor, request.data.get("kind", ""), unit=request.data.get("unit", "MT"),
                                        product=request.data.get("product", ""))
        return Response(rep.measurement_dict(m, actor), status=201)


class MeasurementValueView(CallAPIView):
    scope = "mesures"
    @extend_schema(request=JSON, responses=JSON, summary="Add your party's value (single emitter)")
    def post(self, request, reference, measurement_id):
        call, actor = self.resolve(request, reference)
        m = Measurement.objects.filter(call=call, pk=measurement_id).first()
        if m is None or not rights.measurements_visible(actor):
            raise NotVisible()
        data = request.data
        meas_svc.add_value(m, actor, data.get("party", ""), data.get("value"), temperature=data.get("temperature_c"),
                           density=data.get("density"), declared_at=when(data.get("declared_at")), note=data.get("note", ""))
        return Response(rep.measurement_dict(m, actor), status=201)


class TankReadingView(CallAPIView):
    scope = "mesures"
    audit_kind = "tanks"

    @extend_schema(responses=JSON, summary="Tank readings of a measurement: validated ones, and your own side's pending ones")
    def get(self, request, reference, measurement_id):
        call, actor = self.resolve(request, reference)
        m = Measurement.objects.filter(call=call, pk=measurement_id).first()
        if m is None or not (rights.measurements_visible(actor) or actor.has("NAV", "TER", "INS")):
            raise NotVisible()
        return Response({"results": [rep.tank_reading_dict(r) for r in meas_svc.visible_readings(m, actor)]})

    @extend_schema(request=JSON, responses=JSON, summary="Read a tank: the ship its cargo tanks, the terminal its shore tanks (awaits the surveyor's validation)")
    def post(self, request, reference, measurement_id):
        call, actor = self.resolve(request, reference)
        m = Measurement.objects.filter(call=call, pk=measurement_id).first()
        if m is None:
            raise NotVisible()
        data = request.data
        supersedes = TankReading.objects.filter(measurement=m, pk=pk_of(data.get("supersedes"))).first() if data.get("supersedes") else None
        figures = {name: data.get(name) for name in meas_svc.TANK_FIELDS}
        reading = meas_svc.add_tank_reading(m, actor, side=data.get("side") or None, tank=str(data.get("tank", "")),
                                            declared_at=when(data.get("declared_at")), note=str(data.get("note", "")),
                                            supersedes=supersedes, **figures)
        return Response(rep.tank_reading_dict(reading), status=201)


class TankReadingReviewView(CallAPIView):
    scope = "mesures"
    @extend_schema(request=JSON, responses=JSON, summary="Surveyor: validate (decision=validate) or reject (decision=reject, note) a tank reading")
    def post(self, request, reference, measurement_id, reading_id):
        call, actor = self.resolve(request, reference)
        reading = TankReading.objects.filter(measurement__call=call, measurement_id=measurement_id, pk=reading_id).first()
        if reading is None or not rights.tank_reading_visible(actor, reading):
            raise NotVisible()
        decision = str(request.data.get("decision", "")).lower()
        if decision not in ("validate", "reject"):
            raise RuleViolation("decision is 'validate' or 'reject'.")
        meas_svc.review_tank_reading(reading, actor, validate=decision == "validate", note=str(request.data.get("note", "")))
        return Response(rep.tank_reading_dict(reading))


class PumpingSheetView(CallAPIView):
    scope = "mesures"
    audit_kind = "pumping"

    @extend_schema(responses=JSON, summary="Pumping log sheets (ship and shore headers)")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        if not rights.can_read_report(actor, "PUMPING_LOG"):
            raise NotVisible()
        return Response({"results": [rep.pumping_sheet_dict(s) for s in call.pumping_sheets.all()]})

    @extend_schema(request=JSON, responses=JSON, summary="Open your side's pumping log sheet (tank, calibration, density, VCF, planned quantity…)")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        data = request.data
        figures = {name: data.get(name) for name in meas_svc.SHEET_FIELDS}
        sheet = meas_svc.open_pumping_sheet(call, actor, side=data.get("side") or None, tank=str(data.get("tank", "")),
                                            product=str(data.get("product", "")), estimated_start=when(data.get("estimated_start")),
                                            estimated_completion=when(data.get("estimated_completion")),
                                            note=str(data.get("note", "")), **figures)
        return Response(rep.pumping_sheet_dict(sheet), status=201)


class PumpingSheetCloseView(CallAPIView):
    scope = "mesures"
    @extend_schema(request=JSON, responses=JSON, summary="Complete your side's sheet: actual stop level, final volume")
    def post(self, request, reference, sheet_id):
        call, actor = self.resolve(request, reference)
        sheet = PumpingLogSheet.objects.filter(call=call, pk=sheet_id).first()
        if sheet is None or not rights.can_read_report(actor, "PUMPING_LOG"):
            raise NotVisible()
        data = request.data
        meas_svc.close_pumping_sheet(sheet, actor, actual_stop_level_mm=data.get("actual_stop_level_mm"),
                                     final_volume_m3=data.get("final_volume_m3"), note=str(data.get("note", "")))
        return Response(rep.pumping_sheet_dict(sheet))


class PumpingLogView(CallAPIView):
    scope = "mesures"
    audit_kind = "pumping"

    @extend_schema(responses=JSON, summary="Pumping log: the readings of both sides, and their comparison reading by reading")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        if not rights.can_read_report(actor, "PUMPING_LOG"):
            raise NotVisible()
        comparison = [{"at": rep.dt(r["at"]), "shore": r["shore"].pk if r["shore"] is not None else None,
                       "ship": r["ship"].pk if r["ship"] is not None else None,
                       "hourly_deviation_m3": rep.num(r["hourly_deviation"]), "hourly_pct": rep.num(r["hourly_pct"]),
                       "cumulative_deviation_m3": rep.num(r["cumulative_deviation"]), "cumulative_pct": rep.num(r["cumulative_pct"]),
                       "exceeds_tolerance": r["exceeds"], "periods_differ": r["periods_differ"]} for r in meas_svc.compare_sides(call)]
        return Response({"results": [rep.pumping_entry_dict(p) for p in call.pumping_log.select_related("sheet")],
                         "comparison": comparison, "tolerance_pct": str(call.port.quantity_tolerance_pct)})

    @extend_schema(request=JSON, responses=JSON, summary="Add a pumping-log reading of your side (manual or automatic feed)")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        data = request.data
        sheet = PumpingLogSheet.objects.filter(call=call, pk=pk_of(data.get("sheet_id"))).first() if data.get("sheet_id") else None
        entry = meas_svc.add_pumping_entry(call, actor, declared_at=when(data.get("declared_at"), "declared_at"), sheet=sheet,
                                           tank=str(data.get("tank", "")), level_mm=data.get("level_mm"), hourly_m3=data.get("hourly_m3"),
                                           cumulative_m3=data.get("cumulative_m3"),
                                           manifold_pressure_bar=data.get("pressure_bar"), flow_rate_m3h=data.get("rate_m3h"),
                                           temperature_c=data.get("temperature_c"), note=str(data.get("note", "")),
                                           device_id=str(data.get("device_id", "")), automatic=bool(data.get("automatic")))
        return Response(rep.pumping_entry_dict(entry), status=201)


# ============================================================================ ship/shore safety checklist
class ChecklistView(CallAPIView):
    audit_kind = "checklist"

    @extend_schema(responses=JSON, summary="The ship/shore safety checklist of the call, with every item and the answers of both sides")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        if not checklist_svc.visible(actor, call):
            raise NotVisible()
        record = checklist_svc.current(call)
        if record is None:
            return Response({"checklist": None, "versions": []})
        return Response({"checklist": rep.checklist_dict(record, checklist_svc.rows(record, actor)),
                         "progress": _progress_json(checklist_svc.progress(record)),
                         "versions": [rep.checklist_dict(c) for c in call.safety_checklists.all()]})

    @extend_schema(operation_id="v1_calls_safety_checklist_open", request=JSON, responses=JSON, summary="Open the checklist (ship or terminal); optional repeat_interval_h")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        record = checklist_svc.open_checklist(call, actor, repeat_interval_h=request.data.get("repeat_interval_h"))
        return Response(rep.checklist_dict(record, checklist_svc.rows(record, actor)), status=201)


def _progress_json(progress: dict) -> dict:
    data = {side: progress[side] for side in ("SHIP", "SHORE")}
    data["agreements"] = progress["agreements"]
    data["repetition_due"] = rep.dt(progress["due"])
    return data


class ChecklistActionView(CallAPIView):
    @extend_schema(operation_id="v1_calls_safety_checklist_action", request=JSON, responses=JSON, summary="answer (items: [{item_code, state, value, remark, repetition}]) | sign (comment) | cancel (reason)")
    def post(self, request, reference, action):
        call, actor = self.resolve(request, reference)
        record = checklist_svc.current(call)
        if record is None:
            raise NotVisible()
        data = request.data
        if action == "answer":
            checklist_svc.answer_many(record, actor, list(data.get("items", [])))
        elif action == "sign":
            checklist_svc.sign(record, actor, comment=str(data.get("comment", "")))
        elif action == "cancel":
            checklist_svc.cancel(record, actor, str(data.get("reason", "")))
        else:
            raise NotVisible()
        record.refresh_from_db()
        return Response({"checklist": rep.checklist_dict(record, checklist_svc.rows(record, actor)),
                         "progress": _progress_json(checklist_svc.progress(record))})


# ============================================================================ disputes & correspondence
class DisputeListView(CallAPIView):
    scope = "contestations"
    audit_kind = "disputes"

    @extend_schema(responses=JSON, summary="Disputes")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        items = [d for d in call.disputes.all() if rights.dispute_header_visible(actor, d)]
        return Response({"results": [rep.dispute_dict(d, actor) for d in items]})

    @extend_schema(operation_id="disputes_create", request=JSON, responses=JSON, summary="Open a dispute")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        data = request.data
        d = disputes.open_dispute(call, actor, target_kind=data.get("target_kind", "OTHER"), target_id=data.get("target_id"),
                                  subject=data.get("subject", ""), statement=data.get("statement", ""),
                                  as_role=data.get("role"), counterpart_role=data.get("counterpart_role", ""))
        return Response(rep.dispute_dict(d, actor), status=201)


class DisputeActionView(CallAPIView):
    scope = "contestations"
    @extend_schema(operation_id="disputes_action", request=JSON, responses=JSON, summary="respond | close (agreed true/false) — no 'reject' exists")
    def post(self, request, reference, dispute_id, action):
        call, actor = self.resolve(request, reference)
        d = call.disputes.filter(pk=dispute_id).first()
        if d is None or not rights.dispute_header_visible(actor, d):
            raise NotVisible()
        if action == "respond":
            disputes.respond(d, actor, request.data.get("text", ""))
        elif action == "close":
            disputes.close(d, actor, agreed=bool(request.data.get("agreed")), text=request.data.get("text", ""))
        else:
            raise NotVisible()
        d.refresh_from_db()
        return Response(rep.dispute_dict(d, actor))


class ThreadListView(CallAPIView):
    scope = "echanges"
    audit_kind = "threads"

    @extend_schema(responses=JSON, summary="Correspondence threads of the call")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        threads = [t for t in call.threads.all() if rights.thread_visible(actor, t)]
        return Response({"results": [{"id": t.pk, "subject": t.subject, "confidentiality": t.confidentiality,
                                      "participants": t.participant_roles,
                                      "messages": [{"role": m.role, "by": m.author_label, "body": m.body, "at": rep.dt(m.sent_at)}
                                                   for m in t.messages.all()]} for t in threads]})

    @extend_schema(request=JSON, responses=JSON, summary="Open a thread (always attached to the call)")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        data = request.data
        t = correspondence.create_thread(call, actor, subject=data.get("subject", ""),
                                         participant_roles=data.get("participants", []), body=data.get("body", ""),
                                         confidentiality=data.get("confidentiality", "N2"),
                                         related_kind=data.get("related_kind", ""), related_id=data.get("related_id"))
        return Response({"id": t.pk}, status=201)


class ThreadMessageView(CallAPIView):
    scope = "echanges"
    @extend_schema(request=JSON, responses=JSON, summary="Post a message in a thread")
    def post(self, request, reference, thread_id):
        call, actor = self.resolve(request, reference)
        t = Thread.objects.filter(call=call, pk=thread_id).first()
        if t is None or not rights.thread_visible(actor, t):
            raise NotVisible()
        msg = correspondence.post_message(t, actor, request.data.get("body", ""))
        return Response({"id": msg.pk}, status=201)


# ============================================================================ journal, export, sync, field bundle
class JournalView(CallAPIView):
    scope = "journal"
    audit_kind = "journal"

    @extend_schema(responses=JSON, summary="Call journal (hash-chained), filtered by your roles")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        entries = [e for e in call.journal.order_by("seq") if journal.entry_visible(e, actor)]
        return Response({"results": [rep.journal_dict(e) for e in entries]})


class ExportView(CallAPIView):
    @extend_schema(responses=OpenApiTypes.BINARY, summary="Export (zip, documented open format) — COM and DIR")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        payload = exports.export_call(call, actor, request=request._request)
        response = HttpResponse(payload, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{call.reference}.zip"'
        return response


class SyncView(CallAPIView):
    @extend_schema(request=JSON, responses=JSON, summary="Offline synchronisation batch (field app)")
    def post(self, request, reference):
        call, actor = self.resolve(request, reference)
        entries = request.data.get("entries", [])
        if not isinstance(entries, list) or len(entries) > 500:
            raise RuleViolation("Send between 1 and 500 entries.")
        return Response({"results": process_batch(call, actor, entries)})


class FieldBundleView(CallAPIView):
    audit_kind = "field-bundle"

    @extend_schema(responses=JSON, summary="Everything the field app needs to work offline for this call")
    def get(self, request, reference):
        call, actor = self.resolve(request, reference)
        types = MilestoneType.objects.filter(port=call.port, is_active=True, field_entry=True).order_by("order")
        recordable = []
        for t in types:
            if t.emitter_role == MilestoneType.ORIGIN:
                ok = bool(set(actor.roles) & set(ms_svc.ORIGIN_ROLES))
            else:
                ok = t.emitter_role in actor.roles
            if ok:
                recordable.append({"code": t.code, "label": t.label, "requires_cause": t.requires_cause,
                                   "closes": t.closes_type, "repeatable": t.repeatable, "hold_point": t.hold_point})
        milestones = list(rights.visible_milestones(actor, call).prefetch_related("signatures"))
        open_interruptions = [m for m in milestones if m.type.code == "INTERRUPTION_START"
                              and not any(f.type.code == "INTERRUPTION_END" and f.related_id == m.pk for f in milestones)]
        to_countersign = [m for m in milestones if set(m.countersigner_roles) & set(actor.roles)
                          and ms_svc.state_by_role(m).get(next(iter(set(m.countersigner_roles) & set(actor.roles)))) == "PENDING"]
        tasks = rights.visible_tasks(actor, call).filter(status="PENDING").prefetch_related("signatures")
        return Response({
            "call": rep.call_detail(call, actor),
            "roles": sorted(actor.roles),
            "milestone_types": recordable,
            "causes": [{"code": c.code, "label": c.label, "requires_reason": c.requires_reason}
                       for c in call.port.interruption_causes.filter(is_active=True)],
            "open_interruptions": [rep.milestone_dict(m) for m in open_interruptions],
            "to_countersign": [rep.milestone_dict(m) for m in to_countersign],
            "recent_milestones": [rep.milestone_dict(m) for m in milestones[-30:]],
            "tasks": [rep.task_dict(t) for t in tasks if actor.has(t.role) or t.role == "ANY" or set(t.co_roles) & set(actor.roles)],
            "measurements": [rep.measurement_dict(m) for m in call.measurements.all()] if rights.measurements_visible(actor) else [],
        })


# ============================================================================ dashboard, AIS, verification
class BoardView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=JSON, summary="Port call board: every declared call of the port (vessel, agency, area, state, times) — no operational data of other agencies' calls")
    def get(self, request):
        user = request.user
        if getattr(user, "master", None) is not None or user.port is None:
            raise NotVisible()
        actor = port_actor(user)
        if not rights.can_read_report(actor, "CALL_BOARD"):
            raise NotVisible()
        journal.audit(port=user.port, user=user, action="view", object_kind="board", detail="api", request=request._request)
        results = []
        for r in board_svc.rows(user.port, user):
            results.append({"reference": r["call"].reference, "vessel": r["vessel"], "imo": r["imo"],
                            "flag": r["flag"], "vessel_kind": r["vessel_kind"], "agency": r["agency"], "area": r["area"], "operations": r["operations"],
                            "status": r["status_code"], "group": r["group"], "eta": rep.dt(r["eta"]), "etb": rep.dt(r["etb"]),
                            "etd": rep.dt(r["etd"]), "ata": rep.dt(r["ata"]), "atb": rep.dt(r["atb"]), "atd": rep.dt(r["atd"]),
                            "cargo": r["cargo"] or None, "quantity": r["quantity"] or None, "fal_filed": r["fal"], "manifest_filed": r["manifest"],
                            "sts_partner": r["sts_partner"] or None, "party": r["link"]})
        return Response({"results": results, "shows_cargo": user.port.board_shows_cargo})


class BoardOccupationView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=JSON, summary="Berth occupation plan of a period (?start=YYYY-MM-DD&end=YYYY-MM-DD): the calls per berth, as the terminals' sheets")
    def get(self, request):
        from datetime import timedelta
        from datetime import timezone as dt_timezone

        from django.utils import timezone

        user = request.user
        if getattr(user, "master", None) is not None or user.port is None:
            raise NotVisible()
        actor = port_actor(user)
        if not rights.can_read_report(actor, "CALL_BOARD"):
            raise NotVisible()
        now = timezone.now()
        try:
            start = datetime.strptime(request.query_params.get("start", ""), "%Y-%m-%d").replace(tzinfo=dt_timezone.utc)
        except ValueError:
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        try:
            end = datetime.strptime(request.query_params.get("end", ""), "%Y-%m-%d").replace(hour=23, minute=59, tzinfo=dt_timezone.utc)
        except ValueError:
            # the month of the start and the one after it: on the 25th the arrivals of next week are in the plan (until 1.9
            # the period ended with the calendar month, and the plan emptied as the month went by)
            end = (start + timedelta(days=62)).replace(day=1) - timedelta(minutes=1)
        journal.audit(port=user.port, user=user, action="view", object_kind="board", detail="occupation-api", request=request._request)
        rows = [{"area": r["area"], "reference": r["call"].reference, "vessel": r["vessel"], "operations": r["operations"], "agency": r["agency"],
                 "trader": r["trader"] or None, "cargo": r["cargo"] or None, "quantity": r["quantity"] or None, "state": r["state"],
                 "eta": rep.dt(r["eta"]), "etb": rep.dt(r["etb"]), "etd": rep.dt(r["etd"]), "party": r["link"]}
                for r in board_svc.occupation(user.port, user, start, end)]
        return Response({"start": rep.dt(start), "end": rep.dt(end), "results": rows})


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=JSON, summary="Real-time board and indicators (no N4 object, in any form)")
    def get(self, request):
        user = request.user
        if getattr(user, "master", None) is not None or not (set(user.role_set) & rights.roles_with("V", "dashboard")):
            raise NotVisible()
        qs = rights.call_queryset_for_user(user).select_related("vessel", "berth").exclude(status="DRAFT")
        board = {}
        for call in qs.filter(status__in=ACTIVE_STATUSES + ["DEPARTED"]).order_by("eta"):
            board.setdefault(call.status, []).append(rep.call_summary(call))
        return Response({"board": board, "indicators": reports.indicators(user.port, visible_calls=qs)})


class AisView(APIView):
    """Integration endpoint for an AIS provider (integration account with scope 'ais')."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=JSON, responses=JSON, summary="AIS observation: {imo|mmsi, event: ARRIVAL|DEPARTED, time}")
    def post(self, request):
        user = request.user
        if not getattr(user, "is_integration", False) or "ais" not in (user.integration_scopes or []):
            raise PermissionRefused("Reserved to an AIS integration account.")
        data = request.data
        vessel_q = Vessel.objects.filter(port=user.port)
        vessel = vessel_q.filter(imo=str(data.get("imo", ""))).first() or (
            vessel_q.filter(mmsi=str(data.get("mmsi", ""))).first() if data.get("mmsi") else None)
        if vessel is None:
            raise NotVisible()
        call = PortCall.objects.filter(port=user.port, vessel=vessel, status__in=ACTIVE_STATUSES + ["DEPARTED"]).order_by("-eta").first()
        if call is None:
            raise NotVisible()
        event = {"ARRIVAL": "ARRIVAL", "DEPARTED": "DEPARTED"}.get(str(data.get("event", "")).upper())
        if event is None:
            raise RuleViolation("event must be ARRIVAL or DEPARTED.")
        return Response(ms_svc.corroborate_ais(call, event, when(data.get("time"), "time")))


class AisPositionsView(APIView):
    """The AIS board: positions posted by a receiver or a provider (scope 'ais'), read by every party of the port."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=JSON, responses=JSON,
                   summary="AIS position reports: {reports: [{mmsi, lat, lon, observed_at?, speed_kn?, course_deg?, "
                           "heading_deg?, nav_status?, imo?, name?, call_sign?, destination?, draught_m?}]}")
    def post(self, request):
        user = request.user
        if not getattr(user, "is_integration", False) or "ais" not in (user.integration_scopes or []):
            raise PermissionRefused("Reserved to an AIS integration account.")
        if user.port is None:
            raise NotVisible()
        data = request.data
        reports = data if isinstance(data, list) else (data or {}).get("reports")
        if not isinstance(reports, list) or len(reports) > 5000:
            raise RuleViolation("reports must be a list of at most 5000 position reports.")
        return Response(ais_svc.ingest(user.port, reports, source=f"api:{user.pk}"))

    @extend_schema(responses=JSON, summary="Latest position of every vessel heard in the port waters (24 h)")
    def get(self, request):
        user = request.user
        if user.port is None:
            raise NotVisible()
        data = ais_svc.board(user.port, visible_calls=rights.call_queryset_for_user(user))
        journal.audit(port=user.port, user=user, action="view", object_kind="ais_board", detail="api", request=request)
        return Response(ais_svc.positions_json(data))


class WeatherView(APIView):
    """Weather read at the berths (v1.9): posted by a station (scope 'weather'), read by every party of the port."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=JSON, responses=JSON,
                   summary="Weather readings: {observations: [{berth?, observed_at?, wind_kn?, gust_kn?, wind_dir_deg?, swell_m?, "
                           "current_kn?, visibility_nm?}]} — berth is a berth code; without it the reading is for the whole port")
    def post(self, request):
        from apps.core.models import Berth
        from apps.planning import services as planning

        user = request.user
        if not getattr(user, "is_integration", False) or "weather" not in (user.integration_scopes or []):
            raise PermissionRefused("Reserved to a weather integration account.")
        if user.port is None:
            raise NotVisible()
        data = request.data
        rows = data if isinstance(data, list) else (data or {}).get("observations")
        if not isinstance(rows, list) or not rows or len(rows) > 200:
            raise RuleViolation("observations must be a list of 1 to 200 readings.")
        stored, alerts = 0, 0
        for row in rows:
            if not isinstance(row, dict):
                raise RuleViolation("Each observation is an object.")
            berth = None
            if row.get("berth"):
                berth = Berth.objects.filter(port=user.port, code=str(row["berth"])).first()
                if berth is None:
                    raise RuleViolation(f"Unknown berth code: {row['berth']}.")
            _obs, raised = planning.record_weather(user.port, values=row, berth=berth, source=f"api:{user.pk}", label=user.full_name or "",
                                                   observed_at=when(row.get("observed_at"), "observed_at") if row.get("observed_at") else None)
            stored += 1
            alerts += len(raised)
        return Response({"stored": stored, "alerts": alerts})

    @extend_schema(responses=JSON, summary="Last reading that applies to each berth, against its limits")
    def get(self, request):
        from apps.planning import services as planning

        user = request.user
        if user.port is None:
            raise NotVisible()
        rows = []
        for row in planning.weather_board(user.port):
            obs = row["obs"]
            rows.append({
                "berth": row["berth"].code, "limits": row["limits"], "beyond": row["beyond"],
                "observed_at": obs.observed_at.isoformat() if obs else None,
                "reading": {k: (float(getattr(obs, k)) if getattr(obs, k) is not None else None)
                            for k in ("wind_kn", "gust_kn", "swell_m", "current_kn", "visibility_nm")} if obs else None})
        return Response({"berths": rows})


class BillingFactsView(APIView):
    """The billing facts of the calls (v1.9, EXG-M-11) for the billing software of the port, of an agency or of its
    principal: the same content as the report « Billing facts of the calls », computed for the caller with the same
    rights — the calls on which its organisation holds a role, departed in the period."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=JSON, parameters=[
        OpenApiParameter("from", str, description="First day of the period, YYYY-MM-DD (default: thirty days ending on « to »)"),
        OpenApiParameter("to", str, description="Last day of the period, YYYY-MM-DD (default: today)"),
        OpenApiParameter("agency", int, description="Identifier of an agency: narrows the calls the caller already reads"),
        OpenApiParameter("berth", int, description="Identifier of a berth"),
        OpenApiParameter("cargo", str, description="Kind of cargo (LIQUID, DRY, CONTAINER, GENERAL, RORO, OTHER)")],
        summary="Billing facts of the calls departed in a period: vessel, times, cargo, movements done with their pilots "
                "and tugs, services carried out, port dues computed from the public tariff")
    def get(self, request):
        from apps.finance import report as billing
        from apps.reporting import core as reports

        user = request.user
        if user.port is None:
            raise NotVisible()
        if getattr(user, "is_integration", False) and "billing" not in (user.integration_scopes or []):
            raise PermissionRefused("An integration account reads the billing facts with the scope « billing ».")
        actor = port_actor(user)
        if not reports.can_read(actor, "RPT_BILLING"):
            raise PermissionRefused("Your roles do not read the billing facts of this port.")
        params = reports.parse_params(user.port, request.query_params)
        rows = billing.as_json(billing.facts(actor, params))
        journal.audit(port=user.port, user=user, action="export", object_kind="report", request=request,
                      detail=f"RPT_BILLING api {params.start.isoformat()} {params.end.isoformat()}"[:200])
        return Response({"port": user.port.code, "from": params.start.isoformat(), "to": params.end.isoformat(),
                         "currency": user.port.tariff_currency, "count": len(rows), "calls": rows})


class AtgView(APIView):
    """Automatic tank gauging (v1.9): the gauging system of a terminal posts the readings of its shore tanks. They
    enter the measurements of the call as the terminal's own readings and wait for the surveyor's validation."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=JSON, responses=JSON,
                   summary="Shore tank readings from a gauging system: {system?, readings: [{call, kind? | measurement?, tank, read_at?, "
                           "level_mm?, temperature_c?, free_water_mm?, density?, tov_m3?, gov_m3?, vcf?, gsv_m3?, weight_mt?, uuid?}]}")
    def post(self, request):
        import uuid as uuid_lib

        from apps.registry.services.context import actor_for_call

        user = request.user
        if not getattr(user, "is_integration", False) or "atg" not in (user.integration_scopes or []) or "TER" not in (user.roles or []):
            raise PermissionRefused("Reserved to the gauging-system account of a terminal (scope 'atg', role TER).")
        if user.port is None:
            raise NotVisible()
        data = request.data if isinstance(request.data, dict) else {}
        rows = data.get("readings")
        if not isinstance(rows, list) or not rows or len(rows) > 500:
            raise RuleViolation("readings must be a list of 1 to 500 tank readings.")
        system = str(data.get("system") or "ATG")[:40]
        stored = []
        for row in rows:
            if not isinstance(row, dict):
                raise RuleViolation("Each reading is an object.")
            call = PortCall.objects.filter(port=user.port, reference=str(row.get("call") or "")).first()
            if call is None:
                raise RuleViolation(f"Unknown call reference: {row.get('call')}.")
            try:
                actor = actor_for_call(call, user=user)
            except NotVisible:
                raise RuleViolation(f"The terminal holds no role on call {call.reference}.") from None
            if row.get("measurement"):
                measurement = Measurement.objects.filter(call=call, pk=pk_of(row["measurement"])).first()
                if measurement is None:
                    raise RuleViolation(f"Unknown measurement for call {call.reference}.")
            else:
                kind = str(row.get("kind") or "")
                if kind not in Measurement.Kind.values:
                    raise RuleViolation("Give the measurement (id) or its kind: INITIAL, FINAL…")
                measurement = call.measurements.filter(kind=kind).first() or meas_svc.create_measurement(call, actor, kind, unit=call.quantity_unit or "MT")
            client_uuid = None
            if row.get("uuid"):
                try:
                    client_uuid = uuid_lib.UUID(str(row["uuid"]))
                except ValueError:
                    raise RuleViolation("uuid: not a UUID.") from None
            figures = {name: row.get(name) for name in meas_svc.TANK_FIELDS}
            reading = meas_svc.add_tank_reading(measurement, actor, side="SHORE", tank=str(row.get("tank", "")), declared_at=when(row.get("read_at"), "read_at"),
                                                note=f"{system} (automatic gauging)", client_uuid=client_uuid, **figures)
            stored.append(reading.pk)
        return Response({"stored": len(stored), "readings": stored}, status=201)


class VerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "verify"

    @extend_schema(responses=JSON, summary="Public verification of an authorization by its code")
    def get(self, request, code):
        info = req_svc.verify_authorization(code)
        if info is None:
            raise NotVisible()
        return Response({k: (rep.dt(v) if hasattr(v, "isoformat") else v) for k, v in info.items()})


# ============================================================================ N4 security domain
class SecureDepositView(CallAPIView):
    @extend_schema(request=JSON, responses=JSON, summary="Write-only N4 deposit (armed guards, escort…) — returns a receipt")
    def post(self, request, reference):
        from apps.secure import services as n4

        call, actor = self.resolve(request, reference)
        receipt = n4.deposit(call, actor, kind=request.data.get("kind", ""), payload=request.data.get("payload", {}),
                             request=request._request)
        return Response({"receipt": receipt}, status=201)


class DosShipView(CallAPIView):
    """The ship's side of the declaration of security (agency, master): list, ask, amend, sign."""

    @extend_schema(operation_id="dos_list", responses=JSON, summary="Declarations of security of the call — the ship's side only")
    def get(self, request, reference):
        from apps.secure import dos as dos_svc

        call, actor = self.resolve(request, reference)
        if not actor.has("AGE", "NAV"):
            raise NotVisible()
        return Response({"hints": dos_svc.hints(call), "results": [
            {"reference": d["item"].reference, "state": d["state"], "payload": {k: (v.isoformat() if hasattr(v, "isoformat") else v)
                                                                                  for k, v in d["payload"].items() if k != "revisions"},
             "signed_ship": rep.dt(d["item"].signed_ship_at), "signed_facility": rep.dt(d["item"].signed_facility_at)}
            for d in dos_svc.for_ship_side(call, actor, request=request._request)]})

    @extend_schema(request=JSON, responses=JSON, summary="Ask (action open), amend (amend + reference) or sign (sign + reference + signatory) a declaration of security")
    def post(self, request, reference):
        from apps.secure import dos as dos_svc

        call, actor = self.resolve(request, reference)
        if not actor.has("AGE", "NAV"):
            raise NotVisible()
        data = request.data
        action = data.get("action", "open")
        if action == "open":
            ref, remarks = dos_svc.open_request(call, actor, data, request=request._request)
        elif action == "amend":
            ref, remarks = data.get("reference", ""), dos_svc.amend_ship(call, actor, data.get("reference", ""), data, request=request._request)
        elif action == "sign":
            ref, remarks = data.get("reference", ""), []
            dos_svc.sign_ship(call, actor, ref, signatory=data.get("signatory", ""), request=request._request)
        else:
            raise RuleViolation("action: open, amend or sign.")
        return Response({"reference": ref, "remarks": remarks}, status=201 if action == "open" else 200)


class DosAuthorityView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=JSON, responses=JSON, summary="The facility's side: action ack | amend | sign | refuse | close (security authority; sign needs 2FA)")
    def post(self, request, reference):
        from apps.core import mfa
        from apps.secure import dos as dos_svc

        user = request.user
        if getattr(user, "master", None) is not None:
            raise NotVisible()
        data, port, raw = request.data, user.port, request._request
        action = data.get("action", "")
        remarks = []
        if action == "ack":
            dos_svc.acknowledge(user, port, reference, request=raw)
        elif action == "amend":
            remarks = dos_svc.amend_facility(user, port, reference, data, request=raw)
        elif action == "sign":
            dos_svc.sign_facility(user, port, reference, signatory=data.get("signatory", ""), strong_auth=mfa.request_is_strong(request), request=raw)
        elif action == "refuse":
            dos_svc.refuse(user, port, reference, reason=data.get("reason", ""), request=raw)
        elif action == "close":
            dos_svc.close(user, port, reference, request=raw)
        else:
            raise RuleViolation("action: ack, amend, sign, refuse or close.")
        content = dos_svc.read_for_authority(user, port, reference, request=raw)
        return Response({"reference": reference, "status": content["item"].status, "state": content["state"], "remarks": remarks})


class SecurityLevelView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="security_level_retrieve", responses=JSON, summary="Security level in force in the port, and its history")
    def get(self, request):
        from apps.registry.services import security_level as levels

        actor = port_actor(request.user)
        return Response({"level": actor.port.security_level, "history": [
            {"from": c.from_level, "to": c.to_level, "reason": c.reason, "by": c.set_by_label, "at": rep.dt(c.at), "until": rep.dt(c.valid_until)}
            for c in levels.history(actor.port)]})

    @extend_schema(request=JSON, responses=JSON, summary="Raise or lower the level (security authority, harbour master, port authority; 2FA)")
    def post(self, request):
        from apps.core import mfa
        from apps.registry.services import security_level as levels

        actor = port_actor(request.user, strong_auth=mfa.request_is_strong(request))
        until = request.data.get("valid_until")
        try:
            level = int(request.data.get("level"))
        except (TypeError, ValueError):
            raise RuleViolation("level: 1, 2 or 3.") from None
        valid_until = parse_datetime(str(until)) if until else None
        if until and valid_until is None:
            raise RuleViolation("valid_until: an ISO 8601 date and time is expected.")
        change = levels.set_level(actor, level, request.data.get("reason", ""), valid_until=valid_until)
        return Response({"level": actor.port.security_level, "changed": change is not None}, status=200)


class SecureItemListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="secure_items_list", responses=JSON, summary="N4 items (security authority and harbour master only)")
    def get(self, request):
        from apps.secure import services as n4

        user = request.user
        if getattr(user, "master", None) is not None:
            raise NotVisible()
        items = n4.list_items(user, user.port, request=request._request)
        return Response({"results": [{"reference": i.reference, "kind": i.kind, "status": i.status,
                                      "call": i.call_reference, "vessel": i.vessel_name,
                                      "submitted_at": rep.dt(i.submitted_at), "due_at": rep.dt(i.due_at)} for i in items]})


class SecureItemView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="secure_items_retrieve", responses=JSON, summary="Read an N4 item (access logged nominatively)")
    def get(self, request, reference):
        from apps.secure import services as n4

        user = request.user
        if getattr(user, "master", None) is not None:
            raise NotVisible()
        content = n4.read_item(user, user.port, reference, request=request._request)
        item = content["item"]
        return Response({"reference": item.reference, "kind": item.kind, "status": item.status, "call": item.call_reference,
                         "vessel": item.vessel_name, "submitted_by": item.submitted_by_label,
                         "submitted_at": rep.dt(item.submitted_at), "payload": content["payload"],
                         "decision": content["decision"]})

    @extend_schema(request=JSON, responses=JSON, summary="Decide on an N4 item (SUR, 2FA)")
    def post(self, request, reference):
        from apps.core import mfa
        from apps.secure import services as n4

        user = request.user
        if getattr(user, "master", None) is not None:
            raise NotVisible()
        item = n4.decide(user, user.port, reference, decision=request.data.get("decision", ""),
                         modalities=request.data.get("modalities", ""), strong_auth=mfa.request_is_strong(request),
                         request=request._request)
        return Response({"reference": item.reference, "status": item.status})


# ---------------------------------------------------------------------------- port safety (v1.7)
def _incident_dict(i, *, full: bool = False) -> dict:
    out = {"id": i.pk, "reference": i.reference, "category": i.category, "category_label": i.category_label, "severity": i.severity,
           "status": i.status, "title": i.title, "occurred_at": i.occurred_at, "reported_at": i.reported_at, "late_notice": i.late_notice,
           "call": i.call.reference if i.call_id else None, "vessel": i.vessel_label, "location": i.location,
           "reported_by": i.reporter_label, "notice_due_at": i.notice_due_at, "closed_at": i.closed_at}
    if full:
        out.update({"description": i.description, "details": i.details, "root_cause": i.root_cause, "lessons": i.lessons,
                    "entries": [{"kind": e.kind, "at": e.at, "by": e.by_label, "text": e.text} for e in i.entries.all()],
                    "actions": [_action_dict(a) for a in i.actions.all()]})
    return out


def _action_dict(a) -> dict:
    return {"id": a.pk, "description": a.description, "kind": a.kind, "owner": a.owner_label, "due_date": a.due_date, "status": a.status,
            "overdue": a.overdue, "done_at": a.done_at, "done_note": a.done_note}


def _activity_dict(a, *, full: bool = False, detail: bool = True) -> dict:
    out = {"id": a.pk, "reference": a.reference, "type": a.type.code, "type_name": a.type.name, "family": a.type.family, "domain": a.type.domain,
           "title": a.title, "status": a.status, "starts_at": a.starts_at, "ends_at": a.ends_at, "location": a.location,
           "organiser": a.organiser_label, "confidential": a.type.confidential}
    if full:
        out.update({"objectives": a.objectives, "agenda": a.agenda, "attendance": a.attendance, "minutes": a.minutes,
                    "scenario": a.scenario if detail else None, "evaluation": a.evaluation if detail else None,
                    "guests": [str(o) for o in a.invited_orgs.all()], "actions": [_action_dict(x) for x in a.actions.all()]})
    return out


class IncidentView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="incidents_list", responses=JSON, summary="Incidents the user may read (status, category, severity filters)")
    def get(self, request):
        from apps.safety import incidents as inc

        qs = inc.visible_to(request.user).select_related("call")
        for key in ("status", "category", "severity"):
            if request.query_params.get(key):
                qs = qs.filter(**{key: request.query_params[key]})
        return Response({"results": [_incident_dict(i) for i in qs[:300]]})

    @extend_schema(operation_id="incidents_create", request=JSON, responses=JSON,
                   summary="Declare an incident: category, severity, title, occurred_at, description, details{rubric: value}")
    def post(self, request):
        from apps.safety import catalog
        from apps.safety import incidents as inc

        actor = port_actor(request.user)
        data = request.data
        category = data.get("category", "")
        if category not in catalog.CATEGORY:
            raise RuleViolation("Unknown category.")
        occurred = inc.parse_when(str(data.get("occurred_at", "")), "occurred_at")
        details = inc.parse_details(category, data.get("details") or {})
        kind, result = inc.report(actor, category=category, severity=data.get("severity", ""), title=data.get("title", ""), occurred_at=occurred,
                                  description=data.get("description", ""), call_id=data.get("call") or None, vessel_label=data.get("vessel", ""),
                                  location=data.get("location", ""), details=details)
        if kind == "N4":
            return Response({"filed_in": "security_space", "receipt": result}, status=201)
        return Response(_incident_dict(result, full=True), status=201)


class IncidentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="incidents_read", responses=JSON, summary="One incident with its trail and its actions")
    def get(self, request, pk):
        from apps.safety import incidents as inc

        return Response(_incident_dict(inc.get_visible(request.user, pk), full=True))


class IncidentCategoriesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="incident_categories", responses=JSON, summary="Categories, severities and the rubrics each category asks for")
    def get(self, request):
        from apps.safety import catalog

        return Response({
            "severities": [{"code": s[0], "fr": s[1], "en": s[2], "reference": s[3]} for s in catalog.SEVERITIES],
            "categories": [{"code": c[0], "fr": c[1], "en": c[2], "domain": c[3], "group": c[4], "instruments": c[5], "notice_hours": c[6],
                            "fields": [{"key": f["key"], "section": f["section"], "label": f["label"], "type": f["type"], "choices": [x[0] for x in f["choices"]]}
                                       for f in catalog.fields_for(c[0])]} for c in catalog.CATEGORIES]})


class ActivityView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="activities_list", responses=JSON, summary="Exercises, trainings, audits and meetings the user may read")
    def get(self, request):
        from apps.safety import activities as act

        qs = act.visible_to(request.user)
        for key, field in (("status", "status"), ("family", "type__family"), ("type", "type__code")):
            if request.query_params.get(key):
                qs = qs.filter(**{field: request.query_params[key]})
        return Response({"results": [_activity_dict(a) for a in qs.order_by("starts_at")[:300]]})

    @extend_schema(operation_id="activities_create", request=JSON, responses=JSON, summary="Plan an activity (type code, title, starts_at, location, guests)")
    def post(self, request):
        from apps.safety import activities as act
        from apps.safety import incidents as inc
        from apps.safety.models import ActivityType

        actor = port_actor(request.user)
        data = request.data
        act.ensure_types(actor.port)
        atype = ActivityType.objects.filter(port=actor.port, code=data.get("type", "")).first()
        if atype is None:
            raise RuleViolation("Unknown activity type.")
        starts = inc.parse_when(str(data.get("starts_at", "")), "starts_at")
        ends = inc.parse_when(str(data["ends_at"]), "ends_at") if data.get("ends_at") else None
        activity = act.schedule(actor, type_id=atype.pk, title=data.get("title", ""), starts_at=starts, ends_at=ends, location=data.get("location", ""),
                                call_id=data.get("call") or None, objectives=data.get("objectives", ""), scenario=data.get("scenario", ""),
                                invited_ids=data.get("guests") or None)
        if data.get("convene"):
            act.convene(actor, activity)
        return Response(_activity_dict(activity, full=True, detail=True), status=201)


class ActivityDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="activities_read", responses=JSON, summary="One activity (the scenario and evaluation of a confidential one only for those who may read them)")
    def get(self, request, pk):
        from apps.safety import activities as act

        actor = port_actor(request.user)
        activity = act.get_visible(request.user, pk)
        return Response(_activity_dict(activity, full=True, detail=act.can_read_detail(actor, activity)))


class SafetyComplianceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="safety_compliance", responses=JSON, summary="Where the port stands on each cycle (drills, exercises, committees…)")
    def get(self, request):
        from apps.safety import activities as act
        from apps.safety import incidents as inc

        actor = port_actor(request.user)
        if not (inc.is_manager(actor) or actor.has("SUR")):
            raise NotVisible()
        return Response({"results": [{"type": r["type"].code, "name": r["type"].name, "reference": r["type"].reference, "interval_days": r["type"].interval_days,
                                      "max_gap_days": r["type"].max_gap_days, "state": r["state"], "days_since_last": r["days_since"], "due_on": r["due_on"],
                                      "next_planned": r["next"].starts_at if r["next"] else None} for r in act.compliance(actor.port)]})
