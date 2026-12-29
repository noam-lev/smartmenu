-- Waiter / bill calls from a table. Written only by the backend (service key).
create table if not exists public.service_calls (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  table_number int not null check (table_number between 1 and 9999),
  kind text not null check (kind in ('waiter', 'bill')),
  status text not null default 'open' check (status in ('open', 'handled')),
  client_ip_hash text,
  created_at timestamptz not null default now(),
  handled_at timestamptz
);

-- one open call of each kind per table
create unique index if not exists uq_service_calls_open
  on public.service_calls (restaurant_id, table_number, kind) where status = 'open';
create index if not exists idx_service_calls_recent on public.service_calls (restaurant_id, created_at desc);

alter table public.service_calls enable row level security;
drop policy if exists service_calls_select_member on public.service_calls;
create policy service_calls_select_member on public.service_calls
  for select using (public.is_restaurant_member(restaurant_id));

NOTIFY pgrst, 'reload schema';
