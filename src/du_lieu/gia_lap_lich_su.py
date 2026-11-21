"""
SINH LỊCH SỬ GIẢ LẬP (đúng dạng kho SSI) cho thư mục dữ liệu mẫu — để thử giao diện khi chưa có khóa SSI.

- Chỉ ghi vào thư mục mẫu (data_mau/), meta nguon=gia_lap; giao diện gắn nhãn "GIẢ LẬP".
- Những ngày đã có file NEO giả lập: nến phút dựng lại TỪ CHÍNH các ảnh chụp đó (giá khớp, khối lượng lũy kế),
  nên lịch sử và dữ liệu trong phiên khớp nhau như ngoài thực tế.
- Các ngày trước đó: giá đi ngẫu nhiên (biến động ngày 1,2–2,6%), khối lượng hình chữ U trong ngày, thỉnh thoảng
  có phiên đột biến; kết thúc đúng ở giá mở của ngày NEO đầu tiên.
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS
from src.du_lieu import reader as R
from src.luat.hose import buoc_gia

NGANH = ["Ngân hàng", "Bất động sản", "Công nghệ", "Thép", "Bán lẻ", "Dầu khí", "Thực phẩm", "Chứng khoán"]


def _phut_ngay() -> list[str]:
    out, t = [], datetime(2000, 1, 1, 9, 15)
    while t < datetime(2000, 1, 1, 14, 30):
        if not (datetime(2000, 1, 1, 11, 30) <= t < datetime(2000, 1, 1, 13, 0)):
            out.append(t.strftime("%H:%M"))
        t += timedelta(minutes=1)
    return out + ["14:45"]


PHUT = _phut_ngay()


def _tron(g: float) -> float:
    b = buoc_gia(g)
    return float(round(g / b) * b)


def _u(n: int) -> np.ndarray:
    x = np.linspace(0, 1, n)
    w = 0.5 + 2.2 * np.exp(-x / 0.08) + 1.4 * np.exp((x - 1) / 0.06)
    w[-1] *= 6        # ATC
    return w / w.sum()


def _ngay_truoc(den: date, so: int) -> list[date]:
    out, d = [], den
    while len(out) < so:
        d -= timedelta(days=1)
        if CH.la_ngay_giao_dich(d):
            out.append(d)
    return sorted(out)


def _phut_tu_neo(thu_muc: Path, ngay: date) -> tuple[dict, dict]:
    """Nến phút của các mã VN30 và chỉ số dựng từ file NEO một ngày."""
    c = R.mo(ngay, thu_muc)
    try:
        q = R.doc_quote(c)
        vn30 = set(R.ma_vn30(c))
        idx = R.doc_idx(c)
    finally:
        c.close()
    out: dict = {}
    tong: dict = {}
    if len(q):
        g = q.sort_values("ts_ms").groupby("symbol")
        tong = g.agg(kl=("total_vol", "max"), gt=("total_val", "max"), mo=("open_price", "last"),
                     cao=("high_price", "max"), thap=("low_price", "min"), dong=("last_price", "last")).to_dict("index")
        q = q[q["symbol"].isin(vn30) & q["last_price"].notna()].copy()
        q["hhmm"] = pd.to_datetime(q["ts_ms"], unit="ms", utc=True).dt.tz_convert(CH.VN_TZ).dt.strftime("%H:%M")
        q = q[q["hhmm"].isin(PHUT[:-1]) | (q["hhmm"] >= "14:30")]
        q.loc[q["hhmm"] >= "14:30", "hhmm"] = "14:45"
        for sym, g in q.groupby("symbol"):
            g = g.sort_values("ts_ms")
            vol = g["total_vol"].ffill().fillna(0).diff().clip(lower=0).fillna(0)
            b = g.assign(v=vol).groupby("hhmm").agg(o=("last_price", "first"), h=("last_price", "max"),
                                                    l=("last_price", "min"), c=("last_price", "last"), v=("v", "sum"))
            out[sym] = b
    ix: dict = {}
    if len(idx):
        idx = idx.copy()
        idx["hhmm"] = pd.to_datetime(idx["ts_ms"], unit="ms", utc=True).dt.tz_convert(CH.VN_TZ).dt.strftime("%H:%M")
        for code, g in idx.groupby("index_code"):
            g = g[g["hhmm"].isin(PHUT[:-1])]
            ix[code] = g.groupby("hhmm").agg(o=("value", "first"), h=("value", "max"), l=("value", "min"),
                                             c=("value", "last"), v=("total_vol", "last"))
    return out, ix, tong


def sinh_lich_su(thu_muc: Path, so_ngay: int = 250, hat_giong: int = 11, bao_tien_do=print) -> Path:
    if (thu_muc.resolve() == (CH.ROOT / "data").resolve()):
        raise SystemExit("Không sinh lịch sử giả lập vào data/ (thư mục dữ liệu thật).")
    rng = np.random.default_rng(hat_giong)
    ngay_neo = R.danh_sach_ngay(thu_muc)
    if not ngay_neo:
        raise SystemExit("Chưa có ngày NEO giả lập nào trong thư mục mẫu: chạy cong_cu/phan_tich.py --tao-du-lieu-mau trước.")
    p = LS.duong_dan(thu_muc)
    for suf in ("", "-wal", "-shm"):
        Path(str(p) + suf).unlink(missing_ok=True)
    kho = LS.KhoLichSu(thu_muc, gia_lap=True)
    neo = {d: _phut_tu_neo(thu_muc, d) for d in ngay_neo}
    c0 = R.mo(ngay_neo[0], thu_muc)
    st = R.doc_static(c0).set_index("symbol")
    tat_ca = sorted(st.index)
    vn30 = sorted(R.ma_vn30(c0))
    c0.close()
    truoc = _ngay_truoc(ngay_neo[0], so_ngay - len(ngay_neo))
    luc = datetime.now(CH.VN_TZ).isoformat(timespec="seconds")
    w = _u(len(PHUT))
    ngay_ma_rows, nen_ngay_rows = [], []

    def sinh_ma(sym: str, ref_dau: float, kl_tb: float, sigma: float, co_phut: bool, chi_so: bool = False):
        # đường giá ngày lùi từ ref_dau
        r = rng.normal(0.0004, sigma, len(truoc))
        cum = np.exp(np.cumsum(r))
        dong = cum * ref_dau / cum[-1]                  # giá đóng cửa từng ngày, ngày cuối = giá mở ngày NEO đầu
        phut_rows, ngay_rows = [], []
        prev = dong[0] / np.exp(r[0])
        for k, d in enumerate(truoc):
            dot_bien = rng.random() < 0.05
            kl_ngay = kl_tb * float(rng.lognormal(0, 0.35)) * (2.5 if dot_bien else 1.0)
            n = len(PHUT)
            vol_m = sigma / np.sqrt(n) * (1.8 if dot_bien else 1.0)
            buoc = rng.normal(0, vol_m, n) * np.sqrt(w * n)
            duong = prev * np.exp(np.cumsum(buoc))
            duong = duong * (dong[k] / duong[-1]) ** np.linspace(0, 1, n)
            if not chi_so:
                duong = np.array([_tron(x) for x in duong])
            mo = np.r_[prev if chi_so else _tron(prev * (1 + rng.normal(0, 0.002))), duong[:-1]]
            nhieu = np.abs(rng.normal(0, vol_m * 0.6, n)) * duong
            cao = np.maximum(mo, duong) + (0 if not chi_so else nhieu)
            thap = np.minimum(mo, duong) - (0 if not chi_so else nhieu)
            if not chi_so:
                cao = np.array([_tron(x + buoc_gia(x) * (rng.random() < 0.3)) for x in cao])
                thap = np.array([_tron(x - buoc_gia(x) * (rng.random() < 0.3)) for x in thap])
            v = np.maximum(0, (kl_ngay * w * rng.lognormal(0, 0.5, n))).round(-2 if not chi_so else 0)
            if co_phut:
                phut_rows += [(sym, f"{d.isoformat()} {hm}", d.isoformat(), float(a), float(b), float(c), float(e), int(f))
                              for hm, a, b, c, e, f in zip(PHUT, mo, cao, thap, duong, v)]
            ngay_rows.append((d.isoformat(), float(mo[0]), float(cao.max()), float(thap.min()), float(duong[-1]),
                              float(v.sum()), float((v * (cao + thap + duong) / 3).sum()), prev))
            prev = float(duong[-1])
        return phut_rows, ngay_rows

    # ---- cổ phiếu
    for i, sym in enumerate(tat_ca, 1):
        ref0 = float(st.loc[sym, "ref_price"] or 20000)
        b0 = neo[ngay_neo[0]][0].get(sym)
        kl_neo = [float(neo[d][0][sym]["v"].sum()) for d in ngay_neo if sym in neo[d][0]]
        kl_tb = float(np.mean(kl_neo)) if kl_neo else float(rng.uniform(2e5, 2e6))
        dau = float(b0["o"].iloc[0]) if b0 is not None and len(b0) else ref0
        sigma = float(rng.uniform(0.012, 0.026))
        phut, ngay = sinh_ma(sym, dau, kl_tb, sigma, sym in vn30)
        # các ngày NEO
        prev = ngay[-1][4] if ngay else dau
        for d in ngay_neo:
            b = neo[d][0].get(sym)
            t = neo[d][2].get(sym) or {}
            if (b is None or not len(b)) and not t.get("kl"):
                continue
            if sym in vn30 and b is not None and len(b):
                phut += [(sym, f"{d.isoformat()} {hm}", d.isoformat(), float(r.o), float(r.h), float(r.l), float(r.c), int(r.v))
                         for hm, r in b.iterrows()]
            if t.get("kl"):       # tổng hợp ngày = số cuối phiên của chính file NEO (như SSI ngoài thực tế)
                ngay.append((d.isoformat(), float(t["mo"]), float(t["cao"]), float(t["thap"]), float(t["dong"]),
                             float(t["kl"]), float(t["gt"]), prev))
            else:
                ngay.append((d.isoformat(), float(b["o"].iloc[0]), float(b["h"].max()), float(b["l"].min()),
                             float(b["c"].iloc[-1]), float(b["v"].sum()), float((b["v"] * b["c"]).sum()), prev))
            prev = float(ngay[-1][4])
        kho.ghi("nen_phut", phut)
        if sym in vn30:
            kho.ghi("nen_ngay", [(sym, d, o, h, l, c, int(v)) for d, o, h, l, c, v, gt, pr in ngay])
        rows = []
        for d, o, h, l, c, v, gt, pr in ngay:
            dat_mua, dat_ban = v * rng.uniform(1.1, 1.7), v * rng.uniform(1.1, 1.7)
            nn_m, nn_b = gt * rng.uniform(0.02, 0.12), gt * rng.uniform(0.02, 0.12)
            rows.append((sym, d, o, h, l, c, gt / v if v else c, c - pr, 100 * (c - pr) / pr if pr else 0, v, gt,
                         dat_mua, dat_mua / rng.uniform(800, 3000), dat_ban, dat_ban / rng.uniform(800, 3000),
                         nn_m / c, nn_m, nn_b / c, nn_b, 5e7, 2.4e8, 0.0, 0.0))
        kho.ghi("ngay_ma", rows)
        kho.ghi("tran_san", [(sym, d, "HOSE", _tron(pr * 1.069), _tron(pr * 0.931), pr) for d, o, h, l, c, v, gt, pr in ngay])
        for bang in (["nen_phut", "nen_ngay"] if sym in vn30 else []) + ["ngay_ma"]:
            kho.danh_dau(bang, sym, date.fromisoformat(ngay[0][0]), date.fromisoformat(ngay[-1][0]), len(ngay))
        if i % 10 == 0:
            bao_tien_do(f"  Lịch sử giả lập: {i}/{len(tat_ca)} mã")
    # ---- chỉ số
    for code, base in (("VN30", 1350.0), ("VNINDEX", 1280.0)):
        b0 = neo[ngay_neo[0]][1].get(code)
        dau = float(b0["o"].iloc[0]) if b0 is not None and len(b0) else base
        phut, ngay = sinh_ma(code, dau, 2e8, 0.011, True, chi_so=True)
        for d in ngay_neo:
            b = neo[d][1].get(code)
            if b is None or not len(b):
                continue
            phut += [(code, f"{d.isoformat()} {hm}", d.isoformat(), float(r.o), float(r.h), float(r.l), float(r.c),
                      0) for hm, r in b.iterrows()]
            ngay.append((d.isoformat(), float(b["o"].iloc[0]), float(b["h"].max()), float(b["l"].min()),
                         float(b["c"].iloc[-1]), 2e8, 5e12, ngay[-1][4]))
        kho.ghi("nen_phut", phut)
        kho.ghi("nen_ngay", [(code, d, o, h, l, c, int(v)) for d, o, h, l, c, v, gt, pr in ngay])
        nm = LS.ngay_ma(thu_muc=thu_muc)
        rows = []
        for d, o, h, l, c, v, gt, pr in ngay:
            x = nm[nm["ngay"] == d]
            tang, giam = int((x["thay_doi"] > 0).sum()) * 9, int((x["thay_doi"] < 0).sum()) * 9
            td_m, td_b = rng.uniform(3e11, 9e11), rng.uniform(3e11, 9e11)
            nn_m, nn_b = rng.uniform(8e11, 2e12), rng.uniform(8e11, 2e12)
            rows.append((code, d, c, c - pr, 100 * (c - pr) / pr if pr else 0, v, gt * (0.4 if code == "VN30" else 1),
                         v * 0.05, gt * 0.06, tang, giam, max(0, 400 - tang - giam), int(rng.integers(0, 8)),
                         int(rng.integers(0, 5)), td_m / 30000, td_m, td_b / 30000, td_b, nn_m / 30000, nn_m,
                         nn_b / 30000, nn_b))
        kho.ghi("ngay_chi_so", rows)
        for bang in ("nen_phut", "nen_ngay", "ngay_chi_so"):
            kho.danh_dau(bang, code, date.fromisoformat(ngay[0][0]), date.fromisoformat(ngay[-1][0]), len(ngay))
    # ---- danh mục, sự kiện
    kho.ghi("dm_ma", [(s, "HOSE", f"Công ty giả lập {s}", NGANH[i % len(NGANH)], 5e8, "2015-01-05", luc)
                      for i, s in enumerate(tat_ca)])
    ev = []
    for s in rng.choice(tat_ca, size=min(6, len(tat_ca)), replace=False):
        d = truoc[int(rng.integers(0, len(truoc)))]
        ev.append((str(s), d.isoformat(), "Trả cổ tức bằng tiền (giả lập)", (d + timedelta(days=1)).isoformat(),
                   (d + timedelta(days=30)).isoformat(), "HOSE", "0.1"))
    kho.ghi("su_kien", ev)
    kho.conn.execute("INSERT OR REPLACE INTO meta VALUES ('vn30', ?)", (json.dumps(vn30),))
    kho.danh_dau("tran_san", "ALL", truoc[0], ngay_neo[-1], 0)
    kho.danh_dau("su_kien", "ALL", truoc[0], ngay_neo[-1], len(ev))
    kho.dong()
    return p
