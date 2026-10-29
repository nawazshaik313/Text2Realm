"""Outgoing email. Without SMTP_HOST (local development) the message is printed to the API log instead."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import get_config

log = logging.getLogger("text2video.mail")


def send_email(to: str, subject: str, body: str) -> None:
    cfg = get_config()
    if not cfg.smtp_host:
        banner = "=" * 60
        print(
            f"\n{banner}\n[email, not sent: SMTP_HOST is empty]\nTo: {to}\nSubject: {subject}\n\n{body}\n{banner}\n",
            flush=True,
        )
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = cfg.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=20) as s:
            if cfg.smtp_starttls:
                s.starttls(context=ssl.create_default_context())
            if cfg.smtp_user:
                s.login(cfg.smtp_user, cfg.smtp_password)
            s.send_message(msg)
    except (OSError, smtplib.SMTPException):
        log.exception("Could not send email to %s", to)  # the reset request still answers "sent" (no account probing)
