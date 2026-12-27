import json
from datetime import date

from openai import OpenAI

from . import config

import os

from openai import APIStatusError, RateLimitError


def _routes() -> list[tuple[OpenAI, str]]:
    """Ordered (client, model) list. When one hits its free limit, the next is tried.
    1. main provider + main model
    2. same provider, other models (LLM_FALLBACK_MODELS) - on Groq each model has its own limit
    3. optional second provider (LLM2_BASE_URL / LLM2_API_KEY / LLM2_MODEL), e.g. another free API"""
    main = OpenAI(api_key=config.LLM_API_KEY or "missing", base_url=config.LLM_BASE_URL)
    routes = [(main, config.LLM_MODEL)]
    for m in filter(None, (x.strip() for x in os.getenv("LLM_FALLBACK_MODELS", "").split(","))):
        routes.append((main, m))
    if os.getenv("LLM2_API_KEY"):
        routes.append((OpenAI(api_key=os.environ["LLM2_API_KEY"], base_url=os.environ["LLM2_BASE_URL"]),
                       os.environ["LLM2_MODEL"]))
    return routes


_ROUTES = _routes()


def _chat_json(system: str, user: str) -> dict:
    last_err = None
    for client, model in _ROUTES:
        try:
            resp = client.chat.completions.create(
                model=model,
                temperature=0.2,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            )
            return json.loads(resp.choices[0].message.content)
        except RateLimitError as e:
            last_err = e
            print(f"[ai] {model}: free limit reached, trying next")
        except (APIStatusError, json.JSONDecodeError) as e:
            last_err = e
            print(f"[ai] {model}: {type(e).__name__}, trying next")
    raise RuntimeError(f"All AI routes failed: {last_err}")


EXTRACT_SYSTEM = """You extract maritime job vacancy details from web page text.
Return JSON with exactly these keys (use null when not stated; never guess):
title, company, rank, vessel_type, salary, joining_date, contract_duration,
location, posted_date, requirements (list of strings), apply_email, apply_url,
appears_closed (true/false/null), mentions_fee_payment (true/false),
asks_for_id_documents_upfront (true/false), is_job_vacancy (true/false).
mentions_fee_payment = true ONLY if the candidate is asked to pay money (fee, deposit, charges).
Statements like "no fees charged" or "we never ask for money" mean false.
asks_for_id_documents_upfront = true ONLY if copies of passport/ID/bank details are demanded
before any interview or offer; asking for a CV, sea service or certificates is false."""


def extract_job(page_text: str, source_url: str | None) -> dict:
    user = f"Source URL: {source_url or 'n/a'}\n\nPage text:\n{page_text[:15000]}"
    return _chat_json(EXTRACT_SYSTEM, user)


MATCH_SYSTEM = """You compare a maritime vacancy with a seafarer profile.
Use ONLY facts in the profile. If the vacancy requires a certificate or experience
that the profile does not list, put it in "unverified_requirements" (do not assume
the candidate has it or lacks it). If the vacancy states an age limit, compare it with
private_for_matching.birth_year (today's date is given) and add a reason if it is exceeded.
Scoring guide: Bosun/Boatswain roles on bulk, container, general cargo or supply vessels
can reach 100. Bosun on oil/chemical tankers up to 90 (he holds Tanker Endorsement and
Basic Oil & Chemical Tanker training). LNG/LPG gas carriers maximum 60 (no gas training listed).
Able Seaman roles are a step down for him: maximum 75. If the vessel type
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


_PLAIN = str.maketrans({"\u202f": " ", "\u00a0": " ", "\u2011": "-", "\u2010": "-", "\u2013": "-",
                        "\u2014": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def _plain(email: dict) -> dict:
    """Plain characters only, so the email looks right in every mail program."""
    return {k: (v.translate(_PLAIN) if isinstance(v, str) else v) for k, v in email.items()}


def draft_open_application(company: dict, profile: dict) -> dict:
    """General application to a company's crewing department (no specific vacancy)."""
    profile = {k: v for k, v in profile.items() if k != "private_for_matching"}
    job = {"company": company.get("name"), "note": "No specific vacancy. Ask to be considered for "
           "Bosun (or AB) positions on bulk carriers, container or general cargo ships, now or in future."}
    user = f"PROFILE:\n{json.dumps(profile, ensure_ascii=False)}\n\nCOMPANY:\n{json.dumps(job, ensure_ascii=False)}"
    return _plain(_chat_json(EMAIL_SYSTEM, user))


def draft_email(job: dict, profile: dict) -> dict:
    profile = {k: v for k, v in profile.items() if k != "private_for_matching"}
    user = f"PROFILE:\n{json.dumps(profile, ensure_ascii=False)}\n\nVACANCY:\n{json.dumps(job, ensure_ascii=False, default=str)}"
    return _plain(_chat_json(EMAIL_SYSTEM, user))
