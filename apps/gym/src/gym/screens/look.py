"""The look (plan 12c, LK1.1 to LK1.5, LK1.8): black and shades of black and grey, with red in the edges and
corners, Talon as the hard half of the suite's mirrored opposites (LK1.4): corners cut. Dark only (LK1.5): black
underneath, solid charcoal cards with a blood-red undertone (LK1.8), lighter shades for what's raised or picked,
white for what matters. The red stays behind the content (LK1.3): cards fading from a red top-left corner with a
thin red top edge, the picked tab, progress tracks, the fill under a chart and the edge of the tab bar. Text,
ticks and the main buttons are never red. Everything takes its shade from the theme's colour roles below.

Only characters the built-in font has are written on screen (no ✓ ▾ ↑ ✎): icons stand in for them, because
the PC view ships without fallback fonts and would draw boxes (LK1.2).
"""

from functools import cache, partial
from pathlib import Path

import flet as ft

from usefulShared import look as suite
from usefulShared.look import (  # the suite's pieces, used by Talon's screens through here
    Backdrop,
    Form,
    accentEdge,
    big,
    chartFade,
    chevron,
    dot,
    faint,
    gap,
    grow,
    hairline,
    haloed,
    header,
    heading,
    iconButton,
    indicator,
    label,
    listRow,
    makeTheme,
    pagePadding,
    quiet,
    readBackdrop,
    screen,
    screenEdge,
    tapSize,
    title,
    track,
)

# Talon's shapes (LK1.4): two corners cut, the card's red from the top left, a thin red line along each card's top
form = Form(cut=True, corner=14, small=7, button=10, fadeFrom=ft.Alignment.TOP_LEFT, topEdge=True)
card = partial(suite.card, form=form)
listCard = partial(suite.listCard, form=form)
statTile = partial(suite.statTile, form=form)
pill = partial(suite.pill, form=form)
segments = partial(suite.segments, form=form)
mainButton = partial(suite.mainButton, form=form)
softButton = partial(suite.softButton, form=form)
field = partial(suite.field, form=form)
markFill = partial(suite.markFill, form=form)
shaped = partial(suite.shaped, form=form)
indicatorShape = suite.indicatorShape(form=form)

redEdge = accentEdge  # the sharp red line along the tab bar (LK1.3)

# The shades, darkest first. Each is a theme colour role, so controls use them by name
# (ft.Colors.SURFACE_CONTAINER_LOW and so on). Under the black and white, every shade leans a little towards red
# (LK1.3).
darkShades = {
    "surface": "#000000",  # underneath everything
    "surface_container_lowest": "#090506",
    "surface_container_low": "#170D0F",  # cards
    "surface_container": "#1D1113",
    "surface_container_high": "#281719",  # fields, chips, raised parts in a card
    "surface_container_highest": "#351E21",  # what's picked: a segment
    "outline_variant": "#2D1A1C",  # hairlines between rows
    "outline": "#6B6B6B",  # faint text and idle icons
    "on_surface_variant": "#A6A6A6",  # secondary text
    "on_surface": "#F5F5F5",  # text
    "primary": "#FFFFFF",  # what matters: ticks, the main button, chart lines
    "on_primary": "#000000",
}
# The reds (LK1.3), in the theme's tertiary roles, which nothing else uses: the red itself (the edges, the rest
# timer's bar), deep red (the picked tab, raised cards, progress tracks), a card's red corner, and the brightest
# red, also Talon's colour in SideStore's list (tools/iphoneRelease.py).
darkReds = {"tertiary": "#E3242B", "on_tertiary": "#000000", "tertiary_container": "#4A0D13",
            "on_tertiary_container": "#FFDADB", "tertiary_fixed": "#2A0C10", "tertiary_fixed_dim": "#FF2633"}


def darkTheme() -> ft.Theme:
    """The one theme: Talon is dark only (LK1.5)."""
    return makeTheme(darkShades, darkReds)


@cache
def _backdropImages() -> tuple[bytes, bytes] | None:
    return readBackdrop(Path(__file__).with_name("look.dat"))


def backdrop(content: ft.Control, wide: bool = False) -> ft.Control:
    """The screen's background to every edge, with the content on top (wide: the PC view)."""
    return Backdrop(content, _backdropImages(), wide)
