"""
app.py
------
EmailPro - AI Email Classification & Campaign Manager.

Flask application entry point. Run with:  python app.py
"""

import csv
import io

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from werkzeug.utils import secure_filename

from config import Config, ensure_directories
from services import (
    csv_service,
    email_validator,
    gemini_classifier,
    mail_service,
    report_service,
)

app = Flask(__name__)
app.config.from_object(Config)

ensure_directories()

CATALOG_PATH = Config.UPLOAD_DIR / "catalog.pdf"
ALLOWED_UPLOADS = {"csv"}
ALLOWED_PDF = {"pdf"}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _allowed_file(filename, allowed):
    """Check an extension whitelist instead of trusting the content type."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def _save_catalog(file_storage):
    """Persist an uploaded PDF catalog with a fixed, safe filename."""
    if not _allowed_file(file_storage.filename or "", ALLOWED_PDF):
        raise ValueError("The catalog must be a PDF file.")
    file_storage.save(CATALOG_PATH)
    return CATALOG_PATH


@app.context_processor
def inject_globals():
    """Make the TEST_MODE flag and settings available in every template."""
    return {"test_mode": Config.TEST_MODE, "settings": csv_service.load_settings()}


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #
@app.route("/")
def index():
    summary = report_service.get_summary()
    activity = report_service.get_activity_log(8)
    return render_template(
        "index.html",
        page="home",
        summary=summary,
        activity=activity,
    )


# --------------------------------------------------------------------------- #
# Upload CSV
# --------------------------------------------------------------------------- #
@app.route("/upload")
def upload_page():
    leads = csv_service.get_leads()
    return render_template("upload.html", page="upload", leads=leads)


@app.route("/upload", methods=["POST"])
def upload_csv():
    """Receive a CSV, extract the emails and merge them into the lead list."""
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify(success=False, message="Please choose a CSV file."), 400

    if not _allowed_file(file.filename, ALLOWED_UPLOADS):
        return jsonify(
            success=False,
            message="Unsupported file type. Please upload a .csv file.",
        ), 400

    try:
        filename, rows = csv_service.read_uploaded_csv(file)
    except ValueError as exc:
        return jsonify(success=False, message=str(exc)), 400

    imported = csv_service.append_imported_leads(rows)

    # Keep the most recent upload available for the preview table.
    preview = [{"email": row["email"]} for row in rows[:10]]
    report_service.log_activity("CSV uploaded", f"{filename} - {imported} records imported")

    return jsonify(
        success=True,
        message=f"Imported {imported} records from '{secure_filename(filename)}'.",
        imported=imported,
        preview=preview,
    )


@app.route("/remove-duplicates", methods=["POST"])
def remove_duplicates():
    removed = csv_service.remove_duplicates()
    if removed > 0:
        report_service.log_activity("Duplicates removed", f"{removed} duplicate emails removed")
    message = (
        f"Removed {removed} duplicate email(s)."
        if removed
        else "No duplicates were found - the list is already clean."
    )
    return jsonify(success=True, removed=removed, message=message)


# --------------------------------------------------------------------------- #
# Validation (triggered from the Upload page)
# --------------------------------------------------------------------------- #
@app.route("/validate-emails", methods=["POST"])
def validate_emails():
    """Run syntax validation on all pending leads and store the results."""
    leads = csv_service.get_leads()
    pending = [lead for lead in leads if lead.get("status") == "pending"]
    if not pending:
        return jsonify(
            success=True,
            valid=0,
            invalid=0,
            message="No pending emails to validate.",
        )

    result = email_validator.validate_lead_list(pending)
    for email in result["valid"]:
        csv_service.mark_email_status(email, "valid")
    for email in result["invalid"]:
        csv_service.mark_email_status(email, "invalid")

    report_service.log_activity(
        "Emails validated",
        f"{len(result['valid'])} valid, {len(result['invalid'])} invalid",
    )
    return jsonify(
        success=True,
        valid=len(result["valid"]),
        invalid=len(result["invalid"]),
        message=f"Validation complete: {len(result['valid'])} valid, {len(result['invalid'])} invalid.",
    )


# --------------------------------------------------------------------------- #
# AI Classification
# --------------------------------------------------------------------------- #
@app.route("/classify")
def classify_page():
    unclassified = csv_service.get_unclassified_leads()
    summary = report_service.get_summary()
    return render_template(
        "classify.html",
        page="classify",
        unclassified=unclassified,
        summary=summary,
    )


@app.route("/classify", methods=["POST"])
def classify_emails():
    """Ask Gemini to classify every valid, unclassified email."""
    unclassified = csv_service.get_unclassified_leads()
    emails = [lead["email"] for lead in unclassified]

    if not emails:
        return jsonify(success=False, message="There are no valid emails waiting to be classified.")

    try:
        mapping = gemini_classifier.classify_emails(emails)
    except gemini_classifier.GeminiClassificationError as exc:
        return jsonify(success=False, message=str(exc)), 400

    counts = csv_service.save_classification(mapping)
    report_service.log_activity(
        "AI classification",
        f"{counts['business']} business, {counts['individual']} individual",
    )

    if counts["total"] == 0:
        return jsonify(
            success=False,
            message="Gemini could not classify any emails. Please try again.",
        )

    # Build the per-email results table for the UI.
    results = []
    for lead in unclassified:
        label = mapping.get(lead["email"].lower())
        if label:
            results.append({"email": lead["email"], "label": label.lower()})

    return jsonify(
        success=True,
        message=f"Classification complete: {counts['business']} business, {counts['individual']} individual.",
        results=results,
        **counts,
    )


# --------------------------------------------------------------------------- #
# Send Email
# --------------------------------------------------------------------------- #
@app.route("/send")
def send_page():
    summary = report_service.get_summary()
    settings = csv_service.load_settings()
    catalog_exists = CATALOG_PATH.exists()
    sent_log = mail_service.get_sent_log(10)

    # Sample recipient for each group so the JS preview can render real data.
    preview_data = {}
    for group in ("business", "individual", "all"):
        recipients = csv_service.get_recipients(group)
        preview_data[group] = recipients[0] if recipients else None

    return render_template(
        "send_mail.html",
        page="send",
        summary=summary,
        settings=settings,
        catalog_exists=catalog_exists,
        sent_log=sent_log,
        test_mode=Config.TEST_MODE,
        preview=preview_data,
    )


def _campaign_inputs():
    """Shared form parsing for the send and send-test endpoints."""
    subject = (request.form.get("subject") or "").strip()
    template = (request.form.get("template") or "").strip()
    group = request.form.get("recipients", "business")
    test_recipient = (request.form.get("test_recipient") or "").strip()
    use_catalog = request.form.get("use_catalog") == "on"

    if not subject:
        raise ValueError("Please provide a subject for the email.")
    if not template:
        raise ValueError("Please provide an email template.")

    # Persist any freshly uploaded catalog PDF.
    catalog_file = request.files.get("catalog")
    attachment = None
    if catalog_file and catalog_file.filename:
        attachment = _save_catalog(catalog_file)
    elif use_catalog and CATALOG_PATH.exists():
        attachment = str(CATALOG_PATH)

    return subject, template, group, test_recipient, attachment


@app.route("/send-test", methods=["POST"])
def send_test():
    """Send a test email (simulated in TEST_MODE) to a single address."""
    try:
        subject, template, _group, test_recipient, attachment = _campaign_inputs()
    except ValueError as exc:
        return jsonify(success=False, message=str(exc)), 400

    to_email = test_recipient or Config.GMAIL_EMAIL or ""
    if not to_email:
        return jsonify(
            success=False,
            message="No test recipient set. Enter an address or configure GMAIL_EMAIL.",
        ), 400

    body = mail_service.render_template(template, {})
    ok, message = mail_service.send_single_email(to_email, subject, body, attachment)
    status = "sent" if ok else "failed"
    mail_service._log_sent(to_email, status, message)

    report_service.log_activity("Test email", f"{'simulated' if Config.TEST_MODE else 'sent'} to {to_email}")
    return jsonify(success=ok, message=message, test_mode=Config.TEST_MODE)


@app.route("/send", methods=["POST"])
def send_campaign():
    """Send a campaign to the selected recipient group (simulated in TEST_MODE)."""
    try:
        subject, template, group, _test_recipient, attachment = _campaign_inputs()
    except ValueError as exc:
        return jsonify(success=False, message=str(exc)), 400

    if group not in ("business", "individual", "all"):
        group = "business"

    settings = csv_service.load_settings()
    delay = max(0, int(settings.get("send_delay", 1)))

    recipients = csv_service.get_recipients(group)
    if not recipients:
        return jsonify(
            success=False,
            message="No recipients in the selected group. Upload, validate and classify emails first.",
        ), 400

    results = mail_service.send_bulk_emails(
        recipients,
        subject,
        template,
        attachment_path=attachment,
        delay=delay,
    )

    sent = sum(1 for r in results if r["status"] == "sent")
    failed = sum(1 for r in results if r["status"] == "failed")
    skipped = sum(1 for r in results if r["status"] == "skipped")

    report_service.log_activity(
        "Campaign sent",
        f"sent: {sent}, failed: {failed}, skipped: {skipped}",
    )

    summary = {
        "total": len(results),
        "sent": sent,
        "failed": failed,
        "skipped": skipped,
    }
    return jsonify(
        success=True,
        message=f"Campaign finished: {sent} sent, {failed} failed, {skipped} skipped.",
        test_mode=Config.TEST_MODE,
        **summary,
    )


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #
@app.route("/reports")
def reports():
    summary = report_service.get_summary()
    activity = report_service.get_activity_log(50)
    sent_log = mail_service.get_sent_log(50)
    return render_template(
        "reports.html",
        page="reports",
        summary=summary,
        activity=activity,
        sent_log=sent_log,
    )


@app.route("/download-report")
def download_report():
    """Export campaign / report data as a downloadable CSV file."""
    export_type = request.args.get("type", "report")

    files = {
        "business": (Config.BUSINESS_FILE, "business_emails.csv"),
        "individual": (Config.INDIVIDUAL_FILE, "individual_emails.csv"),
        "cleaned": (Config.CLEANED_FILE, "cleaned_emails.csv"),
        "sent": (Config.SENT_LOG_FILE, "sent_log.csv"),
    }
    if export_type in files:
        path, filename = files[export_type]
        if not path.exists():
            flash("No data available for that export yet.", "error")
            return redirect(url_for("reports"))
        return send_file(path, as_attachment=True, download_name=filename)

    # Default: a full report (summary row + recent activity) built on the fly.
    summary = report_service.get_summary()
    activity = report_service.get_activity_log(50)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["EmailPro Report -", "Generated", "summary"])
    for key, value in summary.items():
        writer.writerow(["", key, value])
    writer.writerow([])
    writer.writerow(["timestamp", "action", "detail"])
    for entry in activity:
        writer.writerow([
            entry.get("timestamp", ""),
            entry.get("action", ""),
            entry.get("detail", ""),
        ])
    output.seek(0)

    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        as_attachment=True,
        download_name="emailpro_report.csv",
        mimetype="text/csv",
    )


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #
@app.route("/settings", methods=["GET"])
def settings_page():
    settings = csv_service.load_settings()
    config_status = {
        "gemini_configured": bool(Config.GEMINI_API_KEY),
        "gemini_model": Config.GEMINI_MODEL,
        "gmail_configured": bool(Config.GMAIL_EMAIL and Config.GMAIL_APP_PASSWORD),
        "gmail_email": Config.GMAIL_EMAIL,
        "smtp_host": Config.SMTP_HOST,
        "smtp_port": Config.SMTP_PORT,
        "test_mode": Config.TEST_MODE,
    }
    return render_template(
        "settings.html",
        page="settings",
        settings=settings,
        config_status=config_status,
    )


@app.route("/settings", methods=["POST"])
def settings_save():
    """Persist runtime settings. Secrets are never accepted or stored here."""
    settings = csv_service.load_settings()
    settings["site_name"] = (request.form.get("site_name") or "EmailPro").strip()
    settings["default_subject"] = (request.form.get("default_subject") or "").strip()
    settings["default_template"] = request.form.get("default_template") or ""
    try:
        delay = max(0, min(60, int(request.form.get("send_delay") or 1)))
    except ValueError:
        delay = settings.get("send_delay", 1)
    settings["send_delay"] = delay
    settings["test_recipient"] = (request.form.get("test_recipient") or "").strip()
    settings["unsubscribe_url"] = (request.form.get("unsubscribe_url") or "").strip()

    csv_service.save_settings(settings)
    report_service.log_activity("Settings updated", "Campaign defaults were changed")
    return jsonify(success=True, message="Settings saved.")


if __name__ == "__main__":
    # Host 0.0.0.0 so the app can be reached from preview tunnels too.
    app.run(host="0.0.0.0", port=5000, debug=False)
