"""
Đo chi phí thực hiện (đặc tả mục 14).

- Implementation shortfall (Perold 1988): chậm trễ + khớp lệnh + cơ hội + phí/thuế.
- So với VWAP khoảng (Berkowitz, Logue, Noser 1988), tính chính xác từ số lũy kế của sàn.
- Trọn vòng mua–bán: tách phần quyết định (không chấm) và phần thực hiện (được chấm).

Quy ước: số dương = tốn, âm = lợi. Tỷ lệ % tính trên X·P_d.
"""

from dataclasses import dataclass

from src import cau_hinh as CH
from src.luat import hose as H


def shortfall(chieu: str, X: int, khop: list, p_d: float, p_a: float | None, p_e: float | None,
              phi_pct: float | None = None, thue_pct: float | None = None) -> dict:
    """khop: danh sách (kl, gia). Trả 4 thành phần + tổng (đồng và %)."""
    s = 1 if chieu == H.MUA else -1
    phi_pct = CH.tham_so("chi_phi", "phi_mac_dinh_pct") if phi_pct is None else phi_pct
    thue_pct = CH.tham_so("chi_phi", "thue_ban_pct") if thue_pct is None else thue_pct
    x = sum(kl for kl, _ in khop)
    gt = sum(kl * g for kl, g in khop)
    p_a = p_d if p_a is None else p_a
    p_e = p_a if p_e is None else p_e
    cham_tre = s * x * (p_a - p_d)
    khop_lenh = s * sum(kl * (g - p_a) for kl, g in khop)
    co_hoi = s * (X - x) * (p_e - p_d)
    phi = gt * phi_pct / 100
    thue = gt * thue_pct / 100 if chieu == H.BAN else 0.0
    tong = cham_tre + khop_lenh + co_hoi + phi + thue
    co_so = X * p_d
    pct = (lambda v: v / co_so * 100) if co_so else (lambda v: None)
    return {"cham_tre": cham_tre, "khop_lenh": khop_lenh, "co_hoi": co_hoi, "phi": phi, "thue": thue,
            "tong": tong, "tong_pct": pct(tong), "cham_tre_pct": pct(cham_tre), "khop_lenh_pct": pct(khop_lenh),
            "co_hoi_pct": pct(co_hoi), "phi_thue_pct": pct(phi + thue), "kl_khop": x,
            "gia_tb": gt / x if x else None, "co_so": co_so,
            "kiem_tra": abs(tong - (s * (gt + (X - x) * p_e - X * p_d) + phi + thue)) < 1e-6}


def phan_thi_truong(chieu: str, X: int, p_d: float, r_vn30_pct: float | None, beta: float | None = None) -> float | None:
    """Phần do thị trường chung: s·X·P_d·β·r (dòng tham khảo, không trừ vào tổng)."""
    if r_vn30_pct is None:
        return None
    b = CH.tham_so("chi_phi", "beta") if beta is None else beta
    s = 1 if chieu == H.MUA else -1
    return s * X * p_d * b * r_vn30_pct / 100


def vwap_khoang(anh_dau, anh_cuoi) -> float | None:
    """(GT₂ − GT₁) / (KL₂ − KL₁) từ hai ảnh biên. None nếu không có khớp."""
    if anh_dau is None or anh_cuoi is None:
        return None
    dkl = anh_cuoi.total_vol - anh_dau.total_vol
    if not dkl or dkl <= 0:
        return None
    return (anh_cuoi.total_val - anh_dau.total_val) / dkl


def lech_vwap(chieu: str, gia_tb: float | None, vwap: float | None) -> float | None:
    if not gia_tb or not vwap:
        return None
    s = 1 if chieu == H.MUA else -1
    return s * (gia_tb - vwap) / vwap * 100


# ---------------------------------------------------------------- trọn vòng
@dataclass
class PhanLo:
    lenh_id: int
    ngay: str
    ts_ms: int
    kl: int
    gia: float
    p_d: float
    phi_moi_cp: float
    ts_ban_duoc_ms: int | None = None


def ghep_vong(mua: list[PhanLo], ban: list[PhanLo]) -> list[dict]:
    """Ghép FIFO: mỗi lô bán ghép với lô mua sớm nhất đã 'về' (T+2) trước lúc bán.

    Kết quả mỗi vòng: quyết định − thực hiện − phí thuế = lãi/lỗ thật của vòng.
    """
    hang = [dict(vars(m)) for m in sorted(mua, key=lambda m: m.ts_ms)]
    out = []
    for b in sorted(ban, key=lambda b: b.ts_ms):
        con = b.kl
        for m in hang:
            if con <= 0:
                break
            if m["kl"] <= 0 or (m["ts_ban_duoc_ms"] and b.ts_ms < m["ts_ban_duoc_ms"]) or m["ts_ms"] >= b.ts_ms:
                continue
            q = min(con, m["kl"])
            quyet_dinh = q * (b.p_d - m["p_d"])
            thuc_hien = q * ((m["gia"] - m["p_d"]) + (b.p_d - b.gia))
            phi_thue = q * (m["phi_moi_cp"] + b.phi_moi_cp)
            ket_qua = q * (b.gia - m["gia"]) - phi_thue
            out.append({"lenh_mua_id": m["lenh_id"], "lenh_ban_id": b.lenh_id, "kl": q,
                        "gia_mua": m["gia"], "gia_ban": b.gia, "phan_quyet_dinh": quyet_dinh,
                        "phan_thuc_hien": thuc_hien, "phi_thue": phi_thue, "ket_qua": ket_qua,
                        "kiem_tra": abs(ket_qua - (quyet_dinh - thuc_hien - phi_thue)) < 1e-6})
            m["kl"] -= q
            con -= q
    return out
