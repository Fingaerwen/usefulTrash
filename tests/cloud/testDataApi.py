"""The app's cloud calls against the real Data API server: PostgREST, which Supabase runs in front of
Postgres, on a local copy of the cloud built from cloud/ (plan 14c). This proves what the stand-in
cloud (tests/cloudStandIn.py) only imitates: the exact paging filters, upserts through the newest-edit
trigger, row-level security, and the cloud's error answers, all through usefulShared.cloud.supabaseApi.
It ends with full sync rounds between two devices.

Postgres and PostgREST run together in one podman pod. Only PostgREST's port is published, on
127.0.0.1, so nothing outside this PC can reach it. The database itself isn't reachable from outside
the pod at all. Sign-in tokens are signed with a random key made for each run and never stored.
Skipped when podman isn't installed.
"""

import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path

import pytest
from usefulTestKit import FakeClock, exampleRow, userA, userB

from ambrosia import phoneSteps as dietSteps
from ambrosia import tables as dietTables
from gym.phoneSteps import phoneSteps
from gym.tables import appSchema, appTables
from usefulShared.cloud.supabaseApi import CloudError, SupabaseApi, urllibTransport
from usefulShared.store.phoneStore import PhoneStore, runPhoneSteps
from usefulShared.sync import fetchChanges as fetching
from usefulShared.sync.syncEngine import SyncEngine
from usefulShared.tables import Table, bodyWeight, fromCloud, momentText, toCloud

tablesByName = {table.name: table for table in (*appTables, *dietTables.appTables)}  # both apps' tables

repoRoot = Path(__file__).resolve().parents[2]
cloudScripts = sorted((repoRoot / "cloud").glob("[0-9][0-9][0-9]_*.sql"))
standInSql = (Path(__file__).parent / "supabaseStandIn.sql").read_text(encoding="utf-8")

# The test database lives in memory, as in testCloudScripts.py, so a run leaves no 2 GB folder on the PC's disk.
inMemoryData = ("--mount", "type=tmpfs,destination=/var/lib/postgresql/data,tmpfs-size=8g")

# Pinned by digest, like the Postgres image: PostgREST 16.4, the official image.
postgresImage = (
    "docker.io/library/postgres@sha256:aa90e97ee862e558111d34cfb8b2c4bec768c2b039fb791341686928560263b3"
)
postgrestImage = (
    "docker.io/postgrest/postgrest@sha256:bee9e1efe9d90d8f6be359f756e039dbb6e1972474bc271b7c49c5a495911a41"
)
cloudUrl = "https://cloud.test"  # the address the app thinks it talks to. The transport below redirects it here

pytestmark = pytest.mark.skipif(shutil.which("podman") is None, reason="podman isn't installed")


class LocalCloud:
    """The running pod: the Data API's local address, the token signing key and the admin's psql."""

    def __init__(self, podName: str, port: int, signingKey: str):
        self.podName = podName
        self.port = port
        self.signingKey = signingKey

    def admin(self, sql: str) -> list[str]:
        """Runs SQL as the database admin (like Supabase's SQL editor). Returns the rows."""
        result = subprocess.run(
            ["podman", "exec", "-i", f"{self.podName}Db", "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1", "-X",
             "-q", "-At"], input=sql, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        return [line for line in result.stdout.splitlines() if line]

    def tokenFor(self, userId: str, expiresInSec: int = 3600) -> str:
        """A signed-in user's access token, as Supabase Auth would issue it (HS256 with this run's key)."""
        def encoded(part: dict) -> str:
            return base64.urlsafe_b64encode(json.dumps(part).encode()).rstrip(b"=").decode()

        unsigned = f"{encoded({'alg': 'HS256', 'typ': 'JWT'})}." + encoded(
            {"sub": userId, "role": "authenticated", "exp": int(time.time()) + expiresInSec})
        signature = hmac.new(self.signingKey.encode(), unsigned.encode(), hashlib.sha256).digest()
        return f"{unsigned}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"

    def api(self) -> SupabaseApi:
        """The app's own client, its requests sent to the local PostgREST instead of Supabase."""
        async def localTransport(method, url, headers, body):
            assert url.startswith(f"{cloudUrl}/rest/v1/")  # Supabase serves the Data API under /rest/v1
            localUrl = f"http://127.0.0.1:{self.port}/" + url.removeprefix(f"{cloudUrl}/rest/v1/")
            return await urllibTransport(method, localUrl, headers, body)

        return SupabaseApi(cloudUrl, "testPublishableKey", localTransport)


def _freePort() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _waitFor(check, what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.5)
    raise TimeoutError(f"{what} didn't start within {seconds} s")


@pytest.fixture(scope="module")
def localCloud():
    """Starts Postgres with every cloud script run, then PostgREST in front of it. Removes both after."""
    podName = f"usefulTrashDataApi{uuid.uuid4().hex[:8]}"
    port = _freePort()
    signingKey = secrets.token_urlsafe(48)
    subprocess.run(["podman", "pod", "create", "--name", podName, "--publish", f"127.0.0.1:{port}:3000"],
                   check=True, capture_output=True, timeout=60)
    try:
        subprocess.run(["podman", "run", "--detach", "--pod", podName, "--name", f"{podName}Db", *inMemoryData,
                        "--env", "POSTGRES_HOST_AUTH_METHOD=trust", postgresImage],
                       check=True, capture_output=True, timeout=120)
        cloud = LocalCloud(podName, port, signingKey)

        def databaseReady() -> bool:
            logs = subprocess.run(["podman", "logs", f"{podName}Db"], capture_output=True, text=True)
            if "PostgreSQL init process complete" not in logs.stdout + logs.stderr:
                return False
            probe = subprocess.run(["podman", "exec", f"{podName}Db", "psql", "-U", "postgres", "-Atc", "select 1"],
                                   capture_output=True, text=True)
            return probe.returncode == 0

        _waitFor(databaseReady, "the test Postgres")
        cloud.admin(standInSql)
        cloud.admin(f"insert into auth.users (id) values ('{userA}'), ('{userB}');")
        # PostgREST logs in as "authenticator" and switches to anon or authenticated for each request.
        cloud.admin("create role authenticator login noinherit; grant anon, authenticated to authenticator;")
        for script in cloudScripts:
            cloud.admin(script.read_text(encoding="utf-8"))

        # The signing key reaches the container through the environment, never a command line.
        subprocess.run(["podman", "run", "--detach", "--pod", podName, "--name", f"{podName}Rest",
                        "--env", "PGRST_DB_URI=postgres://authenticator@localhost:5432/postgres",
                        "--env", "PGRST_DB_SCHEMAS=public", "--env", "PGRST_DB_ANON_ROLE=anon",
                        "--env", "PGRST_JWT_SECRET", postgrestImage],
                       check=True, capture_output=True, timeout=120,
                       env={**os.environ, "PGRST_JWT_SECRET": signingKey})

        def dataApiReady() -> bool:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/cloudInfo", timeout=2) as answer:
                    return answer.status in (200, 401)
            except urllib.error.HTTPError as answer:
                return answer.code in (401, 403)
            except OSError:
                return False

        _waitFor(dataApiReady, "PostgREST")
        yield cloud
    finally:
        subprocess.run(["podman", "rm", "--force", "--volumes", f"{podName}Db", f"{podName}Rest"], capture_output=True,
                       timeout=120)
        subprocess.run(["podman", "pod", "rm", "--force", podName], capture_output=True, timeout=120)


@pytest.fixture
def cloud(localCloud) -> LocalCloud:
    """The local cloud with every synced table emptied before the test."""
    names = ", ".join(f'public."{name}"' for name in tablesByName)
    localCloud.admin(f"truncate {names};")
    return localCloud


def run(coroutine):
    return asyncio.run(coroutine)


def nowRow(tableName: str, userId: str = userA, minutesAgo: float = 1, **columns) -> dict:
    """A valid row edited a little while ago (real time: the cloud refuses edits too far in the future)."""
    updatedAt = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=minutesAgo)
    return exampleRow(tableName, userId=userId, updatedAt=updatedAt, **columns)


def cloudRows(cloud: LocalCloud, tableName: str, userId: str = userA) -> list[dict]:
    """Every row of a table as the app reads it, through the Data API as that user."""
    api, token = cloud.api(), cloud.tokenFor(userId)
    table = tablesByName[tableName]
    page = run(api.fetchRows(tableName, table.columnNames, "1970-01-01T00:00:00+00:00", None, 1000, token))
    return [fromCloud(table, data) for data in page]


# --- Single calls -------------------------------------------------------------------------------

def testCloudInfoIsReadable(cloud):
    assert run(cloud.api().readCloudInfo(cloud.tokenFor(userA))) == (appSchema, 1)


def testUpsertStoresRowsAndTheCloudStampsThem(cloud):
    rows = [nowRow("dailySteps", date=dt.date(2026, 10, day)) for day in (1, 2, 3)]
    run(cloud.api().upsertRows("dailySteps", [toCloud(tablesByName["dailySteps"], row) for row in rows],
                               cloud.tokenFor(userA)))
    stored = {row["id"]: row for row in cloudRows(cloud, "dailySteps")}
    assert set(stored) == {row["id"] for row in rows}
    for row in rows:
        assert stored[row["id"]]["steps"] == 14000
        assert stored[row["id"]]["cloudUpdatedAt"] > row["updatedAt"]  # stamped by the cloud on arrival


def testOnlyANewerEditReplacesTheStoredOne(cloud):
    """Through the real upsert: an older edit is quietly ignored (2xx, nothing changes)."""
    api, token, table = cloud.api(), cloud.tokenFor(userA), tablesByName["bodyWeight"]
    current = nowRow("bodyWeight", minutesAgo=2, weightKg=81.2)
    run(api.upsertRows("bodyWeight", [toCloud(table, current)], token))
    older = dict(current, updatedAt=current["updatedAt"] - dt.timedelta(minutes=1), weightKg=90.0)
    run(api.upsertRows("bodyWeight", [toCloud(table, older)], token))
    assert cloudRows(cloud, "bodyWeight")[0]["weightKg"] == 81.2
    newer = dict(current, updatedAt=current["updatedAt"] + dt.timedelta(minutes=1), weightKg=80.9)
    run(api.upsertRows("bodyWeight", [toCloud(table, newer)], token))
    assert cloudRows(cloud, "bodyWeight")[0]["weightKg"] == 80.9


def testRefusalsComeBackWithTheCloudsReason(cloud):
    api, token, table = cloud.api(), cloud.tokenFor(userA), tablesByName["bodyWeight"]
    future = nowRow("bodyWeight", minutesAgo=-10)
    with pytest.raises(CloudError) as problem:
        run(api.upsertRows("bodyWeight", [toCloud(table, future)], token))
    assert (problem.value.statusCode, problem.value.errorCode) == (400, "P0001")
    assert problem.value.message.startswith("futureEdit:") and not problem.value.isTemporary

    with pytest.raises(CloudError) as problem:
        run(api.upsertRows("bodyWeight", [toCloud(table, nowRow("bodyWeight", weightKg=0.0))], token))
    assert (problem.value.statusCode, problem.value.errorCode) == (400, "23514")


def testABatchIsAllOrNothing(cloud):
    """One refused row refuses the whole request, which is why sync then sends one by one."""
    api, token, table = cloud.api(), cloud.tokenFor(userA), tablesByName["bodyWeight"]
    good = nowRow("bodyWeight", date=dt.date(2026, 10, 9))
    bad = nowRow("bodyWeight", weightKg=0.0)
    with pytest.raises(CloudError):
        run(api.upsertRows("bodyWeight", [toCloud(table, good), toCloud(table, bad)], token))
    assert cloudRows(cloud, "bodyWeight") == []


def testNobodyCanWriteOrReadSomeoneElsesRows(cloud):
    api, table = cloud.api(), tablesByName["dailySteps"]
    run(api.upsertRows("dailySteps", [toCloud(table, nowRow("dailySteps"))], cloud.tokenFor(userA)))
    assert cloudRows(cloud, "dailySteps", userB) == []
    with pytest.raises(CloudError) as problem:
        run(api.upsertRows("dailySteps", [toCloud(table, nowRow("dailySteps", userId=userA, date=dt.date(2026, 9, 1)))],
                           cloud.tokenFor(userB)))
    assert problem.value.errorCode == "42501" and not problem.value.isTemporary


def testAnExpiredTokenIsASessionProblem(cloud):
    with pytest.raises(CloudError) as problem:
        run(cloud.api().readCloudInfo(cloud.tokenFor(userA, expiresInSec=-60)))
    assert problem.value.isSessionProblem


def testAnonymousVisitorsCanOnlyPing(cloud):
    """The daily ping workflow's call (plan 12): POST /rest/v1/rpc/ping with only the publishable key."""
    request = urllib.request.Request(f"http://127.0.0.1:{cloud.port}/rpc/ping", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as answer:
        assert json.loads(answer.read()) == "ok"
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(f"http://127.0.0.1:{cloud.port}/bodyWeight", timeout=10)
    assert refused.value.code in (401, 403)


# --- Paging (14b) -------------------------------------------------------------------------------

def testPagesNeverSkipOrRepeatRowsWithTheSameStamp(cloud):
    """Rows stamped in the very same microsecond (written here with the trigger paused) still come
    exactly once each, through the real or=(...) filter with quoted times."""
    table = tablesByName["dailySteps"]
    rows = [nowRow("dailySteps", date=dt.date(2026, 9, 1) + dt.timedelta(days=day)) for day in range(23)]
    values = ", ".join(
        f"('{row['id']}', '{userA}', '{momentText(row['updatedAt'])}', false, '2026-10-12T07:00:00.123456+00:00', "
        f"'{row['date'].isoformat()}', {row['steps']})" for row in rows)
    cloud.admin(f'alter table public."dailySteps" disable trigger "keepNewestEdit";'
                f'insert into public."dailySteps" values {values};'
                f'alter table public."dailySteps" enable trigger "keepNewestEdit";')
    api, token = cloud.api(), cloud.tokenFor(userA)
    seen: list[str] = []
    after = None
    while True:
        page = run(api.fetchRows("dailySteps", table.columnNames, "2026-10-12T07:00:00+00:00", after, 5, token))
        seen += [row["id"] for row in page]
        if len(page) < 5:
            break
        last = fromCloud(table, page[-1])
        after = (momentText(last["cloudUpdatedAt"]), last["id"])
    assert sorted(seen) == sorted(row["id"] for row in rows) and len(seen) == 23


def testSinceLeavesOutOlderRows(cloud):
    table = tablesByName["dailySteps"]
    run(cloud.api().upsertRows("dailySteps", [toCloud(table, nowRow("dailySteps"))], cloud.tokenFor(userA)))
    stamp = cloudRows(cloud, "dailySteps")[0]["cloudUpdatedAt"]
    later = momentText(stamp + dt.timedelta(microseconds=1))
    assert run(cloud.api().fetchRows("dailySteps", ["id"], later, None, 10, cloud.tokenFor(userA))) == []
    assert len(run(cloud.api().fetchRows("dailySteps", ["id"], momentText(stamp), None, 10, cloud.tokenFor(userA)))) == 1


# --- Whole sync rounds --------------------------------------------------------------------------

class RealClock:
    def __call__(self) -> dt.datetime:
        return dt.datetime.now(dt.UTC)


class TokenSession:
    def __init__(self, cloud: LocalCloud):
        self.cloud = cloud

    async def freshAccessToken(self) -> str:
        return self.cloud.tokenFor(userA)

    async def renewNow(self) -> None:
        pass


def device(cloud: LocalCloud, folder: Path, name: str, app: str = "talon") -> tuple[PhoneStore, SyncEngine]:
    """A phone with Talon's database (or with app="ambrosia", Ambrosia's), signed in as user A."""
    path = str(folder / f"{name}.sqlite3")
    steps, tables, schema = ((dietSteps.phoneSteps, dietTables.appTables, dietTables.appSchema) if app == "ambrosia"
                             else (phoneSteps, appTables, appSchema))
    runPhoneSteps(path, steps)
    store = PhoneStore(path, tables, RealClock())
    store.claimFor(userA)
    return store, SyncEngine(store, cloud.api(), TokenSession(cloud), tables, schema, RealClock())


def testTwoDevicesSyncThroughTheRealDataApi(cloud, tmp_path, monkeypatch):
    """The phone logs a workout day and a weight. The second device gets them, edits the weight, and
    the phone ends up with that edit. Small pages, so paging runs for real."""
    monkeypatch.setattr(fetching, "pageSize", 2)
    phone, phoneSync = device(cloud, tmp_path, "phone")
    other, otherSync = device(cloud, tmp_path, "other")
    session = phone.save("sessions", exampleRow("sessions", updatedAt=RealClock()()))
    log = phone.save("exerciseLogs", exampleRow("exerciseLogs", updatedAt=RealClock()()))
    weight = phone.save("bodyWeight", exampleRow("bodyWeight", updatedAt=RealClock()()))
    steps = [phone.save("dailySteps", exampleRow("dailySteps", date=dt.date(2026, 10, day))) for day in range(1, 6)]

    outcome = run(phoneSync.runRound())
    assert (outcome.status, outcome.sent) == ("done", 8)
    assert phone.waiting().count == 0
    assert run(otherSync.runRound()).status == "done"
    assert other.row("sessions", session["id"])["planImportId"] == session["planImportId"]
    assert other.row("exerciseLogs", log["id"])["sets"] == [{"reps": 9, "weightKg": 82.5}]
    assert len(other.rows("dailySteps")) == len(steps)

    other.save("bodyWeight", dict(other.row("bodyWeight", weight["id"]), weightKg=80.9))
    run(otherSync.runRound())
    run(phoneSync.runRound())
    assert phone.row("bodyWeight", weight["id"])["weightKg"] == 80.9
    assert phone.waiting().count == 0 and other.waiting().count == 0


def testWeightsStepsAndDeloadsSetInTheAppSyncToo(cloud, tmp_path):
    """Upgrade 002's tables (WD2.1, WD2.4, WD3.11): every weight change is its own row, a step keeps its
    date, and a deload stopped on one device is stopped on the other. Numbers and dates keep their types."""
    phone, phoneSync = device(cloud, tmp_path, "phone")
    other, otherSync = device(cloud, tmp_path, "other")
    first = phone.save("exerciseWeights", exampleRow("exerciseWeights", updatedAt=RealClock()(), weightKg=82.5))
    second = phone.save("exerciseWeights", exampleRow("exerciseWeights", updatedAt=RealClock()(), weightKg=85,
                                                      fromDate=dt.date(2026, 10, 19)))
    step = phone.save("exerciseSteps", exampleRow("exerciseSteps", updatedAt=RealClock()(), incrementKg=1.25))
    deload = phone.save("deloads", exampleRow("deloads", updatedAt=RealClock()()))
    assert run(phoneSync.runRound()).status == "done" and phone.waiting().count == 0
    assert run(otherSync.runRound()).status == "done"

    weights = sorted(other.rows("exerciseWeights"), key=lambda row: row["fromDate"])
    assert [(row["id"], row["weightKg"], row["fromDate"]) for row in weights] == [
        (first["id"], 82.5, dt.date(2026, 10, 12)), (second["id"], 85, dt.date(2026, 10, 19))]
    assert other.row("exerciseSteps", step["id"])["incrementKg"] == 1.25
    assert other.row("exerciseSteps", step["id"])["fromDate"] == dt.date(2026, 10, 12)
    assert other.row("deloads", deload["id"])["startDate"] == dt.date(2026, 10, 19)

    other.save("deloads", dict(other.row("deloads", deload["id"]), deleted=True))  # stopped on the other device
    run(otherSync.runRound())
    run(phoneSync.runRound())
    assert phone.row("deloads", deload["id"])["deleted"] is True
    assert phone.waiting().count == 0 and other.waiting().count == 0


# --- Ambrosia and Talon on one cloud (upgrade 003) ---------------------------------------------

def testAmbrosiaAndTalonShareOneCloud(cloud, tmp_path):
    """Talon logs a plan, a workout and today's weigh-in with its time (AM6.3). Ambrosia logs food, water, targets
    and a change. Each gets what it reads: Ambrosia Talon's three tables, Talon nothing of Ambrosia's. Ambrosia
    never sends Talon's tables."""
    talon, talonSync = device(cloud, tmp_path, "talon")
    ambrosia, ambrosiaSync = device(cloud, tmp_path, "ambrosia", app="ambrosia")
    now = RealClock()()
    plan = talon.save("plans", exampleRow("plans", updatedAt=now))
    log = talon.save("exerciseLogs", exampleRow("exerciseLogs", updatedAt=now))
    weighedAt = dt.datetime(2026, 10, 30, 6, 12, 33, 250000, tzinfo=dt.UTC)
    weight = talon.save("bodyWeight", exampleRow("bodyWeight", updatedAt=now, weighedAt=weighedAt))
    talon.save("dailySteps", exampleRow("dailySteps", updatedAt=now))
    food = ambrosia.save("foods", exampleRow("foods", updatedAt=now))
    for name in ("foodLogs", "mealFinishes", "water", "dietTargets", "targetChanges", "dietBackups"):
        ambrosia.save(name, exampleRow(name, updatedAt=now))
    assert run(talonSync.runRound()).status == "done"
    outcome = run(ambrosiaSync.runRound())
    assert (outcome.status, outcome.sent) == ("done", 7)
    assert run(talonSync.runRound()).status == "done"

    assert ambrosia.row("plans", plan["id"])["planJson"] == plan["planJson"]
    assert ambrosia.row("exerciseLogs", log["id"])["sets"] == log["sets"]
    assert ambrosia.row("bodyWeight", weight["id"])["weighedAt"] == weighedAt
    assert ambrosia.waiting().count == 0 and talon.waiting().count == 0
    assert "foods" not in talon.tables and len(cloudRows(cloud, "foods")) == 1
    assert cloudRows(cloud, "foods")[0]["name"] == food["name"] == "Nutella"


def testAnOlderTalonLeavesTheWeighInTimeAsItWas(cloud):
    """Talon 0.3 knows bodyWeight without weighedAt: its newer edit of a weigh-in changes the weight and keeps the
    time 0.4 stamped (an upsert changes only the columns it sends, 4e)."""
    api, token = cloud.api(), cloud.tokenFor(userA)
    weighedAt = dt.datetime(2026, 10, 30, 6, 12, tzinfo=dt.UTC)
    row = nowRow("bodyWeight", minutesAgo=2, weighedAt=weighedAt)
    run(api.upsertRows("bodyWeight", [toCloud(tablesByName["bodyWeight"], row)], token))
    talon03 = Table("bodyWeight", tuple(column for column in bodyWeight.columns if column.name != "weighedAt"),
                    bodyWeight.dayKey)
    edited = dict(row, weightKg=80.4, updatedAt=row["updatedAt"] + dt.timedelta(minutes=1))
    del edited["weighedAt"]
    run(api.upsertRows("bodyWeight", [toCloud(talon03, edited)], token))
    stored = cloudRows(cloud, "bodyWeight")[0]
    assert (stored["weightKg"], stored["weighedAt"]) == (80.4, weighedAt)


def testEveryRowAmbrosiasActionsMakeFitsTheCloud(cloud):
    """Rows from ambrosia/actions.py at the edges of what it allows (a 300-character name, USDA's lard at 902 kcal,
    a hundredth of a pack, 10 kg in one entry, a long barcode from a search) are all kept by the cloud's checks
    (cloud/003), and so are a Fineli food and an S-kaupat one (cloud/005, AM13.3, AM13.5)."""
    from ambrosia.actions import AmbrosiaActions
    from ambrosia.rules.foods import Food, Values
    from ambrosia.state import AmbrosiaState

    saved: list[tuple[str, dict]] = []

    class Capture:
        async def saveRows(self, edits):
            saved.extend(edits)
            return [row for _, row in edits]

    actions = AmbrosiaActions(Capture(), AmbrosiaState(), userA, RealClock())
    lard = Food("", "usda", "Lard", Values(902, 0, 100, 0), usdaId=171401)
    longName = Food("", "openFoodFacts", "Crunchy " * 40, Values(450.25, 7.555, 20, 60), "Brand " * 40,
                    "12345678901234567890", servingG=0.1, packG=10_000)
    day = dt.date(2026, 10, 30)
    run(actions.logFood(day, "breakfast", lard, "grams", 10_000))
    run(actions.logFood(day, "snacks", longName, "pack", 0.01))
    run(actions.logFood(day, "snacks", longName, "servings", 100_000))
    run(actions.saveLabel(Food("", "label", "Rye bread from the counter", Values(220, 7, 1.5, 41), barcode="2000000000015",
                               unit="g", servingG=45)))
    run(actions.setWater(day, 20_000))
    from ambrosia.sources.genericFoods import GenericFoods
    from ambrosia.sources.sKaupat import productFromPage
    from ambrosiaStandIn import skPage
    oil = GenericFoods().search("rapeseed oil", 1)[0]  # 884 kcal, about as much as Fineli has (887)
    run(actions.logFood(day, "dinner", oil, "grams", 10))
    rahka = productFromPage(skPage("6413300025392", "Ingman Pehmeä Mieto maitorahka 500 g laktoositon", "Ingman",
                                   {"Energia": "245 kJ / 58 kcal", "Rasvaa": "0,2 g", "Hiilihydraattia": "4 g",
                                    "Proteiinia": "10 g"}), "6413300025392")
    run(actions.logFood(day, "snacks", rahka.asFood(), "pack", 1))
    api, token = cloud.api(), cloud.tokenFor(userA)
    for tableName, row in saved:
        stamped = dict(row, updatedAt=RealClock()() - dt.timedelta(seconds=1), cloudUpdatedAt=None)
        run(api.upsertRows(tableName, [toCloud(tablesByName[tableName], stamped)], token))
    assert len(cloudRows(cloud, "foodLogs")) == 5 and len(cloudRows(cloud, "foods")) == 5
    assert {(row["source"], row["fineliId"]) for row in cloudRows(cloud, "foods")} >= {
        ("fineli", oil.fineliId), ("sKaupat", None)}
    assert 190 < max(len(row["name"]) for row in cloudRows(cloud, "foods")) <= 200  # cut, then trimmed
