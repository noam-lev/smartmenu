-- Orders, stage 2: create and move orders atomically; owner block list. Idempotent.

create table if not exists public.blocked_order_clients (
  id uuid primary key default gen_random_uuid(),
  restaurant_id uuid not null references public.restaurants (id) on delete cascade,
  ip_hash text,
  device_id text,
  created_at timestamptz not null default now()
);
create index if not exists idx_blocked_order_clients on public.blocked_order_clients (restaurant_id);
alter table public.blocked_order_clients enable row level security;
-- No policies: backend (service role) only.

create index if not exists idx_orders_restaurant_ip_created
  on public.orders (restaurant_id, client_ip_hash, created_at desc);

-- ------------------------------------------------------------ create_order
-- p_order keys: source, table_number, guest_label, customer_phone, notes, status,
--   subtotal, tax_mode, tax_rate, tax_label, tax_amount, total, currency,
--   idempotency_key, client_ip_hash, device_id, created_by.
-- A repeated idempotency_key returns the first order ("duplicate": true).
create or replace function public.create_order(p_restaurant_id uuid, p_order jsonb, p_lines jsonb)
returns jsonb
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_order public.orders;
  v_line jsonb;
  v_status text := coalesce(p_order->>'status', 'new');
begin
  if jsonb_array_length(coalesce(p_lines, '[]'::jsonb)) = 0 then
    raise exception 'invalid_order';
  end if;
  -- One order at a time per restaurant: display numbers stay unique.
  perform 1 from restaurants where id = p_restaurant_id for update;
  if not found then
    raise exception 'invalid_order';
  end if;

  select * into v_order from orders
    where restaurant_id = p_restaurant_id and idempotency_key = p_order->>'idempotency_key';
  if found then
    return jsonb_build_object('id', v_order.id, 'display_number', v_order.display_number,
      'public_token', v_order.public_token, 'status', v_order.status,
      'total', v_order.total, 'duplicate', true);
  end if;

  insert into orders (
    restaurant_id, display_number, source, table_number, guest_label, customer_phone, notes, status,
    subtotal, tax_mode, tax_rate, tax_label, tax_amount, total, currency,
    idempotency_key, client_ip_hash, device_id, created_by
  ) values (
    p_restaurant_id, 0, p_order->>'source', nullif(p_order->>'table_number', '')::int,
    nullif(p_order->>'guest_label', ''), nullif(p_order->>'customer_phone', ''),
    coalesce(p_order->>'notes', ''), v_status,
    (p_order->>'subtotal')::numeric, coalesce(p_order->>'tax_mode', 'none'),
    coalesce((p_order->>'tax_rate')::numeric, 0), coalesce(p_order->>'tax_label', ''),
    coalesce((p_order->>'tax_amount')::numeric, 0), (p_order->>'total')::numeric,
    p_order->>'currency', p_order->>'idempotency_key', p_order->>'client_ip_hash',
    p_order->>'device_id', nullif(p_order->>'created_by', '')::uuid
  ) returning * into v_order;

  for v_line in select * from jsonb_array_elements(p_lines) loop
    -- Items must belong to this restaurant (the backend checks too).
    if not exists (select 1 from menu_items
                   where id = (v_line->>'menu_item_id')::uuid and restaurant_id = p_restaurant_id) then
      raise exception 'item_unavailable';
    end if;
    insert into order_lines (order_id, menu_item_id, variant_id, variant_name, quantity,
      unit_price, line_total, name_snapshot, modifier_snapshot, notes)
    values (v_order.id, (v_line->>'menu_item_id')::uuid, nullif(v_line->>'variant_id', '')::uuid,
      coalesce(v_line->>'variant_name', ''), (v_line->>'quantity')::int,
      (v_line->>'unit_price')::numeric, (v_line->>'line_total')::numeric,
      v_line->>'name_snapshot', coalesce(v_line->'modifier_snapshot', '[]'::jsonb),
      coalesce(v_line->>'notes', ''));
  end loop;

  insert into order_events (order_id, to_status, actor_id)
    values (v_order.id, v_order.status, v_order.created_by);

  return jsonb_build_object('id', v_order.id, 'display_number', v_order.display_number,
    'public_token', v_order.public_token, 'status', v_order.status,
    'total', v_order.total, 'duplicate', false);
end;
$$;

-- ------------------------------------------------------------ set_order_status
-- Errors: 'order_not_found', 'bad_transition'.
create or replace function public.set_order_status(
  p_restaurant_id uuid, p_order_id uuid, p_status text, p_actor uuid
) returns void
language plpgsql
security definer
set search_path to 'public'
as $$
declare v_from text;
begin
  select status into v_from from orders
    where id = p_order_id and restaurant_id = p_restaurant_id for update;
  if not found then
    raise exception 'order_not_found';
  end if;
  if v_from = p_status then
    return;  -- two screens tapping the same button
  end if;
  if not (
    (v_from = 'new' and p_status in ('in_progress', 'completed', 'cancelled'))
    or (v_from = 'in_progress' and p_status in ('completed', 'cancelled'))
    or (v_from = 'completed' and p_status = 'in_progress')  -- undo a mistaken tap
  ) then
    raise exception 'bad_transition';
  end if;
  update orders set status = p_status, updated_at = now(),
    completed_at = case when p_status = 'completed' then now() end
    where id = p_order_id;
  insert into order_events (order_id, from_status, to_status, actor_id)
    values (p_order_id, v_from, p_status, p_actor);
end;
$$;

revoke all on function public.create_order(uuid, jsonb, jsonb) from public;
revoke all on function public.set_order_status(uuid, uuid, text, uuid) from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on function public.create_order(uuid, jsonb, jsonb) from anon, authenticated;
    revoke all on function public.set_order_status(uuid, uuid, text, uuid) from anon, authenticated;
  end if;
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant execute on function public.create_order(uuid, jsonb, jsonb) to service_role;
    grant execute on function public.set_order_status(uuid, uuid, text, uuid) to service_role;
  end if;
end $$;

NOTIFY pgrst, 'reload schema';
