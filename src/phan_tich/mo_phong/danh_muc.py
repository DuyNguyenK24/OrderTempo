"""
Tài khoản ẢO của một lần mô phỏng: tiền mặt, sức mua, cổ phiếu, lãi/lỗ ảo.

Vốn ảo chỉ để ước lượng: không có tiền thật, không có lệnh thật. Mọi số được TÍNH LẠI từ các lệnh ảo
của lần mô phỏng (giống máy khớp), nên mở lại trang vẫn ra đúng số.

Quy tắc (theo HOSE, đơn giản hóa cho một phiên):
  - Mua khớp: trừ tiền = giá trị khớp + phí. Bán khớp: cộng tiền = giá trị khớp − phí − thuế bán.
  - Lệnh mua đang chờ: tạm giữ (khối lượng chưa khớp × giá đặt, MTL dùng giá trần) + phí.
  - Cổ phiếu mua trong phiên về tài khoản T+2 (13:00 phiên T+2) nên KHÔNG bán được trong cùng phiên;
    bán được cổ phiếu có sẵn từ đầu (tùy chọn "Danh mục ban đầu") và cổ phiếu mang sang từ phiên trước đã về.
  - Nhiều phiên nối tiếp ("Sang phiên kế tiếp"): `dau` mang tiền mặt và từng lô cổ phiếu (kèm giờ về tài khoản)
    sang phiên sau. Lãi/lỗ MỖI PHIÊN = tài sản cuối phiên − tài sản đầu phiên (tiền + cổ phiếu theo giá cuối phiên
    trước), nên cộng các phiên ra lãi/lỗ cả chuỗi.
  - L09: không đủ sức mua ảo. L10: bán vượt số cổ phiếu được phép bán. Cả hai chặn lệnh như luật sàn.
  - C05 / C06 (chỉ cảnh báo): dồn quá nhiều vốn vào MỘT lệnh mua (all-in) / bán hết vị thế trong MỘT lệnh.
    Nhà đầu tư chuyên nghiệp chia mua, chia bán 3–5 lần để giảm rủi ro chọn sai thời điểm và giảm chi phí khớp
    khi sổ lệnh mỏng. Ngưỡng ở thong_so.json > phan_bo.
"""

from dataclasses import dataclass, field

import pandas as pd

from src import cau_hinh as CH
from src.luat import hose as H


@dataclass
class ViTri:
    symbol: str
    co_san: int = 0          # có từ đầu lần mô phỏng (bán được)
    da_mua: int = 0          # mua trong phiên (chờ về T+2)
    da_ban: int = 0
    dang_ban: int = 0        # bán đang chờ khớp
    gia_von: float = 0.0     # giá vốn bình quân phần mua (đã gồm phí)
    gia_hien: float | None = None
    cho_ve: list = field(default_factory=list)    # [[ms về tài khoản, kl]] lô mang sang chưa về
    kl_von: int = 0          # số cổ phiếu đứng sau gia_von

    @property
    def tong(self) -> int:
        return self.co_san + sum(k for _, k in self.cho_ve) + self.da_mua - self.da_ban

    @property
    def ban_duoc(self) -> int:
        return max(0, self.co_san - self.da_ban - self.dang_ban)


@dataclass
class TaiKhoan:
    von: float
    tien: float
    tam_giu: float
    vi_tri: dict = field(default_factory=dict)
    phi: float = 0.0
    thue: float = 0.0
    gt_mua: float = 0.0
    gt_ban: float = 0.0
    gt_co_san_dau: float = 0.0

    @property
    def suc_mua(self) -> float:
        return max(0.0, self.tien - self.tam_giu)

    @property
    def gt_cp(self) -> float:
        return float(sum(v.tong * (v.gia_hien or 0) for v in self.vi_tri.values()))

    @property
    def tai_san(self) -> float:
        return self.tien + self.gt_cp

    @property
    def lai_lo(self) -> float:
        return self.tai_san - (self.von + self.gt_co_san_dau)

    @property
    def lai_lo_pct(self) -> float:
        co_so = self.von + self.gt_co_san_dau
        return 100 * self.lai_lo / co_so if co_so else 0.0

    def bang_vi_tri(self) -> pd.DataFrame:
        rows = []
        for v in self.vi_tri.values():
            if v.tong == 0 and v.da_mua == 0 and v.da_ban == 0:
                continue
            rows.append({"symbol": v.symbol, "co_san": v.co_san, "cho_ve": sum(k for _, k in v.cho_ve),
                         "da_mua": v.da_mua, "da_ban": v.da_ban,
                         "tong": v.tong, "ban_duoc": v.ban_duoc, "gia_von": v.gia_von or None,
                         "gia_hien": v.gia_hien, "gia_tri": v.tong * (v.gia_hien or 0)})
        return pd.DataFrame(rows)


def tinh(lenh: pd.DataFrame, von: float, phi_pct: float, co_cp_san: int = 0, gia_hien: dict | None = None,
         gia_tham_chieu: dict | None = None, ds_ma_co_san: list | None = None, dau: dict | None = None,
         bay_gio_ms: int | None = None) -> TaiKhoan:
    """`lenh`: các lệnh của lần mô phỏng (nk.ds_lenh(..., buoi_tap_id=...)). Dùng kịch bản khớp thận trọng (TT).
    `dau`: trạng thái mang sang từ phiên trước (xem dau_ke_tiep); `bay_gio_ms` để biết lô nào đã về tài khoản."""
    thue_pct = CH.luat()["thue_ban_pct"]
    gia_hien = gia_hien or {}
    gia_tc = gia_tham_chieu or {}
    tk = TaiKhoan(von=float(von), tien=float(von), tam_giu=0.0)
    if dau:
        tk.von, tk.tien, tk.gt_co_san_dau = float(dau["tien"]), float(dau["tien"]), float(dau.get("gt_dau", 0))
        co_cp_san = 0

    def vt(sym: str) -> ViTri:
        if sym not in tk.vi_tri:
            tk.vi_tri[sym] = ViTri(sym, co_san=int(co_cp_san or 0))
            if co_cp_san:
                tk.gt_co_san_dau += co_cp_san * float(gia_tc.get(sym) or gia_hien.get(sym) or 0)
        return tk.vi_tri[sym]

    for sym in ds_ma_co_san or []:
        vt(sym)
    for lo in (dau or {}).get("vi_tri", []):
        v = vt(lo["symbol"])
        kl = int(lo["kl"])
        if lo.get("gia_von"):
            v.gia_von = (v.gia_von * v.kl_von + float(lo["gia_von"]) * kl) / (v.kl_von + kl)
            v.kl_von += kl
        if lo.get("ve_ms") is None or (bay_gio_ms is not None and int(lo["ve_ms"]) <= bay_gio_ms):
            v.co_san += kl
        else:
            v.cho_ve.append([int(lo["ve_ms"]), kl])
    for _, r in (lenh if lenh is not None else pd.DataFrame()).iterrows():
        v = vt(r["symbol"])
        kl_khop = int(r.get("kl_khop_tt") or 0)
        gia_tb = float(r.get("gia_tb_tt") or 0) if kl_khop else 0.0
        phi_l = float(r.get("phi_pct") if pd.notna(r.get("phi_pct")) else phi_pct) / 100
        mo = pd.isna(r.get("ts_ket_thuc_ms"))
        con = int(r["kl"]) - kl_khop
        if r["chieu"] == H.MUA:
            gt = kl_khop * gia_tb
            tk.tien -= gt * (1 + phi_l)
            tk.phi += gt * phi_l
            tk.gt_mua += gt
            if kl_khop:
                v.gia_von = (v.gia_von * v.kl_von + gt * (1 + phi_l)) / (v.kl_von + kl_khop)
                v.kl_von += kl_khop
            v.da_mua += kl_khop
            if mo and con > 0:
                gia_giu = r.get("gia") if r["loai"] == "LO" and pd.notna(r.get("gia")) else None
                if gia_giu is None:
                    gia_giu = (r.get("p_d") or gia_tb or 0) * 1.07   # MTL: tạm giữ theo mức trần ước tính
                tk.tam_giu += con * float(gia_giu) * (1 + phi_l)
        else:
            gt = kl_khop * gia_tb
            tk.tien += gt * (1 - phi_l - thue_pct / 100)
            tk.phi += gt * phi_l
            tk.thue += gt * thue_pct / 100
            tk.gt_ban += gt
            v.da_ban += kl_khop
            v.kl_von = max(0, v.kl_von - kl_khop)
            if mo and con > 0:
                v.dang_ban += con
    for sym, v in tk.vi_tri.items():
        v.gia_hien = gia_hien.get(sym) or v.gia_hien or (gia_tc.get(sym))
    return tk


def dau_ke_tiep(tk: TaiKhoan, ve_ms_mua_hom_nay: int) -> dict:
    """Trạng thái mang sang phiên sau: tiền mặt (lệnh chờ đã hủy khi đóng phiên) và từng lô cổ phiếu.
    Lô mua hôm nay về tài khoản lúc `ve_ms_mua_hom_nay` (13:00 phiên T+2)."""
    lo = []
    for v in tk.vi_tri.values():
        con_san = v.co_san - v.da_ban
        if con_san > 0:
            lo.append({"symbol": v.symbol, "kl": con_san, "gia_von": v.gia_von or None, "ve_ms": None})
        lo += [{"symbol": v.symbol, "kl": k, "gia_von": v.gia_von or None, "ve_ms": ms} for ms, k in v.cho_ve]
        if v.da_mua:
            lo.append({"symbol": v.symbol, "kl": v.da_mua, "gia_von": v.gia_von or None, "ve_ms": ve_ms_mua_hom_nay})
    return {"tien": tk.tien, "gt_dau": tk.gt_cp, "vi_tri": lo}


def kiem_tra(yd: H.YDinh, tk: TaiKhoan, gia_uoc: float | None, phi_pct: float, tran: float | None = None) -> list:
    """Trả các lỗi chặn L09/L10 (dùng làm `canh_bao_them` của phiếu kiểm tra)."""
    out = []
    if not yd.kl or yd.kl <= 0:
        return out
    pb = CH.thong_so().get("phan_bo", {})
    tai_san = tk.tai_san or tk.von
    if yd.chieu == H.MUA:
        gia = yd.gia if yd.loai == "LO" and yd.gia else (tran or gia_uoc or 0)
        can = yd.kl * float(gia or 0) * (1 + phi_pct / 100)
        ty = 100 * yd.kl * float(gia_uoc or gia or 0) / tai_san if tai_san else 0
        if ty >= pb.get("canh_bao_mua_pct_tai_san", 50) and can <= tk.suc_mua + 1e-6:   # không đủ tiền: L09 đã chặn
            out.append(H.Loi("C05", f"Lệnh này dùng khoảng {ty:.0f}% tổng tài sản ảo trong MỘT lần mua (all-in). Nhà đầu tư "
                                    f"chuyên nghiệp thường chia mua {pb.get('so_lan_goi_y', '3–5')} lần.",
                             ["Chia nhỏ: đặt phần đầu 20–35% rồi chờ điều kiện tốt hơn cho các phần sau"]))
        if can > tk.suc_mua + 1e-6:
            kl_toi_da = int(tk.suc_mua / (float(gia or 1) * (1 + phi_pct / 100)) // 100 * 100) if gia else 0
            out.append(H.Loi("L09", f"Không đủ sức mua ảo: cần khoảng {can:,.0f} đ, sức mua còn "
                                    f"{tk.suc_mua:,.0f} đ.".replace(",", "."),
                             [f"Tối đa khoảng {kl_toi_da:,} cổ phiếu ở giá này".replace(",", ".")]))
    else:
        v = tk.vi_tri.get(yd.symbol)
        duoc = v.ban_duoc if v else 0
        gt = yd.kl * float(gia_uoc or yd.gia or 0)
        if v and v.tong > 0 and yd.kl <= duoc and 100 * yd.kl / v.tong >= pb.get("ban_het_pct_co_phieu", 90) \
                and tai_san and 100 * gt / tai_san >= pb.get("ban_het_toi_thieu_pct_tai_san", 15):
            out.append(H.Loi("C06", f"Lệnh này bán {100 * yd.kl / v.tong:.0f}% số cổ phiếu {yd.symbol} đang nắm trong MỘT lần. "
                                    f"Nhà đầu tư chuyên nghiệp thường chia bán {pb.get('so_lan_goi_y', '3–5')} lần.",
                             ["Bán từng phần để không bán hết ở một mức giá"]))
        if yd.kl > duoc:
            ly_do = ("Cổ phiếu mua trong phiên về tài khoản sau T+2 nên chưa bán được."
                     if v and v.da_mua else "Tài khoản ảo chưa có cổ phiếu này.")
            out.append(H.Loi("L10", f"Bán vượt số cổ phiếu được phép bán ({duoc:,}). {ly_do}".replace(",", "."),
                             ["Chọn 'Tiền + cổ phiếu sẵn có' khi mở sàn để tập bán"] if not duoc else
                             [f"Bán tối đa {duoc:,}".replace(",", ".")]))
    return out
