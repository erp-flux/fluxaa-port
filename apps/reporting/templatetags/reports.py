"""Template helpers of the report centre: rows with their link, figures written for reading."""
from django import template
from django.utils import translation

register = template.Library()
NNBSP = " "


@register.filter
def linked_rows(section):
    links = section.get("links") or []
    return [(row, links[i] if i < len(links) else "") for i, row in enumerate(section["rows"])]


@register.filter
def figure(value):
    """1234.5 → « 1 234,5 » in French, "1,234.5" in English; text is left as it is."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    french = not (translation.get_language() or "fr").lower().startswith("en")
    if isinstance(value, float):
        text = f"{value:,.3f}".rstrip("0").rstrip(".")
    else:
        text = f"{value:,}"
    if french:
        text = text.replace(",", NNBSP).replace(".", ",")
    return text


@register.filter
def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)
