"""Integration Hub service: OAuth PKCE, encrypted tokens, concurrency-safe refresh, sync, and outbox."""

from __future__ import annotations

import os
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from hirest_integrations import (
    CursorExpiredError,
    GoogleGmailAdapter,
    IntegrationAuthError,
    IntegrationProvider,
    MicrosoftOutlookAdapter,
    NormalizedMessage,
    TokenCipher,
    extract_safe_links,
    generate_pkce_pair,
    is_recruitment_relevant,
    sanitize_email_html,
)
from hiristai_database.application_models import Application, SubmissionReceipt
from hiristai_database.integration_models import (
    IntegrationConnection,
    IntegrationCredential,
    IntegrationSyncCursor,
    IntegrationSyncRun,
    OAuthState,
    RecruitmentMessage,
    ResponseApplicationLink,
    ResponseClassification,
)
from hiristai_database.job_models import Job, OutboxEvent
from hiristai_database.models import Profile
from sqlalchemy import select
from sqlalchemy.orm import Session
from src.modules.response_intelligence.domain.classifier import classify_recruitment_message
from src.modules.response_intelligence.domain.correlator import (
    ApplicationCandidate,
    correlate_response_to_application,
)

from ..schemas import (
    ConnectStartResponse,
    IntegrationCatalogItem,
    IntegrationConnectionView,
    IntegrationsOverviewResponse,
    SyncRunResponse,
)

_PROVIDER_ALIAS = {
    "google": "google_gmail",
    "google_gmail": "google_gmail",
    "google_calendar": "google_calendar",
    "microsoft": "microsoft_outlook",
    "microsoft_outlook": "microsoft_outlook",
    "microsoft_calendar": "microsoft_calendar",
}


def _require_profile(db: Session, clerk_id: str) -> Profile:
    p = db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))
    if p is None:
        raise HTTPException(404, "Candidate profile not found.")
    return p


def _normalize_provider(raw: str) -> str:
    key = _PROVIDER_ALIAS.get(raw.strip().lower())
    if not key:
        raise HTTPException(422, f"Unsupported integration provider '{raw}'.")
    return key


def _get_adapter(provider: str) -> IntegrationProvider:
    if provider == "google_gmail":
        return GoogleGmailAdapter()
    if provider == "google_calendar":
        return GoogleGmailAdapter(
            scopes=[
                "https://www.googleapis.com/auth/calendar.app.created",
                "https://www.googleapis.com/auth/userinfo.email",
            ],
            provider_name="google_calendar",  # type: ignore[arg-type]
        )
    if provider == "microsoft_outlook":
        return MicrosoftOutlookAdapter()
    if provider == "microsoft_calendar":
        return MicrosoftOutlookAdapter(
            scopes=["offline_access", "User.Read", "Calendars.ReadWrite"],
            provider_name="microsoft_calendar",  # type: ignore[arg-type]
        )
    raise HTTPException(422, f"Unsupported integration provider '{provider}'.")


def _default_redirect_uri(provider: str) -> str:
    if provider.startswith("google"):
        return os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:4000/api/v1/integrations/google/callback")
    return os.getenv("MICROSOFT_REDIRECT_URI", "http://localhost:4000/api/v1/integrations/microsoft/callback")


def _emit_outbox(db: Session, *, agg_type: str, agg_id: str, event_type: str, payload: dict, idem_key: str) -> None:
    if db.scalar(select(OutboxEvent.id).where(OutboxEvent.idempotency_key == idem_key)) is not None:
        return
    db.add(
        OutboxEvent(
            aggregate_type=agg_type,
            aggregate_id=agg_id,
            event_type=event_type,
            payload={"schema_version": "1.0", **payload},
            idempotency_key=idem_key,
        )
    )


def _to_view(c: IntegrationConnection) -> IntegrationConnectionView:
    return IntegrationConnectionView(
        id=c.id,
        provider=c.provider,
        account_email=c.account_email,
        scopes=list(c.scopes_json or []),
        status=c.status,
        health_status=c.health_status,
        last_synced_at=c.last_synced_at,
        last_error=c.last_error,
        created_at=c.created_at,
    )


def list_integrations_overview(db: Session, clerk_id: str) -> IntegrationsOverviewResponse:
    profile = _require_profile(db, clerk_id)
    conns = list(
        db.scalars(
            select(IntegrationConnection)
            .where(
                IntegrationConnection.profile_id == profile.id,
                IntegrationConnection.status != "disconnected",
            )
            .order_by(IntegrationConnection.created_at.desc())
        )
    )
    catalog = [
        IntegrationCatalogItem(
            provider="google_gmail",
            display_name="Gmail (Email Intelligence)",
            category="email",
            enabled=True,
            status_label="available",
        ),
        IntegrationCatalogItem(
            provider="microsoft_outlook",
            display_name="Microsoft Outlook (Email Intelligence)",
            category="email",
            enabled=True,
            status_label="available",
        ),
        IntegrationCatalogItem(
            provider="google_calendar",
            display_name="Google Calendar",
            category="calendar",
            enabled=True,
            status_label="available",
        ),
        IntegrationCatalogItem(
            provider="microsoft_calendar",
            display_name="Microsoft Calendar",
            category="calendar",
            enabled=True,
            status_label="available",
        ),
    ]
    mcp_status = {
        "enabled": True,
        "transport": "internal_stdio_or_inprocess",
        "tools": [
            "search_recruitment_emails",
            "get_recruitment_message",
            "get_application_responses",
            "list_unresolved_responses",
            "get_integration_health",
            "list_tracked_applications",
            "get_application_outcome",
            "get_application_timeline",
            "list_upcoming_interviews",
            "list_pending_assessments",
            "list_career_events",
            "get_calendar_connection_health",
            "propose_calendar_event",
            "propose_event_reschedule",
        ],
    }
    return IntegrationsOverviewResponse(
        catalog=catalog,
        connections=[_to_view(c) for c in conns],
        mcp_status=mcp_status,
    )


def start_oauth_connect(
    db: Session, clerk_id: str, provider_raw: str, *, redirect_uri: str | None = None
) -> ConnectStartResponse:
    profile = _require_profile(db, clerk_id)
    provider = _normalize_provider(provider_raw)
    adapter = _get_adapter(provider)
    verifier, challenge = generate_pkce_pair()
    state_token = secrets.token_urlsafe(32)
    cb_uri = redirect_uri or _default_redirect_uri(provider)

    try:
        auth_url = adapter.build_auth_url(state=state_token, code_challenge=challenge, redirect_uri=cb_uri)
    except IntegrationAuthError as exc:
        raise HTTPException(422, str(exc)) from None

    db.add(
        OAuthState(
            state_token=state_token,
            profile_id=profile.id,
            provider=provider,
            code_verifier=verifier,
            redirect_uri=cb_uri,
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )
    )
    db.flush()
    return ConnectStartResponse(provider=provider, auth_url=auth_url, state=state_token)


def complete_oauth_callback(
    db: Session,
    *,
    provider_raw: str,
    code: str,
    state_token: str,
    adapter_override: IntegrationProvider | None = None,
) -> IntegrationConnectionView:
    provider = _normalize_provider(provider_raw)
    st = db.scalar(select(OAuthState).where(OAuthState.state_token == state_token, OAuthState.provider == provider))
    if st is None:
        raise HTTPException(400, "Invalid OAuth state token.")
    if st.consumed_at is not None:
        raise HTTPException(409, "OAuth state token already consumed.")
    exp = st.expires_at if st.expires_at.tzinfo else st.expires_at.replace(tzinfo=UTC)
    if exp < datetime.now(UTC):
        raise HTTPException(400, "OAuth state token expired.")

    st.consumed_at = datetime.now(UTC)
    adapter = adapter_override or _get_adapter(provider)
    try:
        tokens = adapter.exchange_code(
            code=code, code_verifier=st.code_verifier, redirect_uri=st.redirect_uri
        )
    except IntegrationAuthError as exc:
        raise HTTPException(400, str(exc)) from None

    cipher = TokenCipher()
    conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.profile_id == st.profile_id,
            IntegrationConnection.provider == provider,
            IntegrationConnection.external_account_id == tokens.external_account_id,
        )
    )
    if conn is None:
        conn = IntegrationConnection(
            profile_id=st.profile_id,
            provider=provider,
            external_account_id=tokens.external_account_id,
            account_email=tokens.account_email,
            scopes_json=tokens.scopes,
            status="active",
            health_status="healthy",
        )
        db.add(conn)
        db.flush()
    else:
        conn.account_email = tokens.account_email
        conn.scopes_json = tokens.scopes
        conn.status = "active"
        conn.health_status = "healthy"
        conn.last_error = None

    cred = db.scalar(select(IntegrationCredential).where(IntegrationCredential.connection_id == conn.id))
    enc_access = cipher.encrypt(tokens.access_token)
    enc_refresh = cipher.encrypt(tokens.refresh_token) if tokens.refresh_token else None
    if cred is None:
        db.add(
            IntegrationCredential(
                connection_id=conn.id,
                encrypted_access_token=enc_access,
                encrypted_refresh_token=enc_refresh,
                token_expires_at=tokens.expires_at,
            )
        )
    else:
        cred.encrypted_access_token = enc_access
        if enc_refresh is not None:
            cred.encrypted_refresh_token = enc_refresh
        cred.token_expires_at = tokens.expires_at

    cursor = db.scalar(select(IntegrationSyncCursor).where(IntegrationSyncCursor.connection_id == conn.id))
    if cursor is None:
        db.add(
            IntegrationSyncCursor(
                connection_id=conn.id,
                cursor_type="history_id" if provider == "google_gmail" else "delta_link",
                cursor_value="",
                lookback_days=30,
            )
        )

    _emit_outbox(
        db,
        agg_type="integration",
        agg_id=str(conn.id),
        event_type="integration.connected",
        payload={"profile_id": str(conn.profile_id), "provider": provider, "connection_id": str(conn.id)},
        idem_key=f"integ:connected:{conn.id}:{int(datetime.now(UTC).timestamp())}",
    )
    db.flush()
    return _to_view(conn)


def get_connection(db: Session, clerk_id: str, connection_id: UUID) -> IntegrationConnectionView:
    profile = _require_profile(db, clerk_id)
    conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.profile_id == profile.id,
        )
    )
    if conn is None:
        raise HTTPException(404, "Integration connection not found.")
    return _to_view(conn)


def disconnect_connection(
    db: Session, clerk_id: str, connection_id: UUID, *, adapter_override: IntegrationProvider | None = None
) -> dict[str, str]:
    profile = _require_profile(db, clerk_id)
    conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.profile_id == profile.id,
        )
    )
    if conn is None:
        raise HTTPException(404, "Integration connection not found.")

    cred = db.scalar(select(IntegrationCredential).where(IntegrationCredential.connection_id == conn.id))
    if cred is not None:
        try:
            cipher = TokenCipher()
            tok = cipher.decrypt(cred.encrypted_refresh_token or cred.encrypted_access_token)
            adapter = adapter_override or _get_adapter(conn.provider)
            adapter.revoke_token(token=tok)
        except Exception:
            pass
        db.delete(cred)

    conn.status = "disconnected"
    conn.health_status = "disconnected"
    _emit_outbox(
        db,
        agg_type="integration",
        agg_id=str(conn.id),
        event_type="integration.disconnected",
        payload={"profile_id": str(profile.id), "provider": conn.provider, "connection_id": str(conn.id)},
        idem_key=f"integ:disconnected:{conn.id}:{uuid4()}",
    )
    db.flush()
    return {"status": "disconnected"}


def _ensure_valid_access_token(
    db: Session,
    *,
    conn: IntegrationConnection,
    adapter: IntegrationProvider,
) -> str:
    cred = db.scalar(
        select(IntegrationCredential)
        .where(IntegrationCredential.connection_id == conn.id)
        .with_for_update()
    )
    if cred is None:
        raise IntegrationAuthError("Missing credentials for integration connection.")

    cipher = TokenCipher()
    exp = cred.token_expires_at
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)

    if exp is not None and exp <= (datetime.now(UTC) + timedelta(minutes=2)):
        if not cred.encrypted_refresh_token:
            raise IntegrationAuthError("Access token expired and no refresh token available.")
        refresh_tok = cipher.decrypt(cred.encrypted_refresh_token)
        refreshed = adapter.refresh_access_token(refresh_token=refresh_tok)
        cred.encrypted_access_token = cipher.encrypt(refreshed.access_token)
        if refreshed.refresh_token:
            cred.encrypted_refresh_token = cipher.encrypt(refreshed.refresh_token)
        cred.token_expires_at = refreshed.expires_at
        db.flush()
        return refreshed.access_token

    return cipher.decrypt(cred.encrypted_access_token)


def ingest_normalized_messages(
    db: Session,
    *,
    conn: IntegrationConnection,
    messages: list[NormalizedMessage],
) -> tuple[int, int]:
    """Normalize, filter, deduplicate, classify, correlate, and emit OutboxEvents."""
    app_rows = list(
        db.scalars(select(Application).where(Application.profile_id == conn.profile_id))
    )
    known_domains: set[str] = set()
    candidates: list[ApplicationCandidate] = []
    for app in app_rows:
        job = db.get(Job, app.job_id)
        receipt = db.scalar(select(SubmissionReceipt).where(SubmissionReceipt.application_id == app.id))
        candidates.append(
            ApplicationCandidate(
                application_id=app.id,
                company_name=job.company_name if job else "",
                job_title=job.title if job else "",
                destination_url=app.destination_url,
                confirmation_text=receipt.confirmation_text if receipt else "",
                confirmation_url=receipt.confirmation_url if receipt else "",
                external_job_id=getattr(job, "external_id", "") if job else "",
            )
        )

    ingested = 0
    classified = 0
    for msg in messages:
        if not is_recruitment_relevant(msg, known_domains):
            continue
        existing = db.scalar(
            select(RecruitmentMessage).where(
                RecruitmentMessage.connection_id == conn.id,
                RecruitmentMessage.provider_message_id == msg.provider_message_id,
            )
        )
        if existing is not None:
            continue

        safe_html = sanitize_email_html(msg.raw_html)
        safe_links = extract_safe_links(msg.raw_html, msg.body_text)
        rec = RecruitmentMessage(
            profile_id=conn.profile_id,
            connection_id=conn.id,
            provider_message_id=msg.provider_message_id,
            thread_id=msg.thread_id,
            sender_email=msg.sender_email,
            sender_name=msg.sender_name,
            sender_domain=msg.sender_domain,
            subject=msg.subject,
            snippet=msg.snippet,
            sanitized_html=safe_html,
            body_text=msg.body_text[:12_000],
            extracted_links_json=safe_links,
            source_web_url=msg.source_web_url,
            received_at=msg.received_at,
        )
        db.add(rec)
        db.flush()
        ingested += 1

        _emit_outbox(
            db,
            agg_type="recruitment_message",
            agg_id=str(rec.id),
            event_type="recruitment.message_ingested",
            payload={"profile_id": str(conn.profile_id), "message_id": str(rec.id), "connection_id": str(conn.id)},
            idem_key=f"msg:ingested:{conn.id}:{msg.provider_message_id}",
        )

        extracted = classify_recruitment_message(msg)
        corr = correlate_response_to_application(
            employer_name=extracted.employer_name,
            job_title=extracted.job_title,
            requisition_id=extracted.requisition_id,
            confirmation_id=extracted.confirmation_id,
            sender_domain=msg.sender_domain,
            candidates=candidates,
        )
        needs_review = extracted.needs_review or corr.needs_review
        cls_row = ResponseClassification(
            message_id=rec.id,
            profile_id=conn.profile_id,
            category=extracted.category,
            classifier_version=extracted.classifier_version,
            classification_source=extracted.classification_source,
            employer_name=extracted.employer_name,
            job_title=extracted.job_title,
            requisition_id=extracted.requisition_id,
            confirmation_id=extracted.confirmation_id,
            deadline_at=extracted.deadline_at,
            interview_at=extracted.interview_at,
            interview_timezone=extracted.interview_timezone,
            meeting_url=extracted.meeting_url,
            requested_action=extracted.requested_action,
            evidence_refs_json=extracted.evidence_refs,
            confidence=extracted.confidence,
            needs_review=needs_review,
        )
        db.add(cls_row)
        db.flush()
        classified += 1

        _emit_outbox(
            db,
            agg_type="response_classification",
            agg_id=str(cls_row.id),
            event_type="recruitment.response_classified",
            payload={"profile_id": str(conn.profile_id), "classification_id": str(cls_row.id), "category": cls_row.category},
            idem_key=f"resp:classified:{cls_row.id}",
        )

        if corr.application_id is not None:
            db.add(
                ResponseApplicationLink(
                    classification_id=cls_row.id,
                    application_id=corr.application_id,
                    profile_id=conn.profile_id,
                    link_source="deterministic",
                    confidence=corr.confidence,
                    is_active=True,
                    notes=corr.reason,
                )
            )
            _emit_outbox(
                db,
                agg_type="response_classification",
                agg_id=str(cls_row.id),
                event_type="recruitment.response_linked",
                payload={"profile_id": str(conn.profile_id), "classification_id": str(cls_row.id), "application_id": str(corr.application_id)},
                idem_key=f"resp:linked:{cls_row.id}:{corr.application_id}",
            )
        elif needs_review:
            _emit_outbox(
                db,
                agg_type="response_classification",
                agg_id=str(cls_row.id),
                event_type="recruitment.response_needs_review",
                payload={"profile_id": str(conn.profile_id), "classification_id": str(cls_row.id), "reason": corr.reason},
                idem_key=f"resp:review:{cls_row.id}",
            )

    db.flush()
    return ingested, classified


def sync_connection(
    db: Session,
    clerk_id: str,
    connection_id: UUID,
    *,
    adapter_override: IntegrationProvider | None = None,
) -> SyncRunResponse:
    profile = _require_profile(db, clerk_id)
    conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.profile_id == profile.id,
        )
    )
    if conn is None:
        raise HTTPException(404, "Integration connection not found.")
    if conn.status == "disconnected":
        raise HTTPException(409, "Cannot sync a disconnected integration.")

    run = IntegrationSyncRun(connection_id=conn.id, status="running")
    db.add(run)
    db.flush()

    adapter = adapter_override or _get_adapter(conn.provider)
    cursor = db.scalar(select(IntegrationSyncCursor).where(IntegrationSyncCursor.connection_id == conn.id))

    try:
        access_tok = _ensure_valid_access_token(db, conn=conn, adapter=adapter)
        if conn.provider in ("google_calendar", "microsoft_calendar"):
            conn.last_synced_at = datetime.now(UTC)
            conn.health_status = "healthy"
            conn.last_error = None
            run.status = "completed"
            run.messages_fetched = 0
            run.messages_ingested = 0
            run.responses_classified = 0
            run.completed_at = datetime.now(UTC)
            db.flush()
            return SyncRunResponse(
                id=run.id,
                connection_id=conn.id,
                status=run.status,
                messages_fetched=0,
                messages_ingested=0,
                responses_classified=0,
            )
        try:
            batch = adapter.sync_messages(
                access_token=access_tok,
                cursor_value=(cursor.cursor_value if cursor and cursor.cursor_value else None),
                lookback_days=cursor.lookback_days if cursor else 30,
                max_messages=50,
            )
        except CursorExpiredError:
            batch = adapter.sync_messages(
                access_token=access_tok,
                cursor_value=None,
                lookback_days=cursor.lookback_days if cursor else 30,
                max_messages=50,
            )

        ingested, classified = ingest_normalized_messages(db, conn=conn, messages=batch.messages)
        if cursor is not None and batch.next_cursor_value:
            cursor.cursor_type = batch.next_cursor_type
            cursor.cursor_value = batch.next_cursor_value

        conn.last_synced_at = datetime.now(UTC)
        conn.health_status = "healthy"
        conn.last_error = None
        run.status = "completed"
        run.messages_fetched = len(batch.messages)
        run.messages_ingested = ingested
        run.responses_classified = classified
        run.completed_at = datetime.now(UTC)
        db.flush()
    except IntegrationAuthError as exc:
        conn.status = "reauth_required"
        conn.health_status = "reauth_required"
        conn.last_error = str(exc)
        run.status = "failed"
        run.error_message = str(exc)
        run.completed_at = datetime.now(UTC)
        _emit_outbox(
            db,
            agg_type="integration",
            agg_id=str(conn.id),
            event_type="integration.reauthorization_required",
            payload={"profile_id": str(profile.id), "connection_id": str(conn.id), "provider": conn.provider},
            idem_key=f"integ:reauth:{conn.id}:{run.id}",
        )
        db.flush()

    return SyncRunResponse(
        run_id=run.id,
        connection_id=conn.id,
        status=run.status,
        messages_fetched=run.messages_fetched,
        messages_ingested=run.messages_ingested,
        responses_classified=run.responses_classified,
        error_message=run.error_message,
    )
