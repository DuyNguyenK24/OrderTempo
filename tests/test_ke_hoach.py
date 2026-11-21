"""Kiểm thử lệnh điều kiện ảo (phòng tập cắt lỗ) và bối cảnh lịch sử trên nến dựng tay."""

import pandas as pd
import pytest

from src.phan_tich.lenh import lenh_dieu_kien as LD


def _nen(gia_theo_ngay: dict[str, list[tuple]]) -> pd.DataFrame:
    """{ngay: [(hh:mm, o, h, l, c), ...]} -> DataFrame nến phút."""
    rows = []
    for ngay, ds in gia_theo_ngay.items():
        for hm, o, h, l, c in ds:
            rows.append({"ts": f"{ngay} {hm}", "ngay": ngay, "o": o, "h": h, "l": l, "c": c, "v": 1000})
    return pd.DataFrame(rows).sort_values("ts").reset_index(drop=True)


def _phang(ngay, gia, gio=("09:15", "10:00", "10:01", "13:00", "13:01", "14:29")):
    return [(g, gia, gia, gia, gia) for g in gio]


# Thứ Năm 15/1/2026 mua; T+2 = thứ Hai 19/1 13:00 mới bán được
N = ["2026-01-15", "2026-01-16", "2026-01-19", "2026-01-20", "2026-01-21"]


def test_t_cong_2_khoa_ban_va_rui_ro_khoang_trong():
    d = {N[0]: _phang(N[0], 20000), N[1]: _phang(N[1], 17000), N[2]: _phang(N[2], 17000),
         N[3]: _phang(N[3], 17000), N[4]: _phang(N[4], 17000)}
    kh = LD.KeHoach("X", f"{N[0]} 10:00", 1000, "stop", sl=19000)
    kq = LD.chay(_nen(d), kh)
    assert kq.gia_mua == 20050                          # giá mở nến kế tiếp + 1 bước giá (50 đ)
    assert kq.ts_ban_duoc == f"{N[2]} 13:00"
    assert kq.ly_do == "sl" and kq.ts_ban == f"{N[2]} 13:00"   # thủng dừng lỗ từ T+1 nhưng chỉ bán được lúc mở khóa
    assert kq.gia_ban == 16950 and kq.gap_khi_mo_khoa  # bán ở giá mở − 1 bước, không phải ở mức dừng lỗ
    assert kq.r < -2


def test_oco_cung_nen_coi_nhu_dung_lo_truoc():
    d = {n: _phang(n, 20000) for n in N}
    d[N[3]] = [("09:15", 20000, 23000, 18000, 20000)] + _phang(N[3], 20000)[1:]
    kq = LD.chay(_nen(d), LD.KeHoach("X", f"{N[0]} 10:00", 100, "oco", sl=19000, tp=22000))
    assert kq.ly_do == "sl" and kq.gia_ban == 18950


def test_trailing_stop_nang_theo_dinh():
    d = {N[0]: _phang(N[0], 20000), N[1]: _phang(N[1], 22000), N[2]: _phang(N[2], 24000),
         N[3]: [("09:15", 24000, 24000, 22500, 22500)] + _phang(N[3], 22500)[1:], N[4]: _phang(N[4], 22500)}
    kq = LD.chay(_nen(d), LD.KeHoach("X", f"{N[0]} 10:00", 100, "trailing_stop", trailing=1000))
    assert kq.ly_do == "trailing"
    assert kq.gia_ban == 22950            # đỉnh 24.000 − 1.000 = 23.000, khớp min(mức, giá mở) − 1 bước
    assert kq.duong_sl[-1][1] == 23000 and kq.lai_lo_pct > 0


def test_stop_limit_khong_khop_khi_gia_roi_qua_gioi_han():
    d = {n: _phang(n, 20000) for n in N[:3]}
    d[N[3]] = [("09:15", 17000, 17000, 16500, 16500)] + _phang(N[3], 16500)[1:]
    d[N[4]] = _phang(N[4], 16000)
    kq = LD.chay(_nen(d), LD.KeHoach("X", f"{N[0]} 10:00", 100, "stop_limit", sl=19000, sl_gioi_han=18900,
                                     han_phien=4))
    assert kq.khong_khop_gioi_han and kq.ly_do == "het_han" and kq.gia_ban == 16500   # hạn 4 phiên = hết ngày 20/1


def test_mua_gioi_han_khong_khop():
    d = {n: _phang(n, 20000) for n in N}
    kq = LD.chay(_nen(d), LD.KeHoach("X", f"{N[0]} 10:00", 100, "stop", sl=19000, gia_lo=19500))
    assert not kq.da_vao and kq.ly_do == "chua_vao"


def test_phat_lai_tung_buoc_va_ban_tay():
    d = {n: _phang(n, 20000 + 500 * i) for i, n in enumerate(N)}
    nen = _nen(d)
    kh = LD.KeHoach("X", f"{N[0]} 10:00", 100, "oco", sl=19000, tp=30000)
    assert LD.chay(nen, kh, den_ts=f"{N[1]} 10:00").ly_do == "chua_xong"
    kq = LD.chay(nen, kh, ban_tay_ts=f"{N[3]} 10:00")
    assert kq.ly_do == "tay" and kq.gia_ban == 21500


def test_cham_ky_luat():
    kh = LD.KeHoach("X", f"{N[0]} 10:00", 10000, "oco", sl=19000, tp=21000)
    kq = LD.KetQua(gia_mua=20000, da_vao=True, ly_do="sl")
    ky = LD.cham_ky_luat(kh, kq, 20000, 100_000_000, atr_pct=3.0,
                         sua=[{"ts": "x", "sl": 18000, "sl_cu": 19000, "dang_lo": True}])
    t = {x["ma"]: x["dat"] for x in ky["tieu_chi"]}
    assert t["D1"] and t["D2"] is False                # mất 10% vốn nếu chạm dừng lỗ (> 2%)
    assert t["D3"] and t["D4"] is False                # lời/lỗ kỳ vọng 1,0 < 1,5
    assert t["D5"] is False and t["D6"] is None        # hạ dừng lỗ khi đang lỗ = gồng lỗ
    d6 = lambda tp: {x["ma"]: x["dat"] for x in LD.cham_ky_luat(  # noqa: E731
        LD.KeHoach("X", f"{N[0]} 10:00", 10000, "oco", sl=19000, tp=tp),
        LD.KetQua(gia_mua=20000, da_vao=True, ly_do="tay", gia_ban=20300, r=0.3), 20000, 100_000_000, None)["tieu_chi"]}["D6"]
    assert d6(22000) is False and d6(20300) is True    # sửa mục tiêu về giá bán trước khi bán: không trừ
    assert ky["diem"] == 40
    ko = LD.cham_ky_luat(LD.KeHoach("X", "t", 100, "khong"), kq, 20000, 1e8, None)
    assert {x["ma"]: x["dat"] for x in ko["tieu_chi"]}["D1"] is False


def test_kiem_dinh_va_boi_canh(du_lieu_nho):
    from src.du_lieu import lich_su as LS
    from src.phan_tich.thi_truong import boi_canh as BC
    sym = LS.ma_co_nen_phut()[0]
    nen = LS.nen_phut(sym)
    kd = LD.kiem_dinh(nen, so_diem=10, han_phien=5)
    tk = LD.tong_ket_kiem_dinh(kd)
    assert set(tk["phuong_an"]) >= {"Không dừng lỗ", "Dừng lỗ 5%", "Trailing 5%"}
    assert (tk["so_lan"] == tk["so_lan"].iloc[0]).all()           # mọi quy tắc trên CÙNG các điểm vào
    ngay = LS.cac_ngay_phut(sym)[-1]
    g = float(nen[nen["ngay"] == ngay]["c"].iloc[60])
    kq = BC.xac_suat_cham(sym, ngay, "10:30", "MUA", g * 0.995, g)
    tl = [kq["ty_le"][t] for t in (15, 30, 60)]
    assert kq["co_du_lieu"] and tl == sorted(tl)                    # thời gian dài hơn -> dễ chạm hơn
    assert BC.xac_suat_cham(sym, ngay, "10:30", "MUA", g, g)["ty_le"][15] == 1.0
    assert len(BC.nen_truoc(sym, ngay, 5)) and (BC.nen_truoc(sym, ngay, 5)["ngay"] < ngay).all()   # không nhìn trước
    hs = BC.ho_so_gio(sym, ngay)
    assert abs(hs["ty_trong_kl"].sum() - 100) < 1
    assert BC.bat_thuong(sym, ngay, "10:30", 1e9)["nhan_kl"] == "cao bất thường"
    assert BC.atr_pct(sym, ngay) > 0
