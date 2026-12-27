from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from . import ai, config, db, fetcher, gmail, safety

app = FastAPI(title="Maritime Job Hunter (prototype)")

STATUSES = {"draft_ready", "gmail_draft_created", "sent", "reply_received",
            "interview", "offer", "rejected", "no_reply", "withdrawn"}


class ImportReq(BaseModel):
    url: str | None = None
    text: str | None = None


class EditReq(BaseModel):
    subject: str | None = None
    body: str | None = None
    to: str | None = None


class StatusReq(BaseModel):
    status: str
    note: str | None = None


class ApproveReq(BaseModel):
    override_risk: bool = False


@app.get("/health")
def health():
    db.client.admin.command("ping")
    return {"ok": True, "model": config.LLM_MODEL}


@app.post("/jobs/import")
def import_job(req: ImportReq):
    if not req.url and not req.text:
        raise HTTPException(400, "Give a url or paste the vacancy text")
    try:
        page = req.text or fetcher.fetch_text(req.url)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    job = ai.extract_job(page, req.url)
    if not job.get("is_job_vacancy", True):
        raise HTTPException(422, "This does not look like a job vacancy")
    risk = safety.risk_check(page, job)
    match = ai.match_job(job, config.load_profile())
    doc = {**job, "source_url": req.url, "risk": risk, "match": match,
           "score": match.get("score", 0), "dedupe_key": safety.dedupe_key(job, req.url),
           "created_at": db.now()}
    try:
        res = db.jobs.insert_one(doc)
    except DuplicateKeyError:
        existing = db.jobs.find_one({"dedupe_key": doc["dedupe_key"]})
        return {"duplicate": True, "job": db.clean(existing)}
    doc["_id"] = res.inserted_id
    return {"duplicate": False, "job": db.clean(doc)}


@app.get("/jobs")
def list_jobs(min_score: int = 0, hide_high_risk: bool = True):
    q = {"score": {"$gte": min_score}}
    if hide_high_risk:
        q["risk.level"] = {"$ne": "high"}
    return [db.clean(j) for j in db.jobs.find(q).sort("score", -1).limit(200)]


@app.post("/jobs/{job_id}/draft")
def draft_application(job_id: str):
    job = db.jobs.find_one({"_id": db.oid(job_id)})
    if not job:
        raise HTTPException(404, "Job not found")
    if db.applications.find_one({"job_id": job_id}):
        raise HTTPException(409, "An application for this job already exists")
    if job.get("apply_email") and db.applications.find_one({"to": job["apply_email"], "status": {"$ne": "draft_ready"}}):
        raise HTTPException(409, f"Already applied to {job['apply_email']} before - check before re-applying")
    public_job = {k: v for k, v in job.items()
                  if k not in ("_id", "dedupe_key", "risk", "match", "score", "created_at")}
    email = ai.draft_email(public_job, config.load_profile())
    app_doc = {"job_id": job_id, "to": job.get("apply_email"), "subject": email["subject"],
               "body": email["body"], "status": "draft_ready", "history": [], "created_at": db.now()}
    res = db.applications.insert_one(app_doc)
    app_doc["_id"] = res.inserted_id
    return db.clean(app_doc)


@app.patch("/applications/{app_id}")
def edit_application(app_id: str, req: EditReq):
    changes = {k: v for k, v in req.model_dump().items() if v is not None}
    db.applications.update_one({"_id": db.oid(app_id)}, {"$set": changes})
    return db.clean(db.applications.find_one({"_id": db.oid(app_id)}))


@app.post("/applications/{app_id}/approve")
def approve(app_id: str, req: ApproveReq):
    """Human approval step: puts the email + CV into Gmail Drafts. Nothing is sent."""
    a = db.applications.find_one({"_id": db.oid(app_id)})
    if not a:
        raise HTTPException(404, "Application not found")
    if not a.get("to"):
        raise HTTPException(400, "No recipient email - set 'to' first (or apply on the website)")
    job = db.jobs.find_one({"_id": db.oid(a["job_id"])})
    if job and job["risk"]["level"] == "high" and not req.override_risk:
        raise HTTPException(403, f"High-risk vacancy: {job['risk']['flags']}")
    try:
        draft_id = gmail.create_draft(a["to"], a["subject"], a["body"])
    except FileNotFoundError as e:
        raise HTTPException(400, f"Setup missing: {e}")
    db.applications.update_one({"_id": a["_id"]}, {
        "$set": {"status": "gmail_draft_created", "gmail_draft_id": draft_id},
        "$push": {"history": {"at": db.now(), "status": "gmail_draft_created"}}})
    return {"gmail_draft_id": draft_id, "next": "Open Gmail > Drafts, review, then press Send. Then set status to 'sent'."}


@app.post("/applications/{app_id}/status")
def set_status(app_id: str, req: StatusReq):
    if req.status not in STATUSES:
        raise HTTPException(400, f"status must be one of {sorted(STATUSES)}")
    db.applications.update_one({"_id": db.oid(app_id)}, {
        "$set": {"status": req.status},
        "$push": {"history": {"at": db.now(), "status": req.status, "note": req.note}}})
    return db.clean(db.applications.find_one({"_id": db.oid(app_id)}))


@app.get("/applications")
def list_applications():
    return [db.clean(a) for a in db.applications.find().sort("created_at", -1)]
