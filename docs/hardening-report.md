# SaveSense hardening report

This audit covers phases 0–8 on `hardening`. The comparison starts at `6f169a5`. Results are for local checks unless marked remote. No production migration, deployment or user-data test was performed in Phase 8.

## Phase 8 verification

| Check | Observed result |
| --- | --- |
| Windows, Python 3.13.14 | 54 passed, one optional real OCR test skipped |
| Ubuntu via WSL | 55 passed including real OCR |
| Static checks and packaging | Ruff and strict mypy passed. Dummy cloud site and extension built in a temporary directory. |
| Synthetic evaluation | Regression checks passed. On the frozen holdout the target ranked first for 176/210 searches (95% Wilson interval 78.2–88.2%). Grounded exact answers scored 43/70 (49.7–72.0%). Citation support was 48/54 (77.8–94.8%) and abstention was 31/35 (74.0–95.5%). |
| Repository documentation | 62 local link and anchor references resolved. Five of five gallery images present. |
| Remote GitHub badges | Python tests, AI evaluation and Supabase database returned passing badges on the published `hardening` branch. Local commits were not pushed. |

## Issues addressed and evidence

| Phase | Issue and change | Tests added or extended | Remaining limits |
| --- | --- | --- | --- |
| 0 | Established line-ending rules for source, Windows launchers and shell scripts. The normalization commit changed only attributes. | Checked the Git diff and attributes. | Local editor settings still vary. |
| 1 | Persisted per-name and per-IP login delays and temporary lockouts. Missing names use the password verification path and generic failures. | `test_accounts.py` checks equal hash work, restart behavior, expiry and shared IPs. `test_http_security.py` checks peer addresses and responses. | Equal work does not prove indistinguishable timing. Shared addresses can throttle multiple people. |
| 1 | Added conditional Secure cookies, password changes, session invalidation and confirmed account deletion. | Account and HTTP tests cover cookie flags, lifecycle, busy libraries and stale sessions. | No built-in public TLS termination. External backup copies survive deletion. |
| 1 | Added SHA-256 checks before publishing or reusing downloaded models and tokenizers. | `test_downloads.py` covers cached assets, corruption and failed downloads. | Hash checks do not guarantee availability or verify every transitive package. |
| 1 | Exercised request boundaries and private-library ownership using the real handler on ephemeral ports. | HTTP tests cover Host, Origin, extension preflight, cookies, body limits and access to another account's resources. | Extension origin format is checked without pinning a single ID. |
| 2 | Added database ownership, column privilege, storage path and cross-owner membership checks. | [pgTAP suite](../supabase/tests/) and [Supabase workflow](../.github/workflows/supabase.yml) cover anonymous and two-user cases. | SQL policies alone do not verify the hosted Storage HTTP API. |
| 2 | Migration 003 limits per-user saves and attachments. English stemming complements simple search and retains existing filters. Documented cloud tasks and reminders. | Quota, workspace and legacy insert checks plus the [search fixture](../supabase/fixtures/search.sql). | Stemming can conflate terms and miss typos. Quotas cannot guarantee project capacity. |
| 3 | Added rotating allowlisted logs, request IDs, specific error handling and diagnostics for models and workers. | HTTP tests inspect log fields, rotation, diagnostic responses and worker failures. | Test coverage cannot guarantee that other software or future changes never log sensitive values. |
| 4 | Split HTTP routes and domain code into a typed package while preserving launchers. Split browser code into local modules and updated cloud packaging. | `test_entrypoints.py`, `test_cloud_build.py`, Ruff, strict package mypy and CI syntax checks. | Packaging checks do not validate a hosting provider's response headers. |
| 5 | Added optional RapidOCR with verified English and Devanagari assets alongside Windows OCR. | `test_ocr.py` checks selection, missing or invalid assets, an English image and Hindi on scanned PDF page 2. | Real cross-platform test ran on Ubuntu via WSL. Recognition varies by scan and script. |
| 5 | Added Linux and macOS notification dispatch, retries and calendar fallback. | `test_notifications.py` checks mocked commands, privacy and unavailable desktop services. | Native delivery and notification clicks need a desktop session. |
| 6 | Froze a synthetic holdout covering conflicting sources, near duplicates, noisy text, long PDFs, Hindi, Hinglish and embedded instructions. Added Wilson intervals and a [miss inventory](../evaluation/ERRORS.md). | `test_holdout.py` checks hash, splits, scoring, citations, missing ranks, intervals and report coverage. The model runner checks existing gates. | Synthetic transcripts are not OCR measurements. Hindi and Hinglish each yielded zero exact answers in ten answerable cases. |
| 7 | Added HTML and CSV preview, deduplication, confirmation, metadata preservation and rollback. | `test_imports.py` and HTTP tests cover all three formats, malformed exports, stale previews, isolation, rollback and backup restore. | Local modes only. Folders flatten to their nearest name. No batch undo. |
| 7 | Added non-root Docker image, loopback publication and a named volume. Compared cloud semantic options in a [design note](design/cloud-semantic.md). | Entry-point tests check binding and port behavior. Compose config and Linux runtime reopen passed. Added a container recreation job. | No local Docker Engine. The new CI job and optional OCR image have not run here. Cloud semantic search was deliberately deferred. |
| 8 | Added reporting, contribution and change documentation. Checked five screenshots, linked three workflows and recorded the MIT preference. Moved the private blueprint locally and excluded it from Git. | `test_documentation.py` checks workflow badge targets and matches gallery names and PNG dimensions against the checklist. | No LICENSE file. Two library captures predate the import button. |

## README audit

The following claims or instructions still need independent or environment-specific confirmation. Reading code, checking a fixture or receiving a badge is different from exercising a production system.

| README area | What remains unverified |
| --- | --- |
| Pitch, examples and gallery | Usefulness to real students and researchers, performance on personal saves and whether the images were originally produced by live extension capture or OCR. All five images were inspected. The dashboard toolbar has since changed. |
| Local setup and UI | Fresh installation on every supported Python, OS and browser combination, Windows double-click launch, every filter combination, real Chrome shortcut mapping and site-specific text extraction. No current end-to-end rerun of every edit, compare, suggestion, reminder or calendar flow. |
| Storage and privacy | Absolute absence of outbound traffic, resistance to all timing attacks, exhaustive redaction and behavior on compromised devices. Older backup formats, maximum-size restores, crash recovery and full-disk failures were not all exercised. |
| Models and platforms | Fresh downloads on every platform, non-AVX2 operation, native macOS behavior, mixed-script quality and actual OS delivery, retry timing or click-through after restart. The Windows OCR example is historical. |
| Docker and mobile share | Actual image startup, non-root volume ownership, persistence across Docker recreation, optional OCR build and phone installation or share dispatch on a reachable HTTPS origin. |
| Cloud and deployment | Live project migrations, real sign-in and email delivery, production capacity, Cloudflare headers, browser-to-extension identity, two-device reminder timing and Storage upload/download/delete behavior. The documented SQL comparison is historical and was not repeated this phase. |
| Evaluation | Historical before-run environment, absence of all previous tuning and generalization to real workloads cannot be independently established. The frozen hash and current scores are checkable. Local latency is a single run, not a service guarantee. |
| CI, reporting and licensing | Remote badges describe published commits only. No live demo, video, private reporting channel, final copyright notice or independent review of the upstream model/export license terms was confirmed. The font notices are bundled. |

## Reproduce

Use a disposable checkout. Follow [contributor checks](../CONTRIBUTING.md) for the offline suite, static checks and dummy build. Run the model commands there with internet access for setup. Use the [OCR job](../.github/workflows/tests.yml) for the Linux font and environment configuration.

```sh
python -m unittest tests.test_documentation -v
python -m unittest discover
python setup_chat.py
python -m evaluation.run --check --output evaluation-ci.json
python build_cloud.py --project-url https://project-ref.supabase.co --publishable-key sb_publishable_EXAMPLE --website-url https://site.example --output dist-cloud-check
```

For the next review, run the Docker workflow in an isolated runner, test native desktop alerts and perform the two-account Storage HTTP checks with disposable users.
