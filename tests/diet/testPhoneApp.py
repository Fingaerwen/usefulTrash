"""Ambrosia's phone app on the cloud stand-in (plan 3b phone mode, 14b, apps/diet/docs/plan.md 4e, 4g): signing in, the
first download with Talon's rows, food synced to the cloud and Talon's tables never sent, no internet, a cloud still
waiting for upgrade 003, signing out, the bulk check's Apply waiting for a sync and Not now kept on the phone, and the
Problems page."""

import asyncio
import dataclasses
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import pytest
from ambrosiaStandIn import FakeOpenFoodFacts, FakeSKaupat, PhoneServices, bulkInCloud, inCloud
from cloudStandIn import CloudStandIn
from driveStandIn import DriveStandIn
from screenTestKit import draw, find, press, useLoop, visibleTexts
from usefulTestKit import FakeClock, userA

from ambrosia.model import appVersion
from ambrosia.phoneApp import PhoneApp
from ambrosia.rules.foods import Food, Values
from ambrosia.screens.root import AmbrosiaApp
from ambrosia.settings import loadSettings
from ambrosia.sources.openFoodFacts import OpenFoodFacts
from ambrosia.sources.sKaupat import SKaupat
from ambrosia.tables import appSchema
from usefulShared.backup.backupFile import readBackupZip
from usefulShared.backup.driveApi import DriveApi
from usefulShared.platform.appLog import AppLog

repoRoot = Path(__file__).resolve().parents[2]
config = {"supabaseUrl": "https://example.supabase.co", "supabasePublishableKey": "testPublishableKey",
          "googleWebClientId": "testClientId"}
sixthDec = dt.date(2026, 12, 6)  # a Sunday: the first big-miss check (4g)
targetsFile = json.loads((repoRoot / "apps/diet/plans/exampleTargets.json").read_text())
oats = Food("", "usda", "Oats, whole grain, rolled", Values(379, 13.2, 6.5, 67.7), usdaId=173904)


class Phone:
    """One phone with Ambrosia: its folder, its saved sign-in and its event loop, so it can be "restarted"."""

    def __init__(self, folder: Path, cloud: CloudStandIn, clock: FakeClock):
        self.folder, self.cloud, self.clock = folder, cloud, clock
        self.services = PhoneServices(userA)
        self.drive = DriveStandIn()
        self.loop = asyncio.new_event_loop()
        useLoop(self.loop)
        self.settings = None  # None: the repo's settings.json (SE1)
        self.app = self.restart()

    def restart(self) -> PhoneApp:
        net = FakeOpenFoodFacts()
        self.app = PhoneApp(config, str(self.folder), self.services, AppLog(str(self.folder), self.clock), self.clock,
                            lambda: self.clock().date(), cloud=self.cloud, drive=DriveApi(self.drive),
                            foodSource=OpenFoodFacts("0.1-alpha", net, clock=lambda: 1e12),
                            shopSource=SKaupat("0.1-alpha", FakeSKaupat()), zone=dt.UTC, settings=self.settings)
        self.run(self.app.start())
        return self.app

    def run(self, coroutine):
        return self.loop.run_until_complete(coroutine)

    def texts(self) -> list[str]:
        return visibleTexts(draw(AmbrosiaApp, self.app, self.app.model))

    def close(self) -> None:
        if self.app.syncLoop is not None:
            self.app.syncLoop.stop()
        if self.app.store is not None:
            self.app.store.close()
        pending = asyncio.all_tasks(self.loop)  # work beside the app, like the evening reminder's (AM14.3)
        for task in pending:
            task.cancel()
        if pending:
            self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        self.loop.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(dt.datetime(2026, 12, 6, 11, 0, tzinfo=dt.UTC))


@pytest.fixture
def cloud(clock) -> CloudStandIn:
    """The cloud, with yesterday's backup in it, so no backup is due in the tests that aren't about backups."""
    standIn = CloudStandIn(clock)
    standIn.signUpsAllowedFor = {userA}
    inCloud(standIn, "dietBackups", madeAt=clock() - dt.timedelta(days=1))
    return standIn


def noBackupYet(cloud: CloudStandIn) -> None:
    cloud.rows["dietBackups"].clear()


@pytest.fixture
def phone(tmp_path, cloud, clock):
    device = Phone(tmp_path, cloud, clock)
    yield device
    device.close()


def bulk(cloud: CloudStandIn, **options) -> None:
    bulkInCloud(cloud, targetsFile, **options)


def signedIn(phone: Phone) -> Phone:
    """Signs in through the screen. Background sync is then stopped, so tests decide when rounds run."""
    press(find(draw(AmbrosiaApp, phone.app, phone.app.model), "Sign in with Google", "Button"))
    assert phone.app.model.screen == "main", phone.app.model.notice
    phone.app.syncLoop.stop()
    return phone


# --- Starting and signing in --------------------------------------------------------------------

def testFirstStartAsksToSignIn(phone):
    assert phone.app.model.screen == "signIn"
    assert "Ambrosia" in phone.texts()
    assert find(draw(AmbrosiaApp, phone.app, phone.app.model), "Sign in with Google", "Button")


def testSignInDownloadsYourRowsAndTalonsThenShowsToday(phone, cloud):
    """The first download fetches Ambrosia's tables and the three of Talon's it reads (4e): today is a training day
    by Talon's plan."""
    plan = json.loads((repoRoot / "plans/examplePlan.json").read_text())
    inCloud(cloud, "plans", planJson=plan, effectiveDate=dt.date(2026, 10, 12))
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    assert app.store.meta("firstDownloadDone") is not None
    assert len(app.store.rows("bodyWeight")) == 6 and len(app.store.rows("plans")) == 1
    assert app.model.targets.name == "Bulk from 26 Oct"
    assert "Today" in phone.texts()


def testARestartKeepsYouSignedIn(phone, cloud):
    signedIn(phone)
    phone.app.syncLoop.stop()
    phone.app.store.close()
    app = phone.restart()
    assert app.model.screen == "main" and app.userId == userA
    app.syncLoop.stop()


def testACloudWithoutTheUpgradeItNeedsSaysSo(phone, cloud):
    """Until you paste the upgrade the app is built for (004 for Ambrosia 0.2, AM12.4), the first download stops
    and says what's missing (UP1.1)."""
    cloud.schemaVersion = appSchema - 1
    press(find(draw(AmbrosiaApp, phone.app, phone.app.model), "Sign in with Google", "Button"))
    assert phone.app.model.screen == "downloading"
    assert f"needs cloud upgrade {appSchema:03d}" in phone.app.model.notice


# --- Saving and syncing -------------------------------------------------------------------------

def testFoodGoesToTheCloudAndTalonsTablesNeverDo(phone, cloud):
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    phone.run(app.actions.logFood(app.localToday(), "breakfast", oats, "grams", 80))
    phone.run(app.addWater())
    assert app.model.waiting == 3  # the food, its log and the water
    outcome = phone.run(app.syncNow())
    assert (outcome.status, outcome.sent) == ("done", 3) and app.model.waiting == 0
    assert len(cloud.rows["foodLogs"]) == 1 and len(cloud.rows["foods"]) == 1 and len(cloud.rows["water"]) == 1
    sent = {call.split()[1] for call in cloud.calls if call.startswith("upsert")}
    assert sent == {"foods", "foodLogs", "water"}


def testWithoutInternetEverythingWaitsOnThePhone(phone, cloud):
    signedIn(phone)
    app = phone.app
    cloud.offline = True
    phone.run(app.actions.logFood(app.localToday(), "lunch", oats, "grams", 60))
    assert phone.run(app.syncNow()).status == "offline" and app.model.waiting == 2
    assert "Sunday 6 Dec · training day · 2 waiting" in phone.texts()  # changes not sent yet (SC1.1)
    cloud.offline = False
    assert phone.run(app.syncNow()).status == "done" and app.model.waiting == 0


def testSigningOutKeepsWhatsWaiting(phone, cloud):
    signedIn(phone)
    app = phone.app
    cloud.offline = True
    phone.run(app.addWater())
    phone.run(app.signOut())
    assert app.model.screen == "signIn" and "1 change(s) not sent yet" in app.model.notice
    assert app.store.waiting().count == 1


# --- The bulk check (4g) ------------------------------------------------------------------------

def testTheBigMissShowsOnTheCheckSunday(phone, cloud):
    bulk(cloud)
    signedIn(phone)
    view = phone.app.model.bulkCheck
    assert view.suggestion.reason == "bigMissLow" and view.suggestion.kcal == 250
    texts = phone.texts()
    assert "Bulk check: Add 250 kcal a day?" in texts
    assert "−0.20 kg against 4 weeks earlier: lower, a big miss." in texts
    assert "23 Nov - 6 Dec: 79.80 kg, 2 weigh-ins" in texts and "26 Oct - 8 Nov: 80.00 kg, 2 weigh-ins" in texts


def testApplyWaitsForTodaysSyncThenAddsTheChange(phone, cloud, clock):
    """A sync from yesterday isn't enough: a weigh-in logged late in Talon could be missing."""
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    app.store.setMeta("lastSyncAt", "2026-12-05T11:00:00.000000+00:00")
    app.refresh()
    assert not app.model.applyReady
    phone.run(app.applySuggestion())
    assert "waits until Ambrosia has synced today" in app.model.notice
    assert app.state.changes == []
    phone.run(app.syncNow())
    assert app.model.applyReady
    phone.run(app.applySuggestion())
    assert app.model.notice == "Added 250 kcal a day from today."
    [change] = app.state.changes
    assert (change.kcalChange, change.macroChangeG, change.fromDate, change.checkDate) == (250, 63, sixthDec, sixthDec)
    assert app.model.today.targets.kcal == 3450 and app.model.bulkCheck.suggestion is None
    assert phone.run(app.syncNow()).sent == 1
    [stored] = cloud.rows["targetChanges"].values()
    assert (stored["reason"], stored["blockAvgKg"], stored["comparedAvgKg"], stored["rateKgPerWeek"]) == (
        "bigMissLow", 79.8, 80.0, None)


def cutFile() -> dict:
    """The example file as a cut (AM14.4): losing 0.5 to 0.7 kg a week, bigLossKg 3.4."""
    cut = json.loads(json.dumps(targetsFile))
    del cut["bulkCheck"]["bigGainKg"]
    cut["bulkCheck"] |= {"rateKgPerWeek": {"min": -0.7, "max": -0.5}, "bigLossKg": 3.4}
    return cut


def testOnACutAGainIsABigMissAndApplyRemovesCalories(phone, cloud):
    """AM14.4: 85.2 kg in the block ending 6 Dec against 85.0 four weeks earlier is a gain, so 250 kcal come off,
    and the cloud takes the change as it takes a bulk's."""
    bulkInCloud(cloud, cutFile(), (85.0, 85.0, 85.0, 85.0, 85.2, 85.2))
    signedIn(phone)
    app = phone.app
    view = app.model.bulkCheck
    assert (view.suggestion.reason, view.suggestion.kcal) == ("bigMissHigh", -250)
    texts = phone.texts()
    assert "Cut check: Remove 250 kcal a day?" in texts
    assert "+0.20 kg against 4 weeks earlier: higher, on a cut a big miss." in texts
    phone.run(app.syncNow())
    phone.run(app.applySuggestion())
    assert app.model.notice == "Removed 250 kcal a day from today."
    assert app.model.today.targets.kcal == 2950 and app.model.today.targets.carbsG == 440 - 63
    assert phone.run(app.syncNow()).sent == 1
    [stored] = cloud.rows["targetChanges"].values()
    assert (stored["reason"], stored["kcalChange"], stored["macroChangeG"]) == ("bigMissHigh", -250, -63)


def testUndoTakesTheChangeBackAndTheSuggestionReturns(phone, cloud):
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    phone.run(app.syncNow())
    phone.run(app.applySuggestion())
    phone.run(app.undoChange(sixthDec))
    assert app.state.changes == [] and app.model.today.targets.kcal == 3200
    assert app.model.bulkCheck.suggestion is not None


def testNotNowStaysOnThisPhone(phone, cloud):
    bulk(cloud)
    signedIn(phone)
    phone.app.dismissSuggestion()
    assert phone.app.model.bulkCheck.suggestion is None
    assert "Bulk check: Add 250 kcal a day?" not in phone.texts()
    phone.app.store.close()
    app = phone.restart()
    app.syncLoop.stop()
    assert app.model.bulkCheck.suggestion is None and app.model.bulkCheck.check.chosen.kcal == 250


# --- The automatic backup (AM5.6) ---------------------------------------------------------------

def testTheFirstSyncOfAStartBacksUpToAmbrosiasOwnFolder(phone, cloud):
    """Every 30 days: Ambrosia's seven tables to its own Drive folder, beside its history file with food.csv and
    days.csv, recorded in dietBackups. Talon's backups table stays Talon's."""
    noBackupYet(cloud)
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    phone.run(app.actions.logFood(app.localToday(), "breakfast", oats, "grams", 80))
    phone.run(app.syncNow())
    phone.run(app.backupTask)
    assert phone.drive.folders() == ["Ambrosia backups"]
    [backup] = phone.drive.zips("Ambrosia-backup-")
    manifest, tables = readBackupZip(backup["content"])
    assert manifest["appName"] == "Ambrosia" and manifest["schemaVersion"] == appSchema and manifest["madeBy"] == "phone"
    assert set(tables) == {"foods", "foodLogs", "mealFinishes", "water", "dietTargets", "targetChanges",
                           "dietBackups"}
    assert len(tables["foodLogs"]) == 1 and len(tables["dietTargets"]) == 1
    [history] = phone.drive.history("Ambrosia-history.zip")
    import io
    import zipfile
    with zipfile.ZipFile(io.BytesIO(history["content"])) as archive:
        assert "Oats, whole grain, rolled" in archive.read("food.csv").decode()
        assert archive.read("days.csv").decode().splitlines()[1].startswith("2026-12-06,training,303,")
    [row] = app.store.rows("dietBackups")
    assert row["fileName"] == backup["name"] and row["madeBy"] == "phone"
    assert app.store.rows("dietBackups") and "backups" not in app.store.tables
    phone.run(app.syncNow())
    assert len(cloud.rows["dietBackups"]) == 1 and "backups" not in cloud.rows


def testABackupWithin30DaysIsntRepeated(phone, cloud):
    noBackupYet(cloud)
    signedIn(phone)
    phone.run(phone.app.syncNow())
    phone.run(phone.app.backupTask)
    phone.app.syncLoop.stop()
    phone.app.store.close()
    app = phone.restart()
    app.syncLoop.stop()
    phone.run(app.syncNow())
    phone.run(app.backupTask)
    assert len(phone.drive.zips("Ambrosia-backup-")) == 1


# --- Problems (12d) -----------------------------------------------------------------------------

def testProblemsSaysTheVersionSchemaAndSync(phone, cloud):
    signedIn(phone)
    phone.run(phone.app.syncNow())
    phone.app.openProblems()
    lines = phone.app.model.problems
    assert lines[0].startswith(f"Ambrosia {appVersion} · schema {appSchema}")
    assert lines[1].startswith("Sync: up to date") and "Last backup: 5 Dec 2026 (phone) · 1 day ago" in lines
    phone.run(phone.app.copyProblems())
    assert phone.services.clipboard.text.startswith(f"Ambrosia {appVersion}")
    phone.app.closeProblems()
    assert phone.app.model.screen == "main"


def testThePhonesCodeNeedsNothingFromTalon():
    """The APK holds Ambrosia's own folder and the shared package only: nothing may import the gym app's code."""
    result = subprocess.run([sys.executable, "-c", "import ambrosia.phoneApp, ambrosia.screens.root; print('ok')"],
                            capture_output=True, text=True, timeout=60,
                            env={"PYTHONPATH": f"{repoRoot / 'apps/diet/src'}:{repoRoot / 'shared/src'}"})
    assert result.stdout.strip() == "ok", result.stderr[-2000:]


# --- Talon's workouts and the water they add (AM12.4) -----------------------------------------------

def testTalonsWorkoutsComeDownAndAddTheirWaterButNeverGoUp(phone, cloud):
    from ambrosiaStandIn import workoutInCloud
    workoutInCloud(cloud, sixthDec)
    signedIn(phone)
    app = phone.app
    assert app.model.today.waterMl == 1300 and "1,300 ml from your Talon workout" in phone.texts()
    phone.run(app.addWater())
    phone.run(app.syncNow())
    sent = {call.split()[1] for call in cloud.calls if call.startswith("upsert")}
    assert sent == {"water"} and cloud.rows["water"] and list(cloud.rows["water"].values())[0]["ml"] == 250


def testAPhoneOnAmbrosia01GetsTalonsWorkoutsAfterTheUpdate(phone, cloud, tmp_path):
    """Step 4 adds the copy of Talon's workouts to a phone database from 0.1 (schema 3), keeping what's there, and
    the next sync brings every workout, since that table has never been fetched. Steps 5 and 6 run after it."""
    import sqlite3

    from ambrosiaStandIn import workoutInCloud

    from ambrosia.phoneApp import databaseName
    from ambrosia.phoneSteps import phoneSteps
    from usefulShared.store.phoneStore import runPhoneSteps

    signedIn(phone)
    phone.run(phone.app.addWater())
    phone.run(phone.app.syncNow())
    phone.close()
    path = str(tmp_path / databaseName)
    database = sqlite3.connect(path)
    database.execute('drop table "sessions"')  # as 0.1 left it: three steps, no copy of Talon's workouts
    database.execute("delete from \"syncState\" where \"tableName\" = 'sessions'")
    database.execute('alter table "foods" drop column "fineliId"')  # and no Fineli number (step 5)
    database.execute('drop table "mealFinishes"')  # and no finish times (step 6)
    database.execute("pragma user_version = 3")
    database.commit()
    database.close()
    workoutInCloud(cloud, sixthDec)
    phone.loop = asyncio.new_event_loop()
    useLoop(phone.loop)
    app = phone.restart()
    assert runPhoneSteps(path, phoneSteps) == 0  # steps 4 to 6 ran at the start
    app.syncLoop.stop()
    phone.run(app.syncNow())
    assert app.model.today.waterMl == 1550 and app.state.water[sixthDec] == 250


def testAPhoneOnAmbrosia02KeepsItsFoodsAndTakesFinelisNumber(phone, cloud, tmp_path):
    """Step 5 gives a phone database from 0.2 (schema 4) the Fineli number (AM13.3), keeping the foods it has, a
    USDA one included, and a Fineli food logged after it syncs with its number."""
    import sqlite3

    from ambrosia.phoneApp import databaseName
    from ambrosia.rules.foods import foodRowId

    signedIn(phone)
    app = phone.app
    phone.run(app.actions.logFood(sixthDec, "breakfast", oats, "grams", 80))  # a USDA food from before Fineli
    phone.run(app.syncNow())
    phone.close()
    path = str(tmp_path / databaseName)
    database = sqlite3.connect(path)
    database.execute('alter table "foods" drop column "fineliId"')  # as 0.2 left it
    database.execute('drop table "mealFinishes"')
    database.execute("pragma user_version = 4")
    database.commit()
    database.close()
    phone.loop = asyncio.new_event_loop()
    useLoop(phone.loop)
    app = phone.restart()
    app.syncLoop.stop()
    [kept] = [food for food in app.state.foods.values() if food.source == "usda"]
    assert (kept.name, kept.usdaId, kept.fineliId) == ("Oats, whole grain, rolled", 173904, None)
    egg = app.genericFoods.search("egg", 1)[0]
    phone.run(app.actions.logFood(sixthDec, "breakfast", egg, "grams", 120))
    phone.run(app.syncNow())
    row = cloud.rows["foods"][foodRowId(userA, fineliId=egg.fineliId)]
    assert (row["source"], row["fineliId"], row["name"]) == ("fineli", egg.fineliId, "Egg without shell")


def testAPhoneOnAmbrosia03GetsTheFinishTimesAfterTheUpdate(phone, cloud, tmp_path):
    """Step 6 gives a phone database from 0.3 (schema 5) the finish times' table (AM16), keeping what's there, and
    the next sync brings a meal finished in the PC view, since that table has never been fetched."""
    import sqlite3

    from ambrosia.phoneApp import databaseName

    signedIn(phone)
    app = phone.app
    phone.run(app.actions.logFood(sixthDec, "breakfast", oats, "grams", 80))
    phone.run(app.syncNow())
    phone.close()
    path = str(tmp_path / databaseName)
    database = sqlite3.connect(path)
    database.execute('drop table "mealFinishes"')  # as 0.3 left it
    database.execute("pragma user_version = 5")
    database.commit()
    database.close()
    finishedAt = dt.datetime(2026, 12, 6, 9, 40, tzinfo=dt.UTC)
    inCloud(cloud, "mealFinishes", date=sixthDec, meal="breakfast", finishedAt=finishedAt)
    phone.loop = asyncio.new_event_loop()
    useLoop(phone.loop)
    app = phone.restart()
    app.syncLoop.stop()
    assert len(app.state.logs) == 1  # the food from before the update is still there
    phone.run(app.syncNow())
    assert app.state.finishes == {(sixthDec, "breakfast"): finishedAt}


# --- The evening reminder (AM14.3) --------------------------------------------------------------

def settled(phone: Phone):
    """Lets the reminder's work beside the app finish, then what the phone's notifications were asked."""
    app = phone.app
    for name in ("remindersTask", "reminderTask", "cookTask"):
        task = getattr(app, name, None)
        if task is not None:
            phone.run(asyncio.wait([task]))
    for task in (app.reminderTask, app.cookTask):  # ones the permission's answer started
        if task is not None:
            phone.run(asyncio.wait([task]))
    return phone.services.notifier


def eightPm(date: dt.date) -> int:
    return round(dt.datetime.combine(date, dt.time(20), tzinfo=dt.UTC).timestamp() * 1000)


def testTheEveningReminderSaysWhatsLeftAndMovesWithWhatYouLog(phone, cloud, clock):
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    assert notifier.asked == 1
    assert notifier.left == [(eightPm(sixthDec), "Food left today", "3,200 kcal and 160 g protein left today")]
    phone.run(app.actions.logFood(sixthDec, "breakfast", oats, "grams", 80))  # 303 kcal, 10.6 g protein
    settled(phone)
    assert notifier.left[-1] == (eightPm(sixthDec), "Food left today", "2,897 kcal and 149 g protein left today")
    count = len(notifier.left)
    app.refresh()  # nothing it says changed, so it isn't set again
    settled(phone)
    assert len(notifier.left) == count
    clock.advance(hours=9, minutes=30)  # 20:30: tomorrow's, the whole target
    app.refresh()
    settled(phone)
    assert notifier.left[-1] == (eightPm(sixthDec + dt.timedelta(days=1)), "Food left today",
                                 "3,200 kcal and 160 g protein left today")


def testARefreshOffTheAppsLoopHandsTheReminderToIt(phone, cloud):
    """Flet runs onResume in a thread: the reminder is set on the app's loop all the same."""
    import threading

    bulk(cloud)
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    phone.run(app.actions.logFood(sixthDec, "lunch", oats, "grams", 100))
    settled(phone)
    app.state.load({**app.rowsByTable(), "foodLogs": []})  # as if the entry were gone, seen from the thread
    worker = threading.Thread(target=app.updateReminder)
    worker.start()
    worker.join()
    phone.run(asyncio.sleep(0))  # the loop takes it over
    settled(phone)
    assert notifier.left[-1][2] == "3,200 kcal and 160 g protein left today"


def testNoReminderWithoutPermissionAndNoneAfterSigningOut(phone, cloud):
    bulk(cloud)
    phone.services.notifier.allowed = False
    signedIn(phone)
    notifier = settled(phone)
    assert notifier.asked == 1 and notifier.left == []
    phone.run(phone.app.actions.logFood(sixthDec, "lunch", oats, "grams", 100))
    phone.run(phone.app.finishMeal(sixthDec, "lunch"))
    settled(phone)
    assert notifier.left == [] and notifier.cook == []
    notifier.allowed = True
    app = phone.restart()
    app.syncLoop.stop()
    settled(phone)
    assert notifier.left and notifier.left[-1] is not None
    phone.run(app.signOut())
    assert notifier.left[-1] is None  # an account that isn't signed in gets no reminder


# --- The cooking reminder (AM16) ----------------------------------------------------------------

def millis(moment: dt.datetime) -> int:
    return round(moment.timestamp() * 1000)


def sixthAt(hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, 6, hour, minute, tzinfo=dt.UTC)


def testFinishingAMealSetsTheCookingReminderAnHourBeforeTheNextMeal(phone, cloud, clock):
    """Lunch finished at 11:00 with 3 h between meals (the example file's): the reminder at 13:00 saying the next meal
    is at 14:00. A refresh with nothing new leaves it alone, and so does its time passing, so one that went off
    stays on the screen."""
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    assert notifier.cook == [None]  # nothing finished yet: any old one is cancelled at the start
    phone.run(app.actions.logFood(sixthDec, "lunch", oats, "grams", 100))
    phone.run(app.finishMeal(sixthDec, "lunch"))
    settled(phone)
    assert notifier.cook[-1] == (millis(sixthAt(13)), "Start cooking", "Your next meal is at 14:00.")
    assert "Next meal 14:00, cooking reminder 13:00" in phone.texts()
    count = len(notifier.cook)
    app.refresh()
    clock.advance(hours=2, minutes=30)  # 13:30: it has gone off
    app.refresh()
    settled(phone)
    assert len(notifier.cook) == count


def testRemindersAndWaterFollowTheSettings(phone, cloud, clock):
    """SE1: a fork that switches both reminders off gets neither, while Today still says the next meal, and its own
    water per shake and per Talon workout counts on the water card."""
    bulk(cloud)
    phone.settings = dataclasses.replace(loadSettings(), eveningReminderAt=None, cookingReminderAheadMin=None,
                                         shakeWaterMl=450, workoutWaterMl=900)
    phone.restart()
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    assert notifier.left == [None] and notifier.cook == [None]  # any old ones are cancelled at the start
    phone.run(app.actions.logFood(sixthDec, "lunch", oats, "grams", 100))
    phone.run(app.finishMeal(sixthDec, "lunch"))
    settled(phone)
    assert notifier.left == [None] and notifier.cook == [None]
    assert "Next meal 14:00" in phone.texts()
    water = app.state.dayWater(sixthDec, sixthDec)
    assert (water.shakeWaterMl, water.workoutWaterMl) == (450, 900)


def testUndoAndANewFinishMoveTheCookingReminder(phone, cloud, clock):
    """Finishing lunch an hour after breakfast moves it to 14:00. Undo on lunch brings breakfast's 13:00 back, while
    that's still ahead, and with nothing finished there's none."""
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    phone.run(app.finishMeal(sixthDec, "breakfast"))
    clock.advance(hours=1)
    phone.run(app.finishMeal(sixthDec, "lunch"))
    settled(phone)
    assert notifier.cook[-1] == (millis(sixthAt(14)), "Start cooking", "Your next meal is at 15:00.")
    phone.run(app.undoFinish(sixthDec, "lunch"))
    settled(phone)
    assert notifier.cook[-1] == (millis(sixthAt(13)), "Start cooking", "Your next meal is at 14:00.")
    phone.run(app.undoFinish(sixthDec, "breakfast"))
    settled(phone)
    assert notifier.cook[-1] is None


def testAnUndoBackToAReminderThatsPastCancelsIt(phone, cloud, clock):
    """Breakfast finished at 11:00 (its reminder 13:00), lunch at 13:30, then lunch taken back at 13:40: breakfast's
    reminder has gone, so none is set."""
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    phone.run(app.finishMeal(sixthDec, "breakfast"))
    clock.advance(hours=2, minutes=30)
    phone.run(app.finishMeal(sixthDec, "lunch"))
    clock.advance(minutes=10)
    phone.run(app.undoFinish(sixthDec, "lunch"))
    settled(phone)
    assert notifier.cook[-1] is None


def testAMealFinishedInThePcViewMovesThePhonesReminderAtTheNextSync(phone, cloud, clock):
    """The finish syncs (ADR 0001), and the phone sets its reminder from it the next time it syncs."""
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    inCloud(cloud, "mealFinishes", date=sixthDec, meal="lunch", finishedAt=clock())
    phone.run(app.syncNow())
    settled(phone)
    assert notifier.cook[-1] == (millis(sixthAt(13)), "Start cooking", "Your next meal is at 14:00.")
    assert app.model.today.finishes == {"lunch": clock()}


def testAFinishSyncsToTheCloud(phone, cloud):
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    phone.run(app.finishMeal(sixthDec, "dinner"))
    phone.run(app.syncNow())
    [row] = cloud.rows["mealFinishes"].values()
    assert (row["meal"], row["date"], row["deleted"]) == ("dinner", "2026-12-06", False)
    phone.run(app.undoFinish(sixthDec, "dinner"))
    phone.run(app.syncNow())
    assert list(cloud.rows["mealFinishes"].values())[0]["deleted"] is True


def testNoCookingReminderAtNight(phone, cloud, clock):
    """AM16.5: dinner finished at 20:30, so the reminder would be 22:30: none, and Today says so."""
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    notifier = settled(phone)
    clock.advance(hours=9, minutes=30)
    phone.run(app.finishMeal(sixthDec, "dinner"))
    settled(phone)
    assert notifier.cook[-1] is None
    assert "Next meal 23:30, no cooking reminder at night" in phone.texts()


def testSigningOutStopsTheCookingReminder(phone, cloud):
    bulk(cloud)
    signedIn(phone)
    app = phone.app
    phone.run(app.finishMeal(sixthDec, "lunch"))
    notifier = settled(phone)
    assert notifier.cook[-1] is not None
    phone.run(app.signOut())
    assert notifier.cook[-1] is None

