-- Orders: data retention. Idempotent; run on dev first, then prod.
--  * after 30 days: personal details of orders and calls are erased
--  * after 90 days: detailed orders are rolled up into one summary per restaurant and day, then deleted
-- Runs every night through pg_cron (available on Supabase; skipped where it is not).

create table if not exists public.order_daily_stats (
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  day date not null,                 -- in the restaurant's time zone
  currency text not null,
  orders_count int not null default 0,      -- accepted or completed
  cancelled_count int not null default 0,   -- cancelled or never accepted
  revenue numeric not null default 0,
  tax_amount numeric not null default 0,
  primary key (restaurant_id, day, currency)
);

create table if not exists public.order_daily_items (
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  day date not null,
  currency text not null,
  name text not null,
  variant_name text not null default '',
  menu_item_id uuid,                 -- no foreign key: the dish may be deleted later
  quantity int not null default 0,
  revenue numeric not null default 0,
  primary key (restaurant_id, day, currency, name, variant_name)
);

alter table public.order_daily_stats enable row level security;
alter table public.order_daily_items enable row level security;
drop policy if exists order_daily_stats_select_member on public.order_daily_stats;
create policy order_daily_stats_select_member on public.order_daily_stats
  for select using (public.is_restaurant_member(restaurant_id));
drop policy if exists order_daily_items_select_member on public.order_daily_items;
create policy order_daily_items_select_member on public.order_daily_items
  for select using (public.is_restaurant_member(restaurant_id));

create or replace function public.purge_old_order_data()
returns jsonb
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_personal timestamptz := now() - interval '30 days';
  v_detail timestamptz := now() - interval '90 days';
  v_ids uuid[];
  v_anonymized int;
  v_deleted int := 0;
begin
  update orders set guest_label = null, customer_phone = null, notes = '',
      client_ip_hash = null, device_id = null
    where created_at < v_personal
      and (guest_label is not null or customer_phone is not null or notes <> ''
           or client_ip_hash is not null or device_id is not null);
  get diagnostics v_anonymized = row_count;
  update order_lines set notes = '' where created_at < v_personal and notes <> '';
  update service_calls set client_ip_hash = null
    where created_at < v_personal and client_ip_hash is not null;
  -- A block is only an IP hash and a device id, so it expires too.
  delete from blocked_order_clients where created_at < v_personal;

  -- Lock first so the summary and the delete cover exactly the same orders.
  select array_agg(id) into v_ids
    from (select id from orders where created_at < v_detail for update) old;

  if v_ids is not null then
    insert into order_daily_stats as s
      (restaurant_id, day, currency, orders_count, cancelled_count, revenue, tax_amount)
    select o.restaurant_id,
        (o.created_at at time zone coalesce(nullif(r.settings->>'timezone', ''), 'Asia/Jerusalem'))::date,
        o.currency,
        count(*) filter (where o.status in ('in_progress', 'completed')),
        count(*) filter (where o.status in ('new', 'cancelled')),
        coalesce(sum(o.total) filter (where o.status in ('in_progress', 'completed')), 0),
        coalesce(sum(o.tax_amount) filter (where o.status in ('in_progress', 'completed')), 0)
      from orders o join restaurants r on r.id = o.restaurant_id
      where o.id = any (v_ids)
      group by 1, 2, 3
    on conflict (restaurant_id, day, currency) do update set
      orders_count = s.orders_count + excluded.orders_count,
      cancelled_count = s.cancelled_count + excluded.cancelled_count,
      revenue = s.revenue + excluded.revenue,
      tax_amount = s.tax_amount + excluded.tax_amount;

    insert into order_daily_items as i
      (restaurant_id, day, currency, name, variant_name, menu_item_id, quantity, revenue)
    select o.restaurant_id,
        (o.created_at at time zone coalesce(nullif(r.settings->>'timezone', ''), 'Asia/Jerusalem'))::date,
        o.currency, l.name_snapshot, l.variant_name,
        (array_agg(l.menu_item_id) filter (where l.menu_item_id is not null))[1],
        sum(l.quantity), sum(l.line_total)
      from orders o
      join restaurants r on r.id = o.restaurant_id
      join order_lines l on l.order_id = o.id
      where o.id = any (v_ids) and o.status in ('in_progress', 'completed')
      group by 1, 2, 3, 4, 5
    on conflict (restaurant_id, day, currency, name, variant_name) do update set
      quantity = i.quantity + excluded.quantity,
      revenue = i.revenue + excluded.revenue,
      menu_item_id = coalesce(excluded.menu_item_id, i.menu_item_id);

    delete from orders where id = any (v_ids);  -- lines, events and print jobs cascade
    get diagnostics v_deleted = row_count;
  end if;
  delete from service_calls where created_at < v_detail;

  return jsonb_build_object('anonymized', v_anonymized, 'deleted', v_deleted);
end;
$$;

revoke all on function public.purge_old_order_data() from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on function public.purge_old_order_data() from anon, authenticated;
  end if;
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant execute on function public.purge_old_order_data() to service_role;
  end if;
end $$;

do $$ begin
  if exists (select 1 from pg_available_extensions where name = 'pg_cron') then
    create extension if not exists pg_cron with schema pg_catalog;
    -- Scheduling under the same name again replaces the job.
    perform cron.schedule('purge-old-order-data', '15 1 * * *', 'select public.purge_old_order_data()');
  end if;
end $$;

NOTIFY pgrst, 'reload schema';
