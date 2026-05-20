@echo off
setlocal

echo Starting EduSphere backend and frontend...

start "EduSphere Backend" cmd /k "cd /d %~dp0backend && if exist venv\Scripts\activate.bat (call venv\Scripts\activate.bat) && python app.py"
start "EduSphere Frontend" cmd /k "cd /d %~dp0frontend && python server.py 3000"

echo Services launched:
echo - Backend:  http://localhost:5000/api
echo - Frontend: http://localhost:3000

endlocal
 