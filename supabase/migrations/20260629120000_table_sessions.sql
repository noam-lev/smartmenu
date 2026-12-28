-- Table visits: opened by a table's first order, closed by staff (the bill).
create table if not exists public.table_sessions (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  table_number int not null check (table_number between 1 and 9999),
  opened_at timestamptz not null default now(),
  closed_at timestamptz,
  closed_by uuid,
  total numeric(12, 2)  -- what the visit came to, kept when it is closed
);

create unique index if not exists uq_table_sessions_open
  on public.table_sessions (restaurant_id, table_number) where closed_at is null;
create index if not exists idx_table_sessions_recent
  on public.table_sessions (restaurant_id, opened_at desc);

alter table public.orders
  add column if not exists table_session_id uuid references public.table_sessions (id) on delete set null,
  add column if not exists served_at timestamptz;
create index if not exists idx_orders_table_session
  on public.orders (table_session_id) where table_session_id is not null;

-- Every order of a table joins the open visit, however it was placed.
create or replace function public.attach_table_session() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.table_number is null or new.table_session_id is not null then
    return new;
  end if;
  -- a visit nobody closed: no order for 12 hours means those people left
  update table_sessions s set closed_at = now()
   where s.restaurant_id = new.restaurant_id and s.table_number = new.table_number
     and s.closed_at is null and s.opened_at < now() - interval '12 hours'
     and not exists (select 1 from orders o
                      where o.table_session_id = s.id and o.created_at > now() - interval '12 hours');
  insert into table_sessions (restaurant_id, table_number)
  values (new.restaurant_id, new.table_number)
  on conflict (restaurant_id, table_number) where closed_at is null do nothing;
  select id into new.table_session_id from table_sessions
   where restaurant_id = new.restaurant_id and table_number = new.table_number and closed_at is null;
  return new;
end $$;

drop trigger if exists trg_orders_table_session on public.orders;
create trigger trg_orders_table_session before insert on public.orders
  for each row execute function public.attach_table_session();

alter table public.table_sessions enable row level security;
drop policy if exists table_sessions_select_member on public.table_sessions;
create policy table_sessions_select_member on public.table_sessions
  for select using (public.is_restaurant_member(restaurant_id));

NOTIFY pgrst, 'reload schema';
