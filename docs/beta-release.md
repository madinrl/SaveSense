# SaveSense Cloud beta release checklist

This is a preparation guide. Building locally does not publish the website or upload the extension.

## Account setup

1. Use a separate test project for previews. Apply migrations 001 through 003 in order. Verify the two-account checks below.
2. Enable **Confirm email** in Supabase Auth. Set the Site URL and allowed redirect URL to the exact public HTTPS origin with a trailing slash. Keep the default confirmation and recovery links using `{{ .ConfirmationURL }}`. The client expects Supabase's implicit email callback, not a custom code exchange. [Password setup](https://supabase.com/docs/guides/auth/passwords) and [email templates](https://supabase.com/docs/guides/auth/auth-email-templates).
3. Test delivery with an authorized inbox. Check signup, resend, expired links and password recovery end to end. The built-in service restricts recipients. Configure SMTP before wider signup. Do not forward email links, capture callback URLs or use real user passwords in tests.
4. Check privacy and terms with the operator before launch, including provider retention, hosting region, contact process and required disclosures. Confirm the [Issues page](https://github.com/madinrl/SaveSense/issues) accepts public requests for a private channel.

## Vercel

The project root contains [vercel.json](../vercel.json). Use the Other preset, Python 3 in the build environment and no output-directory override. Set these variables for the intended environment only.

| Name | Value |
| --- | --- |
| `SAVESENSE_SUPABASE_URL` | Project HTTPS origin |
| `SAVESENSE_SUPABASE_PUBLISHABLE_KEY` | Public key beginning with `sb_publishable_` |
| `SAVESENSE_SITE_URL` | Exact public HTTPS origin of the website |

Test the following in a fresh checkout. The builder stops if the static output already exists.

```powershell
$env:SAVESENSE_SUPABASE_URL = "https://project-ref.supabase.co"
$env:SAVESENSE_SUPABASE_PUBLISHABLE_KEY = "sb_publishable_EXAMPLE"
$env:SAVESENSE_SITE_URL = "https://site.example"
python build_vercel.py
```

Only website files go to `.vercel/output/static`. [Build Output configuration](https://vercel.com/docs/build-output-api/configuration) sets the site headers, including a CSP restricted to the selected project. When deployment is approved, check the root, `/?view=library`, `/privacy.html`, `/terms.html` and response headers over HTTPS. Connecting a Git repository can initiate a deployment. Keep that step on hold until approved.

## Two-account release check

Use distinct test accounts and fictional items. Test A and B can each create a save and upload a tiny image. Confirm that each can retrieve its own save and attachment. Verify the other account cannot read the row by ID or download the file by path. Sign out and confirm that a previous library does not remain visible. Remove the temporary files and saves. Repeat after policy changes.

## Chrome Web Store submission draft

**Name** — Save to SaveSense Cloud

**Short description** — Save the current page to your private SaveSense cloud library in one click.

**Listing copy** — Sign in to the extension with your SaveSense account. Click the toolbar icon or press Alt+Shift+S to save a page. SaveSense stores the page title, URL and up to 50,000 characters of readable text so you can find it later. If readable text is unavailable, the link may still save. Open your library to add notes, tags, collections, tasks and reminders. Requires a cloud account and an internet connection.

| Permission | Purpose |
| --- | --- |
| activeTab | Read the current tab after a click or shortcut. |
| scripting | Extract readable text with bundled code on that tab. |
| storage | Keep the extension's own sign-in session in Chrome. |
| contextMenus | Open the library and account controls from the toolbar menu. |
| Project host | Authenticate and write saves to the selected Supabase origin. |

Declare account and authentication information, URLs and captured website content in the privacy questionnaire. Review the final data flows against the current form. The single purpose is user-initiated page capture. No remote scripts are required. Use the site's published privacy URL. Never put credentials in listing text or source control.

1. Build with [the public configuration](../README.md#deploy-the-separate-supabase-cloud-beta) after finalizing the HTTPS domain. Load the unpacked extension and test a public page, restricted tab, signed-out capture and a body-only search.
2. Use the generated `savesense-cloud.zip` with `manifest.json` at its root. Confirm the version is higher than any prior submission. Exclude the website and test fixtures.
3. Use the bundled 128px icon and prepare genuine cloud screenshots plus promotional artwork following the [image specifications](https://developer.chrome.com/docs/webstore/images). The README screenshots show the local app.
4. Before [submission](https://developer.chrome.com/docs/webstore/publish), confirm the developer account, applicable fees, distribution settings, support channel and reviewer access. Provide a dedicated minimal test account through the private review form if needed.
