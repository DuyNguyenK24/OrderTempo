"""
Bộ luật giao dịch cổ phiếu HOSE cho lệnh ảo (đặc tả mục 9).

Luật đọc từ config/luat_hose.json. Mọi lệnh ảo phải qua kiem_tra_lenh() trước khi được đặt.
Mã lỗi L01–L08 chặn lệnh; C01–C02 chỉ cảnh báo.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from src import cau_hinh as CH

MUA, BAN = "MUA", "BAN"
LOAI_LENH = ("LO", "MTL", "ATO", "ATC")
PHIEN_LIEN_TUC = ("LT_SANG", "LT_CHIEU")
PHIEN_DINH_KY = ("ATO", "ATC")


@dataclass(frozen=True)
class YDinh:
    """Ý định lệnh người dùng nhập (chưa đặt)."""
    symbol: str
    chieu: str        # MUA | BAN
    kl: int
    loai: str         # LO | MTL | ATO | ATC
    gia: int | None = None   # chỉ với LO


@dataclass(frozen=True)
class ThongTinMa:
    symbol: str
    tham_chieu: int | None
    tran: int | None
    san: int | None
    stock_type: str | None = "ST"
    trading_status: str | None = None


@dataclass(frozen=True)
class Loi:
    ma: str
    thong_diep: str
    goi_y: list = field(default_factory=list)

    @property
    def chan(self) -> bool:
        return self.ma.startswith("L")


def _t(s: str) -> time:
    return time(23, 59, 59, 999999) if s == "24:00" else time.fromisoformat(s)


def cac_phien() -> list[dict]:
    return CH.luat()["phien"]


def phien_luc(t: datetime | time) -> str:
    """Mã phiên tại thời điểm t (giờ Việt Nam)."""
    tt = t.astimezone(CH.VN_TZ).time() if isinstance(t, datetime) else t
    for p in cac_phien():
        if _t(p["tu"]) <= tt < _t(p["den"]):
            return p["ma"]
    return "SAU_GIO"


def ten_phien(ma: str) -> str:
    ten = {"TRUOC_GIO": "Trước giờ giao dịch", "ATO": "ATO (mở cửa)", "LT_SANG": "Liên tục sáng",
           "NGHI_TRUA": "Nghỉ trưa", "LT_CHIEU": "Liên tục chiều", "ATC": "ATC (đóng cửa)",
           "SAU_GIO": "Sau giờ khớp lệnh"}
    return ten.get(ma, ma)


def _phien(ma: str) -> dict:
    return next(p for p in cac_phien() if p["ma"] == ma)


def gio_ket_thuc_phien(ma: str) -> time:
    return _t(_phien(ma)["den"])


def loai_lenh_hop_le(phien: str) -> list[str]:
    return list(_phien(phien)["lenh"])


def duoc_huy(phien: str) -> bool:
    return bool(_phien(phien)["huy"])


def tran_san_tu_tc(tc: float) -> tuple[int, int]:
    """Trần/sàn HOSE từ giá tham chiếu: ±biên độ (7%), trần làm tròn xuống, sàn làm tròn lên theo bước giá.
    Chỉ dùng khi chưa có trần/sàn chính thức của sàn (trước phiên, masterdata chưa công bố)."""
    import math
    bd = CH.luat().get("bien_do_pct", 7) / 100
    tran, san = tc * (1 + bd), tc * (1 - bd)
    bt, bs = buoc_gia(tran), buoc_gia(san)
    return int(math.floor(tran / bt + 1e-9) * bt), int(math.ceil(san / bs - 1e-9) * bs)


def buoc_gia(gia: float | None) -> int:
    if gia is None:
        return 10
    for b in CH.luat()["buoc_gia"]:
        if b["duoi"] is None or gia < b["duoi"]:
            return b["buoc"]
    return 100


def dung_buoc_gia(gia: int) -> bool:
    return gia % buoc_gia(gia) == 0


def gia_hop_le_gan_nhat(gia: int) -> tuple[int, int]:
    """(giá hợp lệ thấp hơn gần nhất, giá hợp lệ cao hơn gần nhất)."""
    b = buoc_gia(gia)
    thap = gia - gia % b
    cao = thap if thap == gia else thap + b
    if not dung_buoc_gia(cao):  # vượt ngưỡng đổi bước giá
        cao = cao + buoc_gia(cao) - cao % buoc_gia(cao)
    return thap, cao


def them_buoc(gia: int, so_buoc: int) -> int:
    """Dịch giá đi so_buoc bước giá (âm = xuống), tôn trọng chỗ đổi bước giá."""
    g = gia
    for _ in range(abs(so_buoc)):
        if so_buoc > 0:
            g = g + buoc_gia(g)
        else:
            g = g - buoc_gia(g - 1)
    return g


def gia_mtl_con_lai(gia_khop_cuoi: int, chieu: str, tran: int | None, san: int | None) -> int:
    """Phần còn lại của MTL thành LO ở giá khớp cuối ±1 bước giá, không vượt trần/sàn."""
    if chieu == MUA:
        g = them_buoc(gia_khop_cuoi, 1)
        return min(g, tran) if tran else g
    g = them_buoc(gia_khop_cuoi, -1)
    return max(g, san) if san else g


def phi_thue(gia_tri: float, chieu: str, ty_le_phi_pct: float) -> tuple[float, float]:
    phi = gia_tri * ty_le_phi_pct / 100
    thue = gia_tri * CH.luat()["thue_ban_pct"] / 100 if chieu == BAN else 0.0
    return phi, thue


# ---------------------------------------------------------------- T+2
def ngay_giao_dich_tiep(d: date, so_ngay: int) -> date:
    x = d
    while so_ngay > 0:
        x += timedelta(days=1)
        if CH.la_ngay_giao_dich(x):
            so_ngay -= 1
    return x


def thoi_diem_ban_duoc(ngay_mua: date) -> datetime:
    l = CH.luat()
    d = ngay_giao_dich_tiep(ngay_mua, l["t_cong"])
    return datetime.combine(d, time.fromisoformat(l["gio_co_phieu_ve"]), CH.VN_TZ)


# ---------------------------------------------------------------- kiểm tra lệnh
def _fmt(x: int) -> str:
    return f"{x:,.0f}".replace(",", ".")


def kiem_tra_lenh(yd: YDinh, ma: ThongTinMa | None, phien: str) -> list[Loi]:
    """Trả danh sách lỗi (L..) và cảnh báo (C..). Rỗng = hợp lệ, không cảnh báo."""
    l = CH.luat()
    out: list[Loi] = []
    if ma is None or (ma.stock_type and ma.stock_type.upper() != "ST") or (
            ma.trading_status and ma.trading_status.upper() in ("SUSPENDED", "HALT", "DELISTED")):
        return [Loi("L08", "Mã này không phải cổ phiếu HOSE đang giao dịch hôm nay.")]
    hop_le = loai_lenh_hop_le(phien)
    if not hop_le:
        if phien == "NGHI_TRUA":
            msg = "Đang nghỉ trưa, sàn không nhận lệnh đến 13:00."
        elif phien == "TRUOC_GIO":
            msg = "Chưa đến giờ giao dịch (09:00)."
        else:
            msg = "Đã hết giờ khớp lệnh hôm nay."
        out.append(Loi("L01", msg))
        return out
    if yd.loai not in hop_le:
        out.append(Loi("L02", f"Lệnh {yd.loai} không dùng được trong phiên {ten_phien(phien)}. "
                              f"Phiên này nhận: {', '.join(hop_le)}.", hop_le))
    if yd.kl is None or yd.kl <= 0:
        out.append(Loi("L07", "Nhập khối lượng lớn hơn 0."))
    else:
        if yd.kl % l["lo"] != 0:
            out.append(Loi("L05", f"Khối lượng phải là bội số của {l['lo']} (lô lẻ không mô phỏng).",
                           [yd.kl - yd.kl % l['lo'] or l['lo']]))
        if yd.kl > l["kl_toi_da"]:
            out.append(Loi("L06", f"Tối đa {_fmt(l['kl_toi_da'])} cổ phiếu một lệnh. Hãy chia nhỏ."))
    if yd.loai == "LO":
        if yd.gia is None or yd.gia <= 0:
            out.append(Loi("L07", "Nhập giá cho lệnh LO."))
        else:
            if not dung_buoc_gia(yd.gia):
                a, b = gia_hop_le_gan_nhat(yd.gia)
                out.append(Loi("L03", f"Giá {_fmt(yd.gia)} không hợp lệ: bước giá là {buoc_gia(yd.gia)} đồng. "
                                      f"Gần nhất: {_fmt(a)} hoặc {_fmt(b)}.", [a, b]))
            if ma.tran and yd.gia > ma.tran:
                out.append(Loi("L04", f"Giá vượt trần {_fmt(ma.tran)}.", [ma.tran]))
            if ma.san and yd.gia < ma.san:
                out.append(Loi("L04", f"Giá thấp hơn sàn {_fmt(ma.san)}.", [ma.san]))
    if phien in PHIEN_DINH_KY and not any(x.chan for x in out):
        out.append(Loi("C02", "Lệnh trong ATO/ATC không hủy được."))
    return out


def chan(loi: list[Loi]) -> bool:
    return any(x.chan for x in loi)
