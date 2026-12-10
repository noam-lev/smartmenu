-- The composite FKs added in 20260610130000_integrity_constraints.sql
--   menu_items_category_menu_fk (category_id, menu_id) -> categories (id, menu_id)
--   menu_items_menu_restaurant_fk (menu_id, restaurant_id) -> menus (id, restaurant_id)
-- fully cover the old single-column FKs. Keeping both gives PostgREST two relationships
-- between the same tables, so unhinted embeds (categories -> menu_items) fail with
-- PGRST201 "more than one relationship was found". Drop the redundant single-column ones.
alter table public.menu_items drop constraint if exists menu_items_category_id_fkey;
alter table public.menu_items drop constraint if exists menu_items_menu_id_fkey;

NOTIFY pgrst, 'reload schema';
