begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;
set local storage.allow_delete_query = 'true';
select plan(10);
insert into auth.users(id) values
  ('11111111-1111-4111-8111-111111111111'), ('22222222-2222-4222-8222-222222222222');
set local role authenticated;
set local "request.jwt.claim.sub" = '11111111-1111-4111-8111-111111111111';

insert into storage.objects(bucket_id,name,owner_id)
select 'savesense-files',auth.uid()::text || '/' || gen_random_uuid()::text,auth.uid()::text
from generate_series(1,100);
select throws_ok($q$insert into storage.objects(bucket_id,name,owner_id)
  values ('savesense-files',auth.uid()::text || '/' || gen_random_uuid()::text,auth.uid()::text)$q$,
  'P0001','Limit of 100 attachments reached. Remove a file before adding another.',
  'unlinked uploads still consume capacity');
insert into public.saves(id,kind,title,attachment_name,attachment_path)
select split_part(name,'/',2)::uuid,'pdf','File','sample.pdf',name from storage.objects
where bucket_id='savesense-files';
select is((select count(*) from public.saves),100::bigint,'100 attachment records accepted');
select throws_ok($q$insert into public.saves(id,kind,title,attachment_name,attachment_path)
  select id,'pdf','File','extra.pdf',auth.uid()::text || '/' || id::text from (select gen_random_uuid() id) t$q$,
  'P0001','Limit of 100 attachments reached. Remove a file before adding another.',
  'cannot bypass metadata cap by skipping upload');

insert into public.saves(kind,title,note,tags)
select 'note','Booking tickets','Notes',array['itinerary'] from generate_series(1,900);
select is((select count(*) from public.saves),1000::bigint,'1000 total saves accepted');
select throws_ok($q$insert into public.saves(kind,title,note) values ('note','Extra','x')$q$,
  'P0001','Limit of 1000 saves reached. Delete a save before adding another.','save cap enforced');
select is((select count(*) from public.saves where search_document @@ websearch_to_tsquery('simple','itinerary')),
  900::bigint,'legacy REST search still includes tags');
select is((select count(*) from public.saves where search_english @@ websearch_to_tsquery('english','book ticket')),
  900::bigint,'stemmed variants match');
delete from public.saves where id=(select id from public.saves where kind='note' limit 1);
select lives_ok($q$insert into public.saves(kind,title,note) values ('note','Extra','x')$q$,'deletion frees space');

set local "request.jwt.claim.sub" = '22222222-2222-4222-8222-222222222222';
select lives_ok($q$insert into public.saves(kind,title,note) values ('note','B','x')$q$,'independent save quota');
select lives_ok($q$insert into storage.objects(bucket_id,name,owner_id)
  values ('savesense-files',auth.uid()::text || '/' || gen_random_uuid()::text,auth.uid()::text)$q$,
  'independent upload quota');
reset role;
select * from finish();
rollback;
