# Reporting a security issue

If GitHub shows **Security → Report a vulnerability**, use that private form on the [SaveSense repository](https://github.com/madhur12031203/SaveSense/security). Otherwise, open a public issue asking the maintainer for a private contact method. Keep technical details private until a channel is agreed. No dedicated security email or response deadline is confirmed.

In the private report, include the commit, operating system, browser, library mode, expected behavior and impact. Provide minimal steps with fictional saves and test accounts. A request ID, route label and error class are usually enough to identify a failed request.

Never send passwords, cookies, tokens, service keys, personal captures, raw logs, database files or backup archives. Revoke exposed credentials through their issuer immediately.

## Trust boundaries

| Mode | What to protect |
| --- | --- |
| Original library | Anyone with local service access can use the library. Keep it on loopback. The extension checks origin format but does not pin a specific extension ID. |
| Local accounts | Each account has a separate library. Login throttling, salted scrypt hashes and HttpOnly cookies do not protect against someone with filesystem access. HTTPS or `SAVESENSE_SECURE_COOKIES=1` enables the Secure flag. The flag alone does not provide TLS. |
| Docker | Use the supplied loopback port mapping and a trusted private network. The container listens on its internal interfaces. Never run the container flag on a native installation. Protect the persistent volume. |
| Cloud beta | Use a publishable key only. Apply migrations in order. Verify row and storage policies with two disposable accounts before sharing. Supabase receives saved content and search queries. This is not end-to-end encryption. |

## Handling private data

- Protect browser profiles, disks and ZIPs. SQLite and exported libraries have no application-level encryption. Account deletion cannot erase previously exported copies.
- Review sensitive tabs before capture. Treat imported text and citations as untrusted content. Verify source details before approving a reminder.
- Keep the strict content security policy. Use the supplied setup scripts to check model and tokenizer hashes. Stop on verification failures.
- Use disposable libraries for tests. Never commit `data/`, credentials, environment files, generated cloud bundles or private fixtures. Review the staged diff before committing.
