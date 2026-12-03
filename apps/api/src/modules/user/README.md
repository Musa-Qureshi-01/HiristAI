# Candidate authentication and profile setup

Clerk hosts login and signup. Next.js renders setup and the dashboard. Express verifies the Clerk session and signs a short-lived internal token. The FastAPI user module verifies that token and selects the candidate by its subject.

## Configure development

1. Use the development instance of Clerk application `app_3MVmWVvx42ZSCMKOx1WOkVLhX4b`. Enable the desired signup methods in its Account Portal and allow the web return URL (locally, `http://localhost:3000/dashboard`). Get the Account Portal origin and both development API keys from that instance.
2. Use `apps/web/.env.example` as the template for `apps/web/.env.local`. Use the same web hostname for the app origin, return URL, and authorized party. Set the gateway URL before building the web app.
3. Add missing values from `apps/api-gateway/.env.example` to the gateway environment. Include `users` in `CORE_SERVICE_NAMES`, point `CORE_API_URL` at FastAPI on port 4001 and configure the Clerk keys and authorized web origin. Retain the existing internal signing key, issuer, audience and key ID.
4. Use `apps/api/.env.example` for `apps/api/.env`. Set the development branch's pooled database URL, the gateway JWKS endpoint, issuer and audience. Use the existing private résumé bucket and branch-scoped storage credentials. Follow the [database package setup](../../../../../packages/database/README.md).
5. In the Clerk Dashboard's Webhooks section, add the public gateway's HTTPS URL ending in `/webhooks/clerk`. Subscribe to `user.created`, `user.updated` and `user.deleted`. Store its signing secret in the gateway's `CLERK_WEBHOOK_SIGNING_SECRET`. For local deliveries use a development tunnel to the gateway. Keep the Core receiver private.

## Run locally

The API can serve authenticated profile reads and preference changes before résumé storage is configured. Upload requests return HTTP 503 until the bucket and S3 settings are supplied. After updating the API environment, restart it to load those settings. New signups enter profile setup. Direct login opens the dashboard, where candidates can also save preferences and upload a résumé. After a successful upload the dashboard shows the new résumé and its parsing status. If an upload fails, the form displays the error and keeps the selected file and upload ID for retry.

Apply the package-owned migration to the intended development database before starting Core. From `apps/api`, run the following.

```sh
uv sync --locked
uv run --locked uvicorn src.main:app --host 127.0.0.1 --port 4001
```

From the repository root, install the npm workspace dependencies and run `npm run build --workspace @hiristai/auth`. Start `npm run gateway:dev` and `npm run dev --workspace web` in separate terminals.

## Test the backend independently

From the repository root, run `npm run test:integration --workspace @hiristai/database` with Docker running. The suite starts disposable PostgreSQL, applies the migration and uses signed fixtures and simulated S3 storage. Set `PGBIN` to use an installed PostgreSQL test cluster. Run `npm run gateway:test` for the gateway suite.

To test live, send a current development Clerk session token as a Bearer token to the gateway using a private HTTP client environment.

| Request | Contract |
| --- | --- |
| `GET /api/v1/users/profile` | Returns preferences, the active résumé, and the completion flag. A new candidate receives `complete: false`. An active résumé includes `parsing: { status }`, or `parsing: null` for uploads from before rollout. |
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

Run `uv run --locked python -m src.modules.user.cleanup` hourly from `apps/api` with the API's configuration. It deletes non-current uploads created over one hour ago. Unfinished writes also get a one-hour grace period after their five-minute claim expires. Failed deletions retain their rows for the next run while the cleaner continues with other eligible uploads. The command reports removal and failure counts and exits nonzero on failure.

## Live acceptance

Sign up with a fresh development account and verify it opens setup. Sign out and log in directly to verify the dashboard opens even before setup is complete. Save preferences, interrupt an upload, and check the form retains the file. With the resume worker paused, upload a text PDF or DOCX and verify the dashboard shows Pending. Start the [worker and Beat](../../../../workers/README.md) and verify the status changes to Parsed. Replace the résumé and confirm an invalid replacement preserves the active file. Sign out and visit the dashboard to verify it requires authentication. In Clerk's delivery history, replay a supported event and confirm the profile remains intact.
