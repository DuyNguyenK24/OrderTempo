"""
Dự báo điều kiện THỰC HIỆN lệnh (đặc tả mục 16). Không dự báo giá.

  B2  khung giờ thanh khoản trong ngày (hồ sơ trung vị × hệ số "hôm nay so với mọi ngày" có co về 1)
  C1  xác suất lệnh LO chờ khớp đủ trong 5/15/30 phút (hồi quy logistic có phạt L2)
  C2  chi phí 4 cách đặt lệnh (mô phỏng lịch sử tại các thời điểm có điều kiện tương tự)

Mỗi mô hình có mốc ngây thơ đi kèm, được đánh giá ngoài mẫu theo thời gian và CHỈ được giao diện dùng
khi thắng mốc (cột thang_moc trong bảng mo_hinh).
"""

import json
import logging
import math
import pickle
from datetime import date, datetime, time
from pathlib import Path

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.du_lieu import reader as R
from src.luat import hose as H
from src.phan_tich.lenh import chi_phi as CP
from src.phan_tich.thi_truong import chi_so as CS
from src.phan_tich.lenh import khop as K
from src.phan_tich.thi_truong.moc import KhoMoc

log = logging.getLogger("neo.du_bao")


# ================================================================ tiện ích mô hình đã lưu
def mo_hinh_moi_nhat(conn_th, ten: str, chi_thang: bool = True) -> dict | None:
    sql = "SELECT * FROM mo_hinh WHERE ten=?" + (" AND thang_moc=1" if chi_thang else "") + " ORDER BY id DESC LIMIT 1"
    r = pd.read_sql_query(sql, conn_th, params=[ten])
    if r.empty:
        return None
    d = r.iloc[0].to_dict()
    d["chi_so"] = json.loads(d.pop("chi_so_json") or "{}")
    return d


def _luu_mo_hinh(conn_th, ten: str, phien_hl: list, phien_kt: list, chi_so: dict, thang: bool,
                 doi_tuong=None) -> str:
    luc = datetime.now(CH.VN_TZ)
    thu_muc = CH.mo_hinh_dir() / f"{ten}_{luc:%Y%m%d_%H%M%S}"
    thu_muc.mkdir(parents=True, exist_ok=True)
    the = {"ten": ten, "luc": luc.isoformat(timespec="seconds"), "phien_huan_luyen": phien_hl,
           "phien_kiem_tra": phien_kt, "chi_so": chi_so, "thang_moc": bool(thang),
           "ma_cau_hinh": CH.ma_bam_cau_hinh()}
    (thu_muc / "the_mo_hinh.json").write_text(json.dumps(the, ensure_ascii=False, indent=2, default=float),
                                             encoding="utf-8")
    if doi_tuong is not None:
        with open(thu_muc / "mo_hinh.pkl", "wb") as f:
            pickle.dump(doi_tuong, f)
    with conn_th:
        conn_th.execute("INSERT INTO mo_hinh(ten, luc, phien_huan_luyen, phien_kiem_tra, chi_so_json, thang_moc,"
                        " duong_dan, ma_cau_hinh) VALUES (?,?,?,?,?,?,?,?)",
                        (ten, the["luc"], ",".join(phien_hl), ",".join(phien_kt),
                         json.dumps(chi_so, ensure_ascii=False, default=float), int(thang), str(thu_muc),
                         the["ma_cau_hinh"]))
    return str(thu_muc)


def chia_phien(ds: list[str]) -> tuple[list[str], list[str]]:
    cfg = CH.thong_so()["du_bao"]
    n_kt = max(cfg["toi_thieu_phien_kiem_tra"], int(round(len(ds) * (1 - cfg["ty_le_huan_luyen"]))))
    return ds[:-n_kt], ds[-n_kt:]


# ================================================================ B2: khung giờ thanh khoản
def du_bao_khung(kho: KhoMoc, symbol: str, ngay: date, phut_hom_nay: pd.DataFrame | None,
                 k: float | None = None) -> pd.DataFrame:
    """Dự báo giá trị khớp, spread, độ sâu cho mọi khung hôm nay. Cột 'da_qua' đánh dấu khung đã qua."""
    hs = kho.ho_so_khung(symbol, ngay)
    khung = CS.ds_khung()
    out = pd.DataFrame({"khung": khung})
    if hs.empty:
        return pd.DataFrame()
    out = out.merge(hs[["gt_khop", "spread_pct_tv", "sau3_mua_tv", "sau3_ban_tv"]], left_on="khung",
                    right_index=True, how="left")
    out["da_qua"] = False
    h = 1.0
    if phut_hom_nay is not None and len(phut_hom_nay):
        thuc = phut_hom_nay.groupby("khung")["gt_khop"].sum()
        # khung đã trọn = mọi phút của khung đều đã qua
        phut_cuoi = phut_hom_nay["phut"].max()
        tron = [kk for kk in khung if kk in thuc.index and
                max(p for p in CS.phut_lien_tuc() if CS.khung_cua_phut(p) == kk) <= phut_cuoi]
        out.loc[out["khung"].isin(tron), "da_qua"] = True
        if tron:
            ho_so = out.set_index("khung").loc[tron, "gt_khop"].sum()
            r = thuc.loc[tron].sum() / ho_so if ho_so else 1.0
            n = len(tron)
            kk = k if k is not None else 2.0
            h = 1 + (r - 1) * n / (n + kk)
        out["thuc_te"] = out["khung"].map(thuc)
    out["he_so"] = h
    out["du_bao_gt_khop"] = out["gt_khop"] * h
    return out


def diem_r6_khung(dbk: pd.DataFrame, khung_nay: str | None) -> float | None:
    """Khung hiện tại kém nhất trong các khung còn lại -> 90; tốt nhất -> 0."""
    if dbk is None or dbk.empty or khung_nay is None:
        return None
    con = dbk[~dbk["da_qua"] | (dbk["khung"] == khung_nay)].dropna(subset=["du_bao_gt_khop"])
    if khung_nay not in set(con["khung"]) or len(con) < 2:
        return None
    hang = con["du_bao_gt_khop"].rank(method="average").values
    vi_tri = hang[list(con["khung"]).index(khung_nay)]
    return float(90 * (len(con) - vi_tri) / (len(con) - 1))


def danh_gia_b2(conn_th) -> dict | None:
    """Đánh giá ngoài mẫu B2 so với 2 mốc ngây thơ. Chọn k bằng cuốn chiếu trên phần huấn luyện."""
    phien = [r[0] for r in conn_th.execute("SELECT ngay FROM phien WHERE trang_thai='DAT' ORDER BY ngay")]
    cfg = CH.thong_so()["du_bao"]
    if len(phien) < cfg["toi_thieu_phien"]:
        return None
    hl, kt = chia_phien(phien)
    kho = KhoMoc(conn_th)
    khung_tbl = pd.read_sql_query("SELECT ngay, symbol, khung, gt_khop FROM khung", conn_th)
    vn30 = pd.read_sql_query("SELECT DISTINCT symbol FROM ngay_ma WHERE la_vn30=1", conn_th)["symbol"].tolist()

    def sai_so(ngay_ds: list[str], k: float) -> dict:
        e_mh, e_a, e_b, rho, top3 = [], [], [], [], []
        for d in ngay_ds:
            dd = date.fromisoformat(d)
            ds_truoc = kho.phien_truoc(dd)
            if len(ds_truoc) < CH.tham_so("moc", "m1_toi_thieu_phien"):
                continue
            for sym in vn30:
                thuc = khung_tbl[(khung_tbl["ngay"] == d) & (khung_tbl["symbol"] == sym)].set_index("khung")["gt_khop"]
                if len(thuc) < 8:
                    continue
                hs = kho.ho_so_khung(sym, dd)
                truoc = khung_tbl[(khung_tbl["ngay"] == ds_truoc[0]) & (khung_tbl["symbol"] == sym)].set_index(
                    "khung")["gt_khop"]
                if hs.empty or truoc.empty:
                    continue
                for n in range(1, 7):   # sau n khung đã qua, dự báo các khung còn lại
                    da = list(thuc.index[:n])
                    con = list(thuc.index[n:])
                    r = thuc[da].sum() / hs.loc[da, "gt_khop"].sum() if hs.loc[da, "gt_khop"].sum() else 1
                    h = 1 + (r - 1) * n / (n + k)
                    du = hs.loc[con, "gt_khop"] * h
                    a = truoc.reindex(con)
                    b = pd.Series(truoc.mean(), index=con)
                    t = thuc[con]
                    e_mh += list((du - t).abs() / t)
                    e_a += list((a - t).abs() / t)
                    e_b += list((b - t).abs() / t)
                    if len(con) >= 3 and t.nunique() > 1 and du.nunique() > 1:
                        from scipy.stats import spearmanr
                        rho.append(spearmanr(du.values, t.values).statistic)
                du0 = hs.loc[thuc.index, "gt_khop"]
                top3.append(thuc.idxmax() in set(du0.nlargest(3).index))
        f = lambda x: float(np.nanmedian(x)) if len(x) else None  # noqa: E731
        return {"sai_so_mh": f(e_mh), "sai_so_moc_a": f(e_a), "sai_so_moc_b": f(e_b),
                "spearman_tv": f(rho), "ty_le_top3": float(np.mean(top3)) if top3 else None, "so_mau": len(e_mh)}

    tot_k, tot_e = 2.0, math.inf
    for k in cfg["b2_k_co"]:
        e = sai_so(hl[-3:], k)["sai_so_mh"]
        if e is not None and e < tot_e:
            tot_k, tot_e = k, e
    trong = sai_so(hl[-3:], tot_k)
    ngoai = sai_so(kt, tot_k)
    thang = bool(ngoai["sai_so_mh"] is not None and ngoai["sai_so_moc_a"] is not None and
                 ngoai["sai_so_mh"] < ngoai["sai_so_moc_a"] and ngoai["sai_so_mh"] < ngoai["sai_so_moc_b"])
    chi_so = {"k": tot_k, "trong_mau": trong, "ngoai_mau": ngoai}
    _luu_mo_hinh(conn_th, "B2", hl, kt, chi_so, thang)
    return chi_so


# ================================================================ C1: xác suất khớp lệnh chờ
DAC_TRUNG_C1 = ["k", "spread_tick", "phut_xep_hang", "lech_cung_chieu", "bien_dong", "log_gt_ngay"]


def _gia_lui(gia: float, chieu: str, k: int) -> int:
    return H.them_buoc(int(gia), -k if chieu == H.MUA else k)


def tao_mau_c1(ngay: date, thu_muc: Path | None, conn_th) -> int:
    """Đặt lệnh ảo LO ở các thời điểm lấy mẫu đều, chạy máy khớp, ghi nhãn khớp đủ trong h phút."""
    cfg = CH.thong_so()["du_bao"]
    c = R.mo(ngay, thu_muc)
    try:
        nguon = R.nguon_cua_ma(c)
        vn30 = R.ma_vn30(c)
        st = R.doc_static(c).set_index("symbol")
        rows = []
        kho = KhoMoc(conn_th)
        for sym in vn30:
            df = R.doc_quote(c, sym, nguon=nguon)
            if df.empty:
                continue
            tran = float(st.loc[sym, "ceiling_price"]) if sym in st.index else None
            san = float(st.loc[sym, "floor_price"]) if sym in st.index else None
            ds = K.anh_tu_df(df)
            ts_arr = np.array([a.ts_ms for a in ds])
            _, ph = CS.xu_ly_ma(df, tran, san, vn30=True)
            gtn = kho.gt_khop_ngay_tb(sym, ngay) or float(ph["gt_khop"].sum()) or 1.0
            for seg in (("09:20", "11:00"), ("13:00", "14:00")):
                for phut in range(CS._hhmm_giay(seg[0]) // 60, CS._hhmm_giay(seg[1]) // 60, cfg["c1_buoc_phut"]):
                    t_ms = ms_luc(ngay, phut)
                    i = int(np.searchsorted(ts_arr, t_ms, side="right")) - 1
                    if i < 0:
                        continue
                    A = ds[i]
                    if math.isnan(A.mid):
                        continue
                    hhmm = f"{phut // 60:02d}:{phut % 60:02d}"
                    truoc = ph[ph["phut"] < hhmm].tail(15)
                    tb_kl = max(float(truoc["kl_khop"].mean()) if len(truoc) else 0.0, 100.0)
                    bd = float(truoc["bien_dong_5p"].dropna().iloc[-1]) if truoc["bien_dong_5p"].notna().any() else 0.0
                    lech = float(truoc["lech_tv"].dropna().iloc[-1]) if truoc["lech_tv"].notna().any() else 0.0
                    sau = [a for a in ds[i:] if a.ts_ms <= t_ms + 30 * 60_000]
                    for chieu in (H.MUA, H.BAN):
                        best = A.b[0] if chieu == H.MUA else A.a[0]
                        for k in cfg["c1_k"]:
                            L = _gia_lui(best, chieu, k)
                            kl = max(100, int(cfg["c1_gia_tri"] / L / 100) * 100)
                            lenh = K.LenhAo(sym, chieu, kl, "LO", L, t_ms, tran, san)
                            K.chay(lenh, sau)
                            Q0 = lenh.tt.Q if lenh.ts_hieu_luc_ms else 0
                            nhan = {}
                            for kb in (lenh.tt, lenh.lq):
                                t_du = kb.khop[-1].ts_ms if kb.con_lai <= 0 and kb.khop else None
                                for h in cfg["c1_h_phut"]:
                                    nhan[f"khop_{h}_{kb.ten.lower()}"] = int(t_du is not None and
                                                                            t_du <= t_ms + h * 60_000)
                            rows.append({"ngay": ngay.isoformat(), "symbol": sym, "ts_ms": t_ms, "chieu": chieu,
                                         "k": k, "khung": CS.khung_cua_phut(hhmm),
                                         "spread_tick": (A.a[0] - A.b[0]) / H.buoc_gia(A.b[0]),
                                         "phut_xep_hang": math.log1p(Q0 / tb_kl),
                                         "lech_cung_chieu": lech if chieu == H.MUA else -lech,
                                         "bien_dong": bd, "log_gt_ngay": math.log(max(gtn, 1.0)), **nhan})
    finally:
        c.close()
    df = pd.DataFrame(rows)
    with conn_th:
        conn_th.execute("DELETE FROM mau_c1 WHERE ngay=?", (ngay.isoformat(),))
        if len(df):
            df.to_sql("mau_c1", conn_th, if_exists="append", index=False)
    return len(df)


def ms_luc(ngay: date, phut_trong_ngay: int) -> int:
    return int(datetime.combine(ngay, time(phut_trong_ngay // 60, phut_trong_ngay % 60), CH.VN_TZ).timestamp() * 1000)


def _ma_tran_c1(df: pd.DataFrame) -> np.ndarray:
    X = df[DAC_TRUNG_C1].astype(float).fillna(0.0).values
    kh = np.array([[1.0 if x == k else 0.0 for k in CS.ds_khung()] for x in df["khung"]])
    return np.hstack([X, kh])


class MoHinhC1:
    """Một hồi quy logistic cho mỗi h; kèm bảng tần suất (k, khung) làm mốc."""

    def __init__(self, models: dict, scaler, bang_tan_suat: dict):
        self.models, self.scaler, self.bang = models, scaler, bang_tan_suat

    def du_bao(self, dac_trung: list[dict]) -> pd.DataFrame:
        df = pd.DataFrame(dac_trung)
        X = self.scaler.transform(_ma_tran_c1(df))
        out = df[["k"]].copy()
        for h, m in self.models.items():
            out[f"p_{h}"] = m.predict_proba(X)[:, 1]
        return out


def huan_luyen_c1(conn_th) -> dict | None:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
    from sklearn.preprocessing import StandardScaler

    cfg = CH.thong_so()["du_bao"]
    phien = [r[0] for r in conn_th.execute(
        "SELECT p.ngay FROM phien p WHERE p.trang_thai='DAT' AND EXISTS (SELECT 1 FROM mau_c1 m WHERE m.ngay=p.ngay) "
        "ORDER BY p.ngay")]
    if len(phien) < cfg["toi_thieu_phien"]:
        return None
    hl, kt = chia_phien(phien)
    df = pd.read_sql_query("SELECT * FROM mau_c1", conn_th)
    tr, te = df[df["ngay"].isin(hl)], df[df["ngay"].isin(kt)]
    if tr.empty or te.empty:
        return None
    scaler = StandardScaler().fit(_ma_tran_c1(tr))
    Xtr, Xte = scaler.transform(_ma_tran_c1(tr)), scaler.transform(_ma_tran_c1(te))
    models, chi_so, thang_tat_ca = {}, {}, True
    bang = {}
    for h in cfg["c1_h_phut"]:
        y_tr, y_te = tr[f"khop_{h}_tt"].values, te[f"khop_{h}_tt"].values
        if len(set(y_tr)) < 2:
            thang_tat_ca = False
            continue
        # chọn C bằng cuốn chiếu theo ngày trên phần huấn luyện
        tot_c, tot_b = 1.0, math.inf
        for C in (0.01, 0.1, 1.0):
            bs = []
            for j in range(max(1, len(hl) - 3), len(hl)):
                a, b = tr["ngay"].isin(hl[:j]).values, (tr["ngay"] == hl[j]).values
                if a.sum() == 0 or b.sum() == 0 or len(set(y_tr[a])) < 2:
                    continue
                m = LogisticRegression(C=C, max_iter=500).fit(Xtr[a], y_tr[a])
                bs.append(brier_score_loss(y_tr[b], m.predict_proba(Xtr[b])[:, 1]))
            if bs and np.mean(bs) < tot_b:
                tot_c, tot_b = C, float(np.mean(bs))
        m = LogisticRegression(C=tot_c, max_iter=500).fit(Xtr, y_tr)
        models[h] = m
        p_tr, p_te = m.predict_proba(Xtr)[:, 1], m.predict_proba(Xte)[:, 1]
        tan = tr.groupby(["k", "khung"])[f"khop_{h}_tt"].mean()
        bang[h] = tan.to_dict()
        p_moc = np.array([tan.get((k, kh), y_tr.mean()) for k, kh in zip(te["k"], te["khung"])])
        hieu_chuan = []
        bins = np.linspace(0, 1, 11)
        idx = np.clip(np.digitize(p_te, bins) - 1, 0, 9)
        for bi in range(10):
            sel = idx == bi
            if sel.sum():
                hieu_chuan.append([float(p_te[sel].mean()), float(y_te[sel].mean()), int(sel.sum())])
        e = lambda y, p: {"brier": float(brier_score_loss(y, p)),  # noqa: E731
                          "log_loss": float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1])),
                          "auc": float(roc_auc_score(y, p)) if len(set(y)) > 1 else None}
        chi_so[str(h)] = {"C": tot_c, "trong_mau": e(y_tr, p_tr), "ngoai_mau": e(y_te, p_te),
                          "moc_ngoai_mau": e(y_te, p_moc), "hieu_chuan": hieu_chuan, "ty_le_khop": float(y_te.mean())}
        if chi_so[str(h)]["ngoai_mau"]["brier"] >= chi_so[str(h)]["moc_ngoai_mau"]["brier"]:
            thang_tat_ca = False
    if not models:
        return None
    _luu_mo_hinh(conn_th, "C1", hl, kt, chi_so, thang_tat_ca and len(models) == len(cfg["c1_h_phut"]),
                 MoHinhC1(models, scaler, bang))
    return chi_so


def nap_c1(conn_th) -> tuple[MoHinhC1 | None, bool]:
    """(mô hình, có thắng mốc). Thua mốc vẫn trả về để dùng bảng tần suất làm mốc."""
    for chi_thang in (True, False):
        mh = mo_hinh_moi_nhat(conn_th, "C1", chi_thang)
        if mh:
            p = Path(mh["duong_dan"]) / "mo_hinh.pkl"
            if p.exists():
                with open(p, "rb") as f:
                    return pickle.load(f), chi_thang
    return None, False


def xac_suat_khop(conn_th, dac_trung_hien_tai: dict, chieu: str) -> dict | None:
    """Xác suất khớp đủ cho k = 0..3 và mỗi h. Dùng mô hình nếu thắng mốc, không thì bảng tần suất."""
    mh, thang = nap_c1(conn_th)
    if mh is None:
        return None
    rows = [{**dac_trung_hien_tai, "k": k} for k in CH.tham_so("du_bao", "c1_k")]
    if thang:
        out = mh.du_bao(rows)
        nguon = "mô hình C1"
    else:
        out = pd.DataFrame(rows)[["k"]]
        for h, tan in mh.bang.items():
            out[f"p_{h}"] = [tan.get((r["k"], r.get("khung")), np.nan) for r in rows]
        nguon = "bảng tần suất (mô hình chưa thắng mốc)"
    return {"bang": out, "nguon": nguon}


# ================================================================ C2: chi phí 4 cách đặt lệnh
TEN_CACH = {"MTL_NGAY": "MTL ngay", "LO_DOI_UNG": "LO ở giá đối ứng tốt nhất",
            "LO_CHO_ROI_MTL": "LO chờ ở giá tốt nhất cùng phía, hết giờ thì MTL", "CHIA_NHO": "Chia nhỏ MTL"}


def _mo_phong_cach(cach: str, chieu: str, gia_tri: float, ds: list[K.Anh], t_ms: int, tran, san) -> dict | None:
    """Chạy một cách đặt lệnh từ thời điểm t; trả shortfall (TT) gồm phí."""
    cfg = CH.thong_so()["du_bao"]
    sau = [a for a in ds if a.ts_ms > t_ms - 60_000]
    truoc = [a for a in ds if a.ts_ms <= t_ms]
    if not truoc:
        return None
    A0 = truoc[-1]
    p_d = A0.mid
    if math.isnan(p_d):
        return None
    X = max(100, int(gia_tri / p_d / 100) * 100)
    khop_all, ket_thuc_ms, p_e = [], t_ms, p_d

    def chay_lenh(loai, kl, gia, tu_ms, den_ms):
        l = K.LenhAo("", chieu, kl, loai, gia, tu_ms, tran, san)
        K.chay(l, [a for a in sau if a.ts_ms <= den_ms])
        if not l.xong:
            cuoi = [a for a in sau if a.ts_ms <= den_ms]
            K.dong_lenh(l, cuoi[-1] if cuoi else None, "hết giờ chờ")
        return l

    gioi = t_ms + 40 * 60_000
    if cach == "MTL_NGAY":
        l = chay_lenh("MTL", X, None, t_ms, gioi)
        khop_all = l.tt.khop
        ket_thuc_ms, p_e = l.tt.ts_ket_thuc or t_ms, l.tt.p_e or p_d
    elif cach == "LO_DOI_UNG":
        gia = A0.a[0] if chieu == H.MUA else A0.b[0]
        if math.isnan(gia):
            return None
        l = chay_lenh("LO", X, gia, t_ms, t_ms + cfg["c2_cho_phut"] * 60_000)
        khop_all = l.tt.khop
        ket_thuc_ms, p_e = l.tt.ts_ket_thuc or t_ms, l.tt.p_e or p_d
    elif cach == "LO_CHO_ROI_MTL":
        gia = A0.b[0] if chieu == H.MUA else A0.a[0]
        if math.isnan(gia):
            return None
        het = t_ms + cfg["c2_cho_phut"] * 60_000
        l = chay_lenh("LO", X, gia, t_ms, het)
        khop_all = list(l.tt.khop)
        con = X - sum(k.kl for k in khop_all)
        ket_thuc_ms, p_e = l.tt.ts_ket_thuc or het, l.tt.p_e or p_d
        if con > 0:
            l2 = chay_lenh("MTL", con, None, het, het + 10 * 60_000)
            khop_all += l2.tt.khop
            ket_thuc_ms, p_e = l2.tt.ts_ket_thuc or het, l2.tt.p_e or p_d
    elif cach == "CHIA_NHO":
        n = cfg["c2_so_lenh_con"]
        con_kl = max(100, X // n // 100 * 100)
        for j in range(n):
            tj = t_ms + j * cfg["c2_cach_phut"] * 60_000
            kl = con_kl if j < n - 1 else max(100, X - con_kl * (n - 1))
            l = chay_lenh("MTL", kl, None, tj, tj + 5 * 60_000)
            khop_all += l.tt.khop
            ket_thuc_ms, p_e = l.tt.ts_ket_thuc or tj, l.tt.p_e or p_d
    sf = CP.shortfall(chieu, X, [(k.kl, k.gia) for k in khop_all], p_d, p_d, p_e)
    return {"tong_pct": sf["tong_pct"], "khop_lenh_pct": sf["khop_lenh_pct"], "co_hoi_pct": sf["co_hoi_pct"],
            "khop_du": sf["kl_khop"] >= X, "phut": (ket_thuc_ms - t_ms) / 60_000}


def thoi_diem_tuong_tu(conn_th, kho: KhoMoc, symbol: str, khung: str, ngay: date, spread_pct: float | None,
                       toi_da: int) -> list[tuple[str, str]]:
    """Các (ngày, phút) quá khứ cùng mã, cùng khung, spread cùng nhóm tam phân vị."""
    ls = kho.phut_lich_su(symbol, khung, ngay)
    if ls.empty:
        return []
    ls = ls.dropna(subset=["spread_pct_tv"])
    if spread_pct is not None and not math.isnan(spread_pct) and len(ls) >= 30:
        q1, q2 = ls["spread_pct_tv"].quantile([1 / 3, 2 / 3])
        nhom = 0 if spread_pct <= q1 else (1 if spread_pct <= q2 else 2)
        cung = ls[(ls["spread_pct_tv"].apply(lambda v: 0 if v <= q1 else (1 if v <= q2 else 2))) == nhom]
        if len(cung) >= 10:
            ls = cung
    ls = ls.sort_values(["ngay", "phut"])
    if len(ls) > toi_da:
        ls = ls.iloc[np.linspace(0, len(ls) - 1, toi_da).round().astype(int)]
    return list(zip(ls["ngay"], ls["phut"]))


def so_sanh_cach_dat(conn_th, symbol: str, chieu: str, gia_tri: float, ngay: date, khung: str | None,
                     spread_pct: float | None, thu_muc: Path | None = None, toi_da: int | None = None,
                     _cache: dict | None = None) -> pd.DataFrame | None:
    """Phân phối chi phí (%) của 4 cách đặt lệnh tại các thời điểm quá khứ tương tự."""
    if khung is None:
        return None
    kho = KhoMoc(conn_th)
    toi_da = toi_da or CH.tham_so("du_bao", "c2_so_thoi_diem")
    tds = thoi_diem_tuong_tu(conn_th, kho, symbol, khung, ngay, spread_pct, toi_da)
    if len(tds) < 5:
        return None
    cache = _cache if _cache is not None else {}
    kq = {c: [] for c in TEN_CACH}
    for d, phut in tds:
        key = (d, symbol)
        if key not in cache:
            c = R.mo(date.fromisoformat(d), thu_muc)
            try:
                st = R.doc_static(c).set_index("symbol")
                df = R.doc_quote(c, symbol)
            finally:
                c.close()
            tran = float(st.loc[symbol, "ceiling_price"]) if symbol in st.index else None
            san = float(st.loc[symbol, "floor_price"]) if symbol in st.index else None
            cache[key] = (K.anh_tu_df(df), tran, san)
        ds, tran, san = cache[key]
        hh, mm = phut.split(":")
        t_ms = ms_luc(date.fromisoformat(d), int(hh) * 60 + int(mm)) + 30_000
        for cach in TEN_CACH:
            r = _mo_phong_cach(cach, chieu, gia_tri, ds, t_ms, tran, san)
            if r:
                kq[cach].append(r)
    rows = []
    for cach, ds_r in kq.items():
        if not ds_r:
            continue
        ds_r = [r for r in ds_r if r["tong_pct"] is not None and not math.isnan(r["tong_pct"])]
        if not ds_r:
            continue
        v = np.array([r["tong_pct"] for r in ds_r], dtype=float)
        rows.append({"cach": cach, "ten": TEN_CACH[cach], "trung_vi_pct": float(np.median(v)),
                     "p10_pct": float(np.percentile(v, 10)), "p90_pct": float(np.percentile(v, 90)),
                     "khop_lenh_pct": float(np.median([r["khop_lenh_pct"] for r in ds_r])),
                     "co_hoi_pct": float(np.median([r["co_hoi_pct"] for r in ds_r])),
                     "ty_le_khop_du": float(np.mean([r["khop_du"] for r in ds_r])),
                     "phut_tv": float(np.median([r["phut"] for r in ds_r])), "so_thoi_diem": len(ds_r)})
    return pd.DataFrame(rows) if rows else None


def danh_gia_c2(conn_th, thu_muc: Path | None = None, so_ma: int = 5, so_thoi_diem: int = 6) -> dict | None:
    """Độ phủ ngoài mẫu: tỷ lệ chi phí thực (mô phỏng tại thời điểm đó) nằm trong khoảng 10–90 dự báo."""
    phien = [r[0] for r in conn_th.execute("SELECT ngay FROM phien WHERE trang_thai='DAT' ORDER BY ngay")]
    if len(phien) < CH.tham_so("du_bao", "toi_thieu_phien"):
        return None
    hl, kt = chia_phien(phien)
    vn30 = pd.read_sql_query("SELECT DISTINCT symbol FROM ngay_ma WHERE la_vn30=1 ORDER BY symbol",
                             conn_th)["symbol"].tolist()[:so_ma]
    trung, tong, trung_moc = 0, 0, 0
    cache: dict = {}
    for d in kt:
        dd = date.fromisoformat(d)
        for sym in vn30:
            ph = pd.read_sql_query("SELECT phut, khung, spread_pct_tv FROM phut WHERE ngay=? AND symbol=? AND "
                                   "spread_pct_tv IS NOT NULL ORDER BY phut", conn_th, params=[d, sym])
            if ph.empty:
                continue
            chon = ph.iloc[np.linspace(5, len(ph) - 40, so_thoi_diem).round().astype(int).clip(0, len(ph) - 1)]
            for _, r in chon.iterrows():
                bang = so_sanh_cach_dat(conn_th, sym, H.MUA, 100_000_000, dd, r["khung"], r["spread_pct_tv"],
                                        thu_muc, toi_da=12, _cache=cache)
                if bang is None:
                    continue
                c = R.mo(dd, thu_muc)
                try:
                    st = R.doc_static(c).set_index("symbol")
                    ds = K.anh_tu_df(R.doc_quote(c, sym))
                finally:
                    c.close()
                hh, mm = r["phut"].split(":")
                t_ms = ms_luc(dd, int(hh) * 60 + int(mm)) + 30_000
                for _, b in bang.iterrows():
                    thuc = _mo_phong_cach(b["cach"], H.MUA, 1e8, ds, t_ms, st.loc[sym, "ceiling_price"],
                                          st.loc[sym, "floor_price"])
                    if thuc is None:
                        continue
                    tong += 1
                    trung += int(b["p10_pct"] <= thuc["tong_pct"] <= b["p90_pct"])
    if tong == 0:
        return None
    phu = trung / tong
    chi_so = {"do_phu_10_90": phu, "so_mau": tong}
    _luu_mo_hinh(conn_th, "C2", hl, kt, chi_so, 0.7 <= phu <= 0.9)
    return chi_so
