---
name: tally
description: Tally Forms REST API CLI for forms, draft publishing, submissions, CSV/JSON exports, webhooks, analytics, workspaces, folders, and organization users/invites.
---

# Tally Forms

Agent-first Tally CLI with JSON envelope responses (`ok`, `command`, `result`/`error`, `next_actions`).

## Quick Start

```bash
python3 <skill-dir>/scripts/tally.py
python3 <skill-dir>/scripts/tally.py health
```

Auth order:

1. `TALLY_API_KEY` env var
2. `<skill-dir>/.env` containing `TALLY_API_KEY=...` (does not override env vars)
3. `op read "$TALLY_OP_REF"`, default `op://Development/Tally API/credential`

A key returns 401 when its creator leaves its organization. Create a replacement key in the organization you need.

## Command Groups

`tally` below means `python3 <skill-dir>/scripts/tally.py`. Brackets mark optional flags; alternatives separated by `|` are mutually exclusive. Every command and group accepts `-h`/`--help`.

### Auth & Discovery

```bash
tally
tally health
tally me
```

### Forms

```bash
tally form list [--workspace-id <id>] [--limit <n>] [--page <n>] [--all]
tally form get --id <formId>
tally form create --blocks-file <path> [--workspace-id <id>] [--folder-id <id>] [--template-id <id>] [--status <status>]
tally form create-simple --name <name> --fields <fields> [--workspace-id <id>] [--folder-id <id>] [--status <status>]
tally form update --id <formId> [--name <name>] [--status <status>] [--blocks-file <path>]
tally form save-draft --id <formId> --blocks-file <path>
tally form delete --id <formId>
tally form questions --id <formId>
```

Statuses: `BLANK`, `DRAFT`, `PUBLISHED`. Creation defaults to `DRAFT` unless the blocks file or flag sets a status. Update requires at least one changed field. `save-draft` saves blocks and optional file `settings` without publishing; `update --status PUBLISHED` publishes saved draft blocks. First publication requires blocks. Draft forms return no questions until published. Delete moves the form to trash.

### Submissions

```bash
tally submission list --form-id <id> [--filter all|completed|partial] [--start-date <iso8601>] [--end-date <iso8601>] [--limit <n>] [--after-id <id>] [--page <n>] [--all]
tally submission get --form-id <id> --id <submissionId>
tally submission delete --form-id <id> --id <submissionId>
tally submission export --form-id <id> [--filter all|completed|partial] [--start-date <iso8601>] [--end-date <iso8601>] [--limit <n>] [--after-id <id>] [--page <n>] [--all] [--format csv|json] [--output <path>]
```

### Webhooks

```bash
tally webhook create --form-id <id> --url <https://endpoint> [--signing-secret-env TALLY_WEBHOOK_SECRET]
tally webhook list [--form-id <id>] [--limit <n>] [--page <n>] [--all]
tally webhook update --id <webhookId> [--url <url>] [--enable|--disable] [--signing-secret-env <ENV_NAME>]
tally webhook delete --id <webhookId>
tally webhook events --id <webhookId> [--page <n>] [--all]
tally webhook retry --id <webhookId> --event-id <eventId>
```

Webhook update requires at least one changed field and cannot change the associated form.

### Workspaces

```bash
tally workspace list [--page <n>] [--all]
tally workspace get --id <workspaceId>
tally workspace create --name <name>
tally workspace update --id <workspaceId> --name <name>
tally workspace delete --id <workspaceId>
```

Workspace creation requires Pro. Delete moves the workspace and its forms to trash.

### Analytics

```bash
tally analytics metrics --form-id <id> [--period <period>]
tally analytics visits --form-id <id> [--period <period>]
tally analytics submissions --form-id <id> [--period <period>]
tally analytics dimensions --form-id <id> [--period <period>]
tally analytics drop-off --form-id <id> [--period <period>]
```

Periods: `today`, `yesterday`, `24h`, `7d`, `30d` (default), `3m`, `6m`, `12m`, `all`.

### Folders (Pro)

```bash
tally folder list --workspace-id <id>
tally folder create --workspace-id <id> --name <name> [--parent-id <id>]
tally folder update --workspace-id <id> --id <folderId> [--name <name>] [--to-workspace-id <id>] [--parent-id <id>|--root]
tally folder delete --workspace-id <id> --id <folderId>
```

Update requires at least one changed field; `--root` clears the parent. Delete removes the folder subtree and trashes its forms.

### Organization

```bash
tally org users [--org-id <id>]
tally org invites [--org-id <id>]
tally org remove-user --user-id <id> [--org-id <id>]
tally org invite --email <email> --workspace-id <id> [--org-id <id>]
tally org cancel-invite --id <inviteId> [--org-id <id>]
```

Without `--org-id`, commands look up `organizationId` via the current user. Repeat `--email` and `--workspace-id` to invite multiple people to multiple workspaces. `invite` sends invitation emails.

## DSL for `create-simple`

`--fields` grammar:

```text
label=type,label=type,...
```

Supported types: `text`, `email`, `number`, `phone`, `date`, `time`, `url`, `textarea`, `file`, `rating`, `choice:a/b/c`, `dropdown:a/b/c`, `checkbox:a/b/c`.

Use `form create --blocks-file` for complex blocks.

## Security Notes

- API key is never printed in full (preview is redacted).
- CSV export sanitizes header and cell formula prefixes (`=`, `+`, `-`, `@`, tab, carriage-return).
- Webhook `signingSecret` and `httpHeaders` values are redacted from output payloads.
- `--blocks-file` and `--output` paths are validated.
- API header: `tally-version: 2026-08-04`. Rate limit: 100 requests/minute; transient failures retry with backoff. `--all` is capped at 200 pages.

## Reference Files

| File | Purpose | When to read |
|---|---|---|
| `references/api_reference.md` | Endpoint map, auth/version headers, payload notes | When adding new commands or debugging request/response mismatches |
| `references/form_templates.md` | Reusable form patterns (simple + blocks-file) | When creating new forms quickly or standardizing across projects |
| `scripts/tally.py` | CLI implementation | When extending behavior, adding endpoints, or changing envelope semantics |
| `agents/openai.yaml` | Agent metadata for this skill | When tuning discovery/prompt defaults |
