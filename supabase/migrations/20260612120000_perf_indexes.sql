-- Phase 1 / 5f: indexes for the lookups the backend runs on every request.
-- Idempotent; safe to run more than once. Each statement is a plain CREATE INDEX
-- (tables are small today, so the brief lock is negligible).

-- Slug lookups use `slug = '<lowercased>'`. The existing unique index is on
-- lower(slug) and is not used for a plain equality on slug.
create index if not exists idx_restaurants_slug on public.restaurants (slug);

-- "My restaurants" and membership checks filter by user_id first; the existing
-- unique (restaurant_id, user_id) index cannot serve a user_id-only filter.
create index if not exists idx_restaurant_members_user on public.restaurant_members (user_id);

-- Upsell rules are joined from both sides of the menu and deleted per item.
create index if not exists idx_upsell_offer on public.upsell_rules (offer_item_id);
create index if not exists idx_upsell_restaurant on public.upsell_rules (restaurant_id);
