from contextlib import asynccontextmanager
from http import HTTPStatus
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from jwt import PyJWKClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.exceptions import HTTPException

from .modules.user.config import database_url, required, service_url
from .modules.user.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()
    app.state.jwks = PyJWKClient(service_url("INTERNAL_JWKS_URL"), timeout=3)
    app.state.issuer = required("INTERNAL_JWT_ISSUER")
    app.state.audience = required("INTERNAL_JWT_AUDIENCE")
    app.state.bucket = None
    app.state.storage = None
    engine = create_async_engine(
        database_url(), pool_pre_ping=True, hide_parameters=True
    )
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield
    finally:
        await engine.dispose()
        if app.state.storage is not None:
            app.state.storage.close()


app = FastAPI(title="HiristAI Core", lifespan=lifespan)
app.include_router(router)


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


@app.get("/health")
async def health(request: Request):
    async with request.app.state.sessions() as db:
        await db.execute(text("SELECT 1"))
    return {"status": "ok"}
