# Changelog

## Unreleased · cloud beta preparation

- Sign in once on the website for one-click Chrome saves. Cloud extension 1.6 retires the separate login and clears the old extension session on upgrade.

- Added email verification feedback, resend, password recovery and a first-save guide.
- Added website privacy and terms pages, Vercel packaging and a Chrome Web Store archive.
- Updated repository links and added the MIT license.

## Unreleased · hardening

### Added

- Import browser bookmarks, Pocket CSV and Raindrop CSV with preview, duplicate review and confirmation in local libraries.
- Change a password or delete an account in the private-library beta. Failed sign-ins now trigger delays and temporary lockouts.
- Use optional RapidOCR for English and Hindi attachments. Linux and macOS notification adapters retain in-app and calendar fallbacks.
- Inspect worker and model status at `/api/diagnostics`. Rotating logs identify requests without recording saved text.
- Run the local app in a non-root container with a persistent volume and loopback publishing.

### Changed

- Model setup verifies downloaded and cached model assets against pinned hashes.
- Supabase migration 003 adds per-user limits and English full-text search alongside simple search. Apply it after 001 and 002 before using the updated cloud client.
- The Python server is split into typed modules behind the existing launcher. The browser uses local ES modules.
- The repository now includes [security guidance](SECURITY.md), [contributor instructions](CONTRIBUTING.md) and a [verification report](docs/hardening-report.md).

### Verification

- Added HTTP isolation, model integrity, log privacy, launch, OCR, notification, import and database policy checks.
- Added a [frozen synthetic evaluation](evaluation/README.md) with confidence intervals and [failure analysis](evaluation/ERRORS.md).
- Added CI checks for typed Python, Linux OCR, database policies and Docker persistence. See the verification report for local results and pending checks.

Cloud semantic search remains a [design proposal](docs/design/cloud-semantic.md). This entry does not represent a deployment.
