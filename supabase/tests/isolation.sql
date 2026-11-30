-- Run ONLY on a disposable/empty beta project after migration, before provisioning users.
-- Creates fixtures inside a transaction, tests RLS under impersonated roles, rolls back.
begin;
insert into auth.users(id,email) values
 ('10000000-0000-4000-8000-000000000001','cloud-test-a@example.invalid'),
 ('10000000-0000-4000-8000-000000000002','cloud-test-b@example.invalid'),
 ('10000000-0000-4000-8000-000000000003','cloud-test-outsider@example.invalid');
insert into public.cloud_members(user_id,slot) values ('10000000-0000-4000-8000-000000000001',1),('10000000-0000-4000-8000-000000000002',2);
insert into public.cloud_status(user_id,event_count) values ('10000000-0000-4000-8000-000000000001',34),('10000000-0000-4000-8000-000000000002',9);
insert into public.cloud_activity(user_id,outcome,event_count) values ('10000000-0000-4000-8000-000000000001','success',34),('10000000-0000-4000-8000-000000000002','success',9);
do $$ begin
  begin insert into public.cloud_members values ('10000000-0000-4000-8000-000000000003',11); raise exception 'slot 11 accepted'; exception when check_violation then null; end;
  begin insert into public.cloud_members values ('10000000-0000-4000-8000-000000000003',1); raise exception 'duplicate slot accepted'; exception when unique_violation then null; end;
end $$;
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
select set_config('request.jwt.claims','{"sub":"10000000-0000-4000-8000-000000000001","role":"authenticated"}',true);
do $$ begin
 if (select count(*) from public.cloud_members) <> 1 or (select count(*) from public.cloud_status) <> 1 or (select event_count from public.cloud_status) <> 34 or (select count(*) from public.cloud_activity) <> 1 then raise exception 'A isolation failed'; end if;
 begin update public.cloud_status set event_count=99; raise exception 'write accepted'; exception when insufficient_privilege then null; end;
 begin perform * from sync_private.snapshots; raise exception 'private access accepted'; exception when insufficient_privilege then null; end;
end $$;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000002',true);
select set_config('request.jwt.claims','{"sub":"10000000-0000-4000-8000-000000000002","role":"authenticated"}',true);
do $$ begin if (select count(*) from public.cloud_status) <> 1 or (select event_count from public.cloud_status) <> 9 then raise exception 'B isolation failed'; end if; end $$;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000003',true);
select set_config('request.jwt.claims','{"sub":"10000000-0000-4000-8000-000000000003","role":"authenticated"}',true);
do $$ begin if exists(select from public.cloud_members) or exists(select from public.cloud_status) or exists(select from public.cloud_activity) then raise exception 'outsider access'; end if; end $$;
reset role;
set local role anon;
do $$ begin begin perform * from public.cloud_status; raise exception 'anonymous read accepted'; exception when insufficient_privilege then null; end; end $$;
reset role;
rollback;
select 'Isolation tests passed (fixtures rolled back)' as result;
