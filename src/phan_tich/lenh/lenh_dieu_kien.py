"""
LỆNH ĐIỀU KIỆN ẢO trên nến 1 phút lịch sử (SSI) — phòng tập kỷ luật CẮT LỖ / CHỐT LỜI.

Các loại thoát lệnh mô phỏng theo 7 loại lệnh điều kiện trong tài liệu SSI (mục fco-order-place, Phụ lục FCO):
  stop                 dừng lỗ: giá chạm mức kích hoạt -> bán ngay (lệnh thị trường)
  stop_limit           dừng lỗ giới hạn: chạm mức kích hoạt -> đặt bán giới hạn; giá rơi quá nhanh thì có thể KHÔNG khớp
  chot_loi (gtd)       bán giới hạn ở giá mục tiêu, hiệu lực tới ngày hết hạn
  oco                  dừng lỗ + chốt lời, cái nào chạm trước thì hủy cái kia
  trailing_stop        dừng lỗ đuổi theo đỉnh: mức dừng = đỉnh cao nhất từ khi mua − khoảng trailing
  trailing_stop_limit  như trên nhưng bán giới hạn
  khong                không đặt điều kiện (chỉ thoát khi hết hạn hoặc bán tay) — để so sánh
Chỉ là mô phỏng. Dự án KHÔNG gọi API lệnh điều kiện (FCO) của SSI.

Quy ước thận trọng (ghi rõ trong docs/3_phuong_phap.md):
  - Vào lệnh thị trường: khớp ở giá MỞ của nến kế tiếp + 1 bước giá (trượt giá).
  - Cổ phiếu mua về sau T+2, bán được từ 13:00 phiên T+2 (config/luat_hose.json). Trước đó mọi điều kiện bị "khóa":
    nếu giá đã thủng dừng lỗ khi được bán -> bán ở giá mở của nến đầu tiên được bán (rủi ro khoảng trống).
  - Dừng lỗ thị trường khớp ở min(mức dừng, giá mở) − 1 bước giá; giới hạn khớp đúng giá nếu nến chạm.
  - Nến chạm CẢ dừng lỗ và chốt lời: coi như dừng lỗ trước (bi quan).
  - Phí mua/bán 0,15%, thuế bán 0,1% (config/thong_so.json > chi_phi).
"""

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.luat import hose as H

LOAI = {
    "oco": "Dừng lỗ + chốt lời (OCO)",
    "stop": "Dừng lỗ (stop)",
    "stop_limit": "Dừng lỗ giới hạn (stop limit)",
    "trailing_stop": "Dừng lỗ đuổi theo đỉnh (trailing stop)",
    "trailing_stop_limit": "Trailing stop giới hạn",
    "chot_loi": "Chỉ chốt lời (GTD)",
    "khong": "Không đặt điều kiện",
}
LY_DO = {"sl": "Dừng lỗ", "tp": "Chốt lời", "trailing": "Trailing stop", "het_han": "Hết hạn kế hoạch",
         "tay": "Bán tay", "chua_vao": "Lệnh mua không khớp", "chua_xong": "Đang nắm giữ"}


@dataclass
class KeHoach:
    symbol: str
    ts_vao: str                     # 'YYYY-MM-DD HH:MM' — thời điểm quyết định mua
    kl: int
    loai: str = "oco"
    sl: float | None = None          # giá kích hoạt dừng lỗ
    sl_gioi_han: float | None = None # giá bán giới hạn sau khi kích hoạt (stop_limit)
    tp: float | None = None          # giá chốt lời
    trailing: float | None = None    # khoảng trailing (đồng)
    han_phien: int = 20              # số phiên tối đa nắm giữ
    gia_lo: float | None = None      # mua giới hạn ở giá này (None = lệnh thị trường)


@dataclass
class KetQua:
    da_vao: bool = False
    ts_mua: str | None = None
    gia_mua: float | None = None
    ts_ban: str | None = None
    gia_ban: float | None = None
    ly_do: str = "chua_vao"
    lai_lo: float = 0.0              # đồng, sau phí + thuế
    lai_lo_pct: float = 0.0
    r: float | None = None           # bội số rủi ro ban đầu (lãi/lỗ ÷ (giá mua − dừng lỗ))
    mae_pct: float = 0.0             # lỗ tạm lớn nhất khi nắm giữ
    mfe_pct: float = 0.0             # lãi tạm lớn nhất khi nắm giữ
    so_phien: int = 0
    ts_ban_duoc: str | None = None
    khong_khop_gioi_han: bool = False
    gap_khi_mo_khoa: bool = False
    duong_sl: list = field(default_factory=list)     # [(ts, mức dừng)] cho biểu đồ

    def dict(self) -> dict:
        return asdict(self)


def _s(x: float, le: int = 1) -> str:
    """Số kiểu Việt Nam: dấu phẩy thập phân."""
    return f"{x:.{le}f}".replace(".", ",")


def _phi() -> tuple[float, float]:
    c = CH.thong_so().get("chi_phi", {})
    return float(c.get("phi_mac_dinh_pct", 0.15)) / 100, float(c.get("thue_ban_pct", 0.1)) / 100


def _ngay_gd_sau(d: date, n: int) -> date:
    k = 0
    while k < n:
        d += timedelta(days=1)
        if CH.la_ngay_giao_dich(d):
            k += 1
    return d


def ts_ban_duoc(ts_mua: str) -> str:
    """Cổ phiếu mua phiên T bán được từ `gio_co_phieu_ve` của phiên T+t_cong."""
    luat = CH.luat()
    d = _ngay_gd_sau(date.fromisoformat(ts_mua[:10]), int(luat.get("t_cong", 2)))
    return f"{d.isoformat()} {luat.get('gio_co_phieu_ve', '13:00')}"


def lam_tron(gia: float, len_: bool = False) -> float:
    b = H.buoc_gia(gia)
    return (np.ceil(gia / b) if len_ else np.floor(gia / b)) * b


def chay(nen: pd.DataFrame, kh: KeHoach, den_ts: str | None = None, ban_tay_ts: str | None = None,
         sua: list[dict] | None = None) -> KetQua:
    """Mô phỏng kế hoạch trên nến phút `nen` (cột ts, ngay, o, h, l, c), sắp theo ts.

    den_ts   : chỉ chạy đến thời điểm này (phát lại từng bước); None = đến khi kế hoạch kết thúc.
    ban_tay_ts: bán tay ở giá mở nến sau thời điểm này.
    sua      : các lần sửa mức dừng lỗ/chốt lời trong lúc nắm giữ [{"ts", "sl", "tp", "trailing"}].
    """
    phi, thue = _phi()
    kq = KetQua()
    d = nen[nen["ts"] > kh.ts_vao].reset_index(drop=True)
    if not len(d):
        return kq
    ngay_ds = sorted(d["ngay"].unique())
    han = ngay_ds[min(len(ngay_ds), max(1, kh.han_phien)) - 1]
    d = d[d["ngay"] <= han].reset_index(drop=True)
    ts, o, h, l, c = (d[x].to_numpy() for x in ("ts", "o", "h", "l", "c"))
    i = 0
    # ---- vào lệnh
    if kh.gia_lo:
        ngay0 = ts[0][:10]
        while i < len(d) and ts[i][:10] == ngay0:
            if l[i] <= kh.gia_lo:
                kq.gia_mua = min(kh.gia_lo, o[i])
                break
            i += 1
        if kq.gia_mua is None:
            kq.ly_do = "chua_vao"
            return kq
    else:
        kq.gia_mua = float(o[0] + H.buoc_gia(o[0]) * CH.thong_so().get("ke_hoach", {}).get("truot_gia_buoc", 1))
    kq.da_vao, kq.ts_mua = True, ts[i]
    gm = kq.gia_mua
    mo_khoa = ts_ban_duoc(ts[i])
    kq.ts_ban_duoc = mo_khoa
    sl, tp, tr, slg = kh.sl, kh.tp, kh.trailing, kh.sl_gioi_han
    loai = kh.loai
    dung_sl = loai in ("oco", "stop", "stop_limit")
    dung_tp = loai in ("oco", "chot_loi")
    dung_tr = loai in ("trailing_stop", "trailing_stop_limit")
    gioi_han = loai in ("stop_limit", "trailing_stop_limit")
    sua = sorted(sua or [], key=lambda x: x["ts"])
    k_sua = 0
    dinh = gm
    kich_hoat_gh: float | None = None       # giá giới hạn chờ khớp sau khi kích hoạt (stop limit)
    ngay_kich_hoat = ""
    rui_ro = (gm - sl) if (sl and sl < gm) else ((tr if tr else None))
    ban, gia_ban, ly_do = None, None, None
    tick = lambda g: H.buoc_gia(g)  # noqa: E731
    j = i
    while j < len(d):
        t = ts[j]
        if den_ts and t > den_ts:
            break
        while k_sua < len(sua) and sua[k_sua]["ts"] <= t:
            s = sua[k_sua]
            sl = s.get("sl", sl)
            tp = s.get("tp", tp)
            tr = s.get("trailing", tr)
            if s.get("sl") is not None and loai == "khong":
                loai, dung_sl = "stop", True
            if s.get("tp") is not None and loai in ("khong", "stop"):
                dung_tp = True
            k_sua += 1
        kq.mae_pct = min(kq.mae_pct, 100 * (l[j] - gm) / gm)
        kq.mfe_pct = max(kq.mfe_pct, 100 * (h[j] - gm) / gm)
        muc_tr = (dinh - tr) if (dung_tr and tr) else None
        muc = muc_tr if dung_tr else (sl if dung_sl else None)
        if muc is not None and (not kq.duong_sl or kq.duong_sl[-1][1] != muc):
            kq.duong_sl.append((t, float(muc)))
        duoc_ban = t >= mo_khoa
        if ban_tay_ts and t > ban_tay_ts and duoc_ban:
            ban, gia_ban, ly_do = t, float(o[j]), "tay"
            break
        if duoc_ban:
            if kich_hoat_gh is not None and t[:10] != ngay_kich_hoat:
                # Lệnh bán giới hạn sau kích hoạt chỉ hiệu lực trong ngày: hết ngày chưa khớp -> hết bảo vệ
                kich_hoat_gh = None
                dung_sl = dung_tr = False
                muc = None
            if kich_hoat_gh is not None:                       # lệnh giới hạn đang chờ sau khi kích hoạt
                if h[j] >= kich_hoat_gh:
                    ban, gia_ban, ly_do = t, float(max(kich_hoat_gh, o[j])), "trailing" if loai.startswith("trailing") else "sl"
                    break
            elif muc is not None and l[j] <= muc:
                mo_dau = (j > 0 and ts[j - 1] < mo_khoa) or j == i
                if mo_dau and o[j] < muc:
                    kq.gap_khi_mo_khoa = True
                if gioi_han:
                    gh = slg if (slg and not dung_tr) else muc - tick(muc)
                    if h[j] >= gh and o[j] >= gh:
                        ban, gia_ban, ly_do = t, float(gh if o[j] >= muc else max(gh, o[j])), "trailing" if loai.startswith("trailing") else "sl"
                        break
                    kich_hoat_gh, ngay_kich_hoat = gh, t[:10]
                    kq.khong_khop_gioi_han = True
                else:
                    gia = min(muc, o[j]) - tick(min(muc, o[j]))
                    ban, gia_ban, ly_do = t, float(gia), "trailing" if loai.startswith("trailing") else "sl"
                    break
            elif dung_tp and tp and h[j] >= tp:
                ban, gia_ban, ly_do = t, float(max(tp, o[j])), "tp"
                break
        dinh = max(dinh, h[j])
        j += 1
    kq.so_phien = len({x[:10] for x in ts[i:j + 1 if ban else j]})
    if ban is None:
        het = j >= len(d)
        if het:
            ban, gia_ban, ly_do = ts[-1], float(c[-1]), "het_han"
            if ts[-1] < mo_khoa:          # hạn kế hoạch ngắn hơn T+2: chưa bán được
                ban, gia_ban, ly_do = None, None, "chua_xong"
        else:
            ly_do = "chua_xong"
    if kich_hoat_gh is not None and ly_do in ("sl", "trailing"):
        kq.khong_khop_gioi_han = False
    kq.ly_do = ly_do
    gia_tinh = gia_ban if gia_ban is not None else float(c[min(j, len(d) - 1)])
    kq.ts_ban, kq.gia_ban = ban, gia_ban
    mua_gt = gm * kh.kl * (1 + phi)
    ban_gt = gia_tinh * kh.kl * (1 - phi - thue)
    kq.lai_lo = float(ban_gt - mua_gt)
    kq.lai_lo_pct = float(100 * kq.lai_lo / mua_gt) if mua_gt else 0.0
    if rui_ro and rui_ro > 0:
        kq.r = float((gia_tinh - gm) / rui_ro)
    return kq


# ---------------------------------------------------------------- so sánh phương án, kiểm định lịch sử
def phuong_an_chuan(gia_mua: float, atr_pct: float | None = None) -> list[tuple[str, dict]]:
    """Các phương án đối chứng cho cùng điểm vào: tham số ở thong_so.json > ke_hoach."""
    cfg = CH.thong_so().get("ke_hoach", {})
    out: list[tuple[str, dict]] = [("Không dừng lỗ", {"loai": "khong"})]
    for p in cfg.get("phuong_an_sl_pct", [3, 5, 7]):
        out.append((f"Dừng lỗ {p}%", {"loai": "stop", "sl": lam_tron(gia_mua * (1 - p / 100))}))
    tpp, slp = cfg.get("phuong_an_tp_pct", 10), cfg.get("phuong_an_sl_pct", [3, 5, 7])[1]
    out.append((f"OCO −{slp}% / +{tpp}%", {"loai": "oco", "sl": lam_tron(gia_mua * (1 - slp / 100)),
                                          "tp": lam_tron(gia_mua * (1 + tpp / 100), True)}))
    trp = cfg.get("phuong_an_trailing_pct", 5)
    out.append((f"Trailing {trp}%", {"loai": "trailing_stop", "trailing": gia_mua * trp / 100}))
    if atr_pct:
        out.append(("Dừng lỗ 2×ATR", {"loai": "stop", "sl": lam_tron(gia_mua * (1 - 2 * atr_pct / 100))}))
    return out


def so_sanh(nen: pd.DataFrame, kh: KeHoach, atr_pct: float | None = None) -> pd.DataFrame:
    """Chạy kế hoạch của người dùng và các phương án đối chứng trên CÙNG điểm vào."""
    goc = chay(nen, kh)
    if not goc.da_vao:
        return pd.DataFrame()
    rows = [{"phuong_an": "Kế hoạch ban đầu của bạn", **_tom(goc)}]
    for ten, ts in phuong_an_chuan(goc.gia_mua, atr_pct):
        k = KeHoach(**{**asdict(kh), "loai": "khong", "sl": None, "tp": None, "trailing": None, "sl_gioi_han": None, **ts})
        rows.append({"phuong_an": ten, **_tom(chay(nen, k))})
    return pd.DataFrame(rows)


def _tom(k: KetQua) -> dict:
    return {"ly_do": LY_DO.get(k.ly_do, k.ly_do), "lai_lo_pct": round(k.lai_lo_pct, 2), "r": k.r,
            "mae_pct": round(k.mae_pct, 2), "so_phien": k.so_phien, "ts_ban": k.ts_ban}


def kiem_dinh(nen: pd.DataFrame, so_diem: int | None = None, han_phien: int = 20, seed: int = 7,
              atr_pct: float | None = None) -> pd.DataFrame:
    """Mỗi quy tắc thoát lệnh chạy trên `so_diem` điểm vào NGẪU NHIÊN trong năm (cùng các điểm cho mọi quy tắc).
    Không phải chiến lược mua: điểm vào ngẫu nhiên để chỉ so cách QUẢN TRỊ RỦI RO sau khi đã mua."""
    cfg = CH.thong_so().get("ke_hoach", {})
    so_diem = so_diem or int(cfg.get("so_diem_vao_kiem_dinh", 80))
    if not len(nen):
        return pd.DataFrame()
    ngay = sorted(nen["ngay"].unique())
    hop_le = nen[nen["ngay"].isin(ngay[:max(0, len(ngay) - han_phien)]) & nen["ts"].str[11:16].between("09:30", "14:00")]
    if not len(hop_le):
        return pd.DataFrame()
    rng = np.random.default_rng(seed)
    diem = hop_le["ts"].to_numpy()[rng.choice(len(hop_le), size=min(so_diem, len(hop_le)), replace=False)]
    rows = []
    for ts in sorted(diem):
        k0 = chay(nen, KeHoach("x", ts, 100, loai="khong", han_phien=han_phien))
        if not k0.da_vao:
            continue
        for ten, tham in phuong_an_chuan(k0.gia_mua, atr_pct):
            k = chay(nen, KeHoach("x", ts, 100, han_phien=han_phien, **tham))
            rows.append({"ts_vao": ts, "phuong_an": ten, "lai_lo_pct": k.lai_lo_pct, "ly_do": k.ly_do,
                         "mae_pct": k.mae_pct, "so_phien": k.so_phien})
    return pd.DataFrame(rows)


def tong_ket_kiem_dinh(kd: pd.DataFrame) -> pd.DataFrame:
    if not len(kd):
        return pd.DataFrame()
    g = kd.groupby("phuong_an", sort=False)["lai_lo_pct"]
    out = pd.DataFrame({"so_lan": g.size(), "ty_le_lai_pct": 100 * g.apply(lambda x: (x > 0).mean()),
                        "tb_pct": g.mean(), "trung_vi_pct": g.median(), "te_nhat_pct": g.min(),
                        "tot_nhat_pct": g.max(), "lech_chuan_pct": g.std()}).reset_index()
    return out


# ---------------------------------------------------------------- chấm kỷ luật
def cham_ky_luat(kh: KeHoach, kq: KetQua, gia_vao_uoc: float, von: float, atr_pct: float | None,
                 sua: list[dict] | None = None) -> dict:
    """Chấm 6 tiêu chí kỷ luật (Đạt / Chưa đạt / Không áp dụng) và điểm 0–100.

    Căn cứ: quản trị rủi ro theo tỷ lệ vốn (quy tắc 1–2% vốn mỗi lệnh, Elder 1993; Tharp 2007), tỷ lệ lời/lỗ ≥ 1,5,
    dừng lỗ theo biến động (bội số ATR, Wilder 1978), hiệu ứng phân bổ — gồng lỗ, chốt lời non
    (Shefrin & Statman 1985; Odean 1998)."""
    cfg = CH.thong_so().get("ke_hoach", {})
    sua = sua or []
    gm = kq.gia_mua or gia_vao_uoc
    sl0 = kh.sl if kh.loai in ("oco", "stop", "stop_limit") else (gm - kh.trailing if kh.trailing else None)
    tc = []

    def them(ma, ten, dat, giai_thich):
        tc.append({"ma": ma, "ten": ten, "dat": None if dat is None else bool(dat), "giai_thich": giai_thich})

    co_sl = sl0 is not None and sl0 < gm
    them("D1", "Có dừng lỗ ngay từ đầu", co_sl,
         "Có mức dừng lỗ ngay từ đầu." if co_sl else "Mua mà không có mức dừng lỗ: khoản lỗ không có giới hạn.")
    if co_sl:
        rr_von = 100 * kh.kl * (gm - sl0) / von if von else None
        nguong = float(cfg.get("rui_ro_toi_da_pct_von", 2))
        them("D2", f"Rủi ro mỗi lệnh ≤ {nguong:g}% vốn", rr_von is not None and rr_von <= nguong + 1e-9,
             f"Nếu chạm dừng lỗ, bạn mất khoảng {_s(rr_von, 2)}% vốn, chưa gồm phí, thuế, trượt giá và trường hợp giá "
             "mở cửa vượt qua dừng lỗ." if rr_von is not None else "Không tính được.")
        if atr_pct:
            kc = 100 * (gm - sl0) / gm
            hep, rong = float(cfg.get("sl_hep_atr", 0.5)), float(cfg.get("sl_rong_atr", 3))
            ok = hep * atr_pct <= kc <= rong * atr_pct
            them("D3", "Khoảng dừng lỗ hợp với biến động", ok,
                 f"Dừng lỗ cách giá mua {_s(kc)}% = {_s(kc / atr_pct)} lần ATR ({_s(atr_pct)}%/phiên). "
                 + ("Hợp lý." if ok else ("Quá hẹp: dao động bình thường cũng đủ quét dừng lỗ." if kc < hep * atr_pct
                                          else "Quá rộng: chấp nhận lỗ lớn hơn mức dao động thường gặp.")))
        else:
            them("D3", "Khoảng dừng lỗ hợp với biến động", None, "Chưa đủ nến ngày để tính ATR.")
    else:
        them("D2", "Rủi ro mỗi lệnh trong giới hạn vốn", False, "Không có dừng lỗ nên rủi ro không giới hạn.")
        them("D3", "Khoảng dừng lỗ hợp với biến động", None, "Không có dừng lỗ.")
    if kh.tp and co_sl:
        rr = (kh.tp - gm) / (gm - sl0)
        nguong = float(cfg.get("rr_toi_thieu", 1.5))
        # chỉ là tỷ lệ của kế hoạch: kỳ vọng còn phụ thuộc tỷ lệ thắng (1,5R thắng 30% vẫn kỳ vọng −0,25R)
        them("D4", f"Tỷ lệ lời/rủi ro theo kế hoạch ≥ {_s(nguong, 1)}", rr >= nguong - 1e-9,
             f"Mục tiêu lãi bằng {_s(rr)} lần mức lỗ chấp nhận. Đây là tỷ lệ của kế hoạch, chưa phải bằng chứng "
             "lợi nhuận kỳ vọng dương (còn phụ thuộc tỷ lệ thắng).")
    else:
        them("D4", "Tỷ lệ lời/rủi ro theo kế hoạch", None, "Không đặt chốt lời cố định (trailing hoặc để thị trường quyết định).")
    doi_xa = [s for s in sua if s.get("sl") is not None and s.get("sl_cu") is not None and s["sl"] < s["sl_cu"]
              and s.get("dang_lo")]
    them("D5", "Không dời dừng lỗ xa hơn khi đang lỗ", not doi_xa,
         "Giữ nguyên hoặc chỉ nâng dừng lỗ." if not doi_xa else
         f"Đã {len(doi_xa)} lần hạ dừng lỗ khi đang lỗ (gồng lỗ — hiệu ứng phân bổ).")
    non = kq.ly_do == "tay" and kq.r is not None and 0 < kq.r < float(cfg.get("chot_loi_non_r", 1.0)) \
        and kh.loai in ("oco", "chot_loi", "trailing_stop", "trailing_stop_limit") \
        and not (kh.tp and kq.gia_ban and kq.gia_ban >= kh.tp - 1e-9)   # đã hạ mục tiêu về giá bán: bán theo kế hoạch mới
    them("D6", "Giữ kế hoạch chốt lời", None if kq.ly_do != "tay" else not non,
         "Không bán tay." if kq.ly_do != "tay" else
         ("Bán tay khi lãi chưa tới 1R trong khi kế hoạch có mục tiêu xa hơn (chốt lời non so với kế hoạch của chính "
          "bạn). Nếu luận điểm đã đổi, nên sửa kế hoạch trước rồi mới bán." if non
          else "Bán tay phù hợp kế hoạch."))
    co = [t for t in tc if t["dat"] is not None]
    diem = round(100 * sum(1 for t in co if t["dat"]) / len(co)) if co else None
    return {"tieu_chi": tc, "diem": diem}
