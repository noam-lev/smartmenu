-- Menu URL slugs: /restaurants/<restaurant>/menus/<menu-slug>.
-- Existing menus keep "main-menu" (the active one) so printed QR codes keep working;
-- any extra menus get "menu-2", "menu-3"... The default lets older backend code that
-- inserts a menu without a slug keep working (one menu per restaurant today).
alter table public.menus add column if not exists slug text;

with ranked as (
  select id,
         row_number() over (
           partition by restaurant_id
           order by is_active desc nulls last, created_at, id
         ) as rn
  from public.menus
  where slug is null
)
update public.menus m
set slug = case when r.rn = 1 then 'main-menu' else 'menu-' || r.rn end
from ranked r
where m.id = r.id;

alter table public.menus alter column slug set default 'main-menu';
alter table public.menus alter column slug set not null;
alter table public.menus drop constraint if exists menus_slug_format;
alter table public.menus add constraint menus_slug_format
  check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' and char_length(slug) <= 60);

create unique index if not exists menus_restaurant_slug_key
  on public.menus (restaurant_id, slug);
