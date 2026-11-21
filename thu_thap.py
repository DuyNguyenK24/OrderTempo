"""
BỘ GHI DỮ LIỆU THỊ TRƯỜNG (chạy mỗi ngày giao dịch).

Cách dùng thường ngày (tại thư mục dự án):
    py thu_thap.py
  - Chạy trước 08:55: chương trình chờ đến 08:55 rồi tự bắt đầu.
  - Ghi đến 15:05 rồi tự dừng, tự tạo báo cáo chất lượng trong thư mục bao_cao_chat_luong/.
  - Sau khi dừng: cập nhật lịch sử SSI (tai_lich_su.py, nếu .env có khóa SSI) rồi chạy phân tích cuối ngày.
  - Chạy sau 15:05 hoặc cuối tuần: không thu sổ lệnh (đã hết phiên), chỉ cập nhật lịch sử SSI rồi thoát.
  - Muốn dừng sớm: bấm Ctrl+C (dữ liệu đã ghi vẫn được giữ).

Tùy chọn:
    py thu_thap.py --chay-ngay --toi-da-phut 5     chạy thử ngay 5 phút (bỏ qua chờ 08:55)
    py thu_thap.py --che-do rest                   ép dùng REST (không thử WebSocket)
    py thu_thap.py --bao-cao 2026-11-03            tạo lại báo cáo chất lượng cho một ngày
    py thu_thap.py --khong-phan-tich               không tự chạy cập nhật lịch sử SSI và phân tích sau khi dừng
    py thu_thap.py --khong-ssi                     không mở luồng khớp lệnh SSI trong phiên
    py thu_thap.py --nguon ssi                     ghi trực tiếp từ SSI (không dùng NEO)

Nguồn (--nguon tu_dong, mặc định): .env có tài khoản NEO thì dùng NEO (đề tài yêu cầu), kèm luồng khớp lệnh SSI;
không có tài khoản NEO, hoặc NEO từ chối đăng nhập (sai IP, hết quyền) -> ghi trực tiếp từ SSI FastConnect
(chỉ cần SSI_API_KEY/SSI_API_SECRET, không cần IP tĩnh). Hai nguồn ghi cùng định dạng file ngày.
"""

import argparse
import asyncio
import logging
import os
import sys
from datetime import time
from pathlib import Path

from src.du_lieu.quality import write_report
from src.ket_noi.neo.config import ROOT, load_settings
from src.ket_noi.neo.logs import setup_logging
from src.thu_thap.collector import RunOptions, run_collector

log = logging.getLogger("neo.thu_thap")


def main() -> None:
    p = argparse.ArgumentParser(description="Bộ ghi dữ liệu thị trường NEO API")
    p.add_argument("--chay-ngay", action="store_true", help="Bắt đầu ngay, không chờ 08:55")
    p.add_argument("--dung-luc", default="15:05", help="Giờ tự dừng (giờ Việt Nam), mặc định 15:05")
    p.add_argument("--toi-da-phut", type=float, default=None, help="Dừng sau N phút (để chạy thử)")
    p.add_argument("--che-do", choices=["auto", "ws", "rest"], help="Ghi đè NEO_MODE trong .env")
    p.add_argument("--bao-cao", metavar="YYYY-MM-DD", help="Chỉ tạo lại báo cáo chất lượng cho ngày này")
    p.add_argument("--khong-phan-tich", action="store_true", help="Không chạy phân tích cuối ngày sau khi dừng")
    p.add_argument("--khong-ssi", action="store_true", help="Không mở luồng khớp lệnh SSI")
    p.add_argument("--nguon", choices=["tu_dong", "neo", "ssi"], default="tu_dong",
                   help="Nguồn trực tiếp: tu_dong (NEO nếu có tài khoản, không thì SSI), neo, ssi")
    a = p.parse_args()

    settings = load_settings(require_login=a.nguon == "neo" and not a.bao_cao)
    log_file = setup_logging(settings.log_dir, "thu_thap")

    if a.bao_cao:
        db = settings.data_dir / f"{a.bao_cao}.sqlite"
        if not db.exists():
            sys.exit(f"Không có tệp {db}")
        out, m = write_report(db, ROOT / "bao_cao_chat_luong")
        print(out.read_text(encoding="utf-8"))
        return

    if a.che_do:
        from dataclasses import replace
        settings = replace(settings, mode=a.che_do)

    _giu_may_thuc()
    opts = RunOptions(run_now=a.chay_ngay, stop_at=time.fromisoformat(a.dung_luc),
                      max_minutes=a.toi_da_phut, ssi=not a.khong_ssi)
    log.info("Bộ ghi dữ liệu khởi động. Nhật ký: %s", log_file)
    try:
        path = asyncio.run(_chay(settings, opts, a.nguon))
        if not a.khong_phan_tich:
            _lich_su_ssi()                       # luôn cập nhật SSI, kể cả khi chạy ngoài giờ
        if path and Path(path).exists():
            log.info("Xong. Dữ liệu: %s", Path(path))
            if not a.khong_phan_tich:
                _phan_tich_cuoi_ngay(Path(path))
            _luu_github()
    except KeyboardInterrupt:
        log.info("Đã dừng bằng Ctrl+C. Dữ liệu đã ghi được giữ nguyên.")


async def _chay(settings, opts: RunOptions, nguon: str) -> Path | None:
    from src.thu_thap.thu_ssi import chay_ssi
    ssi = lambda: chay_ssi(settings.data_dir, run_now=opts.run_now, stop_at=opts.stop_at,  # noqa: E731
                           max_minutes=opts.max_minutes, now=opts.now, report_dir=opts.report_dir)
    co_neo = bool(settings.username and settings.password)
    if nguon == "ssi" or (nguon == "tu_dong" and not co_neo):
        log.info("Nguồn trực tiếp: SSI FastConnect" + ("" if co_neo else " (máy này không có tài khoản NEO)"))
        return await ssi()
    try:
        return await run_collector(settings, opts)
    except SystemExit as e:
        if nguon == "neo":
            raise
        log.warning("NEO không dùng được (%s). Chuyển sang ghi trực tiếp từ SSI.", e)
        return await ssi()


def _luu_github() -> None:
    """Có GITHUB_TOKEN: lưu phiên vừa ghi lên du_lieu_goc/ trên GitHub ngay khi dừng ghi, không chờ ai mở trang (bản
    chạy trên mạng mất dữ liệu khi máy chủ khởi động lại)."""
    from src.du_lieu import goi_du_lieu as GD          # nạp cả .env (src/cau_hinh.py) trước khi đọc khóa
    if not os.getenv("GITHUB_TOKEN"):
        return
    try:
        GD.len_github(bao=log.info)
    except Exception as e:  # noqa: BLE001
        log.warning("Chưa lưu được phiên lên GitHub (%s); giao diện sẽ tự thử lại ngoài giờ.", type(e).__name__)


def _giu_may_thuc() -> None:
    """Windows: không cho máy tự ngủ lại trong lúc đang thu thập (hết tác dụng khi chương trình thoát).
    Không ngăn tắt màn hình."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        log.info("Đã yêu cầu Windows không cho máy ngủ trong lúc thu thập.")
    except Exception:  # noqa: BLE001
        log.warning("Không đặt được chế độ giữ máy thức; kiểm tra cài đặt Sleep của Windows.")


def _lich_su_ssi() -> None:
    """Cập nhật lịch sử SSI của ngày (nến, tổng hợp, khối ngoại, tự doanh...) ở tiến trình riêng."""
    import subprocess
    from src.ket_noi.ssi.config import load_ssi_settings
    if not load_ssi_settings().co_khoa:
        log.info("Chưa có khóa SSI trong .env: bỏ qua cập nhật lịch sử SSI.")
        return
    log.info("Cập nhật lịch sử SSI ...")
    r = subprocess.run([sys.executable, str(ROOT / "cong_cu" / "tai_lich_su.py")], cwd=ROOT)
    if r.returncode not in (0, 3):
        log.warning("Cập nhật lịch sử SSI lỗi (mã %s). Chạy lại tay: py cong_cu/tai_lich_su.py", r.returncode)


def _phan_tich_cuoi_ngay(path: Path) -> None:
    """Gọi phan_tich.py ở tiến trình riêng: lỗi phân tích không ảnh hưởng dữ liệu đã thu."""
    import subprocess
    ngay = path.stem
    log.info("Chạy phân tích cuối ngày cho %s ...", ngay)
    r = subprocess.run([sys.executable, str(ROOT / "cong_cu" / "phan_tich.py"), "--cuoi-ngay", ngay], cwd=ROOT)
    if r.returncode != 0:
        log.warning("Phân tích cuối ngày lỗi (mã %s). Chạy lại tay: py cong_cu/phan_tich.py --cuoi-ngay %s", r.returncode, ngay)


if __name__ == "__main__":
    main()
