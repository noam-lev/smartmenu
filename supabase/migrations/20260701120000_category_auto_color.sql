-- Every new category gets a header color, whichever path creates it (owner add, scan/wizard
-- publish, add-menu). The owner can still change it, or set it back to no color.

create or replace function public.pick_category_color(p_menu_id uuid)
returns text language sql stable set search_path = public as $$
  -- The preset this menu uses least; ties go in list order.
  -- Keep in sync with CATEGORY_HEADER_COLOR_PRESETS in the frontend.
  select p.color
  from unnest(array[
    '#faf6f0', '#fdf4e8', '#fceee3', '#fff8e8', '#f3f0e8',
    '#eef5ee', '#e8f2f0', '#f5ebe8', '#ede9f5', '#e8eef5'
  ]) with ordinality as p(color, pos)
  left join categories c on c.menu_id = p_menu_id and lower(c.header_color) = p.color
  group by p.color, p.pos
  order by count(c.id), p.pos
  limit 1
$$;

create or replace function public.set_category_color()
returns trigger language plpgsql set search_path = public as $$
begin
  if new.header_color is null then
    new.header_color := public.pick_category_color(new.menu_id);
  end if;
  return new;
end $$;

drop trigger if exists categories_auto_color on categories;
create trigger categories_auto_color
  before insert on categories
  for each row execute function public.set_category_color();

-- Color the categories that already exist, in the order diners see them.
do $$
declare r record;
begin
  for r in select id, menu_id from categories where header_color is null order by menu_id, sort_order, id loop
    update categories set header_color = public.pick_category_color(r.menu_id) where id = r.id;
  end loop;
end $$;
