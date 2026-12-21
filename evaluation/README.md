# Evaluating SaveSense

Run `python setup_chat.py` once, then `python -m evaluation.run --check` from the repository root. Omit `--check` for measurements without a quality gate. The runner uses the installed models and a fresh temporary library. No user database is read. Missing models stop the run.

For the Linux CI environment, use Python 3.12 and run `PIP_CONSTRAINT="$PWD/evaluation/constraints.txt" python setup_chat.py` in a fresh checkout. The setup script reuses existing dependencies. CI pins a compatible tokenizer API. The Windows baseline records its own installed versions.

## What the scores mean

- Each case supplies one save, one retrieval query and optionally a question with an expected answer. The body is a note string, a list of PDF pages, or an object containing web or image text. Page numbers start at one. File headers are test stubs. No Windows OCR engine runs.
- Keyword and combined rankings call the app's search function. Semantic-only ranking compares the query embedding with each item's best indexed passage using the app's similarity cutoff. A missing item counts as a miss. The labels specify one target per query and do not score other possibly useful results.
- Ask receives the question alone across the entire library. Exact answers ignore punctuation, case and whitespace. A supported citation must point to the expected item, title, origin and page. Its quote must occur in the labeled passage and contain both the expected and returned answers. This checks evidence location and text overlap, not logical entailment.
- Citation precision counts only citations attached to asserted answers. Grounded exact accuracy requires an exact answer and at least one citation, with every citation supported. Abstentions on answerable cases count as misses. On unsupported questions, only evidence-only and no-answer modes count as abstentions.
- The benchmark times ten passes after a warm-up call. Combined search clears the query cache on each call. Ask reuses cached queries after the first pass and still ranks passages and runs the reader. The 95th percentile uses nearest rank. The index time includes embedding and SQLite writes.

## Regression policy

The initial floors allow a one-case drop from the measured baseline for selected metrics. These are engineering thresholds for this fixed sample. Require at least 13/16 semantic first hits, 9/16 combined first hits, 13/16 combined top-five hits, 8/10 grounded exact answers and 4/5 correct abstentions. Require nonempty, fully supported answer citations. Timing has no pass threshold.

Review individual misses before changing the corpus or thresholds. To intentionally refresh the reference report run `python -m evaluation.run --check --output evaluation/baseline.json` and update the README tables together. CI never overwrites the committed baseline.
