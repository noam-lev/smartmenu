-- Stage 6e: trial-end lifecycle. Records the last notice sent per subscription so the
-- daily job never emails twice. Statuses used by the job: trialing -> grace -> expired.
alter table public.subscriptions add column if not exists lifecycle_notice text;
