-- Multi-menu support, part 1 (schema only; nothing in the app reads these columns yet).
-- Decision 16 in PROJECT_CONTEXT.md.
--   menus.kind        'rotation' (takes part in automatic switching, QR opens it) or
--                     'parallel' (shown next to the active menu, never replaces it)
--   menus.sort_order  position; lowest wins when rotation windows overlap
--   menus.is_default  exactly one per restaurant: the fallback when no window matches.
--                     Must be a visible rotation menu; can't be deleted.
--   menus.schedule    JSONB {version:1, windows:[{days:[0..6], start:"HH:MM", end:"HH:MM"}]}
--                     (0 = Sunday; end <= start crosses midnight). null = see decision 16.
-- Idempotent. Safe on the live DB: only adds columns/constraints/triggers and backfills.

alter table public.menus add column if not exists sort_order int not null default 0;
alter table public.menus add column if not exists kind text not null default 'rotation';
alter table public.menus add column if not exists is_default boolean not null default false;
alter table public.menus add column if not exists schedule jsonb;

alter table public.menus drop constraint if exists menus_kind_check;
alter table public.menus add constraint menus_kind_check check (kind in ('rotation', 'parallel'));

alter table public.menus drop constraint if exists menus_schedule_shape;
alter table public.menus add constraint menus_schedule_shape check (
  schedule is null
  or (
    jsonb_typeof(schedule) = 'object'
    and (schedule->>'version') = '1'
    and jsonb_typeof(schedule->'windows') = 'array'
    and jsonb_array_length(schedule->'windows') <= 28
  )
);

-- Backfill: order by the same rule that gave menus their slugs (active first, oldest first);
-- the first menu of each restaurant becomes its default (a restaurant whose menus are all
-- hidden gets none; its first visible menu will become the default).
with ranked as (
  select id,
         row_number() over (
           partition by restaurant_id
           order by is_active desc nulls last, created_at, id
         ) as rn
  from public.menus
  where restaurant_id is not null
)
update public.menus m
set sort_order = r.rn - 1,
    is_default = (r.rn = 1 and m.is_active is true)
from ranked r
where m.id = r.id
  and not exists (
    select 1 from public.menus d where d.restaurant_id = m.restaurant_id and d.is_default
  );

alter table public.menus drop constraint if exists menus_default_visible_rotation;
alter table public.menus add constraint menus_default_visible_rotation
  check (not is_default or (is_active is true and kind = 'rotation'));

create unique index if not exists menus_one_default_per_restaurant
  on public.menus (restaurant_id) where is_default;

-- Menus inserted by code that does not know about defaults (onboarding, import) become the
-- default when the restaurant has none yet.
create or replace function public.trg_menus_assign_default()
returns trigger language plpgsql as $$
begin
  if new.restaurant_id is not null
     and not new.is_default
     and new.kind = 'rotation'
     and new.is_active is true
     and not exists (select 1 from public.menus where restaurant_id = new.restaurant_id and is_default) then
    new.is_default := true;
  end if;
  return new;
end;
$$;

drop trigger if exists menus_assign_default on public.menus;
create trigger menus_assign_default
  before insert on public.menus
  for each row execute function public.trg_menus_assign_default();

-- The default menu can't be deleted while its restaurant exists. When the restaurant itself is
-- being deleted the cascade removes the menus too (the parent row is already gone by then).
create or replace function public.trg_menus_protect_default()
returns trigger language plpgsql as $$
begin
  if old.is_default and exists (select 1 from public.restaurants where id = old.restaurant_id) then
    raise exception 'cannot_delete_default_menu';
  end if;
  return old;
end;
$$;

drop trigger if exists menus_protect_default on public.menus;
create trigger menus_protect_default
  before delete on public.menus
  for each row execute function public.trg_menus_protect_default();

-- Swap the default atomically (the partial unique index allows only one at a time).
-- Errors (P0001): 'menu_not_found', 'invalid_default' (hidden or parallel menu).
create or replace function public.set_default_menu(p_restaurant_id uuid, p_menu_id uuid)
returns void language plpgsql security definer set search_path to 'public' as $$
declare
  v_kind text;
  v_active boolean;
begin
  -- Serialize swaps for one restaurant.
  perform 1 from restaurants where id = p_restaurant_id for update;
  select kind, is_active into v_kind, v_active from menus
    where id = p_menu_id and restaurant_id = p_restaurant_id;
  if not found then
    raise exception 'menu_not_found';
  end if;
  if v_kind <> 'rotation' or v_active is not true then
    raise exception 'invalid_default';
  end if;
  update menus set is_default = false
    where restaurant_id = p_restaurant_id and is_default and id <> p_menu_id;
  update menus set is_default = true where id = p_menu_id;
end;
$$;

revoke all on function public.set_default_menu(uuid, uuid) from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on function public.set_default_menu(uuid, uuid) from anon, authenticated';
  end if;
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    execute 'grant execute on function public.set_default_menu(uuid, uuid) to service_role';
  end if;
end $$;

-- Cache stamps: a change to an item / category / variant used to bump every active menu of the
-- restaurant. With several menus only the touched menu should move its stamp.
create or replace function public.trg_menu_items_bump_menu()
returns trigger language plpgsql as $$
begin
  if tg_op in ('UPDATE', 'DELETE') and old.menu_id is not null then
    update public.menus set updated_at = now()
    where id = old.menu_id and updated_at is distinct from now();
  end if;
  if tg_op in ('INSERT', 'UPDATE') and new.menu_id is not null
     and (tg_op = 'INSERT' or new.menu_id is distinct from old.menu_id) then
    update public.menus set updated_at = now()
    where id = new.menu_id and updated_at is distinct from now();
  end if;
  return coalesce(new, old);
end;
$$;

drop trigger if exists menu_items_bump_menu on public.menu_items;
create trigger menu_items_bump_menu
  after insert or update or delete on public.menu_items
  for each row execute function public.trg_menu_items_bump_menu();

create or replace function public.trg_item_variants_bump_menu()
returns trigger language plpgsql as $$
declare
  mid uuid;
begin
  select menu_id into mid from public.menu_items
  where id = coalesce(new.menu_item_id, old.menu_item_id);
  if mid is not null then
    update public.menus set updated_at = now()
    where id = mid and updated_at is distinct from now();
  end if;
  return coalesce(new, old);
end;
$$;

NOTIFY pgrst, 'reload schema';
