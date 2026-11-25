"""Sàn mô phỏng nhiều phiên: dựng phiên từ nến phút SSI, mang tiền/cổ phiếu sang phiên sau (T+2), lệnh điều kiện."""

import pandas as pd

from src.phan_tich.mo_phong import danh_muc as DM
from src.phan_tich.mo_phong import lenh_dk as LDK


def _mua(kl=1000, gia=10000):
    return pd.DataFrame([{"symbol": "AAA", "chieu": "MUA", "kl": kl, "loai": "LO", "gia": gia, "kl_khop_tt": kl,
                          "gia_tb_tt": gia, "phi_pct": 0.15, "ts_ket_thuc_ms": 1, "p_d": gia}])


def test_mang_sang_phien_sau_giu_t2():
    tk = DM.tinh(_mua(), 1e8, 0.15, gia_hien={"AAA": 10500})
    dau = DM.dau_ke_tiep(tk, ve_ms_mua_hom_nay=500)
    assert dau["tien"] == tk.tien and dau["vi_tri"] == [{"symbol": "AAA", "kl": 1000, "gia_von": tk.vi_tri["AAA"].gia_von,
                                                         "ve_ms": 500}]
    truoc = DM.tinh(pd.DataFrame(), 0, 0.15, gia_hien={"AAA": 10500}, dau=dau, bay_gio_ms=499)
    sau = DM.tinh(pd.DataFrame(), 0, 0.15, gia_hien={"AAA": 10600}, dau=dau, bay_gio_ms=500)
    assert truoc.vi_tri["AAA"].ban_duoc == 0 and truoc.vi_tri["AAA"].tong == 1000     # chưa về: không bán được
    assert sau.vi_tri["AAA"].ban_duoc == 1000
    assert abs(truoc.lai_lo) < 1e-6 and abs(sau.lai_lo - 100_000) < 1e-6              # lãi/lỗ của riêng phiên


def test_lenh_dieu_kien_kich_hoat_va_cham_diem():
    dk = {"symbol": "AAA", "loai": "oco", "sl": 9500, "tp": 11000, "gia_mua": 10000, "kl": 1000, "sua": []}
    assert LDK.quet(dk, pd.Series([10000, 9400]))[0] == "sl"
    tr = {"symbol": "AAA", "loai": "trailing_stop", "trailing": 500, "gia_mua": 10000}
    assert LDK.quet(tr, pd.Series([10000, 11000, 10500]))[0] == "trailing"
    go = {**dk, "sua": [{"sl_cu": 9500, "sl": 9000, "dang_lo": True}]}
    c = LDK.cham(go, 100_000_000, None)
    assert {t["ma"]: t["dat"] for t in c["tieu_chi"]}["D5"] is False                  # hạ dừng lỗ khi lỗ = gồng lỗ
    assert LDK.cham({"symbol": "AAA", "loai": "khong", "kl": 1000, "gia_mua": 10000}, 1e8, None)["tieu_chi"][0]["dat"] is False


def test_dung_phien_tu_nen_phut(du_lieu_nho, tmp_path):
    import shutil
    from src.du_lieu import phien_ssi as PS
    from src.phan_tich.mo_phong.dong_ho import NguonNgay
    shutil.copy(du_lieu_nho / "ssi_lich_su.sqlite", tmp_path / "ssi_lich_su.sqlite")
    ngay = PS.cac_ngay(tmp_path)[-1]
    p = PS.dam_bao(ngay, tmp_path)
    assert p == tmp_path / "ssi_phien" / f"{ngay.isoformat()}.sqlite" and not list(tmp_path.glob("ssi_phien/*.dang_dung"))
    n = NguonNgay(ngay, tmp_path)
    assert n.uoc_tinh and n.gia_lap and n.vn30
    a = n.anh(n.vn30[0], 10**14)
    co = a.dropna(subset=["ask_price1", "bid_price1"])
    assert len(a) > 500 and (co["ask_price1"] > co["bid_price1"]).all()
    assert a["total_vol"].is_monotonic_increasing
    assert PS.dam_bao(ngay, tmp_path) == p                                             # đã có: không dựng lại
    n.dong()
    # trang chủ cần đủ mọi mã: file chỉ rổ VN30 thì dựng lại toàn sàn; dữ liệu SSI của ngày đổi thì dựng lại
    from src.du_lieu import reader as R
    m0 = p.stat().st_mtime_ns
    assert PS.dam_bao(ngay, tmp_path, tat_ca=True) == p and p.stat().st_mtime_ns != m0
    conn = R.mo(ngay, tmp_path / "ssi_phien")
    assert R.meta(conn)["tat_ca"] == "1" and len(R.doc_static(conn)) >= len(PS.LS.vn30(tmp_path))
    conn.close()
    m1 = p.stat().st_mtime_ns
    assert PS.dam_bao(ngay, tmp_path, tat_ca=True) == p and p.stat().st_mtime_ns == m1    # còn mới: không dựng lại
    assert PS.dam_bao(ngay, tmp_path) == p                                             # sàn mô phỏng dùng luôn file toàn sàn


def test_ma_thieu_loai_chung_khoan_van_dat_lenh_duoc():
    """Ô stock_type trống (NaN) trong bảng static không làm sập phiếu kiểm tra (lỗi 'float' has no attribute 'upper')."""
    from src.luat import hose as H
    from src.phan_tich.mo_phong.dong_ho import _chu
    tt = H.ThongTinMa("FPT", 100000, 107000, 93000, _chu(float("nan")) or "ST", _chu(float("nan")))
    phien = "LT_SANG"
    assert not [x for x in H.kiem_tra_lenh(H.YDinh("FPT", "MUA", 100, "LO", 100000), tt, phien) if x.ma == "L08"]


def test_goi_y_ma_luyen_tap():
    from src.giao_dien.trang.san_lam_viec import chon_goi_y
    d = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "total_val": [9e9, 5e9, 1e9, 0], "spread_tick": [1, 3, 1, 1],
                      "high_price": [101, 110, 120, 100], "low_price": [99, 100, 100, 100], "tc": [100] * 4})
    g = chon_goi_y(d)
    assert g["de_khop"] == ["A", "C"] and g["dao_dong"][0] == "B"
    # sàn trực tiếp: ô trống làm cột thành kiểu object (từng gây TypeError ở nlargest)
    g2 = chon_goi_y(d.astype(object).assign(high_price=[101, None, 120, 100]))
    assert g2["de_khop"] == ["A", "C"] and g2["dao_dong"][0] == "A"


def test_khoang_trong_dau_phien_lay_tu_ssi(du_lieu_nho, tmp_path):
    """Bộ thu thập NEO bật muộn (10:00): chỉ số trong ngày vẫn có từ đầu phiên nhờ nến 1 phút SSI."""
    import shutil
    import sqlite3
    from datetime import time
    from src.du_lieu import reader as R
    from src.phan_tich.mo_phong import dong_ho as DH
    ngay = R.danh_sach_ngay(du_lieu_nho)[-1]
    shutil.copy(du_lieu_nho / f"{ngay}.sqlite", tmp_path / f"{ngay}.sqlite")
    shutil.copy(du_lieu_nho / "ssi_lich_su.sqlite", tmp_path / "ssi_lich_su.sqlite")
    muoi = DH.ms_luc(ngay, time(10, 0))
    with sqlite3.connect(tmp_path / f"{ngay}.sqlite") as c:
        c.execute("DELETE FROM idx WHERE ts_ms < ?", (muoi,))
    n = DH.NguonNgay(ngay, tmp_path)
    d = n.chi_so_idx("VNINDEX", DH.ms_luc(ngay, time(11, 0)))
    assert d["ts_ms"].iloc[0] < muoi and d["ts_ms"].is_monotonic_increasing
    assert n.chi_so_idx("VNINDEX", DH.ms_luc(ngay, time(9, 30)))["ts_ms"].max() <= DH.ms_luc(ngay, time(9, 30))
    n.dong()


def test_nhieu_phien_la_mot_lan_tap(tmp_path):
    from src.nhat_ky.store import NhatKy
    from src.phan_tich.huan_luyen import tien_trien as TT
    nk = NhatKy(tmp_path / "nk.sqlite")
    a = nk.tao_buoi_tap("2026-06-01", None, 1)
    nk.ket_thuc_buoi_tap(a, 2)
    b = nk.tao_buoi_tap("2026-06-02", None, 3, chuoi_id=a, dau={"tien": 1, "gt_dau": 0, "vi_tri": []})
    nk.ket_thuc_buoi_tap(b, 4)
    c = nk.tao_buoi_tap("2026-06-05", None, 5)
    bang = TT.bang_buoi(nk)
    assert list(bang["id"]) == [a, c] and list(bang["so_phien"]) == [2, 1]
    assert bang.iloc[0]["den_ngay"] == "2026-06-02" and TT.lan_cua(nk)[b] == a
    assert TT.tong_hop(nk, bang)["so_buoi"] == 2
    nk.dong()


def test_nghi_trua_van_la_truc_tiep(du_lieu_nho):
    """11:30–13:00 sàn không khớp nên dữ liệu đứng yên: vẫn là phiên trực tiếp (giá chốt phiên sáng), không phải dữ liệu cũ."""
    from datetime import datetime, time
    from src import cau_hinh as CH
    from src.du_lieu import reader as R
    from src.phan_tich.mo_phong import dong_ho as DH
    ngay = R.danh_sach_ngay(du_lieu_nho)[-1]
    luc = lambda h, m: datetime.combine(ngay, time(h, m), CH.VN_TZ)  # noqa: E731
    assert DH.nhan_biet_che_do(du_lieu_nho, luc(12, 0)) == (DH.TRUC_TIEP, ngay)
    assert DH.nhan_biet_che_do(du_lieu_nho, luc(15, 30))[0] == DH.CUOI_NGAY


def test_truc_radar_khong_ket_o_0():
    """M2 (chính mã hôm nay) được dùng trước M3; trục chưa đo được để trống chứ không vẽ là 0; R5 tính liên tục."""
    from datetime import date
    from src.luat import hose as H
    from src.phan_tich.lenh.phieu import diem_r5
    from src.phan_tich.thi_truong import moc as M
    ph = pd.DataFrame({"sau3_ban_tv": range(1, 31)})
    kq = M.danh_gia("sau3_doi_ung", 5.0, "MUA", "A", "K1", date(2026, 1, 2), None, ph, {f"X{i}": 1e9 for i in range(30)})
    assert kq.moc_dung == "M2" and kq.diem > 80                     # mỏng hơn hầu hết các phút trước của chính mã
    tt = H.ThongTinMa("A", 20000, 21400, 18600, "ST", None)
    assert diem_r5(28, 20000, tt, False, 3)[0] == 0 and 0 < diem_r5(5, 21000, tt, False, 3)[0] < 90
    from src.phan_tich.huan_luyen import nhan_xet as HL
    d = pd.DataFrame({"h1": [False, True], "h2": [False, False], "co_phieu": [True, True], "h3": [False, False], "r1_cao": [False, False],
                      "tong_dong": [100.0, 50.0], "co_hoi": [0.0, 0.0], "c2_json": [None, None], "tong_pct": [0.1, 0.2]})
    r = HL.radar(d)
    assert r["H1"] == 50 and r["H3"] is None and "Trống" in HL.can_cu(d.assign(id=[1, 2]), r)["H3"]


def test_ket_thuc_giua_phien_lenh_van_cho_toi_het_phien(du_lieu_nho, tmp_path):
    """Đặt LO mua lúc 10:00 ở giá thấp nhất của phần còn lại trong phiên, kết thúc sàn ngay 10:01: như sàn thật lệnh
    vẫn nằm trên sổ và khớp khi giá chạm; lệnh bán giá trần (không chạm) hết hiệu lực sau ATC. Giờ đóng sàn vẫn là 10:01."""
    from datetime import time
    from src.luat import hose as H
    from src.nhat_ky.store import NhatKy
    from src.phan_tich.lenh import lenh_ao as LA
    from src.phan_tich.mo_phong import san_ao as SA
    from src.phan_tich.mo_phong.dong_ho import NguonNgay, ms_luc
    from src.du_lieu import reader as R
    ng = R.danh_sach_ngay()[-1]
    n = NguonNgay(ng)
    sym = n.vn30[0]
    d = n.anh(sym, ms_luc(ng, time(15, 0)))
    sau = d[(d["ts_ms"] > ms_luc(ng, time(10, 1))) & (d["ts_ms"] < ms_luc(ng, time(14, 30)))]
    dau = d[(d["ts_ms"] >= ms_luc(ng, time(10, 0))) & (d["ts_ms"] <= ms_luc(ng, time(10, 1)))]
    thap = float(sau["last_price"].min())
    assert thap < float(dau["last_price"].min())          # giá chỉ chạm mức này sau lúc rời sàn
    nk = NhatKy(tmp_path / "nk.sqlite")
    bid = SA.mo_san(nk, SA.QUA_KHU, ng, ms_luc(ng, time(9, 15)), 1e9, 0.15)
    cd = SA.che_do_cua(SA.QUA_KHU)
    t = ms_luc(ng, time(10, 0))
    tran = int(n.thong_tin_ma(sym).tran)
    assert float(d["last_price"].max()) < tran
    for chieu, g in (("MUA", int(thap)), ("BAN", tran)):          # bán giá trần: cả phiên không chạm
        p = {"ts_du_lieu": t, "symbol": sym, "chieu": chieu, "kl": 100, "loai": "LO", "gia": g, "hop_le": True}
        LA.dat_lenh(nk, n, H.YDinh(sym, chieu, 100, "LO", g), p, t, cd, bid, 0.15, 0)
    SA.ket_thuc(nk, bid, ms_luc(ng, time(10, 1)), "người dùng kết thúc", nguon=n)
    l = nk.ds_lenh(buoi_tap_id=bid).sort_values("id")
    assert l["kl_khop_tt"].iloc[0] == 100 and l["ts_ket_thuc_ms"].iloc[0] > ms_luc(ng, time(10, 1))
    assert l["kl_khop_tt"].fillna(0).iloc[1] == 0 and l["ts_ket_thuc_ms"].iloc[1] >= ms_luc(ng, time(14, 45))
    assert nk.buoi(bid)["ket_thuc_ms"] == ms_luc(ng, time(10, 1))


def test_file_hom_nay_trong_thi_xem_phien_gan_nhat(tmp_path):
    """24/11/2026: sàn nghỉ lễ chưa có trong ngay_nghi.json, bộ ghi vẫn tạo file hôm nay nhưng không có dòng nào ->
    trang chủ hiện bảng trống. Nay xem phiên gần nhất có dữ liệu."""
    from datetime import date, datetime, time
    from src import cau_hinh as CH
    from src.du_lieu.store import DayStore
    from src.phan_tich.mo_phong import dong_ho as DH
    truoc, nay = date(2026, 11, 23), date(2026, 11, 25)
    s = DayStore(tmp_path, truoc)
    s.add_stock("ssi_hose", {"symbol": "FPT", "tradingDate": "23/11/2026", "refPrice": 45000, "closePrice": 45100},
                datetime(2026, 11, 23, 10, 0, tzinfo=CH.VN_TZ))
    s.close()
    DayStore(tmp_path, nay).close()
    assert DH.nhan_biet_che_do(tmp_path, datetime.combine(nay, time(9, 40), CH.VN_TZ)) == (DH.PHAT_LAI, truoc)
