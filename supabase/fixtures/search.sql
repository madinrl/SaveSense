-- Run with psql. Each row is a labeled query/document pair, not production data.
with cases(document, query, relevant) as (values
  ('Booking tickets', 'book ticket', true),
  ('Designing libraries', 'design library', true),
  ('Running workshop', 'run', true),
  ('Saved receipts', 'saving receipts', true),
  ('Notes on databases', 'database', true),
  ('The Who', 'the who', true),
  ('SQL workshop', 'sql', true),
  ('Invoices', 'inovices', true),
  ('University guide', 'universe', false),
  ('Project launch', 'receipt', false),
  ('Account settings', 'ticket', false),
  ('Roadmap for teams', 'workshop', false)
), matches as (
  select relevant,
    to_tsvector('simple', document) @@ websearch_to_tsquery('simple', query) as exact,
    to_tsvector('english', document) @@ websearch_to_tsquery('english', query) as stem
  from cases
)
select method, count(*) filter (where relevant and hit) as true_positive,
       count(*) filter (where relevant and not hit) as missed,
       count(*) filter (where not relevant and hit) as false_positive
from matches cross join lateral (values
  ('simple', exact), ('english', stem), ('either', exact or stem)
) comparison(method, hit)
group by method order by method;
