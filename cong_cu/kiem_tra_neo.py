"""
KIỂM THỬ NEO API: chạy trước khi thu thập dữ liệu thật.

Chạy (tại thư mục dự án):
    py cong_cu/kiem_tra_neo.py

Mất khoảng 2–3 phút. Chương trình:
  1. Đăng nhập
  2. Gọi thử 11 API dữ liệu thị trường (gồm thử giới hạn 10 mã, lấy toàn HOSE)
  3. Ghi lại cấu trúc dữ liệu trả về (tên trường, kiểu, ví dụ)
  4. Gọi thử các API tài khoản (chỉ ghi số bản ghi, không ghi giá trị)
  5. Đo dữ liệu thay đổi nhanh cỡ nào (30 giây)
  6. Thử WebSocket theo 6 cách (gồm chạy đúng code mẫu Python của tài liệu), nếu xác thực được thì nghe 30 giây
Kết quả: thư mục ket_qua_kiem_thu/ (báo cáo .md an toàn để gửi cho người khác xem).

Tùy chọn:
    --bo-qua-tai-khoan     không gọi API tài khoản
    --do-tan-suat N        số giây đo tần suất (mặc định 30; 0 = bỏ qua)
    --nghe-ws N            số giây nghe WebSocket khi xác thực được (mặc định 30)
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))  # chạy được bằng: py cong_cu/<tên>.py

import argparse
import asyncio

from src.thu_thap.kiem_tra_neo import ProbeOptions, run_probe
from src.ket_noi.neo.config import load_settings
from src.ket_noi.neo.logs import setup_logging


def main() -> None:
    p = argparse.ArgumentParser(description="Kiểm thử NEO API")
    p.add_argument("--bo-qua-tai-khoan", action="store_true")
    p.add_argument("--do-tan-suat", type=int, default=30)
    p.add_argument("--nghe-ws", type=int, default=30)
    p.add_argument("--ws-tat-ca", action="store_true", help="Thử đủ 6 cách WebSocket kể cả khi đã thành công")
    p.add_argument("--khong-kiem-tra-ip", action="store_true")
    a = p.parse_args()
    settings = load_settings()
    import logging
    setup_logging(settings.log_dir, "kiem_thu", console_level=logging.WARNING)
    asyncio.run(run_probe(settings, ProbeOptions(
        accounts=not a.bo_qua_tai_khoan, poll_seconds=a.do_tan_suat, ws_listen_seconds=a.nghe_ws,
        ws_all_variants=a.ws_tat_ca, check_ip=not a.khong_kiem_tra_ip)))


if __name__ == "__main__":
    main()
