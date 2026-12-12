-- Stage 6a: owner self-signup.
--  * onboarding_drafts: server-side wizard state (resume after closing the page).
--  * usage_events: one table for quotas / rate limits (parses, slug checks, signups).
--  * profiles.max_restaurants (+ terms/signup source), restaurants.created_by / noindex_until.
--  * create_restaurant_for_owner(): the ONE way to create a restaurant (self-serve and
--    superadmin), in a single transaction, enforcing the per-account restaurant limit.
-- Additive only; safe to run twice.

-- ------------------------------------------------------------ columns
alter table public.profiles add column if not exists max_restaurants int not null default 2;
alter table public.profiles add column if not exists terms_accepted_at timestamptz;
alter table public.profiles add column if not exists signup_source text;
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'profiles_max_restaurants_chk') then
    alter table public.profiles
      add constraint profiles_max_restaurants_chk check (max_restaurants >= 0);
  end if;
end $$;

alter table public.restaurants add column if not exists created_by uuid
  references auth.users (id) on delete set null;
alter table public.restaurants add column if not exists noindex_until timestamptz;

-- ------------------------------------------------------------ onboarding_drafts
create table if not exists public.onboarding_drafts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  restaurant_name text not null,
  slug text not null,
  default_locale text not null default 'he',
  currency text not null default 'ILS',
  status text not null default 'details',
  image_urls jsonb not null default '[]'::jsonb,
  parsed_menu jsonb,
  error text,
  parse_started_at timestamptz,
  parse_usage_id bigint,
  restaurant_id uuid references public.restaurants (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint onboarding_drafts_status_chk check (
    status in ('details', 'uploaded', 'parsing', 'parsed', 'failed', 'published')
  )
);
create index if not exists onboarding_drafts_user_idx
  on public.onboarding_drafts (user_id, created_at desc);
alter table public.onboarding_drafts enable row level security;
-- No policies: only the backend (service role) reads/writes drafts.

-- ------------------------------------------------------------ usage_events
create table if not exists public.usage_events (
  id bigserial primary key,
  kind text not null,
  user_id uuid references auth.users (id) on delete set null,
  ip text,
  created_at timestamptz not null default now()
);
create index if not exists usage_events_user_idx
  on public.usage_events (kind, user_id, created_at desc);
create index if not exists usage_events_ip_idx
  on public.usage_events (kind, ip, created_at desc);
create index if not exists usage_events_kind_idx
  on public.usage_events (kind, created_at desc);
alter table public.usage_events enable row level security;
-- No policies: only the backend (service role).

-- ------------------------------------------------------------ create_restaurant_for_owner
-- p_spec keys: restaurant_name, restaurant_slug, currency, default_locale,
--   banner_image_url, qr_logo_url, item_images {"<cat>-<item>": url},
--   categories [{name_he, name_en, items [{name_he, name_en, description_he,
--   description_en, base_price}]}], plan_tier, status, trial_days, noindex_days.
-- p_owner_id may be null (superadmin onboarding without an owner yet).
-- p_enforce_limit: true for self-serve; superadmin passes false.
-- Errors (SQLSTATE P0001, message): 'slug_taken', 'restaurant_limit', 'invalid_spec'.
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
  v_cid uuid;
  v_iid uuid;
  v_cat jsonb;
  v_item jsonb;
  v_cat_idx int := 0;
  v_item_idx int;
  v_price numeric;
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
    'supported_locales', case when v_locale = 'en' then '["en","he"]'::jsonb else '["he","en"]'::jsonb end,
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

  for v_cat in select * from jsonb_array_elements(coalesce(p_spec->'categories', '[]'::jsonb)) loop
    if btrim(coalesce(v_cat->>'name_he', '')) <> '' then
      insert into categories (menu_id, name, sort_order, is_visible, translations)
      values (
        v_mid, btrim(v_cat->>'name_he'), v_cat_idx, true,
        jsonb_build_object('en', jsonb_build_object('name', btrim(coalesce(v_cat->>'name_en', ''))))
      )
      returning id into v_cid;
      v_cats := v_cats + 1;

      v_item_idx := 0;
      for v_item in select * from jsonb_array_elements(coalesce(v_cat->'items', '[]'::jsonb)) loop
        if btrim(coalesce(v_item->>'name_he', '')) <> '' then
          v_price := greatest(coalesce(nullif(v_item->>'base_price', '')::numeric, 0), 0);
          insert into menu_items (
            restaurant_id, menu_id, category_id, name, description, base_price,
            is_available, is_visible, sort_order, image_url, metadata, translations
          ) values (
            v_rid, v_mid, v_cid, btrim(v_item->>'name_he'),
            btrim(coalesce(v_item->>'description_he', '')), v_price,
            true, true, v_item_idx,
            nullif(p_spec->'item_images'->>(v_cat_idx::text || '-' || v_item_idx::text), ''),
            '{}'::jsonb,
            jsonb_build_object('en', jsonb_build_object(
              'name', btrim(coalesce(v_item->>'name_en', '')),
              'description', btrim(coalesce(v_item->>'description_en', ''))
            ))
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

revoke all on function public.create_restaurant_for_owner(uuid, jsonb, boolean) from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on function public.create_restaurant_for_owner(uuid, jsonb, boolean) from anon, authenticated';
  end if;
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    execute 'grant execute on function public.create_restaurant_for_owner(uuid, jsonb, boolean) to service_role';
  end if;
end $$;

NOTIFY pgrst, 'reload schema';
