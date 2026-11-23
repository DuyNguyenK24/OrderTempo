"""
Máy chủ SSI GIẢ cho kiểm thử (không gọi SSI thật).

- REST: httpx.MockTransport mô phỏng /api/v3/auth/token và các API /api/v3/data/* đúng định dạng tài liệu
  (số là chuỗi, phân trang pageIndex/pageSize, {"code":204} khi rỗng, header X-RATELIMIT-*).
- Luồng: máy chủ websockets cục bộ gửi PING, tin trade có nhãn si, hoặc từ chối (mã 401016) tùy chế độ.
"""

import asyncio
import json
import math
from datetime import date, datetime, timedelta

import httpx
from websockets.asyncio.server import serve

VN30 = ["ACB", "FPT", "HPG", "VCB"]
HOSE = VN30 + ["AAA", "BBB", "E1VFVN30", "CTCB2501"]


def _gia(sym: str, d: date, phut: int = 0) -> float:
    base = 20000 + 1000 * (sum(map(ord, sym)) % 40)
    x = d.toordinal() + phut / 300
    return round(base * (1 + 0.05 * math.sin(x / 7) + 0.004 * math.sin(phut / 9)) / 50) * 50


def _phut_trong_ngay():
    t = datetime(2000, 1, 1, 9, 15)
    while t < datetime(2000, 1, 1, 14, 30):
        if not (datetime(2000, 1, 1, 11, 30) <= t < datetime(2000, 1, 1, 13, 0)):
            yield t.strftime("%H:%M")
        t += timedelta(minutes=1)
    yield "14:45"


def _ngay_gd(tu: date, den: date):
    d = tu
    while d <= den:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def _d(s: str) -> date:
    return datetime.strptime(s[:10], "%Y/%m/%d").date()


class FakeSSI:
    def __init__(self, hom_nay: date, require_auth: bool = True, page_cap: int = 1000, chi_so_khong_co_nen: bool = False,
                 nen_ngay_toi_da: int | None = None, loi: tuple = ()):
        self.loi = set(loi)                          # endpoint trả lỗi (giả SSI lỗi lúc bộ ghi khởi động)
        self.chi_so_khong_co_nen = chi_so_khong_co_nen
        self.nen_ngay_toi_da = nen_ngay_toi_da       # như SSI thật: khoảng ngày nến ngày quá dài -> HTTP 400 mã 400213
        self.hom_nay = hom_nay
        self.calls: list[str] = []
        self.logins = 0
        self.require_auth = require_auth
        self.page_cap = page_cap

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def _page(self, rows: list, q) -> httpx.Response:
        size = min(int(q.get("pageSize", 10)), self.page_cap)
        idx = int(q.get("pageIndex", 1))
        part = rows[(idx - 1) * size: idx * size]
        if not part and idx == 1:
            return self._ok({"code": 204})
        return self._ok({"pageSize": size, "pageIndex": idx, "pagesCount": max(1, math.ceil(len(rows) / size)),
                         "data": part})

    @staticmethod
    def _ok(body) -> httpx.Response:
        return httpx.Response(200, json=body, headers={"X-RATELIMIT-LIMIT": "20", "X-RATELIMIT-REMAINING": "19"})

    def _handle(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path
        self.calls.append(f"{req.method} {path}")
        q = dict(req.url.params)
        if path == "/api/v3/auth/token":
            body = json.loads(req.content)
            assert "otp" not in body, "dự án không được gửi OTP"
            self.logins += 1
            return self._ok({"tokenType": "Bearer", "accessToken": "tok-gia", "expiresAt": 9_999_999_999_000})
        if not path.startswith("/api/v3/data/"):
            return httpx.Response(403, json={"code": 403})
        if self.require_auth and req.headers.get("Authorization") != "Bearer tok-gia":
            return httpx.Response(401, json={"code": 401})
        ten = path.rsplit("/", 1)[1]
        if ten in self.loi:
            return httpx.Response(400, json={"code": 400})
        if ten == "securitiesByBoard":
            ds = VN30 if q.get("index") == "VN30" else HOSE
            return self._ok([{"symbol": s, "symbolNameVi": f"Công ty {s}", "board": "HOSE", "icbName": "Ngân hàng"
                              if s in ("ACB", "VCB") else "Công nghệ", "listedShare": "1000000000",
                              "firstTradingDate": "2010/01/04"} for s in ds])
        if ten == "ohlc":
            sym, tf = q["symbol"], q.get("timeFrame", "1d")
            if self.chi_so_khong_co_nen and sym in ("VNINDEX", "VN30"):
                return self._ok({"code": 204})
            tu, den = _d(q["from"]), min(_d(q["to"]), self.hom_nay)
            if tf == "1d" and self.nen_ngay_toi_da and (_d(q["to"]) - tu).days > self.nen_ngay_toi_da:
                return httpx.Response(400, json={"code": 400213, "message": "date range invalid"})
            rows = []
            for d in _ngay_gd(tu, den):
                if tf == "1d":
                    c = _gia(sym, d)
                    rows.append({"symbol": sym, "tradingDate": d.strftime("%Y/%m/%d"), "open": str(c * 0.99),
                                 "high": str(c * 1.02), "low": str(c * 0.98), "close": str(c), "volume": "1000000",
                                 "value": str(c * 1000000)})
                else:
                    for i, hm in enumerate(_phut_trong_ngay()):
                        c = _gia(sym, d, i)
                        rows.append({"symbol": sym, "tradingDate": f"{d:%Y/%m/%d} {hm}:00", "open": str(c),
                                     "high": str(c + 50), "low": str(c - 50), "close": str(c),
                                     "volume": str(1000 + 37 * (i % 11)), "value": "0"})
            rows.reverse()                                   # máy chủ trả mới nhất trước
            return self._page(rows, q)
        if ten == "securitiesSummary":
            sym = q.get("symbol") or q.get("index")
            rows = [{"symbol": sym, "tradingDate": d.strftime("%d/%m/%Y"), "open": str(_gia(sym, d)),
                     "high": str(_gia(sym, d) * 1.02), "low": str(_gia(sym, d) * 0.98), "close": str(_gia(sym, d)),
                     "average": str(_gia(sym, d)), "priceChange": "100", "priceChangePercentage": "0.5",
                     "totalMatch": "1000000", "totalMatchValue": str(_gia(sym, d) * 1000000), "totalBuy": "1500000",
                     "totalTradeBuy": "900", "totalSell": "1300000", "totalTradeSell": "800",
                     "totalForeignBuy": "50000", "totalForeignBuyValue": "1000000000", "totalForeignSell": "30000",
                     "totalForeignSellValue": "600000000", "remainForeignRoom": "100000", "totalForeignRoom": "500000",
                     "totalDeal": "0", "totalDealValue": "0"}
                    for d in _ngay_gd(_d(q["from"]), min(_d(q["to"]), self.hom_nay))]
            return self._page(rows, q)
        if ten == "indexSummary":
            d = _d(q["tradingDate"])
            if d > self.hom_nay:
                return self._ok({"code": 204})
            return self._ok([{"tradingDate": d.strftime("%Y/%m/%d"), "indexValue": "1800.5", "indexChange": "5",
                              "indexChangePercentage": "0.3", "totalMatch": "500000000", "totalMatchValue": "1.2e13",
                              "totalDeal": "1000", "totalDealValue": "1e9", "totalAdvanceStock": "200",
                              "totalDeclineStock": "150", "totalNoChangeStock": "50", "totalCeilingStock": "5",
                              "totalFloorStock": "2", "totalPropBuy": "1000000", "totalPropBuyValue": "4e10",
                              "totalPropSell": "800000", "totalPropSellValue": "3e10", "totalBuyForeign": "2e7",
                              "totalBuyForeignValue": "8e11", "totalSellForeign": "1.5e7",
                              "totalSellForeignValue": "6e11"}])
        if ten == "masterdata":
            rows = [{"symbol": s, "exchange": "HOSE", "tradingDate": d.strftime("%Y/%m/%d"),
                     "ceiling": str(_gia(s, d) * 1.07), "floor": str(_gia(s, d) * 0.93), "refPrice": str(_gia(s, d))}
                    for d in _ngay_gd(_d(q["from"]), min(_d(q["to"]), self.hom_nay)) for s in VN30]
            return self._page(rows, q)
        if ten == "corporateActions":
            tu, den = _d(q["from"]), _d(q["to"])
            assert (den - tu).days <= 5, "tài liệu: khoảng from–to tối đa 5 ngày"
            rows = [{"symbol": "FPT", "eventTitle": "Trả cổ tức bằng tiền", "exrightDate": d.strftime("%Y/%m/%d"),
                     "recordDate": d.strftime("%Y/%m/%d"), "issueDate": "", "exchange": "HOSE", "ratio": "0.1"}
                    for d in _ngay_gd(tu, den) if d.day == 15]
            return self._page(rows, q)
        return httpx.Response(404, json={"code": 404})


async def chay_luong(mode: str = "ok", so_tin: int = 20):
    """Máy chủ luồng SSI giả. mode: ok (gửi PING + trade) | otp (từ chối 401016). Trả (server, url, nhận)."""
    nhan: list = []

    async def handler(ws):
        auth = ws.request.headers.get("Authorization")
        if auth != "Bearer tok-gia":
            await ws.send(json.dumps({"code": 401, "msg": "Invalid or expired token"}))
            await ws.close()
            return
        if mode == "otp":
            await ws.send(json.dumps({"code": 401016, "msg": "Token Not Include OTP"}))
            await ws.close()
            return
        msg = json.loads(await ws.recv())
        nhan.append(msg)
        await ws.send(json.dumps({"method": "SUBSCRIBE", "status": 200}))
        await ws.send(json.dumps({"method": "PING", "channel": "HEARTBEAT", "time": "04-11-2026 09-15-00"}))
        for i in range(so_tin):
            sym = VN30[i % len(VN30)]
            await ws.send(json.dumps({"topic": f"trade.{sym}", "data": {
                "s": sym, "t": f"2026/11/04 09:15:{i:02d}", "p": str(30000 + 50 * (i % 3)), "q": "100",
                "a": "30000", "si": "B" if i % 2 else "S", "o": "30000", "h": "30100", "l": "29900",
                "v": str(1000 + 100 * i)}}))
        try:
            async for m in ws:
                nhan.append(json.loads(m))
        except Exception:  # noqa: BLE001
            pass

    server = await serve(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    return server, f"ws://127.0.0.1:{port}", nhan
