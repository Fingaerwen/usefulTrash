"""Your shops (apps/diet/docs/plan.md AM5.4, AM13.1): you shop in Finland, at Prisma and K-Citymarket most and
Sale after them. Prisma and Sale are S Group's, K-Citymarket is Kesko's, so their own brands are S Group's Rainbow,
Kotimaista and X-tra and Kesko's Pirkka (Pirkka Parhaat and Pirkka Luomu included) and K-Menu. A packaged-food
search puts products sold in Finland first and these brands on top of them.

Open Food Facts writes brands in many ways ("Pirkka", "xx:pirkka-parhaat", "xx:Pirkka parhaat", "xx:x-tra",
"xx:xtra"), so they're compared as lowercase letters and digits only, without the "xx:" in front.
"""

import re
from collections.abc import Iterable

chainBrands = {"kmenu", "rainbow", "kotimaista", "xtra"}  # plus everything starting with pirkka


def brandKey(brand: str) -> str:
    """A brand as it's compared: lowercase letters and digits, without a language prefix like "xx:"."""
    return re.sub(r"[^0-9a-zà-ÿ]", "", re.sub(r"^[a-z]{2}:", "", brand.strip().lower()))


def isChainBrand(brands: Iterable[str]) -> bool:
    """Whether any of the brands is one of your shops' own."""
    return any(key in chainBrands or key.startswith("pirkka") for key in map(brandKey, brands))


def searchWords(words: str) -> str:
    """The words typed, safe to send as a search: Open Food Facts reads its query as Lucene syntax, so the characters
    that mean something there become spaces, and lowercase keeps AND, OR and NOT words."""
    return " ".join(re.sub(r'[+\-&|!(){}\[\]^"~*?:\\/]', " ", words.lower()).split())
