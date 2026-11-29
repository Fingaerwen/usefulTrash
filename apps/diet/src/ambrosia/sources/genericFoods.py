"""Generic foods from Fineli, the Finnish food composition database, bundled and searched offline
(apps/diet/docs/plan.md 4d, AM13.3): rye bread, chicken breast, an apple, which Open Food Facts covers poorly.
Fineli replaced USDA's foods on 2026-11-29. Its open data is © THL, the Finnish Institute for Health and Welfare,
under Creative Commons Attribution 4.0, so the app credits it and says what was changed (`credit`).

The file (data/fineliFoods.tsv.gz, made by apps/diet/makeFineliFoods.py) is read on the first search, not at start.
A search looks in the English and the Finnish names. Finnish joins words ("maitorahka" is a quark, "rahkapiirakka" a
pie), so a Finnish word is also found inside a longer one, and the ranking puts plain foods first: "salmon" finds
salmon before salmon soup, "rahka" plain quark before quark pie (see _rank).
"""

import functools
import gzip
import math
import re
import time
from pathlib import Path

from ambrosia.rules.foods import Food, Values

dataPath = Path(__file__).resolve().parent.parent / "data" / "fineliFoods.tsv.gz"
credit = ("Generic foods: Fineli, the Finnish food composition database, release 20, © THL, CC BY 4.0 (fineli.fi), "
          "kept to kcal (from kJ), protein, fat and carbs.")

# Words that don't make a food less plain: Fineli's "average" is the plainest of all, a fillet is plain meat.
_neutralWords = {"average", "of", "and", "with", "without", "raw", "fresh", "plain", "fillet", "fillets",
                 "keskiarvo", "tuotekeskiarvo", "filee", "raaka"}
# Words that mark a food as changed from its plain form.
_processingWords = {"dried", "powder", "mix", "sweetened", "breaded", "fried", "deep", "flavoured", "flavored",
                    "candied", "syrup", "spread", "cured", "smoked", "salted", "pickled", "pickle", "marinated",
                    "canned", "vinegar", "jauhe", "maustettu", "makeutettu", "kuivattu", "paneroitu", "savustettu",
                    "suolattu", "graavisuolattu", "marinoitu", "säilyke"}
_dishCost = _markCost = 0.5  # what being a dish, or each processing word, adds to a food's plainness
_looseCost = 0.5  # times a Finnish word's fit (0.5 for a compound's end), added to the plainness (see _rank)
_minInside = 5  # a searched word this long is found inside a longer Finnish word too ("kana" isn't porkkana's)
# How Fineli says what you may search in other words: US spellings and everyday names, and everyday Finnish
# ("kanafilee" is broileri, rintafilee in Fineli, "muna" a hen's egg, not a quail's).
_rewrites = [(re.compile(pattern), replacement) for pattern, replacement in (
    (r"\byogurts?\b", "yoghurt"), (r"\bground (beef|pork|chicken|turkey|lamb|meat)\b", r"\1 mince"),
    (r"\bminced meat\b", "mince"), (r"\bminced\b", "mince"), (r"\bmince meat\b", "mince"),
    (r"\b(?:skim|skimmed|nonfat|non-fat|fat-free) milk\b", "milk 0"), (r"\bwhole milk\b", "milk 3 5"),
    (r"\bsemi-skimmed milk\b", "milk 1 5"), (r"\boatmeal\b", "oat porridge"), (r"\bporridge oats\b", "oats"),
    (r"\bfilet\b", "fillet"), (r"\bchickpeas?\b", "chick pea"), (r"\bfavas?\b", "broad"),
    (r"\bkana(?:n)?(?:rinta|filee|fileet|rintafilee|rintafileet)\b", "broileri rintafilee"),
    (r"\bkana(?:n)?(?:koipi|koivet|reisi)\b", "broileri koipi"), (r"\bmunat?\b", "kananmuna"),
)]


class GenericFoods:
    """The bundled list, read once on the first search (so it doesn't slow the start)."""

    def __init__(self, path: Path = dataPath):
        self.path = path
        self.foods: list[_Entry] = []
        self._byId: dict[int, _Entry] = {}
        self._english: frozenset[str] = frozenset()  # every English name's words, singular and plural
        self.loadSec: float | None = None

    def load(self) -> None:
        started = time.perf_counter()
        lines = gzip.decompress(self.path.read_bytes()).decode("utf-8").splitlines()[1:]  # skip the header
        for line in lines:
            fineliId, name, nameFi, dish, named, uses, kcal, protein, fat, carbs = line.split("\t")
            values = Values(float(kcal), float(protein), float(fat), float(carbs))
            food = Food("", "fineli", name, values, fineliId=int(fineliId))
            self.foods.append(_Entry(food, nameFi, dish == "1", named == "1", int(uses)))
        self._byId = {entry.food.fineliId: entry for entry in self.foods}
        self._english = frozenset(form for entry in self.foods for part in entry.parts for word in part
                                  for form in _forms(word))
        self.loadSec = time.perf_counter() - started

    def byFineliId(self, fineliId: int | None) -> Food | None:
        if not self.foods:
            self.load()
        entry = self._byId.get(fineliId)
        return entry.food if entry else None

    def finnishName(self, fineliId: int | None) -> str:
        """The food's name in Finnish, as on Fineli's own pages: shown under the English one in a search."""
        if not self.foods:
            self.load()
        entry = self._byId.get(fineliId)
        return entry.nameFi if entry else ""

    def search(self, words: str, limit: int = 10) -> list[Food]:
        """Foods whose English or Finnish name has a word starting with each word searched ("apple" finds apples,
        not pineapple, "eggs" finds "Egg"), or, in Finnish, a word holding it ("rahka" finds "maitorahka"),
        plainest first (see _rank)."""
        if not self.foods:
            self.load()
        text = words.lower()
        for pattern, replacement in _rewrites:
            text = pattern.sub(replacement, text)
        wanted = list(dict.fromkeys(_words(text)))
        if not wanted:
            return []
        starts = [_start(searched) for searched in wanted]
        finnish = frozenset(searched for searched in wanted if not _forms(searched) & self._english)
        ranked = []
        for entry in self.foods:
            if not all(start in entry.text for start in starts):  # quick: can't match, see _start
                continue
            key = _rank(wanted, entry, finnish)
            if key is not None:
                ranked.append((key, entry.food))
        ranked.sort(key=lambda item: item[0])
        return [food for _, food in ranked[:limit]]


class _Entry:
    """A food with what the search needs: its words in both languages, split by the name's commas."""

    __slots__ = ("food", "nameFi", "dish", "named", "common", "parts", "partsFi", "text")

    def __init__(self, food: Food, nameFi: str, dish: bool, named: bool, uses: int):
        self.food, self.nameFi, self.dish, self.named = food, nameFi, dish, named
        self.common = math.log2(1 + uses) / 3  # 1 for 7 recipes, 2 for 63, 3 for 511
        self.parts = [_words(part) for part in food.name.split(",")]
        self.partsFi = [_words(part) for part in nameFi.split(",")]
        self.text = " ".join(word for parts in (self.parts, self.partsFi) for part in parts for word in part)


def _rank(wanted: list[str], entry: _Entry, finnish: frozenset[str] = frozenset()) -> tuple | None:
    """Sort key, smallest first, or None when the food doesn't match. In order: every searched word found as a word
    of its own, then as the end of a Finnish compound ("maitorahka" is a quark), before one found only at the start
    of a longer word ("rahkapiirakka" is a pie, "salmonberries" are berries) or in its middle. Then the plainest and
    most common: the words not searched for in the name's leading parts that hold the searched ones ("Milk, goat
    milk" has one), less how common the food is, measured by how many of Fineli's recipes use it (egg without shell
    406, quail egg none, see _Entry), plus half a word for a dish (Fineli's own types) and for each processing word
    ("Salmon, salt-cured" after "Salmon fillet"). Then a food before a dish, a generic food before a named product,
    the fewest processing words, the fewest parts needed and the shortest name.

    A searched word that's in no English name is Finnish (`finnish`). A Finnish compound is the kind of thing its
    last part is ("lenkkimakkara" is a ring sausage, "saunapalvikinkku" a ham), so for a Finnish word the end of a
    compound fits about as well as the word on its own: it adds a quarter of a word to the plainness instead of
    coming first. Its start still comes after ("puuroutuva" rice isn't porridge, "kananmuna" isn't chicken)."""
    best = None
    for parts in (entry.parts, entry.partsFi):
        finnishName = parts is entry.partsFi
        fits = [_fit(searched, parts, finnishName) for searched in wanted]
        if None in fits:
            continue
        isLoose = [finnishName and searched in finnish and fit < 1 for searched, fit in zip(wanted, fits)]
        strict = [fit for fit, soft in zip(fits, isLoose) if not soft]
        loose = sum(fit for fit, soft in zip(fits, isLoose) if soft)
        extra, needed, seen = 0, 0, set()
        for part in parts:
            hits = {searched for searched in wanted if _fit(searched, [part], finnishName) is not None}
            needed += 1
            extra += sum(1 for word in part
                         if word not in _neutralWords and not any(_wordFits(searched, word, finnishName) is not None
                                                                  for searched in wanted))
            seen |= hits
            if seen >= set(wanted):
                break
        marks = sum(1 for part in parts for word in part if word in _processingWords)
        plainness = extra - entry.common + _dishCost * entry.dish + _markCost * marks + _looseCost * loose
        key = (max(strict, default=0), round(plainness, 3), entry.dish, entry.named, marks, needed,
               len(entry.food.name))
        best = key if best is None or key < best else best
    return best


def _fit(searched: str, parts: list[list[str]], finnish: bool) -> float | None:
    """How well a searched word fits the best of the name's words (see _wordFits), None when none does."""
    fits = [fit for part in parts for word in part if (fit := _wordFits(searched, word, finnish)) is not None]
    return min(fits) if fits else None


def _start(searched: str) -> str:
    """What every word a searched word fits holds (see _wordFits): its first three letters, since a plural loses at
    most its last three ("potatoes" → "potato"). Only "fries" → "fry" keeps fewer, so a five-letter -ies keeps two."""
    return searched[:2] if len(searched) == 5 and searched.endswith("ies") else searched[:3]


@functools.lru_cache(maxsize=50_000)
def _wordFits(searched: str, word: str, finnish: bool) -> float | None:
    """0: the word itself, or its plural ("eggs" for "egg", "berries" for "berry"). 0.5: the end of a Finnish compound
    ("maitorahka" for "rahka", but also "rucola" for "cola", so after the word itself). 1: the start of a longer word.
    2: inside a Finnish compound. None: no fit."""
    forms = _forms(searched)
    if _forms(word) & forms:
        return 0
    if finnish and len(searched) >= _minInside and word.endswith(searched):
        return 0.5
    if any(word.startswith(form) for form in forms):
        return 1
    if finnish and len(searched) >= _minInside and searched in word:
        return 2
    return None


def _words(text: str) -> list[str]:
    return re.findall(r"[0-9a-zà-ÿ]+", text.lower())


@functools.lru_cache(maxsize=20_000)
def _forms(word: str) -> frozenset[str]:
    """The word and what it may be the plural of, enough for matching: berries → berry, potatoes → potato,
    cookies → cookie, eggs → egg, and in Finnish lihapullat → lihapulla."""
    forms = {word}
    if len(word) > 4 and word.endswith("t") and word[-2] in "aeiouyäö":
        forms.add(word[:-1])
    if len(word) > 4 and word.endswith("ies"):
        forms |= {word[:-3] + "y", word[:-1]}
    elif len(word) > 4 and word.endswith("oes"):
        forms.add(word[:-2])
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        forms.add(word[:-1])
    return frozenset(forms)
