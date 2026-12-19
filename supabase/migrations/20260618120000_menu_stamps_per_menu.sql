-- Menu cache stamps, precise per menu (multi-menu follow-up).
-- Changes to modifier groups/options, their item links and upsell rules used to move the
-- updated_at of every active menu of the restaurant. With several menus only the menus that
-- actually show the changed data should move, so one menu's edit does not flush the cache of
-- the others. Idempotent; adds/replaces trigger functions, changes no data.

-- Moves the stamp of the menus that contain any of these items.
create or replace function public.bump_menus_of_items(p_item_ids uuid[])
returns void language plpgsql as $$
begin
  update public.menus set updated_at = now()
  where id in (select menu_id from public.menu_items
               where id = any(p_item_ids) and menu_id is not null)
    and updated_at is distinct from now();
end;
$$;

-- Moves the stamp of the menus that show a modifier group (through an item that uses it).
create or replace function public.bump_menus_using_group(p_group_id uuid)
returns void language plpgsql as $$
begin
  update public.menus set updated_at = now()
  where id in (
      select mi.menu_id
      from public.menu_item_modifier_groups l
      join public.menu_items mi on mi.id = l.menu_item_id
      where l.modifier_group_id = p_group_id and mi.menu_id is not null)
    and updated_at is distinct from now();
end;
$$;

create or replace function public.trg_modifier_groups_bump_menu()
returns trigger language plpgsql as $$
begin
  if tg_op = 'DELETE' then
    -- The links are about to cascade away, so which menus used the group is lost: be
    -- conservative for this rare operation and move every active menu of the restaurant.
    perform public.bump_active_menus_updated_at(old.restaurant_id);
  else
    perform public.bump_menus_using_group(new.id);
  end if;
  return coalesce(new, old);
end;
$$;

create or replace function public.trg_modifier_options_bump_menu()
returns trigger language plpgsql as $$
begin
  perform public.bump_menus_using_group(coalesce(new.modifier_group_id, old.modifier_group_id));
  return coalesce(new, old);
end;
$$;

create or replace function public.trg_menu_item_modifier_groups_bump_menu()
returns trigger language plpgsql as $$
begin
  perform public.bump_menus_of_items(array[coalesce(new.menu_item_id, old.menu_item_id)]);
  return coalesce(new, old);
end;
$$;

-- An upsell rule is shown on its trigger item and offers its offer item.
create or replace function public.trg_upsell_rules_bump_menu()
returns trigger language plpgsql as $$
begin
  perform public.bump_menus_of_items(array[
    case when tg_op <> 'INSERT' then old.trigger_item_id end,
    case when tg_op <> 'INSERT' then old.offer_item_id end,
    case when tg_op <> 'DELETE' then new.trigger_item_id end,
    case when tg_op <> 'DELETE' then new.offer_item_id end
  ]::uuid[]);
  return coalesce(new, old);
end;
$$;

drop trigger if exists upsell_rules_bump_menu on public.upsell_rules;
create trigger upsell_rules_bump_menu
  after insert or update or delete on public.upsell_rules
  for each row execute function public.trg_upsell_rules_bump_menu();

notify pgrst, 'reload schema';
