# Ambrosia's bundled data

`fineliFoods.tsv.gz` holds Ambrosia's generic foods, made by `apps/diet/makeFineliFoods.py` from Fineli's open data
(apps/diet/docs/plan.md AM13.3).

**Source:** Fineli, the Finnish food composition database, release 20, https://fineli.fi. Copyright 2015 Finnish
Institute for Health and Welfare (THL, Terveyden ja hyvinvoinnin laitos). Licence: Creative Commons Attribution 4.0
(CC BY 4.0), https://creativecommons.org/licenses/by/4.0/. THL is not responsible for any errors or inaccuracies in
the data, or for any consequences of misinterpreting it.

**What was changed:** only each food's Fineli number, English and Finnish names, energy, protein, fat and available
carbohydrate (CHOAVL) per 100 g are kept, with energy worked out in kcal from Fineli's kJ (divided by 4.184). The
names are written in sentence case instead of capitals. Two fields are added for the search: whether Fineli files the
food as a dish, whether its name holds a brand or product name, and how many of Fineli's recipes use it. Baby foods,
infant formulas, the foods THL has archived and the few without all four values are left out.
