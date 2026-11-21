@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo Cai dat thu vien Python cho du an...
py -m pip install -r requirements.txt
if errorlevel 1 python -m pip install -r requirements.txt
if not exist data mkdir data
if not exist logs mkdir logs
if not exist .env (
  copy .env.example .env >nul
  echo Da tao file .env. Mo file nay bang Notepad va dien NEO_USERNAME, NEO_PASSWORD neu ban co tai khoan NEO.
)
echo.
echo Xong. Mo giao dien: nhay dup windows\mo_giao_dien.bat
pause
