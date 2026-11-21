@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Mo giao dien voi DU LIEU GIA LAP trong thu muc data_mau (tao bang: py cong_cu\phan_tich.py --tao-du-lieu-mau 10)
set NEO_DATA_DIR=data_mau
if not exist data_mau (
  echo Chua co du lieu gia lap. Dang tao 10 ngay, mat khoang 5-8 phut...
  py cong_cu\phan_tich.py --tao-du-lieu-mau 10
)
if not exist data_mau\ssi_lich_su.sqlite (
  echo Chua co lich su gia lap dang SSI. Dang tao, mat khoang 1 phut...
  py cong_cu\phan_tich.py --tao-lich-su-mau
)
py -m streamlit run app.py --server.address localhost --server.port 8502 --browser.gatherUsageStats false
pause
