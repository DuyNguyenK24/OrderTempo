"""
Cơ sở dữ liệu tổng hợp data/tong_hop.sqlite (đặc tả mục 7.2, 8, 10).

Chỉ tiến trình phân tích (phan_tich.py) ghi file này. Xây lại được hoàn toàn từ các file ngày.

Bảng:
  phien     một dòng mỗi ngày: kết luận chất lượng ĐẠT / CẦN XEM LẠI
  phut      chỉ số theo phút của từng mã (nền cho mốc so sánh, dự báo)
  khung     chỉ số theo khung 30 phút
  ngay_ma   số liệu cả ngày của từng mã (VWAP ngày, giá đóng cửa, độ phủ dữ liệu)
  mau_c1    mẫu huấn luyện mô hình xác suất khớp (tạo khi huấn luyện)
  mo_hinh   các lần huấn luyện mô hình dự báo
  kiem_chung kết quả K1–K10
"""

import json
import logging
import sqlite3
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.du_lieu import reader as R
from src.phan_tich.thi_truong import chi_so as CS

log = logging.getLogger("neo.phan_tich")

DAT, CAN_XEM_LAI = "DAT", "CAN_XEM_LAI"

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS phien (ngay TEXT PRIMARY KEY, trang_thai TEXT, trang_thai_tu_dong TEXT,
    uptime_pct REAL, loi_pct REAL, so_ma INTEGER, so_anh INTEGER, che_do_vn30 TEXT, gia_lap INTEGER,
    ghi_chu TEXT, ma_cau_hinh TEXT, cap_nhat_luc TEXT);
CREATE TABLE IF NOT EXISTS phut (ngay TEXT, symbol TEXT, phut TEXT, khung TEXT, n_anh REAL, mid_cuoi REAL,
    spread_tick_tv REAL, spread_pct_tv REAL, sau1_mua_tv REAL, sau1_ban_tv REAL, sau3_mua_tv REAL,
    sau3_ban_tv REAL, lech_tv REAL, gt_khop REAL, kl_khop REAL, kl_mua_cd REAL, kl_ban_cd REAL,
    bien_dong_5p REAL, cach_tran_tick REAL, cach_san_tick REAL, gia_cuoi REAL, co_du_lieu INTEGER,
    PRIMARY KEY (ngay, symbol, phut));
CREATE INDEX IF NOT EXISTS ix_phut_ma ON phut(symbol, khung, ngay);
CREATE TABLE IF NOT EXISTS khung (ngay TEXT, symbol TEXT, khung TEXT, spread_pct_tv REAL, spread_tick_tv REAL,
    sau1_mua_tv REAL, sau1_ban_tv REAL, sau3_mua_tv REAL, sau3_ban_tv REAL, gt_khop REAL, bien_dong_tv REAL,
    PRIMARY KEY (ngay, symbol, khung));
CREATE TABLE IF NOT EXISTS ngay_ma (ngay TEXT, symbol TEXT, la_vn30 INTEGER, nguon TEXT, tham_chieu REAL,
    tran REAL, san REAL, gia_dong_cua REAL, tong_kl REAL, tong_gt REAL, vwap_ngay REAL, avg_price_api REAL,
    so_phut_co_du_lieu INTEGER, du_phu INTEGER, PRIMARY KEY (ngay, symbol));
CREATE TABLE IF NOT EXISTS mau_c1 (ngay TEXT, symbol TEXT, ts_ms INTEGER, chieu TEXT, k INTEGER, khung TEXT,
    spread_tick REAL, phut_xep_hang REAL, lech_cung_chieu REAL, bien_dong REAL, log_gt_ngay REAL,
    khop_5_tt INTEGER, khop_15_tt INTEGER, khop_30_tt INTEGER, khop_5_lq INTEGER, khop_15_lq INTEGER,
    khop_30_lq INTEGER);
CREATE INDEX IF NOT EXISTS ix_mau_c1 ON mau_c1(ngay);
CREATE TABLE IF NOT EXISTS mo_hinh (id INTEGER PRIMARY KEY, ten TEXT, luc TEXT, phien_huan_luyen TEXT,
    phien_kiem_tra TEXT, chi_so_json TEXT, thang_moc INTEGER, duong_dan TEXT, ma_cau_hinh TEXT);
CREATE TABLE IF NOT EXISTS kiem_chung (ma TEXT, luc TEXT, ket_qua TEXT, tom_tat TEXT, chi_tiet_json TEXT);
"""


def mo_tong_hop(path: Path | None = None, chi_doc: bool = False) -> sqlite3.Connection:
    p = path or CH.tong_hop_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    if chi_doc:
        if not p.exists():
            conn = sqlite3.connect(p)
            conn.executescript(SCHEMA)
            conn.close()
        conn = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, check_same_thread=False)
        return conn
    conn = sqlite3.connect(p, check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn


def _thay_ngay(conn, bang: str, ngay: str, df: pd.DataFrame) -> None:
    conn.execute(f"DELETE FROM {bang} WHERE ngay=?", (ngay,))
    if len(df):
        df.to_sql(bang, conn, if_exists="append", index=False)


# ---------------------------------------------------------------- xử lý một ngày
def xu_ly_ngay(ngay: date, thu_muc: Path | None = None, conn_th: sqlite3.Connection | None = None,
               giu_ep: bool = True) -> dict:
    """Tính toàn bộ bảng tổng hợp cho một ngày; trả dòng `phien`."""
    own = conn_th is None
    conn_th = conn_th or mo_tong_hop()
    c = R.mo(ngay, thu_muc)
    try:
        nguon = R.nguon_cua_ma(c)
        st = R.doc_static(c).set_index("symbol") if True else None
        vn30 = set(R.ma_vn30(c))
        q = R.doc_quote(c, nguon=nguon)
        eod = R.doc_eod(c)
        ev = R.doc_event(c)
        gia_lap = R.la_gia_lap(c)
    finally:
        c.close()
    ns = ngay.isoformat()
    phut_all, khung_all, ngay_ma = [], [], []
    so_loi = 0
    so_anh = len(q)
    phut_co_vn30 = set()
    for sym, d in q.groupby("symbol", sort=True):
        s = st.loc[sym] if sym in st.index else None
        tran = float(s["ceiling_price"]) if s is not None and pd.notna(s["ceiling_price"]) else None
        san = float(s["floor_price"]) if s is not None and pd.notna(s["floor_price"]) else None
        ref = float(s["ref_price"]) if s is not None and pd.notna(s["ref_price"]) else None
        la_vn30 = sym in vn30
        a, ph = CS.xu_ly_ma(d.reset_index(drop=True), tran, san, vn30=la_vn30)
        so_loi += int((a["loi"] != "").sum()) + int((d["avg_check"] == 0).sum())
        lien_tuc = a[np.isin(a["phien"], ["LT_SANG", "LT_CHIEU"])]
        if la_vn30:
            phut_co_vn30 |= set(CS.phut_cua(lien_tuc["ts_ms"].values))
        ph.insert(0, "symbol", sym)
        ph.insert(0, "ngay", ns)
        phut_all.append(ph)
        kg = ph.dropna(subset=["khung"]).groupby("khung").agg(
            spread_pct_tv=("spread_pct_tv", "median"), spread_tick_tv=("spread_tick_tv", "median"),
            sau1_mua_tv=("sau1_mua_tv", "median"), sau1_ban_tv=("sau1_ban_tv", "median"),
            sau3_mua_tv=("sau3_mua_tv", "median"), sau3_ban_tv=("sau3_ban_tv", "median"),
            gt_khop=("gt_khop", "sum"), bien_dong_tv=("bien_dong_5p", "median")).reset_index()
        kg.insert(0, "symbol", sym)
        kg.insert(0, "ngay", ns)
        khung_all.append(kg)
        # số liệu cả ngày: ưu tiên ảnh cuối ngày (eod), không có thì ảnh cuối cùng
        e = eod[eod["symbol"] == sym]
        cuoi = e.iloc[-1] if len(e) else d.iloc[-1]
        tkl, tgt = float(cuoi["total_vol"] or 0), float(cuoi["total_val"] or 0)
        so_phut = int(ph["co_du_lieu"].sum())
        ngay_ma.append({"ngay": ns, "symbol": sym, "la_vn30": int(la_vn30), "nguon": nguon.get(sym),
                        "tham_chieu": ref, "tran": tran, "san": san, "gia_dong_cua": cuoi["last_price"],
                        "tong_kl": tkl, "tong_gt": tgt, "vwap_ngay": tgt / tkl if tkl else None,
                        "avg_price_api": cuoi["avg_price"], "so_phut_co_du_lieu": so_phut,
                        "du_phu": int(so_phut >= CH.tham_so("chat_luong", "ma_toi_thieu_phut_pct") / 100 *
                                      len(CS.phut_lien_tuc()))})
    tong_phut = len(CS.phut_lien_tuc())
    if not vn30:  # không có nguồn VN30 riêng: dùng mọi mã
        phut_co_vn30 = set().union(*[set(p.loc[p["co_du_lieu"] == 1, "phut"]) for p in phut_all]) if phut_all else set()
    uptime = 100 * len(phut_co_vn30 & set(CS.phut_lien_tuc())) / tong_phut
    loi_pct = 100 * so_loi / so_anh if so_anh else 100.0
    cq = CH.thong_so()["chat_luong"]
    tu_dong = DAT if (uptime >= cq["dat_uptime_pct"] and loi_pct <= cq["dat_loi_pct"]) else CAN_XEM_LAI
    mode = ev.loc[ev["kind"] == "mode", "detail"]
    trang_thai, ghi_chu = tu_dong, ""
    if giu_ep:
        cu = conn_th.execute("SELECT trang_thai, trang_thai_tu_dong, ghi_chu FROM phien WHERE ngay=?",
                             (ns,)).fetchone()
        if cu and cu[2] and cu[2].startswith("ÉP:"):
            trang_thai, ghi_chu = cu[0], cu[2]
    dong = {"ngay": ns, "trang_thai": trang_thai, "trang_thai_tu_dong": tu_dong, "uptime_pct": round(uptime, 2),
            "loi_pct": round(loi_pct, 3), "so_ma": len(ngay_ma), "so_anh": so_anh,
            "che_do_vn30": mode.iloc[-1] if len(mode) else None, "gia_lap": int(gia_lap), "ghi_chu": ghi_chu,
            "ma_cau_hinh": CH.ma_bam_cau_hinh(),
            "cap_nhat_luc": datetime.now(CH.VN_TZ).isoformat(timespec="seconds")}
    with conn_th:
        _thay_ngay(conn_th, "phut", ns, pd.concat(phut_all, ignore_index=True) if phut_all else pd.DataFrame())
        _thay_ngay(conn_th, "khung", ns, pd.concat(khung_all, ignore_index=True) if khung_all else pd.DataFrame())
        _thay_ngay(conn_th, "ngay_ma", ns, pd.DataFrame(ngay_ma))
        conn_th.execute("DELETE FROM phien WHERE ngay=?", (ns,))
        pd.DataFrame([dong]).to_sql("phien", conn_th, if_exists="append", index=False)
    if own:
        conn_th.close()
    log.info("Tổng hợp %s: %s (uptime %.1f%%, lỗi %.2f%%, %d mã)", ns, tu_dong, uptime, loi_pct, len(ngay_ma))
    return dong


def ep_trang_thai(ngay: date, trang_thai: str, ly_do: str, conn_th=None) -> None:
    own = conn_th is None
    conn_th = conn_th or mo_tong_hop()
    with conn_th:
        conn_th.execute("UPDATE phien SET trang_thai=?, ghi_chu=? WHERE ngay=?",
                        (trang_thai, f"ÉP: {ly_do}", ngay.isoformat()))
    if own:
        conn_th.close()


def cap_nhat_tat_ca(thu_muc: Path | None = None, xay_lai: bool = False, bao=print) -> list[dict]:
    """Tổng hợp mọi ngày chưa có (hoặc tất cả nếu xay_lai)."""
    p = CH.tong_hop_path() if thu_muc is None else (thu_muc / "tong_hop.sqlite")
    if xay_lai and p.exists():
        cu = mo_tong_hop(p)
        ep = cu.execute("SELECT ngay, trang_thai, ghi_chu FROM phien WHERE ghi_chu LIKE 'ÉP:%'").fetchall()
        cu.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(p) + suffix).unlink(missing_ok=True)
    else:
        ep = []
    conn = mo_tong_hop(p)
    da_co = {r[0] for r in conn.execute("SELECT ngay FROM phien").fetchall()}
    out = []
    for d in R.danh_sach_ngay(thu_muc):
        if d.isoformat() in da_co and not xay_lai:
            continue
        bao(f"  Tổng hợp {d} ...")
        try:
            out.append(xu_ly_ngay(d, thu_muc, conn))
        except Exception as e:  # noqa: BLE001
            log.exception("Lỗi khi tổng hợp %s", d)
            bao(f"  LỖI {d}: {e}")
    for ngay, tt, gc in ep:
        conn.execute("UPDATE phien SET trang_thai=?, ghi_chu=? WHERE ngay=?", (tt, gc, ngay))
    conn.commit()
    conn.close()
    return out


# ---------------------------------------------------------------- truy vấn dùng chung
def ds_phien(conn, chi_dat: bool = False, truoc: date | None = None) -> pd.DataFrame:
    sql = "SELECT * FROM phien WHERE 1=1"
    p = []
    if chi_dat:
        sql += " AND trang_thai='DAT'"
    if truoc:
        sql += " AND ngay < ?"
        p.append(truoc.isoformat())
    return pd.read_sql_query(sql + " ORDER BY ngay", conn, params=p)


def ghi_kiem_chung(conn, ma: str, ket_qua: str, tom_tat: str, chi_tiet: dict) -> None:
    with conn:
        conn.execute("INSERT INTO kiem_chung VALUES (?,?,?,?,?)",
                     (ma, datetime.now(CH.VN_TZ).isoformat(timespec="seconds"), ket_qua, tom_tat,
                      json.dumps(chi_tiet, ensure_ascii=False, default=str)))
