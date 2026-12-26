"""Outgoing email: password reset links and donation receipts.

Sent through Resend when RESEND_API_KEY is set, otherwise over SMTP (Gmail / Google
Workspace, Zoho, Outlook, Brevo…). Sending a receipt never blocks or fails a payment:
it runs in the background and the outcome is stored on the donation.
"""
import asyncio
import base64
import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Any, Dict, List, Optional, Set

import httpx

from app.core.config import settings
from app.db.collections import Collections
from app.db.mongodb import get_database
from app.models.base import utc_now
from app.services import receipts

logger = logging.getLogger(__name__)

# Keeps background send tasks alive until they finish
_pending: Set["asyncio.Task[None]"] = set()


RESEND_URL = "https://api.resend.com/emails"


def _uses_resend() -> bool:
    return bool(settings.RESEND_API_KEY and settings.RESEND_FROM)


def is_configured() -> bool:
    return _uses_resend() or bool(settings.SMTP_HOST and settings.SMTP_FROM)


def _from_address() -> str:
    return settings.RESEND_FROM if _uses_resend() else settings.SMTP_FROM


def _send(message: EmailMessage) -> None:
    if _uses_resend():
        _send_resend(message)
    else:
        _send_smtp(message)


def _send_resend(message: EmailMessage) -> None:
    payload: Dict[str, Any] = {
        "from": message["From"],
        "to": [message["To"]],
        "subject": message["Subject"],
        "text": message.get_body(("plain",)).get_content(),
        "html": message.get_body(("html",)).get_content(),
    }
    if message["Bcc"]:
        payload["bcc"] = [e.strip() for e in message["Bcc"].split(",")]
    if message["Reply-To"]:
        payload["reply_to"] = message["Reply-To"]
    attachments = [
        {"filename": part.get_filename(), "content": base64.b64encode(part.get_content()).decode()} for part in message.iter_attachments()
    ]
    if attachments:
        payload["attachments"] = attachments
    res = httpx.post(RESEND_URL, json=payload, headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"}, timeout=30)
    if res.status_code >= 400:
        raise RuntimeError(f"Resend returned {res.status_code}: {res.text[:200]}")


def _send_smtp(message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if settings.SMTP_PORT == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=context, timeout=30)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30)
        server.starttls(context=context)
    with server:
        if settings.SMTP_USERNAME:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(message)


def _receipt_message(donation: Dict[str, Any]) -> EmailMessage:
    amount = f"Rs. {receipts.format_inr(donation['amount'])}"
    receipt_no = donation["receipt_no"]

    message = EmailMessage()
    message["Subject"] = f"Your donation receipt {receipt_no} - {settings.APP_NAME}"
    message["From"] = _from_address()
    message["To"] = donation["email"]
    copies: List[str] = [e.strip() for e in settings.DONATION_RECEIPT_BCC.split(",") if e.strip()]
    if copies:
        message["Bcc"] = ", ".join(copies)
    if settings.SMTP_REPLY_TO:
        message["Reply-To"] = settings.SMTP_REPLY_TO

    message.set_content(
        f"Dear {donation['donor_name']},\n\n"
        f"Thank you for your donation of {amount} to {settings.APP_NAME}, run by {receipts.FOUNDATION_NAME}.\n"
        "It will go towards meals for students from drought-hit farming families who are studying in Pune and PCMC.\n\n"
        f"Receipt number: {receipt_no}\n"
        f"Payment ID: {donation.get('reference') or '-'}\n\n"
        "Your receipt is attached to this email as a PDF.\n\n"
        f"With gratitude,\n{receipts.FOUNDATION_NAME}\n"
    )
    message.add_alternative(
        f"""<div style="font-family:Arial,sans-serif;color:#1e293b;max-width:560px">
  <h2 style="color:#a3074a;margin-bottom:4px">Thank you, {_html(donation['donor_name'])}!</h2>
  <p>We have received your donation of <strong>{amount}</strong> to {_html(settings.APP_NAME)},
  run by {receipts.FOUNDATION_NAME}. It will go towards meals for students from drought-hit
  farming families who are studying in Pune and PCMC.</p>
  <table style="border-collapse:collapse;margin:16px 0">
    <tr><td style="padding:4px 16px 4px 0;color:#64748b">Receipt number</td><td><strong>{receipt_no}</strong></td></tr>
    <tr><td style="padding:4px 16px 4px 0;color:#64748b">Payment ID</td><td>{_html(donation.get('reference') or '-')}</td></tr>
  </table>
  <p>Your receipt is attached to this email as a PDF.</p>
  <p style="margin-top:24px">With gratitude,<br>{receipts.FOUNDATION_NAME}</p>
</div>""",
        subtype="html",
    )
    message.add_attachment(
        receipts.render_receipt(donation),
        maintype="application",
        subtype="pdf",
        filename=f"receipt-{receipt_no.replace('/', '-')}.pdf",
    )
    return message


def _html(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_PASSWORD_RESET = {
    "en": {
        "subject": "Reset your {app} password",
        "hello": "Dear {name},",
        "body": "We received a request to reset the password of your {app} account. Use this link to choose a new password:",
        "button": "Reset password",
        "note": "The link works once and is valid for {minutes} minutes. If you did not ask for this, ignore this email and your password will stay the same.",
    },
    "hi": {
        "subject": "अपना {app} पासवर्ड रीसेट करें",
        "hello": "प्रिय {name},",
        "body": "हमें आपके {app} खाते का पासवर्ड रीसेट करने का अनुरोध मिला है। नया पासवर्ड चुनने के लिए इस लिंक का उपयोग करें:",
        "button": "पासवर्ड रीसेट करें",
        "note": "यह लिंक केवल एक बार काम करता है और {minutes} मिनट तक मान्य है। यदि आपने यह अनुरोध नहीं किया है, तो इस ईमेल को अनदेखा करें; आपका पासवर्ड वही रहेगा।",
    },
    "mr": {
        "subject": "तुमचा {app} पासवर्ड रीसेट करा",
        "hello": "प्रिय {name},",
        "body": "तुमच्या {app} खात्याचा पासवर्ड रीसेट करण्याची विनंती आम्हाला मिळाली आहे. नवीन पासवर्ड निवडण्यासाठी ही लिंक वापरा:",
        "button": "पासवर्ड रीसेट करा",
        "note": "ही लिंक एकदाच वापरता येते आणि {minutes} मिनिटांसाठी वैध आहे. तुम्ही ही विनंती केली नसेल, तर या ईमेलकडे दुर्लक्ष करा; तुमचा पासवर्ड तोच राहील.",
    },
}


async def send_password_reset(user: Dict[str, Any], link: str, minutes: int) -> None:
    """Emails the reset link in the user's language. Raises if it cannot be sent."""
    template = _PASSWORD_RESET.get(user.get("preferred_language") or "", _PASSWORD_RESET["en"])
    text = {key: value.format(app=settings.APP_NAME, name=user["name"], minutes=minutes) for key, value in template.items()}

    message = EmailMessage()
    message["Subject"] = text["subject"]
    message["From"] = _from_address()
    message["To"] = user["email"]
    if settings.SMTP_REPLY_TO:
        message["Reply-To"] = settings.SMTP_REPLY_TO
    message.set_content(f"{text['hello']}\n\n{text['body']}\n\n{link}\n\n{text['note']}\n\n{settings.APP_NAME}\n")
    message.add_alternative(
        f"""<div style="font-family:Arial,sans-serif;color:#1e293b;max-width:560px">
  <p>{_html(text['hello'])}</p>
  <p>{_html(text['body'])}</p>
  <p style="margin:24px 0"><a href="{link}" style="background:#a3074a;color:#ffffff;padding:12px 24px;border-radius:8px;text-decoration:none">{text['button']}</a></p>
  <p style="color:#64748b;font-size:13px;word-break:break-all">{link}</p>
  <p style="color:#64748b;font-size:13px">{_html(text['note'])}</p>
  <p>{_html(settings.APP_NAME)}</p>
</div>""",
        subtype="html",
    )
    await asyncio.to_thread(_send, message)


async def email_receipt(donation: Dict[str, Any]) -> Optional[str]:
    """Emails the receipt PDF to the donor and records the outcome. Returns an error, if any."""
    if not donation.get("email"):
        return "no email address"
    if not is_configured():
        logger.warning("Email is not configured: receipt %s was not emailed.", donation["receipt_no"])
        outcome: Dict[str, Any] = {"receipt_email.status": "not_configured"}
        error: Optional[str] = "not configured"
    else:
        try:
            await asyncio.to_thread(_send, _receipt_message(donation))
            outcome, error = {"receipt_email.status": "sent", "receipt_email.sent_at": utc_now()}, None
            logger.info("Emailed receipt %s", donation["receipt_no"])
        except Exception as exc:  # network, login or recipient errors
            logger.error("Could not email receipt %s: %s", donation["receipt_no"], exc)
            outcome, error = {"receipt_email.status": "failed", "receipt_email.error": str(exc)[:300]}, str(exc)
    await get_database()[Collections.DONATIONS].update_one({"_id": donation["_id"]}, {"$set": outcome})
    return error


def email_receipt_in_background(donation: Dict[str, Any]) -> None:
    task = asyncio.create_task(email_receipt(donation))
    _pending.add(task)
    task.add_done_callback(_pending.discard)
