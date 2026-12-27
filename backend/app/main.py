import utils.net
import utils.clients
import utils.http_session
import utils.transport
import utils.session
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import config, db, fetcher, pipeline

app = FastAPI(title="Maritime Job Hunter (prototype)")
# Only the browser extension (chrome-extension://...) may call this local API from a browser.
app.add_middleware(CORSMiddleware, allow_origin_regex=r"chrome-extension://.*",
                   allow_methods=["*"], allow_headers=["*"])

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
    duplicate, job = pipeline.process_page(page, req.url)
    if job is None:
        raise HTTPException(422, "This does not look like a job vacancy")
    return {"duplicate": duplicate, "job": db.clean(job)}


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
    try:
        return db.clean(pipeline.make_application(job))
    except pipeline.Conflict as e:
        raise HTTPException(409, str(e))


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
    try:
        draft_id = pipeline.to_gmail_draft(a, req.override_risk)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except FileNotFoundError as e:
        raise HTTPException(400, f"Setup missing: {e}")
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


# ---- used by the browser extension (local only: the server runs on 127.0.0.1) ----
@app.get("/profile")
def get_profile():
    return {k: v for k, v in config.load_profile().items() if k != "private_for_matching"}


@app.get("/cv")
def get_cv():
    if not config.CV_FILE.exists():
        raise HTTPException(404, "CV file not found")
    return FileResponse(config.CV_FILE, media_type="application/pdf", filename="Muhammad_Rafiq_CV.pdf")


@app.post("/jobs/{job_id}/applied-on-site")
def mark_applied_on_site(job_id: str):
    db.applications.update_one({"job_id": job_id}, {
        "$set": {"job_id": job_id, "status": "sent", "kind": "website", "sent_at": db.now()},
        "$push": {"history": {"at": db.now(), "status": "sent", "note": "applied on website"}}}, upsert=True)
    return {"ok": True}
