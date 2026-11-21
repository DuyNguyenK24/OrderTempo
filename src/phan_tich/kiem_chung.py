"""
Kiểm chứng K1–K12 và kiểm định "phiếu kiểm tra có thật sự có ích" (đặc tả mục 21.2–21.3).

Chạy: py cong_cu/phan_tich.py --kiem-chung   -> bao_cao_kiem_chung/<ngày>.md + bảng kiem_chung trong tong_hop.sqlite
Kết quả: DAT | KHONG_DAT | BAO_CAO (chỉ báo cáo số liệu) | CHUA_DU (chưa đủ dữ liệu).
"""

import hashlib
import math
import random
import tempfile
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
from src.phan_tich.thi_truong import tong_hop as T
from src.phan_tich.mo_phong.dong_ho import NguonNgay, ms_luc


def _kq(ma, ket_qua, tom_tat, **chi_tiet) -> dict:
    return {"ma": ma, "ket_qua": ket_qua, "tom_tat": tom_tat, "chi_tiet": chi_tiet}


def _anh(ts, phien, b, vb, a, va, last=math.nan, tv=0.0, tg=0.0, op=math.nan) -> K.Anh:
    f = lambda t: tuple(float(x) if x is not None else math.nan for x in t)  # noqa: E731
    return K.Anh(ts, phien, f(b), f(vb), f(a), f(va), float(last), float(tv), float(tg), float(op))


# ---------------------------------------------------------------- K1 luật
def k1_luat(thu_muc=None) -> dict:
    ca = [
        (H.phien_luc(time(8, 59, 59)) == "TRUOC_GIO"), (H.phien_luc(time(9, 0)) == "ATO"),
        (H.phien_luc(time(9, 15)) == "LT_SANG"), (H.phien_luc(time(11, 30)) == "NGHI_TRUA"),
        (H.phien_luc(time(13, 0)) == "LT_CHIEU"), (H.phien_luc(time(14, 30)) == "ATC"),
        (H.phien_luc(time(14, 45)) == "SAU_GIO"), (H.buoc_gia(9990) == 10), (H.buoc_gia(10000) == 50),
        (H.buoc_gia(49950) == 50), (H.buoc_gia(50000) == 100), (H.gia_hop_le_gan_nhat(25020) == (25000, 25050)),
        (H.them_buoc(10000, -1) == 9990), (H.them_buoc(9990, 1) == 10000),
        (H.gia_mtl_con_lai(25000, H.MUA, 25000, 20000) == 25000),
        (H.loai_lenh_hop_le("ATC") == ["LO", "ATC"]), (not H.duoc_huy("ATO")),
    ]
    tt = H.ThongTinMa("X", 25000, 26750, 23250)
    ma_loi = lambda yd, ph: sorted({x.ma for x in H.kiem_tra_lenh(yd, tt, ph)})  # noqa: E731
    ca += [ma_loi(H.YDinh("X", "MUA", 100, "MTL"), "ATC") == ["L02"],
           ma_loi(H.YDinh("X", "MUA", 150, "LO", 25020), "LT_SANG") == ["L03", "L05"],
           ma_loi(H.YDinh("X", "MUA", 100, "LO", 27000), "LT_SANG") == ["L04"],
           ma_loi(H.YDinh("X", "MUA", 600000, "LO", 25000), "LT_SANG") == ["L06"],
           ma_loi(H.YDinh("X", "MUA", 100, "LO", 25000), "NGHI_TRUA") == ["L01"],
           ma_loi(H.YDinh("X", "MUA", 100, "ATC"), "ATC") == ["C02"]]
    dat = sum(ca)
    sai_buoc, tong = 0, 0
    for d in R.danh_sach_ngay(thu_muc)[-3:]:
        c = R.mo(d, thu_muc)
        q = R.doc_quote(c, cot=["bid_price1", "ask_price1", "last_price"])
        c.close()
        G = q[["bid_price1", "ask_price1", "last_price"]].apply(pd.to_numeric, errors="coerce").values.ravel()
        G = G[~np.isnan(G)]
        sai_buoc += int((np.mod(G, CS.buoc_gia_vec(G)) != 0).sum())
        tong += len(G)
    ok = dat == len(ca)
    return _kq("K1", "DAT" if ok else "KHONG_DAT", f"{dat}/{len(ca)} ca luật đúng; {sai_buoc}/{tong} giá trong dữ liệu "
               f"không đúng bước giá", ca_dung=dat, so_ca=len(ca), gia_sai_buoc=sai_buoc, tong_gia=tong)


# ---------------------------------------------------------------- K2 máy khớp
def _kich_ban_k2() -> list[tuple[str, bool]]:
    out = []
    t0 = ms_luc(date(2026, 1, 5), time(10, 0))
    A0 = _anh(t0, "LT_SANG", (25000, 24950, 24900), (1000, 1000, 1000), (25050, 25100, 25150),
              (500, 800, 1000), 25000, 10000, 2.5e8)
    A1 = _anh(t0 + 2000, "LT_SANG", (25000, 24950, 24900), (1000, 1000, 1000), (25050, 25100, 25150),
              (500, 800, 1000), 25000, 10000, 2.5e8)
    # MTL mua 1000: 500 @25050 + 500 @25100
    l = K.chay(K.LenhAo("X", "MUA", 1000, "MTL", None, t0 - 1, 26750, 23250), [A0, A1])
    out.append(("MTL ăn 2 mức", [(k.kl, k.gia) for k in l.tt.khop] == [(500, 25050.0), (500, 25100.0)]))
    # LO mua 25000 đứng sau 1000; giao dịch bán chủ động 600 tại 25000 -> TT chưa khớp; thêm 600 -> khớp 200
    A2 = _anh(t0 + 4000, "LT_SANG", (25000, 24950, 24900), (400, 1000, 1000), (25050, 25100, 25150),
              (500, 800, 1000), 25000, 10600, 2.5e8 + 600 * 25000)
    A3 = _anh(t0 + 6000, "LT_SANG", (25000, 24950, 24900), (0, 1000, 1000), (25050, 25100, 25150),
              (500, 800, 1000), 25000, 11200, 2.5e8 + 1200 * 25000)
    l = K.chay(K.LenhAo("X", "MUA", 1000, "LO", 25000, t0 - 1, 26750, 23250), [A0, A1, A2, A3])
    out.append(("Hàng đợi TT: khớp 200 sau khi 1200 bán chủ động", l.tt.kl_khop == 200))
    # xuyên giá: có giao dịch ở 24950 < 25000 -> khớp hết
    A4 = _anh(t0 + 8000, "LT_SANG", (24950, 24900, 24850), (500, 1000, 1000), (25000, 25050, 25100),
              (300, 800, 1000), 24950, 12000, 2.5e8 + 1200 * 25000 + 800 * 24950)
    l = K.chay(K.LenhAo("X", "MUA", 1000, "LO", 25000, t0 - 1, 26750, 23250), [A0, A1, A2, A3, A4])
    out.append(("Xuyên giá khớp hết", l.tt.kl_khop == 1000 and l.tt.trang_thai == "KHOP_DU"))
    # ATC: LO mua 25100 > giá đóng cửa 25000 -> khớp đủ; LO 25000 = giá: TT không, LQ có
    t1 = ms_luc(date(2026, 1, 5), time(14, 31))
    B0 = _anh(t1, "ATC", (math.nan,) * 3, (math.nan,) * 3, (math.nan,) * 3, (math.nan,) * 3, 25000, 5e5, 1.25e10)
    B1 = _anh(ms_luc(date(2026, 1, 5), time(14, 45, 5)), "SAU_GIO", (25000, 24950, 24900), (1, 1, 1),
              (25050, 25100, 25150), (1, 1, 1), 25000, 6e5, 1.5e10)
    l = K.chay(K.LenhAo("X", "MUA", 1000, "LO", 25100, t1 - 1000, 26750, 23250), [B0, B0, B1])
    out.append(("ATC giá tốt hơn khớp đủ", l.tt.kl_khop == 1000))
    l = K.chay(K.LenhAo("X", "MUA", 1000, "LO", 25000, t1 - 1000, 26750, 23250), [B0, B0, B1])
    out.append(("ATC bằng giá: TT không, LQ có", l.tt.kl_khop == 0 and l.lq.kl_khop == 1000
                and l.tt.trang_thai == "HET_HAN"))
    # MTL không có đối ứng -> hủy
    C0 = _anh(t0, "LT_SANG", (25000, 24950, 24900), (1, 1, 1), (math.nan,) * 3, (math.nan,) * 3, 25000)
    l = K.chay(K.LenhAo("X", "MUA", 100, "MTL", None, t0 - 1, 26750, 23250), [C0, C0])
    out.append(("MTL không đối ứng bị hủy", l.tt.trang_thai == "HUY_TU_DONG"))
    return out


def _bat_bien(l: K.LenhAo) -> bool:
    for kb in (l.tt, l.lq):
        if kb.kl_khop > l.kl:
            return False
        for k in kb.khop:
            if l.ts_hieu_luc_ms is None or k.ts_ms < l.ts_hieu_luc_ms:
                return False
            if l.loai == "LO" and ((l.chieu == H.MUA and k.gia > l.gia + 1e-6) or
                                   (l.chieu == H.BAN and k.gia < l.gia - 1e-6)):
                return False
    return l.tt.kl_khop <= l.lq.kl_khop


def _lenh_ngau_nhien(thu_muc, so: int, hat: int = 1):
    rng = random.Random(hat)
    ds = R.danh_sach_ngay(thu_muc)
    out = []
    if not ds:
        return out
    cache = {}
    for _ in range(so):
        d = rng.choice(ds[-5:])
        if d not in cache:
            cache[d] = NguonNgay(d, thu_muc)
        n = cache[d]
        sym = rng.choice(n.vn30 or n.ds_ma())
        t = ms_luc(d, time(rng.choice([9, 10, 11, 13, 14]), rng.randint(0, 59), rng.randint(0, 59)))
        if H.phien_luc(datetime.fromtimestamp(t / 1000, CH.VN_TZ)) not in H.PHIEN_LIEN_TUC:
            continue
        A = n.anh_cuoi(sym, t)
        if A is None or pd.isna(A["bid_price1"]):
            continue
        tt = n.thong_tin_ma(sym)
        chieu = rng.choice([H.MUA, H.BAN])
        loai = rng.choice(["MTL", "LO"])
        gia = None
        if loai == "LO":
            gia = H.them_buoc(int(A["bid_price1"] if chieu == H.MUA else A["ask_price1"] or A["bid_price1"]),
                              rng.choice([-2, -1, 0, 1]) * (1 if chieu == H.MUA else -1))
        out.append((n, K.LenhAo(sym, chieu, rng.choice([100, 1000, 5000, 20000]), loai, gia, t, tt.tran, tt.san)))
    return out


def k2_khop(thu_muc=None, so: int = 200) -> dict:
    kb = _kich_ban_k2()
    dung = sum(ok for _, ok in kb)
    lenh = _lenh_ngau_nhien(thu_muc, so)
    bb = [ _bat_bien(K.chay(l, n.ds_anh(l.symbol))) for n, l in lenh]
    ok = dung == len(kb) and all(bb)
    return _kq("K2", "DAT" if ok else "KHONG_DAT", f"{dung}/{len(kb)} kịch bản dựng tay đúng; bất biến đúng "
               f"{sum(bb)}/{len(bb)} lệnh ngẫu nhiên", kich_ban={t: bool(o) for t, o in kb})


def k3_chi_phi(thu_muc=None, so: int = 100) -> dict:
    vd = CP.shortfall(H.MUA, 10000, [(6000, 25050)], 24975, 25025, 25300, 0.15)
    vd_ok = abs(vd["tong"] - 1_975_450) < 1e-6 and abs(vd["co_hoi"] - 1_300_000) < 1e-6
    oks = []
    for n, l in _lenh_ngau_nhien(thu_muc, so, hat=3):
        K.chay(l, n.ds_anh(l.symbol))
        if not l.xong:
            ds = n.ds_anh(l.symbol)
            K.dong_lenh(l, ds[-1] if ds else None)
        if l.p_a is None:
            continue
        sf = CP.shortfall(l.chieu, l.kl, [(k.kl, k.gia) for k in l.tt.khop], l.p_a, l.p_a, l.tt.p_e)
        oks.append(sf["kiem_tra"])
    ok = vd_ok and all(oks)
    return _kq("K3", "DAT" if ok else "KHONG_DAT", f"Ví dụ 14.2 = {vd['tong']:,.0f} đồng ({'đúng' if vd_ok else 'SAI'}); "
               f"bốn thành phần cộng đúng tổng ở {sum(oks)}/{len(oks)} lệnh".replace(",", "."))


def k4_vwap(conn_th) -> dict:
    d = pd.read_sql_query("SELECT vwap_ngay, avg_price_api FROM ngay_ma WHERE vwap_ngay IS NOT NULL AND "
                          "avg_price_api IS NOT NULL", conn_th)
    if d.empty:
        return _kq("K4", "CHUA_DU", "Chưa có dữ liệu")
    lech = (d["vwap_ngay"] - d["avg_price_api"]).abs() <= CS.buoc_gia_vec(d["avg_price_api"].values)
    ty = float(lech.mean())
    return _kq("K4", "DAT" if ty >= 0.99 else "KHONG_DAT", f"VWAP từ lũy kế khớp averagePrice ở {ty * 100:.2f}% mã-ngày",
               ty_le=ty, so=len(d))


def k5_chat_luong(conn_th) -> dict:
    p = T.ds_phien(conn_th)
    n = int((p["trang_thai"] == "DAT").sum()) if len(p) else 0
    return _kq("K5", "DAT" if n >= 10 else "CHUA_DU", f"{n} phiên ĐẠT / {len(p)} phiên", so_dat=n, tong=len(p))


def k6_chieu(thu_muc=None) -> dict:
    ds = R.danh_sach_ngay(thu_muc)
    if not ds:
        return _kq("K6", "CHUA_DU", "Chưa có dữ liệu")
    c = R.mo(ds[-1], thu_muc)
    vn30 = R.ma_vn30(c)[:10]
    dong_y, tong = 0, 0
    for sym in vn30:
        q = R.doc_quote(c, sym)
        a = CS.chieu_giao_dich(CS.chuan_hoa_anh(q))
        b = CS.chieu_giao_dich(CS.chuan_hoa_anh(q.iloc[::5].reset_index(drop=True)))
        for x in (a, b):
            x["phut"] = CS.phut_cua(x["ts_ms"].values)
        ga = a.groupby("phut")[["kl_mua_cd", "kl_ban_cd"]].sum()
        gb = b.groupby("phut")[["kl_mua_cd", "kl_ban_cd"]].sum()
        j = ga.join(gb, lsuffix="_a", rsuffix="_b", how="inner")
        j = j[(j.sum(axis=1) > 0)]
        sa = np.sign(j["kl_mua_cd_a"] - j["kl_ban_cd_a"])
        sb = np.sign(j["kl_mua_cd_b"] - j["kl_ban_cd_b"])
        dong_y += int((sa == sb).sum())
        tong += len(j)
    c.close()
    ty = dong_y / tong if tong else None
    return _kq("K6", "BAO_CAO", f"Chiều chủ động theo phút đồng thuận {ty * 100:.1f}% giữa dữ liệu đầy đủ và lấy thưa "
               f"1/5" if ty is not None else "Không đủ dữ liệu", ty_le=ty, so_phut=tong)


def k7_do_nhay(thu_muc=None, so: int = 80) -> dict:
    kq = {}
    lenh = _lenh_ngau_nhien(thu_muc, so, hat=7)
    for tre in (0, 1, 3):
        v_tt, v_lq = [], []
        for n, l0 in lenh:
            l = K.LenhAo(l0.symbol, l0.chieu, l0.kl, l0.loai, l0.gia, l0.ts_dat_ms, l0.tran, l0.san, tre)
            ds = n.ds_anh(l.symbol)
            K.chay(l, ds)
            if not l.xong:
                K.dong_lenh(l, ds[-1] if ds else None)
            if l.p_a is None:
                continue
            for kb, v in ((l.tt, v_tt), (l.lq, v_lq)):
                sf = CP.shortfall(l.chieu, l.kl, [(k.kl, k.gia) for k in kb.khop], l.p_a, l.p_a, kb.p_e)
                v.append(sf["tong_pct"])
        kq[f"do_tre_{tre}"] = {"TT_trung_vi_pct": float(np.nanmedian(v_tt)) if v_tt else None,
                               "LQ_trung_vi_pct": float(np.nanmedian(v_lq)) if v_lq else None, "so_lenh": len(v_tt)}
    tom = "; ".join(f"độ trễ {k[-1]}: TT {v['TT_trung_vi_pct'] or 0:.3f}%, LQ {v['LQ_trung_vi_pct'] or 0:.3f}%"
                    for k, v in kq.items())
    return _kq("K7", "BAO_CAO", tom, **kq)


def k8_tai_lap(thu_muc=None) -> dict:
    ds = R.danh_sach_ngay(thu_muc)
    if not ds:
        return _kq("K8", "CHUA_DU", "Chưa có dữ liệu")
    hashes = []
    for _ in range(2):
        with tempfile.TemporaryDirectory() as td:
            c = T.mo_tong_hop(Path(td) / "th.sqlite")
            T.xu_ly_ngay(ds[-1], thu_muc, c, giu_ep=False)
            df = pd.read_sql_query("SELECT * FROM phut ORDER BY symbol, phut", c)
            c.close()
            hashes.append(hashlib.sha1(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest())
    lenh = _lenh_ngau_nhien(thu_muc, 30, hat=11)
    giong = all(K.chay(K.LenhAo(**{**l.to_dict(), "tt": None, "lq": None}), n.ds_anh(l.symbol)).to_dict() ==
                K.chay(K.LenhAo(**{**l.to_dict(), "tt": None, "lq": None}), n.ds_anh(l.symbol)).to_dict()
                for n, l in lenh)
    ok = hashes[0] == hashes[1] and giong
    return _kq("K8", "DAT" if ok else "KHONG_DAT", f"Tổng hợp chạy 2 lần {'giống hệt' if hashes[0] == hashes[1] else 'KHÁC'}; "
               f"máy khớp chạy 2 lần {'giống hệt' if giong else 'KHÁC'}")


def k9_khong_nhin_truoc(thu_muc=None, conn_th=None, so: int = 20) -> dict:
    from src.phan_tich.lenh.phieu import lap_phieu
    ds = R.danh_sach_ngay(thu_muc)
    if not ds:
        return _kq("K9", "CHUA_DU", "Chưa có dữ liệu")
    rng = random.Random(5)
    d = ds[-1]
    day = NguonNgay(d, thu_muc)
    sai = 0
    for _ in range(so):
        sym = rng.choice(day.vn30 or day.ds_ma())
        t = ms_luc(d, time(rng.choice([9, 10, 13, 14]), rng.randint(16, 28)))
        yd = H.YDinh(sym, H.MUA, 1000, "MTL")
        p_day = lap_phieu(yd, day, t, conn_th)
        cat = NguonNgay(d, thu_muc)
        cat._quote[sym] = day._nap(sym)[day._nap(sym)["ts_ms"] <= t].copy()
        p_cat = lap_phieu(yd, cat, t, conn_th)
        cat.dong()
        a = [(x["ma"], x["diem"]) for x in p_day["truc"]]
        b = [(x["ma"], x["diem"]) for x in p_cat["truc"]]
        sai += int(a != b)
    day.dong()
    return _kq("K9", "DAT" if sai == 0 else "KHONG_DAT", f"{so - sai}/{so} phiếu giống hệt khi cắt dữ liệu tại thời điểm đặt")


def k10_an_toan() -> dict:
    from src.ket_noi.neo.rest import NeoRestClient
    chan = []
    for p in ("/trading/orders", "/TRADING/ORDERS/1", "//trading//orders"):
        try:
            NeoRestClient._check_path(p)
            chan.append(False)
        except PermissionError:
            chan.append(True)
    from src.ket_noi.ssi.rest import SSIClient
    for p in ("/api/v3/trading/order", "/api/v3/trading/fco/order", "/api/v3/data/../trading/order/batch"):
        try:
            SSIClient.kiem_tra_duong_dan(p)
            chan.append(False)
        except PermissionError:
            chan.append(True)
    from src.ket_noi.neo.logs import che, tim_nhay_cam
    phat_hien, da_che = [], 0
    for thu in ("src", "tests", "docs", "bao_cao_chat_luong", "ket_qua_kiem_thu", "bao_cao_kiem_chung", "logs"):
        g = CH.ROOT / thu
        if not g.exists():
            continue
        for f in g.rglob("*"):
            if not (f.is_file() and f.suffix in (".py", ".md", ".log", ".json", ".txt")):
                continue
            txt = f.read_text(encoding="utf-8", errors="ignore")
            loai = tim_nhay_cam(txt, ma_nguon=f.suffix == ".py")
            if loai and thu == "logs":
                # tệp log là của chính máy này, sinh ra trước khi có bộ lọc che: che tại chỗ rồi bỏ qua
                f.write_text(che(txt), encoding="utf-8")
                da_che += len(loai)
                continue
            phat_hien += [f"{f.relative_to(CH.ROOT).as_posix()} ({x})" for x in sorted(set(loai))]
    ok = all(chan) and not phat_hien
    return _kq("K10", "DAT" if ok else "KHONG_DAT",
               f"Chặn đường đặt lệnh thật: {sum(chan)}/{len(chan)}; thông tin nhạy cảm trong mã nguồn, tài liệu, báo cáo: "
               f"{len(phat_hien)}" + (f"; đã tự che {da_che} chỗ trong tệp log cũ" if da_che else ""),
               phat_hien=phat_hien[:20], da_che_log=da_che)


# ---------------------------------------------------------------- K11, K12: hai nguồn kiểm chứng lẫn nhau
def k11_neo_ssi(thu_muc=None) -> dict:
    """So số liệu cả ngày NEO (ảnh chụp cuối phiên) với tổng hợp ngày SSI: khối lượng khớp, mở/cao/thấp, giá trị.

    Chỉ so được khi bộ ghi có mặt tới hết phiên (ảnh chụp cuối từ 14:45): phiên dừng giữa chừng có lũy kế dở dang nên
    lệch là tất nhiên, không nói gì về chất lượng dữ liệu; các phiên đó được bỏ và ghi rõ trong kết quả. Ảnh chụp trước
    09:00 (bộ ghi chạy thử ngoài giờ) mang số của phiên trước nên cũng bỏ."""
    from src.du_lieu import lich_su as LS
    if not LS.co_lich_su(thu_muc):
        return _kq("K11", "CHUA_DU", "Chưa có lịch sử SSI (chạy cong_cu/tai_lich_su.py)")
    rows, bo = [], []
    for d in R.danh_sach_ngay(thu_muc):
        ssi = LS.ngay_ma(tu=d.isoformat(), den=d.isoformat(), thu_muc=thu_muc)
        if not len(ssi):
            continue
        c = R.mo(d, thu_muc)
        try:
            q = R.doc_quote(c, tu_ms=ms_luc(d, time(9, 0)), cot=["total_vol", "total_val", "open_price", "high_price",
                                                                 "low_price"])
        finally:
            c.close()
        if not len(q):
            continue
        if q["ts_ms"].max() < ms_luc(d, time(14, 45)):
            bo.append(f"{d:%d/%m} (bộ ghi dừng {datetime.fromtimestamp(q['ts_ms'].max() / 1000, CH.VN_TZ):%H:%M})")
            continue
        cuoi = q.sort_values("ts_ms").groupby("symbol").agg(kl=("total_vol", "max"), gt=("total_val", "max"),
                                                           mo=("open_price", "last"), cao=("high_price", "max"),
                                                           thap=("low_price", "min"))
        j = cuoi.join(ssi.set_index("symbol")[["kl_khop", "gt_khop", "mo", "cao", "thap"]], how="inner", rsuffix="_ssi")
        for sym, r in j.iterrows():
            if not r["kl_khop"]:
                continue
            rows.append({"ngay": d.isoformat(), "symbol": sym,
                         "kl_lech_pct": 100 * abs(r["kl"] - r["kl_khop"]) / r["kl_khop"],
                         "gt_lech_pct": 100 * abs(r["gt"] - r["gt_khop"]) / r["gt_khop"] if r["gt_khop"] else None,
                         "gia_khop": bool(r["mo"] == r["mo_ssi"] and r["cao"] == r["cao_ssi"] and r["thap"] == r["thap_ssi"])})
    if not rows:
        return _kq("K11", "CHUA_DU", "Chưa có phiên nào ghi tới hết phiên mà có cả tổng hợp SSI"
                   + (f"; bỏ {', '.join(bo)}" if bo else ""))
    df = pd.DataFrame(rows)
    ty_kl = float((df["kl_lech_pct"] <= 0.5).mean())
    ty_gia = float(df["gia_khop"].mean())
    ok = ty_kl >= 0.95 and ty_gia >= 0.95
    return _kq("K11", "DAT" if ok else "KHONG_DAT",
               f"{len(df)} mã-ngày, {df['ngay'].nunique()} phiên ghi tới hết phiên: khối lượng khớp lệch ≤ 0,5% ở "
               f"{ty_kl * 100:.1f}%; mở/cao/thấp trùng ở {ty_gia * 100:.1f}%; giá trị lệch trung vị "
               f"{df['gt_lech_pct'].median():.2f}%" + (f". Không so (thiếu cuối phiên): {', '.join(bo)}" if bo else ""),
               so_ma_ngay=len(df), ty_kl=ty_kl, ty_gia=ty_gia, gt_lech_trung_vi=float(df["gt_lech_pct"].median()),
               phien_bo=bo)


def k12_lee_ready_ssi(thu_muc=None) -> dict:
    """Chiều chủ động theo phút: Lee–Ready trên sổ lệnh NEO so với nhãn mua/bán chủ động của luồng khớp lệnh SSI."""
    dong_y, tong, so_lenh = 0, 0, 0
    for d in R.danh_sach_ngay(thu_muc):
        c = R.mo(d, thu_muc)
        try:
            tr = R.doc_trade(c)
            if not len(tr):
                continue
            so_lenh += len(tr)
            tr = tr[tr["side"].isin(["B", "S"])].copy()
            tr["phut"] = CS.phut_cua(tr["ts_ms"].values)
            tr["ky"] = np.where(tr["side"] == "B", tr["qty"], -tr["qty"])
            ssi = tr.groupby(["symbol", "phut"])["ky"].sum()
            for sym in tr["symbol"].unique():
                q = R.doc_quote(c, sym)
                if not len(q):
                    continue
                a = CS.chieu_giao_dich(CS.chuan_hoa_anh(q))
                a["phut"] = CS.phut_cua(a["ts_ms"].values)
                lr = a.groupby("phut").apply(lambda x: x["kl_mua_cd"].sum() - x["kl_ban_cd"].sum())
                s_sym = ssi.loc[sym] if sym in ssi.index.get_level_values(0) else pd.Series(dtype=float)
                j = pd.concat([lr.rename("lr"), s_sym.rename("ssi")], axis=1, join="inner")
                j = j[(j["lr"] != 0) & (j["ssi"] != 0)]
                dong_y += int((np.sign(j["lr"]) == np.sign(j["ssi"])).sum())
                tong += len(j)
        finally:
            c.close()
    if not tong:
        return _kq("K12", "CHUA_DU", "Chưa có dữ liệu luồng khớp lệnh SSI trong các file ngày"
                   + (f" ({so_lenh} lệnh nhưng không trùng phút với sổ lệnh NEO)" if so_lenh else ""))
    ty = dong_y / tong
    return _kq("K12", "BAO_CAO", f"Chiều chủ động theo phút: Lee–Ready (NEO) trùng nhãn SSI ở {ty * 100:.1f}% "
               f"trên {tong} mã-phút ({so_lenh} lệnh khớp SSI)", ty_le=ty, so_phut=tong, so_lenh=so_lenh)


# ---------------------------------------------------------------- 21.3 phiếu có ích không
def kiem_dinh_phieu(conn_th, thu_muc=None, buoc_phut: int = 15) -> dict:
    from scipy.stats import mannwhitneyu

    from src.phan_tich.thi_truong.du_bao import chia_phien
    from src.phan_tich.lenh.phieu import lap_phieu
    phien = [r[0] for r in conn_th.execute("SELECT ngay FROM phien WHERE trang_thai='DAT' ORDER BY ngay")]
    if len(phien) < 6:
        return _kq("P1", "CHUA_DU", "Cần ít nhất 6 phiên ĐẠT (5 làm mốc + 1 kiểm tra)")
    _, kt = chia_phien(phien) if len(phien) >= CH.tham_so("du_bao", "toi_thieu_phien") else (None, phien[-1:])
    rows = []
    for d in kt:
        dd = date.fromisoformat(d)
        n = NguonNgay(dd, thu_muc)
        for sym in n.vn30:
            ds = n.ds_anh(sym)
            for s in list(range(9 * 60 + 20, 11 * 60 + 25, buoc_phut)) + list(range(13 * 60 + 5, 14 * 60 + 25, buoc_phut)):
                t = ms_luc(dd, time(s // 60, s % 60))
                A = n.anh_cuoi(sym, t)
                if A is None or pd.isna(A["bid_price1"]) or pd.isna(A["ask_price1"]):
                    continue
                mid = (A["bid_price1"] + A["ask_price1"]) / 2
                kl = max(100, int(1e8 / mid / 100) * 100)
                for chieu in (H.MUA, H.BAN):
                    p = lap_phieu(H.YDinh(sym, chieu, kl, "MTL"), n, t, conn_th)
                    if not p["hop_le"] or not p["truc"]:
                        continue
                    l = K.chay(K.LenhAo(sym, chieu, kl, "MTL", None, t, None, None), ds, t + 60_000)
                    if l.p_a is None or not l.tt.khop:
                        continue
                    sf = CP.shortfall(chieu, kl, [(k.kl, k.gia) for k in l.tt.khop], mid, l.p_a, l.p_a, 0, 0)
                    mau = {x["ma"]: x["mau"] for x in p["truc"]}
                    rows.append({"ngay": d, "symbol": sym, "chieu": chieu, "chi_phi_pct":
                                 (sf["cham_tre_pct"] or 0) + (sf["khop_lenh_pct"] or 0),
                                 "co_do": "do" in mau.values(), "xanh_het": all(v == "xanh" for v in mau.values()),
                                 **{f"do_{k}": v == "do" for k, v in mau.items()},
                                 **{f"diem_{x['ma']}": x.get("diem") for x in p["truc"]}})
        n.dong()
    df = pd.DataFrame(rows)
    if df.empty or df["co_do"].sum() < 5 or df["xanh_het"].sum() < 5:
        return _kq("P1", "CHUA_DU", f"Không đủ mẫu đỏ/xanh ({len(df)} lệnh ảo)")

    def kiem(mask_a, mask_b):
        a, b = df.loc[mask_a, "chi_phi_pct"].values, df.loc[mask_b, "chi_phi_pct"].values
        if len(a) < 5 or len(b) < 5:
            return None
        u = mannwhitneyu(a, b, alternative="greater")
        rbs = 2 * u.statistic / (len(a) * len(b)) - 1
        return {"n_a": len(a), "n_b": len(b), "tv_a": float(np.median(a)), "tv_b": float(np.median(b)),
                "p": float(u.pvalue), "rank_biserial": float(rbs)}

    chinh = kiem(df["co_do"], df["xanh_het"])
    g = df.groupby(["symbol", "ngay", "co_do"])["chi_phi_pct"].median().reset_index()
    gop = None
    if g["co_do"].sum() >= 5 and (~g["co_do"]).sum() >= 5:
        u = mannwhitneyu(g.loc[g["co_do"], "chi_phi_pct"], g.loc[~g["co_do"], "chi_phi_pct"], alternative="greater")
        gop = {"p": float(u.pvalue), "n": len(g)}
    theo_truc = {}
    for ma in TRUC_P1:
        cot = f"do_{ma}"
        if cot in df:
            theo_truc[ma] = kiem(df[cot].fillna(False), ~df[cot].fillna(False))
    hieu_chinh = {ma: hieu_chinh_nguong(df, ma) for ma in TRUC_P1}
    ok = chinh and chinh["p"] < 0.05
    tom = (f"Lệnh MTL lúc phiếu có trục đỏ tốn trung vị {chinh['tv_a']:.3f}% so với {chinh['tv_b']:.3f}% lúc toàn "
           f"xanh (Mann–Whitney một phía p = {chinh['p']:.4f}, rank-biserial = {chinh['rank_biserial']:.2f}; "
           f"{chinh['n_a']} và {chinh['n_b']} lệnh)")
    return _kq("P1", "DAT" if ok else "KHONG_DAT", tom, chinh=chinh, gop_ma_ngay=gop, theo_truc=theo_truc,
               hieu_chinh=hieu_chinh, phien_kiem_tra=kt)


TRUC_P1 = ("R1", "R2", "R3", "R4", "R5", "R6")   # cả 6 trục: R3, R6 theo luật cũng phải được dữ liệu xác nhận
DAI_DIEM = [(0, 25), (25, 50), (50, 75), (75, 90), (90, 100.01)]


def hieu_chinh_nguong(df: pd.DataFrame, ma: str) -> dict | None:
    """Kiểm ngưỡng thiết kế bằng dữ liệu: chi phí khớp (%) theo dải điểm của một trục, và tương quan Spearman điểm–chi phí.
    Ngưỡng 75/90 hợp lý khi chi phí tăng dần theo dải và dải 75–90, 90–100 tốn hơn rõ phần dưới 75."""
    from scipy.stats import spearmanr
    cot = f"diem_{ma}"
    if cot not in df:
        return None
    d = df[[cot, "chi_phi_pct"]].dropna()
    if len(d) < 20 or d[cot].nunique() < 3:
        return None
    rho, p = spearmanr(d[cot], d["chi_phi_pct"])
    dai = []
    for a, b in DAI_DIEM:
        x = d.loc[(d[cot] >= a) & (d[cot] < b), "chi_phi_pct"]
        dai.append({"dai": f"{a}–{min(b, 100):.0f}", "n": int(len(x)),
                    "trung_vi_pct": float(x.median()) if len(x) else None})
    duoi = d.loc[d[cot] < 75, "chi_phi_pct"]
    tren = d.loc[d[cot] >= 75, "chi_phi_pct"]
    return {"n": int(len(d)), "spearman": float(rho), "p": float(p), "theo_dai": dai,
            "chenh_tu_75_pct": float(tren.median() - duoi.median()) if len(duoi) and len(tren) else None}


# ---------------------------------------------------------------- chạy tất cả
def chay_tat_ca(conn_th, thu_muc=None, bao=print) -> list[dict]:
    viec = [("K1", lambda: k1_luat(thu_muc)), ("K2", lambda: k2_khop(thu_muc)), ("K3", lambda: k3_chi_phi(thu_muc)),
            ("K4", lambda: k4_vwap(conn_th)), ("K5", lambda: k5_chat_luong(conn_th)), ("K6", lambda: k6_chieu(thu_muc)),
            ("K7", lambda: k7_do_nhay(thu_muc)), ("K8", lambda: k8_tai_lap(thu_muc)),
            ("K9", lambda: k9_khong_nhin_truoc(thu_muc, conn_th)), ("K10", k10_an_toan),
            ("K11", lambda: k11_neo_ssi(thu_muc)), ("K12", lambda: k12_lee_ready_ssi(thu_muc)),
            ("P1", lambda: kiem_dinh_phieu(conn_th, thu_muc))]
    out = []
    for ma, f in viec:
        bao(f"  {ma} ...")
        try:
            r = f()
        except Exception as e:  # noqa: BLE001
            r = _kq(ma, "LOI", f"Lỗi khi chạy: {type(e).__name__}: {e}")
        out.append(r)
        T.ghi_kiem_chung(conn_th, r["ma"], r["ket_qua"], r["tom_tat"], r["chi_tiet"])
        bao(f"    {r['ket_qua']}: {r['tom_tat']}")
    return out


def viet_bao_cao(kq: list[dict], thu_muc_ra: Path | None = None) -> Path:
    ra = thu_muc_ra or CH.bao_cao_kiem_chung_dir()
    ra.mkdir(parents=True, exist_ok=True)
    now = datetime.now(CH.VN_TZ)
    p = ra / f"{now:%Y-%m-%d_%H%M}.md"
    dong = [f"# Báo cáo kiểm chứng {now:%d/%m/%Y %H:%M}", "",
            f"Thư mục dữ liệu: `{CH.data_dir().name}/` · mã cấu hình `{CH.ma_bam_cau_hinh()}`", "",
            "| Mã | Kết quả | Tóm tắt |", "| --- | --- | --- |"]
    dong += [f"| {r['ma']} | {r['ket_qua']} | {r['tom_tat']} |" for r in kq]
    dong += ["", "Không phải khuyến nghị đầu tư."]
    p.write_text("\n".join(dong), encoding="utf-8")
    return p
