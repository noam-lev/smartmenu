-- RLS / tenancy tests. Run after all migrations, as a superuser, with ON_ERROR_STOP=1.
-- Supabase grants table privileges to anon/authenticated and relies on RLS; do the same here.
grant usage on schema public to anon, authenticated;
grant all on all tables in schema public to anon, authenticated;
grant execute on all functions in schema public to anon, authenticated;

-- fixtures -------------------------------------------------------------------
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000000a1', 'owner-a@test'),
  ('00000000-0000-0000-0000-0000000000b1', 'owner-b@test'),
  ('00000000-0000-0000-0000-0000000000c1', 'admin@test');
-- handle_new_user trigger creates profiles; promote the admin
update profiles set role = 'superadmin' where id = '00000000-0000-0000-0000-0000000000c1';

insert into restaurants (id, name, slug) values
  ('10000000-0000-0000-0000-00000000000a', 'A', 'a'),
  ('10000000-0000-0000-0000-00000000000b', 'B', 'b');
insert into restaurant_members (restaurant_id, user_id) values
  ('10000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000a1'),
  ('10000000-0000-0000-0000-00000000000b', '00000000-0000-0000-0000-0000000000b1');
insert into menus (id, restaurant_id, name) values
  ('20000000-0000-0000-0000-00000000000a', '10000000-0000-0000-0000-00000000000a', 'm'),
  ('20000000-0000-0000-0000-00000000000b', '10000000-0000-0000-0000-00000000000b', 'm');
insert into categories (id, menu_id, name) values
  ('30000000-0000-0000-0000-00000000000a', '20000000-0000-0000-0000-00000000000a', 'c'),
  ('30000000-0000-0000-0000-00000000000b', '20000000-0000-0000-0000-00000000000b', 'c');
insert into menu_items (id, restaurant_id, menu_id, category_id, name, base_price) values
  ('40000000-0000-0000-0000-00000000000a', '10000000-0000-0000-0000-00000000000a', '20000000-0000-0000-0000-00000000000a', '30000000-0000-0000-0000-00000000000a', 'i', 10),
  ('40000000-0000-0000-0000-00000000000b', '10000000-0000-0000-0000-00000000000b', '20000000-0000-0000-0000-00000000000b', '30000000-0000-0000-0000-00000000000b', 'i', 10);
insert into item_variants (menu_item_id, price) values ('40000000-0000-0000-0000-00000000000a', 10);
insert into subscriptions (restaurant_id) values ('10000000-0000-0000-0000-00000000000a'), ('10000000-0000-0000-0000-00000000000b');
insert into orders (restaurant_id, source, subtotal, currency, idempotency_key) values
  ('10000000-0000-0000-0000-00000000000a', 'diner', 10, 'ILS', 'k-a'),
  ('10000000-0000-0000-0000-00000000000b', 'diner', 10, 'ILS', 'k-b');

-- helpers --------------------------------------------------------------------
create or replace function pg_temp.visible(tbl text) returns bigint language plpgsql as $$
declare n bigint; begin execute format('select count(*) from public.%I', tbl) into n; return n; end $$;

create or replace function pg_temp.expect_blocked(stmt text, label text) returns void language plpgsql as $$
declare n bigint;
begin
  begin
    execute stmt;
    get diagnostics n = row_count;
    if n > 0 then raise exception 'NOT BLOCKED (% rows): %', n, label; end if;
  exception when insufficient_privilege or check_violation then
    null;  -- RLS rejected the write: expected
  end;
end $$;

grant all on function pg_temp.visible(text), pg_temp.expect_blocked(text, text) to public;

-- 0. every public table has RLS on -------------------------------------------
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' and not rowsecurity loop
    raise exception 'RLS is disabled on public.%', t;
  end loop;
end $$;

-- 1. anonymous: sees and changes nothing --------------------------------------
set role anon;
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    if pg_temp.visible(t) <> 0 then raise exception 'anon can read public.%', t; end if;
  end loop;
  perform pg_temp.expect_blocked($q$insert into restaurants (name, slug) values ('x', 'x')$q$, 'anon insert restaurant');
  perform pg_temp.expect_blocked($q$update menu_items set base_price = 0$q$, 'anon update items');
  perform pg_temp.expect_blocked($q$delete from menus$q$, 'anon delete menus');
end $$;
reset role;

-- 2. owner of A: reads only A, writes nothing directly ------------------------
set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000a1', false);
do $$
declare t text;
begin
  foreach t in array array['restaurants','menus','categories','menu_items','item_variants','orders','subscriptions'] loop
    if pg_temp.visible(t) <> 1 then
      raise exception 'owner A should see exactly 1 row in %, sees %', t, pg_temp.visible(t);
    end if;
  end loop;
  perform pg_temp.expect_blocked($q$update menu_items set base_price = 99$q$, 'member direct update');
  perform pg_temp.expect_blocked($q$delete from menu_items$q$, 'member direct delete');
  perform pg_temp.expect_blocked($q$insert into menu_items (restaurant_id, menu_id, name, base_price) values ('10000000-0000-0000-0000-00000000000a','20000000-0000-0000-0000-00000000000a','z',1)$q$, 'member direct insert');
  perform pg_temp.expect_blocked($q$update orders set notes = 'x'$q$, 'member update orders');
end $$;
reset role;

-- 3. superadmin: reads orders of every restaurant ----------------------------
set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c1', false);
do $$
begin
  if pg_temp.visible('orders') <> 2 then raise exception 'superadmin should see 2 orders'; end if;
  if pg_temp.visible('restaurants') <> 2 then raise exception 'superadmin should see 2 restaurants'; end if;
end $$;
reset role;

-- 4. DB-level tenant integrity (superuser = what the backend's service key can do)
do $$
begin
  begin
    insert into menu_items (restaurant_id, menu_id, name, base_price)
    values ('10000000-0000-0000-0000-00000000000b', '20000000-0000-0000-0000-00000000000a', 'x', 1);
    raise exception 'cross-tenant item insert was accepted';
  exception when foreign_key_violation then null; end;

  begin
    insert into menu_items (restaurant_id, menu_id, category_id, name, base_price)
    values ('10000000-0000-0000-0000-00000000000a', '20000000-0000-0000-0000-00000000000a', '30000000-0000-0000-0000-00000000000b', 'x', 1);
    raise exception 'item with another menu''s category was accepted';
  exception when foreign_key_violation then null; end;

  begin
    insert into upsell_rules (restaurant_id, trigger_item_id, offer_item_id)
    values ('10000000-0000-0000-0000-00000000000a', '40000000-0000-0000-0000-00000000000a', '40000000-0000-0000-0000-00000000000b');
    raise exception 'cross-tenant upsell was accepted';
  exception when foreign_key_violation then null; end;

  begin
    insert into menu_items (restaurant_id, menu_id, name, base_price)
    values ('10000000-0000-0000-0000-00000000000a', '20000000-0000-0000-0000-00000000000a', 'x', -1);
    raise exception 'negative price was accepted';
  exception when check_violation then null; end;

  begin
    insert into restaurants (name, slug) values ('dup', 'A');
    raise exception 'case-insensitive duplicate slug was accepted';
  exception when unique_violation then null; end;
end $$;


-- 5. PostgREST embeds break when two FKs link the same pair of tables (PGRST201).
--    The backend embeds restaurants -> menus -> categories -> menu_items -> item_variants
--    without hints, so each of those pairs must have exactly one FK.
do $$
declare r record;
begin
  for r in
    select conrelid::regclass as child, confrelid::regclass as parent, count(*) as n
    from pg_constraint
    where contype = 'f'
      and (conrelid::regclass::text, confrelid::regclass::text) in (
        ('menus', 'restaurants'), ('categories', 'menus'),
        ('menu_items', 'categories'), ('item_variants', 'menu_items'))
    group by 1, 2 having count(*) <> 1
  loop
    raise exception 'ambiguous embed: % FKs from % to % (PostgREST needs exactly 1)', r.n, r.child, r.parent;
  end loop;
end $$;

-- 6. Menu version triggers: every change shown on the diner menu moves menus.updated_at
--    of that restaurant's active menu (the backend menu cache relies on it), and only that one.
create temp table menu_stamp (step text, a timestamptz, b timestamptz);
create or replace function pg_temp.stamp(p_step text) returns void language sql as $$
  insert into menu_stamp select p_step,
    (select updated_at from menus where id = '20000000-0000-0000-0000-00000000000a'),
    (select updated_at from menus where id = '20000000-0000-0000-0000-00000000000b');
$$;
select pg_temp.stamp('start');
update menu_items set name = 'i2' where id = '40000000-0000-0000-0000-00000000000a';
select pg_temp.stamp('item');
update item_variants set price = 11 where menu_item_id = '40000000-0000-0000-0000-00000000000a';
select pg_temp.stamp('variant');
update categories set name = 'c2' where id = '30000000-0000-0000-0000-00000000000a';
select pg_temp.stamp('category');
insert into menu_items (id, restaurant_id, menu_id, category_id, name, base_price) values
  ('40000000-0000-0000-0000-0000000000a2', '10000000-0000-0000-0000-00000000000a', '20000000-0000-0000-0000-00000000000a', '30000000-0000-0000-0000-00000000000a', 'offer', 5);
select pg_temp.stamp('item insert');
insert into upsell_rules (restaurant_id, trigger_item_id, offer_item_id) values
  ('10000000-0000-0000-0000-00000000000a', '40000000-0000-0000-0000-00000000000a', '40000000-0000-0000-0000-0000000000a2');
select pg_temp.stamp('upsell');
delete from menu_items where id = '40000000-0000-0000-0000-0000000000a2';
select pg_temp.stamp('item delete');
do $$
declare prev menu_stamp; cur menu_stamp; r_before timestamptz;
begin
  for cur in select * from menu_stamp loop
    if prev.step is not null then
      if not (cur.a > prev.a) then
        raise exception 'menu A not bumped by %', cur.step;
      end if;
      if cur.b is distinct from prev.b then
        raise exception 'menu B bumped by a change to restaurant A (%)', cur.step;
      end if;
    end if;
    prev := cur;
  end loop;
  if not public.menu_version_triggers_installed() then
    raise exception 'menu_version_triggers_installed() should return true';
  end if;
end $$;
create temp table rest_stamp as
  select updated_at from restaurants where id = '10000000-0000-0000-0000-00000000000a';
update restaurants set settings = '{"x": 1}' where id = '10000000-0000-0000-0000-00000000000a';
do $$
begin
  if not exists (
    select 1 from restaurants r, rest_stamp s
    where r.id = '10000000-0000-0000-0000-00000000000a' and r.updated_at > s.updated_at
  ) then
    raise exception 'restaurants.updated_at not set on update';
  end if;
end $$;

select 'RLS and integrity tests passed' as result;

-- 5f: performance indexes exist
do $$
declare
  missing text;
begin
  select string_agg(name, ', ') into missing
  from unnest(array[
    'idx_restaurants_slug',
    'idx_restaurant_members_user',
    'idx_upsell_offer',
    'idx_upsell_restaurant'
  ]) as name
  where not exists (
    select 1 from pg_indexes where schemaname = 'public' and indexname = name
  );
  if missing is not null then
    raise exception 'missing indexes: %', missing;
  end if;
end $$;

-- 6a: self-signup -------------------------------------------------------------
reset role;
do $$
declare
  r jsonb;
  spec jsonb := '{"restaurant_name":"New","restaurant_slug":"New-Place","status":"trialing","trial_days":30,"noindex_days":14,
    "categories":[{"name_he":"ראשונות","name_en":"Starters","items":[{"name_he":"חומוס","base_price":32},{"name_he":"","base_price":5}]}]}';
  n int;
begin
  -- owner-a already owns restaurant a (role defaults to owner): limit 2 allows one more
  r := public.create_restaurant_for_owner('00000000-0000-0000-0000-0000000000a1', spec);
  if r->>'restaurant_slug' <> 'new-place' or (r->>'items_imported')::int <> 1 then
    raise exception 'unexpected create result: %', r;
  end if;
  select count(*) into n from item_variants v join menu_items i on i.id = v.menu_item_id
    where i.restaurant_id = (r->>'restaurant_id')::uuid and v.price = 32;
  if n <> 1 then raise exception 'Regular variant not created'; end if;
  if not exists (select 1 from menus where id = (r->>'menu_id')::uuid and slug = 'main-menu') then
    raise exception 'menu slug not main-menu';
  end if;
  if not exists (select 1 from subscriptions where restaurant_id = (r->>'restaurant_id')::uuid
      and status = 'trialing' and current_period_end > now() + interval '29 days') then
    raise exception 'trial subscription not created';
  end if;
  if not exists (select 1 from restaurant_members where restaurant_id = (r->>'restaurant_id')::uuid
      and user_id = '00000000-0000-0000-0000-0000000000a1' and role = 'owner') then
    raise exception 'owner membership not created';
  end if;

  -- slug taken (case-insensitive) -> nothing created
  begin
    perform public.create_restaurant_for_owner('00000000-0000-0000-0000-0000000000b1',
      jsonb_set(spec, '{restaurant_slug}', '"NEW-place"'));
    raise exception 'slug_taken not raised';
  exception when raise_exception then
    if sqlerrm <> 'slug_taken' then raise; end if;
  end;

  -- third restaurant for owner-a -> limit
  begin
    perform public.create_restaurant_for_owner('00000000-0000-0000-0000-0000000000a1',
      jsonb_set(spec, '{restaurant_slug}', '"third"'));
    raise exception 'restaurant_limit not raised';
  exception when raise_exception then
    if sqlerrm <> 'restaurant_limit' then raise; end if;
  end;
  if exists (select 1 from restaurants where slug = 'third') then
    raise exception 'restaurant created despite limit';
  end if;

  -- superadmin path: no limit, no owner
  r := public.create_restaurant_for_owner(null, jsonb_set(spec, '{restaurant_slug}', '"third"'), false);
  if r->>'restaurant_slug' <> 'third' then raise exception 'superadmin create failed'; end if;
end $$;

-- drafts and usage events are invisible to API roles
set role authenticated;
set request.jwt.claim.sub = '00000000-0000-0000-0000-0000000000a1';
do $$ begin
  if pg_temp.visible('onboarding_drafts') <> 0 or pg_temp.visible('usage_events') <> 0 then
    raise exception 'drafts/usage_events visible to authenticated';
  end if;
end $$;
reset role;
-- multi-menu: defaults, kinds, schedule shape ----------------------------------------
do $$
declare
  rid uuid := '10000000-0000-0000-0000-00000000000a';
  mid uuid := '20000000-0000-0000-0000-00000000000a';
  m2 uuid;
  m3 uuid;
  n int;
begin
  -- the fixture menu became the default through the insert trigger
  if not (select is_default from menus where id = mid) then
    raise exception 'first menu is not default';
  end if;

  insert into menus (restaurant_id, name, slug, sort_order) values (rid, 'Lunch', 'lunch', 1)
    returning id into m2;
  if (select is_default from menus where id = m2) then
    raise exception 'second menu must not become default';
  end if;
  insert into menus (restaurant_id, name, slug, kind, schedule)
    values (rid, 'Drinks', 'drinks', 'parallel', '{"version":1,"windows":[]}')
    returning id into m3;

  -- only one default per restaurant
  begin
    update menus set is_default = true where id = m2;
    raise exception 'two defaults allowed';
  exception when unique_violation then null;
  end;

  -- default must be visible rotation
  begin
    update menus set is_active = false where id = mid;
    raise exception 'hidden default allowed';
  exception when check_violation then null;
  end;
  begin
    update menus set kind = 'parallel' where id = mid;
    raise exception 'parallel default allowed';
  exception when check_violation then null;
  end;

  -- schedule shape and kind values
  begin
    update menus set schedule = '{"version":2,"windows":[]}' where id = m2;
    raise exception 'bad schedule version allowed';
  exception when check_violation then null;
  end;
  begin
    update menus set kind = 'weird' where id = m2;
    raise exception 'bad kind allowed';
  exception when check_violation then null;
  end;

  -- default cannot be deleted
  begin
    delete from menus where id = mid;
    raise exception 'default menu deleted';
  exception when raise_exception then
    if sqlerrm <> 'cannot_delete_default_menu' then raise; end if;
  end;

  -- set_default_menu: rejects parallel, swaps for rotation
  begin
    perform public.set_default_menu(rid, m3);
    raise exception 'parallel menu set as default';
  exception when raise_exception then
    if sqlerrm <> 'invalid_default' then raise; end if;
  end;
  begin
    perform public.set_default_menu(rid, '20000000-0000-0000-0000-00000000000b');
    raise exception 'foreign menu set as default';
  exception when raise_exception then
    if sqlerrm <> 'menu_not_found' then raise; end if;
  end;
  perform public.set_default_menu(rid, m2);
  select count(*) into n from menus where restaurant_id = rid and is_default;
  if n <> 1 or not (select is_default from menus where id = m2) then
    raise exception 'default swap failed';
  end if;
  delete from menus where id = mid;  -- no longer the default: deletable

  -- a change to an item moves only its own menu's stamp
  insert into menus (restaurant_id, name, slug, sort_order) values (rid, 'Other', 'other', 5)
    returning id into mid;
  alter table menus disable trigger menus_set_updated_at;
  update menus set updated_at = '2020-01-01' where restaurant_id = rid;
  alter table menus enable trigger menus_set_updated_at;
  insert into categories (menu_id, name) values (m2, 'c2');
  if (select updated_at from menus where id = mid) <> '2020-01-01' then
    raise exception 'untouched menu stamp moved';
  end if;
  if (select updated_at from menus where id = m2) = '2020-01-01' then
    raise exception 'touched menu stamp did not move';
  end if;

  -- deleting the restaurant removes its default menu through the cascade
  delete from restaurants where id = rid;
  if exists (select 1 from menus where restaurant_id = rid) then
    raise exception 'menus left after restaurant delete';
  end if;
end $$;
-- multi-menu functions: create_menu limit/slug, duplicate_menu copies the tree ---------
do $$
declare
  rid uuid;
  m1 uuid;
  m2 uuid;
  c1 uuid;
  i1 uuid;
  i2 uuid;
  copy_id uuid;
  n int;
begin
  insert into restaurants (name, slug) values ('MM', 'mm-fn') returning id into rid;
  insert into menus (restaurant_id, name, slug) values (rid, 'Main', 'main-menu') returning id into m1;
  insert into categories (menu_id, name, header_color) values (m1, 'Starters', '#112233') returning id into c1;
  insert into menu_items (restaurant_id, menu_id, category_id, name, base_price)
    values (rid, m1, c1, 'Soup', 20) returning id into i1;
  insert into menu_items (restaurant_id, menu_id, category_id, name, base_price)
    values (rid, m1, c1, 'Bread', 5) returning id into i2;
  insert into item_variants (menu_item_id, name, price) values (i1, 'Regular', 20), (i1, 'Large', 30);
  insert into upsell_rules (restaurant_id, trigger_item_id, offer_item_id) values (rid, i1, i2);

  -- limit
  begin
    perform public.create_menu(rid, '{"name":"X","slug":"x"}', 1);
    raise exception 'menu_limit not raised';
  exception when raise_exception then
    if sqlerrm <> 'menu_limit' then raise; end if;
  end;

  m2 := public.create_menu(rid, '{"name":"Drinks","slug":"drinks","kind":"parallel"}', 3);
  if (select kind from menus where id = m2) <> 'parallel' or (select is_default from menus where id = m2) then
    raise exception 'create_menu result wrong';
  end if;
  if (select sort_order from menus where id = m2) <> 1 then raise exception 'sort_order wrong'; end if;

  begin
    perform public.create_menu(rid, '{"name":"Again","slug":"drinks"}', 3);
    raise exception 'slug_taken not raised';
  exception when raise_exception then
    if sqlerrm <> 'slug_taken' then raise; end if;
  end;
  begin
    perform public.create_menu(rid, '{"name":"","slug":"y"}', 3);
    raise exception 'invalid_spec not raised';
  exception when raise_exception then
    if sqlerrm <> 'invalid_spec' then raise; end if;
  end;

  -- duplicate
  copy_id := public.duplicate_menu(m1, '{"name":"Main copy","slug":"main-copy"}', 3);
  if (select is_default or is_active from menus where id = copy_id) then
    raise exception 'copy must start hidden and not default';
  end if;
  select count(*) into n from menu_items where menu_id = copy_id and category_id in
    (select id from categories where menu_id = copy_id);
  if n <> 2 then raise exception 'items not copied (%)', n; end if;
  select count(*) into n from item_variants v join menu_items i on i.id = v.menu_item_id where i.menu_id = copy_id;
  if n <> 2 then raise exception 'variants not copied (%)', n; end if;
  select count(*) into n from upsell_rules u join menu_items i on i.id = u.trigger_item_id where i.menu_id = copy_id;
  if n <> 1 then raise exception 'upsell not copied (%)', n; end if;
  if (select header_color from categories where menu_id = copy_id) <> '#112233' then
    raise exception 'category color not copied';
  end if;
  -- the source is untouched
  select count(*) into n from menu_items where menu_id = m1;
  if n <> 2 then raise exception 'source changed'; end if;

  begin
    perform public.duplicate_menu(m1, '{"slug":"more"}', 3);
    raise exception 'limit not enforced on duplicate';
  exception when raise_exception then
    if sqlerrm <> 'menu_limit' then raise; end if;
  end;
  begin
    perform public.duplicate_menu('99999999-0000-0000-0000-000000000000', '{"slug":"q"}', 3);
    raise exception 'menu_not_found not raised';
  exception when raise_exception then
    if sqlerrm <> 'menu_not_found' then raise; end if;
  end;
  delete from restaurants where id = rid;
end $$;
-- cache stamps: modifier groups/options/links and upsell rules move only the menus they touch
do $$
declare
  rid uuid;
  m1 uuid;
  m2 uuid;
  i1 uuid;
  i2 uuid;
  g uuid;
  o uuid;
  function_ok boolean;
begin
  insert into restaurants (name, slug) values ('MM', 'mm-stamps') returning id into rid;
  insert into menus (restaurant_id, name, slug) values (rid, 'Main', 'main-menu') returning id into m1;
  insert into menus (restaurant_id, name, slug, sort_order) values (rid, 'Drinks', 'drinks', 1) returning id into m2;
  insert into menu_items (restaurant_id, menu_id, name, base_price) values (rid, m1, 'Soup', 20) returning id into i1;
  insert into menu_items (restaurant_id, menu_id, name, base_price) values (rid, m2, 'Cola', 8) returning id into i2;
  insert into modifier_groups (restaurant_id, name) values (rid, 'Size') returning id into g;
  insert into modifier_options (modifier_group_id, name) values (g, 'Big') returning id into o;
  insert into menu_item_modifier_groups (menu_item_id, modifier_group_id) values (i1, g);

  -- group edit: only the menu whose item uses it
  alter table menus disable trigger menus_set_updated_at;
  update menus set updated_at = '2020-01-01' where restaurant_id = rid;
  alter table menus enable trigger menus_set_updated_at;
  update modifier_groups set name = 'Size2' where id = g;
  if (select updated_at from menus where id = m1) = '2020-01-01' then
    raise exception 'modifier group edit did not move the menu that uses it';
  end if;
  if (select updated_at from menus where id = m2) <> '2020-01-01' then
    raise exception 'modifier group edit moved a menu that does not use it';
  end if;

  -- option edit: same
  alter table menus disable trigger menus_set_updated_at;
  update menus set updated_at = '2020-01-01' where restaurant_id = rid;
  alter table menus enable trigger menus_set_updated_at;
  update modifier_options set price_delta = 3 where id = o;
  if (select updated_at from menus where id = m1) = '2020-01-01'
     or (select updated_at from menus where id = m2) <> '2020-01-01' then
    raise exception 'modifier option edit stamps are wrong';
  end if;

  -- linking a group to an item of the other menu moves that menu only
  alter table menus disable trigger menus_set_updated_at;
  update menus set updated_at = '2020-01-01' where restaurant_id = rid;
  alter table menus enable trigger menus_set_updated_at;
  insert into menu_item_modifier_groups (menu_item_id, modifier_group_id) values (i2, g);
  if (select updated_at from menus where id = m2) = '2020-01-01'
     or (select updated_at from menus where id = m1) <> '2020-01-01' then
    raise exception 'item link stamps are wrong';
  end if;

  -- upsell rule between two items of one menu: only that menu
  insert into menu_items (restaurant_id, menu_id, name, base_price) values (rid, m1, 'Bread', 5) returning id into i2;
  alter table menus disable trigger menus_set_updated_at;
  update menus set updated_at = '2020-01-01' where restaurant_id = rid;
  alter table menus enable trigger menus_set_updated_at;
  insert into upsell_rules (restaurant_id, trigger_item_id, offer_item_id) values (rid, i1, i2);
  if (select updated_at from menus where id = m1) = '2020-01-01'
     or (select updated_at from menus where id = m2) <> '2020-01-01' then
    raise exception 'upsell rule stamps are wrong';
  end if;

  -- deleting a group is conservative: every active menu moves
  alter table menus disable trigger menus_set_updated_at;
  update menus set updated_at = '2020-01-01' where restaurant_id = rid;
  alter table menus enable trigger menus_set_updated_at;
  delete from modifier_groups where id = g;
  if (select count(*) from menus where restaurant_id = rid and updated_at = '2020-01-01') <> 0 then
    raise exception 'group delete should move every active menu';
  end if;

  delete from restaurants where id = rid;
end $$;
-- add a menu to an existing restaurant with its content (wizard add-menu mode) ----------
do $$
declare
  rid uuid;
  res jsonb;
  mid uuid;
  caught text;
begin
  insert into restaurants (name, slug) values ('AM', 'am-wizard') returning id into rid;
  insert into menus (restaurant_id, name, slug) values (rid, 'Main', 'main-menu');

  res := public.create_menu_with_content(
    rid,
    '{"name":"Brunch","slug":"brunch","kind":"parallel","translations":{"en":{"name":"Brunch"}}}'::jsonb,
    '{"categories":[{"name_he":"ביצים","name_en":"Eggs","items":[
        {"name_he":"שקשוקה","name_en":"Shakshuka","base_price":42},
        {"name_he":"חביתה","name_en":"Omelette","base_price":38}]}],
      "item_images":{"0-1":"https://res.cloudinary.com/x/omelette.jpg"}}'::jsonb,
    3);
  mid := (res->>'menu_id')::uuid;
  if (res->>'items_imported')::int <> 2 or (res->>'categories_imported')::int <> 1 then
    raise exception 'wrong counts: %', res;
  end if;
  if (select count(*) from menu_items where menu_id = mid) <> 2
     or (select count(*) from item_variants v join menu_items i on i.id = v.menu_item_id where i.menu_id = mid) <> 2 then
    raise exception 'tree not inserted';
  end if;
  if not exists (select 1 from menu_items where menu_id = mid and image_url like '%omelette%') then
    raise exception 'item image not set';
  end if;
  if (select is_default from menus where id = mid) then
    raise exception 'added menu must not become the default';
  end if;

  -- over the limit: error, and nothing is left behind (one transaction)
  begin
    perform public.create_menu_with_content(rid, '{"name":"Third","slug":"third"}'::jsonb,
      '{"categories":[{"name_he":"א","items":[{"name_he":"ב","base_price":1}]}]}'::jsonb, 2);
  exception when others then
    get stacked diagnostics caught = message_text;
  end;
  if caught is distinct from 'menu_limit' then
    raise exception 'expected menu_limit, got %', caught;
  end if;
  if exists (select 1 from menu_items where restaurant_id = rid and name = 'ב') then
    raise exception 'items left behind after a refused create';
  end if;
  delete from restaurants where id = rid;
end $$;
select 'multi-menu tests passed' as result;
select 'self-signup tests passed' as result;

-- orders foundation: an ordered dish can be deleted; the line keeps its snapshot ---------
reset role;
do $$
declare oid uuid; lid uuid; iid uuid;
begin
  insert into menu_items (restaurant_id, menu_id, category_id, name, base_price)
    values ('10000000-0000-0000-0000-00000000000b', '20000000-0000-0000-0000-00000000000b',
            '30000000-0000-0000-0000-00000000000b', 'ordered dish', 5) returning id into iid;
  select id into oid from orders where idempotency_key = 'k-b';
  insert into order_lines (order_id, menu_item_id, quantity, unit_price, line_total, name_snapshot)
    values (oid, iid, 1, 5, 5, 'ordered dish') returning id into lid;
  delete from menu_items where id = iid;
  if not exists (select 1 from order_lines where id = lid and menu_item_id is null and name_snapshot = 'ordered dish')
    then raise exception 'order line should survive deleting its dish'; end if;
  insert into order_events (order_id, to_status) values (oid, 'new');
end $$;

set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000a1', false);
do $$
begin
  if pg_temp.visible('order_events') <> 0 then raise exception 'member of A sees events of B'; end if;
  perform pg_temp.expect_blocked($q$insert into order_events (order_id, to_status)
    select id, 'completed' from orders$q$, 'member insert order_events');
end $$;
reset role;

-- order functions ------------------------------------------------------------
do $$
declare r jsonb; again jsonb; oid uuid; caught text;
  rid uuid := '10000000-0000-0000-0000-0000000000f1';
  o jsonb := '{"source":"table","table_number":"3","subtotal":"10","total":"10","currency":"ILS","idempotency_key":"fn-1"}';
  l jsonb := '[{"menu_item_id":"40000000-0000-0000-0000-00000000000a","quantity":"1","unit_price":"10","line_total":"10","name_snapshot":"i"}]';
  mid uuid; cid uuid; iid uuid; other uuid;
begin
  insert into restaurants (id, name, slug) values (rid, 'Orders', 'orders-fn');
  insert into menus (restaurant_id, name) values (rid, 'm') returning id into mid;
  insert into categories (menu_id, name) values (mid, 'c') returning id into cid;
  insert into menu_items (restaurant_id, menu_id, category_id, name, base_price)
    values (rid, mid, cid, 'i', 10) returning id into iid;
  l := jsonb_set(l, '{0,menu_item_id}', to_jsonb(iid));
  insert into restaurants (name, slug) values ('Other', 'orders-fn-2');
  insert into menus (restaurant_id, name) select id, 'm' from restaurants where slug = 'orders-fn-2' returning id into mid;
  insert into categories (menu_id, name) values (mid, 'c') returning id into cid;
  insert into menu_items (restaurant_id, menu_id, category_id, name, base_price)
    select id, mid, cid, 'x', 1 from restaurants where slug = 'orders-fn-2' returning id into other;
  r := create_order(rid, o, l);
  again := create_order(rid, o, l);
  oid := (r->>'id')::uuid;
  if (r->>'display_number')::int < 1 or (again->>'id')::uuid <> oid or not (again->>'duplicate')::boolean then
    raise exception 'create_order / idempotency: % %', r, again;
  end if;
  if (select count(*) from order_lines where order_id = oid) <> 1 then raise exception 'lines not written'; end if;

  -- another restaurant's dish: refused, nothing left behind
  begin
    perform create_order(rid, o || '{"idempotency_key":"fn-2"}', jsonb_set(l, '{0,menu_item_id}', to_jsonb(other)));
  exception when others then get stacked diagnostics caught = message_text; end;
  if caught is distinct from 'item_unavailable' or exists (select 1 from orders where idempotency_key = 'fn-2') then
    raise exception 'foreign item accepted: %', caught;
  end if;

  perform set_order_status(rid, oid, 'in_progress', null);
  perform set_order_status(rid, oid, 'completed', null);
  if (select completed_at from orders where id = oid) is null then raise exception 'completed_at unset'; end if;
  caught := null;
  begin perform set_order_status(rid, oid, 'cancelled', null);
  exception when others then get stacked diagnostics caught = message_text; end;
  if caught is distinct from 'bad_transition' then raise exception 'expected bad_transition, got %', caught; end if;
  caught := null;
  begin perform set_order_status((select id from restaurants where slug = 'orders-fn-2'), oid, 'in_progress', null);
  exception when others then get stacked diagnostics caught = message_text; end;
  if caught is distinct from 'order_not_found' then raise exception 'cross-tenant status change: %', caught; end if;
end $$;

-- service calls: one open call per table and kind; closed ones do not block the next
do $$
declare rid uuid; dup boolean := false;
begin
  insert into restaurants (slug, name) values ('calls-1', 'Calls') returning id into rid;
  insert into service_calls (restaurant_id, table_number, kind) values (rid, 1, 'waiter');
  begin insert into service_calls (restaurant_id, table_number, kind) values (rid, 1, 'waiter');
  exception when unique_violation then dup := true; end;
  if not dup then raise exception 'two open calls for one table'; end if;
  update service_calls set status = 'handled' where restaurant_id = rid;
  insert into service_calls (restaurant_id, table_number, kind) values (rid, 1, 'waiter');
end $$;

-- printing: accepting an order queues one job per enabled printer, once
do $$
declare rid uuid; oid uuid;
begin
  insert into restaurants (slug, name) values ('print-1', 'Print') returning id into rid;
  insert into print_targets (restaurant_id, kind, token_hash) values (rid, 'star', 'h1');
  insert into print_targets (restaurant_id, kind, token_hash, enabled) values (rid, 'star', 'h2', false);
  insert into orders (restaurant_id, status, subtotal, currency, source, idempotency_key)
    values (rid, 'new', 1, 'ILS', 'table', 'print-k') returning id into oid;
  if exists (select 1 from print_jobs where order_id = oid) then raise exception 'printed before acceptance'; end if;
  update orders set status = 'in_progress' where id = oid;
  update orders set status = 'completed', completed_at = now() where id = oid;
  update orders set status = 'in_progress', completed_at = null where id = oid;
  if (select count(*) from print_jobs where order_id = oid) <> 1 then raise exception 'expected one print job'; end if;
end $$;

-- retention: personal details go after 30 days; after 90 the order becomes a daily summary
do $$
declare rid uuid; old_id uuid; mid_id uuid; new_id uuid;
begin
  insert into restaurants (slug, name) values ('keep-1', 'Retention') returning id into rid;
  insert into orders (restaurant_id, status, subtotal, total, currency, source, idempotency_key,
      guest_label, customer_phone, device_id, created_at, completed_at)
    values (rid, 'completed', 30, 30, 'ILS', 'named', 'k-old', 'Dana', '050', 'd', now() - interval '100 days', now())
    returning id into old_id;
  insert into order_lines (order_id, quantity, unit_price, line_total, name_snapshot)
    values (old_id, 2, 10, 20, 'Hummus'), (old_id, 1, 10, 10, 'Hummus');
  insert into orders (restaurant_id, status, subtotal, total, currency, source, idempotency_key,
      guest_label, device_id, created_at)
    values (rid, 'new', 5, 5, 'ILS', 'named', 'k-mid', 'Noa', 'd', now() - interval '40 days')
    returning id into mid_id;
  insert into orders (restaurant_id, status, subtotal, total, currency, source, idempotency_key, guest_label)
    values (rid, 'new', 5, 5, 'ILS', 'named', 'k-new', 'Gil') returning id into new_id;

  perform purge_old_order_data();
  perform purge_old_order_data();  -- a second run must not count anything twice

  if exists (select 1 from orders where id = old_id) then raise exception 'old order kept'; end if;
  if (select guest_label is not null or device_id is not null from orders where id = mid_id) then
    raise exception 'personal details kept after 30 days'; end if;
  if (select guest_label from orders where id = new_id) is distinct from 'Gil' then
    raise exception 'recent order touched'; end if;
  if (select (orders_count, cancelled_count, revenue) from order_daily_stats where restaurant_id = rid)
      is distinct from (1, 0, 30::numeric) then raise exception 'daily summary wrong'; end if;
  if (select (quantity, revenue) from order_daily_items where restaurant_id = rid)
      is distinct from (3, 30::numeric) then raise exception 'dish summary wrong'; end if;
end $$;

-- Table visits: a table's orders share one open visit; closing it starts the next.
do $$
declare rid uuid := gen_random_uuid(); s1 uuid; s2 uuid; s3 uuid;
begin
  insert into restaurants (id, slug, name) values (rid, 'floor-test', 'Floor');
  insert into orders (restaurant_id, display_number, source, table_number, subtotal, total, currency, idempotency_key)
    values (rid, 1, 'waiter', 4, 10, 10, 'ILS', gen_random_uuid())
    returning table_session_id into s1;
  insert into orders (restaurant_id, display_number, source, table_number, subtotal, total, currency, idempotency_key)
    values (rid, 2, 'waiter', 4, 10, 10, 'ILS', gen_random_uuid())
    returning table_session_id into s2;
  if s1 is null or s1 <> s2 then raise exception 'orders of one table must share a visit'; end if;
  update table_sessions set closed_at = now() where id = s1;
  insert into orders (restaurant_id, display_number, source, table_number, subtotal, total, currency, idempotency_key)
    values (rid, 3, 'waiter', 4, 10, 10, 'ILS', gen_random_uuid())
    returning table_session_id into s3;
  if s3 is null or s3 = s1 then raise exception 'a closed visit must not be reused'; end if;
  delete from restaurants where id = rid;
end $$;

-- Categories created without a color get one, each different; a chosen color and a
-- later reset to no color are kept.
do $$
declare rid uuid; mid uuid; a uuid; n int;
begin
  insert into restaurants (name, slug) values ('Colors', 'auto-color') returning id into rid;
  insert into menus (restaurant_id, name, slug) values (rid, 'Main', 'main-menu') returning id into mid;
  insert into categories (menu_id, name) values (mid, 'A') returning id into a;
  insert into categories (menu_id, name) values (mid, 'B'), (mid, 'C');
  select count(distinct header_color) into n from categories where menu_id = mid;
  if n <> 3 then raise exception 'expected 3 different colors, got %', n; end if;
  insert into categories (menu_id, name, header_color) values (mid, 'D', '#112233');
  if (select header_color from categories where menu_id = mid and name = 'D') <> '#112233' then
    raise exception 'chosen color overwritten';
  end if;
  update categories set header_color = null where id = a;
  if (select header_color from categories where id = a) is not null then
    raise exception 'reset to no color was overwritten';
  end if;
  delete from restaurants where id = rid;
end $$;

-- Dish sizes: creation from a draft, owner replace (ids kept, names swappable), tenant check.
do $$
declare rid uuid; mid uuid; iid uuid; small_id uuid; large_id uuid;
begin
  insert into restaurants (name, slug) values ('Sizes', 'sizes-fn') returning id into rid;
  insert into menus (restaurant_id, name, slug) values (rid, 'Main', 'main-menu') returning id into mid;
  perform public._insert_menu_tree(rid, mid, '{"categories":[{"name":"Bakery","items":[
    {"name":"Bureka","base_price":10,"sizes":[
      {"name":"Small","price":10,"translations":{"he":{"name":"קטן"}}},{"name":"Large","price":18}]},
    {"name":"Cookie","base_price":5}]}]}');
  select id into iid from menu_items where menu_id = mid and name = 'Bureka';
  if (select count(*) from item_variants where menu_item_id = iid) <> 2 then raise exception 'sizes not inserted'; end if;
  if (select count(*) from item_variants v join menu_items i on i.id = v.menu_item_id
      where i.menu_id = mid and i.name = 'Cookie' and v.name = 'Regular') <> 1 then
    raise exception 'single price must stay Regular';
  end if;
  select id into small_id from item_variants where menu_item_id = iid and name = 'Small';
  select id into large_id from item_variants where menu_item_id = iid and name = 'Large';

  if not public.set_item_variants(rid, iid, jsonb_build_array(
      jsonb_build_object('id', small_id, 'name', 'Large', 'price', 9),
      jsonb_build_object('id', large_id, 'name', 'Small', 'price', 20),
      jsonb_build_object('name', 'Family', 'price', 40)), 0) then raise exception 'set_item_variants failed'; end if;
  if (select name from item_variants where id = small_id) <> 'Large' then raise exception 'ids not kept on rename'; end if;
  if (select base_price from menu_items where id = iid) <> 9 then raise exception 'base_price is not the cheapest'; end if;

  if public.set_item_variants(gen_random_uuid(), iid, '[]', 1) then raise exception 'cross-tenant size change'; end if;

  perform public.set_item_variants(rid, iid, '[]', 12);
  if (select string_agg(name || ':' || price, ',') from item_variants where menu_item_id = iid) <> 'Regular:12' then
    raise exception 'back to a single price failed';
  end if;
  if (select base_price from menu_items where id = iid) <> 12 then raise exception 'base_price after reset'; end if;
  delete from restaurants where id = rid;
end $$;

-- menu analytics: only whole days older than 30 are rolled up, and nothing is counted twice
do $$
declare rid uuid; old_at timestamptz := date_trunc('day', now() - interval '40 days') + interval '10 hours';
begin
  insert into restaurants (slug, name) values ('views-1', 'Views') returning id into rid;
  insert into events (restaurant_id, event_type, locale, source, visitor, lcp_ms, created_at) values
    (rid, 'menu_viewed', 'he', 'qr', 'a', 1200, old_at),
    (rid, 'menu_viewed', 'en', 'link', 'a', null, old_at),
    (rid, 'menu_viewed', 'he', 'qr', 'b', 800, now());
  if rollup_menu_events() <> 2 then raise exception 'expected 2 rolled up'; end if;
  if rollup_menu_events() <> 0 then raise exception 'rolled up twice'; end if;
  if (select count from menu_daily_stats where restaurant_id = rid and metric = 'visitors') <> 1
     or (select count from menu_daily_stats where restaurant_id = rid and metric = 'event' and key = 'menu_viewed') <> 2
     or (select count from menu_daily_stats where restaurant_id = rid and metric = 'lcp_sum') <> 1200
     or (select count(*) from events where restaurant_id = rid) <> 1
  then raise exception 'wrong menu rollup'; end if;
end $$;

-- owner statistics: the last days of one restaurant, its own rows only
do $$
declare rid uuid; other uuid; menu uuid; item uuid; s jsonb;
begin
  insert into restaurants (slug, name) values ('stats-1', 'Stats') returning id into rid;
  insert into restaurants (slug, name) values ('stats-2', 'Other') returning id into other;
  insert into menus (restaurant_id, name) values (rid, 'Main') returning id into menu;
  insert into menu_items (restaurant_id, menu_id, name, base_price, translations)
    values (rid, menu, 'Hummus', 10, '{"he": {"name": "חומוס"}}') returning id into item;
  insert into events (restaurant_id, event_type, item_id, locale, source, visitor, table_number, created_at) values
    (rid, 'menu_viewed', null, 'he', 'table', 'a', 4, now()),
    (rid, 'menu_viewed', null, 'en', 'qr', 'a', null, now()),
    (rid, 'item_opened', item, 'he', 'qr', 'a', null, now()),
    (rid, 'menu_viewed', null, 'he', 'qr', 'b', null, now() - interval '20 days'),
    (other, 'menu_viewed', null, 'he', 'qr', 'c', null, now());
  insert into orders (restaurant_id, display_number, source, subtotal, total, currency, idempotency_key, status, guest_label)
    values (rid, 1, 'named', 30, 30, 'ILS', 'stats-a', 'in_progress', 'x'),
           (rid, 2, 'named', 50, 50, 'ILS', 'stats-b', 'cancelled', 'y');
  s := menu_stats(rid, 7, 'he');
  if (s->>'views')::int <> 2 or (s->>'visitors')::int <> 1 or jsonb_array_length(s->'daily') <> 7
     or s->'dishes'->0->>'name' <> 'חומוס' or (s->'tables'->0->>'key')::int <> 4
     or (s->>'orders')::int <> 1 or (s->'revenue'->0->>'total')::numeric <> 30
  then raise exception 'wrong stats: %', s; end if;
  if (menu_stats(rid, 30)->>'views')::int <> 3 then raise exception 'wrong 30 day stats'; end if;
  delete from restaurants where id in (rid, other);
end $$;

-- platform statistics: trials, paying plans and activity
do $$
declare rid uuid; paid uuid; s jsonb;
begin
  insert into restaurants (slug, name) values ('biz-trial', 'Biz trial') returning id into rid;
  insert into restaurants (slug, name) values ('biz-paid', 'Biz paid') returning id into paid;
  insert into subscriptions (restaurant_id, plan_tier, status, current_period_end)
    values (rid, 'free', 'trialing', now() + interval '3 days');
  insert into subscriptions (restaurant_id, plan_tier, status, payment_provider, billing_interval, cancel_at_period_end)
    values (paid, 'pro', 'active', 'polar', 'month', true);
  insert into events (restaurant_id, event_type) values (paid, 'menu_viewed');
  s := platform_stats();
  if not (s->'trials_ending') @> '[{"slug": "biz-trial"}]'
     or not (s->'plans') @> '[{"plan": "pro", "provider": "polar", "interval": "month"}]'
     or (s->>'canceling')::int < 1
     or not (s->'top') @> '[{"slug": "biz-paid", "views": 1}]'
  then raise exception 'wrong platform stats: %', s; end if;
  delete from restaurants where id in (rid, paid);
end $$;
