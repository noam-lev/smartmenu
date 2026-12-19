-- Platform-wide settings editable by the superadmin (first use: per-plan limit overrides,
-- key 'plan_limits', e.g. {"pro": {"max_items": 1200}}). Additive; safe to run twice.
-- Service-role only: RLS on, no policies. Without a row the backend uses its code defaults.
create table if not exists public.platform_settings (
  key text primary key,
  value jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
alter table public.platform_settings enable row level security;
