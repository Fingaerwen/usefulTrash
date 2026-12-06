"""Ambrosia's phone app (plan 3b, phone mode): the phone's database, sync and sign-in, like Talon's. Every button on
the phone ends up here or in appBase.py. The screens only read the model and call these methods.

Start-up: upgrade the phone's database if needed (14c), restore the saved session (T1.1), then the first download
if this phone has none yet (14b), then Today with sync running in the background. After the first sync of each
start, the automatic backup runs if it's due (AM5.6). Beside start-up, Android asks once whether Ambrosia may notify,
for the evening reminder of the food left today (AM14.3) and the cooking reminder an hour before the next meal
(AM16), each set again whenever what it would say changes.
"""

import asyncio
import datetime as dt
import os
import sqlite3
from collections.abc import Callable, Sequence
from typing import Any

from ambrosia.appBase import AmbrosiaBase
from ambrosia.phoneSteps import phoneSteps
from ambrosia.rules.nextMeal import cookingReminder
from ambrosia.rules.nextMeal import title as cookTitle
from ambrosia.rules.reminder import Reminder, eveningReminder, leftOf
from ambrosia.rules.reminder import title as reminderTitle
from ambrosia.tables import appSchema, appTables, dietTables
from usefulShared.backup.backupJob import ambrosiaBackups, backupDue, makeBackup, withFreshToken
from usefulShared.backup.driveApi import DriveApi, DriveError
from usefulShared.cloud.supabaseApi import CloudError, SupabaseApi
from usefulShared.platform.appLog import AppLog
from usefulShared.platform.problems import SyncFacts
from usefulShared.signIn.sessionKeeper import SessionKeeper
from usefulShared.signIn.signInFlow import signInWithGoogle
from usefulShared.store.phoneStore import PhoneDatabaseError, PhoneStore, Waiting, runPhoneSteps
from usefulShared.sync.syncEngine import SyncEngine, SyncLoop, SyncOutcome

databaseName = "ambrosia.sqlite3"
notSyncedAfter = dt.timedelta(days=3)  # the "Not synced" banner (G9.2b)
dismissedKey = "bulkCheckDismissed"  # the check day whose suggestion got Not now on this phone (4g)


class PhoneApp(AmbrosiaBase):
    """Phone mode: owns the database, the session and sync."""

    def __init__(self, config: dict[str, str], folder: str, services: Any, log: AppLog,
                 clock: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC),
                 localToday: Callable[[], dt.date] = dt.date.today, cloud: Any = None, drive: Any = None,
                 zone: dt.tzinfo | None = None, **sources: Any):
        super().__init__(config, services, log, clock, localToday, **sources)
        self.folder = folder
        self.injectedCloud = cloud  # None: the real Supabase project. Tests pass a stand-in
        self.drive = drive or DriveApi()  # Google Drive, for the automatic backup (AM5.6). Tests pass a stand-in
        self.backupTask: asyncio.Task | None = None  # the backup runs beside the app, after a start's first sync
        self.store: PhoneStore | None = None
        self.cloud: Any = None
        self.engine: SyncEngine | None = None
        self.syncLoop: SyncLoop | None = None
        self.lastOutcome = SyncOutcome("none")
        self.zone = zone  # the clock the reminders and finish times are on. None: the phone's own (AM14.3, AM16)
        self.mainLoop: asyncio.AbstractEventLoop | None = None  # the app's loop, for work started off it (onResume)
        self.remindersAllowed = False  # Android said Ambrosia may notify
        self.reminderSet: Reminder | None | bool = False  # what the evening reminder was last set to. False: not yet
        self.reminderTask: asyncio.Task | None = None
        self.cookFor: Reminder | None | bool = False  # the next meal's cooking reminder last handled. False: not yet
        self.cookTask: asyncio.Task | None = None

    # --- Start-up ----------------------------------------------------------------------------

    async def start(self) -> None:
        """Opens everything and decides the first screen."""
        self.mainLoop = asyncio.get_running_loop()
        if not self.hasCloudSettings():
            self._fail("This build has no cloud settings. Rebuild it with tools/buildRelease.py.")
            return
        path = os.path.join(self.folder, databaseName)
        try:
            ran = runPhoneSteps(path, phoneSteps)
            if ran:
                self.log.info("start", f"phone database upgraded ({ran} step(s))")
            self.store = PhoneStore(path, appTables, self.clock)
        except (PhoneDatabaseError, OSError, sqlite3.Error) as problem:
            self.log.problem("start", "The phone's database couldn't be opened.", str(problem))
            self._fail(f"The phone's database couldn't be opened: {problem}")
            return
        self.cloud = self.injectedCloud or SupabaseApi(self.config["supabaseUrl"], self.config["supabasePublishableKey"])
        self.session = SessionKeeper(self.cloud, self.services.secretStore)
        session = self.session
        self.log.knownSecrets = lambda: (session.session.get("access_token", ""),
                                         session.session.get("refresh_token", ""))
        self.engine = SyncEngine(self.store, self.cloud, self.session, appTables, appSchema, self.clock)
        self.syncLoop = SyncLoop(self.engine, self._onSyncOutcome)

        restored = await self.session.restore()
        if restored == "restored":
            await self._signedIn()
            return
        if restored in ("unreadable", "error"):
            self.log.problem("signIn", "The saved sign-in couldn't be read, so you need to sign in again.",
                             self.session.lastProblem)
            self.model.notice = "Please sign in again."
        self.model.screen = "signIn"

    async def _signedIn(self) -> None:
        """After sign-in or a restored session: make sure the database is this account's, download everything if
        this phone has nothing yet, then show Today and start syncing."""
        if self.store.claimFor(self.session.userId()):
            self.log.info("signIn", "a different account signed in, so this phone's data was cleared")
        self.startActions(self.session.userId())
        self.refresh()
        if self.store.meta("firstDownloadDone") is None:
            await self.firstDownload()
            return
        self.model.screen = "main"
        self.syncLoop.start()
        self.startReminders()

    async def firstDownload(self) -> None:
        """Everything is fetched before Today shows, with a running count (14b). Needs the internet."""
        self.model.screen, self.model.busy, self.model.downloaded = "downloading", "Downloading your data…", 0

        def progress(count: int) -> None:
            self.model.downloaded = count

        outcome = await self.engine.runRound(progress)
        self.lastOutcome = outcome
        self.model.busy = ""
        if outcome.status != "done":
            self.log.problem("sync", "The first download didn't finish.", outcome.problem or outcome.status)
            self.model.notice = ("No internet: the first download needs it. Tap Try again when you're online."
                                 if outcome.status == "offline" else
                                 f"The first download didn't finish: {outcome.problem or outcome.status}")
            return
        self.store.setMeta("firstDownloadDone", self.clock().isoformat())
        self.log.info("sync", f"first download: {outcome.fetched} rows")
        self.refresh()
        self.model.screen = "main"
        self.syncLoop.start()
        self.startReminders()

    # --- The evening reminder (AM14.3) and the cooking reminder (AM16) ------------------------

    def startReminders(self) -> None:
        """Asks once whether Ambrosia may notify, beside start-up, so Today never waits for your answer (as Talon
        does with its creatine reminder). A no just means no reminders."""
        self.remindersTask = asyncio.get_running_loop().create_task(self._allowReminders())

    async def _allowReminders(self) -> None:
        try:
            self.remindersAllowed = bool(await self.services.notifier.requestPermission())
        except Exception as problem:  # the app works the same without it
            self.log.problem("reminders", "Ambrosia couldn't ask whether it may notify.", type(problem).__name__)
            return
        if not self.remindersAllowed:
            self.log.info("reminders", "notifications aren't allowed, so there are no reminders")
            return
        self.updateReminder()

    def leftReminder(self) -> Reminder | None:
        """What the evening reminder should be now: tonight's or tomorrow's (rules/reminder.py)."""
        today = self.localToday()
        tomorrow = today + dt.timedelta(days=1)
        return eveningReminder(self.clock(), self.zone, leftOf(self.state.dayView(today, today)),
                               leftOf(self.state.dayView(tomorrow, today, ahead=True)), self.settings.eveningReminderAt)

    def cookReminder(self) -> Reminder | None:
        """The next meal's cooking reminder (rules/nextMeal.py), whether or not it has gone off yet."""
        return cookingReminder(self.nextMealNow(), self.zone)

    def updateReminder(self) -> None:
        """Sets the evening reminder and the cooking reminder again when what either would say has changed, after
        every refresh. Run off the app's loop (Flet runs onResume in a thread), it hands itself over to the loop. Each
        setting waits for the one before, so the phone ends up with the newest."""
        if not self.remindersAllowed or self.store is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            if self.mainLoop is not None:
                self.mainLoop.call_soon_threadsafe(self.updateReminder)
            return
        reminder = self.leftReminder()
        if reminder != self.reminderSet:
            self.reminderSet = reminder
            self.reminderTask = loop.create_task(self._setReminder(reminder, self.reminderTask))
        cook = self.cookReminder()
        if cook != self.cookFor:  # a new next meal: a finish, an Undo, Between meals changed. Time passing isn't
            self.cookFor = cook
            ahead = cook if cook is not None and cook.at > self.clock() else None
            self.cookTask = loop.create_task(self._setCook(ahead, self.cookTask))

    async def _setReminder(self, reminder: Reminder | None, before: asyncio.Task | None) -> None:
        if before is not None:
            await asyncio.wait([before])
        try:
            if reminder is None:
                await self.services.notifier.cancelLeft()
            else:
                await self.services.notifier.scheduleLeft(round(reminder.at.timestamp() * 1000), reminderTitle,
                                                          reminder.body)
        except Exception as problem:  # tried again at the next refresh
            self.reminderSet = False
            self.log.problem("reminders", "The evening reminder couldn't be set.", type(problem).__name__)

    async def _setCook(self, reminder: Reminder | None, before: asyncio.Task | None) -> None:
        """Sets the cooking reminder, or cancels it when the next meal has none still ahead. One that went off
        stays on the screen until the next meal changes, since it's only set again then."""
        if before is not None:
            await asyncio.wait([before])
        try:
            if reminder is None:
                await self.services.notifier.cancelCook()
            else:
                await self.services.notifier.scheduleCook(round(reminder.at.timestamp() * 1000), cookTitle,
                                                          reminder.body)
        except Exception as problem:  # tried again at the next refresh
            self.cookFor = False
            self.log.problem("reminders", "The cooking reminder couldn't be set.", type(problem).__name__)

    # --- Signing in and out ------------------------------------------------------------------

    async def signIn(self) -> None:
        """Google's account picker → Supabase session (usefulShared.signIn.signInFlow), then this phone's data."""
        if self.model.busy:
            return
        self.model.busy, self.model.notice = "Signing in…", ""
        try:
            result = await signInWithGoogle(self.services.googleSignIn, self.cloud, self.config["googleWebClientId"],
                                            self.log)
        finally:
            self.model.busy = ""
        if result.session is None:
            self.model.notice = result.notice
            return
        if not await self.session.save(result.session):
            self.log.problem("signIn", "The sign-in couldn't be saved on the phone. You'll need to sign in again "
                                       "next time.", self.session.lastProblem)
        await self._signedIn()

    async def signOut(self) -> None:
        """Signs out on this phone. Changes not sent yet stay on the phone and go out at the next sign-in (14b)."""
        self.syncLoop.stop()
        try:
            await self.cloud.signOut(await self.session.freshAccessToken())
        except CloudError:
            pass  # offline: the session simply ends on this phone
        await self.session.forget()
        try:
            await self.services.googleSignIn.clearSignInState()
        except Exception as problem:  # the account picker just won't show next time. Nothing depends on it
            self.log.problem("signIn", "Google's chosen account couldn't be forgotten.", type(problem).__name__)
        self.remindersAllowed, self.reminderSet, self.cookFor = False, False, False
        for task in (self.reminderTask, self.cookTask):  # one being set right now mustn't set it again after this
            if task is not None:
                await asyncio.wait([task])
        notifier = self.services.notifier
        for cancel, which in ((notifier.cancelLeft, "evening"), (notifier.cancelCook, "cooking")):
            try:
                await cancel()  # no reminders for an account that isn't signed in
            except Exception as problem:
                self.log.problem("reminders", f"The {which} reminder couldn't be stopped.", type(problem).__name__)
        waiting = self.store.waiting().count
        self.log.info("signIn", "signed out")
        self.model.notice = (f"Signed out. {waiting} change(s) not sent yet stay on this phone until you sign in "
                             "again." if waiting else "Signed out.")
        self.model.screen = "signIn"

    # --- Sync --------------------------------------------------------------------------------

    def _onSyncOutcome(self, outcome: SyncOutcome) -> None:
        """Each sync round's result: log what matters, update banners and the screens."""
        previous, self.lastOutcome = self.lastOutcome, outcome
        if outcome.status in ("failed", "appTooOld", "cloudTooOld") and outcome.problem != previous.problem:
            self.log.problem("sync", "Sync stopped.", outcome.problem)
        elif outcome.status == "offline" and previous.status != "offline":
            self.log.info("sync", "no internet, trying every minute", outcome.problem)
        if not self.session.isSignedIn():
            self.syncLoop.stop()
            self.model.notice = "You were signed out. Please sign in again."
            self.model.screen = "signIn"
            return
        self.refresh()
        if outcome.status == "done" and self.backupTask is None:  # once per start, with everything synced first
            self.backupTask = asyncio.get_running_loop().create_task(self.backUpIfDue())

    async def backUpIfDue(self) -> None:
        """The automatic backup (AM5.6): when Ambrosia's last backup (from any device) is 30+ days old, its own seven
        tables, deleted rows included, zipped to its own folder in your Google Drive, the last 3 kept, with the history
        file and its readable food.csv and days.csv. The first time, Google asks once whether Ambrosia may keep files
        in your Drive. A no or a failure is only logged, and it's tried again next time the app opens."""
        try:
            if not backupDue(self.store.rows("dietBackups"), self.clock()):
                return
            googleSignIn = self.services.googleSignIn
            account = str((self.session.session.get("user") or {}).get("email", ""))

            async def getToken() -> str:
                answer = await googleSignIn.getDriveAccess(True, account)
                if answer.get("status") != "ok" or not answer.get("accessToken"):
                    raise DriveError(0, str(answer.get("status")), str(answer.get("errorType") or ""))
                return answer["accessToken"]

            async def dropToken(token: str) -> None:
                await googleSignIn.clearDriveToken(token)

            rows = {table.name: self.store.rows(table.name) for table in dietTables}
            readable = self.state.historyFiles(self.localToday())
            row = await withFreshToken(getToken, dropToken, lambda token: makeBackup(
                self.drive, token, rows, dietTables, appSchema, self.session.userId(), self.clock(), "phone", readable,
                ambrosiaBackups))
            await self.saveRows([("dietBackups", row)])
            self.log.info("backup", f"backed up to Google Drive: {row['fileName']}, {row['sizeBytes']:,} bytes")
        except Exception as problem:  # the app works the same without it
            self.log.problem("backup", "The backup to Google Drive didn't work. It's tried again next time the app "
                             "opens.", f"{type(problem).__name__}: {problem}"[:300])

    async def syncNow(self) -> SyncOutcome:
        """One sync round right away, handled like the background ones."""
        outcome = await self.engine.runRound()
        self._onSyncOutcome(outcome)
        return outcome

    def onResume(self) -> None:
        """Back on screen: sync now, and Today may be a new day."""
        if self.syncLoop is not None and self.model.screen == "main":
            self.syncLoop.resumed()
            self.refresh()

    def tryRefusedAgain(self) -> None:
        """Problems page: send the refused changes again (say, after fixing the clock)."""
        if self.store is not None and self.store.sendRefusedAgain():
            self.syncLoop.resumed()
        self.refresh()
        self.model.problems = self.problemsLines()

    # --- What appBase needs ------------------------------------------------------------------

    def rowsByTable(self) -> dict[str, list[dict[str, Any]]] | None:
        if self.store is None:
            return None
        return {table.name: self.store.rows(table.name) for table in appTables}

    async def saveRows(self, edits: Sequence[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        """Saves in one transaction, redraws, and syncs a few seconds later."""
        saved = self.store.saveMany(edits)
        self.refresh()
        self.syncLoop.changed()
        return saved

    def afterRefresh(self) -> None:
        waiting = self.store.waiting()
        self.model.waiting = waiting.count
        self.model.banners = self._banners(waiting)
        self.updateReminder()

    def _banners(self, waiting: Waiting) -> tuple[str, ...]:
        banners = []
        if self.lastOutcome.status == "appTooOld":
            banners.append("Update the app: the cloud needs a newer version. Your entries are kept until then.")
        elif self.lastOutcome.status == "cloudTooOld":
            banners.append(f"The cloud needs upgrade {appSchema:03d} before this app can sync.")
        if waiting.refused:
            banners.append("The cloud refused a change. See Problems in the menu.")
        if waiting.oldestQueuedAt is not None and self.clock() - waiting.oldestQueuedAt >= notSyncedAfter:
            banners.append("Not synced for 3 days. Check your internet, or see Problems in the menu.")
        return tuple(banners)

    def syncedToday(self) -> bool:
        lastSync = self.store.meta("lastSyncAt") if self.store is not None else None
        return lastSync is not None and dt.datetime.fromisoformat(lastSync).astimezone().date() == self.localToday()

    def dismissedCheck(self) -> dt.date | None:
        """Kept on this phone, so Not now stays once tapped (4g, like Talon's BN1.1)."""
        dismissed = self.store.meta(dismissedKey) if self.store is not None else None
        return dt.date.fromisoformat(dismissed) if dismissed else None

    def rememberDismissed(self, checkDate: dt.date) -> None:
        if self.store is not None:
            self.store.setMeta(dismissedKey, checkDate.isoformat())

    def syncFacts(self) -> SyncFacts:
        if self.store is None:
            return SyncFacts(self.lastOutcome.status, self.lastOutcome.problem, None, 0, None, ())
        waiting = self.store.waiting()
        lastSync = self.store.meta("lastSyncAt")
        return SyncFacts(self.lastOutcome.status, self.lastOutcome.problem,
                         dt.datetime.fromisoformat(lastSync) if lastSync else None,
                         waiting.count, waiting.oldestQueuedAt, waiting.refused)

    def extraLogFiles(self) -> list[str]:
        """Flet's own console.log, which the Problems page's log check covers too (Phase 0's check)."""
        return [os.path.join(os.getenv("FLET_APP_STORAGE_CACHE", ""), "console.log")]
