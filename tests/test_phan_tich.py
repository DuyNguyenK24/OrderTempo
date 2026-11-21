"""
Kiểm thử phần phân tích: luật HOSE, chỉ số, mốc, máy khớp, chi phí, phiếu, nhật ký, huấn luyện viên.
Không gọi API thật. Dữ liệu: tình huống dựng tay + dữ liệu giả lập nhỏ (conftest.du_lieu_nho).
"""

import math
from datetime import date, time

import numpy as np
import pandas as pd
import pytest

from src.luat import hose as H
from src.phan_tich.lenh import chi_phi as CP
from src.phan_tich.thi_truong import chi_so as CS
from src.phan_tich.lenh import khop as K
from src.phan_tich import kiem_chung as KC
from src.phan_tich.thi_truong import moc as M
from src.phan_tich.mo_phong.dong_ho import DongHoPhatLai, NguonNgay, ms_luc


# ---------------------------------------------------------------- luật
@pytest.mark.parametrize("t,ma", [(time(8, 59, 59), "TRUOC_GIO"), (time(9, 0), "ATO"), (time(9, 14, 59), "ATO"),
                                  (time(9, 15), "LT_SANG"), (time(11, 29, 59), "LT_SANG"), (time(11, 30), "NGHI_TRUA"),
                                  (time(13, 0), "LT_CHIEU"), (time(14, 30), "ATC"), (time(14, 45), "SAU_GIO")])
def test_phien(t, ma):
    assert H.phien_luc(t) == ma


def test_buoc_gia_va_dich_buoc():
    assert [H.buoc_gia(x) for x in (9990, 10000, 49950, 50000)] == [10, 50, 50, 100]
    assert H.them_buoc(10000, -1) == 9990 and H.them_buoc(9990, 1) == 10000
    assert H.them_buoc(50000, -1) == 49950 and H.them_buoc(49950, 1) == 50000
    assert H.gia_hop_le_gan_nhat(25020) == (25000, 25050)


def test_ma_loi():
    tt = H.ThongTinMa("X", 25000, 26750, 23250)
    ma = lambda yd, ph: sorted({x.ma for x in H.kiem_tra_lenh(yd, tt, ph)})  # noqa: E731
    assert ma(H.YDinh("X", "MUA", 100, "MTL"), "ATC") == ["L02"]
    assert ma(H.YDinh("X", "MUA", 150, "LO", 25020), "LT_SANG") == ["L03", "L05"]
    assert ma(H.YDinh("X", "MUA", 100, "LO", 27000), "LT_SANG") == ["L04"]
    assert ma(H.YDinh("X", "MUA", 600000, "LO", 25000), "LT_SANG") == ["L06"]
    assert ma(H.YDinh("X", "MUA", 100, "LO", 25000), "NGHI_TRUA") == ["L01"]
    assert ma(H.YDinh("X", "MUA", 100, "ATC"), "ATC") == ["C02"]
    assert ma(H.YDinh("X", "MUA", 100, "LO", 25000), "LT_SANG") == []
    assert H.kiem_tra_lenh(H.YDinh("X", "MUA", 100, "MTL"), None, "LT_SANG")[0].ma == "L08"


def test_t_cong_2_bo_cuoi_tuan():
    # Thứ Năm 29/10/2026 -> thứ Hai 02/11/2026 lúc 13:00
    t = H.thoi_diem_ban_duoc(date(2026, 10, 29))
    assert t.date() == date(2026, 11, 2) and t.hour == 13


# ---------------------------------------------------------------- máy khớp + chi phí
def test_kich_ban_may_khop_dung_tay():
    for ten, ok in KC._kich_ban_k2():
        assert ok, ten


def test_vi_du_shortfall_14_2():
    sf = CP.shortfall(H.MUA, 10000, [(6000, 25050)], 24975, 25025, 25300, 0.15)
    assert round(sf["cham_tre"]) == 300_000
    assert round(sf["khop_lenh"]) == 150_000
    assert round(sf["co_hoi"]) == 1_300_000
    assert round(sf["phi"]) == 225_450
    assert round(sf["tong"]) == 1_975_450 and sf["kiem_tra"]
    assert abs(sf["tong_pct"] - 1_975_450 / 249_750_000 * 100) < 1e-9


def test_shortfall_ban_doi_xung():
    mua = CP.shortfall(H.MUA, 1000, [(1000, 101)], 100, 100, 100, 0, 0)
    ban = CP.shortfall(H.BAN, 1000, [(1000, 99)], 100, 100, 100, 0, 0)
    assert mua["tong"] == ban["tong"] == 1000


def test_tron_vong_quyet_dinh_tru_thuc_hien():
    mua = [CP.PhanLo(1, "2026-10-01", 1000, 1000, 25050, 25000, 37.6)]
    ban = [CP.PhanLo(2, "2026-10-01", 2000, 1000, 25900, 26000, 64.7)]
    v = CP.ghep_vong(mua, ban)
    assert len(v) == 1 and v[0]["kiem_tra"]
    assert v[0]["phan_quyet_dinh"] == 1000 * 1000 and v[0]["phan_thuc_hien"] == 1000 * (50 + 100)


def test_vwap_khoang():
    a = KC._anh(0, "LT_SANG", (1, 1, 1), (1, 1, 1), (2, 2, 2), (1, 1, 1), 1, 1000, 1_000_000)
    b = KC._anh(1, "LT_SANG", (1, 1, 1), (1, 1, 1), (2, 2, 2), (1, 1, 1), 1, 3000, 3_100_000)
    assert CP.vwap_khoang(a, b) == 1050


# ---------------------------------------------------------------- chỉ số + mốc
def test_hang_phan_vi_va_huong():
    assert M.hang_phan_vi(5, [1, 5, 9]) == 50
    assert M.hang_phan_vi(10, [1, 5, 9]) == 100
    assert M.diem_tu_hang(80, "sau3_doi_ung") == 20 and M.diem_tu_hang(80, "spread_pct") == 80
    assert M.mau_sac(None) == "xam" and M.mau_sac(74) == "xanh" and M.mau_sac(75) == "vang" and M.mau_sac(90) == "do"


def test_lee_ready_va_luoi():
    t0 = ms_luc(date(2026, 1, 5), time(10, 0))
    df = pd.DataFrame({"ts_ms": [t0, t0 + 2000, t0 + 4000, t0 + 200_000], "src": "rest_vn30", "symbol": "X",
                       "bid_price1": [100, 100, 100, 100], "bid_text1": None, "bid_vol1": 10, "bid_price2": 90,
                       "bid_vol2": 10, "bid_price3": 80, "bid_vol3": 10, "ask_price1": 110, "ask_text1": None,
                       "ask_vol1": 10, "ask_price2": 120, "ask_vol2": 10, "ask_price3": 130, "ask_vol3": 10,
                       "last_price": [100, 110, 100, 100], "last_vol": 1, "total_vol": [0, 100, 300, 300],
                       "total_val": [0, 11000, 31000, 31000], "open_price": 100, "high_price": 110,
                       "low_price": 100, "avg_price": 100, "avg_check": 1, "f_net_val": 0})
    a = CS.chieu_giao_dich(CS.chuan_hoa_anh(df, 200, 50))
    assert a["kl_mua_cd"].tolist() == [0, 100, 0, 0] and a["kl_ban_cd"].tolist() == [0, 0, 200, 0]
    g = CS.lay_mau_luoi(a, 5, 60)
    sau = g[(g["ts_luoi"] > t0 + 64_000) & (g["ts_luoi"] < t0 + 200_000)]
    assert sau["ts_ms"].isna().all()     # khoảng trống > 60 giây không bị lấp


def test_kiem_tra_loi_chat_luong():
    t0 = ms_luc(date(2026, 1, 5), time(10, 0))
    df = pd.DataFrame({"ts_ms": [t0, t0 + 1000], "bid_price1": [110, 25020], "bid_price2": [100, 25000],
                       "bid_price3": [90, 24950], "ask_price1": [100, 25050], "ask_price2": [120, 25100],
                       "ask_price3": [130, 25150], "bid_vol1": 1, "bid_vol2": 1, "bid_vol3": 1, "ask_vol1": 1,
                       "ask_vol2": 1, "ask_vol3": 1, "last_price": [100, 25050], "total_vol": [5, 6],
                       "total_val": [1, 1]})
    a = CS.chuan_hoa_anh(df)
    assert a["loi"].tolist() == ["Q-NGUOC", "Q-BUOC-GIA"]


# ---------------------------------------------------------------- tích hợp trên dữ liệu giả lập
def test_tong_hop_dat_va_vwap(du_lieu_nho):
    from src.phan_tich.thi_truong import tong_hop as T
    c = T.mo_tong_hop(chi_doc=True)
    p = T.ds_phien(c)
    assert len(p) == 6 and (p["trang_thai"] == "DAT").all()
    assert KC.k4_vwap(c)["ket_qua"] == "DAT"


def test_phieu_va_khong_nhin_truoc(du_lieu_nho):
    from src.phan_tich.thi_truong import tong_hop as T
    from src.phan_tich.lenh.phieu import lap_phieu
    c = T.mo_tong_hop(chi_doc=True)
    d = date(2026, 10, 30)
    n = NguonNgay(d)
    t = ms_luc(d, time(10, 12))
    p = lap_phieu(H.YDinh("M01", "MUA", 1000, "MTL"), n, t, c)
    assert p["hop_le"] and [x["ma"] for x in p["truc"]] == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert p["truc"][0]["moc_dung"] in ("M1", "LUAT")
    assert all(x["diem"] is None or 0 <= x["diem"] <= 100 for x in p["truc"])
    assert p["uoc_tinh"]["chu_dong"]["kl_khop"] > 0
    assert KC.k9_khong_nhin_truoc(None, c, so=5)["ket_qua"] == "DAT"
    loi = lap_phieu(H.YDinh("M01", "MUA", 1000, "MTL"), n, ms_luc(d, time(12, 0)), c)
    assert not loi["hop_le"] and loi["loi"][0]["ma"] == "L01"


def test_vong_doi_lenh_ao_nhat_ky_va_huan_luyen(du_lieu_nho, tmp_path):
    from src.nhat_ky.store import NhatKy
    from src.phan_tich.huan_luyen import nhan_xet as HL
    from src.phan_tich.lenh import lenh_ao as LA
    from src.phan_tich.thi_truong import tong_hop as T
    from src.phan_tich.lenh.phieu import lap_phieu
    c = T.mo_tong_hop(chi_doc=True)
    nk = NhatKy(tmp_path / "nk.sqlite")
    d = date(2026, 10, 30)
    n = NguonNgay(d)
    buoi = nk.tao_buoi_tap(d.isoformat(), "M01", ms_luc(d, time(9, 30)))
    gio = [(9, 31), (9, 45), (10, 2), (10, 20), (10, 40), (13, 5), (13, 20), (13, 40), (14, 0), (14, 10), (14, 20)]
    for i, (h, m) in enumerate(gio):
        t = ms_luc(d, time(h, m))
        a = n.anh_cuoi("M01", t)
        yd = H.YDinh("M01", "MUA" if i % 2 == 0 else "BAN", 1000, "MTL" if i % 3 else "LO",
                     None if i % 3 else int(a["bid_price1"]))
        p = lap_phieu(yd, n, t, c)
        assert p["hop_le"]
        LA.dat_lenh(nk, n, yd, p, t, "PHAT_LAI", buoi)
        LA.cap_nhat(nk, n, "PHAT_LAI", t + 120_000, buoi)
    LA.dong_tat_ca(nk, n, "PHAT_LAI", ms_luc(d, time(14, 46)), "kết thúc buổi tập", buoi)
    df = nk.ds_lenh("PHAT_LAI")
    assert len(df) == 11 and df["ts_ket_thuc_ms"].notna().all() and df["tong_pct"].notna().all()
    assert (df["kl_khop_tt"] <= df["kl_khop_lq"]).all()
    kq = HL.tong_ket(nk, c, "PHAT_LAI")
    assert kq["du_de_ve"] and set(kq["radar"]) == {"H1", "H2", "H3", "H4", "H5", "H6"}
    assert len(nk.ds_vong()) > 0 and nk.ds_vong()["ket_qua"].notna().all()
    # khôi phục: tính lại từ đầu cho cùng kết quả
    l = K.lenh_tu_dict(__import__("json").loads(df.iloc[0]["trang_thai_json"]))
    l2 = LA.tinh_den(l, n, ms_luc(d, time(14, 46)))
    assert l2.tt.kl_khop == df.iloc[0]["kl_khop_tt"]


def test_dong_ho_phat_lai_chi_tien():
    dh = DongHoPhatLai(date(2026, 10, 30), ms_luc(date(2026, 10, 30), time(10, 0)))
    t = dh.bay_gio_ms()
    dh.nhay_toi(t - 60_000)
    assert dh.bay_gio_ms() == t
    dh.nhay_toi(t + 60_000)
    assert dh.bay_gio_ms() == t + 60_000
    dh.nhay_toi(t + 10 ** 9)
    assert dh.het


def test_an_toan_khong_dat_lenh_that():
    r = KC.k10_an_toan()
    assert r["chi_tiet"]["phat_hien"] == [] or r["ket_qua"] == "DAT"
    from src.ket_noi.neo.rest import NeoRestClient
    for p in ("/trading/orders", "/Trading/Orders/1", "//trading//orders?x=1", "/trading/order/abc"):
        with pytest.raises(PermissionError):
            NeoRestClient._check_path(p)
    for p in ("/trading/orderBook", "/trading/orderHistory", "/stock/stockDetail"):
        NeoRestClient._check_path(p)
