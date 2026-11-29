"""S-kaupat, S Group's online shop for Prisma, Sale, S-market and Alepa: the fallback when Open Food Facts doesn't
have a scanned barcode, or has it with values missing (apps/diet/docs/plan.md AM13.4, AM13.5). The phone only, since
a web page can't read another site's pages.

S-kaupat has no API for this. Each product has a public page found by its barcode alone, and the page carries the
product as data (the __NEXT_DATA__ script, Apollo's cache in it): its name, brand, barcode and nutrients per 100 g
or 100 ml, written as on the label ("1 611 kJ / 387 kcal", "0,2 g"). Its robots.txt allows reading it. A request
sends only the barcode, with a User-Agent naming the app, never a browser's. The shop answers any name in the
address with a redirect to its own, whose body is the new path: that one redirect is followed, and only to a
product page with the same barcode (the transport refuses every other redirect).

If the page stops having that shape, `PageChanged` says so, the scan goes to typing the label and the Problems page
shows it, so a redesign of theirs costs a typed label, never a wrong value.
"""

import json
import re

from ambrosia.rules.shops import isChainBrand
from ambrosia.sources.openFoodFacts import FoodSourceError, Product
from usefulShared.cloud.supabaseApi import CloudError, Transport, urllibTransport

siteUrl = "https://www.s-kaupat.fi"
productPath = "/tuote/x/{}"  # any name works in front of the barcode, the shop redirects to its own
credit = "Missing ones: S-kaupat (s-kaupat.fi)."
redirects = (301, 302, 303, 307, 308)
_number = r"\d[\d   ]*(?:[.,]\d+)?"


class PageChanged(FoodSourceError):
    """S-kaupat answered with a page that doesn't have the product the way this file reads it."""


class SKaupat:
    def __init__(self, appVersion: str, transport: Transport | None = None):
        self.userAgent = f"Ambrosia/{appVersion} (https://github.com/Fingaerwen/usefulTrash)"
        self.transport = transport or urllibTransport

    async def _get(self, path: str) -> tuple[int, bytes]:
        try:
            return await self.transport("GET", siteUrl + path, {"Accept": "text/html", "User-Agent": self.userAgent},
                                        None)
        except CloudError as problem:
            raise FoodSourceError("No connection to S-kaupat.") from problem

    async def lookUp(self, barcode: str) -> Product | None:
        """The product with this barcode as S-kaupat sells it, or None when it doesn't (404)."""
        status, body = await self._get(productPath.format(barcode))
        if status in redirects:
            path = body.decode("utf-8", "replace").strip()
            if not re.fullmatch(rf"/tuote/[0-9a-z-]+/{barcode}", path):
                raise PageChanged(f"S-kaupat sent an unexpected redirect ({status}).")
            status, body = await self._get(path)
        if status == 404:
            return None
        if status != 200:
            raise FoodSourceError(f"S-kaupat answered {status}.")
        product = productFromPage(body.decode("utf-8", "replace"), barcode)
        if product is None:
            raise PageChanged("S-kaupat's product page has changed: Ambrosia can't read it any more.")
        return product


def productFromPage(page: str, barcode: str) -> Product | None:
    """The product in a product page's data, or None when the page doesn't have it the way it's read here. A product
    without nutrients (fruit, say) comes back with them missing, to be typed from the label."""
    found = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    try:
        data = json.loads(found.group(1)) if found else None
        cache = data["props"]["pageProps"]["apolloState"]
    except (ValueError, TypeError, KeyError):
        return None
    if not isinstance(cache, dict):
        return None
    item = next((value for key, value in cache.items() if key.startswith("Product:") and isinstance(value, dict)
                 and value.get("ean") == barcode), None)
    if item is None or not isinstance(item.get("name"), str):
        return None
    brand = str(item.get("brandName") or "").strip()
    name = item["name"].strip()
    if brand and name.lower().startswith(brand.lower() + " "):  # "Ingman Pehmeä rahka 500 g" with Ingman apart
        name = name[len(brand):].strip()
        name = name[:1].upper() + name[1:]
    groups = (item.get("productDetails") or {}).get("nutrients") or []
    per100 = next((group for group in groups if isinstance(group, dict)
                   and str(group.get("referenceQuantity") or "").replace(" ", "") in ("100g", "100ml")), {})
    unit = "ml" if str(per100.get("referenceQuantity") or "").endswith("ml") else "g"
    values: dict[str, float | None] = {"kcal": None, "proteinG": None, "fatG": None, "carbsG": None}
    fromKj = False
    for nutrient in per100.get("nutrients") or []:
        label = str(nutrient.get("name") or "").strip().lower() if isinstance(nutrient, dict) else ""
        text = str(nutrient.get("value") or "") if isinstance(nutrient, dict) else ""
        if label.startswith("energia") and values["kcal"] is None:
            values["kcal"], fromKj = _energy(text)
        for prefix, key in (("rasva", "fatG"), ("hiilihydraat", "carbsG"), ("proteiini", "proteinG")):
            if label.startswith(prefix) and values[key] is None:
                values[key] = _grams(text)
    return Product(barcode, name, brand, unit, values["kcal"], values["proteinG"],
                   values["fatG"], values["carbsG"], None, packSize(item["name"]), fromKj, isChainBrand([brand]),
                   source="sKaupat")


def _value(text: str) -> float:
    return float(re.sub(r"[   ]", "", text).replace(",", "."))


def _energy(text: str) -> tuple[float | None, bool]:
    """kcal from "245 kJ / 58 kcal", or worked out from kJ when that's all there is."""
    kcal = re.search(rf"({_number})\s*kcal", text, re.I)
    if kcal:
        return _value(kcal.group(1)), False
    kj = re.search(rf"({_number})\s*kj", text, re.I)
    return (_value(kj.group(1)) / 4.184, True) if kj else (None, False)


def _grams(text: str) -> float | None:
    """Grams from "0,2 g" or "< 0,5 g" (the label's figure). None for anything not in grams."""
    found = re.search(rf"({_number})\s*g\b", text)
    return _value(found.group(1)) if found else None


def packSize(name: str) -> float | None:
    """The pack's size in g (or ml) from the end of its name, "500 g", "1,5 l" or "6 x 330 ml", where there is one.
    At most 10 kg, like any pack size (4e)."""
    found = None
    for found in re.finditer(r"(?:(\d+)\s*[x×]\s*)?(\d+(?:[.,]\d+)?)\s*(kg|g|l|dl|cl|ml)\b", name, re.I):
        pass
    if found is None:
        return None
    size = float(found.group(2).replace(",", ".")) * {"kg": 1000, "g": 1, "l": 1000, "dl": 100, "cl": 10,
                                                      "ml": 1}[found.group(3).lower()]
    size *= int(found.group(1)) if found.group(1) else 1
    return round(size, 1) if 0.05 <= size <= 10_000 else None
