"""
KIỂM TRA PHIÊN ATO CỦA FILE NGÀY: bộ ghi nào đang chạy và nguồn có gửi giá khớp dự kiến (09:00–09:15) hay không.

    py cong_cu/kiem_tra_ato.py               file hôm nay
    py cong_cu/kiem_tra_ato.py 2026-11-17    file ngày khác

Chỉ đọc file dữ liệu, không gọi API, không in khóa hay mật khẩu.
"""

import sqlite3
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import cau_hinh as CH  # noqa: E402


def main() -> None:
    ngay = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()
    p = CH.data_dir() / f"{ngay}.sqlite"
    if not p.exists():
        print(f"Không có file {p}")
        return
    c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    print(f"File: {p}")
    print("Bộ ghi khởi động:", [r[0][:19] + " " + (r[1] or "")[:60] for r in
                                c.execute("SELECT ts, detail FROM event WHERE kind='start' ORDER BY id")])
    print("\nDòng bảng giá 09:00–09:14 theo nguồn (tổng / có giá khớp):")
    for r in c.execute("SELECT src, COUNT(*), SUM(last_price IS NOT NULL) FROM quote "
                       "WHERE substr(ts,12,5) BETWEEN '09:00' AND '09:14' GROUP BY src"):
        print("  ", r)
    print("\nLệnh khớp SSI 09:00–09:14:", c.execute("SELECT COUNT(*) FROM trade WHERE substr(ts,12,5) "
                                                    "BETWEEN '09:00' AND '09:14'").fetchone()[0])
    print("\nChỉ số VNINDEX 09:00–09:14 (nguồn, số dòng, điểm thấp nhất, cao nhất):")
    for r in c.execute("SELECT src, COUNT(*), MIN(value), MAX(value) FROM idx WHERE index_code='VNINDEX' "
                       "AND substr(ts,12,5) BETWEEN '09:00' AND '09:14' GROUP BY src"):
        print("  ", r)
    print("\nKhung SSI nguyên văn đã lưu (tối đa 3 mỗi loại + các khung trong ATO):")
    for r in c.execute("SELECT substr(ts,12,8), channel, substr(payload,1,240) FROM raw WHERE reason LIKE 'ssi_frame%' "
                       "ORDER BY id LIMIT 60"):
        print("  ", r)
    c.close()


if __name__ == "__main__":
    main()
