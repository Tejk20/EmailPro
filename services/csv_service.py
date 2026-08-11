"""
csv_service.py
--------------
Everything that touches CSV files and the "lead" dataset:

- Reading uploaded CSV files (and finding the email column)
- Appending imported leads to data/cleaned_emails.csv
- Removing duplicate email addresses
- Validating email syntax (status column)
- Saving classification results to business_emails.csv / individual_emails.csv
- Reading the lead list for the UI

Data model of data/cleaned_emails.csv
-------------------------------------
Columns: email, status, classification, then any extra metadata columns that
were found in the uploaded CSV (e.g. ownerName, businessName, whatsappNumber).

  - status:        pending | valid | invalid
  - classification: unclassified | business | individual
"""

import csv
import io
import json
from pathlib import Path

from config import Config

# Column names that may be used for the email address in uploaded CSVs.
EMAIL_COLUMN_ALIASES = ["email", "emailaddress", "e-mail", "email_address", "mail"]

# Metadata columns that are understood by the email templates.
KNOWN_META = ["ownerName", "businessName", "whatsappNumber", "unsubscribeUrl"]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _resolve_email_column(headers):
    """Return the actual header name that holds the email addresses."""
    lowered = {str(h).strip().lower(): str(h).strip() for h in headers if h}
    for alias in EMAIL_COLUMN_ALIASES:
        if alias in lowered:
            return lowered[alias]
    return None


def _dict_reader(text):
    """Create a csv.DictReader from a string of CSV data."""
    return csv.DictReader(io.StringIO(text))


def _load_records(path):
    """Load every row of a CSV file as a list of dicts. Empty if missing."""
    records = []
    if path.exists():
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            for row in _dict_reader(fh.read()):
                records.append(row)
    return records


def _save_records(path, records):
    """Write a list of dicts to a CSV file using the union of keys as header."""
    columns = []
    for record in records:
        for key in record:
            if key not in columns:
                columns.append(key)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)


def _append_record(path, record):
    """Append a single dict row to a CSV file, creating header if needed."""
    records = _load_records(path)
    records.append(record)
    _save_records(path, records)


# --------------------------------------------------------------------------- #
# Reading uploaded files
# --------------------------------------------------------------------------- #
def read_uploaded_csv(file_storage):
    """
    Parse an uploaded CSV file.

    Returns (filename, rows) where rows is a list of dicts with an "email" key.
    Raises ValueError when the file has no usable email column.
    """
    filename = file_storage.filename or "upload.csv"
    raw = file_storage.read()

    if not raw:
        raise ValueError("The uploaded file is empty.")

    # Try common encodings. utf-8-sig handles the BOM added by Excel exports.
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")

    reader = _dict_reader(text)
    headers = reader.fieldnames or []
    email_col = _resolve_email_column(headers)

    if email_col is None:
        raise ValueError(
            "No 'email' column found. Make sure the CSV has a column named "
            "'email' (or a similar variant) containing the addresses."
        )

    rows = []
    for row in reader:
        address = (row.get(email_col) or "").strip()
        if not address:
            continue  # skip rows without an email address
        metadata = {
            key: value.strip()
            for key, value in row.items()
            if key and key != email_col and value is not None and value.strip()
        }
        record = {"email": address, **metadata}
        rows.append(record)

    if not rows:
        raise ValueError("The CSV does not contain any email addresses.")

    return filename, rows


# --------------------------------------------------------------------------- #
# Lead list (data/cleaned_emails.csv)
# --------------------------------------------------------------------------- #
def get_leads():
    """Return all lead records from the cleaned CSV."""
    return _load_records(Config.CLEANED_FILE)


def append_imported_leads(rows):
    """
    Merge freshly uploaded rows into the lead list.

    Every row is imported (duplicates included) so the "Remove duplicates"
    step can clean the list afterwards. New rows start as "pending".
    Returns the number of records that were imported.
    """
    leads = _load_records(Config.CLEANED_FILE)
    seen_emails = {lead.get("email", "").lower() for lead in leads if lead.get("email")}

    imported = 0
    for row in rows:
        email = row.get("email", "").strip()
        if not email:
            continue
        key = email.lower()
        if key in seen_emails:
            # Still counted as imported; duplicates are removed later.
            leads.append({"email": email, "status": "pending", "classification": "unclassified"})
            imported += 1
            continue
        record = {"email": email, "status": "pending", "classification": "unclassified"}
        for meta in KNOWN_META:
            if row.get(meta):
                record[meta] = row[meta]
        leads.append(record)
        seen_emails.add(key)
        imported += 1

    _save_records(Config.CLEANED_FILE, leads)
    return imported


def remove_duplicates():
    """
    Keep only the first occurrence of each email address.
    Returns the number of duplicates that were removed.
    """
    leads = _load_records(Config.CLEANED_FILE)
    seen, unique = set(), []
    for lead in leads:
        key = lead.get("email", "").strip().lower()
        if not key:
            continue
        if key in seen:
            continue
        seen.add(key)
        unique.append(lead)

    removed = len(leads) - len(unique)
    if removed:
        _save_records(Config.CLEANED_FILE, unique)

        # Persist the running total so the dashboard can show it.
        stats = _load_stats()
        stats["duplicates_removed"] = stats.get("duplicates_removed", 0) + removed
        _save_stats(stats)
    return removed


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def mark_email_status(email, status):
    """Set the status (valid/invalid/pending) of a single lead."""
    leads = _load_records(Config.CLEANED_FILE)
    for lead in leads:
        if lead.get("email", "").strip().lower() == email.lower():
            lead["status"] = status
            break
    _save_records(Config.CLEANED_FILE, leads)


def get_unclassified_leads():
    """Return valid leads that have not been classified yet."""
    return [
        lead
        for lead in _load_records(Config.CLEANED_FILE)
        if lead.get("status") == "valid" and lead.get("classification") in ("", "unclassified")
    ]


# --------------------------------------------------------------------------- #
# Classification output
# --------------------------------------------------------------------------- #
def _save_classification_file(path, records):
    """Persist one classification file (email + metadata only, no internal cols)."""
    clean = []
    for record in records:
        row = {"email": record.get("email", "")}
        for meta in KNOWN_META:
            if record.get(meta):
                row[meta] = record[meta]
        clean.append(row)
    _save_records(path, clean)


def save_classification(classification_map):
    """
    Write classification results.

    classification_map maps email -> "BUSINESS" | "INDIVIDUAL".
    Updates the lead list and regenerates business/individual CSVs.
    Returns dict with counts.
    """
    leads = _load_records(Config.CLEANED_FILE)
    classified = {"business": [], "individual": []}

    for lead in leads:
        label = (classification_map.get(lead.get("email", "").lower()) or "").lower()
        if label == "business":
            lead["classification"] = "business"
            classified["business"].append(lead)
        elif label == "individual":
            lead["classification"] = "individual"
            classified["individual"].append(lead)

    _save_records(Config.CLEANED_FILE, leads)

    _save_classification_file(Config.BUSINESS_FILE, classified["business"])
    _save_classification_file(Config.INDIVIDUAL_FILE, classified["individual"])

    return {
        "business": len(classified["business"]),
        "individual": len(classified["individual"]),
        "total": len(classified["business"]) + len(classified["individual"]),
    }


# --------------------------------------------------------------------------- #
# Recipient selection for campaigns
# --------------------------------------------------------------------------- #
def get_recipients(group):
    """
    Build the recipient list for a campaign.

    group is one of "business", "individual", "all".
    Returns a list of {"email": ..., "metadata": {...}}.
    """
    records = []
    if group in ("business", "all"):
        records += _load_records(Config.BUSINESS_FILE)
    if group in ("individual", "all"):
        records += _load_records(Config.INDIVIDUAL_FILE)

    recipients, seen = [], set()
    for record in records:
        email = (record.get("email") or "").strip()
        if not email or email.lower() in seen:
            continue
        seen.add(email.lower())
        metadata = {key: record[key] for key in KNOWN_META if record.get(key)}
        recipients.append({"email": email, "metadata": metadata})
    return recipients


# --------------------------------------------------------------------------- #
# Stats + settings persisted as JSON
# --------------------------------------------------------------------------- #
def _load_json(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default
    return default


def _save_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _load_stats():
    return _load_json(Config.STATS_FILE, {})


def _save_stats(stats):
    _save_json(Config.STATS_FILE, stats)


def get_duplicates_removed():
    return _load_stats().get("duplicates_removed", 0)


def load_settings():
    """Runtime settings editable from the Settings page (stored as JSON)."""
    defaults = {
        "site_name": "EmailPro",
        "default_subject": "Introducing our new handcrafted catalog",
        "default_template": (
            "<p>Hello {{ownerName}},</p>\n"
            "<p>We export handcrafted products for {{businessName}}.</p>\n"
            "<p>Please find our product catalog attached.</p>\n"
            "<p>Contact us anytime on WhatsApp: {{whatsappNumber}}.</p>\n"
            "<p><a href=\"{{unsubscribeUrl}}\">Unsubscribe</a></p>"
        ),
        "send_delay": 1,
        "test_recipient": "",
        "unsubscribe_url": "",
    }
    settings = _load_json(Config.SETTINGS_FILE, {})
    defaults.update(settings)
    return defaults


def save_settings(settings):
    _save_json(Config.SETTINGS_FILE, settings)
