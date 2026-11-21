"""
Máy khớp lệnh ảo (đặc tả mục 13).

Trả lời: "đặt lệnh này lúc đó thì khớp bao nhiêu, giá nào, khi nào" chỉ từ ảnh chụp sổ lệnh 3 bước giá.

Giả định:
  1. Lệnh ảo không tác động thị trường; các lệnh ảo không tác động lẫn nhau.
  2. Lệnh có hiệu lực từ ảnh chụp KẾ TIẾP sau lúc đặt (do_tre ảnh). Hủy cũng vậy.
  3. Chỉ thấy 3 bước giá mỗi phía.
  4. Mỗi lệnh chạy song song hai kịch bản: TT (thận trọng, số chính) và LQ (lạc quan, cận trên).

Máy là hàm thuần: cùng lệnh + cùng chuỗi ảnh chụp -> cùng kết quả (dùng để khôi phục lệnh và kiểm chứng K8).

Khối lượng bên kia chủ động đánh vào mức giá của lệnh chờ: nếu có luồng khớp lệnh SSI (nhãn B/S do sở gắn) phủ đủ
khoảng giữa hai ảnh chụp thì dùng thẳng nhãn đó; không có thì suy theo Lee & Ready (1991) từ giá khớp so với mid.
"""

import math
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.luat import hose as H
from src.phan_tich.thi_truong.chi_so import phien_vec

KET_THUC = ("KHOP_DU", "DA_HUY", "HUY_TU_DONG", "HET_HAN")
EPS = 1e-6


def _nan(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v


@dataclass
class Anh:
    """Một ảnh chụp sổ lệnh."""
    ts_ms: int
    phien: str
    b: tuple
    vb: tuple
    a: tuple
    va: tuple
    last: float
    total_vol: float
    total_val: float
    open_price: float
    cd: dict | None = None      # {("B"|"S", giá): KL} khớp lệnh SSI có nhãn trong khoảng (ảnh trước, ảnh này]

    @property
    def mid(self) -> float:
        if not math.isnan(self.b[0]) and not math.isnan(self.a[0]) and self.a[0] > self.b[0]:
            return (self.b[0] + self.a[0]) / 2
        return math.nan

    def gia_tham_chieu(self) -> float:
        """Mid nếu có, không thì giá khớp gần nhất."""
        m = self.mid
        return m if not math.isnan(m) else self.last

    def kl_tai(self, chieu_ben: str, gia: float) -> float | None:
        """Khối lượng đang chờ tại đúng mức giá `gia` của phía mua ('b') hoặc bán ('a'); None nếu không thấy."""
        P, V = (self.b, self.vb) if chieu_ben == "b" else (self.a, self.va)
        for p, v in zip(P, V):
            if not math.isnan(p) and abs(p - gia) < EPS:
                return 0.0 if math.isnan(v) else v
        return None


def anh_tu_df(df: pd.DataFrame, trade: pd.DataFrame | None = None) -> list[Anh]:
    """Chuyển các dòng quote (một mã, đã sắp theo thời gian) thành danh sách Anh.
    `trade`: khớp lệnh SSI của mã (ts_ms, price, qty, side) -> gắn vào ảnh đầu tiên có ts ≥ ts của lệnh khớp."""
    if df is None or df.empty:
        return []
    ph = phien_vec(df["ts_ms"].values)
    cols = {c: pd.to_numeric(df[c], errors="coerce").to_numpy(dtype=float)
            for c in ["bid_price1", "bid_price2", "bid_price3", "bid_vol1", "bid_vol2", "bid_vol3", "ask_price1",
                      "ask_price2", "ask_price3", "ask_vol1", "ask_vol2", "ask_vol3", "last_price", "total_vol",
                      "total_val", "open_price"]}
    out = []
    ts = df["ts_ms"].to_numpy(dtype=np.int64)
    for i in range(len(df)):
        out.append(Anh(int(ts[i]), ph[i],
                       (cols["bid_price1"][i], cols["bid_price2"][i], cols["bid_price3"][i]),
                       (cols["bid_vol1"][i], cols["bid_vol2"][i], cols["bid_vol3"][i]),
                       (cols["ask_price1"][i], cols["ask_price2"][i], cols["ask_price3"][i]),
                       (cols["ask_vol1"][i], cols["ask_vol2"][i], cols["ask_vol3"][i]),
                       cols["last_price"][i], cols["total_vol"][i], cols["total_val"][i], cols["open_price"][i]))
    if trade is not None and len(trade):
        t = trade[trade["side"].isin(["B", "S"]) & trade["price"].notna() & trade["qty"].notna()]
        vi = np.searchsorted(ts, t["ts_ms"].to_numpy(dtype=np.int64), side="left")
        for i, sd, g, q in zip(vi, t["side"], t["price"].astype(float), t["qty"].astype(float)):
            if 0 < i < len(out):
                d = out[i].cd if out[i].cd is not None else {}
                d[(sd, g)] = d.get((sd, g), 0.0) + q
                out[i].cd = d
    return out


def _v_chu_dong(A: Anh, P: Anh, dkl: float, p: float, L: float, mua: bool) -> float:
    """KL bên kia chủ động khớp tại giá L của lệnh chờ trong khoảng (P, A]."""
    if A.cd and dkl > 0:
        tong = sum(A.cd.values())
        if abs(tong - dkl) <= 0.1 * dkl:            # luồng SSI phủ đủ khoảng này: dùng nhãn thật của sở
            return A.cd.get(("S" if mua else "B", L), 0.0)
    if dkl > 0 and abs(A.last - L) < EPS:            # Lee & Ready trên dữ liệu gộp
        m = P.mid
        if math.isnan(m) or math.isnan(p):
            return dkl / 2
        if (mua and p < m - EPS) or (not mua and p > m + EPS):
            return dkl            # bên kia chủ động đánh vào mức giá của mình
        if abs(p - m) < EPS:
            return dkl / 2
    return 0.0


@dataclass
class Khop:
    ts_ms: int
    kl: int
    gia: float
    cach: str   # CHU_DONG | XUYEN_GIA | HANG_DOI | DINH_KY


@dataclass
class KichBan:
    ten: str                     # TT | LQ
    con_lai: int
    trang_thai: str = "CHO_HIEU_LUC"
    gia_cho: float | None = None  # giá LO đang chờ trong sổ
    Q: float = 0.0                # khối lượng đứng trước mình
    cho_dinh_ky: str | None = None
    khop: list = field(default_factory=list)
    ts_ket_thuc: int | None = None
    ly_do: str | None = None
    p_e: float | None = None
    co: list = field(default_factory=list)

    @property
    def kl_khop(self) -> int:
        return int(sum(k.kl for k in self.khop))

    @property
    def gia_tb(self) -> float | None:
        kl = self.kl_khop
        return sum(k.kl * k.gia for k in self.khop) / kl if kl else None

    @property
    def xong(self) -> bool:
        return self.trang_thai in KET_THUC


@dataclass
class LenhAo:
    symbol: str
    chieu: str
    kl: int
    loai: str
    gia: float | None
    ts_dat_ms: int
    tran: float | None = None
    san: float | None = None
    do_tre: int = 1
    id: int | None = None
    ts_hieu_luc_ms: int | None = None
    p_a: float | None = None
    so_anh_sau_dat: int = 0
    huy_yeu_cau_ms: int | None = None
    tt: KichBan | None = None
    lq: KichBan | None = None
    co: list = field(default_factory=list)

    def __post_init__(self):
        if self.tt is None:
            self.tt = KichBan("TT", self.kl)
        if self.lq is None:
            self.lq = KichBan("LQ", self.kl)

    @property
    def xong(self) -> bool:
        return self.tt.xong and self.lq.xong

    @property
    def trang_thai(self) -> str:
        return self.tt.trang_thai

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- các bước con
def _mua(lenh: LenhAo) -> bool:
    return lenh.chieu == H.MUA


def _an_so(lenh: LenhAo, kb: KichBan, A: Anh, gioi_han: float, cach: str = "CHU_DONG") -> float | None:
    """Ăn lần lượt các mức giá đối ứng tốt nhất đến khi đủ hoặc chạm giới hạn. Trả giá mức cuối đã ăn."""
    P, V = (A.a, A.va) if _mua(lenh) else (A.b, A.vb)
    gia_cuoi = None
    if kb.con_lai > 0 and not math.isnan(V[0]) and V[0] > 0 and not kb.khop:
        nguong = CH.tham_so("khop", "canh_bao_lenh_lon_pct") / 100
        if kb.con_lai > nguong * V[0] and "LENH_LON" not in lenh.co:
            lenh.co.append("LENH_LON")
    for p, v in zip(P, V):
        if math.isnan(p) or math.isnan(v) or v <= 0 or kb.con_lai <= 0:
            break
        if (_mua(lenh) and p > gioi_han + EPS) or (not _mua(lenh) and p < gioi_han - EPS):
            break
        lay = int(min(kb.con_lai, v))
        kb.khop.append(Khop(A.ts_ms, lay, float(p), cach))
        kb.con_lai -= lay
        gia_cuoi = float(p)
    return gia_cuoi


def _q_ban_dau(lenh: LenhAo, kb: KichBan, A: Anh, L: float) -> float:
    """Khối lượng đứng trước mình khi bắt đầu chờ ở giá L (mình đứng cuối hàng)."""
    P, V = (A.b, A.vb) if _mua(lenh) else (A.a, A.va)
    tot_hon = (lambda x, y: x > y + EPS) if _mua(lenh) else (lambda x, y: x < y - EPS)
    if math.isnan(P[0]) or tot_hon(L, P[0]):
        return 0.0
    co_muc = [(p, v) for p, v in zip(P, V) if not math.isnan(p)]
    for p, v in co_muc:
        if abs(p - L) < EPS:
            return 0.0 if math.isnan(v) else float(v)
    if tot_hon(co_muc[-1][0], L):   # L nằm ngoài các mức hiển thị
        if "Q_UOC_LUONG" not in kb.co:
            kb.co.append("Q_UOC_LUONG")
        v = co_muc[-1][1]
        return 0.0 if math.isnan(v) else float(v)
    return 0.0   # giữa hai mức hiển thị: không ai chờ ở L


def _bat_dau_cho(lenh: LenhAo, kb: KichBan, A: Anh, L: float) -> None:
    kb.gia_cho = L
    kb.Q = _q_ban_dau(lenh, kb, A, L)
    kb.trang_thai = "KHOP_MOT_PHAN" if kb.khop else "DANG_CHO"


def _ket_thuc(kb: KichBan, ts: int, trang_thai: str, ly_do: str, p_e: float) -> None:
    if kb.xong:
        return
    kb.trang_thai = "KHOP_DU" if kb.con_lai <= 0 else trang_thai
    kb.ts_ket_thuc = ts
    kb.ly_do = "khớp đủ" if kb.con_lai <= 0 else ly_do
    kb.p_e = p_e


def _sau_khop(lenh, kb, A) -> bool:
    if kb.con_lai <= 0:
        _ket_thuc(kb, A.ts_ms, "KHOP_DU", "khớp đủ", A.gia_tham_chieu())
        return True
    return False


def _vao_lien_tuc(lenh: LenhAo, kb: KichBan, A: Anh) -> None:
    """Lệnh vừa có hiệu lực trong phiên liên tục."""
    if lenh.loai == "MTL":
        gioi_han = (lenh.tran or math.inf) if _mua(lenh) else (lenh.san or 0)
        cuoi = _an_so(lenh, kb, A, gioi_han)
        if _sau_khop(lenh, kb, A):
            return
        if cuoi is None:
            _ket_thuc(kb, A.ts_ms, "HUY_TU_DONG", "MTL không có đối ứng", A.gia_tham_chieu())
            return
        _bat_dau_cho(lenh, kb, A, H.gia_mtl_con_lai(int(round(cuoi)), lenh.chieu, lenh.tran, lenh.san))
        return
    L = float(lenh.gia)
    doi = A.a[0] if _mua(lenh) else A.b[0]
    cham = not math.isnan(doi) and ((_mua(lenh) and L >= doi - EPS) or (not _mua(lenh) and L <= doi + EPS))
    if cham:
        _an_so(lenh, kb, A, L)
        if _sau_khop(lenh, kb, A):
            return
    _bat_dau_cho(lenh, kb, A, L)


def _giai_dinh_ky(lenh: LenhAo, kb: KichBan, A: Anh, P: float, ten: str) -> None:
    """Khớp định kỳ tại giá P. LO bằng đúng P: TT không khớp, LQ khớp."""
    if math.isnan(P) or kb.con_lai <= 0:
        return
    L = kb.gia_cho if kb.gia_cho is not None else (lenh.gia if lenh.loai == "LO" else None)
    if lenh.loai in ("ATO", "ATC") and kb.gia_cho is None:
        khop_duoc = True
    elif L is None:
        khop_duoc = False
    elif abs(L - P) < EPS:
        khop_duoc = kb.ten == "LQ"
    else:
        khop_duoc = (L > P) if _mua(lenh) else (L < P)
    if khop_duoc and A.total_vol and A.total_vol > 0:
        kb.khop.append(Khop(A.ts_ms, int(kb.con_lai), float(P), "DINH_KY"))
        kb.con_lai = 0


def _cap_nhat_cho(lenh: LenhAo, kb: KichBan, P: Anh, A: Anh) -> None:
    """Lệnh đang chờ ở giá L, phiên liên tục, có cặp ảnh (P trước, A nay)."""
    L = kb.gia_cho
    mua = _mua(lenh)
    doi = A.a[0] if mua else A.b[0]
    dkl = (A.total_vol - P.total_vol) if not (math.isnan(A.total_vol) or math.isnan(P.total_vol)) else 0.0
    dkl = dkl if dkl > 0 else 0.0
    p = (A.total_val - P.total_val) / dkl if dkl > 0 else math.nan
    # 1. đã có giao dịch ở giá tệ hơn giá mình -> mình (đứng tốt hơn) chắc chắn đã khớp hết
    if dkl > 0 and ((mua and (A.last < L - EPS or p < L - EPS)) or
                    (not mua and (A.last > L + EPS or p > L + EPS))):
        kb.khop.append(Khop(A.ts_ms, int(kb.con_lai), float(L), "XUYEN_GIA"))
        kb.con_lai = 0
        return
    # 2. bên kia đã xuống tới giá mình -> khớp như lệnh chủ động với các mức đang hiển thị
    if not math.isnan(doi) and ((mua and doi <= L + EPS) or (not mua and doi >= L - EPS)):
        _an_so(lenh, kb, A, L, "XUYEN_GIA")
        if kb.con_lai > 0:
            kb.Q = 0.0
        return
    # 3. hàng đợi tại đúng giá
    if A.ts_ms - P.ts_ms > CH.tham_so("khop", "khoang_trong_giay") * 1000:
        if "KHOANG_TRONG" not in lenh.co:
            lenh.co.append("KHOANG_TRONG")
        return
    V = _v_chu_dong(A, P, dkl, p, L, mua)
    tien = V
    if kb.ten == "LQ":
        ben = "b" if mua else "a"
        truoc, nay = P.kl_tai(ben, L), A.kl_tai(ben, L)
        if truoc is not None and nay is not None:
            tien += max(0.0, truoc - nay - V)
    if tien <= 0:
        return
    kb.Q -= tien
    if kb.Q < 0:
        lay = int(min(kb.con_lai, -kb.Q))
        if lay > 0:
            kb.khop.append(Khop(A.ts_ms, lay, float(L), "HANG_DOI"))
            kb.con_lai -= lay
        kb.Q = 0.0


# ---------------------------------------------------------------- vòng chính
def nhan_anh(lenh: LenhAo, A: Anh, P: Anh | None) -> None:
    """Cập nhật lệnh với ảnh chụp mới A (P là ảnh ngay trước A)."""
    if lenh.xong or A.ts_ms < lenh.ts_dat_ms or (lenh.do_tre > 0 and A.ts_ms <= lenh.ts_dat_ms):
        return
    # ---- chưa hiệu lực
    if lenh.ts_hieu_luc_ms is None:
        lenh.so_anh_sau_dat += 1
        if lenh.so_anh_sau_dat < max(lenh.do_tre, 1):
            return
        lenh.ts_hieu_luc_ms = A.ts_ms
        lenh.p_a = A.gia_tham_chieu()
        for kb in (lenh.tt, lenh.lq):
            if A.phien in H.PHIEN_DINH_KY:
                kb.cho_dinh_ky = A.phien
                kb.gia_cho = float(lenh.gia) if lenh.loai == "LO" else None
                kb.trang_thai = "DANG_CHO"
            elif A.phien in H.PHIEN_LIEN_TUC:
                _vao_lien_tuc(lenh, kb, A)
            elif A.phien == "NGHI_TRUA" and lenh.loai == "LO":
                _bat_dau_cho(lenh, kb, A, float(lenh.gia))
            else:
                _ket_thuc(kb, A.ts_ms, "HUY_TU_DONG", f"ngoài giờ nhận lệnh ({A.phien})", A.gia_tham_chieu())
        return
    # ---- đã hiệu lực
    for kb in (lenh.tt, lenh.lq):
        if kb.xong:
            continue
        # giải khớp định kỳ ATO khi sang phiên liên tục
        if kb.cho_dinh_ky == "ATO" and A.phien != "ATO":
            gia_mo = A.open_price if not math.isnan(A.open_price) else A.last
            _giai_dinh_ky(lenh, kb, A, gia_mo, "ATO")
            kb.cho_dinh_ky = None
            if _sau_khop(lenh, kb, A):
                continue
            if lenh.loai == "ATO":
                _ket_thuc(kb, A.ts_ms, "HUY_TU_DONG", "ATO còn dư bị hủy sau phiên mở cửa", A.gia_tham_chieu())
                continue
            _bat_dau_cho(lenh, kb, A, float(lenh.gia))
            continue
        # bước vào ATC: lệnh LO còn chờ tham gia khớp đóng cửa
        if A.phien == "ATC" and kb.cho_dinh_ky is None:
            kb.cho_dinh_ky = "ATC"
            continue
        # giải khớp định kỳ ATC khi hết 14:45
        if kb.cho_dinh_ky == "ATC" and A.phien not in ("ATC",):
            _giai_dinh_ky(lenh, kb, A, A.last, "ATC")
            kb.cho_dinh_ky = None
            if not _sau_khop(lenh, kb, A):
                _ket_thuc(kb, A.ts_ms, "HET_HAN", "hết hiệu lực sau ATC", A.last)
            continue
        if kb.cho_dinh_ky:
            continue
        if A.phien in H.PHIEN_LIEN_TUC and P is not None and kb.gia_cho is not None:
            _cap_nhat_cho(lenh, kb, P, A)
            _sau_khop(lenh, kb, A)
            if not kb.xong:
                kb.trang_thai = "KHOP_MOT_PHAN" if kb.khop else "DANG_CHO"
        elif A.phien == "SAU_GIO":
            _ket_thuc(kb, A.ts_ms, "HET_HAN", "hết giờ giao dịch", A.last)
    # hủy theo yêu cầu: có hiệu lực ở ảnh kế tiếp sau lúc yêu cầu (đã xử lý khớp ở ảnh này trước)
    if lenh.huy_yeu_cau_ms is not None and A.ts_ms > lenh.huy_yeu_cau_ms:
        for kb in (lenh.tt, lenh.lq):
            _ket_thuc(kb, A.ts_ms, "DA_HUY", "người dùng hủy", A.gia_tham_chieu())


def chay(lenh: LenhAo, ds_anh: list[Anh], den_ms: int | None = None) -> LenhAo:
    """Chạy lệnh qua chuỗi ảnh (chỉ những ảnh có ts <= den_ms nếu có)."""
    truoc = None
    for A in ds_anh:
        if den_ms is not None and A.ts_ms > den_ms:
            break
        if A.ts_ms > lenh.ts_dat_ms or (lenh.do_tre == 0 and A.ts_ms >= lenh.ts_dat_ms):
            nhan_anh(lenh, A, truoc)
        truoc = A
        if lenh.xong:
            break
    return lenh


def yeu_cau_huy(lenh: LenhAo, ts_ms: int) -> str | None:
    """Trả None nếu chấp nhận, hoặc câu lỗi."""
    ph = H.phien_luc(pd.Timestamp(ts_ms, unit="ms", tz="UTC").tz_convert(CH.VN_TZ).to_pydatetime())
    if not H.duoc_huy(ph):
        return "Lệnh trong ATO/ATC không hủy được."
    if lenh.xong:
        return "Lệnh đã kết thúc."
    lenh.huy_yeu_cau_ms = ts_ms
    return None


def dong_lenh(lenh: LenhAo, A: Anh | None, ly_do: str = "kết thúc buổi tập") -> None:
    """Đóng mọi phần còn mở (kết thúc buổi tập / hết dữ liệu)."""
    if A is None:
        return
    for kb in (lenh.tt, lenh.lq):
        _ket_thuc(kb, A.ts_ms, "DA_HUY", ly_do, A.gia_tham_chieu())


# ---------------------------------------------------------------- ước tính tức thời (cho phiếu kiểm tra)
def uoc_tinh_chu_dong(chieu: str, kl: int, loai: str, gia: float | None, A: Anh, tran=None, san=None) -> dict:
    """Ăn sổ lệnh hiện tại ngay (không độ trễ) để ước tính chi phí của lệnh chủ động."""
    lenh = LenhAo("", chieu, kl, loai, gia, A.ts_ms - 1, tran, san, do_tre=0)
    kb = lenh.tt
    if loai == "MTL":
        gioi_han = (tran or math.inf) if chieu == H.MUA else (san or 0)
    else:
        gioi_han = float(gia)
    _an_so(lenh, kb, A, gioi_han)
    mid = A.mid
    so_muc = len({k.gia for k in kb.khop})
    gia_tb = kb.gia_tb
    s = 1 if chieu == H.MUA else -1
    chi_phi_pct = s * (gia_tb - mid) / mid * 100 if gia_tb and not math.isnan(mid) else None
    sau_do = None
    if kb.con_lai > 0:
        if loai == "MTL":
            sau_do = (f"LO ở {H.gia_mtl_con_lai(int(kb.khop[-1].gia), chieu, tran, san):,.0f}" if kb.khop
                      else "bị hủy (không có đối ứng)")
        else:
            sau_do = f"chờ ở {gia:,.0f}"
    P, V = (A.a, A.va) if chieu == H.MUA else (A.b, A.vb)
    vuot_3 = kb.con_lai > 0 and loai == "MTL" and all(not math.isnan(p) for p in P)
    return {"kl_khop": kb.kl_khop, "gia_tb": gia_tb, "con_lai": kb.con_lai, "so_muc": so_muc,
            "chi_phi_pct": chi_phi_pct, "chi_phi_dong": (s * (gia_tb - mid) * kb.kl_khop) if chi_phi_pct is not None
            else None, "mid": mid, "sau_do": sau_do, "vuot_3_muc": vuot_3, "lenh_lon": "LENH_LON" in lenh.co}


def lenh_tu_dict(d: dict) -> LenhAo:
    """Dựng lại LenhAo từ to_dict() (dùng khi đọc nhật ký)."""
    d = dict(d)
    kbs = {}
    for ten in ("tt", "lq"):
        kb = dict(d.pop(ten))
        kb["khop"] = [Khop(**k) for k in kb.get("khop", [])]
        kbs[ten] = KichBan(**kb)
    return LenhAo(**d, **kbs)
