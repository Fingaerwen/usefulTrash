# Talon: what the app does, and how to write a plan for it

*For the user: add this whole file to your Claude project's files, replacing the older copy (in your
project it's `claude/planFormat.md`). It's written to Claude.*

You write training plans for **Talon** (called Gym Tracker until version 0.4), the user's own Android gym app. A plan is **one JSON file**
in the exact format below. The user imports it in the app's PC view, and the app then shows each
day's workout on the phone, logs what was done and suggests the next weights and reps by itself. The app checks every file strictly: anything outside this format is refused, with
a list of problems the user pastes back to you.

## What's new in Talon 0.5-alpha (24 November 2026)

Read this first if you knew an older version of this brief.

- **Drop sets:** a weighted exercise can have a `drop` block, so each set is its reps at the weight and then more
  reps at a lighter weight straight after. Both parts progress on their own. See "A drop set".
- **Machines marked in pounds:** `weightLb` and `incrementLb` instead of `weightKg` and `incrementKg`. The user
  types and sees that machine in lb, and only volume and 1RM turn it into kg.
- **One set at a time:** each tap on an exercise's circle on Today logs the next set, so the user can stop after
  any set.
- **A step up needs every planned set:** a session with fewer sets than the plan gives keeps the target where it
  is, even with every set at `repsMax`.
- **The week's days on Today:** the user can open any workout day of this week and log it, earlier days and days
  ahead too, each saved under its own date.

A plan without the new fields works as before, so a plan written for 0.4 still imports as it is.

## What the app does with a plan

- **A week, Monday to Sunday.** A plan gives each of the 7 days its own session (a workout or a rest
  day), and **today's weekday decides** what the app shows. A missed day is simply missed: nothing
  shifts, and the next day shows its own session. Rest days are rest: there's no "train anyway".
- **The flex day (optional):** one day can make up a session missed earlier that week. Its `makeUp`
  lists the days it can make up, **most important first**. On the flex day the app shows the first
  of those that was missed (a workout day that ended without a workout, or with more than 30% of its
  exercises skipped). If two were missed, only that one is made up. If none was missed, it shows the
  flex day's own exercises: its bonus workout.
- **Moves (optional, with the flex day):** an exercise can move to another day in the weeks the flex
  day makes up certain sessions, like "if Saturday makes up Monday or Thursday, Friday's wrist curl
  moves to the end of Saturday". A moved exercise leaves its `from` day and joins the **end** of its
  `to` day. Moved to the flex day, it joins the end of the session made up there. Each day decides from
  what it knows: on Thursday, Monday to Wednesday are over and Thursday and Friday count as trained.
- **Weekly target:** `weeklyTarget` is how many workouts a week the user aims for (weeks run Monday to
  Sunday). It drives the "week 2/5" counter and the streaks, and can't be more than the plan's
  workout days. A workout counts when at most 30% of its exercises are skipped.
- **One workout per day.** The Today screen shows the session's title, the weekday and each exercise in
  the plan's order, like `Bench Press  4×8 @ 80 kg`, with the rest time and the notes underneath:
  ```
  Upper · Monday · week 2/5
  Bench Press   4×8 @ 80 kg              [✓]
    rest 2:00 · "pause at bottom"   ▾ sets · skip
  Dips          3×8                      [✓]
  Incline Walk  15 min                   [✓]
             [ Finish workout ]
  ```
  On the flex day making up Monday, the top line reads `Upper · Saturday, for Monday · week 4/5`. A
  lift logged as plates per side shows its weight as `@ 20 kg/side`. Each tap on an exercise's circle
  logs the next set as targeted, and the user can open it to enter each set's reps and kg, or skip it.
- **Tapping an exercise's name shows its how-to** on a screen of its own, from the plan's optional `setup`,
  `howTo` and `form` fields (a plan without them works too: the app then says there's no how-to). X closes it and
  puts the user back where they were:
  ```
  ✕  Bench Press
     pause at bottom
  Setup
    Flat bench in a rack, safety pins just below chest height
  How to
    1. Lie back with your eyes under the bar
    2. Grip a little wider than your shoulders
  Form
    •  Shoulder blades squeezed together and down
  ```
  `notes` stays the one short cue that's always visible on Today, and shows under the name here too. `form` is the
  full list, shown on a tap.
- **Progression is automatic, so a plan gives only the rep range.** Give each exercise a rep range,
  and each weighted one `"weightKg": 1` (see below). Don't write week-by-week weights. The app's rules:
  - One rep target for all sets, starting at `repsMin`.
  - Every set hits the target → next time, the lowest set's reps + 1.
  - Every planned set reaches `repsMax` → add the weight step (`incrementKg`, per side for a `platesPerSide`
    lift) and go back to `repsMin`. A session with fewer sets than the plan's never steps up.
  - Two or more sets under `repsMin` is a miss (a 1-set exercise: that set). Two misses in a row → back
    to the last lower weight that worked, at the reps achieved there. After such a drop, it takes two
    sessions at the top of the range to go heavier again.
  - A session done at another weight than the target starts afresh at that weight (judged against
    `repsMin`). That's how the user's real weight replaces the 1 kg placeholder.
  - **An exercise on several days progresses separately on each day:** its own target, weight and
    drop-backs per day, so a lift done fresh on Monday and tired on Wednesday doesn't drag either
    down. Its history, PRs and charts stay one.
  - **The flex day and moves:** a made-up session uses and updates the targets of the day it stands in
    for (Saturday doing Monday's session uses Monday's targets), and a moved exercise uses and updates
    the targets of the day it came from.
  - Bodyweight exercises progress in reps only, past `repsMax` too. Cardio has a minutes target.
  - **The user can change weights in the app:** an exercise's weight on each day (that day's target then
    starts again at `repsMin`) and its weight step.
- **Drop sets (optional):** an exercise can be a drop set, where every set is its reps at the weight and then more
  reps at a lighter weight straight after, like 8 kg for 5 then 5 kg for 15. Give it a `drop` block with the drop's
  own rep range (see "A drop set" below). Both parts progress by the rules above, each on its own: the heavy part
  by `repsMin`/`repsMax` and its step, the drop by the drop's range and step. The plan gives the drop no weight:
  the user logs or sets it in the app, like every weight.
- **Machines marked in pounds:** for a machine whose weight stack is marked in lb, write `"weightLb": 1` and
  `"incrementLb"` (the stack's step in lb, like 10) instead of `weightKg` and `incrementKg`. The user then types and
  sees that machine's weights in lb, and the app turns them into kg only for volume and estimated 1RM. Don't
  convert anything: give the step in lb as the machine shows it.
- **Weights come from the user, never from the plan.** Every weighted exercise in a plan has
  `"weightKg": 1`: a placeholder, not a weight. The user sets each real weight in the app, or logs the
  real weight the first time, which restarts the target at that weight. So never ask the user for
  starting weights, never pick other weights, and never treat 1 kg as a mistake, also in a plan the user
  pastes back to you.
- **Deloads are the app's job:** a week at the same weights, half the sets (rounded up) and a rep target
  3 below the usual one. The app starts one by itself, from the next Monday, when two or more
  `compound` lifts go backwards: at their target weight, the same set falls short of the rep target in
  two sessions in a row on the same day. Otherwise week 8 is a deload at the latest, counting weeks from
  the end of the last deload (the first time, from the week of the first workout). The user can also
  start one by hand. Deload sessions don't count for progression: afterwards every target picks up where
  it left off. So mark the compound lifts, and don't write deload weeks into a plan.
- **Volume and estimated 1RM** count the real load: a lift logged as plates per side is doubled and
  gets its bar or sled added, and a two-dumbbell lift is doubled. That's why `dumbbells` and
  `platesPerSide` exist. **The user doesn't weigh bars: leave `barKg` out**, and the app estimates the
  bar or sled from the words in the exercise's name or ID: a barbell 20 kg, an EZ bar 10, a trap or hex
  bar 25, a Smith machine 15, a hack squat sled 30, a leg press sled 50, a lever machine's arms nothing.
  So say which bar or machine it is in the `name`, like `"Preacher curl (EZ bar)"` or
  `"Smith machine squat"` (a Smith machine is `"machine"`).
- **History follows the `exerciseId`.** The same ID means the same exercise on every day and in every
  later plan, so its history, PRs and charts carry on. A new ID starts a new history (the app asks if a
  new ID looks like a known exercise with a similar name).
- **Importing a new plan:** it takes effect today, or tomorrow if a workout is already logged today.
  **Exercises the user has trained (or set a weight for in the app) keep their current weights**, so
  the plan's 1 kg never replaces them. An exercise that's new, or never trained, starts at 1 kg until the
  user sets or logs its weight. A known exercise on a day it wasn't on before starts at its latest weight
  from any day.
- **Also in the app, but not part of a plan:** daily step counts, PRs and estimated 1RM, volume,
  streaks, a weekly summary, a daily creatine reminder at 08:00, a workout shake reminder at 04:30 on each
  day with a session (rest days decide it) and a Weight tab for the Friday weigh-ins,
  which Ambrosia, the user's diet app, uses for its bulk check. A plan holds training only.

## What isn't supported, and what to do instead

| Wanted | Do this instead |
|---|---|
| Different reps or weights per set (pyramids, top set + back-off sets) | All sets of an exercise share one rep range and one weight. For a top set plus back-offs, use two exercises with their own IDs, like `"squatTopSet"` (1 set) and `"squatBackOff"` (3 sets). A drop set (a lighter part right after each set) is supported: see `drop` |
| A heavy and a light day of the same lift (different rep ranges or weights) | Two IDs, like `"squatHeavy"` and `"squatLight"`. Each is tracked on its own. Only the number of sets may differ between days under one ID |
| Doing a missed session on another day than the flex day, or training on a rest day | Not possible: the weekday decides. Use the flex day's `makeUp` for missed sessions |
| Two flex days, or a flex day that is a rest day when nothing was missed | One flex day, and it has its own (bonus) exercises |
| %1RM, RPE or RIR, tempo, pauses, warm-up sets, supersets, circuits, alternatives | Write it in `notes` (one line). Supersets: put the exercises next to each other and say so in their notes |
| Timed holds (plank, wall sit) | `"bodyweight"` with reps meaning seconds (at most 100), and `notes` saying "reps = seconds" |
| Cardio distance, pace, intervals, heart rate | Only `minutes`. Put the rest in `notes` |
| Weighted pull-ups or dips (added weight) | `"equipment": "machine"`, `"weightKg": 1` like every weighted exercise (the user logs the added weight), its own ID like `"weightedPullUp"` |
| Assisted machines (more weight = easier) | Not supported: the app would add weight to progress. Use another exercise |
| Kettlebells / cables, Smith machine, any stack / bands | `"dumbbell"` (weight of one bell) / `"machine"` / `"bodyweight"` |
| One arm or leg at a time | Reps per side. Say "per side" in `notes`. Dumbbell weight is one dumbbell, with `"dumbbells": 1` |
| Pounds | A machine marked in lb: `weightLb` and `incrementLb` (see above). Anything else is in kg: convert, at most 2 decimals |
| Deload weeks | The app runs them itself (see above). Mark the compound lifts with `"compound": true` |
| Blocks, week-by-week changes | Not inside one plan. When it's time, write a new version of the plan for the user to import |
| Pictures, videos or links showing an exercise | Describe it in words in `setup`, `howTo` and `form` |
| Machine settings (seat height, pin position) | In `setup`, like `"seat at notch 4, back pad upright"` |

## The file

| Field | Needed | What it is |
|---|---|---|
| `planId` | yes | camelCase ID for the plan, like `"upperLower"`. Keep it when you revise the plan |
| `name` | yes | shown in the app, up to 100 characters |
| `version` | yes | whole number, 1 or more. Raise it by 1 every time the plan changes |
| `weeklyTarget` | yes | workouts a week, 1 to 7, and not more than the week's workout days |
| `week` | yes | the 7 days in order, Monday first. At least one of them a workout |

### A day

| Field | Needed | What it is |
|---|---|---|
| `day` | yes | `"monday"`, `"tuesday"`, … `"sunday"`: the day's place in the week, in order |
| `title` | yes | like `"Push"`, `"Upper A"` or `"Rest"`, up to 50 characters |
| `restDay` | for rest days | `true` makes the day a rest day. A rest day has no exercises |
| `exercises` | for workouts | a list of at least one exercise, in the order they're done |
| `makeUp` | flex day only | the earlier days of the week it makes up, most important first, like `["monday", "thursday"]`. Each a workout day before the flex day. At most one day has it |
| `moves` | no, flex day only | exercises that move in the weeks the flex day makes up certain days. A list of moves (below) |

### A move

| Field | Needed | What it is |
|---|---|---|
| `exerciseId` | yes | an exercise of the `from` day |
| `from` | yes | the day it leaves. A workout day, not the flex day itself |
| `to` | yes | the day it joins, at the end. A workout day. The flex day means the end of the session it makes up |
| `when` | yes | the days from `makeUp` that trigger the move, like `["monday", "thursday"]` |

The moved exercise keeps its settings from the `from` day. It can't move into a workout that already
has it, and an exercise moves at most once for each made-up day.

### A strength exercise

| Field | Needed | What it is |
|---|---|---|
| `exerciseId` | yes | camelCase letters and digits, starting with a small letter, like `"benchPress"` (up to 100 characters) |
| `name` | yes | shown in the app, up to 100 characters |
| `type` | no | `"strength"` is the default. Leave it out |
| `equipment` | yes | `"barbell"`, `"dumbbell"`, `"bodyweight"` or `"machine"` |
| `sets` | yes | 1 to 20. May differ between days for the same exercise |
| `repsMin`, `repsMax` | yes | the rep range, 1 to 100 each, `repsMin` not above `repsMax` |
| `weightKg` | yes, except bodyweight (or `weightLb`) | **always `1`**: a placeholder, never a real weight. The user sets the real weight in the app or logs it the first time, so don't ask for it, don't pick another number and don't treat 1 as a mistake. (In the app, the weight is **one** dumbbell for dumbbells, and the plates on **one** side with `platesPerSide`.) |
| `body` | see below | `"upper"` or `"lower"`: the default weight step, upper 2.5 kg, lower 5 kg |
| `incrementKg` | see below | the weight step, 0.01 to 100 kg, at most 2 decimals. Overrides `body`. Set it for dumbbells (e.g. 1 or 2) and machines (the stack's step). With `platesPerSide`, it's per side too |
| `weightLb`, `incrementLb` | no, instead of `weightKg` and `incrementKg` | for a machine marked in pounds: `"weightLb": 1` (a placeholder, like `weightKg`) and the stack's step in lb. Never both `weightKg` and `weightLb` |
| `drop` | no, weighted only | a drop set: `{"repsMin": 12, "repsMax": 15}`, see "A drop set" below |
| `dumbbells` | dumbbell only, yes | `2` for one in each hand, `1` for a single dumbbell (held in both hands, or one arm at a time) |
| `platesPerSide` | no, barbell or machine | `true` when the user logs the plates on one side of a bar or plate-loaded machine. Volume and 1RM double it |
| `barKg` | no, barbell or machine | **leave it out**: the app estimates the bar or sled from the `name` (see above), and the user doesn't weigh bars, so never ask for one |
| `compound` | no | `true` for a compound lift (squat, bench, row, press, deadlift, pull-up…). The deload trigger watches these |
| `restSec` | no | rest between sets in seconds, 0 to 3600: the app's rest timer runs this long |
| `notes` | no | the short cue always shown on the Today screen, **one line**, up to 500 characters |
| `setup` | no | how-to: the machine or equipment needed and how to set it up, **one line**, up to 300 characters |
| `howTo` | no | how-to: the steps to do it, in order, as a **list of lines**, like `["Lie back…", "Grip…"]`. 1 to 12 lines, each one line of up to 200 characters, without numbers (the app numbers them) |
| `form` | no | how-to: form cues and common mistakes, a **list of lines** like `howTo`. 1 to 12 lines of up to 200 characters |

A weighted exercise (not bodyweight) needs `body` or `incrementKg` (`incrementLb` in pounds, where `body` means
upper 5 lb, lower 10 lb). A bodyweight exercise has no `weightKg` or `weightLb` (and an `incrementKg` there is
ignored, with a warning).

### A drop set

`"drop": {"repsMin": 12, "repsMax": 15}` on a weighted exercise. Every set is then its reps at the weight,
followed by the drop's reps at a lighter weight. The drop has its own rep range (1 to 100 each, `repsMin` not
above `repsMax`) and optionally its own step, `incrementKg` (or `incrementLb` for a machine in pounds). Without
one it uses the exercise's step. No weight for the drop: the user sets it in the app. Nothing else goes in the
block. An exercise on several days needs the same `drop` on each.

### A cardio exercise

`"type": "cardio"`, `exerciseId`, `name`, `minutes` (1 to 600) and optionally `notes`, `setup`, `howTo`
and `form`. Nothing else.

### The how-to

`setup`, `howTo` and `form` describe the exercise, so give them **once**: when an exercise is on several
days, a day that leaves one out shows the one from the first day that has it. A day can still give
its own (it then shows that one instead), and nothing has to match. Write them for someone standing at the
machine: short, plain lines, one idea each.

### Rules the app enforces

- Each exercise can be in a day only once.
- An exercise on several days needs **identical settings on each**. Only `sets`, `notes`, `restSec`
  and the how-to may differ. Otherwise give it a different ID.
- **No other fields.** An unknown field is refused, so a typo like `"repMin"` can't slip through.
  No field twice in one block. The old `"cycle"` format is refused too: plans now use `"week"`.
- Plain JSON (UTF-8): no comments, no trailing commas, no `NaN` or `Infinity`, numbers as numbers
  (`80`, not `"80"`), `true`/`false` as booleans. Text is one line: no line breaks. For several
  lines (`howTo`, `form`), use a list of one-line texts. No empty lines in it.

## Example

Five core days, a flex day and a rest day. `overheadExtension` is on Monday and Wednesday with the same
settings (only the notes differ), `seatedLegCurl` has 4 sets on Tuesday and 3 on Friday, `plank` uses
reps as seconds, the bench press and leg press are logged as plates per side, and the T-bar row as all
its plates on one pin. The hammer curl is a drop set and the lat pullover machine is marked in pounds.
Saturday makes up a missed session (Upper first), and two of Friday's exercises move in some weeks. The bench
press and the pull-up have a how-to. Every weighted exercise has `"weightKg": 1` (`"weightLb": 1` in pounds).

```json
{
  "planId": "upperLowerPushPull",
  "name": "Upper / Lower / Push / Pull",
  "version": 1,
  "weeklyTarget": 5,
  "week": [
    {"day": "monday", "title": "Upper", "exercises": [
      {"exerciseId": "benchPress", "name": "Bench Press", "equipment": "barbell", "body": "upper", "compound": true,
       "platesPerSide": true, "incrementKg": 1.25,
       "sets": 3, "repsMin": 6, "repsMax": 10, "weightKg": 1, "restSec": 150, "notes": "pause on the chest",
       "setup": "Flat bench in a rack; bar at the height of your straight arms, safety pins just below chest height",
       "howTo": ["Lie back with your eyes under the bar, feet flat on the floor",
                 "Grip a little wider than your shoulders", "Unrack, lower to mid-chest, pause, press back up"],
       "form": ["Shoulder blades squeezed together and down", "Wrists straight over the elbows",
                "Bum stays on the bench"]},
      {"exerciseId": "tBarRow", "name": "T-Bar Row", "equipment": "machine", "incrementKg": 5, "compound": true,
       "sets": 3, "repsMin": 8, "repsMax": 12, "weightKg": 1, "restSec": 120, "notes": "all plates on the one pin"},
      {"exerciseId": "overheadExtension", "name": "Overhead Dumbbell Extension", "equipment": "dumbbell",
       "dumbbells": 1, "incrementKg": 2, "sets": 3, "repsMin": 10, "repsMax": 15, "weightKg": 1, "restSec": 90}
    ]},
    {"day": "tuesday", "title": "Lower A", "exercises": [
      {"exerciseId": "legPress", "name": "Leg Press", "equipment": "machine", "incrementKg": 5, "compound": true,
       "platesPerSide": true, "sets": 3, "repsMin": 10, "repsMax": 15, "weightKg": 1, "restSec": 120,
       "setup": "Seat at notch 4; feet shoulder-width in the middle of the platform"},
      {"exerciseId": "seatedLegCurl", "name": "Seated Leg Curl", "equipment": "machine", "incrementKg": 5,
       "sets": 4, "repsMin": 10, "repsMax": 15, "weightKg": 1, "restSec": 90},
      {"exerciseId": "plank", "name": "Plank", "equipment": "bodyweight",
       "sets": 3, "repsMin": 30, "repsMax": 60, "restSec": 60, "notes": "reps = seconds held"}
    ]},
    {"day": "wednesday", "title": "Push", "exercises": [
      {"exerciseId": "overheadPress", "name": "Overhead Press", "equipment": "barbell", "body": "upper",
       "compound": true, "sets": 3, "repsMin": 6, "repsMax": 10, "weightKg": 1, "restSec": 150},
      {"exerciseId": "lateralRaise", "name": "Lateral Raise", "equipment": "dumbbell", "dumbbells": 2,
       "incrementKg": 1, "sets": 3, "repsMin": 12, "repsMax": 20, "weightKg": 1, "restSec": 60},
      {"exerciseId": "overheadExtension", "name": "Overhead Dumbbell Extension", "equipment": "dumbbell",
       "dumbbells": 1, "incrementKg": 2, "sets": 3, "repsMin": 10, "repsMax": 15, "weightKg": 1, "restSec": 90,
       "notes": "after the presses: fewer reps than Monday is normal"}
    ]},
    {"day": "thursday", "title": "Pull", "exercises": [
      {"exerciseId": "pullUp", "name": "Pull-up", "equipment": "bodyweight", "compound": true,
       "sets": 3, "repsMin": 5, "repsMax": 10, "restSec": 120,
       "setup": "Pull-up bar, or the pull-up handles of the cable tower",
       "howTo": ["Hang with straight arms, hands just wider than your shoulders, palms forward",
                 "Pull until your chin is over the bar", "Lower all the way down"],
       "form": ["No swinging or kicking", "Shoulders down, away from your ears"]},
      {"exerciseId": "preacherCurl", "name": "Preacher Curl", "equipment": "machine", "incrementKg": 2.5,
       "sets": 3, "repsMin": 10, "repsMax": 15, "weightKg": 1, "restSec": 75},
      {"exerciseId": "hammerCurl", "name": "Hammer Curl", "equipment": "dumbbell", "dumbbells": 2, "incrementKg": 1,
       "sets": 3, "repsMin": 4, "repsMax": 6, "weightKg": 1, "restSec": 90, "notes": "drop straight to the lighter pair",
       "drop": {"repsMin": 12, "repsMax": 15}},
      {"exerciseId": "latPullover", "name": "Lat Pullover Machine", "equipment": "machine", "incrementLb": 10,
       "sets": 3, "repsMin": 10, "repsMax": 12, "weightLb": 1, "restSec": 90}
    ]},
    {"day": "friday", "title": "Lower B", "exercises": [
      {"exerciseId": "romanianDeadlift", "name": "Romanian Deadlift", "equipment": "barbell", "body": "lower",
       "compound": true, "platesPerSide": true, "incrementKg": 2.5,
       "sets": 3, "repsMin": 8, "repsMax": 12, "weightKg": 1, "restSec": 150},
      {"exerciseId": "seatedLegCurl", "name": "Seated Leg Curl", "equipment": "machine", "incrementKg": 5,
       "sets": 3, "repsMin": 10, "repsMax": 15, "weightKg": 1, "restSec": 90},
      {"exerciseId": "rearDeltMachine", "name": "Rear Delt Machine", "equipment": "machine", "incrementKg": 5,
       "sets": 3, "repsMin": 12, "repsMax": 20, "weightKg": 1, "restSec": 60},
      {"exerciseId": "behindBackWristCurl", "name": "Behind-the-Back Wrist Curl", "equipment": "barbell",
       "incrementKg": 2.5, "sets": 2, "repsMin": 12, "repsMax": 20, "weightKg": 1, "restSec": 60}
    ]},
    {"day": "saturday", "title": "Flex", "makeUp": ["monday", "thursday", "wednesday", "tuesday", "friday"],
     "moves": [
       {"exerciseId": "behindBackWristCurl", "from": "friday", "to": "saturday", "when": ["monday", "thursday"]},
       {"exerciseId": "rearDeltMachine", "from": "friday", "to": "thursday", "when": ["wednesday"]}
     ],
     "exercises": [
       {"exerciseId": "inclineWalk", "name": "Incline Walk", "type": "cardio", "minutes": 30,
        "notes": "incline 10, 5 km/h"}
     ]},
    {"day": "sunday", "title": "Rest", "restDay": true}
  ]
}
```

## How to hand a plan over

1. Know before writing: workouts per week and the equipment available. Don't ask for starting weights:
   every weighted exercise gets `"weightKg": 1`, and the user sets the real weights in the app. Don't ask
   for bar or sled weights either: leave `barKg` out.
2. Check the plan against every rule above, then give it as **a downloadable file named
   `<planId>-v<version>.json`** if you can create files. Otherwise as **one ```json code block holding
   only the plan**, for the user to save as a `.json` file. A short summary in words before it is fine.
3. Revising a plan: keep the `planId`, raise `version` by 1, keep every `exerciseId` for the same
   exercise (never rename one). Keep `"weightKg": 1` on every weighted exercise, new ones included: the
   app keeps the user's weights for known exercises, and the user sets the new ones. Keep each
   exercise's `setup`, `howTo` and `form` too, unless the user asks to change them: the app shows only
   what the plan in use has.
4. If the app refuses the file, the user pastes its problem list, for example
   `Tuesday "Lower A", exercise 3 "Plank": a bodyweight exercise has no "weightKg". Its progress is counted in reps.`
   Fix exactly those and give the whole file again.
