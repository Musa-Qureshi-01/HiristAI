"""Tenant-aware internal MCP tool implementations delegating to apps/api services."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session
from src.modules.analytics.application import analytics_service as ana_svc
from src.modules.calendar.application import calendar_service as cal_svc
from src.modules.calendar.schemas import (
    CareerEventCreateRequest,
    CareerEventPatchRequest,
)
from src.modules.followups.application import followup_service as fu_svc
from src.modules.followups.schemas import FollowupDraftGenerateRequest
from src.modules.integrations.application import integration_service as integ_svc
from src.modules.interviews.application import interview_service as iv_svc
from src.modules.job_alerts.application import alert_service as alert_svc
from src.modules.notifications.application import notification_service as notif_svc
from src.modules.response_intelligence.application import response_service as resp_svc
from src.modules.scheduling.application import reminder_service as rem_svc
from src.modules.tracking.application import tracking_service as track_svc


class RecruitmentMCPTools:
    """Authorized recruitment-only MCP tools bound to a specific candidate clerk_id."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def search_recruitment_emails(
        self, *, clerk_id: str, query: str = "", category: str | None = None, limit: int = 20
    ) -> dict:
        with self._session_factory() as db:
            res = resp_svc.list_messages(
                db, clerk_id, category=category, query=query or None, limit=min(limit, 50)
            )
            return res.model_dump(mode="json")

    def get_recruitment_message(self, *, clerk_id: str, message_id: str) -> dict:
        with self._session_factory() as db:
            res = resp_svc.get_message_detail(db, clerk_id, UUID(message_id))
            return res.model_dump(mode="json")

    def get_application_responses(self, *, clerk_id: str, application_id: str) -> dict:
        with self._session_factory() as db:
            res = resp_svc.list_responses(db, clerk_id, application_id=UUID(application_id))
            return res.model_dump(mode="json")

    def list_unresolved_responses(self, *, clerk_id: str, limit: int = 20) -> dict:
        with self._session_factory() as db:
            res = resp_svc.list_responses(db, clerk_id, needs_review=True, limit=min(limit, 50))
            return res.model_dump(mode="json")

    def get_integration_health(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            ov = integ_svc.list_integrations_overview(db, clerk_id)
            return {
                "connections": [
                    {
                        "id": str(c.id),
                        "provider": c.provider,
                        "account_email": c.account_email,
                        "status": c.status,
                        "health_status": c.health_status,
                        "last_synced_at": c.last_synced_at.isoformat() if c.last_synced_at else None,
                    }
                    for c in ov.connections
                ]
            }

    def list_tracked_applications(self, *, clerk_id: str, stage: str | None = None, limit: int = 30) -> dict:
        with self._session_factory() as db:
            return track_svc.list_tracked_applications(db, clerk_id, stage=stage, limit=min(limit, 50)).model_dump(mode="json")

    def get_application_outcome(self, *, clerk_id: str, tracking_id: str) -> dict:
        with self._session_factory() as db:
            det = track_svc.get_tracking_detail(db, clerk_id, UUID(tracking_id))
            return {"id": str(det.id), "outcome_stage": det.outcome_stage, "is_uncertain_submission": det.is_uncertain_submission}

    def get_application_timeline(self, *, clerk_id: str, tracking_id: str) -> dict:
        with self._session_factory() as db:
            det = track_svc.get_tracking_detail(db, clerk_id, UUID(tracking_id))
            return {"timeline": [t.model_dump(mode="json") for t in det.timeline]}

    def list_upcoming_interviews(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            return {"items": [i.model_dump(mode="json") for i in iv_svc.list_interviews(db, clerk_id)]}

    def list_pending_assessments(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            return {"items": [a.model_dump(mode="json") for a in iv_svc.list_assessments(db, clerk_id) if a.status in ("PENDING", "IN_PROGRESS")]}

    def list_career_events(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            return {"items": [e.model_dump(mode="json") for e in cal_svc.list_events(db, clerk_id)]}

    def get_calendar_connection_health(self, *, clerk_id: str) -> dict:
        return self.get_integration_health(clerk_id=clerk_id)

    def propose_calendar_event(self, *, clerk_id: str, title: str, starts_at: str, ends_at: str, timezone_name: str = "UTC") -> dict:
        from datetime import datetime

        with self._session_factory() as db:
            ev = cal_svc.create_event(
                db,
                clerk_id,
                CareerEventCreateRequest(
                    title=title,
                    starts_at=datetime.fromisoformat(starts_at),
                    ends_at=datetime.fromisoformat(ends_at),
                    original_timezone=timezone_name,
                    sync_policy="manual",  # Never auto-writes externally from MCP
                ),
            )
            return ev.model_dump(mode="json")

    def propose_event_reschedule(self, *, clerk_id: str, event_id: str, starts_at: str, ends_at: str) -> dict:
        from datetime import datetime

        with self._session_factory() as db:
            ev = cal_svc.update_event(
                db,
                clerk_id,
                UUID(event_id),
                CareerEventPatchRequest(
                    starts_at=datetime.fromisoformat(starts_at),
                    ends_at=datetime.fromisoformat(ends_at),
                ),
            )
            return ev.model_dump(mode="json")

    def list_unread_notifications(self, *, clerk_id: str, limit: int = 20) -> dict:
        with self._session_factory() as db:
            res = notif_svc.list_notifications(db, clerk_id, unread_only=True, limit=min(limit, 50))
            return res.model_dump(mode="json")

    def get_notification_summary(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            unread = notif_svc.get_unread_count(db, clerk_id)
            prefs = notif_svc.get_preferences(db, clerk_id)
            return {"unread_count": unread, "digest_frequency": prefs.digest_frequency}

    def list_job_alerts(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            return {"items": [a.model_dump(mode="json") for a in alert_svc.list_alerts(db, clerk_id)]}

    def get_job_alert_matches(self, *, clerk_id: str, alert_id: str) -> dict:
        with self._session_factory() as db:
            return {"items": [m.model_dump(mode="json") for m in alert_svc.list_alert_matches(db, clerk_id, UUID(alert_id))]}

    def list_followups_due(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            return {"items": [f.model_dump(mode="json") for f in fu_svc.list_followups(db, clerk_id, bucket="due")]}

    def get_followup_context(self, *, clerk_id: str, followup_id: str) -> dict:
        with self._session_factory() as db:
            return fu_svc.get_followup(db, clerk_id, UUID(followup_id)).model_dump(mode="json")

    def draft_application_followup(self, *, clerk_id: str, followup_id: str, extra_context: str = "") -> dict:
        with self._session_factory() as db:
            draft = fu_svc.generate_draft(
                db, clerk_id, UUID(followup_id), FollowupDraftGenerateRequest(extra_context=extra_context)
            )
            return {**draft.model_dump(mode="json"), "sent": False, "requires_manual_send": True}

    def list_upcoming_deadlines(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            ass = [a.model_dump(mode="json") for a in iv_svc.list_assessments(db, clerk_id) if a.status != "completed"]
            ivs = [i.model_dump(mode="json") for i in iv_svc.list_interviews(db, clerk_id) if i.status != "CANCELLED"]
            return {"assessments": ass, "interviews": ivs}

    def list_scheduled_reminders(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            return {"items": [r.model_dump(mode="json") for r in rem_svc.list_reminders(db, clerk_id)]}

    def propose_job_alert(
        self, *, clerk_id: str, name: str, target_titles: list[str] | None = None, frequency: str = "daily"
    ) -> dict:
        return {
            "requires_user_confirmation": True,
            "proposed_alert": {
                "name": name.strip(),
                "mode": "intelligent",
                "frequency": frequency if frequency in ("immediate", "daily", "weekly") else "daily",
                "target_titles": target_titles or [],
            },
        }

    def propose_reminder(self, *, clerk_id: str, title: str, due_at: str) -> dict:
        return {
            "requires_user_confirmation": True,
            "proposed_reminder": {"title": title.strip(), "due_at": due_at},
        }

    def get_career_overview(self, *, clerk_id: str, window: str = "30d") -> dict:
        with self._session_factory() as db:
            return ana_svc.get_analytics_overview(db, clerk_id, window=window).model_dump(mode="json")

    def get_application_analytics(
        self,
        *,
        clerk_id: str,
        window: str = "30d",
        source: str | None = None,
        employer: str | None = None,
        role: str | None = None,
        outcome_stage: str | None = None,
    ) -> dict:
        with self._session_factory() as db:
            return {
                "overview": ana_svc.get_analytics_overview(
                    db,
                    clerk_id,
                    window=window,
                    source=source,
                    employer=employer,
                    role=role,
                    outcome_stage=outcome_stage,
                ).model_dump(mode="json"),
                "funnel": ana_svc.get_application_funnel(db, clerk_id, window=window).model_dump(
                    mode="json"
                ),
            }

    def get_application_funnel(self, *, clerk_id: str, window: str = "30d") -> dict:
        with self._session_factory() as db:
            return ana_svc.get_application_funnel(db, clerk_id, window=window).model_dump(mode="json")

    def get_response_statistics(self, *, clerk_id: str, window: str = "30d") -> dict:
        with self._session_factory() as db:
            return ana_svc.get_response_statistics(db, clerk_id, window=window).model_dump(mode="json")

    def get_source_performance(self, *, clerk_id: str, window: str = "30d") -> dict:
        with self._session_factory() as db:
            return ana_svc.get_dimension_performance(
                db, clerk_id, dimension="source", window=window
            ).model_dump(mode="json")

    def get_resume_version_insights(self, *, clerk_id: str, window: str = "all") -> dict:
        with self._session_factory() as db:
            return ana_svc.get_resume_performance(db, clerk_id, window=window).model_dump(mode="json")

    def get_skill_gap_summary(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            return ana_svc.get_skill_insights(db, clerk_id).model_dump(mode="json")

    def get_career_activity(self, *, clerk_id: str, window: str = "30d") -> dict:
        with self._session_factory() as db:
            return ana_svc.get_application_activity(db, clerk_id, window=window).model_dump(mode="json")

    def get_career_insights(
        self, *, clerk_id: str, window: str = "30d", refresh: bool = False
    ) -> dict:
        with self._session_factory() as db:
            return ana_svc.get_career_insights(
                db, clerk_id, window=window, force_refresh=refresh
            ).model_dump(mode="json")

