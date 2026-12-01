# Candidate authentication and profile setup

Clerk hosts login and signup. Next.js renders setup and the dashboard. Express verifies the Clerk session and signs a short-lived internal token. The FastAPI user module verifies that token and selects the candidate by its subject.

## Configure development

1. Use the development instance of Clerk application `app_3MVmWVvx42ZSCMKOx1WOkVLhX4b`. Enable the desired signup methods in its Account Portal and allow the web return URL (locally, `http://localhost:3000/dashboard`). Get the Account Portal origin and both development API keys from that instance.
2. Use `apps/web/.env.example` as the template for `apps/web/.env.local`. Use the same web hostname for the app origin, return URL, and authorized party. Set the gateway URL before building the web app.
3. Add missing values from `apps/api-gateway/.env.example` to the gateway environment. Include `users` in `CORE_SERVICE_NAMES`, point `CORE_API_URL` at FastAPI on port 4001 and configure the Clerk keys and authorized web origin. Retain the existing internal signing key, issuer, audience and key ID.
4. Use `apps/api/.env.example` for `apps/api/.env`. Set the Neon development branch's `DATABASE_URL`, the gateway JWKS endpoint, issuer and audience. Create a private résumé bucket, set `RESUME_BUCKET`, and supply branch-scoped S3 credentials and endpoint from the Neon Console. The API needs permission to write, inspect and delete objects. [Neon storage credentials](https://neon.com/docs/storage/authentication)
5. In the Clerk Dashboard's Webhooks section, add the public gateway's HTTPS URL ending in `/webhooks/clerk`. Subscribe to `user.created`, `user.updated` and `user.deleted`. Store its signing secret in the gateway's `CLERK_WEBHOOK_SIGNING_SECRET`. For local deliveries use a development tunnel to the gateway. Keep the Core receiver private.

## Run locally

The API can serve authenticated profile reads and preference changes before résumé storage is configured. Upload requests return HTTP 503 until the bucket and S3 settings are supplied. After updating the API environment, restart it to load those settings. Saved preferences allow dashboard access. After the API confirms the selected upload ID as the current résumé, the web app opens the dashboard. If an upload fails, the form displays the error and keeps the selected file and upload ID for retry.

From `apps/api`, run the following against the intended development database. The selector loop supports asynchronous psycopg connections on Windows.

```sh
uv sync --locked
uv run alembic upgrade head
uv run uvicorn src.main:app --host 127.0.0.1 --port 4001 --loop asyncio:SelectorEventLoop
```

From the repository root, install the npm workspace dependencies and run `npm run build --workspace @hiristai/auth`. Start `npm run gateway:dev` and `npm run dev --workspace web` in separate terminals.

## Test the backend independently

From `apps/api`, run `uv run pytest`. Set `PGBIN` to the folder containing PostgreSQL's `initdb` and `pg_ctl` if they are outside PATH. Tests create a temporary PostgreSQL cluster, apply the migration, and exercise the API using signed fixtures and simulated S3 storage. From the repository root run `npm run gateway:test`.

To test live, send a current development Clerk session token as a Bearer token to the gateway using a private HTTP client environment.

| Request | Contract |
| --- | --- |
| `GET /api/v1/users/profile` | Returns preferences, active résumé ID and filename, and the completion flag. A new candidate receives `complete: false`. |
| `POST /api/v1/users/profile` | Saves or edits preferences using the JSON below. |
| `POST /api/v1/users/profile/resume` | Send raw PDF or DOCX bytes with the file's MIME type, a UUID in `X-Upload-Id`, and a URL-encoded filename in `X-File-Name`. For replacements, include the current résumé ID in `X-Previous-Resume`. Use the same ID and file when retrying. |

```json
{
  "target_roles": ["Software Engineer"],
  "experience": "Fresher / first job",
  "arrangements": ["Remote", "Hybrid"],
  "remote_country": "India",
  "cities": ["Pune"],
  "open_to_relocation": false
}
```

Both upload paths accept up to 5,242,880 bytes. The API validates the format, writes a private object, checks its stored length, then commits the active reference in PostgreSQL. A stale replacement returns 409 and the candidate can refresh. If a replacement fails, the previous file remains current.

Run `uv run python -m src.modules.user.cleanup` periodically from `apps/api` with the API's configuration. It deletes superseded and abandoned files older than one hour. The command can be retried after a storage failure.

## Live acceptance

Sign up with a fresh development account and save preferences. Interrupt an upload and check that the form shows the error and retains the file. Retry and check that the dashboard shows the saved filename. Sign in on a second device to verify that saved preferences allow dashboard access even if a résumé is still missing. Edit preferences, replace the résumé, and confirm an invalid replacement preserves the active file. Sign out and visit the dashboard directly. In Clerk's delivery history, replay a supported event and confirm the profile remains intact.
