"""Manage curated companies and review career sources under M2 authorization."""

from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from hiristai_database.job_models import Company, Job, JobSource
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..discovery.career_registry import (
    CareerValidation,
    ats_board,
    eligible_company_source,
    https_host,
    normalize_domain,
    validate_career_source,
)
from ..discovery.normalization import normalize_text_key
from ..providers.ats_snapshots import valid_board_token
from ..providers.generic_config import GENERIC_PROVIDER, GenericConfig
from ..providers.registry import get_company_provider
from .admin_routes import Admin, OperatorAuditRoute
from .company_schemas import CompanyEdit, CompanyVerification, CompanyView

router = APIRouter(prefix="/admin/companies", route_class=OperatorAuditRoute)


def _source(db, company_id):
    return db.scalar(select(JobSource).where(
        JobSource.company_id == company_id, JobSource.source_kind == "company_career",
    ))


def _company(db, company_id, *, lock=False):
    statement = select(Company).where(Company.id == company_id)
    company = db.scalar(statement.with_for_update() if lock else statement)
    if company is None:
        raise HTTPException(404, "Company not found.")
    return company


def _view(company, source=None):
    return CompanyView(
        id=company.id, name=company.name, normalized_name=company.normalized_name,
        domain=company.domain, careers_url=company.careers_url, region=company.region,
        registry_domain_configured=bool(company.registry_domain_key),
        sectors=company.sectors, accepts_india_applicants=company.accepts_india_applicants,
        relocation_available=company.relocation_available, enabled=company.enabled, notes=company.notes,
        career_source_status=company.career_source_status, career_validation=company.career_validation,
        source_id=source.id if source else None,
        provider_type=source.provider_type if source else None,
        board_token_or_url=source.board_token_or_url if source else None,
        source_enabled=source.enabled if source else False,
        configuration_version=source.configuration_version if source else None,
        source_eligible=eligible_company_source(company, source) if source else False,
        india_technical_only=bool(source and (source.config or {}).get("india_technical_only") is True),
        metadata_only=(company.career_validation or {}).get("metadata_only") is True,
    )


def _invalidate(company, source, reason):
    company.career_source_status = "pending_adapter"
    company.career_validation = {"state": "pending", "reason": reason}
    if source:
        source.enabled = False
        source.validation_state = "pending"
        source.official_domain_evidence = None
        source.permission_metadata = None


def _snapshot(company):
    return (company.domain, company.careers_url, company.enabled, company.career_validation, company.name, company.region)


def _board_hint(payload, source, previous):
    if payload.clear_source:
        return None
    if not ({"provider_type", "board_token_or_url"} & payload.model_fields_set):
        return previous
    provider = payload.provider_type
    token = (payload.board_token_or_url or "").strip()
    if not token and not provider:
        return None
    if provider == GENERIC_PROVIDER:
        if not https_host(token):
            raise HTTPException(422, "Generic career sources require an HTTPS career-page URL.")
        return {"provider": provider, "token": token}
    parsed = ats_board(token)
    if parsed and parsed[0] == provider:
        token = parsed[1]
    if not provider or not valid_board_token(provider, token):
        raise HTTPException(422, "Supply a supported ATS provider and its board token or URL.")
    if not previous and source and (source.provider_type, source.board_token_or_url) == (provider, token):
        return None
    return {"provider": provider, "token": token}


@router.get("", response_model=list[CompanyView])
def list_companies(request: Request, admin: Admin, q: str = Query("", max_length=255),
                   limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0)):
    with request.app.state.sessions.begin() as db:
        statement = select(Company, JobSource).outerjoin(JobSource, (
            (JobSource.company_id == Company.id) & (JobSource.source_kind == "company_career")
        ))
        if q.strip():
            statement = statement.where(Company.name.icontains(q.strip(), autoescape=True))
        rows = db.execute(statement.order_by(Company.normalized_name).offset(offset).limit(limit))
        return [_view(company, source) for company, source in rows]


def _save(request, payload, company_id=None):
    changes = payload.model_dump(exclude_unset=True, exclude={
        "provider_type", "board_token_or_url", "source_enabled", "clear_source", "metadata_only",
    })
    if "name" in changes or company_id is None:
        name = (payload.name or "").strip()
        key = normalize_text_key(name)
        if not key:
            raise HTTPException(422, "Company name is required.")
        changes.update(name=name, normalized_name=key)
    if "domain" in changes:
        try:
            domain = normalize_domain(payload.domain) if payload.domain else None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        changes.update(domain=domain, registry_domain_key=domain)
    if payload.careers_url and not https_host(payload.careers_url):
        raise HTTPException(422, "Careers URL must use HTTPS without credentials.")
    if "sectors" in changes:
        changes["sectors"] = list(dict.fromkeys(sector.strip() for sector in payload.sectors if sector.strip()))
        if any(len(sector) > 80 for sector in changes["sectors"]):
            raise HTTPException(422, "Sector labels are limited to 80 characters.")
    try:
        with request.app.state.sessions.begin() as db:
            company = _company(db, company_id, lock=True) if company_id else Company(accepts_india_applicants=False)
            source = _source(db, company_id) if company_id else None
            domain = changes.get("registry_domain_key")
            if domain:
                historical = select(Company.id, Company.domain).where(
                    Company.registry_domain_key.is_(None), Company.domain.is_not(None),
                )
                for other_id, other_domain in db.execute(historical):
                    if other_id != company_id and _domain_key(other_domain) == domain:
                        raise HTTPException(409, "Employer domain already belongs to a company.")
            tracked = ("domain", "careers_url", "name", "region")
            previous_hint = (company.career_validation or {}).get("source_hint")
            hint = _board_hint(payload, source, previous_hint)
            previous_metadata_only = (company.career_validation or {}).get("metadata_only") is True
            metadata_only = previous_metadata_only if payload.metadata_only is None else payload.metadata_only
            if metadata_only != previous_metadata_only and (
                source is not None or (company_id and db.scalar(select(Job.id).where(Job.company_id == company_id).limit(1)))
            ):
                raise HTTPException(409, "Listing scope must be set before verifying a source or collecting jobs.")
            if (
                any(field in changes and getattr(company, field) != changes[field] for field in tracked)
                or payload.clear_source or hint != previous_hint or metadata_only != previous_metadata_only
            ):
                _invalidate(company, source, "company_configuration_changed")
                if hint:
                    company.career_validation = {**company.career_validation, "source_hint": hint}
                if metadata_only:
                    company.career_validation = {**company.career_validation, "metadata_only": True}
            for field, value in changes.items():
                setattr(company, field, value)
            if source and not company.enabled:
                source.enabled = False
            db.add(company)
            db.flush()
            if source and "source_enabled" in payload.model_fields_set:
                if payload.source_enabled and not eligible_company_source(company, source):
                    raise HTTPException(409, "Validate the career source before enabling collection.")
                source.enabled = payload.source_enabled
            request.state.job_search_target = str(company.id)
            return _view(company, source)
    except IntegrityError as exc:
        raise HTTPException(409, "A company with this name or domain already exists.") from exc


def _domain_key(value):
    try:
        return normalize_domain(value)
    except ValueError:
        return None


@router.post("", response_model=CompanyView, status_code=201)
def create_company(request: Request, payload: CompanyEdit, admin: Admin):
    return _save(request, payload)


@router.put("/{company_id}", response_model=CompanyView)
def edit_company(request: Request, company_id: UUID, payload: CompanyEdit, admin: Admin):
    request.state.job_search_target = str(company_id)
    return _save(request, payload, company_id)


@router.post("/{company_id}/enable", response_model=CompanyView)
def enable_company(request: Request, company_id: UUID, admin: Admin):
    request.state.job_search_target = str(company_id)
    return _save(request, CompanyEdit(enabled=True), company_id)


@router.post("/{company_id}/pause", response_model=CompanyView)
def pause_company(request: Request, company_id: UUID, admin: Admin):
    request.state.job_search_target = str(company_id)
    return _save(request, CompanyEdit(enabled=False), company_id)


def _board_conflicts(db, source, board):
    provider, token = board
    for other in db.scalars(select(JobSource).where(JobSource.provider_type == provider)):
        if source and other.id == source.id:
            continue
        existing = ats_board(other.board_token_or_url)
        other_token = existing[1] if existing else other.board_token_or_url.strip().rstrip("/").split("/")[-1]
        if other_token.casefold() == token.casefold():
            return True
    return False


def _evidence_url(url):
    if url is None:
        return None
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))[:1024]


def _verify_generic(candidate, raw_config, company_name):
    url = _evidence_url(candidate.url)
    try:
        extraction = GenericConfig.model_validate(raw_config)
    except ValidationError:
        return CareerValidation("quarantined", "invalid_generic_configuration", url), None
    config = {"company_name": company_name, "extraction": extraction.model_dump(mode="json")}
    fetched = get_company_provider(GENERIC_PROVIDER).fetch_company_jobs(url, config=config)
    if fetched.completeness != "complete":
        return CareerValidation(
            "quarantined", fetched.quarantine_reason or "generic_configuration_unproven", url,
        ), None
    strategy = next(item for item in extraction.strategies if item.kind == fetched.strategy)
    config["extraction"] = GenericConfig(strategies=[strategy]).model_dump(mode="json")
    return CareerValidation("validated", "official_generic_confirmed", url, (GENERIC_PROVIDER, url)), config


@router.post("/{company_id}/verify", response_model=CompanyView)
def verify_company(request: Request, company_id: UUID, payload: CompanyVerification, admin: Admin):
    request.state.job_search_target = str(company_id)
    sessions = request.app.state.sessions
    with sessions.begin() as db:
        company = _company(db, company_id)
        snapshot = _snapshot(company)
        domain, url = company.registry_domain_key, company.careers_url
        hint = (company.career_validation or {}).get("source_hint")
        metadata_only = (company.career_validation or {}).get("metadata_only") is True
    domain_reference = (payload.official_domain_reference or "").strip()
    permission_reference = (payload.permission_reference or "").strip()
    generic_config = None
    if not snapshot[2]:
        raise HTTPException(409, "Company is paused.")
    if not domain or not domain_reference or not permission_reference:
        result = CareerValidation("pending", "domain_or_permission_evidence_missing")
    else:
        result = validate_career_source(domain, url, ats_allowed=payload.ats_api_allowed)
        if hint and result.board and result.board != (hint["provider"], hint["token"]):
            result = CareerValidation("quarantined", "ats_board_hint_mismatch", result.url)
        if metadata_only and result.board and result.board[0] not in {"greenhouse", "lever"}:
            result = CareerValidation("pending", "metadata_only_provider_unsupported", result.url)
        if not metadata_only and result.reason == "generic_extraction_required" and payload.generic_extraction is not None and not hint:
            result, generic_config = _verify_generic(result, payload.generic_extraction, snapshot[4])

    try:
        with sessions.begin() as db:
            company = _company(db, company_id, lock=True)
            if _snapshot(company) != snapshot or company.registry_domain_key != domain:
                raise HTTPException(409, "Company changed during verification. Retry with the new configuration.")
            source = _source(db, company_id)
            expected = payload.expected_configuration_version
            if expected is not None and (source is None or source.configuration_version != expected):
                raise HTTPException(409, "Career source configuration version changed.")
            if result.board and result.board[0] != GENERIC_PROVIDER and _board_conflicts(db, source, result.board):
                result = CareerValidation("quarantined", "ats_board_already_registered", result.url)
            now = datetime.now(UTC).isoformat()
            evidence = {
                "domain": domain, "domain_reference": domain_reference, "observed_url": _evidence_url(result.url),
                "entered_url": _evidence_url(url),
                "actor": admin["sub"], "checked_at": now,
            }
            permission = {
                "reference": permission_reference, "ats_api_allowed": payload.ats_api_allowed,
                "generic_extraction_allowed": generic_config is not None,
                "ai_recovery_allowed": generic_config is not None and payload.ai_recovery_allowed,
                "actor": admin["sub"], "checked_at": now,
            }
            company.career_validation = {
                **evidence, "state": result.state, "reason": result.reason, "permission": permission,
            }
            if hint:
                company.career_validation["source_hint"] = hint
            if metadata_only:
                company.career_validation["metadata_only"] = True
            company.career_source_status = {"validated": "ready", "pending": "pending_adapter"}.get(result.state, result.state)
            request.state.job_search_outcome = result.reason
            if result.board:
                if source is None:
                    source = JobSource(name=f"career:{company.id}", company_id=company.id,
                                       source_kind="company_career", configuration_version=0)
                    db.add(source)
                config = generic_config or {"company_name": company.name}
                if result.board[0] != GENERIC_PROVIDER:
                    india_technical_only = payload.india_technical_only
                    if india_technical_only is None:
                        india_technical_only = (source.config or {}).get("india_technical_only") is True
                    if india_technical_only or metadata_only:
                        config["india_technical_only"] = True
                    if metadata_only:
                        config["metadata_only"] = True
                changed = (
                    source.validation_state != "validated"
                    or (source.provider_type, source.board_token_or_url) != result.board
                    or source.config != config
                    or any((source.official_domain_evidence or {}).get(k) != evidence[k]
                           for k in ("domain", "domain_reference", "observed_url"))
                    or any((source.permission_metadata or {}).get(k) != permission[k]
                           for k in ("reference", "ats_api_allowed", "generic_extraction_allowed")
                           if k != "generic_extraction_allowed" or generic_config is not None)
                    or bool((source.permission_metadata or {}).get("ai_recovery_allowed")) != permission["ai_recovery_allowed"]
                )
                source.provider_type, source.board_token_or_url = result.board
                source.region = company.region or "global"
                source.config = config
                if changed:
                    source.configuration_version += 1
                source.health_status = "healthy"
            if source:
                source.enabled = False
                source.validation_state = result.state
                source.official_domain_evidence = evidence
                source.permission_metadata = permission
            db.flush()
            return _view(company, source)
    except IntegrityError as exc:
        raise HTTPException(409, "Career source changed during verification. Retry the operation.") from exc
