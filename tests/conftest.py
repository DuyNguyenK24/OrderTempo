"""
Dữ liệu dùng chung cho kiểm thử phần phân tích và giao diện:
một thư mục tạm với 6 ngày DỮ LIỆU GIẢ LẬP nhỏ (4 mã vai VN30 + 2 mã khác), đã tổng hợp,
kèm 40 phiên lịch sử giả lập dạng SSI (nến phút, tổng hợp ngày) cho phòng tập cắt lỗ và bối cảnh.
"""

import os
from datetime import date
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture(scope="session")
def du_lieu_nho(tmp_path_factory) -> Path:
    thu = tmp_path_factory.mktemp("du_lieu_nho")
    os.environ["NEO_DATA_DIR"] = str(thu)
    from src.du_lieu.gia_lap import KHAC_GIA, VN30_GIA, _lam_tron, _ngay_giao_dich, sinh_mot_ngay
    from src.phan_tich.thi_truong import tong_hop as T

    rng = np.random.default_rng(11)
    vn30, khac = VN30_GIA[:4], KHAC_GIA[:2]
    gia = {s: _lam_tron(float(rng.uniform(9_000, 60_000))) for s in vn30 + khac}
    tk = {s: 6.0 if s in vn30 else 1.0 for s in vn30 + khac}
    for d in _ngay_giao_dich(date(2026, 10, 30), 6):
        gia = sinh_mot_ngay(thu, d, rng, gia, vn30, khac, giay_vn30=5, thanh_khoan=tk)
    T.cap_nhat_tat_ca(None, bao=lambda m: None)
    from src.du_lieu.gia_lap_lich_su import sinh_lich_su
    sinh_lich_su(thu, so_ngay=40, bao_tien_do=lambda m: None)
    yield thu


@pytest.fixture(autouse=True)
def _ro_vn30_nho(monkeypatch):
    """Dữ liệu thử dùng rổ VN30 vài mã; ứng dụng thật đòi ≥ 20 mã (xem lich_su.VN30_MIN)."""
    from src.du_lieu import lich_su as LS
    monkeypatch.setattr(LS, "VN30_MIN", 1)
