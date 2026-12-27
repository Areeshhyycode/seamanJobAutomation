"""Daily run: find new vacancies -> score -> Gmail drafts for good matches -> summary email.
Run:  python -m app.daily            (normal)
      python -m app.daily --dry-run  (search + score only, no drafts, no email)
Safe vacancies (company email, no risk flags, good score) are applied to automatically; the rest become Gmail drafts."""
import os
import smtplib
import sys
from email.message import EmailMessage

from . import companies, config, db, fetcher, pipeline, sources

MIN_SCORE = int(os.getenv("MIN_SCORE", "70"))
MAX_NEW_PER_RUN = int(os.getenv("MAX_NEW_PER_RUN", "30"))  # keeps the free AI quota safe
AUTO_SEND = os.getenv("AUTO_SEND", "true").lower() == "true"
AUTO_SEND_MIN_SCORE = int(os.getenv("AUTO_SEND_MIN_SCORE", "75"))
AUTO_SEND_PER_DAY = int(os.getenv("AUTO_SEND_PER_DAY", "10"))
COMPANY_DRAFTS_PER_DAY = int(os.getenv("COMPANY_DRAFTS_PER_DAY", "5"))
NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL") or config.GMAIL_ADDRESS


def run(dry_run: bool = False) -> dict:
    candidates = sources.collect_all()
    new = [c for c in candidates if not db.jobs.find_one({"source_url": c["url"]})][:MAX_NEW_PER_RUN]
    print(f"{len(candidates)} listings found, {len(new)} new")

    dry_ids = []  # dry run: jobs are removed again at the end so the real run still sees them as new
    report = {"sent": [], "companies": [], "drafted": [], "apply_on_site": [], "skipped_risky": [], "low_score": 0, "errors": 0}
    for c in new:
        try:
            try:
                page = fetcher.fetch_text(c["url"])
            except Exception:
                page = f"{c['hint']}\nListing: {c['url']}"  # detail page unavailable: use listing text
            duplicate, job = pipeline.process_page(page, c["url"], c["source"])
            if duplicate or job is None:
                continue
            if dry_run:
                dry_ids.append(job["_id"])
            title = f"{job.get('title') or c['hint']} ({job.get('vessel_type') or '?'}, {job.get('salary') or 'salary n/a'})"
            if job["risk"]["level"] == "high":
                report["skipped_risky"].append(f"{title} - {'; '.join(job['risk']['flags'])}")
            elif job["score"] < MIN_SCORE:
                report["low_score"] += 1
            elif job.get("apply_email") and dry_run:
                ok, why = pipeline.auto_send_ok(job, AUTO_SEND_MIN_SCORE)
                report["sent" if ok else "drafted"].append(f"[{job['score']}] {title} -> {job['apply_email']} ({why})")
            elif job.get("apply_email"):
                app_doc = pipeline.make_application(job)
                ok, why = pipeline.auto_send_ok(job, AUTO_SEND_MIN_SCORE)
                if AUTO_SEND and ok and len(report["sent"]) < AUTO_SEND_PER_DAY:
                    pipeline.send_now(app_doc)
                    report["sent"].append(f"[{job['score']}] {title} -> {job['apply_email']}")
                else:
                    pipeline.to_gmail_draft(app_doc)
                    report["drafted"].append(f"[{job['score']}] {title} -> {job['apply_email']} (draft: {why})")
            else:
                report["apply_on_site"].append(f"[{job['score']}] {title}\n    {c['url']}")
        except Exception as e:
            report["errors"] += 1
            print(f"error on {c['url']}: {type(e).__name__}: {e}")

    if not dry_run:
        try:
            report["companies"] = companies.make_drafts(COMPANY_DRAFTS_PER_DAY)
        except Exception as e:
            report["errors"] += 1
            print(f"company drafts error: {type(e).__name__}: {e}")

    if dry_run:
        db.jobs.delete_many({"_id": {"$in": dry_ids}})
    print(report)
    if not dry_run and (report["sent"] or report["drafted"] or report["apply_on_site"] or report["companies"]):
        send_summary(report)
    return report


def send_summary(r: dict) -> None:
    lines = ["Assalam o Alaikum,", "", "Today's Bosun / deck job search results:", ""]
    if r.get("sent"):
        lines += [f"APPLIED AUTOMATICALLY ({len(r['sent'])}) - copy in Gmail 'Sent':"] + \
                 [f"  - {x}" for x in r["sent"]] + [""]
    if r["drafted"]:
        lines += [f"READY IN GMAIL DRAFTS ({len(r['drafted'])}) - open Drafts, check, press Send:"] + \
                 [f"  - {x}" for x in r["drafted"]] + [""]
    if r.get("companies"):
        lines += [f"GENERAL APPLICATIONS TO COMPANIES ({len(r['companies'])}) - in Gmail Drafts, check and press Send:"] + \
                 [f"  - {x}" for x in r["companies"]] + [""]
    if r["apply_on_site"]:
        lines += [f"APPLY ON WEBSITE ({len(r['apply_on_site'])}):"] + [f"  - {x}" for x in r["apply_on_site"]] + [""]
    if r["skipped_risky"]:
        lines += ["SKIPPED - looks like a scam (do NOT apply):"] + [f"  - {x}" for x in r["skipped_risky"]] + [""]
    lines += ["Never pay any recruitment fee.", "", "- Job Hunter"]
    msg = EmailMessage()
    msg["From"] = config.GMAIL_ADDRESS
    msg["To"] = NOTIFY_EMAIL
    msg["Subject"] = f"Job Hunter: {len(r.get('sent', []))} applied, {len(r['drafted']) + len(r.get('companies', []))} drafts ready, {len(r['apply_on_site'])} to apply on website"
    msg.set_content("\n".join(lines))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(config.GMAIL_ADDRESS, config.GMAIL_APP_PASSWORD)
        s.send_message(msg)  # goes only to our own NOTIFY_EMAIL, never to a recruiter
    print(f"summary emailed to {NOTIFY_EMAIL}")


if __name__ == "__main__":
    run(dry_run="--dry-run" in sys.argv)
