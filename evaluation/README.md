# Evaluating SaveSense

Run `python setup_chat.py` once, then `python -m evaluation.run --check` from the repository root. Omit `--check` for measurements without a quality gate. The runner uses the installed models and a fresh temporary library. No user database is read. Missing models stop the run.

For the Linux CI environment, use Python 3.12 and run `PIP_CONSTRAINT="$PWD/evaluation/constraints.txt" python setup_chat.py` in a fresh checkout. The setup script reuses existing dependencies. CI pins a compatible tokenizer API. The Windows baseline records its own installed versions.

## What the scores mean

- Each case supplies one save, one retrieval query and optionally a question with an expected answer. The body is a note string, a list of PDF pages, or an object containing web or image text. Page numbers start at one. File headers are test stubs. No Windows OCR engine runs.
- Keyword and combined rankings call the app's search function. Semantic-only ranking compares the query embedding with each item's best indexed passage using the app's similarity cutoff. A missing item counts as a miss. The labels specify one target per query and do not score other possibly useful results.
- Ask receives the question alone across the entire library. Exact answers ignore punctuation, case and whitespace. A supported citation must point to the expected item, title, origin and page. Its quote must occur in the labeled passage and contain both the expected and returned answers. This checks evidence location and text overlap, not logical entailment.
- Citation precision counts only citations attached to asserted answers. Grounded exact accuracy requires an exact answer and at least one citation, with every citation supported. Abstentions on answerable cases count as misses. On unsupported questions, only evidence-only and no-answer modes count as abstentions.
- The benchmark times ten passes after a warm-up call. Combined search clears the query cache on each call. Ask reuses cached queries after the first pass and still ranks passages and runs the reader. The 95th percentile uses nearest rank. The index time includes embedding and SQLite writes.

## Independent search comparison

[search.json](search.json) contains 104 synthetic saves and 104 distinct queries in a separate SQLite library. Each search competes against all 104 items. The original 16 cases informed the scoring change. The additional queries were held out until the rule was fixed and now serve as regression tests.

[Before](before.json) records the production ranking at commit `9c723f4`. Compare each rank with `ranking.ranks` in [the updated baseline](baseline.json). The same labeled items, timestamps, models and queries were used in both runs. A null rank means the target was missing. Mean reciprocal rank (MRR) averages one divided by the target rank, counting missing items as zero.

When an embedding is available for the query, multiply the keyword contribution by the square of the fraction of distinct query terms matched. The existing prefix and synonym rules still count as matches. Matching one of three terms earns one ninth of the previous keyword contribution. Matching all terms preserves it. Keyword-only lookups, model thresholds and the candidate limit are unchanged.

## Regression policy

These engineering thresholds apply to the fixed samples. Require at least 13/16 semantic first hits, 13/16 combined first hits, 13/16 combined top-five hits, 8/10 grounded exact answers and 4/5 correct abstentions. Require nonempty, fully supported answer citations. On the separate search comparison require 80/104 first hits, 89/104 top-five hits and all 20 exact queries in first place. Timing has no pass threshold.

Review individual misses before changing the corpus or thresholds. To intentionally refresh the reference report run `python -m evaluation.run --check --output evaluation/baseline.json` and update the README tables together. CI never overwrites the committed baseline.
