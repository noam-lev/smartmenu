-- Close the public PostgREST surface: these tables had RLS disabled, so anyone
-- holding the (public) anon key could read/write them directly, bypassing the backend.
-- The backend uses the service-role key (bypasses RLS) and the frontend never queries
-- tables directly, so enabling RLS with no anon/authenticated write policies is safe.

alter table public.restaurants  enable row level security;
alter table public.menus        enable row level security;
alter table public.categories   enable row level security;
alter table public.menu_items   enable row level security;
alter table public.item_variants enable row level security;
alter table public.upsell_rules enable row level security;
alter table public.events       enable row level security;

-- Read-only access for restaurant members (defense in depth; mirrors existing
-- policies on orders/subscriptions). Writes go through the backend only.
drop policy if exists restaurants_select_member on public.restaurants;
create policy restaurants_select_member on public.restaurants
  for select to authenticated
  using (public.is_restaurant_member(id) or public.is_superadmin());

drop policy if exists menus_select_member on public.menus;
create policy menus_select_member on public.menus
  for select to authenticated
  using (public.is_restaurant_member(restaurant_id) or public.is_superadmin());

drop policy if exists categories_select_member on public.categories;
create policy categories_select_member on public.categories
  for select to authenticated
  using (exists (
    select 1 from public.menus m
    where m.id = categories.menu_id
      and (public.is_restaurant_member(m.restaurant_id) or public.is_superadmin())
  ));

drop policy if exists menu_items_select_member on public.menu_items;
create policy menu_items_select_member on public.menu_items
  for select to authenticated
  using (public.is_restaurant_member(restaurant_id) or public.is_superadmin());

drop policy if exists item_variants_select_member on public.item_variants;
create policy item_variants_select_member on public.item_variants
  for select to authenticated
  using (exists (
    select 1 from public.menu_items i
    where i.id = item_variants.menu_item_id
      and (public.is_restaurant_member(i.restaurant_id) or public.is_superadmin())
  ));

drop policy if exists upsell_rules_select_member on public.upsell_rules;
create policy upsell_rules_select_member on public.upsell_rules
  for select to authenticated
  using (public.is_restaurant_member(restaurant_id) or public.is_superadmin());

drop policy if exists events_select_member on public.events;
create policy events_select_member on public.events
  for select to authenticated
  using (public.is_restaurant_member(restaurant_id) or public.is_superadmin());

NOTIFY pgrst, 'reload schema';
