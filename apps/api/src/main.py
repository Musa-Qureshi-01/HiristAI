import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from http import HTTPStatus
from threading import Lock
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from hiristai_database.engine import application_engine, make_sessions
from hiristai_database.readiness import DatabaseProbe
from jwt import PyJWKClient
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from .modules.analytics.router import dashboard_router
from .modules.analytics.router import router as analytics_router
from .modules.applications.router import router as applications_router
from .modules.calendar.router import router as calendar_router
from .modules.followups.router import router as followups_router
from .modules.integrations.router import router as integrations_router
from .modules.interviews.router import router as interviews_router
from .modules.job_alerts.router import router as job_alerts_router
from .modules.job_search.api import router as jobs_router
from .modules.matching.router import router as matching_router
from .modules.notifications.router import router as notifications_router
from .modules.response_intelligence.router import email_router, responses_router
from .modules.resumes.router import router as resumes_router
from .modules.scheduling.router import router as reminders_router
from .modules.tracking.router import router as tracking_router
from .modules.user.config import database_url, required, service_url
from .modules.user.routes import router

READINESS_DEADLINE = 4


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()
    app.state.jwks = PyJWKClient(service_url("INTERNAL_JWKS_URL"), timeout=3)
    app.state.issuer = required("INTERNAL_JWT_ISSUER")
    app.state.audience = required("INTERNAL_JWT_AUDIENCE")
    app.state.bucket = None
    app.state.storage = None
    app.state.storage_lock = Lock()
    url = database_url()
    probe = DatabaseProbe(url)
    engine = application_engine(url)
    executor = ThreadPoolExecutor(
        max_workers=1, thread_name_prefix="database-readiness"
    )
    app.state.sessions = make_sessions(engine)
    app.state.readiness = probe
    app.state.readiness_executor = executor
    app.state.readiness_job = None
    try:
        yield
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        await run_in_threadpool(probe.close)
        await run_in_threadpool(engine.dispose)
        if app.state.storage is not None:
            await run_in_threadpool(app.state.storage.close)


app = FastAPI(title="HiristAI Core", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready(request: Request):
    state = request.app.state
    if state.readiness_job is None or state.readiness_job.done():
        # Keep the worker's future until the connection closes, even if the client times out.
        state.readiness_job = state.readiness_executor.submit(state.readiness.check)
        result = asyncio.wrap_future(state.readiness_job)
        done, _ = await asyncio.wait({result}, timeout=READINESS_DEADLINE)
        if done and result.result():
            return {"status": "ok"}
    raise HTTPException(
        503, "The database is unavailable or its schema is out of date."
    )


app.include_router(router)
app.include_router(jobs_router)
app.include_router(matching_router)
app.include_router(applications_router)
app.include_router(integrations_router)
app.include_router(email_router)
app.include_router(responses_router)
app.include_router(tracking_router)
app.include_router(interviews_router)
app.include_router(calendar_router)
app.include_router(notifications_router)
app.include_router(job_alerts_router)
app.include_router(followups_router)
app.include_router(reminders_router)
app.include_router(analytics_router)
app.include_router(dashboard_router)
app.include_router(resumes_router)


def failure(request: Request, status: int, message: str, headers=None):
    codes = {
        401: "AUTHENTICATION_REQUIRED",
        403: "ACCESS_DENIED",
        404: "ROUTE_NOT_FOUND",
        409: "PROFILE_CONFLICT",
        413: "FILE_TOO_LARGE",
        415: "UNSUPPORTED_FILE_TYPE",
        422: "VALIDATION_FAILED",
        503: "SERVICE_UNAVAILABLE",
    }
    request_id = request.headers.get("x-request-id") or str(uuid4())
    return JSONResponse(
        {
            "error": {
                "code": codes.get(status, HTTPStatus(status).name),
                "message": message,
                "requestId": request_id,
            }
        },
        status_code=status,
        headers=headers,
    )


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return failure(request, exc.status_code, exc.detail, exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return failure(request, 422, "Check the request fields and required values.")


@app.exception_handler(SQLAlchemyError)
@app.exception_handler(BotoCoreError)
@app.exception_handler(ClientError)
async def unavailable(request, exc):
    return failure(
        request, 503, "Profile storage is temporarily unavailable. Please retry."
    )


@app.middleware("http")
async def private_response(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response
