-- Shared (multi-instance) rate limiting for POST /api/marketing/leads.
create table if not exists public.lead_rate_limits (
  id bigserial primary key,
  ip text not null,
  created_at timestamptz not null default now()
);
create index if not exists lead_rate_limits_ip_created_idx
  on public.lead_rate_limits (ip, created_at desc);
alter table public.lead_rate_limits enable row level security;
-- No policies: only the backend service-role key can access it.
NOTIFY pgrst, 'reload schema';
