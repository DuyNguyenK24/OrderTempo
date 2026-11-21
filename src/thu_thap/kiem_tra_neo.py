"""
Thăm dò NEO API thật: API nào dùng được, trả về những trường gì, kiểu dữ liệu gì,
dữ liệu cập nhật nhanh cỡ nào, WebSocket có xác thực được không.

Kết quả là một báo cáo Markdown AN TOÀN ĐỂ CHIA SẺ: không chứa mật khẩu, token, số lưu ký,
số tài khoản, IP; dữ liệu tài khoản chỉ ghi số bản ghi và tên trường, không ghi giá trị.
"""

import asyncio
import json
import platform
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

from src.du_lieu.normalize import crosscheck_average, normalize_stock, parse_trading_date, split_price
from src.ket_noi.neo.client import make_clients, make_http
from src.ket_noi.neo.config import API_BASE_URL, AUTH_URL, ROOT, VN_TZ, WS_MARKET_URL, Settings
from src.ket_noi.neo.errors import NeoApiError
from src.ket_noi.neo.rest import RawResponse, records
from src.ket_noi.neo.stream import DOC_SAMPLE_ORIGIN, auth_headers, detect_channel, unwrap
from src.thu_thap import schedule as S


@dataclass
class ProbeOptions:
    accounts: bool = True
    poll_seconds: int = 30
    ws_listen_seconds: int = 30
    ws_all_variants: bool = False
    check_ip: bool = True
    auth_url: str = AUTH_URL
    api_base_url: str = API_BASE_URL
    ws_url: str = WS_MARKET_URL
    ws_doc_url: str = "ws://neoapi.vpbanks.com.vn/stock-stream/broker"  # đúng nguyên văn tài liệu
    ws_auth_wait: float = 12.0
    out_dir: Path = ROOT / "ket_qua_kiem_thu"


@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    samples: dict = field(default_factory=dict)
    secrets: set[str] = field(default_factory=set)
    findings: list[str] = field(default_factory=list)

    def h(self, text: str):
        self.lines += ["", f"## {text}", ""]
        print(f"\n=== {text} ===")

    def add(self, text: str = "", echo: bool = True):
        self.lines.append(text)
        if echo and text:
            print("  " + self.mask(text))

    def mask(self, text: str) -> str:
        for s in sorted(self.secrets, key=len, reverse=True):
            if s and len(s) >= 4:
                text = text.replace(s, s[:2] + "***")
        return text

    def text(self) -> str:
        return self.mask("\n".join(self.lines)) + "\n"


def _type_name(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "object"
    return type(v).__name__


def schema(rows: list[dict], show_examples: bool) -> list[str]:
    """Bảng: trường | kiểu gặp | % null | ví dụ."""
    keys: list[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    out = ["| Trường | Kiểu | % rỗng | Ví dụ |", "| --- | --- | --- | --- |"]
    for k in keys:
        vals = [r.get(k) for r in rows]
        types = Counter(_type_name(v) for v in vals if v is not None)
        nulls = sum(1 for v in vals if v is None)
        ex = ""
        if show_examples:
            ex_val = next((v for v in vals if v not in (None, "", [], {})), None)
            ex = json.dumps(ex_val, ensure_ascii=False)[:60] if ex_val is not None else ""
        out.append(f"| `{k}` | {', '.join(f'{t}' for t in types) or 'null'} | {100 * nulls / len(vals):.0f}% | {ex} |")
    return out


async def run_probe(settings: Settings, opts: ProbeOptions) -> Path:
    rep = Report()
    rep.secrets.update({settings.username, settings.password})
    now = datetime.now(VN_TZ)
    ph = S.phase(now)
    rep.lines += [f"# Báo cáo kiểm thử NEO API – {now:%Y-%m-%d %H:%M} (giờ Việt Nam)", "",
                  f"- Giai đoạn thị trường lúc chạy: **{ph}** "
                  f"({'trong giờ giao dịch' if ph in ('trong_phien', 'nghi_trua') else 'ngoài giờ: dữ liệu có thể đứng yên'})",
                  f"- Python {platform.python_version()}, {platform.system()}"]

    async with make_http() as http:
        if opts.check_ip:
            try:
                ip = (await http.get("https://api.ipify.org", timeout=5)).text.strip()
                print(f"\n  IP công khai hiện tại của máy: {ip}  (so với IP đã đăng ký với VPBankS; không ghi vào báo cáo)")
            except httpx.HTTPError:
                print("\n  Không kiểm tra được IP công khai (bỏ qua)")

        tokens, rest = make_clients(settings, http, opts.auth_url, opts.api_base_url)

        # ---------------------------------------------------------- 1. đăng nhập
        rep.h("1. Đăng nhập")
        try:
            token = await tokens.get_token()
            rep.secrets.add(token)
            rep.add(f"[OK] Đăng nhập thành công, mã `{tokens.last_code}`, expires_in = {tokens.last_expires_in:.0f} giây "
                    f"({tokens.last_expires_in / 3600:.1f} giờ)")
            rep.add(f"Các trường trong data: {', '.join(tokens.last_response_keys)}")
        except NeoApiError as e:
            rep.add(f"[LỖI] {e} (HTTP {e.http_status}, mã {e.code})")
            rep.findings.append("Không đăng nhập được: kiểm tra tài khoản trong .env")
            return _write(rep, opts, now)

        # ---------------------------------------------------------- 2. API thị trường
        rep.h("2. API dữ liệu thị trường (REST)")
        market_probes = [
            ("4.1 Danh sách chỉ số", "/market/indexList", {"exchangeCode": "ALL"}),
            ("4.2 Chỉ số trong ngày (VN30)", "/market/intradayMarketIndex", {"indexCode": "VN30"}),
            ("4.3 Chi tiết chỉ số (ALL)", "/market/marketIndexDetail", {"indexCode": "ALL"}),
            ("4.4 Trạng thái thị trường", "/market/marketStatus", {"marketCode": "ALL"}),
            ("4.5 Danh sách cổ phiếu HOSE", "/stock/stockList", {"marketCode": "HOSE", "pageNo": 1, "pageSize": 1000}),
            ("4.6 Chi tiết 3 mã", "/stock/stockDetail", {"symbols": "VPB,FPT,HPG"}),
            ("4.6 Thử 11 mã (giới hạn 10?)", "/stock/stockDetail",
             {"symbols": "VPB,FPT,HPG,VNM,MWG,SSI,TCB,MBB,ACB,VIC,VHM"}),
            ("4.6 Toàn HOSE", "/stock/stockDetail", {"marketCode": "HOSE", "pageNo": 1, "pageSize": 1000}),
            ("4.7 Rổ VN30", "/stock/stockDetailByIndex", {"indexCode": "VN30", "pageNo": 1, "pageSize": 1000}),
            ("4.8 Lô lẻ 2 mã", "/stock/oddLotStockDetail", {"symbols": "VPB,FPT"}),
            ("4.9 Hợp đồng tương lai", "/stock/fuStockDetail", {"stockType": "FUVN30"}),
        ]
        rep.add("| API | Kết quả | HTTP / mã | Số bản ghi | Phân trang | Thời gian |", echo=False)
        rep.add("| --- | --- | --- | --- | --- | --- |", echo=False)
        results: dict[str, RawResponse] = {}
        for label, path, params in market_probes:
            r = await rest.get_raw(path, params)
            results[label] = r
            rows = records(r.body.get("data")) if r.ok else []
            pag = ""
            if r.ok and isinstance(r.body.get("data"), dict) and "totalElements" in r.body["data"]:
                d = r.body["data"]
                pag = f"{d.get('totalElements')} bản ghi / {d.get('totalPages')} trang"
            status = "OK" if r.ok else "LỖI"
            code = f"{r.http_status} / {r.body.get('code') if r.body else r.error}"
            rep.add(f"| {label} `{path}` | {status} | {code} | {len(rows)} | {pag} | {r.elapsed_ms:.0f} ms |", echo=False)
            print(f"  [{status}] {label}: {len(rows)} bản ghi" + ("" if r.ok else f" — {code} {r.body.get('message') if r.body else ''}"))
            if r.ok and rows:
                rep.samples[path + " " + json.dumps(params, ensure_ascii=False)] = rows[:2]
            if r.http_status == 401:
                rep.findings.append("API trả 401: IP hiện tại có thể chưa được đăng ký, hoặc tài khoản chưa có quyền NeoAPI")
                break

        lim = results.get("4.6 Thử 11 mã (giới hạn 10?)")
        if lim is not None:
            n = len(records(lim.body.get("data"))) if lim.ok else 0
            msg = (f"Gọi 11 mã: {'thành công, trả ' + str(n) + ' mã' if lim.ok else 'bị từ chối, mã ' + str(lim.body.get('code') if lim.body else lim.error)}")
            rep.findings.append(msg)

        # ---------------------------------------------------------- 3. cấu trúc dữ liệu cổ phiếu
        stock_rows = []
        for key in ("4.7 Rổ VN30", "4.6 Toàn HOSE", "4.6 Chi tiết 3 mã"):
            r = results.get(key)
            if r is not None and r.ok:
                stock_rows = records(r.body.get("data"))
                if stock_rows:
                    break
        if stock_rows:
            rep.h("3. Cấu trúc một bản ghi cổ phiếu (bảng giá)")
            rep.add(f"Từ {len(stock_rows)} bản ghi.", echo=False)
            for line in schema(stock_rows, show_examples=True):
                rep.add(line, echo=False)
            _analyse_stocks(rep, stock_rows, results)

        for label in ("4.3 Chi tiết chỉ số (ALL)", "4.2 Chỉ số trong ngày (VN30)", "4.4 Trạng thái thị trường"):
            r = results.get(label)
            if r is not None and r.ok and records(r.body.get("data")):
                rep.h(f"Cấu trúc: {label}")
                for line in schema(records(r.body.get("data")), show_examples=True):
                    rep.add(line, echo=False)

        # ---------------------------------------------------------- 4. tài khoản
        if opts.accounts and not rest.auth_rejected:
            await _probe_accounts(rep, rest)

        # ---------------------------------------------------------- 5. tần suất cập nhật
        if not rest.auth_rejected and opts.poll_seconds > 0:
            await _probe_update_rate(rep, rest, opts.poll_seconds, ph)

        # ---------------------------------------------------------- 6. WebSocket
        vn30 = sorted({str(x.get("symbol")) for x in records(results["4.7 Rổ VN30"].body.get("data"))
                       if x.get("symbol")}) if results.get("4.7 Rổ VN30") and results["4.7 Rổ VN30"].ok else ["VPB", "FPT", "HPG"]
        await _probe_ws(rep, tokens, settings, opts, vn30)

        rep.add(f"\nTổng số request REST: {rest.request_count}; số lần đăng nhập: {tokens.login_count}", echo=False)

    return _write(rep, opts, now)


def _analyse_stocks(rep: Report, rows: list[dict], results: dict) -> None:
    rep.h("4. Kiểm tra chi tiết dữ liệu bảng giá")
    b1 = Counter()
    for r in rows:
        num, txt = split_price(r.get("bidPrice1"))
        b1["số" if num is not None else (f"chữ '{txt}'" if txt else "rỗng")] += 1
        b1[f"kiểu {_type_name(r.get('bidPrice1'))}"] += 1
    rep.add(f"bidPrice1: {dict(b1)}")
    checks = Counter(crosscheck_average(normalize_stock(r)[1]) for r in rows)
    rep.add(f"Kiểm tra chéo tổng giá trị/tổng khối lượng = averagePrice: khớp {checks[1]}, lệch {checks[0]}, "
            f"không đủ dữ liệu {checks[None]}")
    if checks[0]:
        rep.findings.append(f"Có {checks[0]} mã lệch kiểm tra chéo averagePrice: cần xem đơn vị totalTradingValue")
    rep.add(f"Có foreignNetValue: {sum(1 for r in rows if 'foreignNetValue' in r)}/{len(rows)} bản ghi")
    dates = Counter(str(r.get("tradingDate"))[:25] for r in rows)
    rep.add(f"tradingDate: {dict(dates.most_common(3))} -> đọc được: "
            f"{parse_trading_date(next(iter(dates))) if dates else None}")
    sessions = Counter(str(r.get("tradingSession")) for r in rows)
    rep.add(f"tradingSession: {dict(sessions)}")
    ev_rows = [r for r in rows if r.get("events")]
    codes = Counter(e.get("eventListCode") for r in ev_rows for e in r["events"] if isinstance(e, dict))
    rep.add(f"Sự kiện (events): {len(ev_rows)}/{len(rows)} mã có sự kiện; loại: {dict(codes.most_common(10))}")
    hose = results.get("4.6 Toàn HOSE")
    if hose is not None and hose.ok:
        d = hose.body.get("data")
        n = len(records(d))
        last = d.get("last") if isinstance(d, dict) else None
        rep.add(f"Toàn HOSE với pageSize=1000: {n} mã, trang cuối = {last}")
        rep.findings.append(f"Toàn HOSE lấy được {n} mã trong 1 request" + ("" if last in (True, None) else " (CÒN TRANG SAU)"))


async def _probe_accounts(rep: Report, rest) -> None:
    rep.h("5. API tài khoản (chỉ ghi số bản ghi và tên trường, KHÔNG ghi giá trị)")
    r = await rest.get_raw("/accounts/accountList")
    if not r.ok:
        rep.add(f"[LỖI] accountList: HTTP {r.http_status}, mã {r.body.get('code') if r.body else r.error}")
        return
    data = r.body.get("data") or {}
    stock = data.get("stockAccount") or []
    der = data.get("derAccount") or []
    for acc in [*stock, *der]:
        for k in ("accountId", "custodyCd", "afAcctNoExt"):
            if acc.get(k):
                rep.secrets.add(str(acc[k]))
    if data.get("custodyCd"):
        rep.secrets.add(str(data["custodyCd"]))
    rep.add(f"[OK] accountList: {len(stock)} tiểu khoản cơ sở, {len(der)} tiểu khoản phái sinh; "
            f"trường: {', '.join(sorted(data.keys()))}")
    today = datetime.now(VN_TZ)
    probes = []
    if stock:
        aid = stock[0].get("accountId")
        probes += [("2.1 Sức mua", "/accounts/availableTrade", {"accountId": aid, "symbol": "VPB"}),
                   ("3.1 Danh mục", "/portfolio/stocks", {"accountId": aid}),
                   ("5.4 Sổ lệnh trong ngày", "/trading/orderBook", {"accountId": aid}),
                   ("5.5 Lịch sử lệnh 30 ngày", "/trading/orderHistory",
                    {"accountId": aid, "fromDate": (today - timedelta(days=30)).strftime("%d/%m/%Y"),
                     "toDate": today.strftime("%d/%m/%Y")})]
    if der:
        probes.append(("3.2 Vị thế phái sinh", "/portfolio/derivatives/positions", {"accountId": der[0].get("accountId")}))
    for label, path, params in probes:
        x = await rest.get_raw(path, params)
        rows = records(x.body.get("data")) if x.ok else []
        fields = sorted({k for row in rows[:5] for k in row})
        rep.add(f"[{'OK' if x.ok else 'LỖI'}] {label}: {len(rows)} bản ghi" +
                (f"; trường: {', '.join(fields)}" if x.ok else f"; HTTP {x.http_status}, mã {x.body.get('code') if x.body else x.error}"))


async def _probe_update_rate(rep: Report, rest, seconds: int, ph: str) -> None:
    rep.h(f"6. Tần suất cập nhật bảng giá VN30 qua REST ({seconds} lần, mỗi giây)")
    prev: dict[str, str] = {}
    changed_counts = []
    for i in range(seconds):
        t0 = time.monotonic()
        r = await rest.get_raw("/stock/stockDetailByIndex", {"indexCode": "VN30", "pageNo": 1, "pageSize": 1000})
        if not r.ok:
            rep.add(f"[LỖI] lần {i + 1}: HTTP {r.http_status}")
            break
        cur = {str(x.get("symbol")): json.dumps(normalize_stock(x)[1], sort_keys=True, default=str)
               for x in records(r.body.get("data"))}
        if prev:
            changed_counts.append(sum(1 for k, v in cur.items() if prev.get(k) != v))
        prev = cur
        await asyncio.sleep(max(0.0, 1.0 - (time.monotonic() - t0)))
    if changed_counts:
        avg = sum(changed_counts) / len(changed_counts)
        nonzero = sum(1 for c in changed_counts if c) / len(changed_counts)
        rep.add(f"Trung bình {avg:.1f}/30 mã thay đổi mỗi giây; {100 * nonzero:.0f}% số lần có ít nhất 1 mã đổi")
        if ph not in ("trong_phien",):
            rep.add("(Đang ngoài phiên khớp lệnh liên tục nên dữ liệu đứng yên là bình thường; chạy lại trong giờ để đo thật)")
        rep.findings.append(f"REST VN30: {avg:.1f} mã đổi/giây (giai đoạn {ph})")




def _headers_text(headers: dict) -> str:
    """Header phản hồi bắt tay; ẩn giá trị cookie."""
    return ", ".join(f"{k}: {'(ẩn)' if k.lower() == 'set-cookie' else v}" for k, v in headers.items())


async def _probe_ws(rep: Report, tokens, settings: Settings, opts: ProbeOptions, vn30: list[str]) -> None:
    rep.h("7. WebSocket dữ liệu thị trường")
    rep.add(f"Mỗi cách chờ phản hồi xác thực tối đa {opts.ws_auth_wait:.0f} giây.", echo=False)
    # (nhãn, gửi header xác thực lúc bắt tay, Origin, dạng tin xác thực)
    variants = [
        ("1. Theo tài liệu (dạng mục 6.1)", False, None, "string"),
        ("2. Theo tài liệu (dạng mục 6.3)", False, None, "object"),
        ("3. Thêm Origin như code mẫu", False, DOC_SAMPLE_ORIGIN, "string"),
        ("4. Origin + header xác thực (ngoài tài liệu)", True, DOC_SAMPLE_ORIGIN, "string"),
    ]
    success: list[str] = []
    for label, with_headers, origin, style in variants:
        if success and not opts.ws_all_variants:
            break
        token = await tokens.get_token()
        try:
            ws = await connect(opts.ws_url, open_timeout=10, max_size=None, origin=origin,
                               additional_headers=auth_headers(token, settings.device_id, settings.device_type)
                               if with_headers else None)
        except Exception as e:  # noqa: BLE001
            rep.add(f"[LỖI] {label}: không kết nối được: {type(e).__name__}: {e}")
            continue
        try:
            if label.startswith("1.") and ws.response is not None:
                rep.add(f"Bắt tay: HTTP {ws.response.status_code}; header máy chủ: "
                        f"{_headers_text(dict(ws.response.headers.raw_items()))}")
            await ws.send(json.dumps({"action": "auth", "data": token if style == "string" else {"token": token}}))
            got, authed, closed = [], False, None
            deadline = time.monotonic() + opts.ws_auth_wait
            while time.monotonic() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=deadline - time.monotonic())
                except asyncio.TimeoutError:
                    break
                except Exception as e:  # noqa: BLE001 - máy chủ đóng kết nối
                    rcvd = getattr(e, "rcvd", None)
                    closed = f"{type(e).__name__}" + (f" mã {rcvd.code} '{rcvd.reason}'" if rcvd else "")
                    break
                text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
                got.append(text[:300])
                try:
                    m = json.loads(text)
                except ValueError:
                    continue
                if isinstance(m, dict) and m.get("type") == "auth":
                    authed = m.get("status") == "success"
                    break
            rep.add(f"[{'OK' if authed else 'KHÔNG'}] {label}: nhận {len(got)} tin"
                    + (f"; máy chủ đóng kết nối: {closed}" if closed else ""))
            for t in got[:3]:
                rep.add(f"    tin: `{t}`")
            if authed:
                success.append(label)
                await _listen(rep, ws, vn30, opts.ws_listen_seconds)
        except Exception as e:  # noqa: BLE001
            rep.add(f"[LỖI] {label}: {type(e).__name__}: {e}")
        finally:
            await ws.close()

    # 5–6. Chạy đúng code mẫu của tài liệu bằng thư viện websocket-client
    for label, url in (("5. Code mẫu tài liệu (websocket-client), wss://", opts.ws_url),
                       ("6. Code mẫu tài liệu (websocket-client), đúng URL ws:// trong tài liệu", opts.ws_doc_url)):
        if success and not opts.ws_all_variants:
            break
        token = await tokens.get_token()
        res = await asyncio.to_thread(_websocket_client_try, url, token, opts.ws_auth_wait)
        if res.get("error"):
            rep.add(f"[LỖI] {label}: {res['error']}")
            continue
        status, headers = res["handshake"]
        rep.add(f"[{'OK' if res['authed'] else 'KHÔNG'}] {label}: bắt tay HTTP {status}, nhận {len(res['messages'])} tin"
                + (f"; máy chủ đóng kết nối" if res.get("closed") else ""))
        if headers and label.startswith("5."):
            rep.add(f"    header máy chủ: {_headers_text(headers)}")
        for t in res["messages"][:3]:
            rep.add(f"    tin: `{t}`")
        if res["authed"]:
            success.append(label)

    if success:
        rep.findings.append(f"WebSocket XÁC THỰC ĐƯỢC với: {'; '.join(success)} -> NEO_MODE=auto sẽ tự dùng")
    else:
        rep.findings.append("WebSocket KHÔNG xác thực được với cả 6 cách (kể cả chạy đúng code mẫu của tài liệu) "
                            "-> bộ ghi dùng REST; cần VPBankS hỗ trợ")


def _websocket_client_try(url: str, token: str, wait: float) -> dict:
    """Làm đúng như code mẫu Python trong tài liệu (thư viện websocket-client): kết nối, gửi auth, chờ trả lời."""
    try:
        import websocket  # thư viện websocket-client
    except ImportError:
        return {"error": "chưa cài websocket-client (py -m pip install -r requirements.txt)"}
    out = {"handshake": (None, {}), "messages": [], "authed": False, "closed": False}
    try:
        ws = websocket.create_connection(url, timeout=10)
    except Exception as e:  # noqa: BLE001
        return {"error": f"không kết nối được: {type(e).__name__}: {e}"}
    try:
        out["handshake"] = (ws.getstatus(), dict(ws.getheaders() or {}))
        ws.send(json.dumps({"action": "auth", "data": token}))
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            ws.settimeout(max(0.1, deadline - time.monotonic()))
            try:
                msg = ws.recv()
            except websocket.WebSocketTimeoutException:
                break
            except websocket.WebSocketConnectionClosedException:
                out["closed"] = True
                break
            text = msg.decode("utf-8", "replace") if isinstance(msg, bytes) else str(msg)
            out["messages"].append(text[:300])
            try:
                m = json.loads(text)
            except ValueError:
                continue
            if isinstance(m, dict) and m.get("type") == "auth":
                out["authed"] = m.get("status") == "success"
                break
    finally:
        try:
            ws.close()
        except Exception:  # noqa: BLE001
            pass
    return out


async def _listen(rep: Report, ws, vn30: list[str], seconds: int) -> None:
    subs = {"stockInfo": vn30, "marketInfo": ["VNINDEX", "VN30"], "marketVolume": ["VNINDEX", "VN30"],
            "marketSession": ["HOSE"]}
    for ch, ids in subs.items():
        await ws.send(json.dumps({"type": "sub", "channel": ch, "listId": ids}))
    counts, symbols, first, keysets, full = Counter(), Counter(), {}, Counter(), Counter()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=end - time.monotonic())
        except asyncio.TimeoutError:
            break
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        try:
            m = json.loads(text)
        except ValueError:
            counts["không phải JSON"] += 1
            continue
        if not isinstance(m, dict):
            continue
        for item in unwrap(m):
            ch = detect_channel(item) or "unknown"
            counts[ch] += 1
            first.setdefault(ch, text[:600])
            if ch == "stockInfo":
                symbols[str(item.get("symbol"))] += 1
                keysets[len(item)] += 1
                full["đầy đủ" if all(k in item for k in ("bidPrice1", "askPrice1", "closePrice", "totalTradingVolume"))
                     else "chỉ phần thay đổi"] += 1
    rep.add(f"Nghe {seconds} giây: {dict(counts)}")
    if symbols:
        rep.add(f"stockInfo: {len(symbols)} mã gửi tin; trung bình {sum(symbols.values()) / len(symbols) * 60 / seconds:.1f} "
                f"tin/mã/phút; dạng tin: {dict(full)}; số trường mỗi tin: {dict(keysets.most_common(5))}")
    for ch, t in first.items():
        rep.add(f"Tin đầu tiên kênh {ch}: `{t}`", echo=False)
    rep.samples["websocket_first_messages"] = first


def _write(rep: Report, opts: ProbeOptions, now: datetime) -> Path:
    rep.lines += ["", "## Kết luận chính", ""] + [f"- {f}" for f in rep.findings]
    print("\n=== KẾT LUẬN CHÍNH ===")
    for f in rep.findings:
        print("  - " + rep.mask(f))
    opts.out_dir.mkdir(parents=True, exist_ok=True)
    stamp = f"{now:%Y%m%d_%H%M}"
    md = opts.out_dir / f"bao_cao_{stamp}.md"
    md.write_text(rep.text(), encoding="utf-8")
    js = opts.out_dir / f"mau_du_lieu_{stamp}.json"
    js.write_text(rep.mask(json.dumps(rep.samples, ensure_ascii=False, indent=2, default=str)), encoding="utf-8")
    print(f"\nĐã lưu báo cáo: {md}\nMẫu dữ liệu thị trường: {js}")
    return md
