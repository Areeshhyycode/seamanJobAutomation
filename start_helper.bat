@echo off
cd /d "%~dp0backend"
echo Seaman Job Helper backend chal raha hai. Is window ko khula rehne dein.
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
