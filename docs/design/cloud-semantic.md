# Semantic search for the cloud beta

**Proposal only.** Keep keyword search as the default. For a first opt-in trial, generate embeddings and rank them in the browser, limited to the current collection or a small library. Revisit Postgres when repeated downloads or device limits make that impractical.

## Starting point

[The cloud website](../../cloud/website.js) searches Supabase text columns with simple and English full-text queries. The [local search engine](../../semantic.py) uses MiniLM on the user's machine. Local Python inference cannot run unchanged on the static site. This proposal adds no migration, model, API or runtime dependency.

An embedding represents text as a list of numbers. Similarity between lists can help find paraphrases. **Where embeddings are computed and where they are searched are separate decisions.** Both options below could compute embeddings on the device. [Supabase's pgvector guide](https://supabase.com/docs/guides/database/extensions/pgvector) explains the database option.

| Decision | Postgres with pgvector | Browser computation and ranking |
|---|---|---|
| Data flow | Generate item vectors on an authorized device, sync them, then send a query vector for database ranking. Other devices can reuse the item vectors. | Fetch authorized text, embed items and the query locally, and score in a worker. Each device repeats this work. |
| Privacy | Stored vectors and query vectors can reveal meaning. Protect them like source text. Server-side generation would also expose input to the inference service. | No extra query or vector upload for semantic-only searches. More private text reaches browser memory. Cloud items still live in Supabase. |
| Cost | Database storage, writes, similarity queries and any index consume project resources. Server inference would add another compute budget. | Model hosting, Supabase download traffic, device memory, battery and initial processing time. Reopening a session can repeat downloads. |
| Complexity | Versioned chunk rows, permissions, invalidation, deletion and a search function. Extension captures need a queue or a later authorized session for indexing. | A compatible model runtime, worker, cancellation, progress and careful handling of partial coverage. Large libraries may exceed mobile budgets. |

Neither option guarantees zero cost. Avoid paid inference and check measured bandwidth, compute and storage against the project's available quotas before rollout.

## Proposed browser trial

1. Ask for consent before downloading the model or additional item text. Show the scope and download estimate. Bundle a pinned, verified browser model and tokenizer on the same origin. Test worker and runtime compatibility with the existing CSP. If unsupported, leave keyword search available.
2. Fetch only the signed-in user's selected text fields through existing access controls. Exclude attachment binaries. Page through the entire selected scope within an explicit resource budget. Ranking just the keyword matches would miss paraphrases.
3. Chunk long text in a worker. Keep vectors in memory keyed by account, item, content revision and model version. Recompute edited items and discard deleted ones. On sign-out or account change, cancel requests, terminate the worker and discard late results.
4. Show indexing coverage. Never label partial results as a full-library search. If the scope is too large, offer a smaller collection or keyword search. Explain that switching to keyword search sends the search terms to Supabase.
5. Compare results against keyword search using labeled paraphrases and exact names. Measure cold start, transferred bytes, peak memory and query latency on mobile and desktop. Verify account switching, revocation and collection boundaries before enabling a trial.

## When to switch

If measurements show unacceptable cold starts or repeated transfers, trial pgvector with browser-generated vectors. Keep owner and item identifiers tied by a database constraint, cascade deletes, reject stale revisions and never compare incompatible model versions. Begin with exact ranking over authorized rows before considering an approximate index.

Use an invoker-rights function with a fixed search path, authenticated-only grants and row-level security on every vector row. Apply owner and collection restrictions before ranking. Test anonymous access, two distinct accounts and deleted collections. Never expose a service key to the browser. [Supabase's permissions guide](https://supabase.com/docs/guides/ai/rag-with-permissions) describes permission-aware retrieval.
