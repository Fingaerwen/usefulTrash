-- Upgrade 006: a Workout meal in Ambrosia, before breakfast (apps/diet/docs/plan.md AM15.1).
-- How to run (plan 14c, UP2.1): Supabase dashboard -> SQL Editor -> New query -> paste this whole
-- file (on GitHub: "Copy raw file") -> Run. Expected last line: "upgrade 006 done".
-- It runs as one transaction: if anything fails, nothing changes. It runs only right after 005.
-- Structure only: no data, no secrets. "foodLogs" takes one more meal, workout. Every entry logged so far has one of
-- the four old meals, so the new check holds for them and none of them changes. Talon 0.5 and 0.6 and Ambrosia 0.1
-- to 0.3 keep syncing (UP1.1). An Ambrosia before 0.4 doesn't know the Workout meal, so the phone gets the new
-- Ambrosia before anything is logged under Workout in the PC view.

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

update public."cloudInfo" set "schemaVersion" = 6 where "id" = 1;

commit;

select 'upgrade 006 done' as "result";
