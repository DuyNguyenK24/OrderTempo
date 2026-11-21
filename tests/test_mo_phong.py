"""Tài khoản ảo (danh_muc) và tiến triển (tien_trien) trên sàn mô phỏng."""

import pandas as pd

from src.luat import hose as H
from src.phan_tich.mo_phong import danh_muc as DM
from src.phan_tich.huan_luyen import tien_trien as TT


def _l(**k):
    base = {"symbol": "AAA", "chieu": "MUA", "kl": 1000, "loai": "LO", "gia": 10000, "kl_khop_tt": 1000,
            "gia_tb_tt": 10000, "phi_pct": 0.15, "ts_ket_thuc_ms": 1, "p_d": 10000}
    base.update(k)
    return base


def test_tien_va_suc_mua():
    l = pd.DataFrame([_l(), _l(kl=2000, kl_khop_tt=0, gia_tb_tt=None, ts_ket_thuc_ms=None, gia=9900)])
    tk = DM.tinh(l, 100_000_000, 0.15, 0, {"AAA": 10100})
    assert abs(tk.tien - (100_000_000 - 10_000_000 * 1.0015)) < 1
    assert abs(tk.tam_giu - 2000 * 9900 * 1.0015) < 1
    assert tk.vi_tri["AAA"].tong == 1000 and tk.vi_tri["AAA"].ban_duoc == 0     # T+2: chưa bán được
    assert abs(tk.lai_lo - (1000 * 10100 - 10_000_000 * 1.0015)) < 1


def test_chan_l09_l10():
    tk = DM.tinh(pd.DataFrame(), 10_000_000, 0.15, 0, {})
    loi = DM.kiem_tra(H.YDinh("AAA", "MUA", 2000, "LO", 10000), tk, 10000, 0.15)
    assert [x.ma for x in loi] == ["L09"] and loi[0].chan
    loi = DM.kiem_tra(H.YDinh("AAA", "BAN", 100, "LO", 10000), tk, 10000, 0.15)
    assert [x.ma for x in loi] == ["L10"]
    tk = DM.tinh(pd.DataFrame(), 10_000_000, 0.15, 5000, {"AAA": 10000}, {"AAA": 10000}, ["AAA"])
    assert [x.ma for x in DM.kiem_tra(H.YDinh("AAA", "BAN", 5000, "LO", 10000), tk, 10000, 0.15)] == ["C06"]  # chỉ cảnh báo
    assert abs(tk.lai_lo) < 1


def test_tien_trien_can_du_buoi():
    def bang(n, ngay_cach, h1_dau, h1_cuoi):
        rows = []
        for i in range(n):
            h1 = h1_dau + (h1_cuoi - h1_dau) * i / max(1, n - 1)
            rows.append({"id": i + 1, "ngay_tap": str(pd.Timestamp("2026-10-01") + pd.Timedelta(days=i * ngay_cach))[:10],
                         "so_ket_thuc": 5, "chi_phi_tv": 0.2, "H1": h1, "H2": 30.0, "H3": 10.0, "H4": None,
                         "H5": 5.0, "H6": None})
        return pd.DataFrame(rows)
    assert not TT.tien_trien(bang(3, 3, 70, 20))["du"]           # ít lần tập: chỉ nhận xét
    kq = TT.tien_trien(bang(8, 2, 70, 20))
    assert kq["du"] and "đuổi giá" in kq["tom_tat"]
    assert not TT.tien_trien(bang(8, 2, 40, 35))["du"]           # đổi nhỏ: không kết luận
    it = bang(4, 1, 50, 50).assign(so_lenh=[2, 0, 5, 1], so_ket_thuc=[1, 0, 5, 1])   # lần ít lệnh vẫn hiện
    kq_it = TT.tien_trien(it)
    assert [m["ids"][0] for m in kq_it["moc"]] == [1, 3, 4] and "Ít lệnh" in kq_it["moc"][0]["cau"]
    assert kq_it["so_buoi_dung"] == 1 and not kq_it["du"]
    cung_ngay = TT.tien_trien(bang(8, 0, 70, 20))                # 8 lần mở sàn trong CÙNG một ngày vẫn kết luận được
    assert cung_ngay["du"] and len(cung_ngay["moc"]) == 8 and cung_ngay["moc"][1]["lan"] == 2
    # cách đặt lệnh từng lần: lần 2 đổi từ toàn khớp ngay sang toàn lệnh chờ -> nêu rõ, không cần ngày
    cach = bang(6, 0, 30, 30).assign(so_lenh=5, K1=[100.0, 0, 0, 0, 0, 0], K4=None, K5=None, K7=[80.0] * 6)
    kq = TT.tien_trien(cach)
    assert "khớp ngay (MTL hoặc LO chạm giá đối ứng) giảm 100→0%" in kq["moc"][1]["cau"]
    assert "lệnh mua lớn nhất 40% tài sản" in kq["moc"][0]["cau"] and kq["du"] and "Cách đặt lệnh đã đổi" in kq["tom_tat"]


def test_canh_bao_all_in_va_chia_lenh():
    tk = DM.tinh(pd.DataFrame(), 100_000_000, 0.15, 0, {})
    loi = DM.kiem_tra(H.YDinh("AAA", "MUA", 6000, "LO", 10000), tk, 10000, 0.15)    # 60% tài sản
    assert [x.ma for x in loi] == ["C05"] and not loi[0].chan
    assert DM.kiem_tra(H.YDinh("AAA", "MUA", 2000, "LO", 10000), tk, 10000, 0.15) == []
    tk = DM.tinh(pd.DataFrame(), 10_000_000, 0.15, 5000, {"AAA": 10000}, {"AAA": 10000}, ["AAA"])
    assert [x.ma for x in DM.kiem_tra(H.YDinh("AAA", "BAN", 5000, "LO", 10000), tk, 10000, 0.15)] == ["C06"]
    assert DM.kiem_tra(H.YDinh("AAA", "BAN", 2000, "LO", 10000), tk, 10000, 0.15) == []


def test_nhan_xet_chia_mua():
    def lenh(i, kl, gia, khop=None):
        return {"id": i, "symbol": "AAA", "chieu": "MUA", "kl": kl, "loai": "LO", "gia": gia, "p_d": gia,
                "kl_khop_tt": kl if khop is None else khop, "gia_tb_tt": gia, "ts_dat_ms": i}
    all_in = TT.phan_bo(pd.DataFrame([lenh(1, 7000, 10000)]), 100_000_000)
    assert all_in["all_in"] and "all-in" in TT._nhan_xet_phan_bo(all_in)[0]["cau"]
    chia = TT.phan_bo(pd.DataFrame([lenh(1, 1000, 10000), lenh(2, 1500, 9900), lenh(3, 1000, 9800)]), 100_000_000)
    assert not chia["all_in"] and chia["chia_mua"][0]["so_lan"] == 3
    assert "chia mua AAA thành 3 lần" in TT._nhan_xet_phan_bo(chia)[0]["cau"]
