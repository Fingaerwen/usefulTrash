"""Ambrosia's look (apps/diet/docs/plan.md AM7.1, AM9, and LK1.8 in docs/plan.md): the suite's black and shades
(usefulShared.look), and the soft half of the suite's mirrored opposites (AM9.1): round corners, a light pink and
one thing sharp and lethal, gold, in the edges and corners. Cards are solid, fading from a pink top-right corner
(LK1.8). Dark only (AM9.5). Text, ticks and the main buttons are never gold or pink.
"""

from functools import cache, partial
from pathlib import Path

import flet as ft

from usefulShared import look as suite
from usefulShared.look import (  # the suite's pieces, used by Ambrosia's screens through here
    Backdrop,
    Form,
    accent,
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

# Ambrosia's shapes (AM9.1): all four corners well rounded, the card's pink from the top right
form = Form(cut=False, corner=24, small=20, button=26, fadeFrom=ft.Alignment.TOP_RIGHT, topEdge=False)
card = partial(suite.card, form=form)
listCard = partial(suite.listCard, form=form)
statTile = partial(suite.statTile, form=form)
pill = partial(suite.pill, form=form)
segments = partial(suite.segments, form=form)
mainButton = partial(suite.mainButton, form=form)
softButton = partial(suite.softButton, form=form)
field = partial(suite.field, form=form)
markFill = partial(suite.markFill, form=form)
indicatorShape = suite.indicatorShape(form=form)

# The shades, darkest first, each leaning a little towards pink under the black and white.
darkShades = {
    "surface": "#000000",
    "surface_container_lowest": "#0A0609",
    "surface_container_low": "#1C1019",  # cards
    "surface_container": "#21131D",
    "surface_container_high": "#2D1828",  # fields, chips, raised parts in a card
    "surface_container_highest": "#3D2036",  # what's picked: a segment
    "outline_variant": "#341C2E",  # hairlines between rows
    "outline": "#6B6B6B",
    "on_surface_variant": "#A6A6A6",
    "on_surface": "#F5F5F5",
    "primary": "#FFFFFF",
    "on_primary": "#000000",
}
# Gold and pink (AM9.2), in the theme's tertiary roles: gold itself (the edge along the tab bar), its pale shine
# (on_tertiary_fixed: the edge's bright point), a soft pink (the picked tab, raised cards, tracks), a card's pink
# corner, and a light pink, also Ambrosia's colour in SideStore's list (tools/iphoneRelease.py).
darkAccents = {"tertiary": "#FFC72C", "on_tertiary": "#000000", "on_tertiary_fixed": "#FFF4B8",
               "tertiary_container": "#7A3A62", "on_tertiary_container": "#FFE3F3",
               "tertiary_fixed": "#45223D", "tertiary_fixed_dim": "#FFB0DA"}


def darkTheme() -> ft.Theme:
    """The one theme: Ambrosia is dark only (AM9.5)."""
    return makeTheme(darkShades, darkAccents)


def goldEdge(vertical: bool = False) -> ft.Container:
    """A razor-thin gold line along the tab bar's top (or the PC view's rail's side), with a pale shine at its
    brightest point, mirrored from Talon's red edge (65% along instead of 35%)."""
    gold, shine = ft.Colors.TERTIARY, ft.Colors.ON_TERTIARY_FIXED
    gradient = ft.LinearGradient(begin=ft.Alignment.TOP_CENTER if vertical else ft.Alignment.CENTER_LEFT,
                                 end=ft.Alignment.BOTTOM_CENTER if vertical else ft.Alignment.CENTER_RIGHT,
                                 colors=[accent(0.12, gold), accent(0.9, gold), accent(1.0, shine), accent(0.9, gold),
                                         accent(0.12, gold)], stops=[0.0, 0.55, 0.65, 0.75, 1.0])
    return ft.Container(width=1.5 if vertical else None, height=None if vertical else 1.5, gradient=gradient)


@cache
def _backdropImages() -> tuple[bytes, bytes] | None:
    return readBackdrop(Path(__file__).with_name("look.dat"))


def backdrop(content: ft.Control, wide: bool = False) -> ft.Control:
    """The screen's background to every edge, with the content on top (wide: the PC view)."""
    return Backdrop(content, _backdropImages(), wide)


def appMark(size: int = 72) -> ft.Container:
    """Ambrosia's sign: a goblet (the food of the gods was drunk too) in a circle of deep pink fading to grey."""
    return ft.Container(ft.Icon(ft.Icons.LOCAL_BAR, size=size * 0.48, color=ft.Colors.TERTIARY), width=size,
                        height=size, border_radius=size / 2, gradient=markFill(), alignment=ft.Alignment.CENTER)
