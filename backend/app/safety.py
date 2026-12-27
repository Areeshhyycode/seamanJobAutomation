"""Rule-based scam / risk checks. Under MLC 2006 (Reg. 1.4) seafarers must not
be charged for recruitment or placement, so any fee request is a red flag."""
import hashlib
import re

FEE_PATTERNS = [
    r"registration fee", r"processing fee", r"visa fee", r"service charge",
    r"pay (?:a |the )?(?:fee|deposit|amount)", r"advance payment", r"security deposit",
    r"training fee", r"medical fee.*pay", r"western union", r"moneygram", r"easypaisa", r"jazzcash",
]
ID_PATTERNS = [r"passport copy", r"cnic", r"send (?:your )?passport", r"bank details", r"seaman book copy"]
FREE_MAIL = ("gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "mail.ru")


def risk_check(page_text: str, job: dict) -> dict:
    text = page_text.lower()
    flags = []
    if job.get("mentions_fee_payment") or any(re.search(p, text) for p in FEE_PATTERNS):
        flags.append("Mentions paying a fee/deposit (seafarers must never pay recruitment fees)")
    if job.get("asks_for_id_documents_upfront") or any(re.search(p, text) for p in ID_PATTERNS):
        flags.append("Asks for passport/CNIC/ID documents up front")
    email = (job.get("apply_email") or "").lower()
    if email.endswith(FREE_MAIL):
        flags.append(f"Recruiter uses a free email address ({email}) - verify the agency")
    if job.get("appears_closed"):
        flags.append("Vacancy may be closed or expired")
    level = "high" if any("fee" in f or "passport" in f for f in flags) else ("medium" if flags else "low")
    return {"level": level, "flags": flags}


def dedupe_key(job: dict, url: str | None) -> str:
    parts = [
        (job.get("company") or "").strip().lower(),
        (job.get("title") or job.get("rank") or "").strip().lower(),
        (job.get("apply_email") or job.get("apply_url") or url or "").strip().lower(),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()
