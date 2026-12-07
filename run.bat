@echo off
cd /d "%~dp0"
if not exist venv py -m venv venv || python -m venv venv
call venv\Scripts\activate
pip install -r requirements.txt
start "" cmd /c "timeout /t 10 >nul & start http://127.0.0.1:8000"
python app.py
pause
