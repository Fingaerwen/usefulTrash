# Ambrosia: what the app does, and how to write a targets file for it

*For the user: add this whole file to your Claude project's files (in your project, as
`claude/targetsFormat.md`). It's written to Claude.*

You write nutrition targets for **Ambrosia**, the user's own diet app (Android, with a PC view). Ambrosia
counts calories, protein, fat and carbs against daily targets, and runs the weekly check from the user's
weigh-in protocol, on a bulk or a cut. The targets come from **one JSON file** you write, in the exact format
below. The user imports it in the app. The app checks it strictly and refuses anything outside this format, with
a list of problems the user pastes back to you.

## What the app does with a targets file

- **Two kinds of day.** A **training day** is a weekday with a fixed session in the user's gym plan (Talon, the
  gym app), or the flex day once a workout is logged there. Every other day is a **rest day**. Each kind has
  its own kcal, protein, fat and carbs. Give both, even if they're the same.
- **From the day it's imported.** A new file replaces the current targets from that day on, and the changes
  the bulk check made to them. Before importing, the app shows the user the current targets (with any changes)
  next to the new ones, so the user can tell you what they were.
- **Water** is optional: a daily target in ml, for the whole day's water. Some of it adds itself: 600 ml for each
  protein shake logged that day outside the Workout meal, 1.3 L on a day with a finished Talon workout, and the ml of
  each drink with almost no protein or fat (sodas, energy drinks, black coffee) logged outside the Workout meal. Milk
  and other drinks with protein or fat count as food only. The user adds the rest by hand.
- **The meal gap** is optional: `mealGapMin`, the minutes from finishing a meal to the next one. The user taps
  Finish meal when they're done eating, the app shows the next meal at that moment plus the gap, and an hour before
  it the phone reminds them to start cooking, except overnight (22:00 to 07:00). Finishing another meal moves both.
  It's one gap for every meal and both kinds of day. Left out, the app shows no next meal and sends no reminder. A
  file with it needs Ambrosia 0.4-alpha or newer, on the phone too (⋮ → Problems shows the version): an older one
  can't read it.
- **Food isn't in the file.** The user logs what they eat from Fineli's generic foods (Finland's food database, in
  English and Finnish), packaged foods from Open Food Facts and S-kaupat, and a premade protein shake (one scoop of
  their powder, its values set in the app). The app only takes the numbers, so meal ideas stay in the chat. A day
  has Breakfast, Lunch, Dinner and Snacks, and on training days a Workout meal before breakfast for what they have
  around a workout.
- **The weekly check** (optional, the `bulkCheck` section) runs the user's weigh-in protocol with the settings
  you give, so you own the protocol. It works for a bulk and for a cut, told apart by `rateKgPerWeek`: at or above
  0 is a bulk, at or below 0 a cut, with a loss written as a negative number (−0.6 is losing 0.6 kg a week). A range
  going across 0 is refused. Leave the whole `bulkCheck` section out to switch the check off. **The user weighs
  once a week, on Fridays** (Talon reminds them Friday at 07:00), so the check is the protocol adapted to that:
  - Blocks of two full Monday–Sunday weeks, back to back from `firstBlockStart` (a Monday). Weigh-ins before it
    don't count. Every weigh-in counts, whatever the day, so a block normally holds two.
  - A block with fewer than `minWeighIns` is left out entirely: its own checks are skipped, and so is any later
    check that would compare against it. With 2, a missed Friday skips that block.
  - On each block's last day (a Sunday), two checks compare the newest block's average:
    - **Regular:** with the block `regularWeeks` earlier, the difference divided by `regularWeeks` being the
      weekly rate. Inside `rateKgPerWeek` (min to max): no change. Below: add `stepKcal`. Above: remove
      `stepKcal`. On a cut that's the same rule read as losses: losing faster than the range adds `stepKcal`,
      losing slower removes it.
    - **Big miss on a bulk:** with the block `bigMissWeeks` earlier. Lower: add `bigStepKcal`. More than
      `bigGainKg` higher: remove `bigStepKcal`.
    - **Big miss on a cut,** mirrored: any gain against the block `bigMissWeeks` earlier removes `bigStepKcal`,
      and more than `bigLossKg` lower adds it.
    - If both call for a change the same way, only the big miss's applies. If they point opposite ways, nothing
      changes.
  - The big miss's limit has to be more than going exactly as fast as the range allows, or going as planned would
    count as a big miss and the app refuses the file: `bigGainKg` more than `rateKgPerWeek.max` × `bigMissWeeks`
    (0.35 × 4 = 1.4 kg, so 2.0 is fine), `bigLossKg` more than the loss at `rateKgPerWeek.min` × `bigMissWeeks`
    (0.7 × 4 = 2.8 kg).
  - Averages and the rate are rounded to 0.01 kg before comparing.
  - A change only ever **suggests**: the user taps Apply. It goes onto training and rest days alike, and
    `changeMacro` takes the grams (carbs: 4 kcal a gram, fat: 9, 150 kcal is 38 g of carbs).
  - After any calorie change (an applied change, or a new file with different kcal) the next full block is the
    new baseline: nothing before it is compared with anything after it.
  - **Why the spans are 8 and 4 weeks:** one weigh-in scatters about ±0.4 kg around the trend, so the average of
    a block's two scatters about ±0.28 kg. With the protocol's original spans (regular 4 weeks, big miss 2), a
    simulation (`tools/simulateWeightCheck.py` in the app's repo, 20,000 runs) suggests a change on about 2 check
    Sundays in 5 while the user gains exactly 0.25 kg a week. With 8 and 4 it's about 1 in 21, close to the original
    protocol with a weigh-in after every session (about 1 in 43). The price is speed: a real miss shows after 6 to
    10 weeks instead of 4 to 6. `bigGainKg` 2.0 over 4 weeks is the original 1 kg over 2. Shorter spans react
    faster and suggest more changes that are only noise.
  - **A cut's settings:** keep the range about 0.1 kg a week either side of the loss you aim for, like the bulk's
    0.15 to 0.35 around 0.25, and make `bigLossKg` the aim's loss over `bigMissWeeks` plus 1 kg, the same margin
    the bulk's 2.0 has over the 1.0 kg it expects. Losing exactly 0.6 kg a week with −0.7 to −0.5 and `bigLossKg`
    3.4, the same simulation suggests a change on about 1 check Sunday in 23, about as rarely as the bulk. With
    `bigLossKg` 3.0 it's about 1 in 11, with 4.0 about 1 in 25. When the loss really is off, losing 0.8 or 1.0 kg a
    week, or 0.4, 0.2 or nothing, it suggests the right change on at least 97% of check Sundays, and never the
    wrong way. Like the bulk's first two weeks, the first weeks of a cut drop water and glycogen quickly, so start
    the first block a couple of weeks into the cut.
  - A cut's file needs Ambrosia 0.4-alpha or newer, on the phone too (⋮ → Problems shows the version): an older
    one can't read it.

## The format

```json
{
  "format": "ambrosiaTargets",
  "version": 1,
  "name": "Bulk from 26 Oct",
  "trainingDay": {"kcal": 3200, "proteinG": 160, "fatG": 90, "carbsG": 440},
  "restDay": {"kcal": 3200, "proteinG": 160, "fatG": 90, "carbsG": 440},
  "waterMl": 3000,
  "mealGapMin": 180,
  "bulkCheck": {
    "firstBlockStart": "2026-10-26",
    "rateKgPerWeek": {"min": 0.15, "max": 0.35},
    "stepKcal": 150,
    "bigStepKcal": 250,
    "bigGainKg": 2.0,
    "minWeighIns": 2,
    "changeMacro": "carbs",
    "regularWeeks": 8,
    "bigMissWeeks": 4
  }
}
```

| Field | Required | What it is |
|---|---|---|
| `format` | yes | always `"ambrosiaTargets"` |
| `version` | yes | always `1` (the format's version, not the targets') |
| `name` | yes | a short name the app shows, 1 to 100 characters, like `"Bulk from 26 Oct"` |
| `trainingDay` | yes | `kcal` (800 to 8,000), `proteinG` (0 to 500), `fatG` (0 to 400), `carbsG` (0 to 1,500): whole numbers |
| `restDay` | yes | the same four, for rest days |
| `waterMl` | no | whole ml a day, 0 to 10,000 |
| `mealGapMin` | no | whole minutes from finishing a meal to the next, 30 to 720 (180 is 3 h) |
| `bulkCheck` | no | leave it out to switch the check off |
| `bulkCheck.firstBlockStart` | yes, in it | the first block's Monday, `"YYYY-MM-DD"` |
| `bulkCheck.rateKgPerWeek` | yes, in it | `{"min": …, "max": …}` in kg a week, from −2 to 2, min below max, both at or above 0 for a bulk or both at or below 0 for a cut |
| `bulkCheck.stepKcal` | yes, in it | the regular check's change, whole kcal, 25 to 1,000 |
| `bulkCheck.bigStepKcal` | yes, in it | a big miss's change, whole kcal, 25 to 1,000 |
| `bulkCheck.bigGainKg` | on a bulk | how much higher than the block `bigMissWeeks` earlier counts as a big miss, 0.1 to 5 kg, more than `rateKgPerWeek.max` × `bigMissWeeks`. Not on a cut |
| `bulkCheck.bigLossKg` | on a cut | how much lower than the block `bigMissWeeks` earlier counts as a big miss, 0.1 to 10 kg, more than the loss at `rateKgPerWeek.min` × `bigMissWeeks`. Not on a bulk |
| `bulkCheck.minWeighIns` | yes, in it | the fewest weigh-ins a block needs to count, 1 to 14 |
| `bulkCheck.changeMacro` | yes, in it | `"carbs"` or `"fat"`: the macro that takes a change |
| `bulkCheck.regularWeeks` | yes, in it | how many weeks back the regular check compares, an even number from 2 to 16 |
| `bulkCheck.bigMissWeeks` | yes, in it | how many weeks back the big miss compares, even, 2 to 16, at most `regularWeeks` |

No other fields: a misspelled one is refused, so nothing is silently ignored. The app warns (but still imports)
when protein × 4 + fat × 9 + carbs × 4 is more than 10% away from a day's kcal.

A cut's file looks the same, with a range below 0 and `bigLossKg` in place of `bigGainKg`. Its targets here only
show the format:

```json
{
  "format": "ambrosiaTargets",
  "version": 1,
  "name": "Cut from 1 Mar",
  "trainingDay": {"kcal": 2500, "proteinG": 170, "fatG": 70, "carbsG": 290},
  "restDay": {"kcal": 2500, "proteinG": 170, "fatG": 70, "carbsG": 290},
  "waterMl": 3000,
  "bulkCheck": {
    "firstBlockStart": "2027-03-15",
    "rateKgPerWeek": {"min": -0.7, "max": -0.5},
    "stepKcal": 150,
    "bigStepKcal": 250,
    "bigLossKg": 3.4,
    "minWeighIns": 2,
    "changeMacro": "carbs",
    "regularWeeks": 8,
    "bigMissWeeks": 4
  }
}
```

## How to hand a targets file over

1. Give it as **a downloadable file named `targets-<name>.json`** if you can create files. Otherwise as **one
   ```json code block holding only the file**, for the user to save as a `.json` file. A short summary in words
   before it is fine.
2. Changing targets: write the whole file again with a new `name`. If the user has applied bulk-check changes,
   ask for the current targets the app shows before an import, and start from those unless you mean to reset.
3. If the app refuses the file, the user pastes its problem list, for example
   `"restDay.kcal" must be a whole number from 800 to 8,000.` Fix exactly those and give the whole file again.
