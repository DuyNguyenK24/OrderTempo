"""
TẢI / CẬP NHẬT LỊCH SỬ THỊ TRƯỜNG TỪ SSI (chỉ đọc dữ liệu, không giao dịch).

Chuẩn bị: thêm SSI_API_KEY và SSI_API_SECRET vào .env (KHÔNG cần Private Key).

    py cong_cu/tai_lich_su.py                 lần đầu: tải 1 năm (khoảng 5–8 phút); các lần sau: chỉ phần còn thiếu
    py cong_cu/tai_lich_su.py --chi nen_phut  chỉ cập nhật một loại (nen_phut, nen_ngay, ngay_ma, ngay_chi_so, tran_san, su_kien)
    py cong_cu/tai_lich_su.py --xem           xem độ phủ dữ liệu đã có, không gọi API
    py cong_cu/tai_lich_su.py --hom-nay       chỉ lấy nến 1 phút hôm nay (giao diện tự gọi vài phút một lần trong phiên)
    py cong_cu/tai_lich_su.py --ma BID        nến ngày + nến 1 phút 30 ngày của một mã (giao diện tự gọi khi mở mã thiếu lịch sử)

Bộ thu thập (thu_thap.py) tự gọi bước này sau khi dừng lúc 15:05, nên không cần chạy tay mỗi ngày.
Kết quả: data/ssi_lich_su.sqlite
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))  # chạy được bằng: py cong_cu/<tên>.py

import argparse
import asyncio
import sys
import time

import httpx

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS
from src.ket_noi.neo.logs import setup_logging
from src.ket_noi.ssi.config import load_ssi_settings
from src.ket_noi.ssi.rest import SSIClient, SSIError
from src.thu_thap import khoa as K
from src.thu_thap.tai_lich_su import cap_nhat, cuoi_ngay_hom_nay, dam_bao_vn30, phien_da_xong, tai_ma


def xem() -> None:
    d = LS.do_phu()
    if not len(d):
        print("Chưa có dữ liệu lịch sử SSI. Chạy: py cong_cu/tai_lich_su.py")
        return
    print(f"Tệp: {LS.duong_dan()}")
    for _, r in d.iterrows():
        print(f"  {r['bang']:12s} {int(r['so_khoa']):4d} khóa · {r['tu_ngay']} → {r['den_ngay']} · cập nhật {r['cap_nhat']}")


async def chay(chi: set | None, hom_nay: bool = False, ma: list[str] | None = None, cuoi_ngay: bool = False,
               ro_vn30: bool = False) -> int:
    s = load_ssi_settings()
    if not s.co_khoa:
        print("Thiếu SSI_API_KEY hoặc SSI_API_SECRET trong .env — bỏ qua lịch sử SSI.")
        return 2
    # khóa riêng: lấy nhanh hôm nay / một mã theo yêu cầu không chờ lần bù lịch sử
    khoa = f"ssi_ma_{'_'.join(ma)}" if ma else "ssi_cuoi_ngay" if cuoi_ngay else "ssi_hom_nay" if hom_nay \
        else "ssi_ro_vn30" if ro_vn30 else "tai_lich_su"
    if K.dang_chay(CH.data_dir(), khoa, giay=300):
        print("Đang có một lần tải SSI khác chạy (có thể do giao diện tự khởi động). Bỏ qua.")
        return 0
    K.danh_dau(CH.data_dir(), khoa)

    def in_ra(dong: str) -> None:      # mỗi dòng tiến độ cũng là một nhịp tim
        print(dong, flush=True)
        K.danh_dau(CH.data_dir(), khoa)

    kho = LS.KhoLichSu()
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=60) as http:
            client = SSIClient(s, http)
            await client.dang_nhap()
            try:
                ro = await dam_bao_vn30(client, kho, in_ra, lam_moi=ro_vn30)
            except SSIError as e:
                ro = []
                print(f"Rổ VN30: lỗi {e}")
            if ro_vn30:
                print(f"Rổ VN30: {len(ro)} mã")
                return 0 if ro else 1
            kq = (await tai_ma(client, kho, ma, in_ra=in_ra) if ma else
                  await cuoi_ngay_hom_nay(client, kho, phien_da_xong(), in_ra=in_ra) if cuoi_ngay else
                  await cap_nhat(client, kho, chi=chi, in_ra=in_ra, chi_hom_nay=hom_nay))
    except SSIError as e:
        print(f"Lỗi SSI: {e}")
        return 1
    finally:
        kho.dong()
        K.bo(CH.data_dir(), khoa)
    print(f"Xong sau {time.monotonic() - t0:.0f} giây, {kq.so_request} lần gọi API.")
    for k, v in kq.so_dong.items():
        print(f"  {k}: {v:,} dòng mới/cập nhật".replace(",", "."))
    if kq.loi:
        print(f"Có {len(kq.loi)} lỗi (dữ liệu khác vẫn được lưu):")
        for x in kq.loi[:20]:
            print("  -", x)
    if not hom_nay and not ma and not cuoi_ngay:
        _ghi_lai_bao_cao()
    if not ma:
        _dung_truoc_phien_moi()
    return 0 if not kq.loi else 3


def _dung_truoc_phien_moi() -> None:
    """Phiên mới nhất trong lịch sử SSI mà bộ ghi không ghi (máy tắt cả phiên): dựng sẵn bảng giá toàn sàn từ nến 1 phút
    (sổ lệnh ước tính) để trang chủ mở ngay, không phải chờ dựng."""
    from src.du_lieu import phien_ssi as PS
    from src.du_lieu import reader as R
    moi = LS.ngay_moi_nhat()
    if moi is None or moi in R.danh_sach_ngay():
        return
    try:
        PS.dam_bao(moi, tat_ca=True)
        print(f"  Dựng sẵn bảng giá phiên {moi:%d/%m/%Y} từ nến 1 phút.")
    except Exception as e:  # noqa: BLE001
        print(f"  Chưa dựng được bảng giá phiên {moi:%d/%m/%Y}: {e}")


def _ghi_lai_bao_cao(so_ngay: int = 7) -> None:
    """Có tổng hợp SSI rồi thì ghi lại báo cáo chất lượng các ngày NEO gần đây để thêm mục đối chiếu chéo NEO ↔ SSI."""
    from src.du_lieu.quality import write_report
    for p in sorted(CH.data_dir().glob("20??-??-??.sqlite"))[-so_ngay:]:
        if len(LS.ngay_ma(tu=p.stem, den=p.stem)):
            try:
                from src.thu_thap.thu_ssi import sua_file_ngay
                viec = sua_file_ngay(p)          # file do bộ ghi SSI ghi: bổ sung tham chiếu, tính lại chỉ số
                if viec:
                    print(f"  Sửa dữ liệu {p.stem}: {viec}")
                    import subprocess
                    import sys
                    subprocess.run([sys.executable, str(CH.ROOT / "cong_cu" / "phan_tich.py"), "--cuoi-ngay", p.stem],
                                   cwd=CH.ROOT)            # tổng hợp lại ngày đó với dữ liệu đã sửa
            except Exception as e:  # noqa: BLE001
                print(f"  Không sửa được dữ liệu {p.stem}: {e}")
            try:
                out, m = write_report(p, CH.ROOT / "bao_cao_chat_luong")
                if "ssi_kl_khop_pct" in m:
                    print(f"  Đối chiếu NEO ↔ SSI {p.stem}: {m['ssi_kl_khop_pct']}% mã khớp đúng tổng khối lượng ({out.name})")
            except Exception as e:  # noqa: BLE001
                print(f"  Không ghi lại được báo cáo {p.stem}: {e}")


def main() -> int:
    p = argparse.ArgumentParser(description="Tải lịch sử thị trường từ SSI (chỉ đọc)")
    p.add_argument("--chi", nargs="+", choices=list(LS.COT) , help="Chỉ cập nhật các loại này")
    p.add_argument("--xem", action="store_true", help="Xem độ phủ dữ liệu đã có")
    p.add_argument("--hom-nay", action="store_true", help="Chỉ lấy nến 1 phút hôm nay")
    p.add_argument("--cuoi-ngay", action="store_true",
                   help="Chỉ lấy tổng hợp ngày hôm nay của toàn sàn và chỉ số (khối ngoại, tự doanh) — vài lần gọi")
    p.add_argument("--ro-vn30", action="store_true", help="Chỉ lấy rổ VN30 từ SSI (1 lần gọi; giao diện tự gọi khi thiếu)")
    p.add_argument("--ma", nargs="+", help="Chỉ tải nến ngày + nến 1 phút 30 ngày của các mã này (giao diện tự gọi)")
    a = p.parse_args()
    setup_logging(CH.log_dir(), "tai_lich_su")
    if a.xem:
        xem()
        return 0
    ma = [m.strip().upper() for m in a.ma if m.strip().isalnum()] if a.ma else None
    return asyncio.run(chay(set(a.chi) if a.chi else None, a.hom_nay, ma, a.cuoi_ngay, a.ro_vn30))


if __name__ == "__main__":
    sys.exit(main())
