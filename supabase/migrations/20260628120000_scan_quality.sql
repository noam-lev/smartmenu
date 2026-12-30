-- Analytics: keep what the menu scan actually read, to measure how much owners have to correct.
-- parsed_menu is overwritten by every edit in the wizard; scan_original is written only by a scan.
-- scan_metrics: {seconds, pages, failed_pages, unclear_pages, dishes, flagged, flags, edits}.
alter table public.onboarding_drafts add column if not exists scan_original jsonb;
alter table public.onboarding_drafts add column if not exists scan_metrics jsonb;
