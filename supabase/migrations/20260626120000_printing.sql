-- Automatic kitchen printing: registered printers, their queue, and the trigger that fills it.
create table if not exists public.print_targets (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  kind text not null,
  name text not null default '',
  token_hash text not null unique,
  paper_width int not null default 576 check (paper_width in (384, 576)),
  enabled boolean not null default true,
  last_seen_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists idx_print_targets_restaurant on public.print_targets (restaurant_id);
-- Written and read only by the backend (service key): RLS on, no policies.
alter table public.print_targets enable row level security;

create table if not exists public.print_jobs (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  target_id uuid not null references public.print_targets (id) on delete cascade,
  order_id uuid references public.orders (id) on delete cascade, -- null: a test page
  status text not null default 'queued' check (status in ('queued', 'sent', 'done', 'failed')),
  attempts int not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index if not exists uq_print_jobs_order on public.print_jobs (target_id, order_id)
  where order_id is not null;
create index if not exists idx_print_jobs_queue on public.print_jobs (target_id, status, created_at);
alter table public.print_jobs enable row level security;

-- An order prints when it is accepted (or arrives already accepted). Reopening does not reprint.
create or replace function public.enqueue_print_jobs() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.status = 'in_progress' and (tg_op = 'INSERT' or old.status = 'new') then
    insert into public.print_jobs (restaurant_id, target_id, order_id)
      select new.restaurant_id, t.id, new.id from public.print_targets t
      where t.restaurant_id = new.restaurant_id and t.enabled
      on conflict do nothing;
  end if;
  return new;
end $$;

drop trigger if exists trg_orders_enqueue_print on public.orders;
create trigger trg_orders_enqueue_print
  after insert or update of status on public.orders
  for each row execute function public.enqueue_print_jobs();

NOTIFY pgrst, 'reload schema';
