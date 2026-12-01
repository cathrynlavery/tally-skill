# Tally API Reference (Skill-Focused)

Checked 2026-12-01 against the [Tally changelog](https://developers.tally.so/api-reference/changelog.md) and [OpenAPI schema](https://api.tally.so/openapi.json). The version list, status rules, draft publishing, duplicate-uuid rejection and webhook update behavior below were confirmed against the live API on the same date.

## Base Configuration

- Base URL: `https://api.tally.so`
- Auth header: `Authorization: Bearer <token>`
- Version header: `tally-version: 2026-08-04`
- Response style: JSON
- Rate limit: 100 requests/minute, reported in `x-ratelimit-*` headers
- Retries: backoff with jitter for 408, 425, 429, 500, 502, 503, and 504 (up to four retries)

Accepted version headers: `2025-01-15`, `2025-02-01`, `2025-05-30`, `2026-02-09`, `2026-05-07`, `2026-06-02`, `2026-06-19`, `2026-06-23`, `2026-08-04`. `2026-02-05` is not accepted and returns 400. Entries after `2026-08-04` (v0.11 through v0.17) apply to every version.

## Auth Lookup Chain

1. `TALLY_API_KEY` environment variable
2. `<skill-dir>/.env` containing `TALLY_API_KEY=...` (existing env vars take precedence)
3. `op read "$TALLY_OP_REF"`, default `op://Development/Tally API/credential`

A key stops working with 401 when its creator leaves the organization it was created in. Create a replacement key in the organization you need. The API also answers 401 ("You are not authorized to perform this action") for permission errors on a valid key, such as an organization call on a user or invite the key cannot manage, so a 401 on one command is not proof the key is dead: run `tally health` first.

## Endpoint Map Used by `tally.py`

`tally` means `python3 <skill-dir>/scripts/tally.py`. Path IDs come from the named CLI flags. `--all` is a local pagination option, not an API parameter.

### User and discovery

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/users/me` | `tally health`, `tally me`; organization lookup when `--org-id` is omitted | No query parameters |

Bare `tally` returns the local command index and auth configuration without an API request.

### Forms

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/forms` | `tally form list` | Query: `page`, `limit`, `workspaceIds` array from `--workspace-id` |
| POST | `/forms` | `tally form create` | Body: `blocks` and metadata from `--blocks-file`; flags override `status`, `workspaceId`, `folderId`, `templateId`; status defaults to `DRAFT` |
| POST | `/forms` | `tally form create-simple` | Body: generated `blocks` from required `--name`/`--fields`, `status` (default `DRAFT`), optional `workspaceId`, `folderId` |
| GET | `/forms/{formId}` | `tally form get --id <id>` | Path: `formId` |
| PATCH | `/forms/{formId}` | `tally form update --id <id>` | Body: at least one of `name`, `status`, `blocks` via `--name`, `--status`, `--blocks-file`; file metadata is ignored |
| PATCH | `/forms/{formId}/blocks` | `tally form save-draft --id <id> --blocks-file <path>` | Body: `blocks`, plus `settings` if present in the file; saves draft without publishing |
| DELETE | `/forms/{formId}` | `tally form delete --id <id>` | Moves form to trash |
| GET | `/forms/{formId}/questions` | `tally form questions --id <id>` | Returns no questions for draft forms until published |

Statuses: `BLANK`, `DRAFT`, `PUBLISHED`. `DELETED` returns 400; use the delete command. Publishing with `form update --id <id> --status PUBLISHED` sends no blocks and publishes saved draft blocks. A never-published form with no blocks returns 400. `form update --status DRAFT` on a published form returns 200 but the form stays `PUBLISHED`; the API does not unpublish through this field.

Blocks files accept an array or an object containing `blocks`. Simplified blocks expand locally; raw blocks pass through. All block UUIDs must be unique, which the CLI checks before create, update, and save-draft requests. Payloads are schema-validated by the API from accepted version `2026-02-09` onward. The changelog labels the validation rollout `2026-02-05`, but that date is not an accepted header.

Current question-title examples use `payload.html`. The CLI's generated `safeHTMLSchema` remains accepted. A `UTILITY` field reference must have a valid duration payload; omitting its payload still means today.

Settings accept rich text objects with `html` and `mentions` for email and redirect fields. The CLI can forward `settings` through a create blocks-file object or save-draft; `form update` only forwards its blocks.

### Submissions

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/forms/{formId}/submissions` | `tally submission list --form-id <id>`, `tally submission export --form-id <id>` | Query: `page`, `limit`, `filter`, `startDate`, `endDate`, `afterId`; CLI flags use kebab case |
| GET | `/forms/{formId}/submissions/{submissionId}` | `tally submission get --form-id <id> --id <id>` | Path: `formId`, `submissionId` |
| DELETE | `/forms/{formId}/submissions/{submissionId}` | `tally submission delete --form-id <id> --id <id>` | Path: `formId`, `submissionId` |

Filters: `all`, `completed`, `partial`. Dates use ISO 8601. Export is local formatting of the list response, with `--format csv` (default) or `json` and optional `--output`. Submission objects retain `previewUrl`, `pdfUrl`, and `locale` in list/get and JSON export; flattened CSV contains question answers only.

### Webhooks

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/webhooks` | `tally webhook list`; also used by `tally webhook update` | Query: `formId`, `page`, `limit`; update first paginates all webhooks to find the current values |
| POST | `/webhooks` | `tally webhook create --form-id <id> --url <url>` | Body: `formId`, `url`, `eventTypes: ["FORM_RESPONSE"]`, optional `signingSecret` from `--signing-secret-env` |
| PATCH | `/webhooks/{webhookId}` | `tally webhook update --id <id>` | Body: preserved `url`, `eventTypes`, `isEnabled`, plus existing `signingSecret` and `httpHeaders` when non-null; overrides via `--url`, mutually exclusive `--enable`/`--disable`, optional `--signing-secret-env`; at least one change required |
| DELETE | `/webhooks/{webhookId}` | `tally webhook delete --id <id>` | Path: `webhookId` |
| GET | `/webhooks/{webhookId}/events` | `tally webhook events --id <id>` | Query: `page` |
| POST | `/webhooks/{webhookId}/events/{eventId}` | `tally webhook retry --id <id> --event-id <id>` | Path: `webhookId`, `eventId` |

PATCH clears `signingSecret` and `httpHeaders` when they are left out of the body, which is why `webhook update` sends the current values back. PATCH ignores `formId`; a webhook stays attached to its current form. Create another webhook for another form. List with `--form-id` returns 404 for a missing or inaccessible form.

### Workspaces

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/workspaces` | `tally workspace list` | Query: `page`; workspace objects include `folders` |
| GET | `/workspaces/{workspaceId}` | `tally workspace get --id <id>` | Path: `workspaceId`; response includes `folders` |
| POST | `/workspaces` | `tally workspace create --name <name>` | Body: `name`; Pro required |
| PATCH | `/workspaces/{workspaceId}` | `tally workspace update --id <id> --name <name>` | Body: `name` |
| DELETE | `/workspaces/{workspaceId}` | `tally workspace delete --id <id>` | Moves workspace and its forms to trash |

### Analytics

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/forms/{formId}/analytics/metrics` | `tally analytics metrics --form-id <id>` | Query: `period` |
| GET | `/forms/{formId}/analytics/visits` | `tally analytics visits --form-id <id>` | Query: `period` |
| GET | `/forms/{formId}/analytics/submissions` | `tally analytics submissions --form-id <id>` | Query: `period` |
| GET | `/forms/{formId}/analytics/dimensions` | `tally analytics dimensions --form-id <id>` | Query: `period` |
| GET | `/forms/{formId}/analytics/drop-off` | `tally analytics drop-off --form-id <id>` | Query: `period` |

`--period` accepts `today`, `yesterday`, `24h`, `7d`, `30d` (default), `3m`, `6m`, `12m`, `all`.

### Folders (Pro)

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/workspaces/{workspaceId}/folders` | `tally folder list --workspace-id <id>` | Path: `workspaceId` |
| POST | `/workspaces/{workspaceId}/folders` | `tally folder create --workspace-id <id> --name <name>` | Body: `name`, optional `parentId` via `--parent-id` |
| PATCH | `/workspaces/{workspaceId}/folders/{id}` | `tally folder update --workspace-id <id> --id <id>` | Body: `name`, destination `workspaceId` via `--to-workspace-id`, `parentId` via `--parent-id` or null via `--root`; parent flags are mutually exclusive; at least one change required |
| DELETE | `/workspaces/{workspaceId}/folders/{id}` | `tally folder delete --workspace-id <id> --id <id>` | Deletes folder subtree and trashes its forms |

### Organization users and invitations

| Method | Path | CLI command | Key parameters |
|---|---|---|---|
| GET | `/organizations/{organizationId}/users` | `tally org users` | Optional `--org-id` supplies path organization |
| DELETE | `/organizations/{organizationId}/users/{userId}` | `tally org remove-user --user-id <id>` | Optional `--org-id`; path `userId` |
| GET | `/organizations/{organizationId}/invites` | `tally org invites` | Optional `--org-id` |
| POST | `/organizations/{organizationId}/invites` | `tally org invite --email <email> --workspace-id <id>` | Optional `--org-id`; body `emails` and `workspaceIds` arrays from repeatable flags; sends invitation emails |
| DELETE | `/organizations/{organizationId}/invites/{inviteId}` | `tally org cancel-invite --id <id>` | Optional `--org-id`; path `inviteId` |

All organization commands use `GET /users/me` to resolve `organizationId` when `--org-id` is absent.

## Pagination

- Forms, workspaces, webhooks, webhook events, and submissions support `--page`/`--all`. Only forms, webhooks, and submissions expose `--limit`.
- `--all` follows pagination with a 200-page safety cap. A full page alone does not prove completeness; check pagination metadata before aggregating.
- Submissions list/export support cursor pagination with `--after-id`. With `--all --after-id`, the cursor takes precedence over `--page`.

## Export Semantics in this Skill

- CSV headers come from question titles.
- CSV cells use `formattedAnswer`.
- Duplicate question titles are disambiguated as `title`, `title_2`, `title_3`, ...
- Formula injection guard prefixes dangerous headers/cells with `'`.

## Webhook Secret Handling

- Input: only via `--signing-secret-env <ENV_NAME>`.
- Output: `signingSecret` and `httpHeaders` values are redacted, including in delivery events.

## Changes since March 2026

- **2026-05-07:** Submission list/get include `previewUrl` and `pdfUrl`; JSON export preserves them.
- **2026-06-02:** Email and redirect settings accept rich text with `html` and `mentions`.
- **2026-06-19:** Added the five form analytics endpoints.
- **2026-06-23:** Added workspace folder endpoints (Pro); workspace list/get include `folders`.
- **2026-08-04:** `DELETED` form status returns 400. Use `form delete` to move forms to trash.
- **2026-10-26 (v0.11):** Keys return 401 after their creator leaves the key's organization.
- **2026-10-26 (v0.12):** Webhook PATCH ignores `formId` and cannot move a webhook between forms.
- **2026-10-27 (v0.13):** Submission list/get include `locale`, or null when unknown; JSON export preserves it.
- **2026-10-27 (v0.14):** Publishing without `blocks` publishes saved draft blocks. A never-published form with no blocks returns 400.
- **2026-11-16 (v0.15):** Invalid `UTILITY` field-reference duration payloads return 400.
- **2026-11-20 (v0.16):** Repeated block UUIDs return 400; the CLI also rejects them locally.
- **2026-11-23 (v0.17):** Webhook list accepts a `formId` filter.

Also covered in this CLI update: save-draft, webhook PATCH, and workspace create/update/delete (creation requires Pro). The changelog does not date the workspace write endpoints. Earlier baseline changes: organization user/invite endpoints arrived on **2025-05-30**; block schema validation applies from accepted version **2026-02-09** onward.

## Not covered

- `GET /forms/{formId}/blocks`: returns 401 for API keys; no CLI read-blocks action.
- `PATCH /forms/{formId}/questions/{questionId}`: returns 401 for API keys; no CLI question-update action.
- `GET /users/me?timezone=...`: changes the user's stored timezone; `me` and `health` omit the parameter.
- Webhook create `httpHeaders` and `externalSubscriber`: intentionally not exposed as CLI flags.
