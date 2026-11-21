"""
RỦI RO DANH MỤC ẢO: tập trung (HHI), VaR/ES lịch sử 1 ngày, thời gian thanh lý.

Chỉ dùng lịch sử SSI các phiên TRƯỚC ngày đang mô phỏng (không nhìn trước). Không phải khuyến nghị đầu tư.

  HHI   = Σ wᵢ², wᵢ = giá trị mã i / tổng giá trị cổ phiếu. 1/HHI = số mã "hiệu dụng". HHI ngành: cùng công thức
          với w là tỷ trọng từng ngành (ngành của SSI masterdata; mã chưa có ngành tính là một nhóm riêng).
  Tiền mặt = tiền mặt / tổng tài sản ảo.
          Ngưỡng đọc theo thông lệ cạnh tranh (DOJ/FTC 2010, thang 0–1): < 0,15 phân tán, 0,15–0,25 vừa, > 0,25 tập trung.
  VaR   = lỗ 1 ngày không bị vượt quá ở mức tin cậy α, mô phỏng lịch sử (Jorion 2007): áp lợi suất ngày thật của
          từng mã trong N phiên gần nhất lên giá trị đang nắm hôm nay, lấy phân vị (1 − α) của lãi/lỗ danh mục.
          ES (Expected Shortfall) = lỗ trung bình trong các ngày tệ hơn VaR (Artzner và cộng sự 1999).
  Thanh lý = KL đang nắm / (tỷ lệ tham gia × KL khớp trung bình ngày ADV), tính bằng phiên; danh mục = mã lâu nhất.
          Bán vượt tỷ lệ tham gia ~10–25% ADV thường làm giá xấu đi rõ (Almgren và Chriss 2000; Kissell 2013).
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS


def _hom_qua(ngay: str) -> str:
    return (pd.Timestamp(str(ngay)[:10]) - pd.Timedelta(days=1)).date().isoformat()


@lru_cache(maxsize=512)
def _loi_suat(symbol: str, ngay: str, n: int) -> pd.Series:
    d = LS.nen_ngay(symbol, so_ngay=n + 1, den=_hom_qua(ngay))
    return d.set_index("ngay")["c"].astype(float).pct_change().dropna() if len(d) > 1 else pd.Series(dtype=float)


@lru_cache(maxsize=512)
def _adv(symbol: str, ngay: str, n: int) -> float | None:
    d = LS.nen_ngay(symbol, so_ngay=n, den=_hom_qua(ngay))
    v = d["v"].astype(float) if len(d) else pd.Series(dtype=float)
    return float(v.mean()) if len(v) and v.mean() > 0 else None


@lru_cache(maxsize=1)
def _nganh() -> dict:
    d = LS.dm_ma()
    return dict(zip(d["symbol"], d["nganh"])) if len(d) else {}


def muc_tap_trung(hhi: float | None) -> str:
    if hhi is None:
        return "—"
    return "phân tán" if hhi < 0.15 else "vừa" if hhi <= 0.25 else "tập trung"


def tinh(vi_the: dict, tai_san: float, ngay: str) -> dict | None:
    """`vi_the`: {mã: (KL đang nắm, giá hiện tại)}. `tai_san`: tổng tài sản ảo (tiền + cổ phiếu). None khi không nắm gì."""
    cfg = CH.thong_so()["rui_ro"]
    gt = {m: kl * gia for m, (kl, gia) in vi_the.items() if kl > 0 and gia}
    tong = sum(gt.values())
    if tong <= 0:
        return None
    w = {m: v / tong for m, v in gt.items()}
    hhi = float(sum(x * x for x in w.values()))
    ng = _nganh()
    wn: dict = {}
    for m, x in w.items():
        k = ng.get(m) or f"chưa phân ngành: {m}"
        wn[k] = wn.get(k, 0) + x
    hhi_ng = float(sum(x * x for x in wn.values()))
    out = {"hhi_nganh": hhi_ng, "muc_nganh": muc_tap_trung(hhi_ng), "nganh_lon_nhat": max(wn, key=wn.get),
           "ty_trong_nganh_lon_nhat_pct": 100 * max(wn.values()), "hhi": hhi, "so_ma_hieu_dung": 1 / hhi, "muc": muc_tap_trung(hhi),
           "ma_lon_nhat": max(w, key=w.get), "ty_trong_lon_nhat_pct": 100 * max(w.values()),
           "ty_trong_cp_pct": 100 * tong / tai_san if tai_san else None,
           "ty_trong_tien_pct": 100 * (1 - tong / tai_san) if tai_san else None,
           "var": None, "es": None, "var_pct": None, "so_phien_var": 0, "thieu_lich_su": []}

    # VaR / ES mô phỏng lịch sử: chỉ các phiên mọi mã đều có giá
    r = {m: _loi_suat(m, str(ngay)[:10], cfg["var_so_phien"]) for m in gt}
    out["thieu_lich_su"] = [m for m, s in r.items() if len(s) < cfg["var_toi_thieu_phien"]]
    co = {m: s for m, s in r.items() if m not in out["thieu_lich_su"]}
    if co:
        R = pd.concat(co, axis=1, join="inner").tail(cfg["var_so_phien"])
        if len(R) >= cfg["var_toi_thieu_phien"]:
            pnl = R.values @ np.array([gt[m] for m in R.columns])
            q = np.quantile(pnl, 1 - cfg["var_muc_pct"] / 100)
            out.update(var=float(-q), es=float(-pnl[pnl <= q].mean()), var_pct=float(-100 * q / tong),
                       so_phien_var=int(len(R)), gt_co_var=float(sum(gt[m] for m in R.columns)))

    # thời gian thanh lý
    tg = cfg["ty_le_tham_gia_pct"] / 100
    thanh_ly = {}
    for m, (kl, _) in vi_the.items():
        if kl > 0 and m in gt:
            adv = _adv(m, str(ngay)[:10], cfg["adv_so_phien"])
            thanh_ly[m] = (kl / (tg * adv)) if adv else None
    out["thanh_ly"] = thanh_ly
    co_tl = {m: v for m, v in thanh_ly.items() if v is not None}
    out["thanh_ly_max"] = max(co_tl.values()) if co_tl else None
    out["ma_kho_ban"] = max(co_tl, key=co_tl.get) if co_tl else None
    return out


def tu_tai_khoan(tk, ngay: str) -> dict | None:
    return tinh({m: (v.tong, v.gia_hien) for m, v in tk.vi_tri.items()}, tk.tai_san, ngay)
