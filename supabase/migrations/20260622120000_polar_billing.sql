-- Stage 7a: Polar subscription billing. Columns mirror what the Polar webhook writes, and
-- billing_events makes webhook delivery idempotent (one row per Polar event id).
alter table public.subscriptions add column if not exists billing_interval text;          -- 'month' | 'year'
alter table public.subscriptions add column if not exists cancel_at_period_end boolean not null default false;
alter table public.subscriptions add column if not exists past_due boolean not null default false;
alter table public.subscriptions add column if not exists provider_updated_at timestamptz; -- Polar modified_at of the last applied event

create unique index if not exists uq_subscriptions_external_subscription
  on public.subscriptions (payment_provider, external_subscription_id)
  where external_subscription_id is not null;

create table if not exists public.billing_events (
  event_id text primary key,
  event_type text not null,
  received_at timestamptz not null default now()
);
-- Service role only: no policies on purpose.
alter table public.billing_events enable row level security;
