# seamanJobAutomation

Maritime job hunter: reads vacancies, scores them against a seafarer profile with AI,
flags scams (fee requests, ID documents up front), and prepares Gmail drafts with the CV.
Drafts only: a human reviews and presses Send.

Stack (free tier): FastAPI, MongoDB Atlas M0, Groq API, Gmail App Password (IMAP drafts).

## Setup
```
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env                       # fill in keys
copy app\profile.example.json app\profile.json  # fill from CV
uvicorn app.main:app --reload                # open http://localhost:8000/docs
```

Personal data (`.env`, `profile.json`, `private/` CV folder) is git-ignored and must never be committed.

## Browser extension (website applications)
1. Double-click `start_helper.bat` (keep the window open).
2. Chrome -> `chrome://extensions` -> Developer mode ON -> Load unpacked -> choose the `extension` folder.
3. Click the extension icon: matched jobs are listed. Open a job, log in, open its application form,
   click **Fill this page's form**. Check everything and press Submit yourself, then **Mark applied**.
The filler never touches passport / CNIC / date-of-birth / bank fields and never clicks Submit.
