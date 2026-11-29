-- Draft migration: review and test in a disposable Supabase project before deployment.
-- No credentials or public access. Only the authenticated owner's read access to snapshots.
create schema if not exists private;
revoke all on schema private from public, anon, authenticated;
create table private.beta_members (
  user_id uuid primary key references auth.users(id) on delete cascade,
  slot smallint not null unique check (slot between 1 and 10)
);
create table private.pronote_sessions (
  user_id uuid primary key references private.beta_members(user_id) on delete cascade,
  ciphertext bytea not null, key_version integer not null check (key_version > 0),
  updated_at timestamptz not null default now()
);
create table private.calendar_tokens (
  token_hash bytea primary key check (octet_length(token_hash)=32),
  user_id uuid not null references private.beta_members(user_id) on delete cascade,
  created_at timestamptz not null default now()
);
create table public.cloud_snapshots (
  user_id uuid primary key references private.beta_members(user_id) on delete cascade,
  checked_at timestamptz not null,
  events jsonb not null check (jsonb_typeof(events)='array'),
  version text not null
);
alter table private.beta_members enable row level security;
alter table private.pronote_sessions enable row level security;
alter table private.calendar_tokens enable row level security;
alter table public.cloud_snapshots enable row level security;
revoke all on all tables in schema private from public, anon, authenticated;
revoke all on public.cloud_snapshots from public, anon, authenticated;
grant select on public.cloud_snapshots to authenticated;
create policy read_own_snapshot on public.cloud_snapshots for select to authenticated using (auth.uid() = user_id);
