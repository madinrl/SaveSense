begin;

-- Keep the original simple vector and PostgREST filters available.
alter table public.saves add column search_english tsvector generated always as (
  to_tsvector('english', title || ' ' || url || ' ' || note || ' ' || page_text ||
              ' ' || attachment_name || ' ' || public.tag_text(tags))
) stored;
create index saves_english on public.saves using gin(search_english);

-- The browser uploads before inserting metadata. Limit both independently
-- so an abandoned upload still consumes capacity. No access to other buckets.
alter policy "Upload own SaveSense files" on storage.objects with check (
  bucket_id = 'savesense-files' and owner_id = (select auth.uid()::text)
  and name ~ ('^' || (select auth.uid()::text) ||
    '/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
);

-- Under PostgREST's READ COMMITTED each count gets a fresh snapshot after
-- acquiring the transaction lock. Serialize only inserts for this owner.
create function public.check_save_capacity() returns trigger
language plpgsql security invoker set search_path = '' as $$
declare
  total bigint;
  files bigint;
begin
  if auth.uid() is not null and auth.uid() is distinct from new.owner_id then
    raise exception 'Invalid save owner.' using errcode = '42501';
  end if;
  perform pg_advisory_xact_lock(hashtextextended(new.owner_id::text, 0));
  select count(*), count(attachment_path) into total, files
    from public.saves where owner_id = new.owner_id;
  if total >= 1000 then
    raise exception 'Limit of 1000 saves reached. Delete a save before adding another.';
  end if;
  if new.attachment_path is not null and files >= 100 then
    raise exception 'Limit of 100 attachments reached. Remove a file before adding another.';
  end if;
  return new;
end $$;

create trigger check_save_capacity before insert on public.saves
for each row execute function public.check_save_capacity();

create function public.check_upload_capacity() returns trigger
language plpgsql security invoker set search_path = '' as $$
begin
  -- Storage can finalize a validated upload in a privileged transaction
  -- without JWT claims. RLS still applies to all unprivileged writes.
  if new.owner_id is null or (auth.uid() is not null and auth.uid()::text is distinct from new.owner_id) then
    raise exception 'Invalid upload owner.' using errcode = '42501';
  end if;
  perform pg_advisory_xact_lock(hashtextextended(new.owner_id, 0));
  if (select count(*) from storage.objects
      where bucket_id = 'savesense-files' and owner_id = new.owner_id) >= 100 then
    raise exception 'Limit of 100 attachments reached. Remove a file before adding another.';
  end if;
  return new;
end $$;

create trigger check_upload_capacity before insert on storage.objects
for each row when (new.bucket_id = 'savesense-files')
execute function public.check_upload_capacity();

revoke execute on function public.check_save_capacity(), public.check_upload_capacity()
  from public, anon, authenticated;

commit;
