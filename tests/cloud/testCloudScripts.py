"""Tests for the cloud upgrade scripts in cloud/ (plan 14c), run in a throwaway local Postgres.

Each test gets a fresh database with the Supabase stand-in (supabaseStandIn.sql) and the scripts.
The container has no network at all and no password: it's reached only through `podman exec`.
Skipped when podman isn't installed.
"""

import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest

from ambrosia.tables import appSchema as dietSchema
from ambrosia.tables import appTables as dietTables
from gym.tables import appSchema, appTables as gymTables

repoRoot = Path(__file__).resolve().parents[2]
cloudScripts = sorted((repoRoot / "cloud").glob("[0-9][0-9][0-9]_*.sql"))
standInSql = (Path(__file__).parent / "supabaseStandIn.sql").read_text(encoding="utf-8")

# Official Postgres 17 image, pinned by digest so every run uses exactly the same build (17.11).
# Supabase runs Postgres 17 for new projects. The plan's release checklist compares the major version.
# The test database lives in memory (a tmpfs over the image's data folder): an image volume there would be a
# new 2 GB folder on the PC's disk every run, left behind whenever a run is killed. 115 of them once filled it.
inMemoryData = ("--mount", "type=tmpfs,destination=/var/lib/postgresql/data,tmpfs-size=8g")

postgresImage = (
    "docker.io/library/postgres@sha256:aa90e97ee862e558111d34cfb8b2c4bec768c2b039fb791341686928560263b3"
)

syncedTables = ["plans", "sessions", "exerciseLogs", "bodyWeight", "dailySteps", "backups", "exerciseWeights",
                "exerciseSteps", "deloads", "foods", "foodLogs", "mealFinishes", "water", "dietTargets", "targetChanges",
                "dietBackups"]
# Both apps' tables, each once (they share plans, exerciseLogs and bodyWeight)
appTables = tuple({table.name: table for table in (*gymTables, *dietTables)}.values())
userA = str(uuid.UUID(int=1))
userB = str(uuid.UUID(int=2))

pytestmark = pytest.mark.skipif(shutil.which("podman") is None, reason="podman isn't installed")


# --- Container and database helpers -------------------------------------------------------------

@pytest.fixture(scope="session")
def container():
    """Starts one Postgres container for the whole test run and removes it afterwards."""
    name = f"usefulTrashCloudTest{uuid.uuid4().hex[:8]}"
    subprocess.run(
        ["podman", "run", "--detach", "--rm", "--name", name, "--network", "none", *inMemoryData,
         "--env", "POSTGRES_HOST_AUTH_METHOD=trust", postgresImage],
        check=True, capture_output=True, timeout=120,
    )
    try:
        _waitUntilReady(name)
        yield name
    finally:
        subprocess.run(["podman", "rm", "--force", "--volumes", name], capture_output=True, timeout=60)


def _waitUntilReady(name: str) -> None:
    """Waits for the image's first-start setup to finish and the real server to accept queries."""
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        logs = subprocess.run(["podman", "logs", name], capture_output=True, text=True)
        if "PostgreSQL init process complete" in logs.stdout + logs.stderr:
            probe = subprocess.run(["podman", "exec", name, "psql", "-U", "postgres", "-Atc", "select 1"],
                                   capture_output=True, text=True)
            if probe.returncode == 0 and probe.stdout.strip() == "1":
                return
        time.sleep(0.5)
    raise TimeoutError("the test Postgres didn't start within 90 s")


class Database:
    """One fresh test database in the container."""

    def __init__(self, container: str, name: str):
        self.container = container
        self.name = name

    def run(self, sql: str, *, asUser: str | None = None, anonymous: bool = False) -> subprocess.CompletedProcess:
        """Runs SQL as the admin (like Supabase's SQL editor), as a signed-in user, or anonymously.

        Stops at the first error. Returns psql's result: output in unaligned rows, errors in stderr.
        """
        if asUser is not None:
            claims = json.dumps({"sub": asUser, "role": "authenticated"})
            sql = f"set role authenticated; select set_config('request.jwt.claims', '{claims}', false) \\g /dev/null\n{sql}"
        elif anonymous:
            sql = f"set role anon;\n{sql}"
        return subprocess.run(
            ["podman", "exec", "-i", self.container, "psql", "-U", "postgres", "-d", self.name,
             "-v", "ON_ERROR_STOP=1", "-X", "-q", "-At"],
            input=sql, capture_output=True, text=True, timeout=60,
        )

    def ok(self, sql: str, **who) -> list[str]:
        """Runs SQL that must succeed. Returns the output rows."""
        result = self.run(sql, **who)
        assert result.returncode == 0, result.stderr
        return [line for line in result.stdout.splitlines() if line]

    def fails(self, sql: str, expectedError: str, **who) -> None:
        """Runs SQL that must fail with an error containing expectedError."""
        result = self.run(sql, **who)
        assert result.returncode != 0, f"expected an error, got: {result.stdout}"
        assert expectedError in result.stderr, result.stderr


@pytest.fixture
def emptyDatabase(container) -> Database:
    """A fresh database with only the Supabase stand-in and two users, A and B."""
    name = f"test{uuid.uuid4().hex[:12]}"
    subprocess.run(["podman", "exec", container, "createdb", "-U", "postgres", "-T", "template0", name],
                   check=True, capture_output=True, timeout=60)
    database = Database(container, name)
    database.ok(standInSql)
    database.ok(f"insert into auth.users (id) values ('{userA}'), ('{userB}');")
    return database


@pytest.fixture
def database(emptyDatabase) -> Database:
    """A fresh database with every cloud script run on it, in order."""
    for script in cloudScripts:
        emptyDatabase.ok(script.read_text(encoding="utf-8"))
    return emptyDatabase


def newRow(table: str, userId: str = userA, updatedAt: str = "now()", **columns) -> str:
    """An INSERT for a valid row in `table`. Keyword arguments override columns (as SQL text)."""
    defaults = {
        "plans": {"importedAt": "now()", "effectiveDate": "'2026-10-12'", "startStep": "0",
                  "planJson": "'{\"name\": \"Push Pull Legs\"}'"},
        "sessions": {"date": "'2026-10-12'", "planImportId": f"'{uuid.uuid4()}'", "stepIndex": "0"},
        "exerciseLogs": {"date": "'2026-10-12'", "exerciseId": "'benchPress'"},
        "bodyWeight": {"date": "'2026-10-12'", "weightKg": "81.2"},
        "dailySteps": {"date": "'2026-10-12'", "steps": "14000"},
        "backups": {"madeAt": "now()", "fileName": "'backup.zip'", "schemaVersion": "1", "madeBy": "'phone'"},
        "exerciseWeights": {"exerciseId": "'benchPress'", "weekday": "0", "weightKg": "82.5",
                            "fromDate": "'2026-10-12'"},
        "exerciseSteps": {"exerciseId": "'benchPress'", "incrementKg": "2.5", "fromDate": "'2026-10-12'"},
        "deloads": {"startDate": "'2026-10-19'"},
        "foods": {"source": "'openFoodFacts'", "barcode": "'3017620422003'", "name": "'Nutella'", "unit": "'g'",
                  "kcal": "539", "proteinG": "6.3", "fatG": "30.9", "carbsG": "57.5"},
        "foodLogs": {"date": "'2026-10-26'", "meal": "'breakfast'", "loggedAt": "now()", "foodId": f"'{uuid.uuid4()}'",
                     "portion": "'grams'", "grams": "30", "name": "'Nutella'", "unit": "'g'", "kcal": "539",
                     "proteinG": "6.3", "fatG": "30.9", "carbsG": "57.5"},
        "water": {"date": "'2026-10-26'", "ml": "1500"},
        "mealFinishes": {"date": "'2026-12-02'", "meal": "'lunch'", "finishedAt": "now()"},
        "dietTargets": {"importedAt": "now()", "effectiveDate": "'2026-10-26'",
                        "targetsJson": "'{\"format\": \"ambrosiaTargets\"}'"},
        "targetChanges": {"checkDate": "'2026-12-06'", "fromDate": "'2026-12-06'", "targetsImportId": f"'{uuid.uuid4()}'",
                          "reason": "'bigMissLow'", "kcalChange": "250", "macro": "'carbs'", "macroChangeG": "63",
                          "blockAvgKg": "81.13", "blockWeighIns": "2", "comparedStart": "'2026-10-26'",
                          "comparedAvgKg": "81.25", "comparedWeighIns": "2"},
        "dietBackups": {"madeAt": "now()", "fileName": "'backup.zip'", "schemaVersion": "3", "madeBy": "'phone'"},
    }[table]
    values = {"id": f"'{uuid.uuid4()}'", "userId": f"'{userId}'", "updatedAt": updatedAt, **defaults, **columns}
    names = ", ".join(f'"{name}"' for name in values)
    return f'insert into public."{table}" ({names}) values ({", ".join(values.values())});'


# --- Running the scripts ------------------------------------------------------------------------

def testScriptsAreNumberedWithoutGaps():
    numbers = [int(script.name[:3]) for script in cloudScripts]
    assert numbers == list(range(1, len(numbers) + 1))


def testScriptsRunOnAFreshDatabase(emptyDatabase):
    for script in cloudScripts:
        output = emptyDatabase.ok(script.read_text(encoding="utf-8"))
        assert output[-1] == f"upgrade {script.name[:3]} done"
    latest = len(cloudScripts)
    assert emptyDatabase.ok('select "id", "schemaVersion", "minAppSchema" from public."cloudInfo";') == [
        f"1|{latest}|1"]


def testRunningAnUpgradeTwiceIsRefused(database):
    database.fails(cloudScripts[0].read_text(encoding="utf-8"), "has already been run")
    assert database.ok('select count(*) from public."cloudInfo";') == ["1"]
    database.fails(cloudScripts[1].read_text(encoding="utf-8"), "has already been run")
    database.fails(cloudScripts[2].read_text(encoding="utf-8"), "has already been run")
    database.fails(cloudScripts[3].read_text(encoding="utf-8"), "has already been run")
    database.fails(cloudScripts[4].read_text(encoding="utf-8"), "has already been run")


def testUpgrade002NeedsUpgrade001First(emptyDatabase):
    emptyDatabase.fails(cloudScripts[1].read_text(encoding="utf-8"), "Upgrade 001 has to be run first")


def testUpgrade003RunsOnlyRightAfter002(emptyDatabase):
    emptyDatabase.fails(cloudScripts[2].read_text(encoding="utf-8"), "Upgrade 001 has to be run first")
    emptyDatabase.ok(cloudScripts[0].read_text(encoding="utf-8"))
    emptyDatabase.fails(cloudScripts[2].read_text(encoding="utf-8"), "003 needs 002")
    assert emptyDatabase.ok("""select to_regclass('public."foods"') is null;""") == ["t"]  # nothing changed


def testUpgrade004RunsOnlyRightAfter003(emptyDatabase):
    """AM12.4: it only raises the number, and only on a cloud at 003."""
    for script in cloudScripts[:2]:
        emptyDatabase.ok(script.read_text(encoding="utf-8"))
    emptyDatabase.fails(cloudScripts[3].read_text(encoding="utf-8"), "004 needs 003")
    assert emptyDatabase.ok('select "schemaVersion" from public."cloudInfo";') == ["2"]  # nothing changed
    emptyDatabase.ok(cloudScripts[2].read_text(encoding="utf-8"))
    assert emptyDatabase.ok(cloudScripts[3].read_text(encoding="utf-8"))[-1] == "upgrade 004 done"
    assert emptyDatabase.ok('select "schemaVersion", "minAppSchema" from public."cloudInfo";') == ["4|1"]


def testUpgrade005RunsOnlyRightAfter004(emptyDatabase):
    """AM13.3, AM13.5: Fineli's and S-kaupat's foods, only on a cloud at 004."""
    for script in cloudScripts[:3]:
        emptyDatabase.ok(script.read_text(encoding="utf-8"))
    emptyDatabase.fails(cloudScripts[4].read_text(encoding="utf-8"), "005 needs 004")
    assert emptyDatabase.ok('select "schemaVersion" from public."cloudInfo";') == ["3"]  # nothing changed
    emptyDatabase.ok(cloudScripts[3].read_text(encoding="utf-8"))
    assert emptyDatabase.ok(cloudScripts[4].read_text(encoding="utf-8"))[-1] == "upgrade 005 done"
    assert emptyDatabase.ok('select "schemaVersion", "minAppSchema" from public."cloudInfo";') == ["5|1"]


def testFoodsSavedBefore005StayAsTheyWere(emptyDatabase):
    """A USDA food and a typed label saved before 005 keep their place (no new edit stamp) and get no Fineli number.
    The new check holds for them, so the upgrade runs on a cloud with foods in it."""
    for script in cloudScripts[:4]:
        emptyDatabase.ok(script.read_text(encoding="utf-8"))
    usda, label = str(uuid.uuid4()), str(uuid.uuid4())
    emptyDatabase.ok(newRow("foods", id=f"'{usda}'", source="'usda'", barcode="null", usdaId="171401",
                            name="'Lard'", kcal="902", proteinG="0", fatG="100", carbsG="0"), asUser=userA)
    emptyDatabase.ok(newRow("foods", id=f"'{label}'", source="'label'", barcode="'2000000000015'"), asUser=userA)
    before = emptyDatabase.ok('select "id", "cloudUpdatedAt", "source", "kcal" from public."foods" order by "id";')
    assert emptyDatabase.ok(cloudScripts[4].read_text(encoding="utf-8"))[-1] == "upgrade 005 done"
    assert emptyDatabase.ok('select "id", "cloudUpdatedAt", "source", "kcal" from public."foods" order by "id";') == before
    assert emptyDatabase.ok('select count(*) from public."foods" where "fineliId" is null;') == ["2"]


def testFinelisAndSKaupatsFoodsAreKept(database):
    database.ok(newRow("foods", source="'fineli'", barcode="null", fineliId="858", name="'Egg without shell'",
                       kcal="140.6", proteinG="12.42", fatG="9.83", carbsG="0.43"), asUser=userA)
    database.ok(newRow("foods", source="'sKaupat'", barcode="'6413300025392'", name="'Pehmeä Mieto maitorahka'",
                       brand="'Ingman'", kcal="58", proteinG="10", fatG="0.2", carbsG="4", packG="500"), asUser=userA)
    assert database.ok('select "source", "fineliId" from public."foods" order by "source";') == [
        "fineli|858", "sKaupat|"]


def testUpgrade006RunsOnlyRightAfter005(emptyDatabase):
    """AM15.1: the Workout meal, only on a cloud at 005."""
    for script in cloudScripts[:4]:
        emptyDatabase.ok(script.read_text(encoding="utf-8"))
    emptyDatabase.fails(cloudScripts[5].read_text(encoding="utf-8"), "006 needs 005")
    assert emptyDatabase.ok('select "schemaVersion" from public."cloudInfo";') == ["4"]  # nothing changed
    emptyDatabase.ok(cloudScripts[4].read_text(encoding="utf-8"))
    assert emptyDatabase.ok(cloudScripts[5].read_text(encoding="utf-8"))[-1] == "upgrade 006 done"
    assert emptyDatabase.ok('select "schemaVersion", "minAppSchema" from public."cloudInfo";') == ["6|1"]


def testFoodLogsFromBefore006StayAsTheyWere(emptyDatabase):
    """Every meal logged before 006 keeps its place (no new edit stamp), so the upgrade runs on a cloud with food in
    it, and a Workout entry is refused until it's in."""
    for script in cloudScripts[:5]:
        emptyDatabase.ok(script.read_text(encoding="utf-8"))
    for meal in ("breakfast", "lunch", "dinner", "snacks"):
        emptyDatabase.ok(newRow("foodLogs", meal=f"'{meal}'"), asUser=userA)
    emptyDatabase.fails(newRow("foodLogs", meal="'workout'"), "violates check constraint", asUser=userA)
    before = emptyDatabase.ok('select "id", "cloudUpdatedAt", "meal" from public."foodLogs" order by "id";')
    assert emptyDatabase.ok(cloudScripts[5].read_text(encoding="utf-8"))[-1] == "upgrade 006 done"
    assert emptyDatabase.ok('select "id", "cloudUpdatedAt", "meal" from public."foodLogs" order by "id";') == before


def testAWorkoutEntryIsKept(database):
    """AM15.1: food logged under Workout, before breakfast."""
    database.ok(newRow("foodLogs", meal="'workout'"), asUser=userA)
    assert database.ok('select "meal" from public."foodLogs";') == ["workout"]


def testAnOlderAmbrosiaSavingAFoodLeavesItsFineliNumberAlone(database):
    """Upgrade 005 (AM13.3): Ambrosia 0.2 knows no "fineliId", and its upsert changes only the columns it sends, so
    a Fineli food it saves again keeps its number."""
    rowId = str(uuid.uuid4())
    database.ok(f'insert into public."foods" ("id", "userId", "updatedAt", "source", "fineliId", "name", "unit", '
                f'"kcal", "proteinG", "fatG", "carbsG") values (\'{rowId}\', \'{userA}\', '
                f"'2026-11-01 08:00:00+00', 'fineli', 858, 'Egg without shell', 'g', 140.6, 12.42, 9.83, 0.43);",
                asUser=userA)
    database.ok(f'insert into public."foods" ("id", "userId", "updatedAt", "source", "name", "unit", "kcal", '
                f'"proteinG", "fatG", "carbsG") values (\'{rowId}\', \'{userA}\', \'2026-11-01 08:05:00+00\', '
                f"'fineli', 'Egg without shell', 'g', 140.6, 12.42, 9.83, 0.43) "
                f'on conflict ("id") do update set "updatedAt" = excluded."updatedAt", "name" = excluded."name";',
                asUser=userA)
    assert database.ok(f'select "fineliId" from public."foods" where "id" = \'{rowId}\';') == ["858"]


def testAnOlderTalonTypingStepsLeavesHealthConnectsCaloriesAlone(database):
    """Upgrade 004 (HC1.1): Talon 0.5 knows only the date and the steps, and its upsert changes only those, so a
    day's calories from Health Connect stay as they were until the next read replaces the steps again."""
    rowId = str(uuid.uuid4())
    database.ok(f'insert into public."dailySteps" ("id", "userId", "updatedAt", "date", "steps", "totalKcal", '
                f'"healthReadAt") values (\'{rowId}\', \'{userA}\', \'2026-11-01 21:00:00+00\', '
                f"'2026-11-01', 9500, 2310, '2026-11-01 21:00:00+00');", asUser=userA)
    database.ok(f'insert into public."dailySteps" ("id", "userId", "updatedAt", "date", "steps") '
                f"values ('{rowId}', '{userA}', '2026-11-01 21:05:00+00', '2026-11-01', 10000) "
                f'on conflict ("id") do update set "updatedAt" = excluded."updatedAt", "steps" = excluded."steps";',
                asUser=userA)
    assert database.ok(f'select "steps", "totalKcal", "healthReadAt" is not null '
                       f'from public."dailySteps" where "id" = \'{rowId}\';') == ["10000|2310|t"]
    database.ok(newRow("dailySteps", date="'2026-11-02'", totalKcal="30000"), asUser=userA)
    database.fails(newRow("dailySteps", date="'2026-11-03'", activeKcal="400"), '"activeKcal"', asUser=userA)  # HC1.5


def testTheUpgradesLetOlderAppsKeepSyncing(database):
    """They only add (UP1.1), so minAppSchema stays 1: Talon 0.3 (schema 2) keeps syncing after 003."""
    assert database.ok('select "schemaVersion", "minAppSchema" from public."cloudInfo";') == [
        f"{len(cloudScripts)}|1"]


def testAWeighInFromBefore003KeepsItsPlaceAndGetsNoTime(emptyDatabase):
    """Upgrade 003 on a cloud holding Talon's weigh-ins: they stay as they were, with no time (AM6.3)."""
    for script in cloudScripts[:2]:
        emptyDatabase.ok(script.read_text(encoding="utf-8"))
    rowId = str(uuid.uuid4())
    emptyDatabase.ok(newRow("bodyWeight", id=f"'{rowId}'"), asUser=userA)
    before = emptyDatabase.ok(f'select "cloudUpdatedAt", "weightKg" from public."bodyWeight" where "id" = \'{rowId}\';')
    emptyDatabase.ok(cloudScripts[2].read_text(encoding="utf-8"))
    assert emptyDatabase.ok(f'select "cloudUpdatedAt", "weightKg", "weighedAt" is null from public."bodyWeight" '
                            f'where "id" = \'{rowId}\';') == [before[0] + "|t"]


def testAFailedUpgradeChangesNothing(emptyDatabase):
    """Something in the way halfway through: the whole upgrade is rolled back, even the drop."""
    emptyDatabase.ok('create table public."phase0Notes" ("id" uuid); create table public."sessions" ("id" uuid);')
    emptyDatabase.fails(cloudScripts[0].read_text(encoding="utf-8"), 'relation "sessions" already exists')
    assert emptyDatabase.ok("""select to_regclass('public."cloudInfo"') is null,
                                      to_regclass('public."phase0Notes"') is not null;""") == ["t|t"]


def testPhase0TableIsRemoved(emptyDatabase):
    emptyDatabase.ok('create table public."phase0Notes" ("id" uuid);')
    emptyDatabase.ok(cloudScripts[0].read_text(encoding="utf-8"))
    assert emptyDatabase.ok("""select to_regclass('public."phase0Notes"') is null;""") == ["t"]


# --- Who can do what ------------------------------------------------------------------------------

@pytest.mark.parametrize("table", syncedTables + ["cloudInfo"])
def testAnonymousVisitorsGetNothing(database, table):
    database.fails(f'select * from public."{table}";', "permission denied", anonymous=True)


def testAnonymousVisitorsCanOnlyPing(database):
    assert database.ok("select public.ping();", anonymous=True) == ["ok"]
    database.fails('select public."keepNewestEdit"();', "permission denied", anonymous=True)


@pytest.mark.parametrize("table", syncedTables)
def testSignedInUsersReachOnlyTheirOwnRows(database, table):
    database.ok(newRow(table, userId=userA), asUser=userA)
    assert database.ok(f'select count(*) from public."{table}";', asUser=userA) == ["1"]
    assert database.ok(f'select count(*) from public."{table}";', asUser=userB) == ["0"]
    database.ok(f'update public."{table}" set "updatedAt" = now(), "deleted" = true;', asUser=userB)
    assert database.ok(f'select count(*) from public."{table}" where "deleted";') == ["0"]


@pytest.mark.parametrize("table", syncedTables)
def testNobodyCanWriteRowsForSomeoneElse(database, table):
    database.fails(newRow(table, userId=userB), "row-level security", asUser=userA)
    database.ok(newRow(table, userId=userA), asUser=userA)
    database.fails(f'update public."{table}" set "userId" = \'{userB}\', "updatedAt" = now() + interval \'1 second\';',
                   "row-level security", asUser=userA)


@pytest.mark.parametrize("table", syncedTables)
def testRowsCanNeverBeRemoved(database, table):
    database.ok(newRow(table, userId=userA), asUser=userA)
    database.fails(f'delete from public."{table}";', "permission denied", asUser=userA)


def testSignedInAppsCanReadTheCloudVersionButNotChangeIt(database):
    assert database.ok('select "schemaVersion" from public."cloudInfo";', asUser=userA) == [str(len(cloudScripts))]
    database.fails('update public."cloudInfo" set "minAppSchema" = 99;', "permission denied", asUser=userA)


# --- The newest edit wins (F11.1 + SY1.1) ---------------------------------------------------------

def upsertWeight(rowId: str, updatedAt: str, weightKg: str) -> str:
    """The same "insert, or update if it exists" that sync sends (PostgREST's merge-duplicates)."""
    return (f'insert into public."bodyWeight" ("id", "userId", "updatedAt", "date", "weightKg") '
            f"values ('{rowId}', '{userA}', {updatedAt}, '2026-10-12', {weightKg}) "
            f'on conflict ("id") do update set "updatedAt" = excluded."updatedAt", "weightKg" = excluded."weightKg";')


def storedWeight(database: Database, rowId: str) -> str:
    return database.ok(f'select "weightKg" from public."bodyWeight" where "id" = \'{rowId}\';')[0]


def testOnlyANewerEditReplacesTheStoredOne(database):
    # Fixed times: each call is its own session, so now() would differ between calls.
    rowId = str(uuid.uuid4())
    database.ok(upsertWeight(rowId, "'2026-10-12 08:00:00+00'", "81.20"), asUser=userA)
    database.ok(upsertWeight(rowId, "'2026-10-12 07:00:00+00'", "90.00"), asUser=userA)  # older: ignored
    assert storedWeight(database, rowId) == "81.20"
    database.ok(upsertWeight(rowId, "'2026-10-12 08:00:00+00'", "90.00"), asUser=userA)  # same time: ignored
    assert storedWeight(database, rowId) == "81.20"
    database.ok(upsertWeight(rowId, "'2026-10-12 09:00:00+00'", "80.90"), asUser=userA)  # newer: wins
    assert storedWeight(database, rowId) == "80.90"


def testAChangeFromAClockFarAheadIsRefused(database):
    database.fails(upsertWeight(str(uuid.uuid4()), "now() + interval '6 minutes'", "81.2"), "futureEdit",
                   asUser=userA)
    database.ok(upsertWeight(str(uuid.uuid4()), "now() + interval '4 minutes'", "81.2"), asUser=userA)


def testTheCloudStampsCloudUpdatedAtItself(database):
    rowId = str(uuid.uuid4())
    database.ok(newRow("bodyWeight", id=f"'{rowId}'", cloudUpdatedAt="'2000-01-01'"), asUser=userA)
    stamp = f'select "cloudUpdatedAt" from public."bodyWeight" where "id" = \'{rowId}\';'
    first = database.ok(stamp)[0]
    assert first > "2026"
    database.ok(upsertWeight(rowId, "now() - interval '1 day'", "70"), asUser=userA)  # older: ignored
    assert database.ok(stamp)[0] == first
    database.ok(upsertWeight(rowId, "now() + interval '1 second'", "70"), asUser=userA)  # newer: re-stamped
    assert database.ok(stamp)[0] > first


def testARowsIdNeverChanges(database):
    rowId = str(uuid.uuid4())
    database.ok(newRow("bodyWeight", id=f"'{rowId}'"), asUser=userA)
    database.fails(f'update public."bodyWeight" set "id" = \'{uuid.uuid4()}\', "updatedAt" = now() + interval \'1 second\';',
                   "idChange", asUser=userA)


@pytest.mark.parametrize(("table", "sameDayColumns"), [
    ("sessions", {}),
    ("exerciseLogs", {"exerciseId": "'benchPress'"}),
    ("bodyWeight", {}),
    ("dailySteps", {}),
    ("water", {}),
    ("targetChanges", {}),  # one change per check Sunday (4e)
    ("mealFinishes", {}),  # one finish per meal a day (AM16.4)
])
def testOneRowPerDay(database, table, sameDayColumns):
    """DT1.1 / DT2.1 / CA1.1, and Ambrosia's water and changes: a second row for the same day (with a different id)
    is refused."""
    database.ok(newRow(table, **sameDayColumns), asUser=userA)
    database.fails(newRow(table, **sameDayColumns), "duplicate key", asUser=userA)
    database.ok(newRow(table, userId=userB, **sameDayColumns), asUser=userB)  # another user's same day is fine


@pytest.mark.parametrize("table", ["exerciseWeights", "exerciseSteps"])
def testEveryChangeSetInTheAppIsItsOwnRow(database, table):
    """WD2.1: setting a weight or a step again adds a row, so the earlier change is kept."""
    database.ok(newRow(table), asUser=userA)
    database.ok(newRow(table), asUser=userA)


def testTwoExercisesOnTheSameDayAreFine(database):
    database.ok(newRow("exerciseLogs", exerciseId="'benchPress'"), asUser=userA)
    database.ok(newRow("exerciseLogs", exerciseId="'dips'"), asUser=userA)


def testEveryMealOfADayCanBeFinished(database):
    """AM16.4: one finish per meal a day, so the day's five meals each have their own."""
    for meal in ("workout", "breakfast", "lunch", "dinner", "snacks"):
        database.ok(newRow("mealFinishes", meal=f"'{meal}'"), asUser=userA)
    assert database.ok('select count(*) from public."mealFinishes";') == ["5"]


# --- Every table has the same protection (so none was forgotten) -------------------------------

@pytest.mark.parametrize("table", syncedTables)
def testEverySyncedTableIsFullyProtected(database, table):
    rows = database.ok(f"""
        select c.relrowsecurity,
               exists (select from pg_trigger t where t.tgrelid = c.oid and t.tgname = 'keepNewestEdit'),
               (select string_agg(p.polcmd::text, '' order by p.polcmd::text) from pg_policy p where p.polrelid = c.oid),
               has_table_privilege('anon', c.oid, 'select, insert, update, delete, truncate, references, trigger'),
               has_table_privilege('authenticated', c.oid, 'delete, truncate, references, trigger'),
               has_table_privilege('authenticated', c.oid, 'select'),
               has_table_privilege('authenticated', c.oid, 'insert'),
               has_table_privilege('authenticated', c.oid, 'update')
        from pg_class c where c.oid = 'public."{table}"'::regclass;""")
    # RLS on, trigger present, policies for select (r), insert (a) and update (w) only, anon nothing,
    # signed-in users no delete/truncate/references/trigger, but select, insert and update.
    assert rows == ["t|t|arw|f|f|t|t|t"]


@pytest.mark.parametrize("table", syncedTables)
def testEverySyncedTableHasTheCommonColumns(database, table):
    rows = database.ok(f"""
        select string_agg(column_name || ':' || data_type, ',' order by ordinal_position)
        from information_schema.columns
        where table_schema = 'public' and table_name = '{table}' and ordinal_position <= 5;""")
    assert rows == ["id:uuid,userId:uuid,updatedAt:timestamp with time zone,deleted:boolean,"
                    "cloudUpdatedAt:timestamp with time zone"]


# --- The apps' table definitions match the cloud (plan 14) --------------------------------------

@pytest.mark.parametrize("table", appTables, ids=lambda table: table.name)
def testAppTablesMatchTheCloud(database, table):
    """gym/tables.py, ambrosia/tables.py and usefulShared/tables.py list every column with the cloud's own type,
    in order."""
    rows = database.ok(f"""
        select a.attname || '|' || format_type(a.atttypid, a.atttypmod) || '|' || a.attnotnull
        from pg_attribute a
        where a.attrelid = 'public."{table.name}"'::regclass and a.attnum > 0 and not a.attisdropped
        order by a.attnum;""")
    assert rows == [f"{column.name}|{column.cloudType}|{str(column.required).lower()}" for column in table.columns]


def testEveryCloudTableIsDefinedInTheApp(database):
    rows = database.ok("select tablename from pg_tables where schemaname = 'public' order by tablename;")
    assert rows == sorted([table.name for table in appTables] + ["cloudInfo"])
    assert sorted(syncedTables) == sorted(table.name for table in appTables)


def testTheAppsAreBuiltForTheLatestUpgrade(database):
    """Raising appSchema with each new cloud script can't be forgotten (version check, 14b)."""
    assert database.ok('select "schemaVersion" from public."cloudInfo";') == [str(appSchema)]
    assert appSchema == dietSchema == len(cloudScripts)


# --- Ambrosia's checks (cloud/003) --------------------------------------------------------------

@pytest.mark.parametrize(("table", "columns"), [
    ("foods", {"source": "'shop'"}),
    ("foods", {"source": "'Fineli'"}),
    ("foods", {"fineliId": "0"}),  # upgrade 005's Fineli number (AM13.3)
    ("foods", {"unit": "'kg'"}),
    ("foods", {"barcode": "'30176x0422003'"}),
    ("foods", {"name": "''"}),
    ("foods", {"kcal": "951"}),
    ("foods", {"proteinG": "100.01"}),
    ("foods", {"servingG": "0"}),
    ("foodLogs", {"meal": "'brunch'"}),
    ("foodLogs", {"portion": "'handful'"}),
    ("foodLogs", {"grams": "0"}),
    ("foodLogs", {"grams": "10000.1"}),
    ("foodLogs", {"portionCount": "0"}),
    ("water", {"ml": "20001"}),
    ("dietTargets", {"targetsJson": "'[1, 2]'"}),
    ("targetChanges", {"reason": "'feeling'"}),
    ("targetChanges", {"kcalChange": "0"}),
    ("targetChanges", {"macro": "'protein'"}),
    ("targetChanges", {"blockWeighIns": "0"}),
    ("dietBackups", {"madeBy": "'tablet'"}),
    ("mealFinishes", {"meal": "'brunch'"}),  # upgrade 006's finish times take the five meals only (AM16)
    ("dailySteps", {"totalKcal": "-1"}),  # upgrade 004's calories from Health Connect (HC1.1)
    ("dailySteps", {"totalKcal": "30001"}),
])
def testAmbrosiasTablesRefuseWhatTheAppNeverMakes(database, table, columns):
    database.fails(newRow(table, **columns), "violates check constraint", asUser=userA)


def testAmbrosiasRowsAtTheirLimitsAreKept(database):
    """The largest and smallest values the app makes (ambrosia/actions.py) fit the columns."""
    database.ok(newRow("foods", name=f"'{'n' * 200}'", brand=f"'{'b' * 200}'", barcode="'12345678901234567890'",
                       kcal="950", proteinG="100", fatG="0", carbsG="0", servingG="0.1", packG="10000"), asUser=userA)
    database.ok(newRow("foodLogs", portion="'servings'", portionCount="100000", grams="10000", kcal="0"), asUser=userA)
    database.ok(newRow("foodLogs", portion="'pack'", portionCount="0.01", grams="0.1"), asUser=userA)
    database.ok(newRow("targetChanges", kcalChange="-1000", macroChangeG="-250", rateKgPerWeek="-499.99",
                       blockWeighIns="14"), asUser=userA)



# --- Restoring a backup (F13.1): tools/restoreBackup.py on a throwaway copy, never live data ------

def backupOfEveryTable(updatedAt=None):
    """A backup holding a row of every table, as the phone writes it, plus a deleted row and awkward text."""
    import datetime as dt

    from usefulTestKit import exampleRow

    from usefulShared.backup.backupFile import makeBackupZip
    moment = updatedAt or dt.datetime(2026, 10, 12, 17, 0, 0, 123456, tzinfo=dt.UTC)
    rows = {table.name: [exampleRow(table.name, userId=userA, updatedAt=moment)] for table in gymTables}
    rows["plans"][0]["planJson"] = {"name": "Tom's \"plan\"", "week": [1, 2]}
    rows["dailySteps"].append(exampleRow("dailySteps", userId=userA, updatedAt=moment, date=dt.date(2026, 10, 13),
                                         steps=9500, deleted=True))
    return rows, makeBackupZip(rows, gymTables, appSchema, moment, "phone")


def testARestoreFillsAnEmptyCloudExactly(database):
    import restoreBackup
    rows, content = backupOfEveryTable()
    total = sum(len(tableRows) for tableRows in rows.values())
    assert database.ok(restoreBackup.restoreSql(content))[-1] == f"done: {total} rows from the backup"
    for name, tableRows in rows.items():
        assert database.ok(f'select count(*) from public."{name}";') == [str(len(tableRows))], name
    assert database.ok("""select "planJson"->>'name' from public."plans";""") == ['Tom\'s "plan"']
    assert database.ok("""select "deleted", "steps" from public."dailySteps" order by "date";""") == [
        "f|14000", "t|9500"]
    assert database.ok("""select "sets"::text, "updatedAt" = '2026-10-12 17:00:00.123456+00' from public."exerciseLogs";""") == [
        '[{"reps": 9, "weightKg": 82.5}]|t']  # the edit time is the backup's, not the restore's


def testARestoreKeepsNewerEditsUnlessTheBackupWins(database):
    import restoreBackup
    rows, content = backupOfEveryTable()
    weight = rows["bodyWeight"][0]
    database.ok(f"""insert into public."bodyWeight" ("id", "userId", "updatedAt", "deleted", "date", "weightKg")
                    values ('{weight["id"]}', '{userA}', now(), false, '2026-10-16', 79.9);""")
    database.ok(restoreBackup.restoreSql(content))
    assert database.ok('select "weightKg" from public."bodyWeight";') == ["79.90"]  # the newer edit stays
    database.ok(restoreBackup.restoreSql(content, backupWins=True))
    assert database.ok('select "weightKg" from public."bodyWeight";') == ["81.20"]  # the backup's


def testAnAmbrosiaBackupRestoresIntoItsTables(database):
    """AM5.6: Ambrosia's backup holds its own seven tables, and they come back exactly, JSON and decimals included."""
    import datetime as dt

    import restoreBackup
    from usefulTestKit import exampleRow

    from ambrosia.tables import dietTables
    from usefulShared.backup.backupFile import makeBackupZip
    moment = dt.datetime(2026, 10, 26, 17, 0, 0, 123456, tzinfo=dt.UTC)  # in the past: the cloud refuses the future
    rows = {table.name: [exampleRow(table.name, userId=userA, updatedAt=moment)] for table in dietTables}
    content = makeBackupZip(rows, dietTables, dietSchema, moment, "phone", appName="Ambrosia")
    assert database.ok(restoreBackup.restoreSql(content))[-1] == "done: 7 rows from the backup"
    assert database.ok("""select "targetsJson"->>'name', "effectiveDate" from public."dietTargets";""") == [
        "Bulk from 26 Oct|2026-10-26"]
    assert database.ok('select "proteinG", "portionCount", "grams" from public."foodLogs";') == ["6.30|2.00|30.0"]
    assert database.ok('select count(*) from public."bodyWeight";') == ["0"]  # Talon's backup has those


def testARestoreWaitsForTheCloudUpgradeItNeeds(emptyDatabase):
    import restoreBackup
    emptyDatabase.ok(cloudScripts[0].read_text(encoding="utf-8"))  # the cloud is still at upgrade 001
    _, content = backupOfEveryTable()
    emptyDatabase.fails(restoreBackup.restoreSql(content), f"run cloud upgrade {appSchema:03d} first")
