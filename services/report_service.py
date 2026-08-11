"""
report_service.py
-----------------
Computes all statistics shown on the Dashboard and the Reports page.
Every number is derived from the actual data files - nothing is hardcoded.
"""

from config import Config

from services import csv_service, mail_service


def get_summary():
    """Overall statistics used by the dashboard and the reports page."""
    leads = csv_service.get_leads()

    valid = sum(1 for lead in leads if lead.get("status") == "valid")
    invalid = sum(1 for lead in leads if lead.get("status") == "invalid")
    pending = sum(1 for lead in leads if lead.get("status") == "pending")

    sent_log = mail_service.get_sent_log()
    sent = sum(1 for entry in sent_log if entry.get("status") == "sent")
    failed = sum(1 for entry in sent_log if entry.get("status") == "failed")
    skipped = sum(1 for entry in sent_log if entry.get("status") == "skipped")

    business = csv_service.get_recipients("business")
    individual = csv_service.get_recipients("individual")

    sent_total = sent + failed
    success_rate = round((sent / sent_total) * 100, 1) if sent_total else 0.0

    return {
        "total_leads": len(leads),
        "pending": pending,
        "valid": valid,
        "invalid": invalid,
        "business": len(business),
        "individual": len(individual),
        "sent": sent,
        "failed": failed,
        "skipped": skipped,
        "duplicates_removed": csv_service.get_duplicates_removed(),
        "success_rate": success_rate,
    }


def get_activity_log(limit=10):
    """Recent activity entries (timestamp, action, detail)."""
    entries = []
    if Config.ACTIVITY_LOG_FILE.exists():
        from services.csv_service import _load_records
        entries = _load_records(Config.ACTIVITY_LOG_FILE)
    entries.reverse()
    return entries[:limit]


def log_activity(action, detail=""):
    """Append one row to data/activity_log.csv."""
    from datetime import datetime
    from services.csv_service import _append_record

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _append_record(
        Config.ACTIVITY_LOG_FILE,
        {"timestamp": timestamp, "action": action, "detail": detail},
    )
