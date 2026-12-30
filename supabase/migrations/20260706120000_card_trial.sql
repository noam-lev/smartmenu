-- Card trial: add a card during the free trial, first charge 60 days after the restaurant was created.
-- Run on dev first, then prod, BEFORE deploying the backend that uses these columns.
alter table public.subscriptions add column if not exists billed_tier text;              -- plan Polar charges
alter table public.subscriptions add column if not exists card_trial_end timestamptz;    -- set while Polar says "trialing"
alter table public.subscriptions add column if not exists card_reminder_sent_at timestamptz;

-- platform_stats again: card trials are trials, not paying customers.
create or replace function public.platform_stats()
returns jsonb
language sql
stable
security definer
set search_path to 'public'
as $$
  with subs as (
    -- one row per restaurant: the newest subscription
    select distinct on (restaurant_id) restaurant_id,
        -- a card trial counts under the plan it will be charged for
        coalesce(billed_tier, plan_tier::text) as plan,
        case when card_trial_end > now() then 'trialing' else status::text end as status,
        coalesce(card_trial_end, current_period_end) as current_period_end, payment_provider::text as provider, billing_interval,
        cancel_at_period_end, past_due, updated_at
      from subscriptions
      order by restaurant_id, updated_at desc nulls last
  ),
  views as (
    select restaurant_id, count(*) as n, max(created_at) as last_at
      from events
      where event_type = 'menu_viewed' and created_at >= now() - interval '30 days'
      group by 1
  ),
  sales as (
    select restaurant_id, count(*) as n, max(created_at) as last_at
      from orders
      where status in ('in_progress', 'completed') and created_at >= now() - interval '30 days'
      group by 1
  ),
  used as (
    select r.id,
        greatest(v.last_at, o.last_at) as last_at, coalesce(v.n, 0) as views, coalesce(o.n, 0) as orders
      from restaurants r
      left join views v on v.restaurant_id = r.id
      left join sales o on o.restaurant_id = r.id
  ),
  scans as (
    -- each scan counts once, under the best plan among the restaurants its account owns
    select coalesce((
          select s.plan from restaurant_members m join subs s on s.restaurant_id = m.restaurant_id
            where m.user_id = u.user_id and m.role = 'owner'
            order by array_position(array['enterprise', 'pro', 'starter', 'free'], s.plan) limit 1
        ), 'none') as plan,
        u.kind
      from usage_events u
      where u.kind in ('parse', 'parse_failed') and u.created_at >= now() - interval '30 days'
  )
  select jsonb_build_object(
    'restaurants', (select jsonb_build_object(
        'total', count(*),
        'new_30d', count(*) filter (where created_at >= now() - interval '30 days')) from restaurants),
    'active_7d', (select count(*) from used where last_at >= now() - interval '7 days'),
    'active_30d', (select count(*) from used where last_at is not null),
    'trials', (select count(*) from subs where status = 'trialing'),
    'trials_ending', coalesce((select jsonb_agg(jsonb_build_object(
          'name', r.name, 'slug', r.slug, 'ends_at', s.current_period_end) order by s.current_period_end)
        from subs s join restaurants r on r.id = s.restaurant_id
        where s.status = 'trialing' and s.current_period_end between now() and now() + interval '7 days'), '[]'::jsonb),
    'plans', coalesce((select jsonb_agg(jsonb_build_object(
          'plan', plan, 'provider', provider, 'interval', billing_interval, 'count', n) order by plan, provider, billing_interval)
        from (select plan, coalesce(provider, 'manual') as provider, billing_interval, count(*) as n
                from subs where plan <> 'free' and (status = 'active' or (status = 'trialing' and provider is null)) group by 1, 2, 3) x), '[]'::jsonb),
    'canceling', (select count(*) from subs where cancel_at_period_end and plan <> 'free'),
    'past_due', (select count(*) from subs where past_due),
    'canceled_30d', (select count(*) from subs
        where provider = 'polar' and plan = 'free' and updated_at >= now() - interval '30 days'),
    'scans', coalesce((select jsonb_agg(jsonb_build_object('plan', plan, 'ok', ok, 'failed', failed) order by plan)
        from (select plan, count(*) filter (where kind = 'parse') as ok,
                  count(*) filter (where kind = 'parse_failed') as failed
                from scans group by 1) x), '[]'::jsonb),
    'top', coalesce((select jsonb_agg(jsonb_build_object(
          'name', r.name, 'slug', r.slug, 'plan', coalesce(s.plan, 'free'), 'views', u.views, 'orders', u.orders)
          order by u.views desc, u.orders desc, r.name)
        from (select * from used where last_at is not null order by views desc, orders desc limit 20) u
        join restaurants r on r.id = u.id
        left join subs s on s.restaurant_id = u.id), '[]'::jsonb)
  )
$$;

revoke all on function public.platform_stats() from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on function public.platform_stats() from anon, authenticated;
  end if;
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant execute on function public.platform_stats() to service_role;
  end if;
end $$;

NOTIFY pgrst, 'reload schema';
