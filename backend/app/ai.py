import json
from datetime import date

from openai import OpenAI

from . import config

_client = OpenAI(api_key=config.LLM_API_KEY or "missing", base_url=config.LLM_BASE_URL)


def _chat_json(system: str, user: str) -> dict:
    resp = _client.chat.completions.create(
        model=config.LLM_MODEL,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return json.loads(resp.choices[0].message.content)


EXTRACT_SYSTEM = """You extract maritime job vacancy details from web page text.
Return JSON with exactly these keys (use null when not stated; never guess):
title, company, rank, vessel_type, salary, joining_date, contract_duration,
location, posted_date, requirements (list of strings), apply_email, apply_url,
appears_closed (true/false/null), mentions_fee_payment (true/false),
asks_for_id_documents_upfront (true/false), is_job_vacancy (true/false)."""


def extract_job(page_text: str, source_url: str | None) -> dict:
    user = f"Source URL: {source_url or 'n/a'}\n\nPage text:\n{page_text[:15000]}"
    return _chat_json(EXTRACT_SYSTEM, user)


MATCH_SYSTEM = """You compare a maritime vacancy with a seafarer profile.
Use ONLY facts in the profile. If the vacancy requires a certificate or experience
that the profile does not list, put it in "unverified_requirements" (do not assume
the candidate has it or lacks it). If the vacancy states an age limit, compare it with
private_for_matching.birth_year (today's date is given) and add a reason if it is exceeded.
Scoring guide: Bosun/Boatswain roles on bulk, container, general cargo or supply vessels
can reach 100. Able Seaman roles are a step down for him: maximum 75. If the vessel type
or requirements are not stated, maximum 70 and say what is missing in "reasons".
Return JSON:
{"score": 0-100, "rank_match": bool, "vessel_type_match": bool,
 "reasons": [strings], "unverified_requirements": [strings]}"""


def match_job(job: dict, profile: dict) -> dict:
    user = f"TODAY: {date.today().isoformat()}\n\nPROFILE:\n{json.dumps(profile, ensure_ascii=False)}\n\nVACANCY:\n{json.dumps(job, ensure_ascii=False, default=str)}"
    return _chat_json(MATCH_SYSTEM, user)


EMAIL_SYSTEM = """You write short, professional job application emails for a seafarer.
STRICT RULES:
- Use ONLY facts in the profile. Never invent certificates, courses, years, vessels or skills.
- Do not mention passport, CNIC, any ID numbers, age or date of birth.
- For years of experience use ONLY sea_time_years (actual sea time), never calendar years.
- Do not say he is "currently serving" or on board; his last contract ended on the last sea_service date.
- Do not promise availability or joining dates; say he is ready to discuss joining dates.
- Do not mention any certificate marked as possibly expired or not confirmed.
- Say the CV is attached.
- 120-200 words, polite, plain English.
Return JSON: {"subject": str, "body": str}"""


def draft_email(job: dict, profile: dict) -> dict:
    profile = {k: v for k, v in profile.items() if k != "private_for_matching"}
    user = f"PROFILE:\n{json.dumps(profile, ensure_ascii=False)}\n\nVACANCY:\n{json.dumps(job, ensure_ascii=False, default=str)}"
    return _chat_json(EMAIL_SYSTEM, user)
