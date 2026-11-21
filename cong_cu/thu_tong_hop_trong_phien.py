"""
THỬ XEM SSI CÓ TRẢ TỔNG HỢP CỦA CHÍNH HÔM NAY NGAY TRONG PHIÊN KHÔNG (chỉ đọc, không ghi kho, không giao dịch).

    py cong_cu/thu_tong_hop_trong_phien.py

Chạy trong giờ giao dịch (09:15–14:30). In ra, cho hôm nay:
  - indexSummary của VNINDEX, VN30, HNX30, VNXALL, HNXIndex, HNXUpcomIndex: có dòng không, điểm, tự doanh, thỏa thuận;
  - securitiesSummary của 5 mã VN30: có dòng không, KL/GT khối ngoại mua/bán.
Kết quả cho biết giao diện có thể hiện các chỉ số HNX và khối ngoại / tự doanh / thỏa thuận ngay trong phiên hay
phải chờ sau phiên. Kèm số mã rổ VN30 SSI trả. Không in khóa, token hay mật khẩu; 12 lần gọi API.
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import asyncio
from datetime import datetime

import httpx

from src import cau_hinh as CH
from src.ket_noi.ssi.config import load_ssi_settings
from src.ket_noi.ssi.rest import SSIClient, SSIError

CHI_SO = ["VNINDEX", "VN30", "HNX30", "VNXALL", "HNXIndex", "HNXUpcomIndex"]
MA = ["FPT", "HPG", "VCB", "MWG", "SSI"]
TRUONG_CS = ["tradingDate", "time", "indexValue", "indexChange", "totalMatchVal", "totalDealVal",
             "foreignBuyValTotal", "foreignSellValTotal", "foreignBuyVolTotal", "foreignSellVolTotal",
             "propBuyValTotal", "propSellValTotal", "advances", "declines"]
TRUONG_MA = ["tradingDate", "time", "closePrice", "totalMatchVal", "foreignBuyVolTotal", "foreignSellVolTotal",
             "foreignBuyValTotal", "foreignSellValTotal", "foreignCurrentRoom", "totalDealVal"]


def _in(ten: str, rows: list[dict], truong: list[str]) -> None:
    if not rows:
        print(f"  {ten:14s} KHÔNG CÓ DÒNG nào cho hôm nay")
        return
    r = rows[-1]
    co = {k: r.get(k) for k in truong if k in r}
    la = [k for k in r if k not in truong]
    print(f"  {ten:14s} {len(rows)} dòng · " + ", ".join(f"{k}={v}" for k, v in co.items()))
    if la:
        print(f"  {'':14s} các trường khác: {', '.join(la[:40])}")


async def main() -> int:
    s = load_ssi_settings()
    if not s.co_khoa:
        print("Thiếu SSI_API_KEY hoặc SSI_API_SECRET trong .env.")
        return 2
    hom_nay = datetime.now(CH.VN_TZ).date()
    print(f"Lúc {datetime.now(CH.VN_TZ):%H:%M:%S} ngày {hom_nay:%d/%m/%Y}")
    async with httpx.AsyncClient(timeout=60) as http:
        c = SSIClient(s, http)
        await c.dang_nhap()
        try:
            ro = sorted({str(r.get("symbol") or "").upper() for r in await c.danh_muc_ma(index="VN30")} - {""})
            print(f"Rổ VN30 (securitiesByBoard index=VN30): {len(ro)} mã · {', '.join(ro[:8])}{' ...' if len(ro) > 8 else ''}")
        except SSIError as e:
            print(f"Rổ VN30: lỗi {e}")
        print("indexSummary hôm nay:")
        for cs in CHI_SO:
            try:
                _in(cs, await c.tong_hop_chi_so(cs, hom_nay), TRUONG_CS)
            except SSIError as e:
                print(f"  {cs:14s} lỗi: {e}")
        print("securitiesSummary hôm nay:")
        for m in MA:
            try:
                _in(m, await c.tong_hop_ma(m, hom_nay, hom_nay), TRUONG_MA)
            except SSIError as e:
                print(f"  {m:14s} lỗi: {e}")
    return 0


if __name__ == "__main__":
    sys_code = asyncio.run(main())
    raise SystemExit(sys_code)
