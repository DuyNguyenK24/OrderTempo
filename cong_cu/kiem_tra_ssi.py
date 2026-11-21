"""
KIỂM TRA KẾT NỐI SSI FastConnect (chỉ ĐỌC dữ liệu thị trường, KHÔNG giao dịch).

Chuẩn bị: thêm vào .env (KHÔNG cần Private Key, KHÔNG gửi .env cho ai):
    SSI_API_KEY=...
    SSI_API_SECRET=...

Chạy:
    py cong_cu/kiem_tra_ssi.py              đăng nhập, lấy mẫu từng API dữ liệu, thử luồng khớp lệnh 20 giây
    py cong_cu/kiem_tra_ssi.py --giay 60    chờ luồng lâu hơn (nên chạy trong giờ giao dịch để thấy lệnh khớp)

Trả lời các câu hỏi:
  1. Đăng nhập không OTP được không?
  2. Từng API dữ liệu (nến, tổng hợp ngày, tổng hợp chỉ số, trần/sàn, sự kiện, danh mục) trả gì, có những trường nào?
  3. Luồng trực tiếp (topic trade, có nhãn mua/bán chủ động) có chạy khi KHÔNG có OTP không?

Không in khóa, token hay thông tin tài khoản. Kết quả: ket_qua_kiem_thu/ssi_<thời gian>.md
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))  # chạy được bằng: py cong_cu/<tên>.py

import argparse
import asyncio
import json
import sys
from datetime import datetime, timedelta

import httpx

from src.ket_noi.neo.config import ROOT, VN_TZ
from src.ket_noi.ssi.config import load_ssi_settings
from src.ket_noi.ssi.rest import SSIClient, dong, ngay_ssi
from src.ket_noi.ssi.stream import TradeStream


def _mau(rows) -> str:
    if not rows:
        return "(rỗng)"
    return json.dumps(rows[0], ensure_ascii=False)[:700]


async def chay(giay: float, ma: str) -> list[str]:
    s = load_ssi_settings()
    if not s.co_khoa:
        return ["Thiếu SSI_API_KEY hoặc SSI_API_SECRET trong .env"]
    now = datetime.now(VN_TZ)
    hom_nay = now.date()
    out = [f"# Kiểm tra SSI FastConnect · {now:%d/%m/%Y %H:%M:%S}", "", f"Mã thử: {ma} · chỉ đọc dữ liệu", ""]
    async with httpx.AsyncClient(timeout=30) as http:
        c = SSIClient(s, http)
        try:
            await c.dang_nhap()
            out.append("## 1. Đăng nhập (không OTP): THÀNH CÔNG")
        except Exception as e:  # noqa: BLE001
            return out + ["## 1. Đăng nhập: THẤT BẠI", f"- {type(e).__name__}: {e}",
                          "- Kiểm tra API Key/Secret, tab 'Nhóm quyền' có quyền dữ liệu, có cần đăng ký IP không."]
        out += ["", "## 2. Các API dữ liệu"]
        viec = [
            ("Nến ngày 30 ngày", c.ohlc(ma, ngay_ssi(hom_nay - timedelta(days=30)), ngay_ssi(hom_nay), "1d")),
            ("Nến 1 phút hôm nay/gần nhất", c.ohlc(ma, f"{ngay_ssi(hom_nay - timedelta(days=4))} 00:00:00",
                                                   f"{ngay_ssi(hom_nay)} 23:59:59", "1m")),
            ("Tổng hợp ngày từng mã (securitiesSummary)", c.tong_hop_ma(ma, hom_nay - timedelta(days=10), hom_nay)),
            ("Tổng hợp chỉ số VNINDEX (indexSummary)", c.tong_hop_chi_so("VNINDEX", hom_nay)),
            ("Trần/sàn/tham chiếu (masterdata)", c.tran_san(hom_nay, hom_nay)),
            ("Sự kiện quyền 5 ngày tới (corporateActions)", c.su_kien(hom_nay, hom_nay + timedelta(days=5))),
            ("Danh mục rổ VN30 (securitiesByBoard)", c.danh_muc_ma(index="VN30")),
        ]
        for ten, coro in viec:
            try:
                rows = await coro
                rows = rows if isinstance(rows, list) else dong(rows)
                out.append(f"- {ten}: {len(rows)} dòng · mẫu `{_mau(rows)}`")
                if rows:
                    out.append(f"  - Trường: {', '.join(rows[0].keys())}")
            except Exception as e:  # noqa: BLE001
                out.append(f"- {ten}: LỖI {type(e).__name__}: {e}")
        out.append(f"- Giới hạn tốc độ máy chủ báo: {c.rate_limit}")

        out += ["", f"## 3. Luồng khớp lệnh trực tiếp (không OTP), chờ {giay:.0f} giây"]
        mau: list = []

        def nhan(kenh, data, t):
            if len(mau) < 3:
                mau.append(data)

        st = TradeStream(c.token, [f"trade.{ma}", "trade.vn30"], nhan)
        task = asyncio.create_task(st.run())
        await asyncio.sleep(giay)
        st.stop()
        try:
            await asyncio.wait_for(task, 10)
        except asyncio.TimeoutError:
            task.cancel()
        if st.rejected:
            out.append(f"- KHÔNG CHẠY: máy chủ từ chối ({st.rejected}). Luồng có thể cần OTP; dự án vẫn chạy với NEO.")
        elif st.ever_data:
            out.append(f"- CHẠY ĐƯỢC: nhận {sum(st.message_counts.values())} tin {st.message_counts}")
            for m in mau:
                out.append(f"  - Mẫu: `{json.dumps(m, ensure_ascii=False)[:400]}`")
        else:
            out.append(f"- Kết nối {'được' if st.reconnects == 0 else 'chập chờn'} nhưng chưa có tin khớp lệnh "
                       "(ngoài giờ giao dịch là bình thường). Chạy lại trong giờ giao dịch để xác nhận.")
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Kiểm tra SSI FastConnect (chỉ đọc)")
    p.add_argument("--giay", type=float, default=20)
    p.add_argument("--ma", default="FPT")
    a = p.parse_args()
    dong_ = asyncio.run(chay(a.giay, a.ma.upper()))
    thu_muc = ROOT / "ket_qua_kiem_thu"
    thu_muc.mkdir(exist_ok=True)
    f = thu_muc / f"ssi_{datetime.now(VN_TZ):%Y%m%d_%H%M}.md"
    f.write_text("\n".join(dong_), encoding="utf-8")
    print("\n".join(dong_))
    print(f"\nĐã ghi: {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
