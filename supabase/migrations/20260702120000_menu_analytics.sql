-- Analytics: what diners do on menu pages. Idempotent; run on dev first, then prod.
--  * raw rows live in `events` for 30 days
--  * older days are rolled up into one count per restaurant, day, metric and key, then deleted
-- No IP is stored: `visitor` is a hash that changes every day.

alter table public.events add column if not exists menu_id uuid;
alter table public.events add column if not exists category_id uuid;
alter table public.events add column if not exists locale text;
alter table public.events add column if not exists source text;     -- qr | table | link
alter table public.events add column if not exists visitor text;
alter table public.events add column if not exists lcp_ms int;      -- menu_viewed only
create index if not exists idx_events_created_at on public.events (created_at);

create table if not exists public.menu_daily_stats (
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  day date not null,                 -- in the restaurant's time zone
  metric text not null,              -- event, visitors, item, cart, category, locale, source, hour, lcp_sum, lcp_count
  key text not null default '',
  count bigint not null default 0,
  primary key (restaurant_id, day, metric, key)
);

alter table public.menu_daily_stats enable row level security;
drop policy if exists menu_daily_stats_select_member on public.menu_daily_stats;
create policy menu_daily_stats_select_member on public.menu_daily_stats
  for select using (public.is_restaurant_member(restaurant_id));

create or replace function public.rollup_menu_events()
returns int
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_deleted int;
begin
  -- Whole local days only, so a day's visitors are counted once. One statement: the rows
  -- summed are exactly the rows deleted.
  with old as (
    delete from events e
      using restaurants r
      where r.id = e.restaurant_id
        and e.created_at < now() - interval '30 days'
        and (e.created_at at time zone coalesce(nullif(r.settings->>'timezone', ''), 'Asia/Jerusalem'))::date
          < ((now() - interval '30 days') at time zone coalesce(nullif(r.settings->>'timezone', ''), 'Asia/Jerusalem'))::date
      returning e.restaurant_id, e.event_type, e.item_id, e.category_id, e.locale, e.source, e.visitor, e.lcp_ms,
        e.created_at at time zone coalesce(nullif(r.settings->>'timezone', ''), 'Asia/Jerusalem') as local_at
  ),
  totals (restaurant_id, day, metric, key, count) as (
    select restaurant_id, local_at::date, 'event', event_type::text, count(*) from old group by 1, 2, 4
    union all
    select restaurant_id, local_at::date, 'visitors', '', count(distinct visitor) from old group by 1, 2
    union all
    select restaurant_id, local_at::date,
        case event_type when 'item_opened' then 'item' else 'cart' end, item_id::text, count(*)
      from old where event_type in ('item_opened', 'cart_item_added') and item_id is not null group by 1, 2, 3, 4
    union all
    select restaurant_id, local_at::date, 'category', category_id::text, count(*)
      from old where event_type = 'category_viewed' and category_id is not null group by 1, 2, 4
    union all
    select restaurant_id, local_at::date, 'locale', coalesce(locale, ''), count(*)
      from old where event_type = 'menu_viewed' group by 1, 2, 4
    union all
    select restaurant_id, local_at::date, 'source', coalesce(source, ''), count(*)
      from old where event_type = 'menu_viewed' group by 1, 2, 4
    union all
    select restaurant_id, local_at::date, 'hour', extract(hour from local_at)::int::text, count(*)
      from old where event_type = 'menu_viewed' group by 1, 2, 4
    union all
    select restaurant_id, local_at::date, 'lcp_sum', '', sum(lcp_ms) from old where lcp_ms is not null group by 1, 2
    union all
    select restaurant_id, local_at::date, 'lcp_count', '', count(*) from old where lcp_ms is not null group by 1, 2
  ),
  saved as (
    insert into menu_daily_stats as s (restaurant_id, day, metric, key, count)
    select * from totals
    on conflict (restaurant_id, day, metric, key) do update set count = s.count + excluded.count
  )
  select count(*) into v_deleted from old;
  return v_deleted;
end;
$$;

revoke all on function public.rollup_menu_events() from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on function public.rollup_menu_events() from anon, authenticated;
  end if;
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant execute on function public.rollup_menu_events() to service_role;
  end if;
end $$;

do $$ begin
  if exists (select 1 from pg_available_extensions where name = 'pg_cron') then
    create extension if not exists pg_cron with schema pg_catalog;
    perform cron.schedule('rollup-menu-events', '45 1 * * *', 'select public.rollup_menu_events()');
  end if;
end $$;

NOTIFY pgrst, 'reload schema';
