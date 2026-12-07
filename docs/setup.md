# Talon and Ambrosia: one-time setup (plan 12b, apps/diet/docs/plan.md 4h)

Done once per app, before its first release: Gym Tracker's (now Talon, AM1.4) before 0.1-alpha (published 2026-10-14),
Ambrosia's before 0.1-alpha at the joint release with Talon 0.4-alpha (sections 1d, 2b, 6b and 8). Nothing secret
appears here: the fingerprints and names below are public by design (anyone can read them from the APK).

## 1. Cloud upgrade 001 (you, in Supabase)
1. Open [your Supabase projects](https://supabase.com/dashboard/projects) → the project → **SQL Editor**
   (left sidebar) → **New query**.
2. Run `select version();`. It must say **PostgreSQL 17**, the version the cloud tests use. If it
   doesn't, stop and tell me.
3. New query → paste the whole of
   [`cloud/001_baseTables.sql`](https://github.com/Fingaerwen/usefulTrash/blob/main/cloud/001_baseTables.sql)
   (GitHub's **Copy raw file** button copies it) → **Run**.
4. The last line must read `upgrade 001 done`. A failure changes nothing, and running it twice is refused.

This removes the Phase 0 test table, so the Phase 0 app's note checks stop working (it gets
uninstalled once Gym Tracker works).

### 1b. Cloud upgrade 002 (you, in Supabase, added 2026-10-23)
The same way: New query → paste the whole of
[`cloud/002_settingsAndDeloads.sql`](https://github.com/Fingaerwen/usefulTrash/blob/main/cloud/002_settingsAndDeloads.sql)
→ **Run**. The last line must read `upgrade 002 done`. It adds the tables for weights and weight steps you
set in the app and for deloads you start by hand (WD2.1, WD2.4). It only adds tables, and it refuses to run
twice or before 001.

### 1c. Back up now's page (you, in Google Cloud, added 2026-10-24)
Only for the PC view's **Back up now** (BK1.1). The phone's automatic backups don't need it.
Google Cloud console → **APIs & Services** → **Credentials** → the **Web** client (the one whose ID the app
uses) →
- **Authorized JavaScript origins:** add `https://fingaerwen.github.io` if it isn't there.
- **Authorized redirect URIs:** add `https://fingaerwen.github.io/usefulTrash/driveToken.html`.

→ **Save**. It can take a few minutes to apply. Nothing secret is involved: both addresses are public.

### 1d. Cloud upgrade 003 (you, in Supabase, at the joint release, done 2026-10-28)
For Talon 0.4-alpha and Ambrosia 0.1-alpha. In the release order (plan 14c): your phone has synced (nothing
waiting), a fresh backup exists, then New query → paste the whole of
[`cloud/003_ambrosiaAndWeighInTime.sql`](https://github.com/Fingaerwen/usefulTrash/blob/main/cloud/003_ambrosiaAndWeighInTime.sql)
→ **Run**. The last line must read `upgrade 003 done`. It adds Ambrosia's tables and the time of today's weigh-in.
It only adds, refuses to run twice or before 002, and Talon 0.3 keeps syncing after it.

## 2. Two Android sign-in clients (you, in Google Cloud)
Google Play services only hands a sign-in token to an app whose package and signing key it knows.
Gym Tracker is a new package, so it needs its own clients, in the same project as the Web client.

[Google Auth Platform → Clients](https://console.developers.google.com/auth/clients) → **CREATE CLIENT**
→ Application type **Android**, twice:

| Client | Package name | SHA-1 certificate fingerprint |
|---|---|---|
| Gym Tracker (release key) | `io.github.fingaerwen.gymtracker` | `A8:08:97:5C:B8:29:C7:2F:A7:0A:7C:EB:C9:5E:99:04:05:3D:82:BF` |
| Gym Tracker (debug key, test builds) | `io.github.fingaerwen.gymtracker` | `57:92:1B:25:A7:0A:93:21:E8:2A:EA:45:A8:97:B3:3F:10:CC:29:D2` |

No client secret is involved (Android clients have none). The ownership check is optional. Skip it.

### 2b. Ambrosia's two Android sign-in clients (you, in Google Cloud, before the joint release, done 2026-10-28)
The same way, twice, for Ambrosia's package. One release key signs both apps, so the fingerprints are the same:

| Client | Package name | SHA-1 certificate fingerprint |
|---|---|---|
| Ambrosia (release key) | `io.github.fingaerwen.ambrosia` | `A8:08:97:5C:B8:29:C7:2F:A7:0A:7C:EB:C9:5E:99:04:05:3D:82:BF` |
| Ambrosia (debug key, test builds) | `io.github.fingaerwen.ambrosia` | `57:92:1B:25:A7:0A:93:21:E8:2A:EA:45:A8:97:B3:3F:10:CC:29:D2` |

Without them, sign-in and the Drive backups fail on the phone. The PC view doesn't need them.

## 3. The daily ping's two variables (you, on GitHub)
1. [Settings → Secrets and variables → Actions → Variables](https://github.com/Fingaerwen/usefulTrash/settings/variables/actions)
   → **New repository variable**, twice, with the same values as in your `.env`:
   - `SUPABASE_URL`
   - `SUPABASE_PUBLISHABLE_KEY` (the publishable one, never the secret one)
2. [The dailyPing workflow](https://github.com/Fingaerwen/usefulTrash/actions/workflows/dailyPing.yml)
   → **Run workflow**. Both steps should be green: `ping: ok` and `keep-alive: 204`.

They're variables, not secrets (RL2.1): both values are public by design and already sit in the PC
view's website files. GitHub shows a step's variables in its log for the same reason.

## 4. The release key's backup (you, once)
The release key was made with `tools/makeSigningKey.py` into `~/.local/share/usefulTrash/signing`
(the key file and its password file, readable only by you, the password was never shown). Copy that
whole folder to your second drive (G3a). Without it, updates can't be installed over the app: you'd have
to uninstall, reinstall and sign in again (only changes not yet synced would be lost).

## 5. A release
0.1-alpha was published on 2026-10-14, before the weekly schedule and everything after it. 0.2-alpha on
2026-10-24 (RL4.1). 0.3-alpha needs no cloud upgrade. Talon 0.4-alpha and Ambrosia 0.1-alpha come out together
and need cloud upgrade 003 (section 1d). Both were built, tagged and the site published on 2026-10-28, with 003
in the cloud the same day.
1. Once the release's cloud upgrade is done (if it has one), I run `python3 tools/buildRelease.py talon` (or
   `ambrosia`, or `talon ambrosia` for both at once) with `--cloudReady`: every check, the signed APKs, the tags,
   and the site published to GitHub Pages: the start page at `https://fingaerwen.github.io/usefulTrash/` with both
   PC views, `talon/` and `ambrosia/`. An app that isn't in the release keeps the PC view it has there. If the
   tag is already there on the same commit (you published the GitHub release first, or a run stopped before the
   site), the script picks it up and carries on (RL5.1). If Flet's build pulled a newer version of one of its
   packages than `tools/bundledPackages.txt` lists, it stops (SR1.8): I look at the new version, update the list
   and run it again.
2. The script then makes each GitHub release itself through `gh` (RL6.1, from 2 Dec 2026): title `Talon <version>`
   or `Ambrosia <version>`, like `Talon 0.4-alpha`, not a pre-release (Obtainium skips those), with the APK. A
   release you published first only gets the APK if it's missing, and GitHub's checksum of the APK has to be this
   build's. If `gh` isn't signed in, its token ran out or GitHub refuses, it prints the link and you make the release
   on the website like before: the title as above, **not** a pre-release, and drag in the APK it names.
3. On the phone, Obtainium offers it as an update (Talon). Ambrosia's first gets its entry then (section 6b, step 2).

### 5b. The token for the GitHub releases (you, once, then when it runs out)
`gh` makes the releases with a token that can only write usefulTrash's contents, kept in the PC's keyring.
1. https://github.com/settings/personal-access-tokens/new → name `usefulTrash releases`, an expiration (a year is
   fine) → **Repository access**: Only select repositories, `usefulTrash` → **Repository permissions**: Contents,
   Read and write (Metadata read-only comes with it) → Generate, copy it.
2. In a Konsole tab of your own, so the token never goes through the chat: `gh auth login` → GitHub.com → SSH →
   Skip (uploading a key) → Paste an authentication token → paste it.
3. When it runs out, the release script says `gh isn't signed in to GitHub, or its token ran out` and falls back to
   the website. Make a new one the same way.

## 6. On the phone
1. **Obtainium** → **+** (Add App) → source URL `https://github.com/Fingaerwen/usefulTrash` → **Add**,
   then install Gym Tracker. Later releases come as updates in Obtainium.
2. Open it → **Sign in with Google** → it downloads your data → Today. From 0.3-alpha, the first time
   it opens after its first sync, Google asks once whether Gym Tracker may keep files in your Drive (the
   automatic backup, every 30 days): **Allow**.
3. No battery setting up front (BT1.1). Only if a reminder arrives late (the 08:00 creatine reminder, or the
   Friday 07:00 weigh-in from 0.3-alpha): Settings → Apps → Gym Tracker → Battery → **Unrestricted**.
4. The Phase 0 app was uninstalled on 2026-10-14 (PH1.1).

### 6b. Two apps from one repo in Obtainium (one step before the joint release, one on release day)
Both apps' releases come from the same repo, so each Obtainium entry needs a filter, or it would take the other app's
release as its own newest one:
1. The existing entry (Gym Tracker, Talon from 0.4-alpha) → the pencil (Additional options) → **Filter release
   titles by regex**: `^(Talon|Gym Tracker)` → back, it saves by itself. Both names, so it still knows its current
   release before Talon's is out. **Done 2026-10-28**, it still shows 0.3-alpha as installed and latest.
2. **On release day, once Ambrosia's release is out** (before that Obtainium refuses with "Could not find a suitable
   release"): **+ Add** → the same source URL `https://github.com/Fingaerwen/usefulTrash` → **Filter release titles
   by regex**: `^Ambrosia` → further down, switch off **Try inferring app ID from source code** (the repo holds two
   apps, so it could guess Talon's) → the **+** beside the URL, then install Ambrosia.

Leave **Fallback to older releases** on in both, it's the default. With it an entry skips the other app's release
when that one is GitHub's newest.

## 7. The check on your phone (0.2-alpha and 0.3-alpha)
What only the phone can show (Staging: each release is checked on your phone before the next one starts, 0.3-alpha
was built before 0.2-alpha's check, ST1.3, so this list covers both).
Anything that looks wrong: ⋮ → Problems → **Copy**, and paste it to me.
1. **Start:** ⋮ → Problems: the top line reads `Gym Tracker 0.3-alpha · schema 2 · started in … s`, under 5 s
   (check 8).
2. **Plan:** import it in the PC view's Plans tab (first `.venv/bin/python tools/checkPlan.py <file>` on the PC if
   you like). It takes effect today, or tomorrow if you've logged today.
3. **Today:** the header (`Upper`, and under it `Monday · 0 of 5 this week`) and the progress card (`0 of 10
   done`). Tick an exercise with the big circle and tap it again to take it back. **Sets** with another weight.
   In ⋯: Skip, How to (or tap the name), Set the weight. Finish (`Workout finished · … kg`). The steps card. On the
   first sessions your plan's 1 kg weights show as `? kg`: the tick opens Sets, where the weight typed in set 1
   counts for the sets below (the target starts from there), or use Set the weight before you start, which also
   fills the exercise's other days still at `? kg`. A 5- or 6-set exercise logged with uneven reps (your ab
   machine) wraps under its name, and the tick stays at the right edge.
4. **The gym's dead zone:** airplane mode → log a few → `N waiting` at the top → airplane mode off → it disappears
   within about a minute, and the PC view shows the entries a minute later.
5. **Progress:** each exercise with `now …` and its PR. Open one: the chart, the three PR tiles, `NEXT TIME`
   with the pencil, the history.
6. **Week:** the tiles, the days (a filled circle with a tick: trained, a cross: missed, a dot: rest), ‹ ›, and
   a day tapped to enter its steps.
7. **Deload by hand:** ⋮ → Start a deload → Today's deload card, half the sets and 3 reps fewer → ⋮ → Stop the
   deload (unless you want one).
8. **Creatine reminder:** Android asks once whether the app may send notifications (allow it). The next morning at
   08:00, "Creatine · Time for your creatine". An alarm icon in the status bar is expected (alarm-clock mode, so
   it's on time). If it comes late: battery → **Unrestricted** (section 6).
9. **Restart the phone and the app:** still signed in, everything still there, and the reminders still set.
10. **"new" and Not today (0.3-alpha):** after you've topped an exercise's range, its next target is marked
    `new`. Tap the mark (or ⋯ → Not today) and the last weight at the top of the range shows, marked `not today`.
    Tap it again (or ⋯ → Take the step up) to go back.
11. **Charts (0.3-alpha):** pick an exercise at the top. The kg line and the reps bars fit the screen in light and
    dark mode, with the latest session written underneath. Tap the chart and another one is.
12. **Weight (0.3-alpha):** Friday preselected, ‹ › for another day, Save. The chart and `LAST 4` below.
13. **Banners (0.3-alpha):** on Friday "Weigh-in due" until you've weighed in, and at 07:00 the "Weigh-in · Time to
    weigh in" notification. On Monday "Last week's summary is ready", which opens last week on Week and is gone.
14. **The automatic backup (0.3-alpha):** after the update, Google asks once about Drive (allow it). Then
    ⋮ → Problems shows `Last backup: … (phone) · today`, and Google Drive has the folder **Gym Tracker backups**
    with a dated backup and `GymTracker-history.zip` in it.
15. **History (0.3-alpha):** ⋮ → History → Days: every day this month since your plan began, ‹ for earlier ones.
    Open one of the last 7 (a pencil), tick an exercise there, and Today stays as it was. An older day opens
    read-only. Delete this workout. Months: your month per exercise, and a tap shows its chart. All time: every exercise's
    chart with its PRs, and your weight's.
16. **The PC view (0.3-alpha):** the History tab (any day), the Backup tab: Export CSV downloads a zip. After
    step 1c, Back up now opens Google's page in a second window, and then says "Backed up to your Google
    Drive: …". If it doesn't, ⋮ → Problems → Copy, and paste it to me.
17. **The look (0.3-alpha):** black with charcoal cards in dark mode, the mirror (white, light grey) in light mode.
    Nothing cut off or overlapping on Today, Progress, an exercise's page, Charts, Week, Weight and History. The PC
    view has its tabs down the left and its screens in the middle. A grey box instead of a screen: ⋮ → Problems →
    Copy, and paste it to me.
18. **The rest timer (0.3-alpha):** tick an exercise: the timer at the bottom of Today counts down its rest. +30 s
    adds, × stops it. Tapping an exercise's rest time (the stopwatch) starts it between sets. Lock the phone
    during one: at 0 a "Rest over" notification pops up, on time (an alarm icon in the status bar meanwhile is
    expected). It can be muted on its own: Android settings → Apps → Gym Tracker → Notifications → Rest timer.

## 8. The joint release, in order, and its check on your phone (Talon 0.4-alpha, Ambrosia 0.1-alpha)
**Done on 2026-10-28, checked over USB:** 1 (`Talon 0.4-alpha · schema 3 · started in 0.5 s`, same data, signed
in), 4 (`Ambrosia 0.1-alpha · schema 3 · started in 0.4 s`, Talon's plan read), 7 with water only (1 waiting in
airplane mode, sent about 57 s after it went off, then set back to 0), 8 (`Last backup: 28 Oct 2026 (phone) ·
today`) and 10 up to the sign-in. Play Protect asked to scan each new APK once: Scan app, then Install. **3 passed
on 2026-11-28**, after a restart of Talon, and Ambrosia's first 30-day backup ran too. Left: 2 on a Friday with a
weigh-in, 5 (your scans), 6 (your targets file), 7's PC view half, 9 once a day has entries, 11 from 6 Dec.

**Before it (you):** sections 2b and 6b's first step, both done 2026-10-28. On release day: Talon on the phone has synced (nothing waiting), a fresh
backup exists (the PC view's Back up now, skipped on 2026-10-28 because of a bug, plan BK1.2), then cloud upgrade
003 (section 1d). Then I run
`python3 tools/buildRelease.py talon ambrosia --cloudReady` and you make the two GitHub releases (section 5).

**Then on the phone and the PC.** Anything that looks wrong: ⋮ → Problems → **Copy**, and paste it to me.
1. **The update:** Obtainium updates Gym Tracker to **Talon** over the old one: same data, signed in, the new red
   look. ⋮ → Problems: `Talon 0.4-alpha · schema 3 · started in … s`, under 5 s.
2. **The weigh-in time:** save today's weigh-in on the Weight tab: `weighed at 07:12` under the day, at your
   phone's clock, and the time under it in LAST 4. A past day's has none.
3. **Talon's backup** (at its next one, within 30 days): Google Drive's folder **Gym Tracker backups** is now
   **Talon backups**, with `Talon-history.zip` in it and the old dated backups still there until they rotate out.
4. **Ambrosia:** add its Obtainium entry (section 6b, step 2) and install it → Sign in with Google (the same account) → it downloads your
   data → Today. ⋮ → Problems: `Ambrosia 0.1-alpha · schema 3 · started in … s`, under 5 s.
5. **Scanning:** + on a meal → Scan: Android asks once for the camera. Scan about 10 of your usual groceries. A
   shop's own code goes straight to typing the label, a missing one too. Search a few generic foods. Note how many of
   your groceries Open Food Facts had (Phase 0's open item, `apps/diet/docs/phase0.md`).
6. **Targets:** import your targets file (from your Claude project, written with the new brief) on the PC view's
   Targets tab: it shows the targets for training and rest days, and the bulk check's first block.
7. **The dead zone:** airplane mode → log a food and water → `2 waiting` beside today's date → airplane mode off → gone
   within a minute, and the PC view shows them a minute later.
8. **Ambrosia's backup:** after the first sync Google asks once about Drive (allow it). ⋮ → Problems shows
   `Last backup: … (phone) · today`, and Google Drive has the folder **Ambrosia backups**.
9. **The look:** scroll Today and Week with the blurred see-through cards. If scrolling stutters, say so: the blur
   goes and the see-through stays (AM9.1).
10. **The site:** `https://fingaerwen.github.io/usefulTrash/` is the start page with both apps, and each opens its
    PC view (sign in again in each tab).
11. **The bulk check** (from Sunday 6 Dec, the first big-miss check): on a check Sunday with a suggestion, its card
    sits on Today with Apply and Not now. Apply right after a sync adds the change to both kinds of day, and Targets
    shows it with Undo.

## 9. Talon 0.6-alpha and Ambrosia 0.2-alpha with cloud upgrade 004, in order, and their check on your phone
**Done on 2026-11-29, at max effort:** the backup check (2: both apps backed up the day before), upgrade 004 (3:
`upgrade 004 done`) and the release run (4): both apps tagged at `aaa1c06`, and the site with both new PC views and
the privacy page's Health Connect section. 5, the GitHub releases, was held at your request until after your next
Ambrosia changes. Talon 0.6-alpha's went out on 2026-11-29 with Ambrosia 0.3-alpha's (section 10), and Ambrosia
0.2-alpha never got one. Until then the phone kept Talon 0.5-alpha and Ambrosia 0.1-alpha, which synced fine with the
new cloud (plan UP1.1). Check 1 (nothing waiting) before the phone updates. The next Ambrosia release needs a new version,
since `ambrosia-v0.2-alpha` is taken: it's 0.3-alpha, in section 10.

Your changes from 2026-11-28, released together (plan HC1.4):
- **Ambrosia 0.2-alpha** (`apps/diet/docs/plan.md` AM12): the day strip, opened entries, the protein shake, the water
  that adds itself, and the two fixes from section 8's check.
- **Talon 0.6-alpha** (plan RT1.2, HC1.1 to HC1.3): the rest timer on every day you flick to, and your steps and
  total calories read from Health Connect, where OHealth writes them. No active calories: OHealth doesn't write
  them there, so Talon doesn't ask for them (plan HC1.5).

Both are built, tested and committed, and a trial build of both passed every check (`--buildOnly`, nothing tagged
or published), on the PC's Python 3.15 with the APKs carrying their own 3.14 (plan V2b). A throwaway test app
checked Health Connect on your phone over USB on 2026-11-28 (plan HC1.4): its permission screen needed a fix for
Android 14 and newer, steps match OHealth to the step, the total includes resting calories, active calories never
come, and a day OHealth hadn't handed over yet came through once OHealth was opened.

**Release day, at max effort (your rule), in order (plan 14c):**
1. **Both apps have synced:** open Talon and Ambrosia on the phone, and neither shows `N waiting` beside the date.
2. **A fresh backup exists:** both apps backed up on 2026-11-28 (section 8, check 3), so a release within a few days
   of that is covered. Later than that, say so and we look first, since Back up now in the PC view has a bug
   (plan BK1.2).
3. **Cloud upgrade 004:** Supabase → SQL Editor → New query → paste the whole of
   `cloud/004_ambrosiaWorkoutsAndHealthConnect.sql` (on GitHub: "Copy raw file") → Run. The last line says
   `upgrade 004 done`. It adds two columns to the daily steps, which may be empty, and raises the schema number.
4. I run `python3 tools/buildRelease.py talon ambrosia --cloudReady` (section 5): the checks, both signed APKs, the
   tags `gym-v0.6-alpha` and `ambrosia-v0.2-alpha`, and the site with both new PC views and the privacy page's
   Health Connect section.
5. You create both releases on GitHub from the links it prints: `Talon 0.6-alpha` and `Ambrosia 0.2-alpha`, not
   pre-releases, each with the APK it names. Obtainium's filters pick each up as an update.

**Checked over USB on 2026-11-29, with section 10's check, since these releases reached the phone then:** Talon
says `Talon 0.6-alpha · schema 4`, synced and nothing waiting with the cloud at 005, 5's day strip is there, 6
(an entry opens with Save and Delete) and 9 (the water field opens in its own row above the keyboard) passed.
Left, skipped for now: 2 (Health Connect's Allow is yours to tap), 3, 4, 5's day ahead, 7 (your powder's
values) and 8.

**Then on the phone** (anything that looks wrong: ⋮ → Problems → **Copy**, and paste it to me):
1. **The updates:** ⋮ → Problems says `Talon 0.6-alpha · schema 4` and `Ambrosia 0.2-alpha · schema 4`, with the
   same data and still signed in.
2. **Health Connect:** on Talon's Today, the steps card has **Read from Health Connect**. Tap it, turn on
   **Allow all** and tap **Allow**. The card then says `STEPS SO FAR` with `Total … kcal`, its steps matching
   OHealth (open OHealth first so it has handed over today's numbers). The ✎ is gone on those days.
3. **A late sync:** open OHealth, wait a little, then come back to Talon (at least a minute after the last time): a
   day OHealth updated shows the new numbers. Week has **Steps and calories** under the calendar.
4. **The rest timer on another day:** flick to another day in Talon's strip, tick a set: the rest timer runs at the
   bottom, and the alert goes off at zero.
5. **Ambrosia's day strip:** `Mon … Sun` under Today's header. Tap a day ahead and flick sideways, add something
   there, and check it isn't on today. A day ahead has no water buttons.
6. **Opening an entry:** tap something you logged: it opens with what it adds, the amount, the meal, Save and Delete.
7. **The shake:** + on a meal → **Protein shake** → ✎ on **Your powder, one shake** → your powder's real values →
   Save the powder. Add a shake with this flavour's protein. Today's water goes up by 600 ml, and deleting the shake
   takes it off again.
8. **Talon's water in Ambrosia:** finish a workout in Talon (or wait for midnight). Once both apps have synced,
   Ambrosia's water that day shows `1,300 ml from your Talon workout`.
9. **The water editor:** scroll down to the water card and tap ✎: the field opens in the card's own row, above
   the keyboard, and it sets only what you added.

## 10. Ambrosia 0.3-alpha with cloud upgrade 005, in order, and its check on your phone
**Released on 2026-11-29, at max effort:** upgrade 005 is in the cloud, the GitHub releases Ambrosia 0.3-alpha
and Talon 0.6-alpha are out for Obtainium, and the site has Ambrosia 0.3's PC view, the privacy page with S-kaupat
and the about page's food credits. You made the GitHub releases before the release run (4), with the APKs from the
trial build, which are the same commit and passed the same checks. So the tag `ambrosia-v0.3-alpha` came from
GitHub, and the script, which stops when a version's tag exists, wasn't run again: the site went out through its
publishing step alone. Both APKs on GitHub match the checked builds byte for byte. The phone check below is next.

Your shops sprint (`apps/diet/docs/plan.md` AM13, section 4l):
- **Your shops:** the phone's packaged-food search in Finnish and English, products sold in Finland first, with
  Pirkka, K-Menu, Rainbow, Kotimaista and X-tra on top (AM13.1).
- **Weighed packs** (meat, chicken, fish with the weight in the barcode) looked up in Open Food Facts on the phone
  (AM13.2).
- **S-kaupat** asked on the phone for a scanned barcode Open Food Facts doesn't have, or has with values missing
  (AM13.5).
- **Fineli's foods** in place of USDA's, searched in English and Finnish. Foods you saved from USDA stay (AM13.3,
  AM13.6).

Tested on the PC: 985 tests, cloud upgrade 005 in a local copy of the cloud, and the changed screens drawn in a
browser. 005 has to go in before the release: Ambrosia 0.3 is built for schema 5, and S-kaupat's and Fineli's foods
need it. Talon 0.6-alpha's GitHub release, held since section 9, can go out the same day with the APK it already has.

**Release day, at max effort (your rule), in order (plan 14c):**
1. **Both apps have synced:** open Talon and Ambrosia on the phone, and neither shows `N waiting` beside the date.
2. **A fresh backup exists:** both apps backed up on 2026-11-28, so a release within a few days of that is covered.
   Later than that, say so and we look first, since Back up now in the PC view has a bug (plan BK1.2).
3. **Cloud upgrade 005:** Supabase → SQL Editor → New query → paste the whole of
   `cloud/005_fineliAndSKaupatFoods.sql` (on GitHub: "Copy raw file") → Run. The last line says `upgrade 005 done`.
   It lets your foods come from Fineli and S-kaupat, adds an empty column for Fineli's number and raises the schema
   number. It changes no food you have.
4. I run `python3 tools/buildRelease.py ambrosia --cloudReady` (section 5): the checks, the signed APK, the tag
   `ambrosia-v0.3-alpha`, and the site with Ambrosia's new PC view, the privacy page saying the phone asks S-kaupat
   and the about page's food data credits. Talon's PC view stays as it is.
5. You create the release on GitHub from the link it prints: `Ambrosia 0.3-alpha`, not a pre-release, with
   `Ambrosia-0.3-alpha.apk`. If you want Talon 0.6 out too: `Talon 0.6-alpha` from the tag `gym-v0.6-alpha`, with
   `apps/gym/build/release/Talon-0.6-alpha.apk` (its checks are section 9's). Obtainium picks each up as an update.

**Checked over USB on 2026-11-29:** 1 (`Ambrosia 0.3-alpha · schema 5 · started in 0.5 s`, synced, signed in,
same data), 2 (`rahka`: Fineli's `Quark, <0.5% fat` first with its Finnish name, packaged results Finnish with
Rainbow on top), 3's phone half (`Chicken breast strips without skin` first, 100 g added to Snacks and sent, so
the cloud takes Fineli's foods) and 6 (`Egg, whole, cooked, omelet` from USDA opens from Recent with its values)
passed. Left, skipped for now: 3's PC half, 4 and 5 (your scans) and 7. The test chicken strips are still in
Snacks on 29 Nov. Delete them if you didn't eat them. Seen: 5 of 9 packaged `rahka` results have values
missing, and S-kaupat only fills in scans. Asking S-kaupat for a tapped search result too was offered, not
decided.

**Then on the phone** (anything that looks wrong: ⋮ → Problems → **Copy**, and paste it to me):
1. **The update:** ⋮ → Problems says `Ambrosia 0.3-alpha · schema 5`, with the same data and still signed in.
2. **Finnish search:** + on a meal → Search → `rahka`. Generic (Fineli, offline) starts with `Quark, <0.5% fat`
   with its Finnish name `Rahka, maitorahka, …` beside the values. Packaged (Open Food Facts) has products sold in
   Finland first, your shops' own brands on top.
3. **Fineli in English:** search `chicken breast` and add `Chicken breast strips without skin`. After a sync it's in
   the PC view's Today too.
4. **A weighed pack:** scan meat or chicken with its weight in the barcode (Pouttu, Atria, Kotimaista). If Open Food
   Facts has any pack of it, How much opens with **Whole pack** and your pack's weight. If not, you type it from the
   label once, as before.
5. **S-kaupat:** scan something Open Food Facts lacks values for, like Kotimaista kaurahiutale 1 kg or Ingman Pehmeä
   Mieto maitorahka 500 g. It goes straight to How much with all four values, and the add screen's last line credits
   S-kaupat. If it opens the label screen instead, look in ⋮ → Problems.
6. **Your foods from before:** something you logged from USDA is still in Recent and logs again.
7. **The PC view:** its search finds Fineli's foods too (no packaged foods there, as before), and its credit line
   names Fineli.

## 11. Ambrosia 0.4-alpha and Talon 0.7-alpha, in order, and their check on your phone
**Released on 2026-12-02, at max effort:** you confirmed both apps had synced and both backups were fresh, upgrade
006 said `upgrade 006 done` and its `mealFinishes` table answers from here, and drinks count from 3 Dec (AM17.4). The
release script then did the rest by itself for the first time (RL6.1): both apps tagged at `b569742`, the site with
both new PC views (gh-pages `14802d7`, the one before is `703ba33`) and the GitHub releases Talon 0.7-alpha and
Ambrosia 0.4-alpha, whose APKs GitHub lists with the same checksums as the builds checked here. The phone check
below is still to do.
Your sprint from 2026-11-30 (`apps/diet/docs/plan.md` AM14, section 4m):
- **Protein per meal:** each meal card says its protein next to its kcal (AM14.1).
- **Copy a meal:** + on a meal → **Copy a meal** lists the last 14 days' meals, a tap logs the same foods and
  amounts into the meal you came from (AM14.2).
- **The evening reminder:** at 20:00 a notification says what's left of the day's kcal and protein, and it moves
  as you log (AM14.3). Android asks Ambrosia once whether it may notify.
- **Cut mode:** the weekly check runs on a cut too, with its big miss mirrored, once your Claude project writes a
  cut's file from the new brief (AM14.4, built at max effort). The Targets tab shows the check's aim, like
  `Aim 0.15 to 0.35 kg a week` for your bulk.
- **Workout before breakfast:** a Workout meal above Breakfast, for what you have around a workout, left out on
  rest days (AM15.1, AM15.2). A shake under Workout counts its food and adds no water, since finishing the workout
  already adds 1.3 L (AM15.3).
- **Finish meal and the cooking reminder:** Finish meal under today's meals with food stamps the time, with Undo.
  The top of Today says the next meal, the newest finish plus Between meals from your targets file, and the phone
  sends **Start cooking** an hour before it, none from 22:00 to 07:00 (AM16, built at max effort). It needs a targets
  file with Between meals (`mealGapMin`), which your Claude project writes from the brief of 30 Nov.
- **Millilitres and Drinks:** How much has Millilitres next to Grams on every food per 100 g, with 100, 250, 330 and
  500 ml to tap. A Drink, an entry in ml with almost no protein or fat like a soda or an energy drink, adds its ml to
  the day's water from 3 Dec on, the day after the release, except under Workout (AM17). Milk doesn't.

Talon 0.7-alpha comes out with it (your pick on release day, 2 Dec):
- **The how-to on a screen of its own:** tapping an exercise's name opens its how-to over the screen you're on, with
  the same background and X on the top left, and X puts you back where you were (SC7.2).
- **The rest alert says the next set's reps:** `Time for your next set: 8 reps.`, with `, drop 15` on a drop set
  (RT1.3).
- **The workout shake reminder:** at 04:30 on each day your plan has a session, Monday to Saturday with your plan
  (NT1.4). The 08:00 creatine reminder stays as it is.

Workout needs cloud upgrade 006, since the cloud only takes the four meals it knows, and 006 also adds the table for
finish times. Talon 0.6 and Ambrosia 0.3 keep syncing after it, since they don't know that table and leave it alone. Ambrosia 0.3 doesn't know the Workout meal though, so update the
phone before logging anything under Workout in the PC view. Ambrosia's versionCode is 400 from this release on (V3b
in `docs/plan.md`), which Android takes as an update over 0.3-alpha's 3. Talon's is 700, over 0.6-alpha's 6.

**Release day, at max effort (your rule), in order (plan 14c):**
1. **Both apps have synced:** open Talon and Ambrosia on the phone, and neither shows `N waiting` beside the date.
2. **A fresh backup exists:** both apps back up every 30 days, so look at the newest dates in the Drive folders
   first. Older than a few days, say so and we look first, since Back up now in the PC view has a bug (plan BK1.2).
3. **Cloud upgrade 006:** Supabase → SQL Editor → New query → paste the whole of
   `cloud/006_ambrosiaWorkoutMeal.sql` (on GitHub: "Copy raw file") → Run. The last line says `upgrade 006 done`.
   It lets a food entry's meal be workout, adds the table for finish times and raises the schema number. It changes
   no entry you have.
4. **The drinks' first day:** I write 3 Dec 2026, the day after the release as you asked, into `drinkWaterFrom` in
   `apps/diet/src/ambrosia/rules/today.py`, run the tests, and commit and push it (AM17.3, AM17.4). Drinks logged on
   release day add no water.
5. I run `python3 tools/buildRelease.py talon ambrosia --cloudReady` (section 5): the checks, both signed APKs, the
   tags `gym-v0.7-alpha` and `ambrosia-v0.4-alpha`, the site with both new PC views and the GitHub releases
   `Talon 0.7-alpha` and `Ambrosia 0.4-alpha` with their APKs (RL6.1). Obtainium picks both up as updates.
6. Only if the script says a release is yours (`gh` signed out or its token ran out, section 5b): create it from
   the link it prints, titled `Talon 0.7-alpha` or `Ambrosia 0.4-alpha`, not a pre-release, with the APK it names.

**Then on the phone** (anything that looks wrong: ⋮ → Problems → **Copy**, and paste it to me):
1. **The update:** ⋮ → Problems says `Ambrosia 0.4-alpha · schema 6`, with the same data and still signed in.
2. **Notifications:** at the first start Android asks whether Ambrosia may send notifications. Allow it.
3. **Protein per meal:** a meal with food says `… kcal · … g protein` beside its name.
4. **Copy a meal:** + on Lunch → **Copy a meal**. Yesterday's meals are there, each with its foods. Tap one and
   its foods show up in today's Lunch with the same amounts. Delete them again if you didn't eat them.
5. **The reminder:** with food left before 20:00, a notification **Food left today** arrives at 20:00 with the
   kcal and protein still left. Log something before then and the number in it follows. Android's settings for
   Ambrosia list its own channel, **Food left today**, which mutes it alone.
6. **The PC view:** Copy a meal is there too, and the meal cards show their protein.
7. **Your bulk check as before:** the Targets tab still says **Bulk check** with `Aim 0.15 to 0.35 kg a week`, the
   same first block and the same outcome as before the update. (A cut has nothing to check until its file comes.)
8. **The brief:** give your Claude project the new `apps/diet/plans/targetsFormat.md` before it writes a cut's
   file. Bulk files don't change.
9. **Workout:** a training day's Today has a **Workout** card above Breakfast. Its + says **Add to Workout**, and
   a shake or food added there shows in it and counts in the day. After a sync it's in the PC view's Workout too.
   Sunday has no Workout card.
10. **A shake under Workout:** the shake screen says no water while Workout is picked, and after adding it the
   water card's total stays the same.
11. **Between meals:** import a targets file with `mealGapMin` from your Claude project (Targets says
   `Between meals 3 h` for 180). An older file just leaves the next meal and the reminder out.
12. **Finish meal:** a meal with food has **Finish meal** under it, an empty one doesn't. Tap it: the meal says
   `Finished 12:10` with **Undo**, and the top of Today says `Next meal 15:10, cooking reminder 14:10`. Undo brings
   Finish meal back and the next meal counts from the finish before it.
13. **The cooking reminder:** an hour before the next meal, **Start cooking** arrives saying when the next meal is.
   Android's settings for Ambrosia list its own channel, **Time to cook**. Finishing another meal before then moves
   it. A meal finished after 20:00 with 3 h between meals gets none, and Today says `no cooking reminder at night`.
14. **The PC view:** a meal finished on the phone shows its time there after a sync, and Finish meal works there
   too. One finished on the PC moves the phone's reminder the next time Ambrosia opens on the phone.
15. **Yesterday:** the day strip's earlier days show their finish times without Undo.
16. **Millilitres:** search a drink from Fineli, like `cola`. How much shows **Grams** and **Millilitres**, and
   Millilitres offers 100, 250, 330 and 500 ml. Add 330 ml: the entry says `330 ml`.
17. **Drinks (from 3 Dec on):** after step 16 the water card says `330 ml from drinks` and its total went up by
   330 ml. Scan a soda or an energy drink and it adds its ml too, however you give the amount. Milk in ml adds none,
   and nor does a drink under Workout. Days up to release day keep their water, so a drink logged on 2 Dec adds
   none.

**Then Talon on the phone:**
1. **The update:** ⋮ → Problems says `Talon 0.7-alpha · schema 6`, with the same data and still signed in. Opening it
   once also hands the phone the days for the shake reminder.
2. **The how-to:** tap an exercise's name on Today. Its how-to opens over Today with the same background and X on
   the top left, and a long one scrolls. X brings Today back as it was, a running rest timer still running.
3. **The rest alert:** tick a set and let the rest run out with the phone locked. The notification says
   `Time for your next set: 8 reps.` with the next set's reps.
4. **The workout shake reminder:** at 04:30 on Thursday 3 Dec, **Workout shake** arrives saying
   `Workout shake: 45 g protein, 40 g malto, 1 tbsp creatine, 1 caffeine tablet, 600 ml water.` Android's settings
   for Talon list its own channel, **Workout shake**. Sunday gets none, and the creatine reminder still comes at
   08:00.
5. **The PC view:** the how-to opens over the screen there too.


## 12. The iPhone check (on GitHub, added 2026-12-06)
Every push to `main` that changes the apps, the shared code or the extensions starts **iphone** on the repo's
Actions page (plan 3d, IP3.1), and Run workflow there starts it by hand. It runs the tests on Linux, then builds Talon
and Ambrosia for the iPhone and the simulator on GitHub's Mac, packs each as the `.ipa` SideStore installs, runs the
package guard and the leak scan, and starts each app in Apple's iPhone simulator. Nothing is published and nothing
secret is used. It takes about 25 minutes. On a fork, Run workflow publishes instead (IP3.5), which never happens on
this repo, and the fork's steps are in its own guide.

1. **Green on both apps** means every Swift half compiled and both apps packed and started. A failed run sends GitHub's usual
   email, and the failing step's log says why.
2. **The screenshots:** the run's page → Artifacts → `iphoneCheck-gym` and `iphoneCheck-diet`, each with the app 5,
   15, 30 and 60 seconds after it started, its own log (what ⋮ → Problems shows) and the iPhone's log of it. They're
   kept for 14 days, and Claude Code fetches them with `gh` and the token from 5b as it is. The apps start signed out
   on their sign-in screen, with stand-in cloud settings whose address never exists (IP3.4), so a run can't reach
   your cloud. The first seconds show Flet's own white start screen, as on Android.
3. **What SideStore reads:** the "Pack it as an .ipa" step's log shows each app as a fork's source would list it,
   with stand-in addresses: the bundle ID, the version and build number, the size and the permission texts.

## 13. Talon 0.8-alpha and Ambrosia 0.5-alpha, in order, and their check on your phone
**Released on 2026-12-07, at max effort.** No cloud upgrade, both apps stay at schema 6, so nothing to paste in
Supabase and no need to sync or back up first (plan 14c). The trial build stopped once, on idna 3.21 in the APK,
which was looked at and listed (SR1.8). The release script then did the rest: both apps tagged at `9507cc4`, the
site with both new PC views (gh-pages `7b58042`, the one before is `14802d7`) and the GitHub releases Talon
0.8-alpha and Ambrosia 0.5-alpha, whose APKs GitHub lists with the same checksums as the builds checked here. The
live site serves exactly the built PC views, and both start there. The phone check below is still to do. Your pick
on the day: a full step for both, since every screen looks different and the settings files change where both apps
get their reminders and water. Talon's versionCode is 800 and Ambrosia's 500, above 0.7-alpha's 700 and 0.4-alpha's
400. What's new in both (`docs/plan.md` IP2.6, LK1.8, LK1.9, SE1):
- **Every edge:** the backdrop reaches every edge of the screen, up under the status bar and down to the bottom
  edge, and the tab bar goes down to the bottom edge too. The content stays where it was, apart from Ambrosia's
  screens, which start a bit higher now that the room at the top for the katana is gone.
- **Solid cards:** cards, lists and bars are solid, so nothing shows through them.
- **The halo:** a screen's title, the line under it and the start screens' few words get a soft black halo.
- **The start screens:** starting, signing in and the first download have the name and the rest at the bottom of the
  screen, without the round sign. The PC view's side rail keeps it.
- **The settings files:** Talon's reminders and Ambrosia's water and reminders come from a settings file in each app,
  with the same values as before. The iPhone halves are in the code too, and Android never uses them.

**Release day, in order:**
1. I raise both versions, run the tests and push, then make a trial build with `--buildOnly` and open both built
   PC views in a browser before anything is published.
2. I run `python3 tools/buildRelease.py talon ambrosia --cloudReady` (section 5): the checks, both signed APKs, the
   tags `gym-v0.8-alpha` and `ambrosia-v0.5-alpha`, the site with both new PC views and the GitHub releases
   `Talon 0.8-alpha` and `Ambrosia 0.5-alpha` with their APKs (RL6.1). Obtainium picks both up as updates.
3. Only if the script says a release is yours (`gh` signed out or its token ran out, section 5b): create it from
   the link it prints, titled `Talon 0.8-alpha` or `Ambrosia 0.5-alpha`, not a pre-release, with the APK it names.

**Then on the phone** (anything that looks wrong: ⋮ → Problems → **Copy**, and paste it to me):
1. **The updates:** Obtainium offers both. Talon's ⋮ → Problems says `Talon 0.8-alpha · schema 6` and Ambrosia's
   `Ambrosia 0.5-alpha · schema 6`, each with the same data and still signed in.
2. **Every edge:** in both apps the backdrop goes up under the status bar and down to the bottom edge, with no plain
   black strip on any side. The tab bar reaches the bottom edge, and nothing of yours sits under the status bar or
   the phone's own buttons or gesture bar.
3. **Where things are:** Talon's screens start where they did and Ambrosia's a bit higher. Every screen scrolls as
   before and its last card clears the tab bar. The rest timer still sits above the tab bar.
4. **Solid cards and the halo:** cards, lists and bars are solid, and each screen's title and the line under it read
   clearly.
5. **Talon's reminders as before:** creatine at 08:00, the workout shake at 04:30 on your plan's days and the
   weigh-in on Friday at 07:00, each with the same words.
6. **Ambrosia's water and reminders as before:** a shake outside Workout adds 600 ml and a finished Talon workout
   1.3 L. The evening reminder comes at 20:00 and the cooking reminder an hour before the next meal, none from
   22:00 to 07:00.
7. **The PC views:** both have the new look too, with the backdrop to every edge of the window.
8. **Section 11:** if its check isn't done yet, it still holds on these versions, nothing in it changed.
