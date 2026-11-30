"""The phone database's numbered steps (plan 14c): step N brings the phone's database to schema N,
matching cloud upgrade N (a step can be empty if that upgrade changed only the cloud).

Frozen once released: a later change is a new step, never an edit to an old one, because phones that
already ran a step never run it again. A test checks that running every step builds exactly the
tables in gym/tables.py, and that there's one step per cloud upgrade.

How values are kept (usefulShared.tables): UUIDs, text, dates, moments and JSON as text. Whole numbers
and booleans as integers. Decimals as real numbers. The cloud's stamp may be empty on the phone.
SQLite lets a text primary key be empty unless it says "not null", so every id does.
"""

phoneSteps: tuple[tuple[str, ...], ...] = (
    # Step 1 (cloud 001): the six synced tables, and the phone-only outbox, syncState and meta.
    (
        """create table "plans" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "importedAt" text not null, "effectiveDate" text not null, "startStep" integer not null,
            "planJson" text not null, "archived" integer not null)""",
        """create table "sessions" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "date" text not null, "planImportId" text not null, "stepIndex" integer not null,
            "finishedAt" text)""",
        """create table "exerciseLogs" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "date" text not null, "exerciseId" text not null, "targetReps" integer, "targetWeightKg" real,
            "sets" text not null, "minutes" integer, "skipped" integer not null,
            "declinedSuggestion" integer not null)""",
        """create table "bodyWeight" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "date" text not null, "weightKg" real not null)""",
        """create table "dailySteps" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "date" text not null, "steps" integer not null)""",
        """create table "backups" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "madeAt" text not null, "fileName" text not null, "driveFileId" text, "sizeBytes" integer,
            "schemaVersion" integer not null, "madeBy" text not null)""",
        # Changes waiting to be sent: one entry per row, holding the edit time of its newest unsent
        # edit. queuedAt stays the time of the oldest unsent edit (the 3-day banner, G9.2b).
        # refusedReason: the cloud refused it. It's not sent again until it's edited or retried.
        """create table "outbox" (
            "tableName" text not null, "rowId" text not null, "updatedAt" text not null,
            "queuedAt" text not null, "refusedReason" text,
            primary key ("tableName", "rowId"))""",
        # How far fetching has got in each table: the newest cloud stamp seen (14b).
        """create table "syncState" ("tableName" text not null primary key, "cloudUpdatedAt" text not null)""",
        # Small facts about this database, such as whose data it holds.
        """create table "meta" ("key" text not null primary key, "value" text not null)""",
    ),
    # Step 2 (cloud 002): weights and weight steps set in the app, deloads started by hand (WD2.1, WD2.4).
    (
        """create table "exerciseWeights" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "exerciseId" text not null, "weekday" integer not null, "weightKg" real not null,
            "fromDate" text not null)""",
        """create table "exerciseSteps" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "exerciseId" text not null, "incrementKg" real not null, "fromDate" text not null)""",
        """create table "deloads" (
            "id" text not null primary key, "userId" text not null, "updatedAt" text not null,
            "deleted" integer not null, "cloudUpdatedAt" text,
            "startDate" text not null)""",
    ),
    # Step 3 (cloud 003): the time you saved today's weigh-in (AM6.3). Ambrosia's tables are its own app's.
    (
        """alter table "bodyWeight" add column "weighedAt" text""",
    ),
    # Step 4 (cloud 004): the total calories Talon reads from Health Connect with each day's steps, and when (HC1.1).
    (
        """alter table "dailySteps" add column "totalKcal" integer""",
        """alter table "dailySteps" add column "healthReadAt" text""",
    ),
    # Step 5 (cloud 005): nothing Talon keeps. Ambrosia's foods take Fineli's and S-kaupat's foods (its AM13.3, AM13.5).
    (),
    # Step 6 (cloud 006): nothing Talon keeps. Ambrosia's food logs take a Workout meal (its AM15.1).
    (),
)
