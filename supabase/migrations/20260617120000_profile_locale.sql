-- The language a user signed up in (he | en); used for emails.
alter table public.profiles add column if not exists locale text;
