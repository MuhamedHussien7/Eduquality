import html

import httpx

from app.core.config import get_settings


class InvitationEmailError(Exception):
    pass


def send_invitation_email(
    *,
    invitation_id: int,
    email: str,
    first_name: str,
    invitation_url: str,
) -> None:
    settings = get_settings()
    if not settings.resend_api_key or not settings.resend_from_email:
        raise InvitationEmailError("invitation_email_not_configured")

    safe_name = html.escape(first_name or "there")
    safe_url = html.escape(invitation_url, quote=True)
    payload = {
        "from": settings.resend_from_email,
        "to": [email],
        "subject": "Your EduQuality AI account invitation",
        "html": (
            f"<p>Hello {safe_name},</p>"
            "<p>You have been invited to create your EduQuality AI account.</p>"
            f'<p><a href="{safe_url}">Accept invitation</a></p>'
            f"<p>This link expires in {settings.invitation_ttl_hours} hours and can be used once.</p>"
            "<p>If you were not expecting this invitation, you can ignore this email.</p>"
        ),
        "text": (
            f"Hello {first_name or 'there'},\n\n"
            "You have been invited to create your EduQuality AI account.\n"
            f"Accept your invitation: {invitation_url}\n"
            f"This link expires in {settings.invitation_ttl_hours} hours and can be used once.\n"
            "If you were not expecting this invitation, you can ignore this email."
        ),
    }
    try:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
                "Idempotency-Key": f"eduquality-invitation/{invitation_id}",
            },
            json=payload,
            timeout=15.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise InvitationEmailError("invitation_email_delivery_failed") from exc
