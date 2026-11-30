-- Fresh project only. Do not apply 001_draft.sql. Run as postgres in SQL Editor.
begin;
create schema if not exists sync_private;
revoke all on schema sync_private from public, anon, authenticated;
create table public.cloud_members (
 user_id uuid primary key references auth.users(id) on delete cascade,
 slot smallint not null unique check (slot between 1 and 10),
 created_at timestamptz not null default now()
);
create table public.cloud_status (
 user_id uuid primary key references public.cloud_members(user_id) on delete cascade,
 connected boolean not null default false,
 event_count integer not null default 0 check(event_count >= 0),
 change_count integer not null default 0 check(change_count >= 0),
 window_start date, window_end_exclusive date,
 last_success_at timestamptz, next_scheduled_at timestamptz,
 state text not null default 'disconnected' check(state in ('disconnected','ready','error','reauth_required')),
 check ((window_start is null and window_end_exclusive is null) or
 (window_start is not null and window_end_exclusive is not null and window_end_exclusive = window_start + 14))
);
create table public.cloud_activity (
 id bigint generated always as identity primary key,
 user_id uuid not null references public.cloud_members(user_id) on delete cascade,
 started_at timestamptz not null default now(),
 outcome text not null check(outcome in ('success','error','reauth_required')),
 event_count integer check(event_count >= 0),
 change_count integer check(change_count >= 0)
);
create index cloud_activity_owner_time on public.cloud_activity(user_id, started_at desc);
-- Reserved for later worker; no browser access, no plaintext sessions.
create table sync_private.pronote_sessions (
 user_id uuid primary key references public.cloud_members(user_id) on delete cascade,
 ciphertext bytea not null, key_version integer not null check(key_version > 0), updated_at timestamptz not null default now()
);
create table sync_private.snapshots (
 user_id uuid primary key references public.cloud_members(user_id) on delete cascade,
 checked_at timestamptz not null, events jsonb not null check(jsonb_typeof(events)='array'), version text not null
);
create table sync_private.calendar_tokens (
 token_hash bytea primary key check(octet_length(token_hash)=32),
 user_id uuid not null references public.cloud_members(user_id) on delete cascade,
 created_at timestamptz not null default now()
);
alter table public.cloud_members enable row level security;
alter table public.cloud_status enable row level security;
alter table public.cloud_activity enable row level security;
alter table sync_private.pronote_sessions enable row level security;
alter table sync_private.snapshots enable row level security;
alter table sync_private.calendar_tokens enable row level security;
revoke all on public.cloud_members, public.cloud_status, public.cloud_activity from public, anon, authenticated;
revoke all on all tables in schema sync_private from public, anon, authenticated;
revoke all on sequence public.cloud_activity_id_seq from public, anon, authenticated;
grant select on public.cloud_members, public.cloud_status, public.cloud_activity to authenticated;
create policy member_read_self on public.cloud_members for select to authenticated using ((select auth.uid()) = user_id);
create policy status_read_self on public.cloud_status for select to authenticated using ((select auth.uid()) = user_id);
create policy activity_read_self on public.cloud_activity for select to authenticated using ((select auth.uid()) = user_id);
commit;
