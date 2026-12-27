"""Keeps the CV and profile.json in our own MongoDB so the cloud run can use them
without ever putting them in GitHub.
  python -m app.private_store upload    (run once on the home PC, again after CV changes)
  python -m app.private_store restore   (run by GitHub Actions before the daily run)"""
import sys
from pathlib import Path

from bson.binary import Binary

from . import config, db

PROFILE = Path(__file__).parent / "profile.json"
store = db.db["private_files"]


def upload() -> None:
    for name, path in (("cv", config.CV_FILE), ("profile", PROFILE)):
        data = path.read_bytes()
        store.replace_one({"_id": name}, {"_id": name, "filename": path.name, "data": Binary(data)}, upsert=True)
        print(f"uploaded {name}: {path.name} ({len(data)} bytes)")


def restore() -> None:
    for name, path in (("cv", config.CV_FILE), ("profile", PROFILE)):
        doc = store.find_one({"_id": name})
        if not doc:
            sys.exit(f"{name} not found in database - run 'python -m app.private_store upload' at home first")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(doc["data"])
        print(f"restored {name} ({len(doc['data'])} bytes)")


if __name__ == "__main__":
    {"upload": upload, "restore": restore}[sys.argv[1]]()
