@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo Dang mo giao dien tai http://localhost:8501 ... (dong cua so nay de tat)
py -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
if errorlevel 1 python -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
pause
