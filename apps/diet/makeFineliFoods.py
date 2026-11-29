"""Cuts Fineli, the Finnish food composition database, down to what Ambrosia needs (apps/diet/docs/plan.md 4d,
AM13.3): each food's Fineli number (its FOODID, so a food you've used keeps its ID when Fineli publishes new data),
its English and Finnish names, whether Fineli files it as a dish, whether its name holds a brand or product name,
how many of Fineli's recipes use it (the search's measure of how common a food is), and kcal, protein, fat and carbs
per 100 g. Writes src/ambrosia/data/fineliFoods.tsv.gz, bundled with the app.
Fineli replaced USDA's generic foods on 2026-11-29 (makeGenericFoods.py until then).

Fineli's open data is © THL, the Finnish Institute for Health and Welfare, under Creative Commons Attribution 4.0.
The app credits it and says what was changed: energy is in kcal, worked out from Fineli's kJ (÷ 4.184). Carbs are
Fineli's available carbohydrate (CHOAVL), fibre not included, as on EU labels. Names are in sentence case. Only
these four values are kept. Left out: baby foods and infant formulas (as USDA's baby foods were, AM5.3), the foods
THL has archived ("(ARC)" in front of the name, products and values no longer kept up to date), and any without all
four values or with values Ambrosia refuses (ambrosia/rules/foods.py checkValues). The zip is read as it is, nothing
is extracted.

Usage (on the PC, from the repo root), with Fineli's basic open data package ("Fineli_Rel20", from
https://fineli.fi/fineli/en/avoin-data, saved in a browser since the site refuses scripts):
  python3 -I apps/diet/makeFineliFoods.py <the Fineli_Rel20 zip>
"""

import csv
import gzip
import io
import re
import sys
import zipfile
from pathlib import Path

outputPath = Path(__file__).resolve().parent / "src" / "ambrosia" / "data" / "fineliFoods.tsv.gz"

components = {"ENERC": "kJ", "PROT": "proteinG", "FAT": "fatG", "CHOAVL": "carbsG"}  # all per 100 g
leftOutUses = {"BABYFTOT", "MMILK"}  # Fineli's food use classes: babyfood, infant formulas and human milk
archived = "(ARC)"
kJPerKcal = 4.184
# Short words that are abbreviations, kept in capitals: HK and AB are a meat brand and a yoghurt, VL is low-lactose.
abbreviations = {"HK", "AB", "VL", "UHT", "PKU", "LU", "MSC", "BBQ", "XL", "A+"}
spelled = {"MCDONALD'S": "McDonald's", "K-MENU": "K-Menu"}
# Proper adjectives in the English names, which start with a capital wherever they are.
properWords = {"FINNISH", "KARELIAN", "SWEDISH", "NORWEGIAN", "DANISH", "ICELANDIC", "ESTONIAN", "RUSSIAN", "GERMAN",
               "FRENCH", "ITALIAN", "SPANISH", "GREEK", "TURKISH", "BULGARIAN", "HUNGARIAN", "POLISH", "DUTCH",
               "ENGLISH", "IRISH", "SCOTTISH", "AMERICAN", "MEXICAN", "CHINESE", "JAPANESE", "THAI", "INDIAN",
               "ASIAN", "NORDIC", "SCANDINAVIAN", "MEDITERRANEAN", "CAESAR", "WALDORF", "BOLOGNESE", "LAPPISH"}
_word = re.compile(r"[0-9A-ZÅÄÖÜÉÈÁÀÑ'&+.-]*[A-ZÅÄÖÜÉÈÁÀÑ][0-9A-ZÅÄÖÜÉÈÁÀÑ'&+.-]*")


def _rows(archive: zipfile.ZipFile, fileName: str):
    """A file of the package as rows. Fineli's files are Windows-1252 text with ";" between columns."""
    member = next(name for name in archive.namelist() if name.rsplit("/", 1)[-1] == fileName)
    return csv.DictReader(io.StringIO(archive.read(member).decode("cp1252")), delimiter=";")


def _number(text: str) -> float | None:
    """Fineli writes decimals with a comma ("1698,30"). Empty is missing."""
    text = text.strip().replace(",", ".")
    try:
        return float(text) if text else None
    except ValueError:
        return None


def readable(name: str, otherName: str) -> tuple[str, bool]:
    """A Fineli name, all in capitals, in sentence case, and whether it names a brand or product. A part after the
    first comma whose every word is also in the food's name in the other language is a name, like a brand (Fazer,
    Saarioinen), a product (Reissumies Kaura) or a Finnish word kept in English (Maalaisleipä), so its words start
    with a capital. Abbreviations stay in capitals, micrograms read µg, and vitamin d reads vitamin D."""
    otherWords = set(_word.findall(otherName.upper()))
    parts, named = [], False
    for index, part in enumerate(name.strip().split(",")):
        words = _word.findall(part)
        proper = index > 0 and bool(words) and all(word in otherWords for word in words)
        named = named or proper

        def cased(found: re.Match, proper: bool = proper) -> str:
            word = found.group(0)
            if word in abbreviations:
                return word
            if word in spelled:
                return spelled[word]
            if word == "UG":
                return "µg"
            return word[:1] + word[1:].lower() if proper or word in properWords else word.lower()

        parts.append(_word.sub(cased, part))
    text = ",".join(parts)
    text = re.sub(r"\b(vitamin|vitamins) ([a-z])\b", lambda found: f"{found.group(1)} {found.group(2).upper()}", text)
    text = re.sub(r"\b([a-z])-(vitamiini|vitamiinia|vitamiineja|vitamiinit|vit)\b", lambda found:
                  f"{found.group(1).upper()}-{found.group(2)}", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:1].upper() + text[1:], named


def foods(path: str) -> tuple[list[dict], dict[str, int]]:
    """Fineli's foods as Ambrosia keeps them, and how many were left out for each reason."""
    from ambrosia.rules.foods import FoodProblem, Values, checkValues

    with zipfile.ZipFile(path) as archive:
        english = {row["FOODID"]: row["FOODNAME"] for row in _rows(archive, "foodname_EN.csv")}
        finnish = {row["FOODID"]: row["FOODNAME"] for row in _rows(archive, "foodname_FI.csv")}
        values: dict[str, dict[str, float | None]] = {}
        for row in _rows(archive, "component_value.csv"):
            if row["EUFDNAME"] in components:
                values.setdefault(row["FOODID"], {})[components[row["EUFDNAME"]]] = _number(row["BESTLOC"])
        recipes: dict[str, set[str]] = {}
        for row in _rows(archive, "contribfood.csv"):  # a recipe's rows: the dish, and a food it uses
            recipes.setdefault(row["CONFDID"], set()).add(row["FOODID"])
        units = {row["EUFDNAME"]: row["COMPUNIT"] for row in _rows(archive, "component.csv")}
        if [units.get(code) for code in components] != ["KJ", "G", "G", "G"]:
            raise SystemExit(f"Unexpected units in component.csv: {units}")
        kept, leftOut = [], {"baby food": 0, "archived": 0, "values missing": 0, "values refused": 0}
        for food in _rows(archive, "food.csv"):
            foodId = food["FOODID"]
            name, nameFi = english.get(foodId, "").strip(), finnish.get(foodId, "").strip()
            known = values.get(foodId, {})
            if food["FUCLASSP"] in leftOutUses or food["FUCLASS"] in leftOutUses:
                leftOut["baby food"] += 1
                continue
            if name.startswith(archived) or nameFi.startswith(archived):
                leftOut["archived"] += 1
                continue
            if not name or not nameFi or None in (known.get(key) for key in ("kJ", "proteinG", "fatG", "carbsG")):
                leftOut["values missing"] += 1
                continue
            per100 = Values(round(known["kJ"] / kJPerKcal, 1), round(known["proteinG"], 2), round(known["fatG"], 2),
                            round(known["carbsG"], 2))
            try:
                checkValues(per100)
            except FoodProblem:
                leftOut["values refused"] += 1
                continue
            readableName, named = readable(name, nameFi)
            readableFi, _ = readable(nameFi, name)
            kept.append({"fineliId": int(foodId), "name": readableName, "nameFi": readableFi,
                         "dish": food["FOODTYPE"] != "FOOD", "named": named, "uses": len(recipes.get(foodId, ())),
                         "values": per100})
    return kept, leftOut


def main(path: str) -> None:
    kept, leftOut = foods(path)
    lines = ["fineliId\tname\tnameFi\tdish\tnamed\tuses\tkcal\tproteinG\tfatG\tcarbsG"]
    for food in sorted(kept, key=lambda item: item["fineliId"]):
        per100 = food["values"]
        lines.append("\t".join(str(part) for part in (
            food["fineliId"], food["name"], food["nameFi"], int(food["dish"]), int(food["named"]), food["uses"],
            f"{per100.kcal:g}", f"{per100.proteinG:g}", f"{per100.fatG:g}", f"{per100.carbsG:g}")))
    outputPath.parent.mkdir(parents=True, exist_ok=True)
    outputPath.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode("utf-8"), mtime=0))
    print(f"{len(kept)} foods, {outputPath.stat().st_size / 1024:.0f} KB: {outputPath}")
    print("left out:", ", ".join(f"{count} {why}" for why, count in leftOut.items()))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(here / "src"), str(here.parents[1] / "shared" / "src")]  # ambrosia's rules check the values
    main(sys.argv[1])
