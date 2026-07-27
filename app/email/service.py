import os

import httpx

RESEND_API_URL = "https://api.resend.com/emails"

RESEND_API_KEY = os.getenv("RESEND_API_KEY")
EMAIL_FROM = os.getenv("EMAIL_FROM", "ScholarSearch <noreply@scholarsearch.in>")
EMAIL_REPLY_TO = os.getenv("EMAIL_REPLY_TO")  
FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")


def _send_email(to: str, subject: str, html: str) -> None:
    if not RESEND_API_KEY:
        print(f"[dev] Email not sent (RESEND_API_KEY not set) -- to={to} subject={subject!r}\n{html}")
        return

    payload = {
        "from": EMAIL_FROM,
        "to": [to],
        "subject": subject,
        "html": html,
    }
    if EMAIL_REPLY_TO:
        payload["reply_to"] = EMAIL_REPLY_TO

    try:
        response = httpx.post(
            RESEND_API_URL,
            headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
            json=payload,
            timeout=10,
        )
        response.raise_for_status()
    except httpx.HTTPError as e:
        print(f"[error] Failed to send email to {to} via Resend: {e}")


def send_verification_email(to: str, token: str) -> None:
    link = f"{FRONTEND_BASE_URL}/verify-email?token={token}"
    _send_email(
        to=to,
        subject="Verify your ScholarSearch email",
        html=f"""
            <p>Welcome to ScholarSearch.</p>
            <p><a href="{link}">Verify your email</a> to finish setting up your account.</p>
            <p>Or paste this link into your browser: {link}</p>
            <p style="color:#888;font-size:12px">This link expires in 24 hours.</p>
        """,
    )


def send_password_reset_email(to: str, token: str) -> None:
    link = f"{FRONTEND_BASE_URL}/reset-password?token={token}"
    _send_email(
        to=to,
        subject="Reset your ScholarSearch password",
        html=f"""
            <p>We received a request to reset your ScholarSearch password.</p>
            <p><a href="{link}">Reset your password</a>.</p>
            <p>Or paste this link into your browser: {link}</p>
            <p style="color:#888;font-size:12px">
                This link expires in 60 minutes. If you didn't request this, you can ignore this email.
            </p>
        """,
    )
