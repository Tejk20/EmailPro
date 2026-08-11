"""
email_validator.py
------------------
Email syntax validation.

Uses the `email-validator` package which implements the RFC 5321 / 5322 rules.
Deliverability checks are disabled so validation never makes network calls.
"""

from email_validator import EmailNotValidError, validate_email


def is_valid_email(address):
    """
    Return True when `address` looks like a syntactically valid email.

    Handles None, empty strings and very long strings gracefully.
    """
    if not address or not isinstance(address, str):
        return False
    address = address.strip()
    if not address or len(address) > 254:
        return False
    try:
        # check_deliverability=False -> no DNS lookups, purely syntactic.
        validate_email(address, check_deliverability=False)
        return True
    except EmailNotValidError:
        return False


def validate_lead_list(leads):
    """
    Classify a list of lead records into valid / invalid.

    Returns dict with "valid" and "invalid" lists of email strings.
    """
    valid, invalid = [], []
    for lead in leads:
        email = (lead.get("email") or "").strip()
        if is_valid_email(email):
            valid.append(email)
        else:
            invalid.append(email)
    return {"valid": valid, "invalid": invalid}
