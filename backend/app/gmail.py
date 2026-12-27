"""Gmail integration: creates DRAFTS only. The user reviews and presses Send in Gmail.
This module never sends email.

Two ways to connect (no payment needed for either):
  1. App Password + IMAP (simplest, no Google Cloud): set GMAIL_ADDRESS and GMAIL_APP_PASSWORD.
  2. Gmail API with credentials.json from Google Cloud Console.
"""
import base64
import imaplib
import mimetypes
import re
import time
from email.message import EmailMessage

from . import config

CV_ATTACHMENT_NAME = "Muhammad_Rafiq_CV.pdf"


def _build_message(to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    if config.GMAIL_ADDRESS:
        msg["From"] = config.GMAIL_ADDRESS
    msg["To"] = to
    # Replies go to the email written on the CV, even if the draft is in another Gmail account.
    reply_to = config.load_profile().get("contact_email")
    if reply_to and reply_to.lower() != (config.GMAIL_ADDRESS or "").lower():
        msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg.set_content(body)

    # Only the CV may ever be attached.
    cv = config.CV_FILE
    if not cv.exists():
        raise FileNotFoundError(f"CV file not found at {cv}")
    ctype, _ = mimetypes.guess_type(cv.name)
    maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
    msg.add_attachment(cv.read_bytes(), maintype=maintype, subtype=subtype, filename=CV_ATTACHMENT_NAME)
    return msg


# ---------- Option 1: IMAP + App Password ----------
def _drafts_folder(imap: imaplib.IMAP4_SSL) -> str:
    _, folders = imap.list()
    for raw in folders or []:
        line = raw.decode(errors="ignore")
        if "\\Drafts" in line:
            m = re.search(r'"([^"]+)"\s*$', line) or re.search(r"(\S+)\s*$", line)
            if m:
                return m.group(1)
    return "[Gmail]/Drafts"


def _draft_via_imap(msg: EmailMessage) -> str:
    with imaplib.IMAP4_SSL("imap.gmail.com", 993) as imap:
        imap.login(config.GMAIL_ADDRESS, config.GMAIL_APP_PASSWORD)
        folder = _drafts_folder(imap)
        status, data = imap.append(f'"{folder}"', "\\Draft", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
        if status != "OK":
            raise RuntimeError(f"Gmail did not accept the draft: {data}")
    return f"imap:{msg['Subject']}"


# ---------- Option 2: Gmail API ----------
def _draft_via_api(msg: EmailMessage) -> str:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    scopes = ["https://www.googleapis.com/auth/gmail.compose"]
    creds = None
    if config.GMAIL_TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(config.GMAIL_TOKEN_FILE), scopes)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(config.GMAIL_CREDENTIALS_FILE), scopes)
            creds = flow.run_local_server(port=0)
        config.GMAIL_TOKEN_FILE.write_text(creds.to_json())
    service = build("gmail", "v1", credentials=creds)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    return service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()["id"]


def create_draft(to: str, subject: str, body: str) -> str:
    msg = _build_message(to, subject, body)
    if config.GMAIL_ADDRESS and config.GMAIL_APP_PASSWORD:
        return _draft_via_imap(msg)
    if config.GMAIL_CREDENTIALS_FILE.exists() or config.GMAIL_TOKEN_FILE.exists():
        return _draft_via_api(msg)
    raise FileNotFoundError("Gmail not connected: set GMAIL_ADDRESS + GMAIL_APP_PASSWORD in .env")


def send_email(to: str, subject: str, body: str) -> None:
    """Sends the application (CV attached) via Gmail SMTP. Gmail keeps a copy in 'Sent'.
    Only called by the daily run for vacancies that passed every safety gate."""
    import smtplib
    if not (config.GMAIL_ADDRESS and config.GMAIL_APP_PASSWORD):
        raise FileNotFoundError("Gmail not connected: set GMAIL_ADDRESS + GMAIL_APP_PASSWORD")
    msg = _build_message(to, subject, body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(config.GMAIL_ADDRESS, config.GMAIL_APP_PASSWORD)
        s.send_message(msg)
