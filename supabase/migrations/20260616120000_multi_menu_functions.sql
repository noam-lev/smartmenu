-- Multi-menu part 2: functions the owner API calls (service role only).
--   create_menu(restaurant, spec, max_menus)   -> new menu id; enforces the plan's menu limit
--   duplicate_menu(menu, spec, max_menus)      -> copy of a menu with its whole tree
-- Errors (SQLSTATE P0001, message): 'menu_limit', 'slug_taken', 'invalid_spec', 'menu_not_found'.
-- spec keys: name, slug, translations (jsonb), kind ('rotation'|'parallel'), schedule (jsonb),
--   is_active (bool, default true).
-- The restaurant row is locked, so two concurrent creates cannot both pass the limit.
-- Idempotent.

create or replace function public.create_menu(
  p_restaurant_id uuid,
  p_spec jsonb,
  p_max_menus int
) returns uuid
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_name text := btrim(coalesce(p_spec->>'name', ''));
  v_slug text := lower(btrim(coalesce(p_spec->>'slug', '')));
  v_kind text := coalesce(nullif(p_spec->>'kind', ''), 'rotation');
  v_count int;
  v_id uuid;
begin
  if v_name = '' or v_slug = '' or v_kind not in ('rotation', 'parallel') then
    raise exception 'invalid_spec';
  end if;
  perform 1 from restaurants where id = p_restaurant_id for update;
  if not found then
    raise exception 'invalid_spec';
  end if;
  select count(*) into v_count from menus where restaurant_id = p_restaurant_id;
  if v_count >= coalesce(p_max_menus, 1) then
    raise exception 'menu_limit';
  end if;
  if exists (select 1 from menus where restaurant_id = p_restaurant_id and slug = v_slug) then
    raise exception 'slug_taken';
  end if;
  begin
    insert into menus (restaurant_id, name, slug, translations, kind, schedule, is_active, sort_order)
    values (
      p_restaurant_id, v_name, v_slug,
      coalesce(p_spec->'translations', '{}'::jsonb), v_kind,
      case when jsonb_typeof(p_spec->'schedule') = 'object' then p_spec->'schedule' end,
      coalesce((p_spec->>'is_active')::boolean, true),
      coalesce((select max(sort_order) + 1 from menus where restaurant_id = p_restaurant_id), 0)
    )
    returning id into v_id;
  exception when unique_violation then
    raise exception 'slug_taken';
  end;
  return v_id;
end;
$$;

create or replace function public.duplicate_menu(
  p_menu_id uuid,
  p_spec jsonb,
  p_max_menus int
) returns uuid
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_src menus%rowtype;
  v_new uuid;
  v_cat record;
  v_new_cat uuid;
  v_item record;
  v_new_item uuid;
begin
  select * into v_src from menus where id = p_menu_id;
  if not found then
    raise exception 'menu_not_found';
  end if;

  -- A copy never becomes the default and starts hidden unless the caller says otherwise.
  v_new := public.create_menu(
    v_src.restaurant_id,
    jsonb_build_object(
      'name', coalesce(nullif(btrim(p_spec->>'name'), ''), v_src.name),
      'slug', p_spec->>'slug',
      'translations', coalesce(p_spec->'translations', v_src.translations),
      'kind', v_src.kind,
      'schedule', v_src.schedule,
      'is_active', coalesce((p_spec->>'is_active')::boolean, false)
    ),
    p_max_menus
  );

  create temporary table if not exists _dup_items (old_id uuid, new_id uuid) on commit drop;
  delete from _dup_items;

  for v_cat in select * from categories where menu_id = p_menu_id order by sort_order, id loop
    insert into categories (menu_id, name, sort_order, is_visible, translations, header_color)
    values (v_new, v_cat.name, v_cat.sort_order, v_cat.is_visible, v_cat.translations, v_cat.header_color)
    returning id into v_new_cat;

    for v_item in select * from menu_items where category_id = v_cat.id order by sort_order, id loop
      insert into menu_items (
        restaurant_id, menu_id, category_id, name, description, base_price,
        is_available, is_visible, sort_order, image_url, metadata, translations
      ) values (
        v_item.restaurant_id, v_new, v_new_cat, v_item.name, v_item.description, v_item.base_price,
        v_item.is_available, v_item.is_visible, v_item.sort_order, v_item.image_url,
        v_item.metadata, v_item.translations
      )
      returning id into v_new_item;
      insert into _dup_items values (v_item.id, v_new_item);
    end loop;
  end loop;

  insert into item_variants (menu_item_id, name, price)
  select d.new_id, v.name, v.price
  from item_variants v join _dup_items d on d.old_id = v.menu_item_id;

  insert into menu_item_modifier_groups
    (menu_item_id, modifier_group_id, sort_order, min_select_override, max_select_override)
  select d.new_id, g.modifier_group_id, g.sort_order, g.min_select_override, g.max_select_override
  from menu_item_modifier_groups g join _dup_items d on d.old_id = g.menu_item_id;

  -- Upsell rules whose two items are both in this menu are copied between the copies.
  insert into upsell_rules
    (restaurant_id, trigger_item_id, offer_item_id, custom_message, discount_price, translations)
  select u.restaurant_id, dt.new_id, dof.new_id, u.custom_message, u.discount_price, u.translations
  from upsell_rules u
  join _dup_items dt on dt.old_id = u.trigger_item_id
  join _dup_items dof on dof.old_id = u.offer_item_id;

  return v_new;
end;
$$;

do $$
declare
  f text;
begin
  foreach f in array array['create_menu(uuid, jsonb, int)', 'duplicate_menu(uuid, jsonb, int)'] loop
    execute format('revoke all on function public.%s from public', f);
    if exists (select 1 from pg_roles where rolname = 'anon') then
      execute format('revoke all on function public.%s from anon, authenticated', f);
    end if;
    if exists (select 1 from pg_roles where rolname = 'service_role') then
      execute format('grant execute on function public.%s to service_role', f);
    end if;
  end loop;
end $$;

NOTIFY pgrst, 'reload schema';
