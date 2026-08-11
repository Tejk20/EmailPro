"""
mail_service.py
---------------
Gmail SMTP sending for EmailPro.

Key safety feature: TEST_MODE (from .env). When TEST_MODE is "true" no real
email is ever sent - sends are simulated, logged and reported as successful.
This lets the whole application run (and be demoed) without Gmail credentials.

Real sending uses smtp.gmail.com on port 587 with STARTTLS.

Duplicate-send prevention: before each send the data/sent_log.csv is checked.
Recipients that were already contacted with status "sent" are skipped.
"""

import csv
import re
import smtplib
import time
from datetime import datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from pathlib import Path

from config import Config

# Column order used for the sent log CSV.
SENT_LOG_COLUMNS = ["email", "timestamp", "status", "message"]

PLACEHOLDER_RE = re.compile(r"{{\s*(\w+)\s*}}")


def render_template(template, data):
    """
    Replace {{placeholder}} tokens with recipient data.

    `data` is a dict of metadata (ownerName, businessName, ...).
    Unknown placeholders become an empty string instead of being left as {{...}}.
    """
    def _replace(match):
        key = match.group(1)
        return str(data.get(key, ""))
    return PLACEHOLDER_RE.sub(_replace, template)


def _load_sent_log():
    """Read all rows from data/sent_log.csv (empty list if missing)."""
    entries = []
    if Config.SENT_LOG_FILE.exists():
        with open(Config.SENT_LOG_FILE, "r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                entries.append(row)
    return entries


def _log_sent(email, status, message=""):
    """Append one row to data/sent_log.csv."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(Config.SENT_LOG_FILE, "a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SENT_LOG_COLUMNS)
        if fh.tell() == 0:
            writer.writeheader()
        writer.writerow({
            "email": email,
            "timestamp": timestamp,
            "status": status,
            "message": message,
        })


def was_contacted(email):
    """True when this address already has a successful send in the log."""
    email = email.strip().lower()
    for entry in _load_sent_log():
        if entry.get("email", "").strip().lower() == email and \
           entry.get("status") == "sent":
            return True
    return False


def _build_message(to_email, subject, html_body, attachment_path=None):
    """Build the full MIME email, optionally with the PDF catalog attached."""
    from_email = Config.GMAIL_EMAIL or "emailpro@localhost"

    message = MIMEMultipart("alternative")
    message["From"] = formataddr(("EmailPro", from_email))
    message["To"] = to_email
    message["Subject"] = subject
    message.attach(MIMEText(html_body, "html", "utf-8"))

    if attachment_path and Path(attachment_path).exists():
        with open(attachment_path, "rb") as fh:
            part = MIMEApplication(fh.read(), _subtype="pdf")
            part.add_header(
                "Content-Disposition",
                "attachment",
                filename="product-catalog.pdf",
            )
            message.attach(part)

    return message


def send_single_email(to_email, subject, html_body, attachment_path=None):
    """
    Send one email.

    Returns (ok: bool, message: str).
    - TEST_MODE=True  -> simulated send, always ok.
    - TEST_MODE=False -> real send through Gmail SMTP.
    """
    to_email = (to_email or "").strip()
    if not to_email:
        return False, "No recipient address provided."

    if Config.TEST_MODE:
        # Safety: simulate the send, never touch the network.
        return True, "Simulated send (TEST_MODE) - no real email sent."

    if not Config.GMAIL_EMAIL or not Config.GMAIL_APP_PASSWORD:
        return False, "Gmail credentials are not configured. See Settings."

    message = _build_message(to_email, subject, html_body, attachment_path)

    try:
        server = smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=15)
        server.ehlo()
        if Config.SMTP_USE_TLS:
            server.starttls()
            server.ehlo()
        server.login(Config.GMAIL_EMAIL, Config.GMAIL_APP_PASSWORD)
        server.send_message(message)
        server.quit()
        return True, "Sent"
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP authentication failed. Check GMAIL_EMAIL / GMAIL_APP_PASSWORD."
    except smtplib.SMTPRecipientsRefused:
        return False, "Recipient was refused by the mail server."
    except (smtplib.SMTPException, OSError) as exc:
        return False, f"SMTP error: {exc}"


def send_bulk_emails(recipients, subject, template, attachment_path=None, delay=1):
    """
    Send a campaign to many recipients.

    recipients: list of {"email": ..., "metadata": {...}}
    delay: seconds to wait between sends (respects the Settings page value).

    Duplicate-send prevention is applied here: recipients who were already
    contacted get status "skipped" and are not sent to again.

    Returns a list of result dicts:
      {"email", "status": "sent"|"failed"|"skipped", "message"}
    """
    results = []
    for recipient in recipients:
        email = recipient.get("email", "").strip()
        if not email:
            continue

        if was_contacted(email):
            results.append({
                "email": email,
                "status": "skipped",
                "message": "Already contacted (duplicate send prevention).",
            })
            continue

        body = render_template(template, recipient.get("metadata", {}))
        ok, message = send_single_email(email, subject, body, attachment_path)
        status = "sent" if ok else "failed"
        _log_sent(email, status, message)
        results.append({"email": email, "status": status, "message": message})

        if delay > 0 and status == "sent":
            time.sleep(delay)

    return results


def get_sent_log(limit=None):
    """Most recent sent log entries first (optionally limited)."""
    entries = _load_sent_log()
    entries.reverse()
    return entries[:limit] if limit else entries
