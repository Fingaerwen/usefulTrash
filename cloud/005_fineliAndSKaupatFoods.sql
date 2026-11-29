-- Upgrade 005: Ambrosia's foods from Fineli and S-kaupat (apps/diet/docs/plan.md AM13.3, AM13.5).
-- How to run (plan 14c, UP2.1): Supabase dashboard -> SQL Editor -> New query -> paste this whole
-- file (on GitHub: "Copy raw file") -> Run. Expected last line: "upgrade 005 done".
-- It runs as one transaction: if anything fails, nothing changes. It runs only right after 004.
-- Structure only: no data, no secrets. "foods" takes two more sources: fineli, Finland's food composition database,
-- whose generic foods replace USDA's in Ambrosia 0.3 (a Fineli food's id comes from its Fineli number, kept in the
-- new column "fineliId"), and sKaupat, S Group's online shop, which the phone asks for a scanned barcode Open Food
-- Facts doesn't have. Foods already saved from USDA stay as they are. Talon 0.5 and 0.6 and Ambrosia 0.1 and 0.2
-- keep syncing (UP1.1): they fetch and send only the columns they know, and an upsert without "fineliId" leaves it as
-- it was.

begin;

-- Run only on a cloud at upgrade 004: not twice, not out of order.
do $$
declare
    current integer;
begin
    if to_regclass('public."cloudInfo"') is null then
        raise exception 'Upgrade 001 has to be run first.';
    end if;
    select "schemaVersion" into current from public."cloudInfo" where "id" = 1;
    if current >= 5 then
        raise exception 'Upgrade 005 has already been run on this database.';
    end if;
    if current <> 4 then
        raise exception 'This database is at upgrade %, but 005 needs 004.', current;
    end if;
end
$$;

-- ── Foods: Fineli's and S-kaupat's (AM13.3, AM13.5) ─────────────────────────────────────────────

-- The check on where a food comes from, as upgrade 003 made it, with the two new sources. Every food saved so far
-- has one of the three old ones, so the new check holds for them.
alter table public."foods" drop constraint "foods_source_check";
alter table public."foods" add constraint "foods_source_check"
    check ("source" in ('openFoodFacts', 'sKaupat', 'fineli', 'usda', 'label'));

-- Fineli's number for a Fineli food, like "usdaId" for a USDA one. Empty for every other food.
alter table public."foods" add column "fineliId" integer check ("fineliId" > 0);

update public."cloudInfo" set "schemaVersion" = 5 where "id" = 1;

commit;

select 'upgrade 005 done' as "result";
