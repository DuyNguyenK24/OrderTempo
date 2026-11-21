"""
BỐI CẢNH LỊCH SỬ của một mã tại một thời điểm — so với CHÍNH MÃ ĐÓ trong quá khứ (nến 1 phút SSI).

Không dự báo giá. Chỉ trả lời "lúc này có bình thường không" và "mức giá này thường có được chạm không":
  - ho_so_gio      : mỗi khung 15 phút thường chiếm bao nhiêu % khối lượng ngày, biến động bao nhiêu
  - bat_thuong     : khối lượng lũy kế và biên độ 30 phút gần nhất so với cùng giờ của 20 phiên trước
                     (khối lượng tương đối, relative volume — dùng rộng rãi trong giao dịch tổ chức)
  - xac_suat_cham  : trong N phiên trước, quanh cùng giờ, giá đi xa d% về phía lệnh LO trong T phút
                     bao nhiêu phần trăm số lần. Chạm giá là điều kiện CẦN để lệnh LO khớp (chưa đủ: còn hàng đợi)
  - lich_chia_lenh : các khung giờ thường có nhiều thanh khoản nhất còn lại trong ngày -> gợi ý chia lệnh
  - atr_pct        : biên độ thực trung bình 14 phiên (Wilder 1978) theo % giá -> đặt dừng lỗ hợp lý

Chỉ dùng các phiên TRƯỚC ngày đang xét (không nhìn trước tương lai).
"""

from datetime import date, datetime
from functools import lru_cache

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS


def _s(x: float, le: int = 1) -> str:
    return f"{x:.{le}f}".replace(".", ",")


def _cfg() -> dict:
    return CH.thong_so().get("boi_canh", {})


def _mtime() -> float:
    return LS.moc_doi()


@lru_cache(maxsize=64)
def _nen_truoc(symbol: str, ngay: str, so_ngay: int, _m: float, thu_muc: str | None) -> pd.DataFrame:
    """Nến phút của `so_ngay` phiên giao dịch trước `ngay` (không gồm `ngay`)."""
    tm = None if thu_muc is None else __import__("pathlib").Path(thu_muc)
    # chỉ đọc khoảng đủ `so_ngay` phiên (lịch: ×1,6 + 10 ngày cho cuối tuần, lễ), không đọc cả năm nến phút của mã
    tu = (pd.Timestamp(ngay) - pd.Timedelta(days=int(so_ngay * 1.6) + 10)).date().isoformat()
    d = LS.nen_phut(symbol, tu=tu, den=(pd.Timestamp(ngay) - pd.Timedelta(days=1)).date().isoformat(), thu_muc=tm)
    if not len(d):
        return d
    ngay_ds = sorted(d["ngay"].unique())[-so_ngay:]
    d = d[d["ngay"].isin(ngay_ds)].copy()
    d["hhmm"] = d["ts"].str[11:16]
    d["phut"] = d["hhmm"].str[:2].astype(int) * 60 + d["hhmm"].str[3:].astype(int)
    return d.reset_index(drop=True)


def nen_truoc(symbol: str, ngay: date | str, so_ngay: int, thu_muc=None) -> pd.DataFrame:
    return _nen_truoc(symbol, str(ngay)[:10], int(so_ngay), _mtime(), None if thu_muc is None else str(thu_muc))


def _phut(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _khung(phut: int, buoc: int) -> str:
    p = (phut // buoc) * buoc
    return f"{p // 60:02d}:{p % 60:02d}"


# ---------------------------------------------------------------- hồ sơ khung giờ
def ho_so_gio(symbol: str, ngay: date | str, so_ngay: int | None = None, thu_muc=None) -> pd.DataFrame:
    cfg = _cfg()
    so_ngay = so_ngay or int(cfg.get("so_ngay_so_sanh", 20))
    buoc = int(cfg.get("khung_phut", 15))
    d = nen_truoc(symbol, ngay, so_ngay, thu_muc)
    if not len(d):
        return pd.DataFrame(columns=["khung", "ty_trong_kl", "luy_ke_pct", "bien_dong_pct", "so_ngay"])
    d = d.assign(khung=[_khung(p, buoc) for p in d["phut"]],
                 bd=np.where(d["c"] > 0, 100 * (d["h"] - d["l"]) / d["c"], np.nan))
    tong = d.groupby("ngay")["v"].sum()
    g = d.groupby(["ngay", "khung"]).agg(v=("v", "sum"), bd=("bd", "mean")).reset_index()
    g["ty"] = 100 * g["v"] / g["ngay"].map(tong).replace(0, np.nan)
    out = g.groupby("khung").agg(ty_trong_kl=("ty", "mean"), bien_dong_pct=("bd", "mean")).reset_index()
    out["luy_ke_pct"] = out["ty_trong_kl"].cumsum()
    out["so_ngay"] = d["ngay"].nunique()
    return out


# ---------------------------------------------------------------- bất thường
def bat_thuong(symbol: str, ngay: date | str, hhmm: str, kl_luy_ke: float | None,
               bien_do_30p_pct: float | None = None, thu_muc=None) -> dict:
    """So khối lượng lũy kế đến `hhmm` và biên độ 30 phút gần nhất với cùng giờ của các phiên trước."""
    cfg = _cfg()
    d = nen_truoc(symbol, ngay, int(cfg.get("so_ngay_so_sanh", 20)), thu_muc)
    kq = {"co_du_lieu": False, "so_ngay": 0, "kl_tuong_doi": None, "bd_tuong_doi": None, "nhan_kl": None,
          "nhan_bd": None, "cau": ""}
    if not len(d) or d["ngay"].nunique() < int(cfg.get("toi_thieu_ngay", 5)):
        return kq
    p = _phut(hhmm)
    kq["so_ngay"] = int(d["ngay"].nunique())
    kq["co_du_lieu"] = True
    truoc = d[d["phut"] <= p].groupby("ngay")["v"].sum()
    if kl_luy_ke is not None and len(truoc) and truoc.mean() > 0:
        kq["kl_tuong_doi"] = float(kl_luy_ke / truoc.mean())
    if bien_do_30p_pct is not None:
        cs = d[(d["phut"] > p - 30) & (d["phut"] <= p)].groupby("ngay").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
        bd = (100 * (cs["h"] - cs["l"]) / cs["c"]).replace([np.inf, -np.inf], np.nan).dropna()
        if len(bd) and bd.mean() > 0:
            kq["bd_tuong_doi"] = float(bien_do_30p_pct / bd.mean())
    cao, thap = float(cfg.get("nguong_cao", 1.8)), float(cfg.get("nguong_thap", 0.5))

    def nhan(x):
        if x is None:
            return None
        return "cao bất thường" if x >= cao else ("thấp bất thường" if x <= thap else "bình thường")

    kq["nhan_kl"], kq["nhan_bd"] = nhan(kq["kl_tuong_doi"]), nhan(kq["bd_tuong_doi"])
    phan = []
    if kq["kl_tuong_doi"] is not None:
        phan.append(f"khối lượng đạt {_s(kq['kl_tuong_doi'])}× trung bình {kq['so_ngay']} phiên cùng giờ "
                    f"({kq['nhan_kl']})")
    if kq["bd_tuong_doi"] is not None:
        nhan_bd = {"thấp bất thường": "êm hơn thường lệ", "cao bất thường": "mạnh hơn thường lệ"}.get(kq["nhan_bd"],
                                                                                                        kq["nhan_bd"])
        phan.append(f"biên độ 30 phút gần nhất ở mức {_s(kq['bd_tuong_doi'])}× ({nhan_bd})")
    if phan:
        kq["cau"] = f"Nhịp giao dịch đến {hhmm}: " + "; ".join(phan) + "."
    return kq


# ---------------------------------------------------------------- xác suất chạm giá
def xac_suat_cham(symbol: str, ngay: date | str, hhmm: str, chieu: str, gia_dat: float, gia_hien: float,
                  phut: list[int] | None = None, thu_muc=None) -> dict:
    """Tỷ lệ lịch sử giá chạm `gia_dat` trong T phút, bắt đầu quanh cùng giờ (± cua_so_gio_phut).

    MUA: lệnh LO dưới giá hiện tại -> cần giá THẤP NHẤT về tới mức đặt. BÁN: cần giá CAO NHẤT lên tới.
    Chỉ đếm trong cùng một phiên (không nối qua đêm)."""
    cfg = _cfg()
    phut = phut or list(cfg.get("phut_cham", [15, 30, 60]))
    kq = {"co_du_lieu": False, "khoang_cach_pct": None, "ty_le": {}, "so_mau": 0, "so_ngay": 0}
    if not gia_hien or not gia_dat:
        return kq
    mua = str(chieu).upper().startswith("M") or str(chieu).upper() == "B"
    kc = (gia_hien - gia_dat) / gia_hien if mua else (gia_dat - gia_hien) / gia_hien
    kq["khoang_cach_pct"] = 100 * kc
    if kc <= 0:            # lệnh đã chạm/vượt giá khớp được ngay
        kq.update(co_du_lieu=True, ty_le={t: 1.0 for t in phut})
        return kq
    d = nen_truoc(symbol, ngay, int(cfg.get("so_ngay_cham", 120)), thu_muc)
    if not len(d) or d["ngay"].nunique() < int(cfg.get("toi_thieu_ngay", 5)):
        return kq
    p0, w = _phut(hhmm), int(cfg.get("cua_so_gio_phut", 30))
    ty = {t: [] for t in phut}
    for _, g in d.groupby("ngay", sort=False):
        c = g["c"].to_numpy(float)
        cuc = g["l"].to_numpy(float) if mua else g["h"].to_numpy(float)
        ph = g["phut"].to_numpy()
        idx = np.where((ph >= p0 - w) & (ph <= p0 + w))[0]
        for i in idx:
            for t in phut:
                j = np.searchsorted(ph, ph[i] + t, side="right")
                seg = cuc[i + 1:j]
                if len(seg) == 0 or c[i] <= 0:
                    continue
                di = (c[i] - seg.min()) / c[i] if mua else (seg.max() - c[i]) / c[i]
                ty[t].append(di >= kc - 1e-12)
    kq["ty_le"] = {t: (float(np.mean(v)) if v else None) for t, v in ty.items()}
    kq["so_mau"] = int(max((len(v) for v in ty.values()), default=0))
    kq["so_ngay"] = int(d["ngay"].nunique())
    kq["co_du_lieu"] = kq["so_mau"] > 0
    return kq


def cau_cham(kq: dict, chieu: str) -> str:
    if not kq.get("co_du_lieu"):
        return ""
    if kq["khoang_cach_pct"] is not None and kq["khoang_cach_pct"] <= 0:
        return "Giá đặt chạm vùng đối ứng — lệnh sẽ khớp ngay lập tức."
    tl = ", ".join(f"{int(100 * v)}% trong {t} phút" for t, v in kq["ty_le"].items() if v is not None)
    huong = "giảm về" if str(chieu).upper().startswith("M") else "tăng lên"
    return (f"Giá cần {huong} thêm {_s(kq['khoang_cach_pct'], 2)}% để chạm mức đặt. Trong {kq['so_ngay']} phiên trước, "
            f"quanh giờ này, giá đi được xa như vậy: {tl}. Chạm giá chưa chắc khớp (còn hàng đợi trước bạn).")


# ---------------------------------------------------------------- chia lệnh
def lich_chia_lenh(symbol: str, ngay: date | str, tu_hhmm: str, so_phan: int = 3, cach_phut: int = 30,
                   thu_muc=None) -> list[dict]:
    hs = ho_so_gio(symbol, ngay, thu_muc=thu_muc)
    if not len(hs):
        return []
    p0 = _phut(tu_hhmm)
    con = hs[[_phut(k) >= p0 for k in hs["khung"]]].sort_values("ty_trong_kl", ascending=False)
    chon: list[dict] = []
    for _, r in con.iterrows():
        if r["khung"] in ("14:30", "14:45"):     # phiên ATC: không chia vào (giá khớp một mức, khó kiểm soát)
            continue
        if all(abs(_phut(r["khung"]) - _phut(x["khung"])) >= cach_phut for x in chon):
            chon.append({"khung": r["khung"], "ty_trong_kl": float(r["ty_trong_kl"])})
        if len(chon) >= so_phan:
            break
    return sorted(chon, key=lambda x: x["khung"])


# ---------------------------------------------------------------- biến động ngày
def atr_pct(symbol: str, den_ngay: date | str, n: int = 14, thu_muc=None) -> float | None:
    """ATR(n) theo % giá đóng cửa gần nhất, dùng các phiên TRƯỚC `den_ngay`."""
    d = LS.nen_ngay(symbol, so_ngay=n + 30, den=(pd.Timestamp(str(den_ngay)[:10]) - pd.Timedelta(days=1)).date().isoformat(),
                    thu_muc=thu_muc)
    if len(d) < n + 1:
        return None
    pc = d["c"].shift(1)
    tr = pd.concat([d["h"] - d["l"], (d["h"] - pc).abs(), (d["l"] - pc).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean().iloc[-1]
    return float(100 * atr / d["c"].iloc[-1]) if d["c"].iloc[-1] else None


@lru_cache(maxsize=256)
def _beta(symbol: str, ngay: str, n: int, _m: float) -> float | None:
    hom_qua = (pd.Timestamp(ngay) - pd.Timedelta(days=1)).date().isoformat()
    m = LS.nen_ngay(symbol, so_ngay=n + 1, den=hom_qua).set_index("ngay")["c"]
    t = LS.nen_ngay("VN30", so_ngay=n + 1, den=hom_qua).set_index("ngay")["c"]
    r = pd.concat([m, t], axis=1, join="inner").pct_change().dropna()
    if len(r) < 40 or r.iloc[:, 1].var() == 0:
        return None
    b = float(r.cov().iloc[0, 1] / r.iloc[:, 1].var())
    return float(np.clip(0.67 * b + 0.33, 0.2, 2.5))


def beta_60p(symbol: str, den_ngay: date | str, n: int = 60) -> float | None:
    """Beta của mã so với VN30 trên lợi suất ngày của `n` phiên TRƯỚC `den_ngay`: Cov(r_i, r_VN30) / Var(r_VN30),
    điều chỉnh Blume (1971) 0,67·β + 0,33 để giảm nhiễu mẫu ngắn, chặn [0,2; 2,5]. None nếu < 40 phiên chung
    (khi đó chi phí dùng β mặc định trong cấu hình)."""
    if not LS.co_lich_su():
        return None
    return _beta(symbol, str(den_ngay)[:10], int(n), _mtime())


def tom_tat_ngay(symbol: str, den_ngay: date | str | None = None, thu_muc=None) -> dict:
    """Tóm tắt 1 năm từ tổng hợp ngày SSI: GT bình quân 20 phiên, khối ngoại ròng 20 phiên, tỷ lệ đặt mua/bán."""
    den = str(den_ngay)[:10] if den_ngay else None
    d = LS.ngay_ma(symbol, den=den, thu_muc=thu_muc)
    if not len(d):
        return {}
    d20 = d.tail(20)
    nn = (d20["nn_gt_mua"].fillna(0) - d20["nn_gt_ban"].fillna(0)).sum()
    dat = d20["kl_dat_mua"].sum() / d20["kl_dat_ban"].sum() if d20["kl_dat_ban"].sum() else None
    tb_lenh_mua = (d20["kl_dat_mua"] / d20["so_lenh_mua"].replace(0, np.nan)).mean()
    return {"so_phien": len(d), "gt_tb20": float(d20["gt_khop"].mean()), "nn_rong20": float(nn),
            "ty_dat_mua_ban20": float(dat) if dat else None,
            "kl_tb_moi_lenh_mua": float(tb_lenh_mua) if pd.notna(tb_lenh_mua) else None,
            "dong_cua": float(d["dong"].iloc[-1]) if pd.notna(d["dong"].iloc[-1]) else None,
            "ngay_cuoi": d["ngay"].iloc[-1]}


def bien_dong_30p(q: pd.DataFrame, bay_gio_ms: int) -> float | None:
    """Biên độ 30 phút gần nhất (%) từ ảnh chụp NEO của một mã (cột last_price, ts_ms)."""
    if q is None or not len(q):
        return None
    w = q[(q["ts_ms"] > bay_gio_ms - 30 * 60_000) & (q["ts_ms"] <= bay_gio_ms)]["last_price"].dropna()
    if len(w) < 2 or not w.iloc[-1]:
        return None
    return float(100 * (w.max() - w.min()) / w.iloc[-1])


def hhmm_cua(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, CH.VN_TZ).strftime("%H:%M")
