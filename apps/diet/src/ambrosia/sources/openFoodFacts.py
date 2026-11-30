"""Open Food Facts, the free and open food database (apps/diet/docs/plan.md 4d, Phase 0 check 2): a product by its
barcode (phone and PC view), and packaged foods by name and Finnish weighed packs by their item (phone only, AM5.2,
AM13.2: the newer search lets no web page use it, and the classic one refuses anonymous callers).

A search looks in Finnish and English names, puts products sold in Finland first with your shops' own brands on
top, and fills in from elsewhere when Finland has few (AM13.1, rules/shops.py).

A request sends only the barcode or the search words, with a User-Agent naming the app and the repo, never
your email. In the browser the browser sets its own. Its limits (its API docs): 15 product lookups and 10
searches a minute per internet connection, so a barcode is looked up once per scan, never while typing, and
a call past the limit waits until the oldest of the minute is a minute old. An unknown barcode comes back as 404
and reads as not found (Phase 0, 2026-10-25). Its data is under the Open Database License: the app credits it.
"""

import asyncio
import json
import time
import urllib.parse
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace

from ambrosia.rules.barcodes import isWeighedItem
from ambrosia.rules.foods import Food, FoodProblem, Values, checkValues
from ambrosia.rules.shops import isChainBrand, searchWords
from usefulShared.cloud.supabaseApi import CloudError, Transport, fetchTransport, runsInBrowser, urllibTransport

productUrl = "https://world.openfoodfacts.org/api/v2/product/{}.json"
searchUrl = "https://search.openfoodfacts.org/search"
fields = "code,product_name,brands,nutriments,serving_quantity,product_quantity,product_quantity_unit"
perMinute = {"lookup": 15, "search": 10}
searchLangs = "fi,en"  # names in Finnish and English (AM13.1)
inFinland = 'countries:"en:finland"'
credit = "Packaged foods: Open Food Facts, under the Open Database License (openfoodfacts.org)."
sourceNames = {"openFoodFacts": "Open Food Facts", "sKaupat": "S-kaupat"}


class FoodSourceError(Exception):
    """A lookup that failed, in plain words for the screen (no connection, the service busy, a broken answer)."""


@dataclass(frozen=True, slots=True)
class Product:
    """A product as Open Food Facts has it, or S-kaupat (AM13.5, sources/sKaupat.py). Any of the four values may be
    missing. Then you type it from the label (AM2.3), starting from what's known."""

    barcode: str
    name: str
    brand: str
    unit: str  # g, or ml for a drink (its values are per 100 ml)
    kcal: float | None
    proteinG: float | None
    fatG: float | None
    carbsG: float | None
    servingG: float | None
    packG: float | None
    kcalFromKj: bool = False  # the label only gave kJ, so kcal was worked out from it
    chainBrand: bool = False  # one of your shops' own brands (AM13.1)
    source: str = "openFoodFacts"  # or sKaupat

    @property
    def complete(self) -> bool:
        """A name and all four values, and values that are possible. Otherwise it's typed from the label."""
        return not self.labelWhy

    @property
    def labelWhy(self) -> str:
        """Why this one is typed from the label (AM2.3), in plain words. "" when it can be logged as it is."""
        source = sourceNames[self.source]
        if None in (self.kcal, self.proteinG, self.fatG, self.carbsG) or not self.name:
            return f"{source} doesn't have all four values for this one: type the rest from the label."
        try:
            checkValues(self.asFood().per100)
        except FoodProblem:
            return f"{source}'s values for this one can't be right: check them against the label."
        return ""

    def asFood(self) -> Food:
        """The product as a food to log. Only when complete."""
        values = Values(round(self.kcal, 1), round(self.proteinG, 2), round(self.fatG, 2), round(self.carbsG, 2))
        return Food("", self.source, self.name, values, self.brand, self.barcode, unit=self.unit,
                    servingG=self.servingG, packG=self.packG)


class OpenFoodFacts:
    def __init__(self, appVersion: str, transport: Transport | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.userAgent = f"Ambrosia/{appVersion} (https://github.com/Fingaerwen/usefulTrash)"
        self.transport = transport or (fetchTransport if runsInBrowser else urllibTransport)
        self.clock = clock
        self._starts = {kind: deque(maxlen=limit) for kind, limit in perMinute.items()}

    async def _get(self, kind: str, url: str) -> tuple[int, bytes]:
        starts, now = self._starts[kind], self.clock()
        # The call takes its turn before it waits, so calls waiting at once each get their own.
        start = now if len(starts) < perMinute[kind] else max(now, starts[0] + 60)
        starts.append(start)
        if start > now:
            await asyncio.sleep(start - now)
        headers = {"Accept": "application/json"}
        if not runsInBrowser:  # a browser sets its own and refuses ours
            headers["User-Agent"] = self.userAgent
        try:
            return await self.transport("GET", url, headers, None)
        except CloudError as problem:  # no answer at all
            raise FoodSourceError("No connection to Open Food Facts: check the internet and try again.") from problem

    async def lookUp(self, barcode: str) -> Product | None:
        """The product with this barcode, or None when Open Food Facts doesn't have it."""
        status, body = await self._get("lookup", productUrl.format(barcode) + "?fields=" + fields)
        if status == 404:
            return None
        answer = _answer(status, body)
        if answer.get("status") != 1 or not isinstance(answer.get("product"), dict):
            return None
        return productFromJson(answer["product"], barcode)

    async def search(self, words: str, limit: int = 10) -> list[Product]:
        """Packaged foods matching the words in Finnish or English (the phone only: AM5.2). Products sold in Finland
        first, your shops' own brands on top of them, then products from elsewhere when Finland has fewer than the
        limit (AM13.1). If that second search fails, Finland's are enough."""
        words = searchWords(words)
        if not words:
            return []
        finnish = sorted(await self._search(f"{words} {inFinland}", limit), key=lambda product: not product.chainBrand)
        if len(finnish) >= limit:
            return finnish
        try:
            elsewhere = await self._search(words, limit)
        except FoodSourceError:
            if finnish:
                return finnish
            raise
        shown = {_key(product) for product in finnish}
        return finnish + [product for product in elsewhere if _key(product) not in shown][:limit - len(finnish)]

    async def _search(self, query: str, limit: int, **more: str) -> list[Product]:
        options = {"q": query, "langs": searchLangs, "page_size": str(limit), "fields": fields, **more}
        query = urllib.parse.urlencode(options, quote_via=urllib.parse.quote)
        status, body = await self._get("search", f"{searchUrl}?{query}")
        hits = _answer(status, body).get("hits")
        return [productFromJson(hit, str(hit.get("code") or "")) for hit in hits or [] if isinstance(hit, dict)]

    async def lookUpWeighed(self, item: str) -> Product | None:
        """A Finnish weighed pack by its item (AM13.2): Open Food Facts keeps each pack under its own barcode, its
        weight included, so this asks for any pack of the item, the newest edit first, and takes the first with all
        four values, or else the newest. It comes back under the item's code (AM11.1) without a pack size, since
        the pack's weight is the scanned one's. None when it has no pack of it. The phone only (AM5.2)."""
        packs = [product for product in await self._search(f"code:{item[:8]}*", 10, sort_by="-last_modified_t")
                 if isWeighedItem(product.barcode, item)]
        if not packs:
            return None
        found = next((product for product in packs if product.complete), packs[0])
        return replace(found, barcode=item, packG=None)


def _answer(status: int, body: bytes) -> dict:
    if status in (429, 503):
        raise FoodSourceError("Open Food Facts is busy right now: try again in a few minutes.")
    if status != 200:
        raise FoodSourceError(f"Open Food Facts answered {status}: try again later.")
    try:
        answer = json.loads(body)
    except ValueError:
        raise FoodSourceError("Open Food Facts sent an answer that can't be read.") from None
    if not isinstance(answer, dict):
        raise FoodSourceError("Open Food Facts sent an answer that can't be read.")
    return answer


def _key(product: Product) -> str:
    return product.barcode or product.name


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def productFromJson(product: dict, barcode: str) -> Product:
    nutriments = product.get("nutriments") if isinstance(product.get("nutriments"), dict) else {}
    kcal, fromKj = _number(nutriments.get("energy-kcal_100g")), False
    if kcal is None and _number(nutriments.get("energy-kj_100g")) is not None:
        kcal, fromKj = _number(nutriments.get("energy-kj_100g")) / 4.184, True
    brands = product.get("brands") or ""
    brandList = [str(brand) for brand in brands] if isinstance(brands, list) else str(brands).split(",")
    shown = dict.fromkeys(_brandShown(brand) for brand in brandList)  # the newer search gives a list
    brands = ", ".join(brand for brand in shown if brand)
    unit = "ml" if str(product.get("product_quantity_unit") or "").lower() == "ml" else "g"
    servingG, packG = _size(product.get("serving_quantity")), _size(product.get("product_quantity"))
    barcode = barcode.strip()
    barcode = barcode if barcode.isascii() and barcode.isdigit() and len(barcode) <= 20 else ""  # the cloud's own check
    return Product(barcode, str(product.get("product_name") or "").strip(), str(brands).strip(), unit, kcal,
                   _number(nutriments.get("proteins_100g")), _number(nutriments.get("fat_100g")),
                   _number(nutriments.get("carbohydrates_100g")), servingG, packG, fromKj,
                   isChainBrand(brandList))


def _brandShown(brand: str) -> str:
    """A brand as the screen shows it: without the "xx:" the newer search puts in front, and a brand written all in
    lowercase ("pirkka", "xx:k-menu") starting with a capital."""
    brand = brand.strip()
    brand = brand[3:].strip() if len(brand) > 3 and brand[2] == ":" and brand[:2].isalpha() else brand
    return brand[:1].upper() + brand[1:] if brand.islower() else brand


def _size(value) -> float | None:
    """A serving or pack size in g (or ml) that can be one: above 0 (to 0.1) and at most 10 kg."""
    number = _number(value)
    return number if number is not None and 0.05 <= number <= 10_000 else None
