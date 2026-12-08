# usefulTrash

usefulTrash is a pair of personal apps made by Fingaerwen for their own use, Talon for the gym and Ambrosia for
food. Both are alpha and still in development. Sign-ups are closed, so only the owner's account can sign in.

[Website](https://fingaerwen.github.io/usefulTrash/) · [About](https://fingaerwen.github.io/usefulTrash/about.html) ·
[Privacy](https://fingaerwen.github.io/usefulTrash/privacy.html) · [Releases](https://github.com/Fingaerwen/usefulTrash/releases)

## What they do

**Talon** follows a training plan: today's workout with its sets, reps and weights, the rest days and a rest timer
between sets. It logs workouts and body weight and shows progress, personal records and a weekly summary. On Android
it can read each day's steps and total calories from Health Connect. Its reminders come at the times in its settings
file.

**Ambrosia** counts calories, protein, fat and carbs against daily targets, with their own numbers for training and
rest days. Food comes in by scanning its barcode or searching the food databases, and goes into the day's meals. It
keeps track of water too, and adds the water for shakes, drinks and finished Talon workouts by itself. Every second
Sunday the bulk check compares the weigh-ins from Talon and suggests a change to the targets, on a bulk or a cut,
and nothing changes until the owner applies it. Ambrosia reads Talon's plan, workouts and weigh-ins and never
changes them.

Talon's plan and Ambrosia's targets are JSON files the apps import, their formats are under [Docs](#docs).

## Where they run

- **Android:** the main home of both apps. They're Python with [Flet](https://flet.dev), plus five extensions in
  `extensions/` with Kotlin halves for Google sign-in, the encrypted sign-in store, notifications, the barcode
  scanner and Health Connect.
- **PC view:** the same app built as a website on GitHub Pages, [Talon's](https://fingaerwen.github.io/usefulTrash/talon/)
  and [Ambrosia's](https://fingaerwen.github.io/usefulTrash/ambrosia/). Both need the owner's sign-in. The bigger
  jobs live here, like importing a plan, editing any day in the history and exporting CSV files.
- **iPhone:** each extension also has a Swift half. On pushes that change the apps, a GitHub workflow builds both
  for the iPhone and starts them in Apple's simulator. Nothing is released for the iPhone from this repo.

## How it works

- **Offline first.** The phone keeps everything in a local database and syncs with the cloud while the app is open.
  Changes made without a connection wait in a queue until it's back. The PC view works online only.
- **The cloud** is a Supabase project, Postgres with its sign-in. Every table has row-level security, and the
  database only changes through the numbered upgrade scripts in `cloud/`. A GitHub workflow pings it every morning
  so the free project never pauses.
- **Backups:** each app backs up its own data to the owner's Google Drive every 30 days and keeps the last 3, and
  the PC views have Back up now. [`docs/restore.md`](docs/restore.md) brings one back.
- **No secrets.** Nothing secret is in the repo, on GitHub or on any server. The apps only carry identifiers that are
  public by design, the Supabase address, its publishable key and the Google client IDs. Sign-in tokens stay on the
  device, encrypted with a key Android's Keystore holds, or the Keychain on the iPhone. A hook blocks any commit that
  looks like it holds a secret, every build is scanned before it's published, and a release stops when the app
  would carry a package version nobody has checked.

## Privacy

The apps use Google for two things, signing in to the owner's account and the Drive files they make themselves for
the backups. They can't see or open any other Drive file. Everything else goes to the owner's own Supabase project
and stays there. The [privacy policy](https://fingaerwen.github.io/usefulTrash/privacy.html) has the details,
Health Connect and the food lookups included.

## The repo

```
apps/gym/      Talon
apps/diet/     Ambrosia
shared/        the code both apps use: cloud, sign-in, sync, backups, the training plan
extensions/    the native parts, each with a Kotlin and a Swift half
cloud/         the numbered upgrade scripts for the cloud database
tools/         scripts that only run on the PC: config, builds, releases, restore, checks
tests/         the tests for all of the above
plans/         Talon's plan file format and an example plan
site/          the website's own pages
docs/          plans, setup, restore and decision records
spikes/        the first feasibility check, kept as a record
.github/       the daily ping and the iPhone check
```

## Building and testing

One virtual environment for the whole repo, on Python 3.14 or 3.15, with every package pinned in
`requirements.txt`:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest
```

The cloud tests run every upgrade script in a local Postgres under podman, and are skipped where podman isn't
installed. The one-time setup of the cloud, Google sign-in and the release key is in
[`docs/setup.md`](docs/setup.md).

## Releases

`tools/buildRelease.py` makes the Android releases. It runs every check, builds the signed APKs, tags the commit
(`gym-v…` for Talon, `ambrosia-v…` for Ambrosia), publishes the PC views to GitHub Pages and makes the GitHub
release with each APK. A release that needs a cloud upgrade waits until the upgrade is in the cloud. The owner's
phone gets the updates from [Releases](https://github.com/Fingaerwen/usefulTrash/releases) through
[Obtainium](https://github.com/ImranR98/Obtainium). The APKs only work with the owner's account.

## Docs

- [`docs/plan.md`](docs/plan.md): the plan for the whole suite and Talon, with every decision and its ID
- [`apps/diet/docs/plan.md`](apps/diet/docs/plan.md): Ambrosia's plan and decisions
- [`docs/setup.md`](docs/setup.md): the one-time setup, the release steps and each release's check on the phone
- [`docs/restore.md`](docs/restore.md): bringing back a backup
- [`docs/phase0.md`](docs/phase0.md): the feasibility checks done before anything was built
- [`docs/adr/`](docs/adr) and [`apps/diet/docs/adr/`](apps/diet/docs/adr): the decision records
- [`GLOSSARY-MAP.md`](GLOSSARY-MAP.md): the words each app uses, with [Talon's](apps/gym/GLOSSARY.md) and
  [Ambrosia's](apps/diet/GLOSSARY.md) glossaries
- [`plans/planFormat.md`](plans/planFormat.md): Talon's plan file format, with
  [an example plan](plans/examplePlan.json)
- [`apps/diet/plans/targetsFormat.md`](apps/diet/plans/targetsFormat.md): Ambrosia's targets file format

## Food data

- **Packaged foods:** [Open Food Facts](https://world.openfoodfacts.org), under the
  [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).
- **Generic foods:** [Fineli](https://fineli.fi), the Finnish food composition database, release 20, © Finnish
  Institute for Health and Welfare (THL), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Ambrosia
  keeps only each food's energy, worked out in kcal from Fineli's kJ, its protein, fat and available carbohydrate,
  writes the names in sentence case and leaves out baby foods and the foods THL has archived. Every change is listed
  in [`apps/diet/src/ambrosia/data/README.md`](apps/diet/src/ambrosia/data/README.md). THL isn't responsible for
  errors in the data or for how it's interpreted.
- **Scans:** a barcode Open Food Facts doesn't have is looked up on [S-kaupat](https://www.s-kaupat.fi), S Group's
  online shop.

## Rights

The repo is public to read. It has no licence, so all rights are reserved. The exceptions are the files that carry
their own licence next to them, and the Fineli data, which stays under CC BY 4.0.
