-- Menu version triggers: any change to data shown on the diner menu moves a version stamp,
-- so the backend can cache the menu and re-check it with one cheap query.
--   * restaurants.updated_at and menus.updated_at are set on every UPDATE of their row.
--   * changes to categories, menu_items, item_variants and upsell_rules bump the
--     updated_at of the restaurant's active menus (modifier tables already do, see
--     20260528120000_modifier_tables.sql).
-- Idempotent. Safe to run on the live DB: it adds triggers, it does not change data.

-- Only write when the stamp would change, so a bulk statement (menu import) updates
-- each menu once per transaction instead of once per row.
create or replace function public.bump_active_menus_updated_at(p_restaurant_id uuid)
returns void language plpgsql as $$
begin
  update public.menus set updated_at = now()
  where restaurant_id = p_restaurant_id
    and is_active = true
    and updated_at is distinct from now();
end;
$$;

create or replace function public.trg_set_updated_at()
returns trigger language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists restaurants_set_updated_at on public.restaurants;
create trigger restaurants_set_updated_at
  before update on public.restaurants
  for each row execute function public.trg_set_updated_at();

drop trigger if exists menus_set_updated_at on public.menus;
create trigger menus_set_updated_at
  before update on public.menus
  for each row execute function public.trg_set_updated_at();

-- Rows that carry restaurant_id (menu_items, upsell_rules).
create or replace function public.trg_bump_menu_by_restaurant()
returns trigger language plpgsql as $$
begin
  if tg_op in ('UPDATE', 'DELETE') and old.restaurant_id is not null then
    perform public.bump_active_menus_updated_at(old.restaurant_id);
  end if;
  if tg_op in ('INSERT', 'UPDATE') and new.restaurant_id is not null
     and (tg_op = 'INSERT' or new.restaurant_id is distinct from old.restaurant_id) then
    perform public.bump_active_menus_updated_at(new.restaurant_id);
  end if;
  return coalesce(new, old);
end;
$$;

-- categories carry menu_id.
create or replace function public.trg_categories_bump_menu()
returns trigger language plpgsql as $$
declare
  mid uuid := coalesce(new.menu_id, old.menu_id);
begin
  update public.menus set updated_at = now()
  where id = mid and updated_at is distinct from now();
  if tg_op = 'UPDATE' and old.menu_id is distinct from new.menu_id then
    update public.menus set updated_at = now()
    where id = old.menu_id and updated_at is distinct from now();
  end if;
  return coalesce(new, old);
end;
$$;

-- item_variants carry menu_item_id.
create or replace function public.trg_item_variants_bump_menu()
returns trigger language plpgsql as $$
declare
  rid uuid;
begin
  select restaurant_id into rid from public.menu_items
  where id = coalesce(new.menu_item_id, old.menu_item_id);
  if rid is not null then
    perform public.bump_active_menus_updated_at(rid);
  end if;
  return coalesce(new, old);
end;
$$;

drop trigger if exists menu_items_bump_menu on public.menu_items;
create trigger menu_items_bump_menu
  after insert or update or delete on public.menu_items
  for each row execute function public.trg_bump_menu_by_restaurant();

drop trigger if exists upsell_rules_bump_menu on public.upsell_rules;
create trigger upsell_rules_bump_menu
  after insert or update or delete on public.upsell_rules
  for each row execute function public.trg_bump_menu_by_restaurant();

drop trigger if exists categories_bump_menu on public.categories;
create trigger categories_bump_menu
  after insert or update or delete on public.categories
  for each row execute function public.trg_categories_bump_menu();

drop trigger if exists item_variants_bump_menu on public.item_variants;
create trigger item_variants_bump_menu
  after insert or update or delete on public.item_variants
  for each row execute function public.trg_item_variants_bump_menu();

-- The backend asks this before it trusts cached menus; until this migration has run,
-- the call fails and the backend keeps reading the menu from the DB every time.
create or replace function public.menu_version_triggers_installed()
returns boolean language sql stable as $$ select true $$;
