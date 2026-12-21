-- Apply after 001_private_library.sql. Existing saves and extension inserts use defaults.
begin;

create function public.tag_text(labels text[]) returns text
language sql immutable strict set search_path = '' as $$
  select array_to_string(labels, ' ')
$$;

alter table public.saves
  add constraint saves_owner_key unique (owner_id, id),
  add column favorite boolean not null default false,
  add column tags text[] not null default '{}' check (
    cardinality(tags) <= 20 and coalesce(array_ndims(tags), 1) = 1
    and char_length(public.tag_text(tags)) <= 819
  );

-- Rebuild only the derived column and its GIN index. Keep existing REST filters.
alter table public.saves drop column search_document;
alter table public.saves add column search_document tsvector generated always as (
  to_tsvector('simple', title || ' ' || url || ' ' || note || ' ' || page_text ||
              ' ' || attachment_name || ' ' || public.tag_text(tags))
) stored;
create index saves_search on public.saves using gin(search_document);
create index saves_tags on public.saves using gin(tags);
grant update (favorite, tags) on public.saves to authenticated;

create table public.collections (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null check (char_length(trim(name)) between 1 and 80),
  unique (owner_id, id)
);
create unique index collections_name on public.collections (owner_id, lower(trim(name)));

-- Both sides of every relationship must have the same owner.
create table public.save_collections (
  owner_id uuid not null default auth.uid(),
  save_id uuid not null,
  collection_id uuid not null,
  primary key (owner_id, save_id, collection_id),
  foreign key (owner_id, save_id) references public.saves(owner_id, id) on delete cascade,
  foreign key (owner_id, collection_id) references public.collections(owner_id, id) on delete cascade
);
create index collection_members on public.save_collections(owner_id, collection_id);

create table public.tasks (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid(),
  save_id uuid not null,
  title text not null check (char_length(trim(title)) between 1 and 150),
  steps jsonb not null default '[]' check (
    jsonb_typeof(steps) = 'array' and jsonb_array_length(steps) <= 30 and octet_length(steps::text) <= 35000
  ),
  done boolean not null default false,
  created_at timestamptz not null default now(),
  unique (owner_id, save_id),
  foreign key (owner_id, save_id) references public.saves(owner_id, id) on delete cascade
);
create index tasks_by_status on public.tasks(owner_id, done, created_at);

create table public.reminders (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid(),
  save_id uuid not null,
  title text not null check (char_length(trim(title)) between 1 and 150),
  due_at timestamptz not null check (isfinite(due_at)),
  approved_at timestamptz not null default now(),
  done boolean not null default false,
  foreign key (owner_id, save_id) references public.saves(owner_id, id) on delete cascade
);
create index reminders_by_due on public.reminders(owner_id, done, due_at);
create index reminders_by_source on public.reminders(owner_id, save_id);

alter table public.collections enable row level security;
alter table public.save_collections enable row level security;
alter table public.tasks enable row level security;
alter table public.reminders enable row level security;

create policy own_collections on public.collections for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy own_memberships on public.save_collections for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy own_tasks on public.tasks for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy own_reminders on public.reminders for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));

revoke all on public.collections, public.save_collections, public.tasks, public.reminders
  from public, anon, authenticated;
grant select, delete on public.collections, public.save_collections, public.tasks, public.reminders
  to authenticated;
grant insert (name), update (name) on public.collections to authenticated;
grant insert (save_id, collection_id) on public.save_collections to authenticated;
grant insert (save_id, title, steps, done), update (title, steps, done) on public.tasks to authenticated;
grant insert (save_id, title, due_at), update (title, due_at, done) on public.reminders to authenticated;

create function public.library_tags() returns table(label text)
language sql stable security invoker set search_path = '' as $$
  select distinct unnest(tags) as label from public.saves order by label
$$;

-- One transaction for item and memberships. Never trust a caller-supplied owner.
create function public.organize_save(entry jsonb, creating boolean, labels text[], groups uuid[])
returns uuid language plpgsql security invoker set search_path = '' as $$
declare
  target uuid := (entry->>'id')::uuid;
begin
  if groups is null or labels is null or exists (
    select 1 from unnest(labels) t where t is null or char_length(trim(t)) not between 1 and 40
  ) then raise exception 'Invalid collections or tags.'; end if;
  if creating then
    insert into public.saves (id, kind, title, note, url, attachment_name, attachment_path, favorite, tags)
    values (target, entry->>'kind', entry->>'title', coalesce(entry->>'note',''),
            coalesce(entry->>'url',''), coalesce(entry->>'attachment_name',''), entry->>'attachment_path',
            (entry->>'favorite')::boolean, labels);
  else
    update public.saves set title = entry->>'title', note = entry->>'note',
      favorite = (entry->>'favorite')::boolean, tags = labels where id = target;
    if not found then raise exception 'Save no longer available.'; end if;
  end if;
  delete from public.save_collections where save_id = target;
  insert into public.save_collections (save_id, collection_id) select target, unnest(groups);
  return target;
end
$$;
revoke execute on function public.organize_save(jsonb, boolean, text[], uuid[]), public.library_tags()
  from public, anon;
grant execute on function public.organize_save(jsonb, boolean, text[], uuid[]), public.library_tags()
  to authenticated;
commit;
