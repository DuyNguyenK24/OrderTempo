"""
Chỉ số vi cấu trúc thị trường (đặc tả mục 10).

Đường đi của dữ liệu:
  ảnh chụp thô (bảng quote)  --chuan_hoa_anh-->  thêm mid, spread, độ sâu, cờ lỗi, phiên
                             --chieu_giao_dich--> khớp giữa hai ảnh + chiều chủ động (Lee & Ready 1991)
                             --luoi-->           lấy mẫu lại trên lưới thời gian đều (5s VN30, 10s mã khác)
                             --tong_hop_phut-->  bảng theo phút (dùng cho mốc so sánh, dự báo)

Cùng các hàm này được dùng cuối ngày (phan_tich.py) và trong ngày (giao diện), nên kết quả luôn nhất quán.
"""

import numpy as np
import pandas as pd

from src import cau_hinh as CH

MS_GIO_VN = 7 * 3600 * 1000
PHUT_LIEN_TUC = None  # khởi tạo lười


# ---------------------------------------------------------------- tiện ích thời gian / bước giá
def giay_trong_ngay(ts_ms) -> np.ndarray:
    return ((np.asarray(ts_ms, dtype=np.int64) + MS_GIO_VN) // 1000) % 86400


def _hhmm_giay(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 3600 + int(m) * 60


def phien_vec(ts_ms) -> np.ndarray:
    """Mã phiên cho từng thời điểm (vector hóa theo config/luat_hose.json)."""
    s = giay_trong_ngay(ts_ms)
    out = np.full(s.shape, "SAU_GIO", dtype=object)
    for p in CH.luat()["phien"]:
        tu = _hhmm_giay(p["tu"])
        den = 86400 if p["den"] == "24:00" else _hhmm_giay(p["den"])
        out[(s >= tu) & (s < den)] = p["ma"]
    return out


def buoc_gia_vec(gia) -> np.ndarray:
    g = np.asarray(gia, dtype=float)
    out = np.full(g.shape, np.nan)
    con = ~np.isnan(g)
    for b in reversed(CH.luat()["buoc_gia"]):
        if b["duoi"] is None:
            out[con] = b["buoc"]
        else:
            out[con & (g < b["duoi"])] = b["buoc"]
    return out


def khung_cua_giay(s) -> np.ndarray:
    s = np.asarray(s)
    out = np.full(s.shape, None, dtype=object)
    for k in CH.thong_so()["khung"]:
        out[(s >= _hhmm_giay(k["tu"])) & (s < _hhmm_giay(k["den"]))] = k["ma"]
    return out


def khung_cua_phut(hhmm: str) -> str | None:
    return khung_cua_giay(np.array([_hhmm_giay(hhmm)]))[0]


def ds_khung() -> list[str]:
    return [k["ma"] for k in CH.thong_so()["khung"]]


def phut_lien_tuc() -> list[str]:
    """Các phút HH:MM của phiên liên tục (09:15–11:29, 13:00–14:29)."""
    out = []
    for ma in ("LT_SANG", "LT_CHIEU"):
        p = next(x for x in CH.luat()["phien"] if x["ma"] == ma)
        for s in range(_hhmm_giay(p["tu"]), _hhmm_giay(p["den"]), 60):
            out.append(f"{s // 3600:02d}:{s % 3600 // 60:02d}")
    return out


def phut_cua(ts_ms) -> np.ndarray:
    s = giay_trong_ngay(ts_ms)
    return np.array([f"{x // 3600:02d}:{x % 3600 // 60:02d}" for x in s], dtype=object)


# ---------------------------------------------------------------- bước 1: chuẩn hóa ảnh chụp
def chuan_hoa_anh(df: pd.DataFrame, tran: float | None = None, san: float | None = None) -> pd.DataFrame:
    """Thêm các cột chỉ số cho từng ảnh chụp của MỘT mã (đã sắp theo ts_ms)."""
    d = df.copy()
    if d.empty:
        for c in ("phien", "mid", "buoc", "spread_tick", "spread_pct", "sau1_mua", "sau1_ban", "sau3_mua",
                  "sau3_ban", "lech", "loi", "dung_duoc"):
            d[c] = pd.Series(dtype=float)
        return d
    num = ["bid_price1", "bid_price2", "bid_price3", "ask_price1", "ask_price2", "ask_price3", "bid_vol1",
           "bid_vol2", "bid_vol3", "ask_vol1", "ask_vol2", "ask_vol3", "last_price", "total_vol", "total_val"]
    for c in num:
        d[c] = pd.to_numeric(d[c], errors="coerce").astype(float)
    d["phien"] = phien_vec(d["ts_ms"].values)
    b1, a1 = d["bid_price1"].values, d["ask_price1"].values
    hai_ben = ~np.isnan(b1) & ~np.isnan(a1) & (a1 > b1)
    d["mid"] = np.where(hai_ben, (b1 + a1) / 2, np.nan)
    d["buoc"] = buoc_gia_vec(np.where(np.isnan(b1), d["last_price"].values, b1))
    d["spread_tick"] = np.where(hai_ben, (a1 - b1) / d["buoc"].values, np.nan)
    d["spread_pct"] = np.where(hai_ben, (a1 - b1) / d["mid"].values * 100, np.nan)
    for ben, p, v in (("mua", "bid_price", "bid_vol"), ("ban", "ask_price", "ask_vol")):
        g1 = d[f"{p}1"].values * d[f"{v}1"].values
        g3 = np.nansum(np.vstack([d[f"{p}{i}"].values * d[f"{v}{i}"].values for i in (1, 2, 3)]), axis=0)
        d[f"sau1_{ben}"] = g1
        d[f"sau3_{ben}"] = np.where(np.isnan(g1), np.nan, g3)
    vb = np.nansum(d[["bid_vol1", "bid_vol2", "bid_vol3"]].values, axis=1)
    va = np.nansum(d[["ask_vol1", "ask_vol2", "ask_vol3"]].values, axis=1)
    tong = vb + va
    d["lech"] = np.where(tong > 0, (vb - va) / np.where(tong > 0, tong, 1), np.nan)
    d["loi"] = kiem_tra_loi(d, tran, san)
    lien_tuc = np.isin(d["phien"].values, ["LT_SANG", "LT_CHIEU"])
    d["dung_duoc"] = lien_tuc & hai_ben & (d["loi"].values == "")
    return d


def kiem_tra_loi(d: pd.DataFrame, tran, san) -> np.ndarray:
    """Mã lỗi chất lượng (đặc tả 8.2) cho từng ảnh; '' = không lỗi."""
    n = len(d)
    loi = np.full(n, "", dtype=object)
    lien_tuc = np.isin(d["phien"].values, ["LT_SANG", "LT_CHIEU"])
    b1, a1 = d["bid_price1"].values, d["ask_price1"].values
    nguoc = lien_tuc & ~np.isnan(b1) & ~np.isnan(a1) & (b1 >= a1)
    loi[nguoc] = "Q-NGUOC"
    cot_gia = ["bid_price1", "bid_price2", "bid_price3", "ask_price1", "ask_price2", "ask_price3", "last_price"]
    G = d[cot_gia].values.astype(float)
    if tran and san:
        ngoai = np.any((G > tran + 1e-9) | (G < san - 1e-9), axis=1)
        loi[(loi == "") & ngoai] = "Q-NGOAI-BIEN"
    tv = d["total_vol"].values
    giam = np.zeros(n, dtype=bool)
    giam[1:] = tv[1:] < tv[:-1]
    if "symbol" in d:   # bảng nhiều mã: chỉ so lũy kế trong cùng một mã
        sym = d["symbol"].values
        giam[1:] &= sym[1:] == sym[:-1]
    loi[(loi == "") & giam] = "Q-LUY-KE"
    B = buoc_gia_vec(G.ravel()).reshape(G.shape)
    lech_buoc = np.any(~np.isnan(G) & (np.mod(G, np.where(np.isnan(B), 1, B)) != 0), axis=1)
    loi[(loi == "") & lech_buoc] = "Q-BUOC-GIA"
    with np.errstate(invalid="ignore"):
        bid = d[["bid_price1", "bid_price2", "bid_price3"]].values
        ask = d[["ask_price1", "ask_price2", "ask_price3"]].values
        sai_bid = np.any((np.diff(bid, axis=1) >= 0), axis=1)
        sai_ask = np.any((np.diff(ask, axis=1) <= 0), axis=1)
    loi[(loi == "") & lien_tuc & (sai_bid | sai_ask)] = "Q-THU-TU"
    return loi


# ---------------------------------------------------------------- bước 2: chiều giao dịch
def chieu_giao_dich(d: pd.DataFrame) -> pd.DataFrame:
    """Với mỗi ảnh: khối lượng/giá trị khớp kể từ ảnh trước và phần mua/bán chủ động (Lee & Ready 1991).

    Áp dụng cho dữ liệu gộp: giá khớp bình quân của khoảng p = ΔGT/ΔKL so với mid ảnh trước;
    bằng mid thì dùng phép thử tick (so với p của khoảng có khớp gần nhất); không xác định thì chia đôi.
    """
    out = d.copy()
    if out.empty:
        for c in ("dkl", "dgt", "p_khoang", "kl_mua_cd", "kl_ban_cd", "kl_dinh_ky"):
            out[c] = pd.Series(dtype=float)
        return out
    dkl = out["total_vol"].diff().to_numpy(copy=True)
    dgt = out["total_val"].diff().to_numpy(copy=True)
    dkl[0] = np.nan
    dkl = np.where(dkl > 0, dkl, 0.0)
    dgt = np.where(dkl > 0, dgt, 0.0)
    p = np.where(dkl > 0, dgt / np.where(dkl > 0, dkl, 1), np.nan)
    mid_truoc = np.concatenate([[np.nan], out["mid"].values[:-1]])
    phien = out["phien"].values
    lien_tuc = np.isin(phien, ["LT_SANG", "LT_CHIEU"])
    mua = np.zeros(len(out))
    ban = np.zeros(len(out))
    dinh_ky = np.zeros(len(out))
    p_truoc = np.nan
    for i in range(len(out)):
        if dkl[i] <= 0:
            continue
        if not lien_tuc[i] or np.isnan(mid_truoc[i]):
            dinh_ky[i] = dkl[i]
            p_truoc = p[i]
            continue
        if p[i] > mid_truoc[i] + 1e-9:
            mua[i] = dkl[i]
        elif p[i] < mid_truoc[i] - 1e-9:
            ban[i] = dkl[i]
        elif not np.isnan(p_truoc) and p[i] > p_truoc + 1e-9:
            mua[i] = dkl[i]
        elif not np.isnan(p_truoc) and p[i] < p_truoc - 1e-9:
            ban[i] = dkl[i]
        else:
            mua[i] = ban[i] = dkl[i] / 2
        p_truoc = p[i]
    out["dkl"], out["dgt"], out["p_khoang"] = dkl, dgt, p
    out["kl_mua_cd"], out["kl_ban_cd"], out["kl_dinh_ky"] = mua, ban, dinh_ky
    return out


# ---------------------------------------------------------------- bước 3: lưới thời gian đều
def luoi_thoi_gian(ngay_ms0: int, buoc_giay: int) -> np.ndarray:
    """Các mốc lưới (ts_ms) trong phiên liên tục của ngày có 00:00 giờ VN = ngay_ms0."""
    pts = []
    for ma in ("LT_SANG", "LT_CHIEU"):
        p = next(x for x in CH.luat()["phien"] if x["ma"] == ma)
        pts.append(np.arange(_hhmm_giay(p["tu"]), _hhmm_giay(p["den"]), buoc_giay))
    return ngay_ms0 + np.concatenate(pts).astype(np.int64) * 1000


def ms_dau_ngay(ts_ms: int) -> int:
    return int((ts_ms + MS_GIO_VN) // 86_400_000 * 86_400_000 - MS_GIO_VN)


def lay_mau_luoi(d: pd.DataFrame, buoc_giay: int, cu_toi_da_giay: int | None = None) -> pd.DataFrame:
    """Giá trị tại mỗi mốc lưới = ảnh gần nhất TRƯỚC đó, nếu không cũ quá cu_toi_da_giay."""
    cu = cu_toi_da_giay or CH.tham_so("luoi", "cu_toi_da_giay")
    if d.empty:
        return d.iloc[0:0].copy()
    grid = pd.DataFrame({"ts_luoi": luoi_thoi_gian(ms_dau_ngay(int(d["ts_ms"].iloc[0])), buoc_giay)})
    src = d.sort_values("ts_ms")
    g = pd.merge_asof(grid, src, left_on="ts_luoi", right_on="ts_ms", direction="backward",
                      tolerance=int(cu * 1000))
    return g


# ---------------------------------------------------------------- bước 4: tổng hợp theo phút
COT_PHUT = ["phut", "khung", "n_anh", "mid_cuoi", "spread_tick_tv", "spread_pct_tv", "sau1_mua_tv",
            "sau1_ban_tv", "sau3_mua_tv", "sau3_ban_tv", "lech_tv", "gt_khop", "kl_khop", "kl_mua_cd",
            "kl_ban_cd", "bien_dong_5p", "cach_tran_tick", "cach_san_tick", "gia_cuoi", "co_du_lieu"]


def tong_hop_phut(d_anh: pd.DataFrame, buoc_giay: int, tran=None, san=None) -> pd.DataFrame:
    """Bảng theo phút của MỘT mã: input là ảnh đã qua chuan_hoa_anh + chieu_giao_dich."""
    phut_all = phut_lien_tuc()
    base = pd.DataFrame({"phut": phut_all})
    base["khung"] = [khung_cua_phut(x) for x in phut_all]
    if d_anh.empty:
        for c in COT_PHUT[2:]:
            base[c] = np.nan
        base["co_du_lieu"] = 0
        return base
    g = lay_mau_luoi(d_anh, buoc_giay)
    g = g[~g["ts_ms"].isna()].copy()
    g["phut"] = phut_cua(g["ts_luoi"].values)
    so_diem_phut = 60 // buoc_giay
    agg = {}
    if len(g):
        gd = g[g["dung_duoc"].astype(bool)]
        med = gd.groupby("phut")[["spread_tick", "spread_pct", "sau1_mua", "sau1_ban", "sau3_mua", "sau3_ban",
                                  "lech"]].median()
        med.columns = [c + "_tv" for c in med.columns]
        n = gd.groupby("phut").size().rename("n_anh")
        mid_cuoi = g.dropna(subset=["mid"]).groupby("phut")["mid"].last().rename("mid_cuoi")
        agg = pd.concat([med, n, mid_cuoi], axis=1)
    out = base.merge(agg, left_on="phut", right_index=True, how="left") if len(agg) else base
    for c in ["spread_tick_tv", "spread_pct_tv", "sau1_mua_tv", "sau1_ban_tv", "sau3_mua_tv", "sau3_ban_tv",
              "lech_tv", "n_anh", "mid_cuoi"]:
        if c not in out:
            out[c] = np.nan
    thieu = out["n_anh"].fillna(0) < 0.5 * so_diem_phut
    for c in ["spread_tick_tv", "spread_pct_tv", "sau1_mua_tv", "sau1_ban_tv", "sau3_mua_tv", "sau3_ban_tv",
              "lech_tv"]:
        out.loc[thieu, c] = np.nan
    # khớp theo phút từ ảnh thô
    raw = d_anh.copy()
    raw["phut"] = phut_cua(raw["ts_ms"].values)
    kh = raw.groupby("phut").agg(gt_khop=("dgt", "sum"), kl_khop=("dkl", "sum"), kl_mua_cd=("kl_mua_cd", "sum"),
                                 kl_ban_cd=("kl_ban_cd", "sum"), gia_cuoi=("last_price", "last"))
    co = raw.groupby("phut").size().rename("so_dong")
    out = out.merge(kh, left_on="phut", right_index=True, how="left").merge(co, left_on="phut", right_index=True,
                                                                           how="left")
    out["co_du_lieu"] = (out["so_dong"].fillna(0) > 0).astype(int)
    for c in ("gt_khop", "kl_khop", "kl_mua_cd", "kl_ban_cd"):
        out[c] = out[c].fillna(0.0)
    out["gia_cuoi"] = out["gia_cuoi"].ffill()
    # biến động 5 phút: độ lệch chuẩn log thay đổi mid cuối phút, cần >= 3 giá trị
    lr = np.log(out["mid_cuoi"]).diff()
    out["bien_dong_5p"] = lr.rolling(5, min_periods=3).std() * 100
    b = buoc_gia_vec(out["gia_cuoi"].values)
    out["cach_tran_tick"] = (tran - out["gia_cuoi"]) / b if tran else np.nan
    out["cach_san_tick"] = (out["gia_cuoi"] - san) / b if san else np.nan
    return out[COT_PHUT]


def xu_ly_ma(d_raw: pd.DataFrame, tran=None, san=None, vn30: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Từ ảnh thô một mã -> (ảnh đã có chỉ số + chiều, bảng phút)."""
    buoc = CH.tham_so("luoi", "giay_vn30" if vn30 else "giay_khac")
    a = chieu_giao_dich(chuan_hoa_anh(d_raw, tran, san))
    return a, tong_hop_phut(a, buoc, tran, san)


# ---------------------------------------------------------------- chỉ số tức thời (cho phiếu kiểm tra)
def chi_so_tuc_thoi(anh: pd.Series | dict, tran=None, san=None) -> dict:
    """Chỉ số của MỘT ảnh chụp (ảnh mới nhất trước thời điểm đặt lệnh)."""
    one = pd.DataFrame([dict(anh)])
    one = chuan_hoa_anh(one, tran, san)
    r = one.iloc[0]
    gia = r["last_price"]
    b = buoc_gia_vec([gia])[0] if not pd.isna(gia) else np.nan
    return {
        "ts_ms": int(r["ts_ms"]), "phien": r["phien"], "mid": r["mid"], "spread_tick": r["spread_tick"],
        "spread_pct": r["spread_pct"], "sau1_mua": r["sau1_mua"], "sau1_ban": r["sau1_ban"],
        "sau3_mua": r["sau3_mua"], "sau3_ban": r["sau3_ban"], "lech": r["lech"],
        "gia_khop": gia, "cach_tran_tick": (tran - gia) / b if tran and not pd.isna(gia) else np.nan,
        "cach_san_tick": (gia - san) / b if san and not pd.isna(gia) else np.nan,
        "trang_ban": pd.isna(r["ask_price1"]) and not pd.isna(r["bid_price1"]),
        "trang_mua": pd.isna(r["bid_price1"]) and not pd.isna(r["ask_price1"]),
    }
