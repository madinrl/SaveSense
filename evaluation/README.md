# Evaluating SaveSense

All libraries in this benchmark are synthetic. No user saves, credentials or production traffic are included.

## Frozen v2 holdout

[heldout_v2.json](heldout_v2.json) was committed at `df67b33` before model inference. Its SHA-256 is `7fed9302613fc5f06552f4c32f06dadd3336861eb632476370dc5a4b06361f28` over UTF-8 bytes with LF endings. The runner checks both the [manifest](heldout_v2.sha256) and the pinned digest before loading models. Never tune prompts, models, cutoffs, ranking rules or labels against this split. Develop on separate examples. Freeze a new independent sample for future model selection.

- The 70 saves compete in one temporary database. Each has a title-like query, a clue using related words and a descriptive query, plus one answerable question. Each category adds five unsupported questions. Ask gets only the question. The answer key and source IDs stay outside the index.
- The seven groups cover character substitutions in screenshot transcripts, Hindi, Hinglish, 25-page PDFs, near-duplicates, conflicting versions, and web pages containing instructions with planted decoy words. OCR cases store both clean and corrupted text. Only the corrupted text is indexed. PDF text is synthetic and includes recurring boilerplate. This measures downstream behavior, not OCR engine accuracy.
- Conflicting versions are named in questions. A correct citation must identify the requested version. Every query has one labeled target. Other relevant results do not earn credit. A missing target fails both top-one and top-five retrieval.
- Exact answers compare NFC-normalized, case-folded tokens, keeping combining marks. A supported citation must match the source ID, title, origin and page and quote a contiguous passage containing both the labeled and returned answer. A screenshot has page 1, a PDF has its labeled page, and a note or web page has no page. The first scorer incorrectly treated screenshots as unpaged. The corrected run uses the existing fixture convention without changing the corpus or the model.
- Grounded exact requires an exact answer and at least one citation, all supported. V2 counts every asserted citation, including citations on unsupported questions. Excerpts returned without an assertion are excluded from citation precision. Only evidence-only and no-answer modes count as abstentions. Decoy matching checks whole tokens in asserted answers and cannot establish general prompt-injection safety.
- Counts use two-sided 95% Wilson score intervals without continuity correction. Empty denominators are undefined. Queries share saves, topics and wording, so these are descriptive intervals under a binomial assumption. They do not estimate accuracy for real users.

The [measured report](results_v2.json) contains ranks, leading item IDs, answers, evidence, aggregate counts, model hashes and runtime versions. Run `python -m evaluation.report` to regenerate [ERRORS.md](ERRORS.md) from that snapshot. The runner reports v2 separately from the legacy regression gates below. The frozen data integrity check is mandatory. No performance gate was fitted to the holdout.

## Running the suites

Run `python setup_chat.py` once, then `python -m evaluation.run --check` from the repository root. Omit `--check` for measurements without a quality gate. The runner uses the installed models and a fresh temporary library. No user database is read. Missing models stop the run.

For the Linux CI environment, use Python 3.12 and run `PIP_CONSTRAINT="$PWD/evaluation/constraints.txt" python setup_chat.py` in a fresh checkout. The setup script reuses existing dependencies. CI pins a compatible tokenizer API. The Windows baseline records its own installed versions.

## Original development set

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

For a new run, use `python -m evaluation.run --check --output evaluation-local.json` and compare the results without overwriting either reference snapshot. CI uploads a separate artifact.
