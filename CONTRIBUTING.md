# Contributing to SaveSense

Start with a clean checkout and a short-lived branch. Use fictional saves and a separate browser profile. Never test restores or account deletion against a personal library. Report sensitive issues through [SECURITY.md](SECURITY.md).

## Local checks

Use Python 3.10 or newer. Create a virtual environment with `python -m venv .venv`. Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in a POSIX shell.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check savesense server.py build_cloud.py tests/test_cloud_build.py tests/test_entrypoints.py
python -m mypy
python -m unittest discover -v
python build_cloud.py --project-url https://project-ref.supabase.co --publishable-key sb_publishable_EXAMPLE --website-url https://site.example --output dist-cloud-check
```

Choose an unused output directory. The dummy build packages local files without deploying. The optional real OCR test needs [verified assets and a test font](.github/workflows/tests.yml).

## Checks by change

| Change | What to verify |
| --- | --- |
| Search or Ask | In a disposable checkout, run `python setup_chat.py` and `python -m evaluation.run --check`. Setup downloads models. Keep the [frozen holdout](evaluation/README.md) unchanged. Diagnose failures on development fixtures and report measured results. |
| HTTP or persistence | Add tests with temporary libraries. Check user boundaries, rejected requests, rollback and backup compatibility. Never log payloads or exception text. |
| Browser or extension | Keep local assets offline and compatible with the strict CSP. Test keyboard navigation, narrow screens, both themes, capture and the console. Follow the [screenshot checklist](docs/images/README.md) for visual changes. |
| Supabase | Add a numbered migration. Preserve existing migrations and extension clients. Run the [local database checks](README.md#manual-checks-for-a-disposable-library) on a disposable stack. Never use a hosted production project for tests. |
| Docker | Verify loopback binding and non-root execution. Save a fictional note and recreate the container with the same volume. See the [CI smoke check](.github/workflows/tests.yml). |

## Before review

1. Keep commits focused. Pin new dependencies and explain why the standard library or existing code is insufficient.
2. Run `git diff --check` and inspect `git diff --cached`. Exclude secrets, model files, real saves, generated bundles and backups.
3. Describe the user-visible change, checks run, skipped platforms and any migration or rollback steps. Include sanitized screenshots for UI changes.
4. Update the [unreleased changes](CHANGELOG.md) and relevant usage instructions. The project uses the MIT license. See [README](README.md#license-and-acknowledgements).
