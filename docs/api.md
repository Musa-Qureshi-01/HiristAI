# API Gateway Contract

The API Gateway is the only public backend entry point for HiristAI. It is an Express reverse proxy located in `apps/api-gateway`. It forwards requests to internal HTTP services without exposing their addresses to clients.

## Implementation structure

The gateway follows a layered SOLID design inside the existing `apps/api-gateway/src` folder:

```text
server → app → routes → proxy
             └→ middleware
config → all layers
errors → middleware, routes, proxy
```

- `config` validates server-side configuration once at startup.
- `errors` defines stable error codes and the public error envelope.
- `middleware` owns request context, security, method policy, and rate limiting.
- `proxy` owns service resolution, cached proxy handlers, header policies, and upstream failure mapping.
- `routes` registers health/readiness and versioned service routes only.
- `app.ts` composes the HTTP application; `server.ts` owns startup and graceful shutdown.

Proxy middleware is created once per configured service and reused for subsequent requests. On `SIGTERM` or `SIGINT`, the gateway stops accepting new connections, drains existing connections for up to ten seconds, then closes remaining sockets.

## Temporary development plan

1. Validate all gateway configuration at startup.
2. Build the Express middleware pipeline for request IDs, logging, security headers, CORS, and IP rate limits.
3. Expose the gateway liveness endpoint and token-protected core-readiness endpoint.
4. Resolve `/api/v1/<service-name>/*` dynamically from configuration.
5. Route configured core-module names to the core API and configured AI names to their respective AI upstreams.
6. Strip the public service prefix while streaming the suffix path, query string, request body, and safe headers unchanged.
7. Convert gateway-owned unknown-route, method, rate-limit, unavailable-service, and timeout conditions to one error format.
8. Test proxy behavior against temporary local core and AI upstreams.
9. Keep authentication, database access, domain logic, and actual module implementations out of the gateway.

## Decisions and assumptions

- The gateway is an Express application in the existing `apps/api-gateway` folder; it is not a new service repository or a new directory structure.
- The gateway is an HTTP proxy even though HiristAI is a modular monolith. This keeps public clients separate from private core and AI addresses.
- Module names are configured through `CORE_SERVICE_NAMES`, so future modules can be added without changing routing source code.
- AI names are declared separately through `AI_SERVICE_NAMES`. A declared name with no `AI_SERVICE_URLS` entry returns `503 AI_SERVICE_UNAVAILABLE` rather than falling through to the core API.
- Request body parsers are intentionally not mounted before proxy routes, so request bodies remain streamable to upstream services.
- The gateway is designed for the existing 100-user private-beta target and uses an in-memory limiter initially. Move the limiter to Redis before running more than one gateway process.
- The gateway uses layered SOLID modules rather than a single server file. Each layer has one responsibility and depends only on explicit inputs.

## Public routes

```text
GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS /api/v1/<service-name>/*
GET /health
GET /ready
```

`<service-name>` is configuration-driven. Names in `CORE_SERVICE_NAMES` proxy to `CORE_API_URL`. Names in `AI_SERVICE_NAMES` proxy to the matching entry in `AI_SERVICE_URLS`.

The gateway removes `/api/v1/<service-name>` while forwarding. For example:

```text
Public:   /api/v1/candidate/profile?view=summary
Upstream: /profile?view=summary
```

Request bodies and query parameters are streamed unchanged. The gateway forwards only `Authorization`, `Accept`, `Content-Type`, `User-Agent`, the generated `X-Request-Id`, and safe custom `X-*` headers. It does not forward client-controlled host, content-length, forwarding, readiness-token, or hop-by-hop headers.

## Configuration

Copy `apps/api-gateway/.env.example` into the environment used to run the gateway. Configuration is validated during startup.

- `CORE_API_URL` is required and remains private.
- `CORE_SERVICE_NAMES` is a comma-separated list of names routed to the core API. Add a new modular-monolith service name here without changing gateway source.
- `AI_SERVICE_NAMES` declares public AI service names. A declared name with no URL is intentionally unavailable.
- `AI_SERVICE_URLS` is a JSON map, for example `{"resume-ai":"http://localhost:4010"}`.
- `CORS_ALLOWED_ORIGINS` is mandatory outside development. Development allows all origins.
- `READINESS_TOKEN` protects `/ready` through the `X-Readiness-Token` request header.

## Responses owned by the gateway

Gateway failures use one JSON envelope:

```json
{
  "error": {
    "code": "ROUTE_NOT_FOUND",
    "message": "The requested route does not exist.",
    "requestId": "f3e6a2e3-..."
  }
}
```

- `404 ROUTE_NOT_FOUND`: an unknown route or service name.
- `405 METHOD_NOT_ALLOWED`: a method other than `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, or `OPTIONS`; includes `Allow`.
- `429 RATE_LIMITED`: more than 50 requests per minute from one IP, except `/health`.
- `502 UPSTREAM_UNAVAILABLE`: a configured upstream cannot be reached.
- `503 AI_SERVICE_UNAVAILABLE`: a declared AI service does not have a configured URL.
- `503 CORE_API_UNAVAILABLE`: the core API failed the protected readiness probe.
- `504 UPSTREAM_TIMEOUT`: the core API exceeds 30 seconds or an AI API exceeds 60 seconds.

`/health` checks only the gateway process. `/ready` requires the readiness token and checks the configured core service's `/health` endpoint.

## Local commands

```bash
Copy-Item apps/api-gateway/.env.example apps/api-gateway/.env
npm run gateway:dev
npm run gateway:test
npm run gateway:check-types
```
