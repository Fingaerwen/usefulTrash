"""An exercise's how-to on a screen of its own (SC7.2), laid over the one it was opened from (Today, or History's
day editor), on the same background:

    X  Bench Press
       "pause at bottom"                     the plan's one-line cue
    ┌ SETUP                                ┐
    └ Flat bench in a rack; bar at …       ┘
    ┌ HOW TO                               ┐
    │ 1. Lie back with your eyes under …   │
    └ 2. …                                 ┘
    ┌ FORM                                 ┐
    └ • Shoulder blades squeezed …         ┘

X at the top left closes it, and it scrolls when it's long. The screen underneath stays as it was, scrolled to
the same place, with its rest timer still running."""

import flet as ft

from gym.screens.look import card, header, iconButton, label, quiet, screen

textSize = 16  # a little bigger than a card's text, for reading between sets


@ft.component
def HowToScreen(app, exercise):
    """exercise is handed over, not read from the model here: closing clears the model's, and Flet may redraw this
    screen once more before the root takes it away."""
    close = iconButton(ft.Icons.CLOSE, "Close the how-to", lambda e: app.closeHowTo())
    parts: list[ft.Control] = [header(exercise.name, f"“{exercise.notes}”" if exercise.notes else None,
                                      leading=close)]
    if exercise.setup:
        parts.append(section("Setup", [ft.Text(exercise.setup, size=textSize)]))
    if exercise.howTo:
        parts.append(section("How to", [numbered(f"{number}.", step)
                                        for number, step in enumerate(exercise.howTo, start=1)]))
    if exercise.form:
        parts.append(section("Form", [numbered("•", cue) for cue in exercise.form]))
    if not (exercise.setup or exercise.howTo or exercise.form):
        parts.append(card(quiet("Your plan has no how-to for this exercise.", size=15)))
    return screen(parts)


def section(name: str, lines: list[ft.Control]) -> ft.Card:
    return card(ft.Column([label(name), *lines], spacing=10))


def numbered(mark: str, text: str) -> ft.Row:
    """One step or cue. A long one wraps under its own text, not under the mark."""
    return ft.Row([ft.Text(mark, size=textSize, width=24, color=ft.Colors.ON_SURFACE_VARIANT),
                   ft.Text(text, size=textSize, expand=True)],
                  spacing=4, vertical_alignment=ft.CrossAxisAlignment.START)
