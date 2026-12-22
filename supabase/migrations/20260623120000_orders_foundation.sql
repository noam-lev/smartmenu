-- Orders, stage 1 (foundation). Idempotent; run on dev first, then prod.
--  * order statuses: new (waiting) -> in_progress -> completed, or cancelled
--  * tax, payment, customer and integration columns on orders
--  * deleting a dish that was ordered keeps the order line (snapshots) instead of failing
--  * order_events: history of status changes

-- ------------------------------------------------------------ orders
alter table public.orders add column if not exists tax_mode text not null default 'none';
alter table public.orders add column if not exists tax_rate numeric not null default 0;
alter table public.orders add column if not exists tax_label text not null default '';
alter table public.orders add column if not exists tax_amount numeric not null default 0;
alter table public.orders add column if not exists total numeric;
update public.orders set total = subtotal where total is null;
alter table public.orders alter column total set default 0;
alter table public.orders alter column total set not null;
alter table public.orders add column if not exists customer_phone text;
alter table public.orders add column if not exists payment_status text not null default 'none';
alter table public.orders add column if not exists payment_ref text;
alter table public.orders add column if not exists source_system text not null default 'tafrito';
alter table public.orders add column if not exists external_order_ref text;
alter table public.orders add column if not exists public_token uuid not null default gen_random_uuid();
alter table public.orders add column if not exists client_ip_hash text;
alter table public.orders add column if not exists device_id text;
alter table public.orders add column if not exists created_by uuid references auth.users (id) on delete set null;
alter table public.orders add column if not exists updated_at timestamptz not null default now();

create unique index if not exists uq_orders_public_token on public.orders (public_token);
create index if not exists idx_orders_restaurant_updated on public.orders (restaurant_id, updated_at desc);

alter table public.orders drop constraint if exists orders_status_check;
alter table public.orders add constraint orders_status_check
  check (status::text in ('new', 'in_progress', 'completed', 'cancelled'));
alter table public.orders drop constraint if exists orders_completed_at_consistency_chk;
alter table public.orders add constraint orders_completed_at_consistency_chk check (
  (status::text = 'completed' and completed_at is not null)
  or (status::text <> 'completed' and completed_at is null));
alter table public.orders drop constraint if exists orders_tax_chk;
alter table public.orders add constraint orders_tax_chk check (
  tax_mode in ('none', 'inclusive', 'exclusive') and tax_rate >= 0 and tax_rate <= 100
  and tax_amount >= 0 and total >= 0);
alter table public.orders drop constraint if exists orders_payment_status_chk;
alter table public.orders add constraint orders_payment_status_chk check (
  payment_status in ('none', 'pending', 'paid', 'failed', 'refunded', 'partially_refunded'));

-- ------------------------------------------------------------ order_lines
alter table public.order_lines add column if not exists variant_id uuid;
alter table public.order_lines add column if not exists variant_name text not null default '';
alter table public.order_lines alter column menu_item_id drop not null;

do $$
declare c text;
begin
  for c in
    select conname from pg_constraint
    where conrelid = 'public.order_lines'::regclass and contype = 'f'
      and confrelid = 'public.menu_items'::regclass
  loop
    execute format('alter table public.order_lines drop constraint %I', c);
  end loop;
end $$;
alter table public.order_lines add constraint order_lines_menu_item_id_fkey
  foreign key (menu_item_id) references public.menu_items (id) on delete set null;

-- ------------------------------------------------------------ order_events
create table if not exists public.order_events (
  id bigserial primary key,
  order_id uuid not null references public.orders (id) on delete cascade,
  from_status text,
  to_status text not null,
  actor_id uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now()
);
create index if not exists idx_order_events_order on public.order_events (order_id, created_at);
alter table public.order_events enable row level security;
drop policy if exists order_events_select_member on public.order_events;
create policy order_events_select_member on public.order_events
  for select using (public.can_read_order_lines(order_id));

NOTIFY pgrst, 'reload schema';
