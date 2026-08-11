"""
config.py
---------
Central configuration for EmailPro.

All secrets and environment-specific values are loaded from the .env file
(never hardcoded). Use the provided .env.example as a template.
"""

import os
from pathlib import Path

# The python-dotenv package loads variables from the .env file next to app.py.
from dotenv import load_dotenv

# Resolve the project root (the directory that contains this file).
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from the .env file if it exists.
load_dotenv(BASE_DIR / ".env")


class Config:
    """Application configuration values."""

    # ------------------------------------------------------------------ #
    # Flask basics
    # ------------------------------------------------------------------ #
    SECRET_KEY = os.getenv("SECRET_KEY", "emailpro-dev-secret-change-me")

    # Global upload size limit (10 MB) to avoid abusing the server.
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    # ------------------------------------------------------------------ #
    # File / data locations (relative to the project root)
    # ------------------------------------------------------------------ #
    DATA_DIR = BASE_DIR / "data"
    UPLOAD_DIR = DATA_DIR / "uploads"
    CLEANED_FILE = DATA_DIR / "cleaned_emails.csv"
    BUSINESS_FILE = DATA_DIR / "business_emails.csv"
    INDIVIDUAL_FILE = DATA_DIR / "individual_emails.csv"
    SENT_LOG_FILE = DATA_DIR / "sent_log.csv"
    ACTIVITY_LOG_FILE = DATA_DIR / "activity_log.csv"
    STATS_FILE = DATA_DIR / "stats.json"
    SETTINGS_FILE = DATA_DIR / "settings.json"

    # ------------------------------------------------------------------ #
    # Gmail SMTP settings  (from .env, never hardcoded)
    # ------------------------------------------------------------------ #
    GMAIL_EMAIL = os.getenv("GMAIL_EMAIL", "").strip()
    GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").strip()

    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")

    # ------------------------------------------------------------------ #
    # Gemini AI settings  (from .env, never hardcoded)
    # ------------------------------------------------------------------ #
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    # ------------------------------------------------------------------ #
    # Safety switch
    # ------------------------------------------------------------------ #
    # When TEST_MODE is "true" no real emails are sent:
    # sends are simulated and logged instead. Safe for development.
    TEST_MODE = os.getenv("TEST_MODE", "true").lower() in ("1", "true", "yes")


def ensure_directories() -> None:
    """Create every folder the application needs at startup."""
    for folder in (Config.DATA_DIR, Config.UPLOAD_DIR):
        folder.mkdir(parents=True, exist_ok=True)
