-- Restaurant languages in the wizard (i18n plan, PR 3).
-- _insert_menu_tree and create_restaurant_for_owner now understand the generic draft format
--   categories [{name, translations {loc: {name}}, items [{name, description, base_price,
--   translations {loc: {name, description}}}]}]  and  p_spec.supported_locales [...]
-- and still accept the legacy name_he / name_en pair (the backend sends both, so the order of
-- deploy and migration does not matter). Idempotent: create or replace; same signatures.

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
          -- variants.price is the billing source of truth: every item gets a Regular variant.
          insert into item_variants (menu_item_id, name, price) values (v_iid, 'Regular', v_price);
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

create or replace function public.create_restaurant_for_owner(
  p_owner_id uuid,
  p_spec jsonb,
  p_enforce_limit boolean default true
) returns jsonb
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_name text := btrim(coalesce(p_spec->>'restaurant_name', ''));
  v_slug text := lower(btrim(coalesce(p_spec->>'restaurant_slug', '')));
  v_locale text := lower(coalesce(nullif(btrim(p_spec->>'default_locale'), ''), 'he'));
  v_settings jsonb;
  v_limit int;
  v_owned int;
  v_rid uuid;
  v_mid uuid;
  v_counts jsonb;
  v_cats int := 0;
  v_items int := 0;
  v_trial_days int := nullif(p_spec->>'trial_days', '')::int;
  v_noindex_days int := nullif(p_spec->>'noindex_days', '')::int;
begin
  if v_name = '' or v_slug = '' then
    raise exception 'invalid_spec';
  end if;

  if p_owner_id is not null and p_enforce_limit then
    -- Lock the owner's profile row so two concurrent creates cannot both pass the limit.
    select max_restaurants into v_limit from profiles where id = p_owner_id for update;
    if not found then
      raise exception 'invalid_spec';
    end if;
    select count(*) into v_owned from restaurant_members
      where user_id = p_owner_id and role = 'owner';
    if v_owned >= v_limit then
      raise exception 'restaurant_limit';
    end if;
  end if;

  if exists (select 1 from restaurants where lower(slug) = v_slug) then
    raise exception 'slug_taken';
  end if;

  v_settings := jsonb_strip_nulls(jsonb_build_object(
    'default_locale', v_locale,
    'supported_locales', case
      when jsonb_typeof(p_spec->'supported_locales') = 'array' and jsonb_array_length(p_spec->'supported_locales') > 0
        then p_spec->'supported_locales'
      when v_locale = 'en' then '["en","he"]'::jsonb
      else '["he","en"]'::jsonb end,
    'currency', coalesce(nullif(p_spec->>'currency', ''), 'ILS'),
    'theme_color', '#111827',
    'banner_image_url', nullif(p_spec->>'banner_image_url', ''),
    'qr_logo_url', nullif(p_spec->>'qr_logo_url', '')
  ));

  begin
    insert into restaurants (name, slug, is_active, settings, created_by, noindex_until)
    values (
      v_name, v_slug, true, v_settings, p_owner_id,
      case when v_noindex_days is not null then now() + make_interval(days => v_noindex_days) end
    )
    returning id into v_rid;
  exception when unique_violation then
    raise exception 'slug_taken';
  end;

  insert into menus (restaurant_id, name, slug, is_active) values (v_rid, 'Main Menu', 'main-menu', true)
    returning id into v_mid;

  v_counts := public._insert_menu_tree(v_rid, v_mid, p_spec);
  v_cats := (v_counts->>'categories')::int;
  v_items := (v_counts->>'items')::int;

  if p_owner_id is not null then
    insert into restaurant_members (restaurant_id, user_id, role) values (v_rid, p_owner_id, 'owner');
  end if;

  insert into subscriptions (restaurant_id, plan_tier, status, current_period_end)
  values (
    v_rid,
    coalesce(nullif(p_spec->>'plan_tier', ''), 'free'),
    coalesce(nullif(p_spec->>'status', ''), 'active'),
    case when v_trial_days is not null then now() + make_interval(days => v_trial_days) end
  );

  return jsonb_build_object(
    'restaurant_id', v_rid,
    'menu_id', v_mid,
    'restaurant_slug', v_slug,
    'restaurant_name', v_name,
    'categories_imported', v_cats,
    'items_imported', v_items
  );
end;
$$;


notify pgrst, 'reload schema';
