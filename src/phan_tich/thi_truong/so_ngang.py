"""
Góc nhìn toàn thị trường cho chuyên viên (đặc tả 18.5, chức năng B1):
  - so_ngang: mỗi mã một dòng, chỉ số hiện tại + hạng so với lịch sử của chính mã (M1)
  - ban_do_khung: trung vị theo khung giờ qua các phiên M1 (bản đồ nhiệt)
"""

from datetime import date

import numpy as np
import pandas as pd

from src.phan_tich.thi_truong import chi_so as CS
from src.phan_tich.mo_phong.dong_ho import NguonNgay
from src.phan_tich.thi_truong.moc import KhoMoc, diem_tu_hang, hang_phan_vi


def so_ngang(nguon: NguonNgay, bay_gio_ms: int, conn_th=None, chi_vn30: bool = False) -> pd.DataFrame:
    cac = nguon.anh_cac_ma(bay_gio_ms)
    if cac is None or len(cac) == 0:
        return pd.DataFrame()
    d = cac.copy()
    if chi_vn30:
        d = d[d["symbol"].isin(nguon.vn30)]
    d["sau3_tb"] = (d["sau3_mua"] + d["sau3_ban"]) / 2
    d["gt_khop"] = pd.to_numeric(d["total_val"], errors="coerce")
    out = d[["symbol", "ts_ms", "last_price", "spread_tick", "spread_pct", "sau3_tb", "gt_khop", "lech"]].copy()
    out["vn30"] = out["symbol"].isin(nguon.vn30)
    if conn_th is None:
        return out.sort_values("spread_pct", ascending=False)
    kho = KhoMoc(conn_th)
    ds = kho.phien_truoc(nguon.ngay)
    khung = CS.khung_cua_phut(CS.phut_cua([bay_gio_ms])[0])
    if not ds or khung is None:
        out["muc_khac_thuong"] = np.nan
        return out.sort_values("spread_pct", ascending=False)
    ls = pd.read_sql_query(
        f"SELECT symbol, spread_tick_tv, sau3_mua_tv, sau3_ban_tv FROM phut WHERE khung=? AND ngay IN "
        f"({','.join('?' * len(ds))})", conn_th, params=[khung, *ds])
    ls["sau3_tb"] = (ls["sau3_mua_tv"] + ls["sau3_ban_tv"]) / 2
    g = dict(tuple(ls.groupby("symbol")))
    h_sp, h_sau = [], []
    for _, r in out.iterrows():
        m = g.get(r["symbol"])
        if m is None or len(m) < 30:
            h_sp.append(np.nan)
            h_sau.append(np.nan)
            continue
        if r["spread_tick"] <= 1.0001:   # spread nhỏ nhất có thể
            h_sp.append(0.0)
        else:
            h_sp.append(diem_tu_hang(hang_phan_vi(r["spread_tick"], m["spread_tick_tv"].values), "spread_tick"))
        h_sau.append(diem_tu_hang(hang_phan_vi(r["sau3_tb"], m["sau3_tb"].values), "sau3_doi_ung"))
    out["diem_spread"] = pd.to_numeric(pd.Series(h_sp, index=out.index), errors="coerce")
    out["diem_mong"] = pd.to_numeric(pd.Series(h_sau, index=out.index), errors="coerce")
    out["muc_khac_thuong"] = out[["diem_spread", "diem_mong"]].max(axis=1)
    return out.sort_values("muc_khac_thuong", ascending=False, na_position="last")


def ban_do_khung(conn_th, ngay: date, ds_ma: list[str], cot: str = "gt_khop") -> pd.DataFrame:
    """Hàng = mã, cột = khung; giá trị = trung vị qua các phiên M1 trước `ngay`."""
    kho = KhoMoc(conn_th)
    ds = kho.phien_truoc(ngay) or [ngay.isoformat()]
    k = pd.read_sql_query(f"SELECT symbol, khung, {cot} FROM khung WHERE ngay IN ({','.join('?' * len(ds))})",
                          conn_th, params=ds)
    k = k[k["symbol"].isin(ds_ma)]
    if k.empty:
        return k
    return k.groupby(["symbol", "khung"])[cot].median().unstack("khung").reindex(columns=CS.ds_khung())


def dieu_kien_ma(nguon: NguonNgay, symbol: str, bay_gio_ms: int, conn_th=None) -> pd.DataFrame:
    """Điều kiện đặt lệnh của MỘT mã lúc bay_gio_ms (trang chủ, mục "Điều kiện đặt lệnh lúc này").

    Mỗi dòng: chỉ số, giá trị hiện tại (trung vị 60 giây), trung vị M1 (cùng mã, cùng khung, các phiên ĐẠT trước),
    hạng phân vị so với M1, trung vị hôm nay đến giờ, điểm (cao = bất lợi cho người đặt lệnh).
    """
    tv60 = nguon.tv_gan_day(symbol, bay_gio_ms)
    ph = nguon.phut_den(symbol, bay_gio_ms)
    khung = CS.khung_cua_phut(CS.phut_cua([bay_gio_ms])[0])
    ls = KhoMoc(conn_th).phut_lich_su(symbol, khung, nguon.ngay) if conn_th is not None else pd.DataFrame()
    cd = None
    if len(ph):
        g = ph.tail(5)
        kl = g["kl_mua_cd"].fillna(0) + g["kl_ban_cd"].fillna(0)
        # ít hơn 3/5 phút có giao dịch gắn nhãn thì để trống, không suy ra lệch từ vài giao dịch lẻ
        cd = float(100 * g["kl_mua_cd"].fillna(0).sum() / kl.sum()) if (kl > 0).sum() >= 3 else None

    def cot(df, c):
        return df[c].dropna().values if len(df) and c in df else np.array([])

    rows = []
    dinh_nghia = [
        ("Spread (bước giá)", "spread_tick", tv60.get("spread_tick"), "spread_tick_tv", +1, 1),
        ("Spread (%)", "spread_pct", tv60.get("spread_pct"), "spread_pct_tv", +1, 3),
        ("Độ sâu 3 bước bên mua (tr đ)", "sau3", (tv60.get("sau3_mua") or np.nan) / 1e6, "sau3_mua_tv", -1, 0),
        ("Độ sâu 3 bước bên bán (tr đ)", "sau3", (tv60.get("sau3_ban") or np.nan) / 1e6, "sau3_ban_tv", -1, 0),
        ("Biến động 5 phút (%)", "bien_dong_5p",
         float(ph["bien_dong_5p"].dropna().iloc[-1]) if len(ph) and ph["bien_dong_5p"].notna().any() else None,
         "bien_dong_5p", +1, 3),
        ("Giá trị khớp mỗi phút (tr đ)", "gt_khop",
         float(ph["gt_khop"].tail(5).median()) / 1e6 if len(ph) and ph["gt_khop"].tail(5).notna().any() else None,
         "gt_khop", -1, 0),
        ("Tỷ lệ mua chủ động 5 phút (%)", "cd", cd, None, 0, 0),
    ]
    for ten, ma, nay, c, huong, le in dinh_nghia:
        chia = 1e6 if c in ("sau3_mua_tv", "sau3_ban_tv", "gt_khop") else 1
        lich = cot(ls, c) / chia if c else np.array([])
        hn = cot(ph, c) / chia if c else np.array([])
        if c is None and len(ph):
            t = (ph["kl_mua_cd"].fillna(0) + ph["kl_ban_cd"].fillna(0))
            hn = (100 * ph["kl_mua_cd"].fillna(0) / t.replace(0, np.nan)).dropna().values
        nay = None if nay is None or (isinstance(nay, float) and np.isnan(nay)) else float(nay)
        hang = hang_phan_vi(nay, lich) if nay is not None and len(lich) >= 30 else None
        moc = "M1" if hang is not None else None
        if hang is None and nay is not None and len(hn) >= 10:      # chưa đủ lịch sử: so với chính hôm nay (M2)
            hang, moc = hang_phan_vi(nay, hn), "M2"
        diem = None if hang is None or huong == 0 else (hang if huong > 0 else 100 - hang)
        if ma == "spread_tick" and nay is not None and nay <= 1.0001:
            diem = 0.0
        rows.append({"chi_so": ten, "ma": ma, "hien_tai": nay, "tv_m1": float(np.median(lich)) if len(lich) else None,
                     "hang": hang, "hom_nay": float(np.median(hn)) if len(hn) else None, "diem": diem, "le": le,
                     "n_m1": int(len(lich)), "moc": moc})
    return pd.DataFrame(rows)
