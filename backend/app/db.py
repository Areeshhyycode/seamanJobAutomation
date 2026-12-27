from datetime import datetime, timezone

from bson import ObjectId
from pymongo import ASCENDING, MongoClient

from . import config

client = MongoClient(config.MONGODB_URI)
db = client[config.MONGODB_DB]

jobs = db["jobs"]
applications = db["applications"]

jobs.create_index([("dedupe_key", ASCENDING)], unique=True)
applications.create_index([("job_id", ASCENDING)], unique=True)


def now() -> datetime:
    return datetime.now(timezone.utc)


def oid(s: str) -> ObjectId:
    return ObjectId(s)


def clean(doc: dict | None) -> dict | None:
    """Make a Mongo document JSON-serialisable."""
    if doc is None:
        return None
    out = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            v = str(v)
        out["id" if k == "_id" else k] = v
    return out
