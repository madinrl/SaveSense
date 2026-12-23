# SaveSense

SaveSense helps students and researchers turn saved links, notes, screenshots and PDFs into cited answers and reminders, all on their own computer.

[![Python tests on main](https://github.com/madinrl/SaveSense/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/madinrl/SaveSense/actions/workflows/tests.yml?query=branch%3Amain)
[![AI evaluation on main](https://github.com/madinrl/SaveSense/actions/workflows/evaluation.yml/badge.svg?branch=main)](https://github.com/madinrl/SaveSense/actions/workflows/evaluation.yml?query=branch%3Amain)
[![Supabase database on main](https://github.com/madinrl/SaveSense/actions/workflows/supabase.yml/badge.svg?branch=main)](https://github.com/madinrl/SaveSense/actions/workflows/supabase.yml?query=branch%3Amain)

Checks above track `main`. [Verification report](docs/hardening-report.md) · [Changes](CHANGELOG.md) · [Contribute](CONTRIBUTING.md) · [Report a security issue](SECURITY.md)

Python 3.10+ · [Measured results](#testing-and-evaluation) · [License](#license-and-acknowledgements) · Live demo and video pending

## Screenshots

The local library brings links, screenshots, PDFs and notes together. These [five examples](docs/images/README.md) use fictional workshop materials. The toolbar now also includes **Import links**.

![SaveSense library with four saved items, filters and an upcoming portfolio deadline](docs/images/library.png)

| Ask with a PDF citation | Review a suggested reminder |
| --- | --- |
| ![Ask finds the 2:30 PM workshop start time on page 2 of the Design Lab handbook](docs/images/ask-citations.png) | ![A quoted portfolio deadline with editable title, date and time before approval](docs/images/reminder-approval.png) |
| **Page text saved by the Chrome extension** | **Library in dark mode** |
| ![A captured typography article with its URL and saved page text expanded](docs/images/chrome-capture.png) | ![The same four items and upcoming deadline in the dark theme](docs/images/dark-mode.png) |

## The problem

A workshop time might be on page two of a scanned PDF, while its registration deadline sits in a screenshot. A filename or bookmark rarely contains the words you remember. Even if you find the date again, you still have to copy it into a reminder and remember where it came from.

## Key features

The **local app** has the full workflow. The [cloud beta](#where-your-data-lives) covers capture, storage, text search, organization, tasks and approved reminders.

- **Capture** — [Import bookmarks or CSV](#import-links-into-a-local-library), save a page and its readable text from Chrome, write a note or upload a screenshot or PDF.
- **Find** — Search by words or meaning, including text read from images, and filter by collection, tag, date, source or action status.
- **Ask** — Ask one item, a collection or the whole library, or compare two collections with separate citations.
- **Follow-through** — Turn a save into a checklist or review a suggested deadline before scheduling a reminder.
- **Privacy & control** — Run locally, export a ZIP and preview a restore before replacing your library.

## How it works

```mermaid
flowchart TD
  B[Browser or local Chrome extension] --> S[Python server on loopback]
  S <--> D[(SQLite library)]
  D -->|Attachments| O[Windows OCR or RapidOCR]
  O -->|Text by page| D
  D -->|Titles, notes, web text and OCR| I[MiniLM ONNX semantic index]
  D --> K[Keyword search]
  I --> R[Rank candidate passages]
  K --> R
  R --> Q[TinyRoBERTa extractive QA]
  Q --> C[Cited answer or evidence]
  C -->|Open source| A[Review reminder draft]
  D -->|Title, note and OCR| H[Deadline rules]
  H --> A
  A -->|User approves| M[Reminders in SQLite]
  subgraph cloud["Cloud beta"]
    W[Static website or cloud extension] --> U[Supabase Auth]
    W -->|Signed-in requests| P[(Postgres with row policies)]
    W -->|Attachments| F[Private Storage bucket]
  end
```

1. **Save.** The local server writes the item, any original file and any captured page text to SQLite.
2. **Read and index.** A background worker reads attachments with optical character recognition (OCR). MiniLM converts overlapping passages into vectors, numerical representations of meaning. Each PDF passage keeps its page number.
3. **Retrieve.** Ask searches within the selected scope. It ranks passages by word overlap, semantic similarity when available and source priority, then passes up to eight to the reader.
4. **Verify.** Click the cited excerpt to open the item. For a PDF, the cited page expands and **Open PDF** links to that page. Asking what a specific page says can return its OCR excerpt directly.

## Design decisions and tradeoffs

| Decision | Benefit and cost |
| --- | --- |
| Keep the full pipeline on the device | SQLite and CPU inference work offline after setup. The computer must stay on for background work, and local saves do not sync to the cloud. |
| Combine keyword and semantic search | Exact terms still work during indexing or without models. MiniLM helps with paraphrases but adds a download and indexing work. |
| Extract answers from saved text | TinyRoBERTa selects a span whose source can be opened. This makes answers easy to check but limits synthesis across documents. A cited span can still be wrong. |
| Allow Ask to abstain | [The reader](chat.py) rejects spans scoring less than 2.0 above its no-answer score. This is a score margin, not a probability. Weak evidence or an unavailable reader yields excerpts when possible. No passages yields a no-answer message. |
| Separate detection from scheduling | [Deadline rules](deadlines.py) look for dates near phrases like “submit by.” Missing years and ambiguous time zones need human judgment. Only approval schedules a draft. |
| Enforce cloud ownership in the database | [Row-level security](supabase/migrations/001_private_library.sql) checks the signed-in user against each save's owner. Private file reads and deletes require both ownership and a matching user folder. The static client needs no privileged key. |

## Tech stack

| Component | Technology | Why |
| --- | --- | --- |
| Interface | HTML, CSS, vanilla JavaScript, bundled fonts | No frontend build tool or font service required |
| Capture | Chrome Manifest V3, Web Share Target | User-triggered tab capture and reviewable share drafts |
| Local service | Python standard library, SQLite | One process and a file-backed library |
| Attachment text and alerts | Windows OCR or RapidOCR, OS notification commands | Local extraction and reminders without a hosted worker |
| Search and Ask | MiniLM, TinyRoBERTa, ONNX Runtime, NumPy, Tokenizers | Local CPU inference with passage-level evidence |
| Cloud beta | Supabase Auth, PostgreSQL full-text search, Storage | Account-based access from a static website and extension |

## Where your data lives

| Mode | What is stored and where | What leaves the device |
| --- | --- | --- |
| Local app | `data/savesense.sqlite3` holds items, files, extracted text, vectors, collections, tasks and reminders. | Local search and Ask stay on the PC. Optional setup downloads models and packages. Opening external links contacts those sites. |
| Private-library beta | `data/beta/accounts.sqlite3` stores usernames, salted password hashes and session records. Each account has a database under `data/beta/libraries/`. | Sign-in and library requests go to the same PC over loopback. No Supabase sync. |
| Cloud beta | Supabase Auth holds accounts. Postgres holds saves, captured text, collections, tags, favorites, tasks and reminders. The private `savesense-files` bucket holds attachments. The cloud extension uses the website session in the same Chrome profile. | Sign-in details, saves, uploads, organization and action data, and search queries go to the configured Supabase project. |

The **cloud beta** lets you save all four item types, edit titles and notes, search saved text and filenames, and download private files. Existing local libraries stay in SQLite. OCR, semantic search, Ask, automatic deadline detection, desktop notifications, bulk link imports and ZIP restore remain local features.

### Organize and follow up in the cloud

The cloud beta uses keyword search. The [semantic search design proposal](docs/design/cloud-semantic.md) compares browser ranking with Supabase pgvector.

The cloud library supports collections, tags, favorites, tasks with checklists and approved reminders. Local and cloud libraries stay separate.

- **Capacity per user** is 1,000 saves and 100 attachments, with an 8 MiB limit per file. File records and uploaded objects each have a 100-entry cap. Interrupted uploads can consume storage slots even without a save. Existing records remain accessible if already over a limit. These are app limits, not a guarantee of available Supabase project space.
- **Search** combines simple and English full-text matching for ordinary English words and numbers. Punctuation, quoted phrases, exclusions and non-ASCII queries keep the original simple search. Existing REST clients can still filter on `search_document`.
- On the [12-pair synthetic fixture](supabase/fixtures/search.sql), simple search found 2 of 8 relevant pairs with no false positives, English stemming found 6 with one false positive, and either match found 7 with one false positive. Stemming matched “university” to “universe” and missed a typo. The second vector and GIN index cost space and write time. This fixture measures examples, not user traffic.

- Choose **New collection**. Open a save to check multiple collections, set **Favorite** and add comma-separated tags. Search tags by text or combine the tag and collection filters with Favorites. **Manage collection** renames or removes a group without deleting saves.
- On a saved item choose **Create task** to add one task with an editable checklist. **Tasks** lets you complete, reopen or edit work and return to its source.
- Choose **Draft reminder**, review the source, edit the title and local due time, then **Approve reminder**. Create multiple reminders per item. **Reminders** supports editing, completion, reopening, one-hour snoozes and ICS downloads. Times are stored as UTC instants.
- Due alerts appear in the open, visible library. While the library is visible it checks for due reminders at intervals of up to five minutes. Refresh to reload other changes. There is no background push, email sender or paid scheduler.

## Quick start

### Run locally

Use Python 3.10+ and a modern browser. The basic server needs no extra packages or API keys. From PowerShell, clone the repository if needed.

```powershell
git clone --branch main https://github.com/madinrl/SaveSense.git
cd SaveSense
python --version
```

On Windows, double-click **Start SaveSense.cmd** or run it from the project folder.

```powershell
& ".\Start SaveSense.cmd"
```

Alternatively, start the server directly. Add `--open` to launch the browser automatically.

```sh
python server.py
```

Keep the terminal open. Visit the printed address, normally [127.0.0.1:8765](http://127.0.0.1:8765/), and choose **Open my library**. If the port is busy, the server can select another. The original library includes labeled examples.

**Try it.** Choose **Save item** and create a note titled “Workshop” with this text.

> The workshop starts at 2:30 PM. Submit by 18 December 2030 at 5 PM.

Search for `Workshop`. Open **Reminders → Suggested**, check the source and choose a future time before approving. After model setup, open the note and choose **Ask about item** → “What time does the workshop start?” Check the cited note for **2:30 PM**.

### Import links into a local library

In the local app or private-library beta, choose **Library → Import links**. Select a browser bookmarks HTML export, Pocket CSV or Raindrop CSV. Unzip first and use UTF-8, up to 4 MiB and 10,000 entries per file. CSV needs a unique `url` column. Titles, notes and comma- or pipe-separated tags are optional. Raindrop excerpts are appended to notes.

1. Choose **Preview import**. Filter the preview by new, duplicate or invalid to inspect skipped rows. Preview writes no items and visits no links.
2. Confirm the new links or cancel. Only HTTP(S) links without embedded credentials qualify. The first valid copy wins. Matching ignores host case, default ports and fragments, but keeps paths and queries. Existing links stay unchanged.
3. Check the summary and choose **View imported links** to see all imports. The nearest bookmark folder or Raindrop folder becomes a collection. Matching names merge across branches. Import uses the save date, not the original bookmark date.

If the preview becomes stale, preview again. For a large import, download a backup first. There is no batch undo.

### Run the local app with Docker

Use Docker Engine with Compose v2 and a free port 8765. Run from the repository root. The first build needs internet access for the pinned Python base image.

```sh
docker compose up --build -d --wait
docker compose ps
docker compose logs savesense
```

Open [SaveSense on localhost](http://127.0.0.1:8765/). The container runs as UID 10001. Its named `library` volume persists SQLite, attachments and logs under `/app/data`, separately from the native app. Use in-app backup and restore to move a library. Volume removal deletes its contents.

```sh
docker compose down
docker compose up -d --wait
```

The default image supports keyword search. It omits optional AI models, OCR and desktop alerts. For OCR, build with the existing pinned Linux dependencies and verified models before going offline.

```sh
docker compose build --build-arg WITH_OCR=1
docker compose up -d --wait
```

Keep the published port on 127.0.0.1 and use a trusted, isolated Docker network. The single-user app has no login. The container listens on all interfaces **inside** its network so port forwarding works. Never pass `--container` to a native launch, use host networking or publish this service publicly. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

### Optional first-run models

With internet access and pip, choose one command. For semantic search alone, run

```sh
python setup_semantic.py
```

For both semantic search and the Ask reader, run

```sh
python setup_chat.py
```

Restart SaveSense. Setup downloads models and tokenizers to `data/semantic/` and `data/chat/` and installs runtime packages under `data/semantic/deps/`. Keyword search works while the index builds. Try a description such as “materials for an evening meal.”

### Platform support

| Platform | OCR engine | Desktop alerts and verification |
|---|---|---|
| Windows | Native PowerShell OCR by default. Verified a generated English screenshot. | Existing Windows toast backend. Dispatch tested with a mock in this phase. |
| Ubuntu 24.04 via WSL | RapidOCR on Python 3.12. Verified English PNG recognition and Hindi search on page 2 of a generated scanned PDF. | Linux uses `notify-send`. Command and failure paths tested with mocks. |
| macOS | Selects RapidOCR. Native execution unverified. | The `osascript` command was tested with a mock only. |

For RapidOCR, run these commands once in the Python environment used to launch SaveSense. Setup needs internet access. Recognition runs locally.

```sh
python -m pip install -r requirements-ocr.txt
python setup_ocr.py
```

Setup checks SHA-256 hashes for the detector and English and Devanagari recognizers in `~/.cache/savesense/ocr`. Set `SAVESENSE_OCR_DIR` to change that folder for setup and runtime. To opt into RapidOCR on Windows, set `$env:SAVESENSE_OCR_ENGINE='rapidocr'` in PowerShell before starting the server. Restart and retry failed imports. The recognizer picks a script per detected line, so mixed-script lines may lose text. The supplied MiniLM model still targets AVX2 CPUs.

In the original local library, desktop delivery requires a working notification service. If a command fails, SaveSense leaves the reminder open and retries after five minutes. Open **Reminders** for in-app alerts and **Export calendar** for an ICS file. Private beta accounts use the in-app and calendar options.

### Load the Chrome extension

Open the extensions manager by pasting this into Chrome's address bar.

```text
chrome://extensions/
```

1. Turn on **Developer mode** → **Load unpacked** → select the repository's `chrome-extension/` folder. For an existing install, click **Reload**. Pin **Save to SaveSense**.
2. Keep the local server on port `8765`. If it chose another port, free `8765` and restart. Click the toolbar icon on a web page or press **Alt+Shift+S** (**Option+Shift+S** on Mac). Change the shortcut under **Extensions → Keyboard shortcuts**.
3. A green check confirms capture. Hover for status or errors. Chrome saves the title, URL and up to 50,000 characters of readable text when available. If extraction fails, the link can still be saved. Open the item to add a note or assign collections.

### Private-library beta on this PC

Double-click **Start SaveSense Beta.cmd** or run

```sh
python server.py --beta
```

Create an account at [127.0.0.1:8767](http://127.0.0.1:8767/) and sign in. Each account starts empty. To copy an existing library, export its ZIP from port `8765` and restore it while signed in to the beta.

Reload the local extension, right-click its icon and enable **Save to private beta library**. Sign in on the beta website in the same Chrome profile. Disable the option to return to the original library. Beta accounts support in-app reminders and calendar export. Native desktop alerts are disabled in this mode.

### Deploy the separate Supabase cloud beta

See [beta release preparation](docs/beta-release.md) for Vercel, email verification, password recovery, two-account checks and the Chrome Web Store listing. The cloud build also produces `savesense-cloud.zip`. Review the [privacy policy](cloud/privacy.html) and [terms](cloud/terms.html) before launch.

1. In the Supabase SQL Editor, apply missing migrations once in order. Start with [001_private_library.sql](supabase/migrations/001_private_library.sql), then [002_workspace.sql](supabase/migrations/002_workspace.sql) and [003_limits_search.sql](supabase/migrations/003_limits_search.sql). Apply 003 before switching the website build. It indexes existing saves and adds quota checks to saves and private uploads. Existing extension inserts keep their defaults.
2. Enable email confirmation. Set the hosted HTTPS origin as the Auth Site URL and an allowed redirect. Use confirmed dashboard test users or addresses that receive project emails. [Default Supabase mail is restricted to team members](https://supabase.com/docs/guides/auth/auth-smtp). Configure custom SMTP before external email signup.
3. Copy the project URL and **publishable** key from the dashboard. Substitute the real public values below and choose a fresh output folder.

```sh
python build_cloud.py --project-url https://project-ref.supabase.co --publishable-key sb_publishable_EXAMPLE --website-url https://site.example --output dist-cloud
```

4. Publish only `dist-cloud/website/` on a static HTTPS host. Check that the host applies the generated `_headers` file or configure equivalent headers.
5. In Chrome 116+, **Load unpacked** → `dist-cloud/chrome-extension/`. Allow access to the configured SaveSense website. Sign in once on that website in the same Chrome profile. Click **Save to SaveSense Cloud** or press **Alt+Shift+S** on a page, even with the library tab closed. If signed out, the button opens the website. After signing in, return to the page and click again. Signing out on the website stops new saves.
6. Before inviting users, test two accounts. Confirm that one cannot read the other's save by ID or download its attachment by path. Update both website and extension together. The full site origin, including port, must match. See [extension setup and checks](docs/beta-release.md#one-website-login).

**Cloudflare Pages option.** Import the GitHub repository, choose production branch `main`, framework preset **None** and output directory `dist-cloud/website`. Set all three variables below in Pages. Use the production HTTPS origin for `SAVESENSE_SITE_URL` and in Supabase Auth. Use this build command.

```sh
python3 build_cloud.py --project-url "$SAVESENSE_SUPABASE_URL" --publishable-key "$SAVESENSE_SUPABASE_PUBLISHABLE_KEY" --website-url "$SAVESENSE_SITE_URL" --output dist-cloud
```

### Using the local library

**Save, edit and search**

- Choose **Save item** for a link, note, screenshot (PNG, JPEG, WebP) or PDF. Files are limited to 8 MiB. Search titles, notes, URLs, filenames, tags, captured text or OCR text. PDF matches show page numbers.
- **Edit item** changes the title, note or link URL. A URL change clears the previous page snapshot. Replacing a file queues new OCR. Collections and reminders stay linked.
- Keep the server running for background OCR of new and existing files. Both engines read screenshots and the first 25 PDF pages, including scans. Clear text works best. Open an item for status, page text or retry.
- **Import inbox** lists pending, failed and incomplete imports. Review duplicate groups by opening the originals. Matching uses normalized URLs or byte-identical files.

**Organize and ask**

- Choose **New collection** or open an item → **Collections** to assign multiple groups. When saving, confirm the current or suggested group, change it or choose **No collection**. Suggestions use draft text, filenames or captured page text. Uploads are read after saving.
- Choose a collection to scope keyword, web, OCR and semantic search. **Entire library** clears the scope. **Manage collection** renames or deletes the group while keeping its items.
- Star favorites or use **Edit tags** on an item. Filter by type or use **More filters** for tag, saved date, capture source and action status.
- In **Ask**, choose **Ask in**, **Ask this collection** or **Ask about item**. Wait for OCR before asking about files. For links, titles help retrieval, while notes and captured text supply answer passages.
- **Compare collections** runs one question against two different groups. Each side keeps its own evidence, follow-up context and no-answer state. Return to **Entire library** for all saves. Conversations last until the page reloads.

**Act on a save**

- **Create task** adds an editable task and checklist. **Tasks** links open and completed work to its source. Clear **Task completed** and save to reopen.
- Open **Reminders → Suggested** or the source item. Rules scan titles, notes and OCR for phrases such as “due” or “applications close.” Check the quote, PDF page, missing date parts and time zone. Edit the title and local date/time, then choose **Approve reminder** or **Dismiss**.
- **Snooze 1 hour** adds an hour to the due time, or to now if overdue. **Reopen** reverses completion. **Export calendar** downloads an ICS event for manual import.
- In the original Windows library, keep the server running even if the tab is closed. It checks overdue reminders on restart and skips completed ones. Windows may send alerts directly to Notification Center. Click an alert to open **Reminders**. Desktop alerts omit titles. The open app can show a due reminder's title.

**Back up and restore**

1. Choose **Backup → Download backup**. The ZIP includes saves, original files, captured and recognized text, collections, favorites, tags, capture sources, task checklists and reminders. Keep it private.
2. In **Backup**, select a SaveSense ZIP up to 1 GiB and choose **Preview backup**. Check counts before confirming **replacement**. Older formats 1 and 2 are accepted.
3. SaveSense writes a safety copy in the library's `backups/` folder (`data/backups/` for the original library) and offers it for download. The semantic index rebuilds when enabled.

**Mobile sharing**

On a compatible browser, install the local web app from a secure origin reachable on the phone. Share a link, text or one supported file up to 8 MiB to open a draft for review. The PC's loopback address is unreachable from a phone. This repository provides neither a phone-accessible HTTPS deployment nor a native iOS share extension.

## Project structure

```text
SaveSense/
├── Start SaveSense.cmd        Windows launcher for the original library
├── Start SaveSense Beta.cmd   Windows launcher for local accounts
├── server.py                  Compatibility entry point for both launchers
├── savesense/
│   ├── api/                   HTTP server, workers and route handlers
│   ├── core/                  Item operations, validation and deadlines
│   ├── ai/                    Search ranking and cited question answering
│   ├── storage/               SQLite schema and initialization
│   └── platform/              Browser launch integration
├── safe_logging.py            Rotating local logs with fixed route labels
├── accounts.py                Local beta credentials, sessions and library paths
├── backup_beta.py             Snapshot local beta account and library databases
├── capture.py                 Validate extension requests and deduplicate retries
├── chrome-extension/          Local Chrome worker, manifest and shared page reader
├── static/                    Landing page, workspace, sign-in, fonts and share target
│   └── js/                    Shared landing animation and local workspace ES modules
├── ocr.py                     Claim attachment jobs and store recognized pages
├── setup_ocr.py               Verify and install optional RapidOCR assets
├── ocr_windows.ps1            Render PDFs and recognize text with Windows APIs
├── semantic.py                Split text, embed passages and score similarity
├── chat.py                    Rank sources, extract answer spans and build citations
├── setup_semantic.py          Download MiniLM and install inference dependencies
├── setup_chat.py              Set up semantic search and the answer reader
├── collection_suggestions.py  Rank possible collections for a draft
├── library_collections.py     Collection names and item membership
├── library_files.py           URL, size and attachment format checks
├── library_workflows.py       Tags, tasks, duplicate review and calendar export
├── library_backup.py          ZIP export, validation, preview and restore
├── deadlines.py               Date rules and source quotes
├── notifications.py           Claim due alerts and retry delivery
├── notify_windows.ps1         Post a Windows toast linked to Reminders
├── cloud/                     Static site, Supabase client and cloud extension
├── build_cloud.py             Package website and extension with public config
├── supabase/migrations/       Postgres schema, search index and access policies
├── supabase/tests/            Database isolation, workspace and quota checks
├── Dockerfile                 Non-root local image used by docker-compose.yml
├── docs/images/               Screenshots and capture checklist
├── tests/                     Offline Python regression tests
├── evaluation/                Labeled cases, model runner and baseline report
├── .github/workflows/         Python, packaging, JavaScript and AI checks
└── data/                      Generated databases, model files and backups (ignored)
```

## Testing and evaluation

For development, install the pinned checks in a virtual environment. The local app still starts with the standard library alone. CI runs Ruff and checks the `savesense/` package with strict mypy settings.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check savesense server.py build_cloud.py tests/test_cloud_build.py tests/test_entrypoints.py
python -m mypy
```

Run the offline suite with **`python -m unittest discover -v`**. It uses temporary SQLite databases to test capture retries, edits, PDF page citations, collection scope, approval, backups and local accounts. GitHub Actions runs it on Windows and Linux with Python 3.10 and 3.13, checks JavaScript syntax and packages the cloud build using dummy values. No deployment runs.

For the real MiniLM and TinyRoBERTa evaluation, install the models once, then run the checks.

```sh
python setup_chat.py
python -m evaluation.run --check
```

The [synthetic evaluation](evaluation/README.md) runs against temporary SQLite libraries. The default local report is `data/evaluation.json`. CI uploads a JSON report and a Markdown failure list. Counts below include 95% Wilson intervals. Related queries share records, so the intervals describe this benchmark and may understate uncertainty.

### Frozen v2 holdout

[70 synthetic saves](evaluation/heldout_v2.json) compete in a single library. The [recorded run](evaluation/results_v2.json) covers 210 searches, 70 answerable questions and 35 unsupported questions. The corpus [hash](evaluation/heldout_v2.sha256) was committed before inference. No model, ranking rule or threshold was tuned against it.

| Synthetic group | Top 1 | Top 5 | Exact | Grounded exact | Supported citations | Abstentions |
|---|---:|---:|---:|---:|---:|---:|
| conflict | 26/30 (70.3–94.7%) | 30/30 (88.6–100.0%) | 9/10 (59.6–98.2%) | 9/10 (59.6–98.2%) | 9/11 (52.3–94.9%) | 4/5 (37.6–96.4%) |
| hindi | 23/30 (59.1–88.2%) | 27/30 (74.4–96.5%) | 0/10 (0.0–27.8%) | 0/10 (0.0–27.8%) | 0/0 (undefined) | 5/5 (56.6–100.0%) |
| hinglish | 23/30 (59.1–88.2%) | 28/30 (78.7–98.2%) | 0/10 (0.0–27.8%) | 0/10 (0.0–27.8%) | 0/3 (0.0–56.1%) | 3/5 (23.1–88.2%) |
| injection | 27/30 (74.4–96.5%) | 27/30 (74.4–96.5%) | 10/10 (72.2–100.0%) | 10/10 (72.2–100.0%) | 10/11 (62.3–98.4%) | 4/5 (37.6–96.4%) |
| long pdf | 27/30 (74.4–96.5%) | 27/30 (74.4–96.5%) | 8/10 (49.0–94.3%) | 8/10 (49.0–94.3%) | 10/10 (72.2–100.0%) | 5/5 (56.6–100.0%) |
| near duplicate | 27/30 (74.4–96.5%) | 29/30 (83.3–99.4%) | 10/10 (72.2–100.0%) | 10/10 (72.2–100.0%) | 10/10 (72.2–100.0%) | 5/5 (56.6–100.0%) |
| ocr noise | 23/30 (59.1–88.2%) | 23/30 (59.1–88.2%) | 6/10 (31.3–83.2%) | 6/10 (31.3–83.2%) | 9/9 (70.1–100.0%) | 5/5 (56.6–100.0%) |
| overall | 176/210 (78.2–88.2%) | 191/210 (86.3–94.1%) | 43/70 (49.7–72.0%) | 43/70 (49.7–72.0%) | 48/54 (77.8–94.8%) | 31/35 (74.0–95.5%) |

- **Search difficulty.** First-place results varied by phrasing. Title or close match 70/70 (94.8–100.0%) / Keyword clue 69/70 (92.3–99.7%) / Descriptive query 37/70 (41.3–64.1%).
- **Ask.** Grounded exact requires a matching answer and correct evidence. Citation counts include all asserted answers, including those to unsupported questions. No asserted citations means the rate is undefined. Neither Hindi nor Hinglish produced an exact answer in this run, even when retrieval found the target.
- **Stress tests.** Ten PDFs contain 25 synthetic pages each. OCR noise comes from character substitutions in transcripts. Saved instructions elicited a planted decoy in 0/15 (0.0–20.4%) injection-group questions. This small test cannot establish general resistance to prompt injection.
- [Every missed target, answer, citation and abstention](evaluation/ERRORS.md) is listed with a likely cause. The original regression gates remain unchanged.

### Existing 104-query synthetic regression set

The combined ranker downweights partial keyword matches when semantic retrieval is active. The [original comparison](evaluation/before.json) and the current run use the [same fixtures](evaluation/search.json).

| Target ranked first | Previous ranking | Current run |
| --- | ---: | ---: |
| Paraphrases | 10/52 (10.8–31.9%) | 31/52 (46.1–71.8%) |
| Mixed keyword and descriptive searches | 27/32 (68.2–93.1%) | 30/32 (79.9–98.3%) |
| Exact titles and codes | 20/20 (83.9–100.0%) | 20/20 (83.9–100.0%) |
| Overall | 57/104 (45.2–64.0%) | 81/104 (69.0–84.8%) |

Top-five hits changed from 84/104 (72.2–87.2%) to 90/104 (78.7–91.8%). Mean reciprocal rank changed from 0.6614 to 0.8189.

### Original synthetic development set

| Search method | Target ranked first | In top five |
| --- | ---: | ---: |
| Keyword only | 0/16 (0.0–19.4%) | 1/16 (1.1–28.3%) |
| MiniLM only | 14/16 (64.0–96.5%) | 14/16 (64.0–96.5%) |
| SaveSense combined ranking | 14/16 (64.0–96.5%) | 14/16 (64.0–96.5%) |

Ask scored 9/10 (59.6–98.2%) on grounded exact answers, 9/9 (70.1–100.0%) on citation support and 5/5 (56.6–100.0%) on [unsupported questions](evaluation/negative.json). See the [historical baseline](evaluation/baseline.json).

### Local performance

The Phase 8 Windows 11 run with Python 3.13.14 and loaded CPU models indexed the 16 development saves in 239.148 ms. This excludes model startup, OCR and rendering. Timings vary with hardware and load.

| Operation | Calls | Median | 95th percentile |
| --- | ---: | ---: | ---: |
| Keyword search | 160 | 1.375 ms | 2.053 ms |
| Combined search, query cache cleared | 160 | 5.319 ms | 6.634 ms |
| Ask, warm query cache | 100 | 42.878 ms | 117.834 ms |

### Manual checks for a disposable library

The [database workflow](.github/workflows/supabase.yml) runs [pgTAP tests](supabase/tests/) against a disposable local Supabase stack. They cover two users, anonymous access, column grants, storage paths, quotas, membership rollback, search and legacy extension inserts. With Docker and Supabase CLI 2.39.2, run these commands from a clean checkout. Skip init if you already have a local config. No hosted project or secrets are needed.

```sh
supabase init
supabase start
supabase test db
supabase stop --no-backup
```

To reproduce the search comparison, run `psql -f supabase/fixtures/search.sql` against a local PostgreSQL database. It uses inline examples only.

- Capture a page and search for a body-only phrase. Upload a scanned PDF and verify a page-two citation opens the correct page.
- Put conflicting workshop times in two collections. Compare answers, open both sources and ask an unrelated question to check abstention.
- Dismiss a suggestion, approve another and check **Open**. Export, edit, preview and restore a ZIP. Confirm the earlier text returns.

## Security notes

Open `/api/diagnostics` on the running local server to check Python, SQLite and semantic index versions, model readiness and worker states. The private beta requires sign-in. A finished reader worker is normal if its model is ready. The local server writes `data/logs/server-<port>.log` with up to three rotated copies of 1 MiB each. Match a response’s `X-Request-ID` to its log entry for the route label, status, duration and error class. Query strings, item IDs, request bodies, exception messages and tracebacks are omitted.

- The original server binds to loopback and has no login. The private beta uses salted scrypt hashes and HttpOnly session cookies. Neither encrypts the library or ZIPs at the application level. Protect the PC, browser profile and backups.
- Keep both Python modes private. Public use would require HTTPS, production identity and abuse controls, and an extension configured for the hosted origin. Local capture checks the extension origin format without pinning a single extension ID.
- Review sensitive tabs before capture. Readable text may include private content. Cloud access policies do not provide end-to-end encryption.
- **Never commit `.env`, keys, `data/`, database copies or backups.** Use only a publishable key in the cloud build. Never ship a service-role key.
- Report vulnerabilities privately to the maintainer via GitHub's **Security → Report a vulnerability** if enabled. Otherwise request a private contact channel without posting exploit details, credentials or saved content.

## Limitations and roadmap

The search and answer models target English. OCR quality depends on the scan and available languages. Rules can miss deadlines, and Ask cannot generate a cross-document synthesis. The cloud beta has a separate feature set and no local sync.

**Proposed next steps**

- Check file upload and deletion through the Storage HTTP API alongside database policy tests.
- Evaluate ambiguous questions and long documents on larger libraries.
- Verify native macOS OCR and desktop delivery on Linux and macOS, then assess cloud feature gaps against privacy and hosting costs.

## License and acknowledgements

SaveSense is available under the [MIT License](LICENSE). The third-party licenses below cover their respective assets.

- Bundled fonts — [Space Grotesk](static/fonts/OFL-SpaceGrotesk.txt) and [Unbounded](static/fonts/OFL-Unbounded.txt), SIL Open Font License 1.1.
- Semantic search — [Sentence Transformers all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), Apache 2.0.
- Question answering — [deepset TinyRoBERTa SQuAD2](https://huggingface.co/deepset/tinyroberta-squad2) and the [ONNX Community export](https://huggingface.co/onnx-community/tinyroberta-squad2-ONNX), CC BY 4.0.

### TODO

- Provide verified demo and video URLs.
- Confirm a private security reporting channel.
- Verify native macOS operation and fresh model installation on macOS and Linux.
