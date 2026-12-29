-- Dishes that come in several sizes (small / large, glass / bottle ...).
-- Each size is a row in item_variants; this adds per-language size names, lets the menu-creation
-- functions insert several sizes, and lets the owner replace a dish's sizes in one transaction.
-- menu_items.base_price is kept at the cheapest size. Idempotent.

alter table public.item_variants
  add column if not exists translations jsonb not null default '{}'::jsonb;

-- Make `p_sizes` ([{id?, name, price, translations}]) the item's variants. Rows whose id is kept
-- keep it, so carts and order history stay valid. An empty list means a single price (p_price).
create or replace function public._replace_item_variants(
  p_item_id uuid,
  p_sizes jsonb,
  p_price numeric
) returns void
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_size jsonb;
  v_n int := 0;
  v_name text;
  v_price numeric;
  v_id uuid;
  v_kept uuid[];
  v_min numeric;
begin
  if jsonb_typeof(p_sizes) is distinct from 'array' or jsonb_array_length(p_sizes) = 0 then
    p_sizes := jsonb_build_array(jsonb_build_object('name', 'Regular', 'price', greatest(coalesce(p_price, 0), 0)));
  end if;

  select coalesce(array_agg(v.id), '{}') into v_kept
  from item_variants v
  where v.menu_item_id = p_item_id
    and v.id::text in (select s->>'id' from jsonb_array_elements(p_sizes) s);

  delete from item_variants where menu_item_id = p_item_id and not (id = any (v_kept));
  -- Free the names first, so two sizes can swap names without tripping the unique constraint.
  update item_variants set name = id::text where menu_item_id = p_item_id;

  for v_size in select * from jsonb_array_elements(p_sizes) loop
    v_n := v_n + 1;
    v_name := btrim(coalesce(v_size->>'name', ''));
    if v_name = '' then
      v_name := 'Size ' || v_n;
    end if;
    if exists (select 1 from item_variants where menu_item_id = p_item_id and name = v_name) then
      v_name := v_name || ' (' || v_n || ')';
    end if;
    v_price := greatest(coalesce(nullif(v_size->>'price', '')::numeric, 0), 0);
    v_min := least(coalesce(v_min, v_price), v_price);

    select k into v_id from unnest(v_kept) k where k::text = v_size->>'id';
    if v_id is not null then
      update item_variants
      set name = v_name, price = v_price, translations = coalesce(v_size->'translations', '{}'::jsonb)
      where id = v_id;
    else
      insert into item_variants (menu_item_id, name, price, translations)
      values (p_item_id, v_name, v_price, coalesce(v_size->'translations', '{}'::jsonb));
    end if;
  end loop;

  update menu_items set base_price = v_min where id = p_item_id;
end;
$$;

-- The owner editor's entry point: same, after checking the dish belongs to the restaurant.
create or replace function public.set_item_variants(
  p_restaurant_id uuid,
  p_item_id uuid,
  p_sizes jsonb,
  p_price numeric
) returns boolean
language plpgsql
security definer
set search_path to 'public'
as $$
begin
  perform 1 from menu_items where id = p_item_id and restaurant_id = p_restaurant_id for update;
  if not found then
    return false;
  end if;
  perform public._replace_item_variants(p_item_id, p_sizes, p_price);
  return true;
end;
$$;

create or replace function public._insert_menu_tree(
  p_restaurant_id uuid,
  p_menu_id uuid,
  p_spec jsonb
) returns jsonb
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_cid uuid;
  v_iid uuid;
  v_cat jsonb;
  v_item jsonb;
  v_cat_idx int := 0;
  v_item_idx int;
  v_price numeric;
  v_cat_name text;
  v_item_name text;
  v_cats int := 0;
  v_items int := 0;
begin
  for v_cat in select * from jsonb_array_elements(coalesce(p_spec->'categories', '[]'::jsonb)) loop
    -- Generic keys (name, translations); the legacy name_he / name_en pair is still understood.
    v_cat_name := btrim(coalesce(nullif(btrim(v_cat->>'name'), ''), v_cat->>'name_he', ''));
    if v_cat_name <> '' then
      insert into categories (menu_id, name, sort_order, is_visible, translations)
      values (
        p_menu_id, v_cat_name, v_cat_idx, true,
        case when jsonb_typeof(v_cat->'translations') = 'object' then v_cat->'translations'
             else jsonb_build_object('en', jsonb_build_object('name', btrim(coalesce(v_cat->>'name_en', '')))) end
      )
      returning id into v_cid;
      v_cats := v_cats + 1;

      v_item_idx := 0;
      for v_item in select * from jsonb_array_elements(coalesce(v_cat->'items', '[]'::jsonb)) loop
        v_item_name := btrim(coalesce(nullif(btrim(v_item->>'name'), ''), v_item->>'name_he', ''));
        if v_item_name <> '' then
          v_price := greatest(coalesce(nullif(v_item->>'base_price', '')::numeric, 0), 0);
          insert into menu_items (
            restaurant_id, menu_id, category_id, name, description, base_price,
            is_available, is_visible, sort_order, image_url, metadata, translations
          ) values (
            p_restaurant_id, p_menu_id, v_cid, v_item_name,
            btrim(coalesce(nullif(btrim(v_item->>'description'), ''), v_item->>'description_he', '')), v_price,
            true, true, v_item_idx,
            nullif(p_spec->'item_images'->>(v_cat_idx::text || '-' || v_item_idx::text), ''),
            '{}'::jsonb,
            case when jsonb_typeof(v_item->'translations') = 'object' then v_item->'translations'
                 else jsonb_build_object('en', jsonb_build_object(
                   'name', btrim(coalesce(v_item->>'name_en', '')),
                   'description', btrim(coalesce(v_item->>'description_en', ''))
                 )) end
          )
          returning id into v_iid;
          -- variants.price is the billing source of truth: a dish with several sizes gets one
          -- variant per size (and base_price = the cheapest), any other dish a Regular variant.
          if jsonb_typeof(v_item->'sizes') = 'array' and jsonb_array_length(v_item->'sizes') > 1 then
            perform public._replace_item_variants(v_iid, v_item->'sizes', v_price);
          else
            insert into item_variants (menu_item_id, name, price) values (v_iid, 'Regular', v_price);
          end if;
          v_items := v_items + 1;
        end if;
        v_item_idx := v_item_idx + 1;
      end loop;
    end if;
    v_cat_idx := v_cat_idx + 1;
  end loop;


  return jsonb_build_object('categories', v_cats, 'items', v_items);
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

  insert into item_variants (menu_item_id, name, price, translations)
  select d.new_id, v.name, v.price, v.translations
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
  foreach f in array array[
    '_replace_item_variants(uuid, jsonb, numeric)',
    'set_item_variants(uuid, uuid, jsonb, numeric)',
    '_insert_menu_tree(uuid, uuid, jsonb)',
    'duplicate_menu(uuid, jsonb, int)'
  ] loop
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
