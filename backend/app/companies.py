"""Shipping companies / crewing agencies to send general applications to.
Only add emails taken from the company's OWN website or a trusted personal contact.
  python -m app.companies add "Company Name" crewing@company.com "where the email was found"
  python -m app.companies list
  python -m app.companies remove crewing@company.com"""
import sys
from datetime import timedelta

from . import ai, config, db, gmail, safety

companies = db.db["companies"]
companies.create_index("email", unique=True)

REAPPLY_AFTER_DAYS = 90


def add(name: str, email: str, source: str) -> None:
    email = email.strip().lower()
    if "@" not in email:
        sys.exit("not an email address")
    if email.endswith(safety.FREE_MAIL):
        print("WARNING: free email address (gmail/yahoo...). Real companies usually use their own domain.")
    companies.update_one({"email": email}, {"$set": {"name": name, "email": email, "source": source},
                                           "$setOnInsert": {"added_at": db.now(), "last_applied_at": None}},
                         upsert=True)
    print(f"saved: {name} <{email}>")


def due(limit: int) -> list[dict]:
    cutoff = db.now() - timedelta(days=REAPPLY_AFTER_DAYS)
    q = {"$or": [{"last_applied_at": None}, {"last_applied_at": {"$lt": cutoff}}]}
    return list(companies.find(q).sort("added_at", 1).limit(limit))


def make_drafts(limit: int) -> list[str]:
    """Create Gmail drafts (CV attached) for companies not contacted in the last 90 days."""
    done = []
    for c in due(limit):
        email = ai.draft_open_application(c, config.load_profile())
        app_doc = {"job_id": f"company:{c['email']}", "to": c["email"], "subject": email["subject"],
                   "body": email["body"], "status": "draft_ready", "kind": "open_application",
                   "history": [], "created_at": db.now()}
        gmail.create_draft(c["email"], email["subject"], email["body"])
        app_doc["status"] = "gmail_draft_created"
        # one record per company (job_id is unique); a re-application after 90 days replaces it
        db.applications.replace_one({"job_id": app_doc["job_id"]}, app_doc, upsert=True)
        companies.update_one({"_id": c["_id"]}, {"$set": {"last_applied_at": db.now()}})
        done.append(f"{c['name']} <{c['email']}>")
    return done


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "add":
        add(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "")
    elif cmd == "remove":
        print(companies.delete_one({"email": sys.argv[2].lower()}).deleted_count, "removed")
    else:
        for c in companies.find().sort("added_at", 1):
            print(f"{c['name']:<35} {c['email']:<35} last applied: {c.get('last_applied_at') or 'never'}  ({c.get('source')})")
