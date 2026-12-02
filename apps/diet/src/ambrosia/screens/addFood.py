"""Adding food (apps/diet/docs/plan.md 4a, 4b, AM2.2–AM2.4, AM5.2), as sketched in the design round:

    ←  Add to Lunch                 Add: Scan · Search · Recent (the PC view: search and a typed barcode)
    ┌ Protein shake  30 g of your powder · 24 g protein · 120 kcal   + ┐   premade (AM12.3), screens/shake.py
    ┌ Copy a meal    Log another day's meal again                    › ┐   (AM14.2)
    [ Search foods: chicken breast ]
    YOUR FOODS        Chicken breast strips…       112 kcal · … · eaten 12 times   +
    GENERIC (FINELI, OFFLINE)                      Chicken breast with skin … · Broileri, rintaleike, nahkoineen
    PACKAGED (OPEN FOOD FACTS)                     Kanafilee · Pouttu …  (phone only)

    ←  Chicken breast strips without skin          How much: Grams · Servings · Part of the pack
    [ 200 ]  100 g  150 g  200 g  250 g            THIS ADDS 224 kcal · P 45 g · F 4 g · C 0 g
    Breakfast  Lunch  Dinner  Snacks               [ + Add to Lunch ]   (something logged: [ Save ] [ Delete ])

    ←  Type it from the label                     name, brand, per 100 g (or ml), serving and pack size

    ←  Copy into Lunch                            the last 14 days' meals, newest first, Lunch first in a day
    ┌ Yesterday · Lunch            553 kcal · 54 g protein   ⧉ ┐   a tap logs the same foods and amounts
    │ Chicken breast strips without skin 200 g · Rice 250 g     │
"""

import flet as ft

from ambrosia.model import Found
from ambrosia.rules.foods import FoodProblem, PastMeal, copyDays, gramsFor, mealNames, packText
from ambrosia.screens.common import Notice, backButton, dayText, dayWords, kcalText, shortDay
from ambrosia.sources.genericFoods import credit as genericCredit
from ambrosia.sources.openFoodFacts import credit as packagedCredit
from ambrosia.sources.sKaupat import credit as shopCredit
from ambrosia.screens.look import (
    card,
    faint,
    field,
    header,
    label,
    listCard,
    listRow,
    mainButton,
    pill,
    quiet,
    screen,
    segments,
    softButton,
    statTile,
)


def _forWhen(app, model) -> str | None:
    date = model.addDate
    return None if date is None or date == app.localToday() else dayText(date)


@ft.component
def AddScreen(app, model):
    meal = mealNames.get(model.addMeal, "")
    parts: list[ft.Control] = [header(f"Add to {meal}", _forWhen(app, model), leading=backButton(app)),
                               Notice(app, model), shakeCard(app, model), copyCard(app)]
    if app.mode == "phone":
        parts.append(segments([("scan", "Scan"), ("search", "Search"), ("recent", "Recent")], model.addMode,
                              app.setAddMode))
    mode = model.addMode if app.mode == "phone" else "search"
    if mode == "scan":
        parts += [ScanPart(app, model)]
    elif mode == "recent":
        parts += [label("Recent"), RecentCard(app, model.recent) if model.recent
                  else faint("Nothing eaten yet: search or scan a food first.")]
    else:
        parts += [SearchPart(app, model)]
        if app.mode == "pc":
            parts.append(BarcodePart(app))
    parts.append(ft.Row([faint("Not there?"), ft.TextButton("Type it from the label", on_click=lambda e: app.typeLabel(
        "Type it from the pack's label, per 100 g (or 100 ml). It's saved as one of your foods."))], spacing=0))
    credits = f"{genericCredit} {packagedCredit}" + (f" {shopCredit}" if app.mode == "phone" else "")
    parts.append(faint(credits, size=11))  # what their licences ask for, and where scans come from (AM13.5)
    return screen(parts)


def shakeCard(app, model) -> ft.Container:
    """The premade protein shake (AM12.3), one tap from any meal's +."""
    values = model.shakeValues
    return listCard([listRow(ft.Row([
        ft.Icon(ft.Icons.LOCAL_DRINK_OUTLINED, size=24, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Column([ft.Text("Protein shake", size=15, weight=ft.FontWeight.W_600),
                   faint(f"{values.powderG:g} g of your powder · {values.proteinG:g} g protein · "
                         f"{values.kcal:g} kcal")], spacing=2, expand=True),
        ft.Icon(ft.Icons.ADD, size=20, color=ft.Colors.OUTLINE)], spacing=14),
        on_click=lambda e: app.openShake(), tooltip="Add a protein shake")])


def copyCard(app) -> ft.Container:
    """Copy a meal (AM14.2): another day's meal, the same foods and amounts, into this one."""
    return listCard([listRow(ft.Row([
        ft.Icon(ft.Icons.CONTENT_COPY_OUTLINED, size=22, color=ft.Colors.ON_SURFACE_VARIANT),
        ft.Column([ft.Text("Copy a meal", size=15, weight=ft.FontWeight.W_600),
                   faint("Log another day's meal again")], spacing=2, expand=True),
        ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=ft.Colors.OUTLINE)], spacing=14),
        on_click=lambda e: app.openCopy(), tooltip="Copy a meal from another day")])


@ft.component
def CopyScreen(app, model):
    """Copy a meal (AM14.2): the meals of the last 14 days, newest first and the meal being added to first in a day,
    each once. A tap logs the same foods and amounts into the meal and day you came from."""
    meal = mealNames.get(model.addMeal, "")
    today = app.localToday()
    parts: list[ft.Control] = [header(f"Copy into {meal}", _forWhen(app, model), leading=backButton(app)),
                               Notice(app, model)]
    if not model.copyMeals:
        parts.append(faint(f"Nothing eaten in the last {copyDays} days to copy."))
    for past in model.copyMeals:
        parts.append(pastMealCard(app, past, today))
    return screen(parts)


def pastMealCard(app, past: PastMeal, today) -> ft.Container:
    """One meal to copy: its day and meal, its kcal and protein, and what was in it."""
    words = dayWords(past.date, today)
    when = words.capitalize() if words in ("today", "yesterday", "tomorrow") else shortDay(past.date)
    name = mealNames[past.meal]

    async def copy(e):
        await app.copyMeal(past)

    foods = [ft.Row([ft.Text(entry.title, size=13, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                     faint(entry.shortAmount)], spacing=8) for entry in past.entries]
    return listCard([listRow(ft.Column([
        ft.Row([ft.Column([ft.Text(f"{when} · {name}", size=15, weight=ft.FontWeight.W_600),
                           faint(f"{kcalText(past.values.kcal)} · {past.values.proteinG:.0f} g protein")],
                          spacing=2, expand=True),
                ft.Icon(ft.Icons.CONTENT_COPY_OUTLINED, size=20, color=ft.Colors.OUTLINE)], spacing=10),
        *foods], spacing=6), on_click=copy, tooltip=f"Copy {when} · {name}")])


def resultsCard(app, found: tuple[Found, ...]) -> ft.Container:
    return listCard([
        listRow(ft.Row([ft.Column([ft.Text(item.title, size=14, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                   faint(item.detail)], spacing=2, expand=True),
                        ft.Icon(ft.Icons.ADD, size=20, color=ft.Colors.OUTLINE)]),
                on_click=lambda e, item=item: app.pickFound(item), tooltip=f"Add {item.title}")
        for item in found])


@ft.component
def RecentCard(app, recent: tuple[Found, ...]):
    """Recent foods: "again" has the same amount as last time in one tap. The row opens How much."""
    def again(item: Found):
        async def tap(e):
            await app.again(item)
        return tap

    return listCard([
        listRow(ft.Row([ft.Column([ft.Text(item.title, size=14, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                   faint(item.detail)], spacing=2, expand=True),
                        softButton(f"{item.last.shortAmount} again", again(item), tooltip=f"{item.title}: the same again")
                        if item.last else ft.Container(visible=False)], spacing=8),
                on_click=lambda e, item=item: app.pickFound(item), tooltip=f"Add {item.title}")
        for item in recent])


@ft.component
def SearchPart(app, model):
    async def search(e):
        await app.search(model.searchWords)

    results = model.results
    searchField = field("Search foods", model.searchWords, lambda e: app.typeSearch(e.control.value), expand=True,
                        number=False)
    searchField.on_submit = search
    parts: list[ft.Control] = [ft.Row([searchField, softButton("Search", search, icon=ft.Icons.SEARCH)], spacing=8)]
    if results is None:
        return ft.Column(parts, spacing=12)
    sections = [("Your foods", results.yours), ("Generic (Fineli, offline)", results.generic)]
    if app.mode == "phone":
        sections.append(("Packaged (Open Food Facts)", results.packaged))
    for title, found in sections:
        if found:
            parts += [label(title), resultsCard(app, found)]
    if results.packagedNote and app.mode == "phone":
        parts += [label("Packaged (Open Food Facts)") if not results.packaged else ft.Container(visible=False),
                  faint(results.packagedNote)]
    if not (results.yours or results.generic or results.packaged or results.packagedNote):
        parts.append(faint("Nothing found."))
    return ft.Column(parts, spacing=12)


@ft.component
def ScanPart(app, model):
    async def scan(e):
        await app.scan()

    return ft.Column([
        card(ft.Column([ft.Icon(ft.Icons.QR_CODE_SCANNER, size=44, color=ft.Colors.TERTIARY),
                        quiet("Point the camera at the barcode. Your own foods are found without the internet.",
                              size=14, text_align=ft.TextAlign.CENTER),
                        mainButton("Scan a barcode", scan, icon=ft.Icons.CAMERA_ALT, disabled=bool(model.busy))],
                       spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER), padding=20),
        quiet(model.busy) if model.busy else ft.Container(visible=False),
        BarcodePart(app),
    ], spacing=12)


@ft.component
def BarcodePart(app):
    """A barcode typed from the pack: the PC view's way in, and the phone's when the camera can't read it."""
    typed, setTyped = ft.use_state("")

    async def lookUp(e):
        await app.useBarcode(typed)

    return ft.Row([field("Or type the barcode", typed, lambda e: setTyped(e.control.value), expand=True),
                   softButton("Look up", lookUp)], spacing=8)


@ft.component
def AmountScreen(app, model):
    """How much (AM2.4): grams, millilitres on a food per 100 g (AM17.1), servings or part of the pack, what it adds,
    and the meal. Millilitres offers glasses, cans and bottles: 100, 250, 330 and 500 ml. A scanned weighed pack
    adds Whole pack with its weight from the barcode (AM11.1). Something you logged opens here too (AM12.2), with
    Save and Delete, or only to look at on a day the phone can't edit any more."""
    picked = model.picked
    portion, setPortion = ft.use_state(picked.portion if picked else "grams")  # hooks first, always (Flet's rule)
    typed, setTyped = ft.use_state(f"{picked.count:g}" if picked else "100")
    meal, setMeal = ft.use_state(picked.meal if picked else "lunch")
    if picked is None:
        return screen([])
    food = picked.food
    unit = food.unit
    choices = [("grams", "Grams"), ("millilitres", "Millilitres")] if unit == "g" else [("grams", "Millilitres")]
    inMl = portion == "millilitres" or (portion == "grams" and unit == "ml")  # an amount typed in ml (AM17.1)
    if food.servingG:
        choices.append(("servings", "Servings"))
    if food.packG:
        choices.append(("pack", "Part of the pack"))

    def choose(kind: str) -> None:
        setPortion(kind)
        setTyped({"grams": "100", "millilitres": "100", "servings": "1", "pack": "1"}[kind])

    try:
        count = float(typed.replace(",", "."))
        grams = gramsFor(food, portion, count)
        adds = food.per100.scaled(grams)
        addsText = statTile("This entry" if picked.logId else "This adds", f"{adds.kcal:,.0f} kcal",
                            f"P {adds.proteinG:.0f} g · F {adds.fatG:.0f} g · C {adds.carbsG:.0f} g"
                            + ("" if portion in ("grams", "millilitres") else f" · {grams:g} {unit}"),
                            expand=False, size=26)
    except (ValueError, FoodProblem) as problem:
        count, addsText = None, faint(str(problem) if isinstance(problem, FoodProblem) else "Type a number.")
    quick = {"grams": [(f"{value} g", str(value)) for value in (50, 100, 150, 200, 250)],
             "millilitres": [(f"{value} ml", str(value)) for value in (100, 250, 330, 500)],  # glasses, cans, bottles
             "servings": [(f"{value}", str(value)) for value in (1, 2, 3)],
             "pack": [(packText(value).replace(" of the pack", "").replace(" the pack", ""), f"{value:g}")
                      for value in (0.25, 0.5, 1)]}["millilitres" if inMl else portion]
    quickPills = [pill(text, typed == value, on_click=lambda e, value=value: setTyped(value)) for text, value in quick]
    if picked.weighedG:  # a weighed pack's weight from its barcode, only when you tap it (AM11.1)
        weighed = f"{picked.weighedG:g}"

        def wholePack(e) -> None:
            setPortion("grams")
            setTyped(weighed)

        quickPills.append(pill(f"Whole pack · {weighed} {unit}", portion == "grams" and typed == weighed,
                               on_click=wholePack))

    async def save(e):
        if count is not None:
            await app.saveAmount(portion, count, meal)

    async def delete(e):
        await app.deleteOpened()

    v = food.per100
    top = header(food.title, f"{v.kcal:.0f} kcal · P {v.proteinG:g} · F {v.fatG:g} · C {v.carbsG:g} per 100 {unit}",
                 leading=backButton(app))
    if picked.readOnly:
        return screen([top, quiet(f"{mealNames[picked.meal]} · {dayText(picked.date)}", size=14), addsText,
                       faint("Read only: the phone edits the last 7 days, the PC view edits any day.")])
    buttons = (ft.Row([mainButton("Save", save, icon=ft.Icons.CHECK, disabled=count is None, expand=True),
                       softButton("Delete", delete, icon=ft.Icons.DELETE_OUTLINE)], spacing=8) if picked.logId else
               mainButton(f"Add to {mealNames[meal]}", save, icon=ft.Icons.ADD, disabled=count is None))
    return screen([
        top,
        quiet(dayText(picked.date), size=14) if picked.logId else ft.Container(visible=False),
        Notice(app, model),
        segments(choices, portion, choose) if len(choices) > 1 else ft.Container(visible=False),
        field({"grams": "Grams" if unit == "g" else "Millilitres", "millilitres": "Millilitres", "servings": "Servings",
               "pack": "Packs (0.5 = half)"}[portion], typed,
              lambda e: setTyped(e.control.value)),
        ft.Row(quickPills, spacing=6, wrap=True),
        addsText,
        label("Meal"),
        ft.Row([pill(mealNames[option], option == meal, on_click=lambda e, option=option: setMeal(option))
                for option in app.mealsOffered(picked.date, picked.meal)], spacing=6, wrap=True),
        ft.Container(height=4),
        buttons,
    ])


@ft.component
def LabelScreen(app, model):
    """Typing a food from its label (AM2.3), once: the next scan of its barcode finds it."""
    draft = model.label
    keys = ("name", "brand", "kcal", "proteinG", "fatG", "carbsG", "servingG", "packG", "unit")
    values, setValues = ft.use_state({key: getattr(draft, key) if draft else "" for key in keys})
    if draft is None:
        return screen([])

    def setter(key: str):
        return lambda e: setValues({**values, key: e.control.value})

    async def save(e):
        await app.saveLabel(values)

    unit = values["unit"]
    return screen([
        header("Type it from the label", leading=backButton(app)),
        quiet(draft.why, size=14),
        Notice(app, model),
        field("Name", values["name"], setter("name"), number=False),
        field("Brand (optional)", values["brand"], setter("brand"), number=False),
        ft.Row([label(f"Per 100 {unit}"), ft.Container(expand=True),
                pill("g", unit == "g", on_click=lambda e: setValues({**values, "unit": "g"})),
                pill("ml", unit == "ml", on_click=lambda e: setValues({**values, "unit": "ml"}))], spacing=6),
        ft.Row([field("kcal", values["kcal"], setter("kcal"), expand=True),
                field("Protein g", values["proteinG"], setter("proteinG"), expand=True)], spacing=12),
        ft.Row([field("Fat g", values["fatG"], setter("fatG"), expand=True),
                field("Carbs g", values["carbsG"], setter("carbsG"), expand=True)], spacing=12),
        label("Sizes (optional)"),
        ft.Row([field(f"Serving {unit}", values["servingG"], setter("servingG"), expand=True),
                field(f"Pack {unit}", values["packG"], setter("packG"), expand=True)], spacing=12),
        faint(f"Barcode {draft.barcode}") if draft.barcode else ft.Container(visible=False),
        ft.Container(height=4),
        mainButton("Save and choose the amount", save),
    ])
