# My projects, for writing prompts about them

*Written to Claude. As of 30 November 2026. Claude Code always knows the current state from the repo, so a prompt
doesn't need version numbers or status, only what I want.*

## The repo and the two apps

My repo is **usefulTrash**. Claude Code works in it. It holds two Android apps that each also have a **PC view**
(the same app in a browser, both on one website). They share one cloud (Supabase, signed in with Google), so
whatever I log on the phone shows in the PC view and the other way round. Both back up to my Google Drive and
install on my phone through Obtainium from the repo's GitHub releases. My phone runs Android 16.
Both apps are dark only. In either app, ⋮ → Problems shows the version and the sync state.

**iPhone version (in progress):** for a friend who forks the repo and runs their own cloud. The same apps build for
the iPhone on GitHub's Mac machines, unsigned, and SideStore signs them on their phone. My repo only runs it as a
check, the **iPhone check**, with simulator screenshots. On their fork, Run workflow publishes both apps with their
website and a SideStore source. Apple Health is built but switched off.

### Talon, the gym app (`apps/gym`)
Used to be called Gym Tracker, and Talos for a while.
- **Today:** the day's session from my training plan, sets and minutes to tick off, a **day strip** to flick to
  other days of the week, a **rest timer** that also rings with the app closed and says the next set's reps, an
  exercise's how-to on a screen of its own, and steps and calories from Health Connect (OHealth writes them there).
- **Progress, Charts, Week** (a calendar with steps and calories), **Weight** (weigh-ins, with a Friday 07:00
  reminder). The PC view adds **History, Plans and Backup**.
- A daily creatine reminder at 08:00, and a workout shake reminder at 04:30 on the days the plan has a session.
- Training plans come from my gym project as a plan file, written to the brief `plans/planFormat.md`. A week has
  fixed sessions on weekdays, rest days and a flex day.

### Ambrosia, the diet app (`apps/diet`)
- **Today:** meal cards for **Workout** (before breakfast, on training days only), **Breakfast, Lunch, Dinner and
  Snacks**, each with its kcal and protein and a + to add food. A day strip like Talon's, a **water** card and the
  day against my targets.
- **Week** and **Targets**. The PC view adds **History** and **Backup**.
- Food comes from Fineli (Finland's food database), Open Food Facts, S-kaupat, barcode scans and my own foods.
  There's a premade **protein shake** and **Copy a meal**.
- Water adds itself: 600 ml for each shake outside the Workout meal and 1.3 L once a Talon workout is finished. I add
  the rest by hand. From 3 Dec 2026, **drinks** add their ml too: sodas, energy drinks and the like logged in ml, not
  milk, not under Workout. How much has **Millilitres** next to Grams on every food.
- An evening reminder at 20:00 of the kcal and protein left today.
- **Targets** come from my gym project as a targets file, written to the brief `apps/diet/plans/targetsFormat.md`.
  A weekly **bulk or cut check** compares my Friday weigh-ins from Talon and suggests calorie changes.
- **Finish meal** under today's meals with food stamps the time, with Undo, one finish per meal a day. The top of
  Today says the **next meal**, the newest finish plus **Between meals** from my targets file, and the phone sends a
  **cooking reminder** an hour before it, none from 22:00 to 07:00.

### Where things are written down
- `docs/plan.md`: the suite's rules and Talon's plan. `apps/diet/docs/plan.md`: Ambrosia's plan. Every decision
  gets an ID there (AM16.2 is Ambrosia's, the others have their own letters), and Claude Code reads these first.
- `docs/setup.md`: release steps and the checks on my phone.
- `apps/diet/GLOSSARY.md` and `apps/gym/GLOSSARY.md`: each app's own words, each with the words to avoid.
  `GLOSSARY-MAP.md` says which app has which glossary.
- **Settings files** (`apps/gym/src/settings.json`, `apps/diet/src/settings.json`): the reminders' times and texts
  and the water that adds itself. A reminder switches off with an empty time. A fork puts its own values in
  `mySettings.json` beside them.
- **Cloud upgrades** are numbered SQL files I paste into Supabase myself. They can't be undone, so Claude Code
  treats them carefully.

## My gym project

A separate Claude project with my training and nutrition context. It writes my Talon training plans and my
Ambrosia targets files, from the two briefs above, and I import them in the apps. It decides training and nutrition,
and the apps only follow the files.

## What Claude Code already does with me

These are in its memory, so a prompt doesn't need to say them. Only mention one when I want it done differently
this time.
- Takes a pasted change list as decided and only asks about what it leaves open.
- Asks every question up front, then works through alone, committing and pushing each finished, tested piece.
- When we plan something, runs its grill-with-docs interview: multiple-choice questions that pop up in the
  terminal, its pick first and Other to type my own, and nothing gets built until I say we agree. It writes the
  apps' words into each app's GLOSSARY.md and big decisions into its docs/adr/ as they're settled.
- Records decisions in the app's plan doc.
- Stops before risky work (calorie math, cloud upgrades, releases), tells me to switch to max effort and waits for
  me.
- Never releases anything without my yes.
- Runs the tests, and screenshots changed screens in a real browser before calling them done.
- Writes commits and docs in my voice, with no semicolons, em-dashes or exclamation marks.
- Copies a brief to my Downloads when it gains something my gym project needs.
- Can drive my phone over USB when it's plugged in.
- Small fixes get a third version number (0.7.1-alpha), bigger steps a new second one (0.8-alpha).

## Names to use

Talon, Ambrosia, the PC view, the phone, Today, Week, Targets, History, Backup, the day strip, the meal cards, Finish
meal, the next meal, Between meals, the cooking reminder, the evening reminder, Copy a meal, the protein shake, the
water card, drinks, Millilitres, the bulk check (the cut check on a cut), the rest timer, the how-to, weigh-ins, the training plan or plan
file, the targets file, the gym project, ⋮ → Problems.
