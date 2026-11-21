"""
PHÂN TÍCH NGOẠI TUYẾN (không gọi NEO API, không cần tài khoản).

    py cong_cu/phan_tich.py --cuoi-ngay                tổng hợp ngày mới nhất (bộ thu thập tự gọi lúc 15:05)
    py cong_cu/phan_tich.py --cuoi-ngay 2026-11-03     tổng hợp một ngày cụ thể
    py cong_cu/phan_tich.py --cap-nhat                 tổng hợp mọi ngày chưa có
    py cong_cu/phan_tich.py --xay-lai                  xóa và xây lại data/tong_hop.sqlite từ các file ngày
    py cong_cu/phan_tich.py --huan-luyen               huấn luyện + đánh giá ngoài mẫu các mô hình B2, C1, C2
    py cong_cu/phan_tich.py --kiem-chung               chạy K1–K12 và kiểm định phiếu -> bao_cao_kiem_chung/
    py cong_cu/phan_tich.py --ep 2026-11-03 DAT "lý do"   ép kết luận chất lượng của một phiên
    py cong_cu/phan_tich.py --tao-du-lieu-mau 10       sinh 10 ngày DỮ LIỆU GIẢ LẬP vào data_mau/ (để thử giao diện),
                                               kèm 1 năm lịch sử giả lập dạng SSI (khoảng 1 phút)
    py cong_cu/phan_tich.py --tao-lich-su-mau          chỉ sinh lịch sử giả lập cho data_mau/ đã có (bản cũ chưa có lịch sử)

Thêm --thu-muc data_mau để làm việc với thư mục dữ liệu khác (mặc định data/ hoặc NEO_DATA_DIR).
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))  # chạy được bằng: py cong_cu/<tên>.py

import argparse
import logging
import os
import sys
from datetime import date
from pathlib import Path


def main() -> None:
    p = argparse.ArgumentParser(description="Phân tích dữ liệu đã thu (ngoại tuyến)")
    p.add_argument("--thu-muc", help="Thư mục dữ liệu (mặc định data/)")
    p.add_argument("--cuoi-ngay", nargs="?", const="moi_nhat", metavar="YYYY-MM-DD")
    p.add_argument("--cap-nhat", action="store_true")
    p.add_argument("--xay-lai", action="store_true")
    p.add_argument("--huan-luyen", action="store_true")
    p.add_argument("--kiem-chung", action="store_true")
    p.add_argument("--ep", nargs=3, metavar=("NGAY", "DAT|CAN_XEM_LAI", "LY_DO"))
    p.add_argument("--tao-du-lieu-mau", type=int, metavar="SO_NGAY")
    p.add_argument("--tao-lich-su-mau", action="store_true", help="Chỉ sinh lịch sử giả lập dạng SSI cho data_mau/ đã có")
    a = p.parse_args()
    if a.tao_du_lieu_mau or a.tao_lich_su_mau:
        a.thu_muc = a.thu_muc or "data_mau"
    if a.thu_muc:
        os.environ["NEO_DATA_DIR"] = a.thu_muc

    from src import cau_hinh as CH
    from src.ket_noi.neo.logs import setup_logging
    from src.phan_tich.thi_truong import tong_hop as T

    setup_logging(CH.log_dir(), "phan_tich")
    log = logging.getLogger("neo.phan_tich")
    thu_muc = CH.data_dir()
    if thu_muc.resolve() == (CH.ROOT / "data").resolve() and a.tao_du_lieu_mau:
        sys.exit("Không sinh dữ liệu giả lập vào data/ (thư mục dữ liệu thật).")
    print(f"Thư mục dữ liệu: {thu_muc}")

    if a.tao_du_lieu_mau:
        from src.du_lieu.gia_lap import sinh
        print(f"Sinh {a.tao_du_lieu_mau} ngày dữ liệu GIẢ LẬP (mỗi ngày khoảng 30 giây)...")
        sinh(thu_muc, so_ngay=a.tao_du_lieu_mau)
        from src.du_lieu.gia_lap_lich_su import sinh_lich_su
        print("Sinh 1 năm lịch sử GIẢ LẬP dạng SSI (nến phút, tổng hợp ngày)...")
        sinh_lich_su(thu_muc)
        a.xay_lai, a.huan_luyen = True, True

    if a.tao_lich_su_mau:
        from src.du_lieu.gia_lap_lich_su import sinh_lich_su
        print("Sinh 1 năm lịch sử GIẢ LẬP dạng SSI (khoảng 1 phút)...")
        print(f"Xong: {sinh_lich_su(thu_muc)}")
        return

    if a.ep:
        T.ep_trang_thai(date.fromisoformat(a.ep[0]), a.ep[1], a.ep[2])
        print("Đã ép trạng thái.")
        return

    if a.xay_lai or a.cap_nhat:
        print("Tổng hợp các ngày...")
        kq = T.cap_nhat_tat_ca(None, xay_lai=a.xay_lai)
        for r in kq:
            print(f"  {r['ngay']}: {r['trang_thai']} (dữ liệu {r['uptime_pct']:.1f}% thời gian, lỗi {r['loi_pct']:.2f}%)")
        _mau_c1(T, thu_muc, tat_ca=a.xay_lai)

    if a.cuoi_ngay:
        from src.du_lieu import reader as R
        ds = R.danh_sach_ngay()
        if not ds:
            sys.exit("Chưa có file dữ liệu ngày nào.")
        ngay = ds[-1] if a.cuoi_ngay == "moi_nhat" else date.fromisoformat(a.cuoi_ngay)
        conn = T.mo_tong_hop()
        r = T.xu_ly_ngay(ngay, None, conn)
        print(f"{ngay}: {r['trang_thai']} (dữ liệu {r['uptime_pct']:.1f}% thời gian, lỗi {r['loi_pct']:.2f}%)")
        conn.close()
        _mau_c1(T, thu_muc, chi_ngay=[ngay.isoformat()])
        from src.nhat_ky.store import NhatKy
        from src.phan_tich.lenh.lenh_ao import don_lenh_ngay_cu
        if CH.nhat_ky_path().exists():
            nk = NhatKy()
            n = don_lenh_ngay_cu(nk)
            nk.dong()
            if n:
                print(f"Đã đóng {n} lệnh ảo trực tiếp còn mở của ngày trước.")
        if ngay.weekday() == 4:
            a.huan_luyen = True

    if a.huan_luyen:
        _huan_luyen(T, thu_muc)

    if a.kiem_chung:
        from src.phan_tich import kiem_chung as KC
        print("Kiểm chứng K1–K12 và kiểm định phiếu kiểm tra (vài phút)...")
        conn = T.mo_tong_hop()
        kq = KC.chay_tat_ca(conn, None)
        out = KC.viet_bao_cao(kq)
        conn.close()
        print(f"Báo cáo: {out}")

    if not any([a.cuoi_ngay, a.cap_nhat, a.xay_lai, a.huan_luyen, a.kiem_chung, a.ep, a.tao_du_lieu_mau]):
        p.print_help()
    log.info("Xong")


def _mau_c1(T, thu_muc: Path, chi_ngay: list | None = None, tat_ca: bool = False) -> None:
    """Tạo mẫu huấn luyện C1 cho các phiên ĐẠT chưa có mẫu."""
    from src.phan_tich.thi_truong.du_bao import tao_mau_c1
    conn = T.mo_tong_hop()
    dat = [r[0] for r in conn.execute("SELECT ngay FROM phien WHERE trang_thai='DAT' ORDER BY ngay")]
    co = {r[0] for r in conn.execute("SELECT DISTINCT ngay FROM mau_c1")}
    can = [d for d in dat if (chi_ngay is None or d in chi_ngay) and (tat_ca or d not in co)]
    for d in can:
        print(f"  Tạo mẫu xác suất khớp (C1) cho {d} ...")
        n = tao_mau_c1(date.fromisoformat(d), None, conn)
        print(f"    {n} mẫu")
    conn.close()


def _huan_luyen(T, thu_muc: Path) -> None:
    from src.phan_tich.thi_truong import du_bao as DB
    _mau_c1(T, thu_muc)
    conn = T.mo_tong_hop()
    print("Huấn luyện và đánh giá ngoài mẫu:")
    for ten, f in (("B2 khung giờ thanh khoản", DB.danh_gia_b2), ("C1 xác suất khớp", DB.huan_luyen_c1),
                   ("C2 chi phí các cách đặt lệnh", DB.danh_gia_c2)):
        try:
            kq = f(conn)
        except Exception as e:  # noqa: BLE001
            logging.getLogger("neo.phan_tich").exception("Lỗi %s", ten)
            print(f"  {ten}: LỖI {e}")
            continue
        if kq is None:
            print(f"  {ten}: chưa đủ phiên ĐẠT (cần {DB.CH.tham_so('du_bao', 'toi_thieu_phien')})")
            continue
        mh = DB.mo_hinh_moi_nhat(conn, ten[:2], chi_thang=False)
        print(f"  {ten}: {'THẮNG mốc ngây thơ -> được dùng' if mh and mh['thang_moc'] else 'chưa thắng mốc -> giao diện dùng mốc ngây thơ'}")
    conn.close()


if __name__ == "__main__":
    main()
