"""
Vòng đời lệnh ảo: nối máy khớp (khop) + chi phí (chi_phi) + dữ liệu (dong_ho) + nhật ký (nhat_ky).

Giao diện chỉ gọi các hàm ở đây, không gọi trực tiếp máy khớp.

Trạng thái lệnh luôn được TÍNH LẠI từ đầu trên dữ liệu đến thời điểm hiện tại (máy khớp là hàm thuần),
nên mở lại giao diện giữa ngày cho đúng kết quả như chưa từng tắt (đặc tả 17.4).
"""

import math
from dataclasses import replace
from datetime import date

from src import cau_hinh as CH
from src.luat import hose as H
from src.nhat_ky.store import NhatKy
from src.phan_tich.lenh import chi_phi as CP
from src.phan_tich.lenh import khop as K
from src.phan_tich.mo_phong.dong_ho import NguonNgay


def _goc(l: K.LenhAo) -> K.LenhAo:
    """Bản sạch của lệnh (chỉ thông số đặt + yêu cầu hủy) để tính lại từ đầu."""
    return K.LenhAo(l.symbol, l.chieu, l.kl, l.loai, l.gia, l.ts_dat_ms, l.tran, l.san, l.do_tre, l.id,
                    huy_yeu_cau_ms=l.huy_yeu_cau_ms)


def tinh_den(lenh: K.LenhAo, nguon: NguonNgay, den_ms: int) -> K.LenhAo:
    l = _goc(lenh)
    return K.chay(l, nguon.ds_anh(lenh.symbol, den_ms), den_ms)


def ket_qua_chi_phi(lenh: K.LenhAo, nguon: NguonNgay, p_d: float, phi_pct: float) -> dict:
    """Shortfall TT và LQ, VWAP khoảng/ngày, phần thị trường chung."""
    out = {}
    for kb in (lenh.tt, lenh.lq):
        out[kb.ten.lower()] = CP.shortfall(lenh.chieu, lenh.kl, [(k.kl, k.gia) for k in kb.khop], p_d,
                                           lenh.p_a, kb.p_e, phi_pct)
    ds = nguon.ds_anh(lenh.symbol, lenh.tt.ts_ket_thuc)
    dau = next((a for a in ds if a.ts_ms >= (lenh.ts_hieu_luc_ms or lenh.ts_dat_ms)), None)
    cuoi = ds[-1] if ds else None
    vk = CP.vwap_khoang(dau, cuoi)
    out["vwap_khoang"] = vk
    toan = nguon.ds_anh(lenh.symbol)
    if toan and toan[-1].total_vol:
        out["vwap_ngay"] = toan[-1].total_val / toan[-1].total_vol
    out["lech_vwap_pct"] = CP.lech_vwap(lenh.chieu, lenh.tt.gia_tb, vk)
    r = nguon.thay_doi_vn30_pct(lenh.ts_dat_ms, lenh.tt.ts_ket_thuc or lenh.ts_dat_ms)
    from src.phan_tich.thi_truong.boi_canh import beta_60p
    out["beta"] = beta_60p(lenh.symbol, nguon.ngay)          # None -> β mặc định (cấu hình)
    out["thi_truong"] = CP.phan_thi_truong(lenh.chieu, lenh.kl, p_d, r, out["beta"])
    return out


def dat_lenh(nk: NhatKy, nguon: NguonNgay, yd: H.YDinh, phieu: dict, bay_gio_ms: int, che_do: str,
             buoi_tap_id: int | None = None, phi_pct: float | None = None, do_tre: int | None = None) -> K.LenhAo:
    """Ghi phiếu + tạo lệnh ẢO. Không có đường nào gửi lệnh ra ngoài: chỉ ghi vào nhat_ky.sqlite."""
    tt = nguon.thong_tin_ma(yd.symbol)
    phieu_id = nk.luu_phieu(phieu, che_do, nguon.ngay.isoformat(), "DAT", buoi_tap_id)
    l = K.LenhAo(yd.symbol, yd.chieu, yd.kl, yd.loai, yd.gia, bay_gio_ms, tt.tran if tt else None,
                 tt.san if tt else None, CH.tham_so("khop", "do_tre_anh") if do_tre is None else int(do_tre))
    nk.tao_lenh(l, phieu_id, che_do, nguon.ngay.isoformat(), phieu.get("gia_quyet_dinh") or 0.0,
                nk.phi_pct() if phi_pct is None else phi_pct, buoi_tap_id)
    return l


def khong_dat(nk: NhatKy, nguon: NguonNgay, phieu: dict, che_do: str, buoi_tap_id: int | None = None) -> int:
    return nk.luu_phieu(phieu, che_do, nguon.ngay.isoformat(), "KHONG_DAT", buoi_tap_id)


def cap_nhat(nk: NhatKy, nguon: NguonNgay, che_do: str, den_ms: int, buoi_tap_id: int | None = None) -> list:
    """Tính lại mọi lệnh đang mở của (chế độ, ngày[, buổi]) đến den_ms. Trả các lệnh vừa kết thúc."""
    vua_xong = []
    for l in nk.lenh_mo(che_do, nguon.ngay.isoformat(), buoi_tap_id):
        moi = tinh_den(l, nguon, den_ms)
        moi.id = l.id
        if moi.xong:
            row = nk.conn.execute("SELECT p_d, phi_pct FROM lenh WHERE id=?", (l.id,)).fetchone()
            p_d = row[0] or moi.p_a
            nk.cap_nhat_lenh(moi, ket_qua_chi_phi(moi, nguon, p_d, row[1]))
            vua_xong.append(moi)
        else:
            nk.cap_nhat_lenh(moi)
    if vua_xong:
        nk.tinh_lai_vong()
    return vua_xong


def huy(nk: NhatKy, lenh_id: int, bay_gio_ms: int) -> str | None:
    for che_do in ("TRUC_TIEP", "PHAT_LAI", "CUOI_NGAY"):
        for l in nk.lenh_mo(che_do):
            if l.id == lenh_id:
                loi = K.yeu_cau_huy(l, bay_gio_ms)
                if loi is None:
                    nk.cap_nhat_lenh(l)
                return loi
    return "Không tìm thấy lệnh đang mở."


def dong_tat_ca(nk: NhatKy, nguon: NguonNgay, che_do: str, den_ms: int, ly_do: str,
                buoi_tap_id: int | None = None) -> list:
    """Đóng mọi lệnh còn mở tại den_ms (kết thúc buổi tập / hết ngày)."""
    xong = []
    for l in nk.lenh_mo(che_do, nguon.ngay.isoformat(), buoi_tap_id):
        moi = tinh_den(l, nguon, den_ms)
        moi.id = l.id
        if not moi.xong:
            ds = nguon.ds_anh(l.symbol, den_ms)
            K.dong_lenh(moi, ds[-1] if ds else None, ly_do)
        if moi.xong:
            row = nk.conn.execute("SELECT p_d, phi_pct FROM lenh WHERE id=?", (l.id,)).fetchone()
            nk.cap_nhat_lenh(moi, ket_qua_chi_phi(moi, nguon, row[0] or moi.p_a, row[1]))
            xong.append(moi)
    nk.tinh_lai_vong()
    return xong


def don_lenh_ngay_cu(nk: NhatKy, thu_muc=None) -> int:
    """Lệnh trực tiếp của ngày trước còn mở (ví dụ tắt máy giữa chừng): chạy hết ngày đó rồi đóng."""
    n = 0
    rows = nk.conn.execute("SELECT DISTINCT ngay_du_lieu FROM lenh WHERE che_do='TRUC_TIEP' AND "
                           "ts_ket_thuc_ms IS NULL").fetchall()
    hom_nay = date.today().isoformat()
    for (ngay,) in rows:
        if ngay >= hom_nay:
            continue
        try:
            ng = NguonNgay(date.fromisoformat(ngay), thu_muc)
        except FileNotFoundError:
            continue
        _, cuoi = ng.ts_dau_cuoi()
        n += len(dong_tat_ca(nk, ng, "TRUC_TIEP", cuoi or 0, "hết ngày giao dịch"))
        ng.dong()
    return n
