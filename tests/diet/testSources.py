"""The food sources: Fineli's generic foods and their ranking (AM5.3, AM13.3), Open Food Facts (4d, Phase 0, AM13.1,
AM13.2) and S-kaupat (AM13.5)."""

import asyncio
import json

import pytest

from ambrosia.sources.genericFoods import GenericFoods
from ambrosiaStandIn import skPage

from ambrosia.sources.openFoodFacts import FoodSourceError, OpenFoodFacts, productFromJson
from ambrosia.sources.sKaupat import PageChanged, SKaupat, packSize, productFromPage
from usefulShared.cloud.supabaseApi import CloudError

generic = GenericFoods()


@pytest.mark.parametrize("words, plainFirst", [
    ("salmon", "Salmon fillet"), ("chicken breast", "Chicken breast strips without skin"), ("egg", "Egg without shell"),
    ("eggs", "Egg without shell"), ("milk", "Milk, 1.5% fat"), ("skim milk", "Milk, 0% fat"),
    ("rice", "Rice, white"), ("oats", "Oats, rolled"), ("oatmeal", "Oat porridge"), ("yogurt", "Yoghurt, plain"),
    ("ground beef", "Beef mince"), ("chickpeas", "Chick pea"), ("blueberries", "Blueberry"), ("butter", "Butter"),
    ("apple", "Apple, average"), ("pasta", "Pasta, spaghetti, macaroni"), ("cottage cheese", "Cottage cheese"),
    # In Finnish, a word inside a compound counts too ("maitorahka" is a quark), and everyday words are Fineli's
    ("rahka", "Quark, <0.5% fat"), ("ruisleipä", "Rye bread"), ("kaurapuuro", "Oat porridge"),
    ("jauheliha", "Pork beef mince"), ("kananmuna", "Egg without shell"), ("muna", "Egg without shell"),
    ("kanafilee", "Chicken breast strips"), ("raejuusto", "Cottage cheese"), ("karjalanpiirakka", "Karelian pasty"),
    ("lihapullat", "Meatball"), ("maito", "Milk, 1.5% fat"),
    # A Finnish compound is the kind of thing its end is: "saunapalvikinkku" is a ham, "lenkkimakkara" a sausage.
    # Its start isn't: "puuroutuva" rice isn't porridge, "kananmuna" isn't chicken, "porkkana" has no "kana"
    ("kinkku", "Ham, "), ("makkara", "Sausage, ring bologna"), ("puuro", "Rice porridge"), ("kana", "Chicken"),
    ("kala", "Fish, "),
])
def testPlainFoodsComeFirst(words, plainFirst):
    assert generic.search(words, 3)[0].name.startswith(plainFirst)


def testEveryGenericFoodHasItsFineliNumberAndOneCopy():
    """AM13.3: Fineli's foods with their English names (each once), their numbers and their Finnish names. Baby
    foods and foods THL archived are left out."""
    generic.search("rice")
    names = [entry.food.name.lower() for entry in generic.foods]
    assert len(names) == len(set(names)) and len(names) > 4000
    assert all(entry.food.fineliId and entry.food.source == "fineli" and entry.nameFi for entry in generic.foods)
    assert not any("babyfood" in name or "infant formula" in name or "(arc)" in name for name in names)
    first = generic.search("salmon", 1)[0]
    assert generic.byFineliId(first.fineliId) == first and generic.finnishName(first.fineliId) == "Lohifilee"
    assert generic.byFineliId(999_999_999) is None and generic.finnishName(None) == ""


def testFineliNamesRead():
    """Fineli writes names in capitals: they read in sentence case, with brands and products, proper adjectives and
    abbreviations as they're written."""
    names = {entry.food.name for entry in generic.foods}
    for name in ("Rye bread, Reissumies, Oululainen, Fazer", "Hamburger, cheese burger, McDonald's",
                 "Cheese, Finnish oven cheese, 17-23% fat", "Milk, 1.5% fat, 1 µg added vitamin D",
                 "Karelian pasty, rice filling"):
        assert name in names
    assert generic.finnishName(generic.search("milk", 1)[0].fineliId) == "Maito, kevytmaito, D-vitamiinia 1 µg"


def testWordsThatDontMatch():
    assert generic.search("xyzzy") == [] and generic.search("  ,. ") == []
    assert generic.search("leipä", 30) and all(food.source == "fineli" for food in generic.search("leipä", 30))


class FakeNet:
    """Stands in for the network: answers by URL part, records what was asked."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    async def __call__(self, method, url, headers, body):
        self.asked.append((url, headers))
        for part, answer in self.answers.items():
            if part in url:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        return 404, b'{"status": 0}'


nutella = {"code": "3017620422003", "product_name": "Nutella", "brands": "Ferrero", "product_quantity": 400,
           "product_quantity_unit": "g", "serving_quantity": 15,
           "nutriments": {"energy-kcal_100g": 539, "proteins_100g": 6.3, "fat_100g": 30.9, "carbohydrates_100g": 57.5}}


def run(coroutine):
    return asyncio.run(coroutine)


def testABarcodeLookupAndWhatItSends():
    net = FakeNet({"3017620422003": (200, json.dumps({"status": 1, "product": nutella}).encode())})
    source = OpenFoodFacts("0.1-alpha", net)
    product = run(source.lookUp("3017620422003"))
    assert product.complete and product.asFood().per100.kcal == 539 and product.asFood().packG == 400
    url, headers = net.asked[0]
    assert url.startswith("https://world.openfoodfacts.org/api/v2/product/3017620422003.json?fields=")
    assert headers["User-Agent"] == "Ambrosia/0.1-alpha (https://github.com/Fingaerwen/usefulTrash)"


def testAnUnknownBarcodeIsNotFoundNotAFailure():
    """Phase 0 (2026-10-25): Open Food Facts answers 404 for a product it doesn't have."""
    assert run(OpenFoodFacts("0.1-alpha", FakeNet({})).lookUp("1400000000007")) is None


@pytest.mark.parametrize("answer, words", [
    ((503, b"busy page"), "busy"), ((429, b""), "busy"), ((500, b""), "answered 500"),
    ((200, b"<html>"), "can't be read"), (CloudError(0, "network", "offline"), "No connection"),
])
def testFailuresInPlainWords(answer, words):
    with pytest.raises(FoodSourceError, match=words):
        run(OpenFoodFacts("0.1-alpha", FakeNet({"product": answer})).lookUp("3017620422003"))


def testMissingValuesAndKilojoules():
    partial = productFromJson({"product_name": "Rye bread", "nutriments": {"energy-kj_100g": 1046,
                                                                            "proteins_100g": 8}}, "6411401015090")
    assert not partial.complete and partial.kcalFromKj and partial.kcal == pytest.approx(250, abs=0.1)
    drink = productFromJson({"product_name": "Coca-Cola", "product_quantity_unit": "ml", "product_quantity": 330,
                             "brands": ["Coca-Cola"], "nutriments": {"energy-kcal_100g": 42, "proteins_100g": 0,
                                                                     "fat_100g": 0, "carbohydrates_100g": 10.6}}, "1")
    assert drink.complete and drink.unit == "ml" and drink.brand == "Coca-Cola" and drink.packG == 330


def testABarcodeOfOtherDigitsIsLeftOut():
    """A barcode the cloud would refuse (only 0 to 9 there) never reaches a saved food, so it can't get stuck as
    refused."""
    assert productFromJson({"product_name": "X"}, "６４１１４０１０１５０９０").barcode == ""  # full-width digits
    assert productFromJson({"product_name": "X"}, " 6411401015090 ").barcode == "6411401015090"


def testSearchesWaitTheirTurn():
    """At most 10 searches a minute: ten go at once, the eleventh waits until the first is a minute old. A search
    that Finland fills (AM13.1) is one call, so ten of them fit."""
    now = [100.0]
    slept = []

    async def fakeSleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    finnish = [dict(nutella, code=f"641000000{index:04d}", countries=["en:finland"]) for index in range(10)]
    net = FakeNet({"search.openfoodfacts.org": (200, json.dumps({"hits": finnish}).encode())})
    source = OpenFoodFacts("0.1-alpha", net, clock=lambda: now[0])

    async def searches():
        original = asyncio.sleep
        asyncio.sleep = fakeSleep
        try:
            for _ in range(10):
                await source.search("nutella")
                now[0] += 1.5
            await source.search("skyr")
        finally:
            asyncio.sleep = original

    run(searches())
    assert len(net.asked) == 11 and slept == [pytest.approx(45)]
    assert "q=nutella%20countries%3A%22en%3Afinland%22" in net.asked[0][0] and "page_size=10" in net.asked[0][0]
    assert "langs=fi%2Cen" in net.asked[0][0]


def hit(name, code, brands, finland=True):
    return {"code": code, "product_name": name, "brands": brands, "countries": ["en:finland"] if finland else [],
            "nutriments": nutella["nutriments"]}


class SearchNet:
    """Answers the Finland search and the one from everywhere with their own hits."""

    def __init__(self, finnish, everywhere):
        self.finnish, self.everywhere, self.asked = finnish, everywhere, []

    async def __call__(self, method, url, headers, body):
        self.asked.append(url)
        finland = "countries%3A%22en%3Afinland%22" in url
        hits = self.finnish if finland else self.everywhere
        if isinstance(hits, Exception):
            raise hits
        return 200, json.dumps({"hits": hits}).encode()


def testFinlandFirstWithYourShopsBrandsOnTop():
    """AM13.1: products sold in Finland first, Pirkka, K-Menu, Rainbow, Kotimaista and X-tra on top of them in
    the order found, then products from elsewhere fill in, each product once."""
    finnish = [hit("Rahka", "6408430400348", ["xx:valio"]), hit("Rahka", "6410405000001", ["xx:pirkka-parhaat"]),
               hit("Rahka", "6413300025392", ["xx:Ingman"]), hit("Rahka", "7340011454533", ["rainbow"]),
               hit("Rahka", "6410405000002", ["xx:k-menu"]), hit("Rahka", "6414893385337", ["xx:xtra"])]
    everywhere = [hit("Quark", "20041830", ["xx:milbona"], False), finnish[0],
                  hit("Quark", "4056489454526", ["xx:milbona"], False)]
    net = SearchNet(finnish, everywhere)
    found = run(OpenFoodFacts("0.1-alpha", net).search("Rahka", limit=8))
    assert [product.brand for product in found] == ["Pirkka-parhaat", "Rainbow", "K-menu", "Xtra", "Valio",
                                                   "Ingman", "Milbona", "Milbona"]
    assert [product.chainBrand for product in found] == [True] * 4 + [False] * 4
    assert len(net.asked) == 2 and "q=rahka&" in net.asked[1]


def testFinlandAloneWhenItHasEnough():
    net = SearchNet([hit("Maito", f"64100000{index:05d}", ["xx:arla"]) for index in range(10)], [])
    assert len(run(OpenFoodFacts("0.1-alpha", net).search("maito"))) == 10 and len(net.asked) == 1


def testFinlandsAreEnoughWhenTheSecondSearchFails():
    net = SearchNet([hit("Maito", "6410000000001", ["xx:arla"])], CloudError(0, "network", "offline"))
    assert [product.name for product in run(OpenFoodFacts("0.1-alpha", net).search("maito"))] == ["Maito"]
    net = SearchNet([], CloudError(0, "network", "offline"))
    with pytest.raises(FoodSourceError, match="No connection"):
        run(OpenFoodFacts("0.1-alpha", net).search("maito"))


def testSearchWordsCantBreakTheQuery():
    """Open Food Facts reads the query as Lucene syntax: its special characters become spaces, lowercase keeps
    AND, OR and NOT words, and nothing left means no search at all."""
    net = SearchNet([], [])
    run(OpenFoodFacts("0.1-alpha", net).search('  Mac AND "cheese" (K-Menu): 50%*  '))
    assert "q=mac%20and%20cheese%20k%20menu%2050%25%20countries" in net.asked[0]
    assert run(OpenFoodFacts("0.1-alpha", net).search(' "*" ')) == [] and len(net.asked) == 2


@pytest.mark.parametrize("brands, shown, chain", [
    (["xx:pirkka"], "Pirkka", True), (["xx:Pirkka parhaat"], "Pirkka parhaat", True), (["k-menu"], "K-menu", True),
    (["xx:x-tra", "xx:coop"], "X-tra, Coop", True), (["xx:Rebl", "xx:Rebl Eats"], "Rebl, Rebl Eats", False),
    ("Ferrero", "Ferrero", False), ("Valio, Valio", "Valio", False), (["xx:valio", "Valio"], "Valio", False),
    (["xx:kotimaista"], "Kotimaista", True), (["rainbow"], "Rainbow", True), ([], "", False),
])
def testBrandsAsShownAndYourShopsOwn(brands, shown, chain):
    product = productFromJson({"product_name": "X", "brands": brands}, "1")
    assert (product.brand, product.chainBrand) == (shown, chain)


def testAWeighedPackByItsItem():
    """AM13.2: any pack of the item, the first with all four values in the newest-first order, under the item's
    code and without the found pack's size. Another item's pack never counts."""
    packs = [hit("Kanafilee", "2301234505124", ["xx:pouttu"]), hit("Kanafilee", "2301234506305", ["xx:pouttu"]),
             hit("Something else", "2399999904009", [])]
    packs[0]["nutriments"] = {"energy-kcal_100g": 110}
    packs[1]["product_quantity"] = 630
    net = FakeNet({"search.openfoodfacts.org": (200, json.dumps({"hits": packs}).encode())})
    product = run(OpenFoodFacts("0.1-alpha", net).lookUpWeighed("2301234500006"))
    assert product.complete and (product.barcode, product.packG) == ("2301234500006", None)
    url = net.asked[0][0]
    assert "q=code%3A23012345%2A" in url and "sort_by=-last_modified_t" in url
    net = FakeNet({"search.openfoodfacts.org": (200, json.dumps({"hits": packs[:1] + packs[2:]}).encode())})
    product = run(OpenFoodFacts("0.1-alpha", net).lookUpWeighed("2301234500006"))
    assert not product.complete and product.kcal == 110 and product.barcode == "2301234500006"
    net = FakeNet({"search.openfoodfacts.org": (200, json.dumps({"hits": packs[2:]}).encode())})
    assert run(OpenFoodFacts("0.1-alpha", net).lookUpWeighed("2301234500006")) is None


# --- S-kaupat, the phone's fallback for scans (AM13.5) ------------------------------------------------------------

ingman = skPage("6413300025392", "Ingman Pehmeä Mieto maitorahka 500 g laktoositon", "Ingman",
                {"Energia": "245 kJ / 58 kcal", "Rasvaa": "0,2 g", "- josta tyydyttyneitä rasvoja": "0,1 g",
                 "Hiilihydraattia": "4 g", "- josta sokereita": "4 g", "Proteiinia": "10 g", "Suola": "0,10 g"})


def testAnSKaupatPageAsAProduct():
    product = productFromPage(ingman, "6413300025392")
    assert (product.name, product.brand, product.unit, product.packG, product.source) == (
        "Pehmeä Mieto maitorahka 500 g laktoositon", "Ingman", "g", 500, "sKaupat")
    assert (product.kcal, product.proteinG, product.fatG, product.carbsG) == (58, 10, 0.2, 4)
    food = product.asFood()
    assert product.complete and food.source == "sKaupat" and food.barcode == "6413300025392"


def testSKaupatNumbersAsTheLabelWritesThem():
    bar = productFromPage(skPage("6430033521663", "Deliciest Maisku Rahkavälipalapatukka suklaa 38 g", "Deliciest",
                                 {"Energia": "1 611 kJ / 387 kcal", "Rasvaa": "28 g", "Hiilihydraattia": "26 g",
                                  "Proteiinia": "7,8 g"}), "6430033521663")
    assert (bar.kcal, bar.proteinG, bar.packG, bar.kcalFromKj) == (387, 7.8, 38, False)
    juice = productFromPage(skPage("6408430000012", "Rainbow appelsiinitäysmehu 1 l", "Rainbow",
                                   {"Energia": "184 kJ", "Rasva": "< 0,5 g", "Hiilihydraatit": "9,5 g",
                                    "Proteiini": "0,7 g"}, per="100 ml"), "6408430000012")
    assert juice.unit == "ml" and juice.kcalFromKj and juice.kcal == pytest.approx(44, abs=0.1)
    assert (juice.fatG, juice.carbsG, juice.packG, juice.chainBrand) == (0.5, 9.5, 1000, True)
    banana = productFromPage(skPage("2000000000001", "Banaani", ""), "2000000000001")
    assert banana.name == "Banaani" and not banana.complete and "S-kaupat doesn't have" in banana.labelWhy


@pytest.mark.parametrize("name, size", [
    ("Valio rahka 200 g", 200), ("Kotimaista kaurahiutale 1 kg", 1000), ("Coca-Cola 6 x 330 ml", 1980),
    ("Mehu 1,5 l", 1500), ("Kerma 2 dl laktoositon", 200), ("Banaani", None), ("Iso pakkaus 20 kg", None),
])
def testPackSizeFromTheName(name, size):
    assert packSize(name) == size


@pytest.mark.parametrize("page", [
    "<html>no data</html>", '<script id="__NEXT_DATA__">{broken</script>',
    '<script id="__NEXT_DATA__">{"props": {"pageProps": {}}}</script>',
    skPage("6400000000000", "Another product"),  # the page holds another barcode's product
])
def testAPageWithoutTheProductIsNotRead(page):
    assert productFromPage(page, "6413300025392") is None


class ShopNet:
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    async def __call__(self, method, url, headers, body):
        self.asked.append((url, headers))
        answer = self.answers[len(self.asked) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer


def testSKaupatFollowsItsOneRedirectToTheSameBarcode():
    net = ShopNet([(308, b"/tuote/ingman-pehmea-mieto-maitorahka-500-g-laktoositon/6413300025392"),
                   (200, ingman.encode())])
    product = run(SKaupat("0.3-alpha", net).lookUp("6413300025392"))
    assert product.complete and [url for url, _ in net.asked] == [
        "https://www.s-kaupat.fi/tuote/x/6413300025392",
        "https://www.s-kaupat.fi/tuote/ingman-pehmea-mieto-maitorahka-500-g-laktoositon/6413300025392"]
    assert net.asked[0][1]["User-Agent"] == "Ambrosia/0.3-alpha (https://github.com/Fingaerwen/usefulTrash)"


@pytest.mark.parametrize("answers, outcome", [
    ([(404, b"Sivua ladataan")], None),
    ([(308, b"/tuote/x/6413300025392"), (404, b"")], None),
    ([(308, b"https://elsewhere.example/tuote/a/6413300025392")], PageChanged),
    ([(308, b"/tuote/other/6400000000000")], PageChanged),
    ([(200, b"<html>a new design</html>")], PageChanged),
    ([(500, b"")], FoodSourceError),
    ([CloudError(0, "network", "offline")], FoodSourceError),
])
def testSKaupatAnswers(answers, outcome):
    lookUp = SKaupat("0.3-alpha", ShopNet(answers)).lookUp("6413300025392")
    if outcome is None:
        assert run(lookUp) is None
    else:
        with pytest.raises(outcome):
            run(lookUp)
