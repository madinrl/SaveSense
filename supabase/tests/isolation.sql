begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;
-- Allow disposable Storage metadata deletes only inside this rolled-back test.
set local storage.allow_delete_query = 'true';
select no_plan();

create function pg_temp.affected(statement text) returns integer
language plpgsql security invoker as $$
declare n integer;
begin
  execute statement;
  get diagnostics n = row_count;
  return n;
end $$;

insert into auth.users(id) values
  ('11111111-1111-4111-8111-111111111111'), ('22222222-2222-4222-8222-222222222222');
set local role authenticated;
set local "request.jwt.claim.sub" = '22222222-2222-4222-8222-222222222222';
insert into public.saves(id,kind,title,note)
values ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb','note','B','Private');
insert into public.collections(name) values ('Private');
do $$begin perform set_config('tests.collection_b',(select id::text from public.collections),true); end$$;
insert into public.save_collections(save_id,collection_id)
values ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb', current_setting('tests.collection_b')::uuid);
insert into public.tasks(save_id,title) values ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb','B');
insert into public.reminders(save_id,title,due_at) values ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb','B',now());
insert into storage.objects(bucket_id,name,owner_id)
values ('savesense-files',auth.uid()::text || '/bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',auth.uid()::text);

set local "request.jwt.claim.sub" = '11111111-1111-4111-8111-111111111111';
select is(pg_temp.affected('select * from ' || rel), 0, 'A cannot read B ' || rel)
from unnest(array['public.saves','public.collections','public.save_collections','public.tasks',
                  'public.reminders','storage.objects']) rel;
select is(pg_temp.affected('update ' || rel || ' set ' || assignment), 0, 'A cannot edit B ' || rel)
from (values ('public.saves','title=''Changed'''),('public.collections','name=''Changed'''),
  ('public.tasks','done=true'),('public.reminders','done=true'),('storage.objects','metadata=null')) t(rel,assignment);
select is(pg_temp.affected('delete from ' || rel), 0, 'A cannot delete B ' || rel)
from unnest(array['public.save_collections','public.tasks','public.reminders',
                  'public.collections','public.saves','storage.objects']) rel;

select throws_ok(format('insert into %s (owner_id,%s) values (%L,%s)', rel, cols,
  '22222222-2222-4222-8222-222222222222', vals), '42501', null, 'cannot forge owner in ' || rel)
from (values
  ('public.saves','kind,title,note',$v$'note','A','text'$v$),
  ('public.collections','name',$v$'A'$v$),
  ('public.tasks','save_id,title',$v$gen_random_uuid(),'A'$v$),
  ('public.reminders','save_id,title,due_at',$v$gen_random_uuid(),'A',now()$v$),
  ('public.save_collections','save_id,collection_id','gen_random_uuid(),gen_random_uuid()'),
  ('storage.objects','bucket_id,name',$v$'savesense-files',auth.uid()::text || '/' || gen_random_uuid()::text$v$)
) t(rel,cols,vals);

insert into public.saves(id,kind,title,note) values ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa','note','A','text');
select throws_ok($q$insert into public.save_collections(save_id,collection_id)
  values ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',current_setting('tests.collection_b')::uuid)$q$,
  '23503',null,'composite FK rejects a foreign collection');
select throws_ok(format('update public.saves set %I = %I', col,col), '42501', null, 'immutable ' || col)
from unnest(array['kind','url','page_text','attachment_path','owner_id','id','attachment_name','created_at',
                  'page_text_truncated']) col;
select throws_ok($q$insert into public.saves(kind,title,attachment_name,attachment_path)
  values ('pdf','A','a.pdf',auth.uid()::text || '/' || gen_random_uuid()::text)$q$,
  '23514',null,'attachment must match the save ID');
select throws_ok(format('insert into storage.objects(bucket_id,name,owner_id) values
  (''savesense-files'',%L,auth.uid()::text)',path), '42501',null,'invalid storage path ' || path)
from unnest(array['22222222-2222-4222-8222-222222222222/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
  auth.uid()::text || '/bad', auth.uid()::text || '/nested/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa']) path;

set local "request.jwt.claim.sub" = '22222222-2222-4222-8222-222222222222';
select is(pg_temp.affected('select * from ' || rel), 1, 'B still owns ' || rel)
from unnest(array['public.saves','public.collections','public.save_collections','public.tasks',
                  'public.reminders','storage.objects']) rel;

reset role;
set local "request.jwt.claim.sub" = '';
set local role anon;
select ok(not has_any_column_privilege(current_user,rel,'SELECT,INSERT,UPDATE')
          and not has_table_privilege(current_user,rel,'DELETE'), 'anon lacks grants on ' || rel)
from unnest(array['public.saves','public.collections','public.save_collections','public.tasks','public.reminders']) rel;
select throws_ok('select * from public.saves','42501',null,'anonymous save read denied');
select throws_ok('select * from public.library_tags()','42501',null,'anonymous tags denied');
select is(pg_temp.affected('select * from storage.objects'),0,'anonymous file read denied');
select is(pg_temp.affected('update storage.objects set metadata=null'),0,'anonymous file change denied');
select is(pg_temp.affected('delete from storage.objects'),0,'anonymous file delete denied');
select throws_ok($q$insert into storage.objects(bucket_id,name,owner_id) values
  ('savesense-files','22222222-2222-4222-8222-222222222222/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
   '22222222-2222-4222-8222-222222222222')$q$,'42501',null,'anonymous upload denied');
reset role;
select * from finish();
rollback;
