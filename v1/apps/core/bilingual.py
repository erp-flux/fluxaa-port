"""Texts kept in the two languages of the platform.

The journal, the alerts and the notifications store a French and an English text side by side: each reader gets its
own. A label of a choice list (``get_kind_display()``, ``Model.Kind.X.label``) is translated when it is *read* — into
the language of whoever is acting. Put as it is in the two texts, it writes French inside the English one, or the
reverse. ``both()`` reads it once in each language (v1.9)."""
from __future__ import annotations

from django.utils import translation


def in_language(language: str, value) -> str:
    """A lazy label, or what a callable returns, read in one language."""
    with translation.override(language):
        return str(value() if callable(value) else value)


def both(value) -> tuple[str, str]:
    """(French, English) of a lazy label or of a callable such as ``obj.get_kind_display``."""
    return in_language("fr", value), in_language("en", value)
