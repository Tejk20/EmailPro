# EmailPro - AI Email Classification & Campaign Manager

A complete web development internship project. EmailPro lets you import a CSV of
email addresses, clean and validate them, classify every address as **BUSINESS**
or **INDIVIDUAL** using the **Gemini API**, and send HTML campaigns with a PDF
catalog attachment through **Gmail SMTP** - with a safe **TEST_MODE** that
simulates sends so you can demo the whole flow without credentials.

Built with HTML5, CSS3 and Vanilla JavaScript on the frontend and Python 3 +
Flask on the backend. Data is stored in simple CSV/JSON files (no database
required).

---

## Features

| Feature | What it does |
| --- | --- |
| **Dashboard** | Live stats: total leads, business/individual emails, sent, failed, duplicates removed + recent activity feed |
| **CSV Upload** | Drag-and-drop CSV import, finds the `email` column automatically, previews imported records, graceful error handling |
| **Remove Duplicates** | Detects duplicate addresses, keeps one occurrence, reports and tracks how many were removed |
| **Email Validation** | RFC syntax validation (`email-validator`), marks valid/invalid, invalid addresses are never sent |
| **AI Classification** | Gemini API labels each email `BUSINESS` or `INDIVIDUAL`; results saved to `business_emails.csv` and `individual_emails.csv` |
| **Email Campaigns** | Recipient group selection, subject, HTML template with `{{placeholder}}` variables, live preview |
| **PDF Attachment** | Upload a product catalog PDF, attached to every email with proper MIME encoding |
| **Gmail SMTP** | `smtp.gmail.com:587` with STARTTLS, credentials read from `.env`, app-password based |
| **TEST_MODE** | When enabled, no real emails are sent - sends are simulated and logged |
| **Duplicate-send prevention** | `sent_log.csv` records every send; already-contacted recipients are skipped on re-send |
| **Reports** | Success rate, valid/invalid counts, delivery stats, activity log, CSV export |
| **Settings** | Default subject/template, send delay, test recipient; integration status panel (secrets never shown) |

---

## Tech Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript (fetch API, no frameworks)
- **Backend:** Python 3 + Flask
- **AI:** Google Gemini (`google-genai` SDK)
- **Data:** CSV + JSON files
- **Email:** Gmail SMTP (`smtplib`, STARTTLS on port 587)
- **Validation:** `email-validator` package

---

## Folder Structure

```
EmailPro/
│
├── app.py                        # Flask application + all routes
├── config.py                     # Configuration, .env loading, paths
├── requirements.txt              # Python dependencies
├── .env.example                  # Template for your environment config
├── .gitignore                    # Excludes .env, venv, runtime data
├── README.md
│
├── data/
│   ├── uploads/                  # Uploaded PDF catalogs
│   ├── sample_leads.csv          # Sample CSV for testing
│   ├── cleaned_emails.csv        # Master lead list (email, status, classification, metadata)
│   ├── business_emails.csv       # Classified business contacts
│   ├── individual_emails.csv     # Classified individual contacts
│   ├── sent_log.csv              # Send history (duplicate-send prevention)
│   ├── activity_log.csv          # Recent activity feed
│   ├── stats.json                # Running counters (duplicates removed)
│   └── settings.json             # Runtime settings saved from the UI
│
├── templates/
│   ├── base.html                 # Layout: sidebar, topbar, toasts, modals
│   ├── index.html                # Dashboard
│   ├── upload.html               # Upload / dedupe / validate
│   ├── classify.html             # AI classification
│   ├── send_mail.html            # Campaign composer + preview
│   ├── reports.html              # Reports + export
│   └── settings.html             # Settings + integration status
│
├── static/
│   ├── css/style.css             # All styling (responsive dashboard)
│   └── js/app.js                 # All frontend behaviour (fetch-based)
│
└── services/
    ├── csv_service.py            # CSV read/write, dedupe, classification files
    ├── email_validator.py        # Email syntax validation
    ├── gemini_classifier.py      # Gemini API integration (isolated here)
    ├── mail_service.py           # SMTP sending, TEST_MODE, sent log
    └── report_service.py         # Stats + activity log
```

---

## Installation

### 1. Requirements

- Python 3.9+ (tested on 3.11)
- A Gemini API key (free): <https://aistudio.google.com/apikey>
- A Gmail account with an App Password (only needed for real sending)

### 2. Create a virtual environment

```bash
# From inside the EmailPro folder
cd EmailPro

# Linux / macOS
python3 -m venv venv
source venv/bin/activate

# Windows
python -m venv venv
venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy the template and fill in your own values:

```bash
cp .env.example .env
```

Then edit `.env`. You only **need** to fill in what you use:

| Variable | Required for | Notes |
| --- | --- | --- |
| `GEMINI_API_KEY` | AI classification | From <https://aistudio.google.com/apikey> |
| `GMAIL_EMAIL` | Real sending | Your Gmail address |
| `GMAIL_APP_PASSWORD` | Real sending | See below |
| `TEST_MODE` | (has a safe default) | `true` = simulate, `false` = really send |
| `SECRET_KEY` | Sessions | Any random string |

`.env` is excluded from git (see `.gitignore`). **Never commit it.**

### 5. Gmail App Password (for real sending only)

1. Go to <https://myaccount.google.com/security>
2. Turn on **2-Step Verification**
3. Open **Security → App passwords**
4. Create an app password and paste it into `GMAIL_APP_PASSWORD`

You can leave these empty while you develop - EmailPro runs fine in `TEST_MODE`.

### 6. Run the server

```bash
python app.py
```

Open <http://127.0.0.1:5000>

---

## How to test in TEST_MODE

`TEST_MODE=true` is the default. In this mode:

- **No real emails are ever sent.**
- Every send is simulated, logged to `data/sent_log.csv` and reported as successful.
- The full workflow (upload -> dedupe -> validate -> classify -> campaign) works
  without any Gmail credentials.

Quick demo using the included sample data:

```bash
# (server must be running)
cp data/sample_leads.csv /tmp/demo.csv   # or use it directly on the Upload page
```

1. **Upload** -> `data/sample_leads.csv` (14 records, 2 duplicates included)
2. **Remove duplicates** -> 2 removed
3. **Validate emails** -> 11 valid, 1 invalid
4. **Classify** -> requires `GEMINI_API_KEY`; business/individual files written
5. **Send** -> pick a group, use the default template, click *Send campaign*
6. **Re-send** -> everyone is skipped (duplicate-send prevention)

> Without a Gemini key the Classify page shows a clear configuration message
> instead of crashing - that is intentional.

---

## Using the application

1. **Upload** a CSV. It must contain an `email` column; extra columns such as
   `ownerName`, `businessName`, `whatsappNumber`, `unsubscribeUrl` are kept and
   can be used in templates.
2. **Remove duplicates** cleans the list.
3. **Validate emails** flags invalid addresses (never sent).
4. **Classify** sends the valid, unclassified emails to Gemini. Results are
   saved to `business_emails.csv` and `individual_emails.csv`.
5. **Send** - choose Business/Individual/All, write a subject and an HTML
   template, optionally attach a PDF catalog, preview, then send a test email
   or the full campaign.
6. **Reports** shows delivery stats and lets you export CSV files.
7. **Settings** stores default subject/template/delay and shows which
   integrations are configured.

### Template variables

Replace these in your HTML template and they are substituted with each
recipient's metadata before sending:

```html
<p>Hello {{ownerName}},</p>
<p>We export handcrafted products for {{businessName}}.</p>
<p>WhatsApp: {{whatsappNumber}}</p>
<p><a href="{{unsubscribeUrl}}">Unsubscribe</a></p>
```

Unknown variables are replaced with an empty string.

---

## API / routes

| Route | Method | Purpose |
| --- | --- | --- |
| `/` | GET | Dashboard |
| `/upload` | GET/POST | Upload page / CSV import (JSON) |
| `/remove-duplicates` | POST | Dedupe lead list (JSON) |
| `/validate-emails` | POST | Syntax validation (JSON) |
| `/classify` | GET/POST | Classification page / run Gemini (JSON) |
| `/send` | GET/POST | Campaign page / send campaign (JSON) |
| `/send-test` | POST | Send a single test email (JSON) |
| `/reports` | GET | Reports page |
| `/download-report?type=report` | GET | Export CSV (`business`, `individual`, `cleaned`, `sent`, `report`) |
| `/settings` | GET/POST | Settings page / save settings (JSON) |

Frontend JavaScript talks to these endpoints with `fetch()`; all mutations
return JSON.

---

## Security notes

- API keys and passwords live only in `.env` (git-ignored), never in code.
- Uploaded files are validated by extension whitelist (`csv`, `pdf`) and a
  10 MB size limit; filenames are sanitized.
- Email previews render inside a sandboxed iframe (scripts disabled).
- The sent log prevents duplicate campaigns to the same address.
- Passwords / API keys are never logged and never shown in the Settings UI.
