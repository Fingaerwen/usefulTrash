-- Upgrade 006: a Workout meal in Ambrosia, before breakfast (apps/diet/docs/plan.md AM15.1), and when you finished
-- each meal (AM16).
-- How to run (plan 14c, UP2.1): Supabase dashboard -> SQL Editor -> New query -> paste this whole
-- file (on GitHub: "Copy raw file") -> Run. Expected last line: "upgrade 006 done".
-- It runs as one transaction: if anything fails, nothing changes. It runs only right after 005.
-- Structure only: no data, no secrets. "foodLogs" takes one more meal, workout. Every entry logged so far has one of
-- the four old meals, so the new check holds for them and none of them changes. "mealFinishes" is a new table, with
-- the same protection as every synced table. Talon 0.5 and 0.6 and Ambrosia 0.1 to 0.3 keep syncing (UP1.1): they
-- don't know the new table, so they leave it alone. An Ambrosia before 0.4 doesn't know the Workout meal, so the
-- phone gets the new Ambrosia before anything is logged under Workout in the PC view.

begin;

-- Run only on a cloud at upgrade 005: not twice, not out of order.
do $$
declare
    current integer;
begin
    if to_regclass('public."cloudInfo"') is null then
        raise exception 'Upgrade 001 has to be run first.';
    end if;
    select "schemaVersion" into current from public."cloudInfo" where "id" = 1;
    if current >= 6 then
        raise exception 'Upgrade 006 has already been run on this database.';
    end if;
    if current <> 5 then
        raise exception 'This database is at upgrade %, but 006 needs 005.', current;
    end if;
end
$$;

-- ── Food logs: the Workout meal (AM15.1) ────────────────────────────────────────────────────────

-- The check on a food log's meal, as upgrade 003 made it, with workout added.
alter table public."foodLogs" drop constraint "foodLogs_meal_check";
alter table public."foodLogs" add constraint "foodLogs_meal_check"
    check ("meal" in ('workout', 'breakfast', 'lunch', 'dinner', 'snacks'));


-- ── Finish times: when you tapped Finish meal (AM16) ───────────────────────────────────────────

-- At most one per meal a day: its id is worked out from the day and the meal, like a day's water, so the phone and
-- the PC view finishing the same meal make one row. Finishing again moves its time. Undo marks it deleted.
create table public."mealFinishes" (
    "id"             uuid primary key,
    "userId"         uuid not null references auth.users (id) on delete cascade,
    "updatedAt"      timestamptz not null,
    "deleted"        boolean not null default false,
    "cloudUpdatedAt" timestamptz not null default clock_timestamp(),
    "date"           date not null,
    "meal"           text not null check ("meal" in ('workout', 'breakfast', 'lunch', 'dinner', 'snacks')),
    "finishedAt"     timestamptz not null,
    unique ("userId", "date", "meal")
);

-- The same protection as every synced table (001: F11.1 + SY1.1, review F6).
create trigger "keepNewestEdit" before insert or update on public."mealFinishes"
    for each row execute function public."keepNewestEdit"();
create index on public."mealFinishes" ("userId", "cloudUpdatedAt", "id");
revoke all on table public."mealFinishes" from anon, authenticated;
grant select, insert, update on table public."mealFinishes" to authenticated;
alter table public."mealFinishes" enable row level security;
create policy "ownRowsSelect" on public."mealFinishes" for select to authenticated
    using ("userId" = (select auth.uid()));
create policy "ownRowsInsert" on public."mealFinishes" for insert to authenticated
    with check ("userId" = (select auth.uid()));
create policy "ownRowsUpdate" on public."mealFinishes" for update to authenticated
    using ("userId" = (select auth.uid())) with check ("userId" = (select auth.uid()));

update public."cloudInfo" set "schemaVersion" = 6 where "id" = 1;

commit;

select 'upgrade 006 done' as "result";
