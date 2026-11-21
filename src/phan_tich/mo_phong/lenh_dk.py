"""
LỆNH ĐIỀU KIỆN TRÊN SÀN MÔ PHỎNG (lệnh ẢO):
  - chiều BÁN: dừng lỗ, chốt lời, OCO, trailing stop cho cổ phiếu đang nắm;
  - chiều MUA: mua LO khi giá khớp giảm về (≤) hoặc vượt lên (≥) giá kích hoạt (sl = giá kích hoạt, sl_gh = giá đặt).

Vòng đời một lệnh điều kiện (bảng lenh_dk trong nhật ký, đi theo cả chuỗi phiên):
  cho        đang theo dõi giá khớp từng ảnh chụp (trailing: cập nhật đỉnh)
  kich_hoat  giá đã chạm mức nhưng cổ phiếu chưa về tài khoản (T+2) -> bán ngay khi về (rủi ro khoảng trống)
  da_dat     đã sinh lệnh bán ảo (đi qua đúng máy khớp, phí, thuế như lệnh tay)
  ban_tay    người dùng tự bán hết vị thế trước khi điều kiện chạm
  huy        người dùng hủy

Lệnh bán sinh ra: dừng lỗ/trailing -> MTL (ngoài phiên liên tục: LO ở giá sàn, tức bán bằng mọi giá);
stop limit -> LO ở giá giới hạn; chốt lời -> LO ở giá chốt lời. Một ảnh chạm cả dừng lỗ và chốt lời: dừng lỗ trước
(bi quan, cùng quy ước với lenh_dieu_kien). Không có đường nào gửi lệnh ra ngoài.
"""

import pandas as pd

from src.luat import hose as H
from src.phan_tich.lenh import lenh_dieu_kien as LD

LOAI = {k: LD.LOAI[k] for k in ("oco", "stop", "stop_limit", "trailing_stop", "chot_loi")}
TRANG_THAI = {"cho": "Đang theo dõi", "kich_hoat": "Đã chạm, chờ cổ phiếu về", "da_dat": "Đã đặt lệnh bán",
              "ban_tay": "Bạn đã bán tay", "huy": "Đã hủy", "gtc": "Đã đặt LO, chờ khớp"}
CON_HIEU_LUC = ("cho", "kich_hoat", "gtc")
LOAI_MUA = {"mua_duoi": "Mua chờ (giá ≤ kích hoạt)", "mua_tren": "Mua chờ (giá ≥ kích hoạt)", "gtc_mua": "Mua GTC"}
LOAI_GTC = {"gtc_mua": H.MUA, "gtc_ban": H.BAN}
TEN_THEM = {"gtc_ban": "Bán GTC"}


def ten_loai(loai: str) -> str:
    return LOAI.get(loai) or LOAI_MUA.get(loai) or TEN_THEM.get(loai) or LD.LOAI.get(loai, loai)


def quet_mua(dk: dict, gia: pd.Series) -> float | None:
    """Giá khớp đầu tiên chạm điều kiện mua (≤ giá kích hoạt nếu 'mua_duoi', ≥ nếu 'mua_tren'), hoặc None."""
    k = float(dk["sl"])
    for g in gia.dropna().astype(float):
        if (g <= k) if dk["loai"] == "mua_duoi" else (g >= k):
            return g
    return None


def _f(x):
    return None if x is None or (isinstance(x, float) and x != x) else float(x)


def muc_dung(dk: dict, dinh: float | None = None) -> float | None:
    if dk["loai"] == "trailing_stop":
        d = _f(dinh) or _f(dk.get("dinh")) or _f(dk.get("gia_mua"))
        return d - float(dk["trailing"]) if d and _f(dk.get("trailing")) else None
    return _f(dk.get("sl")) if dk["loai"] in ("oco", "stop", "stop_limit") else None


def quet(dk: dict, gia: pd.Series) -> tuple[str | None, float | None, float | None]:
    """Duyệt giá khớp theo thời gian. Trả (lý do kích hoạt | None, đỉnh mới, giá lúc kích hoạt)."""
    dinh = _f(dk.get("dinh")) or _f(dk.get("gia_mua"))
    tp = _f(dk.get("tp")) if dk["loai"] in ("oco", "chot_loi") else None
    for g in gia.dropna().astype(float):
        dinh = max(dinh or g, g)
        dung = muc_dung(dk, dinh)
        if dung is not None and g <= dung:
            return ("trailing" if dk["loai"] == "trailing_stop" else "sl"), dinh, g
        if tp is not None and g >= tp:
            return "tp", dinh, g
    return None, dinh, None


def lenh_ban(dk: dict, ly_do: str, kl: int, tt: H.ThongTinMa | None, phien: str) -> H.YDinh | None:
    hop_le = H.loai_lenh_hop_le(phien)
    if not hop_le:
        return None
    bien = (lambda g: int(min(max(g, tt.san or g), tt.tran or g))) if tt else int  # noqa: E731  giá LO trong biên độ
    if ly_do == "tp":
        return H.YDinh(dk["symbol"], H.BAN, kl, "LO", bien(float(_f(dk.get("sl_gh")) if dk["loai"] == "chot_loi"
                                                                  and _f(dk.get("sl_gh")) else dk["tp"])))
    if dk["loai"] == "stop_limit" and _f(dk.get("sl_gh")):
        return H.YDinh(dk["symbol"], H.BAN, kl, "LO", bien(float(dk["sl_gh"])))
    if "MTL" in hop_le:
        return H.YDinh(dk["symbol"], H.BAN, kl, "MTL", None)
    return H.YDinh(dk["symbol"], H.BAN, kl, "LO", int(tt.san) if tt and tt.san else None)


def xu_ly(nk, nguon, chuoi_id: int, tk, bay_gio_ms: int, dat) -> list[str]:
    """Chạy mọi lệnh điều kiện còn hiệu lực của chuỗi đến `bay_gio_ms`. `dat(yd)` đặt lệnh bán ảo, trả id lệnh.
    Trả các thông báo cho người dùng."""
    from src.phan_tich.mo_phong.dong_ho import tu_ms
    tb = []
    ds = nk.ds_lenh_dk(chuoi_id)
    if not len(ds):
        return tb
    phien = H.phien_luc(tu_ms(bay_gio_ms))
    hom_nay = tu_ms(bay_gio_ms).date().isoformat()
    for _, r in ds[ds["trang_thai"].isin(CON_HIEU_LUC)].iterrows():
        dk = r.to_dict()
        sym = dk["symbol"]
        if dk.get("het_han") and hom_nay > str(dk["het_han"]):
            nk.cap_nhat_lenh_dk(int(dk["id"]), trang_thai="huy", ly_do="het_han", kich_hoat_ms=int(bay_gio_ms))
            tb.append(f"{sym}: lệnh điều kiện #{int(dk['id'])} hết hiệu lực.")
            continue
        if dk["loai"] in LOAI_GTC:
            tb += _xu_ly_gtc(nk, nguon, dk, tk, bay_gio_ms, phien, hom_nay, dat)
            continue
        v = tk.vi_tri.get(sym)
        a = nguon.anh(sym, bay_gio_ms)
        gia_cuoi = _f(a["last_price"].dropna().iloc[-1]) if len(a) and a["last_price"].notna().any() else None
        if dk["loai"] in LOAI_MUA:
            tb += _xu_ly_mua(nk, nguon, dk, a, tk, bay_gio_ms, phien, dat)
            continue
        if v is None or v.tong <= 0:
            nk.cap_nhat_lenh_dk(int(dk["id"]), trang_thai="ban_tay", ly_do="tay", gia_ban=gia_cuoi,
                                kich_hoat_ms=bay_gio_ms)
            tb.append(f"{sym}: bạn đã bán hết trước khi lệnh điều kiện chạm, lệnh điều kiện tự hủy.")
            continue
        if v.tong < int(dk["kl"]):
            nk.cap_nhat_lenh_dk(int(dk["id"]), kl=int(v.tong))
            dk["kl"] = int(v.tong)
        if dk["trang_thai"] == "cho":
            moi = a[a["ts_ms"] > int(dk.get("kiem_ms") or 0)]["last_price"]
            ly_do, dinh, g = quet(dk, moi)
            sua = {"kiem_ms": int(bay_gio_ms), "dinh": dinh}
            if ly_do:
                sua.update(trang_thai="kich_hoat", ly_do=ly_do, kich_hoat_ms=int(bay_gio_ms))
                dk.update(sua)
                tb.append(f"{sym}: giá {g / 1000:.2f} chạm {'chốt lời' if ly_do == 'tp' else 'dừng lỗ'}.")
            nk.cap_nhat_lenh_dk(int(dk["id"]), **sua)
        if dk["trang_thai"] == "kich_hoat":
            kl = min(int(dk["kl"]), v.ban_duoc) // 100 * 100 or min(int(dk["kl"]), v.ban_duoc)
            yd = lenh_ban(dk, dk["ly_do"], kl, nguon.thong_tin_ma(sym), phien) if kl > 0 else None
            if yd is None:
                continue        # chưa về tài khoản hoặc ngoài giờ nhận lệnh: thử lại ở lần sau
            lenh_id = dat(yd)
            nk.cap_nhat_lenh_dk(int(dk["id"]), trang_thai="da_dat", lenh_id=lenh_id)
            tb.append(f"{sym}: đã tự đặt lệnh bán ảo #{lenh_id} ({yd.loai} {kl:,} cp).".replace(",", "."))
    return tb


def _xu_ly_gtc(nk, nguon, dk: dict, tk, bay_gio_ms: int, phien: str, hom_nay: str, dat) -> list[str]:
    """GTC: đặt LO ở giá đặt mỗi phiên trong khoảng hiệu lực cho tới khi khớp đủ. Lệnh LO hết phiên chưa khớp hết
    thì phiên sau đặt lại phần còn lại."""
    sym, chieu, tb = dk["symbol"], LOAI_GTC[dk["loai"]], []
    if (dk.get("tu_ngay") and hom_nay < str(dk["tu_ngay"])) or not H.loai_lenh_hop_le(phien):
        return tb
    con = int(dk["kl"])
    if _f(dk.get("lenh_id")):
        l = nk.ds_lenh()
        l = l[l["id"] == int(dk["lenh_id"])] if len(l) else l
        if len(l):
            r = l.iloc[0]
            if pd.isna(r["ts_ket_thuc_ms"]):
                return tb                   # lệnh hôm nay còn chờ khớp
            con -= int(r["kl_khop_tt"] or 0)
            if con <= 0:
                nk.cap_nhat_lenh_dk(int(dk["id"]), trang_thai="da_dat", kl=int(dk["kl"]))
                tb.append(f"{sym}: lệnh GTC #{int(dk['id'])} đã khớp đủ.")
                return tb
            if str(pd.Timestamp(int(r["ts_dat_ms"]), unit="ms", tz="Asia/Ho_Chi_Minh").date()) >= hom_nay:
                nk.cap_nhat_lenh_dk(int(dk["id"]), kl=con)
                return tb                   # hết lệnh trong phiên hôm nay: phiên sau đặt lại
    gia = int(float(dk["sl_gh"]))
    tt = nguon.thong_tin_ma(sym)
    if tt and not (tt.san <= gia <= tt.tran):
        return tb                           # ngoài biên độ phiên này: chờ phiên khác
    if chieu == H.MUA and con * gia * 1.003 > tk.suc_mua:
        return tb
    if chieu == H.BAN:
        v = tk.vi_tri.get(sym)
        con = min(con, v.ban_duoc if v else 0) // 100 * 100
        if con <= 0:
            return tb
    lenh_id = dat(H.YDinh(sym, chieu, con, "LO", gia))
    nk.cap_nhat_lenh_dk(int(dk["id"]), trang_thai="gtc", kl=con, lenh_id=lenh_id, kich_hoat_ms=int(bay_gio_ms))
    tb.append(f"{sym}: lệnh GTC đặt LO {'mua' if chieu == H.MUA else 'bán'} ảo #{lenh_id} ({gia / 1000:.2f}).")
    return tb


def _xu_ly_mua(nk, nguon, dk: dict, a: pd.DataFrame, tk, bay_gio_ms: int, phien: str, dat) -> list[str]:
    sym, tb = dk["symbol"], []
    if dk["trang_thai"] == "cho":
        g = quet_mua(dk, a[a["ts_ms"] > int(dk.get("kiem_ms") or 0)]["last_price"]) if len(a) else None
        sua = {"kiem_ms": int(bay_gio_ms)}
        if g is not None:
            sua.update(trang_thai="kich_hoat", ly_do="cham", kich_hoat_ms=int(bay_gio_ms))
            dk.update(sua)
            tb.append(f"{sym}: giá {g / 1000:.2f} chạm điều kiện mua.")
        nk.cap_nhat_lenh_dk(int(dk["id"]), **sua)
    if dk["trang_thai"] != "kich_hoat" or not H.loai_lenh_hop_le(phien):
        return tb                       # chưa chạm, hoặc ngoài giờ nhận lệnh: thử lại ở lần sau
    tt = nguon.thong_tin_ma(sym)
    mtl = not _f(dk.get("sl_gh")) and "MTL" in H.loai_lenh_hop_le(phien)
    gia = int(float(_f(dk.get("sl_gh")) or dk["sl"]))
    gia = int(min(max(gia, tt.san or gia), tt.tran or gia)) if tt else gia
    kl = int(dk["kl"])
    if kl * (tt.tran if mtl and tt else gia) * 1.003 > tk.suc_mua:       # 0,3%: chừa phí; MTL tính theo giá trần
        nk.cap_nhat_lenh_dk(int(dk["id"]), trang_thai="huy", ly_do="thieu_tien", kich_hoat_ms=int(bay_gio_ms))
        tb.append(f"{sym}: chạm điều kiện mua nhưng không đủ sức mua ảo, lệnh điều kiện tự hủy.")
        return tb
    lenh_id = dat(H.YDinh(sym, H.MUA, kl, "MTL", None) if mtl else H.YDinh(sym, H.MUA, kl, "LO", gia))
    nk.cap_nhat_lenh_dk(int(dk["id"]), trang_thai="da_dat", lenh_id=lenh_id)
    tb.append(f"{sym}: đã tự đặt lệnh mua ảo #{lenh_id} ({'MTL' if mtl else f'LO {gia / 1000:.2f}'}, {kl:,} cp)."
              .replace(",", "."))
    return tb


def cham(dk: dict, von: float, gia_ban: float | None) -> dict:
    """Điểm kỷ luật 6 tiêu chí (lenh_dieu_kien.cham_ky_luat) cho một lệnh điều kiện trên sàn."""
    loai = dk.get("loai") or "khong"
    kh = LD.KeHoach(dk["symbol"], "", int(dk.get("kl") or 0), loai, sl=_f(dk.get("sl")), sl_gioi_han=_f(dk.get("sl_gh")),
                    tp=_f(dk.get("tp")), trailing=_f(dk.get("trailing")))
    gm = _f(dk.get("gia_mua"))
    ly_do = {"tay": "tay", "sl": "sl", "tp": "tp", "trailing": "trailing"}.get(dk.get("ly_do") or "", "chua_xong")
    sl0 = muc_dung({**dk, "dinh": None}) if loai != "khong" else None
    r = (gia_ban - gm) / (gm - sl0) if gia_ban and gm and sl0 and gm > sl0 else None
    kq = LD.KetQua(da_vao=True, gia_mua=gm, gia_ban=gia_ban, ly_do=ly_do, r=r)
    return LD.cham_ky_luat(kh, kq, gm or 0, von, _f(dk.get("atr")), dk.get("sua") or [])


def cham_chuoi(nk, chuoi_id: int) -> list[dict]:
    """Điểm kỷ luật từng vị thế của một chuỗi phiên: mỗi lệnh điều kiện một dòng; mã đã mua mà không có lệnh điều
    kiện nào cũng một dòng (không có dừng lỗ -> D1, D2 chưa đạt)."""
    ch = nk.chuoi(chuoi_id)
    if not len(ch):
        return []
    von = float(ch["von_ao"].iloc[0] or 0)
    l = nk.ds_lenh()
    l = l[l["buoi_tap_id"].isin(ch["id"])] if len(l) else l
    dk = nk.ds_lenh_dk(chuoi_id)
    out = []
    dk = dk[~dk["loai"].isin(list(LOAI_MUA) + list(LOAI_GTC))] if len(dk) else dk
    for _, r in dk[dk["trang_thai"] != "huy"].iterrows() if len(dk) else []:
        d = r.to_dict()
        gb = _f(d.get("gia_ban"))
        if d.get("lenh_id") and len(l) and (l["id"] == d["lenh_id"]).any():
            gb = _f(l.loc[l["id"] == d["lenh_id"], "gia_tb_tt"].iloc[0]) or gb
        out.append({"dk": d, "gia_ban": gb, "cham": cham(d, von, gb)})
    mua = l[(l["chieu"] == H.MUA) & (l["kl_khop_tt"] > 0)] if len(l) else l
    co = set(dk["symbol"]) if len(dk) else set()
    for sym, g in (mua.groupby("symbol") if len(mua) else []):
        if sym in co:
            continue
        kl = int(g["kl_khop_tt"].sum())
        d = {"symbol": sym, "loai": "khong", "kl": kl, "gia_mua": float((g["kl_khop_tt"] * g["gia_tb_tt"]).sum() / kl),
             "trang_thai": "khong", "sua": []}
        out.append({"dk": d, "gia_ban": None, "cham": cham(d, von, None)})
    return out


if __name__ == "__main__":     # tự kiểm
    dk = {"symbol": "AAA", "loai": "oco", "sl": 9500, "tp": 11000, "gia_mua": 10000}
    assert quet(dk, pd.Series([10000, 10200, 9500]))[0] == "sl"
    assert quet(dk, pd.Series([10000, 11000]))[0] == "tp"
    tr = {"symbol": "AAA", "loai": "trailing_stop", "trailing": 500, "gia_mua": 10000}
    ly, dinh, g = quet(tr, pd.Series([10000, 11000, 10600, 10500]))
    assert ly == "trailing" and dinh == 11000 and g == 10500
    assert quet(tr, pd.Series([10000, 9600]))[0] is None
    c = cham({**dk, "kl": 1000, "sua": []}, 100_000_000, None)
    assert c["tieu_chi"][0]["dat"] is True and c["diem"] is not None
    c = cham({"symbol": "AAA", "loai": "khong", "kl": 1000, "gia_mua": 10000}, 100_000_000, None)
    assert c["tieu_chi"][0]["dat"] is False
    m = {"symbol": "AAA", "loai": "mua_duoi", "sl": 9800}
    assert quet_mua(m, pd.Series([10000, 9900, 9800])) == 9800 and quet_mua(m, pd.Series([10000])) is None
    assert quet_mua({**m, "loai": "mua_tren", "sl": 10200}, pd.Series([10000, 10250])) == 10250
    print("ok")
