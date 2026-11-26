"""Demonstration data of version 1.10: a model of the letter of protest published by the port for every issuer of
the form — the wording of the reservations rewritten and completed. The other additions of the version (rows added,
computations, lists, registry entry, signature under reserve, validity in the bill) are met on the demonstration
calls themselves; the tariff lines on the validity of the announcement are loaded with the tariff (``_demo19``)."""
from __future__ import annotations


def load(port, calls: dict) -> list[str]:
    from apps.registry.models import FormTemplate
    from apps.registry.services.forms import fill

    call = calls.get("A")
    if call is None:
        return []
    named = {
        "reservations[0]": ("La présente lettre ne constitue ni une reconnaissance de responsabilité ni une renonciation à un droit ; elle est adressée sous toutes réserves.",
                            "This letter is neither an admission of liability nor a waiver of any right; it is addressed under full reservation of rights."),
        "reservations[+]": [("Nous vous invitons à la contresigner pour réception et nous réservons le droit de la compléter au vu des documents définitifs de l'escale (time sheet, certificats de quantité et de qualité).",
                             "Kindly countersign it for receipt; we reserve the right to supplement it in the light of the final documents of the call (time sheet, certificates of quantity and quality).")],
    }
    values = fill.named_values(call, "PROTEST", named, fill.FULL, fill.port_tz(call))
    name = "Réserves étendues (modèle du port, démo)" if port.default_language != "en" else "Extended reservations (port model, demo)"
    FormTemplate.objects.update_or_create(port=port, organization=None, code="PROTEST", name=name,
                                          defaults={"values": values, "author_label": "FLUXAA (démo)", "is_active": True, "is_default": False})
    return [f"1.10 — a model of the letter of protest is published by the port (“{name}”); tariff lines PD-05 and PD-06 bill the validity of the announcement."]
