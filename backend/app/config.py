import json
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "maritime_jobs")

GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "")

GMAIL_CREDENTIALS_FILE = BASE_DIR / os.getenv("GMAIL_CREDENTIALS_FILE", "credentials.json")
GMAIL_TOKEN_FILE = BASE_DIR / os.getenv("GMAIL_TOKEN_FILE", "token.json")

CV_FILE = BASE_DIR / os.getenv("CV_FILE", "private/cv.pdf")


def load_profile() -> dict:
    """profile.json is private (not in git). In the cloud it comes from the PROFILE_JSON secret."""
    path = Path(__file__).parent / "profile.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    elif os.getenv("PROFILE_JSON"):
        data = json.loads(os.environ["PROFILE_JSON"])
    else:
        raise FileNotFoundError("profile.json missing - copy profile.example.json and fill it in")
    return {k: v for k, v in data.items() if not k.startswith("_")}
