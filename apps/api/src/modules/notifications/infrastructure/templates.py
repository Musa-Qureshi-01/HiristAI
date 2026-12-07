"""XSS-safe HTML email templates styled with HiristAI ivory/burgundy/yellow tokens."""

from __future__ import annotations

import html


def render_notification_email(
    *,
    title: str,
    message: str,
    action_url: str = "",
    app_origin: str = "http://localhost:3000",
) -> tuple[str, str]:
    safe_title = html.escape(title)
    safe_msg = html.escape(message)
    full_link = ""
    if action_url and action_url.startswith("/") and not action_url.startswith("//"):
        full_link = f"{app_origin.rstrip('/')}{action_url}"
    safe_link = html.escape(full_link)

    cta_html = (
        f'<p style="margin-top:20px;"><a href="{safe_link}" '
        f'style="background:#6B1D2F;color:#FAF7F0;padding:10px 18px;'
        f'border-radius:8px;text-decoration:none;font-weight:600;">Open in HiristAI</a></p>'
        if safe_link
        else ""
    )
    html_body = (
        '<div style="background:#FAF7F0;padding:28px;font-family:Plus Jakarta Sans,Arial,sans-serif;color:#231815;">'
        '<div style="max-width:580px;margin:0 auto;background:#FFFFFF;border:1px solid #E5DFD3;border-radius:14px;padding:24px;">'
        '<div style="font-size:12px;font-weight:700;letter-spacing:0.12em;color:#6B1D2F;text-transform:uppercase;">HiristAI</div>'
        f'<h1 style="font-size:20px;margin:10px 0 12px;color:#231815;">{safe_title}</h1>'
        f'<p style="font-size:14px;line-height:1.6;color:#4A3F3B;">{safe_msg}</p>'
        f"{cta_html}"
        '<hr style="border:none;border-top:1px solid #EFEAE0;margin:24px 0 12px;" />'
        '<p style="font-size:12px;color:#7A6F6B;">Manage delivery preferences in Settings &rarr; Notifications.</p>'
        "</div></div>"
    )
    text_body = f"{title}\n\n{message}" + (f"\n\nOpen: {full_link}" if full_link else "")
    return html_body, text_body


def render_digest_email(
    *,
    frequency: str,
    summary: dict,
    app_origin: str = "http://localhost:3000",
) -> tuple[str, str]:
    label = "Daily" if frequency == "daily" else "Weekly"
    sections = [
        ("New Job Alert Matches", int(summary.get("job_alert_matches", 0))),
        ("Employer Responses", int(summary.get("employer_responses", 0))),
        ("Upcoming Interviews", int(summary.get("upcoming_interviews", 0))),
        ("Pending Assessments", int(summary.get("pending_assessments", 0))),
        ("Follow-ups Due", int(summary.get("followups_due", 0))),
    ]
    rows_html = "".join(
        f'<tr><td style="padding:8px 0;border-bottom:1px solid #EFEAE0;font-size:14px;">{html.escape(k)}</td>'
        f'<td style="padding:8px 0;border-bottom:1px solid #EFEAE0;font-weight:700;text-align:right;color:#6B1D2F;">{v}</td></tr>'
        for k, v in sections
    )
    safe_origin = html.escape(app_origin.rstrip("/"))
    html_body = (
        '<div style="background:#FAF7F0;padding:28px;font-family:Plus Jakarta Sans,Arial,sans-serif;color:#231815;">'
        '<div style="max-width:580px;margin:0 auto;background:#FFFFFF;border:1px solid #E5DFD3;border-radius:14px;padding:24px;">'
        f'<div style="font-size:12px;font-weight:700;letter-spacing:0.12em;color:#6B1D2F;text-transform:uppercase;">HiristAI {label} Digest</div>'
        '<h1 style="font-size:20px;margin:10px 0 16px;">Your Career Activity Summary</h1>'
        f'<table style="width:100%;border-collapse:collapse;">{rows_html}</table>'
        f'<p style="margin-top:20px;"><a href="{safe_origin}/notifications" '
        'style="background:#6B1D2F;color:#FAF7F0;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:600;">Review Notification Center</a></p>'
        "</div></div>"
    )
    text_body = f"HiristAI {label} Digest\n\n" + "\n".join(f"- {k}: {v}" for k, v in sections)
    return html_body, text_body
