"""
KIỂM TRA SỐ LIỆU CUỐI NGÀY SSI (khối ngoại, tự doanh, thỏa thuận) đã về kho lịch sử chưa.

    py cong_cu/kiem_tra_cuoi_ngay.py               hôm nay
    py cong_cu/kiem_tra_cuoi_ngay.py 2026-11-18    ngày khác

Chỉ đọc file, không gọi API, không in khóa hay mật khẩu. Muốn tải lại ngay: py cong_cu/tai_lich_su.py --cuoi-ngay
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import cau_hinh as CH  # noqa: E402
from src.du_lieu import lich_su as LS  # noqa: E402


def main() -> None:
    ngay = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()
    print(f"Kho: {LS.duong_dan()}  (có: {LS.co_lich_su()})")
    d = LS._doc("SELECT COUNT(*) n, SUM(nn_kl_mua IS NOT NULL) nn, SUM(gt_tt > 0) tt, MAX(ngay) m FROM ngay_ma "
                "WHERE ngay=?", (ngay,), ["n", "nn", "tt", "m"])
    t = LS._doc("SELECT ngay, COUNT(*) n FROM ngay_ma WHERE ngay<? GROUP BY ngay ORDER BY ngay DESC LIMIT 1", (ngay,),
                ["ngay", "n"])
    print(f"Tổng hợp từng mã ngày {ngay}: {int(d.iloc[0]['n'] or 0)} mã, {int(d.iloc[0]['nn'] or 0)} mã có khối ngoại, "
          f"{int(d.iloc[0]['tt'] or 0)} mã có thỏa thuận"
          + (f"; phiên trước {t.iloc[0]['ngay']}: {int(t.iloc[0]['n'])} mã" if len(t) else ""))
    print(f"  -> đủ để cộng toàn sàn: {LS.nn_du(ngay)}; tổng: {LS.tong_ngay_ma(ngay)}")
    c = LS.ngay_chi_so("VNINDEX", ngay, ngay)
    print(f"Tổng hợp chỉ số VNINDEX ngày {ngay}: {'có' if len(c) else 'CHƯA CÓ'}"
          + (f" (tự doanh mua {c.iloc[0]['td_gt_mua']:,.0f}, bán {c.iloc[0]['td_gt_ban']:,.0f}; "
             f"thỏa thuận {c.iloc[0]['gt_tt']:,.0f})" if len(c) else ""))
    print("Ngày gần nhất có tổng hợp từng mã:", LS.ngay_moi_nhat())
    r = LS._doc("SELECT value FROM meta WHERE key='vn30'", cot=["value"])
    print(f"Rổ VN30: SSI trả {'có' if len(r) and r.iloc[0, 0] not in ('[]', '') else 'CHƯA CÓ'}; đang dùng {len(LS.vn30())} mã")
    for ten in ("tu_dong_ssi_cuoi_ngay.log", "tu_dong_tai_lich_su.log"):
        p = CH.log_dir() / ten
        if p.exists():
            dong = p.read_text(encoding="utf-8", errors="replace").splitlines()
            print(f"\n--- {ten}: 15 dòng cuối ---")
            print("\n".join(dong[-15:]))
        else:
            print(f"\n(chưa có {ten}: giao diện chưa lần nào tự chạy tải này)")


if __name__ == "__main__":
    main()
