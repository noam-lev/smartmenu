-- Baseline of the schema that existed in the live DB before migrations were tracked.
-- Reconstructed from catalog queries run on the live DB (2026-12-10). Idempotent:
-- on the live DB it changes nothing; on an empty DB it builds the base schema that
-- later migrations (modifiers, lead_rate_limits, RLS) build on.
-- Sorts first on purpose.

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------- core tables
create table if not exists public.restaurants (
  id uuid primary key default gen_random_uuid(),
  name varchar not null,
  slug varchar not null,
  is_active boolean default true,
  settings jsonb default '{}'::jsonb,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);
create unique index if not exists idx_restaurant_slug_lower
  on public.restaurants (lower(slug::text));

create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text not null,
  full_name text,
  role text default 'owner',
  created_at timestamptz default now()
);

create table if not exists public.restaurant_members (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid references public.restaurants (id) on delete cascade,
  user_id uuid references auth.users (id) on delete cascade,
  role text default 'owner',
  created_at timestamptz default now(),
  unique (restaurant_id, user_id)
);

create table if not exists public.subscriptions (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid references public.restaurants (id) on delete cascade,
  plan_tier varchar not null default 'free',
  status varchar not null default 'active',
  current_period_end timestamptz,
  payment_provider varchar,
  external_customer_id varchar,
  external_subscription_id varchar,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);
create index if not exists idx_active_subscriptions
  on public.subscriptions (restaurant_id) where status::text = 'active';

create table if not exists public.menus (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid references public.restaurants (id) on delete cascade,
  name varchar not null,
  is_active boolean default true,
  created_at timestamptz default now(),
  updated_at timestamptz default now(),
  translations jsonb not null default '{}'::jsonb
);
create index if not exists idx_menus_restaurant on public.menus (restaurant_id);

create table if not exists public.categories (
  id uuid primary key default gen_random_uuid(),
  menu_id uuid references public.menus (id) on delete cascade,
  name varchar not null,
  sort_order int not null default 0,
  is_visible boolean default true,
  created_at timestamptz default now(),
  translations jsonb not null default '{}'::jsonb,
  header_color text
);
create index if not exists idx_categories_menu on public.categories (menu_id);

create table if not exists public.menu_items (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid references public.restaurants (id) on delete cascade,
  menu_id uuid references public.menus (id) on delete cascade,
  category_id uuid references public.categories (id) on delete set null,
  name varchar not null,
  description text,
  base_price numeric not null,
  is_available boolean default true,
  is_visible boolean default true,
  sort_order int not null default 0,
  image_url text,
  metadata jsonb default '{}'::jsonb,
  translations jsonb default '{}'::jsonb,
  created_at timestamptz default now()
);
create index if not exists idx_items_restaurant on public.menu_items (restaurant_id);
create index if not exists idx_items_menu on public.menu_items (menu_id);
create index if not exists idx_items_category on public.menu_items (category_id);

create table if not exists public.item_variants (
  id uuid primary key default gen_random_uuid(),
  menu_item_id uuid references public.menu_items (id) on delete cascade,
  name varchar not null default 'Regular',
  price numeric not null,
  created_at timestamptz default now(),
  constraint unique_variant_per_item unique (menu_item_id, name)
);
create index if not exists idx_variants_item on public.item_variants (menu_item_id);

create table if not exists public.upsell_rules (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid references public.restaurants (id) on delete cascade,
  trigger_item_id uuid references public.menu_items (id) on delete cascade,
  offer_item_id uuid references public.menu_items (id) on delete cascade,
  custom_message text,
  discount_price numeric,
  created_at timestamptz default now(),
  translations jsonb not null default '{}'::jsonb,
  constraint check_different_items check (trigger_item_id <> offer_item_id)
);
create index if not exists idx_upsell_trigger on public.upsell_rules (trigger_item_id);

create table if not exists public.events (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid references public.restaurants (id) on delete cascade,
  event_type varchar not null,
  item_id uuid references public.menu_items (id) on delete set null,
  created_at timestamptz default now()
);
create index if not exists idx_events_analytics
  on public.events (restaurant_id, event_type, created_at);

-- ------------------------------------------------------------ orders (phase 3)
create table if not exists public.orders (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  display_number int not null,
  source varchar not null,
  table_number int,
  guest_label text,
  subtotal numeric not null,
  currency varchar not null,
  status varchar not null default 'new',
  notes text not null default '',
  idempotency_key text not null,
  created_at timestamptz not null default now(),
  completed_at timestamptz,
  constraint orders_completed_at_consistency_chk check (
    (status::text = 'new' and completed_at is null)
    or (status::text = 'completed' and completed_at is not null)),
  constraint orders_currency_check check (currency::text ~ '^[A-Z]{3}$'),
  constraint orders_idempotency_key_check check (char_length(trim(both from idempotency_key)) > 0),
  constraint orders_idempotency_key_key unique (idempotency_key),
  constraint orders_restaurant_display_number_uk unique (restaurant_id, display_number),
  constraint orders_status_check check (status::text in ('new', 'completed')),
  constraint orders_subtotal_check check (subtotal >= 0),
  constraint orders_table_number_positive_chk check (table_number is null or table_number > 0)
);
create index if not exists idx_orders_restaurant_status_created_desc
  on public.orders (restaurant_id, status, created_at desc);
create index if not exists idx_orders_restaurant_created_desc
  on public.orders (restaurant_id, created_at desc);
create index if not exists idx_orders_restaurant_completed_at_desc
  on public.orders (restaurant_id, completed_at desc);

create table if not exists public.order_lines (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references public.orders (id) on delete cascade,
  menu_item_id uuid not null references public.menu_items (id),
  quantity int not null check (quantity > 0),
  unit_price numeric not null check (unit_price >= 0),
  line_total numeric not null check (line_total >= 0),
  name_snapshot text not null,
  modifier_snapshot jsonb not null default '[]'::jsonb,
  notes text not null default '',
  created_at timestamptz not null default now(),
  constraint order_lines_name_snapshot_not_blank_chk
    check (char_length(trim(both from name_snapshot)) > 0)
);
create index if not exists idx_order_lines_order_id on public.order_lines (order_id);
create index if not exists idx_order_lines_menu_item_id on public.order_lines (menu_item_id);

-- ------------------------------------------------------------------ functions
create or replace function public.is_superadmin()
returns boolean language sql stable security definer set search_path to 'public' as $$
  select exists (
    select 1 from public.profiles p where p.id = auth.uid() and p.role = 'superadmin'
  );
$$;

create or replace function public.is_restaurant_member(rest_id uuid)
returns boolean language sql stable security definer set search_path to 'public' as $$
  select exists (
    select 1 from public.restaurant_members rm
    where rm.restaurant_id = rest_id and rm.user_id = auth.uid()
  );
$$;

create or replace function public.can_read_restaurant_orders(p_restaurant_id uuid)
returns boolean language sql stable security definer set search_path to 'public' as $$
  select public.is_superadmin() or public.is_restaurant_member(p_restaurant_id);
$$;

create or replace function public.can_read_order_lines(p_order_id uuid)
returns boolean language sql stable security definer set search_path to 'public' as $$
  select exists (
    select 1 from public.orders o
    where o.id = p_order_id and public.can_read_restaurant_orders(o.restaurant_id)
  );
$$;

create or replace function public.bump_active_menus_updated_at(p_restaurant_id uuid)
returns void language plpgsql as $$
begin
  update menus set updated_at = now()
  where restaurant_id = p_restaurant_id and is_active = true;
end;
$$;

create or replace function public.trg_orders_assign_display_number()
returns trigger language plpgsql as $$
declare
  v_next integer;
begin
  if new.display_number is not null and new.display_number > 0 then
    return new;
  end if;
  perform 1 from public.restaurants where id = new.restaurant_id for update;
  select coalesce(max(o.display_number), 0) + 1 into v_next
  from public.orders o where o.restaurant_id = new.restaurant_id;
  new.display_number := v_next;
  return new;
end;
$$;

drop trigger if exists orders_assign_display_number on public.orders;
create trigger orders_assign_display_number
  before insert on public.orders
  for each row execute function public.trg_orders_assign_display_number();

-- Creates a profile row for every new auth user. search_path pinned (security definer).
create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path to 'public' as $$
begin
  insert into public.profiles (id, email, full_name)
  values (new.id, new.email, new.raw_user_meta_data->>'full_name');
  return new;
end;
$$;

-- Attach the trigger on auth.users only if no trigger already calls handle_new_user
-- (the live DB has one under an unknown name; a second would double-insert profiles).
do $$
begin
  if not exists (
    select 1 from pg_trigger t
    where t.tgrelid = 'auth.users'::regclass
      and not t.tgisinternal
      and t.tgfoid = 'public.handle_new_user'::regproc
  ) then
    create trigger on_auth_user_created
      after insert on auth.users
      for each row execute function public.handle_new_user();
  end if;
end $$;

-- ------------------------------------------------- RLS already on in live DB
alter table public.restaurant_members enable row level security;
alter table public.profiles enable row level security;
alter table public.subscriptions enable row level security;
alter table public.orders enable row level security;
alter table public.order_lines enable row level security;

drop policy if exists "Users can view their own memberships" on public.restaurant_members;
create policy "Users can view their own memberships" on public.restaurant_members
  for select using (auth.uid() = user_id);

drop policy if exists "Users can view subscriptions for their restaurants" on public.subscriptions;
create policy "Users can view subscriptions for their restaurants" on public.subscriptions
  for select using (public.is_restaurant_member(restaurant_id));

drop policy if exists order_lines_select_authenticated on public.order_lines;
create policy order_lines_select_authenticated on public.order_lines
  for select using (public.can_read_order_lines(order_id));

drop policy if exists orders_select_restaurant_member on public.orders;
create policy orders_select_restaurant_member on public.orders
  for select using (public.is_restaurant_member(restaurant_id));

drop policy if exists orders_select_superadmin on public.orders;
create policy orders_select_superadmin on public.orders
  for select using (public.is_superadmin());

-- RLS on the remaining menu tables is enabled in 20260610120000_enable_rls_menu_tables.sql.
NOTIFY pgrst, 'reload schema';
