"""Tests for the phone app's controller and its screens together (gym/phoneApp.py, gym/screens/), with
the cloud stand-in and fake phone abilities: sign-in with the nonce check, the first download, Today's
buttons, Problems, signing out, and the plan file fallback. The screens are drawn for real (see
tests/screenTestKit.py) and their buttons pressed."""

import asyncio
import dataclasses
import datetime as dt
import json
from pathlib import Path

import pytest
from cloudStandIn import CloudStandIn
from driveStandIn import DriveStandIn
from screenTestKit import draw, find, press, tickAll, type_, useLoop, visibleTexts, walk
from usefulTestKit import FakeClock, userA, userB

from gym.model import appVersion
from usefulShared.backup.driveApi import DriveApi
from gym.phoneApp import PhoneApp
from gym.settings import loadSettings
from gym.screens.root import GymApp
from gym.tables import appSchema, tablesByName
from usefulShared.platform.appLog import AppLog
from usefulShared.signIn.sessionKeeper import MemoryStore
from usefulShared.tables import newRowId, toCloud

repoRoot = Path(__file__).resolve().parents[2]
monday = dt.date(2026, 10, 12)
shakeText = loadSettings().workoutShakeReminderText  # the repo's settings (SE1)
config = {"supabaseUrl": "https://example.supabase.co", "supabasePublishableKey": "testPublishableKey",
          "googleWebClientId": "testClientId"}


class FakeGoogle:
    """Google's account picker: hands out an ID token carrying the hashed nonce, like the real one. And Google
    Play services' Drive permission (F14.1), with a token that expires when the test says so."""

    def __init__(self, account: str = userA):
        self.account = account
        self.answer: dict | None = None  # set to act out "cancelled" or an error
        self.driveToken = "driveToken1"
        self.driveAnswer: dict | None = None  # set to act out a refusal

    async def getDriveAccess(self, interactive: bool, accountEmail: str = "") -> dict:
        return self.driveAnswer or {"status": "ok", "accessToken": self.driveToken}

    async def clearDriveToken(self, accessToken: str) -> dict:
        self.driveToken = "driveToken2"  # Play services hands out a new one next time
        return {"status": "ok"}

    async def getIdToken(self, serverClientId: str, hashedNonce: str) -> dict:
        return self.answer or {"status": "ok", "idToken": f"googleIdToken:{self.account}:{hashedNonce}"}

    async def clearSignInState(self) -> dict:
        return {"status": "ok"}


@dataclasses.dataclass
class PickedFile:
    name: str
    bytes: bytes


class FakePicker:
    def __init__(self):
        self.files: list[PickedFile] = []

    async def pick_files(self, **options) -> list[PickedFile]:
        return self.files


class FakeClipboard:
    def __init__(self):
        self.text = ""

    async def set(self, value: str) -> None:
        self.text = value


class FakeNotifier:
    """weighInNotify: remembers the daily reminder it was asked for."""

    def __init__(self):
        self.allowed = True
        self.daily: tuple | None = None
        self.weekly: tuple | None = None
        self.rests: list[tuple | None] = []  # each rest alert set, None for each cancel (RT1.1)
        self.shakes: list[tuple | None] = []  # each workout shake reminder set, None for each cancel (NT1.4)
        self.shakeProblem: Exception | None = None  # raised by the next scheduleShake

    async def requestPermission(self) -> bool:
        return self.allowed

    async def scheduleDaily(self, hour: int, minute: int, title: str, body: str) -> str:
        self.daily = (hour, minute, title, body)
        return f"2026-10-13 {hour:02d}:{minute:02d}"

    async def scheduleWeekly(self, isoWeekday: int, hour: int, minute: int, title: str, body: str) -> str:
        self.weekly = (isoWeekday, hour, minute, title, body)
        return f"2026-10-16 {hour:02d}:{minute:02d}"

    async def cancelDaily(self) -> bool:
        self.daily = "cancelled"
        return True

    async def cancelWeekly(self) -> bool:
        self.weekly = "cancelled"
        return True

    async def scheduleRest(self, seconds: int, title: str, body: str) -> str:
        self.rests.append((seconds, title, body))
        return "soon"

    async def cancelRest(self) -> bool:
        self.rests.append(None)
        return True

    async def scheduleShake(self, days: str, hour: int, minute: int, title: str, body: str) -> str | None:
        if self.shakeProblem is not None:
            problem, self.shakeProblem = self.shakeProblem, None
            raise problem
        self.shakes.append((days, hour, minute, title, body))
        return f"2026-10-13 {hour:02d}:{minute:02d}"

    async def cancelShake(self) -> bool:
        self.shakes.append(None)
        return True


class FakeHealth:
    """healthConnect (HC1.1): Health Connect on the phone, holding what OHealth wrote. Not allowed until a test says
    so or the permission is asked and granted."""

    def __init__(self):
        self.state = "available"  # or "needsUpdate", "unavailable"
        self.allowed = False
        self.grants = True  # the answer when Talon asks
        self.days: dict[dt.date, tuple] = {}  # date -> (steps, totalKcal), None for what OHealth hasn't
        self.asked: list[tuple[str, str]] = []
        self.fails = False

    async def status(self) -> str:
        return self.state

    async def hasPermissions(self) -> bool:
        return self.allowed

    async def requestPermissions(self) -> bool:
        self.allowed = self.grants
        return self.allowed

    async def readDays(self, fromIso: str, toIso: str) -> list[dict]:
        if self.fails:
            raise RuntimeError("SecurityException: not allowed in the background")
        self.asked.append((fromIso, toIso))
        first, last = dt.date.fromisoformat(fromIso), dt.date.fromisoformat(toIso)
        return [{"date": date.isoformat(), "steps": steps, "totalKcal": total}
                for date, (steps, total) in sorted(self.days.items()) if first <= date <= last]


@dataclasses.dataclass
class Services:
    googleSignIn: FakeGoogle
    secretStore: MemoryStore
    clipboard: FakeClipboard
    filePicker: FakePicker
    notifier: FakeNotifier = dataclasses.field(default_factory=FakeNotifier)
    health: FakeHealth = dataclasses.field(default_factory=FakeHealth)


class Phone:
    """One phone: its folder, its saved sign-in and its event loop, so it can be "restarted"."""

    def __init__(self, folder: Path, cloud: CloudStandIn):
        self.folder = folder
        self.cloud = cloud
        self.services = Services(FakeGoogle(), MemoryStore(), FakeClipboard(), FakePicker())
        self.drive = DriveStandIn()
        self.clock = FakeClock(dt.datetime(2026, 10, 12, 17, 0, tzinfo=dt.UTC))
        self.loop = asyncio.new_event_loop()
        useLoop(self.loop)
        self.settings = None  # None: the repo's settings.json (SE1)
        self.app = self.restart()

    def restart(self) -> PhoneApp:
        self.app = PhoneApp(config, str(self.folder), self.services, AppLog(str(self.folder), self.clock), self.clock,
                            lambda: monday, cloud=self.cloud, drive=DriveApi(self.drive), settings=self.settings)
        self.run(self.app.start())
        return self.app

    def run(self, coroutine):
        return self.loop.run_until_complete(coroutine)

    def screen(self):
        """The whole app as drawn right now."""
        return draw(GymApp, self.app, self.app.model)

    def texts(self) -> list[str]:
        return visibleTexts(self.screen())

    def close(self):
        if self.app.syncLoop is not None:
            self.app.syncLoop.stop()
        self.loop.run_until_complete(asyncio.sleep(0))
        self.loop.close()


@pytest.fixture
def cloud() -> CloudStandIn:
    standIn = CloudStandIn(FakeClock(dt.datetime(2026, 10, 12, 17, 0, tzinfo=dt.UTC)))  # the phone's time too
    standIn.signUpsAllowedFor = {userA}
    return standIn


@pytest.fixture
def phone(tmp_path, cloud):
    device = Phone(tmp_path, cloud)
    yield device
    device.close()


def planInCloud(cloud: CloudStandIn, userId: str = userA, planJson: dict | None = None) -> None:
    """A plan imported earlier on the PC: Push Pull Legs from the example file, starting today."""
    planJson = planJson or json.loads((repoRoot / "plans" / "examplePlan.json").read_text())
    row = {"id": newRowId(), "userId": userId, "updatedAt": dt.datetime(2026, 10, 12, 15, 0, tzinfo=dt.UTC),
           "deleted": False, "cloudUpdatedAt": None, "importedAt": dt.datetime(2026, 10, 12, 15, 0, tzinfo=dt.UTC),
           "effectiveDate": monday, "startStep": 0, "planJson": planJson, "archived": False}
    cloud.storeDirectly("plans", toCloud(tablesByName["plans"], row))


def checkEverything(phone: Phone) -> None:
    """[✓] on each of today's exercises: a whole workout, which counts (WD4.1)."""
    for index in range(len(phone.app.model.today.exercises)):
        phone.run(phone.app.check(phone.app.model.today.exercises[index]))


def signedIn(phone: Phone) -> Phone:
    """Signs in through the screen. Background sync is then stopped, so tests decide when rounds run."""
    press(find(phone.screen(), "Sign in with Google", "Button"))
    assert phone.app.model.screen == "main", phone.app.model.notice
    phone.app.syncLoop.stop()
    return phone


# --- Starting and signing in --------------------------------------------------------------------

def testFirstStartAsksToSignIn(phone):
    assert phone.app.model.screen == "signIn"
    assert "Talon" in phone.texts()


def testSignInDownloadsEverythingThenShowsToday(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    texts = phone.texts()
    assert "Push" in texts and "Monday · 0 of 3 this week" in texts and "0 of 4 done" in texts
    assert "Bench Press" in texts and "4×8 @ 80 kg" in texts
    assert phone.app.store.meta("firstDownloadDone") is not None


def testAWrongNonceAcceptedStopsSignInForSafety(phone, cloud):
    """If Supabase's nonce check were switched off, sign-in refuses to go on (F9)."""
    cloud.acceptsWrongNonce = True
    press(find(phone.screen(), "Sign in with Google", "Button"))
    assert phone.app.model.screen == "signIn" and not phone.app.session.isSignedIn()
    assert "Sign-in was stopped for safety. Details are on the Problems page." in phone.texts()


def testAnotherGoogleAccountIsNotAllowed(phone, cloud):
    phone.services.googleSignIn.account = userB
    press(find(phone.screen(), "Sign in with Google", "Button"))
    assert "This Google account isn't allowed in this app." in phone.texts()


def testCancellingGooglesPickerChangesNothing(phone):
    phone.services.googleSignIn.answer = {"status": "cancelled"}
    press(find(phone.screen(), "Sign in with Google", "Button"))
    assert phone.app.model.screen == "signIn" and phone.app.model.notice == "" and phone.app.model.busy == ""


def testFirstDownloadWithoutInternetOffersTryAgain(phone, cloud):
    """Signed in, then the connection drops before the download: Today waits, with Try again."""
    planInCloud(cloud)
    cloud.callsUntilOffline = 0  # sign-in itself goes through. The download's first request doesn't
    press(find(phone.screen(), "Sign in with Google", "Button"))
    assert phone.app.model.screen == "downloading"
    assert "No internet: the first download needs it. Tap Try again when you're online." in phone.texts()
    cloud.offline, cloud.callsUntilOffline = False, None
    press(find(phone.screen(), "Try again", "Button"))
    assert phone.app.model.screen == "main" and "Bench Press" in phone.texts()


def testAFolderThatCantBeOpenedShowsWhy(tmp_path, cloud):
    device = Phone(tmp_path / "missing", cloud)
    try:
        assert device.app.model.screen == "failed"
        assert any("can't be opened" in text for text in device.texts())
    finally:
        device.close()


def testRestartingKeepsYouSignedIn(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    phone.restart()
    assert phone.app.model.screen == "main"
    assert "Bench Press" in phone.texts()


# --- Today --------------------------------------------------------------------------------------

def testCheckThenFinishFromTheScreen(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    tickAll(phone.screen, "Bench Press")
    assert phone.app.model.today.exercises[0].status == "done"
    assert "· 2 waiting" in phone.texts()  # the workout day and the exercise, until sync sends them (SC1.1)
    assert "1 of 4 done" in phone.texts()  # the workout's progress (SC2.4)
    press(find(phone.screen(), "Finish workout", "Button"))
    texts = phone.texts()
    assert "Workout finished · 2,560 kg" in texts and "skipped (not done when finished)" in texts
    assert "1 of 4 done · 3 skipped" in texts
    assert phone.run(phone.app.syncNow()).status == "done"
    assert "· 2 waiting" not in phone.texts()
    phone.run(phone.app.backupTask)  # the first sync of a start brings the backup (F14.1): its row is sent next
    phone.run(phone.app.syncNow())
    assert phone.app.model.waiting == 0


def testTheCircleTicksOneSetAtATime(phone, cloud):
    """TK1.1: a tap is one set. The circle turns into a ring with the count, and the card says what's left. All sets
    done in ⋯ fills up the rest."""
    planInCloud(cloud)
    signedIn(phone)
    press(find(phone.screen(), "Bench Press: set 1 of 4 done", "IconButton"))
    texts = phone.texts()
    assert "1/4" in texts and "1 of 4 done · 3×8 @ 80 kg left" in texts and "0 of 4 done" in texts
    press(find(phone.screen(), "Bench Press: set 2 of 4 done", "Container"))
    assert "2 of 4 done · 2×8 @ 80 kg left" in phone.texts()
    from gym.screens.today import ExerciseRow
    press(find(draw(ExerciseRow, phone.app, phone.app.model.today.exercises[0]), "All sets done", "PopupMenuItem"))
    bench = phone.app.model.today.exercises[0]
    assert bench.status == "done" and bench.setsDone == 4 and "1 of 4 done" in phone.texts()


def testTappingCheckAgainTakesItBack(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    tickAll(phone.screen, "Bench Press")
    press(find(phone.screen(), "Bench Press: take back the last set", "IconButton"))
    assert phone.app.model.today.exercises[0].setsLeft == 1 and phone.app.model.today.workoutExists
    press(find(phone.screen(), "Take back", "PopupMenuItem"))
    assert phone.app.model.today.exercises[0].setsDone == 0 and not phone.app.model.today.workoutExists


def testTappingAnExercisesNameOpensItsHowTo(phone, cloud):
    """SC7.1, SC7.2: tapping the name, or ⋯ → How to, opens the plan's how-to on a screen of its own over Today,
    and X closes it. Today stays drawn underneath. The example plan's Bench Press has one. Dips has none."""
    from gym.screens.howTo import HowToScreen
    from gym.screens.today import ExerciseRow
    planInCloud(cloud)
    signedIn(phone)
    assert "HOW TO" not in phone.texts()
    press(find(phone.screen(), "Bench Press: how to", "Container"))
    assert phone.app.model.howTo.name == "Bench Press"
    texts = visibleTexts(draw(HowToScreen, phone.app, phone.app.model.howTo))
    assert texts[:2] == ["Bench Press", "“pause at bottom”"]  # the plan's one-line cue under the name
    assert texts[texts.index("HOW TO"):] == [
        "HOW TO", "1.", "Lie back with your eyes under the bar, feet flat on the floor",
        "2.", "Grip a little wider than your shoulders", "3.", "Unrack, lower to mid-chest, pause, press back up",
        "FORM", "•", "Shoulder blades squeezed together and down", "•", "Wrists straight over the elbows",
        "•", "Bum stays on the bench"]
    assert texts[texts.index("SETUP") + 1] == ("Flat bench in a rack; bar at the height of your straight arms, "
                                               "safety pins just below chest height")
    whole = phone.texts()
    assert "HOW TO" in whole and "Lateral Raise" in whole  # over Today, which is still there underneath
    press(find(phone.screen(), "Close the how-to", "IconButton"))
    assert phone.app.model.howTo is None and "HOW TO" not in phone.texts()

    dipsLine = phone.app.model.today.exercises[2]
    press(find(draw(ExerciseRow, phone.app, dipsLine), "How to", "PopupMenuItem"))
    assert phone.app.model.howTo.name == "Dips"
    assert "Your plan has no how-to for this exercise." in phone.texts()


def testALongEntryWrapsUnderTheName(phone, cloud):
    """Sets that differ are written with the weight once, under the exercise's name (SC2.3): a long entry (an
    ab machine's 6 sets) wraps there instead of pushing the tick off a phone's screen."""
    import flet as ft

    from gym.rules.today import SetDone
    from gym.screens.today import ExerciseRow
    planInCloud(cloud)
    signedIn(phone)
    bench = phone.app.model.today.exercises[0]
    phone.run(phone.app.saveSets(bench, [SetDone(reps, 80) for reps in (8, 8, 7, 6)]))
    row = draw(ExerciseRow, phone.app, phone.app.model.today.exercises[0])
    entry, name = find(row, "8 · 8 · 7 · 6 @ 80 kg", "Text"), find(row, "Bench Press", "Text")
    assert entry.max_lines is None and entry.no_wrap is not True  # it wraps
    assert name.max_lines == 2 and name.overflow == ft.TextOverflow.ELLIPSIS


def testUndoOnANewWeightFromTheScreen(phone, cloud):
    """UN1.1: a step up is marked "new". A tap on it (or Not today in ⋯) shows the last weight at the top,
    marked "not today", and Take the step up goes back."""
    from gym.rules.today import SetDone
    from gym.screens.today import ExerciseRow
    planInCloud(cloud)
    signedIn(phone)
    phone.run(phone.app.saveSets(phone.app.model.today.exercises[0], [SetDone(12, 80)] * 4))  # the top of 8–12
    phone.app.localToday = lambda: monday + dt.timedelta(days=7)
    phone.app.refresh()
    row = draw(ExerciseRow, phone.app, phone.app.model.today.exercises[0])
    assert "4×8 @ 82.5 kg" in visibleTexts(row) and "new" in visibleTexts(row)
    press(byTooltip(row, "Bench Press: not today"))
    row = draw(ExerciseRow, phone.app, phone.app.model.today.exercises[0])
    assert "4×12 @ 80 kg" in visibleTexts(row) and "not today" in visibleTexts(row)
    assert not phone.app.model.today.workoutExists
    press(find(row, "Take the step up", "PopupMenuItem"))
    row = draw(ExerciseRow, phone.app, phone.app.model.today.exercises[0])
    assert "4×8 @ 82.5 kg" in visibleTexts(row) and find(row, "Not today", "PopupMenuItem")


def testTheRestTimer(phone, cloud):
    """RT1.1: ticking one of today's exercises starts its rest, with the phone's alert for when it's over. +30 s
    and × change it. The rest time on an exercise starts it between sets. The last exercise, taking one back,
    or a past day start none."""
    from screenTestKit import redraw
    from gym.screens.today import ExerciseRow, RestTimer
    planInCloud(cloud)
    signedIn(phone)
    app, notifier = phone.app, phone.services.notifier
    app.model.notice = "Copied."  # an old message still showing doesn't stop it
    press(find(phone.screen(), "Bench Press: set 1 of 4 done", "IconButton"))  # a set ticked: its rest (TK1.1)
    assert (app.model.restUntil, app.model.restSeconds, app.model.restName) == (
        phone.clock() + dt.timedelta(seconds=120), 120, "Bench Press")
    assert notifier.rests == [(120, "Rest over", "Time for your next set: 8 reps.")]  # RT1.3
    phone.clock.advance(seconds=47)
    timer = draw(RestTimer, app, app.model)
    assert "Rest · Bench Press" in visibleTexts(timer) and "1:13" in visibleTexts(timer)
    press(byTooltip(timer, "Add 30 seconds"))
    assert app.model.restUntil == phone.clock() + dt.timedelta(seconds=103)
    assert notifier.rests[-1] == (103, "Rest over", "Time for your next set: 8 reps.")
    phone.clock.advance(seconds=103)
    redraw(timer)
    assert "Rest over" in visibleTexts(timer) and "Go" in visibleTexts(timer)
    press(byTooltip(timer, "Stop the rest timer"))
    assert app.model.restUntil is None and notifier.rests[-1] is None

    lateral = app.model.today.exercises[1]
    press(byTooltip(draw(ExerciseRow, app, lateral), "Lateral Raise: start the rest timer"))  # between sets
    assert (app.model.restSeconds, app.model.restName) == (60, "Lateral Raise")
    assert notifier.rests[-1] == (60, "Rest over", "Time for your next set: 12 reps.")
    phone.run(app.stopRest())
    press(find(phone.screen(), "Take back", "PopupMenuItem"))
    assert app.model.restUntil is None  # taking one back is no rest
    checkEverything(phone)  # bench, lateral raise, dips, then the walk: nothing's left after it to rest for
    assert app.model.restName == "Dips" and app.model.today.exercises[-1].status == "done"


def testStepsEditing(phone, cloud):
    from gym.screens.today import StepsLine
    planInCloud(cloud)
    signedIn(phone)
    stepsLine = draw(StepsLine, phone.app, None)
    press(find(stepsLine, "Enter steps", "IconButton"))
    from screenTestKit import redraw
    redraw(stepsLine)
    type_(find(stepsLine, "Steps so far", "TextField"), "14.000")
    redraw(stepsLine)
    press(find(stepsLine, "Save", "Button"))
    assert phone.app.model.today.stepsToday == 14000


def testRestDayAndTheFlexDay(phone, cloud):
    """WD1.1: today's weekday decides. A rest day is rest, and Saturday makes up what was missed."""
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    checkEverything(phone)  # Push today (Monday)
    app.localToday = lambda: monday + dt.timedelta(days=1)  # Tuesday: a rest day
    app.refresh()
    texts = phone.texts()
    assert "Rest day" in texts and "Next: Pull" in texts and "Train anyway" not in texts
    app.localToday = lambda: monday + dt.timedelta(days=5)  # Saturday: Wednesday's Pull was missed
    app.refresh()
    assert "Saturday, for Wednesday · 1 of 3 this week" in phone.texts() and "Deadlift" in phone.texts()


def finishButtons(phone) -> int:
    return sum(1 for control in walk(phone.screen()) if type(control).__name__ == "Button"
               and getattr(control, "content", None) == "Finish workout")


def testTheDayStripShowsAndEditsTheWeeksOtherDays(phone, cloud):
    """DY1.1: this week's workout days under the header. A day ahead can be looked at and logged, under its own
    date, without steps. Its rest timer runs like today's (RT1.2). A swipe moves along the strip, and today's chip
    goes back."""
    from types import SimpleNamespace
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    days = [tip for tip in tooltips(phone.screen()) if tip.startswith("Show ") and tip.endswith(("day", "(today)"))]
    assert days == ["Show Monday (today)", "Show Wednesday", "Show Friday", "Show Saturday"]
    press(byTooltip(phone.screen(), "Show Wednesday"))
    texts = phone.texts()
    assert "Pull" in texts and "Wednesday · in 2 days · 0 of 3 this week" in texts and "Deadlift" in texts
    assert finishButtons(phone) == 1 and "STEPS SO FAR" not in texts and "STEPS" not in texts
    assert "Deadlift: start the rest timer" in tooltips(phone.screen())
    press(find(phone.screen(), "Deadlift: set 1 of 3 done", "IconButton"))
    assert app.state.logs[monday + dt.timedelta(days=2)]["deadlift"].sets[0].reps == 5
    assert app.model.today.exercises[0].setsDone == 0  # Monday's untouched
    assert (app.model.restUntil, app.model.restName) == (phone.clock() + dt.timedelta(seconds=180), "Deadlift")
    assert phone.services.notifier.rests[-1] == (180, "Rest over", "Time for your next set: 5 reps.")
    phone.run(app.stopRest())

    gesture = next(control for control in walk(phone.screen()) if type(control).__name__ == "GestureDetector")
    gesture.on_horizontal_drag_end(SimpleNamespace(primary_velocity=-800))  # a flick to the left: the next day
    assert app.model.dayShown == monday + dt.timedelta(days=4)
    gesture.on_horizontal_drag_end(SimpleNamespace(primary_velocity=-100))  # too slow: nothing
    assert app.model.dayShown == monday + dt.timedelta(days=4)
    app.shiftDay(1)
    assert "Flex" in phone.texts() and "Saturday · in 5 days · 1 of 3 this week" in phone.texts()  # nothing made up
    app.shiftDay(1)  # the end of the strip
    assert app.model.dayShown == monday + dt.timedelta(days=5)
    press(byTooltip(phone.screen(), "Show Monday (today)"))
    assert app.model.dayView is None and "Monday · 1 of 3 this week" in phone.texts()


def testTheDayStripEditsADayEarlierInTheWeek(phone, cloud):
    """DY1.1: on Wednesday, Monday is in the strip, edited like today. It has no Finish, its steps are its own, and
    its rest timer runs like today's (RT1.2)."""
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    app.localToday = lambda: monday + dt.timedelta(days=2)
    app.refresh()
    press(byTooltip(phone.screen(), "Show Monday"))
    texts = phone.texts()
    assert "Monday · 2 days ago · 0 of 3 this week" in texts and finishButtons(phone) == 0 and "STEPS" in texts
    tickAll(phone.screen, "Bench Press")
    assert len(app.state.logs[monday]["benchPress"].sets) == 4 and app.model.dayView.exercises[0].status == "done"
    assert app.model.restName == "Bench Press" and app.model.restUntil is not None  # the rest of Monday is left


def testHistorysDayEditorStartsNoRest(phone, cloud):
    """RT1.2 is for Today's tab only: History's day editor has no rest time on its exercises and starts no rest."""
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    app.localToday = lambda: monday + dt.timedelta(days=2)
    app.refresh()
    app.openHistory()
    app.editDay(monday)
    assert app.model.historyView is not None
    assert "Bench Press: start the rest timer" not in tooltips(phone.screen())
    press(find(phone.screen(), "Bench Press: set 1 of 4 done", "IconButton"))
    assert len(app.state.logs[monday]["benchPress"].sets) == 1 and app.model.restUntil is None


def testADayWithOver30PercentSkippedIsMissed(phone, cloud):
    """WD4.1: a workout counts with at most 30% of its exercises skipped or not done. Otherwise its day is
    missed, so the flex day makes it up. Monday's Push has 4 exercises: 1 left out counts, 2 don't."""
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    tickAll(phone.screen, "Bench Press")
    tickAll(phone.screen, "Lateral Raise")
    phone.run(app.skip(app.model.today.exercises[2]))  # Dips skipped
    press(find(phone.screen(), "Finish workout", "Button"))  # and the walk left untouched: 2 of 4 not done
    assert "Monday · 0 of 3 this week" in phone.texts()
    app.localToday = lambda: monday + dt.timedelta(days=5)
    app.refresh()
    assert "Push" in phone.texts() and "Saturday, for Monday · 0 of 3 this week" in phone.texts()
    app.model.tab = "week"
    assert any(tip.startswith("Mo 12 Oct: missed") for tip in tooltips(phone.screen()))

    app.localToday = lambda: monday
    app.model.tab = "today"
    app.refresh()
    tickAll(phone.screen, "Dips")  # 3 of 4: it counts now
    assert "Monday · 1 of 3 this week" in phone.texts()
    app.localToday = lambda: monday + dt.timedelta(days=5)
    app.refresh()
    assert "Pull" in phone.texts() and "Saturday, for Wednesday · 1 of 3 this week" in phone.texts()


def testARefusedEntryShowsWhy(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    from gym.rules.today import SetDone
    line = phone.app.model.today.exercises[0]
    phone.run(phone.app.saveSets(line, [SetDone(8, 82.555)]))
    assert "Weight must be a number from 0 to 1000 kg, with at most 2 decimals." in phone.texts()
    press(find(phone.screen(), "Close", "IconButton"))
    assert phone.app.model.notice == ""


# --- Problems, signing out ----------------------------------------------------------------------

def testProblemsPageCopiesAReportWithoutSecrets(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    menuItem = next(item for item in find(phone.screen(), "More", "PopupMenuButton").items if item.content == "Problems")
    press(menuItem)
    texts = phone.texts()
    assert "Problems" in texts
    assert any(text.startswith(f"Talon {appVersion} · schema {appSchema}") for text in texts)
    press(find(phone.screen(), "Copy", "Button"))
    copied = phone.services.clipboard.text
    session = phone.app.session.session
    assert copied and session["access_token"] not in copied and session["refresh_token"] not in copied
    assert "testAccount" not in copied  # the account's email address is never in the report
    assert "Log check:" in copied and "0 token-shaped strings" in copied
    press(find(phone.screen(), "Back", "IconButton"))
    assert phone.app.model.screen == "main"


def testSigningOutKeepsWhatsNotSentYet(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    cloud.offline = True
    tickAll(phone.screen, "Bench Press")
    cloud.offline = False
    signOut = next(item for item in find(phone.screen(), "More", "PopupMenuButton").items if item.content == "Sign out")
    press(signOut)
    assert phone.app.model.screen == "signIn"
    assert phone.app.store.waiting().count >= 1
    assert any("not sent yet stay on this phone" in text for text in phone.texts())


def testWhenTheCloudEndsTheSignInYouAreAskedAgain(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    cloud.refreshTokens.clear()  # every refresh token is now dead
    phone.app.session.session["expires_at"] = 0  # so the next sync must renew
    phone.run(phone.app.syncNow())
    assert phone.app.model.screen == "signIn"
    assert "You were signed out. Please sign in again." in phone.texts()


# --- Plan file fallback (G2b-2) -----------------------------------------------------------------

def testImportingAPlanFileOnThePhone(phone, cloud):
    signedIn(phone)
    assert "Import your plan in the PC view." in phone.texts()
    phone.services.filePicker.files = [PickedFile("examplePlan.json",
                                                  (repoRoot / "plans" / "examplePlan.json").read_bytes())]
    press(find(phone.screen(), "Import a file", "OutlinedButton"))
    assert phone.app.model.screen == "importPlan"
    texts = phone.texts()
    assert texts[texts.index("Mon") + 1] == "Push" and texts[texts.index("Sun") + 1] == "Rest"
    assert "It takes effect today." in texts
    press(find(phone.screen(), "Import", "Button"))
    assert phone.app.model.screen == "main"
    assert "Plan imported. It takes effect today." in phone.texts()
    assert "Bench Press" in phone.texts()


def testABrokenPlanFileListsItsProblems(phone, cloud):
    signedIn(phone)
    phone.services.filePicker.files = [PickedFile("broken.json", b'{"planId": "x"}')]
    press(find(phone.screen(), "Import a file", "OutlinedButton"))
    texts = phone.texts()
    assert "• The plan: \"name\" is missing." in texts
    press(find(phone.screen(), "Cancel", "IconButton"))
    assert phone.app.model.screen == "main"


def testAPhoneClockFarAheadShowsABannerAndTheReason(phone, cloud):
    """The cloud refuses edits stamped over 5 minutes ahead of its clock (14): banner + Problems."""
    planInCloud(cloud)
    signedIn(phone)
    phone.clock.advance(hours=1)
    tickAll(phone.screen, "Bench Press")
    phone.run(phone.app.syncNow())
    assert "The cloud refused a change. See Problems in the menu." in phone.texts()
    phone.app.openProblems()
    assert "Refused: Your phone's clock seems to be ahead. Set it to automatic time, then tap Try again." in phone.texts()
    phone.clock.advance(hours=-1)
    cloud.clock.advance(hours=1)  # the clock is right now (cloud and phone agree)
    press(find(phone.screen(), "Try again", "OutlinedButton"))
    phone.run(phone.app.syncNow())
    assert phone.app.model.waiting == 0 and phone.app.model.banners == ()


def testSignInRenewalAndSyncLeaveNoTokenInTheLog(phone, cloud):
    """12d: a full run (sign-in, a renewal, sync rounds, a refused change, going offline) must leave no
    token value in the log file. Every token the cloud ever issued is looked for in the raw file."""
    planInCloud(cloud)
    signedIn(phone)
    tickAll(phone.screen, "Bench Press")
    phone.run(phone.app.syncNow())
    phone.app.session.session["expires_at"] = 0  # forces a renewal on the next round
    phone.clock.advance(hours=1)
    press(find(phone.screen(), "Dips: set 1 of 3 done", "IconButton"))  # refused: clock an hour ahead
    phone.run(phone.app.syncNow())
    cloud.offline = True
    phone.run(phone.app.syncNow())
    cloud.offline = False
    phone.run(phone.app.signOut())
    issued = list(cloud.signedIn) + [f"refresh{number}" for number in range(1, 20)]
    logText = (phone.folder / "appLog.txt").read_text()
    assert "sync" in logText and "signIn" in logText  # the run was logged…
    assert [token for token in issued if token in logText] == []  # …without a single token


def testTheNonceCheckIsNeverSkippedForAMomentWithoutInternet(phone, cloud):
    """If the wrong-nonce request is lost, nothing is proven: sign-in stops instead of going on unchecked."""
    cloud.dropNextSignIn = True
    press(find(phone.screen(), "Sign in with Google", "Button"))
    assert not phone.app.session.isSignedIn()
    assert "No internet: signing in needs it." in phone.texts()


def testAnotherAccountSigningInStartsFromNothing(phone, cloud):
    """14b: the phone's database is cleared if a different account ever signs in (sign-ups are off today)."""
    cloud.signUpsAllowedFor = {userA, userB}
    planInCloud(cloud)
    signedIn(phone)
    tickAll(phone.screen, "Bench Press")
    phone.run(phone.app.signOut())
    phone.services.googleSignIn.account = userB
    press(find(phone.screen(), "Sign in with Google", "Button"))
    assert phone.app.store.owner() == userB
    assert phone.app.store.rows("plans") == [] and phone.app.store.rows("exerciseLogs") == []
    assert "Import your plan in the PC view." in phone.texts()


def testTheLogScrubsTheSessionsOwnTokens(phone, cloud):
    """Even if some code wrongly wrote a token into the log, the scrubber knows the current ones."""
    signedIn(phone)
    session = phone.app.session.session
    phone.app.log.problem("test", "a careless line", f"{session['access_token']} {session['refresh_token']}")
    logText = (phone.folder / "appLog.txt").read_text()
    assert session["access_token"] not in logText and session["refresh_token"] not in logText


# --- Progression, Progress, Week, deloads (plan 7, SC3.1, SC4.1, WD2.1, WD2.4) ----------------

def fieldLabelled(root, text: str):
    """A text field by its label (the kit's find goes by a filled-in field's value first)."""
    from screenTestKit import walk
    (field,) = [control for control in walk(root) if type(control).__name__ == "TextField" and control.label == text]
    return field


def testSettingAWeightFromToday(phone, cloud):
    from screenTestKit import redraw
    from gym.screens.today import ExerciseRow
    planInCloud(cloud)
    signedIn(phone)
    bench = phone.app.model.today.exercises[0]
    row = draw(ExerciseRow, phone.app, bench)
    press(find(row, "Set the weight", "PopupMenuItem"))
    redraw(row)
    assert fieldLabelled(row, "Mondays, kg").value == "80" and fieldLabelled(row, "Step, kg").value == "2.5"
    from gym.screens.today import WeightEditor
    editor = draw(WeightEditor, phone.app, bench.exercise, bench.trackDay, bench.targetWeightKg, bench.stepKg,
                  lambda: None)
    type_(fieldLabelled(editor, "Mondays, kg"), "85")
    type_(fieldLabelled(editor, "Step, kg"), "5")
    redraw(editor)
    press(find(editor, "Save", "Button"))
    bench = phone.app.model.today.exercises[0]
    assert (bench.targetWeightKg, bench.targetReps, bench.stepKg) == (85, 8, 5)
    assert phone.app.store.waiting().count == 2  # the weight and the step, waiting to be sent


def testAnExerciseStillAtThePlansOneKiloAsksForItsWeight(phone, cloud):
    """Your plans give every weight as 1 kg, a placeholder (PF2): Today shows "? kg", ✓ opens ▾ sets with the
    kg empty (PF3), and the weight typed in set 1 counts for the sets below (PF4)."""
    from screenTestKit import redraw, walk
    from gym.rules.today import SetDone
    from gym.screens.today import ExerciseRow, SetsEditor

    def kgFields(root):
        return [control for control in walk(root) if type(control).__name__ == "TextField" and control.label == "kg"]

    planJson = json.loads((repoRoot / "plans" / "examplePlan.json").read_text())
    planJson["week"][0]["exercises"][0]["weightKg"] = 1  # Monday's bench press
    planInCloud(cloud, planJson=planJson)
    signedIn(phone)
    bench = phone.app.model.today.exercises[0]
    row = draw(ExerciseRow, phone.app, bench)
    assert "4×8 @ ? kg" in visibleTexts(row)
    press(find(row, "Bench Press: enter the weight", "IconButton"))
    redraw(row)
    assert [field.value for field in kgFields(row)] == [""] * 4 and phone.app.store.waiting().count == 0
    editor = draw(SetsEditor, phone.app, bench, lambda: None)  # on its own: a redrawn row starts it afresh
    press(find(editor, "Save", "Button"))
    redraw(editor)
    assert "Weight: type a number, like 82.5." in visibleTexts(editor)  # set 1 needs one
    type_(kgFields(editor)[0], "60")
    redraw(editor)
    press(find(editor, "Save", "Button"))
    assert phone.app.model.today.exercises[0].logged.sets == (SetDone(8, 60),) * 4
    assert not phone.app.state.training(monday).needsWeight(bench.exercise, 0, now=True)  # next time: 60 kg


def armsPlan() -> dict:
    """The example plan with two more on Monday: a hammer curl drop set (DS1.1) and a machine marked in pounds
    (LB1.1)."""
    planJson = json.loads((repoRoot / "plans" / "examplePlan.json").read_text())
    planJson["week"][0]["exercises"] += [
        {"exerciseId": "hammerCurl", "name": "Hammer Curl", "equipment": "dumbbell", "dumbbells": 2, "incrementKg": 1,
         "sets": 3, "repsMin": 4, "repsMax": 6, "weightKg": 1, "drop": {"repsMin": 12, "repsMax": 15}},
        {"exerciseId": "latPullover", "name": "Lat Pullover", "equipment": "machine", "incrementLb": 10, "sets": 3,
         "repsMin": 10, "repsMax": 12, "weightLb": 1}]
    return planJson


def lineNamed(phone, name: str):
    return next(line for line in phone.app.model.today.exercises if line.exercise.name == name)


def testADropSetAsksForBothWeightsThenEachTickKeepsItsDrop(phone, cloud):
    """DS1.1: "? kg" for both parts at first, so ✓ opens Sets with a drop row under each set. The weights typed
    once count for the rows below (PF4). After that the circle ticks a set with its drop."""
    from screenTestKit import redraw, walk
    from gym.rules.today import SetDone
    from gym.screens.today import ExerciseRow, SetsEditor

    def weightFields(root):
        return [control for control in walk(root) if type(control).__name__ == "TextField" and control.label == "kg"]

    planInCloud(cloud, planJson=armsPlan())
    signedIn(phone)
    curl = lineNamed(phone, "Hammer Curl")
    row = draw(ExerciseRow, phone.app, curl)
    assert "3×4 @ ? kg, drop 12 @ ? kg" in visibleTexts(row)
    press(find(row, "Hammer Curl: enter the weight", "IconButton"))
    redraw(row)
    assert visibleTexts(row).count("DROP") == 3 and len(weightFields(row)) == 6
    editor = draw(SetsEditor, phone.app, curl, lambda: None)
    for _ in range(2):
        press(find(editor, "− set", "TextButton"))
        redraw(editor)
    type_(weightFields(editor)[0], "8")
    redraw(editor)
    type_(weightFields(editor)[1], "5")
    redraw(editor)
    press(find(editor, "Save", "Button"))
    assert lineNamed(phone, "Hammer Curl").logged.sets == (SetDone(4, 8, 12, 5),)
    assert "1 of 3 done · 2×4 @ 8 kg, drop 12 @ 5 kg left" in phone.texts()
    press(find(phone.screen(), "Hammer Curl: set 2 of 3 done", "Container"))
    assert lineNamed(phone, "Hammer Curl").logged.sets == (SetDone(4, 8, 12, 5),) * 2


def testADropWeightCanBeSetLikeTheWeight(phone, cloud):
    from screenTestKit import redraw
    from gym.screens.today import WeightEditor
    planInCloud(cloud, planJson=armsPlan())
    signedIn(phone)
    curl = lineNamed(phone, "Hammer Curl")
    editor = draw(WeightEditor, phone.app, curl.exercise, curl.trackDay, curl.targetWeightKg, curl.stepKg,
                  lambda: None, curl.dropWeightKg)
    type_(fieldLabelled(editor, "Mondays, kg"), "8")
    type_(fieldLabelled(editor, "Drop, kg"), "5")
    redraw(editor)
    press(find(editor, "Save", "Button"))
    curl = lineNamed(phone, "Hammer Curl")
    assert (curl.targetWeightKg, curl.dropWeightKg, curl.asksWeight) == (8, 5, False)
    assert "3×4 @ 8 kg, drop 12 @ 5 kg" in phone.texts()


def testAPoundMachineIsTypedInPoundsAndCountsInKilograms(phone, cloud):
    """LB1.1: the lat pullover's weights are lb on Today and in Sets. Only the workout's volume is kg."""
    from screenTestKit import redraw, walk
    from gym.screens.today import SetsEditor
    planInCloud(cloud, planJson=armsPlan())
    signedIn(phone)
    pullover = lineNamed(phone, "Lat Pullover")
    assert "3×10 @ ? lb" in phone.texts()
    editor = draw(SetsEditor, phone.app, pullover, lambda: None)
    (first, *_) = [control for control in walk(editor) if type(control).__name__ == "TextField" and control.label == "lb"]
    type_(first, "100")
    redraw(editor)
    press(find(editor, "Save", "Button"))
    assert "3×10 @ 100 lb" in phone.texts()
    assert round(phone.app.model.today.volumeKg, 1) == round(3 * 10 * 100 * 0.45359237, 1)


def testAMistypedStepSaysWhichField(phone, cloud):
    from screenTestKit import redraw, visibleTexts
    from gym.screens.today import WeightEditor
    planInCloud(cloud)
    signedIn(phone)
    bench = phone.app.model.today.exercises[0]
    editor = draw(WeightEditor, phone.app, bench.exercise, bench.trackDay, bench.targetWeightKg, bench.stepKg,
                  lambda: None)
    type_(fieldLabelled(editor, "Step, kg"), "a lot")
    redraw(editor)
    press(find(editor, "Save", "Button"))
    redraw(editor)
    assert "Step: type a number, like 2.5." in visibleTexts(editor)
    assert phone.app.store.waiting().count == 0  # nothing saved, the weight included


def testProgressListAndAnExercisesPage(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    tickAll(phone.screen, "Bench Press")  # 4×8 @ 80 kg
    phone.app.model.tab = "progress"
    texts = phone.texts()
    assert "Bench Press" in texts and "now 80 kg × 9" in texts and texts[texts.index("PR") + 1] == "80 kg"
    press(find(phone.screen(), "Bench Press: open", "Container"))
    texts = phone.texts()
    for name, value in (("HEAVIEST", "80 kg"), ("EST. 1RM", "~101 kg"), ("MOST REPS", "8 @ 80")):
        assert texts[texts.index(name) + 1] == value
    assert texts[texts.index("Mon") + 1] == "80 kg × 9"
    session = len(texts) - 1 - texts[::-1].index("4×8 @ 80 kg")  # the history, under the chart
    assert texts[session - 1:session + 2] == ["12 Oct", "4×8 @ 80 kg", "2,560 kg"]
    press(find(phone.screen(), "Back", "IconButton"))
    assert phone.app.model.detail is None


def testWeekTabAndStepsForAnEarlierDay(phone, cloud):
    from gym.screens.week import DaySteps
    planInCloud(cloud)
    signedIn(phone)
    checkEverything(phone)
    phone.app.model.tab = "week"
    texts = phone.texts()
    assert "This week" in texts and "12–18 Oct" in texts and texts[texts.index("WORKOUTS") + 1] == "1 of 3"
    assert any(tip.startswith("Mo 12 Oct: trained") for tip in tooltips(phone.screen()))
    phone.app.localToday = lambda: monday + dt.timedelta(days=2)
    phone.app.refresh()
    from screenTestKit import redraw
    stepsEntry = draw(DaySteps, phone.app, monday, None, lambda: None)
    type_(find(stepsEntry, "Steps on 12 Oct", "TextField"), "9,500")
    redraw(stepsEntry)
    press(find(stepsEntry, "Save", "Button"))
    assert phone.app.state.steps[monday] == 9500
    from gym.rules.stats import WeekTile, weekTiles
    assert WeekTile("Cardio", "110 min", "15 gym + 95 from steps") in weekTiles(phone.app.model.week)  # walk + steps


def tooltips(root) -> list[str]:
    """Every tooltip drawn (a calendar day says its status in its tooltip, SC4.1)."""
    from screenTestKit import walk
    return [control.tooltip for control in walk(root) if isinstance(getattr(control, "tooltip", None), str)]


def byTooltip(root, text: str):
    """The one control with this tooltip (for buttons whose words, like "Save", repeat)."""
    from screenTestKit import walk
    (control,) = [control for control in walk(root) if getattr(control, "tooltip", None) == text]
    return control


def banner(root, text: str):
    """The banner showing this text (the tappable card around it)."""
    from screenTestKit import walk
    (box,) = [control for control in walk(root) if type(control).__name__ == "Container"
              and control.tooltip == text and control.on_click is not None]
    return box


def testTheWeightTab(phone, cloud):
    """SC5.1: Friday preselected (Monday 12 Oct: the 9th), ‹ › for another day, Save, then the chart and the
    last weigh-ins."""
    from screenTestKit import redraw
    planInCloud(cloud)
    signedIn(phone)
    phone.app.model.tab = "weight"
    assert "Fri 9 Oct" in phone.texts() and "No weigh-ins in this span yet." in phone.texts()
    from gym.screens.weight import WeightPage
    page = draw(WeightPage, phone.app, phone.app.model, phone.app.model.weight)
    type_(fieldLabelled(page, "kg"), "82,4")  # a comma works too
    redraw(page)
    press(find(page, "Save", "Button"))
    press(find(page, "Later day", "IconButton"))
    redraw(page)
    type_(fieldLabelled(page, "kg"), "82")
    redraw(page)
    press(find(page, "Save", "Button"))
    assert phone.app.state.weights == {dt.date(2026, 10, 9): 82.4, dt.date(2026, 10, 10): 82.0}
    texts = phone.texts()
    assert texts[texts.index("LAST 2"):texts.index("LAST 2") + 4] == ["LAST 2", "82.4", "82.0", "−0.4 kg"]
    assert "KG" in texts and "No weigh-ins in this span yet." not in texts  # the chart


def testTheChartsTab(phone, cloud):
    """SC8.1: the plan's first exercise at the start, its latest session written out, another picked from the
    list, a tap picks a session."""
    from screenTestKit import redraw, walk
    from gym.rules.today import SetDone
    from gym.screens.charts import ExerciseChart
    planInCloud(cloud)
    signedIn(phone)
    phone.run(phone.app.saveSets(phone.app.model.today.exercises[0], [SetDone(9, 80), SetDone(8, 80)]))
    phone.app.model.tab = "charts"
    texts = phone.texts()
    assert "KG" in texts and "REPS" in texts and "12 Oct" in texts
    assert texts[texts.index("LATEST") + 1] == "12 Oct · 9 · 8 @ 80 kg"
    assert phone.app.model.chart.exercise.name == "Bench Press"
    chart = draw(ExerciseChart, phone.app.model.chart)
    (detector, _) = [control for control in walk(chart) if type(control).__name__ == "GestureDetector"]
    detector.on_tap_down(type("Tap", (), {"local_position": type("At", (), {"x": 150.0, "y": 50.0})()})())
    redraw(chart)
    assert visibleTexts(chart)[visibleTexts(chart).index("PICKED") + 1] == "12 Oct · 9 · 8 @ 80 kg"
    phone.app.showChart("dips")
    assert phone.app.model.chart.exercise.name == "Dips" and "Nothing logged in this span yet." in phone.texts()


def testBannersForTheSummaryAndTheWeighIn(phone, cloud):
    """18.4a, BN1.1: next Monday last week's summary until it's seen (and it stays seen after a restart).
    On Friday the weigh-in until today's weight is in. Tapping one opens its tab."""
    from gym.rules.stats import summaryBanner, weighInBanner
    planInCloud(cloud)
    signedIn(phone)
    phone.app.localToday = lambda: monday + dt.timedelta(days=7)
    phone.app.refresh()
    assert summaryBanner in phone.texts()
    press(banner(phone.screen(), summaryBanner))
    assert phone.app.model.tab == "week" and "Last week" in phone.texts() and "12–18 Oct" in phone.texts()
    assert summaryBanner not in phone.texts()
    phone.restart()
    phone.app.localToday = lambda: monday + dt.timedelta(days=7)
    phone.app.refresh()
    assert summaryBanner not in phone.texts()

    phone.app.localToday = lambda: monday + dt.timedelta(days=11)  # Friday
    phone.app.refresh()
    press(banner(phone.screen(), weighInBanner))
    assert phone.app.model.tab == "weight"
    phone.run(phone.app.setBodyWeight(monday + dt.timedelta(days=11), 81.0))
    assert weighInBanner not in phone.texts()


def testHistoryOnThePhoneEditsTheLastSevenDays(phone, cloud):
    """HI1.1, HI1.2: ⋮ → History lists every day, a month at a time. The last 7 open with Edit, laid out like
    Today, and what's logged there goes on that day, its steps and weigh-in too. Delete this workout takes the
    workout away. Older days open read-only. Days before the first plan are left out."""
    from screenTestKit import redraw
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    app.localToday = lambda: monday + dt.timedelta(days=9)  # Wednesday the week after
    app.refresh()
    menu = find(phone.screen(), "More", "PopupMenuButton")
    press(next(item for item in menu.items if item.content == "History"))
    assert app.model.screen == "history" and len(app.model.historyDays) == 21  # every day of October so far (HI1.2)
    texts = phone.texts()
    assert "Push · missed" in texts and "before your plan" not in texts  # days before the plan are left out
    assert "Your plan began on Mon 12 Oct." in texts
    press(byTooltip(phone.screen(), "View Mon 12 Oct"))  # older than 7 days: read-only on the phone
    assert "Older than 7 days: edit it in the PC view." in phone.texts()
    press(find(phone.screen(), "Back to the days", "IconButton"))
    press(byTooltip(phone.screen(), "Edit Mon 19 Oct"))
    nextMonday = monday + dt.timedelta(days=7)
    assert "Mon 19 Oct" in phone.texts() and "Push" in phone.texts()
    tickAll(phone.screen, "Bench Press")
    assert nextMonday in app.state.logs and app.state.logs[nextMonday]["benchPress"].done
    assert app.model.today.date == monday + dt.timedelta(days=9) and not app.model.today.workoutExists  # untouched
    from gym.screens.history import DayEditor
    editor = draw(DayEditor, app, app.model, app.model.historyView)
    type_(fieldLabelled(editor, "Steps"), "9,500")
    type_(fieldLabelled(editor, "Weight, kg"), "81,6")
    redraw(editor)
    press(byTooltip(editor, "Save the steps"))
    press(byTooltip(editor, "Save the weigh-in"))
    assert app.state.steps[nextMonday] == 9500 and app.state.weights[nextMonday] == 81.6
    press(find(phone.screen(), "Delete this workout", "OutlinedButton"))
    assert nextMonday not in {workout.date for workout in app.state.workouts}
    press(find(phone.screen(), "Back to the days", "IconButton"))
    press(find(phone.screen(), "Back", "IconButton"))
    assert app.model.screen == "main"


def testTheDiaryOnThePhone(phone, cloud):
    """DI1.1: History → Months: each exercise's month and the body weight. A tap unfolds its monthly chart."""
    from gym.rules.today import SetDone
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    phone.run(app.saveSets(app.model.today.exercises[0], [SetDone(9, 80), SetDone(8, 80)]))
    phone.run(app.setBodyWeight(monday, 81.0))
    app.openHistory()
    app.showHistoryMode("months")
    texts = phone.texts()
    assert "October 2026" in texts and "Bench Press" in texts and "80 kg" in texts
    assert "best 9 · 8 @ 80 kg · 1 session" in texts and "Body weight" in texts and "1 weigh-in" in texts
    from screenTestKit import walk
    (entry,) = [control for control in walk(phone.screen()) if getattr(control, "tooltip", None) == "Bench Press: show its months"]
    press(entry)
    from gym.screens.history import DiaryEntry
    assert app.state.monthlyPoints("benchPress") == ((dt.date(2026, 10, 1), 80),)


def backedUp(phone) -> list[dict]:
    return [row for row in phone.app.store.rows("backups") if not row["deleted"]]


def testTheAutomaticBackupAfterTheFirstSync(phone, cloud):
    """F14.1: after a start's first sync, when the last backup is 30+ days old: every table zipped to the
    app's Drive folder, a backups row, and the last 3 kept. Within 30 days nothing happens."""
    import io
    import zipfile
    planInCloud(cloud)
    signedIn(phone)
    phone.run(phone.app.syncNow())
    phone.run(phone.app.backupTask)
    (row,) = backedUp(phone)
    (file,) = phone.drive.zips()
    assert row["driveFileId"] == file["id"] and row["madeBy"] == "phone" and row["sizeBytes"] == len(file["content"])
    names = zipfile.ZipFile(io.BytesIO(file["content"])).namelist()
    assert "manifest.json" in names and "plans.csv" in names and "exerciseLogs.csv" in names
    folder = phone.drive.files[file["parents"][0]]
    assert folder["name"] == "Talon backups"
    phone.app.openProblems()
    assert "Last backup: 12 Oct 2026 (phone) · today" in phone.texts()

    phone.restart()  # a new start within 30 days: no backup
    phone.app.syncLoop.stop()
    phone.run(phone.app.syncNow())
    phone.run(phone.app.backupTask)
    assert len(phone.drive.zips()) == 1
    for month in range(1, 4):  # 31 days on, three more times: the last 3 stay
        phone.clock.advance(days=31)
        cloud.clock.advance(days=31)
        phone.restart()
        phone.app.syncLoop.stop()
        phone.run(phone.app.syncNow())
        phone.run(phone.app.backupTask)
    assert len(backedUp(phone)) == 4 and len(phone.drive.zips()) == 3
    (history,) = phone.drive.history()  # BK1.2: one history file beside them, never rotated out
    archive = zipfile.ZipFile(io.BytesIO(history["content"]))
    assert json.loads(archive.read("manifest.json"))["kind"] == "history"
    assert {"sets.csv", "weighIns.csv", "steps.csv", "diary.csv", "plans.csv"} <= set(archive.namelist())


def testGymTrackersDriveFolderCarriesOnAsTalons(phone, cloud):
    """4i: at Talon 0.4's first backup the folder Gym Tracker backups is renamed in place, its history file carries
    on as Talon-history.zip with every row it held, and its dated backups rotate out with the new ones."""
    from usefulTestKit import exampleRow

    from usefulShared.backup.backupFile import mergeHistory, readBackupZip
    from gym.tables import appTables
    drive = phone.drive
    folderId = drive._new(name="Gym Tracker backups", mimeType="application/vnd.google-apps.folder")["id"]
    for month in (7, 8, 9):
        drive._new(name=f"GymTracker-backup-2026-0{month}-01-0900.zip", parents=[folderId], mimeType="application/zip",
                   content=b"an old backup")
    gone = exampleRow("dailySteps", date=dt.date(2026, 9, 1), steps=8000)  # only in the old history file
    oldHistory = mergeHistory(None, {"dailySteps": [gone]}, appTables, 2, dt.datetime(2026, 9, 1, tzinfo=dt.UTC),
                              "phone", appName="Gym Tracker")
    drive._new(name="GymTracker-history.zip", parents=[folderId], mimeType="application/zip", content=oldHistory)
    planInCloud(cloud)
    signedIn(phone)
    phone.run(phone.app.syncNow())
    phone.run(phone.app.backupTask)
    assert drive.folders() == ["Talon backups"] and drive.files[folderId]["name"] == "Talon backups"
    assert len(drive.zips()) == 1 and len(drive.zips("GymTracker-backup-")) == 2  # the last 3 in all
    assert drive.history("GymTracker-history.zip") == []
    (history,) = drive.history()
    assert history["parents"] == [folderId]
    manifest, tables = readBackupZip(history["content"])
    assert manifest["appName"] == "Talon" and gone["id"] in {row["id"] for row in tables["dailySteps"]}


def testABackupRetriesOnceWithAFreshDriveToken(phone, cloud):
    """Phase 0 check 7's rule: Drive refuses an expired token, Play services hands out a new one."""
    planInCloud(cloud)
    signedIn(phone)
    phone.drive.validTokens = {"driveToken2"}  # the first token has expired
    phone.run(phone.app.syncNow())
    phone.run(phone.app.backupTask)
    assert len(backedUp(phone)) == 1


def testAFailedBackupIsOnlyLogged(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    phone.services.googleSignIn.driveAnswer = {"status": "cancelled"}  # you didn't allow Drive
    phone.run(phone.app.syncNow())
    phone.run(phone.app.backupTask)
    assert backedUp(phone) == [] and phone.app.model.notice == ""
    assert "The backup to Google Drive didn't work" in (phone.folder / "appLog.txt").read_text()


def testHistorysAllTimeView(phone, cloud):
    """DI1.2: every exercise's full chart with its PRs, then the body weight's."""
    from gym.rules.today import SetDone
    planInCloud(cloud)
    signedIn(phone)
    app = phone.app
    phone.run(app.saveSets(app.model.today.exercises[0], [SetDone(9, 80), SetDone(8, 80)]))
    phone.run(app.setBodyWeight(monday, 81.0))
    app.openHistory()
    app.showHistoryMode("all")
    texts = phone.texts()
    assert "Bench Press" in texts and any(text.startswith("PRs: heaviest 80 kg") for text in texts)
    assert "Body weight" in texts and "1 weigh-in · lowest 81 kg · highest 81 kg" in texts
    assert "Dips" not in texts  # nothing logged for it yet


def testStartingAndStoppingADeloadByHand(phone, cloud):
    planInCloud(cloud)
    signedIn(phone)
    menu = find(phone.screen(), "More", "PopupMenuButton")
    press(next(item for item in menu.items if item.content == "Start a deload"))
    texts = phone.texts()
    assert any(text.startswith("Deload week until Sun 18 Oct") for text in texts)
    assert "2×5 @ 80 kg" in texts  # half the sets, 3 reps short
    menu = find(phone.screen(), "More", "PopupMenuButton")
    press(next(item for item in menu.items if item.content == "Stop the deload"))
    assert "4×8 @ 80 kg" in phone.texts()


def testStartUpDoesntWaitForTheNotificationQuestion(phone, cloud):
    """Android's "allow notifications?" waits for your answer. Today shows meanwhile, and the start time
    isn't counting your answer."""
    planInCloud(cloud)
    answered = asyncio.Event()

    async def notAnsweredYet() -> bool:
        await asyncio.wait_for(answered.wait(), timeout=5)  # a start-up that waited would give up here
        return True

    phone.services.notifier.requestPermission = notAnsweredYet
    signedIn(phone)  # the first start: the first download, then Today
    for start in ("first", "later"):  # later: this phone's data is already downloaded
        if start == "later":
            answered.clear()
            phone.services.notifier.daily = None
            phone.restart()
        assert phone.app.model.screen == "main", start
        assert phone.app.remindersTask is not None and not phone.app.remindersTask.done(), start
        answered.set()
        phone.run(phone.app.remindersTask)
        assert phone.services.notifier.daily == (8, 0, "Creatine", "Time for your creatine"), start


def testTheRemindersAreSetCreatineDailyAndTheWeighInOnFridays(phone, cloud):
    """WD3.8, G9.1, NT1.2: set after sign-in (and again at every start). A no to notifications is only logged."""
    planInCloud(cloud)
    signedIn(phone)
    phone.run(phone.app.remindersTask)  # it runs beside start-up, which doesn't wait for it
    assert phone.services.notifier.daily == (8, 0, "Creatine", "Time for your creatine")
    assert phone.services.notifier.weekly == (5, 7, 0, "Weigh-in", "Time to weigh in")
    phone.services.notifier.daily = phone.services.notifier.weekly = None
    phone.services.notifier.allowed = False
    phone.run(phone.app.scheduleReminders())
    assert phone.services.notifier.daily is None and phone.services.notifier.weekly is None
    assert "there are no reminders" in (phone.folder / "appLog.txt").read_text()


def shakeSet(phone: Phone) -> list[tuple | None]:
    """Lets the workout shake reminder's setting run (it runs beside the app), then what the phone was asked."""
    if phone.app.remindersTask is not None:
        phone.run(phone.app.remindersTask)
    if phone.app.shakeTask is not None:
        phone.run(phone.app.shakeTask)
    return phone.services.notifier.shakes


def testTheWorkoutShakeReminderOnTheDaysThePlanHasASession(phone, cloud):
    """NT1.4: 04:30 on each day with a session, the flex day included. The example plan has Push on Monday, Pull on
    Wednesday, Legs on Friday and the flex day on Saturday. The 08:00 creatine reminder stays as it is."""
    planInCloud(cloud)
    signedIn(phone)
    assert shakeSet(phone) == [("2026-10-12:1,3,5,6", 4, 30, "Workout shake", shakeText)]
    assert phone.services.notifier.daily == (8, 0, "Creatine", "Time for your creatine")
    phone.app.refresh()  # nothing changed: it isn't set again
    assert shakeSet(phone) == [("2026-10-12:1,3,5,6", 4, 30, "Workout shake", shakeText)]
    phone.restart()  # every start sets it again, like the other reminders
    assert shakeSet(phone)[-1] == ("2026-10-12:1,3,5,6", 4, 30, "Workout shake", shakeText)
    assert len(shakeSet(phone)) == 2


def testTheWorkoutShakeReminderFollowsAPlanFromThePcView(phone, cloud):
    """No plan, no reminder. A plan imported on the PC sets it as soon as the phone syncs it."""
    signedIn(phone)
    assert shakeSet(phone) == [None]
    planInCloud(cloud)
    phone.run(phone.app.syncNow())
    assert shakeSet(phone) == [None, ("2026-10-12:1,3,5,6", 4, 30, "Workout shake", shakeText)]


def testAWorkoutShakeReminderThatCouldntBeSetIsTriedAgain(phone, cloud):
    planInCloud(cloud)
    phone.services.notifier.shakeProblem = RuntimeError("no alarms")
    signedIn(phone)
    assert shakeSet(phone) == []
    assert "The workout shake reminder couldn't be set." in (phone.folder / "appLog.txt").read_text()
    phone.app.refresh()
    assert shakeSet(phone) == [("2026-10-12:1,3,5,6", 4, 30, "Workout shake", shakeText)]


def testRemindersFollowTheSettings(phone, cloud):
    """SE1: a fork's settings move the reminders and change the shake's text. Each one switched off (null) is
    cancelled at the next start, in case an earlier start set it."""
    planInCloud(cloud)
    signedIn(phone)
    shakeSet(phone)
    phone.settings = dataclasses.replace(loadSettings(), workoutShakeReminderAt=dt.time(5, 15),
                                         workoutShakeReminderText="Shake time.", creatineReminderAt=dt.time(9, 5),
                                         weighInReminderAt=dt.time(6, 30))
    phone.restart()
    assert shakeSet(phone)[-1] == ("2026-10-12:1,3,5,6", 5, 15, "Workout shake", "Shake time.")
    assert phone.services.notifier.daily == (9, 5, "Creatine", "Time for your creatine")
    assert phone.services.notifier.weekly == (5, 6, 30, "Weigh-in", "Time to weigh in")  # still Friday
    phone.settings = dataclasses.replace(phone.settings, workoutShakeReminderAt=None, creatineReminderAt=None,
                                         weighInReminderAt=None)
    phone.restart()
    assert shakeSet(phone)[-1] is None
    assert phone.services.notifier.daily == "cancelled" and phone.services.notifier.weekly == "cancelled"
    phone.app.refresh()  # a refresh doesn't bring the shake back
    assert shakeSet(phone)[-1] is None


def testNoWorkoutShakeReminderWithoutNotifications(phone, cloud):
    planInCloud(cloud)
    phone.services.notifier.allowed = False
    signedIn(phone)
    phone.app.refresh()
    assert shakeSet(phone) == []


# --- Steps and calories from Health Connect (HC1.1 to HC1.4) ---------------------------------------

def healthRead(phone: Phone) -> None:
    """Lets the read that runs beside the app start (onResume hands it to the loop) and finish."""
    phone.run(asyncio.sleep(0))
    if phone.app.healthTask is not None:
        phone.run(phone.app.healthTask)


def stepsRow(phone: Phone, date: dt.date) -> dict:
    [row] = [row for row in phone.app.store.rows("dailySteps") if row["date"] == date and not row["deleted"]]
    return row


def testOnceAllowedTalonReads30DaysThenSyncsThem(phone, cloud):
    """HC1.1, HC1.2: until you allow it, Talon only notes that. Allowed, the first read goes 30 days back, each
    day with its steps and total calories, and they sync like any change."""
    health = phone.services.health
    health.days = {monday: (9500, 2310.2), monday - dt.timedelta(days=1): (None, 1350.0)}
    signedIn(phone)
    healthRead(phone)
    app = phone.app
    assert app.model.health == "notAllowed" and health.asked == [] and app.store.rows("dailySteps") == []
    phone.run(app.connectHealth())
    healthRead(phone)
    assert app.model.health == "on"
    assert health.asked == [((monday - dt.timedelta(days=29)).isoformat(), monday.isoformat())]
    today = stepsRow(phone, monday)
    assert (today["steps"], today["totalKcal"], today["healthReadAt"]) == (9500, 2310, phone.clock())
    assert "activeKcal" not in today  # OHealth doesn't write them, so Talon doesn't keep them (HC1.5)
    sunday = stepsRow(phone, monday - dt.timedelta(days=1))
    assert (sunday["steps"], sunday["totalKcal"]) == (0, 1350)
    phone.run(app.syncNow())
    assert len(cloud.rows["dailySteps"]) == 2


def testALateSyncIsPickedUpWhenTalonComesBack(phone, cloud):
    """HC1.2: OHealth hands over Sunday's evening late. Coming back on screen reads the last 7 days again and
    saves only the day that changed. Within a minute it doesn't read again."""
    health = phone.services.health
    health.allowed = True
    health.days = {monday: (3000, 1000.0), monday - dt.timedelta(days=1): (8000, 2100.0)}
    signedIn(phone)
    healthRead(phone)
    app = phone.app
    before = stepsRow(phone, monday)
    health.days[monday - dt.timedelta(days=1)] = (11000, 2350.0)
    app.onResume()
    healthRead(phone)
    assert len(health.asked) == 1  # within the minute
    phone.clock.advance(minutes=2)
    app.onResume()
    healthRead(phone)
    assert health.asked[-1] == ((monday - dt.timedelta(days=6)).isoformat(), monday.isoformat())
    assert stepsRow(phone, monday - dt.timedelta(days=1))["steps"] == 11000
    assert stepsRow(phone, monday)["updatedAt"] == before["updatedAt"]  # unchanged, so not written again


def testHealthConnectReplacesTypedStepsAndTheyCantBeTypedAfter(phone, cloud):
    """HC1.3: Health Connect's numbers win, and a day it filled can't be typed over."""
    signedIn(phone)
    app = phone.app
    phone.run(app.setSteps(4000))
    assert stepsRow(phone, monday)["healthReadAt"] is None
    health = phone.services.health
    health.days = {monday: (5200, 1500.0)}
    phone.run(app.connectHealth())
    healthRead(phone)
    assert stepsRow(phone, monday)["steps"] == 5200
    phone.run(app.setSteps(6000))
    assert app.model.notice == "This day's steps come from Health Connect, so they can't be typed."
    assert stepsRow(phone, monday)["steps"] == 5200


def testWithoutHealthConnectOrPermissionNothingIsRead(phone, cloud):
    health = phone.services.health
    health.state = "unavailable"
    signedIn(phone)
    healthRead(phone)
    assert phone.app.model.health == "unavailable" and health.asked == []
    health.state, health.grants = "available", False
    phone.run(phone.app.connectHealth())
    assert phone.app.model.health == "notAllowed" and phone.app.model.notice.startswith("Talon can read Health")


def testAFailedReadIsOnlyLogged(phone, cloud):
    health = phone.services.health
    health.allowed, health.fails = True, True
    signedIn(phone)
    healthRead(phone)
    assert phone.app.store.rows("dailySteps") == [] and phone.app.model.notice == ""
    assert any(entry.area == "health" for entry in phone.app.log.entries(limit=20))


def testTheStepsCardWeekAndHistoryShowHealthConnectsNumbers(phone, cloud):
    """HC1.1, HC1.3: Today says so far with the total calories and no pencil on a day Health Connect filled.
    Until it may read, a button asks. Week lists each day's steps and calories, and History shows them instead of
    its steps field."""
    health = phone.services.health
    health.days = {monday: (5200, 1500.4)}
    signedIn(phone)
    healthRead(phone)
    app = phone.app
    assert "Let Talon read your steps and calories" in tooltips(phone.screen())
    press(byTooltip(phone.screen(), "Let Talon read your steps and calories"))
    healthRead(phone)
    texts = phone.texts()
    assert texts[texts.index("STEPS SO FAR") + 1] == "5,200" and "Total 1,500 kcal" in texts
    assert "Enter steps" not in tooltips(phone.screen())
    assert "Let Talon read your steps and calories" not in tooltips(phone.screen())

    app.model.tab = "week"
    texts = phone.texts()
    assert "STEPS AND CALORIES" in texts and "5,200 steps" in texts and "1,500 kcal" in texts

    app.model.tab = "today"
    app.openHistory()
    app.editDay(monday)
    texts = phone.texts()
    assert "5,200 steps from Health Connect" in texts and "Steps" not in [
        control.label for control in walk(phone.screen()) if type(control).__name__ == "TextField"]


def testWithoutHealthConnectTheStepsCardSaysWhy(phone, cloud):
    phone.services.health.state = "needsUpdate"
    signedIn(phone)
    healthRead(phone)
    assert "Health Connect needs an update before Talon can read your steps." in phone.texts()
    assert "Enter steps" in tooltips(phone.screen())  # typed until then


def testAnIPhoneWithoutAppleHealthSaysNothingUnderTheSteps(phone, cloud):
    health = phone.services.health
    health.state = "unavailable"
    signedIn(phone)
    healthRead(phone)
    assert "Health Connect isn't on this phone, so steps are typed here." in phone.texts()
    phone.app.iphone = True
    assert phone.app.model.health == "unavailable"
    assert not any("Health Connect" in text for text in phone.texts())
