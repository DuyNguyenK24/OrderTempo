"""
GÓI DỮ LIỆU ĐÃ GHI (du_lieu_goc/) cho bản chạy trên mạng. Xem src/du_lieu/goi_du_lieu.py.

    py cong_cu/goi_du_lieu.py --dong    nén dữ liệu thị trường trong data/ vào du_lieu_goc/ (rồi đưa lên GitHub)
    py cong_cu/goi_du_lieu.py --mo      mở gói vào data/ những tệp còn thiếu (giao diện tự gọi khi máy chủ khởi động)
    py cong_cu/goi_du_lieu.py --len-github   đẩy các phiên mới ghi lên du_lieu_goc/ trên GitHub (cần GITHUB_TOKEN;
                                             giao diện tự gọi ngoài giờ giao dịch)
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))  # chạy được bằng: py cong_cu/<tên>.py

import argparse
import sys

from src import cau_hinh as CH
from src.du_lieu import goi_du_lieu as GD
from src.thu_thap import khoa as K


def main() -> int:
    p = argparse.ArgumentParser(description="Đóng / mở gói dữ liệu đã ghi")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--dong", action="store_true")
    g.add_argument("--mo", action="store_true")
    g.add_argument("--len-github", action="store_true")
    p.add_argument("--nguon", type=_Path, default=None, help="Thư mục dữ liệu để đóng gói (mặc định data/)")
    a = p.parse_args()
    if a.dong:
        dm = GD.dong_goi(a.nguon or CH.data_dir())
        print(f"Xong: {len(dm['tep'])} tệp trong {GD.GOI}")
        return 0
    if a.len_github:
        da = GD.len_github()
        print(f"Xong: lưu {len(da)} phiên lên GitHub." if da else "Không có phiên mới cần lưu (hoặc chưa có GITHUB_TOKEN).")
        return 0
    thu = CH.data_dir()
    if K.dang_chay(thu, "mo_goi", 120):
        print("Đang có một lần mở gói khác chạy. Bỏ qua.")
        return 0
    K.danh_dau(thu, "mo_goi")
    try:
        def bao(dong: str) -> None:
            print(dong, flush=True)
            K.danh_dau(thu, "mo_goi")
        n = GD.mo_goi(bao=bao)
    finally:
        K.bo(thu, "mo_goi")
    print(f"Xong: mở {n} tệp.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
