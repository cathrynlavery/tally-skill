# tally-skill

Your AI agent shouldn't need a browser to create a form, pull survey results, or wire up a webhook. This CLI gives it 39 commands to manage [Tally](https://lttlmg.ht/tallyforms) forms programmatically: create multi-page surveys from the terminal, export submissions as safe CSV, and pipe form data into any pipeline.

**Zero dependencies.** Pure Python stdlib. One `git clone` to install. Structured JSON output every agent can parse.

## Install

### As a Claude Code skill

```bash
git clone https://github.com/cathrynlavery/tally-skill.git ~/.claude/skills/tally
```

### Standalone

```bash
git clone https://github.com/cathrynlavery/tally-skill.git
cd tally-skill
python3 scripts/tally.py health
```

## Authentication

Set your [Tally API key](https://lttlmg.ht/tallyforms) via environment variable (generate one at Settings > API keys):

```bash
export TALLY_API_KEY='tly-xxxx'
```

The CLI checks credentials in this order:

1. `TALLY_API_KEY` environment variable
2. `.env` in the skill directory, containing `TALLY_API_KEY=...` (existing environment variables take precedence)
3. `op read "$TALLY_OP_REF"`, defaulting to `op://Development/Tally API/credential`

An API key returns 401 when its creator leaves the organization it was created in. Create a replacement key in the organization you need.

### API version

The CLI sends `tally-version: 2026-08-04`, the newest accepted version checked on 2026-12-01. Later changelog entries (v0.11 through v0.17) apply to every version. See [the API reference](references/api_reference.md) for dated changes and coverage limits.

## Quick Start

```bash
# Verify credentials
python3 scripts/tally.py health

# List your forms
python3 scripts/tally.py form list

# Create a survey with text, multiple choice, and rating fields in one command
python3 scripts/tally.py form create-simple \
  --name "Customer Feedback" \
  --fields "Name=text,Email=email,How did you find us?=choice:Google/Twitter/Friend/Other,Rating=rating,Comments=textarea"

# Export submissions as CSV (formula-injection safe)
python3 scripts/tally.py submission export \
  --form-id <id> --format csv --output feedback.csv --all

# Set up a webhook to pipe new submissions somewhere
python3 scripts/tally.py webhook create \
  --form-id <id> --url https://example.com/webhook
```

## Create Forms from the Terminal

In examples, `tally` means `python3 scripts/tally.py` from the skill directory.

### One-liner (simple DSL)

```bash
tally form create-simple \
  --name "Event Registration" \
  --fields "Name=text,Email=email,Company=text,Dietary needs=dropdown:None/Vegetarian/Vegan/Gluten-free,Topics=checkbox:AI/Marketing/Product/Engineering"
```

Supported field types: `text`, `email`, `number`, `phone`, `date`, `time`, `url`, `textarea`, `file`, `rating`, `choice:a/b/c`, `dropdown:a/b/c`, `checkbox:a/b/c`

### Multi-page forms (simplified JSON)

For forms with page breaks, headings, and mixed field types, use a blocks file. UUIDs are auto-generated:

```json
{
  "status": "DRAFT",
  "blocks": [
    {"type": "FORM_TITLE", "title": "Job Application"},
    {"type": "text", "label": "Full Name", "required": true},
    {"type": "email", "label": "Email", "required": true},
    {"type": "PAGE_BREAK"},
    {"type": "HEADING", "text": "About You"},
    {"type": "choice", "label": "Department", "options": ["Engineering", "Marketing", "Design"]},
    {"type": "textarea", "label": "Why do you want to join?", "required": true},
    {"type": "PAGE_BREAK"},
    {"type": "dropdown", "label": "Experience", "options": ["0-1 years", "2-4", "5-9", "10+"]},
    {"type": "rating", "label": "How excited are you?"},
    {"type": "file", "label": "Upload resume"}
  ]
}
```

```bash
tally form create --blocks-file application.json
```

See [references/form_templates.md](references/form_templates.md) for more templates.

## Commands

Brackets mark optional flags. All commands and groups support `-h`/`--help`.

### Auth & Discovery

| Command | Description |
|---------|-------------|
| `tally` | Machine-parseable command index + auth status |
| `tally health` | Verify credentials and API connectivity |
| `tally me` | Current user info |

### Forms

| Command | Description |
|---------|-------------|
| `tally form list [--workspace-id <id>] [--limit <n>] [--page <n>] [--all]` | List forms |
| `tally form get --id <id>` | Get form details |
| `tally form create-simple --name <name> --fields <fields> [--workspace-id <id>] [--folder-id <id>] [--status <status>]` | Create form from DSL |
| `tally form create --blocks-file <path> [--workspace-id <id>] [--folder-id <id>] [--template-id <id>] [--status <status>]` | Create form from JSON (simplified or raw) |
| `tally form update --id <id> [--name <name>] [--status <status>] [--blocks-file <path>]` | Update at least one field |
| `tally form save-draft --id <id> --blocks-file <path>` | Save draft blocks and optional file `settings` without publishing |
| `tally form delete --id <id>` | Delete form (moves to trash) |
| `tally form questions --id <id>` | List form questions |

Valid statuses: `BLANK`, `DRAFT`, `PUBLISHED`. Creation defaults to `DRAFT` unless the file or flag sets a status. `form update --status PUBLISHED` publishes saved draft blocks without resending them. First publication requires blocks; draft forms return no questions until published. Use `form delete` to trash a form.

### Submissions

| Command | Description |
|---------|-------------|
| `tally submission list --form-id <id> [--filter <filter>] [--start-date <iso8601>] [--end-date <iso8601>] [--limit <n>] [--page <n>] [--after-id <id>] [--all]` | List submissions |
| `tally submission get --form-id <id> --id <id>` | Get single submission |
| `tally submission delete --form-id <id> --id <id>` | Delete submission |
| `tally submission export --form-id <id> [--filter <filter>] [--start-date <iso8601>] [--end-date <iso8601>] [--limit <n>] [--page <n>] [--after-id <id>] [--all] [--format <format>] [--output <path>]` | Export as CSV or JSON |

Filters: `all`, `completed`, `partial`. Export format: `csv` (default) or `json`. Without `--output`, content is returned in the JSON envelope. Submission list/get and JSON export preserve `previewUrl`, `pdfUrl`, and `locale`.

### Webhooks

| Command | Description |
|---------|-------------|
| `tally webhook create --form-id <id> --url <url> [--signing-secret-env <ENV_NAME>]` | Create a `FORM_RESPONSE` webhook |
| `tally webhook list [--form-id <id>] [--limit <n>] [--page <n>] [--all]` | List webhooks, optionally for one form |
| `tally webhook update --id <id> [--url <url>] [--enable] [--disable] [--signing-secret-env <ENV_NAME>]` | Update at least one field; `--enable` and `--disable` are mutually exclusive |
| `tally webhook delete --id <id>` | Delete webhook |
| `tally webhook events --id <id> [--page <n>] [--all]` | View delivery history |
| `tally webhook retry --id <id> --event-id <id>` | Retry failed delivery |

Updating a webhook cannot change its associated form. Create another webhook for another form.

### Workspaces

| Command | Description |
|---------|-------------|
| `tally workspace list [--page <n>] [--all]` | List workspaces |
| `tally workspace get --id <id>` | Get workspace details |
| `tally workspace create --name <name>` | Create workspace (Pro) |
| `tally workspace update --id <id> --name <name>` | Rename workspace |
| `tally workspace delete --id <id>` | Trash workspace and its forms |

### Analytics

| Command | Description |
|---------|-------------|
| `tally analytics metrics --form-id <id> [--period <period>]` | Aggregate metrics |
| `tally analytics visits --form-id <id> [--period <period>]` | Visits over time |
| `tally analytics submissions --form-id <id> [--period <period>]` | Completed and partial submissions over time |
| `tally analytics dimensions --form-id <id> [--period <period>]` | Visitor breakdowns |
| `tally analytics drop-off --form-id <id> [--period <period>]` | Per-question drop-off |

Periods: `today`, `yesterday`, `24h`, `7d`, `30d` (default), `3m`, `6m`, `12m`, `all`.

### Folders (Pro)

| Command | Description |
|---------|-------------|
| `tally folder list --workspace-id <id>` | List workspace folders |
| `tally folder create --workspace-id <id> --name <name> [--parent-id <id>]` | Create folder |
| `tally folder update --workspace-id <id> --id <id> [--name <name>] [--to-workspace-id <id>] [--parent-id <id>] [--root]` | Rename or move; requires at least one changed field |
| `tally folder delete --workspace-id <id> --id <id>` | Delete folder subtree and trash its forms |

`--parent-id` and `--root` are mutually exclusive; `--root` clears the parent.

### Organization

| Command | Description |
|---------|-------------|
| `tally org users [--org-id <id>]` | List organization users |
| `tally org invites [--org-id <id>]` | List pending invitations |
| `tally org remove-user --user-id <id> [--org-id <id>]` | Remove user |
| `tally org invite --email <email> --workspace-id <id> [--org-id <id>]` | Send invitation emails |
| `tally org cancel-invite --id <id> [--org-id <id>]` | Cancel invitation |

Without `--org-id`, commands look up `organizationId` via the current user. Repeat `--email` and `--workspace-id` to invite multiple people to multiple workspaces.

## Agent-First JSON Output

Commands return structured JSON with `next_actions` your agent can chain (`--help` prints usage):

```json
{
  "ok": true,
  "command": "tally form create-simple ...",
  "result": { "form": {"id": "abc123"}, "fieldCount": 5 },
  "next_actions": [
    { "command": "tally webhook create --form-id abc123 --url ...", "description": "Set up webhook" },
    { "command": "tally submission list --form-id abc123", "description": "Check for submissions" }
  ]
}
```

Errors include `http_status`, `retryable`, and `fix` guidance so agents can self-correct.

## Security

- API keys never printed in full (redacted to `tly-...xx`)
- CSV exports sanitize formula injection (`=`, `+`, `-`, `@`, tab, CR)
- Webhook `signingSecret` and `httpHeaders` values redacted from output
- Secrets passed via `--signing-secret-env` (env var name, not the value)
- File paths validated before read/write
- Rate limit: 100 requests/minute, reported in `x-ratelimit-*` headers
- Retry 408, 425, 429, and transient 5xx responses with exponential backoff + jitter
- Auto-pagination capped at 200 pages

## API Coverage

Wraps the [Tally REST API](https://developers.tally.so/api-reference/introduction) (version `2026-08-04`):

- Users: `GET /users/me`
- Forms: create, read, update, trash, save draft blocks, questions
- Submissions: list, get, delete, export (CSV/JSON)
- Webhooks: create, list, update, delete, events, retry
- Workspaces: list, get, create, update, delete
- Analytics: metrics, visits, submissions, dimensions, drop-off
- Folders (Pro): list, create, update, delete
- Organization: users, remove user, invites, invite, cancel invite

See [references/api_reference.md](references/api_reference.md) for the endpoint map and intentional omissions.

## Built by

[Cathryn Lavery](https://x.com/cathrynlavery), Founder of [BestSelf Co](https://bestself.co) ($55M+ bootstrapped). Sold to PE in 2022. Bought it back in 2024. Now becoming AI-native and documenting the journey at [LittleMight](https://littlemight.com).

## License

MIT
