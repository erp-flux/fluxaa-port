"""One stylesheet is read by every page. A section written for a new screen must not restyle an older one by
reusing its class names: in 1.9 the board of the planning page did it to the 72-hour plan of the dashboard (.plan,
.plan-row, .plan-bar, .plan-now) and flattened it against the margin — the pages answered, every check passed, and
only a look at the screen saw it. These two tests keep the two drawings apart."""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from .test_web import login

STYLESHEET = Path(settings.BASE_DIR) / "static" / "css" / "fluxaa.css"
BANNER = re.compile(r"^/\* -{3,}")  # a section opens with a comment drawn as a line of dashes


def _declarations(text: str) -> dict[str, list[tuple[int, int]]]:
    """Every selector written outside an at-rule, with the section and the line where it is declared."""
    sections, current = [], 0
    for line in text.split("\n"):
        if BANNER.match(line):
            current += 1
        sections.append(current)
    bare = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    found: dict[str, list[tuple[int, int]]] = defaultdict(list)
    stack: list[bool] = []  # True for an at-rule (@media, @supports, @font-face…)
    start = 0
    for index, char in enumerate(bare):
        if char == "{":
            selector = " ".join(bare[start:index].split())
            at_rule = selector.startswith("@")
            if not at_rule and not any(stack):
                line = bare.count("\n", 0, index)
                for part in selector.split(","):
                    if part.strip():
                        found[part.strip()].append((sections[line], line + 1))
            stack.append(at_rule)
            start = index + 1
        elif char == "}":
            if stack:
                stack.pop()
            start = index + 1
    return found


@pytest.mark.parametrize("sheet", [STYLESHEET, STYLESHEET.with_name("fluxaa-v1.css")], ids=["version 2", "version 1"])
def test_no_section_of_the_stylesheet_restyles_a_selector_of_another_section(sheet):
    text = sheet.read_text(encoding="utf-8")
    declared = _declarations(text)
    assert len(declared) > 300, "the stylesheet was not read as expected"
    twice = {selector: [line for _, line in places] for selector, places in declared.items()
             if len({section for section, _ in places}) > 1}
    assert not twice, (
        "declared in two sections of static/css/fluxaa.css — the later one restyles every page that uses the "
        f"earlier one; say what differs under a class of its own: {twice}")


def test_the_planning_board_says_what_differs_under_its_own_class(world, client):
    """The board of the planning page and the 72-hour plan of the dashboard share .plan, .plan-row, .plan-bar and
    .plan-now: the board's own rules are written under .planboard, a class the dashboard does not carry."""
    declared = _declarations(STYLESHEET.read_text(encoding="utf-8"))
    board_from = min(line for selector, places in declared.items() if selector.startswith(".planboard") for _, line in places)
    stray = {selector: lines for selector, places in declared.items()
             if any(name in selector for name in (".plan-row", ".plan-bar", ".plan-now")) and "planboard" not in selector
             and (lines := [line for _, line in places if line > board_from])}
    assert not stray, f"rules of the planning board written without .planboard — they reach the dashboard: {stray}"
    login(client, world, "CAP")
    board = client.get(reverse("planning:plan")).content.decode()
    assert 'class="section plan planboard"' in board
    dashboard = client.get(reverse("registry:dashboard")).content.decode()
    assert 'class="plan"' in dashboard and "planboard" not in dashboard
