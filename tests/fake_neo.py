"""
Máy chủ NEO API GIẢ LẬP cho kiểm thử (không liên quan máy chủ thật).
Mô phỏng đúng giao thức trong tài liệu NEO API: /auth/token, các API REST đọc dữ liệu, WebSocket stock-stream.

Tùy chọn:
  ws_mode: "ok" (xác thực theo tài liệu) | "headers" (chỉ chấp nhận khi bắt tay có header Authorization)
           | "origin" (chỉ chấp nhận khi bắt tay có header Origin, như code mẫu websocket-client)
           | "silent" (nhận kết nối nhưng không trả lời xác thực, như khi chạy thật 28/10/2026)
           | "avro" (giao thức thật của stock-stream theo thư viện NeoInvestSDK: không có tin auth; đồng bộ
             lược đồ bằng {"type":"sync"}, dữ liệu là khung nhị phân Avro, byte đầu = id lược đồ)
  rest_401: mọi API dữ liệu trả 401 (mô phỏng IP chưa đăng ký)
"""

import asyncio
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from websockets.asyncio.server import serve

VN30 = [f"V{i:02d}" for i in range(30)]
HOSE = VN30 + [f"H{i:02d}" for i in range(40)]
TOKEN = "tok-abc-123456"
USERNAME = "116C999999"
PASSWORD = "matkhau-bimat"
ACCOUNT = "0001234567"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def stock(sym: str, tick: int, partial: bool = False) -> dict:
    i = int(sym[1:]) if sym[1:].isdigit() else sum(map(ord, sym)) % 30
    base = 20_000 + 500 * i
    move = 50 * ((tick + i) % 3)
    vol = 10_000 * (tick + 1) + i
    full = {
        "symbol": sym, "stockName": f"Cong ty {sym}", "exchangeCode": "HOSE", "marketCode": "HOSE",
        "stockType": "ST", "tradingDate": "2026-11-03", "tradingSession": "LO", "tradingStatus": "NORMAL",
        "refPrice": base, "ceilingPrice": base + 1400, "floorPrice": base - 1400, "listedShare": 1_000_000_000,
        "bidPrice1": "ATO" if i == 0 else f"{base + move:.1f}", "bidVol1": 1000 + i,
        "bidPrice2": base + move - 50, "bidVol2": 2000, "bidPrice3": base + move - 100, "bidVol3": 3000,
        "askPrice1": f"{base + move + 50:.1f}", "askVol1": 900, "askPrice2": base + move + 100, "askVol2": 1500,
        "askPrice3": base + move + 150, "askVol3": 2500,
        "closePrice": base + move, "closeVol": 100, "openPrice": base, "highPrice": base + 100, "lowPrice": base - 50,
        "totalTradingVolume": vol, "totalTradingValue": vol * (base + move), "averagePrice": base + move,
        "foreignBuyVolume": 500, "foreignSellVolume": 300, "foreignBuyValue": 500 * base, "foreignSellValue": 300 * base,
        "foreignRemain": 100_000, "foreignRoom": 490_000_000,
        "events": [{"eventListCode": "KQQY", "eventName": "Kết quả kinh doanh quý", "publicDate": "2026-10-20"}]
        if i % 5 == 0 else None,
    }
    if partial:
        return {"symbol": sym, "closePrice": full["closePrice"], "totalTradingVolume": vol + 7}
    return full


class FakeNeo:
    def __init__(self, ws_mode: str = "ok", rest_401: bool = False):
        self.ws_mode = ws_mode
        self.rest_401 = rest_401
        self.http_port = free_port()
        self.ws_port = free_port()
        self.start_time = time.monotonic()
        self.requests: list[str] = []
        self.logins = 0
        self.ws_connections = 0
        self._ws_server = None

    # ---- tick đổi mỗi 1 giây để dữ liệu "chuyển động"
    def tick(self) -> int:
        return int(time.monotonic() - self.start_time)

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.http_port}"

    @property
    def ws_url(self) -> str:
        return f"ws://127.0.0.1:{self.ws_port}"

    def start_http(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if body == {"username": USERNAME, "password": PASSWORD}:
                    fake.logins += 1
                    self._send(200, {"status": 1, "code": "IABNOT000", "message": "Thành công",
                                     "data": {"access_token": TOKEN, "token_type": "Bearer", "expires_in": 28800,
                                              "refresh_token": "r", "scope": "profile email"}})
                else:
                    self._send(400, {"status": 0, "code": "IABERR", "message": "Sai mật khẩu"})

            def do_GET(self):
                u = urlparse(self.path)
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                fake.requests.append(u.path)
                assert self.headers.get("x-device") and self.headers.get("x-devicetype")
                if self.headers.get("Authorization") != f"Bearer {TOKEN}" or fake.rest_401:
                    return self._send(401, {"status": 0, "code": "NEOINP000401", "message": "Unauthorized access"})
                p, t = u.path.replace("/neo-api", ""), fake.tick()
                ok = lambda d: self._send(200, {"status": 1, "code": "NEOINP000000", "data": d})  # noqa: E731
                page = lambda rows: {"content": rows, "totalElements": len(rows), "totalPages": 1, "last": True}  # noqa: E731
                if p == "/stock/stockDetailByIndex":
                    return ok(page([stock(s, t) for s in VN30]))
                if p == "/stock/stockDetail":
                    if q.get("symbols"):
                        syms = q["symbols"].split(",")
                        if len(syms) > 10:
                            return self._send(400, {"status": 0, "code": "NEOINP000021",
                                                    "message": "Nhập tối đa mười mã cổ phiếu"})
                        return ok(page([stock(s, t) for s in syms]))
                    # Mô phỏng API trả lẫn chứng quyền (CW) dù đã truyền stockType=ST
                    cws = [{**stock("CW1", t), "symbol": f"CW{k}", "stockType": "CW"} for k in range(2)]
                    return ok(page([stock(s, t) for s in HOSE] + cws))
                if p == "/market/marketIndexDetail":
                    return ok([{"indexCode": c, "indexValue": 1300.5 + t, "indexChange": 1.2, "indexPercentChange": 0.1,
                                "totalVolume": 1000 * (t + 1), "totalValue": 10**9 * (t + 1), "advances": 10,
                                "declines": 15, "noChange": 5, "numberOfCe": 1, "numberOfFl": 0,
                                "marketStatus": "LO", "indexTime": "10:00:00"} for c in ("VNINDEX", "VN30")])
                if p == "/market/marketStatus":
                    return ok([{"marketCode": m, "marketStatus": "LO"} for m in ("HOSE", "HNX")])
                if p == "/market/indexList":
                    return ok(page([{"indexCode": "VN30", "exchangeCode": "HOSE", "indexName": "VN30"}]))
                if p == "/market/intradayMarketIndex":
                    return ok({"indexCode": "VN30", "indexValue": 1300.5,
                               "index": [{"indexTime": "2026-11-03T09:15:00", "indexValue": 1300, "volume": 5}]})
                if p == "/stock/stockList":
                    return ok(page([{"symbol": s, "marketCode": "HOSE", "stockType": "ST"} for s in HOSE]))
                if p in ("/stock/oddLotStockDetail", "/stock/fuStockDetail"):
                    return ok(page([stock(s, t) for s in VN30[:2]]))
                if p == "/accounts/accountList":
                    return ok({"custodyCd": USERNAME, "stockAccount": [{"accountId": ACCOUNT, "accountName": "NGUYEN VAN A"}],
                               "derAccount": []})
                if p in ("/accounts/availableTrade", "/portfolio/stocks", "/trading/orderBook", "/trading/orderHistory"):
                    assert q.get("accountId") == ACCOUNT
                    return ok({"content": [{"accountId": ACCOUNT, "symbol": "V01", "qty": 100}], "last": True})
                return self._send(404, {"status": 0, "code": "NEOINP000404", "message": "Not found"})

        self._http = ThreadingHTTPServer(("127.0.0.1", self.http_port), H)
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    # ---- chế độ "avro": lược đồ và mã hóa khung nhị phân như máy chủ thật
    _AVRO_ID = {"stockInfo": 3, "marketInfo": 2, "marketSession": 26}

    @staticmethod
    def _avro_schemas() -> dict:
        def rec(name, keys):
            return {"type": "record", "name": name, "fields": [
                {"name": k, "type": ["null", "long", "double", "string"], "default": None} for k in keys]}
        mi = ["dateString", "indexCode", "indexValue", "indexTime", "advances", "declines"]
        vo_huong = [k for k, v in stock("AAA", 1).items() if not isinstance(v, (list, dict))]
        return {"3": rec("StockInfo", vo_huong), "2": rec("MarketInfo", mi),
                "26": rec("MarketSession", ["marketCode", "marketStatus", "time"])}

    def _avro_frame(self, channel: str, rec: dict) -> bytes:
        import io
        from fastavro import parse_schema, schemaless_writer
        sid = self._AVRO_ID[channel]
        sch = parse_schema(self._avro_schemas()[str(sid)])
        names = [f["name"] for f in sch["fields"]]
        buf = io.BytesIO()
        schemaless_writer(buf, sch, {k: rec.get(k) for k in names})
        return bytes([sid]) + buf.getvalue()

    async def _ws_avro(self, ws):
        import base64
        import hashlib
        import zlib
        payload = base64.b64encode(zlib.compress(json.dumps(self._avro_schemas()).encode()))
        subs: dict[str, list] = {}
        task = None

        async def pump():
            n = 0
            while True:
                await asyncio.sleep(0.2)
                n += 1
                for s in subs.get("stockInfo", []):
                    await ws.send(self._avro_frame("stockInfo", stock(s, self.tick(), partial=(n % 4 == 0))))
                for c in subs.get("marketInfo", []):
                    await ws.send(self._avro_frame("marketInfo", {
                        "dateString": "2026-11-03", "indexCode": c, "indexValue": "1300.5", "indexTime": "10:00:01",
                        "advances": 10, "declines": 15 + n}))
                for m in subs.get("marketSession", []):
                    if n == 1:
                        await ws.send(self._avro_frame("marketSession", {"marketCode": m, "marketStatus": "LO",
                                                                         "time": "2026-11-03T09:15:00"}))
        try:
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "sync":
                    if msg.get("data") == hashlib.sha1(payload).hexdigest():
                        await ws.send(bytes([101, 0]))
                    else:
                        await ws.send(bytes([101]) + payload)
                elif msg.get("type") == "sub":
                    subs[msg["channel"]] = msg["listId"]
                    if task is None:
                        task = asyncio.create_task(pump())
                # tin {"action": "auth"} bị bỏ qua, như máy chủ thật
        finally:
            if task:
                task.cancel()

    async def _ws_handler(self, ws):
        self.ws_connections += 1
        if self.ws_mode == "avro":
            await self._ws_avro(ws)
            return
        has_header = ws.request.headers.get("Authorization") == f"Bearer {TOKEN}"
        has_origin = bool(ws.request.headers.get("Origin"))
        subs: dict[str, list] = {}
        authed = False
        async def pump():
            n = 0
            while True:
                await asyncio.sleep(0.2)
                n += 1
                for s in subs.get("stockInfo", []):
                    await ws.send(json.dumps(stock(s, self.tick(), partial=(n % 4 == 0))))
                for c in subs.get("marketInfo", []):
                    await ws.send(json.dumps({"dateString": "2026-11-03", "indexCode": c, "indexValue": "1300.5",
                                              "indexTime": "10:00:01", "advances": 10, "declines": 15 + n}))
                for m in subs.get("marketSession", []):
                    if n == 1:
                        await ws.send(json.dumps({"marketCode": m, "marketStatus": "LO", "time": "2026-11-03T09:15:00"}))
        task = None
        try:
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("action") == "auth":
                    token = msg["data"] if isinstance(msg["data"], str) else msg["data"].get("token")
                    if (self.ws_mode == "silent" or (self.ws_mode == "headers" and not has_header)
                            or (self.ws_mode == "origin" and not has_origin)):
                        continue
                    if token == TOKEN:
                        authed = True
                        await ws.send(json.dumps({"type": "auth", "status": "success",
                                                  "data": {"username": USERNAME, "channels": [], "connectionId": "c1"}}))
                    else:
                        await ws.send(json.dumps({"type": "auth", "status": "error", "data": "Invalid JWT token"}))
                elif msg.get("type") == "sub" and authed:
                    subs[msg["channel"]] = msg["listId"]
                    if task is None:
                        task = asyncio.create_task(pump())
        finally:
            if task:
                task.cancel()

    async def start_ws(self):
        self._ws_server = await serve(self._ws_handler, "127.0.0.1", self.ws_port)

    async def stop_ws(self):
        if self._ws_server:
            self._ws_server.close()
            await self._ws_server.wait_closed()

    def stop_http(self):
        self._http.shutdown()
