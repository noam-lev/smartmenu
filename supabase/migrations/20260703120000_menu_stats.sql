-- Owner statistics screen: the table a diner scanned, and one function that sums a
-- restaurant's last N days. Idempotent; run on dev first, then prod, after menu_analytics.

alter table public.events add column if not exists table_number int;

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
      returning e.restaurant_id, e.event_type, e.item_id, e.category_id, e.locale, e.source, e.visitor, e.lcp_ms, e.table_number,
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
    select restaurant_id, local_at::date, 'table', table_number::text, count(*)
      from old where event_type = 'menu_viewed' and table_number is not null group by 1, 2, 4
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

-- The last p_days local days, today included. Raw events are kept 30 days, so p_days <= 30.
create or replace function public.menu_stats(p_restaurant_id uuid, p_days int, p_locale text default 'he')
returns jsonb
language sql
stable
security definer
set search_path to 'public'
as $$
  with zone as (
    select coalesce(nullif(settings->>'timezone', ''), 'Asia/Jerusalem') as tz
      from restaurants where id = p_restaurant_id
  ),
  span as (
    select tz, (now() at time zone tz)::date - (least(greatest(p_days, 1), 30) - 1) as first_day,
        (now() at time zone tz)::date as last_day
      from zone
  ),
  ev as (
    select e.event_type, e.item_id, e.locale, e.source, e.visitor, e.table_number,
        e.created_at at time zone s.tz as local_at
      from events e, span s
      where e.restaurant_id = p_restaurant_id
        and e.created_at >= (s.first_day::timestamp at time zone s.tz)
  ),
  views as (select * from ev where event_type = 'menu_viewed'),
  ord as (
    select o.currency, o.total, (o.created_at at time zone s.tz)::date as day
      from orders o, span s
      where o.restaurant_id = p_restaurant_id
        and o.status in ('in_progress', 'completed')
        and o.created_at >= (s.first_day::timestamp at time zone s.tz)
  ),
  daily as (
    select d::date as day,
        (select count(*) from views v where v.local_at::date = d::date) as views,
        (select count(*) from ord o where o.day = d::date) as orders
      from span s, generate_series(s.first_day, s.last_day, interval '1 day') d
  ),
  dishes as (
    select e.item_id,
        count(*) filter (where e.event_type = 'item_opened') as opened,
        count(*) filter (where e.event_type = 'cart_item_added') as added
      from ev e
      where e.item_id is not null and e.event_type in ('item_opened', 'cart_item_added')
      group by 1
      order by 2 desc, 3 desc, 1
      limit 10
  )
  select jsonb_build_object(
    'views', (select count(*) from views),
    'visitors', (select count(distinct (local_at::date, visitor)) from views),
    'daily', coalesce((select jsonb_agg(jsonb_build_object('day', day, 'views', views, 'orders', orders)
                        order by day) from daily), '[]'::jsonb),
    'dishes', coalesce((select jsonb_agg(jsonb_build_object(
                          'name', coalesce(nullif(i.translations->p_locale->>'name', ''), i.name),
                          'opened', d.opened, 'added', d.added) order by d.opened desc, d.added desc, i.name)
                        from dishes d join menu_items i on i.id = d.item_id
                        where i.restaurant_id = p_restaurant_id), '[]'::jsonb),
    'languages', coalesce((select jsonb_agg(jsonb_build_object('key', key, 'count', n) order by n desc, key)
                  from (select coalesce(locale, '') as key, count(*) as n from views group by 1) x), '[]'::jsonb),
    'hours', coalesce((select jsonb_agg(jsonb_build_object('key', key, 'count', n) order by key)
                  from (select extract(hour from local_at)::int as key, count(*) as n from views group by 1) x), '[]'::jsonb),
    'sources', coalesce((select jsonb_agg(jsonb_build_object('key', key, 'count', n) order by n desc, key)
                  from (select coalesce(source, 'link') as key, count(*) as n from views group by 1) x), '[]'::jsonb),
    'tables', coalesce((select jsonb_agg(jsonb_build_object('key', key, 'count', n) order by key)
                  from (select table_number as key, count(*) as n from views
                        where table_number is not null group by 1) x), '[]'::jsonb),
    'orders', (select count(*) from ord),
    'revenue', coalesce((select jsonb_agg(jsonb_build_object('currency', currency, 'total', total) order by total desc)
                  from (select currency, sum(total) as total from ord group by 1) x), '[]'::jsonb),
    'waiter_calls', (select count(*) from service_calls c, span s
                      where c.restaurant_id = p_restaurant_id
                        and c.created_at >= (s.first_day::timestamp at time zone s.tz))
  )
$$;

revoke all on function public.menu_stats(uuid, int, text) from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on function public.menu_stats(uuid, int, text) from anon, authenticated;
  end if;
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant execute on function public.menu_stats(uuid, int, text) to service_role;
  end if;
end $$;

NOTIFY pgrst, 'reload schema';
