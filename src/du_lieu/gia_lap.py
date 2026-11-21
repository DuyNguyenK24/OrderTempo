"""
SINH DỮ LIỆU GIẢ LẬP để thử hệ thống khi chưa đủ phiên thật.

- Ghi vào thư mục RIÊNG (mặc định data_mau/), không bao giờ ghi vào data/ chứa dữ liệu thật.
- Mỗi file có meta gia_lap=1; giao diện hiện nhãn "DỮ LIỆU GIẢ LẬP" khi đọc các file này.
- Mã giả: M01–M20 (vai trò rổ VN30), H01–H15 (mã HOSE khác). Không trùng mã thật.
- Dùng đúng DayStore của bộ thu thập, với bản ghi đúng dạng NEO API trả về, nên đi qua cùng đường ống.

Mô hình: giá giữa đi ngẫu nhiên theo bước giá; cường độ khớp hình chữ U trong ngày; spread thường 1 bước giá,
rộng hơn đầu phiên và khi có "cú sốc" (một vài mã, một vài ngày) để phiếu kiểm tra có tình huống đỏ thật sự.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np

from src import cau_hinh as CH
from src.du_lieu.store import DayStore
from src.luat.hose import buoc_gia, them_buoc

VN30_GIA = [f"M{i:02d}" for i in range(1, 31)]
KHAC_GIA = [f"H{i:02d}" for i in range(1, 21)]


def _lam_tron(g: float) -> int:
    b = buoc_gia(g)
    return int(round(g / b) * b)


def _cuong_do(t_giay: np.ndarray) -> np.ndarray:
    """Cường độ khớp theo giờ (chữ U): cao đầu phiên sáng và cuối phiên chiều."""
    h = t_giay / 3600.0
    sang = np.exp(-(h - 9.25) / 0.6)
    chieu = np.exp((h - 14.5) / 0.5)
    return 0.35 + 1.6 * sang + 1.2 * chieu


@dataclass
class _Ma:
    symbol: str
    ref: int
    tran: int
    san: int
    thanh_khoan: float   # hệ số quy mô khối lượng
    mid_tick: float      # giá giữa tính theo "đơn vị giá"
    so_cu: int = 0


def _tao_ma(rng, symbol: str, ref: int, vn30: bool, tk: float | None = None) -> _Ma:
    tran = _lam_tron(ref * 1.07 - buoc_gia(ref * 1.07) / 2)
    san = _lam_tron(ref * 0.93 + buoc_gia(ref * 0.93) / 2)
    if tk is None:
        tk = rng.uniform(3, 12) if vn30 else rng.uniform(0.3, 2.5)
    return _Ma(symbol, ref, tran, san, tk * rng.uniform(0.85, 1.15), float(ref))


def _ngay_giao_dich(den: date, so_ngay: int) -> list[date]:
    out, d = [], den
    while len(out) < so_ngay:
        if CH.la_ngay_giao_dich(d):
            out.append(d)
        d -= timedelta(days=1)
    return sorted(out)


def _ban_ghi(m: _Ma, ngay: date, book: dict, ts_txt: str | None, tong_kl: int, tong_gt: int, last: int,
             open_p: int, hi: int, lo: int) -> dict:
    r = {"symbol": m.symbol, "stockName": f"Cong ty gia lap {m.symbol}", "exchangeCode": "HOSE",
         "marketCode": "HOSE", "stockType": "ST", "tradingDate": ngay.isoformat(), "tradingStatus": "NORMAL",
         "refPrice": m.ref, "ceilingPrice": m.tran, "floorPrice": m.san, "listedShare": 500_000_000,
         "closePrice": last, "closeVol": 100, "openPrice": open_p, "highPrice": hi, "lowPrice": lo,
         "totalTradingVolume": tong_kl, "totalTradingValue": tong_gt,
         "averagePrice": round(tong_gt / tong_kl, 2) if tong_kl else None,
         "foreignBuyVolume": tong_kl // 20, "foreignSellVolume": tong_kl // 25,
         "foreignBuyValue": tong_gt // 20, "foreignSellValue": tong_gt // 25, "foreignRemain": 10_000_000,
         "foreignRoom": 245_000_000}
    for i in (1, 2, 3):
        r[f"bidPrice{i}"] = book[f"b{i}"]
        r[f"bidVol{i}"] = book[f"vb{i}"]
        r[f"askPrice{i}"] = book[f"a{i}"]
        r[f"askVol{i}"] = book[f"va{i}"]
    if ts_txt:
        r["bidPrice1"] = ts_txt
    return r


def sinh_mot_ngay(thu_muc: Path, ngay: date, rng: np.random.Generator, gia_dau: dict[str, int],
                  vn30: list[str] | None = None, khac: list[str] | None = None, giay_vn30: int = 3,
                  thanh_khoan: dict[str, float] | None = None) -> dict[str, int]:
    """Sinh một ngày; trả giá đóng cửa để làm tham chiếu ngày sau."""
    p = thu_muc / f"{ngay.isoformat()}.sqlite"
    if p.exists():
        p.unlink()
    store = DayStore(thu_muc, ngay)
    store.conn.execute("INSERT OR REPLACE INTO meta VALUES ('gia_lap','1')")
    vn30 = vn30 if vn30 is not None else VN30_GIA
    khac = khac if khac is not None else KHAC_GIA
    tk = thanh_khoan or {}
    ds = [_tao_ma(rng, s, gia_dau[s], s in vn30, tk.get(s)) for s in vn30 + khac]
    n = len(ds)
    soc = set(rng.choice(n, size=rng.integers(0, 4), replace=False).tolist())   # mã bị "sốc" hôm nay
    gio_soc = {i: rng.uniform(9.6 * 3600, 14.2 * 3600) for i in soc}
    tong_kl = np.zeros(n, dtype=np.int64)
    tong_gt = np.zeros(n, dtype=np.int64)
    last = np.array([m.ref for m in ds], dtype=np.int64)
    open_p = np.zeros(n, dtype=np.int64)
    hi = last.copy()
    lo = last.copy()
    tz = CH.VN_TZ
    store.log_event(datetime.combine(ngay, time(8, 55), tz), "start", "du lieu gia lap")
    store.log_event(datetime.combine(ngay, time(8, 55), tz), "mode", "GIA LAP (REST 2 giay)")

    def book_cua(i: int, spread_buoc: int, t_giay: float) -> dict:
        m = ds[i]
        mid = m.mid_tick
        b = buoc_gia(mid)
        b1 = _lam_tron(mid - b / 2 * spread_buoc)
        b1 = min(max(b1, m.san), m.tran)
        a1 = min(them_buoc(b1, spread_buoc), m.tran)
        quy_mo = m.thanh_khoan * (1.0 + 0.5 * _cuong_do(np.array([t_giay]))[0])
        vols = (rng.lognormal(np.log(quy_mo * 3000), 0.7, size=6) // 100 * 100 + 100).astype(int)
        bk = {"b1": b1, "a1": a1, "b2": them_buoc(b1, -1), "b3": them_buoc(b1, -2),
              "a2": them_buoc(a1, 1), "a3": them_buoc(a1, 2)}
        for k, v in zip(("vb1", "vb2", "vb3", "va1", "va2", "va3"), vols):
            bk[k] = int(v)
        for i in (2, 3):   # sàn không hiện mức giá ngoài trần/sàn
            if bk[f"a{i}"] > m.tran:
                bk[f"a{i}"], bk[f"va{i}"] = None, None
            if bk[f"b{i}"] < m.san:
                bk[f"b{i}"], bk[f"vb{i}"] = None, None
        if b1 >= m.tran:   # trần: trắng bên bán
            bk.update({"a1": None, "a2": None, "a3": None, "va1": None, "va2": None, "va3": None})
        if a1 <= m.san:
            bk.update({"b1": None, "b2": None, "b3": None, "vb1": None, "vb2": None, "vb3": None})
        return bk

    def ts(t_giay: float) -> datetime:
        return datetime.combine(ngay, time(0), tz) + timedelta(seconds=t_giay)

    def chup(t_giay: float, src: str, chi: list[int], text: str | None = None):
        now = ts(t_giay)
        for i in chi:
            m = ds[i]
            sp = spread[i]
            bk = book_cua(i, sp, t_giay)
            store.add_stock(src, _ban_ghi(m, ngay, bk, text, int(tong_kl[i]), int(tong_gt[i]), int(last[i]),
                                          int(open_p[i]), int(hi[i]), int(lo[i])), now)

    def chup_chi_so(t_giay: float):
        now = ts(t_giay)
        thay = np.array([(last[i] - ds[i].ref) / ds[i].ref for i in range(len(vn30))])
        for code, base in (("VN30", 1350.0), ("VNINDEX", 1280.0)):
            v = base * (1 + float(thay.mean()))
            store.add_index("rest_index", {"indexCode": code, "indexValue": round(v, 2),
                                           "indexChange": round(v - base, 2),
                                           "indexPercentChange": round(float(thay.mean()) * 100, 2),
                                           "totalVolume": int(tong_kl.sum()), "totalValue": int(tong_gt.sum()),
                                           "advances": int((thay > 0).sum()), "declines": int((thay < 0).sum()),
                                           "noChange": int((thay == 0).sum()), "marketStatus": phien_api,
                                           "indexTime": now.strftime("%H:%M:%S"), "tradingDate": ngay.isoformat()},
                              now)
        store.add_session("rest_status", {"marketCode": "HOSE", "marketStatus": phien_api}, now)

    vn30_idx = list(range(len(vn30)))
    tat_ca = list(range(n))
    spread = np.ones(n, dtype=int)
    phien_api = "PRE"
    # ---- ATO 09:00–09:15: sổ lệnh có chữ ATO, chưa khớp
    phien_api = "ATO"
    for t in np.arange(9 * 3600, 9.25 * 3600, giay_vn30):
        spread[:] = 2
        chup(t, "rest_vn30", vn30_idx, "ATO")
        if int(t) % 10 == 0:
            chup(t, "rest_hose", tat_ca, "ATO")
        if int(t) % 5 == 0:
            chup_chi_so(t)
    # khớp ATO tại 09:15
    for i, m in enumerate(ds):
        m.mid_tick = m.ref * (1 + rng.normal(0, 0.006))
        g = min(max(_lam_tron(m.mid_tick), m.san), m.tran)
        kl = int(rng.lognormal(np.log(m.thanh_khoan * 20000), 0.5)) // 100 * 100 + 100
        last[i], open_p[i], hi[i], lo[i] = g, g, g, g
        tong_kl[i] += kl
        tong_gt[i] += kl * g
    # ---- liên tục: mô phỏng từng giây
    phien_api = "LO"
    phan_doan = [(9.25 * 3600, 11.5 * 3600), (13 * 3600, 14.5 * 3600)]
    for (t0, t1) in phan_doan:
        for t in np.arange(t0, t1, 1.0):
            cd = _cuong_do(np.array([t]))[0]
            for i, m in enumerate(ds):
                b = buoc_gia(m.mid_tick)
                vol_mult = 1.0
                if i in soc and gio_soc[i] <= t < gio_soc[i] + 1200:
                    vol_mult = 4.0
                    spread[i] = int(rng.choice([2, 3, 4]))
                else:
                    spread[i] = 1 if rng.random() > 0.08 * (1 + (t < 9.6 * 3600)) else 2
                step = rng.normal(0, 0.35 * vol_mult)
                m.mid_tick = float(np.clip(m.mid_tick + step * b, m.san, m.tran))
                lam = 0.12 * cd * m.thanh_khoan / 3
                so_lenh = rng.poisson(lam)
                for _ in range(so_lenh):
                    mua = rng.random() < 0.5
                    bk_b1 = _lam_tron(m.mid_tick - b / 2 * spread[i])
                    gia = them_buoc(bk_b1, int(spread[i])) if mua else bk_b1
                    gia = int(min(max(gia, m.san), m.tran))
                    kl = int(rng.lognormal(np.log(800 * m.thanh_khoan), 0.9)) // 100 * 100 + 100
                    last[i] = gia
                    tong_kl[i] += kl
                    tong_gt[i] += kl * gia
                    hi[i] = max(hi[i], gia)
                    lo[i] = min(lo[i], gia)
            if int(t) % giay_vn30 == 0:
                chup(t, "rest_vn30", vn30_idx)
            if int(t) % 10 == 0:
                chup(t, "rest_hose", tat_ca)
            if int(t) % 5 == 0:
                chup_chi_so(t)
            if int(t) % 60 == 0:
                store.commit()
        if t1 < 12 * 3600:   # nghỉ trưa: vài ảnh chụp thưa
            phien_api = "BREAK"
            for t in np.arange(11.5 * 3600, 13 * 3600, 60):
                chup(t, "rest_vn30", vn30_idx)
                chup_chi_so(t)
            phien_api = "LO"
    # ---- ATC 14:30–14:45
    phien_api = "ATC"
    for t in np.arange(14.5 * 3600, 14.75 * 3600, giay_vn30):
        chup(t, "rest_vn30", vn30_idx, "ATC")
        if int(t) % 10 == 0:
            chup(t, "rest_hose", tat_ca, "ATC")
        if int(t) % 5 == 0:
            chup_chi_so(t)
    for i, m in enumerate(ds):
        g = min(max(_lam_tron(m.mid_tick + rng.normal(0, 1) * buoc_gia(m.mid_tick)), m.san), m.tran)
        kl = int(rng.lognormal(np.log(m.thanh_khoan * 30000), 0.5)) // 100 * 100 + 100
        last[i] = g
        tong_kl[i] += kl
        tong_gt[i] += kl * g
        hi[i] = max(hi[i], g)
        lo[i] = min(lo[i], g)
    phien_api = "CLOSE"
    chup(14.75 * 3600 + 2, "rest_vn30", vn30_idx)
    chup(14.75 * 3600 + 10, "rest_hose", tat_ca)
    chup_chi_so(14.75 * 3600 + 10)
    chup(15 * 3600 + 60, "eod", tat_ca)
    store.log_event(ts(15 * 3600 + 60), "eod", f"{n} ma")
    store.log_event(ts(15 * 3600 + 300), "stop", "du lieu gia lap")
    store.close()
    return {m.symbol: int(last[i]) for i, m in enumerate(ds)}


def sinh(thu_muc: Path, so_ngay: int = 10, den_ngay: date | None = None, hat_giong: int = 7,
         so_vn30: int = 20, so_khac: int = 15, giay_vn30: int = 3, bao_tien_do=print) -> list[Path]:
    thu_muc.mkdir(parents=True, exist_ok=True)
    (thu_muc / "DU_LIEU_GIA_LAP.txt").write_text(
        "Thu muc nay chua DU LIEU GIA LAP de thu he thong. Khong phai du lieu thi truong that.\n", encoding="utf-8")
    rng = np.random.default_rng(hat_giong)
    den = den_ngay or (datetime.now(CH.VN_TZ).date() - timedelta(days=1))
    vn30, khac = VN30_GIA[:so_vn30], KHAC_GIA[:so_khac]
    gia = {s: _lam_tron(float(rng.uniform(8_000, 90_000))) for s in vn30 + khac}
    tk = {s: (rng.uniform(3, 12) if s in vn30 else rng.uniform(0.3, 2.5)) for s in vn30 + khac}
    out = []
    for d in _ngay_giao_dich(den, so_ngay):
        bao_tien_do(f"  Sinh ngày {d} ...")
        gia = sinh_mot_ngay(thu_muc, d, rng, gia, vn30, khac, giay_vn30, tk)
        out.append(thu_muc / f"{d.isoformat()}.sqlite")
    return out
