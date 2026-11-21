"""
Mức bình thường: xếp hạng một chỉ số so với ba mốc (đặc tả mục 11).

  M1 lịch sử của chính mã, cùng khung giờ, trong N phiên ĐẠT gần nhất TRƯỚC ngày đang xét
  M2 chính phiên hôm nay, các phút đã qua
  M3 các mã khác cùng lúc

Điểm trục = hạng phân vị đã xoay hướng sao cho số cao luôn bất lợi cho người đặt lệnh.
Mốc quyết định điểm: M1 nếu đủ mẫu, không thì M2 (chính mã, các phút đã qua hôm nay), không thì M3, không thì xám.
M2 đứng trước M3 vì so một mã với CHÍNH NÓ có ý nghĩa hơn so với mã khác: ví dụ độ sâu sổ lệnh của mã thanh khoản cao
luôn "mỏng" so với giá trị giao dịch của nó khi xếp cạnh các mã nhỏ, nên M3 làm mã lớn nào cũng bị báo mỏng.
"""

from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from src import cau_hinh as CH

# hướng: +1 = giá trị cao là bất lợi; -1 = giá trị thấp là bất lợi
HUONG = {"spread_pct": +1, "spread_tick": +1, "sau3_doi_ung": -1, "bien_dong_5p": +1, "cach_bien_tick": -1, "gt_khop": -1}
TEN = {"spread_pct": "Spread (%)", "spread_tick": "Spread (bước giá)", "sau3_doi_ung": "Độ sâu 3 bước phía đối ứng (đồng)",
       "bien_dong_5p": "Biến động 5 phút (%)", "cach_bien_tick": "Khoảng cách đến trần/sàn (bước giá)",
       "gt_khop": "Giá trị khớp mỗi phút (đồng)"}


def hang_phan_vi(x: float, mau) -> float | None:
    """100 × (số < x + 0,5 × số = x) / n. Trả None nếu không có mẫu hoặc x thiếu."""
    a = np.asarray(mau, dtype=float)
    a = a[~np.isnan(a)]
    if x is None or (isinstance(x, float) and np.isnan(x)) or a.size == 0:
        return None
    return float(100 * ((a < x).sum() + 0.5 * (a == x).sum()) / a.size)


def diem_tu_hang(hang: float | None, ten: str) -> float | None:
    if hang is None:
        return None
    return hang if HUONG[ten] > 0 else 100 - hang


def mau_sac(diem: float | None) -> str:
    if diem is None:
        return "xam"
    m = CH.thong_so()["mau"]
    if diem >= m["do_tu"]:
        return "do"
    if diem >= m["vang_tu"]:
        return "vang"
    return "xanh"


@dataclass
class KetQuaMoc:
    ten: str
    gia_tri: float | None
    hang: dict = field(default_factory=dict)     # {"M1": (hạng, n), ...}
    diem: float | None = None
    moc_dung: str | None = None
    mau: str = "xam"
    ghi_chu: str = ""

    def to_dict(self) -> dict:
        return {"ten": self.ten, "gia_tri": self.gia_tri, "hang": self.hang, "diem": self.diem,
                "moc_dung": self.moc_dung, "mau": self.mau, "ghi_chu": self.ghi_chu}


def _cot_phut(ten: str, chieu: str) -> str:
    if ten == "spread_pct":
        return "spread_pct_tv"
    if ten == "spread_tick":
        return "spread_tick_tv"
    if ten == "sau3_doi_ung":
        return "sau3_ban_tv" if chieu == "MUA" else "sau3_mua_tv"
    if ten == "bien_dong_5p":
        return "bien_dong_5p"
    if ten == "cach_bien_tick":
        return "cach_tran_tick" if chieu == "MUA" else "cach_san_tick"
    if ten == "gt_khop":
        return "gt_khop"
    raise KeyError(ten)


class KhoMoc:
    """Đọc mốc M1 từ tong_hop.sqlite (có bộ nhớ đệm)."""

    def __init__(self, conn_th):
        self.conn = conn_th
        self._phien: dict = {}
        self._cache: dict = {}

    def phien_truoc(self, ngay: date) -> list[str]:
        if ngay not in self._phien:
            n = CH.tham_so("moc", "m1_so_phien")
            rows = self.conn.execute("SELECT ngay FROM phien WHERE trang_thai='DAT' AND ngay < ? "
                                     "ORDER BY ngay DESC LIMIT ?", (ngay.isoformat(), n)).fetchall()
            self._phien[ngay] = [r[0] for r in rows]
        return self._phien[ngay]

    def phut_lich_su(self, symbol: str, khung: str | None, ngay: date) -> pd.DataFrame:
        key = (symbol, khung, ngay)
        if key not in self._cache:
            ds = self.phien_truoc(ngay)
            if not ds or khung is None:
                self._cache[key] = pd.DataFrame()
            else:
                q = ("SELECT p.* FROM phut p JOIN ngay_ma m ON p.ngay=m.ngay AND p.symbol=m.symbol "
                     f"WHERE p.symbol=? AND p.khung=? AND m.du_phu=1 AND p.ngay IN ({','.join('?' * len(ds))})")
                self._cache[key] = pd.read_sql_query(q, self.conn, params=[symbol, khung, *ds])
        return self._cache[key]

    def gt_khop_ngay_tb(self, symbol: str, ngay: date) -> float | None:
        ds = self.phien_truoc(ngay)
        if not ds:
            return None
        r = self.conn.execute(f"SELECT AVG(tong_gt) FROM ngay_ma WHERE symbol=? AND ngay IN "
                              f"({','.join('?' * len(ds))})", [symbol, *ds]).fetchone()
        return r[0] if r and r[0] else None

    def ho_so_khung(self, symbol: str, ngay: date) -> pd.DataFrame:
        """Trung vị theo khung của các phiên M1 (dùng cho dự báo B2 và bản đồ nhiệt)."""
        ds = self.phien_truoc(ngay)
        if not ds:
            return pd.DataFrame()
        q = (f"SELECT * FROM khung WHERE symbol=? AND ngay IN ({','.join('?' * len(ds))})")
        k = pd.read_sql_query(q, self.conn, params=[symbol, *ds])
        if k.empty:
            return k
        return k.groupby("khung").median(numeric_only=True)


def danh_gia(ten: str, x: float | None, chieu: str, symbol: str, khung: str | None, ngay: date,
             kho: KhoMoc | None, phut_hom_nay: pd.DataFrame | None, gia_tri_cac_ma: dict | None) -> KetQuaMoc:
    """Xếp hạng giá trị x của chỉ số `ten` theo ba mốc."""
    cfg = CH.thong_so()["moc"]
    kq = KetQuaMoc(ten, None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x))
    cot = _cot_phut(ten, chieu)
    # M1
    if kho is not None:
        ls = kho.phut_lich_su(symbol, khung, ngay)
        so_phien = ls["ngay"].nunique() if len(ls) else 0
        mau = ls[cot].values if len(ls) and cot in ls else np.array([])
        h = hang_phan_vi(kq.gia_tri, mau)
        n = int(np.sum(~np.isnan(np.asarray(mau, dtype=float)))) if len(mau) else 0
        if h is not None:
            kq.hang["M1"] = (h, n, so_phien)
        du_m1 = h is not None and so_phien >= cfg["m1_toi_thieu_phien"] and n >= cfg["m1_toi_thieu_mau"]
    else:
        du_m1 = False
    # M2
    du_m2 = False
    if phut_hom_nay is not None and len(phut_hom_nay) and cot in phut_hom_nay:
        v = phut_hom_nay[cot].dropna().values
        h = hang_phan_vi(kq.gia_tri, v)
        if h is not None and len(v) >= cfg["m2_toi_thieu_phut"]:
            kq.hang["M2"] = (h, len(v), 1)
            du_m2 = True
    # M3
    du_m3 = False
    if gia_tri_cac_ma:
        v = np.array([g for s, g in gia_tri_cac_ma.items() if s != symbol and g is not None], dtype=float)
        v = v[~np.isnan(v)]
        x3 = gia_tri_cac_ma.get(symbol, kq.gia_tri)
        h = hang_phan_vi(x3, v)
        if h is not None:
            kq.hang["M3"] = (h, len(v), 1)
            du_m3 = len(v) >= cfg["m3_toi_thieu_ma"]
    if du_m1:
        kq.moc_dung = "M1"
    elif du_m2:
        kq.moc_dung = "M2"
        kq.ghi_chu = "so với các phút đã qua hôm nay của chính mã (chưa đủ lịch sử nhiều phiên)"
    elif du_m3:
        kq.moc_dung = "M3"
        kq.ghi_chu = "so với các mã khác (chưa đủ lịch sử của mã)"
    else:
        kq.ghi_chu = "chưa đủ dữ liệu để so sánh"
    if kq.moc_dung:
        kq.diem = diem_tu_hang(kq.hang[kq.moc_dung][0], ten)
    kq.mau = mau_sac(kq.diem)
    return kq
