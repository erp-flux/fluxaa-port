"""Words for the codes of the registry that a reader meets on a screen or on a paper.

The side a stop is attributed to is stored as SHIP, SHORE, WEATHER or THIRD on the cause of the interruption. A
reader is never shown the code: the screens and the reports say it in the language of the reader, the papers printed
in French and English say it in both. The exports made for other software (CSV, API) keep the code."""
from __future__ import annotations

from django.utils.translation import pgettext_lazy

STOP_SIDES = {"SHIP": pgettext_lazy("side of a stop", "the ship"), "SHORE": pgettext_lazy("side of a stop", "the shore"),
              "WEATHER": pgettext_lazy("side of a stop", "the weather"), "THIRD": pgettext_lazy("side of a stop", "a third party"),
              "": pgettext_lazy("side of a stop", "not stated")}
# the wording of the papers printed in both languages (time sheet, statement of facts, records of the terminal)
STOP_SIDES_PAPER = {"SHIP": "navire / ship", "SHORE": "terre / shore", "THIRD": "tiers / third party", "WEATHER": "météo / weather"}


def stop_side(code) -> str:
    """SHORE → « la terre »: the side of a stop in the language of the reader; « non précisé » when none is stated."""
    return str(STOP_SIDES.get("" if code in (None, "?") else code, code))


def stop_side_paper(code) -> str:
    """SHORE → « terre / shore », for a paper printed in the two languages; a dash when none is stated."""
    return STOP_SIDES_PAPER.get(code, code or "—")
