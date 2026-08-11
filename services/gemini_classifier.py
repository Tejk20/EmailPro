"""
gemini_classifier.py
--------------------
AI email classification using the Gemini API.

All Gemini-specific code lives here so the rest of the application stays
framework-agnostic. Uses the current recommended `google-genai` SDK.

The classification prompt asks Gemini to reply with ONLY valid JSON in the form:

    {
      "email@example.com": "BUSINESS",
      "person@gmail.com": "INDIVIDUAL"
    }

The response is parsed defensively: markdown fences are stripped, the JSON
object is located by its braces, every key/value is validated and only
emails that were actually sent in the request are trusted. Malformed or
untrustworthy responses never crash the application.
"""

import json
import re

from config import Config

BUSINESS = "BUSINESS"
INDIVIDUAL = "INDIVIDUAL"


class GeminiClassificationError(Exception):
    """Raised when classification cannot be performed (missing key, bad response)."""


def _build_prompt(batch):
    """Create the prompt for a batch of emails."""
    email_list = "\n".join(f"- {email}" for email in batch)
    return (
        "You are an email classification assistant. "
        "Classify each of the following email addresses as either BUSINESS or INDIVIDUAL.\n\n"
        "Rules:\n"
        "- BUSINESS: companies, organizations, schools, academies, institutes, clinics, "
        "shops, official business/support/sales addresses, or any address whose local part "
        "contains keywords such as info, contact, sales, support, office, hello, team, hr, admin.\n"
        "- INDIVIDUAL: personal email addresses (for example free-mail providers used by one person).\n\n"
        "Email addresses to classify:\n"
        f"{email_list}\n\n"
        "Reply with ONLY valid JSON, with no markdown, no explanation and no extra text. "
        'Format: {"email@example.com": "BUSINESS", "other@example.com": "INDIVIDUAL"}. '
        "Every email address in the list must appear exactly once as a key."
    )


def _request(client, model, prompt):
    """Call the Gemini API and return the raw response text."""
    # Prefer native JSON output mode when the SDK supports it, then fall back
    # to a plain generation (older SDKs / models).
    try:
        from google.genai import types

        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
    except (TypeError, AttributeError):
        response = client.models.generate_content(model=model, contents=prompt)

    text = getattr(response, "text", "")
    if not text:
        raise GeminiClassificationError(
            "Gemini returned an empty response. Please try again."
        )
    return text


def _extract_json(text):
    """Pull a JSON object out of a model response (handles markdown fences)."""
    text = text.strip()
    # Strip ```json ... ``` fences if present.
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise GeminiClassificationError(
            "Gemini did not return a JSON object. No emails were classified."
        )
    return text[start : end + 1]


def _parse_mapping(response_text, batch):
    """
    Convert the raw Gemini response into {email_lowercase: label}.

    Only emails from the submitted batch are kept and labels are normalised
    to BUSINESS / INDIVIDUAL. Anything else is ignored.
    """
    raw = _extract_json(response_text)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise GeminiClassificationError(
            "Gemini returned malformed JSON and the response could not be parsed. "
            "No emails were classified."
        )

    if not isinstance(parsed, dict):
        raise GeminiClassificationError(
            "Gemini returned JSON that was not an object. No emails were classified."
        )

    allowed = {email.lower() for email in batch}
    result = {}
    for key, value in parsed.items():
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if key.strip().lower() not in allowed:
            continue
        label = value.strip().upper()
        if label in (BUSINESS, INDIVIDUAL):
            result[key.strip().lower()] = label
    return result


def classify_emails(emails):
    """
    Classify a list of email addresses as BUSINESS or INDIVIDUAL.

    Returns {email_lowercase: "BUSINESS"|"INDIVIDUAL"}.
    Raises GeminiClassificationError when the API key is missing or when a
    response cannot be parsed. Emails the model failed to answer for are simply
    not present in the result (they stay unclassified).
    """
    emails = [email.strip() for email in emails if email and email.strip()]
    if not emails:
        return {}

    api_key = Config.GEMINI_API_KEY
    if not api_key:
        raise GeminiClassificationError(
            "Gemini is not configured. Set GEMINI_API_KEY in your .env file "
            "and restart the application."
        )

    try:
        from google import genai
    except ImportError:
        raise GeminiClassificationError(
            "The 'google-genai' package is not installed. Run: "
            "pip install -r requirements.txt"
        )

    client = genai.Client(api_key=api_key)
    model = Config.GEMINI_MODEL

    result = {}
    batch_size = 60  # keep each request small for speed and cost
    for index in range(0, len(emails), batch_size):
        batch = emails[index : index + batch_size]
        response_text = _request(client, model, _build_prompt(batch))
        result.update(_parse_mapping(response_text, batch))

    return result
