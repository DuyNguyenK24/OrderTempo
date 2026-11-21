"""
Vòng đời một lần mô phỏng trên sàn ảo: mở sàn, đóng sàn, và dọn các lần bị bỏ dở (đóng tab/trình duyệt).

  QUA_KHU   phát lại một ngày trong tập dữ liệu (che_do PHAT_LAI), đồng hồ sàn ảo tua được 1×/2×/3×/5×
  HIEN_TAI  giao dịch ảo trên dữ liệu trực tiếp hôm nay (che_do TRUC_TIEP), đồng hồ sàn ảo = giờ thật

Khi trang bị đóng giữa chừng, lần mô phỏng kết thúc tại giờ sàn ảo cuối cùng đã ghi (dong_ho_ms):
lệnh còn chờ bị hủy, kết quả được chấm như khi bấm "Kết thúc mô phỏng".
"""

import time as _time
from datetime import date, time
from pathlib import Path

from src import cau_hinh as CH
from src.phan_tich.lenh import lenh_ao as LA
from src.phan_tich.mo_phong.dong_ho import PHAT_LAI, TRUC_TIEP, NguonNgay, bay_gio_thuc
from src.phan_tich.mo_phong.dong_ho import ms_luc as DH_ms_luc

QUA_KHU, HIEN_TAI = "QUA_KHU", "HIEN_TAI"


def che_do_cua(kieu: str) -> str:
    return TRUC_TIEP if kieu == HIEN_TAI else PHAT_LAI


GIO_KET_PHIEN, GIO_MO_TRUC_TIEP, GIO_DONG_TRUC_TIEP = time(15, 0), time(9, 0), time(14, 45)


def cac_phien(thu_muc: Path | None = None) -> dict[date, str]:
    """Mọi phiên mở được sàn: 'NEO' (sổ lệnh 3 bước giá thật) hoặc 'SSI' (nến 1 phút, sổ lệnh ước tính)."""
    from src.du_lieu import phien_ssi as PS
    from src.du_lieu import reader as R
    out = {d: "SSI" for d in PS.cac_ngay(thu_muc)}
    # file bộ ghi thiếu đầu phiên (bộ ghi bật muộn) mà SSI có nến cả ngày: phát lại từ SSI cho đủ phiên sáng
    out.update({d: "NEO" for d in R.danh_sach_ngay(thu_muc) if not (d in out and R.dung_ssi_thay(d, thu_muc))})
    # phiên hôm nay chỉ thành "phiên đã qua" sau khi kết phiên (15:00), trước đó dữ liệu còn dở dang
    now = bay_gio_thuc()
    if now.time() < GIO_KET_PHIEN:
        out.pop(now.date(), None)
    return dict(sorted(out.items()))


_THIEU: dict = {}


def phien_thieu(ngay: date, thu_muc: Path | None = None) -> bool:
    """Phiên không có đủ dữ liệu từng giây của bộ ghi: không có file, bắt đầu sau 09:20, hoặc dừng trước 14:45."""
    import sqlite3
    from src.du_lieu import reader as R
    p = (thu_muc or CH.data_dir()) / f"{ngay.isoformat()}.sqlite"
    if not p.exists():
        return True
    k = (str(p), p.stat().st_mtime)
    if k not in _THIEU:
        try:
            c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
            try:        # dòng ghi sau cùng (theo rowid): rẻ, không quét bảng
                r = c.execute("SELECT ts_ms FROM quote WHERE src!='eod' ORDER BY rowid DESC LIMIT 1").fetchone()
            finally:
                c.close()
        except sqlite3.Error:
            r = None
        cuoi = DH_ms_luc(ngay, time(14, 45))
        _THIEU[k] = R.thieu_dau_phien(ngay, thu_muc) or not r or r[0] < cuoi
    return _THIEU[k]


def trong_gio_truc_tiep(now) -> bool:
    """Sàn ảo "thời điểm hiện tại" chỉ mở được trong ngày giao dịch, 09:00–14:45 (ATO đến hết ATC)."""
    return CH.la_ngay_giao_dich(now.date()) and GIO_MO_TRUC_TIEP <= now.time() < GIO_DONG_TRUC_TIEP


def phien_ke_tiep(ngay: date, thu_muc: Path | None = None) -> date | None:
    return next((d for d in cac_phien(thu_muc) if d > ngay), None)


def mo_san(nk, kieu: str, ngay: date, bat_dau_ms: int, von_ao: float, phi_pct: float, co_cp_san: int = 0,
           do_tre: int | None = None, kich_ban: str = "TT", nguong: tuple | None = None,
           chuoi_id: int | None = None, dau: dict | None = None) -> int:
    return nk.tao_buoi_tap(ngay.isoformat(), None, bat_dau_ms, kieu=kieu, che_do=che_do_cua(kieu), von_ao=von_ao,
                           phi_pct=phi_pct, co_cp_san=co_cp_san, do_tre=do_tre, kich_ban=kich_ban, nguong=nguong,
                           chuoi_id=chuoi_id, dau=dau)


def ket_thuc(nk, buoi_id: int, den_ms: int, ly_do: str = "người dùng kết thúc", nguon: NguonNgay | None = None,
             thu_muc: Path | None = None, toc_do_max: float | None = None, lenh_den_ms: int | None = None) -> int:
    """Ghi giờ đóng sàn `den_ms`, chấm điểm. Lệnh còn mở được khớp tiếp tới `lenh_den_ms` (mặc định: phiên quá khứ thì
    tới hết phiên như sàn thật — người dùng rời đi lệnh vẫn nằm trên sổ; trực tiếp thì tới `den_ms`), phần chưa khớp
    mới bị đóng. Trả số lệnh vừa đóng."""
    b = nk.buoi(buoi_id)
    if b is None or b.get("ket_thuc_ms"):
        return 0
    ngay = date.fromisoformat(b["ngay_du_lieu"])
    if lenh_den_ms is None:
        lenh_den_ms = DH_ms_luc(ngay, time(14, 46)) if b.get("kieu") == QUA_KHU else den_ms
    tu_mo = nguon is None
    n = 0
    try:
        if tu_mo:
            nguon = NguonNgay(ngay, thu_muc)
        n = len(LA.dong_tat_ca(nk, nguon, b["che_do"], int(max(den_ms, lenh_den_ms)),
                               f"hết phiên, chưa khớp ({ly_do})" if lenh_den_ms > den_ms else
                               f"kết thúc mô phỏng ({ly_do})", buoi_id))
    except FileNotFoundError:
        pass
    finally:
        if tu_mo and nguon is not None:
            nguon.dong()
    nk.ket_thuc_buoi_tap(buoi_id, int(den_ms), toc_do_max, ly_do)
    return n


def don_bo_do(nk, thu_muc: Path | None = None, tru: set | None = None) -> list[int]:
    """Kết thúc các lần mô phỏng còn mở mà trang đã đóng (không cập nhật đồng hồ quá N giây)."""
    cho = CH.tham_so("mo_phong", "ngung_ghi_dong_ho_giay")
    xong = []
    for _, r in nk.buoi_dang_mo().iterrows():
        bid = int(r["id"])
        if tru and bid in tru:
            continue
        if r.get("cap_nhat_thuc") and _time.time() - float(r["cap_nhat_thuc"]) < cho:
            continue
        den = int(r.get("dong_ho_ms") or r["bat_dau_ms"])
        ket_thuc(nk, bid, den, "đóng trang khi sàn đang mở", thu_muc=thu_muc)
        xong.append(bid)
    return xong
