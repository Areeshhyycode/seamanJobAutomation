"""Shared steps used by the API and by the daily run."""
from pymongo.errors import DuplicateKeyError

from . import ai, config, db, gmail, safety


class Conflict(Exception):
    pass


def process_page(page: str, url: str | None, source: str = "manual") -> tuple[bool, dict | None]:
    """Extract -> risk check -> match -> save. Returns (duplicate, job). job is None if not a vacancy."""
    job = ai.extract_job(page, url)
    if not job.get("is_job_vacancy", True):
        return False, None
    risk = safety.risk_check(page, job)
    match = ai.match_job(job, config.load_profile())
    doc = {**job, "source": source, "source_url": url, "risk": risk, "match": match,
           "score": match.get("score", 0) or 0, "dedupe_key": safety.dedupe_key(job, url),
           "created_at": db.now()}
    try:
        res = db.jobs.insert_one(doc)
    except DuplicateKeyError:
        return True, db.jobs.find_one({"dedupe_key": doc["dedupe_key"]})
    doc["_id"] = res.inserted_id
    return False, doc


def make_application(job: dict) -> dict:
    job_id = str(job["_id"])
    if db.applications.find_one({"job_id": job_id}):
        raise Conflict("An application for this job already exists")
    if job.get("apply_email") and db.applications.find_one(
            {"to": job["apply_email"], "status": {"$ne": "draft_ready"}}):
        raise Conflict(f"Already applied to {job['apply_email']} before - check before re-applying")
    public_job = {k: v for k, v in job.items()
                  if k not in ("_id", "dedupe_key", "risk", "match", "score", "created_at")}
    email = ai.draft_email(public_job, config.load_profile())
    app_doc = {"job_id": job_id, "to": job.get("apply_email"), "subject": email["subject"],
               "body": email["body"], "status": "draft_ready", "history": [], "created_at": db.now()}
    app_doc["_id"] = db.applications.insert_one(app_doc).inserted_id
    return app_doc


def to_gmail_draft(app_doc: dict, override_risk: bool = False) -> str:
    if not app_doc.get("to"):
        raise ValueError("No recipient email - apply on the website instead")
    job = db.jobs.find_one({"_id": db.oid(app_doc["job_id"])})
    if job and job["risk"]["level"] == "high" and not override_risk:
        raise PermissionError(f"High-risk vacancy: {job['risk']['flags']}")
    draft_id = gmail.create_draft(app_doc["to"], app_doc["subject"], app_doc["body"])
    db.applications.update_one({"_id": app_doc["_id"]}, {
        "$set": {"status": "gmail_draft_created", "gmail_draft_id": draft_id},
        "$push": {"history": {"at": db.now(), "status": "gmail_draft_created"}}})
    return draft_id


def auto_send_ok(job: dict, min_score: int) -> tuple[bool, str]:
    """Every gate must pass before an application is sent without a human."""
    email = (job.get("apply_email") or "").lower()
    if not email:
        return False, "no email"
    if job["risk"]["level"] != "low" or job["risk"]["flags"]:
        return False, "risk flags"
    if email.endswith(safety.FREE_MAIL):
        return False, "free email domain"
    if job["score"] < min_score or not job["match"].get("rank_match"):
        return False, f"score {job['score']} / rank mismatch"
    if db.applications.find_one({"to": email, "status": "sent"}):
        return False, "already applied to this email"
    return True, "ok"


def send_now(app_doc: dict) -> None:
    gmail.send_email(app_doc["to"], app_doc["subject"], app_doc["body"])
    db.applications.update_one({"_id": app_doc["_id"]}, {
        "$set": {"status": "sent", "sent_at": db.now(), "sent_by": "auto"},
        "$push": {"history": {"at": db.now(), "status": "sent", "note": "auto-sent by daily run"}}})
