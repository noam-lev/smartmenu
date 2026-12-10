-- Data-integrity hardening (phase 1, step 3).
-- Moves tenant-isolation guarantees from application code into the database:
--  * foreign-key columns become NOT NULL
--  * an item must live in the same restaurant as its menu, and in the same menu as its category
--  * an upsell rule can only link items of its own restaurant
--  * prices cannot be negative, plan_tier is restricted to the known tiers
-- Safe to re-run. Rows that already violate these rules (orphans / cross-tenant links)
-- are cleaned up first; the DB only held demo data when this was written.

-- ---------------------------------------------------------------- cleanup
delete from public.menus              where restaurant_id is null;
delete from public.categories         where menu_id is null;
delete from public.menu_items         where restaurant_id is null or menu_id is null;
delete from public.item_variants      where menu_item_id is null;
delete from public.upsell_rules       where restaurant_id is null
                                         or trigger_item_id is null or offer_item_id is null;
delete from public.events             where restaurant_id is null;
delete from public.restaurant_members where restaurant_id is null or user_id is null;
delete from public.subscriptions      where restaurant_id is null;

-- item whose menu belongs to another restaurant -> delete
delete from public.menu_items i using public.menus m
 where m.id = i.menu_id and m.restaurant_id <> i.restaurant_id;
-- item whose category belongs to another menu -> detach from the category
update public.menu_items i set category_id = null
  from public.categories c
 where c.id = i.category_id and c.menu_id <> i.menu_id;
-- upsell rule linking items of another restaurant -> delete
delete from public.upsell_rules u
 where not exists (select 1 from public.menu_items i
                    where i.id = u.trigger_item_id and i.restaurant_id = u.restaurant_id)
    or not exists (select 1 from public.menu_items i
                    where i.id = u.offer_item_id and i.restaurant_id = u.restaurant_id);

-- negative prices / unknown plan tiers cannot be kept
update public.menu_items    set base_price = 0 where base_price < 0;
update public.item_variants set price = 0 where price < 0;
update public.upsell_rules  set discount_price = 0 where discount_price < 0;
update public.subscriptions set plan_tier = 'free'
 where plan_tier not in ('free', 'starter', 'pro', 'enterprise');

-- ---------------------------------------------------------------- NOT NULL
alter table public.menus              alter column restaurant_id set not null;
alter table public.categories         alter column menu_id set not null;
alter table public.menu_items         alter column restaurant_id set not null;
alter table public.menu_items         alter column menu_id set not null;
alter table public.item_variants      alter column menu_item_id set not null;
alter table public.upsell_rules       alter column restaurant_id set not null;
alter table public.upsell_rules       alter column trigger_item_id set not null;
alter table public.upsell_rules       alter column offer_item_id set not null;
alter table public.events             alter column restaurant_id set not null;
alter table public.restaurant_members alter column restaurant_id set not null;
alter table public.restaurant_members alter column user_id set not null;
alter table public.subscriptions      alter column restaurant_id set not null;

-- ------------------------------------------------- same-tenant relationships
-- Targets of the composite foreign keys must be unique on the referenced pair.
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'menus_id_restaurant_uk') then
    alter table public.menus add constraint menus_id_restaurant_uk unique (id, restaurant_id);
  end if;
  if not exists (select 1 from pg_constraint where conname = 'categories_id_menu_uk') then
    alter table public.categories add constraint categories_id_menu_uk unique (id, menu_id);
  end if;
  if not exists (select 1 from pg_constraint where conname = 'menu_items_id_restaurant_uk') then
    alter table public.menu_items add constraint menu_items_id_restaurant_uk unique (id, restaurant_id);
  end if;

  -- an item's menu must belong to the item's restaurant
  if not exists (select 1 from pg_constraint where conname = 'menu_items_menu_restaurant_fk') then
    alter table public.menu_items add constraint menu_items_menu_restaurant_fk
      foreign key (menu_id, restaurant_id) references public.menus (id, restaurant_id)
      on delete cascade;
  end if;

  -- an item's category (if any) must belong to the item's menu; deleting the
  -- category only clears category_id (menu_id is NOT NULL)
  if not exists (select 1 from pg_constraint where conname = 'menu_items_category_menu_fk') then
    alter table public.menu_items add constraint menu_items_category_menu_fk
      foreign key (category_id, menu_id) references public.categories (id, menu_id)
      on delete set null (category_id);
  end if;

  -- upsell rules can only link items of the same restaurant
  if not exists (select 1 from pg_constraint where conname = 'upsell_rules_trigger_restaurant_fk') then
    alter table public.upsell_rules add constraint upsell_rules_trigger_restaurant_fk
      foreign key (trigger_item_id, restaurant_id) references public.menu_items (id, restaurant_id)
      on delete cascade;
  end if;
  if not exists (select 1 from pg_constraint where conname = 'upsell_rules_offer_restaurant_fk') then
    alter table public.upsell_rules add constraint upsell_rules_offer_restaurant_fk
      foreign key (offer_item_id, restaurant_id) references public.menu_items (id, restaurant_id)
      on delete cascade;
  end if;
end $$;

-- ------------------------------------------------------------------ CHECKs
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'menu_items_base_price_nonneg') then
    alter table public.menu_items add constraint menu_items_base_price_nonneg check (base_price >= 0);
  end if;
  if not exists (select 1 from pg_constraint where conname = 'item_variants_price_nonneg') then
    alter table public.item_variants add constraint item_variants_price_nonneg check (price >= 0);
  end if;
  if not exists (select 1 from pg_constraint where conname = 'upsell_rules_discount_nonneg') then
    alter table public.upsell_rules add constraint upsell_rules_discount_nonneg
      check (discount_price is null or discount_price >= 0);
  end if;
  if not exists (select 1 from pg_constraint where conname = 'subscriptions_plan_tier_check') then
    alter table public.subscriptions add constraint subscriptions_plan_tier_check
      check (plan_tier in ('free', 'starter', 'pro', 'enterprise'));
  end if;
end $$;

NOTIFY pgrst, 'reload schema';
