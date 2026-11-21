"""
Cấu hình dùng chung cho phần PHÂN TÍCH và GIAO DIỆN (không cần tài khoản NEO).

- Đường dẫn các thư mục của dự án
- Tham số điều chỉnh được: config/thong_so.json
- Luật HOSE: config/luat_hose.json
- Ngày nghỉ lễ: config/ngay_nghi.json

Thư mục dữ liệu mặc định là data/. Đặt biến môi trường NEO_DATA_DIR (hoặc dòng NEO_DATA_DIR trong .env)
để dùng thư mục khác, ví dụ data_mau/ chứa dữ liệu giả lập để thử giao diện.
"""

import hashlib
import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"

try:  # .env là tùy chọn với phần phân tích; chỉ đọc NEO_DATA_DIR nếu có
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", encoding="utf-8")
except Exception:  # noqa: BLE001
    pass


def data_dir() -> Path:
    p = Path(os.getenv("NEO_DATA_DIR", "data"))
    return p if p.is_absolute() else ROOT / p


def tong_hop_path() -> Path:
    return data_dir() / "tong_hop.sqlite"


def nhat_ky_path() -> Path:
    return data_dir() / "nhat_ky.sqlite"


def mo_hinh_dir() -> Path:
    return data_dir() / "mo_hinh"


def bao_cao_kiem_chung_dir() -> Path:
    return ROOT / "bao_cao_kiem_chung"


def log_dir() -> Path:
    return ROOT / "logs"


def _doc_json(ten: str) -> dict:
    return json.loads((CONFIG_DIR / ten).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def thong_so() -> dict:
    return _doc_json("thong_so.json")


@lru_cache(maxsize=1)
def luat() -> dict:
    return _doc_json("luat_hose.json")


@lru_cache(maxsize=1)
def ngay_nghi() -> frozenset[date]:
    return frozenset(date.fromisoformat(d) for d in _doc_json("ngay_nghi.json")["ngay"])


def la_ngay_giao_dich(d: date) -> bool:
    return d.weekday() < 5 and d not in ngay_nghi()


@lru_cache(maxsize=1)
def ma_bam_cau_hinh() -> str:
    """Mã băm của tham số + luật: ghi kèm mọi kết quả để biết kết quả được tính với cấu hình nào."""
    h = hashlib.sha1()
    for ten in ("thong_so.json", "luat_hose.json"):
        h.update((CONFIG_DIR / ten).read_bytes())
    return h.hexdigest()[:10]


def tham_so(nhom: str, khoa: str | None = None):
    v = thong_so()[nhom]
    return v if khoa is None else v[khoa]
