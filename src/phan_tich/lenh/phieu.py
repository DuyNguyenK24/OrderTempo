"""
Phiếu kiểm tra trước khi đặt lệnh (đặc tả mục 12).

  Tầng 1  hợp lệ theo luật HOSE (chặn cứng)
  Tầng 2  radar 6 trục, 0 = tốt -> 100 = bất lợi; KHÔNG có điểm tổng
  Tầng 3  ước lượng chi phí nếu đặt ngay (chủ động) / xác suất khớp (lệnh chờ)

Mọi dữ liệu dùng đều có ts <= bay_gio_ms (không nhìn trước tương lai).
"""

import math
from datetime import date, time, timedelta

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS
from src.luat import hose as H
from src.phan_tich.thi_truong import chi_so as CS
from src.phan_tich.thi_truong import du_bao as DB
from src.phan_tich.lenh import khop as K
from src.phan_tich.thi_truong import moc as M
from src.phan_tich.mo_phong.dong_ho import NguonNgay, tu_ms

TRUC = [("R1", "Chi phí chênh lệch"), ("R2", "Độ mỏng sổ lệnh"), ("R3", "Độ mạnh tay"),
        ("R4", "Biến động hiện tại"), ("R5", "Sát trần/sàn"), ("R6", "Thời điểm")]
UU_TIEN = ["R2", "R1", "R5", "R3", "R4", "R6"]


def _vnp(x) -> str:
    """Phần trăm kiểu Việt Nam: 0.123 -> '0,12%'."""
    return f"{x:.2f}".replace(".", ",") + "%"


def _so(x) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def pct_txt(x) -> str:
    v = _so(x)
    return "—" if v is None else f"{_vnp(v)}"


def _fmt_dong(x: float | None) -> str:
    return "—" if x is None else f"{x:,.0f}".replace(",", ".")


def _f_r2(r: float | None) -> float | None:
    """Lệnh/độ sâu -> điểm, nội suy tuyến tính giữa các mốc (0 -> d0, ng0 -> d1, ng1 -> d2, ng2 -> d3) để không nhảy bậc."""
    if r is None:
        return None
    ng = CH.tham_so("phieu", "r2_nguong")
    d = CH.tham_so("phieu", "r2_diem")
    return float(np.interp(r, [0.0, *ng], d))


def _diem_r3(yd: H.YDinh, A: K.Anh, uoc: dict | None) -> tuple[float, str]:
    """Độ mạnh tay theo luật (bảng 12.3)."""
    if yd.loai in ("ATO", "ATC"):
        return 50.0, "lệnh khớp định kỳ"
    mua = yd.chieu == H.MUA
    cung = A.b[0] if mua else A.a[0]
    doi = A.a[0] if mua else A.b[0]
    if yd.loai == "LO":
        if math.isnan(doi) or (mua and yd.gia < doi) or (not mua and yd.gia > doi):
            if not math.isnan(cung) and ((mua and yd.gia > cung) or (not mua and yd.gia < cung)):
                return 25.0, "giá nằm trong khoảng chênh lệch mua–bán"
            return 0.0, "xếp hàng chờ khớp"
    so_muc = (uoc or {}).get("so_muc", 1)
    con_lai = (uoc or {}).get("con_lai", 0)
    if yd.loai == "MTL" and con_lai > 0 and so_muc >= 3:
        return 100.0, "cần ăn quá 3 bước giá đang hiển thị"
    if so_muc <= 1:
        return 50.0, "khớp ngay ở bước giá đối ứng tốt nhất"
    return 75.0, f"ăn sang {so_muc} bước giá"


def diem_r5(cach_tick: float | None, gia: float | None, tt, trang: bool, buoc_sat: int) -> tuple[float | None, float | None]:
    """Sát trần/sàn: 100 khi phía đối ứng đã trắng (giá trần/sàn); từ 90 khi còn <= buoc_sat bước; còn lại giảm tuyến tính
    theo khoảng cách % đến trần/sàn, về 0 khi cách từ nửa biên độ (≈3,5% với HOSE ±7%) trở lên. Trả (điểm, khoảng cách %)."""
    if trang:
        return 100.0, 0.0
    if cach_tick is None or not gia:
        return None, None
    kc = 100 * cach_tick * H.buoc_gia(gia) / gia
    bien = 100 * (tt.tran - tt.tham_chieu) / tt.tham_chieu if tt and tt.tran and tt.tham_chieu else 7.0
    d = max(0.0, 100 * (1 - kc / (bien / 2)))
    if cach_tick <= buoc_sat:
        d = max(d, 90.0)
    return round(d, 1), kc


def so_phien_thoat(kl: float, kl_tb20: float | None, ty_le_pct: float) -> float | None:
    """Số phiên cần để mua/bán hết `kl` nếu mỗi phiên chỉ chiếm `ty_le_pct`% khối lượng khớp bình quân 20 phiên."""
    if not kl_tb20 or kl_tb20 <= 0 or ty_le_pct <= 0:
        return None
    return kl / (kl_tb20 * ty_le_pct / 100)


_TB20: dict = {}


def kl_tb20(symbol: str, ngay: date) -> float | None:
    """Khối lượng khớp bình quân 20 phiên TRƯỚC `ngay` (không gồm phiên đang chạy: không nhìn trước). Thiếu phiên nào
    thì None, không tính trên mẫu ngắn hơn."""
    k = (symbol, ngay)
    if k not in _TB20:
        try:
            v = pd.to_numeric(LS.nen_ngay(symbol, 20, den=(ngay - timedelta(days=1)).isoformat())["v"],
                              errors="coerce").dropna()
        except Exception:  # noqa: BLE001  chưa có kho lịch sử
            return None
        if len(v) < 20 or v.mean() <= 0:
            return None             # không ghi đệm: kho lịch sử có thể vừa được tải xong sau đó
        _TB20[k] = float(v.mean())
    return _TB20[k]


def lap_phieu(yd: H.YDinh, nguon: NguonNgay, bay_gio_ms: int, conn_th=None, phi_pct: float | None = None,
              gia_quyet_dinh: float | None = None, canh_bao_them: list | None = None) -> dict:
    cfg = CH.thong_so()
    phi_pct = cfg["chi_phi"]["phi_mac_dinh_pct"] if phi_pct is None else phi_pct
    tt = nguon.thong_tin_ma(yd.symbol)
    phien = H.phien_luc(tu_ms(bay_gio_ms))
    loi = H.kiem_tra_lenh(yd, tt, phien) + list(canh_bao_them or [])
    out = {"symbol": yd.symbol, "chieu": yd.chieu, "kl": yd.kl, "loai": yd.loai, "gia": yd.gia,
           "ts_du_lieu": bay_gio_ms, "phien": phien, "hop_le": not H.chan(loi),
           "loi": [{"ma": x.ma, "thong_diep": x.thong_diep, "goi_y": list(x.goi_y)} for x in loi],
           "truc": [], "uoc_tinh": {}, "tom_tat": "", "gia_quyet_dinh": gia_quyet_dinh,
           "ma_cau_hinh": CH.ma_bam_cau_hinh(), "du_lieu_cham": False}
    if not out["hop_le"]:
        out["tom_tat"] = next(x.thong_diep for x in loi if x.chan)
        return out
    anh = nguon.anh_cuoi(yd.symbol, bay_gio_ms)
    if anh is None:
        out["tom_tat"] = "Mã này chưa có dữ liệu trong ngày."
        out["du_lieu_cham"] = True
        return out
    if bay_gio_ms - int(anh["ts_ms"]) > cfg["giao_dien"]["du_lieu_cham_giay"] * 1000 and phien in H.PHIEN_LIEN_TUC:
        out["du_lieu_cham"] = True
    A = K.anh_tu_df(pd.DataFrame([anh]))[0]
    tran, san = (tt.tran, tt.san) if tt else (None, None)
    cs = CS.chi_so_tuc_thoi(anh, tran, san)
    if gia_quyet_dinh is None:
        gia_quyet_dinh = _so(cs["mid"]) or _so(cs["gia_khop"])
        out["gia_quyet_dinh"] = gia_quyet_dinh
    ngay: date = nguon.ngay
    phut_nay = CS.phut_cua([bay_gio_ms])[0]
    khung = CS.khung_cua_phut(phut_nay) if phien in H.PHIEN_LIEN_TUC else None
    ph = nguon.phut_den(yd.symbol, bay_gio_ms)
    kho = M.KhoMoc(conn_th) if conn_th is not None else None
    mua = yd.chieu == H.MUA
    # giá trị các mã cùng lúc (M3)
    cac = nguon.anh_cac_ma(bay_gio_ms)
    m3_spread, m3_sau = None, None
    if len(cac):
        m3_spread = dict(zip(cac["symbol"], cac["spread_pct"]))
        doi = cac["sau3_ban"] if mua else cac["sau3_mua"]
        tv = pd.to_numeric(cac["total_val"], errors="coerce").replace(0, np.nan)
        m3_sau = dict(zip(cac["symbol"], (doi / tv).values))
    uoc = None
    gia_uoc = yd.gia if yd.loai == "LO" else None
    chu_dong = yd.loai == "MTL" or (yd.loai == "LO" and not math.isnan(A.a[0] if mua else A.b[0]) and
                                    ((mua and yd.gia >= A.a[0]) or (not mua and yd.gia <= A.b[0])))
    if phien in H.PHIEN_LIEN_TUC and chu_dong:
        uoc = K.uoc_tinh_chu_dong(yd.chieu, yd.kl, yd.loai, gia_uoc, A, tran, san)
    truc = {}
    tv60 = nguon.tv_gan_day(yd.symbol, bay_gio_ms)   # trung vị 60 giây: so cùng loại với mốc theo phút
    # R1: M1/M2 so theo số bước giá (so được trong cùng mã); M3 so theo % (so được giữa các mã)
    sp_tick = _so(cs["spread_tick"])
    r1 = M.danh_gia("spread_tick", _so(tv60.get("spread_tick")) or sp_tick, yd.chieu, yd.symbol, khung, ngay, kho, ph, None)
    if m3_spread:
        r1m3 = M.danh_gia("spread_pct", _so(cs["spread_pct"]), yd.chieu, yd.symbol, None, ngay, None, None, m3_spread)
        if "M3" in r1m3.hang:
            r1.hang["M3"] = r1m3.hang["M3"]
            if r1.moc_dung is None and r1m3.moc_dung == "M3":
                r1.moc_dung, r1.diem, r1.ghi_chu = "M3", r1m3.diem, r1m3.ghi_chu
    if sp_tick is not None and sp_tick <= 1.0001:
        r1.diem, r1.ghi_chu = 0.0, "spread nhỏ nhất có thể (1 bước giá)"
        r1.moc_dung = r1.moc_dung or "LUAT"
    r1.mau = M.mau_sac(r1.diem)
    truc["R1"] = {**r1.to_dict(), "don_vi": "bước giá", "mo_ta": "Spread hiện tại so với mức bình thường",
                  "phu": f"{sp_tick or 0:.0f} bước giá = {pct_txt(cs['spread_pct'])}"}
    # R2
    sau_doi = _so(cs["sau3_ban"] if mua else cs["sau3_mua"])
    gia_tri_lenh = yd.kl * (yd.gia or gia_quyet_dinh or 0)
    r = gia_tri_lenh / sau_doi if sau_doi else None
    sau_tv = _so(tv60.get("sau3_ban" if mua else "sau3_mua")) or sau_doi
    r2 = M.danh_gia("sau3_doi_ung", sau_tv, yd.chieu, yd.symbol, khung, ngay, kho, ph, None)
    if m3_sau:
        tv_ma = _so(anh.get("total_val"))
        x3 = sau_tv / tv_ma if sau_tv and tv_ma else None
        r2m3 = M.danh_gia("sau3_doi_ung", x3, yd.chieu, yd.symbol, None, ngay, None, None, m3_sau)
        if "M3" in r2m3.hang:
            r2.hang["M3"] = r2m3.hang["M3"]
            if r2.moc_dung is None and r2m3.moc_dung == "M3":
                r2.moc_dung, r2.diem, r2.ghi_chu = "M3", r2m3.diem, r2m3.ghi_chu
    f = _f_r2(r)
    diem2 = max(x for x in (r2.diem, f) if x is not None) if (r2.diem is not None or f is not None) else None
    truc["R2"] = {**r2.to_dict(), "diem": diem2, "mau": M.mau_sac(diem2), "don_vi": "đồng",
                  "mo_ta": "Độ sâu 3 bước giá phía đối ứng; và lệnh của bạn so với độ sâu đó",
                  "ty_le_lenh": r, "phu": f"lệnh = {r * 100:.0f}% độ sâu" if r else ""}
    # R3
    d3, mo3 = _diem_r3(yd, A, uoc)
    truc["R3"] = {"ten": "do_manh_tay", "gia_tri": d3, "hang": {}, "diem": d3, "moc_dung": "LUAT",
                  "mau": M.mau_sac(d3), "ghi_chu": "trục theo luật, không phải phân vị", "don_vi": "",
                  "mo_ta": "Lệnh chờ hay lệnh ăn sổ, ăn sâu bao nhiêu", "phu": mo3}
    # R4
    bd = _so(ph["bien_dong_5p"].dropna().iloc[-1]) if len(ph) and ph["bien_dong_5p"].notna().any() else None
    r4 = M.danh_gia("bien_dong_5p", bd, yd.chieu, yd.symbol, khung, ngay, kho, ph, None)
    truc["R4"] = {**r4.to_dict(), "don_vi": "%", "mo_ta": "Dao động của giá giữa trong 5 phút qua",
                  "phu": "độ tin cậy thấp (dữ liệu 10 giây)" if yd.symbol not in nguon.vn30 else ""}
    # R5: theo LUẬT, liên tục: còn bao xa đến trần (mua) / sàn (bán) tính bằng % giá, so với nửa biên độ ±7%
    cach = _so(cs["cach_tran_tick"] if mua else cs["cach_san_tick"])
    trang = cs["trang_ban"] if mua else cs["trang_mua"]
    d5, kc = diem_r5(cach, _so(cs["gia_khop"]) or gia_quyet_dinh, tt, trang, cfg["phieu"]["r5_buoc_sat"])
    r5 = M.KetQuaMoc("cach_bien_tick", cach, moc_dung="LUAT")
    truc["R5"] = {**r5.to_dict(), "diem": d5, "mau": M.mau_sac(d5), "don_vi": "bước giá",
                  "mo_ta": "Khoảng cách đến giá trần (lệnh mua) / giá sàn (lệnh bán)",
                  "phu": ("đang trắng bên đối ứng" if trang else
                          f"còn {cach:.0f} bước giá ({_vnp(kc)})" if cach is not None and kc is not None else "")}
    # R6
    d6, ly_do6 = 0.0, []
    if phien in H.PHIEN_DINH_KY:
        d6, ly_do6 = 75.0, ["lệnh trong ATO/ATC không hủy được"]
    t = tu_ms(bay_gio_ms).time()
    if time(9, 15) <= t < time(9, 30):
        d6 = max(d6, 50.0)
        ly_do6.append("15 phút đầu phiên liên tục: giá và spread thường dao động mạnh nhất ngày")
    phut_truoc = cfg["phieu"]["r6_phut_truoc_nghi"]
    for moc_gio in (time(11, 30), time(14, 30)):
        con = (moc_gio.hour * 60 + moc_gio.minute) - (t.hour * 60 + t.minute)
        if yd.loai == "LO" and not chu_dong and 0 < con <= phut_truoc:
            d6 = max(d6, 75.0)
            ly_do6.append(f"còn {con} phút là hết phiên liên tục")
    dbk = DB.du_bao_khung(kho, yd.symbol, ngay, ph) if kho is not None else pd.DataFrame()
    dk = DB.diem_r6_khung(dbk, khung)
    if dk is not None:
        d6 = max(d6, dk)
        if dk >= 75:
            ly_do6.append("khung giờ này thường thanh khoản kém nhất trong các khung còn lại")
    truc["R6"] = {"ten": "thoi_diem", "gia_tri": d6, "hang": {}, "diem": d6, "moc_dung": "LUAT",
                  "mau": M.mau_sac(d6), "ghi_chu": "trục theo luật + dự báo khung giờ (B2)", "don_vi": "",
                  "mo_ta": "Phiên, thời điểm trong ngày", "phu": "; ".join(ly_do6)}
    out["truc"] = [{"ma": ma, "ten_hien_thi": ten, **truc[ma]} for ma, ten in TRUC]
    mid5 = ph["mid_cuoi"].dropna() if len(ph) else pd.Series(dtype=float)
    mid_nay = _so(cs["mid"]) or _so(cs["gia_khop"])
    out["thay_doi_5p_pct"] = ((mid_nay - mid5.iloc[-5]) / mid5.iloc[-5] * 100
                              if len(mid5) >= 5 and mid_nay else None)
    out["khung"] = khung
    out["spread_pct"] = _so(cs["spread_pct"])
    out["du_bao_khung"] = dbk.to_dict("records") if len(dbk) else []
    # ---- tầng 3
    uoc_tinh = {"chu_dong": uoc, "cho": None}
    if not chu_dong and yd.loai == "LO" and phien in H.PHIEN_LIEN_TUC and conn_th is not None:
        cung = A.b[0] if mua else A.a[0]
        b = H.buoc_gia(cung) if not math.isnan(cung) else H.buoc_gia(yd.gia)
        k = 0 if math.isnan(cung) else max(0, int(round(((cung - yd.gia) if mua else (yd.gia - cung)) / b)))
        tb_kl = max(float(ph["kl_khop"].tail(15).mean()) if len(ph) else 0.0, 100.0)
        Q0 = A.kl_tai("b" if mua else "a", float(yd.gia)) or 0.0
        lech = _so(cs["lech"]) or 0.0
        dt = {"spread_tick": _so(cs["spread_tick"]) or 1.0, "phut_xep_hang": math.log1p(Q0 / tb_kl),
              "lech_cung_chieu": lech if mua else -lech, "bien_dong": bd or 0.0,
              "log_gt_ngay": math.log(max((kho.gt_khop_ngay_tb(yd.symbol, ngay) if kho else None) or
                                          float(ph["gt_khop"].sum()) or 1.0, 1.0)),
              "khung": khung}
        xs = DB.xac_suat_khop(conn_th, dt, yd.chieu)
        if xs is not None:
            bang = xs["bang"]
            dong = bang[bang["k"] == min(k, max(CH.tham_so("du_bao", "c1_k")))]
            uoc_tinh["cho"] = {"k": k, "nguon": xs["nguon"],
                               "xac_suat": {h: _so(dong[f"p_{h}"].iloc[0]) for h in CH.tham_so("du_bao", "c1_h_phut")
                                            if f"p_{h}" in dong} if len(dong) else {},
                               "bang": bang.to_dict("records")}
    gia_dk = (uoc or {}).get("gia_tb") or yd.gia or gia_quyet_dinh or 0
    phi, thue = H.phi_thue(gia_dk * yd.kl, yd.chieu, phi_pct)
    uoc_tinh["phi"], uoc_tinh["thue"] = phi, thue
    out["uoc_tinh"] = uoc_tinh
    tb = kl_tb20(yd.symbol, ngay)
    ty = cfg["phieu"]["ty_le_tham_gia_pct"]
    out["thoat"] = {"kl_tb20": tb, "ty_le_pct": ty, "so_phien": so_phien_thoat(yd.kl, tb, ty),
                    "pct_tb20": yd.kl / tb * 100 if tb else None}
    out["tom_tat"] = tom_tat(out, nguon.vn30)
    return out


def tom_tat(p: dict, vn30=()) -> str:
    if not p["hop_le"]:
        return next(x["thong_diep"] for x in p["loi"] if x["ma"].startswith("L"))
    truc = {t["ma"]: t for t in p["truc"]}
    co_mau = [t for t in p["truc"] if t["mau"] in ("vang", "do")]
    uoc = (p["uoc_tinh"] or {}).get("chu_dong")
    duoi = ""
    if uoc and uoc.get("chi_phi_pct") is not None:
        duoi = (f" Nếu đặt ngay, ước tính chi phí khớp so với giá giữa là {_vnp(uoc['chi_phi_pct'])} "
                f"({_fmt_dong(uoc.get('chi_phi_dong'))} đồng).")
    if p.get("du_lieu_cham"):
        return "Dữ liệu của mã này đang chậm; chưa đánh giá được điều kiện hiện tại." + duoi
    if not co_mau:
        return "Điều kiện đặt lệnh lúc này bình thường với mã này." + duoi
    chon = max(co_mau, key=lambda t: (t["diem"], -UU_TIEN.index(t["ma"])))
    ma = chon["ma"]
    hang = chon.get("hang") or {}
    moc = chon.get("moc_dung")
    h = hang.get(moc, (None, 0, 0))[0] if moc in hang else None
    n = hang.get("M1", (None, 0, 0))[2] if "M1" in hang else 0
    if ma == "R1":
        if moc == "M1" and h is not None:
            cau = f"Spread đang rộng hơn {h:.0f}% số lần trong khung giờ này {n} phiên qua ({truc['R1']['phu']})."
        else:
            cau = f"Spread đang rộng hơn {h or 0:.0f}% các mã khác lúc này ({truc['R1']['phu']})."
    elif ma == "R2":
        r = chon.get("ty_le_lenh")
        cau = (f"Lệnh của bạn bằng {r * 100:.0f}% toàn bộ lượng đối ứng đang hiển thị ở 3 bước giá."
               if r and r >= 0.2 else "Sổ lệnh phía đối ứng đang mỏng hơn bình thường.")
    elif ma == "R3":
        cau = f"Lệnh này {chon['phu']}."
        if uoc and uoc.get("gia_tb"):
            cau = (f"Lệnh này {chon['phu']}; giá bình quân dự kiến {_fmt_dong(uoc['gia_tb'])} "
                   f"(lệch {_vnp(uoc['chi_phi_pct'])} so với giá giữa).")
    elif ma == "R4":
        cau = f"Giá đang dao động mạnh hơn {h or 0:.0f}% số lần thường ngày trong khung giờ này."
    elif ma == "R5":
        cau = f"Giá {chon['phu']} so với {'trần' if p['chieu'] == H.MUA else 'sàn'}."
    else:
        cau = (chon["phu"][:1].upper() + chon["phu"][1:] + ".") if chon["phu"] else "Thời điểm này kém thuận lợi."
    m3 = (chon.get("hang") or {}).get("M3")
    if moc == "M1" and m3 and HUONG_DIEM(m3[0], chon) >= CH.tham_so("mau", "vang_tu"):
        cau += " Các mã khác cũng đang như vậy."
    elif moc == "M1" and m3:
        cau += " Mã này đang khác thường so với các mã khác."
    return cau + duoi


def HUONG_DIEM(hang: float, truc: dict) -> float:  # noqa: N802
    ten = truc.get("ten")
    return M.diem_tu_hang(hang, ten) if ten in M.HUONG else hang


def canh_bao_t2(chieu: str, symbol: str, bay_gio_ms: int, lenh_mua_chua_ve: list) -> list[H.Loi]:
    """C01: bán khi cổ phiếu mua ảo chưa về (chỉ cảnh báo)."""
    if chieu != H.BAN or not lenh_mua_chua_ve:
        return []
    ds = ", ".join(f"{tu_ms(x['ts_dat_ms']):%d/%m} (bán được từ {tu_ms(x['ban_duoc_ms']):%H:%M %d/%m})"
                   for x in lenh_mua_chua_ve[:3])
    return [H.Loi("C01", f"Cổ phiếu {symbol} mua ảo ngày {ds} chưa về. Lệnh bán này được coi là bán cổ phiếu "
                         "có sẵn, không ghép trọn vòng với các lệnh mua đó.")]
