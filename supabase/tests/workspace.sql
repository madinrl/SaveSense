-- Disposable PostgreSQL/Supabase test project only. Everything rolls back.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;
select plan(1);
insert into auth.users (id) values
 ('11111111-1111-4111-8111-111111111111'), ('22222222-2222-4222-8222-222222222222');
set local role authenticated;
set local "request.jwt.claim.sub" = '11111111-1111-4111-8111-111111111111';

do $$
declare
  a uuid;
  b uuid;
  target uuid := 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
  entry jsonb := jsonb_build_object('id',target,'kind','note','title','Studio','note','Workshop','favorite',true);
begin
  insert into public.collections(name) values ('Design') returning id into a;
  insert into public.collections(name) values ('Portfolio') returning id into b;
  perform public.organize_save(entry, true, array['sketchbook'], array[a,b]);
  assert (select count(*) from public.save_collections where save_id=target) = 2;
  assert exists (select from public.saves where id=target and favorite
    and search_document @@ websearch_to_tsquery('simple','sketchbook'));
  assert exists (select from public.library_tags() where label='sketchbook');
  update public.collections set name='Projects' where id=b;
  delete from public.collections where id=a;
  assert (select count(*) from public.save_collections where save_id=target) = 1;
  begin
    perform public.organize_save(entry || '{"title":"Wrong"}', false, '{}', array[gen_random_uuid()]);
    raise exception 'Missing collection accepted';
  exception when foreign_key_violation then null;
  end;
  assert (select title from public.saves where id=target) = 'Studio';
  assert exists (select from public.save_collections where collection_id=b);
  perform public.organize_save(entry || '{"title":"Updated"}', false, array['sketchbook'], array[b]);
  insert into public.tasks(save_id,title,steps) values (target,'Draw','[{"text":"Outline","done":false}]');
  update public.tasks set done=true where save_id=target;
  insert into public.reminders(save_id,title,due_at) values (target,'Review',now()+interval '1 day');
  update public.reminders set due_at=due_at+interval '1 hour' where save_id=target;
  -- Old extension requests carry none of the new metadata.
  insert into public.saves(kind,title,url,page_text) values ('link','Capture','https://example.org','Snapshot');
  assert exists (select from public.saves where title='Capture' and not favorite and tags='{}');
  perform set_config('tests.collection',b::text,true);
end $$;

set local "request.jwt.claim.sub" = '22222222-2222-4222-8222-222222222222';
do $$
declare
  target uuid := 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
  own_id uuid;
begin
  assert not exists (select from public.saves where id=target);
  assert not exists (select from public.collections where name='Projects');
  assert not exists (select from public.save_collections where save_id=target);
  assert not exists (select from public.library_tags() where label='sketchbook');
  assert not exists (select from public.tasks where save_id=target);
  assert not exists (select from public.reminders where save_id=target);
  update public.saves set favorite=false where id=target;
  assert not found;
  insert into public.saves(kind,title,note) values ('note','My own','Private') returning id into own_id;
  begin
    insert into public.save_collections(save_id,collection_id) values (own_id,current_setting('tests.collection')::uuid);
    raise exception 'Cross-owner membership accepted';
  exception when foreign_key_violation then null;
  end;
  begin
    insert into public.tasks(save_id,title) values(target,'Foreign');
    raise exception 'Cross-owner task accepted';
  exception when foreign_key_violation then null;
  end;
  begin
    insert into public.reminders(save_id,title,due_at) values(target,'Foreign',now());
    raise exception 'Cross-owner reminder accepted';
  exception when foreign_key_violation then null;
  end;
end $$;
reset role;
select pass('Workspace assertions, rollback, isolation and legacy extension inserts completed');
select * from finish();
rollback;
